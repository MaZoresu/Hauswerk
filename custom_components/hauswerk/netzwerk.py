"""Netzwerk (Wachwerk › Netzwerk): Geräte im Heimnetz aus der Integration „FRITZ!Box Netzwerk“ (fritzbox_netzwerk) bzw.
„FRITZ!Box Tools“ (fritz) auswerten – wer ist online, in welchem Netz, über WLAN oder LAN, welches Smart-Home-Gerät gehört
dazu; neue, unbekannte Geräte; Geräte im falschen Netz; wichtige Geräte offline.

Hauswerk liest nur. Die Attribute der Gerätetracker werden tolerant gelesen (deutsch/englisch, verschiedene Namen), weil
die Integrationen sie unterschiedlich nennen.
"""
from __future__ import annotations

import re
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


def guest_by_ip(ip: str | None, home_prefix: str | None) -> bool | None:
    if not ip:
        return None
    if str(ip).startswith("192.168.179."):
        return True   # Gastnetz der FRITZ!Box
    if not home_prefix:
        return None
    return not str(ip).startswith(home_prefix)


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
    return {"devices": devs, "source": next((p for p in PLATFORMS if ids), None), "t": round(now),
            "n": len(devs), "online": sum(1 for d in devs if d["on"]), "guest": sum(1 for d in devs if d["net"] == "gast"),
            "wlan": sum(1 for d in devs if d["on"] and d["conn"] == "WLAN"), "lan": sum(1 for d in devs if d["on"] and d["conn"] == "LAN"),
            "new": [d["key"] for d in devs if d["new"]], "wrong": [d["key"] for d in devs if d["wrong"]],
            "watch_off": [d["key"] for d in devs if d["watch"] and not d["on"]]}


def throughput(hass: HomeAssistant) -> dict[str, Any] | None:
    """Durchsatz der FRITZ!Box (falls die Integration Sensoren dafür hat)."""
    out = {}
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
