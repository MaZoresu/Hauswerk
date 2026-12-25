"""Regel-Logik von Lichtwerk (ohne Home-Assistant-Abhängigkeit, testbar).

Vorbild ist das Blueprint „Smart Light“ (Blackshome): Licht schaltet bei festen Auslösern ein und aus –
Sonnenhöhe (fallend an, steigend aus), Umgebungshelligkeit (unter/über einem Lux-Wert), Uhrzeit und
Entitätszustand; dazu Wochentage, Helligkeit, Übergang, Farbe, dynamisches Licht, Nachtlicht und Bypass.
Lichtwerk ergänzt Bewegung (wie „Sensor Light“), Anwesenheit/Urlaub aus Hauswerk und die Ursache je Licht.

Ein **Profil** entspricht einer Smart-Light-Automation. Wie dort zählt der *Wechsel*: ein Einschalt-Auslöser
schaltet ein, ein Ausschalt-Auslöser aus – dazwischen bleibt es so (z. B. an bei Sonnenuntergang, aus um 23 Uhr,
und um 5 Uhr nicht wieder an, obwohl es noch dunkel ist).
"""
from __future__ import annotations

from typing import Any, Callable

from .logic import parse_hm, sun_crossing

# Profil: (Standardwert, Art). Arten: bool, num, time, text, entity, list, choice
LW_PROFILE_SPEC: dict[str, tuple[Any, str]] = {
    "name": ("Standard", "text"),
    # Einschalten
    "on_sun": (True, "bool"),          # Sonne sinkt unter sun_on
    "sun_on": (-1.0, "num"),
    "on_lux": (False, "bool"),         # Helligkeit fällt unter lux_on
    "lux_on": (30, "num"),
    "on_time": (False, "bool"),        # Uhrzeit
    "time_on": ("17:00", "time"),
    "on_entity": (False, "bool"),      # Entität geht an (z. B. Fernseher)
    "entity": (None, "entity"),
    "on_covers": (False, "bool"),      # Rollläden im selben Bereich schließen (abends)
    # Ausschalten
    "off_sun": (True, "bool"),         # Sonne steigt über sun_off
    "sun_off": (1.0, "num"),
    "off_lux": (False, "bool"),        # Helligkeit steigt über lux_off
    "lux_off": (80, "num"),
    "off_time": (True, "bool"),        # spätestens um
    "time_off": ("23:00", "time"),
    "off_entity": (False, "bool"),     # Entität geht aus
    "lux_sensor": (None, "entity"),    # leer = Helligkeit aus Hauswerk › Wetter bzw. erster Lux-Sensor
    # Bewegung (optional, wie „Sensor Light“)
    "motion": ([], "list"),
    "motion_off": (3, "num"),          # Minuten ohne Bewegung bis aus
    "motion_dark": (True, "bool"),     # nur wenn dunkel (Sonne/Helligkeit wie oben)
    # Tage
    "days": ([0, 1, 2, 3, 4, 5, 6], "list"),
    "day_mode": ("all", "choice"),     # all | workday | free (Arbeitstage-Kalender aus Hauswerk)
    # Licht
    "brightness": (80, "num"),
    "transition_on": (1, "num"),
    "transition_off": (2, "num"),
    "color": ("keep", "choice"),       # keep | temp | rgb
    "kelvin": (2700, "num"),
    "rgb": ("#ffb464", "text"),
    # Szenen je Tageszeit: ab Uhrzeit eigene Helligkeit/Farbtemperatur (vor Dynamisch und fester Helligkeit)
    "scenes_on": (False, "bool"),
    "scenes": ([], "scenes"),          # [{"from": "06:00", "name": "Morgen", "brightness": 60, "kelvin": 4000}]
    # Dynamisch
    "dynamic": ("off", "choice"),      # off | sun | lux
    "dyn_min": (35, "num"),
    "dyn_max": (100, "num"),
    "dyn_warm": (2200, "num"),
    "dyn_cold": (4000, "num"),
    # Nachtlicht
    "night": (False, "bool"),
    "night_from": ("22:30", "time"),
    "night_to": ("06:00", "time"),
    "night_brightness": (10, "num"),
    "night_kelvin": (2200, "num"),
    "night_adjust": (True, "bool"),    # brennt das Licht beim Wechsel, wird übergeblendet
    # Von Hand / Bypass
    "manual_hold": ("next", "choice"),  # next (bis zum nächsten Wechsel) | hours
    "manual_hours": (2, "num"),
    "bypass": (None, "entity"),         # Schalter „Lichtwerk pausieren“
    "bypass_action": ("keep", "choice"),  # keep | on | off
    # Hauswerk
    "away": ("off", "choice"),          # off (niemand zu Hause → aus) | keep
    "simulate": (False, "bool"),        # Urlaub: Anwesenheit vortäuschen (Zeiten zufällig ±30 Min.)
    # Lichtrollen: für welche Leuchten das Profil einschaltet (leer = alle) und welche nachts angehen (leer = alle)
    "roles": ([], "list"),              # z. B. ["accent"] – Fernsehlicht nur Akzente
    "night_roles": ([], "list"),        # z. B. ["night", "accent"] – nachts nur Orientierungslicht
    # Wecklicht: vor der Weckzeit langsam von warm-dunkel zu hell-neutral (wie ein Sonnenaufgang)
    "wake": (False, "bool"),
    "wake_time": ("06:30", "time"),     # feste Weckzeit (an den erlaubten Tagen)
    "wake_entity": (None, "entity"),    # oder: nächster Wecker vom Handy (sensor.*_next_alarm, Zeitstempel)
    "wake_min": (20, "num"),            # so viele Minuten vorher beginnen
    "wake_hold": (30, "num"),           # nach der Weckzeit so lange an, dann aus
    "wake_brightness": (100, "num"),
    "wake_kelvin": (4000, "num"),       # Ziel-Weißton (Beginn 2000 K)
}
LW_PROFILE_DEFAULTS = {k: v for k, (v, _kind) in LW_PROFILE_SPEC.items()}


def _hm(m: float) -> str:
    m = int(round(m)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def _de(v: float) -> str:
    return (f"{v:.1f}" if v % 1 else f"{v:.0f}").replace(".", ",")


def day_allowed(prof: dict, weekday: int, free: bool | None) -> bool:
    """Gilt das Profil an diesem Tag? Wochentage und – falls gewählt – Arbeitstag/frei aus dem Kalender."""
    days = prof.get("days")
    if days is not None and int(weekday) not in [int(d) for d in days]:
        return False
    mode = prof.get("day_mode") or "all"
    if mode == "workday":
        return free is False or (free is None and weekday < 5)
    if mode == "free":
        return free is True or (free is None and weekday >= 5)
    return True


LW_ROLES = {"ceiling": "Decke", "task": "Arbeitslicht", "accent": "Akzent", "night": "Nachtlicht"}
_ROLE_WORDS = [
    ("night", ("nachtlicht", "orientierung", "night", "nacht")),
    ("ceiling", ("decke", "deckenl", "decken", "ceiling", "hauptlicht", "spots", "spot", "pendel")),
    ("task", ("schreibtisch", "lese", "arbeit", "werkbank", "küchenzeile", "unterbau", "spiegel", "desk", "task")),
    ("accent", ("led", "stripe", "streifen", "deko", "ambiente", "akzent", "stehlampe", "tischlampe", "lichterkette", "kerze",
                "regal", "vitrine", "sideboard", "tv", "fernseh", "accent", "hue play", "gradient")),
]


def guess_role(name: str) -> str | None:
    """Lichtrolle aus dem Namen erraten (Decke, Arbeitslicht, Akzent, Nachtlicht); None = unbekannt."""
    n = str(name or "").lower()
    for role, words in _ROLE_WORDS:
        if any(w in n for w in words):
            return role
    return None


def role_allowed(prof: dict, role: str | None, night: bool) -> tuple[bool, str | None]:
    """Schaltet das Profil diese Leuchte ein? Leuchten ohne Rolle schaltet es immer (wie bisher)."""
    roles = list(prof.get("night_roles") or []) if night and prof.get("night_roles") else list(prof.get("roles") or [])
    if not roles or role is None or role in roles:
        return True, None
    names = ", ".join(LW_ROLES.get(r, r) for r in roles)
    return False, f"{'nachts ' if night and prof.get('night_roles') else ''}nur {names}"


def wake_minute(prof: dict, alarm_min: float | None = None) -> float | None:
    """Weckzeit des Tages (Minuten): Wecker vom Handy, sonst die feste Zeit; None = kein Wecklicht."""
    if not prof.get("wake"):
        return None
    if prof.get("wake_entity"):
        return alarm_min
    try:
        return float(parse_hm(prof.get("wake_time") or "06:30"))
    except ValueError:
        return None


def day_events(prof: dict, elev: Callable[[float], float | None] | None, allowed: bool = True,
               shift: float = 0, wake: float | None = None) -> list[tuple[float, str, str]]:
    """Feste Auslöser eines Tages: [(Minute, "on"|"off", Grund)], zeitlich sortiert.

    Sonne: an, wenn sie abends unter sun_on sinkt; aus, wenn sie morgens über sun_off steigt.
    Uhrzeit: an um time_on, aus um time_off. An einem nicht erlaubten Tag gibt es nur Ausschalt-Auslöser.
    shift verschiebt alle Zeiten (Anwesenheitssimulation im Urlaub).
    """
    out: list[tuple[float, str, str]] = []
    if elev is not None:
        if prof.get("on_sun") and allowed:
            m = sun_crossing(elev, float(prof.get("sun_on", -1)), rising=False, lo=720, hi=1440)
            if m is not None:
                out.append((m, "on", f"Sonne unter {_de(float(prof.get('sun_on', -1)))}°"))
        if prof.get("off_sun"):
            m = sun_crossing(elev, float(prof.get("sun_off", 1)), rising=True, lo=0, hi=720)
            if m is not None:
                out.append((m, "off", f"Sonne über {_de(float(prof.get('sun_off', 1)))}°"))
    if prof.get("on_time") and allowed:
        try:
            out.append((float(parse_hm(prof.get("time_on") or "17:00")), "on", f"Uhrzeit {prof.get('time_on')}"))
        except ValueError:
            pass
    if prof.get("off_time"):
        try:
            out.append((float(parse_hm(prof.get("time_off") or "23:00")), "off", f"spätestens {prof.get('time_off')}"))
        except ValueError:
            pass
    if wake is not None and allowed:
        start = max(0.0, wake - float(prof.get("wake_min") or 20))
        out.append((start, "on", f"Wecklicht {_hm(wake)}"))
        out.append((min(1439.0, wake + float(prof.get("wake_hold") or 30)), "off", "Wecklicht vorbei"))
    if shift:
        out = [(min(1439.0, max(0.0, m + shift)), a, r) for m, a, r in out]
    return sorted(out, key=lambda e: (e[0], e[1] == "on"))  # gleiche Minute: erst aus, dann an


def latched_at(today: list[tuple[float, str, str]], yesterday: list[tuple[float, str, str]], minute: float
               ) -> tuple[bool, str | None, float | None]:
    """Stand der festen Auslöser zur Minute: letzter Wechsel heute davor, sonst der letzte von gestern.
    Rückgabe: (an?, Grund, Minute des Wechsels – negativ = gestern)."""
    last = [e for e in today if e[0] <= minute]
    if last:
        m, a, r = last[-1]
        return a == "on", r, m
    if yesterday:
        m, a, r = yesterday[-1]
        return a == "on", r, m - 1440
    return False, None, None


def day_plan(today: list[tuple[float, str, str]], yesterday: list[tuple[float, str, str]]) -> list[dict]:
    """Abschnitte, in denen das Licht laut festen Auslösern heute an ist: [{start, end, reason}]."""
    on, reason, _ = latched_at([], yesterday, 0)
    start = 0.0 if on else None
    segs: list[dict] = []
    for m, a, r in today:
        if a == "on" and start is None:
            start, reason = m, r
        elif a == "off" and start is not None:
            if m > start:
                segs.append({"start": round(start), "end": round(m), "reason": reason, "until": r})
            start = None
    if start is not None:
        segs.append({"start": round(start), "end": 1440, "reason": reason, "until": None})
    return segs


def in_window(minute: float, start: str | None, end: str | None) -> bool:
    """Liegt die Minute im Zeitraum (auch über Mitternacht)?"""
    try:
        a, b = parse_hm(start or ""), parse_hm(end or "")
    except ValueError:
        return False
    if a == b:
        return False
    return a <= minute < b if a < b else minute >= a or minute < b


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _min(v: str | None) -> int:
    try:
        h, m = str(v or "00:00").split(":")[:2]
        return int(h) * 60 + int(m)
    except ValueError:
        return 0


def active_scene(prof: dict, minute: float) -> dict | None:
    """Szene zur Uhrzeit: die letzte, deren Beginn erreicht ist – vor der ersten gilt die letzte vom Vortag."""
    if not prof.get("scenes_on"):
        return None
    scenes = sorted((x for x in prof.get("scenes") or [] if x and x.get("from")), key=lambda x: _min(x["from"]))
    if not scenes:
        return None
    cur = [x for x in scenes if _min(x["from"]) <= minute]
    return cur[-1] if cur else scenes[-1]


def light_params(prof: dict, minute: float, elev: float | None = None, lux: float | None = None,
                 wake: float | None = None) -> dict:
    """Helligkeit (%), Farbtemperatur (K) bzw. Farbe und Übergang für „an“ – Wecklicht, Nachtlicht, dynamisch oder fest."""
    color = prof.get("color") or "keep"
    if wake is not None:
        span = max(1.0, float(prof.get("wake_min") or 20))
        start, hold = wake - span, wake + float(prof.get("wake_hold") or 30)
        if start <= minute < hold:
            f = _clamp((minute - start) / span)
            top = float(prof.get("wake_brightness") or 100)
            k_end = float(prof.get("wake_kelvin") or 4000)
            return {"brightness": max(1, int(round(top * f ** 1.6))), "kelvin": int(round((2000 + (k_end - 2000) * f) / 50) * 50),
                    "night": False, "wake": True, "mode": f"Wecklicht {int(round(f * 100))} %" if f < 1 else "Wecklicht"}
    if prof.get("night") and in_window(minute, prof.get("night_from"), prof.get("night_to")):
        out = {"brightness": int(prof.get("night_brightness") or 10), "night": True, "mode": "Nachtlicht"}
        if color != "keep":
            out["kelvin"] = int(prof.get("night_kelvin") or 2200)
        return out
    sc = active_scene(prof, minute)
    if sc is not None:
        out = {"brightness": int(sc.get("brightness") or prof.get("brightness") or 80), "night": False,
               "mode": f"Szene „{sc.get('name') or sc['from']}“", "scene": sc.get("name") or sc["from"]}
        if sc.get("kelvin"):
            out["kelvin"] = int(sc["kelvin"])
        elif (prof.get("color") or "keep") == "temp":
            out["kelvin"] = int(prof.get("kelvin") or 2700)
        elif prof.get("color") == "rgb":
            out["rgb"] = hex_rgb(prof.get("rgb") or "#ffb464")
        return out
    dyn = prof.get("dynamic") or "off"
    if dyn != "off":
        if dyn == "sun" and elev is not None:
            f = _clamp((float(elev) + 6) / 36)            # −6° (Dämmerung) … 30°
            label = f"dynamisch nach Sonne ({_de(round(float(elev), 1))}°)"
        elif dyn == "lux" and lux is not None:
            f = _clamp(float(lux) / 200)                    # 0 … 200 lx
            label = f"dynamisch nach Helligkeit ({lux:.0f} lx)"
        else:
            f, label = None, None
        if f is not None:
            lo, hi = float(prof.get("dyn_min") or 35), float(prof.get("dyn_max") or 100)
            warm, cold = float(prof.get("dyn_warm") or 2200), float(prof.get("dyn_cold") or 4000)
            # hell draußen → kühler und (bei Sonne) heller; dunkel → warm und gedimmt
            out = {"brightness": int(round(lo + (hi - lo) * (f if dyn == "sun" else 1 - f))), "night": False, "mode": label}
            out["kelvin"] = int(round((warm + (cold - warm) * f) / 50) * 50)
            return out
    out = {"brightness": int(prof.get("brightness") or 80), "night": False, "mode": None}
    if color == "temp":
        out["kelvin"] = int(prof.get("kelvin") or 2700)
    elif color == "rgb":
        out["rgb"] = hex_rgb(prof.get("rgb") or "#ffb464")
    return out


def hex_rgb(value: str) -> list[int]:
    v = str(value or "").lstrip("#")
    if len(v) != 6:
        return [255, 180, 100]
    try:
        return [int(v[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return [255, 180, 100]


def decide(*, auto: bool = True, bypass_on: bool = False, bypass_action: str = "keep", manual: bool = False,
           away: bool = False, away_action: str = "off", simulating: bool = False,
           motion_on: bool = False, motion_reason: str | None = None,
           latched: bool = False, latched_reason: str | None = None) -> tuple[str | None, str]:
    """Die eine Vorrang-Logik von Lichtwerk: Soll „on“/„off“ oder None (nichts tun) und die Ursache.

    1. Profil an der Leuchte aus  2. Pause-Schalter (Bypass)  3. von Hand  4. niemand zu Hause (außer Urlaubs-Simulation)
    5. Bewegung  6. feste Auslöser des Profils (Sonne, Helligkeit, Uhrzeit, Entität, Rollläden)
    """
    if not auto:
        return None, "Profil aus – Lichtwerk schaltet nicht"
    if bypass_on:
        if bypass_action == "on":
            return "on", "Pause-Schalter an – Licht an"
        if bypass_action == "off":
            return "off", "Pause-Schalter an – Licht aus"
        return None, "Pause-Schalter an – Lichtwerk wartet"
    if manual:
        return None, "Von Hand geschaltet – Automatik wartet"
    if away and not simulating and away_action == "off":
        return "off", "Niemand zu Hause"
    if motion_on:
        return "on", motion_reason or "Bewegung"
    if latched:
        return "on", latched_reason or "Profil"
    return "off", latched_reason or "kein Auslöser aktiv"


def plan_offset(plan: list[dict], minute: float, action: str) -> float | None:
    """Wie viele Minuten vor dem Plan wurde von Hand geschaltet? „on“: nächster Einschalt-Beginn (höchstens 3 Std. später),
    „off“: Ende des laufenden Zeitraums (höchstens 3 Std. später, nicht Mitternacht). None = nicht vergleichbar."""
    for seg in plan or []:
        start, end = float(seg.get("start", 0)), float(seg.get("end", 0))
        if action == "on" and minute < start <= minute + 180:
            return round(start - minute)
        if action == "off" and start <= minute < end < 1440 and end - minute <= 180:
            return round(end - minute)
    return None


def manual_suggestions(events: list[dict], min_count: int = 3, min_minutes: float = 10) -> list[dict]:
    """Vorschläge aus „von Hand“-Schaltungen je Profil: oft früher an bzw. aus als geplant → Profil anpassen.
    events: {"p": Profil-ID, "a": "on"|"off", "d": Minuten vor dem Plan, "e": Leuchte}."""
    out = []
    for action in ("on", "off"):
        by: dict[str, list[dict]] = {}
        for ev in events:
            if ev.get("a") == action and ev.get("d") is not None:
                by.setdefault(ev.get("p") or "standard", []).append(ev)
        for pid, evs in by.items():
            if len(evs) < min_count:
                continue
            ds = sorted(float(e["d"]) for e in evs)
            med = ds[len(ds) // 2]
            if med < min_minutes:
                continue
            out.append({"profile": pid, "action": action, "count": len(evs), "minutes": int(round(med / 5) * 5) or 5,
                        "lights": sorted({e.get("e") for e in evs if e.get("e")})})
    return out
