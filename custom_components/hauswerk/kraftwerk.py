"""Modul Kraftwerk: Energiefluss – Solar, Netz, Batterie, Hausverbrauch.

Kraftwerk speichert nur, welche Leistungs-Sensoren (W/kW) wofür stehen. Den Fluss rechnet das Panel
live aus den Zuständen in Home Assistant; Tageswerte (kWh) und Preise kommen aus dem Energie-Dashboard
von Home Assistant, damit nichts doppelt erfasst wird.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .appliance import Appliances
from .appliance_logic import TYPES as APPLIANCE_TYPES, to_watt
from .const import POWER_STORAGE_KEY
from .core import Haus
from .kw_control import KwControl
from .kw_watch import KwWatch
from .log import Protokoll, log_settings

_LOGGER = logging.getLogger(__name__)

KW_DEFAULTS: dict[str, Any] = {
    "kw_solar": [],              # Leistung der PV-Anlage(n), W oder kW
    "kw_grid": None,             # Netz: eine Leistung mit Vorzeichen (+ Bezug, − Einspeisung) …
    "kw_grid_export": None,      # … oder Bezug in kw_grid und Einspeisung getrennt hier
    "kw_grid_invert": False,     # Vorzeichen umdrehen (+ Einspeisung)
    "kw_battery": None,          # Batterie: Leistung mit Vorzeichen (+ Entladen, − Laden)
    "kw_battery_invert": False,
    "kw_battery_soc": None,      # Ladestand in %
    "kw_battery_energy": None,   # gespeicherte Energie (Wh/kWh), sonst Kapazität × Ladestand
    "kw_battery_kwh": None,      # Kapazität in kWh (nur ohne Energie-Sensor nötig)
    "kw_battery_min": 10,        # Reserve in %, die nicht entladen wird
    "kw_home": None,             # Hausverbrauch, falls gemessen (sonst errechnet)
    "kw_consumers": [],          # einzelne Verbraucher (Wärmepumpe, Wallbox …)
    "kw_names": {},              # eigene Namen der Verbraucher: {sensor: "Wärmepumpe"}
    "kw_invest": None,           # Anschaffungskosten der Solaranlage (€) fürs Sparschwein im Bericht
    "kw_bill_amount": None,      # Abschlag Strom (€ im Monat) – Hochrechnung bis zum Ende des Abrechnungsjahrs
    "kw_bill_start": 1,          # erster Monat des Abrechnungsjahrs (1–12)
    "kw_bill_base": None,        # Grundpreis (€ im Monat), falls nicht in den Preisen des Energie-Dashboards
    # Geräte mit Fertigerkennung: [{id, name, type, power, door?, status?, status_done?, notify[], notify_ha, important}]
    "kw_appliances": [],
    # Steuern: Überschuss nutzen – [{id, name, entity, mode run|start, on_w, off_w, delay, min_on, soc, from, to, latest?, power?, off?}]
    "kw_surplus": [],
    "kw_standby_on": False,      # Standby nachts aus
    "kw_standby_items": [],      # Steckdosen bzw. Schalter
    "kw_standby_off": "23:30",
    "kw_standby_back": "06:30",
    "kw_standby_max": 10,        # nur ausschalten, wenn höchstens so viele W fließen
    "kw_protect_on": False,      # Akku vor schlechter Solar-Prognose schützen
    "kw_fc_tomorrow": None,      # Solar-Prognose morgen (kWh) – leer = automatisch
    "kw_protect_kwh": 3.0,       # schlecht = weniger als … kWh
    "kw_protect_number": None,   # Entlade-Reserve des Speichers (number/input_number)
    "kw_protect_normal": 10,
    "kw_protect_high": 50,
    "kw_protect_at": "20:00",
}
KW_KEYS = frozenset(KW_DEFAULTS)


class Kraftwerk:
    """Hält die Einstellungen des Moduls Kraftwerk."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, POWER_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(KW_DEFAULTS)
        self.appliances = Appliances(hass, log, haus, lambda: list(self.settings.get("kw_appliances") or []), self.self_frac)
        haus.extra_status["appliances"] = self.appliances.status
        self.watch = KwWatch(hass, log, haus, lambda: self.settings)
        haus.extra_status["kw_watch"] = self.watch.status
        self.control = KwControl(hass, log, haus, lambda: self.settings)
        haus.extra_status["kw_control"] = self.control.status

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in KW_KEYS})
        await self.appliances.async_load()
        await self.control.async_load()

    async def async_start(self) -> None:
        self.appliances.async_setup()
        self.watch.async_setup()
        self.control.async_setup()

    async def async_stop(self) -> None:
        self.appliances.async_stop()
        self.watch.async_stop()
        self.control.async_stop()
        await self.appliances._store.async_save(self.appliances._data())

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 2)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings}

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in KW_KEYS}
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="kraftwerk", old=self.settings)
        self.settings.update(settings)
        self._save()
        if "kw_appliances" in changed:
            self.appliances.async_setup()

    def _watt(self, entity_id: str | None) -> float | None:
        st = self.hass.states.get(entity_id or "")
        return None if st is None else to_watt(st.state, st.attributes.get("unit_of_measurement"))

    def self_frac(self) -> float | None:
        """Anteil des Hausverbrauchs, der gerade nicht aus dem Netz kommt (Solar, Akku): 0–1, None = unbekannt."""
        p = self.settings
        grid = self._watt(p.get("kw_grid"))
        if grid is None:
            return None
        if p.get("kw_grid_invert"):
            grid = -grid
        export = self._watt(p.get("kw_grid_export")) if p.get("kw_grid_export") else None
        imp = max(0.0, grid)
        net = grid - (export or 0.0) if export is not None else grid
        home = self._watt(p.get("kw_home"))
        if home is None:
            solar = sum(w for w in (self._watt(e) for e in p.get("kw_solar") or []) if w is not None)
            batt = self._watt(p.get("kw_battery")) or 0.0
            if p.get("kw_battery_invert"):
                batt = -batt
            home = solar + net + batt
        if home <= 10:
            return None
        return max(0.0, min(1.0, 1 - imp / home))

    def entities(self) -> list[str]:
        """Alle gewählten Sensoren (für Diagnose)."""
        out: list[str] = []
        for key in KW_KEYS:
            value = self.settings.get(key)
            if isinstance(value, str) and ":" not in value:
                out.append(value)
            elif isinstance(value, list):
                out += [v for v in value if isinstance(v, str) and ":" not in v]
        out += [r["entity"] for r in self.settings.get("kw_surplus") or [] if r.get("entity")]
        for dev in self.settings.get("kw_appliances") or []:
            out += [dev[k] for k in ("power", "door", "status") if dev.get(k)]
        return out
