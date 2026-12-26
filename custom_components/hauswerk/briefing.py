"""Morgen-Briefing und Abend-Rückblick: eine Nachricht am Morgen mit dem, was heute im Haus wichtig ist, und am Abend
der Tag im Haus mit Blick auf morgen – aus allen Modulen.

Jeder Baustein liefert Zeilen (Wichtigkeit, Text) oder einen Grund, warum er heute fehlt („kein Wetterdienst“).
Zeilen werden nach Wichtigkeit sortiert (Warnungen → zu tun → Info), höchstens MAX_LINES; der Rest steht als
„+n weitere in Hauswerk“ darunter. Vorschau im Panel und gesendete Nachricht kommen aus derselben Funktion.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable

from homeassistant.util import dt as dt_util

from .const import MODULE_CLEAN, MODULE_GARDEN, MODULE_HEATING, MODULE_NETWORK, MODULE_POWER, MODULE_PRINT, MODULE_SECURITY
from . import geraet

_LOGGER = logging.getLogger(__name__)

MAX_LINES = 6
WARN, TODO, INFO = 0, 1, 2

# Bausteine: Schlüssel, Emoji, Name (Reihenfolge = Reihenfolge bei gleicher Wichtigkeit)
BLOCKS: list[tuple[str, str, str]] = [
    ("warn", "⚠️", "Warnungen & Nacht"),
    ("weather", "🌤️", "Wetter heute"),
    ("cal", "📅", "Termine heute"),
    ("heat", "🔥", "Heizung & Fenster"),
    ("energy", "⚡", "Strom & Geräte"),
    ("waste", "🗑️", "Müll & Wartung"),
    ("garden", "🌱", "Garten"),
    ("clean", "🧹", "Putzen"),
    ("tech", "🖥️", "Drucker, Netzwerk & Updates"),
]
BLOCK_KEYS = [b[0] for b in BLOCKS]
# Abend-Rückblick
EVE_BLOCKS: list[tuple[str, str, str]] = [
    ("open", "🚪", "Noch offen"),
    ("tomorrow", "📅", "Morgen"),
    ("e_energy", "⚡", "Strom heute"),
    ("e_heat", "🔥", "Heizung heute"),
    ("done", "✅", "Erledigt heute"),
]
EVE_KEYS = [b[0] for b in EVE_BLOCKS]
ICON = {b[0]: b[1] for b in BLOCKS + EVE_BLOCKS}

COND = {"sunny": "Sonnig", "clear-night": "Klar", "partlycloudy": "Teils bewölkt", "cloudy": "Bewölkt", "fog": "Nebel",
        "rainy": "Regen", "pouring": "Starkregen", "snowy": "Schnee", "snowy-rainy": "Schneeregen", "hail": "Hagel",
        "lightning": "Gewitter", "lightning-rainy": "Gewitter mit Regen", "windy": "Windig", "windy-variant": "Windig", "exceptional": "Unwetter"}
WEEKDAY = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTH = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]
NIGHT_KINDS = {"fire": WARN, "water": WARN, "power": TODO, "cam": TODO, "bell": INFO, "fridge": WARN, "problem": TODO}


def _de(v: float, nd: int = 0) -> str:
    return f"{v:.{nd}f}".replace(".", ",").replace("-", "−")


_f = geraet.num  # gemeinsamer Zahl-Umwandler (geraet.py)


def _hm(ts: float) -> str:
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).strftime("%H:%M")


def _names(xs: list[str], n: int = 3) -> str:
    xs = list(dict.fromkeys(x for x in xs if x))
    return ", ".join(xs[:n]) + (f" und {len(xs) - n} weitere" if len(xs) > n else "")


_EMOJI = re.compile(r"^[\W_]+", re.UNICODE)


def event_kind(title: str, calendar: str = "") -> str:
    """Art eines Kalendereintrags: Geburtstag, Hochzeits-/Jahrestag, Todestag oder sonstiger Termin."""
    t = (title or "").lower()
    if "🕯" in t or "todestag" in t or "gedenk" in t:
        return "memorial"
    if "💍" in t or "hochzeit" in t or "trauung" in t or "jahrestag" in t:
        return "anniversary"
    if "🎂" in t or "geburtstag" in t or "geburt" in (calendar or "").lower() or "birthday" in (calendar or "").lower():
        return "birthday"
    return "event"


def with_years(title: str, description: str, year: int, kind: str) -> str:
    """Jährliche Serie ohne Alter im Titel: „(7)“ bzw. „(11.)“ aus „Jahrgang 2020“ / „seit 2016“ in der Beschreibung."""
    m = re.search(r"(?:jahrgang|seit)\s+(\d{4})", description or "", re.I)
    if not m or re.search(r"\(\s*\d+\.?\s*\)\s*$", title or "") or "†" in (title or ""):
        return title
    n = year - int(m.group(1))
    return f"{title} ({n}{'.' if kind == 'anniversary' else ''})" if n > 0 else title


def clean_title(title: str, kind: str) -> str:
    """Symbol vorn weg; bei Geburtstagen auch das Wort „Geburtstag“ (steht schon in der Zeile)."""
    t = _EMOJI.sub("", title or "").strip()
    if kind == "birthday":
        t = re.sub(r"^geburtstag(\s+von)?\s*:?\s*", "", t, flags=re.I).strip()
    return t or title


def title_for(day: date) -> str:
    return f"Guten Morgen – {WEEKDAY[day.weekday()]}, {day.day}. {MONTH[day.month - 1]}"


def eve_title(day: date) -> str:
    return f"Guten Abend – Rückblick {WEEKDAY[day.weekday()]}"


def only_info(lines: list[dict[str, Any]]) -> bool:
    """Nur Info-Zeilen (keine Warnung, nichts zu tun)? Dann darf „Nur wenn es etwas gibt“ das Briefing auslassen."""
    return all(x.get("prio", INFO) >= INFO for x in lines)


def due_at(now: datetime, hm: str | None, default: str, sent: str | None, late_min: int = 180) -> bool:
    """Uhrzeit erreicht, heute noch nicht gesendet, höchstens `late_min` Minuten verspätet (Neustart)."""
    if sent == now.date().isoformat():
        return False
    try:
        h, m = (int(x) for x in str(hm or default).split(":")[:2])
    except ValueError:
        h, m = (int(x) for x in default.split(":"))
    mins = now.hour * 60 + now.minute
    return h * 60 + m <= mins < h * 60 + m + late_min


class Briefing:
    """Baut das Briefing aus den Modulen; `hd` ist der Hauswerk-Kern (Dienste) mit Zugriff auf alle Module."""

    def __init__(self, hd) -> None:
        self.hd = hd
        self.hass = hd.hass
        self.haus = hd.haus

    # ------------------------------------------------------------ Bausteine
    def _warn(self) -> list[tuple[int, str]] | str:
        ww = self.hd._mod(MODULE_SECURITY)
        if ww is None:
            return "Wachwerk ist nicht eingerichtet"
        st = ww.status()
        out: list[tuple[int, str]] = []
        if st.get("fire"):
            out.append((WARN, "Rauchmelder schlägt Alarm"))
        if st.get("water_alarm"):
            out.append((WARN, "Wasser erkannt"))
        for w in (st.get("warnings") or [])[:2]:
            out.append((WARN, str(w.get("title") or "Unwetterwarnung")))
        # Was seit gestern 22 Uhr passiert ist
        since = (dt_util.start_of_local_day() - timedelta(hours=2)).timestamp()
        evs = [e for e in ww._persist.get("events") or [] if e.get("t", 0) >= since and e.get("k") in NIGHT_KINDS]
        evs += [e for e in ww._persist.get("events") or [] if e.get("t", 0) >= since and e.get("k") == "net" and "weg" in str(e.get("x"))
                and "wieder" not in str(e.get("x"))]
        if evs:
            lvl = min(NIGHT_KINDS.get(e.get("k"), TODO) for e in evs)
            texts = list(dict.fromkeys(str(e.get("x")) for e in sorted(evs, key=lambda e: e.get("t", 0))))
            out.append((lvl, "Nachts: " + " · ".join(texts[:3]) + (f" (+{len(texts) - 3})" if len(texts) > 3 else "")))
        probs = (st.get("more") or {}).get("problems") or []
        if probs:
            out.append((TODO, f"{len(probs)} {'Gerät meldet' if len(probs) == 1 else 'Geräte melden'} ein Problem: " + _names([p.get("name") for p in probs], 2)))
        high = [p["name"] for p in st.get("pollen") or [] if (p.get("today") or 0) >= 2]
        if high:
            out.append((INFO, "Pollenflug stark: " + _names(high)))
        return out

    def _weather(self) -> list[tuple[int, str]] | str:
        if not self.haus.weather_entity():
            return "kein Wetterdienst gewählt"
        today = dt_util.now().date().isoformat()
        day = next((d for d in getattr(self.haus, "daily", []) or [] if d.get("date") == today), None)
        if day is None:
            return "noch keine Vorhersage"
        bits = [COND.get(str(day.get("cond")), "")]
        lo, hi = day.get("lo"), day.get("hi")
        if lo is not None and hi is not None:
            bits.append(f"{_de(lo)} bis {_de(hi)} °C")
        elif hi is not None:
            bits.append(f"bis {_de(hi)} °C")
        # Regen ab … (Stundenvorhersage, heute)
        now = dt_util.now()
        for h in getattr(self.haus, "hourly", []) or []:
            if h.get("ts") is None:
                continue
            t = dt_util.as_local(dt_util.utc_from_timestamp(float(h["ts"])))
            if t.date() != now.date() or t < now - timedelta(hours=1):
                continue
            if (_f(h.get("mm")) or 0) >= 0.3 or (_f(h.get("prob")) or 0) >= 60:
                if str(day.get("cond")) not in ("rainy", "pouring", "snowy", "snowy-rainy"):
                    bits.append(f"ab {t.hour} Uhr {'Schnee' if (_f(h.get('temp')) or 5) <= 0 else 'Regen'}")
                break
        lvl = INFO
        if lo is not None and lo <= 0:
            bits.append("Glätte möglich")
        wind = _f(day.get("wind"))
        if wind is not None and wind >= 60:
            bits.append(f"Sturmböen bis {_de(wind)} km/h")
            lvl = TODO
        return [(lvl, ", ".join(b for b in bits if b))]

    async def _cal(self, day_offset: int = 0) -> list[tuple[int, str]] | str:
        p = self.haus.settings
        cals = list(dict.fromkeys([c for c in [p.get("main_calendar"), *(p.get("calendars") or [])] if c]))
        if not cals:
            return "kein Termin-Kalender gewählt"
        start = dt_util.start_of_local_day() + timedelta(days=day_offset)
        word = "Morgen" if day_offset else "Heute"
        try:
            res = await asyncio.wait_for(self.hass.services.async_call(
                "calendar", "get_events", {"entity_id": cals, "start_date_time": start.isoformat(), "end_date_time": (start + timedelta(days=1)).isoformat()},
                blocking=True, return_response=True), timeout=15)
        except Exception as err:  # noqa: BLE001 - Kalender nicht erreichbar
            return f"Kalender nicht erreichbar ({err.__class__.__name__})"
        evs, bdays, days = [], [], []
        for c in cals:
            for e in ((res or {}).get(c) or {}).get("events") or []:
                s = str(e.get("start") or "")
                title = str(e.get("summary") or "Termin")
                kind = event_kind(title, c)
                tm = None
                if "T" in s:
                    t = dt_util.parse_datetime(s)
                    tm = dt_util.as_local(t).strftime("%H:%M") if t else None
                if kind in ("birthday", "anniversary") and not tm:
                    title = with_years(title, str(e.get("description") or ""), start.year, kind)
                if kind == "birthday" and not tm:
                    bdays.append(clean_title(title, kind))
                elif kind in ("anniversary", "memorial") and not tm:
                    days.append(clean_title(title, kind))
                else:
                    evs.append((tm or "", f"{tm} {title}" if tm else title))
        out: list[tuple[int, str]] = []
        if bdays:
            out.append((TODO, f"{word} Geburtstag: " + _names(bdays, 4)))
        if days:
            out.append((INFO, f"{word}: " + _names(days, 3)))
        if evs:
            evs.sort(key=lambda x: (x[0] != "", x[0]))  # ganztägig zuerst, dann nach Uhrzeit
            out.append((INFO, ("Termine morgen: " if day_offset else "Termine: ") + _names([x[1] for x in evs], 4)))
        return out

    def _heat(self) -> list[tuple[int, str]] | str:
        ctl = self.hd._mod(MODULE_HEATING)
        if ctl is None or not ctl.rooms:
            return "Heizwerk ohne Räume"
        st = ctl.status().get("rooms") or {}
        name = lambda rid: (ctl.rooms.get(rid) or {}).get("name") or rid  # noqa: E731
        out: list[tuple[int, str]] = []
        openw = [name(r) for r, s in st.items() if s.get("windows_open")]
        if openw:
            out.append((TODO, "Fenster offen: " + _names(openw)))
        vent = [name(r) for r, s in st.items() if (s.get("air") or {}).get("balance", {}).get("level") == "bad" or s.get("vent")]
        if vent:
            out.append((TODO, "Lüften: " + _names(vent)))
        cold = [f"{name(r)} {_de(s['room_temp'], 1)}°" for r, s in st.items()
                if s.get("room_temp") is not None and s.get("target") is not None and not s.get("windows_open") and s["room_temp"] < s["target"] - 2]
        if cold:
            out.append((TODO, "Zu kalt: " + _names(cold)))
        bat = [b.get("name") for s in st.values() for b in s.get("battery_low") or []]
        if bat:
            out.append((TODO, "Batterie schwach: " + _names(bat, 2)))
        if not out:
            out.append((INFO, "Heizung normal, alle Fenster zu"))
        return out

    def _energy(self) -> list[tuple[int, str]] | str:
        kw = self.hd._mod(MODULE_POWER)
        if kw is None:
            return "Kraftwerk ist nicht eingerichtet"
        out: list[tuple[int, str]] = []
        fc = None
        try:
            ent = kw.control.fc_entity()
            if ent:
                today_ent = ent.replace("tomorrow", "today").replace("morgen", "heute")
                st = self.hass.states.get(today_ent) if today_ent != ent else None
                fc = _f(st.state) if st is not None else None
        except Exception:  # noqa: BLE001
            fc = None
        if fc is not None:
            out.append((INFO, f"Heute ca. {_de(fc, 1 if fc < 10 else 0)} kWh Sonnenstrom" + (" – gut für Waschen und Spülen" if fc >= 10 else "")))
        try:
            aps = kw.appliances.status() or {}
            cfg = {c.get("id"): c for c in kw.settings.get("kw_appliances") or []}
        except Exception:  # noqa: BLE001
            aps, cfg = {}, {}
        nm = lambda i: (cfg.get(i) or {}).get("name") or str(i).replace("_", " ").title()  # noqa: E731
        done = [nm(i) for i, a in aps.items() if isinstance(a, dict) and a.get("state") == "done"]
        if done:
            out.append((TODO, f"{_names(done)} fertig – ausräumen"))
        for i, a in aps.items():
            if isinstance(a, dict) and a.get("state") == "running" and (a.get("run") or {}).get("eta"):
                out.append((INFO, f"{nm(i)} fertig gegen {_hm(a['run']['eta'])}"))
        try:
            for r in (kw.control.status() or {}).get("rules") or []:
                if r.get("state") == "wait" and r.get("mode") == "start":
                    out.append((INFO, f"{r.get('name')} startet mit Sonnenstrom"))
            for f in (kw.watch.status() or {}).get("findings") or []:
                if f.get("level") == "warn":
                    out.append((TODO, str(f.get("title"))))
        except Exception:  # noqa: BLE001
            pass
        return out

    def _waste(self) -> list[tuple[int, str]] | str:
        out: list[tuple[int, str]] = []
        today = dt_util.now().date()
        for d, lvl, word in ((today, TODO, "Heute"), (today + timedelta(days=1), INFO, "Morgen")):
            types = list(dict.fromkeys(e["type"] for e in self.haus.waste() if e.get("date") == d.isoformat()))
            if types:
                out.append((lvl, f"{word} Müllabfuhr: {_names(types)}"))
        tasks = [t for t in self.hd.tasks() if t.get("left") is not None and t["left"] <= 0]
        due = [t["name"] for t in tasks if t.get("group") not in ("ent", "act", "int", "devoff", "host")]

        def grp(g: str) -> list[str]:
            return [t.get("ent_name") or t["name"] for t in tasks if t.get("group") == g]

        # Technik gesammelt, je Art eine Zeile
        for g, label in (("int", "Integration gestört"), ("host", "Home-Assistant-Rechner"), ("devoff", "Gerät offline"),
                         ("ent", "Entität nicht verfügbar"), ("act", "Aktion fehlt")):
            names = grp(g)
            if names:
                out.append((TODO, f"{label}: " + _names(names, 5)))
        if due:
            out.append((TODO, "Wartung fällig: " + _names(due)))
        return out

    def _garden(self) -> list[tuple[int, str]] | str:
        bw = self.hd._mod(MODULE_GARDEN)
        if bw is None:
            return "Beetwerk ist nicht eingerichtet"
        st = bw.status()
        if not st.get("configured"):
            return "Beetwerk ist nicht eingerichtet"
        out: list[tuple[int, str]] = []
        if st.get("error"):
            out.append((TODO, f"Mähroboter: {st['error']}"))
        nxt = dt_util.parse_datetime(str(st["next_water"])) if st.get("next_water") else None
        if nxt is not None and dt_util.as_local(nxt).date() == dt_util.now().date():
            out.append((INFO, f"Gießen um {dt_util.as_local(nxt).strftime('%H:%M')}"))
        why = [r.get("text") for r in st.get("reasons") or [] if r.get("text")]
        if why and st.get("mower"):
            out.append((INFO, "Mähen pausiert: " + _names(why, 1)))
        return out

    def _clean(self) -> list[tuple[int, str]] | str:
        pw = self.hd._mod(MODULE_CLEAN)
        if pw is None or not pw.settings.get("pw_vacuum"):
            return "Putzwerk ist nicht eingerichtet"
        st = pw.status()
        out: list[tuple[int, str]] = []
        if (st.get("garage") or {}).get("open") and str(st.get("state")) in ("docked", "charging", "idle"):
            out.append((TODO, "Garage vom Saugroboter steht offen"))
        due = [r["name"] for r in st.get("rooms") or [] if r.get("here") and not r.get("off") and r.get("st") in ("due", "over")]
        if due:
            out.append((INFO, "Saugen fällig: " + _names(due)))
        empty = [c["label"] for c in st.get("consumables") or [] if c.get("hours") is not None and c["hours"] <= 0]
        if empty:
            out.append((TODO, "Saugroboter: " + _names(empty) + " wechseln"))
        return out

    def _tech(self) -> list[tuple[int, str]] | str:
        out: list[tuple[int, str]] = []
        dw = self.hd._mod(MODULE_PRINT)
        if dw is not None and dw.settings.get("dw_printer"):
            since = (dt_util.start_of_local_day() - timedelta(hours=4)).timestamp()
            for r in [r for r in dw._persist.get("runs") or [] if r.get("t", 0) >= since][-2:]:
                out.append((TODO if r.get("ok") else INFO, f"Druck {'fertig' if r.get('ok') else 'abgebrochen'}: {r.get('task') or 'ohne Namen'}"))
        nw = self.hd._mod(MODULE_NETWORK)
        if nw is not None:
            try:
                ns = nw.nas_status() or {}
                b = ns.get("backup") or {}
                if b.get("failed"):
                    out.append((TODO, "Backup fehlgeschlagen"))
                for n in ns.get("list") or []:
                    for i in n.get("issues") or []:
                        out.append((TODO, f"{n['name']}: {i['text']}"))
            except Exception:  # noqa: BLE001
                pass
        ups = (self.hd.updates() or {}).get("items") or []
        if ups:
            out.append((INFO, f"{len(ups)} {'Update wartet' if len(ups) == 1 else 'Updates warten'}"))
        return out

    # ------------------------------------------------------------ Abend-Rückblick
    def _open(self) -> list[tuple[int, str]] | str:
        """Was am Abend noch offen ist: Fenster, Türen und Tore."""
        out: list[tuple[int, str]] = []
        ctl = self.hd._mod(MODULE_HEATING)
        if ctl is not None and ctl.rooms:
            st = ctl.status().get("rooms") or {}
            openw = [(ctl.rooms.get(r) or {}).get("name") or r for r, x in st.items() if x.get("windows_open")]
            if openw:
                out.append((TODO, "Fenster noch offen: " + _names(openw)))
        ww = self.hd._mod(MODULE_SECURITY)
        if ww is not None:
            try:
                doors = ww.entities().get("doors") or []
            except Exception:  # noqa: BLE001
                doors = []
            names = [ww._name(d) for d in doors if (x := self.hass.states.get(d)) is not None and x.state in ("on", "open", "opening")]
            if names:
                out.append((TODO, "Offen: " + _names(names)))
        return out

    async def _tomorrow(self) -> list[tuple[int, str]] | str:
        """Blick auf morgen: Müll (heute rausstellen), Termine, Wetter (Frost, Regen, Sturm)."""
        out: list[tuple[int, str]] = []
        tm = dt_util.now().date() + timedelta(days=1)
        types = list(dict.fromkeys(e["type"] for e in self.haus.waste() if e.get("date") == tm.isoformat()))
        if types:
            out.append((TODO, f"Morgen Müllabfuhr: {_names(types)} – heute Abend rausstellen"))
        cal = await self._cal(day_offset=1)
        if isinstance(cal, list):
            out += cal
        day = next((d for d in getattr(self.haus, "daily", []) or [] if d.get("date") == tm.isoformat()), None)
        if day is not None:
            lo, hi, wind = _f(day.get("lo")), _f(day.get("hi")), _f(day.get("wind"))
            cond = str(day.get("cond"))
            bits, lvl = [COND.get(cond, "")], INFO
            if lo is not None and hi is not None:
                bits.append(f"{_de(lo)} bis {_de(hi)} °C")
            if lo is not None and lo <= 0:
                bits.append(f"Frost bis {_de(lo)} °C – Auto abdecken, Glätte")
                lvl = TODO
            if wind is not None and wind >= 60:
                bits.append(f"Sturmböen bis {_de(wind)} km/h – Gartenmöbel sichern")
                lvl = TODO
            if cond in ("pouring", "hail", "lightning", "lightning-rainy"):
                lvl = TODO
            out.append((lvl, "Wetter morgen: " + ", ".join(b for b in bits if b)))
        return out

    async def _e_energy(self) -> list[tuple[int, str]] | str:
        """Strom heute aus dem Energie-Dashboard: Solar, Netzbezug, Einspeisung, Kosten (Preis aus Kraftwerk)."""
        try:
            from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
            prefs = (await async_get_manager(self.hass)).data or {}
        except Exception:  # noqa: BLE001
            return "kein Energie-Dashboard"
        src = prefs.get("energy_sources") or []
        solar = [x["stat_energy_from"] for x in src if x.get("type") == "solar" and x.get("stat_energy_from")]
        gin = [f["stat_energy_from"] for x in src if x.get("type") == "grid" for f in x.get("flow_from") or [] if f.get("stat_energy_from")]
        gout = [f["stat_energy_to"] for x in src if x.get("type") == "grid" for f in x.get("flow_to") or [] if f.get("stat_energy_to")]
        if not (solar or gin):
            return "kein Energie-Dashboard"
        start = dt_util.start_of_local_day()
        stats = await geraet.async_stats(self.hass, solar + gin + gout, start, dt_util.now(), "hour", {"change"})
        tot = lambda g: sum((r.get("change") or 0) for sid in g for r in stats.get(sid) or [])  # noqa: E731
        sol, imp, exp = tot(solar), tot(gin), tot(gout)
        bits = []
        if solar:
            bits.append(f"{_de(sol, 1)} kWh Sonne")
        bits.append(f"{_de(imp, 1)} kWh aus dem Netz")
        if gout and exp >= 0.1:
            bits.append(f"{_de(exp, 1)} kWh eingespeist")
        kw = self.hd._mod(MODULE_POWER)
        try:
            price = kw.watch._price(prefs) if kw is not None else None
        except Exception:  # noqa: BLE001
            price = None
        if price:
            bits.append(f"ca. {_de(imp * price, 2)} € Netzstrom")
        out = [(INFO, ", ".join(bits))]
        if sol + imp > 0 and solar:
            used = max(0.0, sol - exp)
            share = used / max(0.01, used + imp) * 100
            out[0] = (INFO, out[0][1] + f" – {share:.0f} % selbst erzeugt")
        return out

    def _e_heat(self) -> list[tuple[int, str]] | str:
        ctl = self.hd._mod(MODULE_HEATING)
        if ctl is None or not ctl.rooms:
            return "Heizwerk ohne Räume"
        rep = ctl.report(1)
        heat = sum(r.get("heat_min", 0) for rows in rep.values() for r in rows) / 60
        opens = sum(r.get("openings", 0) for rows in rep.values() for r in rows)
        long_open = [(ctl.rooms.get(rid) or {}).get("name") or rid for rid, rows in rep.items() for r in rows if (r.get("pause_min") or 0) >= 60]
        out = [(INFO, f"{_de(heat, 1)} Std. geheizt (alle Räume), {opens}× Fenster geöffnet")]
        if long_open:
            out.append((INFO, "Heizung lange pausiert (Fenster offen): " + _names(long_open)))
        return out

    def _done(self) -> list[tuple[int, str]] | str:
        """Was die Module heute erledigt haben: gesaugt, gemäht, gedruckt, Geräte fertig."""
        out: list[tuple[int, str]] = []
        t0 = dt_util.start_of_local_day().timestamp()
        pw = self.hd._mod(MODULE_CLEAN)
        if pw is not None and pw.settings.get("pw_vacuum"):
            runs = [r for r in pw._persist.get("runs") or [] if r.get("t", 0) >= t0]
            if runs:
                names = {r["key"]: r["name"] for r in pw.rooms()} if hasattr(pw, "rooms") else {}
                rooms = list(dict.fromkeys(names.get(k, k) for r in runs for k in r.get("rooms") or []))
                err = sum(1 for r in runs if r.get("err"))
                out.append((TODO if err else INFO, f"Gesaugt: {_names(rooms, 4) if rooms else f'{len(runs)}×'}" + (f" ({err}× mit Fehler)" if err else "")))
        bw = self.hd._mod(MODULE_GARDEN)
        if bw is not None and bw.mower():
            try:
                d = next((x for x in bw.stats()["days"] if x["day"] == dt_util.now().date().isoformat()), None)
            except Exception:  # noqa: BLE001
                d = None
            if d and (d.get("hours") or 0) >= 0.1:
                out.append((INFO, f"Gemäht: {_de(d['hours'], 1)} Std." + (f", {d['errors']} Fehler" if d.get("errors") else "")))
        dw = self.hd._mod(MODULE_PRINT)
        if dw is not None and dw.settings.get("dw_printer"):
            runs = [r for r in dw._persist.get("runs") or [] if r.get("t", 0) >= t0]
            if runs:
                out.append((INFO, "Gedruckt: " + _names([r.get("task") or "ohne Namen" for r in runs], 3)))
        kw = self.hd._mod(MODULE_POWER)
        if kw is not None:
            try:
                aps = kw.appliances.status() or {}
                cfg = {c.get("id"): c for c in kw.settings.get("kw_appliances") or []}
                done = [(cfg.get(i) or {}).get("name") or i for i, a in aps.items() if isinstance(a, dict) and a.get("state") == "done"]
                if done:
                    out.append((TODO, f"{_names(done)} fertig – noch ausräumen"))
            except Exception:  # noqa: BLE001
                pass
        return out

    # ------------------------------------------------------------ Zusammenbauen
    async def async_build(self, blocks: list[str] | None = None, eve: bool = False) -> dict[str, Any]:
        """Briefing für heute (bzw. Abend-Rückblick): Titel, Zeilen (sortiert, gekürzt), weggelassene Bausteine mit Grund, Text."""
        keys, defs = (EVE_KEYS, EVE_BLOCKS) if eve else (BLOCK_KEYS, BLOCKS)
        want = [b for b in (blocks if blocks is not None else self.hd.settings.get("hd_eve_blocks" if eve else "hd_brief_blocks") or keys) if b in keys]
        fns: dict[str, Callable] = {"warn": self._warn, "weather": self._weather, "cal": self._cal, "heat": self._heat, "energy": self._energy,
                                    "waste": self._waste, "garden": self._garden, "clean": self._clean, "tech": self._tech,
                                    "open": self._open, "tomorrow": self._tomorrow, "e_energy": self._e_energy, "e_heat": self._e_heat, "done": self._done}
        lines: list[dict[str, Any]] = []
        skipped: dict[str, str] = {}
        for b in want:
            try:
                res = fns[b]()
                if asyncio.iscoroutine(res):
                    res = await res
            except Exception as err:  # noqa: BLE001 - ein Baustein darf das Briefing nie verhindern
                _LOGGER.debug("Briefing-Baustein %s: %s", b, err, exc_info=True)
                skipped[b] = "gerade nicht lesbar"
                continue
            if isinstance(res, str):
                skipped[b] = res
                continue
            if not res:
                skipped[b] = "heute nichts"
                continue
            for prio, text in res:
                lines.append({"b": b, "icon": ICON[b], "prio": prio, "text": text})
        lines.sort(key=lambda x: (x["prio"], keys.index(x["b"])))
        mx = MAX_LINES + (2 if eve else 0)
        shown, more = lines[:mx], max(0, len(lines) - mx)
        text = "\n".join(f"{x['icon']} {x['text']}" for x in shown) or ("Ein ruhiger Tag – nichts offen, morgen nichts Besonderes." if eve else "Alles ruhig im Haus – nichts Besonderes heute.")
        if more:
            text += f"\n+{more} weitere in Hauswerk"
        today = dt_util.now().date()
        return {"title": eve_title(today) if eve else title_for(today), "eve": eve, "lines": shown, "more": more, "all": lines, "skipped": skipped,
                "quiet": only_info(lines), "text": text, "blocks": [{"k": k, "icon": i, "name": n, "on": k in want, "skip": skipped.get(k)} for k, i, n in defs]}

    def due_now(self, now: datetime) -> bool:
        """Jetzt dran? Uhrzeit (am Wochenende ggf. eigene) erreicht und heute noch nicht gesendet."""
        p = self.hd.settings
        if not p.get("hd_brief"):
            return False
        t = p.get("hd_brief_time_we") if now.weekday() >= 5 and p.get("hd_brief_time_we") else p.get("hd_brief_time")
        return due_at(now, t, "06:30", self.hd._persist.get("brief_sent"))  # bis 3 Std. später nachholen (z. B. nach einem Neustart)

    def eve_due(self, now: datetime) -> bool:
        """Abend-Rückblick dran? Eigene Uhrzeit, höchstens 2 Std. nachholen."""
        p = self.hd.settings
        if not p.get("hd_eve"):
            return False
        return due_at(now, p.get("hd_eve_time"), "21:00", self.hd._persist.get("eve_sent"), late_min=120)
