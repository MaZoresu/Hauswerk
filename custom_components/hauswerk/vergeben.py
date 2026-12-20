"""Vergebene Entitäten: welche Entitäten Hauswerk in seinen Einstellungen nutzt – und welche davon nicht verfügbar sind.

Durchsucht die Einstellungen aller Module (und die Räume von Heizwerk) nach Entitäts-IDs. Eine Entität gilt als
„nicht verfügbar“, wenn es sie nicht (mehr) gibt oder sie seit mindestens GRACE_S „unavailable“ ist (bei Wetter, Klima,
Rollläden, Personen auch „unknown“). Ergebnis als Wartungs-Aufgabe (auto:ent:<entity_id>) – siehe dienste.py.

Dazu – wie die Integration „Watchman“ – die eigenen Automationen (eingeschaltete), Skripte und Dashboards von Home Assistant:
Entitäten, die es dort nicht mehr gibt (gelöscht, umbenannt) oder die seit einem Tag nicht verfügbar sind, und Aktionen
(z. B. ``notify.mobile_app_altes_handy``), die es nicht mehr gibt (auto:act:<aktion>). Templates werden nicht ausgewertet.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Iterable

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

from .const import SETTING_LABELS

GRACE_S = 30 * 60
GRACE_HA_S = 24 * 3600   # Automationen/Skripte/Dashboards: nicht verfügbar erst nach einem Tag melden (gelöscht nach 30 Min.)
DOMAINS = {
    "sensor", "binary_sensor", "weather", "climate", "cover", "light", "switch", "input_boolean", "input_number", "input_select",
    "input_datetime", "input_text", "person", "device_tracker", "calendar", "todo", "media_player", "vacuum", "lock", "valve", "fan",
    "number", "select", "camera", "alarm_control_panel", "water_heater", "humidifier", "lawn_mower", "siren", "remote", "image",
}
# zusätzlich in Automationen, Skripten und Dashboards (dort zählt meist nur „gibt es nicht mehr“)
HA_DOMAINS = DOMAINS | {"script", "automation", "scene", "button", "input_button", "timer", "counter", "group", "zone", "event", "update",
                        "schedule", "text", "date", "time", "datetime", "sun", "weather", "conversation", "tts", "stt", "wake_word"}
ACTION_KEYS = ("action", "service", "perform_action")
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


def bad(hass: HomeAssistant, used: dict[str, list[str]], now: float, missing_since: dict[str, float],
        grace_unavail: float = GRACE_S) -> list[dict[str, Any]]:
    """Vergebene Entitäten, die seit mindestens 30 Min. fehlen bzw. seit ``grace_unavail`` nicht verfügbar sind."""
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
        if now - since < (GRACE_S if st is None else grace_unavail):
            continue
        name = ((st.attributes.get("friendly_name") or getattr(st, "name", None)) if st is not None else None) or eid
        out.append({"entity": eid, "name": name, "state": state, "since": round(since), "where": where})
    for eid in [e for e in missing_since if e not in used]:
        missing_since.pop(eid, None)
    return sorted(out, key=lambda x: x["name"].lower())


# ---------------------------------------------------------------- Automationen, Skripte, Dashboards (wie „Watchman“)
def _ha_walk(obj: Any, ents: set[str], acts: set[str]) -> None:
    """Entitäten und Aktionen aus einer Konfiguration (Templates mit {{ … }} bleiben außen vor)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ACTION_KEYS and isinstance(v, str):
                if "{" not in v and _RE.match(v):
                    acts.add(v)
                continue
            _ha_walk(v, ents, acts)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _ha_walk(v, ents, acts)
    elif isinstance(obj, str) and "{" not in obj:
        for part in obj.split(","):
            part = part.strip()
            m = _RE.match(part)
            if m and m.group(1) in HA_DOMAINS:
                ents.add(part)


def _component_entity(hass: HomeAssistant, domain: str, entity_id: str):
    comp = hass.data.get(domain)
    get = getattr(comp, "get_entity", None)
    return get(entity_id) if get is not None else None


async def async_collect_ha(hass: HomeAssistant) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """(Entität → wo, Aktion → wo) aus eingeschalteten Automationen, Skripten und Dashboards."""
    ents: dict[str, set[str]] = {}
    acts: dict[str, set[str]] = {}

    def note(where: str, e: set[str], a: set[str]) -> None:
        for x in e:
            ents.setdefault(x, set()).add(where)
        for x in a:
            acts.setdefault(x, set()).add(where)

    for domain, label in (("automation", "Automation"), ("script", "Skript")):
        try:
            if domain == "automation":
                from homeassistant.components.automation import entities_in_automation as refs  # noqa: PLC0415
            else:
                from homeassistant.components.script import entities_in_script as refs  # noqa: PLC0415
        except ImportError:
            refs = None
        for st in hass.states.async_all(domain):
            if domain == "automation" and st.state == "off":
                continue  # ausgeschaltete Automationen zählen nicht
            eid = st.entity_id
            where = f"{label} › {st.attributes.get('friendly_name') or getattr(st, 'name', None) or eid}"
            e: set[str] = set()
            a: set[str] = set()
            try:
                if refs is not None:
                    e |= {x for x in refs(hass, eid) or [] if isinstance(x, str)}
                ent = _component_entity(hass, domain, eid)
                cfg = getattr(ent, "raw_config", None)
                if isinstance(cfg, dict):
                    sub: set[str] = set()
                    _ha_walk({k: v for k, v in cfg.items() if k not in ("alias", "description", "id", "mode", "max")}, sub, a)
                    if refs is None:
                        e |= sub
            except Exception:  # noqa: BLE001 - eine Automation darf die Prüfung nicht aufhalten
                _LOGGER.debug("Vergeben: %s nicht lesbar", eid, exc_info=True)
            e.discard(eid)
            note(where, e, a)
    ll = hass.data.get("lovelace")
    dashes = getattr(ll, "dashboards", None)
    if dashes is None and isinstance(ll, dict):
        dashes = ll.get("dashboards")
    for url, dash in (dashes or {}).items():
        try:
            cfg = await dash.async_load(False)
        except Exception:  # noqa: BLE001 - automatisch erzeugtes Dashboard bzw. YAML-Fehler
            continue
        meta = getattr(dash, "config", None) or {}
        title = meta.get("title") if isinstance(meta, dict) else None
        e2: set[str] = set()
        a2: set[str] = set()
        _ha_walk(cfg, e2, a2)
        note(f"Dashboard › {title or ('Übersicht' if url in (None, 'lovelace') else url)}", e2, a2)
    return {k: sorted(v) for k, v in ents.items()}, {k: sorted(v) for k, v in acts.items()}


def missing_actions(hass: HomeAssistant, acts: dict[str, list[str]], now: float, since: dict[str, float]) -> list[dict[str, Any]]:
    """Aktionen, die es seit mindestens 30 Min. nicht (mehr) gibt."""
    out = []
    for svc, where in acts.items():
        dom, _, name = svc.partition(".")
        if hass.services.has_service(dom, name):
            since.pop(svc, None)
            continue
        t0 = since.setdefault(svc, now)
        if now - t0 >= GRACE_S:
            out.append({"action": svc, "since": round(t0), "where": where})
    for k in [k for k in since if k not in acts]:
        since.pop(k, None)
    return sorted(out, key=lambda x: x["action"])
