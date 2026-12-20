"""Kalender-Hilfen als Aktion: Einzeltermine (Geburtstage, Jahrestage) in jährliche Serien umwandeln.

Die Dienste von Home Assistant (calendar.create_event) können keine Wiederholung anlegen; die
Kalender-Entität selbst (z. B. Lokaler Kalender) kann es. Diese Aktion fasst gleiche Termine
(gleicher Titel ohne Alter, gleicher Tag im Jahr) zu einer Serie „jährlich“ zusammen und löscht
die Einzeltermine. Das Alter steht danach nicht mehr im Titel – Hauswerk rechnet es aus dem
„Jahrgang …“ bzw. „seit …“ in der Beschreibung (Termine, Bildschirmschoner, Briefing).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
import re
from typing import Any

from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SERVICE = "kalender_jaehrlich"
_AGE = re.compile(r"\s*\(\d{1,3}\.?\)\s*$")


def base_title(title: str) -> str:
    """Titel ohne Alter bzw. Jahreszahl am Ende: „🎂 Smilla (6)“ → „🎂 Smilla“."""
    return _AGE.sub("", title or "").strip() or (title or "")


def plan(events: list[dict]) -> list[dict]:
    """Gruppen aus ganztägigen Einzelterminen: gleicher Titel (ohne Alter) und gleicher Tag im Jahr."""
    groups: dict[tuple[str, int, int], dict] = {}
    for e in events:
        if e.get("rrule") or e.get("recurrence_id") or not isinstance(e.get("start"), date) or isinstance(e.get("start"), datetime):
            continue
        d: date = e["start"]
        key = (base_title(e.get("summary") or ""), d.month, d.day)
        g = groups.setdefault(key, {"summary": key[0], "first": d, "description": e.get("description") or "", "uids": []})
        if d < g["first"]:
            g["first"] = d
        if e.get("uid") and e["uid"] not in g["uids"]:
            g["uids"].append(e["uid"])
        if not g["description"] and e.get("description"):
            g["description"] = e["description"]
    return list(groups.values())


def _entity(hass, entity_id: str):
    comp = hass.data.get("calendar")
    ent = comp.get_entity(entity_id) if comp is not None and hasattr(comp, "get_entity") else None
    if ent is None:
        raise ValueError(f"Kalender {entity_id} nicht gefunden")
    if not hasattr(ent, "async_create_event"):
        raise ValueError(f"Kalender {entity_id} lässt sich nicht bearbeiten")
    return ent


async def async_convert(hass, entity_id: str, probe: bool = False, years: int = 10) -> dict[str, Any]:
    ent = _entity(hass, entity_id)
    start = dt_util.start_of_local_day()
    raw = await ent.async_get_events(hass, start - timedelta(days=1), start + timedelta(days=366 * years))
    events = [{"summary": e.summary, "description": e.description, "start": e.start, "uid": e.uid,
               "rrule": e.rrule, "recurrence_id": e.recurrence_id} for e in raw]
    groups = plan(events)
    out = {"serien": len(groups), "einzeltermine": sum(len(g["uids"]) for g in groups), "probe": probe,
           "titel": [g["summary"] for g in groups][:200]}
    if probe:
        return out
    made = 0
    for g in groups:
        first: date = g["first"]
        await ent.async_create_event(dtstart=first, dtend=first + timedelta(days=1), summary=g["summary"],
                                     description=g["description"] or None, rrule="FREQ=YEARLY")
        made += 1
        for uid in g["uids"]:
            try:
                await ent.async_delete_event(uid)
            except Exception as err:  # noqa: BLE001 - schon weg o. Ä.
                _LOGGER.debug("Einzeltermin %s nicht gelöscht: %s", uid, err)
    ent.async_write_ha_state()
    out["angelegt"] = made
    return out


def async_setup(hass) -> None:
    import voluptuous as vol  # noqa: PLC0415
    from homeassistant.core import SupportsResponse  # noqa: PLC0415
    from homeassistant.helpers import config_validation as cv  # noqa: PLC0415

    if hass.services.has_service(DOMAIN, SERVICE):
        return
    schema = vol.Schema({
        vol.Required("entity_id"): cv.entity_id,
        vol.Optional("probe", default=False): cv.boolean,
        vol.Optional("jahre", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
    })

    async def _handle(call) -> dict[str, Any]:
        return await async_convert(hass, call.data["entity_id"], call.data.get("probe", False), call.data.get("jahre", 10))

    hass.services.async_register(DOMAIN, SERVICE, _handle, schema=schema, supports_response=SupportsResponse.OPTIONAL)
