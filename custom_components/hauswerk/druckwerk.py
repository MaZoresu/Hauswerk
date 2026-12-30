"""Druckwerk: 3D-Drucker (Bambu Lab, Integration „Bambu Lab“ aus HACS) mit Steckdose.

Druckwerk zeigt den laufenden Druck (Titelbild, Fortschritt, Schicht, fertig um, Temperaturen, Leistung), das AMS mit
Filament, Restmenge und Feuchte und führt ein Druckbuch: Dauer, Gewicht, Strom (aus der Leistung der Steckdose
aufsummiert) und Kosten (Strompreis aus dem Energie-Dashboard, Filament je kg). Es meldet „fertig“ (mit Titelbild),
Fehler, Pausen ohne Zutun (z. B. Filament leer), ein zu feuchtes AMS und fällige Wartung nach Druckstunden.

Auf Wunsch schaltet es die Steckdose nach dem Druck aus, sobald Düse und Bett abgekühlt sind – nie während eines
Drucks, einer Pause oder einer Trocknung im AMS.
"""
from __future__ import annotations

import re
import uuid
from datetime import timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import geraet
from .const import PRINT_STORAGE_KEY
from .core import Haus
from .log import Protokoll, log_settings

BAD = ("unavailable", "unknown", None, "")
DAY = 86400
DW_DEFAULTS: dict[str, Any] = {
    "dw_printer": None,         # Sensor „Druckstatus“ des Druckers (sensor.*_druckstatus) – daran hängen alle übrigen Entitäten
    "dw_plug": None,            # Steckdose des Druckers (switch.*)
    "dw_power": None,           # eigener Leistungssensor (leer = der an der Steckdose)
    "dw_name": "",              # eigene Bezeichnung
    "dw_off": False,            # Steckdose nach dem Druck aus, wenn abgekühlt
    "dw_off_temp": 40,          # … Düse und Bett unter … °C
    "dw_off_wait": 10,          # … frühestens … Min. nach dem Ende
    "dw_filament_price": 20.0,  # € je kg Filament
    "dw_ams_hum": 40,           # AMS zu feucht ab … % (0 = aus)
    "dw_low": 10,               # Filament fast leer unter … % (0 = aus)
    "dw_mt": True,              # Wartung nach Druckstunden
    "dw_mt_hours": {},          # je Aufgabe eigenes Intervall (Std.), 0 = aus
}
DW_KEYS = set(DW_DEFAULTS)
ACTIVE = ("running", "prepare", "pause", "slicing", "init")
RUNS_KEEP = 300
STATUS_TXT = {"running": "Druckt", "prepare": "Bereitet vor", "pause": "Pausiert", "slicing": "Slicen", "init": "Startet", "finish": "Fertig",
              "failed": "Abgebrochen", "idle": "Bereit", "offline": "Offline", "unavailable": "Nicht erreichbar", "unknown": "Unbekannt"}
# Arbeitsschritte (Sensor „Aktueller Arbeitsschritt“) – nur die häufigen, sonst Unterstriche raus
STAGE_TXT = {
    "printing": "druckt", "idle": "bereit", "auto_bed_leveling": "Bett vermessen", "heatbed_preheating": "Bett heizt",
    "sweeping_xy_mech_mode": "Resonanz messen", "changing_filament": "Filament wechseln", "m400_pause": "Pause (G-Code)",
    "paused_filament_runout": "Filament leer", "heating_hotend": "Düse heizt", "calibrating_extrusion": "Extrusion kalibrieren",
    "scanning_bed_surface": "Bett scannen", "inspecting_first_layer": "erste Schicht prüfen", "identifying_build_plate_type": "Druckplatte erkennen",
    "calibrating_micro_lidar": "Lidar kalibrieren", "homing_toolhead": "Referenzfahrt", "cleaning_nozzle_tip": "Düse reinigen",
    "checking_extruder_temperature": "Düsentemperatur prüfen", "paused_user": "von Hand pausiert", "paused_front_cover_falling": "Frontabdeckung abgefallen",
    "calibrating_extrusion_flow": "Durchfluss kalibrieren", "paused_nozzle_temperature_malfunction": "Störung Düsentemperatur",
    "paused_heat_bed_temperature_malfunction": "Störung Betttemperatur", "filament_unloading": "Filament entladen", "paused_skipped_step": "Schrittverlust",
    "filament_loading": "Filament laden", "calibrating_motor_noise": "Motorgeräusch kalibrieren", "paused_ams_lost": "AMS getrennt",
    "paused_low_fan_speed_heat_break": "Lüfter Hotend zu langsam", "paused_chamber_temperature_control_error": "Störung Druckraumtemperatur",
    "cooling_chamber": "Druckraum kühlt", "paused_user_gcode": "Pause (G-Code)", "motor_noise_showoff": "Motorgeräusch", "paused_nozzle_filament_covered_detected": "Düse mit Filament verklebt",
    "paused_cutter_error": "Störung Filamentschneider", "paused_first_layer_error": "erste Schicht fehlerhaft", "paused_nozzle_clog": "Düse verstopft",
    "offline": "offline",
}
# Entitäten am Drucker: Schlüssel -> Muster am Ende der Entitäts-ID (deutsch bzw. englisch)
PARTS = {
    "status": r"^sensor\..*_(druckstatus|print_status)$",
    "progress": r"^sensor\..*_(druckfortschritt|print_progress)$",
    "stage": r"^sensor\..*_(aktueller_arbeitsschritt|current_stage|stage)$",
    "remaining": r"^sensor\..*_(verbleibende_zeit|remaining_time)$",
    "end": r"^sensor\..*_(endzeit|end_time)$",
    "start": r"^sensor\..*_(startzeit|start_time)$",
    "layer": r"^sensor\..*_(aktuelle_schicht|current_layer)$",
    "layers": r"^sensor\..*_(gesamtzahl_der_schichten|total_layer_count|total_layers)$",
    "nozzle": r"^sensor\..*_(temperatur_der_duse|nozzle_temperature)$",
    "nozzle_t": r"^sensor\..*_(zieltemperatur_der_duse|nozzle_target_temperature|target_nozzle_temperature)$",
    "bed": r"^sensor\..*_(druckbetttemperatur|bed_temperature)$",
    "bed_t": r"^sensor\..*_(zieltemperatur_vom_druckbett|target_bed_temperature|bed_target_temperature)$",
    "chamber": r"^sensor\..*_(temperatur_im_druckraum|chamber_temperature)$",
    "task": r"^sensor\..*_(name_der_aufgabe|task_name)$",
    "weight": r"^sensor\..*_(gewicht_des_drucks|print_weight)$",
    "length": r"^sensor\..*_(drucklange|print_length)$",
    "usage": r"^sensor\..*_(gesamtnutzung|total_usage)$",
    "speed": r"^sensor\..*_(geschwindigkeitsprofil|speed_profile)$",
    "plate": r"^sensor\..*_(druckbett_typ|plate_type)$",
    "airduct": r"^sensor\..*_(luftkanalmodus|air_duct_mode|airduct_mode)$",
    "nozzle_d": r"^sensor\..*_(dusengrosse|nozzle_size)$",
    "nozzle_type": r"^sensor\..*_(dusentyp|nozzle_type)$",
    "wifi": r"^sensor\..*_(wi_fi_signal\w*|wifi_signal\w*)$",
    "hms": r"^binary_sensor\..*_(hms_fehler|hms_errors)$",
    "error": r"^binary_sensor\..*_(druckfehler|print_error)$",
    "door": r"^binary_sensor\..*_(gehausetur|door_open|door)$",
    "online": r"^binary_sensor\..*_online$",
    "light": r"^light\..*",
    "camera": r"^camera\..*",
    "cover": r"^image\..*_(titelbild|cover_image)$",
    "timelapse": r"^sensor\..*_(letzter_zeitraffer|last_timelapse|timelapse)$",
    "pause": r"^button\..*_(pause|pausieren|anhalten)$",
    "resume": r"^button\..*_(resume|fortsetzen)$",
    "stop": r"^button\..*_(stop|stopp|abbrechen)$",
}
AMS_RX = {
    "humidity": r"^sensor\..*_ams_(\d+)_(luftfeuchtigkeit|humidity)$",
    "hum_idx": r"^sensor\..*_ams_(\d+)_(index_der_luftfeuchtigkeit|humidity_index)$",
    "temp": r"^sensor\..*_ams_(\d+)_(temperatur|temperature)$",
    "drying": r"^binary_sensor\..*_ams_(\d+)_(trocknen|drying)$",
    "dry_left": r"^sensor\..*_ams_(\d+)_(verbleibende_trocknungszeit|remaining_drying_time)$",
}
SLOT_RX = r"^sensor\..*_ams_(\d+)_(slot|tray)_(\d+)$"
EXT_RX = r"^sensor\..*_externalspool_\w+$"
# Wartung nach Druckstunden (Gesamtnutzung): Schlüssel, Aufgabe, Intervall in Stunden
MAINT = [("plate", "Druckplatte reinigen", 50), ("rods", "Führungsstangen reinigen und ölen", 200), ("nozzle", "Düse und Hotend prüfen", 300),
         ("fans", "Lüfter und Filter reinigen", 400), ("belts", "Riemenspannung prüfen", 500)]


_f = geraet.num  # gemeinsamer Zahl-Umwandler (geraet.py)


def stage_text(stage: str | None) -> str:
    if not stage or stage in BAD:
        return ""
    return STAGE_TXT.get(stage, str(stage).replace("_", " "))


def fault_pause(stage: str | None) -> bool:
    """Pause, die der Drucker selbst ausgelöst hat (Filament leer, Störung …) – nicht von Hand bzw. per G-Code."""
    s = str(stage or "")
    return s.startswith("paused_") and s not in ("paused_user", "paused_user_gcode")


def hum_level(pct: float | None, limit: float) -> str:
    """Feuchte-Ampel für das AMS: ok · knapp (ab 75 % der Grenze) · feucht."""
    if pct is None or not limit:
        return "?"
    return "wet" if pct >= limit else "soon" if pct >= limit * 0.75 else "ok"


def fmt_hm(minutes: float | None) -> str:
    if minutes is None:
        return ""
    m = int(round(minutes))
    return f"{m // 60}:{m % 60:02d} Std." if m >= 60 else f"{m} Min."


def euro(x: float | None) -> str:
    return "" if x is None else f"{x:.2f} €".replace(".", ",")


class Druckwerk:
    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, PRINT_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(DW_DEFAULTS)
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._state_unsub = None
        self._ctx = Context()
        self._parts: dict[str, Any] | None = None
        self._parts_ts = 0.0
        self._price: float | None = None
        self._price_ts = 0.0
        self._sample: tuple[float, float] | None = None   # (Zeit, Watt) der letzten Messung
        self._humid_since: dict[str, float] = {}
        self._first = False
        haus.extra_status["druckwerk"] = self.status

    # ------------------------------------------------------------ Speicher
    async def async_load(self) -> None:
        stored = await self._store.async_load()
        self._first = stored is None
        stored = stored or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in DW_KEYS})
        self._persist = stored.get("persist") or {}

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "persist": self._persist}

    async def async_start(self) -> None:
        self._prefill()
        self.haus.action_handlers["dw_mt"] = lambda d, by: self.async_maint_done(str(d.get("id")), by=by)
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(seconds=30)))
        self._track()
        await self.async_evaluate()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        self._energy()
        await self._store.async_save(self._data())

    def _prefill(self) -> None:
        """Beim allerersten Start einmal vorschlagen: der einzige Bambu-Drucker und eine Steckdose „3D Drucker“."""
        if not self._first or self.settings.get("dw_printer"):
            return
        ids = getattr(self.hass.states, "async_entity_ids", None)
        sens = [e for e in (ids("sensor") if ids else []) if re.search(PARTS["status"], e)]
        if len(sens) != 1:
            return
        self.settings["dw_printer"] = sens[0]
        plugs = [s for s in (ids("switch") if ids else []) if re.search(r"3d|drucker|printer", f"{s} {self._ha_name(s)}".lower())
                 and geraet.device_power(self.hass, s) is not None]
        if len(plugs) == 1:
            self.settings["dw_plug"] = plugs[0]
        self._save()
        self.log.add("info", "Druckwerk eingerichtet", f"{self._name()}{' mit ' + self._ha_name(plugs[0]) if len(plugs) == 1 else ''} – änderbar unter Einstellungen › Druckwerk", module="druckwerk")

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in DW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="druckwerk", old=self.settings)
        self.settings.update(settings)
        self._parts = None
        self._save()
        self._track()
        await self.async_evaluate()

    # ------------------------------------------------------------ Geräte
    def _ha_name(self, eid: str | None) -> str:
        st = self.hass.states.get(eid) if eid else None
        return (st.name if st is not None and getattr(st, "name", None) else None) or (eid or "–")

    def _name(self) -> str:
        own = str(self.settings.get("dw_name") or "").strip()
        if own:
            return own
        name = self._ha_name(self.settings.get("dw_printer"))
        for w in (" Druckstatus", " Print status", " Print Status"):
            name = name.replace(w, "")
        return name if name and not name.startswith("sensor.") else "3D-Drucker"

    def _st(self, eid: str | None):
        return self.hass.states.get(eid) if eid else None

    def _val(self, key: str) -> str | None:
        st = self._st(self.parts().get(key))
        return None if st is None or st.state in BAD else st.state

    def _num(self, key: str) -> float | None:
        return _f(self._val(key))

    def _cands(self) -> list[str]:
        """Entitäten am Drucker und an Geräten, die über ihn angebunden sind (AMS, externe Spule)."""
        pr = self.settings.get("dw_printer")
        out: list[str] = []
        try:
            ereg, dreg = er.async_get(self.hass), dr.async_get(self.hass)
            ent = ereg.async_get(pr)
            if ent is not None and ent.device_id:
                devs = {ent.device_id} | {d.id for d in dreg.devices.values() if getattr(d, "via_device_id", None) == ent.device_id}
                for d in devs:
                    out += [x.entity_id for x in er.async_entries_for_device(ereg, d)]
        except Exception:  # noqa: BLE001 - Registry fehlt (Tests) bzw. Eintrag unbekannt
            pass
        if out:
            return out
        # Rückfall: gleiche Kennung wie der Status-Sensor (sensor.keller_p2s_123_druckstatus -> …p2s_123…)
        m = re.match(r"^sensor\.(.+)_(druckstatus|print_status)$", pr or "")
        if not m:
            return []
        base = m.group(1)
        keys = {base} | ({base.split("_", 1)[1]} if base.count("_") >= 2 else set())
        return [s.entity_id for s in self.hass.states.async_all() if any(k in s.entity_id for k in keys)]

    def parts(self) -> dict[str, Any]:
        now = dt_util.utcnow().timestamp()
        if self._parts is not None and now - self._parts_ts < 600:
            return self._parts
        if not self.settings.get("dw_printer"):
            return {}
        cands = sorted(self._cands())
        out: dict[str, Any] = {}
        for key, rx in PARTS.items():
            hit = next((e for e in cands if re.search(rx, e)), None)
            if hit:
                out[key] = hit
        ams: dict[str, dict[str, Any]] = {}
        for e in cands:
            for key, rx in AMS_RX.items():
                m = re.search(rx, e)
                if m:
                    ams.setdefault(m.group(1), {})[key] = e
            m = re.search(SLOT_RX, e)
            if m:
                ams.setdefault(m.group(1), {}).setdefault("slots", {})[int(m.group(3))] = e
        out["ams"] = {k: ams[k] for k in sorted(ams, key=int)}
        ext = next((e for e in cands if re.search(EXT_RX, e) and not e.startswith("binary_sensor.")), None)
        if ext:
            out["ext"] = ext
        out["status"] = self.settings["dw_printer"]
        self._parts, self._parts_ts = out, now
        return out

    def _power_eid(self) -> str | None:
        own = self.settings.get("dw_power")
        if own:
            return own
        plug = self.settings.get("dw_plug")
        return geraet.sibling(self.hass, plug, lambda eid, s: eid.startswith("sensor.") and geraet.is_power(s)) if plug else None

    def _watts(self) -> float | None:
        plug = self.settings.get("dw_plug")
        own = self.settings.get("dw_power")
        if own:
            return geraet.watts(self.hass, own)
        return geraet.device_power(self.hass, plug) if plug else None

    def _track(self) -> None:
        if self._state_unsub:
            self._state_unsub()
        p = self.parts()
        ids = [x for x in (p.get("status"), p.get("stage"), p.get("hms"), p.get("error"), self.settings.get("dw_plug"), self._power_eid()) if x]
        self._state_unsub = async_track_state_change_event(self.hass, ids, self._on_state) if ids else None

    # ------------------------------------------------------------ Strom
    async def _async_price(self) -> float | None:
        """Strompreis (€/kWh) aus dem Energie-Dashboard – fester Preis oder Preis-Sensor des Netzbezugs."""
        now = dt_util.utcnow().timestamp()
        if now - self._price_ts < 600:
            return self._price
        self._price_ts = now
        try:
            from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
            prefs = (await async_get_manager(self.hass)).data or {}
        except Exception:  # noqa: BLE001
            prefs = {}
        flows = [g for g in prefs.get("grid_sources") or []]
        flows += [f for s in prefs.get("energy_sources") or [] if s.get("type") == "grid" for f in s.get("flow_from") or []]
        price = None
        for f in flows:
            if f.get("number_energy_price") is not None:
                price = _f(f["number_energy_price"])
            elif f.get("entity_energy_price"):
                st = self._st(f["entity_energy_price"])
                price = _f(st.state) if st is not None else None
                unit = str(st.attributes.get("unit_of_measurement") or "") if st is not None else ""
                if price is not None and ("ct" in unit.lower() or "cent" in unit.lower()):
                    price /= 100
            if price is not None:
                break
        self._price = price
        return price

    def _energy(self) -> None:
        """Leistung der Steckdose aufsummieren: zum laufenden Druck bzw. als Bereitschaft des Tages."""
        now = dt_util.utcnow().timestamp()
        w = self._watts()
        last, self._sample = self._sample, ((now, w) if w is not None else None)
        if last is None:
            return
        dt = min(now - last[0], 600)  # Lücke (Neustart, Steckdose weg): höchstens 10 Min. anrechnen
        if dt <= 0:
            return
        wh = last[1] * dt / 3600
        run = self._persist.get("run")
        if run:
            run["wh"] = run.get("wh", 0) + wh
            if self._price is not None:
                run["cost"] = run.get("cost", 0) + wh / 1000 * self._price
        else:
            day = dt_util.now().date().isoformat()
            sb = self._persist.setdefault("standby", {})
            sb[day] = sb.get(day, 0) + wh
            for d in sorted(sb)[:-14]:
                sb.pop(d, None)

    # ------------------------------------------------------------ Ablauf
    @callback
    def _on_state(self, event) -> None:
        self.hass.async_create_task(self.async_evaluate())

    async def _async_tick(self, _now=None) -> None:
        self.haus.status_dirty("druckwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        await self._async_price()
        await self.async_evaluate()

    async def async_evaluate(self) -> None:
        self.haus.status_dirty("druckwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        if not self.settings.get("dw_printer"):
            return
        self._energy()
        now = dt_util.utcnow().timestamp()
        status = self._val("status")
        run = self._persist.get("run")
        if status in ACTIVE:
            if run is None:
                self._start_run(now)
            else:
                run["seen"] = round(now)
                for k in ("weight", "length"):
                    v = self._num(k)
                    if v:
                        run[k] = v
                pr = self._num("progress")
                if pr is not None:
                    run["prog"] = pr
                self._run_trays(run)
            self._persist.pop("off_at", None)
        elif run is not None:
            if status in ("finish", "failed", "idle"):
                await self._finished(status)
            elif now - float(run.get("seen") or run.get("t0") or now) > 2 * 3600:
                await self._finished(None)   # Drucker länger weg (Steckdose aus, offline): Druck abschließen
        self._spools_update(now)
        self._alerts(status, now)
        await self._auto_off(status, now)
        self._live(status)
        self._save()
        self._push()

    def _start_run(self, now: float) -> None:
        start = dt_util.parse_datetime(self._val("start") or "") if self._val("start") else None
        t0 = start.timestamp() if start is not None and abs(now - start.timestamp()) < 12 * 3600 else now
        self._persist["run"] = {"t0": round(t0), "seen": round(now), "task": self._val("task") or "", "wh": 0.0, "cost": 0.0,
                                "weight": self._num("weight"), "length": self._num("length"), "layers": self._num("layers"),
                                "trays": {}, "video0": self._val("timelapse")}
        self._run_trays(self._persist["run"])
        self._sample = (now, self._watts() or 0) if self._watts() is not None else None
        self.log.add("info", f"{self._name()} druckt", self._val("task") or "", module="druckwerk")
        self._event(f"Druck gestartet{' – ' + self._val('task') if self._val('task') else ''}")

    async def _finished(self, status: str | None) -> None:
        run = self._persist.pop("run", None) or {}
        now = dt_util.utcnow().timestamp()
        t0 = float(run.get("t0") or now)
        mins = (min(now, float(run.get("seen") or now)) - t0) / 60 if status is None else (now - t0) / 60
        ok = status == "finish"
        prog = 100.0 if ok else run.get("prog")
        if mins < 2 and not ok:
            return  # nur kurz angetippt
        g = run.get("weight")
        price = float(self.settings.get("dw_filament_price") or 0)
        rec = {"t0": round(t0), "t": round(now), "min": round(mins), "task": run.get("task") or "", "ok": ok, "res": status or "?",
               "prog": round(prog) if prog is not None else None, "g": g, "m": run.get("length"), "wh": round(run.get("wh", 0), 1),
               "cost": round(run.get("cost", 0), 3) if run.get("cost") else None,
               "fil": round((g or 0) / 1000 * price * ((prog or 100) / 100 if not ok else 1), 3) if g and price else None}
        use = self._spool_usage(run, g, prog if not ok else 100)
        if use:
            rec["spools"] = use
        vid = self._val("timelapse")
        if vid and vid != run.get("video0"):
            rec["video"] = vid
        runs = [r for r in self._persist.get("runs") or [] if r.get("t", 0) >= now - 730 * DAY]
        runs.append(rec)
        self._persist["runs"] = runs[-RUNS_KEEP:]
        self._persist["off_at"] = round(now)
        self.haus.live_end("dw")
        name = self._name()
        task = rec["task"] or "Druck"
        bits = [fmt_hm(mins)]
        if g:
            bits.append(f"{g:.0f} g".replace(".", ","))
        if rec["wh"]:
            bits.append(f"{rec['wh'] / 1000:.2f} kWh".replace(".", ","))
        cost = (rec["cost"] or 0) + (rec["fil"] or 0)
        if cost:
            bits.append(euro(cost))
        txt = " · ".join(b for b in bits if b)
        if ok:
            off = " – Steckdose geht nach dem Abkühlen aus" if self.settings.get("dw_off") and self.settings.get("dw_plug") else ""
            self.haus.notify(f"dw_done:{rec['t0']}", "print", f"{name} fertig", f"{task} – {txt}{off}", image=self._cover_url(),
                             actions=[{"title": "Ansehen", "uri": "/hauswerk/druckwerk/drucker"}], open=False)
            self.log.add("info", f"{name} fertig", f"{task} · {txt}", module="druckwerk")
            self._event(f"Fertig – {task} · {txt}")
        elif status == "failed" or status == "idle":
            pr = f" bei {rec['prog']} %" if rec["prog"] is not None else ""
            self.haus.notify(f"dw_fail:{rec['t0']}", "print_alarm", f"{name}: Druck abgebrochen", f"{task}{pr} · {txt}", image=self._cover_url(), actions=[{"title": "Ansehen", "uri": "/hauswerk/druckwerk/drucker"}], open=False)
            self.log.add("warning", f"{name}: Druck abgebrochen", f"{task}{pr} · {txt}", module="druckwerk")
            self._event(f"Abgebrochen{pr} – {task}")
        else:
            self.log.add("info", f"{name}: Druck ohne Rückmeldung beendet", f"{task} · {txt}", module="druckwerk")
            self._event(f"Ohne Rückmeldung beendet – {task}")
        self._clear_prefix(("dw_pause:", "dw_low:"))

    # ------------------------------------------------------------ Spulen
    def _run_trays(self, run: dict[str, Any]) -> None:
        """Merkt sich je Druck, welche Spulen benutzt wurden, und ihren Rest (%) beim ersten Mal."""
        trays = run.setdefault("trays", {})
        slots = self._ams()["slots_flat"]
        if "r0" not in run:  # Rest aller Spulen beim Start – zählt auch für Spulen, die erst später drankommen
            run["r0"] = {x["uuid"]: x.get("remain") for x in slots if x.get("uuid")}
        for s in slots:
            if s.get("active") and s.get("uuid") and s["uuid"] not in trays:
                trays[s["uuid"]] = run["r0"].get(s["uuid"], s.get("remain"))

    def _spool_usage(self, run: dict[str, Any], g: float | None, prog: float | None) -> list[dict[str, Any]]:
        """Filament eines Drucks auf die Spulen verteilen: eine Spule bekommt alles; mehrere nach dem Rückgang ihres
        Rests (%), ohne messbaren Rückgang zu gleichen Teilen. Abgebrochene Drucke anteilig nach Fortschritt."""
        trays = run.get("trays") or {}
        if not g or not trays:
            return []
        g = float(g) * (min(100.0, max(0.0, float(prog))) / 100 if prog is not None else 1.0)
        if g <= 0:
            return []
        sp = self._persist.setdefault("spools", {})
        drop = {u: max(0.0, float(r0) - float((sp.get(u) or {}).get("remain") or r0)) if r0 is not None else 0.0 for u, r0 in trays.items()}
        tot = sum(drop.values())
        share = {u: (drop[u] / tot if tot > 0 else 1 / len(trays)) for u in trays}
        out = []
        for u, f in share.items():
            gg = round(g * f, 1)
            rec = sp.get(u)
            if rec is not None:
                rec["used_g"] = round(float(rec.get("used_g") or 0) + gg, 1)
                rec["prints"] = int(rec.get("prints") or 0) + 1
            out.append({"u": u, "g": gg, "name": (rec or {}).get("name") or "", "color": (rec or {}).get("color")})
        return out

    def _spools_update(self, now: float) -> None:
        """Spulen-Buch: jede Spule mit RFID (Bambu) einmal anlegen, Rest/Slot nachführen; fehlt sie im AMS, liegt sie im Lager."""
        sp = self._persist.setdefault("spools", {})
        seen = set()
        for s in self._ams()["slots_flat"]:
            u = s.get("uuid")
            if not u or s.get("empty"):
                continue
            seen.add(u)
            rec = sp.get(u)
            if rec is None:
                rec = sp[u] = {"uuid": u, "first": round(now), "used_g": 0.0, "prints": 0}
                self._event(f"Neue Spule: {s.get('name') or s.get('type')}{' ' + s['color_name'] if s.get('color_name') else ''} in Slot {s.get('no')}")
            rec.update({"name": s.get("name") or rec.get("name") or "", "type": s.get("type") or rec.get("type") or "", "color": s.get("color") or rec.get("color"),
                        "color_name": s.get("color_name") or rec.get("color_name") or "", "weight": s.get("weight") or rec.get("weight"),
                        "remain": s.get("remain") if s.get("remain") is not None else rec.get("remain"), "slot": s.get("key"), "in_ams": True, "last": round(now)})
        for u, rec in sp.items():
            if u not in seen and rec.get("in_ams"):
                rec["in_ams"] = False
                rec["slot"] = None
        if len(sp) > 60:  # älteste aussortierte zuerst weg
            for u in sorted((u for u, r in sp.items() if not r.get("in_ams")), key=lambda u: sp[u].get("last") or 0)[: len(sp) - 60]:
                sp.pop(u, None)

    def spools(self) -> list[dict[str, Any]]:
        sp = (self._persist.get("spools") or {}).values()
        out = []
        for r in sp:
            w = r.get("weight")
            rest = round(float(w) * float(r["remain"]) / 100) if w and r.get("remain") is not None else None
            out.append({**r, "rest_g": rest})
        return sorted(out, key=lambda r: (not r.get("in_ams"), r.get("slot") or "", -(r.get("last") or 0)))

    def _stock(self) -> list[dict[str, Any]]:
        return self._persist.setdefault("stock", [])

    async def async_stock(self, op: str, data: dict[str, Any], by: str | None = None) -> dict[str, Any]:
        """Spulen-Lager (originalverpackt): anlegen, Anzahl ändern, löschen."""
        st = self._stock()
        if op == "add":
            name = str(data.get("name") or "").strip()[:60]
            if not name:
                return {"ok": False, "error": "Name fehlt"}
            item = {"id": uuid.uuid4().hex[:8], "name": name, "type": str(data.get("type") or "")[:20], "color": str(data.get("color") or "")[:9] or None,
                    "color_name": str(data.get("color_name") or "")[:30], "count": max(0, int(data.get("count") or 1)), "weight": _f(data.get("weight")) or 1000}
            st.append(item)
            self.log.add("settings", f"Spulen-Lager: {name} +{item['count']}", by or "", module="druckwerk")
        else:
            item = next((x for x in st if x.get("id") == data.get("id")), None)
            if item is None:
                return {"ok": False, "error": "nicht gefunden"}
            if op == "del":
                st.remove(item)
            elif op == "count":
                item["count"] = max(0, min(99, int(item.get("count") or 0) + int(data.get("delta") or 0)))
        self._save()
        self.haus.status_dirty("druckwerk")
        self._push()
        return {"ok": True}

    def _reorder(self) -> list[dict[str, Any]]:
        """Spulen im AMS, die bald leer sind (≤ 20 %) – mit Ersatz aus dem Lager (gleicher Name und Farbe) oder „nachkaufen“."""
        out = []
        for s in self._ams()["slots_flat"]:
            if s.get("empty") or s.get("remain") is None or s["remain"] > 20:
                continue
            match = next((x for x in self._stock() if x.get("count") and x.get("name", "").lower() == str(s.get("name") or "").lower()
                          and (not x.get("color") or not s.get("color") or x["color"][:7].lower() == str(s["color"])[:7].lower())), None)
            out.append({"slot": s["key"], "name": s.get("name") or s.get("type"), "color": s.get("color"), "color_name": s.get("color_name"),
                        "remain": s["remain"], "stock": match["id"] if match else None, "stock_n": match["count"] if match else 0})
        return out

    def _clear_prefix(self, prefixes: tuple[str, ...]) -> None:
        for k in [k for k in getattr(self.haus, "_active", set()) if str(k).startswith(prefixes)]:
            self.haus.clear(k)

    def _cover_url(self) -> str | None:
        st = self._st(self.parts().get("cover"))
        pic = st.attributes.get("entity_picture") if st is not None and st.state not in ("unavailable",) else None
        return pic or None

    def _alerts(self, status: str | None, now: float) -> None:
        name = self._name()
        # Fehler am Drucker (HMS bzw. Druckfehler)
        hms, err = self._val("hms") == "on", self._val("error") == "on"
        if hms or err:
            st = self._st(self.parts().get("hms"))
            n = st.attributes.get("Count") or st.attributes.get("count") if st is not None else None
            why = " · ".join(x for x in (f"{n} HMS-Meldung{'en' if (n or 0) != 1 else ''}" if hms and n else "HMS-Meldung" if hms else "",
                                          "Druckfehler" if err else "", stage_text(self._val("stage"))) if x)
            self.haus.notify("dw_err", "print_alarm", f"{name} meldet einen Fehler", why or "Fehler", image=self._cover_url(),
                             actions=[{"title": "Ansehen", "uri": "/hauswerk/druckwerk/drucker"}, {"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("dw_err")
        # Pause, die der Drucker selbst ausgelöst hat (Filament leer, Störung …)
        stage = self._val("stage")
        if status == "pause" and fault_pause(stage):
            self.haus.notify(f"dw_pause:{stage}", "print_alarm", f"{name} hat angehalten", f"{stage_text(stage)} – {self._val('task') or 'Druck'} wartet",
                             image=self._cover_url(), actions=[{"title": "Ansehen", "uri": "/hauswerk/druckwerk/drucker"}])
        elif status != "pause":
            self._clear_prefix(("dw_pause:",))
        # Filament fast leer (nur während eines Drucks, Slot mit bekannter Restmenge)
        low = float(self.settings.get("dw_low") or 0)
        if low and status in ACTIVE:
            for s in self._ams()["slots_flat"]:
                if s["active"] and s["remain"] is not None and 0 <= s["remain"] < low:
                    self.haus.notify(f"dw_low:{s['key']}", "print", f"{name}: Filament fast leer",
                                     f"{s['label']} · noch {s['remain']:.0f} % – {self._val('task') or 'Druck'} läuft", actions=[{"title": "Gesehen", "do": "ack"}])
        # AMS zu feucht (eine Stunde lang über der Grenze)
        lim = float(self.settings.get("dw_ams_hum") or 0)
        for u in self._ams()["units"]:
            key = f"dw_ams:{u['no']}"
            if lim and u["humidity"] is not None and u["humidity"] >= lim and not u["drying"]:
                since = self._humid_since.setdefault(u["no"], now)
                if now - since >= 3600:
                    self.haus.notify(key, "print", f"AMS {u['no']} zu feucht", f"{u['humidity']:.0f} % Luftfeuchte – Trockenmittel wechseln bzw. Filament trocknen", actions=[{"title": "Gesehen", "do": "ack"}])
            else:
                self._humid_since.pop(u["no"], None)
                if u["humidity"] is None or u["humidity"] < lim - 5 or u["drying"]:
                    self.haus.clear(key)
        # Wartung nach Druckstunden
        for m in self._maint():
            key = f"dw_mt:{m['id']}"
            if m["due"]:
                self.haus.notify(key, "print", f"{name}: {m['label']}", f"fällig nach {m['every']} Druckstunden",
                                 actions=[{"title": "Erledigt", "do": "dw_mt", "data": {"id": m["id"]}}, {"title": "Später", "do": "snooze", "minutes": 7 * 1440}])
            else:
                self.haus.clear(key)

    async def _auto_off(self, status: str | None, now: float) -> None:
        plug = self.settings.get("dw_plug")
        off_at = self._persist.get("off_at")
        if not (self.settings.get("dw_off") and plug and off_at):
            return
        pst = self._st(plug)
        if pst is None or pst.state != "on":
            if pst is not None and pst.state == "off":
                self._persist.pop("off_at", None)
            return
        if status in ACTIVE or any(u["drying"] for u in self._ams()["units"]):
            return
        wait = float(self.settings.get("dw_off_wait") or 10) * 60
        if now - off_at < wait:
            return
        lim = float(self.settings.get("dw_off_temp") or 40)
        temps = [t for t in (self._num("nozzle"), self._num("bed")) if t is not None]
        if temps and max(temps) >= lim:
            return
        if not temps and now - off_at < wait + 1800:
            return   # Temperaturen unbekannt (Drucker offline): sicherheitshalber noch eine halbe Stunde warten
        self._persist.pop("off_at", None)
        await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": plug}, blocking=False, context=self._ctx)
        why = f"abgekühlt ({max(temps):.0f} °C)" if temps else "Drucker meldet keine Temperatur mehr"
        self.log.add("info", f"{self._ha_name(plug)} aus", f"nach dem Druck – {why}", module="druckwerk")
        self._event(f"Steckdose aus – {why}")

    def _live(self, status: str | None) -> None:
        if status not in ACTIVE:
            self.haus.live_end("dw")
            return
        live = getattr(self.haus, "live", None)
        if live is None:
            return
        pr = self._num("progress")
        lay, lays = self._num("layer"), self._num("layers")
        eta, _src = self.eta()
        stage = self._val("stage")
        msg = " · ".join(x for x in ("pausiert – " + stage_text(stage) if status == "pause" else stage_text(stage) if stage != "printing" else "druckt",
                                      f"Schicht {lay:.0f}/{lays:.0f}" if lay is not None and lays else "") if x)
        live("dw", "print", self._val("task") or self._name(), msg, progress=pr, progress_max=100 if pr is not None else None,
             when=eta if eta is not None and status == "running" else None, critical=f"{pr:.0f} %" if pr is not None else None,
             icon="mdi:printer-3d", color="#7c3aed", url="/hauswerk/druckwerk/drucker", gap=300,
             phase="fault" if status == "pause" and fault_pause(stage) else status)

    def eta(self, now: float | None = None) -> tuple[float | None, str]:
        """Ende des Drucks: Restzeit des Druckers (ab ihrer letzten Meldung gerechnet), sonst Endzeit-Sensor; geprüft mit
        Fortschritt (%) und bisheriger Druckdauer. Passt die Restzeit nicht zum Fortschritt (z. B. 0 Min. bei 80 %), gilt die
        Hochrechnung aus dem Fortschritt. Rückgabe: (Zeitstempel, Quelle)."""
        now = now or dt_util.utcnow().timestamp()
        p = self.parts()
        rem_st = self._st(p.get("remaining"))
        rem = _f(rem_st.state) if rem_st is not None and rem_st.state not in BAD else None
        unit = str(rem_st.attributes.get("unit_of_measurement") or "h") if rem_st is not None else "h"
        eta_rem = None
        if rem is not None:
            secs = rem * (60 if unit in ("min", "m") else 1 if unit == "s" else 3600)
            changed = getattr(rem_st, "last_changed", None)
            base = changed.timestamp() if changed is not None and now - changed.timestamp() < 900 else now
            eta_rem = base + secs
        end = dt_util.parse_datetime(self._val("end") or "") if self._val("end") else None
        eta_end = end.timestamp() if end is not None else None
        prog = self._num("progress")
        start = dt_util.parse_datetime(self._val("start") or "") if self._val("start") else None
        run = self._persist.get("run") or {}
        t0 = start.timestamp() if start is not None else run.get("t0")
        eta_prog = None
        if t0 and prog is not None and 3 <= prog < 100 and now - t0 > 120:
            eta_prog = t0 + (now - t0) / (prog / 100)
        best, src = (eta_rem, "Restzeit") if eta_rem is not None else (eta_end, "Endzeit") if eta_end is not None else (None, "")
        if best is not None and best < now - 60 and prog is not None and prog < 99:
            best = None  # Drucker meldet „fertig“, Fortschritt sagt etwas anderes
        if best is None and eta_prog is not None:
            return eta_prog, "Fortschritt"
        if best is not None and eta_prog is not None and prog is not None and prog >= 20:
            # Fortschritt als Probe: weicht die Hochrechnung stark ab (mehr als ein Drittel der Restzeit und > 15 Min.), mitteln
            left = max(best - now, 60)
            if abs(eta_prog - best) > max(900, left / 3):
                return (best + eta_prog) / 2, f"{src} + Fortschritt"
        return best, src

    def _push(self) -> None:
        push = getattr(self.haus, "push_status", None)
        if push:
            push()

    def _event(self, text: str) -> None:
        now = round(dt_util.utcnow().timestamp())
        ev = [x for x in self._persist.get("events") or [] if now - x["t"] < 14 * DAY]
        ev.append({"t": now, "x": text})
        self._persist["events"] = ev[-60:]
        self._save()

    # ------------------------------------------------------------ Bedienen
    async def async_cmd(self, action: str, by: str | None = None) -> str | None:
        """pause · resume · stop (Knöpfe der Integration, falls vorhanden) · light · plug_on · plug_off."""
        p = self.parts()
        who = f" · {by}" if by else ""
        if action in ("pause", "resume", "stop"):
            b = p.get(action)
            if not b:
                return "Der Drucker lässt sich über die Integration nicht steuern (Bambu-Cloud mit Autorisierung)"
            await self.hass.services.async_call("button", "press", {"entity_id": b}, blocking=False, context=self._ctx)
            txt = {"pause": "Pause", "resume": "Weiter", "stop": "Druck abgebrochen"}[action]
        elif action == "light":
            if not p.get("light"):
                return "Kein Druckraumlicht"
            await self.hass.services.async_call("light", "toggle", {"entity_id": p["light"]}, blocking=False, context=self._ctx)
            txt = "Druckraumlicht umgeschaltet"
        elif action in ("plug_on", "plug_off"):
            plug = self.settings.get("dw_plug")
            if not plug:
                return "Keine Steckdose gewählt"
            if action == "plug_off":
                if self._val("status") in ACTIVE:
                    return "Nicht während eines Drucks"
                if any(u["drying"] for u in self._ams()["units"]):
                    return "Nicht während das AMS trocknet"
            await self.hass.services.async_call("homeassistant", "turn_on" if action == "plug_on" else "turn_off", {"entity_id": plug},
                                                blocking=False, context=self._ctx)
            if action == "plug_off":
                self._persist.pop("off_at", None)
            txt = f"Steckdose {'an' if action == 'plug_on' else 'aus'}"
        else:
            return "Unbekannt"
        self.log.add("info", f"{self._name()}: {txt}", by or "", module="druckwerk")
        self._event(f"{txt}{who}")
        return None

    async def async_maint_done(self, mid: str, by: str | None = None) -> None:
        usage = self._num("usage")
        if usage is None or mid not in {m[0] for m in MAINT}:
            return
        self._persist.setdefault("mt", {})[mid] = usage
        label = next(m[1] for m in MAINT if m[0] == mid)
        self.haus.clear(f"dw_mt:{mid}")
        self.log.add("info", f"{self._name()}: {label} erledigt", f"bei {usage:.0f} Druckstunden{' · ' + by if by else ''}", module="druckwerk")
        self._event(f"{label} erledigt")
        self._save()
        self._push()

    # ------------------------------------------------------------ Auswerten
    def _maint(self) -> list[dict[str, Any]]:
        usage = self._num("usage")
        if not self.settings.get("dw_mt", True) or usage is None:
            return []
        done = self._persist.setdefault("mt", {})
        own = self.settings.get("dw_mt_hours") or {}
        out = []
        for mid, label, every in MAINT:
            every = int(own.get(mid, every) or 0)
            if not every:
                continue
            if mid not in done:
                done[mid] = usage   # ab jetzt zählen – nicht gleich alles fällig
                self._save()
            left = every - (usage - float(done[mid]))
            out.append({"id": mid, "label": label, "every": every, "left": round(left, 1), "pct": max(0, min(100, round(100 * left / every))), "due": left <= 0})
        return out

    def _ams(self) -> dict[str, Any]:
        p = self.parts()
        units, flat = [], []
        for no, u in (p.get("ams") or {}).items():
            def sv(k: str) -> str | None:
                st = self._st(u.get(k))
                return None if st is None or st.state in BAD else st.state
            slots = []
            for sn, eid in sorted((u.get("slots") or {}).items()):
                st = self._st(eid)
                a = st.attributes if st is not None else {}
                rem = _f(a.get("remain"))
                color = str(a.get("color") or "")[:7] or None
                empty = bool(a.get("empty")) or (st is not None and str(st.state).lower() in ("empty", "leer"))
                uid = str(a.get("tray_uuid") or a.get("tag_uid") or "").strip()
                uid = None if not uid or set(uid) <= {"0"} else uid
                s = {"key": f"{no}:{sn}", "no": sn, "entity": eid, "type": a.get("type") or "", "name": a.get("name") or (st.state if st is not None else ""),
                     "uuid": uid, "weight": _f(a.get("tray_weight")), "color_name": a.get("color_name") or "",
                     "color": color, "remain": rem if rem is not None and rem >= 0 else None, "active": bool(a.get("active")), "empty": empty,
                     "dry_temp": _f(a.get("dry_temp")), "dry_time": _f(a.get("dry_time"))}
                s["label"] = f"Slot {sn} ({s['name'] or s['type']})"
                slots.append(s)
                flat.append(s)
            hum = _f(sv("humidity"))
            units.append({"no": no, "humidity": hum, "hum_idx": _f(sv("hum_idx")), "temp": _f(sv("temp")), "drying": sv("drying") == "on",
                          "dry_left": _f(sv("dry_left")), "level": hum_level(hum, float(self.settings.get("dw_ams_hum") or 0)), "slots": slots})
        return {"units": units, "slots_flat": flat}

    def stats(self, now: float | None = None) -> dict[str, Any]:
        now = now or dt_util.utcnow().timestamp()
        runs = self._persist.get("runs") or []
        def agg(rs: list[dict[str, Any]]) -> dict[str, Any]:
            n = len(rs)
            return {"n": n, "ok": sum(1 for r in rs if r.get("ok")), "min": sum(r.get("min") or 0 for r in rs), "g": round(sum(r.get("g") or 0 for r in rs), 1),
                    "kwh": round(sum(r.get("wh") or 0 for r in rs) / 1000, 2), "cost": round(sum((r.get("cost") or 0) + (r.get("fil") or 0) for r in rs), 2),
                    "rate": round(100 * sum(1 for r in rs if r.get("ok")) / n) if n else None}
        sb = self._persist.get("standby") or {}
        days = sorted(sb)[-7:]
        return {"d30": agg([r for r in runs if r["t"] >= now - 30 * DAY]), "all": agg(runs),
                "standby_kwh7": round(sum(sb[d] for d in days) / 1000, 2) if days else None, "standby_days": len(days)}

    def status(self) -> dict[str, Any]:
        pr = self.settings.get("dw_printer")
        if not pr:
            return {"configured": False}
        p = self.parts()
        status = self._val("status")
        run = self._persist.get("run")
        plug = self.settings.get("dw_plug")
        pst = self._st(plug)
        stage = self._val("stage")
        hms = self._st(p.get("hms"))
        return {
            "configured": True, "name": self._name(), "entity": pr, "status": status, "status_txt": STATUS_TXT.get(status or "unknown", status or "–"),
            "stage": stage, "stage_txt": stage_text(stage), "fault_pause": fault_pause(stage), "active": status in ACTIVE,
            "parts": {k: v for k, v in p.items() if isinstance(v, str)},
            "task": self._val("task"), "progress": self._num("progress"), "layer": self._num("layer"), "layers": self._num("layers"),
            "remaining_h": self._num("remaining"), "end": self._val("end"), "start": self._val("start"),
            **(lambda e: {"eta": round(e[0]) if e[0] else None, "eta_src": e[1]})(self.eta() if status in ACTIVE else (None, "")),
            "temps": {k: self._num(k) for k in ("nozzle", "nozzle_t", "bed", "bed_t", "chamber")},
            "weight": self._num("weight"), "length": self._num("length"), "usage_h": self._num("usage"),
            "hms": self._val("hms") == "on", "hms_n": (hms.attributes.get("Count") if hms is not None else None), "error": self._val("error") == "on",
            "door": self._val("door") == "on" if p.get("door") else None, "online": self._val("online") != "off" if p.get("online") else status not in BAD,
            "control": all(p.get(k) for k in ("pause", "resume", "stop")),
            "plug": {"entity": plug, "name": self._ha_name(plug), "on": pst.state == "on" if pst is not None and pst.state not in BAD else None,
                     "auto": bool(self.settings.get("dw_off")), "pending": bool(self._persist.get("off_at")) and bool(self.settings.get("dw_off"))} if plug else None,
            "power": self._watts(), "price": self._price, "filament_price": float(self.settings.get("dw_filament_price") or 0),
            "run": {"t0": run.get("t0"), "kwh": round(run.get("wh", 0) / 1000, 3), "cost": round(run.get("cost", 0), 3)} if run else None,
            "ams": self._ams()["units"], "ext": (self._st(p.get("ext")).state if self._st(p.get("ext")) is not None else None) if p.get("ext") else None,
            "spools": self.spools(), "stock": self._stock(), "reorder": self._reorder(),
            "timelapse": self._val("timelapse"),
            "maint": self._maint(), "stats": self.stats(), "runs": (self._persist.get("runs") or [])[-20:], "events": (self._persist.get("events") or [])[-20:],
        }
