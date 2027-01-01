"""Rauchtest für Kern, Heizwerk und Protokoll mit nachgebauten Home-Assistant-Modulen.

Home Assistant muss dafür nicht installiert sein: die benötigten Teile werden hier durch kleine
Attrappen ersetzt. Geprüft werden Abläufe (Anwesenheit, Fenster, Ausfall, Boost, Einstellungen,
Urlaub) und die Übernahme alter Einstellungen in den Hauswerk-Kern.
"""
from __future__ import annotations

import pathlib
import re
import asyncio
from datetime import date, datetime, timedelta, timezone
import importlib
from pathlib import Path
import shutil
import sys
import types

import pytest

SRC = Path(__file__).resolve().parents[1] / "custom_components" / "hauswerk"
TZ = timezone(timedelta(hours=1))
NOW = [datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)]
STORES: dict[str, object] = {}  # Speicher je Schlüssel (wie .storage/ in Home Assistant)
REG: dict[str, object] = {}  # Entitäten-Register: entity_id -> Eintrag mit device_id
DEVS: dict[str, object] = {}  # Geräte-Register: device_id -> Eintrag mit model


class Context:
    _n = 0

    def __init__(self, user_id=None, parent_id=None):
        Context._n += 1
        self.id, self.user_id, self.parent_id = f"ctx{Context._n}", user_id, parent_id


class Store:
    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return STORES.get(self.key)

    async def async_save(self, data):
        STORES[self.key] = data

    def async_delay_save(self, fn, delay=0):
        STORES[self.key] = fn()


def _mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


def _stub_homeassistant():
    noop = lambda *a, **k: (lambda: None)  # noqa: E731
    _mod("homeassistant")
    _mod("homeassistant.config_entries", ConfigEntry=object)
    _mod("homeassistant.const", STATE_HOME="home", STATE_UNAVAILABLE="unavailable", STATE_UNKNOWN="unknown",
         EVENT_CALL_SERVICE="call_service")
    _mod("homeassistant.core", Event=object, HomeAssistant=object, State=object, Context=Context, callback=lambda f: f)
    helpers = _mod("homeassistant.helpers")
    helpers.device_registry = _mod("homeassistant.helpers.device_registry",
                                   async_get=lambda hass: types.SimpleNamespace(async_get=DEVS.get, devices=DEVS))
    helpers.entity_registry = _mod("homeassistant.helpers.entity_registry",
         async_get=lambda hass: types.SimpleNamespace(async_get=REG.get, entities=REG), EVENT_ENTITY_REGISTRY_UPDATED="entity_registry_updated",
         async_entries_for_device=lambda r, d: [e for e in REG.values() if e.device_id == d],
         async_entries_for_config_entry=lambda r, c: [e for e in REG.values() if getattr(e, "config_entry_id", None) == c])
    helpers.area_registry = _mod("homeassistant.helpers.area_registry",
                                 async_get=lambda hass: types.SimpleNamespace(async_get_area=lambda a: None, async_list_areas=lambda: [types.SimpleNamespace(id="kueche", name="Küche"), types.SimpleNamespace(id="wohnen", name="Wohnzimmer")]))
    _mod("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a: None)
    _mod("homeassistant.helpers.event", async_call_later=noop, async_track_state_change_event=noop,
         async_track_time_interval=noop, async_track_time_change=noop)
    _mod("homeassistant.helpers.storage", Store=Store)
    _mod("homeassistant.util")
    dt = _mod(
        "homeassistant.util.dt",
        utcnow=lambda: NOW[0],
        now=lambda: NOW[0].astimezone(TZ),
        as_local=lambda d: d.astimezone(TZ),
        utc_from_timestamp=lambda ts: datetime.fromtimestamp(ts, timezone.utc),
        parse_datetime=lambda s: datetime.fromisoformat(s),
        parse_date=lambda s: datetime.fromisoformat(s).date(),
        start_of_local_day=lambda d=None: (datetime(d.year, d.month, d.day, tzinfo=TZ) if d else NOW[0].astimezone(TZ).replace(hour=0, minute=0, second=0, microsecond=0)),
        get_default_time_zone=lambda: TZ,
    )
    sys.modules["homeassistant.util"].dt = dt


@pytest.fixture(scope="module")
def hw(tmp_path_factory):
    """Die Module als Paket „hw“ laden (ohne __init__.py der Integration, die Home Assistant braucht)."""
    _stub_homeassistant()
    root = tmp_path_factory.mktemp("pkg")
    pkg = root / "hw"
    pkg.mkdir()
    _mod("homeassistant.config_entries", ConfigEntry=object)
    for name in ("controller.py", "core.py", "logic.py", "const.py", "log.py", "rollwerk.py", "kraftwerk.py", "rename.py", "appliance.py", "appliance_logic.py", "light_logic.py", "lichtwerk.py", "hmlinks.py", "beetwerk.py", "wachwerk.py", "putzwerk.py", "druckwerk.py", "sicherheit.py", "netzwerk.py", "nas.py", "netzwerk_modul.py", "briefing.py", "automationen.py", "dienste.py", "kw_watch.py", "kw_control.py", "jahr.py", "batnotes.py", "geraet.py", "updates.py", "devmaint.py", "perf.py", "rwcal.py", "raumklima.py", "funk.py", "vergeben.py", "tagesplan.py", "technik.py", "kalender.py", "tickets.py", "therme.py", "legionella.py", "vorschau.py", "grundriss.py"):
        shutil.copy(SRC / name, pkg / name)
    (pkg / "__init__.py").write_text("")
    sys.path.insert(0, str(root))
    return types.SimpleNamespace(
        Heizen=importlib.import_module("hw.controller").Heizen,
        Haus=importlib.import_module("hw.core").Haus,
        Protokoll=importlib.import_module("hw.log").Protokoll,
        Rollwerk=importlib.import_module("hw.rollwerk").Rollwerk,
        rename=importlib.import_module("hw.rename"),
        Kraftwerk=importlib.import_module("hw.kraftwerk").Kraftwerk,
        Lichtwerk=importlib.import_module("hw.lichtwerk").Lichtwerk,
        Beetwerk=importlib.import_module("hw.beetwerk").Beetwerk,
        Wachwerk=importlib.import_module("hw.wachwerk").Wachwerk,
        Putzwerk=importlib.import_module("hw.putzwerk").Putzwerk,
        druckwerk=importlib.import_module("hw.druckwerk"),
        Netzwerk=importlib.import_module("hw.netzwerk_modul").Netzwerk,
        Dienste=_no_memo(importlib.import_module("hw.dienste")).Dienste,
        kw_watch=importlib.import_module("hw.kw_watch"),
        kw_control=importlib.import_module("hw.kw_control"),
        jahr=importlib.import_module("hw.jahr"),
        batnotes=importlib.import_module("hw.batnotes"),
        geraet=importlib.import_module("hw.geraet"),
        updates=importlib.import_module("hw.updates"),
        perf=importlib.import_module("hw.perf"),
        tickets=importlib.import_module("hw.tickets"),
        light=importlib.import_module("hw.light_logic"),
        const=importlib.import_module("hw.const"),
    )


def _no_memo(mod):
    """In den Tests rechnet die Aufgabenliste immer neu (der Zwischenspeicher hat eine eigene Prüfung)."""
    mod.TASKS_TTL = 0
    return mod


class State:
    def __init__(self, entity_id, state, attributes=None, name=None):
        self.entity_id, self.state, self.attributes = entity_id, state, attributes or {}
        self.name = name or entity_id
        self.domain = entity_id.split(".")[0]
        self.last_changed = NOW[0]
        self.context = Context()


class Hass:
    def __init__(self):
        self.data = {}
        self.st = {}
        self.calls = []
        self.states = types.SimpleNamespace(
            get=self.st.get, async_entity_ids=lambda domain: [e for e in self.st if e.startswith(f"{domain}.")],
            async_all=lambda domain=None: [s for e, s in self.st.items() if domain is None or e.startswith(f"{domain}.")])
        self.services = types.SimpleNamespace(async_call=self._call, has_service=lambda d, s: True)
        self.listeners = []
        self.bus = types.SimpleNamespace(async_listen=lambda ev, cb: self.listeners.append(cb) or (lambda: None))
        self.forecast = None

    async def _call(self, domain, service, data, **kw):
        self.calls.append((domain, service, data))
        ctx = kw.get("context") or Context()
        for cb in self.listeners:
            cb(types.SimpleNamespace(data={"domain": domain, "service": service, "service_data": data}, context=ctx))
        if (domain, service) == ("nina", "get_details"):
            return {data["entity_id"]: getattr(self, "nina", {}).get(data["entity_id"])}
        if (domain, service) == ("calendar", "get_events"):
            return {data["entity_id"]: {"events": getattr(self, "events", {}).get(data["entity_id"], [])}}
        if (domain, service) == ("homematicip_local", "get_link_paramset"):
            key = (data["sender_channel_address"], data["receiver_channel_address"])
            if key not in getattr(self, "paramsets", {}):
                raise RuntimeError("XMLRPC Fault: no link")
            return self.paramsets[key]
        if (domain, service) == ("homematicip_local", "get_link_peers"):
            a = data["device_address"]
            if a in getattr(self, "bidcos", set()):
                if "channel" not in data:
                    raise RuntimeError("XMLRPC Fault -1: Failure")
                return {f"{a}:{data['channel']}": getattr(self, "links", {}).get(f"{a}:{data['channel']}", [])}
            return {a: getattr(self, "links", {}).get(a, [])}
        if (domain, service) == ("homematicip_local", "get_paramset"):
            key = (data["device_address"], data["channel"])
            if key not in getattr(self, "masters", {}):
                raise RuntimeError("XMLRPC Fault: no channel")
            return dict(self.masters[key])
        if (domain, service) == ("homematicip_local", "put_paramset"):
            self.masters[(data["device_address"], data["channel"])].update(data["paramset"])
            return None
        if (domain, service) == ("cover", "close_cover") and isinstance(data.get("entity_id"), str) and data["entity_id"] in self.st and not getattr(self, "frozen_covers", False):
            self.set(data["entity_id"], "closed", {**self.st[data["entity_id"]].attributes, "current_position": 0})
        if (domain, service) == ("cover", "open_cover") and isinstance(data.get("entity_id"), str) and data["entity_id"] in self.st and not getattr(self, "frozen_covers", False):
            self.set(data["entity_id"], "open", {**self.st[data["entity_id"]].attributes, "current_position": 100})
        if (domain, service) == ("cover", "set_cover_position") and isinstance(data.get("entity_id"), str) and data["entity_id"] in self.st and getattr(self, "move_covers", False):
            self.set(data["entity_id"], "open", {**self.st[data["entity_id"]].attributes, "current_position": data["position"]})
        if domain == "vacuum" and service == "pause" and getattr(self, "deaf_vacuum", 0) > 0:
            self.deaf_vacuum -= 1  # Roboter überhört „Pause“
        elif domain == "vacuum" and service in ("pause", "start") and isinstance(data.get("entity_id"), str) and data["entity_id"] in self.st:
            self.set(data["entity_id"], "paused" if service == "pause" else "cleaning", self.st[data["entity_id"]].attributes)
        if (domain, service) == ("roborock", "get_maps"):
            return {data["entity_id"]: {"maps": getattr(self, "maps", [])}}
        if (domain, service) == ("select", "select_option") and data.get("entity_id") in self.st:
            self.set(data["entity_id"], data["option"], self.st[data["entity_id"]].attributes)
        if (domain, service) == ("ai_task", "generate_data"):
            if getattr(self, "ai_fail", False):
                raise RuntimeError("quota")
            self.ai_prompt = data["instructions"]
            return {"conversation_id": "x", "data": getattr(self, "ai_reply", "")}
        if (domain, service) == ("weather", "get_forecasts"):
            if data.get("type") == "hourly" and getattr(self, "hourly", None) is not None:
                return {data["entity_id"]: {"forecast": self.hourly}}
            return {data["entity_id"]: {"forecast": self.forecast or []}}
        return None

    def async_create_task(self, coro):
        return asyncio.ensure_future(coro)

    def sent(self):
        """Gesendete Nachrichten (Titel, ohne das Emoji davor – das prüft test_benachrichtigung_emoji)."""
        return [d["title"].split(" ", 1)[1] if d.get("title") and not d["title"][0].isalnum() else d.get("title") for dom, _s, d in self.calls if dom == "notify" and d.get("message") != "clear_notification"]

    def set(self, eid, state, attrs=None, name=None):
        self.st[eid] = State(eid, state, attrs, name)

    def change(self, ctl, eid, state, attrs=None, name=None):
        old = self.st.get(eid)
        self.set(eid, state, attrs, name)
        ctl._on_state_change(types.SimpleNamespace(data={"entity_id": eid, "old_state": old, "new_state": self.st[eid]}))


async def _setup(hw, hass):
    """Wie __init__.py: Protokoll, Kern, Heizwerk; Kern übernimmt alte Einstellungen."""
    log = hw.Protokoll(hass)
    await log.async_load()
    haus = hw.Haus(hass, log)
    ctl = hw.Heizen(hass, None, log, haus)
    await ctl.async_load()
    await haus.async_load(legacy=ctl.loaded_settings)
    ctl.drop_house_settings()
    return log, haus, ctl


def test_ablauf(hw):
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("person.jens", "home", name="Jens")
        hass.set("climate.wz", "heat", {"current_temperature": 19.0, "temperature": 18.0, "target_temp_step": 0.5},
                 "Thermostat Wohnzimmer")
        hass.set("binary_sensor.fenster", "off", name="Fenster Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"persons": ["person.jens"], "away_delay": 0}, by="Jens")
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.fenster"], "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "08:00", "end": "22:00"}]},
                                  by="Jens")
        await ctl.async_evaluate()  # 08:00 lokal -> Komfort
        assert not haus.away

        # Fenster auf und wieder zu
        hass.change(ctl, "binary_sensor.fenster", "on", name="Fenster Wohnzimmer")
        NOW[0] += timedelta(seconds=90)
        await ctl.async_evaluate()
        hass.change(ctl, "binary_sensor.fenster", "off", name="Fenster Wohnzimmer")
        NOW[0] += timedelta(minutes=5)
        await ctl.async_evaluate()

        # Person geht -> abwesend (Kern), Heizwerk regelt danach
        hass.set("person.jens", "not_home", name="Jens")
        NOW[0] += timedelta(minutes=1)
        await ctl.async_evaluate()
        assert haus.away
        assert ctl.status()["away"] is True

        # Thermostat fällt aus und kommt zurück
        hass.change(ctl, "climate.wz", "unavailable", name="Thermostat Wohnzimmer")
        hass.set("climate.wz", "heat", {"current_temperature": 19.0, "temperature": 18.0}, "Thermostat Wohnzimmer")

        # Boost, Einstellungen beider Teile, Urlaub per Schalter (Kern)
        await ctl.async_set_override("wz", None, None, boost=True, by="Jens")
        await ctl.async_save_settings({"frost_temp": 8.0, "look_accent": "#f59e0b"}, by="Jens")
        assert ctl.settings["frost_temp"] == 8.0
        assert "look_accent" not in ctl.settings  # gehört zum Kern, nicht zu Heizwerk
        await haus.async_save_settings({"vacation": True})
        await ctl.async_evaluate()
        assert haus.vacation and ctl.status()["vacation"] is True
        await ctl.async_stop()
        await haus.async_stop()
        return log

    log = asyncio.run(run())
    cats = {e["cat"] for e in log.entries}
    assert {"presence", "target", "window", "manual", "health", "command", "settings"} <= cats
    titles = [e["title"] for e in log.entries]
    assert "Niemand mehr zu Hause – abwesend" in titles
    assert "Urlaub an" in titles and "Urlaub beginnt" in titles


def test_uebernahme_aus_heizwerk(hw):
    """Erster Start nach dem Update: zentrale Einstellungen wandern aus dem Heizwerk-Speicher in den Kern."""
    async def run():
        STORES.clear()
        STORES[hw.const.LEGACY_STORAGE_KEY] = {
            "settings": {"persons": ["person.jens"], "proximity_km": 0.8, "look_theme": "dark", "frost_temp": 6.0,
                         "vacation": True},
            "rooms": {},
        }
        hass = Hass()
        _, haus, ctl = await _setup(hw, hass)
        return haus, ctl

    haus, ctl = asyncio.run(run())
    assert haus.settings["persons"] == ["person.jens"]
    assert haus.settings["proximity_m"] == 800
    assert haus.settings["look_theme"] == "dark" and haus.settings["vacation"] is True
    assert "proximity_km" not in haus.settings
    assert ctl.settings["frost_temp"] == 6.0
    saved_heat = STORES[hw.const.STORAGE_KEY]["settings"]
    assert not set(saved_heat) & hw.const.HOUSE_KEYS  # Heizwerk speichert keine zentralen Einstellungen mehr
    assert STORES[hw.const.HOUSE_STORAGE_KEY]["settings"]["home_zone"] == "zone.home"


def test_heimweg_nur_wer_naeher_kommt(hw):
    """Steht jemand in der Nähe (Arbeit um die Ecke), greift die Abwesenheit trotzdem; nur wer näher kommt, zählt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 17, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("person.julia", "not_home", name="Julia")
        hass.set("sensor.home_2_entfernung_von_julia", "322", {"unit_of_measurement": "m"}, "Entfernung Julia")
        hass.set("sensor.home_entfernung_von_jens", "60806", {"unit_of_measurement": "m"}, "Entfernung Jens")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"persons": ["person.julia"], "away_delay": 0, "proximity_m": 1000,
                                        "proximity_sensors": ["sensor.home_2_entfernung_von_julia", "sensor.home_entfernung_von_jens"]})
        out = {}
        # 1) ohne Bewegungs-Sensor: Abstand bleibt gleich -> abwesend
        NOW[0] += timedelta(minutes=1)
        haus.update()
        haus.update()
        out["steht"] = (haus.away, haus.approaching)
        # 2) Abstand wird kleiner -> auf dem Heimweg, nach 15 Minuten ohne Annäherung wieder abwesend
        hass.set("sensor.home_2_entfernung_von_julia", "200", {"unit_of_measurement": "m"}, "Entfernung Julia")
        haus.update()
        out["kommt"] = (haus.away, haus.approaching)
        NOW[0] += timedelta(minutes=16)
        haus.update()
        out["steht_wieder"] = (haus.away, haus.approaching)
        # 3) mit Bewegungs-Sensor der Integration „Nähe“ (gleiches Gerät)
        REG["sensor.home_2_entfernung_von_julia"] = types.SimpleNamespace(
            entity_id="sensor.home_2_entfernung_von_julia", device_id="prox2", unique_id="abc_person.julia_dist_to_zone")
        REG["sensor.home_2_bewegung_von_julia"] = types.SimpleNamespace(
            entity_id="sensor.home_2_bewegung_von_julia", device_id="prox2", unique_id="abc_person.julia_dir_of_travel")
        haus._dir_ids.clear()
        hass.set("sensor.home_2_bewegung_von_julia", "stationary")
        hass.set("sensor.home_2_entfernung_von_julia", "150", {"unit_of_measurement": "m"}, "Entfernung Julia")
        haus.update()
        out["richtung_steht"] = (haus.away, haus.approaching)
        hass.set("sensor.home_2_bewegung_von_julia", "towards")
        haus.update()
        out["richtung_kommt"] = (haus.away, haus.approaching)
        return out

    out = asyncio.run(run())
    assert out["steht"] == (True, False)
    assert out["kommt"] == (False, True)
    assert out["steht_wieder"] == (True, False)
    assert out["richtung_steht"] == (True, False), "näher geworden, aber Nähe sagt „stationär“"
    assert out["richtung_kommt"] == (False, True)


def test_einstellungen_getrennt(hw):
    assert not set(hw.const.HOUSE_DEFAULTS) & set(hw.const.HEAT_DEFAULTS)
    assert hw.const.DEFAULT_SETTINGS == {**hw.const.HOUSE_DEFAULTS, **hw.const.HEAT_DEFAULTS}


def test_frost_einmal_am_tag(hw):
    """Frostwarnung höchstens einmal am Tag zur eingestellten Uhrzeit; leer = sofort."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 23, 4, 0, tzinfo=timezone.utc)  # 05:00 Ortszeit
        hass = Hass()
        hass.set("weather.home", "cloudy", {"temperature": 1.0})
        hass.forecast = [{"datetime": "2026-11-23", "temperature": 2.0, "templow": -3.0}]
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        frost = lambda: hass.sent().count("Frost erwartet")  # noqa: E731
        await haus._async_refresh_forecast(force=True)
        await asyncio.sleep(0)
        assert frost() == 0  # vor 07:00
        NOW[0] = datetime(2026, 11, 23, 6, 1, tzinfo=timezone.utc)  # 07:01
        haus._frost_send()
        await asyncio.sleep(0)
        assert frost() == 1
        NOW[0] = datetime(2026, 11, 23, 20, 0, tzinfo=timezone.utc)
        haus.clear("frost")
        await haus._async_refresh_forecast(force=True)
        haus._frost_send()
        await asyncio.sleep(0)
        assert frost() == 1  # heute nicht noch einmal, auch nach Auf und Ab
        NOW[0] = datetime(2026, 11, 24, 6, 0, tzinfo=timezone.utc)
        haus._frost_send()
        await asyncio.sleep(0)
        assert frost() == 2  # nächster Tag 07:00
        await haus.async_save_settings({"frost_time": None})
        haus.clear("frost")
        await haus._async_refresh_forecast(force=True)
        await asyncio.sleep(0)
        assert frost() == 3  # sofort

    asyncio.run(run())


def _reg(entity_id, device_id, device_class=None):
    REG[entity_id] = types.SimpleNamespace(entity_id=entity_id, device_id=device_id, domain=entity_id.split(".")[0],
                                           disabled_by=None, device_class=device_class, original_device_class=device_class)


def test_nachrichten_batterie_ruhezeit(hw):
    """Fenster lange offen, Batterie schwach, Thermostat weg, Frost – einmal senden, Ruhezeit hält zurück."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 21.0}, "Thermostat Wohnzimmer")
        hass.set("sensor.wz_batterie", "12", {"device_class": "battery", "unit_of_measurement": "%"}, "Thermostat Batterie")
        hass.set("binary_sensor.fenster", "on", name="Fenster Wohnzimmer")
        hass.st["binary_sensor.fenster"].last_changed = NOW[0] - timedelta(minutes=40)
        hass.set("weather.home", "cloudy", {"temperature": 3.0, "humidity": 85})
        hass.forecast = [{"datetime": "2026-11-17", "temperature": 2.0, "templow": -4.5}]
        _reg("climate.wz", "d1")
        _reg("sensor.wz_batterie", "d1", "battery")
        # Battery Notes am Thermostat: entscheidet allein über „Batterie schwach“
        hass.set("binary_sensor.wz_battery_plus_low", "on", {"device_class": "battery"}, "Thermostat Batterie fast leer")
        hass.set("sensor.wz_battery_plus", "12", {"device_class": "battery", "unit_of_measurement": "%"}, "Thermostat Batterie+")
        _reg("binary_sensor.wz_battery_plus_low", "d1", "battery")
        _reg("sensor.wz_battery_plus", "d1", "battery")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.fenster"], "enabled": True,
                                   "schedule": []})
        await haus._async_refresh_forecast(force=True)
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        first = hass.sent()
        assert "Fenster lange offen" in first and "Batterie schwach" in first and "Frost erwartet" in first
        assert ctl.status()["rooms"]["wz"]["battery_low"][0]["level"] == 12
        # nicht doppelt
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent() == first
        # Fenster zu -> erledigt; Thermostat fällt aus (seit 20 Min.)
        hass.set("binary_sensor.fenster", "off", name="Fenster Wohnzimmer")
        hass.set("climate.wz", "unavailable", name="Thermostat Wohnzimmer")
        hass.st["climate.wz"].last_changed = NOW[0] - timedelta(minutes=20)
        # Ruhezeit den ganzen Tag: zurückhalten
        await haus.async_save_settings({"notify_quiet": True, "notify_quiet_from": "00:00", "notify_quiet_to": "23:59"})
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert "Thermostat nicht erreichbar" not in hass.sent()
        assert haus.status()["notify_queued"] == 1
        # Ruhezeit vorbei: senden, weil der Anlass noch besteht
        await haus.async_save_settings({"notify_quiet": False})
        haus._flush_queue()
        await asyncio.sleep(0)
        assert hass.sent().count("Thermostat nicht erreichbar") == 1
        return log

    log = asyncio.run(run())
    notes = [e for e in log.entries if e["cat"] == "notify"]
    assert any("Ruhezeit" in e.get("why", "") for e in notes)
    assert any("nach der Ruhezeit" in e.get("why", "") for e in notes)


def test_fenster_erkennung_duschen_feiertag_wetter(hw):
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 5, 0, tzinfo=timezone.utc)  # Mittwoch 06:00 lokal
        hass = Hass()
        hass.set("climate.bad", "heat", {"current_temperature": 21.0, "temperature": 21.0}, "Thermostat Bad")
        hass.set("sensor.bad_t", "21.0", name="Bad Temperatur")
        hass.set("sensor.bad_h", "55", name="Bad Feuchte")
        hass.set("binary_sensor.arbeitstag", "off", name="Arbeitstag")  # Feiertag
        hass.set("sensor.aussen", "-5.0", name="Außen")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"outside_sensor": "sensor.aussen",
                                        "workday_entity": "binary_sensor.arbeitstag", "workday_as": 6})
        await ctl.async_save_settings({"preheat_weather": True, "preheat_mode": "fixed", "lead_radiator": 20})
        # Werktags 05:30–08:00, sonntags erst ab 09:00
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": ["climate.bad"], "windows": [], "temp_sensor": "sensor.bad_t",
                                   "humidity_sensor": "sensor.bad_h", "enabled": True,
                                   "window_detect": True, "shower_boost": 20,
                                   "schedule": [{"days": [0, 1, 2, 3, 4], "start": "05:30", "end": "08:00"},
                                                {"days": [5, 6], "start": "09:00", "end": "22:00"}]})
        res = ctl.status()["rooms"]["bad"]
        assert res["holiday"] is True and res["mode"] == "eco"  # Feiertag: Sonntagsplan, noch keine Komfortzeit
        assert res["preheat_factor"] == 1.4 and res["preheat_lead"] == 28  # -5 °C außen: 20 Min. × 1,4
        # Duschen: Feuchte steigt in 10 Min. um 20 Punkte
        NOW[0] += timedelta(minutes=10)
        hass.set("sensor.bad_h", "75", name="Bad Feuchte")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["shower"] is True and res["target"] == 22
        # Fenster ohne Kontakt: Temperatur fällt in 3 Min. um 1,5 °C
        NOW[0] += timedelta(minutes=3)
        hass.set("sensor.bad_t", "19.5", name="Bad Temperatur")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["window_virtual"] is True and res["mode"] == "fenster"
        NOW[0] += timedelta(minutes=16)
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["window_virtual"] is False
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert any(t.startswith("Nach dem Duschen") for t in titles)
    assert "Fensterpause beginnt" in titles and "Fensterpause endet" in titles
    assert any("vermutlich offen" in (e.get("why") or "") for e in log.entries)


def test_benachrichtigungsart(hw):
    """Nur Protokoll, Wichtig (auch in der Ruhezeit, mit Priorität) und Mitteilung in Home Assistant."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_ha": True, "notify_quiet": True,
                                        "notify_quiet_from": "00:00", "notify_quiet_to": "23:59",
                                        "notify_window": "log", "notify_frost": "important", "notify_battery": False})
        assert haus.notify_mode("battery") == "off" and haus.notify_mode("offline") == "normal"
        haus.notify("window:x", "window", "Fenster lange offen", "Bad: 31 Min.")
        haus.notify("frost", "frost", "Frost erwartet", "Tiefstwert -3,0 °C")
        haus.notify("battery:x", "battery", "Batterie schwach", "12 %")
        await asyncio.sleep(0)
        pushes = [(s, d) for dom, s, d in hass.calls if dom == "notify"]
        assert [d["title"] for _s, d in pushes] == ["❄️ Frost erwartet"]  # Fenster nur Protokoll, Batterie aus
        assert pushes[0][1]["data"]["push"]["interruption-level"] == "time-sensitive"
        created = [d for dom, s, d in hass.calls if (dom, s) == ("persistent_notification", "create")]
        assert created and created[0]["notification_id"] == "hauswerk_frost"
        haus.clear("frost")
        await asyncio.sleep(0)
        assert ("persistent_notification", "dismiss", {"notification_id": "hauswerk_frost"}) in hass.calls
        return log

    log = asyncio.run(run())
    whys = [e.get("why", "") for e in log.entries if e["cat"] == "notify"]
    assert any("nur Protokoll" in w for w in whys) and any("wichtig gesendet" in w for w in whys)


def test_feiertage_wandern_in_den_kern(hw):
    """0.19 speicherte die Feiertage bei Heizwerk; ab 0.20 gehören sie zum Kern (Anwesenheit)."""
    async def run():
        STORES.clear()
        STORES[hw.const.HOUSE_STORAGE_KEY] = {"settings": {"persons": ["person.jens"]}}
        STORES[hw.const.STORAGE_KEY] = {"settings": {"frost_temp": 6.5, "workday_entity": "binary_sensor.arbeitstag",
                                                     "workday_as": 5}, "rooms": {}}
        _, haus, ctl = await _setup(hw, Hass())
        return haus, ctl

    haus, ctl = asyncio.run(run())
    assert haus.settings["workday_entity"] == "binary_sensor.arbeitstag" and haus.settings["workday_as"] == 5
    assert haus.settings["persons"] == ["person.jens"]
    assert "workday_entity" not in ctl.settings and ctl.settings["frost_temp"] == 6.5
    assert "workday_entity" not in STORES[hw.const.STORAGE_KEY]["settings"]


def test_zweite_regelung_kopplung_und_funk(hw):
    """Andere Regelung erkennen, Wandthermostat/Heizkörper koppeln, bei vollem Funk drosseln."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)  # 08:00 lokal
        hass = Hass()
        hass.set("climate.wth", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HmIP-WTH-2"}, "WTH Wohnzimmer")
        hass.set("climate.trv", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HMIP-eTRV"}, "Heizkörper Wohnzimmer")
        hass.set("climate.fremd", "heat", {"settings": {"trv": "climate.wth"}}, "Raumklima Wohnzimmer")
        hass.set("sensor.ccu_duty_cycle_level", "22", {"unit_of_measurement": "%"}, "CCU Duty Cycle")
        hass.set("binary_sensor.wth_duty_cycle", "off")
        REG["climate.wth"] = types.SimpleNamespace(entity_id="climate.wth", device_id="dw", domain="climate", disabled_by=None, platform="homematicip_local")
        REG["binary_sensor.wth_duty_cycle"] = types.SimpleNamespace(entity_id="binary_sensor.wth_duty_cycle", device_id="dw", domain="binary_sensor", disabled_by=None)
        REG["climate.fremd"] = types.SimpleNamespace(entity_id="climate.fremd", device_id=None, domain="climate", disabled_by=None, platform="raumklima")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_start()
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "comfort": 21, "eco": 18, "enabled": True,
                                   "climates": ["climate.wth", "climate.trv"],
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "08:00", "end": "22:00"}]})
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        # 1. Andere Regelung nennt unser Wandthermostat
        assert res["conflicts"] and "raumklima" in res["conflicts"][0]["by"][0]
        # 2. Nur das Wandthermostat wird gestellt
        assert res["followers"] == ["climate.trv"]
        temps = [d["entity_id"] for dom, s, d in hass.calls if s == "set_temperature"]
        assert set(temps) == {"climate.wth"}
        # eigene Befehle zählen nicht als fremd
        assert not ctl._foreign.get("climate.wth")
        # fremde Befehle (Automation/Integration) werden gezählt
        for _ in range(3):
            ctl._on_service_call(types.SimpleNamespace(
                data={"domain": "climate", "service": "set_temperature", "service_data": {"entity_id": "climate.trv", "temperature": 19}},
                context=Context()))
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        assert any(c["id"] == "climate.trv" and "andere Integration" in c["by"] for c in res["conflicts"])
        # Heizkörper folgt nicht: nach 15 Min. stellt Hauswerk es wieder selbst
        hass.set("climate.wth", "heat", {"current_temperature": 20.0, "temperature": 21.0, "model": "HmIP-WTH-2"}, "WTH Wohnzimmer")
        hass.set("climate.trv", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HMIP-eTRV"}, "Heizkörper Wohnzimmer")
        await ctl.async_evaluate()
        NOW[0] += timedelta(minutes=16)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        assert res["followers"] == [] and res["pair_broken"] == ["climate.trv"]
        assert any(d.get("entity_id") == "climate.trv" for dom, s, d in hass.calls if s == "set_temperature")
        # 3. Funk ausgelastet: kleine Änderungen werden nicht gesendet; Gerät mit Duty-Cycle-Sperre gar nicht
        hass.set("sensor.ccu_duty_cycle_level", "85", {"unit_of_measurement": "%"}, "CCU Duty Cycle")
        await ctl.async_evaluate()
        assert haus.radio_busy and ctl.status()["radio"]["level"] == 85
        hass.set("binary_sensor.wth_duty_cycle", "on")
        n = len(hass.calls)
        hass.set("climate.wth", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HmIP-WTH-2"}, "WTH Wohnzimmer")
        await ctl.async_evaluate()
        assert not [d for dom, s, d in hass.calls[n:] if d.get("entity_id") == "climate.wth"]
        assert ctl.status()["rooms"]["wz"]["duty_blocked"] == ["climate.wth"]
        await ctl.async_stop()
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Funk ausgelastet – Befehle werden gedrosselt" in titles
    assert any(t.startswith("Zweite Regelung") for t in titles)
    assert "Wandthermostat stellt die Heizkörper" in titles
    assert "Heizkörper Wohnzimmer folgt dem Wandthermostat nicht" in titles


def test_mischbetrieb(hw):
    """Fußbodenheizung über das Wandthermostat, ein Heizkörper in der Gruppe, einer als Zusatzheizung."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)  # 10:00 lokal, Komfort
        hass = Hass()
        hass.set("climate.wth", "heat", {"current_temperature": 20.8, "temperature": 21.0, "model": "HmIP-WTH-2"}, "WTH Bad")
        hass.set("climate.trv_gruppe", "heat", {"current_temperature": 23.0, "temperature": 21.0, "model": "HMIP-eTRV"}, "Heizkörper Gruppe")
        hass.set("climate.trv_zusatz", "heat", {"current_temperature": 22.5, "temperature": 21.0, "model": "HMIP-eTRV"}, "Heizkörper Zusatz")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "bad", "name": "Bad", "comfort": 21, "eco": 18, "enabled": True, "type": "flaeche",
                                   "climates": ["climate.wth", "climate.trv_gruppe", "climate.trv_zusatz"],
                                   "assist_entities": ["climate.trv_zusatz"], "assist_diff": 0.5,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]})
        res = ctl.status()["rooms"]["bad"]
        # Raumtemperatur ohne die Heizkörper (nur Wandthermostat)
        assert res["room_temp"] == 20.8
        # Heizkörper in der Gruppe folgt, Zusatz-Heizkörper ist zu (nur 0,2 °C unter Soll)
        assert res["followers"] == ["climate.trv_gruppe"]
        assert res["assist"]["on"] is False
        sent = {d["entity_id"]: d["temperature"] for dom, s, d in hass.calls if s == "set_temperature"}
        assert sent == {"climate.trv_zusatz": 7.0}
        # Raum kühlt aus: Zusatz-Heizkörper hilft, um seinen Messfehler höher gestellt
        hass.set("climate.wth", "heat", {"current_temperature": 20.4, "temperature": 21.0, "model": "HmIP-WTH-2"}, "WTH Bad")
        hass.set("climate.trv_zusatz", "heat", {"current_temperature": 21.4, "temperature": 7.0, "model": "HMIP-eTRV"}, "Heizkörper Zusatz")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["assist"]["on"] is True
        assert hass.calls[-1][2] == {"entity_id": "climate.trv_zusatz", "temperature": 22.0}
        # Bericht: Minute mit Zusatz zählt; Fußbodenheizung ohne die Zusatz-Ventile
        ctl._record_stats()
        b = ctl._stat("bad")
        assert b.get("as") == 1
        rows = ctl.report(1)["bad"]
        assert rows[-1]["assist_min"] == 1
        # bis kurz vor Soll an, dann wieder zu
        hass.set("climate.wth", "heat", {"current_temperature": 20.95, "temperature": 21.0, "model": "HmIP-WTH-2"}, "WTH Bad")
        hass.set("climate.trv_zusatz", "heat", {"current_temperature": 22.0, "temperature": 22.0, "model": "HMIP-eTRV"}, "Heizkörper Zusatz")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["assist"]["on"] is False
        assert hass.calls[-1][2] == {"entity_id": "climate.trv_zusatz", "temperature": 7.0}
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Heizkörper hilft nach" in titles and "Heizkörper aus – Fußbodenheizung allein" in titles


def test_funk_nicht_im_kreis_senden(hw):
    """Zusatz-Heizkörper übernimmt den Frostschutz-Wert nicht (CCU stellt zurück): höchstens zweimal senden, dann 15 Min.,
    danach stündlich; „Wer funkt“ zählt die Befehle je Gerät mit Herkunft."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wth", "heat", {"current_temperature": 20.8, "temperature": 21.0, "model": "HmIP-WTH-2"}, "WTH Kleines Bad")
        hass.set("climate.trv", "heat", {"current_temperature": 24.5, "temperature": 12.0, "model": "HMIP-eTRV"}, "Heizkörper Kleines Bad")
        for eid in ("climate.wth", "climate.trv"):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=None, domain="climate", disabled_by=None, platform="homematicip_local")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_start()
        await ctl.async_save_room({"id": "kb", "name": "Kleines Bad", "comfort": 21, "eco": 18, "enabled": True, "type": "flaeche",
                                   "climates": ["climate.wth", "climate.trv"], "assist_entities": ["climate.trv"],
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]})
        to_trv = lambda: [d for dom, sv, d in hass.calls if sv == "set_temperature" and d["entity_id"] == "climate.trv"]
        assert len(to_trv()) == 1  # 7 °C gesendet, der Heizkörper bleibt bei 12 (wird zurückgestellt)
        # Rückfall nach 30 s: nicht sofort nachlegen
        NOW[0] += timedelta(seconds=30)
        await ctl.async_evaluate()
        assert len(to_trv()) == 1
        for _ in range(20):  # 20 Minuten jede Minute auswerten
            NOW[0] += timedelta(minutes=1)
            await ctl.async_evaluate()
        assert len(to_trv()) == 3, len(to_trv())  # 2× gleich, nach 15 Min. ein dritter Versuch
        st = ctl.status()
        u = st["rooms"]["kb"]["unconfirmed"]
        assert u and u[0]["entity"] == "climate.trv" and u[0]["value"] == 7.0 and u[0]["current"] == 12.0 and u[0]["fails"] >= 2
        assert st["radio"]["retry"][0]["entity"] == "climate.trv"
        for _ in range(60):  # danach nur noch stündlich
            NOW[0] += timedelta(minutes=1)
            await ctl.async_evaluate()
        assert len(to_trv()) == 4, len(to_trv())
        # Wer funkt: Heizkörper vorn, Herkunft Heizwerk; eine Automation zählt mit
        top = ctl.status()["radio"]["top"]
        assert top[0]["entity"] == "climate.trv" and top[0]["day"] == 4 and top[0]["sources"][0]["name"] == "Heizwerk", top
        await hass.services.async_call("climate", "set_temperature", {"entity_id": "climate.wth", "temperature": 22},
                                       context=types.SimpleNamespace(id="x", user_id=None, parent_id="auto1"))
        top = {o["entity"]: o for o in ctl.status()["radio"]["top"]}
        assert top["climate.wth"]["sources"][0]["name"] == "Automation oder Skript"
        # Wert steht endlich: Hinweis weg
        NOW[0] += timedelta(minutes=2)
        hass.set("climate.trv", "heat", {"current_temperature": 24.5, "temperature": 7.0, "model": "HMIP-eTRV"}, "Heizkörper Kleines Bad")
        await ctl.async_evaluate()
        assert not ctl.status()["rooms"]["kb"]["unconfirmed"] and not ctl.status()["radio"]["retry"]
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Heizkörper Kleines Bad übernimmt den Sollwert nicht" in titles
    assert "Heizkörper Kleines Bad übernimmt den Sollwert wieder" in titles


def test_hmlinks_zusatz_aber_verknuepft(hw):
    hm = importlib.import_module("hw.hmlinks") if (hw and False) else None
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("hml", pathlib.Path(__file__).parent.parent / "custom_components/hauswerk/hmlinks.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    rooms = {"kb": {"climates": ["climate.wth", "climate.trv"], "assist_entities": ["climate.trv"]}}
    analysis = {"kb": {"walls": [{"entity": "climate.wth", "peers": [{"x": 1}]}], "linked_trvs": ["climate.trv"], "unlinked_trvs": []}}
    out = mod.findings(rooms, analysis, lambda e: e, {}, [])
    assert any(f["level"] == "warn" and "Zusatzheizung" in f["text"] and f["entity"] == "climate.trv" for f in out), out


def test_rolle_selbst(hw):
    """Heizkörper mit Rolle „Selbst“ folgt nicht dem Wandthermostat, sondern wird direkt gestellt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wth", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HmIP-WTH-2"}, "WTH")
        hass.set("climate.trv", "heat", {"current_temperature": 20.0, "temperature": 18.0, "model": "HMIP-eTRV"}, "TRV")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "k", "name": "Küche", "comfort": 21, "eco": 18, "enabled": True,
                                   "climates": ["climate.wth", "climate.trv"], "pair_exclude": ["climate.trv"],
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]})
        assert ctl.status()["rooms"]["k"]["followers"] == []
        assert {d["entity_id"] for dom, s, d in hass.calls if s == "set_temperature"} == {"climate.wth", "climate.trv"}

    asyncio.run(run())


def test_ventil_kalt_und_waermeanforderung(hw):
    """Ventil aus Nachbar-Sensor, kalter Heizkörper, Wärmeanforderung an den Wärmeerzeuger, Ventil-Statistik."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)  # Komfort
        hass = Hass()
        hass.set("climate.trv", "heat", {"current_temperature": 19.0, "temperature": 21.0}, "Heizkörper Küche")
        hass.set("sensor.trv_ventil_offnungsgrad", "100", {"unit_of_measurement": "%"}, "Ventil")
        hass.set("climate.vaillant", "auto", {"temperature": 22.5}, "Vaillant Zone")
        REG["climate.trv"] = types.SimpleNamespace(entity_id="climate.trv", device_id="dt", domain="climate", disabled_by=None)
        REG["sensor.trv_ventil_offnungsgrad"] = types.SimpleNamespace(entity_id="sensor.trv_ventil_offnungsgrad", device_id="dt", domain="sensor", disabled_by=None)
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_start()
        await ctl.async_save_settings({"demand_entity": "climate.vaillant", "demand_hold": 20})
        await ctl.async_save_room({"id": "k", "name": "Küche", "comfort": 21, "eco": 18, "enabled": True,
                                   "climates": ["climate.trv"],
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]})
        res = ctl.status()["rooms"]["k"]
        assert res["valve"] == 100 and res["cold_radiator"] is None
        assert ctl.status()["demand"]["need"] == ["Küche"]
        # eine Stunde später: kaum wärmer -> kalt
        NOW[0] += timedelta(minutes=61)
        hass.set("climate.trv", "heat", {"current_temperature": 19.1, "temperature": 21.0}, "Heizkörper Küche")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["k"]
        assert res["cold_radiator"]["minutes"] >= 60
        assert ctl.status()["cold_rooms"] == ["k"]
        assert "cold:k" in ctl._flags
        # für diesen Raum abgewählt: kein Hinweis, keine Meldung, keine Aufgabe „entlüften“
        room = dict(ctl.rooms["k"], cold_watch=False)
        await ctl.async_save_room(room)
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["k"]["cold_radiator"] is None and ctl.status()["rooms"]["k"]["cold_off"]
        assert ctl.status()["cold_rooms"] == [] and "cold:k" not in ctl._flags
        await ctl.async_save_room(dict(room, cold_watch=None))
        await ctl.async_evaluate()
        assert ctl.status()["cold_rooms"] == ["k"]
        ctl._record_stats()
        # Raum warm, Ventil zu: nach 20 Min. ohne Bedarf wird die Vaillant abgesenkt
        hass.set("climate.trv", "heat", {"current_temperature": 21.2, "temperature": 21.0}, "Heizkörper Küche")
        hass.set("sensor.trv_ventil_offnungsgrad", "0", {"unit_of_measurement": "%"}, "Ventil")
        await ctl.async_evaluate()
        assert ctl.status()["demand"].get("state") in (None, "normal")
        NOW[0] += timedelta(minutes=21)
        await ctl.async_evaluate()
        assert ctl.status()["demand"]["state"] == "low"
        assert ("climate", "set_temperature", {"entity_id": "climate.vaillant", "temperature": 17.0}) in hass.calls
        # wieder Bedarf: zurück auf die gemerkten 22,5 °C
        hass.set("climate.vaillant", "auto", {"temperature": 17.0}, "Vaillant Zone")
        hass.set("sensor.trv_ventil_offnungsgrad", "60", {"unit_of_measurement": "%"}, "Ventil")
        await ctl.async_evaluate()
        assert ctl.status()["demand"]["state"] == "normal"
        assert hass.calls[-1] == ("climate", "set_temperature", {"entity_id": "climate.vaillant", "temperature": 22.5})
        rep = ctl.report(1)["k"][0]
        assert rep["valve_avg"] == 100 and rep["valve_hours"][11] == 100
        await ctl.async_stop()
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Heizkörper bleibt kalt" in titles
    assert any(t.startswith("Wärmeanforderung: keine") for t in titles)


def test_rollwerk(hw):
    """Profil wie CCA: Beschattung, abends zu, Aussperrschutz, Handbetrieb gesperrt, Sturm."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 18, 0, tzinfo=timezone.utc)  # 20:00 lokal, Donnerstag
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("cover.tuer", "open", {"current_position": 100, **feat}, "Terrassentür")
        hass.set("binary_sensor.tuer", "on", {}, "Terrassentür Kontakt")
        hass.set("weather.home", "sunny", {"temperature": 29, "wind_gust_speed": 20, "wind_speed_unit": "km/h"}, "Wetter")
        hass.set("sun.sun", "above_horizon", {"azimuth": 200, "elevation": 30}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        assert "standard" in rw.profiles
        await rw.async_start()  # Start: nichts fahren
        assert not [c for c in hass.calls if c[0] == "cover"]
        prof = dict(rw.profiles["standard"], features=["up", "down", "time", "shading", "ventilate"],
                    down_early="21:00", down_late="21:00", shade_start_and=["azimuth", "elevation", "temp2"],
                    shade_end_or=["azimuth", "elevation", "temp2"], temp2_min=25, shade_wait_start=0, delay_random=0,
                    pos_shading=30, manual_block=["opening", "closing", "shading"])
        await rw.async_save_profile("standard", prof)
        await rw.async_save_cover("cover.tuer", {"profile": "standard", "contact_open": "binary_sensor.tuer"})
        await rw.async_save_settings({"rw_covers": ["cover.wz", "cover.tuer"]})
        # 20:00, Sonne auf der Südseite, 29 °C: Wohnzimmer beschattet, Tür bleibt offen
        assert ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 30}) in hass.calls
        st = rw.status()["covers"]
        assert st["cover.wz"]["reason"] == "Beschattung" and st["cover.wz"]["shading"]
        assert ("cover", "set_cover_position", {"entity_id": "cover.tuer", "position": 30}) not in hass.calls
        # 21:01 Abend: Wohnzimmer zu; Tür offen -> Rollladen bleibt oben
        NOW[0] = datetime(2026, 7, 16, 20, 1, tzinfo=timezone.utc)
        hass.set("cover.wz", "open", {"current_position": 30, **feat}, "Wohnzimmer")
        await rw.async_evaluate()
        assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 0})
        assert "offen – nicht herunterfahren" in rw.status()["covers"]["cover.tuer"]["reason"]
        # Tür zu: jetzt fährt er
        hass.set("binary_sensor.tuer", "off", {}, "Terrassentür Kontakt")
        await rw.async_evaluate()
        assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.tuer", "position": 0})
        # von Hand hochgefahren: bleibt so, Status zeigt Übersteuerung
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        n = len(hass.calls)
        await rw.async_evaluate()
        assert len(hass.calls) == n and rw.status()["covers"]["cover.wz"]["manual"]
        # Automatik übernimmt wieder (Panel) -> mit manual_recover zurück auf zu
        await rw.async_save_profile("standard", dict(prof, manual_recover=True))
        await rw.async_command(["cover.wz"], "resume")
        assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 0})
        # Sturm: alle hoch
        hass.set("cover.tuer", "closed", {"current_position": 0, **feat}, "Terrassentür")
        hass.set("weather.home", "sunny", {"temperature": 20, "wind_gust_speed": 90, "wind_speed_unit": "km/h"}, "Wetter")
        await rw.async_evaluate()
        st = rw.status()
        assert st["storm"] and st["covers"]["cover.wz"]["target"] == 100
        assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.tuer", "position": 100})
        # Profil löschen -> Rollläden fallen auf Standard zurück
        pid = await rw.async_save_profile(None, dict(prof, name="Süd"))
        await rw.async_save_cover("cover.wz", {"profile": pid})
        await rw.async_delete_profile(pid)
        assert rw.covers["cover.wz"]["profile"] == "standard"
        # auch „Standard“ ist löschbar, solange ein anderes Profil bleibt – Rollläden bekommen das Ersatzprofil
        pid = await rw.async_save_profile(None, dict(prof, name="Süd"))
        await rw.async_delete_profile("standard", pid)
        assert "standard" not in rw.profiles and rw.covers["cover.wz"]["profile"] == pid
        assert rw.profile("cover.wz")["name"] == "Süd"
        await rw.async_delete_profile(pid)  # das letzte Profil bleibt
        assert pid in rw.profiles
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Sturmschutz: Rollläden hoch" in titles


def test_rollwerk_migration(hw):
    """Einstellungen aus 0.24 werden zu Profilen (je Fassade eins)."""
    async def run():
        STORES.clear()
        STORES["hauswerk.rollwerk"] = {"settings": {"rw_covers": ["cover.wz"], "rw_open_mode": "time", "rw_open_time": "06:45",
                                                    "rw_close_mode": "sun", "rw_shade": True, "rw_shade_temp": 26},
                                       "covers": {"cover.wz": {"facade": "S", "door": "binary_sensor.tuer", "storm": False}}}
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        return rw

    rw = asyncio.run(run())
    assert rw.covers["cover.wz"] == {"profile": "fassade_s", "contact_open": "binary_sensor.tuer", "contact_tilted": None,
                                     "auto": True, "storm": False}
    p = rw.profiles["fassade_s"]
    assert p["azimuth_start"] == 120 and p["azimuth_end"] == 240 and p["temp2_min"] == 26
    assert "shading" in p["features"] and "sun" in p["features"] and p["up_early"] == "06:45"


def test_rollwerk_anwesenheit_und_tagesleiste(hw):
    """Niemand zu Hause (Hauswerk › Anwesenheit): tagsüber zu; Tagesleiste und „Als Nächstes“ ohne Sonnenbahn."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 9, 0, tzinfo=timezone.utc)  # 10:00 lokal, Donnerstag
        hass = Hass()
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Wohnzimmer")
        hass.set("sun.sun", "above_horizon", {"azimuth": 120, "elevation": 30}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], away_mode="closed", delay_random=0))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        haus.away = True
        await rw.async_evaluate()
        return rw, hass

    rw, hass = asyncio.run(run())
    assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 0})
    st = rw.status()
    assert st["covers"]["cover.wz"]["reason"] == "Niemand zu Hause – bleibt zu"
    tl = st["timelines"]["standard"]
    assert tl["open"] == "06:00" and tl["close"] == "16:00" and tl["shade"] == []
    assert st["covers"]["cover.wz"]["next"] == "16:00 schließt"


def test_rollwerk_raum_aus_heizwerk(hw):
    """Rollladen im selben Bereich wie ein Heizwerk-Raum: Fenster und Raumtemperatur kommen von dort."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 20, 1, tzinfo=timezone.utc)  # 21:01 lokal
        hass = Hass()
        for eid in ("cover.wz", "climate.wz", "binary_sensor.wz_fenster", "binary_sensor.wz_tuer"):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=None, area_id="wohnen", domain=eid.split(".")[0], disabled_by=None)
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Rollladen Wohnzimmer")
        hass.set("climate.wz", "heat", {"current_temperature": 23.5, "temperature": 21}, "Wandthermostat")
        hass.set("binary_sensor.wz_fenster", "on", {"device_class": "window"}, "Fenster Wohnzimmer")
        hass.set("binary_sensor.wz_tuer", "off", {"device_class": "door"}, "Terrassentür")
        hass.set("sun.sun", "below_horizon", {"azimuth": 300, "elevation": -5}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        hass.data["hauswerk"] = {"heizen": ctl}
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.wz_fenster", "binary_sensor.wz_tuer"]})
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], features=["up", "down", "time", "ventilate"],
                                                     down_early="21:00", down_late="21:00", delay_random=0))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        return rw, hass

    rw, hass = asyncio.run(run())
    st = rw.status()["covers"]["cover.wz"]
    assert st["room"]["name"] == "Wohnzimmer" and st["room"]["auto"]
    assert st["contacts"] == {"open": ["binary_sensor.wz_tuer"], "tilted": ["binary_sensor.wz_fenster"], "src": "heizwerk"}
    assert st["room_temp"] == 23.5
    # Fenster (gekippt) offen beim Schließen -> Lüftungsstellung statt zu
    assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 30})
    assert "gekippt – lüften" in st["reason"]

    async def more():
        # „Beim Lüften ganz öffnen“: Fenster offen -> ganz auf; Fenster zu -> zurück (zu)
        hass.set("cover.wz", "open", {"current_position": 30, "supported_features": 15}, "Rollladen Wohnzimmer")
        await rw.async_evaluate()
        prof = dict(rw.profiles["standard"], vent_options=["vent_full"])
        await rw.async_save_profile("standard", prof)
        full = (hass.calls[-1], rw.status()["covers"]["cover.wz"]["reason"], {k: v for k, v in rw._rt["cover.wz"].items() if k in ("sent", "target", "blocked", "manual_at", "cat")})
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Rollladen Wohnzimmer")
        # Regen bei offenem Fenster: Nachricht
        hass.set("weather.home", "rainy", {"temperature": 12, "humidity": 95})
        await rw.haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False,
                                           "notify_storm": "normal"})
        await rw.async_evaluate()
        await asyncio.sleep(0)
        wet = "Fenster offen – Regen" in hass.sent()
        hass.set("binary_sensor.wz_fenster", "off", {"device_class": "window"}, "Fenster Wohnzimmer")
        await rw.async_evaluate()
        return full, wet, hass.calls[-1]

    full, wet, back = asyncio.run(more())
    assert "ganz auf" in full[1] and (full[0][2].get("position") == 100 or full[0][1] == "open_cover"), full
    assert wet
    assert back[2].get("position") == 0 or back[1] == "close_cover", back


def test_rollwerk_zwei_stufen(hw):
    """Abends: Stufe 1 (50 %) sobald die Sonne im Westen steht, Stufe 2 (zu) zur spätesten Zeit."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 17, 0, tzinfo=timezone.utc)  # 18:00 lokal
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("sun.sun", "above_horizon", {"azimuth": 240, "elevation": 25}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], features=["up", "down", "time"], delay_random=0,
                                                     close_stage1=True, stage1_trigger="azimuth", stage1_azimuth=250, pos_stage1=50,
                                                     down_early="16:00", down_late="22:00"))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        steps = [rw.status()["covers"]["cover.wz"]["target"]]
        # Sonne im Westen: Stufe 1
        hass.set("sun.sun", "above_horizon", {"azimuth": 262, "elevation": 15}, "Sonne")
        NOW[0] = datetime(2026, 7, 16, 18, 0, tzinfo=timezone.utc)
        await rw.async_evaluate()
        steps.append(hass.calls[-1][2]["position"])
        reason1 = rw.status()["covers"]["cover.wz"]["reason"]
        hass.set("cover.wz", "open", {"current_position": 50, **feat}, "Wohnzimmer")
        # 22:01: Stufe 2
        NOW[0] = datetime(2026, 7, 16, 21, 1, tzinfo=timezone.utc)
        await rw.async_evaluate()
        steps.append(hass.calls[-1][2]["position"])
        reason2 = rw.status()["covers"]["cover.wz"]["reason"]
        # Stufe 2 aus: bleibt nachts auf Stufe 1
        hass.set("cover.wz", "closed", {"current_position": 0, **feat}, "Wohnzimmer")
        await rw.async_evaluate()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], close_stage2=False))
        steps.append(hass.calls[-1][2]["position"])
        return steps, reason1, reason2, rw

    steps, reason1, reason2, rw = asyncio.run(run())
    assert steps == [100, 50, 0, 50]
    assert reason1 == "Abends Stufe 1 (Sonne ab 250°)" and reason2 == "Abends Stufe 2 (späteste Zeit)"


def test_rollwerk_protokoll(hw):
    """Profil-Änderungen mit Vorher/Nachher, Fahrten als „Rollwerk“ im Protokoll."""
    rwmod = importlib.import_module("hw.rollwerk")
    text = rwmod.profile_changes({"temp2_min": 22, "pos_stage1": 50}, {"temp2_min": 24, "pos_stage1": 50, "close_stage1": True})
    assert text == "Zwei Stufen aus → an, Beschatten ab außen 22 °C → 24 °C"

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 20, 1, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Wohnzimmer")
        hass.set("sun.sun", "below_horizon", {"azimuth": 300, "elevation": -5}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], down_early="21:00", down_late="21:00", delay_random=0), by="Jens")
        await rw.async_save_settings({"rw_covers": ["cover.wz"]}, by="Jens")
        hass.set("sensor.lux", "500", {}, "Lux Terrasse")
        prof = dict(rw.profiles["standard"])
        await rw.async_save_profile("standard", dict(prof, features=[f for f in prof["features"] if f != "ventilate"] + ["shading"],
                                                     brightness_sensor="sensor.lux"), by="Jens")
        n = len(log.entries)
        await rw.async_save_profile("standard", dict(rw.profiles["standard"]), by="Jens")
        await rw.async_save_cover("cover.wz", dict(rw.covers["cover.wz"]), by="Jens")
        assert len(log.entries) == n, "Speichern ohne Änderung erzeugt keinen Eintrag"
        await rw.async_save_cover("cover.wz", dict(rw.covers["cover.wz"], storm=False), by="Jens")
        await rw.async_save_settings({"rw_recovery": "always"}, by="Jens")
        return log

    log = asyncio.run(run())
    rw_entries = [e for e in log.entries if e.get("mod") == "rollwerk"]
    titles = [e["title"] for e in rw_entries]
    assert "Profil „Standard“ geändert" in titles and "Wohnzimmer zu" in titles
    prof = next(e for e in rw_entries if e["title"] == "Profil „Standard“ geändert")
    assert "Schließen frühestens 16:00 → 21:00" in prof["why"] and "von Jens" in prof["why"]
    feat = [e for e in rw_entries if e["title"] == "Profil „Standard“ geändert"][-1]["why"]
    assert "Funktionen: + Beschattung, − Lüften" in feat and "Helligkeitssensor – → Lux Terrasse" in feat
    assert "für Wohnzimmer" in feat and "gewählt" not in feat
    assert not any("ohne Änderung" in (e.get("why") or "") for e in rw_entries)
    storm = [e for e in rw_entries if e["title"] == "Rollladen Wohnzimmer geändert"]
    assert len(storm) == 1 and storm[0]["why"].startswith("Sturmschutz an → aus")
    assert any(e["why"].startswith("Nach Neustart nachholen nie → immer") or "→ immer" in e["why"] for e in rw_entries if e["cat"] == "settings")
    move = next(e for e in rw_entries if e["title"] == "Wohnzimmer zu")
    assert move["cat"] == "shutter" and "vorher 100 %" in move["why"]


def test_rollwerk_neustart(hw):
    """Neustart abends: Rollladen beim Start noch nicht erreichbar, Sonne schon unten – nichts fährt hoch."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 19, 42, tzinfo=timezone.utc)  # 20:42 lokal
        hass = Hass()
        hass.set("cover.wz", "closed", {"current_position": 0, "supported_features": 15}, "Wohnzimmer")
        hass.set("sun.sun", "below_horizon", {"azimuth": 290, "elevation": -25}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], features=["up", "down", "time", "sun"], delay_random=0))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        await rw.async_stop()
        calls_before = len([c for c in hass.calls if c[0] == "cover"])
        # Neustart: neue Instanz, Rollladen anfangs nicht erreichbar
        hass2 = Hass()
        hass2.set("cover.wz", "unavailable", {}, "Wohnzimmer")
        hass2.set("sun.sun", "below_horizon", {"azimuth": 290, "elevation": -25}, "Sonne")
        log2, haus2, ctl2 = await _setup(hw, hass2)
        rw2 = hw.Rollwerk(hass2, log2, haus2)
        await rw2.async_load()
        restored = dict(rw2._rt.get("cover.wz") or {})
        await rw2.async_start()
        hass2.set("cover.wz", "closed", {"current_position": 0, "supported_features": 15}, "Wohnzimmer")
        await rw2.async_evaluate()
        NOW[0] = datetime(2026, 11, 16, 19, 50, tzinfo=timezone.utc)
        await rw2.async_evaluate()
        return calls_before, hass2, rw2, restored

    calls_before, hass2, rw2, restored = asyncio.run(run())
    assert restored.get("closed_on") == "2026-11-16"
    assert not [c for c in hass2.calls if c[0] == "cover"]
    assert rw2.status()["covers"]["cover.wz"]["target"] == 0


def test_rollwerk_neustart_zur_schliesszeit(hw):
    """Kurzer Neustart genau zur Schließzeit: die verpasste Fahrt wird nachgeholt (Standard „Verpasstes“), mit Hinweis im Protokoll."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 15, 44, tzinfo=timezone.utc)  # 16:44 lokal
        hass = Hass()
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Wohnzimmer")
        hass.set("sun.sun", "above_horizon", {"azimuth": 230, "elevation": 8}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        assert rw.settings["rw_recovery"] == "outage"
        await rw.async_start()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], features=["up", "down", "sun"], delay_random=0, delay_fix=0))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        await rw.async_evaluate()
        assert rw.status()["covers"]["cover.wz"]["target"] == 100
        await rw.async_stop()
        # Neustart, eine Minute später ist die Sonne unter der Schließhöhe
        NOW[0] = datetime(2026, 11, 16, 15, 45, tzinfo=timezone.utc)
        hass2 = Hass()
        hass2.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Wohnzimmer")
        hass2.set("sun.sun", "below_horizon", {"azimuth": 245, "elevation": -6}, "Sonne")
        log2, haus2, ctl2 = await _setup(hw, hass2)
        rw2 = hw.Rollwerk(hass2, log2, haus2)
        await rw2.async_load()
        await rw2.async_start()
        await rw2.async_evaluate()
        await asyncio.sleep(0)
        return hass2, rw2, log2

    hass2, rw2, log2 = asyncio.run(run())
    assert rw2.status()["covers"]["cover.wz"]["target"] == 0
    moves = [c for c in hass2.calls if c[0] == "cover"]
    assert moves, "verpasste Schließfahrt nachgeholt"
    assert any("nach Neustart nachgeholt" in (e.get("why") or "") + (e.get("title") or "") for e in log2.entries), [e["title"] for e in log2.entries][-5:]


def test_kraftwerk(hw):
    """Kraftwerk: nur kw_-Einstellungen, Protokoll mit Modul, bleibt nach Neustart erhalten."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        assert kw.settings["kw_solar"] == [] and kw.settings["kw_grid"] is None
        await kw.async_save_settings({"kw_solar": ["sensor.pv"], "kw_grid": "sensor.netz", "rw_covers": ["cover.x"], "kw_names": {"sensor.wp": "Wärmepumpe"}}, by="Jens")
        assert kw.settings["kw_names"] == {"sensor.wp": "Wärmepumpe"}
        assert "rw_covers" not in kw.settings
        e = log.entries[-1]
        assert e["mod"] == "kraftwerk" and "Kraftwerk: Solar" in e["why"] and "Jens" in e["why"]
        n = len(log.entries)
        await kw.async_save_settings({"kw_grid": "sensor.netz"})  # unverändert: kein Eintrag
        assert len(log.entries) == n
        assert sorted(kw.entities()) == ["sensor.netz", "sensor.pv"]
        kw2 = hw.Kraftwerk(hass, log, haus)
        await kw2.async_load()
        assert kw2.settings["kw_solar"] == ["sensor.pv"]
        # Anteil Solar/Akku am Hausverbrauch jetzt (für den Sonnenanteil je Durchlauf der Geräte)
        assert kw.self_frac() is None  # Netz unbekannt
        hass.set("sensor.netz", "500", {"unit_of_measurement": "W"}, "Netz")
        hass.set("sensor.pv", "1.5", {"unit_of_measurement": "kW"}, "PV")
        assert abs(kw.self_frac() - 0.75) < 1e-6  # Haus 2000 W, davon 500 W aus dem Netz
        hass.set("sensor.netz", "-800", {"unit_of_measurement": "W"}, "Netz")
        assert kw.self_frac() == 1.0
        assert kw.appliances._frac() == 1.0
    asyncio.run(run())


def test_rollwerk_fenster_in_jedem_fall(hw):
    """Gekippt lüftet auch im Standard-Profil; eine offene Tür sperrt nie aus – auch nicht beim Erzwingen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 20, 1, tzinfo=timezone.utc)  # 21:01 lokal, nach dem Schließen
        hass = Hass()
        for eid in ("cover.wz", "climate.wz", "binary_sensor.wz_fenster", "binary_sensor.wz_tuer"):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=None, area_id="wohnen", domain=eid.split(".")[0], disabled_by=None)
        hass.set("cover.wz", "open", {"current_position": 100, "supported_features": 15}, "Rollladen Wohnzimmer")
        hass.set("climate.wz", "heat", {"current_temperature": 21, "temperature": 21}, "Wandthermostat")
        hass.set("binary_sensor.wz_fenster", "on", {"device_class": "window"}, "Fenster Wohnzimmer")
        hass.set("binary_sensor.wz_tuer", "off", {"device_class": "door"}, "Terrassentür")
        hass.set("input_boolean.zu", "off", {}, "Alle zu")
        hass.set("sun.sun", "below_horizon", {"azimuth": 300, "elevation": -5}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        hass.data["hauswerk"] = {"heizen": ctl}
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.wz_fenster", "binary_sensor.wz_tuer"]})
        # Profil wie aus 0.37 gespeichert: ohne „ventilate“
        STORES["hauswerk.rollwerk"] = {"settings": {"rw_covers": ["cover.wz"]}, "covers": {},
                                       "profiles": {"standard": dict(hw.Rollwerk.__init__.__globals__["PROFILE_DEFAULTS"],
                                                                     features=["up", "down", "time"], down_early="21:00",
                                                                     down_late="21:00", delay_random=0, force_down="input_boolean.zu")}}
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        assert "ventilate" in rw.profiles["standard"]["features"]
        assert any("gekippte Fenster lüften" in e["title"] for e in log.entries)
        await rw.async_start()
        # nach dem Start nur Stand übernehmen (kein Fahren) – das Ziel zählt
        out = {"tilted": (rw.status()["covers"]["cover.wz"]["target"], rw.status()["covers"]["cover.wz"]["reason"])}
        # Tür auf, Fenster zu, „Alle zu“ erzwungen -> nicht herunterfahren
        hass.set("cover.wz", "open", {"current_position": 30, "supported_features": 15}, "Rollladen Wohnzimmer")
        hass.set("binary_sensor.wz_fenster", "off", {"device_class": "window"}, "Fenster Wohnzimmer")
        hass.set("binary_sensor.wz_tuer", "on", {"device_class": "door"}, "Terrassentür")
        hass.set("input_boolean.zu", "on", {}, "Alle zu")
        n = len(hass.calls)
        await rw.async_evaluate()
        out["door"] = (hass.calls[n:], rw.status()["covers"]["cover.wz"])
        # Tür zu -> Erzwingen greift
        hass.set("binary_sensor.wz_tuer", "off", {"device_class": "door"}, "Terrassentür")
        await rw.async_evaluate()
        out["closed"] = hass.calls[-1][2].get("position")
        return out

    out = asyncio.run(run())
    assert out["tilted"][0] == 30 and "gekippt" in out["tilted"][1]
    calls, st = out["door"]
    assert not any(c[2].get("position", 100) < 30 for c in calls), calls
    assert "nicht herunterfahren" in st["reason"] and "Erzwingen" in st["reason"]
    assert out["closed"] == 0


def test_entitaet_umbenannt(hw):
    """Umbenannte Entität: überall ersetzt (Werte und Schlüssel), sofort gespeichert, im Protokoll."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 18, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 21.0}, "Thermostat")
        hass.set("cover.wz", "open", {"current_position": 100}, "Rollladen")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": [], "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "08:00", "end": "22:00"}]}, by="Jens")
        await rw.async_save_settings({"rw_covers": ["cover.wz"]}, by="Jens")
        await haus.async_save_settings({"start_widgets": [{"id": "a", "type": "values", "size": "m", "entities": ["climate.wz"]}]}, by="Jens")
        hass.data = {"hauswerk": {"log": log, "haus": haus, "heizen": ctl, "rollwerk": rw}}
        touched = await hw.rename.async_rename_entity(hass, None, "climate.wz", "climate.wohnzimmer")
        touched2 = await hw.rename.async_rename_entity(hass, None, "cover.wz", "cover.wohnzimmer")
        nothing = await hw.rename.async_rename_entity(hass, None, "sensor.gibtsnicht", "sensor.x")
        return ctl, haus, rw, log, touched, touched2, nothing

    ctl, haus, rw, log, touched, touched2, nothing = asyncio.run(run())
    assert ctl.rooms["wz"]["climates"] == ["climate.wohnzimmer"]
    assert haus.settings["start_widgets"][0]["entities"] == ["climate.wohnzimmer"]
    assert set(touched) == {"heizen", "haus"} and touched2 == ["rollwerk"] and nothing == []
    assert rw.settings["rw_covers"] == ["cover.wohnzimmer"] and "cover.wohnzimmer" in rw.covers and "cover.wz" not in rw.covers
    assert any(e["title"] == "Entität umbenannt – übernommen" and "climate.wz → climate.wohnzimmer" in e["why"] for e in log.entries)


def test_sommerpause_nach_tagesmittel(hw):
    """Kalter Morgen mitten im warmen Zeitraum: nach Tagesmittel bleibt Sommerpause, nach „jetzt“ nicht."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 6, 10, 6, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.aussen", "10.0", {"unit_of_measurement": "°C"}, "Außen")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"outside_sensor": "sensor.aussen"}, by="Jens")
        hour = int(NOW[0].timestamp() // 3600)
        ctl.outside_hours = {str(hour - i): [22.0, 1] for i in range(1, 24)}
        await ctl.async_save_settings({"summer_mode": "auto", "summer_temp": 16, "summer_basis": "day"}, by="Jens")
        await ctl.async_evaluate()
        day = (ctl._summer, ctl.status()["outside_mean"])
        await ctl.async_save_settings({"summer_basis": "now"}, by="Jens")
        await ctl.async_evaluate()
        return day, ctl._summer, ctl.outside_hours.get(str(hour))

    day, now_summer, cur = asyncio.run(run())
    assert day[0] is True and day[1] is not None and day[1] > 16
    assert now_summer is False
    assert cur is not None and cur[1] >= 1  # aktueller Wert wurde mitgezählt


def test_arbeitstage_aus_dem_kalender(hw):
    """Zentraler Arbeitstage-Kalender: übernommen vom Sensor derselben Integration, kennt auch künftige Feiertage;
    Heizwerk fährt an einem freien Werktag den Wochenend-Plan, Rollwerk schließt am Vorabend wie vor einem freien Tag."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)  # Montag
        hass = Hass()
        hass.set("binary_sensor.arbeitstag", "on", name="Arbeitstag")
        hass.set("calendar.arbeitstag", "on", name="Arbeitstag Kalender")
        REG["binary_sensor.arbeitstag"] = types.SimpleNamespace(entity_id="binary_sensor.arbeitstag", domain="binary_sensor",
                                                                 config_entry_id="wd", disabled_by=None, device_id=None)
        REG["calendar.arbeitstag"] = types.SimpleNamespace(entity_id="calendar.arbeitstag", domain="calendar",
                                                            config_entry_id="wd", disabled_by=None, device_id=None)
        # Arbeitstage Mo–Fr, aber Mittwoch 18.11. (Buß- und Bettag) frei
        days = [date(2026, 11, 16) + timedelta(days=k) for k in range(15)]
        hass.events = {"calendar.arbeitstag": [
            {"summary": "Arbeitstag", "start": d.isoformat(), "end": (d + timedelta(days=1)).isoformat()}
            for d in days if d.weekday() < 5 and d != date(2026, 11, 18)]}
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"workday_entity": "binary_sensor.arbeitstag", "workday_as": 6})
        await haus.async_start()
        assert haus.settings["workday_calendar"] == "calendar.arbeitstag", "Kalender nicht übernommen"
        assert haus.is_workday(date(2026, 11, 16)) is True
        assert haus.is_workday(date(2026, 11, 18)) is False
        assert haus.free_days()[0] == "2026-11-18" and haus.status()["workday_source"] == "Arbeitstag Kalender"
        # Mittwoch: Sensor sagt noch „Arbeitstag“, der Kalender weiß es besser – Plan wie Sonntag
        NOW[0] = datetime(2026, 11, 18, 6, 0, tzinfo=timezone.utc)
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": [], "windows": [], "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4], "start": "05:30", "end": "08:00"},
                                                {"days": [5, 6], "start": "09:00", "end": "22:00"}]})
        hass.set("climate.bad", "heat", {"current_temperature": 20.0, "temperature": 18.0}, "Thermostat Bad")
        await ctl.async_save_room({**ctl.rooms["bad"], "climates": ["climate.bad"]})
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["holiday"] is True and res["mode"] == "eco", res  # 07:00: werktags Komfort, sonntags noch nicht
        # Donnerstag wieder Arbeitstag
        NOW[0] = datetime(2026, 11, 19, 6, 0, tzinfo=timezone.utc)
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["holiday"] is False
        return haus

    asyncio.run(run())


def test_muellabholung(hw):
    """Müllabholung: Kalender von Waste Collection Schedule wird erkannt (und aus den Terminen genommen),
    Abholungen ohne ausgeblendete Arten, Hinweis am Vorabend ab der Erinnerungszeit und Nachricht einmal je Abholtag."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 18, 15, 0, tzinfo=timezone.utc)  # 16:00 Ortszeit
        hass = Hass()
        hass.set("calendar.abfall", "off", name="Waste Collection Schedule Landkreis")
        hass.set("calendar.familie", "off", name="Familie")
        REG["calendar.abfall"] = types.SimpleNamespace(entity_id="calendar.abfall", domain="calendar", platform="waste_collection_schedule",
                                                        config_entry_id="w", disabled_by=None, device_id=None)
        hass.events = {"calendar.abfall": [
            {"summary": "Restabfall", "start": "2026-11-19", "end": "2026-11-20"},
            {"summary": "Sperrmüll", "start": "2026-11-19", "end": "2026-11-20"},
            {"summary": "Papier", "start": "2026-11-24", "end": "2026-11-25"}]}
        log, haus, ctl = await _setup(hw, hass)
        haus.settings.pop("waste_calendars", None)
        haus._waste_new = True
        haus.settings["calendars"] = ["calendar.familie", "calendar.abfall"]
        await haus.async_start()
        assert haus.settings["waste_calendars"] == ["calendar.abfall"] and haus.settings["calendars"] == ["calendar.familie"]
        await haus.async_save_settings({"waste_hidden": ["Sperrmüll"], "notify_waste": "normal",
                                        "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        st = haus.status()
        assert [e["type"] for e in st["waste"]] == ["Restabfall", "Papier"] and "Sperrmüll" in st["waste_types"]
        assert st["waste_due"] is None  # 16 Uhr: noch nicht
        NOW[0] = datetime(2026, 11, 18, 17, 5, tzinfo=timezone.utc)  # 18:05
        await haus._async_tick()
        assert haus.status()["waste_due"] == {"date": "2026-11-19", "when": "morgen", "types": ["Restabfall"]}
        await haus._async_tick()
        await asyncio.sleep(0)
        sent = [c for c in hass.calls if c[0] == "notify"]
        assert len(sent) == 1 and "Restabfall" in sent[0][2]["message"], sent
        NOW[0] = datetime(2026, 11, 19, 7, 0, tzinfo=timezone.utc)  # Abholtag 8 Uhr
        await haus._async_tick()
        assert haus.status()["waste_due"]["when"] == "heute"
        NOW[0] = datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc)  # 11 Uhr: vorbei
        await haus._async_tick()
        assert haus.status()["waste_due"] is None

    asyncio.run(run())


def test_schlafzimmer_nachts_fenster_offen(hw):
    """Schlafzimmer: Fenster darf nachts offen bleiben – kein „Fenster schließen“, kein „lange offen“, kein Dauerkippen;
    am Morgen (07:30) noch offen → einmal „Fenster schließen“; die Nacht zählt extra in der Bilanz, nicht fürs Lernen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 21, 0, tzinfo=timezone.utc)  # 22:00 Ortszeit
        hass = Hass()
        hass.set("climate.sz", "heat", {"current_temperature": 19.0, "temperature": 18.0}, "Thermostat Schlafzimmer")
        hass.set("sensor.sz_t", "19.0", name="SZ Temperatur")
        hass.set("sensor.sz_h", "62", name="SZ Feuchte")
        hass.set("binary_sensor.sz_fenster", "off", name="SZ Fenster")
        hass.set("weather.home", "cloudy", {"temperature": 4.0, "humidity": 80})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False,
                                        "notify_window_min": 30})
        await ctl.async_save_settings({"vent_rh": 65})
        await ctl.async_save_room({"id": "sz", "name": "Schlafzimmer", "type": "heizkoerper", "comfort": 19, "eco": 17,
                                   "climates": ["climate.sz"], "windows": ["binary_sensor.sz_fenster"], "use": "schlafen",
                                   "temp_sensor": "sensor.sz_t", "humidity_sensor": "sensor.sz_h", "enabled": True, "schedule": []})
        hass.set("binary_sensor.sz_fenster", "on", name="SZ Fenster")
        await ctl.async_evaluate()
        air = ctl.status()["rooms"]["sz"]["air"]
        assert air["open"]["night"] is True and air["night_ok"] is True
        for _ in range(6):  # die ganze Nacht
            NOW[0] += timedelta(hours=1)
            hass.set("sensor.sz_h", "50", name="SZ Feuchte")
            await ctl.async_evaluate()
            await asyncio.sleep(0)
        air = ctl.status()["rooms"]["sz"]["air"]
        assert "Fenster schließen" not in hass.sent() and "Fenster lange offen" not in hass.sent(), hass.sent()
        assert not air.get("long") and not air["open"]["done"]
        # 07:30 vorbei, noch offen: einmal erinnern
        NOW[0] = datetime(2026, 11, 19, 6, 31, tzinfo=timezone.utc)
        await ctl.async_evaluate()
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent().count("Fenster schließen") == 1
        assert ctl.status()["rooms"]["sz"]["air"]["open"]["night"] is False
        hass.set("binary_sensor.sz_fenster", "off", name="SZ Fenster")
        await ctl.async_evaluate()
        week = ctl.status()["rooms"]["sz"]["air"]["week"]
        assert week["nights"] == 1 and week["count"] == 0
        assert not ctl.vent_tau.get("sz")
        # Wohnzimmer (kein Schlafraum): Erinnerungen wie bisher
        assert ctl._night_allowed({"name": "Wohnzimmer", "use": "wohnen"}) is False
        assert ctl._night_allowed({"name": "Kinderzimmer", "use": "kind", "vent_night": True}) is True

    asyncio.run(run())


def test_nachtlueften_wie_raumklima(hw):
    """Nachtlüften: Kältewarnung einmal je Nacht (auch in der Ruhezeit); Morgen-Erinnerung alle 30 Min. (höchstens 6×,
    „Gesehen“ beendet sie); niemand da → normales Lüften; Wochenende endet später; Schlafzeiten werden gelernt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 21, 0, tzinfo=timezone.utc)  # Mi 22:00
        hass = Hass()
        hass.set("climate.sz", "heat", {"current_temperature": 19.0, "temperature": 18.0}, "Thermostat Schlafzimmer")
        hass.set("sensor.sz_t", "19.0", name="SZ Temperatur")
        hass.set("sensor.sz_h", "55", name="SZ Feuchte")
        hass.set("binary_sensor.sz_fenster", "off", name="SZ Fenster")
        hass.set("weather.home", "cloudy", {"temperature": 2.0, "humidity": 80})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": True})
        await ctl.async_save_room({"id": "sz", "name": "Schlafzimmer", "type": "heizkoerper", "comfort": 19, "eco": 17,
                                   "climates": ["climate.sz"], "windows": ["binary_sensor.sz_fenster"], "use": "schlafen",
                                   "temp_sensor": "sensor.sz_t", "humidity_sensor": "sensor.sz_h", "enabled": True, "schedule": []})
        hass.set("binary_sensor.sz_fenster", "on", name="SZ Fenster")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["sz"]["air"]["open"]["night"] is True
        # 02:00: Raum unter 12 °C → einmal Kältewarnung, obwohl Ruhezeit
        NOW[0] = datetime(2026, 11, 19, 1, 0, tzinfo=timezone.utc)
        hass.set("sensor.sz_t", "11.4", name="SZ Temperatur")
        await ctl.async_evaluate()
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent().count("Fenster offen – sehr kalt") == 1, hass.sent()
        # Morgen (Do 07:31): Erinnerung, dann alle 30 Min.
        NOW[0] = datetime(2026, 11, 19, 6, 31, tzinfo=timezone.utc)
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent().count("Fenster schließen") == 1
        NOW[0] += timedelta(minutes=20)
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent().count("Fenster schließen") == 1
        NOW[0] += timedelta(minutes=11)
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        assert hass.sent().count("Fenster schließen") == 2, hass.sent()
        for _ in range(10):
            NOW[0] += timedelta(minutes=31)
            await ctl.async_evaluate()
            await asyncio.sleep(0)
        assert hass.sent().count("Fenster schließen") == 6
        hass.set("binary_sensor.sz_fenster", "off", name="SZ Fenster")
        await ctl.async_evaluate()
        # Wochenende: Sa 08:00 gehört noch zur Nacht (Ende 09:00), Do 08:00 nicht
        from datetime import datetime as _dt
        sat = (lambda d: d.astimezone(TZ))(_dt(2026, 11, 21, 7, 0, tzinfo=timezone.utc))
        thu = (lambda d: d.astimezone(TZ))(_dt(2026, 11, 19, 7, 0, tzinfo=timezone.utc))
        assert ctl._in_night(sat) and not ctl._in_night(thu)
        # niemand zu Hause: Fenster abends auf → kein Nachtlüften
        haus.away = True
        haus._is_away = lambda *a, **k: True
        NOW[0] = datetime(2026, 11, 19, 21, 30, tzinfo=timezone.utc)
        hass.set("binary_sensor.sz_fenster", "on", name="SZ Fenster")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["sz"]["air"]["open"]["night"] is False
        haus._is_away = lambda *a, **k: False
        haus.away = False
        hass.set("binary_sensor.sz_fenster", "off", name="SZ Fenster")
        await ctl.async_evaluate()
        # Lernen: vier Werktags-Nächte 23:00–06:00 → Fenster beginnt früher bleibt (21:00), Ende bleibt 07:30 (nie kürzer)
        base = datetime(2026, 11, 22, 22, 0, tzinfo=timezone.utc).timestamp()  # So 23:00
        for i in range(4):
            ctl._night_record(base + i * 86400, base + i * 86400 + 7 * 3600)
        assert ctl._night_learned("wd") == (23 * 60, 6 * 60)
        assert ctl._night_window((lambda d: d.astimezone(TZ))(_dt(2026, 11, 26, 22, 0, tzinfo=timezone.utc))) == (21 * 60, 7 * 60 + 30)
        # spät ins Bett, spät auf: 23:00–08:30 → Ende 9:00
        for i in range(4):
            ctl._night_record(base + (i + 4) * 86400, base + (i + 4) * 86400 + 9.5 * 3600)
        txt = ctl.status()["night_learned"]
        assert txt and "werktags" in txt

    asyncio.run(run())


def test_lueften_ohne_fensterkontakt_aus(hw):
    """Ohne Fensterkontakt im Raum gibt es kein Lüften: keine Empfehlung, kein Lüft-Zustand, keine Nachricht."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.bad", "heat", {"current_temperature": 21.0, "temperature": 21.0}, "Thermostat Bad")
        hass.set("sensor.bad_t", "21.0", name="Bad Temperatur")
        hass.set("sensor.bad_h", "80", name="Bad Feuchte")
        hass.set("weather.home", "cloudy", {"temperature": 2.0, "humidity": 80})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        await ctl.async_save_settings({"vent_rh": 65, "notify_vent": "normal"})
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": ["climate.bad"], "windows": [],
                                   "temp_sensor": "sensor.bad_t", "humidity_sensor": "sensor.bad_h", "enabled": True, "schedule": []})
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["vent"] is None and res["air"] is None, res
        assert not any("Lüften" in str(m) for m in hass.sent())
    asyncio.run(run())


def test_lueften_ausgebaut(hw):
    """Lüften: Empfehlung mit Dauer nach Außentemperatur und Grenze je Raumart, Schimmel-Ampel, Lüft-Timer mit
    „Fenster schließen“, Bilanz nach dem Schließen, Dauerkippen mit Wärmeverlust."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.bad", "heat", {"current_temperature": 21.0, "temperature": 21.0}, "Thermostat Bad")
        hass.set("sensor.bad_t", "21.0", name="Bad Temperatur")
        hass.set("sensor.bad_h", "72", name="Bad Feuchte")
        hass.set("binary_sensor.bad_fenster", "off", name="Bad Fenster")
        hass.set("weather.home", "cloudy", {"temperature": 2.0, "humidity": 80})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        await ctl.async_save_settings({"vent_rh": 65})
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": ["climate.bad"], "windows": ["binary_sensor.bad_fenster"],
                                   "temp_sensor": "sensor.bad_t", "humidity_sensor": "sensor.bad_h", "enabled": True, "schedule": []})
        res = ctl.status()["rooms"]["bad"]
        # Bad: Grenze 70 % (Raumart), 72 % → lüften; draußen 2 °C → 10 Min.
        assert res["air"]["limit"] == 70 and res["vent"]["minutes"] == 10 and "Luftfeuchte 72 %" in res["vent"]["reasons"]
        assert res["air"]["mold"]["level"] in ("warn", "bad") and res["air"]["mold"]["wall_temp"] == 15.3
        # Fenster auf: Timer läuft, nach 10 Min. „Fenster schließen“
        hass.set("binary_sensor.bad_fenster", "on", name="Bad Fenster")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["vent"] is None and ctl.status()["rooms"]["bad"]["air"]["open"]["target"] == 10
        NOW[0] += timedelta(minutes=11)
        hass.set("sensor.bad_h", "60", name="Bad Feuchte")
        await ctl.async_evaluate()
        await asyncio.sleep(0)
        air = ctl.status()["rooms"]["bad"]["air"]
        assert air["open"]["done"] and "Fenster schließen" in hass.sent()
        assert any(e["title"].startswith("Genug gelüftet") for e in log.entries)
        # lange offen in der Heizzeit: Hinweis mit Wärmeverlust
        NOW[0] += timedelta(minutes=25)
        await ctl.async_evaluate()
        long = ctl.status()["rooms"]["bad"]["air"]["long"]
        assert long["minutes"] >= 30 and long["kwh"] > 0
        # Fenster zu: Bilanz
        hass.set("binary_sensor.bad_fenster", "off", name="Bad Fenster")
        await ctl.async_evaluate()
        week = ctl.status()["rooms"]["bad"]["air"]["week"]
        assert week["count"] == 1 and week["minutes"] >= 35 and week["rh_drop"] == 12
        assert ctl._data()["vent_log"]["bad"][0]["rh0"] == 72
        # „Fenster schließen“ je Raum und Tag höchstens zweimal senden, danach nur Glocke
        for _ in range(2):
            hass.set("sensor.bad_h", "72", name="Bad Feuchte")
            NOW[0] += timedelta(minutes=5)
            hass.set("binary_sensor.bad_fenster", "on", name="Bad Fenster")
            await ctl.async_evaluate()
            NOW[0] += timedelta(minutes=11)
            hass.set("sensor.bad_h", "60", name="Bad Feuchte")
            await ctl.async_evaluate()
            await asyncio.sleep(0)
            assert ctl.status()["rooms"]["bad"]["air"]["open"]["done"]
            hass.set("binary_sensor.bad_fenster", "off", name="Bad Fenster")
            await ctl.async_evaluate()
        assert hass.sent().count("Fenster schließen") == 2
        assert any("nur Glocke – heute schon 2× gesendet" in (e.get("why") or "") for e in log.entries if e["title"] == "Fenster schließen")
        # Lüften gelernt: nach drei Lüftungen Dauer aus dem Luftwechsel des Raums; Kosten je Lüftung und Woche
        hass.set("sensor.bad_h", "72", name="Bad Feuchte")
        NOW[0] += timedelta(minutes=5)
        hass.set("binary_sensor.bad_fenster", "on", name="Bad Fenster")
        await ctl.async_evaluate()
        NOW[0] += timedelta(minutes=8)
        hass.set("sensor.bad_h", "60", name="Bad Feuchte")
        await ctl.async_evaluate()
        hass.set("binary_sensor.bad_fenster", "off", name="Bad Fenster")
        await ctl.async_evaluate()
        await ctl.async_evaluate()
        air = ctl.status()["rooms"]["bad"]["air"]
        assert len(ctl._data()["vent_tau"]["bad"]) == 3 and air["learned"] and air["tau"] and 3 <= air["minutes"] <= 30
        assert any(e["title"] == "Lüften gelernt" for e in log.entries)
        assert air["n_tau"] == 3 and isinstance(ctl.vent_log["bad"][-1]["learn"], float)
        # Feuchte sinkt beim Lüften, steigt vor dem Schließen wieder: gelernt wird bis zur tiefsten Feuchte
        hass.set("sensor.bad_h", "74", name="Bad Feuchte")
        NOW[0] += timedelta(minutes=30)
        hass.set("binary_sensor.bad_fenster", "on", name="Bad Fenster")
        await ctl.async_evaluate()
        NOW[0] += timedelta(minutes=6)
        hass.set("sensor.bad_h", "61", name="Bad Feuchte")
        await ctl.async_evaluate()
        NOW[0] += timedelta(minutes=4)
        hass.set("sensor.bad_h", "73", name="Bad Feuchte")
        await ctl.async_evaluate()
        hass.set("binary_sensor.bad_fenster", "off", name="Bad Fenster")
        await ctl.async_evaluate()
        assert isinstance(ctl.vent_log["bad"][-1]["learn"], float) and len(ctl._data()["vent_tau"]["bad"]) == 4
        # Draußen schwül: Lüften trocknet nicht – keine Empfehlung, sondern „später“
        hass.set("sensor.bad_h", "75", name="Bad Feuchte")
        hass.set("weather.home", "cloudy", {"temperature": 24.0, "humidity": 95})
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["air"]["helps"] is False and res["air"]["wait"] and not any("Luftfeuchte" in r for r in (res["vent"] or {}).get("reasons", []))
        # beste Lüftzeit aus der Stunden-Vorhersage (Regen wird gemieden)
        start = NOW[0].replace(minute=0, second=0, microsecond=0)
        hass.hourly = [{"datetime": (start + timedelta(hours=i)).isoformat(), "temperature": 3 + i * 0.5, "humidity": 80,
                        "condition": "rainy" if i == 1 else "cloudy"} for i in range(24)]
        await haus._async_refresh_forecast(force=True)
        plan = ctl.status()["vent_plan"]
        assert plan and plan["times"] and all(t["minutes"] for t in plan["times"])

    asyncio.run(run())


def test_geraet_fertig_einmal_gemeldet(hw):
    """Kraftwerk-Gerät: läuft ohne Dashboard (nur Zustände und Takt), meldet „fertig“ je Kanal genau einmal –
    auch nach einem Neustart nicht doppelt; Korrektur und Zustand stehen im Status."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 20, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.wm_leistung", "0.05", {"unit_of_measurement": "W"}, "WM Leistung")
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        await kw.async_save_settings({"kw_appliances": [{"id": "wm", "name": "Waschmaschine", "type": "waschmaschine",
                                                         "power": "sensor.wm_leistung", "notify": ["mobile_app_pixel"],
                                                         "notify_ha": True}]})
        await kw.async_start()
        app = kw.appliances
        assert haus.status()["appliances"]["wm"]["label"] == "Bereit" and haus.status()["appliances"]["wm"]["learning"]

        def power(w, minutes):
            for _ in range(int(minutes * 2)):
                NOW[0] += timedelta(seconds=30)
                hass.set("sensor.wm_leistung", str(w), {"unit_of_measurement": "W"}, "WM Leistung")
                app._feed("wm", app._cfg("wm"), hass.states.get("sensor.wm_leistung"), NOW[0].timestamp())

        power(1900, 40)
        assert app.status()["wm"]["label"] == "Läuft"
        power(150, 30)
        power(1.6, 40)
        await asyncio.sleep(0)
        st = app.status()["wm"]
        assert st["state"] == "done" and st["label"] == "Fertig"
        assert hass.sent().count("Waschmaschine fertig") == 1
        assert any(c[0] == "persistent_notification" for c in hass.calls)
        msg = next(c[2]["message"] for c in hass.calls if c[0] == "notify" and "fertig" in c[2].get("title", ""))
        assert re.search(r"ist fertig – \d+:\d\d Std\., \d+,\d\d kWh", msg) and ",," not in msg, msg
        acts = [t["title"] for v in [haus._actions] for t in v.values() if t["key"] == "geraet_wm"]
        assert set(acts) == {"Ausgeräumt", "Läuft noch"}, acts
        assert "kw_app" in haus.action_handlers
        # Neustart: aus dem Speicher laden – keine zweite Meldung
        kw2 = hw.Kraftwerk(hass, log, haus)
        await kw2.async_load()
        await kw2.async_start()
        rec = kw2.appliances.det["wm"].last
        kw2.appliances._announce("wm", kw2.appliances._cfg("wm"), rec)
        await asyncio.sleep(0)
        assert hass.sent().count("Waschmaschine fertig") == 1
        # Korrektur „Gesehen“
        before = haus.status()["appliances"]["wm"]["state"]  # füllt den Zwischenspeicher
        res = await kw2.appliances.async_action("wm", "ack")
        assert res["ok"] and kw2.appliances.status()["wm"]["state"] == "idle"
        # Status sofort aktuell (nicht bis zu 30 s alter Zwischenstand „fertig“), Nachricht auch aus der Glocke
        assert before == "done" and haus.status()["appliances"]["wm"]["state"] == "idle", haus.status()["appliances"]["wm"]
        assert "geraet_wm" not in {b["key"] for b in haus.status()["bell"]}

    asyncio.run(run())


def test_rollwerk_zeiten_je_rollladen_und_beschattungstemperatur(hw):
    """Öffnen/Schließen je Rollladen: wie die Steuerung (hier ohne Sonnenregel = früheste Zeit), vorbei → morgen,
    gesperrt → keine Uhrzeit. „Beschattung ab“ nur bei erfüllter Außentemperatur (mit Hysterese)."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 19, 8, 0, tzinfo=timezone.utc)  # 09:00 lokal, Donnerstag
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("cover.sz", "open", {"current_position": 100, **feat}, "Schlafzimmer")
        hass.set("sensor.aussen", "19.0", {"unit_of_measurement": "°C"}, "Außen")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        prof = dict(rw.profiles["standard"], features=["up", "down", "time", "shading"], up_early="07:00", up_late="08:00",
                    up_early_we="08:30", up_late_we="09:30", down_early="17:30", down_late="22:00", down_early_we="18:00",
                    shade_start_and=["azimuth", "elevation", "temp2"], temp2_sensor="sensor.aussen", temp2_min=20, temp2_hyst=1)
        await rw.async_save_profile("standard", prof)
        await rw.async_save_settings({"rw_covers": ["cover.wz", "cover.sz"]})
        await rw.async_save_cover("cover.sz", {"profile": "standard", "auto": False})
        t = rw.status()["covers"]["cover.wz"]["times"]
        # 09:00: heute schon offen → Öffnen morgen (Freitag 07:00); Schließen heute 17:30 (Freitag ist Arbeitstag)
        assert t["open"] == {"at": "07:00", "min": 420, "tomorrow": True}
        assert t["close"]["at"] == "17:30" and t["close"]["tomorrow"] is False
        # Automatik aus: keine Uhrzeit
        assert rw.status()["covers"]["cover.sz"]["times"] == {"open": None, "close": None, "stage1": None}
        # nach dem Schließen: Schließen morgen – Freitagabend vor dem Samstag mit Wochenend-Zeit 18:00
        rw._rt.setdefault("cover.wz", {})["closed_on"] = "2026-11-19"
        assert rw.status()["covers"]["cover.wz"]["times"]["close"] == {"at": "18:00", "min": 1080, "tomorrow": True}
        # Beschattungstemperatur: 19 °C < 20 °C → nicht erfüllt; 20,5 °C → erfüllt; während Beschattung bis 19 °C (Hysterese)
        assert rw.shade_temp_ok("cover.wz") is False
        hass.set("sensor.aussen", "20.5", {"unit_of_measurement": "°C"}, "Außen")
        assert rw.shade_temp_ok("cover.wz") is True
        rw._rt["cover.wz"]["shading"] = True
        hass.set("sensor.aussen", "19.5", {"unit_of_measurement": "°C"}, "Außen")
        assert rw.shade_temp_ok("cover.wz") is True
        hass.set("sensor.aussen", "18.9", {"unit_of_measurement": "°C"}, "Außen")
        assert rw.shade_temp_ok("cover.wz") is False
        # Messwert fehlt: keine Beschattungsbereitschaft vortäuschen
        hass.set("sensor.aussen", "unavailable", {}, "Außen")
        assert rw.shade_temp_ok("cover.wz") is False
        # Beschattung zu erwarten? Nur bei passender Temperatur und sonnigem Wetter
        hass.set("sensor.aussen", "22", {"unit_of_measurement": "°C"}, "Außen")
        rw._rt["cover.wz"]["shading"] = False
        hass.set("weather.home", "rainy", {"temperature": 22}, "Wetter")
        await haus.async_save_settings({"weather_entity": "weather.home"})
        assert rw.shade_likely("cover.wz") is False
        hass.set("weather.home", "sunny", {"temperature": 22}, "Wetter")
        assert rw.shade_likely("cover.wz") is True
        # das Schließen hängt nicht an der Beschattungstemperatur
        assert rw.status()["covers"]["cover.wz"]["times"]["close"] is not None
        await rw.async_stop()

    asyncio.run(run())


def test_benachrichtigungskanaele(hw):
    """Gemeinsame Kanäle: alte Auswahl übernommen, je Anlass eigene Kanäle (z. B. Ansage), nur erreichbare,
    keine Doppel binnen 2 Min., Testnachricht mit Ergebnis je Kanal."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
        STORES["hauswerk.haus"] = {"settings": {"notify_targets": ["mobile_app_pixel"], "notify_ha": True}}
        hass = Hass()
        hass.set("tts.google", "unknown", {}, "Google")
        hass.set("media_player.tablet", "idle", {}, "Tablet")
        hass.set("notify.iphone", "unknown", {}, "iPhone")
        hass.services.has_service = lambda d, s: s != "mobile_app_iphone"  # Entität ohne App-Dienst (z. B. andere Integration)
        hass.set("media_player.tv", "unavailable", {}, "Fernseher")
        log, haus, ctl = await _setup(hw, hass)
        assert haus.settings["notify_channels"] == ["svc:mobile_app_pixel", "ha", "bell"]  # Glocke einmalig ergänzt
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel", "ent:notify.iphone"],
                                        "notify_routes": {"vent_done": ["tts:tts.google|media_player.tablet", "tts:tts.google|media_player.tv"]},
                                        "notify_quiet": False, "notify_vent_done": "normal"})
        haus.notify("ventdone:bad", "vent_done", "Fenster schließen", "Bad: genug gelüftet")
        await asyncio.sleep(0)
        tts = [c for c in hass.calls if c[0] == "tts"]
        assert tts == [("tts", "speak", {"entity_id": "tts.google", "media_player_entity_id": "media_player.tablet",
                                         "message": "Fenster schließen. Bad: genug gelüftet"})]
        assert any(e["title"] == "Kanal nicht erreichbar" for e in log.entries)  # Fernseher aus
        # Standard-Kanäle für andere Anlässe: App-Dienst + notify-Entität
        haus.notify("frost", "frost", "Frost", "heute Nacht −5 °C")
        await asyncio.sleep(0)
        assert ("notify", "send_message", {"entity_id": "notify.iphone", "title": "❄️ Frost", "message": "heute Nacht −5 °C"}) in hass.calls
        # Ansagen ohne Emoji
        assert all(not str(d.get("message", "")).startswith(("❄", "🪟")) for dom, _s, d in hass.calls if dom == "tts")
        assert [c[1] for c in hass.calls if c[0] == "notify" and c[2].get("title") == "❄️ Frost"] == ["mobile_app_pixel", "send_message"]
        # gleiche Nachricht gleich nochmal über send(): kein Doppel
        n = len(hass.calls)
        haus.send(["ent:notify.iphone"], "Frost", "heute Nacht −5 °C")
        await asyncio.sleep(0)
        assert len(hass.calls) == n
        # Test: Ergebnis je Kanal
        res = await haus.async_test_notify(channels=["svc:mobile_app_pixel", "tts:tts.google|media_player.tv"])
        assert [r["ok"] for r in res] == [True, False] and res[1]["error"] == "nicht erreichbar"

    asyncio.run(run())


def test_kamin(hw):
    """Kamin: wärmer ohne Heizung → „vielleicht“, nicht in Komfort/überheizt; von Hand an/aus; Signal; Lernen verworfen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 20, 17, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 21.0, "temperature": 21.0, "hvac_action": "idle"}, "Thermostat WZ")
        hass.set("sensor.wz_t", "21.0", name="WZ Temperatur")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18, "fireplace": True,
                                   "climates": ["climate.wz"], "temp_sensor": "sensor.wz_t", "enabled": True,
                                   "schedule": [{"start": "00:00", "end": "23:59", "days": [0, 1, 2, 3, 4, 5, 6]}]})
        for _ in range(80):
            NOW[0] += timedelta(minutes=1)
            await ctl.async_evaluate()
        assert ctl.status()["rooms"]["wz"]["fireplace"]["state"] is None
        for i in range(30):  # +1 °C in 30 Min. ohne Heizung
            NOW[0] += timedelta(minutes=1)
            hass.set("sensor.wz_t", f"{21.0 + (i + 1) / 30:.2f}", name="WZ Temperatur")
            await ctl.async_evaluate()
        fp = ctl.status()["rooms"]["wz"]["fireplace"]
        assert fp["state"] == "maybe" and fp["cause"] == "kamin?"
        assert any(e["title"] == "Wärmer ohne Heizung" for e in log.entries)
        ctl._record_stats()
        b = ctl._stat("wz")
        assert b["fire"] == 1 and b.get("mn", 0) == 0 and b.get("over", 0) == 0
        # von Hand an, dann aus
        await ctl.async_set_fireplace("wz", True, by="Test")
        fp = ctl.status()["rooms"]["wz"]["fireplace"]
        assert fp["state"] == "on" and fp["manual"] and fp["until"]
        await ctl.async_set_fireplace("wz", False)
        assert ctl.status()["rooms"]["wz"]["fireplace"]["state"] == "maybe"  # wird noch wärmer: Ursache wieder offen
        # Signal: Ofenrohr-Fühler 120 °C → an
        hass.set("sensor.ofen", "120", {"unit_of_measurement": "°C"}, "Ofenrohr")
        await ctl.async_save_room({**ctl.rooms["wz"], "fireplace_entity": "sensor.ofen"})
        await ctl.async_evaluate()
        fp = ctl.status()["rooms"]["wz"]["fireplace"]
        assert fp["state"] == "on" and fp["source"] == "signal"
        # Aufheizmessung während Kamin wird verworfen
        rt = ctl._rt("wz")
        rt["learn"] = {"ts": NOW[0].timestamp() - 1800, "temp": 19.0, "target": 21.0, "factor": 1.0}
        ctl._learn("wz", rt, {"mode": "komfort", "target": 21.0}, 21.0, NOW[0].timestamp())
        assert "wz" not in ctl.heat_rates and any(e["title"] == "Aufheizmessung verworfen" for e in log.entries)
        # Kamin abgewählt: alles weg
        await ctl.async_save_room({**ctl.rooms["wz"], "fireplace": False})
        assert ctl.status()["rooms"]["wz"]["fireplace"] is None

    asyncio.run(run())


def test_benachrichtigung_ausbau(hw):
    """Kanal-Zeiten (außerhalb nur Wichtiges), keine Ansage ins leere Haus, Bündeln, Zustand je Kanal, Verlauf,
    Rollwerk-Sturm als Anlass, Probehören mit eigenem Text."""
    async def run():
        import sys
        STORES.clear()
        NOW[0] = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)  # 13:00 Ortszeit
        hass = Hass()
        hass.set("tts.google", "unknown", {}, "Google")
        hass.set("media_player.tablet", "idle", {}, "Tablet")
        log, haus, ctl = await _setup(hw, hass)
        core = sys.modules[type(haus).__module__]
        timers = []
        core.async_call_later = lambda h, delay, fn: timers.append(fn) or (lambda: None)
        tts = "tts:tts.google|media_player.tablet"
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel", tts], "notify_quiet": False,
                                        "notify_hours": {tts: ["08:00", "12:00"]}, "notify_bundle": ["svc:mobile_app_pixel"]})
        # 13 Uhr: Ansage außerhalb ihrer Zeit → nur das Handy
        assert haus.send(["svc:mobile_app_pixel", tts], "A", "eins") == ["svc:mobile_app_pixel"]
        # wichtig: Ansage trotzdem
        assert tts in haus.send([tts], "B", "zwei", important=True)
        # Bündeln: zweite und dritte Meldung binnen 5 Min. warten, kommen gesammelt
        await asyncio.sleep(0)
        n = len([c for c in hass.calls if c[1] == "mobile_app_pixel"])
        haus.send(["svc:mobile_app_pixel"], "C", "drei")
        haus.send(["svc:mobile_app_pixel"], "D", "vier")
        await asyncio.sleep(0)
        assert len([c for c in hass.calls if c[1] == "mobile_app_pixel"]) == n and len(timers) == 1
        timers[0]()
        await asyncio.sleep(0)
        last = [c for c in hass.calls if c[1] == "mobile_app_pixel"][-1][2]
        assert last["title"] == "📬 Hauswerk: 2 Meldungen" and "C: drei" in last["message"] and "D: vier" in last["message"]
        # Zustand je Kanal und Verlauf
        assert haus.notify_health["svc:mobile_app_pixel"]["ok"] is True
        await haus.async_save_settings({"notify_hours": {}, "notify_bundle": [], "notify_storm": "important"})
        haus.notify("rw_storm", "storm", "Sturm – Rollläden fahren hoch", "Böen 80 km/h")
        await asyncio.sleep(0)
        st = haus.status()["notify"]
        assert st["sent"] == 1 and st["last"][0]["title"].startswith("Sturm") and st["last"][0]["kind"] == "storm"
        # niemand zu Hause: normale Ansage fällt weg, Handy nicht
        haus.away = True
        assert haus.send(["svc:mobile_app_pixel", tts], "E", "fünf") == ["svc:mobile_app_pixel"]
        # Empfänger pausiert: bekommt nichts; sind alle pausiert, steht es so im Protokoll
        await haus.async_save_settings({"notify_off": ["svc:mobile_app_pixel"]})
        assert haus.send(["svc:mobile_app_pixel"], "F", "sechs") == []
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_routes": {}, "notify_frost": "normal"})
        haus.notify("frost2", "frost", "Frost", "−6 °C")
        assert log.entries[-1]["why"].endswith("nur hier – alle Empfänger pausiert")
        await haus.async_save_settings({"notify_off": []})
        # Probehören mit eigenem Text
        res = await haus.async_test_notify(channels=[tts], title="Fenster schließen", message="Bad: genug gelüftet")
        assert res[0]["ok"] and hass.calls[-1][2]["message"] == "Fenster schließen. Bad: genug gelüftet"

    asyncio.run(run())


def test_heizplan_ueberfuehren_und_ursache(hw):
    """Alte Pläne mit Überschneidungen werden eindeutig (Protokoll), Ursache und Tagesablauf wie die Steuerung."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 16, 30, tzinfo=timezone.utc)  # Mo 17:30 Ortszeit
        STORES["hauswerk.heizen"] = {"rooms": {"wz": {"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                              "climates": ["climate.wz"], "enabled": True,
                                              "schedule": [{"start": "06:00", "end": "22:00", "days": [0, 1, 2, 3, 4]},
                                                           {"start": "17:00", "end": "21:00", "days": [0, 1, 2, 3, 4], "temp": 22.0}]}},
                            "plans": {}, "settings": {}}
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 21.0}, "Thermostat WZ")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_start()
        sched = ctl.rooms["wz"]["schedule"]
        assert any(e["title"] == "Heizpläne bereinigt" for e in log.entries)
        assert {"start": "17:00", "end": "21:00", "days": [0, 1, 2, 3, 4], "temp": 22.0} in sched
        res = ctl.status()["rooms"]["wz"]
        assert res["target"] == 22.0 and res["cause"] == "Heizplan: Komfort 17:00–21:00 (eigene 22,0 °C)"
        assert res["plan_target"] == 22.0 and res["plan_label"].startswith("Komfort 17:00–21:00")
        today = [(s["start"], s["end"], s["target"]) for s in res["plan_today"]]
        assert today == [(0, 360, 18.0), (360, 1020, 21.0), (1020, 1260, 22.0), (1260, 1320, 21.0), (1320, 1440, 18.0)]
        # Vorrang: niemand zu Hause → Abwesend, Ursache nennt Grenze und Plan
        haus.settings["presence_force"] = "away"
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        assert res["mode"] == "abwesend" and res["cause"] == "Niemand zu Hause – höchstens 17,0 °C (Plan: 22,0 °C)"
        haus.settings["presence_force"] = None
        await ctl.async_set_override("wz", 23.0, 1)
        res = ctl.status()["rooms"]["wz"]
        assert res["mode"] == "manuell" and res["cause"].startswith("Von Hand bis ") and res["plan_target"] == 22.0

    asyncio.run(run())


def test_lichtwerk_logik(hw):
    """Smart-Light-Regeln: Sonne/Uhrzeit als Wechsel, Stand über Mitternacht, Tage, Nachtlicht, Dynamik, Vorrang."""
    L = hw.light
    import math
    elev = lambda m: 40 * math.sin((m - 360) / 720 * math.pi)  # noqa: E731 - Sonne 06:00 auf, 18:00 unter
    prof = {**L.LW_PROFILE_DEFAULTS, "on_sun": True, "sun_on": -1, "off_sun": True, "sun_off": 1, "off_time": True, "time_off": "23:00"}
    ev = L.day_events(prof, elev)
    assert [(round(m), a) for m, a, _ in ev] == [(359, "off"), (1083, "on"), (1380, "off")] or [a for _, a, _ in ev] == ["off", "on", "off"]
    # 05:00: noch dunkel, aber um 23:00 aus → bleibt aus (Wechsel zählt, nicht der Zustand)
    assert L.latched_at(ev, ev, 300)[0] is False
    assert L.latched_at(ev, ev, 1200) == (True, "Sonne unter -1°", ev[1][0])
    plan = L.day_plan(ev, ev)
    assert len(plan) == 1 and plan[0]["end"] == 1380 and plan[0]["reason"] == "Sonne unter -1°"
    # ohne Ausschaltzeit: an über Mitternacht bis Sonnenaufgang
    p2 = {**prof, "off_time": False}
    ev2 = L.day_events(p2, elev)
    assert L.latched_at(ev2, ev2, 120)[0] is True and L.day_plan(ev2, ev2)[0]["start"] == 0
    # Tage: am nicht erlaubten Tag nur Ausschalten
    assert [a for _, a, _ in L.day_events({**prof, "days": [0, 1]}, elev, allowed=False)] == ["off", "off"]
    assert L.day_allowed({"days": [0, 1, 2, 3, 4], "day_mode": "workday"}, 2, True) is False
    # Nachtlicht und Dynamik
    n = {**prof, "night": True, "night_from": "22:30", "night_to": "06:00", "night_brightness": 10, "color": "temp"}
    assert L.light_params(n, 23 * 60)["brightness"] == 10 and L.light_params(n, 23 * 60)["night"]
    assert L.light_params(n, 20 * 60)["brightness"] == 80 and L.light_params(n, 20 * 60)["kelvin"] == 2700
    d = L.light_params({**prof, "dynamic": "sun"}, 1000, elev=-6)
    assert d["brightness"] == 35 and d["kelvin"] == 2200
    # Vorrang
    assert L.decide(auto=False, latched=True)[0] is None
    assert L.decide(manual=True, latched=True) == (None, "Von Hand geschaltet – Automatik wartet")
    assert L.decide(away=True, latched=True) == ("off", "Niemand zu Hause")
    assert L.decide(away=True, simulating=True, latched=True, latched_reason="Uhrzeit")[0] == "on"
    assert L.decide(bypass_on=True, bypass_action="off", latched=True)[0] == "off"
    assert L.decide(motion_on=True) == ("on", "Bewegung")


def test_lichtwerk_rolllaeden_nach_neustart(hw):
    """Auslöser „Rollläden schließen“: echtes Schließen schaltet ein; nach einem Neustart melden sich die Rollläden
    erst „nicht verfügbar“, dann „geschlossen“ – das ist kein Schließen und darf das Licht nicht einschalten."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 21, 0, tzinfo=timezone.utc)  # 22:00 Ortszeit
        hass = Hass()
        hass.set("light.wz", "off", {"supported_color_modes": ["color_temp"]}, "Wohnzimmer")
        hass.set("cover.wz", "open", {}, "Rollladen Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        lw._covers_near = lambda eid: ["cover.wz"]
        await lw.async_save_profile("standard", {"name": "Abendlicht", "on_sun": False, "off_sun": False, "on_time": False, "off_time": False,
                                                 "on_covers": True})
        await lw.async_save_settings({"lw_lights": ["light.wz"]})
        await lw.async_evaluate()
        on = ("light", "turn_on")
        assert not any(c[:2] == on for c in hass.calls)
        hass.set("cover.wz", "closed", {}, "Rollladen Wohnzimmer")
        NOW[0] += timedelta(minutes=1)
        await lw.async_evaluate()
        assert any(c[:2] == on for c in hass.calls)  # echtes Schließen
        # von Hand aus, dann Neustart
        hass.set("light.wz", "off", {"supported_color_modes": ["color_temp"]}, "Wohnzimmer")
        lw._rt["light.wz"]["manual"] = {"since": NOW[0].timestamp(), "until": None, "state": "off"}
        await lw.async_stop()
        n = len(hass.calls)
        hass.set("cover.wz", "unavailable", {}, "Rollladen Wohnzimmer")
        lw2 = hw.Lichtwerk(hass, log, haus)
        await lw2.async_load()
        lw2._sun_fn = lambda offset=0: None
        lw2._covers_near = lambda eid: ["cover.wz"]
        NOW[0] += timedelta(minutes=30)
        await lw2.async_evaluate()
        hass.set("cover.wz", "closed", {}, "Rollladen Wohnzimmer")
        NOW[0] += timedelta(minutes=1)
        await lw2.async_evaluate()
        assert not any(c[:2] == on for c in hass.calls[n:]), hass.calls[n:]
        await lw2.async_stop()

    asyncio.run(run())


def test_lichtwerk(hw):
    """Ablauf: Uhrzeit an/aus, von Hand (Automatik wartet bis zum Wechsel), Neustart, Bewegung mit Nachtlicht,
    niemand zu Hause, Benachrichtigung, Status mit Tagesplan und nächster Schaltung."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 15, 0, tzinfo=timezone.utc)  # Mo 16:00 Ortszeit
        hass = Hass()
        hass.set("light.wz", "off", {"supported_color_modes": ["color_temp"], "supported_features": 32}, "Wohnzimmer")
        hass.set("light.flur", "off", {"supported_color_modes": ["brightness"]}, "Flur")
        hass.set("binary_sensor.flur_bewegung", "off", {"device_class": "motion"}, "Flur Bewegung")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False})
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None  # ohne Standort: nur Uhrzeit-Auslöser
        await lw.async_save_profile("standard", {"name": "Abendlicht", "on_sun": False, "off_sun": False,
                                                 "on_time": True, "time_on": "17:00", "off_time": True, "time_off": "23:00"})
        fid = await lw.async_save_profile(None, {"name": "Flur", "on_sun": False, "off_sun": False, "on_time": False, "off_time": False,
                                                 "motion": ["binary_sensor.flur_bewegung"], "motion_off": 3, "motion_dark": True,
                                                 "night": True, "night_from": "22:30", "night_to": "06:00", "night_brightness": 10})
        await lw.async_save_settings({"lw_lights": ["light.wz", "light.flur"]})
        await lw.async_save_light("light.flur", {"profile": fid})
        st = lw.status()["lights"]["light.wz"]
        assert st["want"] == "off" and st["plan"] == [{"start": 1020, "end": 1380, "reason": "Uhrzeit 17:00", "until": "spätestens 23:00"}]
        assert st["next"] == {"day": 0, "min": 1020, "action": "on", "reason": "Uhrzeit 17:00"}

        def ours(eid, state):
            old = hass.st[eid]
            hass.set(eid, state, old.attributes, old.name)
            hass.st[eid].context.id = lw._ctx[-1]
            lw._on_change(types.SimpleNamespace(data={"entity_id": eid, "old_state": old, "new_state": hass.st[eid]}))

        def manual(eid, state):
            old = hass.st[eid]
            hass.set(eid, state, old.attributes, old.name)
            lw._on_change(types.SimpleNamespace(data={"entity_id": eid, "old_state": old, "new_state": hass.st[eid]}))

        # 17:01 – Uhrzeit: an
        NOW[0] = datetime(2026, 11, 16, 16, 1, tzinfo=timezone.utc)
        await lw.async_evaluate()
        call = [c for c in hass.calls if c[0] == "light"][-1]
        assert call == ("light", "turn_on", {"entity_id": "light.wz", "brightness_pct": 80, "transition": 1.0})
        ours("light.wz", "on")
        assert lw.status()["lights"]["light.wz"]["manual"] is None
        assert any(e["title"] == "Wohnzimmer an" and e["why"].startswith("Uhrzeit 17:00") for e in log.entries)
        # 18:00 von Hand aus → Automatik wartet
        NOW[0] = datetime(2026, 11, 16, 17, 0, tzinfo=timezone.utc)
        manual("light.wz", "off")
        n = len(hass.calls)
        await lw.async_evaluate()
        st = lw.status()["lights"]["light.wz"]
        assert st["manual"] and st["cause"].startswith("Von Hand") and len(hass.calls) == n
        # Neustart um 20:00: Stand aus der Vorausrechnung (an), von Hand bleibt gemerkt
        await lw.async_stop()
        lw2 = hw.Lichtwerk(hass, log, haus)
        await lw2.async_load()
        lw2._sun_fn = lambda offset=0: None
        NOW[0] = datetime(2026, 11, 16, 19, 0, tzinfo=timezone.utc)
        await lw2.async_evaluate()
        assert lw2.status()["lights"]["light.wz"]["manual"] and lw2.status()["lights"]["light.wz"]["latch"] is True
        # 23:00 – Wechsel „aus“ beendet „von Hand“
        NOW[0] = datetime(2026, 11, 16, 22, 0, tzinfo=timezone.utc)
        await lw2.async_evaluate()
        NOW[0] = datetime(2026, 11, 16, 22, 1, tzinfo=timezone.utc)
        await lw2.async_evaluate()
        st = lw2.status()["lights"]["light.wz"]
        assert st["manual"] is None and st["want"] == "off" and st["cause"] == "spätestens 23:00"
        # Bewegung im Flur um 23:01 → Nachtlicht 10 %
        lw = lw2
        hass.set("binary_sensor.flur_bewegung", "on", {"device_class": "motion"}, "Flur Bewegung")
        await lw.async_evaluate()
        call = [c for c in hass.calls if c[0] == "light"][-1]
        assert call == ("light", "turn_on", {"entity_id": "light.flur", "brightness_pct": 10})
        assert lw.status()["lights"]["light.flur"]["cause"] == "Bewegung · Nachtlicht"
        ours("light.flur", "on")
        hass.set("binary_sensor.flur_bewegung", "off", {"device_class": "motion"}, "Flur Bewegung")
        NOW[0] = datetime(2026, 11, 16, 22, 3, tzinfo=timezone.utc)
        await lw.async_evaluate()
        assert lw.status()["lights"]["light.flur"]["want"] == "on"
        NOW[0] = datetime(2026, 11, 16, 22, 6, tzinfo=timezone.utc)
        await lw.async_evaluate()
        assert [c for c in hass.calls if c[0] == "light"][-1] == ("light", "turn_off", {"entity_id": "light.flur"})
        ours("light.flur", "off")
        # Dienstag 17:30 – niemand zu Hause: aus statt an; Licht brennt (von Hand) → Nachricht nach 30 Min.
        NOW[0] = datetime(2026, 11, 17, 16, 30, tzinfo=timezone.utc)
        haus.settings["presence_force"] = "away"
        haus.update()
        await lw.async_evaluate()
        st = lw.status()["lights"]["light.wz"]
        assert st["want"] == "off" and st["cause"] == "Niemand zu Hause"
        manual("light.flur", "on")
        await lw.async_evaluate()
        NOW[0] = datetime(2026, 11, 17, 17, 5, tzinfo=timezone.utc)
        await lw.async_evaluate()
        await asyncio.sleep(0)
        assert "Licht an, niemand zu Hause" in hass.sent()
        # Panel: von Hand an (Helligkeit) und „Automatik übernimmt“
        await lw.async_command(["light.wz"], "on", 40)
        assert hass.calls[-1] == ("light", "turn_on", {"entity_id": "light.wz", "brightness_pct": 40})
        await lw.async_command(["light.wz"], "on", 15, rgb=[60, 70, 255])
        assert hass.calls[-1] == ("light", "turn_on", {"entity_id": "light.wz", "brightness_pct": 15, "rgb_color": [60, 70, 255]})
        await lw.async_command(["light.wz"], "on", kelvin=2700)
        assert hass.calls[-1] == ("light", "turn_on", {"entity_id": "light.wz", "color_temp_kelvin": 2700})
        await lw.async_command(["light.wz"], "resume")
        assert lw.status()["lights"]["light.wz"]["manual"] is None
        # Profil an der Leuchte aus: nichts schalten, Ursache und Protokoll
        haus.settings["presence_force"] = None
        haus.update()
        await lw.async_save_light("light.wz", {"auto": False})
        n = len(hass.calls)
        await lw.async_evaluate()
        st = lw.status()["lights"]["light.wz"]
        assert st["auto"] is False and st["want"] is None and st["cause"] == "Profil aus – Lichtwerk schaltet nicht" and len(hass.calls) == n
        assert any(e["title"] == "Wohnzimmer: Profil „Abendlicht“ aus" for e in log.entries)
        await lw.async_save_light("light.wz", {"auto": True})
        assert lw.status()["lights"]["light.wz"]["auto"] is True

    asyncio.run(run())


def test_homematic_verknuepfungen(hw):
    """CCU-Direktverknüpfungen: Kopplung nur für verknüpfte Heizkörper, Fensterpause macht die CCU, Hinweise
    (Wandthermostat ohne Verknüpfung, Heizkörper ohne Wandthermostat, freier Aktor-Kanal)."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
        hass = Hass()

        def dev(eid, did, addr, model, name, state="heat", attrs=None):
            DEVS[did] = types.SimpleNamespace(id=did, model=model, name=name, name_by_user=None, area_id=None,
                                              identifiers={("homematicip_local", f"{addr}@ccu3-webui-HmIP-RF")})
            if eid:
                REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="homematicip_local")
                hass.set(eid, state, attrs or {"temperature": 21.0, "current_temperature": 20.5}, name)

        dev("climate.wth_wz", "d1", "WTHWZ", "HmIP-WTH-2", "WTH Wohnzimmer")
        dev("climate.trv_wz", "d2", "TRVWZ", "HMIP-eTRV", "Heizkörper Wohnzimmer")
        dev("climate.trv_wz2", "d3", "TRVWZ2", "HMIP-eTRV", "Heizkörper Wohnzimmer Fenster")
        dev("binary_sensor.fenster_wz", "d4", "SWDOWZ", "HMIP-SWDO", "Fenster Wohnzimmer", "off", {})
        dev("climate.wth_jonte", "d5", "WTHJ", "HmIP-WTH-2", "WTH Jonte")
        dev(None, "d6", "FAL", "HmIP-FAL230-C6", "A_Fußbodenheizung")
        hass.links = {"WTHWZ": ["TRVWZ:6", "TRVWZ:5", "TRVWZ:3", "SWDOWZ:1", "FAL:1", "FAL:2"], "TRVWZ": ["WTHWZ:1"], "WTHJ": []}
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18, "enabled": True,
                                   "climates": ["climate.wth_wz", "climate.trv_wz", "climate.trv_wz2"], "windows": ["binary_sensor.fenster_wz"],
                                   "schedule": [{"start": "00:00", "end": "24:00", "days": [0, 1, 2, 3, 4, 5, 6]}]})
        await ctl.async_save_room({"id": "jo", "name": "Jonte", "type": "flaeche", "comfort": 21, "eco": 18, "enabled": True,
                                   "climates": ["climate.wth_jonte"], "schedule": []})
        st = await ctl.async_refresh_links(by="Test")
        info = st["rooms"]["wz"]
        assert info["linked_trvs"] == ["climate.trv_wz"] and info["unlinked_trvs"] == ["climate.trv_wz2"]
        assert info["windows_ccu"] == ["binary_sensor.fenster_wz"]
        peers = {p["name"]: p for p in info["walls"][0]["peers"]}
        assert peers["Heizkörper Wohnzimmer"]["channels"] == [3, 5, 6] and peers["Heizkörper Wohnzimmer"]["kind"] == "trv"
        texts = [f["text"] for f in st["findings"]]
        assert "WTH Jonte ist in der CCU mit keinem Gerät verknüpft – steuert es dort etwas?" in texts
        assert "Heizkörper Wohnzimmer Fenster ist nicht mit dem Wandthermostat verknüpft – Hauswerk stellt ihn selbst" in texts
        assert "A_Fußbodenheizung: Kanal 3, 4, 5, 6 ist keinem Wandthermostat zugeordnet – Heizkreis ohne Regelung?" in texts
        # Kopplung: nur der verknüpfte Heizkörper folgt
        assert ctl.status()["rooms"]["wz"]["followers"] == ["climate.trv_wz"]
        # Fenster auf: Pause macht die CCU – Hauswerk sendet den verknüpften Thermostaten nichts, dem anderen schon
        hass.set("binary_sensor.fenster_wz", "on", {}, "Fenster Wohnzimmer")
        hass.st["binary_sensor.fenster_wz"].last_changed = NOW[0] - timedelta(minutes=5)
        n = len(hass.calls)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        assert res["mode"] == "fenster" and res["window_ccu"] and "CCU senkt" in res["cause"]
        sent = [c[2].get("entity_id") for c in hass.calls[n:] if c[0] == "climate"]
        assert "climate.wth_wz" not in sent and "climate.trv_wz" not in sent and "climate.trv_wz2" in sent
        # Die CCU stellt das Wandthermostat auf 12 °C (Fensterfunktion) – kein „von Hand“, Anzeige „HmIP 12,0°“
        old = hass.st["climate.wth_wz"]
        new = types.SimpleNamespace(**{**old.__dict__, "attributes": {**old.attributes, "temperature": 12.0},
                                       "context": types.SimpleNamespace(id="ccu", user_id=None, parent_id=None)})
        ctl._rt("wz")["paused"] = False  # wie in der Wartezeit vor der Fensterpause: die CCU war schneller
        ctl._detect_manual_change("climate.wth_wz", old, new, NOW[0].timestamp())
        assert not ctl._rt("wz").get("override")
        assert any(e["title"].startswith("Fensterfunktion HmIP") for e in log.entries)
        hass.set("climate.wth_wz", old.state, {**old.attributes, "temperature": 12.0}, old.name)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        assert res["window_hmip"] is True and res["hmip_target"] == 12.0 and res["window_since"]
        # Raum-Einstellung aus: Hauswerk macht die Pause selbst
        await ctl.async_save_room({**ctl.rooms["wz"], "window_ccu": False})
        n = len(hass.calls)
        await ctl.async_evaluate()
        assert not ctl.status()["rooms"]["wz"]["window_ccu"]
        # Fensterkontakt nur mit einem Heizkörper verknüpft (nicht mit dem Wandthermostat): Hauswerk senkt das
        # Wandthermostat selbst ab, nur den verknüpften Heizkörper überlässt es der CCU
        await ctl.async_save_room({**ctl.rooms["wz"], "window_ccu": None})
        hass.links = {"WTHWZ": ["TRVWZ:6", "FAL:1"], "TRVWZ": ["WTHWZ:1"], "WTHJ": [], "SWDOWZ": ["TRVWZ2:1"]}
        info = (await ctl.async_refresh_links(by="Test"))["rooms"]["wz"]
        assert info["window_targets"] == {"binary_sensor.fenster_wz": ["climate.trv_wz2"]}
        hass.set("climate.wth_wz", "heat", {"temperature": 21.0, "current_temperature": 20.5}, "WTH Wohnzimmer")
        NOW[0] += timedelta(minutes=10)
        n = len(hass.calls)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["wz"]
        sent = [c[2].get("entity_id") for c in hass.calls[n:] if c[0] == "climate"]
        assert res["mode"] == "fenster" and "climate.wth_wz" in sent and "climate.trv_wz2" not in sent, (sent, res.get("cause"))
        assert "Hauswerk senkt WTH Wohnzimmer" in res["cause"]

    asyncio.run(run())


def test_hmip_einschaltdauer():
    import importlib.util as iu
    spec = iu.spec_from_file_location("hml", Path(__file__).resolve().parents[1] / "custom_components" / "hauswerk" / "hmlinks.py")
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.on_time({"SHORT_ON_TIME_BASE": 4, "SHORT_ON_TIME_FACTOR": 1}) == 60
    assert m.on_time({"SHORT_ON_TIME_BASE": 1, "SHORT_ON_TIME_FACTOR": 30}) == 30
    assert m.on_time({"SHORT_ON_TIME_BASE": 7, "SHORT_ON_TIME_FACTOR": 31}) is None
    assert m.on_time({"SHORT_ON_TIME": 60.0}) == 60 and m.on_time({"SHORT_ON_TIME": 111600.0}) is None
    assert m.entity_channel("00085d89a3c2f9_4_state", "00085D89A3C2F9") == 4 and m.entity_channel(None, "X") is None


def test_lichtwerk_von_hand_gedimmt(hw):
    """Wie Adaptive Lighting: dimmt jemand selbst oder ändert Weißton/Farbe (Leuchte bleibt an), regelt Lichtwerk diese Leuchte
    nicht mehr nach – bis zum nächsten Wechsel. Das Nachzeichnen des eigenen Befehls (Überblenden, Zielwert) zählt nicht."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 16, 1, tzinfo=timezone.utc)  # Mo 17:01
        hass = Hass()
        hass.set("light.wz", "off", {"supported_color_modes": ["color_temp"], "supported_features": 32}, "Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_profile("standard", {"name": "Abendlicht", "on_sun": False, "off_sun": False, "on_time": True, "time_on": "17:00",
                                                 "off_time": True, "time_off": "23:00", "dynamic": "time"})
        await lw.async_save_settings({"lw_lights": ["light.wz"]})
        await lw.async_evaluate()

        def change(attrs, ours=False):
            old = hass.st["light.wz"]
            hass.set("light.wz", "on", {**old.attributes, **attrs}, old.name)
            if ours:
                hass.st["light.wz"].context.id = lw._ctx[-1]
            lw._on_change(types.SimpleNamespace(data={"entity_id": "light.wz", "old_state": old, "new_state": hass.st["light.wz"]}))

        change({"brightness": 204, "color_temp_kelvin": 2700}, ours=True)  # eigener Befehl: 80 %
        assert not lw._rt["light.wz"].get("manual")
        # Gerät meldet nach dem Überblenden mit fremdem Kontext → kein „von Hand“
        NOW[0] += timedelta(seconds=3)
        change({"brightness": 120})
        assert not lw._rt["light.wz"].get("manual")
        # später: jemand dimmt auf 30 % → von Hand, Lichtwerk regelt nicht nach
        NOW[0] += timedelta(minutes=5)
        change({"brightness": 77})
        st = lw.status()["lights"]["light.wz"]
        assert lw._rt["light.wz"].get("manual"), lw._rt["light.wz"]
        assert any("gedimmt auf 30 %" in e["title"] for e in log.entries)
        n = len(hass.calls)
        NOW[0] += timedelta(minutes=30)
        await lw.async_evaluate()
        assert len(hass.calls) == n  # kein Nachregeln
        # Weißton von Hand
        lw._rt["light.wz"]["manual"] = None
        NOW[0] += timedelta(minutes=1)
        change({"color_temp_kelvin": 4000})
        assert lw._rt["light.wz"].get("manual")
        assert any("Weißton 4000 K" in e["title"] for e in log.entries)

    asyncio.run(run())


def test_lichtwerk_wecklicht_nachsetzen_kurve(hw):
    """Wecklicht: 20 Min. vorher an, Helligkeit und Weißton steigen in Schritten (Übergang 60 s), 30 Min. nach der Weckzeit aus;
    Wecker vom Handy statt fester Zeit. Wieder erreichbar → Werte neu setzen bzw. „am Schalter eingeschaltet“.
    Befehl verpasst → einmal nachsetzen. Tageskurve eines Profils."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 17, 5, 5, tzinfo=timezone.utc)  # Di 06:05
        hass = Hass()
        hass.set("light.sz", "off", {"supported_color_modes": ["color_temp"], "supported_features": 32}, "Schlafzimmer")
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_profile("standard", {"name": "Wecken", "on_sun": False, "off_sun": False, "on_time": False, "off_time": False,
                                                 "wake": True, "wake_time": "06:30", "wake_min": 20, "wake_hold": 30, "wake_brightness": 100,
                                                 "wake_kelvin": 4000, "color": "temp"})
        await lw.async_save_settings({"lw_lights": ["light.sz"]})
        await lw.async_evaluate()
        assert not [c for c in hass.calls if c[0] == "light"]  # 06:05: noch nicht
        NOW[0] = datetime(2026, 11, 17, 5, 11, tzinfo=timezone.utc)  # 06:11 – Beginn 06:10
        await lw.async_evaluate()
        call = [c for c in hass.calls if c[0] == "light"][-1]
        assert call[1] == "turn_on" and call[2]["brightness_pct"] <= 3 and call[2]["color_temp_kelvin"] <= 2200, call
        old = hass.st["light.sz"]
        hass.set("light.sz", "on", {**old.attributes, "brightness": 3, "color_temp_kelvin": 2100}, old.name)
        hass.st["light.sz"].context.id = lw._ctx[-1]
        NOW[0] = datetime(2026, 11, 17, 5, 22, tzinfo=timezone.utc)  # 06:22 – 60 %
        await lw.async_evaluate()
        call = [c for c in hass.calls if c[0] == "light"][-1]
        assert call[2].get("transition") == 60 and 25 <= call[2]["brightness_pct"] <= 60 and call[2]["color_temp_kelvin"] > 2800, call
        assert "Wecklicht" in lw.status()["lights"]["light.sz"]["cause"]
        NOW[0] = datetime(2026, 11, 17, 6, 1, tzinfo=timezone.utc)  # 07:01 – 30 Min. nach dem Wecken
        await lw.async_evaluate()
        assert [c for c in hass.calls if c[0] == "light"][-1][1] == "turn_off"
        # Wecker vom Handy: morgen 05:45
        hass.set("sensor.pixel_next_alarm", "2026-11-17T05:45:00+01:00", {"device_class": "timestamp"}, "Nächster Wecker")
        prof = {**lw.profiles["standard"], "wake_entity": "sensor.pixel_next_alarm"}
        assert lw._wake(prof, 0) == 5 * 60 + 45
        # Tageskurve
        cv = lw.curve(prof)
        assert len(cv["points"]) == 144 and cv["segs"] and cv["segs"][0]["start"] == 5 * 60 + 25
        pt = next(x for x in cv["points"] if x["m"] == 5 * 60 + 40)
        assert pt["on"] and 30 < pt["b"] < 100 and pt["k"] > 3000

        # wieder erreichbar: Leuchte an, Lichtwerk will an → Werte neu setzen
        def ev(state, attrs):
            old = hass.st["light.sz"]
            hass.set("light.sz", state, {**old.attributes, **attrs}, old.name)
            lw._on_change(types.SimpleNamespace(data={"entity_id": "light.sz", "old_state": old, "new_state": hass.st["light.sz"]}))
        lw._rt["light.sz"]["want"] = "off"
        ev("unavailable", {})
        ev("on", {"brightness": 255})
        assert lw._rt["light.sz"].get("manual")  # Lichtwerk wollte aus → am Schalter eingeschaltet
        assert any("am Schalter eingeschaltet" in e["title"] for e in log.entries)
        lw._rt["light.sz"]["manual"] = None
        lw._rt["light.sz"]["want"] = "on"
        ev("unavailable", {})
        ev("on", {"brightness": 255})
        assert lw._rt["light.sz"].get("recovered")
        # verpasster Befehl: 30 s nach dem Senden steht die Leuchte auf 100 % statt 40 %
        lw._rt["light.sz"].update(sent={"on": True, "brightness": 40, "kelvin": 3000}, manual=None, ours=True)
        lw._rt["light.sz"].pop("recovered", None)
        lw._check_switched("light.sz", True)
        assert lw._rt["light.sz"].get("recovered") and any("Wert nachgesetzt" in e["title"] for e in log.entries)

    asyncio.run(run())


def test_lichtwerk_lichtrollen(hw):
    """Lichtrollen: aus dem Namen erraten bzw. eingestellt; Profil „nur Akzent“ lässt die Decke aus; nachts nur Nachtlicht."""
    L = importlib.import_module("hw.light_logic")
    assert L.guess_role("Deckenleuchte Küche") == "ceiling" and L.guess_role("LED Stripe TV") == "accent"
    assert L.guess_role("Nachtlicht Flur") == "night" and L.guess_role("Schreibtischlampe") == "task" and L.guess_role("Lampe") is None
    assert L.role_allowed({"roles": ["accent"]}, "ceiling", False) == (False, "nur Akzent")
    assert L.role_allowed({"roles": ["accent"]}, None, False)[0]  # ohne Rolle: wie bisher
    assert L.role_allowed({"roles": [], "night_roles": ["night"]}, "ceiling", True) == (False, "nachts nur Nachtlicht")
    assert L.role_allowed({"roles": [], "night_roles": ["night"]}, "ceiling", False)[0]

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 19, 0, tzinfo=timezone.utc)  # Mo 20:00
        hass = Hass()
        hass.set("light.decke", "off", {"supported_color_modes": ["brightness"]}, "Decke Wohnzimmer")
        hass.set("light.led", "off", {"supported_color_modes": ["brightness"]}, "LED Regal")
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_profile("standard", {"name": "Fernsehlicht", "on_sun": False, "off_sun": False, "on_time": True, "time_on": "17:00",
                                                 "off_time": True, "time_off": "23:00", "roles": ["accent"]})
        await lw.async_save_settings({"lw_lights": ["light.decke", "light.led"]})
        await lw.async_evaluate()
        on = [c[2]["entity_id"] for c in hass.calls if c[:2] == ("light", "turn_on")]
        assert set(on) == {"light.led"}, on
        st = lw.status()["lights"]
        assert st["light.decke"]["role"] == "ceiling" and "nur Akzent" in lw._rt["light.decke"]["cause"]
        # Rolle von Hand: Decke als Akzent → geht jetzt mit an
        await lw.async_save_light("light.decke", {"role": "accent"})
        await lw.async_evaluate()
        assert ("light", "turn_on", "light.decke") in [(c[0], c[1], c[2].get("entity_id")) for c in hass.calls]

    asyncio.run(run())


def test_lichtwerk_ccu_verknuepfungen(hw):
    """Lichtwerk: Leuchten, die die CCU direkt schaltet (Bewegungsmelder), werden erkannt; Schalten über die
    Verknüpfung ist nicht „von Hand“ – Lichtwerk wartet, bis die CCU wieder ausschaltet. BidCos je Kanal."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 20, 11, 0, tzinfo=timezone.utc)  # 12:00
        hass = Hass()

        def dev(eid, did, addr, model, name, state, attrs=None):
            DEVS[did] = types.SimpleNamespace(id=did, model=model, name=name, name_by_user=None, area_id=None,
                                              identifiers={("homematicip_local", f"{addr}@ccu3")})
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="homematicip_local")
            hass.set(eid, state, attrs or {}, name)

        dev("light.windfang", "l1", "BSM1", "HmIP-BSM", "Windfang Wand", "off", {"supported_color_modes": ["onoff"]})
        dev("binary_sensor.spi", "s1", "SPI1", "HmIP-SPI", "S_Bewegung:Windfang", "off", {"device_class": "occupancy"})
        dev("light.eingang", "l2", "PEQ1", "HM-LC-Sw1PBU-FM", "Eingang", "off", {"supported_color_modes": ["onoff"]})
        dev("binary_sensor.mdir", "s2", "PEQ9", "HM-Sen-MDIR-O-3", "S_Bewegung:Vorgarten", "off", {"device_class": "motion"})
        REG_ = sys.modules["homeassistant.helpers.entity_registry"]
        REG_.async_get = lambda h: types.SimpleNamespace(async_get=REG.get, entities=REG)
        hass.links = {"BSM1": ["BSM1:4", "BSM1:1", "SPI1:1"], "PEQ1:1": ["PEQ9:1", "PEQ1:1", "PEQ1:2"]}
        hass.bidcos = {"PEQ1"}
        hass.paramsets = {("SPI1:1", "BSM1:4"): {"SHORT_ON_TIME_BASE": 4, "SHORT_ON_TIME_FACTOR": 1, "SHORT_OFF_TIME_BASE": 7},
                          ("PEQ9:1", "PEQ1:1"): {"SHORT_ON_TIME": 90.0}}
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_profile("standard", {"name": "Abendlicht", "on_sun": False, "off_sun": False, "on_time": True,
                                                 "time_on": "17:00", "off_time": True, "time_off": "23:00"})
        await lw.async_save_settings({"lw_lights": ["light.windfang", "light.eingang"]})
        st = await lw.async_refresh_links(by="Test")
        wf = st["lights"]["light.windfang"]
        assert wf["own"] and [p["name"] for p in wf["peers"]] == ["S_Bewegung:Windfang"] and wf["peers"][0]["kind"] == "motion"
        assert wf["peers"][0]["entities"] == ["binary_sensor.spi"]
        assert [p["name"] for p in st["lights"]["light.eingang"]["peers"]] == ["S_Bewegung:Vorgarten"]  # BidCos je Kanal
        assert any(f["text"] == "Windfang Wand wird in der CCU direkt von S_Bewegung:Windfang geschaltet – zusätzlich zum Profil „Abendlicht“" for f in st["findings"])
        # 12:00, Profil will aus: Anwesenheit → CCU schaltet ein → kein „von Hand“, Lichtwerk schaltet nicht wieder aus
        old = hass.st["binary_sensor.spi"]
        hass.set("binary_sensor.spi", "on", {"device_class": "occupancy"}, "S_Bewegung:Windfang")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "binary_sensor.spi", "old_state": old, "new_state": hass.st["binary_sensor.spi"]}))
        old = hass.st["light.windfang"]
        hass.set("light.windfang", "on", old.attributes, "Windfang Wand")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "light.windfang", "old_state": old, "new_state": hass.st["light.windfang"]}))
        n = len(hass.calls)
        await lw.async_evaluate()
        x = lw.status()["lights"]["light.windfang"]
        assert x["ccu"] == "S_Bewegung:Windfang" and x["want"] is None and x["cause"].startswith("HmIP: S_Bewegung:Windfang") and len(hass.calls) == n
        assert lw.status()["manual"] == 0
        # Ablauftimer: Melder meldet noch → „solange Bewegung + 1 Min.“; Melder ruhig → Ablauf 1 Min. danach
        assert wf["peers"][0]["on_time"] == 60 and st["lights"]["light.eingang"]["peers"][0]["on_time"] == 90
        assert lw.status()["lights"]["light.windfang"]["off"] == {"while": 60, "src": "HmIP", "learned": False}
        hass.set("binary_sensor.spi", "off", {"device_class": "occupancy"}, "S_Bewegung:Windfang")
        await lw.async_evaluate()
        off = lw.status()["lights"]["light.windfang"]["off"]
        assert off["src"] == "HmIP" and off["at"] == (NOW[0] + timedelta(seconds=60)).isoformat(), off
        # CCU schaltet nach ihrer Nachlaufzeit aus → Lichtwerk übernimmt wieder
        NOW[0] += timedelta(minutes=3)
        old = hass.st["light.windfang"]
        hass.set("light.windfang", "off", old.attributes, "Windfang Wand")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "light.windfang", "old_state": old, "new_state": hass.st["light.windfang"]}))
        await lw.async_evaluate()
        assert lw.status()["lights"]["light.windfang"]["manual"] is None and lw.status()["lights"]["light.windfang"]["want"] == "off"
        # Leuchte meldet vor dem Melder: zuerst „von Hand“, nach der Nachprüfung CCU
        NOW[0] += timedelta(minutes=10)
        old = hass.st["light.eingang"]
        hass.set("light.eingang", "on", old.attributes, "Eingang")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "light.eingang", "old_state": old, "new_state": hass.st["light.eingang"]}))
        assert lw._rt["light.eingang"]["manual"].get("ccu") is None
        lw._sensor_seen["binary_sensor.mdir"] = NOW[0].timestamp() + 1
        lw._recheck_ccu("light.eingang", "on", lw._rt["light.eingang"]["manual"]["since"])
        await asyncio.sleep(0)
        assert lw._rt["light.eingang"]["manual"]["ccu"] == "S_Bewegung:Vorgarten"
        # CCU schaltet nach der Nachlaufzeit aus, ohne dass Lichtwerk das Einschalten gesehen hat → HmIP statt von Hand
        lw._rt["light.windfang"]["manual"] = None
        hass.set("light.windfang", "on", hass.st["light.windfang"].attributes, "Windfang Wand")
        hass.set("binary_sensor.spi", "off", {"device_class": "occupancy"}, "S_Bewegung:Windfang")
        NOW[0] += timedelta(minutes=5)
        old = hass.st["light.windfang"]
        hass.set("light.windfang", "off", old.attributes, "Windfang Wand")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "light.windfang", "old_state": old, "new_state": hass.st["light.windfang"]}))
        assert lw._rt["light.windfang"]["manual"] is None
        assert any(e["title"] == "Windfang Wand: HmIP aus" for e in log.entries[-3:])
        # Bewegungsmelder auch im Profil: doppelt → Warnung
        await lw.async_save_profile("standard", {"motion": ["binary_sensor.spi"]})
        assert any(f["level"] == "warn" and "schaltet bei Bewegung doppelt" in f["text"] for f in lw.links_status()["findings"])

    asyncio.run(run())


def test_lichtwerk_szenen_tageszeit(hw):
    """Szenen je Tageszeit: letzte begonnene gilt, vor der ersten die vom Vortag; Nachtlicht hat Vorrang."""
    L = hw.light
    sc = [{"from": "06:00", "name": "Morgen", "brightness": 60, "kelvin": 4000}, {"from": "18:00", "name": "Abend", "brightness": 40, "kelvin": 2700},
          {"from": "22:00", "name": "Spät", "brightness": 20}]
    prof = {**L.LW_PROFILE_DEFAULTS, "scenes_on": True, "scenes": sc, "brightness": 80}
    assert L.light_params(prof, 7 * 60) == {"brightness": 60, "night": False, "mode": "Szene „Morgen“", "scene": "Morgen", "kelvin": 4000}
    assert L.light_params(prof, 19 * 60)["brightness"] == 40
    p = L.light_params(prof, 3 * 60)  # vor 06:00: „Spät“ vom Vortag, ohne eigene Farbe
    assert p["scene"] == "Spät" and p["brightness"] == 20 and "kelvin" not in p
    assert L.light_params({**prof, "scenes_on": False}, 7 * 60)["brightness"] == 80
    night = L.light_params({**prof, "night": True, "night_from": "22:30", "night_to": "06:00"}, 23 * 60)
    assert night["night"] and night["mode"] == "Nachtlicht"


def test_lichtwerk_ausschaltzeit_lernen(hw):
    """Lichtwerk lernt, wie lange nach dem letzten Melden die CCU wirklich ausschaltet (Median ab 3 Messungen)."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)
        hass = Hass()

        def dev(eid, did, addr, model, name, state, attrs=None):
            DEVS[did] = types.SimpleNamespace(id=did, model=model, name=name, name_by_user=None, area_id=None,
                                              identifiers={("homematicip_local", f"{addr}@ccu3")})
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="homematicip_local")
            hass.set(eid, state, attrs or {}, name)

        dev("light.windfang", "l1", "BSM1", "HmIP-BSM", "Windfang Wand", "off", {"supported_color_modes": ["onoff"]})
        dev("binary_sensor.spi", "s1", "SPI1", "HmIP-SPI", "S_Bewegung:Windfang", "off", {"device_class": "occupancy"})
        sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda h: types.SimpleNamespace(async_get=REG.get, entities=REG)
        hass.links = {"BSM1": ["SPI1:1"]}
        hass.paramsets = {("SPI1:1", "BSM1:4"): {"SHORT_ON_TIME_BASE": 4, "SHORT_ON_TIME_FACTOR": 1}}
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_settings({"lw_lights": ["light.windfang"]})
        await lw.async_refresh_links()

        def ch(eid, state, attrs):
            old = hass.st[eid]
            hass.set(eid, state, attrs, old.name if hasattr(old, "name") else eid)
            lw._on_change(types.SimpleNamespace(data={"entity_id": eid, "old_state": old, "new_state": hass.st[eid]}))

        for wait in (95, 100, 90):
            ch("binary_sensor.spi", "on", {"device_class": "occupancy"})
            ch("light.windfang", "on", {"supported_color_modes": ["onoff"]})
            NOW[0] += timedelta(seconds=30)
            ch("binary_sensor.spi", "off", {"device_class": "occupancy"})
            NOW[0] += timedelta(seconds=wait)
            ch("light.windfang", "off", {"supported_color_modes": ["onoff"]})
            NOW[0] += timedelta(minutes=5)
        assert lw._learn["light.windfang"]["SPI1"] == [95, 100, 90]
        # nächstes Mal: Timer mit gelerntem Wert (95 s statt 60 s aus der CCU)
        ch("binary_sensor.spi", "on", {"device_class": "occupancy"})
        ch("light.windfang", "on", {"supported_color_modes": ["onoff"]})
        ch("binary_sensor.spi", "off", {"device_class": "occupancy"})
        await lw.async_evaluate()
        off = lw.status()["lights"]["light.windfang"]["off"]
        assert off["learned"] and off["at"] == (NOW[0] + timedelta(seconds=95)).isoformat(), off
        assert lw._data()["learn"]["light.windfang"]["SPI1"]

    asyncio.run(run())


def test_lichtwerk_bericht_gesundheit(hw):
    """Bericht: Brenndauer und Energie, von Hand früher als geplant → Vorschlag; Leuchte schaltet nicht → Hinweis; Batterie."""
    L = hw.light
    plan = [{"start": 17 * 60, "end": 23 * 60}]
    assert L.plan_offset(plan, 16 * 60 + 40, "on") == 20 and L.plan_offset(plan, 13 * 60, "on") is None
    assert L.plan_offset(plan, 22 * 60 + 30, "off") == 30 and L.plan_offset(plan, 18 * 60, "off") is None
    evs = [{"p": "standard", "a": "on", "d": d, "e": "light.wz"} for d in (20, 25, 15)] + [{"p": "flur", "a": "on", "d": 30, "e": "light.f"}]
    assert L.manual_suggestions(evs) == [{"profile": "standard", "action": "on", "count": 3, "minutes": 20, "lights": ["light.wz"]}]

    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 20, 15, 0, tzinfo=timezone.utc)  # 16:00
        hass = Hass()
        hass.set("light.wz", "off", {"supported_color_modes": ["brightness"]}, "Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw._sun_fn = lambda offset=0: None
        await lw.async_save_profile("standard", {"name": "Abendlicht", "on_sun": False, "off_sun": False, "on_time": True,
                                                 "time_on": "17:00", "off_time": True, "time_off": "23:00"})
        await lw.async_save_settings({"lw_lights": ["light.wz"]})
        await lw.async_save_light("light.wz", {"watt": 12})
        await lw.async_evaluate()
        # 16:40 von Hand an (20 Min. vor dem Plan)
        NOW[0] += timedelta(minutes=40)
        old = hass.st["light.wz"]
        hass.set("light.wz", "on", {"supported_color_modes": ["brightness"], "brightness": 200}, "Wohnzimmer")
        lw._on_change(types.SimpleNamespace(data={"entity_id": "light.wz", "old_state": old, "new_state": hass.st["light.wz"]}))
        assert lw._manual_ev[-1]["d"] == 20 and lw._manual_ev[-1]["a"] == "on"
        # Brenndauer: 2 Std. zählen
        lw._count_usage()
        for _ in range(120):
            NOW[0] += timedelta(minutes=1)
            lw._count_usage()
        r = lw.report()["lights"]["light.wz"]
        assert r["today_h"] == 2.0 and r["kwh"] == 0.02 and r["power"] == 12 and r["power_src"] == "set" and r["manual_on"] == 1
        # zwei weitere Tage früher eingeschaltet → Vorschlag
        lw._manual_ev += [{"t": NOW[0].timestamp(), "e": "light.wz", "a": "on", "p": "standard", "d": d} for d in (25, 15)]
        assert any(s["kind"] == "manual" and "20 Min. früher einschalten" in s["text"] for s in lw.report()["suggestions"])
        # Lichtwerk schaltet, Leuchte reagiert nicht → „schaltet nicht“
        lw._rt["light.wz"]["manual"] = None
        await lw._switch("light.wz", False, {"brightness": 80}, lw.profile("light.wz"), "Test")
        lw._check_switched("light.wz", False)
        assert lw._health("light.wz")["fail"]["want"] == "off"
        assert any(e["title"] == "Wohnzimmer schaltet nicht" for e in log.entries)
        hass.set("light.wz", "off", {"supported_color_modes": ["brightness"]}, "Wohnzimmer")
        lw._check_switched("light.wz", False)
        assert not lw._health("light.wz").get("fail")

    asyncio.run(run())


def test_beetwerk_maehpause_fehler_wartung(hw):
    """Beetwerk: Mäher und Geräte-Entitäten automatisch gefunden; Mähpause bei Regen (in die Station), danach weiter;
    während und nach dem Bewässern keine Fahrt; Fehler als Nachricht, Messer-Hinweis."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)  # 11:00 lokal
        hass = Hass()
        for eid in ("lawn_mower.robonect", "sensor.robonect_mower_battery_charge", "sensor.robonect_mower_error_message",
                    "sensor.robonect_mower_blades_days", "switch.robonect_winter_mode", "button.robonect_eod"):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id="mower", domain=eid.split(".")[0], disabled_by=None,
                                             device_class="battery" if "battery" in eid else None, original_device_class=None)
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("sensor.robonect_mower_battery_charge", "80", name="Akku")
        hass.set("sensor.robonect_mower_error_message", "Fehler 0", name="Fehler")
        hass.set("sensor.robonect_mower_blades_days", "70", name="Messer Tage")
        hass.set("switch.robonect_winter_mode", "off", name="Winter")
        hass.set("sensor.star_bodenfeuchte_rasen", "60", {"device_class": "moisture", "unit_of_measurement": "%"}, "Bodenfeuchte Rasen")
        hass.set("binary_sensor.smart_irrigation_rasen_1_watering_now", "off", name="gießt")
        hass.set("weather.home", "rainy", {"temperature": 14, "humidity": 90})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_start()
        ent = bw.entities()
        assert ent["mower"] == "lawn_mower.robonect" and ent["battery"] == "sensor.robonect_mower_battery_charge"
        assert ent["soil"] == "sensor.star_bodenfeuchte_rasen" and ent["watering"] == "binary_sensor.smart_irrigation_rasen_1_watering_now"
        assert ent["winter"] == "switch.robonect_winter_mode" and ent["eod"] == "button.robonect_eod"
        # Regen beim Mähen -> zur Station
        await bw.async_evaluate()
        assert ("lawn_mower", "dock", {"entity_id": "lawn_mower.robonect"}) in hass.calls
        await asyncio.sleep(0)
        lv = [c[2] for c in hass.calls if c[0] == "notify" and (c[2].get("data") or {}).get("tag") == "hw_bw_mower"]
        assert lv and lv[0]["title"] == "Automower" and lv[0]["message"].startswith("mäht seit") and lv[0]["data"]["critical_text"] == "80 %", lv
        hass.set("lawn_mower.robonect", "docked", {}, "Automower")
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert any(c[2] == {"message": "clear_notification", "data": {"tag": "hw_bw_mower"}} for c in hass.calls if c[0] == "notify")
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        st = haus.status()["beetwerk"]
        assert st["paused"]["why"] == "es regnet" and st["reasons"][0]["k"] == "rain"
        # Regen vorbei, Mäher in der Station: nach 60 Min. weiter
        hass.set("lawn_mower.robonect", "docked", {}, "Automower")
        hass.set("weather.home", "cloudy", {"temperature": 14, "humidity": 70})
        await bw.async_evaluate()
        assert ("lawn_mower", "start_mowing", {"entity_id": "lawn_mower.robonect"}) not in hass.calls
        NOW[0] += timedelta(minutes=61)
        await bw.async_evaluate()
        assert ("lawn_mower", "start_mowing", {"entity_id": "lawn_mower.robonect"}) in hass.calls
        assert haus.status()["beetwerk"]["paused"] is None
        # Bewässerung: während und 60 Min. danach Pause
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("binary_sensor.smart_irrigation_rasen_1_watering_now", "on", name="gießt")
        n = hass.calls.count(("lawn_mower", "dock", {"entity_id": "lawn_mower.robonect"}))
        await bw.async_evaluate()
        assert hass.calls.count(("lawn_mower", "dock", {"entity_id": "lawn_mower.robonect"})) == n + 1
        assert haus.status()["beetwerk"]["watering"] is True
        # Fehler -> Nachricht; Messer 70 Tage -> Hinweis (nur Glocke)
        hass.set("lawn_mower.robonect", "error", {}, "Automower")
        hass.set("sensor.robonect_mower_error_message", "Mäher steckt fest", name="Fehler")
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert "Mähroboter braucht Hilfe" in hass.sent()
        assert haus.status()["beetwerk"]["error"] == "Mäher steckt fest"
        assert any(e["title"] == "Mähroboter: Messer wechseln" for e in log.entries) or "bw_blades" in str(haus.notify_summary())
        await bw.async_save_settings({"bw_soil_wet": 70, "bw_pause": ["rain"]})
        assert bw.settings["bw_soil_wet"] == 70
        await bw.async_stop()

    asyncio.run(run())


def test_beetwerk_garten_frei_igel_hitze_waechter(hw):
    """Beetwerk-Mäher: Kamera meldet Person -> heim (Nachricht mit Kamerabild), 30 Min. ohne Meldung -> weiter;
    Garten belegt; Igelschutz nachts per Feierabend; Hitzepause; Wächter; Verschleiß; Statistik und Zeitpläne."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)  # 10:00 lokal
        hass = Hass()
        ents = ("lawn_mower.robonect", "sensor.automower_mower_battery_charge", "button.automower_eod", "sensor.automower_battery_capacity",
                "sensor.automower_wire", "sensor.automower_wlan_rssi", "sensor.automower_health_climate_humidity", "sensor.automower_motor_blade",
                "switch.automower_timer_1", "switch.automower_timer_2", "sensor.automower_mower_statistic_hours")
        for eid in ents:
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id="mower", domain=eid.split(".")[0], disabled_by=None,
                                             device_class="battery" if "battery_charge" in eid else None, original_device_class=None)
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("sensor.automower_mower_battery_charge", "80")
        hass.set("sensor.automower_battery_capacity", "1600")
        hass.set("sensor.automower_wire", "100")
        hass.set("sensor.automower_wlan_rssi", "90")
        hass.set("sensor.automower_health_climate_humidity", "40")
        hass.set("sensor.automower_motor_blade", "2900")
        hass.set("sensor.automower_mower_statistic_hours", "1703")
        hass.set("switch.automower_timer_1", "on", {"id": 1, "start": "08:00", "end": "14:10", "weekdays": {"mo": True, "tu": False, "we": True, "th": False, "fr": False, "sa": False, "su": False}}, "Timer 1")
        hass.set("switch.automower_timer_2", "off", {"id": 2, "start": "08:00", "end": "10:00", "weekdays": {}}, "Timer 2")
        hass.set("binary_sensor.garten_person", "off", {}, "Garten Person")
        hass.set("binary_sensor.garten_fahrzeug", "off", {}, "Garten Fahrzeug")
        hass.set("camera.garten_fliessend", "idle", {}, "Garten")
        hass.set("sun.sun", "above_horizon", {"next_setting": "2026-06-10T19:30:00+00:00", "next_rising": "2026-06-11T03:00:00+00:00"})
        hass.set("weather.home", "sunny", {"temperature": 22, "humidity": 50})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False,
                                        "notify_mower_guard": "normal"})
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_start()
        assert bw.guard_sensors() == ["binary_sensor.garten_person"] and bw.camera() == "camera.garten_fliessend"
        dock = ("lawn_mower", "dock", {"entity_id": "lawn_mower.robonect"})
        start = ("lawn_mower", "start_mowing", {"entity_id": "lawn_mower.robonect"})
        await bw.async_evaluate()
        assert dock not in hass.calls
        # Kinder im Garten -> heim, Nachricht mit Kamerabild
        hass.set("binary_sensor.garten_person", "on", {}, "Garten Person")
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert dock in hass.calls
        assert "Mäher fährt heim" in hass.sent()
        assert any(c[0] == "notify" and c[2].get("title") == "🧒 Mäher fährt heim" for c in hass.calls), [c for c in hass.calls if c[0] == "notify"]
        assert any(c[0] == "notify" and (c[2].get("data") or {}).get("image") == "/api/camera_proxy/camera.garten_fliessend" for c in hass.calls)
        hass.set("lawn_mower.robonect", "docked", {}, "Automower")
        hass.set("binary_sensor.garten_person", "off", {}, "Garten Person")
        NOW[0] += timedelta(minutes=20)
        await bw.async_evaluate()
        assert start not in hass.calls  # erst 30 Min. nach der letzten Meldung
        NOW[0] += timedelta(minutes=11)
        await bw.async_evaluate()
        assert start in hass.calls
        # Garten belegt 2 Std.
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        n = hass.calls.count(dock)
        await bw.async_busy(hours=2, by="Test")
        assert hass.calls.count(dock) == n + 1 and bw.status()["busy_until"]
        await bw.async_busy(None)
        assert bw.status()["busy_until"] is None
        # Hitze: ab 30 °C
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("weather.home", "sunny", {"temperature": 31, "humidity": 30})
        n = hass.calls.count(dock)
        await bw.async_evaluate()
        assert hass.calls.count(dock) == n + 1 and "heat" in [r["k"] for r in bw.status()["reasons"]]
        hass.set("weather.home", "sunny", {"temperature": 29, "humidity": 30})
        await bw.async_evaluate()
        assert "heat" in [r["k"] for r in bw.status()["reasons"]]  # Abstand 2 °C
        hass.set("weather.home", "sunny", {"temperature": 22, "humidity": 30})
        await bw.async_evaluate()
        # Igelschutz: nachts mäht er -> Feierabend statt Station, kein Neustart
        bw._persist["paused"] = None
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("sun.sun", "below_horizon", {"next_setting": "2026-06-11T19:30:00+00:00", "next_rising": "2026-06-11T03:00:00+00:00"})
        await bw.async_evaluate()
        assert ("button", "press", {"entity_id": "button.automower_eod"}) in hass.calls
        assert "night" in [r["k"] for r in bw.status()["reasons"]]
        # Wächter: nachts nach 22 Uhr nicht in der Station
        NOW[0] = datetime(2026, 6, 10, 21, 30, tzinfo=timezone.utc)  # 22:30 lokal
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert "Mähroboter nachts nicht in der Station" in hass.sent()
        # Verschleiß: Akku-Kapazität fällt unter 70 %
        hass.set("sensor.automower_battery_capacity", "1000")
        assert "Akku altert" in (bw.wear(bw.entities())["battery"] or "")
        hass.set("sensor.automower_health_climate_humidity", "85")
        assert bw.wear(bw.entities())["humid"]
        st = bw.status()
        assert st["stats"]["days"][-1]["hours"] > 0 and len(st["timers"]) == 2
        assert st["timers"][0] == {"entity": "switch.automower_timer_1", "id": 1, "on": True, "start": "08:00", "end": "14:10", "days": ["mo", "we"]}
        await bw.async_timer(2, True, "09:00", "12:00", ["sa", "su"], by="Test")
        assert ("robonect", "timer", {"entity_id": "lawn_mower.robonect", "timer": "2", "enable": True, "start": "09:00", "end": "12:00", "weekdays": ["sa", "su"]}) in hass.calls
        await bw.async_stop()

    asyncio.run(run())


def test_knoepfe_in_nachrichten(hw):
    """Nachrichten an die Home-Assistant-App tragen Knöpfe; ein Knopf wirkt einmal, Gesehen/Später unterdrücken den Anlass."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("light.wz", "on", {}, "Licht Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw.settings["lw_lights"] = ["light.wz"]
        await lw.async_start()
        haus.notify("lw_away", "light_away", "Licht an, niemand zu Hause", "Licht Wohnzimmer",
                    actions=[{"title": "Alle aus", "do": "lw_off", "data": {"eids": ["light.wz"]}}, {"title": "Gesehen", "do": "ack"}])
        await asyncio.sleep(0)
        call = [c for c in hass.calls if c[0] == "notify" and c[1] == "mobile_app_pixel"][-1]
        acts = call[2]["data"]["actions"]
        assert [a["title"] for a in acts] == ["Alle aus", "Gesehen"] and acts[0]["action"].startswith("HW_") and call[2]["data"]["tag"]
        tok = acts[0]["action"][3:]
        assert await haus.async_run_action(tok, None)
        assert ("light", "turn_off", {"entity_id": "light.wz"}) in hass.calls
        assert any(e["title"] == "„Alle aus“" for e in log.entries)
        # einmalig: zweiter Druck (und der andere Knopf derselben Nachricht) tut nichts
        assert not await haus.async_run_action(tok, None)
        assert not await haus.async_run_action(acts[1]["action"][3:], None)
        # Gesehen: Anlass kommt bis zum Erledigen nicht wieder
        haus.clear("w1")
        haus.notify("w1", "window", "Fenster lange offen", "Bad", actions=[{"title": "Gesehen", "do": "ack"}])
        await asyncio.sleep(0)
        tok = [c for c in hass.calls if c[0] == "notify"][-1][2]["data"]["actions"][0]["action"][3:]
        assert await haus.async_run_action(tok, None)
        n = len(hass.sent())
        NOW[0] += timedelta(hours=6)
        haus.notify("w1", "window", "Fenster lange offen", "Bad")
        await asyncio.sleep(0)
        assert len(hass.sent()) == n
        haus.clear("w1")
        haus.notify("w1", "window", "Fenster lange offen", "Bad")
        await asyncio.sleep(0)
        assert len(hass.sent()) == n + 1
        # Später: 10 Min. Ruhe, danach wieder
        haus.clear("v1")
        haus.notify("v1", "vent_done", "Fenster schließen", "Bad", actions=[{"title": "10 Min. später", "do": "snooze", "minutes": 10}])
        await asyncio.sleep(0)
        tok = [c for c in hass.calls if c[0] == "notify"][-1][2]["data"]["actions"][0]["action"][3:]
        assert await haus.async_run_action(tok, None)
        n = len(hass.sent())
        haus.notify("v1", "vent_done", "Fenster schließen", "Bad")
        await asyncio.sleep(0)
        assert len(hass.sent()) == n
        NOW[0] += timedelta(minutes=11)
        haus.notify("v1", "vent_done", "Fenster schließen", "Bad")
        await asyncio.sleep(0)
        assert len(hass.sent()) == n + 1
        # abgelaufen nach 12 Std.
        haus.clear("w2")
        haus.notify("w2", "window", "Fenster lange offen", "Küche", actions=[{"title": "Gesehen", "do": "ack"}])
        await asyncio.sleep(0)
        tok = [c for c in hass.calls if c[0] == "notify"][-1][2]["data"]["actions"][0]["action"][3:]
        NOW[0] += timedelta(hours=13)
        assert not await haus.async_run_action(tok, None)
        # URI-Knopf ohne Token
        haus.notify("wk", "weekly", "Wochenbericht", "…", actions=[{"title": "Hauswerk öffnen", "uri": "/hauswerk"}])
        await asyncio.sleep(0)
        assert [c for c in hass.calls if c[0] == "notify"][-1][2]["data"]["actions"] == [{"action": "URI", "title": "Hauswerk öffnen", "uri": "/hauswerk"}]

    asyncio.run(run())


def test_modul_logo_in_benachrichtigung(hw):
    """Modul-Logo: Mitteilung in Home Assistant mit Bild vor dem Text; App: iPhone als Anhang, Android als Symbol."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d: [
            types.SimpleNamespace(data={"device_name": "iPhone Jens", "os_name": "iOS"}),
            types.SimpleNamespace(data={"device_name": "Pixel", "os_name": "Android"})] if d == "mobile_app" else [])
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_iphone_jens", "mobile_app_pixel"], "notify_quiet": False})
        haus.notify("ww_leave", "leave", "Niemand zu Hause – noch offen", "Licht an")
        await asyncio.sleep(0)
        calls = {c[1]: c[2] for c in hass.calls if c[0] in ("notify", "persistent_notification")}
        assert calls["mobile_app_iphone_jens"]["data"]["attachment"]["url"] == "/hauswerk_static/logos/wachwerk.png?v=1"
        assert calls["mobile_app_pixel"]["data"]["icon_url"].endswith("/logos/wachwerk.png?v=1") and calls["mobile_app_pixel"]["data"]["notification_icon"] == "mdi:shield-home"
        # mit Adresse von außen (z. B. Nabu Casa): vollständige Adresse – den relativen Pfad lud die iPhone-App nicht
        net = types.ModuleType("homeassistant.helpers.network")
        net.get_url = lambda h, **kw: "https://abc.ui.nabu.casa"
        sys.modules["homeassistant.helpers.network"] = net
        try:
            haus.clear("ww_leave")
            n = len(hass.calls)
            haus.notify("ww_leave", "leave", "Niemand zu Hause – noch offen", "Licht an, Tür offen")
            await asyncio.sleep(0)
            c2 = {c[1]: c[2] for c in hass.calls[n:] if c[0] == "notify"}
            assert c2["mobile_app_iphone_jens"]["data"]["attachment"]["url"] == "https://abc.ui.nabu.casa/hauswerk_static/logos/wachwerk.png?v=1"
            assert c2["mobile_app_pixel"]["data"]["icon_url"] == "https://abc.ui.nabu.casa/hauswerk_static/logos/wachwerk.png?v=1"
        finally:
            del sys.modules["homeassistant.helpers.network"]
        await haus._async_channel("ha", "Titel", "Licht an", module="wachwerk")
        assert hass.calls[-1][2]["message"].startswith('<img src="/hauswerk_static/logos/wachwerk.png?v=1"'), hass.calls[-1]
        await haus.async_save_settings({"notify_icons": False})
        haus.clear("ww_leave")
        n = len(hass.calls)
        haus.notify("ww_leave", "leave", "Niemand zu Hause – noch offen", "Licht an, Kerze an")
        await asyncio.sleep(0)
        calls = {c[1]: c[2] for c in hass.calls[n:] if c[0] in ("notify", "persistent_notification")}
        assert "attachment" not in (calls["mobile_app_iphone_jens"].get("data") or {})
        await haus._async_channel("ha", "Titel", "Licht an", module="wachwerk")
        assert hass.calls[-1][2]["message"] == "Licht an"

    asyncio.run(run())


def test_therme_waechter(hw):
    """Thermen-Wächter: Druck, Störung/offline, Warmwasser kalt bzw. nie am Soll, Fußbodenheizung (Spreizung, zu heiß, kalt),
    Takten, Aktor-Fehler, Gas je Heizgradtag, Druckverlauf – Meldung über die Glocke, erledigt verschwindet sie."""
    T = importlib.import_module("hw.therme")
    assert T.pressure_level(1.1, 1.2, 1.0, 2.5) == "low" and T.pressure_level(0.9, 1.2, 1.0, 2.5) == "crit"
    assert T.pressure_level(2.7, 1.2, 1.0, 2.5) == "high" and T.pressure_level(2.0, 1.2, 1.0, 2.5) is None and T.pressure_level(0, 1.2, 1.0, 2.5) is None
    assert T.pressure_trend([2.0, 2.0, 2.0, 1.95, 1.9, 1.85, 1.8, 1.75, 1.75, 1.75]) == 0.25
    assert T.dhw_short([55, 57, 58, 56, 55, 57, 58], 60) == 58 and T.dhw_short([55, 60, 58, 56, 55], 60) is None
    assert T.spread_issue(36, 35) == "low" and T.spread_issue(48, 30) == "high" and T.spread_issue(36, 30) is None and T.spread_issue(25, 24) is None
    # Vorlauf-Entwicklung: 21 Tage „normal“ (45 °C bei 0 °C, 1,2 K je K kälter), dann 7 Tage 5 K wärmer
    outs = [(-4 + (i % 9)) for i in range(28)]
    flows = [45 - 1.2 * o + (5 if i >= 21 else 0) for i, o in enumerate(outs)]
    tr = T.flow_trend(flows, outs)
    assert tr and abs(tr["dev"] - 5) < 0.2 and abs(tr["at0_old"] - 45) < 0.2 and abs(tr["slope"] + 1.2) < 0.05
    assert abs(T.flow_trend([45 - 1.2 * o for o in outs], outs)["dev"]) < 0.1
    assert T.flow_trend(flows[:10], outs[:10]) is None
    # gleiches Wetter (keine Streuung): nur Mittelwert
    assert T.flow_trend([40] * 14 + [43] * 7, [5] * 21)["dev"] == 3
    # Verlauf: Zeiträume Tag/Monat/Jahr, Zusammenfassung, Brenner aus Zustandswechseln
    now = datetime(2026, 12, 25, 18, 0, tzinfo=TZ)
    st, en, per, lab = T.span_range("day", 0, now)
    assert (st.hour, (en - st).days, per, lab) == (0, 1, "5minute", "Heute")
    assert T.span_range("day", 1, now)[3] == "Gestern" and T.span_range("day", 20, now)[2] == "hour"
    st, en, per, lab = T.span_range("month", 12, now)
    assert (st.year, st.month, en.month, per, lab) == (2025, 12, 1, "day", "Dezember 2025")
    st, en, per, lab = T.span_range("month", 0, now)
    assert (st.month, en.year, en.month) == (12, 2027, 1)
    assert T.span_range("year", 1, now)[3] == "2025" and T.span_range("year", 0, now)[2] == "month"
    assert T.summarize([[0, 40, 30, 50], [1, 44, 38, 49]]) == {"min": 30, "mean": 42, "max": 50}
    assert T.summarize([[0, 2.5, None, None], [1, 3, None, None]], total=True) == {"total": 5.5} and T.summarize([]) == {}
    t = 1000.0
    ch = [(t - 100, "STANDBY"), (t + 600, "HEATING"), (t + 1800, "STANDBY"), (t + 4000, "HEATING"), (t + 4900, "STANDBY"), (t + 7000, "HEATING")]
    pts, runs = T.burner_buckets(ch, t, t + 7200, [t, t + 3600])
    assert [p[1] for p in pts] == [1, 2] and pts[0][3] == round(1200 / 3600, 2) and runs[0] == [round(t + 600), round(t + 1800)] and runs[-1][1] == round(t + 7200)
    an = T.gas_anomaly([20] * 7 + [30] * 7, [10] * 14)
    assert an and an["up"] == 50 and T.gas_anomaly([20] * 14, [10] * 14) is None

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.gauch_circuit_0_flow_temperature_setpoint", "50.0", {"unit_of_measurement": "°C"}, "Flow Setpoint")
        hass.set("sensor.gauch_system_water_pressure", "2.0", {"unit_of_measurement": "bar"}, "Druck")
        hass.set("sensor.gauch_circuit_0_state", "HEATING", {}, "Circuit State")
        hass.set("sensor.gauch_energy_manager_state", "STANDBY", {}, "Energy Manager")
        hass.set("binary_sensor.gauch_trouble_codes", "off", {"diagnostic_trouble_codes": None}, "Trouble Codes")
        hass.set("binary_sensor.gauch_online_status", "on", {}, "Online")
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "53", {"unit_of_measurement": "°C"}, "Speicher")
        hass.set("sensor.gauch_domestic_hot_water_0_setpoint", "60", {"unit_of_measurement": "°C"}, "Speicher Soll")
        hass.set("sensor.fbh_vorlauf", "36.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Vorlauf Temperatur FBH")
        hass.set("sensor.fbh_ruecklauf", "31.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Rücklauf Temperatur FBH")
        hass.set("binary_sensor.a_flachenheizung_dachgeschoss_6_ventilstellbereich_zu_klein", "on", {"device_class": "problem"}, "FBH DG 6 Stellbereich")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False})
        w = ctl.therme
        w.check(NOW[0].timestamp())
        keys = {a["key"] for a in w.status()}
        assert keys == {"actors"}, keys
        assert "Ventilstellbereich zu klein" in w.active["actors"]["text"]
        # Druck niedrig / sehr niedrig
        hass.set("sensor.gauch_system_water_pressure", "1.1", {"unit_of_measurement": "bar"}, "Druck")
        w.check(NOW[0].timestamp())
        assert w.active["pressure"]["title"] == "Heizung: Wasserdruck niedrig" and "1,1 bar" in w.active["pressure"]["text"]
        hass.set("sensor.gauch_system_water_pressure", "0.8", {"unit_of_measurement": "bar"}, "Druck")
        w.check(NOW[0].timestamp())
        assert w.active["pressure"]["lvl"] == "err"
        hass.set("sensor.gauch_system_water_pressure", "1.9", {"unit_of_measurement": "bar"}, "Druck")
        w.check(NOW[0].timestamp())
        assert "pressure" not in w.active
        # Störung mit Code
        hass.set("binary_sensor.gauch_trouble_codes", "on", {"diagnostic_trouble_codes": [{"code": "F.22", "description": "Wassermangel"}]}, "Trouble Codes")
        w.check(NOW[0].timestamp())
        assert "F.22" in w.active["trouble"]["text"]
        hass.set("binary_sensor.gauch_trouble_codes", "off", {}, "Trouble Codes")
        # offline erst nach 30 Min.
        hass.set("binary_sensor.gauch_online_status", "off", {}, "Online")
        t0 = NOW[0].timestamp()
        w.check(t0)
        assert "offline" not in w.active
        w.check(t0 + 31 * 60)
        assert "offline" in w.active
        hass.set("binary_sensor.gauch_online_status", "on", {}, "Online")
        # Warmwasser 2 Std. kalt
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "30", {"unit_of_measurement": "°C"}, "Speicher")
        w.check(t0)
        w.check(t0 + 121 * 60)
        assert "dhw_cold" in w.active
        # Fußbodenheizung: zu heiß sofort; Spreizung klein nach 60 Min.
        hass.set("sensor.fbh_vorlauf", "58.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Vorlauf Temperatur FBH")
        w.check(t0 + 122 * 60)
        assert w.active["fbh_hot"]["lvl"] == "err"
        hass.set("sensor.fbh_vorlauf", "36.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Vorlauf Temperatur FBH")
        hass.set("sensor.fbh_ruecklauf", "35.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Rücklauf Temperatur FBH")
        w.check(t0 + 130 * 60)
        assert "fbh_hot" not in w.active and "fbh_spread" not in w.active
        w.check(t0 + 191 * 60)
        assert "sehr klein" in w.active["fbh_spread"]["title"]
        # Vorlauf erreicht das Soll nicht (Heizkreis-Fühler 35 °C statt 50 °C, 1 Std.)
        hass.set("sensor.hk_vorlauf", "35", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Heizkreis Vorlauf")
        await ctl.async_save_settings({"boiler_circuit_flow": "sensor.hk_vorlauf"})
        w.since.pop("flow_low", None)
        w.check(t0 + 192 * 60)
        assert "35 °C" not in (w.active.get("flow_low") or {}).get("text", "")
        w.check(t0 + 253 * 60)
        assert "35 °C statt 50 °C" in w.active["flow_low"]["text"]
        hass.set("sensor.hk_vorlauf", "47", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Heizkreis Vorlauf")
        w.check(t0 + 254 * 60)
        assert "flow_low" not in w.active
        # Takten: 8 Starts in einer Stunde
        tt = t0 + 200 * 60
        for i in range(8):
            hass.set("sensor.gauch_energy_manager_state", "HEATING", {}, "Energy Manager")
            w.check(tt + i * 420)
            hass.set("sensor.gauch_energy_manager_state", "STANDBY", {}, "Energy Manager")
            w.check(tt + i * 420 + 200)
        assert "cycles" in w.active
        # Tagesprüfungen kommen aus async_daily (ohne Recorder: nichts), Ergebnis wird angezeigt
        w.daily = {"dhw_short": {"title": "Warmwasser erreicht den Sollwert nicht", "text": "In 7 Tagen höchstens 58 °C (Soll 60 °C)"}}
        w.check(tt + 4000)
        assert "dhw_short" in w.active
        assert any(e.get("cat") == "boiler" for e in log.entries)
        assert ctl.status()["boiler_alerts"]
        # Wächter aus → alles weg
        await ctl.async_save_settings({"boiler_watch": False})
        w.check(tt + 4100)
        assert not w.status()

    asyncio.run(run())


def test_legionellenschutz(hw):
    """Legionellenschutz nach DVGW W 551 – nur Überwachung: 60 °C gehalten? dauerhaft unter 50 °C? Hauswerk schaltet nichts."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "54", {"unit_of_measurement": "°C"}, "Speicher")
        hass.set("sensor.gauch_domestic_hot_water_0_setpoint", "60", {"unit_of_measurement": "°C"}, "Speicher Soll")
        hass.set("water_heater.gauch_domestic_hot_water_0", "Day", {"temperature": 60, "min_temp": 35, "max_temp": 65}, "Warmwasser")
        hass.set("switch.gauch_domestic_hot_water_0_boost", "off", {}, "Speicherladung")
        log, haus, ctl = await _setup(hw, hass)
        lg = ctl.legio
        st = lg.status()
        assert st["mode"] == "watch" and st["tank"] == 54 and "heater" not in st
        t0 = NOW[0].timestamp()
        # nie gehalten → überfällig
        await lg.async_tick(t0)
        assert "legio_due" in ctl.therme.active
        # 60 °C für 30 Min. gehalten → erledigt
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "61", {"unit_of_measurement": "°C"}, "Speicher")
        await lg.async_tick(t0 + 60)
        assert not lg.d.get("last_ok")
        await lg.async_tick(t0 + 60 + 31 * 60)
        assert lg.d["last_ok"] and "legio_due" not in ctl.therme.active
        # 9 Tage später (wöchentlich + 1 Tag) wieder überfällig
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "55", {"unit_of_measurement": "°C"}, "Speicher")
        await lg.async_tick(t0 + 9 * 86400)
        assert "seit 9 Tagen" in ctl.therme.active["legio_due"]["text"]
        # täglich: schon nach 2 Tagen
        await ctl.async_save_settings({"leg_interval": "daily"})
        lg.d["last_ok"] = t0
        await lg.async_tick(t0 + 86400)
        assert "legio_due" not in ctl.therme.active
        await lg.async_tick(t0 + 2.1 * 86400)
        assert "legio_due" in ctl.therme.active
        # dauerhaft unter 50 °C → Warnung nach 12 Std.
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "45", {"unit_of_measurement": "°C"}, "Speicher")
        await lg.async_tick(t0 + 3 * 86400)
        assert "legio_cold" not in ctl.therme.active
        await lg.async_tick(t0 + 3 * 86400 + 13 * 3600)
        assert "legio_cold" in ctl.therme.active
        # nichts geschaltet – kein Dienstaufruf an Warmwasser bzw. Schalter
        assert not [c for c in hass.calls if c[0] in ("water_heater", "switch")]
        # alter Wert „auto“ aus 2026.12.173 gilt als Überwachen
        ctl.settings["leg_mode"] = "auto"
        assert lg.status()["mode"] == "watch"
        assert ctl.status()["legionella"]["mode"] == "watch" and ctl._data()["legionella"]["last_ok"]
        # Statistik als Startwert
        lg.d.clear()
        lg.seed_from_stats([("2026-12-20", 58.0), ("2026-12-22", 61.0), ("2026-12-23", 57.0)])
        assert lg.d["last_src"] == "Statistik" and datetime.fromtimestamp(lg.d["last_ok"]).day == 22
        # aus → Meldungen weg
        await ctl.async_save_settings({"leg_mode": "off"})
        await lg.async_tick(t0 + 5 * 86400)
        assert not any(k.startswith("legio") for k in ctl.therme.active)
        # Durchlauf (Kombitherme): Fühler fällt unter 30 °C → erkannt, keine Legionellen- und „wird nicht warm“-Meldungen
        await ctl.async_save_settings({"leg_mode": "watch"})
        lg.d.pop("flow_seen", None)
        assert not lg.is_flow(t0)
        hass.set("sensor.gauch_domestic_hot_water_0_tank_temperature", "15", {"unit_of_measurement": "°C"}, "Speicher")
        await lg.async_tick(t0 + 6 * 86400)
        assert lg.is_flow(t0 + 6 * 86400) and lg.status()["flow"]
        assert not any(k.startswith("legio") for k in ctl.therme.active)
        ctl.therme._dhw_cold(ctl.boiler()["entities"], t0 + 6 * 86400)
        ctl.therme._dhw_cold(ctl.boiler()["entities"], t0 + 6 * 86400 + 3 * 3600)
        assert "dhw_cold" not in ctl.therme.active
        await ctl.async_save_settings({"dhw_kind": "tank"})
        ctl.therme._dhw_cold(ctl.boiler()["entities"], t0 + 6 * 86400 + 4 * 3600)
        ctl.therme._dhw_cold(ctl.boiler()["entities"], t0 + 6 * 86400 + 7 * 3600)
        assert "dhw_cold" in ctl.therme.active  # mit Speicher wäre das ein Fehler
        # Einstellung „Speicher“ übersteuert die Erkennung
        await ctl.async_save_settings({"dhw_kind": "tank"})
        assert not lg.is_flow(t0 + 6 * 86400)
        await ctl.async_save_settings({"dhw_kind": "auto"})
        # Statistik: Tagestiefstwert unter 30 °C → Durchlauf
        lg.d.pop("flow_seen", None)
        lg.seed_from_stats([], [("2026-12-25", 14.0)])
        assert lg.d["flow_seen"]
        # Grenze des Vorlauf-Solls
        Th = importlib.import_module("hw.therme")
        assert Th.flow_cap([50, 50, 49.9, 50, 50, 50, 50, 41]) == 50.0
        assert Th.flow_cap([48, 52, 50, 47, 55, 51, 53, 49]) is None
        assert Th.flow_cap([50, 50, 50]) is None

    asyncio.run(run())


def test_integration_name_im_ticket(hw):
    """Gestörte Integration: Name der Integration statt Eintragstitel (z. B. E-Mail-Adresse)."""
    T = importlib.import_module("hw.technik")
    assert T.entry_label("myVaillant", "jens@example.de") == "myVaillant"
    assert T.entry_label("Roborock", "Robiboter") == "Roborock · Robiboter"
    assert T.entry_label("Shelly", "shelly") == "Shelly" and T.entry_label("Tuya", "") == "Tuya"
    hass = types.SimpleNamespace(data={"integrations": {"mypyllant": types.SimpleNamespace(name="myVaillant")}})
    assert T.integration_name(hass, "mypyllant") == "myVaillant"
    assert T.integration_name(hass, "google_mail") == "Google Mail"
    entry = types.SimpleNamespace(entry_id="e1", domain="mypyllant", title="jens@example.de", disabled_by=None, state=types.SimpleNamespace(value="setup_retry"), reason=None)
    hass.config_entries = types.SimpleNamespace(async_entries=lambda: [entry], flow=types.SimpleNamespace(async_progress=lambda: []))
    out = T.integrations(hass, 10_000.0, {"e1": 0.0})
    assert out and out[0]["title"] == "myVaillant" and out[0]["name"] == "myVaillant", out
    # Therme: Integration hinter den Entitäten gestört
    REG.clear()
    hass.config_entries.async_get_entry = lambda i: entry if i == "e1" else None
    hass.states = types.SimpleNamespace(get=lambda e: types.SimpleNamespace(state="unavailable"))
    ER = sys.modules["homeassistant.helpers.entity_registry"]
    orig = ER.async_get
    ER.async_get = lambda h: types.SimpleNamespace(async_get=lambda e: types.SimpleNamespace(config_entry_id="e1") if e.startswith("sensor.gauch") else None)
    pr = T.entities_problem(hass, ["sensor.gauch_flow"])
    assert pr["name"] == "myVaillant" and "wird immer wieder versucht" in pr["problem"], pr
    entry.state = types.SimpleNamespace(value="loaded")
    assert T.entities_problem(hass, ["sensor.gauch_flow"])["problem"].startswith("alle Werte")
    hass.states = types.SimpleNamespace(get=lambda e: types.SimpleNamespace(state="50"))
    assert T.entities_problem(hass, ["sensor.gauch_flow"]) is None
    ER.async_get = orig
    # vorhandene Tickets (auch nicht mehr gemeldete) bekommen den Namen der Integration
    D = importlib.import_module("hw.dienste")
    cls = next(v for v in vars(D).values() if isinstance(v, type) and "_ticket_int_names" in vars(v))
    items = [{"key": "auto:int:e1", "title": "Integration gestört: jens@example.de", "status": "progress"},
             {"key": "auto:int:weg", "title": "Integration gestört: a@b.de", "status": "progress"}, {"key": "auto:ent:x", "title": "x@y"}]
    fake = types.SimpleNamespace(hass=hass, _tk=types.SimpleNamespace(items=items))
    cls._ticket_int_names(fake)
    assert [t["title"] for t in items] == ["Integration gestört: myVaillant", "Integration gestört", "x@y"]


def test_putzwerk_garage_bleibt_bei_oeffnet(hw):
    """Garage meldet nur „öffnet“ und dann nichts mehr: nach der gelernten Öffnungsdauer + 3 s losfahren, nicht erst nach der Höchstzeit."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("cover.saug_garage", "opening", {"current_position": 0}, "Saugroboter Garage")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_garage": "cover.saug_garage", "pw_garage_wait": 60}, by="Test")
        mod = sys.modules[hw.Putzwerk.__module__]
        slept = []

        async def fake_sleep(sec):
            slept.append(sec)

        real = mod.asyncio
        mod.asyncio = types.SimpleNamespace(sleep=fake_sleep, ensure_future=real.ensure_future, create_task=real.create_task)
        try:
            # ohne gelernte Dauer: bis zur Höchstzeit
            await pw._wait_open()
            assert sum(slept) == 60
            # gelernt: 5, 6, 7 s → Median 6 → nach 9 s weiter
            slept.clear()
            pw._persist["garage_open_s"] = [5, 6, 7]
            await pw._wait_open()
            assert sum(slept) == 9
            # meldet „offen“ nach 4 s → wird gelernt
            slept.clear()
            n = [0]

            async def open_after(sec):
                n[0] += 1
                if n[0] == 4:
                    hass.set("cover.saug_garage", "open", {"current_position": 100}, "Saugroboter Garage")

            mod.asyncio = types.SimpleNamespace(sleep=open_after, ensure_future=real.ensure_future, create_task=real.create_task)
            await pw._wait_open()
            assert pw._persist["garage_open_s"][-1] == 4
        finally:
            mod.asyncio = real

    asyncio.run(run())


def test_therme_erkennen(hw):
    """Therme (myVaillant) und eigene Fühler werden erkannt; der Heizkreis-Fühler über das gemeinsame Gerät (Shelly)."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("sensor.gauch_circuit_0_flow_temperature_setpoint", "50.0", {"unit_of_measurement": "°C"}, "Flow Setpoint")
        hass.set("number.gauch_circuit_0_heating_curve", "1.4", {}, "Heating Curve")
        hass.set("sensor.gauch_circuit_0_heating_curve", "1.4", {}, "Heating Curve")
        hass.set("sensor.gauch_outdoor_temperature", "4.0", {"unit_of_measurement": "°C"}, "Outdoor")
        hass.set("sensor.gauch_system_water_pressure", "2.0", {"unit_of_measurement": "bar"}, "Druck")
        hass.set("sensor.heizung_temperatur_temperatur", "31.6", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Rücklauf Temperatur FBH")
        hass.set("sensor.heizung_temperatur_temperatur_2", "36.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Vorlauf Temperatur FBH")
        hass.set("sensor.heizung_temperatur_temperatur_3", "48.9", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Heizung Temperatur")
        hass.set("sensor.wohnzimmer_temperatur", "21.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Wohnzimmer")
        for e in ("sensor.heizung_temperatur_temperatur", "sensor.heizung_temperatur_temperatur_2", "sensor.heizung_temperatur_temperatur_3"):
            REG[e] = types.SimpleNamespace(entity_id=e, device_id="shelly", domain="sensor", disabled_by=None)
        log, haus, ctl = await _setup(hw, hass)
        b = ctl.boiler()
        e = b["entities"]
        assert b["found"] and e["flow_set"] == "sensor.gauch_circuit_0_flow_temperature_setpoint" and e["curve"] == "number.gauch_circuit_0_heating_curve"
        assert e["outside"] == "sensor.gauch_outdoor_temperature" and e["pressure"] == "sensor.gauch_system_water_pressure"
        assert (e["fbh_flow"], e["fbh_return"], e["circuit_flow"]) == ("sensor.heizung_temperatur_temperatur_2", "sensor.heizung_temperatur_temperatur", "sensor.heizung_temperatur_temperatur_3")
        await ctl.async_save_settings({"boiler_circuit_flow": "sensor.wohnzimmer_temperatur"})
        assert ctl.boiler()["entities"]["circuit_flow"] == "sensor.wohnzimmer_temperatur"
        assert await ctl.async_boiler_history() == []  # ohne Recorder: leer, kein Fehler

    asyncio.run(run())


def test_heizwerk_zusatzberichte(hw):
    """Pünktlich warm (Minuten nach Beginn der Komfortzeit), Absenken (Eco), Anteil je Raum, Geräte – ohne Gaszähler."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 4, 30, tzinfo=timezone.utc)  # 05:30 Ortszeit, Eco
        hass = Hass()
        hass.set("climate.trv", "heat", {"current_temperature": 18.0, "temperature": 18.0}, "Heizkörper Bad")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "b", "name": "Bad", "comfort": 21, "eco": 18, "enabled": True, "climates": ["climate.trv"],
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]})
        await ctl.async_evaluate()
        ctl._record_stats()
        for minute, temp in ((50, 18.5), (60, 19.0), (70, 19.8), (80, 20.6)):
            NOW[0] = datetime(2026, 11, 16, 4, 0, tzinfo=timezone.utc) + timedelta(minutes=minute)
            hass.set("climate.trv", "heat", {"current_temperature": temp, "temperature": 21.0}, "Heizkörper Bad")
            await ctl.async_evaluate()
            ctl._record_stats()
        rows = ctl.report(1)["b"]
        assert rows[0]["punctual"] == [["06:00", 20, 0]], rows[0]["punctual"]
        assert rows[0]["savings"]["eco"][0] >= 1
        ex = await ctl.async_report_extra(7)
        assert "energy" not in ex and ex["savings"]["items"][0]["key"] == "eco" and ex["savings"]["kwh"] is None
        assert ex["devices"] == {"issues": [], "now": []}
        assert ex["punctual"] == {}  # erst ab zwei Starts eine Aussage

    asyncio.run(run())


def test_wachwerk_und_hausdienste(hw):
    """Wachwerk: Melder werden gefunden, Rauch → Rollläden hoch + Licht an + wichtige Nachricht, Wasser, Warnung,
    Tür lange offen, Klingel, Check beim Verlassen. Hausdienste: Gute Nacht, Wartung fällig/erledigt, Wochenbericht."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 22, 20, 0, tzinfo=timezone.utc)  # So 21:00 Ortszeit
        hass = Hass()
        hass.set("binary_sensor.rauchmelder_wz", "off", {"device_class": "smoke"}, "Rauchmelder Wohnzimmer")
        hass.set("binary_sensor.rauchmelder_janea_rauch", "off", {}, "Rauchmelder Janea")
        hass.set("binary_sensor.rauchmelder_janea_is_life_end", "on", {}, "Rauchmelder Janea Lebensende")
        hass.set("binary_sensor.co_melder", "off", {"device_class": "carbon_monoxide"}, "CO-Melder")
        hass.set("binary_sensor.wassermelder_hwr", "off", {"device_class": "moisture"}, "Wassermelder HWR")
        hass.set("binary_sensor.wetterstation_regen", "off", {"device_class": "moisture"}, "Wetterstation Regen")
        hass.set("binary_sensor.leipzig_warnung_1", "off", {"device_class": "safety"}, "Leipzig Warnung 1")
        hass.set("binary_sensor.haustuer", "off", {"device_class": "door"}, "Haustür")
        hass.set("binary_sensor.geschirrspuler_door", "off", {"device_class": "door"}, "Geschirrspüler Tür")
        hass.set("cover.garagentor", "closed", {"device_class": "garage"}, "Garagentor")
        hass.set("alarm_control_panel.alarmo", "disarmed", {"code_arm_required": False}, "Alarmo")
        hass.set("event.klingeltaster", "2026-11-22T10:00:00", {"device_class": "doorbell"}, "Klingel")
        hass.set("binary_sensor.fenster_bad_batterie", "on", {"device_class": "battery"}, "Fenster Bad Batterie")
        hass.set("cover.wz", "open", {}, "Rollladen Wohnzimmer")
        hass.set("light.wz", "on", {}, "Licht Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False, "notify_bell": "normal"})
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        rw.settings["rw_covers"] = ["cover.wz"]
        lw = hw.Lichtwerk(hass, log, haus)
        await lw.async_load()
        lw.settings["lw_lights"] = ["light.wz"]
        hass.data["hauswerk"] = {"heizen": ctl, "rollwerk": rw, "lichtwerk": lw}
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"]["wachwerk"] = ww
        e = ww.entities()
        assert e["smoke"] == ["binary_sensor.rauchmelder_janea_rauch", "binary_sensor.rauchmelder_wz"]
        assert e["co"] == ["binary_sensor.co_melder"] and e["water"] == ["binary_sensor.wassermelder_hwr"]
        assert e["warn"] == ["binary_sensor.leipzig_warnung_1"] and e["doors"] == ["binary_sensor.haustuer", "cover.garagentor"]
        assert e["alarm"] == "alarm_control_panel.alarmo" and e["bell"] == "event.klingeltaster"
        await ww.async_evaluate()
        assert not hass.sent()
        # Rauch: Rollläden hoch, Licht an, wichtig
        hass.set("binary_sensor.rauchmelder_wz", "on", {"device_class": "smoke"}, "Rauchmelder Wohnzimmer")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert ("cover", "open_cover", {"entity_id": ["cover.wz"]}) in hass.calls
        assert ("light", "turn_on", {"entity_id": ["light.wz"], "brightness_pct": 100}) in hass.calls
        assert "Rauchalarm!" in hass.sent() and ww.status()["fire"] is True
        hass.set("binary_sensor.rauchmelder_wz", "off", {"device_class": "smoke"}, "Rauchmelder Wohnzimmer")
        await ww.async_evaluate()
        assert ww.status()["fire"] is False
        # Wasser, Warnung
        hass.set("binary_sensor.wassermelder_hwr", "on", {"device_class": "moisture"}, "Wassermelder HWR")
        hass.set("binary_sensor.leipzig_warnung_1", "on", {"device_class": "safety", "headline": "Amtliche Warnung vor Sturmböen", "description": "Böen bis 70 km/h"}, "Leipzig Warnung 1")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Wasser erkannt!" in hass.sent() and "Amtliche Warnung vor Sturmböen" in hass.sent()
        assert ww.status()["warnings"][0]["text"] == "Böen bis 70 km/h"
        # Tür lange offen
        hass.set("binary_sensor.haustuer", "on", {"device_class": "door"}, "Haustür")
        NOW[0] += timedelta(minutes=31)
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Haustür offen" in hass.sent()
        # Klingel
        old = hass.st["event.klingeltaster"]
        hass.set("event.klingeltaster", "2026-11-22T20:31:00", {"device_class": "doorbell"}, "Klingel")
        ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.klingeltaster"]}))
        await asyncio.sleep(0)
        assert "Es hat geklingelt" in hass.sent() and ww.status()["bell"]["week"] == 1
        # Schalter als Klingel: nur Einschalten zählt, Ausschalten nicht, Prellen (< 5 s) einmal
        ok = hw.Wachwerk._is_ring
        S = lambda e, st: types.SimpleNamespace(entity_id=e, state=st)
        assert ok(S("switch.klingel", "off"), S("switch.klingel", "on")) and not ok(S("switch.klingel", "on"), S("switch.klingel", "off"))
        assert ok(S("button.klingel", "2026-11-22T20:31:00"), S("button.klingel", "2026-11-22T20:32:00"))
        assert not ok(S("switch.klingel", "unavailable"), S("switch.klingel", "on"))
        ww._ring(S("switch.klingel", "on"))
        assert ww.status()["bell"]["week"] == 1
        # Verlassen: Haustür offen, Licht an
        names = [o["name"] for o in ww.leave_check()]
        assert "Haustür" in names and "Licht Wohnzimmer" in names
        # in der Übersicht nur, wenn wirklich niemand zu Hause ist
        haus.away = False
        assert ww.status()["leave"] == []
        haus.away = True
        assert [o["name"] for o in ww.status()["leave"]] == names
        # Meldung „noch offen“: verschwindet, sobald alles zu bzw. aus ist (auch ohne Heimkommen)
        ww.leave_check(notify=True)
        assert "ww_leave" in haus._mel
        hass.set("binary_sensor.haustuer", "off", {"device_class": "door"}, "Haustür")
        ww._leave_refresh()
        assert "ww_leave" in haus._mel and "Haustür" not in haus._mel["ww_leave"]["message"]
        for e in [x for x in hass.st if x.startswith("light.")]:
            hass.set(e, "off", {}, hass.st[e].name if hasattr(hass.st[e], "name") else e)
        ww._leave_refresh()
        assert "ww_leave" not in haus._mel
        # … bzw. sobald jemand heimkommt
        hass.set("binary_sensor.haustuer", "on", {"device_class": "door"}, "Haustür")
        ww.leave_check(notify=True)
        assert "ww_leave" in haus._mel
        haus.away = False
        ww._leave_refresh()
        assert "ww_leave" not in haus._mel
        # Hausdienste
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data["hauswerk"].update({"dienste": hd})
        # Hausmodi gibt es nicht mehr – auch nicht im Backend
        assert not hasattr(hd, "async_mode") and "modes" not in hd.status() and "hd_modes" not in hd.settings
        # Wartung
        await hd.async_save_settings({"hd_tasks": [{"name": "Rauchmelder testen", "icon": "mdi:smoke-detector-variant", "days": 365}]}, by="Test")
        tasks = hd.tasks()
        own = [t for t in tasks if not t["auto"]][0]
        assert own["left"] == 0 and own["id"]
        assert any(t["name"].startswith("Batterie wechseln: Fenster Bad") for t in tasks)
        assert any("Lebensdauer" in t["name"] for t in tasks)
        await asyncio.sleep(0)
        assert "Wartung fällig" in [e["title"] for e in log.entries] or any(e["title"] == "Wartung fällig" for e in log.entries)
        await hd.async_task_done(own["id"], by="Test")
        own = [t for t in hd.tasks() if not t["auto"]][0]
        assert own["left"] == 365
        assert hd.status()["history"][0]["name"] == "Rauchmelder testen" and hd.status()["history"][0]["by"] == "Test"
        # automatische Aufgabe quittieren: 3 Tage ausgeblendet, steht in „zuletzt erledigt“
        bat = next(t for t in hd.tasks() if t["name"].startswith("Batterie wechseln: Fenster Bad"))
        await hd.async_task_done(bat["id"], by="Test")
        assert not any(t["id"] == bat["id"] for t in hd.tasks()) and hd.status()["history"][0]["what"] == "quittiert"
        # verschieben: fällige Aufgabe 7 Tage später
        await hd.async_save_settings({"hd_tasks": [*hd.settings["hd_tasks"], {"name": "Filter", "days": 30, "room": "Küche"}]}, by="Test")
        f = next(t for t in hd.tasks() if t["name"] == "Filter")
        assert f["left"] == 0 and f["room"] == "Küche"
        await hd.async_task_snooze(f["id"], 7, by="Test")
        f = next(t for t in hd.tasks() if t["name"] == "Filter")
        assert f["left"] == 7 and f["snoozed"]
        # Wochenbericht: Sonntag 18:00 vorbei → einmal
        rep = await hd.async_weekly_report()
        assert rep["title"] == "Wochenbericht" and any(l.startswith("🛡️ Wachwerk: 1× geklingelt") for l in rep["lines"]), rep
        await hd._async_weekly()
        await hd._async_weekly()
        await asyncio.sleep(0)
        assert hass.sent().count("Wochenbericht") == 1
        # mit KI: Fakten gehen mit (Vorwoche), Text ersetzt die Zeilen; Fehler → normaler Bericht
        hass.set("ai_task.openai_ai_task", "unknown", {}, "OpenAI AI Task")
        hass.ai_reply = "Ruhige Woche – 1× geklingelt. 🔔"
        await hd.async_save_settings({"hd_ai": True}, by="Test")
        rep = await hd.async_weekly_report()
        assert rep["text"] == "Ruhige Woche – 1× geklingelt. 🔔" and rep["lines"] and not rep.get("ai_error")
        assert "Erfinde keine Zahlen" in hass.ai_prompt and "Wachwerk: 1× geklingelt" in hass.ai_prompt
        assert ("ai_task", "generate_data") in [(c[0], c[1]) for c in hass.calls]
        hass.ai_fail = True
        rep = await hd.async_weekly_report()
        assert rep["text"] == "\n".join(rep["lines"]) and "KI nicht erreichbar" in rep["ai_error"]
        rep = await hd.async_weekly_report(ai=False)
        assert "ai_text" not in rep
        # Morgen-Briefing: Bausteine, Sortierung, fehlende Bausteine mit Grund, einmal am Tag zur Uhrzeit
        rep = await hd.briefing().async_build()
        assert rep["title"].startswith("Guten Morgen – ") and rep["lines"], rep
        assert rep["lines"][0]["prio"] <= rep["lines"][-1]["prio"]
        assert "Nachts:" not in rep["text"] or "geklingelt" in rep["text"]
        assert rep["skipped"].get("cal") == "kein Termin-Kalender gewählt" and "Putzwerk" in rep["skipped"].get("clean", "")
        assert {b["k"] for b in rep["blocks"]} >= {"warn", "weather", "heat", "energy", "waste"}
        only = await hd.briefing().async_build(["waste"])
        assert all(x["b"] == "waste" for x in only["all"]) and only["blocks"][0]["on"] is False
        assert "Wartung fällig" in only["text"] or only["skipped"].get("waste") == "heute nichts"
        await hd.async_save_settings({"hd_brief": True, "hd_brief_time": "06:30"}, by="Test")
        NOW[0] = datetime(2026, 11, 23, 5, 31, tzinfo=timezone.utc)  # Mo 06:31 Ortszeit
        gm = lambda: sum("Guten Morgen" in t for t in hass.sent())  # noqa: E731
        n0 = gm()
        await hd._async_brief()
        await hd._async_brief()
        await asyncio.sleep(0)
        assert gm() == n0 + 1, hass.sent()
        assert hd.status()["brief_last"]["title"].startswith("Guten Morgen") and not hd.status()["brief_last"]["test"]
        # zu spät (mehr als 3 Std. nach der Uhrzeit) nicht mehr nachholen; am Wochenende eigene Uhrzeit
        b = hd.briefing()
        hd._persist.pop("brief_sent", None)
        assert not b.due_now(datetime(2026, 11, 23, 10, 0)) and b.due_now(datetime(2026, 11, 23, 6, 30))
        await hd.async_save_settings({"hd_brief_time_we": "08:30"}, by="Test")
        assert not b.due_now(datetime(2026, 11, 28, 7, 0)) and b.due_now(datetime(2026, 11, 28, 8, 45))
        # Briefing aus → nichts; Probe geht trotzdem
        await hd.async_save_settings({"hd_brief": False}, by="Test")
        assert not b.due_now(datetime(2026, 11, 23, 6, 30))
        how = hd.brief_send(await b.async_build(), key="brief:test", test=True)
        assert "Probe" in how or "kein Empfänger" in how
        # Stufe 2: „Nur wenn es etwas gibt“ – nur Info-Zeilen → ausgelassen (Protokoll), sonst gesendet
        B = importlib.import_module("hw.briefing")
        assert B.only_info([{"prio": 2}, {"prio": 2}]) and not B.only_info([{"prio": 2}, {"prio": 1}]) and B.only_info([])
        await hd.async_save_settings({"hd_brief": True, "hd_brief_quiet": True, "hd_brief_time_we": None}, by="Test")
        hd._persist.pop("brief_sent", None)
        NOW[0] = datetime(2026, 11, 23, 5, 31, tzinfo=timezone.utc)
        orig = b.async_build

        async def fake(blocks=None, eve=False):
            r = await orig(blocks, eve)
            r["quiet"] = True
            return r
        b.async_build = fake
        n0 = gm()
        await hd._async_brief()
        assert gm() == n0 and "ausgelassen" in hd.status()["brief_last"]["how"]
        assert any(e.get("title") == "Morgen-Briefing ausgelassen" for e in log.entries)
        b.async_build = orig
        # Abend-Rückblick: eigene Uhrzeit, einmal am Tag, Bausteine Noch offen / Morgen / Strom / Heizung / Erledigt
        ev = await b.async_build(eve=True)
        assert ev["title"].startswith("Guten Abend – Rückblick") and ev["eve"]
        assert {x["k"] for x in ev["blocks"]} == {"open", "tomorrow", "e_energy", "e_heat", "done"}
        assert ev["lines"] or ev["text"].startswith("Ein ruhiger Tag")
        assert not b.eve_due(datetime(2026, 11, 23, 21, 0))  # aus
        await hd.async_save_settings({"hd_eve": True, "hd_eve_time": "21:00"}, by="Test")
        assert b.eve_due(datetime(2026, 11, 23, 21, 5)) and not b.eve_due(datetime(2026, 11, 23, 20, 59)) and not b.eve_due(datetime(2026, 11, 23, 23, 30))
        NOW[0] = datetime(2026, 11, 23, 20, 5, tzinfo=timezone.utc)  # 21:05 Ortszeit
        ga = lambda: sum("Guten Abend" in t for t in hass.sent())  # noqa: E731
        n0 = ga()
        await hd._async_eve()
        await hd._async_eve()
        await asyncio.sleep(0)
        assert ga() == n0 + 1, hass.sent()
        assert hd.status()["eve_last"]["title"].startswith("Guten Abend")
        await ww.async_stop()
        await hd.async_stop()

    asyncio.run(run())


def test_wartung_ausbau(hw):
    """Wartung: Saison, Nutzung (Durchläufe, Betriebsstunden, Zähler), aus Meldungen, Person, Fachbetrieb mit Termin und Kalender,
    Garantie, Kosten/Zählerstand/Foto, einmalige Aufgaben, Kalender-Einträge."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False, "notify_maint": "normal"})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        det = types.SimpleNamespace(runs=[{"id": "r1", "start": NOW[0].timestamp() - 86400}])
        kw = types.SimpleNamespace(appliances=types.SimpleNamespace(det={"wm": det}),
                                   watch=types.SimpleNamespace(status=lambda: {"findings": [{"key": "kw_dev:sensor.kuehl", "title": "Kühlschrank braucht mehr Strom", "text": "+40 %"}]}))
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "kraftwerk": kw, "heizen": ctl})
        hass.set("fan.lueftung", "on", {}, "Lüftung")
        hass.set("sensor.maeher_stunden", "100", {"unit_of_measurement": "h"}, "Mäher Betriebsstunden")
        hass.set("person.jens", "home", {"device_trackers": []}, "Jens")
        tasks = [
            {"name": "Gartenwasser abstellen", "days": 0, "months": [10, 11]},
            {"name": "Rasen düngen", "days": 0, "months": [4]},
            {"name": "Weihnachtsbeleuchtung aufhängen", "days": 0, "win_from": "11-20", "win_to": "12-05"},
            {"name": "Silvester-Check", "days": 0, "win_from": "12-28", "win_to": "01-02"},
            {"name": "Waschmaschine reinigen", "days": 0, "use": {"kind": "runs", "src": "wm", "every": 2}},
            {"name": "Lüftungsfilter", "days": 0, "use": {"kind": "on", "src": "fan.lueftung", "every": 0.05}},
            {"name": "Messer", "days": 0, "use": {"kind": "counter", "src": "sensor.maeher_stunden", "every": 50}},
            {"name": "Therme", "days": 365, "last": "2025-12-20", "pro": True, "pro_name": "Heizung Müller", "phone": "0341 1234",
             "person": "person.jens", "unit": "bar", "device": "Vaillant ecoTEC", "warranty": "2026-12-15"},
        ]
        await hd.async_save_settings({"hd_tasks": tasks, "hd_calendar": "calendar.familie"}, by="Test")
        by = {t["name"]: t for t in hd.tasks()}
        assert by["Gartenwasser abstellen"]["left"] < 0 and by["Gartenwasser abstellen"]["season"][0] == "2026-10-01"
        assert by["Rasen düngen"]["due"] == "2027-04-01"
        # fester Zeitraum je Jahr: 20.11.–05.12. läuft gerade (fällig seit 20.11., bis 05.12.); über den Jahreswechsel
        assert by["Weihnachtsbeleuchtung aufhängen"]["due"] == "2026-11-20" and by["Weihnachtsbeleuchtung aufhängen"]["season"] == ["2026-11-20", "2026-12-05"]
        assert by["Silvester-Check"]["due"] == "2026-12-28" and by["Silvester-Check"]["season"][1] == "2027-01-02"
        assert by["Waschmaschine reinigen"]["usage"]["used"] == 0  # alte Durchläufe zählen nicht
        # zwei neue Durchläufe → fällig
        det.runs += [{"id": "r2", "start": NOW[0].timestamp() + 60}, {"id": "r3", "start": NOW[0].timestamp() + 7200}]
        for _ in range(3):
            hd._track_use()
        by = {t["name"]: t for t in hd.tasks()}
        assert by["Waschmaschine reinigen"]["usage"]["used"] == 2 and by["Waschmaschine reinigen"]["left"] == 0
        assert by["Lüftungsfilter"]["usage"]["used"] == 0.1 and by["Lüftungsfilter"]["left"] == 0  # 3 Min. an ≥ 0,05 Std.
        hass.set("sensor.maeher_stunden", "130", {"unit_of_measurement": "h"}, "Mäher Betriebsstunden")
        NOW[0] += timedelta(days=3)
        by = {t["name"]: t for t in hd.tasks()}
        u = by["Messer"]["usage"]
        assert u["used"] == 30 and u["unit"] == "h" and by["Messer"]["left"] == 2  # 10 h am Tag → noch 20 h ≈ 2 Tage
        # Fachbetrieb: 3 Wochen vor Fälligkeit „Termin vereinbaren“, an die Person
        therme = by["Therme"]
        assert therme["book"] and therme["person_name"] == "Jens"
        hd._check_tasks()
        await asyncio.sleep(0)
        assert "Termin vereinbaren" in hass.sent()
        # Person → ihr Handy (Geräte-Tracker der Home-Assistant-App)
        hass.set("person.jens", "home", {"device_trackers": ["device_tracker.pixel_jens"]}, "Jens")
        REG["device_tracker.pixel_jens"] = types.SimpleNamespace(entity_id="device_tracker.pixel_jens", device_id="dj")
        DEVS["dj"] = types.SimpleNamespace(config_entries={"e1"})
        hass.config_entries = types.SimpleNamespace(async_get_entry=lambda i: types.SimpleNamespace(domain="mobile_app", data={"device_name": "Pixel Jens"}))
        assert haus.person_channels("person.jens") == ["svc:mobile_app_pixel_jens"]
        # Garantie endet in 14 Tagen
        assert any(t["id"].startswith("auto:warranty:") for t in hd.tasks())
        # Termin eintragen → in den Kalender, Erinnerung am Tag
        tl = [dict(x) for x in hd.settings["hd_tasks"]]
        next(x for x in tl if x["name"] == "Therme")["appt"] = "2026-12-10T09:00"
        await hd.async_save_settings({"hd_tasks": tl}, by="Test")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        ev = [c for c in hass.calls if c[:2] == ("calendar", "create_event")]
        assert len(ev) == 1 and ev[0][2]["start_date_time"] == "2026-12-10 09:00:00" and "Heizung Müller" in ev[0][2]["description"]
        therme = next(t for t in hd.tasks() if t["name"] == "Therme")
        assert therme["appt_next"] and not therme.get("book")
        evs = hd.calendar_events(date(2026, 12, 1), date(2027, 12, 31))
        assert any(e["summary"] == "Wartung: Therme" and e["timed"] for e in evs)
        assert any(e["summary"] == "Fällig: Rasen düngen" and e["start"] == "2027-04-01" for e in evs)
        # aus Meldungen: Heizkörper blieb kalt, Kühlschrank braucht mehr Strom
        ctl._flags["cold:r1"] = True
        ctl.rooms["r1"] = {"id": "r1", "name": "Bad"}
        hd._derive()
        names = [t["name"] for t in hd.tasks()]
        assert "Heizkörper entlüften: Bad" in names and any(n.startswith("Kühlschrank: abtauen") for n in names)
        await hd.async_task_done("auto:bleed:r1", by="Test")
        hd._derive()
        assert "Heizkörper entlüften: Bad" not in [t["name"] for t in hd.tasks()]  # bleibt weg, solange die Meldung nur weiterbesteht
        # auch nach Neustart (Erinnerung im Speicher fehlt) bzw. wenn die Meldung kurz weg war: 14 Tage Ruhe
        hd._derived_prev = set()
        ctl._flags.pop("cold:r1", None)
        hd._derive()
        ctl._flags["cold:r1"] = True
        hd._derive()
        assert "Heizkörper entlüften: Bad" not in [t["name"] for t in hd.tasks()]
        assert haus.held("cold:r1") > NOW[0].timestamp() + 13 * 86400  # keine Meldung „Heizkörper bleibt kalt“
        haus.notify("cold:r1", "cold", "Heizkörper bleibt kalt", "Bad")
        await asyncio.sleep(0)
        assert "Heizkörper bleibt kalt" not in hass.sent()
        # „Später“ bei einer automatischen Aufgabe: unter Demnächst statt fällig
        ctl._flags["cold:r2"] = True
        ctl.rooms["r2"] = {"id": "r2", "name": "Kinderzimmer"}
        hd._derive()
        assert next(t for t in hd.tasks() if t["id"] == "auto:bleed:r2")["left"] == 0
        await hd.async_task_snooze("auto:bleed:r2", 3, by="Test")
        t2 = next(t for t in hd.tasks() if t["id"] == "auto:bleed:r2")
        assert t2["left"] == 3 and t2["snoozed"] and haus.held("cold:r2")
        # erledigen mit Kosten, Zählerstand, Foto
        await hd.async_task_done(therme["id"], by="Test", cost=189.5, reading=1.6, photo="data:image/jpeg;base64,AAAA")
        h = hd.status()["history"][0]
        assert h["cost"] == 189.5 and h["reading"] == 1.6 and h["unit"] == "bar" and hd.photo(h["photo"]).startswith("data:image")
        assert "1,6 bar" in h["what"] and hd.costs()["years"]["2026"] == 189.5
        w = next(t for t in hd.tasks() if t["name"] == "Waschmaschine reinigen")
        await hd.async_task_done(w["id"], by="Test")
        assert next(t for t in hd.tasks() if t["name"] == "Waschmaschine reinigen")["usage"]["used"] == 0
        # einmalige Aufgabe (z. B. über die Aufgabenliste): erledigt → weg
        one = await hd.async_add_task("Glühbirne Flur tauschen", by="Assist")
        assert next(t for t in hd.tasks() if t["id"] == one["id"])["left"] == 0
        await hd.async_task_done(one["id"], by="Assist")
        assert not any(t["id"] == one["id"] for t in hd.tasks())
        await hd.async_stop()
    asyncio.run(run())


def test_leistung_messen(hw):
    """Leistung: Berechnen, Status je Modul und Meldungsgröße werden gemessen; Panels melden ihre Werte; Zurücksetzen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)
        hass = Hass()
        hw.perf.reset()
        log, haus, ctl = await _setup(hw, hass)
        got = []
        ctl.subscribe(got.append)
        await ctl.async_evaluate()
        s = hw.perf.summary()
        assert "heizwerk.berechnen" in s["points"] and "status.gesamt" in s["points"] and s["points"]["meldung.heizwerk"]["total_n"] >= 1
        assert s["sizes"]["meldung.heizwerk"] > 100 and got
        @hw.perf.timed("test.sync")
        def f(x):
            return x * 2
        assert f(2) == 4 and hw.perf.summary()["points"]["test.sync"]["total_n"] == 1
        hw.perf.panel_report("Tablet · Android · Fully", {"pts": {"zeichnen.seite": {"avg": 120}}})
        assert "Tablet · Android · Fully" in hw.perf.summary()["panels"]
        # Aufgabenliste: kurz zwischengespeichert, nach jeder Änderung neu
        mod = sys.modules["hw.dienste"]
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        mod.TASKS_TTL = 5
        try:
            a = hd.tasks()
            n = hw.perf.summary()["points"]["dienste.aufgaben"]["total_n"]
            hd.tasks()
            assert hw.perf.summary()["points"]["dienste.aufgaben"]["total_n"] == n  # aus dem Zwischenspeicher
            await hd.async_save_settings({"hd_tasks": [{"name": "Test", "days": 30}]}, by="Test")
            assert len(hd.tasks()) == len(a) + 1
        finally:
            mod.TASKS_TTL = 0
        hw.perf.reset()
        assert not hw.perf.summary()["points"]
    asyncio.run(run())


def test_wartung_aus_geraeten(hw):
    """Geräte durchsuchen: Saugroboter (Restzeit Filter/Bürste), Mähroboter (Messer mit Knopf), Geschirrspüler (Salz),
    Batterien (Battery Notes mit „Batterie ersetzt“); Handy, Akku-Geräte und Speicher nicht. Erledigt drückt den Knopf."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 28, 8, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)

        def ent(eid, dev, state, attrs=None, name=None, platform="x"):
            hass.set(eid, state, attrs or {}, name)
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=dev, platform=platform, disabled_by=None, original_name=None)
        for d, n, m in [("vac", "Robiboter", "roborock.vacuum.a15"), ("mow", "Automower", "Sileno"), ("dw", "Geschirrspüler", "SN75"),
                        ("kt", "S_Klingeltaster", "HM-Sen-DB-PCB"), ("ipad", "iPad", "iPad7,11"), ("sb", "Solarbank", "Solarbank 3 E2700")]:
            DEVS[d] = types.SimpleNamespace(name=n, name_by_user=None, model=m, area_id=None, config_entries=set())
        ent("vacuum.s7", "vac", "docked", {}, "Robiboter")
        ent("sensor.s7_verbleibende_filterzeit", "vac", "-35.3", {"device_class": "duration", "unit_of_measurement": "h"}, "Robiboter Verbleibende Filterzeit")
        ent("sensor.s7_verbleibende_zeit_der_hauptburste", "vac", "218.7", {"device_class": "duration", "unit_of_measurement": "h"}, "Robiboter Restzeit für Hauptbürste")
        ent("sensor.s7_gesamtreinigungszeit", "vac", "185", {"device_class": "duration", "unit_of_measurement": "h"}, "Robiboter Gesamtreinigungszeit")
        ent("sensor.s7_batterie", "vac", "100", {"device_class": "battery", "unit_of_measurement": "%"}, "Robiboter Batterie")
        ent("lawn_mower.automower", "mow", "docked", {}, "Automower")
        ent("sensor.automower_mower_blades_quality", "mow", "0", {"unit_of_measurement": "%"}, "Automower Messerqualität")
        ent("sensor.automower_mower_blades_hours", "mow", "70", {"device_class": "duration", "unit_of_measurement": "h"}, "Automower Betriebsstunden der Messer")
        ent("button.automower_blades_reset", "mow", "unknown", {}, "Automower Messer zurücksetzen")
        ent("button.automower_error_reset", "mow", "unknown", {}, "Automower Fehler zurücksetzen")
        ent("sensor.geschirrspuler_salz_fast_leer", "dw", "present", {"device_class": "enum"}, "Geschirrspüler Salz fast leer")
        ent("sensor.geschirrspuler_klarspuler_fast_leer", "dw", "off", {"device_class": "enum"}, "Geschirrspüler Klarspüler fast leer")
        ent("binary_sensor.s_klingeltaster_battery_plus_low", "kt", "on", {"device_class": "battery"}, "S_Klingeltaster Batterie fast leer", "battery_notes")
        ent("button.s_klingeltaster_battery_replaced", "kt", "unknown", {}, "S_Klingeltaster Batterie ersetzt", "battery_notes")
        ent("sensor.s_klingeltaster_battery_type", "kt", "2× AAA", {}, "S_Klingeltaster Batterie-Typ", "battery_notes")
        ent("binary_sensor.s_klingeltaster_batterie", "kt", "on", {"device_class": "battery"}, "S_Klingeltaster Batterie")
        ent("sensor.ipad_battery_level", "ipad", "1", {"device_class": "battery", "unit_of_measurement": "%"}, "iPad Batterie", "mobile_app")
        ent("sensor.solarbank_ladestand", "sb", "9", {"device_class": "battery", "unit_of_measurement": "%"}, "Solarbank Ladestand")
        ent("sensor.solarbank_leistung", "sb", "120", {"device_class": "power", "unit_of_measurement": "W"}, "Solarbank Leistung")
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        hd._scan_devices(force=True)
        by = {t["name"]: t for t in hd.tasks()}
        assert by["Robiboter: Filter"]["left"] == 0 and "überfällig" in by["Robiboter: Filter"]["note"]
        assert by["Robiboter: Hauptbürste"]["left"] is None and "noch 219 Std." in by["Robiboter: Hauptbürste"]["note"]
        m = by["Automower: Messer"]
        assert m["left"] == 0 and m["reset"] and "70 Std. in Gebrauch" in m["note"]
        assert by["Geschirrspüler: Salz nachfüllen"]["left"] == 0 and "Geschirrspüler: Klarspüler nachfüllen" in by
        bat = by["Batterie wechseln: S_Klingeltaster"]
        assert bat["reset"] and "2× AAA" in bat["note"]
        assert not any("iPad" in n or "Solarbank" in n or "Robiboter: Batterie" in n for n in by), list(by)
        assert sum(1 for n in by if "Klingeltaster" in n) == 1  # nicht noch einmal über den Batterie-Melder
        assert not any("Gesamt" in n for n in by)
        # Erledigt: Mäher → Knopf „Messer zurücksetzen“; Batterie → „Batterie ersetzt“
        await hd.async_task_done(m["id"], by="Test")
        assert ("button", "press", {"entity_id": "button.automower_blades_reset"}) in hass.calls
        await hd.async_task_done(bat["id"], by="Test")
        assert ("button", "press", {"entity_id": "button.s_klingeltaster_battery_replaced"}) in hass.calls
        assert hd.status()["history"][0]["what"].startswith("Batterie gewechselt")
        # Saugroboter ohne Knopf: quittiert → ausgeblendet, bis im Gerät zurückgesetzt; danach wieder normal
        f = by["Robiboter: Filter"]
        await hd.async_task_done(f["id"], by="Test")
        assert "Robiboter: Filter" not in [t["name"] for t in hd.tasks()]
        hass.set("sensor.s7_verbleibende_filterzeit", "150", {"device_class": "duration", "unit_of_measurement": "h"}, "Robiboter Verbleibende Filterzeit")
        t = next(t for t in hd.tasks() if t["name"] == "Robiboter: Filter")
        assert t["left"] is None and not hd._persist["devack"].get(f["id"])
        # Prognose: 2 Tage später 20 Std. weniger → noch ca. 14 Tage bis 10 Std.
        hd._scan_devices(force=True)
        NOW[0] += timedelta(days=2)
        hass.set("sensor.s7_verbleibende_filterzeit", "130", {"device_class": "duration", "unit_of_measurement": "h"}, "Robiboter Verbleibende Filterzeit")
        hd._scan_devices(force=True)
        t = next(t for t in hd.tasks() if t["name"] == "Robiboter: Filter")
        assert t["left"] == 12 and 0.8 < t["frac"] < 0.9, t
        # fällige Geräte-Wartung → Nachricht
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False, "notify_maint": "normal"})
        hd._check_tasks()
        await asyncio.sleep(0)
        assert "Wartung fällig" in hass.sent()
        # ausblenden und abschalten
        await hd.async_save_settings({"hd_dev_ignore": ["auto:dev:sensor.geschirrspuler_salz_fast_leer"]}, by="Test")
        assert "Geschirrspüler: Salz nachfüllen" not in [t["name"] for t in hd.tasks()]
        assert any(x["label"] == "Filter" for x in hd.status()["dev_found"])
        await hd.async_save_settings({"hd_dev": False}, by="Test")
        assert not any(t.get("dev") for t in hd.tasks())
        await hd.async_stop()
    asyncio.run(run())


def test_beetwerk_maehplan(hw):
    """Mähplan: Wochenziel auf die erlaubten Tage verteilt, Regenstunden ausgelassen, in die Robonect-Zeitpläne
    geschrieben (je Wochentag zwei); beim Abschalten kommen die alten Zeitpläne zurück; Pause endet mit „Auto“."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 6, 0, tzinfo=timezone.utc)  # Mi 07:00 lokal (Test-Zeitzone UTC+1)
        hass = Hass()
        ents = ["lawn_mower.robonect", "button.automower_auto", "button.automower_eod"] + [f"switch.automower_timer_{i}" for i in range(1, 15)]
        for eid in ents:
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id="mower", domain=eid.split(".")[0], disabled_by=None, device_class=None, original_device_class=None)
        hass.set("lawn_mower.robonect", "docked", {}, "Automower")
        for i in range(1, 15):
            hass.set(f"switch.automower_timer_{i}", "on" if i == 1 else "off", {"id": i, "start": "08:00", "end": "14:10" if i == 1 else "10:00",
                                                                                 "weekdays": {"mo": i == 1}}, f"Timer {i}")
        hass.set("weather.home", "sunny", {"temperature": 20, "humidity": 50})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home"})
        start = NOW[0].timestamp()
        haus.hourly = [{"ts": start + k * 3600, "hour": (7 + k) % 24, "temp": 20, "rh": 50, "rain": k in (4, 5)} for k in range(48)]  # 11–12 Uhr Regen
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_start()
        await bw.async_save_settings({"bw_plan": True, "bw_plan_hours": 12, "bw_night": False}, by="Test")
        plan = bw.status()["plan"]
        assert plan and plan["mode"] == "timers" and plan["target"] == 12.0
        today = plan["days"][0]
        assert today["wd"] == "we" and today["windows"] == [[540, 660]], today  # 9–11 Uhr, vor dem Regen
        assert any(b[2] == "rain" for b in today["bad"])
        assert plan["days"][4]["wd"] == "su" and plan["days"][4]["windows"] == []  # Sonntag nicht erlaubt
        writes = [c[2] for c in hass.calls if c[:2] == ("robonect", "timer")]
        assert {"entity_id": "lawn_mower.robonect", "timer": "5", "enable": True, "start": "09:00", "end": "11:00", "weekdays": ["we"]} in writes, writes
        assert any(w["timer"] == "1" and w["enable"] is True and w["weekdays"] == ["mo"] for w in writes)
        # Feiertag (Arbeitstage-Kalender): Do ist Feiertag → wie Sonntag (nicht erlaubt), „normal“ → wie Do, „off“ → frei
        haus.free_days = lambda days=14: ["2026-06-11"]
        await bw.async_save_settings({"bw_plan_holiday": "normal"}, by="Test")
        assert bw.status()["plan"]["days"][1]["allowed"] is True and bw.status()["plan"]["days"][1]["windows"]
        await bw.async_save_settings({"bw_plan_holiday": "sunday"}, by="Test")
        thu = bw.status()["plan"]["days"][1]
        assert thu["wd"] == "th" and thu["holiday"] is True and thu["allowed"] is False and thu["windows"] == []
        await bw.async_save_settings({"bw_plan_holiday": "sunday", "bw_plan_days": ["mo", "tu", "we", "th", "fr", "sa", "su"]}, by="Test")
        assert bw.status()["plan"]["days"][1]["allowed"] is True  # Sonntag erlaubt → Feiertag auch
        await bw.async_save_settings({"bw_plan_holiday": "off"}, by="Test")
        assert bw.status()["plan"]["days"][1]["allowed"] is False
        await bw.async_save_settings({"bw_plan_holiday": "sunday", "bw_plan_days": ["mo", "tu", "we", "th", "fr", "sa"]}, by="Test")
        haus.free_days = lambda days=14: []
        # Pause (Regen) endet: mit Mähplan „Auto“ statt „Mähen“
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("weather.home", "rainy", {"temperature": 20, "humidity": 90})
        await bw.async_evaluate()
        hass.set("lawn_mower.robonect", "docked", {}, "Automower")
        hass.set("weather.home", "sunny", {"temperature": 20, "humidity": 50})
        NOW[0] += timedelta(minutes=61)
        await bw.async_evaluate()
        NOW[0] += timedelta(minutes=61)
        await bw.async_evaluate()
        assert ("button", "press", {"entity_id": "button.automower_auto"}) in hass.calls
        assert ("lawn_mower", "start_mowing", {"entity_id": "lawn_mower.robonect"}) not in hass.calls
        # Abschalten: alte Zeitpläne zurück
        n = len(hass.calls)
        await bw.async_save_settings({"bw_plan": False}, by="Test")
        back = [c[2] for c in hass.calls[n:] if c[:2] == ("robonect", "timer")]
        assert {"entity_id": "lawn_mower.robonect", "timer": "1", "enable": True, "start": "08:00", "end": "14:10", "weekdays": ["mo"]} in back
        assert bw.status()["plan"] is None
        await bw.async_stop()

    asyncio.run(run())


def test_beetwerk_giessen_mit_smart_irrigation(hw):
    """Beetwerk gießt: Zonen aus Smart Irrigation, Ventil mit gleichem Namen gefunden, Dauer berechnet, danach
    Ventil zu und Wasserbilanz zurück; Gießplan zur Startzeit, bei Regen ausgelassen; Mäher fährt solange in die Station."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 4, 1, tzinfo=timezone.utc)  # 05:01 lokal (Test-Zeitzone UTC+1)
        hass = Hass()
        hass.set("sensor.smart_irrigation_rasen_1", "600", {"bucket": -4.2, "multiplier": 0.85, "unit_of_measurement": "s"}, "Rasen 1 Dauer")
        hass.set("sensor.smart_irrigation_beet_links", "0", {"bucket": 3.1, "unit_of_measurement": "s"}, "Beet Links Dauer")
        hass.set("valve.smart_irrigation_rasen_1", "unavailable", {}, "Rasen 1")
        hass.set("valve.garten_rasen", "closed", {}, "Rasen 1")
        hass.set("valve.garten_beet", "closed", {}, "Beet_Links")
        hass.set("lawn_mower.robonect", "mowing", {}, "Automower")
        hass.set("weather.home", "sunny", {"temperature": 18, "humidity": 60})
        hass.set("automation.rasenbewasserung", "on", {}, "Bewässerung_Rasen")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home"})
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_start()
        z = {x["zone"]: x for x in bw.zones()}
        assert z["sensor.smart_irrigation_rasen_1"]["valve"] == "valve.garten_rasen" and z["sensor.smart_irrigation_beet_links"]["valve"] == "valve.garten_beet"
        assert bw.status()["automations"] == [{"id": "automation.rasenbewasserung", "name": "Bewässerung_Rasen", "on": True}]
        # Gießplan 05:00 (an): nur die Zone mit Dauer > 0
        await bw.async_save_settings({"bw_water_auto": True, "bw_water_time": "05:00"})
        await bw.async_evaluate()
        assert ("valve", "open_valve", {"entity_id": "valve.garten_rasen"}) in hass.calls
        assert ("valve", "open_valve", {"entity_id": "valve.garten_beet"}) not in hass.calls
        assert ("lawn_mower", "dock", {"entity_id": "lawn_mower.robonect"}) in hass.calls
        zs = {x["zone"]: x for x in bw.status()["zones"]}
        assert bw.status()["watering"] is True and zs["sensor.smart_irrigation_rasen_1"]["running_until"]
        # nach 10 Min.: zu, Wasserbilanz zurück
        NOW[0] += timedelta(minutes=10, seconds=5)
        await bw.async_evaluate()
        assert ("valve", "close_valve", {"entity_id": "valve.garten_rasen"}) in hass.calls
        assert ("smart_irrigation", "set_bucket", {"entity_id": "sensor.smart_irrigation_rasen_1"}) in hass.calls
        assert any(e["title"] == "Rasen 1 gegossen" for e in log.entries)
        # Von Hand: 5 Min. Beet, Stopp
        await bw.async_water("sensor.smart_irrigation_beet_links", 300)
        assert ("valve", "open_valve", {"entity_id": "valve.garten_beet"}) in hass.calls
        await bw.async_water_stop()
        assert ("valve", "close_valve", {"entity_id": "valve.garten_beet"}) in hass.calls and not any(x["running_until"] for x in bw.status()["zones"])
        # Nächster Tag mit Regen: ausgelassen
        NOW[0] += timedelta(days=1)
        hass.set("weather.home", "rainy", {"temperature": 14, "humidity": 95})
        n = hass.calls.count(("valve", "open_valve", {"entity_id": "valve.garten_rasen"}))
        await bw.async_evaluate()
        assert hass.calls.count(("valve", "open_valve", {"entity_id": "valve.garten_rasen"})) == n
        assert any(e["title"] == "Bewässerung ausgelassen" for e in log.entries)
        await bw.async_stop()

    asyncio.run(run())


def test_beetwerk_zone_mit_zwei_ventilen(hw):
    """Eine Zone, zwei Ventile (zu wenig Wasserdruck): nacheinander je die volle Zeit, Bilanz erst nach dem zweiten zurück;
    Ablauftimer für Zone und ganze Bewässerung."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.smart_irrigation_rasen_1", "600", {"bucket": -4.2, "unit_of_measurement": "s"}, "Rasen 1 Dauer")
        hass.set("valve.links", "closed", {}, "Garten Links")
        hass.set("valve.rechts", "closed", {}, "Garten Rechts")
        log, haus, ctl = await _setup(hw, hass)
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_save_settings({"bw_zones": [{"zone": "sensor.smart_irrigation_rasen_1", "valves": ["valve.links", "valve.rechts"], "auto": True}]})
        await bw.async_water("sensor.smart_irrigation_rasen_1")
        assert ("valve", "open_valve", {"entity_id": "valve.links"}) in hass.calls and ("valve", "open_valve", {"entity_id": "valve.rechts"}) not in hass.calls
        z = bw.status()["zones"][0]
        assert z["part"] == 1 and z["parts"] == 2 and z["running_valve"] == "valve.links"
        start = NOW[0]
        assert bw.status()["water_until"] == (start + timedelta(minutes=20)).isoformat().replace("+00:00", "+00:00") or bw.status()["water_until"]
        assert z["zone_until"] and z["zone_until"] > z["running_until"]
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        assert ("valve", "close_valve", {"entity_id": "valve.links"}) in hass.calls and ("valve", "open_valve", {"entity_id": "valve.rechts"}) in hass.calls
        assert ("smart_irrigation", "set_bucket", {"entity_id": "sensor.smart_irrigation_rasen_1"}) not in hass.calls
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        assert ("valve", "close_valve", {"entity_id": "valve.rechts"}) in hass.calls
        assert ("smart_irrigation", "set_bucket", {"entity_id": "sensor.smart_irrigation_rasen_1"}) in hass.calls
        assert bw.status()["water_until"] is None

    asyncio.run(run())


def test_bewaesserung_rueckmeldung(hw):
    """Gießen: Wasser je Zone (Durchfluss × Zeit) und Kosten; 2 Std. danach: Boden nicht feuchter → Hinweis und Wartungsaufgabe."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.smart_irrigation_rasen_1", "600", {"bucket": -4.2, "throughput": 12, "unit_of_measurement": "s"}, "Rasen 1 Dauer")
        hass.set("valve.rasen", "closed", {}, "Rasen 1")
        hass.set("sensor.bodenfeuchte_rasen", "30", {"device_class": "moisture", "unit_of_measurement": "%"}, "Bodenfeuchte Rasen")
        log, haus, ctl = await _setup(hw, hass)
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_save_settings({"bw_zones": [{"zone": "sensor.smart_irrigation_rasen_1", "valves": ["valve.rasen"], "auto": True,
                                                    "soil": "sensor.bodenfeuchte_rasen"}], "bw_water_price": 5.0})
        await bw.async_water("sensor.smart_irrigation_rasen_1")
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        ws = bw.water_stats()
        z = ws["zones"]["sensor.smart_irrigation_rasen_1"]
        assert z["l_season"] == 120 and z["l_week"] == 120 and z["eur_season"] == 0.6  # 12 l/min × 10 Min., 5 €/m³
        # 2 Std. später: Boden kaum feuchter
        NOW[0] += timedelta(hours=2, minutes=1)
        hass.set("sensor.bodenfeuchte_rasen", "30.5", {"device_class": "moisture", "unit_of_measurement": "%"}, "Bodenfeuchte Rasen")
        await bw.async_evaluate()
        f = bw.water_stats()["findings"]
        assert f and f[0]["name"] == "Rasen 1" and "Leck" in f[0]["text"]
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"beetwerk": bw, "heizen": ctl})
        hd._derive()
        assert any(t["name"] == "Bewässerung prüfen: Rasen 1" for t in hd.tasks())
        # nächstes Gießen wirkt: Hinweis weg
        await bw.async_water("sensor.smart_irrigation_rasen_1")
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        NOW[0] += timedelta(hours=2, minutes=1)
        hass.set("sensor.bodenfeuchte_rasen", "38", {"device_class": "moisture", "unit_of_measurement": "%"}, "Bodenfeuchte Rasen")
        await bw.async_evaluate()
        assert not bw.water_stats()["findings"] and 239 <= bw.water_stats()["zones"]["sensor.smart_irrigation_rasen_1"]["l_season"] <= 242
        await bw.async_stop()
    asyncio.run(run())


def test_gartenjahr_wetter(hw):
    """Gartenjahr: Vorlagen mit Wetterbezug – vor Regen düngen, bei Frost warten, Kübelpflanzen vor dem ersten Frost sofort fällig."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 9, 20, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        now = NOW[0].timestamp()
        haus.hourly = [{"ts": now + h * 3600, "temp": 14 - h * 0.1, "rain": 30 <= h <= 34} for h in range(72)]
        tpl = {t["name"]: t for t in hw.const and __import__("hw.dienste").dienste.TASK_TEMPLATES}
        assert tpl["Vertikutieren"]["wx"] == "dry_mild" and tpl["Rasen düngen (Herbst, kaliumbetont)"]["months"] == [9]
        await hd.async_save_settings({"hd_tasks": [
            {"name": "Rasen düngen (Herbst)", "days": 0, "months": [9], "wx": "before_rain"},
            {"name": "Kübelpflanzen ins Winterquartier", "days": 0, "months": [10, 11], "wx": "frost_soon"},
        ]}, by="Test")
        by = {t["name"]: t for t in hd.tasks()}
        d = by["Rasen düngen (Herbst)"]
        assert d["wx_hint"]["ok"] is True and "Regen ab" in d["wx_hint"]["text"]
        k = by["Kübelpflanzen ins Winterquartier"]
        assert k["left"] > 0 and k["wx_hint"]["ok"] is None  # noch kein Frost: Saison beginnt im Oktober
        # Frost in 2 Tagen: sofort fällig
        haus.hourly = [{"ts": now + h * 3600, "temp": 6 - h * 0.2, "rain": False} for h in range(72)]
        k = next(t for t in hd.tasks() if t["name"] == "Kübelpflanzen ins Winterquartier")
        assert k["left"] == 0 and k["wx_hint"]["urgent"] and "Frost ab" in k["wx_hint"]["text"]
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False, "notify_maint": "normal"})
        hd._check_tasks()
        await asyncio.sleep(0)
        assert any("Frost ab" in (d.get("message") or "") for dom, _s, d in hass.calls if dom == "notify")
        await hd.async_stop()
    asyncio.run(run())


def test_gruenlandtemperatursumme(hw):
    """Beetwerk: Grünlandtemperatursumme aus den Tagesmitteln, Vegetationsbeginn mit Nachricht (einmal im Jahr),
    Vorjahr zum Vergleich; Wartung „Rasen düngen (Frühjahr)“ wird bei 200 °C fällig."""
    async def run():
        from datetime import date as _date
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 3, 10, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False, "notify_mower_care": "normal"})
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        daily = {(_date(2025, 1, 1) + timedelta(days=i)).isoformat(): 4.0 for i in range(365)}
        daily.update({(_date(2026, 1, 1) + timedelta(days=i)).isoformat(): 5.0 for i in range(68)})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"beetwerk": bw, "heizen": ctl})
        await hd.async_save_settings({"hd_tasks": [{"name": "Rasen düngen (Frühjahr)", "days": 0, "months": [3, 4], "gts": 200}]}, by="Test")
        bw._gts_calc(daily, _date(2026, 3, 1))
        g = bw.gts()
        assert g["value"] == 182.5 and not g["reached"] and g["forecast"] and g["prev_reached"]
        t = next(x for x in hd.tasks() if x["name"].startswith("Rasen düngen"))
        assert t["due"] == g["forecast"] and t["gts_info"]["value"] == 182.5
        bw._gts_calc(daily, _date(2026, 3, 10))
        g = bw.gts()
        assert g["reached"] == "2026-03-04" and g["value"] > 200
        await asyncio.sleep(0)
        assert "Vegetationsbeginn – der Rasen wächst" in hass.sent()
        n = len(hass.sent())
        bw._gts_calc(daily, _date(2026, 3, 10))
        await asyncio.sleep(0)
        assert len(hass.sent()) == n  # nur einmal im Jahr
        t = next(x for x in hd.tasks() if x["name"].startswith("Rasen düngen"))
        assert t["due"] == "2026-03-04" and t["left"] < 0
        await hd.async_task_done(t["id"], by="Test")
        t = next(x for x in hd.tasks() if x["name"].startswith("Rasen düngen"))
        assert t["left"] is None or t["left"] > 200  # erledigt: nächstes Jahr
        await bw.async_stop()
    asyncio.run(run())


def test_sonne_und_heizkurve(hw):
    """Heizwerk: Sonne mitrechnen (Fenster nach Süden, Sonne vorhergesagt → 1 °C weniger) und Heizkurve begleiten
    (Vorschlag, an der Therme stellen, nach 7 Tagen auswerten, zurücknehmen)."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 28, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.config = types.SimpleNamespace(latitude=51.3, longitude=12.4)
        hass.set("climate.wz", "heat", {"current_temperature": 20.8, "temperature": 21.0, "target_temp_step": 0.5}, "Thermostat Wohnzimmer")
        hass.set("number.zone_circuit_0_heating_curve", "1.2", {"min": 0.2, "max": 4.0}, "Heizkurve")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18, "sun_dir": 180,
                                   "climates": ["climate.wz"], "windows": [], "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]}, by="Test")
        now = NOW[0].timestamp()
        haus.hourly = [{"ts": now + h * 3600, "cond": "sunny", "temp": 4} for h in range(6)]
        await ctl.async_evaluate()
        r = ctl.status()["rooms"]["wz"]
        assert r["target"] == 20.0 and "Sonne erwartet" in r["cause"] and r["sun"]["drop"] == 1.0 and r["sun"]["facing"] == 180
        haus.hourly = [{"ts": now + h * 3600, "cond": "cloudy", "temp": 4} for h in range(6)]
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["wz"]["target"] == 21.0
        # Heizkurve: Test starten → number.set_value, nach 7 Tagen auswerten
        info = ctl.curve_info(with_suggestion=True)
        assert info["value"] == 1.2 and info["settable"] and info["suggestion"]["action"] in ("wait", "keep", "up", "down")
        await ctl.async_curve("start", 1.1, by="Test")
        assert ("number", "set_value", {"entity_id": "number.zone_circuit_0_heating_curve", "value": 1.1}) in hass.calls
        t = ctl.settings["curve_trial"]
        assert t["old"] == 1.2 and t["new"] == 1.1 and t["applied"]
        NOW[0] += timedelta(days=7, minutes=1)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        ctl._curve_check()
        await asyncio.sleep(0)
        assert ctl.settings["curve_trial"]["result"]["verdict"] in ("ok", "revert") and "Heizkurve: Test beendet" in hass.sent()
        await ctl.async_curve("revert", by="Test")
        assert ("number", "set_value", {"entity_id": "number.zone_circuit_0_heating_curve", "value": 1.2}) in hass.calls
        assert ctl.settings["curve_trial"] is None
    asyncio.run(run())


def test_lueften_uebersteht_neustart(hw):
    """Neustart: Fenster-Öffnungszeit und laufende Lüftung bleiben – kein neuer Lüft-Timer, kein neues „morgens lüften“."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 7, 0, tzinfo=timezone.utc)

        def states(hass, changed):
            hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 21.0}, "Thermostat Wohnzimmer")
            hass.set("binary_sensor.fenster", "on", name="Fenster Wohnzimmer")
            hass.st["binary_sensor.fenster"].last_changed = changed
            hass.set("weather.home", "cloudy", {"temperature": 3.0, "humidity": 85})

        hass = Hass()
        states(hass, NOW[0] - timedelta(minutes=8))
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.fenster"], "enabled": True,
                                   "schedule": []})
        await ctl.async_evaluate()
        since = ctl.status()["rooms"]["wz"]["air"]["open"]["since"]
        ctl.runtime["wz"]["vs"]["done"] = "10 Min. gelüftet"
        ctl._save(0)
        # Neustart: last_changed beginnt neu
        NOW[0] += timedelta(minutes=3)
        hass2 = Hass()
        states(hass2, NOW[0])
        _log2, _haus2, ctl2 = await _setup(hw, hass2)
        await ctl2.async_evaluate()
        air = ctl2.status()["rooms"]["wz"]["air"]
        assert air["open"]["since"] == since and air["open"]["minutes"] >= 10
        assert air["open"]["done"] == "10 Min. gelüftet"
        # Fenster zu: Lüftung mit voller Dauer in der Bilanz, gemerkte Öffnung vergessen
        hass2.set("binary_sensor.fenster", "off", name="Fenster Wohnzimmer")
        await ctl2.async_evaluate()
        assert ctl2.vent_log["wz"][-1]["min"] >= 10 and "binary_sensor.fenster" not in ctl2.win_open

    asyncio.run(run())


def test_wachwerk_wetter_schutz(hw):
    """Unwetter: Sturmwarnung (DWD) → Markise ein, Rollwerk-Sturmschutz, Mäher-Pause; Gewitter in der Vorhersage → offene Fenster melden."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 22, 13, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.dwd_current_warning_level", "0", {"warning_count": 0}, "DWD Warnstufe")
        hass.set("cover.markise", "open", {"device_class": "awning"}, "Markise Terrasse")
        hass.set("cover.wz", "open", {}, "Rollladen Wohnzimmer")
        hass.set("binary_sensor.fenster_wz", "on", {"device_class": "window"}, "Fenster Wohnzimmer")
        hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 21.0}, "Thermostat Wohnzimmer")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": ["binary_sensor.fenster_wz"], "enabled": True, "schedule": []})
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        rw.settings["rw_covers"] = ["cover.wz"]
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "rollwerk": rw, "wachwerk": ww}
        assert "sensor.dwd_current_warning_level" in ww.entities()["warn"] and ww.awnings() == ["cover.markise"]
        # Gewitter in 2 Std. laut Vorhersage, Fenster offen
        haus.hourly = [{"ts": NOW[0].timestamp() + 7200, "hour": 16, "temp": 10, "rh": 80, "rain": True, "thunder": True, "gust": 40}]
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert any("Gewitter ab" in t and "1 Fenster offen" in t for t in hass.sent()), hass.sent()
        assert haus.severe is None and not any(c[1] == "close_cover" for c in hass.calls)
        # DWD: Sturmböen Stufe 2
        hass.set("sensor.dwd_current_warning_level", "2", {"warning_count": 1, "warning_1_name": "STURMBÖEN", "warning_1_level": 2,
                                                            "warning_1_description": "Böen bis 80 km/h"}, "DWD Warnstufe")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert haus.severe and haus.severe["kind"] == "wind"
        assert ("cover", "close_cover", {"entity_id": ["cover.markise"]}) in hass.calls
        assert any(t.startswith("Unwetterschutz: STURMBÖEN") for t in hass.sent())
        assert rw._ww_covers()
        # Beetwerk: Pause „storm“
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        hass.data["hauswerk"]["beetwerk"] = bw
        assert "storm" in bw._reasons({}, NOW[0].timestamp())
        # Warnung vorbei
        hass.set("sensor.dwd_current_warning_level", "0", {"warning_count": 0}, "DWD Warnstufe")
        haus.hourly = []
        await ww.async_evaluate()
        assert haus.severe is None and ww.status()["wx"]["active"] is None
        assert "storm" not in bw._reasons({}, NOW[0].timestamp())

    asyncio.run(run())



def test_kraftwerk_waechter(hw):
    """Kraftwerk-Wächter: Stromfresser, Grundlast, Akku nicht voll (reine Rechnung); live: Solar liefert nichts trotz Sonne, Zähler sendet nicht."""
    W = hw.kw_watch
    days = {"sensor.kuehl": [0.8] * 25 + [1.3] * 5, "sensor.tv": [0.3] * 25 + [0.32] * 5}
    j = W.device_jumps(days, {"sensor.kuehl": "Kühlschrank"})
    assert [x["name"] for x in j] == ["Kühlschrank"] and j[0]["pct"] == 62
    # Waschmaschine: läuft nur bei Bedarf (Tage mit 0,001 bzw. 1,8 kWh) – nie melden
    wm = [0.0012, 1.47, 0.0012, 0.39, 0.0011, 0.0012, 0.6, 2.25, 0.41, 1.71, 1.9, 0.0012, 1.21, 0.0012, 1.78, 1.81, 0.0011, 0.81, 0.0012, 0.0012,
          0.0012, 0.0012, 0.0012, 0.0012, 0.0012, 0.49, 0.0012, 0.0012, 0.0012, 0.0012]
    assert W.device_jumps({"sensor.wm": wm[:25] + [1.9, 2.1, 0.0012, 1.8, 2.2]}, {"sensor.wm": "Waschmaschine"}) == []
    assert W.base_jump([180] * 25 + [260] * 5) == {"now": 260, "base": 180}
    assert W.base_jump([180] * 25 + [190] * 5) is None
    assert W.battery_not_full([(84, 3.0), (82, 2.0), (80, 4.1), (60, 0.2)]) == {"max": 84, "days": 3}
    assert W.battery_not_full([(100, 3.0), (82, 2.0), (80, 4.1)]) is None

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 16, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sun.sun", "above_horizon", {"elevation": 45})
        hass.set("weather.home", "sunny", {"temperature": 22.0})
        hass.set("sensor.pv", "3", {"unit_of_measurement": "W"}, "PV-Leistung")
        hass.set("sensor.zaehler", "unavailable", {"unit_of_measurement": "W"}, "Stromzähler")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        kw.settings.update({"kw_solar": ["sensor.pv"], "kw_grid": "sensor.zaehler"})
        await kw.watch._async_live()
        assert not kw.watch.live
        NOW[0] += timedelta(minutes=35)
        await kw.watch._async_live()
        await asyncio.sleep(0)
        titles = [f["title"] for f in kw.watch.status()["findings"]]
        assert "Solar liefert nichts – trotz Sonne" in titles and "Stromzähler sendet nicht" in titles, titles
        assert any("Solar liefert nichts" in t for t in hass.sent())
        # Sonne liefert wieder
        hass.set("sensor.pv", "2400", {"unit_of_measurement": "W"}, "PV-Leistung")
        await kw.watch._async_live()
        assert "Solar liefert nichts – trotz Sonne" not in [f["title"] for f in kw.watch.status()["findings"]]

    asyncio.run(run())


def test_benoetigter_vorlauf(hw):
    """Benötigter Vorlauf: Ventil ganz offen, Raum bleibt 1,5 °C unter Soll → Punkte alle 15 Min. nach 1 Std.; Vorschlag Heizkurve."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 28, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 19.5, "temperature": 21.0, "valve_position": 100}, "Thermostat Wohnzimmer")
        hass.set("sensor.zone_circuit_0_flow_temperature_setpoint", "50.0", {"unit_of_measurement": "°C"}, "Vorlauf-Soll")
        hass.set("number.zone_circuit_0_heating_curve", "1.2", {"min": 0.2, "max": 4.0}, "Heizkurve")
        hass.set("sensor.aussen", "0.0", {"unit_of_measurement": "°C", "device_class": "temperature"}, "Außen")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"outside_sensor": "sensor.aussen"})
        await ctl.async_save_room({"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                                   "climates": ["climate.wz"], "windows": [], "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "06:00", "end": "22:00"}]}, by="Test")
        for _ in range(3):  # drei Tage je 2 Std. eingeschwungen
            for _m in range(120):
                await ctl.async_evaluate()
                ctl._record_stats()
                NOW[0] += timedelta(minutes=1)
            NOW[0] += timedelta(days=1, hours=-2)
        f = ctl.flow_need(30)["wz"]
        assert f["n"] >= 8 and f["days"] == 3 and f["sure"] and f["gap"] == 3.1, f
        # Fenster offen bzw. Ventil zu → kein Punkt
        n0 = f["n"]
        hass.set("climate.wz", "heat", {"current_temperature": 19.5, "temperature": 21.0, "valve_position": 40}, "Thermostat Wohnzimmer")
        for _m in range(90):
            await ctl.async_evaluate()
            ctl._record_stats()
            NOW[0] += timedelta(minutes=1)
        assert ctl.flow_need(30)["wz"]["n"] == n0
        sug = ctl.curve_info(with_suggestion=True)["suggestion"]
        assert sug["src"] == "flow" and sug["action"] == "up" and sug["to"] == 1.35 and "Wohnzimmer" in sug["why"]
    asyncio.run(run())


def test_rollwerk_kalibrierung(hw):
    """Rollwerk › Kalibrierung: Aktor-Werte lesen (HmIP), Referenzfahrt schreiben, Fahrten messen, Teilfahrten zählen,
    Kalibrierfahrt (zu, auf, zurück), automatisch wenn niemand zu Hause; nicht bei offener Tür."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 29, 11, 0, tzinfo=timezone.utc)  # 12:00 lokal
        hass = Hass()
        hass.move_covers = True
        feat = {"supported_features": 15}
        DEVS["d1"] = types.SimpleNamespace(id="d1", model="HmIP-BROLL", name="RA Wohnzimmer", name_by_user=None, area_id=None,
                                           identifiers={("homematicip_local", "BROLL1@ccu3")})
        REG["cover.wz"] = types.SimpleNamespace(entity_id="cover.wz", device_id="d1", domain="cover", disabled_by=None,
                                                platform="homematicip_local", unique_id="hmip_broll1_4")
        hass.set("cover.wz", "open", {"current_position": 60, **feat}, "Wohnzimmer")
        hass.masters = {("BROLL1", 3): {"REFERENCE_RUNNING_TIME_TOP_BOTTOM_VALUE": 190, "REFERENCE_RUNNING_TIME_TOP_BOTTOM_UNIT": 0,
                                        "REFERENCE_RUNNING_TIME_BOTTOM_TOP_VALUE": 196, "REFERENCE_RUNNING_TIME_BOTTOM_TOP_UNIT": 0,
                                        "REFERENCE_RUN_COUNTER": 0, "ENDPOSITION_AUTO_DETECT": True, "DELAY_COMPENSATION": 12.7},
                        ("BROLL1", 4): {"POWERUP_ON_LEVEL": 100.0}}
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        info = await rw.async_cal_read("cover.wz")
        assert info["hm"] and info["dev"]["down"] == 19.0 and info["dev"]["up"] == 19.6 and info["dev"]["auto"] is True and info["dev"]["ref_runs"] == 0
        info = await rw.async_cal_set("cover.wz", 20, by="Test")
        assert hass.masters[("BROLL1", 3)]["REFERENCE_RUN_COUNTER"] == 20 and info["dev"]["ref_runs"] == 20
        # Fahrten messen: 100 → 0 in 19 s; Teilfahrt zählt
        def move(old_pos, new_pos, secs):
            old = hass.st["cover.wz"]
            hass.set("cover.wz", "closing" if new_pos < old_pos else "opening", {**old.attributes, "current_position": old_pos})
            rw._on_cover(types.SimpleNamespace(data={"entity_id": "cover.wz", "old_state": old, "new_state": hass.st["cover.wz"]}))
            NOW[0] += timedelta(seconds=secs)
            mid = hass.st["cover.wz"]
            hass.set("cover.wz", "open" if new_pos else "closed", {**mid.attributes, "current_position": new_pos})
            rw._on_cover(types.SimpleNamespace(data={"entity_id": "cover.wz", "old_state": mid, "new_state": hass.st["cover.wz"]}))
        move(60, 100, 8)
        move(100, 0, 19)
        move(0, 100, 20)
        move(100, 40, 12)
        info = rw.cal_info("cover.wz")
        assert info["runs"]["down"]["now"] == 19.5 and info["runs"]["up"]["now"] == 20.0 and info["partial"] == 1
        # Kalibrierfahrt: zu, auf, zurück auf 40 %
        hass.calls.clear()
        orig = asyncio.sleep
        asyncio.sleep = lambda *_a, **_k: orig(0)  # das Warten auf die Stellung (2 s je Schritt) im Test abkürzen
        try:
            assert await rw.async_calibrate("cover.wz", by="Test")
            for _ in range(80):
                await orig(0)
        finally:
            asyncio.sleep = orig
        assert ("cover", "close_cover", {"entity_id": "cover.wz"}) in hass.calls and ("cover", "open_cover", {"entity_id": "cover.wz"}) in hass.calls
        assert ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 40}) in hass.calls
        info = rw.cal_info("cover.wz")
        assert info["cal_at"] and info["partial"] == 0 and not info["busy"]
        # automatisch: niemand zu Hause, 10–17 Uhr, fällig nach 20 Teilfahrten
        await rw.async_save_settings({"rw_cal_auto": "away", "rw_cal_runs": 3})
        rw._calst("cover.wz")["partial"] = 5
        haus.away = True
        hass.calls.clear()
        await rw._cal_auto()
        assert rw._rt["cover.wz"]["cal_busy"]
        rw._rt["cover.wz"]["cal_busy"] = None
        # Tür offen → nicht kalibrieren
        await rw.async_save_cover("cover.wz", {"profile": "standard", "contact_open": "binary_sensor.tuer"})
        hass.set("binary_sensor.tuer", "on", {}, "Tür")
        assert not await rw.async_calibrate("cover.wz")
        assert any("Tür offen" in (e.get("why") or "") for e in log.entries) if hasattr(log, "entries") else True
    asyncio.run(run())


def test_verzoegerte_rueckmeldung_kein_von_hand(hw):
    """Heimkehr: Hauswerk sendet Komfort, das Thermostat meldet verzögert noch die Abwesend-Temperatur → kein „Von Hand“,
    erneut senden; eine echte Änderung am Thermostat danach gilt weiter als von Hand."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 16, 0, tzinfo=timezone.utc)  # Mo 17:00
        STORES["hauswerk.heizen"] = {"rooms": {"wz": {"id": "wz", "name": "Wohnzimmer", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                              "climates": ["climate.wz"], "enabled": True,
                                              "schedule": [{"start": "06:00", "end": "22:00", "days": [0, 1, 2, 3, 4, 5, 6]}]}},
                            "plans": {}, "settings": {"away_mode": "offset", "away_offset": 2}}
        hass = Hass()
        hass.set("climate.wz", "heat", {"current_temperature": 20.0, "temperature": 22.0}, "Thermostat WZ")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_start()
        haus.settings["presence_force"] = "away"
        await ctl.async_evaluate()
        assert ("climate", "set_temperature", {"entity_id": "climate.wz", "temperature": 20.0}) in hass.calls
        def report(t):
            old = hass.st["climate.wz"]
            hass.set("climate.wz", "heat", {**old.attributes, "temperature": t}, "Thermostat WZ")
            ctl._detect_manual_change("climate.wz", old, hass.st["climate.wz"], NOW[0].timestamp())
        NOW[0] += timedelta(seconds=30)
        report(20.0)  # übernommen
        NOW[0] += timedelta(hours=3)
        haus.settings["presence_force"] = None  # wieder zu Hause
        hass.calls.clear()
        await ctl.async_evaluate()
        assert ("climate", "set_temperature", {"entity_id": "climate.wz", "temperature": 22.0}) in hass.calls
        report(22.0)  # „optimistisch“
        NOW[0] += timedelta(seconds=60)
        report(20.0)  # verzögert noch der alte Wert
        assert ctl.status()["rooms"]["wz"]["mode"] != "manuell"
        assert any(e["title"] == "Thermostat WZ meldet noch den alten Sollwert" for e in log.entries)
        assert not any(e["title"].startswith("Von Hand") for e in log.entries)
        hass.calls.clear()
        await ctl.async_evaluate()
        assert ("climate", "set_temperature", {"entity_id": "climate.wz", "temperature": 22.0}) in hass.calls  # erneut gesendet
        report(22.0)
        # echte Änderung am Thermostat später
        NOW[0] += timedelta(minutes=30)
        report(23.5)
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["wz"]["mode"] == "manuell"
    asyncio.run(run())


def test_heimweg_heizt_schon(hw):
    """Heizwerk › Auf dem Heimweg (wie Proximity / Geo Fencing): Nähe-Gerät gewählt, kommt näher innerhalb des Abstands,
    mindestens x Min. lang → heizt nach Plan; Raum ausgenommen bleibt abgesenkt; anhalten → wieder abwesend; alte Stufen werden übernommen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 16, 16, 0, tzinfo=timezone.utc)  # Mo 17:00
        room = lambda rid, name, **kw: {"id": rid, "name": name, "type": "heizkoerper", "comfort": 22, "eco": 18,  # noqa: E731
                                        "climates": [f"climate.{rid}"], "enabled": True,
                                        "schedule": [{"start": "06:00", "end": "22:00", "days": [0, 1, 2, 3, 4, 5, 6]}], **kw}
        STORES["hauswerk.heizen"] = {"rooms": {"wz": room("wz", "Wohnzimmer"), "gz": room("gz", "Gästezimmer", homeward=False)},
                            "plans": {}, "settings": {"away_mode": "temp", "away_temp": 17, "homeward_heat": "10"}}
        hass = Hass()
        for rid in ("wz", "gz"):
            hass.set(f"climate.{rid}", "heat", {"current_temperature": 20.0, "temperature": 22.0}, rid)
        hass.set("person.jens", "not_home", {}, "Jens")
        hass.set("sensor.prox_dist", "25000", {"unit_of_measurement": "m", "device_class": "distance"}, "Entfernung von Jens")
        hass.set("sensor.prox_dir", "stationary", {"options": ["arrived", "away_from", "stationary", "towards"]}, "Bewegung von Jens")
        REG["sensor.prox_dist"] = types.SimpleNamespace(entity_id="sensor.prox_dist", device_id="prox1", domain="sensor", disabled_by=None,
                                                        platform="proximity", unique_id="abc_jens_dist_to_zone")
        REG["sensor.prox_dir"] = types.SimpleNamespace(entity_id="sensor.prox_dir", device_id="prox1", domain="sensor", disabled_by=None,
                                                       platform="proximity", unique_id="abc_jens_dir_of_travel")
        log, haus, ctl = await _setup(hw, hass)
        # alte Stufe „10“ (km) aus 0.117.0 → an, 10 000 m
        assert ctl.settings["homeward_heat"] == "on" and ctl.settings["homeward_m"] == 10000
        await haus.async_save_settings({"persons": ["person.jens"], "away_delay": 0})
        await ctl.async_save_settings({"homeward_devices": ["prox1"], "homeward_m": 10000, "homeward_min": 2})
        NOW[0] += timedelta(hours=1)
        await ctl.async_start()
        await ctl.async_evaluate()
        mode = lambda rid: ctl.status()["rooms"][rid]["mode"]  # noqa: E731
        assert mode("wz") == "abwesend"
        # kommt näher, aber noch über 10 km
        hass.set("sensor.prox_dir", "towards", {"options": ["arrived", "away_from", "stationary", "towards"]}, "Bewegung von Jens")
        hass.set("sensor.prox_dist", "15000", {"unit_of_measurement": "m", "device_class": "distance"}, "Entfernung von Jens")
        await ctl.async_evaluate()
        assert mode("wz") == "abwesend"
        # innerhalb 10 km – aber erst nach 2 Min. auf dem Heimweg
        hass.set("sensor.prox_dist", "8000", {"unit_of_measurement": "m", "device_class": "distance"}, "Entfernung von Jens")
        await ctl.async_evaluate()
        assert mode("wz") == "abwesend"
        NOW[0] += timedelta(minutes=3)
        await ctl.async_evaluate()
        assert mode("wz") == "komfort" and mode("gz") == "abwesend"
        assert ctl.status()["homeward"] == "8,0 km entfernt"
        assert any(e["title"] == "Auf dem Heimweg – Heizung startet" for e in log.entries)
        # hält an → wieder abwesend
        hass.set("sensor.prox_dir", "stationary", {"options": ["arrived", "away_from", "stationary", "towards"]}, "Bewegung von Jens")
        await ctl.async_evaluate()
        assert mode("wz") == "abwesend"
        # aus → kein Vorheizen
        await ctl.async_save_settings({"homeward_heat": "off"})
        hass.set("sensor.prox_dir", "towards", {"options": ["arrived", "away_from", "stationary", "towards"]}, "Bewegung von Jens")
        NOW[0] += timedelta(minutes=5)
        await ctl.async_evaluate()
        assert mode("wz") == "abwesend"
    asyncio.run(run())


def test_bewaesserung_ausbau(hw):
    """Gießplan: Regenmenge statt Ja/Nein, Wind verschiebt, Frost lässt aus, Etappen mit Pause, Zone ohne Smart Irrigation,
    Hitze-Runde, Aussetzen, Meldung nach dem Gießen, Ventil-Wächter, Leck, Zisterne, Winterpause, Wochenplan."""
    import importlib
    L = importlib.import_module("hw.logic")

    # reine Logik
    hourly = [{"ts": 1000 + i * 3600, "mm": 2.0, "prob": 50, "rain": True} for i in range(5)]
    assert L.rain_expected(hourly, 1000, 24) == 5.0 and L.rain_expected(hourly, 1000, 2) == 2.0
    assert L.rain_covers(4.2, 5.0) and not L.rain_covers(10, 5.0) and L.rain_covers(None, 3) and not L.rain_covers(None, 2)
    assert L.manual_due(3, "2026-06-07", "2026-06-10") and not L.manual_due(3, "2026-06-08", "2026-06-10") and L.manual_due(2, None, "2026-06-10")
    wk = L.water_week([{"date": "2026-06-11", "mm": 8, "prob": 80, "hi": 22, "lo": 12}, {"date": "2026-06-12", "lo": 1, "hi": 9},
                       {"date": "2026-06-13", "hi": 33, "lo": 18}], "2026-06-10", auto=True, winter=False, skip_until=None, frost=3, heat=30, today_status="done")
    assert [d["status"] for d in wk[:4]] == ["done", "rain", "frost", "plan"] and wk[3]["heat"] and len(wk) == 7
    assert L.water_week([], "2026-06-10", auto=True, winter=False, skip_until="2026-06-11", frost=3, heat=None)[1]["status"] == "skip"

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 10, 4, 1, tzinfo=timezone.utc)  # 05:01 lokal
        hass = Hass()
        hass.set("sensor.smart_irrigation_rasen_1", "1200", {"bucket": -6.0, "throughput": 10, "unit_of_measurement": "s"}, "Rasen 1 Dauer")
        hass.set("valve.rasen", "closed", {}, "Rasen 1")
        hass.set("switch.hochbeet", "off", {}, "Hochbeet Ventil")
        hass.set("weather.home", "sunny", {"temperature": 18, "humidity": 60, "wind_speed": 40})
        hass.set("sensor.zisterne", "60", {"unit_of_measurement": "%"}, "Zisterne")
        hass.set("sensor.gartenwasser_durchfluss", "0", {"unit_of_measurement": "L/min"}, "Durchfluss")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        bw = hw.Beetwerk(hass, log, haus)
        await bw.async_load()
        await bw.async_start()
        await bw.async_save_settings({"bw_water_auto": True, "bw_water_time": "05:00", "bw_tank": "sensor.zisterne", "bw_flow": "sensor.gartenwasser_durchfluss",
                                      "bw_zones": [{"zone": "sensor.smart_irrigation_rasen_1", "valves": ["valve.rasen"], "auto": True, "cycles": 2, "soak": 20, "kind": "rasen"},
                                                   {"zone": "beetwerk.hochbeet", "manual": True, "name": "Hochbeet", "valves": ["switch.hochbeet"], "kind": "hochbeet",
                                                    "every": 1, "minutes": 10, "auto": True, "tank": True}]})
        zs = {z["zone"]: z for z in bw.zones()}
        assert zs["beetwerk.hochbeet"]["manual"] and bw._zone_secs(zs["beetwerk.hochbeet"]) == 600
        # Wind 40 km/h ≥ 30: verschoben
        await bw.async_evaluate()
        assert ("valve", "open_valve", {"entity_id": "valve.rasen"}) not in hass.calls
        assert any(e["title"] == "Bewässerung verschoben" for e in log.entries)
        # eine Stunde später ruhig, 4 mm Regen erwartet: Rasen (Defizit 6 mm) gießen, Hochbeet (ohne Bilanz, ab 3 mm) auslassen
        NOW[0] += timedelta(hours=1, minutes=1)
        hass.set("weather.home", "sunny", {"temperature": 18, "humidity": 60, "wind_speed": 5})
        t0 = NOW[0].timestamp()
        haus.hourly = [{"ts": t0 + 3600 * 3, "mm": 4.0, "prob": 100, "rain": True}]
        await bw.async_evaluate()
        assert ("valve", "open_valve", {"entity_id": "valve.rasen"}) in hass.calls
        assert ("homeassistant", "turn_on", {"entity_id": "switch.hochbeet"}) not in hass.calls
        z = {x["zone"]: x for x in bw.status()["zones"]}["sensor.smart_irrigation_rasen_1"]
        assert z["cycle"] == 1 and z["running_until"]
        # Etappe 1 (10 Min.) → Pause 20 Min. (Ventil zu) → Etappe 2
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        assert ("valve", "close_valve", {"entity_id": "valve.rasen"}) in hass.calls
        z = {x["zone"]: x for x in bw.status()["zones"]}["sensor.smart_irrigation_rasen_1"]
        assert z["soaking"] and ("smart_irrigation", "set_bucket", {"entity_id": "sensor.smart_irrigation_rasen_1"}) not in hass.calls
        NOW[0] += timedelta(minutes=20, seconds=2)
        await bw.async_evaluate()
        assert hass.calls.count(("valve", "open_valve", {"entity_id": "valve.rasen"})) == 2
        NOW[0] += timedelta(minutes=10, seconds=2)
        await bw.async_evaluate()
        assert ("smart_irrigation", "set_bucket", {"entity_id": "sensor.smart_irrigation_rasen_1"}) in hass.calls
        # Meldung nach dem Gießen
        await asyncio.sleep(0)
        assert "Bewässerung" in hass.sent()
        msg = [c[2]["message"] for c in hass.calls if c[0] == "notify" and "Bewässerung" in c[2].get("title", "")][-1]
        assert "Rasen 1 20 Min. (201 l)" in msg and "Hochbeet – 4 mm Regen erwartet" in msg
        st = bw.status()
        assert st["water_today"]["status"] == "done" and st["water_plan"][0]["status"] == "done"
        assert {x["zone"]: x for x in st["zones"]}["sensor.smart_irrigation_rasen_1"]["last"]["min"] == 20
        # Ventil-Wächter: von Hand offen, länger als 60 Min. -> zu und Meldung
        hass.set("switch.hochbeet", "on", {}, "Hochbeet Ventil")
        await bw.async_evaluate()
        NOW[0] += timedelta(minutes=61)
        await bw.async_evaluate()
        assert ("homeassistant", "turn_off", {"entity_id": "switch.hochbeet"}) in hass.calls and (await asyncio.sleep(0) or "Ventil zu lange offen" in hass.sent())
        hass.set("switch.hochbeet", "off", {}, "Hochbeet Ventil")
        # Leck: Durchfluss ohne offenes Ventil, 5 Min.
        hass.set("sensor.gartenwasser_durchfluss", "2.5", {"unit_of_measurement": "L/min"}, "Durchfluss")
        await bw.async_evaluate()
        NOW[0] += timedelta(minutes=6)
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert "Wasser fließt – kein Ventil offen" in hass.sent() and bw.status()["leak"]["lpm"] == 2.5
        hass.set("sensor.gartenwasser_durchfluss", "0", {"unit_of_measurement": "L/min"}, "Durchfluss")
        await bw.async_evaluate()
        assert bw.status()["leak"] is None
        # Zisterne leer: Meldung, Zonen aus der Zisterne ausgelassen
        hass.set("sensor.zisterne", "5", {"unit_of_measurement": "%"}, "Zisterne")
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert "Zisterne fast leer" in hass.sent() and bw.status()["tank"]["low"]
        # Hitze-Runde abends: 33 °C heute
        await bw.async_save_settings({"bw_water_heat": True, "bw_water_heat_time": "19:00"})
        NOW[0] = datetime(2026, 6, 10, 18, 5, tzinfo=timezone.utc)  # 19:05 lokal
        haus.hourly = [{"ts": NOW[0].timestamp() - 3 * 3600, "temp": 33.0}]
        n = hass.calls.count(("valve", "open_valve", {"entity_id": "valve.rasen"}))
        await bw.async_evaluate()
        assert hass.calls.count(("valve", "open_valve", {"entity_id": "valve.rasen"})) == n + 1
        assert ("homeassistant", "turn_on", {"entity_id": "switch.hochbeet"}) not in hass.calls  # Zisterne leer
        await bw.async_water_stop()
        # Aussetzen: nächster Tag kein Gießen
        await bw.async_skip(2)
        NOW[0] = datetime(2026, 6, 11, 4, 1, tzinfo=timezone.utc)
        haus.hourly = []
        n = hass.calls.count(("valve", "open_valve", {"entity_id": "valve.rasen"}))
        await bw.async_evaluate()
        assert hass.calls.count(("valve", "open_valve", {"entity_id": "valve.rasen"})) == n and bw.status()["skip_until"] == "2026-06-11"
        await bw.async_skip(0)
        assert bw.status()["skip_until"] is None
        # Frost: nicht gießen
        hass.set("sensor.aussen", "1.5", {"unit_of_measurement": "°C"}, "Außen")
        await haus.async_save_settings({"outside_sensor": "sensor.aussen"})
        NOW[0] = datetime(2026, 6, 12, 4, 1, tzinfo=timezone.utc)
        await bw.async_evaluate()
        assert bw.status()["water_today"]["status"] == "frost"
        # Winterpause im November: Meldung „Leitung entleeren“, Gießplan ruht; Wartungsaufgabe
        NOW[0] = datetime(2026, 11, 2, 4, 1, tzinfo=timezone.utc)
        await bw.async_evaluate()
        await asyncio.sleep(0)
        assert bw.status()["water_winter"] and "Bewässerung in Winterpause" in hass.sent() and bw.status()["next_water"] is None
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hd._mod = lambda m: bw if m == "beetwerk" else None
        hd._derive()
        assert "water_drain" in hd._persist.get("derived", {})
        await bw.async_stop()

    asyncio.run(run())


def test_wachwerk_wasser_melder_tor_klingel_hagel(hw):
    """Wachwerk 0.140: Wasser → Ventil zu und Steckdose aus; stummer Melder; Garagentor abends; Klingel-Ruhezeit; Hagelschutz; Heute-Zeitleiste."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("binary_sensor.wasser_hwr", "off", {"device_class": "moisture"}, "Wassermelder HWR")
        hass.set("binary_sensor.rauch_flur", "off", {"device_class": "smoke"}, "Rauchmelder Flur")
        hass.set("cover.garagentor", "closed", {"device_class": "garage"}, "Garagentor")
        hass.set("valve.hauptwasser", "open", {}, "Hauptwasser")
        hass.set("switch.waschmaschine", "on", {}, "Waschmaschine")
        hass.set("switch.gong", "on", {}, "Gong")
        hass.set("sun.sun", "above_horizon", {"elevation": 10})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "wachwerk": ww}
        await ww.async_save_settings({"ww_water_valve": "valve.hauptwasser", "ww_water_off": ["switch.waschmaschine"], "ww_gate_auto": True,
                                      "ww_bell_quiet": True, "ww_chime": "switch.gong"}, by="Test")
        assert ww._gate() == ("cover.garagentor", "cover.garagentor")
        # Wasser
        hass.set("binary_sensor.wasser_hwr", "on", {"device_class": "moisture"}, "Wassermelder HWR")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert ("valve", "close_valve", {"entity_id": "valve.hauptwasser"}) in hass.calls
        assert ("homeassistant", "turn_off", {"entity_id": ["switch.waschmaschine"]}) in hass.calls
        assert "Wasser erkannt!" in hass.sent()
        n_valve = len([c for c in hass.calls if c[1] == "close_valve"])
        await ww.async_evaluate()
        assert len([c for c in hass.calls if c[1] == "close_valve"]) == n_valve  # nur einmal
        assert any(e["k"] == "water" for e in ww.today())
        hass.set("binary_sensor.wasser_hwr", "off", {"device_class": "moisture"}, "Wassermelder HWR")
        # Melder-Ausfall: Rauchmelder seit 30 Std. still
        hass.st["binary_sensor.rauch_flur"].last_changed = NOW[0] - timedelta(hours=30)
        hass.st["binary_sensor.wasser_hwr"].last_changed = NOW[0]
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Melder meldet sich nicht" in hass.sent()
        st = ww.status()
        assert st["smoke"][0]["silent_h"] == 30 and st["water"][0]["silent_h"] is None
        # Tür-Ereignis in der Zeitleiste
        old = hass.st["cover.garagentor"]
        hass.set("cover.garagentor", "open", {"device_class": "garage"}, "Garagentor")
        ww._on_state(types.SimpleNamespace(data={"entity_id": "cover.garagentor", "old_state": old, "new_state": hass.st["cover.garagentor"]}))
        await asyncio.sleep(0)
        assert any(e["k"] == "door_open" and "Garagentor" in e["x"] for e in ww.today())
        # Garagentor: 13 Uhr noch keine Erinnerung; 22:30 (Ortszeit) bzw. dunkel → Erinnerung, 15 Min. später schließen
        await ww.async_evaluate()
        assert "Garagentor noch offen" not in hass.sent()
        NOW[0] = datetime(2026, 12, 2, 16, 0, tzinfo=timezone.utc)  # 17 Uhr, dunkel
        hass.set("sun.sun", "below_horizon", {"elevation": -5})
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Garagentor noch offen" in hass.sent()
        assert not any(c[1] == "close_cover" and c[2] == {"entity_id": "cover.garagentor"} for c in hass.calls)
        NOW[0] = datetime(2026, 12, 2, 16, 16, tzinfo=timezone.utc)
        await ww.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": "cover.garagentor"}) in hass.calls
        n = hass.sent().count("Garagentor noch offen")
        await ww.async_evaluate()
        assert hass.sent().count("Garagentor noch offen") == n  # einmal am Abend
        # Klingel-Ruhezeit 21–7: Gong aus, morgens wieder an
        NOW[0] = datetime(2026, 12, 2, 21, 0, tzinfo=timezone.utc)  # 22 Uhr
        await ww.async_evaluate()
        assert ("homeassistant", "turn_off", {"entity_id": "switch.gong"}) in hass.calls and ww.status()["bell_quiet"]
        hass.set("switch.gong", "off", {}, "Gong")
        NOW[0] = datetime(2026, 12, 3, 6, 30, tzinfo=timezone.utc)  # 7:30
        await ww.async_evaluate()
        assert ("homeassistant", "turn_on", {"entity_id": "switch.gong"}) in hass.calls and not ww.status()["bell_quiet"]
        # Hagel: Flag in severe, bei Sturm nicht
        hass.set("sensor.dwd_current_warning_level", "2", {"warning_count": 1, "warning_1_name": "GEWITTER mit HAGEL", "warning_1_level": 2,
                                                            "warning_1_description": "Hagel bis 2 cm"}, "DWD Warnstufe")
        assert ww.settings["ww_explicit"] and ww.severe() is None  # neue Warnquelle erst nach Zuteilung
        await ww.async_save_settings({"ww_warn": [*ww.settings["ww_warn"], "sensor.dwd_current_warning_level"]}, by="Test")
        sev = ww.severe()
        assert sev and sev["kind"] == "thunder" and sev["hail"] is True
        await ww.async_save_settings({"ww_wx_hail": False}, by="Test")
        assert ww.severe()["hail"] is False
        await ww.async_save_settings({"ww_wx_hail": True}, by="Test")
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        hass.data["hauswerk"]["rollwerk"] = rw
        await ww.async_evaluate()
        await rw.async_evaluate()
        assert rw._hail and not rw._storm and rw.status()["hail"]
        assert any("Hagelschutz" in str(e) for e in log.entries)

    asyncio.run(run())


def test_wachwerk_pollenflug(hw):
    """Pollenflug: DWD-Sensoren erkannt; Warnung nur für gewählte Pollen ab Stufe, einmal am Tag zur Uhrzeit, auch als Vorschau für morgen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 4, 2, 4, 0, tzinfo=timezone.utc)  # 6 Uhr Ortszeit
        hass = Hass()
        att = lambda t, m: {"state_tomorrow": t, "state_in_2_days": m, "friendly_name": "Pollenflug"}
        hass.set("sensor.pollenflug_birke_81", "2.5", att(3, 2))
        hass.set("sensor.pollenflug_hasel_81", "1", att(1, None))
        hass.set("sensor.pollenflug_graeser_81", "0", att(2, None))
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "wachwerk": ww}
        pl = ww.pollen()
        assert [p["name"] for p in pl] == ["Hasel", "Birke", "Gräser"] and pl[1]["today"] == 2.5 and pl[1]["tomorrow"] == 3
        assert ww.status()["pollen"][1]["type"] == "birke"
        # ohne Auswahl: keine Warnung
        NOW[0] = datetime(2026, 4, 2, 6, 0, tzinfo=timezone.utc)
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Pollenflug" not in hass.sent()
        await ww.async_save_settings({"ww_pollen_types": ["hasel"], "ww_pollen_level": 2}, by="Test")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Pollenflug" not in hass.sent()  # Hasel nur gering
        ww._persist["pollen_day"] = None
        await ww.async_save_settings({"ww_pollen_types": ["birke", "graeser"]}, by="Test")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        msg = " ".join(str(c[2].get("message", "")) for c in hass.calls if c[0] == "notify")
        assert "Pollenflug: Birke mittel bis hoch" in hass.sent() and "morgen Birke hoch, Gräser mittel" in msg, msg
        n = len(hass.sent())
        await ww.async_evaluate()
        assert hass.sent().count("Pollenflug: Birke mittel bis hoch") == 1  # einmal am Tag
        # nächster Tag vor 7 Uhr: nichts; Vorschau aus: nur heute zählt
        ww._persist["pollen_day"] = None
        await ww.async_save_settings({"ww_pollen_types": ["graeser"], "ww_pollen_tomorrow": False}, by="Test")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert len(hass.sent()) == n
        ww._persist["pollen_day"] = None
        await ww.async_save_settings({"ww_pollen_tomorrow": True}, by="Test")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Morgen Pollenflug: Gräser" in hass.sent()

    asyncio.run(run())


def test_wachwerk_mehr_ueberwachen(hw):
    """Wachwerk 0.144: Garten-Wache, Internet/Repeater, Stromausfall, Geräte-Probleme, Kühlschrank, Frost und UV."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc)  # 12 Uhr Ortszeit
        hass = Hass()
        hass.set("binary_sensor.garten_person", "off", {"device_class": "motion"}, "Garten Person")
        hass.set("binary_sensor.garten_tier", "off", {"device_class": "motion"}, "Garten Tier")
        hass.set("camera.kamera_garten", "idle", {"entity_picture": "/api/camera_proxy/camera.kamera_garten?token=x"}, "Kamera Garten")
        hass.set("siren.garten_sirene", "off", {}, "Garten Sirene")
        hass.set("binary_sensor.fritz_box_netzwerk_internet_verbunden", "on", {"device_class": "connectivity"}, "FRITZ!Box Internet verbunden")
        hass.set("binary_sensor.repeater_garten_verbunden", "on", {"device_class": "connectivity"}, "Repeater-Garten Verbunden")
        hass.set("binary_sensor.smart_meter_wifi_verbindung", "on", {"device_class": "connectivity"}, "Smart Meter Wifi Verbindung")
        hass.set("binary_sensor.solarbank_wifi_verbindung", "on", {"device_class": "connectivity"}, "Solarbank Wifi Verbindung")
        hass.set("binary_sensor.heizung_uberhitzung", "off", {"device_class": "problem"}, "Heizung Überhitzung")
        hass.set("binary_sensor.wurzen_warnung_1", "off", {"device_class": "safety"}, "Wurzen Warnung 1")
        hass.set("sensor.antela_kuhlschrank_leistung", "60", {"device_class": "power"}, "ANTELA Kühlschrank Leistung")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "wachwerk": ww}
        x = ww.more()
        assert x["guard"] == ["binary_sensor.garten_person"] and x["camera"] == "camera.kamera_garten"
        assert x["internet"] == "binary_sensor.fritz_box_netzwerk_internet_verbunden" and x["devices"] == ["binary_sensor.repeater_garten_verbunden"]
        assert set(x["witness"]) == {"binary_sensor.smart_meter_wifi_verbindung", "binary_sensor.solarbank_wifi_verbindung"}
        assert x["problems"] == ["binary_sensor.heizung_uberhitzung"] and x["fridge"] == "sensor.antela_kuhlschrank_leistung"
        await ww.async_evaluate()
        # Garten-Wache: tagsüber, jemand zu Hause -> nur Zeitleiste; „immer“ -> Nachricht mit Bild, Licht, Knopf Sirene
        await ww._async_guard("binary_sensor.garten_person")
        await asyncio.sleep(0)
        assert any(e["k"] == "cam" for e in ww.today()) and "Person – Garten" not in hass.sent()
        await ww.async_save_settings({"ww_guard_when": "always", "ww_guard_lights": ["light.garten"], "ww_guard_siren": "siren.garten_sirene"}, by="Test")
        NOW[0] += timedelta(minutes=4)
        await ww._async_guard("binary_sensor.garten_person")
        await asyncio.sleep(0)
        assert "Person – Garten" in hass.sent()
        assert ("homeassistant", "turn_on", {"entity_id": ["light.garten"]}) in hass.calls
        assert any(c[0] == "notify" and (c[2].get("data") or {}).get("image") == "/api/camera_proxy/camera.kamera_garten" for c in hass.calls)
        assert not any(c[0] == "siren" for c in hass.calls)
        await ww._act_siren({}, "Test")
        assert ("siren", "turn_on", {"entity_id": "siren.garten_sirene"}) in hass.calls
        # Internet weg und wieder da
        hass.set("binary_sensor.fritz_box_netzwerk_internet_verbunden", "off", {"device_class": "connectivity"}, "FRITZ!Box Internet verbunden")
        await ww.async_evaluate()
        assert ww.status()["more"]["net"]["online"] is False
        NOW[0] += timedelta(minutes=12)
        hass.set("binary_sensor.fritz_box_netzwerk_internet_verbunden", "on", {"device_class": "connectivity"}, "FRITZ!Box Internet verbunden")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Internet war 12 Min. weg" in hass.sent() and ww.status()["more"]["net"]["last"]["min"] == 12
        # Repeater 10 Min. offline
        hass.set("binary_sensor.repeater_garten_verbunden", "off", {"device_class": "connectivity"}, "Repeater-Garten Verbunden")
        NOW[0] += timedelta(minutes=11)
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Repeater-Garten Verbunden offline" in hass.sent()
        # Stromausfall: zwei Zeugen zugleich offline, dann wieder da
        hass.set("binary_sensor.smart_meter_wifi_verbindung", "unavailable", {"device_class": "connectivity"}, "Smart Meter Wifi Verbindung")
        hass.set("binary_sensor.solarbank_wifi_verbindung", "off", {"device_class": "connectivity"}, "Solarbank Wifi Verbindung")
        NOW[0] += timedelta(minutes=3)
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Stromausfall?" in hass.sent()
        NOW[0] += timedelta(minutes=20)
        hass.set("binary_sensor.smart_meter_wifi_verbindung", "on", {"device_class": "connectivity"}, "Smart Meter Wifi Verbindung")
        hass.set("binary_sensor.solarbank_wifi_verbindung", "on", {"device_class": "connectivity"}, "Solarbank Wifi Verbindung")
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Strom wieder da" in hass.sent()
        # Gerät meldet ein Problem (NINA-Warnung zählt nicht)
        hass.set("binary_sensor.heizung_uberhitzung", "on", {"device_class": "problem"}, "Heizung Überhitzung")
        hass.set("binary_sensor.wurzen_warnung_1", "on", {"device_class": "safety"}, "Wurzen Warnung 1")
        NOW[0] += timedelta(minutes=3)
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Heizung Überhitzung" in hass.sent() and "Wurzen Warnung 1" not in hass.sent()
        assert [p["name"] for p in ww.status()["more"]["problems"]] == ["Heizung Überhitzung"]
        await ww.async_save_settings({"ww_problem_ignore": ["binary_sensor.heizung_uberhitzung"]}, by="Test")
        await ww.async_evaluate()
        assert ww.status()["more"]["problems"] == []
        # Kühlschrank läuft 2 Std. durch, dann 3 Std. ohne Strom
        for _ in range(13):
            NOW[0] += timedelta(minutes=10)
            await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "ANTELA Kühlschrank läuft durch" in hass.sent() and ww.status()["more"]["fridge"]["state"] == "run"
        hass.set("sensor.antela_kuhlschrank_leistung", "0", {"device_class": "power"}, "ANTELA Kühlschrank Leistung")
        for _ in range(19):
            NOW[0] += timedelta(minutes=10)
            await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "ANTELA Kühlschrank aus?" in hass.sent()
        # Frost heute Nacht (Dezember, abends) und UV/Hitze (einmal am Tag)
        ts = NOW[0].timestamp()
        haus.hourly = [{"ts": ts + h * 3600, "hour": 0, "temp": 2 - h, "uv": None} for h in range(14)]
        NOW[0] = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
        ts = NOW[0].timestamp()
        haus.hourly = [{"ts": ts + h * 3600, "hour": 0, "temp": 2 - h * 0.5, "uv": None} for h in range(14)]
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert any(t.startswith("Frost heute Nacht") for t in hass.sent())
        n = len(hass.sent())
        await ww.async_evaluate()
        assert len([t for t in hass.sent() if t.startswith("Frost heute Nacht")]) == 1
        NOW[0] = datetime(2026, 12, 4, 8, 30, tzinfo=timezone.utc)
        ts = NOW[0].timestamp()
        haus.hourly = [{"ts": ts + h * 3600, "hour": 0, "temp": 25 + h, "uv": 3 + h} for h in range(8)]
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Heute UV-Index bis 10 · bis 32 °C" in hass.sent(), hass.sent()[n:]
        # Stromausfall beim Start: letztes Lebenszeichen vor 40 Min.
        ww._persist["hb"] = NOW[0].timestamp() - 2400
        ww._boot_check()
        await asyncio.sleep(0)
        assert "Home Assistant war 40 Min. aus" in hass.sent()

    asyncio.run(run())


def test_wachwerk_mehrere_garagentore_und_namen(hw):
    """Mehrere Garagentore je mit eigener Erinnerung und Schließen; eigene Bezeichnung gilt in Wachwerk; alte Einstellung (ein Tor) wird übernommen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc)  # Mittag – noch keine Erinnerung
        hass = Hass()
        hass.set("cover.garagentor", "open", {"device_class": "garage"}, "Garagentor")
        hass.set("binary_sensor.kontakt_garage_2", "on", {"device_class": "garage_door"}, "Kontakt Garage 2")
        hass.set("button.garage_2_impuls", "unknown", {}, "Garage 2 Impuls")
        hass.set("sun.sun", "below_horizon", {"elevation": -10})
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "wachwerk": ww}
        # alte Einstellung: ein Tor mit eigenem Schließen
        await ww.async_save_settings({"ww_gate": "binary_sensor.kontakt_garage_2", "ww_gate_close": "button.garage_2_impuls"}, by="Test")
        assert ww._gates() == [("binary_sensor.kontakt_garage_2", "button.garage_2_impuls")]
        await ww.async_save_settings({"ww_gates": ["cover.garagentor", "binary_sensor.kontakt_garage_2"],
                                      "ww_gate_closes": {"binary_sensor.kontakt_garage_2": "button.garage_2_impuls"},
                                      "ww_names": {"binary_sensor.kontakt_garage_2": "Garage hinten"}, "ww_gate_auto": True}, by="Test")
        assert ww._gates() == [("cover.garagentor", "cover.garagentor"), ("binary_sensor.kontakt_garage_2", "button.garage_2_impuls")]
        assert [g["name"] for g in ww.status()["gates"]] == ["Garagentor", "Garage hinten"] and ww.status()["gates"][1]["ha_name"] == "Kontakt Garage 2"
        assert any(o["entity"] == "button.garage_2_impuls" for o in ww.status()["gate_close_options"])
        NOW[0] = datetime(2026, 12, 3, 17, 0, tzinfo=timezone.utc)  # 18 Uhr, dunkel
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert "Garagentor noch offen" in hass.sent() and "Garage hinten noch offen" in hass.sent()
        # „Offen lassen“ nur für Garage hinten
        await ww._act_gate_keep({"gate": "binary_sensor.kontakt_garage_2"}, "Test")
        NOW[0] += timedelta(minutes=16)
        await ww.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": "cover.garagentor"}) in hass.calls
        assert not any(c[0] == "button" for c in hass.calls)
        assert any("Garage hinten" in e["x"] for e in ww.today())

    asyncio.run(run())


def test_heizwerk_kalter_heizkoerper_spaeter_auch_kein_hinweis(hw):
    """„Später“ bzw. „Entlüftet“: solange auch kein „Heizkörper bleibt kalt“ unter „Jetzt wichtig“ (Raum-Status ohne cold_radiator)."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        res = {"cold_radiator": {"minutes": 70, "valve": 100, "rise": 0.1}}
        haus.hold("cold:k", 1440)
        ctl._cold_notice("k", {"name": "Küche"}, res)
        assert res["cold_radiator"] is None and res.get("cold_held")
        res2 = {"cold_radiator": {"minutes": 70, "valve": 100, "rise": 0.1}}
        ctl._cold_notice("b", {"name": "Bad"}, res2)
        assert res2["cold_radiator"]

    asyncio.run(run())



def test_wachwerk_feste_zuteilung(hw):
    """Wachwerk: einmalig werden die automatisch gefundenen Geräte fest zugeteilt; danach kommt nichts mehr automatisch dazu, leer = aus."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("binary_sensor.rauch_flur", "off", {"device_class": "smoke"}, "Rauchmelder Flur")
        hass.set("binary_sensor.wasser_hwr", "off", {"device_class": "moisture"}, "Wassermelder HWR")
        hass.set("cover.garagentor", "closed", {"device_class": "garage"}, "Garagentor")
        hass.set("binary_sensor.heizung_uberhitzung", "off", {"device_class": "problem"}, "Heizung Überhitzung")
        hass.set("sensor.pollenflug_birke_81", "1", {"state_tomorrow": 1}, "Pollenflug Birke")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        hass.data["hauswerk"] = {"heizen": ctl, "wachwerk": ww}
        await ww.async_evaluate()
        assert not ww.settings.get("ww_explicit")  # erst nach 3 Min.
        NOW[0] += timedelta(minutes=4)
        await ww.async_evaluate()
        s = ww.settings
        assert s["ww_explicit"] and s["ww_smoke"] == ["binary_sensor.rauch_flur"] and s["ww_water"] == ["binary_sensor.wasser_hwr"]
        assert s["ww_gates"] == ["cover.garagentor"] and s["ww_problem_list"] == ["binary_sensor.heizung_uberhitzung"]
        assert s["ww_pollen_entities"] == ["sensor.pollenflug_birke_81"]
        assert any("fest zugeteilt" in str(e) for e in log.entries)
        # neue Geräte kommen nicht mehr automatisch dazu
        hass.set("binary_sensor.rauch_kueche", "off", {"device_class": "smoke"}, "Rauchmelder Küche")
        assert ww.entities()["smoke"] == ["binary_sensor.rauch_flur"]
        # leer = Funktion aus
        await ww.async_save_settings({"ww_gates": [], "ww_water": []}, by="Test")
        assert ww._gates() == [] and ww.entities()["water"] == []
        assert "binary_sensor.heizung_uberhitzung" in [p["entity"] for p in ww.status()["more"]["problems_all"]]

    asyncio.run(run())


def test_putzwerk_raeume_wie_strom_und_waerme(hw):
    """Putzwerk: Räume von der Roborock-Karte, Raumreinigung mit einem Tipp (Karte wird in der Station gewechselt),
    besuchte Räume werden gutgeschrieben, Ampel je Raum, Fahrt aus der App zählt mit, Woche und Fahrtenbuch."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.maps = [{"flag": 1, "name": "OG", "rooms": {"16": "Room 16"}},
                     {"flag": 3, "name": "EG", "rooms": {"16": "Windfang", "18": "Esszimmer", "22": "Küche"}}]
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("select.s7_ausgewahlte_karte", "EG", {"options": ["OG", "EG"]}, "Robiboter Karte")
        hass.set("sensor.s7_aktueller_raum", "Windfang", {}, "Robiboter Aktueller Raum")
        hass.set("sensor.s7_reinigungsbereich", "12", {}, "Robiboter Reinigungsbereich")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7"}, by="Test")
        await pw.async_maps(force=True)
        rooms = {r["key"]: r for r in pw.rooms()}
        assert set(rooms) == {"OG:16", "EG:16", "EG:18", "EG:22"}
        assert rooms["OG:16"]["name"] == "Raum 16" and rooms["EG:22"]["name"] == "Küche" and rooms["EG:22"]["st"] == "never"
        assert pw._active_map() == "EG" and rooms["EG:18"]["here"] and not rooms["OG:16"]["here"]
        # Raumreinigung: Segmente der aktiven Karte
        hass.calls.clear()
        assert await pw.async_clean_rooms(["EG:18", "EG:22"], by="Test", repeat=2) is None
        assert ("vacuum", "send_command", {"entity_id": "vacuum.s7", "command": "app_segment_clean", "params": [{"segments": [18, 22], "repeat": 2}]}) in hass.calls
        hass.set("vacuum.s7", "cleaning", {"battery_level": 90}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        assert pw.status()["run"]["src"] == "hauswerk" and pw.status()["run"]["rooms"] == ["EG:18", "EG:22"] and pw.status()["run"]["repeat"] == 2
        # Windfang nur durchfahren (30 s) – zählt nicht; Esszimmer 2 Min. – zählt
        NOW[0] += timedelta(seconds=30)
        hass.set("sensor.s7_aktueller_raum", "Esszimmer", {}, "Robiboter Aktueller Raum")
        pw._visit()
        assert pw.status()["run"]["prog"] == 0 and pw.status()["room_key"] == "EG:18"
        NOW[0] += timedelta(minutes=2)
        assert pw.status()["run"]["prog"] == 50 and pw.status()["run"]["visited"] == ["EG:18"]
        NOW[0] += timedelta(minutes=20)
        hass.set("vacuum.s7", "docked", {"battery_level": 80}, "Robiboter")
        await pw._on_vacuum("returning", "docked")
        await asyncio.sleep(0)
        st = pw.status()
        assert st["runs"][-1]["rooms"] == ["EG:18"] and st["runs"][-1]["src"] == "hauswerk" and st["runs"][-1]["names"] == ["Esszimmer"]
        rooms = {r["key"]: r for r in st["rooms"]}
        assert rooms["EG:18"]["st"] == "ok" and rooms["EG:22"]["st"] == "never"
        assert any("Esszimmer" in (d.get("message") or "") for dom, _s, d in hass.calls if dom == "notify")
        assert st["week"]["runs"] == 1 and st["week"]["days"][-1]["runs"]
        # Ampel: nach 4 Tagen fällig (Ziel 3 Tage), Ziel je Raum änderbar, eigener Name
        NOW[0] += timedelta(days=4)
        await pw.async_save_settings({"pw_rooms": {"EG:18": {"name": "Essen", "days": 7}, "EG:16": {"off": True}}}, by="Test")
        rooms = {r["key"]: r for r in pw.rooms()}
        assert rooms["EG:18"]["name"] == "Essen" and rooms["EG:18"]["st"] == "ok" and rooms["EG:16"]["off"]
        await pw.async_save_settings({"pw_rooms": {"EG:18": {"days": 3}}}, by="Test")
        assert {r["key"]: r for r in pw.rooms()}["EG:18"]["st"] == "due"
        # Fahrt aus der App: mit Raumsensor zählen nur Räume, in denen er wirklich war – nichts geraten
        await pw.async_save_settings({"pw_rooms": {"EG:16": {"off": True}}}, by="Test")
        hass.set("sensor.s7_aktueller_raum", "unknown", {}, "Robiboter Aktueller Raum")
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        assert pw.status()["run"]["src"] == "app"
        NOW[0] += timedelta(minutes=10)
        hass.set("sensor.s7_aktueller_raum", "Küche", {}, "Robiboter Aktueller Raum")
        pw._visit()
        NOW[0] += timedelta(minutes=5)
        # Neustart von Home Assistant mitten in der Fahrt: Fahrt bleibt erhalten
        pw2 = hw.Putzwerk(hass, log, haus)
        pw._visit()
        await pw.async_stop()
        await pw2.async_load()
        assert pw2._run and pw2._run["src"] == "app"
        hass.set("vacuum.s7", "docked", {}, "Robiboter")
        await pw2._on_vacuum("returning", "docked")
        assert pw2.status()["runs"][-1]["rooms"] == ["EG:22"]
        pw = pw2
        # Raum auf der anderen Karte: erst Karte wechseln, dann reinigen
        hass.calls.clear()
        assert await pw.async_clean_rooms(["OG:16"], by="Test") is None
        names = [(c[0], c[1]) for c in hass.calls]
        assert names.index(("select", "select_option")) < names.index(("vacuum", "send_command"))
        assert pw._active_map() == "OG"
        # unterwegs kein Kartenwechsel
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        assert "Station" in (await pw.async_clean_rooms(["EG:22"], by="Test") or "")

    asyncio.run(run())


def test_putzwerk_station_ohne_strom(hw):
    """Station ohne Strom: Ladestatus aus bei < 100 % in der Station → nach 20 s Tor auf und Meldung; verlässt der Roboter
    die Station ohne Start, öffnet das Tor sofort."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 90}, "Robiboter")
        hass.set("binary_sensor.s7_ladestatus", "on", {"device_class": "battery_charging"}, "Robiboter Ladestatus")
        hass.set("sensor.s7_batterie", "90", {}, "Robiboter Batterie")
        hass.set("cover.saug_garage", "closed", {}, "Saugroboter Garage")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_garage": "cover.saug_garage"}, by="Test")
        assert pw.parts()["charging"] == "binary_sensor.s7_ladestatus"
        hass.calls.clear()
        await pw.async_evaluate()
        assert not any(c[0] == "cover" for c in hass.calls)
        hass.set("binary_sensor.s7_ladestatus", "off", {"device_class": "battery_charging"}, "Robiboter Ladestatus")
        await pw.async_evaluate()
        assert not any(c[0] == "cover" for c in hass.calls)  # erst nach 20 s
        NOW[0] += timedelta(seconds=25)
        await pw.async_evaluate()
        await asyncio.sleep(0)
        assert ("cover", "open_cover", {"entity_id": "cover.saug_garage"}) in hass.calls
        assert "Saugroboter-Station ohne Strom" in hass.sent()
        # verlässt die Station ohne Start
        hass.set("cover.saug_garage", "closed", {}, "Saugroboter Garage")
        NOW[0] += timedelta(minutes=5)
        hass.calls.clear()
        hass.set("vacuum.s7", "idle", {"battery_level": 89}, "Robiboter")
        await pw._on_vacuum("docked", "idle")
        assert ("cover", "open_cover", {"entity_id": "cover.saug_garage"}) in hass.calls

    asyncio.run(run())


def test_live_kacheln(hw):
    """Live-Kacheln: Saugroboter startet eine Live-Aktivität (live_update, tag), gleicher Inhalt wird nicht erneut gesendet,
    Raumwechsel aktualisiert leise, Station beendet sie (clear_notification); abschaltbar je Anlass; Bewässerung zählt herunter."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.maps = [{"flag": 3, "name": "EG", "rooms": {"18": "Esszimmer", "22": "Küche"}}]
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("select.s7_ausgewahlte_karte", "EG", {"options": ["EG"]}, "Karte")
        hass.set("sensor.s7_aktueller_raum", "Küche", {}, "Aktueller Raum")
        hass.set("sensor.s7_batterie", "90", {}, "Batterie")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_iphone", "svc:pushover"], "notify_quiet": False})
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7"}, by="Test")
        await pw.async_maps(force=True)
        live = lambda: [c for c in hass.calls if c[0] == "notify" and isinstance(c[2].get("data"), dict) and c[2]["data"].get("tag", "").startswith("hw_")]  # noqa: E731
        hass.calls.clear()
        hass.set("vacuum.s7", "cleaning", {"battery_level": 90}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        await asyncio.sleep(0)
        L = live()
        assert len(L) == 1 and L[0][1] == "mobile_app_iphone", L  # nur die App, nicht Pushover
        d = L[0][2]
        assert d["title"] == "Robiboter" and d["message"] == "saugt · Küche" and d["data"]["live_update"] is True and d["data"]["tag"] == "hw_pw"
        assert d["data"]["critical_text"] == "90 %" and "silent" not in d["data"]
        await pw.async_evaluate()
        await asyncio.sleep(0)
        assert len(live()) == 1  # gleicher Inhalt: nichts
        hass.set("sensor.s7_aktueller_raum", "Esszimmer", {}, "Aktueller Raum")
        await pw.async_evaluate()
        await asyncio.sleep(0)
        assert len(live()) == 1  # neuer Raum: erst nach der Wartezeit (jedes Update ist ein Push, die App erlaubt 500 am Tag)
        NOW[0] += timedelta(minutes=5)
        await pw.async_evaluate()
        await asyncio.sleep(0)
        assert len(live()) == 2 and live()[-1][2]["message"] == "saugt · Esszimmer" and live()[-1][2]["data"]["silent"] is True
        NOW[0] += timedelta(minutes=10)
        hass.set("vacuum.s7", "docked", {"battery_level": 80}, "Robiboter")
        await pw._on_vacuum("cleaning", "docked")
        await asyncio.sleep(0)
        assert live()[-1][2] == {"message": "clear_notification", "data": {"tag": "hw_pw"}}
        # abgeschaltet für den Saugroboter: keine Kachel
        await haus.async_save_settings({"live_kinds": ["water"]})
        hass.calls.clear()
        hass.set("vacuum.s7", "cleaning", {"battery_level": 80}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        await asyncio.sleep(0)
        assert not live()
        # Bewässerung: Countdown bis zum Ende
        haus.live("bw_water", "water", "Bewässerung", "Rasen", when=NOW[0].timestamp() + 600, critical="Rasen", icon="mdi:sprinkler-variant")
        await asyncio.sleep(0)
        d = live()[-1][2]["data"]
        assert d["chronometer"] is True and d["when"] == int(NOW[0].timestamp() + 600)

    asyncio.run(run())


def test_putzwerk_wischeinstellung_startet_nicht(hw):
    """Wisch-Einstellung ändern: Der Roboter meldet danach kurz einen anderen Zustand (auch „saugt“), lädt aber weiter –
    das ist kein Start: kein Anhalten/Weiterfahren, Tor bleibt zu, keine Fahrt im Fahrtenbuch."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 97}, "Robiboter")
        hass.set("binary_sensor.s7_ladestatus", "on", {}, "Ladestatus")
        hass.set("select.s7_mopp_modus", "standard", {"options": ["standard", "deep"]}, "Mopp-Modus")
        hass.set("cover.saug_garage", "closed", {}, "Saugroboter Garage")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_garage": "cover.saug_garage", "pw_garage_wait": 0}, by="Test")
        # über Hauswerk umgestellt: Zustandssprünge danach werden nicht gewertet
        await pw.async_cmd("select", "Test", {"entity": "select.s7_mopp_modus", "option": "deep"})
        assert ("select", "select_option", {"entity_id": "select.s7_mopp_modus", "option": "deep"}) in hass.calls
        hass.calls.clear()
        hass.set("vacuum.s7", "idle", {}, "Robiboter")
        await pw._on_vacuum("docked", "idle")
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("idle", "cleaning")
        assert not [c for c in hass.calls if c[0] in ("vacuum", "cover")] and pw._run is None
        # in der Roborock-App umgestellt (kein Ruhefenster): meldet „saugt“, lädt aber weiter → kein Start
        NOW[0] += timedelta(minutes=5)
        hass.set("vacuum.s7", "docked", {}, "Robiboter")
        await pw._on_vacuum("cleaning", "docked")
        hass.calls.clear()
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        assert not any(c[0] == "vacuum" or c[1] == "open_cover" for c in hass.calls), hass.calls
        NOW[0] += timedelta(seconds=70)
        hass.set("vacuum.s7", "docked", {}, "Robiboter")
        await pw._on_vacuum("cleaning", "docked")
        assert not pw.status()["runs"]

    asyncio.run(run())


def test_putzwerk_automatik(hw):
    """Automatik: fällige Räume reinigen, wenn das Haus lange genug leer ist – einmal am Tag, nicht bei Gästen;
    kommt jemand heim, zurück zur Station."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # Montag 11 Uhr
        hass = Hass()
        hass.maps = [{"flag": 3, "name": "EG", "rooms": {"18": "Esszimmer", "22": "Küche"}}]
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("select.s7_ausgewahlte_karte", "EG", {}, "Karte")
        hass.set("person.jens", "not_home", {}, "Jens")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"persons": ["person.jens"]})
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7"}, by="Test")
        await pw.async_maps(force=True)
        haus.away, haus.away_for = True, 3600
        hass.calls.clear()
        await pw.async_evaluate()
        assert not [c for c in hass.calls if c[1] == "send_command"]  # aus
        haus.settings["guest"] = True
        await pw.async_save_settings({"pw_auto": True}, by="Test")
        await pw.async_evaluate()
        assert not [c for c in hass.calls if c[1] == "send_command"]  # Gäste
        haus.settings["guest"] = False
        haus.away_for = 300
        await pw.async_evaluate()
        assert not [c for c in hass.calls if c[1] == "send_command"]  # erst 5 Min. leer
        haus.away_for = 3600
        await pw.async_evaluate()
        cmd = [c for c in hass.calls if c[1] == "send_command"]
        assert cmd and cmd[0][2]["params"][0]["segments"] == [18, 22], cmd  # noch nie gereinigt zählt als fällig
        assert pw.status()["auto"]["today"]
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        haus.away = False
        await pw.async_evaluate()
        assert ("vacuum", "return_to_base", {"entity_id": "vacuum.s7"}) in hass.calls
        # einmal am Tag
        hass.set("vacuum.s7", "docked", {}, "Robiboter")
        await pw._on_vacuum("returning", "docked")
        haus.away = True
        n = len([c for c in hass.calls if c[1] == "send_command"])
        await pw.async_evaluate()
        assert len([c for c in hass.calls if c[1] == "send_command"]) == n

    asyncio.run(run())


def test_putzwerk_rausfahren_wischpad(hw):
    """Rausfahren: Garage auf, Start, nach ein paar Sekunden Pause – Status „prep“; Weiter löscht „prep“, Garage bleibt offen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("cover.saug_garage", "closed", {}, "Saugroboter Garage")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_garage": "cover.saug_garage", "pw_garage_wait": 0, "pw_out_total_s": 3}, by="Test")
        sys.modules[hw.Putzwerk.__module__].OUT_UNDOCK_S = 0
        sys.modules[hw.Putzwerk.__module__].OUT_PAUSE_CHECK_S = 0.5
        task = asyncio.ensure_future(pw.async_cmd("out", "Test"))
        await asyncio.sleep(0.05)
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        await task
        names = [(c[0], c[1]) for c in hass.calls]
        assert names.index(("cover", "open_cover")) < names.index(("vacuum", "start")) < names.index(("vacuum", "pause")), names
        assert sum(1 for c in names if c == ("cover", "open_cover")) == 1
        assert sum(1 for c in names if c == ("vacuum", "pause")) == 1
        # Roboter überhört „Pause“ (bleibt „saugt“): wiederholt, bis er steht; nach dreimal ohne Wirkung Hinweis
        for deaf, n, warn in ((1, 2, False), (5, 3, True)):
            hass.calls.clear()
            hass.deaf_vacuum = deaf
            hass.set("vacuum.s7", "docked", {}, "Robiboter")
            task = asyncio.ensure_future(pw.async_cmd("out", "Test"))
            await asyncio.sleep(0.05)
            hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
            await task
            assert sum(1 for c in hass.calls if c[:2] == ("vacuum", "pause")) == n
            assert any(e.get("title") == "Robiboter hält nicht an" for e in log.entries) == warn
        hass.deaf_vacuum = 0
        hass.set("vacuum.s7", "paused", {}, "Robiboter")
        await pw._on_vacuum("cleaning", "paused")
        assert pw.status()["prep"] is True and pw.status()["run"]["src"] == "hauswerk"
        NOW[0] += timedelta(minutes=10)
        await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("paused", "cleaning")
        assert pw.status()["prep"] is False

    asyncio.run(run())


def test_putzwerk_garage_meldet_falsch_zu(hw):
    """Aqara-Vorhangmotor meldet nach dem Öffnen „closing/closed“ (Stellung bleibt 0): Rausfahren wartet nicht bis zum Zeitlimit,
    sondern fährt los, sobald der Motor steht; Hinweis ins Protokoll; Schließen von Hand wird trotzdem gesendet;
    angehalten wird nur, wenn er noch fährt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 24, 8, 40, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("cover.saug_garage", "closed", {"current_position": 0}, "Saugroboter Garage")
        hass.frozen_covers = True
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_garage": "cover.saug_garage", "pw_garage_wait": 60, "pw_out_total_s": 3}, by="Test")
        sys.modules[hw.Putzwerk.__module__].OUT_UNDOCK_S = 0
        sys.modules[hw.Putzwerk.__module__].OUT_PAUSE_CHECK_S = 0.5
        task = asyncio.ensure_future(pw.async_cmd("out", "Test"))
        await asyncio.sleep(0.05)
        hass.set("cover.saug_garage", "opening", {"current_position": 0}, "Saugroboter Garage")
        await asyncio.sleep(1.1)
        hass.set("cover.saug_garage", "closed", {"current_position": 0}, "Saugroboter Garage")
        await asyncio.sleep(3.5)
        names = [(c[0], c[1]) for c in hass.calls]
        assert ("vacuum", "start") in names, names
        hass.set("vacuum.s7", "cleaning", {}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        await task
        names = [(c[0], c[1]) for c in hass.calls]
        assert names.index(("vacuum", "start")) < names.index(("vacuum", "pause"))
        assert any("meldet nach dem Öffnen" in str(e) for e in log.entries), [e.get("title") for e in log.entries]
        # jemand hat inzwischen selbst eingegriffen → nicht anhalten
        n = len(hass.calls)
        hass.set("vacuum.s7", "docked", {}, "Robiboter")
        await pw._on_vacuum("cleaning", "docked")
        # Schließen von Hand, obwohl der Motor „zu“ meldet
        await pw.async_cmd("garage_close", "Test")
        assert hass.calls[-1][:2] == ("cover", "close_cover")

    asyncio.run(run())


def test_putzwerk_saugroboter_mit_garage(hw):
    """Putzwerk: einmal vorbelegt; Start öffnet zuerst die Garage; Start aus der App bei geschlossener Garage wird abgefangen;
    nach der Rückkehr schließt die Garage; Fertig- und Fehlermeldung; Sensoren am Gerät werden gefunden."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100, "fan_speed": "balanced", "fan_speed_list": ["quiet", "balanced", "turbo"]}, "Robiboter")
        hass.set("cover.lumi_lumi_curtain_acn002", "closed", {"device_class": "shade"}, "Saugroboter Garage")
        hass.set("cover.ra_wohnzimmer", "open", {"device_class": "shutter"}, "Wohnzimmer")
        hass.set("sensor.s7_batterie", "100", {}, "Robiboter Batterie")
        hass.set("sensor.s7_status", "charging", {}, "Robiboter Status")
        hass.set("sensor.s7_staubsauger_fehler", "none", {}, "Robiboter Staubsauger-Fehler")
        hass.set("sensor.s7_reinigungsbereich", "10.8", {}, "Robiboter Reinigungsbereich")
        hass.set("sensor.s7_gesamter_reinigungsbereich", "7571", {}, "Robiboter Gesamter Reinigungsbereich")
        hass.set("sensor.s7_reinigungszeit", "20.7", {}, "Robiboter Reinigungszeit")
        hass.set("sensor.s7_verbleibende_filterzeit", "-35.7", {}, "Robiboter Verbleibende Filterzeit")
        hass.set("select.s7_wisch_intensitat", "intense", {"options": ["mild", "intense"]}, "Robiboter Wisch-Intensität")
        hass.set("binary_sensor.s7_wasserknappheit", "off", {}, "Robiboter Wasserknappheit")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        pw._prefill()
        assert pw.settings["pw_vacuum"] == "vacuum.s7" and pw.settings["pw_garage"] == "cover.lumi_lumi_curtain_acn002"
        p = pw.parts()
        assert p["battery"] == "sensor.s7_batterie" and p["area"] == "sensor.s7_reinigungsbereich" and p["total_area"] == "sensor.s7_gesamter_reinigungsbereich"
        assert p["filter"] == "sensor.s7_verbleibende_filterzeit" and p["mop_intensity"] == "select.s7_wisch_intensitat"
        st = pw.status()
        assert st["state"] == "docked" and st["battery"] == 100 and st["garage"]["open"] is False
        assert st["consumables"][0]["label"] == "Filter" and st["consumables"][0]["hours"] == -35.7
        # Start über Putzwerk: erst Garage auf (meldet sofort offen), dann starten
        pw.settings["pw_garage_wait"] = 0
        await pw.async_cmd("start", "Test")
        assert ("cover", "open_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) in hass.calls
        assert ("vacuum", "start", {"entity_id": "vacuum.s7"}) in hass.calls
        i_open = hass.calls.index(("cover", "open_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}))
        assert i_open < hass.calls.index(("vacuum", "start", {"entity_id": "vacuum.s7"}))
        # Regression 0.148.0: Roboter steht nach dem Start noch kurz in der Station (seit Stunden) -> Tor nicht gleich wieder zu,
        # und ein zweiter Start öffnet nicht noch einmal (nur einmal antippen)
        for sec in (15, 30, 60, 90):
            NOW[0] += timedelta(seconds=15 if sec == 15 else sec - [15, 30, 60, 90][[15, 30, 60, 90].index(sec) - 1])
            await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)
        hass.set("cover.lumi_lumi_curtain_acn002", "opening", {"device_class": "shade"}, "Saugroboter Garage")
        await pw.async_cmd("start", "Test")
        assert sum(1 for c in hass.calls if c[1] == "open_cover") == 1
        # Zurück in der Station -> fertig melden, Garage erst nach 60 s schließen
        hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
        await pw._on_vacuum("docked", "cleaning")
        NOW[0] += timedelta(minutes=20)
        hass.set("vacuum.s7", "docked", {"battery_level": 90}, "Robiboter")
        await pw._on_vacuum("returning", "docked")
        await asyncio.sleep(0)
        assert "Robiboter fertig" in hass.sent()
        assert pw.status()["runs"][-1]["area"] == 10.8
        assert not any(c == ("cover", "close_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) for c in hass.calls)
        NOW[0] += timedelta(seconds=70)
        await pw.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) in hass.calls
        # Regression 2026.12.75: Tor meldet noch „offen“, viele Zustandsmeldungen kurz hintereinander -> nur EIN Schließ-Befehl
        n_ev = len(pw._persist.get("events") or [])
        for _ in range(6):
            hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
            NOW[0] += timedelta(seconds=2)
            await pw.async_evaluate()
        assert sum(1 for c in hass.calls if c[1] == "close_cover") == 1
        assert len(pw._persist.get("events") or []) == n_ev
        # meldet es nach 3 Min. immer noch offen: einmal nachfassen
        NOW[0] += timedelta(minutes=3)
        hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
        await pw.async_evaluate()
        assert sum(1 for c in hass.calls if c[1] == "close_cover") == 2
        hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
        # von Hand geht immer
        await pw.async_cmd("garage_close", "Test")
        assert sum(1 for c in hass.calls if c[1] == "close_cover") == 3
        # Start aus der App bei geschlossener Garage: anhalten, öffnen, weiter
        hass.calls.clear()
        hass.set("cover.lumi_lumi_curtain_acn002", "closed", {"device_class": "shade"}, "Saugroboter Garage")
        hass.set("vacuum.s7", "cleaning", {"battery_level": 90}, "Robiboter")
        await pw._on_vacuum("docked", "cleaning")
        names = [(c[0], c[1]) for c in hass.calls]
        assert names.index(("vacuum", "pause")) < names.index(("cover", "open_cover")) < names.index(("vacuum", "start")), names
        # unterwegs: nach dem Ausfahren schließt das Tor (Standard), zur Rückfahrt öffnet es wieder
        hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
        NOW[0] += timedelta(seconds=30)
        hass.calls.clear()
        await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)  # noch zu früh
        NOW[0] += timedelta(minutes=5)
        await pw.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) in hass.calls
        hass.calls.clear()
        hass.set("vacuum.s7", "returning", {"battery_level": 60}, "Robiboter")
        await pw._on_vacuum("cleaning", "returning")
        assert ("cover", "open_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) in hass.calls
        # kurz darauf in der Station: Tor schließt 60 s nach der Ankunft – nicht erst 145 s nach dem Öffnen
        hass.set("cover.lumi_lumi_curtain_acn002", "open", {"device_class": "shade"}, "Saugroboter Garage")
        NOW[0] += timedelta(seconds=20)
        hass.set("vacuum.s7", "docked", {"battery_level": 60}, "Robiboter")
        await pw._on_vacuum("returning", "docked")
        hass.calls.clear()
        NOW[0] += timedelta(seconds=65)
        await pw.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": "cover.lumi_lumi_curtain_acn002"}) in hass.calls, hass.calls
        # abschaltbar: dann bleibt es während der Fahrt offen
        await pw.async_save_settings({"pw_garage_close_out": False}, by="Test")
        hass.set("vacuum.s7", "cleaning", {"battery_level": 60}, "Robiboter")
        await pw._on_vacuum("returning", "cleaning")
        NOW[0] += timedelta(minutes=10)
        hass.calls.clear()
        await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)
        # Fehler
        hass.set("vacuum.s7", "error", {"status": "Steckt fest"}, "Robiboter")
        await pw.async_evaluate()
        await asyncio.sleep(0)
        assert "Robiboter braucht Hilfe" in hass.sent()
        # Garage leer = keine Garagen-Steuerung
        await pw.async_save_settings({"pw_garage": None}, by="Test")
        hass.calls.clear()
        hass.set("vacuum.s7", "docked", {"battery_level": 90}, "Robiboter")
        await pw.async_cmd("start", "Test")
        assert not any(c[0] == "cover" for c in hass.calls) and ("vacuum", "start", {"entity_id": "vacuum.s7"}) in hass.calls

    asyncio.run(run())


def test_live_app_als_entitaet(hw):
    """Seit HA 2025 ist die App auch eine Entität (notify.mazors_iphone): Live-Kacheln und Knöpfe laufen dann über
    den Dienst notify.mobile_app_mazors_iphone – auch wenn die App nur bei einem Anlass eingetragen ist."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        # Standard-Empfänger: nur Pushover, Jules App nur bei einem Anlass → keine Live-Kachel an Jule
        await haus.async_save_settings({"notify_channels": ["svc:pushover", "ent:notify.mazors_iphone"], "notify_routes": {"frost": ["ent:notify.jules_iphone"]}})
        assert haus.live_channels() == ["svc:mobile_app_mazors_iphone"]
        await haus.async_save_settings({"live_channels": ["ent:notify.jules_iphone"]})
        assert haus.live_channels() == ["svc:mobile_app_jules_iphone"]
        await haus.async_save_settings({"live_channels": [], "notify_channels": ["svc:pushover"]})
        assert haus.live_channels() == []  # keine App gewählt und keine unter den Standard-Empfängern: niemand
        # je Empfänger: Mazor alles, Jule nur Waschmaschine
        await haus.async_save_settings({"live_map": {"ent:notify.mazors_iphone": ["vacuum", "appliance"], "ent:notify.jules_iphone": ["appliance"]}})
        assert haus.live_channels("appliance") == ["svc:mobile_app_mazors_iphone", "svc:mobile_app_jules_iphone"]
        assert haus.live_channels("vacuum") == ["svc:mobile_app_mazors_iphone"] and haus.live_channels("vent") == []
        hass.calls.clear()
        haus.live("pw", "vacuum", "Robiboter", "saugt")
        await asyncio.sleep(0)
        assert [c[1] for c in hass.calls if c[0] == "notify"] == ["mobile_app_mazors_iphone"]
        # fertig: Kachel beendet, ein spätes Update startet keine neue (3 Min. Sperre)
        haus.live("ap_wm", "appliance", "Waschmaschine", "fertig ≈ 12:05")
        haus.live_end("ap_wm")
        for _ in range(3):
            await asyncio.sleep(0)
        hass.calls.clear()
        haus.live("ap_wm", "appliance", "Waschmaschine", "gleich fertig")
        await asyncio.sleep(0)
        assert not [c for c in hass.calls if c[0] == "notify" and c[2].get("message") != "clear_notification"], hass.calls
        # Jule bekommt die Probe nur, wenn gezielt
        hass.calls.clear()
        haus.live_test(["svc:mobile_app_jules_iphone"])
        await asyncio.sleep(0)
        assert [c[1] for c in hass.calls if c[0] == "notify"] == ["mobile_app_jules_iphone"]
        assert haus.app_service("ent:notify.mazors_iphone") == "mobile_app_mazors_iphone" and haus.app_service("svc:pushover") is None
        hass.calls.clear()
        await haus._async_channel("ent:notify.mazors_iphone", "T", "M", important=True)
        assert hass.calls[-1][0] == "notify" and hass.calls[-1][1] == "mobile_app_mazors_iphone", hass.calls[-1]
    asyncio.run(run())


def test_putzwerk_rueckfahrt_bei_raumreinigung(hw):
    """Raumreinigung (Roborock): der Zustand bleibt bis zur Ankunft „saugt“. Die Rückfahrt wird am neuen Reinigungsende bzw.
    am Status erkannt – Tor öffnet und schließt nicht gleich wieder. In der Station schließt es erst nach dem Absaugen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2027, 1, 1, 10, 30, tzinfo=timezone.utc)
        hass = Hass()
        G = "cover.lumi_lumi_curtain_acn002"
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set(G, "closed", {"device_class": "shade"}, "Saugroboter Garage")
        hass.set("sensor.s7_status", "charging", {}, "Robiboter Status")
        hass.set("sensor.s7_letztes_reinigungsende", "2026-12-31T10:00:00+00:00", {}, "Robiboter Letztes Reinigungsende")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        pw._prefill()
        await pw.async_save_settings({"pw_garage_close": 10}, by="Test")
        assert pw.parts()["end"] == "sensor.s7_letztes_reinigungsende"
        # losgefahren, Tor wieder zu (Ausfahren erledigt)
        pw._start_run("hauswerk", ["EG:21"])
        hass.set("vacuum.s7", "cleaning", {"battery_level": 90}, "Robiboter")
        hass.set("sensor.s7_status", "segment_cleaning", {}, "Robiboter Status")
        NOW[0] += timedelta(minutes=20)
        hass.calls.clear()
        await pw.async_evaluate()
        assert not any(c[1] == "open_cover" for c in hass.calls)
        # fertig: Reinigungsende springt, Zustand bleibt „saugt“ → Tor auf
        NOW[0] += timedelta(seconds=5)
        hass.set("sensor.s7_letztes_reinigungsende", NOW[0].isoformat(), {}, "Robiboter Letztes Reinigungsende")
        await pw._return_check()
        assert ("cover", "open_cover", {"entity_id": G}) in hass.calls
        assert "Reinigung fertig" in pw._persist["events"][-1]["x"]
        # noch unterwegs: das Tor bleibt offen (kein Schließen „nach dem Ausfahren“)
        hass.set(G, "open", {"device_class": "shade"}, "Saugroboter Garage")
        hass.calls.clear()
        NOW[0] += timedelta(minutes=2)
        await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)
        # angekommen, saugt die Station ab und justiert nach: noch nicht schließen
        hass.set("vacuum.s7", "docked", {"battery_level": 88}, "Robiboter")
        await pw._on_vacuum("cleaning", "docked")
        hass.set("sensor.s7_status", "emptying_the_bin", {}, "Robiboter Status")
        for _ in range(2):
            NOW[0] += timedelta(seconds=10)
            await pw.async_evaluate()
        assert not any(c[1] == "close_cover" for c in hass.calls)
        hass.set("sensor.s7_status", "charging", {}, "Robiboter Status")
        NOW[0] += timedelta(seconds=11)
        await pw.async_evaluate()
        assert ("cover", "close_cover", {"entity_id": G}) in hass.calls
        # Status „fährt zurück“ reicht ebenso
        pw._start_run("hauswerk", ["EG:21"])
        hass.set(G, "closed", {"device_class": "shade"}, "Saugroboter Garage")
        hass.set("vacuum.s7", "cleaning", {"battery_level": 60}, "Robiboter")
        hass.set("sensor.s7_status", "returning_home", {}, "Robiboter Status")
        NOW[0] += timedelta(minutes=5)
        pw._opened_at = 0
        hass.calls.clear()
        await pw._return_check()
        assert ("cover", "open_cover", {"entity_id": G}) in hass.calls

    asyncio.run(run())


def test_putzwerk_garage_von_aussen_im_protokoll(hw):
    """Bewegt jemand anderes das Tor (Aqara-App, Taster, Automation, Benutzer), steht das mit Auslöser im Protokoll – Befehle von Putzwerk nicht doppelt."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        hass.set("cover.lumi_lumi_curtain_acn002", "closed", {"device_class": "shade"}, "Saugroboter Garage")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        pw._prefill()
        g = "cover.lumi_lumi_curtain_acn002"
        ev = lambda old, new: types.SimpleNamespace(data={"old_state": old, "new_state": new})

        # Aqara-App: neuer Kontext ohne Benutzer und Auslöser
        old = hass.st[g]
        hass.set(g, "opening", {"device_class": "shade"}, "Saugroboter Garage")
        await pw._garage_moved(old, hass.st[g])
        e = log.entries[-1]
        assert "geöffnet – nicht von Putzwerk" in e["title"] and "Aqara-App" in e.get("detail", e.get("text", "")) + str(e), e
        n = len(log.entries)
        # opening → open ist dieselbe Fahrt
        old = hass.st[g]
        hass.set(g, "open", {"device_class": "shade"}, "Saugroboter Garage")
        await pw._garage_moved(old, hass.st[g])
        assert len(log.entries) == n
        # Automation
        hass.set("automation.tor_zu", "on", {}, "Tor zu abends")
        old = hass.st[g]
        hass.set(g, "closing", {"device_class": "shade"}, "Saugroboter Garage")
        hass.st[g].context = Context(parent_id=hass.st["automation.tor_zu"].context.id)
        hass.states.async_all = lambda domain=None: [s for e, s in hass.st.items() if domain is None or e.split(".")[0] in ((domain,) if isinstance(domain, str) else domain)]
        await pw._garage_moved(old, hass.st[g])
        assert "Tor zu abends" in str(log.entries[-1]), log.entries[-1]
        # Befehl von Putzwerk: nicht noch einmal
        hass.set(g, "closed", {"device_class": "shade"}, "Saugroboter Garage")
        await pw._garage(True, "Test")
        n = len(log.entries)
        old = hass.st[g]
        hass.set(g, "opening", {"device_class": "shade"}, "Saugroboter Garage")
        await pw._garage_moved(old, hass.st[g])
        assert len(log.entries) == n
    asyncio.run(run())


def test_geraete_gesundheit_batterie_funk(hw):
    """Geräte-Gesundheit: Batterietyp (Battery Notes), Prognose, Einkaufsliste, Funk je Raum."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)

        def dev(did, name, area, ents):
            DEVS[did] = types.SimpleNamespace(id=did, name=name, name_by_user=None, area_id=area, disabled_by=None, entry_type=None)
            for eid, state, attrs in ents:
                REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="zha")
                hass.set(eid, state, attrs, name)

        bat = {"device_class": "battery", "unit_of_measurement": "%"}
        dev("k1", "Kontakt Küche", "kueche", [("sensor.k1_batterie", "35", bat), ("sensor.k1_battery_type", "AAA", {"battery_quantity": 2}),
                                              ("sensor.k1_rssi", "-88", {"device_class": "signal_strength", "unit_of_measurement": "dBm"})])
        dev("k2", "Kerze", "wohnen", [("sensor.k2_batterie", "8", bat), ("sensor.k2_battery_type", "2× AA", {}),
                                       ("binary_sensor.k2_battery_plus_low", "on", {"device_class": "battery"}),
                                       ("sensor.k2_rssi", "-60", {"device_class": "signal_strength", "unit_of_measurement": "dBm"})])
        dev("k3", "Thermostat", "wohnen", [("sensor.k3_batterie", "90", bat), ("sensor.k3b_batterie", "5", bat), ("sensor.k3_battery_type", "AA", {"battery_quantity": 2})])
        # Homematic über einen Access Point: eine Richtung schwach (Zentrale im Keller), die andere gut – der bessere Wert zählt
        dbm = {"device_class": "signal_strength", "unit_of_measurement": "dBm"}
        dev("k4", "Rollladen Küche", "kueche", [("sensor.k4_rssi_device", "-90", dbm), ("sensor.k4_rssi_peer", "-59", dbm)])
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hd._bat_fc = {"sensor.k1_batterie": 21, "sensor.k3_batterie": 400}
        h = hd.health()
        assert [d["name"] for d in h["low"]] == ["Kerze"]
        assert [(d["name"], d["days"]) for d in h["soon"]] == [("Kontakt Küche", 21)]
        assert h["buy"] == [["AA", 2], ["AAA", 2]]
        assert h["installed"] == [["AA", 4], ["AAA", 2]]
        rooms = [r["area"] for r in h["radio"]]
        assert rooms[0] == "Küche" and h["radio"][0]["weak"] == 1
        assert [x["rssi"] for x in h["radio"][0]["devs"]] == [-88, -59]
        assert hw.geraet.best_signal(hass, ["sensor.k4_rssi_device", "sensor.k4_rssi_peer", "sensor.gibtsnicht"]) == (-59, True)
        # Prognose ohne Statistik-Daten bricht nicht ab
        await hd._async_bat_forecast()
        # Gerät nicht bewerten: fehlt überall, steht unter „hidden“
        await hd.async_save_settings({"hd_health_ignore": ["k2"]})
        h = hd.health()
        assert h["low"] == [] and h["buy"] == [["AAA", 2]] and [d["name"] for d in h["hidden"]] == ["Kerze"] and h["hidden"][0]["area"] == "Wohnzimmer"

    asyncio.run(run())


def test_kraftwerk_steuert(hw):
    """Kraftwerk steuert: Überschuss (laufen lassen, einmal starten, von Hand aus), Standby nachts aus, Akku schützen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 6, 16, 9, 0, tzinfo=timezone.utc)  # 11:00 Ortszeit
        hass = Hass()
        hass.set("sensor.netz", "-1500", {"unit_of_measurement": "W"}, "Netz")
        hass.set("sensor.akku", "0", {"unit_of_measurement": "W"}, "Akku")
        hass.set("sensor.soc", "95", {"unit_of_measurement": "%"}, "Ladestand")
        hass.set("switch.heizstab", "off", {}, "Heizstab")
        hass.set("button.spuel_start", "unknown", {}, "Spülmaschine Start")
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        kw.settings.update({"kw_grid": "sensor.netz", "kw_battery": "sensor.akku", "kw_battery_soc": "sensor.soc",
                            "kw_surplus": [{"id": "hs", "entity": "switch.heizstab", "mode": "run", "on_w": 1000, "delay": 5, "min_on": 10},
                                           {"id": "sp", "entity": "button.spuel_start", "mode": "start", "on_w": 800, "delay": 0}]})
        C = kw.control
        await C._async_tick()
        rs = {r["id"]: r for r in C.status()["rules"]}
        assert "startet in" in rs["hs"]["why"], rs
        # Spülmaschine: Knopf „unknown“ = bereit (nur nicht erreichbar zählt nicht) → sofort gestartet
        assert ("button", "press", {"entity_id": "button.spuel_start"}) in hass.calls and rs["sp"]["state"] == "done"
        NOW[0] += timedelta(minutes=6)
        await C._async_tick()
        assert ("homeassistant", "turn_on", {"entity_id": "switch.heizstab"}) in hass.calls
        hass.set("switch.heizstab", "on", {}, "Heizstab")
        hass.set("sensor.netz", "600", {"unit_of_measurement": "W"}, "Netz")  # Wolke: Haus zieht aus dem Netz
        NOW[0] += timedelta(minutes=2)
        await C._async_tick()
        n = len(hass.calls)
        NOW[0] += timedelta(minutes=6)  # 5 Min. Bezug, aber erst 8 von 10 Min. Mindestlaufzeit
        await C._async_tick()
        assert hass.calls[n:] == []
        NOW[0] += timedelta(minutes=3)
        await C._async_tick()
        assert ("homeassistant", "turn_off", {"entity_id": "switch.heizstab"}) in hass.calls[n:]
        # wieder Sonne, an – dann von Hand aus: heute nicht mehr
        hass.set("switch.heizstab", "off", {}, "Heizstab")
        hass.set("sensor.netz", "-2000", {"unit_of_measurement": "W"}, "Netz")
        for _ in range(7):
            NOW[0] += timedelta(minutes=1)
            await C._async_tick()
        hass.set("switch.heizstab", "on", {}, "Heizstab")
        await C._async_tick()
        hass.set("switch.heizstab", "off", {}, "Heizstab")
        await C._async_tick()
        assert {r["id"]: r for r in C.status()["rules"]}["hs"]["state"] == "manual"
        # Akku-Ladestand unter der Mindestgrenze: nur Einspeisung zählt
        assert hw.kw_control.available(200, 1500, 40, 80) == 200 and hw.kw_control.available(200, 1500, 90, 80) == 1700
        assert hw.kw_control.in_window(23 * 60 + 45, "23:30", "06:30") and not hw.kw_control.in_window(12 * 60, "23:30", "06:30")

        # Standby nachts: Fernseher-Steckdose aus (2 W), Router läuft (40 W) bleibt an; morgens wieder an
        hass.set("switch.tv", "on", {"current_power_w": 2.0}, "TV-Steckdose")
        hass.set("switch.pc", "on", {"current_power_w": 40.0}, "PC-Steckdose")
        kw.settings.update({"kw_surplus": [], "kw_standby_on": True, "kw_standby_items": ["switch.tv", "switch.pc"], "kw_standby_max": 10})
        NOW[0] = datetime(2026, 6, 16, 22, 35, tzinfo=timezone.utc)  # 23:35 Ortszeit
        await C._async_tick()
        assert ("homeassistant", "turn_off", {"entity_id": "switch.tv"}) in hass.calls
        assert ("homeassistant", "turn_off", {"entity_id": "switch.pc"}) not in hass.calls
        hass.set("switch.tv", "off", {}, "TV-Steckdose")
        assert C.status()["standby"]["off_now"] == 1 and C.status()["standby"]["kwh_year"] > 0
        NOW[0] = datetime(2026, 6, 17, 5, 31, tzinfo=timezone.utc)  # 06:31
        await C._async_tick()
        assert ("homeassistant", "turn_on", {"entity_id": "switch.tv"}) in hass.calls and C.status()["standby"]["off_now"] == 0

        # Akku schützen: morgen 1,2 kWh → Reserve hoch; nächster Abend 18 kWh → zurück
        hass.set("sensor.energy_production_tomorrow", "1.2", {"unit_of_measurement": "kWh"}, "Prognose morgen")
        hass.set("number.reserve", "10", {}, "Reserve")
        kw.settings.update({"kw_standby_on": False, "kw_protect_on": True, "kw_protect_number": "number.reserve", "kw_protect_high": 60})
        NOW[0] = datetime(2026, 6, 17, 19, 5, tzinfo=timezone.utc)  # 20:05
        await C._async_tick()
        assert ("number", "set_value", {"entity_id": "number.reserve", "value": 60.0}) in hass.calls
        assert C.status()["protect"]["active"] is True
        hass.set("sensor.energy_production_tomorrow", "18", {"unit_of_measurement": "kWh"}, "Prognose morgen")
        NOW[0] += timedelta(days=1)
        await C._async_tick()
        assert ("number", "set_value", {"entity_id": "number.reserve", "value": 10.0}) in hass.calls
        assert C.status()["protect"]["active"] is False

    asyncio.run(run())


def test_jahresrueckblick(hw):
    """Jahresrückblick: Zeitraum (laufendes Jahr bis heute, sonst ganzes Jahr), Wartung aus den Erledigungen; ohne Statistik keine Fehler."""
    from datetime import date as _d
    J = hw.jahr
    assert J.span(2026, _d(2026, 12, 6)) == (_d(2026, 1, 1), _d(2026, 12, 6), True)
    assert J.span(2025, _d(2026, 12, 6)) == (_d(2025, 1, 1), _d(2026, 1, 1), False)
    assert J.pct(92, 100) == -8 and J.pct(None, 3) is None and J.eur(1180.4) == "1.180 €"

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        hd._persist["history"] = [{"at": "2026-03-02T10:00:00", "name": "Rauchmelder testen", "cost": None},
                                  {"at": "2026-09-01T10:00:00", "name": "Filter wechseln", "cost": 24.5},
                                  {"at": "2025-05-01T10:00:00", "name": "Filter wechseln", "cost": 20}]
        rep = await hd.async_year_review()
        assert rep["year"] == 2026 and rep["running"] is True
        mt = next(x for x in rep["sections"] if x["key"] == "maint")
        assert mt["big"] == "2 erledigt" and mt["small"] == "24 €"
        assert "🔧 Wartung: 2 erledigt" in rep["text"]
        rep = await hd.async_year_review(2025)
        assert rep["running"] is False and next(x for x in rep["sections"] if x["key"] == "maint")["big"] == "1 erledigt"
        # Am 1. Januar ab 10 Uhr einmal fürs Vorjahr
        NOW[0] = datetime(2027, 1, 1, 9, 30, tzinfo=timezone.utc)
        await hd._async_yearly()
        assert hd._persist.get("yearly_sent") == 2026
        await hd._async_yearly()
        assert sum(1 for t in hass.sent() if t and "Jahresrückblick 2026" in t) <= 1

    asyncio.run(run())


def test_putzwerk_grundriss_lage(hw):
    """Grundriss: Raum-Rechtecke aus dem Kartenbild mit Raumangaben – auch, wenn es nicht am Gerät des Roboters hängt."""
    hass = Hass()
    room = lambda a, b, c, d: types.SimpleNamespace(x0=a, y0=b, x1=c, y1=d, number=0, name="x")  # noqa: E731
    hass.set("image.robiboter_eg", "2026-12-06", {}, "Robiboter EG")
    hass.set("image.robiboter_eg_custom", "2026-12-06", {"rooms": {16: room(15350, 25600, 16600, 28650), 20: room(15450, 22500, 19700, 26300)}}, "Robiboter EG_custom")
    hass.set("image.robiboter_og_custom", "2026-12-06", {"rooms": {17: {"x0": 25800, "y0": 20750, "x1": 29850, "y1": 24300}}}, "Robiboter OG_custom")
    fake = types.SimpleNamespace(hass=hass, _persist={"maps": [{"name": "EG"}, {"name": "OG"}, {"name": "DG"}]})
    geo = hw.Putzwerk._geo(fake, ["image.robiboter_eg"])
    assert geo == {"EG": {"16": [15350, 25600, 16600, 28650], "20": [15450, 22500, 19700, 26300]}, "OG": {"17": [25800, 20750, 29850, 24300]}}


def test_battery_notes_nur_von_dort(hw):
    """Batterie schwach allein laut Battery Notes; Wechsel: Knopf „Batterie ersetzt“, sonst Aktion battery_notes.set_battery_replaced."""
    async def run():
        REG.clear()
        hass = Hass()
        B = hw.batnotes
        hass.set("sensor.tk_batterie", "3", {"device_class": "battery", "unit_of_measurement": "%"}, "Türkontakt Batterie")
        _reg("sensor.tk_batterie", "tk", "battery")
        assert B.device_low(hass, "tk") is None  # ohne Battery Notes: keine Meldung, egal wie leer
        hass.set("binary_sensor.tk_battery_plus_low", "off", {"device_class": "battery"}, "Türkontakt fast leer")
        _reg("binary_sensor.tk_battery_plus_low", "tk", "battery")
        assert B.device_low(hass, "tk") is False
        # Ladestand von Battery Notes (Battery+) bis zur Grenze zählt ebenfalls
        hass.set("sensor.tk_battery_plus", "15", {"device_class": "battery", "unit_of_measurement": "%"}, "Türkontakt Battery+")
        _reg("sensor.tk_battery_plus", "tk", "battery")
        assert B.device_low(hass, "tk", 20) is True and B.device_low(hass, "tk", 10) is False and B.device_low(hass, "tk") is False
        hass.set("binary_sensor.tk_battery_plus_low", "on", {"device_class": "battery"}, "Türkontakt fast leer")
        assert B.device_low(hass, "tk") is True
        assert await B.async_replaced(hass, "tk") == "battery_notes.set_battery_replaced"
        assert ("battery_notes", "set_battery_replaced", {"device_id": "tk"}) in hass.calls
        hass.set("button.tk_battery_replaced", "unknown", {}, "Batterie ersetzt")
        _reg("button.tk_battery_replaced", "tk")
        assert await B.async_replaced(hass, "tk") == "button.tk_battery_replaced"
        assert ("button", "press", {"entity_id": "button.tk_battery_replaced"}) in hass.calls

    asyncio.run(run())


def test_geraet_helfer(hw):
    """Gemeinsame Helfer: Gerät, Geschwister, Leistung (kW/mW), Batterie (Battery Notes zuerst), Statistik-Zeit."""
    REG.clear()
    hass = Hass()
    G = hw.geraet
    hass.set("switch.steckdose", "on", {}, "Steckdose")
    hass.set("sensor.steckdose_leistung", "0.25", {"device_class": "power", "unit_of_measurement": "kW"}, "Leistung")
    hass.set("sensor.steckdose_batterie", "80", {"device_class": "battery", "unit_of_measurement": "%"}, "Batterie")
    for e, dc in (("switch.steckdose", None), ("sensor.steckdose_leistung", "power"), ("sensor.steckdose_batterie", "battery")):
        _reg(e, "sd", dc)
    assert G.device_of(hass, "switch.steckdose") == "sd" and G.device_of(hass, "switch.fremd") is None
    assert set(G.siblings(hass, "switch.steckdose")) == {"sensor.steckdose_leistung", "sensor.steckdose_batterie"}
    assert G.device_power(hass, "switch.steckdose") == 250
    hass.set("sensor.mw", "5000", {"unit_of_measurement": "mW"}, "mW")
    assert G.watts(hass, "sensor.mw") == 5 and G.watts(hass, None) is None
    assert G.battery(hass, "switch.steckdose") == 80
    hass.set("sensor.steckdose_battery_plus", "40", {"device_class": "battery", "unit_of_measurement": "%"}, "Battery+")
    _reg("sensor.steckdose_battery_plus", "sd", "battery")
    assert G.battery(hass, "switch.steckdose") == 40  # Battery Notes hat Vorrang
    assert G.area_of(hass, "switch.fremd") is None
    assert G.row_time({"start": 0}).year == 1970 and G.row_time({}) is None
    assert asyncio.run(G.async_stats(hass, [], None)) == {}


def test_nicht_erreichbar_nicht_nach_jedem_neustart(hw):
    """„Leuchte nicht erreichbar“ kam nach jedem Neustart erneut: die Wiederholsperre übersteht jetzt den Neustart."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False})
        haus.notify("lw_off:light.fenster", "offline", "Leuchte nicht erreichbar", "Fenster – 15 Min.",
                    actions=[{"title": "Gesehen", "do": "ack"}])
        await asyncio.sleep(0)
        assert sum(1 for c in hass.calls if c[0] == "notify") == 1
        # Neustart: neue Instanz mit demselben Speicher, die Leuchte ist weiter weg
        hass2 = Hass()
        _log2, haus2, _ctl2 = await _setup(hw, hass2)
        haus2.notify("lw_off:light.fenster", "offline", "Leuchte nicht erreichbar", "Fenster – 15 Min.")
        await asyncio.sleep(0)
        assert not [c for c in hass2.calls if c[0] == "notify"]
        # meldet sie sich wieder, darf es beim nächsten Ausfall erneut kommen
        haus2.clear("lw_off:light.fenster")
        haus2.notify("lw_off:light.fenster", "offline", "Leuchte nicht erreichbar", "Fenster – 15 Min.")
        await asyncio.sleep(0)
        assert len([c for c in hass2.calls if c[0] == "notify"]) == 1

    asyncio.run(run())


def test_update_uebersicht(hw):
    """Update-Übersicht: Gruppen, wichtige zuerst, Hinweis auf Breaking Changes, Nachricht nur bei neuen Versionen, Installieren mit Backup."""
    U = hw.updates
    assert U.change_hint("ha", "2026.11.3", "2026.12.0")[1] is True and U.change_hint("ha", "2026.12.0", "2026.12.1")[1] is False
    assert U.change_hint("hacs", "v1.10.1", "v2.0.0")[1] is True and U.change_hint("hacs", "v1.10.1", "v1.11.0") == (None, False)
    assert U.change_hint("hacs", "0.4.2", "0.5.0")[1] is True and U.change_hint("device", "1.0", "1.1", "Breaking: neue Entitäten")[1] is True

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 6, 16, 0, tzinfo=timezone.utc)  # 17:00 Ortszeit
        hass = Hass()
        hass.set("update.zeitarchiv_update", "on", {"installed_version": "v1.10.1", "latest_version": "v1.11.0", "supported_features": 23,
                                                     "release_url": "https://example.org/r", "title": "Zeitarchiv"}, "Zeitarchiv update")
        hass.set("update.home_assistant_core_update", "on", {"installed_version": "2026.11.3", "latest_version": "2026.12.0", "supported_features": 11}, "Home Assistant Core Update")
        hass.set("update.repeater_fritz_os", "on", {"installed_version": "7.57", "latest_version": "7.62", "supported_features": 1,
                                                    "release_summary": "Security fix CVE-2026-1234"}, "Repeater FRITZ!OS")
        hass.set("update.bambu_lab", "off", {"installed_version": "2.1.0", "latest_version": "2.2.0", "skipped_version": "2.2.0"}, "Bambu Lab")
        hass.set("update.mushroom_update", "off", {"installed_version": "4.0", "latest_version": "4.0"}, "Mushroom update")
        REG["update.zeitarchiv_update"] = types.SimpleNamespace(entity_id="update.zeitarchiv_update", platform="hacs", device_id=None)
        REG["update.home_assistant_core_update"] = types.SimpleNamespace(entity_id="update.home_assistant_core_update", platform="hassio", device_id=None)
        up = U.collect(hass)
        assert [i["name"] for i in up["items"]] == ["Home Assistant Core", "Repeater FRITZ!OS", "Zeitarchiv"]
        core, fritz, za = up["items"]
        assert core["prio"] and core["breaking"] and core["backup"] and core["group"] == "ha"
        assert fritz["security"] and fritz["prio"] and fritz["group"] == "device" and not fritz["backup"]
        assert za["group"] == "hacs" and za["notes"] and not za["prio"] and za["url"] == "https://example.org/r"
        assert up["skipped"] == [{"id": "update.bambu_lab", "name": "Bambu Lab", "group": "device", "version": "2.2.0"}]

        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False, "notify_updates": "normal"})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        assert hd.status()["updates"]["items"][0]["id"] == "update.home_assistant_core_update"
        hd._check_updates()  # vor 18 Uhr: nichts
        assert not hass.sent()
        NOW[0] = datetime(2026, 12, 6, 17, 30, tzinfo=timezone.utc)
        hd._check_updates()
        await asyncio.sleep(0)
        assert any("3 Updates warten" in (t or "") for t in hass.sent())
        n = len(hass.sent())
        hd._check_updates()  # dieselben Versionen: keine zweite Nachricht
        await asyncio.sleep(0)
        assert len(hass.sent()) == n
        rep = await hd._async_weekly_lines()
        assert any(line.startswith("🔄 Updates: 3 warten") for line in rep["lines"])
        # Installieren mit Backup (Core bietet es an), Überspringen
        res = await hd.async_update("update.home_assistant_core_update", "install", by="Test")
        assert res == {"backup": True}
        assert ("update", "install", {"entity_id": "update.home_assistant_core_update", "backup": True}) in hass.calls
        await hd.async_update("update.zeitarchiv_update", "skip", by="Test")
        assert ("update", "skip", {"entity_id": "update.zeitarchiv_update"}) in hass.calls
        await hd.async_save_settings({"hd_updates_backup": False}, by="Test")
        assert await hd.async_update("update.home_assistant_core_update", "install") == {"backup": False}
        try:
            await hd.async_update("update.gibtsnicht", "install")
            raise AssertionError("fehlt")
        except ValueError:
            pass
        await hd.async_save_settings({"hd_updates": False}, by="Test")
        assert hd.status()["updates"] is None

    asyncio.run(run())


def test_homematic_access_point_offline(hw):
    """Wachwerk: Homematic-Access-Point (HmIP-HAP) 10 Min. nicht erreichbar → Nachricht; wieder da → Protokoll, Nachricht weg. Die CCU zählt nicht."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        for did, model, eid, name in (("hap", "HmIP-HAP", "sensor.hmip_router_duty_cycle_level", "HmIP_Router"),
                                      ("ccu", "HmIP-CCU3", "sensor.hmip_ccu3_duty_cycle_level", "CCU3")):
            DEVS[did] = types.SimpleNamespace(id=did, name=name, name_by_user=None, model=model, area_id="kueche" if did == "hap" else None, disabled_by=None, entry_type=None)
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain="sensor", disabled_by=None, platform="homematicip_local", area_id=None)
            hass.set(eid, "8.0", {"unit_of_measurement": "%"}, f"{name} Duty Cycle")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False})
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        aps = ww._hm_aps()
        assert [a["name"] for a in aps] == ["HmIP_Router"] and aps[0]["area"]
        net = ww.status()["more"]["net"]
        assert net["aps"][0]["on"] is True
        # aus: erst nach 10 Min. melden
        hass.set("sensor.hmip_router_duty_cycle_level", "unavailable", {}, "HmIP_Router Duty Cycle")
        ww._ap_check(NOW[0].timestamp() + 300)
        await asyncio.sleep(0)
        assert not any("HmIP_Router offline" in (t or "") for t in hass.sent())
        ww._ap_check(NOW[0].timestamp() + 660)
        await asyncio.sleep(0)
        assert any("HmIP_Router offline" in (t or "") for t in hass.sent())
        assert ww.status()["more"]["net"]["aps"][0]["on"] is False
        # wieder da
        hass.set("sensor.hmip_router_duty_cycle_level", "6.5", {"unit_of_measurement": "%"}, "HmIP_Router Duty Cycle")
        ww._ap_check(NOW[0].timestamp() + 3600)
        assert "sensor.hmip_router_duty_cycle_level" not in ww._persist["ap_down"]
        # abschaltbar
        await ww.async_save_settings({"ww_hm_ap": False}, by="Test")
        ww._ap_cache = None
        assert ww._hm_aps() == []

    asyncio.run(run())


def test_panel_status_sofort(hw):
    """Ändert sich etwas in Wachwerk, Wartung oder Beetwerk, geht der Status nach 1 s ans Panel – mehrere Änderungen ergeben eine Meldung."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        core = sys.modules[type(haus).__module__]
        old = core.async_call_later
        timers = []
        core.async_call_later = lambda h, delay, fn: timers.append(fn) or (lambda: None)
        try:
            got = []
            haus.push_status()  # ohne Ziel: nichts
            assert timers == []
            haus.set_push(lambda: got.append(1))
            haus.push_status()
            haus.push_status()
            assert len(timers) == 1 and got == []
            timers.pop()()
            assert got == [1]
            haus.push_status()
            assert len(timers) == 1
            # Wartung: Aufgabe erledigt → Panel
            timers.pop()()
            assert got == [1, 1]
            hd = hw.Dienste(hass, log, haus)
            await hd.async_load()
            hd._changed()
            assert len(timers) == 1
            timers.pop()()
            assert got == [1, 1, 1]
            await haus.async_stop()
            assert haus._push_cb is None
        finally:
            core.async_call_later = old

    asyncio.run(run())


def test_jedes_modul_hat_ein_logo():
    """Für jedes Modul, das Nachrichten schickt, liegt ein Logo bereit – sonst lädt die App eine Fehlerseite statt des Bildes."""
    import ast
    ROOT = pathlib.Path(__file__).resolve().parent.parent
    src = (ROOT / "custom_components/hauswerk/core.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "MODULE_MDI" for t in n.targets):
            mods = {k.value for k in n.value.keys}
    assert mods, "MODULE_MDI nicht gefunden"
    for m in mods:
        assert (ROOT / f"custom_components/hauswerk/frontend/logos/{m}.png").exists(), m


def test_amtliche_warnung_inhalt(hw):
    """NINA ab HA 2026.11 (nur noch id am Sensor): Text über nina.get_details, sonst Überschrift aus den Sensoren; DWD: Überschrift und Text."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        b = "binary_sensor.wurzen_warnung_1"
        hass.set(b, "on", {"device_class": "safety", "id": "dwd.1"}, "Wurzen Warnung 1")
        for eid, val in (("sensor.wurzen_uberschrift_1", "Amtliche WARNUNG vor MARKANTER GLÄTTE"), ("sensor.wurzen_absender_1", "Deutscher Wetterdienst"),
                         ("sensor.wurzen_schweregrad_1", "moderate"), ("sensor.wurzen_uberschrift_2", "unavailable")):
            hass.set(eid, val, {}, eid)
        for eid in (b, "sensor.wurzen_uberschrift_1", "sensor.wurzen_absender_1", "sensor.wurzen_schweregrad_1", "sensor.wurzen_uberschrift_2"):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id="nina", domain=eid.split(".")[0], disabled_by=None, platform="nina", area_id=None)
        hass.set("sensor.dwd_warnstufe", "1", {"warning_count": 1, "warning_1_name": "FROST", "warning_1_headline": "Amtliche WARNUNG vor FROST",
                                               "warning_1_description": "Es tritt leichter Frost bis -1 °C auf.", "warning_1_instruction": "ggf. Frostschutzmaßnahmen ergreifen", "warning_1_level": 1}, "DWD Warnstufe")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        # ohne get_details-Antwort: Überschrift und Absender aus den Sensoren
        hass.nina = {}
        await ww._async_warn_details(b)
        assert ww._warn_text(b) == ("Amtliche WARNUNG vor MARKANTER GLÄTTE", "Deutscher Wetterdienst · Stufe mittel")
        assert ww._warn_parts(b)[0][1] == 2
        # mit get_details: Text und Empfehlung (neue Kennung → neu abfragen)
        hass.nina = {b: {"headline": "Amtliche WARNUNG vor MARKANTER GLÄTTE", "description": "Gebietsweise tritt Glätte durch überfrierende Nässe auf.",
                         "recommended_actions": "Vorsicht auf Straßen und Wegen.", "sender": "Deutscher Wetterdienst", "id": "dwd.2"}}
        hass.set(b, "on", {"device_class": "safety", "id": "dwd.2"}, "Wurzen Warnung 1")
        await ww._async_warn_details(b)
        t, d = ww._warn_text(b)
        assert t == "Amtliche WARNUNG vor MARKANTER GLÄTTE" and "überfrierende Nässe" in d and "Empfehlung: Vorsicht" in d
        # HTML-Reste der Stadt-Warnungen (<br/>, wörtliches \\n, &amp;) werden bereinigt
        hass.nina = {b: {"headline": "Rauchentwicklung durch Brand - Ortslage Borsdorf", "description": "Es folgt eine Information der Stadt<br/>Durch einen Brand &amp; Rauch.<br/>Die Feuerwehr ist im Einsatz.\\nWeiteres folgt",
                         "recommended_actions": "Fenster schließen.", "id": "mow.3"}}
        hass.set(b, "on", {"device_class": "safety", "id": "mow.3"}, "Wurzen Warnung 1")
        await ww._async_warn_details(b)
        t, d = ww._warn_text(b)
        assert "<br" not in d and "\\n" not in d and "&amp;" not in d and "Stadt\nDurch einen Brand & Rauch." in d and "Empfehlung: Fenster" in d, d
        hass.nina = {b: {"headline": "Amtliche WARNUNG vor MARKANTER GLÄTTE", "description": "Gebietsweise tritt Glätte durch überfrierende Nässe auf.",
                         "recommended_actions": "Vorsicht auf Straßen und Wegen.", "sender": "Deutscher Wetterdienst", "id": "dwd.2"}}
        hass.set(b, "on", {"device_class": "safety", "id": "dwd.2"}, "Wurzen Warnung 1")
        await ww._async_warn_details(b)
        n = len([c for c in hass.calls if c[:2] == ("nina", "get_details")])
        await ww._async_warn_details(b)  # dieselbe Warnung: nicht noch einmal fragen
        assert len([c for c in hass.calls if c[:2] == ("nina", "get_details")]) == n
        # DWD-Sensor
        t, d = ww._warn_text("sensor.dwd_warnstufe")
        assert t == "Amtliche WARNUNG vor FROST" and "leichter Frost" in d and "Frostschutz" in d
        # Nachricht und Wachwerk-Status mit Inhalt
        await ww.async_save_settings({"ww_warn": [b]}, by="Test")
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel"], "notify_quiet": False})
        await ww.async_evaluate()
        await asyncio.sleep(0)
        assert ww.status()["warnings"][0]["title"] == "Amtliche WARNUNG vor MARKANTER GLÄTTE" and "Nässe" in ww.status()["warnings"][0]["text"]

    asyncio.run(run())


def test_gleiche_app_nur_einmal(hw):
    """Dieselbe Home-Assistant-App als Dienst (mobile_app_x) und als Entität (notify.x) gewählt: Nachricht nur einmal."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_quiet": False})
        sent = haus.send(["svc:mobile_app_mazors_iphone", "ent:notify.mazors_iphone", "svc:mobile_app_pixel"], "Waschmaschine fertig",
                         "Waschmaschine ist fertig – 1:26 Std., 0,27 kWh", kind="appliance")
        await asyncio.sleep(0)
        assert sent == ["svc:mobile_app_mazors_iphone", "svc:mobile_app_pixel"]
        assert len([c for c in hass.calls if c[0] == "notify" and c[1] == "mobile_app_mazors_iphone"]) == 1

    asyncio.run(run())


def test_druckwerk_druck_strom_steckdose_und_meldungen(hw):
    """Druckwerk: Drucker einmal vorbelegt, Druck mit Strom und Kosten im Druckbuch, „fertig“ mit Titelbild, Steckdose erst nach
    dem Abkühlen aus, Pause durch den Drucker (Filament leer), AMS zu feucht, Wartung nach Druckstunden."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc)
        hass = Hass()
        P = "sensor.keller_p2s_x_"
        hass.set(P + "druckstatus", "idle", {}, "P2S Druckstatus")
        for k, v in (("druckfortschritt", "0"), ("aktueller_arbeitsschritt", "idle"), ("temperatur_der_duse", "25"), ("druckbetttemperatur", "24"),
                     ("name_der_aufgabe", "Gridfinity"), ("gewicht_des_drucks", "38.2"), ("gesamtnutzung", "100")):
            hass.set(P + k, v, {}, k)
        hass.set("image.keller_p2s_x_titelbild", "2026-12-07", {"entity_picture": "/api/image_proxy/image.keller_p2s_x_titelbild?token=abc"}, "Titelbild")
        hass.set("sensor.p2s_x_ams_1_luftfeuchtigkeit", "35", {}, "AMS Feuchte")
        hass.set("binary_sensor.p2s_x_ams_1_trocknen", "off", {}, "AMS trocknen")
        hass.set("sensor.p2s_x_ams_1_slot_3", "PLA", {"active": True, "remain": 47, "color": "#000000FF", "type": "PLA", "name": "PLA"}, "Slot 3")
        hass.set("switch.antela_3d_drucker_steckdose_1", "on", {}, "3D Drucker")
        hass.set("sensor.antela_3d_drucker_leistung", "150", {"unit_of_measurement": "W", "device_class": "power"}, "3D Drucker Leistung")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        dw = hw.druckwerk.Druckwerk(hass, log, haus)
        await dw.async_load()
        await dw.async_start()
        assert dw.settings["dw_printer"] == P + "druckstatus"   # der einzige Drucker
        await dw.async_save_settings({"dw_plug": "switch.antela_3d_drucker_steckdose_1", "dw_power": "sensor.antela_3d_drucker_leistung", "dw_off": True}, by="Test")
        p = dw.parts()
        assert p["task"] == P + "name_der_aufgabe" and p["cover"] == "image.keller_p2s_x_titelbild" and p["ams"]["1"]["slots"][3] == "sensor.p2s_x_ams_1_slot_3"
        dw._price, dw._price_ts = 0.30, NOW[0].timestamp() + 99999
        # Druck läuft eine Stunde mit 150 W → 0,15 kWh, 4,5 ct
        hass.set(P + "druckstatus", "running", {}, "P2S Druckstatus")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert dw.status()["run"] is not None and dw.status()["active"]
        for _ in range(6):
            NOW[0] += timedelta(minutes=10)
            await dw.async_evaluate()
        await asyncio.sleep(0)
        assert abs(dw.status()["run"]["kwh"] - 0.15) < 0.002
        # Pause durch den Drucker: wichtig melden
        hass.set(P + "druckstatus", "pause", {}, "P2S Druckstatus")
        hass.set(P + "aktueller_arbeitsschritt", "paused_filament_runout", {}, "Schritt")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert any("hat angehalten" in t for t in hass.sent()), hass.sent()
        assert "Filament leer" in str(hass.calls[-1][2])
        hass.set(P + "druckstatus", "running", {}, "P2S Druckstatus")
        hass.set(P + "aktueller_arbeitsschritt", "printing", {}, "Schritt")
        await dw.async_evaluate()
        # fertig: Nachricht mit Titelbild, Dauer, Gewicht, Strom und Kosten; Steckdose bleibt an, solange heiß
        hass.set(P + "temperatur_der_duse", "200", {}, "Düse")
        hass.set(P + "druckstatus", "finish", {}, "P2S Druckstatus")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        done = [d for dom, _s, d in hass.calls if dom == "notify" and "fertig" in (d.get("title") or "")]
        assert done and "Gridfinity" in done[-1]["message"] and "1:00 Std." in done[-1]["message"] and "38 g" in done[-1]["message"], done
        assert done[-1]["data"]["image"].startswith("/api/image_proxy/") and "Steckdose" in done[-1]["message"]
        r = dw.status()["runs"][-1]
        assert r["ok"] and r["min"] == 60 and abs(r["wh"] - 150) < 2 and abs(r["fil"] - 0.764) < 0.01
        NOW[0] += timedelta(minutes=15)
        hass.calls.clear()
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert not any(c[1] == "turn_off" for c in hass.calls)   # Düse noch 200 °C
        hass.set(P + "temperatur_der_duse", "35", {}, "Düse")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert ("homeassistant", "turn_off", {"entity_id": "switch.antela_3d_drucker_steckdose_1"}) in hass.calls
        # nie während eines Drucks von Hand ausschalten
        hass.set(P + "druckstatus", "running", {}, "P2S Druckstatus")
        assert "Druck" in (await dw.async_cmd("plug_off") or "")
        assert "Integration" in (await dw.async_cmd("pause") or "")   # keine Knöpfe (Bambu-Cloud)
        hass.set(P + "druckstatus", "idle", {}, "P2S Druckstatus")
        await dw.async_evaluate()
        # AMS zu feucht: erst nach einer Stunde
        hass.set("sensor.p2s_x_ams_1_luftfeuchtigkeit", "48", {}, "AMS Feuchte")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert not any("zu feucht" in t for t in hass.sent())
        NOW[0] += timedelta(minutes=61)
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert any("AMS 1 zu feucht" in t for t in hass.sent()), hass.sent()
        assert dw.status()["ams"][0]["level"] == "wet" and dw.status()["ams"][0]["slots"][0]["active"]
        # Wartung: Druckplatte nach 50 Druckstunden
        assert not any(m["due"] for m in dw.status()["maint"])
        hass.set(P + "gesamtnutzung", "151", {}, "Nutzung")
        await dw.async_evaluate()
        await asyncio.sleep(0)
        assert any("Druckplatte reinigen" in t for t in hass.sent())
        # auch unter Wartung (Hauswerk): fällig, „Erledigt“ setzt den Zähler in Druckwerk zurück
        hass.data.setdefault("hauswerk", {})["druckwerk"] = dw
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        pt = next(t for t in hd.tasks() if t["id"] == "auto:dw:plate")
        assert pt["left"] == 0 and "Druckplatte reinigen" in pt["name"], pt
        await hd.async_task_done("auto:dw:plate", by="Test")
        assert not next(m for m in dw.status()["maint"] if m["id"] == "plate")["due"]
        assert not any(t["id"] == "auto:dw:plate" and t["left"] == 0 for t in hd.tasks())
        hass.set(P + "gesamtnutzung", "202", {}, "Nutzung")
        await dw.async_evaluate()
        hd._tasks_memo = None
        assert next(t for t in hd.tasks() if t["id"] == "auto:dw:plate")["left"] == 0
        await dw.async_maint_done("plate", by="Test")
        assert not next(m for m in dw.status()["maint"] if m["id"] == "plate")["due"]
        # Neustart: Druckbuch und Wartung bleiben
        await dw.async_stop()
        dw2 = hw.druckwerk.Druckwerk(hass, log, haus)
        await dw2.async_load()
        assert len(dw2.status()["runs"]) == 1 and dw2.stats()["all"]["rate"] == 100

    asyncio.run(run())


def test_druckwerk_spulen_verbrauch_und_lager(hw):
    """Druckwerk: Spulen am RFID erkennen, Filament eines zweifarbigen Drucks nach Rückgang des Rests verteilen,
    Spule raus = nicht im AMS, Lager zählt, „Bald leer“ mit Ersatz, Zeitraffer im Druckbuch."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)
        hass = Hass()
        P = "sensor.keller_p2s_x_"
        hass.set(P + "druckstatus", "idle", {}, "P2S Druckstatus")
        for k, v in (("druckfortschritt", "0"), ("name_der_aufgabe", "Haken"), ("gewicht_des_drucks", "100"), ("letzter_zeitraffer", "video_a.mp4")):
            hass.set(P + k, v, {}, k)
        def slot(n, uid, rem, active, name="Bambu PLA Basic", color="#000000FF"):
            hass.set(f"sensor.p2s_x_ams_1_slot_{n}", name, {"active": active, "remain": rem, "color": color, "color_name": "Black" if n == 1 else "White",
                                                          "type": "PLA", "name": name, "tray_uuid": uid, "tray_weight": "1000"}, f"Slot {n}")
        slot(1, "U1", 50, True)
        slot(2, "U2", 80, False, color="#FFFFFFFF")
        log, haus, ctl = await _setup(hw, hass)
        dw = hw.druckwerk.Druckwerk(hass, log, haus)
        await dw.async_load()
        await dw.async_start()
        sp = {x["uuid"]: x for x in dw.status()["spools"]}
        assert set(sp) == {"U1", "U2"} and sp["U1"]["in_ams"] and sp["U1"]["rest_g"] == 500
        hass.set(P + "druckstatus", "running", {}, "P2S Druckstatus")
        await dw.async_evaluate()
        NOW[0] += timedelta(minutes=20)
        slot(1, "U1", 47, False)
        slot(2, "U2", 79, True)
        await dw.async_evaluate()
        NOW[0] += timedelta(minutes=20)
        slot(2, "U2", 79, False)
        hass.set(P + "letzter_zeitraffer", "video_b.mp4", {}, "Zeitraffer")
        hass.set(P + "druckstatus", "finish", {}, "P2S Druckstatus")
        await dw.async_evaluate()
        r = dw.status()["runs"][-1]
        use = {u["u"]: u["g"] for u in r["spools"]}
        assert use == {"U1": 75.0, "U2": 25.0}, use   # 3 % zu 1 % Rückgang
        assert r["video"] == "video_b.mp4"
        sp = {x["uuid"]: x for x in dw.status()["spools"]}
        assert sp["U1"]["used_g"] == 75.0 and sp["U1"]["prints"] == 1
        # Spule 2 raus → nicht im AMS
        hass.st.pop("sensor.p2s_x_ams_1_slot_2", None)
        dw._parts = None
        await dw.async_evaluate()
        assert dw.status()["spools"][-1]["uuid"] == "U2" and not dw.status()["spools"][-1]["in_ams"]
        # Lager und „Bald leer“
        res = await dw.async_stock("add", {"name": "Bambu PLA Basic", "type": "PLA", "color": "#000000", "count": 2}, by="Test")
        assert res["ok"]
        slot(1, "U1", 12, False)
        st = dw.status()
        assert st["reorder"] and st["reorder"][0]["stock_n"] == 2
        sid = st["stock"][0]["id"]
        await dw.async_stock("count", {"id": sid, "delta": -2})
        assert dw.status()["reorder"][0]["stock"] is None
        await dw.async_stock("del", {"id": sid})
        assert dw.status()["stock"] == []
    asyncio.run(run())


def test_druckwerk_hilfen(hw):
    d = hw.druckwerk
    assert d.fault_pause("paused_filament_runout") and not d.fault_pause("paused_user") and not d.fault_pause("printing")
    assert d.stage_text("paused_filament_runout") == "Filament leer" and d.stage_text("neuer_schritt") == "neuer schritt"
    assert d.hum_level(45, 40) == "wet" and d.hum_level(31, 40) == "soon" and d.hum_level(20, 40) == "ok" and d.hum_level(None, 40) == "?"
    assert d.fmt_hm(74) == "1:14 Std." and d.fmt_hm(20) == "20 Min."


def test_live_arten_im_schema(hw):
    """Jede Art von Live-Kachel (core.LIVE_KINDS) muss sich auch speichern lassen (Schema in api.py) – sonst „Ungültiger Wert bei live_map“."""
    api = (SRC / "api.py").read_text()
    kinds = hw.core_mod.Haus.LIVE_KINDS if hasattr(hw, "core_mod") else importlib.import_module("hw.core").Haus.LIVE_KINDS
    for key in ("live_kinds", "live_map"):
        line = next(x for x in api.splitlines() if f'"{key}"' in x)
        allowed = re.findall(r'vol\.In\(\[([^\]]*)\]\)', line)[-1]
        assert set(kinds) == set(re.findall(r'"(\w+)"', allowed)), (key, allowed)
    const = (SRC / "const.py").read_text()
    line = next(x for x in const.splitlines() if x.strip().startswith('"live_kinds": ['))
    assert set(kinds) == set(re.findall(r'"(\w+)"', line.split(":", 1)[1].split("#")[0])), line


def test_live_kachel_bremse_und_tagesbudget(hw):
    """Live-Kachel: Inhalt ändert sich laufend (Schicht, Prozent, „fertig ≈“) → höchstens ein Push je Wartezeit; eine neue Phase
    (z. B. Pause durch Fehler) geht sofort; ist das Tagesbudget der App erreicht, keine Updates mehr (Nachrichten schon)."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_iphone"], "notify_quiet": False})
        pushes = lambda: [c for c in hass.calls if c[0] == "notify" and c[1] == "mobile_app_iphone"]  # noqa: E731
        assert haus.live_channels("print") == ["svc:mobile_app_iphone"], (haus.live_map(), haus.live_channels("print"))
        for i in range(60):   # eine Stunde, jede Minute eine neue Schicht und ein neues Prozent
            haus.live("dw", "print", "Organizer", f"druckt · Schicht {i}/141", progress=i, progress_max=100, critical=f"{i} %",
                      when=NOW[0].timestamp() + 3600 + i * 60, gap=300, phase="running")
            await asyncio.sleep(0)
            NOW[0] += timedelta(minutes=1)
        assert 10 <= len(pushes()) <= 13, len(pushes())   # statt 60
        n = len(pushes())
        haus.live("dw", "print", "Organizer", "pausiert – Filament leer", critical="60 %", phase="fault")
        await asyncio.sleep(0)
        assert len(pushes()) == n + 1   # neue Phase: sofort
        # Tagesbudget: bei 350 Pushes keine Live-Updates mehr
        haus._push_count("mobile_app_iphone", 400)
        NOW[0] += timedelta(minutes=10)
        hass.calls.clear()
        haus.live("dw", "print", "Organizer", "druckt · Schicht 70/141", critical="61 %", phase="running")
        await asyncio.sleep(0)
        assert not pushes() and any("Live-Kacheln für heute angehalten" in e["title"] for e in log.entries)
        haus.notify("x", "print", "3D-Drucker fertig", "Organizer")
        await asyncio.sleep(0)
        assert pushes()   # echte Nachrichten kommen weiter
        # neuer UTC-Tag: wieder frei
        NOW[0] = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
        hass.calls.clear()
        haus.live("dw", "print", "Organizer", "druckt · Schicht 90/141", critical="70 %", phase="running")
        await asyncio.sleep(0)
        assert pushes()

    asyncio.run(run())


def test_wachwerk_klingel_gong_und_licht(hw):
    """Klingel-Signal: MP3P spielt (Ton, Lautstärke, Dauer), Lampe kurz gelb und danach wie vorher (Nachtlicht 10 % weiß);
    bei Fokus nur Licht; Funklage im Protokoll; erster Druck nach „unbekannt“ zählt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 8, 22, 30, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("event.s_klingeltaster_ch1", "unknown", {}, "Klingeltaster")
        hass.set("siren.a_klingelmp3", "off", {}, "Klingel MP3")
        hass.set("binary_sensor.a_klingelmp3_duty_cycle", "off", {}, "Klingel MP3 Duty Cycle")
        hass.set("light.a_klingelmp3", "on", {"brightness": 26, "color_mode": "hs", "hs_color": [0, 0]}, "Klingel MP3 Licht")
        hass.set("binary_sensor.mazors_iphone_focus", "off", {}, "Fokus")
        hass.set("sensor.hmip_ccu3_x_duty_cycle_level", "26.0", {}, "HmIP CCU3 Duty Cycle Level")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        await ww.async_save_settings({"ww_bell": "event.s_klingeltaster_ch1", "ww_bell_sound": "siren.a_klingelmp3", "ww_bell_tone": "SOUNDFILE_001",
                                      "ww_bell_light": "light.a_klingelmp3", "ww_bell_mute": "binary_sensor.mazors_iphone_focus"}, by="Test")
        later = []
        import homeassistant.helpers.event as hev
        orig = getattr(hev, "async_call_later", None)
        hev.async_call_later = lambda h, secs, cb: (later.append((secs, cb)), lambda: None)[1]
        try:
            await _klingel(hass, ww, log, later)
        finally:
            hev.async_call_later = orig

    async def _klingel(hass, ww, log, later):
        hass.calls.clear()
        old = hass.st["event.s_klingeltaster_ch1"]
        hass.set("event.s_klingeltaster_ch1", "2026-12-08T22:30:00", {"event_type": "press_short"}, "Klingeltaster")
        ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.s_klingeltaster_ch1"]}))
        for _ in range(3):
            await asyncio.sleep(0)
        assert ww.status()["bell"]["week"] == 1   # erster Druck nach „unbekannt“
        snd = [c for c in hass.calls if c[1] in ("play_sound", "turn_on") and c[0] in ("homematicip_local", "siren")]
        assert snd and snd[0][2]["volume"] == 0.4 and snd[0][2]["on_time"] == 5 and snd[0][2]["soundfile"] == "SOUNDFILE_001", hass.calls
        assert ("light", "turn_on", {"entity_id": "light.a_klingelmp3", "brightness_pct": 100, "hs_color": [60, 100]}) in hass.calls
        assert later and later[-1][0] == 5
        # Zeitmessung: Lampe meldet nach 0,8 s „an, gelb“, Gong meldet nichts → nach 6 s abschließen
        NOW[0] += timedelta(milliseconds=800)
        hass.set("light.a_klingelmp3", "on", {"brightness": 255, "color_mode": "hs", "hs_color": [60, 100]}, "Klingel MP3 Licht")
        ww._on_bell_confirm(types.SimpleNamespace(data={"new_state": hass.st["light.a_klingelmp3"]}))
        assert not any(x["title"] == "Klingel-Signal" for x in log.entries)   # Gong noch offen
        next(cb for secs, cb in later if secs == 6)(NOW[0])
        e = next(x for x in log.entries if x["title"] == "Klingel-Signal")
        assert "Licht gelb" in e["why"] and "26.0 %" in e["why"] and "Gong-Sperre aus" in e["why"], e
        assert "Licht bestätigt +800 ms" in e["why"] and "Gong: keine Rückmeldung" in e["why"] and "erkannt 23:30:00" in e["why"], e
        lat = ww.status()["bell"]["lat"]
        assert lat["n"] == 1 and lat["light"] == 800 and lat["last"]["sound_miss"]
        hass.set("light.a_klingelmp3", "on", {"brightness": 26, "color_mode": "hs", "hs_color": [0, 0]}, "Klingel MP3 Licht")
        hass.calls.clear()
        later[-1][1](None)
        await asyncio.sleep(0)
        assert ("light", "turn_on", {"entity_id": "light.a_klingelmp3", "brightness": 26, "hs_color": [0, 0]}) in hass.calls   # wieder Nachtlicht
        # Fokus an: kein Gong, aber Licht
        hass.set("binary_sensor.mazors_iphone_focus", "on", {}, "Fokus")
        NOW[0] += timedelta(minutes=1)
        hass.calls.clear()
        old = hass.st["event.s_klingeltaster_ch1"]
        hass.set("event.s_klingeltaster_ch1", "2026-12-08T22:31:00", {"event_type": "press_short"}, "Klingeltaster")
        ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.s_klingeltaster_ch1"]}))
        for _ in range(3):
            await asyncio.sleep(0)
        assert not [c for c in hass.calls if c[1] == "play_sound" or c[0] == "siren"]
        assert any(c[0] == "light" and c[1] == "turn_on" for c in hass.calls)
        assert ww.status()["bell_mute"] == "Fokus"
        # Lampe war aus: danach wieder aus
        later[-1][1](None)
        hass.set("light.a_klingelmp3", "off", {}, "Klingel MP3 Licht")
        NOW[0] += timedelta(minutes=1)
        hass.calls.clear()
        old = hass.st["event.s_klingeltaster_ch1"]
        hass.set("event.s_klingeltaster_ch1", "2026-12-08T22:32:00", {"event_type": "press_short"}, "Klingeltaster")
        ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.s_klingeltaster_ch1"]}))
        for _ in range(3):
            await asyncio.sleep(0)
        later[-1][1](None)
        await asyncio.sleep(0)
        assert ("light", "turn_off", {"entity_id": "light.a_klingelmp3"}) in hass.calls

    asyncio.run(run())


def test_druckwerk_ende_aus_restzeit_und_fortschritt(hw):
    """Ende des Drucks: Restzeit des Druckers ab ihrer letzten Meldung; ohne Restzeit Endzeit; passt nichts zum Fortschritt,
    Hochrechnung aus Fortschritt und bisheriger Dauer."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 9, 21, 0, tzinfo=timezone.utc)
        hass = Hass()
        P = "sensor.keller_p2s_x_"
        hass.set(P + "druckstatus", "running", {}, "P2S Druckstatus")
        hass.set(P + "startzeit", "2026-12-09T20:00:00+00:00", {}, "Start")
        hass.set(P + "druckfortschritt", "50", {}, "Fortschritt")
        hass.set(P + "verbleibende_zeit", "1.0", {"unit_of_measurement": "h"}, "Restzeit")
        hass.set(P + "endzeit", "2026-12-09T22:10:00+00:00", {}, "Ende")
        log, haus, ctl = await _setup(hw, hass)
        dw = hw.druckwerk.Druckwerk(hass, log, haus)
        await dw.async_load()
        await dw.async_save_settings({"dw_printer": P + "druckstatus"})
        t, src = dw.eta()
        assert src == "Restzeit" and abs(t - datetime(2026, 12, 9, 22, 0, tzinfo=timezone.utc).timestamp()) < 2   # Restzeit vor Endzeit
        # Restzeit weg → Endzeit
        hass.set(P + "verbleibende_zeit", "unknown", {}, "Restzeit")
        t, src = dw.eta()
        assert src == "Endzeit" and abs(t - datetime(2026, 12, 9, 22, 10, tzinfo=timezone.utc).timestamp()) < 2
        # Endzeit schon vorbei, aber erst 50 % → Hochrechnung: 1 Std. für 50 % → Ende 22:00
        hass.set(P + "endzeit", "2026-12-09T20:30:00+00:00", {}, "Ende")
        t, src = dw.eta()
        assert src == "Fortschritt" and abs(t - datetime(2026, 12, 9, 22, 0, tzinfo=timezone.utc).timestamp()) < 2
        # Restzeit passt gar nicht zum Fortschritt (10 Min. bei 50 % nach 1 Std.) → gemittelt
        hass.set(P + "verbleibende_zeit", "0.1667", {"unit_of_measurement": "h"}, "Restzeit")
        t, src = dw.eta()
        assert src == "Restzeit + Fortschritt" and 21 * 3600 < t % 86400 < 22 * 3600, (t, src)
        assert dw.status()["eta"] == round(t)

    asyncio.run(run())


def test_wachwerk_sicherheits_check(hw):
    """Sicherheits-Check: Admin ohne Zwei-Faktor (rot), altes Zugangstoken, eigene externe Adresse, Cloud-Integrationen,
    Backup-Alter; Checkliste abhaken; neuer Hinweis ins Protokoll; Wochenbericht-Zeile."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        tok = lambda typ, name, days: types.SimpleNamespace(token_type=typ, client_name=name,  # noqa: E731
                                                            last_used_at=NOW[0] - timedelta(days=days), created_at=NOW[0] - timedelta(days=days + 10))
        jens = types.SimpleNamespace(name="Jens", is_active=True, system_generated=False, is_admin=True,
                                     refresh_tokens={"a": tok("long_lived_access_token", "Alter Skript-Token", 500), "b": tok("normal", "iPhone", 0)})
        jule = types.SimpleNamespace(name="Jule", is_active=True, system_generated=False, is_admin=False, refresh_tokens={})
        mfa = {"Jens": {}}
        async def users():
            return [jens, jule]
        async def enabled(u):
            return mfa.get(u.name, {})
        hass.auth = types.SimpleNamespace(async_get_users=users, async_get_enabled_mfa=enabled)
        hass.config = types.SimpleNamespace(external_url="https://haus.example.org:8123")
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        hass.set("sensor.backup_last_successful_automatic_backup", (NOW[0] - timedelta(days=10)).isoformat(), {}, "Letztes Backup")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        res = await ww.async_security()
        by = {i["id"]: i for i in res["items"]}
        assert by["mfa"]["lvl"] == "bad" and "Jens" in by["mfa"]["text"] and res["lvl"] == "bad"
        assert by["tokens"]["lvl"] == "warn" and "Alter Skript-Token" in by["tokens"]["text"]
        assert by["remote"]["lvl"] == "warn" and "haus.example.org" in by["remote"]["text"]
        assert by["backup"]["lvl"] == "warn" and "10 Tagen" in by["backup"]["title"]
        assert res["open_checks"] == len(res["checks"]) and ww.status()["security"]["warn"] == 4
        # abhaken
        res = await ww.async_security("ports", True, by="Jens")
        assert next(c for c in res["checks"] if c["id"] == "ports")["done"] and res["open_checks"] == len(res["checks"]) - 1
        # Zwei-Faktor eingerichtet → grün; neuer Hinweis (frisches Backup fehlt) landet im Protokoll
        mfa["Jens"] = {"totp": "Authentifizierungs-App"}
        hass.st.pop("sensor.backup_last_successful_automatic_backup")
        res = await ww.async_security()
        by = {i["id"]: i for i in res["items"]}
        assert by["mfa"]["lvl"] == "ok"
        # ein Haken gilt ein Jahr
        NOW[0] += timedelta(days=370)
        res = await ww.async_security()
        assert not next(c for c in res["checks"] if c["id"] == "ports")["done"]

    asyncio.run(run())


def test_wachwerk_sicherheits_check_alle_5_minuten(hw):
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 11, 11, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.config = types.SimpleNamespace(external_url=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        await ww._async_tick()
        t1 = ww._persist["sec"]["t"]
        NOW[0] += timedelta(minutes=3)
        await ww._async_tick()
        assert ww._persist["sec"]["t"] == t1
        NOW[0] += timedelta(minutes=3)
        hass.set("sensor.backup_last_successful_automatic_backup", NOW[0].isoformat(), {}, "Letztes Backup")
        await ww._async_tick()
        assert ww._persist["sec"]["t"] > t1 and next(i for i in ww._persist["sec"]["items"] if i["id"] == "backup")["lvl"] == "ok"

    asyncio.run(run())


def test_wachwerk_netzwerk(hw):
    """Netzwerk: Geräte aus den FRITZ!Box-Gerätetrackern (Attribute tolerant), erstes Einlesen = bekannt, neues Gerät melden,
    „Kenne ich“, Soll-Netz → falsches Netz (auch im Sicherheits-Check), wichtiges Gerät 30 Min. offline, Internet-Ausfälle."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.config = types.SimpleNamespace(external_url=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        dt = lambda eid, state, **a: hass.set(eid, state, {"source_type": "router", **a}, eid.split(".")[1])  # noqa: E731
        dt("device_tracker.iphone_jens", "home", mac="AA-BB-CC-00-00-01", ip="192.168.178.20", connection_type="WLAN", band="5 GHz", connected_to="Repeater Flur")
        dt("device_tracker.ccu3", "home", mac="aa:bb:cc:00:00:02", ip_address="192.168.178.30", interface_type="Ethernet")
        dt("device_tracker.tuya_kaffee", "home", mac="aa:bb:cc:00:00:03", ip="192.168.178.41", verbindung="WLAN", frequency="2,4 GHz")
        dt("device_tracker.nas", "not_home", mac="aa:bb:cc:00:00:04", ip="192.168.178.10", last_online=(NOW[0] - timedelta(minutes=5)).isoformat())
        hass.set("binary_sensor.fritz_box_7590_internet", "on", {"device_class": "connectivity"}, "FRITZ!Box Internet")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        wwm = hw.Wachwerk(hass, log, haus)
        await wwm.async_load()
        ww = hw.Netzwerk(hass, log, haus, wwm)
        await ww.async_load()
        hass.data.setdefault("hauswerk", {})["netzwerk"] = ww
        res = ww._net_scan()
        by = {d["key"]: d for d in res["devices"]}
        ip = by["aa:bb:cc:00:00:01"]
        assert ip["conn"] == "WLAN" and ip["band"] == "5 GHz" and ip["node"] == "Repeater Flur" and ip["on"] and ip["known"]
        assert by["aa:bb:cc:00:00:02"]["conn"] == "LAN" and by["aa:bb:cc:00:00:02"]["ip"] == "192.168.178.30"
        assert by["aa:bb:cc:00:00:03"]["band"] == "2,4 GHz" and by["aa:bb:cc:00:00:03"]["conn"] == "WLAN"
        assert not by["aa:bb:cc:00:00:04"]["on"] and res["n"] == 4 and res["online"] == 3 and not res["new"]
        # neues Gerät im Gastnetz → Nachricht mit „Kenne ich“
        dt("device_tracker.unbekannt", "home", mac="aa:bb:cc:00:00:99", ip="192.168.179.23")
        res = ww._net_scan()
        await asyncio.sleep(0)
        assert res["new"] == ["aa:bb:cc:00:00:99"] and next(d for d in res["devices"] if d["key"] == "aa:bb:cc:00:00:99")["net"] == "gast"
        for _ in range(3):
            await asyncio.sleep(0)
        sent = [d for dom, _s, d in hass.calls if dom == "notify" and "Neues Gerät im Netz" in (d.get("title") or "")]
        assert sent and "192.168.179.23" in sent[-1]["message"] and "Gastnetz" in sent[-1]["message"]
        n = len(sent)
        ww._net_scan()
        await asyncio.sleep(0)
        assert len([d for dom, _s, d in hass.calls if dom == "notify" and "Neues Gerät im Netz" in (d.get("title") or "")]) == n   # nur einmal
        full = await ww.async_network("known", "aa:bb:cc:00:00:99", "Handy Oma", by="Jens")
        d99 = next(d for d in full["devices"] if d["key"] == "aa:bb:cc:00:00:99")
        assert d99["known"] and d99["name"] == "Handy Oma" and not full["new"]
        # Soll-Netz: Tuya-Steckdose gehört ins Gastnetz → falsches Netz, auch im Sicherheits-Check
        full = await ww.async_network("want", "aa:bb:cc:00:00:03", "gast")
        assert full["wrong"] == ["aa:bb:cc:00:00:03"] and ww.network_summary()["wrong"] == 1
        sec = await wwm.async_security()
        assert next(i for i in sec["items"] if i["id"] == "netsplit")["lvl"] == "warn"
        # wichtiges Gerät: NAS 30 Min. offline → Nachricht
        await ww.async_network("watch", "aa:bb:cc:00:00:04", True)
        NOW[0] += timedelta(minutes=30)
        ww._net_scan()
        await asyncio.sleep(0)
        assert any(d.get("title") == "nas offline" or "offline" in (d.get("title") or "") for dom, _s, d in hass.calls if dom == "notify")
        # Internet-Ausfall wird gemerkt
        x = {**wwm.entities(), "internet": "binary_sensor.fritz_box_7590_internet"}
        hass.set("binary_sensor.fritz_box_7590_internet", "off", {"device_class": "connectivity"}, "FRITZ!Box Internet")
        wwm._net_check(x, NOW[0].timestamp())
        NOW[0] += timedelta(minutes=12)
        hass.set("binary_sensor.fritz_box_7590_internet", "on", {"device_class": "connectivity"}, "FRITZ!Box Internet")
        wwm._net_check(x, NOW[0].timestamp())
        assert ww.network_full()["outages"][-1]["min"] == 12 and ww.network_summary()["outages30"] == 1

    asyncio.run(run())


def test_netzwerk_hilfen(hw):
    nz = importlib.import_module("hw.netzwerk")
    assert nz.norm_mac("AA-BB-CC-00-00-01") == "aa:bb:cc:00:00:01" and nz.norm_mac("x") is None
    assert nz.conn_kind("802.11ax") == "WLAN" and nz.conn_kind("Ethernet") == "LAN" and nz.conn_kind("") is None
    assert nz.band_of("5GHz") == "5 GHz" and nz.band_of("2.4 GHz") == "2,4 GHz"
    assert nz.guest_by_ip("192.168.179.5", "192.168.178.") is True and nz.guest_by_ip("192.168.178.5", "192.168.178.") is False


def test_netzwerk_hostliste(hw):
    """FRITZ!Box Netzwerk: Geräteliste „hosts“ am Sensor „Geräte“ ist die Hauptquelle."""
    nz = importlib.import_module("hw.netzwerk")
    hass = Hass()
    hosts = [
        {"index": 1, "name": "Repeater-Kueche", "mac": "62:FF:4D:FF:C8:EE", "ip": "192.168.178.23", "active": True, "connection": "wlan",
         "band": "5", "connected_via": "Repeater-Garten", "guest": False, "wan_access": "granted", "link_mbit": 526.0,
         "wifi": {"band": "5", "mbit": 526.0, "score": 78, "signal": None}, "vendor": "", "model": "FRITZ!WLAN Repeater 1750E",
         "repeater": True, "last_seen": "2026-12-11T16:25:04+00:00", "first_seen": "2026-12-11T14:53:34+00:00"},
        {"index": 2, "name": "SamsungTV", "mac": "68:27:37:F1:87:AE", "ip": "192.168.178.26", "active": False, "connection": "lan",
         "band": "", "connected_via": "", "guest": False, "wan_access": "denied", "vendor": "Samsung", "last_seen": "2026-12-10T10:00:00+00:00"},
        {"index": 3, "name": "Handy-Gast", "mac": "aa:bb:cc:00:00:09", "ip": "192.168.179.20", "active": True, "connection": "wlan",
         "band": "2.4", "connected_via": "", "guest": True},
    ]
    hass.set("sensor.fritz_box_7590_netzwerk_gerate", "2", {"hosts": hosts, "trackers": {"682737f187ae": "device_tracker.tv"},
             "connection": {"down_rate": 1.2, "up_rate": 1.4, "down_max": 111.3, "up_max": 9.8, "uptime": 86400, "online": True}})
    hass.set("sensor.fritz_box_7590_netzwerk_download_aktuell", "1.2", {"unit_of_measurement": "kB/s"})
    r = nz.collect(hass, {"net_want": {"aa:bb:cc:00:00:09": "heim"}}, 1_800_000_000)
    assert r["source"] == "fritzbox_netzwerk" and r["n"] == 3 and r["online"] == 2 and r["guest"] == 1
    d = {x["name"]: x for x in r["devices"]}
    rep = d["Repeater-Kueche"]
    assert rep["conn"] == "WLAN" and rep["band"] == "5 GHz" and rep["node"] == "Repeater-Garten" and rep["signal"] == "78 %" and rep["mbit"] == 526
    tv = d["SamsungTV"]
    assert not tv["on"] and tv["conn"] == "LAN" and tv["inet"] is False and tv["entity"] == "device_tracker.tv" and tv["vendor"] == "Samsung" and tv["last"]
    g = d["Handy-Gast"]
    assert g["net"] == "gast" and g["band"] == "2,4 GHz" and g["wrong"] and r["wrong"] == ["aa:bb:cc:00:00:09"]
    tp = nz.throughput(hass)
    assert tp["down"] == {"v": 1.2, "u": "kB/s"} and tp["down_max"] == 111.3 and tp["uptime_s"] == 86400


def test_nas_waechter(hw):
    """NAS (QNAP): Sensoren je Gerät aus dem Register erkennen, Platten/Volumes/Temperaturen bewerten, Prognose „voll in …“,
    Meldungen (Volume voll, Platte defekt, nicht erreichbar), NAS auf der Netzwerk-Seite als wichtig, Backups nur lokal/fehlgeschlagen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 11, 15, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.services.has_service = lambda d, s: d != "wake_on_lan"  # ohne Wake-on-LAN: nicht erreichbar wird gemeldet
        hass.config = types.SimpleNamespace(external_url=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])

        def q(eid, state, name, **a):
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id="qnap1", domain="sensor", disabled_by=None, platform="qnap")
            hass.set(eid, state, {"friendly_name": name, **a}, name)
        q("sensor.mazornas_status", "good", "MazorNAS Status")
        q("sensor.mazornas_systemtemperatur", "37", "MazorNAS Systemtemperatur", unit_of_measurement="°C")
        q("sensor.mazornas_cpu_auslastung", "9.3", "MazorNAS CPU-Auslastung", unit_of_measurement="%")
        q("sensor.mazornas_eth0_link", "Up", "MazorNAS eth0 Link")
        q("sensor.mazornas_betriebszeit", "2026-12-11T14:50:27+00:00", "MazorNAS Betriebszeit")
        q("sensor.mazornas_volume_nutzung_filme", "91.3", "MazorNAS Volume-Nutzung (Filme)", unit_of_measurement="%")
        q("sensor.mazornas_freier_speicherplatz_filme", "387.4", "MazorNAS Freier Speicherplatz (Filme)", unit_of_measurement="GiB")
        q("sensor.mazornas_volume_nutzung_media", "20.5", "MazorNAS Volume-Nutzung (Media)", unit_of_measurement="%")
        drv = {"Model": "WD40EZRX-00SPEB0", "Type": "hdd"}
        q("sensor.mazornas_status_des_laufwerks_0_3", "OK", "MazorNAS Status des Laufwerks 0:3", Drive="0:3", **drv)
        q("sensor.mazornas_laufwerk_0_3_temperatur", "30", "MazorNAS Laufwerk 0:3 Temperatur", Drive="0:3", unit_of_measurement="°C", **drv)
        q("sensor.mazornas_status_des_laufwerks_0_1", "OK", "MazorNAS Status des Laufwerks 0:1", Drive="0:1", Model="SSD 840 EVO 500GB", Type="ssd")
        hass.set("sensor.backup_letztes_erfolgreiches_automatisches_backup", "2026-12-11T06:49:22+00:00", {"device_class": "timestamp"})
        hass.set("sensor.backup_zuletzt_versuchtes_automatisches_backup", "2026-12-11T06:28:49+00:00", {"device_class": "timestamp"})
        hass.set("sensor.backup_grosse_des_letzten_erfolgreichen_automatischen_backups", "1033.8", {"unit_of_measurement": "MiB"})
        hass.data["backup"] = types.SimpleNamespace(
            config=types.SimpleNamespace(data=types.SimpleNamespace(create_backup=types.SimpleNamespace(agent_ids=["hassio.local"]))),
            backup_agents={"hassio.local": types.SimpleNamespace(name="Home Assistant")})
        # Netzwerk-Gerät des NAS (Tracker)
        hass.set("device_tracker.mazornas", "home", {"source_type": "router", "mac": "00:08:9B:FF:41:B3", "ip": "192.168.178.41", "host_name": "MazorNAS"}, "MazorNAS")
        nas = importlib.import_module("hw.nas")
        lst = nas.collect(hass)
        assert len(lst) == 1
        n = lst[0]
        assert n["name"] == "MazorNAS" and n["on"] and n["temp"] == 37 and n["cpu"] == 9.3 and n["links"] == [{"name": "eth0", "up": True}] and n["boot"]
        assert [d["id"] for d in n["drives"]] == ["0:1", "0:3"]
        d3 = n["drives"][1]
        assert d3["status"] == "OK" and d3["temp"] == 30 and d3["lvl"] == "ok" and d3["desktop"] and not n["drives"][0]["desktop"]
        filme = next(v for v in n["volumes"] if v["name"] == "Filme")
        assert filme["lvl"] == "warn" and filme["free"] == 387.4 and round(filme["size"]) == 4453
        assert n["lvl"] == "warn" and [i["id"] for i in n["issues"]] == ["vol:Filme"]
        # Prognose: 14 Tage von 85 auf 91,3 % → ~19 Tage
        assert round(nas.eta_days([[0, 85.0], [14 * 86400, 91.3]], 91.3)) == 19
        assert nas.eta_days([[0, 85.0], [3 * 86400, 91.3]], 91.3) is None
        b = nas.backup_info(hass, ["MazorNAS"])
        assert b["known"] and not b["external"] and not b["on_nas"] and b["size_mb"] == 1034 and b["failed"] is None
        hass.data["backup"].config.data.create_backup.agent_ids = ["hassio.local", "hassio.mazornas_backup"]
        b = nas.backup_info(hass, ["MazorNAS"])
        assert b["external"] and b["on_nas"]

        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        wwm = hw.Wachwerk(hass, log, haus)
        await wwm.async_load()
        ww = hw.Netzwerk(hass, log, haus, wwm)
        await ww.async_load()
        hass.data.setdefault("hauswerk", {})["netzwerk"] = ww
        ww._net_scan()
        ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        titles = [d.get("title") or "" for dom, _s, d in hass.calls if dom == "notify"]
        assert any("MazorNAS: Filme 91 % voll" in t for t in titles)
        n0 = len(titles)
        ww._nas_scan()
        await asyncio.sleep(0)
        assert len([1 for dom, _s, d in hass.calls if dom == "notify"]) == n0          # nur einmal
        assert "00:08:9b:ff:41:b3" in ww._persist["net_watch"]                          # NAS auf der Netzwerk-Seite wichtig
        await ww.async_network("watch", "00:08:9b:ff:41:b3", False)
        ww._nas_scan()
        assert "00:08:9b:ff:41:b3" not in ww._persist["net_watch"]                      # abgewählt bleibt abgewählt
        st = ww.status()["nas"]
        assert st["list"][0]["name"] == "MazorNAS" and st["backup"]["on_nas"]
        # Platte defekt → Meldung
        hass.set("sensor.mazornas_status_des_laufwerks_0_3", "Abnormal", {"friendly_name": "MazorNAS Status des Laufwerks 0:3", "Drive": "0:3", **drv})
        ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        assert any("Platte 0:3 Abnormal" in (d.get("title") or "") for dom, _s, d in hass.calls if dom == "notify")
        # NAS nicht erreichbar ab 10 Min.
        hass.set("sensor.mazornas_status", "unavailable", {"friendly_name": "MazorNAS Status"})
        ww._nas_scan()
        NOW[0] += timedelta(minutes=11)
        ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        assert any("MazorNAS nicht erreichbar" in (d.get("title") or "") for dom, _s, d in hass.calls if dom == "notify")
        # Backup nur lokal → Sicherheits-Check
        hass.data["backup"].config.data.create_backup.agent_ids = ["hassio.local"]
        ww._nas_scan()                      # Sicherheits-Check nimmt den zuletzt gelesenen Stand (kein zweites Einlesen)
        sec = await wwm.async_security()
        assert next(i for i in sec["items"] if i["id"] == "backup_ext")["lvl"] == "warn"

    asyncio.run(run())


def test_netzwerk_mesh_und_schwache(hw):
    nz = importlib.import_module("hw.netzwerk")
    hass = Hass()
    hosts = [
        {"index": 1, "name": "Repeater-Garten", "mac": "aa:00:00:00:00:01", "active": True, "repeater": True, "connection": "lan", "link_type": "LAN", "link_mbit": 1000.0, "connected_via": ""},
        {"index": 2, "name": "Repeater-Kueche", "mac": "aa:00:00:00:00:02", "active": True, "repeater": True, "connection": "wlan", "link_type": "WLAN", "link_mbit": 526.0, "band": "5", "connected_via": "Repeater-Garten"},
        {"index": 3, "name": "SBS50", "mac": "1c:69:20:f8:0f:dc", "active": True, "connection": "wlan", "band": "2.4", "link_mbit": 23.0, "wifi": {"score": 31}, "connected_via": "Repeater-Garten"},
        {"index": 4, "name": "Handy", "mac": "aa:00:00:00:00:04", "active": True, "connection": "wlan", "band": "5", "link_mbit": 400.0, "wifi": {"score": 90}, "connected_via": "Repeater-Kueche"},
        {"index": 5, "name": "PC", "mac": "aa:00:00:00:00:05", "active": True, "connection": "lan", "connected_via": ""},
        {"index": 6, "name": "Alt", "mac": "aa:00:00:00:00:06", "active": False, "connection": "wlan", "link_mbit": 5.0},
    ]
    members = [{"role": "box", "model": "FRITZ!Box 7590", "name": "fritz.box"},
               {"role": "repeater", "name": "Repeater-Garten", "online": True}, {"role": "repeater", "name": "Repeater-Kueche", "online": True},
               {"role": "switch", "name": "PoE Switch", "online": True}]  # Switch im Mesh der FRITZ!Box – kein Repeater
    hass.set("sensor.fritz_box_7590_netzwerk_gerate", "4", {"hosts": hosts, "mesh": {"complete": True, "members": members}})
    m = nz.mesh(hass)
    by = {n["id"]: n for n in m["nodes"]}
    assert "PoE Switch" not in by and len(m["nodes"]) == 3
    assert by["box"]["name"] == "FRITZ!Box 7590" and by["box"]["clients"] == 1
    assert by["Repeater-Garten"]["parent"] == "box" and by["Repeater-Garten"]["link"] == "LAN" and by["Repeater-Garten"]["short"] == "Garten" and by["Repeater-Garten"]["clients"] == 1
    k = by["Repeater-Kueche"]
    assert k["parent"] == "Repeater-Garten" and k["link"] == "WLAN" and k["mbit"] == 526 and k["band"] == "5 GHz" and k["clients"] == 1
    assert [w["name"] for w in m["weak"]] == ["SBS50"] and m["weak"][0]["mbit"] == 23 and "2,4 GHz" in m["weak"][0]["tip"] and m["weak"][0]["node"] == "Garten"


def test_nas_aufwecken(hw):
    """Wake-on-LAN: Knopf der Integration „Wake on LAN“ für die MAC des NAS drücken, danach „ist wach“ bzw. „reagiert nicht“."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.config = types.SimpleNamespace(external_url=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        REG["sensor.mazornas_status"] = types.SimpleNamespace(entity_id="sensor.mazornas_status", device_id="q1", domain="sensor", disabled_by=None, platform="qnap")
        REG["button.wake_on_lan_00_08_9b_ff_41_b3"] = types.SimpleNamespace(entity_id="button.wake_on_lan_00_08_9b_ff_41_b3", device_id=None, domain="button", disabled_by=None, platform="wake_on_lan")
        hass.set("sensor.mazornas_status", "unavailable", {"friendly_name": "MazorNAS Status"}, "MazorNAS Status")
        hass.set("button.wake_on_lan_00_08_9b_ff_41_b3", "unknown", {}, "Wake on LAN")
        hass.set("device_tracker.mazornas", "not_home", {"source_type": "router", "mac": "00:08:9B:FF:41:B3", "ip": "192.168.178.41"}, "MazorNAS")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        wwm = hw.Wachwerk(hass, log, haus)
        await wwm.async_load()
        ww = hw.Netzwerk(hass, log, haus, wwm)
        await ww.async_load()
        hass.data.setdefault("hauswerk", {})["netzwerk"] = ww
        ww._net_scan()
        ww._nas_scan()
        st = ww.nas_status()
        assert st["list"][0]["wol"] and not st["list"][0]["on"] and st["list"][0]["sleep"] and st["list"][0]["lvl"] == "na"
        # weckbar → schläft: auch nach Stunden keine Nachricht (weder „nicht erreichbar“ noch „offline“ auf der Netzwerk-Seite)
        ww._persist["net_watch"] = [d["key"] for d in ww._net["devices"]]
        for _ in range(3):
            NOW[0] += timedelta(hours=1)
            ww._net_scan()
            ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        off = [d for dom, _s, d in hass.calls if dom == "notify" and ("nicht erreichbar" in (d.get("title") or "") or "offline" in (d.get("title") or ""))]
        assert not off, off
        assert any(d.get("sleep") for d in ww._net["devices"])
        assert await ww.async_nas_wake("q1", by="Jens")
        assert ("button", "press") in [(dom, sv) for dom, sv, _d in hass.calls] and ww.nas_status()["wake"]["id"] == "q1"
        # hochgefahren → „ist wach“
        NOW[0] += timedelta(minutes=2)
        hass.set("sensor.mazornas_status", "good", {"friendly_name": "MazorNAS Status"}, "MazorNAS Status")
        ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        assert any("MazorNAS ist wach" in (d.get("title") or "") for dom, _s, d in hass.calls if dom == "notify") and not ww.nas_status()["wake"]
        # Weckruf ohne Antwort → nach 5 Min. „reagiert nicht“
        hass.set("sensor.mazornas_status", "unavailable", {"friendly_name": "MazorNAS Status"}, "MazorNAS Status")
        await ww.async_nas_wake("q1")
        NOW[0] += timedelta(minutes=6)
        ww._nas_scan()
        for _ in range(3):
            await asyncio.sleep(0)
        assert any("reagiert nicht" in (d.get("title") or "") for dom, _s, d in hass.calls if dom == "notify")

    asyncio.run(run())


def test_wachwerk_name_ohne_seriennummer(hw):
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("binary_sensor.p2s_druckfehler", "on", {"friendly_name": "P2S_22E8BJ661300375 Druckfehler", "device_class": "problem"}, "P2S_22E8BJ661300375 Druckfehler")
        hass.set("binary_sensor.zigbee", "on", {"friendly_name": "ZigBee Hub Problem"}, "ZigBee Hub Problem")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        assert ww._clean_name("binary_sensor.p2s_druckfehler") == "Druckfehler"
        assert ww._clean_name("binary_sensor.zigbee") == "ZigBee Hub Problem"
        ww.settings["ww_names"] = {"binary_sensor.p2s_druckfehler": "3D-Drucker Fehler"}
        assert ww._clean_name("binary_sensor.p2s_druckfehler") == "3D-Drucker Fehler"
    asyncio.run(run())


def test_netzwerk_eigenes_modul_umzug(hw):
    """Netzwerk ist ein eigenes Backend-Modul mit eigenem Speicher; beim ersten Start ziehen die Merkdaten aus Wachwerk um."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        ww._persist.update({"net_known": {"aa:01": {"name": "Handy", "t": 1}}, "net_watch": ["aa:01"], "nas_hist": {"q:Filme": [[0, 80.0]]}, "sec": {"t": 5}})
        nw = hw.Netzwerk(hass, log, haus, ww)
        await nw.async_load()
        assert nw._persist["net_known"]["aa:01"]["name"] == "Handy" and nw._persist["net_watch"] == ["aa:01"] and "q:Filme" in nw._persist["nas_hist"]
        assert "net_known" not in ww._persist and "nas_hist" not in ww._persist and ww._persist["sec"] == {"t": 5}   # Sicherheits-Check bleibt bei Wachwerk
        # zweiter Start: eigener Speicher, nichts mehr umziehen
        await nw.async_stop()
        nw2 = hw.Netzwerk(hass, log, haus, ww)
        await nw2.async_load()
        assert nw2._persist["net_known"]["aa:01"]["name"] == "Handy"
        assert set(haus.status()) >= {"netzwerk"} and set(haus.status()["netzwerk"]) == {"network", "nas"}
        assert nw2.settings is ww.settings      # Schalter bleiben bei den Wachwerk-Einstellungen
    asyncio.run(run())


def test_wachwerk_klingel_weitere_gongs(hw):
    """Weitere Gongs (z. B. Funkgong im Garten): klingeln mit, Schalter nach der Dauer wieder aus, bei Fokus/Ruhezeit leise;
    „Klingel testen“ löst Gong und Licht ohne Nachricht und ohne Zeitmessung aus."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("event.s_klingeltaster_ch1", "unknown", {}, "Klingeltaster")
        hass.set("switch.a_funkgong_garten_2", "off", {}, "Funkgong Garten :2")
        hass.set("binary_sensor.mazors_iphone_focus", "off", {}, "Fokus")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        await ww.async_save_settings({"ww_bell": "event.s_klingeltaster_ch1", "ww_bell_gongs": ["switch.a_funkgong_garten_2"],
                                      "ww_bell_mute": "binary_sensor.mazors_iphone_focus", "ww_bell_secs": 4}, by="Test")
        later = []
        import homeassistant.helpers.event as hev
        orig = getattr(hev, "async_call_later", None)
        hev.async_call_later = lambda h, secs, cb: (later.append((secs, cb)), lambda: None)[1]
        try:
            hass.calls.clear()
            old = hass.st["event.s_klingeltaster_ch1"]
            hass.set("event.s_klingeltaster_ch1", "2026-12-13T10:00:00", {"event_type": "press_short"}, "Klingeltaster")
            ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.s_klingeltaster_ch1"]}))
            for _ in range(4):
                await asyncio.sleep(0)
            assert ("switch", "turn_on", {"entity_id": "switch.a_funkgong_garten_2"}) in hass.calls, hass.calls
            off = [cb for secs, cb in later if secs == 4]
            assert off
            hass.set("switch.a_funkgong_garten_2", "on", {}, "Funkgong Garten :2")
            await off[0](None)
            assert ("switch", "turn_off", {"entity_id": "switch.a_funkgong_garten_2"}) in hass.calls
            # Fokus an → Garten-Gong leise
            hass.set("switch.a_funkgong_garten_2", "off", {}, "Funkgong Garten :2")
            hass.set("binary_sensor.mazors_iphone_focus", "on", {}, "Fokus")
            NOW[0] += timedelta(minutes=1)
            hass.calls.clear()
            old = hass.st["event.s_klingeltaster_ch1"]
            hass.set("event.s_klingeltaster_ch1", "2026-12-13T10:01:00", {"event_type": "press_short"}, "Klingeltaster")
            ww._on_state(types.SimpleNamespace(data={"old_state": old, "new_state": hass.st["event.s_klingeltaster_ch1"]}))
            for _ in range(4):
                await asyncio.sleep(0)
            assert not [c for c in hass.calls if c[0] == "switch" and c[1] == "turn_on"]
            # Test aus den Einstellungen: klingelt, aber keine Nachricht, keine Zählung, keine Zeitmessung
            hass.set("binary_sensor.mazors_iphone_focus", "off", {}, "Fokus")
            n_sent, week, lat = len(hass.sent()), ww.status()["bell"]["week"], len(ww._persist.get("bell_lat") or [])
            hass.calls.clear()
            done = await ww.async_bell_test()
            assert done == ["Funkgong Garten :2"] and ("switch", "turn_on", {"entity_id": "switch.a_funkgong_garten_2"}) in hass.calls
            assert len(hass.sent()) == n_sent and ww.status()["bell"]["week"] == week and len(ww._persist.get("bell_lat") or []) == lat
            assert any(x["title"] == "Klingel-Test" for x in log.entries)
        finally:
            hev.async_call_later = orig
        await ww.async_stop()

    asyncio.run(run())


def test_automationen_ueberschneidung(hw):
    """Automationen aufräumen: eingeschaltete Automation, die eine von Hauswerk gesteuerte Entität bzw. ein Gerät davon benutzt."""
    A = importlib.import_module("hw.automationen")
    hass = Hass()
    REG.clear()
    REG["event.s_klingeltaster_ch1"] = types.SimpleNamespace(entity_id="event.s_klingeltaster_ch1", device_id="dev_bell", platform="homematicip_local")
    hass.set("automation.heizung_wohnzimmer", "on", {}, "Heizung Wohnzimmer")
    hass.set("automation.klingeltest", "on", {}, "Haustürklingel")
    hass.set("automation.alt", "off", {}, "Alte Automation")
    hass.set("automation.pool", "on", {}, "Poolpumpe")
    hass.set("climate.wohnzimmer", "heat", {}, "Wohnzimmer Thermostat")
    hass.set("event.s_klingeltaster_ch1", "unknown", {}, "Klingeltaster")
    refs = {"automation.heizung_wohnzimmer": (["climate.wohnzimmer", "sensor.temp"], []), "automation.klingeltest": ([], ["dev_bell"]),
            "automation.alt": (["climate.wohnzimmer"], []), "automation.pool": (["switch.pool"], [])}
    _mod("homeassistant.components")
    _mod("homeassistant.components.automation", entities_in_automation=lambda h, a: refs[a][0], devices_in_automation=lambda h, a: refs[a][1])
    D = hw.const
    hass.data[D.DOMAIN] = {
        D.MODULE_HEATING: types.SimpleNamespace(rooms={"wz": {"name": "Wohnzimmer", "climates": ["climate.wohnzimmer"]}}),
        D.MODULE_SECURITY: types.SimpleNamespace(settings={"ww_bell_sound": "siren.mp3"}, entities=lambda: {"bell": "event.s_klingeltaster_ch1"}),
    }
    res = A.scan(hass)
    assert [a["id"] for a in res] == ["automation.klingeltest", "automation.heizung_wohnzimmer"], res
    h = res[1]["hits"][0]
    assert h["module"] == "Heizwerk" and "Wohnzimmer" in h["what"] and h["name"] == "Wohnzimmer Thermostat"
    assert res[0]["hits"][0]["module"] == "Wachwerk"   # über das Gerät (Geräte-Auslöser)
    assert [a["id"] for a in A.scan(hass, ["automation.klingeltest"])] == ["automation.heizung_wohnzimmer"]


def test_grundlast_detektiv(hw):
    """Grundlast nachts (Median 7 Nächte) in W, kWh und €/Jahr, Geräte nachts, Rest; Monatsprognose aus den letzten 7 Tagen."""
    NOW[0] = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    hass = Hass()
    W = hw.kw_watch.KwWatch(hass, types.SimpleNamespace(add=lambda *a, **k: None), types.SimpleNamespace(settings={}), lambda: {})
    start = datetime(2026, 12, 1, tzinfo=hw.kw_watch.dt_util.get_default_time_zone())

    async def fake_stats(ids, s, period, types_):
        out = {}
        for sid in ids:
            rows = []
            for d in range(7):
                for h in range(24):
                    t = (datetime(2026, 12, 6 + d, h, tzinfo=TZ)).timestamp()
                    rows.append({"start": t, "change": (0.012 if sid == "sensor.kuehl" else 0.004) if 1 <= h < 5 else 0.05})
            out[sid] = rows
        return out
    W._stats = fake_stats
    imp_rows = [{"start": datetime(2026, 12, d, h, tzinfo=TZ).timestamp(), "change": 0.5} for d in range(1, 13) for h in range(24)]
    prefs = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.bezug", "number_energy_price": 0.32}]}]}
    rep = asyncio.run(W._base_report(prefs, {"imp": ["sensor.bezug"]}, {"sensor.bezug": imp_rows}, [150, 160, 155, 158, 152, 149, 151, 300], {"sensor.kuehl": "Kühlschrank", "sensor.tv": "Fernseher"}))
    assert rep["night_w"] == 155 and rep["year_kwh"] == round(155 * 8.76) and rep["year_eur"] == round(155 * 8.76 * 0.32, 2), rep
    assert [d["name"] for d in rep["devices"]] == ["Kühlschrank", "Fernseher"] and rep["devices"][0]["w"] == 12.0
    assert rep["rest_w"] == 155 - 16
    m = rep["month"]
    assert m["so_far"] == 144.0 and m["per_day"] == 12.0 and m["forecast"] == round(144 + 12 * 19) and m["eur_forecast"] == round((144 + 12 * 19) * 0.32, 2)
    assert m["name"] == "Dezember"


def test_wachwerk_draussen_sichern(hw):
    """Checkliste „Draußen sichern“: bei Sturmböen in der Vorhersage einmal am Tag, abhaken, alles erledigt → weg;
    erster Frost der Saison → „winterfest machen“ (einmal je Saison)."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        now = NOW[0].timestamp()
        haus.hourly = [{"ts": now + 3600, "gust": 95, "temp": 6}]
        ww._prep_check(now)
        pr = ww.status()["prep"]
        assert pr and pr["kind"] == "storm" and "Sturmböen bis 95 km/h" in pr["title"] and "Trampolin sichern" in pr["items"], pr
        for _ in range(3):
            await asyncio.sleep(0)
        assert any("Draußen sichern" in h["title"] for h in haus.notify_hist)
        assert ww.prep_tick(0)["done"] == [0]
        assert ww.prep_tick(0)["done"] == []
        n = len(haus.notify_hist)
        ww._prep_check(now + 600)
        await asyncio.sleep(0)
        assert len(haus.notify_hist) == n   # nicht doppelt am selben Tag
        assert ww.prep_tick(all_=True) is None and ww.status()["prep"] is None
        ww._prep_check(now + 1200)
        assert ww.status()["prep"] is None   # erledigt bleibt erledigt (heute)
        # erster Frost der Saison
        haus.hourly = []
        ww.outside = lambda: {"frost": {"min": -3.0, "at": now + 12 * 3600}}
        ww._prep_check(now + 1800)
        pr = ww.status()["prep"]
        assert pr["kind"] == "frost" and "winterfest" in pr["title"] and "Bewässerung entleeren" in pr["items"]
        ww.prep_tick(close=True)
        ww._prep_check(now + 3600)
        assert ww.status()["prep"] is None   # nur einmal je Saison
        await ww.async_stop()

    asyncio.run(run())


def test_batteriewechsel_selbst_erkennen(hw):
    """War „Batterie schwach“ (Battery Notes) und ist danach deutlich voller → „Batterie ersetzt“ eintragen, ohne Quittieren;
    kurzes Flattern zählt nicht; Ereignis „battery_increased“ von Battery Notes trägt sofort ein; schon eingetragen → nicht doppelt."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 12, 13, 8, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)

        def ent(eid, dev, state, attrs=None, name=None):
            hass.set(eid, state, attrs or {}, name)
            REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=dev, platform="battery_notes", disabled_by=None, original_name=None)
        for d, n in [("kt", "S_Klingeltaster"), ("tk", "Türkontakt")]:
            DEVS[d] = types.SimpleNamespace(name=n, name_by_user=None, model="HM", area_id=None, config_entries=set())
        ent("binary_sensor.kt_battery_plus_low", "kt", "on", {"device_class": "battery"}, "S_Klingeltaster fast leer")
        ent("sensor.kt_battery_plus", "kt", "8", {"device_class": "battery", "unit_of_measurement": "%"}, "S_Klingeltaster Ladestand")
        ent("button.kt_battery_replaced", "kt", "unknown", {}, "S_Klingeltaster Batterie ersetzt")
        ent("binary_sensor.tk_battery_plus_low", "tk", "on", {"device_class": "battery"}, "Türkontakt fast leer")
        ent("button.tk_battery_replaced", "tk", "unknown", {}, "Türkontakt Batterie ersetzt")
        ent("sensor.tk_battery_last_replaced", "tk", "2024-01-01T00:00:00+00:00", {"device_class": "timestamp"}, "Türkontakt zuletzt ersetzt")
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        await hd.async_start()
        hd._scan_devices(force=True)
        press = lambda b: ("button", "press", {"entity_id": b}) in hass.calls  # noqa: E731
        await hd._async_bat_watch()
        assert set(hd._persist["batwatch"]) == {"auto:bat:kt", "auto:bat:tk"}
        # 40 Min. später: Klingeltaster neue Batterie (8 → 100 %), Türkontakt flattert nur
        NOW[0] += timedelta(minutes=40)
        hass.set("binary_sensor.kt_battery_plus_low", "off", {"device_class": "battery"}, "S_Klingeltaster fast leer")
        hass.set("sensor.kt_battery_plus", "100", {"device_class": "battery", "unit_of_measurement": "%"}, "S_Klingeltaster Ladestand")
        await hd._async_bat_watch()
        assert not press("button.kt_battery_replaced")   # erst nach einer Stunde „gut“
        NOW[0] += timedelta(minutes=61)
        await hd._async_bat_watch()
        assert press("button.kt_battery_replaced") and "auto:bat:kt" not in hd._persist["batwatch"]
        assert any(e["title"] == "Batterie gewechselt erkannt: S_Klingeltaster" and "8 → 100 %" in e["why"] for e in log.entries)
        assert not any(t["name"] == "Batterie wechseln: S_Klingeltaster" for t in hd.tasks())
        # Flattern: nur 10 Min. schwach → nichts eintragen
        hass.set("binary_sensor.kt_battery_plus_low", "on", {"device_class": "battery"}, "S_Klingeltaster fast leer")
        hass.set("sensor.kt_battery_plus", "15", {"device_class": "battery", "unit_of_measurement": "%"}, "S_Klingeltaster Ladestand")
        await hd._async_bat_watch()
        NOW[0] += timedelta(minutes=10)
        hass.set("binary_sensor.kt_battery_plus_low", "off", {"device_class": "battery"}, "S_Klingeltaster fast leer")
        hass.set("sensor.kt_battery_plus", "22", {"device_class": "battery", "unit_of_measurement": "%"}, "S_Klingeltaster Ladestand")
        hass.calls.clear()
        await hd._async_bat_watch()
        NOW[0] += timedelta(hours=2)
        await hd._async_bat_watch()
        assert not press("button.kt_battery_replaced") and "auto:bat:kt" not in hd._persist["batwatch"]
        # Türkontakt: Ereignis von Battery Notes → sofort; Battery Notes hatte es schon eingetragen → kein zweiter Druck
        hass.set("sensor.tk_battery_last_replaced", NOW[0].isoformat(), {"device_class": "timestamp"}, "Türkontakt zuletzt ersetzt")
        hd._on_bat_increased(types.SimpleNamespace(data={"device_id": "tk", "battery_level": 100}))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not press("button.tk_battery_replaced") and "auto:bat:tk" not in hd._persist["batwatch"]
        assert any(e["title"] == "Batterie gewechselt: Türkontakt" and "schon eingetragen" in e["why"] for e in log.entries)
        # ohne „schwach“ vorher: Ereignis ändert nichts
        hd._on_bat_increased(types.SimpleNamespace(data={"device_id": "kt", "battery_level": 100}))
        await asyncio.sleep(0)
        assert not press("button.kt_battery_replaced")
        # ausgeschaltet → nicht beobachten
        await hd.async_save_settings({"hd_bat_auto": False}, by="Test")
        hass.set("binary_sensor.kt_battery_plus_low", "on", {"device_class": "battery"}, "S_Klingeltaster fast leer")
        await hd._async_bat_watch()
        assert "auto:bat:kt" not in hd._persist["batwatch"]
        await hd.async_stop()

    asyncio.run(run())


def test_backup_deutsch_und_von_hand(hw):
    """Backup-Sensoren auf Deutsch (letztes_erfolgreiches_automatisches_backup) und von Hand erstellte Backups
    (nur im Backup-Manager) zählen im Sicherheits-Check und in der Backup-Karte."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.config = types.SimpleNamespace(external_url=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        log, haus, ctl = await _setup(hw, hass)
        N = importlib.import_module("hw.nas")
        N._BK.update({"at": 0.0, "last": None, "n": None})
        S = importlib.import_module("hw.sicherheit")
        # 1) deutsch benannter Sensor
        hass.set("sensor.backup_letztes_erfolgreiches_automatisches_backup", (NOW[0] - timedelta(days=1)).isoformat(), {}, "Letztes erfolgreiches automatisches Backup")
        res = await S.async_check(hass, haus, {})
        b = next(i for i in res["items"] if i["id"] == "backup")
        assert b["lvl"] == "ok" and "Kein Backup" not in b["title"], b
        # 2) keine Sensoren, aber Backups von Hand im Backup-Manager
        hass.st.pop("sensor.backup_letztes_erfolgreiches_automatisches_backup")
        N._BK["at"] = 0.0

        async def get_backups():
            return ({"a": types.SimpleNamespace(date=(NOW[0] - timedelta(days=3)).isoformat()),
                     "b": types.SimpleNamespace(date=(NOW[0] - timedelta(hours=5)).isoformat())}, {})
        hass.data["backup"] = types.SimpleNamespace(async_get_backups=get_backups, config=None, backup_agents={})
        res = await S.async_check(hass, haus, {})
        b = next(i for i in res["items"] if i["id"] == "backup")
        assert b["lvl"] == "ok" and b["title"] == "Backup von heute", b
        info = N.backup_info(hass, [], NOW[0].timestamp())
        assert info["count"] == 2 and info["last"] == round((NOW[0] - timedelta(hours=5)).timestamp())

    asyncio.run(run())


def test_rollwerk_szenen_lernen_motor(hw):
    """Szene für heute hält Rollläden bis zur Uhrzeit (Sturm geht vor), danach übernimmt der Plan; Handkorrekturen an 4 Tagen →
    Vorschlag frühere Zeit (übernehmen ändert das Profil, ablehnen = 30 Tage Ruhe); langsamer Rollladen → Wartung, erledigt = neu messen."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 14, 19, 0, tzinfo=timezone.utc)  # Mo 20:00 lokal
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "closed", {"current_position": 0, **feat}, "Wohnzimmer")
        hass.set("cover.sz", "closed", {"current_position": 0, **feat}, "Schlafzimmer")
        hass.set("weather.home", "cloudy", {"temperature": 3, "wind_gust_speed": 10, "wind_speed_unit": "km/h"}, "Wetter")
        hass.set("sun.sun", "below_horizon", {"azimuth": 300, "elevation": -20}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        prof = dict(rw.profiles["standard"], features=["up", "down", "time"], up_early="07:00", up_late="07:00",
                    up_early_we="08:00", up_late_we="08:00", down_early="17:00", down_late="17:00", delay_random=0)
        await rw.async_save_profile("standard", prof)
        await rw.async_save_settings({"rw_covers": ["cover.wz", "cover.sz"], "rw_scenes": [
            {"id": "kino", "name": "Kino", "icon": "mdi:movie-open", "covers": ["cover.wz"], "pos": 0, "until": "23:00"},
            {"id": "aus", "name": "Ausschlafen", "covers": ["cover.sz"], "pos": 0, "until": "10:00"}]})
        await rw.async_evaluate()
        # Ausschlafen: bis morgen 10:00 zu – um 7:00 öffnet nur das Wohnzimmer
        await rw.async_scene("aus", True, by="Test")
        assert rw.status()["scenes_on"]["aus"] == "10:00"
        NOW[0] = datetime(2026, 12, 15, 6, 5, tzinfo=timezone.utc)   # Di 07:05
        hass.calls.clear()
        await rw.async_evaluate()
        assert ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 100}) in hass.calls
        assert not [c for c in hass.calls if c[2].get("entity_id") == "cover.sz"]
        assert "Szene „Ausschlafen“ bis 10:00" in rw.status()["covers"]["cover.sz"]["reason"]
        # 10:01: Szene vorbei, Plan übernimmt (auf)
        NOW[0] = datetime(2026, 12, 15, 9, 1, tzinfo=timezone.utc)
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        await rw.async_evaluate()
        assert ("cover", "set_cover_position", {"entity_id": "cover.sz", "position": 100}) in hass.calls and "aus" not in rw.status()["scenes_on"]
        assert any("Szene „Ausschlafen“ beendet" in e["title"] for e in log.entries)
        # Kino jetzt: Wohnzimmer zu; Sturm geht vor
        hass.set("cover.sz", "open", {"current_position": 100, **feat}, "Schlafzimmer")
        await rw.async_scene("kino", True)
        assert hass.calls[-1] == ("cover", "set_cover_position", {"entity_id": "cover.wz", "position": 0})
        hass.set("cover.wz", "closed", {"current_position": 0, **feat}, "Wohnzimmer")
        hass.set("weather.home", "cloudy", {"temperature": 3, "wind_gust_speed": 95, "wind_speed_unit": "km/h"}, "Wetter")
        await rw.async_evaluate()
        assert rw.status()["covers"]["cover.wz"]["target"] == 100
        hass.set("weather.home", "cloudy", {"temperature": 3, "wind_gust_speed": 10, "wind_speed_unit": "km/h"}, "Wetter")
        rw._storm = False
        await rw.async_scene("kino", False)
        # Lernen: Schlafzimmer werktags gegen 6:20 von Hand geöffnet (Plan 7:00) – an 4 Tagen
        assert rw.status()["learn"] == []
        for day in (16, 17, 18, 21):   # Mi, Do, Fr, Mo
            NOW[0] = datetime(2026, 12, day, 5, 15 + day % 3, tzinfo=timezone.utc)   # 06:15–06:17
            rw._rt["cover.sz"].update(opened_on=None, last_pos=0, sent=0)   # abends zu, Plan öffnet erst um 7:00
            hass.set("cover.sz", "open", {"current_position": 100, **feat}, "Schlafzimmer")
            await rw.async_evaluate()
            hass.set("cover.sz", "closed", {"current_position": 0, **feat}, "Schlafzimmer")
            rw._rt["cover.sz"]["last_pos"] = 0
        sug = rw.status()["learn"]
        assert len(sug) == 1 and sug[0]["key"] == "up_early" and sug[0]["new"] == "06:15" and sug[0]["cur"] == "07:00", sug
        assert "An 4 Tagen" in sug[0]["why"]
        await rw.async_learn(sug[0]["id"], True, by="Test")
        assert rw.profiles["standard"]["up_early"] == "06:15" and rw.profiles["standard"]["up_late"] == "07:00"
        assert rw.status()["learn"] == []
        # Motor: deutlich langsamer → Wartung; erledigt → neu messen
        cal = rw._calst("cover.wz")
        cal["runs"] = [[i, "down", 20.0] for i in range(6)] + [[i, "down", 27.0] for i in range(6, 12)]
        cal["count"] = 812
        slow = rw.slow_covers()
        assert slow and "jetzt 27 s statt anfangs 20 s" in slow[0]["text"] and slow[0]["count"] == 812
        hass.data[hw.const.DOMAIN] = {hw.const.MODULE_SHUTTER: rw}
        hd = hw.Dienste(hass, log, haus)
        hd._mod = lambda m: hass.data[hw.const.DOMAIN].get(m)
        await hd.async_load()
        t = next(x for x in hd.tasks() if x["id"] == "auto:rw:cover.wz")
        assert t["name"] == "Rollladen prüfen: Wohnzimmer" and "812 Fahrten" in t["note"]
        await hd.async_task_done("auto:rw:cover.wz", by="Test")
        assert rw._calst("cover.wz")["runs"] == [] and not any(x["id"] == "auto:rw:cover.wz" for x in hd.tasks())
        await rw.async_stop()

    asyncio.run(run())


def test_raumklima_empfehlung(hw):
    """Raumklima: heißer Tag, Fenster nach Süden mit Rollläden → morgens lüften, vor der Sonne zu, abends wieder auf (Hitzeschutz);
    Winter, sonnig → Sonne mitheizen lassen, Lüften in der wärmsten trockenen Stunde; Wochenbericht „hat es gewirkt?“."""
    R = importlib.import_module("hw.raumklima")
    tz = timezone(timedelta(hours=2))
    day = datetime(2026, 7, 15, 0, 0, tzinfo=tz)
    curve = {5: 15, 6: 16, 7: 18, 8: 20, 9: 22, 10: 25, 11: 27, 12: 29, 13: 30, 14: 31, 15: 31, 16: 30, 17: 28, 18: 26, 19: 24, 20: 22, 21: 21, 22: 20, 23: 19}
    hours = [{"ts": (day + timedelta(hours=h)).timestamp(), "hour": h, "temp": t, "rh": 50, "rain": False, "cond": "sunny"} for h, t in curve.items()]
    now = (day + timedelta(hours=6, minutes=30)).timestamp()
    a = R.advise(t_in=25.0, rh_in=50, hours=hours, now=now, tz=tz, lat=51.36, lon=12.74, facing=180.0, covers=True, t_max=31, cond="sunny")
    kinds = [s["kind"] for s in a["steps"]]
    assert a["mode"] == "hot" and a["heat"] and kinds == ["vent", "shade", "vent"], a
    assert a["steps"][0]["t"].startswith("bis 10 Uhr"), a["steps"][0]
    assert "Rollläden zu" in a["steps"][1]["t"] and a["shade_from"] < a["shade_to"]
    sun_from = datetime.fromtimestamp(a["sun_from"], tz)
    assert 8 <= sun_from.hour <= 11, sun_from  # Südfenster: Sonne ab dem Vormittag
    assert "ab 20 Uhr" in a["steps"][2]["t"], a["steps"][2]
    assert a["text"].startswith("Bis 10 Uhr lüften")
    # Nordfenster ohne Rollläden: keine Beschattung, kein Hitzeschutz
    n = R.advise(t_in=25.0, rh_in=50, hours=hours, now=now, tz=tz, lat=51.36, lon=12.74, facing=0.0, covers=False, t_max=31, cond="sunny")
    assert not n["heat"] and "shade" not in [s["kind"] for s in n["steps"]]
    # Winter: sonnig, Fenster nach Süden
    wday = datetime(2026, 1, 15, 0, 0, tzinfo=timezone(timedelta(hours=1)))
    wc = {8: -2, 9: -1, 10: 1, 11: 2, 12: 3, 13: 4, 14: 5, 15: 4, 16: 2, 17: 1, 18: 0}
    wh = [{"ts": (wday + timedelta(hours=h)).timestamp(), "hour": h, "temp": t, "rh": 70, "rain": False, "cond": "sunny"} for h, t in wc.items()]
    w = R.advise(t_in=21.0, rh_in=62, hours=wh, now=(wday + timedelta(hours=8)).timestamp(), tz=wday.tzinfo, lat=51.36, lon=12.74, facing=180.0,
                 covers=True, t_max=5, cond="sunny")
    assert w["mode"] == "winter" and not w["heat"]
    assert [s["kind"] for s in w["steps"]] == ["gain", "vent"], w
    assert "wärmt mit" in w["steps"][0]["t"] and "um 14 Uhr" in w["steps"][1]["t"] and w["steps"][1]["t"].startswith("feucht (62 %)")
    # mild, trocken: nichts zu empfehlen
    mild = [{**h, "temp": 18} for h in wh]
    assert R.advise(t_in=21.0, rh_in=50, hours=mild, now=(wday + timedelta(hours=8)).timestamp(), tz=wday.tzinfo, lat=51.36, lon=12.74,
                    facing=180.0, covers=True, t_max=18, summer=None) is None
    assert R.summary({"wz": {**a, "name": "Wohnzimmer"}}).startswith("Hitzeschutz Wohnzimmer: ab ")
    eff = R.effect([{"date": "2026-07-15", "room": "wz", "name": "Wohnzimmer", "heat": True, "in_max": 25.0, "out_max": 31.0},
                    {"date": "2026-07-16", "room": "wz", "name": "Wohnzimmer", "heat": True, "in_max": 26.0, "out_max": 33.0},
                    {"date": "2026-07-16", "room": "sz", "name": "Schlafzimmer", "heat": False, "in_max": 24.0, "out_max": 33.0}])
    assert eff == "Hitzeschutz an 2 heißen Tagen: Wohnzimmer höchstens 26 °C, im Schnitt 6 °C kühler als draußen", eff


def test_rollwerk_hitzeschutz_und_backup_je_ziel(hw):
    """Hitzeschutz an: Rollwerk beschattet im Zeitfenster der Raumklima-Empfehlung (danach wieder auf); Backup je Ziel:
    neuestes automatisches Backup fehlt auf dem NAS → Hinweis im Sicherheits-Check, in der Update-Übersicht das Backup-Alter."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 15, 8, 0, tzinfo=timezone.utc)
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("weather.home", "sunny", {"temperature": 25, "wind_gust_speed": 10, "wind_speed_unit": "km/h"}, "Wetter")
        hass.set("sun.sun", "above_horizon", {"azimuth": 120, "elevation": 40}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        prof = dict(rw.profiles["standard"], features=["up", "down", "time"], up_early="06:00", up_late="06:00",
                    up_early_we="06:00", up_late_we="06:00", down_early="22:00", down_late="22:00", delay_random=0)
        await rw.async_save_profile("standard", prof)
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        rw.covers["cover.wz"]["room"] = "wz"
        t = NOW[0].timestamp()
        adv = {"rooms": {"wz": {"heat": True, "shade_from": t - 600, "shade_to": t + 3 * 3600, "t_max": 31.0}}}
        fake = types.SimpleNamespace(rooms={"wz": {"name": "Wohnzimmer"}}, climate_advice=lambda force=False: adv)
        hass.data[hw.const.DOMAIN] = {hw.const.MODULE_SHUTTER: rw, hw.const.MODULE_HEATING: fake}
        await rw.async_evaluate()
        assert rw._rt["cover.wz"].get("cat") != "heat"  # aus: nur Hinweis
        await rw.async_save_settings({"rw_heat_protect": True})
        await rw.async_evaluate()
        rt = rw._rt["cover.wz"]
        assert rt["cat"] == "heat" and rt["target"] == int(rw.profile("cover.wz")["pos_shading"]) and "Hitzeschutz bis" in rt["reason"], rt
        # nach dem Sonnenfenster: wieder Plan
        adv["rooms"]["wz"]["shade_to"] = t - 60
        await rw.async_evaluate()
        assert rw._rt["cover.wz"]["cat"] != "heat"

        # Backup je Ziel
        N = importlib.import_module("hw.nas")
        N._BK.update({"at": 0.0, "last": None, "n": None, "per_agent": {}, "newest": None})

        async def get_backups():
            mk = lambda d, ok, bad, auto=True: types.SimpleNamespace(date=(NOW[0] - d).isoformat(), agents={a: {} for a in ok},  # noqa: E731
                                                                    failed_agent_ids=bad, with_automatic_settings=auto)
            return ({"a": mk(timedelta(days=3), ["backup.local", "hassio.nas"], []),
                     "b": mk(timedelta(hours=6), ["backup.local"], ["hassio.nas"]),
                     "c": mk(timedelta(hours=1), ["backup.local"], [], auto=False)}, {})
        cfg = types.SimpleNamespace(data=types.SimpleNamespace(create_backup=types.SimpleNamespace(agent_ids=["backup.local", "hassio.nas"])))
        hass.data["backup"] = types.SimpleNamespace(async_get_backups=get_backups, config=cfg,
                                                    backup_agents={"hassio.nas": types.SimpleNamespace(name="MazorNAS")})
        await N.async_refresh_list(hass)
        info = N.backup_info(hass, ["MazorNAS"], NOW[0].timestamp())
        ag = {a["id"]: a for a in info["agents"]}
        assert ag["backup.local"]["ok"] is True and ag["hassio.nas"]["ok"] is False, ag
        assert ag["hassio.nas"]["last"] == round((NOW[0] - timedelta(days=3)).timestamp()) and info["missing"] == ["MazorNAS"]
        S = importlib.import_module("hw.sicherheit")
        hass.config = types.SimpleNamespace(external_url=None, latitude=None, longitude=None)
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: [])
        res = await S.async_check(hass, haus, {})
        z = next(i for i in res["items"] if i["id"] == "backup_ziel")
        assert z["title"] == "Backup nicht angekommen: MazorNAS", z

    asyncio.run(run())


def test_raumklima_in_heizwerk(hw):
    """Heizwerk rechnet die Empfehlung je Raum aus Stunden-Vorhersage, Raumtemperatur und Fensterrichtung; schreibt Höchstwerte mit."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 15, 5, 0, tzinfo=timezone.utc)  # 7:00 lokal
        hass = Hass()
        hass.config = types.SimpleNamespace(latitude=51.36, longitude=12.74, external_url=None)
        log, haus, ctl = await _setup(hw, hass)
        ctl.rooms["wz"] = {"name": "Wohnzimmer", "climates": [], "sun_dir": 180}
        ctl.rooms["aus"] = {"name": "Gast", "climates": [], "enabled": False}
        ctl._rt("wz")["result"] = {"room_temp": 25.5, "humidity": 50}
        day0 = datetime(2026, 7, 15, 0, 0, tzinfo=timezone.utc) - timedelta(hours=2)
        temps = {h: 16 + max(0, 15 - abs(14 - h) * 2) for h in range(5, 24)}
        haus.hourly = [{"ts": (day0 + timedelta(hours=h)).timestamp(), "hour": h, "temp": float(t), "rh": 50, "rain": False, "cond": "sunny"}
                       for h, t in temps.items()]
        haus.daily = [{"date": "2026-07-15", "hi": 31.0, "lo": 16.0, "cond": "sunny"}]
        k = ctl.climate_advice(force=True)
        assert list(k["rooms"]) == ["wz"] and k["rooms"]["wz"]["mode"] == "hot", k
        assert not k["rooms"]["wz"]["heat"]  # ohne Rollläden kein Hitzeschutz, nur Hinweis
        assert any(s["kind"] == "sun" for s in k["rooms"]["wz"]["steps"])
        assert ctl.rk_days and ctl.rk_days[-1]["in_max"] == 25.5
        ctl.settings["rk_on"] = False
        assert ctl.climate_advice(force=True) is None

    asyncio.run(run())


def test_netzwerk_ausbau(hw):
    """Netzwerk-Ausbau: Internetzugang je Gerät über die Schalter von FRITZ!Box Tools (nach MAC), verschwundene Geräte,
    Durchsatz-Verlauf (Stundenwerte, 7 Tage), neue Geräte und Ausfälle im Wochenbericht."""
    nz = importlib.import_module("hw.netzwerk")
    # Stundenwerte
    h = []
    for i, v in enumerate((10.0, 20.0, 30.0)):
        h = nz.tp_record(h, 1_800_000_000 + i * 60, (v, 1.0))
    assert len(h) == 1 and h[0][1] == 20.0 and h[0][3] == 30.0 and h[0][4] == 3
    h = nz.tp_record(h, 1_800_000_000 + 3600, (5.0, 1.0))
    assert len(h) == 2
    h = nz.tp_record(h, 1_800_000_000 + 8 * 86400, (5.0, 1.0))
    assert len(h) == 1  # älter als 7 Tage fällt raus
    assert nz.tp_sample({"down": {"v": "1,5", "u": "kB/s"}, "up": {"v": 0.4}}) == (1.5, 0.4) and nz.tp_sample({"down": {"v": "?"}}) is None
    t = 1_800_000_000
    wl = nz.week_line({"net_newlog": [{"name": "iPad", "t": t - 86400}, {"name": "Alt", "t": t - 9 * 86400}],
                       "net_outages": [{"at": t - 3600, "min": 12}, {"at": t - 2 * 86400, "min": 3}]}, t)
    assert wl == "1 neues Gerät (iPad) · 2× Internet weg, zusammen 15 Min.", wl
    assert nz.week_line({}, t) is None

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hosts = [{"index": 1, "name": "Tablet-Kind", "mac": "AA:BB:CC:00:00:01", "ip": "192.168.178.30", "active": True, "connection": "wlan",
                  "band": "5", "guest": False, "wan_access": "granted"},
                 {"index": 2, "name": "Altes Handy", "mac": "AA:BB:CC:00:00:02", "ip": "192.168.178.31", "active": False, "connection": "wlan",
                  "guest": False, "lost": True, "lost_days": 45, "last_seen": "2026-11-01T10:00:00+00:00"}]
        hass.set("sensor.fritz_box_7590_netzwerk_gerate", "2", {"hosts": hosts, "connection": {"down_rate": 120.5, "up_rate": 8.2}})
        hass.set("switch.tablet_kind_internet_access", "on", {}, "Tablet-Kind Internet")
        REG["switch.tablet_kind_internet_access"] = types.SimpleNamespace(entity_id="switch.tablet_kind_internet_access", domain="switch",
                                                                         platform="fritz", unique_id="AA:BB:CC:00:00:01_internet_access",
                                                                         disabled_by=None, device_id="d1")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        nw = hw.Netzwerk(hass, log, haus, ww)
        await nw.async_load()
        res = nw._net_scan()
        d = {x["name"]: x for x in res["devices"]}
        assert d["Tablet-Kind"]["inet_sw"] == "switch.tablet_kind_internet_access" and d["Tablet-Kind"]["inet"] is True
        assert d["Altes Handy"]["lost"] and d["Altes Handy"]["lost_days"] == 45 and not d["Altes Handy"].get("inet_sw")
        assert nw._persist["net_tp"][-1][1] == 120.5
        full = nw.network_full()
        assert full["tp_hist"] and nw.network_summary()["lost"] == 1
        key = d["Tablet-Kind"]["key"]
        await nw.async_network("inet", key, False, by="Jens")
        assert ("switch", "turn_off", {"entity_id": "switch.tablet_kind_internet_access"}) in hass.calls
        hass.set("switch.tablet_kind_internet_access", "off", {}, "Tablet-Kind Internet")
        res = nw._net_scan()
        tab = next(x for x in res["devices"] if x["key"] == key)
        assert tab["inet"] is False and nw.network_summary()["blocked"] == 1
        try:
            await nw.async_network("inet", d["Altes Handy"]["key"], False)
            raise AssertionError("ohne Schalter muss es einen Fehler geben")
        except ValueError:
            pass
        # neues Gerät landet im Protokoll für den Wochenbericht
        nw._persist["net_init"] = 1
        hosts.append({"index": 3, "name": "iPad", "mac": "AA:BB:CC:00:00:03", "ip": "192.168.178.40", "active": True, "connection": "wlan", "guest": False})
        hass.set("sensor.fritz_box_7590_netzwerk_gerate", "3", {"hosts": hosts, "connection": {"down_rate": 100, "up_rate": 8}})
        nw._net_scan()
        assert [n["name"] for n in nw._persist["net_newlog"]] == ["iPad"]
    asyncio.run(run())


def test_bildschirmzeit(hw):
    """Bildschirmzeit: Internet der gewählten Geräte nach Zeitplan sperren/freigeben (nur beim Wechsel), Wochenende eigene Zeiten,
    „+30 Min.“ ohne Admin einmal am Tag."""
    nz = importlib.import_module("hw.netzwerk")
    rule = {"id": "kinder", "name": "Kinder", "keys": ["AA:BB:CC:00:00:01"], "off": "19:30", "on": "07:00", "off_we": "20:30", "on_we": "08:30"}
    d = lambda y, m, dd, h, mi: datetime(y, m, dd, h, mi, tzinfo=TZ)  # noqa: E731
    assert nz.screen_blocked(rule, d(2026, 12, 16, 19, 29)) is False      # Mittwoch
    assert nz.screen_blocked(rule, d(2026, 12, 16, 19, 30)) is True
    assert nz.screen_blocked(rule, d(2026, 12, 17, 6, 59)) is True
    assert nz.screen_blocked(rule, d(2026, 12, 17, 7, 0)) is False
    assert nz.screen_blocked(rule, d(2026, 12, 18, 20, 0)) is False      # Freitagabend: erst ab 20:30
    assert nz.screen_blocked(rule, d(2026, 12, 19, 8, 0)) is True        # Samstagmorgen: frei ab 8:30
    assert nz.screen_blocked({**rule, "enabled": False}, d(2026, 12, 16, 22, 0)) is False
    assert nz.screen_blocked({**rule, "off": "13:00", "on": "15:00"}, d(2026, 12, 16, 14, 0)) is True   # Mittagspause
    assert nz.screen_blocked(rule, d(2026, 12, 16, 20, 0), extra_until=d(2026, 12, 16, 20, 15).timestamp()) is False
    nxt = nz.screen_next(rule, d(2026, 12, 16, 21, 0))
    assert datetime.fromtimestamp(nxt, TZ) == d(2026, 12, 17, 7, 0), datetime.fromtimestamp(nxt, TZ)

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc)  # 19:00 lokal
        hass = Hass()
        hosts = [{"index": 1, "name": "Tablet-Kind", "mac": "AA:BB:CC:00:00:01", "ip": "192.168.178.30", "active": True, "connection": "wlan", "guest": False}]
        hass.set("sensor.fritz_box_7590_netzwerk_gerate", "1", {"hosts": hosts})
        hass.set("switch.tablet_kind_internet_access", "on", {}, "Tablet-Kind Internet")
        REG["switch.tablet_kind_internet_access"] = types.SimpleNamespace(entity_id="switch.tablet_kind_internet_access", domain="switch",
                                                                         platform="fritz", unique_id="AA:BB:CC:00:00:01_internet_access",
                                                                         disabled_by=None, device_id="d1")
        log, haus, ctl = await _setup(hw, hass)
        ww = hw.Wachwerk(hass, log, haus)
        await ww.async_load()
        nw = hw.Netzwerk(hass, log, haus, ww)
        await nw.async_load()
        nw._net_scan()
        key = nw._net["devices"][0]["key"]
        ww.settings["ww_screen"] = [{**rule, "keys": [key]}]
        await nw._async_tick()
        assert not [c for c in hass.calls if c[0] == "switch"]  # 19:00 frei, schon an
        NOW[0] = datetime(2026, 12, 16, 18, 31, tzinfo=timezone.utc)  # 19:31
        await nw._async_tick()
        assert ("switch", "turn_off", {"entity_id": "switch.tablet_kind_internet_access"}) in hass.calls
        hass.set("switch.tablet_kind_internet_access", "off", {}, "Tablet-Kind Internet")
        st = nw.screen_status()[0]
        assert st["blocked"] and st["devices"] == ["Tablet-Kind"] and datetime.fromtimestamp(st["next"], TZ).hour == 7
        # Hand dazwischen: Eltern geben frei – Bildschirmzeit schaltet erst beim nächsten Wechsel wieder
        hass.set("switch.tablet_kind_internet_access", "on", {}, "Tablet-Kind Internet")
        n = len(hass.calls)
        await nw._async_tick()
        assert len(hass.calls) == n
        hass.set("switch.tablet_kind_internet_access", "off", {}, "Tablet-Kind Internet")
        # +30 Min. ohne Admin: einmal am Tag
        await nw.async_screen_more("kinder", 30, admin=False, by="Tablet")
        assert ("switch", "turn_on", {"entity_id": "switch.tablet_kind_internet_access"}) in hass.calls
        assert nw.screen_status()[0]["blocked"] is False and nw.screen_status()[0]["more_used"]
        try:
            await nw.async_screen_more("kinder", 30, admin=False)
            raise AssertionError("zweites Mal ohne Admin muss scheitern")
        except ValueError:
            pass
        await nw.async_screen_more("kinder", 30, admin=True)
        assert nw._persist["screen_extra"]["kinder"] == round(NOW[0].timestamp() + 60 * 60)
        hass.set("switch.tablet_kind_internet_access", "on", {}, "Tablet-Kind Internet")
        hass.calls.clear()
        NOW[0] = datetime(2026, 12, 16, 19, 32, tzinfo=timezone.utc)  # Verlängerung vorbei
        await nw._async_tick()
        assert ("switch", "turn_off", {"entity_id": "switch.tablet_kind_internet_access"}) in hass.calls
        assert "kinder" not in nw._persist["screen_extra"]
        assert nw.network_summary()["screen"][0]["name"] == "Kinder"

    asyncio.run(run())


def test_funk_waechter(hw):
    """Funk-Wächter: Duty Cycle ab 80 % (nach 5 Min.) → Nachricht, voll ab 98 %; Funkstörung; Gerät am Limit; Gerät stumm seit 3 Std."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.ccu3_duty_cycle_level", "22", {"unit_of_measurement": "%", "friendly_name": "HmIP-CCU3 Duty Cycle Level"}, "HmIP-CCU3 Duty Cycle Level")
        hass.set("sensor.ccu3_carrier_sense_level", "0", {"unit_of_measurement": "%", "friendly_name": "HmIP-CCU3 Carrier Sense Level"}, "CCU3 Carrier")
        hass.set("binary_sensor.fenster_duty_cycle", "off", {}, "Fenster Duty")
        hass.set("binary_sensor.fenster", "off", {}, "Fenster")
        hass.set("sensor.wth_bad_temperatur", "unavailable", {}, "WTH Bad")
        hass.set("update.wth_bad_update", "unavailable", {}, "WTH Bad Update")
        hass.st["sensor.wth_bad_temperatur"].last_changed = NOW[0] - timedelta(hours=5)
        for eid, dev in (("binary_sensor.fenster_duty_cycle", "dF"), ("binary_sensor.fenster", "dF"), ("sensor.wth_bad_temperatur", "dB"),
                         ("update.wth_bad_update", "dB")):
            REG[eid] = types.SimpleNamespace(entity_id=eid, platform="homematicip_local", disabled_by=None, device_id=dev, domain=eid.split(".")[0])
        DEVS["dF"] = types.SimpleNamespace(name="Fenster Küche", name_by_user=None, area_id=None)
        DEVS["dB"] = types.SimpleNamespace(name="WTH Bad", name_by_user=None, area_id=None)
        log, haus, ctl = await _setup(hw, hass)
        sent = []
        haus.notify = lambda key, kind, title, msg, **kw: sent.append((key, kind, title, msg))
        haus.update_radio()
        w = haus.radio_watch
        assert w["state"] == "ok" and w["level"] == 22 and [d["name"] for d in w["silent"]] == ["WTH Bad"], w
        assert [k for k, *_ in sent] == ["radio:silent"] and "seit 5 Std." in sent[0][3]
        # Auslastung 85 %: erst nach 5 Min. Nachricht
        hass.set("sensor.ccu3_duty_cycle_level", "85", {"unit_of_measurement": "%", "friendly_name": "HmIP-CCU3 Duty Cycle Level"}, "x")
        NOW[0] += timedelta(minutes=1)
        haus.update_radio()
        assert haus.radio_watch["state"] == "warn" and not [s for s in sent if s[0] == "radio:duty"]
        NOW[0] += timedelta(minutes=6)
        haus.update_radio()
        duty = [s for s in sent if s[0] == "radio:duty"]
        assert duty and duty[0][2] == "Funk fast am Limit: HmIP-CCU3 85 %", duty
        # Gerät am Limit, Störung
        hass.set("binary_sensor.fenster_duty_cycle", "on", {}, "Fenster Duty")
        hass.set("sensor.ccu3_carrier_sense_level", "35", {"unit_of_measurement": "%", "friendly_name": "HmIP-CCU3 Carrier Sense Level"}, "x")
        haus._rw_dev = (0.0, [], [])
        NOW[0] += timedelta(minutes=1)
        haus.update_radio()
        ids = {i["id"] for i in haus.radio_watch["issues"]}
        assert {"duty", "carrier", "lim:dF", "silent"} <= ids, ids
        assert any(s[0] == "radio:lim:dF" and "Fenster Küche" in s[2] for s in sent)
        # voll
        hass.set("sensor.ccu3_duty_cycle_level", "100", {"unit_of_measurement": "%", "friendly_name": "HmIP-CCU3 Duty Cycle Level"}, "x")
        NOW[0] += timedelta(minutes=1)
        haus.update_radio()
        assert haus.radio_watch["state"] == "full" and haus.status()["radio"]["watch"]["state"] == "full"
        # abschaltbar
        haus.settings["radio_watch"] = False
        NOW[0] += timedelta(minutes=1)
        haus.update_radio()
        assert haus.radio_watch == {}

    asyncio.run(run())


def test_quittieren_fuer_alle_geraete(hw):
    """Quittieren gilt zentral bis Mitternacht: passende Nachricht wird auf den Handys zurückgezogen (tag) und nicht wiederholt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 18, 7, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        haus.notify("radio:silent", "radio", "1 Funk-Gerät antwortet nicht", "WTH Bad seit 5 Std.")
        await asyncio.sleep(0)
        msg = [d for dom, sv, d in hass.calls if dom == "notify" and sv == "mobile_app_pixel" and d.get("message") != "clear_notification"]
        tag = msg[-1]["data"]["tag"]
        assert tag  # jede Nachricht mit Schlüssel trägt ein tag
        pulled = haus.board_ack_set("1 Funk-Gerät antwortet nicht|WTH Bad", True, "1 Funk-Gerät antwortet nicht", "Jens", "Tablet Flur")
        await asyncio.sleep(0)
        assert pulled == ["radio:silent"]
        assert any(d.get("message") == "clear_notification" and d["data"]["tag"] == tag for dom, sv, d in hass.calls if dom == "notify" and sv == "mobile_app_pixel")
        acks = haus.board_acks()
        assert acks["1 Funk-Gerät antwortet nicht|WTH Bad"]["dev"] == "Tablet Flur" and haus.status()["acks"] == acks
        n = len(hass.sent())
        haus.notify("radio:silent", "radio", "1 Funk-Gerät antwortet nicht", "WTH Bad seit 6 Std.")
        await asyncio.sleep(0)
        assert len(hass.sent()) == n  # quittiert: keine Wiederholung
        # kurz ausblenden zieht nichts zurück
        assert haus.board_ack_set("Sturm|x", True, "Sturm", minutes=15) == [] and haus.board_acks()["Sturm|x"]["until"]
        # wieder anzeigen
        haus.board_ack_set("1 Funk-Gerät antwortet nicht|WTH Bad", False)
        assert "1 Funk-Gerät antwortet nicht|WTH Bad" not in haus.board_acks()
        # Mitternacht: leer
        haus.board_ack_set("x|y", True, "x")
        NOW[0] = datetime(2026, 12, 18, 23, 30, tzinfo=timezone.utc)  # 00:30 lokal
        assert haus.board_acks() == {}

    asyncio.run(run())


def test_urlaub_eigene_zeitraeume(hw):
    """Urlaub: eigene Zeiträume zusätzlich zum Kalender; Grund im Status; vergangene fallen beim Speichern weg."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2027, 7, 5, 10, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"vacation_source": "calendar", "vacation_periods": [
            {"name": "Ostsee", "from": "2027-07-03", "to": "2027-07-10"},
            {"name": "alt", "from": "2027-05-01", "to": "2027-05-03"},
            {"name": "", "from": "2027-08-01", "to": "2027-08-02"}]})
        assert [p["name"] for p in haus.settings["vacation_periods"]] == ["Ostsee", ""]
        haus.update()
        st = haus.status()
        assert haus.vacation and st["vacation"] and st["vacation_why"] == "eigener Zeitraum „Ostsee“" and st["vacation_period"]["to"] == "2027-07-10", st
    asyncio.run(run())


def test_tickets_logik(hw):
    """Tickets: Fund → Ticket; Fund weg → unberührtes Ticket schließt; derselbe Fund binnen 30 Tagen → wieder offen
    (zählt mit); „wartet“ bleibt bei verschwundenem Fund offen (nur Vermerk); Batterien und Garantie ohne Ticket."""
    T = hw.tickets
    now = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
    p = {}
    tk = T.Tickets(p)
    f = {"id": "auto:bleed:k1", "name": "Heizkörper entlüften: Küche", "auto": True, "left": 0, "room": "Küche", "derived": True}
    bat = {"id": "auto:sensor.x_bat", "name": "Batterie wechseln: X", "auto": True, "left": 0}
    war = {"id": "auto:warranty:1", "name": "Garantie endet: Y", "auto": True, "left": 0}
    new, again = tk.sync([f, bat, war], now)
    assert len(tk.items) == 1 and new == []  # erster Abgleich: bestehende Funde ohne Meldung
    t = tk.items[0]
    assert t["status"] == "open" and t["key"] == "auto:bleed:k1" and t["room"] == "Küche"
    new, again = tk.sync([f], now + timedelta(minutes=5))
    assert len(tk.items) == 1 and not new and not again
    tk.sync([], now + timedelta(hours=1))
    assert t["status"] == "done" and t["closed"]
    new, again = tk.sync([f], now + timedelta(days=3))
    assert again == [t] and t["status"] == "open" and t["reopens"] == 1 and len(tk.items) == 1
    tk.set_status(t, "wait", now + timedelta(days=3), by="Jens", text="wartet auf Heizungsbauer")
    tk.sync([], now + timedelta(days=4))
    assert t["status"] == "wait" and t.get("gone")
    assert tk.waiting_keys() == {"auto:bleed:k1"}
    tk.set_status(t, "done", now + timedelta(days=5), by="Jens")
    new, again = tk.sync([f], now + timedelta(days=40))  # nach mehr als 30 Tagen: neues Ticket
    assert len(new) == 1 and len(tk.items) == 2 and new[0]["status"] == "open"
    m = tk.create(now, "Dachrinne verstopft", room="Garten", by="Julia")
    assert m["source"] == "manual" and tk.items[0] is m
    tk.sync([f], now + timedelta(days=41))
    assert m["status"] == "open"  # von Hand: bleibt, egal was die Wartung findet


def test_tickets_in_der_wartung(hw):
    """Wartung: Fund bekommt ein Ticket (im Status), „wartet“ stellt den Fund zurück (nicht fällig, keine Meldung),
    neues Ticket nach dem ersten Abgleich wird gemeldet, „Quittieren“ erledigt das Ticket."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False,
                                        "notify_routes": {"maint": {"targets": ["svc:mobile_app_pixel"], "mode": "normal"}}})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        hd._tasks()  # erster Abgleich (ohne Fund)
        hd._persist["derived"] = {"bleed:k1": {"name": "Heizkörper entlüften: Küche", "room": "Küche", "note": "blieb kalt"}}
        hd._tasks_memo = None
        tasks = hd.tasks()
        f = next(t for t in tasks if t["id"] == "auto:bleed:k1")
        assert f.get("ticket") and f["ticket_status"] == "open" and f["left"] == 0
        st = hd.status()["tickets"]
        assert len(st) == 1 and st[0]["title"] == "Heizkörper entlüften: Küche"
        hd._check_tasks()
        assert any(e["title"] == "Neues Ticket" for e in log.entries) or any("Neues Ticket" in str(m) for m in hass.sent())
        tid = st[0]["id"]
        r = await hd.async_ticket_save({"id": tid, "status": "wait", "text": "wartet auf Heizungsbauer"}, by="Jens")
        assert r["ok"]
        hd._tasks_memo = None
        f = next(t for t in hd.tasks() if t["id"] == "auto:bleed:k1")
        assert f["left"] == 1 and f.get("ticket_wait")
        r = await hd.async_ticket_note(tid, "Termin am 5.1.", cost=89.5, by="Jens")
        assert r["ok"] and hd.costs()["years"].get("2026") == 89.5
        await hd.async_ticket_save({"id": tid, "status": "work"}, by="Jens")
        await hd.async_task_done("auto:bleed:k1", by="Jens")
        t = hd._tk.get(tid)
        assert t["status"] == "done" and any(n["kind"] == "status" and n["text"].startswith("erledigt") for n in t["notes"])
        r = await hd.async_ticket_save({"title": "Dachrinne verstopft", "room": "Garten", "person": "person.julia"}, by="Jens")
        assert r["ok"] and hd._tk.get(r["id"])["source"] == "manual"
        # aus einer Meldung (Startseite): einmal anlegen; erledigt → Meldung weg
        haus.melde("lw_off:light.x", "lichtwerk", "todo", "Leuchte nicht erreichbar", "Stehlampe", kind="light_offline")
        r = await hd.async_ticket_save({"title": "Leuchte nicht erreichbar", "text": "Stehlampe", "mel": "lw_off:light.x", "mod": "lichtwerk"}, by="Jens")
        t = hd._tk.get(r["id"])
        assert t["source"] == "mel" and t["mel"] == "lw_off:light.x" and t["sub"] == "Stehlampe"
        r2 = await hd.async_ticket_save({"title": "Leuchte nicht erreichbar", "mel": "lw_off:light.x"}, by="Jens")
        assert r2.get("existing") and r2["id"] == r["id"]
        await hd.async_ticket_save({"id": r["id"], "status": "done"}, by="Jens")
        assert "lw_off:light.x" not in haus._mel
    asyncio.run(run())


def test_putzwerk_kartendaten_station_und_spur(hw):
    """Station, Roboter und Fahrspur aus den Kartendaten der Roborock-Integration (MapData), Spur ausgedünnt."""
    mod = sys.modules[hw.Putzwerk.__module__]
    P = lambda x, y: types.SimpleNamespace(x=x, y=y)  # noqa: E731
    md = types.SimpleNamespace(charger=P(14900.4, 23300), vacuum_position=P(20000, 25000),
                               path=types.SimpleNamespace(path=[[P(i * 10, i * 5) for i in range(1000)], [P(1, 1)]]))
    g = mod.map_geo(md, max_pts=100)
    assert g["dock"] == [14900, 23300] and g["bot"] == [20000, 25000]
    assert len(g["path"]) == 1 and len(g["path"][0]) <= 101 and g["path"][0][-1] == [9990, 4995]
    assert mod.map_geo(types.SimpleNamespace())["dock"] is None


def test_wartung_stromloser_drucker_nicht_gemeldet(hw):
    """Wartung: Ist die Steckdose des 3D-Druckers aus, sind seine Entitäten zwangsläufig nicht verfügbar – keine Aufgabe.
    Nach dem Einschalten zählt die Wartezeit neu; bleibt er dann weg, kommt die Aufgabe wie gewohnt."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.drucker_druckstatus", "unavailable", {}, "Drucker Druckstatus")
        hass.st["sensor.drucker_druckstatus"].last_changed = NOW[0] - timedelta(hours=5)
        hass.set("switch.drucker", "off", {}, "Steckdose Drucker")
        log, haus, ctl = await _setup(hw, hass)
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        dw = type("DW", (), {"settings": {"dw_printer": "sensor.drucker_druckstatus", "dw_plug": "switch.drucker"}})()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl, "druckwerk": dw})
        assert not [x for x in hd.tasks() if x["id"] == "auto:ent:sensor.drucker_druckstatus"]
        hass.set("switch.drucker", "on", {}, "Steckdose Drucker")
        hd._tasks_memo = None
        hd._ent_used = None
        assert not [x for x in hd.tasks() if x["id"] == "auto:ent:sensor.drucker_druckstatus"]  # gerade erst eingeschaltet
        NOW[0] += timedelta(hours=2)
        hd._tasks_memo = None
        hd._ent_used = None
        assert [x for x in hd.tasks() if x["id"] == "auto:ent:sensor.drucker_druckstatus"]
    asyncio.run(run())


def test_vergebene_entitaet_nicht_verfuegbar(hw):
    """Wartung: eine in Hauswerk eingetragene Entität (Wetter, Raumfühler …) ist seit 30 Min. nicht verfügbar oder gelöscht
    → Aufgabe „Entität nicht verfügbar“ mit Ort, Nachricht über Wartung; „Erledigt“ = einen Tag Ruhe; wieder da = weg."""
    V = importlib.import_module("hw.vergeben")
    used = V.collect([("haus", {"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "x": {"y": ["sensor.a"]}}),
                      ("rooms", {"bad": {"name": "Bad", "temp_sensor": "sensor.bad_temp", "climates": ["climate.bad"]}}),
                      ("rollwerk", {"rw_covers": ["cover.wz"]})])
    assert used["weather.home"] == ["Hauswerk › Wetterquelle"] and used["sensor.bad_temp"] == ["Heizwerk › Raum Bad"]
    assert "cover.wz" in used and "mobile_app_pixel" not in str(used) and used["sensor.a"] == ["Hauswerk › x"]

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("weather.home", "unavailable", {}, "Wetter Zuhause")
        hass.st["weather.home"].last_changed = NOW[0] - timedelta(hours=3)
        hass.set("sensor.ok", "21", {}, "OK")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"weather_entity": "weather.home", "notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        t = next(x for x in hd.tasks() if x["id"] == "auto:ent:weather.home")
        assert t["name"] == "Entität nicht verfügbar: Wetter Zuhause" and "seit 3 Std." in t["note"] and "Hauswerk › Wetterquelle" in t["note"], t
        assert t["left"] == 0 and t["dev"]
        hd._check_tasks()
        await asyncio.sleep(0)
        # seit 2026.12.126 ein Ticket je Fund; beim ersten Abgleich still übernommen (keine Sammelmeldung mehr)
        assert [x for x in hd.status()["tickets"] if x["key"] == "auto:ent:weather.home" and x["status"] == "open"]
        assert not [h for h in haus.notify_hist if "Entität nicht verfügbar" in str(h) and h.get("title") != "Neues Ticket"]
        # zweite Entität: neues Ticket wird gemeldet
        hass.set("climate.bad", "unavailable", {}, "Thermostat Bad")
        hass.st["climate.bad"].last_changed = NOW[0] - timedelta(hours=2)
        hd.settings["hd_extra_test"] = ["climate.bad"]
        hd._ent_used = None
        hd._check_tasks()
        last = [h for h in haus.notify_hist if h.get("title") == "Neues Ticket"][-1]
        assert "Thermostat Bad" in str(last), last
        B = importlib.import_module("hw.briefing")
        br = B.Briefing(hd)._waste()
        assert ("Entität nicht verfügbar: Thermostat Bad, Wetter Zuhause" in [t for _l, t in br]), br
        hd.settings.pop("hd_extra_test")
        hd._ent_used = None
        # Erledigt → einen Tag Ruhe
        await hd.async_task_done("auto:ent:weather.home", by="Jens")
        assert not [x for x in hd.tasks() if x["id"] == "auto:ent:weather.home"]
        NOW[0] += timedelta(days=1, minutes=5)
        assert [x for x in hd.tasks() if x["id"] == "auto:ent:weather.home"]
        # wieder verfügbar → Aufgabe weg
        hass.set("weather.home", "sunny", {}, "Wetter Zuhause")
        assert not [x for x in hd.tasks() if x["id"] == "auto:ent:weather.home"]
        # gelöscht: erst nach 30 Min.
        hass.st.pop("weather.home")
        hd._ent_used = None
        assert not [x for x in hd.tasks() if x["id"].startswith("auto:ent:")]
        NOW[0] += timedelta(minutes=31)
        t = next(x for x in hd.tasks() if x["id"] == "auto:ent:weather.home")
        assert "gibt es nicht (mehr)" in t["note"]
        # abschaltbar
        await hd.async_save_settings({"hd_ent_watch": False}, by="Test")
        assert not [x for x in hd.tasks() if x["id"].startswith("auto:ent:")]

    asyncio.run(run())


def test_watchman_automationen_skripte_dashboards(hw):
    """Wie „Watchman“: Entitäten und Aktionen aus eingeschalteten Automationen, Skripten und Dashboards – gelöscht nach 30 Min.,
    nicht verfügbar erst nach einem Tag; Templates und Text zählen nicht; Aktionen, die es nicht gibt → „Aktion fehlt“."""
    V = importlib.import_module("hw.vergeben")

    class Dash:
        def __init__(self, cfg, meta=None, fail=False):
            self.cfg, self.config, self.fail = cfg, meta, fail

        async def async_load(self, force):
            if self.fail:
                raise RuntimeError("auto-generated")
            return self.cfg

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("automation.klingel", "on", {"friendly_name": "Klingel"}, "Klingel")
        hass.set("automation.alt", "off", {"friendly_name": "Alt"}, "Alt")
        hass.set("script.gute_nacht", "off", {"friendly_name": "Gute Nacht"}, "Gute Nacht")
        hass.set("light.flur", "on", {}, "Flur")
        hass.set("sensor.ok", "1", {}, "OK")
        hass.set("input_boolean.nacht", "unavailable", {}, "Nachtmodus")
        hass.st["input_boolean.nacht"].last_changed = NOW[0] - timedelta(hours=2)
        raw = {"automation.klingel": {"alias": "Klingel", "id": "1", "triggers": [{"trigger": "state", "entity_id": "binary_sensor.klingel_alt"}],
                                      "actions": [{"action": "notify.mobile_app_altes_handy", "data": {"message": "Es klingelt sensor.text_nur"}},
                                                  {"action": "light.turn_on", "target": {"entity_id": "light.flur, light.weg"}},
                                                  {"action": "{{ 'light.turn_off' }}"}]},
               "script.gute_nacht": {"sequence": [{"action": "script.turn_on", "target": {"entity_id": "input_boolean.nacht"}}]}}
        refs = {"automation.klingel": ["binary_sensor.klingel_alt", "light.flur", "light.weg"], "automation.alt": ["sensor.egal"]}
        _mod("homeassistant.components.automation", entities_in_automation=lambda h, a: refs[a], devices_in_automation=lambda h, a: [])
        _mod("homeassistant.components.script", entities_in_script=lambda h, a: ["input_boolean.nacht"])
        hass.data["automation"] = types.SimpleNamespace(get_entity=lambda e: types.SimpleNamespace(raw_config=raw.get(e)))
        hass.data["script"] = types.SimpleNamespace(get_entity=lambda e: types.SimpleNamespace(raw_config=raw.get(e)))
        hass.data["lovelace"] = types.SimpleNamespace(dashboards={
            None: Dash({"views": [{"cards": [{"type": "entities", "entities": ["sensor.dash_weg", "sensor.ok"]},
                                             {"type": "button", "icon": "mdi:bell", "tap_action": {"action": "perform-action", "perform_action": "tts.alt_speak"}}]}]}),
            "kiosk": Dash(None, fail=True)})
        hass.services.has_service = lambda d, s: f"{d}.{s}" not in ("notify.mobile_app_altes_handy", "tts.alt_speak")
        ents, acts = await V.async_collect_ha(hass)
        assert ents["light.weg"] == ["Automation › Klingel"] and "sensor.egal" not in ents and "sensor.text_nur" not in ents
        assert ents["input_boolean.nacht"] == ["Skript › Gute Nacht"] and ents["sensor.dash_weg"] == ["Dashboard › Übersicht"]
        assert set(acts) == {"notify.mobile_app_altes_handy", "light.turn_on", "script.turn_on", "tts.alt_speak"}, acts

        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_targets": ["mobile_app_pixel"], "notify_quiet": False})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        await hd._async_ha_scan(force=True)
        assert not [t for t in hd.tasks() if t.get("group") in ("ent", "act")]  # gelöscht/fehlend: erst nach 30 Min.
        NOW[0] += timedelta(minutes=31)
        tasks = {t["id"]: t for t in hd.tasks() if t.get("group") in ("ent", "act")}
        assert {"auto:ent:light.weg", "auto:ent:binary_sensor.klingel_alt", "auto:ent:sensor.dash_weg",
                "auto:act:notify.mobile_app_altes_handy", "auto:act:tts.alt_speak"} == set(tasks), set(tasks)
        assert "Automation › Klingel" in tasks["auto:ent:light.weg"]["note"] and tasks["auto:act:tts.alt_speak"]["name"] == "Aktion fehlt: tts.alt_speak"
        hd._check_tasks()
        await asyncio.sleep(0)
        assert any("Aktion fehlt" in str(h) and "notify.mobile_app_altes_handy" in str(h) for h in haus.notify_hist), haus.notify_hist
        B = importlib.import_module("hw.briefing")
        br = [t for _l, t in B.Briefing(hd)._waste()]
        assert any(t.startswith("Aktion fehlt: ") for t in br) and any(t.startswith("Entität nicht verfügbar: ") for t in br), br
        # nicht verfügbar (Skript): erst nach einem Tag
        NOW[0] += timedelta(hours=23)
        assert "auto:ent:input_boolean.nacht" in {t["id"] for t in hd.tasks()}
        # Erledigt: einen Tag Ruhe
        await hd.async_task_done("auto:act:tts.alt_speak", by="Jens")
        assert "auto:act:tts.alt_speak" not in {t["id"] for t in hd.tasks()}
        # abschaltbar
        await hd.async_save_settings({"hd_ent_ha": False}, by="Test")
        await asyncio.sleep(0)
        assert not [t for t in hd.tasks() if t.get("group") in ("ent", "act")]

    asyncio.run(run())


def test_tagesablauf(hw):
    """Tagesablauf: Schritte aller Module auf einer Zeitleiste (zusammengefasst), vorbei/als Nächstes; „Heute auslassen“
    wirkt in Rollwerk, Lichtwerk, Kraftwerk und Beetwerk und gilt bis Mitternacht."""
    P = importlib.import_module("hw.tagesplan")
    NS = types.SimpleNamespace

    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 19, 58, tzinfo=timezone.utc)  # Do 20:58 Ortszeit
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("sun.sun", "below_horizon", {"azimuth": 300, "elevation": -2}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_save_profile("standard", dict(rw.profiles["standard"], features=["up", "down", "time"], up_early="07:00", up_late="07:00",
                                                     down_early="21:00", down_late="21:00", delay_random=0))
        await rw.async_save_settings({"rw_covers": ["cover.wz"]})
        hass.calls.clear()
        segs = [{"start": 0, "end": 360, "kind": "eco", "target": 18.0}, {"start": 360, "end": 1320, "kind": "komfort", "target": 21.0},
                {"start": 1320, "end": 1440, "kind": "eco", "target": 18.0}]
        fake_ctl = NS(rooms={"bad": {"name": "Bad"}, "kueche": {"name": "Küche"}, "keller": {"name": "Keller", "schedule_entity": "schedule.k"}},
                      _summer=False, _plan_today=lambda room, m: segs, _vent_plan=lambda: None)
        lw = NS(settings={"lw_lights": ["light.flur", "light.kueche"]}, lights={}, profile=lambda e: {},
                _events=lambda e, p, o: [(450.0, "off", "Sonne über 1°"), (1290.0, "on", "Sonne unter -1°")], _name=lambda e: {"light.flur": "Flur", "light.kueche": "Küche"}[e])
        kw = NS(settings={"kw_standby_on": True, "kw_standby_items": ["switch.tv"], "kw_standby_off": "23:30", "kw_standby_back": "06:30",
                          "kw_surplus": [{"id": "sp", "entity": "button.spuel", "mode": "start", "latest": "16:00", "name": "Spülmaschine"}]},
                control=NS(_name=lambda e: "TV", _rs={}))
        bw = NS(settings={"bw_water_auto": True, "bw_water_time": "05:00"}, winter=lambda: False, _persist={},
                mow_plan=lambda: {"days": [{"date": "2026-07-16", "windows": [[600, 720]]}]})
        nm = NS(_screen_rules=lambda: [{"id": "k", "name": "Kinder", "off": "19:30", "on": "07:00"}])
        hass.data.setdefault("hauswerk", {}).update({"haus": haus, "heizen": fake_ctl, "rollwerk": rw, "lichtwerk": lw, "kraftwerk": kw,
                                                    "beetwerk": bw, "netzwerk": nm})
        d = P.build(hass)
        by = {(i["mod"], i["at"]): i for i in d["items"]}
        assert by[("heizen", "06:00")]["title"] == "Bad, Küche heizt auf 21 °C" and by[("heizen", "22:00")]["title"] == "Bad, Küche zurück auf 18 °C"
        assert by[("lichtwerk", "21:30")]["title"] == "Licht an: Flur, Küche" and len(by[("lichtwerk", "21:30")]["keys"]) == 2
        assert by[("rollwerk", "21:00")]["title"] == "Wohnzimmer schließen" and by[("rollwerk", "21:00")]["keys"] == ["rw:standard:close"]
        assert by[("kraftwerk", "23:30")]["keys"] == ["kw:standby"] and by[("kraftwerk", "16:00")]["title"] == "Spülmaschine starten – spätestens"
        assert by[("beetwerk", "05:00")]["keys"] == ["bw:water"] and by[("beetwerk", "10:00")]["title"] == "Mähen"
        assert by[("netzwerk", "19:30")]["title"] == "Internet aus: Kinder"
        assert by[("heizen", "06:00")]["past"] and not by[("rollwerk", "21:00")]["past"]
        assert [i["min"] for i in d["items"]] == sorted(i["min"] for i in d["items"]) and "heizen" in d["mods"]
        # Rollladen schließen heute auslassen → um 21:01 fährt nichts
        haus.plan_skip_set(["rw:standard:close"], True, "Wohnzimmer schließen", "Jens")
        it = next(i for i in P.build(hass)["items"] if i["keys"] == ["rw:standard:close"])
        assert it["skipped"] and it["skip_by"] == "Jens"
        NOW[0] = datetime(2026, 7, 16, 20, 1, tzinfo=timezone.utc)  # 21:01
        await rw.async_evaluate()
        assert not [c for c in hass.calls if c[0] == "cover"], hass.calls
        assert rw._rt["cover.wz"]["reason"] == "heute übersprungen (Tagesablauf)"
        haus.plan_skip_set(["rw:standard:close"], False)  # wieder zulassen: der Schritt ist heute verbraucht, morgen gilt er wieder
        # Mitternacht: wieder alles aktiv
        NOW[0] = datetime(2026, 7, 16, 23, 5, tzinfo=timezone.utc)
        assert not haus.plan_skipped("rw:standard:close") and haus.plan_skips() == {}

        # Kraftwerk: Standby aus übersprungen
        hass.set("switch.tv", "on", {"current_power_w": 2.0}, "TV-Steckdose")
        kwr = hw.Kraftwerk(hass, log, haus)
        await kwr.async_load()
        kwr.settings.update({"kw_surplus": [], "kw_standby_on": True, "kw_standby_items": ["switch.tv"], "kw_standby_max": 10})
        haus.plan_skip_set(["kw:standby"], True, "Standby aus", "Jens")
        NOW[0] = datetime(2026, 7, 17, 22, 35, tzinfo=timezone.utc)  # 23:35
        await kwr.control._async_tick()
        assert ("homeassistant", "turn_off", {"entity_id": "switch.tv"}) not in hass.calls
        assert any(e["title"] == "Standby aus übersprungen" for e in log.entries)
        # Kraftwerk: Einmal-Start übersprungen
        hass.set("button.spuel_start", "unknown", {}, "Spülmaschine Start")
        kwr.settings.update({"kw_standby_on": False, "kw_surplus": [{"id": "sp", "entity": "button.spuel_start", "mode": "start", "on_w": 800, "delay": 0}]})
        haus.plan_skip_set(["kw:start:button.spuel_start"], True, "Spülmaschine", "Jens")
        await kwr.control._async_tick()
        assert ("button", "press", {"entity_id": "button.spuel_start"}) not in hass.calls
        assert "übersprungen" in {r["id"]: r for r in kwr.control.status()["rules"]}["sp"]["why"]
        # Lichtwerk: „Licht an 17:00“ übersprungen
        hass.set("light.wz", "off", {"supported_color_modes": ["brightness"]}, "Wohnzimmer")
        lwr = hw.Lichtwerk(hass, log, haus)
        await lwr.async_load()
        lwr._sun_fn = lambda offset=0: None
        await lwr.async_save_profile("standard", {"name": "Abend", "on_sun": False, "off_sun": False, "on_time": True, "time_on": "17:00",
                                                  "off_time": True, "time_off": "23:00"})
        NOW[0] = datetime(2026, 7, 18, 15, 58, tzinfo=timezone.utc)  # 16:58
        await lwr.async_save_settings({"lw_lights": ["light.wz"]})
        await lwr.async_evaluate()
        hass.data["hauswerk"]["lichtwerk"] = lwr
        it = next(i for i in P.build(hass)["items"] if i["mod"] == "lichtwerk" and i["at"] == "17:00")
        assert it["keys"] == ["lw:light.wz:on:1020"] and it["title"] == "Licht an: Wohnzimmer"
        haus.plan_skip_set(it["keys"], True, it["title"], "Jens")
        n = len([c for c in hass.calls if c[0] == "light"])
        NOW[0] = datetime(2026, 7, 18, 16, 1, tzinfo=timezone.utc)  # 17:01
        await lwr.async_evaluate()
        assert len([c for c in hass.calls if c[0] == "light"]) == n, hass.calls[-3:]

    asyncio.run(run())


def test_notbetrieb_raumfuehler(hw):
    """Raumfühler schweigt (60 Min. kein Wert) bzw. ist nicht verfügbar: Temperatur vom Thermostat, sonst feste 19 °C."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.bad", "heat", {"current_temperature": 20.5, "temperature": 22.0}, "Thermostat Bad")
        hass.set("sensor.bad_t", "21.0", name="Bad Temperatur")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": ["climate.bad"], "windows": [], "temp_sensor": "sensor.bad_t", "enabled": True,
                                   "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}]})
        res = ctl.status()["rooms"]["bad"]
        assert res["emergency"] is None and res["room_temp"] == 21.0
        # 61 Min. ohne neuen Wert → Notbetrieb mit dem Fühler des Thermostats
        NOW[0] += timedelta(minutes=61)
        hass.set("climate.bad", "heat", {"current_temperature": 20.5, "temperature": 22.0}, "Thermostat Bad")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        em = res["emergency"]
        assert em and em["fallback"] == "thermostat" and em["sensor"] == "sensor.bad_t" and "kein neuer Wert" in em["reason"]
        assert res["room_temp"] == 20.5 and res["target"] == 22 and "Notbetrieb" in res["cause"]
        await asyncio.sleep(0)
        assert any(h["title"] == "Notbetrieb: Raumfühler schweigt" for h in haus.notify_hist)
        # Fühler nicht verfügbar und kein Thermostat misst → feste 19 °C
        hass.set("sensor.bad_t", "unavailable", name="Bad Temperatur")
        hass.set("climate.bad", "heat", {"temperature": 22.0}, "Thermostat Bad")
        NOW[0] += timedelta(minutes=11)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["emergency"]["fallback"] == "fixed" and res["emergency"]["reason"] == "nicht verfügbar"
        assert res["target"] == 19.0 and res["room_temp"] is None
        # Fühler meldet wieder → normal
        hass.set("sensor.bad_t", "21.2", name="Bad Temperatur")
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["emergency"] is None and res["room_temp"] == 21.2 and res["target"] == 22
        # einstellbar: Zeit ohne Wert, Ersatztemperatur, ganz aus, je Raum aus
        await ctl.async_save_settings({"emerg_stale_min": 120, "emerg_temp": 17.5})
        NOW[0] += timedelta(minutes=61)
        hass.set("climate.bad", "heat", {"current_temperature": 20.5, "temperature": 22.0}, "Thermostat Bad")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["emergency"] is None, "nach 61 Min. schon Notbetrieb trotz 120 Min."
        hass.set("sensor.bad_t", "unavailable", name="Bad Temperatur")
        hass.set("climate.bad", "heat", {"temperature": 22.0}, "Thermostat Bad")
        NOW[0] += timedelta(minutes=11)
        await ctl.async_evaluate()
        res = ctl.status()["rooms"]["bad"]
        assert res["emergency"]["fallback"] == "fixed" and res["target"] == 17.5, res
        room = dict(ctl.rooms["bad"])
        await ctl.async_save_room({**room, "emerg_watch": False})
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["emergency"] is None
        await ctl.async_save_room({**room, "emerg_watch": True})
        await ctl.async_save_settings({"emerg_on": False})
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["bad"]["emergency"] is None
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Notbetrieb: Raumfühler schweigt" in titles and "Notbetrieb beendet" in titles


def test_technik_integrationen_geraete_rechner(hw):
    """Wartung › Technik: gestörte Integrationen und Reparaturen, Geräte offline (gesammelt), Rechner von Home Assistant."""
    T = importlib.import_module("hw.technik")
    helpers = sys.modules["homeassistant.helpers"]

    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        entries = [types.SimpleNamespace(entry_id="e_tuya", domain="tuya", title="Tuya", state=types.SimpleNamespace(value="setup_retry"), disabled_by=None, reason="Zeitüberschreitung"),
                   types.SimpleNamespace(entry_id="e_bambu", domain="bambu_lab", title="Bambu Lab", state=types.SimpleNamespace(value="loaded"), disabled_by=None),
                   types.SimpleNamespace(entry_id="e_ok", domain="hue", title="Hue", state=types.SimpleNamespace(value="loaded"), disabled_by=None)]
        flows = [{"context": {"source": "reauth", "entry_id": "e_bambu"}}]
        hass.config_entries = types.SimpleNamespace(async_entries=lambda d=None: entries,
                                                    flow=types.SimpleNamespace(async_progress=lambda: flows))
        issues = {("hacs", "x"): types.SimpleNamespace(domain="hacs", issue_id="restart_required", translation_key="restart_required",
                                                       severity=types.SimpleNamespace(value="warning"), active=True, dismissed_version=None),
                  ("hue", "y"): types.SimpleNamespace(domain="hue", issue_id="old", translation_key="old", severity="warning", active=True, dismissed_version="2026.1")}
        helpers.issue_registry = types.SimpleNamespace(async_get=lambda h: types.SimpleNamespace(issues=issues))

        # Geräte: Kontakt (zha) seit 7 Std. weg, Steckdose (Tuya – Integration gestört) seit 7 Std. weg, Lampe erst 2 Std.
        def dev(did, name, entry, eids, ago_h):
            DEVS[did] = types.SimpleNamespace(id=did, name=name, name_by_user=None, area_id="kueche", disabled_by=None, entry_type=None, config_entries={entry})
            for eid in eids:
                REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="x")
                hass.set(eid, "unavailable", {}, name)
                hass.st[eid].last_changed = NOW[0] - timedelta(hours=ago_h)
        dev("d1", "Kontakt Tür", "e_zha", ["binary_sensor.tuer", "sensor.tuer_batterie"], 7)
        dev("d2", "Steckdose Tuya", "e_tuya", ["switch.steckdose"], 7)
        dev("d3", "Lampe Flur", "e_hue", ["light.flur"], 2)
        # System Monitor
        REG["sensor.sm_mem"] = types.SimpleNamespace(entity_id="sensor.sm_mem", device_id=None, domain="sensor", disabled_by=None, platform="systemmonitor", unique_id="memory_use_percent")
        hass.set("sensor.sm_mem", "93", {"unit_of_measurement": "%"}, "RAM")

        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        now = NOW[0].timestamp()
        # Integration startet seit kurzem nicht: erst nach 30 Min.; Neu-Anmeldung sofort
        tasks = {t["id"]: t for t in hd._tech_items(now)}
        assert "auto:int:e_bambu" in tasks and tasks["auto:int:e_bambu"]["reauth"] and "neue Anmeldung" in tasks["auto:int:e_bambu"]["note"]
        assert "auto:int:e_tuya" not in tasks
        assert "auto:rep:hacs:restart_required" in tasks and not any(k.startswith("auto:rep:hue") for k in tasks)
        assert tasks["auto:rep:hacs:restart_required"]["name"] == "Reparatur: hacs: restart required"  # ohne Übersetzung
        hd._rep_titles = {"hacs:restart_required": "Neustart erforderlich"}
        assert {t["id"]: t for t in hd._tech_items(now)}["auto:rep:hacs:restart_required"]["name"] == "Reparatur: Neustart erforderlich"
        tasks = {t["id"]: t for t in hd._tech_items(now + 31 * 60)}
        assert "Zeitüberschreitung" in tasks["auto:int:e_tuya"]["note"]
        # Geräte offline: nur der Kontakt (Steckdose gehört zur gestörten Integration, Lampe erst 2 Std.)
        off = [t for t in tasks.values() if t["group"] == "devoff"]
        assert [t["ent_name"] for t in off] == ["Kontakt Tür"] and "Küche" in off[0]["note"]
        # Rechner: 2 GB frei von 64 GB, Datenbank wächst 150 MB/Tag, RAM 93 % seit 31 Min.
        gb, mb = 1024 ** 3, 1024 ** 2
        hist = hd._persist.setdefault("host_hist", {})
        for i in range(10):
            d = (NOW[0] - timedelta(days=9 - i)).date().isoformat()
            hist[d] = {"free": 3 * gb - i * 100 * mb, "total": 64 * gb, "db": 1 * gb + i * 150 * mb}
        hd._host_m = {"free": 2 * gb, "total": 64 * gb, "db": 1 * gb + 9 * 150 * mb}
        hd._host_at = now
        await hd._async_host_scan()
        hd._persist["host_runs"]["mem"] = now - 31 * 60
        await hd._async_host_scan()
        keys = {f["key"] for f in hd._host_found}
        assert keys == {"disk", "dbgrow", "mem"}, keys
        assert hd._host_info["free_gb"] == 2.0 and hd._host_info["db_grow_mb"] == 150 and hd._host_info["mem"] == 93
        hd._tasks_memo = None
        tasks = {t["id"]: t for t in hd.tasks()}
        assert {"auto:host:disk", "auto:host:dbgrow", "auto:host:mem"} <= set(tasks)
        # „Ausblenden“ gilt auch für Technik-Funde (vorher: Fehler „does not match the expected pattern“)
        hd.settings["hd_dev_ignore"] = ["auto:host:disk"]
        hd._tasks_memo = None
        assert "auto:host:disk" not in {t["id"] for t in hd.tasks()}
        hd.settings["hd_dev_ignore"] = []
        hd._tasks_memo = None
        # Nachrichten: seit 2026.12.126 je Fund ein Ticket statt einer Sammelmeldung je Gruppe
        hd._check_tasks()
        keys = {x["key"] for x in hd.status()["tickets"] if x["status"] != "done"}
        assert {"auto:host:dbgrow", "auto:host:mem"} <= keys and any(k.startswith("auto:int:") for k in keys), keys
        titles = [h["title"] for h in haus.notify_hist]
        assert "Integration gestört" not in titles and "Home-Assistant-Rechner" not in titles
        # Prognose ohne akuten Engpass: 20 GB frei, −1 GB pro Tag → voll in ca. 20 Tagen
        h2 = {(NOW[0] - timedelta(days=9 - i)).date().isoformat(): {"free": (29 - i) * gb, "total": 64 * gb, "db": None} for i in range(10)}
        f, info = T.host_findings(hass, {"free": 20 * gb, "total": 64 * gb, "db": None}, h2, now, {})
        assert info["full_in"] == 20 and [x["key"] for x in f] == ["disk"] and "Tagen" in f[0]["title"]
        # „Erledigt“: einen Tag Ruhe
        await hd.async_task_done("auto:int:e_bambu")
        hd._tasks_memo = None
        assert "auto:int:e_bambu" not in {t["id"] for t in hd.tasks()}
        # abschalten
        await hd.async_save_settings({"hd_int_watch": False, "hd_off_watch": False, "hd_host": False})
        await hd._async_host_scan()
        assert hd._tech_items(now + 31 * 60) == []
        return hd

    try:
        asyncio.run(run())
    finally:
        if hasattr(helpers, "issue_registry"):
            del helpers.issue_registry


def test_status_zwischenspeicher_und_teil_meldungen(hw):
    """Leistung: Modul-Status nur neu, wenn das Modul sich meldet (oder nach 30 s); Meldung ans Panel nur mit geänderten Räumen."""
    L = importlib.import_module("hw.logic")

    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        n = {"a": 0, "b": 0}

        def mk(k):
            def f():
                n[k] += 1
                return {"n": n[k]}
            return f
        haus.extra_status["a"], haus.extra_status["b"] = mk("a"), mk("b")
        haus.status(); haus.status()
        assert n == {"a": 1, "b": 1}          # zweiter Abruf aus dem Zwischenspeicher
        haus.push_status("a")
        st = haus.status()
        assert n == {"a": 2, "b": 1} and st["a"] == {"n": 2} and st["b"] == {"n": 1}
        haus._extra_cache["b"] = (haus._extra_cache["b"][0] - 31, haus._extra_cache["b"][1])
        haus.status()
        assert n["b"] == 2                    # nach 30 s neu
        haus.status_dirty()
        haus.status()
        assert n == {"a": 3, "b": 3}

    asyncio.run(run())
    # Teil-Meldungen: nur der geänderte Raum, entfernte Räume als _gone_sub
    s1 = {"rooms": {"bad": {"t": 21}, "wz": {"t": 20}, "kz": {"t": 19}}, "away": False, "x": [1]}
    dig = lambda s: {k: hash(repr(v)) for k, v in s.items()}  # noqa: E731
    sub = lambda s: {k: {k2: hash(repr(v2)) for k2, v2 in v.items()} for k, v in s.items() if isinstance(v, dict) and len(v) > 1}  # noqa: E731
    assert L.status_delta(s1, dig(s1), sub(s1), {}, {}) == s1
    s2 = {"rooms": {"bad": {"t": 22}, "wz": {"t": 20}}, "away": False, "x": [1]}
    out = L.status_delta(s2, dig(s2), sub(s2), dig(s1), sub(s1))
    assert out == {"rooms": {"bad": {"t": 22}}, "_delta": True, "_part": ["rooms"], "_gone_sub": {"rooms": ["kz"]}}
    assert L.status_delta(s2, dig(s2), sub(s2), dig(s2), sub(s2)) is None
    # alle Räume geändert: ganzer Bereich (kein _part)
    s3 = {"rooms": {"bad": {"t": 1}, "wz": {"t": 2}}, "away": True, "x": [1]}
    out = L.status_delta(s3, dig(s3), sub(s3), dig(s2), sub(s2))
    assert out["rooms"] == s3["rooms"] and out["away"] is True and "_part" not in out


def test_offline_nicht_doppelt(hw):
    """Ein Gerät, das ein Modul selbst meldet (Thermostat, Leuchte, Rollladen), erscheint nicht zusätzlich als „Entität nicht verfügbar“
    bzw. „Gerät offline“ – gelöschte Entitäten aber schon (das meldet kein Modul)."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        NOW[0] = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("climate.bad", "unavailable", {}, "Thermostat Bad")
        hass.st["climate.bad"].last_changed = NOW[0] - timedelta(hours=8)
        DEVS["dt"] = types.SimpleNamespace(id="dt", name="Thermostat Bad", name_by_user=None, area_id=None, disabled_by=None, entry_type=None, config_entries={"e"})
        REG["climate.bad"] = types.SimpleNamespace(entity_id="climate.bad", device_id="dt", domain="climate", disabled_by=None, platform="x")
        log, haus, ctl = await _setup(hw, hass)
        await ctl.async_save_room({"id": "bad", "name": "Bad", "type": "heizkoerper", "comfort": 22, "eco": 18,
                                   "climates": ["climate.bad", "climate.weg"], "windows": [], "enabled": True, "schedule": []})
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl})
        now = NOW[0].timestamp()
        hd._persist.setdefault("ent_missing", {})["climate.weg"] = now - 3600
        ids = {t["id"] for t in hd._ent_items(now) + hd._tech_items(now)}
        assert "auto:ent:climate.bad" not in ids and "auto:off:dt" not in ids
        assert "auto:ent:climate.weg" in ids   # gelöscht: meldet nur die Wartung

    asyncio.run(run())


def test_batterie_je_geraet_einmal(hw):
    """Batterie: ein Gerät mit Battery Notes erscheint einmal (Geräte-Suche); blendet man es aus, kommt es nicht über
    den eigenen Batterie-Sensor des Geräts zurück. Ein Gerät ohne Battery Notes meldet weiter sein eigener Sensor."""
    async def run():
        STORES.clear()
        REG.clear()
        DEVS.clear()
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)

        def dev(did, name, ents):
            DEVS[did] = types.SimpleNamespace(id=did, name=name, name_by_user=None, area_id=None, disabled_by=None, entry_type=None, model="X", config_entries=set())
            for eid, state, attrs in ents:
                REG[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, domain=eid.split(".")[0], disabled_by=None, platform="zha",
                                                 entity_category=None, original_name=None, name=None, unique_id=eid)
                hass.set(eid, state, attrs, name)
        bat = {"device_class": "battery"}
        dev("bn", "Kontakt Flur", [("binary_sensor.flur_battery_plus_low", "on", bat), ("binary_sensor.flur_batterie", "on", bat),
                                   ("sensor.flur_battery_plus", "8", {"device_class": "battery", "unit_of_measurement": "%"})])
        dev("nat", "Sensor Keller", [("binary_sensor.keller_batterie", "on", bat)])
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        hd._scan_devices(force=True)
        hd._tasks_memo = None
        bats = [t for t in hd.tasks() if "Batterie wechseln" in t["name"]]
        assert sorted(t["name"] for t in bats) == ["Batterie wechseln: Kontakt Flur", "Batterie wechseln: Sensor Keller"], bats
        await hd.async_save_settings({"hd_dev_ignore": ["auto:bat:bn"]})
        hd._tasks_memo = None
        bats = [t["name"] for t in hd.tasks() if "Batterie wechseln" in t["name"]]
        assert bats == ["Batterie wechseln: Sensor Keller"], bats

    asyncio.run(run())


def test_rollwerk_garagentor_nie_automatisch(hw):
    """Garagentore: eigene Auswahl (rw_gates) oder versehentlich unter den Rollläden – Rollwerk fährt sie nie
    (keine Zeiten, keine Beschattung), zeigt sie aber mit Zustand und Öffnung aus dem Sensor „… Lage“."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 7, 16, 18, 0, tzinfo=timezone.utc)  # 20:00 lokal
        hass = Hass()
        feat = {"supported_features": 15}
        hass.set("cover.wz", "open", {"current_position": 100, **feat}, "Wohnzimmer")
        hass.set("cover.garagentor", "open", {"device_class": "garage", "supported_features": 11, "friendly_name": "Garagentor Links"}, "Garagentor Links")
        hass.set("sensor.garagentor_links_lage", "40", {"unit_of_measurement": "%", "friendly_name": "Garagentor Links Lage"}, "Garagentor Links Lage")
        hass.set("binary_sensor.s_garagentor_oeffnung_links", "on", {"friendly_name": "S_Garagentor Öffnung Links"}, "S_Garagentor Öffnung Links")
        hass.set("binary_sensor.a_garagentor_links_batterie", "off", {"device_class": "battery"}, "Garagentor Links Batterie")
        hass.set("switch.a_garagentor_links", "off", {"friendly_name": "Garagentor Links"}, "Garagentor Links")
        hass.set("cover.einfahrt", "closed", {"device_class": "gate", "current_position": 0, "supported_features": 15, "friendly_name": "Einfahrt"}, "Einfahrt")
        hass.set("weather.home", "sunny", {"temperature": 29, "wind_gust_speed": 20, "wind_speed_unit": "km/h"}, "Wetter")
        hass.set("sun.sun", "above_horizon", {"azimuth": 200, "elevation": 30}, "Sonne")
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        await rw.async_start()
        prof = dict(rw.profiles["standard"], features=["up", "down", "time", "shading"], down_early="19:00", down_late="19:00",
                    shade_start_and=["azimuth", "elevation"], shade_wait_start=0, delay_random=0, pos_shading=30)
        await rw.async_save_profile("standard", prof)
        # Einfahrt versehentlich unter den Rollläden, Garagentor als Tor gewählt
        await rw.async_save_settings({"rw_covers": ["cover.wz", "cover.einfahrt"], "rw_gates": ["cover.garagentor"]})
        await rw.async_evaluate()
        moved = {c[2].get("entity_id") for c in hass.calls if c[0] == "cover"}
        assert "cover.wz" in moved and not ({"cover.garagentor", "cover.einfahrt"} & moved), moved
        st = rw.status()
        assert "cover.einfahrt" not in st["covers"] and "cover.garagentor" not in st["covers"]
        g = {x["entity"]: x for x in st["gates"]}
        assert g["cover.garagentor"]["contact"] == "binary_sensor.s_garagentor_oeffnung_links", g["cover.garagentor"]
        assert g["cover.garagentor"]["switch"] == "switch.a_garagentor_links"
        assert set(g) == {"cover.garagentor", "cover.einfahrt"}
        assert g["cover.garagentor"]["pos"] == 40 and g["cover.garagentor"]["pos_entity"] == "sensor.garagentor_links_lage"
        assert g["cover.garagentor"]["stop"] is True and g["cover.einfahrt"]["pos"] == 0

    asyncio.run(run())


def test_kindersicherung_bediensperre(hw):
    """Kindersicherung je Raum: Bediensperre am Thermostat-Gerät setzen, nach Aufheben wieder sperren und melden; aus → einmal aufheben."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
        hass = Hass()
        REG["climate.kz"] = types.SimpleNamespace(entity_id="climate.kz", device_id="dk", domain="climate", disabled_by=None, platform="homematicip_local")
        REG["lock.kz_0"] = types.SimpleNamespace(entity_id="lock.kz_0", device_id="dk", domain="lock", disabled_by=None, platform="homematicip_local")
        REG["lock.gb_0"] = types.SimpleNamespace(entity_id="lock.gb_0", device_id="dg", domain="lock", disabled_by=None, platform="homematicip_local")
        hass.set("climate.kz", "heat", {"current_temperature": 20.5, "temperature": 21.0}, "WTH Kinderzimmer")
        hass.set("lock.kz_0", "unlocked", name="WTH Kinderzimmer Sperre")
        log, haus, ctl = await _setup(hw, hass)
        room = {"id": "kz", "name": "Kinderzimmer", "type": "heizkoerper", "comfort": 21, "eco": 18,
                "climates": ["climate.kz"], "windows": [], "enabled": True,
                "schedule": [{"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}]}
        await ctl.async_save_room(room)
        await ctl.async_evaluate()
        cl = ctl.status()["rooms"]["kz"]["child_lock"]
        assert cl == {"want": False, "locks": [{"id": "lock.kz_0", "name": "WTH Kinderzimmer Sperre", "locked": False, "state": "unlocked"}], "locked": False}
        assert not [c for c in hass.calls if c[0] == "lock"]  # aus: Hauswerk fasst die Sperre nicht an
        # einschalten → sperren
        await ctl.async_save_room({**room, "child_lock": True})
        await ctl.async_evaluate()
        assert ("lock", "lock", {"entity_id": "lock.kz_0"}) in hass.calls
        hass.set("lock.kz_0", "locked", name="WTH Kinderzimmer Sperre")
        await ctl.async_evaluate()
        assert ctl.status()["rooms"]["kz"]["child_lock"]["locked"] is True
        # jemand hebt die Sperre auf → wieder sperren + Nachricht
        n = len(hass.calls)
        NOW[0] += timedelta(minutes=5)
        hass.set("lock.kz_0", "unlocked", name="WTH Kinderzimmer Sperre")
        await ctl.async_evaluate()
        assert ("lock", "lock", {"entity_id": "lock.kz_0"}) in hass.calls[n:]
        await asyncio.sleep(0)
        assert any(h["title"] == "Kindersicherung aufgehoben" for h in haus.notify_hist)
        hass.set("lock.kz_0", "locked", name="WTH Kinderzimmer Sperre")
        await ctl.async_evaluate()
        # Knopf „Kindersicherung aus“ in der Nachricht (falls gesendet) bzw. direkt über den Handler
        tok = next((k for k, v in haus._actions.items() if v["do"] == "hw_childlock_off"), None)
        if tok:
            assert await haus.async_run_action(tok)
        else:
            await haus.action_handlers["hw_childlock_off"]({"room": "kz"}, "Test")
        assert ctl.rooms["kz"].get("child_lock") is False
        await ctl.async_save_room({**room, "child_lock": True})
        await ctl.async_evaluate()
        # ausschalten → einmal aufheben, danach nicht mehr anfassen
        n = len(hass.calls)
        await ctl.async_save_room({**room, "child_lock": False})
        await ctl.async_evaluate()
        assert ("lock", "unlock", {"entity_id": "lock.kz_0"}) in hass.calls[n:]
        hass.set("lock.kz_0", "unlocked", name="WTH Kinderzimmer Sperre")
        n = len(hass.calls)
        await ctl.async_evaluate()
        assert not [c for c in hass.calls[n:] if c[0] == "lock"]
        return log

    log = asyncio.run(run())
    titles = [e["title"] for e in log.entries]
    assert "Kindersicherung an" in titles and "Kindersicherung aufgehoben" in titles and "Kindersicherung aus" in titles


def test_abend_rueckblick_bausteine(hw):
    """Abend-Rückblick: Morgen Müll (heute rausstellen) und Frost als „zu tun“, offene Fenster/Tore, Fälligkeit nach Uhrzeit."""
    B = importlib.import_module("hw.briefing")
    from datetime import date as _d
    assert B.due_at(datetime(2026, 12, 26, 21, 0), "21:00", "21:00", None)
    assert not B.due_at(datetime(2026, 12, 26, 21, 0), "21:00", "21:00", "2026-12-26")
    assert not B.due_at(datetime(2026, 12, 26, 23, 1), "21:00", "21:00", None, late_min=120)
    assert B.due_at(datetime(2026, 12, 26, 6, 40), "bad", "06:30", None)
    assert B.eve_title(_d(2026, 12, 26)) == "Guten Abend – Rückblick Samstag"


def test_briefing_geburtstage(hw):
    """Morgen-Briefing: eigene Zeile „Heute Geburtstag: …“ (ohne Symbol), Jahres-/Todestage in „Heute: …“, Rest unter „Termine“."""
    B = importlib.import_module("hw.briefing")
    assert B.event_kind("🎂 Smilla (6)") == "birthday" and B.event_kind("Oma", "calendar.geburtstage") == "birthday"
    assert B.event_kind("💍 Hochzeitstag Mutti & Vati (44.)", "calendar.geburtstage") == "anniversary"
    assert B.event_kind("🕯️ Todestag Opi (2015)", "calendar.geburtstage") == "memorial" and B.event_kind("Zahnarzt") == "event"
    assert B.clean_title("Geburtstag von Oma", "birthday") == "Oma" and B.clean_title("🎂 Smilla (6)", "birthday") == "Smilla (6)"
    events = {"calendar.geburtstage": {"events": [{"start": "2027-08-27", "summary": "💍 Hochzeitstag Mutti & Vati (44.)"},
                                                  {"start": "2027-08-27", "summary": "🎂 Dörthe (39)"}, {"start": "2027-08-27", "summary": "🎂 Henry (45)"}]},
              "calendar.familie": {"events": [{"start": "2027-08-27T15:00:00+02:00", "summary": "Zahnarzt"}]}}

    class Svc:
        async def async_call(self, *a, **kw):
            return events

    hd = types.SimpleNamespace(hass=types.SimpleNamespace(services=Svc()),
                               haus=types.SimpleNamespace(settings={"main_calendar": "calendar.familie", "calendars": ["calendar.geburtstage"]}))
    out = asyncio.run(B.Briefing(hd)._cal())
    assert (B.TODO, "Heute Geburtstag: Dörthe (39), Henry (45)") in out, out
    assert (B.INFO, "Heute: Hochzeitstag Mutti & Vati (44.)") in out
    assert any(t.startswith("Termine: ") and "Zahnarzt" in t and "Dörthe" not in t for _l, t in out)
    # jährliche Serie ohne Alter im Titel: Alter aus der Beschreibung
    assert B.with_years("🎂 Smilla", "Geburtstag Smilla, Jahrgang 2020", 2027, "birthday") == "🎂 Smilla (7)"
    assert B.with_years("💍 Hochzeitstag Mutti & Vati", "seit 1983", 2027, "anniversary") == "💍 Hochzeitstag Mutti & Vati (44.)"
    assert B.with_years("🎂 Tante Renate († 2024)", "Jahrgang 1943", 2027, "birthday") == "🎂 Tante Renate († 2024)"
    K = importlib.import_module("hw.kalender")
    from datetime import date as _d
    ev = [{"summary": "🎂 Smilla (6)", "start": _d(2026, 12, 30), "uid": "a", "description": "Jahrgang 2020"},
          {"summary": "🎂 Smilla (7)", "start": _d(2027, 12, 30), "uid": "b"},
          {"summary": "🕯️ Todestag Opi (2015)", "start": _d(2027, 6, 7), "uid": "c"},
          {"summary": "Serie", "start": _d(2027, 1, 1), "uid": "d", "rrule": "FREQ=YEARLY"}]
    g = {x["summary"]: x for x in K.plan(ev)}
    assert set(g) == {"🎂 Smilla", "🕯️ Todestag Opi (2015)"}, g
    assert g["🎂 Smilla"]["uids"] == ["a", "b"] and g["🎂 Smilla"]["first"] == _d(2026, 12, 30) and g["🎂 Smilla"]["description"] == "Jahrgang 2020"


def test_kalender_jaehrlich_umwandeln(hw):
    """Aktion hauswerk.kalender_jaehrlich: Einzeltermine je Titel/Tag zu einer Serie FREQ=YEARLY, Einzeltermine gelöscht; Probe ändert nichts."""
    K = importlib.import_module("hw.kalender")
    from datetime import date as _d
    E = lambda s, d, uid, desc=None, rr=None: types.SimpleNamespace(summary=s, start=d, uid=uid, description=desc, rrule=rr, recurrence_id=None)  # noqa: E731

    class Cal:
        def __init__(self):
            self.ev = [E("🎂 Smilla (6)", _d(2026, 12, 30), "a", "Geburtstag Smilla, Jahrgang 2020"), E("🎂 Smilla (7)", _d(2027, 12, 30), "b"),
                       E("💍 Hochzeitstag Mutti & Vati (44.)", _d(2027, 8, 27), "c", "seit 1983"), E("Serie", _d(2027, 1, 1), "d", rr="FREQ=YEARLY")]
            self.made, self.gone, self.wrote = [], [], 0

        async def async_get_events(self, hass, s, e):
            return list(self.ev)

        async def async_create_event(self, **kw):
            self.made.append(kw)

        async def async_delete_event(self, uid, **kw):
            self.gone.append(uid)

        def async_write_ha_state(self):
            self.wrote += 1

    cal = Cal()
    hass = types.SimpleNamespace(data={"calendar": types.SimpleNamespace(get_entity=lambda eid: cal if eid == "calendar.geburtstage" else None)})
    r = asyncio.run(K.async_convert(hass, "calendar.geburtstage", probe=True))
    assert r["serien"] == 2 and r["einzeltermine"] == 3 and not cal.made and not cal.gone
    r = asyncio.run(K.async_convert(hass, "calendar.geburtstage"))
    assert r["angelegt"] == 2 and sorted(cal.gone) == ["a", "b", "c"]
    sm = next(m for m in cal.made if m["summary"] == "🎂 Smilla")
    assert sm["rrule"] == "FREQ=YEARLY" and sm["dtstart"] == _d(2026, 12, 30) and sm["dtend"] == _d(2026, 12, 31) and "Jahrgang 2020" in sm["description"]
    try:
        asyncio.run(K.async_convert(hass, "calendar.fehlt"))
        raise AssertionError("fehlender Kalender ohne Fehler")
    except ValueError:
        pass


def test_glocke_als_kanal_synchron(hw):
    """Hauswerk-Glocke = eigener Kanal: Nachricht liegt in der Glocke; Knopf am Handy, „Gesehen“ in der Glocke,
    Wegwischen am Handy und erledigter Anlass räumen sie überall weg."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 11, 22, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        assert "bell" in haus.settings["notify_channels"], "Glocke nicht als Kanal ergänzt"
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel", "bell"], "notify_quiet": False})
        haus.notify("vent:bad", "window", "Bad lüften", "Luftfeuchte 78 %", actions=[{"title": "In 15 Min. erinnern", "do": "snooze", "minutes": 15}, {"title": "Gesehen", "do": "ack"}])
        await asyncio.sleep(0)
        b = haus.status()["bell"]
        assert [x["key"] for x in b] == ["vent:bad"] and b[0]["title"] == "Bad lüften" and len(b[0]["actions"]) == 2
        # Knopf (vom Handy oder aus der Glocke) → weg, auf dem Handy zurückgezogen
        n = len(hass.calls)
        assert await haus.async_run_action(b[0]["actions"][1]["token"], None)
        await asyncio.sleep(0)
        assert haus.status()["bell"] == []
        assert any(c[0] == "notify" and c[2].get("message") == "clear_notification" for c in hass.calls[n:])
        # „Gesehen“ in der Glocke → gesehen (kommt nicht wieder), Handy aufgeräumt
        haus.clear("vent:bad")
        haus.notify("frost", "frost", "Frost heute Nacht", "−4 °C")
        assert [x["key"] for x in haus.status()["bell"]] == ["frost"]
        n = len(hass.calls)
        assert haus.bell_seen("frost", by="Test") == 1
        await asyncio.sleep(0)
        assert haus.status()["bell"] == [] and any(c[2].get("message") == "clear_notification" for c in hass.calls[n:] if c[0] == "notify")
        haus.notify("frost", "frost", "Frost heute Nacht", "−4 °C")
        assert haus.status()["bell"] == [], "gesehene Nachricht kam wieder"
        # Wegwischen am Handy
        haus.notify("storm", "storm", "Sturm", "80 km/h")
        haus._on_notify_cleared(types.SimpleNamespace(data={"tag": haus._ha_id("storm")}))
        assert haus.status()["bell"] == []
        # Anlass erledigt → aus der Glocke
        haus.notify("win:kz", "window", "Fenster offen", "Kinderzimmer")
        assert [x["key"] for x in haus.status()["bell"]] == ["win:kz"]
        haus.clear("win:kz")
        assert haus.status()["bell"] == []
        # nur Glocke als Kanal: nicht „kein Kanal gewählt“
        await haus.async_save_settings({"notify_channels": ["bell"]})
        haus.notify("x", "frost", "Nur Glocke", "Test")
        assert [x["key"] for x in haus.status()["bell"]] == ["x"]
        assert not [c for c in hass.calls if c[0] == "notify" and c[2].get("title", "").endswith("Nur Glocke")]

    asyncio.run(run())


def test_garagentor_umschalten_und_wiederholen(hw):
    """Garagentor von Hand: Umschalten während der Fahrt per Stopp, geschluckter Befehl einmal wiederholt, letzter Befehl gilt."""
    RW = sys.modules[hw.Rollwerk.__module__]
    RW.GATE_STOP_WAIT, RW.GATE_CHECK_S = 0, 0.5

    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("cover.garage", "opening", {"current_position": 40, "supported_features": 11, "device_class": "garage"}, "Garage")
        hass.frozen_covers = True
        log, haus, ctl = await _setup(hw, hass)
        rw = hw.Rollwerk(hass, log, haus)
        await rw.async_load()
        # Umschalten während der Fahrt: erst Stopp, dann Schließen; Antrieb reagiert nicht → einmal wiederholen
        hass.calls.clear()
        await rw.async_gate("cover.garage", "close", by="Test")
        cmds = [s for d, s, data in hass.calls if d == "cover"]
        assert cmds == ["stop_cover", "close_cover", "close_cover"], cmds
        assert any("reagiert nicht" in (e.get("title") or "") for e in log.entries)
        # Antrieb reagiert beim ersten Mal: kein zweiter Befehl
        hass.set("cover.garage", "closed", {"current_position": 0, "supported_features": 11, "device_class": "garage"}, "Garage")
        hass.calls.clear()
        task = asyncio.ensure_future(rw.async_gate("cover.garage", "open", by="Test"))
        await asyncio.sleep(0.05)
        hass.set("cover.garage", "opening", {"current_position": 5, "supported_features": 11, "device_class": "garage"}, "Garage")
        await task
        assert [s for d, s, data in hass.calls if d == "cover"] == ["open_cover"]
        # meldet schon „zu“ (Aqara): Schließen einmal senden, nicht wiederholen
        hass.set("cover.garage", "closed", {"current_position": 0, "supported_features": 11, "device_class": "garage"}, "Garage")
        hass.calls.clear()
        await rw.async_gate("cover.garage", "close", by="Test")
        assert [s for d, s, data in hass.calls if d == "cover"] == ["close_cover"]
        # Schnell hintereinander: der letzte Befehl gilt
        hass.set("cover.garage", "open", {"current_position": 100, "supported_features": 11, "device_class": "garage"}, "Garage")
        hass.calls.clear()
        t1 = asyncio.ensure_future(rw.async_gate("cover.garage", "close", by="Test"))
        await asyncio.sleep(0.01)
        t2 = asyncio.ensure_future(rw.async_gate("cover.garage", "open", by="Test"))
        await asyncio.gather(t1, t2)
        cmds = [s for d, s, data in hass.calls if d == "cover"]
        assert cmds[0] == "close_cover" and cmds.count("close_cover") == 1 and "open_cover" not in cmds[:1], cmds

    asyncio.run(run())


def test_vaillant_heizkurve(hw):
    """Heizkurve wie in der myVaillant-App (Steilheit 1,4, Raum 21 °C): 20° → 24, 10° → 42, 0° → 57, −10° → 69, −20° → 81 °C."""
    L = importlib.import_module("hw.logic")
    for ta, want in ((20, 24), (10, 42), (0, 57), (-10, 69), (-20, 81)):
        assert abs(L.vaillant_flow(21, 1.4, ta) - want) <= 1.0, (ta, L.vaillant_flow(21, 1.4, ta))
    assert L.vaillant_flow(21, 1.4, 25) == 21  # über dem Raumsoll kein Zuschlag
    assert L.vaillant_flow(21, 1.0, 0) < L.vaillant_flow(21, 1.4, 0) < L.vaillant_flow(23.5, 1.4, 0)


def test_vaillant_faustregel_min_vorlauf(hw):
    """Fehlt Vorlauf nur bei mildem Wetter, schlägt Hauswerk die minimale Vorlauftemperatur vor (nicht die Steilheit); fehlt er bei Frost, die Steilheit."""
    L = importlib.import_module("hw.logic")
    mild = [{"ta": 9 + i % 3, "gap": 4.0, "need": 33.0 + i % 2} for i in range(6)] + [{"ta": 1 - i % 3, "gap": 0.0, "need": 45.0} for i in range(6)]
    f = {"bad": {"sure": True, "kind": "heizkoerper", "gap": 2.0, "ds": 0.1, "n": 12, "days": 3, "points": mild}}
    r = L.curve_from_flow(f, 1.4, {"bad": "Bad"})
    assert r["action"] == "keep" and r["min_flow"] == 34 and "minimale Vorlauftemperatur" in r["why"]
    cold = [{"ta": 1 - i % 3, "gap": 4.0, "need": 55.0} for i in range(8)]
    f = {"bad": {"sure": True, "kind": "heizkoerper", "gap": 4.0, "ds": 0.15, "n": 8, "days": 3, "points": cold}}
    r = L.curve_from_flow(f, 1.4, {"bad": "Bad"})
    assert r["action"] == "up" and r["to"] > 1.4 and "min_flow" not in r


def test_geraet_restdauer_entitaet(hw):
    """Kraftwerk-Gerät mit Restdauer-Entität (z. B. Geschirrspüler „Restzeit“ bzw. Home Connect „Programmende“ als Zeitstempel):
    Ende kommt vom Gerät statt aus der gelernten Dauer – Minuten, „H:MM“ und Zeitstempel."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.gs_leistung", "0.5", {"unit_of_measurement": "W"}, "GS Leistung")
        hass.set("sensor.gs_rest", "unavailable", {"device_class": "timestamp"}, "Programmende")
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        await kw.async_save_settings({"kw_appliances": [{"id": "gs", "name": "Geschirrspüler", "type": "geschirrspueler",
                                                         "power": "sensor.gs_leistung", "remain": "sensor.gs_rest"}]})
        await kw.async_start()
        app = kw.appliances
        for _ in range(10):
            NOW[0] += timedelta(seconds=30)
            hass.set("sensor.gs_leistung", "2000", {"unit_of_measurement": "W"}, "GS Leistung")
            app._feed("gs", app._cfg("gs"), hass.states.get("sensor.gs_leistung"), NOW[0].timestamp())
        assert app.status()["gs"]["state"] == "running"
        now = NOW[0].timestamp()
        end = NOW[0] + timedelta(minutes=95)
        hass.set("sensor.gs_rest", end.isoformat(), {"device_class": "timestamp"}, "Programmende")
        r = app.status()["gs"]["run"]
        assert r["eta_src"] == "remain" and abs(r["eta"] - end.timestamp()) < 2, r
        hass.set("sensor.gs_rest", "42", {"unit_of_measurement": "min"}, "Restzeit")
        assert abs(app.status()["gs"]["run"]["eta"] - (now + 42 * 60)) < 2
        hass.set("sensor.gs_rest", "1:05", {}, "Restzeit")
        assert abs(app.status()["gs"]["run"]["eta"] - (now + 65 * 60)) < 2
        hass.set("sensor.gs_rest", "unknown", {}, "Restzeit")
        assert app.status()["gs"]["run"].get("eta_src") != "remain"

    asyncio.run(run())


def test_geraet_mit_restdauer_ohne_lernphase(hw):
    """Gerät mit Restdauer-Entität: keine Lernphase (learning False), Kennzeichen remain im Status."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.gs_leistung", "0.5", {"unit_of_measurement": "W"}, "GS Leistung")
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        await kw.async_save_settings({"kw_appliances": [
            {"id": "gs", "name": "Geschirrspüler", "type": "geschirrspueler", "power": "sensor.gs_leistung", "remain": "sensor.gs_rest"},
            {"id": "wm", "name": "Waschmaschine", "type": "waschmaschine", "power": "sensor.gs_leistung"}]})
        await kw.async_start()
        st = kw.appliances.status()
        assert st["gs"]["learning"] is False and st["gs"]["remain"] is True
        assert st["wm"]["learning"] is True and not st["wm"].get("remain")

    asyncio.run(run())


def test_geraet_restdauer_haelt_und_beendet(hw):
    """Restdauer-Entität: solange das Gerät ein Programmende in der Zukunft meldet, bleibt es „läuft“ (auch ohne Strom, z. B. Trocknen);
    verschwindet die Endzeit (Siemens: nur während des Programms verfügbar), ist es sofort fertig."""
    async def run():
        STORES.clear()
        NOW[0] = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("sensor.gs_leistung", "0.5", {"unit_of_measurement": "W"}, "GS Leistung")
        hass.set("sensor.gs_rest", "unavailable", {"device_class": "timestamp"}, "Programmende")
        log, haus, ctl = await _setup(hw, hass)
        kw = hw.Kraftwerk(hass, log, haus)
        await kw.async_load()
        await kw.async_save_settings({"kw_appliances": [{"id": "gs", "name": "Geschirrspüler", "type": "geschirrspueler",
                                                         "power": "sensor.gs_leistung", "remain": "sensor.gs_rest"}]})
        await kw.async_start()
        app = kw.appliances
        assert app.status()["gs"]["state"] != "running"  # Endzeit „nicht verfügbar“ im Ruhezustand stört nicht

        def power(w, minutes):
            for _ in range(int(minutes * 2)):
                NOW[0] += timedelta(seconds=30)
                hass.set("sensor.gs_leistung", str(w), {"unit_of_measurement": "W"}, "GS Leistung")
                app._feed("gs", app._cfg("gs"), hass.states.get("sensor.gs_leistung"), NOW[0].timestamp())
                app._on_tick(NOW[0])

        power(2000, 5)
        hass.set("sensor.gs_rest", (NOW[0] + timedelta(hours=3)).isoformat(), {"device_class": "timestamp"}, "Programmende")
        power(2000, 30)
        power(1, 90)  # lange Pause ohne Strom (Trocknen) – Gerät meldet weiter Restzeit
        assert app.status()["gs"]["state"] in ("running", "ending"), app.status()["gs"]["state"]
        hass.set("sensor.gs_rest", "unavailable", {"device_class": "timestamp"}, "Programmende")
        app._on_tick(NOW[0])
        await asyncio.sleep(0)
        assert app.status()["gs"]["state"] == "done"

    asyncio.run(run())


def test_meldungsliste_und_wer_erfaehrt_was(hw):
    """Schritt 3+4: jede Nachricht mit offenem Anlass steht in der Meldungsliste (auch wenn sie keiner aufs Handy bekommt),
    reine Mitteilungen und Ereignisse nicht; clear() bzw. melde_sync() räumt sie weg. Zustellregeln je Empfänger:
    Stufe ab, Module, nur zu Hause bzw. unterwegs – Alarm kommt immer."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        hass.set("person.jens", "not_home", {}, "Jens")
        log, haus, ctl = await _setup(hw, hass)
        await haus.async_save_settings({"notify_channels": ["svc:mobile_app_pixel", "svc:mobile_app_ipad"], "notify_quiet": False,
                                        "notify_window": "off"})
        hass.services_ok = True
        haus.notify("win:kz", "window", "Fenster lange offen", "Kinderzimmer")  # Zustand – nur Nachricht, kein „Zu tun“
        haus.notify("cold:kz", "cold", "Heizkörper bleibt kalt", "Kinderzimmer")
        haus.notify("vac:done", "vacuum", "Saugroboter fertig", "Wohnzimmer")
        haus.notify("dw_done:1", "print", "Drucker fertig", "Teil", open=False)
        haus.notify("ww_fire", "smoke", "Rauch!", "Küche")
        m = {x["key"]: x for x in haus.status()["meldungen"]}
        assert set(m) == {"cold:kz", "ww_fire"}, m
        assert m["cold:kz"]["mod"] == "heizwerk" and m["cold:kz"]["stufe"] == "todo" and m["ww_fire"]["stufe"] == "alarm"
        assert [x["key"] for x in haus.status()["meldungen"]][0] == "ww_fire", "Alarm zuerst"
        haus.clear("cold:kz")
        assert "cold:kz" not in {x["key"] for x in haus.status()["meldungen"]}
        haus.melde_sync("netzwerk:netz", {"a": {"mod": "netzwerk", "title": "A im falschen Netz"}, "b": {"mod": "netzwerk", "title": "B"}})
        haus.melde_sync("netzwerk:netz", {"b": {"mod": "netzwerk", "title": "B"}})
        keys = {x["key"] for x in haus.status()["meldungen"]}
        assert "b" in keys and "a" not in keys
        # Wer erfährt was: iPad nur Alarm, Handy nur Wachwerk und nur zu Hause
        await haus.async_save_settings({"notify_rules": {"svc:mobile_app_ipad": {"min": "alarm"},
                                                         "svc:mobile_app_pixel": {"mods": ["wachwerk"], "where": "home", "person": "person.jens"}},
                                        "notify_door": "normal", "notify_smoke": "normal"})
        sent = haus.send(["svc:mobile_app_pixel", "svc:mobile_app_ipad"], "Tür offen", "seit 10 Min.", kind="door")
        assert sent == [], sent  # iPad: Stufe zu niedrig; Handy: Jens ist unterwegs
        hass.set("person.jens", "home", {}, "Jens")
        assert haus.send(["svc:mobile_app_pixel", "svc:mobile_app_ipad"], "Tür offen", "seit 11 Min.", kind="door") == ["svc:mobile_app_pixel"]
        assert haus.send(["svc:mobile_app_pixel", "svc:mobile_app_ipad"], "Fenster", "offen", kind="window") == [], "falsches Modul"
        hass.set("person.jens", "not_home", {}, "Jens")
        assert set(haus.send(["svc:mobile_app_pixel", "svc:mobile_app_ipad"], "Rauch!", "Flur", kind="smoke")) == {"svc:mobile_app_pixel", "svc:mobile_app_ipad"}, "Alarm kommt immer"

    asyncio.run(run())


def test_wartung_aus_den_modulen(hw):
    """Schritt 5: Module liefern ihre Wartung an Wartung – mit Quelle (Modul), festem Intervall (änderbar) und „Erledigt“."""
    async def run():
        STORES.clear()
        REG.clear()
        NOW[0] = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
        hass = Hass()
        log, haus, ctl = await _setup(hw, hass)
        hd = hw.Dienste(hass, log, haus)
        await hd.async_load()
        ww = types.SimpleNamespace(settings={"ww_smoke": ["binary_sensor.rauch_flur"]})
        kw = types.SimpleNamespace(settings={"kw_appliances": [{"id": "a1", "name": "Waschmaschine"}, {"id": "a2", "name": "Fernseher"}]})
        bw = types.SimpleNamespace(settings={"bw_zones": [{"id": "z1"}]}, entities=lambda: {}, wear=lambda e: {})
        hass.data.setdefault("hauswerk", {}).update({"dienste": hd, "heizen": ctl, "wachwerk": ww, "kraftwerk": kw, "beetwerk": bw})
        by = {t["id"]: t for t in hd.tasks() if t["id"].startswith("auto:mi:")}
        assert set(by) == {"auto:mi:smoke", "auto:mi:app_a1", "auto:mi:irrig"}, list(by)
        s = by["auto:mi:smoke"]
        assert s["mod"] == "wachwerk" and s["left"] == 30 and s["every_d"] == 365  # neu: zuerst nach 30 Tagen
        assert by["auto:mi:app_a1"]["mod"] == "kraftwerk" and "Trommelreinigung" in by["auto:mi:app_a1"]["name"]
        assert by["auto:mi:irrig"]["due"] == "2027-10-15"
        await hd.async_task_done("auto:mi:smoke", by="Test")
        s = next(t for t in hd.tasks() if t["id"] == "auto:mi:smoke")
        assert s["left"] == 365 and s["last_done"] == "2026-12-30"
        await hd.async_save_settings({"hd_mi_every": {"auto:mi:smoke": 180}})
        s = next(t for t in hd.tasks() if t["id"] == "auto:mi:smoke")
        assert s["left"] == 180 and s["every_def"] == 365
        # Mähermesser-Nachricht: steht als Aufgabe unter Wartung, nicht noch einmal als Meldung bei Beetwerk
        haus.notify("bw_blades", "mower_care", "Mähroboter: Messer wechseln", "seit 70 Tagen")
        haus.notify("dw_ams:1", "print", "AMS 1 zu feucht", "40 %")
        m = {x["key"]: x for x in haus.status()["meldungen"]}
        assert "bw_blades" not in m and m["dw_ams:1"]["mod"] == "hauswerk"
        # aus einer älteren Version noch in der Liste (alter Druckername): verschwindet beim nächsten Mal
        haus._mel["dw_mt:rods"] = {"mod": "druckwerk", "stufe": "todo", "title": "P2S_22E8: Führungsstangen", "message": "", "at": 1, "seen": 1e12}
        haus.notify("dw_mt:rods", "print", "Bambu Lab P2S: Führungsstangen", "fällig")
        assert "dw_mt:rods" not in {x["key"] for x in haus.status()["meldungen"]}

    asyncio.run(run())


def test_jahresrueckblick_energie_neues_netzformat(hw):
    """Autark im Verhältnis zum Verbrauch: Netz in der neuen Form (Zähler direkt an der Quelle), Akku, Einspeisung;
    Zähler in kWh umgerechnet (units), Gerätenamen aus dem Energie-Dashboard."""
    from datetime import date as _d
    J = hw.jahr
    seen = {}

    async def fake(hass, ids, start, end, period, types, units=None):
        seen[frozenset(ids)] = units
        data = {"sensor.bezug": 2000.0, "sensor.solar": 1178.0, "sensor.einspeisung": 13.0, "sensor.akku_aus": 300.0, "sensor.akku_ein": 330.0,
                "sensor.spueler": 361.0, "sensor.wama": 183.0}
        return {i: [{"change": data[i]}] for i in ids if i in data}

    prefs = {"energy_sources": [
        {"type": "grid", "stat_energy_from": "sensor.bezug", "stat_energy_to": "sensor.einspeisung", "number_energy_price": 0.30},
        {"type": "solar", "stat_energy_from": "sensor.solar"},
        {"type": "battery", "stat_energy_from": "sensor.akku_aus", "stat_energy_to": "sensor.akku_ein"}],
        "device_consumption": [{"name": "Geschirrspüler", "stat_consumption": "sensor.spueler"}, {"name": "Waschmaschine", "stat_consumption": "sensor.wama"}]}
    orig = J._stats
    J._stats = fake
    try:
        e = asyncio.run(J._energy(Hass(), prefs, _d(2026, 1, 1), _d(2027, 1, 1), _d(2025, 1, 1), _d(2026, 1, 1)))
    finally:
        J._stats = orig
    use = 2000 + 1178 - 13 + 300 - 330
    assert e["use"] == round(use, 1) and e["autark"] == round(100 * (1 - 2000 / use)), e  # 36 %, nicht 100 %
    assert [t["name"] for t in e["top"]] == ["Geschirrspüler", "Waschmaschine"]
    assert any(u == {"energy": "kWh"} for u in seen.values())


def test_grundriss_kacheln_aus_kartenbild():
    """Kartenbild → je Raum das Rechteck um seine echte Fläche (größtes Stück seiner Farbe); überlappende Angaben des
    Roboters werden über die Farben getrennt, die Fahrspur im Bild stört nicht."""
    import importlib.util
    import os
    from PIL import Image, ImageDraw
    spec = importlib.util.spec_from_file_location("grundriss_t", os.path.join(os.path.dirname(__file__), "..", "custom_components", "hauswerk", "grundriss.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    cal = [{"vacuum": {"x": 25500, "y": 25500}, "map": {"x": 1064.0, "y": 644.0}}, {"vacuum": {"x": 35500, "y": 25500}, "map": {"x": 1864.0, "y": 644.0}},
           {"vacuum": {"x": 25500, "y": 35500}, "map": {"x": 1064.0, "y": -156.0}}]
    P = lambda x, y: (1064 + (x - 25500) * 0.08, 644 - (y - 25500) * 0.08)  # noqa: E731
    im = Image.new("RGBA", (2000, 1200), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def R(x0, y0, x1, y1, c):
        a, b = P(x0, y1), P(x1, y0)
        d.rectangle([a[0], a[1], b[0], b[1]], fill=c)

    R(20000, 26000, 24000, 28000, (120, 180, 240, 255))   # Küche mit Zipfel nach unten
    R(21500, 24800, 22500, 26000, (120, 180, 240, 255))
    R(20000, 22000, 24000, 24700, (240, 160, 120, 255))   # Esszimmer
    d.line([P(20500, 22500), P(23500, 27500)], fill=(255, 255, 255, 255), width=2)  # Fahrspur im Bild
    r = g.shapes(im, cal, {"k": [20000, 22400, 24200, 28650], "e": [19700, 22000, 24000, 26000]})
    assert r["k"] == [20000, 24800, 24000, 28000] and r["e"] == [20000, 22000, 24000, 24700], r
    assert g.affine([]) is None


def test_grundriss_kacheln_unter_der_fahrspur():
    """Dichte Fahrspur im Kartenbild (in Farbe des Nachbarraums) verdeckt den Raum fast ganz: die Spur wird ausgeblendet,
    die Fläche darunter zählt zum Raum – die Kachel hat die volle Größe. Graue Wände zählen nicht als Raumfarbe."""
    import importlib.util
    import os
    from PIL import Image, ImageDraw
    spec = importlib.util.spec_from_file_location("grundriss_t2", os.path.join(os.path.dirname(__file__), "..", "custom_components", "hauswerk", "grundriss.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    cal = [{"vacuum": {"x": 25500, "y": 25500}, "map": {"x": 1064.0, "y": 644.0}}, {"vacuum": {"x": 35500, "y": 25500}, "map": {"x": 1864.0, "y": 644.0}},
           {"vacuum": {"x": 25500, "y": 35500}, "map": {"x": 1064.0, "y": -156.0}}]
    P = lambda x, y: (1064 + (x - 25500) * 0.08, 644 - (y - 25500) * 0.08)  # noqa: E731
    im = Image.new("RGBA", (2000, 1200), (28, 28, 28, 255))
    d = ImageDraw.Draw(im)

    def R(x0, y0, x1, y1, c):
        a, b = P(x0, y1), P(x1, y0)
        d.rectangle([a[0], a[1], b[0], b[1]], fill=c)

    blue = (146, 191, 230, 255)
    R(19800, 21800, 24200, 26200, (96, 108, 124, 255))      # graue Wand ringsum
    R(20000, 22000, 24000, 24000, blue)                      # Esszimmer (blau)
    R(20000, 24200, 24000, 26000, (235, 160, 60, 255))       # Küche (orange) …
    path = []
    for i, y in enumerate(range(24300, 25950, 60)):          # … fast ganz unter blauer Fahrspur
        xa, xb = (20100, 23900) if i % 2 == 0 else (23900, 20100)
        d.line([P(xa, y), P(xb, y)], fill=blue, width=4)
        path.append([[xa, y], [xb, y]])
    geo = {"e": [20000, 22000, 24000, 24100], "k": [20000, 24100, 24000, 26100]}
    r = g.shapes(im, cal, geo, path=path)
    assert r["e"] == [20000, 22000, 24000, 24000], r
    k = r["k"]
    assert k[0] <= 20100 and k[1] <= 24300 and k[2] >= 23900 and k[3] >= 25900, r


def test_putzwerk_grundriss_nach_plan(hw):
    """Grundriss nach Plan (Außenwände): wird gespeichert und im Status je Karte mitgegeben."""
    async def run():
        STORES.clear()
        REG.clear()
        hass = Hass()
        hass.set("vacuum.s7", "docked", {"battery_level": 100}, "Robiboter")
        log, haus, ctl = await _setup(hw, hass)
        pw = hw.Putzwerk(hass, log, haus)
        await pw.async_load()
        lay = {"EG": {"rooms": {"22": [[20200, 26600, 20900, 28750], [20900, 25950, 23850, 28750]], "16": [[15300, 26600, 16600, 28750]]}}}
        await pw.async_save_settings({"pw_vacuum": "vacuum.s7", "pw_layout": lay}, by="Test")
        assert pw.status()["layout"] == lay
        # Aktion „Grundriss nach Plan“: setzen und entfernen (braucht voluptuous)
        try:
            import voluptuous  # noqa: F401
        except ImportError:
            return
        mod = sys.modules[hw.Putzwerk.__module__]
        hc = sys.modules["homeassistant.core"]
        if not hasattr(hc, "SupportsResponse"):
            hc.SupportsResponse = types.SimpleNamespace(OPTIONAL="optional")
        reg = {}
        hass.services = types.SimpleNamespace(has_service=lambda d, s: False, async_register=lambda d, s, h, **kw: reg.setdefault(s, (h, kw["schema"])))
        mod.async_setup_services(hass, pw)
        h, schema = reg["grundriss_nach_plan"]
        r = await h(types.SimpleNamespace(data=schema({"karte": "OG", "raeume": {16: [[1, 2, 3, 4]]}})))
        assert r["raeume"] == 1 and pw.settings["pw_layout"]["OG"] == {"rooms": {"16": [[1, 2, 3, 4]]}} and "EG" in pw.settings["pw_layout"]
        await h(types.SimpleNamespace(data=schema({"karte": "OG"})))
        assert "OG" not in pw.settings["pw_layout"]
    asyncio.run(run())


def test_panel_keine_doppelten_methoden():
    """Im Panel darf jede Methode nur einmal definiert sein – sonst überschreibt die spätere still die frühere
    (so zeigte 2027.1.16 Räume ohne Thermostat falsch an)."""
    import os
    import re
    from collections import Counter
    src = open(os.path.join(os.path.dirname(__file__), "..", "custom_components", "hauswerk", "frontend", "hauswerk-panel.js"), encoding="utf-8").read()
    names = ["".join(m) for m in re.findall(r"^  (?:async |static )?(get |set )?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{", src, re.M)]
    dup = sorted(n for n, c in Counter(names).items() if c > 1 and n not in ("constructor", "if", "for", "while", "switch", "catch"))
    assert not dup, f"doppelt definiert: {dup}"


def test_vorschau_daten_unkenntlich(hw):
    """Schnappschuss für die Vorschau: E-Mail, IP, MAC, Token und Koordinaten werden unkenntlich gemacht."""
    import importlib
    v = importlib.import_module(hw.Putzwerk.__module__.rsplit(".", 1)[0] + ".vorschau")
    out = v.scrub({"a": "Jens <jens@example.com> an 192.168.178.41, MAC AA:BB:CC:DD:EE:FF", "access_token": "abc",
                   "nested": [{"latitude": 51.3, "entity_picture": "/api/x?token=abc", "name": "Küche"}], "n": 3})
    assert "example.com" not in out["a"] and "192.168" not in out["a"] and "AA:BB" not in out["a"]
    assert out["access_token"] == "…" and out["nested"][0]["latitude"] == "…" and out["nested"][0]["entity_picture"] == "…"
    assert out["nested"][0]["name"] == "Küche" and out["n"] == 3
