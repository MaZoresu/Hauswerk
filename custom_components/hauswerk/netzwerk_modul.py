"""Netzwerk (eigenes Modul): Geräte aus FRITZ!Box Netzwerk, Mesh, NAS (QNAP) mit Wake-on-LAN und die Backups von Home Assistant.

Eigener Speicher („hauswerk.netzwerk“) und eigener Minutentakt. Die Schalter (ww_network, ww_net_new, ww_nas) liegen bei
den Wachwerk-Einstellungen, damit bestehende Einstellungen bleiben; Internet-Ausfälle (Haus-Technik) misst weiter Wachwerk.
Beim ersten Start werden die Merkdaten aus dem Wachwerk-Speicher übernommen.
"""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import perf
from .const import NETWORK_STORAGE_KEY
from .core import Haus
from .log import Protokoll

_LOGGER = logging.getLogger(__name__)

MOVED = ("net_known", "net_want", "net_watch", "net_told", "net_init", "net_auto", "nas_hist", "nas_down", "nas_told", "nas_wake", "backup_fail_told")


class Netzwerk:
    def __init__(self, hass: HomeAssistant, log: Protokoll, haus: Haus, ww) -> None:
        self.hass = hass
        self.log = log
        self.haus = haus
        self.ww = ww
        self._store: Store = Store(hass, 1, NETWORK_STORAGE_KEY)
        self._persist: dict[str, Any] = {}
        self._unsubs: list = []
        self._net: dict[str, Any] | None = None
        self._nas: list[dict[str, Any]] | None = None
        self._backup: dict[str, Any] | None = None
        self._nas_extra: dict[str, Any] = {"wol": {}, "disabled": [], "t": 0}
        haus.extra_status["netzwerk"] = self.status

    @property
    def settings(self) -> dict[str, Any]:
        return self.ww.settings

    def _ww_persist(self) -> dict[str, Any]:
        return getattr(self.ww, "_persist", {}) or {}

    def _event(self, kind: str, text: str) -> None:
        self.ww._event(kind, text)

    def _dur(self, minutes: float) -> str:
        return self.ww._dur(minutes)

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if stored is None:
            # Umzug: Merkdaten (bekannte Geräte, Soll-Netz, wichtig, NAS-Verlauf …) aus dem Wachwerk-Speicher übernehmen
            old = self._ww_persist()
            self._persist = {k: old.pop(k) for k in MOVED if k in old}
            if self._persist:
                self.ww._save()
            self._save()
        else:
            self._persist = stored.get("persist") or {}

    def _save(self) -> None:
        self._store.async_delay_save(self._data, 5)

    def _data(self) -> dict[str, Any]:
        return {"persist": self._persist}

    async def async_start(self) -> None:
        self.haus.action_handlers["ww_nas_wake"] = lambda d, by: self.hass.async_create_task(self.async_nas_wake(str(d.get("id") or ""), by=by))
        self.haus.action_handlers["ww_net_known"] = lambda d, by: self.hass.async_create_task(self.async_network("known", str(d.get("key") or ""), by=by))
        self._unsubs.append(async_track_time_interval(self.hass, self._async_tick, timedelta(minutes=1)))
        self.hass.async_create_task(self._async_tick())

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self._data())

    def _repeaters_watched(self) -> bool:
        """Überwacht Wachwerk unter „Internet & WLAN“ die Repeater (Verbindungs-Sensoren)?"""
        try:
            return bool((self.ww.more() or {}).get("devices"))
        except Exception:  # noqa: BLE001
            return False

    @perf.timed("netzwerk.minute")
    async def _async_tick(self, _now=None) -> None:
        self.haus.status_dirty("netzwerk")  # Status im Panel beim nächsten Abruf neu berechnen
        if self.settings.get("ww_nas", True):
            from . import nas  # noqa: PLC0415
            await nas.async_refresh_list(self.hass)
            self._nas_scan()
        if self.settings.get("ww_network", True):
            self._net_scan()
        if self.settings.get("ww_screen"):
            await self._async_screen()

    # ------------------------------------------------------------ Bildschirmzeit (Internet je Gerät nach Zeitplan)
    def _screen_rules(self) -> list[dict[str, Any]]:
        return [r for r in self.settings.get("ww_screen") or [] if isinstance(r, dict) and r.get("id")]

    async def _async_screen(self, now: float | None = None) -> None:
        """Nur bei einem Wechsel schalten (sperren ab / frei ab / „+30 Min.“ vorbei) – dazwischen bleibt Handarbeit stehen."""
        from . import netzwerk  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        local = dt_util.as_local(dt_util.utc_from_timestamp(now))
        p = self._persist
        state = p.setdefault("screen_state", {})
        extra = p.setdefault("screen_extra", {})
        sws = netzwerk.inet_switches(self.hass)
        rules = self._screen_rules()
        changed = False
        for k in [k for k in list(state) if k not in {r["id"] for r in rules}]:
            state.pop(k, None)
            changed = True
        for r in rules:
            ex = extra.get(r["id"])
            if ex and ex <= now:
                extra.pop(r["id"], None)
                ex = None
                changed = True
            want = "block" if netzwerk.screen_blocked(r, local, ex) else "free"
            if state.get(r["id"]) == want:
                continue
            state[r["id"]] = want
            changed = True
            names = []
            for key in r.get("keys") or []:
                sw = sws.get(key)
                if not sw:
                    continue
                st = self.hass.states.get(sw)
                target = "off" if want == "block" else "on"
                if st is not None and st.state == target:
                    continue
                try:
                    await self.hass.services.async_call("switch", "turn_off" if want == "block" else "turn_on", {"entity_id": sw}, blocking=True)
                    names.append(self._dev_name(key))
                except Exception:  # noqa: BLE001 - ein Gerät darf die anderen nicht aufhalten
                    _LOGGER.warning("Bildschirmzeit: %s nicht schaltbar", sw, exc_info=True)
            if names:
                txt = f"Bildschirmzeit {r.get('name') or ''}: Internet {'gesperrt' if want == 'block' else 'wieder frei'} – {', '.join(names)}"
                self.log.add("security", txt.replace("  ", " "), None, module="netzwerk")
        if changed:
            self._save()

    def _dev_name(self, key: str) -> str:
        d = next((x for x in (getattr(self, "_net", None) or {}).get("devices") or [] if x["key"] == key), None)
        return d["name"] if d else key

    def screen_status(self, now: float | None = None) -> list[dict[str, Any]]:
        from . import netzwerk  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        local = dt_util.as_local(dt_util.utc_from_timestamp(now))
        extra = self._persist.get("screen_extra") or {}
        used = self._persist.get("screen_more_day") or {}
        out = []
        for r in self._screen_rules():
            ex = extra.get(r["id"]) if (extra.get(r["id"]) or 0) > now else None
            out.append({"id": r["id"], "name": r.get("name") or "Bildschirmzeit", "enabled": r.get("enabled") is not False,
                        "blocked": netzwerk.screen_blocked(r, local, ex), "next": netzwerk.screen_next(r, local, ex), "extra_until": ex,
                        "devices": [self._dev_name(k) for k in r.get("keys") or []], "more_used": used.get(r["id"]) == local.date().isoformat()})
        return out

    async def async_screen_more(self, rid: str, minutes: int = 30, admin: bool = False, by: str = "") -> list[dict[str, Any]]:
        """„+30 Min.“: Internet für diese Regel länger frei – ohne Admin einmal am Tag."""
        now = dt_util.utcnow().timestamp()
        local = dt_util.as_local(dt_util.utc_from_timestamp(now))
        r = next((x for x in self._screen_rules() if x["id"] == rid), None)
        if r is None:
            raise ValueError("Unbekannte Bildschirmzeit")
        used = self._persist.setdefault("screen_more_day", {})
        if not admin:
            minutes = 30  # ohne Admin: genau „+30 Min.“
        if not admin and used.get(rid) == local.date().isoformat():
            raise ValueError("Heute schon verlängert – weitere Minuten nur mit Admin-Rechten")
        extra = self._persist.setdefault("screen_extra", {})
        if minutes <= 0:
            extra.pop(rid, None)
        else:
            base = max(now, extra.get(rid) or 0)
            extra[rid] = round(base + minutes * 60)
            used[rid] = local.date().isoformat()
        self.log.add("security", f"Bildschirmzeit {r.get('name') or ''}: {'+' + str(minutes) + ' Min.' if minutes > 0 else 'Verlängerung beendet'}"
                     + (f" ({by})" if by else ""), None, module="netzwerk")
        await self._async_screen(now)
        return self.screen_status(now)

    def nas_cache(self) -> tuple[list[dict[str, Any]], dict[str, Any] | None] | None:
        """Für den Sicherheits-Check: zuletzt gelesener NAS und Backup-Stand (kein zweites Einlesen)."""
        return (self._nas, self._backup) if self._nas is not None else None

    def status(self) -> dict[str, Any]:
        return {"network": self.network_summary() if self.settings.get("ww_network", True) else None, "nas": self.nas_status()}

    # ------------------------------------------------------------ NAS (QNAP) und Backups
    def _nas_scan(self, now: float | None = None) -> list[dict[str, Any]]:
        """NAS einlesen, Speicher-Verlauf je Tag merken, Probleme melden; Backups von Home Assistant prüfen."""
        from . import nas  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        p = self._persist
        hist = p.setdefault("nas_hist", {})
        lst = nas.collect(self.hass, hist, now)
        changed = False
        down = p.setdefault("nas_down", {})
        for n in lst:
            for v in n["volumes"]:
                before = (hist.get(f"{n['id']}:{v['name']}") or [[0]])[-1][0]
                nas.record(hist, f"{n['id']}:{v['name']}", v["pct"], now)
                changed |= hist[f"{n['id']}:{v['name']}"][-1][0] != before if v["pct"] is not None else False
            # nicht erreichbar ab 10 Min.
            if not n["on"]:
                if n["id"] not in down:
                    down[n["id"]] = round(now)
                    changed = True
                if self._wakeable(n):
                    # lässt sich wecken → schläft (Energiesparen bzw. Zeitplan): keine Meldung, nur „schläft“ auf der Netzwerk-Seite
                    self.haus.clear(f"ww_nas_off:{n['id']}")
                elif now - down[n["id"]] >= 600:
                    acts = [{"title": "Aufwecken", "do": "ww_nas_wake", "data": {"id": n["id"]}}] if self._nas_macs(n) else []
                    self.haus.notify(f"ww_nas_off:{n['id']}", "nas", f"{n['name']} nicht erreichbar", f"seit {self._dur((now - down[n['id']]) / 60)} – Strom bzw. Netzwerk prüfen",
                                     actions=acts + [{"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
            elif n["id"] in down:
                mins = (now - down.pop(n["id"])) / 60
                changed = True
                self.haus.clear(f"ww_nas_off:{n['id']}")
                if mins >= 10:
                    self._event("net", f"{n['name']} wieder erreichbar – war {self._dur(mins)} weg")
            told = set(p.get("nas_told") or [])
            now_ids = set()
            for i in n["issues"]:
                if i["id"] == "off":
                    continue
                key = f"ww_nas:{n['id']}:{i['id']}"
                now_ids.add(key)
                if key not in told:
                    told.add(key)
                    changed = True
                    self.log.add("security", f"{n['name']}: {i['text']}", None, module="netzwerk")
                    self._event("net", f"{n['name']}: {i['text']}")
                hint = ("Platte tauschen – vorher sichern!" if i["id"].startswith("drive:") else "Aufräumen oder erweitern" if i["id"].startswith("vol:")
                        else "Lüftung und Staub prüfen" if "hot" in i["id"] or i["id"] == "temp" else "Im QNAP-Menü (QTS) nachsehen")
                self.haus.notify(key, "nas", f"{n['name']}: {i['text']}", hint, actions=[{"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
            for key in [k for k in told if k.startswith(f"ww_nas:{n['id']}:") and k not in now_ids]:
                told.discard(key)
                self.haus.clear(key)
                changed = True
            p["nas_told"] = sorted(told)[-100:]
            # wichtig auf der Netzwerk-Seite (einmal vorschlagen – wer es abwählt, bleibt dabei)
            net = getattr(self, "_net", None)
            if net and n["on"]:
                auto = set(p.get("net_auto") or [])
                watch = set(p.get("net_watch") or [])
                for d in net["devices"]:
                    if d["key"] not in auto and (str(d["name"]).lower() == n["name"].lower() or (d.get("ha") or {}).get("id") == n["id"]):
                        auto.add(d["key"])
                        watch.add(d["key"])
                        changed = True
                p["net_auto"], p["net_watch"] = sorted(auto), sorted(watch)
        wk = p.get("nas_wake")
        if wk:
            n = next((x for x in lst if x["id"] == wk["id"]), None)
            if n is not None and n["on"]:
                p["nas_wake"] = None
                changed = True
                mins = (now - wk["at"]) / 60
                self.haus.notify(f"ww_nas_wake:{n['id']}", "nas", f"{n['name']} ist wach", f"nach {max(1, round(mins))} Min. erreichbar", open=False)
                self._event("net", f"{n['name']} aufgeweckt")
            elif now - wk["at"] > 300:
                p["nas_wake"] = None
                changed = True
                name = n["name"] if n else "NAS"
                self.haus.notify(f"ww_nas_wake:{wk['id']}", "nas", f"{name} reagiert nicht", "Wake-on-LAN im QNAP eingeschaltet? (Systemsteuerung › Hardware › Allgemein) – sonst Strom prüfen", open=False)
                self.log.add("security", f"{name} reagiert nicht auf Wake-on-LAN", None, module="netzwerk")
        self._nas = lst
        # Backups von Home Assistant
        b = nas.backup_info(self.hass, [n["name"] for n in lst], now)
        self._backup = b
        if b and b.get("failed"):
            f = b["failed"]
            self.haus.notify(f"ww_backup_fail:{f['at']}", "nas", "Backup fehlgeschlagen",
                             (f"{f['why']} – " if f.get("why") else "") + "Einstellungen › System › Backups prüfen", actions=[{"title": "Gesehen", "do": "ack"}], open=False)
            if p.get("backup_fail_told") != f["at"]:
                p["backup_fail_told"] = f["at"]
                self.log.add("security", "Backup fehlgeschlagen", f.get("why") or "", module="netzwerk")
                changed = True
        # Meldungsliste: Backup-Stand (fehlgeschlagen bzw. nicht angekommen) – so lange, wie es so ist
        bk: dict[str, dict] = {}
        if b and b.get("failed"):
            bk["ww_backup"] = {"mod": "netzwerk", "stufe": "todo", "title": "Backup fehlgeschlagen", "message": b["failed"].get("why") or "",
                               "icon": "mdi:backup-restore", "go": {"tab": "network"}}
        elif b and b.get("missing"):
            bk["ww_backup"] = {"mod": "netzwerk", "stufe": "todo", "title": f"Backup nicht angekommen: {', '.join(b['missing'])}",
                               "message": "neuestes automatisches Backup fehlt dort", "icon": "mdi:backup-restore", "go": {"tab": "network"}}
        self.haus.melde_sync("netzwerk:backup", bk)
        if changed:
            self._save()
        return lst

    def _sleeping_nas(self, d: dict[str, Any]) -> bool:
        """Gerät der Netzwerk-Seite ist ein Server, der gerade schläft (nicht erreichbar, aber per Wake-on-LAN weckbar)."""
        for n in getattr(self, "_nas", None) or []:
            if n["on"] or not (str(d.get("name", "")).lower() == n["name"].lower() or (d.get("ha") or {}).get("id") == n["id"]):
                continue
            if self._wakeable(n):
                return True
        return False

    def _wakeable(self, n: dict[str, Any]) -> bool:
        """Server lässt sich per Wake-on-LAN wecken (MAC bekannt und Knopf bzw. Dienst „Wake on LAN“ vorhanden)."""
        from . import nas  # noqa: PLC0415
        macs = self._nas_macs(n)
        return bool(macs and (nas.wol_buttons(self.hass, macs) or self.hass.services.has_service("wake_on_lan", "send_magic_packet")))

    def _nas_macs(self, n: dict[str, Any]) -> list[str]:
        """MAC-Adressen des NAS aus der Netzwerk-Seite (gleicher Name bzw. gleiches Gerät)."""
        net = getattr(self, "_net", None) or {}
        return [d["mac"] for d in net.get("devices") or [] if d.get("mac") and (str(d["name"]).lower() == n["name"].lower() or (d.get("ha") or {}).get("id") == n["id"])]

    async def async_nas_wake(self, nas_id: str, by: str | None = None) -> bool:
        """NAS per Wake-on-LAN wecken: Knopf der Integration „Wake on LAN“, sonst Dienst wake_on_lan.send_magic_packet."""
        from . import nas  # noqa: PLC0415
        lst = getattr(self, "_nas", None) or self._nas_scan()
        n = next((x for x in lst if x["id"] == nas_id), None) or (lst[0] if lst and not nas_id else None)
        if n is None:
            return False
        macs = self._nas_macs(n)
        btns = nas.wol_buttons(self.hass, macs)
        ok = False
        try:
            if btns:
                await self.hass.services.async_call("button", "press", {"entity_id": btns}, blocking=True)
                ok = True
            elif macs and self.hass.services.has_service("wake_on_lan", "send_magic_packet"):
                for m in macs:
                    await self.hass.services.async_call("wake_on_lan", "send_magic_packet", {"mac": m}, blocking=True)
                ok = True
        except Exception as err:  # noqa: BLE001
            self.log.add("error", f"{n['name']} aufwecken fehlgeschlagen", str(err), module="netzwerk")
            return False
        if ok:
            self._persist["nas_wake"] = {"id": n["id"], "at": round(dt_util.utcnow().timestamp())}
            self.haus.clear(f"ww_nas_wake:{n['id']}")
            self.log.add("security", f"{n['name']} wird aufgeweckt", by or "", module="netzwerk")
            self._save()
            self.haus.push_status("netzwerk")
        return ok

    def nas_status(self) -> dict[str, Any] | None:
        if not self.settings.get("ww_nas", True):
            return None
        from . import nas  # noqa: PLC0415
        lst = getattr(self, "_nas", None)
        if lst is None:
            lst = self._nas_scan()
        b = getattr(self, "_backup", None)
        if not lst and not b:
            return None
        ex = self._nas_extras(lst)
        return {"list": [{**n, "wol": ex["wol"].get(n["id"], False), "sleep": not n["on"] and bool(ex["wol"].get(n["id"], False)),
                          **({"lvl": "na"} if not n["on"] and ex["wol"].get(n["id"], False) else {})} for n in lst], "backup": b, "disabled": ex["disabled"],
                "wake": self._persist.get("nas_wake")}

    def _nas_extras(self, lst: list[dict[str, Any]]) -> dict[str, Any]:
        """Wake-on-LAN-Knöpfe und abgeschaltete Platten-Sensoren: Register-Suche nur alle 10 Min. statt bei jeder Statusmeldung."""
        from . import nas  # noqa: PLC0415
        now = dt_util.utcnow().timestamp()
        ids = tuple(n["id"] for n in lst)
        if now - self._nas_extra["t"] > 600 or self._nas_extra.get("ids") != ids or self._nas_extra.get("net") != (self._net or {}).get("t"):
            wol = {}
            for n in lst:
                macs = self._nas_macs(n)
                wol[n["id"]] = bool(nas.wol_buttons(self.hass, macs) or (macs and self.hass.services.has_service("wake_on_lan", "send_magic_packet")))
            self._nas_extra = {"wol": wol, "disabled": nas.disabled_hint(self.hass) if lst else [], "t": now, "ids": ids, "net": (self._net or {}).get("t")}
        return self._nas_extra

    # ------------------------------------------------------------ Netzwerk (Geräte aus FRITZ!Box Netzwerk)
    def _net_scan(self, now: float | None = None) -> dict[str, Any]:
        """Geräte einlesen; beim ersten Mal alle als bekannt merken; neue Geräte und wichtige Geräte offline melden."""
        from . import netzwerk  # noqa: PLC0415
        now = now or dt_util.utcnow().timestamp()
        p = self._persist
        res = netzwerk.collect(self.hass, p, now)
        known = p.setdefault("net_known", {})
        if not p.get("net_init") and res["devices"]:
            for d in res["devices"]:
                known.setdefault(d["key"], {"name": d["name"], "t": round(now)})
            p["net_init"] = round(now)
            self.log.add("security", "Netzwerk eingelesen", f"{res['n']} Geräte als bekannt gemerkt", module="netzwerk")
            self._save()
            res = netzwerk.collect(self.hass, p, now)
        told = p.setdefault("net_told", [])
        for d in res["devices"]:
            if d["new"] and d["key"] not in told and self.settings.get("ww_net_new", True):
                told.append(d["key"])
                what = " · ".join(x for x in (d["ip"], netzwerk.NETS.get(d["net"]), d["conn"]) if x)
                self.haus.notify(f"ww_netnew:{d['key']}", "net", "Neues Gerät im Netz", f"{d['name']} – {what}",
                                 actions=[{"title": "Kenne ich", "do": "ww_net_known", "data": {"key": d["key"]}},
                                          {"title": "Ansehen", "uri": "/hauswerk/netzwerk/uebersicht"}])
                self._event("net", f"Neues Gerät: {d['name']}")
                nl = p.setdefault("net_newlog", [])
                nl.append({"key": d["key"], "name": d["name"], "t": round(now)})
                p["net_newlog"] = nl[-50:]
                self.log.add("security", "Neues Gerät im Netz", f"{d['name']} · {what}", module="netzwerk")
                self._save()
            if d["watch"]:
                key = f"ww_netwatch:{d['key']}"
                if not d["on"] and self._sleeping_nas(d):
                    d["sleep"] = True
                    self.haus.clear(key)  # schlafender Server (per Netzwerk weckbar) – keine Offline-Meldung
                elif d.get("repeater") and self._repeaters_watched():
                    self.haus.clear(key)  # Repeater meldet Wachwerk (Internet & WLAN) schon nach 10 Min. – nicht doppelt
                elif not d["on"] and d["last"] and now - d["last"] >= 1800:
                    self.haus.notify(key, "net", f"{d['name']} offline", f"seit {self._dur((now - d['last']) / 60)} nicht im Netz", actions=[{"title": "Gesehen", "do": "ack"}])
                elif d["on"]:
                    self.haus.clear(key)
        p["net_told"] = told[-200:]
        # Meldungsliste: Gerät im falschen Netz (Netzwerk meldet selbst – keine eigene „Zu tun“-Karte mehr)
        nets = netzwerk.NETS
        self.haus.melde_sync("netzwerk:netz", {
            f"ww_netwrong:{d['key']}": {"mod": "netzwerk", "stufe": "todo", "title": f"{d['name']} im falschen Netz",
                                       "message": f"steht im {nets.get(d['net'], d['net'])}, soll ins {nets.get(d['want'], d['want'])}",
                                       "icon": "mdi:swap-horizontal", "go": {"pop": f"netdev:{d['key']}"}}
            for d in res["devices"] if d.get("wrong") and d.get("want")})
        self._net = res
        smp = netzwerk.tp_sample(netzwerk.throughput(self.hass))
        if smp is not None:
            p["net_tp"] = netzwerk.tp_record(p.get("net_tp") or [], now, smp)
        return res

    async def async_network(self, action: str, key: str = "", value: Any = None, by: str | None = None) -> dict[str, Any]:
        """known (Kenne ich, optional mit Name) · forget · want (Soll-Netz heim/smart/gast/None) · watch (wichtig an/aus) · scan."""
        p = self._persist
        res = getattr(self, "_net", None) or self._net_scan()
        dev = next((d for d in res["devices"] if d["key"] == key), None)
        name = (dev or {}).get("name") or key
        if action == "known" and key:
            p.setdefault("net_known", {})[key] = {"name": str(value).strip()[:60] if value else name, "t": round(dt_util.utcnow().timestamp())}
            self.haus.clear(f"ww_netnew:{key}")
            self.log.add("security", f"Netzwerk: {name} ist bekannt", by or "", module="netzwerk")
        elif action == "forget" and key:
            (p.get("net_known") or {}).pop(key, None)
            p["net_told"] = [k for k in p.get("net_told") or [] if k != key]
        elif action == "want" and key:
            w = p.setdefault("net_want", {})
            if value in ("heim", "smart", "gast"):
                w[key] = value
            else:
                w.pop(key, None)
        elif action == "inet" and key:
            sw = (dev or {}).get("inet_sw")
            if not sw:
                raise ValueError("Für dieses Gerät gibt es keinen Schalter „Internetzugang“ (FRITZ!Box Tools).")
            await self.hass.services.async_call("switch", "turn_on" if value else "turn_off", {"entity_id": sw}, blocking=True)
            self.log.add("security", f"Netzwerk: Internet für {name} {'erlaubt' if value else 'gesperrt'}", by or "", module="netzwerk")
            self._event("net", f"Internet {'erlaubt' if value else 'gesperrt'}: {name}")
        elif action == "watch" and key:
            ws = set(p.get("net_watch") or [])
            ws.add(key) if value else ws.discard(key)
            p["net_watch"] = sorted(ws)
            if not value:
                self.haus.clear(f"ww_netwatch:{key}")
        res = self._net_scan()
        self._save()
        self.haus.push_status("netzwerk")
        return self.network_full(res)

    def network_full(self, res: dict[str, Any] | None = None) -> dict[str, Any]:
        from . import netzwerk  # noqa: PLC0415
        res = res or getattr(self, "_net", None) or self._net_scan()
        now = dt_util.utcnow().timestamp()
        return {**res, "outages": [o for o in self._ww_persist().get("net_outages") or [] if now - o["at"] < 30 * 86400],
                "throughput": netzwerk.throughput(self.hass), "mesh": netzwerk.mesh(self.hass), "tp_hist": self._persist.get("net_tp") or [],
                "newlog": [n for n in self._persist.get("net_newlog") or [] if now - n["t"] < 30 * 86400][-20:], "screen": self.screen_status(now)}

    def network_summary(self) -> dict[str, Any] | None:
        res = getattr(self, "_net", None)
        if not res or not res["devices"]:
            return {"n": 0, "source": None} if self.settings.get("ww_network", True) else None
        by = {d["key"]: d for d in res["devices"]}
        return {"n": res["n"], "online": res["online"], "guest": res["guest"], "wlan": res["wlan"], "lan": res["lan"], "source": res["source"],
                "new": [{"key": k, "name": by[k]["name"], "ip": by[k]["ip"]} for k in res["new"]][:10],
                "wrong": len(res["wrong"]), "watch_off": [by[k]["name"] for k in res["watch_off"]],
                "lost": sum(1 for d in res["devices"] if d.get("lost")), "blocked": sum(1 for d in res["devices"] if d.get("inet") is False),
                "screen": self.screen_status(),
                "outages30": len([o for o in self._ww_persist().get("net_outages") or [] if dt_util.utcnow().timestamp() - o["at"] < 30 * 86400])}

