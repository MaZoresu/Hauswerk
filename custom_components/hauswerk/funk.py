"""Funk-Wächter (Homematic / Homematic IP): warnt, bevor Rollläden oder Heizung nicht mehr reagieren.

- Funk-Auslastung (Duty Cycle) der Zentrale und der Router/Access Points: Warnung ab einer Grenze, bei ~100 % wichtig.
- Funkstörung (Carrier Sense: Kanal von anderen belegt).
- Geräte, die selbst ihr Funk-Limit erreicht haben (binary_sensor …_duty_cycle).
- Funk-Geräte, die seit Stunden nicht mehr antworten (alle Entitäten nicht erreichbar).
Liest nur Zustände aus Home Assistant; Nachrichten über Haus.notify (Art „radio“).
"""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

RADIO_PLATFORMS = {"homematicip_local", "homematic", "homematicip_cloud"}
WARN = 80.0            # Standard-Grenze für die Warnung (%)
FULL = 98.0            # praktisch voll: Zentrale nimmt keine Befehle mehr an
CARRIER_WARN = 20.0    # Kanal so stark von anderen belegt → Störung
SILENT_H = 3.0         # Gerät antwortet seit so vielen Stunden nicht
HOLD_S = 300           # Wert muss so lange anliegen, bevor gewarnt wird
# Entitäten, die auch bei funktionierenden Geräten oft „nicht verfügbar“ sind
_SKIP = ("update.", "event.")
_SKIP_SUFFIX = ("_wochenprofil", "_update")


def _f(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def levels(hass: HomeAssistant, kind: str) -> list[dict[str, Any]]:
    """Alle %-Sensoren für Duty Cycle (kind='duty') bzw. Carrier Sense (kind='carrier')."""
    key = "duty_cycle" if kind == "duty" else "carrier_sense"
    out = []
    for s in hass.states.async_all("sensor"):
        if key not in s.entity_id or s.attributes.get("unit_of_measurement") != "%":
            continue
        v = _f(s.state)
        out.append({"id": s.entity_id, "name": _short(s.attributes.get("friendly_name") or s.entity_id), "v": v})
    return sorted(out, key=lambda x: -(x["v"] if x["v"] is not None else -1))


def _short(name: str) -> str:
    for w in (" Duty Cycle Level", " Duty cycle level", " Carrier Sense Level", " Carrier sense level", " Duty Cycle", " duty cycle"):
        name = name.replace(w, "")
    return name.strip() or name


def scan_devices(hass: HomeAssistant, now: float) -> tuple[list[dict], list[dict]]:
    """(am Limit, antwortet nicht): Funk-Geräte aus dem Geräte-/Entitätsregister."""
    from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
    from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
    ent = er.async_get(hass)
    devreg = dr.async_get(hass)
    by_dev: dict[str, list[str]] = {}
    limit: list[dict] = []
    for e in ent.entities.values():
        if e.platform not in RADIO_PLATFORMS or e.disabled_by or not e.device_id:
            continue
        eid = e.entity_id
        if eid.startswith("binary_sensor.") and eid.endswith("_duty_cycle"):
            st = hass.states.get(eid)
            if st is not None and st.state == "on":
                limit.append({"device": e.device_id, "since": st.last_changed.timestamp()})
            continue
        if eid.startswith(_SKIP) or eid.endswith(_SKIP_SUFFIX):
            continue
        by_dev.setdefault(e.device_id, []).append(eid)
    silent: list[dict] = []
    for dev_id, eids in by_dev.items():
        states = [hass.states.get(x) for x in eids]
        if not states or any(s is None or s.state != "unavailable" for s in states):
            continue
        since = max(s.last_changed.timestamp() for s in states)
        if now - since >= SILENT_H * 3600:
            silent.append({"device": dev_id, "since": since})
    def name(dev_id: str) -> tuple[str, str | None]:
        d = devreg.async_get(dev_id)
        if d is None:
            return dev_id, None
        area = None
        if d.area_id:
            try:
                from homeassistant.helpers import area_registry as ar  # noqa: PLC0415
                a = ar.async_get(hass).async_get_area(d.area_id)
                area = a.name if a else None
            except Exception:  # noqa: BLE001
                area = None
        return (d.name_by_user or d.name or dev_id), area
    for lst in (limit, silent):
        for x in lst:
            x["name"], x["area"] = name(x["device"])
            x["since"] = round(x["since"])
    # Zentrale/Router selbst zählen nicht als „antwortet nicht“, wenn ihr Duty-Cycle-Sensor noch Werte liefert
    return sorted(limit, key=lambda x: x["name"]), sorted(silent, key=lambda x: x["since"])


def assess(duty: list[dict], carrier: list[dict], limit: list[dict], silent: list[dict], warn: float = WARN) -> dict[str, Any]:
    """Gesamturteil: level = höchster Duty Cycle, state ok|warn|full, Hinweise für Zu tun und Nachrichten."""
    top = next((d for d in duty if d["v"] is not None), None)
    level = top["v"] if top else None
    cs = next((c for c in carrier if c["v"] is not None), None)
    state = "ok"
    if level is not None and level >= FULL:
        state = "full"
    elif level is not None and level >= warn:
        state = "warn"
    issues = []
    if state != "ok":
        issues.append({"id": "duty", "lvl": "err" if state == "full" else "warn",
                       "text": f"Funk {'voll' if state == 'full' else 'fast am Limit'}: {top['name']} {level:.0f} %",
                       "sub": "nimmt keine Befehle mehr an" if state == "full" else "Befehle können verloren gehen"})
    if cs and cs["v"] >= CARRIER_WARN:
        issues.append({"id": "carrier", "lvl": "warn", "text": f"Funkstörung: Kanal {cs['v']:.0f} % belegt ({cs['name']})",
                       "sub": "andere Funker in der Nähe (868 MHz) – Befehle kommen schlecht an"})
    for d in limit:
        issues.append({"id": f"lim:{d['device']}", "lvl": "warn", "text": f"Gerät am Funk-Limit: {d['name']}",
                       "sub": "sendet bis zu einer Stunde nichts mehr"})
    if silent:
        names = ", ".join(d["name"] for d in silent[:3]) + (f" +{len(silent) - 3}" if len(silent) > 3 else "")
        issues.append({"id": "silent", "lvl": "warn", "text": f"{len(silent)} Funk-Gerät{'e antworten' if len(silent) != 1 else ' antwortet'} nicht",
                       "sub": names})
    return {"level": level, "state": state, "carrier": cs["v"] if cs else None, "issues": issues}


def ago(ts: float, now: float | None = None) -> str:
    now = now if now is not None else dt_util.utcnow().timestamp()
    h = (now - ts) / 3600
    return f"seit {h:.0f} Std." if h < 48 else f"seit {h / 24:.0f} Tagen"
