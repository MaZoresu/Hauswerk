"""Tickets in der Wartung: Störungen, die Hauswerk findet, und Dinge, die jemand von Hand meldet.

Ein Ticket hat einen Status (offen → in Arbeit → wartet → erledigt), optional eine zuständige Person und einen
Verlauf (Notizen, Kosten, Statuswechsel). Automatische Tickets hängen an einem Fund der Wartung (``key`` = Id der
automatischen Aufgabe): solange der Fund besteht, bleibt das Ticket offen; meldet Hauswerk denselben Fund nach dem
Schließen innerhalb von 30 Tagen erneut, wird das alte Ticket wieder geöffnet (``reopens`` zählt mit) statt ein
neues anzulegen. Reine Logik ohne Home Assistant – Speichern und Melden übernimmt die Wartung (dienste.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
import uuid

STATUS = ("open", "work", "wait", "done")
STATUS_DE = {"open": "Offen", "work": "In Arbeit", "wait": "Wartet", "done": "Erledigt"}
REOPEN_DAYS = 30          # so lange nach dem Schließen öffnet ein erneuter Fund das alte Ticket wieder
KEEP_DAYS = 365           # erledigte Tickets so lange aufheben
KEEP_MAX = 300            # höchstens so viele Tickets insgesamt
NOTES_MAX = 50            # Verlauf je Ticket


def eligible(t: dict[str, Any]) -> bool:
    """Wird aus dieser automatischen Aufgabe ein Ticket? Nur Störungen: aus Meldungen abgeleitete Funde (z. B.
    Heizkörper bleibt kalt), Technik (Entität/Gerät nicht erreichbar, Integration gestört, Aktion fehlt, Rechner,
    Reparaturen) und Mäher-Verschleiß (Draht, WLAN, Akku, Feuchte). Verbrauchsteile und Pflege aus den Geräten
    (Filter, Messer, Batterien, Melder-Lebensdauer) und Garantie-Hinweise bleiben einfache Aufgaben."""
    tid = str(t.get("id") or "")
    if not t.get("auto") or not tid.startswith("auto:") or t.get("bat"):
        return False
    if t.get("group") in ("ent", "act", "int", "devoff", "host"):
        return True
    if t.get("dev"):
        return False
    return bool(t.get("derived")) or (tid.startswith("auto:bw_") and tid != "auto:bw_blades")


class Tickets:
    """Hält die Tickets (Liste in ``persist['tickets']``) und gleicht sie mit den Funden der Wartung ab."""

    def __init__(self, persist: dict[str, Any]) -> None:
        self.persist = persist

    @property
    def items(self) -> list[dict[str, Any]]:
        return self.persist.setdefault("tickets", [])

    def get(self, tid: str) -> dict[str, Any] | None:
        return next((t for t in self.items if t.get("id") == tid), None)

    def by_key(self, key: str, open_only: bool = True) -> dict[str, Any] | None:
        for t in self.items:
            if t.get("key") == key and (not open_only or t.get("status") != "done"):
                return t
        return None

    @staticmethod
    def _note(t: dict[str, Any], now: datetime, text: str, by: str | None = None, kind: str = "note", **extra) -> None:
        t.setdefault("notes", []).append({"at": now.isoformat(), "by": by or "", "text": text, "kind": kind,
                                          **{k: v for k, v in extra.items() if v is not None}})
        del t["notes"][:-NOTES_MAX]
        t["updated"] = now.isoformat()

    def create(self, now: datetime, title: str, *, key: str | None = None, sub: str | None = None, room: str | None = None,
               icon: str | None = None, by: str | None = None, note: str | None = None, person: str | None = None) -> dict[str, Any]:
        t = {"id": uuid.uuid4().hex[:10], "key": key, "source": "auto" if key else "manual", "title": title[:120],
             "sub": sub or "", "room": room or "", "icon": icon or ("mdi:wrench-outline" if key else "mdi:ticket-outline"),
             "status": "open", "person": person or None, "created": now.isoformat(), "updated": now.isoformat(),
             "closed": None, "reopens": 0, "by": by or ("Hauswerk" if key else ""), "notes": []}
        self._note(t, now, note or ("von Hauswerk erkannt" if key else "gemeldet"), by=t["by"], kind="open")
        self.items.insert(0, t)
        self._trim(now)
        return t

    def set_status(self, t: dict[str, Any], status: str, now: datetime, by: str | None = None, text: str | None = None) -> bool:
        if status not in STATUS or status == t.get("status"):
            return False
        old = t.get("status")
        t["status"] = status
        t["closed"] = now.isoformat() if status == "done" else None
        t.pop("gone", None) if status == "done" else None
        self._note(t, now, text or f"{STATUS_DE.get(old, old)} → {STATUS_DE[status]}", by=by, kind="status", status=status)
        return True

    def sync(self, tasks: list[dict[str, Any]], now: datetime) -> tuple[list[dict], list[dict]]:
        """Abgleich mit den aktuellen Funden. Gibt (neue, wieder geöffnete) Tickets zurück.

        ``tasks`` = alle Aufgaben der Wartung (vor dem Zurückstellen wartender Tickets). Ein Fund zählt als aktiv,
        wenn er jetzt fällig ist oder nur verschoben wurde; ein Fund, der ganz verschwunden ist, schließt ein
        unberührtes Ticket („offen“) von selbst – eines in Arbeit oder wartend bekommt nur einen Vermerk."""
        new: list[dict] = []
        reopened: list[dict] = []
        present = {t["id"]: t for t in tasks if eligible(t)}
        active = {k: t for k, t in present.items() if (t.get("left") is not None and t["left"] <= 0) or t.get("snoozed") or t.get("ticket_wait")}
        first = not self.persist.get("tickets_init")
        for key, task in active.items():
            title = str(task.get("name") or key)
            cur = self.by_key(key)
            if cur is not None:
                cur.update({k: v for k, v in (("title", title[:120]), ("sub", task.get("note") or cur.get("sub") or ""),
                                              ("room", task.get("room") or cur.get("room") or ""), ("icon", task.get("icon") or cur.get("icon"))) if v})
                if cur.pop("gone", None):
                    self._note(cur, now, "Hauswerk meldet das Problem wieder", by="Hauswerk", kind="seen")
                continue
            old = self.by_key(key, open_only=False)
            if old is not None and old.get("closed") and now - datetime.fromisoformat(old["closed"]) <= timedelta(days=REOPEN_DAYS):
                old["reopens"] = int(old.get("reopens") or 0) + 1
                old["title"] = title[:120]
                self.set_status(old, "open", now, by="Hauswerk", text=f"wieder aufgetreten ({old['reopens'] + 1}. Mal)")
                self.items.remove(old)
                self.items.insert(0, old)
                reopened.append(old)
                continue
            t = self.create(now, title, key=key, sub=task.get("note"), room=task.get("room"), icon=task.get("icon"))
            if not first:
                new.append(t)
        for t in self.items:
            key = t.get("key")
            if not key or t.get("status") == "done" or key in present:
                continue
            if t.get("status") == "open":
                self.set_status(t, "done", now, by="Hauswerk", text="Hauswerk meldet das Problem nicht mehr")
            elif not t.get("gone"):
                t["gone"] = True
                self._note(t, now, "Hauswerk meldet das Problem nicht mehr", by="Hauswerk", kind="seen")
        self.persist["tickets_init"] = True
        self._trim(now)
        return new, reopened

    def _trim(self, now: datetime) -> None:
        cutoff = now - timedelta(days=KEEP_DAYS)
        keep = [t for t in self.items if t.get("status") != "done" or not t.get("closed") or datetime.fromisoformat(t["closed"]) >= cutoff]
        openish = [t for t in keep if t.get("status") != "done"]
        done = [t for t in keep if t.get("status") == "done"]
        self.persist["tickets"] = openish + done[: max(0, KEEP_MAX - len(openish))]

    def waiting_keys(self) -> set[str]:
        return {t["key"] for t in self.items if t.get("key") and t.get("status") == "wait"}

    def status(self) -> list[dict[str, Any]]:
        return [dict(t) for t in self.items]
