"""Tagesablauf: was Hauswerk heute vorhat – alle Module auf einer Zeitleiste.

Sammelt die festen Schritte des Tages aus den Modulen (Heizzeiten, Rollläden öffnen/schließen/Beschattung, Licht an/aus,
Lüften, Standby aus, Überschuss-Geräte, Gießen, Mähen, Bildschirmzeit) und zeigt, welche schon vorbei sind.
Schritte mit ``keys`` lassen sich für heute überspringen: Die Module fragen dazu ``haus.plan_skipped(key)`` ab
(Rollwerk ``rw:<profil>:open|close|shading``, Lichtwerk ``lw:<leuchte>:on|off:<minute>``, Kraftwerk ``kw:standby`` und
``kw:start:<entität>``, Beetwerk ``bw:water``). Um Mitternacht gilt wieder alles.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MODULE_GARDEN, MODULE_HEATING, MODULE_HOUSE, MODULE_LIGHT, MODULE_NETWORK, MODULE_POWER, MODULE_SHUTTER

_LOGGER = logging.getLogger(__name__)

MODS = {
    MODULE_HEATING: ("Heizwerk", "#f97316"), "lueften": ("Lüften", "#14b8a6"), MODULE_SHUTTER: ("Rollwerk", "#6366f1"),
    MODULE_LIGHT: ("Lichtwerk", "#eab308"), MODULE_POWER: ("Kraftwerk", "#22c55e"), MODULE_GARDEN: ("Beetwerk", "#65a30d"),
    MODULE_NETWORK: ("Netzwerk", "#8b5cf6"),
}


def _hm(m: float | int) -> str:
    m = int(round(m)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _de(x: float) -> str:
    return (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


def _names(names: list[str], n: int = 3) -> str:
    names = list(dict.fromkeys(x for x in names if x))
    return ", ".join(names[:n]) + (f" +{len(names) - n}" if len(names) > n else "")


class _Plan:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self._groups: dict[tuple, dict[str, Any]] = {}

    def add(self, mod: str, m: float | None, icon: str, title: str, sub: str = "", keys: list[str] | None = None,
            group: tuple | None = None, who: str | None = None, tab: str | None = None, approx: bool = False) -> None:
        """Schritt eintragen; mit ``group`` werden gleiche Schritte zur selben Zeit zusammengefasst (``who`` = Liste)."""
        if m is None or not 0 <= m < 1440:
            return
        m = int(round(m))
        if group is not None:
            g = self._groups.get((mod, m, *group))
            if g is not None:
                g["who"].append(who)
                g["keys"] += keys or []
                return
        it = {"mod": mod, "min": m, "at": _hm(m), "icon": icon, "title": title, "sub": sub, "keys": list(keys or []),
              "who": [who] if who else [], "tab": tab, "approx": approx}
        self.items.append(it)
        if group is not None:
            self._groups[(mod, m, *group)] = it


def build(hass: HomeAssistant) -> dict[str, Any]:
    data = hass.data.get(DOMAIN) or {}
    haus = data.get(MODULE_HOUSE)
    local = dt_util.now()
    now_min = local.hour * 60 + local.minute
    plan = _Plan()
    for fn in (_heating, _shutters, _lights, _power, _garden, _network):
        try:
            fn(hass, data, haus, local, plan)
        except Exception:  # noqa: BLE001 - ein Modul darf den Tagesablauf nicht verhindern
            _LOGGER.debug("Tagesablauf: %s", fn.__name__, exc_info=True)
    skips = haus.plan_skips() if haus is not None and hasattr(haus, "plan_skips") else {}
    out = []
    for it in sorted(plan.items, key=lambda x: (x["min"], x["mod"])):
        who = it.pop("who")
        if who:
            it["title"] = it["title"].replace("{who}", _names(who))
            it["n"] = len(list(dict.fromkeys(who)))
        it["keys"] = list(dict.fromkeys(it["keys"]))
        it["skipped"] = bool(it["keys"]) and all(k in skips for k in it["keys"])
        it["skip_by"] = next((skips[k].get("by") for k in it["keys"] if k in skips and skips[k].get("by")), None) if it["skipped"] else None
        it["past"] = it["min"] <= now_min
        it["color"] = MODS.get(it["mod"], ("", "var(--accent)"))[1]
        it["mod_name"] = MODS.get(it["mod"], (it["mod"], ""))[0]
        out.append(it)
    return {"day": local.date().isoformat(), "now": now_min, "items": out,
            "mods": [k for k in MODS if any(i["mod"] == k for i in out)]}


# ---------------------------------------------------------------- Heizwerk und Lüften
def _heating(hass, data, haus, local, plan: _Plan) -> None:
    ctl = data.get(MODULE_HEATING)
    if ctl is None:
        return
    from .logic import holiday_week_minute  # noqa: PLC0415
    summer = bool(getattr(ctl, "_summer", False))
    away = bool(haus is not None and (getattr(haus, "vacation", False)))
    if not summer and not away:
        hs = getattr(haus, "settings", {}) or {}
        workday = haus.is_workday(local.date()) if haus is not None and hasattr(haus, "is_workday") else None
        day0 = holiday_week_minute(local.weekday() * 1440, workday, int(hs.get("workday_as") or 6))
        for rid, room in (getattr(ctl, "rooms", None) or {}).items():
            if room.get("schedule_entity") or room.get("enabled") is False:
                continue
            name = room.get("name") or rid
            segs = ctl._plan_today(room, day0)
            for i, seg in enumerate(segs):
                if seg["kind"] != "komfort":
                    continue
                t = _de(float(seg["target"]))
                if seg["start"] > 0:
                    plan.add(MODULE_HEATING, seg["start"], "mdi:radiator", "{who} heizt auf " + f"{t} °C", "Komfort laut Heizplan",
                             group=("on", t), who=name, tab="overview")
                if seg["end"] < 1440:
                    nxt = segs[i + 1] if i + 1 < len(segs) else None
                    if nxt is not None and nxt["kind"] != "komfort":
                        e = _de(float(nxt["target"]))
                        plan.add(MODULE_HEATING, seg["end"], "mdi:radiator-disabled", "{who} zurück auf " + f"{e} °C", "Eco laut Heizplan",
                                 group=("off", e), who=name, tab="overview")
    try:
        vp = ctl._vent_plan()
    except Exception:  # noqa: BLE001
        vp = None
    for x in (vp or {}).get("times") or []:
        ts = dt_util.as_local(dt_util.utc_from_timestamp(x["ts"]))
        if ts.date() != local.date():
            continue
        sub = f"{x.get('minutes') or 10} Min. stoßlüften · draußen {_de(float(x['temp']))} °C" if x.get("temp") is not None else ""
        plan.add("lueften", ts.hour * 60 + ts.minute, "mdi:window-open-variant", "Gute Zeit zum Lüften", sub, tab="vent")


# ---------------------------------------------------------------- Rollwerk
def _shutters(hass, data, haus, local, plan: _Plan) -> None:
    rw = data.get(MODULE_SHUTTER)
    if rw is None:
        return
    by_prof: dict[str, list[str]] = {}
    for eid in (rw._shutters() if hasattr(rw, "_shutters") else rw.settings.get("rw_covers") or []):  # Garagentore fährt Rollwerk nie
        cfg = rw.covers.get(eid) or {}
        if cfg.get("auto") is False:
            continue
        pid = cfg.get("profile") or "standard"
        by_prof.setdefault(pid if pid in rw.profiles else "standard", []).append(eid)
    for pid, covers in by_prof.items():
        tl = rw.timeline(pid)
        pname = (rw.profiles.get(pid) or {}).get("name") or pid
        names = _names([rw._name(c) for c in covers], 2)
        sub = f"Profil {pname} · {len(covers)} Rollläden" if len(covers) > 1 else f"Profil {pname}"
        if tl.get("open_min") is not None:
            plan.add(MODULE_SHUTTER, tl["open_min"], "mdi:window-shutter-open", f"{names} öffnen", sub, keys=[f"rw:{pid}:open"],
                     tab="shutters", approx=bool(tl.get("approx")))
        for a, _b in tl.get("shade_min") or []:
            if any(rw.shade_likely(c) for c in covers):
                plan.add(MODULE_SHUTTER, a, "mdi:blinds-horizontal", f"{names} beschatten", f"{sub} · bei Sonne",
                         keys=[f"rw:{pid}:shading"], tab="shutters")
        if tl.get("stage1_min") is not None:
            plan.add(MODULE_SHUTTER, tl["stage1_min"], "mdi:window-shutter", f"{names} auf {int(tl.get('stage1_pos') or 50)} %", sub, tab="shutters")
        if tl.get("close_min") is not None:
            plan.add(MODULE_SHUTTER, tl["close_min"], "mdi:window-shutter", f"{names} schließen", sub, keys=[f"rw:{pid}:close"],
                     tab="shutters", approx=bool(tl.get("approx")))


# ---------------------------------------------------------------- Lichtwerk
def _lights(hass, data, haus, local, plan: _Plan) -> None:
    lw = data.get(MODULE_LIGHT)
    if lw is None:
        return
    for eid in lw.settings.get("lw_lights") or []:
        cfg = lw.lights.get(eid) or {}
        if cfg.get("auto", True) is False:
            continue
        prof = lw.profile(eid)
        for m, action, reason in lw._events(eid, prof, 0):
            on = action == "on"
            plan.add(MODULE_LIGHT, m, "mdi:lightbulb-on-outline" if on else "mdi:lightbulb-off-outline",
                     "Licht an: {who}" if on else "Licht aus: {who}", reason, keys=[f"lw:{eid}:{action}:{round(m)}"],
                     group=(action, reason), who=lw._name(eid), tab="lights")


# ---------------------------------------------------------------- Kraftwerk
def _power(hass, data, haus, local, plan: _Plan) -> None:
    kw = data.get(MODULE_POWER)
    ctl = getattr(kw, "control", None)
    if kw is None or ctl is None:
        return
    from .logic import parse_hm  # noqa: PLC0415
    p = kw.settings
    items = [e for e in p.get("kw_standby_items") or [] if e]
    if p.get("kw_standby_on") and items:
        n = len(items)
        plan.add(MODULE_POWER, parse_hm(p.get("kw_standby_off") or "23:30"), "mdi:power-plug-off-outline",
                 f"Standby aus: {n} Steckdose{'n' if n != 1 else ''}", _names([ctl._name(e) for e in items], 3), keys=["kw:standby"], tab="kwdev")
        plan.add(MODULE_POWER, parse_hm(p.get("kw_standby_back") or "06:30"), "mdi:power-plug-outline",
                 f"Steckdosen wieder an ({n})", "nach Standby aus", tab="kwdev")
    rs = getattr(ctl, "_rs", {}) or {}
    for r in p.get("kw_surplus") or []:
        eid = r.get("entity")
        if not eid or r.get("off"):
            continue
        name = r.get("name") or ctl._name(eid)
        st = rs.get(r.get("id") or eid) or {}
        if (r.get("mode") or "run") == "run":
            plan.add(MODULE_POWER, parse_hm(r.get("from") or "09:00"), "mdi:solar-power-variant", f"{name} mit Sonnenstrom",
                     f"läuft bei Überschuss bis {r.get('to') or '18:00'}", keys=[f"kw:start:{eid}"], tab="kwflow")
        elif r.get("latest"):
            plan.add(MODULE_POWER, parse_hm(r["latest"]), "mdi:play-circle-outline", f"{name} starten – spätestens",
                     "erledigt" if st.get("done") else f"vorher, sobald genug Sonnenstrom da ist (ab {r.get('from') or '09:00'})",
                     keys=[f"kw:start:{eid}"], tab="kwflow")
        else:
            plan.add(MODULE_POWER, parse_hm(r.get("from") or "09:00"), "mdi:play-circle-outline", f"{name} starten mit Sonnenstrom",
                     "erledigt" if st.get("done") else f"sobald genug Überschuss da ist (bis {r.get('to') or '18:00'})",
                     keys=[f"kw:start:{eid}"], tab="kwflow")


# ---------------------------------------------------------------- Beetwerk
def _garden(hass, data, haus, local, plan: _Plan) -> None:
    bw = data.get(MODULE_GARDEN)
    if bw is None:
        return
    today = local.date().isoformat()
    if bw.settings.get("bw_water_auto") and not bw.winter():
        h, m = (int(x) for x in str(bw.settings.get("bw_water_time") or "05:00").split(":")[:2])
        done = bw._persist.get("water_day") == today
        td = bw._persist.get("water_today") or {}
        why = td.get("why") if td.get("day") == today else None
        plan.add(MODULE_GARDEN, h * 60 + m, "mdi:sprinkler-variant", "Gießen nach Bedarf",
                 why or ("erledigt" if done else "Zonen mit Bedarf, außer bei Regen, Frost oder Wind"), keys=["bw:water"], tab="garden")
    mp = bw.mow_plan() if hasattr(bw, "mow_plan") else None
    for d in (mp or {}).get("days") or []:
        if d.get("date") != today:
            continue
        for a, b in d.get("windows") or []:
            plan.add(MODULE_GARDEN, a, "mdi:robot-mower-outline", "Mähen", f"bis {_hm(b)} laut Mähplan", tab="garden")


# ---------------------------------------------------------------- Netzwerk: Bildschirmzeit
def _network(hass, data, haus, local, plan: _Plan) -> None:
    nm = data.get(MODULE_NETWORK)
    if nm is None or not hasattr(nm, "_screen_rules"):
        return
    from . import netzwerk  # noqa: PLC0415
    for r in nm._screen_rules():
        if r.get("enabled") is False:
            continue
        off, on = netzwerk.screen_times(r, local)
        if off == on:
            continue
        name = r.get("name") or "Bildschirmzeit"
        if on > 0:
            plan.add(MODULE_NETWORK, on, "mdi:web-check", f"Internet frei: {name}", "Bildschirmzeit", tab="network")
        plan.add(MODULE_NETWORK, off, "mdi:web-off", f"Internet aus: {name}", "Bildschirmzeit", tab="network")

