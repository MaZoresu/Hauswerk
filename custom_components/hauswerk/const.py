"""Konstanten für Hauswerk."""
from __future__ import annotations

DOMAIN = "hauswerk"
NAME = "Hauswerk"

# Module von Hauswerk. Jedes Modul liegt unter hass.data[DOMAIN][<modul>]
# und hat seinen eigenen Speicher.
MODULE_HEATING = "heizen"
# Hauswerk-Kern: zentrale Einstellungen und Hauszustände (Anwesenheit, Urlaub, Wetter)
MODULE_HOUSE = "haus"
HOUSE_STORAGE_KEY = f"{DOMAIN}.{MODULE_HOUSE}"
# Modul Rollwerk (Rollläden): hass.data[DOMAIN][MODULE_SHUTTER], Speicher hauswerk.rollwerk
MODULE_SHUTTER = "rollwerk"
SHUTTER_STORAGE_KEY = f"{DOMAIN}.{MODULE_SHUTTER}"
# Modul Kraftwerk (Energie): hass.data[DOMAIN][MODULE_POWER], Speicher hauswerk.kraftwerk
MODULE_POWER = "kraftwerk"
POWER_STORAGE_KEY = f"{DOMAIN}.{MODULE_POWER}"

# Modul Lichtwerk (Licht): hass.data[DOMAIN][MODULE_LIGHT], Speicher hauswerk.lichtwerk
MODULE_LIGHT = "lichtwerk"
LIGHT_STORAGE_KEY = f"{DOMAIN}.{MODULE_LIGHT}"
# Modul Beetwerk (Garten: Mähroboter, Bewässerung): hass.data[DOMAIN][MODULE_GARDEN], Speicher hauswerk.beetwerk
MODULE_GARDEN = "beetwerk"
GARDEN_STORAGE_KEY = f"{DOMAIN}.{MODULE_GARDEN}"
# Wachwerk: Sicherheit (Rauch, CO, Wasser, Warnungen, Türen, Alarmanlage, Klingel)
MODULE_SECURITY = "wachwerk"
SECURITY_STORAGE_KEY = f"{DOMAIN}.{MODULE_SECURITY}"
# Putzwerk: Saugroboter mit Garage
MODULE_CLEAN = "putzwerk"
CLEAN_STORAGE_KEY = f"{DOMAIN}.{MODULE_CLEAN}"
# Druckwerk: 3D-Drucker mit Steckdose
MODULE_PRINT = "druckwerk"
PRINT_STORAGE_KEY = f"{DOMAIN}.{MODULE_PRINT}"
MODULE_NETWORK = "netzwerk"
NETWORK_STORAGE_KEY = f"{DOMAIN}.{MODULE_NETWORK}"
# Hausdienste: Wartung, Wochenbericht, Jahresrückblick
MODULE_SERVICES = "dienste"
SERVICES_STORAGE_KEY = f"{DOMAIN}.{MODULE_SERVICES}"

STORAGE_KEY = f"{DOMAIN}.{MODULE_HEATING}"
STORAGE_VERSION = 1
# Speicher der früheren Einzel-Integration „Heizwerk“, wird beim ersten Start übernommen
LEGACY_STORAGE_KEY = "heizwerk.data"

# Protokoll (für alle Module): hass.data[DOMAIN][MODULE_LOG]
MODULE_LOG = "log"
LOG_STORAGE_KEY = f"{DOMAIN}.protokoll"
LOG_DAYS = 14
LOG_MAX = 6000

# Namen der Einstellungen fürs Protokoll
SETTING_LABELS = {
    "persons": "Personen", "away_delay": "Abwesend nach", "arrive_delay": "Zu Hause nach",
    "proximity_sensors": "Entfernungs-Sensoren", "proximity_m": "Heimweg-Grenze", "home_zone": "Wohnung (Zone)",
    "presence_force": "Anwesenheit von Hand", "guest": "Gäste", "party": "Party", "eco_force": "Eco erzwingen",
    "vacation": "Urlaub", "vacation_source": "Urlaub-Quelle", "vacation_from": "Urlaub von", "vacation_to": "Urlaub bis",
    "vacation_calendar": "Urlaubskalender", "vacation_periods": "Eigene Urlaubs-Zeiträume", "vacation_keywords": "Urlaub-Stichworte", "vacation_temp": "Urlaubstemperatur",
    "away_temp": "Abwesend-Temperatur", "away_mode": "Abwesend-Art", "away_offset": "Abwesend-Absenkung", "homeward_heat": "Auf dem Heimweg heizen", "homeward_devices": "Heimweg: Nähe-Geräte", "homeward_m": "Heimweg: Abstand", "homeward_min": "Heimweg: Dauer",
    "away_action": "Abwesend-Verhalten", "long_away_days": "Lange Abwesenheit",
    "summer_mode": "Sommerpause", "summer_temp": "Heizgrenze", "summer_action": "Sommerpause-Verhalten",
    "summer_fallback": "Ersatz bei Sensorausfall", "summer_basis": "Sommerpause nach", "season_entity": "Heizperiode-Entität",
    "outside_sensor": "Außentemperatur", "wind_sensor": "Böen-Sensor", "weather_entity": "Wetterquelle",
    "cold_snap_temp": "Kälteeinbruch", "frost_time": "Frostwarnung um", "storm_kmh": "Sturm",
    "frost_temp": "Frostschutz", "solar_drop": "Sonne mitrechnen", "boost_minutes": "Boost-Dauer", "emerg_on": "Notbetrieb", "emerg_stale_min": "Notbetrieb", "emerg_unavail_min": "Notbetrieb", "emerg_temp": "Notbetrieb", "liming": "Entkalken", "liming_day": "Entkalken",
    "liming_time": "Entkalken", "liming_minutes": "Entkalken", "liming_winter": "Entkalken",
    "preheat_mode": "Vorheizen", "lead_radiator": "Vorheizen", "lead_floor": "Vorheizen",
    "calibration_interval": "Kalibrierung", "allow_users": "Berechtigungen", "start_widgets": "Widgets", "start_widgets_tablet": "Widgets (Tablet)",
    "tablet_wake": "Tablet aufwecken", "calendars": "Termin-Kalender", "main_calendar": "Standard-Kalender", "waste_calendars": "Müllabholung", "waste_hidden": "Müllabholung", "waste_remind": "Müllabholung", "notify_waste": "Benachrichtigungen", "workday_calendar": "Arbeitstage-Kalender",
    "look_theme": "Darstellung", "look_accent": "Darstellung", "look_background": "Darstellung",
    "look_header_weather": "Darstellung", "look_header_clock": "Darstellung", "look_header_people": "Darstellung",
    "notify_targets": "Benachrichtigungen an", "notify_window": "Benachrichtigungen", "notify_window_min": "Benachrichtigungen",
    "notify_offline": "Benachrichtigungen", "notify_offline_min": "Benachrichtigungen", "notify_frost": "Benachrichtigungen",
    "notify_battery": "Benachrichtigungen", "notify_quiet": "Ruhezeit", "notify_quiet_from": "Ruhezeit", "notify_quiet_to": "Ruhezeit",
    "battery_low": "Batterie-Warnung", "preheat_weather": "Vorheizen nach Wetter", "workday_entity": "Arbeitstag-Sensor",
    "workday_as": "Feiertage wie", "vent_rh": "Lüften-Hinweis", "sun_entity": "Sonne",
    "notify_ha": "Mitteilung in Home Assistant", "notify_channels": "Benachrichtigungen an", "notify_routes": "Benachrichtigungen je Anlass", "notify_badge": "Zahl an den Modulen", "notify_storm": "Benachrichtigungen", "notify_light_away": "Benachrichtigungen", "notify_light_offline": "Benachrichtigungen", "notify_mower": "Benachrichtigungen", "notify_mower_care": "Benachrichtigungen", "notify_power": "Benachrichtigungen",
    "bw_mower": "Mähroboter", "bw_soil": "Bodenfeuchte", "bw_watering": "Bewässerung läuft", "bw_need": "Gießen nötig", "bw_valve": "Ventil",
    "bw_pause": "Mähpause bei", "bw_soil_wet": "Boden zu nass ab", "bw_frost": "Frost unter", "bw_water_after": "Nach dem Bewässern",
    "bw_resume": "Nach der Pause weiter", "bw_resume_wait": "Weiter nach", "bw_resume_until": "Weiter bis", "bw_blades_days": "Messer wechseln nach", "bw_zones": "Bewässerungs-Zonen", "bw_water_auto": "Gießplan", "bw_water_time": "Gießen um", "bw_water_skip": "Bei Regen nicht gießen", "bw_water_price": "Wasserpreis", "bw_water_check": "Gießen prüfen", "bw_gts": "Grünlandtemperatursumme", "bw_guard": "Garten frei (Kamera)", "bw_guard_sensors": "Melder im Garten", "bw_guard_wait": "Weiter nach Garten frei", "bw_camera": "Kamera", "bw_night": "Igelschutz", "bw_night_margin": "Igelschutz Puffer", "bw_heat": "Hitzepause", "bw_heat_temp": "Hitzepause ab", "bw_season": "Saison-Hinweise", "bw_watch": "Wächter", "bw_watch_min": "Wächter nach", "bw_battery_min": "Akku altert unter", "bw_plan": "Mähplan", "bw_plan_hours": "Mähplan Stunden je Woche", "bw_plan_season": "Mähplan nach Wachstum", "bw_plan_from": "Mähen ab", "bw_plan_to": "Mähen bis", "bw_plan_days": "Mähtage", "bw_plan_holiday": "Mähplan an Feiertagen", "ww_smoke": "Rauchmelder", "ww_co": "CO-Melder", "ww_water": "Wassermelder", "ww_warn": "Warnquellen", "ww_doors": "Türen & Tore", "ww_alarm": "Alarmanlage", "ww_bell": "Klingel", "ww_camera": "Kamera (Wachwerk)", "ww_fire_covers": "Bei Rauch Rollläden hoch", "ww_fire_lights": "Bei Rauch Licht an", "ww_leave_check": "Check beim Gehen", "ww_door_min": "Tür offen Hinweis nach", "hd_tasks": "Wartung", "hd_weekly": "Wochenbericht", "hd_weekly_day": "Wochenbericht Tag", "hd_weekly_time": "Wochenbericht Uhrzeit", "hd_ai": "Wochenbericht mit KI", "hd_ai_entity": "KI für den Wochenbericht", "hd_calendar": "Kalender für Wartungstermine", "hd_dev": "Wartung aus Geräten", "hd_bat_auto": "Batteriewechsel selbst erkennen", "hd_dev_pct": "Geräte-Wartung fällig ab %", "hd_dev_hours": "Geräte-Wartung fällig ab Stunden", "hd_dev_ignore": "Ausgeblendete Geräte-Wartung", "hd_mi_every": "Wartung aus den Modulen", "notify_smoke": "Benachrichtigungen", "notify_water": "Benachrichtigungen", "notify_warn": "Benachrichtigungen", "notify_door": "Benachrichtigungen", "notify_detector": "Benachrichtigungen", "notify_pollen": "Benachrichtigungen", "notify_intruder": "Benachrichtigungen", "notify_net": "Benachrichtigungen", "notify_outage": "Benachrichtigungen", "notify_problem": "Benachrichtigungen", "notify_fridge": "Benachrichtigungen", "notify_frostout": "Benachrichtigungen", "notify_uv": "Benachrichtigungen", "notify_vacuum": "Benachrichtigungen", "notify_vacuum_alarm": "Benachrichtigungen", "notify_print": "Benachrichtigungen", "notify_print_alarm": "Benachrichtigungen", "dw_printer": "3D-Drucker", "dw_plug": "Steckdose des 3D-Druckers", "dw_power": "Leistung des 3D-Druckers", "dw_name": "Bezeichnung des 3D-Druckers", "dw_off": "Steckdose nach dem Druck aus", "dw_off_temp": "Steckdose aus unter", "dw_off_wait": "Steckdose aus frühestens nach", "dw_filament_price": "Filamentpreis", "dw_ams_hum": "AMS zu feucht ab", "dw_low": "Filament fast leer unter", "dw_mt": "Drucker-Wartung", "dw_mt_hours": "Drucker-Wartung Intervalle", "pw_vacuum": "Saugroboter", "pw_garage": "Garage des Saugroboters", "pw_garage_auto": "Garage öffnen und schließen", "pw_garage_wait": "Garage öffnen dauert", "pw_garage_close": "Garage schließen nach", "pw_garage_catch": "Start aus der App abfangen", "pw_names": "Bezeichnungen in Putzwerk", "pw_dock_room": "Station steht in", "pw_layout": "Grundriss nach Plan", "ww_guard": "Garten-Wache", "ww_guard_when": "Garten-Wache wann", "ww_guard_sensors": "Garten-Wache Melder", "ww_guard_lights": "Garten-Wache Licht", "ww_guard_siren": "Garten-Wache Sirene", "ww_guard_siren_auto": "Sirene selbst auslösen", "ww_net": "Internet & WLAN", "ww_net_internet": "Internet-Sensor", "ww_net_devices": "Repeater", "ww_hm_ap": "Homematic-Access-Points", "ww_power": "Stromausfall", "ww_power_watch": "Strom-Zeugen", "ww_problems": "Geräte-Probleme", "ww_problem_ignore": "Probleme ausgeblendet", "ww_fridge": "Kühlschrank", "ww_fridge_off_h": "Kühlschrank aus nach", "ww_fridge_run_h": "Kühlschrank läuft durch nach", "ww_frost": "Frostschutz außen", "ww_frost_time": "Frostschutz um", "ww_frost_temp": "Frostschutz ab", "ww_uv": "UV & Hitze", "ww_uv_level": "UV ab", "ww_heat_temp": "Hitze ab", "ww_uv_time": "UV & Hitze um", "ww_pollen": "Pollenflug", "ww_pollen_types": "Pollen-Warnung für", "ww_pollen_level": "Pollen-Warnung ab", "ww_pollen_time": "Pollen-Warnung um", "ww_pollen_tomorrow": "Pollen-Vorschau für morgen", "ww_water_valve": "Bei Wasser Ventil zu", "ww_water_off": "Bei Wasser ausschalten", "ww_silent_h": "Melder-Ausfall nach", "ww_gate": "Garagentor", "ww_gates": "Garagentore", "ww_explicit": "Geräte nur nach Zuteilung", "ww_problem_list": "Überwachte Problem-Sensoren", "ww_pollen_entities": "Pollenflug-Sensoren", "ww_gate_closes": "Garagentore schließen mit", "ww_names": "Bezeichnungen in Wachwerk", "ww_gate_close": "Garagentor schließen mit", "ww_gate_remind": "Garagentor-Erinnerung", "ww_gate_time": "Garagentor-Erinnerung um", "ww_gate_auto": "Garagentor selbst schließen", "ww_bell_quiet": "Klingel-Ruhezeit", "ww_bell_from": "Klingel-Ruhezeit ab", "ww_bell_to": "Klingel-Ruhezeit bis", "ww_chime": "Gong", "ww_bell_sound": "Klingel-Gong", "ww_bell_tone": "Klingelton", "ww_bell_vol": "Gong-Lautstärke", "ww_bell_secs": "Gong-Dauer", "ww_bell_light": "Klingel-Licht", "ww_bell_gongs": "Weitere Gongs", "ww_bell_color": "Klingel-Licht Farbe", "ww_bell_light_secs": "Klingel-Licht Dauer", "ww_bell_mute": "Gong aus, wenn", "ww_sec": "Sicherheits-Check", "ww_network": "Netzwerk-Seite", "ww_net_new": "Neue Geräte im Netz melden", "ww_nas": "NAS-Wächter", "notify_nas": "Benachrichtigungen", "ww_wx_hail": "Hagelschutz", "ww_wx_list": "Checkliste bei Sturm", "ww_frost_list": "Checkliste erster Frost", "notify_leave": "Benachrichtigungen", "notify_bell": "Benachrichtigungen", "notify_maint": "Benachrichtigungen", "notify_weekly": "Benachrichtigungen", "notify_brief": "Benachrichtigungen", "hd_brief": "Morgen-Briefing", "hd_brief_time": "Morgen-Briefing um", "hd_brief_time_we": "Morgen-Briefing am Wochenende um", "hd_brief_blocks": "Morgen-Briefing Bausteine", "hd_brief_vacation": "Morgen-Briefing im Urlaub", "notify_updates": "Benachrichtigungen", "hd_updates": "Update-Übersicht", "hd_updates_backup": "Backup vor Updates", "hd_updates_time": "Updates-Nachricht um", "notify_mower_guard": "Benachrichtigungen", "notify_irrigation": "Benachrichtigungen", "notify_irrigation_alarm": "Benachrichtigungen", "bw_water_skip_until": "Gießplan ausgesetzt bis", "bw_water_heat": "Hitze-Runde", "bw_water_heat_temp": "Hitze-Runde ab", "bw_water_heat_time": "Hitze-Runde um", "bw_water_heat_min": "Hitze-Runde Dauer", "bw_water_frost": "Nicht gießen unter", "bw_water_wind": "Gießen verschieben ab Wind", "bw_water_winter": "Winterpause der Bewässerung", "bw_valve_guard": "Ventil-Wächter", "bw_valve_max": "Ventil höchstens offen", "bw_flow": "Durchflusszähler", "bw_leak_lpm": "Leck ab", "bw_tank": "Zisterne / Regentonne", "bw_tank_min": "Zisterne leer unter", "notify_cover": "Benachrichtigungen", "notify_hours": "Benachrichtigungen je Kanal", "notify_voice_away": "Benachrichtigungen", "notify_emoji": "Emojis in Benachrichtigungen", "live_on": "Live-Kacheln", "live_kinds": "Live-Kacheln für", "live_channels": "Live-Kacheln an", "live_map": "Live-Kacheln je Empfänger", "notify_icons": "Modul-Logo in Benachrichtigungen", "notify_bundle": "Benachrichtigungen bündeln", "notify_off": "Empfänger pausiert", "notify_rules": "Wer erfährt was", "notify_cold": "Benachrichtigungen", "notify_curve": "Benachrichtigungen", "notify_vent": "Benachrichtigungen", "notify_vent_done": "Benachrichtigungen", "vent_morning": "Lüften", "vent_co2": "Lüften", "vent_cool": "Lüften", "rk_on": "Raumklima-Empfehlung", "rk_heat_temp": "Hitzeschutz ab", "rw_heat_protect": "Hitzeschutz durch Rollwerk", "vent_long_min": "Lüften", "vent_night_from": "Nachts lüften ab", "vent_night_to": "Nachts lüften bis", "vent_night_to_we": "Nachts lüften bis (Wochenende)", "vent_night_learn": "Schlafzeiten lernen", "vent_night_alarm": "Kältewarnung nachts unter", "notify_vent_cold": "Benachrichtigungen", "notify_boiler": "Benachrichtigungen", "notify_boiler_alarm": "Benachrichtigungen", "boiler_watch": "Thermen-Wächter", "boiler_p_low": "Wasserdruck Warnung unter", "boiler_p_crit": "Wasserdruck dringend unter", "boiler_p_high": "Wasserdruck zu hoch über", "boiler_fbh_max": "Vorlauf Fußbodenheizung höchstens", "boiler_cycles": "Takten ab Starts je Stunde", "boiler_flow_dev": "Vorlauf-Abweichung ab", "leg_mode": "Legionellenschutz", "dhw_kind": "Warmwasser-Bereitung", "leg_interval": "Legionellenschutz Abstand", "leg_min": "Legionellenschutz Mindesttemperatur", "leg_hold": "Legionellenschutz Haltezeit", "boiler_online": "Online-Status der Therme",
    "demand_entity": "Wärmeanforderung", "heat_meter": "Gas- bzw. Wärmezähler", "curve_design_flow": "Beispiel-Heizkurve", "curve_design_out": "Beispiel-Heizkurve", "curve_room": "Beispiel-Heizkurve", "curve_house": "Beispiel-Heizkurve", "curve_fbh_flow": "Beispiel-Heizkurve", "boiler_circuit_flow": "Therme: Heizkreis Vorlauf", "boiler_circuit_return": "Therme: Heizkreis Rücklauf", "boiler_fbh_flow": "Therme: Vorlauf Fußbodenheizung", "boiler_fbh_return": "Therme: Rücklauf Fußbodenheizung", "gas_factor": "kWh je m³ Gas", "gas_price": "Gaspreis", "curve_trial": "Heizkurve begleiten", "demand_action": "Wärmeanforderung", "demand_low": "Wärmeanforderung",
    "demand_valve": "Wärmeanforderung", "rw_covers": "Rollwerk: Rollläden", "rw_gates": "Rollwerk: Garagentore", "rw_storm": "Rollwerk: Sturmschutz", "rw_wind_entity": "Rollwerk: Sturmschutz", "rw_recovery": "Rollwerk: Nach Neustart", "rw_cal_auto": "Rollwerk: Kalibrierung", "rw_cal_time": "Rollwerk: Kalibrierung", "rw_cal_days": "Rollwerk: Kalibrierung", "rw_learn": "Aus Handkorrekturen lernen", "rw_scenes": "Szenen", "rw_cal_runs": "Rollwerk: Kalibrierung", "demand_hold": "Wärmeanforderung", "demand_preheat": "Wärmeanforderung",
    "kw_solar": "Kraftwerk: Solar", "kw_grid": "Kraftwerk: Netz", "kw_grid_export": "Kraftwerk: Netz", "kw_grid_invert": "Kraftwerk: Netz",
    "kw_battery": "Kraftwerk: Batterie", "kw_battery_invert": "Kraftwerk: Batterie", "kw_battery_soc": "Kraftwerk: Batterie",
    "kw_home": "Kraftwerk: Hausverbrauch", "kw_consumers": "Kraftwerk: Verbraucher", "kw_names": "Kraftwerk: Verbraucher", "kw_invest": "Kraftwerk: Anschaffung der Solaranlage", "kw_bill_amount": "Kraftwerk: Abschlag", "kw_bill_start": "Kraftwerk: Abrechnungsjahr ab", "kw_bill_base": "Kraftwerk: Grundpreis", "lw_house": "Lichtwerk: Räume im Haus", "ww_wx": "Wachwerk: Wetter-Schutz", "ww_wx_awnings": "Wachwerk: Markisen einfahren", "ww_awnings": "Wachwerk: Markisen",
    "ww_wx_covers": "Wachwerk: Rollläden bei Sturmwarnung", "ww_wx_mower": "Wachwerk: Mäher bei Unwetter", "ww_wx_windows": "Wachwerk: offene Fenster vor Unwetter",
    "ww_wx_hours": "Wachwerk: Vorwarnzeit",
    "radio_entities": "Funk-Auslastung", "radio_limit": "Funk-Grenze", "radio_watch": "Funk-Wächter", "tab_clock": "Unter der Uhr", "hd_ent_watch": "Vergebene Entitäten prüfen", "hd_ent_ha": "Automationen, Skripte und Dashboards prüfen", "hd_int_watch": "Integrationen und Reparaturen prüfen", "hd_off_watch": "Geräte offline melden", "hd_off_hours": "Gerät offline ab", "hd_host": "Rechner von Home Assistant prüfen", "radio_warn": "Funk-Warnung ab", "notify_radio": "Benachrichtigungen", "ww_screen": "Bildschirmzeit", "pair_mode": "Kopplung",
}

PANEL_URL = "hauswerk"
PANEL_COMPONENT = "hauswerk-panel"
PANEL_ICON = "mdi:home-automation"
STATIC_URL = "/hauswerk_static"

SIGNAL_UPDATE = f"{DOMAIN}_update"
SIGNAL_ROOMS = f"{DOMAIN}_rooms"

PLATFORMS = ["sensor", "switch", "todo", "calendar"]

STATS_DAYS = 60

# Zentrale Einstellungen von Hauswerk (gelten für alle Module, Speicher hauswerk.haus)
HOUSE_DEFAULTS = {
    # Anwesenheit
    "persons": [],             # person.* / device_tracker.*
    "home_zone": "zone.home",  # Zone, in der eine Person als zu Hause gilt
    "away_delay": 10,          # Minuten, bis "abwesend" greift
    "arrive_delay": 0,         # Minuten nach dem Heimkommen, bis wieder "zu Hause" gilt
    "presence_force": None,    # None = automatisch, "away" = von Hand abwesend
    "guest": False,            # Gästemodus: nie abwesend
    "proximity_sensors": [],   # Entfernungs-Sensoren (z. B. aus der Integration „Nähe“)
    "proximity_m": 0,          # Heimweg: näher als so viele Meter = schon zu Hause (0 = aus)
    # Feiertage: Sensor „Arbeitstag“ (workday); aus an einem Werktag = Zeitpläne wie an workday_as
    "workday_entity": None,       # binary_sensor.* der Integration „Arbeitstag“
    "workday_as": 6,              # 5 = wie Samstag, 6 = wie Sonntag
    # Kalender zentral: Arbeitstage (Kalender der Integration „Arbeitstag“, kennt auch die nächsten Tage) und Termine
    "workday_calendar": None,     # calendar.* der Integration „Arbeitstag“: jeder Arbeitstag ist ein Termin
    "main_calendar": None,        # Standard-Kalender (z. B. Familie): zuerst angezeigt, neue Termine landen hier
    "calendars": [],              # weitere Termin-Kalender für Bildschirmschoner und Widgets
    # Müllabholung: eigene Kalender (z. B. Waste Collection Schedule), Erinnerung am Vorabend
    "waste_calendars": [],
    "waste_hidden": [],           # Abfallarten, die Hauswerk nicht anzeigt (z. B. „Sperrmüll“)
    "waste_remind": "18:00",      # Hinweis ab dieser Uhrzeit am Vorabend (bis zur Abholung am Vormittag); None = aus
    "notify_waste": "off",        # Erinnerung aufs Handy am Vorabend
    # Urlaub: der Schalter "vacation" gilt immer, dazu automatisch per Zeitraum oder Kalender
    "vacation": False,
    "vacation_source": "period",  # off | period | calendar
    "vacation_from": None,        # "YYYY-MM-DD"
    "vacation_to": None,
    "vacation_periods": [],       # eigene Zeiträume [{name, from, to}] – gelten zusätzlich zu Schalter und Quelle
    "vacation_calendar": None,    # calendar.* bei vacation_source "calendar"
    "vacation_keywords": "Urlaub, Ferien",  # Termine mit diesen Wörtern im Titel zählen
    # Wetter
    "weather_entity": None,       # weather.* (leer = erste gefundene)
    "outside_sensor": None,       # eigene Außentemperatur statt Wetterdienst
    "cold_snap_temp": 0.0,        # Kälteeinbruch: Tiefstwert der nächsten 3 Tage darunter
    "frost_time": "07:00",        # Frostwarnung einmal am Tag um diese Uhrzeit (leer = sofort, höchstens alle 12 Std.)
    "storm_kmh": 70.0,            # Sturm: Böen der nächsten 24 Stunden ab dieser Stärke
    "sun_entity": "sun.sun",      # Sonnenstand (Darstellung nach Tageszeit, Rollwerk)
    "wind_sensor": None,          # eigener Böen-/Windsensor (leer = Wetterdienst), z. B. für den Sturmschutz von Rollwerk
    # Startseite, Darstellung, Berechtigungen
    "start_widgets": None,        # Widgets der Startseite (None = Grundauswahl im Panel)
    "start_widgets_tablet": None, # eigene Startseite im Tabletmodus (None = wie Handy/PC)
    "tablet_wake": [],            # Bewegungsmelder o. Ä.: weckt den Bildschirmschoner der Tablets
    "look_theme": "auto",         # auto = wie Home Assistant | sun = nach Sonnenstand | light | dark | xmas = Weihnachten
    "look_accent": None,          # "#rrggbb" oder None = Türkis
    "look_background": "pattern", # pattern = Muster | daytime = Kopfzeile nach Tageszeit | plain = schlicht
    "look_header_weather": True,  # Außentemperatur und Wetter oben rechts
    "look_header_people": True,   # Anwesenheit (Personen) oben rechts
    "look_header_clock": False,   # Uhrzeit oben rechts (z. B. für Wand-Tablets)
    "allow_users": False,         # auch Nicht-Admins dürfen Einstellungen, Räume und Pläne ändern
    # Benachrichtigungen aufs Handy (Home-Assistant-App: notify.mobile_app_…)
    # Art je Anlass: off = aus | log = nur Protokoll | normal = Push | important = wichtig (auch in der Ruhezeit,
    # durchbricht „Nicht stören“ auf dem iPhone, hohe Priorität auf Android)
    "notify_targets": [],         # (alt) Dienste ohne "notify." – übernommen in notify_channels
    # Kanäle für alle Module: "svc:<notify-Dienst>", "ent:notify.<entität>", "tts:tts.<dienst>|media_player.<gerät>",
    # "sat:assist_satellite.<gerät>", "ha" (Mitteilung in Home Assistant). None = noch aus den alten Einstellungen übernehmen
    "notify_channels": None,
    "notify_bell_init": False,    # Hauswerk-Glocke einmalig als Kanal ergänzt
    "notify_routes": {},
    "notify_badge": {},           # je Anlass: Zahl an den Modul-Symbolen num | dot (nur Punkt) | off          # je Anlass eigene Kanäle: {"vent_done": ["tts:…"]}; fehlt = Standard-Kanäle
    "notify_window": "normal",    # Fenster lange offen
    "notify_window_min": 30,      # … ab so vielen Minuten
    "notify_offline": "normal",   # Thermostat nicht erreichbar
    "notify_offline_min": 15,     # … seit so vielen Minuten
    "notify_frost": "normal",     # Frost erwartet (Grenze: cold_snap_temp)
    "notify_battery": "normal",   # Batterie schwach
    "notify_cold": "normal",      # Heizkörper bleibt kalt trotz offenem Ventil
    "notify_curve": "normal",     # Heizkurve begleiten: Test beendet
    "notify_vent": "off",         # Lüften empfohlen
    "notify_vent_done": "normal", # genug gelüftet – Fenster schließen
    "notify_boiler": "normal",          # Therme: Druck niedrig, Warmwasser, Fußbodenheizung, Takten, Gas …
    "notify_boiler_alarm": "important", # Therme: Störung, Druck sehr niedrig, Vorlauf zu heiß, Feuchtigkeitsalarm
    "notify_vent_cold": "important",  # nachts bei offenem Fenster: Raum sehr kalt (kommt auch in der Ruhezeit)
    "notify_storm": "normal",     # Rollwerk: Sturmschutz fährt alle Rollläden hoch
    "notify_cover": "normal",     # Rollwerk: Rollladen nicht erreichbar (seit notify_offline_min)
    "notify_light_away": "normal",  # Lichtwerk: Licht brennt, obwohl niemand zu Hause ist
    "notify_light_offline": "log",  # Lichtwerk: Leuchte nicht erreichbar
    "notify_mower": "important",    # Beetwerk: Mähroboter braucht Hilfe (Fehler)
    "notify_mower_care": "log",     # Beetwerk: Wartung (Messer wechseln)
    "notify_mower_guard": "log",    # Beetwerk: Mäher fährt heim, weil jemand im Garten ist
    "notify_irrigation": "normal",  # Beetwerk: Bewässerung – Meldung nach dem Gießen, Saison, Zisterne
    "notify_irrigation_alarm": "important",  # Beetwerk: Ventil bleibt offen, Wasser fließt ohne Ventil (Leck)
    "notify_smoke": "important",    # Wachwerk: Rauch- bzw. CO-Alarm
    "notify_water": "important",    # Wachwerk: Wasser erkannt
    "notify_warn": "normal",        # Wachwerk: amtliche Warnung (NINA, DWD)
    "notify_door": "normal",        # Wachwerk: Tür/Tor lange offen
    "notify_detector": "normal",    # Wachwerk: Melder meldet sich nicht
    "notify_pollen": "normal",      # Wachwerk: Pollenflug
    "notify_intruder": "important", # Wachwerk: Person/Fahrzeug im Garten (Wache)
    "notify_net": "normal",         # Wachwerk: Internet bzw. Repeater weg
    "notify_radio": "normal",       # Netzwerk: Funk-Wächter (Homematic voll, Störung, Gerät antwortet nicht)
    "notify_nas": "normal",         # Wachwerk: NAS (Platte, Speicher, Temperatur, nicht erreichbar) und Backup fehlgeschlagen
    "notify_outage": "important",   # Wachwerk: Stromausfall
    "notify_problem": "normal",     # Wachwerk: Gerät meldet ein Problem
    "notify_fridge": "important",   # Wachwerk: Kühlschrank aus / läuft durch
    "notify_frostout": "normal",    # Wachwerk: Frost heute Nacht – Außenwasser
    "notify_uv": "normal",          # Wachwerk: UV-Index bzw. Hitze
    "notify_vacuum": "normal",      # Putzwerk: Reinigung fertig
    "notify_vacuum_alarm": "important",  # Putzwerk: Roboter braucht Hilfe
    "notify_print": "normal",       # Druckwerk: fertig, AMS feucht, Filament fast leer, Wartung
    "notify_print_alarm": "important",  # Druckwerk: Fehler, abgebrochen, angehalten
    "notify_leave": "normal",       # Wachwerk: beim Verlassen noch offen bzw. an
    "notify_bell": "log",           # Wachwerk: Es hat geklingelt
    "notify_maint": "log",          # Wartung fällig
    "notify_weekly": "normal",      # Wochenbericht
    "notify_brief": "normal",       # Morgen-Briefing
    "notify_updates": "log",        # Updates warten (einmal am Tag, nur bei neuen Versionen)
    "notify_power": "normal",       # Kraftwerk: Stromfresser, Grundlast, Wechselrichter, Akku, Zähler
    "notify_hours": {},           # je Kanal aktiv von–bis: {"tts:…": ["08:00", "21:00"]}; außerhalb nur Wichtiges
    "notify_voice_away": True,    # Ansagen nur, wenn jemand zu Hause ist (außer Wichtiges)
    "notify_icons": True,         # Modul-Logo in der Mitteilung (App, Mitteilung in Home Assistant)
    "notify_emoji": True,         # dezent ein Emoji vor dem Titel (nicht bei Ansagen)
    "live_on": True,              # Live-Kacheln (iPhone: Live-Aktivität auf dem Sperrbildschirm, Android: Live Update)
    "live_kinds": ["vacuum", "mower", "appliance", "water", "vent", "print"],  # wofür
    "live_channels": [],          # an welche Apps (leer = alle Home-Assistant-Apps unter Benachrichtigungen)
    "live_map": None,             # je Empfänger: {Kanal: [Arten]} – gesetzt ersetzt live_kinds/live_channels
    "notify_bundle": [],          # Kanäle, an die Meldungen binnen 5 Min. gebündelt gehen
    "notify_rules": {},           # Wer erfährt was – je Empfänger: {min: all|todo|alarm, mods, where: any|home|away, person}
    "notify_off": [],             # Empfänger pausiert: bekommen nichts, Einstellungen bleiben (Testnachricht geht trotzdem)
    "notify_ha": False,           # zusätzlich als Mitteilung in Home Assistant (Glocke in der Seitenleiste)
    "notify_quiet": True,         # Ruhezeit: Nachrichten erst danach senden
    "notify_quiet_from": "22:00",
    "notify_quiet_to": "07:00",
    "battery_low": 20,            # Batterie-Warnung unter so viel Prozent
    # Funk (z. B. Homematic Duty Cycle): Sensoren (leer = automatisch) und Grenze, ab der gedrosselt wird
    "radio_entities": [],
    "radio_limit": 70,
    "radio_watch": True,     # Funk-Wächter (Netzwerk-Seite, Zu tun, Nachrichten)
    "radio_warn": 80,        # Funk-Wächter warnt ab dieser Auslastung (%)
    # Tablet: was steht unter der Uhr (Bildschirmschoner) – gilt für alle Tablets
    "tab_clock": {"mods": None, "todo": False, "info": [], "max": 2, "night": "urgent"},
}
HOUSE_KEYS = frozenset(HOUSE_DEFAULTS)

# Einstellungen des Moduls Heizwerk (Speicher hauswerk.heizen)
HEAT_DEFAULTS = {
    "frost_temp": 7.0,
    "solar_drop": 1.0,            # Sonne mitrechnen: Räume mit Fenster zur Sonne bei Sonnenprognose um so viel °C weniger aufheizen (0 = aus)
    "away_action": "lower",    # lower = absenken | off = Thermostate aus, solange niemand da ist
    "away_mode": "temp",       # temp = höchstens away_temp | offset = um away_offset absenken
    "away_temp": 17.0,
    "away_offset": 2.0,        # °C
    "homeward_heat": "off",    # auf dem Heimweg schon heizen: off | on
    "homeward_devices": [],    # Geräte der Integration „Nähe“ (leer = Entfernungs-Sensoren unter Anwesenheit)
    "homeward_m": 5000,        # ab diesem Abstand in m (0 = egal wie weit)
    "homeward_min": 2,         # so viele Minuten muss jemand näher kommen, bevor geheizt wird
    "long_away_days": 0,       # nach so vielen Tagen ohne Personen auf Frostschutz (0 = nie)
    "vacation_temp": 15.0,
    "party": False,            # Party: alle Räume auf Komfort
    "eco_force": False,        # alle Räume auf Eco erzwingen
    "summer_mode": "off",      # off | auto | on | entity
    "summer_temp": 16.0,       # Heizgrenze: ab dieser Außentemperatur Sommerpause
    "summer_action": "off",    # off = Thermostate aus | frost = Frostschutz
    "summer_fallback": "keep", # Außensensor fehlt: keep | heat | summer
    "summer_basis": "day",     # Sommerpause nach: now = Temperatur jetzt | day = Mittel 24 h | days3 = Mittel 3 Tage
    "season_entity": None,     # Heizperiode aus einer Entität (an = heizen) bei summer_mode "entity"
    "liming": False,           # Entkalkungsschutz einmal pro Woche
    "liming_day": 0,           # 0 = Montag
    "liming_time": "10:00",
    "liming_minutes": 5,
    "liming_winter": False,    # auch während der Heizperiode entkalken
    "boost_minutes": 30,
    "emerg_on": True,          # Notbetrieb, wenn der Raumfühler schweigt
    "emerg_stale_min": 60,     # Minuten ohne neuen Wert
    "emerg_unavail_min": 10,   # Minuten „nicht verfügbar“
    "emerg_temp": 19.0,        # kein Fühler liefert: Thermostate regeln selbst darauf
    "calibration_interval": 10,  # Minuten zwischen zwei Kalibrierungen
    # Vorheizen für alle Räume (je Raum änderbar)
    "preheat_mode": "fixed",      # smart = lernend | fixed = feste Zeit | off = aus
    "lead_radiator": 15,          # Minuten bei fester Zeit, Heizkörper
    "lead_floor": 120,            # Minuten bei fester Zeit, Flächenheizung
    "preheat_weather": False,     # Vorlaufzeit nach Außentemperatur anpassen (kälter = früher)
    # Lüften: Hinweis, wenn drinnen ab dieser Luftfeuchte und draußen trockenere Luft (0 = aus)
    "vent_rh": 65,
    "vent_morning": None,         # Erinnerung „morgens lüften“ ab dieser Uhrzeit (Schlaf-/Kinderzimmer), None = aus
    "vent_night_from": "21:00",   # Schlafzimmer: Fenster darf nachts offen bleiben – ab …
    "vent_night_to": "07:30",     # … bis (danach Erinnerung, falls noch offen)
    "vent_night_to_we": "09:00",  # … bis am Wochenende und an Feiertagen
    "vent_night_learn": True,     # Bett- und Aufstehzeit aus dem nächtlichen Lüften lernen (ab 4 Nächten)
    "vent_night_alarm": 12,       # nachts offen: Warnung, wenn der Raum darunter fällt (0 = aus)
    "vent_co2": 1000,             # CO₂-Grenze in ppm für Räume mit CO₂-Sensor (0 = aus)
    "vent_cool": True,            # Sommer: „Fenster auf zum Kühlen“, wenn draußen kühler
    "rk_on": True,                # Raumklima-Empfehlung je Raum (Lüften, Sonne, Rollläden) im Kopf von Heizwerk und auf der Startseite
    "rk_heat_temp": 26,           # Hitzeschutz ab diesem Tageshöchstwert (°C)
    "vent_long_min": 30,          # Fenster in der Heizzeit länger offen: Hinweis „Kippen kostet Wärme“
    # Wärmeanforderung an den Wärmeerzeuger (z. B. Zone der Vaillant-Anlage); leer = aus
    "demand_entity": None,        # climate.* des Wärmeerzeugers
    "heat_meter": None,           # Gas- bzw. Wärmezähler für den Bericht (leer = Energie-Dashboard bzw. erster Gaszähler)
    "gas_price": None,            # ct je kWh Wärme, falls das Energie-Dashboard keinen Gaspreis kennt
    "curve_trial": None,          # laufender Test der Heizkurve (Heizkurve begleiten)
    "gas_factor": 10.3,           # kWh je m³ Gas (Brennwert × Zustandszahl, steht auf der Gasrechnung)
    # Therme: Beispiel-Heizkurve (Auslegung) – eigene Fühler werden erkannt oder gewählt (boiler_<schlüssel>)
    "curve_design_flow": 55.0,    # Vorlauf bei Normaußentemperatur (Heizkörper)
    "curve_design_out": -12.0,    # Normaußentemperatur (Leipzig ca. −12 °C)
    "curve_room": 21.0,           # Raumtemperatur, für die die Kurve gilt
    "curve_fbh_flow": 35.0,       # Vorlauf Fußbodenheizung bei Normaußentemperatur
    "curve_house": "old",         # Beispielkurve nach Vaillant-Richtwerten: älteres Haus (old) bzw. gut gedämmt (new)
    "boiler_watch": True, "boiler_p_low": 1.2, "boiler_p_crit": 1.0, "boiler_p_high": 2.5, "boiler_fbh_max": 55.0, "boiler_cycles": 6, "boiler_flow_dev": 4.0, "boiler_online": None,
    "leg_mode": "watch", "leg_interval": "weekly", "leg_min": 60.0, "leg_hold": 30, "dhw_kind": "auto",
    "boiler_circuit_flow": None, "boiler_circuit_return": None, "boiler_fbh_flow": None, "boiler_fbh_return": None,
    "demand_action": "lower",     # lower = Soll absenken | off = Zone ausschalten, solange kein Raum Wärme braucht
    "demand_low": 17.0,           # °C bei „lower“
    "demand_valve": 15,           # ab dieser Ventilöffnung (%) braucht ein Raum Wärme
    "demand_hold": 20,            # Minuten ohne Bedarf, bis abgesenkt wird
    "demand_preheat": 0.0,        # beim Vorheizen das Soll des Wärmeerzeugers um so viel °C anheben (0 = nein)
}

# Alle Einstellungen zusammen (so sieht sie das Panel)
DEFAULT_SETTINGS = {**HOUSE_DEFAULTS, **HEAT_DEFAULTS}

FORECAST_REFRESH = 1800  # Sekunden zwischen zwei Abfragen der Wettervorhersage (Frost-Nachricht)
NOTIFY_REPEAT = 12 * 3600  # dieselbe Nachricht frühestens nach so vielen Sekunden erneut

CALENDAR_REFRESH = 900  # Sekunden zwischen zwei Abfragen des Urlaubskalenders

WINDOW_OPEN_STATES = {"on", "open", "true", "opening"}

