"""Hauswerk: Haussteuerung für Home Assistant mit eigenem Seitenmenü-Panel.

Module:
- Heizwerk (intern „heizen“): raumweise Heizungsregelung mit Fensterpause, Heizplänen und Anwesenheit
- Kern (core.py): Anwesenheit, Urlaub, Wetter, Darstellung – gilt für alle Module
- Protokoll: was wann warum entschieden wurde (für alle Module)
- Rollwerk (intern „rollwerk“): Rollläden mit Profilen nach dem Vorbild der Cover Control Automation
- Kraftwerk (intern „kraftwerk“): Energiefluss – Solar, Netz, Batterie, Verbrauch
- Lichtwerk (intern „lichtwerk“): Licht nach dem Vorbild des Blueprints „Smart Light“
- Beetwerk (intern „beetwerk“): Garten – Mähroboter und Bewässerung
- Wachwerk (intern „wachwerk“): Sicherheit – Rauch, CO, Wasser, Warnungen, Türen, Alarmanlage, Klingel
- Putzwerk (intern „putzwerk“): Saugroboter mit Garage
- Druckwerk (intern „druckwerk“): 3D-Drucker mit Steckdose
- Hausdienste (intern „dienste“): Wartung, Wochenbericht, Jahresrückblick
"""
from __future__ import annotations

import logging
import re
import os

from homeassistant.components import frontend, panel_custom
from aiohttp import web
from homeassistant.components.http import KEY_HASS, HomeAssistantView, StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import api
from .const import (
    DOMAIN,
    MODULE_HEATING,
    MODULE_HOUSE,
    MODULE_LIGHT,
    MODULE_GARDEN,
    MODULE_SECURITY,
    MODULE_CLEAN,
    MODULE_NETWORK,
    MODULE_PRINT,
    MODULE_SERVICES,
    MODULE_LOG,
    MODULE_POWER,
    MODULE_SHUTTER,
    NAME,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_URL,
    PLATFORMS,
    STATIC_URL,
)
from .controller import Heizen
from .core import Haus
from .kraftwerk import Kraftwerk
from .lichtwerk import Lichtwerk
from .beetwerk import Beetwerk
from .dienste import Dienste
from .wachwerk import Wachwerk
from .putzwerk import Putzwerk
from .druckwerk import Druckwerk
from .netzwerk_modul import Netzwerk
from .log import Protokoll
from .rename import async_track_renames
from .rollwerk import Rollwerk

_LOGGER = logging.getLogger(__name__)

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")
PANEL_FILE = "hauswerk-panel.js"
DASHBOARD_FILE = "hauswerk-dashboard.js"


class HauswerkCamView(HomeAssistantView):
    """Standbilder der Garten-Wache – nur angemeldet (das Panel holt dafür eine signierte Adresse)."""

    url = "/api/hauswerk/cam/{name}"
    name = "api:hauswerk:cam"
    requires_auth = True

    async def get(self, request, name: str):
        if not re.fullmatch(r"\d{10}(_\d)?\.jpg", name):
            return web.Response(status=404)
        hass = request.app[KEY_HASS]
        path = hass.config.path("hauswerk_cam", name)
        if not await hass.async_add_executor_job(os.path.isfile, path):
            return web.Response(status=404)
        return web.FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


async def _async_register_panel(hass: HomeAssistant) -> None:
    key = f"{DOMAIN}_static_registered"
    if not hass.data.get(key):
        hass.http.register_view(HauswerkCamView())
        await hass.http.async_register_static_paths(
            # Zwischenspeichern erlaubt: die Adresse enthält die Version (?v=…), ein Update lädt also neu.
            # Liegt hauswerk-panel.js.gz daneben, liefert Home Assistant die komprimierte Datei (≈ 1/5 der Größe).
            [StaticPathConfig(STATIC_URL, FRONTEND_DIR, cache_headers=True)]
        )
        hass.data[key] = True

    mtime = await hass.async_add_executor_job(
        os.path.getmtime, os.path.join(FRONTEND_DIR, PANEL_FILE)
    )
    # Dashboard-Strategie „custom:hauswerk“ auf jeder Seite verfügbar machen (kleine Datei, lädt das Panel erst bei Bedarf)
    if not hass.data.get(f"{DOMAIN}_dashboard_js"):
        frontend.add_extra_js_url(hass, f"{STATIC_URL}/{DASHBOARD_FILE}?v={int(mtime)}")
        hass.data[f"{DOMAIN}_dashboard_js"] = True
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title=NAME,
        sidebar_icon=PANEL_ICON,
        module_url=f"{STATIC_URL}/{PANEL_FILE}?v={int(mtime)}",
        require_admin=False,
        config={},
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    log = Protokoll(hass)
    await log.async_load()
    # Hauswerk-Kern zuerst anlegen, Heizwerk nutzt ihn; beim ersten Start übernimmt der Kern
    # Anwesenheit, Urlaub, Wetter und Darstellung aus den bisherigen Einstellungen von Heizwerk.
    haus = Haus(hass, log)
    heating = Heizen(hass, entry, log, haus)
    await heating.async_load()
    await haus.async_load(legacy=heating.loaded_settings)
    heating.drop_house_settings()
    shutters = Rollwerk(hass, log, haus)
    await shutters.async_load()
    power = Kraftwerk(hass, log, haus)
    await power.async_load()
    power.appliances.subscribe(heating.push)
    haus.set_push(heating.push)
    lights = Lichtwerk(hass, log, haus)
    await lights.async_load()
    garden = Beetwerk(hass, log, haus)
    await garden.async_load()
    security = Wachwerk(hass, log, haus)
    await security.async_load()
    clean = Putzwerk(hass, log, haus)
    await clean.async_load()
    printer = Druckwerk(hass, log, haus)
    await printer.async_load()
    network = Netzwerk(hass, log, haus, security)
    await network.async_load()
    services = Dienste(hass, log, haus)
    await services.async_load()
    hass.data[DOMAIN] = {MODULE_LOG: log, MODULE_HOUSE: haus, MODULE_HEATING: heating, MODULE_SHUTTER: shutters, MODULE_POWER: power,
                         MODULE_LIGHT: lights, MODULE_GARDEN: garden, MODULE_SECURITY: security, MODULE_CLEAN: clean, MODULE_PRINT: printer, MODULE_NETWORK: network, MODULE_SERVICES: services}

    api.async_register(hass)
    from . import kalender  # noqa: PLC0415

    kalender.async_setup(hass)
    from .putzwerk import async_setup_services as _pw_services  # noqa: PLC0415

    _pw_services(hass, clean)
    from . import vorschau  # noqa: PLC0415

    vorschau.async_setup(hass)
    entry.async_on_unload(async_track_renames(hass, entry))
    await _async_register_panel(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await haus.async_start()
    await heating.async_start()
    await shutters.async_start()
    await power.async_start()
    await lights.async_start()
    await garden.async_start()
    await security.async_start()
    await clean.async_start()
    await printer.async_start()
    await network.async_start()
    await services.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        modules: dict = hass.data.pop(DOMAIN)
        # Module zuerst, Kern und Protokoll zuletzt
        for key in [k for k in modules if k not in (MODULE_HOUSE, MODULE_LOG)] + [MODULE_HOUSE, MODULE_LOG]:
            if key in modules:
                await modules[key].async_stop()
        frontend.async_remove_panel(hass, PANEL_URL)
    return unloaded
