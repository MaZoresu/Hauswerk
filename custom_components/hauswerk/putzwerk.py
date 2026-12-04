"""Putzwerk: Saugroboter (z. B. Roborock) mit eigener Garage.

Putzwerk zeigt den Roboter samt Akku, Status, letzter Reinigung und Verbrauchsmaterial und bedient ihn (Start, Pause,
zur Station, finden). Hat der Roboter eine Garage mit Antrieb (z. B. Aqara Rollo-Antrieb E1), öffnet Putzwerk sie vor
dem Start und schließt sie, wenn der Roboter wieder in der Station steht. Startet der Roboter aus der App oder nach
Zeitplan bei geschlossener Garage, hält Putzwerk ihn kurz an, öffnet die Garage und lässt ihn dann weiterfahren.

Geräte werden nur nach Zuteilung genutzt (Einstellungen › Putzwerk); ohne Garage entfällt die Garagen-Steuerung.
"""
from __future__ import annotations

import asyncio
import re
from datetime import timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CLEAN_STORAGE_KEY
from .core import Haus
from .log import Protokoll, log_settings

BAD = ("unavailable", "unknown", None)
PW_DEFAULTS: dict[str, Any] = {
    "pw_vacuum": None,          # Saugroboter (vacuum.*)
    "pw_garage": None,          # Garage des Roboters (cover bzw. Schalter); leer = keine Garagen-Steuerung
    "pw_garage_auto": True,     # vor dem Start öffnen, nach der Rückkehr schließen
    "pw_garage_wait": 25,       # Sekunden warten, bis die Garage offen ist (falls sie keine Rückmeldung gibt)
    "pw_garage_close": 60,      # Sekunden in der Station, bevor die Garage schließt
    "pw_garage_catch": True,    # Start aus der App / nach Zeitplan bei geschlossener Garage: anhalten, öffnen, weiter
    "pw_names": {},             # eigene Bezeichnungen
}
PW_KEYS = set(PW_DEFAULTS)
STATE_TXT = {"cleaning": "Saugt", "docked": "In der Station", "returning": "Fährt zur Station", "idle": "Bereit", "paused": "Pausiert",
             "error": "Fehler", "unavailable": "Nicht erreichbar", "unknown": "Unbekannt"}
# Entitäten am Gerät des Roboters: Schlüssel -> (Übersetzungsschlüssel der Integration, Muster im Entitätsnamen)
PARTS = {
    "status": (("status",), r"_status$"),
    "battery": (("battery",), r"_(batterie|battery)$"),
    "error": (("vacuum_error",), r"_(staubsauger_fehler|vacuum_error)$"),
    "dock_error": (("dock_error",), r"_dock.*(fehler|error)$"),
    "area": (("cleaning_area",), r"(?<!gesamter)(?<!total)_(reinigungsbereich|cleaning_area)$"),
    "time": (("cleaning_time",), r"(?<!total)_(reinigungszeit|cleaning_time)$"),
    "start": (("last_clean_start",), r"_(letzter_reinigungsbeginn|last_clean_start)$"),
    "end": (("last_clean_end",), r"_(letztes_reinigungsende|last_clean_end)$"),
    "count": (("clean_count", "total_cleaning_count"), r"_(gesamtzahl_reinigungen|clean_count|total_cleaning_count)$"),
    "total_area": (("total_cleaning_area",), r"_(gesamter_reinigungsbereich|total_cleaning_area)$"),
    "total_time": (("total_cleaning_time",), r"_(gesamtreinigungszeit|total_cleaning_time)$"),
    "main_brush": (("main_brush_time_left",), r"_(verbleibende_zeit_der_hauptburste|main_brush_time_left)$"),
    "side_brush": (("side_brush_time_left",), r"_(verbleibende_zeit_der_seitenburste|side_brush_time_left)$"),
    "filter": (("filter_time_left",), r"_(verbleibende_filterzeit|filter_time_left)$"),
    "sensor": (("sensor_time_left",), r"_(verbleibende_sensorzeit|sensor_time_left)$"),
    "mop": (("mop_attached",), r"_(mopp_angebracht|mop_attached)$"),
    "water_box": (("water_box_attached",), r"_(wasserkasten_angebracht|water_box_attached)$"),
    "water_short": (("water_shortage",), r"_(wasserknappheit|water_shortage)$"),
    "mop_mode": (("mop_mode",), r"_(mopp_modus|mop_mode)$"),
    "mop_intensity": (("mop_intensity",), r"_(wisch_intensitat|mop_intensity)$"),
    "map": (("selected_map",), r"_(ausgewahlte_karte|selected_map)$"),
    "dnd": (("dnd_switch",), r"_(bitte_nicht_storen|dnd_switch)$"),
}
CONSUMABLES = [("main_brush", "Hauptbürste", 300), ("side_brush", "Seitenbürste", 200), ("filter", "Filter", 150), ("sensor", "Sensoren reinigen", 30)]


def _f(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class Putzwerk:
    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, CLEAN_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(PW_DEFAULTS)
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._state_unsub = None
        self._ctx = Context()
        self._busy: str | None = None       # „Garage öffnet …“ während eines Starts
        self._docked_since: float | None = None
        self._run: dict[str, Any] | None = None
        self._active: set[str] = set()
        haus.extra_status["putzwerk"] = self.status

    # ------------------------------------------------------------ Speicher
    async def async_load(self) -> None:
        stored = await self._store.async_load()
        first = stored is None
        stored = stored or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in PW_KEYS})
        self._persist = stored.get("persist") or {}
        self._first = first

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "persist": self._persist}

    async def async_start(self) -> None:
        self._prefill()
        self.haus.action_handlers["pw_home"] = lambda data, by: self.async_cmd("home", by)
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(seconds=15)))
        self._track()
        await self.async_evaluate()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        await self._store.async_save(self._data())

    def _prefill(self) -> None:
        """Beim allerersten Start einmal vorschlagen: der einzige Saugroboter und eine Abdeckung „Saugroboter …“ als Garage."""
        if not getattr(self, "_first", False) or self.settings.get("pw_vacuum"):
            return
        ids = getattr(self.hass.states, "async_entity_ids", None)
        vac = sorted(ids("vacuum")) if ids else []
        if len(vac) == 1:
            self.settings["pw_vacuum"] = vac[0]
            gar = [c for c in (sorted(ids("cover")) if ids else []) if any(w in f"{c} {self._ha_name(c)}".lower() for w in ("saug", "robo", "vacuum"))]
            if len(gar) == 1:
                self.settings["pw_garage"] = gar[0]
            self._save()
            self.log.add("info", "Putzwerk eingerichtet", f"{self._name(vac[0])}{' mit ' + self._name(gar[0]) if len(gar) == 1 else ''} – änderbar unter Einstellungen › Putzwerk", module="putzwerk")

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in PW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="putzwerk", old=self.settings)
        self.settings.update(settings)
        self._save()
        self._track()
        await self.async_evaluate()

    # ------------------------------------------------------------ Geräte
    def _ha_name(self, eid: str | None) -> str:
        st = self.hass.states.get(eid) if eid else None
        return (st.name if st is not None and getattr(st, "name", None) else None) or (eid or "–")

    def _name(self, eid: str | None) -> str:
        own = (self.settings.get("pw_names") or {}).get(eid or "")
        return own.strip() if isinstance(own, str) and own.strip() else self._ha_name(eid)

    def _st(self, eid: str | None):
        return self.hass.states.get(eid) if eid else None

    def parts(self) -> dict[str, str]:
        """Sensoren, Schalter und Auswahlen am Gerät des Roboters (Akku, Status, Fehler, Verbrauchsmaterial …)."""
        vac = self.settings.get("pw_vacuum")
        if not vac:
            return {}
        cands: dict[str, str | None] = {}
        try:
            reg = er.async_get(self.hass)
            ent = reg.async_get(vac)
            if ent is not None and ent.device_id:
                for x in er.async_entries_for_device(reg, ent.device_id):
                    cands[x.entity_id] = getattr(x, "translation_key", None)
        except Exception:  # noqa: BLE001 - Registry fehlt (Tests) bzw. Eintrag unbekannt
            pass
        if not cands:  # Rückfall: gleiche Kennung wie der Roboter (vacuum.s7 -> sensor.s7_…)
            prefix = vac.split(".", 1)[1] + "_"
            ids = getattr(self.hass.states, "async_entity_ids", None)
            for dom in ("sensor", "binary_sensor", "select", "switch", "number", "time"):
                for e in (ids(dom) if ids else []):
                    if e.split(".", 1)[1].startswith(prefix):
                        cands[e] = None
        out: dict[str, str] = {}
        for key, (tks, rx) in PARTS.items():
            hit = next((e for e, tk in cands.items() if tk and tk in tks), None) or next((e for e in sorted(cands) if re.search(rx, e)), None)
            if hit:
                out[key] = hit
        return out

    def _track(self) -> None:
        if self._state_unsub:
            self._state_unsub()
        ids = [x for x in (self.settings.get("pw_vacuum"), self.settings.get("pw_garage")) if x]
        self._state_unsub = async_track_state_change_event(self.hass, ids, self._on_state) if ids else None

    def _garage_open(self) -> bool | None:
        st = self._st(self.settings.get("pw_garage"))
        if st is None or st.state in BAD:
            return None
        return st.state in ("open", "opening", "on")

    async def _garage(self, open_: bool, why: str) -> None:
        g = self.settings.get("pw_garage")
        if not g:
            return
        dom = g.split(".")[0]
        if dom == "cover":
            await self.hass.services.async_call("cover", "open_cover" if open_ else "close_cover", {"entity_id": g}, blocking=False, context=self._ctx)
        else:
            await self.hass.services.async_call("homeassistant", "turn_on" if open_ else "turn_off", {"entity_id": g}, blocking=False, context=self._ctx)
        self.log.add("info", f"{self._name(g)} {'öffnet' if open_ else 'schließt'}", why, module="putzwerk")
        self._event(f"Garage {'öffnet' if open_ else 'schließt'} – {why}")

    async def _wait_open(self) -> None:
        """Warten, bis die Garage offen meldet – höchstens pw_garage_wait Sekunden."""
        limit = float(self.settings.get("pw_garage_wait") or 25)
        waited = 0.0
        while waited < limit:
            st = self._st(self.settings.get("pw_garage"))
            if st is not None and st.state in ("open", "on"):
                return
            await asyncio.sleep(1)
            waited += 1

    # ------------------------------------------------------------ Bedienen
    async def async_cmd(self, action: str, by: str | None = None, data: dict | None = None) -> None:
        vac = self.settings.get("pw_vacuum")
        g = self.settings.get("pw_garage")
        auto = g and self.settings.get("pw_garage_auto", True)
        if action in ("garage_open", "garage_close"):
            await self._garage(action == "garage_open", f"von Hand{f' · {by}' if by else ''}")
            return
        if not vac:
            return
        if action == "start":
            if auto and not self._garage_open():
                self._busy = "Garage öffnet …"
                await self._garage(True, "vor dem Start")
                await self._wait_open()
                self._busy = None
            await self.hass.services.async_call("vacuum", "start", {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)} startet", by, module="putzwerk")
        elif action in ("pause", "stop", "locate"):
            await self.hass.services.async_call("vacuum", action, {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)}: {({'pause': 'Pause', 'stop': 'Stopp', 'locate': 'wird gesucht'})[action]}", by, module="putzwerk")
        elif action == "home":
            if auto and not self._garage_open():
                await self._garage(True, "Rückfahrt")
            await self.hass.services.async_call("vacuum", "return_to_base", {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)} fährt zur Station", by, module="putzwerk")
        elif action == "fan" and data and data.get("fan"):
            await self.hass.services.async_call("vacuum", "set_fan_speed", {"entity_id": vac, "fan_speed": data["fan"]}, blocking=False, context=self._ctx)
        self.haus_push()

    def haus_push(self) -> None:
        push = getattr(self.haus, "push_status", None)
        if push:
            push()

    # ------------------------------------------------------------ Ablauf
    @callback
    def _on_state(self, event) -> None:
        new, old = event.data.get("new_state"), event.data.get("old_state")
        if new is None:
            return
        if new.entity_id == self.settings.get("pw_vacuum"):
            self.hass.async_create_task(self._on_vacuum(old.state if old is not None else None, new.state))
        else:
            self.hass.async_create_task(self.async_evaluate())

    async def _on_vacuum(self, old: str | None, new: str) -> None:
        g = self.settings.get("pw_garage")
        auto = g and self.settings.get("pw_garage_auto", True)
        now = dt_util.utcnow().timestamp()
        moving = ("cleaning", "returning")
        # Start aus der App bzw. nach Zeitplan bei geschlossener Garage: anhalten, öffnen, weiter
        if new == "cleaning" and old not in moving and old not in ("paused",):
            self._run = {"start": now}
            self._event("Reinigung gestartet")
            if auto and self._garage_open() is False and self._busy is None:
                if self.settings.get("pw_garage_catch", True):
                    vac = self.settings["pw_vacuum"]
                    self._busy = "Garage öffnet …"
                    await self.hass.services.async_call("vacuum", "pause", {"entity_id": vac}, blocking=False, context=self._ctx)
                    await self._garage(True, "Start aus der App bzw. Zeitplan")
                    await self._wait_open()
                    self._busy = None
                    await self.hass.services.async_call("vacuum", "start", {"entity_id": vac}, blocking=False, context=self._ctx)
                else:
                    await self._garage(True, "Start aus der App bzw. Zeitplan")
        if new == "returning" and auto and self._garage_open() is False:
            await self._garage(True, "Rückfahrt")
        if new == "docked":
            self._docked_since = now
            if old in moving or self._run:
                await self._finished()
        elif new != "docked":
            self._docked_since = None
        await self.async_evaluate()

    async def _finished(self) -> None:
        """Reinigung beendet: im Verlauf merken und melden (Fläche, Dauer)."""
        p = self.parts()
        area = _f(self._st(p.get("area")).state) if self._st(p.get("area")) is not None else None
        mins = _f(self._st(p.get("time")).state) if self._st(p.get("time")) is not None else None
        if mins is None and self._run:
            mins = (dt_util.utcnow().timestamp() - self._run["start"]) / 60
        self._run = None
        runs = self._persist.setdefault("runs", [])
        runs.append({"t": round(dt_util.utcnow().timestamp()), "area": area, "min": round(mins) if mins is not None else None})
        self._persist["runs"] = runs[-30:]
        self._save()
        txt = " · ".join(x for x in (f"{area:.0f} m²".replace(".", ",") if area else "", f"{mins:.0f} Min." if mins else "") if x)
        self.haus.notify("pw_done", "vacuum", f"{self._name(self.settings['pw_vacuum'])} fertig", txt or "zurück in der Station")
        self.log.add("info", f"{self._name(self.settings['pw_vacuum'])} fertig", txt, module="putzwerk")
        self._event(f"Fertig{' – ' + txt if txt else ''}")

    async def _async_tick(self, _now=None) -> None:
        await self.async_evaluate()

    async def async_evaluate(self) -> None:
        vac = self.settings.get("pw_vacuum")
        st = self._st(vac)
        now = dt_util.utcnow().timestamp()
        if st is None:
            return
        # Garage schließen, wenn der Roboter eine Weile in der Station steht
        g = self.settings.get("pw_garage")
        if st.state == "docked":
            if self._docked_since is None:
                self._docked_since = now
            if (g and self.settings.get("pw_garage_auto", True) and self._garage_open()
                    and now - self._docked_since >= float(self.settings.get("pw_garage_close") or 60) and self._busy is None):
                await self._garage(False, "Roboter in der Station")
        else:
            self._docked_since = None
        # Fehler melden
        p = self.parts()
        errs = []
        if st.state == "error":
            errs.append(st.attributes.get("status") or "Fehler")
        for key in ("error", "dock_error"):
            s = self._st(p.get(key))
            if s is not None and s.state not in BAD and s.state.lower() not in ("none", "ok", "no_error", "0", "kein fehler"):
                errs.append(f"{'Station: ' if key == 'dock_error' else ''}{s.state.replace('_', ' ')}")
        ws = self._st(p.get("water_short"))
        if ws is not None and ws.state == "on":
            errs.append("Wassertank leer")
        if errs:
            if "err" not in self._active:
                self._active.add("err")
                self.log.add("info", f"{self._name(vac)} braucht Hilfe", ", ".join(errs), module="putzwerk")
                self._event("Braucht Hilfe – " + ", ".join(errs))
            self.haus.notify("pw_err", "vacuum_alarm", f"{self._name(vac)} braucht Hilfe", ", ".join(errs), actions=[{"title": "Gesehen", "do": "ack"}])
        elif "err" in self._active:
            self._active.discard("err")
            self.haus.clear("pw_err")

    # ------------------------------------------------------------ Verlauf
    def _event(self, text: str) -> None:
        now = round(dt_util.utcnow().timestamp())
        ev = [x for x in self._persist.get("events") or [] if now - x["t"] < 7 * 86400]
        ev.append({"t": now, "x": text})
        self._persist["events"] = ev[-100:]
        self._save()

    # ------------------------------------------------------------ Status
    def status(self) -> dict[str, Any]:
        vac = self.settings.get("pw_vacuum")
        st = self._st(vac)
        if not vac:
            return {"configured": False}
        p = self.parts()
        val = lambda k: (self._st(p.get(k)).state if self._st(p.get(k)) is not None else None)  # noqa: E731
        num = lambda k: _f(val(k))  # noqa: E731
        a = st.attributes if st is not None else {}
        g = self.settings.get("pw_garage")
        gst = self._st(g)
        sel = []
        for k, label in (("mop_mode", "Wisch-Modus"), ("mop_intensity", "Wisch-Intensität"), ("map", "Karte")):
            s = self._st(p.get(k))
            if s is not None:
                sel.append({"key": k, "entity": p[k], "label": label, "state": s.state, "options": s.attributes.get("options") or []})
        cons = []
        for k, label, life in CONSUMABLES:
            h = num(k)
            if h is not None:
                cons.append({"key": k, "label": label, "hours": round(h, 1), "pct": max(0, min(100, round(h / life * 100)))})
        runs = self._persist.get("runs") or []
        week_ago = dt_util.utcnow().timestamp() - 7 * 86400
        week = [r for r in runs if r["t"] >= week_ago]
        return {
            "configured": True, "entity": vac, "name": self._name(vac), "state": st.state if st is not None else None,
            "state_txt": STATE_TXT.get(st.state if st is not None else "unknown", st.state if st is not None else "–"),
            "status": val("status"), "battery": num("battery") if num("battery") is not None else _f(a.get("battery_level")),
            "fan": a.get("fan_speed"), "fans": a.get("fan_speed_list") or [], "error": val("error"), "dock_error": val("dock_error"),
            "busy": self._busy, "mop": val("mop") == "on" if p.get("mop") else None, "water_box": val("water_box") == "on" if p.get("water_box") else None,
            "water_short": val("water_short") == "on" if p.get("water_short") else None,
            "last": {"start": val("start"), "end": val("end"), "area": num("area"), "min": num("time")},
            "totals": {"count": num("count"), "area": num("total_area"), "hours": num("total_time")},
            "consumables": cons, "selects": sel, "dnd": p.get("dnd"),
            "garage": {"entity": g, "name": self._name(g), "state": gst.state if gst is not None else None, "open": self._garage_open(),
                       "auto": bool(self.settings.get("pw_garage_auto", True))} if g else None,
            "week": {"runs": len(week), "area": round(sum(r.get("area") or 0 for r in week), 1), "min": round(sum(r.get("min") or 0 for r in week))},
            "runs": runs[-10:], "events": (self._persist.get("events") or [])[-30:], "parts": p,
        }
