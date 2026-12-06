"""Batterie-Meldungen nur aus der Integration „Battery Notes“.

Battery Notes legt je Gerät u. a. an:
- ``binary_sensor.<gerät>_battery_plus_low`` – „Batterie fast leer“ nach der Grenze, die in Battery Notes eingestellt ist,
- ``sensor.<gerät>_battery_plus`` – Ladestand,
- ``sensor.<gerät>_battery_type`` – Batterie-Typ,
- ``button.<gerät>_battery_replaced`` – „Batterie ersetzt“ (bzw. die Aktion ``battery_notes.set_battery_replaced``).
Hauswerk meldet „Batterie schwach“ nur für Geräte in Battery Notes: „Batterie fast leer“ von dort oder dessen Ladestand (Battery+)
bis zur Grenze in Hauswerk – und trägt einen Wechsel dort ein.
"""
from __future__ import annotations

from typing import Any

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import entity_registry as er

LOW_SUFFIX = "_battery_plus_low"


def _dev_entities(hass: HomeAssistant, device_id: str | None) -> list[str]:
    if not device_id:
        return []
    try:
        reg = er.async_get(hass)
        return [e.entity_id for e in er.async_entries_for_device(reg, device_id)]
    except Exception:  # noqa: BLE001
        return []


def device_of(hass: HomeAssistant, entity_id: str) -> str | None:
    try:
        ent = er.async_get(hass).async_get(entity_id)
    except Exception:  # noqa: BLE001
        return None
    return getattr(ent, "device_id", None) if ent is not None else None


def low_entity(hass: HomeAssistant, device_id: str | None) -> str | None:
    """Der „Batterie fast leer“-Sensor von Battery Notes am Gerät (oder None, wenn Battery Notes das Gerät nicht kennt)."""
    return next((e for e in _dev_entities(hass, device_id) if e.startswith("binary_sensor.") and e.endswith(LOW_SUFFIX)), None)


def device_low(hass: HomeAssistant, device_id: str | None, limit: float | None = None) -> bool | None:
    """Schwach laut Battery Notes: „Batterie fast leer“ an oder – mit Grenze – Ladestand von Battery Notes (Battery+) bis zur Grenze.
    None = Battery Notes kennt das Gerät nicht bzw. meldet nichts."""
    eid = low_entity(hass, device_id)
    if not eid:
        return None
    st = hass.states.get(eid)
    flag = st.state == "on" if st is not None and st.state in ("on", "off") else None
    lvl = info(hass, device_id)["level"] if limit is not None else None
    if flag or (lvl is not None and lvl <= limit):
        return True
    return False if (flag is not None or lvl is not None) else None


def info(hass: HomeAssistant, device_id: str | None) -> dict[str, Any]:
    """Ladestand, Typ und Knopf „Batterie ersetzt“ aus Battery Notes."""
    ids = _dev_entities(hass, device_id)
    lvl = next((e for e in ids if e.startswith("sensor.") and e.endswith("_battery_plus")), None)
    typ = next((e for e in ids if e.startswith("sensor.") and e.endswith("_battery_type")), None)
    btn = next((e for e in ids if e.startswith("button.") and e.endswith("_battery_replaced")), None)
    level = None
    if lvl and hass.states.get(lvl) is not None:
        try:
            level = float(hass.states.get(lvl).state)
        except (TypeError, ValueError):
            level = None
    t = hass.states.get(typ).state if typ and hass.states.get(typ) is not None else None
    return {"level": level, "type": t if t not in ("unknown", "unavailable", None, "") else None, "button": btn, "low": low_entity(hass, device_id)}


async def async_replaced(hass: HomeAssistant, device_id: str | None, button: str | None = None, context: Context | None = None) -> str | None:
    """Wechsel in Battery Notes eintragen: Knopf „Batterie ersetzt“, sonst Aktion battery_notes.set_battery_replaced."""
    btn = button or info(hass, device_id).get("button")
    if btn:
        await hass.services.async_call("button", "press", {"entity_id": btn}, blocking=True, context=context)
        return btn
    if device_id and hass.services.has_service("battery_notes", "set_battery_replaced"):
        await hass.services.async_call("battery_notes", "set_battery_replaced", {"device_id": device_id}, blocking=True, context=context)
        return "battery_notes.set_battery_replaced"
    return None
