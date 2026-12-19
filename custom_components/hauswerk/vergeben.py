"""Vergebene Entitäten: welche Entitäten Hauswerk in seinen Einstellungen nutzt – und welche davon nicht verfügbar sind.

Durchsucht die Einstellungen aller Module (und die Räume von Heizwerk) nach Entitäts-IDs. Eine Entität gilt als
„nicht verfügbar“, wenn es sie nicht (mehr) gibt oder sie seit mindestens GRACE_S „unavailable“ ist (bei Wetter, Klima,
Rollläden, Personen auch „unknown“). Ergebnis als Wartungs-Aufgabe (auto:ent:<entity_id>) – siehe dienste.py.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from homeassistant.core import HomeAssistant

from .const import SETTING_LABELS

GRACE_S = 30 * 60
DOMAINS = {
    "sensor", "binary_sensor", "weather", "climate", "cover", "light", "switch", "input_boolean", "input_number", "input_select",
    "input_datetime", "input_text", "person", "device_tracker", "calendar", "todo", "media_player", "vacuum", "lock", "valve", "fan",
    "number", "select", "camera", "alarm_control_panel", "water_heater", "humidifier", "lawn_mower", "siren", "remote", "image",
}
UNKNOWN_BAD = {"weather", "climate", "cover", "person", "media_player", "vacuum", "lock"}
_RE = re.compile(r"^([a-z_]+)\.[a-z0-9_]+$")
MODULE_NAMES = {"haus": "Hauswerk", "heizen": "Heizwerk", "rollwerk": "Rollwerk", "kraftwerk": "Kraftwerk", "lichtwerk": "Lichtwerk",
                "beetwerk": "Beetwerk", "wachwerk": "Wachwerk", "putzwerk": "Putzwerk", "druckwerk": "Druckwerk", "netzwerk": "Netzwerk",
                "dienste": "Hauswerk"}


def _walk(obj: Any, path: tuple[str, ...], out: dict[str, set[str]]) -> None:
    if isinstance(obj, str):
        m = _RE.match(obj)
        if m and m.group(1) in DOMAINS:
            out.setdefault(obj, set()).add(path[0] if path else "")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and _RE.match(k) and _RE.match(k).group(1) in DOMAINS:
                out.setdefault(k, set()).add(path[0] if path else "")
            _walk(v, path or (str(k),), out)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            _walk(v, path, out)


def collect(sources: Iterable[tuple[str, Any]]) -> dict[str, list[str]]:
    """Entität → wo sie vergeben ist („Heizwerk › Raum Bad“, „Hauswerk › Wetter“)."""
    found: dict[str, set[str]] = {}
    for mod, data in sources:
        part: dict[str, set[str]] = {}
        if mod == "rooms":
            for rid, room in (data or {}).items():
                sub: dict[str, set[str]] = {}
                _walk(room, ("x",), sub)
                for e in sub:
                    part.setdefault(e, set()).add(f"Heizwerk › Raum {room.get('name') or rid}")
        else:
            _walk(data, (), part)
            part = {e: {f"{MODULE_NAMES.get(mod, mod)} › {SETTING_LABELS.get(k, k) if k else 'Einstellungen'}" for k in ks} for e, ks in part.items()}
        for e, ws in part.items():
            found.setdefault(e, set()).update(ws)
    return {e: sorted(ws) for e, ws in found.items()}


def bad(hass: HomeAssistant, used: dict[str, list[str]], now: float, missing_since: dict[str, float]) -> list[dict[str, Any]]:
    """Vergebene Entitäten, die seit mindestens 30 Min. fehlen oder nicht verfügbar sind."""
    out = []
    for eid, where in used.items():
        st = hass.states.get(eid)
        dom = eid.split(".", 1)[0]
        if st is None:
            since = missing_since.setdefault(eid, now)
            state = "gibt es nicht (mehr)"
        elif st.state == "unavailable" or (st.state == "unknown" and dom in UNKNOWN_BAD):
            missing_since.pop(eid, None)
            since = st.last_changed.timestamp()
            state = "nicht verfügbar" if st.state == "unavailable" else "ohne Wert"
        else:
            missing_since.pop(eid, None)
            continue
        if now - since < GRACE_S:
            continue
        name = ((st.attributes.get("friendly_name") or getattr(st, "name", None)) if st is not None else None) or eid
        out.append({"entity": eid, "name": name, "state": state, "since": round(since), "where": where})
    for eid in [e for e in missing_since if e not in used]:
        missing_since.pop(eid, None)
    return sorted(out, key=lambda x: x["name"].lower())
