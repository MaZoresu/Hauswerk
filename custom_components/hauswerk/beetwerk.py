"""Modul Beetwerk: Garten – Mähroboter und Bewässerung.

Beetwerk kennt den Mähroboter (lawn_mower.*) und die Bewässerung (Ventil, Bodenfeuchte, „gießen nötig“,
„gießt gerade“, z. B. aus Smart Irrigation). Bedient wird direkt über Home Assistant; Beetwerk selbst
- macht eine Mähpause bei Regen, nassem Boden, Frost und während bzw. kurz nach dem Bewässern
  (fährt den Mäher in die Station) und startet ihn danach wieder, wenn es die Pause selbst ausgelöst hat,
- meldet Fehler („braucht Hilfe“) und Wartung (Messer wechseln).
Gewählte Entitäten stehen in den Einstellungen (bw_…); leer = automatisch gefunden.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from . import geraet
from .const import GARDEN_STORAGE_KEY
from .logic import (GTS_START, MOW_DAYS, ZONE_KINDS, gts_forecast, gts_reached, gts_series, manual_due, plan_mowing, rain_covers,
                    rain_expected, water_week)
from .core import Haus
from .log import Protokoll, log_settings

_LOGGER = logging.getLogger(__name__)

BW_DEFAULTS: dict[str, Any] = {
    "bw_mower": None,        # Mähroboter (lawn_mower.*), leer = erster gefundener
    "bw_soil": None,         # Bodenfeuchte (%), leer = automatisch
    "bw_watering": None,     # „gießt gerade“ (binary_sensor), leer = automatisch
    "bw_need": None,         # „gießen nötig“ (binary_sensor), leer = automatisch
    "bw_valve": None,        # Ventil der Bewässerung (valve.* oder switch.*), leer = automatisch
    "bw_pause": ["rain", "soil", "frost", "water"],  # Mähpause bei …
    "bw_soil_wet": 85,       # Boden zu nass ab … %
    "bw_water_price": 4.5,   # Wasserpreis € je m³ (mit Abwasser; mit Gartenwasserzähler weniger)
    "bw_water_check": True,  # nach dem Gießen prüfen, ob die Bodenfeuchte steigt
    "bw_gts": True,          # Grünlandtemperatursumme: Nachricht bei 200 °C (Vegetationsbeginn)
    "bw_frost": 3,           # Frost: Außentemperatur unter … °C
    "bw_water_after": 60,    # nach dem Bewässern … Min. nicht mähen
    "bw_resume": True,       # nach der Pause selbst wieder starten (nur wenn Beetwerk pausiert hat)
    "bw_resume_wait": 60,    # … Min. nach Ende des Grundes
    "bw_resume_until": "19:00",  # danach nicht mehr starten
    "bw_blades_days": 60,    # Hinweis „Messer wechseln“ ab … Tagen
    # Bewässerung mit Smart Irrigation: Zonen (Dauer-Sensor) und je Zone das echte Ventil
    "bw_zones": [],          # [{"zone": "sensor.smart_irrigation_rasen_1", "valves": ["valve.…", "switch.…"], "auto": True}] – Ventile nacheinander
    "bw_water_auto": False,  # Beetwerk gießt selbst (statt eigener Automationen)
    "bw_water_time": "05:00",  # Startzeit
    "bw_water_skip": True,   # nicht gießen, wenn der erwartete Regen (24 Std.) den Bedarf der Zone deckt
    "bw_water_heat": False,  # Hitze: abends eine kurze zweite Runde
    "bw_water_heat_temp": 30,
    "bw_water_heat_time": "19:00",
    "bw_water_heat_min": 5,
    "bw_water_frost": 3,     # nicht gießen unter … °C
    "bw_water_wind": 30,     # ab … km/h Wind verschieben (je 1 Std., höchstens 3×), 0 = aus
    "bw_water_winter": True, # Winterpause der Bewässerung (Nov.–Feb. bzw. ab erstem Frost im Oktober bis Vegetationsbeginn)
    "bw_valve_guard": True,  # Ventil-Wächter: zu lange offen -> schließen und melden
    "bw_valve_max": 60,      # … Min. höchstens offen (ohne Gießplan, z. B. von Hand)
    "bw_flow": None,         # Durchflusszähler (l/min, l/h oder m³/h) für die Leck-Erkennung
    "bw_leak_lpm": 0.5,      # Leck: so viel l/min, obwohl kein Ventil offen ist (5 Min.)
    "bw_tank": None,         # Füllstand Zisterne / Regentonne
    "bw_tank_min": 10,       # … darunter gilt sie als leer (gleiche Einheit wie der Sensor)
    # Garten frei: Kamera meldet Person/Haustier -> Mäher in die Station, nach … Min. ohne Meldung weiter
    "bw_guard": True,
    "bw_guard_sensors": [],  # leer = automatisch (Person/Haustier-Sensoren im Garten, z. B. Kamera)
    "bw_guard_wait": 30,
    "bw_camera": None,       # Kamera für das Bild in der Nachricht, leer = automatisch
    # Igelschutz: nie zwischen Sonnenuntergang und Sonnenaufgang mähen (… Min. Puffer)
    "bw_night": True,
    "bw_night_margin": 0,
    # Hitze: ab … °C draußen pausieren
    "bw_heat": True,
    "bw_heat_temp": 30,
    "bw_season": True,       # Hinweise Winterpause / Saison starten
    # Wächter: Mäher außerhalb der Station ohne Verbindung, steht im Garten, nachts nicht zu Hause
    "bw_watch": True,
    "bw_watch_min": 20,
    "bw_battery_min": 70,    # Hinweis „Akku altert“ unter … % der Kapazität im Neuzustand
    # Mähplan: Beetwerk legt die Mähzeiten nach Wetter fest und schreibt sie in die Zeitpläne des Mähers
    "bw_plan": False,
    "bw_plan_hours": 12,     # Wochenziel in Stunden (Hochsaison)
    "bw_plan_season": True,  # Wochenziel nach Wachstum (Temperatur) anpassen
    "bw_plan_from": "09:00",
    "bw_plan_to": "19:00",
    "bw_plan_days": ["mo", "tu", "we", "th", "fr", "sa"],
    "bw_plan_holiday": "sunday",  # Feiertage (Arbeitstage-Kalender): wie Sonntag | off = nicht mähen | normal = wie der Wochentag
}
BW_KEYS = frozenset(BW_DEFAULTS)
RAINY = ("rainy", "pouring", "snowy", "snowy-rainy", "hail", "lightning-rainy")
BAD = ("unavailable", "unknown", None)
PAUSE_TEXT = {"rain": "es regnet", "soil": "Boden zu nass", "frost": "Frost", "water": "Bewässerung",
              "guard": "jemand im Garten", "busy": "Garten belegt", "night": "Igelschutz – es ist dunkel", "heat": "Hitze", "storm": "Unwetterwarnung"}
WEATHER_REASONS = ("rain", "soil", "frost", "water", "heat", "storm")
UNSAFE = ("mowing", "paused", "returning", "error")
DAY_KEYS = ("mo", "tu", "we", "th", "fr", "sa", "su")


def _de(v: float) -> str:
    """Zahl deutsch, ganze ohne Nachkommastelle: 4 · 4,5"""
    return str(int(v)) if float(v) == int(v) else str(round(float(v), 1)).replace(".", ",")


def _num_attr(state, key: str) -> float | None:
    try:
        v = (state.attributes or {}).get(key) if state is not None else None
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _num(state) -> float | None:
    try:
        return float(state.state) if state is not None and state.state not in BAD else None
    except (TypeError, ValueError):
        return None


class Beetwerk:
    """Garten: Mähroboter und Bewässerung."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, GARDEN_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(BW_DEFAULTS)
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._dev: tuple[float, dict] | None = None
        self._water_end: float | None = None
        self._was_watering = False
        self._calm_since: float | None = None
        self._stop_timer = None
        self._gts: dict[str, Any] = {}
        self._gts_at: float = 0
        self._plan: dict | None = None
        self._plan_at = 0.0
        haus.extra_status["beetwerk"] = self.status

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in BW_KEYS})
        self._persist = stored.get("persist") or {}

    async def _act_free(self, _data: dict, by: str) -> None:
        """Knopf „Garten frei“: Melder eine Stunde lang nicht beachten, Pause aufheben."""
        now = dt_util.utcnow().timestamp()
        self._persist["guard_ignore"] = now + 3600
        self._persist["guard_at"] = 0
        self._persist["busy_until"] = None
        self.log.add("garden", "Garten frei – Mäher darf wieder", f"Melder 1 Std. nicht beachtet · {by}", module="beetwerk")
        self._save()
        await self.async_evaluate()

    async def async_start(self) -> None:
        self.haus.action_handlers["bw_free"] = self._act_free
        self.haus.action_handlers["bw_busy"] = lambda _d, by: self.async_busy(hours=2, by=by)
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        self._track_live()
        # nach einem Neustart: laufende Bewässerung zu Ende führen bzw. Ventil schließen
        await self._async_water_step()

    async def async_stop(self) -> None:
        if self._stop_timer:
            self._stop_timer()
            self._stop_timer = None
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if getattr(self, "_live_unsub", None):
            self._live_unsub()
            self._live_unsub, self._live_ids = None, None
        await self._store.async_save(self._data())

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "persist": self._persist}

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in BW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="beetwerk", old=self.settings)
        was = bool(self.settings.get("bw_plan"))
        self.settings.update(settings)
        self._dev = None
        self._plan_at = 0.0  # Mähplan neu rechnen
        now_on = bool(self.settings.get("bw_plan"))
        ent = self.entities()
        if now_on and not was:
            # bisherige Zeitpläne merken – beim Abschalten des Mähplans kommen sie zurück
            self._persist["timers_backup"] = self.timers(ent)
            self.log.add("garden", "Mähplan eingeschaltet", "Beetwerk legt die Mähzeiten nach Wetter fest; bisherige Zeitpläne gemerkt", module="beetwerk")
        elif was and not now_on:
            for t in self._persist.pop("timers_backup", None) or []:
                await self._async_write_timer(t["id"], t["on"], t["start"] or "08:00", t["end"] or "10:00", t["days"])
            self._plan = None
            self.log.add("garden", "Mähplan ausgeschaltet", "bisherige Zeitpläne am Mäher wiederhergestellt", module="beetwerk")
        self._save()
        if now_on:
            await self._async_mow_plan(ent, force=True)

    # ------------------------------------------------------------ Entitäten
    def _ids(self, domain: str) -> list[str]:
        ids = getattr(self.hass.states, "async_entity_ids", None)
        return sorted(ids(domain)) if ids else []

    def _name(self, entity_id: str | None) -> str:
        st = self.hass.states.get(entity_id) if entity_id else None
        return (st.name if st is not None and getattr(st, "name", None) else None) or (entity_id or "–")

    def _track_live(self) -> None:
        """Mäher und Ventile beobachten: ändern sie sich, zieht das Panel sofort nach (nicht erst im Minutentakt)."""
        try:
            ids = sorted({self.mower(), *(v for z in self.zones() for v in z.get("valves") or [])} - {None})
        except Exception:  # noqa: BLE001
            ids = []
        if ids == getattr(self, "_live_ids", None):
            return
        if getattr(self, "_live_unsub", None):
            self._live_unsub()
        self._live_ids = ids
        self._live_unsub = async_track_state_change_event(self.hass, ids, lambda _e: self.haus.push_status("beetwerk")) if ids else None

    def mower(self) -> str | None:
        return self.settings.get("bw_mower") or next(iter(self._ids("lawn_mower")), None)

    def _find(self, domain: str, words: tuple[str, ...], device_class: str | None = None) -> str | None:
        """Erste Entität der Domäne, deren ID oder Name eines der Wörter enthält (bzw. mit passender Geräteklasse)."""
        best = None
        for eid in self._ids(domain):
            st = self.hass.states.get(eid)
            hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
            dc = (st.attributes.get("device_class") if st is not None else None)
            if any(w in hay for w in words) and (device_class is None or dc in (device_class, None)):
                if "rasen" in hay or "garten" in hay:
                    return eid
                best = best or eid
        return best

    def entities(self) -> dict[str, str | None]:
        """Alle Entitäten des Gartens: gewählt oder automatisch gefunden."""
        s = self.settings
        dev = self._mower_device()
        return {
            "mower": self.mower(),
            "soil": s.get("bw_soil") or self._find("sensor", ("bodenfeuchte", "soil_moisture", "soil moisture", "moisture"), "moisture"),
            "watering": s.get("bw_watering") or self._find("binary_sensor", ("watering_now", "gießt", "giesst", "bewässerung_aktiv")),
            "need": s.get("bw_need") or self._find("binary_sensor", ("irrigation_needed", "gießen_nötig", "bewasserung_notig")),
            "valve": s.get("bw_valve") or self._find("valve", ("irrigation", "bewässer", "bewasser", "rasen", "garten", "ventil"))
            or self._find("switch", ("bewässerung", "bewasserung", "irrigation", "gartenventil")),
            "bucket": self._find("sensor", ("irrigation_rasen_1_bucket", "_bucket")),
            **dev,
        }

    def _mower_device(self) -> dict[str, str | None]:
        """Weitere Entitäten am Gerät des Mähers: Akku, Fehler, Messer, Stunden, Winterpause, Feierabend (alle 10 Min. neu gesucht)."""
        now = dt_util.utcnow().timestamp()
        if self._dev is not None and now - self._dev[0] < 600:
            return self._dev[1]
        found: dict[str, Any] = {"battery": None, "error": None, "blades_days": None, "hours": None, "winter": None,
                                 "eod": None, "status": None, "blade_rpm": None, "blades_quality": None, "capacity": None,
                                 "wire": None, "wlan": None, "humidity": None, "duration": None, "next_start": None,
                                 "auto": None, "timers": []}
        mower = self.mower()
        try:
            reg = er.async_get(self.hass)
            entry = reg.async_get(mower) if mower else None
            ents = er.async_entries_for_device(reg, entry.device_id) if entry is not None and getattr(entry, "device_id", None) else []
        except Exception:  # noqa: BLE001 - ohne Register (z. B. Tests) nur die Hauptentität
            ents = []
        for e in ents:
            if getattr(e, "disabled_by", None) is not None:
                continue
            eid = e.entity_id
            dc = getattr(e, "device_class", None) or getattr(e, "original_device_class", None)
            if e.domain == "sensor" and (dc == "battery" or eid.endswith(("_battery_charge", "_batterie", "_battery"))):
                if not found["battery"] or eid.endswith("_charge"):
                    found["battery"] = eid
            elif e.domain == "sensor" and eid.endswith(("_error_message", "_fehlermeldung")):
                found["error"] = eid
            elif e.domain == "sensor" and ("blades_days" in eid or "messer_tage" in eid):
                found["blades_days"] = eid
            elif e.domain == "sensor" and ("statistic_hours" in eid or "betriebsstunden" in eid):
                found["hours"] = eid
            elif e.domain == "switch" and "winter" in eid:
                found["winter"] = eid
            elif e.domain == "button" and eid.endswith(("_eod", "_feierabend")):
                found["eod"] = eid
            elif e.domain == "sensor" and eid.endswith(("_status_plain", "_substatus_plain")) and not found["status"]:
                found["status"] = eid
            elif e.domain == "sensor" and eid.endswith("_motor_blade"):
                found["blade_rpm"] = eid
            elif e.domain == "sensor" and eid.endswith("_blades_quality"):
                found["blades_quality"] = eid
            elif e.domain == "sensor" and eid.endswith("_battery_capacity"):
                found["capacity"] = eid
            elif e.domain == "sensor" and eid.endswith("_wire"):
                found["wire"] = eid
            elif e.domain == "sensor" and eid.endswith(("_wlan_rssi", "_wifi_signal")):
                found["wlan"] = eid
            elif e.domain == "sensor" and eid.endswith("_climate_humidity"):
                found["humidity"] = eid
            elif e.domain == "sensor" and eid.endswith("_status_duration"):
                found["duration"] = eid
            elif e.domain == "sensor" and eid.endswith("_timer_next_unix"):
                found["next_start"] = eid
            elif e.domain == "button" and eid.endswith("_auto"):
                found["auto"] = eid
            elif e.domain == "switch" and "_timer_" in eid:
                found["timers"].append(eid)
        found["timers"].sort(key=lambda x: int(x.rsplit("_", 1)[-1]) if x.rsplit("_", 1)[-1].isdigit() else 99)
        self._dev = (now, found)
        return found

    # ------------------------------------------------------------ Regeln
    def _reasons(self, ent: dict, now: float) -> list[str]:
        """Gründe für eine Mähpause gerade jetzt."""
        on = set(self.settings.get("bw_pause") or [])
        out: list[str] = []
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        if "rain" in on and weather is not None and weather.state in RAINY:
            out.append("rain")
        soil = _num(self.hass.states.get(ent["soil"])) if ent.get("soil") else None
        if "soil" in on and soil is not None and soil >= float(self.settings.get("bw_soil_wet") or 85):
            out.append("soil")
        out_temp, _rh = self.haus.outside_air()
        if "frost" in on and out_temp is not None and out_temp < float(self.settings.get("bw_frost") or 3):
            out.append("frost")
        watering = self._watering(ent)
        if watering:
            self._was_watering = True
        elif self._was_watering:
            self._was_watering = False
            self._water_end = now
        after = float(self.settings.get("bw_water_after") or 0) * 60
        if "water" in on and (watering or (self._water_end and now - self._water_end < after)):
            out.append("water")
        before = set(self._persist.get("reasons") or [])
        if self.settings.get("bw_heat", True) and out_temp is not None:
            limit = float(self.settings.get("bw_heat_temp") or 30)
            if out_temp >= limit or ("heat" in before and out_temp > limit - 2):
                out.append("heat")
        if self.settings.get("bw_guard", True) and self.guard_seen(now):
            out.append("guard")
        if (self._persist.get("busy_until") or 0) > now:
            out.append("busy")
        if getattr(self.haus, "severe", None) and self._ww_mower():
            out.append("storm")
        if self.settings.get("bw_night", True) and self.is_night():
            out.append("night")
        return out

    def _ww_mower(self) -> bool:
        """Wachwerk › Wetter-Schutz: Mäher bei Unwetterwarnung in die Station?"""
        from .const import DOMAIN, MODULE_SECURITY  # noqa: PLC0415 - vermeidet Ringimport
        ww = (self.hass.data.get(DOMAIN) or {}).get(MODULE_SECURITY)
        return bool(ww and ww.settings.get("ww_wx", True) and ww.settings.get("ww_wx_mower", True))

    # ------------------------------------------------------------ Garten frei, Igelschutz
    def guard_sensors(self) -> list[str]:
        """Person/Haustier-Sensoren im Garten (z. B. Kamera), gewählt oder automatisch."""
        chosen = [e for e in self.settings.get("bw_guard_sensors") or [] if e]
        if chosen:
            return chosen
        out = []
        for eid in self._ids("binary_sensor"):
            st = self.hass.states.get(eid)
            hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
            if any(w in hay for w in ("garten", "garden", "rasen", "lawn", "terrasse")) and any(
                    w in hay for w in ("person", "haustier", "pet", "animal", "tier", "kind", "child")) and "battery" not in hay:
                out.append(eid)
        return out

    def guard_seen(self, now: float) -> bool:
        """Jemand im Garten: Sensor an oder vor weniger als „Wartezeit“ zuletzt an."""
        wait = float(self.settings.get("bw_guard_wait") or 30) * 60
        seen = self._persist.get("guard_at") or 0
        if (self._persist.get("guard_ignore") or 0) > now:
            return False  # „Garten frei“ aus der Nachricht: Melder eine Stunde lang nicht beachten
        hit = None
        for eid in self.guard_sensors():
            st = self.hass.states.get(eid)
            if st is not None and st.state == "on":
                hit = eid
                break
        if hit:
            self._persist["guard_at"] = seen = now
            self._persist["guard_by"] = hit
        return bool(seen) and now - seen < wait

    def camera(self) -> str | None:
        chosen = self.settings.get("bw_camera")
        if chosen:
            return chosen
        cams = [e for e in self._ids("camera") if any(w in e for w in ("garten", "garden", "rasen"))]
        return next((c for c in cams if "schnapp" not in c and "snapshot" not in c), cams[0] if cams else None)

    def _image(self) -> str | None:
        cam = self.camera()
        return f"/api/camera_proxy/{cam}" if cam else None

    def _sun(self) -> tuple[Any, Any, Any]:
        sun = self.hass.states.get(self.haus.settings.get("sun_entity") or "sun.sun")
        if sun is None:
            return None, None, None
        return sun.state, dt_util.parse_datetime(str(sun.attributes.get("next_setting") or "")), dt_util.parse_datetime(str(sun.attributes.get("next_rising") or ""))

    def is_night(self) -> bool:
        """Dunkel: Sonne unter dem Horizont (mit Puffer vor Sonnenuntergang und nach Sonnenaufgang)."""
        state, setting, rising = self._sun()
        if state is None:
            return False
        margin = float(self.settings.get("bw_night_margin") or 0) * 60
        now = dt_util.utcnow()
        if state == "below_horizon":
            return True
        if margin and setting is not None and (setting - now).total_seconds() < margin:
            return True
        # kurz nach Sonnenaufgang: next_rising liegt dann ~24 Std. in der Zukunft
        if margin and rising is not None and 86400 - (rising - now).total_seconds() < margin:
            return True
        return False

    async def async_busy(self, hours: float | None = None, until: str | None = None, by: str | None = None) -> None:
        """„Garten belegt“: Mäher fährt heim und wartet bis zur Uhrzeit (bzw. … Stunden); None = aufheben."""
        now = dt_util.utcnow().timestamp()
        if until == "evening":
            end = dt_util.now().replace(hour=23, minute=59, second=0, microsecond=0).timestamp()
        elif hours:
            end = now + float(hours) * 3600
        else:
            end = None
        self._persist["busy_until"] = end
        self._persist["busy_evening"] = until == "evening"
        if end:
            self.log.add("garden", "Garten belegt – Mäher bleibt in der Station",
                         f"bis {dt_util.as_local(dt_util.utc_from_timestamp(end)).strftime('%H:%M')}" + (f" · {by}" if by else ""), module="beetwerk")
        else:
            self.log.add("garden", "Garten wieder frei", by or "", module="beetwerk")
        self._save()
        await self.async_evaluate()

    def _watering(self, ent: dict) -> bool:
        if (self._persist.get("run") or {}).get("cur"):
            return True
        for z in self.zones():
            for valve in z.get("valves") or []:
                v = self.hass.states.get(valve)
                if v is not None and v.state in ("open", "opening", "on"):
                    return True
        st = self.hass.states.get(ent["watering"]) if ent.get("watering") else None
        if st is not None and st.state == "on":
            return True
        v = self.hass.states.get(ent["valve"]) if ent.get("valve") else None
        return v is not None and v.state in ("open", "opening", "on")

    @perf.timed("beetwerk.minute")
    async def _async_tick(self, _now=None) -> None:
        self.haus.status_dirty("beetwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        self._track_live()  # neue Zonen bzw. anderer Mäher
        try:
            await self.async_evaluate()
        except Exception:  # noqa: BLE001 - Beetwerk darf den Takt nicht stoppen
            _LOGGER.exception("Beetwerk: Auswertung fehlgeschlagen")

    # ------------------------------------------------------------ Grünlandtemperatursumme
    async def _async_gts(self, force: bool = False) -> None:
        """Tagesmittel der Außentemperatur seit 1. Januar (Statistik) – einmal je Stunde; dazu das Vorjahr zum Vergleich."""
        now = dt_util.utcnow().timestamp()
        if not force and now - self._gts_at < 3600:
            return
        self._gts_at = now
        sensor = self.haus.settings.get("outside_sensor")
        if not sensor:
            self._gts = {"error": "Kein Außentemperatur-Sensor gewählt (Hauswerk › Wetter)."}
            return
        today = dt_util.now().date()
        try:
            stats = await geraet.async_stats(self.hass, [sensor], date(today.year - 1, 1, 1))
        except ImportError:
            return
        except Exception as err:  # noqa: BLE001
            self._gts = {"error": f"Statistik nicht lesbar: {err}"}
            return
        daily: dict[str, float] = {}
        for r in stats.get(sensor) or []:
            if r.get("mean") is not None:
                daily[geraet.row_day(r)] = float(r["mean"])
        self._gts_calc(daily, today)

    def _gts_calc(self, daily: dict[str, float], today) -> None:
        y = str(today.year)
        cur = gts_series({d: v for d, v in daily.items() if d.startswith(y) and d < today.isoformat()})
        prev = gts_series({d: v for d, v in daily.items() if d.startswith(str(today.year - 1))})
        # Vorhersage: Tagesmittel der nächsten Tage aus der Stunden-Vorhersage
        ahead: list[float] = []
        byday: dict[str, list[float]] = {}
        for h in getattr(self.haus, "hourly", None) or []:
            if h.get("temp") is None:
                continue
            d = dt_util.as_local(dt_util.utc_from_timestamp(h["ts"])).date().isoformat()
            if d >= today.isoformat():
                byday.setdefault(d, []).append(h["temp"])
        ahead = [sum(v) / len(v) for d, v in sorted(byday.items()) if len(v) >= 12]
        self._gts_full = (cur, ahead)
        value = cur[-1][1] if cur else 0.0
        reached = gts_reached(cur)
        missing = today.timetuple().tm_yday - 1 - len(cur)
        self._gts = {
            "value": value, "reached": reached, "forecast": gts_forecast(cur, GTS_START, cur[-1][0] if cur else today.isoformat(), ahead) if cur and not reached else None,
            "prev_reached": gts_reached(prev), "prev_value": next((v for d, v in reversed(prev) if d[5:] <= today.isoformat()[5:]), None),
            # für die Kurve: je Woche ein Punkt (Tag im Jahr, Summe)
            "series": [[i + 1, v] for i, (d, v) in enumerate(cur) if i % 3 == 0 or i == len(cur) - 1],
            "prev_series": [[i + 1, v] for i, (d, v) in enumerate(prev) if i % 3 == 0],
            "missing": max(0, missing), "limit": GTS_START, "year": today.year,
        }
        # Nachricht einmal im Jahr, wenn 200 erreicht (nur im Frühjahr)
        if reached and self.settings.get("bw_gts", True) and self._persist.get("gts_sent") != y and today.month <= 6:
            self._persist["gts_sent"] = y
            self.log.add("garden", "Vegetationsbeginn", f"Grünlandtemperatursumme {GTS_START:.0f} °C am {reached[8:10]}.{reached[5:7]}. erreicht", module="beetwerk")
            self.haus.notify("bw_gts", "mower_care", "Vegetationsbeginn – der Rasen wächst",
                             f"Grünlandtemperatursumme {GTS_START:.0f} °C erreicht: Zeit für die erste Düngung"
                             + (" und den Saisonstart des Mähroboters" if self.mower() else "") + ".", actions=[{"title": "Gesehen", "do": "ack"}])
            self._save()

    def gts(self) -> dict[str, Any]:
        return dict(self._gts or {})

    def gts_when(self, limit: float) -> tuple[str | None, str | None] | None:
        """Für die Wartung: an welchem Tag dieses Jahr die Summe die Grenze erreicht hat bzw. voraussichtlich erreicht."""
        full = getattr(self, "_gts_full", None)
        if not full or not full[0]:
            return None
        cur, ahead = full
        reached = gts_reached(cur, limit)
        return reached, (None if reached else gts_forecast(cur, limit, cur[-1][0], ahead))

    async def async_evaluate(self) -> None:
        self.haus.status_dirty("beetwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        await self._async_water_step()
        try:
            await self._async_gts()
        except Exception:  # noqa: BLE001 - die Summe darf nichts anderes stören
            _LOGGER.debug("Grünlandtemperatursumme nicht berechenbar", exc_info=True)
        self._water_check_eval(dt_util.utcnow().timestamp())
        for step in (self._water_season, self._leak_check, self._tank_check):
            try:
                step()
            except Exception:  # noqa: BLE001 - Zusatzprüfungen dürfen das Gießen nicht stören
                _LOGGER.debug("Beetwerk: %s fehlgeschlagen", step.__name__, exc_info=True)
        await self._water_guard()
        await self._async_water_plan()
        await self._async_water_heat()
        ent = self.entities()
        mower = ent.get("mower")
        now = dt_util.utcnow().timestamp()
        reasons = self._reasons(ent, now)
        self._persist["reasons"] = reasons
        st = self.hass.states.get(mower) if mower else None
        state = st.state if st is not None else None
        paused = self._persist.get("paused")
        today = dt_util.now().date().isoformat()
        if paused and paused.get("day") != today:
            paused = self._persist["paused"] = None
        winter = self._on(ent.get("winter"))
        await self._async_pause(ent, mower, state, reasons, paused, winter, now, today)
        self._track(ent, mower, state, now)
        if self.settings.get("bw_plan") and not winter:
            await self._async_mow_plan(ent)
        # Fehler: „braucht Hilfe“
        err = self.error_text(ent, state)
        if err:
            self.haus.notify("bw_mower_error", "mower", "Mähroboter braucht Hilfe", f"{self._name(mower)}: {err}", image=self._image(),
                             actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_mower_error")
        # Wartung: Messer
        days = _num(self.hass.states.get(ent["blades_days"])) if ent.get("blades_days") else None
        limit = float(self.settings.get("bw_blades_days") or 0)
        if days is not None and limit and days >= limit and not winter:
            self.haus.notify("bw_blades", "mower_care", "Mähroboter: Messer wechseln", f"seit {days:.0f} Tagen im Einsatz (Hinweis ab {limit:.0f})", actions=[{"title": "In 7 Tagen wieder", "do": "hold", "minutes": 10080}, {"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_blades")
        for key, text in self.wear(ent).items():
            if text and not winter:
                self.haus.notify(f"bw_wear_{key}", "mower_care", "Mähroboter: Wartung", text, actions=[{"title": "In 7 Tagen wieder", "do": "hold", "minutes": 10080}, {"title": "Gesehen", "do": "ack"}])
            else:
                self.haus.clear(f"bw_wear_{key}")
        self._season(ent, winter)
        self._watch(ent, mower, state, winter, now)
        self._live_mower(ent, mower, st, err, winter)

    def _live_mower(self, ent: dict, mower: str | None, st, err: str | None, winter: bool) -> None:
        """Live-Kachel auf dem iPhone, solange der Mähroboter unterwegs ist: mäht seit …, fährt heim (mit Grund), Akku."""
        if getattr(self.haus, "live", None) is None:
            return
        if not mower or st is None or winter or st.state not in ("mowing", "returning", "paused", "error"):
            self.haus.live_end("bw_mower")
            return
        since = dt_util.as_local(st.last_changed).strftime("%H:%M")
        paused = self._persist.get("paused") or {}
        if err or st.state == "error":
            msg = f"braucht Hilfe: {err}" if err else "braucht Hilfe"
        elif st.state == "mowing":
            msg = f"mäht seit {since}"
        elif st.state == "returning":
            msg = f"fährt heim – {paused['why']}" if paused.get("why") else "fährt in die Station"
        else:
            msg = f"pausiert seit {since}"
        bat = _num(self.hass.states.get(ent["battery"])) if ent.get("battery") else _num_attr(st, "battery_level")
        self.haus.live("bw_mower", "mower", self._name(mower), msg, progress=round(bat) if bat is not None else None,
                       progress_max=100 if bat is not None else None, critical=f"{bat:.0f} %" if bat is not None else None,
                       icon="mdi:robot-mower", color="#16a34a", url="/hauswerk/beetwerk/garten", gap=600,
                       phase="error" if (err or st.state == "error") else st.state)

    async def _async_pause(self, ent: dict, mower: str | None, state: str | None, reasons: list[str],
                           paused: dict | None, winter: bool, now: float, today: str) -> None:
        """Mähpause: mäht, aber ein Grund spricht dagegen -> zur Station; Grund vorbei -> wieder starten."""
        if mower and state == "mowing" and reasons:
            why = ", ".join(PAUSE_TEXT[r] for r in reasons)
            # Igelschutz und „belegt bis heute Abend“: Feierabend (Robonect mäht am nächsten Tag nach Plan weiter)
            if ent.get("eod") and set(reasons) <= {"night", "busy"} and ("busy" not in reasons or self._persist.get("busy_evening")):
                await self._call("button", "press", ent["eod"])
            else:
                await self._call("lawn_mower", "dock", mower)
            self._persist["paused"] = {"at": now, "why": why, "reasons": reasons, "day": today}
            self._calm_since = None
            msg = why
            if "guard" in reasons and self._persist.get("guard_by"):
                msg += f" ({self._name(self._persist['guard_by'])})"
            self.log.add("garden", "Mähpause – Mäher fährt in die Station", msg, module="beetwerk")
            if "guard" in reasons:
                self.haus.notify("bw_guard", "mower_guard", "Mäher fährt heim", f"Jemand im Garten – {self._name(mower)} wartet in der Station",
                                 image=self._image(), actions=[{"title": "Garten frei", "do": "bw_free"}, {"title": "2 Std. belegt", "do": "bw_busy"}])
            self._save()
            return
        if paused:
            # Gründe während der Pause sammeln (für die Wartezeit)
            seen = set(paused.get("reasons") or []) | set(reasons)
            if seen != set(paused.get("reasons") or []):
                paused["reasons"] = sorted(seen)
        if paused and not reasons and mower and not winter:
            self.haus.clear("bw_guard")
            got = set(paused.get("reasons") or [])
            if got <= {"night"} or (got <= {"night", "busy"} and self._persist.get("busy_evening")):
                # Igelschutz: nicht selbst wieder starten – der Zeitplan des Mähers übernimmt
                self._persist["paused"] = None
                self._save()
                return
            self._calm_since = self._calm_since or now
            wait = 0.0
            if got & set(WEATHER_REASONS):
                wait = float(self.settings.get("bw_resume_wait") or 60) * 60
            if "guard" in got:
                wait = max(wait, 0.0)  # die Wartezeit steckt schon in guard_seen()
            until = str(self.settings.get("bw_resume_until") or "19:00")
            local = dt_util.now()
            h, m = (int(x) for x in until.split(":")[:2])
            if self.settings.get("bw_resume", True) and now - self._calm_since >= wait and local.hour * 60 + local.minute < h * 60 + m:
                if state in ("docked", "paused"):
                    if self.settings.get("bw_plan") and ent.get("auto"):
                        # Mähplan: zurück in den Automatik-Modus – der Mäher folgt wieder seinen Zeitplänen
                        await self._call("button", "press", ent["auto"])
                    else:
                        await self._call("lawn_mower", "start_mowing", mower)
                    self.log.add("garden", "Mähpause vorbei – Mäher startet wieder", paused.get("why"), module="beetwerk")
                self._persist["paused"] = None
                self._calm_since = None
                self._save()
        elif reasons:
            self._calm_since = None

    # ------------------------------------------------------------ Statistik, Verschleiß, Saison, Wächter
    def _track(self, ent: dict, mower: str | None, state: str | None, now: float) -> None:
        """Je Minute: Mähzeit, Ladevorgänge, Fehler, Messer-Drehzahl und Akku-Kapazität je Tag merken."""
        if not mower:
            return
        p = self._persist
        day = dt_util.now().date().isoformat()
        stats = p.setdefault("stats", {})
        d = stats.setdefault(day, {"min": 0, "charges": 0, "errors": 0})
        last = p.get("last_state")
        if state not in BAD:
            if state == "mowing":
                d["min"] = d.get("min", 0) + 1
                rpm = _num(self.hass.states.get(ent["blade_rpm"])) if ent.get("blade_rpm") else None
                if rpm:
                    d["rpm_sum"] = d.get("rpm_sum", 0) + rpm
                    d["rpm_n"] = d.get("rpm_n", 0) + 1
            if state == "docked" and last in ("returning", "mowing"):
                d["charges"] = d.get("charges", 0) + 1
            if state == "error" and last != "error":
                d["errors"] = d.get("errors", 0) + 1
                err = self.error_text(ent, state) or "Fehler"
                p["errors"] = (p.get("errors") or [])[-99:] + [{"at": now, "text": err}]
            if state != last:
                p["last_state"], p["last_state_at"] = state, now
        cap = _num(self.hass.states.get(ent["capacity"])) if ent.get("capacity") else None
        if cap:
            d["cap"] = max(d.get("cap") or 0, cap)
            p["cap_max"] = max(p.get("cap_max") or 0, cap)
        hours = _num(self.hass.states.get(ent["hours"])) if ent.get("hours") else None
        if hours is not None:
            d.setdefault("hours0", hours)
            d["hours1"] = hours
        out_temp, _rh = self.haus.outside_air()
        if out_temp is not None:
            d["tmin"] = min(d.get("tmin", out_temp), out_temp)
            d["tmax"] = max(d.get("tmax", out_temp), out_temp)
        if len(stats) > 60:
            for k in sorted(stats)[:-60]:
                stats.pop(k, None)
        if now - (p.get("saved_at") or 0) > 600:
            p["saved_at"] = now
            self._save()

    def _days(self, n: int, skip_today: bool = False) -> list[tuple[str, dict]]:
        stats = self._persist.get("stats") or {}
        today = dt_util.now().date()
        out = []
        for i in range(1 if skip_today else 0, n + (1 if skip_today else 0)):
            k = (today - timedelta(days=i)).isoformat()
            out.append((k, stats.get(k) or {}))
        return out

    def wear(self, ent: dict) -> dict[str, str | None]:
        """Verschleiß und Zustand: Messer stumpf, Akku altert, Draht- und WLAN-Signal schwach, Feuchte im Gehäuse."""
        out: dict[str, str | None] = {"blades": None, "battery": None, "wire": None, "wlan": None, "humid": None}
        quality = _num(self.hass.states.get(ent["blades_quality"])) if ent.get("blades_quality") else None
        recent = [d for _k, d in self._days(7) if d.get("rpm_n", 0) >= 30]
        older = [d for _k, d in self._days(30)[7:] if d.get("rpm_n", 0) >= 30]
        if quality and quality < 30:
            out["blades"] = f"Messerqualität nur noch {quality:.0f} % – Messer bald wechseln"
        elif len(recent) >= 3 and len(older) >= 5:
            now_rpm = sum(d["rpm_sum"] for d in recent) / sum(d["rpm_n"] for d in recent)
            base = sum(d["rpm_sum"] for d in older) / sum(d["rpm_n"] for d in older)
            if base and now_rpm < base * 0.9:
                out["blades"] = f"Messer drehen {100 - now_rpm / base * 100:.0f} % langsamer als sonst – Messer stumpf oder Gras sehr hoch"
        cap = _num(self.hass.states.get(ent["capacity"])) if ent.get("capacity") else None
        best = self._persist.get("cap_max") or 0
        lim = float(self.settings.get("bw_battery_min") or 70)
        if cap and best and cap < best * lim / 100:
            out["battery"] = f"Akku hat nur noch {cap:.0f} mAh ({cap / best * 100:.0f} % von {best:.0f}) – Akku altert"
        st = self.hass.states.get(self.mower() or "")
        mowing = st is not None and st.state == "mowing"
        wire = _num(self.hass.states.get(ent["wire"])) if ent.get("wire") else None
        if mowing and wire is not None and wire < 40:
            out["wire"] = f"Signal des Begrenzungsdrahts schwach ({wire:.0f} %) – Draht oder Ladestation prüfen"
        wlan = _num(self.hass.states.get(ent["wlan"])) if ent.get("wlan") else None
        if wlan is not None and 0 <= wlan < 25:
            out["wlan"] = f"WLAN am Mäher schwach ({wlan:.0f} %) – Verbindung kann abreißen"
        humid = _num(self.hass.states.get(ent["humidity"])) if ent.get("humidity") else None
        if humid is not None and humid >= 80:
            out["humid"] = f"Feuchte im Gehäuse {humid:.0f} % – Mäher trocknen lassen, Dichtungen prüfen"
        return out

    def _season(self, ent: dict, winter: bool) -> None:
        """Herbst: dauerhaft kalt -> „Winterpause einlegen?“; Frühjahr in der Winterpause: dauerhaft mild -> „Saison starten?“."""
        if not self.settings.get("bw_season", True) or not self.mower():
            self.haus.clear("bw_season")
            return
        month = dt_util.now().month
        days = [d for _k, d in self._days(5, skip_today=True)]
        if not winter and month in (9, 10, 11, 12, 1, 2):
            last3 = days[:3]
            if len(last3) == 3 and all("tmax" in d and d["tmax"] < 5 for d in last3):
                self.haus.notify("bw_season", "mower_care", "Mähroboter: Winterpause einlegen?",
                                 "Seit 3 Tagen kaum über 5 °C – der Rasen wächst nicht mehr. Mäher reinigen, laden und einlagern.", actions=[{"title": "Gesehen", "do": "ack"}])
                return
        if winter and month in (2, 3, 4, 5, 6):
            if len(days) == 5 and all("tmin" in d and d["tmin"] >= 5 for d in days):
                self.haus.notify("bw_season", "mower_care", "Mähroboter: Saison starten?",
                                 "Seit 5 Tagen nachts über 5 °C – der Rasen wächst wieder.", actions=[{"title": "Gesehen", "do": "ack"}])
                return
        self.haus.clear("bw_season")

    def _watch(self, ent: dict, mower: str | None, state: str | None, winter: bool, now: float) -> None:
        """Wächter: außerhalb der Station ohne Verbindung, steht lange im Garten, nachts nicht in der Station."""
        if not mower or not self.settings.get("bw_watch", True) or winter:
            for k in ("bw_watch_lost", "bw_watch_stuck", "bw_watch_night"):
                self.haus.clear(k)
            return
        p = self._persist
        lim = float(self.settings.get("bw_watch_min") or 20) * 60
        name = self._name(mower)
        st = self.hass.states.get(mower)
        since = (now - st.last_changed.timestamp()) if st is not None and getattr(st, "last_changed", None) else 0
        last = p.get("last_state")
        if state in ("unavailable", None) and last in UNSAFE and since >= lim:
            self.haus.notify("bw_watch_lost", "mower", "Mähroboter nicht erreichbar",
                             f"{name} ist seit {since / 60:.0f} Min. ohne Verbindung und war nicht in der Station – WLAN weg oder gestohlen?",
                             image=self._image(), actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_watch_lost")
        if state == "paused" and since >= lim and not p.get("paused"):
            self.haus.notify("bw_watch_stuck", "mower", "Mähroboter steht im Garten",
                             f"{name} steht seit {since / 60:.0f} Min. außerhalb der Station", image=self._image(), actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_watch_stuck")
        local = dt_util.now()
        if state in UNSAFE and (local.hour >= 22 or local.hour < 5) and self.is_night():
            self.haus.notify("bw_watch_night", "mower", "Mähroboter nachts nicht in der Station",
                             f"{name}: {state} – bitte nachsehen", image=self._image(), actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_watch_night")

    def stats(self) -> dict[str, Any]:
        """Statistik: Mähstunden, Ladevorgänge, Fehler – 7 Tage und je Tag (14), häufigste Fehler."""
        days = self._days(14)
        def hrs(d: dict) -> float:
            if "hours0" in d and "hours1" in d and d["hours1"] >= d["hours0"]:
                return max(d["hours1"] - d["hours0"], d.get("min", 0) / 60)
            return d.get("min", 0) / 60
        week = days[:7]
        now = dt_util.utcnow().timestamp()
        errs = [e for e in self._persist.get("errors") or [] if now - e["at"] < 7 * 86400]
        top: dict[str, dict] = {}
        for e in errs:
            t = top.setdefault(e["text"], {"text": e["text"], "count": 0, "hours": []})
            t["count"] += 1
            t["hours"].append(dt_util.as_local(dt_util.utc_from_timestamp(e["at"])).hour)
        for t in top.values():
            h = sorted(t.pop("hours"))
            t["from"], t["to"] = h[len(h) // 4], h[(len(h) * 3) // 4]
        return {
            "week_hours": round(sum(hrs(d) for _k, d in week), 1),
            "week_charges": sum(d.get("charges", 0) for _k, d in week),
            "week_errors": sum(d.get("errors", 0) for _k, d in week),
            "days": [{"day": k, "hours": round(hrs(d), 2), "charges": d.get("charges", 0), "errors": d.get("errors", 0)} for k, d in reversed(days)],
            "errors": sorted(top.values(), key=lambda t: -t["count"]),
            "last_errors": [{"at": dt_util.utc_from_timestamp(e["at"]).isoformat(), "text": e["text"]} for e in reversed((self._persist.get("errors") or [])[-10:])],
            "cap_max": self._persist.get("cap_max"),
        }

    # ------------------------------------------------------------ Mähplan
    def _done_by_day(self) -> dict[str, float]:
        """Gemähte Stunden je Tag – nur Tage mit Messung."""
        out = {}
        for k, d in (self._persist.get("stats") or {}).items():
            if "hours0" in d and "hours1" in d and d["hours1"] >= d["hours0"]:
                out[k] = max(d["hours1"] - d["hours0"], d.get("min", 0) / 60)
            else:
                out[k] = d.get("min", 0) / 60
        return out

    def _plan_cfg(self) -> dict[str, Any]:
        s = self.settings
        def mins(v: str, d: int) -> int:
            try:
                h, m = (int(x) for x in str(v).split(":")[:2])
                return h * 60 + m
            except (TypeError, ValueError):
                return d
        pause = set(s.get("bw_pause") or [])
        return {"hours_week": float(s.get("bw_plan_hours") or 0), "from": mins(s.get("bw_plan_from"), 540), "to": mins(s.get("bw_plan_to"), 1140),
                "days": list(s.get("bw_plan_days") or MOW_DAYS), "season": s.get("bw_plan_season", True) is not False,
                "frost": float(s.get("bw_frost") or 3) if "frost" in pause else None,
                "heat": float(s.get("bw_heat_temp") or 30) if s.get("bw_heat", True) else None,
                "wet": 2 if "rain" in pause else 0, "margin": int(s.get("bw_night_margin") or 0),
                "holiday": s.get("bw_plan_holiday") or "sunday", "holidays": self._holidays()}

    def _holidays(self) -> list[str]:
        """Feiertage der nächsten Tage aus dem Arbeitstage-Kalender (Workday): Mo–Fr, aber kein Arbeitstag."""
        try:
            return list(self.haus.free_days(8))
        except Exception:  # noqa: BLE001 - ohne Kalender: keine Feiertage
            return []

    def _sun_minutes(self) -> tuple[int, int] | None:
        if not self.settings.get("bw_night", True):
            return None
        _st, setting, rising = self._sun()
        if setting is None or rising is None:
            return None
        r, t = dt_util.as_local(rising), dt_util.as_local(setting)
        return r.hour * 60 + r.minute, t.hour * 60 + t.minute

    def _water_block(self) -> list[tuple[int, int]]:
        """Täglich gesperrt: Gießplan plus „nach dem Bewässern nicht mähen“."""
        if not self.settings.get("bw_water_auto"):
            return []
        try:
            h, m = (int(x) for x in str(self.settings.get("bw_water_time") or "05:00").split(":")[:2])
        except ValueError:
            return []
        total = sum(self._zone_secs(z) * max(1, len(z.get("valves") or [])) + (max(1, z.get("cycles") or 1) - 1) * (z.get("soak") or 20) * 60
                    for z in self.zones() if z.get("auto")) / 60
        start = h * 60 + m
        return [(start, min(1440, int(start + total + float(self.settings.get("bw_water_after") or 0))))]

    def mow_plan(self) -> dict | None:
        return self._plan

    async def _async_mow_plan(self, ent: dict, force: bool = False) -> None:
        """Stündlich (und nach jeder Änderung): Mähplan rechnen und in die Zeitpläne des Mähers schreiben."""
        now = dt_util.utcnow().timestamp()
        if not force and now - self._plan_at < 3600:
            await self._async_plan_direct(ent, now)
            return
        self._plan_at = now
        plan = plan_mowing(dt_util.now(), getattr(self.haus, "hourly", None) or [], self._plan_cfg(), self._done_by_day(),
                           self._sun_minutes(), self._water_block())
        old = self._plan
        self._plan = plan
        timers = self.timers(ent)
        plan["mode"] = "timers" if len(timers) >= 14 else "direct"
        if plan["mode"] == "timers":
            await self._async_plan_write(plan, timers)
        if old is None or [d["windows"] for d in old["days"]] != [d["windows"] for d in plan["days"]]:
            def hm(m: int) -> str:
                return f"{m // 60:02d}:{m % 60:02d}"
            txt = " · ".join(f"{d['wd'].capitalize()} " + ", ".join(f"{hm(a)}–{hm(b)}" for a, b in d["windows"]) for d in plan["days"] if d["windows"])
            self.log.add("garden", "Mähplan aktualisiert", f"Ziel {plan['target']:.1f} Std./Woche · geplant {plan['planned']:.1f} Std. · {txt or 'keine Mähzeit'}", module="beetwerk")
        await self._async_plan_direct(ent, now)
        self._save()

    async def _async_plan_write(self, plan: dict, timers: list[dict]) -> None:
        """Je Wochentag zwei Zeitpläne (Mo = 1 und 2 … So = 13 und 14) – nur schreiben, was sich ändert."""
        cur = {t["id"]: t for t in timers}
        def hm(m: int) -> str:
            m = min(m, 1439)
            return f"{m // 60:02d}:{m % 60:02d}"
        for d in plan["days"]:
            idx = MOW_DAYS.index(d["wd"])
            for k in range(2):
                tid = idx * 2 + k + 1
                w = d["windows"][k] if k < len(d["windows"]) else None
                want = (True, hm(w[0]), hm(w[1]), [d["wd"]]) if w else (False, (cur.get(tid) or {}).get("start") or "08:00", (cur.get(tid) or {}).get("end") or "10:00", [d["wd"]])
                have = cur.get(tid) or {}
                if (bool(have.get("on")), have.get("start"), have.get("end"), list(have.get("days") or [])) != want and not (not want[0] and not have.get("on")):
                    await self._async_write_timer(tid, *want)

    async def _async_write_timer(self, timer: int, enable: bool, start: str, end: str, days: list[str]) -> None:
        mower = self.mower()
        if mower:
            await self._call_data("robonect", "timer", {"entity_id": mower, "timer": str(timer), "enable": bool(enable),
                                                         "start": start, "end": end, "weekdays": [d for d in MOW_DAYS if d in days]})

    async def _async_plan_direct(self, ent: dict, now: float) -> None:
        """Mäher ohne Zeitpläne: Beetwerk startet ihn zu Beginn eines Mähfensters und holt ihn am Ende heim."""
        plan = self._plan
        mower = ent.get("mower")
        if not plan or plan.get("mode") != "direct" or not mower:
            return
        st = self.hass.states.get(mower)
        state = st.state if st is not None else None
        local = dt_util.now()
        today = plan["days"][0] if plan["days"] and plan["days"][0]["date"] == local.date().isoformat() else None
        m = local.hour * 60 + local.minute
        inside = any(a <= m < b for a, b in (today or {}).get("windows") or [])
        key = f"{local.date().isoformat()}:{next((a for a, b in (today or {}).get('windows') or [] if a <= m < b), '')}"
        if inside and state == "docked" and not self._persist.get("paused") and self._persist.get("direct_started") != key:
            self._persist["direct_started"] = key
            await self._call("lawn_mower", "start_mowing", mower)
            self.log.add("garden", "Mähplan: Mäher startet", "Mähfenster beginnt", module="beetwerk")
        elif not inside and state == "mowing" and self._persist.get("direct_started", "").startswith(local.date().isoformat()):
            self._persist["direct_started"] = None
            await self._call("lawn_mower", "dock", mower)
            self.log.add("garden", "Mähplan: Mäher fährt heim", "Mähfenster vorbei", module="beetwerk")

    def timers(self, ent: dict) -> list[dict[str, Any]]:
        """Zeitpläne des Mähers (Robonect: 14 Timer mit Start, Ende, Wochentagen)."""
        out = []
        for eid in ent.get("timers") or []:
            st = self.hass.states.get(eid)
            if st is None:
                continue
            a = st.attributes or {}
            wd = a.get("weekdays") or {}
            out.append({"entity": eid, "id": a.get("id") or int(eid.rsplit("_", 1)[-1]), "on": st.state == "on",
                        "start": a.get("start"), "end": a.get("end"),
                        "days": [k for k in DAY_KEYS if (wd.get(k) if isinstance(wd, dict) else False)]})
        return out

    async def async_timer(self, timer: int, enable: bool, start: str, end: str, days: list[str], by: str | None = None) -> None:
        """Zeitplan am Mäher ändern (Robonect: Aktion robonect.timer)."""
        mower = self.mower()
        if not mower:
            return
        await self._async_write_timer(timer, enable, start, end, days)
        self.log.add("garden", f"Zeitplan {timer} geändert", f"{'an' if enable else 'aus'} · {start}–{end} · "
                     + (", ".join({'mo': 'Mo', 'tu': 'Di', 'we': 'Mi', 'th': 'Do', 'fr': 'Fr', 'sa': 'Sa', 'su': 'So'}[d] for d in DAY_KEYS if d in days) or "kein Tag")
                     + (f" · {by}" if by else ""), module="beetwerk")
        self._dev = None

    def error_text(self, ent: dict, state: str | None) -> str | None:
        if state == "error":
            msg = self.hass.states.get(ent["error"]) if ent.get("error") else None
            text = msg.state if msg is not None and msg.state not in BAD else None
            return text or "Fehler"
        return None

    def _on(self, entity_id: str | None) -> bool:
        st = self.hass.states.get(entity_id) if entity_id else None
        return st is not None and st.state == "on"

    async def _call(self, domain: str, service: str, entity_id: str) -> None:
        try:
            await self.hass.services.async_call(domain, service, {"entity_id": entity_id}, blocking=False, context=self.haus.own_context("Beetwerk"))
        except Exception as err:  # noqa: BLE001 - Dienst nicht verfügbar: nur protokollieren
            self.log.add("garden", f"Befehl an {self._name(entity_id)} fehlgeschlagen", str(err), module="beetwerk")

    # ------------------------------------------------------------ Bewässerung (Smart Irrigation)
    def zones(self) -> list[dict[str, Any]]:
        """Zonen: gewählte (mit Ventil) plus automatisch alle Zonen-Sensoren von Smart Irrigation (Dauer in s, Attribut bucket)."""
        chosen = {z.get("zone"): z for z in self.settings.get("bw_zones") or [] if z.get("zone")}
        found = [e for e in self._ids("sensor") if e.startswith("sensor.smart_irrigation_")
                 and (st := self.hass.states.get(e)) is not None and "bucket" in (st.attributes or {})]
        out = []
        for zid in list(chosen) + [e for e in found if e not in chosen]:
            cfg = chosen.get(zid) or {}
            valves = [v for v in (cfg.get("valves") or ([cfg["valve"]] if cfg.get("valve") else [])) if v]
            guessed = not valves
            if guessed:
                g = self._guess_valve(zid)
                valves = [g] if g else []
            if cfg.get("manual"):
                valves = [v for v in (cfg.get("valves") or []) if v]
                guessed = False
            kind = cfg.get("kind") or ("rasen" if "rasen" in zid.lower() else None)
            out.append({"zone": zid, "valves": valves, "valve": valves[0] if valves else None, "guessed": guessed,
                        "auto": cfg.get("auto", True) is not False, "soil": cfg.get("soil"), "flow": cfg.get("flow"),
                        "kind": kind, "cycles": int(cfg.get("cycles") or 1), "soak": int(cfg.get("soak") or 20), "tank": bool(cfg.get("tank")),
                        "manual": bool(cfg.get("manual")), "cname": cfg.get("name"),
                        "every": int(cfg.get("every") or (ZONE_KINDS.get(kind or "beet") or {}).get("every") or 2),
                        "minutes": int(cfg.get("minutes") or (ZONE_KINDS.get(kind or "beet") or {}).get("minutes") or 10)})
        # ein gemeinsamer Bodenfeuchte-Sensor gilt nur bei genau einer Zone
        glob = self.entities().get("soil")
        if glob and len(out) == 1 and not out[0]["soil"]:
            out[0]["soil_auto"] = glob
        return out

    # ------------------------------------------------------------ Bewässerung: Verbrauch und Rückmeldung
    def _zone_flow(self, zone: str, cfg_flow: float | None = None) -> float | None:
        """Durchfluss in l/min: selbst eingetragen, sonst aus Smart Irrigation (Attribut throughput)."""
        if cfg_flow:
            return float(cfg_flow)
        st = self.hass.states.get(zone)
        return _num_attr(st, "throughput")

    def _zone_soil(self, zone: str) -> str | None:
        z = next((x for x in self.zones() if x["zone"] == zone), None)
        return (z or {}).get("soil") or (z or {}).get("soil_auto")

    def _zone_secs(self, z: dict) -> float:
        """Nötige Gießzeit einer Zone in s: Smart Irrigation berechnet sie; Zonen ohne: „alle … Tage, … Min.“ nach Art."""
        if z.get("manual"):
            last = ((self._persist.get("zone_last") or {}).get(z["zone"]) or {}).get("t")
            last_d = dt_util.as_local(dt_util.utc_from_timestamp(last)).date().isoformat() if last else None
            return z["minutes"] * 60 if manual_due(z["every"], last_d, dt_util.now().date().isoformat()) else 0
        return _num(self.hass.states.get(z["zone"])) or 0

    def _zone_name(self, zone: str) -> str:
        z = next((x for x in self.zones() if x["zone"] == zone), None) or {}
        return z.get("cname") or self._name(zone).removesuffix(" Dauer")

    def _water_logged(self, cur: dict, seconds: float) -> None:
        z = next((x for x in self.zones() if x["zone"] == cur["zone"]), {}) or {}
        flow = self._zone_flow(cur["zone"], z.get("flow"))
        now = dt_util.utcnow().timestamp()
        liters = round(flow * seconds / 60, 1) if flow else None
        log = self._persist.setdefault("water_log", [])
        log.append({"d": dt_util.now().date().isoformat(), "t": round(now), "zone": cur["zone"], "s": round(seconds), "l": liters, "tank": bool(z.get("tank"))})
        del log[:-600]
        # zuletzt gegossen (Teile eines Durchgangs innerhalb von 3 Std. zusammen)
        last = self._persist.setdefault("zone_last", {})
        prev = last.get(cur["zone"]) or {}
        if prev and now - prev.get("t", 0) < 3 * 3600:
            last[cur["zone"]] = {"t": round(now), "min": prev.get("min", 0) + round(seconds / 60), "l": (prev.get("l") or 0) + (liters or 0) if liters is not None or prev.get("l") else None}
        else:
            last[cur["zone"]] = {"t": round(now), "min": round(seconds / 60), "l": liters}
        rep = self._persist.get("water_report")
        if rep and cur.get("src") == "plan":
            d = rep.setdefault("done", {}).setdefault(self._zone_name(cur["zone"]), {"min": 0, "l": 0.0})
            d["min"] += round(seconds / 60)
            d["l"] = round(d["l"] + (liters or 0), 1)

    def _water_check_start(self, cur: dict) -> None:
        if not self.settings.get("bw_water_check", True):
            return
        soil = self._zone_soil(cur["zone"])
        val = _num(self.hass.states.get(soil)) if soil else None
        if val is not None:
            self._persist.setdefault("soil0", {})[cur["zone"]] = val

    def _water_check_end(self, cur: dict, now: float) -> None:
        soil0 = (self._persist.get("soil0") or {}).pop(cur["zone"], None)
        if soil0 is None:
            return
        self._persist.setdefault("water_checks", {})[cur["zone"]] = {"t": now, "soil0": soil0, "min": round((now - cur["start"]) / 60) * cur.get("parts", 1)}

    def _water_check_eval(self, now: float) -> None:
        """2 Std. nach dem Gießen: ist der Boden feuchter geworden? Wenn kaum, Hinweis (Leck, Düse, Ventil)."""
        checks = self._persist.get("water_checks") or {}
        findings = self._persist.setdefault("water_findings", {})
        for zone, c in list(checks.items()):
            if now - c["t"] < 7200:
                continue
            checks.pop(zone)
            soil = self._zone_soil(zone)
            val = _num(self.hass.states.get(soil)) if soil else None
            if val is None:
                continue
            rise = val - float(c["soil0"])
            name = self._name(zone).removesuffix(" Dauer")
            if rise < 2 and float(c["soil0"]) < 80 and not self._rain_since(c["t"] - 3600):
                txt = (f"Nach dem Gießen ({c.get('min', '?')} Min.) stieg die Bodenfeuchte nur um {str(round(rise, 1)).replace('.', ',')} Punkte "
                       f"({str(round(float(c['soil0']))).replace('.', ',')} → {str(round(val))} %) – Leck, verstopfte Düse oder Ventil prüfen; "
                       "oder der Sensor steckt nicht im Gießbereich.")
                findings[zone] = {"zone": zone, "name": name, "text": txt, "at": now}
                self.log.add("garden", f"{name}: Boden wurde nicht feuchter", txt, module="beetwerk")
            else:
                if findings.pop(zone, None):
                    self.log.add("garden", f"{name}: Bewässerung wirkt wieder", f"Bodenfeuchte +{str(round(rise, 1)).replace('.', ',')} Punkte", module="beetwerk")
        self._persist["water_checks"] = checks

    def _rain_since(self, ts: float) -> bool:
        now = dt_util.utcnow().timestamp()
        return any(h.get("rain") and ts <= (h.get("ts") or 0) <= now for h in getattr(self.haus, "hourly", None) or [])

    def water_stats(self) -> dict[str, Any]:
        """Wasser je Zone: 7 Tage und diese Saison (ab 1. März) in Litern und Euro."""
        today = dt_util.now().date()
        season0 = date(today.year if today.month >= 3 else today.year - 1, 3, 1).isoformat()
        week0 = (today - timedelta(days=6)).isoformat()
        price = float(self.settings.get("bw_water_price") or 0)
        per: dict[str, dict] = {}
        for e in self._persist.get("water_log") or []:
            if e["d"] < season0:
                continue
            p = per.setdefault(e["zone"], {"l_week": 0.0, "l_season": 0.0, "min_season": 0, "runs": 0, "unknown": False, "tank": False})
            p["tank"] = p["tank"] or bool(e.get("tank"))
            if e.get("l") is None:
                p["unknown"] = True
            else:
                p["l_season"] += e["l"]
                if e["d"] >= week0:
                    p["l_week"] += e["l"]
            p["min_season"] += round(e["s"] / 60)
            p["runs"] += 1
        for p in per.values():
            p["l_week"], p["l_season"] = round(p["l_week"]), round(p["l_season"])
            p["eur_season"] = round(p["l_season"] / 1000 * price, 2) if price and not p["tank"] else (0.0 if p["tank"] else None)
        tot = sum(p["l_season"] for p in per.values())
        tank_l = sum(p["l_season"] for p in per.values() if p["tank"])
        return {"zones": per, "l_season": tot, "l_tank": tank_l, "eur_season": round((tot - tank_l) / 1000 * price, 2) if price else None, "price": price, "since": season0,
                "findings": list((self._persist.get("water_findings") or {}).values())}

    def _guess_valve(self, zone: str) -> str | None:
        """Ventil mit gleichem Namen wie die Zone (z. B. Zone „Beet Links“ ↔ Ventil „Beet_Links“) – nicht die Ventile von Smart Irrigation selbst."""
        st = self.hass.states.get(zone)
        name = ((getattr(st, "name", None) or "") if st is not None else "").lower().removesuffix(" dauer")
        key = "".join(ch for ch in name if ch.isalnum())
        if not key:
            return None
        for eid in self._ids("valve"):
            if eid.startswith("valve.smart_irrigation_"):
                continue
            vs = self.hass.states.get(eid)
            vname = "".join(ch for ch in (getattr(vs, "name", None) or "").lower() if ch.isalnum())
            if vname == key:
                return eid
        return None

    def _zone_info(self, z: dict) -> dict[str, Any]:
        st = self.hass.states.get(z["zone"])
        a = (st.attributes if st is not None else {}) or {}
        base = z["zone"].removeprefix("sensor.smart_irrigation_")
        mult = self.hass.states.get(f"number.smart_irrigation_{base}_multiplier")
        need = self.hass.states.get(f"binary_sensor.smart_irrigation_{base}_irrigation_needed")
        valve = self.hass.states.get(z["valve"]) if z.get("valve") else None
        run = self._persist.get("run") or {}
        cur = run.get("cur") or {}
        mine = cur.get("zone") == z["zone"]
        queued = [q for q in run.get("queue") or [] if q["zone"] == z["zone"]]
        now = dt_util.utcnow().timestamp()
        week = [[e["t"], round(e["s"] / 60)] for e in self._persist.get("water_log") or [] if e.get("zone") == z["zone"] and e.get("t") and now - e["t"] < 8 * 86400]
        return {
            **z, "name": z.get("cname") or (a.get("friendly_name") or base).removesuffix(" Dauer"),
            "duration": self._zone_secs(z) if z.get("manual") else _num(st), "bucket": a.get("bucket"), "max_bucket": a.get("maximum_bucket"),
            "last": (self._persist.get("zone_last") or {}).get(z["zone"]), "runs": week[-40:],
            "soaking": bool(mine and cur.get("pause")), "cycle": cur.get("cycle") if mine else None,
            "multiplier": _num(mult) if mult is not None else a.get("multiplier"), "multiplier_entity": f"number.smart_irrigation_{base}_multiplier" if mult is not None else None,
            "need": None if need is None else need.state == "on", "state": a.get("state"), "last_calculated": a.get("last_calculated"),
            "throughput": a.get("throughput"), "size": a.get("size"),
            "valve_state": valve.state if valve is not None else None,
            "running_until": dt_util.utc_from_timestamp(cur["until"]).isoformat() if mine else None,
            # Ablauftimer der ganzen Zone (alle Ventile nacheinander) und welches Ventil gerade läuft
            "zone_until": dt_util.utc_from_timestamp(cur["until"] + sum(q["seconds"] for q in queued)).isoformat() if mine else None,
            "running_valve": cur.get("valve") if mine else None,
            "part": cur.get("part") if mine else None, "parts": cur.get("parts") if mine else None,
            "waiting": bool(queued) and not mine,
            "valve_states": {v: (self.hass.states.get(v).state if self.hass.states.get(v) is not None else None) for v in z.get("valves") or []},
        }

    def _rain_soon(self) -> bool:
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        if weather is not None and weather.state in RAINY:
            return True
        now = dt_util.utcnow().timestamp()
        return any(h.get("rain") and now <= (h.get("ts") or 0) <= now + 6 * 3600 for h in getattr(self.haus, "hourly", None) or [])

    async def async_water(self, zone: str | None = None, seconds: float | None = None, by: str | None = None, src: str | None = None) -> str:
        """Gießen starten: eine Zone (Dauer frei oder berechnet) oder alle Zonen mit Bedarf nacheinander – auf Wunsch in Etappen mit Pause zum Einsickern."""
        queue = []
        for z in self.zones():
            if zone and z["zone"] != zone:
                continue
            valves = z.get("valves") or []
            if not valves:
                continue
            calc = self._zone_secs(z)
            secs = float(seconds) if seconds else calc
            if secs <= 0:
                continue
            # Ventile nacheinander, jedes für die volle Zeit; Wasserbilanz erst nach dem letzten zurücksetzen
            reset = (not seconds or abs(secs - calc) < 1) and not z.get("manual")
            cycles = max(1, min(3, int(z.get("cycles") or 1))) if secs >= 360 else 1
            per = max(60, round(secs / cycles))
            for c in range(cycles):
                for i, v in enumerate(valves):
                    queue.append({"zone": z["zone"], "valve": v, "seconds": per, "part": i + 1, "parts": len(valves), "cycle": c + 1, "cycles": cycles,
                                  "reset": reset and i == len(valves) - 1 and c == cycles - 1, "src": src})
                if c < cycles - 1:
                    queue.append({"zone": z["zone"], "valve": None, "pause": True, "seconds": int(z.get("soak") or 20) * 60, "part": 1, "parts": 1,
                                  "cycle": c + 1, "cycles": cycles, "src": src})
        if not queue:
            return "nichts zu gießen"
        run = self._persist.get("run") or {}
        run["queue"] = (run.get("queue") or []) + queue
        self._persist["run"] = run
        def what(q: dict) -> str:
            part = f" ({q['part']}/{q['parts']} {self._name(q['valve'])})" if q.get("parts", 1) > 1 else ""
            cyc = f" · Etappe {q['cycle']}/{q['cycles']}" if q.get("cycles", 1) > 1 else ""
            return f"{self._zone_name(q['zone'])}{part} {q['seconds'] // 60} Min.{cyc}"

        self.log.add("garden", "Bewässerung gestartet", ", ".join(what(q) for q in queue if not q.get("pause"))
                     + (f" · {by}" if by else ""), module="beetwerk")
        # Mäher währenddessen in die Station
        mower = self.mower()
        if mower and (st := self.hass.states.get(mower)) is not None and st.state == "mowing":
            await self._call("lawn_mower", "dock", mower)
        await self._async_water_step()
        self._save()
        return "gestartet"

    async def async_water_stop(self, by: str | None = None) -> None:
        run = self._persist.get("run") or {}
        cur = run.get("cur")
        self._persist["run"] = None
        self._persist["water_report"] = None
        if cur and not cur.get("pause"):
            await self._valve(cur["valve"], False)
            self._water_logged(cur, dt_util.utcnow().timestamp() - cur["start"])
            (self._persist.get("soil0") or {}).pop(cur["zone"], None)
            self.log.add("garden", "Bewässerung gestoppt", (self._name(cur["zone"]).removesuffix(" Dauer")) + (f" · {by}" if by else ""), module="beetwerk")
        self._save()
        self._live_water()

    async def _async_water_step(self, _now=None) -> None:
        """Laufende Zone fertig? Ventil zu, Wasserbilanz zurücksetzen, nächste Zone öffnen."""
        run = self._persist.get("run") or {}
        now = dt_util.utcnow().timestamp()
        cur = run.get("cur")
        if cur and now >= cur["until"] - 1:
            if not cur.get("pause"):
                await self._valve(cur["valve"], False)
                self._water_logged(cur, now - cur["start"])
                if cur.get("part", 1) >= cur.get("parts", 1) and cur.get("cycle", 1) >= cur.get("cycles", 1):
                    self._water_check_end(cur, now)
                if cur.get("reset"):
                    await self._call_data("smart_irrigation", "set_bucket", {"entity_id": cur["zone"]})
                part = f" · Ventil {cur['part']}/{cur['parts']} {self._name(cur['valve'])}" if cur.get("parts", 1) > 1 else ""
                cyc = f" · Etappe {cur['cycle']}/{cur['cycles']}" if cur.get("cycles", 1) > 1 else ""
                self.log.add("garden", f"{self._zone_name(cur['zone'])} gegossen", f"{round((now - cur['start']) / 60)} Min.{part}{cyc}"
                             + (" · Wasserbilanz zurückgesetzt" if cur.get("reset") else ""), module="beetwerk")
            run["cur"] = cur = None
        if not cur and run.get("queue"):
            nxt = run["queue"].pop(0)
            if nxt.get("part", 1) == 1 and nxt.get("cycle", 1) == 1 and not nxt.get("pause"):
                self._water_check_start(nxt)
            if not nxt.get("pause"):
                await self._valve(nxt["valve"], True)
            run["cur"] = {**nxt, "start": now, "until": now + nxt["seconds"]}
            if self._stop_timer:
                self._stop_timer()
            self._stop_timer = async_call_later(self.hass, nxt["seconds"] + 1, self._async_water_step)
        self._persist["run"] = run if (run.get("cur") or run.get("queue")) else None
        if run.get("cur") is None and not run.get("queue"):
            self._persist["run"] = None
            self._water_report_send()
        self._save()
        self._live_water()

    def _live_water(self) -> None:
        """Live-Kachel auf dem iPhone: welche Zone gießt, Zonen-Fortschritt, zählt bis zum Ende herunter."""
        if getattr(self.haus, "live", None) is None:
            return
        run = self._persist.get("run") or {}
        cur = run.get("cur")
        if not cur:
            self.haus.live_end("bw_water")
            return
        end = cur["until"] + sum(q["seconds"] for q in run.get("queue") or [])
        zones = [q for q in run.get("queue") or [] if not q.get("pause") and q.get("part", 1) == 1 and q.get("cycle", 1) == 1]
        msg = "sickert ein" if cur.get("pause") else self._zone_name(cur["zone"])
        if cur.get("cycles", 1) > 1 and not cur.get("pause"):
            msg += f" · Etappe {cur['cycle']}/{cur['cycles']}"
        if zones:
            msg += f" · danach {len(zones)} {'Zone' if len(zones) == 1 else 'Zonen'}"
        self.haus.live("bw_water", "water", "Bewässerung", msg, when=end, critical=msg, icon="mdi:sprinkler-variant", color="#22c55e",
                       url="/hauswerk/beetwerk/garten", phase=f"{cur.get('zone')}|{bool(cur.get('pause'))}")

    # ------------------------------------------------------------ Gießplan
    def _today(self) -> str:
        return dt_util.now().date().isoformat()

    def _set_today(self, status: str, why: str = "") -> None:
        self._persist["water_today"] = {"day": self._today(), "status": status, "why": why}

    def _wind_now(self) -> float | None:
        now = dt_util.utcnow().timestamp()
        hours = [h for h in getattr(self.haus, "hourly", None) or [] if now - 3600 <= (h.get("ts") or 0) <= now + 3600]
        vals = [h.get("wind") for h in hours if h.get("wind") is not None]
        if vals:
            return max(vals)
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        return _num_attr(weather, "wind_speed")

    def _tank(self) -> dict[str, Any] | None:
        eid = self.settings.get("bw_tank")
        st = self.hass.states.get(eid) if eid else None
        if st is None:
            return None
        val = _num(st)
        unit = (st.attributes or {}).get("unit_of_measurement") or ""
        lim = float(self.settings.get("bw_tank_min") or 0)
        return {"entity": eid, "value": val, "unit": unit, "min": lim, "low": val is not None and val < lim}

    def winter(self) -> bool:
        return bool(self.settings.get("bw_water_winter", True) and self._persist.get("water_winter"))

    def _deficit(self, z: dict) -> float | None:
        if z.get("manual"):
            return None
        a = (self.hass.states.get(z["zone"]).attributes or {}) if self.hass.states.get(z["zone"]) is not None else {}
        try:
            b = float(a.get("bucket"))
        except (TypeError, ValueError):
            return None
        return max(0.0, -b)

    async def _async_water_plan(self) -> None:
        """Täglich zur Startzeit: Zonen mit Bedarf gießen – außer Winterpause, ausgesetzt, Frost, Wind (verschieben) oder genug Regen in Sicht."""
        if not self.settings.get("bw_water_auto"):
            return
        local = dt_util.now()
        h, m = (int(x) for x in str(self.settings.get("bw_water_time") or "05:00").split(":")[:2])
        today = local.date().isoformat()
        now = dt_util.utcnow().timestamp()
        wait = self._persist.get("water_wait") or {}
        if wait.get("day") != today:
            wait = {}
        if wait and now < wait.get("until", 0):
            return
        mins = local.hour * 60 + local.minute
        if mins < h * 60 + m or self._persist.get("water_day") == today:
            return
        if mins > h * 60 + m + 120 + 60 * wait.get("n", 0):  # mehr als 2 Std. verpasst (z. B. Neustart): heute auslassen
            self._persist["water_day"] = today
            return

        def skip_all(status: str, why: str) -> None:
            self._persist["water_day"] = today
            self._set_today(status, why)
            self.log.add("garden", "Bewässerung ausgelassen", why, module="beetwerk")
            if status not in ("winter",):
                self._report({}, [("alle Zonen", why)])
            self._save()

        if self.winter():
            return skip_all("winter", "Winterpause")
        if (self._persist.get("skip_until") or "") >= today:
            return skip_all("skip", "Gießplan ausgesetzt")
        if getattr(self.haus, "plan_skipped", None) is not None and self.haus.plan_skipped("bw:water"):
            return skip_all("skip", "heute im Tagesablauf übersprungen")
        temp = self.haus.outside_temp()
        frost = float(self.settings.get("bw_water_frost") if self.settings.get("bw_water_frost") is not None else 3)
        if temp is not None and temp < frost:
            return skip_all("frost", f"zu kalt ({str(round(temp, 1)).replace('.', ',')} °C)")
        limit = float(self.settings.get("bw_water_wind") or 0)
        wind = self._wind_now()
        if limit and wind is not None and wind >= limit:
            n = wait.get("n", 0) + 1
            if n <= 3:
                self._persist["water_wait"] = {"day": today, "until": now + 3600, "n": n}
                self.log.add("garden", "Bewässerung verschoben", f"Wind {round(wind)} km/h (ab {round(limit)}) – neuer Versuch in 1 Std. ({n}/3)", module="beetwerk")
                self._save()
                return
            return skip_all("wind", f"zu windig ({round(wind)} km/h)")
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        if self.settings.get("bw_water_skip", True) and weather is not None and weather.state in RAINY:
            return skip_all("rain", "es regnet")
        self._persist["water_day"] = today
        rain = rain_expected(getattr(self.haus, "hourly", None) or [], now, 24)
        tank = self._tank()
        todo, skipped = [], []
        for z in self.zones():
            if not (z.get("auto") and z.get("valves")):
                continue
            if self._zone_secs(z) <= 0:
                continue
            name = self._zone_name(z["zone"])
            if self.settings.get("bw_water_skip", True) and rain_covers(self._deficit(z), rain):
                skipped.append((name, f"{_de(rain)} mm Regen erwartet"))
                continue
            if z.get("tank") and tank and tank["low"]:
                skipped.append((name, "Zisterne leer"))
                continue
            todo.append(z)
        for name, why in skipped:
            self.log.add("garden", f"{name}: nicht gegossen", why, module="beetwerk")
        if not todo:
            if skipped:
                self._set_today("rain" if all("Regen" in w for _n, w in skipped) else "skip", skipped[0][1])
                self.log.add("garden", "Bewässerung ausgelassen", ", ".join(f"{n}: {w}" for n, w in skipped), module="beetwerk")
                self._report({}, skipped)
            else:
                self._set_today("none", "kein Bedarf")
                self.log.add("garden", "Heute kein Gießen nötig", "Wasserbilanz aller Zonen im Plus", module="beetwerk")
            self._save()
            return
        self._set_today("done", "")
        self._persist["water_report"] = {"day": today, "done": {}, "skip": skipped}
        for z in todo:
            await self.async_water(z["zone"], by="Gießplan", src="plan")

    async def _async_water_heat(self) -> None:
        """Hitze: abends eine kurze zweite Runde für alle Zonen im Gießplan (heißester Wert heute ab der Grenze, kein Regen in Sicht)."""
        if not (self.settings.get("bw_water_auto") and self.settings.get("bw_water_heat")) or self.winter():
            return
        local = dt_util.now()
        today = local.date().isoformat()
        if self._persist.get("water_heat_day") == today or (self._persist.get("skip_until") or "") >= today:
            return
        h, m = (int(x) for x in str(self.settings.get("bw_water_heat_time") or "19:00").split(":")[:2])
        mins = local.hour * 60 + local.minute
        if mins < h * 60 + m:
            return
        self._persist["water_heat_day"] = today
        if mins > h * 60 + m + 120:
            return
        temps = [h_.get("temp") for h_ in getattr(self.haus, "hourly", None) or []
                 if h_.get("temp") is not None and dt_util.as_local(dt_util.utc_from_timestamp(h_["ts"])).date().isoformat() == today]
        cur = self.haus.outside_temp()
        hi = max([t for t in temps + [cur] if t is not None], default=None)
        if hi is None or hi < float(self.settings.get("bw_water_heat_temp") or 30):
            return
        if rain_expected(getattr(self.haus, "hourly", None) or [], dt_util.utcnow().timestamp(), 6) >= 2:
            return
        secs = int(self.settings.get("bw_water_heat_min") or 5) * 60
        tank = self._tank()
        zones = [z for z in self.zones() if z.get("auto") and z.get("valves") and not (z.get("tank") and tank and tank["low"])]
        if not zones:
            return
        self.log.add("garden", "Hitze-Runde", f"heute bis {str(round(hi)).replace('.', ',')} °C – je Zone {secs // 60} Min.", module="beetwerk")
        for z in zones:
            await self.async_water(z["zone"], seconds=secs, by="Hitze-Runde")
        self._save()

    async def async_skip(self, days: int, by: str | None = None) -> None:
        """Gießplan aussetzen: heute (1) oder mehrere Tage; 0 = wieder gießen."""
        if days <= 0:
            self._persist["skip_until"] = None
            self.log.add("garden", "Gießplan läuft wieder", by or "", module="beetwerk")
        else:
            until = (dt_util.now().date() + timedelta(days=days - 1)).isoformat()
            self._persist["skip_until"] = until
            self.log.add("garden", "Gießplan ausgesetzt", f"bis einschließlich {until[8:10]}.{until[5:7]}." + (f" · {by}" if by else ""), module="beetwerk")
        self._save()

    def _report(self, done: dict, skipped: list) -> None:
        """Meldung nach dem Gießen: was gegossen wurde (Min., Liter), was ausgelassen und warum."""
        parts = []
        if done:
            parts.append("Gegossen: " + ", ".join(f"{n} {d['min']} Min." + (f" ({round(d['l'])} l)" if d.get("l") else "") for n, d in done.items()))
        if skipped:
            parts.append(("Ausgelassen: " if done else "Nicht gegossen: ") + ", ".join(f"{n} – {w}" for n, w in skipped))
        if not parts:
            return
        self.haus.clear("bw_water_report")
        self.haus.notify("bw_water_report", "irrigation", "Bewässerung" if done else "Heute nicht gegossen", " · ".join(parts), actions=[{"title": "Gesehen", "do": "ack"}])

    def _water_report_send(self) -> None:
        rep = self._persist.get("water_report")
        if not rep:
            return
        self._persist["water_report"] = None
        self._report(rep.get("done") or {}, [tuple(x) for x in rep.get("skip") or []])

    # ------------------------------------------------------------ Saison, Ventil-Wächter, Leck, Zisterne
    def _water_season(self) -> None:
        """Winterpause der Bewässerung: Nov.–Feb. bzw. ab dem ersten Frost im Oktober; endet mit dem Vegetationsbeginn (spätestens im April)."""
        if not self.settings.get("bw_water_winter", True):
            return
        local = dt_util.now()
        m = local.month
        on = bool(self._persist.get("water_winter"))
        if on:
            reached = (self._gts or {}).get("reached")
            if 4 <= m <= 9 or (m == 3 and reached):
                self._persist["water_winter"] = False
                self._persist.pop("water_drain", None)
                self.log.add("garden", "Bewässerung: Saison beginnt", "Winterpause beendet", module="beetwerk")
                if self.settings.get("bw_water_auto"):
                    self.haus.notify("bw_water_season", "irrigation", "Bewässerung startet wieder",
                                     "Vegetationsbeginn – Außenhahn öffnen und Leitung prüfen; der Gießplan läuft ab morgen.", actions=[{"title": "Gesehen", "do": "ack"}])
                self._save()
            return
        temp = self.haus.outside_temp()
        low = getattr(self.haus, "frost_low", None)
        frost = (temp is not None and temp < 0) or (low is not None and low < 0)
        if m in (11, 12, 1, 2) or (m == 10 and frost):
            self._persist["water_winter"] = True
            self._persist["water_drain"] = dt_util.utcnow().isoformat()
            self.log.add("garden", "Bewässerung: Winterpause", "Gießplan ruht bis zum Vegetationsbeginn", module="beetwerk")
            self.haus.notify("bw_water_season", "irrigation", "Bewässerung in Winterpause",
                             ("Frost in Sicht – " if frost else "") + "Gartenleitung entleeren und Außenhahn abstellen, bevor sie einfriert.", actions=[{"title": "Gesehen", "do": "ack"}])
            self._save()

    def _valve_open(self, eid: str) -> bool:
        st = self.hass.states.get(eid)
        return st is not None and st.state in ("open", "opening", "on")

    async def _water_guard(self) -> None:
        """Ventil-Wächter: bleibt ein Ventil länger offen als geplant (+5 Min.) bzw. ohne Plan länger als erlaubt, schließen und melden."""
        if not self.settings.get("bw_valve_guard", True):
            return
        now = dt_util.utcnow().timestamp()
        run = self._persist.get("run") or {}
        cur = run.get("cur") or {}
        valves = {v for z in self.zones() for v in z.get("valves") or []}
        if self.settings.get("bw_valve"):
            valves.add(self.settings["bw_valve"])
        opened = self._persist.setdefault("valve_open", {})
        limit = int(self.settings.get("bw_valve_max") or 60) * 60
        for v in valves:
            if not self._valve_open(v):
                opened.pop(v, None)
                continue
            since = opened.setdefault(v, now)
            ours = cur.get("valve") == v and not cur.get("pause")
            if ours and now <= cur.get("until", 0) + 300:
                continue
            if not ours and now - since <= limit:
                continue
            await self._valve(v, False)
            mins = round((now - since) / 60)
            why = "länger als geplant" if ours else f"länger als {limit // 60} Min."
            self.log.add("garden", f"Ventil geschlossen: {self._name(v)}", f"war {mins} Min. offen ({why})", module="beetwerk")
            self.haus.notify(f"bw_valve_{v}", "irrigation_alarm", "Ventil zu lange offen", f"{self._name(v)} war {mins} Min. offen ({why}) – Beetwerk hat es geschlossen.")
            opened[v] = now  # erst nach erneutem Ablauf wieder melden

    def _flow_lpm(self) -> float | None:
        eid = self.settings.get("bw_flow")
        st = self.hass.states.get(eid) if eid else None
        val = _num(st)
        if val is None:
            return None
        unit = str((st.attributes or {}).get("unit_of_measurement") or "").lower().replace(" ", "")
        if unit in ("m³/h", "m3/h"):
            return val * 1000 / 60
        if unit in ("l/h",):
            return val / 60
        if unit in ("l/s",):
            return val * 60
        return val

    def _leak_check(self) -> None:
        """Leck: Durchfluss, obwohl kein Ventil offen ist – 5 Min. lang."""
        flow = self._flow_lpm()
        now = dt_util.utcnow().timestamp()
        valves = {v for z in self.zones() for v in z.get("valves") or []}
        if self.settings.get("bw_valve"):
            valves.add(self.settings["bw_valve"])
        busy = any(self._valve_open(v) for v in valves) or bool(((self._persist.get("run") or {}).get("cur") or {}).get("valve"))
        if flow is None or busy or flow < float(self.settings.get("bw_leak_lpm") or 0.5):
            if self._persist.pop("leak_since", None) is not None:
                self.haus.clear("bw_leak")
            self._persist.pop("leak", None)
            return
        since = self._persist.setdefault("leak_since", now)
        if now - since >= 300:
            self._persist["leak"] = {"lpm": round(flow, 1), "since": dt_util.utc_from_timestamp(since).isoformat()}
            self.haus.notify("bw_leak", "irrigation_alarm", "Wasser fließt – kein Ventil offen",
                             f"{str(round(flow, 1)).replace('.', ',')} l/min seit {round((now - since) / 60)} Min. – Leck, Schlauch oder Hahn offen?")

    def _tank_check(self) -> None:
        t = self._tank()
        if t and t["low"]:
            self.haus.notify("bw_tank", "irrigation", "Zisterne fast leer",
                             f"{str(t['value']).replace('.', ',')} {t['unit']} – Zonen aus der Zisterne werden beim Gießen ausgelassen.", actions=[{"title": "Gesehen", "do": "ack"}])
        else:
            self.haus.clear("bw_tank")

    def water_plan(self) -> list[dict[str, Any]]:
        today = self._today()
        td = self._persist.get("water_today") or {}
        st = td.get("status") if td.get("day") == today else None
        if st is None and self.settings.get("bw_water_auto") and self._persist.get("water_day") == today:
            st = "done"
        return water_week(getattr(self.haus, "daily", None) or [], today, auto=bool(self.settings.get("bw_water_auto")), winter=self.winter(),
                          skip_until=self._persist.get("skip_until"), frost=float(self.settings.get("bw_water_frost") if self.settings.get("bw_water_frost") is not None else 3),
                          heat=float(self.settings.get("bw_water_heat_temp") or 30) if self.settings.get("bw_water_heat") else None,
                          today_status=st, rain_skip=self.settings.get("bw_water_skip", True) is not False)

    async def _valve(self, entity_id: str, on: bool) -> None:
        domain = entity_id.split(".")[0]
        if domain == "valve":
            await self._call("valve", "open_valve" if on else "close_valve", entity_id)
        else:
            await self._call("homeassistant", "turn_on" if on else "turn_off", entity_id)

    async def _call_data(self, domain: str, service: str, data: dict) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=False, context=self.haus.own_context("Beetwerk"))
        except Exception as err:  # noqa: BLE001 - Dienst nicht verfügbar
            self.log.add("garden", f"{domain}.{service} fehlgeschlagen", str(err), module="beetwerk")

    def automations(self) -> list[dict[str, Any]]:
        """Bestehende Bewässerungs-Automationen (zum Abschalten, wenn Beetwerk gießt)."""
        out = []
        for eid in self._ids("automation"):
            st = self.hass.states.get(eid)
            hay = f"{eid} {getattr(st, 'name', '') or ''}".lower()
            if any(w in hay for w in ("bewässer", "bewasser", "beregn", "irrigation", "gießen", "giessen", "sprinkler")):
                out.append({"id": eid, "name": getattr(st, "name", None) or eid, "on": st.state == "on" if st is not None else False})
        return out

    def _water_until(self) -> str | None:
        """Ablauftimer der ganzen Bewässerung: Ende der laufenden plus aller wartenden Ventile."""
        run = self._persist.get("run") or {}
        cur = run.get("cur")
        if not cur and not run.get("queue"):
            return None
        end = (cur["until"] if cur else dt_util.utcnow().timestamp()) + sum(q["seconds"] for q in run.get("queue") or [])
        return dt_util.utc_from_timestamp(end).isoformat()

    def next_water(self) -> str | None:
        if not self.settings.get("bw_water_auto") or self.winter():
            return None
        local = dt_util.now()
        h, m = (int(x) for x in str(self.settings.get("bw_water_time") or "05:00").split(":")[:2])
        at = local.replace(hour=h, minute=m, second=0, microsecond=0)
        if self._persist.get("water_day") == local.date().isoformat() or at <= local:
            at += timedelta(days=1)
        return at.isoformat()

    # ------------------------------------------------------------ Für das Panel
    def status(self) -> dict[str, Any]:
        ent = self.entities()
        mower = ent.get("mower")
        st = self.hass.states.get(mower) if mower else None
        now = dt_util.utcnow().timestamp()
        paused = self._persist.get("paused")
        return {
            "entities": ent,
            "configured": bool(mower or ent.get("valve") or self.zones()),
            "reasons": [{"k": r, "text": PAUSE_TEXT[r]} for r in self._persist.get("reasons") or []],
            "paused": {**paused, "at": dt_util.utc_from_timestamp(paused["at"]).isoformat()} if paused else None,
            "error": self.error_text(ent, st.state if st is not None else None),
            "watering": self._watering(ent),
            "water_end": dt_util.utc_from_timestamp(self._water_end).isoformat() if self._water_end and now - self._water_end < 86400 else None,
            "zones": [self._zone_info(z) for z in self.zones()],
            "water_stats": self.water_stats(),
            "gts": self.gts(),
            "queue": len(((self._persist.get("run") or {}).get("queue")) or []),
            "water_until": self._water_until(),
            "next_water": self.next_water(),
            "water_plan": self.water_plan(),
            "water_winter": self.winter(),
            "skip_until": self._persist.get("skip_until") if (self._persist.get("skip_until") or "") >= self._today() else None,
            "water_today": (self._persist.get("water_today") or {}) if (self._persist.get("water_today") or {}).get("day") == self._today() else None,
            "tank": self._tank(),
            "flow": self._flow_lpm(),
            "leak": self._persist.get("leak"),
            "rain24": rain_expected(getattr(self.haus, "hourly", None) or [], dt_util.utcnow().timestamp(), 24),
            "automations": self.automations(),
            "guard": {"sensors": self.guard_sensors(), "camera": self.camera(),
                      "seen": dt_util.utc_from_timestamp(self._persist["guard_at"]).isoformat() if self._persist.get("guard_at") and now - self._persist["guard_at"] < 86400 else None,
                      "by": self._persist.get("guard_by")},
            "busy_until": dt_util.utc_from_timestamp(self._persist["busy_until"]).isoformat() if (self._persist.get("busy_until") or 0) > now else None,
            "night": self.is_night(),
            "sun": self._sun_times(),
            "wear": {k: v for k, v in self.wear(ent).items() if v},
            "stats": self.stats(),
            "timers": self.timers(ent),
            "next_start": self._next_start(ent),
            "since": dt_util.utc_from_timestamp(self._persist["last_state_at"]).isoformat() if self._persist.get("last_state_at") else None,
            "plan": self._plan if self.settings.get("bw_plan") else None,
        }

    def _sun_times(self) -> dict[str, str | None]:
        _state, setting, rising = self._sun()
        return {"set": setting.isoformat() if setting else None, "rise": rising.isoformat() if rising else None}

    def _next_start(self, ent: dict) -> str | None:
        st = self.hass.states.get(ent["next_start"]) if ent.get("next_start") else None
        if st is None or st.state in BAD:
            return None
        ts = dt_util.parse_datetime(str(st.state))
        return ts.isoformat() if ts else None
