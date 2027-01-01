"""Jahresrückblick über alle Module.

Heizen (Wärme und Kosten, wetterbereinigt gegen das Vorjahr), Solar (Ertrag, selbst genutzt, Vorteil in Euro), größte Verbraucher
(Stromfresser), Mähen, Saugen, Wartung. Zeitraum: 1. Januar bis heute bzw. das ganze Jahr, verglichen mit demselben Zeitraum
im Vorjahr. Alle Zahlen kommen aus den Statistiken von Home Assistant (Energie-Dashboard) und dem, was die Module ohnehin speichern.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from homeassistant.util import dt as dt_util

from . import geraet
from .const import MODULE_CLEAN, MODULE_GARDEN, MODULE_HEATING, MODULE_POWER
from .logic import degree_days

_LOGGER = logging.getLogger(__name__)


def span(year: int, today: date) -> tuple[date, date, bool]:
    """Zeitraum des Rückblicks: [Start, Ende) – im laufenden Jahr bis heute, sonst das ganze Jahr."""
    start = date(year, 1, 1)
    if year >= today.year:
        return start, today, True
    return start, date(year + 1, 1, 1), False


def pct(now: float | None, before: float | None) -> int | None:
    if not now or not before:
        return None
    return round(100 * (now - before) / before)


def eur(x: float | None) -> str:
    return "–" if x is None else f"{x:,.0f} €".replace(",", ".")


def kwh(x: float | None) -> str:
    return "–" if x is None else f"{x:,.0f} kWh".replace(",", ".")


async def _stats(hass, ids: set[str], start: date, end: date, period: str, types: set[str], units: dict | None = None) -> dict[str, list[dict]]:
    return await geraet.async_stats(hass, ids, start, end, period, types, units)


def _sum(stats: dict, ids) -> float:
    return sum((r.get("change") or 0) for sid in ids for r in stats.get(sid) or [])


async def _prefs(hass) -> dict:
    try:
        from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
        return (await async_get_manager(hass)).data or {}
    except Exception:  # noqa: BLE001
        return {}


def _price(hass, flow: dict) -> float | None:
    if flow.get("number_energy_price") is not None:
        return float(flow["number_energy_price"])
    if flow.get("entity_energy_price"):
        st = hass.states.get(flow["entity_energy_price"])
        try:
            return float(st.state) if st is not None else None
        except ValueError:
            return None
    return None


async def _energy(hass, prefs: dict, start: date, end: date, pstart: date, pend: date) -> dict[str, Any] | None:
    src = prefs.get("energy_sources") or []
    solar = [s["stat_energy_from"] for s in src if s.get("type") == "solar" and s.get("stat_energy_from")]
    grids = [s for s in src if s.get("type") == "grid"]
    # Netz: ältere Form mit Listen (flow_from/flow_to), neuere Form (ab HA 2025.x) mit den Zählern direkt an der Quelle
    fin = [f for s in grids for f in (s.get("flow_from") or ([s] if s.get("stat_energy_from") else [])) if f.get("stat_energy_from")]
    fout = [f for s in grids for f in (s.get("flow_to") or ([{"stat_energy_to": s["stat_energy_to"], "stat_compensation": s.get("stat_compensation"),
                                                               "number_energy_price": s.get("number_energy_price_export"),
                                                               "entity_energy_price": s.get("entity_energy_price_export")}] if s.get("stat_energy_to") else []))
            if f.get("stat_energy_to")]
    imp, exp = [f["stat_energy_from"] for f in fin], [f["stat_energy_to"] for f in fout]
    cost = [f["stat_cost"] for f in fin if f.get("stat_cost")]
    comp = [f["stat_compensation"] for f in fout if f.get("stat_compensation")]
    bat_out = [s["stat_energy_from"] for s in src if s.get("type") == "battery" and s.get("stat_energy_from")]
    bat_in = [s["stat_energy_to"] for s in src if s.get("type") == "battery" and s.get("stat_energy_to")]
    dev_list = [d for d in prefs.get("device_consumption") or [] if d.get("stat_consumption")]
    devs = [d["stat_consumption"] for d in dev_list]
    dev_name = {d["stat_consumption"]: d.get("name") for d in dev_list if d.get("name")}
    ids = set(solar + imp + exp + bat_out + bat_in + devs)
    if not (solar or imp):
        return None
    # alle Zähler in kWh (Steckdosen zählen oft in Wh) – der Recorder rechnet um
    now = await _stats(hass, ids, start, end, "month", {"change"}, units={"energy": "kWh"})
    now.update(await _stats(hass, set(cost + comp), start, end, "month", {"change"}))
    prev = await _stats(hass, set(solar + imp + exp), pstart, pend, "month", {"change"}, units={"energy": "kWh"})
    sol, im, ex = _sum(now, solar), _sum(now, imp), _sum(now, exp)
    # Verbrauch im Haus = Netzbezug + Solar − Einspeisung ± Akku; autark = Anteil, der nicht aus dem Netz kam
    use = im + sol - ex + _sum(now, bat_out) - _sum(now, bat_in)
    p_imp = (_sum(now, cost) / im) if cost and im else next((p for f in fin if (p := _price(hass, f)) is not None), None)
    p_exp = (_sum(now, comp) / ex) if comp and ex else next((p for f in fout if (p := _price(hass, f)) is not None), None)
    own = max(0.0, sol - ex)
    gain = (own * p_imp if p_imp else 0) + (ex * p_exp if p_exp and ex else 0) if solar else None
    top = sorted(((sid, _sum(now, [sid])) for sid in devs), key=lambda x: -x[1])[:5]

    def name(sid: str) -> str:
        if dev_name.get(sid):
            return dev_name[sid]  # Name aus dem Energie-Dashboard (z. B. „Geschirrspüler“)
        st = hass.states.get(sid)
        n = (st.name if st is not None else None) or sid.split(".")[-1]
        for w in (" Energie", " Energy", " Verbrauch", " energy"):
            n = n.replace(w, "")
        return n
    return {
        "solar": round(sol, 1) if solar else None, "solar_prev": round(_sum(prev, solar), 1) if solar and prev else None,
        "imp": round(im, 1), "imp_prev": round(_sum(prev, imp), 1) if prev else None, "exp": round(ex, 1) if exp else None,
        "use": round(use, 1), "own_pct": round(100 * own / sol) if sol else None, "autark": round(100 * (1 - im / use)) if use > 0 else None,
        "cost": round(_sum(now, cost), 2) if cost else (round(im * p_imp, 2) if p_imp else None),
        "gain": round(gain, 2) if gain else None,
        "top": [{"name": name(sid), "kwh": round(v, 1), "eur": round(v * p_imp, 2) if p_imp else None, "pct": round(100 * v / use) if use > 0 else None}
                for sid, v in top if v > 0],
    }


async def _heat(hass, ctl, start: date, end: date, pstart: date, pend: date) -> dict[str, Any] | None:
    days, pdays = (end - start).days, (pend - pstart).days
    now = await ctl._async_heat_energy(start, days, end_day=end)
    if not now or not now.get("kwh"):
        return None
    prev = await ctl._async_heat_energy(pstart, pdays, end_day=pend)
    out_id = ctl.haus.settings.get("outside_sensor") or ctl.boiler()["entities"].get("outside")
    temps: dict[str, float] = {}
    if out_id:
        stats = await _stats(hass, {out_id}, pstart, end, "day", {"mean"})
        for r in stats.get(out_id) or []:
            if r.get("mean") is not None:
                temps[geraet.row_day(r)] = r["mean"]

    def gt(a: date, b: date) -> tuple[float, int]:
        vals = [v for d, v in temps.items() if a.isoformat() <= d < b.isoformat()]
        return sum(degree_days(v) for v in vals), len(vals)
    k_now = sum(now["kwh"].values())
    c_now = sum(now["cost"].values()) if now.get("cost") else None
    price = (c_now / k_now) if c_now and k_now else (float(ctl.settings["gas_price"]) / 100 if ctl.settings.get("gas_price") else None)
    res: dict[str, Any] = {"kwh": round(k_now, 0), "cost": round(c_now if c_now else k_now * price, 2) if price else None}
    if prev and prev.get("kwh"):
        k_prev = sum(prev["kwh"].values())
        res["kwh_prev"] = round(k_prev, 0)
        res["pct_raw"] = pct(k_now, k_prev)
        g_now, n_now = gt(start, end)
        g_prev, n_prev = gt(pstart, pend)
        if g_now >= 5 and g_prev >= 5 and n_now >= days * 0.7 and n_prev >= pdays * 0.7:
            per_now, per_prev = k_now / g_now, k_prev / g_prev
            res["pct"] = pct(per_now, per_prev)       # wetterbereinigt (Verbrauch je Gradtag)
            res["warmer"] = pct(g_now, g_prev)        # Gradtage: + = kälter als im Vorjahr
            saved = (per_prev - per_now) * g_now
            res["kwh_saved"] = round(saved)
            res["eur_saved"] = round(saved * price) if price else None
    return res


async def _mow(hass, bw, start: date, end: date) -> dict[str, Any] | None:
    ent = (bw.entities() or {}).get("hours")
    if not ent:
        return None
    stats = await _stats(hass, {ent}, start, end, "month", {"max", "min", "change"})
    rows = stats.get(ent) or []
    if not rows:
        return None
    ch = [r.get("change") for r in rows if r.get("change") is not None]
    if ch:
        h = sum(ch)
    else:
        mx = [r["max"] for r in rows if r.get("max") is not None]
        mn = [r["min"] for r in rows if r.get("min") is not None]
        h = (max(mx) - min(mn)) if mx and mn else 0
    return {"hours": round(h, 1)} if h > 0 else None


def _clean(pw, start: date, end: date) -> dict[str, Any] | None:
    a, b = geraet.to_dt(start).timestamp(), geraet.to_dt(end).timestamp()
    runs = [r for r in (pw._persist.get("runs") or []) if a <= (r.get("t") or 0) < b]
    if not runs:
        return None
    return {"runs": len(runs), "area": round(sum(r.get("area") or 0 for r in runs)), "hours": round(sum(r.get("min") or 0 for r in runs) / 60, 1),
            "since": dt_util.utc_from_timestamp(min(r["t"] for r in runs)).date().isoformat()}


def _maint(hd, start: date, end: date) -> dict[str, Any] | None:
    a, b = start.isoformat(), end.isoformat()
    done = [h for h in hd._persist.get("history") or [] if a <= str(h.get("at") or "")[:10] < b]
    if not done:
        return None
    names: dict[str, int] = {}
    for h in done:
        names[h["name"]] = names.get(h["name"], 0) + 1
    cost = sum(float(h.get("cost") or 0) for h in done)
    return {"done": len(done), "cost": round(cost, 2) if cost else None, "top": sorted(names, key=lambda n: -names[n])[:4]}


async def async_year_review(hd, year: int | None = None) -> dict[str, Any]:
    """Rückblick als Abschnitte (für das Fenster) und als Text (für die Nachricht)."""
    hass = hd.hass
    today = dt_util.now().date()
    year = year or today.year
    start, end, running = span(year, today)
    pstart = date(year - 1, 1, 1)
    pend = (pstart + (end - start)) if running else date(year, 1, 1)
    if running and (end - start).days < 1:
        return {"year": year, "running": True, "sections": [], "lines": [], "title": f"Jahresrückblick {year}", "text": "Das Jahr hat gerade erst begonnen."}
    secs: list[dict[str, Any]] = []
    lines: list[str] = []
    ctl = hd._mod(MODULE_HEATING)
    if ctl is not None:
        try:
            h = await _heat(hass, ctl, start, end, pstart, pend)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Jahresrückblick: Heizen nicht berechenbar", exc_info=True)
            h = None
        if h:
            sub = []
            if h.get("pct") is not None:
                sub.append(f"wetterbereinigt {abs(h['pct'])} % {'sparsamer' if h['pct'] < 0 else 'mehr'} als im Vorjahr")
            elif h.get("pct_raw") is not None:
                sub.append(f"{abs(h['pct_raw'])} % {'weniger' if h['pct_raw'] < 0 else 'mehr'} als im Vorjahr")
            if h.get("warmer") is not None:
                sub.append(f"das Jahr war {abs(h['warmer'])} % {'kälter' if h['warmer'] > 0 else 'milder'}")
            if h.get("eur_saved"):
                sub.append(f"{'gespart' if h['eur_saved'] > 0 else 'mehr bezahlt'}: ca. {eur(abs(h['eur_saved']))}")
            secs.append({"key": "heat", "icon": "mdi:radiator", "c": "#f97316", "title": "Heizen", "big": eur(h["cost"]) if h.get("cost") else kwh(h["kwh"]),
                         "small": kwh(h["kwh"]) + " Wärme" if h.get("cost") else "Wärme", "sub": sub, "data": h})
            lines.append(f"🔥 Heizen: {kwh(h['kwh'])}" + (f" ({eur(h['cost'])})" if h.get("cost") else "") + (f" – {sub[0]}" if sub else ""))
    kw = hd._mod(MODULE_POWER)
    prefs = await _prefs(hass)
    try:
        e = await _energy(hass, prefs, start, end, pstart, pend) if prefs else None
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Jahresrückblick: Energie nicht berechenbar", exc_info=True)
        e = None
    if e and e.get("solar"):
        sub = [f"{e['own_pct']} % selbst genutzt" if e.get("own_pct") is not None else "", f"{e['autark']} % autark" if e.get("autark") is not None else ""]
        p = pct(e["solar"], e.get("solar_prev"))
        if p is not None:
            sub.append(f"{abs(p)} % {'mehr' if p >= 0 else 'weniger'} als im Vorjahr")
        secs.append({"key": "solar", "icon": "mdi:solar-power-variant", "c": "#f59e0b", "title": "Solar", "big": kwh(e["solar"]),
                     "small": f"Vorteil ca. {eur(e['gain'])}" if e.get("gain") else "erzeugt", "sub": [x for x in sub if x], "data": e})
        lines.append(f"☀️ Solar: {kwh(e['solar'])}" + (f", Vorteil ca. {eur(e['gain'])}" if e.get("gain") else "") + (f", {e['autark']} % autark" if e.get("autark") is not None else ""))
    if e:
        p = pct(e["imp"], e.get("imp_prev"))
        sub = [f"{kwh(e['use'])} verbraucht", f"Netzbezug {abs(p)} % {'mehr' if p >= 0 else 'weniger'} als im Vorjahr" if p is not None else ""]
        secs.append({"key": "power", "icon": "mdi:transmission-tower-import", "c": "#8b5cf6", "title": "Strom aus dem Netz", "big": kwh(e["imp"]),
                     "small": eur(e["cost"]) if e.get("cost") else "Netzbezug", "sub": [x for x in sub if x], "data": e})
        if e.get("top"):
            secs.append({"key": "top", "icon": "mdi:lightning-bolt-circle", "c": "#ef4444", "title": "Größte Verbraucher", "big": e["top"][0]["name"],
                         "small": kwh(e["top"][0]["kwh"]), "sub": [], "rows": [[t["name"], kwh(t["kwh"]), eur(t["eur"]) if t.get("eur") else (f"{t['pct']} %" if t.get("pct") is not None else "")] for t in e["top"]]})
            lines.append("⚡ Größte Verbraucher: " + ", ".join(f"{t['name']} {kwh(t['kwh'])}" for t in e["top"][:3]))
    if kw is not None:
        finds = (kw.watch.status() or {}).get("findings") or []
        sb = kw.control.status().get("standby") or {}
        bits = [f["title"] for f in finds][:3]
        if bits or sb.get("kwh_year"):
            secs.append({"key": "watch", "icon": "mdi:magnify-scan", "c": "#64748b", "title": "Aufgefallen", "big": f"{len(finds)} Hinweis{'e' if len(finds) != 1 else ''}" if finds else "alles unauffällig",
                         "small": "", "sub": bits + ([f"Standby nachts aus spart ca. {sb['kwh_year']:.0f} kWh im Jahr"] if sb.get("kwh_year") else [])})
    bw = hd._mod(MODULE_GARDEN)
    if bw is not None and bw.mower():
        try:
            m = await _mow(hass, bw, start, end)
        except Exception:  # noqa: BLE001
            m = None
        if m:
            secs.append({"key": "mow", "icon": "mdi:robot-mower-outline", "c": "#16a34a", "title": "Mähen", "big": f"{m['hours']:.0f} Std.", "small": "gemäht", "sub": []})
            lines.append(f"🤖 Mähen: {m['hours']:.0f} Std.")
    pw = hd._mod(MODULE_CLEAN)
    if pw is not None:
        c = _clean(pw, start, end)
        if c:
            secs.append({"key": "clean", "icon": "mdi:robot-vacuum", "c": "#14b8a6", "title": "Saugen", "big": f"{c['area']:,} m²".replace(",", "."), "small": "gesaugt",
                         "sub": [f"{c['runs']} Fahrten · {c['hours']:.0f} Std.".replace(".0 ", " ")] + ([f"erfasst seit {date.fromisoformat(c['since']).strftime('%d.%m.')}"] if c["since"] > start.isoformat() else [])})
            lines.append(f"🧹 Saugen: {c['runs']} Fahrten, {c['area']:,} m²".replace(",", "."))
    mt = _maint(hd, start, end)
    if mt:
        secs.append({"key": "maint", "icon": "mdi:wrench-check-outline", "c": "#64748b", "title": "Wartung", "big": f"{mt['done']} erledigt", "small": eur(mt["cost"]) if mt.get("cost") else "",
                     "sub": [", ".join(mt["top"])]})
        lines.append(f"🔧 Wartung: {mt['done']} erledigt" + (f", {eur(mt['cost'])}" if mt.get("cost") else ""))
    label = f"1. Januar bis {(end - timedelta(days=1)).strftime('%d.%m.%Y')}" if running else f"ganzes Jahr {year}"
    return {"year": year, "running": running, "label": label, "vs": f"Vergleich: {pstart.strftime('%d.%m.%Y')} – {(pend - timedelta(days=1)).strftime('%d.%m.%Y')}",
            "sections": secs, "lines": lines, "title": f"Jahresrückblick {year}",
            "text": "\n".join(lines) or "Für dieses Jahr liegen noch keine Werte vor."}
