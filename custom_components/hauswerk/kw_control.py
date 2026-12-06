"""Kraftwerk steuert: Überschuss nutzen, Standby nachts aus, Akku vor schlechter Solar-Prognose schützen.

- Überschuss nutzen (Regeln in ``kw_surplus``):
  - „Laufen lassen“ (z. B. Heizstab, Pool-Pumpe, Steckdose): an, sobald genug Überschuss da ist, aus, wenn das Haus wieder
    aus dem Netz bzw. dem Akku zieht – frühestens nach der Mindestlaufzeit.
  - „Einmal starten“ (z. B. Spülmaschine oder Trockner mit „Start später“ bzw. Fernstart): einmal am Tag drücken bzw. einschalten,
    sobald genug Überschuss da ist; auf Wunsch spätestens zu einer Uhrzeit, auch ohne Überschuss.
  - Überschuss = Einspeisung, dazu die Ladeleistung des Akkus, wenn er schon den Mindest-Ladestand der Regel hat
    (sonst lädt erst der Akku). Wer ein von Hauswerk eingeschaltetes Gerät von Hand ausschaltet, hat für heute Vorrang.
- Standby nachts aus (``kw_standby_*``): gewählte Steckdosen zur Uhrzeit aus – nur, wenn gerade kaum Strom fließt –, morgens
  wieder an. Nur, was Hauswerk ausgeschaltet hat, geht wieder an; das übersteht Neustarts.
- Akku schützen (``kw_protect_*``): abends die Solar-Prognose für morgen lesen; ist sie schlecht, die Entlade-Reserve des Speichers
  hochsetzen (Zahl-Entität), sonst zurück auf normal. Ohne Entität nur ein Hinweis.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any, Callable

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from .core import Haus
from .log import Protokoll
from .logic import parse_hm

_LOGGER = logging.getLogger(__name__)

BAD = ("unavailable", "unknown", None, "")
ONOFF = ("switch", "input_boolean", "light", "fan")
PRESS = ("button", "input_button")


def _f(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def in_window(now_min: int, frm: str | None, to: str | None) -> bool:
    """Liegt die Minute des Tages im Zeitfenster (auch über Mitternacht)? Ohne Angaben: immer."""
    a = parse_hm(frm or "00:00")
    b = parse_hm(to or "24:00")
    if a == b:
        return True
    return a <= now_min < b if a < b else (now_min >= a or now_min < b)


def available(export_w: float, charge_w: float, soc: float | None, soc_min: float) -> float:
    """Überschuss für eine Regel: Einspeisung, dazu die Ladeleistung, wenn der Akku schon den Mindest-Ladestand hat."""
    extra = charge_w if (soc is None or soc >= soc_min) else 0.0
    return max(0.0, export_w) + max(0.0, extra)


def forecast_kwh(state: str | None, unit: str | None) -> float | None:
    v = _f(state)
    if v is None:
        return None
    u = (unit or "kWh").lower()
    return v / 1000 if u == "wh" else v * 1000 if u == "mwh" else v


class KwControl:
    """Schaltet nach Überschuss, nachts Standby aus und schützt den Akku vor schlechten Tagen."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus, settings: Callable[[], dict]) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._settings = settings
        self._store: Store = Store(hass, 1, "hauswerk.kw_control")
        self._unsubs: list = []
        self._ctx = Context()
        self._rs: dict[str, dict[str, Any]] = {}   # Zustand je Regel
        self.sb_off: list[str] = []                 # von Hauswerk nachts ausgeschaltet
        self.sb_w: dict[str, float] = {}            # Standby-Leistung beim Ausschalten
        self.sb_day: dict[str, str] = {}            # {"off": Datum, "back": Datum}
        self.protect: dict[str, Any] = {}           # {"active", "fc", "at", "day"}
        self.now: dict[str, Any] = {}

    # ------------------------------------------------------------ Lebenszyklus
    async def async_load(self) -> None:
        d = await self._store.async_load() or {}
        self.sb_off = list(d.get("sb_off") or [])
        self.sb_w = dict(d.get("sb_w") or {})
        self.sb_day = dict(d.get("sb_day") or {})
        self.protect = dict(d.get("protect") or {})
        today = dt_util.now().date().isoformat()
        self._rs = {k: v for k, v in (d.get("rules") or {}).items() if v.get("day") == today}

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"sb_off": self.sb_off, "sb_w": self.sb_w, "sb_day": self.sb_day, "protect": self.protect,
                                              "rules": self._rs}, 2)

    def async_setup(self) -> None:
        self.async_stop()
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))

    def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        self._unsubs.clear()

    # ------------------------------------------------------------ Messwerte
    def _w(self, eid: str | None) -> float | None:
        st = self.hass.states.get(eid) if eid else None
        if st is None or st.state in BAD:
            return None
        v = _f(st.state)
        if v is None:
            return None
        unit = str(st.attributes.get("unit_of_measurement") or "W").lower()
        return v * 1000 if unit == "kw" else v / 1000 if unit == "mw" else v

    def flow(self) -> dict[str, float | None]:
        """Netz (+ Bezug), Akku (+ Entladen), Ladestand."""
        p = self._settings()
        grid = self._w(p.get("kw_grid"))
        if grid is not None and p.get("kw_grid_invert"):
            grid = -grid
        exp = self._w(p.get("kw_grid_export")) if p.get("kw_grid_export") else None
        if grid is not None and exp is not None:
            grid = grid - exp
        batt = self._w(p.get("kw_battery"))
        if batt is not None and p.get("kw_battery_invert"):
            batt = -batt
        soc = _f(getattr(self.hass.states.get(p.get("kw_battery_soc") or ""), "state", None))
        return {"grid": grid, "batt": batt, "soc": soc}

    def dev_power(self, eid: str, own: str | None = None) -> float | None:
        """Leistung eines Geräts: eigener Sensor, Attribut der Steckdose oder Leistungs-Sensor am selben Gerät."""
        if own:
            return self._w(own)
        st = self.hass.states.get(eid)
        if st is not None:
            for a in ("current_power_w", "power", "current_consumption"):
                v = _f(st.attributes.get(a))
                if v is not None:
                    return v
        reg = er.async_get(self.hass)
        ent = reg.async_get(eid)
        if ent is None or not ent.device_id:
            return None
        for e in er.async_entries_for_device(reg, ent.device_id):
            if e.entity_id.startswith("sensor."):
                s = self.hass.states.get(e.entity_id)
                if s is not None and (s.attributes.get("device_class") == "power" or s.attributes.get("unit_of_measurement") in ("W", "kW")):
                    return self._w(e.entity_id)
        return None

    def _name(self, eid: str) -> str:
        st = self.hass.states.get(eid)
        return (st.name if st is not None else None) or eid

    async def _switch(self, eid: str, on: bool) -> None:
        dom = eid.split(".")[0]
        if dom in PRESS:
            await self.hass.services.async_call(dom, "press", {"entity_id": eid}, blocking=False, context=self._ctx)
        elif dom == "script":
            if on:
                await self.hass.services.async_call("script", "turn_on", {"entity_id": eid}, blocking=False, context=self._ctx)
        else:
            await self.hass.services.async_call("homeassistant", "turn_on" if on else "turn_off", {"entity_id": eid}, blocking=False, context=self._ctx)

    # ------------------------------------------------------------ Takt
    @perf.timed("kraftwerk.steuern")
    async def _async_tick(self, _now=None) -> None:
        now = dt_util.now()
        try:
            await self._surplus(now)
            await self._standby(now)
            await self._protect(now)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Kraftwerk steuert: Fehler im Takt")
        self._save()

    # ------------------------------------------------------------ Überschuss
    async def _surplus(self, now) -> None:
        p = self._settings()
        rules = [r for r in p.get("kw_surplus") or [] if r.get("entity")]
        fl = self.flow()
        grid, batt, soc = fl["grid"], fl["batt"], fl["soc"]
        export = max(0.0, -grid) if grid is not None else 0.0
        charge = max(0.0, -batt) if batt is not None else 0.0
        draw = (max(0.0, grid) if grid is not None else 0.0) + (max(0.0, batt) if batt is not None else 0.0)
        self.now = {"export": round(export), "charge": round(charge), "draw": round(draw), "soc": soc, "known": grid is not None}
        ts = now.timestamp()
        today = now.date().isoformat()
        mins = now.hour * 60 + now.minute
        ids = set()
        for r in rules:
            rid = r.get("id") or r["entity"]
            ids.add(rid)
            st = self._rs.get(rid)
            if st is None or st.get("day") != today:
                st = self._rs[rid] = {"day": today, "by_us": False, "on_since": None, "cand": None, "low": None, "done": False,
                                      "manual": False, "run_s": 0.0, "last": ts, "why": ""}
            # Laufzeit heute (für die Anzeige)
            if st.get("by_us") and st.get("on_since"):
                st["run_s"] = st.get("run_s", 0.0) + max(0.0, ts - (st.get("last") or ts))
            st["last"] = ts
            if r.get("off"):
                st["why"] = "aus"
                continue
            await self._rule(r, st, ts, mins, export, charge, soc, draw, grid is not None)
        for k in [k for k in self._rs if k not in ids]:
            self._rs.pop(k, None)

    async def _rule(self, r: dict, st: dict, ts: float, mins: int, export: float, charge: float, soc: float | None, draw: float, known: bool) -> None:
        eid = r["entity"]
        name = r.get("name") or self._name(eid)
        state = self.hass.states.get(eid)
        mode = r.get("mode") or "run"
        dom = eid.split(".")[0]
        on_w = float(r.get("on_w") or 800)
        delay = float(r.get("delay") if r.get("delay") is not None else 5) * 60
        win = in_window(mins, r.get("from") or "09:00", r.get("to") or "18:00")
        avail = available(export, charge, soc, float(r.get("soc") or 0))
        if mode == "run" and dom in ONOFF:
            is_on = state is not None and state.state == "on"
            if st["by_us"] and not is_on and state is not None and state.state not in BAD:
                # von außen ausgeschaltet: heute nicht mehr anfassen
                st.update(by_us=False, on_since=None, manual=True, why="von Hand aus – heute nicht mehr")
                self.log.add("appliance", f"{name}: von Hand ausgeschaltet", "Kraftwerk schaltet es heute nicht mehr nach Überschuss.", module="kraftwerk")
                return
            if is_on and not st["by_us"]:
                st["why"] = "von Hand an"
                return
            if st["manual"]:
                st["why"] = "von Hand aus – heute nicht mehr"
                return
            if is_on:
                own = self.dev_power(eid, r.get("power")) or 0.0
                ran = ts - (st.get("on_since") or ts)
                min_on = float(r.get("min_on") if r.get("min_on") is not None else 30) * 60
                off_w = float(r.get("off_w") if r.get("off_w") is not None else 200)
                if not win:
                    await self._switch(eid, False)
                    st.update(by_us=False, on_since=None, why="Zeitfenster vorbei")
                    self.log.add("appliance", f"{name} aus", "Zeitfenster vorbei", module="kraftwerk")
                    return
                short = known and draw > off_w
                if short:
                    st["low"] = st.get("low") or ts
                else:
                    st["low"] = None
                if short and ts - st["low"] >= 5 * 60 and ran >= min_on:
                    await self._switch(eid, False)
                    st.update(by_us=False, on_since=None, low=None, why=f"aus – Haus zog {round(draw)} W aus Netz bzw. Akku")
                    self.log.add("appliance", f"{name} aus – kein Überschuss mehr", f"seit 5 Min. {round(draw)} W aus Netz bzw. Akku · lief {round(ran / 60)} Min.", module="kraftwerk")
                else:
                    st["why"] = f"läuft mit Überschuss{f' · {round(own)} W' if own else ''}" + ("" if ran >= min_on else f" · mindestens noch {round((min_on - ran) / 60)} Min.")
                return
            # aus: einschalten?
            if not win:
                st.update(cand=None, why=f"wartet aufs Zeitfenster {r.get('from') or '09:00'}–{r.get('to') or '18:00'}")
                return
            if state is None or state.state in BAD:
                st.update(cand=None, why="nicht erreichbar")
                return
            if avail >= on_w:
                st["cand"] = st.get("cand") or ts
                if ts - st["cand"] >= delay:
                    await self._switch(eid, True)
                    st.update(by_us=True, on_since=ts, cand=None, low=None, why="eingeschaltet – Überschuss")
                    self.log.add("appliance", f"{name} an – Überschuss", f"{round(avail)} W übrig (ab {round(on_w)} W)", module="kraftwerk")
                else:
                    st["why"] = f"Überschuss {round(avail)} W – startet in {max(1, round((delay - (ts - st['cand'])) / 60))} Min."
            else:
                st["cand"] = None
                low_soc = soc is not None and soc < float(r.get("soc") or 0)
                st["why"] = f"wartet auf {round(on_w)} W Überschuss (jetzt {round(avail)} W)" + (f" · Akku erst auf {round(float(r.get('soc')))} %" if low_soc else "")
            return
        # Einmal starten
        if st["done"]:
            return
        ready = state is not None and state.state != "unavailable"  # Knöpfe stehen auf „unknown“, bis sie gedrückt werden
        latest = r.get("latest")
        late = bool(latest) and mins >= parse_hm(latest)
        if not ready:
            st.update(cand=None, why="Gerät nicht bereit – „Start später“ bzw. Fernstart am Gerät einschalten")
            return
        if late:
            await self._switch(eid, True)
            st.update(done=True, why=f"gestartet um {latest} – ohne genug Überschuss")
            self.log.add("appliance", f"{name} gestartet – spätestens {latest}", f"Überschuss jetzt {round(avail)} W", module="kraftwerk")
            return
        if not win:
            st.update(cand=None, why=f"wartet aufs Zeitfenster {r.get('from') or '09:00'}–{r.get('to') or '18:00'}")
            return
        if avail >= on_w:
            st["cand"] = st.get("cand") or ts
            if ts - st["cand"] >= delay:
                await self._switch(eid, True)
                st.update(done=True, cand=None, why="gestartet mit Überschuss")
                self.log.add("appliance", f"{name} gestartet – Überschuss", f"{round(avail)} W übrig (ab {round(on_w)} W)", module="kraftwerk")
            else:
                st["why"] = f"Überschuss {round(avail)} W – startet in {max(1, round((delay - (ts - st['cand'])) / 60))} Min."
        else:
            st["cand"] = None
            st["why"] = f"wartet auf {round(on_w)} W Überschuss (jetzt {round(avail)} W)" + (f" · spätestens {latest}" if latest else "")

    # ------------------------------------------------------------ Standby
    async def _standby(self, now) -> None:
        p = self._settings()
        today = now.date().isoformat()
        mins = now.hour * 60 + now.minute
        items = [e for e in p.get("kw_standby_items") or [] if e]
        # wieder an (auch, wenn abgeschaltet wurde: was Hauswerk ausgeschaltet hat, kommt zurück)
        off = parse_hm(p.get("kw_standby_off") or "23:30")
        night = in_window(mins, p.get("kw_standby_off") or "23:30", p.get("kw_standby_back") or "06:30")
        if self.sb_off and (not night or not p.get("kw_standby_on")) and self.sb_day.get("back") != today:
            for eid in list(self.sb_off):
                await self._switch(eid, True)
            self.log.add("appliance", "Standby: Steckdosen wieder an", ", ".join(self._name(e) for e in self.sb_off), module="kraftwerk")
            self.sb_off = []
            self.sb_day["back"] = today
            return
        if not p.get("kw_standby_on") or not items:
            return
        # Wer nachts von Hand wieder einschaltet, bleibt an
        for eid in list(self.sb_off):
            s = self.hass.states.get(eid)
            if s is not None and s.state == "on":
                self.sb_off.remove(eid)
        if night and self.sb_day.get("off") != (today if mins >= off else (now - timedelta(days=1)).date().isoformat()):
            self.sb_day["off"] = today if mins >= off else (now - timedelta(days=1)).date().isoformat()
            self.sb_day.pop("back", None)
            limit = float(p.get("kw_standby_max") or 10)
            done, busy = [], []
            for eid in items:
                s = self.hass.states.get(eid)
                if s is None or s.state != "on":
                    continue
                w = self.dev_power(eid)
                if w is not None and w > limit:
                    busy.append(f"{self._name(eid)} ({round(w)} W)")
                    continue
                await self._switch(eid, False)
                self.sb_off.append(eid)
                if w is not None:
                    self.sb_w[eid] = round(w, 1)
                done.append(self._name(eid))
            if done or busy:
                self.log.add("appliance", f"Standby aus: {len(done)} Steckdose{'n' if len(done) != 1 else ''}",
                             " · ".join(x for x in [", ".join(done), f"in Betrieb, bleibt an: {', '.join(busy)}" if busy else ""] if x), module="kraftwerk")

    # ------------------------------------------------------------ Akku schützen
    def fc_entity(self) -> str | None:
        p = self._settings()
        if p.get("kw_fc_tomorrow"):
            return p["kw_fc_tomorrow"]
        for st in self.hass.states.async_all("sensor"):
            e = st.entity_id
            if "energy_production_tomorrow" in e or ("tomorrow" in e and ("solcast" in e or "forecast" in e) and "energy" in e) or "prognose_morgen" in e:
                return e
        return None

    async def _protect(self, now) -> None:
        p = self._settings()
        if not p.get("kw_protect_on"):
            if self.protect.get("active") and p.get("kw_protect_number"):
                await self._set_reserve(p["kw_protect_number"], float(p.get("kw_protect_normal") or 10))
            self.protect = {}
            return
        today = now.date().isoformat()
        at = parse_hm(p.get("kw_protect_at") or "20:00")
        if now.hour * 60 + now.minute < at or self.protect.get("day") == today:
            return
        eid = self.fc_entity()
        st = self.hass.states.get(eid) if eid else None
        fc = forecast_kwh(st.state if st else None, st.attributes.get("unit_of_measurement") if st else None)
        self.protect["day"] = today
        if fc is None:
            self.protect.update(fc=None, why="keine Solar-Prognose für morgen gefunden")
            return
        limit = float(p.get("kw_protect_kwh") or 3)
        num = p.get("kw_protect_number")
        bad = fc < limit
        self.protect.update(fc=round(fc, 1), at=now.timestamp())
        if bad:
            high = float(p.get("kw_protect_high") or 50)
            if num:
                await self._set_reserve(num, high)
            self.protect.update(active=True, why=f"morgen nur {fc:.1f} kWh Solar erwartet")
            txt = f"Morgen nur ca. {fc:.1f} kWh Solar erwartet (Grenze {limit:g} kWh). " + (
                f"Akku-Reserve auf {high:g} % gesetzt – der Speicher hält Strom für morgen zurück." if num else
                "Große Verbraucher besser auf übermorgen legen.")
            self.haus.notify("kw_protect", "power", "Akku geschont – trüber Tag morgen", txt, actions=[{"title": "Gesehen", "do": "ack"}])
            self.log.add("appliance", "Akku schützen: Reserve hoch" if num else "Akku schützen: trüber Tag morgen", txt, module="kraftwerk")
        else:
            if self.protect.get("active") and num:
                await self._set_reserve(num, float(p.get("kw_protect_normal") or 10))
                self.log.add("appliance", "Akku schützen: Reserve wieder normal", f"morgen ca. {fc:.1f} kWh Solar erwartet", module="kraftwerk")
            self.haus.clear("kw_protect")
            self.protect.update(active=False, why=f"morgen ca. {fc:.1f} kWh Solar – genug")

    async def _set_reserve(self, eid: str, value: float) -> None:
        dom = eid.split(".")[0]
        await self.hass.services.async_call(dom, "set_value", {"entity_id": eid, "value": value}, blocking=False, context=self._ctx)

    # ------------------------------------------------------------ Status
    def status(self) -> dict[str, Any]:
        p = self._settings()
        rules = []
        for r in p.get("kw_surplus") or []:
            rid = r.get("id") or r.get("entity")
            st = self._rs.get(rid) or {}
            s = self.hass.states.get(r.get("entity") or "")
            state = ("off" if r.get("off") else "manual" if st.get("manual") else "done" if st.get("done")
                     else "on" if st.get("by_us") else "wait")
            rules.append({"id": rid, "name": r.get("name") or self._name(r.get("entity") or ""), "entity": r.get("entity"), "mode": r.get("mode") or "run",
                          "state": state, "why": st.get("why") or "", "min_today": round((st.get("run_s") or 0) / 60),
                          "is_on": s is not None and s.state == "on"})
        hours = ((parse_hm(p.get("kw_standby_back") or "06:30") - parse_hm(p.get("kw_standby_off") or "23:30")) % 1440) / 60
        w = sum(self.sb_w.get(e, 0) for e in p.get("kw_standby_items") or [])
        items = [{"entity": e, "name": self._name(e), "w": self.sb_w.get(e), "off": e in self.sb_off} for e in p.get("kw_standby_items") or []]
        return {"now": self.now, "rules": rules,
                "standby": {"on": bool(p.get("kw_standby_on")), "items": items, "off_now": len(self.sb_off), "kwh_year": round(w * hours * 365 / 1000, 1) if w else None},
                "protect": {**self.protect, "on": bool(p.get("kw_protect_on")), "entity": self.fc_entity()}}
