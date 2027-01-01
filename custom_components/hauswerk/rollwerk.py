"""Hauswerk-Modul Rollwerk: Rollläden nach dem Vorbild der „Cover Control Automation“ (CCA).

Einstellungen stehen in **Profilen** (wie eine CCA-Instanz): Funktionen, Positionen, Zeitsteuerung,
Helligkeit, Sonnenhöhe, Lüften, Beschattung, Bewohner, manuelle Übersteuerung, Verzögerung, Erzwingen und
Verhalten. Jeder Rollladen nutzt ein Profil und hat eigene Fensterkontakte (offen/gekippt).

Rollwerk fährt nur bei einem Wechsel (Öffnen, Schließen, Beschattung an/aus, Lüften, Sturm …). Verstellt
jemand einen Rollladen von Hand, gilt das als manuelle Übersteuerung: je nach Profil bleibt er so, bis sie
zurückgesetzt wird, oder der nächste automatische Wechsel übernimmt wieder.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
import asyncio
import logging
import re
import random
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from . import geraet
from .const import DOMAIN, MODULE_HEATING, MODULE_SECURITY, SHUTTER_STORAGE_KEY, WINDOW_OPEN_STATES
from .core import Haus, async_calendar_events, parse_when
from .log import Protokoll, log_settings
from .rwcal import REF_RUN_CHOICES, cal_due, parse_master, run_estimate, run_stats, MAX_RUNS
from .logic import FACADES, _in_azimuth, parse_hm, predict_open_close, shade_conditions, shade_wanted

_LOGGER = logging.getLogger(__name__)

# Garagentore von Hand: Antriebe wie Aqara reagieren oft spät und schlucken ein schnelles Umschalten
GATE_STOP_WAIT = 1.5   # s – nach „Stopp“ warten, bevor die Gegenrichtung kommt
GATE_CHECK_S = 6.0     # s – so lange auf eine Reaktion warten, sonst den Befehl einmal wiederholen

BAD = {"unavailable", "unknown", None}
STARTUP_GRACE = 180  # Sekunden nach dem Start: Wartezeiten gelten noch nicht, es wird nur der Stand übernommen
DAY_KEYS = ("opened_on", "closed_on", "stage1_on", "shaded_on", "shade_ended_on", "auto_opened_on", "auto_closed_on", "shading", "day", "manual_at", "manual_pos")
STORM_RELEASE = 15 * 60  # Sekunden unter 80 % der Sturmgrenze, bis der Sturmschutz endet

# Einstellungen für alle Rollläden (rw_…)
RW_DEFAULTS: dict[str, Any] = {
    "rw_covers": [],          # Rollläden, die Rollwerk fährt
    "rw_gates": [],           # Garagentore/Tore: nur anzeigen und von Hand bedienen – nie automatisch
    "rw_storm": True,         # Sturmschutz: hochfahren ab Sturmgrenze (Hauswerk › Wetter)
    "rw_wind_entity": None,   # Böen-Sensor (leer = Wetterdienst)
    "rw_recovery": "outage",  # nach Neustart nachholen: never | outage (nur verpasste Wechsel) | always
    "rw_cal_auto": "off",     # automatisch kalibrieren: off | away (wenn niemand zu Hause, 10–17 Uhr) | time (zur Uhrzeit)
    "rw_cal_time": "11:00",   # Uhrzeit bei rw_cal_auto = time
    "rw_cal_days": 7,         # fällig nach so vielen Tagen ohne Endlage
    "rw_cal_runs": 20,        # … oder nach so vielen Teilfahrten seit der Endlage (0 = nicht zählen)
    # Szenen für heute: [{"id", "name", "icon", "covers": [...], "pos": 0, "until": "10:00"}] – halten die Rollläden in einer
    # Stellung bis zur Uhrzeit (liegt sie schon hinter uns: morgen), danach übernimmt wieder der Plan
    "rw_scenes": [],
    "rw_heat_protect": False,  # Hitzeschutz: an heißen Tagen vor der Sonne beschatten (Raumklima-Empfehlung aus Heizwerk)
    "rw_learn": True,         # aus Handkorrekturen lernen: Zeiten vorschlagen (übernommen wird nur auf Knopfdruck)
}
RW_KEYS = frozenset(RW_DEFAULTS)

# Profil: (Standardwert, Art). Arten: bool, num, time, text, entity, list, choice
PROFILE_SPEC: dict[str, tuple[Any, str]] = {
    "name": ("Standard", "text"),
    # Funktionen (auto_options) und Verknüpfung Helligkeit/Sonne
    "features": (["up", "down", "time", "ventilate"], "list"),  # up, down, time, brightness, sun, ventilate, shading
    "time_mode": ("times", "choice"),                       # times | calendar
    "bs_operator": ("or", "choice"),                        # or | and
    "behavior": ([], "list"),                               # Verhalten (individual_config)
    # Positionen
    "pos_open": (100, "num"),
    "pos_close": (0, "num"),
    "pos_ventilate": (30, "num"),
    "pos_lockout": (None, "num"),                           # Fenster ganz offen (leer = nicht herunterfahren)
    "pos_shading": (25, "num"),
    "pos_shading_alt": (None, "num"),
    "shading_alt_entity": (None, "entity"),                 # an = andere Beschattungs-Stellung
    "tolerance": (0, "num"),
    "drive_time": (90, "num"),                              # Sekunden Fahrzeit (eigene Fahrten ≠ von Hand)
    # Zeitsteuerung (früh/spät, Werktag/frei)
    "up_early": ("06:00", "time"), "up_early_we": ("07:00", "time"),
    "up_late": ("08:00", "time"), "up_late_we": ("08:00", "time"),
    "down_early": ("16:00", "time"), "down_early_we": ("16:00", "time"),
    "down_late": ("22:00", "time"), "down_late_we": ("22:00", "time"),
    "workday_tomorrow": (None, "entity"),
    # Abends in zwei Stufen: Stufe 1 (halb) bei Sonnenrichtung/-höhe/Uhrzeit, Stufe 2 (ganz zu) zur spätesten Zeit
    "close_stage1": (False, "bool"),
    "stage1_trigger": ("azimuth", "choice"),   # azimuth | elevation | time
    "stage1_azimuth": (250, "num"),
    "stage1_elevation": (10, "num"),
    "stage1_time": ("18:00", "time"),
    "pos_stage1": (50, "num"),
    "close_stage2": (True, "bool"),                   # Arbeitstag morgen (nur fürs Schließen)
    "calendar": (None, "entity"),
    "cal_open": ("Rollladen auf", "text"),
    "cal_close": ("Rollladen zu", "text"),
    # Helligkeit
    "brightness_sensor": (None, "entity"),
    "brightness_up": (0, "num"), "brightness_down": (0, "num"), "brightness_hyst": (0, "num"),
    "brightness_duration": (30, "num"),                     # Sekunden
    # Sonnenhöhe
    "sun_up": (0, "num"), "sun_down": (0, "num"), "sun_duration": (30, "num"),
    # Lüften
    "vent_options": ([], "list"),
    "lockout_tilted": ([], "list"),                         # lockout_tilted_closing/_shading_start/_shading_end
    # Beschattung
    "shade_start_and": (["azimuth", "elevation", "brightness", "temp1", "temp2"], "list"),
    "shade_start_or": ([], "list"),
    "shade_end_and": ([], "list"),
    "shade_end_or": (["azimuth", "elevation", "brightness", "temp1", "temp2"], "list"),
    "azimuth_start": (95, "num"), "azimuth_end": (265, "num"),
    "elevation_min": (25, "num"), "elevation_max": (90, "num"),
    "shade_brightness_sensor": (None, "entity"),
    "shade_bright_start": (35000, "num"), "shade_bright_end": (25000, "num"),
    "temp1_sensor": (None, "entity"), "temp1_min": (18, "num"), "temp1_hyst": (0.2, "num"),
    "temp2_sensor": (None, "entity"), "temp2_min": (18, "num"), "temp2_hyst": (0.2, "num"),
    "forecast_entity": (None, "entity"), "forecast_temp": (None, "num"),
    "weather_conditions": ([], "list"),
    "shade_custom": (None, "entity"),
    "shade_wait_start": (300, "num"), "shade_wait_end": (300, "num"),
    "shade_end_immediate": (False, "bool"),
    # Bewohner
    "resident_sensor": (None, "entity"),
    "resident_config": ([], "list"),   # opening, closing, allow_shading, allow_opening, allow_ventilation
    # Anwesenheit und Urlaub kommen aus Hauswerk › Anwesenheit / Urlaub
    "away_mode": ("normal", "choice"),  # normal | closed (tagsüber zu) | shade (tagsüber Beschattungsstellung)
    "vacation_random": (0, "num"),      # Urlaub: Öffnen/Schließen zufällig bis zu X Minuten später
    "window_dir": (None, "num"),        # Himmelsrichtung des Fensters (Kompass), daraus Richtung von/bis
    # Manuelle Übersteuerung
    "manual_block": ([], "list"),      # opening, closing, ventilation, shading
    "manual_reset": ([], "list"),      # fixed, timeout, in_position
    "manual_recover": (False, "bool"),
    "reset_time": ("00:01", "time"), "reset_timeout": (5, "num"), "reset_position": (100, "num"),
    # Verzögerung (Sekunden)
    "delay_fix": (0, "num"), "delay_random": (5, "num"),
    # Erzwingen
    "force_pause": (None, "entity"), "force_up": (None, "entity"), "force_down": (None, "entity"),
    "force_ventilate": (None, "entity"), "force_shading": (None, "entity"),
}
PROFILE_DEFAULTS = {k: (list(v) if isinstance(v, list) else v) for k, (v, _kind) in PROFILE_SPEC.items()}
# Für das Protokoll: was im Profil geändert wurde (Bezeichnung, Einheit)
PROFILE_LABELS: dict[str, tuple[str, str]] = {
    "name": ("Name", ""), "features": ("Funktionen", ""), "time_mode": ("Zeiten aus", ""),
    "pos_open": ("Offen", " %"), "pos_close": ("Geschlossen", " %"), "pos_ventilate": ("Lüften", " %"),
    "pos_lockout": ("Tür offen höchstens", " %"), "pos_shading": ("Beschattung", " %"), "pos_shading_alt": ("Beschattung anders", " %"),
    "up_early": ("Öffnen frühestens", ""), "up_late": ("Öffnen spätestens", ""), "up_early_we": ("Öffnen frühestens (frei)", ""),
    "up_late_we": ("Öffnen spätestens (frei)", ""), "down_early": ("Schließen frühestens", ""), "down_late": ("Schließen spätestens", ""),
    "down_early_we": ("Schließen frühestens (frei)", ""), "down_late_we": ("Schließen spätestens (frei)", ""),
    "close_stage1": ("Zwei Stufen", ""), "stage1_trigger": ("Stufe 1 nach", ""), "stage1_azimuth": ("Stufe 1 ab Richtung", "°"),
    "stage1_elevation": ("Stufe 1 unter Sonnenhöhe", "°"), "stage1_time": ("Stufe 1 um", ""), "pos_stage1": ("Stufe 1", " %"),
    "close_stage2": ("Stufe 2", ""), "sun_up": ("Öffnen ab Sonnenhöhe", "°"), "sun_down": ("Schließen ab Sonnenhöhe", "°"),
    "window_dir": ("Fensterrichtung", "°"), "azimuth_start": ("Sonne von", "°"), "azimuth_end": ("Sonne bis", "°"),
    "elevation_min": ("Sonnenhöhe mind.", "°"), "elevation_max": ("Sonnenhöhe höchstens", "°"), "temp2_min": ("Beschatten ab außen", " °C"),
    "temp1_min": ("Beschatten ab innen", " °C"), "shade_wait_start": ("Warten vor Beschattung", " s"), "shade_wait_end": ("Warten vor Ende", " s"),
    "away_mode": ("Niemand zu Hause", ""), "vacation_random": ("Urlaub verschieben", " Min."), "manual_block": ("Hand-Stellung bleibt bei", ""),
    "resident_sensor": ("Schlaf-Schalter", ""), "delay_random": ("Verzögerung zufällig", " s"),
    "bs_operator": ("Helligkeit/Sonne verknüpft mit", ""), "behavior": ("Verhalten", ""), "shading_alt_entity": ("Schalter andere Beschattung", ""),
    "tolerance": ("Toleranz", " %"), "drive_time": ("Fahrzeit", " s"), "workday_tomorrow": ("Arbeitstag-Sensor", ""),
    "calendar": ("Kalender", ""), "cal_open": ("Kalender-Termin öffnen", ""), "cal_close": ("Kalender-Termin schließen", ""),
    "brightness_sensor": ("Helligkeitssensor", ""), "brightness_up": ("Öffnen ab Helligkeit", " lx"), "brightness_down": ("Schließen unter Helligkeit", " lx"),
    "brightness_hyst": ("Helligkeit Abstand", " lx"), "brightness_duration": ("Helligkeit Dauer", " s"), "sun_duration": ("Sonnenhöhe Dauer", " s"),
    "vent_options": ("Lüften", ""), "lockout_tilted": ("Aussperrschutz gekippt", ""),
    "shade_start_and": ("Beschattung beginnt (alle)", ""), "shade_start_or": ("Beschattung beginnt (eins)", ""),
    "shade_end_and": ("Beschattung endet (alle)", ""), "shade_end_or": ("Beschattung endet (eins)", ""),
    "shade_brightness_sensor": ("Beschattung Helligkeitssensor", ""), "shade_bright_start": ("Beschatten ab Helligkeit", " lx"),
    "shade_bright_end": ("Beschattung endet unter", " lx"), "temp1_sensor": ("Temperatur innen", ""), "temp1_hyst": ("Temp. innen Abstand", " °C"),
    "temp2_sensor": ("Temperatur außen", ""), "temp2_hyst": ("Temp. außen Abstand", " °C"), "forecast_entity": ("Wettervorhersage", ""),
    "forecast_temp": ("Beschatten ab Vorhersage", " °C"), "weather_conditions": ("Wetterlage", ""), "shade_custom": ("Eigene Bedingung", ""),
    "shade_end_immediate": ("Beschattung sofort beenden", ""), "resident_config": ("Bewohner", ""), "manual_reset": ("Zurücksetzen", ""),
    "manual_recover": ("Nach Hand-Stellung nachholen", ""), "reset_time": ("Zurücksetzen um", ""), "reset_timeout": ("Zurücksetzen nach", " Std."),
    "reset_position": ("Zurücksetzen in Stellung", " %"), "delay_fix": ("Verzögerung fest", " s"),
    "force_pause": ("Pause-Schalter", ""), "force_up": ("Öffnen erzwingen", ""), "force_down": ("Schließen erzwingen", ""),
    "force_ventilate": ("Lüften erzwingen", ""), "force_shading": ("Beschattung erzwingen", ""),
}
# Einträge in Listen-Einstellungen (Kurzform fürs Protokoll)
LIST_ITEM_LABEL: dict[str, str] = {
    "up": "Morgens öffnen", "down": "Abends schließen", "time": "Zeitsteuerung", "brightness": "Helligkeit", "sun": "Sonnenhöhe",
    "ventilate": "Lüften", "shading": "Beschattung",
    "azimuth": "Richtung", "elevation": "Sonnenhöhe", "temp1": "Temp. innen", "temp2": "Temp. außen", "forecast_temp": "Vorhersage",
    "forecast_weather": "Wetterlage", "custom": "Eigene",
    "sunny": "Sonnig", "partlycloudy": "Teils bewölkt", "cloudy": "Bewölkt", "fog": "Nebel", "rainy": "Regen", "windy": "Windig", "exceptional": "Extrem",
    "ventilation_start_no_delay": "ohne Verzögerung beim Kippen", "ventilation_if_lower_enabled": "auch herunter auf Lüftungsstellung",
    "ventilation_after_shading_end": "nach Beschattung auf Lüftungsstellung", "shading_over_ventilation": "Beschattung vor Lüften",
    "vent_full": "beim Lüften ganz öffnen",
    "lockout_tilted_closing": "beim Schließen", "lockout_tilted_shading_start": "bei Beschattungsbeginn", "lockout_tilted_shading_end": "bei Beschattungsende",
    "closing": "Schließen", "opening": "Öffnen", "allow_shading": "Beschattung im Schlaf", "allow_opening": "Öffnen im Schlaf", "ventilation": "Lüften",
    "fixed": "feste Uhrzeit", "timeout": "nach einiger Zeit", "in_position": "in Stellung",
    "prevent_higher_position_closing": "abends nicht höher fahren", "prevent_lowering_when_closing_if_shaded": "abends in Beschattungsstellung bleiben",
    "prevent_shading_end_if_closed": "Beschattung nicht beenden, wenn zu", "prevent_opening_after_shading_end": "nach Beschattung nicht öffnen",
    "prevent_opening_after_ventilation_end": "nach Lüften nicht öffnen", "prevent_opening_multiple_times": "nur einmal am Tag öffnen",
    "prevent_closing_multiple_times": "nur einmal am Tag schließen", "prevent_shading_multiple_times": "nur einmal am Tag beschatten",
}
CHOICE_LABEL = {"azimuth": "Sonnenrichtung", "elevation": "Sonnenhöhe", "time": "Uhrzeit", "times": "Uhrzeiten", "calendar": "Kalender",
                "normal": "wie immer", "closed": "tagsüber zu", "shade": "beschattet", "or": "oder", "and": "und"}


def _fmt_value(value: Any, unit: str) -> str:
    if value is None or value == "" or value == []:
        return "–"
    if isinstance(value, bool):
        return "an" if value else "aus"
    if isinstance(value, list):
        return f"{len(value)} gewählt"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, str):
        return CHOICE_LABEL.get(value, value)
    return f"{value:g}{unit}" if isinstance(value, float) else f"{value}{unit}"


def list_changes(label: str, old: Any, new: Any) -> str:
    """„Funktionen: + Beschattung, − Lüften“ statt nur der Anzahl."""
    a, b = list(old or []), list(new or [])
    added = [LIST_ITEM_LABEL.get(x, str(x)) for x in b if x not in a]
    removed = [LIST_ITEM_LABEL.get(x, str(x)) for x in a if x not in b]
    parts = [f"+ {x}" for x in added] + [f"− {x}" for x in removed]
    return f"{label}: {', '.join(parts) if parts else 'Reihenfolge'}"


def profile_changes(old: dict, new: dict, name: Callable[[str], str] | None = None) -> str:
    """Kurzer Text, was sich geändert hat: „Beschatten ab außen 22 → 24 °C, Funktionen: − Lüften“."""
    parts = []
    for key, (_default, kind) in PROFILE_SPEC.items():
        a, b = old.get(key, PROFILE_DEFAULTS.get(key)), new.get(key, PROFILE_DEFAULTS.get(key))
        if a == b or (isinstance(a, (int, float)) and isinstance(b, (int, float)) and float(a) == float(b)):
            continue
        label, unit = PROFILE_LABELS.get(key, (key, ""))
        if kind == "list" or isinstance(a, list) or isinstance(b, list):
            parts.append(list_changes(label, a, b))
        elif kind == "entity" and name:
            parts.append(f"{label} {name(a) if a else '–'} → {name(b) if b else '–'}")
        else:
            parts.append(f"{label} {_fmt_value(a, unit)} → {_fmt_value(b, unit)}")
    return ", ".join(parts[:8]) + (f" (+{len(parts) - 8} weitere)" if len(parts) > 8 else "")


_float = geraet.num  # gemeinsamer Zahl-Umwandler (geraet.py)


def _hm(value: Any, default: str) -> int:
    try:
        return parse_hm(value or default)
    except (TypeError, ValueError):
        return parse_hm(default)


class Rollwerk:
    """Modul Rollwerk: Profile, Rollladen-Zuordnung und Steuerung."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, SHUTTER_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(RW_DEFAULTS)
        self.profiles: dict[str, dict[str, Any]] = {}
        # je Rollladen: profile, contact_open, contact_tilted, auto, storm
        self.covers: dict[str, dict[str, Any]] = {}
        self._rt: dict[str, dict[str, Any]] = {}
        self._persist: dict[str, Any] = {}   # zuletzt gesendet je Rollladen, letzter Lauf (für „nachholen“)
        self._storm = False
        self._hail = False
        self._storm_low_since: float | None = None
        self._gust: float | None = None
        self._fc: dict[str, dict[str, Any]] = {}
        self._fc_at = 0.0
        self._cal: dict[str, list[dict[str, Any]]] = {}
        self._cal_at = 0.0
        self._started_at = 0.0
        self._track_cache: tuple | None = None
        self._seed: set[str] = set()
        self._tl_cache: dict = {}
        self._unsubs: list[Callable[[], None]] = []
        self._state_unsub: Callable[[], None] | None = None
        self._pending: Callable[[], None] | None = None
        self._subscribers: set[Callable[[dict], None]] = set()
        self._cover_unsub: Callable[[], None] | None = None
        self._moving: dict[str, tuple[float, float | None, str]] = {}   # Rollladen → (Beginn, Stellung, Richtung)
        self._calhm: dict[str, dict[str, Any]] = {}                      # gelesene Aktor-Werte je Rollladen

    # ------------------------------------------------------------ Speicher
    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        old = dict(stored.get("settings") or {})
        self.settings.update({k: v for k, v in old.items() if k in RW_KEYS})
        self.covers = stored.get("covers") or {}
        self.profiles = stored.get("profiles") or {}
        self._persist = stored.get("persist") or {}
        # Tagesstand (heute schon geöffnet/geschlossen, Stufe 1 …) über einen Neustart retten
        if self._persist.get("day_date") == dt_util.now().date().isoformat():
            for entity_id, flags in (self._persist.get("day") or {}).items():
                self._rt.setdefault(entity_id, {}).update(flags)
        if not self.profiles:
            self._migrate(old)
        # 0.38: gekippte Fenster (seit 0.29 automatisch aus Heizwerk) lüften in allen Profilen – bisher war das
        # Lüften standardmäßig aus, ein gekipptes Fenster wurde also abends ganz zugefahren.
        if not self._persist.get("vent_default"):
            changed = []
            for prof in self.profiles.values():
                feats = list(prof.get("features") or [])
                if "ventilate" not in feats:
                    prof["features"] = feats + ["ventilate"]
                    changed.append(prof.get("name") or "?")
            self._persist["vent_default"] = True
            if changed:
                self.log.add("settings", "Rollwerk: gekippte Fenster lüften jetzt",
                             f"Lüftungsstellung bei gekipptem Fenster eingeschaltet in: {', '.join(changed)}. "
                             "Abschalten je Profil unter Fenster & Lüften.", module="rollwerk")
            self._save()
        # 0.122.1: verpasste Fahrten nach einem Neustart nachholen ist jetzt Standard – auch für „Nichts“ von früher
        if not self._persist.get("recovery_v2"):
            self._persist["recovery_v2"] = True
            if self.settings.get("rw_recovery") == "never":
                self.settings["rw_recovery"] = "outage"
                self.log.add("settings", "Rollwerk: Nach Neustart verpasste Fahrten nachholen",
                             "Startet Home Assistant genau zur Schließ- oder Öffnungszeit neu, fährt Rollwerk die verpasste Fahrt jetzt nach "
                             "(bisher „Nichts“). Ändern unter Rollwerk › Einstellungen › Nach Neustart.", module="rollwerk")
            self._save()
        # Böen-Sensor gehört jetzt zu Hauswerk › Wetter (gilt für alle Module)
        if self.settings.get("rw_wind_entity") and not self.haus.settings.get("wind_sensor"):
            self.haus.settings["wind_sensor"] = self.settings["rw_wind_entity"]
            self.haus._save()

    def _migrate(self, old: dict[str, Any]) -> None:
        """Aus den Einstellungen von 0.24 (eine Einstellung für alle, Fassade je Rollladen) Profile machen."""
        base = dict(PROFILE_DEFAULTS)
        features = ["up", "down", "time", "ventilate"]
        if (old.get("rw_open_mode") or "sun") == "sun" or (old.get("rw_close_mode") or "sun") == "sun":
            features.append("sun")
        if old.get("rw_open_mode") == "off":
            features.remove("up")
        if old.get("rw_close_mode") == "off":
            features.remove("down")
        if old.get("rw_shade"):
            features.append("shading")
        base.update(features=features)
        for key, new in (("rw_open_not_before", "up_early"), ("rw_open_not_before_we", "up_early_we"),
                         ("rw_close_not_after", "down_late")):
            if old.get(key):
                base[new] = old[key]
        if old.get("rw_open_mode") == "time":
            base.update(up_early=old.get("rw_open_time") or "07:00", up_late=old.get("rw_open_time") or "07:00",
                        up_early_we=old.get("rw_open_time_we") or "08:30", up_late_we=old.get("rw_open_time_we") or "08:30")
        if old.get("rw_close_mode") == "time":
            t = old.get("rw_close_time") or "21:00"
            base.update(down_early=t, down_late=t, down_early_we=t, down_late_we=t)
        if old.get("rw_shade_pos") is not None:
            base["pos_shading"] = old["rw_shade_pos"]
        if old.get("rw_shade_temp") is not None:
            base["temp2_min"] = old["rw_shade_temp"]
        if old.get("rw_shade_elev") is not None:
            base["elevation_min"] = old["rw_shade_elev"]
        base["shade_start_and"] = ["azimuth", "elevation", "temp2"]
        base["shade_end_or"] = ["azimuth", "elevation", "temp2"]
        self.profiles = {"standard": dict(base, name="Standard")}
        for entity_id, cfg in list(self.covers.items()):
            facade = cfg.get("facade")
            profile = "standard"
            if facade in FACADES:
                profile = f"fassade_{facade.lower()}"
                if profile not in self.profiles:
                    az = FACADES[facade]
                    self.profiles[profile] = dict(base, name=f"Fassade {facade}",
                                                  azimuth_start=(az - 60) % 360, azimuth_end=(az + 60) % 360)
            self.covers[entity_id] = {"profile": profile, "contact_open": cfg.get("door"), "contact_tilted": None,
                                      "auto": cfg.get("auto", True), "storm": cfg.get("storm", True)}
        if old:
            _LOGGER.info("Rollwerk: Einstellungen in %d Profile übernommen", len(self.profiles))

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "covers": self.covers, "profiles": self.profiles, "persist": self._persist}

    def _save(self, delay: float = 2) -> None:
        self._store.async_delay_save(self._data, delay)

    async def async_start(self) -> None:
        self._started_at = dt_util.utcnow().timestamp()
        self._seed = set(self._shutters())  # beim Start vorhandene Rollläden: erst Stand übernehmen
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        self._unsubs.append(self.haus.subscribe(self._on_house))
        self._track()
        await self.async_evaluate(initial=True)

    async def async_stop(self) -> None:
        if self._cover_unsub:
            self._cover_unsub()
            self._cover_unsub = None
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        await self._store.async_save(self._data())

    def _track(self) -> None:
        """Kontakte, Bewohner und Erzwingen-Schalter sofort beachten (nicht erst zur nächsten Minute)."""
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        ids: set[str] = set()
        for entity_id in self._shutters():
            cfg = self.covers.get(entity_id) or {}
            ids.update(e for e in (cfg.get("contact_open"), cfg.get("contact_tilted")) if e)
            opens, tilted, _src = self.contacts(entity_id)
            ids.update(opens + tilted)
            prof = self.profile(entity_id)
            ids.update(prof.get(k) for k in ("resident_sensor", "force_pause", "force_up", "force_down",
                                              "force_ventilate", "force_shading", "shading_alt_entity") if prof.get(k))
        if ids:
            self._state_unsub = async_track_state_change_event(self.hass, sorted(ids), self._on_change)
        covers = sorted(self._shutters())
        if covers != getattr(self, "_cover_ids", None):
            if self._cover_unsub:
                self._cover_unsub()
            self._cover_ids = covers
            self._cover_unsub = async_track_state_change_event(self.hass, covers, self._on_cover) if covers else None

    @callback
    @perf.timed("rollwerk.zustand")
    def _on_change(self, _event: Event) -> None:
        if self._pending is None:
            self._pending = async_call_later(self.hass, 2, self._async_later)

    async def _async_later(self, _now=None) -> None:
        self._pending = None
        await self.async_evaluate()

    @callback
    def _on_house(self) -> None:
        self.hass.async_create_task(self.async_evaluate())

    @perf.timed("rollwerk.minute")
    async def _async_tick(self, _now=None) -> None:
        self._track()  # Fenster der Heizwerk-Räume können sich geändert haben
        await self._async_refresh()
        await self.async_evaluate()
        await self._cal_auto()

    @callback
    def subscribe(self, cb: Callable[[dict], None]) -> Callable[[], None]:
        self._subscribers.add(cb)

        @callback
        def unsub() -> None:
            self._subscribers.discard(cb)

        return unsub

    # ------------------------------------------------------------ Änderungen
    def profile(self, entity_id: str) -> dict[str, Any]:
        pid = (self.covers.get(entity_id) or {}).get("profile") or "standard"
        prof = self.profiles.get(pid) or self.profiles.get("standard") or next(iter(self.profiles.values()), {})
        return {**PROFILE_DEFAULTS, **prof}

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in RW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="rollwerk", old=self.settings)
        self.settings.update(settings)
        for entity_id in self.settings.get("rw_covers") or []:
            self.covers.setdefault(entity_id, {"profile": "standard"})
        self._save()
        self._track()
        await self.async_evaluate()

    async def async_save_cover(self, entity_id: str, cfg: dict[str, Any], by: str | None = None) -> None:
        old = self.covers.get(entity_id) or {}
        self.covers[entity_id] = cfg
        self._save()
        self._track()
        names = {"profile": "Profil", "contact_open": "Kontakt offen", "contact_tilted": "Kontakt gekippt", "auto": "Automatik",
                 "storm": "Sturmschutz", "room": "Raum", "contacts": "Kontakte"}
        diff = []
        for key, label in names.items():
            a, b = old.get(key), cfg.get(key)
            if a == b or (key in ("auto", "storm") and (a is None or a is True) and (b is None or b is True)):
                continue
            if key in ("auto", "storm"):
                a, b = a is not False, b is not False
            elif key == "room":
                a, b = (self._room_label(a) if a else "automatisch"), (self._room_label(b) if b else "automatisch")
            if key == "profile":
                a, b = (self.profiles.get(a or "standard") or {}).get("name", a), (self.profiles.get(b or "standard") or {}).get("name", b)
            elif key.startswith("contact_"):
                a, b = (self._name(a) if a else None), (self._name(b) if b else None)
            elif key == "contacts":
                a, b = ("keine" if a == "none" else "aus Heizwerk"), ("keine" if b == "none" else "aus Heizwerk")
            diff.append(f"{label} {_fmt_value(a, '')} → {_fmt_value(b, '')}")
        if diff:
            self._log("settings", f"Rollladen {self._name(entity_id)} geändert",
                      f"{', '.join(diff)} · Panel{f' · von {by}' if by else ''}", entity_id)
        await self.async_evaluate()

    async def async_save_profile(self, pid: str | None, profile: dict[str, Any], by: str | None = None) -> str:
        if not pid:
            base = "".join(c if c.isalnum() else "_" for c in (profile.get("name") or "profil").lower())[:20] or "profil"
            pid, n = base, 2
            while pid in self.profiles:
                pid, n = f"{base}_{n}", n + 1
        new = pid not in self.profiles
        old = dict(self.profiles.get(pid) or {})
        self.profiles[pid] = {k: v for k, v in profile.items() if k in PROFILE_SPEC}
        self._save()
        self._track()
        users = [e for e, c in self.covers.items() if (c.get("profile") or "standard") == pid and e in (self._shutters())]
        what = "" if new else profile_changes(old, self.profiles[pid], self._name)
        if new or what:
            where = ("für " + ", ".join(self._name(e) for e in users[:3]) + (f" und {len(users) - 3} weitere" if len(users) > 3 else "")
                     if users else "noch kein Rollladen")
            self._log("settings", f"Profil „{profile.get('name')}“ {'angelegt' if new else 'geändert'}",
                      f"{what + ' · ' if what else ''}{where} · Panel{f' · von {by}' if by else ''}")
        await self.async_evaluate()
        return pid

    async def async_delete_profile(self, pid: str, replace_with: str | None = None, by: str | None = None) -> None:
        """Profil löschen (auch „Standard“) – ein Profil bleibt immer. Rollläden bekommen das Ersatzprofil."""
        if pid not in self.profiles or len(self.profiles) < 2:
            return
        name = self.profiles.pop(pid).get("name")
        if replace_with not in self.profiles:
            replace_with = "standard" if "standard" in self.profiles else next(iter(self.profiles))
        moved = 0
        for cfg in self.covers.values():
            if (cfg.get("profile") or "standard") == pid:
                cfg["profile"] = replace_with
                moved += 1
        self._save()
        self._track()
        new_name = self.profiles[replace_with].get("name")
        self._log("settings", f"Profil „{name}“ gelöscht",
                     f"{moved} Rollläden nutzen jetzt „{new_name}“{f' · von {by}' if by else ''}" if moved else (f"von {by}" if by else None))
        await self.async_evaluate()

    async def async_command(self, entity_ids: list[str], action: str, position: int | None = None, by: str | None = None) -> None:
        """Von Hand aus dem Panel: hoch, runter, stopp, Stellung – oder Übersteuerung zurücksetzen."""
        now = dt_util.utcnow().timestamp()
        for entity_id in entity_ids:
            rt = self._rt.setdefault(entity_id, {})
            if action == "resume":
                rt["manual_at"] = None
                if self.profile(entity_id).get("manual_recover"):
                    rt["sent"] = None
                continue
            if action == "stop":
                await self._call("cover", "stop_cover", {"entity_id": entity_id})
            else:
                target = int(position) if action == "position" and position is not None else 100 if action == "open" else 0
                await self._move(entity_id, target)
                self._note_move(entity_id, target, "im Panel", "panel")
                rt["manual_at"] = now  # Panel = von Hand
                rt["moved_at"] = None
        names = ", ".join(self._name(e) for e in entity_ids[:4]) + (" …" if len(entity_ids) > 4 else "")
        what = {"open": "hoch", "close": "runter", "stop": "Stopp", "resume": "Automatik übernimmt wieder"}.get(action, f"auf {position} %")
        self._log("manual", f"Rollladen {what}", f"{names} · im Panel{f' · von {by}' if by else ''}",
                  entity_ids[0] if len(entity_ids) == 1 else None)
        if action == "resume":
            await self.async_evaluate()

    # ------------------------------------------------------------ Helfer
    def _log(self, cat: str, title: str, why: str | None = None, entity_id: str | None = None) -> None:
        """Protokoll-Eintrag von Rollwerk – mit Heizwerk-Raum des Rollladens (für den Raumfilter)."""
        room_id = room_name = None
        if entity_id:
            room_id, room, _auto = self.room_of(entity_id)
            room_name = (room or {}).get("name") or self._area(entity_id)
        self.log.add(cat, title, why, room=room_id, room_name=room_name, module="rollwerk")

    def _room_label(self, room_id: str) -> str:
        """Name eines Heizwerk-Raums für das Protokoll."""
        ctl = (self.hass.data.get(DOMAIN) or {}).get(MODULE_HEATING)
        room = (getattr(ctl, "rooms", None) or {}).get(room_id) or {}
        return room.get("name") or room_id

    def _ww_covers(self) -> bool:
        """Wachwerk › Wetter-Schutz: Rollläden bei Sturmwarnung auf Sturmstellung?"""
        ww = (self.hass.data.get(DOMAIN) or {}).get(MODULE_SECURITY)
        return bool(ww and ww.settings.get("ww_wx", True) and ww.settings.get("ww_wx_covers", True))

    def _name(self, entity_id: str | None) -> str:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.name if state is not None else str(entity_id)

    def _area(self, entity_id: str) -> str | None:
        return geraet.area_of(self.hass, entity_id, id_fallback=False)

    def _area_id(self, entity_id: str) -> str | None:
        return geraet.area_id_of(self.hass, entity_id)

    # ------------------------------------------------------------ Raum aus Heizwerk
    def _heizwerk(self):
        return (self.hass.data.get(DOMAIN) or {}).get(MODULE_HEATING)

    def room_of(self, entity_id: str) -> tuple[str | None, dict | None, bool]:
        """Heizwerk-Raum eines Rollladens: gewählt, sonst über den Bereich gefunden. (id, Raum, automatisch?)"""
        ctl = self._heizwerk()
        rooms = getattr(ctl, "rooms", None) or {}
        choice = (self.covers.get(entity_id) or {}).get("room")
        if choice == "none" or not rooms:
            return None, None, False
        if choice and choice in rooms:
            return choice, rooms[choice], False
        area_id = self._area_id(entity_id)
        area_name = (self._area(entity_id) or "").strip().lower()
        for room_id, room in rooms.items():
            if area_id and any(self._area_id(e) == area_id for e in (room.get("climates") or []) + (room.get("windows") or [])):
                return room_id, room, True
        for room_id, room in rooms.items():
            if area_name and str(room.get("name") or "").strip().lower() == area_name:
                return room_id, room, True
        return None, None, False

    def contacts(self, entity_id: str) -> tuple[list[str], list[str], str | None]:
        """Kontakte „ganz offen“ und „gekippt“: eigene am Rollladen, sonst die Fenster des Heizwerk-Raums.

        Aus Heizwerk: Türkontakte zählen als „ganz offen“ (Aussperrschutz), Fensterkontakte als „gekippt“
        (Lüftungsstellung) – ein offenes Fenster sperrt niemanden aus.
        """
        cfg = self.covers.get(entity_id) or {}
        own_open, own_tilted = cfg.get("contact_open"), cfg.get("contact_tilted")
        if own_open or own_tilted or cfg.get("contacts") == "none":
            return [e for e in [own_open] if e], [e for e in [own_tilted] if e], "own" if own_open or own_tilted else None
        _rid, room, _auto = self.room_of(entity_id)
        if not room:
            return [], [], None
        opens, tilted = [], []
        for e in room.get("windows") or []:
            if not e.startswith(("binary_sensor.", "input_boolean.")):
                continue
            state = self.hass.states.get(e)
            text = f"{e} {state.name if state is not None else ''}".lower()
            dc = state.attributes.get("device_class") if state is not None else None
            if "kipp" in text or "tilt" in text:
                tilted.append(e)
            elif dc in ("door", "garage_door") or "tür" in text or "tuer" in text or "door" in text:
                opens.append(e)
            else:
                tilted.append(e)
        return opens, tilted, "heizwerk" if opens or tilted else None

    def room_temp(self, entity_id: str) -> float | None:
        """Raumtemperatur aus Heizwerk (Raumsensor, sonst Wandthermostat)."""
        ctl = self._heizwerk()
        _rid, room, _auto = self.room_of(entity_id)
        if not room or ctl is None or not hasattr(ctl, "_room_values"):
            return None
        try:
            return ctl._room_values(room)[0]
        except Exception:  # noqa: BLE001
            return None

    def _on(self, entity_id: str | None) -> bool:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state is not None and str(state.state).lower() in ("on", "true", "home", "open", "opening", "tilted")

    def _contact(self, entity_id: str | None) -> bool:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state is not None and str(state.state).lower() in WINDOW_OPEN_STATES

    def _num(self, entity_id: str | None) -> float | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        return _float(state.state) if state is not None and state.state not in BAD else None

    # ------------------------------------------------------------ Garagentore (nie automatisch)
    def _is_gate(self, entity_id: str) -> bool:
        """Garagentor oder Tor (Geräteklasse garage/gate) – Rollwerk fährt es nie selbst."""
        st = self.hass.states.get(entity_id)
        return st is not None and st.attributes.get("device_class") in ("garage", "gate")

    def _shutters(self) -> list[str]:
        """Die Rollläden, die Rollwerk fährt – ohne Garagentore, auch wenn eins versehentlich in der Auswahl steht."""
        return [e for e in self.settings.get("rw_covers") or [] if not self._is_gate(e)]

    def gates(self) -> list[str]:
        """Garagentore in Rollwerk: eigene Auswahl plus Tore, die in der Rollladen-Auswahl stehen."""
        return list(dict.fromkeys([*(self.settings.get("rw_gates") or []), *(e for e in self.settings.get("rw_covers") or [] if self._is_gate(e))]))

    def _gate_pos_entity(self, entity_id: str) -> str | None:
        """Sensor mit der Öffnung in % (z. B. „Garagentor Links Lage“), falls das Tor selbst keine Position meldet."""
        st = self.hass.states.get(entity_id)
        name = str((st.attributes.get("friendly_name") if st is not None else None) or "").strip().lower()
        if not name:
            return None
        for cand in self.hass.states.async_all("sensor"):
            if cand.attributes.get("unit_of_measurement") != "%":
                continue
            cn = str(cand.attributes.get("friendly_name") or "").strip().lower()
            if cn in (f"{name} lage", f"{name} position", f"{name} öffnung", f"{name} offen"):
                return cand.entity_id
        return None

    def _gate_related(self, entity_id: str) -> dict[str, str | None]:
        """Öffnungskontakt (binary_sensor) und Taster/Impuls (switch) zum Tor – über die Wörter im Namen,
        z. B. „Garagentor Links“ → binary_sensor.s_garagentor_oeffnung_links, switch.a_garagentor_links."""
        st = self.hass.states.get(entity_id)
        name = str((st.attributes.get("friendly_name") if st is not None else None) or entity_id.split(".", 1)[-1])
        norm = lambda x: x.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")  # noqa: E731
        words = [w for w in re.split(r"[^a-z0-9]+", norm(name)) if len(w) > 2]
        if not words:
            return {"contact": None, "switch": None}

        def fits(c) -> bool:
            hay = norm(f"{c.entity_id} {c.attributes.get('friendly_name') or ''}")
            return all(w in hay for w in words) and not any(x in hay for x in ("batterie", "battery", "rssi", "duty", "ch2", "_ch"))

        contact = next((c.entity_id for c in self.hass.states.async_all("binary_sensor")
                        if c.attributes.get("device_class") in ("garage_door", "opening", "door", None) and fits(c)), None)
        switch = next((c.entity_id for c in self.hass.states.async_all("switch") if fits(c)), None)
        return {"contact": contact, "switch": switch}

    def gates_status(self) -> list[dict[str, Any]]:
        out = []
        for e in self.gates():
            st = self.hass.states.get(e)
            pos = _float(st.attributes.get("current_position")) if st is not None else None
            pe = None
            if pos is None:
                pe = self._gate_pos_entity(e)
                ps = self.hass.states.get(pe) if pe else None
                pos = _float(ps.state) if ps is not None else None
            out.append({"entity": e, "name": (st.attributes.get("friendly_name") if st is not None else None) or e,
                        "state": st.state if st is not None else "unavailable",
                        "since": round(st.last_changed.timestamp()) if st is not None else None,
                        "pos": None if pos is None else round(pos), "pos_entity": pe, **self._gate_related(e),
                        "stop": bool(st is not None and int(st.attributes.get("supported_features") or 0) & 8)})
        return out

    def _pos(self, entity_id: str) -> float | None:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in BAD:
            return None
        pos = _float(state.attributes.get("current_position"))
        if pos is None:
            pos = 100.0 if state.state == "open" else 0.0 if state.state == "closed" else None
        return pos

    async def _call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        await self.hass.services.async_call(domain, service, data, context=self.haus.own_context("Rollwerk"))

    async def _move(self, entity_id: str, position: int) -> None:
        state = self.hass.states.get(entity_id)
        features = int((state.attributes.get("supported_features") if state else 0) or 0)
        if features & 4:  # Stellung anfahrbar
            await self._call("cover", "set_cover_position", {"entity_id": entity_id, "position": position})
        else:
            await self._call("cover", "open_cover" if position >= 50 else "close_cover", {"entity_id": entity_id})

    def _sun(self) -> tuple[float | None, float | None]:
        state = self.hass.states.get(self.haus.settings.get("sun_entity") or "sun.sun")
        if state is None:
            return None, None
        return _float(state.attributes.get("azimuth")), _float(state.attributes.get("elevation"))

    def _wind(self) -> float | None:
        """Aktuelle Böen in km/h: eigener Sensor, sonst Wetterdienst (Böen, sonst Wind)."""
        entity_id = self.haus.settings.get("wind_sensor") or self.settings.get("rw_wind_entity")
        if entity_id:
            state = self.hass.states.get(entity_id)
            value = _float(state.state) if state is not None else None
            unit = (state.attributes.get("unit_of_measurement") or "km/h") if state is not None else "km/h"
        else:
            weather = self.haus.weather_entity()
            state = self.hass.states.get(weather) if weather else None
            if state is None:
                return None
            attrs = state.attributes
            value = _float(attrs.get("wind_gust_speed"))
            if value is None:
                value = _float(attrs.get("wind_speed"))
            unit = attrs.get("wind_speed_unit") or "km/h"
        if value is None:
            return None
        return round(value * 3.6, 1) if unit == "m/s" else round(value * 1.609, 1) if unit == "mph" else value

    def _free_day(self, tomorrow_entity: str | None = None, tomorrow: bool = False) -> bool:
        """Heute (bzw. morgen) frei – Wochenende oder Feiertag? Ein eigener Sensor „Arbeitstag morgen“ hat Vorrang,
        sonst gilt der zentrale Arbeitstage-Kalender aus Hauswerk (kennt auch morgen), sonst der Sensor (nur heute)."""
        if tomorrow_entity:
            state = self.hass.states.get(tomorrow_entity)
            if state is not None and state.state in ("on", "off"):
                return state.state == "off"
        day = dt_util.now().date() + timedelta(days=1 if tomorrow else 0)
        if day.weekday() >= 5:
            return True
        return self.haus.is_workday(day) is False

    async def _async_refresh(self, force: bool = False) -> None:
        """Wettervorhersage (Höchstwert, Wetterlage) und Kalender-Termine alle 30 bzw. 5 Minuten."""
        now = dt_util.utcnow().timestamp()
        covers = self._shutters()
        if force or now - self._fc_at >= 1800:
            self._fc_at = now
            main = self.haus.weather_entity()
            for entity_id in {self.profile(c).get("forecast_entity") or main for c in covers} - {None}:
                # gleiche Wetter-Entität wie Hauswerk: dessen Tagesvorhersage nutzen statt noch einmal abzufragen
                today = (getattr(self.haus, "daily", None) or [{}])[0] if entity_id == main else {}
                if today.get("date") == dt_util.now().date().isoformat():
                    self._fc[entity_id] = {"tmax": today.get("hi"), "condition": today.get("cond")}
                    continue
                try:
                    response = await self.hass.services.async_call(
                        "weather", "get_forecasts", {"entity_id": entity_id, "type": "daily"}, blocking=True, return_response=True)
                    day = (((response or {}).get(entity_id) or {}).get("forecast") or [{}])[0]
                    self._fc[entity_id] = {"tmax": _float(day.get("temperature")), "condition": day.get("condition")}
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("Keine Vorhersage von %s: %s", entity_id, err)
        if force or now - self._cal_at >= 300:
            self._cal_at = now
            start = dt_util.start_of_local_day()
            for cal in {self.profile(c).get("calendar") for c in covers if self.profile(c).get("time_mode") == "calendar"} - {None}:
                try:
                    events = await async_calendar_events(self.hass, cal, start, start + timedelta(days=1))
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("Kalender %s nicht lesbar: %s", cal, err)
                    continue
                out = []
                for ev in events:
                    begin, _ = parse_when(ev.get("start"))
                    end, _ = parse_when(ev.get("end"))
                    if begin is not None and end is not None:
                        out.append({"summary": str(ev.get("summary") or ""), "start": begin.hour * 60 + begin.minute,
                                    "end": end.hour * 60 + end.minute if end.date() == begin.date() else 1439})
                self._cal[cal] = out

    def _hold(self, rt: dict, key: str, cond: bool, seconds: float, now: float) -> bool:
        """Bedingung erst nach seconds Sekunden am Stück als erfüllt werten.

        In den ersten Minuten nach dem Start zählt der Zustand sofort – sonst hielte Rollwerk z. B. abends
        „noch nicht dunkel genug“ für wahr und wollte die Rollläden nach einem Neustart öffnen.
        """
        if not cond:
            rt.pop(key, None)
            return False
        since = rt.setdefault(key, now)
        if now - self._started_at < STARTUP_GRACE:
            return True
        return now - since >= seconds

    # ------------------------------------------------------------ Steuerung
    def _is_free(self, day: date) -> bool:
        """Wochenende oder laut Arbeitstage-Kalender frei (für künftige Tage)."""
        return day.weekday() >= 5 or self.haus.is_workday(day) is False

    def _windows(self, prof: dict, offset: int = 0) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
        """Zeitfenster (früheste/späteste Minute) fürs Öffnen und Schließen – heute bzw. in `offset` Tagen."""
        if offset:
            if prof.get("time_mode") == "calendar":
                return None, None  # Kalender-Termine kennt Rollwerk nur für heute
            day = dt_util.now().date() + timedelta(days=offset)
            free, free_next = self._is_free(day), self._is_free(day + timedelta(days=1))
            up = (_hm(prof.get("up_early_we" if free else "up_early"), "07:00"), _hm(prof.get("up_late_we" if free else "up_late"), "08:00"))
            down = (_hm(prof.get("down_early_we" if free_next else "down_early"), "16:00"),
                    _hm(prof.get("down_late_we" if free_next else "down_late"), "22:00"))
            return up, down
        if prof.get("time_mode") == "calendar":
            events = self._cal.get(prof.get("calendar") or "") or []
            def window(title: str):
                hits = [e for e in events if title and title.lower() in e["summary"].lower()]
                return (min(e["start"] for e in hits), max(e["end"] for e in hits)) if hits else None
            return window(prof.get("cal_open") or ""), window(prof.get("cal_close") or "")
        free = self._free_day()
        # Schließen richtet sich nach morgen – wenn bekannt (eigener Sensor oder Arbeitstage-Kalender), sonst wie heute
        known = prof.get("workday_tomorrow") or self.haus.is_workday(dt_util.now().date() + timedelta(days=1)) is not None
        free_tomorrow = self._free_day(prof.get("workday_tomorrow"), tomorrow=True) if known else free
        up = (_hm(prof.get("up_early_we" if free else "up_early"), "07:00"), _hm(prof.get("up_late_we" if free else "up_late"), "08:00"))
        down = (_hm(prof.get("down_early_we" if free_tomorrow else "down_early"), "16:00"),
                _hm(prof.get("down_late_we" if free_tomorrow else "down_late"), "22:00"))
        return up, down

    def _day_phase(self, entity_id: str, prof: dict, rt: dict, now: float, now_min: int, elevation: float | None) -> tuple[bool | None, str]:
        """Tag (True) oder Nacht (False) nach Zeit, Sonnenhöhe und Helligkeit – wie CCA. None = unbestimmt."""
        feats = set(prof.get("features") or [])
        today = dt_util.now().date().isoformat()
        sun_on, br_on = "sun" in feats, "brightness" in feats
        bright = self._num(prof.get("brightness_sensor"))
        hyst = float(prof.get("brightness_hyst") or 0)
        conds_up, conds_down = [], []
        if sun_on and elevation is not None:
            conds_up.append(self._hold(rt, "h_sun_up", elevation >= float(prof.get("sun_up") or 0), float(prof.get("sun_duration") or 0), now))
            conds_down.append(self._hold(rt, "h_sun_dn", elevation <= float(prof.get("sun_down") or 0), float(prof.get("sun_duration") or 0), now))
        if br_on and bright is not None:
            dur = float(prof.get("brightness_duration") or 0)
            conds_up.append(self._hold(rt, "h_br_up", bright >= float(prof.get("brightness_up") or 0) + hyst, dur, now))
            conds_down.append(self._hold(rt, "h_br_dn", bright <= float(prof.get("brightness_down") or 0) - hyst, dur, now))
        both_and = prof.get("bs_operator") == "and"
        def combine(conds: list[bool]) -> bool | None:
            if not conds:
                return None
            return all(conds) if both_and else any(conds)
        ok_up, ok_down = combine(conds_up), combine(conds_down)
        if "time" not in feats:
            # ohne Zeitsteuerung: nur Sonne/Helligkeit entscheiden
            if ok_up is None and ok_down is None:
                return rt.get("day"), "keine Auslöser gewählt"
            if rt.get("day") is not False and ok_down:
                rt["day"] = False
            elif rt.get("day") is not True and ok_up and not ok_down:
                rt["day"] = True
            return rt.get("day"), "Sonne/Helligkeit"
        up, down = self._windows(prof)
        if prof.get("close_stage1") and down:
            down = (down[1], down[1]) if prof.get("close_stage2", True) else None
        if up and rt.get("opened_on") != today and now_min >= up[0] and (ok_up is not False or now_min >= up[1]):
            rt["opened_on"] = today
            rt["why_day"] = "späteste Zeit" if ok_up is False else "Sonne/Helligkeit" if ok_up else "Zeit"
        if down and rt.get("closed_on") != today and now_min >= down[0] and (ok_down is not False or now_min >= down[1]):
            rt["closed_on"] = today
            rt["why_night"] = "späteste Zeit" if ok_down is False else "Sonne/Helligkeit" if ok_down else "Zeit"
        day = rt.get("opened_on") == today and rt.get("closed_on") != today
        if not up:
            day = rt.get("closed_on") != today and now_min < (down[0] if down else 1440) and rt.get("day") is not False
        rt["day"] = day
        return day, rt.get("why_day" if day else "why_night") or "Zeit"

    def _stage1(self, prof: dict, rt: dict, now_min: int, azimuth: float | None, elevation: float | None, today: str) -> bool:
        """Stufe 1 erreicht? Einmal erreicht, gilt sie bis zum nächsten Morgen."""
        if rt.get("stage1_on") == today:
            return True
        trig = prof.get("stage1_trigger") or "azimuth"
        hit = False
        if trig == "time":
            hit = now_min >= _hm(prof.get("stage1_time"), "18:00")
        elif trig == "azimuth":
            hit = azimuth is not None and now_min >= 720 and azimuth >= float(prof.get("stage1_azimuth") or 250)
        elif trig == "elevation":
            hit = elevation is not None and now_min >= 720 and elevation <= float(prof.get("stage1_elevation") or 10)
        if hit:
            rt["stage1_on"] = today
        return hit

    @staticmethod
    def _stage1_why(prof: dict) -> str:
        trig = prof.get("stage1_trigger") or "azimuth"
        if trig == "time":
            return f"ab {prof.get('stage1_time') or '18:00'}"
        if trig == "elevation":
            return f"Sonne unter {float(prof.get('stage1_elevation') or 10):g}°"
        return f"Sonne ab {float(prof.get('stage1_azimuth') or 250):g}°"

    def _shading(self, prof: dict, rt: dict, now: float, azimuth: float | None, elevation: float | None,
                 room_temp: float | None = None) -> tuple[bool, dict]:
        """Beschattung an/aus nach den Bedingungen des Profils, mit Wartezeiten."""
        fc = self._fc.get(prof.get("forecast_entity") or self.haus.weather_entity() or "") or {}
        weather = self.hass.states.get(prof.get("forecast_entity") or self.haus.weather_entity() or "")
        temp2 = self._num(prof.get("temp2_sensor"))
        if temp2 is None and not prof.get("temp2_sensor"):
            temp2, _rh = self.haus.outside_air()
        values = {
            "azimuth": azimuth, "elevation": elevation,
            "brightness": self._num(prof.get("shade_brightness_sensor")),
            "temp1": self._num(prof.get("temp1_sensor")) if prof.get("temp1_sensor") else room_temp, "temp2": temp2,
            "forecast_temp": fc.get("tmax"),
            "forecast_weather": fc.get("condition") or (weather.state if weather is not None else None),
            "custom": self._on(prof.get("shade_custom")) if prof.get("shade_custom") else None,
        }
        start, end = shade_conditions(values, prof, active=bool(rt.get("shading")))
        want = shade_wanted(prof, start, end, bool(rt.get("shading")))
        if rt.get("shading"):
            out_of_range = end.get("azimuth") or end.get("elevation")
            if not want:
                rt.pop("h_shade_end", None)
            elif prof.get("shade_end_immediate") and out_of_range:
                rt["shading"] = False
            elif self._hold(rt, "h_shade_end", True, float(prof.get("shade_wait_end") or 0), now):
                rt["shading"] = False
        else:
            if self._hold(rt, "h_shade_start", want, float(prof.get("shade_wait_start") or 0), now):
                rt["shading"] = True
                rt.pop("h_shade_start", None)
        return bool(rt.get("shading")), {"start": start, "end": end, "values": values}

    def _decide(self, entity_id: str, cfg: dict, prof: dict, rt: dict, now: float, now_min: int,
                azimuth: float | None, elevation: float | None, pos: float | None) -> tuple[int | None, str, str]:
        """Sollstellung, Begründung und Art (open/close/shading/ventilation/storm/force/resident)."""
        feats = set(prof.get("features") or [])
        behavior = set(prof.get("behavior") or [])
        vent_opts = set(prof.get("vent_options") or [])
        p_open, p_close = int(prof.get("pos_open") or 100), int(prof.get("pos_close") or 0)
        p_vent = int(prof.get("pos_ventilate") if prof.get("pos_ventilate") is not None else 30)
        p_shade = int(prof.get("pos_shading") if prof.get("pos_shading") is not None else 25)
        if prof.get("pos_shading_alt") is not None and self._on(prof.get("shading_alt_entity")):
            p_shade = int(prof["pos_shading_alt"])
        today = dt_util.now().date().isoformat()
        if cfg.get("auto") is False:
            return None, "Automatik aus", "none"
        if self._on(prof.get("force_pause")):
            return None, f"Pause ({self._name(prof['force_pause'])})", "none"
        if self._storm and cfg.get("storm", True):
            return 100, "Sturmschutz", "storm"
        if self._hail and cfg.get("storm", True):
            return self._door_floor(entity_id, prof, feats, pos, p_close, "Hagelschutz", "storm")
        if self._on(prof.get("force_up")):
            return p_open, f"Erzwungen: auf ({self._name(prof['force_up'])})", "force"
        for key, p_forced, label in (("force_down", p_close, "zu"), ("force_ventilate", p_vent, "lüften"), ("force_shading", p_shade, "Beschattung")):
            if self._on(prof.get(key)):
                return self._door_floor(entity_id, prof, feats, pos, p_forced, f"Erzwungen: {label} ({self._name(prof[key])})", "force")

        day, why = self._day_phase(entity_id, prof, rt, now, now_min, elevation)
        shading, info = (False, {})
        if "shading" in feats and day:
            shading, info = self._shading(prof, rt, now, azimuth, elevation, self.room_temp(entity_id))
        elif rt.get("shading"):
            rt["shading"] = False
        rt["shade_info"] = info
        was_shading = rt.get("was_shading", False)
        if was_shading and not shading:
            rt["shade_ended_on"] = today
        rt["was_shading"] = shading
        if shading:
            rt["shaded_on"] = today

        resident = self._on(prof.get("resident_sensor"))
        rconf = set(prof.get("resident_config") or [])
        # Grundstellung aus Tag/Nacht/Beschattung
        target, reason, cat = None, "", "none"
        if day is False and "down" in feats:
            target, reason, cat = p_close, f"Abends schließen ({why})", "close"
            if "prevent_lowering_when_closing_if_shaded" in behavior and pos is not None and abs(pos - p_shade) <= 2:
                target, reason = p_shade, "Abends: bleibt in Beschattung"
        elif day:
            if shading and not ("prevent_shading_multiple_times" in behavior and rt.get("shaded_on") == today and not was_shading and rt.get("shade_ended_on") == today):
                target, reason, cat = p_shade, "Beschattung", "shading"
            elif "up" in feats:
                if rt.get("shade_ended_on") == today and "prevent_opening_after_shading_end" in behavior:
                    target, reason, cat = None, "nach Beschattung: bleibt so", "none"
                elif rt.get("shade_ended_on") == today and "ventilation_after_shading_end" in vent_opts:
                    target, reason, cat = p_vent, "nach Beschattung: Lüftungsstellung", "open"
                else:
                    target, reason, cat = p_open, f"Morgens öffnen ({why})", "open"
            if (cat == "shading" or rt.get("shade_ended_on") == today) and "prevent_shading_end_if_closed" in behavior \
                    and pos is not None and pos <= p_close + 2 and cat != "shading":
                target, reason, cat = None, "Beschattung endet – Rollladen bleibt zu", "none"
        # Abends in zwei Stufen
        if prof.get("close_stage1") and "down" in feats:
            p_st1 = int(prof.get("pos_stage1") if prof.get("pos_stage1") is not None else 50)
            if day and self._stage1(prof, rt, now_min, azimuth, elevation, today) and (target is None or target > p_st1 or cat == "open"):
                if not (cat == "shading" and target is not None and target <= p_st1):
                    target, reason, cat = p_st1, f"Abends Stufe 1 ({self._stage1_why(prof)})", "close"
            elif day is False and not prof.get("close_stage2", True):
                target, reason, cat = p_st1, "Nacht: bleibt auf Stufe 1", "close"
            elif day is False and cat == "close":
                reason = "Abends Stufe 2 (späteste Zeit)"
        # Bewohner (z. B. schläft): nicht öffnen; auf Wunsch schließen
        if resident and prof.get("resident_sensor"):
            if "closing" in rconf:
                target, reason, cat = p_close, f"Bewohner schläft ({self._name(prof['resident_sensor'])})", "resident"
            elif cat == "open" and "allow_opening" not in rconf:
                target, reason, cat = None, "Bewohner schläft – nicht öffnen", "none"
            elif cat == "shading" and "allow_shading" not in rconf:
                target, reason, cat = None, "Bewohner schläft – keine Beschattung", "none"
        elif rt.get("resident_was") and not resident and "opening" in rconf and day and "up" in feats:
            target, reason, cat = p_open, "Bewohner ist wach", "resident"
        rt["resident_was"] = resident
        # Anwesenheit aus Hauswerk: niemand zu Hause (oder Urlaub) -> tagsüber zu bzw. beschattet
        away = bool(getattr(self.haus, "away", False) or getattr(self.haus, "vacation", False))
        if away and day and cat in ("open", "shading", "none") and prof.get("away_mode") in ("closed", "shade"):
            if prof["away_mode"] == "closed":
                target, reason, cat = p_close, "Niemand zu Hause – bleibt zu", "away"
            else:
                target, reason, cat = p_shade, "Niemand zu Hause – Beschattung", "away"
        if "prevent_higher_position_closing" in behavior and cat == "close" and pos is not None and target is not None and target > pos:
            target, reason = None, "Abends: nicht höher fahren"
        if "prevent_opening_multiple_times" in behavior and cat == "open" and rt.get("auto_opened_on") == today and rt.get("sent_cat") != "open":
            target, reason, cat = None, "heute schon einmal geöffnet", "none"
        if "prevent_closing_multiple_times" in behavior and cat == "close" and rt.get("auto_closed_on") == today and rt.get("sent_cat") != "close":
            target, reason, cat = None, "heute schon einmal geschlossen", "none"
        # Tagesablauf: diesen Schritt für heute übersprungen (Öffnen, Schließen, Beschattung je Profil)
        if cat in ("open", "close", "shading") and getattr(self.haus, "plan_skipped", None) is not None \
                and self.haus.plan_skipped(f"rw:{(self.covers.get(entity_id) or {}).get('profile') or 'standard'}:{cat}"):
            target, reason, cat = None, "heute übersprungen (Tagesablauf)", "none"

        # Fenster/Tür: offen = Aussperrschutz (nicht herunter) bzw. volle Lüftung, gekippt = Lüftungsstellung
        opens, tilts, _src = self.contacts(entity_id)
        open_now = [e for e in opens if self._contact(e)]
        tilt_now = [e for e in tilts if self._contact(e)]
        is_open = bool(open_now)
        tilted = bool(tilt_now) and not is_open
        lock_tilted = set(prof.get("lockout_tilted") or [])
        base_target = target
        if is_open:
            lock = prof.get("pos_lockout")
            if "ventilate" in feats and lock is not None:
                floor = int(lock)
            else:
                floor = int(pos) if pos is not None else p_open
            if target is None or target < floor:
                target, reason, cat = floor, f"{self._name(open_now[0])} offen – nicht herunterfahren", "ventilation"
        elif tilted and "ventilate" in feats and not (cat == "shading" and "shading_over_ventilation" in vent_opts):
            lock_here = (cat == "close" and "lockout_tilted_closing" in lock_tilted) or (
                cat == "shading" and "lockout_tilted_shading_start" in lock_tilted) or (
                cat == "open" and rt.get("shade_ended_on") == today and "lockout_tilted_shading_end" in lock_tilted)
            if lock_here and pos is not None and (target is None or target < pos):
                target, reason, cat = int(pos), f"{self._name(tilt_now[0])} gekippt – Aussperrschutz", "ventilation"
            elif "vent_full" in vent_opts:
                # Stoßlüften: ganz öffnen, nach dem Schließen des Fensters zurück auf die Sollstellung
                if target is None or target < p_open:
                    target, reason, cat = p_open, f"{self._name(tilt_now[0])} offen – lüften, ganz auf", "ventilation"
            elif target is None or target < p_vent or ("ventilation_if_lower_enabled" in vent_opts and (target or 0) > p_vent and cat != "open"):
                target, reason, cat = p_vent, f"{self._name(tilt_now[0])} gekippt – lüften", "ventilation"
        rt["vent_active"] = is_open or tilted
        if rt.get("vent_was") and not rt["vent_active"] and "prevent_opening_after_ventilation_end" in behavior and base_target is not None \
                and pos is not None and base_target > pos:
            target, reason, cat = None, "Lüften beendet – bleibt so", "none"
        rt["vent_was"] = rt["vent_active"]
        return target, reason, cat

    def _wet_windows(self) -> None:
        """Fenster (an Räumen mit Rollläden) offen bei Sturm oder Regen: Nachricht „Fenster schließen“ – je Fenster einmal."""
        weather = self.hass.states.get(self.haus.weather_entity() or "")
        rain = weather is not None and weather.state in ("rainy", "pouring", "snowy", "snowy-rainy", "hail", "lightning-rainy")
        seen: set[str] = set()
        for entity_id in self._shutters():
            opens, tilts, _src = self.contacts(entity_id)
            for c in opens + tilts:
                if c in seen:
                    continue
                seen.add(c)
                key = f"rw_wet:{c}"
                if (self._storm or rain) and self._contact(c):
                    what = "Sturm" if self._storm else "Regen"
                    self.haus.notify(key, "storm", f"Fenster offen – {what}",
                                     f"{self._name(c)}: bitte schließen – der Rollladen bleibt {'oben' if self._storm else 'auf Lüftungsstellung'}",
                                     actions=[{"title": "In 30 Min.", "do": "snooze", "minutes": 30}, {"title": "Gesehen", "do": "ack"}])
                else:
                    self.haus.clear(key)

    def _door_floor(self, entity_id: str, prof: dict, feats: set, pos: float | None, target: int | None,
                    reason: str, cat: str) -> tuple[int | None, str, str]:
        """Aussperrschutz auch beim Erzwingen: bei offener Tür nicht unter die Sperrstellung fahren."""
        opens, _tilts, _src = self.contacts(entity_id)
        open_now = [e for e in opens if self._contact(e)]
        if not open_now:
            return target, reason, cat
        lock = prof.get("pos_lockout")
        floor = int(lock) if ("ventilate" in feats and lock is not None) else (int(pos) if pos is not None else int(prof.get("pos_open") or 100))
        if target is None or target < floor:
            return floor, f"{self._name(open_now[0])} offen – nicht herunterfahren (trotz Erzwingen)", "ventilation"
        return target, reason, cat

    @perf.timed("rollwerk.berechnen")
    async def async_evaluate(self, initial: bool = False) -> None:
        now = dt_util.utcnow().timestamp()
        local = dt_util.now()
        now_min = local.hour * 60 + local.minute
        azimuth, elevation = self._sun()
        if initial:
            await self._async_refresh(force=True)
        # Sturm: ab der Grenze aus Hauswerk › Wetter, Ende erst nach 15 Min. unter 80 %
        gust = self._wind()
        limit = float(self.haus.settings.get("storm_kmh") or 70)
        storm_before = self._storm
        sev = getattr(self.haus, "severe", None)
        warn_storm = bool(sev and sev.get("kind") == "wind" and self._ww_covers())
        if self.settings.get("rw_storm", True) and ((gust is not None and gust >= limit) or warn_storm):
            self._storm, self._storm_low_since = True, None
        elif self._storm and (gust is None or gust < limit * 0.8) and not warn_storm:
            self._storm_low_since = self._storm_low_since or now
            if now - self._storm_low_since >= STORM_RELEASE:
                self._storm = False
        elif not self.settings.get("rw_storm", True):
            self._storm = False
        hail = bool(sev and sev.get("hail") and not self._storm and self.settings.get("rw_storm", True))
        if hail != self._hail:
            self._hail = hail
            self._log("shutter", "Hagelschutz: Rollläden runter" if hail else "Hagelschutz beendet",
                      f"Unwetterwarnung: {sev.get('title')}" if hail else None)
        if self._storm != storm_before:
            by_warn = warn_storm and not (gust is not None and gust >= limit)
            self._log("shutter", "Sturmschutz: Rollläden hoch" if self._storm else "Sturmschutz beendet",
                         f"Unwetterwarnung: {sev.get('title')}" if self._storm and by_warn
                         else f"Böen {gust:.0f} km/h · Grenze {limit:.0f} km/h" if gust is not None else None)
            if self._storm and by_warn:
                pass  # meldet Wachwerk (Unwetterschutz)
            elif self._storm:
                self.haus.notify("rw_storm", "storm", "Sturm – Rollläden fahren hoch",
                                 f"Böen {gust:.0f} km/h (Grenze {limit:.0f} km/h)" if gust is not None else "Sturmgrenze erreicht", actions=[{"title": "Gesehen", "do": "ack"}])
            else:
                self.haus.clear("rw_storm")
        self._gust = gust
        self._wet_windows()
        recovery = self.settings.get("rw_recovery") or "outage"
        self._scenes_expire(now)
        for entity_id in self._shutters():
            state = self.hass.states.get(entity_id)
            cfg = self.covers.get(entity_id) or {}
            prof = self.profile(entity_id)
            rt = self._rt.setdefault(entity_id, {})
            if state is None or state.state in BAD:
                rt["unavailable"] = True
                rt.setdefault("bad_since", now)
                limit_min = float(self.haus.settings.get("notify_offline_min") or 15)
                if now - rt["bad_since"] >= limit_min * 60:
                    area = self._area(entity_id)
                    nm = self._name(entity_id)
                    self.haus.notify(f"rw_cover:{entity_id}", "cover", "Rollladen nicht erreichbar",
                                     f"{nm}{f' im Raum {area}' if area and area.lower() not in nm.lower() else ''} meldet sich seit "
                                     f"{int((now - rt['bad_since']) // 60)} Min. nicht – Funk oder Strom prüfen", room_name=area, actions=[{"title": "Gesehen", "do": "ack"}])
                continue
            if rt.pop("bad_since", None) is not None:
                self.haus.clear(f"rw_cover:{entity_id}")
            rt["unavailable"] = False
            pos = self._pos(entity_id)
            if rt.get("cal_busy"):
                rt["last_pos"] = pos  # Kalibrierfahrt läuft: keine Übersteuerung erkennen, nichts fahren
                continue
            # Von Hand verstellt? (Stellung ändert sich, ohne dass Rollwerk gerade fährt)
            drive = float(prof.get("drive_time") or 90)
            tol = float(prof.get("tolerance") or 0)
            last = rt.get("last_pos")
            sent = rt.get("sent")
            toward = sent is not None and last is not None and pos is not None and min(last, sent) - 2 <= pos <= max(last, sent) + 2
            ours = (sent is not None and pos is not None and abs(pos - sent) <= max(tol, 2)) or (
                bool(rt.get("moved_at")) and now - rt["moved_at"] <= drive + 30 and toward)
            if last is not None and pos is not None and abs(pos - last) > max(tol, 1) and not ours and not initial:
                rt["manual_at"] = now
                rt["manual_pos"] = pos
                self._learn_note(entity_id, prof, rt, last, pos, local, now_min)
                self._note_move(entity_id, pos, "von Hand", "hand")
                self._log("manual", f"{self._name(entity_id)} von Hand auf {pos:.0f} %",
                          "Taster, App oder Automation – Rollwerk merkt sich das als Übersteuerung", entity_id)
            rt["last_pos"] = pos
            self._manual_reset(entity_id, prof, rt, now, local, pos)
            target, reason, cat = self._decide(entity_id, cfg, prof, rt, now, now_min, azimuth, elevation, pos)
            sc = self._scene_for(entity_id, now)
            if sc and cat not in ("storm", "force") and cfg.get("auto") is not False:
                feats = set(prof.get("features") or [])
                target, reason, cat = self._door_floor(entity_id, prof, feats, pos, int(sc["pos"]),
                                                       f"Szene „{sc['name']}“ bis {sc['until_hm']}", "scene")
            hp = self._heat_protect(entity_id, now)
            if hp and cat in ("open", "none") and cfg.get("auto") is not False and rt.get("manual_at") is None:
                feats = set(prof.get("features") or [])
                pshade = int(prof.get("pos_shading") if prof.get("pos_shading") is not None else 25)
                if pos is None or pos > pshade or (rt.get("cat") == "heat"):
                    target, reason, cat = self._door_floor(entity_id, prof, feats, pos, pshade, hp, "heat")
            rt.update(target=target, reason=reason, cat=cat)
            if "sent" not in rt and (initial or entity_id in self._seed):
                self._seed.discard(entity_id)
                # erster Blick auf diesen Rollladen seit dem Start (auch wenn er beim Start noch nicht erreichbar war):
                # Stand übernehmen, nichts fahren – außer „Nach Neustart“ verlangt es
                stored = (self._persist.get("sent") or {}).get(entity_id)
                # verpasst = Rollwerk wollte vor dem Neustart etwas anderes als jetzt – egal, wie kurz der Neustart war
                missed = recovery == "always" or (recovery == "outage" and stored is not None and target is not None and stored != target)
                if not missed:
                    rt["sent"], rt["sent_cat"] = target, cat  # nach dem Start nichts fahren, erst beim nächsten Wechsel
                    if target is not None:
                        self._persist.setdefault("sent", {})[entity_id] = target  # Stand merken – fürs Nachholen nach dem nächsten Neustart
                    continue
                reason = f"{reason} · nach Neustart nachgeholt" if reason else "nach Neustart nachgeholt"
                rt["reason"] = reason
            if target is None or target == rt.get("sent"):
                rt["blocked"] = None
                continue
            # Manuelle Übersteuerung: gesperrte Arten fahren nicht
            block = set(prof.get("manual_block") or [])
            cat_block = {"open": "opening", "close": "closing", "shading": "shading", "ventilation": "ventilation"}.get(cat)
            if rt.get("manual_at") and cat_block in block:
                if rt.get("blocked") != "von Hand übersteuert" or rt.get("blocked_target") != target:
                    self._log("shutter", f"{self._name(entity_id)}: Automatik wartet",
                              f"wollte {target} % ({reason}) – bleibt, weil von Hand verstellt", entity_id)
                rt["blocked_target"] = target
                rt["blocked"] = "von Hand übersteuert"
                continue
            rt["blocked"] = None
            rt["sent"], rt["sent_cat"] = target, cat
            self._persist.setdefault("sent", {})[entity_id] = target
            if cat == "open":
                rt["auto_opened_on"] = local.date().isoformat()
            if cat == "close":
                rt["auto_closed_on"] = local.date().isoformat()
            if pos is not None and abs(pos - target) <= max(tol, 1):
                continue
            rt["manual_at"] = None  # eine automatische Fahrt beendet die Übersteuerung
            delay = float(prof.get("delay_fix") or 0) + random.uniform(0, float(prof.get("delay_random") or 0))
            if cat in ("open", "close") and getattr(self.haus, "vacation", False) and prof.get("vacation_random"):
                delay += random.uniform(0, float(prof["vacation_random"]) * 60)  # Urlaub: wirkt bewohnt
            if cat == "ventilation" and "ventilation_start_no_delay" in set(prof.get("vent_options") or []):
                delay = 0
            await self._schedule_move(entity_id, target, reason, delay)
        self._persist["last_run"] = now
        today = local.date().isoformat()
        self._persist["day"] = {e: {k: v for k, v in (self._rt.get(e) or {}).items() if k in DAY_KEYS}
                                for e in self._shutters() if (self._rt.get(e) or {}).get("opened_on") in (today, None)}
        self._persist["day_date"] = today
        self._save(30)
        if self._subscribers:
            with perf.timer("status.rollwerk"):
                status = self.status()
            perf.count("meldung.rollwerk")
            perf.size("meldung.rollwerk", status)
            for cb in list(self._subscribers):
                cb(status)

    def _manual_reset(self, entity_id: str, prof: dict, rt: dict, now: float, local, pos: float | None) -> None:
        """Manuelle Übersteuerung zurücksetzen: feste Uhrzeit, nach Minuten oder in einer Stellung."""
        since = rt.get("manual_at")
        if not since:
            return
        how = set(prof.get("manual_reset") or [])
        done = None
        if "timeout" in how and now - since >= float(prof.get("reset_timeout") or 5) * 60:
            done = "Zeit abgelaufen"
        if "in_position" in how and pos is not None and abs(pos - float(prof.get("reset_position") or 100)) <= 2:
            done = "Stellung erreicht"
        if "fixed" in how:
            reset_min = _hm(prof.get("reset_time"), "00:01")
            since_local = dt_util.as_local(dt_util.utc_from_timestamp(since))
            reset_dt = local.replace(hour=reset_min // 60, minute=reset_min % 60, second=0, microsecond=0)
            if since_local < reset_dt <= local:
                done = "feste Uhrzeit"
        if done:
            rt["manual_at"] = None
            if prof.get("manual_recover"):
                rt["sent"] = None  # zurück zur aktuellen Sollstellung
            self._log("manual", f"{self._name(entity_id)}: Übersteuerung zurückgesetzt", done, entity_id)

    def _sunshine(self, prof: dict) -> bool | None:
        """Scheint die Sonne wirklich? Helligkeitssensor des Profils (ab der Grenze „Beschattung endet“), sonst Wetterlage."""
        bright = self._num(prof.get("shade_brightness_sensor")) if prof.get("shade_brightness_sensor") else None
        if bright is not None:
            return bright >= float(prof.get("shade_bright_end") or 25000)
        weather = self.hass.states.get(prof.get("forecast_entity") or self.haus.weather_entity() or "")
        if weather is None or weather.state in ("unknown", "unavailable"):
            return None
        return weather.state in ("sunny", "partlycloudy", "clear")

    # ------------------------------------------------------------ Szenen für heute
    def _scenes_active(self) -> dict[str, float]:
        return self._persist.setdefault("scenes_on", {})

    def _heat_protect(self, entity_id: str, now: float) -> str | None:
        """Hitzeschutz aus der Raumklima-Empfehlung: heißer Tag, Sonne kommt gleich aufs Fenster dieses Raums → Grund, sonst None."""
        if not self.settings.get("rw_heat_protect"):
            return None
        ctl = self._heizwerk()
        rid, _room, _auto = self.room_of(entity_id)
        if not rid or ctl is None or not hasattr(ctl, "climate_advice"):
            return None
        try:
            adv = ((ctl.climate_advice() or {}).get("rooms") or {}).get(rid)
        except Exception:  # noqa: BLE001
            return None
        if not adv or not adv.get("heat") or not adv.get("shade_from"):
            return None
        if not adv["shade_from"] <= now <= adv["shade_to"]:
            return None
        end = dt_util.as_local(dt_util.utc_from_timestamp(adv["shade_to"])).strftime("%H:%M")
        return f"Hitzeschutz bis {end} (heute bis {adv['t_max']:.0f} °C)"

    def _scene_for(self, entity_id: str, now: float) -> dict[str, Any] | None:
        """Aktive Szene, die diesen Rollladen hält (die zuletzt gestartete gewinnt)."""
        on = self._scenes_active()
        best = None
        for sc in self.settings.get("rw_scenes") or []:
            until = on.get(sc.get("id"))
            if until and until > now and entity_id in (sc.get("covers") or []):
                if best is None or float(on.get(f"{sc['id']}:t") or 0) >= float(on.get(f"{best['id']}:t") or 0):
                    best = {**sc, "until_hm": dt_util.as_local(dt_util.utc_from_timestamp(until)).strftime("%H:%M")}
        return best

    def _scenes_expire(self, now: float) -> None:
        on = self._scenes_active()
        for sid in [k for k, v in on.items() if ":" not in k and v <= now]:
            self._scene_end(sid, "Zeit abgelaufen")

    def _scene_end(self, sid: str, why: str) -> None:
        on = self._scenes_active()
        on.pop(sid, None)
        on.pop(f"{sid}:t", None)
        sc = next((x for x in self.settings.get("rw_scenes") or [] if x.get("id") == sid), None)
        for e in (sc or {}).get("covers") or []:
            rt = self._rt.setdefault(e, {})
            rt["sent"] = None        # zurück zur Sollstellung des Plans
            rt["manual_at"] = None
        self._log("shutter", f"Szene „{(sc or {}).get('name') or sid}“ beendet", f"{why} – der Plan übernimmt wieder")
        self._save()

    async def async_gate(self, entity_id: str, cmd: str, by: str | None = None) -> None:
        """Garagentor von Hand: Umschalten während der Fahrt über „Stopp“ (kurz warten, dann Gegenrichtung),
        Reaktion prüfen und einen geschluckten Befehl einmal wiederholen. Mehrfaches Tippen: der letzte Befehl gilt."""
        if cmd not in ("open", "close", "stop") or not entity_id.startswith("cover."):
            raise ValueError("unbekannt")
        if not hasattr(self, "_gate_locks"):
            self._gate_locks: dict[str, asyncio.Lock] = {}
            self._gate_want: dict[str, int] = {}
        token = self._gate_want.get(entity_id, 0) + 1
        self._gate_want[entity_id] = token
        lock = self._gate_locks.setdefault(entity_id, asyncio.Lock())
        name = self._name(entity_id) if hasattr(self, "_name") else entity_id
        svc = {"open": "open_cover", "close": "close_cover", "stop": "stop_cover"}[cmd]
        async with lock:
            if self._gate_want.get(entity_id) != token:
                return  # inzwischen anders entschieden
            st = self.hass.states.get(entity_id)
            features = int((st.attributes.get("supported_features") if st else 0) or 0)
            moving = st is not None and st.state in ("opening", "closing")
            reverse = moving and ((cmd == "close" and st.state == "opening") or (cmd == "open" and st.state == "closing"))
            if reverse and features & 8:
                await self._call("cover", "stop_cover", {"entity_id": entity_id})
                await asyncio.sleep(GATE_STOP_WAIT)
                if self._gate_want.get(entity_id) != token:
                    return
            if cmd == "stop":
                await self._call("cover", "stop_cover", {"entity_id": entity_id})
                return
            for attempt in (1, 2):
                before = self.hass.states.get(entity_id)
                b_key = (before.state, before.attributes.get("current_position")) if before else None
                await self._call("cover", svc, {"entity_id": entity_id})
                if await self._gate_reacted(entity_id, cmd, b_key, token):
                    if attempt == 2:
                        self.log.add("cover", f"{name}: Befehl wiederholt",
                                     f"Der Antrieb hat auf „{'Öffnen' if cmd == 'open' else 'Schließen'}“ erst beim zweiten Mal reagiert.", module="rollwerk")
                    return
                if self._gate_want.get(entity_id) != token:
                    return
            self.log.add("cover", f"{name} reagiert nicht",
                         f"„{'Öffnen' if cmd == 'open' else 'Schließen'}“ zweimal gesendet ({by or 'von Hand'}) – keine Bewegung gemeldet. Antrieb, Funk bzw. Strom prüfen.", module="rollwerk")

    async def _gate_reacted(self, entity_id: str, cmd: str, before: tuple | None, token: int) -> bool:
        """Hat das Tor reagiert? Zustand oder Stellung ändert sich bzw. Fahrt in die gewünschte Richtung."""
        want_move, want_end = ("opening", "open") if cmd == "open" else ("closing", "closed")
        if before and before[0] == want_end:
            return True  # meldet schon das Ziel – nicht prüfbar (Aqara meldet „zu“ teils falsch), nicht wiederholen
        loops = max(1, int(GATE_CHECK_S / 0.25))
        for _ in range(loops):
            st = self.hass.states.get(entity_id)
            if st is not None:
                key = (st.state, st.attributes.get("current_position"))
                if st.state == want_move or (key != before and st.state not in ("unavailable", "unknown")):
                    return True
            if self._gate_want.get(entity_id) != token:
                return True
            await asyncio.sleep(0.25)
        return False

    async def async_scene(self, sid: str, on: bool, by: str | None = None) -> None:
        """Szene starten (hält die Rollläden bis zur Uhrzeit) bzw. vorzeitig beenden."""
        sc = next((x for x in self.settings.get("rw_scenes") or [] if x.get("id") == sid), None)
        if sc is None:
            raise ValueError("Szene nicht gefunden")
        if not on:
            self._scene_end(sid, f"beendet{f' von {by}' if by else ''}")
        else:
            local = dt_util.now()
            m = _hm(sc.get("until"), "23:00")
            until = local.replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)
            if until <= local:
                until += timedelta(days=1)
            act = self._scenes_active()
            act[sid] = until.timestamp()
            act[f"{sid}:t"] = dt_util.utcnow().timestamp()
            for e in sc.get("covers") or []:
                self._rt.setdefault(e, {})["sent"] = None
            self._log("shutter", f"Szene „{sc.get('name')}“ bis {until.strftime('%H:%M')}{' (morgen)' if until.date() != local.date() else ''}",
                      f"{len(sc.get('covers') or [])} Rollläden auf {int(sc.get('pos') or 0)} %{f' · {by}' if by else ''}")
            self._save()
        await self.async_evaluate()

    # ------------------------------------------------------------ Aus Handkorrekturen lernen
    LEARN_DAYS = 21       # Rückblick in Tagen
    LEARN_MIN_DAYS = 4    # so viele verschiedene Tage mit derselben Korrektur
    LEARN_MIN_DIFF = 15   # mindestens so viele Minuten früher als geplant

    def _learn_note(self, entity_id: str, prof: dict, rt: dict, last: float, pos: float, local, now_min: int) -> None:
        """Von Hand morgens geöffnet, bevor Rollwerk öffnen wollte – bzw. abends geschlossen, bevor es schließen wollte."""
        if not self.settings.get("rw_learn", True) or (self.covers.get(entity_id) or {}).get("auto") is False:
            return
        today = local.date().isoformat()
        kind = None
        if last <= 30 and pos >= 70 and 4 * 60 <= now_min <= 11 * 60 + 30 and rt.get("opened_on") != today:
            kind, plan_key = "up", "open"
        elif last >= 70 and pos <= 30 and 14 * 60 <= now_min <= 23 * 60 + 59 and rt.get("closed_on") != today:
            kind, plan_key = "down", "close"
        if kind is None:
            return
        plan = self.predict(prof, 0).get(plan_key)
        if plan is None or plan - now_min < self.LEARN_MIN_DIFF:
            return
        pid = (self.covers.get(entity_id) or {}).get("profile") or "standard"
        free = self._free_day() if kind == "up" else bool(self._free_day(prof.get("workday_tomorrow"), tomorrow=True))
        logs = [x for x in self._persist.get("learn") or [] if x[0] >= (local.date() - timedelta(days=self.LEARN_DAYS)).isoformat()]
        if not any(x[0] == today and x[1] == pid and x[2] == kind for x in logs):   # ein Eintrag je Tag, Profil und Richtung
            logs.append([today, pid, kind, int(free), now_min, plan])
        self._persist["learn"] = logs[-200:]

    def learn_suggestions(self) -> list[dict[str, Any]]:
        """Vorschläge: an mindestens 4 Tagen der letzten 3 Wochen von Hand mindestens 15 Min. früher → frühere Zeit."""
        if not self.settings.get("rw_learn", True):
            return []
        cutoff = (dt_util.now().date() - timedelta(days=self.LEARN_DAYS)).isoformat()
        dismissed = self._persist.get("learn_no") or {}
        now = dt_util.utcnow().timestamp()
        groups: dict[tuple, list] = {}
        for d, pid, kind, free, m, _plan in self._persist.get("learn") or []:
            if d >= cutoff and pid in self.profiles:
                groups.setdefault((pid, kind, int(free)), []).append(m)
        out = []
        for (pid, kind, free), mins in groups.items():
            if len(mins) < self.LEARN_MIN_DAYS:
                continue
            prof = self.profiles[pid]
            key = ("up_early" if kind == "up" else "down_early") + ("_we" if free else "")
            cur = _hm(prof.get(key), "07:00" if kind == "up" else "16:00")
            med = sorted(mins)[len(mins) // 2]
            new = (med // 5) * 5
            if cur - new < self.LEARN_MIN_DIFF:
                continue
            sid = f"{pid}:{key}"
            if float(dismissed.get(sid) or 0) > now:
                continue
            hm = lambda x: f"{x // 60:02d}:{x % 60:02d}"  # noqa: E731
            day = "am Wochenende" if free else "werktags"
            what = "geöffnet" if kind == "up" else "geschlossen"
            out.append({"id": sid, "profile": pid, "profile_name": prof.get("name") or pid, "key": key, "cur": hm(cur), "new": hm(new),
                        "days": len(mins), "kind": kind, "free": bool(free),
                        "text": f"{'Öffnen' if kind == 'up' else 'Schließen'} frühestens {hm(new)} statt {hm(cur)} ({day})",
                        "why": f"An {len(mins)} Tagen der letzten 3 Wochen {day} von Hand {what}, meist gegen {hm(med)} – Rollwerk hätte später gefahren."})
        return out

    async def async_learn(self, sid: str, accept: bool, by: str | None = None) -> None:
        sug = next((x for x in self.learn_suggestions() if x["id"] == sid), None)
        if sug is None:
            return
        if accept:
            prof = dict(self.profiles[sug["profile"]])
            prof[sug["key"]] = sug["new"]
            # späteste Zeit nie vor die früheste
            late = sug["key"].replace("_early", "_late")
            if _hm(prof.get(late), "08:00") < _hm(sug["new"], "07:00"):
                prof[late] = sug["new"]
            await self.async_save_profile(sug["profile"], prof, by=by)
            self._log("settings", f"Rollwerk lernt: {sug['text']}", f"Profil „{sug['profile_name']}“ · {sug['why']}")
            # Einträge dieser Gruppe verbrauchen
            pid, kind = sug["profile"], sug["kind"]
            self._persist["learn"] = [x for x in self._persist.get("learn") or [] if not (x[1] == pid and x[2] == kind and bool(x[3]) == sug["free"])]
        else:
            self._persist.setdefault("learn_no", {})[sid] = dt_util.utcnow().timestamp() + 30 * 86400
        self._save()
        for cb in list(self._subscribers):
            cb(self.status())

    def reset_runs(self, entity_id: str) -> None:
        """Wartung erledigt (Gurt/Lager geprüft): Fahrzeiten neu messen, die heutige Fahrzeit wird die neue Grundlage."""
        cal = self._calst(entity_id)
        cal["runs"] = []
        cal.pop("slow_note", None)
        cal["serviced_at"] = dt_util.utcnow().timestamp()
        self._save()

    def slow_covers(self) -> list[dict[str, Any]]:
        """Rollläden, die deutlich langsamer fahren als anfangs (für die Wartung)."""
        out = []
        for e in self._shutters():
            cal = self._calst(e)
            st = run_stats(cal.get("runs") or [])
            slow = [d for d in ("down", "up") if st[d]["slow"]]
            if slow:
                d = st[slow[0]]
                out.append({"entity": e, "name": self._name(e), "area": self._area(e), "count": int(cal.get("count") or 0),
                            "text": f"{'Ab' if slow[0] == 'down' else 'Auf'}: jetzt {d['now']:.0f} s statt anfangs {d['base']:.0f} s – Gurt, Lager oder Behang prüfen"})
        return out

    def _note_move(self, entity_id: str, pos: float | None, why: str, by: str) -> None:
        """Letzte Fahrt je Rollladen merken (für die Kachel: „07:15 ↑ Morgens öffnen“), übersteht Neustarts."""
        before = self._pos(entity_id) if by == "auto" else None  # für „Rückgängig“
        self._persist.setdefault("last", {})[entity_id] = {
            "at": dt_util.utcnow().timestamp(), "pos": None if pos is None else round(float(pos)), "why": why, "by": by,
            "from": None if before is None else round(float(before))}

    def _device_health(self, entity_id: str) -> dict[str, Any] | None:
        """Batterie und Funk am Gerät des Rollladens (nur wenn vorhanden); Sensoren alle 10 Minuten neu suchen."""
        now = dt_util.utcnow().timestamp()
        cache = getattr(self, "_dev_cache", None)
        if cache is None or now - cache[0] > 600:
            cache = self._dev_cache = (now, {})
        found = cache[1].get(entity_id)
        if found is None:
            reg = er.async_get(self.hass)
            entry = reg.async_get(entity_id)
            found = {"battery": None, "signal": []}
            if entry is not None and entry.device_id:
                for e in er.async_entries_for_device(reg, entry.device_id):
                    if e.domain != "sensor" or e.disabled_by is not None:
                        continue
                    dc = getattr(e, "device_class", None) or getattr(e, "original_device_class", None)
                    if dc == "battery" or (dc is None and "battery" in e.entity_id):
                        found["battery"] = found["battery"] or e.entity_id
                    elif dc == "signal_strength" or e.entity_id.endswith(("_rssi", "_rssi_device", "_signal_strength", "_linkquality")):
                        found["signal"].append(e.entity_id)
            cache[1][entity_id] = found
        out = {}
        if found["battery"]:
            st = self.hass.states.get(found["battery"])
            try:
                out["battery"] = round(float(st.state)) if st is not None else None
            except (TypeError, ValueError):
                out["battery"] = 5 if st is not None and st.state == "on" else None  # binärer Sensor „Batterie schwach“
        sig = geraet.best_signal(self.hass, found["signal"])
        if sig is not None:
            val, dbm = sig
            out["signal"] = round(val)
            out["weak"] = val < -85 if dbm else val < 30  # dBm (bester Wert beider Richtungen) bzw. Zigbee-Linkqualität
        return out or None

    async def _schedule_move(self, entity_id: str, target: int, reason: str, delay: float) -> None:
        async def go(_now=None) -> None:
            self._rt.setdefault(entity_id, {})["moved_at"] = dt_util.utcnow().timestamp()
            self._note_move(entity_id, target, reason, "auto")
            await self._move(entity_id, target)
            pos_now = self._pos(entity_id)
            self._log("shutter", f"{self._name(entity_id)} {'auf' if target >= 100 else 'zu' if target == 0 else f'auf {target} %'}",
                      f"{reason}{f' · vorher {pos_now:.0f} %' if pos_now is not None else ''}", entity_id)
        if delay <= 0:
            await go()
        else:
            async_call_later(self.hass, delay, go)

    # ------------------------------------------------------------ Tagesleiste
    def _sun_track(self) -> list[tuple[int, float, float]] | None:
        """Sonnenstand heute alle 10 Minuten (Minute, Azimut, Höhe) – aus dem Standort von Home Assistant."""
        today = dt_util.now().date()
        if self._track_cache and self._track_cache[0] == today:
            return self._track_cache[1]
        track = None
        try:
            from homeassistant.helpers.sun import get_astral_location  # noqa: PLC0415

            location, elevation = get_astral_location(self.hass)
            start = dt_util.start_of_local_day()
            track = []
            for m in range(0, 1440, 10):
                when = start + timedelta(minutes=m)
                track.append((m, float(location.solar_azimuth(when, elevation)), float(location.solar_elevation(when, elevation))))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Sonnenbahn nicht berechenbar: %s", err)
        self._track_cache = (today, track)
        return track

    def _sun_fns(self, offset: int = 0):
        """Sonnenhöhe und -richtung als Funktion der Minute (Ortszeit) an einem Tag – Standort aus Home Assistant."""
        day = dt_util.now().date() + timedelta(days=offset)
        cache = getattr(self, "_sunfn_cache", {})
        if day in cache:
            return cache[day]
        fns = (None, None)
        try:
            from homeassistant.helpers.sun import get_astral_location  # noqa: PLC0415

            location, height = get_astral_location(self.hass)
            start = dt_util.start_of_local_day(day)
            memo: dict[float, tuple[float, float]] = {}

            def at(m: float) -> tuple[float, float]:
                key = round(m, 3)
                if key not in memo:
                    when = start + timedelta(minutes=m)
                    memo[key] = (float(location.solar_elevation(when, height)), float(location.solar_azimuth(when, height)))
                return memo[key]

            fns = (lambda m: at(m)[0], lambda m: at(m)[1])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Sonnenstand nicht berechenbar: %s", err)
        self._sunfn_cache = {k: v for k, v in cache.items() if k >= dt_util.now().date()} | {day: fns}
        return fns

    def predict(self, prof: dict, offset: int = 0) -> dict[str, int | None]:
        """Öffnen/Stufe 1/Schließen (Minute) eines Profils heute (0) bzw. morgen (1) – wie die Steuerung entscheidet."""
        key = ("p", offset, dt_util.now().date().isoformat(), repr(sorted(prof.items(), key=lambda kv: kv[0])),
               self._free_day(), self._free_day(tomorrow=True))
        if key not in self._tl_cache:
            up, down = self._windows(prof, offset)
            if offset and prof.get("time_mode") == "calendar":
                self._tl_cache[key] = {"open": None, "close": None, "stage1": None}
            else:
                elev, azim = self._sun_fns(offset)
                self._tl_cache[key] = predict_open_close(prof, up, down, elev, azim)
        return self._tl_cache[key]

    def cover_times(self, entity_id: str, now_min: int) -> dict[str, Any]:
        """Nächstes Öffnen und Schließen dieses Rollladens: Uhrzeit oder None (nicht vorhersagbar / gesperrt).

        Vergangenes zählt nicht als bevorstehend: Ist heute schon geöffnet bzw. geschlossen (oder die Zeit vorbei),
        gilt der Zeitpunkt von morgen. Gesperrt (Automatik aus, Pause, Sturm, Erzwungen) → None.
        """
        cfg = self.covers.get(entity_id) or {}
        prof = self.profile(entity_id)
        rt = self._rt.get(entity_id) or {}
        today = dt_util.now().date().isoformat()
        blocked = cfg.get("auto") is False or self._on(prof.get("force_pause")) or ((self._storm or self._hail) and cfg.get("storm", True)) \
            or any(self._on(prof.get(k)) for k in ("force_up", "force_down", "force_ventilate", "force_shading"))
        out: dict[str, Any] = {"open": None, "close": None, "stage1": None}
        if blocked:
            return out
        p0, p1 = self.predict(prof, 0), self.predict(prof, 1)

        def pick(key: str, done_key: str | None) -> dict | None:
            m = p0.get(key)
            if m is not None and m > now_min and not (done_key and rt.get(done_key) == today):
                return {"at": f"{m // 60:02d}:{m % 60:02d}", "min": m, "tomorrow": False}
            m = p1.get(key)
            return {"at": f"{m // 60:02d}:{m % 60:02d}", "min": m, "tomorrow": True} if m is not None else None

        out["open"] = pick("open", "opened_on")
        out["close"] = pick("close", "closed_on")
        out["stage1"] = pick("stage1", "stage1_on")
        # heute gesperrt: niemand zu Hause (tagsüber zu) bzw. Bewohner schläft ohne „Öffnen erlauben“
        o = out["open"]
        if o and not o["tomorrow"]:
            away = bool(getattr(self.haus, "away", False) or getattr(self.haus, "vacation", False))
            if (away and prof.get("away_mode") == "closed") or (
                    self._on(prof.get("resident_sensor")) and "allow_opening" not in set(prof.get("resident_config") or [])):
                out["open"] = None
        return out

    def shade_temp_ok(self, entity_id: str) -> bool:
        """Ist die Außentemperatur-Bedingung der Beschattung gerade erfüllt (mit Abstand/Hysterese)?

        Nur die Bedingungen, ohne die keine Beschattung startet: Außentemperatur bzw. Höchstwert der Vorhersage in der
        UND-Liste – oder in der ODER-Liste, wenn dort nur Temperaturen stehen. Kein Messwert = nicht erfüllt.
        Ohne Temperaturbedingung: keine Einschränkung. Das abendliche Schließen hängt davon nicht ab.
        """
        prof = self.profile(entity_id)
        rt = self._rt.get(entity_id) or {}
        temp_keys = {"temp2", "forecast_temp"}
        and_l = set(prof.get("shade_start_and") or [])
        or_l = set(prof.get("shade_start_or") or [])
        need = (and_l & temp_keys) | (or_l if or_l and or_l <= temp_keys else set())
        if not need:
            return True
        fc = self._fc.get(prof.get("forecast_entity") or self.haus.weather_entity() or "") or {}
        temp2 = self._num(prof.get("temp2_sensor")) if prof.get("temp2_sensor") else self.haus.outside_air()[0]
        values = {"temp2": temp2, "forecast_temp": fc.get("tmax")}
        start, end = shade_conditions(values, prof)
        active = bool(rt.get("shading"))

        def ok(k: str) -> bool:
            if k == "forecast_temp" and prof.get("forecast_temp") is None:
                return True
            if values.get(k) is None:
                return False
            return (not end.get(k)) if active else bool(start.get(k))

        hits = [ok(k) for k in need]
        return all(hits) if need & and_l else any(hits)

    SUNNY = ("sunny", "partlycloudy", "clear")

    def shade_likely(self, entity_id: str) -> bool:
        """Findet heute wirklich Beschattung statt? Läuft sie gerade – oder passen Außentemperatur und Wetter.

        Wetter: Wetterlage der Tagesvorhersage (sonst die aktuelle); mit Wetter-Bedingung im Profil genau diese,
        sonst sonnig/teils bewölkt. Ohne Wetterangabe keine Beschattung vortäuschen.
        """
        prof = self.profile(entity_id)
        rt = self._rt.get(entity_id) or {}
        if "shading" not in set(prof.get("features") or []):
            return False
        if rt.get("shading"):
            return True
        if not self.shade_temp_ok(entity_id):
            return False
        ent = prof.get("forecast_entity") or self.haus.weather_entity() or ""
        weather = self.hass.states.get(ent)
        cond = (self._fc.get(ent) or {}).get("condition") or (weather.state if weather is not None else None)
        if not cond or cond in ("unknown", "unavailable"):
            return False
        wanted = prof.get("weather_conditions") or []
        return cond in wanted if wanted else cond in self.SUNNY

    def timeline(self, pid: str) -> dict[str, Any]:
        """Voraussichtlicher Tag eines Profils: öffnen, Beschattung (möglich), schließen."""
        prof = {**PROFILE_DEFAULTS, **(self.profiles.get(pid) or {})}
        key = (pid, dt_util.now().date().isoformat(), repr(sorted(prof.items(), key=lambda kv: kv[0])), self._free_day(), self._free_day(tomorrow=True))
        if key in self._tl_cache:
            return self._tl_cache[key]
        feats = set(prof.get("features") or [])
        track = self._sun_track()
        up, down = self._windows(prof)
        approx = False  # Zeiten mit Helligkeit sind nicht vorhersagbar und kommen als None
        two = bool(prof.get("close_stage1")) and "down" in feats
        pred = self.predict(prof, 0)
        open_at, close_at, stage1 = pred["open"], pred["close"], pred["stage1"]
        shade: list[list[int]] = []
        if "shading" in feats and track:
            lo, hi = open_at if open_at is not None else 0, close_at if close_at is not None else 1440
            seg = None
            for m, az, el in track:
                cond = shade_conditions({"azimuth": az, "elevation": el}, prof)[0]
                ok = lo <= m < hi and cond.get("azimuth") and cond.get("elevation")
                if ok and seg is None:
                    seg = [m, m + 10]
                elif ok:
                    seg[1] = m + 10
                elif seg is not None:
                    shade.append(seg)
                    seg = None
            if seg is not None:
                shade.append(seg)

        def hm(m: int | None) -> str | None:
            return None if m is None else f"{min(m, 1439) // 60:02d}:{min(m, 1439) % 60:02d}"

        out = {"open": hm(open_at), "close": hm(close_at), "shade": [[hm(a), hm(b)] for a, b in shade], "approx": approx,
               "stage1": hm(stage1), "stage1_min": stage1, "stage1_pos": prof.get("pos_stage1") if two else None,
               "open_min": open_at, "close_min": close_at, "shade_min": shade, "sun": track is not None}
        if len(self._tl_cache) > 50:
            self._tl_cache.clear()
        self._tl_cache[key] = out
        return out

    @staticmethod
    def next_event(tl: dict[str, Any], now_min: int) -> str | None:
        events = []
        if tl.get("open_min") is not None:
            events.append((tl["open_min"], "öffnet"))
        for a, b in tl.get("shade_min") or []:
            events += [(a, "Beschattung möglich"), (b, "Beschattung endet")]
        if tl.get("stage1_min") is not None:
            events.append((tl["stage1_min"], f"Stufe 1 auf {int(tl.get('stage1_pos') or 50)} %"))
        if tl.get("close_min") is not None:
            events.append((tl["close_min"], "schließt"))
        for m, what in sorted(events):
            if m > now_min:
                return f"{'ca. ' if tl.get('approx') else ''}{m // 60:02d}:{m % 60:02d} {what}"
        return None

    # ------------------------------------------------------------ Fürs Panel
    # ------------------------------------------------------------ Kalibrierung
    def _calst(self, entity_id: str) -> dict[str, Any]:
        return self._persist.setdefault("cal", {}).setdefault(entity_id, {})

    @callback
    def _on_cover(self, event: Event) -> None:
        """Fahrten messen (öffnet/schließt → Halt), Endlagen und Teilfahrten zählen – ohne die Steuerung anzustoßen."""
        entity_id = event.data.get("entity_id")
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if not entity_id or new is None:
            return
        now = dt_util.utcnow().timestamp()
        moving = new.state in ("opening", "closing")
        if moving and entity_id not in self._moving:
            p0 = _float((old.attributes if old is not None else {}).get("current_position")) if old is not None else None
            self._moving[entity_id] = (now, p0, new.state)
            return
        if moving or new.state in BAD:
            return
        start = self._moving.pop(entity_id, None)
        pos = _float(new.attributes.get("current_position"))
        if pos is None:
            pos = 100.0 if new.state == "open" else 0.0 if new.state == "closed" else None
        if pos is None:
            return
        old_pos = _float((old.attributes if old is not None else {}).get("current_position")) if old is not None else None
        if start is None and (old_pos is None or abs(old_pos - pos) < 1):
            return  # keine Fahrt (nur Attribut aktualisiert)
        cal = self._calst(entity_id)
        cal["count"] = int(cal.get("count") or 0) + 1   # Fahrten gesamt (für die Wartung)
        cal.setdefault("count_since", now)
        if pos <= 0.5 or pos >= 99.5:
            cal["full_at"] = now
            cal["partial"] = 0
        else:
            cal["partial"] = int(cal.get("partial") or 0) + 1
        if start is not None:
            est = run_estimate(now - start[0], start[1], pos)
            if est:
                cal.setdefault("runs", []).append([round(now), est[0], est[1]])
                del cal["runs"][:-MAX_RUNS]
                st = run_stats(cal["runs"])
                if st[est[0]]["slow"] and not cal.get("slow_note"):
                    cal["slow_note"] = now
                    d = st[est[0]]
                    self._log("shutter", f"{self._name(entity_id)} fährt langsamer",
                              f"{'Ab' if est[0] == 'down' else 'Auf'}: jetzt {d['now']:.0f} s statt anfangs {d['base']:.0f} s – Gurt, Lager oder Behang prüfen", entity_id)
                elif not st["down"]["slow"] and not st["up"]["slow"]:
                    cal.pop("slow_note", None)
        self._save(30)

    async def _hm_master(self, entity_id: str) -> tuple[str | None, int | None, dict | None]:
        """Homematic-Rollladenkanal finden und sein MASTER-Paramset lesen: (Adresse, Kanal, Paramset)."""
        from .hmlinks import HM_DOMAIN, HmLinks, entity_channel  # noqa: PLC0415
        links = getattr(self, "_hml", None) or HmLinks(self.hass)
        self._hml = links
        has = getattr(self.hass.services, "has_service", None)
        if not (has and has(HM_DOMAIN, "get_paramset")):
            return None, None, None
        addr = links.addr(entity_id)
        if not addr:
            return None, None, None
        known = (self._calhm.get(entity_id) or {}).get("channel")
        entry = er.async_get(self.hass).async_get(entity_id)
        first = entity_channel(getattr(entry, "unique_id", None), addr)
        order = [c for c in [known, 3, (first - 1) if first else None, first, 4, 1, 2, 5, 6, 7, 8, 9, 10] if c is not None]
        seen = set()
        for ch in order:
            if ch in seen:
                continue
            seen.add(ch)
            try:
                res = await self.hass.services.async_call(HM_DOMAIN, "get_paramset", {"device_address": addr, "channel": ch, "paramset_key": "MASTER"},
                                                          blocking=True, return_response=True)
            except Exception:  # noqa: BLE001 - Kanal gibt es nicht
                continue
            if parse_master(res):
                return addr, ch, res
        return addr, None, None

    async def async_cal_read(self, entity_id: str) -> dict[str, Any]:
        """Werte des Aktors lesen (Homematic IP) und merken."""
        addr, ch, ms = await self._hm_master(entity_id)
        info = parse_master(ms) if ms else None
        self._calhm[entity_id] = {"addr": addr, "channel": ch, "dev": info, "at": dt_util.utcnow().timestamp(),
                                  "error": None if info or not addr else "Kein Rollladenkanal mit Fahrzeiten gefunden"}
        return self.cal_info(entity_id)

    def cal_info(self, entity_id: str) -> dict[str, Any]:
        """Kalibrierung eines Rollladens: Aktor-Werte, gemessene Fahrzeiten, Endlagen, Teilfahrten, letzte Kalibrierfahrt."""
        cal = self._calst(entity_id)
        hm = self._calhm.get(entity_id) or {}
        stats = run_stats(cal.get("runs") or [])
        dev = dict(hm.get("dev") or {}) if hm.get("dev") else None
        if dev:
            # Einheit plausibel? Liegt der Aktor-Wert etwa beim Zehnfachen der Messung, sind es Hundertstel statt Zehntel Sekunden.
            for d in ("down", "up"):
                m = stats[d]["now"]
                if dev.get(d) and m and 7 <= dev[d] / m <= 13:
                    dev[d] = round(dev[d] / 10, 1)
            dev.pop("raw", None)
        rt = self._rt.get(entity_id) or {}
        now = dt_util.utcnow().timestamp()
        s = self.settings
        due = cal_due(now, cal, float(s.get("rw_cal_days") or 0), int(s.get("rw_cal_runs") or 0))
        return {"hm": bool(hm.get("addr")), "read_at": hm.get("at"), "error": hm.get("error"), "dev": dev, "runs": stats,
                "full_at": cal.get("full_at"), "partial": int(cal.get("partial") or 0), "cal_at": cal.get("cal_at"),
                "busy": rt.get("cal_busy"), "due": due, "choices": list(REF_RUN_CHOICES)}

    async def async_cal_set(self, entity_id: str, ref_runs: int, by: str | None = None) -> dict[str, Any]:
        """Referenzfahrt am Aktor einstellen (Homematic IP): nach so vielen Fahrten einmal ganz durchfahren (0 = nie)."""
        from .hmlinks import HM_DOMAIN  # noqa: PLC0415
        hm = self._calhm.get(entity_id) or {}
        if not hm.get("channel"):
            await self.async_cal_read(entity_id)
            hm = self._calhm.get(entity_id) or {}
        if not hm.get("channel"):
            raise ValueError("Kein Homematic-Rollladenkanal gefunden")
        old = (hm.get("dev") or {}).get("ref_runs")
        await self.hass.services.async_call(HM_DOMAIN, "put_paramset", {"device_address": hm["addr"], "channel": hm["channel"], "paramset_key": "MASTER",
                                                                       "paramset": {"REFERENCE_RUN_COUNTER": int(ref_runs)}}, blocking=True)
        self._log("settings", f"{self._name(entity_id)}: Referenzfahrt {'aus' if not ref_runs else f'nach {ref_runs} Fahrten'}",
                  f"am Aktor gespeichert (vorher {'aus' if not old else old}){f' · {by}' if by else ''}", entity_id)
        return await self.async_cal_read(entity_id)

    async def async_calibrate(self, entity_id: str, by: str | None = None, why: str | None = None) -> bool:
        """Kalibrierfahrt: ganz zu, ganz auf, zurück auf die vorherige Stellung. Nicht bei offener Tür, Sturm oder wenn schon unterwegs."""
        rt = self._rt.setdefault(entity_id, {})
        if rt.get("cal_busy"):
            return False
        opens, _tilted, _src = self.contacts(entity_id)
        if any(self._contact(e) for e in opens):
            self._log("shutter", f"{self._name(entity_id)}: Kalibrierung ausgelassen", "Tür offen – nicht herunterfahren", entity_id)
            return False
        if self._storm:
            return False
        before = self._pos(entity_id)
        rt["cal_busy"] = "zu"
        self._log("shutter", f"{self._name(entity_id)}: Kalibrierfahrt", (f"ganz zu, ganz auf, zurück auf {before:.0f} %" if before is not None else "ganz zu und ganz auf")
                  + (f" · {why}" if why else "") + (f" · {by}" if by else ""), entity_id)
        self.hass.async_create_task(self._async_cal_run(entity_id, before))
        return True

    async def _async_wait_pos(self, entity_id: str, target: float, timeout: float = 180) -> bool:
        import asyncio  # noqa: PLC0415
        waited = 0.0
        while waited < timeout:
            await asyncio.sleep(2)
            waited += 2
            st = self.hass.states.get(entity_id)
            pos = self._pos(entity_id)
            if pos is not None and abs(pos - target) <= 1 and (st is None or st.state not in ("opening", "closing")):
                return True
        return False

    async def _async_cal_run(self, entity_id: str, before: float | None) -> None:
        rt = self._rt.setdefault(entity_id, {})
        ok = False
        try:
            await self._call("cover", "close_cover", {"entity_id": entity_id})
            if await self._async_wait_pos(entity_id, 0):
                rt["cal_busy"] = "auf"
                await self._call("cover", "open_cover", {"entity_id": entity_id})
                ok = await self._async_wait_pos(entity_id, 100)
            if before is not None and 0.5 < before < 99.5:
                rt["cal_busy"] = "zurück"
                await self._move(entity_id, int(round(before)))
                await self._async_wait_pos(entity_id, round(before), 120)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Kalibrierfahrt %s: %s", entity_id, err)
        finally:
            rt["cal_busy"] = None
            rt["last_pos"] = self._pos(entity_id)
            cal = self._calst(entity_id)
            if ok:
                cal["cal_at"] = dt_util.utcnow().timestamp()
                cal["full_at"] = cal["cal_at"]
                cal["partial"] = 0
            self._log("shutter", f"{self._name(entity_id)}: Kalibrierfahrt {'fertig' if ok else 'abgebrochen'}",
                      "Endlagen neu abgeglichen" if ok else "Endlage nicht erreicht – Rollladen prüfen", entity_id)
            self._save(5)
            await self.async_evaluate()

    async def _cal_auto(self) -> None:
        """Automatisch kalibrieren: fällige Rollläden (Tage ohne Endlage bzw. Teilfahrten), einer nach dem anderen."""
        mode = self.settings.get("rw_cal_auto") or "off"
        if mode == "off" or any((r or {}).get("cal_busy") for r in self._rt.values()):
            return
        local = dt_util.now()
        if mode == "away":
            if not getattr(self.haus, "away", False) or not 10 <= local.hour < 17:
                return
        elif mode == "time":
            t = _hm(self.settings.get("rw_cal_time"), "11:00")
            if not 0 <= local.hour * 60 + local.minute - t < 60:
                return
        now = dt_util.utcnow().timestamp()
        for entity_id in self._shutters():
            cal = self._calst(entity_id)
            if now - float(cal.get("tried_at") or 0) < 6 * 3600 or (self.covers.get(entity_id) or {}).get("auto") is False:
                continue
            why = cal_due(now, cal, float(self.settings.get("rw_cal_days") or 0), int(self.settings.get("rw_cal_runs") or 0))
            if why:
                cal["tried_at"] = now
                if await self.async_calibrate(entity_id, why=why):
                    return

    def status(self) -> dict[str, Any]:
        def hm(minutes: int | None) -> str | None:
            return None if minutes is None else f"{minutes // 60:02d}:{minutes % 60:02d}"

        azimuth, elevation = self._sun()
        covers = {}
        local = dt_util.now()
        now_min = local.hour * 60 + local.minute
        timelines = {pid: self.timeline(pid) for pid in self.profiles}
        for entity_id in self._shutters():
            rt = self._rt.get(entity_id) or {}
            cfg = self.covers.get(entity_id) or {}
            prof = self.profile(entity_id)
            up, down = self._windows(prof)
            info = rt.get("shade_info") or {}
            contacts = self.contacts(entity_id)
            room = self.room_of(entity_id)
            covers[entity_id] = {
                "area": self._area(entity_id),
                "profile": cfg.get("profile") or "standard",
                "target": rt.get("target"), "reason": rt.get("reason"), "cat": rt.get("cat"),
                "day": rt.get("day"), "shading": bool(rt.get("shading")),
                "shade_start": info.get("start"), "shade_end": info.get("end"),
                "blocked": rt.get("blocked"),
                "manual": bool(rt.get("manual_at")),
                "contact_open": any(self._contact(e) for e in contacts[0]),
                "contact_tilted": any(self._contact(e) for e in contacts[1]),
                "contacts": {"open": contacts[0], "tilted": contacts[1], "src": contacts[2]},
                "room": {"id": room[0], "name": (room[1] or {}).get("name"), "auto": room[2]} if room[0] else None,
                "room_temp": self.room_temp(entity_id),
                "resident": self._on(prof.get("resident_sensor")) if prof.get("resident_sensor") else None,
                "up": [hm(up[0]), hm(up[1])] if up else None,
                "down": [hm(down[0]), hm(down[1])] if down else None,
                "opened_today": rt.get("opened_on") == dt_util.now().date().isoformat(),
                # Sonne scheint gerade aufs Fenster: Fensterrichtung des Profils, Sonne über dem Horizont – und sie scheint wirklich
                "sun_on": (azimuth is not None and elevation is not None and elevation > 2
                           and _in_azimuth(float(azimuth), float(prof.get("azimuth_start") if prof.get("azimuth_start") is not None else 95),
                                           float(prof.get("azimuth_end") if prof.get("azimuth_end") is not None else 265))
                           and self._sunshine(prof) is True),
                "last": (self._persist.get("last") or {}).get(entity_id),
                "times": self.cover_times(entity_id, now_min),
                "shade_temp_ok": self.shade_temp_ok(entity_id),
                "shade_likely": self.shade_likely(entity_id),
                "want": rt.get("blocked_target") if rt.get("blocked") else rt.get("target"),
                "dev": self._device_health(entity_id),
                "scene": (lambda sc: {"id": sc["id"], "name": sc["name"], "until": sc["until_hm"]} if sc else None)(self._scene_for(entity_id, dt_util.utcnow().timestamp())),
                "cal": (lambda c, st: {"busy": (self._rt.get(entity_id) or {}).get("cal_busy"), "partial": int(c.get("partial") or 0),
                                       "full_at": c.get("full_at"), "cal_at": c.get("cal_at"),
                                       "down": st["down"]["now"], "up": st["up"]["now"],
                                       "slow": [d for d in ("down", "up") if st[d]["slow"]], "base": {d: st[d]["base"] for d in ("down", "up")},
                                       "count": int(c.get("count") or 0), "count_since": c.get("count_since"), "n_runs": st["down"]["n"] + st["up"]["n"]})(
                    self._calst(entity_id), run_stats(self._calst(entity_id).get("runs") or [])),
                # „Als Nächstes“: Beschattung nur, wenn sie heute wirklich zu erwarten ist
                "next": self.next_event(
                    (lambda tl: tl if self.shade_likely(entity_id) else {**tl, "shade_min": []})(timelines.get(cfg.get("profile") or "standard") or {}),
                    now_min) if cfg.get("auto", True) else None,
            }
        return {
            "covers": covers,
            "gates": self.gates_status(),
            "sun": {"azimuth": azimuth, "elevation": elevation},
            "gust": self._gust, "storm": self._storm, "hail": self._hail,
            "storm_kmh": self.haus.settings.get("storm_kmh") or 70,
            "free_day": self._free_day(),
            "forecast": self._fc,
            "timelines": {pid: {k: v for k, v in tl.items() if not k.endswith("_min")} for pid, tl in timelines.items()},
            "away": bool(getattr(self.haus, "away", False)), "vacation": bool(getattr(self.haus, "vacation", False)),
            "scenes_on": {k: dt_util.as_local(dt_util.utc_from_timestamp(v)).strftime("%H:%M") for k, v in self._scenes_active().items()
                          if ":" not in k and v > dt_util.utcnow().timestamp()},
            "learn": self.learn_suggestions(),
        }
