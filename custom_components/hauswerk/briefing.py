"""Morgen-Briefing: eine Nachricht am Morgen mit dem, was heute im Haus wichtig ist – aus allen Modulen.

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
ICON = {b[0]: b[1] for b in BLOCKS}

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

    async def _cal(self) -> list[tuple[int, str]] | str:
        p = self.haus.settings
        cals = list(dict.fromkeys([c for c in [p.get("main_calendar"), *(p.get("calendars") or [])] if c]))
        if not cals:
            return "kein Termin-Kalender gewählt"
        start = dt_util.start_of_local_day()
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
            out.append((TODO, "Heute Geburtstag: " + _names(bdays, 4)))
        if days:
            out.append((INFO, "Heute: " + _names(days, 3)))
        if evs:
            evs.sort(key=lambda x: (x[0] != "", x[0]))  # ganztägig zuerst, dann nach Uhrzeit
            out.append((INFO, "Termine: " + _names([x[1] for x in evs], 4)))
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

    # ------------------------------------------------------------ Zusammenbauen
    async def async_build(self, blocks: list[str] | None = None) -> dict[str, Any]:
        """Briefing für heute: Titel, Zeilen (sortiert, gekürzt), weggelassene Bausteine mit Grund, fertiger Text."""
        want = [b for b in (blocks if blocks is not None else self.hd.settings.get("hd_brief_blocks") or BLOCK_KEYS) if b in BLOCK_KEYS]
        fns: dict[str, Callable] = {"warn": self._warn, "weather": self._weather, "cal": self._cal, "heat": self._heat, "energy": self._energy,
                                    "waste": self._waste, "garden": self._garden, "clean": self._clean, "tech": self._tech}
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
        lines.sort(key=lambda x: (x["prio"], BLOCK_KEYS.index(x["b"])))
        shown, more = lines[:MAX_LINES], max(0, len(lines) - MAX_LINES)
        text = "\n".join(f"{x['icon']} {x['text']}" for x in shown) or "Alles ruhig im Haus – nichts Besonderes heute."
        if more:
            text += f"\n+{more} weitere in Hauswerk"
        return {"title": title_for(dt_util.now().date()), "lines": shown, "more": more, "all": lines, "skipped": skipped,
                "text": text, "blocks": [{"k": k, "icon": i, "name": n, "on": k in want, "skip": skipped.get(k)} for k, i, n in BLOCKS]}

    def due_now(self, now: datetime) -> bool:
        """Jetzt dran? Uhrzeit (am Wochenende ggf. eigene) erreicht und heute noch nicht gesendet."""
        p = self.hd.settings
        if not p.get("hd_brief"):
            return False
        if self.hd._persist.get("brief_sent") == now.date().isoformat():
            return False
        t = p.get("hd_brief_time_we") if now.weekday() >= 5 and p.get("hd_brief_time_we") else p.get("hd_brief_time") or "06:30"
        try:
            h, m = (int(x) for x in str(t).split(":")[:2])
        except ValueError:
            h, m = 6, 30
        mins = now.hour * 60 + now.minute
        return h * 60 + m <= mins < h * 60 + m + 180  # bis 3 Std. später nachholen (z. B. nach einem Neustart), danach nicht mehr
