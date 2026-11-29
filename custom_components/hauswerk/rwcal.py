"""Rollwerk › Kalibrierung: Fahrzeiten, Endlagen und Referenzfahrt der Rollladen-Aktoren.

Homematic IP (HmIP-BROLL, -FROLL, -DRBLI …) speichert im MASTER-Paramset des Rollladenkanals die Fahrzeiten
(REFERENCE_RUNNING_TIME_*), ob die Endlagen am Motorstrom erkannt werden (ENDPOSITION_AUTO_DETECT) und nach wie
vielen Fahrten der Aktor von selbst einmal ganz durchfährt (REFERENCE_RUN_COUNTER, 0 = nie). Gelesen und geschrieben
über „Homematic(IP) Local“ (get_paramset/put_paramset).

Unabhängig vom Hersteller misst Rollwerk selbst, wie lange eine Fahrt dauert (Zustand „öffnet“/„schließt“ bis zum Halt,
auf 100 % hochgerechnet), zählt Teilfahrten seit der letzten Endlage und kann einmal ganz zu und wieder zurück fahren
(Kalibrierfahrt) – von Hand oder automatisch.
"""
from __future__ import annotations

from typing import Any

HMIP_BASE = [0.1, 1, 5, 10, 60, 300, 600, 3600]   # Zeiteinheiten der HmIP-Paramsets (UNIT 0 … 7)
CAL_KEYS = ("REFERENCE_RUNNING_TIME_TOP_BOTTOM_VALUE", "REFERENCE_RUNNING_TIME_BOTTOM_TOP_VALUE")
REF_RUN_CHOICES = (0, 5, 10, 20, 50, 100)
MAX_RUNS = 30


def run_time(value: Any, unit: Any) -> float | None:
    """Fahrzeit in Sekunden aus Wert und Einheit eines HmIP-Paramsets."""
    try:
        v, u = float(value), int(unit or 0)
    except (TypeError, ValueError):
        return None
    if not 0 <= u < len(HMIP_BASE) or v <= 0:
        return None
    return round(v * HMIP_BASE[u], 1)


def parse_master(ms: dict | None) -> dict | None:
    """Kalibrierwerte aus dem MASTER-Paramset eines Rollladenkanals (None, wenn es kein Rollladenkanal ist)."""
    ms = ms or {}
    if not any(k in ms for k in CAL_KEYS):
        return None
    down = run_time(ms.get("REFERENCE_RUNNING_TIME_TOP_BOTTOM_VALUE"), ms.get("REFERENCE_RUNNING_TIME_TOP_BOTTOM_UNIT"))
    up = run_time(ms.get("REFERENCE_RUNNING_TIME_BOTTOM_TOP_VALUE"), ms.get("REFERENCE_RUNNING_TIME_BOTTOM_TOP_UNIT"))
    return {"down": down, "up": up, "auto": ms.get("ENDPOSITION_AUTO_DETECT"),
            "ref_runs": int(ms["REFERENCE_RUN_COUNTER"]) if ms.get("REFERENCE_RUN_COUNTER") is not None else None,
            "delay": ms.get("DELAY_COMPENSATION"), "raw": {k: ms.get(k) for k in ms if k.startswith(("REFERENCE_", "ENDPOSITION", "DELAY_COMP"))}}


def run_estimate(secs: float, pos_from: float | None, pos_to: float | None) -> tuple[str, float] | None:
    """Fahrt → (Richtung, auf 100 % hochgerechnete Fahrzeit). Nur ab 50 % Weg (kurze Fahrten verfälscht die Totzeit)."""
    if pos_from is None or pos_to is None or secs <= 0:
        return None
    d = pos_to - pos_from
    if abs(d) < 50 or secs > 600:
        return None
    return ("up" if d > 0 else "down"), round(secs * 100 / abs(d), 1)


def _median(v: list[float]) -> float | None:
    if not v:
        return None
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def run_stats(runs: list[list]) -> dict:
    """Gemessene Fahrzeiten je Richtung: jetzt (Median der letzten 5) und anfangs (Median der ersten 5, ab 10 Fahrten).
    slow: braucht jetzt mindestens 20 % und 3 s länger als anfangs (Gurt, Lager, Schwergängigkeit)."""
    out: dict[str, Any] = {}
    for d in ("down", "up"):
        v = [float(r[2]) for r in runs or [] if len(r) >= 3 and r[1] == d]
        now = _median(v[-5:])
        base = _median(v[:5]) if len(v) >= 10 else None
        out[d] = {"n": len(v), "now": None if now is None else round(now, 1), "base": None if base is None else round(base, 1),
                  "slow": bool(now and base and now >= base * 1.2 and now - base >= 3)}
    return out


def cal_due(now: float, info: dict, days: float, runs: int) -> str | None:
    """Kalibrieren fällig? Seit days Tagen keine Endlage erreicht bzw. nie kalibriert, oder runs Teilfahrten seit der Endlage."""
    full = float(info.get("full_at") or 0)
    if runs and int(info.get("partial") or 0) >= runs:
        return f"{int(info['partial'])} Teilfahrten seit der letzten Endlage"
    if days and now - max(full, float(info.get("cal_at") or 0)) >= days * 86400:
        return "seit über einer Woche keine Endlage" if days == 7 else f"seit {int(days)} Tagen keine Endlage"
    return None
