"""WebSocket-Befehle für das Hauswerk-Panel."""
from __future__ import annotations

import json

from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

import logging

from .const import MODULE_CLEAN, MODULE_NETWORK, MODULE_PRINT, MODULE_SECURITY, MODULE_SERVICES
from .const import DOMAIN, HOUSE_KEYS, LOG_DAYS, MODULE_GARDEN, MODULE_HEATING, MODULE_HOUSE, MODULE_LIGHT, MODULE_LOG, MODULE_POWER, MODULE_SHUTTER
from .logic import MODES, TYPE_DEFAULTS, TYPE_FLOOR, TYPE_RADIATOR, block_conflicts, parse_hm, status_delta

_LOGGER = logging.getLogger(__name__)
from homeassistant.util import dt as dt_util  # noqa: E402


def _hm(value: Any) -> str:
    """'HH:MM' (Sekunden, wie manche Geräte sie mitschicken, werden abgeschnitten)."""
    try:
        total = parse_hm(value)
    except (ValueError, AttributeError) as err:
        raise vol.Invalid(f"Ungültige Uhrzeit: {value}") from err
    return f"{total // 60:02d}:{total % 60:02d}"


def _opt(validator):
    return vol.Any(None, validator)


TEMP = vol.All(vol.Coerce(float), vol.Range(min=5, max=30))
ENTITY = vol.All(str, vol.Match(r"^[a-z0-9_]+\.[a-z0-9_]+$"))
ENTITY_LIST = vol.All([ENTITY], vol.Length(max=20))
SENSOR = vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))
# Benachrichtigungskanal (siehe core.Haus.send)
CHANNEL = vol.All(str, vol.Match(
    r"^(ha|bell|svc:[a-z0-9_]+|ent:notify\.[a-z0-9_]+|tts:tts\.[a-z0-9_]+\|media_player\.[a-z0-9_]+|sat:assist_satellite\.[a-z0-9_]+)$"))
CHANNELS = vol.All([CHANNEL], vol.Length(max=12))
MINUTES = vol.All(vol.Coerce(int), vol.Range(min=0, max=240))
NOTIFY_MODE = vol.Any(bool, vol.In(["off", "log", "normal", "important"]))

BLOCK_SCHEMA = vol.Schema(
    {
        vol.Required("start"): _hm,
        vol.Required("end"): _hm,
        vol.Optional("days", default=[0, 1, 2, 3, 4, 5, 6]): [vol.All(vol.Coerce(int), vol.Range(min=0, max=6))],
        vol.Optional("temp"): _opt(TEMP),
        # Art: comfort (Standard; Komfortwert oder eigene Temperatur) oder eco (ausdrücklich Eco)
        vol.Optional("kind"): vol.In(["comfort", "eco"]),
    },
    extra=vol.REMOVE_EXTRA,
)


def _schedule_error(connection, msg, blocks: list[dict]) -> bool:
    """Zeitfenster prüfen: keine Überschneidungen, Beginn ≠ Ende. True = Fehler gemeldet."""
    problems = block_conflicts(blocks or [])
    if problems:
        connection.send_error(msg["id"], "schedule_conflict", "; ".join(p["text"] for p in problems[:3]))
        return True
    return False

ROOM_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): _opt(str),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Required("type"): vol.In([TYPE_RADIATOR, TYPE_FLOOR]),
        vol.Optional("icon"): _opt(str),
        vol.Optional("enabled", default=True): bool,
        vol.Optional("allow_manual", default=True): bool,
        vol.Optional("homeward"): bool,
        vol.Optional("climates", default=[]): ENTITY_LIST,
        vol.Optional("windows", default=[]): ENTITY_LIST,
        vol.Optional("temp_sensor"): _opt(str),
        vol.Optional("humidity_sensor"): _opt(str),
        vol.Optional("comfort", default=21.0): TEMP,
        vol.Optional("eco", default=18.0): TEMP,
        vol.Optional("window_delay"): _opt(vol.All(vol.Coerce(int), vol.Range(min=0, max=7200))),
        vol.Optional("resume_delay"): _opt(vol.All(vol.Coerce(int), vol.Range(min=0, max=3600))),
        vol.Optional("pause_mode"): _opt(vol.In(["frost", "off"])),
        vol.Optional("lead_min"): _opt(vol.All(vol.Coerce(int), vol.Range(min=0, max=600))),
        vol.Optional("max_setback"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0, max=15))),
        vol.Optional("compensation"): _opt(bool),
        vol.Optional("schedule", default=[]): vol.All([BLOCK_SCHEMA], vol.Length(max=50)),
        # Komfort/Eco aus Helfer-Entitäten
        vol.Optional("comfort_entity"): _opt(ENTITY),
        vol.Optional("eco_entity"): _opt(ENTITY),
        # Präsenzmelder
        vol.Optional("presence_sensor"): _opt(ENTITY),
        vol.Optional("presence_mode", default="plan"): vol.In(["plan", "always"]),
        vol.Optional("presence_on"): _opt(MINUTES),
        vol.Optional("presence_off"): _opt(MINUTES),
        # Feinregelung
        vol.Optional("min_instead_of_off", default=False): bool,
        vol.Optional("off_above"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0, max=5))),
        vol.Optional("aggressive_range"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0, max=5))),
        vol.Optional("aggressive_offset"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0, max=5))),
        vol.Optional("calibration", default=False): bool,
        vol.Optional("valve_control", default=False): bool,
        vol.Optional("valve_diff"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0.2, max=5))),
        vol.Optional("valve_max"): _opt(vol.All(vol.Coerce(float), vol.Range(min=10, max=100))),
        # Vorheizen: feste Vorlaufzeit oder lernend
        vol.Optional("preheat_mode"): _opt(vol.In(["fixed", "smart", "off"])),
        # Gemeinsamer Heizplan (leer = eigener Plan des Raums)
        vol.Optional("plan_id"): _opt(str),
        vol.Optional("preheat_max"): _opt(vol.All(vol.Coerce(int), vol.Range(min=10, max=600))),
        # Zeitplan aus Home Assistant statt eigenem Heizplan
        vol.Optional("schedule_entity"): _opt(ENTITY),
        vol.Optional("presence_schedule"): _opt(ENTITY),
        # Fenster-Temperatur je Raum (leer = Frostschutz)
        vol.Optional("window_temp"): _opt(TEMP),
        # Manuelle Änderungen getrennt nach Herkunft
        vol.Optional("manual_device"): _opt(bool),
        vol.Optional("manual_ui"): _opt(bool),
        # Fester Ausgleich und selbst gewählte Kalibrier-/Ventil-Entitäten
        vol.Optional("target_offset"): _opt(vol.All(vol.Coerce(float), vol.Range(min=-5, max=5))),
        vol.Optional("calibration_entities", default=[]): ENTITY_LIST,
        vol.Optional("valve_entities", default=[]): ENTITY_LIST,
        # Fenster ohne Kontakt: Temperatursturz erkennen
        vol.Optional("window_detect"): _opt(bool),
        vol.Optional("window_detect_drop"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0.3, max=5))),
        vol.Optional("window_detect_min"): _opt(vol.All(vol.Coerce(int), vol.Range(min=5, max=60))),
        # Nach dem Duschen nachheizen (Minuten, 0 = aus) ab einem Feuchte-Anstieg in Prozentpunkten
        vol.Optional("shower_boost"): _opt(vol.All(vol.Coerce(int), vol.Range(min=0, max=120))),
        vol.Optional("use"): _opt(vol.In(["wohnen", "schlafen", "kind", "bad", "kueche", "buero", "flur"])),
        vol.Optional("vent_rh"): _opt(vol.All(vol.Coerce(int), vol.Range(min=0, max=95))),
        vol.Optional("co2_sensor"): _opt(str),
        vol.Optional("vent_morning"): _opt(bool),
        vol.Optional("vent_night"): _opt(bool),
        vol.Optional("setup_skip"): vol.All([vol.All(str, vol.Length(max=40))], vol.Length(max=20)),
        # Kamin im Raum: vorhanden; optional ein Signal „in Betrieb“ (Schalter, Binärsensor, Ofen-/Rohrtemperatur, Leistung)
        vol.Optional("fireplace"): _opt(bool),
        vol.Optional("sun_dir"): _opt(vol.All(vol.Coerce(int), vol.Range(min=-1, max=359))),
        # Hinweis „Heizkörper bleibt kalt“ für diesen Raum (aus = keine Meldung, kein Hinweis, keine Entlüften-Aufgabe)
        vol.Optional("cold_watch"): _opt(bool),
        vol.Optional("emerg_watch"): _opt(bool),
        vol.Optional("child_lock"): _opt(bool),
        # Fensterpause der CCU überlassen, wenn der Fensterkontakt direkt mit dem Thermostat verknüpft ist (Standard an)
        vol.Optional("window_ccu"): _opt(bool),
        vol.Optional("fireplace_entity"): _opt(ENTITY),
        vol.Optional("shower_rise"): _opt(vol.All(vol.Coerce(float), vol.Range(min=3, max=40))),
        # Weitere Geräte nur zur Anzeige (z. B. Heizkörper-Thermostat oder Stellantrieb neben dem Wandthermostat)
        vol.Optional("show_entities", default=[]): ENTITY_LIST,
        # Wandthermostat und Heizkörper-Thermostate gekoppelt (z. B. Homematic IP): nur das Wandthermostat stellen
        vol.Optional("pair_mode"): _opt(vol.In(["auto", "off"])),
        # Mischbetrieb: diese Heizkörper-Thermostate helfen der Fußbodenheizung nur nach (ab assist_diff °C unter Soll)
        vol.Optional("assist_entities", default=[]): ENTITY_LIST,
        # Heizkörper-Thermostate, die Hauswerk selbst stellt, obwohl ein Wandthermostat im Raum ist
        vol.Optional("pair_exclude", default=[]): ENTITY_LIST,
        vol.Optional("assist_diff"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0.2, max=3))),
    },
    extra=vol.REMOVE_EXTRA,
)

WIDGET_TYPES = ["vent", "light", "heat", "presence", "weather", "rooms", "shortcuts", "windows", "schedule", "report", "values", "forecast",
                "hints", "power", "shutters", "rwnext", "energy", "lage", "events", "calendar", "mower", "maint"]
WIDGET_SCHEMA = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=20)),
        vol.Required("type"): vol.In(WIDGET_TYPES),
        vol.Optional("size", default="m"): vol.In(["s", "m", "l", "w"]),  # klein, mittel, groß (w = alt für groß)
        vol.Optional("title"): _opt(vol.All(str, vol.Length(max=40))),
        vol.Optional("entities", default=[]): ENTITY_LIST,
        vol.Optional("mode"): _opt(vol.In(["hourly", "daily"])),  # Wetterprognose
    },
    extra=vol.REMOVE_EXTRA,
)

SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional("frost_temp"): TEMP,
        vol.Optional("solar_drop"): vol.All(vol.Coerce(float), vol.Range(min=0, max=3)),
        vol.Optional("away_temp"): TEMP,
        vol.Optional("away_delay"): vol.All(vol.Coerce(int), vol.Range(min=0, max=240)),
        vol.Optional("vacation_temp"): TEMP,
        vol.Optional("vacation"): bool,
        vol.Optional("vacation_from"): _opt(vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
        vol.Optional("vacation_periods"): vol.All([{vol.Optional("name", default=""): vol.All(str, vol.Length(max=40)),
                                                    vol.Required("from"): vol.Match(r"^\d{4}-\d{2}-\d{2}$"),
                                                    vol.Required("to"): vol.Match(r"^\d{4}-\d{2}-\d{2}$")}], vol.Length(max=20)),
        vol.Optional("vacation_to"): _opt(vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
        vol.Optional("persons"): ENTITY_LIST,
        vol.Optional("presence_force"): _opt(vol.In(["away"])),
        vol.Optional("arrive_delay"): MINUTES,
        vol.Optional("guest"): bool,
        vol.Optional("party"): bool,
        vol.Optional("proximity_sensors"): ENTITY_LIST,
        vol.Optional("proximity_m"): vol.All(vol.Coerce(float), vol.Range(min=0, max=50000)),
        vol.Optional("home_zone"): _opt(vol.All(str, vol.Match(r"^zone\.[a-z0-9_]+$"))),
        vol.Optional("summer_mode"): vol.In(["off", "auto", "on", "entity"]),
        vol.Optional("season_entity"): _opt(ENTITY),
        vol.Optional("summer_fallback"): vol.In(["keep", "heat", "summer"]),
        vol.Optional("summer_basis"): vol.In(["now", "day", "days3"]),
        vol.Optional("away_mode"): vol.In(["temp", "offset"]),
        vol.Optional("away_offset"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
        vol.Optional("away_action"): vol.In(["lower", "off"]),
        vol.Optional("homeward_heat"): vol.In(["off", "on"]),
        vol.Optional("homeward_devices"): vol.All([vol.All(str, vol.Length(max=64))], vol.Length(max=10)),
        vol.Optional("homeward_m"): vol.All(vol.Coerce(float), vol.Range(min=0, max=500000)),
        vol.Optional("homeward_min"): vol.All(vol.Coerce(float), vol.Range(min=0, max=60)),
        vol.Optional("long_away_days"): vol.All(vol.Coerce(float), vol.Range(min=0, max=60)),
        vol.Optional("eco_force"): bool,
        vol.Optional("calibration_interval"): vol.All(vol.Coerce(int), vol.Range(min=1, max=120)),
        vol.Optional("outside_sensor"): _opt(ENTITY),
        vol.Optional("wind_sensor"): _opt(ENTITY),
        vol.Optional("summer_temp"): vol.All(vol.Coerce(float), vol.Range(min=5, max=30)),
        vol.Optional("summer_action"): vol.In(["off", "frost"]),
        vol.Optional("liming"): bool,
        vol.Optional("liming_day"): vol.All(vol.Coerce(int), vol.Range(min=0, max=6)),
        vol.Optional("liming_time"): _hm,
        vol.Optional("liming_minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=60)),
        vol.Optional("liming_winter"): bool,
        vol.Optional("boost_minutes"): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
        vol.Optional("emerg_on"): bool,
        vol.Optional("emerg_stale_min"): vol.All(vol.Coerce(int), vol.Range(min=30, max=240)),
        vol.Optional("emerg_unavail_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=60)),
        vol.Optional("emerg_temp"): vol.All(vol.Coerce(float), vol.Range(min=16, max=22)),
        vol.Optional("vacation_source"): vol.In(["off", "period", "calendar"]),
        vol.Optional("vacation_calendar"): _opt(ENTITY),
        vol.Optional("vacation_keywords"): _opt(vol.All(str, vol.Length(max=200))),
        vol.Optional("preheat_mode"): vol.In(["smart", "fixed", "off"]),
        vol.Optional("lead_radiator"): vol.All(vol.Coerce(int), vol.Range(min=0, max=600)),
        vol.Optional("lead_floor"): vol.All(vol.Coerce(int), vol.Range(min=0, max=600)),
        vol.Optional("allow_users"): bool,
        vol.Optional("weather_entity"): _opt(ENTITY),
        vol.Optional("start_widgets"): _opt(vol.All([WIDGET_SCHEMA], vol.Length(max=24))),
        vol.Optional("start_widgets_tablet"): _opt(vol.All([WIDGET_SCHEMA], vol.Length(max=24))),
        vol.Optional("tablet_wake"): ENTITY_LIST,
        vol.Optional("tablet_calendars"): ENTITY_LIST,
        vol.Optional("calendars"): ENTITY_LIST,
        vol.Optional("main_calendar"): _opt(vol.All(str, vol.Match(r"^calendar\.[a-z0-9_]+$"))),
        vol.Optional("waste_calendars"): ENTITY_LIST,
        vol.Optional("waste_hidden"): vol.All([vol.All(str, vol.Length(max=80))], vol.Length(max=30)),
        vol.Optional("sug_off"): vol.All([vol.All(str, vol.Length(max=120))], vol.Length(max=100)),
        vol.Optional("waste_remind"): vol.Any(None, _hm),
        vol.Optional("notify_waste"): NOTIFY_MODE,
        # Darstellung
        vol.Optional("look_theme"): vol.In(["auto", "sun", "light", "dark", "xmas"]),
        vol.Optional("look_accent"): _opt(vol.Match(r"^#[0-9a-fA-F]{6}$")),
        vol.Optional("look_background"): vol.In(["pattern", "daytime", "plain"]),
        vol.Optional("look_header_weather"): bool,
        vol.Optional("look_header_people"): bool,
        vol.Optional("look_header_clock"): bool,
        # Wetter-Hinweise
        vol.Optional("cold_snap_temp"): vol.All(vol.Coerce(float), vol.Range(min=-30, max=25)),
        vol.Optional("storm_kmh"): vol.All(vol.Coerce(float), vol.Range(min=20, max=200)),
        # Benachrichtigungen
        vol.Optional("notify_targets"): vol.All([vol.All(str, vol.Match(r"^[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("notify_channels"): CHANNELS,
        vol.Optional("notify_routes"): vol.All(dict, vol.Length(max=40), {vol.All(str, vol.Match(r"^[a-z_]{2,30}$")): CHANNELS}),
        vol.Optional("notify_badge"): vol.All(dict, vol.Length(max=60), {vol.All(str, vol.Match(r"^[a-z_]{2,30}$")): vol.In(["num", "dot", "off"])}),
        vol.Optional("notify_hours"): vol.All(dict, vol.Length(max=20), {CHANNEL: vol.All([_hm], vol.Length(min=2, max=2))}),
        vol.Optional("notify_voice_away"): bool,
        vol.Optional("notify_emoji"): bool,
        vol.Optional("live_on"): bool,
        vol.Optional("live_kinds"): [vol.In(["vacuum", "mower", "appliance", "water", "vent", "print"])],
        vol.Optional("live_channels"): vol.All([vol.All(str, vol.Match(r"^(svc:mobile_app_|ent:notify\.)[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("live_map"): vol.Any(None, vol.All({vol.All(str, vol.Match(r"^(svc:mobile_app_|ent:notify\.)[a-z0-9_]+$")): [vol.In(["vacuum", "mower", "appliance", "water", "vent", "print"])]}, vol.Length(max=10))),
        vol.Optional("notify_icons"): bool,
        vol.Optional("notify_bundle"): CHANNELS,
        vol.Optional("notify_off"): vol.All([CHANNEL], vol.Length(max=30)),
        vol.Optional("notify_rules"): vol.All(dict, vol.Length(max=30), {CHANNEL: {
            vol.Optional("min"): vol.In(["all", "todo", "alarm"]),
            vol.Optional("mods"): vol.Any(None, vol.All([vol.In(["heizwerk", "rollwerk", "kraftwerk", "lichtwerk", "beetwerk", "wachwerk", "putzwerk", "druckwerk", "netzwerk", "hauswerk"])], vol.Length(max=10))),
            vol.Optional("where"): vol.In(["any", "home", "away"]),
            vol.Optional("person"): vol.Any(None, vol.All(str, vol.Match(r"^person\.[a-z0-9_]+$"))),
        }}),
        vol.Optional("notify_storm"): NOTIFY_MODE,
        vol.Optional("notify_cover"): NOTIFY_MODE,
        vol.Optional("notify_light_away"): NOTIFY_MODE,
        vol.Optional("notify_light_offline"): NOTIFY_MODE,
        vol.Optional("notify_mower"): NOTIFY_MODE,
        vol.Optional("notify_mower_care"): NOTIFY_MODE,
        vol.Optional("notify_power"): NOTIFY_MODE,
        vol.Optional("notify_mower_guard"): NOTIFY_MODE,
        vol.Optional("notify_irrigation"): NOTIFY_MODE,
        vol.Optional("notify_irrigation_alarm"): NOTIFY_MODE,
        vol.Optional("notify_smoke"): NOTIFY_MODE,
        vol.Optional("notify_water"): NOTIFY_MODE,
        vol.Optional("notify_warn"): NOTIFY_MODE,
        vol.Optional("notify_door"): NOTIFY_MODE,
        vol.Optional("notify_detector"): NOTIFY_MODE,
        vol.Optional("notify_pollen"): NOTIFY_MODE,
        vol.Optional("notify_intruder"): NOTIFY_MODE,
        vol.Optional("notify_net"): NOTIFY_MODE,
        vol.Optional("notify_nas"): NOTIFY_MODE,
        vol.Optional("notify_radio"): NOTIFY_MODE,
        vol.Optional("notify_outage"): NOTIFY_MODE,
        vol.Optional("notify_problem"): NOTIFY_MODE,
        vol.Optional("notify_fridge"): NOTIFY_MODE,
        vol.Optional("notify_frostout"): NOTIFY_MODE,
        vol.Optional("notify_uv"): NOTIFY_MODE,
        vol.Optional("notify_vacuum"): NOTIFY_MODE,
        vol.Optional("notify_vacuum_alarm"): NOTIFY_MODE,
        # Putzwerk
        vol.Optional("pw_vacuum"): _opt(vol.All(str, vol.Match(r"^vacuum\.[a-z0-9_]+$"))),
        vol.Optional("pw_garage"): _opt(vol.All(str, vol.Match(r"^(cover|switch|input_boolean)\.[a-z0-9_]+$"))),
        vol.Optional("pw_garage_auto"): bool,
        vol.Optional("pw_garage_wait"): vol.All(vol.Coerce(int), vol.Range(min=0, max=120)),
        vol.Optional("pw_garage_close"): vol.All(vol.Coerce(int), vol.Range(min=0, max=900)),
        vol.Optional("pw_garage_catch"): bool,
        vol.Optional("pw_garage_close_out"): bool,
        vol.Optional("pw_dock_room"): vol.Any(None, vol.All(str, vol.Length(max=40))),
        vol.Optional("pw_layout"): vol.All({vol.All(str, vol.Length(max=40)): {
            vol.Optional("rooms"): vol.All({vol.All(str, vol.Length(max=20)): vol.All(
                [vol.All([vol.Coerce(float)], vol.Length(min=4, max=4))], vol.Length(min=1, max=6))}, vol.Length(max=60))}},
            vol.Length(max=8)),
        vol.Optional("pw_garage_out_delay"): vol.All(vol.Coerce(int), vol.Range(min=15, max=600)),
        vol.Optional("pw_garage_power"): bool,
        vol.Optional("pw_auto"): bool,
        vol.Optional("pw_auto_mode"): vol.In(["away", "time"]),
        vol.Optional("pw_auto_from"): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
        vol.Optional("pw_auto_to"): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
        vol.Optional("pw_auto_days"): [vol.All(vol.Coerce(int), vol.Range(min=0, max=6))],
        vol.Optional("pw_auto_away_min"): vol.All(vol.Coerce(int), vol.Range(min=0, max=240)),
        vol.Optional("pw_auto_home_stop"): bool,
        vol.Optional("pw_auto_vacation"): bool,
        vol.Optional("pw_out_total_s"): vol.All(vol.Coerce(int), vol.Range(min=3, max=60)),
        vol.Optional("pw_out_s"): vol.All(vol.Coerce(int), vol.Range(min=0, max=60)),  # alt (bis 2026.12.205), wird ignoriert
        vol.Optional("pw_names"): vol.All({vol.Match(r"^[a-z_]+\.[a-z0-9_]+$"): vol.All(str, vol.Length(max=60))}),
        vol.Optional("pw_days"): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=30)),
        vol.Optional("pw_rooms"): vol.All({vol.All(str, vol.Length(max=80)): {
            vol.Optional("name"): vol.All(str, vol.Length(max=40)),
            vol.Optional("days"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0.5, max=30))),
            vol.Optional("off"): bool}}, vol.Length(max=80)),
        # Druckwerk
        vol.Optional("notify_print"): NOTIFY_MODE,
        vol.Optional("notify_print_alarm"): NOTIFY_MODE,
        vol.Optional("dw_printer"): _opt(vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))),
        vol.Optional("dw_plug"): _opt(vol.All(str, vol.Match(r"^(switch|input_boolean)\.[a-z0-9_]+$"))),
        vol.Optional("dw_power"): _opt(vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))),
        vol.Optional("dw_name"): _opt(vol.All(str, vol.Length(max=60))),
        vol.Optional("dw_off"): bool,
        vol.Optional("dw_off_temp"): vol.All(vol.Coerce(int), vol.Range(min=25, max=80)),
        vol.Optional("dw_off_wait"): vol.All(vol.Coerce(int), vol.Range(min=0, max=240)),
        vol.Optional("dw_filament_price"): vol.All(vol.Coerce(float), vol.Range(min=0, max=500)),
        vol.Optional("dw_ams_hum"): vol.All(vol.Coerce(int), vol.Range(min=0, max=90)),
        vol.Optional("dw_low"): vol.All(vol.Coerce(int), vol.Range(min=0, max=50)),
        vol.Optional("dw_mt"): bool,
        vol.Optional("dw_mt_hours"): vol.All({vol.In(["plate", "rods", "nozzle", "fans", "belts"]): vol.All(vol.Coerce(int), vol.Range(min=0, max=5000))}),
        vol.Optional("notify_leave"): NOTIFY_MODE,
        vol.Optional("notify_bell"): NOTIFY_MODE,
        vol.Optional("notify_maint"): NOTIFY_MODE,
        vol.Optional("notify_weekly"): NOTIFY_MODE,
        vol.Optional("notify_brief"): NOTIFY_MODE,
        vol.Optional("notify_updates"): NOTIFY_MODE,
        # Beetwerk (Garten)
        vol.Optional("bw_mower"): _opt(vol.All(str, vol.Match(r"^lawn_mower\.[a-z0-9_]+$"))),
        vol.Optional("bw_soil"): _opt(ENTITY),
        vol.Optional("bw_watering"): _opt(ENTITY),
        vol.Optional("bw_need"): _opt(ENTITY),
        vol.Optional("bw_valve"): _opt(ENTITY),
        vol.Optional("bw_pause"): vol.All([vol.In(["rain", "soil", "frost", "water"])], vol.Length(max=4)),
        vol.Optional("bw_soil_wet"): vol.All(vol.Coerce(int), vol.Range(min=20, max=100)),
        vol.Optional("bw_frost"): vol.All(vol.Coerce(float), vol.Range(min=-10, max=15)),
        vol.Optional("bw_water_after"): vol.All(vol.Coerce(int), vol.Range(min=0, max=600)),
        vol.Optional("bw_resume"): bool,
        vol.Optional("bw_resume_wait"): vol.All(vol.Coerce(int), vol.Range(min=0, max=600)),
        vol.Optional("bw_resume_until"): _hm,
        vol.Optional("bw_blades_days"): vol.All(vol.Coerce(int), vol.Range(min=0, max=365)),
        vol.Optional("bw_zones"): vol.All([vol.Schema({vol.Required("zone"): ENTITY, vol.Optional("valve"): _opt(ENTITY),
                                                      vol.Optional("valves"): vol.All([ENTITY], vol.Length(max=6)), vol.Optional("auto"): bool,
                                                      vol.Optional("soil"): _opt(ENTITY), vol.Optional("flow"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0.1, max=200))),
                                                      vol.Optional("kind"): _opt(vol.In(["rasen", "beet", "hochbeet", "tropf", "kuebel"])),
                                                      vol.Optional("cycles"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
                                                      vol.Optional("soak"): vol.All(vol.Coerce(int), vol.Range(min=5, max=60)),
                                                      vol.Optional("tank"): bool, vol.Optional("manual"): bool,
                                                      vol.Optional("name"): _opt(vol.All(str, vol.Length(max=40))),
                                                      vol.Optional("every"): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
                                                      vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=120))},
                                                      extra=vol.REMOVE_EXTRA)], vol.Length(max=16)),
        vol.Optional("bw_water_auto"): bool,
        vol.Optional("bw_water_time"): _hm,
        vol.Optional("bw_water_skip"): bool,
        vol.Optional("bw_water_heat"): bool,
        vol.Optional("bw_water_heat_temp"): vol.All(vol.Coerce(float), vol.Range(min=20, max=40)),
        vol.Optional("bw_water_heat_time"): _hm,
        vol.Optional("bw_water_heat_min"): vol.All(vol.Coerce(int), vol.Range(min=1, max=30)),
        vol.Optional("bw_water_frost"): vol.All(vol.Coerce(float), vol.Range(min=-5, max=10)),
        vol.Optional("bw_water_wind"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("bw_water_winter"): bool,
        vol.Optional("bw_valve_guard"): bool,
        vol.Optional("bw_valve_max"): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
        vol.Optional("bw_flow"): _opt(ENTITY),
        vol.Optional("bw_leak_lpm"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=50)),
        vol.Optional("bw_tank"): _opt(ENTITY),
        vol.Optional("bw_tank_min"): vol.All(vol.Coerce(float), vol.Range(min=0, max=10000)),
        vol.Optional("bw_water_price"): vol.All(vol.Coerce(float), vol.Range(min=0, max=20)),
        vol.Optional("bw_water_check"): bool,
        vol.Optional("bw_gts"): bool,
        vol.Optional("bw_guard"): bool,
        vol.Optional("bw_guard_sensors"): vol.All([ENTITY], vol.Length(max=10)),
        vol.Optional("bw_guard_wait"): vol.All(vol.Coerce(int), vol.Range(min=1, max=240)),
        vol.Optional("bw_camera"): _opt(vol.All(str, vol.Match(r"^camera\.[a-z0-9_]+$"))),
        vol.Optional("bw_night"): bool,
        vol.Optional("bw_night_margin"): vol.All(vol.Coerce(int), vol.Range(min=0, max=180)),
        vol.Optional("bw_heat"): bool,
        vol.Optional("bw_heat_temp"): vol.All(vol.Coerce(float), vol.Range(min=20, max=45)),
        vol.Optional("bw_season"): bool,
        vol.Optional("bw_watch"): bool,
        vol.Optional("bw_watch_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
        vol.Optional("bw_battery_min"): vol.All(vol.Coerce(int), vol.Range(min=30, max=95)),
        vol.Optional("bw_plan"): bool,
        vol.Optional("bw_plan_hours"): vol.All(vol.Coerce(float), vol.Range(min=1, max=60)),
        vol.Optional("bw_plan_season"): bool,
        vol.Optional("bw_plan_from"): _hm,
        vol.Optional("bw_plan_to"): _hm,
        vol.Optional("bw_plan_holiday"): vol.In(["sunday", "off", "normal"]),
        # Wachwerk
        vol.Optional("ww_smoke"): vol.All([ENTITY], vol.Length(max=30)),
        vol.Optional("ww_co"): vol.All([ENTITY], vol.Length(max=20)),
        vol.Optional("ww_water"): vol.All([ENTITY], vol.Length(max=20)),
        vol.Optional("ww_warn"): vol.All([ENTITY], vol.Length(max=40)),
        vol.Optional("ww_doors"): vol.All([ENTITY], vol.Length(max=30)),
        vol.Optional("ww_alarm"): _opt(vol.All(str, vol.Match(r"^alarm_control_panel\.[a-z0-9_]+$"))),
        vol.Optional("ww_bell"): _opt(ENTITY),
        vol.Optional("ww_camera"): _opt(vol.All(str, vol.Match(r"^camera\.[a-z0-9_]+$"))),
        vol.Optional("ww_fire_covers"): bool,
        vol.Optional("ww_fire_lights"): bool,
        vol.Optional("ww_leave_check"): bool,
        vol.Optional("ww_door_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
        vol.Optional("ww_wx"): bool,
        vol.Optional("ww_wx_awnings"): bool,
        vol.Optional("ww_awnings"): vol.All([vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$"))], vol.Length(max=20)),
        vol.Optional("ww_wx_covers"): bool,
        vol.Optional("ww_wx_mower"): bool,
        vol.Optional("ww_wx_windows"): bool,
        vol.Optional("ww_wx_hours"): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
        vol.Optional("ww_wx_hail"): bool,
        vol.Optional("ww_wx_list"): vol.All([vol.All(str, vol.Length(min=1, max=80))], vol.Length(max=12)),
        vol.Optional("ww_frost_list"): vol.All([vol.All(str, vol.Length(min=1, max=80))], vol.Length(max=12)),
        vol.Optional("ww_pollen"): bool,
        vol.Optional("ww_guard"): bool,
        vol.Optional("ww_guard_when"): vol.In(["away_night", "away", "night", "always"]),
        vol.Optional("ww_guard_sensors"): vol.All([vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("ww_guard_lights"): vol.All([vol.All(str, vol.Match(r"^(light|switch)\.[a-z0-9_]+$"))], vol.Length(max=20)),
        vol.Optional("ww_guard_siren"): _opt(vol.All(str, vol.Match(r"^(siren|switch)\.[a-z0-9_]+$"))),
        vol.Optional("ww_guard_siren_auto"): bool,
        vol.Optional("ww_cam_strip"): bool,
        vol.Optional("ww_vac_arm"): bool,
        vol.Optional("ww_vac_disarm"): bool,
        vol.Optional("ww_net"): bool,
        vol.Optional("ww_hm_ap"): bool,
        vol.Optional("ww_net_internet"): _opt(vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))),
        vol.Optional("ww_net_devices"): vol.All([vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))], vol.Length(max=20)),
        vol.Optional("ww_power"): bool,
        vol.Optional("ww_power_watch"): vol.All([vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("ww_problems"): bool,
        vol.Optional("ww_problem_ignore"): vol.All([vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))], vol.Length(max=100)),
        vol.Optional("ww_problem_list"): vol.All([vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))], vol.Length(max=100)),
        vol.Optional("ww_pollen_entities"): vol.All([vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))], vol.Length(max=20)),
        vol.Optional("ww_explicit"): bool,
        vol.Optional("ww_fridge"): _opt(vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))),
        vol.Optional("ww_fridge_off_h"): vol.All(vol.Coerce(float), vol.Range(min=0, max=24)),
        vol.Optional("ww_fridge_run_h"): vol.All(vol.Coerce(float), vol.Range(min=0, max=24)),
        vol.Optional("ww_frost"): bool,
        vol.Optional("ww_frost_time"): _hm,
        vol.Optional("ww_frost_temp"): vol.All(vol.Coerce(float), vol.Range(min=-10, max=5)),
        vol.Optional("ww_uv"): bool,
        vol.Optional("ww_uv_level"): vol.All(vol.Coerce(int), vol.Range(min=3, max=11)),
        vol.Optional("ww_heat_temp"): vol.All(vol.Coerce(int), vol.Range(min=25, max=40)),
        vol.Optional("ww_uv_time"): _hm,
        vol.Optional("ww_pollen_types"): vol.All([vol.In(["hasel", "erle", "esche", "birke", "graeser", "roggen", "beifuss", "ambrosia"])], vol.Length(max=8)),
        vol.Optional("ww_pollen_level"): vol.All(vol.Coerce(float), vol.In([0.5, 1.0, 1.5, 2.0, 2.5, 3.0])),
        vol.Optional("ww_pollen_time"): _hm,
        vol.Optional("ww_pollen_tomorrow"): bool,
        vol.Optional("ww_water_valve"): _opt(vol.All(str, vol.Match(r"^(valve|switch|input_boolean)\.[a-z0-9_]+$"))),
        vol.Optional("ww_water_off"): vol.All([vol.All(str, vol.Match(r"^(switch|light|input_boolean)\.[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("ww_silent_h"): vol.All(vol.Coerce(int), vol.Range(min=0, max=168)),
        vol.Optional("ww_gate"): _opt(vol.All(str, vol.Match(r"^(binary_sensor|cover)\.[a-z0-9_]+$"))),
        vol.Optional("ww_gate_close"): _opt(vol.All(str, vol.Match(r"^(cover|button|input_button|switch|input_boolean)\.[a-z0-9_]+$"))),
        vol.Optional("ww_gates"): vol.All([vol.All(str, vol.Match(r"^(binary_sensor|cover)\.[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("ww_gate_closes"): vol.All({vol.Match(r"^(binary_sensor|cover)\.[a-z0-9_]+$"): vol.Any(None, vol.All(str, vol.Match(r"^(cover|button|input_button|switch|input_boolean)\.[a-z0-9_]+$")))}),
        vol.Optional("ww_names"): vol.All({vol.Match(r"^[a-z_]+\.[a-z0-9_]+$"): vol.All(str, vol.Length(max=60))}),
        vol.Optional("ww_gate_remind"): bool,
        vol.Optional("ww_gate_time"): _hm,
        vol.Optional("ww_gate_auto"): bool,
        vol.Optional("ww_bell_quiet"): bool,
        vol.Optional("ww_bell_from"): _hm,
        vol.Optional("ww_bell_to"): _hm,
        vol.Optional("ww_sec"): bool,
        vol.Optional("ww_network"): bool,
        vol.Optional("ww_net_new"): bool,
        vol.Optional("ww_nas"): bool,
        vol.Optional("ww_bell_sound"): _opt(vol.All(str, vol.Match(r"^(siren|media_player)\.[a-z0-9_]+$"))),
        vol.Optional("ww_bell_tone"): vol.Any(None, vol.All(str, vol.Length(max=40))),
        vol.Optional("ww_bell_vol"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
        vol.Optional("ww_bell_secs"): vol.All(vol.Coerce(int), vol.Range(min=1, max=60)),
        vol.Optional("ww_bell_light"): _opt(vol.All(str, vol.Match(r"^light\.[a-z0-9_]+$"))),
        vol.Optional("ww_bell_color"): vol.In(["yellow", "red", "green", "blue", "purple", "white"]),
        vol.Optional("ww_bell_light_secs"): vol.All(vol.Coerce(int), vol.Range(min=1, max=300)),
        vol.Optional("ww_bell_gongs"): vol.All([vol.All(str, vol.Match(r"^(switch|siren|light|input_boolean|button|input_button|script|scene)\.[a-z0-9_]+$"))], vol.Length(max=6)),
        vol.Optional("ww_bell_mute"): _opt(vol.All(str, vol.Match(r"^(binary_sensor|input_boolean|switch)\.[a-z0-9_]+$"))),
        vol.Optional("ww_chime"): _opt(vol.All(str, vol.Match(r"^(switch|input_boolean|light|number|input_number|media_player)\.[a-z0-9_]+$"))),
        # Hausdienste
        vol.Optional("hd_tasks"): vol.All([{vol.Optional("id"): vol.All(str, vol.Length(max=20)), vol.Required("name"): vol.All(str, vol.Length(min=1, max=80)),
                                            vol.Optional("icon"): _opt(vol.All(str, vol.Length(max=60))),
                                            vol.Required("days"): vol.All(vol.Coerce(int), vol.Range(min=0, max=3650)),
                                            vol.Optional("last"): _opt(vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$"))),
                                            vol.Optional("room"): _opt(vol.All(str, vol.Length(max=60))),
                                            vol.Optional("note"): _opt(vol.All(str, vol.Length(max=200))),
                                            vol.Optional("months"): _opt(vol.All([vol.All(vol.Coerce(int), vol.Range(min=1, max=12))], vol.Length(max=12))),
                                            vol.Optional("win_from"): _opt(vol.All(str, vol.Match(r"^\d{2}-\d{2}$"))),
                                            vol.Optional("win_to"): _opt(vol.All(str, vol.Match(r"^\d{2}-\d{2}$"))),
                                            vol.Optional("once"): bool,
                                            vol.Optional("due_on"): _opt(vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$"))),
                                            vol.Optional("use"): _opt({vol.Required("kind"): vol.In(["runs", "on", "counter"]),
                                                                       vol.Optional("src"): _opt(vol.All(str, vol.Length(max=120))),
                                                                       vol.Required("every"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=1e7))}),
                                            vol.Optional("person"): _opt(vol.All(str, vol.Match(r"^person\.[a-z0-9_]+$"))),
                                            vol.Optional("device"): _opt(vol.All(str, vol.Length(max=80))),
                                            vol.Optional("bought"): _opt(vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$"))),
                                            vol.Optional("warranty"): _opt(vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$"))),
                                            vol.Optional("manual"): _opt(vol.All(str, vol.Length(max=300), vol.Match(r"^(https?://|/)"))),
                                            vol.Optional("part"): _opt(vol.All(str, vol.Length(max=120))),
                                            vol.Optional("unit"): _opt(vol.All(str, vol.Length(max=12))),
                                            vol.Optional("pro"): bool,
                                            vol.Optional("pro_name"): _opt(vol.All(str, vol.Length(max=80))),
                                            vol.Optional("phone"): _opt(vol.All(str, vol.Length(max=40))),
                                            vol.Optional("lead"): _opt(vol.All(vol.Coerce(int), vol.Range(min=1, max=180))),
                                            vol.Optional("appt"): _opt(vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$"))),
                                            vol.Optional("gts"): _opt(vol.All(vol.Coerce(int), vol.Range(min=50, max=2000))),
                                            vol.Optional("wx"): _opt(vol.In(["before_rain", "dry_mild", "mild_moist", "dry_nofrost", "nofrost", "frost_soon", "dry"]))}], vol.Length(max=120)),
        vol.Optional("hd_calendar"): _opt(vol.All(str, vol.Match(r"^calendar\.[a-z0-9_]+$"))),
        vol.Optional("hd_dev"): bool,
        vol.Optional("hd_bat_auto"): bool,
        vol.Optional("hd_dev_pct"): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
        vol.Optional("hd_dev_hours"): vol.All(vol.Coerce(int), vol.Range(min=0, max=500)),
        vol.Optional("hd_ent_watch"): bool,
        vol.Optional("hd_ent_ha"): bool,
        vol.Optional("hd_int_watch"): bool,
        vol.Optional("hd_off_watch"): bool,
        vol.Optional("hd_off_hours"): vol.All(vol.Coerce(float), vol.Range(min=1, max=72)),
        vol.Optional("hd_host"): bool,
        vol.Optional("hd_dev_ignore"): vol.All([vol.All(str, vol.Length(max=120), vol.Match(r"^auto:[a-z]+:"))], vol.Length(max=300)),
        vol.Optional("hd_mi_every"): vol.All(dict, vol.Length(max=60), {vol.All(str, vol.Match(r"^auto:mi:[a-z0-9_]+$")): vol.All(vol.Coerce(int), vol.Range(min=7, max=3650))}),
        vol.Optional("hd_weekly"): bool,
        vol.Optional("hd_weekly_day"): vol.All(vol.Coerce(int), vol.Range(min=0, max=6)),
        vol.Optional("hd_weekly_time"): _hm,
        vol.Optional("hd_yearly"): bool,
        vol.Optional("hd_brief"): bool,
        vol.Optional("hd_brief_time"): _hm,
        vol.Optional("hd_brief_time_we"): _opt(_hm),
        vol.Optional("hd_brief_blocks"): vol.All([vol.In(["warn", "weather", "cal", "heat", "energy", "waste", "garden", "clean", "tech"])], vol.Length(max=12)),
        vol.Optional("hd_brief_vacation"): bool,
        vol.Optional("hd_brief_quiet"): bool,
        vol.Optional("hd_eve"): bool,
        vol.Optional("hd_eve_time"): _hm,
        vol.Optional("hd_eve_blocks"): vol.All([vol.In(["open", "tomorrow", "e_energy", "e_heat", "done"])], vol.Length(max=8)),
        vol.Optional("hd_eve_quiet"): bool,
        vol.Optional("hd_updates"): bool,
        vol.Optional("hd_updates_backup"): bool,
        vol.Optional("hd_updates_time"): _hm,
        vol.Optional("hd_health_ignore"): vol.All([vol.All(str, vol.Match(r"^[A-Za-z0-9_]{1,64}$"))], vol.Length(max=300)),
        vol.Optional("hd_ai"): bool,
        vol.Optional("hd_ai_entity"): _opt(vol.All(str, vol.Match(r"^ai_task\.[a-z0-9_]+$"))),
        vol.Optional("bw_plan_days"): vol.All([vol.In(["mo", "tu", "we", "th", "fr", "sa", "su"])], vol.Length(min=1, max=7)),
        # Lichtwerk
        vol.Optional("lw_lights"): vol.All([vol.All(str, vol.Match(r"^(light|switch|input_boolean)\.[a-z0-9_]+$"))], vol.Length(max=80)),
        vol.Optional("lw_lux_sensor"): _opt(SENSOR),
        vol.Optional("lw_away_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=720)),
        vol.Optional("lw_house"): vol.All(dict, vol.Length(max=80), {vol.All(str, vol.Length(max=80)): vol.All([vol.All(vol.Coerce(int), vol.Range(min=-1, max=99))], vol.Length(min=2, max=2))}),
        vol.Optional("notify_window"): NOTIFY_MODE,
        vol.Optional("notify_window_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=720)),
        vol.Optional("notify_offline"): NOTIFY_MODE,
        vol.Optional("notify_offline_min"): vol.All(vol.Coerce(int), vol.Range(min=1, max=720)),
        vol.Optional("notify_frost"): NOTIFY_MODE,
        vol.Optional("frost_time"): vol.Any(None, "", _hm),
        vol.Optional("notify_battery"): NOTIFY_MODE,
        vol.Optional("notify_cold"): NOTIFY_MODE,
        vol.Optional("notify_curve"): NOTIFY_MODE,
        vol.Optional("notify_vent"): NOTIFY_MODE,
        vol.Optional("notify_vent_done"): NOTIFY_MODE,
        vol.Optional("notify_vent_cold"): NOTIFY_MODE,
        vol.Optional("notify_boiler"): NOTIFY_MODE,
        vol.Optional("notify_boiler_alarm"): NOTIFY_MODE,
        vol.Optional("boiler_watch"): bool,
        vol.Optional("boiler_p_low"): vol.All(vol.Coerce(float), vol.Range(min=0.3, max=3)),
        vol.Optional("boiler_p_crit"): vol.All(vol.Coerce(float), vol.Range(min=0.2, max=3)),
        vol.Optional("boiler_p_high"): vol.All(vol.Coerce(float), vol.Range(min=1.5, max=4)),
        vol.Optional("boiler_fbh_max"): vol.All(vol.Coerce(float), vol.Range(min=35, max=75)),
        vol.Optional("boiler_cycles"): vol.All(vol.Coerce(int), vol.Range(min=2, max=30)),
        vol.Optional("boiler_flow_dev"): vol.All(vol.Coerce(float), vol.Range(min=1, max=15)),
        vol.Optional("leg_mode"): vol.In(["off", "watch"]),
        vol.Optional("dhw_kind"): vol.In(["auto", "tank", "flow"]),
        vol.Optional("leg_interval"): vol.In(["weekly", "daily"]),
        vol.Optional("leg_min"): vol.All(vol.Coerce(float), vol.Range(min=55, max=70)),
        vol.Optional("leg_hold"): vol.All(vol.Coerce(int), vol.Range(min=5, max=120)),
        vol.Optional("boiler_online"): vol.Any(None, ENTITY),
        # Rollwerk
        vol.Optional("rw_covers"): vol.All([vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$"))], vol.Length(max=60)),
        vol.Optional("rw_gates"): vol.All([vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$"))], vol.Length(max=10)),
        vol.Optional("rw_storm"): bool,
        vol.Optional("rw_wind_entity"): _opt(ENTITY),
        vol.Optional("rw_recovery"): vol.In(["never", "outage", "always"]),
        vol.Optional("rw_cal_auto"): vol.In(["off", "away", "time"]),
        vol.Optional("rw_cal_time"): _hm,
        vol.Optional("rw_cal_days"): vol.All(vol.Coerce(int), vol.Range(min=0, max=60)),
        vol.Optional("rw_cal_runs"): vol.All(vol.Coerce(int), vol.Range(min=0, max=200)),
        vol.Optional("rw_learn"): bool,
        vol.Optional("rw_heat_protect"): bool,
        vol.Optional("rw_scenes"): vol.All([vol.Schema({
            vol.Required("id"): vol.All(str, vol.Match(r"^[a-z0-9_-]{1,24}$")), vol.Required("name"): vol.All(str, vol.Length(min=1, max=30)),
            vol.Optional("icon"): vol.All(str, vol.Match(r"^mdi:[a-z0-9-]+$")),
            vol.Optional("covers"): vol.All([vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$"))], vol.Length(max=60)),
            vol.Optional("pos"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)), vol.Optional("until"): _hm})], vol.Length(max=12)),
        # Kraftwerk
        vol.Optional("kw_solar"): vol.All([SENSOR], vol.Length(max=10)),
        vol.Optional("kw_grid"): _opt(SENSOR),
        vol.Optional("kw_grid_export"): _opt(SENSOR),
        vol.Optional("kw_grid_invert"): bool,
        vol.Optional("kw_battery"): _opt(SENSOR),
        vol.Optional("kw_battery_invert"): bool,
        vol.Optional("kw_battery_soc"): _opt(SENSOR),
        vol.Optional("kw_battery_energy"): _opt(SENSOR),
        vol.Optional("kw_battery_kwh"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100))),
        vol.Optional("kw_battery_min"): vol.All(vol.Coerce(int), vol.Range(min=0, max=90)),
        vol.Optional("kw_home"): _opt(SENSOR),
        vol.Optional("kw_consumers"): vol.All([SENSOR], vol.Length(max=20)),
        vol.Optional("kw_names"): vol.All(dict, vol.Length(max=20), {SENSOR: vol.All(str, vol.Length(max=40))}),
        vol.Optional("kw_invest"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=500000))),
        vol.Optional("kw_bill_amount"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=5000))),
        vol.Optional("kw_bill_start"): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
        vol.Optional("kw_bill_base"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=500))),
        vol.Optional("kw_appliances"): vol.All([vol.Schema({
            vol.Required("id"): vol.All(str, vol.Match(r"^[a-z0-9_]{1,40}$")),
            vol.Required("name"): vol.All(str, vol.Length(min=1, max=40)),
            vol.Required("type"): vol.In(["waschmaschine", "trockner", "geschirrspueler", "sonstiges"]),
            vol.Required("power"): SENSOR,
            vol.Optional("door"): _opt(vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))),
            vol.Optional("status"): _opt(vol.All(str, vol.Match(r"^[a-z_]+\.[a-z0-9_]+$"))),
            vol.Optional("status_done"): vol.All([vol.All(str, vol.Length(max=40))], vol.Length(max=10)),
            vol.Optional("remain"): _opt(vol.All(str, vol.Match(r"^(sensor|input_datetime|input_number|number)\.[a-z0-9_]+$"))),
            vol.Optional("notify"): CHANNELS,
            vol.Optional("notify_ha"): bool,
            vol.Optional("important"): bool,
        })], vol.Length(max=10)),
        vol.Optional("kw_surplus"): vol.All([vol.Schema({
            vol.Required("id"): vol.All(str, vol.Match(r"^[a-z0-9_]{1,40}$")),
            vol.Optional("name"): vol.All(str, vol.Length(max=40)),
            vol.Required("entity"): vol.All(str, vol.Match(r"^(switch|input_boolean|light|fan|button|input_button|script)\.[a-z0-9_]+$")),
            vol.Optional("mode"): vol.In(["run", "start"]),
            vol.Optional("on_w"): vol.All(vol.Coerce(float), vol.Range(min=50, max=20000)),
            vol.Optional("off_w"): vol.All(vol.Coerce(float), vol.Range(min=0, max=20000)),
            vol.Optional("delay"): vol.All(vol.Coerce(float), vol.Range(min=0, max=60)),
            vol.Optional("min_on"): vol.All(vol.Coerce(float), vol.Range(min=0, max=600)),
            vol.Optional("soc"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
            vol.Optional("from"): _hm,
            vol.Optional("to"): _hm,
            vol.Optional("latest"): vol.Any(None, _hm),
            vol.Optional("power"): _opt(SENSOR),
            vol.Optional("off"): bool,
        })], vol.Length(max=10)),
        vol.Optional("kw_standby_on"): bool,
        vol.Optional("kw_standby_items"): vol.All([vol.All(str, vol.Match(r"^(switch|input_boolean)\.[a-z0-9_]+$"))], vol.Length(max=30)),
        vol.Optional("kw_standby_off"): _hm,
        vol.Optional("kw_standby_back"): _hm,
        vol.Optional("kw_standby_max"): vol.All(vol.Coerce(float), vol.Range(min=0, max=500)),
        vol.Optional("kw_protect_on"): bool,
        vol.Optional("kw_fc_tomorrow"): _opt(SENSOR),
        vol.Optional("kw_protect_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0, max=200)),
        vol.Optional("kw_protect_number"): _opt(vol.All(str, vol.Match(r"^(number|input_number)\.[a-z0-9_]+$"))),
        vol.Optional("kw_protect_normal"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("kw_protect_high"): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional("kw_protect_at"): _hm,
        vol.Optional("demand_entity"): _opt(vol.All(str, vol.Match(r"^climate\.[a-z0-9_]+$"))),
        vol.Optional("heat_meter"): _opt(vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))),
        vol.Optional("gas_factor"): vol.All(vol.Coerce(float), vol.Range(min=5, max=15)),
        vol.Optional("gas_price"): _opt(vol.All(vol.Coerce(float), vol.Range(min=1, max=100))),
        vol.Optional("curve_design_flow"): vol.All(vol.Coerce(float), vol.Range(min=25, max=80)),
        vol.Optional("curve_design_out"): vol.All(vol.Coerce(float), vol.Range(min=-25, max=0)),
        vol.Optional("curve_room"): vol.All(vol.Coerce(float), vol.Range(min=16, max=25)),
        vol.Optional("curve_fbh_flow"): vol.All(vol.Coerce(float), vol.Range(min=25, max=55)),
        vol.Optional("curve_house"): vol.In(["old", "new"]),
        **{vol.Optional(f"boiler_{k}"): _opt(vol.All(str, vol.Match(r"^sensor\.[a-z0-9_]+$"))) for k in ("circuit_flow", "circuit_return", "fbh_flow", "fbh_return")},
        vol.Optional("demand_action"): vol.In(["lower", "off"]),
        vol.Optional("demand_low"): vol.All(vol.Coerce(float), vol.Range(min=5, max=25)),
        vol.Optional("demand_valve"): vol.All(vol.Coerce(int), vol.Range(min=1, max=80)),
        vol.Optional("demand_hold"): vol.All(vol.Coerce(int), vol.Range(min=5, max=180)),
        vol.Optional("demand_preheat"): vol.All(vol.Coerce(float), vol.Range(min=0, max=5)),
        vol.Optional("notify_ha"): bool,
        vol.Optional("sun_entity"): _opt(vol.All(str, vol.Match(r"^sun\.[a-z0-9_]+$"))),
        vol.Optional("notify_quiet"): bool,
        vol.Optional("notify_quiet_from"): _hm,
        vol.Optional("notify_quiet_to"): _hm,
        vol.Optional("battery_low"): vol.All(vol.Coerce(int), vol.Range(min=5, max=60)),
        vol.Optional("radio_entities"): ENTITY_LIST,
        vol.Optional("radio_limit"): vol.All(vol.Coerce(int), vol.Range(min=30, max=95)),
        vol.Optional("radio_watch"): bool,
        vol.Optional("tab_clock"): vol.Schema({
            vol.Optional("mods"): vol.Any(None, vol.All([vol.All(str, vol.Length(max=20))], vol.Length(max=20))),
            vol.Optional("todo"): bool,
            vol.Optional("info"): vol.All([vol.In(["raumklima", "screen", "hints"])], vol.Length(max=5)),
            vol.Optional("max"): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
            vol.Optional("night"): vol.In(["urgent", "same", "none"]),
        }),
        vol.Optional("ww_screen"): vol.All([vol.Schema({
            vol.Required("id"): vol.All(str, vol.Match(r"^[a-z0-9_-]{1,24}$")),
            vol.Optional("name"): vol.All(str, vol.Length(max=30)),
            vol.Optional("enabled"): bool,
            vol.Optional("keys"): vol.All([vol.All(str, vol.Length(max=40))], vol.Length(max=40)),
            vol.Optional("off"): vol.Match(r"^\d{2}:\d{2}$"), vol.Optional("on"): vol.Match(r"^\d{2}:\d{2}$"),
            vol.Optional("off_we"): vol.Match(r"^\d{2}:\d{2}$"), vol.Optional("on_we"): vol.Match(r"^\d{2}:\d{2}$"),
        })], vol.Length(max=12)),
        vol.Optional("radio_warn"): vol.All(vol.Coerce(int), vol.Range(min=40, max=99)),
        # Vorheizen nach Wetter, Feiertage, Lüften
        vol.Optional("preheat_weather"): bool,
        vol.Optional("workday_entity"): _opt(vol.All(str, vol.Match(r"^binary_sensor\.[a-z0-9_]+$"))),
        vol.Optional("workday_as"): vol.All(vol.Coerce(int), vol.In([5, 6])),
        vol.Optional("workday_calendar"): _opt(vol.All(str, vol.Match(r"^calendar\.[a-z0-9_]+$"))),
        vol.Optional("vent_rh"): vol.All(vol.Coerce(int), vol.Range(min=0, max=95)),
        vol.Optional("vent_morning"): vol.Any(None, _hm),
        vol.Optional("vent_co2"): vol.All(vol.Coerce(int), vol.Range(min=0, max=5000)),
        vol.Optional("vent_cool"): bool,
        vol.Optional("rk_on"): bool,
        vol.Optional("rk_heat_temp"): vol.All(vol.Coerce(float), vol.Range(min=20, max=40)),
        vol.Optional("vent_long_min"): vol.All(vol.Coerce(int), vol.Range(min=5, max=240)),
        vol.Optional("vent_night_from"): _hm,
        vol.Optional("vent_night_to"): _hm,
        vol.Optional("vent_night_to_we"): _hm,
        vol.Optional("vent_night_learn"): bool,
        vol.Optional("vent_night_alarm"): vol.All(vol.Coerce(float), vol.Range(min=0, max=18)),
    },
    extra=vol.REMOVE_EXTRA,
)

PLAN_SCHEMA = vol.Schema(
    {
        vol.Optional("id"): _opt(str),
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Optional("schedule", default=[]): vol.All([BLOCK_SCHEMA], vol.Length(max=50)),
        # Statt fester Zeitfenster einem Kalender folgen (Termin = Komfort)
        vol.Optional("calendar"): _opt(vol.All(str, vol.Match(r"^calendar\.[a-z0-9_]+$"))),
        vol.Optional("keyword"): _opt(vol.All(str, vol.Length(max=200))),
    },
    extra=vol.REMOVE_EXTRA,
)


def _ctl(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_HEATING)


def _haus(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_HOUSE)


def _rw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_SHUTTER)


def _kw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_POWER)


def _bw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_GARDEN)


def _ww(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_SECURITY)


def _pw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_CLEAN)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/putzwerk/cmd",
                                  vol.Required("action"): vol.In(["start", "pause", "stop", "home", "locate", "fan", "garage_open", "garage_close", "rooms", "maps", "out", "select"]),
                                  vol.Optional("fan"): vol.All(str, vol.Length(max=40)),
                                  vol.Optional("rooms"): vol.All([vol.All(str, vol.Length(max=80))], vol.Length(max=40)),
                                  vol.Optional("repeat"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3)),
                                  vol.Optional("entity"): vol.All(str, vol.Match(r"^select\.[a-z0-9_]+$")),
                                  vol.Optional("option"): vol.All(str, vol.Length(max=40))})
@websocket_api.async_response
async def ws_pw_cmd(hass: HomeAssistant, connection, msg) -> None:
    """Putzwerk: Roboter bedienen (Start öffnet vorher die Garage) bzw. Garage von Hand."""
    pw = _pw(hass)
    if pw is None:
        return _not_ready(connection, msg)
    if msg["action"] == "maps":
        await pw.async_maps(force=True)
    elif msg["action"] == "rooms":
        rooms = {r["key"]: r for r in pw.rooms()}
        keys = [k for k in msg.get("rooms") or [] if k in rooms]
        if not keys:
            connection.send_error(msg["id"], "invalid_format", "Kein Raum gewählt")
            return
        st = pw._st(pw.settings.get("pw_vacuum"))
        if rooms[keys[0]]["map"] != pw._active_map() and st is not None and st.state not in ("docked", "idle", "charging"):
            connection.send_error(msg["id"], "invalid_format", f"Karte {rooms[keys[0]]['map']} lässt sich nur in der Station wechseln")
            return
        hass.async_create_task(pw.async_clean_rooms(keys, by=_who(connection), repeat=msg.get("repeat", 1)))
    else:
        hass.async_create_task(pw.async_cmd(msg["action"], by=_who(connection), data={"fan": msg.get("fan"), "entity": msg.get("entity"), "option": msg.get("option")}))
    connection.send_result(msg["id"], {"status": pw.status()})


def _dw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_PRINT)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/druckwerk/stock", vol.Required("op"): vol.In(["add", "count", "del"]),
                                  vol.Optional("item"): vol.All(str, vol.Length(max=12)), vol.Optional("name"): vol.All(str, vol.Length(max=60)),
                                  vol.Optional("ftype"): vol.All(str, vol.Length(max=20)), vol.Optional("color"): vol.All(str, vol.Match(r"^#[0-9A-Fa-f]{6,8}$")),
                                  vol.Optional("color_name"): vol.All(str, vol.Length(max=30)), vol.Optional("count"): vol.All(vol.Coerce(int), vol.Range(min=0, max=99)),
                                  vol.Optional("delta"): vol.All(vol.Coerce(int), vol.Range(min=-99, max=99)), vol.Optional("weight"): vol.All(vol.Coerce(float), vol.Range(min=50, max=5000))})
@websocket_api.async_response
async def ws_dw_stock(hass: HomeAssistant, connection, msg) -> None:
    """Druckwerk › Spulen-Lager: anlegen, Anzahl ändern, löschen."""
    dw = hass.data.get(DOMAIN, {}).get("druckwerk")
    if dw is None:
        return _not_ready(connection, msg)
    data = {"id": msg.get("item"), "name": msg.get("name"), "type": msg.get("ftype"), "color": msg.get("color"), "color_name": msg.get("color_name"),
            "count": msg.get("count"), "delta": msg.get("delta"), "weight": msg.get("weight")}
    res = await dw.async_stock(msg["op"], data, by=_who(connection))
    connection.send_result(msg["id"], {**res, "status": dw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/druckwerk/cmd",
                                  vol.Required("action"): vol.In(["pause", "resume", "stop", "light", "plug_on", "plug_off", "mt_done"]),
                                  vol.Optional("task"): vol.All(str, vol.Length(max=20))})
@websocket_api.async_response
async def ws_dw_cmd(hass: HomeAssistant, connection, msg) -> None:
    """Druckwerk: Druck anhalten/fortsetzen/abbrechen (falls die Integration es erlaubt), Licht, Steckdose, Wartung erledigt."""
    dw = _dw(hass)
    if dw is None:
        return _not_ready(connection, msg)
    if msg["action"] == "mt_done":
        await dw.async_maint_done(msg.get("task") or "", by=_who(connection))
        err = None
    else:
        err = await dw.async_cmd(msg["action"], by=_who(connection))
    if err:
        connection.send_error(msg["id"], "not_possible", err)
        return
    connection.send_result(msg["id"], {"status": dw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/wachwerk/security",
                                  vol.Optional("check"): vol.All(str, vol.Length(max=20)), vol.Optional("done"): bool})
@websocket_api.async_response
async def ws_ww_security(hass: HomeAssistant, connection, msg) -> None:
    """Sicherheits-Check neu rechnen; Admins können einen Punkt der Checkliste abhaken."""
    ww = (hass.data.get(DOMAIN) or {}).get(MODULE_SECURITY)
    if ww is None:
        return _not_ready(connection, msg)
    if msg.get("check") and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Nur für Admins")
        return
    res = await ww.async_security(msg.get("check"), msg.get("done"), by=_who(connection))
    connection.send_result(msg["id"], {"security": res})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/wachwerk/network",
                                  vol.Optional("action", default="scan"): vol.In(["scan", "known", "forget", "want", "watch", "wake", "inet", "screen_more"]),
                                  vol.Optional("key"): vol.All(str, vol.Length(max=80)),
                                  vol.Optional("value"): vol.Any(None, bool, vol.All(vol.Coerce(int), vol.Range(min=0, max=240)), vol.All(str, vol.Length(max=60)))})
@websocket_api.async_response
async def ws_ww_network(hass: HomeAssistant, connection, msg) -> None:
    """Netzwerk-Seite: alle Geräte; Admins merken Geräte als bekannt, setzen Soll-Netz und „wichtig“."""
    ww = (hass.data.get(DOMAIN) or {}).get(MODULE_NETWORK)
    if ww is None:
        return _not_ready(connection, msg)
    if msg["action"] == "screen_more":  # „+30 Min.“ geht auch ohne Admin (einmal am Tag), z. B. am Wand-Tablet
        val = msg.get("value")
        minutes = val if isinstance(val, int) and not isinstance(val, bool) else 30
        try:
            await ww.async_screen_more(msg.get("key") or "", minutes, admin=bool(connection.user.is_admin), by=_who(connection) or "")
        except ValueError as err:
            connection.send_error(msg["id"], "invalid", str(err))
            return
        connection.send_result(msg["id"], {"network": ww.network_full()})
        return
    if msg["action"] != "scan" and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Nur für Admins")
        return
    if msg["action"] == "scan":
        ww._net_scan()
        res = ww.network_full()
    elif msg["action"] == "wake":
        ok = await ww.async_nas_wake(msg.get("key") or "", by=_who(connection))
        connection.send_result(msg["id"], {"ok": ok, "nas": ww.nas_status()})
        return
    else:
        try:
            res = await ww.async_network(msg["action"], msg.get("key") or "", msg.get("value"), by=_who(connection))
        except ValueError as err:
            connection.send_error(msg["id"], "invalid", str(err))
            return
    connection.send_result(msg["id"], {"network": res})


def _hd(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_SERVICES)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/beetwerk/water", vol.Optional("zone"): _opt(ENTITY),
                                  vol.Optional("minutes"): _opt(vol.All(vol.Coerce(float), vol.Range(min=1, max=120)))})
@websocket_api.async_response
async def ws_bw_water(hass: HomeAssistant, connection, msg) -> None:
    """Beetwerk: jetzt gießen – eine Zone (Minuten frei oder berechnete Dauer) oder alle Zonen mit Bedarf."""
    bw = _bw(hass)
    if bw is None:
        return _not_ready(connection, msg)
    res = await bw.async_water(msg.get("zone"), (msg["minutes"] * 60) if msg.get("minutes") else None, by=_who(connection))
    connection.send_result(msg["id"], {"result": res, "status": bw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/beetwerk/skip", vol.Required("days"): vol.All(vol.Coerce(int), vol.Range(min=0, max=14))})
@websocket_api.async_response
async def ws_bw_skip(hass: HomeAssistant, connection, msg) -> None:
    """Beetwerk: Gießplan aussetzen – heute (1), mehrere Tage, 0 = wieder gießen."""
    bw = _bw(hass)
    if bw is None:
        return _not_ready(connection, msg)
    await bw.async_skip(msg["days"], by=_who(connection))
    connection.send_result(msg["id"], {"status": bw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/beetwerk/stop"})
@websocket_api.async_response
async def ws_bw_stop(hass: HomeAssistant, connection, msg) -> None:
    bw = _bw(hass)
    if bw is None:
        return _not_ready(connection, msg)
    await bw.async_water_stop(by=_who(connection))
    connection.send_result(msg["id"], {"status": bw.status()})


def _lw(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_LIGHT)


def _settings(hass: HomeAssistant) -> dict:
    """Alle Einstellungen, wie das Panel sie sieht: zentral (Kern), Heizwerk, Rollwerk (rw_…) und Kraftwerk (kw_…)."""
    haus, ctl, rw, kw, lw = _haus(hass), _ctl(hass), _rw(hass), _kw(hass), _lw(hass)
    return {**(haus.settings if haus else {}), **(ctl.settings if ctl else {}), **(rw.settings if rw else {}),
            **(kw.settings if kw else {}), **(lw.settings if lw else {}), **(_bw(hass).settings if _bw(hass) else {}),
            **(_ww(hass).settings if _ww(hass) else {}), **(_pw(hass).settings if _pw(hass) else {}), **(_dw(hass).settings if _dw(hass) else {}), **(_hd(hass).settings if _hd(hass) else {})}


def _log(hass: HomeAssistant):
    return (hass.data.get(DOMAIN) or {}).get(MODULE_LOG)


def _who(connection) -> str | None:
    """Name des Benutzers fürs Protokoll."""
    return getattr(connection.user, "name", None)


def _may_edit(hass: HomeAssistant, connection) -> bool:
    """Admins immer; andere Benutzer nur, wenn ein Admin es in den Einstellungen erlaubt hat."""
    if connection.user.is_admin:
        return True
    haus = _haus(hass)
    return bool(haus and haus.settings.get("allow_users"))


# Bedienen dürfen alle angemeldeten Benutzer (z. B. ein Tablet-Benutzer ohne Admin-Rechte):
# Anwesenheit, Urlaub, Gäste, Party, Eco – alles andere nur Admins bzw. mit Freigabe.
OPERATE_KEYS = {"vacation", "presence_force", "guest", "party", "eco_force"}


def require_editor(func):
    """Wie require_admin, aber mit der Freigabe „Alle Benutzer dürfen ändern“."""

    @wraps(func)
    def wrapper(hass: HomeAssistant, connection, msg):
        if not _may_edit(hass, connection):
            connection.send_error(
                msg["id"],
                "unauthorized",
                "Nur Administratoren dürfen das ändern. Ein Admin kann es unter Einstellungen › Berechtigungen für alle freigeben.",
            )
            return None
        return func(hass, connection, msg)

    return wrapper


def _not_ready(connection, msg) -> None:
    connection.send_error(msg["id"], "not_ready", "Hauswerk ist nicht eingerichtet")


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/beetwerk/busy", vol.Optional("hours"): _opt(vol.All(vol.Coerce(float), vol.Range(min=0.25, max=24))),
                                  vol.Optional("until"): _opt(vol.In(["evening"]))})
@websocket_api.async_response
async def ws_bw_busy(hass: HomeAssistant, connection, msg) -> None:
    """Beetwerk: „Garten belegt“ – Mäher bleibt in der Station (… Stunden oder bis heute Abend); ohne Angabe aufheben."""
    bw = _bw(hass)
    if bw is None:
        return _not_ready(connection, msg)
    await bw.async_busy(msg.get("hours"), msg.get("until"), by=_who(connection))
    connection.send_result(msg["id"], {"status": bw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/beetwerk/timer", vol.Required("timer"): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
                                  vol.Required("enable"): bool, vol.Required("start"): _hm, vol.Required("end"): _hm,
                                  vol.Required("days"): vol.All([vol.In(["mo", "tu", "we", "th", "fr", "sa", "su"])], vol.Length(max=7))})
@require_editor
@websocket_api.async_response
async def ws_bw_timer(hass: HomeAssistant, connection, msg) -> None:
    """Beetwerk: Zeitplan am Mäher ändern (Robonect)."""
    bw = _bw(hass)
    if bw is None:
        return _not_ready(connection, msg)
    await bw.async_timer(msg["timer"], msg["enable"], msg["start"], msg["end"], msg["days"], by=_who(connection))
    connection.send_result(msg["id"], {"status": bw.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/get"})
@websocket_api.async_response
async def ws_hd_get(hass: HomeAssistant, connection, msg) -> None:
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], hd.status())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/task_done", vol.Required("task"): vol.All(str, vol.Length(max=120)),
                                  vol.Optional("note"): vol.All(str, vol.Length(max=200)),
                                  vol.Optional("cost"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1e6)),
                                  vol.Optional("reading"): vol.All(vol.Coerce(float), vol.Range(min=-1e9, max=1e9)),
                                  vol.Optional("photo"): vol.All(str, vol.Length(max=600_000), vol.Match(r"^data:image/(jpeg|png|webp);base64,"))})
@websocket_api.async_response
async def ws_task_done(hass: HomeAssistant, connection, msg) -> None:
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    await hd.async_task_done(msg["task"], by=_who(connection), note=msg.get("note"), cost=msg.get("cost"),
                             reading=msg.get("reading"), photo=msg.get("photo"))
    connection.send_result(msg["id"], {"status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/photo", vol.Required("photo"): vol.All(str, vol.Length(max=20))})
@websocket_api.async_response
async def ws_task_photo(hass: HomeAssistant, connection, msg) -> None:
    """Foto einer Erledigung (Wartung)."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], {"data": hd.photo(msg["photo"])})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/task_snooze", vol.Required("task"): vol.All(str, vol.Length(max=120)),
                                  vol.Required("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=365))})
@websocket_api.async_response
async def ws_task_snooze(hass: HomeAssistant, connection, msg) -> None:
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    await hd.async_task_snooze(msg["task"], msg["days"], by=_who(connection))
    connection.send_result(msg["id"], {"status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/ticket",
                                  vol.Optional("ticket"): vol.All(str, vol.Length(max=20)),
                                  vol.Optional("title"): vol.All(str, vol.Length(max=120)),
                                  vol.Optional("room"): vol.All(str, vol.Length(max=60)),
                                  vol.Optional("note"): vol.All(str, vol.Length(max=500)),
                                  vol.Optional("text"): vol.All(str, vol.Length(max=200)),
                                  vol.Optional("person"): vol.Any(None, vol.All(str, vol.Match(r"^person\.[a-z0-9_]+$"))),
                                  vol.Optional("status"): vol.In(["open", "work", "wait", "done"]),
                                  vol.Optional("mel"): vol.All(str, vol.Length(max=120)),
                                  vol.Optional("mod"): vol.All(str, vol.Length(max=20))})
@websocket_api.async_response
async def ws_ticket(hass: HomeAssistant, connection, msg) -> None:
    """Ticket anlegen oder ändern (Status, zuständig) – wie „Erledigt“ für alle Benutzer."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    data = {k: v for k, v in msg.items() if k not in ("type", "id", "ticket")}
    if msg.get("ticket"):
        data["id"] = msg["ticket"]
    res = await hd.async_ticket_save(data, by=_who(connection))
    connection.send_result(msg["id"], {**res, "status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/ticket_note", vol.Required("ticket"): vol.All(str, vol.Length(max=20)),
                                  vol.Optional("text", default=""): vol.All(str, vol.Length(max=500)),
                                  vol.Optional("cost"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100000)))})
@websocket_api.async_response
async def ws_ticket_note(hass: HomeAssistant, connection, msg) -> None:
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    res = await hd.async_ticket_note(msg["ticket"], msg.get("text") or "", cost=msg.get("cost"), by=_who(connection))
    connection.send_result(msg["id"], {**res, "status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/ticket_delete", vol.Required("ticket"): vol.All(str, vol.Length(max=20))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_ticket_delete(hass: HomeAssistant, connection, msg) -> None:
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    res = await hd.async_ticket_delete(msg["ticket"], by=_who(connection))
    connection.send_result(msg["id"], {**res, "status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/update",
                                  vol.Required("entity_id"): vol.All(str, vol.Match(r"^update\.[a-z0-9_]+$")),
                                  vol.Required("action"): vol.In(["install", "skip", "clear"])})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_update(hass: HomeAssistant, connection, msg) -> None:
    """Update installieren, überspringen bzw. wieder anzeigen – nur Administratoren (wie in Home Assistant)."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    try:
        res = await hd.async_update(msg["entity_id"], msg["action"], by=_who(connection))
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {**res, "status": hd.status()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/weekly", vol.Optional("send", default=False): bool,
                                  vol.Optional("ai"): bool})
@require_editor
@websocket_api.async_response
async def ws_weekly(hass: HomeAssistant, connection, msg) -> None:
    """Wochenbericht ansehen bzw. jetzt senden."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    rep = await hd.async_weekly_report(msg.get("ai"))
    if msg["send"]:
        _haus(hass).send(_haus(hass).channels_for("weekly"), rep["title"], rep["text"], key="weekly:test", kind="weekly")
    connection.send_result(msg["id"], rep)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/autos", vol.Required("action"): vol.In(["scan", "off", "ignore", "unignore"]),
                                  vol.Optional("automation"): vol.All(str, vol.Match(r"^automation\.[a-z0-9_]+$"))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_autos(hass: HomeAssistant, connection, msg) -> None:
    """Automationen, die sich mit Hauswerk überschneiden: prüfen, ausschalten, „Passt so“ bzw. wieder einblenden."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    res = hd._autos_scan(force=True) if msg["action"] == "scan" else await hd.async_autos(msg["action"], msg.get("automation"), by=_who(connection))
    connection.send_result(msg["id"], {"autos": res, "ignored": len(hd._persist.get("auto_ignore") or [])})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/ack", vol.Required("key"): vol.All(str, vol.Length(min=1, max=400)),
                                  vol.Optional("on", default=True): bool, vol.Optional("title", default=""): vol.All(str, vol.Length(max=200)),
                                  vol.Optional("dev", default=""): vol.All(str, vol.Length(max=40)),
                                  vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.Range(min=1, max=240))})
@websocket_api.async_response
async def ws_ack(hass: HomeAssistant, connection, msg) -> None:
    """Hinweis quittieren bzw. wieder zeigen – gilt für alle Geräte bis Mitternacht, auch am gesperrten Tablet."""
    haus = _haus(hass)
    if haus is None:
        connection.send_error(msg["id"], "not_ready", "Hauswerk startet noch")
        return
    pulled = haus.board_ack_set(msg["key"], msg["on"], msg.get("title") or "", _who(connection) or "", msg.get("dev") or "", msg.get("minutes"))
    connection.send_result(msg["id"], {"acks": haus.board_acks(), "pulled": len(pulled)})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/tagesplan"})
@websocket_api.async_response
async def ws_tagesplan(hass: HomeAssistant, connection, msg) -> None:
    """Tagesablauf: was Hauswerk heute vorhat (alle Module auf einer Zeitleiste)."""
    from . import tagesplan  # noqa: PLC0415
    if _haus(hass) is None:
        connection.send_error(msg["id"], "not_ready", "Hauswerk startet noch")
        return
    connection.send_result(msg["id"], tagesplan.build(hass))


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/tagesplan/skip",
                                  vol.Required("keys"): vol.All([vol.All(str, vol.Length(min=3, max=400))], vol.Length(min=1, max=60)),
                                  vol.Optional("on", default=True): bool, vol.Optional("title", default=""): vol.All(str, vol.Length(max=200))})
@require_editor
@websocket_api.async_response
async def ws_tagesplan_skip(hass: HomeAssistant, connection, msg) -> None:
    """Schritt im Tagesablauf für heute überspringen bzw. wieder zulassen."""
    from . import tagesplan  # noqa: PLC0415
    haus = _haus(hass)
    if haus is None:
        connection.send_error(msg["id"], "not_ready", "Hauswerk startet noch")
        return
    by = _who(connection) or ""
    haus.plan_skip_set(msg["keys"], msg["on"], msg.get("title") or "", by)
    title = msg.get("title") or "Schritt"
    haus.log.add("settings", f"Tagesablauf: {title} {'übersprungen' if msg['on'] else 'wieder aktiv'}", f"heute{f' · {by}' if by else ''}", module="haus")
    connection.send_result(msg["id"], tagesplan.build(hass))


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/brief", vol.Optional("send", default=False): bool, vol.Optional("eve", default=False): bool,
                                  vol.Optional("blocks"): vol.All([vol.In(["warn", "weather", "cal", "heat", "energy", "waste", "garden", "clean", "tech",
                                                                           "open", "tomorrow", "e_energy", "e_heat", "done"])], vol.Length(max=14))})
@require_editor
@websocket_api.async_response
async def ws_brief(hass: HomeAssistant, connection, msg) -> None:
    """Morgen-Briefing: Vorschau für heute (mit den Bausteinen aus dem Entwurf) bzw. jetzt als Probe senden."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    rep = await hd.briefing().async_build(msg.get("blocks"), eve=msg["eve"])
    if msg["send"]:
        rep["how"] = hd.brief_send(rep, key=f"{'eve' if msg['eve'] else 'brief'}:test:{dt_util.utcnow().timestamp():.0f}", test=True)
    connection.send_result(msg["id"], rep)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/dienste/year", vol.Optional("year"): vol.All(vol.Coerce(int), vol.Range(min=2000, max=2100)),
                                  vol.Optional("send", default=False): bool})
@websocket_api.async_response
async def ws_year(hass: HomeAssistant, connection, msg) -> None:
    """Jahresrückblick ansehen (alle) bzw. jetzt senden (nur wer einstellen darf)."""
    hd = _hd(hass)
    if hd is None:
        return _not_ready(connection, msg)
    rep = await hd.async_year_review(msg.get("year"))
    if msg["send"] and connection.user and connection.user.is_admin:
        _haus(hass).send(_haus(hass).channels_for("weekly"), rep["title"], rep["text"], key="yearly:test", kind="weekly")
    connection.send_result(msg["id"], rep)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/wachwerk/prep", vol.Optional("idx"): vol.All(int, vol.Range(min=0, max=20)),
                                  vol.Optional("all", default=False): bool, vol.Optional("close", default=False): bool})
@websocket_api.async_response
async def ws_ww_prep(hass: HomeAssistant, connection, msg) -> None:
    """Checkliste „Draußen sichern“ abhaken."""
    ww = _ww(hass)
    if ww is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], {"prep": ww.prep_tick(msg.get("idx"), msg["all"], msg["close"], by=_who(connection))})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/wachwerk/bell_test"})
@require_editor
@websocket_api.async_response
async def ws_ww_bell_test(hass: HomeAssistant, connection, msg) -> None:
    """Gong(s) und Klingel-Licht einmal auslösen – ohne Nachricht."""
    ww = _ww(hass)
    if ww is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], {"done": await ww.async_bell_test()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/wachwerk/alarm", vol.Required("action"): vol.In(["away", "home", "night", "off"])})
@websocket_api.async_response
async def ws_ww_alarm(hass: HomeAssistant, connection, msg) -> None:
    ww = _ww(hass)
    if ww is None:
        return _not_ready(connection, msg)
    await ww.async_alarm(msg["action"], by=_who(connection))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/get"})
@callback
def ws_get(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], get_payload(hass, _may_edit(hass, connection), connection.user.is_admin, getattr(connection.user, "name", None)))


def get_payload(hass: HomeAssistant, is_admin: bool, user_admin: bool, user_name: str | None) -> dict[str, Any]:
    """Alles, was das Panel beim Öffnen lädt (auch für die Vorschau mit echten Daten)."""
    ctl = _ctl(hass)
    return {
            "settings": _settings(hass),
            "rooms": ctl.rooms,
            "plans": ctl.plans,
            # Soll-Sensor je Raum (für den Verlauf auf der Raumseite)
            "target_sensors": {
                room_id: er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"hauswerk_{room_id}_target")
                for room_id in ctl.rooms
            },
            "status": ctl.status(),
            "rollwerk": {"covers": _rw(hass).covers, "profiles": _rw(hass).profiles, "status": _rw(hass).status()} if _rw(hass) else None,
            "lichtwerk": {"lights": _lw(hass).lights, "profiles": _lw(hass).profiles, "status": _lw(hass).status(),
                          "automations": _lw(hass).automations()} if _lw(hass) else None,
            "defaults": TYPE_DEFAULTS,
            "modes": MODES,
            "is_admin": is_admin,
            "user_admin": user_admin,
            "user_name": user_name,
    }


_DIGEST: dict[str, Any] = {"id": None, "keys": {}}


def _digests(status: dict) -> dict[str, int]:
    """Prüfsumme je Bereich des Status – einmal je Meldung berechnet, für alle offenen Panels gemeinsam."""
    if _DIGEST["id"] is not status:
        keys = {}
        for k, v in status.items():
            try:
                keys[k] = hash(json.dumps(v, sort_keys=True, default=str, separators=(",", ":")))
            except (TypeError, ValueError):
                keys[k] = id(v)
        _DIGEST["id"], _DIGEST["keys"] = status, keys
    return _DIGEST["keys"]


def _subdigests(status: dict) -> dict[str, dict[str, int]]:
    """Prüfsummen eine Ebene tiefer (je Raum bzw. je Teil eines Modul-Status) – für Bereiche, die ein dict sind."""
    if _DIGEST.get("sub_id") is not status:
        sub: dict[str, dict[str, int]] = {}
        for k, v in status.items():
            if isinstance(v, dict) and len(v) > 1:
                d = {}
                for k2, v2 in v.items():
                    try:
                        d[str(k2)] = hash(json.dumps(v2, sort_keys=True, default=str, separators=(",", ":")))
                    except (TypeError, ValueError):
                        d[str(k2)] = id(v2)
                sub[k] = d
        _DIGEST["sub_id"], _DIGEST["sub"] = status, sub
    return _DIGEST["sub"]


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/subscribe", vol.Optional("delta"): bool, vol.Optional("parts"): bool})
@callback
def ws_subscribe(hass: HomeAssistant, connection, msg) -> None:
    """Status ans Panel. Mit delta=True nach der ersten vollen Meldung nur noch die geänderten Bereiche
    ({"_delta": true, <Bereich>: …, "_gone": [...]}) – spart bei jeder Änderung den kompletten Status aller Module."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    delta = bool(msg.get("delta"))
    parts = delta and bool(msg.get("parts"))
    last: dict[str, int] = {}
    last_sub: dict[str, dict[str, int]] = {}

    @callback
    def forward(status: dict) -> None:
        if not delta:
            connection.send_message(websocket_api.event_message(msg["id"], status))
            return
        dig = _digests(status)
        sub = _subdigests(status) if parts else {}
        out = status_delta(status, dig, sub, last, last_sub)
        last.clear()
        last.update(dig)
        last_sub.clear()
        last_sub.update(sub)
        if out is None:
            return
        connection.send_message(websocket_api.event_message(msg["id"], out))

    connection.subscriptions[msg["id"]] = ctl.subscribe(forward)
    connection.send_result(msg["id"])
    forward(ctl.status())


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/room/save", vol.Required("room"): dict}
)
@require_editor
@websocket_api.async_response
async def ws_room_save(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    try:
        room = ROOM_SCHEMA(msg["room"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    if room.get("id") and room["id"] not in ctl.rooms:
        room["id"] = None
    if _schedule_error(connection, msg, room.get("schedule")):
        return
    saved = await ctl.async_save_room(room, by=_who(connection))
    connection.send_result(msg["id"], saved)


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/room/delete", vol.Required("room_id"): str}
)
@require_editor
@websocket_api.async_response
async def ws_room_delete(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    await ctl.async_delete_room(msg["room_id"], by=_who(connection))
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/settings/save", vol.Required("settings"): dict}
)
@websocket_api.async_response
async def ws_settings_save(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    # Einstellungen nur mit Recht zum Ändern; Bedienen (Anwesenheit & Co.) dürfen alle
    if not _may_edit(hass, connection) and not set(msg["settings"]) <= OPERATE_KEYS:
        connection.send_error(
            msg["id"],
            "unauthorized",
            "Nur Administratoren dürfen das ändern. Ein Admin kann es unter Einstellungen › Berechtigungen für alle freigeben.",
        )
        return
    try:
        settings = SETTINGS_SCHEMA(msg["settings"])
    except vol.MultipleInvalid as err:
        first = err.errors[0]
        field = ".".join(str(p) for p in first.path) or "?"
        connection.send_error(msg["id"], "invalid_format", f"Ungültiger Wert bei „{field}“: {first.msg}")
        return
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    if not connection.user.is_admin:
        settings.pop("allow_users", None)  # die Freigabe selbst ändern nur Admins
    # Zentrale Einstellungen an den Kern, der Rest an Heizwerk
    house = {k: v for k, v in settings.items() if k in HOUSE_KEYS}
    shutter = {k: v for k, v in settings.items() if k.startswith("rw_")}
    power = {k: v for k, v in settings.items() if k.startswith("kw_")}
    light = {k: v for k, v in settings.items() if k.startswith("lw_")}
    garden = {k: v for k, v in settings.items() if k.startswith("bw_")}
    security = {k: v for k, v in settings.items() if k.startswith("ww_")}
    clean = {k: v for k, v in settings.items() if k.startswith("pw_")}
    printer = {k: v for k, v in settings.items() if k.startswith("dw_")}
    services = {k: v for k, v in settings.items() if k.startswith("hd_")}
    heat = {k: v for k, v in settings.items() if k not in HOUSE_KEYS and not k.startswith(("rw_", "kw_", "lw_", "bw_", "ww_", "pw_", "dw_", "hd_"))}
    if security and _ww(hass):
        await _ww(hass).async_save_settings(security, by=_who(connection))
    if clean and _pw(hass):
        await _pw(hass).async_save_settings(clean, by=_who(connection))
    if printer and _dw(hass):
        await _dw(hass).async_save_settings(printer, by=_who(connection))
    if services and _hd(hass):
        await _hd(hass).async_save_settings(services, by=_who(connection))
    if garden and _bw(hass):
        await _bw(hass).async_save_settings(garden, by=_who(connection))
        await _bw(hass).async_evaluate()
    if light and _lw(hass):
        await _lw(hass).async_save_settings(light, by=_who(connection))
    if shutter and _rw(hass):
        await _rw(hass).async_save_settings(shutter, by=_who(connection))
    if power and _kw(hass):
        await _kw(hass).async_save_settings(power, by=_who(connection))
    if house:
        await _haus(hass).async_save_settings(house, by=_who(connection))
    if heat:
        await ctl.async_save_settings(heat, by=_who(connection))
    elif house:
        await ctl.async_evaluate()
    connection.send_result(msg["id"], _settings(hass))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/heizen/override",
        vol.Required("room_id"): str,
        vol.Optional("temp"): vol.Any(None, TEMP),
        vol.Optional("hours"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0.25, max=72))),
        vol.Optional("boost", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_override(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    if msg["room_id"] not in ctl.rooms:
        connection.send_error(msg["id"], "not_found", "Raum nicht gefunden")
        return
    await ctl.async_set_override(msg["room_id"], msg.get("temp"), msg.get("hours"), msg["boost"], by=_who(connection))
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/links/refresh"})
@require_editor
@websocket_api.async_response
async def ws_links_refresh(hass: HomeAssistant, connection, msg) -> None:
    """Direktverknüpfungen der Homematic-CCU neu lesen (nur lesen)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], await ctl.async_refresh_links(by=_who(connection)))


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/fireplace", vol.Required("room_id"): str, vol.Required("on"): bool}
)
@websocket_api.async_response
async def ws_fireplace(hass: HomeAssistant, connection, msg) -> None:
    """„Kamin in Betrieb“ von Hand – darf jeder (wie Temperatur von Hand)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    if not (ctl.rooms.get(msg["room_id"]) or {}).get("fireplace"):
        connection.send_error(msg["id"], "not_found", "Raum ohne Kamin")
        return
    await ctl.async_set_fireplace(msg["room_id"], msg["on"], by=_who(connection))
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/heizen/report",
        vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=60)),
    }
)
@websocket_api.async_response
async def ws_report(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    rep = ctl.report(msg["days"])
    try:
        rep["_extra"] = await ctl.async_report_extra(msg["days"])
    except Exception:  # noqa: BLE001 - die Zusatzberichte dürfen den Bericht nicht verhindern
        _LOGGER.exception("Zusatzberichte Heizwerk fehlgeschlagen")
    try:
        rep["_flow"] = ctl.flow_need(30)
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Benötigter Vorlauf fehlgeschlagen")
    connection.send_result(msg["id"], rep)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/boiler/history",
                                  vol.Optional("days", default=14): vol.All(vol.Coerce(int), vol.Range(min=1, max=30))})
@websocket_api.async_response
async def ws_boiler_history(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], {"points": await ctl.async_boiler_history(msg["days"])})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/boiler/stats", vol.Required("key"): vol.All(str, vol.Length(max=20)),
                                  vol.Optional("span", default="day"): vol.In(["day", "month", "year"]),
                                  vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0, max=400))})
@websocket_api.async_response
async def ws_boiler_stats(hass: HomeAssistant, connection, msg) -> None:
    """Verlauf eines Werts der Thermengrafik (Tag/Monat/Jahr)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    from .therme import async_value_stats  # noqa: PLC0415
    connection.send_result(msg["id"], await async_value_stats(ctl, msg["key"], msg["span"], msg["offset"]))


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/preheat/reset", vol.Required("room_id"): str}
)
@require_editor
@websocket_api.async_response
async def ws_preheat_reset(hass: HomeAssistant, connection, msg) -> None:
    """Gelernte Aufheizgeschwindigkeit eines Raums vergessen (z. B. nach einem Umbau)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    ctl.heat_rates.pop(msg["room_id"], None)
    ctl._save()
    ctl.log.add("settings", "Aufheizgeschwindigkeit vergessen", f"wird neu gelernt · von {_who(connection)}",
                msg["room_id"], (ctl.rooms.get(msg["room_id"]) or {}).get("name"))
    await ctl.async_evaluate()
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/plan/save", vol.Required("plan"): dict}
)
@require_editor
@websocket_api.async_response
async def ws_plan_save(hass: HomeAssistant, connection, msg) -> None:
    """Gemeinsamen Heizplan anlegen oder ändern."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    try:
        plan = PLAN_SCHEMA(msg["plan"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    if plan.get("id") and plan["id"] not in ctl.plans:
        plan["id"] = None
    if _schedule_error(connection, msg, plan.get("schedule")):
        return
    connection.send_result(msg["id"], await ctl.async_save_plan(plan, by=_who(connection)))


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/heizen/plan/delete", vol.Required("plan_id"): str}
)
@require_editor
@websocket_api.async_response
async def ws_plan_delete(hass: HomeAssistant, connection, msg) -> None:
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    await ctl.async_delete_plan(msg["plan_id"], by=_who(connection))
    connection.send_result(msg["id"], {"rooms": ctl.rooms, "plans": ctl.plans})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/heizen/calendar/import",
        vol.Required("entity_id"): vol.All(str, vol.Match(r"^calendar\.[a-z0-9_]+$")),
        vol.Optional("keyword"): _opt(vol.All(str, vol.Length(max=200))),
        vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
    }
)
@require_editor
@websocket_api.async_response
async def ws_calendar_import(hass: HomeAssistant, connection, msg) -> None:
    """Termine eines Kalenders als Zeitfenster für einen Heizplan lesen (wird nicht gespeichert)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    try:
        blocks = await ctl.async_import_calendar(msg["entity_id"], msg.get("keyword"), msg["days"])
    except Exception as err:  # noqa: BLE001 - Fehler des Kalenders ans Panel melden
        connection.send_error(msg["id"], "calendar_error", f"Kalender nicht lesbar: {err}")
        return
    connection.send_result(msg["id"], {"blocks": blocks})


@websocket_api.websocket_command({
    vol.Required("type"): "hauswerk/kraftwerk/appliance/action",
    vol.Required("device"): str,
    vol.Required("action"): vol.In(["still_running", "finished", "no_run", "ack", "reset", "learn_history"]),
})
@websocket_api.async_response
async def ws_appliance_action(hass: HomeAssistant, connection, msg) -> None:
    """Gerät mit Fertigerkennung: Korrektur (alle Benutzer) bzw. neu lernen / aus dem Verlauf lernen (Bearbeiten)."""
    kw = _kw(hass)
    if kw is None:
        return _not_ready(connection, msg)
    if msg["action"] in ("reset", "learn_history") and not _may_edit(hass, connection):
        connection.send_error(msg["id"], "unauthorized", "Nur mit Berechtigung zum Ändern")
        return
    result = await kw.appliances.async_action(msg["device"], msg["action"], by=_who(connection))
    if not result.get("ok"):
        connection.send_error(msg["id"], "not_possible", result.get("error") or "Nicht möglich")
        return
    connection.send_result(msg["id"], result)


BACKUP_KEYS = ["hauswerk.haus", "hauswerk.heizen", "hauswerk.rollwerk", "hauswerk.kraftwerk", "hauswerk.geraete", "hauswerk.lichtwerk",
               "hauswerk.beetwerk", "hauswerk.wachwerk", "hauswerk.putzwerk", "hauswerk.druckwerk", "hauswerk.dienste"]


HEALTH_TIPS = {
    "zha": "Zigbee (ZHA): Gerät näher an einen Router (Steckdose, Leuchte mit Dauerstrom) bringen bzw. Batterie prüfen; notfalls neu koppeln.",
    "mqtt": "Zigbee2MQTT/MQTT: Läuft der Zigbee2MQTT-Dienst? In Zigbee2MQTT „Zuletzt gesehen“ prüfen, ggf. neu koppeln.",
    "homematicip_local": "Homematic: Funk zur CCU prüfen (Duty Cycle, Abstand), Batterie wechseln; in der CCU unter „Servicemeldungen“ nachsehen.",
    "homematic": "Homematic: Funk zur CCU prüfen (Duty Cycle, Abstand), Batterie wechseln; in der CCU unter „Servicemeldungen“ nachsehen.",
    "hue": "Philips Hue: Strom der Leuchte (Wandschalter an?) und Abstand zur Bridge prüfen.",
    "shelly": "Shelly: WLAN-Empfang und Strom prüfen; Gerät im Browser über seine IP aufrufen.",
    "tasmota": "Tasmota: WLAN-Empfang und Strom prüfen; Weboberfläche über die IP aufrufen.",
    "esphome": "ESPHome: Strom und WLAN prüfen; im ESPHome-Dashboard sehen, ob es online ist.",
    "fritz": "FRITZ!Box: Ist das Gerät im Heimnetz der FRITZ!Box angemeldet? WLAN-Empfang prüfen.",
    "fritzbox": "FRITZ!DECT: Abstand zur FRITZ!Box bzw. zum Repeater und Batterie prüfen.",
    "roborock": "Roborock: WLAN des Roboters prüfen; in der Roborock-App sehen, ob er online ist.",
    "mobile_app": "Home-Assistant-App: Ist die App auf dem Gerät noch angemeldet?",
}


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/health/device", vol.Required("device_id"): vol.All(str, vol.Length(max=64))})
@websocket_api.async_response
async def ws_health_device(hass: HomeAssistant, connection, msg) -> None:
    """Geräte-Gesundheit: Erreichbarkeit, Integration(en), Entitäten mit Zustand und ein Tipp je Integration."""
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er  # noqa: PLC0415
    dreg, reg = dr.async_get(hass), er.async_get(hass)
    dev = dreg.async_get(msg["device_id"])
    if dev is None:
        connection.send_error(msg["id"], "not_found", "Gerät nicht gefunden")
        return
    area = ar.async_get(hass).async_get_area(dev.area_id) if dev.area_id else None
    integ = []
    for eid in dev.config_entries:
        e = hass.config_entries.async_get_entry(eid)
        if e is None:
            continue
        integ.append({"domain": e.domain, "title": e.title, "state": str(e.state.value if hasattr(e.state, "value") else e.state),
                      "reason": e.reason, "tip": HEALTH_TIPS.get(e.domain)})
    ents = []
    for ent in er.async_entries_for_device(reg, dev.id):
        if ent.disabled_by:
            continue
        st = hass.states.get(ent.entity_id)
        ents.append({"entity_id": ent.entity_id, "name": (st.name if st else None) or ent.original_name or ent.entity_id,
                     "state": st.state if st else "fehlt", "unit": (st.attributes.get("unit_of_measurement") if st else None),
                     "dc": (st.attributes.get("device_class") if st else None), "changed": st.last_changed.timestamp() if st else None,
                     "updated": st.last_updated.timestamp() if st else None, "platform": ent.platform})
    ents.sort(key=lambda x: (x["state"] not in ("unavailable", "fehlt"), x["name"]))
    bad = [x for x in ents if x["state"] in ("unavailable", "fehlt")]
    ok = [x for x in ents if x not in bad]
    last_ok = max((x["updated"] or 0 for x in ok), default=None) or None
    since = min((x["changed"] or 0 for x in bad), default=None) if bad and not ok else None
    via = dreg.async_get(dev.via_device_id) if dev.via_device_id else None
    connection.send_result(msg["id"], {
        "id": dev.id, "name": dev.name_by_user or dev.name, "area": area.name if area else None, "manufacturer": dev.manufacturer, "model": dev.model,
        "sw": dev.sw_version, "hw": dev.hw_version, "via": (via.name_by_user or via.name) if via else None,
        "status": "offline" if bad and not ok else "teilweise" if bad else "online", "since": since, "last_ok": last_ok,
        "integrations": integ, "entities": ents[:40], "n_entities": len(ents), "n_bad": len(bad),
    })


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/backup/export"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_backup_export(hass: HomeAssistant, connection, msg) -> None:
    """Sicherung: alle Einstellungen und gelernten Werte von Hauswerk (ohne Protokoll und Fotos) als ein JSON."""
    from homeassistant.helpers.storage import Store  # noqa: PLC0415
    from .const import DOMAIN  # noqa: PLC0415
    data: dict[str, Any] = {}
    for key in BACKUP_KEYS:
        try:
            v = await Store(hass, 1, key).async_load()
        except Exception:  # noqa: BLE001
            v = None
        if v is not None:
            data[key] = v
    ver = next((e.version for e in hass.config_entries.async_entries(DOMAIN)), None)
    from homeassistant.loader import async_get_integration  # noqa: PLC0415
    try:
        ver = str((await async_get_integration(hass, DOMAIN)).version)
    except Exception:  # noqa: BLE001
        pass
    connection.send_result(msg["id"], {"hauswerk_backup": 1, "version": ver, "created": dt_util.utcnow().isoformat(), "stores": data})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/backup/import", vol.Required("backup"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_backup_import(hass: HomeAssistant, connection, msg) -> None:
    """Sicherung zurückspielen: Hauswerk anhalten, Speicher ersetzen, neu starten."""
    from homeassistant.helpers.storage import Store  # noqa: PLC0415
    from .const import DOMAIN  # noqa: PLC0415
    b = msg["backup"]
    stores = b.get("stores") if b.get("hauswerk_backup") == 1 else None
    if not isinstance(stores, dict) or not stores or any(k not in BACKUP_KEYS or not isinstance(v, dict) for k, v in stores.items()):
        connection.send_error(msg["id"], "invalid_format", "Keine gültige Hauswerk-Sicherung")
        return
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)), None)
    if entry is None:
        connection.send_error(msg["id"], "not_ready", "Hauswerk ist nicht eingerichtet")
        return
    connection.send_result(msg["id"], {"restored": sorted(stores)})

    async def run() -> None:
        await hass.config_entries.async_unload(entry.entry_id)
        for key, val in stores.items():
            await Store(hass, 1, key).async_save(val)
        await hass.config_entries.async_setup(entry.entry_id)
        _LOGGER.warning("Hauswerk: Sicherung vom %s zurückgespielt (%s)", b.get("created"), ", ".join(sorted(stores)))

    hass.async_create_task(run())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/bell", vol.Required("op"): vol.In(["seen", "run"]),
                                  vol.Optional("key"): vol.All(str, vol.Length(max=200)),
                                  vol.Optional("token"): vol.All(str, vol.Match(r"^[0-9a-f]{6,32}$"))})
@websocket_api.async_response
async def ws_bell(hass: HomeAssistant, connection, msg) -> None:
    """Hauswerk-Glocke: „Gesehen“ (eine bzw. alle) oder einen Knopf der Nachricht ausführen – gilt auf allen Geräten."""
    haus = _haus(hass)
    if haus is None:
        return _not_ready(connection, msg)
    if msg["op"] == "run":
        ok = await haus.async_run_action(msg.get("token") or "", getattr(connection.user, "id", None))
        connection.send_result(msg["id"], {"ok": ok, "bell": haus.bell_list()})
        return
    n = haus.bell_seen(msg.get("key"), by=_who(connection))
    connection.send_result(msg["id"], {"seen": n, "bell": haus.bell_list()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/notify/test", vol.Optional("channels"): CHANNELS,
                                  vol.Optional("title"): vol.All(str, vol.Length(max=80)),
                                  vol.Optional("message"): vol.All(str, vol.Length(max=300))})
@require_editor
@websocket_api.async_response
async def ws_notify_test(hass: HomeAssistant, connection, msg) -> None:
    """Testnachricht – ausdrücklich ausgelöst – an die übergebenen bzw. die Standard-Kanäle; Ergebnis je Kanal."""
    haus = _haus(hass)
    if haus is None:
        return _not_ready(connection, msg)
    channels = msg.get("channels")
    if channels is None:
        channels = haus.channels_for()
    if not channels:
        connection.send_error(msg["id"], "no_targets", "Erst einen Kanal auswählen")
        return
    result = await haus.async_test_notify(by=_who(connection), channels=channels, title=msg.get("title"), message=msg.get("message"))
    connection.send_result(msg["id"], {"results": result})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/notify/live_test",
                                  vol.Optional("channel"): vol.All(str, vol.Match(r"^(svc:mobile_app_|ent:notify\.)[a-z0-9_]+$"))})
@require_editor
@websocket_api.async_response
async def ws_live_test(hass: HomeAssistant, connection, msg) -> None:
    """Probe-Kachel: 2 Minuten mit Countdown auf dem Sperrbildschirm, dann von selbst weg."""
    haus = _haus(hass)
    if haus is None:
        return _not_ready(connection, msg)
    one = msg.get("channel")
    chans = [f"svc:{haus.app_service(one)}"] if one and haus.app_service(one) else haus.live_channels("test")
    if not chans:
        connection.send_error(msg["id"], "no_targets", "Kein Empfänger mit Live-Kacheln – erst bei einer App Live-Kacheln einschalten")
        return
    haus.live_test(chans)
    connection.send_result(msg["id"], {"channels": [haus.channel_name(c) for c in chans]})


_CONTACT = _opt(vol.All(str, vol.Match(r"^(binary_sensor|input_boolean|sensor)\.[a-z0-9_]+$")))
COVER_SCHEMA = vol.Schema(
    {
        vol.Optional("profile"): vol.All(str, vol.Length(min=1, max=40)),
        vol.Optional("room"): _opt(vol.All(str, vol.Length(max=40))),
        vol.Optional("contacts"): _opt(vol.In(["none"])),
        vol.Optional("contact_open"): _CONTACT,
        vol.Optional("contact_tilted"): _CONTACT,
        vol.Optional("storm"): bool,
        vol.Optional("auto"): bool,
    },
    extra=vol.REMOVE_EXTRA,
)


def _profile_schema() -> vol.Schema:
    """Profil-Felder aus PROFILE_SPEC: Art bestimmt die Prüfung."""
    from .rollwerk import PROFILE_SPEC

    kinds = {
        "bool": bool,
        "num": _opt(vol.All(vol.Coerce(float), vol.Range(min=-100000, max=200000))),
        "time": _hm,
        "text": vol.All(str, vol.Length(max=60)),
        "entity": _opt(ENTITY),
        "list": vol.All([vol.All(str, vol.Length(max=40))], vol.Length(max=20)),
        "choice": vol.All(str, vol.Length(max=20)),
    }
    return vol.Schema({vol.Optional(k): kinds[kind] for k, (_d, kind) in PROFILE_SPEC.items()}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/rollwerk/profile/save",
        vol.Optional("profile_id"): vol.Any(None, vol.All(str, vol.Length(max=40))),
        vol.Required("profile"): dict,
    }
)
@require_editor
@websocket_api.async_response
async def ws_rw_profile_save(hass: HomeAssistant, connection, msg) -> None:
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    try:
        prof = _profile_schema()(msg["profile"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    pid = await rw.async_save_profile(msg.get("profile_id"), prof, by=_who(connection))
    connection.send_result(msg["id"], {"profile_id": pid, "profiles": rw.profiles})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/rollwerk/profile/delete",
        vol.Required("profile_id"): vol.All(str, vol.Length(max=40)),
        vol.Optional("replace_with"): vol.Any(None, vol.All(str, vol.Length(max=40))),
    }
)
@require_editor
@websocket_api.async_response
async def ws_rw_profile_delete(hass: HomeAssistant, connection, msg) -> None:
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    await rw.async_delete_profile(msg["profile_id"], msg.get("replace_with"), by=_who(connection))
    connection.send_result(msg["id"], {"profiles": rw.profiles, "covers": rw.covers})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/rollwerk/subscribe"})
@callback
def ws_rw_subscribe(hass: HomeAssistant, connection, msg) -> None:
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)

    @callback
    def forward(status: dict) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], status))

    connection.subscriptions[msg["id"]] = rw.subscribe(forward)
    connection.send_result(msg["id"])
    forward(rw.status())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/rollwerk/scene", vol.Required("scene"): str, vol.Required("on"): bool})
@websocket_api.async_response
async def ws_rw_scene(hass: HomeAssistant, connection, msg) -> None:
    """Szene für heute starten bzw. beenden (bedienen – dürfen alle)."""
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    try:
        await rw.async_scene(msg["scene"], msg["on"], by=_who(connection))
    except ValueError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(msg["id"], rw.status())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/rollwerk/gate", vol.Required("entity"): vol.Match(r"^cover\.[a-z0-9_]+$"),
                                  vol.Required("cmd"): vol.In(["open", "close", "stop"])})
@websocket_api.async_response
async def ws_rw_gate(hass: HomeAssistant, connection, msg) -> None:
    """Garagentor von Hand (bedienen – dürfen alle): sicheres Umschalten, Wiederholen bei geschlucktem Befehl."""
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    hass.async_create_task(rw.async_gate(msg["entity"], msg["cmd"], by=_who(connection)))
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/rollwerk/learn", vol.Required("suggestion"): str, vol.Required("accept"): bool})
@require_editor
@websocket_api.async_response
async def ws_rw_learn(hass: HomeAssistant, connection, msg) -> None:
    """Vorschlag aus Handkorrekturen übernehmen bzw. ablehnen (30 Tage Ruhe)."""
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    await rw.async_learn(msg["suggestion"], msg["accept"], by=_who(connection))
    connection.send_result(msg["id"], rw.status())


@websocket_api.websocket_command(
    {vol.Required("type"): "hauswerk/rollwerk/cover/save", vol.Required("entity_id"): ENTITY, vol.Required("cover"): dict}
)
@require_editor
@websocket_api.async_response
async def ws_rw_cover_save(hass: HomeAssistant, connection, msg) -> None:
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    try:
        cfg = COVER_SCHEMA(msg["cover"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    await rw.async_save_cover(msg["entity_id"], cfg, by=_who(connection))
    connection.send_result(msg["id"], {"covers": rw.covers, "profiles": rw.profiles})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/rollwerk/command",
        vol.Required("entity_ids"): vol.All([vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$"))], vol.Length(min=1, max=60)),
        vol.Required("action"): vol.In(["open", "close", "stop", "position", "resume"]),
        vol.Optional("position"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    }
)
@websocket_api.async_response
async def ws_rw_command(hass: HomeAssistant, connection, msg) -> None:
    """Rollläden von Hand fahren (dürfen alle Benutzer)."""
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    await rw.async_command(msg["entity_ids"], msg["action"], msg.get("position"), by=_who(connection))
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): "hauswerk/rollwerk/calibration",
        vol.Required("entity_id"): vol.All(str, vol.Match(r"^cover\.[a-z0-9_]+$")),
        vol.Required("action"): vol.In(["get", "read", "set", "run"]),
        vol.Optional("ref_runs"): vol.All(vol.Coerce(int), vol.Range(min=0, max=255)),
    }
)
@websocket_api.async_response
async def ws_rw_calibration(hass: HomeAssistant, connection, msg) -> None:
    """Kalibrierung eines Rollladens: ansehen, Aktor lesen, Referenzfahrt einstellen (Admin), Kalibrierfahrt starten."""
    rw = _rw(hass)
    if rw is None:
        return _not_ready(connection, msg)
    eid, action = msg["entity_id"], msg["action"]
    if action == "set" and not _may_edit(hass, connection):
        connection.send_error(msg["id"], "unauthorized", "Nur Administratoren dürfen Aktor-Einstellungen ändern")
        return
    try:
        if action == "read":
            res = await rw.async_cal_read(eid)
        elif action == "set":
            res = await rw.async_cal_set(eid, msg.get("ref_runs", 0), by=_who(connection))
        elif action == "run":
            started = await rw.async_calibrate(eid, by=_who(connection))
            res = {**rw.cal_info(eid), "started": started}
        else:
            res = rw.cal_info(eid)
    except Exception as err:  # noqa: BLE001 - CCU nicht erreichbar u. Ä.
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], res)


# ---------------------------------------------------------------- Lichtwerk
def _lw_profile_schema() -> vol.Schema:
    from .light_logic import LW_PROFILE_SPEC

    kinds = {
        "bool": bool,
        "num": _opt(vol.All(vol.Coerce(float), vol.Range(min=-100000, max=200000))),
        "time": _hm,
        "text": vol.All(str, vol.Length(max=60)),
        "entity": _opt(ENTITY),
        "list": vol.All([vol.Any(vol.All(str, vol.Length(max=80)), vol.All(vol.Coerce(int), vol.Range(min=0, max=6)))], vol.Length(max=20)),
        "choice": vol.All(str, vol.Length(max=20)),
        "scenes": vol.All([vol.Schema({
            vol.Required("from"): _hm,
            vol.Optional("name"): vol.Any(None, vol.All(str, vol.Length(max=30))),
            vol.Optional("brightness"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1, max=100))),
            vol.Optional("kelvin"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=2000, max=6500))),
        }, extra=vol.REMOVE_EXTRA)], vol.Length(max=8)),
    }
    return vol.Schema({vol.Optional(k): kinds[kind] for k, (_d, kind) in LW_PROFILE_SPEC.items()}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command({
    vol.Required("type"): "hauswerk/lichtwerk/curve",
    vol.Required("profile"): dict,
})
@websocket_api.async_response
async def ws_lw_curve(hass: HomeAssistant, connection, msg) -> None:
    """Tageskurve eines (auch ungespeicherten) Profils: Helligkeit und Lichtfarbe über den Tag."""
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    try:
        prof = _lw_profile_schema()(msg["profile"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    connection.send_result(msg["id"], lw.curve(prof))


LIGHT_ID = vol.All(str, vol.Match(r"^(light|switch|input_boolean)\.[a-z0-9_]+$"))
LIGHT_SCHEMA = vol.Schema({
    vol.Optional("profile"): vol.All(str, vol.Length(max=40)),
    vol.Optional("auto"): bool,
    vol.Optional("name"): vol.Any(None, vol.All(str, vol.Length(max=40))),
    vol.Optional("watt"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=5000))),
    vol.Optional("role"): vol.Any(None, vol.In(["ceiling", "task", "accent", "night", "none"])),
    vol.Optional("icon"): vol.Any(None, vol.All(str, vol.Match(r"^mdi:[a-z0-9-]{1,60}$"))),
}, extra=vol.REMOVE_EXTRA)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/lichtwerk/subscribe"})
@callback
def ws_lw_subscribe(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)

    @callback
    def forward(status: dict) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], status))

    connection.subscriptions[msg["id"]] = lw.subscribe(forward)
    connection.send_result(msg["id"])
    forward(lw.status())


@websocket_api.websocket_command({
    vol.Required("type"): "hauswerk/lichtwerk/profile/save",
    vol.Optional("profile_id"): vol.Any(None, vol.All(str, vol.Length(max=40))),
    vol.Required("profile"): dict,
})
@require_editor
@websocket_api.async_response
async def ws_lw_profile_save(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    try:
        prof = _lw_profile_schema()(msg["profile"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    pid = await lw.async_save_profile(msg.get("profile_id"), prof, by=_who(connection))
    connection.send_result(msg["id"], {"profile_id": pid, "profiles": lw.profiles})


@websocket_api.websocket_command({
    vol.Required("type"): "hauswerk/lichtwerk/profile/delete",
    vol.Required("profile_id"): vol.All(str, vol.Length(max=40)),
    vol.Optional("replace_with"): vol.Any(None, vol.All(str, vol.Length(max=40))),
})
@require_editor
@websocket_api.async_response
async def ws_lw_profile_delete(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    await lw.async_delete_profile(msg["profile_id"], msg.get("replace_with"), by=_who(connection))
    connection.send_result(msg["id"], {"profiles": lw.profiles, "lights": lw.lights})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/lichtwerk/light/save", vol.Required("entity_id"): LIGHT_ID,
                                  vol.Required("light"): dict})
@require_editor
@websocket_api.async_response
async def ws_lw_light_save(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    try:
        cfg = LIGHT_SCHEMA(msg["light"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    await lw.async_save_light(msg["entity_id"], cfg, by=_who(connection))
    connection.send_result(msg["id"], {"lights": lw.lights, "settings": _settings(hass)})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/lichtwerk/light/remove", vol.Required("entity_id"): LIGHT_ID})
@require_editor
@websocket_api.async_response
async def ws_lw_light_remove(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    await lw.async_remove_light(msg["entity_id"], by=_who(connection))
    connection.send_result(msg["id"], {"lights": lw.lights, "settings": _settings(hass)})


@websocket_api.websocket_command({
    vol.Required("type"): "hauswerk/lichtwerk/command",
    vol.Required("entity_ids"): vol.All([LIGHT_ID], vol.Length(min=1, max=80)),
    vol.Required("action"): vol.In(["on", "off", "resume"]),
    vol.Optional("brightness"): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    vol.Optional("kelvin"): vol.All(vol.Coerce(int), vol.Range(min=1000, max=10000)),
    vol.Optional("rgb"): vol.All([vol.All(vol.Coerce(int), vol.Range(min=0, max=255))], vol.Length(min=3, max=3)),
})
@websocket_api.async_response
async def ws_lw_command(hass: HomeAssistant, connection, msg) -> None:
    """Licht von Hand schalten (dürfen alle Benutzer)."""
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    await lw.async_command(msg["entity_ids"], msg["action"], msg.get("brightness"), by=_who(connection), kelvin=msg.get("kelvin"), rgb=msg.get("rgb"))
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/lichtwerk/links/refresh"})
@require_editor
@websocket_api.async_response
async def ws_lw_links_refresh(hass: HomeAssistant, connection, msg) -> None:
    """Direktverknüpfungen der Leuchten aus der Homematic-CCU neu lesen (nur lesen)."""
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    res = await lw.async_refresh_links(by=_who(connection))
    await lw.async_evaluate()
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/lichtwerk/automation/off",
                                  vol.Required("entity_id"): vol.All(str, vol.Match(r"^automation\.[a-z0-9_]+$"))})
@require_editor
@websocket_api.async_response
async def ws_lw_automation_off(hass: HomeAssistant, connection, msg) -> None:
    lw = _lw(hass)
    if lw is None:
        return _not_ready(connection, msg)
    await lw.async_automation_off(msg["entity_id"], by=_who(connection))
    connection.send_result(msg["id"], {"automations": lw.automations()})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/log/get"})
@callback
def ws_log_get(hass: HomeAssistant, connection, msg) -> None:
    """Protokoll der letzten Tage (alle Module)."""
    log = _log(hass)
    if log is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], {"entries": log.entries, "days": LOG_DAYS})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/log/subscribe"})
@callback
def ws_log_subscribe(hass: HomeAssistant, connection, msg) -> None:
    """Neue Protokoll-Einträge live ans Panel schicken."""
    log = _log(hass)
    if log is None:
        return _not_ready(connection, msg)

    @callback
    def forward(entry: dict) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], entry))

    connection.subscriptions[msg["id"]] = log.subscribe(forward)
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/perf"})
@websocket_api.async_response
async def ws_perf(hass: HomeAssistant, connection, msg) -> None:
    """Leistung: Messwerte von Hauswerk (Server) und die Berichte der Panels."""
    from . import perf  # noqa: PLC0415
    connection.send_result(msg["id"], perf.summary())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/perf/report", vol.Required("device"): vol.All(str, vol.Length(max=60)),
                                  vol.Required("report"): vol.All(dict, vol.Length(max=60))})
@websocket_api.async_response
async def ws_perf_report(hass: HomeAssistant, connection, msg) -> None:
    """Ein Panel meldet seine Messwerte (Laden, Zeichnen, Meldungen) – je Gerät der letzte Bericht."""
    from . import perf  # noqa: PLC0415
    perf.panel_report(msg["device"], msg["report"])
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/perf/reset"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_perf_reset(hass: HomeAssistant, connection, msg) -> None:
    from . import perf  # noqa: PLC0415
    perf.reset()
    connection.send_result(msg["id"], perf.summary())


@websocket_api.websocket_command({vol.Required("type"): "hauswerk/heizen/curve", vol.Required("action"): vol.In(["get", "start", "revert", "end"]),
                                  vol.Optional("value"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=4))})
@websocket_api.async_response
async def ws_curve(hass: HomeAssistant, connection, msg) -> None:
    """Heizkurve begleiten: Vorschlag und laufender Test; starten, zurücknehmen, beenden (Admin)."""
    ctl = _ctl(hass)
    if ctl is None:
        return _not_ready(connection, msg)
    if msg["action"] != "get" and not _may_edit(hass, connection):
        connection.send_error(msg["id"], "unauthorized", "Nur Administratoren dürfen die Heizkurve ändern")
        return
    if msg["action"] == "get":
        connection.send_result(msg["id"], ctl.curve_info(with_suggestion=True))
        return
    try:
        res = await ctl.async_curve(msg["action"], msg.get("value"), by=_who(connection))
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], res)


COMMANDS = (
    ws_get,
    ws_pw_cmd,
    ws_dw_cmd,
    ws_dw_stock,
    ws_ww_security,
    ws_ww_network,
    ws_subscribe,
    ws_room_save,
    ws_room_delete,
    ws_settings_save,
    ws_override,
    ws_fireplace,
    ws_links_refresh,
    ws_report,
    ws_preheat_reset,
    ws_plan_save,
    ws_plan_delete,
    ws_calendar_import,
    ws_notify_test,
    ws_bell,
    ws_live_test,
    ws_backup_export,
    ws_health_device,
    ws_backup_import,
    ws_rw_subscribe,
    ws_rw_cover_save,
    ws_rw_command,
    ws_rw_calibration,
    ws_lw_subscribe,
    ws_lw_profile_save,
    ws_lw_curve,
    ws_lw_profile_delete,
    ws_lw_light_save,
    ws_lw_light_remove,
    ws_lw_command,
    ws_lw_automation_off,
    ws_lw_links_refresh,
    ws_bw_water,
    ws_bw_stop,
    ws_bw_busy,
    ws_bw_skip,
    ws_bw_timer,
    ws_boiler_history,
    ws_boiler_stats,
    ws_hd_get,
    ws_task_done,
    ws_task_snooze,
    ws_ticket,
    ws_ticket_note,
    ws_ticket_delete,
    ws_update,
    ws_task_photo,
    ws_weekly,
    ws_brief,
    ws_autos,
    ws_year,
    ws_ww_alarm,
    ws_ww_bell_test,
    ws_ww_prep,
    ws_rw_scene,
    ws_rw_gate,
    ws_rw_learn,
    ws_rw_profile_save,
    ws_rw_profile_delete,
    ws_log_get,
    ws_log_subscribe,
    ws_perf,
    ws_curve,
    ws_perf_report,
    ws_perf_reset,
    ws_appliance_action,
    ws_ack,
    ws_tagesplan,
    ws_tagesplan_skip,
)


@callback
def async_register(hass: HomeAssistant) -> None:
    key = f"{DOMAIN}_ws_registered"
    if hass.data.get(key):
        return
    for command in COMMANDS:
        websocket_api.async_register_command(hass, command)
    hass.data[key] = True
