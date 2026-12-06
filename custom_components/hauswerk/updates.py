"""Update-Übersicht: alle wartenden Updates aus den update.*-Entitäten von Home Assistant.

Gruppen: Home Assistant (Core, Betriebssystem, Supervisor), Add-ons, HACS, Blueprints, Geräte & Integrationen.
Je Update: Version alt → neu, Link zu den Release-Notes, ob es sich selbst installieren lässt (mit Backup) und
ein Hinweis auf mögliche Breaking Changes (Monatsversion von Home Assistant, großer Versionssprung,
„breaking“ in der Kurzbeschreibung). Wichtig sind Home Assistant selbst und Updates mit Sicherheitsbezug.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

HA_CORE = {
    "update.home_assistant_core_update": "Home Assistant Core",
    "update.home_assistant_operating_system_update": "Home Assistant OS",
    "update.home_assistant_supervisor_update": "Supervisor",
}
GROUPS = {  # Reihenfolge = Anzeige
    "ha": ("Home Assistant", "mdi:home-assistant"),
    "addon": ("Add-ons", "mdi:puzzle-outline"),
    "hacs": ("HACS", "mdi:store-outline"),
    "blueprint": ("Blueprints", "mdi:file-document-outline"),
    "device": ("Geräte & Integrationen", "mdi:chip"),
}
F_INSTALL, F_BACKUP, F_NOTES = 1, 8, 16
SECURITY = re.compile(r"security|sicherheit|cve-\d|vulnerab|schwachstelle", re.I)
BREAKING = re.compile(r"breaking|⚠", re.I)


def nums(v: str | None) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", str(v or ""))[:3]]


def change_hint(group: str, installed: str | None, latest: str | None, text: str = "") -> tuple[str | None, bool]:
    """Hinweis zum Versionssprung (Text, ob Breaking Changes möglich)."""
    a, b = nums(installed), nums(latest)
    if BREAKING.search(text or ""):
        return "Breaking Changes laut Beschreibung – Release-Notes lesen", True
    if group == "ha" and installed and latest and installed.startswith("20") and len(a) >= 2 and len(b) >= 2:
        if a[:2] != b[:2]:
            return "Neue Monatsversion – Abschnitt „Backward-incompatible changes“ in den Release-Notes prüfen", True
        return "Fehlerbehebungen innerhalb der Monatsversion", False
    if a and b:
        if b[0] > a[0] and a[0] < 2000:
            return f"Großer Versionssprung ({a[0]} → {b[0]}) – Release-Notes lesen", True
        if a[0] == 0 and b[0] == 0 and len(a) > 1 and len(b) > 1 and b[1] > a[1]:
            return "Neue Hauptversion (0.x) – Release-Notes lesen", True
    return None, False


def _group(eid: str, platform: str | None) -> str:
    if eid in HA_CORE:
        return "ha"
    if platform == "hassio":
        return "addon"
    if platform == "hacs":
        return "hacs"
    if platform in ("blueprints_updater", "blueprint_updater"):
        return "blueprint"
    return "device"


def _name(eid: str, st: Any) -> str:
    if eid in HA_CORE:
        return HA_CORE[eid]
    name = str(st.attributes.get("title") or st.name or eid)
    return re.sub(r"\s+(update|aktualisierung)$", "", name, flags=re.I).strip() or name


def collect(hass: HomeAssistant) -> dict[str, Any]:
    """Wartende und übersprungene Updates, wichtige zuerst."""
    try:
        reg = er.async_get(hass)
    except Exception:  # noqa: BLE001 - ohne Register (Tests)
        reg = None
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for st in hass.states.async_all("update"):
        eid = st.entity_id
        a = st.attributes
        ent = reg.async_get(eid) if reg is not None else None
        group = _group(eid, getattr(ent, "platform", None))
        name = _name(eid, st)
        if st.state != "on":
            if a.get("skipped_version") and st.state == "off":
                skipped.append({"id": eid, "name": name, "group": group, "version": a.get("skipped_version")})
            continue
        installed, latest = a.get("installed_version"), a.get("latest_version")
        summary = str(a.get("release_summary") or "")[:400]
        hint, breaking = change_hint(group, installed, latest, f"{a.get('title') or ''} {summary}")
        feat = int(a.get("supported_features") or 0)
        security = bool(SECURITY.search(f"{a.get('title') or ''} {summary}"))
        prog = a.get("in_progress")
        items.append({
            "id": eid, "name": name, "group": group, "installed": installed, "latest": latest,
            "url": a.get("release_url"), "summary": summary or None, "picture": a.get("entity_picture"),
            "install": bool(feat & F_INSTALL), "backup": bool(feat & F_BACKUP), "notes": bool(feat & F_NOTES),
            "progress": (a.get("update_percentage") if a.get("update_percentage") is not None else bool(prog)) if prog else None,
            "hint": hint, "breaking": breaking, "security": security, "prio": group == "ha" or security,
        })
    order = list(GROUPS)
    items.sort(key=lambda x: (not x["prio"], order.index(x["group"]), x["name"].lower()))
    skipped.sort(key=lambda x: x["name"].lower())
    return {"items": items, "skipped": skipped, "groups": {k: {"name": v[0], "icon": v[1]} for k, v in GROUPS.items()}}


def fingerprint(items: list[dict]) -> str:
    """Kennung der wartenden Updates (Entität und neue Version) – neue Versionen ergeben eine neue Kennung."""
    raw = "|".join(sorted(f"{i['id']}@{i.get('latest')}" for i in items))
    return hashlib.sha1(raw.encode()).hexdigest()[:10]


def summary_line(items: list[dict], limit: int = 4) -> str:
    """„Home Assistant Core 2026.12.1, Zeitarchiv v1.11.0 und 2 weitere“."""
    names = [f"{i['name']} {i.get('latest') or ''}".strip() for i in items[:limit]]
    more = len(items) - limit
    return ", ".join(names) + (f" und {more} weitere" if more > 0 else "")
