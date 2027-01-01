"""Hausdienste – gehören zum Hauswerk-Kern und wirken über alle Module:

- Wartung: was im Haus fällig ist (eigene Aufgaben mit Intervall plus Batterien und Lebensdauer der Melder).
- Wochenbericht: eine Nachricht mit dem Wichtigsten der Woche aus allen Modulen.
"""
from __future__ import annotations

import asyncio
import re
import logging
import time
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from .tickets import Tickets, eligible as ticket_eligible
from . import geraet
from .const import (DOMAIN, MODULE_CLEAN, MODULE_PRINT, MODULE_GARDEN, MODULE_HEATING, MODULE_LIGHT, MODULE_POWER, MODULE_SECURITY, MODULE_NETWORK,
                    MODULE_SHUTTER, SERVICES_STORAGE_KEY)
from . import devmaint
from . import updates
from . import technik
from .core import Haus
from .log import Protokoll, log_settings

TECH_GROUPS = ("ent", "act", "int", "devoff", "host")  # gesammelt gemeldet (eine Nachricht je Gruppe)
DERIVED_QUIET_DAYS = 14  # nach dem Quittieren einer abgeleiteten Aufgabe (entlüftet …) so lange nicht neu anlegen

# Vorlagen für Wartungsaufgaben
# days = Intervall in Tagen (0 = ohne), months = nur in diesen Monaten fällig (Saison), use = nach Nutzung
# (runs: Durchläufe eines Geräts der Fertigerkennung, on: Betriebsstunden einer Entität, counter: Zählerstand),
# pro = Fachbetrieb (Termin vereinbaren), unit = beim Erledigen einen Zählerstand bzw. Messwert abfragen.
TASK_TEMPLATES = [
    {"name": "Rauchmelder testen", "icon": "mdi:smoke-detector-variant", "days": 365},
    {"name": "Heizkörper entlüften", "icon": "mdi:radiator", "days": 365, "months": [9, 10]},
    {"name": "Filter Dunstabzug reinigen", "icon": "mdi:stove", "days": 90},
    {"name": "Wasserfilter wechseln", "icon": "mdi:water-check-outline", "days": 180},
    {"name": "Lüftungsfilter wechseln", "icon": "mdi:air-filter", "days": 180, "use": {"kind": "on", "every": 2000}},
    {"name": "Waschmaschine reinigen (Kochwäsche, Flusensieb)", "icon": "mdi:washing-machine", "days": 90, "use": {"kind": "runs", "every": 30}},
    {"name": "Geschirrspüler: Sieb reinigen", "icon": "mdi:dishwasher", "days": 60, "use": {"kind": "runs", "every": 25}},
    {"name": "Trockner: Flusensieb und Wärmetauscher", "icon": "mdi:tumble-dryer", "days": 60, "use": {"kind": "runs", "every": 10}},
    {"name": "Dachrinne reinigen", "icon": "mdi:home-roof", "days": 0, "months": [11]},
    {"name": "Heizungswartung (Therme)", "icon": "mdi:water-boiler", "days": 365, "pro": True, "unit": "bar"},
    {"name": "Schornsteinfeger", "icon": "mdi:home-roof", "days": 365, "pro": True},
    {"name": "Kühlschrank abtauen und reinigen", "icon": "mdi:fridge-outline", "days": 180},
    {"name": "Kaffeevollautomat entkalken", "icon": "mdi:coffee-maker-outline", "days": 60},
    {"name": "Gartenwasser abstellen (Frost)", "icon": "mdi:water-off-outline", "days": 0, "months": [10, 11]},
    {"name": "Gartenwasser und Bewässerung in Betrieb nehmen", "icon": "mdi:sprinkler-variant", "days": 0, "months": [4]},
    {"name": "Mähroboter einwintern (reinigen, laden, einlagern)", "icon": "mdi:robot-mower-outline", "days": 0, "months": [11]},
    {"name": "Mähroboter: Messer wechseln", "icon": "mdi:saw-blade", "days": 0, "use": {"kind": "counter", "every": 300}},
    {"name": "Regentonne entleeren", "icon": "mdi:barrel-outline", "days": 0, "months": [11]},
    {"name": "Klimagerät / Ventilator reinigen", "icon": "mdi:fan", "days": 0, "months": [5]},
    {"name": "Fenster und Türen ölen", "icon": "mdi:door", "days": 0, "months": [10]},
    {"name": "Feuerlöscher prüfen lassen", "icon": "mdi:fire-extinguisher", "days": 730, "pro": True},
    {"name": "Wasserzähler ablesen", "icon": "mdi:water-pump", "days": 365, "months": [12], "unit": "m³"},
    {"name": "Gaszähler ablesen", "icon": "mdi:meter-gas-outline", "days": 365, "months": [12], "unit": "m³"},
    {"name": "Stromzähler ablesen", "icon": "mdi:meter-electric-outline", "days": 365, "months": [12], "unit": "kWh"},
    {"name": "Anlagendruck Heizung prüfen", "icon": "mdi:gauge", "days": 90, "months": [9, 10, 11, 12, 1, 2, 3], "unit": "bar"},
    # Gartenjahr – mit Wetterbezug (wx): wann es gerade gut passt
    {"name": "Rasen düngen (Frühjahr)", "icon": "mdi:grass", "days": 0, "months": [3, 4], "gts": 200, "wx": "before_rain", "group": "garten"},
    {"name": "Rasen düngen (Sommer)", "icon": "mdi:grass", "days": 0, "months": [6], "wx": "before_rain", "group": "garten"},
    {"name": "Rasen düngen (Herbst, kaliumbetont)", "icon": "mdi:grass", "days": 0, "months": [9], "wx": "before_rain", "group": "garten"},
    {"name": "Vertikutieren", "icon": "mdi:rake", "days": 0, "months": [4, 5], "wx": "dry_mild", "group": "garten"},
    {"name": "Rasen nachsäen", "icon": "mdi:seed-outline", "days": 0, "months": [4, 5, 9], "wx": "mild_moist", "group": "garten"},
    {"name": "Obstbäume schneiden", "icon": "mdi:tree-outline", "days": 0, "months": [2, 3], "wx": "dry_nofrost", "group": "garten"},
    {"name": "Rosen schneiden (zur Forsythienblüte)", "icon": "mdi:flower-outline", "days": 0, "months": [3, 4], "wx": "nofrost", "group": "garten"},
    {"name": "Hecke schneiden (Formschnitt)", "icon": "mdi:hedge", "days": 0, "months": [6], "wx": "dry_mild", "group": "garten"},
    {"name": "Kübelpflanzen ins Winterquartier", "icon": "mdi:flower-pollen-outline", "days": 0, "months": [10, 11], "wx": "frost_soon", "group": "garten"},
    {"name": "Kübelpflanzen rausstellen (nach den Eisheiligen)", "icon": "mdi:flower-outline", "days": 0, "months": [5], "wx": "nofrost", "group": "garten"},
    {"name": "Laub rechen", "icon": "mdi:leaf", "days": 0, "months": [11], "wx": "dry", "group": "garten"},
    {"name": "Beete mulchen und Stauden zurückschneiden", "icon": "mdi:sprout-outline", "days": 0, "months": [3], "wx": "dry_nofrost", "group": "garten"},
]
USE_UNITS = {"runs": "Durchläufe", "on": "Std."}
WARRANTY_DAYS = 30            # so lange vor Ende der Garantie erinnern
BOOK_LEAD = 42                # Fachbetrieb: so viele Tage vor Fälligkeit „Termin vereinbaren“
PHOTO_KEEP = 40
TASKS_TTL = 5.0               # Sekunden: Aufgabenliste so lange wiederverwenden (Status, Minute, Entitäten rufen sie oft kurz nacheinander ab)

_LOGGER = logging.getLogger(__name__)

AI_INSTRUCTIONS = """Du schreibst den Wochenbericht eines Smart Homes („Hauswerk“) für die Bewohner – als Text einer Push-Nachricht.
Regeln:
- Deutsch, Du-Form, freundlich und sachlich. Höchstens 5 kurze Sätze, höchstens 600 Zeichen. Keine Begrüßung, keine Überschrift, kein Markdown, keine Aufzählungszeichen.
- Nutze ausschließlich die Fakten unten. Erfinde keine Zahlen, Räume oder Geräte und rechne nichts Neues aus – Vergleiche nur, wenn sie in den Fakten stehen.
- Zuerst das Auffälligste der Woche (Abweichung zur Vorwoche, Warnung, Fehler, Fälliges), dann Zusammenhänge zwischen den Bereichen, wenn die Fakten sie hergeben (z. B. viel gelüftet und mehr geheizt).
- Zum Schluss genau ein konkreter, umsetzbarer Tipp – nur wenn die Fakten einen hergeben.
- War nichts besonders, sag das in einem Satz.
- Höchstens 3 dezente Emojis.

Fakten der letzten 7 Tage:
"""

HD_DEFAULTS: dict[str, Any] = {
    "hd_tasks": [],               # [{id, name, icon, days, last, months, use, person, pro, …}]
    "hd_calendar": None,          # Kalender, in den Termine beim Fachbetrieb eingetragen werden (calendar.…)
    "hd_bat_auto": True,          # Batteriewechsel selbst erkennen und in Battery Notes eintragen (nur nach „Batterie schwach“)
    "hd_ent_ha": True,            # dazu eigene Automationen, Skripte und Dashboards (wie „Watchman“): fehlende Entitäten und Aktionen
    "hd_ent_watch": True,         # in Hauswerk eingetragene Entitäten, die nicht verfügbar sind → Aufgabe + Nachricht
    "hd_int_watch": True,         # Integrationen, die nicht starten bzw. neu angemeldet werden müssen, und offene Reparaturen
    "hd_off_watch": True,         # Geräte, deren Entitäten alle seit hd_off_hours nicht verfügbar sind
    "hd_off_hours": 6,
    "hd_host": True,              # Rechner von Home Assistant: Speicher, Datenbank, Arbeitsspeicher, Temperatur
    "hd_dev": True,               # Home Assistant nach Wartung in Geräten durchsuchen (Saugroboter, Mäher, Filter, Batterien …)
    "hd_dev_pct": 10,             # fällig ab so viel % Rest
    "hd_dev_hours": 10,           # fällig ab so vielen Stunden Rest
    "hd_dev_ignore": [],          # ausgeblendete Funde (auto:dev:…, auto:bat:…)
    "hd_mi_every": {},            # Wartung aus den Modulen: eigenes Intervall je Aufgabe {auto:mi:<id>: Tage}
    "hd_weekly": True,
    "hd_weekly_day": 6,           # 0 = Montag … 6 = Sonntag
    "hd_weekly_time": "18:00",
    "hd_yearly": True,            # Jahresrückblick am 1. Januar (10 Uhr) für das vergangene Jahr
    "hd_health_ignore": [],       # Geräte-Gesundheit: Geräte, die nicht bewertet werden (Geräte-IDs)
    "hd_updates": True,           # Update-Übersicht (Wartung, Glocke, Wochenbericht, Nachricht)
    "hd_updates_backup": True,    # vor dem Installieren ein Backup anlegen, wo das Update es anbietet
    "hd_updates_time": "18:00",   # Nachricht „Updates warten“ einmal am Tag ab dieser Uhrzeit (nur bei neuen Versionen)
    "hd_ai": False,               # Wochenbericht mit KI formulieren (Home Assistant „AI Task“)
    "hd_ai_entity": None,         # ai_task.… (leer = erste gefundene)
    "hd_brief": False,            # Morgen-Briefing senden
    "hd_brief_time": "06:30",
    "hd_brief_time_we": None,     # Samstag/Sonntag (leer = wie werktags)
    "hd_brief_blocks": ["warn", "weather", "cal", "heat", "energy", "waste", "garden", "clean", "tech"],
    "hd_brief_vacation": True,    # im Urlaub pausieren
    "hd_brief_quiet": False,      # Morgen-Briefing nur, wenn es etwas gibt (Warnung oder zu tun)
    "hd_eve": False,              # Abend-Rückblick senden
    "hd_eve_time": "21:00",
    "hd_eve_blocks": ["open", "tomorrow", "e_energy", "e_heat", "done"],
    "hd_eve_quiet": False,        # Abend-Rückblick nur, wenn etwas offen ist oder morgen etwas ansteht
}
HD_KEYS = set(HD_DEFAULTS)



# Wartung aus den Modulen mit festem Intervall (Tage; im Panel je Aufgabe änderbar). „on“ = fester Tag im Jahr (MM-TT).
MOD_INTERVALS: tuple[dict[str, Any], ...] = (
    {"id": "boiler", "mod": "heizwerk", "name": "Therme: Jahreswartung", "icon": "mdi:water-boiler", "days": 365, "note": "Fachbetrieb – Brenner, Abgas, Ausdehnungsgefäß"},
    {"id": "smoke", "mod": "wachwerk", "name": "Rauchmelder prüfen", "icon": "mdi:smoke-detector-variant", "days": 365, "note": "Prüftaste, Raucheintritt frei, Batterie (DIN 14676)"},
    {"id": "restore", "mod": "netzwerk", "name": "Backup zurückspielen testen", "icon": "mdi:backup-restore", "days": 365, "note": "eine Datei aus dem Backup holen – geht es wirklich?"},
    {"id": "irrig", "mod": "beetwerk", "name": "Bewässerung winterfest machen", "icon": "mdi:snowflake-alert", "days": 365, "on": "10-15", "note": "Leitungen entleeren, Ventile frostfrei"},
    {"id": "ams", "mod": "druckwerk", "name": "AMS: Trockenmittel wechseln", "icon": "mdi:water-percent", "days": 90, "note": "bzw. trocknen"},
)
# Haushaltsgeräte aus Kraftwerk › Geräte – am Namen erkannt
APPLIANCE_CARE: tuple[tuple[str, str, str, int], ...] = (
    (r"wasch", "Trommelreinigung (Hygienewäsche, 60–90 °C)", "mdi:washing-machine", 30),
    (r"geschirr|spül", "Filter reinigen", "mdi:dishwasher", 30),
    (r"trockner", "Flusensieb und Kondensator reinigen", "mdi:tumble-dryer", 30),
)
MI_FIRST_DAYS = 30  # neu erkannte Aufgabe ohne Datum: zuerst nach 30 Tagen fällig (oder gleich „Erledigt“ antippen)

class Dienste:
    """Wartung, Wochenbericht und Jahresrückblick."""

    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self._store: Store = Store(hass, 1, SERVICES_STORAGE_KEY)
        self.settings: dict[str, Any] = {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in HD_DEFAULTS.items()}
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._ctx = Context()
        self._listeners: set = set()
        self._tasks_memo: tuple[float, list] | None = None
        self._derived_prev: set[str] = set()
        self._photo_store: Store = Store(hass, 1, f"{SERVICES_STORAGE_KEY}_fotos")
        self._photos: dict[str, str] = {}
        self._snap: str = ""
        self._devcands: list[dict] = []
        self._devscan_at: float = 0
        haus.extra_status["dienste"] = self.status

    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.settings.update({k: v for k, v in (stored.get("settings") or {}).items() if k in HD_KEYS})
        self._persist = stored.get("persist") or {}
        self._persist.pop("last_mode", None)  # Rest der früheren Hausmodi
        self._photos = ((await self._photo_store.async_load()) or {}).get("photos") or {}

    async def async_start(self) -> None:
        self._scan_devices(force=True)
        self.haus.action_handlers["hd_done"] = lambda d, by: self.async_task_done(str(d.get("id")), by=by)
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        # Battery Notes meldet selbst, wenn der Ladestand deutlich steigt (neue Batterie)
        self._unsubs.append(self.hass.bus.async_listen("battery_notes_battery_increased", self._on_bat_increased))

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self._data())
        await self._photo_store.async_save({"photos": self._photos})

    def _save(self) -> None:
        self._tasks_memo = None
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"settings": self.settings, "persist": self._persist}

    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in HD_KEYS}
        if "hd_tasks" in settings:
            settings["hd_tasks"] = [{**t, "id": t.get("id") or uuid.uuid4().hex[:8]} for t in settings["hd_tasks"]]
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, module="haus", old=self.settings)
        if "hd_tasks" in settings:
            old = {t.get("id"): t for t in self.settings.get("hd_tasks") or []}
            for t in settings["hd_tasks"]:
                o = old.get(t["id"])
                if t.get("use") and (o is None or (o.get("use") or {}) != t["use"]):
                    self._reset_use(t)  # neue bzw. geänderte Nutzung zählt ab jetzt
        self.settings.update(settings)
        self._save()
        self._check_tasks()
        self._changed()
        if "hd_health_ignore" in settings:
            self._health_memo = None
        if {"hd_dev", "hd_dev_ignore"} & set(settings):
            self._scan_devices(force=True)
        if "hd_host" in settings:
            self.hass.async_create_task(self._async_host_scan(force=True))
        if {"hd_ent_ha", "hd_ent_watch"} & set(settings):
            self.hass.async_create_task(self._async_ha_scan(force=True))
        if "hd_tasks" in settings or "hd_calendar" in settings:
            self.hass.async_create_task(self._async_export_appts())

    def _mod(self, key: str):
        return (self.hass.data.get(DOMAIN) or {}).get(key)

    @perf.timed("dienste.minute")
    async def _async_bat_forecast(self) -> None:
        """Batterie-Prognose: Tagesmittel der letzten 120 Tage je Batterie-Sensor (Langzeitstatistik), 2× am Tag neu."""
        now = dt_util.utcnow().timestamp()
        if now - getattr(self, "_bat_fc_at", 0) < 12 * 3600:
            return
        self._bat_fc_at = now
        ids = {st.entity_id for st in self.hass.states.async_all("sensor")
               if st.attributes.get("device_class") == "battery" and st.attributes.get("unit_of_measurement") == "%"}
        if not ids:
            return
        try:
            stats = await geraet.async_stats(self.hass, ids, dt_util.utcnow() - timedelta(days=120))
        except Exception:  # noqa: BLE001
            return
        from .logic import battery_forecast  # noqa: PLC0415
        low = float(self.haus.settings.get("battery_low") or 20)
        out = {}
        for eid, rows in (stats or {}).items():
            pts = []
            for r in rows or []:
                if r.get("mean") is not None:
                    pts.append((geraet.row_time(r).timestamp() / 86400, float(r["mean"])))
            days = battery_forecast(pts, low, now / 86400)
            if days is not None:
                out[eid] = days
        self._bat_fc = out
        self._health_memo = None
        self._changed()

    async def _async_tick(self, _now=None) -> None:
        self.haus.status_dirty("dienste")  # Status im Panel beim nächsten Abruf neu berechnen
        self.hass.async_create_task(self._async_bat_forecast())
        self._scan_devices()
        self._track_use()
        self._derive()
        self._check_tasks()
        snap = repr([(t["id"], t.get("left"), t.get("due")) for t in self.tasks()])
        if snap != self._snap:
            self._snap = snap
            self._changed()
        await self._async_bat_watch()
        await self._async_weekly()
        await self._async_brief()
        await self._async_eve()
        self._autos_scan()
        await self._async_ha_scan()
        await self._async_host_scan()
        await self._async_yearly()
        self._check_updates()

    # ------------------------------------------------------------ Updates
    def updates(self) -> dict[str, Any] | None:
        if self.settings.get("hd_updates") is False:
            return None
        try:
            up = updates.collect(self.hass)
        except Exception:  # noqa: BLE001 - die Übersicht darf den Status nicht stören
            _LOGGER.debug("Update-Übersicht nicht berechenbar", exc_info=True)
            return None
        if up is not None and up.get("items"):
            try:  # vor dem Installieren: wie alt ist das letzte Backup?
                from . import nas  # noqa: PLC0415
                b = nas.backup_info(self.hass) or {}
                up["backup"] = {"last": b.get("last"), "failed": bool(b.get("failed")), "missing": b.get("missing") or []}
            except Exception:  # noqa: BLE001
                pass
        return up

    def _check_updates(self) -> None:
        """Einmal am Tag ab der Uhrzeit: Nachricht, wenn neue Versionen warten (dieselben nicht noch einmal)."""
        up = self.updates()
        items = (up or {}).get("items") or []
        last = self._persist.get("upd_key")
        if not items:
            if last:
                self.haus.clear(f"updates:{last}")
                self._persist.pop("upd_key", None)
                self._save()
            return
        now = dt_util.now()
        hh, mm = (int(x) for x in str(self.settings.get("hd_updates_time") or "18:00").split(":")[:2])
        if (now.hour, now.minute) < (hh, mm):
            return
        key = updates.fingerprint(items)
        if key == last:
            return
        if last:
            self.haus.clear(f"updates:{last}")
        self._persist["upd_key"] = key
        self._save()
        n = len(items)
        prio = [i for i in items if i["prio"]]
        self.haus.notify(f"updates:{key}", "updates", f"{n} {'Update wartet' if n == 1 else 'Updates warten'}",
                         updates.summary_line(items) + (f" · wichtig: {', '.join(i['name'] for i in prio[:2])}" if prio else ""),
                         actions=[{"title": "Ansehen", "uri": "/hauswerk/wartung"}, {"title": "Gesehen", "do": "ack"}])

    async def async_update(self, entity_id: str, action: str, by: str | None = None) -> dict[str, Any]:
        """Update installieren (auf Wunsch mit Backup), überspringen oder übersprungenes zurückholen."""
        st = self.hass.states.get(entity_id)
        if st is None or not entity_id.startswith("update."):
            raise ValueError("Update nicht gefunden")
        a = st.attributes
        name = updates._name(entity_id, st)
        if action == "install":
            feat = int(a.get("supported_features") or 0)
            if not feat & updates.F_INSTALL:
                raise ValueError("Dieses Update lässt sich nur in Home Assistant bzw. am Gerät installieren")
            data: dict[str, Any] = {"entity_id": entity_id}
            backup = bool(feat & updates.F_BACKUP) and self.settings.get("hd_updates_backup") is not False
            if backup:
                data["backup"] = True
            await self.hass.services.async_call("update", "install", data, blocking=False, context=self._ctx)
            self.log.add("command", f"Update gestartet: {name}",
                         f"{a.get('installed_version')} → {a.get('latest_version')}{' · mit Backup' if backup else ''}" + (f" · {by}" if by else ""), module="haus")
            return {"backup": backup}
        if action == "skip":
            await self.hass.services.async_call("update", "skip", {"entity_id": entity_id}, blocking=True, context=self._ctx)
            self.log.add("settings", f"Update übersprungen: {name}", f"{a.get('latest_version')}" + (f" · {by}" if by else ""), module="haus")
        elif action == "clear":
            await self.hass.services.async_call("update", "clear_skipped", {"entity_id": entity_id}, blocking=True, context=self._ctx)
            self.log.add("settings", f"Update wieder anzeigen: {name}", by or "", module="haus")
        return {}

    # ------------------------------------------------------------ Wartung
    def subscribe(self, cb) -> Any:
        """Für die Entitäten (Aufgabenliste, Kalender): bei Änderungen benachrichtigen."""
        self._listeners.add(cb)
        return lambda: self._listeners.discard(cb)

    def _changed(self) -> None:
        self.haus.push_status("dienste")  # Wartung im Panel sofort nachziehen
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Wartung: Listener fehlgeschlagen", exc_info=True)

    @staticmethod
    def _win(t: dict) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """Fester Zeitraum je Jahr (win_from/win_to als „MM-TT“), z. B. 15.03.–30.04. – None, wenn keiner gesetzt ist."""
        try:
            a = [int(x) for x in str(t.get("win_from") or "").split("-")]
            b = [int(x) for x in str(t.get("win_to") or "").split("-")]
            if len(a) != 2 or len(b) != 2:
                return None
            date(2024, a[0], a[1]), date(2024, b[0], b[1])  # gültig (2024: auch 29.02.)
            return (a[0], a[1]), (b[0], b[1])
        except (TypeError, ValueError):
            return None

    @classmethod
    def _has_season(cls, t: dict) -> bool:
        return bool(t.get("months")) or cls._win(t) is not None

    @classmethod
    def _season(cls, t: dict, today: date) -> tuple[date, date] | None:
        """Saison-Fenster (Beginn, Ende) – das aktuelle bzw. das nächste. None = keine Saison.
        Fester Zeitraum (von–bis) hat Vorrang vor den Monaten."""
        last = date.fromisoformat(t["last"]) if t.get("last") else None
        win = cls._win(t)
        if win is not None:
            def mk(y: int, md: tuple[int, int]) -> date:
                try:
                    return date(y, md[0], md[1])
                except ValueError:  # 29.02. in einem Nicht-Schaltjahr
                    return date(y, md[0], md[1] - 1)
            cands = []
            for year in (today.year - 1, today.year, today.year + 1):
                start = mk(year, win[0])
                end = mk(year + (1 if win[1] < win[0] else 0), win[1])
                cands.append((start, end))
            for start, end in cands:
                if end < today or (last and start <= last <= end):
                    continue
                return start, end
            return None
        months = sorted({int(m) for m in t.get("months") or [] if 1 <= int(m) <= 12})
        if not months:
            return None
        # zusammenhängende Monate (auch über den Jahreswechsel) zu Fenstern zusammenfassen
        runs: list[list[int]] = []
        for m in months:
            if runs and m == runs[-1][-1] + 1:
                runs[-1].append(m)
            else:
                runs.append([m])
        if len(runs) > 1 and runs[0][0] == 1 and runs[-1][-1] == 12:
            runs[-1] += runs.pop(0)
        cands = []
        for year in (today.year - 1, today.year, today.year + 1):
            for r in runs:
                start = date(year, r[0], 1)
                ey = year + (1 if r[-1] < r[0] else 0)
                end = (date(ey + (r[-1] == 12), (r[-1] % 12) + 1, 1)) - timedelta(days=1)
                cands.append((start, end))
        for start, end in sorted(cands):
            if end < today:
                continue
            if last and start <= last <= end:
                continue  # in diesem Fenster schon erledigt
            return start, end
        return None

    def _use(self, t: dict) -> dict | None:
        """Nutzung seit dem letzten Erledigen: {used, every, unit, rate}."""
        use = t.get("use") or {}
        kind, src, every = use.get("kind"), use.get("src"), float(use.get("every") or 0)
        if kind not in ("runs", "on", "counter") or not src or every <= 0:
            return None
        u = (self._persist.get("use") or {}).get(t.get("id")) or {}
        used = None
        unit = USE_UNITS.get(kind)
        if kind == "runs":
            used = float(u.get("n") or 0)
        elif kind == "on":
            used = round(float(u.get("min") or 0) / 60, 1)
        else:
            st = self.hass.states.get(src)
            try:
                val = float(st.state) if st is not None else None
            except (TypeError, ValueError):
                val = None
            unit = (st.attributes.get("unit_of_measurement") if st is not None else None) or ""
            if val is not None and u.get("base") is not None:
                used = round(max(0.0, val - float(u["base"])), 1)
        if used is None:
            return {"used": None, "every": every, "unit": unit}
        since = u.get("since")
        days = (dt_util.utcnow() - dt_util.parse_datetime(since)).total_seconds() / 86400 if since else 0
        rate = used / days if days >= 1 and used > 0 else None
        return {"used": used, "every": every, "unit": unit, "rate": rate}

    def _wx(self, kind: str | None) -> dict | None:
        """Passt das Wetter für eine Gartenarbeit gerade? Aus der Stunden-Vorhersage (72 Std.): {ok, text}."""
        if not kind:
            return None
        hours = getattr(self.haus, "hourly", None) or []
        now = dt_util.utcnow().timestamp()
        nxt = [h for h in hours if now - 3600 <= (h.get("ts") or 0) <= now + 72 * 3600]
        if not nxt:
            return None
        def win(a, b):
            return [h for h in nxt if now + a * 3600 <= h["ts"] <= now + b * 3600]
        temps = [h["temp"] for h in nxt if h.get("temp") is not None]
        tmin = min(temps) if temps else None
        tmax24 = max((h["temp"] for h in win(0, 24) if h.get("temp") is not None), default=None)
        rain_now = any(h.get("rain") for h in win(-1, 3))
        rain_12 = any(h.get("rain") for h in win(0, 12))
        rain_48 = next((h for h in win(3, 48) if h.get("rain")), None)
        de = lambda v: f"{v:.0f}".replace("-", "−")  # noqa: E731
        when = lambda h: dt_util.as_local(dt_util.utc_from_timestamp(h["ts"])).strftime("%a %H Uhr").replace("Mon", "Mo").replace("Tue", "Di").replace("Wed", "Mi").replace("Thu", "Do").replace("Fri", "Fr").replace("Sat", "Sa").replace("Sun", "So")  # noqa: E731
        frost = tmin is not None and tmin <= 0
        if kind == "before_rain":
            if rain_now:
                return {"ok": False, "text": "Jetzt regnet es – danach düngen, wenn wieder Regen angesagt ist"}
            if rain_48:
                return {"ok": True, "text": f"Gute Zeit: Regen ab {when(rain_48)} wäscht den Dünger ein"}
            return {"ok": None, "text": "Am besten vor Regen – keiner in Sicht (sonst danach wässern)"}
        if kind in ("dry_mild", "dry"):
            if rain_12:
                return {"ok": False, "text": "Regen in den nächsten 12 Std. – lieber an einem trockenen Tag"}
            if kind == "dry_mild" and tmax24 is not None and tmax24 < 10:
                return {"ok": False, "text": f"Noch zu kühl (höchstens {de(tmax24)} °C) – ab etwa 10 °C"}
            return {"ok": True, "text": "Gute Zeit: trocken" + (" und mild" if kind == "dry_mild" else "")}
        if kind == "mild_moist":
            if tmax24 is not None and tmax24 < 10:
                return {"ok": False, "text": f"Noch zu kühl (höchstens {de(tmax24)} °C) – Samen keimen ab etwa 10 °C"}
            return {"ok": True, "text": "Gute Zeit: mild" + (f", Regen ab {when(rain_48)} hält feucht" if rain_48 else " – danach feucht halten")}
        if kind in ("nofrost", "dry_nofrost"):
            if frost:
                return {"ok": False, "text": f"Frost erwartet (bis {de(tmin)} °C) – noch warten"}
            if kind == "dry_nofrost" and rain_12:
                return {"ok": False, "text": "Regen in den nächsten 12 Std. – lieber an einem trockenen Tag"}
            return {"ok": True, "text": "Gute Zeit: kein Frost in Sicht" + (" und trocken" if kind == "dry_nofrost" else "")}
        if kind == "frost_soon":
            if frost:
                first = next(h for h in nxt if h.get("temp") is not None and h["temp"] <= 0)
                return {"ok": True, "urgent": True, "text": f"Jetzt erledigen: Frost ab {when(first)} (bis {de(tmin)} °C)"}
            return {"ok": None, "text": "Noch kein Frost in Sicht – vor dem ersten Frost erledigen"}
        return None

    def _due(self, t: dict, today: date) -> tuple[date | None, int | None]:
        """Fällig am, Tage bis dahin (negativ = überfällig) – nach Intervall, Saison und Nutzung (das Früheste)."""
        cands: list[date] = []
        days = int(t.get("days") or 0)
        last = date.fromisoformat(t["last"]) if t.get("last") else None
        season = self._season(t, today)
        # Grünlandtemperatursumme (Beetwerk): fällig, sobald die Summe dieses Jahr die Grenze erreicht – bzw. voraussichtlich
        if t.get("gts") and not (last and last.year == today.year):
            bw = self._mod(MODULE_GARDEN)
            when = bw.gts_when(float(t["gts"])) if bw is not None and hasattr(bw, "gts_when") else None
            if when and (when[0] or when[1]):
                due = date.fromisoformat(when[0] or when[1])
                return due, (due - today).days
        if self._has_season(t):
            if season is None:
                return None, None
            win = season
            if days and last:
                nxt = last + timedelta(days=days)
                while win and nxt > win[1]:  # Intervall noch nicht um – nächstes Saisonfenster
                    win = self._season({**t, "last": win[1].isoformat()}, win[1] + timedelta(days=1))
                if win:
                    cands.append(max(win[0], nxt))
            else:
                cands.append(win[0])
        elif days:
            cands.append(last + timedelta(days=days) if last else today)
        if t.get("once"):
            cands.append(date.fromisoformat(t["due_on"]) if t.get("due_on") else today)
        use = self._use(t)
        if use and use.get("used") is not None:
            left = use["every"] - use["used"]
            if left <= 0:
                cands.append(today)
            elif use.get("rate"):
                cands.append(today + timedelta(days=max(1, int(left / use["rate"] + 0.999))))
        if not cands:
            return None, None
        due = min(cands)
        return due, (due - today).days

    def health(self) -> dict[str, Any]:
        """Geräte-Gesundheit über alle Geräte in Home Assistant: Batterien, Funk, nicht erreichbare Geräte (alle 5 Min. neu)."""
        now = dt_util.utcnow().timestamp()
        memo = getattr(self, "_health_memo", None)
        if memo and now - memo[0] < 300:
            return memo[1]
        reg, dreg = er.async_get(self.hass), dr.async_get(self.hass)
        bat_low = float(self.haus.settings.get("battery_low") or 20)
        devs: dict[str, dict[str, Any]] = {}
        skip: set[str] = set()
        for st in self.hass.states.async_all():
            ent = reg.async_get(st.entity_id)
            if ent is None or not ent.device_id:
                continue
            if ent.platform == "mobile_app":
                skip.add(ent.device_id)
                continue
            d = devs.get(ent.device_id)
            if d is None:
                dev = dreg.async_get(ent.device_id)
                if dev is None or dev.disabled_by or dev.entry_type is not None:
                    continue
                area = dev.area_id
                d = devs[ent.device_id] = {"id": ent.device_id, "name": dev.name_by_user or dev.name or st.name, "area": area,
                                           "bat": None, "low": False, "rssi": None, "n": 0, "bad": 0, "since": None,
                                           "bat_eid": None, "type": None, "qty": None}
            d["n"] += 1
            if st.state in ("unavailable",):
                d["bad"] += 1
                t = st.last_changed.timestamp()
                d["since"] = min(d["since"] or t, t)
                continue
            dc = st.attributes.get("device_class")
            if st.domain == "sensor" and st.entity_id.endswith("_battery_type") and st.state not in ("unknown", ""):
                d["type"] = str(st.state)  # Battery Notes: „AA“, „CR2032“ …
                q = st.attributes.get("battery_quantity")
                try:
                    d["qty"] = int(q) if q is not None else d["qty"]
                except (TypeError, ValueError):
                    pass
            if dc == "battery":
                if st.domain == "sensor":
                    try:
                        v = float(st.state)
                        plus = st.entity_id.endswith("_battery_plus")  # Ladestand von Battery Notes hat Vorrang
                        if plus or not d.get("bnp_eid"):
                            d["bat"] = v
                            if st.attributes.get("unit_of_measurement") == "%":
                                d["bat_eid"] = st.entity_id
                        if plus:
                            d["bnp_eid"] = st.entity_id
                            d["bnp"] = v
                    except ValueError:
                        pass
                elif st.domain == "binary_sensor" and st.state == "on" and st.entity_id.endswith("_battery_plus_low"):
                    d["low"] = True  # „Batterie schwach“ allein von Battery Notes
            elif dc == "signal_strength" and str(st.attributes.get("unit_of_measurement") or "").lower() == "dbm":
                try:
                    v = float(st.state)
                    if v < 0:  # bester Wert beider Richtungen zählt (Homematic: RSSI_DEVICE/RSSI_PEER, z. B. über einen Access Point)
                        d["rssi"] = v if d["rssi"] is None else max(d["rssi"], v)
                except ValueError:
                    pass
        areas = {a.id: a.name for a in ar.async_get(self.hass).async_list_areas()}
        ign = set(self.settings.get("hd_health_ignore") or [])
        hidden = [{"id": d["id"], "name": d["name"], "area": areas.get(d["area"], d["area"]) if d["area"] else None} for k, d in devs.items() if k in ign and k not in skip]
        items = [d for k, d in devs.items() if k not in skip and k not in ign]
        for d in items:
            d["area"] = areas.get(d["area"]) if d["area"] else None
        offline = sorted((d for d in items if d["n"] and d["bad"] == d["n"] and now - (d["since"] or now) >= 3600), key=lambda d: d["since"] or now)
        bats = sorted((d for d in items if d["bat"] is not None or d["low"]), key=lambda d: (d["bat"] if d["bat"] is not None else 0))
        weak = sorted((d for d in items if d["rssi"] is not None and d["rssi"] <= -85 and d not in offline), key=lambda d: d["rssi"])
        fc = getattr(self, "_bat_fc", {}) or {}
        for d in items:
            d["days"] = fc.get(d["bat_eid"]) if d["bat_eid"] else None
            if d["type"]:  # „2× AAA“ als Typ – Menge steckt manchmal im Text
                m = re.match(r"^\s*(\d+)\s*[x×]\s*(.+)$", d["type"])
                if m:
                    d["qty"], d["type"] = d["qty"] or int(m.group(1)), m.group(2).strip()
        pick = lambda d: {k: d[k] for k in ("id", "name", "area", "bat", "low", "rssi", "since", "days", "type", "qty")}  # noqa: E731
        for d in items:  # schwach: Battery Notes „fast leer“ oder dessen Ladestand bis zur Grenze
            d["low"] = bool(d["low"] or (d.get("bnp") is not None and d["bnp"] <= bat_low))
        is_low = lambda d: d["low"]  # noqa: E731
        soon = sorted((d for d in items if not is_low(d) and d["days"] is not None and d["days"] <= 60 and d not in offline), key=lambda d: d["days"])
        # Einkaufsliste: was gerade schwach ist oder in 60 Tagen fällig wird – und was insgesamt verbaut ist
        def tally(ds):
            c: dict[str, int] = {}
            for d in ds:
                if d["type"]:
                    c[d["type"]] = c.get(d["type"], 0) + (d["qty"] or 1)
            return sorted(([k, v] for k, v in c.items()), key=lambda x: (-x[1], x[0]))
        need = [d for d in items if is_low(d) or d in soon]
        # Funk je Raum: schwächster und mittlerer Wert, wie viele schwach
        radio: dict[str, dict[str, Any]] = {}
        for d in items:
            if d["rssi"] is None:
                continue
            r = radio.setdefault(d["area"] or "Ohne Raum", {"area": d["area"] or "Ohne Raum", "n": 0, "sum": 0.0, "min": 0.0, "weak": 0, "devs": []})
            r["n"] += 1
            r["sum"] += d["rssi"]
            r["min"] = min(r["min"], d["rssi"])
            r["weak"] += d["rssi"] <= -85
            r["devs"].append({"id": d["id"], "name": d["name"], "rssi": d["rssi"]})
        radio_l = sorted(({"area": r["area"], "n": r["n"], "avg": round(r["sum"] / r["n"]), "min": round(r["min"]), "weak": r["weak"],
                           "devs": sorted(r["devs"], key=lambda x: x["rssi"])[:12]} for r in radio.values()), key=lambda r: r["avg"])
        out = {"offline": [pick(d) for d in offline][:40], "low": [pick(d) for d in bats if is_low(d)],
               "batteries": [pick(d) for d in bats][:80], "weak": [pick(d) for d in weak][:40], "devices": len(items), "bat_low": bat_low,
               "soon": [pick(d) for d in soon][:20], "buy": tally(need), "installed": tally(items),
               "untyped": len([d for d in need if not d["type"]]), "radio": radio_l,
               "hidden": sorted(hidden, key=lambda d: d["name"] or "")}
        self._health_memo = (now, out)
        return out

    def tasks(self) -> list[dict[str, Any]]:
        """Eigene Aufgaben plus automatisch erkannte – kurz zwischengespeichert (bei jeder Änderung verworfen)."""
        memo = self._tasks_memo
        now = time.monotonic()
        if memo is not None and now - memo[0] < TASKS_TTL:
            return list(memo[1])
        with perf.timer("dienste.aufgaben"):
            out = self._tasks()
        self._tasks_memo = (now, out)
        return list(out)

    def _tasks(self) -> list[dict[str, Any]]:
        """Eigene Aufgaben plus automatisch erkannte (Batterie, Melder, Mäher, aus Meldungen, Garantie)."""
        today = dt_util.now().date()
        out = []
        snoozes = self._persist.get("snooze") or {}
        for t in self.settings.get("hd_tasks") or []:
            due, left = self._due(t, today)
            snooze = snoozes.get(t.get("id"))
            if snooze and due is not None and snooze > due.isoformat():
                due = date.fromisoformat(snooze)
                left = (due - today).days
            rec = {**t, "auto": False, "due": due.isoformat() if due else None, "left": left,
                   "snoozed": bool(snooze and snooze > today.isoformat())}
            if t.get("use"):
                rec["usage"] = self._use(t)
            if self._has_season(t):
                win = self._season(t, today)
                rec["season"] = [win[0].isoformat(), win[1].isoformat()] if win else None
            if t.get("gts"):
                bw = self._mod(MODULE_GARDEN)
                g = bw.gts() if bw is not None and hasattr(bw, "gts") else {}
                when = bw.gts_when(float(t["gts"])) if g.get("value") is not None else None
                rec["gts_info"] = {"limit": t["gts"], "value": g.get("value"), "reached": when[0] if when else None, "forecast": when[1] if when else None}
            appt = t.get("appt")
            if appt and appt[:10] >= today.isoformat():
                rec["appt_next"] = appt
            if t.get("pro") and left is not None and 0 < left <= int(t.get("lead") or BOOK_LEAD) and not rec.get("appt_next"):
                rec["book"] = True
            if t.get("wx") and left is not None and left <= 30:
                wx = self._wx(t["wx"])
                if wx:
                    rec["wx_hint"] = wx
                    # Frost kommt: Kübelpflanzen & Co. sofort fällig, auch wenn die Saison noch nicht begonnen hat
                    if wx.get("urgent") and left > 0:
                        rec["left"], rec["due"] = 0, today.isoformat()
            if t.get("person"):
                st = self.hass.states.get(t["person"])
                rec["person_name"] = getattr(st, "name", None) if st is not None else None
            out.append(rec)
        # aus den Geräten: Verschleiß, Verbrauchsmaterial, Batterien (je Gerät)
        dev_items, covered = self._dev_items() if self.settings.get("hd_dev", True) else ([], set())
        out += dev_items
        # Vergebene Entitäten, die nicht verfügbar sind (z. B. die Wetter-Entität) – sonst fehlt still eine Anzeige oder Regel
        ign = set(self.settings.get("hd_dev_ignore") or [])  # „Ausblenden“ gilt für alle automatischen Funde
        try:
            out += [x for x in self._ent_items(dt_util.utcnow().timestamp()) if x.get("id") not in ign]
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Wartung: vergebene Entitäten", exc_info=True)
        # Technik: Integrationen, Reparaturen, Geräte offline, Rechner von Home Assistant
        try:
            out += [x for x in self._tech_items(dt_util.utcnow().timestamp()) if x.get("id") not in ign]
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Wartung: Technik", exc_info=True)
        blades_dev = any(t.get("group") == "blades" for t in dev_items)
        # Batterien: je Gerät genau ein Eintrag. Vorrang hat die Geräte-Suche (Battery Notes, mit „Batterie ersetzt“);
        # ein Gerät, das dort ausgeblendet ist oder Battery Notes kennt, kommt nicht über einen anderen Weg zurück.
        bat_devs, bat_hidden = self._bat_devices(dev_items)
        ids = getattr(self.hass.states, "async_entity_ids", None)
        for eid in sorted(ids("binary_sensor")) if ids else []:
            st = self.hass.states.get(eid)
            if st is None or st.state != "on" or eid in covered:
                continue
            dc = st.attributes.get("device_class")
            name = getattr(st, "name", eid) or eid
            if dc == "battery":
                dev = geraet.device_of(self.hass, eid)
                if dev and (dev in bat_devs or dev in bat_hidden):
                    continue
                out.append({"id": f"auto:{eid}", "name": f"Batterie wechseln: {name.replace(' Batterie', '').replace(' battery', '')}",
                            "icon": "mdi:battery-alert-variant-outline", "auto": True, "left": 0, "entity": eid})
            elif eid.endswith(("_is_life_end", "_life_end", "_end_of_life")):
                out.append({"id": f"auto:{eid}", "name": f"Melder tauschen (Lebensdauer erreicht): {name}", "icon": "mdi:smoke-detector-alert",
                            "auto": True, "left": 0, "entity": eid})
        bw = self._mod(MODULE_GARDEN)
        if bw is not None:
            try:
                ent = bw.entities()
                st = self.hass.states.get(ent.get("blades_days") or "")
                lim = float(bw.settings.get("bw_blades_days") or 0)
                if st is not None and lim and float(st.state) >= lim and not blades_dev:
                    out.append({"id": "auto:blades", "name": "Mähroboter: Messer wechseln", "icon": "mdi:saw-blade", "auto": True, "left": 0})
            except (TypeError, ValueError):
                pass
            # Verschleiß aus Beetwerk (Messer stumpf, Akku altert, Draht/WLAN, Feuchte)
            try:
                icons = {"blades": "mdi:saw-blade", "battery": "mdi:battery-heart-variant", "wire": "mdi:vector-polyline", "wlan": "mdi:wifi-strength-1-alert", "humid": "mdi:water-alert-outline"}
                for k, txt in (bw.wear(bw.entities()) or {}).items():
                    if txt and not (k == "blades" and (blades_dev or any(x["id"] == "auto:blades" for x in out))):
                        out.append({"id": f"auto:bw_{k}", "name": f"Mähroboter: {txt.split(' – ')[-1] if ' – ' in txt else txt}", "note": txt,
                                    "icon": icons.get(k, "mdi:robot-mower-outline"), "auto": True, "left": 0, "room": "Garten"})
            except Exception:  # noqa: BLE001 - Beetwerk ohne Mäher
                pass
        # 3D-Drucker (Druckwerk): Wartung nach Druckstunden – fällig bzw. bald (Tage aus den Druckstunden der letzten 30 Tage geschätzt)
        out += self._print_items()
        # Wartung aus den Modulen mit festem Intervall (Therme, Rauchmelder, Backup-Test, Bewässerung, AMS, Haushaltsgeräte)
        try:
            out += self._mi_items(today)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Wartung: Module", exc_info=True)
        # Batterien unter der Grenze (Heizwerk: Thermostate, Fensterkontakte, Raumsensoren) – mit Raum
        ctl = self._mod(MODULE_HEATING)
        if ctl is not None:
            seen = {t.get("entity") for t in out}
            for room_id, room in (getattr(ctl, "rooms", None) or {}).items():
                try:
                    low = ctl._battery_low(room_id)
                except Exception:  # noqa: BLE001
                    low = []
                for b in low:
                    if b["id"] in seen or b["id"] in covered or b.get("device_id") in bat_devs or b.get("device_id") in bat_hidden:
                        continue
                    seen.add(b["id"])
                    out.append({"id": f"auto:{b['id']}", "name": f"Batterie wechseln: {b['name']}", "note": f"noch {round(b['level'])} %",
                                "icon": "mdi:battery-alert-variant-outline", "auto": True, "left": 0, "entity": b["id"], "room": room.get("name")})
        # aus Meldungen abgeleitet (z. B. Heizkörper blieb kalt → entlüften) – bis quittiert
        for key, d in (self._persist.get("derived") or {}).items():
            out.append({"id": f"auto:{key}", "name": d["name"], "icon": d.get("icon") or "mdi:wrench-outline", "auto": True, "left": 0,
                        "room": d.get("room"), "note": d.get("note"), "derived": True, "mod": d.get("mod"), "from": d.get("from") or []})
        # Garantie endet bald
        for t in self.settings.get("hd_tasks") or []:
            w = t.get("warranty")
            if w:
                try:
                    left = (date.fromisoformat(w) - today).days
                except ValueError:
                    continue
                if 0 <= left <= WARRANTY_DAYS:
                    out.append({"id": f"auto:warranty:{t.get('id')}", "name": f"Garantie endet: {t.get('device') or t.get('name')}",
                                "icon": "mdi:shield-alert-outline", "auto": True, "left": 0, "room": t.get("room"),
                                "note": f"am {date.fromisoformat(w).strftime('%d.%m.%Y')} – Mängel jetzt noch melden"})
        # quittierte automatische Aufgaben 3 Tage ausblenden (z. B. Batterie gerade gewechselt, Wert noch nicht neu gemeldet);
        # Garantie-Hinweise bleiben nach dem Quittieren weg
        acks = self._persist.get("acks") or {}
        out = [t for t in out if not (t.get("auto") and acks.get(t["id"])
                                      and (t["id"].startswith("auto:warranty:") or acks[t["id"]] > (today - timedelta(days=3)).isoformat()))]
        # Quelle (Modul) je Aufgabe – im Modul steht ein Verweis „Wartung fällig ›“, gezählt wird nur unter Wartung
        for t in out:
            if not t.get("mod"):
                tid = str(t.get("id") or "")
                t["mod"] = ("druckwerk" if tid.startswith("auto:dw:") else "beetwerk" if tid.startswith(("auto:blades", "auto:bw_"))
                            else "rollwerk" if tid.startswith("auto:rw:") else "heizwerk" if tid.startswith("auto:bleed:") else None)
        # „Später“ bei automatischen Aufgaben: bis dahin unter „Demnächst“ statt fällig
        snoozes = self._persist.get("snooze") or {}
        for t in out:
            s = snoozes.get(t["id"]) if t.get("auto") else None
            if s and s > today.isoformat() and (t.get("left") or 0) <= 0:
                t["left"] = (date.fromisoformat(s) - today).days
                t["snoozed"] = True
        # Tickets: Störungen bekommen ein Ticket (Status, Verlauf, Wiederholung); „wartet“ stellt den Fund zurück
        try:
            self._ticket_sync(out)
        except Exception:  # noqa: BLE001 - Tickets dürfen die Wartungsliste nicht stören
            _LOGGER.debug("Wartung: Tickets", exc_info=True)
        return sorted(out, key=lambda t: (t["left"] is None, t["left"] if t["left"] is not None else 0, t["name"]))

    # ---- Tickets
    @property
    def _tk(self) -> Tickets:
        tk = getattr(self, "_tk_obj", None)
        if tk is None or tk.persist is not self._persist:
            tk = self._tk_obj = Tickets(self._persist)
        return tk

    def _ticket_int_names(self) -> None:
        """Tickets „Integration gestört“ mit dem Namen der Integration – auch ältere und solche, die nicht mehr gemeldet werden
        (vorher stand dort der Eintragstitel, z. B. eine E-Mail-Adresse)."""
        for t in self._tk.items:
            key = t.get("key") or ""
            if not key.startswith("auto:int:"):
                continue
            try:
                entry = self.hass.config_entries.async_get_entry(key[len("auto:int:"):])
            except Exception:  # noqa: BLE001
                entry = None
            if entry is None:
                if "@" in (t.get("title") or ""):
                    t["title"] = "Integration gestört"
                continue
            name = technik.integration_name(self.hass, entry.domain)
            title = f"Integration gestört: {technik.entry_label(name, entry.title)}"
            if t.get("title") != title:
                t["title"] = title[:120]

    def _ticket_sync(self, out: list[dict[str, Any]]) -> None:
        now = dt_util.utcnow()
        before = [(t["id"], t.get("status"), t.get("updated")) for t in self._tk.items]
        new, reopened = self._tk.sync(out, now)
        self._ticket_int_names()
        ev = getattr(self, "_tk_events", None)
        if not isinstance(ev, dict):
            ev = self._tk_events = {"new": [], "reopened": []}
        ev["new"] += [t["id"] for t in new]
        ev["reopened"] += [t["id"] for t in reopened]
        by_key = {t["key"]: t for t in self._tk.items if t.get("key") and t.get("status") != "done"}
        for t in out:
            tk = by_key.get(t["id"])
            if tk is None:
                continue
            t["ticket"], t["ticket_status"] = tk["id"], tk["status"]
            if tk["status"] == "wait" and (t.get("left") is None or t["left"] <= 0):
                t["left"], t["ticket_wait"] = 1, True
        for t in self._tk.items:  # erledigt oder zurückgestellt: Nachricht weg (Handy, Glocke)
            if t.get("status") != "open":
                self.haus.clear(f"ticket:{t['id']}")
        if before != [(t["id"], t.get("status"), t.get("updated")) for t in self._tk.items]:
            self._store.async_delay_save(self._data, 5)

    def _ticket_notify(self) -> None:
        """Neue und wieder geöffnete Tickets melden (Benachrichtigungen › Wartung) – je Ticket eine Nachricht,
        viele auf einmal (z. B. nach einem Neustart) als eine."""
        ev = getattr(self, "_tk_events", None) or {}
        new = [t for t in (self._tk.get(i) for i in ev.get("new") or []) if t and t.get("status") == "open"]
        again = [t for t in (self._tk.get(i) for i in ev.get("reopened") or []) if t and t.get("status") == "open"]
        self._tk_events = {"new": [], "reopened": []}
        acts = [{"title": "Ansehen", "uri": "/hauswerk/wartung"}]
        if len(new) > 3:
            self.haus.notify("ticket:batch", "maint", f"{len(new)} neue Tickets", ", ".join(t["title"] for t in new[:6]) + (" …" if len(new) > 6 else ""), actions=acts)
        else:
            for t in new:
                self.haus.notify(f"ticket:{t['id']}", "maint", "Neues Ticket", " · ".join(x for x in (t["title"], t.get("room")) if x), actions=acts)
        for t in again:
            self.haus.notify(f"ticket:{t['id']}", "maint", "Ticket wieder offen",
                             f"{t['title']} – {int(t.get('reopens') or 0) + 1}. Mal" + (" · Fachmann fragen?" if int(t.get("reopens") or 0) >= 2 else ""), actions=acts)

    def _person_name(self, pid: str | None) -> str | None:
        st = self.hass.states.get(pid) if pid else None
        return (st.attributes.get("friendly_name") if st is not None else None) or pid

    async def async_ticket_save(self, data: dict[str, Any], by: str | None = None) -> dict[str, Any]:
        """Ticket von Hand anlegen (ohne ``id``) oder ändern: Status, zuständige Person, Titel/Raum (nur eigene)."""
        now = dt_util.utcnow()
        tid = data.get("id")
        if not tid:
            title = str(data.get("title") or "").strip()
            if not title:
                return {"ok": False, "error": "Titel fehlt"}
            mel = str(data.get("mel") or "").strip() or None
            if mel:  # aus einer Meldung (Startseite „Als Ticket“): nicht doppelt anlegen
                old = next((x for x in self._tk.items if x.get("mel") == mel and x.get("status") != "done"), None)
                if old is not None:
                    return {"ok": True, "id": old["id"], "existing": True}
            t = self._tk.create(now, title, room=data.get("room"), by=by, note=(data.get("note") or "").strip() or None,
                                person=data.get("person") or None)
            if mel:
                t["mel"], t["mod"] = mel, str(data.get("mod") or "")[:20] or None
                t["sub"] = str(data.get("text") or "")[:200]
                t["source"] = "mel"
            self.log.add("settings", f"Ticket angelegt: {title}", by or "", module="haus")
        else:
            t = self._tk.get(tid)
            if t is None:
                return {"ok": False, "error": "Ticket nicht gefunden"}
            if t.get("source") == "manual":
                for k in ("title", "room"):
                    if data.get(k) is not None and str(data[k]).strip():
                        t[k] = str(data[k]).strip()[:120]
            if "person" in data and (data.get("person") or None) != t.get("person"):
                t["person"] = data.get("person") or None
                self._tk._note(t, now, f"zuständig: {self._person_name(t['person']) or 'niemand'}", by=by, kind="person")
            st = data.get("status")
            if st and self._tk.set_status(t, st, now, by=by, text=(data.get("text") or None)):
                self.log.add("settings", f"Ticket {t['title']}: {st}", by or "", module="haus")
                key = t.get("key")
                if st == "done" and key:  # Fund quittieren: 3 Tage Ruhe; besteht er danach noch, öffnet das Ticket wieder
                    self._persist.setdefault("acks", {})[key] = dt_util.now().date().isoformat()
                    self.haus.clear(f"maint:{key}")
                    if key.startswith("auto:"):
                        self._persist.get("derived", {}).pop(key[5:], None)
                if st == "done" and t.get("mel"):  # in der Wartung bestätigt: Meldung erledigt (kommt wieder, wenn das Problem bleibt)
                    self.haus.clear(t["mel"])
                if st != "open":
                    self.haus.clear(f"ticket:{t['id']}")
        self._save()
        self._changed()
        return {"ok": True, "id": t["id"]}

    async def async_ticket_note(self, tid: str, text: str, cost: float | None = None, by: str | None = None) -> dict[str, Any]:
        t = self._tk.get(tid)
        if t is None:
            return {"ok": False, "error": "Ticket nicht gefunden"}
        text = (text or "").strip()[:500]
        if not text and not cost:
            return {"ok": False, "error": "Notiz fehlt"}
        self._tk._note(t, dt_util.utcnow(), text or "Kosten", by=by, kind="note", cost=round(float(cost), 2) if cost else None)
        if cost:
            self._hist(t["title"], t.get("icon"), by, what="Ticket", cost=round(float(cost), 2))
        self._save()
        self._changed()
        return {"ok": True}

    async def async_ticket_delete(self, tid: str, by: str | None = None) -> dict[str, Any]:
        t = self._tk.get(tid)
        if t is None:
            return {"ok": False, "error": "Ticket nicht gefunden"}
        self._tk.items.remove(t)
        self.haus.clear(f"ticket:{tid}")
        self.log.add("settings", f"Ticket gelöscht: {t['title']}", by or "", module="haus")
        self._save()
        self._changed()
        return {"ok": True}

    def _hist(self, name: str, icon: str | None, by: str | None, what: str = "erledigt", **extra) -> None:
        h = self._persist.setdefault("history", [])
        h.insert(0, {"name": name, "icon": icon, "at": dt_util.utcnow().isoformat(), "by": by or "", "what": what,
                     **{k: v for k, v in extra.items() if v is not None}})
        del h[200:]

    async def async_task_snooze(self, task_id: str, days: int, by: str | None = None) -> None:
        """Aufgabe verschieben (später erinnern)."""
        until = (dt_util.now().date() + timedelta(days=int(days))).isoformat()
        self._persist.setdefault("snooze", {})[task_id] = until
        if task_id.startswith("auto:bleed:") and hasattr(self.haus, "hold"):
            self.haus.hold(f"cold:{task_id[11:]}", int(days) * 1440)  # solange auch keine Meldung „Heizkörper bleibt kalt“
        t = next((x for x in self.settings.get("hd_tasks") or [] if x.get("id") == task_id), None)
        if t is None:
            t = next((x for x in self.tasks() if x["id"] == task_id), None)
        self.log.add("settings", f"Wartung verschoben: {t.get('name') if t else task_id}", f"bis {until} · {by or ''}".strip(" ·"), module="haus")
        self.haus.clear(f"maint:{task_id}")
        self._save()

    # ---- Wartung aus den Geräten
    @perf.timed("dienste.geraete_suchen")
    def _scan_devices(self, force: bool = False) -> None:
        """Alle 10 Min.: Geräte nach Verschleiß, Verbrauchsmaterial und Batterien durchsuchen; Restwerte für die Prognose merken."""
        now = dt_util.utcnow().timestamp()
        if not self.settings.get("hd_dev", True):
            self._devcands = []
            return
        if force or now - self._devscan_at >= 600:
            self._devscan_at = now
            self._tasks_memo = None
            try:
                self._devcands = devmaint.scan(self.hass, set(self.settings.get("hd_dev_ignore") or []))
            except Exception:  # noqa: BLE001 - die Suche darf nichts anderes stören
                _LOGGER.debug("Wartung: Geräte durchsuchen fehlgeschlagen", exc_info=True)
            life = self._persist.setdefault("devlife", {})
            for c in self._devcands:
                if c["type"] != "dev" or c["kind"] not in ("pct", "dur") or c["mode"] != "remain":
                    continue
                ev = devmaint.evaluate(c, self.hass, 0, 0, 0)
                if not ev or not isinstance(ev.get("value"), (int, float)):
                    continue
                v = float(ev["value"])
                rec = life.get(c["eid"])
                if rec is None or v > float(rec.get("v", v)) + max(0.5, 0.01 * float(rec.get("max") or 0)):
                    rec = life[c["eid"]] = {"t0": now, "v0": v, "max": max(v, float((rec or {}).get("max") or 0))}
                rec["v"] = v
                rec["max"] = max(float(rec.get("max") or 0), v)

    def _dev_items(self) -> tuple[list[dict[str, Any]], set[str]]:
        """Funde aus den Geräten als Aufgaben: je Gerät und Teil eine (Rest, fällig, Knopf zum Zurücksetzen); Batterien nur, wenn schwach."""
        pct = float(self.settings.get("hd_dev_pct") or 10)
        hours = float(self.settings.get("hd_dev_hours") or 10)
        bat_pct = float(self.haus.settings.get("battery_low") or 20)
        life = self._persist.get("devlife") or {}
        devack = self._persist.setdefault("devack", {})
        now = dt_util.utcnow().timestamp()
        out: list[dict[str, Any]] = []
        covered: set[str] = set()
        groups: dict[tuple, list] = {}
        for c in self._devcands:
            if c["type"] == "bat":
                covered.update(c.get("entities") or [])
                ev = devmaint.evaluate(c, self.hass, pct, hours, bat_pct)
                if not ev or not ev["due"]:
                    continue
                note = " · ".join(x for x in (c.get("battery_type"), ev["text"]) if x and x != "ok")
                out.append({"id": c["id"], "name": f"Batterie wechseln: {c['device']}", "icon": "mdi:battery-alert-variant-outline", "auto": True,
                            "dev": True, "bat": True, "left": 0, "room": c.get("area"), "note": note, "reset": bool(c.get("button")), "frac": ev.get("frac")})
            else:
                groups.setdefault((c["device"], c["group"]), []).append(c)
        for (_dev, _g), cs in groups.items():
            evs = [(c, devmaint.evaluate(c, self.hass, pct, hours, bat_pct)) for c in cs]
            evs = [(c, e) for c, e in evs if e]
            if not evs:
                continue
            main = next(((c, e) for c, e in evs if not e.get("info")), evs[0])
            c, ev = main
            btn = next((x["button"] for x, _e in evs if x.get("button")), None)
            extra = [e["text"] for x, e in evs if x is not c and e.get("info")]
            ack = devack.get(c["id"])
            if ack:
                cur = ev.get("value")
                if isinstance(cur, (int, float)) and isinstance(ack.get("v"), (int, float)):
                    reset = cur > float(ack["v"]) + 0.5
                else:
                    reset = cur != ack.get("v")
                if reset or now - float(ack.get("at") or 0) > 30 * 86400:
                    devack.pop(c["id"], None)
                elif ev["due"]:
                    continue  # quittiert, im Gerät noch nicht zurückgesetzt
            left = 0 if ev["due"] else None
            frac = ev.get("frac")
            rec = life.get(c.get("eid"))
            if rec and not ev["due"] and isinstance(ev.get("value"), (int, float)):
                days = (now - float(rec["t0"])) / 86400
                drop = float(rec["v0"]) - float(ev["value"])
                thr = pct if c["kind"] == "pct" else hours
                if days >= 1 and drop > 0:
                    left = max(1, int((float(ev["value"]) - thr) / (drop / days) + 0.999))
                if frac is None and rec.get("max"):
                    frac = max(0.0, min(1.0, float(ev["value"]) / float(rec["max"])))
            if frac is None and c["kind"] == "dur" and isinstance(ev.get("value"), (int, float)) and ev["value"] <= 0:
                frac = 0.0
            name = f"{c['device']}: {c['label']}" if c["device"] else c["label"]
            out.append({"id": c["id"], "name": name, "icon": c["icon"], "auto": True, "dev": True, "left": left, "room": c.get("area"),
                        "note": " · ".join([ev["text"], *extra]), "frac": frac, "reset": bool(btn), "info": bool(ev.get("info")) and not ev["due"],
                        "group": c["group"], "mod": c.get("mod")})
        # Rollwerk: Rollläden, die deutlich langsamer fahren als anfangs (Gurt, Lager, Behang)
        rw = self._mod(MODULE_SHUTTER)
        if rw is not None and hasattr(rw, "slow_covers"):
            try:
                for c in rw.slow_covers():
                    out.append({"id": f"auto:rw:{c['entity']}", "name": f"Rollladen prüfen: {c['name']}", "icon": "mdi:window-shutter-alert",
                                "auto": True, "dev": True, "left": 0, "room": c.get("area"),
                                "note": c["text"] + (f" · {c['count']} Fahrten" if c.get("count") else "")})
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Wartung: Rollwerk", exc_info=True)
        return out, covered

    def _ent_items(self, now: float) -> list[dict[str, Any]]:
        from . import vergeben  # noqa: PLC0415
        if self.settings.get("hd_ent_watch") is False:
            return []
        cache = getattr(self, "_ent_used", None)
        if cache is None or now - cache[0] > 300:
            data = self.hass.data.get(DOMAIN) or {}
            srcs: list[tuple[str, Any]] = [("haus", self.haus.settings), ("dienste", self.settings)]
            for key, mod in data.items():
                if mod is self or mod is self.haus or not isinstance(key, str):
                    continue
                st = getattr(mod, "settings", None)
                if isinstance(st, dict):
                    srcs.append((key, st))
                rooms = getattr(mod, "rooms", None) if key == MODULE_HEATING else None
                if isinstance(rooms, dict):
                    srcs.append(("rooms", rooms))
            cache = (now, vergeben.collect(srcs))
            self._ent_used = cache
        miss = self._persist.setdefault("ent_missing", {})
        ack = self._persist.setdefault("entack", {})
        for k in [k for k, v in ack.items() if v < now]:
            ack.pop(k, None)
        out = []

        def since_txt(t0: float) -> str:
            return geraet.seit(t0, now)

        def where_txt(where: list[str]) -> str:
            return f"{', '.join(where[:2])}{' …' if len(where) > 2 else ''}"

        found = vergeben.bad(self.hass, cache[1], now, miss)
        ha = getattr(self, "_ha_used", None) if self.settings.get("hd_ent_ha", True) is not False else None
        if ha is not None:
            own = set(cache[1])
            found += vergeben.bad(self.hass, {e: w for e, w in ha[0].items() if e not in own}, now,
                                  self._persist.setdefault("ent_missing_ha", {}), vergeben.GRACE_HA_S)
        w_ents, _w_devs = self._watched(now)
        off_ents, _off_devs = self._unpowered()
        for b in found:
            if b["entity"] in off_ents:
                continue  # stromlos (Steckdose aus) – kein Fehler
            if b["entity"] in ack or (b["entity"] in w_ents and self.hass.states.get(b["entity"]) is not None):
                continue  # quittiert bzw. meldet das Modul selbst („Thermostat/Leuchte/Rollladen nicht erreichbar“)
            out.append({"id": f"auto:ent:{b['entity']}", "name": f"Entität nicht verfügbar: {b['name']}", "ent_name": b["name"], "icon": "mdi:link-variant-off",
                        "auto": True, "dev": True, "left": 0, "entity": b["entity"], "group": "ent",
                        "note": f"{b['entity']} {b['state']} {since_txt(b['since'])} · genutzt in {where_txt(b['where'])}"})
        if ha is not None:
            for a in vergeben.missing_actions(self.hass, ha[1], now, self._persist.setdefault("act_missing", {})):
                if f"act:{a['action']}" in ack:
                    continue
                out.append({"id": f"auto:act:{a['action']}", "name": f"Aktion fehlt: {a['action']}", "ent_name": a["action"], "icon": "mdi:play-circle-outline",
                            "auto": True, "dev": True, "left": 0, "group": "act",
                            "note": f"gibt es nicht (mehr) {since_txt(a['since'])} · genutzt in {where_txt(a['where'])}"})
        return out

    def _mi_defs(self) -> list[dict[str, Any]]:
        """Welche Wartung aus den Modulen hier gilt – nur für eingerichtete Teile."""
        import re  # noqa: PLC0415
        out = []
        ctl, ww, bw, dw, nw, kw = (self._mod(k) for k in (MODULE_HEATING, MODULE_SECURITY, MODULE_GARDEN, MODULE_PRINT, MODULE_NETWORK, MODULE_POWER))
        have = {"boiler": False, "smoke": False, "restore": False, "irrig": False, "ams": False}
        try:
            b = ctl.boiler() if ctl is not None and hasattr(ctl, "boiler") else {}
            have["boiler"] = bool(b.get("flow_set") or b.get("curve") or b.get("climate"))
        except Exception:  # noqa: BLE001
            pass
        have["smoke"] = bool(ww is not None and (getattr(ww, "settings", {}) or {}).get("ww_smoke"))
        try:
            cache = nw.nas_cache() if nw is not None and hasattr(nw, "nas_cache") else None
            have["restore"] = bool(cache and cache[1] and cache[1].get("known"))
        except Exception:  # noqa: BLE001
            pass
        # „Gartenleitung entleeren“ (Beetwerk-Winterpause) deckt das schon ab → keine zweite Winter-Aufgabe
        drain = bool(bw is not None and getattr(bw, "_persist", {}).get("water_drain"))
        have["irrig"] = bool(bw is not None and (getattr(bw, "settings", {}) or {}).get("bw_zones")) and not drain
        try:
            have["ams"] = bool(dw is not None and (getattr(dw, "settings", {}) or {}).get("dw_printer") and (dw.parts().get("ams") or {}))
        except Exception:  # noqa: BLE001
            pass
        # eine eigene Aufgabe für dasselbe gibt es schon (z. B. „Heizungswartung (Therme)“) → nicht doppelt
        own = " | ".join(str(t.get("name") or "").lower() for t in self.settings.get("hd_tasks") or [])
        same = {"boiler": r"therme|heizungswartung|brenner", "smoke": r"rauchmelder", "restore": r"backup|rücksicher|ruecksicher",
                "irrig": r"winterfest|bewässerung.*(winter|entleer)|gartenwasser.*(ab|aus)", "ams": r"trockenmittel"}
        out += [d for d in MOD_INTERVALS if have.get(d["id"]) and not re.search(same[d["id"]], own)]
        for a in (getattr(kw, "settings", {}) or {}).get("kw_appliances") or [] if kw is not None else []:
            name = str(a.get("name") or "")
            for rx, what, icon, days in APPLIANCE_CARE:
                if re.search(rx, name.lower()) and not re.search(rf"({rx}).*(reinig|filter|flusen)", own):
                    out.append({"id": f"app_{a.get('id')}", "mod": "kraftwerk", "name": f"{name}: {what}", "icon": icon, "days": days})
                    break
        return out

    def _mi_items(self, today: date) -> list[dict[str, Any]]:
        """Wartung aus den Modulen als Aufgaben: fällig nach Intervall seit „Erledigt“ (bzw. am festen Tag im Jahr)."""
        last = self._persist.setdefault("mi_last", {})
        every = self.settings.get("hd_mi_every") or {}
        out, new = [], False
        ign = set(self.settings.get("hd_dev_ignore") or [])
        for d in self._mi_defs():
            tid = f"auto:mi:{d['id']}"
            if tid in ign:
                continue  # „Nicht mehr anzeigen“
            days = int(every.get(tid) or d["days"])
            rec = last.get(d["id"])
            if rec is None:
                # neu: Startdatum merken – zuerst nach 30 Tagen fällig, nicht gleich alles auf einmal
                rec = last[d["id"]] = {"seen": today.isoformat()}
                new = True
            if rec.get("done"):
                base = date.fromisoformat(rec["done"])
                due = base + timedelta(days=days)
            else:
                due = date.fromisoformat(rec["seen"]) + timedelta(days=min(days, MI_FIRST_DAYS))
            if d.get("on"):
                m, dd = (int(x) for x in d["on"].split("-"))
                cand = date(today.year, m, dd)
                done = date.fromisoformat(rec["done"]) if rec.get("done") else None
                # einmal im Jahr am festen Tag – erledigt im letzten halben Jahr davor zählt für dieses Jahr
                if (done and done >= cand - timedelta(days=180)) or (not done and cand < date.fromisoformat(rec["seen"])):
                    cand = date(today.year + 1, m, dd)  # schon erledigt bzw. erst nach dem Tag eingerichtet → nächstes Jahr
                due = cand
            left = (due - today).days
            out.append({"id": tid, "name": d["name"], "icon": d["icon"], "auto": True, "mi": True, "mod": d["mod"], "left": left,
                        "due": due.isoformat(), "every_d": days, "every_def": d["days"], "on": d.get("on"),
                        "last_done": rec.get("done"), "note": d.get("note") or ""})
        if new:
            self._save()
        return out

    def mi_every(self, task_id: str, days: int | None) -> None:
        """Intervall einer Modul-Wartung ändern (None = Standard)."""
        ev = dict(self.settings.get("hd_mi_every") or {})
        if days:
            ev[task_id] = int(days)
        else:
            ev.pop(task_id, None)
        self.settings["hd_mi_every"] = ev
        self._tasks_memo = None

    def _print_items(self) -> list[dict[str, Any]]:
        """Wartung des 3D-Druckers aus Druckwerk (nach Druckstunden) als Aufgaben unter Wartung – „Erledigt“ setzt den Zähler in Druckwerk zurück."""
        dw = self._mod(MODULE_PRINT)
        if dw is None or not getattr(dw, "settings", {}).get("dw_printer"):
            return []
        try:
            items = dw._maint()
            name = dw._name()
            h30 = (dw.stats().get("d30") or {}).get("min", 0) / 60
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Wartung: Druckwerk", exc_info=True)
            return []
        per_day = h30 / 30 if h30 else 0
        out = []
        for m in items:
            hrs = float(m["left"])
            if hrs <= 0:
                left = 0
            elif per_day > 0:
                left = max(1, round(hrs / per_day))
            else:
                continue  # ohne Druck in letzter Zeit kein sinnvoller Termin – erst wenn fällig
            out.append({"id": f"auto:dw:{m['id']}", "name": f"{name}: {m['label']}", "icon": "mdi:printer-3d-nozzle-outline", "auto": True,
                        "left": left, "room": None, "group": "print", "every_h": m["every"],
                        "note": (f"fällig seit {abs(hrs):.0f} Druckstunden" if hrs < 0 else "fällig") if hrs <= 0
                        else f"noch {hrs:.0f} Druckstunden (alle {m['every']} Std.)"})
        return out

    def _unpowered(self) -> tuple[set[str], set[str]]:
        """Was gerade bewusst stromlos ist – (Entitäten, Geräte): der 3D-Drucker samt Zubehör (z. B. AMS), solange seine
        Steckdose aus ist. Die sind dann zwangsläufig „nicht verfügbar“ und gehören nicht in die Wartung – ebenso in der ersten halben
        Stunde nach dem Einschalten."""
        dw = self._mod(MODULE_PRINT)
        st = getattr(dw, "settings", None) or {}
        plug, printer = st.get("dw_plug"), st.get("dw_printer")
        pst = self.hass.states.get(plug) if plug else None
        from . import vergeben  # noqa: PLC0415
        # aus – oder eben erst eingeschaltet (der Drucker braucht eine Weile, bis er sich meldet)
        fresh = pst is not None and pst.state == "on" and dt_util.utcnow().timestamp() - pst.last_changed.timestamp() < vergeben.GRACE_S
        if not printer or pst is None or not (pst.state == "off" or fresh):
            return set(), set()
        dev = geraet.device_of(self.hass, printer)
        devs = {dev} if dev else set()
        try:
            devs |= {d.id for d in dr.async_get(self.hass).devices.values() if dev and d.via_device_id == dev}
        except Exception:  # noqa: BLE001 - ohne Geräteregister nur der Drucker selbst
            pass
        ents = {printer}
        for d in devs:
            ents.update(geraet.device_entities(self.hass, d))
        ents.discard(plug)
        return ents, devs

    def _watched(self, now: float) -> tuple[set[str], set[str]]:
        """Was die Module schon selbst als „nicht erreichbar“ melden – (Entitäten, Geräte): Thermostate (Heizwerk),
        Leuchten (Lichtwerk), Rollläden (Rollwerk), als „wichtig“ markierte Geräte im Netz (Netzwerk). Die Wartung meldet
        diese nicht noch einmal als „Entität nicht verfügbar“ bzw. „Gerät offline“ (alle 5 Min. neu)."""
        memo = getattr(self, "_watched_memo", None)
        if memo and now - memo[0] < 300:
            return memo[1], memo[2]
        ents: set[str] = set()
        for room in (getattr(self._mod(MODULE_HEATING), "rooms", None) or {}).values():
            ents.update(room.get("climates") or [])
        lw = self._mod(MODULE_LIGHT)
        ents.update((getattr(lw, "settings", None) or {}).get("lw_lights") or [])
        rw = self._mod(MODULE_SHUTTER)
        ents.update((getattr(rw, "settings", None) or {}).get("rw_covers") or [])
        devs = {d for d in (geraet.device_of(self.hass, e) for e in ents) if d}
        nw = self._mod(MODULE_NETWORK)
        for d in ((getattr(nw, "_net", None) or {}).get("devices") or []):
            if d.get("watch") and (d.get("ha") or {}).get("id"):
                devs.add(d["ha"]["id"])
        self._watched_memo = (now, ents, devs)
        return ents, devs

    def _bat_devices(self, dev_items: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
        """(Geräte mit Batterie-Aufgabe aus der Geräte-Suche, ausgeblendete Batterie-Geräte „auto:bat:<Gerät>“)."""
        have = {c.get("device_id") for c in self._devcands if c.get("type") == "bat" and c.get("device_id")}
        hidden = {x[len("auto:bat:"):] for x in self.settings.get("hd_dev_ignore") or [] if str(x).startswith("auto:bat:")}
        if self.settings.get("hd_dev", True) is False:
            have = set()  # Geräte-Suche aus: dann tragen Batterie-Sensoren und Heizwerk die Aufgaben
        return have, hidden

    def _tech_items(self, now: float) -> list[dict[str, Any]]:
        """Integrationen und Reparaturen (int), Geräte offline (devoff), Rechner von Home Assistant (host)."""
        ack = self._persist.setdefault("entack", {})
        for k in [k for k, v in ack.items() if v < now]:
            ack.pop(k, None)
        out: list[dict[str, Any]] = []

        def ago(t0: float) -> str:
            return geraet.seit(t0, now)

        bad_entries: set[str] = set()
        if self.settings.get("hd_int_watch", True) is not False:
            ints = technik.integrations(self.hass, now, self._persist.setdefault("int_since", {}))
            bad_entries = technik.bad_entry_ids(ints)
            for x in ints:
                if f"int:{x['entry_id']}" in ack:
                    continue
                out.append({"id": f"auto:int:{x['entry_id']}", "name": f"Integration gestört: {x['title']}", "ent_name": x["title"],
                            "icon": "mdi:key-alert-outline" if x["reauth"] else "mdi:puzzle-remove-outline", "auto": True, "dev": True, "left": 0,
                            "group": "int", "entry_id": x["entry_id"], "domain": x["domain"], "reauth": x["reauth"],
                            "note": f"{x['problem']} {ago(x['since'])} · " + ("Einstellungen › Geräte & Dienste › neu anmelden" if x["reauth"]
                                                                              else "Einstellungen › Geräte & Dienste › Integration neu laden bzw. Protokoll prüfen")})
            for r in technik.repairs(self.hass, getattr(self, "_rep_titles", None)):
                if r["domain"] == DOMAIN or f"rep:{r['id']}" in ack:
                    continue
                out.append({"id": f"auto:rep:{r['id']}", "name": f"Reparatur: {r['title']}", "ent_name": r["title"], "icon": "mdi:auto-fix",
                            "auto": True, "dev": True, "left": 0, "group": "int", "severity": r["severity"],
                            "note": "Home Assistant meldet ein Problem – Einstellungen › Reparaturen"})
        if self.settings.get("hd_off_watch", True) is not False:
            hours = float(self.settings.get("hd_off_hours") or 6)
            dreg = dr.async_get(self.hass)
            _w_ents, w_devs = self._watched(now)
            w_devs = w_devs | self._unpowered()[1]  # stromlos (3D-Drucker, Steckdose aus) zählt nicht als offline
            for d in (self.health() or {}).get("offline") or []:
                if not d.get("since") or now - d["since"] < hours * 3600 or f"off:{d['id']}" in ack:
                    continue
                if d["id"] in w_devs:
                    continue  # meldet das Modul selbst (Thermostat, Leuchte, Rollladen, wichtiges Netzgerät)
                dev = dreg.async_get(d["id"])
                if dev is not None and bad_entries & set(getattr(dev, "config_entries", None) or ()):
                    continue  # die ganze Integration ist gestört – steht schon unter „Integration gestört“
                out.append({"id": f"auto:off:{d['id']}", "name": f"Gerät offline: {d['name']}", "ent_name": d["name"], "icon": "mdi:lan-disconnect",
                            "auto": True, "dev": True, "left": 0, "group": "devoff", "device_id": d["id"], "room": d.get("area"),
                            "note": f"alle Entitäten nicht verfügbar {ago(d['since'])}" + (f" · {d['area']}" if d.get("area") else "")
                                    + " – Strom, Batterie bzw. Funk prüfen"})
        if self.settings.get("hd_host", True) is not False:
            for f in getattr(self, "_host_found", None) or []:
                if f"host:{f['key']}" in ack:
                    continue
                out.append({"id": f"auto:host:{f['key']}", "name": f["title"], "ent_name": f["short"], "icon": f["icon"], "auto": True, "dev": True,
                            "left": 0, "group": "host", "note": f["note"]})
        return out

    async def _async_host_scan(self, force: bool = False) -> None:
        """Alle 30 Min.: Speicher und Datenbank messen (Tageswerte für die Prognose), Arbeitsspeicher und Temperatur jede Minute."""
        now = dt_util.utcnow().timestamp()
        if self.settings.get("hd_int_watch", True) is not False and (force or now - getattr(self, "_rep_at", 0) >= 1800):
            self._rep_at = now
            titles: dict[str, str] = {}
            await technik.async_repair_titles(self.hass, titles)  # deutsche Titel der Reparaturen
            self._rep_titles = titles
        if self.settings.get("hd_host", True) is False:
            self._host_found, self._host_info = [], None
            return
        hist = self._persist.setdefault("host_hist", {})
        if force or now - getattr(self, "_host_at", 0) >= 1800:
            self._host_at = now
            m = await technik.async_measure(self.hass)
            if m:
                self._host_m = m
                technik.record(hist, dt_util.now().date(), m)
                self._save()
        found, info = technik.host_findings(self.hass, getattr(self, "_host_m", None), hist, now,
                                             self._persist.setdefault("host_runs", {}))
        self._host_found, self._host_info = found, info

    async def _async_ha_scan(self, force: bool = False) -> None:
        """Alle 30 Min.: Entitäten und Aktionen aus Automationen, Skripten und Dashboards (wie „Watchman“)."""
        from . import vergeben  # noqa: PLC0415
        if self.settings.get("hd_ent_watch") is False or self.settings.get("hd_ent_ha", True) is False:
            self._ha_used = None
            return
        now = dt_util.utcnow().timestamp()
        if not force and getattr(self, "_ha_used", None) is not None and now - getattr(self, "_ha_at", 0) < 1800:
            return
        self._ha_at = now
        try:
            self._ha_used = await vergeben.async_collect_ha(self.hass)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Vergeben: Automationen/Dashboards nicht lesbar", exc_info=True)

    def dev_found(self) -> list[dict[str, Any]]:
        """Für die Einstellungen: alles, was in den Geräten gefunden wurde (auch ausgeblendet)."""
        return [{"id": c["id"], "device": c["device"], "label": "Batterie" if c["type"] == "bat" else c["label"],
                 "entity": c.get("eid") or c.get("low") or c.get("level"), "button": c.get("button"), "area": c.get("area")}
                for c in self._devcands]

    def _track_use(self) -> None:
        """Nutzung je Aufgabe mitzählen: Durchläufe der Fertigerkennung, Betriebsminuten, Zählerstand beim Erledigen."""
        store = self._persist.setdefault("use", {})
        kw = self._mod(MODULE_POWER)
        now = dt_util.utcnow()
        for t in self.settings.get("hd_tasks") or []:
            use = t.get("use") or {}
            kind, src = use.get("kind"), use.get("src")
            if not kind or not src:
                store.pop(t.get("id"), None)
                continue
            u = store.get(t["id"])
            if u is None or u.get("src") != src or u.get("kind") != kind:
                u = store[t["id"]] = {"src": src, "kind": kind, "since": now.isoformat(), "n": 0, "min": 0, "seen": []}
            if kind == "runs":
                det = (getattr(getattr(kw, "appliances", None), "det", None) or {}).get(src) if kw else None
                since = dt_util.parse_datetime(u["since"]).timestamp()
                for r in getattr(det, "runs", None) or []:
                    rid = str(r.get("id"))
                    if (r.get("start") or 0) >= since and rid not in u["seen"]:
                        u["seen"] = [*u["seen"], rid][-60:]
                        u["n"] = int(u.get("n") or 0) + 1
            elif kind == "on":
                st = self.hass.states.get(src)
                if st is not None and st.state not in ("off", "unavailable", "unknown", "idle", "standby", "0", "closed", "docked"):
                    u["min"] = float(u.get("min") or 0) + 1
            elif kind == "counter" and u.get("base") is None:
                st = self.hass.states.get(src)
                try:
                    u["base"] = float(st.state) if st is not None else None
                except (TypeError, ValueError):
                    pass

    def _reset_use(self, t: dict) -> None:
        use = t.get("use") or {}
        if not use.get("kind"):
            return
        u = {"src": use.get("src"), "kind": use.get("kind"), "since": dt_util.utcnow().isoformat(), "n": 0, "min": 0, "seen": []}
        if use.get("kind") == "runs":
            det = (getattr(getattr(self._mod(MODULE_POWER), "appliances", None), "det", None) or {}).get(use.get("src"))
            u["seen"] = [str(r.get("id")) for r in getattr(det, "runs", None) or []][-60:]
        elif use.get("kind") == "counter":
            st = self.hass.states.get(use.get("src") or "")
            try:
                u["base"] = float(st.state) if st is not None else None
            except (TypeError, ValueError):
                u["base"] = None
        self._persist.setdefault("use", {})[t["id"]] = u

    def _derive(self) -> None:
        """Aus Meldungen der Module Aufgaben ableiten – neu, sobald eine Meldung auftaucht; bleiben bis quittiert."""
        active: dict[str, dict] = {}
        ctl = self._mod(MODULE_HEATING)
        for key in list(getattr(ctl, "_flags", None) or {}):
            if key.startswith("cold:"):
                rid = key[5:]
                room = (getattr(ctl, "rooms", None) or {}).get(rid) or {}
                active[f"bleed:{rid}"] = {"name": f"Heizkörper entlüften: {room.get('name') or rid}", "icon": "mdi:radiator",
                                          "room": room.get("name"), "note": "Heizkörper blieb trotz offenem Ventil kalt – erst entlüften, dann Ventilstift prüfen",
                                          "mod": "heizwerk", "from": [{"key": key, "text": "Heizkörper bleibt kalt", "room": room.get("name") or rid}]}
        kw = self._mod(MODULE_POWER)
        try:
            findings = (kw.watch.status() or {}).get("findings") or [] if kw is not None else []
        except Exception:  # noqa: BLE001
            findings = []
        for f in findings:
            key = str(f.get("key") or "")
            title = str(f.get("title") or "")
            if key.startswith("kw_dev:") and any(w in title.lower() for w in ("kühl", "gefrier", "kuehl", "frost")):
                name = title.replace(" braucht mehr Strom", "")
                active[f"fridge:{key[7:]}"] = {"name": f"{name}: abtauen, Dichtung und Lüftungsgitter prüfen", "icon": "mdi:fridge-alert-outline",
                                               "note": f.get("text"), "mod": "kraftwerk", "from": [{"key": key, "text": title}]}
        bw = self._mod(MODULE_GARDEN)
        try:
            wf = (bw.water_stats() or {}).get("findings") or [] if bw is not None and hasattr(bw, "water_stats") else []
        except Exception:  # noqa: BLE001
            wf = []
        if bw is not None and getattr(bw, "_persist", {}).get("water_drain") and bw.winter():
            active["water_drain"] = {"name": "Gartenleitung entleeren, Außenhahn abstellen", "icon": "mdi:pipe-valve", "room": "Garten",
                                     "note": "Bewässerung in Winterpause – vor dem ersten Frost Wasser ablassen, damit nichts aufplatzt", "mod": "beetwerk"}
        for f in wf:
            active[f"water:{f['zone']}"] = {"name": f"Bewässerung prüfen: {f['name']}", "icon": "mdi:sprinkler-variant", "room": "Garten",
                                            "note": f.get("text"), "mod": "beetwerk", "from": [{"text": f"{f['name']}: Boden wurde nicht feuchter"}]}
        derived = self._persist.setdefault("derived", {})
        prev = self._derived_prev
        quiet = self._persist.setdefault("derived_quiet", {})
        today = dt_util.now().date().isoformat()
        for k in [k for k, v in quiet.items() if v <= today]:
            quiet.pop(k)
        changed = False
        for k, d in active.items():
            if k in derived and (derived[k].get("mod") != d.get("mod") or derived[k].get("from") != d.get("from")):
                derived[k].update({"mod": d.get("mod"), "from": d.get("from")})  # Quelle nachtragen (ältere Einträge)
                changed = True
            if k in quiet:
                continue  # gerade quittiert (z. B. entlüftet) – nicht gleich wieder anlegen
            if k not in prev and k not in derived:
                derived[k] = {**d, "since": dt_util.utcnow().isoformat()}
                self.log.add("settings", f"Wartung: {d['name']}", "aus einer Meldung abgeleitet", module="haus")
                changed = True
        self._derived_prev = set(active)
        if changed:
            self._save()

    def _check_tasks(self) -> None:
        """Fällige eigene Aufgaben melden (Benachrichtigungen › Hauswerk › Wartung) – an die zuständige Person, wenn gewählt."""
        today = dt_util.now().date()
        local = dt_util.now()
        tasks = self.tasks()
        self._ticket_notify()
        # nicht verfügbare Entitäten bzw. fehlende Aktionen: je eine gemeinsame Nachricht statt je Eintrag
        told = getattr(self, "_ent_told", None)
        if not isinstance(told, dict):
            told = self._ent_told = {}
        for grp, title in (("ent", "Entität nicht verfügbar"), ("act", "Aktion fehlt"), ("int", "Integration gestört"),
                           ("devoff", "Gerät offline"), ("host", "Home-Assistant-Rechner")):
            ents = [t for t in tasks if t.get("group") == grp and t.get("left") == 0 and not t.get("ticket")]
            for t in tasks:
                if t.get("group") == grp:
                    self.haus.clear(f"maint:{t['id']}")
            ids = {t["id"] for t in ents}
            if ids != told.get(grp, set()):
                self.haus.clear(f"maint:{grp}")  # andere Einträge als zuletzt → neue Nachricht (ersetzt die alte auf dem Handy)
                told[grp] = ids
            if ents:
                names = list(dict.fromkeys(t.get("ent_name") or t["name"] for t in ents))
                self.haus.notify(f"maint:{grp}", "maint", title,
                                 ", ".join(names[:8]) + (f" und {len(names) - 8} weitere" if len(names) > 8 else ""), actions=[{"title": "Ansehen", "uri": "/hauswerk/wartung"}, {"title": "Morgen wieder", "do": "hold", "minutes": 1440}])
        for t in tasks:
            if t.get("group") in TECH_GROUPS:
                continue
            if t.get("dev") and not t.get("bat"):
                key = f"maint:{t['id']}"
                if t.get("left") == 0 and not t.get("ticket"):
                    self.haus.notify(key, "maint", "Wartung fällig", f"{t['name']} – {t.get('note') or ''}".strip(" –"),
                                     actions=[{"title": "Erledigt", "do": "hd_done", "data": {"id": t["id"]}}])
                else:
                    self.haus.clear(key)
                continue
            if t.get("auto"):
                continue
            tid = t.get("id")
            key = f"maint:{tid}"
            chans = self.haus.person_channels(t["person"]) if t.get("person") and hasattr(self.haus, "person_channels") else None
            left = t.get("left")
            who = f" ({t['person_name']})" if t.get("person_name") else ""
            if left is not None and left <= 0 and not t.get("appt_next"):
                text = (t.get("name") or "Aufgabe") + (f" · {t['room']}" if t.get("room") else "") + who
                if (t.get("wx_hint") or {}).get("text"):
                    text += f" – {t['wx_hint']['text']}"
                self.haus.notify(key, "maint", "Wartung fällig", text, channels=chans,
                                 actions=[{"title": "Erledigt", "do": "hd_done", "data": {"id": tid}},
                                          {"title": "In 1 Woche", "do": "snooze", "minutes": 7 * 1440}])
            else:
                self.haus.clear(key)
            bkey = f"maint_book:{tid}"
            if t.get("book"):
                due = date.fromisoformat(t["due"]).strftime("%d.%m.") if t.get("due") else ""
                pro = " · ".join(x for x in (t.get("pro_name"), t.get("phone")) if x)
                self.haus.notify(bkey, "maint", "Termin vereinbaren", f"{t.get('name')} – fällig am {due}{' · ' + pro if pro else ''}{who}",
                                 channels=chans, actions=[{"title": "Gesehen", "do": "ack"}])
            else:
                self.haus.clear(bkey)
            appt = t.get("appt_next")
            if appt and appt[:10] == today.isoformat() and local.hour >= 7:
                at = appt[11:16] if len(appt) > 10 else ""
                self.haus.notify(f"maint_appt:{tid}:{appt[:10]}", "maint", "Heute Wartungstermin",
                                 f"{t.get('name')}{' um ' + at + ' Uhr' if at else ''}{' · ' + t['pro_name'] if t.get('pro_name') else ''}{who}",
                                 channels=chans, actions=[{"title": "Erledigt", "do": "hd_done", "data": {"id": tid}}, {"title": "Gesehen", "do": "ack"}])

    async def async_task_done(self, task_id: str, by: str | None = None, note: str | None = None, cost: float | None = None,
                              reading: float | None = None, photo: str | None = None) -> None:
        """Aufgabe erledigen bzw. Fund quittieren – hat der Fund ein Ticket, wird es mit erledigt (nach dem Quittieren,
        damit der Abgleich es nicht gleich wieder öffnet)."""
        tk = self._tk.by_key(task_id)
        await self._async_task_done(task_id, by=by, note=note, cost=cost, reading=reading, photo=photo)
        if tk is not None and tk.get("status") != "done":
            self._tk.set_status(tk, "done", dt_util.utcnow(), by=by, text=f"erledigt{': ' + note if note else ''}")
            self.haus.clear(f"ticket:{tk['id']}")
            self._save()
            self._changed()

    async def _async_task_done(self, task_id: str, by: str | None = None, note: str | None = None, cost: float | None = None,
                               reading: float | None = None, photo: str | None = None) -> None:
        pid = None
        if photo:
            pid = uuid.uuid4().hex[:10]
            self._photos[pid] = photo
            for old in list(self._photos)[:-PHOTO_KEEP]:
                self._photos.pop(old, None)
            self._photo_store.async_delay_save(lambda: {"photos": self._photos}, 5)
        if task_id.startswith(("auto:ent:", "auto:act:", "auto:int:", "auto:rep:", "auto:off:", "auto:host:")):
            # „Erledigt“: einen Tag Ruhe; ist die Entität, Aktion, Störung bzw. das Problem dann noch da, kommt die Aufgabe wieder
            key = task_id[9:] if task_id.startswith("auto:ent:") else task_id[5:]
            self._persist.setdefault("entack", {})[key] = dt_util.utcnow().timestamp() + 86400
            self._save()
            self.haus.clear(f"maint:{task_id}")
            return
        if task_id.startswith(("auto:dev:", "auto:bat:")):
            item = next((t for t in self.tasks() if t["id"] == task_id), None)
            c = next((x for x in self._devcands if x["id"] == task_id), None)
            pressed = None
            group = [x for x in self._devcands if c is not None and x["type"] == "dev" and x.get("device") == c.get("device") and x.get("group") == c.get("group")]
            btn = (c or {}).get("button") or next((x["button"] for x in group if x.get("button")), None)
            if task_id.startswith("auto:bat:"):
                (self._persist.get("batwatch") or {}).pop(task_id, None)  # von Hand quittiert – nicht noch einmal eintragen
                from . import batnotes  # noqa: PLC0415
                try:
                    pressed = await batnotes.async_replaced(self.hass, task_id[9:], btn, self._ctx)
                except Exception as err:  # noqa: BLE001
                    self.log.add("settings", "Battery Notes: Wechsel nicht eingetragen", str(err), module="haus")
                btn = None
            if btn:
                try:
                    await self.hass.services.async_call("button", "press", {"entity_id": btn}, blocking=True, context=self._ctx)
                    pressed = btn
                except Exception as err:  # noqa: BLE001
                    self.log.add("settings", f"Zurücksetzen fehlgeschlagen: {btn}", str(err), module="haus")
            if c is not None and c["type"] == "dev":
                ev = devmaint.evaluate(c, self.hass, 0, 0, 0) or {}
                self._persist.setdefault("devack", {})[task_id] = {"v": ev.get("value"), "at": dt_util.utcnow().timestamp()}
                (self._persist.get("devlife") or {}).pop(c.get("eid"), None)
            else:
                self._persist.setdefault("acks", {})[task_id] = dt_util.now().date().isoformat()
            what = ("Batterie gewechselt" + (" · in Battery Notes eingetragen" if pressed else "")) if task_id.startswith("auto:bat:") else ("erledigt" + (" · im Gerät zurückgesetzt" if pressed else ""))
            name = item["name"] if item else task_id
            self._hist(name, (item or {}).get("icon"), by, what + (f" – {note}" if note else ""), task=task_id, cost=cost, photo=pid,
                       room=(item or {}).get("room"))
            self.log.add("settings", f"Wartung erledigt: {name}", (by or "") + (f" · {pressed} gedrückt" if pressed else ""), module="haus")
            self.haus.clear(f"maint:{task_id}")
            self._save()
            self._changed()
            return
        if task_id.startswith("auto:dw:"):
            item = next((t for t in self.tasks() if t["id"] == task_id), None)
            dw = self._mod(MODULE_PRINT)
            if dw is not None:
                await dw.async_maint_done(task_id[8:], by=by)
            if item:
                self._hist(item["name"], item.get("icon"), by, "erledigt – Zähler in Druckwerk zurückgesetzt" + (f" – {note}" if note else ""),
                           task=task_id, cost=cost, photo=pid, room=item.get("room"))
                self.log.add("settings", f"Wartung erledigt: {item['name']}", by or "", module="haus")
            self.haus.clear(f"maint:{task_id}")
            self._tasks_memo = None
            self._save()
            self._changed()
            return
        if task_id.startswith("auto:mi:"):
            item = next((t for t in self.tasks() if t["id"] == task_id), None)
            self._persist.setdefault("mi_last", {}).setdefault(task_id[8:], {})["done"] = dt_util.now().date().isoformat()
            (self._persist.get("snooze") or {}).pop(task_id, None)
            if item:
                self._hist(item["name"], item.get("icon"), by, "erledigt" + (f" – {note}" if note else ""), task=task_id, cost=cost, photo=pid)
                self.log.add("settings", f"Wartung erledigt: {item['name']}", by or "", module="haus")
            self.haus.clear(f"maint:{task_id}")
            self._tasks_memo = None
            self._save()
            self._changed()
            return
        if task_id.startswith("auto:rw:"):
            item = next((t for t in self.tasks() if t["id"] == task_id), None)
            rw = self._mod(MODULE_SHUTTER)
            if rw is not None:
                rw.reset_runs(task_id[8:])  # Fahrzeiten neu messen – die jetzige wird die Grundlage
            if item:
                self._hist(item["name"], item.get("icon"), by, "geprüft – Fahrzeit wird neu gemessen" + (f" – {note}" if note else ""),
                           task=task_id, cost=cost, photo=pid, room=item.get("room"))
                self.log.add("settings", f"Wartung erledigt: {item['name']}", by or "", module="haus")
            self._tasks_memo = None
            self._save()
            self._changed()
            return
        if task_id.startswith("auto:"):
            item = next((t for t in self.tasks() if t["id"] == task_id), None)
            self._persist.setdefault("acks", {})[task_id] = dt_util.now().date().isoformat()
            key = task_id[5:]
            if key in (self._persist.get("derived") or {}):
                self._persist["derived"].pop(key, None)
                # 14 Tage Ruhe: kein neues „entlüften“ und keine Meldung „Heizkörper bleibt kalt“, nur weil das Ventil wieder auf ist
                self._persist.setdefault("derived_quiet", {})[key] = (dt_util.now().date() + timedelta(days=DERIVED_QUIET_DAYS)).isoformat()
                if key.startswith("bleed:") and hasattr(self.haus, "hold"):
                    self.haus.hold(f"cold:{key[6:]}", DERIVED_QUIET_DAYS * 1440)
                    self.haus.clear(f"cold:{key[6:]}")
            (self._persist.get("snooze") or {}).pop(task_id, None)
            if item:
                self._hist(item["name"], item.get("icon"), by, "quittiert" + (f" – {note}" if note else ""), task=task_id,
                           cost=cost, photo=pid, room=item.get("room"))
                self.log.add("settings", f"Wartung quittiert: {item['name']}", by or "", module="haus")
            self._save()
            self._changed()
            return
        tasks = self.settings.get("hd_tasks") or []
        for t in list(tasks):
            if t.get("id") == task_id:
                t["last"] = dt_util.now().date().isoformat()
                (self._persist.get("snooze") or {}).pop(task_id, None)
                if t.get("appt") and t["appt"][:10] <= t["last"]:
                    t.pop("appt", None)  # Termin war – erledigt
                self._reset_use(t)
                extra = []
                if reading is not None:
                    extra.append(f"{str(reading).replace('.', ',')} {t.get('unit') or ''}".strip())
                if cost:
                    extra.append(f"{cost:.2f} €".replace(".", ","))
                if note:
                    extra.append(note)
                self._hist(t.get("name") or "Aufgabe", t.get("icon"), by, "erledigt" + (f" – {' · '.join(extra)}" if extra else ""),
                           task=task_id, cost=cost, reading=reading, unit=t.get("unit"), photo=pid, room=t.get("room"))
                self.log.add("settings", f"Wartung erledigt: {t.get('name')}", (by or "") + (f" – {' · '.join(extra)}" if extra else ""), module="haus")
                if t.get("once"):
                    tasks.remove(t)
        self.settings["hd_tasks"] = tasks
        self._save()
        self._check_tasks()
        self._changed()

    async def async_add_task(self, name: str, by: str | None = None, due: str | None = None, note: str | None = None) -> dict:
        """Einmalige Aufgabe anlegen (z. B. über die Aufgabenliste in Home Assistant bzw. Assist)."""
        t = {"id": uuid.uuid4().hex[:8], "name": name[:80], "icon": "mdi:wrench-outline", "days": 0, "once": True,
             "due_on": due or dt_util.now().date().isoformat(), **({"note": note[:200]} if note else {})}
        await self.async_save_settings({"hd_tasks": [*(self.settings.get("hd_tasks") or []), t]}, by=by)
        return t

    async def async_delete_task(self, task_id: str, by: str | None = None) -> None:
        await self.async_save_settings({"hd_tasks": [t for t in self.settings.get("hd_tasks") or [] if t.get("id") != task_id]}, by=by)

    def photo(self, pid: str) -> str | None:
        return self._photos.get(pid)

    def costs(self) -> dict[str, Any]:
        """Kosten je Jahr (aus den Erledigungen) und je Aufgabe im laufenden Jahr."""
        years: dict[str, float] = {}
        per: dict[str, float] = {}
        this = str(dt_util.now().year)
        for h in self._persist.get("history") or []:
            c = h.get("cost")
            if not c:
                continue
            y = h["at"][:4]
            years[y] = round(years.get(y, 0) + float(c), 2)
            if y == this:
                per[h["name"]] = round(per.get(h["name"], 0) + float(c), 2)
        return {"years": years, "tasks": dict(sorted(per.items(), key=lambda x: -x[1]))}

    def calendar_events(self, start: date, end: date) -> list[dict[str, Any]]:
        """Fälligkeiten und Termine im Zeitraum – für den Kalender „Hauswerk Wartung“."""
        out = []
        today = dt_util.now().date()
        for t in self.tasks():
            if t.get("auto"):
                continue
            if t.get("appt_next"):
                out.append({"summary": f"Wartung: {t['name']}", "start": t["appt_next"], "timed": len(t["appt_next"]) > 10,
                            "description": " · ".join(x for x in (t.get("pro_name"), t.get("phone"), t.get("room"), t.get("note")) if x), "uid": f"{t['id']}-appt"})
            due = date.fromisoformat(t["due"]) if t.get("due") else None
            if due is None:
                continue
            due = max(due, today)
            days = int(t.get("days") or 0)
            n = 0
            while due <= end and n < 60:
                if due >= start:
                    out.append({"summary": f"Fällig: {t['name']}", "start": due.isoformat(), "timed": False,
                                "description": " · ".join(x for x in (t.get("room"), t.get("person_name"), t.get("note")) if x), "uid": f"{t['id']}-{due}"})
                n += 1
                if self._has_season(t):
                    nxt = self._season({**t, "last": due.isoformat()}, due + timedelta(days=1))
                    if days:
                        cand = due + timedelta(days=days)
                        nxt2 = self._season({**t, "last": due.isoformat()}, cand)
                        nxt = nxt2 if nxt2 else nxt
                    due = nxt[0] if nxt else end + timedelta(days=1)
                elif days and not t.get("once"):
                    due = due + timedelta(days=days)
                else:
                    break
        return out

    async def _async_export_appts(self) -> None:
        """Termine beim Fachbetrieb in den gewählten Kalender eintragen (je Termin einmal)."""
        cal = self.settings.get("hd_calendar")
        if not cal:
            return
        done = self._persist.setdefault("cal", {})
        for t in self.settings.get("hd_tasks") or []:
            appt = t.get("appt")
            if not appt or done.get(t["id"]) == appt:
                continue
            done[t["id"]] = appt
            desc = " · ".join(x for x in (t.get("pro_name"), t.get("phone"), t.get("room"), t.get("note")) if x)
            data: dict[str, Any] = {"entity_id": cal, "summary": f"Wartung: {t.get('name')}", "description": desc}
            if len(appt) > 10:
                st = datetime.fromisoformat(appt)
                data.update(start_date_time=st.strftime("%Y-%m-%d %H:%M:%S"), end_date_time=(st + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"))
            else:
                d = date.fromisoformat(appt[:10])
                data.update(start_date=d.isoformat(), end_date=(d + timedelta(days=1)).isoformat())
            try:
                await self.hass.services.async_call("calendar", "create_event", data, blocking=True, context=self._ctx)
                self.log.add("settings", f"Termin im Kalender: {t.get('name')}", f"{appt.replace('T', ' ')} · {cal}", module="haus")
            except Exception as err:  # noqa: BLE001
                self.log.add("settings", f"Termin nicht im Kalender: {t.get('name')}", str(err), module="haus")
        self._save()

    # ------------------------------------------------------------ Wochenbericht
    async def _async_yearly(self) -> None:
        """Am 1. Januar ab 10 Uhr: Rückblick aufs vergangene Jahr, einmal."""
        if not self.settings.get("hd_yearly", True):
            return
        local = dt_util.now()
        if not (local.month == 1 and local.day <= 7 and local.hour >= 10):
            return
        year = local.year - 1
        if self._persist.get("yearly_sent") == year:
            return
        self._persist["yearly_sent"] = year
        self._save()
        rep = await self.async_year_review(year)
        if rep.get("lines"):
            self.haus.notify(f"yearly:{year}", "weekly", rep["title"], rep["text"], actions=[{"title": "Hauswerk öffnen", "uri": "/hauswerk"}])

    async def async_year_review(self, year: int | None = None) -> dict[str, Any]:
        from .jahr import async_year_review  # noqa: PLC0415
        return await async_year_review(self, year)

    # ------------------------------------------------------------ Batteriewechsel erkennen
    BAT_MIN_LOW = 30 * 60      # so lange muss „schwach“ gemeldet gewesen sein (sonst Messfehler/Flattern)
    BAT_OK_HOLD = 60 * 60      # so lange muss es danach wieder gut sein (ohne Battery-Notes-Ereignis; ohne Ladestand 6 Std.)
    BAT_RISE = 30              # Ladestand muss um so viele Prozentpunkte gestiegen sein (falls es einen gibt)

    def _bat_cands(self) -> list[dict[str, Any]]:
        return [c for c in getattr(self, "_devcands", []) or [] if c.get("type") == "bat"]

    async def _async_bat_watch(self) -> None:
        """Jede Minute: Batterie war schwach und ist jetzt deutlich voller → Wechsel in Battery Notes eintragen."""
        if not self.settings.get("hd_bat_auto", True):
            return
        bw = self._persist.setdefault("batwatch", {})
        now = dt_util.utcnow().timestamp()
        bat_pct = float(self.haus.settings.get("battery_low") or 20)
        changed = False
        for c in self._bat_cands():
            ev = devmaint.evaluate(c, self.hass, 0, 0, bat_pct)
            if not ev:
                continue
            w = bw.get(c["id"])
            lvl = ev.get("value")
            if ev["due"]:
                if w is None:
                    bw[c["id"]] = {"low_since": now, "min": lvl, "ok_since": None}
                    changed = True
                else:
                    if w.get("ok_since") is not None:
                        w["ok_since"] = None
                        changed = True
                    if lvl is not None and (w.get("min") is None or lvl < w["min"]):
                        w["min"] = lvl
                        changed = True
                continue
            if w is None:
                continue
            if now - w["low_since"] < self.BAT_MIN_LOW and w.get("ok_since") is None:
                bw.pop(c["id"], None)  # nur kurz schwach → Flattern, nichts eintragen
                changed = True
                continue
            if lvl is not None and w.get("min") is not None and lvl < min(100, w["min"] + self.BAT_RISE):
                continue  # etwas erholt, aber nicht deutlich voller – weiter beobachten
            if w.get("ok_since") is None:
                w["ok_since"] = now
                changed = True
            elif now - w["ok_since"] >= (self.BAT_OK_HOLD if lvl is not None else 6 * 3600):  # ohne Ladestand nur „fast leer“ aus → länger abwarten
                await self._async_bat_replaced(c, "Ladestand wieder gut" if lvl is None else f"Ladestand {round(w['min'] or 0)} → {round(lvl)} %")
                changed = True
        for k in [k for k, w in bw.items() if now - w["low_since"] > 90 * 86400]:
            bw.pop(k, None)
            changed = True
        if changed:
            self._save()

    @callback
    def _on_bat_increased(self, event) -> None:
        dev = (event.data or {}).get("device_id")
        c = next((c for c in self._bat_cands() if c.get("device_id") == dev), None)
        w = (self._persist.get("batwatch") or {}).get(c["id"]) if c else None
        if not self.settings.get("hd_bat_auto", True) or c is None or w is None:
            return  # nur, wenn vorher „Batterie schwach“ gemeldet war
        pct = (event.data or {}).get("battery_level")
        self.hass.async_create_task(self._async_bat_replaced(c, f"Battery Notes: Ladestand gestiegen{f' auf {round(float(pct))} %' if pct is not None else ''}"))

    async def _async_bat_replaced(self, c: dict[str, Any], why: str) -> None:
        """Wechsel eintragen (Knopf „Batterie ersetzt“) – außer Battery Notes hat ihn seit „schwach“ schon selbst eingetragen."""
        bw = self._persist.setdefault("batwatch", {})
        w = bw.pop(c["id"], None)
        if w is None:
            return
        from . import batnotes  # noqa: PLC0415
        last_eid = next((e for e in c.get("entities") or [] if e.startswith("sensor.") and e.endswith("_battery_last_replaced")), None)
        st = self.hass.states.get(last_eid) if last_eid else None
        last = dt_util.parse_datetime(str(st.state)) if st is not None and st.state not in ("unknown", "unavailable", "") else None
        if last is not None and last.timestamp() >= w["low_since"]:
            self.log.add("settings", f"Batterie gewechselt: {c['device']}", f"{why} – in Battery Notes schon eingetragen", module="haus")
        else:
            try:
                await batnotes.async_replaced(self.hass, c.get("device_id"), c.get("button"), self._ctx)
                self.log.add("settings", f"Batterie gewechselt erkannt: {c['device']}", f"{why} – in Battery Notes eingetragen", module="haus")
            except Exception as err:  # noqa: BLE001
                self.log.add("settings", "Battery Notes: Wechsel nicht eingetragen", f"{c['device']}: {err}", module="haus")
        self._tasks_memo = None
        self._save()
        self._changed()

    # ------------------------------------------------------------ Automationen aufräumen
    def _autos_scan(self, force: bool = False) -> list[dict[str, Any]]:
        """Alle 10 Min.: Automationen, die Geräte benutzen, um die sich Hauswerk kümmert (siehe automationen.py)."""
        now = dt_util.utcnow().timestamp()
        if not force and now - getattr(self, "_autos_at", 0) < 600:
            return getattr(self, "_autos", [])
        from .automationen import scan  # noqa: PLC0415
        try:
            res = scan(self.hass, self._persist.get("auto_ignore") or [])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Automationen prüfen: %s", err, exc_info=True)
            res = []
        self._autos_at = now
        if [a["id"] for a in res] != [a["id"] for a in getattr(self, "_autos", [])]:
            self._autos = res
            self._changed()
        self._autos = res
        return res

    async def async_autos(self, action: str, aid: str | None, by: str | None = None) -> list[dict[str, Any]]:
        """Automation ausschalten, ausblenden („Passt so“) bzw. wieder einblenden; danach neu prüfen."""
        ign = list(self._persist.get("auto_ignore") or [])
        if action == "off" and aid:
            await self.hass.services.async_call("automation", "turn_off", {"entity_id": aid}, blocking=True)
            self.log.add("settings", "Automation ausgeschaltet", f"{aid} – macht jetzt Hauswerk{f' · {by}' if by else ''}", module="haus")
        elif action == "ignore" and aid and aid not in ign:
            self._persist["auto_ignore"] = [*ign, aid]
            self._save()
        elif action == "unignore":
            self._persist["auto_ignore"] = [x for x in ign if x != aid] if aid else []
            self._save()
        return self._autos_scan(force=True)

    # ------------------------------------------------------------ Morgen-Briefing
    def briefing(self):
        from .briefing import Briefing  # noqa: PLC0415
        if getattr(self, "_briefing", None) is None:
            self._briefing = Briefing(self)
        return self._briefing

    async def _async_brief(self) -> None:
        b = self.briefing()
        now = dt_util.now()
        if not b.due_now(now):
            return
        self._persist["brief_sent"] = now.date().isoformat()
        self._save()
        if self.settings.get("hd_brief_vacation", True) and getattr(self.haus, "vacation", False):
            self.log.add("notify", "Morgen-Briefing pausiert", "Urlaub", module="haus")
            return
        rep = await b.async_build()
        if self.settings.get("hd_brief_quiet") and rep.get("quiet"):
            self.log.add("notify", "Morgen-Briefing ausgelassen", "Nichts Besonderes heute (nur Info-Zeilen) – „Nur wenn es etwas gibt“ ist an.", module="haus")
            self._persist["brief_last"] = {"at": dt_util.utcnow().isoformat(), "title": rep["title"], "text": rep["text"], "how": "ausgelassen – nichts Besonderes", "test": False}
            self._save()
            return
        self.brief_send(rep, key=f"brief:{now.date().isoformat()}")

    async def _async_eve(self) -> None:
        """Abend-Rückblick: der Tag im Haus und der Blick auf morgen – gleiche Empfänger wie das Morgen-Briefing."""
        b = self.briefing()
        now = dt_util.now()
        if not b.eve_due(now):
            return
        self._persist["eve_sent"] = now.date().isoformat()
        self._save()
        if self.settings.get("hd_brief_vacation", True) and getattr(self.haus, "vacation", False):
            self.log.add("notify", "Abend-Rückblick pausiert", "Urlaub", module="haus")
            return
        rep = await b.async_build(eve=True)
        if self.settings.get("hd_eve_quiet") and rep.get("quiet"):
            self.log.add("notify", "Abend-Rückblick ausgelassen", "Nichts offen, morgen nichts Besonderes – „Nur wenn es etwas gibt“ ist an.", module="haus")
            self._persist["eve_last"] = {"at": dt_util.utcnow().isoformat(), "title": rep["title"], "text": rep["text"], "how": "ausgelassen – nichts Besonderes", "test": False}
            self._save()
            return
        self.brief_send(rep, key=f"eve:{now.date().isoformat()}")

    def brief_send(self, rep: dict[str, Any], key: str, test: bool = False) -> str:
        """Briefing verschicken – zur gewählten Uhrzeit auch in der Ruhezeit (die Uhrzeit ist bewusst gewählt). Rückgabe: wie/wohin."""
        haus = self.haus
        mode = haus.notify_mode("brief")
        targets = [c for c in haus.channels_for("brief") if c not in set(haus.settings.get("notify_off") or [])]
        if mode in ("off", "log") and not test:
            how = "nur Protokoll" if mode == "log" else "aus"
            sent: list[str] = []
        elif not targets:
            how = "kein Empfänger gewählt"
            sent = []
        else:
            sent = haus.send(targets, rep["title"], rep["text"], mode == "important", key, kind="brief",
                             actions=haus._tokens(key, [{"title": "Hauswerk öffnen", "uri": "/hauswerk"}]))
            how = f"{'Probe ' if test else ''}gesendet an {', '.join(haus.channel_name(c) for c in sent) or '– (kein Kanal erreichbar)'}"
        haus._hist(rep["title"], rep["text"], "brief", "sent" if sent else "log", how)
        self.log.add("notify", rep["title"], f"{rep['text']} · {how}", module="haus")
        self._persist["eve_last" if rep.get("eve") else "brief_last"] = {"at": dt_util.utcnow().isoformat(), "title": rep["title"], "text": rep["text"], "how": how, "test": test}
        self._save()
        self._changed()
        return how

    async def _async_weekly(self) -> None:
        if not self.settings.get("hd_weekly", True):
            return
        local = dt_util.now()
        try:
            h, m = (int(x) for x in str(self.settings.get("hd_weekly_time") or "18:00").split(":")[:2])
        except ValueError:
            h, m = 18, 0
        if local.weekday() != int(self.settings.get("hd_weekly_day") or 6) or local.hour * 60 + local.minute < h * 60 + m:
            return
        week = f"{local.isocalendar()[0]}-{local.isocalendar()[1]}"
        if self._persist.get("weekly_sent") == week:
            return
        self._persist["weekly_sent"] = week
        self._save()
        rep = await self.async_weekly_report()
        self.haus.notify(f"weekly:{week}", "weekly", rep["title"], rep["text"], actions=[{"title": "Hauswerk öffnen", "uri": "/hauswerk"}])
        if rep.get("ai_error"):
            self.log.add("notify", "Wochenbericht ohne KI", rep["ai_error"], module="haus")

    def ai_entity(self) -> str | None:
        """Gewählte bzw. erste gefundene AI-Task-Entität (z. B. ai_task.openai_ai_task)."""
        want = self.settings.get("hd_ai_entity")
        if want and self.hass.states.get(want) is not None:
            return want
        ids = getattr(self.hass.states, "async_entity_ids", None)
        found = sorted(ids("ai_task")) if ids else []
        return next((e for e in found if "ai_task" in e.split(".", 1)[1]), found[0] if found else None)

    def _facts(self) -> list[str]:
        """Fakten für die KI: genauer als die Zeilen, mit Vergleich zur Vorwoche – ohne Personennamen."""
        out: list[str] = []
        ctl = self._mod(MODULE_HEATING)
        if ctl is not None:
            try:
                rep = ctl.report(14)
                ana = rep.pop("_analysis", {})
                VERD = {"good": "passt", "tight": "knapp", "weak": "zu schwach", "reserve": "passt mit Reserve", "sensor": "Thermostat regelt zu früh ab", "nodata": "zu wenig Daten"}
                for rid, rows in rep.items():
                    room = ctl.rooms.get(rid) or {}
                    now_, prev = rows[7:], rows[:7]
                    h, hp = sum(r.get("heat_min", 0) for r in now_) / 60, sum(r.get("heat_min", 0) for r in prev) / 60
                    o, op = sum(r.get("openings", 0) for r in now_), sum(r.get("openings", 0) for r in prev)
                    pause = sum(r.get("pause_min", 0) for r in now_) / 60
                    temps = [r["avg_temp"] for r in now_ if r.get("avg_temp") is not None]
                    line = f"Heizen {room.get('name') or rid}: {h:.1f} Std. geheizt (Vorwoche {hp:.1f}), {o}× Fenster geöffnet (Vorwoche {op}), {pause:.1f} Std. Fensterpause"
                    if temps:
                        line += f", Ø {sum(temps) / len(temps):.1f} °C"
                    a = ana.get(rid) or {}
                    if a.get("verdict") and a["verdict"] != "nodata":
                        line += f", Heizleistung {VERD.get(a['verdict'], a['verdict'])}"
                    warn = [x["title"] for x in a.get("findings") or [] if x.get("level") == "warn"]
                    if warn:
                        line += f" – Auffällig: {', '.join(warn[:2])}"
                    out.append(line)
                outs = [r["outside_avg"] for rows in rep.values() for r in rows[7:] if r.get("outside_avg") is not None]
                outp = [r["outside_avg"] for rows in rep.values() for r in rows[:7] if r.get("outside_avg") is not None]
                if outs:
                    out.append(f"Außentemperatur Ø {sum(outs) / len(outs):.1f} °C" + (f" (Vorwoche {sum(outp) / len(outp):.1f} °C)" if outp else ""))
            except Exception:  # noqa: BLE001
                pass
        lw = self._mod(MODULE_LIGHT)
        if lw is not None:
            try:
                rep = lw.report()
                ls = sorted(rep.get("lights", {}).items(), key=lambda kv: -kv[1]["week_h"])
                if ls:
                    out.append("Licht: " + ", ".join(f"{lw._name(e)} {x['week_h']:.0f} Std." + (f" ({x['manual']}× von Hand)" if x.get("manual") else "") for e, x in ls[:4]))
                for x in (rep.get("suggestions") or [])[:2]:
                    out.append(f"Licht-Vorschlag: {x.get('text')}")
            except Exception:  # noqa: BLE001
                pass
        return out

    async def async_ai_text(self, lines: list[str]) -> tuple[str | None, str | None]:
        """Bericht von der KI formulieren lassen (Home Assistant „AI Task“). Antwort: (Text, Fehler)."""
        ent = self.ai_entity()
        if not ent:
            return None, "keine KI eingerichtet (AI Task)"
        facts = "\n".join(f"- {x}" for x in [*self._facts(), *lines])
        try:
            res = await asyncio.wait_for(self.hass.services.async_call(
                "ai_task", "generate_data", {"task_name": "Hauswerk Wochenbericht", "entity_id": ent, "instructions": AI_INSTRUCTIONS + facts},
                blocking=True, return_response=True, context=self._ctx), timeout=90)
        except Exception as err:  # noqa: BLE001 - Netz, Kontingent, Zeitüberschreitung
            _LOGGER.warning("Wochenbericht mit KI fehlgeschlagen: %s", err)
            return None, f"KI nicht erreichbar ({err.__class__.__name__}: {err})"[:200]
        text = str((res or {}).get("data") or "").strip()
        return (text[:900], None) if text else (None, "KI hat nichts geliefert")

    async def async_weekly_report(self, ai: bool | None = None) -> dict[str, Any]:
        """Das Wichtigste der letzten 7 Tage aus allen Modulen – kurz, je Modul eine Zeile; auf Wunsch von der KI formuliert."""
        rep = await self._async_weekly_lines()
        if ai if ai is not None else self.settings.get("hd_ai"):
            rep["ai_text"], rep["ai_error"] = await self.async_ai_text(rep["lines"])
            if rep["ai_text"]:
                rep["text"] = rep["ai_text"]
        return rep

    async def _async_weekly_lines(self) -> dict[str, Any]:
        lines: list[str] = []
        ctl = self._mod(MODULE_HEATING)
        if ctl is not None:
            try:
                rep = ctl.report(7)
                heat = sum(r.get("heat_min", 0) for rows in rep.values() for r in rows) / 60
                opens = sum(r.get("openings", 0) for rows in rep.values() for r in rows)
                temps = [r["avg_temp"] for rows in rep.values() for r in rows if r.get("avg_temp") is not None]
                lines.append(f"🔥 Heizwerk: {heat:.0f} Std. geheizt (alle Räume), Ø {sum(temps) / len(temps):.1f} °C, {opens}× Fenster geöffnet"
                             if temps else f"🔥 Heizwerk: {heat:.0f} Std. geheizt, {opens}× Fenster geöffnet")
            except Exception:  # noqa: BLE001
                pass
            try:
                eff = ctl.climate_effect(7) if hasattr(ctl, "climate_effect") else None
                if eff:
                    lines.append(f"🌡️ Raumklima: {eff}")
            except Exception:  # noqa: BLE001
                pass
        energy = await self._async_energy_week()
        if energy:
            lines.append(energy)
        lw = self._mod(MODULE_LIGHT)
        if lw is not None:
            try:
                rep = lw.report()
                hours = sum(x["week_h"] for x in rep.get("lights", {}).values())
                kwh = sum(x["kwh"] or 0 for x in rep.get("lights", {}).values())
                lines.append(f"💡 Lichtwerk: {hours:.0f} Std. Licht" + (f", {kwh:.1f} kWh" if kwh else ""))
            except Exception:  # noqa: BLE001
                pass
        bw = self._mod(MODULE_GARDEN)
        if bw is not None and bw.mower():
            try:
                st = bw.stats()
                if st["week_hours"] or st["week_errors"]:
                    lines.append(f"🤖 Beetwerk: {st['week_hours']:.1f} Std. gemäht" + (f", {st['week_errors']} Fehler" if st["week_errors"] else ""))
            except Exception:  # noqa: BLE001
                pass
        ww = self._mod(MODULE_SECURITY)
        if ww is not None:
            try:
                st = ww.status()
                bits = []
                if st.get("bell") and st["bell"]["week"]:
                    bits.append(f"{st['bell']['week']}× geklingelt")
                if st.get("warnings"):
                    bits.append(f"{len(st['warnings'])} Warnung(en) aktiv")
                more = st.get("more") or {}
                wk = dt_util.utcnow().timestamp() - 7 * 86400
                net = (more.get("net") or {}).get("last") or {}
                if isinstance(net, dict) and (net.get("at") or 0) >= wk:
                    bits.append(f"Internet war {net.get('min') or 0:.0f} Min. weg")
                pw_ = (more.get("power") or {}).get("last") or {}
                if isinstance(pw_, dict) and (pw_.get("at") or 0) >= wk:
                    bits.append(f"Stromausfall ({pw_.get('min') or 0:.0f} Min.)")
                probs = more.get("problems") or []
                if probs:
                    bits.append(f"{len(probs)} Gerät(e) melden ein Problem: " + ", ".join(p["name"] for p in probs[:3]))
                if bits:
                    lines.append("🛡️ Wachwerk: " + ", ".join(bits))
            except Exception:  # noqa: BLE001
                pass
        pw = self._mod(MODULE_CLEAN)
        if pw is not None and pw.settings.get("pw_vacuum"):
            try:
                st = pw.status()
                wk = st.get("week") or {}
                bits = []
                if wk.get("runs"):
                    bits.append(f"{wk['runs']}× gesaugt, {wk.get('min', 0):.0f} Min." + (f", {wk['area']:.0f} m²" if wk.get("area") else "")
                                + (f", {wk['err']}× mit Fehler" if wk.get("err") else ""))
                left = [r["name"] for r in st.get("rooms") or [] if r.get("here") and not r.get("off") and r.get("st") in ("due", "over")]
                if left:
                    bits.append("liegen geblieben: " + ", ".join(left[:5]))
                soon = [c["label"] for c in st.get("consumables") or [] if c.get("hours") is not None and c["hours"] <= 20]
                if soon:
                    bits.append("bald fällig: " + ", ".join(soon))
                if bits:
                    lines.append("🧹 Putzwerk: " + " · ".join(bits))
            except Exception:  # noqa: BLE001
                pass
        dw = self._mod(MODULE_PRINT)
        if dw is not None and dw.settings.get("dw_printer"):
            try:
                now = dt_util.utcnow().timestamp()
                wk = [r for r in (dw._persist.get("runs") or []) if r.get("t", 0) >= now - 7 * 86400]
                bits = []
                if wk:
                    ok = sum(1 for r in wk if r.get("ok"))
                    kwh = sum(r.get("wh") or 0 for r in wk) / 1000
                    cost = sum((r.get("cost") or 0) + (r.get("fil") or 0) for r in wk)
                    bits.append(f"{len(wk)} {'Druck' if len(wk) == 1 else 'Drucke'}" + (f" ({len(wk) - ok} abgebrochen)" if ok < len(wk) else "")
                                + f", {sum(r.get('min') or 0 for r in wk) / 60:.1f} Std.".replace(".", ",")
                                + (f", {kwh:.1f} kWh".replace(".", ",") if kwh else "") + (f", {cost:.2f} €".replace(".", ",") if cost else ""))
                due = [m["label"] for m in dw._maint() if m["due"]]
                if due:
                    bits.append("Wartung fällig: " + ", ".join(due))
                if bits:
                    lines.append("🖨️ Druckwerk: " + " · ".join(bits))
            except Exception:  # noqa: BLE001
                pass
        ww = self._mod(MODULE_SECURITY)
        try:
            nm = (self.hass.data.get(DOMAIN) or {}).get(MODULE_NETWORK)
            if nm is not None:
                from . import netzwerk  # noqa: PLC0415
                nl = netzwerk.week_line({**nm._ww_persist(), **nm._persist}, dt_util.utcnow().timestamp())
                if nl:
                    lines.append(f"📶 Netzwerk: {nl}")
        except Exception:  # noqa: BLE001
            pass
        try:
            nw = self._mod(MODULE_NETWORK)
            ns = nw.nas_status() if nw is not None else None
            for n in (ns or {}).get("list") or []:
                bits = [f"{len(n['drives'])} Platten " + ("ok" if all(d["lvl"] in ("ok", "na") for d in n["drives"]) else "auffällig")] if n["drives"] else []
                bits += [f"{v['name']} {v['pct']:.0f} %" + (f" (voll in ~{v['eta']:.0f} Tagen)" if v.get("eta") is not None and v["eta"] <= 120 else "")
                         for v in n["volumes"] if v["pct"] is not None and (v["pct"] >= 80 or (v.get("eta") is not None and v["eta"] <= 120))]
                bits += [i["text"] for i in n["issues"] if not i["id"].startswith("vol:")]
                lines.append(f"🗄️ {n['name']}: " + (" · ".join(bits) or "alles in Ordnung"))
            b = (ns or {}).get("backup")
            if b and (b.get("failed") or b.get("missing") or (b.get("known") and not b.get("external"))):
                lines.append("💾 Backup: " + ("letztes fehlgeschlagen" if b.get("failed") else f"nicht angekommen auf {', '.join(b['missing'])}" if b.get("missing")
                                               else "liegt nur auf Home Assistant – Ziel auf dem NAS einrichten"))
        except Exception:  # noqa: BLE001
            pass
        sec = (ww._persist.get("sec") if ww is not None and ww.settings.get("ww_sec", True) else None) or {}
        bad = [i["title"] for i in sec.get("items") or [] if i.get("lvl") != "ok"]
        if bad:
            lines.append("🔐 Sicherheit: " + " · ".join(bad[:3]))
        ups = ((self.updates() or {}).get("items") or [])
        if ups:
            lines.append(f"🔄 Updates: {len(ups)} {'wartet' if len(ups) == 1 else 'warten'} – " + updates.summary_line(ups, 3))
        due = [t for t in self.tasks() if t.get("left") is not None and t["left"] <= 7]
        if due:
            lines.append("🔧 Wartung: " + ", ".join(t["name"] for t in due[:4]) + (f" und {len(due) - 4} weitere" if len(due) > 4 else ""))
        return {"title": "Wochenbericht", "text": "\n".join(lines) or "Eine ruhige Woche – nichts Besonderes.", "lines": lines}

    async def _async_energy_week(self) -> str | None:
        """Energie der letzten 7 Tage aus dem Energie-Dashboard: Solar, Netzbezug, Einspeisung."""
        try:
            from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
        except ImportError:
            return None
        try:
            prefs = (await async_get_manager(self.hass)).data or {}
            src = prefs.get("energy_sources") or []
            solar = [s["stat_energy_from"] for s in src if s.get("type") == "solar" and s.get("stat_energy_from")]
            grid_in = [f["stat_energy_from"] for s in src if s.get("type") == "grid" for f in s.get("flow_from") or [] if f.get("stat_energy_from")]
            grid_out = [f["stat_energy_to"] for s in src if s.get("type") == "grid" for f in s.get("flow_to") or [] if f.get("stat_energy_to")]
            ids = solar + grid_in + grid_out
            if not ids:
                return None
            end = dt_util.start_of_local_day()
            start = end - timedelta(days=7)
            stats = await geraet.async_stats(self.hass, ids, start, end, "day", {"change"})

            def total(group: list[str]) -> float:
                return sum((r.get("change") or 0) for sid in group for r in stats.get(sid) or [])

            sol, imp, exp = total(solar), total(grid_in), total(grid_out)
            parts = []
            if solar:
                parts.append(f"{sol:.0f} kWh Solar")
            parts.append(f"{imp:.0f} kWh Netzbezug")
            if grid_out:
                parts.append(f"{exp:.0f} kWh eingespeist")
            return "⚡ Kraftwerk: " + ", ".join(parts)
        except Exception:  # noqa: BLE001 - Energie-Dashboard nicht eingerichtet
            return None

    # ------------------------------------------------------------ Status
    def status(self) -> dict[str, Any]:
        return {
            "tasks": self.tasks(),
            "tickets": self._tk.status(),
            "history": (self._persist.get("history") or [])[:60],
            "costs": self.costs(),
            "dev_found": self.dev_found(),
            "templates": TASK_TEMPLATES,
            "weekly_sent": self._persist.get("weekly_sent"),
            "brief_last": self._persist.get("brief_last"),
            "eve_last": self._persist.get("eve_last"),
            "autos": getattr(self, "_autos", []),
            "autos_ignored": len(self._persist.get("auto_ignore") or []),
            "ai_entity": self.ai_entity(),
            "health": self._health_safe(),
            "host": getattr(self, "_host_info", None),
            "updates": self.updates(),
        }

    def _health_safe(self) -> dict[str, Any] | None:
        try:
            return self.health()
        except Exception:  # noqa: BLE001 - die Übersicht darf den Status nicht stören
            _LOGGER.debug("Geräte-Gesundheit nicht berechenbar", exc_info=True)
            return None
