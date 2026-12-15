"""Sicherheits-Check (Wachwerk › Haus-Technik): zeigt, wie gut Home Assistant von außen geschützt ist – ändert nichts selbst.

Geprüft wird, was Home Assistant selbst sieht: Benutzer mit Admin-Rechten ohne Zwei-Faktor, langlebige Zugangstoken,
Fernzugriff (Nabu Casa bzw. eigene externe Adresse), Integrationen über Hersteller-Clouds, offene Sicherheits-Updates,
Alter des letzten Backups und die Firmware der Homematic-Zentrale. Was Home Assistant nicht sehen kann (FritzBox, Gastnetz,
CCU-Firewall …), steht als Checkliste zum Abhaken daneben; ein Haken gilt ein Jahr.
"""
from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

DAY = 86400
TOKEN_OLD_DAYS = 365        # Zugangstoken, das so lange nicht benutzt wurde, gilt als alt
BACKUP_WARN_DAYS = 7
CHECK_VALID_DAYS = 365      # Haken in der Checkliste gilt so lange
# Lokale Alternativen für häufige Cloud-Integrationen
LOCAL_HINT = {
    "tuya": "LocalTuya bzw. Tasmota/ESPHome auf den Steckdosen",
    "bambu_lab": "LAN-Modus am Drucker",
    "roborock": "lokale Steuerung über Valetudo",
    "xiaomi_miot": "lokaler Modus (Token)",
    "smartthings": "Matter bzw. Zigbee direkt",
    "switchbot_cloud": "SwitchBot über Bluetooth",
    "ring": "–",
}
# Checkliste: was Home Assistant nicht selbst prüfen kann
CHECKLIST = [
    ("ports", "FritzBox: keine Portfreigaben", "Internet › Freigaben leer – Fernzugriff läuft über Nabu Casa"),
    ("upnp", "FritzBox: UPnP aus", "Heimnetz › Netzwerk › „Selbstständige Portfreigaben“ nicht erlauben"),
    ("guest", "Geräte im Gast- bzw. IoT-WLAN", "Steckdosen, Drucker, Saugroboter, Kameras getrennt von Rechnern und NAS"),
    ("ccu", "CCU: Passwort und Firewall", "Weboberfläche mit Passwort, Firewall nur fürs Heimnetz bzw. die IP von Home Assistant"),
    ("kiosk", "Wand-Tablet: Fernwartung mit Passwort", "Fully Kiosk „Remote Admin“ mit starkem Passwort oder aus"),
    ("mfa_cloud", "Zwei-Faktor bei den Cloud-Konten", "Nabu Casa, Bambu, Tuya, Pushover, Hersteller-Apps"),
    ("pw", "Eigene Passwörter im Passwort-Manager", "für jeden Dienst ein anderes, langes Passwort"),
]


def _lvl(items: list[dict[str, Any]]) -> str:
    return "bad" if any(i["lvl"] == "bad" for i in items) else "warn" if any(i["lvl"] == "warn" for i in items) else "ok"


async def async_check(hass: HomeAssistant, haus: Any, done: dict[str, float], nas_cache: tuple | None = None) -> dict[str, Any]:
    now = dt_util.utcnow().timestamp()
    items: list[dict[str, Any]] = []

    # --- Anmeldung: Admins, Zwei-Faktor, Zugangstoken
    try:
        users = [u for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated]
        admins = [u for u in users if u.is_admin]
        no_mfa = []
        for u in admins:
            try:
                mfa = await hass.auth.async_get_enabled_mfa(u)
            except Exception:  # noqa: BLE001
                mfa = {}
            if not mfa:
                no_mfa.append(u.name or "?")
        items.append({"id": "mfa", "grp": "Anmeldung", "lvl": "bad" if no_mfa else "ok",
                      "title": f"{len(no_mfa)} Admin{'s' if len(no_mfa) != 1 else ''} ohne Zwei-Faktor" if no_mfa else "Alle Admins mit Zwei-Faktor",
                      "text": ", ".join(no_mfa) if no_mfa else f"{len(admins)} Admin{'s' if len(admins) != 1 else ''}",
                      "fix": "Profil › Sicherheit › Multi-Faktor-Authentifizierung: „Authentifizierungs-App“ aktivieren" if no_mfa else ""})
        if len(admins) > 2:
            items.append({"id": "admins", "grp": "Anmeldung", "lvl": "warn", "title": f"{len(admins)} Benutzer mit Admin-Rechten",
                          "text": ", ".join(u.name or "?" for u in admins), "fix": "Einstellungen › Personen › Benutzer: Admin nur, wer es braucht (Tablet und Familie ohne)"})
        old, ll = [], []
        for u in users:
            for t in (u.refresh_tokens or {}).values():
                if getattr(t, "token_type", "") != "long_lived_access_token":
                    continue
                ll.append(t)
                used = getattr(t, "last_used_at", None) or getattr(t, "created_at", None)
                if used is not None and now - used.timestamp() > TOKEN_OLD_DAYS * DAY:
                    old.append(f"{getattr(t, 'client_name', None) or '?'} ({u.name})")
        items.append({"id": "tokens", "grp": "Anmeldung", "lvl": "warn" if old else "ok",
                      "title": f"{len(old)} alte Zugangstoken" if old else f"{len(ll)} Zugangstoken, alle in Gebrauch" if ll else "Keine langlebigen Zugangstoken",
                      "text": ", ".join(old[:5]) + (" …" if len(old) > 5 else "") if old else "",
                      "fix": f"Profil › Sicherheit › Langlebige Zugangstoken: über {TOKEN_OLD_DAYS // 365} Jahr unbenutzte löschen" if old else ""})
    except Exception:  # noqa: BLE001 - Auth nicht lesbar (Tests)
        pass

    # --- Fernzugriff
    ext = hass.config.external_url
    cloud_ok = None
    try:
        from homeassistant.components import cloud  # noqa: PLC0415
        cloud_ok = cloud.async_active_subscription(hass) and cloud.async_is_connected(hass)
    except Exception:  # noqa: BLE001
        cloud_ok = None
    if ext and not re.search(r"\.ui\.nabu\.casa", ext):
        items.append({"id": "remote", "grp": "Fernzugriff", "lvl": "warn", "title": "Eigene externe Adresse eingetragen", "text": ext,
                      "fix": "Prüfen, ob dafür ein Port in der FritzBox offen ist – mit Nabu Casa ist das nicht nötig"})
    elif cloud_ok:
        items.append({"id": "remote", "grp": "Fernzugriff", "lvl": "ok", "title": "Fernzugriff über Nabu Casa", "text": "keine Portfreigabe nötig", "fix": ""})
    else:
        items.append({"id": "remote", "grp": "Fernzugriff", "lvl": "ok", "title": "Kein Fernzugriff eingerichtet", "text": "nur im Heimnetz erreichbar", "fix": ""})

    # --- Integrationen über Hersteller-Clouds
    try:
        from homeassistant.loader import async_get_integration  # noqa: PLC0415
        cloudy: dict[str, str] = {}
        for entry in hass.config_entries.async_entries():
            if entry.domain in cloudy or entry.domain in ("cloud", "hauswerk") or getattr(entry, "disabled_by", None):
                continue
            try:
                integ = await async_get_integration(hass, entry.domain)
            except Exception:  # noqa: BLE001
                continue
            iot = str(getattr(integ, "iot_class", "") or "")
            if entry.domain == "bambu_lab" and "cloud" not in iot:
                iot = "cloud_push" if any("bambu_cloud" == str(s.state) for s in hass.states.async_all("sensor") if "verbindungsmodus" in s.entity_id or "connection_mode" in s.entity_id) else iot
            if iot.startswith("cloud"):
                cloudy[entry.domain] = getattr(integ, "name", entry.domain)
        if cloudy:
            hints = [f"{n}: {LOCAL_HINT[d]}" for d, n in cloudy.items() if LOCAL_HINT.get(d) and LOCAL_HINT[d] != "–"]
            items.append({"id": "cloud", "grp": "Cloud", "lvl": "warn" if len(cloudy) > 3 else "ok",
                          "title": f"{len(cloudy)} Integration{'en' if len(cloudy) != 1 else ''} über Hersteller-Clouds",
                          "text": ", ".join(sorted(cloudy.values())),
                          "fix": ("Lokal geht: " + " · ".join(hints)) if hints else "Wo möglich lokal einbinden – dann zählen Ausfälle und Lücken beim Hersteller nicht"})
    except Exception:  # noqa: BLE001
        pass

    # --- Updates (aus der Update-Übersicht) und Homematic-Zentrale
    try:
        from . import updates as upd  # noqa: PLC0415
        col = upd.collect(hass)
        sec = [i for i in col.get("items") or [] if i.get("security")]
        core = [i for i in col.get("items") or [] if i.get("group") == "ha"]
        lvl = "bad" if sec else "warn" if core else "ok"
        items.append({"id": "updates", "grp": "Updates", "lvl": lvl,
                      "title": f"{len(sec)} Sicherheits-Update{'s' if len(sec) != 1 else ''} offen" if sec else "Home Assistant nicht aktuell" if core else "Keine wichtigen Updates offen",
                      "text": ", ".join(f"{i['name']} {i.get('latest') or ''}" for i in (sec or core)[:4]), "fix": "Wartung › Updates" if lvl != "ok" else ""})
        ccu = [i for i in col.get("items") or [] if re.search(r"ccu|raspberrymatic|homematic", f"{i.get('id')} {i.get('name')}", re.I) and i.get("group") == "device"]
        if ccu:
            items.append({"id": "ccu_fw", "grp": "Updates", "lvl": "warn", "title": "Firmware der Homematic-Zentrale veraltet",
                          "text": ", ".join(f"{i['name']} → {i.get('latest')}" for i in ccu), "fix": "Update in der CCU-Oberfläche einspielen"})
    except Exception:  # noqa: BLE001
        pass

    # --- Backup (Backup-Integration von Home Assistant: Sensoren – englisch wie deutsch benannt – und alle Backups im Backup-Manager)
    last = None
    for st in hass.states.async_all("sensor"):
        if re.search(r"backup.*last_successful|last_successful.*backup|letzte[sn]?_erfolgreiche|letzte.*erfolgreiche.*sicherung", st.entity_id) \
                and not re.search(r"grosse|size", st.entity_id) and st.state not in ("unknown", "unavailable", ""):
            d = dt_util.parse_datetime(st.state)
            if d is not None and (last is None or d > last):
                last = d
    try:
        from . import nas as _nas  # noqa: PLC0415
        bk = await _nas.async_refresh_list(hass)
        if bk.get("last") and (last is None or bk["last"] > last.timestamp()):
            last = dt_util.utc_from_timestamp(bk["last"])
    except Exception:  # noqa: BLE001
        pass
    if last is not None:
        age = (now - last.timestamp()) / DAY
        items.append({"id": "backup", "grp": "Backup", "lvl": "bad" if age > 2 * BACKUP_WARN_DAYS else "warn" if age > BACKUP_WARN_DAYS else "ok",
                      "title": f"Letztes Backup vor {age:.0f} Tag{'en' if round(age) != 1 else ''}" if age >= 1 else "Backup von heute",
                      "text": dt_util.as_local(last).strftime("%d.%m.%Y %H:%M"), "fix": "Einstellungen › System › Backups: automatisch, verschlüsselt, auch außer Haus" if age > BACKUP_WARN_DAYS else ""})
    else:
        items.append({"id": "backup", "grp": "Backup", "lvl": "warn", "title": "Kein Backup gefunden", "text": "",
                      "fix": "Einstellungen › System › Backups: automatische Backups einrichten (verschlüsselt, auch außer Haus)"})

    # --- Backup-Ziel und Fehlschlag (Backup-Manager von Home Assistant)
    try:
        from . import nas  # noqa: PLC0415
        # Netzwerk hat NAS und Backup gerade gelesen – nicht ein zweites Mal
        b = nas_cache[1] if nas_cache else nas.backup_info(hass, [n["name"] for n in nas.collect(hass)], now)
        if b and b.get("failed"):
            f = b["failed"]
            items.append({"id": "backup_fail", "grp": "Backup", "lvl": "bad", "title": "Letztes Backup fehlgeschlagen",
                          "text": " · ".join(x for x in (dt_util.as_local(dt_util.utc_from_timestamp(f["at"])).strftime("%d.%m.%Y %H:%M"), f.get("why") or "") if x),
                          "fix": "Einstellungen › System › Backups: Fehler ansehen, Ziel erreichbar?"})
        if b and b.get("missing") and not b.get("failed"):
            items.append({"id": "backup_ziel", "grp": "Backup", "lvl": "warn", "title": f"Backup nicht angekommen: {', '.join(b['missing'])}",
                          "text": "das neueste automatische Backup fehlt an diesem Ziel",
                          "fix": "Einstellungen › System › Backups: Ziel erreichbar (NAS wach, Freigabe, Passwort)?"})
        if b and b.get("known") and not b.get("external"):
            items.append({"id": "backup_ext", "grp": "Backup", "lvl": "warn", "title": "Backups nur auf Home Assistant",
                          "text": "fällt der Rechner aus, sind auch die Backups weg",
                          "fix": "Einstellungen › System › Speicher › Netzwerkspeicher hinzufügen (z. B. Freigabe auf dem NAS, Zweck „Backup“), dann unter Backups als Ziel wählen"})
    except Exception:  # noqa: BLE001
        pass

    checks = [{"id": k, "title": t, "text": x, "done": bool(done.get(k) and now - done[k] < CHECK_VALID_DAYS * DAY),
               "at": done.get(k)} for k, t, x in CHECKLIST]
    open_checks = sum(1 for c in checks if not c["done"])
    return {"t": round(now), "lvl": _lvl(items), "items": items, "checks": checks, "open_checks": open_checks,
            "warn": sum(1 for i in items if i["lvl"] != "ok")}
