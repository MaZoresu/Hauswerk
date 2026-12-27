"""Thermen-Wächter (Heizwerk): Störungen aus den Werten der Therme und der Fühler an der Fußbodenheizung ableiten.

Geprüft wird jede Minute (Live-Werte) und einmal am Tag (Verläufe aus den Statistiken):
  1. Wasserdruck zu niedrig / zu hoch, langsam fallend (Leck, Ausdehnungsgefäß)
  2. Therme meldet einen Fehlercode bzw. ist offline
  3. Warmwasser wird nicht warm (bleibt lange kalt) bzw. erreicht den Sollwert nie
  4. Fußbodenheizung: Spreizung zu klein/zu groß, Vorlauf zu heiß (Estrich), Vorlauf bleibt kalt trotz Heizen
  5. Takten (Brenner startet sehr oft)
  6. Heizkurve passt nicht (Vorschlag der Heizkurven-Begleitung)
  7. Gasverbrauch je Heizgradtag deutlich höher als in der Vorwoche
  8. Fehler der Fußbodenheizungs-Aktoren (Ventil klemmt, Stellbereich, Fehlerposition, Feuchtigkeitsalarm)

Die reine Logik (ohne Home Assistant) steht in den Funktionen oben und ist getestet; ThermeWatch hält den Zustand.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

_LOGGER = logging.getLogger(__name__)

BAD = ("unavailable", "unknown", "none", "")

# Voreinstellungen (Heizwerk-Einstellungen boiler_watch_*)
DEFAULTS = {
    "boiler_watch": True,
    "boiler_p_low": 1.2,       # bar – Warnung
    "boiler_p_crit": 1.0,      # bar – dringend
    "boiler_p_high": 2.5,      # bar – zu hoch
    "boiler_fbh_max": 55.0,    # °C – Vorlauf Fußbodenheizung höchstens (Estrich)
    "boiler_cycles": 6,        # Brennerstarts je Stunde, ab denen „Takten“ gemeldet wird
    "boiler_flow_dev": 4.0,    # K – Vorlauf weicht bei gleichem Wetter so weit vom Üblichen ab
}

ACTOR_RX = re.compile(r"ventil_in_fehlerposition|ventilstellbereich_zu_(klein|gross|groß)|ventil_schwergangig|ventil_klemmt|feuchtigkeitsalarm")
ACTOR_TEXT = (
    (re.compile(r"ventil_in_fehlerposition"), "Ventil in Fehlerposition"),
    (re.compile(r"ventilstellbereich_zu_klein"), "Ventilstellbereich zu klein"),
    (re.compile(r"ventilstellbereich_zu_(gross|groß)"), "Ventilstellbereich zu groß"),
    (re.compile(r"ventil_schwergangig|ventil_klemmt"), "Ventil schwergängig bzw. klemmt"),
    (re.compile(r"feuchtigkeitsalarm"), "Feuchtigkeitsalarm"),
)


def num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def pressure_level(p: float | None, low: float, crit: float, high: float) -> str | None:
    """None | "crit" | "low" | "high"."""
    if p is None or p <= 0.05:  # 0 bar meldet die Cloud oft kurz beim Neustart
        return None
    if p < crit:
        return "crit"
    if p < low:
        return "low"
    if p > high:
        return "high"
    return None


def pressure_trend(daily_means: list[float]) -> float | None:
    """Abfall in bar: Mittel der ältesten 3 Tage minus Mittel der letzten 3 Tage (mindestens 8 Tage Verlauf)."""
    vals = [v for v in daily_means if v is not None]
    if len(vals) < 8:
        return None
    return round(sum(vals[:3]) / 3 - sum(vals[-3:]) / 3, 2)


def flow_cap(maxes: list[float | None], min_days: int = 7) -> float | None:
    """Wird das Vorlauf-Soll gedeckelt? Ja, wenn der Tageshöchstwert an mindestens `min_days` Tagen auf ±0,3 K gleich ist
    (und das der höchste Wert überhaupt ist) – z. B. jeden Tag genau 50 °C. Liefert die Grenze, sonst None."""
    v = [float(m) for m in maxes if m is not None and float(m) >= 25]
    if len(v) < min_days:
        return None
    top = max(v)
    at = [m for m in v if top - m <= 0.3]
    return round(top, 1) if len(at) >= min_days else None


def dhw_short(daily_max: list[float], setpoint: float | None) -> float | None:
    """Erreicht der Speicher seinen Sollwert in 7 Tagen nie? → höchster Wert (sonst None)."""
    vals = [v for v in daily_max if v is not None]
    if setpoint is None or len(vals) < 5:
        return None
    top = max(vals)
    return top if top < setpoint - 1.5 else None


def spread_issue(flow: float | None, ret: float | None) -> str | None:
    """Fußbodenheizung beim Heizen: „low“ (< 2 K) bzw. „high“ (> 15 K) – nur bei warmem Vorlauf."""
    if flow is None or ret is None or flow < 28:
        return None
    d = flow - ret
    if d < 2:
        return "low"
    if d > 15:
        return "high"
    return None


def cycles_per_hour(starts: list[float], now: float) -> int:
    return sum(1 for t in starts if now - t <= 3600)


def degree_days(daily_out: list[float | None], base: float = 20.0) -> list[float | None]:
    return [None if t is None else max(0.0, base - t) for t in daily_out]


def gas_anomaly(kwh: list[float | None], hgt: list[float | None]) -> dict | None:
    """Verbrauch je Heizgradtag: letzte 7 Tage gegen die 7 davor (je mind. 5 Tage mit HGT ≥ 5). +30 % → Auffälligkeit."""
    if len(kwh) < 14 or len(hgt) < 14:
        return None
    def ratio(a, b):
        pairs = [(k, h) for k, h in zip(a, b) if k is not None and h is not None and h >= 5]
        if len(pairs) < 5:
            return None
        return sum(k for k, _ in pairs) / sum(h for _, h in pairs)
    prev, cur = ratio(kwh[-14:-7], hgt[-14:-7]), ratio(kwh[-7:], hgt[-7:])
    if not prev or not cur:
        return None
    up = cur / prev - 1
    return {"prev": round(prev, 2), "cur": round(cur, 2), "up": round(up * 100)} if up >= 0.3 else None


def flow_trend(flow: list[float | None], out: list[float | None], recent: int = 7, min_prev: int = 10) -> dict | None:
    """Entwicklung des Vorlaufs: Tagesmittel Vorlauf gegen Tagesmittel außen. Aus den älteren Tagen eine Gerade
    (Vorlauf = a + b · außen), damit verglichen die letzten `recent` Tage. Ergebnis: Abweichung in K und der Vorlauf
    bei 0 °C außen damals/jetzt. Zu wenig Tage: None."""
    pts = [(o, f) for f, o in zip(flow, out) if f is not None and o is not None and f > 15]
    if len(pts) < min_prev + 3:
        return None
    old, new = pts[:-recent], pts[-recent:]
    if len(old) < min_prev or len(new) < 3:
        return None
    mo = sum(o for o, _ in old) / len(old)
    mf = sum(f for _, f in old) / len(old)
    var = sum((o - mo) ** 2 for o, _ in old)
    b = sum((o - mo) * (f - mf) for o, f in old) / var if var >= len(old) else 0.0  # Streuung außen < 1 K: nur Mittelwert
    b = max(-3.0, min(0.0, b))  # Vorlauf steigt, wenn es kälter wird – nie umgekehrt
    a = mf - b * mo
    dev = sum(f - (a + b * o) for o, f in new) / len(new)
    nmo = sum(o for o, _ in new) / len(new)
    return {"dev": round(dev, 1), "at0_old": round(a, 1), "at0_new": round(a + dev, 1), "slope": round(b, 2),
            "out_new": round(nmo, 1), "flow_new": round(sum(f for _, f in new) / len(new), 1), "days": len(pts)}


def de(v: float, n: int = 1) -> str:
    return f"{v:.{n}f}".replace(".", ",")


def actor_text(eid: str) -> str:
    for rx, txt in ACTOR_TEXT:
        if rx.search(eid):
            return txt
    return "Störung"


class ThermeWatch:
    """Zustand des Wächters: seit wann ein Anlass besteht, Brennerstarts, Tageswerte; meldet über Hauswerk (Glocke + Handy)."""

    def __init__(self, ctl) -> None:
        self.ctl = ctl
        self.since: dict[str, float] = {}
        self.starts: list[float] = []
        self._burner_last: str | None = None
        self.daily: dict[str, Any] = {}     # Ergebnis der Tagesprüfung
        self.daily_at: float = 0.0
        self.flow_info: dict | None = None  # Entwicklung des Vorlaufs (Tagesprüfung)
        self.flow_cap: float | None = None  # Vorlauf-Soll wird nie höher (Grenze in Therme bzw. Regler), aus der Statistik
        self.active: dict[str, dict] = {}   # Anlass → {lvl, title, text} (für die Anzeige)

    # ------------------------------------------------------------ Hilfen
    @property
    def hass(self):
        return self.ctl.hass

    @property
    def haus(self):
        return self.ctl.haus

    def _s(self, key: str) -> Any:
        v = self.ctl.settings.get(key)
        return DEFAULTS.get(key) if v is None else v

    def _st(self, eid: str | None):
        return self.hass.states.get(eid) if eid else None

    def _val(self, eid: str | None) -> float | None:
        st = self._st(eid)
        return num(st.state) if st is not None and st.state not in BAD else None

    def _held(self, key: str, cond: bool, now: float, minutes: float) -> bool:
        """Besteht der Anlass schon so lange? (sonst Startzeit merken bzw. vergessen)"""
        if not cond:
            self.since.pop(key, None)
            return False
        self.since.setdefault(key, now)
        return now - self.since[key] >= minutes * 60

    def _raise(self, key: str, kind: str, title: str, text: str, lvl: str = "warn") -> None:
        first = key not in self.active
        self.active[key] = {"lvl": lvl, "title": title, "text": text}
        self.haus.notify(f"boiler:{key}", kind, title, text)
        if first:
            self.ctl.log.add("boiler", title, text)

    def _drop(self, key: str) -> None:
        if self.active.pop(key, None) is not None:
            self.haus.clear(f"boiler:{key}")

    # ------------------------------------------------------------ jede Minute
    def check(self, now: float) -> None:
        if not self._s("boiler_watch"):
            for k in list(self.active):
                self._drop(k)
            return
        ent = self.ctl.boiler()["entities"]
        self._pressure(ent)
        self._trouble(ent, now)
        self._dhw_cold(ent, now)
        self._fbh(ent, now)
        self._cycles(ent, now)
        self._actors()
        # Tagesprüfungen: Ergebnis aus async_daily
        for key in ("p_trend", "dhw_short", "gas", "curve", "flow_trend"):
            info = self.daily.get(key)
            if info:
                self._raise(key, "boiler", info["title"], info["text"])
            else:
                self._drop(key)

    def _pressure(self, ent: dict) -> None:
        p = self._val(ent.get("pressure"))
        lvl = pressure_level(p, float(self._s("boiler_p_low")), float(self._s("boiler_p_crit")), float(self._s("boiler_p_high")))
        if lvl == "crit":
            self._raise("pressure", "boiler_alarm", "Heizung: Wasserdruck sehr niedrig",
                        f"Nur noch {de(p)} bar – Wasser nachfüllen, sonst schaltet die Therme ab (Leck prüfen).", "err")
        elif lvl == "low":
            self._raise("pressure", "boiler", "Heizung: Wasserdruck niedrig",
                        f"{de(p)} bar (Warnung unter {de(float(self._s('boiler_p_low')))} bar) – bald Wasser nachfüllen.")
        elif lvl == "high":
            self._raise("pressure", "boiler", "Heizung: Wasserdruck hoch",
                        f"{de(p)} bar – Ausdehnungsgefäß prüfen lassen (Vordruck).")
        else:
            self._drop("pressure")

    def _trouble(self, ent: dict, now: float) -> None:
        st = self._st(ent.get("trouble"))
        if st is not None and st.state == "on":
            codes = st.attributes.get("diagnostic_trouble_codes") or []
            txt = ", ".join(str(c.get("code") or c.get("description") or c) if isinstance(c, dict) else str(c) for c in codes) if codes else "ohne Code"
            self._raise("trouble", "boiler_alarm", "Therme meldet eine Störung", f"Fehler: {txt} – Anzeige an der Therme bzw. in der myVAILLANT-App prüfen.", "err")
        else:
            self._drop("trouble")
        online = self._online_entity()
        ost = self._st(online)
        off = ost is not None and ost.state in ("off", "unavailable")
        if self._held("offline", off, now, 30):
            self._raise("offline", "boiler", "Therme nicht erreichbar", "Seit über 30 Minuten keine Verbindung zur Therme (Internet bzw. Cloud) – Werte und Störungen fehlen.")
        elif not off:
            self._drop("offline")

    def _online_entity(self) -> str | None:
        own = self.ctl.settings.get("boiler_online")
        if own:
            return own
        trouble = self.ctl.boiler()["entities"].get("trouble") or ""
        base = trouble.rsplit("_trouble_codes", 1)[0] if trouble.endswith("_trouble_codes") else None
        return f"{base}_online_status" if base else None

    def _flow_dhw(self) -> bool:
        """Warmwasser im Durchlauf (Kombitherme ohne Speicher): der Fühler ist zwischen dem Zapfen kalt – das ist kein Fehler."""
        legio = getattr(self.ctl, "legio", None)
        return bool(legio is not None and legio.is_flow())

    def _dhw_cold(self, ent: dict, now: float) -> None:
        t, s = self._val(ent.get("dhw_temp")), self._val(ent.get("dhw_set"))
        legio = getattr(self.ctl, "legio", None)
        if legio is not None:
            legio.note_temp(t, now)
        cold = t is not None and s is not None and s >= 35 and t < s - 15 and not self._flow_dhw()
        if self._held("dhw_cold", cold, now, 120):
            self._raise("dhw_cold", "boiler", "Warmwasser wird nicht warm",
                        f"Speicher seit über 2 Std. nur {t:.0f} °C (Soll {s:.0f} °C) – Therme, Speicherladung bzw. Fühler prüfen.")
        elif not cold:
            self._drop("dhw_cold")

    def _heating(self, ent: dict) -> bool:
        for k in ("state", "burner"):
            st = self._st(ent.get(k))
            if st is not None and str(st.state).upper() == "HEATING":
                return True
        return False

    def _fbh(self, ent: dict, now: float) -> None:
        flow, ret = self._val(ent.get("fbh_flow")), self._val(ent.get("fbh_return"))
        heating = self._heating(ent)
        mx = float(self._s("boiler_fbh_max"))
        if flow is not None and flow > mx:
            self._raise("fbh_hot", "boiler_alarm", "Fußbodenheizung: Vorlauf zu heiß",
                        f"Vorlauf {flow:.0f} °C (höchstens {mx:.0f} °C) – Mischer bzw. Thermostat am Verteiler prüfen, der Estrich kann Schaden nehmen.", "err")
        else:
            self._drop("fbh_hot")
        issue = spread_issue(flow, ret) if heating else None
        if self._held("fbh_spread_low", issue == "low", now, 60):
            self._raise("fbh_spread", "boiler", "Fußbodenheizung: Spreizung sehr klein",
                        f"Vorlauf {flow:.0f} °C, Rücklauf {ret:.0f} °C – kaum Wärme abgegeben: Pumpe zu stark bzw. hydraulischer Abgleich prüfen.")
        elif self._held("fbh_spread_high", issue == "high", now, 60):
            self._raise("fbh_spread", "boiler", "Fußbodenheizung: Spreizung sehr groß",
                        f"Vorlauf {flow:.0f} °C, Rücklauf {ret:.0f} °C – zu wenig Durchfluss: Luft im Kreis, Pumpe bzw. Stellantriebe prüfen.")
        elif issue is None:
            self._drop("fbh_spread")
        # Vorlauf erreicht das Soll der Therme nicht (Heizkreis-Fühler gegen Vorlauf-Soll)
        cf, cs = self._val(ent.get("circuit_flow")), self._val(ent.get("flow_set"))
        low = heating and cf is not None and cs is not None and cs >= 30 and cf < cs - 10
        if self._held("flow_low", low, now, 60):
            self._raise("flow_low", "boiler", "Vorlauf erreicht das Soll nicht",
                        f"Seit über 1 Std. {cf:.0f} °C statt {cs:.0f} °C – Therme schafft die Leistung nicht, Pumpe, Mischer bzw. Fühler prüfen.")
        elif not low:
            self._drop("flow_low")
        probe = ent.get("fbh_flow") or ent.get("circuit_flow")
        pf = self._val(probe)
        cold = heating and pf is not None and pf < 25
        if self._held("flow_cold", cold, now, 60):
            self._raise("flow_cold", "boiler", "Heizung heizt, Vorlauf bleibt kalt",
                        f"Die Therme meldet seit über 1 Std. „heizt“, der Vorlauf hat nur {pf:.0f} °C – Brenner, Pumpe bzw. Mischer prüfen.")
        elif not cold:
            self._drop("flow_cold")

    def _cycles(self, ent: dict, now: float) -> None:
        st = self._st(ent.get("burner"))
        cur = str(st.state).upper() if st is not None else None
        if cur and cur != self._burner_last:
            if cur == "HEATING" and self._burner_last is not None:
                self.starts.append(now)
            self._burner_last = cur
        self.starts = [t for t in self.starts if now - t <= 7200]
        n = cycles_per_hour(self.starts, now)
        lim = int(self._s("boiler_cycles"))
        if n > lim:
            self._raise("cycles", "boiler", "Therme taktet", f"{n} Brennerstarts in der letzten Stunde (über {lim}) – kostet Wirkungsgrad und Verschleiß: "
                        "Mindest-Vorlauf, Heizkurve bzw. Brennerleistung (Teillast) prüfen lassen.")
        elif n <= lim // 2:
            self._drop("cycles")

    def _actors(self) -> None:
        ids = getattr(self.hass.states, "async_entity_ids", None)
        bad = []
        for e in sorted(ids("binary_sensor") if ids else []):
            if ACTOR_RX.search(e):
                st = self._st(e)
                if st is not None and st.state == "on":
                    bad.append((e, st))
        if not bad:
            self._drop("actors")
            return
        lines = [f"{getattr(st, 'name', None) or st.attributes.get('friendly_name') or e}: {actor_text(e)}" for e, st in bad]
        moist = any("feuchtigkeitsalarm" in e for e, _ in bad)
        self._raise("actors", "boiler_alarm" if moist else "boiler",
                    "Fußbodenheizung: Feuchtigkeitsalarm" if moist else f"Fußbodenheizung: {len(bad)} Ventil{'e' if len(bad) > 1 else ''} gestört",
                    "; ".join(lines[:6]) + (" …" if len(lines) > 6 else "") + " – Stellantriebe neu einlernen bzw. prüfen.", "err" if moist else "warn")

    # ------------------------------------------------------------ einmal am Tag
    async def async_daily(self, now: float) -> None:
        if now - self.daily_at < 6 * 3600 or not self._s("boiler_watch"):
            return
        self.daily_at = now
        from homeassistant.util import dt as dt_util  # noqa: PLC0415

        from . import geraet  # noqa: PLC0415
        ent = self.ctl.boiler()["entities"]
        out_id = ent.get("outside") or self.haus.settings.get("outside_sensor")
        start = dt_util.start_of_local_day() - timedelta(days=15)
        end = dt_util.start_of_local_day()
        res: dict[str, Any] = {}
        try:
            stats = await geraet.async_stats(self.hass, [ent.get("pressure"), ent.get("dhw_temp"), out_id], start, end, "day", {"mean", "min", "max"})
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Thermen-Statistik nicht lesbar: %s", err)
            stats = {}
        pm = [r.get("mean") for r in stats.get(ent.get("pressure")) or []]
        drop = pressure_trend(pm[-10:])
        if drop is not None and drop >= 0.2:
            res["p_trend"] = {"title": "Heizung: Wasserdruck fällt langsam",
                              "text": f"In 10 Tagen um {de(drop)} bar gesunken – kleines Leck bzw. Ausdehnungsgefäß prüfen."}
        dm = [r.get("max") for r in stats.get(ent.get("dhw_temp")) or []][-7:]
        # Legionellenschutz: ohne gemerkten Wert den letzten Tag mit ≥ 60 °C aus der Statistik nehmen
        legio = getattr(self.ctl, "legio", None)
        if legio is not None:
            rows = [r for r in stats.get(ent.get("dhw_temp")) or [] if geraet.row_time(r)]
            legio.seed_from_stats([(str(geraet.row_time(r).date()), r.get("max")) for r in rows], [(str(geraet.row_time(r).date()), r.get("min")) for r in rows])
        short = None if self._flow_dhw() else dhw_short(dm, self._val(ent.get("dhw_set")))
        if short is not None:
            res["dhw_short"] = {"title": "Warmwasser erreicht den Sollwert nicht",
                                "text": f"In 7 Tagen höchstens {short:.0f} °C (Soll {self._val(ent.get('dhw_set')):.0f} °C) – für den Legionellenschutz "
                                        "Speicherladung, Fühler bzw. Sollwert prüfen."}
        # Gas je Heizgradtag
        gas = [g for g in (ent.get("gas_heat"),) if g]
        if gas and out_id:
            try:
                gst = await geraet.async_stats(self.hass, gas, start, end, "day", {"change", "max"})
            except Exception:  # noqa: BLE001
                gst = {}
            rows = gst.get(gas[0]) or []
            kwh = [((r.get("change") if r.get("change") is not None else r.get("max")) or 0) / 1000 for r in rows]
            outs = [r.get("mean") for r in stats.get(out_id) or []]
            n = min(len(kwh), len(outs))
            an = gas_anomaly(kwh[-n:], degree_days(outs[-n:])) if n >= 14 else None
            if an:
                res["gas"] = {"title": "Heizung braucht mehr Gas",
                              "text": f"Je Heizgradtag {an['up']} % mehr als in der Vorwoche ({de(an['cur'])} statt {de(an['prev'])} kWh) – "
                                      "Fenster, Heizkurve, Warmwasser bzw. Therme prüfen."}
        # Grenze des Vorlauf-Solls: Tageshöchstwert an vielen Tagen gleich (z. B. immer genau 50 °C)
        sid = ent.get("flow_set")
        if sid:
            try:
                sst = await geraet.async_stats(self.hass, [sid], end - timedelta(days=14), end, "day", {"max"})
            except Exception:  # noqa: BLE001
                sst = {}
            self.flow_cap = flow_cap([r.get("max") for r in sst.get(sid) or []])
        # Entwicklung des Vorlaufs bei gleichem Wetter (28 Tage)
        fid = ent.get("circuit_flow") or ent.get("fbh_flow")
        self.flow_info = None
        if fid and out_id:
            try:
                fst = await geraet.async_stats(self.hass, [fid, out_id], end - timedelta(days=28), end, "day", {"mean"})
            except Exception:  # noqa: BLE001
                fst = {}
            byday = lambda rows: {str(geraet.row_time(r).date()): r.get("mean") for r in rows or [] if geraet.row_time(r)}  # noqa: E731
            fd, od = byday(fst.get(fid)), byday(fst.get(out_id))
            days = sorted(set(fd) & set(od))
            tr = flow_trend([fd[d] for d in days], [od[d] for d in days])
            if tr:
                self.flow_info = tr
                lim = float(self._s("boiler_flow_dev"))
                if tr["dev"] >= lim:
                    res["flow_trend"] = {"title": "Vorlauf steigt bei gleichem Wetter",
                                         "text": f"Die letzten 7 Tage {de(tr['dev'])} K wärmer als sonst bei dieser Außentemperatur "
                                                 f"(bei 0 °C außen {de(tr['at0_new'], 0)} statt {de(tr['at0_old'], 0)} °C) – Heizkurve angehoben, "
                                                 "Räume fordern mehr Wärme, Luft im System bzw. Wärmetauscher verschmutzt?"}
                elif tr["dev"] <= -lim:
                    res["flow_trend"] = {"title": "Vorlauf sinkt bei gleichem Wetter",
                                         "text": f"Die letzten 7 Tage {de(-tr['dev'])} K kühler als sonst (bei 0 °C außen {de(tr['at0_new'], 0)} "
                                                 f"statt {de(tr['at0_old'], 0)} °C) – gewollt? Sonst Mischer, Fühler bzw. Heizkurve prüfen."}
        # Heizkurve
        try:
            sug = (self.ctl.curve_info(with_suggestion=True) or {}).get("suggestion") or {}
        except Exception:  # noqa: BLE001
            sug = {}
        if sug.get("action") in ("up", "down") and sug.get("value") is not None:
            res["curve"] = {"title": f"Heizkurve {'zu niedrig' if sug['action'] == 'up' else 'zu hoch'}",
                            "text": f"Vorschlag: Steilheit {sug['value']} – {sug.get('why') or sug.get('text') or 'siehe Heizwerk › Therme'}."}
        self.daily = res

    def status(self) -> list[dict]:
        order = {"err": 0, "warn": 1}
        return sorted(({"key": k, **v} for k, v in self.active.items()), key=lambda x: order.get(x["lvl"], 2))


# ------------------------------------------------------------ Verlauf einzelner Werte (Pop-up an der Thermengrafik)
# Wert → (Bezeichnung, Einheit, Sensor-Schlüssel in boiler()["entities"], Soll-Schlüssel)
STAT_KEYS: dict[str, tuple[str, str, str | None, str | None]] = {
    "flow": ("Vorlauf · Heizkreis", "°C", "circuit_flow", "flow_set"),
    "return": ("Rücklauf · Heizkreis", "°C", "circuit_return", None),
    "fbh_flow": ("Vorlauf · Fußbodenheizung", "°C", "fbh_flow", None),
    "fbh_return": ("Rücklauf · Fußbodenheizung", "°C", "fbh_return", None),
    "fbh_spread": ("Spreizung · Fußbodenheizung", "K", None, None),
    "pressure": ("Wasserdruck", "bar", "pressure", None),
    "dhw": ("Warmwasser", "°C", "dhw_temp", "dhw_set"),
    "outside": ("Außentemperatur", "°C", "outside", None),
    "gas": ("Gas fürs Heizen", "kWh", "gas_heat", None),
    "burner": ("Brenner", "Starts", None, None),
}


def span_range(span: str, offset: int, now: datetime) -> tuple[datetime, datetime, str, str]:
    """Zeitraum für Tag/Monat/Jahr (offset = so viele zurück), in der Zeitzone von `now`: Anfang, Ende, Statistik-Periode, Bezeichnung."""
    tz = now.tzinfo
    off = max(0, int(offset))
    months = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    if span == "year":
        y = now.year - off
        return datetime(y, 1, 1, tzinfo=tz), datetime(y + 1, 1, 1, tzinfo=tz), "month", str(y)
    if span == "month":
        m = now.month - 1 - off
        y, m = now.year + m // 12, m % 12 + 1
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        return datetime(y, m, 1, tzinfo=tz), datetime(y2, m2, 1, tzinfo=tz), "day", f"{months[m - 1]} {y}"
    d = (now - timedelta(days=off)).date()
    start = datetime(d.year, d.month, d.day, tzinfo=tz)
    nd = d + timedelta(days=1)
    label = "Heute" if off == 0 else "Gestern" if off == 1 else f"{d.day}. {months[d.month - 1]} {d.year}"
    return start, datetime(nd.year, nd.month, nd.day, tzinfo=tz), ("5minute" if off <= 8 else "hour"), label


def summarize(points: list[list], total: bool = False) -> dict:
    """Min/⌀/Max (bzw. Summe bei Zählern) über die Punkte [t, mean, min, max]."""
    means = [p[1] for p in points if p[1] is not None]
    if not means:
        return {}
    if total:
        return {"total": round(sum(means), 1)}
    lo = [p[2] if p[2] is not None else p[1] for p in points if p[1] is not None]
    hi = [p[3] if p[3] is not None else p[1] for p in points if p[1] is not None]
    return {"min": round(min(lo), 1), "mean": round(sum(means) / len(means), 1), "max": round(max(hi), 1)}


def burner_buckets(changes: list[tuple[float, str]], start: float, end: float, edges: list[float]) -> tuple[list[list], list[list]]:
    """Brenner aus Zustandswechseln: je Abschnitt [t, Starts, None, Laufzeit h] und die Heizphasen [von, bis]."""
    runs: list[list] = []
    on_at = None
    last = None
    for t, st in sorted(changes):
        heat = str(st).upper() == "HEATING"
        if heat and last is not True:
            on_at = max(t, start)
        elif not heat and last is True and on_at is not None:
            runs.append([on_at, min(t, end)])
            on_at = None
        last = heat
    if last is True and on_at is not None:
        runs.append([on_at, end])
    out = []
    for a, b in zip(edges, edges[1:] + [end]):
        starts = sum(1 for r in runs if a <= r[0] < b and r[0] > start)
        dur = sum(max(0.0, min(r[1], b) - max(r[0], a)) for r in runs) / 3600
        out.append([round(a), starts, None, round(dur, 2)])
    return out, [[round(a), round(b)] for a, b in runs]


async def async_value_stats(ctl, key: str, span: str = "day", offset: int = 0) -> dict:
    """Verlauf eines Werts der Thermengrafik für Tag/Monat/Jahr aus der Langzeitstatistik (Recorder)."""
    from homeassistant.util import dt as dt_util  # noqa: PLC0415

    from . import geraet  # noqa: PLC0415
    if key not in STAT_KEYS:
        return {"error": "unknown"}
    label, unit, ekey, rkey = STAT_KEYS[key]
    ent = ctl.boiler()["entities"]
    if key == "outside":
        ent = {**ent, "outside": ent.get("outside") or ctl.haus.settings.get("outside_sensor")}
    start, end, period, plabel = span_range(span, offset, dt_util.now())
    res: dict[str, Any] = {"key": key, "span": span, "offset": offset, "label": label, "unit": unit, "period": plabel,
                           "start": round(start.timestamp()), "end": round(end.timestamp()), "points": [], "ref": [], "prev": [], "at0": [], "heat": []}
    # Abschnittsgrenzen (für Zähler und Brenner)
    if period == "month":
        edges = [datetime(start.year, m, 1, tzinfo=start.tzinfo).timestamp() for m in range(1, 13)]
    elif period == "day":
        edges, d = [], start
        while d < end:
            edges.append(d.timestamp())
            nd = (d + timedelta(days=1)).date()
            d = datetime(nd.year, nd.month, nd.day, tzinfo=start.tzinfo)
    else:
        step = 300 if period == "5minute" else 3600
        edges = [start.timestamp() + i * step for i in range(int((end - start).total_seconds() // step))]

    async def stats(ids, s, e, types):
        try:
            return await geraet.async_stats(ctl.hass, [i for i in ids if i], s, e, period, types)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Statistik für %s nicht lesbar: %s", key, err)
            return {}

    def rows(st, eid, t0=0.0):
        out = []
        for r in st.get(eid) or [] if eid else []:
            t = geraet.row_time(r)
            if t is None or r.get("mean") is None:
                continue
            out.append([round(t.timestamp() + t0), round(r["mean"], 2), None if r.get("min") is None else round(r["min"], 2),
                        None if r.get("max") is None else round(r["max"], 2)])
        return out

    bid = ent.get("state") or ent.get("burner")
    now_ts = min(end.timestamp(), dt_util.now().timestamp())

    async def burner_changes():
        if not bid:
            return []
        try:
            from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415
            hist = await get_instance(ctl.hass).async_add_executor_job(
                lambda: history.state_changes_during_period(ctl.hass, start - timedelta(hours=6), end, bid, include_start_time_state=True))
            return [(x.last_changed.timestamp(), x.state) for x in hist.get(bid, [])]
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Brenner-Verlauf nicht lesbar: %s", err)
            return []

    if key == "burner":
        res["entity"] = bid
        if not bid:
            return res
        changes = await burner_changes()
        bedges = [start.timestamp() + i * 3600 for i in range(24)] if span == "day" else edges
        pts, runs = burner_buckets(changes, start.timestamp(), now_ts, [e for e in bedges if e < now_ts])
        res["points"] = pts if changes else []
        res["heat"] = runs if span == "day" else []
        res["sum"] = {"total": sum(p[1] for p in pts), "hours": round(sum(p[3] for p in pts), 1)} if changes else {}
        return res

    if key == "gas":
        eid = ent.get("gas_heat")
        res["entity"] = eid
        st = await stats([eid], start, end, {"change"})
        u = (ctl.hass.states.get(eid).attributes.get("unit_of_measurement") if eid and ctl.hass.states.get(eid) else "") or ""
        f = 1000.0 if u.lower() == "wh" else 1.0
        res["points"] = [[round(geraet.row_time(r).timestamp()), round((r.get("change") or 0) / f, 2), None, None]
                         for r in st.get(eid) or [] if geraet.row_time(r) is not None]
        res["sum"] = summarize(res["points"], total=True)
        if span == "year":
            py = datetime(start.year - 1, 1, 1, tzinfo=start.tzinfo)
            pst = await stats([eid], py, start, {"change"})
            shift = start.timestamp() - py.timestamp()
            res["prev"] = [[round(geraet.row_time(r).timestamp() + shift), round((r.get("change") or 0) / f, 2)] for r in pst.get(eid) or [] if geraet.row_time(r)]
        return res

    if key == "fbh_spread":
        a, b = ent.get("fbh_flow"), ent.get("fbh_return")
        res["entity"] = a
        st = await stats([a, b], start, end, {"mean"})
        rb = {p[0]: p[1] for p in rows(st, b)}
        res["points"] = [[p[0], round(p[1] - rb[p[0]], 2), None, None] for p in rows(st, a) if p[0] in rb]
        res["sum"] = summarize(res["points"])
        return res

    eid = ent.get(ekey) if ekey else None
    res["entity"] = eid
    out_id = ent.get("outside") or ctl.haus.settings.get("outside_sensor")
    ids = [eid, ent.get(rkey) if rkey else None, out_id if key == "flow" and span != "day" else None]
    st = await stats(ids, start, end, {"mean", "min", "max"})
    res["points"] = rows(st, eid)
    res["sum"] = summarize(res["points"])
    if rkey and ent.get(rkey):
        res["ref"] = [[p[0], p[1]] for p in rows(st, ent[rkey])]
        if not res["ref"]:
            v = num(getattr(ctl.hass.states.get(ent[rkey]), "state", None))
            if v is not None:
                res["ref_now"] = v
    if key == "flow" and span != "day" and out_id:
        slope = (ctl.therme.flow_info or {}).get("slope") or -1.0
        outs = {p[0]: p[1] for p in rows(st, out_id)}
        res["at0"] = [[p[0], round(p[1] - slope * outs[p[0]], 1)] for p in res["points"] if p[0] in outs]
    if span == "year" and eid:
        py = datetime(start.year - 1, 1, 1, tzinfo=start.tzinfo)
        pst = await stats([eid], py, start, {"mean"})
        shift = start.timestamp() - py.timestamp()
        res["prev"] = [[p[0], p[1]] for p in rows(pst, eid, shift)]
    if span == "day" and key in ("flow", "return", "fbh_flow", "fbh_return"):
        res["heat"] = burner_buckets(await burner_changes(), start.timestamp(), now_ts, [start.timestamp()])[1]
    if key == "pressure":
        res["lines"] = [float(ctl.settings.get("boiler_p_low", DEFAULTS["boiler_p_low"])), float(ctl.settings.get("boiler_p_high", DEFAULTS["boiler_p_high"]))]
    return res

