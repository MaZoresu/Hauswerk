"""Putzwerk: Saugroboter (z. B. Roborock) mit eigener Garage.

Putzwerk zeigt den Roboter samt Akku, Status, letzter Reinigung und Verbrauchsmaterial und bedient ihn (Start, Pause,
zur Station, finden). Hat der Roboter eine Garage mit Antrieb (z. B. Aqara Rollo-Antrieb E1), öffnet Putzwerk sie vor
dem Start und schließt sie, wenn der Roboter wieder in der Station steht. Startet der Roboter aus der App oder nach
Zeitplan bei geschlossener Garage, hält Putzwerk ihn kurz an, öffnet die Garage und lässt ihn dann weiterfahren.

Räume kommen von der Karte des Roboters (Roborock: roborock.get_maps). Jede Fahrt – auch aus der App oder nach Zeitplan –
wird erkannt; über den Sensor „Aktueller Raum“ merkt sich Putzwerk, welcher Raum wann zuletzt gereinigt wurde, und zeigt
je Raum eine Ampel nach dem eingestellten Ziel („alle 3 Tage“). Einzelne Räume lassen sich mit einem Tipp reinigen.

Geräte werden nur nach Zuteilung genutzt (Einstellungen › Putzwerk); ohne Garage entfällt die Garagen-Steuerung.
"""
from __future__ import annotations

import asyncio
import logging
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
from . import geraet

_LOGGER = logging.getLogger(__name__)

BAD = ("unavailable", "unknown", None)
PW_DEFAULTS: dict[str, Any] = {
    "pw_vacuum": None,          # Saugroboter (vacuum.*)
    "pw_garage": None,          # Garage des Roboters (cover bzw. Schalter); leer = keine Garagen-Steuerung
    "pw_garage_auto": True,     # vor dem Start öffnen, nach der Rückkehr schließen
    "pw_garage_wait": 25,       # Sekunden warten, bis die Garage offen ist (falls sie keine Rückmeldung gibt)
    "pw_garage_close": 60,      # Sekunden in der Station, bevor die Garage schließt
    "pw_garage_catch": True,    # Start aus der App / nach Zeitplan bei geschlossener Garage: anhalten, öffnen, weiter
    "pw_garage_close_out": True,  # nach dem Ausfahren wieder schließen, zur Rückfahrt öffnen
    "pw_garage_out_delay": 60,  # … so viele Sekunden nach dem Losfahren
    "pw_garage_power": True,    # Station ohne Strom bzw. Roboter verlässt die Station: Garage öffnen
    "pw_auto": False,           # fällige Räume von selbst reinigen
    "pw_auto_mode": "away",     # away = wenn niemand zu Hause ist · time = zur Startzeit
    "pw_auto_from": 9,          # frühestens (Stunde)
    "pw_auto_to": 18,           # spätestens beginnen (Stunde)
    "pw_auto_days": [0, 1, 2, 3, 4, 5],  # Wochentage (0 = Montag)
    "pw_auto_away_min": 15,     # so lange muss das Haus leer sein
    "pw_auto_home_stop": True,  # kommt jemand heim: zurück in die Station (nur bei Automatik-Fahrten)
    "pw_auto_vacation": False,  # auch im Urlaub
    "pw_out_total_s": 11,       # „Rausfahren“: so viele Sekunden nach dem Startbefehl hält er an (Wischpad nass machen) – inkl. Abdocken
    "pw_names": {},             # eigene Bezeichnungen
    "pw_dock_room": None,
    "pw_layout": {},            # Grundriss nach Plan: {Karte: {"rooms": {Segment: [[x0, y0, x1, y1], …]}}} in Roboter-Koordinaten (mm)       # Raum, in dem die Station steht (Grundriss); leer = nicht einzeichnen
    "pw_days": 3,               # Ziel: jeden Raum alle … Tage
    "pw_rooms": {},             # je Raum ("EG:16"): eigener Name, eigenes Ziel in Tagen, aus
}
DAY = 86400
OUT_PAUSE_TRIES = 3  # „Pause“ beim Rausfahren so oft senden, bis er wirklich steht
OUT_PAUSE_CHECK_S = 3.0  # so lange auf „pausiert“ warten, bevor erneut gesendet wird
OUT_UNDOCK_S = 8.0  # Abdocken dauert, bevor er aus der Station rollt (Roborock meldet „saugt“ schon vorher)
PENDING_S = 300                 # ein Befehl aus Putzwerk zählt für die Fahrt, die innerhalb von 5 Minuten beginnt
# Statuswerte, an denen die Rückfahrt zu erkennen ist – bei der Raumreinigung meldet der Roboter oft nie „fährt zurück“
RETURN_STATUS = ("returning_home", "returning", "back_to_home", "going_to_dock", "docking", "return_to_dock")
# in der Station, aber noch beschäftigt (Absaugen, Mopp waschen, Nachjustieren) – Tor noch nicht schließen
DOCK_BUSY = ("emptying_the_bin", "docking", "washing_the_mop", "washing_mop", "drying", "drying_the_mop", "returning_home", "going_to_wash_the_mop")
CLOSE_RETRY_S = 180             # Schließen erst nach 3 Min. erneut senden, falls das Tor noch offen meldet
MAPS_TTL = 3600
RUNS_KEEP = 400
MIN_DWELL = 90                  # so lange (s) muss er in einem Raum saugen, damit der Raum zählt – Durchfahren zählt nicht
APP_FULL_MIN = 10               # ohne Raumsensor: Fahrt aus der App ab 10 Min. zählt für die ganze Karte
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
    "room": (("current_room",), r"_(aktueller_raum|current_room)$"),
    "charging": (("charging",), r"_(ladestatus|charging)$"),
}
CONSUMABLES = [("main_brush", "Hauptbürste", 300), ("side_brush", "Seitenbürste", 200), ("filter", "Filter", 150), ("sensor", "Sensoren reinigen", 30)]


def _norm(s: Any) -> str:
    s = str(s or "").lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "", s)


def due_state(last: float | None, days: float, now: float) -> dict[str, Any]:
    """Ampel je Raum: ok · bald · fällig · überfällig (ab dem Doppelten) · nie."""
    if not last:
        return {"st": "never", "age_d": None}
    age = max(0.0, (now - last) / DAY)
    r = age / max(0.25, days)
    return {"st": "ok" if r < 0.8 else "soon" if r < 1 else "due" if r < 2 else "over", "age_d": round(age, 2)}


def week(runs: list[dict[str, Any]], now: float, tz_off: float = 0) -> list[dict[str, Any]]:
    """Fahrten der letzten 7 Tage (heute zuletzt), je Tag mit Beginn/Ende in Stunden (Ortszeit)."""
    out = []
    today = int((now + tz_off) // DAY)
    for d in range(today - 6, today + 1):
        lo, hi = d * DAY - tz_off, (d + 1) * DAY - tz_off
        rs = []
        for r in runs:
            t1 = r.get("t") or now
            t0 = r.get("t0") or (t1 - 60 * float(r.get("min") or 0))
            if t1 < lo or t0 >= hi:
                continue
            rs.append({"h0": round(max(0.0, (t0 - lo) / 3600), 2), "h1": round(min(24.0, (t1 - lo) / 3600), 2), "err": bool(r.get("err")), "open": not r.get("t")})
        out.append({"day": d, "date": dt_util.utc_from_timestamp(lo + 43200).date().isoformat(), "runs": rs})
    return out


_f = geraet.num  # gemeinsamer Zahl-Umwandler (geraet.py)


def map_geo(md: Any, max_pts: int = 400) -> dict[str, Any]:
    """Station, Roboter und Fahrspur aus den Kartendaten der Roborock-Integration (MapData) – in denselben Koordinaten
    wie die Räume. Die Fahrspur wird gleichmäßig ausgedünnt (höchstens max_pts Punkte), Teilstücke bleiben getrennt."""
    def pt(p: Any) -> list[int] | None:
        x, y = (_f(getattr(p, "x", None)), _f(getattr(p, "y", None))) if p is not None else (None, None)
        return [round(x), round(y)] if x is not None and y is not None else None

    out: dict[str, Any] = {"dock": pt(getattr(md, "charger", None)), "bot": pt(getattr(md, "vacuum_position", None)), "path": []}
    path = getattr(md, "path", None)
    segs = getattr(path, "path", None) if path is not None else None
    if isinstance(segs, (list, tuple)):
        segs = [s2 for s2 in segs if isinstance(s2, (list, tuple))]
        if segs and not isinstance(segs[0], (list, tuple)):
            segs = [segs]
        total = sum(len(s2) for s2 in segs)
        step = max(1, -(-total // max_pts))
        for s2 in segs:
            pts = [pt(p) for i, p in enumerate(s2) if i % step == 0 or i == len(s2) - 1]
            pts = [p for p in pts if p]
            if len(pts) > 1:
                out["path"].append(pts)
    return out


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
        self._pending: dict[str, Any] | None = None   # Raumreinigung bzw. Start aus Putzwerk
        self._maps_ts = 0.0
        self._opened_at = 0.0
        self._closed_at = 0.0               # letzter Schließ-Befehl (nicht mehrfach senden)
        self._quiet_until = 0.0     # nach einer Einstellung (Wischen, Saugstärke): kurze Zustandssprünge sind kein Start
        self._cleaning_since: float | None = None   # seit wann er (wieder) unterwegs saugt
        self._nopower_since: float | None = None    # Station meldet keinen Strom
        self._auto_run = False      # die laufende Fahrt hat die Automatik gestartet
        self._prep = False          # „Rausfahren“: steht vor der Station und wartet aufs nasse Wischpad       # letzter Öffnen-Befehl: kein zweites Antippen, Schließen frühestens danach + x s
        haus.extra_status["putzwerk"] = self.status

    # ------------------------------------------------------------ Speicher
    async def async_load(self) -> None:
        stored = await self._store.async_load()
        first = stored is None
        stored = stored or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in PW_KEYS})
        self._persist = stored.get("persist") or {}
        for k in ("shapes", "shapes_src", "rects", "rects_src"):  # Kartenbild-Auswertung von 2027.1.7/1.8 – andere Bedeutung
            self._persist.pop(k, None)
        run = self._persist.get("run")
        self._run = run if isinstance(run, dict) and run.get("start") else None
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
        self.hass.async_create_task(self.async_maps())
        # nach einem Neustart: läuft gerade eine Fahrt, die wir nicht kennen – bzw. ist eine gemerkte schon vorbei?
        st = self._st(self.settings.get("pw_vacuum"))
        if st is not None and st.state not in BAD:
            if st.state == "cleaning":
                self._cleaning_since = dt_util.utcnow().timestamp()
            if st.state in ("cleaning", "returning", "paused") and self._run is None:
                self._start_run("app")
            elif st.state in ("docked", "idle") and self._run is not None:
                await self._finished()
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
        if "pw_vacuum" in changed:
            self._persist.pop("maps", None)
            self._maps_ts = 0.0
            self.hass.async_create_task(self.async_maps(force=True))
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
        p = self.parts()
        ids = [x for x in (self.settings.get("pw_vacuum"), self.settings.get("pw_garage"), p.get("room"), p.get("status"), p.get("end")) if x]
        self._state_unsub = async_track_state_change_event(self.hass, ids, self._on_state) if ids else None

    def _open_recent(self) -> bool:
        """Öffnen wurde gerade erst angetippt – das Tor meldet sich evtl. noch nicht als offen."""
        return dt_util.utcnow().timestamp() - self._opened_at < float(self.settings.get("pw_garage_wait") or 25) + 30

    def _garage_open(self) -> bool | None:
        st = self._st(self.settings.get("pw_garage"))
        if self._open_recent():
            return True
        if st is None or st.state in BAD:
            return None
        return st.state in ("open", "opening", "on")

    async def _garage(self, open_: bool, why: str, force: bool = False) -> None:
        g = self.settings.get("pw_garage")
        if not g:
            return
        now = dt_util.utcnow().timestamp()
        if open_:
            st = self._st(g)
            if self._open_recent() or (st is not None and st.state in ("open", "opening", "on")):
                return  # nur einmal antippen
            self._opened_at = now
            self._docked_since = now
            self._closed_at = 0.0
        else:
            st = self._st(g)
            # von Hand immer senden: manche Motoren (z. B. Aqara-Vorhangmotor) melden nach dem Öffnen fälschlich „zu“
            if st is not None and st.state in ("closed", "closing", "off") and not force:
                return  # schon zu bzw. fährt zu
            if now - self._closed_at < CLOSE_RETRY_S and not force:
                return  # Tor meldet sich noch als offen – Befehl ist unterwegs, nicht erneut senden
            self._closed_at = now
        self._g_cmd = (now, open_)
        dom = g.split(".")[0]
        if dom == "cover":
            await self.hass.services.async_call("cover", "open_cover" if open_ else "close_cover", {"entity_id": g}, blocking=False, context=self._ctx)
        else:
            await self.hass.services.async_call("homeassistant", "turn_on" if open_ else "turn_off", {"entity_id": g}, blocking=False, context=self._ctx)
        self.log.add("info", f"{self._name(g)} {'öffnet' if open_ else 'schließt'}", why, module="putzwerk")
        self._event(f"Garage {'öffnet' if open_ else 'schließt'} – {why}")

    async def _garage_moved(self, old, new) -> None:
        """Bewegung des Tors, die nicht von Putzwerk kam, mit Auslöser ins Protokoll (App/Taster, Automation, Benutzer)."""
        if old is None or old.state in BAD or new.state in BAD or old.state == new.state:
            return
        op = {"opening": True, "open": True, "on": True, "closing": False, "closed": False, "off": False}
        if new.state not in op:
            return
        to_open = op[new.state]
        # nur der Beginn einer Bewegung zählt (opening → open ist dieselbe Fahrt)
        if old.state in op and op[old.state] == to_open:
            return
        ctx = new.context
        cmd = getattr(self, "_g_cmd", None)
        if (ctx is not None and ctx.id == self._ctx.id) or (cmd and cmd[1] == to_open and dt_util.utcnow().timestamp() - cmd[0] < 120):
            return  # von Putzwerk – steht schon im Protokoll
        src = "von außen – Aqara-App, Taster oder das Gerät selbst"
        if ctx is not None and ctx.parent_id:
            for st in self.hass.states.async_all(("automation", "script")):
                if st.context is not None and st.context.id == ctx.parent_id:
                    src = f"durch {'Automation' if st.entity_id.startswith('automation.') else 'Skript'} „{st.name}“"
                    break
            else:
                src = "durch eine Automation, ein Skript oder eine Integration"
        elif ctx is not None and ctx.user_id:
            user = None
            try:
                user = await self.hass.auth.async_get_user(ctx.user_id)
            except Exception:  # noqa: BLE001
                pass
            src = f"von Hand in Home Assistant ({user.name})" if user is not None and user.name else "von Hand in Home Assistant"
        g = self.settings.get("pw_garage")
        what = "geöffnet" if to_open else "geschlossen"
        self.log.add("info", f"{self._name(g)} {what} – nicht von Putzwerk", src, module="putzwerk")
        self._event(f"Garage {what} – {src}")

    def _open_learned(self) -> float | None:
        """Gelernte Öffnungsdauer der Garage (Median der letzten Fahrten, an denen sie „offen“ gemeldet hat)."""
        d = sorted(x for x in self._persist.get("garage_open_s") or [] if isinstance(x, (int, float)) and x > 0)
        return d[len(d) // 2] if d else None

    async def _wait_open(self) -> None:
        """Warten, bis die Garage offen meldet – höchstens pw_garage_wait Sekunden. Meldet der Motor nur „öffnet“ und dann nichts
        mehr (Funkmeldung verloren), reicht die gelernte Öffnungsdauer plus 3 Sekunden."""
        limit = float(self.settings.get("pw_garage_wait") or 25)
        learned = self._open_learned()
        waited = 0.0
        moving = False
        while waited < limit:
            st = self._st(self.settings.get("pw_garage"))
            pos = st.attributes.get("current_position") if st is not None else None
            if st is not None and (st.state in ("open", "on") or (isinstance(pos, (int, float)) and pos >= 90)):
                if waited >= 1:  # nur echte Fahrten lernen (nicht, wenn sie schon offen war)
                    hist = (self._persist.get("garage_open_s") or [])[-4:] + [round(waited, 1)]
                    self._persist["garage_open_s"] = hist
                    self._save()
                return
            if st is not None and st.state == "opening":
                moving = True
                if learned is not None and waited >= learned + 3:
                    self._event(f"Garage meldet weiter „öffnet“ – nach {waited:.0f} s losgefahren (sonst {learned:.0f} s)")
                    return
            elif moving and st is not None and st.state not in BAD:
                # Motor ist stehen geblieben, meldet aber nicht „offen“ (Stellung falsch kalibriert) – trotzdem weiter
                if not self._persist.get("garage_misreport"):
                    self._persist["garage_misreport"] = True
                    self.log.add("warning", f"{self._name(self.settings.get('pw_garage'))} meldet nach dem Öffnen „{st.state}“",
                                 "Stellung des Motors neu einlernen (z. B. in der Aqara-App); Hauswerk geht vom offenen Tor aus", module="putzwerk")
                    self._save()
                await asyncio.sleep(2)
                return
            await asyncio.sleep(1)
            waited += 1

    # ------------------------------------------------------------ Räume und Karten
    async def async_maps(self, force: bool = False) -> list[dict[str, Any]]:
        """Karten mit Räumen vom Roboter holen (Roborock) und merken – so stehen sie auch nach einem Neustart sofort da."""
        vac = self.settings.get("pw_vacuum")
        now = dt_util.utcnow().timestamp()
        if not vac or (not force and now - self._maps_ts < MAPS_TTL and self._persist.get("maps")):
            return self._persist.get("maps") or []
        self._maps_ts = now
        has = getattr(self.hass.services, "has_service", None)
        if has and not has("roborock", "get_maps"):
            return self._persist.get("maps") or []
        try:
            res = await self.hass.services.async_call("roborock", "get_maps", {"entity_id": vac}, blocking=True, return_response=True)
        except Exception:  # noqa: BLE001 - anderer Hersteller bzw. Roboter gerade nicht erreichbar
            return self._persist.get("maps") or []
        maps = []
        for m in ((res or {}).get(vac) or {}).get("maps") or []:
            rooms = {str(k): str(v) for k, v in (m.get("rooms") or {}).items()}
            maps.append({"name": str(m.get("name") or f"Karte {m.get('flag', '')}").strip(), "flag": m.get("flag"), "rooms": rooms})
        if maps and maps != self._persist.get("maps"):
            self._persist["maps"] = maps
            self._save()
            self.haus_push()
        return self._persist.get("maps") or []

    def _robo_mapdata(self) -> Any:
        """Kartendaten (MapData) der Roborock-Integration in Home Assistant: Station, Roboter, Fahrspur. Nur lesen."""
        vac = self.settings.get("pw_vacuum")
        try:
            ent = er.async_get(self.hass).async_get(vac) if vac else None
            if ent is None or ent.platform != "roborock":
                return None
            entry = self.hass.config_entries.async_get_entry(ent.config_entry_id) if ent.config_entry_id else None
            rd = getattr(entry, "runtime_data", None)
            coords: list[Any] = []
            for name in ("v1", "a01", "b01", "coordinators"):
                v = getattr(rd, name, None)
                coords += list(v.values()) if isinstance(v, dict) else list(v) if isinstance(v, (list, tuple)) else []
            norm = lambda x: re.sub(r"[^a-z0-9]", "", str(x or "").lower())  # noqa: E731
            uid = norm(ent.unique_id)

            def duid(c: Any) -> str:
                for path in (("duid",), ("_duid",), ("duid_slug",), ("roborock_device_info", "device", "duid"), ("device", "duid"), ("_device", "duid")):
                    o = c
                    for a in path:
                        o = getattr(o, a, None)
                    if isinstance(o, str) and o:
                        return norm(o)
                return ""

            pick = [c for c in coords if duid(c) and duid(c) in uid] or (coords if len(coords) == 1 else [])
            for c in pick:
                for path in (("properties_api",), ("device", "v1_properties"), ("_device", "v1_properties"), ("traits",), ()):
                    o = c
                    for a in path:
                        o = getattr(o, a, None) if o is not None else None
                    md = getattr(getattr(o, "map_content", None), "map_data", None) if o is not None else None
                    if md is not None:
                        return md
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Roborock-Kartendaten nicht lesbar", exc_info=True)
        return None

    def _map_sync(self) -> None:
        """Station und Fahrspur der aktiven Karte übernehmen (Station merken, Fahrspur nach der Fahrt merken)."""
        md = self._robo_mapdata()
        m = self._active_map()
        if md is None or not m:
            self._map_live = None
            return
        g = map_geo(md)
        self._map_live = {"map": m, **g}
        st = self._st(self.settings.get("pw_vacuum"))
        store = self._persist.setdefault("mapgeo", {}).setdefault(m, {})
        changed = False
        if g["dock"] and st is not None and st.state in ("docked", "idle") and store.get("dock") != g["dock"]:
            store["dock"] = g["dock"]
            changed = True
        if g["path"] and st is not None and st.state in ("docked", "idle") and store.get("path") != g["path"]:
            store["path"] = g["path"]
            store["t"] = round(dt_util.utcnow().timestamp())
            changed = True
        if changed:
            self._save()

    def _active_map(self) -> str | None:
        maps = self._persist.get("maps") or []
        s = self._st(self.parts().get("map"))
        if s is not None and s.state not in BAD and any(m["name"] == s.state for m in maps):
            return s.state
        return maps[0]["name"] if len(maps) == 1 else (s.state if s is not None and s.state not in BAD else None)

    def _room_name(self, key: str, robot: str | None = None) -> str:
        own = ((self.settings.get("pw_rooms") or {}).get(key) or {}).get("name")
        if isinstance(own, str) and own.strip():
            return own.strip()
        if robot is None:
            mp, _, seg = key.partition(":")
            robot = next((m["rooms"].get(seg) for m in self._persist.get("maps") or [] if m["name"] == mp), None) or key
        m = re.fullmatch(r"room\s*(\d+)", robot.strip(), re.I)
        return f"Raum {m.group(1)}" if m else robot

    def rooms(self) -> list[dict[str, Any]]:
        """Alle Räume aller Karten mit Ziel, zuletzt gereinigt und Ampel."""
        now = dt_util.utcnow().timestamp()
        cfg = self.settings.get("pw_rooms") or {}
        last = self._persist.get("last") or {}
        active = self._active_map()
        out = []
        for m in self._persist.get("maps") or []:
            for seg, robot in m["rooms"].items():
                key = f"{m['name']}:{seg}"
                c = cfg.get(key) or {}
                days = _f(c.get("days")) or _f(self.settings.get("pw_days")) or 3
                out.append({"key": key, "map": m["name"], "seg": seg, "robot": robot, "name": self._room_name(key, robot), "days": days,
                            "off": bool(c.get("off")), "last": last.get(key), "here": m["name"] == active, **due_state(last.get(key), days, now)})
        return out

    def _room_key(self, text: str | None) -> str | None:
        """Text des Sensors „Aktueller Raum“ → Raum auf der aktiven Karte."""
        if not text or text in BAD:
            return None
        n = _norm(text)
        active = self._active_map()
        for r in self.rooms():
            if r["map"] == active and n in (_norm(r["robot"]), _norm(r["name"])):
                return r["key"]
        return None

    def _start_run(self, src: str, rooms: list[str] | None = None, repeat: int = 1) -> None:
        now = dt_util.utcnow().timestamp()
        self._run = {"start": now, "rooms": list(rooms or []), "visited": [], "dwell": {}, "cur": None, "src": src, "map": self._active_map(), "repeat": repeat}
        self._persist["run"] = self._run
        self._visit(now)
        self._save()

    def _visit(self, now: float | None = None) -> None:
        """Zeit je Raum zählen, solange er saugt. Ein Raum gilt als besucht ab MIN_DWELL Sekunden – Durchfahren zählt nicht."""
        run = self._run
        if not run:
            return
        now = now or dt_util.utcnow().timestamp()
        dwell = run.setdefault("dwell", {})
        cur = run.get("cur")
        if cur and cur[0]:
            dwell[cur[0]] = round(dwell.get(cur[0], 0) + max(0.0, now - cur[1]), 1)
        st = self._st(self.settings.get("pw_vacuum"))
        rs = self._st(self.parts().get("room"))
        key = self._room_key(rs.state if rs is not None else None) if st is not None and st.state == "cleaning" else None
        run["cur"] = [key, now] if key else None
        before = list(run.get("visited") or [])
        run["visited"] = before + [k for k, v in dwell.items() if v >= MIN_DWELL and k not in before]
        if run["visited"] != before:
            self._save()

    async def async_clean_rooms(self, keys: list[str], by: str | None = None, repeat: int = 1) -> str | None:
        """Ausgewählte Räume reinigen. Liegen sie auf einer anderen Karte, wird die Karte vorher gewechselt (nur in der Station)."""
        vac = self.settings.get("pw_vacuum")
        rooms = {r["key"]: r for r in self.rooms()}
        keys = [k for k in dict.fromkeys(keys) if k in rooms]
        if not vac or not keys:
            return "Kein Raum gewählt"
        mp = rooms[keys[0]]["map"]
        keys = [k for k in keys if rooms[k]["map"] == mp]
        st = self._st(vac)
        if mp != self._active_map():
            sel = self.parts().get("map")
            if not sel:
                return f"Karte {mp} ist nicht aktiv"
            if st is not None and st.state not in ("docked", "idle", "charging"):
                return f"Karte {mp} lässt sich nur in der Station wechseln"
            await self.hass.services.async_call("select", "select_option", {"entity_id": sel, "option": mp}, blocking=True, context=self._ctx)
            for _ in range(20):
                s = self._st(sel)
                if s is not None and s.state == mp:
                    break
                await asyncio.sleep(1)
            await asyncio.sleep(2)
        g = self.settings.get("pw_garage")
        if g and self.settings.get("pw_garage_auto", True) and not self._garage_open():
            self._busy = "Garage öffnet …"
            await self._garage(True, "vor dem Start")
            await self._wait_open()
            self._busy = None
        repeat = max(1, min(3, int(repeat or 1)))
        self._pending = {"rooms": keys, "ts": dt_util.utcnow().timestamp(), "src": "hauswerk", "repeat": repeat}
        if self._run is not None and not self._run.get("rooms"):
            self._run["rooms"] = keys
        segs = [int(rooms[k]["seg"]) if rooms[k]["seg"].isdigit() else rooms[k]["seg"] for k in keys]
        await self.hass.services.async_call("vacuum", "send_command", {"entity_id": vac, "command": "app_segment_clean", "params": [{"segments": segs, "repeat": repeat}]},
                                            blocking=False, context=self._ctx)
        names = ", ".join(rooms[k]["name"] for k in keys)
        rep = f" · {repeat}×" if repeat > 1 else ""
        self.log.add("info", f"{self._name(vac)} reinigt {names}{rep}", by, module="putzwerk")
        self._event(f"Raumreinigung: {names}{rep}")
        self.haus_push()
        return None

    # ------------------------------------------------------------ Bedienen
    async def async_cmd(self, action: str, by: str | None = None, data: dict | None = None) -> None:
        vac = self.settings.get("pw_vacuum")
        g = self.settings.get("pw_garage")
        auto = g and self.settings.get("pw_garage_auto", True)
        if action in ("garage_open", "garage_close"):
            await self._garage(action == "garage_open", f"von Hand{f' · {by}' if by else ''}", force=True)
            return
        if not vac:
            return
        if action == "start":
            if auto and not self._garage_open():
                self._busy = "Garage öffnet …"
                await self._garage(True, "vor dem Start")
                await self._wait_open()
                self._busy = None
            self._pending = {"rooms": [], "ts": dt_util.utcnow().timestamp(), "src": "hauswerk"}
            await self.hass.services.async_call("vacuum", "start", {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)} startet", by, module="putzwerk")
        elif action == "out":
            await self._drive_out(by)
            return
        elif action in ("pause", "stop", "locate"):
            await self.hass.services.async_call("vacuum", action, {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)}: {({'pause': 'Pause', 'stop': 'Stopp', 'locate': 'wird gesucht'})[action]}", by, module="putzwerk")
        elif action == "home":
            if auto and not self._garage_open():
                await self._garage(True, "Rückfahrt")
            await self.hass.services.async_call("vacuum", "return_to_base", {"entity_id": vac}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)} fährt zur Station", by, module="putzwerk")
        elif action == "fan" and data and data.get("fan"):
            self._quiet_until = dt_util.utcnow().timestamp() + 60
            await self.hass.services.async_call("vacuum", "set_fan_speed", {"entity_id": vac, "fan_speed": data["fan"]}, blocking=False, context=self._ctx)
        elif action == "select" and data and data.get("entity") and data.get("option"):
            if data["entity"] not in self.parts().values() or not data["entity"].startswith("select."):
                return
            self._quiet_until = dt_util.utcnow().timestamp() + 60
            await self.hass.services.async_call("select", "select_option", {"entity_id": data["entity"], "option": data["option"]}, blocking=False, context=self._ctx)
            self.log.add("info", f"{self._name(vac)}: {self._ha_name(data['entity'])} → {data['option']}", by, module="putzwerk")
        self.haus_push()

    async def _drive_out(self, by: str | None = None) -> None:
        """Rausfahren: Garage auf, Roboter fährt ein Stück aus der Station und hält an – Wischpad nass machen, dann „Reinigen“."""
        vac = self.settings.get("pw_vacuum")
        st = self._st(vac)
        if not vac or st is None or st.state not in ("docked", "idle"):
            return
        g = self.settings.get("pw_garage")
        self._busy = "Fährt raus …"
        self.haus_push()
        try:
            if g and self.settings.get("pw_garage_auto", True) and not self._garage_open():
                await self._garage(True, "Rausfahren")
                await self._wait_open()
            self._prep = True
            self._pending = {"rooms": [], "ts": dt_util.utcnow().timestamp(), "src": "hauswerk"}
            t0 = dt_util.utcnow().timestamp()
            await self.hass.services.async_call("vacuum", "start", {"entity_id": vac}, blocking=False, context=self._ctx)
            for _ in range(30):  # warten, bis er losfährt
                s = self._st(vac)
                if s is not None and s.state == "cleaning":
                    break
                await asyncio.sleep(1)
            # feste Zeit ab dem Startbefehl (Abdocken inklusive) – so hält er jedes Mal an derselben Stelle
            total = max(3.0, min(60.0, float(self.settings.get("pw_out_total_s") or 11)))
            await asyncio.sleep(max(0.0, total - (dt_util.utcnow().timestamp() - t0)))
            # anhalten – nur, wenn er noch fährt (nicht, wenn inzwischen jemand anders eingegriffen hat). Während er noch abdockt bzw.
            # gerade losrollt, überhört der Roboter „Pause“ manchmal: prüfen und bis zu dreimal wiederholen.
            for attempt in range(OUT_PAUSE_TRIES):
                s = self._st(vac)
                if s is None or s.state != "cleaning":
                    break
                if attempt:
                    self._event(f"Anhalten wiederholt ({attempt + 1}.)")
                try:
                    await self.hass.services.async_call("vacuum", "pause", {"entity_id": vac}, blocking=True, context=self._ctx)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Putzwerk: Anhalten beim Rausfahren fehlgeschlagen: %s", err)
                for _ in range(int(OUT_PAUSE_CHECK_S * 2)):
                    await asyncio.sleep(0.5)
                    s = self._st(vac)
                    if s is None or s.state != "cleaning":
                        break
            else:
                s = self._st(vac)
                if s is not None and s.state == "cleaning":
                    self.log.add("info", f"{self._name(vac)} hält nicht an", "Rausfahren: „Pause“ dreimal ohne Wirkung – bitte von Hand anhalten", module="putzwerk")
        finally:
            self._busy = None
        self.log.add("info", f"{self._name(vac)} fährt raus", f"Wischpad nass machen, dann Reinigung starten{f' · {by}' if by else ''}", module="putzwerk")
        self._event("Rausgefahren – Wischpad nass machen")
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
            if new.state in BAD:  # nicht erreichbar bzw. Neustart: Fahrt bleibt offen
                return
            self.hass.async_create_task(self._on_vacuum(old.state if old is not None and old.state not in BAD else None, new.state, restart=old is None or old.state in BAD))
        elif new.entity_id == self.parts().get("room"):
            self._visit()
        elif new.entity_id in (self.parts().get("status"), self.parts().get("end")):
            self.hass.async_create_task(self._return_check())
        else:
            if new.entity_id == self.settings.get("pw_garage"):
                self.hass.async_create_task(self._garage_moved(old, new))
            self.hass.async_create_task(self.async_evaluate())

    async def _on_vacuum(self, old: str | None, new: str, restart: bool = False) -> None:
        g = self.settings.get("pw_garage")
        auto = g and self.settings.get("pw_garage_auto", True)
        now = dt_util.utcnow().timestamp()
        if old != new and old is not None:
            self._event(f"Zustand: {STATE_TXT.get(old, old)} → {STATE_TXT.get(new, new)}")
        if now < self._quiet_until and old in ("docked", "idle") and new != "docked" and self._pending is None and self._run is None:
            # kurz nach einer Einstellung meldet der Roboter manchmal kurz einen anderen Zustand – kein Start, Tor bleibt zu
            self.log.add("info", f"{self._name(self.settings.get('pw_vacuum'))}: {STATE_TXT.get(new, new)} nach Einstellung – nicht als Start gewertet",
                         module="putzwerk")
            return
        moving = ("cleaning", "returning")
        # Start aus der App bzw. nach Zeitplan bei geschlossener Garage: anhalten, öffnen, weiter
        if new == "cleaning" and old not in moving and old not in ("paused",) and self._run is None:
            pend = self._pending if self._pending and now - self._pending["ts"] < PENDING_S else None
            self._pending = None
            self._start_run("hauswerk" if pend else "app", pend["rooms"] if pend else [], (pend or {}).get("repeat", 1))
            self._event("Reinigung gestartet" + ("" if pend else " (App, Taste oder Zeitplan)"))
            if auto and self._garage_open() is False and self._busy is None and not restart:
                vac = self.settings["pw_vacuum"]
                real = True
                chg = self.parts().get("charging")
                if chg:  # echter Start: er verlässt das Ladegerät. Lädt er nach 3 s noch, war es nur ein Zustandssprung in der Station.
                    await asyncio.sleep(3)
                    cs, vs = self._st(chg), self._st(vac)
                    real = not (cs is not None and cs.state == "on" and vs is not None and vs.state in ("cleaning", "docked"))
                    if not real:
                        self.log.add("info", f"{self._name(vac)} meldet „saugt“, lädt aber noch – kein Start, Tor bleibt zu", module="putzwerk")
                if not real:
                    pass
                elif self.settings.get("pw_garage_catch", True):
                    self._busy = "Garage öffnet …"
                    await self.hass.services.async_call("vacuum", "pause", {"entity_id": vac}, blocking=False, context=self._ctx)
                    await self._garage(True, "Start aus der App bzw. Zeitplan")
                    await self._wait_open()
                    self._busy = None
                    # nur weiterfahren lassen, wenn er wirklich angehalten wurde (nicht nach einem kurzen Zustandssprung in der Station)
                    s2 = self._st(vac)
                    if s2 is not None and s2.state == "paused":
                        await self.hass.services.async_call("vacuum", "start", {"entity_id": vac}, blocking=False, context=self._ctx)
                else:
                    await self._garage(True, "Start aus der App bzw. Zeitplan")
        if self._prep and (new == "docked" or (new == "cleaning" and old == "paused")):
            self._prep = False
        self._visit(now)
        if new == "error" and self._run is not None and not self._run.get("err"):
            self._run["err"] = (self._st(self.settings["pw_vacuum"]).attributes.get("status") if self._st(self.settings["pw_vacuum"]) is not None else None) or "Fehler"
        if new != "cleaning":
            self._cleaning_since = None
        elif old != "cleaning" or self._cleaning_since is None:
            self._cleaning_since = now
        if new == "returning" and auto and self._garage_open() is False:
            await self._garage(True, "Rückfahrt")
        # verlässt die Station ohne Start (z. B. Station ohne Strom): Tor sofort auf
        if (old == "docked" and new not in ("docked", "cleaning") and auto and self.settings.get("pw_garage_power", True)
                and self._garage_open() is False):
            await self._garage(True, "Roboter verlässt die Station")
        if new == "docked":
            self._docked_since = now
            if self._run:
                await self._finished()
        else:
            self._docked_since = None
            if new == "idle" and self._run:
                await self._finished()
        await self.async_evaluate()

    def _run_over(self) -> str | None:
        """Fährt er zurück, obwohl der Roboter noch „saugt“ meldet? Bei der Raumreinigung bleibt der Zustand bis zur Ankunft
        auf „saugt“; zu erkennen ist die Rückfahrt am Status („fährt zurück“) oder am neuen Reinigungsende."""
        st = self._st(self.settings.get("pw_vacuum"))
        if st is None or st.state not in ("cleaning", "returning"):
            return None
        p = self.parts()
        stat = self._st(p.get("status"))
        if stat is not None and stat.state in RETURN_STATUS:
            return "Rückfahrt"
        end = self._st(p.get("end"))
        t = dt_util.parse_datetime(end.state) if end is not None and end.state not in BAD else None
        run = self._run
        if t is not None and run and t.timestamp() >= run["start"] + 30 and dt_util.utcnow().timestamp() - t.timestamp() < 900:
            return "Reinigung fertig – Rückfahrt"
        return None

    async def _return_check(self) -> None:
        why = self._run_over()
        g = self.settings.get("pw_garage")
        if why and g and self.settings.get("pw_garage_auto", True) and self._garage_open() is False and self._busy is None:
            await self._garage(True, why)
        await self.async_evaluate()

    async def _finished(self) -> None:
        """Reinigung beendet: Räume gutschreiben, ins Fahrtenbuch und melden (Räume, Fläche, Dauer)."""
        p = self.parts()
        now = dt_util.utcnow().timestamp()
        area = _f(self._st(p.get("area")).state) if self._st(p.get("area")) is not None else None
        mins = _f(self._st(p.get("time")).state) if self._st(p.get("time")) is not None else None
        self._visit(now)
        run = self._run or {}
        self._run = None
        self._persist.pop("run", None)
        t0 = run.get("start")
        if mins is None and t0:
            mins = (now - t0) / 60
        if not t0 or now - t0 < 60:  # kurzes Antippen ist keine Fahrt
            self._save()
            return
        # gutschreiben: Räume, in denen er wirklich gesaugt hat (Sensor „Aktueller Raum“, ab 90 s);
        # ohne Raumsensor die geplanten Räume bzw. bei längerer Fahrt aus der App die ganze Karte
        if p.get("room"):
            credit = list(dict.fromkeys(run.get("visited") or []))
            if run.get("rooms"):
                credit = [k for k in credit if k in run["rooms"]]
        elif run.get("err"):
            credit = []
        else:
            credit = list(run.get("rooms") or []) or ([r["key"] for r in self.rooms() if r["map"] == (run.get("map") or self._active_map()) and not r["off"]]
                                                     if now - t0 >= APP_FULL_MIN * 60 else [])
        if not credit and now - t0 < 300 and not area:
            self._save()  # kurzer Zustandssprung bzw. abgebrochener Start: keine Fahrt
            return
        last = self._persist.setdefault("last", {})
        for k in credit:
            last[k] = round(now)
        runs = [r for r in self._persist.get("runs") or [] if r.get("t", 0) >= now - 400 * DAY]
        runs.append({"t0": round(t0) if t0 else None, "t": round(now), "area": area, "min": round(mins) if mins is not None else None,
                     "rooms": credit, "src": run.get("src") or "app", "err": run.get("err") or ""})
        self._persist["runs"] = runs[-RUNS_KEEP:]
        self._save()
        names = ", ".join(self._room_name(k) for k in credit) if credit and len(credit) <= 6 else (f"{len(credit)} Räume" if credit else "")
        txt = " · ".join(x for x in (names, f"{area:.0f} m²".replace(".", ",") if area else "", f"{mins:.0f} Min." if mins else "") if x)
        self.haus.notify("pw_done", "vacuum", f"{self._name(self.settings['pw_vacuum'])} fertig", txt or "zurück in der Station", actions=[{"title": "Gesehen", "do": "ack"}])
        self.log.add("info", f"{self._name(self.settings['pw_vacuum'])} fertig", txt, module="putzwerk")
        self._event(f"Fertig{' – ' + txt if txt else ''}")

    async def _async_tick(self, _now=None) -> None:
        self.haus.status_dirty("putzwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        if dt_util.utcnow().timestamp() - self._maps_ts >= MAPS_TTL:
            self.hass.async_create_task(self.async_maps())
        if self._run is not None and dt_util.utcnow().timestamp() - self._run["start"] > 6 * 3600:
            self._run = None  # Zustand kam nie zurück
            self._persist.pop("run", None)
        self._visit()
        self._map_sync()
        self.hass.async_create_task(self._shapes_refresh())
        await self.async_evaluate()

    async def async_evaluate(self) -> None:
        self.haus.status_dirty("putzwerk")  # Status im Panel beim nächsten Abruf neu berechnen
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
            delay = float(self.settings.get("pw_garage_close") or 60)
            # noch beschäftigt (Absaugen, Nachjustieren): Wartezeit beginnt erst danach
            sb = self._st(self.parts().get("status"))
            if sb is not None and sb.state in DOCK_BUSY:
                self._docked_since = now
            # frühestens x s nach dem Öffnen und x s nach der Ankunft; nach einem Start hat der Roboter Zeit zum Losfahren
            # Zurückgekehrt (seit dem Öffnen draußen gewesen): nur die eingestellte Zeit ab der Ankunft.
            # Sonst (Tor gerade für einen Start geöffnet, er steht noch drin): ihm Zeit zum Losfahren lassen.
            back = self._docked_since > self._opened_at
            guard = delay if back else max(delay, float(self.settings.get("pw_garage_wait") or 25) + 120)
            if (g and self.settings.get("pw_garage_auto", True) and self._garage_open() and self._busy is None and self._run is None
                    and now - self._docked_since >= delay and now - self._opened_at >= guard):
                await self._garage(False, "Roboter in der Station")
            # Station ohne Strom: der Roboter fährt gleich von selbst heraus – Tor vorher öffnen
            p0 = self.parts()
            stat = self._st(p0.get("status"))
            chg = self._st(p0.get("charging"))
            bat = _f(self._st(p0.get("battery")).state) if self._st(p0.get("battery")) is not None else _f(st.attributes.get("battery_level"))
            nopower = (stat is not None and stat.state in ("charger_disconnected", "charging_problem")) or (
                chg is not None and chg.state == "off" and bat is not None and bat < 100)
            if nopower:
                self._nopower_since = self._nopower_since or now
                if (now - self._nopower_since >= 20 and g and self.settings.get("pw_garage_auto", True) and self.settings.get("pw_garage_power", True)
                        and self._garage_open() is False and "nopower" not in self._active):
                    self._active.add("nopower")
                    await self._garage(True, "Station ohne Strom – Roboter fährt gleich heraus")
                    self.haus.notify("pw_power", "vacuum_alarm", "Saugroboter-Station ohne Strom", f"{self._name(g)} ist offen, damit {self._name(vac)} herausfahren kann", actions=[{"title": "Gesehen", "do": "ack"}])
            else:
                self._nopower_since = None
                if "nopower" in self._active:
                    self._active.discard("nopower")
                    self.haus.clear("pw_power")
        else:
            self._docked_since = None
            self._nopower_since = None
            # nach dem Ausfahren wieder schließen (zur Rückfahrt öffnet es wieder)
            od = max(15.0, float(self.settings.get("pw_garage_close") or 60))  # eine Zeit für beides: nach dem Ausfahren und nach der Rückkehr
            gst = self._st(g)
            over = self._run_over()
            if (over and g and self.settings.get("pw_garage_auto", True) and self._busy is None and self._garage_open() is False):
                await self._garage(True, over)  # Rückfahrt verpasst (Meldung kam ohne Zustandswechsel) – jetzt öffnen
            if (st.state == "cleaning" and not over and g and self.settings.get("pw_garage_auto", True) and self.settings.get("pw_garage_close_out", True)
                    and not self._prep and self._busy is None and self._cleaning_since is not None
                    and now - self._cleaning_since >= od and now - self._opened_at >= od
                    and gst is not None and gst.state in ("open", "on")):
                await self._garage(False, "Roboter ist ausgefahren – öffnet zur Rückfahrt")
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
        self._live(st, errs)
        await self._auto(st, errs)

    async def _auto(self, st, errs: list[str]) -> None:
        """Automatik: fällige Räume reinigen – wenn niemand zu Hause ist (bzw. ab der Startzeit), höchstens einmal am Tag."""
        s = self.settings
        h = self.haus
        if self._auto_run and self._run is not None and s.get("pw_auto_home_stop", True) and s.get("pw_auto_mode", "away") == "away" \
                and not getattr(h, "away", True) and st.state == "cleaning":
            self._auto_run = False
            self.log.add("info", f"{self._name(s['pw_vacuum'])}: jemand ist heimgekommen – zurück in die Station", module="putzwerk")
            await self.async_cmd("home", "Automatik")
            return
        if st.state == "docked":
            self._auto_run = False
        if not s.get("pw_auto") or st.state != "docked" or errs or self._busy or self._run is not None:
            return
        local = dt_util.now()
        today = local.date().isoformat()
        if self._persist.get("auto_day") == today or local.weekday() not in (s.get("pw_auto_days") or []):
            return
        if not (int(s.get("pw_auto_from", 9)) <= local.hour < int(s.get("pw_auto_to", 18))):
            return
        if getattr(h, "vacation", False) and not s.get("pw_auto_vacation"):
            return
        if h.settings.get("guest") or h.settings.get("party"):
            return
        if s.get("pw_auto_mode", "away") == "away" and not (getattr(h, "away", False) and getattr(h, "away_for", 0) >= float(s.get("pw_auto_away_min") or 0) * 60):
            return
        p = self.parts()
        bat = _f(self._st(p.get("battery")).state) if self._st(p.get("battery")) is not None else _f(st.attributes.get("battery_level"))
        if bat is not None and bat < 50:
            return
        due = [r for r in self.rooms() if r["here"] and not r["off"] and r["st"] in ("due", "over", "never")]
        if not due:
            return
        self._persist["auto_day"] = today
        self._save()
        self._auto_run = True
        why = "niemand zu Hause" if s.get("pw_auto_mode", "away") == "away" else f"ab {int(s.get('pw_auto_from', 9))} Uhr"
        self.log.add("info", f"{self._name(s['pw_vacuum'])} reinigt automatisch", f"{', '.join(r['name'] for r in due)} · {why}", module="putzwerk")
        await self.async_clean_rooms([r["key"] for r in due], by="Automatik")

    def _live(self, st, errs: list[str]) -> None:
        """Live-Kachel auf dem iPhone: solange er unterwegs ist – Raum, Fortschritt der Räume, Akku."""
        live = getattr(self.haus, "live", None)
        if live is None:
            return
        vac = self.settings["pw_vacuum"]
        if st.state not in ("cleaning", "returning", "paused", "error") and not self._busy:
            self.haus.live_end("pw")
            return
        p = self.parts()
        rs = self._st(p.get("room"))
        key = self._room_key(rs.state if rs is not None else None)
        room = self._room_name(key) if key else None
        run = self._run or {}
        bat = _f(self._st(p.get("battery")).state) if self._st(p.get("battery")) is not None else _f(st.attributes.get("battery_level"))
        if errs:
            msg = "braucht Hilfe: " + ", ".join(errs)
        elif self._busy:
            msg = self._busy
        elif st.state == "paused":
            msg = "Wischpad nass machen – dann Reinigung starten" if self._prep else "pausiert"
        elif st.state == "returning":
            msg = "fährt zur Station"
        else:
            msg = f"saugt · {room}" if room else "saugt"
        rooms = run.get("rooms") or []
        done = len([k for k in run.get("visited") or [] if k in rooms])
        live("pw", "vacuum", self._name(vac), msg, progress=done if rooms else None, progress_max=len(rooms) if rooms else None,
             critical=f"{bat:.0f} %" if bat is not None else None, icon="mdi:robot-vacuum", color="#0891b2",
             url="/hauswerk/putzwerk/saugroboter", gap=300, phase="error" if errs else st.state)

    # ------------------------------------------------------------ Verlauf
    def _event(self, text: str) -> None:
        now = round(dt_util.utcnow().timestamp())
        ev = [x for x in self._persist.get("events") or [] if now - x["t"] < 7 * 86400]
        if ev and ev[-1]["x"] == text and now - ev[-1]["t"] < 120:
            return  # gleiche Meldung gerade eben – nicht doppelt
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
        now = dt_util.utcnow().timestamp()
        wk = [r for r in runs if r["t"] >= now - 7 * DAY]
        rooms = self.rooms()
        rmap = {r["key"]: r["name"] for r in rooms}
        self._visit()
        run = self._run
        prog = None
        if run and run.get("rooms"):
            prog = round(100 * len([x for x in run["visited"] if x in run["rooms"]]) / max(1, len(run["rooms"])))
        rs = self._st(p.get("room"))
        active = self._active_map()
        imgs = self._images()
        img = next((e for e in imgs if active and e.endswith("_" + _norm(active)) ), None) or next((e for e in imgs if not e.endswith("_custom")), None) or (imgs[0] if imgs else None)
        off = dt_util.now().utcoffset()
        due = [r for r in rooms if not r["off"] and r["st"] in ("due", "over")]
        return {
            "configured": True, "entity": vac, "name": self._name(vac), "state": st.state if st is not None else None,
            "state_txt": STATE_TXT.get(st.state if st is not None else "unknown", st.state if st is not None else "–"),
            "status": val("status"), "battery": num("battery") if num("battery") is not None else _f(a.get("battery_level")),
            "fan": a.get("fan_speed"), "fans": a.get("fan_speed_list") or [], "error": val("error"), "dock_error": val("dock_error"),
            "busy": self._busy, "prep": bool(self._prep and st is not None and st.state in ("paused", "idle", "cleaning")), "mop": val("mop") == "on" if p.get("mop") else None, "water_box": val("water_box") == "on" if p.get("water_box") else None,
            "water_short": val("water_short") == "on" if p.get("water_short") else None,
            "last": {"start": val("start"), "end": val("end"), "area": num("area"), "min": num("time")},
            "totals": {"count": num("count"), "area": num("total_area"), "hours": num("total_time")},
            "consumables": cons, "selects": sel, "dnd": p.get("dnd"),
            "garage": {"entity": g, "name": self._name(g), "state": gst.state if gst is not None else None, "open": self._garage_open(),
                       "auto": bool(self.settings.get("pw_garage_auto", True)),
                       "close_out": bool(self.settings.get("pw_garage_close_out", True))} if g else None,
            "week": {"runs": len(wk), "area": round(sum(r.get("area") or 0 for r in wk), 1), "min": round(sum(r.get("min") or 0 for r in wk)),
                     "err": sum(1 for r in wk if r.get("err")), "days": week(runs + ([{"t0": run["start"]}] if run else []), now, off.total_seconds() if off else 0)},
            "runs": [{**r, "names": [rmap.get(k, k) for k in r.get("rooms") or []]} for r in runs[-10:]], "events": (self._persist.get("events") or [])[-30:], "parts": p,
            "rooms": rooms, "maps": [m["name"] for m in self._persist.get("maps") or []], "active_map": active, "days": _f(self.settings.get("pw_days")) or 3,
            "room_now": rs.state if rs is not None and rs.state not in BAD else None, "room_key": self._room_key(rs.state if rs is not None else None), "dock_room": self.settings.get("pw_dock_room"), "layout": self.settings.get("pw_layout") or {},
            "run": {"rooms": run.get("rooms") or [], "visited": run.get("visited") or [], "src": run.get("src"), "prog": prog, "start": run.get("start"),
                    "repeat": run.get("repeat", 1)} if run else None,
            "map_img": img, "images": imgs, "due": [r["name"] for r in due], "geo": self._geo(imgs), "mapgeo": self._mapgeo(), "tiles": self._persist.get("tiles") or {},
            "auto": {"on": bool(self.settings.get("pw_auto")), "today": self._persist.get("auto_day") == dt_util.now().date().isoformat(),
                     "running": self._auto_run},
        }

    def _mapgeo(self) -> dict[str, Any]:
        """Je Karte: Station und letzte Fahrspur (gemerkt); auf der aktiven Karte unterwegs der Roboter und die Spur live."""
        out = {k: dict(v) for k, v in (self._persist.get("mapgeo") or {}).items() if isinstance(v, dict)}
        live = getattr(self, "_map_live", None)
        st = self._st(self.settings.get("pw_vacuum"))
        if live and st is not None and st.state not in ("docked", "idle"):
            o = out.setdefault(live["map"], {})
            if live.get("bot"):
                o["bot"] = live["bot"]
            if live.get("path"):
                o["path"], o["live"] = live["path"], True
        return out

    def _geo_images(self, imgs: list[str]) -> dict[str, str]:
        """Je Karte das Kartenbild mit Raumangaben (z. B. „Robiboter EG_custom“)."""
        out: dict[str, str] = {}
        extra = [st.entity_id for st in self.hass.states.async_all("image") if isinstance(st.attributes.get("rooms"), dict)]
        pool = list(dict.fromkeys([f"{e}_custom" for e in imgs] + extra + imgs))
        for m in self._persist.get("maps") or []:
            n = _norm(m["name"])
            cand = [e for e in pool if n and (_norm(e).endswith(n + "custom") or _norm(e).endswith(n))]
            for e in sorted(cand, key=lambda x: not x.endswith("_custom")):
                st = self.hass.states.get(e)
                if st is not None and isinstance(st.attributes.get("rooms"), dict) and st.attributes.get("rooms"):
                    out[m["name"]] = e
                    break
        return out

    def _map_path(self, m: str) -> list:
        """Fahrspur, die im Kartenbild dieser Karte liegt: auf der aktiven Karte vollständig aus den Kartendaten, sonst die gemerkte."""
        if m == self._active_map():
            md = self._robo_mapdata()
            if md is not None:
                return map_geo(md, max_pts=50000)["path"]
        return ((self._persist.get("mapgeo") or {}).get(m) or {}).get("path") or []

    async def _shapes_refresh(self) -> None:
        """Kacheln der Räume (Rechteck um die echte Fläche) aus den Kartenbildern (Farbe je Raum) – nur neu, wenn sich ein Bild geändert hat, höchstens alle 10 Min."""
        now = dt_util.utcnow().timestamp()
        if now - getattr(self, "_shapes_ts", 0.0) < 600:
            return
        self._shapes_ts = now
        geo = self._geo(self._images())
        src = self._persist.setdefault("tiles_src", {})
        store = self._persist.setdefault("tiles", {})
        changed = False
        for m, eid in self._geo_images(self._images()).items():
            st = self.hass.states.get(eid)
            cal = st.attributes.get("calibration_points") if st is not None else None
            if not cal or m not in geo:
                continue
            stamp = f"v3|{st.last_changed.isoformat()}|{sorted(geo[m].items())}"  # v3: kräftige Farben, Fahrspur ausgeblendet
            if src.get(m) == stamp and m in store:
                continue
            data = await self._image_bytes(eid)
            if not data:
                continue
            try:
                res = await self.hass.async_add_executor_job(self._shapes_calc, data, cal, geo[m], self._map_path(m))
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Raumformen aus %s nicht lesbar", eid, exc_info=True)
                continue
            if res:
                store[m], src[m] = res, stamp
                changed = True
        if changed:
            self._save()
            self.haus.status_dirty("putzwerk")

    @staticmethod
    def _shapes_calc(data: bytes, cal: list, rooms: dict, path: list | None = None) -> dict:
        from io import BytesIO  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        from . import grundriss  # noqa: PLC0415
        with Image.open(BytesIO(data)) as im:
            return grundriss.shapes(im, cal, rooms, path=path)

    async def _image_bytes(self, eid: str) -> bytes | None:
        try:
            comp = self.hass.data.get("image")
            ent = comp.get_entity(eid) if comp is not None and hasattr(comp, "get_entity") else None
            if ent is None:
                return None
            return await ent.async_image()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Kartenbild %s nicht lesbar", eid, exc_info=True)
            return None

    def _geo(self, imgs: list[str]) -> dict[str, dict[str, list[float]]]:
        """Lage der Räume je Karte (Rechteck in Roboter-Koordinaten) – aus den Kartenbildern mit Raumangaben
        (z. B. „Robiboter EG_custom“ mit Attribut rooms: {16: Room(x0, y0, x1, y1, …)})."""
        out: dict[str, dict[str, list[float]]] = {}
        # Die Bilder mit Raumangaben kommen oft aus einer eigenen Integration (z. B. „Roborock Custom Map“) und hängen
        # nicht am Gerät des Roboters: daher alle Bilder mit Attribut „rooms“ – zuerst die zum Kartenbild passenden (…_custom).
        extra = [st.entity_id for st in self.hass.states.async_all("image") if isinstance(st.attributes.get("rooms"), dict)]
        pool = list(dict.fromkeys([f"{e}_custom" for e in imgs] + extra + imgs))
        for m in self._persist.get("maps") or []:
            n = _norm(m["name"])
            cand = [e for e in pool if n and (_norm(e).endswith(n + "custom") or _norm(e).endswith(n))]
            for e in sorted(cand, key=lambda x: not x.endswith("_custom")):
                st = self.hass.states.get(e)
                rooms = st.attributes.get("rooms") if st is not None else None
                if not isinstance(rooms, dict) or not rooms:
                    continue
                g: dict[str, list[float]] = {}
                for seg, r in rooms.items():
                    get = (lambda k, r=r: r.get(k)) if isinstance(r, dict) else (lambda k, r=r: getattr(r, k, None))
                    vals = [_f(get(k)) for k in ("x0", "y0", "x1", "y1")]
                    if all(v is not None for v in vals) and vals[2] > vals[0] and vals[3] > vals[1]:
                        g[str(seg)] = [round(v) for v in vals]
                if g:
                    out[m["name"]] = g
                    break
        return out

    def _images(self) -> list[str]:
        """Kartenbilder am Gerät des Roboters (image.*)."""
        vac = self.settings.get("pw_vacuum")
        try:
            reg = er.async_get(self.hass)
            ent = reg.async_get(vac)
            if ent is not None and ent.device_id:
                return sorted(x.entity_id for x in er.async_entries_for_device(reg, ent.device_id) if x.entity_id.startswith("image."))
        except Exception:  # noqa: BLE001
            pass
        return []


SERVICE_PLAN = "grundriss_nach_plan"


def async_setup_services(hass: HomeAssistant, pw: "Putzwerk") -> None:
    """Aktion „Grundriss nach Plan“: genaue Räume (Außenwände) je Karte setzen oder entfernen."""
    import voluptuous as vol  # noqa: PLC0415
    from homeassistant.core import SupportsResponse  # noqa: PLC0415

    from .const import DOMAIN  # noqa: PLC0415

    if hass.services.has_service(DOMAIN, SERVICE_PLAN):
        return
    rect = vol.All([vol.Coerce(float)], vol.Length(min=4, max=4))
    schema = vol.Schema({
        vol.Required("karte"): vol.All(str, vol.Length(min=1, max=40)),
        vol.Optional("raeume"): vol.Any(None, vol.All({vol.Coerce(str): vol.All([rect], vol.Length(min=1, max=6))}, vol.Length(max=60))),
    })

    async def _handle(call) -> dict[str, Any]:
        lay = {k: v for k, v in (pw.settings.get("pw_layout") or {}).items()}
        m, rooms = call.data["karte"], call.data.get("raeume")
        if rooms:
            lay[m] = {"rooms": {str(k): [[round(x) for x in r] for r in v] for k, v in rooms.items()}}
        else:
            lay.pop(m, None)
        await pw.async_save_settings({"pw_layout": lay}, by="Aktion Grundriss nach Plan")
        return {"karte": m, "raeume": len(rooms or {}), "entfernt": not rooms}

    hass.services.async_register(DOMAIN, SERVICE_PLAN, _handle, schema=schema, supports_response=SupportsResponse.OPTIONAL)
