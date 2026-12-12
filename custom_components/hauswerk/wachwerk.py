"""Wachwerk: Sicherheit im Haus – Rauch- und CO-Melder, Wassermelder, Unwetterwarnungen, Türen und Tore,
Alarmanlage (z. B. Alarmo), Klingel und der Check beim Verlassen des Hauses.

Wachwerk schaltet selbst nur im Ernstfall: Bei Rauch oder CO fahren die Rollläden von Rollwerk hoch (Fluchtweg)
und die Leuchten von Lichtwerk gehen an. Bei einer amtlichen Unwetterwarnung fahren die Markisen ein, bei Sturm
gehen die Rollläden auf Sturmstellung (Rollwerk) und der Mähroboter in die Station (Beetwerk). Alles Weitere sind
Meldungen (Benachrichtigungen › Wachwerk).
"""
from __future__ import annotations

import logging
import os

import re

from datetime import timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

from . import perf
from . import geraet
from .const import DOMAIN, MODULE_GARDEN, MODULE_HEATING, MODULE_LIGHT, MODULE_SHUTTER, SECURITY_STORAGE_KEY
from .core import Haus
from .log import Protokoll, log_settings

BAD = ("unavailable", "unknown", None)
# DWD-Pollenflug: Stufen 0–3 in halben Schritten
POLLEN_NAMES = {"hasel": "Hasel", "erle": "Erle", "esche": "Esche", "birke": "Birke", "graeser": "Gräser", "roggen": "Roggen",
                "beifuss": "Beifuß", "ambrosia": "Ambrosia"}
POLLEN_ORDER = list(POLLEN_NAMES)
POLLEN_LEVELS = {0: "keine", 0.5: "keine bis gering", 1: "gering", 1.5: "gering bis mittel", 2: "mittel", 2.5: "mittel bis hoch", 3: "hoch"}


def pollen_txt(v: float | None) -> str:
    return POLLEN_LEVELS.get(round((v or 0) * 2) / 2, "–") if v is not None else "–"


def _f(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None

WINDOW_OPEN = ("on", "open", "opening", "tilted")

WW_DEFAULTS: dict[str, Any] = {
    "ww_smoke": [],         # Rauchmelder (leer = automatisch)
    "ww_co": [],            # CO- und Gasmelder
    "ww_water": [],         # Wassermelder
    "ww_warn": [],          # amtliche Warnungen (z. B. NINA, DWD)
    "ww_doors": [],         # Haustür, Terrassentür, Garagentor …
    "ww_alarm": None,       # Alarmanlage (alarm_control_panel, z. B. Alarmo)
    "ww_bell": None,        # Klingel: event (Geräteklasse doorbell), Schalter, Binärsensor, Helfer oder Knopf
    "ww_camera": None,      # Kamera für das Bild bei Klingel und Alarm
    "ww_fire_covers": True,  # bei Rauch/CO: Rollläden hoch (Fluchtweg)
    "ww_fire_lights": True,  # bei Rauch/CO: Licht an
    "ww_leave_check": True,  # beim Verlassen: was ist noch offen bzw. an?
    "ww_door_min": 30,       # Tür/Tor lange offen nach … Min.
    # Wetter-Schutz: bei amtlicher Unwetterwarnung bzw. Gewitter/Sturm in der Vorhersage
    "ww_wx": True,           # Wetter-Schutz an
    "ww_wx_awnings": True,   # Markisen einfahren
    "ww_awnings": [],        # Markisen (leer = automatisch: Geräteklasse awning bzw. „Markise“ im Namen)
    "ww_wx_covers": True,    # Rollläden auf Sturmstellung (Rollwerk-Sturmschutz) bei Sturm-/Orkanwarnung
    "ww_wx_mower": True,     # Mähroboter in die Station
    "ww_wx_windows": True,   # offene Fenster vor Gewitter/Sturm melden
    "ww_wx_hours": 3,        # so viele Stunden vorher aus der Vorhersage warnen
    "ww_wx_hail": True,      # Hagelschutz: bei Hagelwarnung Rollläden herunter (nicht bei Sturm)
    "ww_water_valve": None,  # bei Wasser: Hauptwasser-Ventil schließen (valve bzw. Schalter: aus = zu)
    "ww_water_off": [],      # bei Wasser: diese Steckdosen ausschalten (z. B. Waschmaschine)
    "ww_silent_h": 24,       # Melder meldet sich so viele Stunden nicht -> Hinweis (0 = aus)
    "ww_gate": None,         # (alt) ein Garagentor – wird in ww_gates übernommen
    "ww_gate_close": None,   # (alt)
    "ww_gates": [],          # Garagentore (Kontakt bzw. Abdeckung); leer = automatisch
    "ww_gate_closes": {},    # je Tor: zum Schließen cover, Knopf oder Impuls-Schalter (leer = das Tor selbst, wenn es eine Abdeckung ist)
    "ww_names": {},          # eigene Bezeichnung je Gerät in Wachwerk (z. B. „Garage links“)
    "ww_explicit": False,    # Geräte nur noch nach Zuteilung (nach der einmaligen Übernahme); leer = Funktion aus
    "ww_problem_list": [],   # überwachte Problem-Sensoren
    "ww_pollen_entities": [],  # Pollenflug-Sensoren
    "ww_gate_remind": True,  # abends erinnern, wenn das Tor noch offen ist
    "ww_gate_time": "22:00", # … spätestens um (und ab Sonnenuntergang)
    "ww_gate_auto": False,   # … und 15 Min. nach der Erinnerung selbst schließen, außer „Offen lassen“
    "ww_bell_quiet": False,  # Klingel-Ruhezeit: Gong leise bzw. aus, nur Nachricht
    "ww_bell_from": "21:00",
    "ww_bell_to": "07:00",
    "ww_chime": None,        # Gong: Schalter (aus), Lautstärke-Zahl (Minimum) oder Medienplayer (stumm)
    # Klingel-Signal: Hauswerk spielt den Gong selbst und lässt eine Lampe kurz leuchten
    "ww_bell_sound": None,   # Sirene bzw. Klingelton-Gerät (z. B. HmIP-MP3P: siren.*)
    "ww_bell_tone": "",      # Klingelton (MP3P: SOUNDFILE_001 …; leer = Standard des Geräts)
    "ww_bell_vol": 40,       # Lautstärke in %
    "ww_bell_secs": 5,       # Dauer in Sekunden
    "ww_bell_light": None,   # Lampe, die beim Klingeln kurz leuchtet (danach wie vorher)
    "ww_bell_color": "yellow",  # Farbe: yellow · red · green · blue · purple · white
    "ww_bell_light_secs": 5,  # so lange
    "ww_bell_mute": None,
    "ww_sec": True,          # Sicherheits-Check (Haus-Technik)
    "ww_network": True,      # Netzwerk-Seite (Geräte aus FRITZ!Box Netzwerk)
    "ww_net_new": True,      # neue, unbekannte Geräte melden
    "ww_nas": True,          # NAS-Wächter (QNAP) und Backups von Home Assistant    # an = kein Gong, nur Licht und Nachricht (z. B. Fokus des iPhones, Helfer „Baby schläft“)
    "ww_guard": True,        # Garten-Wache: Person/Fahrzeug an der Kamera melden
    "ww_guard_when": "away_night",  # wann: niemand zu Hause oder nachts (22–6) · away · night · always
    "ww_guard_sensors": [],  # leer = automatisch (Bewegungs-Sensoren „Person“ bzw. „Fahrzeug“ der Kamera)
    "ww_guard_lights": [],   # dabei einschalten
    "ww_guard_siren": None,  # Sirene (nur mit Knopf in der Nachricht, außer ww_guard_siren_auto)
    "ww_guard_siren_auto": False,
    "ww_cam_strip": True,
    "ww_vac_arm": False,       # Urlaub: Alarmanlage scharf (abwesend)
    "ww_vac_disarm": True,     # … und nach der Rückkehr wieder unscharf      # Standbild je Ereignis für die Bildleiste „Heute“
    "ww_net": True,          # Internet und Repeater überwachen
    "ww_net_internet": None, # leer = automatisch (Verbindung „Internet“ der FRITZ!Box u. Ä.)
    "ww_net_devices": [],    # leer = automatisch (Repeater)
    "ww_hm_ap": True,        # Homematic-Access-Points (HmIP-HAP, HmIP-DRAP) überwachen – fallen sie aus, funken Geräte nur noch direkt mit der CCU
    "ww_power": True,        # Stromausfall erkennen (Home Assistant war aus bzw. Zeugen offline)
    "ww_power_watch": [],    # leer = automatisch (Smart Meter, Solarbank, CCU)
    "ww_problems": True,     # Geräte melden ein Problem (Problem-Sensoren)
    "ww_problem_ignore": [], # ausgeblendet
    "ww_fridge": None,       # Leistung des Kühlschranks; leer = automatisch
    "ww_fridge_off_h": 3,    # so lange kein Strom -> „Kühlschrank aus?“
    "ww_fridge_run_h": 2,    # so lange durchgehend an -> „Tür offen?“
    "ww_frost": True,        # Frostschutz außen: abends Erinnerung bei Frost in der Nacht
    "ww_frost_time": "18:00",
    "ww_frost_temp": 0,
    "ww_uv": True,           # UV-Index bzw. Hitze am Morgen
    "ww_uv_level": 6,
    "ww_heat_temp": 30,
    "ww_uv_time": "09:00",
    "ww_pollen": True,       # Pollenflug anzeigen (DWD-Pollenflug-Sensoren, automatisch erkannt)
    "ww_pollen_types": [],   # bei diesen Pollen warnen (birke, graeser …); leer = keine Warnung
    "ww_pollen_level": 2.0,  # ab dieser Stufe (1 gering … 3 hoch)
    "ww_pollen_time": "07:00",  # Nachricht einmal am Tag
    "ww_pollen_tomorrow": True,  # … auch, wenn es erst morgen so weit ist (Vorschau)
}
ALARM_TXT = {"disarmed": "unscharf", "armed_away": "scharf (abwesend)", "armed_home": "scharf (zu Hause)", "armed_night": "scharf (Nacht)",
             "triggered": "ALARM", "arming": "wird scharf", "pending": "Alarm gleich"}
WIND_WORDS = ("sturm", "orkan", "wind", "böen", "boeen", "boen")
THUNDER_WORDS = ("gewitter", "hagel", "unwetter", "starkregen", "tornado", "dauerregen")
WW_KEYS = set(WW_DEFAULTS)


class Wachwerk:
    """Sicherheit: Melder, Warnungen, Türen, Alarmanlage, Klingel."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, SECURITY_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(WW_DEFAULTS)
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._state_unsub = None
        self._active: set[str] = set()
        self._was_away: bool | None = None
        self._ctx = Context()
        self._wx: dict[str, Any] | None = None  # aktiver Wetter-Schutz
        haus.severe = None  # für Rollwerk und Beetwerk: aktive Unwetterwarnung {kind, title}
        haus.extra_status["wachwerk"] = self.status

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in WW_KEYS})
        self._persist = stored.get("persist") or {}
        self._loaded_at = dt_util.utcnow().timestamp()

    async def _act_close(self, data: dict, by: str) -> None:
        """Knopf „Schließen“ (Garagentor u. Ä.): Abdeckung schließen, Knopf drücken bzw. Impuls-Schalter einschalten."""
        eid = data.get("eid")
        if not eid:
            return
        dom = eid.split(".")[0]
        if dom == "cover":
            await self.hass.services.async_call("cover", "close_cover", {"entity_id": eid}, blocking=True)
        elif dom in ("button", "input_button"):
            await self.hass.services.async_call(dom, "press", {"entity_id": eid}, blocking=True)
        elif dom in ("switch", "input_boolean"):
            await self.hass.services.async_call(dom, "turn_on", {"entity_id": eid}, blocking=True)
        else:
            return
        self._event("gate", f"{self._name(data.get('gate') or eid)} wird geschlossen", by)
        self.log.add("security", f"{self._name(data.get('gate') or eid)} wird geschlossen", by, module="wachwerk")

    async def _act_gate_keep(self, data: dict, by: str) -> None:
        """Knopf „Offen lassen“: heute Abend nicht selbst schließen."""
        g = data.get("gate") or self._gate()[0]
        rems = self._persist.setdefault("gate_reminds", {})
        rem = rems.get(g) or {}
        rem["keep"] = True
        rems[g] = rem
        self.haus.clear(f"ww_gate:{g}")
        self.log.add("security", f"{self._name(g)} bleibt offen", by, module="wachwerk")
        self._save()

    async def async_start(self) -> None:
        self.haus.action_handlers["ww_close"] = self._act_close
        self.haus.action_handlers["ww_gate_keep"] = self._act_gate_keep
        self.haus.action_handlers["ww_siren"] = self._act_siren
        self.haus.action_handlers["ww_nas_wake"] = lambda d, by: self.hass.async_create_task(self.async_nas_wake(str(d.get("id") or ""), by=by))
        self.haus.action_handlers["ww_net_known"] = lambda d, by: self.hass.async_create_task(self.async_network("known", str(d.get("key") or ""), by=by))
        self._boot_check()
        if self._persist.get("bell_light_prev"):
            self._bell_light_restore()  # Neustart mitten im Klingel-Licht
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        self._unsubs.append(self.haus.subscribe(self._on_house))
        self._was_away = bool(getattr(self.haus, "away", False))
        self._track()
        await self.async_evaluate()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if getattr(self, "_bell_light_unsub", None):
            self._bell_light_unsub()
            self._bell_light_restore()  # Klingel-Licht nicht gelb stehen lassen
        for attr in ("_bell_meas_unsub", "_bell_meas_timer"):
            if getattr(self, attr, None):
                getattr(self, attr)()
                setattr(self, attr, None)
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        await self._store.async_save(self._data())

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "persist": self._persist}

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in WW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="wachwerk", old=self.settings)
        self.settings.update(settings)
        self._save()
        self._track()
        await self.async_evaluate()

    # ------------------------------------------------------------ Entitäten
    def _ids(self, domain: str) -> list[str]:
        ids = getattr(self.hass.states, "async_entity_ids", None)
        return sorted(ids(domain)) if ids else []

    def _name(self, entity_id: str | None) -> str:
        """Name in Wachwerk: eigene Bezeichnung (Einstellungen), sonst der Name aus Home Assistant."""
        own = (self.settings.get("ww_names") or {}).get(entity_id or "")
        return own.strip() if isinstance(own, str) and own.strip() else self._ha_name(entity_id)

    SERIAL_RX = re.compile(r"\b(?=(?:[\w-]*?\d){4})(?=[\w-]*[A-Za-z])[\w-]{10,}\b")

    def _clean_name(self, entity_id: str | None) -> str:
        """Name ohne Seriennummer (z. B. „P2S_22E8BJ661300375 Druckfehler“ → „Bambu Lab P2S Druckfehler“): eigene Bezeichnung gewinnt."""
        name = self._name(entity_id)
        if (self.settings.get("ww_names") or {}).get(entity_id or "") or not self.SERIAL_RX.search(name):
            return name
        label = ""
        try:
            from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
            from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
            e = er.async_get(self.hass).async_get(entity_id)
            d = dr.async_get(self.hass).async_get(e.device_id) if e is not None and e.device_id else None
            if d is not None:
                own = d.name_by_user if d.name_by_user and not self.SERIAL_RX.search(d.name_by_user) else ""
                label = own or " ".join(x for x in (d.manufacturer, d.model) if x and not self.SERIAL_RX.search(str(x)))
        except Exception:  # noqa: BLE001
            label = ""
        rest = re.sub(r"\s{2,}", " ", self.SERIAL_RX.sub("", name)).strip(" -_·")
        return f"{label} {rest}".strip() if label else (rest or name)

    def _ha_name(self, entity_id: str | None) -> str:
        st = self.hass.states.get(entity_id) if entity_id else None
        return (st.name if st is not None and getattr(st, "name", None) else None) or (entity_id or "–")

    def _gate_close_options(self) -> list[dict[str, str]]:
        """Was sich zum Schließen eines Tors eignet: Abdeckungen, Knöpfe und Schalter mit Garage/Tor im Namen."""
        out = []
        for dom in ("cover", "button", "input_button", "switch", "input_boolean"):
            for eid in self._ids(dom):
                st = self.hass.states.get(eid)
                hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
                if dom == "cover" and st is not None and st.attributes.get("device_class") in ("garage", "gate"):
                    out.append({"entity": eid, "name": self._ha_name(eid)})
                elif any(w in hay for w in ("garage", "tor", "gate")) and not any(w in hay for w in ("motor", "monitor", "rotor", "sensor")):
                    out.append({"entity": eid, "name": self._ha_name(eid)})
        return out[:40]

    def _scan(self, domain: str, test) -> list[str]:
        out = []
        for eid in self._ids(domain):
            st = self.hass.states.get(eid)
            if st is None:
                continue
            hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
            if test(hay, st.attributes.get("device_class")):
                out.append(eid)
        return out

    def entities(self) -> dict[str, Any]:
        """Alle Geräte von Wachwerk: gewählt oder automatisch gefunden."""
        s = self.settings
        skip = ("batter", "mute", "life", "duty", "sabotage", "tamper", "rssi")

        ex = s.get("ww_explicit")

        def pick(key: str, auto) -> list[str]:
            return [e for e in s.get(key) or [] if e] or ([] if ex else auto())

        smoke = pick("ww_smoke", lambda: self._scan("binary_sensor", lambda h, dc: (dc == "smoke" or (dc is None and (h.split(" ")[0].endswith(("_rauch", "_smoke")))))
                                                    and not any(w in h for w in skip)))
        co = pick("ww_co", lambda: self._scan("binary_sensor", lambda h, dc: dc in ("carbon_monoxide", "gas") and not any(w in h for w in skip)))
        water = pick("ww_water", lambda: self._scan("binary_sensor", lambda h, dc: dc == "moisture" and not any(
            w in h for w in ("regen", "rain", "wetter", "weather", "boden", "soil", "irrigation", *skip))))
        warn = pick("ww_warn", lambda: self._scan("binary_sensor", lambda h, dc: dc == "safety" and any(w in h for w in ("warnung", "warning", "nina", "dwd")))
                    + [e for e in self._ids("sensor") if "current_warning" in e and "warning_count" in ((st := self.hass.states.get(e)) and st.attributes or {})])
        doors = pick("ww_doors", lambda: self._scan("binary_sensor", lambda h, dc: dc in ("door", "garage_door") and not any(
            w in h for w in ("geschirr", "spül", "dishwasher", "wasch", "trockner", "kühl", "fridge", "oven", "ofen", *skip)))
            + self._scan("cover", lambda h, dc: dc in ("garage", "gate")))
        alarm = s.get("ww_alarm") or (None if ex else next(iter(self._ids("alarm_control_panel")), None))
        bells = [] if ex else self._scan("event", lambda h, dc: dc == "doorbell" or "klingel" in h or "doorbell" in h)
        bell = s.get("ww_bell") or next((b for b in bells if "taster" in b or "doorbell" in b), bells[0] if bells else None)
        return {"smoke": smoke, "co": co, "water": water, "warn": warn, "doors": doors, "alarm": alarm, "bell": bell,
                "camera": s.get("ww_camera"), "sirens": self._ids("siren")}

    def _track(self) -> None:
        if self._state_unsub:
            self._state_unsub()
        e = self.entities()
        x = self.more()
        ids = [*e["smoke"], *e["co"], *e["water"], *e["warn"], *e["doors"], *(x for x in (e["alarm"], e["bell"]) if x), *(g for g, _c in self._gates()),
               *x["guard"], *x["problems"]]
        self._state_unsub = async_track_state_change_event(self.hass, ids, self._on_state) if ids else None

    @callback
    @perf.timed("wachwerk.zustand")
    def _on_state(self, event) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        self.haus.push_status()  # Panel (Melder, Türen, Klingel …) sofort nachziehen
        e = self.entities()
        if new is not None and new.entity_id == e.get("bell") and self._is_ring(old, new):
            self._ring(new)
        if new is not None and new.state == "on" and (old is None or old.state != "on") and new.entity_id in self.more()["guard"]:
            self.hass.async_create_task(self._async_guard(new.entity_id))
        if new is not None and old is not None and old.state not in BAD and new.state not in BAD and new.state != old.state:
            eid = new.entity_id
            if eid in e["doors"] or eid in [g for g, _c in self._gates()]:
                opened = new.state in WINDOW_OPEN or new.state in ("on", "opening")
                self._event("door_open" if opened else "door_close", f"{self._name(eid)} {'geöffnet' if opened else 'geschlossen'}")
            elif eid == e.get("alarm"):
                self._event("alarm", f"Alarmanlage {ALARM_TXT.get(new.state, new.state)}")
        self.hass.async_create_task(self.async_evaluate())

    # ------------------------------------------------------------ Heute (Zeitleiste)
    def _event(self, kind: str, text: str, by: str | None = None) -> None:
        now = dt_util.utcnow().timestamp()
        ev = [x for x in self._persist.get("events") or [] if now - x["t"] < 2 * 86400]
        ev.append({"t": round(now), "k": kind, "x": text + (f" · {by}" if by else "")})
        self._persist["events"] = ev[-300:]
        self._save()

    def today(self) -> list[dict[str, Any]]:
        start = dt_util.start_of_local_day().timestamp()
        return [x for x in self._persist.get("events") or [] if x["t"] >= start]

    @callback
    def _on_house(self) -> None:
        away = bool(getattr(self.haus, "away", False))
        if self._was_away is False and away and self.settings.get("ww_leave_check", True):
            self.leave_check(notify=True)
        self._was_away = away
        # Urlaub aus einem Guss: zu Beginn Alarmanlage scharf, nach der Rückkehr (Urlaub vorbei und jemand zu Hause) wieder unscharf
        vac = bool(getattr(self.haus, "vacation", False))
        if vac and self.settings.get("ww_vac_arm") and not self._persist.get("vac_armed") and self.entities().get("alarm"):
            self._persist["vac_armed"] = True
            self._save()
            self.hass.async_create_task(self.async_alarm("away", "Urlaub beginnt"))
        elif not vac and not away and self._persist.get("vac_armed"):
            self._persist["vac_armed"] = False
            self._save()
            if self.settings.get("ww_vac_disarm", True):
                self.hass.async_create_task(self.async_alarm("off", "zurück aus dem Urlaub"))

    @perf.timed("wachwerk.minute")
    async def _async_tick(self, _now=None) -> None:
        await self.async_evaluate()
        if self.settings.get("ww_nas", True):
            self._nas_scan()
        if self.settings.get("ww_network", True):
            self._net_scan()
        sec = self._persist.get("sec") or {}
        if self.settings.get("ww_sec", True) and dt_util.utcnow().timestamp() - (sec.get("t") or 0) > 300:
            await self.async_security()

    # ------------------------------------------------------------ NAS (QNAP) und Backups
    def _nas_scan(self, now: float | None = None) -> list[dict[str, Any]]:
        """NAS einlesen, Speicher-Verlauf je Tag merken, Probleme melden; Backups von Home Assistant prüfen."""
        from . import nas  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        p = self._persist
        hist = p.setdefault("nas_hist", {})
        lst = nas.collect(self.hass, hist, now)
        changed = False
        down = p.setdefault("nas_down", {})
        for n in lst:
            for v in n["volumes"]:
                before = (hist.get(f"{n['id']}:{v['name']}") or [[0]])[-1][0]
                nas.record(hist, f"{n['id']}:{v['name']}", v["pct"], now)
                changed |= hist[f"{n['id']}:{v['name']}"][-1][0] != before if v["pct"] is not None else False
            # nicht erreichbar ab 10 Min.
            if not n["on"]:
                if n["id"] not in down:
                    down[n["id"]] = round(now)
                    changed = True
                if now - down[n["id"]] >= 600:
                    acts = [{"title": "Aufwecken", "do": "ww_nas_wake", "data": {"id": n["id"]}}] if self._nas_macs(n) else []
                    self.haus.notify(f"ww_nas_off:{n['id']}", "nas", f"{n['name']} nicht erreichbar", f"seit {self._dur((now - down[n['id']]) / 60)} – Strom bzw. Netzwerk prüfen",
                                     actions=acts + [{"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
            elif n["id"] in down:
                mins = (now - down.pop(n["id"])) / 60
                changed = True
                self.haus.clear(f"ww_nas_off:{n['id']}")
                if mins >= 10:
                    self._event("net", f"{n['name']} wieder erreichbar – war {self._dur(mins)} weg")
            told = set(p.get("nas_told") or [])
            now_ids = set()
            for i in n["issues"]:
                if i["id"] == "off":
                    continue
                key = f"ww_nas:{n['id']}:{i['id']}"
                now_ids.add(key)
                if key not in told:
                    told.add(key)
                    changed = True
                    self.log.add("security", f"{n['name']}: {i['text']}", None, module="netzwerk")
                    self._event("net", f"{n['name']}: {i['text']}")
                hint = ("Platte tauschen – vorher sichern!" if i["id"].startswith("drive:") else "Aufräumen oder erweitern" if i["id"].startswith("vol:")
                        else "Lüftung und Staub prüfen" if "hot" in i["id"] or i["id"] == "temp" else "Im QNAP-Menü (QTS) nachsehen")
                self.haus.notify(key, "nas", f"{n['name']}: {i['text']}", hint, actions=[{"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
            for key in [k for k in told if k.startswith(f"ww_nas:{n['id']}:") and k not in now_ids]:
                told.discard(key)
                self.haus.clear(key)
                changed = True
            p["nas_told"] = sorted(told)[-100:]
            # wichtig auf der Netzwerk-Seite (einmal vorschlagen – wer es abwählt, bleibt dabei)
            net = getattr(self, "_net", None)
            if net and n["on"]:
                auto = set(p.get("net_auto") or [])
                watch = set(p.get("net_watch") or [])
                for d in net["devices"]:
                    if d["key"] not in auto and (str(d["name"]).lower() == n["name"].lower() or (d.get("ha") or {}).get("id") == n["id"]):
                        auto.add(d["key"])
                        watch.add(d["key"])
                        changed = True
                p["net_auto"], p["net_watch"] = sorted(auto), sorted(watch)
        wk = p.get("nas_wake")
        if wk:
            n = next((x for x in lst if x["id"] == wk["id"]), None)
            if n is not None and n["on"]:
                p["nas_wake"] = None
                changed = True
                mins = (now - wk["at"]) / 60
                self.haus.notify(f"ww_nas_wake:{n['id']}", "nas", f"{n['name']} ist wach", f"nach {max(1, round(mins))} Min. erreichbar")
                self._event("net", f"{n['name']} aufgeweckt")
            elif now - wk["at"] > 300:
                p["nas_wake"] = None
                changed = True
                name = n["name"] if n else "NAS"
                self.haus.notify(f"ww_nas_wake:{wk['id']}", "nas", f"{name} reagiert nicht", "Wake-on-LAN im QNAP eingeschaltet? (Systemsteuerung › Hardware › Allgemein) – sonst Strom prüfen")
                self.log.add("security", f"{name} reagiert nicht auf Wake-on-LAN", None, module="netzwerk")
        self._nas = lst
        # Backups von Home Assistant
        b = nas.backup_info(self.hass, [n["name"] for n in lst], now)
        self._backup = b
        if b and b.get("failed"):
            f = b["failed"]
            self.haus.notify(f"ww_backup_fail:{f['at']}", "nas", "Backup fehlgeschlagen",
                             (f"{f['why']} – " if f.get("why") else "") + "Einstellungen › System › Backups prüfen")
            if p.get("backup_fail_told") != f["at"]:
                p["backup_fail_told"] = f["at"]
                self.log.add("security", "Backup fehlgeschlagen", f.get("why") or "", module="netzwerk")
                changed = True
        if changed:
            self._save()
        return lst

    def _nas_macs(self, n: dict[str, Any]) -> list[str]:
        """MAC-Adressen des NAS aus der Netzwerk-Seite (gleicher Name bzw. gleiches Gerät)."""
        net = getattr(self, "_net", None) or {}
        return [d["mac"] for d in net.get("devices") or [] if d.get("mac") and (str(d["name"]).lower() == n["name"].lower() or (d.get("ha") or {}).get("id") == n["id"])]

    async def async_nas_wake(self, nas_id: str, by: str | None = None) -> bool:
        """NAS per Wake-on-LAN wecken: Knopf der Integration „Wake on LAN“, sonst Dienst wake_on_lan.send_magic_packet."""
        from . import nas  # noqa: PLC0415
        lst = getattr(self, "_nas", None) or self._nas_scan()
        n = next((x for x in lst if x["id"] == nas_id), None) or (lst[0] if lst and not nas_id else None)
        if n is None:
            return False
        macs = self._nas_macs(n)
        btns = nas.wol_buttons(self.hass, macs)
        ok = False
        try:
            if btns:
                await self.hass.services.async_call("button", "press", {"entity_id": btns}, blocking=True)
                ok = True
            elif macs and self.hass.services.has_service("wake_on_lan", "send_magic_packet"):
                for m in macs:
                    await self.hass.services.async_call("wake_on_lan", "send_magic_packet", {"mac": m}, blocking=True)
                ok = True
        except Exception as err:  # noqa: BLE001
            self.log.add("error", f"{n['name']} aufwecken fehlgeschlagen", str(err), module="netzwerk")
            return False
        if ok:
            self._persist["nas_wake"] = {"id": n["id"], "at": round(dt_util.utcnow().timestamp())}
            self.haus.clear(f"ww_nas_wake:{n['id']}")
            self.log.add("security", f"{n['name']} wird aufgeweckt", by or "", module="netzwerk")
            self._save()
            self.haus.push_status()
        return ok

    def nas_status(self) -> dict[str, Any] | None:
        if not self.settings.get("ww_nas", True):
            return None
        from . import nas  # noqa: PLC0415
        lst = getattr(self, "_nas", None)
        if lst is None:
            lst = self._nas_scan()
        b = getattr(self, "_backup", None)
        if not lst and not b:
            return None
        wol = {n["id"]: bool(nas.wol_buttons(self.hass, macs := self._nas_macs(n)) or (macs and self.hass.services.has_service("wake_on_lan", "send_magic_packet")))
               for n in lst}
        return {"list": [{**n, "wol": wol.get(n["id"], False)} for n in lst], "backup": b, "disabled": nas.disabled_hint(self.hass) if lst else [],
                "wake": self._persist.get("nas_wake")}

    # ------------------------------------------------------------ Netzwerk (Geräte aus FRITZ!Box Netzwerk)
    def _net_scan(self, now: float | None = None) -> dict[str, Any]:
        """Geräte einlesen; beim ersten Mal alle als bekannt merken; neue Geräte und wichtige Geräte offline melden."""
        from . import netzwerk  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        p = self._persist
        res = netzwerk.collect(self.hass, p, now)
        known = p.setdefault("net_known", {})
        if not p.get("net_init") and res["devices"]:
            for d in res["devices"]:
                known.setdefault(d["key"], {"name": d["name"], "t": round(now)})
            p["net_init"] = round(now)
            self.log.add("security", "Netzwerk eingelesen", f"{res['n']} Geräte als bekannt gemerkt", module="netzwerk")
            self._save()
            res = netzwerk.collect(self.hass, p, now)
        told = p.setdefault("net_told", [])
        for d in res["devices"]:
            if d["new"] and d["key"] not in told and self.settings.get("ww_net_new", True):
                told.append(d["key"])
                what = " · ".join(x for x in (d["ip"], netzwerk.NETS.get(d["net"]), d["conn"]) if x)
                self.haus.notify(f"ww_netnew:{d['key']}", "net", "Neues Gerät im Netz", f"{d['name']} – {what}",
                                 actions=[{"title": "Kenne ich", "do": "ww_net_known", "data": {"key": d["key"]}},
                                          {"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
                self._event("net", f"Neues Gerät: {d['name']}")
                self.log.add("security", "Neues Gerät im Netz", f"{d['name']} · {what}", module="netzwerk")
                self._save()
            if d["watch"]:
                key = f"ww_netwatch:{d['key']}"
                if not d["on"] and d["last"] and now - d["last"] >= 1800:
                    self.haus.notify(key, "net", f"{d['name']} offline", f"seit {self._dur((now - d['last']) / 60)} nicht im Netz")
                elif d["on"]:
                    self.haus.clear(key)
        p["net_told"] = told[-200:]
        self._net = res
        return res

    async def async_network(self, action: str, key: str = "", value: Any = None, by: str | None = None) -> dict[str, Any]:
        """known (Kenne ich, optional mit Name) · forget · want (Soll-Netz heim/smart/gast/None) · watch (wichtig an/aus) · scan."""
        p = self._persist
        res = getattr(self, "_net", None) or self._net_scan()
        dev = next((d for d in res["devices"] if d["key"] == key), None)
        name = (dev or {}).get("name") or key
        if action == "known" and key:
            p.setdefault("net_known", {})[key] = {"name": str(value).strip()[:60] if value else name, "t": round(dt_util.utcnow().timestamp())}
            self.haus.clear(f"ww_netnew:{key}")
            self.log.add("security", f"Netzwerk: {name} ist bekannt", by or "", module="netzwerk")
        elif action == "forget" and key:
            (p.get("net_known") or {}).pop(key, None)
            p["net_told"] = [k for k in p.get("net_told") or [] if k != key]
        elif action == "want" and key:
            w = p.setdefault("net_want", {})
            if value in ("heim", "smart", "gast"):
                w[key] = value
            else:
                w.pop(key, None)
        elif action == "watch" and key:
            ws = set(p.get("net_watch") or [])
            ws.add(key) if value else ws.discard(key)
            p["net_watch"] = sorted(ws)
            if not value:
                self.haus.clear(f"ww_netwatch:{key}")
        res = self._net_scan()
        self._save()
        self.haus.push_status()
        return self.network_full(res)

    def network_full(self, res: dict[str, Any] | None = None) -> dict[str, Any]:
        from . import netzwerk  # noqa: PLC0415
        res = res or getattr(self, "_net", None) or self._net_scan()
        now = dt_util.utcnow().timestamp()
        return {**res, "outages": [o for o in self._persist.get("net_outages") or [] if now - o["at"] < 30 * 86400],
                "throughput": netzwerk.throughput(self.hass), "mesh": netzwerk.mesh(self.hass)}

    def network_summary(self) -> dict[str, Any] | None:
        res = getattr(self, "_net", None)
        if not res or not res["devices"]:
            return {"n": 0, "source": None} if self.settings.get("ww_network", True) else None
        by = {d["key"]: d for d in res["devices"]}
        return {"n": res["n"], "online": res["online"], "guest": res["guest"], "wlan": res["wlan"], "lan": res["lan"], "source": res["source"],
                "new": [{"key": k, "name": by[k]["name"], "ip": by[k]["ip"]} for k in res["new"]][:10],
                "wrong": len(res["wrong"]), "watch_off": [by[k]["name"] for k in res["watch_off"]],
                "outages30": len([o for o in self._persist.get("net_outages") or [] if dt_util.utcnow().timestamp() - o["at"] < 30 * 86400])}

    # ------------------------------------------------------------ Sicherheits-Check
    async def async_security(self, check: str | None = None, done: bool | None = None, by: str | None = None) -> dict[str, Any]:
        """Sicherheits-Check neu rechnen; mit check/done einen Punkt der Checkliste abhaken bzw. wieder öffnen."""
        from . import sicherheit  # noqa: PLC0415
        marks = self._persist.setdefault("sec_done", {})
        if check:
            if done:
                marks[check] = round(dt_util.utcnow().timestamp())
            else:
                marks.pop(check, None)
            label = next((t for k, t, _x in sicherheit.CHECKLIST if k == check), check)
            self.log.add("security", f"Sicherheits-Check: {label} {'erledigt' if done else 'wieder offen'}", by or "", module="wachwerk")
        old = self._persist.get("sec") or {}
        res = await sicherheit.async_check(self.hass, self.haus, marks)
        net = getattr(self, "_net", None)
        if net and net.get("devices") and any(d.get("want") for d in net["devices"]):
            wrong = [d["name"] for d in net["devices"] if d["wrong"]]
            res["items"].append({"id": "netsplit", "grp": "Netzwerk", "lvl": "warn" if wrong else "ok",
                                 "title": f"{len(wrong)} Gerät{'e' if len(wrong) != 1 else ''} im falschen Netz" if wrong else "Alle Geräte im richtigen Netz",
                                 "text": ", ".join(wrong[:5]), "fix": "Wachwerk › Netzwerk: Gerät ins Soll-Netz umziehen (FritzBox: WLAN bzw. Gastzugang)" if wrong else ""})
            res["lvl"] = "bad" if any(i["lvl"] == "bad" for i in res["items"]) else "warn" if any(i["lvl"] == "warn" for i in res["items"]) else "ok"
            res["warn"] = sum(1 for i in res["items"] if i["lvl"] != "ok")
        worse = [i for i in res["items"] if i["lvl"] != "ok" and i["id"] not in {x["id"] for x in old.get("items") or [] if x["lvl"] != "ok"}]
        if old and worse:
            self.log.add("security", "Sicherheits-Check: neuer Hinweis", " · ".join(i["title"] for i in worse), module="wachwerk")
        self._persist["sec"] = res
        self._save()
        self.haus.push_status()
        return res

    # ------------------------------------------------------------ Klingel
    @staticmethod
    def _is_ring(old, new) -> bool:
        """Klingeln erkennen: Ereignis bzw. Knopf = jeder neue Zeitstempel (auch das erste Mal nach „unbekannt“);
        Schalter, Binärsensor, Helfer = Wechsel auf „an“."""
        if old is None or new is None or new.state in BAD or new.state == old.state:
            return False
        stamp = new.entity_id.split(".")[0] in ("event", "button", "input_button")
        if old.state in BAD and not (stamp and old.state == "unknown"):
            return False
        if new.entity_id.split(".")[0] in ("binary_sensor", "switch", "input_boolean", "light"):
            return new.state == "on"
        return True

    def _ring(self, st) -> None:
        now = dt_util.utcnow()
        last = self._persist.get("bell_last")
        if last and now.timestamp() - dt_util.parse_datetime(last).timestamp() < 5:
            return  # Prellen (z. B. Schalter schaltet kurz zweimal) zählt einmal
        # Zeitmessung: wann kam das Klingeln in Home Assistant an (Ereignis-Zeitstempel bzw. Zustandswechsel), wann hat Hauswerk es gesehen
        t0 = None
        if st.entity_id.split(".")[0] in ("event", "button", "input_button"):
            d = dt_util.parse_datetime(str(st.state)) if st.state not in BAD else None
            t0 = d.timestamp() if d is not None else None
        if t0 is None and getattr(st, "last_changed", None) is not None:
            t0 = st.last_changed.timestamp()
        self._bell_meas = {"t0": t0 if t0 is not None and abs(now.timestamp() - t0) < 60 else now.timestamp(), "seen": now.timestamp()}
        self._persist["bell_last"] = now.isoformat()
        rings = [r for r in self._persist.get("bell_log") or [] if now.timestamp() - dt_util.parse_datetime(r).timestamp() < 7 * 86400]
        self._persist["bell_log"] = rings[-199:] + [now.isoformat()]
        cam = self.settings.get("ww_camera")
        self.haus.notify(f"ww_bell_{int(now.timestamp())}", "bell", "Es hat geklingelt",
                         "an der Haustür" + ("" if not getattr(self.haus, "away", False) else " – niemand zu Hause"),
                         image=f"/api/camera_proxy/{cam}" if cam else None,
                         actions=[{"title": "Wachwerk öffnen", "uri": "/hauswerk/wachwerk/sicherheit"}])
        self.log.add("security", "Es hat geklingelt", self._name(st.entity_id), module="wachwerk")
        mute = self._bell_mute_why()
        self._event("bell", "Es hat geklingelt" + (f" ({mute} – Gong leise)" if mute else ""))
        self._save()
        if self.settings.get("ww_bell_sound") or self.settings.get("ww_bell_light"):
            self.hass.async_create_task(self._async_bell_signal(mute))

    # ------------------------------------------------------------ Klingel-Signal (Gong und Licht)
    BELL_COLORS = {"yellow": ("gelb", [60, 100]), "red": ("rot", [0, 100]), "green": ("grün", [120, 100]), "blue": ("blau", [225, 100]),
                   "purple": ("lila", [280, 100]), "white": ("weiß", [0, 0])}

    def _bell_mute_why(self) -> str:
        """Warum kein Gong: Klingel-Ruhezeit bzw. der gewählte Schalter (z. B. Fokus) ist an. Leer = Gong spielen."""
        if self._quiet_now():
            return "Ruhezeit"
        m = self.settings.get("ww_bell_mute")
        st = self.hass.states.get(m) if m else None
        return self._name(m) if st is not None and st.state == "on" else ""

    def _radio_diag(self) -> str:
        """Funklage zum Klingeln (fürs Protokoll): Duty Cycle der Homematic-Zentralen/Access-Points und die Sperre des Gongs."""
        bits = []
        for st in self.hass.states.async_all():
            eid = st.entity_id
            if eid.startswith("sensor.") and eid.endswith("_duty_cycle_level") and st.state not in BAD:
                bits.append(f"{self._name(eid).replace(' Duty Cycle Level', '').replace(' Duty cycle level', '')} {st.state} %")
        snd = self.settings.get("ww_bell_sound")
        if snd:
            lock = geraet.sibling(self.hass, snd, lambda e, s: e.startswith("binary_sensor.") and e.endswith("_duty_cycle")) \
                or ("binary_sensor." + snd.split(".", 1)[1] + "_duty_cycle")
            lst = self.hass.states.get(lock)
            if lst is not None and lst.state not in BAD:
                bits.append(f"Gong-Sperre {'AN' if lst.state == 'on' else 'aus'}")
        return " · ".join(bits[:5])

    async def _async_bell_signal(self, mute: str) -> None:
        s = self.settings
        done: list[str] = []
        meas = getattr(self, "_bell_meas", None) or {"t0": dt_util.utcnow().timestamp(), "seen": dt_util.utcnow().timestamp()}
        meas["cmd"] = dt_util.utcnow().timestamp()
        watch = [e for e in (s.get("ww_bell_light"), s.get("ww_bell_sound") if not mute else None) if e and self.hass.states.get(e) is not None]
        meas["want"] = watch
        self._bell_meas = meas
        if getattr(self, "_bell_meas_unsub", None):
            self._bell_meas_unsub()
        self._bell_meas_unsub = async_track_state_change_event(self.hass, watch, self._on_bell_confirm) if watch else None
        from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
        if getattr(self, "_bell_meas_timer", None):
            self._bell_meas_timer()
        self._bell_meas_timer = async_call_later(self.hass, 6, self._bell_meas_done)
        snd = s.get("ww_bell_sound")
        if snd and not mute:
            vol = max(0, min(100, float(s.get("ww_bell_vol") or 40))) / 100
            secs = max(1, min(60, float(s.get("ww_bell_secs") or 5)))
            tone = str(s.get("ww_bell_tone") or "").strip()
            try:
                plat = None
                from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
                ent = er.async_get(self.hass).async_get(snd)
                plat = ent.platform if ent is not None else None
            except Exception:  # noqa: BLE001
                plat = None
            if plat == "homematicip_local" or (plat is None and self.hass.services.has_service("homematicip_local", "play_sound")
                                                and re.search(r"mp3|klingel|gong", snd)):
                data = {"entity_id": snd, "volume": round(vol, 2), "on_time": secs, **({"soundfile": tone} if tone else {})}
                await self._call("homematicip_local", "play_sound", data)
            else:
                data = {"entity_id": snd, "volume_level": round(vol, 2), "duration": int(secs), **({"tone": tone} if tone else {})}
                await self._call("siren", "turn_on", data)
            done.append(f"Gong {tone or 'Standard'} {round(vol * 100)} %")
        elif snd:
            done.append(f"Gong leise ({mute})")
        lamp = s.get("ww_bell_light")
        if lamp and self.hass.states.get(lamp) is not None:
            name, hs = self.BELL_COLORS.get(s.get("ww_bell_color") or "yellow", self.BELL_COLORS["yellow"])
            secs = max(1, min(300, float(s.get("ww_bell_light_secs") or 5)))
            if not self._persist.get("bell_light_prev") or self._persist["bell_light_prev"].get("e") != lamp:
                self._persist["bell_light_prev"] = self._light_snapshot(lamp)
            await self._call("light", "turn_on", {"entity_id": lamp, "brightness_pct": 100, "hs_color": hs})
            if getattr(self, "_bell_light_unsub", None):
                self._bell_light_unsub()
            from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
            self._bell_light_unsub = async_call_later(self.hass, secs, self._bell_light_restore)
            done.append(f"Licht {name} {secs:.0f} s")
        meas["done"] = done
        meas["diag"] = self._radio_diag()
        if not watch:
            self._bell_meas_done()

    @callback
    def _on_bell_confirm(self, event) -> None:
        """Erste Zustandsänderung von Lampe bzw. Gong nach dem Befehl = von der Zentrale bestätigt."""
        meas = getattr(self, "_bell_meas", None)
        new = event.data.get("new_state")
        if not meas or new is None or new.state in BAD:
            return
        eid = new.entity_id
        key = "light" if eid == self.settings.get("ww_bell_light") else "sound"
        if key == "light":
            hs = new.attributes.get("hs_color")
            want = self.BELL_COLORS.get(self.settings.get("ww_bell_color") or "yellow", self.BELL_COLORS["yellow"])[1]
            if new.state != "on" or not (hs and abs(float(hs[0]) - want[0]) <= 8 and abs(float(hs[1]) - want[1]) <= 15
                                         or (new.attributes.get("brightness") or 0) >= 250):
                return  # z. B. das Zurückstellen danach – zählt nicht als Bestätigung
        if key not in meas:
            meas[key] = dt_util.utcnow().timestamp()
        if all(("light" if e == self.settings.get("ww_bell_light") else "sound") in meas for e in meas.get("want") or []):
            self._bell_meas_done()

    @callback
    def _bell_meas_done(self, _now=None) -> None:
        """Messung abschließen: Protokoll und die letzten 20 Werte für die Klingel-Karte."""
        meas, self._bell_meas = getattr(self, "_bell_meas", None), None
        for attr in ("_bell_meas_unsub", "_bell_meas_timer"):
            fn = getattr(self, attr, None)
            setattr(self, attr, None)
            if fn:
                fn()
        if not meas or "cmd" not in meas:
            return
        ms = lambda a, b: round((b - a) * 1000) if a is not None and b is not None else None  # noqa: E731
        rec = {"t": round(meas["t0"]), "react": ms(meas["t0"], meas["cmd"]), "light": ms(meas["cmd"], meas.get("light")),
               "sound": ms(meas["cmd"], meas.get("sound"))}
        want = meas.get("want") or []
        if self.settings.get("ww_bell_light") in want and rec["light"] is None:
            rec["light_miss"] = True
        if self.settings.get("ww_bell_sound") in want and rec["sound"] is None:
            rec["sound_miss"] = True
        lat = (self._persist.get("bell_lat") or [])[-19:]
        lat.append(rec)
        self._persist["bell_lat"] = lat
        def sec(v):
            return f"{v} ms" if v < 1000 else f"{v / 1000:.1f} s".replace(".", ",")
        bits = [f"erkannt {dt_util.as_local(dt_util.utc_from_timestamp(meas['t0'])).strftime('%H:%M:%S')}", f"Befehl +{sec(rec['react'] or 0)}"]
        if self.settings.get("ww_bell_light") in want:
            bits.append(f"Licht bestätigt +{sec(rec['light'])}" if rec["light"] is not None else "Licht: keine Bestätigung")
        if self.settings.get("ww_bell_sound") in want:
            bits.append(f"Gong bestätigt +{sec(rec['sound'])}" if rec["sound"] is not None else "Gong: keine Rückmeldung")
        self.log.add("security", "Klingel-Signal", " · ".join((meas.get("done") or []) + bits + ([f"Funk: {meas['diag']}"] if meas.get("diag") else [])),
                     module="wachwerk")
        self._save()
        self.haus.push_status()

    def bell_latency(self) -> dict[str, Any] | None:
        """Median und letzter Wert der Zeitmessung (Klingel-Karte)."""
        lat = self._persist.get("bell_lat") or []
        if not lat:
            return None
        def med(k: str) -> int | None:
            v = sorted(x[k] for x in lat if x.get(k) is not None)
            return v[len(v) // 2] if v else None
        return {"n": len(lat), "last": lat[-1], "react": med("react"), "light": med("light"), "sound": med("sound"),
                "light_miss": sum(1 for x in lat if x.get("light_miss")), "slow": sum(1 for x in lat if (x.get("light") or 0) > 3000)}

    def _light_snapshot(self, lamp: str) -> dict[str, Any]:
        st = self.hass.states.get(lamp)
        a = st.attributes if st is not None else {}
        return {"e": lamp, "on": st is not None and st.state == "on", "brightness": a.get("brightness"), "mode": a.get("color_mode"),
                "hs": list(a["hs_color"]) if a.get("hs_color") else None, "ct": a.get("color_temp_kelvin")}

    @callback
    def _bell_light_restore(self, _now=None) -> None:
        self._bell_light_unsub = None
        prev = self._persist.pop("bell_light_prev", None)
        if not prev:
            return
        lamp = prev["e"]
        if not prev.get("on"):
            data, svc = {"entity_id": lamp}, "turn_off"
        else:
            data, svc = {"entity_id": lamp}, "turn_on"
            if prev.get("brightness"):
                data["brightness"] = prev["brightness"]
            if prev.get("mode") == "color_temp" and prev.get("ct"):
                data["color_temp_kelvin"] = prev["ct"]
            elif prev.get("hs"):
                data["hs_color"] = prev["hs"]
        self.hass.async_create_task(self._call("light", svc, data))
        self._save()

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=False, context=self._ctx)
        except Exception as err:  # noqa: BLE001
            self.log.add("security", "Klingel-Signal ging nicht", f"{domain}.{service}: {err}", module="wachwerk")

    # ------------------------------------------------------------ Auswertung
    def _on(self, eid: str) -> bool:
        st = self.hass.states.get(eid)
        if st is not None and eid.startswith("sensor."):
            # DWD-Warnungen: Stufe bzw. Anzahl > 0
            return (_f(st.attributes.get("warning_count")) or _f(st.state) or 0) > 0
        return st is not None and st.state in ("on", "open", "opening", "detected")

    def _explicit_migrate(self, now: float) -> None:
        """Einmalig: was Wachwerk bisher automatisch gefunden hat, fest zuteilen. Danach gilt nur noch die Zuteilung – leer = Funktion aus."""
        if self.settings.get("ww_explicit"):
            return
        state = getattr(self.hass, "state", None)
        if state is not None and str(state) not in ("running", "CoreState.running"):
            return
        if now - getattr(self, "_loaded_at", now) < 180:
            return  # Integrationen nach dem Start erst laden lassen
        e, x = self.entities(), self.more()
        s = self.settings
        new = {
            "ww_smoke": e["smoke"], "ww_co": e["co"], "ww_water": e["water"], "ww_warn": e["warn"], "ww_doors": e["doors"],
            "ww_alarm": e["alarm"], "ww_bell": e["bell"], "ww_awnings": self.awnings(), "ww_gates": [g for g, _c in self._gates()],
            "ww_guard_sensors": x["guard"] if s.get("ww_guard", True) else [], "ww_camera": s.get("ww_camera") or x.get("camera"),
            "ww_net_internet": x.get("internet"), "ww_net_devices": x.get("devices") or [], "ww_power_watch": x.get("witness") or [],
            "ww_problem_list": x.get("problems") or [], "ww_fridge": x.get("fridge"),
            "ww_pollen_entities": [p["entity"] for p in self.pollen()],
        }
        taken = {k: v for k, v in new.items() if v and not s.get(k)}
        s.update(taken)
        s["ww_explicit"] = True
        self._save()
        self._track()
        n = sum(len(v) if isinstance(v, list) else 1 for v in taken.values())
        self.log.add("security", "Wachwerk: Geräte fest zugeteilt",
                     f"{n} bisher automatisch gefundene Geräte übernommen – ab jetzt nur nach Zuteilung, leer = aus", module="wachwerk")

    async def async_evaluate(self) -> None:
        now = dt_util.utcnow().timestamp()
        self._explicit_migrate(now)
        e = self.entities()
        # Rauch / CO: Ernstfall
        fire = [x for x in e["smoke"] + e["co"] if self._on(x)]
        if fire and "fire" not in self._active:
            self._active.add("fire")
            kind = "CO-Alarm" if all(x in e["co"] for x in fire) else "Rauchalarm"
            names = ", ".join(self._name(x) for x in fire)
            done = await self._async_fire_actions()
            self.haus.notify("ww_fire", "smoke", f"{kind}!", f"{names}{' – ' + done if done else ''}", image=self._image())
            self.log.add("security", kind, f"{names}{' · ' + done if done else ''}", module="wachwerk")
            self._event("fire", f"{kind}: {names}")
        elif not fire and "fire" in self._active:
            self._active.discard("fire")
            self.haus.clear("ww_fire")
            self.log.add("security", "Rauch- bzw. CO-Alarm vorbei", None, module="wachwerk")
        # Wasser
        wet = [x for x in e["water"] if self._on(x)]
        if wet:
            where = ", ".join(f"{a}: {self._name(x)}" if (a := self._area(x)) and a.lower() not in self._name(x).lower() else self._name(x) for x in wet)
            if "water" not in self._active:
                done = await self._async_water_actions()
                self._water_done = done
                self.log.add("security", "Wasser erkannt", where + (f" · {done}" if done else ""), module="wachwerk")
                self._event("water", f"Wasser erkannt: {where}")
            done = getattr(self, "_water_done", "")
            self.haus.notify("ww_water", "water", "Wasser erkannt!", where + (f" – {done}" if done else ""))
            self._active.add("water")
        else:
            if "water" in self._active:
                self.log.add("security", "Wassermelder wieder trocken", None, module="wachwerk")
            self._active.discard("water")
            self.haus.clear("ww_water")
        # amtliche Warnungen
        for x in e["warn"]:
            key = f"ww_warn:{x}"
            if self._on(x):
                await self._async_warn_details(x)
                title, text = self._warn_text(x)
                self.haus.notify(key, "warn", title, text)
                if key not in self._active:
                    self.log.add("security", title, text, module="wachwerk")
                    self._event("warn", title)
                self._active.add(key)
            else:
                self._active.discard(key)
                self.haus.clear(key)
        await self._async_weather_guard(e, now)
        self._silent_check(e, now)
        self._pollen_check()
        x = self.more()
        self._heartbeat(now)
        self._net_check(x, now)
        self._ap_check(now)
        self._power_check(x, now)
        self._problem_check(x, now)
        self._fridge_check(x, now)
        self._frost_check(now)
        self._uv_check(now)
        await self._async_gate(now)
        await self._async_bell_quiet()
        # Türen und Tore lange offen
        lim = float(self.settings.get("ww_door_min") or 30) * 60
        for x in e["doors"]:
            st = self.hass.states.get(x)
            key = f"ww_door:{x}"
            if st is not None and st.state in WINDOW_OPEN and now - st.last_changed.timestamp() >= lim:
                self.haus.notify(key, "door", f"{self._name(x)} offen", f"seit {int((now - st.last_changed.timestamp()) // 60)} Min.",
                                 actions=([{"title": "Schließen", "do": "ww_close", "data": {"eid": x}}] if x.startswith("cover.") else [])
                                 + [{"title": "In 30 Min.", "do": "snooze", "minutes": 30}, {"title": "Gesehen", "do": "ack"}])
            else:
                self.haus.clear(key)

    # ------------------------------------------------------------ Wetter-Schutz
    def awnings(self) -> list[str]:
        chosen = [x for x in self.settings.get("ww_awnings") or [] if x]
        if chosen or self.settings.get("ww_explicit"):
            return chosen
        out = []
        for eid in self._ids("cover"):
            st = self.hass.states.get(eid)
            hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
            if (st is not None and st.attributes.get("device_class") == "awning") or any(w in hay for w in ("markise", "awning", "sonnensegel")):
                out.append(eid)
        return out

    def _warn_parts(self, eid: str) -> list[tuple[str, float | None]]:
        """Texte und Stufen einer Warnquelle: NINA (headline/severity) bzw. DWD (warning_N_name/level)."""
        st = self.hass.states.get(eid)
        if st is None:
            return []
        a = st.attributes
        out = []
        for i in range(1, 11):
            name = a.get(f"warning_{i}_name") or a.get(f"warning_{i}_headline")
            if name:
                out.append((f"{name} {a.get(f'warning_{i}_description') or ''}", _f(a.get(f"warning_{i}_level"))))
        if not out:
            sev = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}.get(str(a.get("severity") or self._nina_sensors(eid).get("severity") or "").lower())
            title, text = self._warn_text(eid)
            out.append((f"{title} {a.get('event') or ''} {text}", sev))
        return out

    def severe(self) -> dict[str, Any] | None:
        """Aktive Unwetterwarnung: Sturm/Orkan (ab Stufe 2) bzw. Gewitter, Hagel, Starkregen."""
        best = None
        hail = False
        for x in self.entities()["warn"]:
            if not self._on(x):
                continue
            for text, level in self._warn_parts(x):
                t = text.lower()
                kind = "wind" if any(w in t for w in WIND_WORDS) and (level is None or level >= 2) else "thunder" if any(w in t for w in THUNDER_WORDS) else None
                if "gewitter" in t and any(w in t for w in ("orkan", "sturm")) and (level or 0) >= 3:
                    kind = "wind"
                if kind and (best is None or (kind == "wind" and best["kind"] != "wind")):
                    best = {"kind": kind, "title": text.strip().split("\n")[0][:80], "entity": x}
                if "hagel" in t:
                    hail = True
        if best is not None:
            best["hail"] = hail and bool(self.settings.get("ww_wx_hail", True))
        return best

    def _forecast_threat(self, now: float) -> dict[str, Any] | None:
        """Gewitter bzw. Sturmböen in der Stunden-Vorhersage der nächsten Stunden."""
        hours = float(self.settings.get("ww_wx_hours") or 3)
        limit = float(self.haus.settings.get("storm_kmh") or 70)
        for h in getattr(self.haus, "hourly", None) or []:
            if h["ts"] + 3600 < now or h["ts"] > now + hours * 3600:
                continue
            if h.get("thunder"):
                return {"kind": "thunder", "ts": h["ts"], "what": "Gewitter"}
            if h.get("gust") is not None and h["gust"] >= limit:
                return {"kind": "wind", "ts": h["ts"], "what": f"Sturmböen bis {round(h['gust'])} km/h"}
        return None

    def _open_windows(self) -> list[str]:
        data = self.hass.data.get(DOMAIN) or {}
        ctl = data.get(MODULE_HEATING)
        out = []
        for room in (getattr(ctl, "rooms", None) or {}).values():
            for w in room.get("windows") or []:
                st = self.hass.states.get(w)
                if st is not None and st.state in WINDOW_OPEN:
                    nm = self._name(w)
                    out.append(nm if (room.get("name") or "") in nm else f"{room.get('name')}: {nm}")
        return out

    async def _async_weather_guard(self, e: dict, now: float) -> None:
        """Unwetter: Markisen ein, Rollläden auf Sturmstellung, Mäher in die Station; offene Fenster vorher melden."""
        on = self.settings.get("ww_wx", True)
        sev = self.severe() if on else None
        self.haus.severe = sev if sev else None
        key = f"{sev['kind']}:{sev['entity']}" if sev else None
        if sev and (self._wx or {}).get("key") != key:
            done = []
            if self.settings.get("ww_wx_awnings", True):
                aw = [a for a in self.awnings() if (st := self.hass.states.get(a)) is not None and st.state not in ("closed", "closing")]
                if aw:
                    await self.hass.services.async_call("cover", "close_cover", {"entity_id": aw}, blocking=False, context=self._ctx)
                    done.append("Markisen eingefahren" if len(aw) > 1 else f"{self._name(aw[0])} eingefahren")
            data = self.hass.data.get(DOMAIN) or {}
            if sev["kind"] == "wind" and self.settings.get("ww_wx_covers", True) and data.get(MODULE_SHUTTER) is not None:
                done.append("Rollläden auf Sturmstellung")
            elif sev.get("hail") and data.get(MODULE_SHUTTER) is not None:
                done.append("Rollläden runter (Hagelschutz)")
            if self.settings.get("ww_wx_mower", True) and data.get(MODULE_GARDEN) is not None:
                done.append("Mäher fährt in die Station")
            wins = self._open_windows() if self.settings.get("ww_wx_windows", True) else []
            msg = " · ".join(done) + (f"{' · ' if done else ''}noch offen: {', '.join(wins[:6])}" if wins else "")
            self._wx = {"key": key, "since": dt_util.utcnow().isoformat(), "title": sev["title"], "kind": sev["kind"], "done": done}
            if msg:
                self.haus.notify("ww_wx", "warn", f"Unwetterschutz: {sev['title']}", msg)
            self.log.add("security", "Unwetterschutz", f"{sev['title']} – {', '.join(done) or 'nur Warnung'}", module="wachwerk")
            self._event("warn", f"Unwetterschutz: {sev['title']}")
        elif not sev and self._wx:
            self.log.add("security", "Unwetterschutz beendet", self._wx.get("title"), module="wachwerk")
            self._wx = None
            self.haus.clear("ww_wx")
        # offene Fenster vor Gewitter bzw. Sturm (Vorhersage) – einmal je Ereignis, solange etwas offen ist
        threat = self._forecast_threat(now) if on and self.settings.get("ww_wx_windows", True) else None
        wins = self._open_windows() if threat or sev else []
        if (threat or sev) and wins:
            when = dt_util.as_local(dt_util.utc_from_timestamp(threat["ts"])).strftime("%H:%M") if threat else None
            what = threat["what"] if threat else sev["title"]
            title = f"{what} ab {when} Uhr – {len(wins)} {'Fenster' if len(wins) != 1 else 'Fenster'} offen" if when and threat["ts"] > now else f"{what} – {len(wins)} Fenster offen"
            self.haus.notify("ww_wxwin", "storm", title, ", ".join(wins[:8]) + " – bitte schließen",
                             actions=[{"title": "In 30 Min.", "do": "snooze", "minutes": 30}, {"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("ww_wxwin")

    async def _async_warn_details(self, eid: str) -> None:
        """NINA ab Home Assistant 2026.11: Überschrift, Text und Empfehlungen stehen nicht mehr als Attribute am
        Warnungs-Sensor, sondern kommen über die Aktion nina.get_details – je Warnung (Kennung) einmal abfragen."""
        st = self.hass.states.get(eid)
        if st is None or not eid.startswith("binary_sensor.") or st.state != "on" or st.attributes.get("headline"):
            return
        wid = st.attributes.get("id")
        cache = self.__dict__.setdefault("_warn_cache", {})
        if not wid or (cache.get(eid) or (None,))[0] == wid:
            return
        details = None
        try:
            if self.hass.services.has_service("nina", "get_details"):
                resp = await self.hass.services.async_call("nina", "get_details", {"entity_id": eid}, blocking=True, return_response=True)
                details = resp.get(eid, resp) if isinstance(resp, dict) else None
        except Exception:  # noqa: BLE001 - dann Überschrift aus den Sensoren
            _LOGGER.debug("NINA: Einzelheiten nicht abrufbar", exc_info=True)
        cache[eid] = (wid, details if isinstance(details, dict) and details.get("headline") else None)

    def _nina_sensors(self, eid: str) -> dict[str, str]:
        """NINA ab 2026.11: Überschrift, Absender, Schweregrad … als Sensoren desselben Geräts mit derselben Nummer."""
        import re  # noqa: PLC0415
        m = re.search(r"_(\d+)$", eid)
        if not m:
            return {}
        out: dict[str, str] = {}
        keys = {"headline": ("headline", "uberschrift", "ueberschrift"), "sender": ("sender", "absender"),
                "severity": ("severity", "schweregrad"), "url": ("url",)}
        for x in geraet.siblings(self.hass, eid):
            if not x.startswith("sensor.") or not x.endswith(f"_{m.group(1)}"):
                continue
            st = self.hass.states.get(x)
            if st is None or st.state in BAD:
                continue
            for k, words in keys.items():
                if k not in out and any(w in x for w in words):
                    out[k] = st.state
        return out

    def _warn_text(self, eid: str) -> tuple[str, str]:
        """Überschrift und Text einer Warnung – NINA (Attribute bzw. ab 2026.11 Aktion und Sensoren) oder DWD (warning_N_…)."""
        st = self.hass.states.get(eid)
        a = st.attributes if st is not None else {}
        sev = {"minor": "gering", "moderate": "mittel", "severe": "schwer", "extreme": "extrem"}
        if a.get("headline") or a.get("description"):  # NINA bis 2026.10
            title = a.get("headline") or a.get("title") or a.get("event") or "Amtliche Warnung"
            return str(title), str(a.get("description") or a.get("sender") or self._name(eid))[:600]
        cache = getattr(self, "_warn_cache", {}).get(eid)
        d = cache[1] if cache and cache[0] == a.get("id") else None
        if d:
            text = str(d.get("description") or "").strip()
            rec = str(d.get("recommended_actions") or "").strip()
            if rec:
                text = f"{text}\nEmpfehlung: {rec}" if text else f"Empfehlung: {rec}"
            return str(d.get("headline")), (text or str(d.get("sender") or self._name(eid)))[:600]
        if a.get("warning_count") is not None or a.get("warning_1_headline") or a.get("warning_1_name"):  # DWD
            heads, texts = [], []
            for i in range(1, int(_f(a.get("warning_count")) or 10) + 1):
                h = a.get(f"warning_{i}_headline") or a.get(f"warning_{i}_name")
                if not h:
                    continue
                heads.append(str(h))
                desc = " ".join(str(a.get(f"warning_{i}_{k}") or "").strip() for k in ("description", "instruction")).strip()
                if desc:
                    texts.append(desc)
            if heads:
                title = heads[0] if len(heads) == 1 else f"{heads[0]} (+{len(heads) - 1})"
                return title, ("\n".join(texts) or self._name(eid))[:600]
        n = self._nina_sensors(eid)
        if n.get("headline"):
            parts = [n.get("sender"), f"Stufe {sev.get(str(n.get('severity')).lower(), n.get('severity'))}" if n.get("severity") else None]
            return n["headline"], " · ".join(p for p in parts if p) or self._name(eid)
        return str(a.get("title") or a.get("event") or "Amtliche Warnung"), self._name(eid)

    def _image(self) -> str | None:
        cam = self.settings.get("ww_camera")
        return f"/api/camera_proxy/{cam}" if cam else None

    async def _async_fire_actions(self) -> str:
        """Ernstfall: Rollläden hoch (Fluchtweg), Licht an."""
        done = []
        data = self.hass.data.get(DOMAIN) or {}
        if self.settings.get("ww_fire_covers", True):
            rw = data.get(MODULE_SHUTTER)
            covers = list((rw.settings.get("rw_covers") if rw else None) or [])
            if covers:
                await self.hass.services.async_call("cover", "open_cover", {"entity_id": covers}, blocking=False, context=self._ctx)
                done.append("Rollläden hoch")
        if self.settings.get("ww_fire_lights", True):
            lw = data.get(MODULE_LIGHT)
            lights = [x for x in ((lw.settings.get("lw_lights") if lw else None) or []) if x.startswith("light.")]
            if lights:
                await self.hass.services.async_call("light", "turn_on", {"entity_id": lights, "brightness_pct": 100}, blocking=False, context=self._ctx)
                done.append("Licht an")
        return ", ".join(done)

    # ------------------------------------------------------------ Wasser, Melder-Ausfall, Garagentor, Klingel-Ruhezeit
    def _area(self, eid: str) -> str | None:
        return geraet.area_of(self.hass, eid)

    async def _async_water_actions(self) -> str:
        """Wasser: Hauptventil zu, gewählte Steckdosen aus (z. B. Waschmaschine)."""
        done = []
        v = self.settings.get("ww_water_valve")
        if v:
            dom = v.split(".")[0]
            if dom == "valve":
                await self.hass.services.async_call("valve", "close_valve", {"entity_id": v}, blocking=False, context=self._ctx)
            else:
                await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": v}, blocking=False, context=self._ctx)
            done.append(f"{self._name(v)} zu")
        plugs = [x for x in self.settings.get("ww_water_off") or [] if x]
        if plugs:
            await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": plugs}, blocking=False, context=self._ctx)
            done.append(", ".join(self._name(x) for x in plugs) + " aus")
        return " · ".join(done)

    def _last_seen(self, eid: str) -> float | None:
        """Wann hat sich das Gerät des Melders zuletzt gemeldet (irgendeine seiner Entitäten, auch ohne Änderung)?"""
        ids = geraet.device_entities(self.hass, geraet.device_of(self.hass, eid)) or [eid]
        best = None
        for x in ids:
            st = self.hass.states.get(x)
            if st is None or st.state in BAD:
                continue
            ts = getattr(st, "last_reported", None) or getattr(st, "last_updated", None) or getattr(st, "last_changed", None)
            if ts is not None:
                best = max(best or 0, ts.timestamp())
        return best

    def _silent_check(self, e: dict, now: float) -> None:
        """Melder-Ausfall: meldet sich ein Melder lange nicht (Batterie leer, Funk weg), Hinweis – ein stummer Rauchmelder fällt sonst niemandem auf."""
        hours = float(self.settings.get("ww_silent_h") or 0)
        silent = {}
        if hours > 0:
            for x in e["smoke"] + e["co"] + e["water"]:
                st = self.hass.states.get(x)
                if st is None or st.state in BAD:
                    continue
                seen = self._last_seen(x)
                if seen is not None and now - seen >= hours * 3600:
                    silent[x] = round((now - seen) / 3600)
        self._silent = silent
        if silent:
            self.haus.notify("ww_silent", "detector", "Melder meldet sich nicht",
                             ", ".join(f"{self._name(x)} seit {h} Std." for x, h in silent.items()) + " – Batterie bzw. Funk prüfen",
                             actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("ww_silent")

    def _gates(self) -> list[tuple[str, str | None]]:
        """Garagentore: je Tor Kontakt bzw. Abdeckung und was zum Schließen gedrückt wird. Gewählt oder automatisch."""
        gates = [g for g in self.settings.get("ww_gates") or [] if g]
        if not gates and self.settings.get("ww_gate"):
            gates = [self.settings["ww_gate"]]  # alte Einstellung (ein Tor)
        if not gates and not self.settings.get("ww_explicit"):
            gates = [x for x in self.entities()["doors"] if ((st := self.hass.states.get(x)) is not None and st.attributes.get("device_class") in ("garage_door", "garage", "gate"))
                     or any(w in x for w in ("garage", "tor"))]
        closes = dict(self.settings.get("ww_gate_closes") or {})
        if self.settings.get("ww_gate") and self.settings.get("ww_gate_close"):
            closes.setdefault(self.settings["ww_gate"], self.settings["ww_gate_close"])
        return [(g, closes.get(g) or (g if g.startswith("cover.") else None)) for g in gates]

    def _gate(self) -> tuple[str | None, str | None]:
        """Erstes Garagentor (für ältere Aufrufe)."""
        gs = self._gates()
        return gs[0] if gs else (None, None)

    def _gate_open(self, g: str | None) -> bool:
        st = self.hass.states.get(g) if g else None
        return st is not None and st.state in ("on", "open", "opening")

    async def _async_gate(self, now: float) -> None:
        """Garagentore abends noch offen: je Tor Erinnerung mit „Schließen“ / „Offen lassen“; auf Wunsch nach 15 Min. selbst schließen."""
        for g, close in self._gates():
            await self._async_gate_one(g, close, now)

    async def _async_gate_one(self, g: str, close: str | None, now: float) -> None:
        key = f"ww_gate:{g}"
        if not self.settings.get("ww_gate_remind", True):
            self.haus.clear(key)
            return
        local = dt_util.now()
        today = local.date().isoformat()
        rems = self._persist.setdefault("gate_reminds", {})
        rem = rems.get(g) or {}
        if not self._gate_open(g):
            if rem.get("day") == today and not rem.get("closed"):
                rem["closed"] = True
                rems[g] = rem
            self.haus.clear(key)
            return
        h, m = (int(x) for x in str(self.settings.get("ww_gate_time") or "22:00").split(":")[:2])
        sun = self.hass.states.get("sun.sun")
        dark = sun is not None and sun.state == "below_horizon"
        evening = local.hour >= 15 and (dark or local.hour * 60 + local.minute >= h * 60 + m)
        if not evening and local.hour >= 6:
            return
        if rem.get("day") != today and local.hour >= 15:
            rem = {"day": today, "at": now, "keep": False}
            rems[g] = rem
            acts = ([{"title": "Schließen", "do": "ww_close", "data": {"eid": close, "gate": g}}] if close else []) + [{"title": "Offen lassen", "do": "ww_gate_keep", "data": {"gate": g}}]
            auto = self.settings.get("ww_gate_auto") and close
            self.haus.notify(key, "door", f"{self._name(g)} noch offen",
                             ("es ist dunkel" if dark else f"es ist {h:02d}:{m:02d} Uhr") + (" – schließt in 15 Min. von selbst" if auto else ""), actions=acts)
            self.log.add("security", f"{self._name(g)} abends noch offen", "Erinnerung", module="wachwerk")
            self._event("gate", f"{self._name(g)} abends noch offen – Erinnerung")
            self._save()
            return
        if rem.get("day") == today and self.settings.get("ww_gate_auto") and close and not rem.get("keep") and not rem.get("auto_done") and now - rem.get("at", now) >= 900:
            rem["auto_done"] = True
            rems[g] = rem
            await self._act_close({"eid": close, "gate": g}, "automatisch nach 15 Min.")
            self.haus.clear(key)
            self.haus.notify(f"ww_gate_auto:{g}", "door", f"{self._name(g)} wird geschlossen", "war abends noch offen – Wachwerk schließt es")

    # ------------------------------------------------------------ Mehr überwachen: Garten, Internet, Strom, Geräte, Kühlschrank, Frost, UV
    def more(self) -> dict[str, Any]:
        """Geräte für Garten-Wache, Internet, Strom, Probleme und Kühlschrank: gewählt oder automatisch gefunden."""
        s = self.settings
        warn = set(self.entities()["warn"])
        ex = s.get("ww_explicit")

        def pick(key, auto):
            v = s.get(key)
            return [x for x in v if x] if isinstance(v, list) and v else ([] if ex else auto())

        guard = pick("ww_guard_sensors", lambda: self._scan("binary_sensor", lambda h, dc: dc in ("motion", "occupancy", None) and any(
            w in h.split(" ")[0] for w in ("person", "fahrzeug", "vehicle", "_car")) and not any(w in h for w in ("tier", "animal", "pet"))))
        cam = s.get("ww_camera")
        if not cam and guard and not ex:
            word = (self._name(guard[0]).split(" ") or [""])[0].lower()
            cam = next((c for c in self._ids("camera") if word and word in f"{c} {self._name(c)}".lower() and "schnapp" not in c), None)
        internet = s.get("ww_net_internet") or None if ex else s.get("ww_net_internet") or next(iter(self._scan("binary_sensor", lambda h, dc: dc == "connectivity" and "internet" in h)), None)
        devices = pick("ww_net_devices", lambda: self._scan("binary_sensor", lambda h, dc: dc == "connectivity" and "repeater" in h))
        witness = pick("ww_power_watch", lambda: self._scan("binary_sensor", lambda h, dc: dc == "connectivity" and any(
            w in h.split(" ")[0] for w in ("smart_meter", "solarbank", "ccu"))))
        ign = set(s.get("ww_problem_ignore") or [])
        cand = [p for p in self._scan("binary_sensor", lambda h, dc: dc in ("problem", "safety")) if p not in warn and not any(w in p for w in ("warnung", "warning", "nina"))]
        if ex:
            problems = [p for p in s.get("ww_problem_list") or [] if p and p not in ign] if s.get("ww_problems", True) else []
        else:
            problems = [p for p in cand if p not in ign] if s.get("ww_problems", True) else []
        fridge = s.get("ww_fridge") or None if ex else s.get("ww_fridge") or next(iter(self._scan("sensor", lambda h, dc: dc == "power" and any(
            w in h for w in ("kühlschrank", "kuehlschrank", "kuhlschrank", "fridge", "gefrier", "freezer")))), None)
        return {"guard": guard if s.get("ww_guard", True) else [], "camera": cam, "internet": internet if s.get("ww_net", True) else None,
                "devices": devices if s.get("ww_net", True) else [], "witness": witness if s.get("ww_power", True) else [],
                "problems": problems, "problems_all": sorted(set(cand) | set(problems)),
                "fridge": fridge}

    def _guard_armed(self) -> tuple[bool, str]:
        when = self.settings.get("ww_guard_when") or "away_night"
        away = bool(getattr(self.haus, "away", False))
        h = dt_util.now().hour
        night = h >= 22 or h < 6
        if when == "always":
            return True, "immer"
        if when == "away":
            return away, "niemand zu Hause"
        if when == "night":
            return night, "nachts 22–6 Uhr"
        return away or night, "niemand zu Hause" if away else "nachts" if night else "niemand zu Hause oder nachts"

    async def _async_guard(self, eid: str) -> None:
        """Person bzw. Fahrzeug an der Kamera: immer in die Zeitleiste; ist die Wache aktiv, Nachricht mit Bild, Licht an, auf Wunsch Sirene."""
        now = dt_util.utcnow().timestamp()
        kind = "Fahrzeug" if any(w in eid for w in ("fahrzeug", "vehicle", "car")) else "Person"
        last = self._persist.setdefault("guard_last", {})
        if now - last.get(kind, 0) < 180:
            return
        last[kind] = now
        x = self.more()
        place = (self._name(eid).split(" ") or ["Garten"])[0]
        self._event("cam", f"{kind} – {place}")
        if x.get("camera") and self.settings.get("ww_cam_strip", True):
            self.hass.async_create_task(self._async_snap(x["camera"], round(now)))
        armed, why = self._guard_armed()
        if not armed:
            return
        done = []
        lights = [l for l in self.settings.get("ww_guard_lights") or [] if l]
        if lights:
            await self.hass.services.async_call("homeassistant", "turn_on", {"entity_id": lights}, blocking=False, context=self._ctx)
            done.append("Licht an")
        siren = self.settings.get("ww_guard_siren")
        if siren and self.settings.get("ww_guard_siren_auto"):
            await self._act_siren({}, "automatisch")
            done.append("Sirene")
        acts = ([{"title": "Sirene", "do": "ww_siren", "data": {}}] if siren and not self.settings.get("ww_guard_siren_auto") else []) + [{"title": "Gesehen", "do": "ack"}]
        img = f"/api/camera_proxy/{x['camera']}" if x.get("camera") else self._image()
        self.haus.notify("ww_guard", "intruder", f"{kind} – {place}", f"{why}{' · ' + ', '.join(done) if done else ''}", image=img, actions=acts)
        self.log.add("security", f"{kind} – {place}", why + (f" · {', '.join(done)}" if done else ""), module="wachwerk")

    async def _async_snap(self, camera: str, ts: int) -> None:
        """Standbild zum Ereignis speichern (Ordner hauswerk_cam, 7 Tage) und am Ereignis vermerken – für die Bildleiste „Heute“."""
        try:
            from homeassistant.components.camera import async_get_image  # noqa: PLC0415
            img = await async_get_image(self.hass, camera, timeout=10, width=640)
        except Exception:  # noqa: BLE001 - Kamera gerade nicht erreichbar
            _LOGGER.debug("Wachwerk: kein Standbild von %s", camera, exc_info=True)
            return
        folder = self.hass.config.path("hauswerk_cam")
        name = f"{ts}.jpg"

        def write() -> None:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(img.content)
            cut = ts - 7 * 86400
            files = sorted(f for f in os.listdir(folder) if f.endswith(".jpg"))
            for f in files:
                try:
                    if int(f.split(".")[0].split("_")[0]) < cut or len(files) > 300:
                        os.remove(os.path.join(folder, f))
                        files.remove(f)
                except (ValueError, OSError):
                    continue

        await self.hass.async_add_executor_job(write)
        for e in reversed(self._persist.get("events") or []):
            if e["k"] == "cam" and abs(e["t"] - ts) <= 2:
                e["img"] = name
                break
        self._save()

    async def _act_siren(self, data: dict, by: str) -> None:
        siren = self.settings.get("ww_guard_siren")
        if not siren:
            return
        dom = siren.split(".")[0]
        await self.hass.services.async_call(dom, "turn_on", {"entity_id": siren}, blocking=False, context=self._ctx)
        self.log.add("security", "Sirene an", by, module="wachwerk")

        async def _off(_now=None):
            await self.hass.services.async_call(dom, "turn_off", {"entity_id": siren}, blocking=False, context=self._ctx)
        try:
            from homeassistant.helpers.event import async_call_later
            async_call_later(self.hass, 30, _off)
        except Exception:  # noqa: BLE001 - Tests ohne Zeitplaner
            pass

    def _since(self, eid: str) -> float | None:
        st = self.hass.states.get(eid)
        return st.last_changed.timestamp() if st is not None and getattr(st, "last_changed", None) else None

    def _heartbeat(self, now: float) -> None:
        if now - (self._persist.get("hb") or 0) >= 240:
            self._persist["hb"] = now
            self._save()

    def _boot_check(self) -> None:
        """Beim Start: War Home Assistant länger aus (letztes Lebenszeichen vor über 10 Min.), vermutlich Stromausfall."""
        hb = self._persist.get("hb")
        now = dt_util.utcnow().timestamp()
        if hb and self.settings.get("ww_power", True) and now - hb > 600:
            mins = round((now - hb) / 60)
            self._persist["power_last"] = {"at": hb, "min": mins, "how": "Home Assistant war aus"}
            self.haus.notify("ww_power_boot", "outage", f"Home Assistant war {self._dur(mins)} aus",
                             f"seit {dt_util.as_local(dt_util.utc_from_timestamp(hb)).strftime('%H:%M')} Uhr – vermutlich Stromausfall. Uhren, Router und Geräte prüfen.")
            self.log.add("security", f"Home Assistant war {self._dur(mins)} aus", "vermutlich Stromausfall", module="wachwerk")
            self._event("power", f"Home Assistant war {self._dur(mins)} aus")
        self._persist["hb"] = now
        self._save()

    @staticmethod
    def _dur(mins: float) -> str:
        return f"{round(mins)} Min." if mins < 90 else f"{mins / 60:.1f} Std.".replace(".", ",", 1).replace(",0 ", " ")

    def _net_check(self, x: dict, now: float) -> None:
        """Internet: Ausfall merken und nach der Rückkehr melden („Internet war 12 Min. weg“). Repeater: offline ab 10 Min."""
        inet = x.get("internet")
        st = self.hass.states.get(inet) if inet else None
        down = self._persist.get("net_down")
        if st is not None and st.state == "off":
            if not down:
                self._persist["net_down"] = self._since(inet) or now
                self._event("net", "Internet weg")
                self._save()
        elif st is not None and st.state == "on" and down:
            mins = (now - down) / 60
            self._persist["net_down"] = None
            self._persist["net_last"] = {"at": down, "min": round(mins)}
            outs = [o for o in self._persist.get("net_outages") or [] if now - o["at"] < 30 * 86400]
            outs.append({"at": round(down), "min": round(mins)})
            self._persist["net_outages"] = outs[-50:]
            self._event("net", f"Internet wieder da – war {self._dur(mins)} weg")
            if mins >= 2:
                self.haus.notify("ww_net", "net", f"Internet war {self._dur(mins)} weg",
                                 f"von {dt_util.as_local(dt_util.utc_from_timestamp(down)).strftime('%H:%M')} bis jetzt – Nachrichten aus der Zeit kamen eventuell nicht an")
                self.log.add("security", f"Internet war {self._dur(mins)} weg", None, module="wachwerk")
            self._save()
        for d in x.get("devices") or []:
            dst = self.hass.states.get(d)
            key = f"ww_net:{d}"
            if dst is not None and dst.state == "off" and now - (self._since(d) or now) >= 600:
                if key not in self._active:
                    self._event("net", f"{self._name(d)} offline")
                self._active.add(key)
                self.haus.notify(key, "net", f"{self._name(d)} offline", f"seit {self._dur((now - (self._since(d) or now)) / 60)} – Strom bzw. Steckdose prüfen")
            elif key in self._active:
                self._active.discard(key)
                self.haus.clear(key)

    AP_MODEL = re.compile(r"(?i)\b(hmipw?-)?(hap|drap)\b")

    def _hm_aps(self) -> list[dict[str, Any]]:
        """Homematic-Access-Points (HmIP-HAP, HmIP-DRAP) – erkannt am Modell, Anzeiger ist ihr Duty-Cycle-Sensor."""
        if self.settings.get("ww_hm_ap") is False:
            return []
        cache = getattr(self, "_ap_cache", None)
        now = dt_util.utcnow().timestamp()
        if cache and now - cache[0] < 600:
            return cache[1]
        out = []
        try:
            from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
            dreg = dr.async_get(self.hass)
        except Exception:  # noqa: BLE001
            dreg = None
        for st in self.hass.states.async_all("sensor"):
            if not st.entity_id.endswith("_duty_cycle_level"):
                continue
            did = geraet.device_of(self.hass, st.entity_id)
            dev = dreg.async_get(did) if dreg is not None and did else None
            model = str(getattr(dev, "model", "") or "")
            if not self.AP_MODEL.search(model):
                continue
            name = getattr(dev, "name_by_user", None) or getattr(dev, "name", None) or model
            out.append({"entity": st.entity_id, "name": name, "model": model, "area": geraet.area_of(self.hass, st.entity_id)})
        self._ap_cache = (now, out)
        return out

    def _ap_check(self, now: float) -> None:
        """Access Point 10 Min. nicht erreichbar → Nachricht; wieder da → Eintrag mit Dauer."""
        down = self._persist.setdefault("ap_down", {})
        for ap in self._hm_aps():
            eid, key = ap["entity"], f"ww_ap:{ap['entity']}"
            st = self.hass.states.get(eid)
            bad = st is None or st.state in BAD
            since = self._since(eid) or now
            where = f" ({ap['area']})" if ap.get("area") and ap["area"].lower() not in ap["name"].lower() else ""
            if bad and now - since >= 600:
                if eid not in down:
                    down[eid] = since
                    self._event("net", f"{ap['name']} offline")
                    self.log.add("security", f"Homematic-Access-Point offline: {ap['name']}", ap.get("model") or "", module="wachwerk")
                    self._save()
                self._active.add(key)
                self.haus.notify(key, "net", f"{ap['name']} offline",
                                 f"Homematic-Access-Point{where} meldet sich seit {self._dur((now - down[eid]) / 60)} nicht – Geräte in der Nähe funken "
                                 "jetzt direkt mit der CCU (schwacher Empfang, mehr Funk-Auslastung). Strom bzw. Netzwerkkabel prüfen.",
                                 actions=[{"title": "Gesehen", "do": "ack"}])
            elif not bad and eid in down:
                mins = (now - down.pop(eid)) / 60
                self._event("net", f"{ap['name']} wieder da – war {self._dur(mins)} weg")
                self.log.add("security", f"Homematic-Access-Point wieder da: {ap['name']}", f"war {self._dur(mins)} weg", module="wachwerk")
                self._active.discard(key)
                self.haus.clear(key)
                self._save()

    def _power_check(self, x: dict, now: float) -> None:
        """Strom-Zeugen (Smart Meter, Solarbank, CCU): gehen mindestens zwei zugleich offline, vermutlich Stromausfall."""
        wit = x.get("witness") or []
        if len(wit) < 2:
            return
        offs = [(w, self._since(w) or now) for w in wit if (st := self.hass.states.get(w)) is not None and st.state in ("off", "unavailable")]
        together = len(offs) >= 2 and max(t for _, t in offs) - min(t for _, t in offs) <= 300 and now - max(t for _, t in offs) >= 120
        down = self._persist.get("power_down")
        if together and not down:
            self._persist["power_down"] = min(t for _, t in offs)
            names = ", ".join(self._name(w) for w, _ in offs)
            self.haus.notify("ww_power", "outage", "Stromausfall?", f"{names} sind zugleich offline – vermutlich ist der Strom weg")
            self.log.add("security", "Stromausfall?", names, module="wachwerk")
            self._event("power", "Strom weg? – " + names)
            self._save()
        elif down and len(offs) == 0:
            mins = (now - down) / 60
            self._persist["power_down"] = None
            self._persist["power_last"] = {"at": down, "min": round(mins), "how": "Geräte offline"}
            self.haus.clear("ww_power")
            self.haus.notify("ww_power_back", "outage", "Strom wieder da", f"war etwa {self._dur(mins)} weg – Uhren und Geräte prüfen")
            self.log.add("security", "Strom wieder da", f"etwa {self._dur(mins)}", module="wachwerk")
            self._event("power", f"Strom wieder da – etwa {self._dur(mins)} weg")
            self._save()

    def _problem_check(self, x: dict, now: float) -> None:
        """Geräte melden ein Problem (Heizung, Drucker, Mäher, Zigbee, Backup …): ab 2 Min. melden, bis es weg ist."""
        live = set()
        for p in x.get("problems") or []:
            st = self.hass.states.get(p)
            key = f"ww_prob:{p}"
            if st is not None and st.state == "on" and now - (self._since(p) or now) >= 120:
                live.add(key)
                if key not in self._active:
                    self._active.add(key)
                    self._event("problem", f"{self._clean_name(p)}")
                    self.log.add("security", "Gerät meldet ein Problem", self._name(p), module="wachwerk")
                self.haus.notify(key, "problem", self._clean_name(p), "meldet ein Problem", actions=[{"title": "Gesehen", "do": "ack"}])
        for key in [k for k in self._active if k.startswith("ww_prob:") and k not in live]:
            self._active.discard(key)
            self.haus.clear(key)

    def _fridge_check(self, x: dict, now: float) -> None:
        """Kühlschrank: kein Strom über Stunden (aus, Sicherung) bzw. läuft ohne Pause durch (Tür offen, Dichtung)."""
        f = x.get("fridge")
        st = self.hass.states.get(f) if f else None
        p = _f(st.state) if st is not None else None
        fr = self.__dict__.setdefault("_fr", {"low": None, "high": None})
        if p is None:
            fr.update(low=None, high=None)
            self._fridge_state = None
            return
        fr["low"] = (fr["low"] or now) if p < 3 else None
        fr["high"] = (fr["high"] or now) if p >= 15 else None
        off_h, run_h = float(self.settings.get("ww_fridge_off_h") or 0), float(self.settings.get("ww_fridge_run_h") or 0)
        state = "ok"
        if off_h and fr["low"] and now - fr["low"] >= off_h * 3600:
            state = "off"
            if "fridge" not in self._active:
                self.haus.notify("ww_fridge", "fridge", f"{self._name(f).replace(' Leistung', '')} aus?",
                                 f"seit {self._dur((now - fr['low']) / 60)} kein Strom – Stecker, Sicherung oder Tür prüfen")
                self.log.add("security", "Kühlschrank aus?", self._name(f), module="wachwerk")
                self._event("fridge", "Kühlschrank ohne Strom")
        elif run_h and fr["high"] and now - fr["high"] >= run_h * 3600:
            state = "run"
            if "fridge" not in self._active:
                self.haus.notify("ww_fridge", "fridge", f"{self._name(f).replace(' Leistung', '')} läuft durch",
                                 f"seit {self._dur((now - fr['high']) / 60)} ohne Pause – Tür offen oder Dichtung undicht?")
                self.log.add("security", "Kühlschrank läuft durch", self._name(f), module="wachwerk")
                self._event("fridge", "Kühlschrank läuft durch")
        if state == "ok":
            self._active.discard("fridge")
            self.haus.clear("ww_fridge")
        else:
            self._active.add("fridge")
        self._fridge_state = {"entity": f, "name": self._name(f).replace(" Leistung", ""), "w": p, "state": state,
                              "since": fr["low"] if state == "off" else fr["high"] if state == "run" else None}

    def _due_once(self, key: str, at: str) -> bool:
        local = dt_util.now()
        h, m = (int(v) for v in str(at).split(":")[:2])
        today = local.date().isoformat()
        if local.hour * 60 + local.minute < h * 60 + m or self._persist.get(key) == today:
            return False
        self._persist[key] = today
        self._save()
        return True

    def outside(self) -> dict[str, Any]:
        """Aus der Stunden-Vorhersage: tiefster Wert der kommenden Nacht, höchster UV-Index und Temperatur heute."""
        hourly = getattr(self.haus, "hourly", None) or []
        now = dt_util.utcnow().timestamp()
        local = dt_util.now()
        end_night = dt_util.start_of_local_day(local).timestamp() + (34 if local.hour >= 12 else 10) * 3600
        night = [h for h in hourly if now <= h["ts"] <= end_night and h.get("temp") is not None]
        tmin = min(night, key=lambda h: h["temp"]) if night else None
        end_day = dt_util.start_of_local_day(local).timestamp() + 86400
        day = [h for h in hourly if now - 3600 <= h["ts"] < end_day]
        uvs = [h["uv"] for h in day if h.get("uv") is not None]
        temps = [h["temp"] for h in day if h.get("temp") is not None]
        return {"frost": {"min": tmin["temp"], "at": tmin["ts"]} if tmin else None, "uv": max(uvs) if uvs else None, "hi": max(temps) if temps else None}

    def _frost_check(self, now: float) -> None:
        if not self.settings.get("ww_frost", True) or dt_util.now().month in (5, 6, 7, 8, 9):
            return
        o = self.outside().get("frost")
        lim = float(self.settings.get("ww_frost_temp") or 0)
        if not o or o["min"] >= lim or not self._due_once("frost_day", self.settings.get("ww_frost_time") or "18:00"):
            return
        at = dt_util.as_local(dt_util.utc_from_timestamp(o["at"])).strftime("%H:%M")
        t = f"{o['min']:.0f}".replace("-", "−")
        self.haus.notify("ww_frost", "frostout", f"Frost heute Nacht ({t} °C)",
                         f"tiefster Wert gegen {at} Uhr – Außenwasserhahn zu, Gartenschlauch und Gartenleitung leer, Kübelpflanzen rein?",
                         actions=[{"title": "Erledigt", "do": "ack"}])
        self._event("warn", f"Frost heute Nacht ({t} °C)")

    def _uv_check(self, now: float) -> None:
        if not self.settings.get("ww_uv", True):
            return
        o = self.outside()
        uv_l, heat = int(self.settings.get("ww_uv_level") or 6), int(self.settings.get("ww_heat_temp") or 30)
        hit_uv = o.get("uv") is not None and o["uv"] >= uv_l
        hit_heat = o.get("hi") is not None and o["hi"] >= heat
        if not (hit_uv or hit_heat) or not self._due_once("uv_day", self.settings.get("ww_uv_time") or "09:00"):
            return
        parts = ([f"UV-Index bis {o['uv']:.0f}"] if hit_uv else []) + ([f"bis {o['hi']:.0f} °C"] if hit_heat else [])
        tips = (["Sonnenschutz, mittags Schatten"] if hit_uv else []) + (["viel trinken, Rollläden auf der Sonnenseite runter"] if hit_heat else [])
        self.haus.notify("ww_uv", "uv", "Heute " + " · ".join(parts), " – ".join(tips))
        self._event("warn", "Heute " + " · ".join(parts))

    def more_status(self) -> dict[str, Any]:
        x = self.more()
        now = dt_util.utcnow().timestamp()
        today = dt_util.start_of_local_day().timestamp()
        cam_ev = [e for e in self.today() if e["k"] == "cam"]
        armed, why = self._guard_armed()
        st = lambda e: (self.hass.states.get(e).state if self.hass.states.get(e) is not None else None)
        siren = self.settings.get("ww_guard_siren")
        cam = x.get("camera")
        cst = self.hass.states.get(cam) if cam else None
        return {
            "guard": {"sensors": [{"entity": g, "name": self._name(g), "on": st(g) == "on"} for g in x["guard"]], "camera": cam,
                      "picture": cst.attributes.get("entity_picture") if cst is not None else None, "armed": armed, "why": why,
                      "when": self.settings.get("ww_guard_when") or "away_night", "today": cam_ev, "siren": siren, "siren_on": st(siren) == "on" if siren else False}
            if x["guard"] else None,
            "net": {"internet": x["internet"], "online": (st(x["internet"]) == "on") if x["internet"] and st(x["internet"]) in ("on", "off") else None,
                    "down": self._persist.get("net_down"), "last": self._persist.get("net_last"),
                    "devices": [{"entity": d, "name": self._name(d), "on": st(d) == "on", "since": self._since(d)} for d in x["devices"]],
                    "aps": [{**ap, "on": st(ap["entity"]) not in BAD, "since": self._since(ap["entity"])} for ap in self._hm_aps()]}
            if x["internet"] or x["devices"] or self._hm_aps() else None,
            "power": {"witness": [{"entity": w, "name": self._name(w), "on": st(w) == "on"} for w in x["witness"]],
                      "down": self._persist.get("power_down"), "last": self._persist.get("power_last")} if self.settings.get("ww_power", True) else None,
            "problems": [{"entity": p, "name": self._clean_name(p), "since": self._since(p)} for p in x["problems"] if st(p) == "on" and now - (self._since(p) or now) >= 120],
            "problems_n": len(x["problems"]),
            "problems_all": [{"entity": p, "name": self._clean_name(p), "on": st(p) == "on", "ignored": p not in x["problems"]}
                             for p in x["problems_all"]],
            "fridge": getattr(self, "_fridge_state", None),
            "outside": self.outside(),
            "_today": today,
        }

    # ------------------------------------------------------------ Pollenflug
    def pollen(self) -> list[dict[str, Any]]:
        """DWD-Pollenflug je Pollenart: heute, morgen, übermorgen (0–3). Sensoren wie sensor.pollenflug_birke_81."""
        found: dict[str, dict[str, Any]] = {}
        chosen = [x for x in self.settings.get("ww_pollen_entities") or [] if x]
        states = [self.hass.states.get(x) for x in chosen] if self.settings.get("ww_explicit") else self.hass.states.async_all("sensor")
        for st in [x for x in states if x is not None]:
            m = re.match(r"sensor\.pollenflug_([a-z]+?)(?:_\d+)?$", st.entity_id)
            if not m or m.group(1) not in POLLEN_NAMES or m.group(1) in found:
                continue
            a = st.attributes
            found[m.group(1)] = {"type": m.group(1), "name": POLLEN_NAMES[m.group(1)], "entity": st.entity_id,
                                 "today": _f(st.state), "tomorrow": _f(a.get("state_tomorrow")), "in2": _f(a.get("state_in_2_days"))}
        return [found[k] for k in POLLEN_ORDER if k in found]

    def _pollen_check(self) -> None:
        """Einmal am Tag zur eingestellten Zeit: Warnung, wenn eine gewählte Pollenart die Stufe erreicht (heute bzw. morgen)."""
        types = [x for x in self.settings.get("ww_pollen_types") or [] if x]
        if not self.settings.get("ww_pollen", True) or not types:
            return
        local = dt_util.now()
        h, m = (int(x) for x in str(self.settings.get("ww_pollen_time") or "07:00").split(":")[:2])
        today = local.date().isoformat()
        if local.hour * 60 + local.minute < h * 60 + m or self._persist.get("pollen_day") == today:
            return
        lvl = float(self.settings.get("ww_pollen_level") or 2)
        data = [p for p in self.pollen() if p["type"] in types]
        if not data:
            return
        self._persist["pollen_day"] = today
        self._save()
        now_hi = [p for p in data if (p["today"] or 0) >= lvl]
        tom_hi = [p for p in data if (p["tomorrow"] or 0) >= lvl and p not in now_hi] if self.settings.get("ww_pollen_tomorrow", True) else []
        if not now_hi and not tom_hi:
            self.haus.clear("ww_pollen")
            return
        parts = [f"{p['name']} {pollen_txt(p['today'])}" for p in sorted(now_hi, key=lambda p: -(p["today"] or 0))]
        tom = [f"{p['name']} {pollen_txt(p['tomorrow'])}" for p in data if (p["tomorrow"] or 0) >= lvl]
        title = f"Pollenflug: {now_hi[0]['name']} {pollen_txt(max(p['today'] or 0 for p in now_hi if p['name'] == now_hi[0]['name']))}" if now_hi else f"Morgen Pollenflug: {tom_hi[0]['name']}"
        if now_hi:
            title = "Pollenflug: " + ", ".join(parts[:2])
        text = " · ".join(filter(None, [("Heute " + ", ".join(parts)) if parts else "", ("morgen " + ", ".join(tom)) if tom else ""]))
        text += " – Fenster tagsüber zu, lüften am besten spät abends oder nach Regen"
        self.haus.notify("ww_pollen", "pollen", title, text, actions=[{"title": "Gesehen", "do": "ack"}])
        self.log.add("security", title, text, module="wachwerk")
        self._event("warn", title)

    def _quiet_now(self) -> bool:
        if not self.settings.get("ww_bell_quiet"):
            return False
        local = dt_util.now()
        mins = local.hour * 60 + local.minute
        f = [int(x) for x in str(self.settings.get("ww_bell_from") or "21:00").split(":")[:2]]
        t = [int(x) for x in str(self.settings.get("ww_bell_to") or "07:00").split(":")[:2]]
        a, b = f[0] * 60 + f[1], t[0] * 60 + t[1]
        return a <= mins < b if a < b else (mins >= a or mins < b)

    async def _async_bell_quiet(self) -> None:
        """Klingel-Ruhezeit: Gong leise bzw. aus (vorherigen Wert merken) und danach wieder wie vorher."""
        chime = self.settings.get("ww_chime")
        saved = self._persist.get("chime_saved")
        quiet = self._quiet_now() and bool(chime)
        st = self.hass.states.get(chime) if chime else None
        if quiet and saved is None and st is not None and st.state not in BAD:
            dom = chime.split(".")[0]
            if dom in ("switch", "input_boolean", "light"):
                self._persist["chime_saved"] = {"e": chime, "v": st.state}
                await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": chime}, blocking=False, context=self._ctx)
            elif dom in ("number", "input_number"):
                self._persist["chime_saved"] = {"e": chime, "v": _f(st.state)}
                await self.hass.services.async_call(dom, "set_value", {"entity_id": chime, "value": _f(st.attributes.get("min")) or 0}, blocking=False, context=self._ctx)
            elif dom == "media_player":
                self._persist["chime_saved"] = {"e": chime, "v": st.attributes.get("is_volume_muted", False)}
                await self.hass.services.async_call("media_player", "volume_mute", {"entity_id": chime, "is_volume_muted": True}, blocking=False, context=self._ctx)
            else:
                return
            self.log.add("security", "Klingel-Ruhezeit", f"{self._name(chime)} leise bis {self.settings.get('ww_bell_to') or '07:00'}", module="wachwerk")
            self._save()
        elif not quiet and saved is not None:
            e, v = saved.get("e"), saved.get("v")
            dom = (e or "").split(".")[0]
            if e and self.hass.states.get(e) is not None:
                if dom in ("switch", "input_boolean", "light"):
                    await self.hass.services.async_call("homeassistant", "turn_on" if v == "on" else "turn_off", {"entity_id": e}, blocking=False, context=self._ctx)
                elif dom in ("number", "input_number") and v is not None:
                    await self.hass.services.async_call(dom, "set_value", {"entity_id": e, "value": v}, blocking=False, context=self._ctx)
                elif dom == "media_player":
                    await self.hass.services.async_call("media_player", "volume_mute", {"entity_id": e, "is_volume_muted": bool(v)}, blocking=False, context=self._ctx)
            self._persist["chime_saved"] = None
            self.log.add("security", "Klingel-Ruhezeit vorbei", self._name(e), module="wachwerk")
            self._save()

    # ------------------------------------------------------------ Verlassen
    def leave_check(self, notify: bool = False) -> list[dict[str, str]]:
        """Was ist noch offen bzw. an? Türen, Tore, Fenster (Heizwerk) und Leuchten (Lichtwerk)."""
        e = self.entities()
        out: list[dict[str, str]] = []
        for x in e["doors"]:
            if self._on(x):
                out.append({"entity": x, "name": self._name(x), "what": "offen"})
        data = self.hass.data.get(DOMAIN) or {}
        ctl = data.get(MODULE_HEATING)
        for room in (getattr(ctl, "rooms", None) or {}).values():
            for w in room.get("windows") or []:
                st = self.hass.states.get(w)
                if st is not None and st.state in WINDOW_OPEN:
                    out.append({"entity": w, "name": f"{room.get('name')}: {self._name(w)}", "what": "offen"})
        lw = data.get(MODULE_LIGHT)
        for x in (lw.settings.get("lw_lights") if lw else None) or []:
            st = self.hass.states.get(x)
            if st is not None and st.state == "on":
                out.append({"entity": x, "name": lw.name_room(x) if hasattr(lw, "name_room") else self._name(x), "what": "an"})
        if notify:
            if out:
                lights = [o["entity"] for o in out if o["what"] == "an"]
                self.haus.notify("ww_leave", "leave", "Niemand zu Hause – noch offen",
                                 ", ".join(f"{o['name']} {o['what']}" for o in out[:8]) + (f" und {len(out) - 8} weitere" if len(out) > 8 else ""),
                                 actions=([{"title": "Lichter aus", "do": "lw_off", "data": {"eids": lights}}] if lights else []) + [{"title": "Gesehen", "do": "ack"}])
                self.log.add("security", "Beim Verlassen noch offen bzw. an", ", ".join(o["name"] for o in out), module="wachwerk")
            else:
                self.haus.clear("ww_leave")
        return out

    # ------------------------------------------------------------ Alarmanlage
    async def async_alarm(self, action: str, by: str | None = None) -> None:
        """Alarmanlage scharf (abwesend/zu Hause) oder unscharf – nur ohne Code."""
        alarm = self.entities().get("alarm")
        if not alarm:
            return
        service = {"away": "alarm_arm_away", "home": "alarm_arm_home", "night": "alarm_arm_night", "off": "alarm_disarm"}[action]
        await self.hass.services.async_call("alarm_control_panel", service, {"entity_id": alarm}, blocking=False, context=self._ctx)
        self.log.add("security", {"away": "Alarmanlage scharf (abwesend)", "home": "Alarmanlage scharf (zu Hause)",
                                  "night": "Alarmanlage scharf (Nacht)", "off": "Alarmanlage unscharf"}[action], by or "", module="wachwerk")

    # ------------------------------------------------------------ Status
    def status(self) -> dict[str, Any]:
        e = self.entities()
        now = dt_util.utcnow().timestamp()

        silent = getattr(self, "_silent", {}) or {}

        def item(x: str) -> dict[str, Any]:
            st = self.hass.states.get(x)
            return {"entity": x, "name": self._name(x), "state": st.state if st is not None else None, "area": self._area(x),
                    "on": self._on(x), "since": st.last_changed.isoformat() if st is not None else None, "silent_h": silent.get(x),
                    "battery": self._battery(x)}

        warns = []
        for x in e["warn"]:
            if self._on(x):
                t, d = self._warn_text(x)
                warns.append({"entity": x, "title": t, "text": d})
        alarm = self.hass.states.get(e["alarm"]) if e.get("alarm") else None
        rings = [r for r in self._persist.get("bell_log") or [] if now - dt_util.parse_datetime(r).timestamp() < 7 * 86400]
        return {
            "configured": bool(e["smoke"] or e["co"] or e["water"] or e["doors"] or e["alarm"] or e["bell"] or e["warn"]),
            "entities": e,
            "smoke": [item(x) for x in e["smoke"]], "co": [item(x) for x in e["co"]], "water": [item(x) for x in e["water"]],
            "doors": [item(x) for x in e["doors"]], "warnings": warns,
            "alarm": {"entity": e["alarm"], "state": alarm.state if alarm is not None else None,
                      "code": bool(alarm.attributes.get("code_arm_required")) if alarm is not None else False} if e.get("alarm") else None,
            "security": self._persist.get("sec") if self.settings.get("ww_sec", True) else None,
            "network": self.network_summary() if self.settings.get("ww_network", True) else None,
            "nas": self.nas_status(),
            "bell": {"entity": e["bell"], "last": self._persist.get("bell_last"), "week": len(rings), "lat": self.bell_latency()} if e.get("bell") else None,
            "fire": "fire" in self._active, "water_alarm": "water" in self._active,
            "leave": self.leave_check() if getattr(self.haus, "away", False) else [],  # nur, wenn wirklich niemand zu Hause ist
            "wx": {"active": self._wx, "awnings": self.awnings(), "threat": self._forecast_threat(now) if self.settings.get("ww_wx", True) else None},
            "today": self.today(),
            "pollen": self.pollen() if self.settings.get("ww_pollen", True) else [],
            "more": self.more_status(),
            "gate": {"entity": self._gate()[0], "close": self._gate()[1], "open": self._gate_open(self._gate()[0])} if self._gate()[0] else None,
            "gates": [{"entity": g, "close": c, "name": self._name(g), "ha_name": self._ha_name(g), "open": self._gate_open(g),
                       "state": (st.state if (st := self.hass.states.get(g)) is not None else None)} for g, c in self._gates()],
            "gate_close_options": self._gate_close_options(),
            "bell_quiet": self._quiet_now(),
            "bell_mute": self._bell_mute_why(),
        }

    def _battery(self, eid: str) -> float | None:
        """Batterie des Melders (Sensor am selben Gerät, in %; Battery Notes bevorzugt)."""
        return geraet.battery(self.hass, eid)
