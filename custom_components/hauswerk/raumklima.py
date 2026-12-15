"""Raumklima-Empfehlung: Heizwerk, Lüften und Rollwerk gemeinsam bewerten.

Je Raum und Tag ein Satz aus Wetter-Vorhersage (Stunden), Sonne aufs Fenster, Innen-/Außentemperatur und Feuchte:
- Sommer: „Bis 9 Uhr lüften, ab 10 Uhr Rollläden zu, ab 21 Uhr wieder auf“ (Hitzeschutz, auf Wunsch fährt Rollwerk selbst).
- Winter: „Sonne 11–15 Uhr: Rollläden offen lassen, wärmt mit · Lüften am besten um 14 Uhr“.
Reine Logik ohne Home Assistant – getestet in tests/test_smoke.py.
"""
from __future__ import annotations

from datetime import datetime, tzinfo
from typing import Any

from .logic import sun_position

HEAT_TEMP = 26.0        # heißer Tag ab Tageshöchstwert (°C) – einstellbar
WARM_DAY = 22.0         # warm genug, wenn es drinnen schon warm ist
WARM_ROOM = 24.0
COOL_MARGIN = 2.0       # draußen mindestens so viel kühler als drinnen, damit Lüften kühlt
WINTER_MAX = 15.0       # Heizzeit: Tageshöchstwert darunter
SUN_HALF_ANGLE = 60.0   # Fenster bekommt Sonne, solange sie höchstens so weit seitlich steht
SUN_MIN_ELEV = 10.0
SUN_COND = {"sunny", "partlycloudy", "clear-night"}


def _h(ts: float, tz: tzinfo) -> str:
    """„9 Uhr“ bzw. „9:30 Uhr“."""
    d = datetime.fromtimestamp(ts, tz)
    return f"{d.hour} Uhr" if d.minute < 8 else f"{d.hour}:{d.minute // 15 * 15:02d} Uhr"


def sun_window(day_start: float, lat: float, lon: float, facing: float,
               half_angle: float = SUN_HALF_ANGLE, min_elev: float = SUN_MIN_ELEV) -> tuple[float, float] | None:
    """Wann scheint heute die Sonne aufs Fenster (Richtung facing)? Erster und letzter Zeitpunkt (10-Min.-Raster)."""
    first = last = None
    t = day_start + 4 * 3600
    while t <= day_start + 22 * 3600:
        az, el = sun_position(t, lat, lon)
        if el >= min_elev and abs((az - facing + 180) % 360 - 180) <= half_angle:
            first = first if first is not None else t
            last = t
        t += 600
    return (first, last) if first is not None else None


def _blocks(hours: list[dict], ok) -> list[tuple[float, float]]:
    """Zusammenhängende Stunden, für die ok(h) gilt: [(Beginn, Ende), …]."""
    out: list[list[float]] = []
    for h in hours:
        if ok(h):
            if out and abs(out[-1][1] - h["ts"]) < 60:
                out[-1][1] = h["ts"] + 3600
            else:
                out.append([h["ts"], h["ts"] + 3600])
    return [(a, b) for a, b in out]


def advise(*, t_in: float | None, rh_in: float | None, hours: list[dict], now: float, tz: tzinfo,
           lat: float | None, lon: float | None, facing: float | None, covers: bool,
           t_max: float | None = None, cond: str | None = None, heat_temp: float = HEAT_TEMP,
           summer: bool | None = None) -> dict[str, Any] | None:
    """Empfehlung für einen Raum heute – None, wenn es nichts zu empfehlen gibt."""
    local = datetime.fromtimestamp(now, tz)
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    day_end = day_start + 86400
    today = [h for h in hours or [] if h.get("ts") is not None and day_start <= h["ts"] < day_end and h.get("temp") is not None]
    rest = [h for h in today if h["ts"] + 3600 > now]
    if t_max is None and today:
        t_max = max(h["temp"] for h in today)
    if t_max is None:
        return None
    sun = sun_window(day_start, lat, lon, facing) if lat is not None and lon is not None and facing is not None else None
    sunny = (cond in SUN_COND) if cond else any(h.get("cond") in SUN_COND for h in today if 9 <= datetime.fromtimestamp(h["ts"], tz).hour <= 16)
    steps: list[dict[str, Any]] = []
    out: dict[str, Any] = {"mode": "", "t_max": round(t_max, 1), "heat": False, "steps": steps}
    if sun:
        out["sun_from"], out["sun_to"] = round(sun[0]), round(sun[1])

    hot = t_max >= heat_temp
    warm = summer is not False and (hot or (t_max >= WARM_DAY and t_in is not None and t_in >= WARM_ROOM))
    if warm:
        out["mode"] = "hot" if hot else "warm"
        ref = t_in if t_in is not None else 23.0
        cool = _blocks(rest, lambda h: h["temp"] <= ref - COOL_MARGIN and not h.get("rain"))
        morning = next(((a, b) for a, b in cool if datetime.fromtimestamp(a, tz).hour < 12), None)
        evening = next(((a, b) for a, b in cool if datetime.fromtimestamp(max(a, now), tz).hour >= 16), None)
        if morning and morning[1] > now:
            when = f"bis {_h(morning[1], tz)}" if morning[0] <= now + 600 else f"{_h(morning[0], tz)} bis {_h(morning[1], tz)}"
            steps.append({"icon": "mdi:window-open-variant", "t": f"{when} lüften", "kind": "vent", "from": round(morning[0]), "to": round(morning[1])})
        if sun and covers and sun[1] > now and sunny is not False:
            when = f"ab {_h(sun[0], tz)}" if sun[0] > now else f"bis {_h(sun[1], tz)}"
            steps.append({"icon": "mdi:blinds", "t": f"{when} Rollläden zu (Sonne aufs Fenster)", "kind": "shade", "from": round(sun[0]), "to": round(sun[1])})
            out["heat"] = True
            out["shade_from"], out["shade_to"] = round(sun[0] - 1800), round(sun[1])
        elif sun and sun[1] > now and sunny is not False:
            steps.append({"icon": "mdi:weather-sunny", "t": f"Sonne {_h(sun[0], tz)}–{_h(sun[1], tz)}: Vorhang zu", "kind": "sun"})
        if evening:
            steps.append({"icon": "mdi:window-open-variant", "t": f"ab {_h(max(evening[0], now), tz)} wieder auf, draußen kühler", "kind": "vent", "from": round(evening[0]), "to": round(evening[1])})
        if not cool and rest:
            steps.append({"icon": "mdi:window-closed-variant", "t": "Fenster zu lassen – draußen bleibt es wärmer", "kind": "closed"})
    elif t_max < WINTER_MAX or summer is False:
        out["mode"] = "winter"
        if sun and sun[1] > now and sunny:
            steps.append({"icon": "mdi:weather-sunny", "t": f"Sonne {_h(max(sun[0], now), tz)}–{_h(sun[1], tz)}: Rollläden offen lassen, wärmt mit", "kind": "gain",
                          "from": round(sun[0]), "to": round(sun[1])})
        day = [h for h in rest if 8 <= datetime.fromtimestamp(h["ts"], tz).hour <= 20 and not h.get("rain")]
        if day:
            best = max(day, key=lambda h: (round(h["temp"]), -(h.get("rh") or 0)))
            wet = rh_in is not None and rh_in >= 60
            txt = f"Lüften am besten um {_h(best['ts'], tz)} ({best['temp']:.0f} °C, wärmste trockene Stunde)"
            steps.append({"icon": "mdi:weather-windy-variant", "t": (f"feucht ({rh_in:.0f} %) – " if wet else "") + txt, "kind": "vent",
                          "from": round(best["ts"]), "to": round(best["ts"] + 3600)})
    else:
        out["mode"] = "mild"
        if rh_in is not None and rh_in >= 65:
            dry = [h for h in rest if not h.get("rain")]
            if dry:
                steps.append({"icon": "mdi:water-percent", "t": f"feucht ({rh_in:.0f} %) – ab {_h(max(dry[0]['ts'], now), tz)} stoßlüften", "kind": "vent"})
    if not steps:
        return None
    text = ", ".join(s["t"] for s in steps)
    out["text"] = text[0].upper() + text[1:]
    return out


def summary(rooms: dict[str, dict]) -> str | None:
    """Ein Satz für die Startseite: das Wichtigste aus allen Räumen (Hitzeschutz zuerst)."""
    hot = [r["name"] for r in rooms.values() if r.get("heat")]
    if hot:
        first = next(r for r in rooms.values() if r.get("heat"))
        shade = next((s for s in first["steps"] if s["kind"] == "shade"), None)
        names = ", ".join(hot[:3]) + (f" +{len(hot) - 3}" if len(hot) > 3 else "")
        return f"Hitzeschutz {names}: {shade['t']}" if shade else f"Hitzeschutz: {names}"
    gain = [r["name"] for r in rooms.values() if any(s["kind"] == "gain" for s in r.get("steps") or [])]
    if gain:
        r0 = next(r for r in rooms.values() if r["name"] == gain[0])
        s = next(s for s in r0["steps"] if s["kind"] == "gain")
        return f"{', '.join(gain[:3])}: {s['t']}"
    return None


def effect(days: list[dict]) -> str | None:
    """Wochenbericht: hat der Hitzeschutz gewirkt? Mittel aus Innen- und Außenhöchstwert an heißen Tagen."""
    hot = [d for d in days if d.get("heat") and d.get("in_max") is not None and d.get("out_max") is not None]
    if len(hot) < 1:
        return None
    by: dict[str, list[dict]] = {}
    for d in hot:
        by.setdefault(d["name"], []).append(d)
    parts = []
    for name, ds in sorted(by.items(), key=lambda x: -len(x[1])):
        diff = sum(d["out_max"] - d["in_max"] for d in ds) / len(ds)
        inn = max(d["in_max"] for d in ds)
        parts.append(f"{name} höchstens {inn:.0f} °C, im Schnitt {diff:.0f} °C kühler als draußen" if diff > 0
                     else f"{name} bis {inn:.0f} °C – so warm wie draußen")
    n = len({d["date"] for d in hot})
    return f"Hitzeschutz an {n} heißen Tag{'en' if n != 1 else ''}: " + "; ".join(parts[:3])
