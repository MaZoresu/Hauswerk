"""Automationen aufräumen: Home-Assistant-Automationen, die Geräte schalten bzw. auslösen, um die sich Hauswerk schon kümmert.

Hauswerk sammelt je Modul die Geräte, die es selbst steuert (Heizkörper, Rollläden, Leuchten, Klingel, Saugroboter,
Bewässerungsventile, Überschuss-Steckdosen …), und vergleicht sie mit den Entitäten und Geräten, die eine eingeschaltete
Automation benutzt. Treffer erscheinen unter Einstellungen › Hauswerk › Automationen mit „Ausschalten“ bzw. „Passt so“.
Hauswerk schaltet nie selbst etwas ab – nur auf Knopfdruck.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (DOMAIN, MODULE_CLEAN, MODULE_GARDEN, MODULE_HEATING, MODULE_LIGHT, MODULE_POWER, MODULE_PRINT, MODULE_SECURITY,
                    MODULE_SHUTTER)

_LOGGER = logging.getLogger(__name__)

MOD_NAME = {MODULE_HEATING: "Heizwerk", MODULE_SHUTTER: "Rollwerk", MODULE_LIGHT: "Lichtwerk", MODULE_SECURITY: "Wachwerk",
            MODULE_CLEAN: "Putzwerk", MODULE_GARDEN: "Beetwerk", MODULE_POWER: "Kraftwerk", MODULE_PRINT: "Druckwerk"}


def managed(hass: HomeAssistant) -> dict[str, tuple[str, str]]:
    """Entität → (Modul, was Hauswerk damit macht)."""
    data = hass.data.get(DOMAIN) or {}
    out: dict[str, tuple[str, str]] = {}

    def add(mod: str, eids, what: str) -> None:
        for e in eids or []:
            if isinstance(e, str) and "." in e:
                out.setdefault(e, (mod, what))

    ctl = data.get(MODULE_HEATING)
    for room in (getattr(ctl, "rooms", None) or {}).values():
        add(MODULE_HEATING, room.get("climates"), f"regelt die Heizung in {room.get('name') or 'einem Raum'}")
    rw = data.get(MODULE_SHUTTER)
    if rw is not None:
        add(MODULE_SHUTTER, rw.settings.get("rw_covers"), "fährt den Rollladen")
    lw = data.get(MODULE_LIGHT)
    if lw is not None:
        add(MODULE_LIGHT, lw.settings.get("lw_lights"), "schaltet das Licht")
    ww = data.get(MODULE_SECURITY)
    if ww is not None:
        s = ww.settings
        try:
            bell = ww.entities().get("bell")
        except Exception:  # noqa: BLE001
            bell = s.get("ww_bell")
        add(MODULE_SECURITY, [bell], "reagiert auf die Klingel (Nachricht, Gong, Licht)")
        add(MODULE_SECURITY, [s.get("ww_bell_sound"), *(s.get("ww_bell_gongs") or [])], "spielt den Gong beim Klingeln")
        add(MODULE_SECURITY, [s.get("ww_bell_light")], "lässt das Licht beim Klingeln leuchten")
    pw = data.get(MODULE_CLEAN)
    if pw is not None:
        add(MODULE_CLEAN, [pw.settings.get("pw_vacuum")], "startet den Saugroboter")
        add(MODULE_CLEAN, [pw.settings.get("pw_garage")], "öffnet und schließt die Garage des Saugroboters")
    bw = data.get(MODULE_GARDEN)
    if bw is not None:
        try:
            add(MODULE_GARDEN, [bw.mower()], "steuert den Mähroboter")
        except Exception:  # noqa: BLE001
            pass
        for z in bw.settings.get("bw_zones") or []:
            add(MODULE_GARDEN, z.get("valves"), "gießt nach Plan")
    kw = data.get(MODULE_POWER)
    if kw is not None:
        for r in kw.settings.get("kw_surplus") or []:
            if not r.get("off"):
                add(MODULE_POWER, [r.get("entity")], "schaltet mit Sonnenstrom")
    dw = data.get(MODULE_PRINT)
    if dw is not None:
        add(MODULE_PRINT, [dw.settings.get("dw_plug")], "schaltet die Steckdose des Druckers")
    return out


def scan(hass: HomeAssistant, ignore: list[str] | None = None) -> list[dict[str, Any]]:
    """Eingeschaltete Automationen, die von Hauswerk gesteuerte Entitäten bzw. Geräte benutzen."""
    try:
        from homeassistant.components.automation import devices_in_automation, entities_in_automation  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return []
    own = managed(hass)
    if not own:
        return []
    reg = er.async_get(hass)
    dev_of: dict[str, list[str]] = {}
    for eid in own:
        ent = reg.async_get(eid)
        if ent is not None and ent.device_id:
            dev_of.setdefault(ent.device_id, []).append(eid)
    ign = set(ignore or [])
    out = []
    for st in hass.states.async_all("automation"):
        aid = st.entity_id
        if st.state != "on" or aid in ign:
            continue
        try:
            ents = set(entities_in_automation(hass, aid))
            devs = set(devices_in_automation(hass, aid))
        except Exception:  # noqa: BLE001
            continue
        hits: dict[str, dict[str, Any]] = {}
        for e in ents:
            if e in own:
                hits[e] = {"entity": e, "mod": own[e][0], "module": MOD_NAME.get(own[e][0], own[e][0]), "what": own[e][1]}
        for d in devs:
            for e in dev_of.get(d, []):
                hits.setdefault(e, {"entity": e, "mod": own[e][0], "module": MOD_NAME.get(own[e][0], own[e][0]), "what": own[e][1]})
        if hits:
            for h in hits.values():
                s = hass.states.get(h["entity"])
                h["name"] = (s.name if s is not None else None) or h["entity"]
            last = st.attributes.get("last_triggered")
            out.append({"id": aid, "name": st.name or aid, "hits": sorted(hits.values(), key=lambda h: h["module"]),
                        "last": last.isoformat() if hasattr(last, "isoformat") else last})
    return sorted(out, key=lambda a: a["name"].lower())
