"""Netzwerk (Wachwerk › Netzwerk): Geräte im Heimnetz aus der Integration „FRITZ!Box Netzwerk“ (fritzbox_netzwerk) bzw.
„FRITZ!Box Tools“ (fritz) auswerten – wer ist online, in welchem Netz, über WLAN oder LAN, welches Smart-Home-Gerät gehört
dazu; neue, unbekannte Geräte; Geräte im falschen Netz; wichtige Geräte offline.

Hauswerk liest nur. Bevorzugte Quelle ist die Geräteliste „hosts“ am Sensor „… Geräte“ von FRITZ!Box Netzwerk (WLAN-Band,
Repeater, Gastnetz, Internetzugang, Hersteller, zuletzt gesehen). Ohne sie werden die Attribute der Gerätetracker tolerant
gelesen (deutsch/englisch, verschiedene Namen).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

PLATFORMS = ("fritzbox_netzwerk", "fritz")
NETS = {"heim": "Heimnetz", "smart": "Smart-Home", "gast": "Gastnetz"}
BAD = ("unavailable", "unknown", None, "")


def _a(attrs: dict, *keys: str) -> Any:
    """Erstes vorhandene Attribut (Groß-/Kleinschreibung egal)."""
    low = {str(k).lower(): v for k, v in attrs.items()}
    for k in keys:
        v = low.get(k)
        if v not in (None, "", "unknown"):
            return v
    return None


def norm_mac(mac: Any) -> str | None:
    if not mac:
        return None
    m = re.sub(r"[^0-9a-f]", "", str(mac).lower())
    return ":".join(m[i:i + 2] for i in range(0, 12, 2)) if len(m) == 12 else None


def conn_kind(v: Any) -> str | None:
    s = str(v or "").lower()
    if not s:
        return None
    if any(w in s for w in ("wlan", "wifi", "wi-fi", "802.11", "funk", "wireless")):
        return "WLAN"
    if any(w in s for w in ("lan", "ethernet", "kabel", "cable")):
        return "LAN"
    return None


def band_of(v: Any) -> str | None:
    s = str(v or "").lower().replace(",", ".")
    if not s:
        return None
    for b in ("6", "5", "2.4"):
        if re.search(rf"(^|[^0-9.]){re.escape(b)}\s*ghz", s) or s.strip() == b:
            return f"{b.replace('.', ',')} GHz"
    return str(v)


def tracker_ids(hass: HomeAssistant) -> list[str]:
    """Gerätetracker der FRITZ!Box-Integrationen (FRITZ!Box Netzwerk bevorzugt)."""
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        reg = er.async_get(hass)
        by = {p: [] for p in PLATFORMS}
        for e in reg.entities.values():
            if e.domain == "device_tracker" and e.platform in by and not e.disabled_by:
                by[e.platform].append(e.entity_id)
        for p in PLATFORMS:
            if by[p]:
                return sorted(by[p])
    except Exception:  # noqa: BLE001
        pass
    # Rückfall (Tests, ohne Registry): Tracker mit Quelle „router“ und MAC
    return sorted(s.entity_id for s in hass.states.async_all("device_tracker")
                  if str(s.attributes.get("source_type") or "") == "router" and _a(dict(s.attributes), "mac", "mac_address"))


def _ha_devices(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """MAC → Home-Assistant-Gerät (Name, Bereich, Entitäten) über die Netzwerk-Verbindungen im Geräte-Register."""
    out: dict[str, dict[str, Any]] = {}
    try:
        from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        dreg, ereg = dr.async_get(hass), er.async_get(hass)
        for d in dreg.devices.values():
            macs = [norm_mac(v) for t, v in getattr(d, "connections", set()) or set() if t in ("mac", "network_mac")]
            if not macs:
                continue
            ents = [e.entity_id for e in er.async_entries_for_device(ereg, d.id) if not e.disabled_by and not e.entity_id.startswith("device_tracker.")]
            info = {"id": d.id, "name": d.name_by_user or d.name or "", "entities": ents}
            for m in macs:
                if m:
                    out.setdefault(m, info)
    except Exception:  # noqa: BLE001
        pass
    return out


def hosts_sensor(hass: HomeAssistant):
    """Sensor mit der Geräteliste „hosts“ (FRITZ!Box Netzwerk)."""
    for st in hass.states.async_all("sensor"):
        h = st.attributes.get("hosts")
        if isinstance(h, list) and h and isinstance(h[0], dict) and "mac" in h[0]:
            return st
    return None


def _ts(v: Any) -> float | None:
    if not v:
        return None
    d = dt_util.parse_datetime(str(v))
    return d.timestamp() if d is not None else None


def _ha_device_by_id(hass: HomeAssistant, dev_id: str) -> dict[str, Any] | None:
    try:
        from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        d = dr.async_get(hass).async_get(dev_id)
        if d is None:
            return None
        ents = [e.entity_id for e in er.async_entries_for_device(er.async_get(hass), d.id) if not e.disabled_by and not e.entity_id.startswith("device_tracker.")]
        return {"id": d.id, "name": d.name_by_user or d.name or "", "entities": ents}
    except Exception:  # noqa: BLE001
        return None


def guest_by_ip(ip: str | None, home_prefix: str | None) -> bool | None:
    if not ip:
        return None
    if str(ip).startswith("192.168.179."):
        return True   # Gastnetz der FRITZ!Box
    if not home_prefix:
        return None
    return not str(ip).startswith(home_prefix)


def inet_switches(hass: HomeAssistant) -> dict[str, str]:
    """Internetzugang je Gerät: Schalter der Integration FRITZ!Box Tools (`switch.*_internet_access`) nach MAC."""
    out: dict[str, str] = {}
    try:
        from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
        for e in er.async_get(hass).entities.values():
            if e.domain != "switch" or e.platform != "fritz" or not str(e.unique_id).endswith("_internet_access") or e.disabled_by:
                continue
            mac = norm_mac(str(e.unique_id)[: -len("_internet_access")])
            if mac:
                out[mac] = e.entity_id
    except Exception:  # noqa: BLE001 - ohne Register (Tests) einfach keine Schalter
        return out
    return out


def collect(hass: HomeAssistant, persist: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """Alle Netzgeräte mit Netz, Verbindung, Smart-Home-Gerät, Soll-Netz und Hinweisen."""
    now = now or dt_util.utcnow().timestamp()
    ids = tracker_ids(hass)
    known = persist.get("net_known") or {}
    want = persist.get("net_want") or {}
    watch = set(persist.get("net_watch") or [])
    has = _ha_devices(hass)
    # Netz von Home Assistant selbst (für „Gast“ aus der IP)
    try:
        from homeassistant.helpers.network import get_url  # noqa: PLC0415
        own = re.search(r"//(\d+\.\d+\.\d+)\.\d+", get_url(hass, allow_external=False, allow_cloud=False) or "")
        home_prefix = own.group(1) + "." if own else None
    except Exception:  # noqa: BLE001
        home_prefix = None
    devs = []
    sws = inet_switches(hass)
    hs = hosts_sensor(hass)
    if hs is not None:
        ids = []
        trackers = {str(k).lower(): v for k, v in (hs.attributes.get("trackers") or {}).items()}
        for h in hs.attributes.get("hosts") or []:
            mac = norm_mac(h.get("mac"))
            key = mac or f"host:{h.get('index')}"
            on = bool(h.get("active"))
            ip = h.get("ip") or None
            g = h.get("guest")
            guest = bool(g) if g is not None else guest_by_ip(ip, home_prefix)
            conn = conn_kind(h.get("connection")) or conn_kind(h.get("link_type"))
            band = band_of(h.get("band")) if h.get("band") else None
            if band and not conn:
                conn = "WLAN"
            wifi = h.get("wifi") or {}
            sig = wifi.get("signal")
            sig = f"{sig} dBm" if isinstance(sig, (int, float)) else sig
            if sig in (None, "") and wifi.get("score") is not None:
                sig = f"{wifi['score']} %"
            mbit = h.get("link_mbit") or wifi.get("mbit")
            node = h.get("connected_via") or (("FRITZ!Box" if conn else None) if on else None)
            if node and str(node).lower() in ("fritz.box", "box"):
                node = "FRITZ!Box"
            last_ts = now if on else _ts(h.get("last_seen"))
            ha = None
            dev_id = h.get("ha_device_id")
            if dev_id:
                ha = next((v for v in has.values() if v["id"] == dev_id), None) or _ha_device_by_id(hass, dev_id)
            if ha is None and mac:
                ha = has.get(mac)
            bad_ents = [e for e in (ha or {}).get("entities", []) if (s := hass.states.get(e)) is not None and s.state == "unavailable"]
            net = "gast" if guest else "heim"
            w = want.get(key)
            name = (known.get(key) or {}).get("name") or h.get("ha_name") or h.get("friendly_name") or h.get("name") or h.get("host_name") or key
            wan = str(h.get("wan_access") or "").lower()
            devs.append({
                "key": key, "entity": trackers.get(re.sub(r"[^0-9a-f]", "", (mac or "").lower())), "name": str(name), "ip": ip, "mac": mac,
                "on": on, "net": net, "conn": conn, "band": band, "signal": sig, "mbit": round(mbit) if isinstance(mbit, (int, float)) and mbit else None,
                "node": str(node) if node else None, "last": round(last_ts) if last_ts else None,
                "ha": {"id": ha["id"], "name": ha["name"], "n": len(ha["entities"]), "bad": bad_ents[:5]} if ha else None,
                "vendor": h.get("vendor") or None, "model": h.get("model") or None, "repeater": bool(h.get("repeater")),
                "inet": False if (h.get("blocked") or wan in ("denied", "blocked", "gesperrt")
                                  or ((sw := sws.get(mac or "")) and (st := hass.states.get(sw)) is not None and st.state == "off")) else True,
                "inet_sw": sws.get(mac or ""),
                "lost": bool(h.get("lost")) and not h.get("lost_ignore"), "lost_days": h.get("lost_days"),
                "first": round(t) if (t := _ts(h.get("first_seen"))) else None,
                "want": w, "wrong": bool(w) and ((w == "gast") != (net == "gast")), "watch": key in watch,
                "known": key in known, "new": key not in known and bool(persist.get("net_init")),
            })
    for eid in ids:
        st = hass.states.get(eid)
        if st is None:
            continue
        at = dict(st.attributes)
        mac = norm_mac(_a(at, "mac", "mac_address", "macaddress"))
        ip = _a(at, "ip", "ip_address", "ipv4", "ip_adresse")
        on = st.state == "home" or st.state == "on"
        g = _a(at, "guest", "is_guest", "guest_network", "gast", "gastnetz", "guest_access")
        guest = (str(g).lower() in ("true", "1", "yes", "ja", "on")) if g is not None else guest_by_ip(ip, home_prefix)
        conn = conn_kind(_a(at, "connection", "connection_type", "interface_type", "interface", "verbindung", "verbindungsart", "medium", "type"))
        band = band_of(_a(at, "band", "wifi_band", "wlan_band", "frequency", "frequenzband", "frequenz"))
        if band and not conn:
            conn = "WLAN"
        sig = _a(at, "signal", "signal_strength", "rssi", "signalstaerke", "signalstärke", "quality")
        node = _a(at, "mesh_node", "connected_to", "access_point", "repeater", "parent", "node", "verbunden_mit", "mesh_knoten")
        last = _a(at, "last_online", "zuletzt_online", "last_time_reachable", "last_seen", "last_activity", "last_changed_online")
        last_ts = None
        if last:
            d = dt_util.parse_datetime(str(last))
            last_ts = d.timestamp() if d is not None else None
        if on:
            last_ts = now
        ha = has.get(mac) if mac else None
        ha_name = _a(at, "ha_device", "ha_name", "home_assistant_device", "ha_geraet")
        bad_ents = []
        if ha:
            for e in ha["entities"]:
                s = hass.states.get(e)
                if s is not None and s.state == "unavailable":
                    bad_ents.append(e)
        net = "gast" if guest else "heim"
        key = mac or eid
        w = want.get(key)
        name = (known.get(key) or {}).get("name") or ha_name or (ha or {}).get("name") or _a(at, "host_name", "hostname", "name") or st.name or eid
        devs.append({
            "key": key, "entity": eid, "name": str(name), "ip": ip, "mac": mac, "on": on, "net": net, "conn": conn, "band": band,
            "signal": sig, "node": str(node) if node else None, "last": round(last_ts) if last_ts else None,
            "ha": {"id": ha["id"], "name": ha["name"], "n": len(ha["entities"]), "bad": bad_ents[:5]} if ha else None,
            "want": w, "wrong": bool(w) and ((w == "gast") != (net == "gast")), "watch": key in watch,
            "known": key in known, "new": key not in known and bool(persist.get("net_init")),
        })
    devs.sort(key=lambda d: (not d["on"], d["name"].lower()))
    return {"devices": devs, "source": "fritzbox_netzwerk" if hs is not None else next((p for p in PLATFORMS if ids), None), "t": round(now),
            "n": len(devs), "online": sum(1 for d in devs if d["on"]), "guest": sum(1 for d in devs if d["net"] == "gast"),
            "wlan": sum(1 for d in devs if d["on"] and d["conn"] == "WLAN"), "lan": sum(1 for d in devs if d["on"] and d["conn"] == "LAN"),
            "new": [d["key"] for d in devs if d["new"]], "wrong": [d["key"] for d in devs if d["wrong"]],
            "watch_off": [d["key"] for d in devs if d["watch"] and not d["on"]]}


def throughput(hass: HomeAssistant) -> dict[str, Any] | None:
    """Durchsatz der FRITZ!Box (falls die Integration Sensoren dafür hat)."""
    out: dict[str, Any] = {}
    hs = hosts_sensor(hass)
    c = (hs.attributes.get("connection") or {}) if hs is not None else {}
    if c:
        unit = next((s.attributes.get("unit_of_measurement") for s in hass.states.async_all("sensor")
                     if re.search(r"fritz.*download_aktuell", s.entity_id)), None) or "kB/s"
        for k in ("down", "up"):
            if c.get(f"{k}_rate") is not None:
                out[k] = {"v": c[f"{k}_rate"], "u": unit}
            if c.get(f"{k}_max"):
                out[f"{k}_max"] = c[f"{k}_max"]
        if c.get("uptime"):
            out["uptime_s"] = c["uptime"]
        if c.get("external_ip"):
            out["ip"] = c["external_ip"]
        return out or None
    for st in hass.states.async_all("sensor"):
        eid = st.entity_id
        if st.state in BAD or not re.search(r"fritz", eid):
            continue
        if re.search(r"(download|empfang|receive).*(durchsatz|throughput|rate)|(durchsatz|throughput).*(download|empfang|receive)", eid):
            out["down"] = {"v": st.state, "u": st.attributes.get("unit_of_measurement") or ""}
        elif re.search(r"(upload|senden|send).*(durchsatz|throughput|rate)|(durchsatz|throughput).*(upload|senden|send)", eid):
            out["up"] = {"v": st.state, "u": st.attributes.get("unit_of_measurement") or ""}
        elif re.search(r"(uptime|verbindungsdauer|connection_uptime|online_seit)", eid):
            out["uptime"] = st.state
    return out or None


def tp_sample(tp: dict[str, Any] | None) -> tuple[float, float] | None:
    """Aktueller Durchsatz als Zahlen (↓, ↑) in der Einheit der Integration – None, wenn nicht lesbar."""
    if not tp:
        return None
    try:
        dn = float(str((tp.get("down") or {}).get("v")).replace(",", "."))
        up = float(str((tp.get("up") or {}).get("v", 0)).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return (dn, up)


def tp_record(hist: list[list[float]], now: float, sample: tuple[float, float], keep_h: int = 168) -> list[list[float]]:
    """Stundenwerte fortschreiben: [Stunde, ↓ Mittel, ↑ Mittel, ↓ Spitze, Anzahl] – 7 Tage."""
    hour = float(int(now // 3600) * 3600)
    if hist and hist[-1][0] == hour:
        h = hist[-1]
        n = h[4] + 1
        h[1] = round((h[1] * h[4] + sample[0]) / n, 1)
        h[2] = round((h[2] * h[4] + sample[1]) / n, 1)
        h[3] = round(max(h[3], sample[0]), 1)
        h[4] = n
    else:
        hist.append([hour, round(sample[0], 1), round(sample[1], 1), round(sample[0], 1), 1])
    cut = hour - keep_h * 3600
    return [h for h in hist if h[0] > cut]


def week_line(persist: dict[str, Any], now: float) -> str | None:
    """Wochenbericht: neue Geräte und Internet-Ausfälle der letzten 7 Tage."""
    wk = now - 7 * 86400
    new = [n["name"] for n in persist.get("net_newlog") or [] if n.get("t", 0) >= wk]
    outs = [o for o in persist.get("net_outages") or [] if o.get("at", 0) >= wk]
    parts = []
    if new:
        parts.append(f"{len(new)} neue{'s' if len(new) == 1 else ''} Gerät{'e' if len(new) != 1 else ''} ({', '.join(new[:3])}{' …' if len(new) > 3 else ''})")
    if outs:
        mins = sum(o.get("min") or 0 for o in outs)
        parts.append(f"{len(outs)}× Internet weg, zusammen {mins} Min." if mins < 120 else f"{len(outs)}× Internet weg, zusammen {mins / 60:.1f} Std.")
    return " · ".join(parts) if parts else None


def _hm(v: str | None, default: str) -> int:
    try:
        h, m = str(v or default).split(":")[:2]
        return int(h) * 60 + int(m)
    except (TypeError, ValueError):
        h, m = default.split(":")
        return int(h) * 60 + int(m)


def screen_times(rule: dict[str, Any], local: datetime) -> tuple[int, int]:
    """(sperren ab, frei ab) in Minuten für diesen Tag: Freitag- und Samstagabend zählen als Wochenende,
    Samstag- und Sonntagmorgen ebenso."""
    wd = local.weekday()
    off = _hm(rule.get("off_we") if wd in (4, 5) else rule.get("off"), "19:30")
    on = _hm(rule.get("on_we") if wd in (5, 6) else rule.get("on"), "07:00")
    return off, on


def screen_blocked(rule: dict[str, Any], local: datetime, extra_until: float | None = None) -> bool:
    """Soll das Internet jetzt gesperrt sein? Nacht über Mitternacht (sperren 19:30, frei 07:00) oder Tag (13:00–15:00)."""
    if rule.get("enabled") is False:
        return False
    if extra_until and local.timestamp() < extra_until:
        return False
    off, on = screen_times(rule, local)
    t = local.hour * 60 + local.minute
    if off == on:
        return False
    return (t >= off or t < on) if off > on else (off <= t < on)


def screen_next(rule: dict[str, Any], local: datetime, extra_until: float | None = None) -> float | None:
    """Nächster Wechsel (Unix-Zeit) – für „gesperrt bis 07:00“ / „frei bis 19:30“."""
    if rule.get("enabled") is False:
        return None
    now = screen_blocked(rule, local, extra_until)
    t = local.replace(second=0, microsecond=0)
    for step in range(1, 2 * 24 * 60, 5):
        x = t + timedelta(minutes=step)
        if screen_blocked(rule, x, extra_until) != now:
            # auf die Minute genau
            for back in range(5):
                y = x - timedelta(minutes=back + 1)
                if screen_blocked(rule, y, extra_until) == now:
                    return (y + timedelta(minutes=1)).timestamp()
            return x.timestamp()
    return None


# ---------------------------------------------------------------- Mesh und schwache Verbindungen
WEAK_MBIT = 20      # WLAN-Verbindung unter … Mbit/s gilt als schwach (2,4-GHz-IoT läuft oft mit 35–40 Mbit/s – das ist normal)
WEAK_SCORE = 40     # bzw. Qualität unter … % (FRITZ!Box Netzwerk: wifi.score)


def _short(name: str) -> str:
    return re.sub(r"^(fritz!?\s*)?(wlan\s*)?repeater[\s_-]*", "", str(name or ""), flags=re.I).strip() or str(name)


def mesh(hass: HomeAssistant) -> dict[str, Any] | None:
    """FRITZ!Box mit Repeatern als Baum (wer hängt woran, LAN/WLAN, Mbit/s, Band, Geräte je Knoten) und schwach verbundene Geräte."""
    hs = hosts_sensor(hass)
    if hs is None:
        return None
    hosts = [h for h in hs.attributes.get("hosts") or [] if isinstance(h, dict)]
    members = [m for m in ((hs.attributes.get("mesh") or {}).get("members") or []) if isinstance(m, dict)]
    box = next((m for m in members if m.get("role") == "box"), None)
    box_name = (box or {}).get("model") or "FRITZ!Box"
    rep_hosts = {str(h.get("name") or h.get("host_name")): h for h in hosts if h.get("repeater")}
    # nur echte Mesh-Repeater – Switches (z. B. ein PoE-Switch, den die FRITZ!Box im Mesh mit aufführt) gehören nicht in die Mesh-Grafik
    names = [str(m.get("name")) for m in members if m.get("role") == "repeater"] or list(rep_hosts)
    box_ids = {"", "box", str((box or {}).get("name") or "fritz.box"), str((box or {}).get("ip") or "fritz.box")}
    nodes: list[dict[str, Any]] = [{"id": "box", "name": box_name, "short": "FRITZ!Box", "role": "box", "online": True, "parent": None,
                                    "link": None, "mbit": None, "band": None, "ip": (box or {}).get("ip")}]
    for n in names:
        m = next((x for x in members if str(x.get("name")) == n), {}) or {}
        h = rep_hosts.get(n) or {}
        via = h.get("connected_via") or m.get("connected_via") or ""
        via = "" if via in box_ids else via
        link = (h.get("link_type") or m.get("link_type") or ("WLAN" if h.get("connection") == "wlan" else "LAN" if h.get("connection") == "lan" else "")) or None
        mbit = h.get("link_mbit") or m.get("link_mbit") or (h.get("wifi") or {}).get("mbit")
        nodes.append({"id": n, "name": n, "short": _short(n), "role": m.get("role") or "repeater", "model": h.get("model") or m.get("model"),
                      "online": bool(h.get("active", m.get("online", True))), "parent": via if via in names else "box",
                      "link": link, "mbit": round(mbit) if isinstance(mbit, (int, float)) and mbit else None,
                      "band": band_of(h.get("band")) if h.get("band") else None, "ip": h.get("ip") or m.get("ip")})
    ids = {x["id"] for x in nodes}
    via_of = lambda h: "box" if (h.get("connected_via") or "") in box_ids else h["connected_via"]  # noqa: E731
    for x in nodes:
        x["clients"] = sum(1 for h in hosts if h.get("active") and not h.get("repeater") and via_of(h) == x["id"] and str(h.get("name")) != x["id"])
        x["wlan"] = sum(1 for h in hosts if h.get("active") and not h.get("repeater") and h.get("connection") == "wlan" and via_of(h) == x["id"])
    # Geräte an unbekannten Knoten der FritzBox zuschlagen
    nodes[0]["clients"] += sum(1 for h in hosts if h.get("active") and not h.get("repeater") and via_of(h) not in ids)
    weak = []
    for h in hosts:
        if not h.get("active") or h.get("connection") != "wlan":
            continue
        wifi = h.get("wifi") or {}
        mbit = h.get("link_mbit") or wifi.get("mbit")
        score = wifi.get("score")
        if (isinstance(mbit, (int, float)) and 0 < mbit < WEAK_MBIT) or (isinstance(score, (int, float)) and score < WEAK_SCORE):
            node = "FRITZ!Box" if (h.get("connected_via") or "") in box_ids else h["connected_via"]
            band = band_of(h.get("band")) if h.get("band") else None
            tip = ("nur 2,4 GHz – Standort näher an " + _short(node) if band == "2,4 GHz" else
                   f"Funk schwach – näher an {_short(node)} oder Repeater versetzen")
            weak.append({"key": norm_mac(h.get("mac")) or str(h.get("index")), "name": str(h.get("ha_name") or h.get("friendly_name") or h.get("name") or "?"),
                         "mbit": round(mbit) if isinstance(mbit, (int, float)) else None, "score": score, "node": _short(node), "band": band, "tip": tip})
    weak.sort(key=lambda w: (w["mbit"] if w["mbit"] is not None else 999, w["score"] if w["score"] is not None else 999))
    for x in nodes:
        if x["role"] == "repeater" and x.get("link") == "WLAN" and x.get("clients", 0) >= 8:
            x["hint"] = f"{x['clients']} Geräte teilen sich die Funkstrecke – per LAN anbinden wäre schneller"
    return {"nodes": nodes, "weak": weak[:12], "weak_n": len(weak), "complete": bool((hs.attributes.get("mesh") or {}).get("complete"))}
