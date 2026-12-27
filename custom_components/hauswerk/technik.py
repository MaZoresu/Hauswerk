"""Technik-Wächter für die Wartung: Integrationen, Reparaturen und der Rechner von Home Assistant.

- Integrationen (wie „HA Sentinel“): Einträge, die nicht starten (Fehler beim Einrichten, „wird erneut versucht“,
  Migration fehlgeschlagen) – nach INT_GRACE_S – und Einträge, die eine neue Anmeldung brauchen (Reauth).
- Reparaturen: offene, nicht verworfene Meldungen unter Einstellungen › Reparaturen.
- Rechner (wie „System Monitor“): freier Speicher (auch Prognose „voll in … Tagen“), Größe und Wachstum der Datenbank,
  Arbeitsspeicher und CPU-Temperatur, soweit die Integration „System Monitor“ sie liefert.

Ergebnis jeweils als Liste von Funden; dienste.py macht daraus Wartungs-Aufgaben (Gruppen int, host).
"""
from __future__ import annotations

import logging
import os
import shutil
from datetime import date
from typing import Any

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

INT_GRACE_S = 30 * 60          # Integration startet nicht: erst nach 30 Min. melden (kurze Aussetzer, Neustarts)
BAD_STATES = {"setup_error": "startet nicht (Fehler beim Einrichten)", "setup_retry": "startet nicht – wird immer wieder versucht",
              "migration_error": "Migration fehlgeschlagen", "failed_unload": "lässt sich nicht entladen"}
DISK_FREE_PCT = 10             # Speicher fast voll unter so viel % frei …
DISK_FREE_GB = 3               # … bzw. unter so vielen GB
DISK_DAYS = 30                 # Prognose: melden, wenn voll in höchstens so vielen Tagen
DB_BIG_GB = 3                  # Datenbank groß ab
DB_GROW_MB = 100               # Datenbank wächst schnell ab MB pro Tag (Mittel über mind. 7 Tage)
MEM_PCT = 90                   # Arbeitsspeicher knapp ab …
MEM_S = 30 * 60                # … so lange am Stück
TEMP_C = 80                    # Rechner zu heiß ab …
TEMP_S = 15 * 60               # … so lange am Stück
HIST_DAYS = 60


def _state(entry: Any) -> str:
    st = getattr(entry, "state", None)
    return str(getattr(st, "value", st) or "")


def integration_name(hass: HomeAssistant, domain: str) -> str:
    """Anzeigename der Integration (z. B. „Google Mail“ statt der Kennung „google_mail“)."""
    try:
        from homeassistant.loader import async_get_loaded_integration  # noqa: PLC0415
        name = async_get_loaded_integration(hass, domain).name
        if name:
            return name
    except Exception:  # noqa: BLE001 - nicht geladen (z. B. Fehler beim Start) bzw. Tests
        pass
    try:
        cached = (hass.data.get("integrations") or {}).get(domain)
        if getattr(cached, "name", None):
            return cached.name
    except Exception:  # noqa: BLE001
        pass
    return domain.replace("_", " ").title()


def entry_label(name: str, title: str | None) -> str:
    """„Integration · Eintrag“ – den Eintragstitel nur, wenn er etwas sagt (keine E-Mail-Adresse, nicht gleich dem Namen)."""
    t = (title or "").strip()
    if not t or "@" in t or t.lower() == name.lower() or t.lower() in name.lower():
        return name
    return f"{name} · {t}"


def entities_problem(hass: HomeAssistant, entity_ids: list[str]) -> dict[str, Any] | None:
    """Ist die Integration hinter diesen Entitäten gestört? {name, title, problem} des ersten gestörten Eintrags, sonst None.
    Zählt auch „braucht neue Anmeldung“ und – ohne Eintrag – wenn alle Entitäten nicht erreichbar sind."""
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        reg = er.async_get(hass)
    except Exception:  # noqa: BLE001
        reg = None
    try:
        reauth = {(f.get("context") or {}).get("entry_id") for f in hass.config_entries.flow.async_progress()
                  if (f.get("context") or {}).get("source") == "reauth"}
    except Exception:  # noqa: BLE001
        reauth = set()
    seen: set[str] = set()
    for eid in entity_ids:
        ent = reg.async_get(eid) if reg is not None else None
        ceid = getattr(ent, "config_entry_id", None)
        if not ceid or ceid in seen:
            continue
        seen.add(ceid)
        entry = hass.config_entries.async_get_entry(ceid)
        if entry is None or getattr(entry, "disabled_by", None):
            continue
        st = _state(entry)
        problem = "braucht eine neue Anmeldung" if ceid in reauth else BAD_STATES.get(st)
        if problem:
            why = getattr(entry, "reason", None)
            name = integration_name(hass, entry.domain)
            return {"name": name, "title": entry_label(name, entry.title), "problem": problem + (f": {why}" if why and ceid not in reauth else ""),
                    "reauth": ceid in reauth}
    states = [hass.states.get(e) for e in entity_ids]
    states = [x for x in states if x is not None]
    if states and all(x.state in ("unavailable", "unknown") for x in states):
        return {"name": None, "title": None, "problem": "alle Werte der Therme sind nicht verfügbar", "reauth": False}
    return None


def integrations(hass: HomeAssistant, now: float, since: dict[str, float]) -> list[dict[str, Any]]:
    """Gestörte Integrationen: {entry_id, domain, title, problem, since, reauth}."""
    out = []
    seen = set()
    reauth: set[str] = set()
    try:
        for flow in hass.config_entries.flow.async_progress():
            ctx = flow.get("context") or {}
            if ctx.get("source") == "reauth" and ctx.get("entry_id"):
                reauth.add(ctx["entry_id"])
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Technik: laufende Abläufe nicht lesbar", exc_info=True)
    try:
        entries = list(hass.config_entries.async_entries())
    except Exception:  # noqa: BLE001
        entries = []
    for entry in entries:
        if getattr(entry, "disabled_by", None):
            continue
        eid = entry.entry_id
        st = _state(entry)
        problem = None
        if eid in reauth:
            problem = "braucht eine neue Anmeldung"
        elif st in BAD_STATES:
            problem = BAD_STATES[st]
            why = getattr(entry, "reason", None)
            if why:
                problem += f": {why}"
        if problem is None:
            continue
        seen.add(eid)
        t0 = since.setdefault(eid, now)
        if eid not in reauth and now - t0 < INT_GRACE_S:
            continue
        name = integration_name(hass, entry.domain)
        out.append({"entry_id": eid, "domain": entry.domain, "name": name, "title": entry_label(name, entry.title), "problem": problem,
                    "since": round(t0), "reauth": eid in reauth})
    for k in [k for k in since if k not in seen]:
        since.pop(k, None)
    return sorted(out, key=lambda x: x["title"].lower())


def bad_entry_ids(items: list[dict[str, Any]]) -> set[str]:
    return {x["entry_id"] for x in items if x.get("entry_id")}


def _issues(hass: HomeAssistant) -> list[Any]:
    try:
        from homeassistant.helpers import issue_registry as ir  # noqa: PLC0415
        reg = ir.async_get(hass)
    except Exception:  # noqa: BLE001
        return []
    return [i for i in list(getattr(reg, "issues", {}).values())
            if getattr(i, "active", True) and not getattr(i, "dismissed_version", None)]


async def async_repair_titles(hass: HomeAssistant, cache: dict[str, str]) -> None:
    """Deutsche Titel der offenen Reparaturen (wie unter Einstellungen › Reparaturen) in ``cache`` legen."""
    issues = _issues(hass)
    domains = sorted({i.domain for i in issues if getattr(i, "translation_key", None)})
    if not domains:
        return
    try:
        from homeassistant.helpers.translation import async_get_translations  # noqa: PLC0415
        tr = await async_get_translations(hass, hass.config.language or "de", "issues", domains)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Technik: Übersetzungen der Reparaturen nicht lesbar", exc_info=True)
        return
    for i in issues:
        raw = tr.get(f"component.{i.domain}.issues.{i.translation_key}.title")
        if not raw:
            continue
        try:
            title = raw.format(**(getattr(i, "translation_placeholders", None) or {}))
        except (KeyError, IndexError, ValueError):
            title = raw
        cache[f"{i.domain}:{i.issue_id}"] = title.strip()


def repairs(hass: HomeAssistant, titles_tr: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Offene Reparaturen (nicht verworfen): {id, domain, key, severity, title}."""
    titles = {}
    try:
        for entry in hass.config_entries.async_entries():
            titles.setdefault(entry.domain, entry.title)
    except Exception:  # noqa: BLE001
        pass
    out = []
    for issue in _issues(hass):
        domain = getattr(issue, "domain", "") or ""
        key = getattr(issue, "translation_key", None) or getattr(issue, "issue_id", "")
        sev = getattr(issue, "severity", None)
        sev = str(getattr(sev, "value", sev) or "warning")
        what = str(key).replace("_", " ").strip()
        name = titles.get(domain) or ("Home Assistant" if domain in ("homeassistant", "hassio") else domain)
        rid = f"{domain}:{issue.issue_id}"
        tr = (titles_tr or {}).get(rid)
        out.append({"id": rid, "domain": domain, "key": key, "severity": sev,
                    "title": tr or (f"{name}: {what}" if what else name)})
    order = {"critical": 0, "error": 1, "warning": 2}
    return sorted(out, key=lambda x: (order.get(x["severity"], 3), x["title"].lower()))


# ------------------------------------------------------------------ Rechner
def _measure(config_dir: str, db_path: str | None) -> dict[str, Any]:
    """Im Executor: Speicher des Datenträgers mit /config und Größe der SQLite-Datenbank (samt -wal)."""
    du = shutil.disk_usage(config_dir)
    db = None
    if db_path and os.path.exists(db_path):
        db = os.path.getsize(db_path) + sum(os.path.getsize(p) for p in (db_path + "-wal", db_path + "-shm") if os.path.exists(p))
    return {"total": du.total, "free": du.free, "db": db}


def db_path(hass: HomeAssistant) -> str | None:
    """Pfad der SQLite-Datenbank des Recorders (None bei MariaDB/PostgreSQL)."""
    url = None
    rec = hass.data.get("recorder_instance")
    url = getattr(rec, "db_url", None) if rec is not None else None
    if url is None:
        return hass.config.path("home-assistant_v2.db")
    if str(url).startswith("sqlite:///"):
        return str(url)[len("sqlite:///"):]
    return None


async def async_measure(hass: HomeAssistant) -> dict[str, Any] | None:
    try:
        return await hass.async_add_executor_job(_measure, hass.config.config_dir, db_path(hass))
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Technik: Speicher nicht messbar", exc_info=True)
        return None


def sysmon(hass: HomeAssistant) -> dict[str, str]:
    """Entitäten der Integration „System Monitor“: memory (Arbeitsspeicher %), temp (CPU-Temperatur)."""
    out: dict[str, str] = {}
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        reg = er.async_get(hass)
        ents = [e for e in reg.entities.values() if getattr(e, "platform", None) == "systemmonitor" and not getattr(e, "disabled_by", None)]
    except Exception:  # noqa: BLE001
        ents = []
    for e in ents:
        uid = str(getattr(e, "unique_id", None) or "").lower()
        if "memory_use_percent" in uid or uid.endswith("memory_use_percent"):
            out.setdefault("memory", e.entity_id)
        elif "processor_temperature" in uid:
            out.setdefault("temp", e.entity_id)
    # ohne Register (bzw. als Rückfall): übliche Entitäts-IDs
    for key, eid in (("memory", "sensor.system_monitor_memory_usage"), ("temp", "sensor.system_monitor_processor_temperature")):
        if key not in out and hass.states.get(eid) is not None:
            out[key] = eid
    return out


def record(hist: dict[str, dict], today: date, m: dict[str, Any]) -> None:
    """Tageswert (letzte Messung des Tages) merken, HIST_DAYS Tage."""
    hist[today.isoformat()] = {"free": m.get("free"), "total": m.get("total"), "db": m.get("db")}
    for k in sorted(hist)[:-HIST_DAYS]:
        hist.pop(k, None)


def _slope(points: list[tuple[int, float]]) -> float | None:
    """Steigung je Tag (kleinste Quadrate) – None bei weniger als 7 Tagen Abstand."""
    if len(points) < 2 or points[-1][0] - points[0][0] < 7:
        return None
    n = len(points)
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    den = sum((x - mx) ** 2 for x, _ in points)
    return sum((x - mx) * (y - my) for x, y in points) / den if den else None


def host_findings(hass: HomeAssistant, m: dict[str, Any] | None, hist: dict[str, dict], now: float,
                  runs: dict[str, float], free_pct: float = DISK_FREE_PCT) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(Funde, Übersicht) zum Rechner. ``runs`` merkt, seit wann Arbeitsspeicher bzw. Temperatur über der Grenze sind."""
    out: list[dict[str, Any]] = []
    info: dict[str, Any] = {}
    gb = 1024 ** 3
    if m and m.get("total"):
        free, total = m["free"], m["total"]
        pct = 100 * free / total
        info.update(free_gb=round(free / gb, 1), total_gb=round(total / gb, 1), free_pct=round(pct, 1))
        pts = sorted((date.fromisoformat(k).toordinal(), v["free"]) for k, v in hist.items() if v.get("free") is not None)
        sl = _slope(pts)
        days = int(free / -sl) if sl is not None and sl < 0 else None
        info["full_in"] = days
        if pct < free_pct or free < DISK_FREE_GB * gb:
            out.append({"key": "disk", "icon": "mdi:harddisk-remove", "title": f"Speicher fast voll ({free / gb:.1f} GB frei)",
                        "short": "Speicher fast voll", "note": f"Nur noch {pct:.0f} % von {total / gb:.0f} GB frei – alte Backups löschen, "
                        "Aufbewahrung im Recorder kürzen oder Medien auslagern"})
        elif days is not None and days <= DISK_DAYS:
            out.append({"key": "disk", "icon": "mdi:harddisk", "title": f"Speicher voll in ca. {days} Tagen",
                        "short": f"Speicher voll in {days} Tagen", "note": f"{free / gb:.1f} GB frei, es werden ca. {-sl / 1024 ** 2:.0f} MB pro Tag weniger "
                        "– alte Backups und Datenbank prüfen"})
    if m and m.get("db") is not None:
        db = m["db"]
        info["db_mb"] = round(db / 1024 ** 2)
        pts = sorted((date.fromisoformat(k).toordinal(), v["db"]) for k, v in hist.items() if v.get("db") is not None)
        sl = _slope(pts)
        info["db_grow_mb"] = round(sl / 1024 ** 2) if sl is not None else None
        if sl is not None and sl / 1024 ** 2 >= DB_GROW_MB:
            out.append({"key": "dbgrow", "icon": "mdi:database-arrow-up-outline", "title": f"Datenbank wächst schnell ({sl / 1024 ** 2:.0f} MB pro Tag)",
                        "short": "Datenbank wächst schnell", "note": f"jetzt {db / gb:.1f} GB – häufig schreibende Sensoren im Recorder ausschließen "
                        "(z. B. Leistung im Sekundentakt)"})
        elif db >= DB_BIG_GB * gb:
            out.append({"key": "db", "icon": "mdi:database-alert-outline", "title": f"Datenbank groß ({db / gb:.1f} GB)", "short": "Datenbank groß",
                        "note": "Große Datenbanken machen Verlauf und Backups langsam – Aufbewahrung (purge_keep_days) kürzen oder Sensoren ausschließen"})
    ents = sysmon(hass)

    def num(eid: str | None) -> float | None:
        st = hass.states.get(eid) if eid else None
        try:
            return float(st.state) if st is not None else None
        except (TypeError, ValueError):
            return None

    for key, lim, hold, icon, title, note in (
            ("mem", MEM_PCT, MEM_S, "mdi:memory", "Arbeitsspeicher knapp", "über {v:.0f} % seit {m} Min. – Apps bzw. Add-ons prüfen, die viel Speicher brauchen"),
            ("temp", TEMP_C, TEMP_S, "mdi:thermometer-high", "Rechner zu heiß", "{v:.0f} °C seit {m} Min. – Lüftung und Staub prüfen, nicht im Schrank betreiben")):
        v = num(ents.get("memory" if key == "mem" else "temp"))
        info[key] = v
        if v is not None and v >= lim:
            t0 = runs.setdefault(key, now)
            if now - t0 >= hold:
                out.append({"key": key, "icon": icon, "title": f"{title} ({v:.0f}{' %' if key == 'mem' else ' °C'})", "short": title,
                            "note": note.format(v=v, m=int((now - t0) // 60))})
        else:
            runs.pop(key, None)
    return out, info
