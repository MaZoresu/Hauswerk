"""Legionellenschutz für den Warmwasserspeicher nach DVGW-Arbeitsblatt W 551 / DIN 1988-200 – nur Überwachung.

Regel (vereinfacht): Am Austritt des Trinkwassererwärmers 60 °C, im Zirkulationssystem nicht unter 55 °C; Speicher bzw.
Vorwärmstufen von Großanlagen täglich einmal ganz auf 60 °C. In Ein- und Zweifamilienhäusern (Kleinanlagen) entscheidet der
Betreiber – empfohlen sind 60 °C, 50 °C sollten nie unterschritten werden.

Bei einem Durchlauferhitzer bzw. einer Kombitherme ohne Speicher steht kein warmes Wasser – nach W 551 gibt es dann keine
Anforderung (Anlagen mit höchstens 3 l Leitungsinhalt). Hauswerk erkennt das selbst (der Warmwasser-Fühler fällt zwischen
dem Zapfen auf Raumtemperatur) bzw. per Einstellung „Warmwasser: Speicher / Durchlauf“ und prüft dann nichts.

Hauswerk schaltet nichts: Es merkt sich, wann der Speicher zuletzt die Mindesttemperatur eine Haltezeit lang gehalten hat,
und meldet, wenn das zu lange her ist oder der Speicher dauerhaft unter 50 °C liegt.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

BAD = ("unknown", "unavailable", "", None)

DEFAULTS: dict[str, Any] = {
    "leg_mode": "watch",      # off · watch (überwachen)
    "leg_interval": "weekly",  # weekly (Kleinanlage, Empfehlung) · daily (wie Großanlage nach W 551)
    "leg_min": 60.0,          # so warm muss der Speicher werden …
    "leg_hold": 30,           # … und so viele Minuten bleiben
    "dhw_kind": "auto",       # auto · tank (Speicher) · flow (Durchlauf/Kombitherme)
}
FLOW_BELOW = 30.0  # fällt der Warmwasser-Fühler darunter, ist es kein Speicher (ein Speicher kühlt nicht so weit aus)
FLOW_DAYS = 14
COLD = 50.0      # darunter dauerhaft (W 551: nie unter 50 °C)
COLD_H = 12      # … so viele Stunden


def num(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def interval_h(interval: str) -> float:
    return 24.0 if interval == "daily" else 168.0


def ago(sec: float) -> str:
    h = sec / 3600
    if h < 1:
        return "weniger als 1 Std."
    if h < 36:
        return f"{h:.0f} Std."
    return f"{h / 24:.0f} Tagen"


class Legionella:
    """Zustand: zuletzt gehalten (`last_ok`, gespeichert), seit wann ≥ Mindesttemperatur bzw. < 50 °C."""

    def __init__(self, ctl) -> None:
        self.ctl = ctl
        d = getattr(ctl, "legio_data", None)
        if d is None:
            d = ctl.legio_data = {}
        for k in ("run", "tried"):  # Reste aus 2026.12.173 (automatisches Aufheizen gibt es nicht mehr)
            d.pop(k, None)
        self.d = d
        self._above_since: float | None = None
        self._cold_since: float | None = None

    def _s(self, key: str) -> Any:
        v = self.ctl.settings.get(key)
        return DEFAULTS.get(key) if v is None else v

    def _mode(self) -> str:
        return "off" if self._s("leg_mode") == "off" else "watch"

    def is_flow(self, now_ts: float | None = None) -> bool:
        """Warmwasser im Durchlauf (kein Speicher)? Einstellung, sonst erkannt: Fühler in den letzten 14 Tagen unter 30 °C."""
        kind = self._s("dhw_kind")
        if kind in ("tank", "flow"):
            return kind == "flow"
        seen = self.d.get("flow_seen")
        if not seen:
            return False
        if now_ts is None:
            from homeassistant.util import dt as dt_util  # noqa: PLC0415
            now_ts = dt_util.utcnow().timestamp()
        return now_ts - seen < FLOW_DAYS * 86400

    def note_temp(self, t: float | None, now_ts: float) -> None:
        if t is not None and t < FLOW_BELOW and (not self.d.get("flow_seen") or now_ts - self.d["flow_seen"] > 3600):
            self.d["flow_seen"] = now_ts
            self.ctl._save(10)

    def _tank(self) -> float | None:
        eid = (self.ctl.boiler().get("entities") or {}).get("dhw_temp")
        st = self.ctl.hass.states.get(eid) if eid else None
        return num(st.state) if st is not None and st.state not in BAD else None

    def _drop_all(self) -> None:
        for k in ("legio_due", "legio_cold", "legio_fail"):
            self.ctl.therme._drop(k)

    async def async_tick(self, now_ts: float, now_local: datetime | None = None) -> None:
        t = self._tank()
        self.note_temp(t, now_ts)
        if self._mode() == "off" or self.is_flow(now_ts):
            self._drop_all()
            return
        self.ctl.therme._drop("legio_fail")
        if t is None:
            return
        lo, hold = float(self._s("leg_min")), float(self._s("leg_hold"))
        # gehalten?
        if t >= lo:
            self._above_since = self._above_since or now_ts
            if now_ts - self._above_since >= hold * 60 and (not self.d.get("last_ok") or now_ts - self.d["last_ok"] > 600):
                self.d["last_ok"] = now_ts
                self.d["last_src"] = "gemessen"
                self.ctl._save(10)
        else:
            self._above_since = None
        # überfällig: länger als Abstand + 1 Tag nicht gehalten
        last = self.d.get("last_ok")
        limit = interval_h(self._s("leg_interval")) + 24
        if last is None or now_ts - last > limit * 3600:
            since = f"seit {ago(now_ts - last)}" if last else "in der beobachteten Zeit nie"
            self.ctl.therme._raise("legio_due", "boiler", "Legionellenschutz überfällig",
                                   f"Der Warmwasserspeicher war {since} nicht {hold:.0f} Min. lang auf {lo:.0f} °C. Nach DVGW W 551 "
                                   "regelmäßig auf 60 °C aufheizen – Warmwasser-Soll bzw. Legionellenschutz der Therme prüfen.", "warn")
        else:
            self.ctl.therme._drop("legio_due")
        # dauerhaft unter 50 °C
        if t < COLD:
            self._cold_since = self._cold_since or now_ts
            if now_ts - self._cold_since >= COLD_H * 3600:
                self.ctl.therme._raise("legio_cold", "boiler", "Warmwasser dauerhaft unter 50 °C",
                                       f"Speicher seit über {COLD_H} Std. bei {t:.0f} °C – nach DVGW W 551 sollte er nie unter 50 °C fallen "
                                       "(Legionellen vermehren sich zwischen 25 und 45 °C). Warmwasser-Soll prüfen.", "warn")
        else:
            self._cold_since = None
            self.ctl.therme._drop("legio_cold")

    def seed_from_stats(self, days_max: list[tuple[str, float]], days_min: list[tuple[str, float]] | None = None) -> None:
        """Ohne gemerkten Wert: letzter Tag mit Tageshöchstwert ≥ Mindesttemperatur (Haltezeit unbekannt)."""
        # Durchlauf erkennen: ein Tagestiefstwert unter 30 °C in der Statistik
        for d, mn in days_min or []:
            if mn is not None and mn < FLOW_BELOW:
                ts = datetime.fromisoformat(d).timestamp() + 12 * 3600
                if ts > (self.d.get("flow_seen") or 0):
                    self.d["flow_seen"] = ts
                    self.ctl._save(10)
        if self.d.get("last_ok"):
            return
        lo = float(self._s("leg_min"))
        hit = [d for d, mx in days_max if mx is not None and mx >= lo]
        if hit:
            self.d["last_ok"] = datetime.fromisoformat(max(hit)).timestamp() + 12 * 3600
            self.d["last_src"] = "Statistik"
            self.ctl._save(10)

    def status(self, now_local: datetime | None = None) -> dict[str, Any]:
        return {"mode": self._mode(), "flow": self.is_flow(), "kind": self._s("dhw_kind"), "interval": self._s("leg_interval"), "min": float(self._s("leg_min")), "hold": int(self._s("leg_hold")),
                "tank": self._tank(), "last_ok": self.d.get("last_ok"), "last_src": self.d.get("last_src")}
