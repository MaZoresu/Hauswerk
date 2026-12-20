"""Gemeinsame Helfer rund um Geräte und Statistiken – für alle Module an einer Stelle.

- Gerät einer Entität, alle Entitäten eines Geräts, Raum (Bereich) einer Entität bzw. ihres Geräts,
- Leistung in W (W, kW, mW) und Leistung am selben Gerät (Steckdose, Leistungs-Sensor),
- Batterie am selben Gerät (Ladestand in %),
- Langzeitstatistik aus dem Recorder (Tag, Stunde, Monat) samt Zeitpunkt einer Zeile.
Alle Helfer fangen fehlende Registries (Tests, Start) ab und geben dann None bzw. eine leere Liste zurück.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable, Iterable

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

BAD = ("unavailable", "unknown", None, "")


def seit(t0: float, now: float | None = None) -> str:
    """„seit kurzem“, „seit 5 Std.“, „seit 3 Tagen“ (ab 48 Std. in Tagen) – gemeinsam für Wartung, Funk-Wächter und Technik."""
    if now is None:
        import time  # noqa: PLC0415
        now = time.time()
    h = (now - t0) / 3600
    return f"seit {h / 24:.0f} Tagen" if h >= 48 else f"seit {h:.0f} Std." if h >= 1 else "seit kurzem"


def num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ Gerät und Raum
def device_of(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Geräte-ID einer Entität (oder None)."""
    if not entity_id:
        return None
    try:
        ent = er.async_get(hass).async_get(entity_id)
    except Exception:  # noqa: BLE001
        return None
    return getattr(ent, "device_id", None) if ent is not None else None


def device_entities(hass: HomeAssistant, device_id: str | None) -> list[str]:
    """Alle Entitäten eines Geräts."""
    if not device_id:
        return []
    try:
        return [e.entity_id for e in er.async_entries_for_device(er.async_get(hass), device_id)]
    except Exception:  # noqa: BLE001
        return []


def siblings(hass: HomeAssistant, entity_id: str | None) -> list[str]:
    """Die anderen Entitäten am selben Gerät."""
    return [e for e in device_entities(hass, device_of(hass, entity_id)) if e != entity_id]


def sibling(hass: HomeAssistant, entity_id: str | None, pred: Callable[[str, Any], bool]) -> str | None:
    """Erste Entität am selben Gerät, für die pred(entity_id, state) gilt."""
    for e in siblings(hass, entity_id):
        if pred(e, hass.states.get(e)):
            return e
    return None


def area_id_of(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Bereich der Entität, sonst ihres Geräts."""
    if not entity_id:
        return None
    try:
        ent = er.async_get(hass).async_get(entity_id)
        area_id = getattr(ent, "area_id", None) if ent is not None else None
        if not area_id and ent is not None and getattr(ent, "device_id", None):
            area_id = getattr(dr.async_get(hass).async_get(ent.device_id), "area_id", None)
        return area_id
    except Exception:  # noqa: BLE001
        return None


def area_name(hass: HomeAssistant, area_id: str | None, id_fallback: bool = True) -> str | None:
    """Name eines Bereichs; unbekannt: die ID selbst (oder None ohne Rückfall)."""
    if not area_id:
        return None
    try:
        area = ar.async_get(hass).async_get_area(area_id)
    except Exception:  # noqa: BLE001
        return None
    return getattr(area, "name", None) or (area_id if id_fallback else None)


def area_of(hass: HomeAssistant, entity_id: str | None, id_fallback: bool = True) -> str | None:
    """Name des Raums einer Entität (bzw. ihres Geräts)."""
    return area_name(hass, area_id_of(hass, entity_id), id_fallback)


# ------------------------------------------------------------------ Leistung und Batterie
def watts(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Leistung in W; kW und mW werden umgerechnet."""
    st = hass.states.get(entity_id) if entity_id else None
    if st is None or st.state in BAD:
        return None
    v = num(st.state)
    if v is None:
        return None
    unit = str(st.attributes.get("unit_of_measurement") or "W").lower()
    return v * 1000 if unit == "kw" else v / 1000 if unit == "mw" else v


def is_power(state: Any) -> bool:
    return state is not None and (state.attributes.get("device_class") == "power" or state.attributes.get("unit_of_measurement") in ("W", "kW"))


def device_power(hass: HomeAssistant, entity_id: str, own: str | None = None) -> float | None:
    """Leistung eines Geräts: eigener Sensor, Attribut der Steckdose oder Leistungs-Sensor am selben Gerät."""
    if own:
        return watts(hass, own)
    st = hass.states.get(entity_id)
    if st is not None:
        for a in ("current_power_w", "power", "current_consumption"):
            v = num(st.attributes.get(a))
            if v is not None:
                return v
    e = sibling(hass, entity_id, lambda eid, s: eid.startswith("sensor.") and is_power(s))
    return watts(hass, e) if e else None


def best_signal(hass: HomeAssistant, entity_ids) -> tuple[float, bool] | None:
    """Bester Funkwert eines Geräts (Wert, ob dBm): Homematic meldet zwei Richtungen (RSSI_DEVICE, RSSI_PEER) –
    über einen Access Point in der Nähe ist eine davon gut, die andere bleibt der direkte Empfang der Zentrale.
    Ausschlaggebend ist der bessere Wert. Werte ab 0 dBm sind ungültig."""
    best: tuple[float, bool] | None = None
    for e in entity_ids or []:
        st = hass.states.get(e)
        v = num(st.state) if st is not None else None
        if v is None:
            continue
        unit = str(st.attributes.get("unit_of_measurement") or "").lower()
        dbm = "db" in unit or v < 0
        if dbm and v >= 0:
            continue
        if best is None or (dbm == best[1] and v > best[0]):
            best = (v, dbm)
    return best


def battery_entity(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Batterie-Sensor in % am selben Gerät – der Ladestand von Battery Notes (Battery+) hat Vorrang."""
    ids = device_entities(hass, device_of(hass, entity_id))
    plus = next((e for e in ids if e.startswith("sensor.") and e.endswith("_battery_plus")), None)
    if plus:
        return plus
    for e in ids:
        s = hass.states.get(e)
        if e.startswith("sensor.") and s is not None and s.attributes.get("device_class") == "battery":
            return e
    return None


def battery(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Ladestand in % am selben Gerät (Battery Notes bevorzugt)."""
    e = battery_entity(hass, entity_id)
    st = hass.states.get(e) if e else None
    return num(st.state) if st is not None else None


# ------------------------------------------------------------------ Statistik
def to_dt(x: date | datetime) -> datetime:
    if isinstance(x, datetime):
        return x
    return dt_util.start_of_local_day(datetime.combine(x, datetime.min.time()))


async def async_stats(hass: HomeAssistant, ids: Iterable[str], start: date | datetime, end: date | datetime | None = None,
                      period: str = "day", types: Iterable[str] = ("mean",), units: dict | None = None) -> dict[str, list[dict]]:
    """Langzeitstatistik aus dem Recorder (im Hintergrund-Thread). Ohne IDs bzw. Recorder: {}."""
    ids = set(i for i in ids if i)
    if not ids:
        return {}
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import statistics_during_period  # noqa: PLC0415
    return await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, to_dt(start), to_dt(end) if end is not None else None, ids, period, units, set(types)) or {}


def row_time(row: dict) -> datetime | None:
    """Beginn einer Statistik-Zeile als Datum mit Uhrzeit (UTC) – der Recorder liefert Zeitstempel oder datetime."""
    t = row.get("start")
    if t is None:
        return None
    return dt_util.utc_from_timestamp(t) if isinstance(t, (int, float)) else t


def row_day(row: dict) -> str | None:
    """Ortsdatum einer Statistik-Zeile (JJJJ-MM-TT)."""
    t = row_time(row)
    return dt_util.as_local(t).date().isoformat() if t is not None else None
