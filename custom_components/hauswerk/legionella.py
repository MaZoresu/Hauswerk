"""Legionellenschutz für den Warmwasserspeicher nach DVGW-Arbeitsblatt W 551 / DIN 1988-200.

Regel (vereinfacht): Am Austritt des Trinkwassererwärmers 60 °C, im Zirkulationssystem nicht unter 55 °C; Speicher bzw.
Vorwärmstufen von Großanlagen täglich einmal ganz auf 60 °C. In Ein- und Zweifamilienhäusern (Kleinanlagen) entscheidet der
Betreiber – empfohlen sind 60 °C, 50 °C sollten nie unterschritten werden.

Hauswerk überwacht den Speicher (wann zuletzt mindestens 60 °C gehalten, dauerhaft unter 50 °C?) und kann ihn regelmäßig
aufheizen: Warmwasser-Soll für die Aufheizung anheben (z. B. 65 °C), ggf. Speicherladung anstoßen, warten bis der Speicher
die Mindesttemperatur eine Haltezeit lang hält, dann das alte Soll zurückstellen. Abbruch nach einer Höchstdauer.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

BAD = ("unknown", "unavailable", "", None)

DEFAULTS: dict[str, Any] = {
    "leg_mode": "watch",      # off · watch (nur überwachen) · auto (regelmäßig aufheizen)
    "leg_interval": "weekly",  # weekly (Kleinanlage, Empfehlung) · daily (wie Großanlage nach W 551)
    "leg_day": 6,             # Wochentag der Aufheizung (0 = Montag … 6 = Sonntag)
    "leg_time": "13:00",
    "leg_temp": 65.0,         # Warmwasser-Soll während der Aufheizung
    "leg_min": 60.0,          # so warm muss der Speicher werden …
    "leg_hold": 30,           # … und so viele Minuten bleiben
    "leg_max_h": 3,           # Abbruch nach so vielen Stunden
    "leg_heater": None,       # water_heater-Entität (leer = automatisch)
}

WEEKDAY = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def interval_h(interval: str) -> float:
    return 24.0 if interval == "daily" else 168.0


def next_run(now: datetime, interval: str, day: int, hm: str) -> datetime:
    """Nächster planmäßiger Termin ab `now` (gleiche Zeitzone)."""
    try:
        h, m = (int(x) for x in str(hm).split(":")[:2])
    except ValueError:
        h, m = 13, 0
    cand = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if interval == "daily":
        return cand if cand > now else cand + timedelta(days=1)
    cand += timedelta(days=(int(day) - now.weekday()) % 7)
    return cand if cand > now else cand + timedelta(days=7)


def due(now: datetime, last_ok: float | None, interval: str, day: int, hm: str) -> bool:
    """Planmäßiger Termin erreicht (bis 6 Std. danach) und die letzte gelungene Aufheizung liegt lange genug zurück?"""
    try:
        h, m = (int(x) for x in str(hm).split(":")[:2])
    except ValueError:
        h, m = 13, 0
    if interval != "daily" and now.weekday() != int(day):
        return False
    start = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if not (start <= now < start + timedelta(hours=6)):
        return False
    gap = interval_h(interval) - 12
    return last_ok is None or now.timestamp() - last_ok >= gap * 3600


def ago(sec: float) -> str:
    h = sec / 3600
    if h < 1:
        return "vor weniger als 1 Std."
    if h < 36:
        return f"vor {h:.0f} Std."
    return f"vor {h / 24:.0f} Tagen"


class Legionella:
    """Zustand: zuletzt gehalten (`last_ok`), laufende Aufheizung (`run`), seit wann ≥ Mindesttemperatur bzw. < 50 °C."""

    def __init__(self, ctl) -> None:
        self.ctl = ctl
        d = getattr(ctl, "legio_data", None)
        if d is None:
            d = ctl.legio_data = {}
        self.d = d
        self._above_since: float | None = None
        self._cold_since: float | None = None

    # ------------------------------------------------------------ Hilfen
    @property
    def hass(self):
        return self.ctl.hass

    def _s(self, key: str) -> Any:
        v = self.ctl.settings.get(key)
        return DEFAULTS.get(key) if v is None else v

    def _ents(self) -> dict[str, str | None]:
        ent = self.ctl.boiler().get("entities") or {}
        tank = ent.get("dhw_temp")
        heater = self._s("leg_heater")
        if not heater:
            whs = [s.entity_id for s in self.hass.states.async_all("water_heater")]
            stem = tank.split(".", 1)[1].rsplit("_", 2)[0] if tank else ""
            heater = next((w for w in whs if stem and w.split(".", 1)[1].startswith(stem)), whs[0] if len(whs) == 1 else None)
        boost = None
        if heater:
            cand = "switch." + heater.split(".", 1)[1] + "_boost"
            boost = cand if self.hass.states.get(cand) is not None else None
        return {"tank": tank, "heater": heater, "boost": boost}

    def _val(self, eid: str | None) -> float | None:
        st = self.hass.states.get(eid) if eid else None
        return num(st.state) if st is not None and st.state not in BAD else None

    def _save(self) -> None:
        self.ctl._save(10)

    async def _call(self, domain: str, service: str, data: dict) -> bool:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
            return True
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Legionellenschutz: %s.%s fehlgeschlagen: %s", domain, service, err)
            return False

    # ------------------------------------------------------------ Ablauf
    async def async_start(self, by: str = "Plan", now_ts: float | None = None) -> str:
        """Aufheizung starten: Soll anheben (altes merken), Speicherladung anstoßen."""
        if self.d.get("run"):
            return "läuft schon"
        e = self._ents()
        if not e["heater"]:
            return "kein Warmwasserbereiter (water_heater) gefunden"
        st = self.hass.states.get(e["heater"])
        prev = num(st.attributes.get("temperature")) if st is not None else None
        target = float(self._s("leg_temp"))
        mx = num(st.attributes.get("max_temp")) if st is not None else None
        if mx is not None:
            target = min(target, mx)
        if not await self._call("water_heater", "set_temperature", {"entity_id": e["heater"], "temperature": target}):
            return "Warmwasser-Soll ließ sich nicht setzen"
        boosted = False
        if e["boost"] and self.hass.states.get(e["boost"]).state != "on":
            boosted = await self._call("switch", "turn_on", {"entity_id": e["boost"]})
        self.d["run"] = {"start": now_ts or dt_util.utcnow().timestamp(), "prev": prev, "boost": boosted, "by": by, "target": target, "max": None}
        self._above_since = None
        self._save()
        self.ctl.log.add("boiler", "Legionellenschutz: Aufheizen gestartet",
                         f"Warmwasser-Soll {target:.0f} °C (vorher {prev:.0f} °C)" if prev is not None else f"Warmwasser-Soll {target:.0f} °C", module="heizen")
        return "gestartet"

    async def async_finish(self, ok: bool, why: str = "", now_ts: float | None = None) -> None:
        run = self.d.pop("run", None)
        if not run:
            return
        e = self._ents()
        if e["heater"] and run.get("prev") is not None:
            await self._call("water_heater", "set_temperature", {"entity_id": e["heater"], "temperature": run["prev"]})
        if run.get("boost") and e["boost"]:
            await self._call("switch", "turn_off", {"entity_id": e["boost"]})
        mins = ((now_ts or dt_util.utcnow().timestamp()) - run["start"]) / 60
        if ok:
            self.ctl.log.add("boiler", "Legionellenschutz erledigt",
                             f"Speicher {float(self._s('leg_min')):.0f} °C für {int(self._s('leg_hold'))} Min. gehalten (Dauer {mins:.0f} Min.) – Soll zurück auf "
                             f"{run['prev']:.0f} °C." if run.get("prev") is not None else "Speicher warm genug gehalten.", module="heizen")
            self.ctl.therme._drop("legio_fail")
        else:
            mx = run.get("max")
            self.ctl.therme._drop("legio_fail")  # neu melden (auch wenn schon einmal gemeldet)
            self.ctl.therme._raise("legio_fail", "boiler", "Legionellenschutz nicht erreicht",
                                   f"{why} Höchstens {mx:.0f} °C im Speicher." if mx is not None else why, "warn")
        self._save()

    async def async_tick(self, now_ts: float, now_local: datetime) -> None:
        mode = self._s("leg_mode")
        e = self._ents()
        t = self._val(e["tank"])
        lo = float(self._s("leg_min"))
        hold = float(self._s("leg_hold"))
        # gehalten? (gilt auch ohne Aufheizung, z. B. wenn das Soll ohnehin 60 °C erreicht)
        if t is not None and t >= lo:
            self._above_since = self._above_since or now_ts
            if now_ts - self._above_since >= hold * 60:
                if not self.d.get("last_ok") or now_ts - self.d["last_ok"] > 600:
                    self.d["last_ok"] = now_ts
                    self.d["last_src"] = "gemessen"
                    self._save()
                if self.d.get("run"):
                    await self.async_finish(True, now_ts=now_ts)
        else:
            self._above_since = None
        run = self.d.get("run")
        if run:
            if t is not None:
                run["max"] = max(run.get("max") or t, t)
            if mode == "off":
                await self.async_finish(False, "Legionellenschutz ausgeschaltet – Aufheizung abgebrochen.")
            elif now_ts - run["start"] >= float(self._s("leg_max_h")) * 3600:
                await self.async_finish(False, f"Nach {float(self._s('leg_max_h')):.0f} Std. hat der Speicher {lo:.0f} °C nicht {hold:.0f} Min. lang gehalten.")
            return
        if mode == "off":
            self.ctl.therme._drop("legio_due")
            self.ctl.therme._drop("legio_cold")
            return
        last = self.d.get("last_ok")
        if mode == "auto" and t is not None and due(now_local, last, self._s("leg_interval"), self._s("leg_day"), self._s("leg_time")):
            if self.d.get("tried") != now_local.date().isoformat():
                self.d["tried"] = now_local.date().isoformat()
                await self.async_start(now_ts=now_ts)
            return
        # überfällig: länger als Abstand + 1 Tag nicht gehalten
        if t is not None:
            limit = interval_h(self._s("leg_interval")) + 24
            if last is None or now_ts - last > limit * 3600:
                since = f"seit {ago(now_ts - last)[4:]}" if last else "in der beobachteten Zeit nie"
                self.ctl.therme._raise("legio_due", "boiler", "Legionellenschutz überfällig",
                                       f"Der Warmwasserspeicher war {since} nicht {hold:.0f} Min. lang auf {lo:.0f} °C. "
                                       + ("Hauswerk heizt beim nächsten Termin auf." if mode == "auto" else
                                          "Nach DVGW W 551 regelmäßig auf 60 °C aufheizen – automatisch unter Therme › Wächter › Einstellen."), "warn")
            else:
                self.ctl.therme._drop("legio_due")
            # dauerhaft unter 50 °C (W 551: in Kleinanlagen nie unter 50 °C)
            cold = t < 50
            if cold:
                self._cold_since = self._cold_since or now_ts
                if now_ts - self._cold_since >= 12 * 3600:
                    self.ctl.therme._raise("legio_cold", "boiler", "Warmwasser dauerhaft unter 50 °C",
                                           f"Speicher seit über 12 Std. bei {t:.0f} °C – nach DVGW W 551 sollte er nie unter 50 °C fallen "
                                           "(Legionellen vermehren sich zwischen 25 und 45 °C). Warmwasser-Soll prüfen.", "warn")
            else:
                self._cold_since = None
                self.ctl.therme._drop("legio_cold")

    def seed_from_stats(self, days_max: list[tuple[str, float]]) -> None:
        """Ohne gemerkten Wert: letzter Tag mit Tageshöchstwert ≥ Mindesttemperatur (Haltezeit unbekannt)."""
        if self.d.get("last_ok"):
            return
        lo = float(self._s("leg_min"))
        hit = [d for d, mx in days_max if mx is not None and mx >= lo]
        if hit:
            ts = datetime.fromisoformat(max(hit)).timestamp() + 12 * 3600
            self.d["last_ok"] = ts
            self.d["last_src"] = "Statistik"
            self._save()

    def status(self, now_local: datetime | None = None) -> dict[str, Any]:
        e = self._ents()
        now_local = now_local or dt_util.now()
        mode = self._s("leg_mode")
        nxt = next_run(now_local, self._s("leg_interval"), self._s("leg_day"), self._s("leg_time")) if mode == "auto" else None
        run = self.d.get("run")
        return {"mode": mode, "interval": self._s("leg_interval"), "min": float(self._s("leg_min")), "hold": int(self._s("leg_hold")),
                "temp": float(self._s("leg_temp")), "tank": self._val(e["tank"]), "heater": e["heater"], "boost": e["boost"],
                "last_ok": self.d.get("last_ok"), "last_src": self.d.get("last_src"), "next": nxt.isoformat() if nxt else None,
                "running": bool(run), "run": run}
