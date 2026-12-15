"""NAS (Wachwerk › Netzwerk und Haus-Technik): QNAP-Server aus der QNAP-Integration auswerten – Zustand, Festplatten,
Speicher je Volume mit Prognose „voll in …“, Temperaturen, Netzwerkanschlüsse – und die Backups von Home Assistant
(letztes, fehlgeschlagen, Ziele: nur lokal oder auch auf dem NAS bzw. außer Haus).

Hauswerk liest nur. Die Sensoren werden über das Entitäten-Register (Plattform „qnap“) je Gerät gesammelt und an
Entitäts-ID, Namen und Attributen erkannt (deutsch/englisch).
"""
from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

PLATFORMS = ("qnap",)
BAD = ("unavailable", "unknown", None, "")
OK_STATES = ("ok", "good", "normal", "ready", "healthy", "up")
DAY = 86400.0
VOL_WARN, VOL_BAD = 90.0, 95.0
SYS_WARN, SYS_BAD = 55.0, 65.0
HDD_WARN, HDD_BAD = 50.0, 58.0
SSD_WARN = 65.0
# Platten, die nicht für den Dauerbetrieb im NAS gedacht sind (WD Green/Blue, Seagate Barracuda)
DESKTOP_HDD = re.compile(r"^(WD\d+(EZRX|EZAZ|EARS|EARX|EZRZ|EZEX)|ST\d+DM)", re.I)


def _f(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _kind(eid: str, label: str, attrs: dict) -> str | None:
    s = f"{eid} {label}".lower()
    if "drive" in {str(k).lower() for k in attrs} or re.search(r"laufwerk|drive|disk|platte", s):
        if attrs.get("unit_of_measurement") in ("°C", "°F") or re.search(r"temp", s):
            return "drive_temp"
        return "drive"
    if re.search(r"volume.*(nutzung|percent|usage|used_pct)|volume_used_percent", s) and attrs.get("unit_of_measurement") == "%":
        return "vol_pct"
    if re.search(r"(freier_speicher|free_space|size_free|volume_free|frei)", s):
        return "vol_free"
    if re.search(r"system_?temp", s):
        return "sys_temp"
    if re.search(r"cpu_?temp", s):
        return "cpu_temp"
    if re.search(r"cpu_(auslastung|usage|load)", s):
        return "cpu"
    if re.search(r"(arbeitsspeicherauslastung|memory_(percent|usage)|ram_usage)", s):
        return "ram"
    if re.search(r"(betriebszeit|uptime)", s):
        return "uptime"
    m = re.search(r"(eth\d+|lan\d+|bond\d+)_link", s)
    if m:
        return "link"
    if re.search(r"_status$", eid) or re.search(r"(^|\s)status$", label.lower()):
        return "status"
    return None


def _vol_name(st) -> str:
    n = str(st.attributes.get("friendly_name") or st.entity_id)
    m = re.search(r"\(([^)]+)\)\s*$", n)
    if m:
        return m.group(1)
    m = re.search(r"_(?:nutzung|usage|free|frei|freier_speicherplatz)_(.+)$", st.entity_id)
    return m.group(1).replace("_", " ").title() if m else n


def entities_by_device(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Gerät → {name, entities} für alle QNAP-Sensoren (Entitäten-Register)."""
    out: dict[str, dict[str, Any]] = {}
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        reg = er.async_get(hass)
        for e in list(reg.entities.values()):
            if getattr(e, "platform", None) in PLATFORMS and e.domain == "sensor" and not getattr(e, "disabled_by", None):
                did = getattr(e, "device_id", None) or "qnap"
                out.setdefault(did, {"name": None, "entities": []})["entities"].append(e.entity_id)
        if out:
            try:
                from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
                dreg = dr.async_get(hass)
                for did, v in out.items():
                    d = dreg.async_get(did)
                    if d is not None:
                        v["name"] = d.name_by_user or d.name
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass
    return out


def disabled_hint(hass: HomeAssistant) -> list[str]:
    """Abgeschaltete QNAP-Sensoren, die für die Überwachung wichtig sind (Plattenzustand, Plattentemperatur)."""
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        return sorted(e.entity_id for e in er.async_get(hass).entities.values()
                      if getattr(e, "platform", None) in PLATFORMS and getattr(e, "disabled_by", None)
                      and re.search(r"laufwerk|drive", e.entity_id))
    except Exception:  # noqa: BLE001
        return []


def eta_days(samples: list[list[float]], pct: float | None) -> float | None:
    """Tage bis voll aus dem Verlauf (Tageswerte [t, %]); nur bei mindestens 7 Tagen Verlauf und spürbarem Wachstum."""
    if pct is None or len(samples) < 2:
        return None
    t0, p0 = samples[0]
    t1, p1 = samples[-1]
    days = (t1 - t0) / DAY
    if days < 7:
        return None
    slope = (p1 - p0) / days
    if slope <= 0.02:
        return None
    return max(0.0, (100.0 - pct) / slope)


def record(hist: dict[str, list[list[float]]], key: str, pct: float | None, now: float) -> None:
    """Höchstens ein Wert je Tag, 120 Tage."""
    if pct is None:
        return
    lst = hist.setdefault(key, [])
    day = now - now % DAY
    if lst and lst[-1][0] >= day:
        lst[-1] = [lst[-1][0], round(pct, 2)]
    else:
        lst.append([round(day), round(pct, 2)])
    hist[key] = [x for x in lst if now - x[0] <= 120 * DAY]


def collect(hass: HomeAssistant, hist: dict[str, list[list[float]]] | None = None, now: float | None = None) -> list[dict[str, Any]]:
    now = now or dt_util.utcnow().timestamp()
    hist = hist or {}
    out = []
    for did, dev in entities_by_device(hass).items():
        n: dict[str, Any] = {"id": did, "name": dev["name"], "status": None, "entity": None, "temp": None, "cpu_temp": None, "cpu": None,
                             "ram": None, "boot": None, "links": [], "drives": {}, "volumes": {}}
        for eid in sorted(dev["entities"]):
            st = hass.states.get(eid)
            if st is None:
                continue
            at = dict(st.attributes)
            k = _kind(eid, str(at.get("friendly_name") or ""), at)
            v = st.state
            if k == "status":
                n["status"], n["entity"] = v, eid
                if not n["name"]:
                    n["name"] = re.sub(r"\s*Status$", "", str(at.get("friendly_name") or ""), flags=re.I) or eid
            elif k in ("drive", "drive_temp"):
                dk = str(at.get("Drive") or at.get("drive") or (re.search(r"(\d+)_(\d+)", eid) and ":".join(re.search(r"(\d+)_(\d+)", eid).groups())) or eid)
                d = n["drives"].setdefault(dk, {"id": dk, "model": None, "type": None, "status": None, "temp": None, "entity": None})
                d["model"] = d["model"] or at.get("Model") or at.get("model")
                d["type"] = d["type"] or str(at.get("Type") or at.get("type") or "").lower() or None
                if k == "drive":
                    d["status"], d["entity"] = (None if v in BAD else v), eid
                else:
                    d["temp"] = _f(v)
            elif k in ("vol_pct", "vol_free"):
                vn = _vol_name(st)
                vo = n["volumes"].setdefault(vn, {"name": vn, "pct": None, "free": None, "unit": None, "entity": None})
                if k == "vol_pct":
                    vo["pct"], vo["entity"] = _f(v), eid
                else:
                    vo["free"], vo["unit"] = _f(v), at.get("unit_of_measurement")
            elif k == "sys_temp":
                n["temp"] = _f(v)
            elif k == "cpu_temp":
                n["cpu_temp"] = _f(v)
            elif k == "cpu":
                n["cpu"] = _f(v)
            elif k == "ram":
                n["ram"] = _f(v)
            elif k == "uptime":
                d = dt_util.parse_datetime(v) if v not in BAD else None
                n["boot"] = round(d.timestamp()) if d is not None else None
            elif k == "link":
                n["links"].append({"name": re.search(r"(eth\d+|lan\d+|bond\d+)", eid).group(1), "up": str(v).lower() == "up" if v not in BAD else None})
        if n["entity"] is None and not n["volumes"] and not n["drives"]:
            continue
        n["name"] = n["name"] or "NAS"
        n["on"] = n["status"] not in BAD
        issues: list[dict[str, str]] = []
        if not n["on"]:
            issues.append({"lvl": "bad", "id": "off", "text": "nicht erreichbar"})
        elif str(n["status"]).lower() not in OK_STATES:
            issues.append({"lvl": "warn", "id": "status", "text": f"Zustand „{n['status']}“"})
        drives = sorted(n["drives"].values(), key=lambda d: d["id"])
        for d in drives:
            if d["status"] is not None and str(d["status"]).lower() not in OK_STATES:
                d["lvl"] = "bad"
                issues.append({"lvl": "bad", "id": f"drive:{d['id']}", "text": f"Platte {d['id']} {d['status']}" + (f" ({d['model']})" if d["model"] else "")})
            elif d["temp"] is not None and d["temp"] >= (SSD_WARN if d["type"] == "ssd" else HDD_BAD):
                d["lvl"] = "bad" if d["type"] != "ssd" else "warn"
                issues.append({"lvl": d["lvl"], "id": f"hot:{d['id']}", "text": f"Platte {d['id']} {d['temp']:.0f} °C"})
            elif d["temp"] is not None and d["type"] != "ssd" and d["temp"] >= HDD_WARN:
                d["lvl"] = "warn"
                issues.append({"lvl": "warn", "id": f"hot:{d['id']}", "text": f"Platte {d['id']} {d['temp']:.0f} °C"})
            else:
                d["lvl"] = "ok" if d["status"] is not None else "na"
            d["desktop"] = bool(d["model"] and DESKTOP_HDD.search(str(d["model"])))
        vols = sorted(n["volumes"].values(), key=lambda v: v["name"].lower())
        for v in vols:
            key = f"{did}:{v['name']}"
            v["eta"] = eta_days(hist.get(key) or [], v["pct"])
            if v["pct"] is not None and v["free"] is not None and v["pct"] < 100:
                v["size"] = round(v["free"] / (1 - v["pct"] / 100), 1)
            else:
                v["size"] = None
            if v["pct"] is None:
                v["lvl"] = "na"
            elif v["pct"] >= VOL_BAD:
                v["lvl"] = "bad"
            elif v["pct"] >= VOL_WARN or (v["eta"] is not None and v["eta"] <= 30):
                v["lvl"] = "warn"
            else:
                v["lvl"] = "ok"
            if v["lvl"] in ("warn", "bad"):
                issues.append({"lvl": v["lvl"], "id": f"vol:{v['name']}",
                               "text": f"{v['name']} {v['pct']:.0f} % voll" + (f" (voll in ~{v['eta']:.0f} Tagen)" if v["eta"] is not None else "")})
        if n["temp"] is not None and n["temp"] >= SYS_WARN:
            issues.append({"lvl": "bad" if n["temp"] >= SYS_BAD else "warn", "id": "temp", "text": f"System {n['temp']:.0f} °C"})
        n["drives"], n["volumes"], n["issues"] = drives, vols, issues
        n["lvl"] = "bad" if any(i["lvl"] == "bad" for i in issues) else "warn" if issues else "ok"
        out.append(n)
    return sorted(out, key=lambda n: n["name"].lower())


# ---------------------------------------------------------------- Backups von Home Assistant
# Alle Backups aus dem Backup-Manager (auch von Hand erstellte – die Backup-Sensoren zählen nur automatische)
_BK: dict[str, Any] = {"at": 0.0, "last": None, "n": None}


async def async_refresh_list(hass: HomeAssistant, max_age: float = 600) -> dict[str, Any]:
    """Höchstens alle 10 Min.: Backups im Backup-Manager lesen (neuestes Datum, Anzahl)."""
    now = dt_util.utcnow().timestamp()
    if now - _BK["at"] < max_age:
        return _BK
    _BK["at"] = now
    try:
        mgr = hass.data.get("backup")
        res = await mgr.async_get_backups()
        backups = res[0] if isinstance(res, tuple) else res
        dates = []
        per: dict[str, float] = {}
        newest: tuple[float, list[str], list[str]] | None = None
        for b in (backups or {}).values():
            g = (lambda k, b=b: b.get(k) if isinstance(b, dict) else getattr(b, k, None))
            d = g("date")
            t = dt_util.parse_datetime(str(d)) if d else None
            if t is None:
                continue
            ts = t.timestamp()
            dates.append(ts)
            ok = [str(a) for a in (g("agents") or {})]
            bad = [str(a) for a in (g("failed_agent_ids") or [])]
            for a in ok:
                per[a] = max(per.get(a, 0.0), ts)
            # Maßstab ist das neueste automatische Backup (ein von Hand nur lokal erstelltes zählt nicht als Fehler)
            auto = g("with_automatic_settings")
            if auto is not False and (newest is None or ts > newest[0]):
                newest = (ts, ok, bad)
        _BK["last"] = max(dates) if dates else None
        _BK["n"] = len(backups or {})
        _BK["per_agent"] = per  # Ziel → wann zuletzt ein Backup dort angekommen ist
        _BK["newest"] = {"at": newest[0], "ok": newest[1], "failed": newest[2]} if newest else None
    except Exception:  # noqa: BLE001 - ohne Backup-Manager bleiben die Sensoren
        _BK["n"] = None
    return _BK


def backup_info(hass: HomeAssistant, nas_names: list[str] | None = None, now: float | None = None) -> dict[str, Any] | None:
    """Letztes erfolgreiches/versuchtes Backup, nächstes, Größe, fehlgeschlagen, Ziele (lokal, NAS, Cloud)."""
    now = now or dt_util.utcnow().timestamp()
    last = attempted = nxt = size = None
    failed = None
    for st in hass.states.async_all("sensor"):
        e = st.entity_id
        if not e.startswith("sensor.backup"):
            continue
        if st.state in BAD:
            continue
        if re.search(r"(last_successful|letztes_erfolgreiches)", e) and not re.search(r"(grosse|size)", e):
            last = (d := dt_util.parse_datetime(st.state)) and d.timestamp()
        elif re.search(r"(last_attempted|zuletzt_versuchtes|letztes_versuchtes)", e):
            attempted = (d := dt_util.parse_datetime(st.state)) and d.timestamp()
        elif re.search(r"(next_scheduled|nachstes_geplantes)", e):
            nxt = (d := dt_util.parse_datetime(st.state)) and d.timestamp()
        elif re.search(r"(grosse|size)", e):
            size = _f(st.state)
    for st in hass.states.async_all("event"):
        if st.entity_id.startswith("event.backup") and st.attributes.get("event_type") == "failed":
            t = (d := dt_util.parse_datetime(st.state)) and d.timestamp()
            if t and (last is None or t > last):
                failed = {"at": round(t), "why": st.attributes.get("failed_reason")}
    if failed is None and attempted and (last is None or attempted - last > 6 * 3600) and now - attempted > 3600:
        failed = {"at": round(attempted), "why": None}
    agents: list[dict[str, Any]] = []
    try:
        mgr = hass.data.get("backup")
        ids = list(getattr(getattr(getattr(mgr.config, "data", None), "create_backup", None), "agent_ids", None) or [])
        all_agents = getattr(mgr, "backup_agents", {}) or {}
        names = [str(x).lower() for x in nas_names or []]
        for aid in ids:
            a = all_agents.get(aid)
            name = str(getattr(a, "name", None) or aid.split(".", 1)[-1])
            low = f"{aid} {name}".lower()
            kind = ("local" if aid in ("backup.local", "hassio.local") else "cloud" if aid.startswith(("cloud.", "google_drive", "onedrive", "backblaze", "aws_s3", "dropbox"))
                    else "nas" if aid.startswith("hassio.") or any(n and n in low for n in names) or re.search(r"nas|smb|nfs|qnap|synology", low) else "other")
            agents.append({"id": aid, "name": name, "kind": kind})
    except Exception:  # noqa: BLE001
        agents = []
    # Ergebnis je Ziel: ist das neueste Backup dort angekommen?
    per = _BK.get("per_agent") or {}
    newest = _BK.get("newest")
    for a in agents:
        got = per.get(a["id"])
        a["last"] = round(got) if got else None
        if newest is None:
            a["ok"] = None
        elif a["id"] in newest["failed"]:
            a["ok"] = False
        elif a["id"] in newest["ok"]:
            a["ok"] = True
        else:
            # neuestes Backup fehlt hier: nur ein Fehler, wenn das Ziel schon vorher eingerichtet war
            a["ok"] = False if got else None
    missing = [a["name"] for a in agents if a.get("ok") is False]
    any_last = _BK.get("last")
    if any_last and (last is None or any_last > last):
        last = any_last  # auch ein von Hand erstelltes Backup zählt
        if failed is not None and failed["at"] < any_last:
            failed = None
    if last is None and attempted is None and not agents:
        return None
    return {"count": _BK.get("n"), "last": round(last) if last else None, "attempted": round(attempted) if attempted else None, "next": round(nxt) if nxt else None,
            "size_mb": round(size) if size is not None else None, "failed": failed, "agents": agents,
            "missing": missing, "known": bool(agents), "external": any(a["kind"] != "local" for a in agents), "on_nas": any(a["kind"] == "nas" for a in agents)}


# ---------------------------------------------------------------- Wake-on-LAN
def wol_buttons(hass: HomeAssistant, macs: list[str]) -> list[str]:
    """Knöpfe der Integration „Wake on LAN“ für diese MAC-Adressen (Entitäts-ID enthält die MAC)."""
    keys = {re.sub(r"[^0-9a-f]", "", str(m).lower()) for m in macs if m}
    out = []
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        cands = [e.entity_id for e in er.async_get(hass).entities.values() if getattr(e, "platform", None) == "wake_on_lan" and e.domain == "button"]
    except Exception:  # noqa: BLE001
        cands = []
    cands = cands or [s.entity_id for s in hass.states.async_all("button") if "wake_on_lan" in s.entity_id]
    for eid in cands:
        if re.sub(r"[^0-9a-f]", "", eid.split(".", 1)[1].replace("wake_on_lan", "")) in keys:
            out.append(eid)
    return sorted(out)
