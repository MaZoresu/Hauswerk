"""Vorschau mit echten Daten: Schnappschuss von allem, was das Panel zeigt – für Tests und die Entwickler-Vorschau.

Aktion `hauswerk.vorschau_daten` (nur lesen, nur für Administratoren) liefert:
  get       – dasselbe wie beim Öffnen des Panels (Einstellungen, Räume, Pläne, Status aller Module)
  states    – Zustände aller Entitäten mit den Attributen, die das Panel nutzt
  areas, devices, entities – Bereiche, Geräte und Entitäten (nur Zuordnung und Namen)

Unkenntlich gemacht werden E-Mail-Adressen, IP- und MAC-Adressen, Zugangs-Token, Bild-Adressen, Koordinaten und
Benutzer-IDs. Der Schnappschuss gehört nicht ins Repository (dev/snap/ ist ausgeschlossen).
"""
from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

SERVICE = "vorschau_daten"

# Attribute, die das Panel liest (alles andere bleibt weg – kleiner und ohne Überraschungen)
ATTRS = {
    "friendly_name", "unit_of_measurement", "device_class", "state_class", "icon", "options",
    "hvac_action", "hvac_mode", "hvac_modes", "current_temperature", "temperature", "target_temp_low", "target_temp_high",
    "min_temp", "max_temp", "target_temp_step", "preset_mode", "preset_modes", "current_humidity", "humidity",
    "current_position", "current_tilt_position", "brightness", "color_mode", "supported_color_modes", "color_temp_kelvin",
    "min_color_temp_kelvin", "max_color_temp_kelvin", "rgb_color", "effect", "effect_list", "supported_features",
    "battery_level", "fan_speed", "fan_speed_list", "status", "rooms", "calibration_points",
    "temperature_unit", "pressure", "wind_speed", "wind_bearing", "wind_gust_speed", "cloud_coverage", "uv_index", "visibility",
    "elevation", "azimuth", "next_rising", "next_setting", "rising", "source", "in_progress", "installed_version",
    "latest_version", "release_url", "title", "auto_update", "skipped_version", "release_summary", "update_percentage",
    "min", "max", "step", "mode", "event_type", "event_types", "media_title", "media_artist", "volume_level",
    "start_time", "end_time", "message", "all_day", "description", "location_name", "editable", "restored",
}
SECRET_KEYS = {"access_token", "entity_picture", "token", "password", "api_key", "latitude", "longitude", "gps_accuracy",
               "user_id", "context_user_id", "ip", "ip_address", "mac", "mac_address", "serial_number", "sn", "ssid", "bssid"}
RX = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "person@example.org"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "192.0.2.1"),
    (re.compile(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b"), "00:00:5e:00:53:01"),
    (re.compile(r"token=[\w.-]+"), "token=x"),
]


def scrub(value: Any, depth: int = 0) -> Any:
    """Geheimes unkenntlich machen (rekursiv)."""
    if depth > 40:
        return None
    if isinstance(value, dict):
        return {k: ("…" if str(k).lower() in SECRET_KEYS else scrub(v, depth + 1)) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [scrub(v, depth + 1) for v in value]
    if isinstance(value, str):
        for rx, repl in RX:
            value = rx.sub(repl, value)
        return value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)


def snapshot(hass: HomeAssistant) -> dict[str, Any]:
    from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er  # noqa: PLC0415

    from .api import get_payload  # noqa: PLC0415

    states = {}
    for st in hass.states.async_all():
        states[st.entity_id] = {"state": st.state, "attributes": {k: v for k, v in st.attributes.items() if k in ATTRS},
                                "last_changed": st.last_changed.isoformat(), "last_updated": st.last_updated.isoformat()}
    areas = {a.id: {"area_id": a.id, "name": a.name, "floor_id": getattr(a, "floor_id", None), "icon": a.icon} for a in ar.async_get(hass).async_list_areas()}
    devices = {d.id: {"id": d.id, "area_id": d.area_id, "name": d.name_by_user or d.name, "manufacturer": d.manufacturer, "model": d.model}
               for d in dr.async_get(hass).devices.values()}
    entities = {e.entity_id: {"entity_id": e.entity_id, "device_id": e.device_id, "area_id": e.area_id, "platform": e.platform,
                              "name": e.name, "hidden": bool(e.hidden_by), "entity_category": str(e.entity_category) if e.entity_category else None}
                for e in er.async_get(hass).entities.values()}
    return scrub({"get": get_payload(hass, True, True, "Vorschau"), "states": states, "areas": areas, "devices": devices, "entities": entities})


def async_setup(hass: HomeAssistant) -> None:
    from homeassistant.core import SupportsResponse  # noqa: PLC0415

    from .const import DOMAIN  # noqa: PLC0415

    if hass.services.has_service(DOMAIN, SERVICE):
        return

    async def _handle(call) -> dict[str, Any]:
        uid = call.context.user_id
        user = await hass.auth.async_get_user(uid) if uid else None
        if user is not None and not user.is_admin:
            from homeassistant.exceptions import Unauthorized  # noqa: PLC0415

            raise Unauthorized()
        return snapshot(hass)

    hass.services.async_register(DOMAIN, SERVICE, _handle, supports_response=SupportsResponse.ONLY)
