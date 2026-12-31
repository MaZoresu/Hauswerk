"""Hauswerk-Kern: Einstellungen und Zustände, die für alle Module gelten.

Anwesenheit (Personen, Zone, Wartezeiten, Heimweg, Gäste), Urlaub (Schalter, Zeitraum, Kalender),
Wetter (mit Frost-Vorhersage), Benachrichtigungen aufs Handy (mit Ruhezeit), Darstellung,
Widgets der Startseite und Berechtigungen. Module (z. B. Heizwerk) lesen
`away`, `approaching`, `away_for` und `vacation` und melden sich mit `subscribe()` für Änderungen an.
"""
from __future__ import annotations

import re

from collections.abc import Callable
from datetime import date, timedelta
import asyncio
import logging
import time
from typing import Any

from homeassistant.const import EVENT_CALL_SERVICE, STATE_HOME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from .const import STATIC_URL
from .const import (
    CALENDAR_REFRESH,
    FORECAST_REFRESH,
    HOUSE_DEFAULTS,
    HOUSE_KEYS,
    HOUSE_STORAGE_KEY,
    NOTIFY_REPEAT,
)
from .log import Protokoll, log_settings
from .logic import MELDUNG_NOTE_KINDS, MELDUNG_STATUS_KINDS, distance_km, in_quiet_hours, meldung_stufe, rule_allows, is_vacation, keyword_match, keywords, vacation_period, with_emoji
from . import geraet


_LOGGER = logging.getLogger(__name__)
LIVE_MIN_GAP = 60       # Live-Kachel: Updates frühestens nach so vielen Sekunden (außer neue Phase/Titel)
LIVE_DAY_BUDGET = 350   # Live-Kacheln je App und UTC-Tag höchstens bis zu so vielen Pushes – die App erlaubt 500

RADIO_PLATFORMS = {"homematicip_local", "homematic", "homematicip_cloud"}
RADIO_CALLS_MAX = 5000

BAD_STATES = {STATE_UNAVAILABLE, STATE_UNKNOWN, None}
PROXIMITY_TREND = 15 * 60  # Sekunden: so lange gilt „kommt näher“ nach der letzten Annäherung
VACATION_KEYS = ("vacation_source", "vacation_calendar", "vacation_keywords")


_float = geraet.num  # gemeinsamer Zahl-Umwandler (geraet.py)


def _de(value: float) -> str:
    """Zahl mit einer Nachkommastelle und deutschem Komma."""
    return f"{value:.1f}".replace(".", ",")


def parse_when(value: Any):
    """Termin-Zeitpunkt aus einem Kalender: (lokale Zeit, ganztägig?)."""
    if value is None:
        return None, False
    text = str(value)
    if len(text) == 10:  # ganztägig: "2026-12-20"
        day = dt_util.parse_date(text)
        return (dt_util.start_of_local_day(day) if day else None), True
    when = dt_util.parse_datetime(text)
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=dt_util.get_default_time_zone())
    return (dt_util.as_local(when) if when else None), False


async def async_calendar_events(hass: HomeAssistant, entity_id: str, start, end) -> list[dict[str, Any]]:
    """Termine eines Kalenders über den Dienst calendar.get_events."""
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": entity_id, "start_date_time": start.isoformat(), "end_date_time": end.isoformat()},
        blocking=True,
        return_response=True,
    )
    return list(((response or {}).get(entity_id) or {}).get("events") or [])



MAINT_TASK_KEYS = ("bw_blades", "bw_wear_", "dw_mt:")  # Nachrichten, deren Aufgabe Wartung schon führt
MAINT_MOD_KEYS = ("dw_ams:", "maint:")                  # Wartungs-Meldungen: zählen bei Wartung, nicht im Modul
MELDUNG_TTL = 72 * 3600  # Sekunden: Meldung, die ihr Modul so lange nicht mehr bestätigt hat, gilt als erledigt
EXTRA_TTL = 30.0  # Sekunden: so lange gilt der Status eines Moduls, wenn es sich nicht selbst gemeldet hat

# Benachrichtigung → Modul (für das Logo in der Mitteilung)
KIND_MODULE = {
    "window": "heizwerk", "offline": "heizwerk", "frost": "heizwerk", "battery": "hauswerk", "cold": "heizwerk", "curve": "heizwerk", "childlock": "heizwerk", "vent": "heizwerk",
    "vent_done": "heizwerk", "vent_cold": "heizwerk", "boiler": "heizwerk", "boiler_alarm": "heizwerk", "storm": "rollwerk", "cover": "rollwerk", "light_away": "lichtwerk", "light_offline": "lichtwerk",
    "mower": "beetwerk", "mower_guard": "beetwerk", "mower_care": "beetwerk", "irrigation": "beetwerk", "irrigation_alarm": "beetwerk", "smoke": "wachwerk", "water": "wachwerk",
    "warn": "wachwerk", "door": "wachwerk", "detector": "wachwerk", "pollen": "wachwerk", "intruder": "wachwerk", "net": "netzwerk", "nas": "netzwerk", "outage": "wachwerk", "problem": "wachwerk", "fridge": "wachwerk", "frostout": "wachwerk", "uv": "wachwerk", "leave": "wachwerk", "bell": "wachwerk", "vacuum": "putzwerk", "vacuum_alarm": "putzwerk", "print": "druckwerk", "print_alarm": "druckwerk", "appliance": "kraftwerk", "power": "kraftwerk",
    "radio": "netzwerk", "maint": "hauswerk", "weekly": "hauswerk", "brief": "hauswerk", "waste": "hauswerk", "updates": "hauswerk",
}
MODULE_NAMES = {"heizwerk": "Heizwerk", "rollwerk": "Rollwerk", "kraftwerk": "Kraftwerk", "lichtwerk": "Lichtwerk",
                "beetwerk": "Beetwerk", "wachwerk": "Wachwerk", "putzwerk": "Putzwerk", "druckwerk": "Druckwerk", "netzwerk": "Netzwerk", "hauswerk": "Hauswerk"}
MODULE_MDI = {"heizwerk": "mdi:radiator", "rollwerk": "mdi:window-shutter", "kraftwerk": "mdi:lightning-bolt",
              "lichtwerk": "mdi:lightbulb", "beetwerk": "mdi:sprout", "wachwerk": "mdi:shield-home", "putzwerk": "mdi:robot-vacuum", "druckwerk": "mdi:printer-3d", "netzwerk": "mdi:lan", "hauswerk": "mdi:home-automation"}

class Haus:
    """Zentrale Einstellungen und Hauszustände von Hauswerk."""

    def __init__(self, hass: HomeAssistant, log: Protokoll) -> None:
        self.hass = hass
        self.log = log
        self._store: Store = Store(hass, 1, HOUSE_STORAGE_KEY)
        self.settings: dict[str, Any] = dict(HOUSE_DEFAULTS)
        # Zustände für die Module
        self.away = False
        self.approaching = False
        self.homeward: dict[str, tuple[float, bool, float]] = {}   # je Entfernungs-Sensor: (km, kommt näher, seit)
        self.homeward_extra: list[str] = []                         # weitere Sensoren (z. B. Heizwerk › Proximity-Geräte)
        self.away_for = 0.0  # Sekunden, seit die letzte Person gegangen ist
        self._prox: dict[str, tuple[float, float]] = {}  # Entfernungs-Sensor -> (letzter Abstand km, Zeit der letzten Annäherung)
        self._dir_ids: dict[str, str | None] = {}         # Entfernungs-Sensor -> Bewegungs-Sensor der Integration „Nähe“
        self.vacation = False
        # Arbeitstage aus dem Kalender der Integration „Arbeitstag“ (ISO-Daten, von/bis gelesen)
        self._workdays: set[str] = set()
        self._wd_range: tuple[str, str] | None = None
        self._wd_at = 0.0
        self._wd_error: str | None = None
        # Müllabholung der nächsten zwei Wochen: [{"date": ISO, "type": Abfallart, "cal": calendar.*}]
        self._waste: list[dict] = []
        self._waste_at = 0.0
        self._waste_error: str | None = None
        # Urlaub aus dem Kalender
        self._cal_vacation = False
        self._cal_events: list[dict[str, Any]] = []
        self._cal_error: str | None = None
        self._cal_at = 0.0
        self._flags: dict[str, Any] = {}
        # Benachrichtigungen: zuletzt gesendet je Schlüssel, in der Ruhezeit zurückgehalten, gerade aktuell
        self._sent: dict[str, float] = {}
        self._queued: dict[str, tuple] = {}
        self._recent: dict[tuple, float] = {}
        self.notify_health: dict[str, dict] = {}   # Kanal → letzte Zustellung {ok, at, error}
        self.notify_hist: list[dict] = []          # letzte Nachrichten {at, title, message, kind, how, channels}
        # Knöpfe in Nachrichten (Home-Assistant-App): Token → Aktion; Gesehen/Später je Anlass
        self._actions: dict[str, dict] = {}
        self._acked: dict[str, float] = {}         # Anlass gesehen – bis er erledigt ist (clear) nicht erneut
        self._hold: dict[str, float] = {}          # Anlass ruht bis … – auch wenn er zwischendurch erledigt war (z. B. Heizkörper entlüftet)
        self._live: dict[str, dict] = {}            # laufende Live-Kacheln: key → Tag, Kanäle, letzter Inhalt
        self._snooze: dict[str, float] = {}        # Anlass später erinnern – bis Zeitpunkt nicht senden
        self._frost_day: str | None = None         # Frostwarnung heute schon gesendet (bei fester Uhrzeit)
        self._frost_msg: str | None = None
        self.action_handlers: dict[str, Any] = {}  # Name → async (data, by) – von den Modulen eingetragen
        self._bundle: dict[str, dict] = {}         # Kanal → {last, items, timer}  # (Kanal, Titel, Text) → gesendet um: gegen Doppel nach Neuladen o. Ä.
        self._active: set[str] = set()
        self._mel: dict[str, dict] = {}    # Meldungsliste: offene Probleme aller Module {key: {mod, kind, stufe, title, message, at, seen}}
        self._bell: dict[str, dict] = {}   # Hauswerk-Glocke: offene Nachrichten {key: {at, title, message, kind, room, actions}}
        # Wettervorhersage (Frost)
        self._fc_at = 0.0
        self.hourly: list[dict[str, Any]] = []  # Stunden-Vorhersage fürs Lüften (beste Lüftzeit)
        self.daily: list[dict[str, Any]] = []   # Tagesvorhersage (Gießplan der Woche)
        self.frost_low: float | None = None
        self.frost_day: str | None = None
        # Funk-Auslastung (Duty Cycle): gefundene Sensoren und aktueller Zustand
        self._radio_found: list[str] = []
        self._radio_at = 0.0
        self.radio_level: float | None = None
        self.radio_entity: str | None = None
        self.radio_busy = False
        # Wer funkt: Befehle an Funk-Geräte (Homematic) mit Herkunft, Verlauf der Auslastung, unbestätigte Sollwerte
        self._radio_calls: list[tuple[float, str, str]] = []
        self._radio_platform: dict[str, bool] = {}
        self._radio_trend: list[tuple[float, float]] = []
        # Funk-Wächter: Ergebnis, seit wann ein Hinweis besteht, Geräte-Scan (alle 5 Min.)
        self.radio_watch: dict[str, Any] = {}
        self._rw_since: dict[str, float] = {}
        self._rw_dev: tuple[float, list, list] = (0.0, [], [])
        self._rw_at = 0.0
        self._own_ctx: dict[str, tuple[float, str]] = {}
        self._parent_label: dict[str, str] = {}
        self.radio_retry: dict[str, dict[str, Any]] = {}
        self._listeners: set[Callable[[], None]] = set()
        self.extra_status: dict[str, Callable[[], Any]] = {}  # weitere Module (z. B. Kraftwerk-Geräte)
        # Status der Module zwischengespeichert: neu nur, wenn das Modul sich gemeldet hat (push_status) oder nach EXTRA_TTL
        self._extra_cache: dict[str, tuple[float, Any]] = {}
        self._extra_dirty: set[str] = set()
        self._unsubs: list[Callable[[], None]] = []
        self._state_unsub: Callable[[], None] | None = None

    # ------------------------------------------------------------ Speicher
    async def async_load(self, legacy: dict[str, Any] | None = None) -> None:
        """Laden; beim ersten Start die zentralen Einstellungen aus dem Speicher von Heizwerk übernehmen."""
        stored = await self._store.async_load()
        if stored is None:
            taken = {k: v for k, v in (legacy or {}).items() if k in HOUSE_KEYS or k == "proximity_km"}
            stored = {"settings": taken}
            if taken:
                _LOGGER.info("Übernehme zentrale Einstellungen (%s) aus Heizwerk", ", ".join(sorted(taken)))
        current = dict(stored.get("settings") or {})
        # Später in den Kern gewanderte Einstellungen (z. B. Feiertage) aus Heizwerk nachholen
        for key, value in (legacy or {}).items():
            if key in HOUSE_KEYS and key not in current:
                current[key] = value
        self.settings.update(current)
        # Heimweg-Grenze früher in Kilometern, jetzt in Metern
        old_km = self.settings.pop("proximity_km", None)
        if old_km and not self.settings.get("proximity_m"):
            self.settings["proximity_m"] = float(old_km) * 1000
        # Termin-Kalender früher nur für den Bildschirmschoner, jetzt zentral
        old_cals = self.settings.pop("tablet_calendars", None)
        if old_cals and not self.settings.get("calendars"):
            self.settings["calendars"] = list(old_cals)
        self._waste_new = "waste_calendars" not in current  # Müllabholung einmalig erkennen (async_start)
        # Benachrichtigungen: alte Auswahl (Apps + Home Assistant) als Kanäle übernehmen
        if self.settings.get("notify_channels") is None:
            self.settings["notify_channels"] = [f"svc:{t}" for t in self.settings.get("notify_targets") or []] + (
                ["ha"] if self.settings.get("notify_ha") else [])
        self.settings = {k: v for k, v in self.settings.items() if k in HOUSE_KEYS}
        self.notify_health = stored.get("notify_health") or {}
        self.notify_hist = stored.get("notify_hist") or []
        now = dt_util.utcnow().timestamp()
        self._actions = {k: v for k, v in (stored.get("notify_actions") or {}).items() if v.get("exp", 0) > now}
        self._acked = dict(stored.get("notify_acked") or {})
        self._bell = {k: v for k, v in (stored.get("bell") or {}).items() if isinstance(v, dict)}
        self._mel = {k: v for k, v in (stored.get("meldungen") or {}).items() if isinstance(v, dict) and now - v.get("seen", 0) < MELDUNG_TTL
                     and not k.startswith(MAINT_TASK_KEYS) and v.get("kind") not in MELDUNG_STATUS_KINDS}  # Wartung (Messer, Druckstunden) steht als Aufgabe unter Wartung
        # Hauswerk-Glocke als Kanal: einmalig zu den Standard-Kanälen und allen eigenen Auswahlen je Anlass
        if not self.settings.get("notify_bell_init"):
            self.settings["notify_bell_init"] = True
            if "bell" not in (self.settings.get("notify_channels") or []):
                self.settings["notify_channels"] = [*(self.settings.get("notify_channels") or []), "bell"]
            self.settings["notify_routes"] = {k: (v if "bell" in v or not v else [*v, "bell"]) for k, v in (self.settings.get("notify_routes") or {}).items()}
        # Quittiert (Tablet, Handy, Panel): gilt für alle Geräte bis Mitternacht {day, keys: {key: {by, dev, at, title}}}
        self.board_ack: dict[str, Any] = stored.get("board_ack") or {"day": "", "keys": {}}
        # Tagesablauf: heute übersprungene Schritte der Module {day, keys: {key: {by, at, title}}}
        self.plan_skip: dict[str, Any] = stored.get("plan_skip") or {"day": "", "keys": {}}
        self._sent_title: dict[str, str] = dict(stored.get("notify_titles") or {})
        # Wiederholsperre übersteht den Neustart – sonst kommt z. B. „nicht erreichbar“ nach jedem Neustart erneut
        self._sent = {k: v for k, v in (stored.get("notify_sent") or {}).items() if now - v < NOTIFY_REPEAT}
        self._snooze = {k: v for k, v in (stored.get("notify_snooze") or {}).items() if v > now}
        self._hold = {k: v for k, v in (stored.get("notify_hold") or {}).items() if v > now}
        self._live = {k: v for k, v in (stored.get("live") or {}).items() if now - v.get("t0", 0) < 8 * 3600}
        self._frost_day = stored.get("frost_day")
        self._pushes = stored.get("pushes") or {}
        await self._store.async_save(self._data())

    def _data(self) -> dict:
        return {"settings": self.settings, "notify_health": self.notify_health, "notify_hist": self.notify_hist[-40:],
                "notify_actions": self._actions, "notify_acked": self._acked, "notify_sent": self._sent, "board_ack": getattr(self, "board_ack", {}), "plan_skip": getattr(self, "plan_skip", {}), "notify_titles": getattr(self, "_sent_title", {}), "notify_snooze": self._snooze, "notify_hold": self._hold, "frost_day": self._frost_day,
                "live": getattr(self, "_live", {}), "pushes": getattr(self, "_pushes", {}), "bell": getattr(self, "_bell", {}), "meldungen": getattr(self, "_mel", {})}

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 2)

    # ------------------------------------------------------------ Lebenszyklus
    async def async_start(self) -> None:
        self._stopped_lag = False
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        self._lag_probe()
        bus = getattr(self.hass, "bus", None)
        if bus is not None and hasattr(bus, "async_listen"):
            self._unsubs.append(bus.async_listen("mobile_app_notification_action", self._on_notify_action))
            self._unsubs.append(bus.async_listen("mobile_app_notification_cleared", self._on_notify_cleared))
        self._unsubs.append(self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._on_radio_call))
        self._track()
        self._find_workday_calendar()
        self._find_waste_calendars()
        await self._async_refresh_calendar(force=True)
        await self._async_refresh_workdays(force=True)
        await self._async_refresh_waste(force=True)
        await self._async_refresh_forecast(force=True)
        self.update()

    async def async_stop(self) -> None:
        self._stopped_lag = True
        if getattr(self, "_push_handle", None):
            self._push_handle()
            self._push_handle = None
        self._push_cb = None
        if getattr(self, "_lag_handle", None):
            self._lag_handle.cancel()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        await self._store.async_save({"settings": self.settings})

    def _track(self) -> None:
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        ids = set(self.settings.get("persons") or []) | set(self.settings.get("proximity_sensors") or [])
        for key in ("home_zone", "outside_sensor"):
            if self.settings.get(key):
                ids.add(self.settings[key])
        if ids:
            self._state_unsub = async_track_state_change_event(self.hass, sorted(ids), self._on_change)

    @callback
    def _on_change(self, event: Event) -> None:
        if event.data["entity_id"] in (self.settings.get("persons") or []):
            # Nach den Wartezeiten noch einmal prüfen
            for key in ("away_delay", "arrive_delay"):
                delay = int(self.settings.get(key) or 0) * 60
                if delay:
                    async_call_later(self.hass, delay + 1, self._async_later)
        self._notify()

    async def _async_later(self, _now=None) -> None:
        self._notify()

    @perf.timed("haus.minute")
    async def _async_tick(self, _now=None) -> None:
        before = (self.away, self.approaching, self.vacation)
        # Kalender und Vorhersage warten auf andere Integrationen (z. B. Google): höchstens 2 s – braucht eine Abfrage länger,
        # läuft sie im Hintergrund fertig und hält die Minute nicht auf (vorher bis zu 7 s)
        task = getattr(self, "_ext_task", None)
        if task is None or task.done():
            task = self._ext_task = self.hass.async_create_task(self._async_refresh_external())
        self._ext_late = False
        try:
            await asyncio.wait_for(asyncio.shield(task), 2)
        except asyncio.TimeoutError:
            self._ext_late = True  # fertig im Hintergrund – dann Hauszustand nachziehen
        self._waste_remind()
        self._frost_send()
        self._flush_queue()
        self.update_radio()
        self.update()
        if (self.away, self.approaching, self.vacation) != before:
            self._notify(update=False)

    async def _async_refresh_external(self) -> None:
        """Urlaubs-, Arbeitstage- und Müllkalender, Wettervorhersage – getrennt gemessen. Ändert sich dadurch der
        Hauszustand erst nach der Minute (Hintergrund), wird gleich nachgezogen."""
        before = (self.away, self.approaching, self.vacation)
        with perf.timer("haus.urlaubskalender"):
            await self._async_refresh_calendar()
        with perf.timer("haus.arbeitstage"):
            await self._async_refresh_workdays()
        if getattr(self, "_waste_new", False):
            self._find_waste_calendars()
        with perf.timer("haus.muellkalender"):
            await self._async_refresh_waste()
        with perf.timer("haus.vorhersage"):
            await self._async_refresh_forecast()
        if getattr(self, "_ext_late", False) and (self.away, self.approaching, self.vacation) != before:
            self.update()
            self._notify(update=False)

    # ------------------------------------------------------------ Panel sofort aktualisieren
    def set_push(self, cb: Callable[[], None]) -> None:
        """Heizwerk schickt den gemeinsamen Status ans Panel (Räume, Wachwerk, Beetwerk, Wartung, Putzwerk …)."""
        self._push_cb = cb

    @callback
    def push_status(self, module: str | None = None) -> None:
        """Ein Modul hat sich geändert (Tür auf, Mäher fährt, Aufgabe erledigt): Status nach 1 s ans Panel –
        mehrere Änderungen in dieser Sekunde ergeben eine Meldung. Ohne das kam der neue Stand erst mit dem Minutentakt.
        Mit ``module`` wird nur dessen Status neu berechnet (die anderen kommen aus dem Zwischenspeicher)."""
        self.status_dirty(module)
        if getattr(self, "_push_cb", None) is None or getattr(self, "_push_handle", None) is not None:
            return

        @callback
        def fire(_now=None) -> None:
            self._push_handle = None
            try:
                self._push_cb()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Status ans Panel fehlgeschlagen", exc_info=True)

        self._push_handle = async_call_later(self.hass, 1, fire)

    # ------------------------------------------------------------ Module benachrichtigen
    @callback
    def subscribe(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Ein Modul meldet sich für Änderungen an (Anwesenheit, Urlaub, Einstellungen)."""
        self._listeners.add(cb)

        @callback
        def unsub() -> None:
            self._listeners.discard(cb)

        return unsub

    @callback
    def _notify(self, update: bool = True) -> None:
        if update:
            self.update()
        for cb in list(self._listeners):
            cb()

    # ------------------------------------------------------------ Einstellungen
    async def async_save_settings(self, settings: dict[str, Any], by: str | None = None) -> None:
        settings = {k: v for k, v in settings.items() if k in HOUSE_KEYS}
        if "vacation_periods" in settings:  # abgelaufene weg, nach Beginn sortiert
            today = dt_util.now().date().isoformat()
            settings["vacation_periods"] = sorted((dict(p) for p in settings["vacation_periods"] or [] if p.get("to") and p["to"] >= today and p.get("from") and p["from"] <= p["to"]),
                                                  key=lambda p: p["from"])
        if ("notify_targets" in settings or "notify_ha" in settings) and "notify_channels" not in settings:
            # alte Auswahl (Apps, Home Assistant) – z. B. aus einem noch nicht neu geladenen Panel – in die Kanäle übernehmen
            targets = settings.get("notify_targets", self.settings.get("notify_targets")) or []
            ha = settings.get("notify_ha", self.settings.get("notify_ha"))
            keep = [c for c in self.settings.get("notify_channels") or [] if not c.startswith("svc:") and c != "ha"]
            settings["notify_channels"] = [f"svc:{t}" for t in targets] + (["ha"] if ha else []) + keep
        changed = [k for k, v in settings.items() if self.settings.get(k) != v]
        if not changed:
            return
        log_settings(self.log, settings, changed, by, old=self.settings)
        self.settings.update(settings)
        self._save()
        self._track()
        if any(k in settings for k in VACATION_KEYS):
            await self._async_refresh_calendar(force=True)
        if "workday_calendar" in settings:
            await self._async_refresh_workdays(force=True)
        if any(k in settings for k in ("waste_calendars", "waste_hidden", "waste_remind")):
            await self._async_refresh_waste(force=True)
            self._waste_remind()
        self._notify()

    # ------------------------------------------------------------ Anwesenheit
    def home_state(self) -> str:
        """Zustand einer Person, die in der gewählten Wohnungs-Zone ist („home“ oder der Zonenname)."""
        zone = self.settings.get("home_zone") or "zone.home"
        if zone == "zone.home":
            return STATE_HOME
        state = self.hass.states.get(zone)
        return state.name if state is not None else STATE_HOME

    def _name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return state.name if state is not None else entity_id

    def presence_why(self) -> str:
        """Kurze Begründung für das Protokoll."""
        if self.settings.get("presence_force") == "away":
            return "von Hand auf Abwesend gesetzt"
        if self.settings.get("guest"):
            return "Gäste-Modus"
        home = [
            self._name(p)
            for p in self.settings.get("persons") or []
            if (s := self.hass.states.get(p)) is not None and s.state == self.home_state()
        ]
        return f"Zu Hause: {', '.join(home)}" if home else "Alle Personen unterwegs"

    def _is_away(self) -> bool:
        """Abwesenheit mit Wartezeit beim Gehen und beim Heimkommen, Gästen und Heimweg."""
        self.approaching = False
        self.away_for = 0.0
        if self.settings.get("presence_force") == "away":
            return True
        if self.settings.get("guest"):
            return False
        persons = self.settings.get("persons") or []
        known = [s for s in (self.hass.states.get(p) for p in persons) if s is not None and s.state not in BAD_STATES]
        if not known:
            return False
        now = dt_util.utcnow().timestamp()
        home_state = self.home_state()
        home = [s for s in known if s.state == home_state]
        if home:
            # Erst nach der Wartezeit beim Heimkommen wieder „zu Hause“
            # (es zählt die Person, die schon am längsten da ist).
            arrive = int(self.settings.get("arrive_delay") or 0) * 60
            longest = max(now - s.last_changed.timestamp() for s in home)
            return self.away and longest < arrive
        delay = int(self.settings.get("away_delay") or 0) * 60
        last_left = max(s.last_changed.timestamp() for s in known)
        away = now - last_left >= delay
        self.away_for = now - last_left
        self._update_homeward()
        if away and self._near_home():
            self.approaching = True
            return False
        return away

    def _update_homeward(self) -> None:
        """Abstand und Richtung je Entfernungs-Sensor (für „näher als“ und fürs Vorheizen auf dem Heimweg)."""
        now = dt_util.utcnow().timestamp()
        out: dict[str, tuple[float, bool, float]] = {}
        for entity_id in dict.fromkeys([*(self.settings.get("proximity_sensors") or []), *self.homeward_extra]):
            state = self.hass.states.get(entity_id)
            if state is None or state.state in BAD_STATES:
                continue
            km = distance_km(_float(state.state), state.attributes.get("unit_of_measurement"))
            if km is None:
                continue
            last = self._prox.get(entity_id)
            if last is None or km < last[0] - 0.05:
                drop = now if last is not None else 0.0
            else:
                drop = last[1]
            self._prox[entity_id] = (km, drop)
            direction = self._direction(entity_id)
            towards = direction == "towards" if direction is not None else bool(drop and now - drop <= PROXIMITY_TREND)
            prev = self.homeward.get(entity_id)
            since = prev[2] if prev and prev[1] and towards else now
            out[entity_id] = (km, towards, since)
        self.homeward = out

    def homeward_within(self, km: float | None, sensors: list[str] | None = None, hold_s: float = 0) -> float | None:
        """Kommt jemand näher, höchstens km entfernt (None = egal wie weit), seit mindestens hold_s Sekunden?
        sensors: nur diese Entfernungs-Sensoren (None = alle bekannten). → kleinster Abstand in km, sonst None."""
        now = dt_util.utcnow().timestamp()
        hits = [d for eid, (d, towards, since) in self.homeward.items()
                if towards and (sensors is None or eid in sensors) and (km is None or d <= km) and now - since >= hold_s]
        return min(hits) if hits else None

    def proximity_sensors_of(self, devices: list[str]) -> list[str]:
        """Entfernungs-Sensoren der gewählten Geräte der Integration „Nähe“ (Proximity)."""
        if not devices:
            return []
        try:
            reg = er.async_get(self.hass)
            out = []
            for dev in devices:
                for e in er.async_entries_for_device(reg, dev):
                    if e.domain != "sensor" or getattr(e, "disabled_by", None):
                        continue
                    uid = getattr(e, "unique_id", None) or ""
                    st = self.hass.states.get(e.entity_id)
                    if "dist_to_zone" in uid or (st is not None and st.attributes.get("device_class") == "distance"):
                        out.append(e.entity_id)
            return out
        except Exception:  # noqa: BLE001 - Register nicht verfügbar
            return []

    def _near_home(self) -> bool:
        """Auf dem Heimweg: näher als die Grenze UND unterwegs zur Wohnung.

        Wer in der Nähe ist, aber steht (z. B. Arbeit oder Einkauf um die Ecke), zählt nicht –
        sonst würde die Abwesenheit nie greifen. Die Richtung kommt aus dem Bewegungs-Sensor der
        Integration „Nähe“ (gleiches Gerät), sonst daraus, ob der Abstand in den letzten 15 Minuten kleiner wurde.
        """
        limit_km = float(self.settings.get("proximity_m") or 0) / 1000
        if limit_km <= 0:
            return False
        return self.homeward_within(limit_km) is not None

    def _direction(self, entity_id: str) -> str | None:
        """Bewegungsrichtung zum Entfernungs-Sensor („towards“, „away_from“, „stationary“, „arrived“) oder None."""
        if entity_id not in self._dir_ids:
            found = None
            try:
                reg = er.async_get(self.hass)
                entry = reg.async_get(entity_id)
                uid = getattr(entry, "unique_id", None) or ""
                if entry is not None and entry.device_id and "dist_to_zone" in uid:
                    want = uid.replace("dist_to_zone", "dir_of_travel")
                    found = next((e.entity_id for e in er.async_entries_for_device(reg, entry.device_id)
                                  if getattr(e, "unique_id", None) == want), None)
            except Exception:  # noqa: BLE001 - Register nicht verfügbar: Abstand-Trend nutzen
                found = None
            self._dir_ids[entity_id] = found
        dir_id = self._dir_ids[entity_id]
        state = self.hass.states.get(dir_id) if dir_id else None
        if state is None or state.state not in ("towards", "away_from", "stationary", "arrived"):
            return None
        return state.state

    def _flip(self, key: str, value: Any, on: str | None, off: str | None, why: str | None = None) -> None:
        """Wechsel protokollieren (nicht beim ersten Durchlauf nach dem Start)."""
        old = self._flags.get(key)
        self._flags[key] = value
        if old is None or old == value:
            return
        message = on if value else off
        if message:
            self.log.add("presence", message, why)

    @callback
    def update(self) -> None:
        """Anwesenheit und Urlaub neu bestimmen (wird von den Modulen vor jeder Regelung aufgerufen)."""
        self.away = self._is_away()
        self.vacation = is_vacation(self.settings, dt_util.now().date().isoformat(), self._cal_vacation)
        self._flip("away", self.away, "Niemand mehr zu Hause – abwesend", "Wieder jemand zu Hause", self.presence_why())
        self._flip("approaching", self.approaching, "Jemand ist auf dem Heimweg", None,
                   f"näher als {float(self.settings.get('proximity_m') or 0):.0f} m")
        self._flip("vacation", self.vacation, "Urlaub beginnt", "Urlaub endet", self.vacation_why())

    def vacation_why(self) -> str:
        """Woher der Urlaub kommt: Schalter, eigener Zeitraum (mit Name) oder Quelle."""
        if self.settings.get("vacation"):
            return "Schalter Urlaub"
        vp = vacation_period(self.settings, dt_util.now().date().isoformat())
        if vp:
            return f"eigener Zeitraum „{vp['name']}“" if vp.get("name") else "eigener Zeitraum"
        return {"calendar": "laut Kalender", "period": "laut Zeitraum"}.get(self.settings.get("vacation_source") or "period", "")

    # ------------------------------------------------------------ Urlaub aus dem Kalender
    async def _async_refresh_calendar(self, force: bool = False) -> None:
        """Urlaubskalender lesen: läuft ein passender Termin, und welche kommen als Nächstes."""
        now_ts = dt_util.utcnow().timestamp()
        if not force and now_ts - self._cal_at < CALENDAR_REFRESH:
            return
        self._cal_at = now_ts
        cal = self.settings.get("vacation_calendar")
        if (self.settings.get("vacation_source") or "period") != "calendar" or not cal:
            self._cal_vacation, self._cal_events, self._cal_error = False, [], None
            return
        now = dt_util.now()
        try:
            events = await async_calendar_events(self.hass, cal, now - timedelta(days=1), now + timedelta(days=120))
        except Exception as err:  # noqa: BLE001 - Kalender weg/defekt: letzten Stand behalten
            self._cal_error = str(err) or type(err).__name__
            _LOGGER.warning("Urlaubskalender %s nicht lesbar: %s", cal, err)
            return
        words = keywords(self.settings.get("vacation_keywords"))
        active, upcoming = False, []
        for ev in events:
            if not keyword_match(ev.get("summary"), words):
                continue
            start, _ = parse_when(ev.get("start"))
            end, _ = parse_when(ev.get("end"))
            if start is None or end is None or end <= now:
                continue
            if start <= now:
                active = True
            upcoming.append({"summary": ev.get("summary"), "start": start.isoformat(), "end": end.isoformat()})
        upcoming.sort(key=lambda e: e["start"])
        self._cal_vacation, self._cal_events, self._cal_error = active, upcoming[:5], None

    # ------------------------------------------------------------ Arbeitstage
    def _find_workday_calendar(self) -> None:
        """Ist nur der Arbeitstag-Sensor gewählt, den Kalender derselben Integration übernehmen (gibt es seit HA 2025)."""
        sensor = self.settings.get("workday_entity")
        if self.settings.get("workday_calendar") or not sensor:
            return
        reg = er.async_get(self.hass)
        entry = reg.async_get(sensor)
        if entry is None or not entry.config_entry_id:
            return
        cal = next((e.entity_id for e in er.async_entries_for_config_entry(reg, entry.config_entry_id)
                    if e.domain == "calendar" and not e.disabled_by), None)
        if cal:
            self.settings["workday_calendar"] = cal
            self._save()
            self.log.add("settings", "Arbeitstage-Kalender übernommen", f"{self._name(cal)} – gehört zu {self._name(sensor)}")

    async def _async_refresh_workdays(self, force: bool = False) -> None:
        """Arbeitstage der nächsten zwei Wochen aus dem Kalender (jeder Arbeitstag ist ein ganztägiger Termin)."""
        now_ts = dt_util.utcnow().timestamp()
        cal = self.settings.get("workday_calendar")
        today = dt_util.now().date()
        stale = self._wd_range is None or self._wd_range[0] != today.isoformat()
        if not force and not stale and now_ts - self._wd_at < 3600:
            return
        self._wd_at = now_ts
        if not cal:
            self._workdays, self._wd_range, self._wd_error = set(), None, None
            return
        start = dt_util.start_of_local_day(today)
        end = start + timedelta(days=15)
        try:
            events = await async_calendar_events(self.hass, cal, start, end)
        except Exception as err:  # noqa: BLE001 - Kalender weg/defekt: Sensor gilt weiter
            self._wd_error = str(err) or type(err).__name__
            _LOGGER.warning("Arbeitstage-Kalender %s nicht lesbar: %s", cal, err)
            return
        days: set[str] = set()
        for ev in events:
            begin, _ = parse_when(ev.get("start"))
            finish, _ = parse_when(ev.get("end"))
            if begin is None:
                continue
            day = begin.date()
            last = (finish - timedelta(seconds=1)).date() if finish is not None and finish > begin else day
            while day <= last:
                days.add(day.isoformat())
                day += timedelta(days=1)
        self._workdays = days
        self._wd_range = (today.isoformat(), (today + timedelta(days=14)).isoformat())
        self._wd_error = None

    # ------------------------------------------------------------ Müllabholung
    def _find_waste_calendars(self) -> None:
        """Einmalig: Kalender von Waste Collection Schedule (oder mit Müll/Abfall im Namen) zur Müllabholung nehmen."""
        if not getattr(self, "_waste_new", False):
            return
        reg = er.async_get(self.hass)
        found = []
        for state in self.hass.states.async_all("calendar"):
            entry = reg.async_get(state.entity_id)
            text = f"{state.entity_id} {state.attributes.get('friendly_name', '')}".lower()
            if (getattr(entry, "platform", None) == "waste_collection_schedule") or any(
                    w in text for w in ("waste", "abfall", "müll", "muell", "abfuhr")):
                found.append(state.entity_id)
        # Kalender-Integrationen laden nach dem Start: bis zu 15 Minuten weiter suchen, dann „keine“ merken
        self._waste_tries = getattr(self, "_waste_tries", 0) + 1
        if not found and self._waste_tries < 15:
            return
        self._waste_new = False
        self.settings["waste_calendars"] = found
        if found:
            self.settings["calendars"] = [c for c in self.settings.get("calendars") or [] if c not in found]
            self.log.add("settings", "Müllabholung erkannt", ", ".join(self._name(c) for c in found))
        self._save()

    async def _async_refresh_waste(self, force: bool = False) -> None:
        """Abholtermine der nächsten zwei Wochen aus den Müll-Kalendern (stündlich und bei Tageswechsel)."""
        now_ts = dt_util.utcnow().timestamp()
        today = dt_util.now().date().isoformat()
        stale = not self._waste or self._waste[0]["date"] < today
        if not force and not stale and now_ts - self._waste_at < 3600:
            return
        self._waste_at = now_ts
        cals = self.settings.get("waste_calendars") or []
        start = dt_util.start_of_local_day(dt_util.now().date())
        end = start + timedelta(days=15)
        out, errors = [], []
        for cal in cals:
            try:
                events = await async_calendar_events(self.hass, cal, start, end)
            except Exception as err:  # noqa: BLE001 - ein defekter Kalender soll die anderen nicht stören
                errors.append(f"{self._name(cal)}: {err or type(err).__name__}")
                continue
            for ev in events:
                begin, _ = parse_when(ev.get("start"))
                kind = str(ev.get("summary") or "Abfall").strip()
                if begin is None or begin.date().isoformat() < today:
                    continue
                out.append({"date": begin.date().isoformat(), "type": kind, "cal": cal})
        self._waste = sorted(out, key=lambda e: (e["date"], e["type"]))
        self._waste_error = "; ".join(errors) or None

    def waste(self) -> list[dict]:
        """Kommende Abholungen ohne ausgeblendete Abfallarten."""
        hidden = {h.lower() for h in self.settings.get("waste_hidden") or []}
        return [e for e in self._waste if e["type"].lower() not in hidden]

    def waste_due(self) -> dict | None:
        """Gerade dran: am Vorabend ab der Erinnerungszeit (morgen) und am Abholtag bis 10 Uhr (heute)."""
        remind = self.settings.get("waste_remind")
        if not remind:
            return None
        now = dt_util.now()
        minute = now.hour * 60 + now.minute
        today = now.date()
        h, m = (int(x) for x in str(remind).split(":")[:2])
        if minute >= h * 60 + m:
            day, when = today + timedelta(days=1), "morgen"
        elif minute < 600:
            day, when = today, "heute"
        else:
            return None
        types = [e["type"] for e in self.waste() if e["date"] == day.isoformat()]
        return {"date": day.isoformat(), "when": when, "types": list(dict.fromkeys(types))} if types else None

    @callback
    def _waste_remind(self) -> None:
        """Erinnerung aufs Handy am Vorabend (einmal je Abholtag), erledigt nach der Abholung."""
        due = self.waste_due()
        key = f"waste_{due['date']}" if due and due["when"] == "morgen" else None
        for old in [k for k in self._active if k.startswith("waste_") and k != key]:
            self.clear(old)
        if key:
            self.notify(key, "waste", "Morgen Müllabfuhr", f"{', '.join(due['types'])} – Tonne heute Abend rausstellen.",
                        actions=[{"title": "Erledigt", "do": "ack"}])

    def is_workday(self, day: date | None = None) -> bool | None:
        """Ist der Tag ein Arbeitstag? Aus dem Kalender (auch künftige Tage), heute sonst aus dem Sensor; None = unbekannt."""
        today = dt_util.now().date()
        day = day or today
        if self._wd_range and self._wd_range[0] <= day.isoformat() <= self._wd_range[1]:
            return day.isoformat() in self._workdays
        if day == today:
            state = self.hass.states.get(self.settings.get("workday_entity") or "")
            if state is not None and state.state in ("on", "off"):
                return state.state == "on"
        return None

    def workday_source(self) -> str | None:
        """Woher Hauswerk die Arbeitstage kennt (für Protokoll und Anzeige)."""
        if self._wd_range and self.settings.get("workday_calendar"):
            return self._name(self.settings["workday_calendar"])
        return self._name(self.settings["workday_entity"]) if self.settings.get("workday_entity") else None

    def free_days(self, days: int = 14) -> list[str]:
        """Freie Werktage (Feiertage, Brückentage …) der nächsten Tage – Mo–Fr, aber kein Arbeitstag."""
        today = dt_util.now().date()
        out = []
        for k in range(days):
            day = today + timedelta(days=k)
            if day.weekday() < 5 and self.is_workday(day) is False:
                out.append(day.isoformat())
        return out

    # ------------------------------------------------------------ Benachrichtigungen
    def _quiet(self) -> bool:
        if not self.settings.get("notify_quiet"):
            return False
        now = dt_util.now()
        return in_quiet_hours(now.hour * 60 + now.minute, self.settings.get("notify_quiet_from"),
                              self.settings.get("notify_quiet_to"))

    # ---- Kanäle
    def channels_for(self, kind: str | None = None) -> list[str]:
        """Kanäle eines Anlasses: eigene Auswahl je Anlass, sonst die Standard-Kanäle."""
        routes = self.settings.get("notify_routes") or {}
        if kind and routes.get(kind):
            return list(routes[kind])
        return list(self.settings.get("notify_channels") or [])

    def person_home(self, person: str | None) -> bool | None:
        """Ist die Person zu Hause? None = unbekannt (keine Person gewählt bzw. Zustand fehlt)."""
        st = self.hass.states.get(person) if person else None
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return st.state == STATE_HOME

    def channel_name(self, ch: str) -> str:
        if ch == "ha":
            return "Home Assistant"
        if ch == "bell":
            return "Hauswerk-Glocke"
        kind, _, rest = ch.partition(":")
        if kind == "svc":
            return rest.removeprefix("mobile_app_").replace("_", " ").title()
        if kind == "tts":
            tts, _, player = rest.partition("|")
            return f"Ansage {self._name(player)}"
        return self._name(rest)

    def channel_ok(self, ch: str) -> bool:
        """Nutzbar? Dienst vorhanden bzw. Entität erreichbar."""
        if ch in ("ha", "bell"):
            return True
        kind, _, rest = ch.partition(":")
        if kind == "svc":
            return self.hass.services.has_service("notify", rest)
        if kind == "tts":
            tts, _, player = rest.partition("|")
            return all((st := self.hass.states.get(e)) is not None and st.state != "unavailable" for e in (tts, player)) \
                and self.hass.services.has_service("tts", "speak")
        if kind in ("ent", "sat"):
            st = self.hass.states.get(rest)
            return st is not None and st.state != "unavailable"
        return False

    def _target_names(self, kind: str | None = None) -> str:
        return ", ".join(self.channel_name(c) for c in self.channels_for(kind))

    @callback
    def send(self, channels: list[str], title: str, message: str, important: bool = False, key: str | None = None,
             image: str | None = None, kind: str | None = None, actions: list[dict] | None = None) -> list[str]:
        """Eine Nachricht an Kanäle schicken – gemeinsam für alle Module. Nicht nutzbare Kanäle werden übersprungen
        (Protokoll), dieselbe Nachricht an denselben Kanal innerhalb von 2 Minuten nur einmal (Schutz vor Doppeln
        durch Neuladen/Wiederverbinden). Ansagen in der Ruhezeit nur, wenn wichtig. Rückgabe: gesendete Kanäle."""
        now = dt_util.utcnow().timestamp()
        self._recent = {k: t for k, t in self._recent.items() if now - t < 120}
        local = dt_util.now()
        now_min = local.hour * 60 + local.minute
        hours = self.settings.get("notify_hours") or {}
        bundle = set(self.settings.get("notify_bundle") or [])
        paused = set(self.settings.get("notify_off") or [])
        sent = []
        targets: set[str] = set()
        rules = self.settings.get("notify_rules") or {}
        stufe = meldung_stufe(kind, important)
        mod = KIND_MODULE.get(kind or "", "hauswerk")
        for ch in dict.fromkeys(channels):
            if ch in paused:
                continue  # Empfänger pausiert (Benachrichtigungen › Empfänger)
            if ch != "bell" and (rule := rules.get(ch)):
                # Wer erfährt was: Stufe ab …, Module, nur zu Hause bzw. unterwegs (Alarm kommt immer)
                ok, why = rule_allows(rule, stufe, mod, self.person_home(rule.get("person")), device=kind == "appliance")
                if not ok:
                    self.log.add("notify", "Nicht an Empfänger", f"{self.channel_name(ch)}: {title} – Regel {why}")
                    continue
            # dieselbe App über zwei Einträge (Dienst mobile_app_x und Entität notify.x): nur einmal schicken
            target = f"svc:{svc}" if (svc := self.app_service(ch)) else ch
            if target in targets:
                continue
            targets.add(target)
            if ch == "bell":
                # Glocke in Hauswerk: kein Senden, sondern offen halten bis erledigt/gesehen (überall gleich)
                self._bell_put(key, title, message, kind, important, actions)
                sent.append(ch)
                continue
            if (ch, title, message) in self._recent:
                continue
            if not self.channel_ok(ch):
                self.log.add("notify", "Kanal nicht erreichbar", f"{self.channel_name(ch)} ({ch}) – übersprungen")
                self._health(ch, False, "nicht erreichbar")
                continue
            voice = ch.startswith(("tts:", "sat:"))
            if not important:
                if voice and (self._quiet() or (self.settings.get("notify_voice_away", True) and self.away)):
                    continue  # Ansagen nicht nachts und nicht ins leere Haus
                win = hours.get(ch)
                if win and len(win) == 2 and not in_quiet_hours(now_min, win[0], win[1]):
                    continue  # außerhalb der Zeiten dieses Kanals nur Wichtiges
            self._recent[(ch, title, message)] = now
            if ch in bundle and not important and self._bundle_add(ch, self._deco(title, kind), message, now):
                sent.append(ch)
                continue
            shown = title if voice else self._deco(title, kind)
            self.hass.async_create_task(self._async_channel(ch, shown, message, important, key, image=image, actions=actions,
                                                            module=KIND_MODULE.get(kind or "", "hauswerk")))
            sent.append(ch)
        return sent

    def _bundle_add(self, ch: str, title: str, message: str, now: float) -> bool:
        """Bündeln: Die erste Meldung geht sofort raus; weitere binnen 5 Min. kommen gesammelt am Ende des Fensters.
        Rückgabe True = zurückgelegt (nicht sofort senden)."""
        b = self._bundle.get(ch)
        if not b or now - b["last"] >= 300:
            self._bundle[ch] = {"last": now, "items": [], "timer": None}
            return False
        b["items"].append((title, message))
        if b["timer"] is None:
            @callback
            def flush(_now=None, ch=ch) -> None:
                bb = self._bundle.get(ch)
                if not bb or not bb["items"]:
                    return
                items, bb["items"], bb["timer"] = bb["items"], [], None
                bb["last"] = dt_util.utcnow().timestamp()
                if len(items) == 1:
                    t, m = items[0]
                else:
                    t, m = self._deco(f"Hauswerk: {len(items)} Meldungen"), "\n".join(f"• {a}: {c}" for a, c in items)
                self.hass.async_create_task(self._async_channel(ch, t, m))
            b["timer"] = async_call_later(self.hass, max(1, 300 - (now - b["last"])), flush)
        return True

    def person_channels(self, person: str) -> list[str]:
        """Handys (Home-Assistant-App) einer Person: über ihre Geräte-Tracker und die mobile_app-Einrichtung."""
        out: list[str] = []
        try:
            from homeassistant.helpers import device_registry as dr, entity_registry as er  # noqa: PLC0415
            try:
                from homeassistant.util import slugify  # noqa: PLC0415
            except ImportError:
                import re  # noqa: PLC0415
                slugify = lambda t: re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")  # noqa: E731
            st = self.hass.states.get(person)
            ents, devs = er.async_get(self.hass), dr.async_get(self.hass)
            for tr in (st.attributes.get("device_trackers") or []) if st is not None else []:
                e = ents.async_get(tr)
                d = devs.async_get(e.device_id) if e is not None and getattr(e, "device_id", None) else None
                for entry_id in getattr(d, "config_entries", None) or []:
                    entry = self.hass.config_entries.async_get_entry(entry_id)
                    if entry is not None and entry.domain == "mobile_app":
                        svc = f"mobile_app_{slugify(entry.data.get('device_name') or '')}"
                        if self.hass.services.has_service("notify", svc) and f"svc:{svc}" not in out:
                            out.append(f"svc:{svc}")
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Kanäle für %s nicht ermittelbar", person, exc_info=True)
        return out

    def _app_os(self, service: str) -> str | None:
        """Betriebssystem eines Handys der Home-Assistant-App („ios“/„android“) aus der mobile_app-Einrichtung."""
        try:
            try:
                from homeassistant.util import slugify  # noqa: PLC0415
            except ImportError:
                import re  # noqa: PLC0415
                slugify = lambda t: re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")  # noqa: E731
            for entry in self.hass.config_entries.async_entries("mobile_app"):
                if f"mobile_app_{slugify(entry.data.get('device_name') or '')}" == service:
                    return "ios" if "ios" in str(entry.data.get("os_name") or "").lower() else "android"
        except Exception:  # noqa: BLE001
            pass
        return None

    def app_service(self, ch: str) -> str | None:
        """Home-Assistant-App hinter einem Kanal: svc:mobile_app_x direkt, ent:notify.x (Entität der App, seit HA 2025)
        über den Dienst notify.mobile_app_x. Nur dieser Dienst kann Knöpfe, Bilder und Live-Kacheln."""
        kind, _, rest = ch.partition(":")
        if kind == "svc" and rest.startswith("mobile_app_"):
            return rest
        if kind == "ent" and rest.startswith("notify."):
            svc = f"mobile_app_{rest.split('.', 1)[1]}"
            has = getattr(self.hass.services, "has_service", None)
            if has and has("notify", svc):
                return svc
            try:
                ent = er.async_get(self.hass).async_get(rest)
                if ent is not None and ent.platform == "mobile_app" and ent.device_id:
                    from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
                    from homeassistant.util import slugify  # noqa: PLC0415
                    dev = dr.async_get(self.hass).async_get(ent.device_id)
                    svc = f"mobile_app_{slugify(dev.name_by_user or dev.name or '')}" if dev else ""
                    if svc and has and has("notify", svc):
                        return svc
            except Exception:  # noqa: BLE001
                pass
        return None

    def _public_url(self, path: str) -> str:
        """Logo-Adresse fürs Handy: vollständig über die Adresse von außen (z. B. Nabu Casa). Den relativen Pfad lädt die
        iPhone-App für Anhänge nicht zuverlässig – statt des Logos erschien „Fehler beim Laden …“. Ohne Adresse von außen: relativ."""
        try:
            from homeassistant.helpers.network import get_url  # noqa: PLC0415
            base = get_url(self.hass, allow_internal=False, allow_ip=False, prefer_cloud=True)
        except Exception:  # noqa: BLE001 - keine Adresse von außen eingerichtet
            return path
        return f"{base.rstrip('/')}{path}"

    def _health(self, ch: str, ok: bool, error: str | None = None) -> None:
        self.notify_health[ch] = {"ok": ok, "at": dt_util.utcnow().isoformat(), **({"error": error} if error else {})}
        self._save()

    async def _async_channel(self, ch: str, title: str, message: str, important: bool = False,
                             key: str | None = None, raise_errors: bool = False, image: str | None = None,
                             actions: list[dict] | None = None, module: str | None = None) -> None:
        kind, _, rest = ch.partition(":")
        if kind == "ent" and (svc := self.app_service(ch)):
            kind, rest = "svc", svc
        icons = bool(module) and self.settings.get("notify_icons", True)
        logo = f"{STATIC_URL}/logos/{module}.png?v=1" if icons else None
        if ch == "ha":
            # Mitteilung in Home Assistant: Modul-Logo vor dem Text
            text = f'<img src="{logo}" width="26" height="26" alt="{MODULE_NAMES.get(module, "Hauswerk")}"> {message}' if logo else message
            domain, service, data = "persistent_notification", "create", {"title": title, "message": text}
            if key:
                data["notification_id"] = self._ha_id(key)
        elif kind == "svc":
            data = {"title": title, "message": message}
            if important:
                # iPhone: durchbricht „Nicht stören“ (zeitkritisch); Android: hohe Priorität, sofort zustellen
                data["data"] = {"push": {"interruption-level": "time-sensitive"}, "priority": "high", "ttl": 0,
                                "channel": "Hauswerk wichtig", "importance": "high"}
            if image:
                # Bild in der Mitteilung der Home-Assistant-App, z. B. /api/camera_proxy/camera.garten
                data.setdefault("data", {})["image"] = image
            if logo and rest.startswith("mobile_app_"):
                d = data.setdefault("data", {})
                if self._app_os(rest) == "ios":
                    # iPhone: das Logo als kleines Bild rechts in der Mitteilung (nur ohne Kamerabild)
                    if not image:
                        d["attachment"] = {"url": self._public_url(logo), "content-type": "png", "hide-thumbnail": False}
                else:
                    # Android: Modul-Symbol in der Statusleiste und das Logo groß in der Mitteilung
                    d["notification_icon"] = MODULE_MDI.get(module, "mdi:home-automation")
                    d["icon_url"] = self._public_url(logo)
            if actions and rest.startswith("mobile_app_"):
                # Knöpfe in der Mitteilung der Home-Assistant-App (höchstens 3)
                data.setdefault("data", {})["actions"] = [
                    {"action": "URI", "title": a["title"], "uri": a["uri"]} if a.get("uri") else {"action": f"HW_{a['token']}", "title": a["title"]}
                    for a in actions[:3]]

            domain, service = "notify", rest
            if rest.startswith("mobile_app_"):
                self._push_count(rest)
                if key:  # gleiche Meldung ersetzt die alte; Quittieren am Tablet kann sie zurückziehen
                    data.setdefault("data", {})["tag"] = self._ha_id(key)
        elif kind == "ent":
            domain, service, data = "notify", "send_message", {"entity_id": rest, "title": title, "message": message}
        elif kind == "tts":
            tts, _, player = rest.partition("|")
            domain, service, data = "tts", "speak", {"entity_id": tts, "media_player_entity_id": player, "message": f"{title}. {message}"}
        elif kind == "sat":
            domain, service, data = "assist_satellite", "announce", {"entity_id": rest, "message": f"{title}. {message}"}
        else:
            return
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
            self._health(ch, True)
        except Exception as err:  # noqa: BLE001 - Kanal weg oder falsch eingerichtet: nur protokollieren
            _LOGGER.warning("Benachrichtigung über %s fehlgeschlagen: %s", ch, err)
            self.log.add("notify", "Nachricht nicht zugestellt", f"{self.channel_name(ch)}: {err}")
            self._health(ch, False, str(err) or type(err).__name__)
            if raise_errors:
                raise

    def notify_mode(self, kind: str) -> str:
        """Art der Benachrichtigung je Anlass: off | log | normal | important (früher an/aus)."""
        value = self.settings.get(f"notify_{kind}", "normal")
        if value is True:
            return "normal"
        if value is False or value is None:
            return "off"
        return value if value in ("off", "log", "normal", "important") else "normal"

    @callback
    def notify(self, key: str, kind: str, title: str, message: str,
               room: str | None = None, room_name: str | None = None, quiet_why: str | None = None,
               image: str | None = None, actions: list[dict] | None = None, channels: list[str] | None = None,
               open: bool | None = None) -> None:
        """Nachricht je nach Art: aufs Handy (normal oder wichtig), nur ins Protokoll oder gar nicht.

        Dieselbe Nachricht (key) kommt erst wieder, wenn sie mit clear() erledigt ist oder
        NOTIFY_REPEAT vergangen ist. In der Ruhezeit werden normale Nachrichten zurückgehalten
        und danach gesendet, falls der Anlass dann noch besteht; wichtige kommen sofort.
        """
        mode = self.notify_mode(kind)
        # Meldungsliste: offenes Problem (nicht bei reinen Mitteilungen bzw. Ereignissen) – unabhängig davon, wer es aufs Handy bekommt
        # Wartung aus den Modulen (Messer, Verschleiß, Druckstunden) steht als Aufgabe unter Wartung – keine zweite Meldung im Modul
        if open is not False and (open or kind not in MELDUNG_NOTE_KINDS) and not key.startswith(MAINT_TASK_KEYS) and kind not in MELDUNG_STATUS_KINDS:
            mod = "hauswerk" if key.startswith(MAINT_MOD_KEYS) else KIND_MODULE.get(kind, "hauswerk")
            self.melde(key, mod, meldung_stufe(kind, mode == "important"), title, message, kind=kind)
        elif key.startswith(MAINT_TASK_KEYS) or kind in MELDUNG_STATUS_KINDS:
            self.melde_weg(key)  # aus älteren Versionen noch in der Liste – die Aufgabe steht unter Wartung
        if mode == "off":
            return
        if quiet_why:
            mode = "log"  # nicht senden, nur Glocke und Protokoll (z. B. schon oft genug gesendet)
        self._active.add(key)
        now = dt_util.utcnow().timestamp()
        if key in self._acked or self._snooze.get(key, 0) > now or self._hold.get(key, 0) > now:
            return  # über den Knopf „Gesehen“ bzw. „Später“ in der Nachricht
        if key in self._queued or now - self._sent.get(key, 0) < NOTIFY_REPEAT:
            return
        self._sent[key] = now
        self._sent_title[key] = title
        if len(self._sent_title) > 300:
            self._sent_title = {k: v for k, v in self._sent_title.items() if k in self._sent}
        self._save()
        important = mode == "important"
        chosen = list(channels) if channels else self.channels_for(kind)  # z. B. nur an die zuständige Person
        targets = [c for c in chosen if c not in set(self.settings.get("notify_off") or [])]
        to_bell = "bell" in targets and (mode != "log" or bool(quiet_why))
        targets = [c for c in targets if c != "bell"]
        if to_bell:
            # die Glocke bekommt es sofort (still, auch in der Ruhezeit) – mit denselben Knöpfen wie das Handy
            self._bell_put(key, title, message, kind, important, self._tokens(key, actions))
        if quiet_why:
            how = f"nur Glocke – {quiet_why}"
        elif mode == "log":
            how = "nur Protokoll"
        elif not targets and to_bell:
            how = "nur Glocke"
        elif chosen and not targets:
            how = "nur hier – alle Empfänger pausiert"
        elif not targets:
            how = "nur hier – kein Kanal unter Benachrichtigungen gewählt"
        elif self._quiet() and not important:
            self._queued[key] = (title, message, room, room_name, kind, actions, channels)
            how = f"Ruhezeit – wird um {self.settings.get('notify_quiet_to')} gesendet, falls noch aktuell"
        else:
            sent = self.send(targets, title, message, important, key, image=image, kind=kind, actions=self._tokens(key, actions))
            how = f"{'wichtig ' if important else ''}gesendet an {', '.join(self.channel_name(c) for c in [*sent, *(['bell'] if to_bell else [])]) or '– (kein Kanal erreichbar)'}"
        state = "log" if mode == "log" or not targets else "held" if key in self._queued else "sent"
        self._hist(title, message, kind, state, how)
        self.log.add("notify", title, f"{message} · {how}", room, room_name)

    def _hist(self, title: str, message: str, kind: str | None, state: str, how: str) -> None:
        self.notify_hist.append({"at": dt_util.utcnow().isoformat(), "title": title, "message": message,
                                 "kind": kind, "state": state, "how": how})
        del self.notify_hist[:-40]
        self._save()

    def notify_summary(self) -> dict:
        """Heute gesendet / zurückgehalten / nur Protokoll / nicht zugestellt, letzte Nachrichten und Zustand der Kanäle."""
        today = dt_util.now().date()
        day = [h for h in self.notify_hist if dt_util.as_local(dt_util.parse_datetime(h["at"])).date() == today]
        failed = sum(1 for v in self.notify_health.values() if not v.get("ok")
                     and dt_util.as_local(dt_util.parse_datetime(v["at"])).date() == today)
        return {"sent": sum(1 for h in day if h["state"] == "sent"), "held": sum(1 for h in day if h["state"] == "held"),
                "log": sum(1 for h in day if h["state"] == "log"), "failed": failed,
                "last": list(reversed(self.notify_hist[-10:])), "health": self.notify_health,
                "queued": len(self._queued)}

    def hold(self, key: str, minutes: float) -> None:
        """Anlass ruhen lassen – übersteht clear() und Neustart (z. B. „Entlüftet“: 14 Tage keine Meldung „Heizkörper bleibt kalt“)."""
        self._hold[key] = dt_util.utcnow().timestamp() + minutes * 60
        self._sent.pop(key, None)
        self._save()

    def held(self, key: str) -> float:
        """Ruht der Anlass? Gibt das Ende (Zeitstempel) zurück, sonst 0."""
        until = self._hold.get(key, 0)
        return until if until > dt_util.utcnow().timestamp() else 0

    @callback
    # ------------------------------------------------------------ Quittieren für alle Geräte
    def board_acks(self) -> dict[str, dict]:
        """Heute quittierte Hinweise (für alle Tablets, Handys und das Panel); um Mitternacht leer."""
        day = dt_util.now().date().isoformat()
        if self.board_ack.get("day") != day:
            self.board_ack = {"day": day, "keys": {}}
        return self.board_ack["keys"]

    # ------------------------------------------------------------ Tagesablauf: Schritte für heute überspringen
    def plan_skips(self) -> dict[str, dict]:
        """Heute übersprungene Schritte (Rollladen öffnen, Licht an, Standby aus …); um Mitternacht leer."""
        day = dt_util.now().date().isoformat()
        ps = getattr(self, "plan_skip", None) or {}
        if ps.get("day") != day:
            ps = self.plan_skip = {"day": day, "keys": {}}
        return ps["keys"]

    def plan_skipped(self, key: str) -> bool:
        return key in self.plan_skips()

    def plan_skip_set(self, keys: list[str], on: bool, title: str = "", by: str = "") -> None:
        cur = self.plan_skips()
        now = round(dt_util.utcnow().timestamp())
        for k in keys:
            if on:
                cur[k] = {"by": by[:40], "at": now, "title": title[:120]}
            else:
                cur.pop(k, None)
        self._save()

    def board_ack_set(self, key: str, on: bool, title: str = "", by: str = "", dev: str = "", minutes: int | None = None) -> list[str]:
        """Hinweis quittieren bzw. wieder zeigen. Beim Quittieren passende Nachrichten auf den Handys zurückziehen
        (gleicher Titel) und bis zur Erledigung nicht wiederholen. Rückgabe: zurückgezogene Nachrichten."""
        keys = self.board_acks()
        now = dt_util.utcnow().timestamp()
        pulled: list[str] = []
        if on:
            keys[key] = {"by": by[:40], "dev": dev[:40], "at": round(now), "title": title[:120]}
            if minutes:  # Akutes nur kurz ausblenden, nicht zurückziehen
                keys[key]["until"] = round(now + minutes * 60)
                self._save()
                return pulled
            if title:
                for nk, t in list(self._sent_title.items()):
                    if nk in self._sent and (t == title or t.startswith(title) or title.startswith(t)):
                        self._acked[nk] = now
                        self._pull(nk)
                        pulled.append(nk)
        else:
            keys.pop(key, None)
        self._save()
        return pulled

    def _pull(self, key: str) -> None:
        """Nachricht überall zurückziehen: Handys (clear_notification per tag) und Mitteilung in Home Assistant."""
        tag = self._ha_id(key)
        chans = set(self.channels_for()) | {c for r in (self.settings.get("notify_routes") or {}).values() for c in r}
        for ch in chans:
            if ch == "ha":
                self.hass.async_create_task(self._async_call("persistent_notification", "dismiss", {"notification_id": tag}))
                continue
            rest = ch.split(":", 1)[1] if ":" in ch else ch
            if ch.startswith("ent:") and (svc := self.app_service(ch)):
                rest = svc
            if str(rest).startswith("mobile_app_"):
                self.hass.async_create_task(self._async_send(rest, {"message": "clear_notification", "data": {"tag": tag}}))

    def _bell_changed(self) -> None:
        try:
            self.push_status()
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Glocke: Status ans Panel", exc_info=True)

    def _bell_put(self, key: str | None, title: str, message: str, kind: str | None, important: bool, actions: list[dict] | None) -> None:
        self._bell[key or f"msg:{title}"] = {"at": dt_util.utcnow().isoformat(), "title": title, "message": message, "kind": kind,
                                             "important": important, "actions": [x for x in (actions or []) if x.get("token") or x.get("uri")]}
        if len(self._bell) > 60:
            for k in sorted(self._bell, key=lambda k: self._bell[k].get("at") or "")[:-60]:
                self._bell.pop(k, None)
        self._save()
        self._bell_changed()

    def bell_drop(self, key: str, pull: bool = False) -> bool:
        """Aus der Glocke nehmen; pull = auch auf den Handys und in Home Assistant zurückziehen (gesehen)."""
        had = self._bell.pop(key, None) is not None
        if pull:
            self._pull(key)
        if had:
            self._save()
            self._bell_changed()
        return had

    def bell_seen(self, key: str | None = None, by: str = "") -> int:
        """Glocke: „Gesehen“ (eine bzw. alle) – gilt überall: Handys und Home Assistant räumen die Nachricht weg,
        dieselbe Nachricht kommt erst wieder, wenn der Anlass vorbei war."""
        keys = [key] if key else list(self._bell)
        now = dt_util.utcnow().timestamp()
        n = 0
        for k in keys:
            if k in self._bell:
                self._acked[k] = now
                self._actions = {t: v for t, v in self._actions.items() if v.get("key") != k}
                n += self.bell_drop(k, pull=True)
        if n:
            self.log.add("notify", "Glocke: gesehen", f"{n} Nachricht{'en' if n != 1 else ''}{f' · {by}' if by else ''}")
        return n

    # ------------------------------------------------------------ Meldungsliste (eine Quelle für alle Anzeigen)
    def melde(self, key: str, mod: str, stufe: str, title: str, message: str = "", kind: str | None = None,
              icon: str | None = None, src: str | None = None, go: dict | None = None) -> None:
        """Ein Modul meldet ein offenes Problem (fester Schlüssel – doppelt geht nicht). Endet mit melde_weg() bzw. clear()."""
        now = round(dt_util.utcnow().timestamp())
        old = self._mel.get(key)
        item = {"mod": mod, "kind": kind, "stufe": stufe if stufe in ("alarm", "todo", "hint") else "todo", "title": str(title)[:160],
                "message": str(message or "")[:300], "at": (old or {}).get("at") or now, "seen": now}
        if icon:
            item["icon"] = icon
        if src:
            item["src"] = src
        if go:
            item["go"] = go
        changed = old is None or any(old.get(k) != item.get(k) for k in ("stufe", "title", "message", "mod"))
        self._mel[key] = item
        if changed:
            self._save()
            self._bell_changed()
        elif now - (old or {}).get("seen", 0) > 3600:
            self._save()

    def melde_weg(self, key: str) -> bool:
        if self._mel.pop(key, None) is None:
            return False
        self._save()
        self._bell_changed()
        return True

    def melde_sync(self, src: str, items: dict[str, dict]) -> None:
        """Alle Meldungen einer Quelle auf einmal: neue eintragen, nicht mehr gemeldete entfernen."""
        for k in [k for k, v in self._mel.items() if v.get("src") == src and k not in items]:
            self.melde_weg(k)
        for k, v in items.items():
            self.melde(k, v.get("mod") or "hauswerk", v.get("stufe") or "todo", v.get("title") or "", v.get("message") or "",
                       kind=v.get("kind"), icon=v.get("icon"), src=src, go=v.get("go"))

    def meldungen(self) -> list[dict]:
        now = dt_util.utcnow().timestamp()
        for k in [k for k, v in self._mel.items() if now - v.get("seen", 0) > MELDUNG_TTL]:
            self._mel.pop(k, None)
        return sorted(({"key": k, **v} for k, v in self._mel.items()), key=lambda x: (-{"alarm": 2, "todo": 1}.get(x["stufe"], 0), x.get("at") or 0))

    def bell_list(self) -> list[dict]:
        return sorted(({"key": k, **v} for k, v in self._bell.items()), key=lambda x: x.get("at") or "", reverse=True)

    def resend(self, key: str) -> bool:
        """Dieselbe Nachricht noch einmal erlauben (Erinnerung) – nicht, wenn sie mit „Gesehen“ bzw. „Später“ beantwortet wurde."""
        now = dt_util.utcnow().timestamp()
        if key in self._acked or self._snooze.get(key, 0) > now or self._hold.get(key, 0) > now:
            return False
        self._sent.pop(key, None)
        return True

    def clear(self, key: str) -> None:
        """Anlass erledigt (z. B. Fenster zu): Nachricht darf beim nächsten Mal wieder kommen."""
        if key in self._sent and any(c == "ha" for c in self.channels_for() + [c for r in (self.settings.get("notify_routes") or {}).values() for c in r]):
            self.hass.async_create_task(self._async_call(
                "persistent_notification", "dismiss", {"notification_id": self._ha_id(key)}))
        self._active.discard(key)
        self.melde_weg(key)
        self.bell_drop(key)
        was_sent = self._sent.pop(key, None) is not None
        self._queued.pop(key, None)
        if (self._acked.pop(key, None) is not None) | (self._snooze.pop(key, None) is not None) | was_sent:
            self._save()

    @callback
    def _flush_queue(self) -> None:
        if not self._queued or self._quiet():
            return
        queued, self._queued = self._queued, {}
        for key, (title, message, room, room_name, *rest) in queued.items():
            if key in self._active:
                kind = rest[0] if rest else None
                acts = rest[1] if len(rest) > 1 else None
                chans = rest[2] if len(rest) > 2 and rest[2] else self.channels_for(kind)
                sent = self.send(chans, title, message, False, key, kind=kind, actions=self._tokens(key, acts))
                self._hist(title, message, kind, "sent", "nach der Ruhezeit gesendet")
                self.log.add("notify", title, f"{message} · nach der Ruhezeit gesendet an {', '.join(self.channel_name(c) for c in sent)}", room, room_name)

    # ------------------------------------------------------------ Knöpfe in Nachrichten
    def _tokens(self, key: str, actions: list[dict] | None) -> list[dict] | None:
        """Je Knopf ein einmaliges Token (12 Std. gültig). Aktion: do = Name eines Moduls, „ack“ (Gesehen), „snooze“ (Später)
        oder uri (öffnet eine Seite)."""
        if not actions:
            return None
        import secrets  # noqa: PLC0415
        now = dt_util.utcnow().timestamp()
        self._actions = {k: v for k, v in self._actions.items() if v.get("exp", 0) > now}
        out = []
        for a in actions:
            if a.get("uri"):
                out.append({"title": a["title"], "uri": a["uri"]})
                continue
            tok = secrets.token_hex(6)
            self._actions[tok] = {"key": key, "do": a["do"], "data": a.get("data") or {}, "title": a["title"],
                                  "minutes": a.get("minutes"), "exp": now + 12 * 3600}
            out.append({"title": a["title"], "token": tok})
        self._save()
        return out

    @callback
    def _on_notify_action(self, event) -> None:
        action = str((event.data or {}).get("action") or "")
        if not action.startswith("HW_"):
            return
        self.hass.async_create_task(self.async_run_action(action[3:], getattr(getattr(event, "context", None), "user_id", None)))

    @callback
    def _on_notify_cleared(self, event) -> None:
        """Auf dem Handy weggewischt: gilt als gesehen – auch aus der Glocke."""
        tag = str((event.data or {}).get("tag") or "")
        if not tag.startswith("hauswerk_"):
            return
        for k in [k for k in self._bell if self._ha_id(k) == tag]:
            self._acked[k] = dt_util.utcnow().timestamp()
            self.bell_drop(k)

    async def async_run_action(self, token: str, user_id: str | None = None) -> bool:
        """Knopf aus einer Nachricht ausführen – einmalig, nur solange gültig. Steht im Protokoll mit Name."""
        a = self._actions.pop(token, None)
        now = dt_util.utcnow().timestamp()
        if a is None or a.get("exp", 0) < now:
            self.log.add("notify", "Knopf in Nachricht abgelaufen", "schon benutzt oder älter als 12 Stunden – nichts getan")
            self._save()
            return False
        # die anderen Knöpfe derselben Nachricht sind damit erledigt
        self._actions = {k: v for k, v in self._actions.items() if v.get("key") != a["key"]}
        by = "Nachricht"
        if user_id and getattr(self.hass, "auth", None) is not None:
            try:
                user = await self.hass.auth.async_get_user(user_id)
                by = f"Nachricht · {user.name}" if user and user.name else by
            except Exception:  # noqa: BLE001
                pass
        try:
            if a["do"] == "ack":
                self._acked[a["key"]] = now
            elif a["do"] == "hold":
                self.hold(a["key"], float(a.get("minutes") or 1440))
            elif a["do"] == "snooze":
                self._snooze[a["key"]] = now + float(a.get("minutes") or 30) * 60
                self._sent.pop(a["key"], None)
            else:
                handler = self.action_handlers.get(a["do"])
                if handler is None:
                    raise KeyError(a["do"])
                await handler(a.get("data") or {}, by)
            self.log.add("notify", f"„{a['title']}“", f"Knopf in der Nachricht · {by}")
            self.bell_drop(a["key"], pull=True)  # erledigt – auch auf den anderen Geräten weg
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Knopf %s fehlgeschlagen: %s", a.get("do"), err)
            self.log.add("notify", f"„{a['title']}“ fehlgeschlagen", f"{err} · {by}")
            return False
        finally:
            self._save()
        return True

    # ------------------------------------------------------------ Live-Kacheln (iPhone: Live-Aktivität, Android: Live Update)
    LIVE_KINDS = ("vacuum", "mower", "appliance", "water", "vent", "print")

    def live_map(self) -> dict[str, list[str]]:
        """Live-Kacheln je Empfänger {Kanal: [Arten]}. Ohne eigene Einstellung aus dem alten Stand: gewählte Apps
        (sonst die Apps unter den Standard-Empfängern) mit den gewählten Arten."""
        m = self.settings.get("live_map")
        if isinstance(m, dict):
            return {c: list(k or []) for c, k in m.items()}
        kinds = list(self.settings.get("live_kinds") or self.LIVE_KINDS)
        chosen = self.settings.get("live_channels") or [c for c in (self.settings.get("notify_channels") or []) if self.app_service(c)]
        return {c: kinds for c in chosen}

    def live_channels(self, kind: str | None = None) -> list[str]:
        """Apps für Live-Kacheln dieser Art (ohne pausierte). kind=None/"test": jede App mit mindestens einer Art."""
        off = set(self.settings.get("notify_off") or [])
        out = []
        for c, kinds in self.live_map().items():
            if c in off or not kinds or (kind not in (None, "test") and kind not in kinds):
                continue
            if svc := self.app_service(c):
                out.append(f"svc:{svc}")
        return list(dict.fromkeys(out))

    @callback
    def live(self, key: str, kind: str, title: str, message: str, *, progress: float | None = None, progress_max: float | None = None,
             when: float | None = None, critical: str | None = None, icon: str | None = None, color: str | None = None,
             url: str = "/hauswerk", gap: float = 120, phase: str | None = None) -> None:
        """Live-Kachel starten bzw. aktualisieren. Gleicher Inhalt wird nicht erneut gesendet; jede andere Änderung einer
        laufenden Kachel höchstens alle `gap` Sekunden – nur ein neuer Titel oder eine neue Phase (z. B. pausiert, Fehler,
        fertig) geht sofort. Jedes Update ist ein Push, und die Home-Assistant-App erlaubt nur 500 am Tag.
        when = Ende (Zeitstempel) → iPhone zählt selbst herunter."""
        if kind != "test" and not self.settings.get("live_on", True):
            self.live_end(key)
            return
        if kind != "test" and key not in getattr(self, "_live", {}) and dt_util.utcnow().timestamp() - getattr(self, "_live_gone", {}).get(key, 0) < 180:
            return  # gerade beendet (z. B. Waschmaschine fertig): keine neue Kachel direkt hinterher
        chans = chs if (chs := getattr(self, "_live_only", None)) and kind == "test" else self.live_channels(kind)
        if not chans:
            self.live_end(key)
            return
        if not hasattr(self, "_live"):
            self._live = {}
        now = dt_util.utcnow().timestamp()
        st = self._live.get(key)
        pmax = int(progress_max) if progress_max else None
        prog = int(max(0, min(progress or 0, pmax))) if pmax else None
        sig = [title, message, critical, round(when / 60) if when else None, prog, phase]
        if st and st.get("sig") == sig:
            return
        old = st.get("sig", []) if st else []
        if st and old[:1] == sig[:1] and (old[5:6] or [None]) == [phase] and now - st.get("t", 0) < max(gap, LIVE_MIN_GAP):
            return  # nur Inhalt/Fortschritt – beim nächsten Aufruf nach Ablauf der Wartezeit
        if self._live_budget(chans) is False and st:
            return  # Tagesbudget der App fast aufgebraucht: laufende Kachel nicht mehr aktualisieren
        tag = "hw_" + re.sub(r"[^A-Za-z0-9_-]", "_", key)[:60]
        data: dict[str, Any] = {"tag": tag, "live_update": True, "url": url}
        if icon:
            data["notification_icon"] = icon
        if color:
            data["notification_icon_color"] = color
            data["color"] = color
        if pmax:
            data["progress"], data["progress_max"] = prog, pmax
        if critical:
            data["critical_text"] = critical[:40]
        if when:
            data["chronometer"], data["when"] = True, int(when)
        if st:
            data["silent"] = True
            data["alert_once"] = True
        payload = {"title": title, "message": message or title, "data": data}
        for ch in set((st or {}).get("chs") or []) - set(chans):  # Empfänger hat die Art abgewählt: dort beenden
            self.hass.async_create_task(self._async_send(ch.split(":", 1)[1], {"message": "clear_notification", "data": {"tag": tag}}))
        for ch in chans:
            self.hass.async_create_task(self._async_send(ch.split(":", 1)[1], payload))
        if not st:
            self.log.add("notify", f"Live-Kachel: {title}", f"{message} · an {', '.join(self.channel_name(c) for c in chans)}")
        self._live[key] = {"sig": sig, "t": now, "t0": (st or {}).get("t0", now), "tag": tag, "chs": chans}
        self._save()

    @callback
    def live_test(self, chans: list[str] | None = None) -> None:
        """Probe-Kachel für 2 Minuten (an die genannten Apps, sonst an alle mit Live-Kacheln)."""
        from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
        self.live_end("test")
        end = dt_util.utcnow().timestamp() + 120
        self._live_only = chans
        try:
            self.live("test", "test", "Hauswerk", "Probe – so sieht eine Live-Kachel aus", when=end, critical="Probe", icon="mdi:home-automation",
                      color="#21865B")
        finally:
            self._live_only = None
        async_call_later(self.hass, 125, lambda _now: self.live_end("test"))

    @callback
    def _push_count(self, target: str, n: int = 1) -> int:
        """Pushes je App und UTC-Tag mitzählen (die App sperrt ab 500 am Tag bis Mitternacht UTC)."""
        day = dt_util.utcnow().date().isoformat()
        pc = getattr(self, "_pushes", None)
        if not pc or pc.get("day") != day:
            pc = self._pushes = {"day": day, "n": {}, "warned": False}
        pc["n"][target] = pc["n"].get(target, 0) + n
        return pc["n"][target]

    def _live_budget(self, chans: list[str]) -> bool:
        """False, wenn eine App heute schon LIVE_DAY_BUDGET Pushes bekommen hat – dann nur noch echte Nachrichten."""
        day = dt_util.utcnow().date().isoformat()
        pc = getattr(self, "_pushes", None) or {}
        if pc.get("day") != day:
            return True
        over = [c for c in chans if pc["n"].get(c.split(":", 1)[1], 0) >= LIVE_DAY_BUDGET]
        if over and not pc.get("warned"):
            pc["warned"] = True
            self.log.add("notify", "Live-Kacheln für heute angehalten",
                         f"{', '.join(self.channel_name(c) for c in over)}: schon {LIVE_DAY_BUDGET} Pushes heute – die App erlaubt 500 am Tag. Nachrichten kommen weiter.")
        return not over

    def live_end(self, key: str) -> None:
        """Live-Kachel beenden (verschwindet vom Sperrbildschirm)."""
        st = getattr(self, "_live", {}).pop(key, None)
        if not st:
            return
        if not hasattr(self, "_live_gone"):
            self._live_gone = {}
        self._live_gone[key] = dt_util.utcnow().timestamp()
        chs, tag = list(st.get("chs") or []), st["tag"]

        def _clear(_now=None) -> None:
            for ch in chs:
                self.hass.async_create_task(self._async_send(ch.split(":", 1)[1], {"message": "clear_notification", "data": {"tag": tag}}))
        _clear()
        # Pushes können sich überholen: kommt ein letztes Update nach dem Beenden an, startet das iPhone die Kachel neu.
        # Deshalb nach 30 s noch einmal beenden.
        try:
            from homeassistant.helpers.event import async_call_later  # noqa: PLC0415
            async_call_later(self.hass, 30, lambda _now: None if key in getattr(self, "_live", {}) else _clear())
        except Exception:  # noqa: BLE001
            pass
        self._save()

    def _deco(self, title: str, kind: str | None = None) -> str:
        """Dezent ein Emoji vor den Titel (abschaltbar unter Benachrichtigungen)."""
        return with_emoji(title, kind) if self.settings.get("notify_emoji", True) else title

    @staticmethod
    def _ha_id(key: str) -> str:
        return "hauswerk_" + "".join(c if c.isalnum() else "_" for c in key)

    @callback
    def _send(self, title: str, message: str, important: bool = False, key: str | None = None, kind: str | None = None) -> None:
        self.send(self.channels_for(kind), title, message, important, key, kind=kind)

    async def _async_send(self, target: str, payload: dict[str, Any]) -> None:
        if target.startswith("mobile_app_"):
            self._push_count(target)
        try:
            await self.hass.services.async_call("notify", target, payload, blocking=True)
        except Exception as err:  # noqa: BLE001 - App weg oder umbenannt: nur protokollieren
            _LOGGER.warning("Benachrichtigung an notify.%s fehlgeschlagen: %s", target, err)
            self.log.add("notify", "Nachricht nicht zugestellt", f"notify.{target}: {err}")

    async def _async_call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s.%s fehlgeschlagen: %s", domain, service, err)

    async def async_test_notify(self, by: str | None = None, channels: list[str] | None = None,
                                title: str | None = None, message: str | None = None) -> list[dict]:
        """Testnachricht aus dem Panel (ohne Ruhezeit) – an die gewählten Kanäle; Ergebnis je Kanal.
        Mit Titel/Text: Probe einer echten Meldung (z. B. Probehören einer Ansage)."""
        title = title or "Hauswerk"
        message = message or "Testnachricht – Benachrichtigungen funktionieren."
        out = []
        for ch in dict.fromkeys(channels if channels is not None else self.channels_for()):
            if not self.channel_ok(ch):
                out.append({"channel": ch, "ok": False, "error": "nicht erreichbar"})
                continue
            try:
                await self._async_channel(ch, title if ch.startswith(("tts:", "sat:")) else self._deco(title), message, raise_errors=True)
                out.append({"channel": ch, "ok": True})
            except Exception as err:  # noqa: BLE001
                out.append({"channel": ch, "ok": False, "error": str(err) or type(err).__name__})
        ok = [self.channel_name(r["channel"]) for r in out if r["ok"]]
        bad = [f"{self.channel_name(r['channel'])} ({r['error']})" for r in out if not r["ok"]]
        self.log.add("notify", "Testnachricht", (f"gesendet an {', '.join(ok)}" if ok else "nicht gesendet")
                     + (f" · Fehler: {', '.join(bad)}" if bad else "") + (f" · {by}" if by else ""))
        return out

    # ------------------------------------------------------------ Wetter
    def weather_entity(self) -> str | None:
        chosen = self.settings.get("weather_entity")
        if chosen:
            return chosen
        ids = getattr(self.hass.states, "async_entity_ids", None)
        found = sorted(ids("weather")) if ids else []
        return found[0] if found else None

    def outside_air(self) -> tuple[float | None, float | None]:
        """Außentemperatur (eigene Station oder Wetterdienst) und Luftfeuchte draußen."""
        entity_id = self.weather_entity()
        state = self.hass.states.get(entity_id) if entity_id else None
        attrs = state.attributes if state is not None else {}
        temp = self.outside_temp()
        if temp is None:
            temp = _float(attrs.get("temperature"))
        return temp, _float(attrs.get("humidity"))

    async def _async_refresh_forecast(self, force: bool = False) -> None:
        """Tiefstwert der nächsten 3 Tage für die Frost-Nachricht."""
        now_ts = dt_util.utcnow().timestamp()
        if not force and now_ts - self._fc_at < FORECAST_REFRESH:
            return
        self._fc_at = now_ts
        entity_id = self.weather_entity()
        if not entity_id:
            return
        try:
            response = await self.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": entity_id, "type": "daily"}, blocking=True, return_response=True
            )
        except Exception as err:  # noqa: BLE001 - Dienst ohne Tagesvorhersage
            _LOGGER.debug("Keine Tagesvorhersage von %s: %s", entity_id, err)
            return
        await self._async_refresh_hourly(entity_id)
        all_days = list(((response or {}).get(entity_id) or {}).get("forecast") or [])
        self.daily = []  # Tagesvorhersage (z. B. Gießplan der Woche in Beetwerk)
        for day in all_days[:8]:
            moment, _ = parse_when(day.get("datetime")) if day.get("datetime") else (None, False)
            if moment is None:
                continue
            self.daily.append({"date": dt_util.as_local(moment).date().isoformat(), "hi": _float(day.get("temperature")), "lo": _float(day.get("templow")),
                               "mm": _float(day.get("precipitation")), "prob": _float(day.get("precipitation_probability")),
                               "wind": _float(day.get("wind_speed")), "cond": day.get("condition")})
        days = all_days[:3]
        lows = []
        for day in days:
            low = _float(day.get("templow"))
            if low is None:
                low = _float(day.get("temperature"))
            if low is not None:
                lows.append((low, day.get("datetime")))
        if not lows:
            self.frost_low = self.frost_day = None
            return
        low, when = min(lows, key=lambda x: x[0])
        self.frost_low = low
        self.frost_day = when
        limit = float(self.settings.get("cold_snap_temp") or 0)
        if low < limit:
            day_text = ""
            moment, _ = parse_when(when) if when else (None, False)
            if moment is not None:
                day_text = " am " + ("heute" if moment.date() == dt_util.now().date() else moment.strftime("%d.%m."))
            self._frost_msg = f"Tiefstwert {_de(low)} °C{day_text} (Grenze {_de(limit)} °C)"
            self._frost_send()
        else:
            self._frost_msg = None
            self.clear("frost")

    def _frost_send(self) -> None:
        """Frostwarnung: sofort – oder höchstens einmal am Tag zur eingestellten Uhrzeit (Standard 07:00)."""
        msg = getattr(self, "_frost_msg", None)
        if not msg:
            return
        at = self.settings.get("frost_time")
        if not at:
            self.notify("frost", "frost", "Frost erwartet", msg, actions=[{"title": "Gesehen", "do": "ack"}])
            return
        local = dt_util.now()
        try:
            h, m = (int(x) for x in str(at).split(":")[:2])
        except ValueError:
            h, m = 7, 0
        today = local.date().isoformat()
        if local.hour * 60 + local.minute < h * 60 + m or self._frost_day == today:
            return
        self._frost_day = today
        self._sent.pop("frost", None)  # die Wiederholsperre gilt hier nicht – einmal je Tag ist gewollt
        self.notify("frost", "frost", "Frost erwartet", msg, actions=[{"title": "Gesehen", "do": "ack"}])
        self._save()

    async def _async_refresh_hourly(self, entity_id: str) -> None:
        """Stunden-Vorhersage (Temperatur, Feuchte, Regen) für die besten Lüftzeiten – leer, wenn der Dienst keine hat."""
        try:
            response = await self.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": entity_id, "type": "hourly"}, blocking=True, return_response=True
            )
        except Exception as err:  # noqa: BLE001 - Dienst ohne Stunden-Vorhersage
            _LOGGER.debug("Keine Stunden-Vorhersage von %s: %s", entity_id, err)
            self.hourly = []
            return
        rainy = {"rainy", "pouring", "snowy", "snowy-rainy", "hail", "lightning-rainy"}
        out = []
        for h in list(((response or {}).get(entity_id) or {}).get("forecast") or [])[:72]:
            moment, _ = parse_when(h.get("datetime")) if h.get("datetime") else (None, False)
            if moment is None:
                continue
            local = dt_util.as_local(moment)
            prob = _float(h.get("precipitation_probability"))
            amount = _float(h.get("precipitation"))
            out.append({"ts": moment.timestamp(), "hour": local.hour, "temp": _float(h.get("temperature")), "rh": _float(h.get("humidity")),
                        "rain": h.get("condition") in rainy or (prob is not None and prob >= 60) or (amount is not None and amount >= 0.3),
                        "thunder": h.get("condition") in ("lightning", "lightning-rainy", "hail"),
                        "gust": _float(h.get("wind_gust_speed")), "cond": h.get("condition"), "cloud": _float(h.get("cloud_coverage")),
                        "mm": amount, "prob": prob, "wind": _float(h.get("wind_speed")), "uv": _float(h.get("uv_index"))})
        self.hourly = out

    # ------------------------------------------------------------ Für das Panel
    def outside_temp(self) -> float | None:
        entity_id = self.settings.get("outside_sensor")
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in BAD_STATES:
            return None
        return _float(state.state)

    # ------------------------------------------------------------ Funk (Duty Cycle)
    def radio_entities(self) -> list[str]:
        """Gewählte Sensoren oder automatisch alle %-Sensoren mit „duty_cycle“ (Homematic CCU, Access Point, Router)."""
        chosen = list(self.settings.get("radio_entities") or [])
        if chosen:
            return chosen
        now = dt_util.utcnow().timestamp()
        if now - self._radio_at > 600 or not self._radio_found:
            self._radio_at = now
            self._radio_found = sorted(
                s.entity_id for s in self.hass.states.async_all("sensor")
                if "duty_cycle" in s.entity_id and s.attributes.get("unit_of_measurement") == "%"
            )
        return self._radio_found

    def own_context(self, module: str):
        """Context für einen Befehl eines Hauswerk-Moduls – damit „Wer funkt“ ihn zuordnen kann."""
        from homeassistant.core import Context
        ctx = Context()
        now = dt_util.utcnow().timestamp()
        self._own_ctx[ctx.id] = (now, module)
        if len(self._own_ctx) > 500:
            self._own_ctx = {k: v for k, v in self._own_ctx.items() if now - v[0] < 600}
        return ctx

    def _is_radio(self, entity_id: str) -> bool:
        """Entität eines Funk-Geräts mit Duty Cycle (Homematic / Homematic IP)?"""
        known = self._radio_platform.get(entity_id)
        if known is None:
            entry = er.async_get(self.hass).async_get(entity_id)
            known = entry is not None and getattr(entry, "platform", None) in RADIO_PLATFORMS
            self._radio_platform[entity_id] = known
        return known

    def _call_source(self, context) -> str:
        own = self._own_ctx.get(getattr(context, "id", None) or "")
        if own:
            return own[1]
        if getattr(context, "user_id", None):
            return "von Hand"
        parent = getattr(context, "parent_id", None)
        if parent:
            if parent not in self._parent_label:
                label = "Automation oder Skript"
                for domain in ("automation", "script"):
                    for state in self.hass.states.async_all(domain):
                        if getattr(state.context, "id", None) == parent:
                            label = f"{'Automation' if domain == 'automation' else 'Skript'} „{state.name}“"
                            break
                self._parent_label = dict(list(self._parent_label.items())[-200:])
                self._parent_label[parent] = label
            return self._parent_label[parent]
        return "andere Integration"

    @callback
    def _on_radio_call(self, event: Event) -> None:
        data = event.data or {}
        if data.get("domain") in ("notify", "tts", "persistent_notification", "logbook", "system_log", "recorder"):
            return
        targets = (data.get("service_data") or {}).get("entity_id") or []
        if isinstance(targets, str):
            targets = [t.strip() for t in targets.split(",")]
        try:
            radio = [t for t in targets if isinstance(t, str) and "." in t and self._is_radio(t)]
        except Exception:  # noqa: BLE001 - Zählen darf nie einen Dienstaufruf stören
            return
        if not radio:
            return
        now = dt_util.utcnow().timestamp()
        src = self._call_source(event.context)
        self._radio_calls = [c for c in self._radio_calls[-RADIO_CALLS_MAX:] if now - c[0] < 86400]
        self._radio_calls.extend((now, t, src) for t in radio)

    def radio_top(self, now: float | None = None) -> list[dict[str, Any]]:
        """Geräte mit den meisten Befehlen (letzte Stunde, 24 Stunden) mit Herkunft."""
        now = now or dt_util.utcnow().timestamp()
        out: dict[str, dict[str, Any]] = {}
        for ts, ent, src in self._radio_calls:
            if now - ts >= 86400:
                continue
            o = out.setdefault(ent, {"entity": ent, "name": self._name(ent), "hour": 0, "day": 0, "sources": {}, "last": 0.0})
            o["day"] += 1
            if now - ts < 3600:
                o["hour"] += 1
            o["sources"][src] = o["sources"].get(src, 0) + 1
            o["last"] = max(o["last"], ts)
        for ent, r in self.radio_retry.items():
            if ent in out:
                out[ent]["retry"] = r
        rows = sorted(out.values(), key=lambda o: (-o["hour"], -o["day"]))[:12]
        for o in rows:
            o["sources"] = sorted(({"name": k, "count": v} for k, v in o["sources"].items()), key=lambda x: -x["count"])
            o["last"] = dt_util.utc_from_timestamp(o["last"]).isoformat()
        return rows

    @callback
    def update_radio(self) -> None:
        level = None
        entity = None
        for entity_id in self.radio_entities():
            state = self.hass.states.get(entity_id)
            value = _float(state.state) if state is not None else None
            if value is not None and (level is None or value > level):
                level, entity = value, entity_id
        limit = float(self.settings.get("radio_limit") or 70)
        busy = level is not None and (level >= limit or (self.radio_busy and level >= limit - 10))
        if busy != self.radio_busy:
            name = self._name(entity) if entity else "Funk"
            self.log.add("health", "Funk ausgelastet – Befehle werden gedrosselt" if busy else "Funk wieder frei",
                         f"{name}: {_de(level)} % (Grenze {limit:.0f} %)" if level is not None else None)
        self.radio_level, self.radio_entity, self.radio_busy = level, entity, busy
        now = dt_util.utcnow().timestamp()
        if now - self._rw_at >= 55:
            self._rw_at = now
            try:
                self._radio_watch(now)
            except Exception:  # noqa: BLE001 - der Wächter darf die Drossel nie stören
                _LOGGER.debug("Funk-Wächter nicht berechenbar", exc_info=True)
        if level is not None and (not self._radio_trend or now - self._radio_trend[-1][0] >= 290):
            self._radio_trend = [x for x in self._radio_trend if now - x[0] < 86400] + [(now, level)]

    def _radio_watch(self, now: float) -> None:
        """Funk-Wächter: Auslastung, Störung, Geräte am Limit, stumme Funk-Geräte → Zu tun und Nachricht (Art „radio“)."""
        from . import funk  # noqa: PLC0415
        if self.settings.get("radio_watch") is False:
            self.radio_watch = {}
            return
        if now - self._rw_dev[0] >= 300:
            lim, sil = funk.scan_devices(self.hass, now)
            self._rw_dev = (now, lim, sil)
        _t, lim, sil = self._rw_dev
        duty, carrier = funk.levels(self.hass, "duty"), funk.levels(self.hass, "carrier")
        warn = float(self.settings.get("radio_warn") or funk.WARN)
        res = funk.assess(duty, carrier, lim, sil, warn)
        res.update(duty=duty, carrier_list=carrier, limit=lim, silent=sil, warn_at=warn)
        seen = {i["id"] for i in res["issues"]}
        for k in [k for k in self._rw_since if k not in seen]:
            self._rw_since.pop(k, None)
            self.clear(f"radio:{k}")
        for i in res["issues"]:
            first = self._rw_since.setdefault(i["id"], now)
            hold = funk.HOLD_S if i["id"] in ("duty", "carrier") else 0
            if now - first >= hold:
                if i["id"] == "silent":
                    body = "; ".join(d["name"] + (f" ({d['area']})" if d.get("area") else "") + " " + funk.ago(d["since"], now) for d in sil[:5])
                    body += " – Batterie, Reichweite oder Gerät prüfen."
                elif i["id"] == "duty":
                    who = (self.radio_top(now) or [{}])[0]
                    body = i["sub"] + (f". Am meisten funkt: {who.get('name')} ({who.get('hour', 0)}/Std.)" if who.get("name") else "") + "."
                else:
                    body = i["sub"] + "."
                self.notify(f"radio:{i['id']}", "radio", i["text"], body, actions=[{"title": "Gesehen", "do": "ack"}])
        self.radio_watch = res

    def _lag_probe(self) -> None:
        """Verzug der Ereignisschleife von Home Assistant messen (alle 5 s): wie spät ein geplanter Aufruf drankommt."""
        loop = getattr(self.hass, "loop", None)
        if loop is None or not hasattr(loop, "call_later"):
            return
        due = loop.time() + 5

        def fire() -> None:
            if self._stopped_lag:
                return
            perf.record("ha.verzug", max(0.0, (loop.time() - due) * 1000))
            self._lag_probe()

        self._lag_handle = loop.call_later(5, fire)

    def status_dirty(self, module: str | None = None) -> None:
        """Status eines Moduls (ohne Angabe: aller Module) beim nächsten Abruf neu berechnen."""
        if module is None:
            self._extra_cache.clear()
        else:
            self._extra_dirty.add(module)

    def _timed_status(self, k: str, fn) -> Any:
        now = time.monotonic()
        hit = self._extra_cache.get(k)
        if hit is not None and k not in self._extra_dirty and now - hit[0] < EXTRA_TTL:
            return hit[1]
        self._extra_dirty.discard(k)
        with perf.timer(f"status.{k}"):
            val = fn()
        self._extra_cache[k] = (now, val)
        return val

    def status(self) -> dict[str, Any]:
        return {
            **{k: self._timed_status(k, fn) for k, fn in self.extra_status.items()},
            "away": self.away,
            "notify": self.notify_summary(),
            "bell": self.bell_list(),
            "meldungen": self.meldungen(),
            "acks": self.board_acks(),
            "approaching": self.approaching,
            "presence_force": self.settings.get("presence_force"),
            "vacation": self.vacation,
            "vacation_why": self.vacation_why() if self.vacation else None,
            "vacation_period": vacation_period(self.settings, dt_util.now().date().isoformat()),
            "vacation_events": self._cal_events,
            "vacation_calendar_error": self._cal_error,
            "free_days": self.free_days(),
            "workday_source": self.workday_source(),
            "workday_calendar_error": self._wd_error,
            "waste": self.waste()[:12],
            "waste_due": self.waste_due(),
            "waste_types": sorted({e["type"] for e in self._waste}, key=str.lower),
            "waste_error": self._waste_error,
            "guest": bool(self.settings.get("guest")),
            "outside_temp": self.outside_temp(),
            "frost_low": self.frost_low,
            "notify_queued": len(self._queued),
            "radio": {"level": self.radio_level, "entity": self.radio_entity, "busy": self.radio_busy,
                      "entities": self.radio_entities(), "limit": self.settings.get("radio_limit") or 70,
                      "top": self.radio_top(),
                      "calls_hour": len([c for c in self._radio_calls if dt_util.utcnow().timestamp() - c[0] < 3600]),
                      "trend": [[dt_util.utc_from_timestamp(t).isoformat(), round(v, 1)] for t, v in self._radio_trend],
                      "retry": [{"entity": k, "name": self._name(k), **v} for k, v in self.radio_retry.items()],
                      "watch": self.radio_watch},
        }
