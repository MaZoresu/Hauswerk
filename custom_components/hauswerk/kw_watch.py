"""Kraftwerk-Wächter: Auffälligkeiten im Stromverbrauch und Störungen der Anlage.

- Stromfresser: ein Gerät aus dem Energie-Dashboard („Einzelne Geräte“) braucht in den letzten 5 Tagen deutlich
  mehr als sonst (Median der 30 Tage davor), z. B. ein Kühlschrank mit vereister Dichtung.
- Grundlast gestiegen: der Verbrauch nachts (1–5 Uhr) liegt deutlich über dem der Wochen davor.
- Wechselrichter liefert bei Sonne nichts bzw. meldet sich nicht.
- Akku wird nicht mehr voll: an Tagen mit Einspeisung (also Überschuss) erreicht der Ladestand keine 95 %.
- Stromzähler sendet nicht.
- Grundlast-Detektiv (Bericht, keine Meldung): Verbrauch nachts in W und €/Jahr, welche Geräte nachts laufen
  (Einzelne Geräte), der unbekannte Rest, und wo der Netzbezug am Monatsende landet (Prognose aus den letzten 7 Tagen).

Die Tageswerte kommen aus den Statistiken von Home Assistant (Energie-Dashboard), nichts wird doppelt erfasst.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from statistics import median
from typing import Any, Callable

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_call_later, async_track_time_change, async_track_time_interval
from homeassistant.util import dt as dt_util

from . import perf
from . import geraet
from .core import Haus
from .log import Protokoll

_LOGGER = logging.getLogger(__name__)

BAD = ("unavailable", "unknown", None)
SUNNY = ("sunny", "partlycloudy", "clear")


def _f(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def device_jumps(days: dict[str, list[float]], names: dict[str, str]) -> list[dict[str, Any]]:
    """Geräte, deren Verbrauch der letzten 5 Tage ≥ 30 % (und ≥ 0,15 kWh/Tag) über dem Median der Tage davor liegt.

    Nur Dauerläufer (Kühlschrank, Gefriertruhe, Router, Pumpe …): Ihr Tagesverbrauch schwankt wenig. Geräte, die nur bei
    Bedarf laufen (Waschmaschine, Trockner, Spülmaschine, Wasserkocher), schwanken von Tag zu Tag stark – dort sagt ein
    Anstieg nur, dass mehr gewaschen wurde, und wird nicht gemeldet.
    """
    out = []
    for sid, vals in days.items():
        if len(vals) < 15:
            continue
        recent, before = vals[-5:], vals[:-5]
        base = median(before)
        now = sum(recent) / len(recent)
        mean = sum(before) / len(before)
        sd = (sum((v - mean) ** 2 for v in before) / len(before)) ** 0.5
        steady = mean > 0 and sd / mean <= 0.6 and min(before) >= 0.3 * base
        if steady and base > 0.05 and now >= base * 1.3 and now - base >= 0.15:
            out.append({"id": sid, "name": names.get(sid) or sid, "now": round(now, 2), "base": round(base, 2),
                        "pct": round(100 * (now / base - 1))})
    return sorted(out, key=lambda x: -x["pct"])


def base_jump(nights: list[float]) -> dict[str, Any] | None:
    """Grundlast der letzten 5 Nächte gegen die Nächte davor (W): ≥ 25 % und ≥ 30 W mehr."""
    if len(nights) < 15:
        return None
    now, base = median(nights[-5:]), median(nights[:-5])
    if base > 20 and now >= base * 1.25 and now - base >= 30:
        return {"now": round(now), "base": round(base)}
    return None


def battery_not_full(days: list[tuple[float | None, float]]) -> dict[str, Any] | None:
    """(höchster Ladestand, Einspeisung kWh) je Tag: an ≥ 3 Tagen mit ≥ 1,5 kWh Einspeisung nie ≥ 95 %."""
    full = [soc for soc, exp in days if exp >= 1.5 and soc is not None]
    if len(full) >= 3 and max(full) < 95:
        return {"max": round(max(full)), "days": len(full)}
    return None


class KwWatch:
    """Prüft täglich (Statistiken) und alle 5 Min. (Live-Werte) und meldet Auffälliges (Anlass „Kraftwerk“)."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus, settings: Callable[[], dict]) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._settings = settings
        self._unsubs: list = []
        self.daily: list[dict[str, Any]] = []
        self.live: list[dict[str, Any]] = []
        self._since: dict[str, float] = {}
        self.checked: str | None = None
        self.base: dict[str, Any] | None = None  # Grundlast-Detektiv

    def async_setup(self) -> None:
        self._unsubs.append(async_track_time_interval(self.hass, self._async_live, timedelta(minutes=5)))
        self._unsubs.append(async_track_time_change(self.hass, self._async_daily, hour=7, minute=40, second=0))
        self._unsubs.append(async_call_later(self.hass, 180, self._async_daily))

    def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()

    def status(self) -> dict[str, Any]:
        return {"findings": self.daily + self.live, "checked": self.checked, "base": self.base}

    # ------------------------------------------------------------ Melden
    def _sync(self, prefix: str, items: list[dict[str, Any]]) -> None:
        keys = {i["key"] for i in items}
        for f in (self.daily if prefix == "d" else self.live):
            if f["key"] not in keys:
                self.haus.clear(f["key"])
        for i in items:
            self.haus.notify(i["key"], "power", i["title"], i["text"], actions=[{"title": "Gesehen", "do": "ack"}])
        old = {f["key"] for f in (self.daily if prefix == "d" else self.live)}
        for i in items:
            if i["key"] not in old:
                self.log.add("health", i["title"], i["text"], module="kraftwerk")
        if prefix == "d":
            self.daily = items
        else:
            self.live = items

    # ------------------------------------------------------------ Live: Wechselrichter, Zähler
    def _watts(self, eid: str | None) -> float | None:
        return geraet.watts(self.hass, eid)

    def _long(self, key: str, cond: bool, now: float, minutes: float) -> bool:
        if not cond:
            self._since.pop(key, None)
            return False
        self._since.setdefault(key, now)
        return now - self._since[key] >= minutes * 60

    @perf.timed("kraftwerk.waechter")
    async def _async_live(self, _now=None) -> None:
        self.haus.status_dirty("kw_watch")  # Status im Panel beim nächsten Abruf neu berechnen
        p = self._settings()
        now = dt_util.utcnow().timestamp()
        items: list[dict[str, Any]] = []
        sun = self.hass.states.get(self.haus.settings.get("sun_entity") or "sun.sun")
        elev = _f(sun.attributes.get("elevation")) if sun is not None else None
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        solar = [e for e in p.get("kw_solar") or [] if e]
        if solar and elev is not None and elev >= 5:
            vals = [self._watts(e) for e in solar]
            if self._long("solar_off", all(v is None for v in vals), now, 30):
                items.append({"key": "kw_solar_off", "icon": "mdi:solar-panel-large", "level": "warn", "title": "Wechselrichter meldet sich nicht",
                              "text": f"{', '.join(self._name(e) for e in solar)} seit über 30 Min. nicht erreichbar – WLAN bzw. Strom des Wechselrichters prüfen."})
            sunny = weather is not None and weather.state in SUNNY and elev >= 15
            total = sum(v for v in vals if v is not None)
            if self._long("solar_zero", sunny and any(v is not None for v in vals) and total < 20, now, 30):
                items.append({"key": "kw_solar_zero", "icon": "mdi:solar-power-variant-outline", "level": "warn", "title": "Solar liefert nichts – trotz Sonne",
                              "text": f"Seit über 30 Min. {round(total)} W bei Sonne ({round(elev)}° hoch, {weather.state if weather else ''}). "
                                      "Störung am Wechselrichter, Sicherung oder Abschaltung prüfen."})
        else:
            self._since.pop("solar_off", None)
            self._since.pop("solar_zero", None)
        grid = p.get("kw_grid")
        if grid:
            st = self.hass.states.get(grid)
            when = (getattr(st, "last_reported", None) or getattr(st, "last_updated", None) or getattr(st, "last_changed", None)) if st is not None else None
            seen = when.timestamp() if when is not None else None
            stale = st is None or st.state in BAD or (seen is not None and now - seen > 30 * 60)
            if self._long("meter", stale, now, 15):
                items.append({"key": "kw_meter", "icon": "mdi:meter-electric-outline", "level": "warn", "title": "Stromzähler sendet nicht",
                              "text": f"{self._name(grid)} meldet seit über 30 Min. keinen neuen Wert – Lesekopf, WLAN bzw. Batterie prüfen."})
        self._sync("l", items)

    def _name(self, eid: str) -> str:
        st = self.hass.states.get(eid)
        return (st.name if st is not None else None) or eid

    # ------------------------------------------------------------ Täglich: Stromfresser, Grundlast, Akku
    async def _async_daily(self, _now=None) -> None:
        try:
            items = await self._daily_items()
        except Exception as err:  # noqa: BLE001 - Statistik nicht lesbar
            _LOGGER.debug("Kraftwerk-Wächter: %s", err)
            return
        self.checked = dt_util.utcnow().isoformat()
        self._sync("d", items)

    async def _stats(self, ids: set[str], start, period: str, types: set[str]) -> dict[str, list[dict]]:
        # immer in kWh (Steckdosen melden oft Wh) – Ladestand (%) bleibt unverändert
        return await geraet.async_stats(self.hass, ids, start, dt_util.start_of_local_day(), period, types, {"energy": "kWh"})

    def _price(self, prefs: dict) -> float | None:
        """Strompreis €/kWh aus dem Energie-Dashboard (fester Preis bzw. Preis-Entität, ct → €)."""
        flows = [f for s in prefs.get("energy_sources") or [] if s.get("type") == "grid" for f in s.get("flow_from") or []]
        for f in flows:
            if f.get("number_energy_price") is not None:
                return _f(f["number_energy_price"])
            if f.get("entity_energy_price"):
                st = self.hass.states.get(f["entity_energy_price"])
                v = _f(st.state) if st is not None else None
                unit = str(st.attributes.get("unit_of_measurement") or "").lower() if st is not None else ""
                if v is not None:
                    return v / 100 if ("ct" in unit or "cent" in unit) else v
        return None

    async def _base_report(self, prefs: dict, groups: dict, st: dict, nights: list[float], devs: dict[str, str]) -> dict[str, Any] | None:
        """Grundlast nachts (Median der letzten 7 Nächte), Geräte, die nachts laufen, und Monatsprognose des Netzbezugs."""
        price = self._price(prefs)
        eur = (lambda kwh: round(kwh * price, 2) if price is not None else None)  # noqa: E731
        out: dict[str, Any] = {"price": price, "at": dt_util.utcnow().isoformat()}
        if nights:
            w = median(nights[-7:])
            out["night_w"] = round(w)
            out["year_kwh"] = round(w * 8.76)
            out["year_eur"] = eur(w * 8.76)
        # Geräte nachts (1–5 Uhr), letzte 7 Nächte
        if devs:
            dst = await self._stats(set(devs), dt_util.start_of_local_day() - timedelta(days=7), "hour", {"change"})
            rows = []
            for sid, name in devs.items():
                per: dict[str, list[float]] = {}
                for rr in dst.get(sid) or []:
                    t = rr.get("start")
                    t = dt_util.utc_from_timestamp(t) if isinstance(t, (int, float)) else t
                    loc = dt_util.as_local(t)
                    if 1 <= loc.hour < 5:
                        per.setdefault(loc.date().isoformat(), []).append(max(0.0, rr.get("change") or 0) * 1000)
                vals = [sum(v) / len(v) for v in per.values() if len(v) >= 3]
                if vals:
                    wv = median(vals)
                    if wv >= 2:
                        rows.append({"id": sid, "name": name, "w": round(wv, 1), "year_kwh": round(wv * 8.76), "year_eur": eur(wv * 8.76)})
            rows.sort(key=lambda x: -x["w"])
            out["devices"] = rows[:8]
            if "night_w" in out:
                out["rest_w"] = max(0, round(out["night_w"] - sum(x["w"] for x in rows)))
        # Monat: Netzbezug je Tag (aus den Stundenwerten der letzten 35 Tage), heute nicht mitgezählt
        day_kwh: dict[str, float] = {}
        for sid in groups.get("imp") or []:
            for rr in st.get(sid) or []:
                t = rr.get("start")
                t = dt_util.utc_from_timestamp(t) if isinstance(t, (int, float)) else t
                d = dt_util.as_local(t).date().isoformat()
                day_kwh[d] = day_kwh.get(d, 0.0) + max(0.0, rr.get("change") or 0)
        today = dt_util.now().date()
        first = today.replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        days_in = (nxt - first).days
        so_far = sum(v for d, v in day_kwh.items() if d >= first.isoformat())
        last7 = [day_kwh.get((today - timedelta(days=i)).isoformat(), 0.0) for i in range(1, 8)]
        if any(last7):
            per_day = sum(last7) / 7
            fc = so_far + per_day * (days_in - (today.day - 1))
            out["month"] = {"so_far": round(so_far, 1), "forecast": round(fc), "per_day": round(per_day, 1), "days": today.day - 1, "days_in": days_in,
                            "eur_so_far": eur(so_far), "eur_forecast": eur(fc), "name": f"{['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember'][today.month - 1]}"}
        return out if len(out) > 2 else None

    async def _daily_items(self) -> list[dict[str, Any]]:
        from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
        prefs = (await async_get_manager(self.hass)).data or {}
        items: list[dict[str, Any]] = []
        start = dt_util.start_of_local_day() - timedelta(days=35)
        # Stromfresser
        devs = {d["stat_consumption"]: d.get("name") or self._name(d["stat_consumption"])
                for d in prefs.get("device_consumption") or [] if d.get("stat_consumption")}
        if devs:
            st = await self._stats(set(devs), start, "day", {"change"})
            days = {sid: [max(0.0, r.get("change") or 0) for r in st.get(sid) or []] for sid in devs}
            for j in device_jumps(days, devs)[:3]:
                items.append({"key": f"kw_dev:{j['id']}", "icon": "mdi:trending-up", "level": "warn",
                              "title": f"{j['name']} braucht mehr Strom",
                              "text": f"Seit 5 Tagen im Schnitt {str(j['now']).replace('.', ',')} kWh am Tag statt {str(j['base']).replace('.', ',')} kWh "
                                      f"(+{j['pct']} %). "
                                      + ("Dichtung, Eis im Gefrierfach und Lüftungsgitter prüfen." if any(w in j["name"].lower() for w in ("kühl", "gefrier", "kuehl", "frost"))
                                         else "Läuft es länger als sonst oder schaltet es nicht mehr richtig ab?")})
        # Grundlast nachts: Bezug + Solar − Einspeisung + Akku entladen − laden, 1–5 Uhr
        groups: dict[str, list[str]] = {"imp": [], "exp": [], "solar": [], "bin": [], "bout": []}
        for s in prefs.get("energy_sources") or []:
            if s.get("type") == "grid":
                groups["imp"] += [f["stat_energy_from"] for f in s.get("flow_from") or [] if f.get("stat_energy_from")]
                groups["exp"] += [f["stat_energy_to"] for f in s.get("flow_to") or [] if f.get("stat_energy_to")]
            elif s.get("type") == "solar" and s.get("stat_energy_from"):
                groups["solar"].append(s["stat_energy_from"])
            elif s.get("type") == "battery":
                if s.get("stat_energy_from"):
                    groups["bout"].append(s["stat_energy_from"])
                if s.get("stat_energy_to"):
                    groups["bin"].append(s["stat_energy_to"])
        ids = {i for v in groups.values() for i in v}
        if groups["imp"]:
            st = await self._stats(ids, start, "hour", {"change"})
            night: dict[str, float] = {}
            hours: dict[str, int] = {}
            sign = {"imp": 1, "solar": 1, "bout": 1, "exp": -1, "bin": -1}
            for g, lst in groups.items():
                for sid in lst:
                    for r in st.get(sid) or []:
                        t = r.get("start")
                        t = dt_util.utc_from_timestamp(t) if isinstance(t, (int, float)) else t
                        loc = dt_util.as_local(t)
                        if 1 <= loc.hour < 5:
                            d = loc.date().isoformat()
                            night[d] = night.get(d, 0.0) + sign[g] * max(0.0, r.get("change") or 0)
                            if g == "imp":
                                hours[d] = hours.get(d, 0) + 1
            nights = [night[d] / hours[d] * 1000 for d in sorted(night) if hours.get(d, 0) >= 3 and night[d] > 0]
            try:
                self.base = await self._base_report(prefs, groups, st, nights, devs)
            except Exception as err:  # noqa: BLE001 - Bericht ist Zugabe
                _LOGGER.debug("Grundlast-Detektiv: %s", err, exc_info=True)
            j = base_jump(nights)
            if j:
                items.append({"key": "kw_base", "icon": "mdi:power-sleep", "level": "warn", "title": "Grundlast gestiegen",
                              "text": f"Nachts jetzt ca. {j['now']} W statt {j['base']} W (+{j['now'] - j['base']} W, ca. "
                                      f"{round((j['now'] - j['base']) * 8.76)} kWh im Jahr). Neues Gerät, das dauernd läuft, oder ein Gerät, das nicht mehr abschaltet?"})
        # Akku wird nicht mehr voll
        soc = self._settings().get("kw_battery_soc")
        if soc and groups["exp"]:
            st = await self._stats({soc, *groups["exp"]}, dt_util.start_of_local_day() - timedelta(days=10), "day", {"max", "change"})

            def day(r):
                t = r.get("start")
                t = dt_util.utc_from_timestamp(t) if isinstance(t, (int, float)) else t
                return dt_util.as_local(t).date().isoformat()
            mx = {day(r): _f(r.get("max")) for r in st.get(soc) or []}
            ex: dict[str, float] = {}
            for sid in groups["exp"]:
                for r in st.get(sid) or []:
                    ex[day(r)] = ex.get(day(r), 0.0) + max(0.0, r.get("change") or 0)
            j = battery_not_full([(mx.get(d), ex.get(d, 0.0)) for d in sorted(set(mx) | set(ex))])
            if j:
                items.append({"key": "kw_batt_full", "icon": "mdi:battery-alert-variant-outline", "level": "warn", "title": "Akku wird nicht mehr voll",
                              "text": f"An {j['days']} Tagen mit Einspeisung höchstens {j['max']} % geladen. Ladegrenze in der App des Speichers prüfen – "
                                      "oder der Akku altert (Kapazität sinkt)."})
        return items
