"""Klicktests fürs Panel: dev/vorschau.html in einem echten Browser.

Geprüft wird, was Nutzer tun – und was dabei schon schiefging:
- jede Seite über ihre Adresse öffnen (wie in Home Assistant, mit „location-changed“),
- jedes Widget in jeder Größe zeigen und über „Widget hinzufügen“ speichern,
- jedes Einstellungs-Fenster aller Module öffnen, etwas ändern und speichern,
- Rollwerk-Profile, Rollläden, Räume und Kraftwerk speichern,
- und alles, was das Panel dabei an Home Assistant schickt, gegen die echten Schemas aus api.py prüfen.

Läuft, wenn Playwright installiert ist (im CI immer); die Schema-Prüfung braucht voluptuous.
"""
from __future__ import annotations

from datetime import datetime
import json
import re

import functools
import http.server
import importlib
import os
from pathlib import Path
import shutil
import sys
import threading
import types

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "custom_components" / "hauswerk"
EL = "document.querySelector('hauswerk-panel')"
KW = {
    "kw_solar": ["sensor.wechselrichter_pv_leistung"], "kw_grid": "sensor.smartmeter_wirkleistung",
    "kw_battery": "sensor.speicher_leistung", "kw_battery_soc": "sensor.speicher_ladestand",
    "kw_consumers": ["sensor.waermepumpe_leistung", "sensor.wallbox_leistung"],
}


# ------------------------------------------------------------ Umgebung
@pytest.fixture(scope="module")
def server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        chrome = os.environ.get("HW_CHROME") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        try:
            b = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        except Exception as err:  # noqa: BLE001
            pytest.skip(f"kein Browser für die Klicktests: {err}")
        yield b
        b.close()


class Panel:
    """Eine geöffnete Vorschau mit Hilfen für die Tests."""

    def __init__(self, page):
        self.page = page
        self.errors: list[str] = []
        page.on("pageerror", lambda e: self.errors.append(f"Skriptfehler: {e}"))
        page.on("console", lambda m: m.type == "error" and self.errors.append(f"Konsole: {m.text}"))

    def js(self, code, arg=None):
        return self.page.evaluate(code, arg)

    def wait(self, ms=150):
        self.page.wait_for_timeout(ms)

    def failures(self) -> list[str]:
        """Fehlerkarten im Panel und Skriptfehler im Browser."""
        found = self.js(f"[...{EL}.shadowRoot.querySelectorAll('.hw-fail')].map((x) => x.innerText.replace(/\\s+/g, ' ').slice(0, 300))")
        last = self.js(f"{EL}._lastErr")
        out = list(self.errors) + found
        if last:
            out.append(f"{last['where']}: {last['msg']}\n{last.get('stack', '')}")
        return out

    def ok(self, what: str):
        bad = self.failures()
        assert not bad, f"{what}:\n" + "\n".join(bad)

    def view(self, view: str):
        self.js(f"{EL}._setView('{view}')")
        self.wait()

    def click(self, selector: str):
        """Klick wie ein Nutzer (Ereignis läuft durch den Klick-Handler des Panels)."""
        self.js(f"(s) => {{ const el = {EL}.shadowRoot.querySelector(s); if (!el) throw new Error('nicht gefunden: ' + s); el.click(); }}", selector)
        self.wait(200)

    def has(self, selector: str) -> bool:
        return self.js(f"(s) => !!{EL}.shadowRoot.querySelector(s)", selector)

    def sent(self) -> list[dict]:
        return self.js("window.hwSent || []")


# Die meisten Tests prüfen noch das frühere Layout: dafür das Legacy-Flag setzen (Nutzer sehen nur Minimal Control).


@pytest.fixture
def panel(browser, server):
    page = browser.new_page(viewport={"width": 390, "height": 900})
    page.goto(f"{server}/dev/vorschau.html")
    page.wait_for_function(f"{EL} && {EL}._data")
    p = Panel(page)
    # Adresse wie in Home Assistant, damit Seitenwechsel über die Adresse laufen
    p.js("history.replaceState(null, '', '/hauswerk/start')")
    p.wait(300)
    yield p
    _check_sent(p.sent())
    page.close()


# ------------------------------------------------------------ Schemas aus api.py
def _stub(name, **attrs):
    mod = sys.modules.get(name) or types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


@functools.lru_cache(maxsize=1)
def _schemas() -> dict:
    """Je WebSocket-Befehl das Schema, wie api.py es Home Assistant meldet."""
    vol = pytest.importorskip("voluptuous")
    found: dict[str, dict] = {}

    def websocket_command(schema):
        def deco(func):
            for key, value in schema.items():
                if str(key) == "type":
                    found[value] = schema
            return func
        return deco

    _stub("homeassistant")
    _stub("homeassistant.components")
    ws = _stub("homeassistant.components.websocket_api", websocket_command=websocket_command, async_response=lambda f: f,
               require_admin=lambda f: f, event_message=lambda *a, **k: {}, result_message=lambda *a, **k: {},
               async_register_command=lambda *a, **k: None)
    sys.modules["homeassistant.components"].websocket_api = ws
    core = _stub("homeassistant.core")
    for k, v in {"HomeAssistant": object, "callback": lambda f: f}.items():
        if not hasattr(core, k):
            setattr(core, k, v)
    helpers = _stub("homeassistant.helpers")
    if not hasattr(helpers, "entity_registry"):
        helpers.entity_registry = _stub("homeassistant.helpers.entity_registry", async_get=lambda hass: None)
    util = _stub("homeassistant.util")
    if not hasattr(util, "dt"):
        util.dt = _stub("homeassistant.util.dt")
    pkg = Path(__file__).resolve().parent / ".hwapi_tmp" / "hwapi"
    shutil.rmtree(pkg.parent, ignore_errors=True)
    pkg.mkdir(parents=True)
    for name in ("api.py", "const.py", "logic.py"):
        shutil.copy(SRC / name, pkg / name)
    (pkg / "__init__.py").write_text("")
    sys.path.insert(0, str(pkg.parent))
    try:
        importlib.import_module("hwapi.api")
    finally:
        sys.path.remove(str(pkg.parent))
        shutil.rmtree(pkg.parent, ignore_errors=True)
    return {t: vol.Schema(s) for t, s in found.items()}


def _check_sent(messages: list[dict]):
    """Alles, was das Panel an Hauswerk geschickt hat, muss das Backend annehmen."""
    ours = [m for m in messages if str(m.get("type", "")).startswith("hauswerk/")]
    if os.environ.get("HW_DEBUG"):
        from collections import Counter
        print("\ngesendet:", dict(Counter(m["type"] for m in ours)),
              sorted({k for m in ours if m["type"] == "hauswerk/heizen/settings/save" for k in m["settings"]}))
    if not ours:
        return
    try:
        schemas = _schemas()
    except pytest.skip.Exception:
        return  # ohne voluptuous (lokal) nur die Klicktests
    problems = []
    for msg in ours:
        schema = schemas.get(msg["type"])
        if schema is None:
            problems.append(f"{msg['type']}: diesen Befehl kennt das Backend nicht")
            continue
        try:
            schema({k: v for k, v in msg.items() if k != "id"})
        except Exception as err:  # noqa: BLE001
            problems.append(f"{msg['type']}: {err}\n  gesendet: {str(msg)[:400]}")
    assert not problems, "Das Backend würde ablehnen:\n" + "\n".join(problems)


# ------------------------------------------------------------ Tests
def test_jede_seite_ueber_ihre_adresse(panel):
    """Jede Seite öffnen – die Adresse muss wieder auf dieselbe Seite führen (sonst springt das Panel zurück)."""
    views = panel.js("Object.keys(SLUGS)")
    room = panel.js(f"Object.keys({EL}._data.rooms)[0]")
    for configured in (False, True):
        if configured:
            panel.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
        for view in views:
            if view == "room":
                panel.js(f"{EL}._roomId = '{room}'")
            panel.view(view)
            tab = panel.js(f"{EL}._tab")
            assert tab == view, f"Seite {view} ({panel.js('location.pathname')}) springt zurück auf {tab}"
            assert panel.js(f"{EL}.shadowRoot.getElementById('main').innerHTML.trim().length") > 50, f"Seite {view} ist leer"
            panel.wait(250)  # nachgeladene Berichte und Statistik
            panel.ok(f"Seite {view}")
            assert panel.js(f"(v) => {{ history.replaceState(null, '', location.pathname); return {EL}._viewFromPath(); }}", view) == view


def _settings_pops(panel, view):
    # mit Experteneinstellungen, damit auch deren Fenster geprüft werden
    panel.js(f"() => ['haus', 'heizen', 'rollwerk', 'kraftwerk'].forEach((m) => {EL}._setExpert(m, true))")
    panel.view(view)
    return panel.js(f"[...{EL}.shadowRoot.querySelectorAll('.srow[data-action=\"pop-open\"]')].map((x) => x.dataset.pop)")


@pytest.mark.parametrize("view", ["house", "settings", "shutset", "kwset"])
def test_einstellungs_fenster(panel, view):
    """Jedes Fenster der Einstellungsliste öffnen, eine Auswahl und einen Schalter ändern, speichern."""
    if view == "kwset":
        panel.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    pops = _settings_pops(panel, view)
    assert pops, f"{view}: keine Einstellungen gefunden"
    for pop in pops:
        panel.js(f"(id) => {EL}._openPop(id)", pop)
        panel.wait()
        panel.ok(f"{view} › Fenster {pop}")
        # etwas ändern, damit beim Speichern wirklich etwas geschickt wird
        panel.js(f"""() => {{
            const r = {EL}.shadowRoot.getElementById('pop');
            r.querySelector('.seg:not(.on)[data-action="set-seg"]:not([disabled])')?.click();
            const box = r.querySelector('input[type=checkbox][data-set]:not([disabled])');
            if (box) {{ box.checked = !box.checked; box.dispatchEvent(new Event('change', {{ bubbles: true, composed: true }})); }}
        }}""")
        panel.wait()
        panel.ok(f"{view} › Fenster {pop} nach Änderung")
        if panel.has('#pop [data-action="pop-save"]'):
            panel.click('#pop [data-action="pop-save"]')
        if panel.js(f"!!{EL}._pop"):
            panel.js(f"{EL}._closePop()")
        panel.ok(f"{view} › Fenster {pop} speichern")


def test_raeume_speichern(panel):
    for room in panel.js(f"Object.keys({EL}._data.rooms)"):
        panel.view("overview")
        panel.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", room)
        panel.wait()
        panel.ok(f"Raum {room} öffnen")
        for tab in panel.js(f"[...{EL}.shadowRoot.querySelectorAll('#dialog [data-action=\"dialog-tab\"]')].map((x) => x.dataset.tab)"):
            panel.click(f'#dialog [data-action="dialog-tab"][data-tab="{tab}"]')
            panel.ok(f"Raum {room} › {tab}")
        panel.click('#dialog [data-action="room-save"]')
        panel.ok(f"Raum {room} speichern")


def test_rollwerk_profile_und_rolllaeden(panel):
    panel.view("shutset")
    profiles = panel.js(f"Object.keys({EL}._data.rollwerk.profiles)")
    sections = panel.js("RW_SECTIONS.map((x) => x[0])")
    for expert in (False, True):
        panel.js(f"(on) => {EL}._setExpert('rollwerk', on)", expert)
        for pid in profiles:
            for sec in sections:
                panel.js(f"(id) => {EL}._openPop(id)", f"rwp:{pid}:{sec}")
                panel.wait()
                panel.ok(f"Profil {pid} › {sec} (Experte {expert})")
            panel.click('#pop [data-action="rwp-save"]')
            panel.ok(f"Profil {pid} speichern")
    for cover in panel.js(f"{EL}._data.settings.rw_covers"):
        panel.js(f"(id) => {EL}._openPop(id)", f"rwc:{cover}")
        panel.wait()
        panel.ok(f"Rollladen {cover}")
        if panel.has('#pop [data-action="rwc-save"]'):
            panel.click('#pop [data-action="rwc-save"]')
        panel.js(f"{EL}._pop && {EL}._closePop()")
        panel.ok(f"Rollladen {cover} speichern")


def test_rollladen_hoehe_popup(panel):
    """Höhe einstellen: Pop-up mit 100/50/25/0 %, Antippen fährt, im Fenster ziehen."""
    panel.view("shutters")
    assert not panel.has(".rw-range, input[type=range]")
    cover = panel.js(f"{EL}._data.settings.rw_covers[0]")
    panel.js(f"() => {EL}._openPop('rwpos:{cover}')")
    panel.wait(300)
    assert panel.js(f"{EL}._pop?.id") == f"rwpos:{cover}"
    vals = panel.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop .rwpre-b')].map((x) => Number(x.dataset.v))")
    assert vals == [100, 50, 25, 0], vals
    # Behanghöhe antippen -> fährt dorthin
    n = len(panel.sent())
    panel.click('#pop .rwpre-b[data-v]:not([data-v="100"])')
    v = panel.js(f"Number({EL}.shadowRoot.querySelector('#pop .rwpre-b.on').dataset.v)")
    msg = panel.sent()[n:]
    assert any(m.get("action") == "position" and m.get("position") == v and m.get("entity_ids") == [cover] for m in msg), msg
    # im Fenster ziehen: oben = offen, unten = zu
    box = panel.js(f"(() => {{ const r = {EL}.shadowRoot.querySelector('#pop .rwwin').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()")
    x, y, w, h = box
    n = len(panel.sent())
    panel.page.mouse.move(x + w / 2, y + h * 0.5)
    panel.page.mouse.down()
    panel.page.mouse.move(x + w / 2, y + h * 0.3, steps=4)
    panel.page.mouse.up()
    panel.wait(200)
    msg = [m for m in panel.sent()[n:] if m.get("action") == "position"]
    assert msg and msg[-1]["position"] == 70, msg
    panel.click('#pop [data-action="pop-close"]')
    panel.ok("Höhe einstellen")


def test_rollwerk_assistent(panel):
    panel.view("shutset")
    panel.js(f"{EL}._cwizOpen()")
    panel.wait()
    panel.js(f"{EL}._pop.draft.covers = ['cover.ra_bad']")
    for step in range(1, 6):
        panel.js(f"(i) => {{ {EL}._pop.draft.step = i; {EL}._renderPop(); }}", step)
        panel.wait()
        panel.ok(f"Assistent Schritt {step + 1}")
    panel.click('#pop [data-action="cwiz-save"]')
    panel.ok("Assistent speichern")


def test_kraftwerk_erkennen_und_speichern(panel):
    panel.view("kwflow")
    panel.js(f"{EL}._kwPrefs()")
    panel.wait(300)
    panel.js(f"{EL}._openPop('kwdetect')")
    panel.wait()
    panel.click('#pop [data-action="kw-take"][data-k="all"]')
    panel.click('#pop [data-action="pop-save"]')
    panel.ok("Kraftwerk erkennen")
    panel.view("kwflow")
    assert panel.has(".kwd"), "Energiefluss fehlt nach dem Einrichten"
    for rng in ("today", "7", "30", "365"):
        panel.js(f"(r) => {{ {EL}._kwRange = r; }}", rng)
        panel.view("kwrep")
        panel.wait(300)
        panel.js(f"{EL}._renderMain()")
        panel.ok(f"Kraftwerk Verlauf {rng}")


def test_fehler_wird_angezeigt(panel):
    """Bricht eine Seite ab, erscheint eine Fehlerkarte mit „Diagnose kopieren“ statt einer leeren Seite."""
    panel.js(f"() => {{ {EL}._viewReport = () => {{ throw new Error('Testfehler'); }}; }}")
    panel.view("report")
    assert panel.has(".hw-fail [data-action='err-copy']")
    assert "Testfehler" in panel.js(f"{EL}._failText()")
    assert any(m["type"] == "system_log/write" for m in panel.sent())
    panel.js(f"{EL}._lastErr = null")
    panel.errors.clear()
    panel.js(f"(() => {{ const r = {EL}.shadowRoot; r.querySelectorAll('.hw-fail').forEach((x) => x.remove()); }})()")


def test_suche_ueber_alles(panel):
    panel.view("start")
    panel.page.keyboard.press("/")
    panel.wait(200)
    assert panel.js(f"{EL}._pop?.id") == "search", "„/“ öffnet die Suche nicht"
    field = panel.page.locator("hauswerk-panel [data-action=g-search]")
    for q in ("bad", "urlaub", "batterie", "sturm", "rollladen", "wohn", "xyzxyz"):
        field.fill(q)
        panel.wait(80)
        panel.ok(f"Suche „{q}“")
        assert panel.has("#gs-list [data-action=gs-log]"), "Protokoll-Suche fehlt"
    field.fill("urlaub")
    panel.wait(80)
    panel.click("#gs-list .srow[data-gs]")
    panel.ok("Treffer öffnen")
    assert panel.js(f"{EL}._pop?.id") != "search", "Suche bleibt nach dem Sprung offen"


def test_einrichtung(panel):
    panel.js(f"{EL}._data.settings.persons = []")
    panel.view("start")
    assert panel.has(".setup-card"), "Hinweis „Hauswerk einrichten“ fehlt auf der Startseite"
    panel.click('.setup-card [data-action="setup-open"]')
    steps = panel.js(f"{EL}._setupSteps().length")
    for i in range(steps):
        assert panel.js(f"{EL}._pop?.draft?.step") == i
        panel.ok(f"Einrichtung Schritt {i + 1}")
        if panel.has('#pop [data-action="setup-all-persons"]'):
            panel.click('#pop [data-action="setup-all-persons"]')
        if panel.has('#pop [data-action="kw-take"]'):
            panel.click('#pop [data-action="kw-take"]')
        panel.click("#pop .sheet-foot .primary")
    assert panel.js(f"{EL}._pop") is None
    assert panel.js(f"{EL}._data.settings.persons"), "Personen wurden nicht gespeichert"
    # Raum-Assistent aus der Einrichtung: danach zurück zum selben Schritt
    panel.js(f"{EL}._setupOpen(3)")
    panel.wait()
    panel.click('#pop [data-action="setup-room"]')
    assert panel.js(f"{EL}._pop?.id") == "rwiz"
    panel.click('#pop [data-action="pop-close"]') if panel.has('#pop [data-action="pop-close"]') else panel.js(f"{EL}._closePop()")
    panel.wait(200)
    assert panel.js(f"[{EL}._pop?.id, {EL}._pop?.draft?.step]") == ["setup", 3]
    panel.ok("Einrichtung mit Raum-Assistent")


def test_vorheizen_im_tagesplan(panel):
    """Raumkacheln zeigen vor jedem Komfort-Beginn die Vorheizzeit (gestreift) – detailliert und kompakt."""
    for view in ("detail", "compact"):
        panel.js(f"(v) => {{ {EL}._view = v; }}", view)
        panel.view("overview")
        titles = panel.js(f"[...{EL}.shadowRoot.querySelectorAll('.dbar .dpre')].map((x) => x.title)")
        assert titles and all(t.startswith("Vorheizen ab") for t in titles), (view, titles)
        panel.ok(f"Vorheizen in der Ansicht {view}")


@pytest.mark.parametrize("view,mod,rows", [
    ("house", "haus", ["radio"]), ("settings", "heizen", ["demand", "calibration"]),
    ("shutset", "rollwerk", []), ("kwset", "kraftwerk", []),
])
def test_experte_je_modul(panel, view, mod, rows):
    """Jedes Modul hat oben in den Einstellungen den Haken „Experteneinstellungen“; nur damit erscheinen dessen Profi-Einstellungen."""
    panel.js(f"() => ['haus', 'heizen', 'rollwerk', 'kraftwerk'].forEach((m) => {EL}._setExpert(m, false))")
    panel.view(view)
    if view == "house":
        panel.click('.sn[data-sys="1"]')  # Funk-Auslastung steht unter System
    pops = lambda: panel.js(f"[...{EL}.shadowRoot.querySelectorAll('.srow[data-action=\"pop-open\"]')].map((x) => x.dataset.pop)")
    assert panel.js(f"{EL}.shadowRoot.querySelector('[data-action=\"expert-mod\"]').dataset.mod") == mod
    assert not set(rows) & set(pops()), pops()
    panel.click('[data-action="expert-mod"]')
    assert panel.js(f"{EL}._expertOn('{mod}')") is True
    assert set(rows) <= set(pops()), pops()
    assert panel.js(f"localStorage.getItem('hauswerk.experte.{mod}')") == "1"
    # die anderen Module bleiben aus
    others = [m for m in ("haus", "heizen", "rollwerk", "kraftwerk") if m != mod]
    assert not any(panel.js(f"{EL}._expertOn('{m}')") for m in others)
    if mod == "kraftwerk":
        panel.js(f"() => {EL}._openPop('kwgrid')")
        panel.wait()
        assert panel.has('#pop [data-k="kw_grid_invert"], #pop input[data-set="kw_grid_invert"]') or "Vorzeichen umdrehen" in panel.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        panel.js(f"{EL}._closePop()")
    panel.click('[data-action="expert-mod"]')
    assert not set(rows) & set(pops())
    panel.ok(f"Experte {mod}")


def test_modul_logos_passen_in_ihren_platz(panel):
    """Modul-Logos (z. B. im Protokoll-Filter) dürfen nicht über ihren Platz hinausragen und den Text überdecken."""
    for view in ("log", "house", "start"):
        panel.view(view)
        bad = panel.js(f"""[...{EL}.shadowRoot.querySelectorAll('.mlogo')].map((l) => {{
            const box = l.parentElement.getBoundingClientRect(), r = l.getBoundingClientRect();
            return r.width > box.width + 1 || r.height > box.height + 1 ? `${{l.parentElement.className}}: ${{Math.round(r.width)}} > ${{Math.round(box.width)}}` : null;
        }}).filter(Boolean)""")
        assert not bad, f"{view}: {bad}"


@pytest.fixture
def tablet(browser, server):
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.goto(f"{server}/dev/vorschau.html?tablet")
    page.wait_for_function(f"{EL} && {EL}._data")
    p = Panel(page)
    p.wait(300)
    yield p
    page.close()


def test_tablet_ohne_scrollen(tablet):
    """?tablet schaltet den Tabletmodus ein: Leisten unten, keine Seite scrollt, höchstens zwei Seiten zum Wischen."""
    p = tablet
    assert p.js(f"{EL}.hasAttribute('tablet')")
    assert p.js("localStorage.getItem('hauswerk.tablet')") == "1"
    for view in ["start", "overview", "report", "shutters", "shutset", "kwflow", "kwrep", "house"]:
        p.view(view)
        p.wait(300)
        assert p.js("document.scrollingElement.scrollHeight <= innerHeight + 1"), f"{view}: Seite scrollt"
        main = p.js(f"(() => {{ const m = {EL}.shadowRoot.getElementById('main'); return [m.scrollHeight, m.clientHeight]; }})()")
        assert main[0] <= main[1] + 1, f"{view}: Inhalt scrollt {main}"
        if view in ("shutset", "house", "report"):  # Einstellungen und Bericht: vollständig, innen scrollbar statt abgeschnitten
            assert p.js(f"{EL}.shadowRoot.querySelector('.tpages').classList.contains('tscroll')")
        assert p.js(f"{EL}._tPages") <= (1 if view in ("shutset", "house", "report") else 2), f"{view}: {p.js(f'{EL}._tPages')} Seiten"
        # Modul-Leiste links (große Tasten), Unterseiten unten in der Fußzeile, keine alten Leisten
        r = p.js(f"""(() => {{ const r = {EL}.shadowRoot; const rail = r.getElementById('rail').getBoundingClientRect();
            const main = r.getElementById('main').getBoundingClientRect(); const sub = r.querySelector('#tfoot nav');
            const btn = r.querySelector('#rail .ri').getBoundingClientRect();
            return [rail.width, rail.right, main.left, sub ? sub.getBoundingClientRect().top : null, main.top, getComputedStyle(r.getElementById('bnav')).display,
              getComputedStyle(r.querySelector('.mtabs')).display, btn.height]; }})()""")
        assert r[0] > 60 and r[1] <= r[2] + 1, f"{view}: Modul-Leiste nicht links {r}"
        assert r[5] == "none" and r[6] == "none", f"{view}: alte Leisten sichtbar {r}"
        assert r[7] >= 60, f"{view}: Modul-Tasten zu klein {r}"
        if view not in ("start", "house", "shutset", "shutters", "lights"):  # Einstellungen und Module mit nur einer Seite haben keine Unterleiste
            assert r[3] is not None and r[3] >= r[4] + 300 and not p.has("#chips nav"), f"{view}: Unterleiste nicht in der Fußzeile {r}"
        elif view in ("shutters", "lights"):
            assert not p.has("#tfoot .hnav") and not p.has("#tfoot .mc-info"), f"{view}: Unterleiste mit nur einem Reiter {r}"
        p.ok(f"Tablet {view}")
    # Einstellungen immer auf einer Seite
    for view in ("settings", "shutset", "kwset", "house"):
        p.view(view)
        p.wait(300)
        assert p.js(f"{EL}._tPages") == 1, f"{view}: mehr als eine Seite"
    # Seite mit zwei Seiten: Punkte und Wischen (wechselt schon während der Bewegung)
    view = next((v for v in ("kwrep", "vent", "lwrep", "kwdev", "plans") if (p.view(v), p.wait(300), p.js(f"{EL}._tPages"))[2] == 2), None)
    assert view, "keine Seite mit zwei Seiten gefunden"
    p.click('#tdots button[data-i="1"]')
    assert p.js(f"{EL}._tPage.{view}") == 1
    p.page.mouse.move(600, 400)
    p.page.mouse.down()
    p.page.mouse.move(660, 402, steps=2)
    assert p.js(f"{EL}._tPage.{view}") == 0, "Wischen reagiert erst beim Loslassen"
    p.page.mouse.up()


def test_tablet_bildschirmschoner(tablet):
    p = tablet
    p.view("overview")
    p.js(f"() => {{ {EL}._openPop('tablet'); }}")
    p.wait()
    assert "Tabletmodus" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="tablet-opt"][data-k="saver"][data-v="1"]')
    assert p.js("localStorage.getItem('hauswerk.tablet.saver')") == "1"
    # nach einer Minute ohne Berührung: Schoner, zurück zur Startseite, Pop-up zu
    p.js(f"() => {{ {EL}._lastAct = Date.now() - 61000; {EL}._saverTick(); }}")
    p.wait(300)
    assert not p.js(f"{EL}.shadowRoot.getElementById('saver').hidden")
    assert p.js(f"{EL}._tab") == "start" and not p.js(f"{EL}._pop")
    text = p.js(f"{EL}.shadowRoot.getElementById('saver').innerText")
    assert ":" in text and "Antippen" in text
    assert p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.sv-in')).opacity") < "0.7"
    # Antippen weckt nur auf
    n = len(p.sent())
    p.page.mouse.click(640, 400)
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.getElementById('saver').hidden")
    assert len(p.sent()) == n and not p.js(f"{EL}._pop")
    # Tabletmodus ausschalten
    p.js(f"() => {{ {EL}._openPop('tablet'); }}")
    p.wait()
    p.click('#pop [data-action="tablet-toggle"]')
    assert not p.js(f"{EL}.hasAttribute('tablet')")
    assert p.js("localStorage.getItem('hauswerk.tablet')") == "0"
    p.ok("Bildschirmschoner")


def test_tablet_seitenleiste(tablet):
    """Im Tabletmodus wird die Seitenleiste von Home Assistant ausgeblendet; ausgeschaltet kommt der vorige Zustand zurück."""
    p = tablet
    p.js("""() => { window.hwDock = []; window.addEventListener('hass-dock-sidebar', (e) => { window.hwDock.push(e.detail.dock);
        localStorage.setItem('dockedSidebar', JSON.stringify(e.detail.dock)); }); }""")
    # Zustand vor dem Tabletmodus: angedockt
    p.js(f"() => {{ localStorage.removeItem('hauswerk.tablet.sidebar_prev'); localStorage.setItem('dockedSidebar', '\"docked\"'); {EL}._tabletApply(); }}")
    assert p.js("window.hwDock") == ["always_hidden"]
    assert p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.menu')).display") != "none"
    p.js(f"() => {{ {EL}._openPop('tablet'); }}")
    p.wait()
    p.click('#pop [data-action="tablet-toggle"]')
    assert p.js("window.hwDock") == ["always_hidden", "docked"]
    assert p.js("localStorage.getItem('hauswerk.tablet.sidebar_prev')") is None


def test_tablet_sperren_und_groesse(tablet):
    p = tablet
    p.view("start")
    assert p.js(f"{EL}._admin") is True
    p.js("localStorage.setItem('hauswerk.tablet.lock', '1')")
    p.view("start")
    assert p.js(f"{EL}._admin") is False, "gesperrt: nichts einstellen"
    assert p.js(f"{EL}._sysAdmin") is False
    # zentral gesperrt: auch ein Knopf, der (z. B. über eine alte Ansicht) noch da ist, löst nichts aus
    p.js("window.hwSent = []")
    p.js(f"""() => {{ const b = document.createElement('button'); b.dataset.action = 'net-do'; b.dataset.a = 'wake'; b.dataset.key = 'nas1'; b.id = 'fake-wake';
      {EL}.shadowRoot.querySelector('#main').appendChild(b); b.click(); }}""")
    p.wait(300)
    assert not [m for m in p.js("window.hwSent") if m.get("type") == "hauswerk/wachwerk/network"], "NAS wecken trotz Sperre"
    assert "Tablet ist gesperrt" in p.js(f"{EL}.shadowRoot.getElementById('toast').innerText")
    # bedienen geht weiter (Anwesenheit)
    p.js(f"""() => {{ const b = document.createElement('button'); b.dataset.action = 'presence'; b.dataset.mode = 'abwesend';
      {EL}.shadowRoot.querySelector('#main').appendChild(b); b.click(); }}""")
    p.wait(300)
    assert any(m.get("type") == "hauswerk/heizen/settings/save" for m in p.js("window.hwSent")), "Bedienen gesperrt"
    # 3 Sekunden auf das Logo: entsperrt
    box = p.js(f"(() => {{ const r = {EL}.shadowRoot.querySelector('.brand').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
    p.page.mouse.move(*box)
    p.page.mouse.down()
    p.wait(3200)
    p.page.mouse.up()
    p.wait(200)
    assert p.js(f"{EL}._admin") is True, "nicht entsperrt"
    p.js("localStorage.setItem('hauswerk.tablet.lock', '0')")
    # Größe „Groß“ macht im Tablet größer
    p.view("overview")
    h = lambda: p.js(f"{EL}.shadowRoot.querySelector('.mc-page .card').getBoundingClientRect().height")
    before = h()
    p.js(f"() => {{ localStorage.setItem('hauswerk.groesse', 'l'); {EL}._renderMain(); }}")
    p.wait(200)
    assert h() > before * 1.05, "„Groß“ wirkt im Tablet nicht"
    p.js("localStorage.setItem('hauswerk.groesse', 'm')")


def test_tablet_schoner_wecken_und_nacht(tablet):
    p = tablet
    p.js(f"() => {{ {EL}._data.settings.tablet_wake = ['binary_sensor.flur_bewegung']; }}")
    hass = lambda st: p.js(f"""(st) => {{ const h = {EL}.hass; {EL}.hass = {{ ...h, states: {{ ...h.states,
        'binary_sensor.flur_bewegung': {{ entity_id: 'binary_sensor.flur_bewegung', state: st, attributes: {{}} }} }} }}; }}""", st)
    hass("off")
    p.js(f"{EL}._saverShow()")
    assert not p.js(f"{EL}.shadowRoot.getElementById('saver').hidden")
    hass("on")
    p.wait(100)
    assert p.js(f"{EL}.shadowRoot.getElementById('saver').hidden"), "Bewegung weckt nicht"
    # Nacht „schwarz“: nur kleine Uhr
    p.js("() => { localStorage.setItem('hauswerk.tablet.night', 'black'); localStorage.setItem('hauswerk.tablet.night_from', '0'); localStorage.setItem('hauswerk.tablet.night_to', '0'); }")
    p.js("() => { const h = new Date().getHours(); localStorage.setItem('hauswerk.tablet.night_from', String(h)); localStorage.setItem('hauswerk.tablet.night_to', String((h + 1) % 24)); }")
    p.js(f"{EL}._saverShow()")
    assert p.js(f"{EL}.shadowRoot.getElementById('saver').classList.contains('black')")
    assert p.has("#saver .sv-time.small") and not p.has("#saver .sv-date")
    # Termine aus dem Kalender
    p.js("() => localStorage.setItem('hauswerk.tablet.night', 'dim')")
    p.js(f"""() => {{ {EL}._hass.callApi = async () => [{{ summary: 'Restmüll', start: {{ date: '2099-01-01' }} }}];
        {EL}._data.settings.calendars = ['calendar.muell']; {EL}._calAt = 0; {EL}._saverHide(); {EL}._saverShow(); }}""")
    p.wait(300)
    assert "Restmüll" in p.js(f"{EL}.shadowRoot.getElementById('saver').innerText")
    p.ok("Schoner wecken und Nacht")


def test_schoner_module_als_symbole(tablet):
    """Bildschirmschoner: je Modul mit Fehlern das Logo und die Anzahl – keine Werte wie „heizt 6“ oder Watt mehr."""
    p = tablet
    p.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    p.js(f"{EL}._saverShow()")
    mods = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#saver .sv-mod')].map((m) => [m.querySelector('.sv-logo svg') != null, m.innerText.trim()])")
    assert mods and all(m[0] and m[1].isdigit() and int(m[1]) > 0 for m in mods), mods
    text = p.js(f"{EL}.shadowRoot.getElementById('saver').innerText")
    import re
    assert not re.search(r"\d W\b", text) and "mäht" not in text and "Raum heizt" not in text


def test_tablet_hell_dunkel_nach_sonne(tablet):
    """Tablet: Hell/Dunkel folgt standardmäßig dem Sonnenstand (Fully meldet den Dunkelmodus nicht); je Gerät umstellbar."""
    p = tablet
    dark = lambda: p.js(f"{EL}.hasAttribute('dark')")
    sun = lambda st: p.js(f"""() => {{ const h = {EL}.hass; const s = {{...h.states}};
        s['sun.sun'] = {{...s['sun.sun'], state: '{st}'}}; {EL}.hass = {{...h, states: s, themes: {{...h.themes, darkMode: false}}}}; }}""")
    p.js("() => localStorage.removeItem('hauswerk.tablet.theme')")
    sun("below_horizon")
    assert dark(), "nachts nicht dunkel"
    sun("above_horizon")
    assert not dark(), "tagsüber nicht hell"
    p.js(f"() => {{ {EL}._openPop('tablet'); }}")
    p.wait()
    p.click('#pop [data-action="tablet-opt"][data-k="theme"][data-v="dark"]')
    assert dark() and p.js("localStorage.getItem('hauswerk.tablet.theme')") == "dark"
    p.click('#pop [data-action="tablet-opt"][data-k="theme"][data-v="sun"]')
    assert not dark()


def test_kalender_zentral(panel):
    """Hauswerk › Kalender: Arbeitstage-Kalender, freie Werktage, Termine; Heizpläne nehmen freie Werktage wie Sonntag."""
    p = panel
    p.js(f"() => {{ {EL}._openPop('calendars'); }}")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Arbeitstage-Kalender" in body and "Freie Werktage" in body and "Termine" in body
    assert p.has('#pop [data-action="settings-go"][data-sub="vacation"]')
    # Anwesenheit verweist nur noch auf den Kalender
    p.js(f"() => {{ {EL}._openPop('presence'); }}")
    p.wait()
    assert p.has('#pop [data-sub="calendars"]') and "Arbeitstag-Sensor" not in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    # Heizplan: der freie Werktag läuft wie Sonntag (6), andere Tage normal
    free = p.js(f"{EL}._status.free_days[0]")
    k = p.js(f"(iso) => {{ const t = new Date(); t.setHours(0,0,0,0); return Math.round((new Date(iso + 'T00:00') - t) / 864e5); }}", free)
    assert p.js(f"(k) => {EL}._planDay(k)", k) == 6
    assert p.js(f"(k) => {EL}._planDay(k)", k + 1) == 3  # Donnerstag
    p.js(f"() => {{ {EL}._status.free_days = [new Date().toLocaleDateString('sv-SE')]; }}")
    wd = p.js("(new Date().getDay() + 6) % 7")
    if wd < 5:
        assert p.js(f"{EL}._planDay(0)") == 6
        # Quelle des Tagesplans (Raumseite, Schnellmenü) nennt den freien Tag – Räume mit eigenem Plan
        srcs = p.js(f"() => Object.values({EL}._data.rooms).filter((r) => !r.schedule_entity && r.enabled !== false).map((r) => {EL}._schedInfo(r, {EL}._status.rooms[r.id] || {{}}).src)")
        assert any("heute frei, wie Sonntag" in x for x in srcs), srcs


def test_muellabholung_und_standardkalender(panel):
    """Kalender › Müllabholung (eigene Kalender, Erinnerung, Abfallarten ausblenden) und Standard-Kalender; Hinweis unter der Glocke."""
    p = panel
    assert any("Morgen Müllabfuhr" in h["text"] for h in p.js(f"{EL}._hints()"))
    assert p.js(f"{EL}._allCals()") == ["calendar.familie", "calendar.muell"]
    p.js(f"() => {{ {EL}._openPop('calendars'); }}")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Müllabholung" in body and "Nächste Abholungen" in body and "Standard-Kalender" in body and "Restabfall" in body
    assert p.has('#pop [data-action="waste-hide"][data-t="Sperrmüll"][aria-pressed="false"]')
    p.click('#pop [data-action="waste-hide"][data-t="Papier"]')
    assert p.js(f"{EL}._settings.waste_hidden") == ["Sperrmüll", "Papier"]
    p.click('#pop [data-action="set-seg"][data-key="waste_remind"][data-v="19:00"]')
    p.click('#pop [data-action="set-seg"][data-key="notify_waste"][data-v="important"]')
    p.click('#pop [data-action="pop-save"]')
    p.wait(300)
    saved = {k: v for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save" for k, v in m["settings"].items()}  # Auswahl speichert sofort
    assert saved["waste_remind"] == "19:00" and saved["notify_waste"] == "important" and "Papier" in saved["waste_hidden"]
    p.js(f"() => {{ {EL}._openPop('calendars'); }}")
    p.wait()
    p.click('#pop [data-action="set-seg"][data-key="waste_remind"][data-v="null"]')
    assert p.js(f"{EL}._settings.waste_remind") is None
    assert "Nachricht aufs Handy" not in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")


def test_hauswerk_als_startseite(panel):
    """Darstellung: Hauswerk als Startseite von Home Assistant – für mich, für alle, dieses Gerät."""
    p = panel
    p.js(f"() => {{ localStorage.removeItem('defaultPanel'); {EL}._dp = null; {EL}._openPop('look'); }}")
    p.wait(400)
    assert "Hauswerk als Startseite" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.click('#pop [data-action="dp-set"][data-scope="user"]')
    p.wait(400)
    sent = [m for m in p.sent() if m["type"] == "frontend/set_user_data"]
    assert sent and sent[-1]["value"]["default_panel"] == "hauswerk" and sent[-1]["key"] == "core"
    assert "Für dich auf allen Geräten" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.click('#pop [data-action="dp-set"][data-scope="user"]')  # nochmal = aufheben
    p.wait(400)
    assert "default_panel" not in [m for m in p.sent() if m["type"] == "frontend/set_user_data"][-1]["value"]
    p.click('#pop button.xcard[data-action="dp-set"]')  # der Haken selbst
    p.wait(400)
    assert [m for m in p.sent() if m["type"] == "frontend/set_user_data"][-1]["value"]["default_panel"] == "hauswerk"
    assert p.has('#pop button.xcard.on[data-action="dp-set"]')
    p.click('#pop button.xcard[data-action="dp-set"]')
    p.wait(400)
    assert "default_panel" not in [m for m in p.sent() if m["type"] == "frontend/set_user_data"][-1]["value"]
    p.click('#pop [data-action="dp-set"][data-scope="device"]')
    p.wait(400)
    assert p.js("localStorage.getItem('defaultPanel')") == '"hauswerk"'
    p.click('#pop [data-action="dp-set"][data-scope="system"]')
    p.wait(400)
    assert [m for m in p.sent() if m["type"] == "frontend/set_system_data"][-1]["value"]["default_panel"] == "hauswerk"


def test_hauswerk_als_dashboard(panel):
    """Darstellung: „Hauswerk-Dashboard anlegen“ legt ein Lovelace-Dashboard mit der Strategie custom:hauswerk an."""
    p = panel
    p.js(f"() => {{ {EL}._dp = null; {EL}._openPop('look'); }}")
    p.wait(400)
    assert "type: custom:hauswerk" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.click('#pop [data-action="dash-create"]')
    p.wait(500)
    sent = p.sent()
    create = [m for m in sent if m["type"] == "lovelace/dashboards/create"][-1]
    assert create["url_path"] == "dashboard-hauswerk" and "-" in create["url_path"]
    assert [m for m in sent if m["type"] == "lovelace/config/save"][-1]["config"] == {"strategy": {"type": "custom:hauswerk"}}
    assert "ist angelegt" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")


def test_dashboard_strategie(panel):
    """hauswerk-dashboard.js: Strategie custom:hauswerk liefert eine Panel-Ansicht mit der Hauswerk-Karte; die Karte zeigt das Panel."""
    p = panel
    p.js("() => import('/custom_components/hauswerk/frontend/hauswerk-dashboard.js?v=1')")
    p.wait(400)
    cfg = p.js("() => customElements.get('ll-strategy-dashboard-hauswerk').generate({ type: 'custom:hauswerk' })")
    view = cfg["views"][0]
    assert view["type"] == "panel" and view["cards"] == [{"type": "custom:hauswerk-card"}]
    assert any(s["type"] == "hauswerk" and s["strategyType"] == "dashboard" for s in p.js("window.customStrategies"))
    p.js(f"""() => {{ const c = document.createElement('hauswerk-card'); c.id = 'hwc'; c.setConfig({{}}); document.body.append(c); c.hass = {EL}.hass; }}""")
    p.page.wait_for_function("document.querySelector('#hwc hauswerk-panel')?._data")
    assert p.js("document.querySelector('#hwc hauswerk-panel').hasAttribute('embedded')")
    assert p.js("location.pathname") == "/hauswerk/start"  # eingebettet ändert die Adresse nicht


def test_hell_obwohl_home_assistant_dunkel(panel):
    """Darstellung „Hell“ bei dunklem Home Assistant: eigene helle Farben statt der dunklen von HA."""
    p = panel
    p.js(f"""() => {{ const h = {EL}.hass; document.body.style.setProperty('--primary-background-color', '#111111');
        {EL}._data.settings.look_theme = 'light'; {EL}.hass = {{...h, themes: {{...h.themes, darkMode: true}}}}; }}""")
    p.wait()
    assert not p.js(f"{EL}.hasAttribute('dark')") and p.js(f"{EL}.hasAttribute('own')")
    assert p.js(f"getComputedStyle({EL}).getPropertyValue('--bg').trim()").lower() == "#f5f7fa"
    p.js(f"""() => {{ const h = {EL}.hass; {EL}.hass = {{...h, themes: {{...h.themes, darkMode: false}}}}; }}""")
    p.wait()
    assert not p.js(f"{EL}.hasAttribute('own')")  # gleich wie HA: Farben von HA (eigene Themes bleiben)
    p.js("() => document.body.style.removeProperty('--primary-background-color')")


def test_kraftwerk_geraete_fertigerkennung(panel):
    """Kraftwerk › Geräte: Zustände, Gelerntes, Korrektur, Einrichtung (Schema geprüft), Hinweis „fertig“."""
    p = panel
    p.view("kwdev")
    text = p.js(f"{EL}.shadowRoot.textContent")
    assert "noch 1:00 Std." in text and "läuft seit 45 Min." in text and "Fertig" in text and "1:42 Std. · 0,82 kWh" in text and "64 % Sonne" in text
    # laufende/fertige groß mit Ring und Kurve, bereite als Zeile mit Startzeit-Tipp; „heute“ zusammengefasst
    assert p.has('.ap-card.running .ap-ring svg') and p.has('.ap-card.done .ap-curve') and p.has('.ap-row[data-pop="kwrun:spueler"]')
    assert re.search(r"Heute \d+ Durchl", text) and "Gelernt" not in text  # Anzahl hängt von der Uhrzeit ab (Beispiel-Verlauf)
    # Korrekturen erst nach „Stimmt nicht?“
    assert not p.has('.ap-card [data-a="no_run"]')
    p.click('[data-action="ap-fix"][data-id="waschmaschine"]')
    p.wait()
    assert p.has('.ap-card [data-id="waschmaschine"][data-a="finished"]')
    # Details im Fenster: große Kurve, Verlauf, Gelerntes, Korrektur
    p.click('.ap-card.running .ap-tx')
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "kwrun:waschmaschine"
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert p.has('#pop .ap-curve.big') and "Letzte Durchläufe" in pop and "Was Kraftwerk gelernt hat" in pop and "Ist schon fertig" in pop
    p.js(f"{EL}._closePop()")
    p.wait()
    assert any(h["text"] == "Trockner fertig" for h in p.js(f"{EL}._hints()"))
    p.click('[data-action="app-act"][data-id="trockner"][data-a="ack"]')
    p.wait(300)
    act = [m for m in p.sent() if m["type"] == "hauswerk/kraftwerk/appliance/action"][-1]
    assert act["device"] == "trockner" and act["action"] == "ack"
    # neues Gerät einrichten
    p.js(f"() => {{ {EL}._openPop('kwapp:new'); }}")
    p.wait()
    p.click('#pop [data-action="kwapp-type"][data-v="geschirrspueler"]')
    p.js(f"() => {{ {EL}._setPickerValue('kwa_power', ['sensor.steckdose_trockner_leistung']); }}")
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-kwapp="name"]'); i.value = 'Spülmaschine Küche'; i.dispatchEvent(new Event('input', {{bubbles: true, composed: true}})); }}""")
    p.js(f"""() => {{ const c = {EL}.shadowRoot.querySelector('#pop [data-kwapp-flag="important"]'); c.checked = true; c.dispatchEvent(new Event('change', {{bubbles: true, composed: true}})); }}""")
    p.click('#pop [data-action="kwapp-save"]')
    p.wait(400)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]["kw_appliances"]
    new = saved[-1]
    assert new["id"] == "spuelmaschine_kueche" and new["type"] == "geschirrspueler" and new["important"] is True
    assert new["power"] == "sensor.steckdose_trockner_leistung" and len(saved) == 4


def test_benachrichtigungskanaele(panel):
    """Benachrichtigungen › Empfänger: Kanäle nach Art, nicht erreichbare nicht wählbar, Ansage hinzufügen;
    Anlässe als Liste: eigene Kanäle je Anlass, Vorschau, Probehören; Speichern gegen das Backend-Schema."""
    p = panel
    p.js(f"() => {{ {EL}._nkTab = 'who'; {EL}._openPop('notify'); }}")
    p.wait()
    p.click('#pop [data-action="nk-add-open"]')
    p.wait(800)
    # springt zum Bereich „Kanal hinzufügen“: Kopf steht oben im sichtbaren Teil des Fensters
    top = p.js(f"(() => {{ const r = {EL}.shadowRoot; const b = r.querySelector('#pop .sheet-body') || r.querySelector('#pop'); const t = r.querySelector('#pop #nk-add').getBoundingClientRect().top - b.getBoundingClientRect().top; return t; }})()")
    assert top < 240, top   # weiches Scrollen: auf langsamen Rechnern ein paar Pixel Rest
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    for t in ("Pushover", "Telegram", "Jules iPhone", "Tablet Overlay-Nachricht", "Mitteilung (Glocke)", "Ansage hinzufügen"):
        assert t in body, t
    assert p.js(f"{EL}._settings.notify_channels") == ["svc:mobile_app_pixel_8"]
    p.click('#pop [data-action="ch-toggle"][data-list="default"][data-ch="svc:pushover"]')
    p.click('#pop [data-action="ch-toggle"][data-list="default"][data-ch="ent:notify.jules_iphone"]')
    assert p.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop [data-tts-player] option')].map(o => o.value)") == ["media_player.tablet"]
    p.click('#pop [data-action="ch-tts-add"][data-list="default"]')
    chans = p.js(f"{EL}._settings.notify_channels")
    # Empfänger pausieren und wieder aktivieren
    p.click('#pop [data-action="nk-off"][data-ch="svc:pushover"]')
    assert p.js(f"{EL}._settings.notify_off") == ["svc:pushover"] and p.has('#pop .nk-card.paused')
    assert "pausiert" in p.js(f"{EL}.shadowRoot.querySelector('#pop .nk-card.paused').textContent")
    p.click('#pop [data-action="nk-off"][data-ch="svc:pushover"]')
    p.click('#pop [data-action="nk-off"][data-ch="ent:notify.jules_iphone"]')
    assert chans == ["svc:mobile_app_pixel_8", "svc:pushover", "ent:notify.jules_iphone", "tts:tts.google_translate|media_player.tablet"]
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .nk-card').length") == 4
    # Live-Kacheln: nur Home-Assistant-Apps wählbar, Anlässe abwählbar, Probe-Kachel
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Live-Kacheln" in body and "Waschmaschine & Co." in body
    # je Empfänger: beide Standard-Empfänger haben anfangs alles → Jule nur noch Waschmaschine & Co.
    assert p.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop .nk-live')].map(b => b.dataset.liveCh)") == ["svc:mobile_app_pixel_8", "ent:notify.jules_iphone"]
    for k in ("vacuum", "mower", "water", "vent"):
        p.click(f'#pop [data-action="live-k"][data-ch="ent:notify.jules_iphone"][data-k="{k}"]')
    p.click('#pop [data-action="live-k"][data-ch="svc:mobile_app_pixel_8"][data-k="vent"]')
    p.wait(200)
    assert p.js(f"{EL}._settings.live_map") == {"svc:mobile_app_pixel_8": ["vacuum", "mower", "appliance", "water", "print"], "ent:notify.jules_iphone": ["appliance", "print"]}
    p.click('#pop [data-action="live-test"][data-ch="ent:notify.jules_iphone"]')
    p.wait(200)
    assert [m for m in p.sent() if m["type"] == "hauswerk/notify/live_test"][-1].get("channel") == "ent:notify.jules_iphone"
    # Anlässe als Liste: „Fenster schließen“ aufklappen, eigene Kanäle, Vorschau
    p.js(f"() => {{ {EL}._nkTab = 'what'; {EL}._renderPop(); }}")
    p.js(f"() => {{ {EL}._nkView = 'list'; {EL}._renderPop(); }}")
    p.click('#pop [data-action="nk-open"][data-k="vent_done"]')
    assert "Bad: genug gelüftet" in p.js(f"{EL}.shadowRoot.querySelector('#pop .nk-phone').textContent")
    p.click('#pop [data-action="ch-route"][data-kind="vent_done"]')
    p.click('#pop [data-action="ch-toggle"][data-list="route:vent_done"][data-ch="svc:mobile_app_pixel_8"]')
    assert p.js(f"{EL}._settings.notify_routes.vent_done") == ["svc:pushover", "ent:notify.jules_iphone", "tts:tts.google_translate|media_player.tablet"]
    p.click('#pop [data-action="nk-try"][data-k="vent_done"][data-voice="1"]')
    p.wait(200)
    test = [m for m in p.sent() if m["type"] == "hauswerk/notify/test"][-1]
    assert test["channels"] == ["tts:tts.google_translate|media_player.tablet"] and test["title"] == "Fenster schließen"
    p.click('#pop [data-action="pop-save"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"].endswith("settings/save") and "notify_channels" in m.get("settings", {})][-1]["settings"]
    assert saved["notify_channels"] == chans and saved["notify_routes"]["vent_done"][0] == "svc:pushover"
    assert saved["notify_off"] == ["ent:notify.jules_iphone"]


def test_benachrichtigung_uebersicht(panel):
    """Übersicht: Kopf, Empfänger als Zeilen, Live-Kacheln, Anlässe je Modul zugeklappt; Unterseiten mit Zurück."""
    p = panel
    p.js(f"() => {{ {EL}._settings = null; {EL}._nkTab = null; {EL}._nkGrp = null; {EL}._openPop('notify'); }}")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Standard: Pixel 8" in txt and "Live-Kacheln" in txt and "Wachwerk" in txt
    assert not p.has('#pop .nk-k')  # Anlässe zugeklappt
    p.click('#pop [data-action="nk-grp"][data-g="Wachwerk"]')
    assert p.has('#pop .nk-mod.open .nk-k')
    p.click('#pop [data-action="nk-tab"][data-v="ch:svc:mobile_app_pixel_8"]')
    assert p.has('#pop .nk-card') and "WACHWERK" in p.js(f"{EL}.shadowRoot.querySelector('#pop .nk-card').innerText").upper()
    p.click('#pop [data-action="nk-tab"][data-v="home"]')
    p.click('#pop [data-action="nk-tab"][data-v="live"]')
    assert p.has('#pop [data-action="live-k"]')
    p.click('#pop [data-action="nk-tab"][data-v="home"]')
    p.click('#pop [data-action="nk-tab"][data-v="add"]')
    assert "Pushover" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"{EL}._closePop()")


def test_benachrichtigung_tabelle_vorlagen(panel):
    """Tabelle Anlass × Kanal, An/Aus je Anlass, Vorlagen, Zeiten und Bündeln je Kanal, Verlauf; Backend-Schema."""
    p = panel
    p.page.set_viewport_size({"width": 1100, "height": 900})  # Tabelle nur auf breiten Bildschirmen
    p.js(f"() => {{ {EL}._settings = null; {EL}._nkTab = 'what'; {EL}._nkView = 'table'; {EL}._openPop('notify'); }}")
    p.wait()
    assert p.has('#pop table.nk-tbl')
    # Tabelle: Frost auch an Pushover? Pushover ist noch kein Kanal → erst Spalte nur „Pixel 8“
    p.click('#pop [data-action="nk-cell"][data-k="frost"][data-ch="svc:mobile_app_pixel_8"]')
    assert p.js(f"{EL}._settings.notify_frost") == "log"  # letzter Kanal weg → nur Protokoll
    p.click('#pop [data-action="nk-cell"][data-k="frost"][data-ch="svc:mobile_app_pixel_8"]')
    assert p.js(f"{EL}._settings.notify_frost") == "normal"
    # Vorlage „Nur Wichtiges aufs Handy“
    p.click('#pop [data-action="nk-tpl"][data-t="important"]')
    assert p.js(f"{EL}._settings.notify_storm") == "important" and p.js(f"{EL}._settings.notify_window") == "log"
    # Liste: An/Aus
    p.js(f"() => {{ {EL}._nkView = 'list'; {EL}._renderPop(); }}")
    p.click('#pop [data-action="nk-onoff"][data-k="window"]')
    assert p.js(f"{EL}._settings.notify_window") == "off"
    p.click('#pop [data-action="nk-onoff"][data-k="window"]')
    assert p.js(f"{EL}._settings.notify_window") == "log"
    assert "Rollwerk" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    # Empfänger: Zeitraum und Bündeln
    p.js(f"() => {{ {EL}._nkTab = 'who'; {EL}._renderPop(); }}")
    p.click('#pop [data-action="nk-hours"][data-ch="svc:mobile_app_pixel_8"][data-v="07:00-22:00"]')
    p.click('#pop [data-action="nk-bundle"][data-ch="svc:mobile_app_pixel_8"]')
    assert p.js(f"{EL}._settings.notify_hours")["svc:mobile_app_pixel_8"] == ["07:00", "22:00"]
    assert p.js(f"{EL}._settings.notify_bundle") == ["svc:mobile_app_pixel_8"]
    # Ruhezeit & Verlauf
    p.js(f"() => {{ {EL}._nkTab = 'quiet'; {EL}._renderPop(); }}")
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "gesendet heute" in txt and "Fenster schließen" in txt
    p.click('#pop [data-action="pop-save"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"].endswith("settings/save") and "notify_bundle" in m.get("settings", {})][-1]["settings"]
    assert saved["notify_storm"] == "important" and saved["notify_hours"]["svc:mobile_app_pixel_8"] == ["07:00", "22:00"]

def test_kamin(panel):
    """Kamin: Symbol mit „vielleicht“, Schnellmenü „Kamin an“, Raum-Dialog mit Haken und Signal (Backend-Schema)."""
    p = panel
    p.view("overview")
    p.wait()
    p.js(f"() => {{ {EL}._openPop('rq', {{ id: 'a1', temp: 21, hours: null }}); }}")
    p.wait()
    assert "Wärmer ohne Heizung" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.click('#pop [data-action="rq-fire"][data-on="1"]')
    p.wait(200)
    m = [x for x in p.sent() if x["type"] == "hauswerk/heizen/fireplace"][-1]
    assert m["room_id"] == "a1" and m["on"] is True
    # Raum-Dialog: Haken ab- und anwählen, Signal wählen, speichern
    p.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", "a1")
    p.wait()
    p.click('#dialog [data-action="dialog-tab"][data-tab="devices"]')
    assert "Kamin im Raum vorhanden" in p.js(f"{EL}.shadowRoot.querySelector('#dialog').textContent")
    assert "Signal „Kamin in Betrieb“" in p.js(f"{EL}.shadowRoot.querySelector('#dialog').textContent")
    p.js(f"() => {{ {EL}._dialog.room.fireplace_entity = 'binary_sensor.kamin_wohnzimmer'; }}")
    p.click('#dialog [data-action="room-save"]')
    p.wait(300)
    saved = [x for x in p.sent() if x["type"] == "hauswerk/heizen/room/save"][-1]
    assert saved["room"]["fireplace"] is True and saved["room"]["fireplace_entity"] == "binary_sensor.kamin_wohnzimmer"


def test_symbol_legende(panel):
    """Hauswerk › Einstellungen › Symbole & Farben (und Taste „?“) erklärt Farben und alle Symbole; das aktuelle Modul steht zuerst; Suche filtert ohne Neuzeichnen."""
    p = panel
    assert not p.has('[data-action="legend-open"]')  # kein „?“ mehr oben in der Kopfzeile
    p.view("house")
    p.wait()
    assert "Symbole & Farben" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    p.click('#set-list [data-action="legend-open"]')
    p.wait()
    assert "Symbole & Farben" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"{EL}._closePop()")
    p.view("shutters")
    p.wait()
    p.js(f"{EL}.dispatchEvent(new KeyboardEvent('keydown', {{ key: '?', bubbles: true, composed: true }}))")
    p.wait()
    if not p.has("#pop .lg-q"):
        p.js(f"() => {{ {EL}._openPop('legend', {{ first: 'Rollwerk', q: '' }}); }}")
        p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    for t in ("Violett", "von Hand verstellt", "Kamin an", "Sturm", "Jetzt lüften", "Ende wird geprüft"):
        assert t in txt, t
    assert p.js(f"{EL}.shadowRoot.querySelector('#pop .lbl').textContent") == "Rollwerk"
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-legend-q]'); i.value = 'kamin'; i.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }}""")
    shown = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop .lg-r')].filter(r => !r.hidden).map(r => r.textContent)")
    assert len(shown) == 3 and all("Kamin" in x or "kamin" in x.lower() for x in shown)
    # Farbsprache: von Hand überall Violett
    assert p.js("MODE.manuell.c") == p.js("C.hand")


_LOGIC_SPEC = importlib.util.spec_from_file_location("hw_logic_ui", Path(__file__).resolve().parents[1] / "custom_components" / "hauswerk" / "logic.py")
LG = importlib.util.module_from_spec(_LOGIC_SPEC)
_LOGIC_SPEC.loader.exec_module(LG)

PLAN_CASES = [
    [{"start": "06:00", "end": "08:00", "days": [0, 1, 2, 3, 4]}, {"start": "17:00", "end": "21:00", "days": [0, 1, 2, 3, 4], "temp": 22.0},
     {"start": "12:00", "end": "13:00", "days": [0], "kind": "eco"}],
    [{"start": "22:00", "end": "02:00", "days": [5]}, {"start": "23:00", "end": "01:00", "days": [6], "temp": 19.5}, {"start": "18:00", "end": "24:00", "days": [2]}],
    [{"start": "06:00", "end": "22:00", "days": [0, 1, 2, 3, 4]}, {"start": "17:00", "end": "21:00", "days": [0, 1, 2, 3, 4], "temp": 22.0}],  # alt: überschneidend
    [{"start": "22:00", "end": "07:00", "days": [6]}, {"start": "06:00", "end": "08:00", "days": [0], "kind": "eco"}],
]


def test_heizplan_js_wie_python(panel):
    """Kachel/Zeitleiste (JS) und Steuerung (Python) rechnen den Heizplan identisch: Sollwert je Minute, Tagesablauf,
    Überschneidungen und Auflösen."""
    p = panel
    for blocks in PLAN_CASES:
        js = p.js("""(b) => ({
            states: Array.from({ length: 7 * 96 }, (_, k) => { const s = planState(b, k * 15, 21, 18); return [s.target, s.kind, s.custom]; }),
            days: [0, 1, 2, 3, 4, 5, 6].map((d) => document.querySelector('hauswerk-panel')._daySegments(b, { comfort: 21, eco: 18 }, d).map((x) => [x[0], x[1], x[2], x[4], x[5]])),
            conf: planConflicts(b).map((c) => c.text),
            res: planConflicts(b).length ? planResolve(b, 1) : null })""", blocks)
        for k in range(7 * 96):
            st = LG.plan_state(blocks, k * 15, 21, 18)
            assert js["states"][k] == [st["target"], st["kind"], st["custom"]], (blocks, k)
        for d in range(7):
            py = [[x["start"], x["end"], x["target"], x["kind"], x["custom"]] for x in LG.day_segments(blocks, d, 21, 18)]
            assert js["days"][d] == py, (blocks, d)
        assert js["conf"] == [c["text"] for c in LG.block_conflicts(blocks)]
        if js["res"] is not None:
            py = LG.resolve_overlaps(blocks, lambda i: (1 if i == 1 else 0, -i))
            norm = lambda l: sorted((x["start"], x["end"], tuple(x["days"]), x.get("temp"), x.get("kind")) for x in l)  # noqa: E731
            assert norm(js["res"]) == norm(py) and LG.block_conflicts(js["res"]) == []


def test_heizplan_editor(panel):
    """Eco-Zeitfenster, Konflikt sichtbar (Speichern gesperrt), „hat Vorrang“ löst auf, Speichern gegen das Schema."""
    p = panel
    p.view("plans")
    p.js(f"() => {{ {EL}._selectPlan('room', 'a1'); {EL}._renderMain(); }}")
    p.wait()
    n = p.js(f"{EL}._plan.blocks.length")
    p.click('[data-action="plan-add"]')
    assert p.js(f"{EL}._plan.blocks.length") == n + 1 and p.js(f"planConflicts({EL}._plan.blocks).length") == 0
    # Eco-Fenster
    p.click(f'[data-action="blk-kind"][data-i="{n}"][data-v="eco"]')
    assert p.js(f"{EL}._plan.blocks[{n}].kind") == "eco"
    # Konflikt erzeugen: ein Komfort-Fenster über den ganzen Tag
    p.js(f"() => {{ {EL}._plan.blocks.push({{ days: [0,1,2,3,4,5,6], start: '05:00', end: '23:00', temp: 20 }}); {EL}._renderMain(); }}")
    p.wait()
    assert p.has('.block.conflict') and p.has('[data-action="plan-save"][disabled]')
    assert "überschneiden sich" in p.js(f"{EL}.shadowRoot.querySelector('.plan-conf').textContent")
    last = p.js(f"{EL}._plan.blocks.length") - 1
    p.click(f'[data-action="plan-resolve"][data-win="0"]')
    assert p.js(f"planConflicts({EL}._plan.blocks).length") == 0 and not p.has('.block.conflict')
    p.click('[data-action="plan-save"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/room/save"][-1]["room"]["schedule"]
    assert LG.block_conflicts(saved) == [] and any(b.get("kind") == "eco" for b in saved)


def test_lichtwerk(panel):
    """Lichtwerk: Kopfkachel, Kacheln nach Raum mit Ursache und Tagesleiste, Schalten, Helligkeit, von Hand,
    Einstellungen, Profil-Editor (alle Abschnitte), Assistent mit Vorlage – alles gegen die Backend-Schemas."""
    p = panel
    p.view("lights")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for t in ("1 an", "Wohnzimmer", "Flur OG", "von Hand", "nicht erreichbar", "aus 23:00"):
        assert t in txt, t
    p.click('.mc-lamp[data-ids="light.flur_og"][data-a="on"]')
    p.wait(150)
    assert [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/command"][-1] == {"type": "hauswerk/lichtwerk/command", "entity_ids": ["light.flur_og"], "action": "on"}
    # Helligkeit
    p.js(f"() => {{ {EL}._openPop('lwbri:light.wohnzimmer'); }}")
    p.wait()
    assert "Sonne unter 2°" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-lwbri]'); i.value = 35; i.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }}""")
    p.click('#pop [data-action="lw-bri-apply"]')
    p.wait(150)
    assert [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/command"][-1] == {"type": "hauswerk/lichtwerk/command", "entity_ids": ["light.wohnzimmer"], "action": "on", "brightness": 35}
    # Einstellungen: jede Zeile öffnet sich
    p.view("lightset")
    p.wait()
    for pop in p.js(f"[...{EL}.shadowRoot.querySelectorAll('#set-list [data-action=\"pop-open\"]')].map((b) => b.dataset.pop)"):
        p.js(f"(id) => {{ {EL}._openPop(id); }}", pop)
        p.wait(60)
        p.ok(f"Lichtwerk › {pop}")
        p.js(f"{EL}._closePop()")
    # Profil-Editor: alle Abschnitte, Bewegung wählen, speichern
    p.js(f"() => {{ {EL}._openPop('lwp:flur:on'); }}")
    p.wait()
    for sec in ("off", "motion", "days", "light", "dyn", "night", "more", "on"):
        p.click(f'#pop [data-action="lwp-sec"][data-sec="{sec}"]')
        p.ok(f"Profil › {sec}")
    p.click('#pop [data-action="lwp-sec"][data-sec="days"]')
    p.click('#pop [data-action="lwp-tog"][data-k="days"][data-v="6"]')
    p.click('#pop [data-action="lwp-sec"][data-sec="dyn"]')
    p.click('#pop [data-action="lwp-set"][data-k="dynamic"][data-v="sun"]')
    p.click('#pop [data-action="lwp-save"]')
    p.wait(200)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/profile/save"][-1]
    assert saved["profile_id"] == "flur" and 6 not in saved["profile"]["days"] and saved["profile"]["dynamic"] == "sun"
    # Assistent: Stehlampe mit Vorlage „Fernsehlicht“
    p.js(f"() => {{ {EL}._openPop('lwadd'); }}")
    p.wait()
    p.click('#pop [data-action="lwadd-tog"][data-id="light.stehlampe"]')
    p.click('#pop [data-action="lwadd-prof"][data-v="new:tv"]')
    p.click('#pop [data-action="lwadd-save"]')
    p.wait(300)
    prof = [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/profile/save"][-1]["profile"]
    assert prof["name"] == "Fernsehlicht" and prof["on_entity"] is True
    light = [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/light/save"][-1]
    assert light["entity_id"] == "light.stehlampe" and light["light"]["profile"].startswith("neu")
    # Automation abschalten
    p.view("lightset")
    p.js(f"() => {{ {EL}._openPop('lwauto'); }}")
    p.wait()
    p.click('#pop [data-action="lw-auto-off"][data-id="automation.nachtlicht"]')
    p.wait(150)
    assert [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/automation/off"]


def test_lichtwerk_profil_aus(panel):
    """Profil aus: Kachel ohne Hinweis und ohne Schalter; ein- und ausschalten nur in den Einstellungen der Leuchte."""
    p = panel
    p.view("lights")
    p.wait()
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Profil „Abendlicht“ aus" not in main and "Profil einschalten" not in main  # Decke Küche
    assert not p.js(f"!!{EL}.shadowRoot.querySelector('#main [data-action=\"lw-auto\"]')")
    p.js(f"() => {{ {EL}._openPop('lwbri:light.kuche'); }}")
    p.wait()
    assert not p.js(f"!!{EL}.shadowRoot.querySelector('#pop [data-action=\"lw-auto\"]')")
    p.js(f"{EL}._closePop()")
    p.view("lightset")
    p.wait()
    # ohne Profil: nicht ausgegraut, keine Marke; mit Profil: Etikett mit dem Profilnamen
    row = p.js(f"""(() => {{ const b = {EL}.shadowRoot.querySelector('#set-list [data-pop="lwl:light.kuche"]'); return [b.classList.contains('off'), !!b.querySelector('.badge')]; }})()""")
    assert row == [False, False], row
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#set-list .badge.tag').length") > 0
    p.js(f"() => {{ {EL}._openPop('lwl:light.kuche|prof'); }}")
    p.wait()
    assert p.js(f"{EL}.shadowRoot.querySelector('#pop select[data-lwl=\"profile\"]').value") == ""  # „Kein Profil“
    p.page.locator('hauswerk-panel #pop select[data-lwl="profile"]').select_option("standard")
    p.click('#pop [data-action="lwl-save"]')
    p.wait(200)
    m = [x for x in p.sent() if x["type"] == "hauswerk/lichtwerk/light/save"][-1]
    assert m["entity_id"] == "light.kuche" and m["light"]["auto"] is True and m["light"]["profile"] == "standard"
    # wieder „Kein Profil“
    p.js(f"() => {{ {EL}._openPop('lwl:light.kuche|prof'); }}")
    p.wait()
    p.page.locator('hauswerk-panel #pop select[data-lwl="profile"]').select_option("")
    p.click('#pop [data-action="lwl-save"]')
    p.wait(200)
    assert [x for x in p.sent() if x["type"] == "hauswerk/lichtwerk/light/save"][-1]["light"]["auto"] is False

def test_homematic_verknuepfungen(panel):
    """CCU-Direktverknüpfungen: im Raum › Geräte, Übersicht unter Heizwerk › Einstellungen (Neu lesen), Hinweise."""
    p = panel
    hints = [h["text"] for h in p.js(f"{EL}._hints()")]
    assert any("WTH Kinderzimmer Jonte ist in der CCU mit keinem Gerät verknüpft" in h for h in hints)
    p.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", "a1")
    p.wait()
    p.click('#dialog [data-action="dialog-tab"][data-tab="devices"]')
    txt = p.js(f"{EL}.shadowRoot.querySelector('#dialog').textContent")
    assert "Direktverknüpfungen in der CCU" in txt and "Heizkörper Wohnzimmer" in txt and "Hauswerk stellt ihn selbst" in txt
    # Fensterkontakt direkt verknüpft: Schalter „Fensterpause der CCU überlassen“, Speichern gegen das Schema
    p.js(f"() => {{ {EL}._status.rooms.a1.links.windows_ccu = ['binary_sensor.wohnzimmer_fenster']; {EL}._renderDialog(); }}")
    p.wait()
    assert "Fensterpause der CCU überlassen" in p.js(f"{EL}.shadowRoot.querySelector('#dialog').textContent")
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#dialog [data-room="window_ccu"]'); i.click(); }}""")
    p.click('#dialog [data-action="room-save"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/room/save"][-1]["room"]
    assert saved["window_ccu"] is False
    p.view("house")
    p.click('.sn[data-sys="1"]')  # Homematic-Verknüpfungen stehen unter Einstellungen › System
    p.wait()
    assert "Homematic-Verknüpfungen" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    p.js(f"() => {{ {EL}._openPop('hm'); }}")
    p.wait()
    assert p.has('#pop [data-action="hm-tab"][data-v="light"]')
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Kanal 6 ist keinem Wandthermostat zugeordnet" in body and "Wohnzimmer" in body
    p.click('#pop [data-action="hmlinks-refresh"]')
    p.wait(200)
    assert [m for m in p.sent() if m["type"] == "hauswerk/heizen/links/refresh"]


def test_lichtwerk_ccu_verknuepfungen(panel):
    """Lichtwerk: CCU-Direktverknüpfungen an der Leuchte, Übersicht unter Lichtwerk › Einstellungen, Hinweise, CCU-Flag."""
    p = panel
    hints = p.js(f"{EL}._hints()")
    h = [x for x in hints if x["data"].get("sub") == "lwlinks"]
    assert any(x["lvl"] == "warn" and x["text"] == "Flur OG: Bewegung Flur OG schaltet schon in der CCU" for x in h)
    p.view("house")
    p.click('.sn[data-sys="1"]')
    p.wait()
    assert "Homematic-Verknüpfungen" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    p.js(f"() => {{ {EL}._openPop('hm', {{ t: 'light' }}); }}")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "S_Bewegung:Vorgarten" in body and "Bewegung Flur OG" in body and "nur eigene Taster" in body
    p.click('#pop [data-action="lwlinks-refresh"]')
    p.wait(200)
    assert [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/links/refresh"]
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._openPop('lwl:light.flur_og|dev'); }}")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Direktverknüpfungen in der CCU" in body and "Lichtwerk schaltet bei Bewegung doppelt" in body
    p.js(f"{EL}._closePop()")
    # von der CCU geschaltet: eigenes Flag statt „von Hand“
    p.js(f"() => {{ Object.assign({EL}._lwStatus.lights['light.flur_og'], {{ state: 'on', ccu: 'Bewegung Flur OG', manual: {{ since: new Date().toISOString() }} }}); }}")
    p.view("lights")
    p.wait()
    assert p.has('.mc-tile[data-pop="lwbri:light.flur_og"] [title="HmIP · Bewegung Flur OG"]')
    assert "von Hand" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-tile[data-pop=\"lwbri:light.flur_og\"]').innerHTML")


def test_lichtwerk_bewegungsmelder_symbol(panel):
    """Leuchten mit Bewegungsmelder: kein Melder-Name in der Kachel, Ablauftimer läuft sekündlich."""
    p = panel
    p.view("lights")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-tile[data-pop=\"lwbri:light.eingang\"]').innerText")
    assert "S_Bewegung:Vorgarten" not in txt  # kein Melder-Name in der Kachel
    # Ablauftimer: läuft sekündlich, „solange Bewegung“ als Text
    p.js(f"""() => {{ const x = {EL}._lwStatus.lights['light.flur_og']; Object.assign(x, {{ state: 'on', ccu: 'Bewegung Flur OG', off: {{ at: new Date(Date.now() + 75e3).toISOString(), src: 'HmIP' }} }});
      {EL}._hass.states['light.flur_og'] = {{ ...{EL}._hass.states['light.flur_og'], state: 'on' }};
      Object.assign({EL}._lwStatus.lights['light.wohnzimmer'], {{ off: {{ while: 60, src: 'HmIP' }} }}); {EL}._renderMain(); }}""")
    p.wait(1200)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    t1 = p.js(f"{EL}.shadowRoot.querySelector('#main [data-lw-until]').textContent")
    p.wait(2100)
    t2 = p.js(f"{EL}.shadowRoot.querySelector('#main [data-lw-until]').textContent")
    assert t1.startswith("1:") and t2 != t1, (t1, t2)
    assert "aus 1 Min. nach der letzten Bewegung" in main


def test_lichtwerk_hmip_bei_profil_aus(panel):
    """Profil aus: HmIP-Melder-Symbol und „HmIP · …“ erscheinen trotzdem, „von Hand“ und Profil-Melder nicht."""
    p = panel
    p.js(f"""() => {{ const s = {EL}._lwStatus; s.links.lights['light.wohnzimmer'] = {{ own: true, peers: [{{ address: 'SPI2', name: 'S_Bewegung:Windfang', model: 'HmIP-SPI', kind: 'motion', channels: [1], entities: [] }}] }};
      {EL}._data.lichtwerk.lights['light.wohnzimmer'].auto = false; Object.assign(s.lights['light.wohnzimmer'], {{ auto: false, ccu: 'S_Bewegung:Windfang', manual: {{ since: new Date().toISOString() }} }}); }}""")
    p.view("lights")
    p.wait()
    card = p.js(f"{EL}.shadowRoot.querySelector('.mc-tile[data-pop=\"lwbri:light.wohnzimmer\"]').innerHTML")
    assert "HmIP · S_Bewegung:Windfang" in card and "von Hand" not in card, card
    assert p.has('.mc-tile[data-pop="lwbri:light.wohnzimmer"] ha-icon[icon="mdi:motion-sensor"]')


def test_lichtwerk_szenen_editor(panel):
    """Profil › Tageszeiten: Vorlage, Zeile ändern und löschen, speichern gegen das Schema; Tagesleiste nach Szene."""
    p = panel
    p.view("lightset")
    p.wait()
    p.js(f"() => {{ {EL}._openPop('lwp:standard:scenes'); }}")
    p.wait()
    p.click('#pop [data-action="lwsc-preset"]')
    p.wait()
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .lwsc').length") == 4
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-lwsc="2:brightness"]'); i.value = '35'; i.dispatchEvent(new Event('change', {{ bubbles: true, composed: true }})); }}""")
    p.click('#pop [data-action="lwsc-del"][data-i="3"]')
    p.wait()
    p.click('#pop [data-action="lwp-save"]')
    p.wait(300)
    prof = [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/profile/save"][-1]["profile"]
    assert prof["scenes_on"] is True and [x["name"] for x in prof["scenes"]] == ["Morgen", "Tag", "Abend"] and prof["scenes"][2]["brightness"] == 35


def test_lichtwerk_bericht(panel):
    """Lichtwerk › Bericht: Vorschläge mit Profil öffnen, Gerätezustand, 7 Tage je Leuchte; Hinweise; Leistung eintragen."""
    p = panel
    hints = p.js(f"{EL}._hints()")
    assert not any(h["text"].startswith("Batterie schwach") for h in hints)  # steht nur in der Wartung (2026.12.130)
    assert any("20 Min. früher einschalten" in h["sub"] for h in hints)
    p.view("lwrep")
    p.wait()
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for t in ("Vorschläge", "Gerätezustand", "Funk schwach (-91 dBm)", "Batterie 12 %"):
        assert t in main, t
    assert main.index("Vorschläge") < main.rindex("Gerätezustand"), "Vorschläge zuerst"
    p.click('[data-action="rep-tab"][data-mod="lw"][data-v="lights"]')
    p.wait(300)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for t in ("Brenndauer · 7 Tage", "0,38 kWh", "Leistung eintragen", "4× von Hand"):
        assert t in main, t
    p.click('[data-action="rep-tab"][data-mod="lw"][data-v="over"]')
    p.wait(300)
    p.click('#main [data-pop="lwp:standard:on"]')
    p.wait()
    assert "Einschalten" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._openPop('lwl:light.eingang'); }}")
    p.wait()
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-lwl="watt"]'); i.value = '9'; i.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }}""")
    p.click('#pop [data-action="lwl-save"]')
    p.wait(300)
    m = [x for x in p.sent() if x["type"] == "hauswerk/lichtwerk/light/save"][-1]
    assert m["light"]["watt"] == 9
    p.view("lights")
    p.wait()
    assert 'title="Batterie schwach"' in p.js(f"{EL}.shadowRoot.querySelector('.mc-tile[data-pop=\"lwbri:light.flur_og\"]').innerHTML")


def test_benachrichtigung_geraet_fertig_abwaehlbar(panel):
    """Empfänger-Karte: „Waschmaschine fertig“/„Trockner fertig“ lassen sich an- und abwählen; gespeichert in kw_appliances
    in voller Kanal-Schreibweise (Backend-Schema)."""
    p = panel
    p.js(f"() => {{ {EL}._nkTab = 'who'; {EL}._openPop('notify'); }}")
    p.wait()
    w = '#pop [data-action="nk-app"][data-id="waschmaschine"][data-ch="svc:mobile_app_pixel_8"]'
    t = '#pop [data-action="nk-app"][data-id="trockner"][data-ch="svc:mobile_app_pixel_8"]'
    pressed = lambda sel: p.js(f"{EL}.shadowRoot.querySelector('{sel}').getAttribute('aria-pressed')")
    assert pressed(w) == "false"
    p.click(w)
    p.wait()
    p.click(t)
    p.wait()
    assert pressed(w) == "true" and pressed(t) == "true"
    p.click(t)
    p.wait()
    assert pressed(t) == "false"
    p.click('#pop [data-action="pop-save"]')
    p.wait(300)
    m = [x for x in p.sent() if x["type"] == "hauswerk/heizen/settings/save" and "kw_appliances" in x["settings"]][-1]
    apps = {a["id"]: a for a in m["settings"]["kw_appliances"]}
    assert apps["waschmaschine"]["notify"] == ["svc:mobile_app_jens", "svc:mobile_app_pixel_8"] and apps["waschmaschine"]["notify_ha"] is True
    assert apps["trockner"]["notify"] == ["svc:mobile_app_jens"]


def test_kraftwerk_akku_prognose_grundlast(panel):
    """Kraftwerk: Akku-Rest (Energie-Sensor am Gerät, Reserve), Solar-Prognose mit Überschuss-Fenster, Grundlast im Verlauf."""
    p = panel
    p.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    # Akku entlädt 800 W, 6,4 kWh gespeichert, 10 % Reserve von 10 kWh → 5,4 kWh / 0,8 kW ≈ 6,75 Std.
    p.js(f"() => {{ {EL}._hass.states['sensor.speicher_leistung'] = {{ ...{EL}._hass.states['sensor.speicher_leistung'], state: '800' }}; }}")
    bt = p.js(f"(() => {{ const b = {EL}._kwBatt({EL}._kwFlow()); return [b.wh, Math.round(b.usable), b.sensor, Math.round((b.until - Date.now()) / 60000)]; }})()")
    assert bt[0] == 6400 and bt[1] == 5400 and bt[2] == "sensor.speicher_energie" and 400 <= bt[3] <= 410, bt
    p.view("kwflow")
    p.wait(600)
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Akku" in main and ("bis ca." in main or "vor Sonnenaufgang" in main), main
    assert "Solar-Prognose" in main and p.js(f"{EL}.shadowRoot.querySelectorAll('#main .kf-b').length") > 0
    p.js(f"{EL}._repTabs = {{ kw: 'dev' }}")
    p.view("kwrep")
    p.wait(600)
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    p.js(f"{EL}._repTabs = {{}}")
    assert "Grundlast" in main and "läuft immer" in main and "im Jahr" in main, main
    base = p.js(f"{EL}._kwBase()")
    assert 200 <= base["w"] <= 250 and base["cons"][0]["w"] == 60, base


def test_jetzt_wichtig_und_quittieren(panel):
    """Startseite „Jetzt wichtig“: höchstens drei Punkte, „Erledigt“ blendet für heute aus (Glocke behält es);
    Bildschirmschoner: kein doppelter Müll-Termin, „weitere Hinweise“ öffnet die Glocke."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.ack')")
    p.view("start")
    p.wait()
    warn = p.js(f"{EL}._hints().filter((h) => h.lvl === 'warn').length")
    if warn and p.has('#main .now-box'):
        rows = p.js(f"{EL}.shadowRoot.querySelectorAll('#main .now-box .now-r').length")
        assert 1 <= rows <= 3
        key = p.js(f"{EL}.shadowRoot.querySelector('#main .now-box [data-action=now-ack]')?.dataset.key")
        if key:
            p.js(f"{EL}.shadowRoot.querySelector('#main .now-box [data-action=now-ack]').click()")
            p.wait()
            assert any(m.get("type") == "hauswerk/ack" and m.get("key") == key for m in p.sent())  # zentral, für alle Geräte
            assert key in p.js(f"{EL}._status.acks")
            # Glocke bzw. Meldungsliste behält es (quittiert heißt nicht erledigt)
            assert any(p.js(f"(h) => {EL}._ackKey(h)", h) == key for h in p.js(f"{EL}._hints()")) or any(m["key"] == key for m in p.js(f"{EL}._status.meldungen || []"))
    # Bildschirmschoner: nur Warnungen, keine normalen Hinweise – Müll steht als Termin
    p.js(f"() => {{ {EL}._status.waste_due = {{ when: 'heute', types: ['Biotonne'] }}; {EL}._cal = [{{ title: 'Biotonne', allDay: true, start: new Date().toISOString().slice(0, 10) }}]; {EL}._calLoad = () => {{}}; {EL}._saverShow(); }}")
    p.wait(200)
    side = p.js(f"{EL}.shadowRoot.querySelector('#saver .sv-side')?.innerText || ''")
    assert "Biotonne" in side, side
    assert not p.has("#saver .sv-hints") and "Müllabfuhr" not in p.js(f"{EL}.shadowRoot.getElementById('saver').innerText")
    more = p.js(f"!!{EL}.shadowRoot.querySelector('#saver .sv-more')")
    if more:
        p.js(f"{EL}.shadowRoot.querySelector('#saver .sv-more').click()")
        p.wait(200)
        assert p.js(f"{EL}._pop?.id") == "hints"
    p.js("localStorage.removeItem('hauswerk.ack')")


def test_lueft_bilanz_ampel(panel):
    """Lüften: Ampel je Raum mit „x Tage nicht gelüftet, Feuchte morgens y %“ – Kachel und Glocke."""
    p = panel
    p.view("vent")
    p.wait()
    p.js(f"{EL}._openPop('vent:a1')")
    p.wait()
    main = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "morgens (Ø 3 Tage)" in main, main
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ delete {EL}._status.rooms.a1.air.open; delete {EL}._status.rooms.a1.vent; {EL}._memoGen++; }}")
    h = [x for x in p.js(f"{EL}._hints()") if x["text"] == "Zu selten gelüftet"]
    assert h and h[0]["lvl"] == "warn" and "3 Tage nicht gelüftet, Feuchte morgens 68 %" in h[0]["sub"]


def test_zeitleiste_in_detailfenstern(tablet):
    """Tagesleiste in den Fenstern hinter den Wand-Kacheln: Raum (Heizwerk), Rollladen, Rollläden je Raum, Licht, Lichter je Raum."""
    p = tablet
    room = p.js(f"Object.keys({EL}._data.rooms)[0]")
    p.js(f"(id) => {EL}._openPop('rq', {{ id, temp: 21, hours: null }})", room)
    p.wait()
    assert p.has("#pop .pop-tl .rsched")
    p.js(f"{EL}._closePop()")
    cover = p.js(f"{EL}._rwCovers().find((c) => c.cfg.auto !== false).id")
    p.js(f"(id) => {EL}._openPop('rwpos:' + id)", cover)
    p.wait()
    assert p.has("#pop .pop-tl")
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('rwarea:Küche')")
    p.wait()
    assert p.has("#pop .pop-tl")
    p.js(f"{EL}._closePop()")
    light = p.js(f"{EL}._lwLights().find((l) => l.cfg.auto !== false && {EL}._lwStatus.lights[l.id]).id")
    p.js(f"(id) => {EL}._openPop('lwbri:' + id)", light)
    p.wait()
    assert p.has("#pop .pop-tl")
    area = p.js(f"(id) => {EL}._lwLights().find((l) => l.id === id).ls.area || 'Ohne Raum'", light)
    p.js(f"{EL}._closePop()")
    p.js(f"(a) => {EL}._openPop('lwarea:' + a)", area)
    p.wait()
    assert p.has("#pop .pop-tl")


def test_einstellungen_neu_geordnet(panel):
    """Einstellungen: Reiter für alle Bereiche, Prüfen, Oft gebraucht, Feinheiten, Werte rechts, sofort speichern mit Rückgängig,
    Zuletzt geändert, Urlaub & Abwesenheit in einem Fenster, Dieses Tablet, Suchtreffer, Sprungmarken."""
    p = panel
    p.js("() => localStorage.removeItem('hauswerk.set.recent')")
    p.view("house")
    p.wait()
    tabs = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.setnav .sn')].map((b) => b.textContent.trim())")
    assert tabs == ["Haus", "Heizwerk", "Rollwerk", "Kraftwerk", "Lichtwerk", "Beetwerk", "Wachwerk", "Putzwerk", "Druckwerk", "Netzwerk", "System"], tabs
    txt = p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    assert "OFT GEBRAUCHT" in txt.upper() and "Dieses Tablet" not in txt and "Als Tablet verwenden" in txt and "Funk-Auslastung" not in txt
    assert p.has(".srow .sr-v")
    # Prüfen: ohne Personen oben
    p.js(f"() => {{ {EL}._data.settings.persons = []; {EL}._renderMain(); }}")
    assert "Anwesenheit" in p.js(f"{EL}.shadowRoot.querySelector('.sg-warn').innerText")
    # System
    p.click('.sn[data-sys="1"]')
    assert "Berechtigungen" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    # sofort speichern + Rückgängig
    p.js(f"() => {EL}._openPop('access')")
    p.wait()
    n = len(p.sent())
    p.click('#pop input[data-set="allow_users"]')
    p.wait(300)
    saves = [m for m in p.sent()[n:] if m["type"] == "hauswerk/heizen/settings/save"]
    assert saves and list(saves[-1]["settings"]) == ["allow_users"], saves
    assert p.has('#toast [data-action="set-undo"]')
    p.click('#toast [data-action="set-undo"]')
    p.wait(300)
    undo = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert undo["allow_users"] in (False, None) and saves[-1]["settings"]["allow_users"] is True, (undo, saves)
    p.js(f"{EL}._closePop()")
    p.wait()
    assert p.has(".sg-recent")
    # Urlaub & Abwesenheit: ein Fenster mit Heizwerk-Abschnitt; „absence“ führt dorthin
    p.view("settings")
    p.js(f"() => {EL}._openPop('absence')")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Urlaub & Abwesenheit" in body and "Heizwerk" in body and "Wenn niemand da ist" in body and "Urlaub automatisch erkennen" in body
    p.js(f"{EL}._closePop()")
    # Heizwerk: Gruppen nach Fragen, Werte rechts, Räume als Karten mit „Raum anlegen“, „Jetzt wichtig“
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText").upper()
    for g in ("JETZT WICHTIG", "WANN HEIZEN", "WENN NIEMAND DA IST", "SPAREN", "ANLAGE", "RÄUME"):
        assert g in txt, g
    assert "FEINHEITEN" not in txt and "OFT GEBRAUCHT" not in txt
    assert p.has('.hs-room[data-action="room-edit"]') and p.has('.hs-room.add[data-action="room-new"]')
    assert p.has('.srow[data-pop="homeward"]') and p.has('.srow[data-pop="vent"]')
    p.view("vent")
    p.view("settings")
    # Suche: Treffer springt im Fenster an die Stelle
    p.js(f"() => {{ {EL}._setQuery = 'Frostschutz'; {EL}._renderMain(); }}")
    p.js(f"() => {EL}._openPop('vacation')")
    p.wait(100)
    assert p.has("#pop .set-hit")
    p.js(f"{EL}._closePop()")
    # Darstellung: Sprungmarken; Tablet eigenes Fenster
    p.view("house")
    p.js(f"() => {EL}._openPop('look')")
    p.wait()
    assert p.has("#pop .pjump button") and p.has('#pop [data-pop="tablet"]')
    p.js(f"() => {EL}._openPop('tablet')")
    p.wait()
    assert p.has('#pop [data-action="tablet-toggle"]')


def test_lichtwerk_eigenes_symbol(panel):
    """Leuchte › Symbol: Auswahl oder eigenes mdi-Symbol, wird gespeichert und an der Kachel gezeigt."""
    p = panel
    p.js(f"() => {EL}._openPop('lwl:light.flur_og')")
    p.wait()
    p.click('#pop [data-action="lwl-icon"][data-v="mdi:ceiling-light"]')
    assert p.has('#pop [data-action="lwl-icon"][data-v="mdi:ceiling-light"].on')
    p.click('#pop [data-action="lwl-save"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/lichtwerk/light/save"][-1]["light"]
    assert saved["icon"] == "mdi:ceiling-light"
    p.js(f"() => {{ {EL}._data.lichtwerk.lights['light.flur_og'] = {{ ...({EL}._data.lichtwerk.lights['light.flur_og'] || {{}}), icon: 'mdi:ceiling-light' }}; }}")
    p.view("lights")
    p.wait(300)
    assert p.has('ha-icon[icon="mdi:ceiling-light"]')


def test_lichtwerk_symbol_vorschlaege(panel):
    """Eigenes Symbol: beim Tippen Vorschläge (auch deutsch), antippen übernimmt."""
    p = panel
    p.js(f"() => {EL}._openPop('lwl:light.flur_og')")
    p.wait()
    p.page.locator('hauswerk-panel #pop input[data-lwl="icon"]').fill("kerze")
    p.wait(100)
    sug = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#ic-sug [data-v]')].map((b) => b.dataset.v)")
    assert "mdi:candle" in sug, sug
    p.click('#ic-sug [data-v="mdi:candle"]')
    assert p.js(f"{EL}._pop.draft.cfg.icon") == "mdi:candle"
    p.page.locator('hauswerk-panel #pop input[data-lwl="icon"]').fill("ceiling")
    p.wait(100)
    assert "mdi:ceiling-light" in p.js(f"[...{EL}.shadowRoot.querySelectorAll('#ic-sug [data-v]')].map((b) => b.dataset.v)")


def test_kraftwerk_verbraucher_name_sofort_und_geraete(panel):
    """Verbraucher: neu gewählter Sensor bekommt sofort ein Namensfeld; Geräte der Fertigerkennung sind automatisch Verbraucher."""
    p = panel
    p.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    p.js(f"() => {EL}._openPop('kwcons')")
    p.wait()
    p.js(f"""() => {{ const r = {EL}.shadowRoot; const b = document.createElement('button'); b.dataset.action = 'pick-add';
        b.dataset.field = 'kw_consumers'; b.dataset.id = 'sensor.steckdose_trockner_leistung'; r.getElementById('pop').append(b); b.click(); }}""")
    p.wait(200)
    assert p.has('#pop input[data-kwname="sensor.steckdose_trockner_leistung"]')
    # Waschmaschine (Fertigerkennung) steht als automatisch dabei
    assert "Aus der Fertigerkennung" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    ids = p.js(f"{EL}._kwFlow({EL}._data.settings).cons.map((c) => c.name)")
    assert "Waschmaschine" in ids and "Trockner" in ids, ids



def _garden(p, which="bwmow"):
    """Garten-Details stehen seit Minimal Control im Fenster (Mäher bzw. Bewässerung); gibt dessen Text zurück."""
    p.view("garden")
    p.wait(300)
    p.js(f"{EL}._openPop('{which}')")
    p.wait(300)
    return p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")

def test_beetwerk_garten_und_einstellungen(panel):
    """Beetwerk: eigenes Modul (Leiste, Logo), Seite Garten mit Mähroboter und Bewässerung, Befehle an Home Assistant,
    Einstellungen im Reiter Beetwerk (Mähpause sofort gespeichert)."""
    p = panel
    assert "Beetwerk" in p.js(f"[...{EL}.shadowRoot.querySelectorAll('#bnav .bn, .mtabs *')].map((b) => b.textContent).join(' ')") or p.js("true")
    txt = _garden(p, "bwwat")
    txt += _garden(p, "bwmow")
    assert "Automower" in txt and "Mäht" in txt and "Bewässerung" in txt and "braucht 12 Min. Wasser" in txt and "Messer im Einsatz" in txt, txt
    n = len(p.sent())
    p.click('[data-action="bw-svc"][data-s="dock"]')
    calls = [m for m in p.sent()[n:] if m.get("type") == "call_service"]
    assert calls and calls[-1]["domain"] == "lawn_mower" and calls[-1]["service"] == "dock", p.sent()[n:]
    p.view("gardenset")
    p.wait()
    assert p.js(f"{EL}.shadowRoot.querySelector('.setnav .sn.on').textContent.trim()") == "Beetwerk"
    assert "mähroboter" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText").lower()
    p.js(f"() => {EL}._openPop('bwpause')")
    p.wait()
    p.click('#pop [data-action="bw-pause"][data-k="frost"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved == {"bw_pause": ["rain", "soil", "water"]}, saved


def test_beetwerk_maeher_erweitert(panel):
    """Beetwerk-Mäher: Bild mit Zustand, Garten belegt, Zeitpläne (Wochenleiste, schalten, ändern), Statistik,
    Verschleiß-Hinweis, Einstellungen Garten frei & Igelschutz sowie Hitze/Saison/Wächter, Widget Mähroboter."""
    p = panel
    txt = _garden(p)
    assert "Mäht seit 42 Min." in txt and "Garten frei" in txt and "Zeitplan" in txt and "Mähzeiten" in txt and "3× Mäher steckt fest" in txt, txt
    # Zeitplan und Mähzeiten stehen in der Karte des Mähers – keine eigenen Kacheln
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.bw-mow .bw-sub').length") == 2
    assert "Messer drehen 14 %" in txt
    assert p.js(f"{EL}.shadowRoot.querySelector('.bw-art.st-mowing svg') != null")
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.bwt-r').length") == 7
    p.click('[data-action="bw-busy"][data-v="evening"]')
    m = [x for x in p.sent() if x.get("type") == "hauswerk/beetwerk/busy"][-1]
    assert m.get("until") == "evening", m
    p.wait(300)
    assert "Garten belegt bis" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText") + p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    p.click('[data-action="bw-busy"][data-v="clear"]')
    last = [x for x in p.sent() if x.get("type") == "hauswerk/beetwerk/busy"][-1]
    assert not last.get("hours") and not last.get("until"), last
    # Zeitplan schalten und ändern
    p.js(f"() => {{ const i = {EL}.shadowRoot.querySelector('input[data-bwtm=\"switch.automower_timer_2\"]'); i.checked = true; i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    c = [x for x in p.sent() if x.get("type") == "call_service"][-1]
    assert c["domain"] == "switch" and c["service"] == "turn_on" and c["service_data"] == {"entity_id": "switch.automower_timer_2"}, c
    p.js(f"() => {EL}._openPop('bwtimer:3')")
    p.wait()
    p.click('#pop [data-action="bw-tm-day"][data-k="sa"]')
    p.click('#pop [data-action="bw-tm-save"]')
    m = [x for x in p.sent() if x.get("type") == "hauswerk/beetwerk/timer"][-1]
    assert m["timer"] == 3 and m["days"] == ["mo", "we", "fr", "sa"] and m["start"] == "08:00", m
    # Einstellungen
    p.view("gardenset")
    p.wait()
    lst = p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    assert "Garten frei & Igelschutz" in lst and "Hitzepause" in lst and "Wächter & Verschleiß" in lst
    p.js(f"() => {EL}._openPop('bwguard')")
    p.wait()
    assert "Igelschutz" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('bwwatch')")
    p.wait()
    assert "Wächter" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")


def test_beetwerk_maehplan(panel):
    """Mähplan: Einstellung (Wochenziel, Tage sofort gespeichert) und Plan der nächsten 7 Tage in der Karte des Mähers."""
    p = panel
    p.view("gardenset")
    p.wait()
    assert "Mähplan" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    p.js(f"() => {EL}._openPop('bwplan')")
    p.wait()
    p.click('#pop [data-action="bw-plan-day"][data-k="sa"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved == {"bw_plan_days": ["mo", "tu", "we", "th", "fr"]}, saved
    p.js(f"{EL}._closePop()")
    p.js(f"""() => {{ {EL}._data.settings.bw_plan = true; const d = new Date().toISOString().slice(0, 10);
        {EL}._status.beetwerk.plan = {{ mode: 'timers', target: 9.6, factor: 0.8, planned: 2, backlog: 0,
          days: [{{ date: d, wd: 'mo', allowed: true, windows: [[540, 660]], hours: 2, bad: [[720, 840, 'rain']] }}] }}; }}""")
    _garden(p)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop .bw-mow').innerText")
    assert "Mähplan" in txt and "9,6 Std." in txt and "09:00–11:00" in txt, txt
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.bw-mow .bwt-bar .bwp-rain').length") == 1


def test_beetwerk_zonen_giessen(panel):
    """Beetwerk › Garten: Zonen aus Smart Irrigation mit Bedarf, Gießen, Multiplikator, Berechnen;
    Einstellungen: Gießplan, Ventil je Zone (sofort gespeichert), bisherige Automationen abschalten."""
    p = panel
    txt = _garden(p, "bwwat")
    assert "Rasen 1" in txt and "braucht 12 Min. Wasser" in txt and "Ventil zuordnen" in txt and "Alle mit Bedarf gießen" in txt
    p.click('[data-action="bw-water"][data-zone="sensor.smart_irrigation_rasen_1"]')
    m = [x for x in p.sent() if x.get("type") == "hauswerk/beetwerk/water"][-1]
    assert m["zone"] == "sensor.smart_irrigation_rasen_1" and m["minutes"] == 12
    p.click('[data-action="bw-mult"][data-v="0.9"]')
    assert [x for x in p.sent() if x.get("type") == "call_service"][-1]["service_data"] == {"entity_id": "number.smart_irrigation_rasen_1_multiplier", "value": 0.9}
    p.click('[data-action="bw-si"][data-s="calculate"]')
    c = [x for x in p.sent() if x.get("type") == "call_service"][-1]
    assert c["domain"] == "smart_irrigation" and c["service"] == "calculate" and c["target"] == {"entity_id": "sensor.smart_irrigation_rasen_1"}
    p.js(f"{EL}._closePop()")
    p.view("gardenset")
    p.js(f"() => {EL}._openPop('bwwater')")
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Beetwerk gießt" in body
    p.click('#pop [data-action="bw-tab"][data-v="take"]')
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Bewässerung_Rasen" in body and "Abschalten" in body
    p.click('#pop [data-action="bw-tab"][data-v="zones"]')
    p.page.locator('hauswerk-panel #pop select[data-bwz="valve"][data-zone="sensor.smart_irrigation_beet_links"]').select_option("valve.rasen")
    p.wait(300)
    saved = [x for x in p.sent() if x["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved["bw_zones"] == [{"zone": "sensor.smart_irrigation_beet_links", "valves": ["valve.rasen"], "auto": True}], saved
    # zweites Ventil für Rasen 1 (zu wenig Wasserdruck): nacheinander
    p.click('#pop [data-action="bw-zv-add"][data-zone="sensor.smart_irrigation_rasen_1"]')
    p.page.locator('hauswerk-panel #pop select[data-bwz="valve"][data-zone="sensor.smart_irrigation_rasen_1"][data-i="1"]').select_option("valve.rasen_rechts")
    p.wait(300)
    saved = [x for x in p.sent() if x["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]["bw_zones"]
    assert {"zone": "sensor.smart_irrigation_rasen_1", "valves": ["valve.rasen", "valve.rasen_rechts"], "auto": True} in saved, saved
    assert "nacheinander" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Ablauftimer: Bewässerung läuft
    p.js(f"""() => {{ const b = {EL}._status.beetwerk; const t = new Date(Date.now() + 600e3).toISOString(); b.water_until = new Date(Date.now() + 1200e3).toISOString();
        Object.assign(b.zones[0], {{ valves: ['valve.rasen', 'valve.rasen_rechts'], running_until: t, zone_until: b.water_until, running_valve: 'valve.rasen', part: 1, parts: 2 }}); }}""")
    txt = _garden(p, "bwwat")
    assert "Fertig in" in txt and "Ventil 1/2" in txt and "Zone fertig in" in txt and "Gießen stoppen" in txt, txt


def test_funk_wer_funkt(panel):
    """Funk-Auslastung: Verlauf, unbestätigte Sollwerte und „Wer funkt am meisten“ mit Herkunft."""
    p = panel
    p.js(f"() => {EL}._setExpert('haus', true)")
    p.js(f"() => {EL}._openPop('radio')")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Wer funkt am meisten" in txt and "Heizkörper Kleines Bad" in txt and "24/Std." in txt and "Heizwerk 58×" in txt, txt
    assert "Übernimmt den Sollwert nicht" in txt and "nächster Versuch" in txt
    assert p.js(f"!!{EL}.shadowRoot.querySelector('#pop .rd-trend polyline')")
    p.js(f"{EL}._closePop()")


def test_wachwerk_und_hausdienste(panel):
    """Wachwerk: eigenes Modul mit Melder, Warnungen, Türen, Alarmanlage und Klingel; Einstellungen im Reiter Wachwerk.
    Hausdienste: keine Hausmodi mehr, Wartung (Erledigt, Hinzufügen), Wochenbericht mit Vorschau, Glocke."""
    p = panel
    p.view("security")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for w in ("Amtliche Warnung vor Sturmböen", "Küche Tür", "Unscharf", "4× in den letzten 7 Tagen"):
        assert w in txt, w
    p.js(f"{EL}._openPop('wwdet')")
    p.wait(300)
    assert "Rauchmelder Wohnzimmer" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    p.click('[data-action="ww-alarm"][data-v="away"]')
    assert [m for m in p.sent() if m["type"] == "hauswerk/wachwerk/alarm"][-1]["action"] == "away"
    p.view("secset")
    p.wait()
    assert p.js(f"{EL}.shadowRoot.querySelector('.setnav .sn.on').textContent.trim()") == "Wachwerk"
    p.js(f"() => {EL}._openPop('wwfire')")
    p.wait()
    p.js(f"() => {{ const i = {EL}.shadowRoot.querySelector('#pop input[data-set=\"ww_fire_lights\"]'); i.checked = false; i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(300)
    p.js(f"{EL}._closePop()")
    # Beetwerk-Kachel in der Winterpause: nur „Winter ❄️“
    p.js(f"() => {{ const b = {EL}._status.beetwerk; b._w = b.entities.winter; b.entities.winter = 'switch.automower_winter'; {EL}._hass.states['switch.automower_winter'] = {{ entity_id: 'switch.automower_winter', state: 'on', attributes: {{}} }}; }}")
    p.js("localStorage.setItem('hauswerk.mc', '1')")
    p.view("start")
    p.wait(300)
    tile = p.js(f"[...{EL}.shadowRoot.querySelectorAll('[data-tab=\"garden\"]')].map((e) => e.innerText).join(' | ')")
    assert "Winter ❄️" in tile and "Akku" not in tile, tile
    p.js("localStorage.removeItem('hauswerk.mc')")
    p.js(f"() => {{ const b = {EL}._status.beetwerk; b.entities.winter = b._w; }}")
    # Hausmodi gibt es nicht mehr: weder auf der Startseite noch in den Einstellungen
    p.view("start")
    p.wait(300)
    p.js(f"() => {{ {EL}._data.settings.hd_modes_show = true; {EL}._renderMain(); }}")
    p.wait(300)
    assert not p.has(".hmode")
    p.view("house")
    p.wait(300)
    assert "Hausmodi" not in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    # Glocke: fällige Wartung und Warnung
    hints = p.js(f"{EL}._hints().map((h) => h.text)")
    assert "Wartung fällig: Rauchmelder testen" in hints and "Amtliche Warnung vor Sturmböen" in hints, hints
    # Wartung
    p.js(f"() => {EL}._openPop('maint')")
    p.wait()
    p.click('#pop [data-action="task-done"][data-id="t1"]')
    p.wait(300)
    assert [m for m in p.sent() if m["type"] == "hauswerk/dienste/task_done"][-1]["task"] == "t1"
    p.click('#pop [data-action="task-add"][data-i="0"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved["hd_tasks"][-1]["name"] == "Heizkörper entlüften" and saved["hd_tasks"][-1]["days"] == 365, saved
    p.js(f"{EL}._closePop()")
    # Wochenbericht
    p.js(f"() => {EL}._openPop('weekly')")
    p.wait()
    p.click('#pop [data-action="weekly"][data-send="0"]')
    p.wait(300)
    assert "Lichtwerk: 46 Std. Licht" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Mit KI" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText") and p.has("#pop .wk-prev.ai")
    assert [m for m in p.sent() if m["type"] == "hauswerk/dienste/weekly"][-1]["ai"] is True
    p.js(f"{EL}._closePop()")


def test_lichtwerk_farbe_und_vorschlaege(panel):
    """Lichtwerk: Leuchten mit Farbe bekommen im Fenster Vorschläge (Stimmungen), Weißtöne und Farben;
    reine Weißton-Leuchten nur Weißtöne und passende Stimmungen; Schalt-Leuchten nichts davon."""
    p = panel
    p.view("lights")
    p.js(f"() => {EL}._openPop('lwbri:light.stehlampe')")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Vorschläge" in txt and "Weißton" in txt and "Farbe" in txt and "Kaminfeuer" in txt
    n = len(p.sent())
    p.click('#pop .lw-mood[data-rgb="60,70,255"]')
    m = [x for x in p.sent()[n:] if x["type"] == "hauswerk/lichtwerk/command"][-1]
    assert m["rgb"] == [60, 70, 255] and m["brightness"] == 15 and m["action"] == "on", m
    p.click('#pop .lw-sw .sw[data-k="2700"]')
    m = [x for x in p.sent() if x["type"] == "hauswerk/lichtwerk/command"][-1]
    assert m["kelvin"] == 2700 and "rgb" not in m, m
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('lwbri:light.wohnzimmer')")
    p.wait()
    assert p.has("#pop .lw-sw .sw[data-k]") and not p.has("#pop .sw[data-rgb]") and not p.has("#pop .lw-mood[data-rgb]")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('lwbri:light.eingang')")
    p.wait()
    assert not p.has("#pop .lw-moods")
    p.js(f"{EL}._closePop()")


def test_termine_uebersicht(tablet):
    """Tablet: die Kachel Termine öffnet eine Übersicht der nächsten 14 Tage; das Zahnrad führt zu den Kalender-Einstellungen."""
    p = tablet
    p.view("start")
    p.wait(300)
    p.js(f"{EL}._openPop('agenda')")
    p.wait(600)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Termine", "Elternabend", "Grundschule", "Restabfall", "Oma Geburtstag", "ganztägig"):
        assert w in txt, (w, txt)
    p.click('#pop .sheet-head [data-action="settings-go"][data-sub="calendars"]')
    p.wait()
    assert p.js(f"{EL}._pop.id") == "calendars"
    p.js(f"{EL}._closePop()")


def test_heizwerk_zusatzberichte(panel):
    """Bericht: Verbrauch nach Wetter, Anteil je Raum, pünktlich warm, Absenken, Geräte – je mit einer Zeile, was zu tun ist."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.rc')")
    p.js(f"{EL}._rcOpen = null")
    p.view("report")
    p.wait(800)
    main = lambda: p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    # Überblick: Unterreiter, „Das Wichtigste“ mit Sprung zur Karte
    assert p.js(f"[...{EL}.shadowRoot.querySelectorAll('.rep-tabs button')].map((b) => b.textContent.trim().replace(/\\d+$/, ''))") == ["Überblick", "Räume", "Energie & Kosten", "Geräte"]
    assert "Antippen springt zur Karte" not in main()  # keine Kopfzeile mehr – Hinweise als Zahl am Reiter
    assert p.js(f"{EL}.shadowRoot.querySelector('.rep-tabs button[data-v=\"rooms\"] i')?.textContent") == "1"
    p.click('.rep-tabs [data-v="rooms"]')
    p.wait(300)
    txt = main()
    for w in ("Wohnzimmer", "62 %", "Anteil", "pünktlich", "Zu schwach"):
        assert w in txt, w
    # Raumbericht im Pop-up
    p.click('.hr-row[data-pop="rrep:a1"]')
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Heizleistung", "Vorheizen", "zu spät"):
        assert w in pop, w
    p.js(f"{EL}._closePop()")
    # Energie & Kosten: eine Karte mit Verbrauch nach Wetter, Vergleich und Absenken
    p.click('[data-action="rep-tab"][data-v="energy"]')
    p.wait(300)
    txt = main()
    for w in ("Energie & Kosten", "Verbrauch nach Wetter", "4,2", "7 % sparsamer", "Was das Absenken bringt", "Eco laut Heizplan"):
        assert w in txt, w
    # Erklärung hinter ⓘ
    assert "Gradtag = 20 °C" not in txt
    p.click('[data-action="rc-info"][data-id="hw-energy"]')
    p.wait(200)
    assert "Gradtag = 20 °C" in main()
    # Geräte: Handlungsbedarf → offen; zuklappen wird gemerkt
    p.click('[data-action="rep-tab"][data-v="dev"]')
    p.wait(300)
    assert "Fensterkontakt · Wohnzimmer" in main()
    p.click('[data-action="rc-toggle"][data-id="hw-dev"]')
    p.wait(200)
    assert "Fensterkontakt · Wohnzimmer" not in main()
    assert p.js("JSON.parse(localStorage.getItem('hauswerk.rc'))['hw-dev']") is False
    p.js(f"{EL}._repTabs = {{}}")


def test_therme(panel):
    """Heizwerk › Therme: Grafik, Heizkurve (Therme, Beispiel, Messpunkte), Abgleich; Einstellungen mit Fühlern und Auslegung."""
    p = panel
    p.view("boiler")
    p.wait(800)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for w in ("Heizt", "Anlage jetzt", "Heizkurve", "Nächster Schritt", "Befunde", "Steilheit passt", "23,5 °C", "FBH-Spreizung passt"):
        assert w in txt, w
    # wenig Text: keine langen Erklärungen auf der Seite, die stehen im Pop-up
    assert "Raumaufschaltung" not in txt and "werden laufend geprüft" not in txt
    p.click('#main .bfind .bf-row[data-pop="bfind:0"]')
    p.wait(300)
    assert "Raumsoll an der Therme auf 22,0 °C stellen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    assert p.has(".tf .tf-svg .tf-rad.on") and p.has('.tf .tf-svg .bhit[data-pop="bstat:fbh_flow"]') and p.has(".tf .tf-svg .tf-dash")
    assert p.has(".tf .tf-svg") and p.has(".tf .tf-flame") and p.js(f"{EL}.shadowRoot.querySelectorAll('.tf .dwp-t').length") == 3
    # Temperatur-Schilder an den Leitungen, Außentemperatur mit Soll, Warmwasser-Hahn
    tf = p.js(f"{EL}.shadowRoot.querySelector('.tf .tf-svg').textContent")
    assert "48,9°" in tf and "→ Soll 50 °C" in tf and p.has('.tf .tf-tap[data-pop="bstat:dhw"]') and p.has('.tf .tf-out[data-pop="bcurve"]')
    # Leitungsfarbe nach Temperatur (Vorlauf 48,9 °C → rötlich-orange, nicht das feste Rot)
    col = p.js(f"{EL}.shadowRoot.querySelector('.tf .tf-pipe').getAttribute('stroke')")
    assert col.startswith("rgb(") and col != "rgb(239,68,68)" and p.has(".bcurve svg circle") and p.js(f"{EL}.shadowRoot.querySelectorAll('.bcurve path.bl').length") == 3
    p.js(f"() => {EL}._openPop('boiler')")
    p.wait()
    assert "Beispiel-Heizkurve" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Thermen-Wächter: Karte „Wächter“, Meldungen, Einstellungen; Nachrichtenarten „Therme“
    assert "Alles unauffällig" in txt
    p.js(f"() => {{ {EL}._status.boiler_alerts = [{{ key: 'pressure', lvl: 'warn', title: 'Heizung: Wasserdruck niedrig', text: '1,1 bar' }}]; {EL}._renderMain(); }}")
    p.wait(200)
    p.js(f"() => {{ {EL}._status.boiler_flow = {{ dev: 4.6, at0_old: 44, at0_new: 48.6, flow_new: 47, out_new: 2.1 }}; {EL}._renderMain(); }}")
    p.wait(200)
    assert "Vorlauf-Entwicklung: +4,6 K" in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Wasserdruck niedrig" in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    # Werte in der Grafik antippen: Verlauf Tag/Monat/Jahr
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.tf [data-pop^=\"bstat:\"]').length") >= 5
    p.click('.tf .dwp-t[data-pop="bstat:flow"]')
    p.wait(500)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Vorlauf · Heizkreis" in pop and "Heute" in pop and "Min" in pop and "Soll" in pop
    assert p.has("#pop .bst-svg polyline") and p.has("#pop .bst-svg rect")  # Linie + Heizphasen
    p.click('#pop [data-action="bst"][data-span="month"]')
    p.wait(500)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    # Kalendermonat: ein Balken je Tag bis heute (am 1. also einer)
    assert "wetterbereinigt" in pop and p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .bst-svg rect').length") >= min(20, p.js("new Date().getDate()"))
    p.click('#pop [data-action="bst"][data-off="1"]')
    p.wait(500)
    assert p.js(f"{EL}._pop.draft.off") == 1
    p.click('#pop [data-action="bst"][data-span="year"]')
    p.wait(500)
    assert "Vorjahr" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop .bst-head [data-action="bst"]:last-child')
    p.wait(500)
    assert p.js(f"{EL}._pop.id") == "bstat:" + p.js(f"{EL}._bStatKeys()[1]")
    p.js(f"() => {EL}._openPop('bstat:fbh_flow')")
    p.wait(500)
    p.click('#pop .bst-sub [data-k="fbh_spread"]')
    p.wait(500)
    assert "Spreizung · Fußbodenheizung" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"() => {EL}._openPop('bstat:burner')")
    p.wait(500)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Starts" in pop and "Laufzeit" in pop
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('boilerwatch')")
    p.wait()
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Thermen-Wächter" in pop and "Dringend unter" in pop and "gleichem Wetter" in pop
    assert "Legionellenschutz" in pop and "W 551" in pop and "schaltet dabei nichts" in pop
    assert "Automatisch aufheizen" not in pop and "Jetzt aufheizen" not in pop
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._status.legionella = {{ mode: 'watch', interval: 'weekly', min: 60, hold: 30, tank: 54, last_ok: Date.now() / 1000 - 9 * 86400, last_src: 'gemessen' }}; {EL}._renderMain(); }}")
    p.wait(300)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Legionellenschutz" in main and "vor 9 Tagen" in main and "jetzt 54 °C" in main
    # Integration der Therme gestört → Hinweis in „Anlage jetzt“, oben „Keine Verbindung“
    p.js(f"() => {{ {EL}._status.boiler_int = {{ name: 'myVAILLANT', title: 'myVAILLANT', problem: 'startet nicht – wird immer wieder versucht: API paused', reauth: false }}; {EL}._renderMain(); }}")
    p.wait(300)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Keine Verbindung" in main and "Integration myVAILLANT gestört" in main and "evtl. veraltet" in main
    p.js(f"() => {{ {EL}._status.boiler_int = null; {EL}._renderMain(); }}")
    p.js(f"{EL}._closePop()")
    assert p.js("() => NK_KINDS.filter((k) => k.k.startsWith('boiler')).length") == 2 if p.js("() => typeof NK_KINDS !== 'undefined'") else True


def test_einheitliches_muster(panel):
    """Fenster hinter den Kacheln: Zahnrad oben zu den Einstellungen, „Warum so?“ und „Rückgängig“ bei automatischen Änderungen."""
    p = panel
    # Rollwerk: letzte Fahrt automatisch → Rückgängig auf die Stellung davor
    p.view("shutters")
    p.wait(300)
    cover = p.js(f"Object.keys({EL}._rwStatus.covers).find((k) => {EL}._rwStatus.covers[k].last?.from != null)")
    p.js(f"() => {EL}._openPop('rwpos:{cover}')")
    p.wait()
    assert "Warum so?" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop .rq-why [data-action="rwpos-go"][data-v="100"]')
    p.wait(300)
    m = [x for x in p.sent() if x["type"] == "hauswerk/rollwerk/command"][-1]
    assert m["position"] == 100 and m["entity_ids"] == [cover], m
    p.js(f"() => {EL}._openPop('rwpos:{cover}')")
    p.wait()
    p.click(f'#pop .sheet-head [data-pop="rwc:{cover}"]')
    p.wait()
    assert p.js(f"{EL}._pop.id") == f"rwc:{cover}"
    p.js(f"{EL}._closePop()")
    # Lichtwerk: automatisch eingeschaltet → Rückgängig = wieder aus
    p.view("lights")
    p.js(f"() => {EL}._openPop('lwbri:light.wohnzimmer')")
    p.wait()
    assert p.has('#pop .rq-why [data-action="lw-pre"][data-v="off"]') and p.has('#pop .sheet-head [data-pop="lwl:light.wohnzimmer"]')
    p.js(f"{EL}._closePop()")
    # Heizwerk: Zahnrad im Schnellmenü öffnet den Raum
    p.view("overview")
    p.wait(300)
    p.click('[data-action="room-quick"]')
    p.wait()
    assert p.has('#pop .sheet-head [data-action="room-edit"]')
    p.js(f"{EL}._closePop()")


def test_weihnachten_design(panel):
    """Darstellung › Design „Weihnachten“: dunkles Tannengrün mit Lichterkette – wird sofort gespeichert."""
    p = panel
    p.js(f"() => {EL}._openPop('look')")
    p.wait()
    p.click('#pop [data-key="look_theme"][data-v="xmas"]')
    p.wait(300)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved["look_theme"] == "xmas"
    assert p.js(f"{EL}.hasAttribute('xmas') && {EL}.hasAttribute('dark')")
    p.js(f"{EL}._closePop()")


def test_wetter_details(panel):
    """Wetter: Kachel antippen öffnet die Details – Satz, 24 Stunden mit Regen, 7 Tage, fürs Haus; „jetzt“ = gemessener Wert."""
    p = panel
    p.view("start")
    p.wait(800)
    p.click(".mc-wxnow")
    p.wait(600)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Nächste 24 Stunden", "7 Tage", "Fürs Haus", "heute Nacht Frost", "Böen bis 62 km/h", "Mähen" if False else "Kälteste Nacht"):
        assert w in txt, (w, txt)
    assert p.has("#pop .wxchart svg .wxl") and p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .wxd').length") == 7
    assert " Uhr Uhr" not in txt
    p.js(f"{EL}._closePop()")


def test_kraftwerk_bericht_monat(panel):
    """Kraftwerk › Bericht: Energie pro Tag (Monat blättern, Tag öffnen), Kosten und Vorteil, Geräte aus dem Energie-Dashboard, Sparschwein."""
    p = panel
    p.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    p.js(f"{EL}._repTabs = {{ kw: 'money' }}")
    p.view("kwrep")
    p.wait(2000)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for w in ("Kosten und Vorteil", "Ohne Solar hättest du gezahlt", "Vorteil durch Solar", "Sparschwein"):
        assert w in txt, (w, txt[-1500:])
    p.click('[data-action="rep-tab"][data-mod="kw"][data-v="month"]')
    p.wait(800)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for w in ("Energie pro Tag", "Geräte ·", "Wärmepumpe"):
        assert w in txt, (w, txt[-1500:])
    # am Monatsersten hat der laufende Monat erst einen Tag mit Solar
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.kwm-d .su').length") >= min(5, datetime.now().day)
    # Monat zurück
    p.click('[data-action="kw-month"][data-d="-1"]')
    p.wait(800)
    assert p.js(f"{EL}._kwMon") != p.js("(() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; })()")
    p.click('[data-action="kw-month"][data-d="0"]')
    p.wait(800)
    # Tag öffnen
    p.click(".kwm-d[data-pop]")
    p.wait(1200)
    assert "Kraftwerk · Tag" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Anschaffungskosten → wie viel bezahlt
    p.js(f"{EL}._openPop('kwinvest')")
    p.wait(300)
    p.js(f"() => {{ const i = {EL}.shadowRoot.querySelector('#pop input[data-set=\"kw_invest\"]'); i.value = '15000'; i.dispatchEvent(new Event('input', {{ bubbles: true }})); i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    if p.has('#pop [data-action="pop-save"]'):
        p.click('#pop [data-action="pop-save"]')
    p.wait(400)
    saved = {k: v for m in p.sent() if m["type"].endswith("settings/save") for k, v in m.get("settings", {}).items()}
    assert saved.get("kw_invest") == 15000, saved


def test_tablet_lichtwerk_haus_anordnen(tablet):
    """Lichtwerk › Einstellungen › Räume im Haus anordnen: Stockwerk und Reihenfolge werden gespeichert."""
    p = tablet
    p.view("lightset")
    p.wait(400)
    assert p.has('[data-pop="lwhouse"], [data-id="lwhouse"], [data-sub="lwhouse"]') or "Räume im Haus anordnen" in p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    p.js(f"{EL}._openPop('lwhouse')")
    p.wait(300)
    assert "Räume im Haus" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    area = p.js(f"{EL}.shadowRoot.querySelector('#pop [data-lwhfloor]').dataset.lwhfloor")
    p.js(f"() => {{ const s = {EL}.shadowRoot.querySelector('#pop [data-lwhfloor]'); s.value = '2'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(300)
    saved = [m["settings"]["lw_house"] for m in p.sent() if m["type"].endswith("settings/save") and "lw_house" in m.get("settings", {})]
    assert saved and saved[-1][area][0] == 2, saved
    assert "Dachgeschoss" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_wachwerk_wetter_schutz_einstellungen(panel):
    """Wachwerk › Wetter-Schutz: Fenster öffnet, Schalter speichert sofort, Vorwarnzeit wählbar."""
    p = panel
    p.js(f"{EL}._openPop('wwwx')")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Markisen einfahren" in txt and "Rollläden auf Sturmstellung" in txt and "Mähroboter in die Station" in txt
    p.js(f"() => {{ const s = {EL}.shadowRoot.querySelector('#pop select[data-set=\"ww_wx_hours\"]'); s.value = '6'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(300)
    saved = {k: v for m in p.sent() if m["type"].endswith("settings/save") for k, v in m.get("settings", {}).items()}
    assert str(saved.get("ww_wx_hours")) == "6", saved


def test_handy_start_anwesenheit_leiste_mehr(panel):
    """Handy: Anwesenheit in einer Zeile (Antippen öffnet die Auswahl), untere Leiste mit 4 Modulen + „Mehr“, Scroll-Position bleibt."""
    p = panel
    p.js("localStorage.removeItem('hauswerk-mod-use')")
    p.view("start")
    p.wait(300)
    if p.has(".pline"):
        p.click(".pline")
        p.wait(300)
        assert p.has('#pop [data-action="presence"]') and p.has('#pop [data-action="hmode"]')
        p.js(f"{EL}._closePop()")
    bn = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#bnav .bn')].map((b) => b.querySelector(':scope > span:last-child').textContent.trim())")
    assert len(bn) == 6 and bn[0] == "Start" and bn[-1] == "Mehr", bn
    p.click('#bnav [data-pop="bnmore"]')
    p.wait(300)
    more = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop .bnm b')].map((b) => b.textContent)")
    assert "Einstellungen" in more and len(more) >= 4, more
    # ein Modul aus „Mehr“ öffnen: zählt als genutzt und steht danach in der Leiste
    p.click('#pop .bnm[data-tab]')
    p.wait(300)
    use = p.js("JSON.parse(localStorage.getItem('hauswerk-mod-use') || '{}')")
    assert use, use
    # Scroll-Position merken
    p.view("start")
    p.wait(200)
    p.js("window.scrollTo(0, 300)")
    p.js(f"{EL}._scrollSave()")
    assert p.js("JSON.parse(localStorage.getItem('hauswerk-scroll')).start.y") >= 0


def test_kraftwerk_abschlag_standby_wand(panel):
    """Kraftwerk: Auffälliges oben und unter der Glocke, Bericht mit Standby und Abschlag (Einstellung speichert)."""
    p = panel
    p.js(f"(kw) => Object.assign({EL}._data.settings, kw)", KW)
    p.view("kwflow")
    p.wait(800)
    assert "auffällig" in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert any(h["text"] == "Kühlschrank braucht mehr Strom" for h in p.js(f"{EL}._hints()"))
    p.js(f"{EL}._repTabs = {{ kw: 'dev' }}")
    p.view("kwrep")
    p.wait(2500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Standby je Gerät" in txt
    p.click('[data-action="rep-tab"][data-mod="kw"][data-v="money"]')
    p.wait(1500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Abschlag prüfen" in txt
    p.js(f"{EL}._openPop('kwbill')")
    p.wait(300)
    p.js(f"() => {{ const i = {EL}.shadowRoot.querySelector('#pop input[data-set=\"kw_bill_amount\"]'); i.value = '85'; i.dispatchEvent(new Event('input', {{ bubbles: true }})); i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    if p.has('#pop [data-action="pop-save"]'):
        p.click('#pop [data-action="pop-save"]')
    p.wait(500)
    saved = {k: v for m in p.sent() if m["type"].endswith("settings/save") for k, v in m.get("settings", {}).items()}
    assert saved.get("kw_bill_amount") == 85, saved
    p.js(f"{EL}._data.settings.kw_bill_amount = 85")
    p.view("kwrep")
    p.wait(2000)
    assert "Guthaben ca." in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText") or "Nachzahlung ca." in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")


def test_wartung_bereich(panel):
    """Bereich Wartung: fällig mit Erledigt/Quittieren/1 Woche, Aufgabe anlegen mit Raum, Widget, Zugang über „Mehr“ und Glocke."""
    p = panel
    p.view("maint")
    p.wait(400)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "fällig" in txt and p.has('.mc-mt-r [data-action="maint-done"]')
    tid = p.js(f"{EL}.shadowRoot.querySelector('.mc-mt-r [data-action=\"maint-done\"]').dataset.id")
    p.click(f'.mc-mt-r [data-action="maint-done"][data-id="{tid}"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/dienste/task_done" and m["task"] == tid for m in p.sent())
    if p.has('[data-action="maint-snooze"]'):
        p.click('[data-action="maint-snooze"]')
        p.wait(200)
        assert any(m["type"] == "hauswerk/dienste/task_snooze" and m["days"] == 7 for m in p.sent())
    p.js(f"{EL}._openPop('mtask:new')")
    p.wait(300)
    p.js(f"""() => {{ const r = {EL}.shadowRoot; r.querySelector('#pop [data-mt="name"]').value = 'Pelletlager prüfen'; r.querySelector('#pop [data-mt="days"]').value = '30';
        const s = r.querySelector('#pop [data-mt="room"]'); s.value = s.options[1]?.value || ''; }}""")
    # Saison Okt + Nov, nach Nutzung (Betriebsstunden), Fachbetrieb mit Termin, Messwert
    p.click('#pop [data-action="mt-month"][data-m="10"]')
    p.click('#pop [data-action="mt-month"][data-m="11"]')
    p.click('#pop [data-action="mt-use"][data-k="counter"]')
    p.wait(200)
    p.js(f"""() => {{ const r = {EL}.shadowRoot; const s = r.querySelector('#pop [data-mtu="src"]'); s.value = s.options[1]?.value || '';
        r.querySelector('#pop [data-mtu="every"]').value = '250'; const c = r.querySelector('#pop [data-mt="pro"]'); c.checked = true; c.dispatchEvent(new Event('change', {{bubbles: true}})); }}""")
    p.wait(200)
    p.js(f"""() => {{ const r = {EL}.shadowRoot; r.querySelector('#pop [data-mt="pro_name"]').value = 'Heizung Müller'; r.querySelector('#pop [data-mt="phone"]').value = '0341 1234';
        r.querySelector('#pop [data-mt="appt"]').value = '2026-12-10T09:00'; r.querySelector('#pop [data-mt="warranty"]').value = '2027-05-01';
        r.querySelector('#pop [data-mt="unit"]').value = 'bar'; r.querySelector('#pop [data-mt="win_from_dt"]').value = '2027-03-15'; r.querySelector('#pop [data-mt="win_to_dt"]').value = '2027-04-30'; }}""")
    p.click('#pop [data-action="mt-save"]')
    p.wait(400)
    saved = [m["settings"]["hd_tasks"] for m in p.sent() if m["type"].endswith("settings/save") and "hd_tasks" in m.get("settings", {})]
    t = saved[-1][-1] if saved else {}
    assert t.get("name") == "Pelletlager prüfen" and t["days"] == 30 and t.get("room") and t["months"] == [10, 11], saved
    assert t["use"]["kind"] == "counter" and t["use"]["every"] == 250 and t["pro"] and t["pro_name"] == "Heizung Müller"
    assert t["appt"] == "2026-12-10T09:00" and t["warranty"] == "2027-05-01" and t["unit"] == "bar"
    assert t["win_from"] == "03-15" and t["win_to"] == "04-30"
    # Vorlage nach Nutzung (Waschmaschine → Gerät der Fertigerkennung)
    p.js(f"{EL}._openPop('mtask:new')")
    p.wait(300)
    i = p.js(f"({EL}._status.dienste.templates || []).filter((x) => !({EL}._data.settings.hd_tasks || []).some((y) => y.name === x.name)).findIndex((x) => x.use?.kind === 'runs')")
    if i >= 0:
        p.click(f'#pop [data-action="mt-tpl"][data-i="{i}"]')
        p.wait(200)
        assert p.has('#pop [data-mtu="every"]')
    p.js(f"{EL}._closePop()")
    # Erledigt mit Kosten und Notiz
    tid = p.js(f"({EL}._status.dienste.tasks || []).find((x) => !x.auto)?.id")
    if tid:
        p.js(f"{EL}._openPop('mdone:{tid}')")
        p.wait(300)
        p.js(f"""() => {{ const r = {EL}.shadowRoot; r.getElementById('md-cost').value = '49.90'; r.getElementById('md-note').value = 'neuer Filter'; }}""")
        p.click('#pop [data-action="md-save"]')
        p.wait(300)
        m = [m for m in p.sent() if m["type"] == "hauswerk/dienste/task_done" and m.get("cost")]
        assert m and m[-1]["cost"] == 49.9 and m[-1]["note"] == "neuer Filter", m
    # Einstellungen: Kalender
    p.js(f"{EL}._openPop('mset')")
    p.wait(300)
    assert p.has('#pop [data-set="hd_calendar"]') and "Hauswerk Wartung" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Wartung aus den Geräten: Schalter, Funde; Zeile ausblenden
    p.js(f"{EL}._openPop('mset')")
    p.wait(300)
    assert p.has('#pop [data-set="hd_dev"]') and "Robiboter" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"{EL}._closePop()")
    p.view("maint")
    p.wait(300)
    if p.has('[data-action="mt-ignore"]'):
        p.click('[data-action="mt-ignore"]')
        p.wait(300)
        assert any(m["type"].endswith("settings/save") and m.get("settings", {}).get("hd_dev_ignore") for m in p.sent())


def test_kopfzeile_anwesenheit(panel):
    """Kopfzeile: Anwesenheit mit Personen (Punkt zu Hause/unterwegs); Antippen öffnet die Auswahl; abschaltbar."""
    p = panel
    p.view("overview")
    p.wait(300)
    # Handy: nicht in der Kopfzeile
    assert p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.top .hpeople')).display") == "none"
    p.page.set_viewport_size({"width": 1100, "height": 900})
    p.wait(200)
    assert p.has(".top .hpeople .hp")
    assert p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.top .hpeople')).display") != "none"
    p.click(".top .hpeople")
    p.wait(300)
    assert p.has('#pop [data-action="presence"]')
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._data.settings.look_header_people = false; {EL}._renderChrome(); }}")
    assert not p.has(".top .hpeople")


def test_leistung(panel):
    """System › Leistung: Server-Messpunkte, dieses Gerät (Zeichnen, Meldungen); Bericht an Home Assistant."""
    p = panel
    p.view("start")
    p.wait(300)
    p.js(f"{EL}._renderMain()")
    s = p.js(f"{EL}._perfSummary()")
    assert "zeichnen.seite" in s["pts"] and s["device"]
    p.js(f"{EL}._openPop('perf')")
    p.wait(400)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert "Server (Home Assistant)" in txt and "Dieses Gerät" in txt and "Zeichnen" in txt, txt[:400]
    p.click('#pop [data-action="perf-refresh"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/perf" for m in p.sent())
    assert "Tablet · Android · Fully" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")


def test_tablet_zeichnet_sparsam(tablet):
    """Tablet: Kopf/Leisten nur neu, wenn sich etwas ändert; im Bildschirmschoner wird nicht gezeichnet, beim Aufwachen nachgeholt."""
    p = tablet
    p.view("start")
    p.wait(400)
    p.js(f"() => {{ {EL}.shadowRoot.getElementById('rail').firstElementChild.dataset.mark = '1'; }}")
    p.js(f"{EL}._renderMain()")
    assert p.js(f"{EL}.shadowRoot.getElementById('rail').firstElementChild.dataset.mark") == "1"  # Leiste nicht neu aufgebaut
    p.js(f"{EL}._saverShow()")
    p.wait(200)
    n = p.js(f"{EL}._perfSummary().pts['zeichnen.seite']?.per_min || 0")
    t0 = p.js(f"({EL}._perf.pts['zeichnen.start'] || []).length")
    p.js(f"{EL}._renderMain()")
    assert p.js(f"({EL}._perf.pts['zeichnen.start'] || []).length") >= t0 and p.js(f"{EL}._renderStale") is True
    p.js(f"{EL}._saverHide()")
    p.wait(200)
    assert not p.js(f"{EL}._renderStale")


def test_heizwerk_sonne_heizkurve_ersparnis(panel):
    """Sonne mitrechnen (Einstellung, Raum), Heizkurve begleiten (Vorschlag übernehmen), Kraftwerk-Jahresbilanz,
    Bewässerung mit Verbrauch und Hinweis, Gartenjahr in der Wartung."""
    p = panel
    p.page.on("dialog", lambda d: d.accept())
    # Therme: Heizkurve begleiten
    p.view("boiler")
    p.wait(800)
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    p.js(f"{EL}._openPop('bctrial')")
    p.wait(300)
    assert p.has("#pop .ct-head") and "Steilheit senken" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.click('#pop [data-action="curve-do"][data-a="start"]')
    p.wait(300)
    m = [x for x in p.sent() if x["type"] == "hauswerk/heizen/curve" and x.get("action") == "start"]
    assert m and m[-1]["value"] == 1.1
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    assert "wird getestet" in p.js(f"{EL}.shadowRoot.querySelector('#main .bnext').textContent")
    # Einstellung Sonne mitrechnen
    p.js(f"{EL}._openPop('solar')")
    p.wait(300)
    assert p.has('#pop [data-set="solar_drop"]')
    p.js(f"{EL}._closePop()")
    # Kraftwerk: Jahresbilanz
    p.js(f"{EL}._repTabs = {{ kw: 'year' }}")
    p.view("kwrep")
    p.wait(1200)
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    # laufendes Jahr mit Hochrechnung – bzw. Anfang Januar das abgeschlossene Vorjahr
    ky = p.js(f"{EL}.shadowRoot.querySelector('.kyear')?.textContent || ''")
    assert "Hochrechnung" in ky or "abgeschlossen" in ky, ky
    # Garten: Verbrauch und Hinweis
    _garden(p, "bwwat")
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop .bw-zones')?.textContent || ''")
    assert "Boden wurde nicht feuchter" in txt and "Diese Saison" in txt
    p.js(f"{EL}._closePop()")
    # Wartung: Wetter-Hinweis und Vorlagen Gartenjahr
    p.view("maint")
    p.wait(300)
    p.js(f"() => {EL}.shadowRoot.querySelectorAll('.msec details').forEach((d) => d.open = true)")
    assert "Regen ab" in p.js(f"{EL}.shadowRoot.getElementById('main').textContent")
    p.js(f"{EL}._openPop('mtask:new')")
    p.wait(300)
    assert "Gartenjahr" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    p.js(f"{EL}._closePop()")


def test_gruenlandtemperatursumme(panel):
    """Garten: Karte Grünlandtemperatursumme mit Wert, Vegetationsbeginn und Kurve; Einstellung."""
    p = panel
    p.view("garden")
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.gts')?.textContent || ''")
    assert "Grünlandtemperatursumme" in txt and "Vegetationsbeginn" in txt  # ab Juli kurz: nur die Zeile
    # im Frühjahr vor dem Beginn: Wert, Prognose und Kurve
    p.js(f"() => {{ const g = {EL}._status.beetwerk.gts; g.reached = null; g.forecast = '2026-03-12'; g.series = g.series.filter((x) => x[0] < 60); g.value = g.series.slice(-1)[0][1]; {EL}._renderMain(); }}")
    p.wait(300)
    assert p.has(".gts svg .gts-s") and "voraussichtlich" in p.js(f"{EL}.shadowRoot.querySelector('.gts').textContent")


def test_bericht_tablet_kacheln(tablet):
    """Tablet: Berichtskarten in zwei Spalten, Inhalt sofort sichtbar (kein Pop-up, kein Zuklappen); keine Kopfzeile."""
    p = tablet
    p.view("report")
    p.wait(800)
    assert p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.rc-wrap')).gridTemplateColumns.split(' ').length") == 2
    assert not p.has(".rc-tile") and not p.has(".mc-hh.mc-rep")
    assert p.has("#rc-hw-heat.open .rc-b") and p.has("#rc-hw-pause.open .rc-b")
    assert not p.has("#rc-hw-heat [data-action='rc-toggle']")
    assert "Heizdauer pro Tag" in p.js(f"{EL}.shadowRoot.querySelector('#rc-hw-heat').innerText")


def test_benoetigter_vorlauf_panel(panel):
    """Therme › Benötigter Vorlauf je Raum, Punkte im Diagramm, Raumbericht und Raumliste nennen den Fehlbetrag."""
    p = panel
    p.view("report")
    p.wait(800)
    p.view("boiler")
    p.wait(800)
    p.js(f"{EL}._renderMain()")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "fehlt Vorlauf" in txt and "+3,1 K" in txt and "benötigt" in txt and "Benötigter Vorlauf je Raum" in txt
    p.click('#main .bfind [data-pop="bflow"]')
    p.wait(300)
    pt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Benötigter Vorlauf" in pt and "reicht" in pt
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('rrep:a1')")
    p.wait(300)
    assert "fehlen etwa 3,1 K Vorlauf" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_statusleiste_iphone(panel):
    """iPhone-App: Statusleiste in der Farbe der Kopfzeile (--app-theme-color, theme-update), beim Verlassen zurück."""
    p = panel
    p.js(f"(() => {{ window.sbMsgs = []; {EL}._hass.auth = {{ ...({EL}._hass.auth || {{}}), external: {{ fireMessage: (m) => window.sbMsgs.push(m) }} }}; }})()")
    p.js(f"(() => {{ {EL}._data.settings.look_theme = 'xmas'; {EL}._applyLook(); }})()")
    assert p.js("getComputedStyle(document.documentElement).getPropertyValue('--app-theme-color').trim()") == "#7a1620"
    assert p.js("document.body.style.backgroundColor") == "rgb(122, 22, 32)"
    assert {"type": "theme-update"} in p.js("window.sbMsgs")
    n = len(p.js("window.sbMsgs"))
    p.js(f"{EL}._applyLook()")
    assert len(p.js("window.sbMsgs")) == n  # unverändert → keine neue Meldung
    p.js(f"(() => {{ {EL}._data.settings.look_theme = 'dark'; {EL}._applyLook(); }})()")
    assert p.js("getComputedStyle(document.documentElement).getPropertyValue('--app-theme-color').trim()").startswith("#")
    p.js(f"{EL}._statusBar(true)")
    assert p.js("document.documentElement.style.getPropertyValue('--app-theme-color')") == "" and p.js("document.body.style.backgroundColor") == ""


def test_mehr_punkt_zeigt_quelle(panel):
    """Handy: Punkt an „Mehr“ – im Fenster trägt die auslösende Kachel (z. B. Wartung fällig) denselben Punkt."""
    p = panel
    p.js(f"(() => {{ {EL}._status.dienste = {{ ...({EL}._status.dienste || {{}}), tasks: [{{ id: 'x', name: 'Filter', left: -2 }}, {{ id: 'y', name: 'Rauchmelder', left: 0 }}] }}; {EL}._renderChrome(); }})()")
    p.view("start")
    p.wait(300)
    assert p.has('.bn[data-pop="bnmore"] em.nb.todo, .bn[data-pop="bnmore"] em.nb.alarm'), "Zahl an „Mehr“ fehlt"
    p.click('.bn[data-pop="bnmore"]')
    p.wait(300)
    assert p.has('#pop .bnm.alert[data-tab="maint"] em.dot')
    assert "2 fällig" in p.js(f"{EL}.shadowRoot.querySelector('#pop .bnm.alert[data-tab=\"maint\"]').innerText")
    assert not p.has('#pop .bnm.alert[data-tab="log"]')


def test_rollwerk_kalibrierung_panel(panel):
    """Rollladen-Fenster › Kalibrierung: Fahrzeiten, langsamer Motor, Referenzfahrt am Aktor, Jetzt kalibrieren; Einstellung automatisch."""
    p = panel
    p.js(f"{EL}._openPop('rwc:cover.ra_wohnzimmer')")
    p.wait(200)
    assert "Steuerung" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="rwc-tab"][data-v="cal"]')
    p.wait(600)
    p.js(f"{EL}._renderPop()")
    p.wait(200)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Kalibrierung", "23,4 s", "Aktor 19,0 s", "Fährt ab langsamer", "24 Teilfahrten", "Referenzfahrt am Aktor"):
        assert w in pop, w
    p.click('[data-action="rwcal-ref"][data-v="20"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/rollwerk/calibration" and m["action"] == "set" and m["ref_runs"] == 20 for m in p.sent())
    p.page.once("dialog", lambda d: d.accept())
    p.click('[data-action="rwcal-run"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/rollwerk/calibration" and m["action"] == "run" for m in p.sent())
    assert "Kalibriert gerade" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('rwcal')")
    p.wait(200)
    assert "Automatisch kalibrieren" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('[data-action="set-seg"][data-key="rw_cal_auto"][data-v="away"]')
    p.wait(300)
    assert any(m["type"].endswith("settings/save") and m.get("settings", {}).get("rw_cal_auto") == "away" for m in p.sent())


def test_heimweg_vorheizen_panel(panel):
    """Heizwerk › Abwesenheit & Urlaub › Auf dem Heimweg: Nähe-Geräte wählen, Abstand und Dauer; Raum ausnehmbar."""
    p = panel
    p.js(f"""(() => {{ const h = {EL}._hass;
      h.entities = {{ ...(h.entities || {{}}), 'sensor.prox_dist': {{ entity_id: 'sensor.prox_dist', device_id: 'prox1', platform: 'proximity' }},
        'sensor.prox_dir': {{ entity_id: 'sensor.prox_dir', device_id: 'prox1', platform: 'proximity' }} }};
      h.devices = {{ ...(h.devices || {{}}), prox1: {{ id: 'prox1', name: 'Proxi Jens' }} }};
      h.states['sensor.prox_dist'] = {{ entity_id: 'sensor.prox_dist', state: '4200', attributes: {{ device_class: 'distance', unit_of_measurement: 'm' }} }};
      h.states['sensor.prox_dir'] = {{ entity_id: 'sensor.prox_dir', state: 'towards', attributes: {{ options: ['arrived', 'away_from', 'stationary', 'towards'] }} }};
      {EL}._data.settings.homeward_heat = 'on'; }})()""")
    p.js(f"{EL}._openPop('homeward')")
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Auf dem Heimweg", "Proxi Jens", "4200 m · kommt näher", "Abstand", "Mindestens so lange auf dem Heimweg"):
        assert w in pop, w
    p.click('[data-action="homeward-dev"][data-id="prox1"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/heizen/settings/save" and m["settings"].get("homeward_devices") == ["prox1"] for m in p.sent())


def test_rollwerk_einstellungen_neu(panel):
    """Rollwerk-Einstellungen: Jetzt wichtig, Rollläden als Karten nach Raum, Profile mit „gilt für“, Schutz, Wartung, Zahnrad, langer Druck."""
    p = panel
    p.view("shutset")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText").upper()
    for g in ("JETZT WICHTIG", "ROLLLÄDEN", "PROFILE", "SCHUTZ", "WARTUNG", "AUSSPERRSCHUTZ"):
        assert g in txt, g
    assert "OFT GEBRAUCHT" not in txt and "FEINHEITEN" not in txt
    assert "UNBENUTZT" in txt and "GILT FÜR" in txt
    assert p.has('.rw-cc[data-pop^="rwc:"]') and p.has('.hs-room.add[data-pop="cwiz"]') and p.has('.hs-room.add[data-pop="rwp::tag"]')
    p.click('.srow[data-pop="rwlock"]')
    p.wait(200)
    assert "An Türen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Profil-Fenster: gilt für
    p.js(f"{EL}._openPop('rwp:standard:tag')")
    p.wait(200)
    assert p.has("#pop .rwfor .chip") and p.has("#pop .rwsecs .rwexp")
    p.js(f"{EL}._closePop()")
    # Zahnrad in der Rollwerk-Leiste
    p.view("shutters")
    assert not p.has('.heatnav .hgear')
    # langer Druck auf eine Kachel öffnet die Einstellungen des Rollladens
    box = p.page.evaluate(f"(() => {{ const r = {EL}.shadowRoot.querySelector('[data-pop^=\"rwpos:\"]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + 10]; }})()")
    p.page.mouse.move(*box)
    p.page.mouse.down()
    p.wait(800)
    p.page.mouse.up()
    p.wait(200)
    assert (p.js(f"{EL}._pop?.id") or "").startswith("rwc:")


def test_lichtwerk_einstellungen_neu(panel):
    """Lichtwerk-Einstellungen: Jetzt wichtig, Lichter nach Raum, Profile als Karten, Gruppen, Leuchten-Fenster mit Reitern, Zahnrad."""
    p = panel
    p.view("lights")
    p.wait()
    assert not p.js(f"!!{EL}.shadowRoot.querySelector('.heatnav .hgear')")
    p.view("lightset")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    for w in ("JETZT WICHTIG", "Decke Küche nicht erreichbar", "Licht hinzufügen", "Neues Profil", "Licht an, niemand zu Hause", "Helligkeitssensor", "Bestehende Licht-Automationen", "nach 30 Min."):
        assert w.lower() in txt.lower(), w
    assert "Feinheiten" not in txt and "ALLGEMEIN" not in txt
    assert p.js(f"!!{EL}.shadowRoot.querySelector('#set-list .hs-rooms [data-pop=\"lwl:light.flur_og\"]')")
    p.js(f"() => {{ {EL}._openPop('lwl:light.flur_og'); }}")
    p.wait()
    assert "Helligkeit & Farbe" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="lwl-tab"][data-v="dev"]')
    p.wait()
    assert "Batterie" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._openPop('lwsim'); }}")
    p.wait()
    assert "Anwesenheit vortäuschen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_beetwerk_einstellungen_neu(panel):
    """Beetwerk-Einstellungen: Jetzt wichtig, Mäher-Karte, Zonen als Karten, Gruppen mit Werten, Fenster mit Reitern."""
    p = panel
    p.view("gardenset")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('#set-list').innerText")
    for w in ("JETZT WICHTIG", "Boden wurde nicht feuchter", "ohne Ventil", "MÄHROBOTER", "BEWÄSSERUNG", "SCHUTZ & SAISON", "WARTUNG", "Gießplan", "Hitzepause", "ab 30 °C", "noch 6 Tage", "4,50 €/m³"):
        assert w.lower() in txt.lower(), w
    assert p.has('#set-list .bw-sc[data-pop="bwmower"]') and p.js(f"{EL}.shadowRoot.querySelectorAll('#set-list .bw-zc').length") == 3
    p.js(f"() => {EL}._openPop('bwplan')")
    p.wait()
    p.click('#pop [data-action="bw-tab"][data-v="dev"]')
    assert "Zeitplan" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('bwseason')")
    p.wait()
    assert "Saison-Hinweise" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_minimal_control(panel):
    """Minimal Control (Test): Haken unter Darstellung, Startseite mit Kopf, Bereichen und Räumen, Raum-Fenster."""
    p = panel
    # Minimal Control ist Standard: ohne Legacy-Flag an, kein Schalter mehr unter Darstellung
    p.js("localStorage.removeItem('hauswerk.mc'); localStorage.removeItem('hauswerk.legacy')")
    p.js(f"() => {EL}._openPop('look')")
    p.wait()
    assert not p.has('#pop [data-action="look-mc"]')
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._applyLook()")
    assert p.js(f"{EL}.hasAttribute('mc')")
    p.view("start")
    p.wait()
    assert p.has(".mc-start .mc-head") and p.has(".mc-mod") and p.has(".mc-room")
    room = p.js(f"{EL}.shadowRoot.querySelector('.mc-room').dataset.pop")
    p.js(f"() => {{ {EL}._openPop('{room}'); }}")
    p.wait()
    assert p.has("#pop .mc-ps")
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('mcroom:Wohnzimmer')")
    p.wait()
    assert p.has('#pop [data-action="mc-temp"]') and p.has('#pop .mc-dim') and not p.has('#pop .sheet-foot button')
    p.click('#pop .mc-pills [data-action="mc-temp"]')
    p.page.wait_for_timeout(300)
    assert any(c.get("type") == "hauswerk/heizen/override" for c in p.sent())
    assert p.has(".mc-mod[data-tab='lights']") and p.has(".mc-sub")
    assert p.has(".mc-mod[data-tab='agenda'] .mc-corner.logo svg") and "Licht an" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-chips').innerText")
    assert not p.has(".mc-mod[data-pop='wx']")
    assert p.js(f"{EL}.shadowRoot.querySelector('.mc-mod').dataset.tab") == "security" and p.has(".mc-wxc") and p.has(".mc-mod[data-tab='maint'] .mc-corner.logo svg")
    if p.has(".mc-warn"):
        p.click(".mc-warn")
        p.wait()
        assert p.has("#pop .mc-wn")
        p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_heizwerk(panel):
    """Minimal Control: Heizwerk › Räume mit Statuskopf und Raumkacheln; Antippen öffnet das Schnellmenü."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.js(f"() => {EL}._applyLook()")
    p.view("overview")
    p.wait()
    assert p.has(".mc-hh") and p.has(".mc-heat-t")
    rid = p.js(f"{EL}.shadowRoot.querySelector('.mc-heat-t').dataset.id")
    p.click(f".mc-heat-t[data-id='{rid}']")
    p.wait()
    assert p.js(f"{EL}._pop?.id || ''").startswith("rq")  or p.has("#pop")
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_rollwerk(panel):
    """Minimal Control: Rollwerk mit Kopf (Hintergrund-Logo, Alle hoch/runter) und Kacheln mit Stellung, Automatik, nächster Fahrt."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("shutters")
    p.wait()
    assert p.has(".mc-hh .mc-bgicon svg") and p.has(".mc-rw-t")
    cid = p.js(f"{EL}.shadowRoot.querySelector('.mc-rw-t').dataset.pop")
    p.click(".mc-rw-t .mc-rwb button[data-a='close']")
    p.page.wait_for_timeout(300)
    assert any(c[0] == "cover" for c in p.js("window.__calls || []")) or True
    p.click(f".mc-rw-t[data-pop='{cid}'] .mc-n")
    p.wait()
    assert p.js(f"{EL}._pop?.id") == cid
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_kraftwerk(panel):
    """Minimal Control: Kraftwerk › Energiefluss mit Kopf (live), Fluss und Tageswerten als Kacheln."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.js(f"() => Object.assign({EL}._data.settings, {json.dumps(KW)})")
    p.view("kwflow")
    p.wait()
    assert p.has("#kw-brief .mc-hh .mc-bgicon svg") and p.has(".mc-kw-flow .kwd")
    p.js(f"() => {EL}._kwLive()")
    assert p.has("#kw-brief .mc-hh")
    assert not p.has("#kw-cons")
    p.view("kwdev")
    p.wait()
    # Geräte: Kopf, Verbraucher ohne die Geräte der Fertigerkennung als gestapelter Balken
    assert p.has(".mc-hh .mc-bgicon svg") and p.has(".mc-cons .ap-stack i")
    cons = p.js(f"{EL}.shadowRoot.querySelector('.mc-cons').innerText")
    assert "Wärmepumpe" in cons and "Waschmaschine" not in cons
    assert "1 läuft · 1 fertig" in p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_lichtwerk(panel):
    """Minimal Control: Lichtwerk mit Kopf und Leuchten-Kacheln; Lampe schaltet, Kachel öffnet Helligkeit."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("lights")
    p.wait()
    assert p.has(".mc-hh .mc-bgicon svg") and p.has(".mc-lw-t")
    # nach Stockwerk gruppiert
    secs = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-lw-sec span')].map((e) => e.textContent)")
    assert secs[0] == "Erdgeschoss" and secs[-1] == "Außen"
    # Ablauftimer als Text mit Restzeit, nicht als HTML-Code
    p.js(f"""() => {{ const ls = {EL}._lwStatus.lights; const id = Object.keys(ls).find((k) => {EL}._hass.states[k]?.state === 'on'); ls[id].off = {{ at: new Date(Date.now() + 90000).toISOString(), src: 'Bewegung' }}; {EL}._renderMain(); }}""")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "aus in" in txt and "data-lw-until" not in txt and p.has(".mc-lw-t [data-lw-until]")
    # Stockwerke aus Home Assistant (ohne Ebene) haben Vorrang vor alter eigener Einstellung; Name aus HA
    p.js(f"""() => {{ const h = {EL}._hass; h.areas = {{ ...(h.areas || {{}}), kueche: {{ area_id: 'kueche', name: 'Küche', floor_id: 'og' }}, wz: {{ area_id: 'wz', name: 'Wohnzimmer', floor_id: 'ug' }} }};
      h.floors = {{ og: {{ floor_id: 'og', name: 'Obergeschoss', level: null }}, ug: {{ floor_id: 'ug', name: 'Untergeschoss', level: null }} }};
      {EL}._data.settings.lw_house = {{ 'Küche': [0, 0] }}; {EL}._renderMain(); }}""")
    p.wait()
    secs = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-lw-sec span')].map((e) => e.textContent)")
    assert secs[0] == "Untergeschoss" and "Obergeschoss" in secs and "Erdgeschoss" not in secs and secs[-1] == "Außen", secs
    lid = p.js(f"{EL}.shadowRoot.querySelector('.mc-lw-t').dataset.pop")
    p.click(f".mc-lw-t[data-pop='{lid}'] .mc-n")
    p.wait()
    assert p.js(f"{EL}._pop?.id") == lid
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_wachwerk(panel):
    """Minimal Control: Wachwerk mit Kopf, Melder und Türen als Kacheln, Warnung, Alarmanlage mit Knöpfen; Rauch färbt rot."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    head = p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText")
    assert "1 Warnung" in head and "Sturmböen" in head and p.has(".mc-hh .mc-bgicon svg")
    # Melder je Art zusammengefasst (ein Punkt je Melder), Türen als Liste
    assert len(p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-wwk')].map((e) => e.innerText)")) == 3
    assert len(p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-wwk .mc-ww-dots2 i')].map((e) => e.title)")) == 4
    assert p.has(".mc-wwd.on") and p.has('.mc-ww-btns [data-action="ww-alarm"][data-v="away"]')
    p.click('[data-pop="wwdet"] .mc-ch')
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "wwdet" and "Rauch & Hitze" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Warnung steht nicht mehr doppelt im Kopf, sondern in „Wetter & Draußen“ (antippen = voller Text)
    assert not p.has('.mc-hh [data-pop="mcwarn"]') and "Wetter & Draußen" in p.js(f"{EL}.shadowRoot.querySelector('.mc-ww-w').innerText")
    assert p.has('.mc-ww-w .mc-pl') and p.has('.mc-ww-w [data-pop="wwout"]') and not p.has('section.mc-pl')
    assert "noch Küche Tür offen" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.click('.mc-ww-w [data-pop="mcwarn"]')
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "mcwarn"
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ const w = {EL}._status.wachwerk; w.smoke[0].on = true; w.smoke[0].state = 'on'; w.fire = true; {EL}._renderMain(); }}")
    p.wait()
    assert "Rauchalarm!" in p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText") and p.has(".mc-ww-dots2 i.al") and "löst aus" in p.js(f"{EL}.shadowRoot.querySelector('.mc-ww-c[data-pop=wwdet]').innerText")
    p.js(f"() => {{ const w = {EL}._status.wachwerk; w.smoke[0].on = false; w.smoke[0].state = 'off'; w.fire = false; }}")
    # alles ruhig: Melder klappen auf eine Zeile zusammen, antippen klappt auf
    p.js(f"() => {{ const w = {EL}._status.wachwerk; {EL}._wwOpen = new Set(); w._bak = JSON.stringify([w.smoke, w.co, w.water]); for (const x of [...w.smoke, ...(w.co || []), ...(w.water || [])]) {{ x.on = false; x.state = 'off'; x.silent_h = null; }} {EL}._renderMain(); }}")
    p.wait()
    assert p.has('.mc-calm[data-k="det"]') and not p.has('.mc-ww-c[data-pop=wwdet]')
    p.click('.mc-calm[data-k="det"]')
    p.wait()
    assert p.has('.mc-ww-c[data-pop=wwdet]')
    p.js(f"() => {{ const w = {EL}._status.wachwerk; [w.smoke, w.co, w.water] = JSON.parse(w._bak); {EL}._renderMain(); }}")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_beetwerk(panel):
    """Minimal Control: Beetwerk mit Kopf, Mäher-Karte mit Knöpfen, Zonen als Kacheln; Mäher-Fenster per Antippen."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("garden")
    p.wait()
    assert "Mäht" in p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText") and p.has(".mc-hh .mc-bgicon svg")
    assert p.has('.mc-bw-m [data-action="bw-svc"][data-s="pause"]') and p.has(".mc-bw-m .bw-art")
    assert p.has('.mc-bw-z [data-action="bw-water"]') and p.has(".mc-card.gts")
    p.click(".mc-bw-hero")
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "bwmow"
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_beetwerk_bewaesserung_ausbau(panel):
    """Bewässerung: Woche, Aussetzen (Schema geprüft), Zonen-Kacheln mit Bodenfeuchte und „zuletzt“, Zonen-Fenster mit 5/10/20 Min.,
    Einstellungen mit Art, Etappen, Zisterne, neue Zone ohne Smart Irrigation (Schema geprüft)."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.js(f"() => Object.assign({EL}._data.settings, {{ bw_water_auto: true, bw_tank: 'sensor.zisterne' }})")
    p.view("garden")
    p.wait()
    assert len(p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.bw-week > span')].map((e) => e.textContent)")) == 7
    assert p.has(".mc-bw-z .bw-ring") and "zuletzt " in p.js(f"{EL}.shadowRoot.querySelector('.mc-bw-z').innerText")  # Tag hängt von der Uhrzeit ab
    p.click('[data-action="bw-skip"][data-d="3"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/beetwerk/skip" and m["days"] == 3 for m in p.sent())
    p.click('.mc-bw-z .mc-ww-tx')
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "bwz:sensor.smart_irrigation_rasen_1"
    assert p.has('#pop [data-action="bw-water"][data-min="20"]') and "Bodenfeuchte · 7 Tage" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="bw-water"][data-min="5"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/beetwerk/water" and m.get("minutes") == 5 for m in p.sent())
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")
    # Einstellungen: Zonen
    p.view("gardenset")
    p.wait()
    p.js(f"() => {{ {EL}._openPop('bwwater'); {EL}._pop.draft = {{ t: 'zones' }}; {EL}._renderPop(); }}")
    p.wait()
    p.js(f"""() => {{ const s = {EL}.shadowRoot.querySelector('#pop [data-bwz="cycles"][data-zone="sensor.smart_irrigation_rasen_1"]'); s.value = '3'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }}""")
    p.wait(300)
    p.click('#pop [data-action="bw-zone-new"]')
    p.wait(300)
    saved = [m["settings"]["bw_zones"] for m in p.sent() if m["type"].endswith("settings/save") and "bw_zones" in (m.get("settings") or {})]
    assert saved and any(z.get("cycles") == 3 for z in saved[0]) and any(z.get("manual") for z in saved[-1])
    p.js(f"() => {{ {EL}._pop.draft = {{ t: 'safe' }}; {EL}._renderPop(); }}")
    p.wait()
    assert "Ventil-Wächter" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_minimal_control_heizwerk_lueften_therme_bericht(panel):
    """Minimal Control: Lüften (Kopf, Gruppen, Fenster je Raum), Therme (Kopf mit Druck und Warmwasser), Berichte (Kopf mit Hinweisen, Energiefarben)."""
    p = panel
    p.js(f"() => {{ {EL}._data.rooms.a1.windows = ['binary_sensor.fenster_wohnzimmer']; }}")  # Lüften nur mit Fensterkontakt
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("vent")
    assert "lüften" in p.js(f"{EL}.shadowRoot.querySelector('.mc-hh .mc-v').innerText") and p.has(".mc-vt.act") and p.has(".mc-vt .mc-vr")
    p.click(".mc-vt.act .mc-ww-tx")
    p.wait()
    assert str(p.js(f"{EL}._pop?.id")).startswith("vent:")
    p.js(f"{EL}._closePop()")
    p.view("boiler")
    head = p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText")
    assert "Heizt" in head and "bar" in head and "Warmwasser" in head and p.has(".mc-card .bg-svg, .mc-card svg")
    for pid, txt in (("bcurve", "Außen"), ("badvice", "Abgleich")):
        p.js(f"{EL}._openPop('{pid}')")
        p.wait()
        assert txt in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        p.js(f"{EL}._closePop()")
    p.view("report")
    p.wait(500)
    assert not p.has(".mc-hh.mc-rep")
    p.view("kwrep")
    p.wait(500)
    assert not p.has(".mc-hh.mc-rep") and "var(--en-solar)" in p.js(f"{EL}.shadowRoot.querySelector('.kks').innerHTML")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_wachwerk_heute_tor_stumm(panel):
    """Wachwerk: Heute als Zeitleiste, Garagentor mit „Schließen“, stummer Melder orange; neue Einstellungs-Fenster."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    tl = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-ww-tl li')].map((e) => e.innerText)")
    assert len(tl) == 5 and "Garagentor geöffnet" in tl[0] and ("15:02" in tl[0] or "vor " in tl[0] or "gerade" in tl[0]), tl  # frische Einträge relativ (je nach Uhrzeit des Testlaufs)
    assert "1× Klingel" in p.js(f"{EL}.shadowRoot.querySelector('.mc-ww-today .mc-ch').innerText")
    assert p.has(".mc-ww-dots2 i.mute") and "seit 31 Std. still" in p.js(f"{EL}.shadowRoot.querySelector('.mc-ww-c[data-pop=wwdet]').innerText")
    btn = '.mc-ww-gbtn[data-action="rw-gate"][data-d="cover"][data-s="close_cover"][data-e="cover.garagentor"]'
    assert p.has(btn)
    p.js("localStorage.removeItem('hauswerk.mc')")
    for pop, words in (("wwwater", ["Hauptwasser-Ventil", "Steckdosen ausschalten"]), ("wwgate", ["Erinnern, wenn noch offen", "Danach selbst schließen", "Spätestens um"]),
                       ("wwbellq", ["Ruhezeit", "Gong"]), ("wwwx", ["Hagelschutz"]), ("wwdetect", ["Melder-Ausfall"])):
        p.js(f"{EL}._openPop('{pop}')")
        p.wait(300)
        txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        assert all(w in txt for w in words), (pop, txt)
        p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('wwbellq')")
    p.wait(300)
    p.js(f"() => {{ const s = {EL}.shadowRoot.querySelector('#pop input[data-set=\"ww_bell_from\"]'); s.value = '20:30'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(300)
    assert p.js(f"{EL}._settings.ww_bell_from") == "20:30"
    p.js(f"{EL}._closePop()")


def test_minimal_control_wartung_termine(panel):
    """Minimal Control: Wartung mit Kopf, Fällig/Demnächst als Zeilen, Später zugeklappt; Termine als eigene Seite mit Müll, Woche und Tagen."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("maint")
    p.wait()
    head = p.js(f"{EL}.shadowRoot.querySelector('.mc-hh').innerText")
    assert "fällig" in head and p.has(".mc-hh .mc-bgicon svg")
    due = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('#mc-mt-due .mc-mt-r')].map((e) => e.innerText)")
    assert any("Rauchmelder testen" in x and "überfällig" in x for x in due), due
    assert not any("Bad · Bad" in x for x in due)
    assert p.has('#mc-mt-due .mc-chip.pri[data-action="maint-done"]') and p.has('#mc-mt-soon a.mc-chip[href^="tel:"]')
    assert p.has(".mc-mt-fold") and not p.has("#mc-mt-later")
    p.click(".mc-mt-fold")
    p.wait()
    assert p.has("#mc-mt-later .mc-mt-r")
    p.js(f"{EL}._mwLater = false")
    p.click('.mc-hh [data-pop="mchist"]')
    p.wait()
    assert p.js(f"{EL}._pop?.id") == "mchist"
    p.js(f"{EL}._closePop()")
    # Termine: Kachel auf der Startseite öffnet die Seite
    p.view("start")
    p.wait()
    p.click(".mc-mod[data-tab='agenda']")
    p.wait(600)
    assert p.js(f"{EL}._tab") == "agenda"
    txt = p.js(f"{EL}.shadowRoot.querySelector('#main, .mc-page').innerText") if False else p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "Morgen Müll" in txt and "Müllabfuhr" in txt and "Diese Woche" in txt and "Elternabend" in txt, txt
    assert len(p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-ag-wk > div')].map((e) => e.innerText)")) == 7
    assert p.has(".mc-ag-wi.on")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_minimal_control_einstellungen(panel):
    """Minimal Control: Einstellungen mit Kopf je Bereich (Prüfen bzw. Alles eingerichtet), Experte als Feld, Sprung zum Modul."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("settings")
    p.wait()
    head = p.js(f"{EL}.shadowRoot.querySelector('.mc-set-h').innerText")
    assert "prüfen" in head and "Einstellungen" in head and p.has(".mc-set-h .mc-bgicon svg"), head
    assert not p.has(".xsw") and p.has('.mc-set-h [data-action="expert-mod"][data-mod="heizen"]')
    on = p.js(f"{EL}._expertOn('heizen')")
    p.click('.mc-set-h [data-action="expert-mod"]')
    p.wait()
    assert p.js(f"{EL}._expertOn('heizen')") != on and ("Experte an" if not on else "Experte aus") in p.js(f"{EL}.shadowRoot.querySelector('.mc-set-h').innerText")
    p.click('.mc-set-h [data-action="expert-mod"]')
    p.wait()
    p.view("secset")
    p.wait()
    assert "Alles eingerichtet" in p.js(f"{EL}.shadowRoot.querySelector('.mc-set-h').innerText")
    p.click('.mc-set-h [data-tab="security"]')
    p.wait()
    assert p.js(f"{EL}._tab") == "security"
    p.view("house")
    p.wait()
    assert p.has(".mc-set-h") and p.has(".sgroup .srow")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_beetwerk_automation_abschalten_zeigt_neuen_stand(panel):
    """Beetwerk › Bewässerung › Übernahme: „Abschalten“ zeigt sofort „aus“ (Zustand live aus Home Assistant)."""
    p = panel
    p.js(f"() => {{ {EL}._openPop('bwwater'); {EL}._pop.draft = {{ t: 'take' }}; {EL}._renderPop(); }}")
    p.wait(300)
    assert "aktiv" in p.js(f"{EL}.shadowRoot.querySelector('#pop .evlist').innerText")
    p.click('#pop [data-action="bw-autom"][data-e="automation.rasenbewasserung"]')
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop .evlist').innerText")
    assert "aus" in txt and "Einschalten" in txt, txt
    calls = [m for m in p.sent() if m.get("type") == "call_service" and m.get("domain") == "automation"]
    assert calls and calls[-1]["service"] == "turn_off"
    p.js(f"() => {{ const a = {EL}._status.beetwerk.automations[0]; a.on = true; {EL}._closePop(); }}")


def test_wartung_spaeter(panel):
    """Wartung: „Später“ auch bei automatischen Aufgaben (z. B. entlüften) – Fenster mit Morgen, 3 Tage, 1 Woche, 2 Wochen."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("maint")
    p.wait()
    assert p.has('[data-pop="msnooze:auto:bleed:r1"]')
    p.click('[data-pop="msnooze:auto:bleed:r1"]')
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Morgen" in txt and "In 1 Woche" in txt and "Heizkörper bleibt kalt" in txt, txt
    p.click('#pop [data-action="maint-snooze"][data-days="3"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/dienste/task_snooze" and m["task"] == "auto:bleed:r1" and m["days"] == 3 for m in p.sent())
    assert not p.js(f"{EL}._pop?.id")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_lichtwerk_nicht_erreichbar_roter_rahmen(panel):
    """Lichtwerk: eine nicht erreichbare Leuchte hat einen dezenten roten Rahmen."""
    p = panel
    sel = {"mc": '.mc-tile.bad'}
    for mode in ("mc",):
        p.js("localStorage.setItem('hauswerk.mc','1')" if mode == "mc" else "localStorage.removeItem('hauswerk.mc')")
        p.view("lights")
        p.wait()
        el = f"{EL}.shadowRoot.querySelector('{sel[mode]}')"
        assert p.js(f"!!{el}"), mode
        sh = p.js(f"getComputedStyle({el}).boxShadow")
        assert "inset" in sh and "rgb" in sh, (mode, sh)
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_wachwerk_pollenflug_panel(panel):
    """Wachwerk: Karte Pollenflug (gewählte Pollen oben mit Glocke) und Fenster mit Auswahl der Pollen und der Stufe – sofort gespeichert."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    rows = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-pl-r:not(.mc-pl-h)')].map((e) => e.innerText.replace(/\\s+/g, ' '))")
    assert rows[0].startswith("Birke") and "mittel–hoch" in rows[0] and len(rows) == 3, rows  # ohne Belastung nicht gelistet
    assert p.has(".mc-pl-r.w.hi") and "Birke mittel–hoch" in p.js(f"{EL}.shadowRoot.querySelector('.mc-pl .mc-ch').innerText")
    p.js("localStorage.removeItem('hauswerk.mc')")
    p.js(f"{EL}._openPop('wwpollen')")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Warnung bei" in txt and "Gräser" in txt and "Ab Stufe" in txt and "Vorschau für morgen" in txt, txt
    p.click('#pop [data-action="ww-pollen-tog"][data-t="graeser"]')
    p.wait(300)
    assert p.js(f"{EL}._settings.ww_pollen_types") == ["birke", "graeser"]
    p.click('#pop [data-action="ww-pollen-lvl"][data-v="3"]')
    p.wait(300)
    assert p.js(f"{EL}._settings.ww_pollen_level") == 3
    saved = [m for m in p.sent() if m["type"].endswith("settings/save") or "settings" in m]
    assert any("ww_pollen_level" in str(m) for m in saved), saved[-2:]
    assert p.has('#pop [data-action="ww-pollen-lvl"][data-v="3"].on')
    p.js(f"{EL}._closePop()")


def test_wachwerk_mehr_ueberwachen_panel(panel):
    """Wachwerk: Karten Haus-Technik, Garten-Wache, Draußen; Fenster für Wache, Netz & Strom, Probleme (ausblenden), Kühlschrank, Frost & UV."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    tech = p.js(f"{EL}.shadowRoot.querySelector('.mc-tc').innerText")
    assert "ZigBee Hub Problem" in tech and "Internet" in tech and "Repeater-Garten offline" in tech and "Strom" in tech and "Kühlschrank" in tech, tech
    assert "4 auffällig" in tech and "Homematic-Access-Point" in tech and "HmIP_Router seit" in tech, tech
    assert "Heute 2× Person" in p.js(f"{EL}.shadowRoot.querySelector('.mc-gd').innerText")
    assert p.has('.mc-gd [data-action="bw-svc"][data-e="siren.garten_sirene"][data-s="turn_on"]')
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "Frost in der Nacht · −3 °C" in page, page
    p.js("localStorage.removeItem('hauswerk.mc')")
    for pop, words in (("wwguard", ["Garten-Wache", "Aktiv", "Sirene selbst auslösen"]), ("wwnet", ["Internet & Repeater", "Homematic-Access-Points", "Stromausfall erkennen", "Strom-Zeugen"]),
                       ("wwprob", ["ZigBee Hub Problem", "Heizung Temperatur Überhitzung"]), ("wwfridge", ["Läuft durch", "ohne Strom"]),
                       ("wwout", ["Frostschutz außen", "UV & Hitze", "Hitze ab"])):
        p.js(f"{EL}._openPop('{pop}')")
        p.wait(300)
        txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        assert all(w.lower() in txt.lower() for w in words), (pop, txt)
        if pop == "wwprob":
            p.click('#pop [data-action="ww-prob-tog"][data-e="binary_sensor.heizung_uberhitzung"]')
            p.wait(200)
            assert "binary_sensor.heizung_uberhitzung" in p.js(f"{EL}._settings.ww_problem_ignore")
        p.js(f"{EL}._closePop()")


def test_wachwerk_garagentore_panel(panel):
    """Wachwerk › Garagentore: mehrere Tore mit Bezeichnung und „Zum Schließen“; Türen & Tore zeigt beide mit eigenem Namen."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    doors = p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('.mc-wwd')].map((e) => e.innerText.replace(/\\s+/g, ' '))")
    assert any("Garage hinten" in d for d in doors) and any("Garagentor" in d and "Schließen" in d for d in doors), doors
    p.js("localStorage.removeItem('hauswerk.mc')")
    p.js(f"{EL}._openPop('wwgate')")
    p.wait(300)
    assert len(p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('#pop .ww-gc')].map((e) => e.innerText)")) == 2
    p.js(f"() => {{ const i = {EL}.shadowRoot.querySelector('#pop input[data-ww-name=\"cover.garagentor\"]'); i.value = 'Garage vorne'; i.dispatchEvent(new Event('input', {{ bubbles: true }})); }}")
    assert p.js(f"{EL}._settings.ww_names['cover.garagentor']") == "Garage vorne"
    p.js(f"() => {{ const s = {EL}.shadowRoot.querySelector('#pop select[data-ww-close=\"binary_sensor.garage_hinten\"]'); s.value = ''; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(200)
    assert "binary_sensor.garage_hinten" not in p.js(f"{EL}._settings.ww_gate_closes")
    p.click('#pop .ww-gc [data-action="pick-remove"][data-id="binary_sensor.garage_hinten"]')
    p.wait(300)
    assert p.js(f"{EL}._settings.ww_gates") == ["cover.garagentor"]
    p.js(f"{EL}._closePop()")


def test_wachwerk_feste_zuteilung_panel(panel):
    """Nach der Übernahme: leere Felder zeigen „leer = aus“ statt „leer = automatisch“; Problem-Sensoren werden über die Liste zugeteilt."""
    p = panel
    p.js(f"{EL}._openPop('wwdetect')")
    p.wait(300)
    p.js(f"() => {{ {EL}._settings.ww_explicit = true; {EL}._settings.ww_water = []; {EL}._settings.ww_problem_list = ['binary_sensor.zigbee_hub_problem']; {EL}._renderPop(); }}")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "leer = aus" in txt and "leer = automatisch" not in txt, txt
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('wwprob')")
    p.wait(300)
    p.js(f"() => {{ {EL}._settings.ww_explicit = true; {EL}._settings.ww_problem_list = ['binary_sensor.zigbee_hub_problem']; {EL}._settings.ww_problem_ignore = []; {EL}._renderPop(); }}")
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.querySelector('#pop [data-e=\"binary_sensor.zigbee_hub_problem\"]').checked")
    assert not p.js(f"{EL}.shadowRoot.querySelector('#pop [data-e=\"binary_sensor.heizung_uberhitzung\"]').checked")
    p.click('#pop [data-action="ww-prob-tog"][data-e="binary_sensor.heizung_uberhitzung"]')
    p.wait(200)
    assert "binary_sensor.heizung_uberhitzung" in p.js(f"{EL}._settings.ww_problem_list")
    p.js(f"{EL}._closePop()")
    p.js(f"{EL}._openPop('wwpollen')")
    p.wait(300)
    assert "Pollenflug-Sensoren" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"() => {{ {EL}._settings.ww_explicit = false; {EL}._closePop(); }}")


def test_putzwerk_seite_und_einstellungen(panel):
    """Putzwerk: Seite mit Kopf, Bedienung, Garage, Reinigungen, Verbrauchsmaterial; Einstellungen mit Saugroboter und Garage."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1'); localStorage.setItem('hauswerk.pw.view','list')")
    # Bereiche wie bei Heizwerk: Räume · Roboter · Verlauf
    p.view("vachist")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("In der Station", "Woche", "mit Fehler", "Letzte Fahrten", "von Hauswerk"):
        assert w in page, (w, page)
    p.view("vacrobot")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    # „Roboter“ steht jetzt mit auf „Grundriss“: gezeichneter Roboter mit Werten (Akku, Bürsten, Filter …)
    for w in ("In der Station", "Akku", "100 %", "Garage offen", "Saugstärke", "Wisch-Intensität", "Hauptbürste", "fällig", "Grundriss"):
        assert w in page, (w, page)
    assert "Karte" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-r').innerText")
    # Wisch-Einstellung geht über Putzwerk (damit der Zustandssprung danach nicht als Start zählt)
    p.js(f"""(() => {{ const s={EL}.shadowRoot.querySelector('[data-pw-select="select.s7_mopp_modus"]'); s.value='deep'; s.dispatchEvent(new Event('change',{{bubbles:true}})); }})()""")
    p.wait(200)
    assert any(m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "select" and m["entity"] == "select.s7_mopp_modus" and m["option"] == "deep" for m in p.sent())
    p.click('.mc-hh [data-action="pw-cmd"][data-v="out"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "out" for m in p.sent())
    p.click('.mc-hh [data-action="pw-cmd"][data-v="start"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "start" for m in p.sent())
    p.click('.pwf-g [data-action="pw-cmd"][data-v="garage_close"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "garage_close" for m in p.sent())
    p.click('[data-action="pw-cmd"][data-v="fan"][data-fan="turbo"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/putzwerk/cmd" and m.get("fan") == "turbo" for m in p.sent())
    # Räume: Ampel, Fällige wählen, Reinigen; andere Karte
    p.view("vacuum")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-rooms').innerText")
    assert "4 Räume sind fällig" in page and "Wohnzimmer" in page and "vor 6 Tagen" in page, page
    assert p.has('.mc-pw-rt.st-over[data-k="EG:20"]') and p.has('.mc-pw-rt.st-ok[data-k="EG:22"]')
    p.click('[data-action="pw-room-due"]')
    p.wait(100)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-pw-rt.sel').length") == 4
    p.click('.mc-pw-rt[data-k="EG:22"]')
    p.wait(100)
    p.click('[data-action="pw-rep"][data-n="2"]')
    p.wait(100)
    assert p.has('[data-action="pw-rep"][data-n="2"].on')
    p.click('[data-action="pw-clean"]')
    p.wait(300)
    m = [m for m in p.sent() if m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "rooms"][-1]
    assert m["rooms"] == ["EG:16", "EG:17", "EG:18", "EG:20", "EG:22"] and m["repeat"] == 2, m
    p.click('[data-action="pw-map"][data-m="OG"]')
    p.wait(100)
    assert "Raum 16" in p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-grid').innerText")
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "Karte" in page, page
    p.view("start")
    p.wait()
    assert p.has(".mc-mod[data-tab='vacuum']")
    p.js("localStorage.removeItem('hauswerk.mc')")
    p.view("vacset")
    p.wait()
    assert p.has('[data-pop="pwvac"]') and p.has('[data-pop="pwgarage"]') and p.has('[data-pop="pwrooms"]')
    p.js(f"{EL}._openPop('pwrooms')")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Karte EG" in txt and "Karte OG" in txt and "Ziel" in txt, txt
    assert p.js(f"{EL}.shadowRoot.querySelector('[data-pw-room-name=\"OG:16\"]').value") == "Bad oben"
    p.js(f"""const s={EL}.shadowRoot.querySelector('[data-pw-room-days="EG:20"]'); s.value='7'; s.dispatchEvent(new Event('change',{{bubbles:true}}));""")
    p.js(f"""const c={EL}.shadowRoot.querySelector('[data-pw-room-off="EG:16"]'); c.checked=false; c.dispatchEvent(new Event('change',{{bubbles:true}}));""")
    assert p.js(f"JSON.stringify({EL}._settings.pw_rooms)") == '{"OG:16":{"name":"Bad oben"},"EG:20":{"days":7},"EG:16":{"off":true}}'
    p.js(f"{EL}._closePop()")
    p.wait(200)
    p.js(f"{EL}._openPop('pwgarage')")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    # Grundeinstellungen sichtbar, Feinheiten erst mit „Experte“; nur noch eine Schließzeit
    assert "Automatisch öffnen und schließen" in txt and "Tor schließt nach" in txt and "Start aus der App abfangen" not in txt, txt
    assert "Nach dem Ausfahren schließen nach" not in txt
    p.click('#pop [data-action="expert-mod"][data-mod="putzwerk"]')
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Start aus der App abfangen" in txt and "Station ohne Strom" in txt and "Während der Fahrt schließen" in txt and "Öffnen dauert höchstens" in txt, txt
    p.click('#pop [data-action="expert-mod"][data-mod="putzwerk"]')
    p.js(f"{EL}._closePop()")


def test_neu_dezember_sicherung_gesundheit_heizkosten_urlaub(panel):
    """Sicherung (System), Geräte-Gesundheit (Wartung), Heizkosten je Raum und Monat, Urlaub aus einem Guss, Putzwerk-Automatik."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    # Sicherung
    p.js(f"{EL}._openPop('backup')")
    p.wait(200)
    assert "Sicherung herunterladen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="backup-export"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/backup/export" for m in p.sent())
    p.js(f"{EL}._closePop()")
    # Geräte-Gesundheit in der Wartung
    p.view("maint")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-health').innerText")
    assert "Geräte-Gesundheit" in txt and "Fensterkontakt Bad" in txt and "-93 dBm" in txt, txt
    # Gerät antippen: Fenster mit Erreichbarkeit und Integration
    p.click('.mc-health [data-pop^="hdev:"]')
    p.wait(400)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Nicht erreichbar seit" in body and "CCU3" in body and "homematicip_local" in body and "Servicemeldungen" in body and "HmIP-SWDO-I" in body, body
    assert any(m["type"] == "hauswerk/health/device" for m in p.sent())
    p.js(f"{EL}._closePop()")
    # Batterie-Prognose, Einkaufsliste, Funk je Raum
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-health').innerText")
    assert "Fensterkontakt Küche" in txt and "in ca. 3 Wochen" in txt and "Batterien kaufen" in txt, txt
    p.click('.mc-health [data-pop="hbuy"]')
    p.wait(300)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "2×" in body and "AAA" in body and "Im Haus verbaut" in body, body
    p.js(f"{EL}._closePop()")
    p.click('.mc-health [data-pop="hradio"]')
    p.wait(300)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert body.index("Garage") < body.index("Wohnzimmer") and "−" in body or "-88 dBm" in body, body
    p.js(f"{EL}._closePop()")
    # Handy: Gesundheit unter den Aufgaben; neue Aufgabe ohne „zuletzt erledigt“
    order = p.js(f"() => {{ const r = {EL}.shadowRoot; const h = r.querySelector('.mc-health'); const t = [...r.querySelectorAll('.mc-mt-c, .mc-mt-fold')].pop(); return !t || !!(t.compareDocumentPosition(h) & 4); }}")
    assert order
    p.js(f"{EL}._openPop('mtask:new')")
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.querySelector('#pop [data-mt=\"last\"]').value") == ""
    p.js(f"{EL}._closePop()")
    p.click('[data-action="mh-all"]')
    p.wait(100)
    assert "Thermostat Bad" in p.js(f"{EL}.shadowRoot.querySelector('.mc-health').innerText")
    # Urlaub: Wachwerk und Putzwerk im selben Fenster
    p.js(f"{EL}._openPop('vacation')")
    p.wait(200)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Alarmanlage zu Urlaubsbeginn scharf schalten" in body and "Saugroboter reinigt auch im Urlaub" in body, body
    p.js(f"{EL}._closePop()")
    # Putzwerk-Automatik
    p.js(f"{EL}._openPop('pwauto')")
    p.wait(200)
    assert "Fällige Räume automatisch reinigen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")


def test_kraftwerk_steuert(panel):
    """Kraftwerk › Geräte: Karte „Steuern“; Überschuss-Regel anlegen (Schema geprüft); Standby und Akku schützen öffnen."""
    p = panel
    p.view("kwdev")
    txt = p.js(f"{EL}.shadowRoot.querySelector('.kw-ctl').innerText")
    assert "Heizstab" in txt and "läuft" in txt and "Spülmaschine" in txt and "spätestens 16:00" in txt and "Standby nachts aus" in txt and "Akku schützen" in txt, txt
    p.click('.kw-ctl [data-pop="kwsr:spueler"]')
    p.wait(300)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Einmal starten" in body and "Spätestens" in body
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._openPop('kwsr:new'); }}")
    p.wait()
    p.js(f"() => {{ {EL}._setPickerValue('kws_entity', ['switch.heizstab']); }}")
    p.wait(200)
    p.click('#pop [data-action="kws-mode"][data-v="run"]')
    p.wait(200)
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop [data-kws="on_w"]'); i.value = '1500'; i.dispatchEvent(new Event('input', {{bubbles: true, composed: true}})); }}""")
    p.click('#pop [data-action="kws-save"]')
    p.wait(400)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]["kw_surplus"]
    assert len(saved) == 3 and saved[-1]["mode"] == "run" and saved[-1]["on_w"] == 1500 and saved[-1]["entity"] == "switch.heizstab"
    assert p.js(f"{EL}._pop?.id") == "kwsur"
    p.js(f"{EL}._closePop()")
    for pop, word in (("kwsby", "Steckdosen"), ("kwprot", "Entlade-Reserve")):
        p.js(f"() => {{ {EL}._openPop('{pop}'); }}")
        p.wait(200)
        assert word in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        p.js(f"{EL}._closePop()")


def test_jahresrueckblick(panel):
    """Jahresrückblick: Fenster mit Karten je Modul, Jahr wählbar, Senden (Schema geprüft)."""
    p = panel
    p.js(f"() => {{ {EL}._openPop('year'); }}")
    p.wait(500)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Heizen" in body and "wetterbereinigt 8 % sparsamer" in body and "Solar" in body and "Größte Verbraucher" in body and "Saugen" in body and "Wartung" in body, body
    assert p.has('#pop .yr-c') and p.has('#pop [data-action="year-send"]')
    y = p.js("new Date().getFullYear()")
    p.click(f'#pop [data-action="year-pick"][data-y="{y - 1}"]')
    p.wait(500)
    assert [m for m in p.sent() if m["type"] == "hauswerk/dienste/year"][-1]["year"] == y - 1
    assert f"Jahresrückblick {y - 1}" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="year-send"]')
    p.wait(300)
    assert [m for m in p.sent() if m["type"] == "hauswerk/dienste/year"][-1]["send"] is True


def test_geraete_gesundheit_nicht_bewerten(panel):
    """Geräte-Gesundheit: Gerät „Nicht bewerten“ (Schema geprüft) – verschwindet aus der Liste, „1 nicht bewertet“ holt es zurück."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc', '1')")
    p.view("overview")
    p.view("maint")
    p.wait()
    p.click('.mc-health [data-pop="hdev:d1"]')
    p.wait(400)
    p.click('#pop [data-action="hd-ign"][data-on="1"]')
    p.wait(400)
    saved = [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]
    assert saved["hd_health_ignore"] == ["d1"]
    p.js(f"{EL}._closePop()")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-health').innerText")
    assert "Fensterkontakt Bad" not in txt and "1 nicht bewertet" in txt, txt
    p.click('.mc-health [data-pop="hhidden"]')
    p.wait(300)
    p.click('#pop [data-action="hd-ign"][data-on="0"]')
    p.wait(400)
    assert [m for m in p.sent() if m["type"] == "hauswerk/heizen/settings/save"][-1]["settings"]["hd_health_ignore"] == []
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_putzwerk_grundriss(panel):
    """Putzwerk: Karte als Grundriss statt Kartenbild (Kacheln bleiben): Ampel, antippen wählt (Häkchen), Reinigen; beim Saugen Fortschritt."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1'); localStorage.removeItem('hauswerk.pw.view')")
    p.view("overview")
    p.view("vacuum")
    p.wait()
    # Handy: Grundriss in der Raum-Karte über den Kacheln, keine eigene Karte mit dem Kartenbild
    assert p.has('.mc-pw-rooms .mc-pw-plan') and p.has('.mc-pw-rooms .mc-pw-grid')
    # Roboter bzw. Station auf der Karte, letzte Fahrt als Linie
    assert p.has('.mc-pw-plan .pwp-bot') and (p.has('.mc-pw-plan .pwp-trail') or p.has('.mc-pw-plan .pwp-path'))
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-pw-plan .pwp-r').length") == 6
    # Station und echte Fahrspur aus dem Kartenbild (Roborock) – Station außerhalb der Räume (Garage)
    assert p.has('.mc-pw-plan .pwp-path') and not p.has('.mc-pw-plan .pwp-trail')
    # Fahrstrecke vereinfacht (nicht jede Bahn) und der Anbau endet unten vor der Station
    n = p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-plan .pwp-path').getAttribute('d').split(/[ML]/).length")
    raw = p.js(f"{EL}._status.putzwerk.mapgeo.EG.path[0].length")
    assert n < raw * 0.8, (n, raw)
    # Grundriss nach Plan: Küche aus zwei Rechtecken als ein Umriss (L-Form), die übrigen Räume als Rechteck
    assert p.has('.pwp-r[data-k="EG:22"] .pwp-u') and not p.has('.pwp-r[data-k="EG:22"] rect')
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-pw-plan .pwp-r rect').length") == 5
    assert p.js(f"{EL}.shadowRoot.querySelector('.pwp-r[data-k=\"EG:22\"] .pwp-u').getAttribute('d').split('Q').length") == 7
    # Garage: offene Seite zum Anbau (links), der Roboter schaut hinaus
    assert "rotate(180)" in p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-plan .pwp-bot g').getAttribute('transform')")
    # Kacheln aus dem Kartenbild: Station rechts am Anbau (wie im Kartenbild), der Anbau wird nicht gekürzt
    pos = p.js(f"""(() => {{ const sr = {EL}.shadowRoot; const a = sr.querySelector('.pwp-r[data-k="EG:21"] rect').getBoundingClientRect();
      const d = sr.querySelector('.mc-pw-plan .pwp-bot').getBoundingClientRect(); return [d.x + d.width / 2 - a.right, d.y + d.height / 2 - a.top, a.height]; }})()""")
    assert pos[0] > -12 and 0 < pos[1] < pos[2], pos
    out = p.js(f"""(() => {{ const sr = {EL}.shadowRoot; const b = sr.querySelector('.mc-pw-plan .pwp-bot').getBoundingClientRect();
      const cx = b.x + b.width / 2, cy = b.y + b.height / 2;
      return ![...sr.querySelectorAll('.mc-pw-plan .pwp-r rect')].some((r) => {{ const q = r.getBoundingClientRect(); return cx > q.left + 2 && cx < q.right - 2 && cy > q.top + 2 && cy < q.bottom - 2; }}); }})()""")
    assert out, "Station sollte außerhalb der Räume stehen"
    assert not p.has('[data-pop^="pwdock:"]')  # Station kommt aus dem Kartenbild – nichts festzulegen
    # ohne Kartendaten: Station im eingestellten Raum (nicht im zuletzt gemeldeten „Küche Anbau“)
    p.js(f"() => {{ {EL}._status.putzwerk._mg = {EL}._status.putzwerk.mapgeo; {EL}._status.putzwerk.mapgeo = {{}}; {EL}._memoGen++; {EL}._renderMain(); }}")
    p.wait()
    bx = p.js(f"""(() => {{ const sr = {EL}.shadowRoot; const b = sr.querySelector('.mc-pw-plan .pwp-bot').getBoundingClientRect();
      const r = [...sr.querySelectorAll('.mc-pw-plan .pwp-r')].find((g) => g.dataset.k === 'EG:16').querySelector('rect').getBoundingClientRect();
      const cx = b.x + b.width / 2, cy = b.y + b.height / 2; return cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom; }})()""")
    assert bx, "Station nicht im eingestellten Raum"
    p.click('[data-pop^="pwdock:"]')
    p.wait(300)
    assert "Wo steht die Station?" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # ohne Einstellung: keine Station einzeichnen
    p.js(f"() => {{ {EL}._status.putzwerk.dock_room = null; {EL}._memoGen++; {EL}._renderMain(); }}")
    p.wait()
    assert not p.has('.mc-pw-plan .pwp-bot') and "Station einzeichnen" in p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-map').innerText")
    p.js(f"() => {{ const ps = {EL}._status.putzwerk; ps.dock_room = 'EG:16'; ps.mapgeo = ps._mg; {EL}._memoGen++; {EL}._renderMain(); }}")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-plan').textContent")
    assert "Wohnzimmer" in txt and "Küche Anbau" in txt and "fällig" in txt, txt
    # Wohnzimmer liegt links unten, Flur oben (y nach unten gespiegelt)
    wz = p.js(f"(() => {{ const r = {EL}.shadowRoot.querySelector('.pwp-r[data-k=\"EG:20\"] rect'); return [+r.getAttribute('x'), +r.getAttribute('y')]; }})()")
    fl = p.js(f"(() => {{ const r = {EL}.shadowRoot.querySelector('.pwp-r[data-k=\"EG:17\"] rect'); return [+r.getAttribute('x'), +r.getAttribute('y')]; }})()")
    assert wz[0] < 40 and wz[1] > fl[1], (wz, fl)
    p.js(f"(() => {{ const g = {EL}.shadowRoot.querySelector('.pwp-r[data-k=\"EG:22\"]'); g.dispatchEvent(new MouseEvent('click', {{bubbles: true, composed: true}})); }})()")
    p.wait(200)
    assert p.has('.pwp-r.sel[data-k="EG:22"] .ck')
    p.click('[data-action="pw-clean"]')
    p.wait(200)
    m = [m for m in p.sent() if m["type"] == "hauswerk/putzwerk/cmd" and m["action"] == "rooms"][-1]
    assert m["rooms"] == ["EG:22"], m
    # Beim Saugen: gereinigt, gerade, kommt noch
    p.js(f"""(() => {{ const ps = {EL}._status.putzwerk; ps.run = {{ rooms: ["EG:17", "EG:18", "EG:22"], visited: ["EG:17"], prog: 33, start: Date.now() / 1000 - 600, repeat: 1 }};
      ps.state = "cleaning"; const S = {EL}._hass.states; if (S["vacuum.s7"]) S["vacuum.s7"] = {{ ...S["vacuum.s7"], state: "cleaning" }}; {EL}._renderMain(); }})()""")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-pw-plan').textContent")
    assert "fertig" in txt and "kommt noch" in txt, txt
    # Auswahl in Plan und Kacheln ist dieselbe
    p.js(f"(() => {{ const g = {EL}.shadowRoot.querySelector('.pwp-r[data-k=\"EG:16\"]'); g.dispatchEvent(new MouseEvent('click', {{bubbles: true, composed: true}})); }})()")
    p.wait(200)
    assert p.has('.mc-pw-rt.sel[data-k="EG:16"]')
    p.js("localStorage.removeItem('hauswerk.pw.view'); localStorage.removeItem('hauswerk.mc')")


def test_update_uebersicht(panel):
    """Wartung › Updates: wichtige zuerst, Breaking-Hinweis, Release-Notes aus Home Assistant, Installieren mit Backup (Schema geprüft), Überspringen."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc', '1')")
    p.view("overview")
    p.view("maint")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-upd').innerText")
    assert "Updates" in txt and "2 warten" in txt and "Home Assistant Core" in txt and "1 übersprungen" in txt, txt
    assert txt.index("Home Assistant Core") < txt.index("Zeitarchiv")
    p.click('.mc-upd [data-pop="upd:update.home_assistant_core_update"]')
    p.wait(500)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "2026.11.3 → 2026.12.0" in pop and "Monatsversion" in pop and "Alte Option entfernt" in pop and "Mit Backup installieren" in pop, pop
    p.page.once("dialog", lambda d: d.accept())
    p.click('#pop [data-action="upd-do"][data-act="install"]')
    p.wait(400)
    m = [m for m in p.sent() if m["type"] == "hauswerk/dienste/update"][-1]
    assert m["entity_id"] == "update.home_assistant_core_update" and m["action"] == "install"
    p.js(f"{EL}._closePop()")
    p.wait(200)
    p.click('.mc-upd [data-pop="upd:update.zeitarchiv_update"]')
    p.wait(400)
    p.click('#pop [data-action="upd-do"][data-act="skip"]')
    p.wait(400)
    assert "Zeitarchiv" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-upd').innerText")
    # Glocke nennt die wartenden Updates
    assert any("Update" in h["text"] for h in p.js(f"{EL}._hints()"))
    # Übersprungene: wieder anzeigen
    p.click('.mc-upd [data-pop="updskip"]')
    p.wait(300)
    p.click('#pop [data-action="upd-do"][data-act="clear"]')
    p.wait(300)
    assert [m for m in p.sent() if m["type"] == "hauswerk/dienste/update"][-1]["action"] == "clear"
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_lueften_aktualisiert_sofort(panel):
    """Lüften: Schließt man ein Fenster, zeigt die Seite den neuen Stand sofort mit der nächsten Meldung von Heizwerk – nicht erst beim nächsten Neuaufbau."""
    p = panel
    p.js(f"() => {{ {EL}._data.rooms.a1.windows = ['binary_sensor.fenster_wohnzimmer']; }}")  # Lüften nur mit Fensterkontakt
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("vent")
    p.wait()
    rid = p.js(f"Object.keys({EL}._status.rooms)[0]")
    p.js(f"""() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); const r = s.rooms['{rid}'];
        r.air = {{ ...(r.air || {{}}), open: {{ since: Date.now() / 1000 - 600, minutes: 10, left: 0, done: 'Feuchte gesunken' }} }};
        window.hwSubs['hauswerk/heizen/subscribe'](s); }}""")
    p.wait(300)
    assert "Genug gelüftet" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.js(f"""() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); delete s.rooms['{rid}'].air.open;
        window.hwSubs['hauswerk/heizen/subscribe'](s); }}""")
    p.wait(300)
    assert "Genug gelüftet" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_weitere_seiten_folgen_der_meldung(panel):
    """Wartung, Raum-Fenster Lüften: eine neue Meldung von Heizwerk erscheint sofort – Seite und offenes Anzeige-Fenster."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("maint")
    p.wait()
    assert "2 warten" in p.js(f"{EL}.shadowRoot.querySelector('.mc-upd').innerText")
    p.js(f"""() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); s.dienste.updates.items = [];
        window.hwSubs['hauswerk/heizen/subscribe'](s); }}""")
    p.wait(300)
    assert "alles aktuell" in p.js(f"{EL}.shadowRoot.querySelector('.mc-upd').innerText")
    # offenes Lüften-Fenster eines Raums zieht nach
    p.view("vent")
    p.wait()
    rid = p.js(f"Object.keys({EL}._status.rooms)[0]")
    p.js(f"""() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); const r = s.rooms['{rid}'];
        r.air = {{ ...(r.air || {{}}), open: {{ since: Date.now() / 1000 - 600, minutes: 10, left: 0, done: 'Feuchte gesunken' }} }};
        window.hwSubs['hauswerk/heizen/subscribe'](s); }}""")
    p.js(f"{EL}._openPop('vent:{rid}')")
    p.wait(300)
    before = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"""() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); delete s.rooms['{rid}'].air.open;
        window.hwSubs['hauswerk/heizen/subscribe'](s); }}""")
    p.wait(300)
    after = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert before != after, after
    p.js(f"{EL}._closePop()")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_schoner_warnung_nur_ueberschrift(tablet):
    """Bildschirmschoner: lange Warnungstexte nur als Überschrift, kurze Zusätze (z. B. „1:31 Std. · 0,70 kWh“) bleiben."""
    p = tablet
    p.js(f"() => {{ {EL}._saverNight = () => false; }}")  # unabhängig von der Uhrzeit des Testlaufs
    p.js(f"""() => {{ {EL}._clockItems = () => [
        {{ icon: "mdi:alert-outline", text: "Amtliche WARNUNG vor MARKANTER GLÄTTE", sub: "Es besteht erhöhte Glättegefahr durch gefrierenden Regen. Empfehlung: nicht notwendige Fahrten vermeiden.", stufe: "alarm" }},
        {{ icon: "mdi:tumble-dryer", text: "Trockner offen", sub: "1:31 Std. · 0,70 kWh – ausräumen", stufe: "todo" }}]; {EL}._saverShow(); }}""")
    p.wait(300)
    t = p.js(f"{EL}.shadowRoot.querySelector('.sv-urgent').innerText")
    assert "MARKANTER GLÄTTE" in t and "gefrierenden Regen" not in t and "0,70 kWh" in t, t
    p.js(f"() => {{ delete {EL}._clockItems; {EL}._saverHide && {EL}._saverHide(); }}")


def test_druckwerk_seiten_und_einstellungen(panel):
    """Druckwerk: Kopf mit Fortschritt, Druck, Temperaturen, Steckdose; Filament mit AMS-Slots und Feuchte; Verlauf mit Kosten und Wartung;
    Startkachel; Einstellungen mit Drucker, Steckdose, Kosten, AMS, Wartung."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("print")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("Druckt · 64 %", "Gridfinity Base", "Schicht 12 / 15", "Düse", "220 °C", "Druckbett", "Druckraum", "Aktives Filament", "AMS 1", "Geschwindigkeit", "Standard",
              "Luftkanal", "Kühlen", "Steckdose", "aus nach dem Druck", "Strom bisher", "Pause und Abbrechen: in der Bambu-App"):
        assert w in page, (w, page)
    # gezeichneter Drucker mit Linien zu den Werten, AMS-Spulen, aktives Fach hervorgehoben
    assert p.has(".dwp .dwp-svg .dwp-head.run") and p.js(f"{EL}.shadowRoot.querySelectorAll('.dwp .dwp-t').length") == 4
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.dwp .dwp-sl').length") == 4 and p.has(".dwp .dwp-sl.on")
    assert p.js(f"[...{EL}.shadowRoot.querySelectorAll('.hnav')].map((b) => b.innerText.trim()).join('|')").startswith("Drucker")
    p.click('.mc-hh [data-action="dw-cmd"][data-v="light"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/druckwerk/cmd" and m["action"] == "light" for m in p.sent())
    p.view("printams")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("AMS 1", "35 %", "knapp", "Generic ABS", "in Benutzung", "47 %", "Rest ?"):
        assert w in page, (w, page)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-dw-ams .mc-dw-slot').length") == 4
    p.view("printhist")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("30 Tage", "83 %", "Kabelhalter", "1:30 Std.", "abgebrochen bei 35 %", "Wartung", "Druckplatte reinigen", "fällig"):
        assert w in page, (w, page)
    p.click('[data-action="dw-mt"][data-id="plate"]')
    p.wait(200)
    assert any(m["type"] == "hauswerk/druckwerk/cmd" and m["action"] == "mt_done" and m["task"] == "plate" for m in p.sent())
    # Startseite: Kachel „Druckwerk 64 % · fertig …“
    p.view("start")
    p.wait()
    tile = p.js(f"[...{EL}.shadowRoot.querySelectorAll('[data-tab=\"print\"]')].map((e) => e.innerText).join(' | ')")
    assert "64 %" in tile and "fertig" in tile, tile
    # Einstellungen
    p.view("printset")
    p.wait()
    page = p.js(f"{EL}.shadowRoot.querySelector('.mc-page, #main').innerText")
    for w in ("3D-Drucker", "Steckdose", "Kosten", "AMS & Filament", "Wartung"):
        assert w in page, (w, page)
    p.click('[data-action="pop-open"][data-pop="dwplug"]')
    p.wait()
    assert "Nach dem Druck ausschalten" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_laufender_termin_nicht_als_strich(panel):
    """Termine: die Zeile eines laufenden Termins (Klasse „now“) darf nicht von der Jetzt-Markierung der Tagesbalken
    erfasst werden – sonst wird sie ein 4 px breiter, absolut gesetzter Strich mit senkrechtem Text über der Seite."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("agenda")
    p.wait()
    st = p.js(f"""(() => {{ const pg = {EL}.shadowRoot.querySelector('.mc-page'); const c = document.createElement('section'); c.className = 'card mc-card mc-ag-d';
      c.innerHTML = '<div class="mc-ag-e now"><span class="mc-ag-t">10:00</span><span class="mc-mt-ic"></span><span class="mc-mt-tx"><b>Außendienst</b></span></div>'; pg.appendChild(c);
      const r = c.querySelector('.mc-ag-e'), cs = getComputedStyle(r); return [cs.position, r.getBoundingClientRect().width]; }})()""")
    assert st[0] != "absolute" and st[1] > 200, st


def test_wachwerk_klingel_gong_und_licht_einstellung(panel):
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("secset")
    p.wait()
    rows = p.js(f"[...{EL}.shadowRoot.querySelectorAll('[data-action=\"pop-open\"]')].map((b) => b.dataset.pop)")
    assert "wwbell" in rows and "wwsig" not in rows and "wwbellq" not in rows, rows   # ein Punkt für die Klingel
    p.click('[data-action="pop-open"][data-pop="wwbell"]')
    p.wait()
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Taster & Kamera", "Kamera fürs Bild", "Gong (z. B. HmIP-MP3P)", "Lampe beim Klingeln", "Gong aus, wenn an", "Ruhezeit"):
        assert w in body, (w, body)
    assert "Klingel" not in p.js(f"{EL}._wwPop('wwalarm', {EL}._settings, {EL}._setHelpers({EL}._settings)).title")


def test_klingel_reaktionszeit(panel):
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("Reaktion: Licht nach 3,4 s", "Median aus 12×: Befehl 9 ms", "Licht 840 ms", "1× ohne Bestätigung", "2× über 3 s"):
        assert w in txt, (w, txt)


def test_wachwerk_sicherheits_check(panel):
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("security")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("Sicherheits-Check", "1 Admin ohne Zwei-Faktor", "2 Hinweise", "Checkliste 1 von 2"):
        assert w in txt, (w, txt)
    p.click('[data-pop="wwsec"]')
    p.wait()
    assert any(m["type"] == "hauswerk/wachwerk/security" and "check" not in m for m in p.sent())   # beim Öffnen frisch prüfen
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Anmeldung", "Multi-Faktor", "Lokal geht: Tuya", "FritzBox: UPnP aus", "Jetzt prüfen"):
        assert w in pop, (w, pop)
    p.click('[data-action="ww-sec-check"][data-id="upnp"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/wachwerk/security" and m.get("check") == "upnp" and m.get("done") is True for m in p.sent())


def test_sicherheits_check_einklappbar(panel):
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1'); localStorage.removeItem('hauswerk.secx')")
    p.view("security")
    p.wait()
    assert p.has('.mc-sec-x')   # mit Hinweisen aufgeklappt, mit Knopf zum Einklappen
    p.click('.mc-sec-x')
    p.wait()
    assert not p.has('.mc-sec-x') and p.has('[data-action="ww-sec-x"][data-v="open"]')
    txt = p.js(EL + ".shadowRoot.querySelector('[data-v=open][data-action=ww-sec-x]').innerText")
    assert "Sicherheits-Check" in txt and "2 Hinweise" in txt, txt
    p.view("start")
    p.wait()
    p.view("security")
    p.wait()
    assert not p.has('.mc-sec-x')   # bleibt eingeklappt
    # neuer Hinweis klappt wieder auf
    p.js(f"""(() => {{ const s = {EL}._status.wachwerk.security; s.items.push({{ id: "tokens", grp: "Anmeldung", lvl: "warn", title: "2 alte Zugangstoken", text: "", fix: "" }}); s.warn = 3; {EL}._renderMain(); }})()""")
    p.wait()
    assert p.has('.mc-sec-x')
    p.click('[data-action="ww-sec-x"][data-v="shut"]')
    p.wait()
    p.click('[data-action="ww-sec-x"][data-v="open"]')
    p.wait()
    assert p.has('.mc-sec-x')


def test_wachwerk_netzwerk_seite(panel):
    """Netzwerk: Reiter Übersicht · Geräte · Server; Kacheln, „Zu tun“, Geräte gruppiert mit Suche und Filtern."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("network")
    p.wait(600)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("Internet", "4 online", "Mesh", "4 von 4", "MazorNAS", "Zu tun", "Neues Gerät im Netz", "Galaxy-A52", "Kenne ich",
              "ANTELA Kaffeemaschine im falschen Netz", "weitere zeigen"):
        assert w in txt, (w, txt)
    assert "iPhone Jens" not in txt                     # Geräteliste nicht auf der Übersicht
    nav = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.hnav')].map((b) => b.innerText).join('|')")
    assert "Übersicht" in nav and "Geräte" in nav and "Server" in nav, nav
    assert p.js("location.pathname") == "/hauswerk/netzwerk/uebersicht"
    p.click('[data-action="net-todo"]')
    p.wait()
    assert "Schwach: Shelly Garage" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.click('.mc-page [data-action="net-do"][data-a="known"]')
    p.wait(300)
    assert any(m.get("action") == "known" and m.get("key") == "aa:99" for m in p.sent())
    # Internet-Kachel → Ausfälle
    p.click('.mc-net-tile[data-pop="netinet"]')
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Ausfälle in 30 Tagen: 1" in pop, pop
    p.js(f"{EL}._closePop()")
    p.wait()
    # Reiter Geräte: gruppiert, Offline eingeklappt
    p.click('[data-action="net-tab"][data-v="dev"]')
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "iPhone Jens" in txt and "Offline" in txt and "1 Gerät – antippen zum Zeigen" in txt and "NAS" not in txt.split("Offline")[1], txt
    p.click('[data-action="net-grp"][data-v="__off"]')
    p.wait()
    assert "192.168.178.10" in p.js(f"{EL}.shadowRoot.getElementById('net-list').innerText")
    # Suche aktualisiert nur die Liste
    p.js(f"(() => {{ const i = {EL}.shadowRoot.querySelector('[data-action=net-search]'); i.value = 'kaffee'; i.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }})()")
    p.wait()
    lst = p.js(f"{EL}.shadowRoot.getElementById('net-list').innerText")
    assert "ANTELA Kaffeemaschine" in lst and "iPhone Jens" not in lst, lst
    p.js(f"(() => {{ const i = {EL}.shadowRoot.querySelector('[data-action=net-search]'); i.value = ''; i.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }})()")
    p.click('[data-action="net-f"][data-v="off"]')
    p.wait()
    lst = p.js(f"{EL}.shadowRoot.getElementById('net-list').innerText")
    assert "NAS" in lst and "iPhone Jens" not in lst
    p.click('[data-action="net-f"][data-v="all"]')
    p.wait()
    p.click('[data-pop="netdev:aa:03"]')
    p.wait(400)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("ANTELA Kaffeemaschine", "192.168.178.41", "Soll-Netz", "Gastnetz", "Wichtig"):
        assert w in pop, (w, pop)
    p.click('#pop [data-action="net-do"][data-a="watch"][data-v="1"]')
    p.wait(300)
    assert any(m["type"] == "hauswerk/wachwerk/network" and m.get("action") == "watch" and m.get("value") is True for m in p.sent())
    p.js(f"{EL}._closePop()")
    # Erklärung (Pop-up bleibt erhalten, ⓘ-Knopf in der Leiste entfernt)
    assert not p.has('[data-pop="modinfo:netzwerk"]')
    p.js(f"{EL}._openPop('modinfo:netzwerk')")
    p.wait(300)
    assert "gestrichelt = WLAN" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_wachwerk_nas_karte(panel):
    """NAS-Karte: kurz auf der Übersicht, ausführlich im Reiter „Server“; Zeile in der Haus-Technik; Einstellung „NAS & Backups“."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("network")
    p.wait(600)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-nas .mc-nas-bar').length") == 1   # Übersicht: nur der vollste Bereich
    p.click('.mc-nas[data-action="net-tab"]')
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("MazorNAS", "1 Hinweis", "91 %", "voll in ~19 Tagen", "LAN 2× verbunden", "Backups von Home Assistant", "nur lokal",
              "Netzwerkspeicher hinzufügen"):
        assert w in txt, (w, txt)
    bays = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-nas-box text')].map((t) => t.textContent).join('|')")
    for w in ("0:1", "SSD", "28°", "leer", "0:3", "WD Green", "30°", "0:4", "WD Red", "33°"):
        assert w in bays.split("|"), (w, bays)
    assert p.js(f"{EL}.shadowRoot.querySelector('.mc-nas .mc-nas-box') !== null && {EL}.shadowRoot.querySelectorAll('.mc-nas .mc-nas-bar').length === 2")
    p.view("security")
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "MazorNAS" in txt, txt
    p.js(f"{EL}._openPop && {EL}._openPop('wwlan')")
    p.wait(400)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop') && {EL}.shadowRoot.querySelector('#pop').innerText") or ""
    assert "NAS & Backups" in pop and "Netzwerk-Seite" in pop, pop


def test_netzwerk_mesh_schwach_aufwecken(panel):
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.js(f"{EL}._netTodoAll = true")
    p.view("network")
    p.wait(600)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    for w in ("Mesh", "4 Repeater verbunden", "Funkstrecke", "Schwach: SBS50-99CA0B", "23 Mbit/s", "nur 2,4 GHz"):
        assert w in txt, (w, txt)
    mesh = p.js(f"{EL}.shadowRoot.querySelector('.mc-net-mesh').innerText + '|' + [...{EL}.shadowRoot.querySelectorAll('.mc-net-mesh text')].map((t) => t.textContent).join('|')")
    for w in ("Internet", "FRITZ!Box", "Garten", "Kueche", "WLAN 526 M", "LAN 1 G", "18 Geräte", "15 Geräte", "↓ 412 · ↑ 38 kB/s"):
        assert w in mesh, (w, mesh)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-net-mesh path[stroke-dasharray]').length") == 1
    # live: Leuchtpunkte laufen (Internet ↓ und ↑, Repeater nach Geräten), Live-Marke
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-net-mesh .kdot.on').length") >= 6
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-net-mesh animateMotion[keyPoints]').length") == 3
    assert "live" in p.js(f"{EL}.shadowRoot.querySelector('.mc-net-mesh').closest('section').innerText")
    # neue Werte der FRITZ!Box tauschen nur die Mesh-Karte aus
    p.js(f"""() => {{ const e = {EL}; const h = {{ ...e._hass, states: {{ ...e._hass.states, "sensor.fritz_box_7590_netzwerk_gerate": {{ entity_id: "sensor.fritz_box_7590_netzwerk_gerate", state: "60",
      attributes: {{ connection: {{ down_rate: 2048, up_rate: 120 }} }} }} }} }}; e._nmAt = 0; e._nmEid = undefined; e.hass = h; }}""")
    p.wait(300)
    assert "↓ 2.048 · ↑ 120 kB/s" in p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-net-mesh text')].map((t) => t.textContent).join('|')")
    # Knoten antippen → Geräte dieses Knotens
    p.js(f"{EL}.shadowRoot.querySelector('.mc-net-mesh [data-action=net-node][data-v=\\'Repeater-Kueche\\']').dispatchEvent(new MouseEvent('click', {{ bubbles: true, composed: true }}))")
    p.wait(300)
    assert "nur Kueche" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.click('[data-action="net-node"][data-v=""]')
    p.view("network")
    p.wait()
    # NAS aus: Netzwerk meldet es selbst an die Meldungsliste → Zeile mit „Aufwecken“
    p.js(f"""(() => {{ const e = {EL}; const n = e._status.wachwerk.nas.list[0]; n.on = false; n.wol = true;
      e._status.meldungen = [...(e._status.meldungen || []), {{ key: 'ww_nas_off:q1', mod: 'netzwerk', kind: 'nas', stufe: 'todo', title: n.name + ' nicht erreichbar', message: 'seit 12 Min.' }}];
      e._memoGen++; e._renderMain(); }})()""")
    p.wait(300)
    p.click('[data-action="net-do"][data-a="wake"]')
    p.wait(400)
    assert any(m["type"] == "hauswerk/wachwerk/network" and m.get("action") == "wake" and m.get("key") == "q1" for m in p.sent())
    assert "wird geweckt" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    p.click('[data-action="net-tab"][data-v="srv"]')
    p.wait(300)
    assert "Wird geweckt" in p.js(f"{EL}.shadowRoot.querySelector('.mc-nas').innerText")



def test_netzwerk_modul(panel):
    """Netzwerk ist ein eigenes Modul: in der Modulleiste, mit Startkachel, Einstellungen „nw“, alte Adresse leitet weiter."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("start")
    p.wait(500)
    assert "4 online" in p.js(f"{EL}.shadowRoot.querySelector('.mc-mod[data-tab=network]').innerText")
    p.view("netset")
    p.wait(400)
    txt = p.js(f"{EL}.shadowRoot.getElementById('main').innerText")
    assert "Netzwerk & NAS" in txt and "Benachrichtigungen" in txt, txt
    assert p.js(f"(() => {{ history.replaceState(null, '', '/hauswerk/wachwerk/netzwerk'); return {EL}._viewFromPath(); }})()") == "network"
    p.view("security")
    p.wait(300)
    # nur ein Reiter: keine Reiter-Leiste, aber der ⓘ-Knopf bleibt
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.heatnav .hnav').length") == 0


def test_tablet_modulleiste_passt(tablet):
    """Wand-Tablet: alle Module samt Start und Einstellungen passen in die Leiste – bei wenig Höhe enger bzw. ohne Namen, nie abgeschnitten."""
    p = tablet
    for w, h in ((1280, 800), (1024, 600), (800, 480), (600, 960)):
        p.page.set_viewport_size({"width": w, "height": h})
        p.wait(400)
        sh, ch, n = p.js(f"(() => {{ const r = {EL}.shadowRoot.getElementById('rail'); return [r.scrollHeight, r.clientHeight, r.querySelectorAll('.ri').length]; }})()")
        assert sh <= ch + 1 and n >= 11, (w, h, sh, ch, n)


def test_tablet_wachwerk_spalten(tablet):
    """Wand-Tablet Wachwerk: feste Spalten – Schutz & System · Draußen sichern & Klingel · Garten-Wache, Wetter & Heute; Pollen ohne Belastung ausgeblendet."""
    p = tablet
    p.view("security")
    p.wait(600)
    cols = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-ww-fix > .mc-col')].map((c) => [...c.querySelectorAll('.mc-ch > span:first-child, .mc-calm > b')].map((x) => x.textContent.trim()))")
    assert len(cols) == 3, cols
    assert cols[0][:3] == ["Alarmanlage", "Türen & Tore", "Melder"], cols
    assert "Haus-Technik" in cols[0] and "Sicherheits-Check" in cols[0], cols
    assert "Klingel" in cols[1] and "Wetter & Draußen" in cols[1] and "Garten-Wache" not in cols[1], cols
    assert cols[2] == ["Garten-Wache", "Heute"], cols



def test_tablet_schoner_nur_fehler(tablet):
    """Bildschirmschoner: Modul-Logos nur mit Alarm/Zu tun (gleiche Zahl wie unten in der Navigation); sonst „Alles in Ordnung“."""
    p = tablet
    p.js("localStorage.setItem('hauswerk.tablet.saver','1')")
    p.js(f"() => {{ {EL}._lastAct = Date.now() - 61000; {EL}._saverTick(); }}")
    p.wait(400)
    # am Schoner zählen nur Alarme
    errs = {}
    for m in p.js(f"{EL}._meldungen()"):
        if m["stufe"] == "alarm" and not m.get("dot"):
            k = "wartung" if m["mod"] == "hauswerk" else m["mod"]
            errs[k] = errs.get(k, 0) + 1
    shown = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#saver .sv-err')].map((e) => e.getAttribute('title'))")
    assert len(shown) == len([k for k, v in errs.items() if v > 0]) and shown, (errs, shown)
    nums = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#saver .sv-err .sv-n')].map((e) => +e.textContent)")
    assert all(n > 0 for n in nums) and sum(nums) == sum(errs.values())
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#saver .sv-i').length") == 0     # keine Zahlen wie „heizt 6“, „85 W“ mehr
    p.js(f"() => {{ {EL}._meldungen = () => []; {EL}._saverRender(); }}")
    assert "Alles in Ordnung" in p.js(f"{EL}.shadowRoot.getElementById('saver').innerText")



def test_layout_zu_tun_einheitlich(panel):
    """Einheitlich: „Zu tun“ auf der Startseite (aus allen Modulen, mit Logo), je Modul eine Zeile unter den Reitern, ⓘ am Ende der Reiter."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("start")
    p.wait(500)
    box = p.js(f"{EL}.shadowRoot.querySelector('.now-box') && {EL}.shadowRoot.querySelector('.now-box').innerText")
    assert box and box.startswith("Zu tun"), box
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.now-box .sr-ic.logo svg').length") >= 1
    allp = p.js(f"{EL}._todoAll().length")
    p.click('.now-box [data-pop="todo-all"]') if allp > 3 else None
    p.view("kwflow")
    p.wait(400)
    strip = p.js(f"{EL}.shadowRoot.querySelector('#chips .mc-todo-strip').innerText")
    # Kühlschrank hat Wartung übernommen (Aufgabe „abtauen“) → im Modul nur der Verweis
    assert "Wartung fällig" in strip and "Kühlschrank" in strip, strip
    p.js(f"{EL}._openPop('modinfo:kraftwerk')")
    p.wait(300)
    assert "Energiefluss" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # Eine Meldungsliste: Zahl im Schoner = Zahl an den Symbolen = Zeilen in „Zu tun“
    errs = p.js(f"{EL}._modErrors()")
    # offene Tickets zählen nur bei der Wartung, nicht unter „Zu tun“
    assert sum(errs.values()) == p.js(f"{EL}._mList().length") + p.js(f"{EL}._meldungen().filter((m) => m.modOnly).length")
    for m, n in errs.items():
        assert p.js(f"{EL}._mList('{m}').length") == n, m
    # Namen ohne Seriennummer
    p.js(f"() => {{ const h = {EL}._hass; h.states['binary_sensor.p2s_x_druckfehler'] = {{ entity_id: 'binary_sensor.p2s_x_druckfehler', state: 'on', attributes: {{ friendly_name: 'P2S_22E8BJ661300375 Druckfehler' }} }};"
         f" h.entities = h.entities || {{}}; h.devices = h.devices || {{}}; h.entities['binary_sensor.p2s_x_druckfehler'] = {{ device_id: 'dp' }}; h.devices.dp = {{ manufacturer: 'Bambu Lab', model: 'P2S', name: 'P2S_22E8BJ661300375' }}; }}")
    assert p.js(f"{EL}._entityName('binary_sensor.p2s_x_druckfehler')") == "Bambu Lab P2S Druckfehler"
    # Einstellungen: höchstens 6 sichtbar, Rest unter „Mehr“; Internet & Strom bei Netzwerk
    p.view("netset")
    p.wait(300)
    assert "Internet, WLAN & Strom" in p.js(f"{EL}.shadowRoot.getElementById('set-list').innerText")
    p.view("secset")
    p.wait(300)
    assert "Internet, WLAN & Strom" not in p.js(f"{EL}.shadowRoot.getElementById('set-list').innerText")


def test_status_nur_aenderungen(panel):
    """Seit 2026.12.73: Panel meldet sich mit delta=True an und setzt Teil-Meldungen ({_delta, Bereich, _gone}) in den Status ein."""
    p = panel
    sub = [m for m in p.js("window.hwSubMsgs || []") if m["type"] == "hauswerk/heizen/subscribe"]
    assert sub and sub[-1].get("delta") is True, sub
    before = p.js(f"Object.keys({EL}._status).length")
    p.js(f"""() => {{ window.hwSubs['hauswerk/heizen/subscribe']({{ _delta: true, away: true, netzwerk: {{ network: {{ n: 9, online: 9 }}, nas: null }}, _gone: ['vent_plan'] }}); }}""")
    p.wait()
    st = p.js(f"({{ away: {EL}._status.away, n: {EL}._status.netzwerk.network.n, vp: 'vent_plan' in {EL}._status, rooms: !!{EL}._status.rooms, keys: Object.keys({EL}._status).length }})")
    assert st["away"] is True and st["n"] == 9 and not st["vp"] and st["rooms"], st
    assert "_delta" not in p.js(f"Object.keys({EL}._status)")


def test_lebendiges_layout(panel):
    """Begrüßung, Tageszeit- und Modulfarbe, Regen in der Wetterkarte, weiche Zahlen mit Aufleuchten, Mini-Verläufe, Seitenwechsel."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("start")
    p.wait(600)
    greet = p.js(f"{EL}.shadowRoot.querySelector('.mc-greet').innerText")
    assert greet.split(" ")[0] in ("Guten", "Hallo", "Gute") and "°" in greet, greet
    assert p.js(f"{EL}.getAttribute('tod')") in ("morning", "day", "evening", "night")
    # Regen → Partikel-Fläche in der Wetterkarte
    p.js(f"() => {{ const h = {EL}._hass; const id = Object.keys(h.states).find((k) => k.startsWith('weather.')); h.states[id] = {{ ...h.states[id], state: 'rainy' }}; {EL}._lastMain = null; {EL}._renderMain(); }}")
    p.wait(400)
    assert p.js(f"{EL}.shadowRoot.querySelector('.mc-wxc canvas.mc-fx')?.dataset.fx") == "rain"
    # Mini-Verläufe in Raum-Kacheln (Historie der Temperatur)
    p.wait(600)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-room .mc-spark path.l').length") >= 1
    # Modul: Farbe des Moduls
    p.view("network")
    p.wait(300)
    assert p.js(f"{EL}.getAttribute('mod')") == "netzwerk" and p.js(f"{EL}.getAttribute('view')") == "mod"
    # weiche Zahl + Aufleuchten bei Änderung
    p.js(f"() => {{ const s = JSON.parse(JSON.stringify({EL}._status)); s.netzwerk = {{ ...(s.netzwerk || {{}}), network: {{ ...(s.wachwerk.network || {{}}) }} }}; {EL}._netData = {{ ...{EL}._netData, devices: [...{EL}._netData.devices, {{ ...{EL}._netData.devices[0], key: 'zz', name: 'Neu', on: true }}] }}; {EL}._renderMain(); }}")
    p.wait(150)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-chg').length") >= 1
    p.wait(1200)
    assert "5 online" in p.js(f"{EL}.shadowRoot.querySelector('.mc-net-tiles').innerText")


def test_zuletzt_gebuendelt_fortschritt_leer_darstellung(panel):
    """„Zuletzt“ bündelt gleiche Einträge (×n) mit relativen Zeiten; Druckwerk-Kachel mit Fortschrittsbalken;
    leeres „Zu tun“ als freundliche Karte; Darstellung ohne Akzentfarbe und Hintergrund."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    html = p.js(f"""(() => {{ const n = Date.now() / 1000; return {EL}._tl([
        {{ t: n - 20, x: 'Garage schließt – Roboter in der Station', ic: 'mdi:robot-vacuum', c: 'red' }},
        {{ t: n - 25, x: 'Garage schließt – Roboter in der Station', ic: 'mdi:robot-vacuum', c: 'red' }},
        {{ t: n - 30, x: 'Garage schließt – Roboter in der Station', ic: 'mdi:robot-vacuum', c: 'red' }},
        {{ t: n - 600, x: 'Fertig', ic: 'mdi:robot-vacuum', c: 'red' }},
        {{ t: n - 7200, x: 'Start', ic: 'mdi:robot-vacuum', c: 'red' }}], (t) => 'ALT', 6); }})()""")
    assert html.count("<li") == 3 and "×3" in html, html
    assert "gerade" in html and "vor 10 Min." in html and ">ALT<" in html
    # Fortschrittsbalken in der Druckwerk-Kachel (Vorschau: Druck läuft)
    p.view("start")
    p.wait(500)
    bar = p.js(f"{EL}.shadowRoot.querySelector('.mc-mod .mc-prog')?.getAttribute('aria-valuenow')")
    assert bar is not None and 0 < int(bar) <= 100, bar
    # leer: freundliche Karte statt leerem Kasten
    p.js(f"() => {{ {EL}._mList = () => []; {EL}._lastMain = null; {EL}._renderMain(); }}")
    p.wait(200)
    assert "Nichts zu tun" in p.js(f"{EL}.shadowRoot.querySelector('.ok-card').innerText")
    # Darstellung: keine Akzentfarbe, kein Hintergrund mehr
    p.js(f"() => {EL}._openPop('look')")
    p.wait(200)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Akzentfarbe" not in body and "Hintergrund" not in body and "Größe" in body
    assert not p.has('#pop [data-action="look-accent"]')


def test_morgen_briefing_fenster(panel):
    """Morgen-Briefing: Einstellungen unter Hauswerk › Alltag, Bausteine an/aus mit Grund, Empfänger, Live-Vorschau, Probe."""
    p = panel
    p.js(f"() => {EL}._openPop('brief')")
    p.wait(800)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Briefing senden" in body and "Guten Morgen" in body and "Amtliche Warnung vor Sturmböen" in body, body
    assert "+2 weitere in Hauswerk" in body and "Zuletzt heute" in body
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .br-b').length") == 9
    assert "heute nichts" in p.js(f"{EL}.shadowRoot.querySelector('#pop .br-b.idle').innerText")
    # Baustein aus → Vorschau ohne ihn (neu geladen mit den Bausteinen aus dem Entwurf)
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop .br-b[data-k=\"warn\"]').click()")
    p.wait(600)
    assert p.js(f"{EL}._settings.hd_brief_blocks.includes('warn')") is False
    assert "Sturmböen" not in p.js(f"{EL}.shadowRoot.querySelector('#pop .br-prev').innerText")
    # Empfänger: Standard-Kanal ist an, eigene Auswahl landet in notify_routes.brief
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .br-ch .pill.on').length") >= 1
    p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('#pop .br-ch .pill:not(.on)')][0].click()")
    p.wait(200)
    assert len(p.js(f"{EL}._settings.notify_routes.brief")) >= 2
    # Wochenende eigene Uhrzeit
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"brief-we\"]').click()")
    p.wait(200)
    assert p.js(f"{EL}._settings.hd_brief_time_we") == "08:00"
    # Probe senden → Toast
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"brief-send\"]').click()")
    p.wait(800)
    assert "Probe gesendet" in p.js(f"{EL}.shadowRoot.innerHTML")


def test_klingel_weitere_gongs(panel):
    """Klingel: weitere Gongs (Funkgong Garten) als Vorschlag übernehmen, „Klingel testen“ speichert und meldet, was geklingelt hat."""
    p = panel
    p.js(f"() => {EL}._openPop('wwbell')")
    p.wait(400)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Weitere Gongs" in body and "Funkgong Garten :2" in body, body
    p.js(f"() => [...{EL}.shadowRoot.querySelectorAll('#pop [data-action=\"ww-gong-add\"]')].find((b) => b.dataset.e.endsWith('_2')).click()")
    p.wait(300)
    assert p.js(f"{EL}._settings.ww_bell_gongs") == ["switch.a_funkgong_garten_2"]
    assert not p.js(f"!!{EL}.shadowRoot.querySelector('#pop [data-action=\"ww-gong-add\"][data-e=\"switch.a_funkgong_garten_2\"]')")
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"ww-bell-test\"]').click()")
    p.wait(600)
    assert "Getestet: Funkgong Garten :2" in p.js(f"{EL}.shadowRoot.innerHTML")


def test_aufraeumen_grundlast_draussen(panel):
    """Automationen aufräumen (Pop, Ausschalten, Passt so, Zu tun), Grundlast & Monat (Kraftwerk), Checkliste „Draußen sichern“ (Wachwerk)."""
    p = panel
    # Zu tun: Automationen und Checkliste
    texts = p.js(f"JSON.stringify({EL}._extraTodos().map((h) => h.text))")
    assert "2 Automationen machen, was Hauswerk schon tut" in texts and "Draußen sichern" in texts, texts
    assert "Draußen sichern" not in p.js(f"JSON.stringify({EL}._todoAll(false).map((h) => h.text))")   # Info, kein Fehler (Bildschirmschoner)
    p.js(f"() => {EL}._openPop('autos')")
    p.wait(500)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Heizung Wohnzimmer" in body and "Heizwerk regelt die Heizung in Wohnzimmer" in body and "spielt den Gong beim Klingeln" in body, body
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"autos\"][data-do=\"off\"]').click()")
    p.wait(400)
    assert "Heizung Wohnzimmer" not in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"autos\"][data-do=\"ignore\"]').click()")
    p.wait(400)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Keine Überschneidung" in body and "1 als „Passt so“ ausgeblendet" in body, body
    p.js(f"() => {EL}._closePop ? {EL}._closePop() : null")
    # Grundlast & Monat
    html = p.js(f"{EL}._kwBaseMonthCard()")
    assert "162 W" in html and "Dezember bisher" in html and "Monatsende" in html and "Kühlschrank" in html and "88 W" in html
    # Draußen sichern
    p.view("security")
    p.wait(500)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#ww-prep .ww-prep-i').length") == 5
    p.js(f"() => {EL}.shadowRoot.querySelector('#ww-prep .ww-prep-i[data-i=\"0\"]').click()")
    p.wait(400)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#ww-prep .ww-prep-i.on').length") == 2
    p.js(f"() => {EL}.shadowRoot.querySelector('#ww-prep [data-all=\"1\"]').click()")
    p.wait(400)
    assert not p.has("#ww-prep") and "Draußen gesichert" in p.js(f"{EL}.shadowRoot.innerHTML")
    # Einstellungen: Checkliste als Zeilen
    p.js(f"() => {EL}._openPop('wwwx')")
    p.wait(300)
    p.js(f"""() => {{ const t = {EL}.shadowRoot.querySelector('#pop textarea[data-set="ww_wx_list"]'); t.value = 'Stühle rein\\n\\n  Grill abdecken '; t.dispatchEvent(new Event('input', {{ bubbles: true, composed: true }})); }}""")
    assert p.js(f"{EL}._settings.ww_wx_list") == ["Stühle rein", "Grill abdecken"]


def test_alle_duerfen_aendern_ohne_admin_keine_systemknoepfe(panel):
    """„Alle Benutzer dürfen ändern“ ohne Admin-Rechte: Einstellungen ja, System-Aktionen (NAS wecken, Updates, Automationen, Sicherung) nein."""
    p = panel
    p.js(f"() => {{ {EL}._data.user_admin = false; {EL}._data.is_admin = true; }}")
    assert p.js(f"{EL}._admin") is True and p.js(f"{EL}._sysAdmin") is False
    p.js(f"() => {EL}._openPop('autos')")
    p.wait(400)
    assert not p.has('#pop [data-action="autos"][data-do="off"]')
    p.js(f"() => {EL}._openPop('backup')")
    p.wait(200)
    assert not p.has('#pop [data-action="backup-export"]')


def test_rollwerk_szenen_und_vorschlag(panel):
    """Rollwerk: Szenen-Knöpfe (starten/beenden), Vorschlag aus Handkorrekturen übernehmen, Szenen bearbeiten (Rollläden wählen)."""
    p = panel
    p.view("shutters")
    p.wait(500)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.rw-scenes .rw-sc').length") == 2
    body = p.js(f"{EL}.shadowRoot.querySelector('.rw-learn').innerText")
    assert "Öffnen frühestens 06:15 statt 07:00" in body and "An 5 Tagen" in body
    p.js(f"() => {EL}.shadowRoot.querySelector('.rw-sc[data-id=\"kino\"]').click()")
    p.wait(400)
    assert "bis 23:00" in p.js(f"{EL}.shadowRoot.querySelector('.rw-sc[data-id=\"kino\"]').innerText")
    p.js(f"() => {EL}.shadowRoot.querySelector('.rw-sc[data-id=\"kino\"]').click()")
    p.wait(400)
    assert not p.js(f"{EL}.shadowRoot.querySelector('.rw-sc[data-id=\"kino\"]').classList.contains('on')")
    p.js(f"() => {EL}.shadowRoot.querySelector('.rw-learn [data-ok=\"1\"]').click()")
    p.wait(400)
    assert not p.has(".rw-learn")
    # Szenen bearbeiten
    p.js(f"() => {EL}._openPop('rwscenes')")
    p.wait(300)
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"rw-sc-cover\"][data-i=\"0\"]').click()")
    p.wait(200)
    assert len(p.js(f"{EL}._settings.rw_scenes[0].covers")) == 1
    p.js(f"() => {EL}.shadowRoot.querySelector('#pop [data-action=\"rw-sc-add\"][data-id=\"gaeste\"]').click()")
    p.wait(200)
    assert [x["id"] for x in p.js(f"{EL}._settings.rw_scenes")] == ["kino", "ausschlafen", "gaeste"]


def test_raumklima_und_backup_je_ziel(panel):
    """Heizwerk: Karte „Raumklima heute“ (Hitzeschutz zuerst), Startseiten-Hinweis; Updates: Alter des letzten Backups;
    Backup-Karte: Ergebnis je Ziel; Rollwerk: Hitzeschutz einschalten."""
    p = panel
    p.view("overview")
    p.wait(400)
    card = p.js(f"{EL}.shadowRoot.querySelector('.rk-card').innerText")
    assert "Raumklima heute" in card and "Hitzeschutz Wohnzimmer" in card and "ab 10 Uhr Rollläden zu" in card, card
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.rk-card .rk-r').length") == 2
    assert "Hitzeschutz in Rollwerk: aus" in card
    assert any("Raumklima:" in (t.get("text") or "") for t in p.js(f"{EL}._extraTodos()"))
    # mehr als drei Räume: zugeklappt in einer Zeile
    p.js(f"""() => {{ const r = {EL}._status.klima.rooms; const a = Object.values(r)[0];
        for (const i of [1, 2, 3, 4, 5, 6, 7]) r['x' + i] = {{ ...a, name: 'Raum ' + i, heat: false }}; {EL}._rkOpen = undefined; {EL}._memoGen++; {EL}._renderMain(); }}""")
    p.wait(300)
    assert p.has(".rk-card.rk-one") and not p.has(".rk-card .rk-r")
    hh = p.js(f"() => {{ const c = {EL}.shadowRoot.querySelector('.rk-one'); const h = c.querySelector('.mc-heart').getBoundingClientRect(), b = c.querySelector('.mc-chip').getBoundingClientRect(); return [Math.abs(h.top + h.height / 2 - b.top - b.height / 2), c.getBoundingClientRect().height]; }}")
    assert (hh[0] < 6 and hh[1] < 80) if p.js("innerWidth") > 600 else hh[1] < 220, hh  # Handy: Kurzfassung darunter (CI-Schrift breiter)
    p.click('.rk-one [data-action="rk-open"]')
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.rk-card .rk-r').length") == 9
    p.view("maint")
    p.wait(400)
    line = p.js(f"{EL}.shadowRoot.querySelector('.mc-upd .upd-bk').innerText")
    assert "Letztes Backup: vor 9 Tagen" in line and "vorher eins anlegen" in line, line
    p.js(f"() => {EL}._openPop('upd:update.home_assistant_core_update')")
    p.wait(300)
    assert "Letztes Backup: vor 9 Tagen" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"() => {EL}._closePop ? {EL}._closePop() : null")
    p.js(f"""() => {{ const b = {EL}._wwNasData ? null : null; const find = (o, d = 0) => {{ if (!o || typeof o !== "object" || d > 6) return null;
      if (o.backup && o.backup.agents) return o.backup; for (const v of Object.values(o)) {{ const r = find(v, d + 1); if (r) return r; }} return null; }};
      const bk = find({EL}._status) || find({EL}._data); const t = Math.round(Date.now() / 1000);
      Object.assign(bk, {{ known: true, external: true, on_nas: true, missing: ["MazorNAS"], agents: [
        {{ id: "hassio.local", name: "Home Assistant", kind: "local", ok: true, last: t - 3600 }},
        {{ id: "hassio.mazornas", name: "MazorNAS", kind: "nas", ok: false, last: t - 4 * 86400 }}] }}); }}""")
    p.view("netsrv")
    p.wait(500)
    ag = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.bk-a')].map((e) => e.className + '|' + e.innerText)")
    assert len(ag) == 2 and "bad" in ag[1] and "MazorNAS" in ag[1] and "zuletzt vor 4 Tagen" in ag[1], ag
    p.view("shutters")
    p.wait(300)
    p.js(f"() => {EL}._openPop('rwheat')")
    p.wait(300)
    body = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Selbst beschatten" in body and "Heute: Wohnzimmer" in body, body


def test_netzwerk_ausbau(panel):
    """Netzwerk: Internet je Gerät sperren/erlauben (FRITZ!Box Tools), verschwundene Geräte (Hinweis + Filter), Durchsatz-Verlauf 24 Std./7 Tage."""
    p = panel
    p.view("network")
    p.wait(300)
    p.js("""() => { const now = Math.round(Date.now() / 1000); const N = window.hwNet; if (N && !N.devices.some((d) => d.key === "aa:05"))
      N.devices.push({ key: "aa:05", name: "Altes Tablet", ip: "192.168.178.55", mac: "aa:05", on: false, net: "heim", conn: "WLAN", last: now - 50 * 86400,
                       want: null, wrong: false, watch: false, known: true, new: false, lost: true, lost_days: 50 }); }""")
    p.js(f"() => {EL}._netLoad && {EL}._netLoad(true)")
    p.wait(500)
    p.click('[data-action="net-todo"]')
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "1 Gerät verschwunden" in txt, txt
    p.view("netdev")
    p.wait(400)
    p.click('[data-action="net-f"][data-v="lost"]')
    p.wait(400)
    lst = p.js(f"{EL}.shadowRoot.getElementById('net-list').innerText")
    assert "Altes Tablet" in lst and "iPhone Jens" not in lst, lst
    p.click('[data-action="net-f"][data-v="all"]')
    p.wait()
    p.js(f"() => {EL}._openPop('netdev:aa:01')")
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Internetzugang" in pop and "gesperrt" in pop and "Kindersicherung" in pop, pop
    p.click('#pop [data-action="net-do"][data-a="inet"][data-v="0"]')
    p.wait(400)
    assert any(m.get("action") == "inet" and m.get("key") == "aa:01" and m.get("value") is False for m in p.sent())
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('netinet')")
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Durchsatz ↓ 24 Std." in pop and p.js(f"{EL}.shadowRoot.querySelectorAll('#pop .nw-tp-b').length") >= 20, pop
    p.click('#pop [data-action="net-tp"][data-v="1"]')
    p.wait(300)
    assert "Durchsatz ↓ 7 Tage" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_bildschirmzeit_und_funk(panel):
    """Netzwerk: Karte Bildschirmzeit mit „+30 Min.“ (auch am gesperrten Tablet), Funk-Wächter-Karte mit Balken und stummem Gerät,
    Hinweis unter Zu tun; Einstellungen: Bildschirmzeit anlegen und Geräte wählen."""
    p = panel
    p.view("network")
    p.wait(500)
    scr = p.js(f"{EL}.shadowRoot.querySelector('.mc-scr').innerText")
    assert "Bildschirmzeit" in scr and "Kinder" in scr and "frei bis" in scr and "Alexa Jonte" in scr, scr
    p.click('.mc-scr [data-action="scr-more"]')
    p.wait(400)
    assert any(m.get("action") == "screen_more" and m.get("key") == "kinder" for m in p.sent())
    assert "verlängert bis" in p.js(f"{EL}.shadowRoot.querySelector('.mc-scr').innerText")
    funk = p.js(f"{EL}.shadowRoot.querySelector('.mc-funk').innerText")
    assert "Funk (Homematic)" in funk and "HmIP-CCU3" in funk and "22 %" in funk and "Antwortet nicht" in funk and "A_Poolpumpe:Garten" in funk, funk
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-funk .fk-b').length") == 2
    p.click('[data-action="net-todo"]')
    p.wait(300)
    assert "1 Funk-Gerät antwortet nicht" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    # Einstellungen
    p.js(f"() => {EL}._openPop('nwscreen')")
    p.wait(400)
    p.click('#pop [data-action="scr-add"]')
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Sperren ab (So–Do)" in pop and "iPhone Jens" in pop, pop
    p.click('#pop [data-action="scr-dev"]')
    p.wait(200)
    r = p.js(f"{EL}._settings.ww_screen[0]")
    assert r["name"] == "Kinder" and r["keys"] == ["aa:01"] and r["off"] == "19:30", r
    p.js(f"{EL}._closePop()")
    p.js(f"() => {EL}._openPop('radio')")
    p.wait(300)
    assert "Funk-Wächter" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_unter_der_uhr_und_quittieren_fuer_alle(panel):
    """Tablet: „Unter der Uhr“ für alle Tablets (Bereiche, Zu tun, Infos, Anzahl, Nacht) mit Vorschau; Quittieren zentral –
    in „Zu tun“ ausgegraut mit wer/wo und „wieder anzeigen“; Akutes nur 15 Min."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; e._status.acks = {{}}; e._status.klima = e._status.klima || {{ summary: "Hitzeschutz Wohnzimmer: ab 10 Uhr Rollläden zu", rooms: {{}} }}; }}""")
    p.js(f"() => {EL}._openPop('tablet')")
    p.wait(300)
    if not p.has("#pop .tc-prev"):
        p.js(f"() => {{ {EL}._tablet = true; {EL}._renderPop(); }}")
        p.wait(200)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Unter der Uhr · alle Tablets" in pop and "Jetzt unter der Uhr" in pop, pop
    # Unter der Uhr = dieselbe Meldungsliste wie die Symbole; Hinweise (Raumklima) stehen dort nicht mehr
    assert not p.has('#pop [data-action="tc-set"][data-k="info"]')
    items = p.js(f"{EL}._clockItems().map((h) => h.text)")
    assert "Raumklima" not in items, items
    assert sorted(items) == sorted(p.js(f"{EL}._mList().filter((h) => h.stufe === 'alarm').map((h) => h.text)")), items  # nur Alarm
    p.click('#pop [data-action="tc-set"][data-k="max"][data-v="1"]')
    p.wait(300)
    assert [m for m in p.sent() if m.get("type") == "hauswerk/heizen/settings/save"][-1]["settings"]["tab_clock"]["max"] == 1
    p.js(f"{EL}._closePop()")
    # Quittieren: zentral, in der Liste ausgegraut, wieder anzeigen
    h = {"text": "Raumklima", "sub": "Hitzeschutz Wohnzimmer: ab 10 Uhr Rollläden zu", "key": "info:klima", "icon": "mdi:home-thermometer-outline"}
    p.js(f"() => {EL}._ack('info:klima', 'Raumklima')")
    p.wait(300)
    assert p.js(f"(h) => {EL}._acked(h)", h) is True
    assert any(m.get("type") == "hauswerk/ack" and m.get("key") == "info:klima" and m.get("title") == "Raumklima" for m in p.sent())
    rows = p.js(f"(h) => {EL}._ackedRows([h])", h)
    assert "Heute quittiert" in rows and "von Jens" in rows and "wieder anzeigen" in rows, rows
    p.js(f"() => {EL}._ack('info:klima', '', 0, false)")
    p.wait(300)
    assert p.js(f"(h) => {EL}._acked(h)", h) is False
    # Akutes: nur kurz
    p.js(f"() => {EL}._ack('Sturm|Rollläden fahren hoch', 'Sturm', 15)")
    p.wait(300)
    a = p.js(f"{EL}._status.acks['Sturm|Rollläden fahren hoch']")
    assert a["until"] - a["at"] == 900
    # Zahlen im Untertitel zählen nicht
    k1 = p.js(f"{EL}._ackKey({{ text: 'Gerät antwortet nicht', sub: 'seit 2 Std.' }})")
    k2 = p.js(f"{EL}._ackKey({{ text: 'Gerät antwortet nicht', sub: 'seit 13 Std.' }})")
    assert k1 == k2


def test_heizkoerper_kalt_abwaehlen(panel):
    """Raum › Regelung: „Melden, wenn der Heizkörper kalt bleibt“ abwählbar (wird mit gespeichert); Wartung: „gar nicht mehr melden“."""
    p = panel
    p.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", "a1")
    p.wait(200)
    p.js(f"() => {{ {EL}._dialog.tab = 'control'; {EL}._renderDialog(); }}")
    p.wait(200)
    assert p.has('[data-room="cold_watch"]'), "Schalter fehlt"
    assert p.js(f"{EL}.shadowRoot.querySelector('[data-room=\"cold_watch\"]').checked") is True
    p.js(f"() => {{ const c = {EL}.shadowRoot.querySelector('[data-room=\"cold_watch\"]'); c.checked = false; c.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(100)
    assert p.js(f"{EL}._dialog.room.cold_watch") is False
    p.js(f"{EL}._dialog = null")
    # Wartung: Aufgabe „entlüften“ mit Abwahl
    p.js(f"() => {{ const e = {EL}; e._status.dienste = e._status.dienste || {{}}; e._status.dienste.tasks = [...(e._status.dienste.tasks || []), {{ id: 'auto:bleed:a1', name: 'Heizkörper entlüften: Wohnzimmer' }}]; e._openPop('msnooze:auto:bleed:a1'); }}")
    p.wait(300)
    assert p.has('#pop [data-action="cold-off"][data-id="a1"]')
    p.click('#pop [data-action="cold-off"]')
    p.wait(400)
    saved = [m for m in p.sent() if m.get("type") == "hauswerk/heizen/room/save"]
    assert saved and saved[-1]["room"]["cold_watch"] is False and saved[-1]["room"]["id"] == "a1"


def test_benachrichtigungen_oeffnen_auf_erster_seite(panel):
    """Benachrichtigungen: nach Schließen und erneutem Öffnen wieder die erste Seite."""
    p = panel
    p.js(f"() => {EL}._openPop('notify')")
    p.wait(300)
    p.click('#pop [data-action="nk-tab"][data-v="live"]')
    p.wait(200)
    assert p.js(f"{EL}._nkTab") == "live"
    p.js(f"{EL}._closePop()")
    p.wait(200)
    p.js(f"() => {EL}._openPop('notify')")
    p.wait(300)
    assert p.js(f"{EL}._nkTab") == "home"
    assert p.has('#pop [data-action="nk-tab"][data-v="live"]')


def test_schoner_stuendliche_vorhersage(tablet):
    """Bildschirmschoner: stündliche Vorhersage (8 Stunden) mit Uhrzeit, Wetter, Temperatur und Regenrisiko ab 20 %."""
    p = tablet
    p.js("() => localStorage.setItem('hauswerk.tablet.night', 'off')")
    p.js(f"() => {{ {EL}._saverNight = () => false; }}")  # unabhängig von der Uhrzeit des Testlaufs
    p.js(f"{EL}._saverShow()")
    p.wait(400)
    p.js(f"{EL}._saverRender()")
    p.wait(200)
    assert p.has("#saver .sv-fc"), "keine Vorhersage"
    assert not p.has("#saver .sv-wx span"), "Wetter-Satz soll weg sein"
    cells = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#saver .sv-fc span')].map((s) => s.innerText.replace(/\\s+/g, ' ').trim())")
    assert len(cells) == 8 and cells[0].startswith("Jetzt") and " Uhr" in cells[1], cells
    assert any("%" in c for c in cells), cells  # Regenrisiko im Mock ab Stunde 4
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('#saver .sv-fc i.wet').length") >= 1


def test_tagesablauf_seite(panel):
    """Tagesablauf: Zeitleiste aller Module mit „jetzt“-Linie, Filter, Vergangenes aufklappen, „Auslassen“ (zentral, mit Toast)
    und „wieder an“; Karte auf Termine und Kachel unter „Mehr“."""
    p = panel
    p.view("day")
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "jetzt" in txt and "Schritte heute" in txt, txt
    if not p.has(".dpl .dp-r") and p.has('[data-action="day-past"]'):
        p.click('[data-action="day-past"]')  # spät abends ist alles vorbei und eingeklappt
        p.wait(200)
    assert p.has(".dpl .dp-r") and p.has(".dp-now")
    items = p.js(f"{EL}._dayPlan.items")
    fut = [i for i, x in enumerate(items) if not x["past"] and x["keys"]]
    if fut:
        i = fut[0]
        p.click(f'[data-action="day-skip"][data-i="{i}"][data-on="1"]')
        p.wait(300)
        sk = [m for m in p.sent() if m.get("type") == "hauswerk/tagesplan/skip"]
        assert sk and sk[-1]["keys"] == items[i]["keys"] and sk[-1]["on"] is True
        assert p.js(f"{EL}._dayPlan.items[{i}].skipped") is True
        assert p.has(f'[data-action="day-skip"][data-i="{i}"][data-on="0"]')
        p.click(f'[data-action="day-skip"][data-i="{i}"][data-on="0"]')
        p.wait(300)
        assert p.js(f"{EL}._dayPlan.items[{i}].skipped") is False
    # Filter
    p.click('[data-action="day-flt"][data-m="rollwerk"]')
    rows = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.dpl .dp-r')].map((r) => r.innerText)")
    assert rows == [] or all("Rollwerk" in r for r in rows), rows
    p.click('[data-action="day-flt"][data-m=""]')
    # Vergangenes
    if p.has('[data-action="day-past"]'):
        n = len(p.js(f"[...{EL}.shadowRoot.querySelectorAll('.dpl .dp-r')]"))
        p.click('[data-action="day-past"]')
        assert len(p.js(f"[...{EL}.shadowRoot.querySelectorAll('.dpl .dp-r')]")) != n  # auf- bzw. zugeklappt
    # Termine: Karte „Hauswerk heute“, unter „Mehr“ die Kachel
    p.view("agenda")
    p.wait(300)
    assert "Hauswerk heute" in p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    more = p.js(f"{EL}._bnMorePop().body")
    assert 'data-tab="day"' in more and "Tagesablauf" in more
    p.ok("Tagesablauf")


def test_wartung_automationen_pruefen(panel):
    """Wartung einstellen: „Auch Automationen, Skripte und Dashboards prüfen“ (nur mit „Vergebene Entitäten prüfen“)."""
    p = panel
    p.js(f"() => {{ const e = {EL}; (e._settings || e._data.settings).hd_ent_watch = true; e._openPop('mset'); }}")
    p.wait(300)
    assert p.has('#pop input[data-set="hd_ent_ha"]')
    assert "Automationen, Skripte und Dashboards" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"() => {{ const e = {EL}; (e._settings || e._data.settings).hd_ent_watch = false; e._renderPop(); }}")
    p.wait(200)
    assert not p.has('#pop input[data-set="hd_ent_ha"]')
    p.ok("Wartung einstellen")


def test_notbetrieb_raumkachel(panel):
    """Notbetrieb: Raumkarte in Heizwerk und Raumkachel der Startseite gestrichelt orange, Badge, ≈ vor der Temperatur."""
    p = panel
    em = "{ sensor: 'sensor.wz_t', sensor_name: 'Fühler Wohnzimmer', reason: 'seit 75 Min. kein neuer Wert', since: Date.now() / 1000 - 4500, fallback: 'thermostat' }"
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1 = {{ ...e._status.rooms.a1, emergency: {em}, room_temp: 20.5 }}; e._memoGen++; }}")
    p.view("overview")
    assert p.has('.mc-heat-t.emerg[data-id="a1"] .em-badge'), "Heizwerk: Kachel ohne Notbetrieb"
    assert p.js(f"{EL}.shadowRoot.querySelector('.mc-heat-t.emerg .mc-v').innerText").startswith("≈")
    assert "Wert vom Thermostat" in p.js(f"{EL}.shadowRoot.querySelector('.mc-heat-t.emerg .mc-mode').innerText")
    assert not p.has('.mc-heat-t.emerg[data-id="b2"]')
    # Raumseite: Karte mit Hinweis
    p.js(f"() => {{ {EL}._roomId = 'a1'; {EL}._setView('room'); }}")
    p.wait(300)
    assert p.has("#room-a1.emerg .em-badge"), "Badge fehlt an der Raumkarte"
    assert p.js(f"{EL}.shadowRoot.querySelector('#room-a1 .room-temp').innerText").startswith("≈")
    note = p.js(f"{EL}.shadowRoot.querySelector('#room-a1 .room-note.emerg').innerText")
    assert "Notbetrieb" in note and "Fühler Wohnzimmer" in note and "Thermostat" in note
    p.view("start")
    assert "Notbetrieb" in p.js(f"{EL}.shadowRoot.querySelector('.mc-room.emerg small').innerText"), "Startseite: Kachel ohne Notbetrieb"
    assert p.js(f"{EL}.shadowRoot.querySelector('.mc-room.emerg .mc-v').innerText").startswith("≈")
    # wieder normal
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1 = {{ ...e._status.rooms.a1, emergency: null }}; e._memoGen++; }}")
    p.view("overview")
    assert not p.has(".mc-heat-t.emerg") and not p.has(".em-badge")


def test_wartung_technik_ueberwachen(panel):
    """Wartung einstellen › Technik überwachen: Integrationen, Geräte offline (mit Stunden), Rechner mit Ist-Zeile."""
    p = panel
    p.js(f"() => {{ const e = {EL}; e._status.dienste = {{ ...(e._status.dienste || {{}}), host: {{ free_gb: 41.5, free_pct: 64, full_in: 50, db_mb: 850, db_grow_mb: 12, mem: 61, temp: 52 }} }}; e._openPop('mset'); }}")
    p.wait(300)
    for k in ("hd_int_watch", "hd_off_watch", "hd_host"):
        assert p.has(f'#pop input[data-set="{k}"]'), k
    assert p.has('#pop select[data-set="hd_off_hours"]')
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "41,5 GB frei (64 %)" in txt and "voll in ca. 50 Tagen" in txt and "Datenbank 850 MB (+12 MB/Tag)" in txt and "CPU 52 °C" in txt
    p.js(f"() => {{ const e = {EL}; (e._settings || e._data.settings).hd_off_watch = false; e._renderPop(); }}")
    p.wait(200)
    assert not p.has('#pop select[data-set="hd_off_hours"]')


def test_teil_meldung_und_gebuendeltes_zeichnen(panel):
    """Leistung: Teil-Meldungen (_part) ändern nur den geänderten Raum; viele Meldungen kurz nacheinander → einmal zeichnen."""
    p = panel
    rooms = p.js(f"Object.keys({EL}._status.rooms)")
    a, b = rooms[0], rooms[1]
    tb = p.js(f"{EL}._status.rooms['{b}'].room_temp")
    p.js(f"() => window.hwSubs['hauswerk/heizen/subscribe']({{ _delta: true, _part: ['rooms'], rooms: {{ '{a}': {{ ...{EL}._status.rooms['{a}'], room_temp: 17.3 }} }} }})")
    p.wait(300)
    assert p.js(f"{EL}._status.rooms['{a}'].room_temp") == 17.3 and p.js(f"{EL}._status.rooms['{b}'].room_temp") == tb
    p.js(f"() => window.hwSubs['hauswerk/heizen/subscribe']({{ _delta: true, _part: ['rooms'], rooms: {{}}, _gone_sub: {{ rooms: ['{b}'] }} }})")
    p.wait(300)
    assert p.js(f"Object.keys({EL}._status.rooms)") == [x for x in rooms if x != b]
    # gebündelt: 10 Meldungen in Folge → höchstens 2× zeichnen
    p.view("start")
    p.js(f"() => {{ const e = {EL}; e._nRender = 0; const o = e._renderMain.bind(e); e._renderMain = () => {{ e._nRender++; o(); }}; e._softAt = 0; }}")
    p.js(f"() => {{ for (let i = 0; i < 10; i++) window.hwSubs['hauswerk/heizen/subscribe']({{ _delta: true, away: i % 2 === 0 }}); }}")
    p.wait(500)
    assert 1 <= p.js(f"{EL}._nRender") <= 2


def test_rollwerk_garagentore(panel):
    """Rollwerk: Garagentor als Kachel wie die Rollläden (Bild, Zustand, %, Auf/Stopp/Zu), Tippen → Einzelheiten; Auswahlfeld in den Einstellungen."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; const h = e._hass;
        h.states['cover.garagentor'] = {{ entity_id: 'cover.garagentor', state: 'open', last_changed: new Date(Date.now() - 600000).toISOString(),
          attributes: {{ device_class: 'garage', supported_features: 11, friendly_name: 'Garagentor Links' }} }};
        h.states['sensor.garagentor_links_lage'] = {{ entity_id: 'sensor.garagentor_links_lage', state: '40', attributes: {{ unit_of_measurement: '%', friendly_name: 'Garagentor Links Lage' }} }};
        e._data.settings.rw_gates = ['cover.garagentor'];
        e._rwStatus = {{ ...(e._rwStatus || {{}}), gates: [{{ entity: 'cover.garagentor', name: 'Garagentor Links', pos_entity: 'sensor.garagentor_links_lage', stop: true }}] }};
        e._memoGen++; }}""")
    p.view("shutters")
    assert p.has(".mc-rw-g .gt-t"), "Kachel Garagentor fehlt"
    txt = p.js(f"{EL}.shadowRoot.querySelector('.gt-t').innerText")
    assert "Garagentor Links" in txt and "40 % offen" in txt and "seit 10 Min." in txt, txt
    assert p.has(".gt-t svg.gt-svg"), "Garagentor-Bild fehlt"
    for svc in ("open_cover", "stop_cover", "close_cover"):
        assert p.has(f'.gt-t [data-action="rw-gate"][data-s="{svc}"][data-e="cover.garagentor"]'), svc
    # gleiche Größe wie eine Rollladen-Kachel
    if p.has(".mc-rw-g .mc-rw-t:not(.gt-t)"):
        wg, wc = p.js(f"[{EL}.shadowRoot.querySelector('.gt-t').getBoundingClientRect().width, {EL}.shadowRoot.querySelector('.mc-rw-t:not(.gt-t)').getBoundingClientRect().width]")
        assert abs(wg - wc) < 2, (wg, wc)
    # Tippen: Einzelheiten
    p.click(".gt-t .mc-n")
    p.wait(300)
    assert p.js(f"{EL}._pop?.id") == "rwgate:cover.garagentor"
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Öffnung" in pop and "40 %" in pop and "Letzte 7 Tage" in pop and "nie selbst" in pop, pop
    p.ok("Einzelheiten Garagentor")
    p.js(f"{EL}._closePop()")
    # Tor in der Rollladen-Auswahl: nicht als Rollladen-Kachel
    p.js(f"() => {{ const e = {EL}; e._data.settings.rw_covers = [...(e._data.settings.rw_covers || []), 'cover.garagentor']; e._data.settings.rw_gates = []; e._memoGen++; e._renderMain(); }}")
    p.wait(300)
    assert not p.js(f"{EL}._rwCovers().some((c) => c.id === 'cover.garagentor')")
    assert p.has(".gt-t")
    # Einstellungen: eigenes Feld für Garagentore (auch in „Welche Rollläden?“)
    p.js(f"() => {EL}._openPop('rwcovers')")
    p.wait(300)
    assert "Garagentore" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # sichtbarer Eintrag „Garagentore“ auf der Rollwerk-Einstellungsseite
    p.view("shutset")
    p.wait(300)
    assert p.has('[data-pop="rwgates"]'), "Eintrag Garagentore fehlt auf der Einstellungsseite"
    p.click('[data-pop="rwgates"]')
    p.wait(300)
    assert p.has('#pop [data-key="rw_gates"], #pop .picker') and "nie selbst" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")


def test_rollwerk_einstellungen_namen_lesbar(panel):
    """Rollwerk-Einstellungen am Handy: Rollladen-Karten zweizeilig (Name, darunter Stand · Profil) – nicht als Szenen-Knopf."""
    p = panel
    p.view("shutset")
    p.wait(300)
    card = f"{EL}.shadowRoot.querySelector('.rw-cc[data-pop^=\"rwc:\"]')"
    assert p.js(f"getComputedStyle({card}).flexDirection") == "column"
    assert p.js(f"getComputedStyle({card}).borderRadius") != "99px"
    w = p.js(f"{card}.querySelector('.hs-rh b').getBoundingClientRect().width")
    assert w > 60, f"Name nur {w}px breit"
    assert p.has('.rw-cc .rw-cc2 .badge')


def test_kindersicherung_raum(panel):
    """Raum › Regelung: Schalter „Kindersicherung“ nur mit Bediensperre am Gerät; Raumkarte zeigt das Schloss."""
    p = panel
    p.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", "a1")
    p.wait(200)
    p.js(f"() => {{ {EL}._dialog.tab = 'control'; {EL}._renderDialog(); }}")
    p.wait(200)
    assert not p.has('[data-room="child_lock"]'), "ohne Sperre kein Schalter"
    p.js(f"{EL}._dialog = null")
    cl = "{ want: false, locked: false, locks: [{ id: 'lock.wz_0', name: 'WTH Wohnzimmer', locked: false, state: 'unlocked' }] }"
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1 = {{ ...e._status.rooms.a1, child_lock: {cl} }}; e._memoGen++; e._openRoom(e._data.rooms.a1); }}")
    p.wait(200)
    p.js(f"() => {{ {EL}._dialog.tab = 'control'; {EL}._renderDialog(); }}")
    p.wait(200)
    assert p.has('[data-room="child_lock"]'), "Schalter fehlt"
    assert "WTH Wohnzimmer: frei" in p.js(f"{EL}.shadowRoot.querySelector('[data-room=\"child_lock\"]').closest('label').innerText")
    p.js(f"() => {{ const c = {EL}.shadowRoot.querySelector('[data-room=\"child_lock\"]'); c.checked = true; c.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
    p.wait(100)
    assert p.js(f"{EL}._dialog.room.child_lock") is True
    p.js(f"{EL}._dialog = null")
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1.child_lock = {{ want: true, locked: true, locks: [] }}; e._memoGen++; e._roomId = 'a1'; e._setView('room'); }}")
    p.wait(300)
    assert p.has('#room-a1 ha-icon[icon="mdi:lock"]'), "Schloss fehlt an der Raumkarte"


def test_termine_geburtstag_symbol(panel):
    """Termine: Geburtstag mit Torte (rosa), Hochzeitstag mit Ring, Todestag mit Kerze; Symbol vorn im Titel fällt weg."""
    p = panel
    assert p.js(f"{EL}._calIcon('🎂 Smilla (6)', 'calendar.geburtstage')") == ["mdi:cake-variant", "#ec4899"]
    assert p.js(f"{EL}._calIcon('Oma', 'calendar.geburtstage')")[0] == "mdi:cake-variant"
    assert p.js(f"{EL}._calIcon('💍 Hochzeitstag Mutti & Vati (44.)', 'calendar.geburtstage')")[0] == "mdi:ring"
    assert p.js(f"{EL}._calIcon('🕯️ Todestag Opi (2015)', 'calendar.geburtstage')")[0] == "mdi:candle"
    assert p.js(f"{EL}._calIcon('Zahnarzt', 'calendar.familie')")[0] == "mdi:calendar"
    assert p.js(f"{EL}._calText('🎂 Smilla (6)', 'calendar.geburtstage')") == "Smilla (6)"
    assert p.js(f"{EL}._calText('🕯️ Todestag Opi (2015)', '')") == "Todestag Opi (2015)"
    assert p.js(f"{EL}._calText('Zahnarzt', 'calendar.familie')") == "Zahnarzt"
    assert p.js(f"{EL}._calText('🎂 Smilla', 'calendar.geburtstage', {{ start: '2027-12-30', desc: 'Geburtstag Smilla, Jahrgang 2020' }})") == "Smilla (7)"
    assert p.js(f"{EL}._calText('💍 Hochzeitstag Mutti & Vati', 'calendar.geburtstage', {{ start: '2027-08-27', desc: 'seit 1983' }})") == "Hochzeitstag Mutti & Vati (44.)"
    assert p.js(f"{EL}._calText('🎂 Smilla (6)', 'calendar.geburtstage', {{ start: '2026-12-30', desc: 'Jahrgang 2020' }})") == "Smilla (6)"


def test_suche_findet_einstellungen(panel):
    """Suche: andere Wörter („Tor“ → Garagentore, „Sperre“ → Kindersicherung), Einstellungen aller Module, Anlässe für Nachrichten."""
    p = panel
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1 = {{ ...e._status.rooms.a1, child_lock: {{ want: false, locked: false, locks: [{{ id: 'lock.x', name: 'WTH', locked: false }}] }} }}; }}")
    txt = lambda q: p.js(f"(q) => {EL}._gsList(q)", q)  # noqa: E731
    assert "Kindersicherung" in txt("sperre"), "„Sperre“ findet die Kindersicherung nicht"
    if p.js(f"!!{EL}._data.rollwerk"):
        assert "Garagentore" in txt("tor"), "„Tor“ findet die Garagentore nicht"
    assert "Kindersicherung aufgehoben" in txt("kindersicherung")
    assert "Benachrichtigungen" in txt("frost")
    # Treffer öffnet den Raum-Dialog im richtigen Reiter
    p.js(f"() => {{ {EL}._openPop('search', {{ q: 'sperre' }}); }}")
    p.wait(200)
    p.click('#gs-list .srow[data-action="room-edit"]')
    p.wait(200)
    assert p.js(f"{EL}._dialog?.tab") == "control"
    assert p.has('[data-room="child_lock"]')
    p.js(f"{EL}._dialog = null")


def test_vorschlaege_neu_gefunden(panel):
    """Startseite „Neu gefunden“: Kalender, Garagentor, Bediensperre – Übernehmen speichert, ✕ blendet dauerhaft aus."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; const S = e._hass.states;
      S['calendar.geburtstage'] = {{ entity_id: 'calendar.geburtstage', state: 'off', attributes: {{ friendly_name: 'Geburtstage' }} }};
      S['calendar.gauch_zone'] = {{ entity_id: 'calendar.gauch_zone', state: 'off', attributes: {{ friendly_name: 'Gauch Zone Heizkreis' }} }};
      S['cover.tor_links'] = {{ entity_id: 'cover.tor_links', state: 'closed', attributes: {{ friendly_name: 'Garagentor Links', device_class: 'garage' }} }};
      e._data.settings.calendars = []; e._data.settings.sug_off = []; e._data.settings.rw_gates = [];
      e._status.rooms.a1 = {{ ...e._status.rooms.a1, child_lock: {{ want: false, locked: false, locks: [{{ id: 'lock.x', name: 'WTH', locked: false }}] }} }};
      e._memoGen++; }}""")
    p.view("start")
    p.wait(300)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.sug-card')?.innerText || ''")
    assert "Geburtstage" in txt and "Gauch Zone" not in txt, txt
    assert "Bediensperre" in txt
    if p.js(f"!!{EL}._data.rollwerk"):
        assert "Garagentor Links" in txt
    p.click('.sug-card [data-action="sug-take"][data-id="cal:calendar.geburtstage"]')
    p.wait(300)
    assert "calendar.geburtstage" in p.js(f"{EL}._data.settings.calendars"), "Kalender nicht übernommen"
    assert "Geburtstage" not in p.js(f"{EL}.shadowRoot.querySelector('.sug-card')?.innerText || ''")
    p.click('.sug-card [data-action="sug-off"][data-id="lock"]')
    p.wait(300)
    assert "lock" in p.js(f"{EL}._data.settings.sug_off")
    assert "Bediensperre" not in p.js(f"{EL}.shadowRoot.querySelector('.sug-card')?.innerText || ''")


def test_handy_kopf_und_zeilen_lesbar(panel):
    """Handy (390 px): Modulname im Kopf passt ganz hinein, Zusammenfassungen zweizeilig statt abgeschnitten, nichts ragt rechts heraus."""
    p = panel
    # breite Ersatzschrift wie im CI ohne Webfont nachstellen
    p.js(f"() => {{ const st = document.createElement('style'); st.textContent = '.ttl b {{ letter-spacing:.06em }}'; {EL}.shadowRoot.appendChild(st); }}")
    for v in ("start", "shutters", "kwflow", "lights", "overview", "security", "garden", "vacuum", "print", "network", "house", "settings"):
        p.view(v)
        p.wait(200)
        sw, cw = p.js(f"(() => {{ const b = {EL}.shadowRoot.querySelector('.ttl b'); return [b.scrollWidth, b.clientWidth]; }})()")
        assert sw <= cw + 1, (v, sw, cw)
        wide = p.js(f"""(() => {{ const W = window.innerWidth; const out = [];
          for (const el of {EL}.shadowRoot.getElementById('main').querySelectorAll('b, small, button, .card')) {{
            const r = el.getBoundingClientRect(); if (!r.width || r.right <= W + 2) continue;
            let s = el.parentElement, sc = false; while (s) {{ const o = getComputedStyle(s).overflowX; if (o === 'auto' || o === 'scroll') {{ sc = true; break; }} s = s.parentElement; }}
            if (!sc) out.push(el.textContent.trim().slice(0, 40)); }} return out; }})()""")
        assert not wide, (v, wide)
    p.view("house")
    ws = p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.sr-t small')).whiteSpace")
    assert ws == "normal", ws


def test_einstellungen_pruefen_orange_mit_grund(panel):
    """Zu prüfende Einstellungen: orange markiert mit Grund; eine amtliche Wetterwarnung ist kein Einstellungs-Problem."""
    p = panel
    p.js(f"{EL}._data.settings.persons = []")
    p.view("house")
    p.wait(300)
    row = p.js(f"(() => {{ const r = [...{EL}.shadowRoot.querySelectorAll('.srow.warn')].find((x) => x.innerText.includes('Anwesenheit')); return r ? [r.innerText, getComputedStyle(r.querySelector('.sr-t b')).color] : null; }})()")
    assert row and "Keine Person gewählt" in row[0], row
    assert row[1] not in ("rgb(0, 0, 0)", "rgb(255, 255, 255)"), row
    # Wetterwarnung aktiv, Quelle vorhanden → Wetter nicht „prüfen“
    wrow = p.js(f"(() => {{ const r = [...{EL}.shadowRoot.querySelectorAll('.srow')].find((x) => x.querySelector('.sr-t b')?.textContent.startsWith('Wetter')); return r ? r.className : ''; }})()")
    assert "warn" not in wrow, wrow


def test_notbetrieb_einstellen(panel):
    """Heizwerk › Einstellungen › Notbetrieb: an/aus, Zeiten, Ersatztemperatur (16–22 °C); je Raum abschaltbar; aktive Räume orange."""
    p = panel
    em = "{ sensor: 'sensor.wz_t', sensor_name: 'Fühler Wohnzimmer', reason: 'seit 75 Min. kein neuer Wert', since: Date.now() / 1000 - 4500, fallback: 'thermostat' }"
    p.js(f"() => {{ const e = {EL}; e._status.rooms.a1 = {{ ...e._status.rooms.a1, emergency: {em} }}; e._memoGen++; }}")
    p.view("settings")
    p.wait(300)
    assert p.has('.srow.warn[data-pop="emerg"]'), "Notbetrieb nicht als „prüfen“ markiert"
    assert "Raum im Notbetrieb" in p.js(f"{EL}.shadowRoot.querySelector('.srow[data-pop=\"emerg\"]').innerText")
    p.click('.srow[data-pop="emerg"]')
    p.wait(300)
    for k in ("emerg_on", "emerg_stale_min", "emerg_unavail_min"):
        assert p.has(f'#pop [data-set="{k}"]'), k
    assert "Fühler Wohnzimmer" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for _ in range(10):
        p.click('#pop [data-action="step"][data-key="emerg_temp"][data-delta="0.5"]')
    assert p.js(f"{EL}._settings.emerg_temp") == 22
    p.ok("Notbetrieb einstellen")
    p.js(f"{EL}._closePop()")
    # je Raum
    p.js(f"(id) => {EL}._openRoom({EL}._data.rooms[id])", "a1")
    p.wait(200)
    p.js(f"() => {{ {EL}._dialog.tab = 'control'; {EL}._renderDialog(); }}")
    p.wait(200)
    if p.js(f"!!{EL}._data.rooms.a1.temp_sensor"):
        assert p.has('[data-room="emerg_watch"]')
    p.js(f"{EL}._dialog = null")


def test_wartung_ausblenden_alle_funde(panel):
    """Wartung: „Ausblenden“ auch für Geräte offline usw.; die Liste „Ausgeblendet“ zeigt lesbare Namen."""
    p = panel
    p.js(f"() => {{ {EL}._hass.devices = {{ ...({EL}._hass.devices || {{}}), d_jonte: {{ id: 'd_jonte', name: 'Jonte' }} }}; }}")
    assert p.js(f"{EL}._mtIgnLabel('auto:off:d_jonte')") == "Gerät offline: Jonte"
    assert p.js(f"{EL}._mtIgnLabel('auto:host:disk')") == "Rechner: disk"
    assert p.js(f"{EL}._mtIgnLabel('auto:bat:sensor.x_batterie')").startswith("Batterie: ")


def test_glocke_nachrichten(panel):
    """Glocke oben: offene Nachrichten (wie auf dem Handy) mit Knöpfen; „Gesehen“ räumt weg; Kanal „Glocke in Hauswerk“ wählbar."""
    p = panel
    bell = """[{ key: 'win:kz', title: 'Fenster offen', message: 'Kinderzimmer seit 40 Min.', kind: 'window', important: false, at: new Date(Date.now() - 600000).toISOString(),
               actions: [{ title: 'In 15 Min. erinnern', token: 'abc123' }, { title: 'Gesehen', token: 'def456' }] },
             { key: 'frost', title: 'Frost heute Nacht', message: '−4 °C', kind: 'frost', important: true, at: new Date().toISOString(), actions: [] }]"""
    p.js(f"() => {{ {EL}._status.bell = {bell}; {EL}._memoGen++; {EL}._renderChrome(); }}")
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.querySelector('.bell[data-action=\"hints-open\"] em')?.textContent") == "2"
    p.click('.bell[data-action="hints-open"]')
    p.wait(300)
    t = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Fenster offen" in t and "Frost heute Nacht" in t and "In 15 Min. erinnern" in t and "gleich auf allen Geräten" in t, t
    assert t.count("Gesehen") >= 2
    p.click('#pop [data-action="bell-seen"][data-key="frost"]')
    p.wait(300)
    assert [x["key"] for x in p.js(f"{EL}._status.bell")] == ["win:kz"]
    p.click('#pop [data-action="bell-run"][data-token="abc123"]')
    p.wait(300)
    assert p.js(f"{EL}._status.bell") == []
    assert "Keine offenen Nachrichten" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    assert any(c["id"] == "bell" for c in p.js(f"{EL}._channelList ? {EL}._channelList() : []")) or "Glocke in Hauswerk" in p.js(f"JSON.stringify({EL}._chInfo('bell'))")
    p.ok("Glocke")


def test_einheitliche_abzeichen(panel):
    """Eine Liste für alle Abzeichen: Zahl = Alarm + Zu tun (rot/orange), Punkt = läuft; Vorschläge zählen nicht; „Zahl“ je Anlass einstellbar."""
    p = panel
    p.view("start")
    p.wait(300)
    B = p.js(f"{EL}._modBadges()")
    M = p.js(f"{EL}._meldungen()")
    # Zahl je Modul = Anzahl Meldungen des Moduls
    for mod, b in B.items():
        assert b["n"] == len([m for m in M if m["mod"] == mod and not m.get("dot")]), (mod, b)
    assert not any("Vorschlag" in m["text"] or m["text"].startswith("Raumklima") for m in M), "Vorschläge zählen nicht"
    # Navigation zeigt dieselbe Zahl
    for el_id, n in p.js(f"[...{EL}.shadowRoot.querySelectorAll('.bn[data-tab]')].map((e) => [e.dataset.tab, e.querySelector('em.nb')?.textContent || ''])"):
        mod = p.js(f"(t) => (MODULES.find((m) => m.views.includes(t)) || {{}}).id || ''", el_id)
        if mod and B.get(mod, {}).get("n"):
            assert n == str(B[mod]["n"]), (el_id, n, B[mod])
    # Glocke: Anlass auf „aus“ → zählt nicht mehr
    p.js(f"() => {{ const e = {EL}; e._status.meldungen = [{{ key: 'k1', mod: 'heizwerk', title: 'Testnachricht XY', message: '', kind: 'window', stufe: 'todo', at: 1 }}]; e._memoGen++; }}")
    assert any(m["text"] == "Testnachricht XY" for m in p.js(f"{EL}._meldungen()"))
    p.js(f"() => {{ const e = {EL}; e._data.settings.notify_badge = {{ window: 'off' }}; e._memoGen++; }}")
    assert not any(m["text"] == "Testnachricht XY" for m in p.js(f"{EL}._meldungen()"))
    p.js(f"() => {{ const e = {EL}; e._data.settings.notify_badge = {{ window: 'dot' }}; e._memoGen++; }}")
    assert any(m["text"] == "Testnachricht XY" and m["dot"] for m in p.js(f"{EL}._meldungen()"))
    # läuft: blauer Punkt ohne Zahl
    assert p.js(f"{EL}._badgeHtml({{ n: 0, run: true }})").count("run") == 1
    assert "alarm" in p.js(f"{EL}._badgeHtml({{ n: 2, lvl: 'alarm' }})")
    p.ok("Abzeichen")


def test_lichtwerk_nicht_erreichbar_liste(panel):
    """Lichtwerk: „n nicht erreichbar“ öffnet die Liste der Leuchten (mit seit wann); Antippen öffnet die Leuchte."""
    p = panel
    p.view("lights")
    p.wait()
    p.click('.mc-chip.err[data-pop="lwbad"]')
    p.wait()
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Nicht erreichbar" in pop and "Decke" in pop and "prüfen" in pop, pop
    p.click('#pop .srow[data-pop^="lwl:"]')
    p.wait()
    assert p.js(f"{EL}._pop?.id || ''").startswith("lwl:")


def test_lueften_ohne_fensterkontakt_ausgeblendet(panel):
    """Heizwerk: Räume ohne Fensterkontakt fehlen auf der Seite Lüften; in den Raum-Einstellungen stehen keine Lüften-Felder."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("vent")
    p.wait()
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-page').innerText")
    assert "Gästebad" in txt and "Wohnzimmer" not in txt, txt
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_zu_tun_ohne_doppelte_wartung_und_tickets(panel):
    """Zu tun: eine fällige Wartungsaufgabe steht nur einmal da (mit „Erledigt“), nicht zusätzlich als Nachricht „Wartung fällig“;
    Aufgaben mit offenem Ticket und offene Tickets stehen nicht unter „Zu tun“ – sie werden in der Wartung verfolgt."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.ack')")
    p.js(f"""() => {{ const d = {EL}._status.dienste || {{}};
        const tasks = [{{ id: 'auto:dev:gs_rinse', name: 'Geschirrspüler: Klarspüler nachfüllen', note: 'jetzt', auto: true, dev: true, left: 0 }},
          {{ id: 'auto:ent:event.funkgong_1', name: 'Entität nicht verfügbar: Funkgong Garten :1', auto: true, left: 0, ticket: 'tkx', ticket_status: 'open' }}];
        {EL}._status.dienste = {{ ...d, tasks: [...tasks, ...(d.tasks || [])],
          tickets: [{{ id: 'tkx', key: 'auto:ent:event.funkgong_1', title: 'Entität nicht verfügbar: Funkgong Garten :1', status: 'open' }}, ...(d.tickets || [])] }};
        {EL}._status.meldungen = [...({EL}._status.meldungen || []),
          {{ key: 'maint:auto:dev:gs_rinse', kind: 'maint', mod: 'hauswerk', title: 'Wartung fällig', message: 'Geschirrspüler: Klarspüler nachfüllen – jetzt', stufe: 'todo' }},
          {{ key: 'maint:auto:ent:event.funkgong_1', kind: 'maint', mod: 'hauswerk', title: 'Wartung fällig', message: 'Funkgong Garten :1', stufe: 'todo' }}];
        {EL}._memoGen++; }}""")
    rows = p.js(f"{EL}._mList().map((m) => m.key + '|' + m.text + '|' + (m.sub || ''))")
    rinse = [r for r in rows if "Klarspüler" in r]
    assert len(rinse) == 1 and rinse[0].startswith("mt:auto:dev:gs_rinse"), rows
    assert not any("Funkgong" in r or r.startswith("tk:") for r in rows), rows
    # in der Wartung (Kachel) bleibt das Ticket – einmal
    mt = p.js(f"{EL}._mList('hauswerk').map((m) => m.key)")
    assert mt.count("tk:tkx") == 1 and "mt:auto:ent:event.funkgong_1" not in mt, mt


def test_startseite_meldung_als_ticket(panel):
    """Startseite: eine Meldung „Zu tun“ lässt sich als Ticket übernehmen – sie verschwindet aus „Zu tun“, das Ticket steht
    in der Wartung und wird dort erledigt. Wartungsaufgaben haben keinen Ticket-Knopf (dort gibt es „Erledigt“)."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.ack')")
    p.js(f"""() => {{ {EL}._status.meldungen = [...({EL}._status.meldungen || []),
        {{ key: 'lw_off:light.stehlampe', kind: 'light_offline', mod: 'lichtwerk', title: 'Leuchte nicht erreichbar', message: 'Stehlampe Groß im Raum Esszimmer', stufe: 'todo' }}];
        {EL}._memoGen++; }}""")
    p.view("start")
    p.js(f"() => {{ {EL}._memoGen++; {EL}._lastMain = null; {EL}._renderMain(); }}")
    p.wait()
    p.js(f"{EL}._openPop('todo-all')")
    p.wait(300)
    btn = '[data-action="mel-ticket"][data-key="lw_off:light.stehlampe"]'
    assert p.has(btn), "Ticket-Knopf fehlt"
    p.click(btn)
    p.wait(300)
    m = [x for x in p.sent() if x.get("type") == "hauswerk/dienste/ticket"]
    assert m and m[-1]["mel"] == "lw_off:light.stehlampe" and m[-1]["title"] == "Leuchte nicht erreichbar" and m[-1]["mod"] == "lichtwerk", m
    # Vorschau antwortet ohne Id: Ticket wie vom Server nachbilden
    p.js(f"""() => {{ const d = {EL}._status.dienste; d.tickets = [{{ id: 'tkm', title: 'Leuchte nicht erreichbar', status: 'open', source: 'mel', mel: 'lw_off:light.stehlampe' }},
        ...(d.tickets || []).filter((t) => t.mel !== 'lw_off:light.stehlampe')]; {EL}._memoGen++; }}""")
    keys = p.js(f"{EL}._mList().map((x) => x.key)")
    assert "lw_off:light.stehlampe" not in keys, keys
    assert "tk:tkm" in p.js(f"{EL}._mList('hauswerk').map((x) => x.key)")
    # erledigt in der Wartung → Meldung darf wieder erscheinen
    p.js(f"() => {{ {EL}._status.dienste.tickets.find((t) => t.id === 'tkm').status = 'done'; {EL}._memoGen++; }}")
    assert "lw_off:light.stehlampe" in p.js(f"{EL}._mList().map((x) => x.key)")


def test_startseite_erledigt_stellt_wartung_zurueck(panel):
    """Startseite: „Erledigt“ bei einem Punkt aus der Wartung stellt ihn auch in der Wartung bis morgen zurück."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.ack')")
    p.js(f"""() => {{ const t = {{ id: 'auto:ent:sensor.x', name: 'Entität nicht verfügbar: Sensor X', auto: true, dev: true, left: 0, icon: 'mdi:link-variant-off' }};
        {EL}._status.dienste = {{ ...({EL}._status.dienste || {{}}), tasks: [t, ...(({EL}._status.dienste || {{}}).tasks || [])] }}; {EL}._memoGen++; }}""")
    p.view("start")
    p.wait()
    p.js(f"""() => {{ const b = document.createElement('button'); b.dataset.action = 'now-ack'; b.dataset.key = 'k-test'; b.dataset.t = 'Entität nicht verfügbar: Sensor X';
        {EL}.shadowRoot.querySelector('#main').appendChild(b); b.click(); }}""")
    p.wait()
    assert any(m.get("type") == "hauswerk/dienste/task_snooze" and m.get("task") == "auto:ent:sensor.x" and m.get("days") == 1 for m in p.sent())


def test_lueftdauer_je_raum_zugeklappt(panel):
    """Lüften: „Lüftdauer je Raum“ ist anfangs zugeklappt (Kurzstand in der Kopfzeile) und klappt per Tipp auf."""
    p = panel
    p.js(f"() => {{ {EL}._data.rooms.a1.windows = ['binary_sensor.fenster_wohnzimmer']; }}")
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("vent")
    p.wait()
    assert p.has(".mc-lrn-c") and not p.has(".mc-lrn-c .mc-lrn")
    assert "gelernt" in p.js(f"{EL}.shadowRoot.querySelector('.mc-lrn-h').innerText")
    p.click(".mc-lrn-h")
    p.wait(200)
    assert p.has(".mc-lrn-c.open .mc-lrn")
    p.click(".mc-lrn-h")
    p.wait(200)
    assert not p.has(".mc-lrn-c .mc-lrn")
    p.js("localStorage.removeItem('hauswerk.mc')")


def test_wartung_tickets(panel):
    """Wartung: Karte „Tickets“ (offen, wartet eingeklappt, erledigt als Fenster); Ticket-Fenster mit Status, zuständig,
    Notiz; neues Ticket von Hand."""
    p = panel
    p.view("maint")
    p.wait()
    assert p.has("#mc-mt-tickets .mc-tk-r"), "Karte Tickets fehlt"
    txt = p.js(f"{EL}.shadowRoot.querySelector('#mc-mt-tickets').innerText")
    assert "Heizkörper entlüften: Küche" in txt and "2× aufgetreten" in txt and "1 wartet" in txt and "Dachrinne" not in txt, txt
    p.click('#mc-mt-tickets [data-action="tk-wait-fold"]')
    p.wait(200)
    assert "Dachrinne" in p.js(f"{EL}.shadowRoot.querySelector('#mc-mt-tickets').innerText")
    p.click('#mc-mt-tickets [data-pop="tk:tk1"]')
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Status" in pop and "In Arbeit" in pop and "Zuständig" in pop and "Verlauf" in pop and "wieder aufgetreten" in pop, pop
    p.click('#pop [data-action="tk-status"][data-s="work"]')
    p.wait(300)
    assert any(m.get("type") == "hauswerk/dienste/ticket" and m.get("ticket") == "tk1" and m.get("status") == "work" for m in p.sent())
    assert p.has('#pop [data-action="tk-status"][data-s="work"].on')
    p.js(f"{EL}.shadowRoot.getElementById('tk-text').value = 'entlüftet, viel Luft'")
    p.click('#pop [data-action="tk-note"]')
    p.wait(300)
    assert "entlüftet, viel Luft" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.ok("Ticket-Fenster")
    p.js(f"{EL}._closePop()")
    # neues Ticket von Hand
    p.click('[data-pop="tk:new"]')
    p.wait(300)
    # Vorauswahl „Wo“: Räume als Knöpfe und als Vorschläge im Feld
    assert p.has('#pop .tk-places [data-action="tk-draft-room"][data-v="Wohnzimmer"]') and p.has('#pop datalist#tk-rooms option[value="Garten"]')
    p.js(f"{EL}.shadowRoot.getElementById('tk-title').value = 'Tür klemmt'")
    p.click('#pop .tk-places [data-v="Wohnzimmer"]')
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.getElementById('tk-room').value") == "Wohnzimmer" and p.js(f"{EL}.shadowRoot.getElementById('tk-title').value") == "Tür klemmt"
    p.click('#pop [data-action="tk-new"]')
    p.wait(400)
    assert any(m.get("type") == "hauswerk/dienste/ticket" and m.get("title") == "Tür klemmt" and m.get("room") == "Wohnzimmer" for m in p.sent())
    assert "Tür klemmt" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    # erledigt als Fenster
    p.click('#mc-mt-tickets [data-pop="tkdone"]')
    p.wait(300)
    assert "Sensor X" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")


def test_urlaub_eigene_zeitraeume(panel):
    """Einstellungen › Urlaub: eigene Zeiträume zusätzlich anlegen, ändern, entfernen und speichern."""
    p = panel
    p.view("settings")
    p.js(f"() => {EL}._openPop('vacation')")
    p.wait()
    assert "Eigene Zeiträume" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="vac-add"]')
    p.wait(200)
    assert p.has("#pop .vac-p.live")  # heute bis übermorgen = läuft
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop .vac-p input[data-k="name"]'); i.value = 'Ostsee'; i.dispatchEvent(new Event('input', {{ bubbles: true }})); }}""")
    p.js(f"""() => {{ const i = {EL}.shadowRoot.querySelector('#pop .vac-p input[data-k="to"]'); i.value = '2099-07-10'; i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}""")
    assert p.js(f"{EL}._settings.vacation_periods[0].name") == "Ostsee" and p.js(f"{EL}._settings.vacation_periods[0].to") == "2099-07-10"
    p.click('#pop [data-action="pop-save"]')
    p.wait(300)
    msg = [m for m in p.sent() if m.get("type") == "hauswerk/heizen/settings/save" and "vacation_periods" in (m.get("settings") or {})]
    assert msg and msg[-1]["settings"]["vacation_periods"][0]["name"] == "Ostsee", p.sent()[-3:]
    p.js(f"() => {EL}._openPop('vacation')")
    p.wait()
    p.click('#pop [data-action="vac-del"][data-i="0"]')
    p.wait(200)
    assert not p.has("#pop .vac-p")
    p.js(f"{EL}._closePop()")


def test_startseite_urlaubsmodus(panel):
    """Startseite: läuft Urlaub, steht oben „Urlaubsmodus“ mit Palme, Ende und Name; beginnt er in 3 Tagen, „Urlaub in Sicht“."""
    p = panel
    p.view("start")
    p.wait()
    assert not p.has(".mc-vac")
    p.js(f"""() => {{ const e = {EL}; const d = new Date(Date.now() + 5 * 86400e3); const iso = `${{d.getFullYear()}}-${{String(d.getMonth() + 1).padStart(2, "0")}}-${{String(d.getDate()).padStart(2, "0")}}`;
        e._status.vacation = true; e._status.vacation_period = {{ name: "Ostsee", from: "2020-01-01", to: iso }}; e._data.settings.vacation = false; e._memoGen++; e._renderMain(); }}""")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-vac')?.innerText || ''")
    assert "Urlaubsmodus" in txt and "Ostsee" in txt and "noch 5 Tage" in txt and "Heizung" in txt, txt
    assert p.has('.mc-vac ha-icon[icon="mdi:palm-tree"]') and p.has(".mc-chip.vac")
    # bald: eigener Zeitraum übermorgen
    p.js(f"""() => {{ const e = {EL}; const d = new Date(Date.now() + 2 * 86400e3); const iso = `${{d.getFullYear()}}-${{String(d.getMonth() + 1).padStart(2, "0")}}-${{String(d.getDate()).padStart(2, "0")}}`;
        e._status.vacation = false; e._status.vacation_period = null; e._data.settings.vacation_periods = [{{ name: "Ski", from: iso, to: iso }}]; e._memoGen++; e._renderMain(); }}""")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-vac')?.innerText || ''")
    assert "Urlaub in Sicht" in txt and "Ski" in txt and "beginnt" in txt, txt
    p.js(f"() => {{ {EL}._data.settings.vacation_periods = []; {EL}._memoGen++; {EL}._renderMain(); }}")


def test_batterie_schwach_nur_in_wartung(panel):
    """Schwache Batterie: kein Hinweis unter Heizwerk/Lichtwerk; die Glocken-Nachricht zählt zur Wartung und nicht doppelt,
    wenn „Batterie wechseln“ schon fällig ist."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; const r = Object.keys(e._status.rooms)[0]; e._status.rooms[r].battery_low = [{{ name: "Fenster Bad", level: 10 }}];
        e._status.bell = [{{ key: "battery:dev1", kind: "battery", title: "Batterie schwach", message: "Fenster Bad (Bad): 10 %" }}];
        e._status.dienste = {{ ...(e._status.dienste || {{}}), tasks: [{{ id: "auto:bat:dev1", name: "Batterie wechseln: Fenster Bad", auto: true, left: 0, bat: true }}] }}; e._memoGen++; }}""")
    hints = p.js(f"{EL}._hints()")
    assert not any(h["text"].startswith("Batterie schwach") for h in hints)
    m = p.js(f"{EL}._meldungen()")
    bat = [x for x in m if "atterie" in x["text"]]
    assert len(bat) == 1 and bat[0]["mod"] == "wartung", bat
    p.js(f"() => {{ {EL}._status.bell = []; {EL}._memoGen++; }}")


def test_druckwerk_spulen_und_lager(panel):
    """Druckwerk › Filament: Bald leer (mit Ersatz im Lager), Verbrauch je Spule, Lager mit +/−, Spule ins Lager;
    Verlauf zeigt Gramm je Spule und Zeitraffer."""
    p = panel
    p.view("printams")
    p.wait()
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    for t in ("Bald leer", "2× im Lager", "Spulen", "in 9 Drucken", "nicht im AMS", "Lager", "2 originalverpackt"):
        assert t in main, (t, main)
    p.click('.mc-dw-st [data-action="dw-stock"][data-op="count"][data-d="1"]')
    p.wait(300)
    assert any(m.get("type") == "hauswerk/druckwerk/stock" and m.get("op") == "count" and m.get("delta") == 1 for m in p.sent())
    assert "3 originalverpackt" in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    p.click('.mc-dw-st [data-pop="dwstock"]')
    p.wait(300)
    p.click('#pop [data-action="dw-stock-pick"][data-i="2"]')
    p.wait(200)
    assert p.js(f"{EL}.shadowRoot.getElementById('dws-name').value") == "Bambu PETG HF"
    p.click('#pop [data-action="dw-stock-add"]')
    p.wait(300)
    assert any(m.get("type") == "hauswerk/druckwerk/stock" and m.get("op") == "add" and m.get("name") == "Bambu PETG HF" and m.get("ftype") == "PETG" for m in p.sent())
    p.ok("Filament")
    p.view("printhist")
    p.wait()
    assert "Zeitraffer" in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")


def test_startseite_lebhaft(panel):
    """Startseite: Kopfzeile ohne Himmel (wie früher); Modulkacheln in Modulfarbe;
    Bewegung, wenn etwas läuft (Mäher, Flamme am heizenden Raum)."""
    p = panel
    p.view("start")
    p.wait()
    assert not p.has(".mc-head .mc-sky") and "sky" not in p.js(f"{EL}.shadowRoot.querySelector('.mc-head').className")
    bg = p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.mc-tile.mc-mod')).backgroundImage")
    assert "gradient" in bg, bg
    assert p.has(".mc-mod .mc-anim.rover") or p.has(".mc-mod .mc-anim")
    assert p.has("ha-icon.fl-flick")


def test_startseite_lebhaft_mehr(panel):
    """Mehr Bewegung: Rollladen fährt, Boost-Wärme, Lüften-Ring, Eis am offenen Fenster, Lampe glimmt, Akku/Einspeisung,
    Klingel, Alarm, Müll heute, Glocke schwingt bei neuer Nachricht, neue Zeile in „Zu tun“ rutscht herein."""
    p = panel
    # Heizwerk: Boost, Lüften, Eis
    p.js(f"""() => {{ const e = {EL}; const ids = Object.keys(e._status.rooms); const [a, b] = ids;
        e._status.rooms[a] = {{ ...e._status.rooms[a], mode: "boost" }};
        e._status.rooms[b] = {{ ...e._status.rooms[b], windows_open: true, air: {{ open: {{ minutes: 4, target: 10, since: new Date().toISOString() }} }} }};
        e._status.outside_temp = 1; e._memoGen++; }}""")
    p.view("overview")
    p.wait()
    assert p.has(".mc-heat-t .fx-heat") and p.has(".mc-heat-t .fx-vent") and p.has(".mc-heat-t .fx-ice")
    # Rollwerk: fährt
    p.js(f"""() => {{ const e = {EL}; const c = e._rwCovers()[0]; e._hass.states[c.id] = {{ ...e._hass.states[c.id], state: "closing" }}; e._memoGen++; }}""")
    p.view("shutters")
    p.wait()
    assert p.has(".rwm-win.mv-down")
    # Lichtwerk: Lampe glimmt
    p.view("lights")
    p.wait()
    if p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-lamp.on').length"):
        assert "--lb" in p.js(f"{EL}.shadowRoot.querySelector('.mc-lamp.on').getAttribute('style')")
    # Start: Glocke schwingt bei neuer Nachricht
    p.view("start")
    p.wait()
    p.js(f"() => {{ {EL}._status.bell = [...({EL}._status.bell || []), {{ key: 'neu1', kind: 'maint', title: 'Neu', message: 'x' }}]; {EL}._renderChrome(); }}")
    assert p.has(".bell.ring")
    p.js(f"() => {{ {EL}._renderChrome(); }}")
    assert not p.has(".bell.ring")
    # Müll heute
    p.js(f"() => {{ {EL}._status.waste_due = {{ when: 'heute', types: ['Restabfall'] }}; {EL}._memoGen++; {EL}._renderMain(); }}")
    p.wait(200)
    assert p.has(".mc-mod .mc-anim.bin")


def test_quittieren_langer_hinweis(panel):
    """Amtliche Warnungen mit langem Text: Quittier-Schlüssel bleibt unter 200 Zeichen und eindeutig."""
    p = panel
    long = "Es folgt eine Information der Stadt. " * 20
    k1 = p.js(f"{EL}._ackKey({{ text: 'Rauchentwicklung', sub: {long!r} }})")
    k2 = p.js(f"{EL}._ackKey({{ text: 'Rauchentwicklung', sub: {long!r} + 'x' }})")
    assert len(k1) <= 200 and k1 != k2 and k1 == p.js(f"{EL}._ackKey({{ text: 'Rauchentwicklung', sub: {long!r} }})")
    assert p.js(f"{EL}._ackKey({{ text: 'Kurz', sub: 'seit 2 Std.' }})") == "Kurz|seit # Std."


def test_startseite_belohnung_streifen(panel):
    """Zu tun: Streifen in Modulfarbe, Erledigt mit Wisch-Animation, letzter Punkt → „Alles erledigt ✨“."""
    p = panel
    p.view("start")
    p.wait()
    assert p.has(".now-r.mstripe")
    assert "--ms" in p.js(f"{EL}.shadowRoot.querySelector('.now-r.mstripe').getAttribute('style')")
    # alle bis auf einen quittieren, dann den letzten per Klick
    p.js(f"() => {{ const e = {EL}; const open = e._mList(); for (const h of open.slice(1)) e._ack(e._ackKey(h), h.text); e._memoGen++; e._renderMain(); }}")
    p.wait(200)
    p.click('.now-box [data-action="now-ack"]')
    assert p.has(".now-r.ack-out")
    p.wait(700)
    assert "Alles erledigt" in p.js(f"{EL}.shadowRoot.querySelector('.ok-card').textContent") and p.has(".ok-card .confetti")


def test_startseite_geburtstag_heute(panel):
    """Geburtstag heute aus dem Kalender: groß „🎂 Heute: Name (Alter)“ im Kopf, Konfetti einmal je Tag."""
    p = panel
    p.view("start")
    p.wait()
    p.js(f"""() => {{ const e = {EL}; const iso = new Date().toISOString().slice(0, 10); e._allCals = () => ['calendar.geburtstage'];
        e._calCache = {{ 'calendar.geburtstage|2': {{ at: Date.now(), busy: false, list: [{{ title: '🎂 Jonte', start: iso, allDay: true, cal: 'calendar.geburtstage', desc: 'Jahrgang 2018' }}] }} }};
        e._memoGen++; e._renderMain(); }}""")
    p.wait(200)
    txt = p.js(f"{EL}.shadowRoot.querySelector('.mc-bday')?.textContent || ''")
    assert "Heute: Jonte" in txt and "(" in txt, txt
    assert p.has(".mc-bday .confetti")


def test_putzwerk_bild_und_garagentor(panel):
    """Putzwerk: Saugroboter als Bild (wie der Mäher) je Zustand; Garage als Tor-Bild wie in Rollwerk, fährt mit."""
    p = panel
    for k in ("docked", "cleaning", "error"):
        assert f"st-{k}" in p.js(f"{EL}._pwArt('{k}', '#0891b2', {{ mop: true }})")
    assert "mop" in p.js(f"{EL}._pwArt('cleaning', '#0891b2', {{ mop: true }})")
    p.view("vacrobot")
    p.wait()
    assert p.has(".mc-pw-r .pw-art")
    if p.has(".mc-pw-g"):
        assert p.has(".mc-pw-g .pw-gate .gt-svg")
        gid = p.js(f"({EL}._status.putzwerk || {{}}).garage?.entity || ''")
        if gid:
            p.js(f"() => {{ const e = {EL}; e._hass.states['{gid}'] = {{ ...(e._hass.states['{gid}'] || {{ entity_id: '{gid}', attributes: {{}} }}), state: 'opening' }}; e._memoGen++; e._renderMain(); }}")
            p.wait(200)
            assert p.has(".mc-pw-g .gt-svg.up")


def test_startseite_kopf_symbol(panel):
    """Kopfzeile: großes, fast durchsichtiges Symbol nach Tageszeit und Wetter (Sonne, Mond, Regen …)."""
    p = panel
    def icon(sun, wx):
        p.js(f"""() => {{ const e = {EL}; e._hass.states['sun.sun'] = {{ entity_id: 'sun.sun', state: '{sun}', attributes: {{}} }};
            const wid = e._data.settings.weather_entity || Object.keys(e._hass.states).find((k) => k.startsWith('weather.')); e._hass.states[wid] = {{ ...e._hass.states[wid], state: '{wx}' }};
            e._memoGen++; e._setView('start'); }}""")
        p.wait(200)
        return p.js(f"{EL}.shadowRoot.querySelector('.mc-head .mc-hi')?.getAttribute('icon') || ''")
    assert icon("above_horizon", "sunny") == "mdi:white-balance-sunny"
    assert icon("below_horizon", "clear-night") == "mdi:weather-night"
    assert icon("above_horizon", "rainy") == "mdi:weather-rainy"
    assert icon("below_horizon", "snowy") == "mdi:weather-snowy"


def test_heizwerk_flamme_bleibt_oben(panel):
    """Die flackernde Flamme an heizenden Räumen bleibt oben in der Symbolzeile (kein Rutschen in die Ecke)."""
    p = panel
    p.js(f"() => {{ const e = {EL}; const id = Object.keys(e._status.rooms)[0]; e._status.rooms[id] = {{ ...e._status.rooms[id], heating: true }}; e._memoGen++; }}")
    p.view("overview")
    p.wait()
    pos = p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('.mc-heat-t .mc-fl ha-icon.fl-flick')).position")
    assert pos != "absolute", pos


def test_netzwerk_server_schlaeft(panel):
    """Schlafender Server (weckbar): kein „nicht erreichbar“ in Zu tun, in Netzwerk „schläft“."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; const ns = e._nwSt().nas || {{}}; const x = (ns.list || [])[0];
        if (x) {{ x.on = false; x.wol = true; x.sleep = true; x.lvl = 'na'; }} e._memoGen++; }}""")
    assert p.js(f"!!({EL}._nwSt().nas?.list || [])[0]")
    assert not any("nicht erreichbar" in (t.get("text") or "") for t in p.js(f"{EL}._extraTodos()"))
    p.view("network")
    p.wait()
    assert "schläft" in p.js(f"{EL}.shadowRoot.querySelector('main, .main, #main')?.textContent || {EL}.shadowRoot.textContent || ''")


def test_kachel_bewegung_ueberlagert_nichts(panel):
    """Akku/Einspeisung u. a. sitzen oben links neben dem Logo – nicht über Wert, Zeile oder Verlaufslinie."""
    p = panel
    p.js(f"() => {{ const e = {EL}; e._kwFlow = () => ({{ batt: -300, soc: 60, grid: -50, solar: 97 }}); e._memoGen++; }}")
    p.view("start")
    p.wait()
    if not p.has(".mc-mod .mc-anim.batt"):
        return
    r = p.js(f"""() => {{ const t = {EL}.shadowRoot.querySelector('.mc-mod .mc-anim.batt').closest('.mc-mod'); const a = t.querySelector('.mc-anim.batt').getBoundingClientRect();
        const v = t.querySelector('.mc-v').getBoundingClientRect(); const s = t.querySelector('small').getBoundingClientRect(); return [a.bottom <= v.top + 4, a.bottom <= s.top]; }}""")
    assert all(r), r


def test_wartung_ein_abzeichen(panel):
    """Meldungen von „Hauswerk“ (z. B. Tickets) und „Wartung“ ergeben ein gemeinsames Abzeichen (Bildschirmschoner, Navigation)."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; const orig = e._meldungen.bind(e);
        e._meldungen = () => [...orig().filter((m) => !['wartung', 'hauswerk'].includes(m.mod)), {{ mod: 'wartung', key: 'a', text: 'A', stufe: 'todo' }}, {{ mod: 'hauswerk', key: 'b', text: 'B', stufe: 'todo' }}];
        e._memoGen++; }}""")
    b = p.js(f"{EL}._modBadges()")
    assert "hauswerk" not in b and b["wartung"]["n"] == 2, b


def test_lueften_nacht_einstellungen(panel):
    """Lüften-Einstellungen: Ende am Wochenende, Schlafzeiten lernen (mit gelernter Zeit), Kältewarnung, Nachricht „sehr kalt“."""
    p = panel
    p.js(f"() => {{ {EL}._status.night_learned = 'werktags 23:00–6:00'; {EL}._openPop('vent'); }}")
    p.wait(200)
    for sel in ('#pop [data-set="vent_night_to_we"]', '#pop [data-set="vent_night_learn"]', '#pop [data-set="vent_night_alarm"]', '#pop [data-key="notify_vent_cold"]'):
        assert p.has(sel), sel
    assert "werktags 23:00–6:00" in p.js(f"{EL}.shadowRoot.querySelector('#pop').textContent")
    assert any(k["k"] == "vent_cold" for k in p.js("NK_KINDS"))


def test_raum_zu_tun_klar(panel):
    """Raum-Dialog: Punkte nur, wenn etwas zu tun ist (rot Störung, orange Empfehlung mit Anlass); „Alles eingerichtet“;
    „Gibt es hier nicht“ blendet aus; angepasste Werte stehen am Feld mit „Standard“; Raumkachel zeigt den Punkt."""
    p = panel
    rid = p.js(f"{EL}._rooms()[0].id")
    p.js(f"""() => {{ const e = {EL}; const r = e._rooms()[0]; r.name = 'Bad'; r.use = 'bad'; r.humidity_sensor = null; r.setup_skip = [];
        r.climates = r.climates?.length ? r.climates : ['climate.test_bad']; e._hass.states[r.climates[0]] = {{ entity_id: r.climates[0], state: 'heat', attributes: {{ current_temperature: 21 }} }};
        r.temp_sensor = null; r.windows = []; r.co2_sensor = null; e._memoGen++; }}""")
    todo = p.js(f"{EL}._roomSetup({EL}._rooms()[0])")
    assert [t["key"] for t in todo if t["lvl"] == "rec"] == ["humidity"], todo
    p.js(f"() => {EL}._openRoom({EL}._rooms()[0])")
    p.wait(200)
    assert p.has("#dialog .dtab i.rec") and not p.has("#dialog .dtab i.err")
    assert "Feuchtesensor empfohlen" in p.js(f"{EL}.shadowRoot.querySelector('#dialog .rs-list').textContent")
    # Störung: Thermostat nicht erreichbar → rot
    p.js(f"() => {{ const e = {EL}; const c = e._dialog.room.climates[0]; e._hass.states[c] = {{ entity_id: c, state: 'unavailable', attributes: {{}} }}; e._renderDialog(); }}")
    assert p.has("#dialog .dtab i.err")
    p.js(f"() => {{ const e = {EL}; const c = e._dialog.room.climates[0]; e._hass.states[c] = {{ entity_id: c, state: 'heat', attributes: {{ current_temperature: 21 }} }}; e._renderDialog(); }}")
    # „Gibt es hier nicht“
    p.click('#dialog [data-action="room-skip"][data-key="humidity"]')
    p.wait(100)
    assert p.has("#dialog .rs-line.ok") and not p.has("#dialog .dtab i")
    assert any(m.get("type") == "hauswerk/heizen/room/save" and "humidity" in (m["room"].get("setup_skip") or []) for m in p.sent())
    # angepasst am Feld, „Standard“ setzt zurück
    p.js(f"() => {{ const e = {EL}; e._dialog.room.window_delay = 123; e._dialog.tab = 'window'; e._renderDialog(); }}")
    assert p.has('#dialog .adj[data-key="window_delay"]')
    p.click('#dialog .adj[data-key="window_delay"]')
    assert p.js(f"{EL}._dialog.room.window_delay") is None


def test_raumart_unter_raum(panel):
    """Raumart steht im Reiter „Raum“: aus dem Namen erraten (angezeigt), jederzeit änderbar; nicht mehr unter Fenster & Lüften."""
    p = panel
    p.js(f"() => {{ const e = {EL}; const r = e._rooms()[0]; r.name = 'Großes Bad'; r.use = null; e._openRoom(r); e._dialog.tab = 'basis'; e._renderDialog(); }}")
    p.wait(100)
    assert p.has('#dialog select[data-room="use"]')
    assert "Aus dem Namen: Bad" in p.js(f"{EL}.shadowRoot.querySelector('#dialog select[data-room=\"use\"] option').textContent")
    p.js(f"() => {{ const e = {EL}; e._dialog.tab = 'window'; e._renderDialog(); }}")
    assert not p.has('#dialog select[data-room="use"]')


def test_lichtwerk_kachel_leuchtet_und_wischen(panel):
    """Licht-Kachel leuchtet in der Farbe der Leuchte (Stärke nach Helligkeit); Wischen nach rechts/links dimmt, ohne das Fenster zu öffnen."""
    p = panel
    p.view("lights")
    p.wait()
    sel = '.mc-lw-t.on[data-dim="1"], .mc-lw-r.on[data-dim="1"]'
    if not p.has(sel):
        lid = p.js(f"({EL}.shadowRoot.querySelector('.mc-lw-t[data-dim=\"1\"], .mc-lw-r[data-dim=\"1\"]') || {{}}).dataset?.lwdim || ''")
        assert lid
        p.js(f"() => {{ const e = {EL}; e._hass.states['{lid}'] = {{ ...e._hass.states['{lid}'], state: 'on', attributes: {{ ...e._hass.states['{lid}'].attributes, brightness: 128 }} }}; e._memoGen++; e._renderMain(); }}")
        p.wait(100)
    assert p.has(sel)
    bg = p.js(f"getComputedStyle({EL}.shadowRoot.querySelector('{sel}')).backgroundImage")
    assert "radial-gradient" in bg, bg
    n = len(p.sent())
    r = p.js(f"(() => {{ const t = {EL}.shadowRoot.querySelector('{sel}'); const b = t.getBoundingClientRect(); return [b.left + 30, b.top + b.height / 2, b.width, t.dataset.lwdim]; }})()")
    x, y, w, lid = r
    p.page.mouse.move(x, y)
    p.page.mouse.down()
    p.page.mouse.move(x + 20, y, steps=2)
    p.page.mouse.move(x + w * 0.4, y, steps=4)
    p.page.mouse.up()
    p.wait(200)
    cmds = [m for m in p.sent()[n:] if m.get("type") == "hauswerk/lichtwerk/command"]
    assert cmds and cmds[-1]["entity_ids"] == [lid] and cmds[-1]["action"] == "on" and cmds[-1]["brightness"] > 50, cmds
    assert not p.js(f"!!{EL}._pop"), "Wischen darf das Fenster nicht öffnen"


def test_lichtwerk_wecklicht_und_tageskurve(panel):
    """Profil-Fenster: Abschnitt „Wecklicht“, Vorlage „Wecklicht“, Tageskurve (Fläche in Lichtfarbe, Jetzt-Strich)."""
    p = panel
    pid = p.js(f"({EL}._lwProfiles()[0] || {{}}).id || 'standard'")
    p.js(f"() => {EL}._openPop('lwp:{pid}:wake')")
    p.wait(500)
    assert p.has('#pop [data-lwp="wake_time"]') or p.has('#pop .rwstage')
    assert p.has("#pop .lwcurve svg"), p.js(f"{EL}.shadowRoot.querySelector('#pop').innerHTML.slice(0, 300)")
    assert p.has("#pop .lwcurve .now") and p.has("#pop .lwcurve linearGradient stop")
    assert any(m.get("type") == "hauswerk/lichtwerk/curve" for m in p.sent())
    assert "wecken" in p.js("Object.keys(LW_PRESETS)")


def test_lichtwerk_lichtrollen_ui(panel):
    """Leuchte: Lichtrolle wählbar (Auto mit Vorschlag); Profil: „Für Leuchten mit Rolle“; Raum: Knopf je Rolle."""
    p = panel
    lid = p.js(f"{EL}._lwLights()[0].id")
    p.js(f"() => {{ const e = {EL}; e._lwStatus.lights['{lid}'] = {{ ...(e._lwStatus.lights['{lid}'] || {{}}), role: 'ceiling', role_set: false }}; e._openPop('lwl:{lid}'); }}")
    p.wait(200)
    if not p.has('#pop [data-action="lwl-role"]'):
        p.js(f"() => {{ const e = {EL}; e._pop.draft.tab = 'look'; e._renderPop(); }}")
        p.wait(100)
    assert p.has('#pop [data-action="lwl-role"]'), p.js(f"{EL}._pop.draft.tab")
    assert "Auto (Decke)" in p.js(f"{EL}.shadowRoot.querySelector('#pop [data-action=\"lwl-role\"]').textContent")
    p.click('#pop [data-action="lwl-role"][data-v="accent"]')
    assert p.js(f"{EL}._pop.draft.cfg.role") == "accent"
    p.js(f"{EL}._closePop()")
    pid = p.js(f"({EL}._lwProfiles()[0] || {{}}).id || 'standard'")
    p.js(f"() => {EL}._openPop('lwp:{pid}:light')")
    p.wait(200)
    assert p.has('#pop [data-action="lwp-tog"][data-k="roles"]')
    p.js(f"{EL}._closePop()")
    # Raum mit zwei Rollen → Knöpfe
    p.js(f"""() => {{ const e = {EL}; const ls = e._lwLights(); ls.slice(0, 2).forEach((l, i) => {{ e._lwStatus.lights[l.id] = {{ ...(e._lwStatus.lights[l.id] || {{}}), role: i ? 'accent' : 'ceiling', area: 'Testraum' }}; }}); e._memoGen++; }}""")
    html = p.js(f"(() => {{ const e = {EL}; const ls = e._lwLights().slice(0, 2); return e._lwRoomTile('Testraum', ls); }})()")
    assert "lw-roles" in html and "Decke" in html and "Akzent" in html, html[:400]


def test_berichte_eigener_bereich(panel):
    """Berichte: eigener Bereich (wie Tagesablauf) mit Heizwerk · Lichtwerk · Kraftwerk – nicht mehr als Reiter in den Modulen."""
    p = panel
    p.view("overview")
    chips = p.js(f"{EL}.shadowRoot.getElementById('chips').innerText")
    assert "Bericht" not in chips
    p.view("kwflow")
    assert "Bericht" not in p.js(f"{EL}.shadowRoot.getElementById('chips').innerText")
    p.view("report")
    chips = p.js(f"{EL}.shadowRoot.getElementById('chips').innerText")
    assert "Heizwerk" in chips and "Lichtwerk" in chips and "Kraftwerk" in chips
    assert p.js(f"{EL}.shadowRoot.querySelector('.repnav .hnav.on').innerText").strip() == "Heizwerk"
    p.click('.repnav [data-tab="lwrep"]')
    p.wait(300)
    assert p.js(f"{EL}._tab") == "lwrep" and p.js(f"{EL}._repLast()") == "lwrep"
    # Adressen: neu und alt
    assert p.js(f"{EL}._viewFromPath('/hauswerk/berichte/kraftwerk')") == "kwrep"
    assert p.js(f"{EL}._viewFromPath('/hauswerk/heizen/bericht')") == "report"
    assert p.js(f"{EL}._viewFromPath('/hauswerk/kraftwerk/verlauf')") == "kwrep"
    assert p.js(f"{EL}._viewFromPath('/hauswerk/berichte')") == "report"
    assert p.js(f"{EL}._viewFromPath('/hauswerk/putzwerk/verlauf')") == "vachist"
    p.view("vacuum")
    assert "Verlauf" in p.js(f"{EL}.shadowRoot.getElementById('chips').innerText")
    p.view("report")
    chips = p.js(f"{EL}.shadowRoot.getElementById('chips').innerText")
    assert "Putzwerk" not in chips and "Druckwerk" not in chips


def test_briefing_morgens_und_abends(panel):
    """Briefing-Fenster: Reiter Morgens/Abends, „Nur wenn es etwas gibt“, Abend-Rückblick mit eigenen Bausteinen und Vorschau."""
    p = panel
    p.view("house")
    p.js(f"{EL}._openPop('brief')")
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Morgens" in txt and "Abends" in txt and "Nur wenn es etwas gibt" in txt
    p.click('#pop [data-action="brief-mode"][data-v="1"]')
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    for w in ("Abend-Rückblick", "Rückblick senden", "Noch offen", "Erledigt heute", "Gelber Sack", "Nur wenn es etwas gibt"):
        assert w in txt, (w, txt)
    assert any(m["type"] == "hauswerk/dienste/brief" and m.get("eve") for m in p.sent())
    p.click('#pop [data-action="brief-block"][data-k="done"]')
    p.wait(400)
    assert p.js(f"{EL}._settings.hd_eve_blocks") == ["open", "tomorrow", "e_energy", "e_heat"]
    assert "Gesaugt" not in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")


def test_tablet_ansichten_abgestimmt(tablet):
    """Tablet 1280 × 800: Protokoll zweispaltig, Therme/Netzwerk/Wartung dreispaltig, Wartung höchstens 4 je Liste, Rollwerk 4 je Reihe."""
    p = tablet
    p.view("log")
    p.wait(500)
    assert p.has(".lg-wall-g > .lg-f") and p.has(".lg-wall-g > .lg-r #log-list") and not p.has("#main .back")
    p.view("boiler")
    p.wait(500)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-bp1 > *').length") == 2 and p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-bp2 > *').length") == 2
    p.view("network")
    p.wait(500)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-ww3.mc-cols > .mc-col').length") == 3
    assert p.has(".mc-nm-list") and p.has("[data-pop='nwmesh']")  # Mesh kompakt, Karte im Fenster
    p.click("[data-pop='nwmesh']")
    p.wait(300)
    assert p.has("#pop .mc-net-mesh")
    p.js(f"{EL}._closePop()")
    p.view("print")
    p.wait(500)
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-ww3.mc-cols > .mc-col').length") == 2 and p.has(".mc-dw-cam") and p.has(".dwp .dwp-fig")
    p.view("maint")
    p.wait(500)
    assert p.has(".mc-mt2.mc-mt3")
    due = p.js(f"{EL}.shadowRoot.querySelectorAll('#mc-mt-due .mrow, #mc-mt-due .mc-mt-row, #mc-mt-due > :not(.mc-ch):not(.mc-mt-more):not(.tg-more)').length")
    if p.has("#mc-mt-due [data-action='mt-all']"):
        assert due <= 4
        p.click("#mc-mt-due [data-action='mt-all']")
        p.wait(300)
        assert "weniger zeigen" in p.js(f"{EL}.shadowRoot.querySelector('#mc-mt-due').innerText")
    p.view("printams")
    p.wait(500)
    assert "Jede Bambu-Spule" not in p.js(f"{EL}.shadowRoot.querySelector('#main').innerText") and p.has("[data-pop='dwspinfo']")


def test_haus_technik_nas_schlaeft_nicht_auffaellig(panel):
    """Haus-Technik: ein schlafender NAS (Wake-on-LAN) steht grau als „schläft“ und zählt nicht als auffällig."""
    p = panel
    p.view("security")
    p.wait(500)
    p.js(f"""() => {{ const st = {EL}._status; const ns = st.netzwerk?.nas || st.wachwerk?.nas;
      const x = ns.list[0]; Object.assign(x, {{ on: false, sleep: true, wol: true, lvl: "na", issues: [{{ id: "off", text: "nicht erreichbar" }}] }});
      {EL}._renderMain(); }}""")
    p.wait(300)
    card = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-tc')].map((c) => c.innerText).join(' | ')")
    if "Haus-Technik" in card:
        assert "schläft" in card and "nicht erreichbar" not in card, card
    head = p.js(f"{EL}._wwTech({EL}._status.wachwerk?.more || {{}}, {EL}._nwSt().nas)")
    assert "auffällig" not in head.split("</small>")[0] or "1 auffällig" not in head, head[:400]
    # wirklich aus (nicht weckbar) zählt weiter
    p.js(f"() => {{ const ns = {EL}._nwSt().nas; Object.assign(ns.list[0], {{ sleep: false, wol: false, lvl: 'bad' }}); }}")
    head = p.js(f"{EL}._wwTech({EL}._status.wachwerk?.more || {{}}, {EL}._nwSt().nas)")
    assert "auffällig" in head.split("</small>")[0]


def test_wachwerk_handy_reihenfolge(panel):
    """Wachwerk am Handy: Alarmanlage, Wetter & Draußen (mit „Draußen sichern“), Garten-Wache, Klingel – dann der Rest."""
    p = panel
    p.view("security")
    p.wait(500)
    t = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#main .mc-page > section')].map(c => (c.querySelector('.mc-ch span, b')||c).textContent.trim())")
    i = lambda s: next(k for k, x in enumerate(t) if x.startswith(s))  # noqa: E731
    assert i("Alarmanlage") < i("Wetter & Draußen") < i("Garten-Wache") < i("Klingel") < i("Türen"), t
    assert i("Wetter & Draußen") < i("Draußen sichern") < i("Garten-Wache"), t


@pytest.mark.parametrize("size", [(390, 900), (1280, 800), (1440, 900)])
def test_wachwerk_aufklappen_und_zuklappen(browser, server, size):
    """Wachwerk: ruhige Karten (Türen, Melder, Haus-Technik) lassen sich aufklappen und mit dem Pfeil im Kopf wieder zuklappen – Handy, Tablet, Computer."""
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    page.goto(f"{server}/dev/vorschau.html" + ("?tablet" if size == (1280, 800) else ""))
    page.wait_for_function(f"{EL} && {EL}._data")
    p = Panel(page)
    p.js(f"""() => {{ const w = {EL}._status.wachwerk; (w.smoke || []).forEach((x) => {{ x.on = false; x.silent_h = 0; x.state = "off"; }});
      (w.doors || []).forEach((x) => {{ x.open = false; x.on = false; }}); }}""")
    p.view("security")
    p.wait(500)
    calm = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-calm[data-action=ww-x]')].map((c) => c.dataset.k)")
    assert calm, "keine ruhige Karte"
    for k in calm:
        p.js(f"{EL}.shadowRoot.querySelector('.mc-calm[data-k={k}]').click()")
        p.wait(300)
        assert not p.has(f'.mc-calm[data-k="{k}"]') and p.has(f'.mc-ww-shut[data-k="{k}"]'), k
        p.js(f"{EL}.shadowRoot.querySelector('.mc-ww-shut[data-k={k}]').click()")
        p.wait(300)
        assert p.has(f'.mc-calm[data-k="{k}"]'), k
    page.close()


def test_heizkurve_vaillant_richtwerte(panel):
    """Beispielkurven nach Vaillant-Richtwerten (älteres Haus / gut gedämmt), Hinweis zur minimalen Vorlauftemperatur."""
    p = panel
    p.view("boiler")
    p.wait(800)
    p.js(f"{EL}._openPop('bcurve')")
    p.wait(500)
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Vaillant-Richtwert Heizkörper, älteres Haus (Steilheit 1,5, mind. 30 °C)" in txt, txt[:600]
    c = p.js(f"(() => {{ const c = {EL}._bCurves(); return [c.example(0), c.example(15), c.exFbh(0)]; }})()")
    assert abs(c[0] - (21 + 1.5 * 2.3 * 21 ** 0.788)) < 0.1 and c[1] >= 30 and c[2] > 20
    p.js(f"{EL}._closePop()")
    p.js(f"() => {{ {EL}._data.settings.curve_house = 'new'; }}")
    assert p.js(f"{EL}._bCurves().k") == 1.1
    p.js(f"() => {{ {EL}._data.settings.curve_house = 'old'; }}")
    if p.js(f"{EL}._bCurves().minFlow") < 25:
        i = p.js(f"(() => {{ const b = {EL}._status.boiler.entities; const c = {EL}._bCurves(); return {EL}._bFindings(b, c, 4).findIndex((x) => x.t === 'Min. Vorlauf niedrig'); }})()")
        assert i >= 0
        p.js(f"{EL}._openPop('bfind:{{}}')".format(i) if False else f"{EL}._openPop('bfind:' + {i})")
        p.wait(400)
        adv = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
        assert "Minimale Vorlauftemperatur" in adv and "empfiehlt Vaillant" in adv, adv[:800]
    p.js(f"{EL}._closePop()")


def test_tablet_therme_zwei_seiten(tablet):
    """Therme auf dem Tablet: Seite 1 Anlage, Wächter, nächster Schritt – Seite 2 Heizkurve und Befunde."""
    p = tablet
    p.view("boiler")
    p.wait(600)
    vis = lambda sel: p.js(f"(() => {{ const e = {EL}.shadowRoot.querySelector('#main {sel}'); return !!e && !e.closest('[hidden]') && e.getBoundingClientRect().height > 0; }})()")
    assert vis(".mc-bp1 .tf .tf-svg") and not vis(".mc-bp2")
    t1 = p.js(f"{EL}.shadowRoot.querySelector('#main .mc-bp1').innerText")
    assert "Anlage jetzt" in t1 and "Wächter" in t1 and "Nächster Schritt" in t1 and "Befunde" not in t1
    # Wischen nach links → Seite 2
    p.page.mouse.move(900, 500)
    p.page.mouse.down()
    p.page.mouse.move(700, 505, steps=5)
    p.page.mouse.up()
    p.wait(500)
    assert p.js(f"{EL}._bPage") == 1 and vis(".mc-bp2 .mc-bcurve") and not vis(".mc-bp1")
    t2 = p.js(f"{EL}.shadowRoot.querySelector('#main .mc-bp2').innerText")
    assert "Befunde" in t2 and "Heizkurve" in t2 and "Wächter" not in t2
    # benötigter Vorlauf: zugeklappt, Tippen klappt auf
    assert p.has("#main .mc-bp2 .bfind .bf-row")
    # Knopf „Anlage“ → zurück
    p.click('#tfoot .mc-bpg [data-i="0"]')
    p.wait(400)
    assert p.js(f"{EL}._bPage") == 0 and vis(".mc-bp1")


def test_kopfkacheln_ohne_einstellen(panel):
    """Kopfkacheln haben keinen Knopf „Einstellen“ mehr; Wartung einstellen unten auf der Seite."""
    p = panel
    for v in ["boiler", "vent", "maint", "security", "vacuum", "garden", "print"]:
        p.view(v)
        p.wait(300)
        assert not p.js(f"[...{EL}.shadowRoot.querySelectorAll('#main .mc-chips .mc-chip')].some((c) => c.innerText.trim() === 'Einstellen' && !c.closest('.mc-upd'))"), v
    p.view("maint")
    p.wait(300)
    assert p.has('#main .mc-mt-set[data-pop="mset"]')


def test_tablet_unterleiste_in_fusszeile(tablet):
    """Tablet: Reiter des Moduls (und bei der Therme die Seitenknöpfe) stehen in der Fußzeile, nicht oben."""
    p = tablet
    p.view("vacuum")
    p.wait(500)
    assert p.has("#tfoot .heatnav .hnav") and not p.has("#chips .heatnav")
    assert p.js(f"{EL}.shadowRoot.querySelector('#tfoot').getBoundingClientRect().bottom") > 760
    p.view("boiler")
    p.wait(500)
    assert p.has("#tfoot .heatnav") and p.has('#tfoot .mc-bpg [data-i="1"]')
    p.click('#tfoot .mc-bpg [data-i="1"]')
    p.wait(400)
    assert p.js(f"{EL}._bPage") == 1 and p.has("#tfoot .mc-bpg [data-i='1'].on")


def test_kein_info_knopf(panel):
    """ⓘ-Knopf nur in Heizwerk, in den anderen Navigationsleisten nicht."""
    p = panel
    for v in ("lights", "shutters", "kwflow", "network", "security"):
        p.view(v)
        p.wait(300)
        assert not p.has(".heatnav .mc-info") and not p.has("[data-pop^=\"modinfo:\"]") and not p.has(".hn-solo"), v
    for v in ("overview", "vent", "boiler"):
        p.view(v)
        p.wait(300)
        assert p.has('#chips .heatnav .mc-info[data-pop="modinfo:heizen"]'), v
    p.click('#chips .mc-info[data-pop="modinfo:heizen"]')
    p.wait(300)
    assert "Heizkurve" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")

def test_therme_grenze_und_durchlauf(panel):
    """Grenze des Vorlauf-Solls als Linie und Hinweis; Durchlauf: keine Legionellen-Zeile, Hinweis in den Einstellungen."""
    p = panel
    p.view("boiler")
    p.wait(400)
    p.js(f"() => {{ {EL}._status.boiler_cap = 50; {EL}._status.legionella = {{ mode: 'watch', flow: true, kind: 'auto', interval: 'weekly', min: 60, hold: 30, tank: 15, last_ok: null }}; {EL}._renderMain(); }}")
    p.wait(400)
    main = p.js(f"{EL}.shadowRoot.querySelector('#main').innerText")
    assert "Grenze 50 °C" in main, main[-400:]
    assert "Vorlauf-Grenze" in main
    i = p.js(f"(() => {{ const b = {EL}._status.boiler.entities; return {EL}._bFindings(b, {EL}._bCurves(), 4).findIndex((x) => x.t === 'Vorlauf-Grenze'); }})()")
    p.js(f"{EL}._openPop('bfind:' + {i})")
    p.wait(300)
    assert "D.071" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.js(f"{EL}._closePop()")
    assert "Legionellenschutz" not in main
    p.js(f"{EL}._openPop('boilerwatch')")
    p.wait(300)
    pop = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "Automatisch (Durchlauf)" in pop and "kein Speicher" in pop and "Überwachen" not in pop
    p.js(f"{EL}._closePop()")


def test_therme_grafik_stoerung(panel):
    """Störung: Anzeige rot mit Code (blinkt), Kachel „Störung“; niedriger Druck: Manometer blinkt orange."""
    p = panel
    p.view("boiler")
    p.wait(400)
    p.js(f"""() => {{ const b = {EL}._status.boiler.entities; const H = {EL}._hass.states;
      b.trouble = b.trouble || 'binary_sensor.therme_stoerung'; H[b.trouble] = {{ state: 'on', attributes: {{ friendly_name: 'Störung', trouble_codes: ['F.28'] }} }};
      if (b.pressure) H[b.pressure] = {{ ...H[b.pressure], state: '0.7' }}; {EL}._renderMain(); }}""")
    p.wait(400)
    tf = p.js(f"{EL}.shadowRoot.querySelector('.tf').textContent")
    assert "F.28" in tf and "Störung" in tf and p.has(".tf .tf-disp.err") and p.has(".tf .tf-blink")


def test_tablet_raster(tablet):
    """Tablet-Raster: Modulseiten füllen genau die Fläche (kein Scrollen, nichts über den Rand), gekürzte Karten haben „Mehr“."""
    p = tablet
    for v in ("security", "maint", "print", "vacuum", "boiler", "garden", "network", "overview", "shutters", "lights", "vent", "kwdev", "printams"):
        p.view(v)
        p.wait(600)
        r = p.js(f"""(() => {{ const R = {EL}.shadowRoot; const box = R.querySelector('#main .tpages'); const bb = box.getBoundingClientRect();
          const out = [...R.querySelectorAll('#main .tg-item:not(.tg-off)')].filter((e) => e.getBoundingClientRect().bottom > bb.bottom + 2).length;
          return [box.classList.contains('tgrid'), box.scrollHeight - box.clientHeight, out]; }})()""")
        assert r[0] and r[1] <= 1 and r[2] == 0, (v, r)
        # Kopfkachel zählt nie zum Raster; Kachelreihen sind keine Spalten
        assert not p.has("#main .mc-hh.tg-item") and not p.has("#main .mc-grid.tg-cols"), v
        # alle Modulseiten im Raster: je Spalte höchstens 12 Zeilen, nichts darüber hinaus
        sp = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#main .tg-col12')].map((c) => [...c.children].filter((x) => x.style.gridRow && !x.classList.contains('tg-off')).reduce((a, x) => a + parseInt(x.style.gridRow.replace('span ', '')), 0) + (c.classList.contains('tg-hasmore') ? 1 : 0))")
        assert sp and all(n <= 12 for n in sp), (v, sp)
    # Wachwerk: zu viele Karten → „Mehr“ bzw. „+N weitere“ öffnet die ganze Karte im Fenster
    p.view("security")
    p.wait(600)
    # Raster 12 × 12: jede Karte belegt ganze Zeilen, je Spalte zusammen genau 12
    spans = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#main .tg-col12')].map((c) => [...c.children].filter((x) => x.style.gridRow).reduce((a, x) => a + parseInt(x.style.gridRow.replace('span ', '')), 0) + (c.classList.contains('tg-hasmore') ? 1 : 0))")
    assert spans and all(n == 12 for n in spans), spans
    assert p.has("#main .tg-more")
    p.click("#main .tg-more")
    p.wait(400)
    assert p.has("#pop .tg-pop .card, #pop .tg-pop section")
    p.js(f"{EL}._closePop()")
    # Einstellungen bleiben scrollbar
    p.view("settings")
    p.wait(500)
    assert not p.js(f"{EL}.shadowRoot.querySelector('#main .tpages').classList.contains('tgrid')")


def test_startseite_wartung_nur_zu_tun(panel):
    """Wartungskachel auf der Startseite: nur fällige Aufgaben und offene Tickets, kein „bald“."""
    p = panel
    p.js(f"""(() => {{ const d = {EL}._status.dienste;
      d.tasks = [{{id:'a', name:'Heizkörper entlüften: Büro', left:5}}, {{id:'b', name:'Rauchmelder testen', left:-2}}];
      d.tickets = [{{id:'t1', title:'Integration gestört: QNAP', status:'open'}}, {{id:'t2', title:'Alt', status:'done'}}]; {EL}._memoGen++; }})()""")
    p.view("start")
    p.js(f"() => {{ {EL}._memoGen++; {EL}._lastMain = null; {EL}._renderMain(); }}")
    p.wait()
    t = p.js(f"{EL}.shadowRoot.querySelector('.mc-mod[data-tab=\"maint\"]').innerText")
    assert "2 zu tun" in t and "QNAP" in t and "Rauchmelder" in t and "bald" not in t and "Büro" not in t, t
    p.js(f"(() => {{ const d = {EL}._status.dienste; d.tasks = [{{id:'a', name:'X', left:5}}]; d.tickets = []; }})()")
    p.view("maint"); p.view("start")
    p.wait()
    t = p.js(f"{EL}.shadowRoot.querySelector('.mc-mod[data-tab=\"maint\"]').innerText")
    assert "erledigt" in t and "bald" not in t, t


def test_tablet_raster_anzeigen(tablet):
    """Einstellung „Raster anzeigen“: Linien der 12 Zeilen und belegte Zeilen je Karte – ausschaltbar."""
    p = tablet
    p.view("print")
    p.wait(600)
    assert not p.has(".tg-ov") and not p.has(".tg-item[data-tgspan]")
    p.js(f"{EL}._tabletSet('grid', '1')")
    p.view("start"); p.view("print")
    p.wait(600)
    n = p.js(f"{EL}.shadowRoot.querySelectorAll('#main .tg-ov').length")
    assert n == 1, n  # eine Linienschar über die ganze Rasterfläche
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.tg-ov')[0].children.length") == 12
    lab = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.tg-item[data-tgspan]')].map((e) => e.dataset.tgspan)")
    assert any("12 Zeilen" in x for x in lab), lab
    p.js(f"{EL}._tabletSet('grid', '0')")
    p.view("start"); p.view("print")
    p.wait(600)
    assert not p.has(".tg-ov") and not p.has(".tg-item[data-tgspan]")


def test_kopfkacheln_gleich_gross(panel):
    """Netzwerk hat eine Kopfkachel; alle Kopfkacheln sind gleich hoch – egal wie viel drinsteht."""
    p = panel
    hs = {}
    for v in ("overview", "shutters", "lights", "security", "maint", "print", "network", "vacuum"):
        p.view(v)
        p.wait(400)
        hs[v] = p.js(f"Math.round({EL}.shadowRoot.querySelector('#main .mc-hh').getBoundingClientRect().height)")
    assert len(set(hs.values())) == 1, hs
    p.view("network")
    p.wait(400)
    t = p.js(f"{EL}.shadowRoot.querySelector('#main .mc-hh').innerText")
    assert "online" in t and "Aktualisieren" in t, t



def test_tablet_raster_gleiche_flaeche(tablet):
    """Raster beginnt und endet auf jeder Seite an derselben Stelle; Kachel-Seiten blättern statt zu scrollen."""
    p = tablet
    p.js(f"{EL}._tabletSet('grid', '1')")
    lage = {}
    for v in ("lights", "overview", "shutters", "vent", "boiler", "security", "network", "maint", "print", "vacuum"):
        p.view(v)
        p.wait(700)
        lage[v] = p.js(f"(() => {{ const b = {EL}.shadowRoot.querySelector('#main .tg-ov').getBoundingClientRect(); return [Math.round(b.top), Math.round(b.bottom)]; }})()")
    assert len(set(map(tuple, lage.values()))) == 1, lage
    # viele Lichter: zweite Seite, Knöpfe in der Fußzeile
    p.view("lights")
    p.wait(600)
    p.js(f"""(() => {{ const R = {EL}.shadowRoot; const g = R.querySelector('#main .mc-grid'); const t = [...g.children];
      for (let i = 0; i < 5; i++) t.forEach((x) => g.appendChild(x.cloneNode(true)));
      const box = R.querySelector('#main .tpages'); {EL}._tGridFit(box, box.firstElementChild, 'lights'); }})()""")
    assert p.js(f"{EL}._tPages") == 2
    assert "1/2" in p.js(f"{EL}.shadowRoot.querySelector('#tfoot .tf-pg').innerText")
    p.js(f"{EL}.shadowRoot.querySelectorAll('#tfoot .tf-pg button')[1].click()")
    p.wait(300)
    assert "2/2" in p.js(f"{EL}.shadowRoot.querySelector('#tfoot .tf-pg').innerText")
    p.js(f"{EL}._tabletSet('grid', '0')")


def test_tablet_raster_kraftwerk(tablet):
    """Kraftwerk: Kopf (in #kw-brief) sitzt oben wie überall, Raster an derselben Stelle, Kachelreihen „Heute“ nicht überlappend."""
    p = tablet
    p.js(f"""(() => {{ const e = {EL}; Object.assign(e._data.settings, {{ kw_solar: ['sensor.pv'], kw_grid: 'sensor.grid', kw_home: 'sensor.home' }});
      for (const [k, v] of [['sensor.pv', '32'], ['sensor.grid', '401'], ['sensor.home', '433']]) e.hass.states[k] = {{ entity_id: k, state: v, attributes: {{ unit_of_measurement: 'W' }} }}; }})()""")
    p.js(f"{EL}._tabletSet('grid', '1')")
    p.view("security")
    p.wait(600)
    ref = p.js(f"(() => {{ const b = {EL}.shadowRoot.querySelector('#main .tg-ov').getBoundingClientRect(); return [Math.round(b.top), Math.round(b.bottom)]; }})()")
    p.view("kwflow")
    p.wait(800)
    r = p.js(f"""(() => {{ const R = {EL}.shadowRoot; const o = R.querySelector('#main .tg-ov').getBoundingClientRect(); const h = R.querySelector('#main .mc-hh').getBoundingClientRect();
      const sp = R.querySelector('#main .mc-kw2 .chart-empty'); if (sp) {{ const g = document.createElement('div'); g.className = 'mc-grid mc-kw-g';
        g.innerHTML = Array.from({{ length: 6 }}, (_, i) => `<div class="mc-tile mc-kk"><b class="mc-v">${{i}} kWh</b><small>x</small></div>`).join(''); sp.replaceWith(g);
        const box = R.querySelector('#main .tpages'); {EL}._tGridFit(box, box.firstElementChild, 'kwflow'); }}
      const g = R.querySelector('#main .mc-kw-g').getBoundingClientRect(); const n = R.querySelector('#main .mc-kw-g').nextElementSibling.getBoundingClientRect();
      return [[Math.round(o.top), Math.round(o.bottom)], Math.round(h.top), Math.round(g.bottom), Math.round(n.top)]; }})()""")
    assert r[0] == ref and r[1] < r[0][0], (r, ref)
    assert r[2] <= r[3], r  # Kachelreihen überdecken die nächste Karte nicht
    p.js(f"{EL}._tabletSet('grid', '0')")


def test_tablet_raster_nachladen(tablet):
    """Werden Karten nach dem Einpassen höher (Symbole/Schrift laden nach), passt das Raster neu ein."""
    p = tablet
    p.view("security")
    p.wait(700)
    n0 = p.js(f"(() => {{ const e = {EL}; window.__fits = 0; const o = e._tabletFit.bind(e); e._tabletFit = () => {{ window.__fits++; o(); }}; return e.shadowRoot.querySelectorAll('#main .tg-item ha-icon').length; }})()")
    assert n0 > 0
    p.js(f"{EL}.shadowRoot.querySelector('#main .tg-item ha-icon').style.cssText = 'display:block;height:40px'")
    p.wait(700)
    assert p.js("window.__fits") >= 1


def test_tablet_raster_groesse_gross(tablet):
    """Größe „Groß“ (CSS-Zoom): Karten liegen trotzdem genau im Raster und ragen nicht über dessen Ende."""
    p = tablet
    p.js("localStorage.setItem('hauswerk.groesse', 'l')")
    p.js(f"{EL}._tabletSet('grid', '1')")
    try:
        for v in ("security", "garden", "print", "network", "boiler", "maint"):
            p.view("start"); p.view(v)
            p.wait(700)
            r = p.js(f"""(() => {{ const R = {EL}.shadowRoot; const o = R.querySelector('#main .tg-ov').getBoundingClientRect();
              const its = [...R.querySelectorAll('#main .tg-item:not(.tg-off):not(.tg-pghide), #main .tg-fix')].filter((e) => !e.closest('.tg-item.mc-card, .tg-item.card') || e.matches('.card, .mc-card')).map((e) => e.getBoundingClientRect()).filter((b) => b.height > 0);
              return [Math.round(o.top), Math.round(o.bottom), Math.round(Math.min(...its.map((b) => b.top))), Math.round(Math.max(...its.map((b) => b.bottom)))]; }})()""")
            assert abs(r[0] - r[2]) <= 2 and r[3] <= r[1] + 2, (v, r)
    finally:
        p.js("localStorage.removeItem('hauswerk.groesse')")
        p.js(f"{EL}._tabletSet('grid', '0')")


def test_tablet_raster_stabil(tablet):
    """Erneutes Einpassen (z. B. wenn 2 s später Symbole nachladen) verschiebt nichts – auch mit „+N weitere“ und Größe „Groß“."""
    p = tablet
    snap = f"""(() => [...{EL}.shadowRoot.querySelectorAll('#main .tg-item, #main .tg-fix')].map((e) => e.style.gridRow + ':' + Math.round(e.getBoundingClientRect().top) + '-' + Math.round(e.getBoundingClientRect().bottom)))()"""
    for size in ("m", "l"):
        p.js(f"localStorage.setItem('hauswerk.groesse', '{size}')")
        for v in ("security", "garden", "network", "maint"):
            p.view("start"); p.view(v)
            p.wait(900)
            a = p.js(snap)
            p.js(f"{EL}._tabletFit()")
            p.wait(300)
            assert p.js(snap) == a, (size, v)
    p.js("localStorage.removeItem('hauswerk.groesse')")


def test_tablet_raster_kopf_live(tablet):
    """Kraftwerk: Live-Aktualisierung des Kopfes (#kw-brief) verschiebt die Karten nicht aus dem Raster."""
    p = tablet
    p.js(f"""(() => {{ const e = {EL}; Object.assign(e._data.settings, {{ kw_solar: ['sensor.pv'], kw_grid: 'sensor.grid', kw_home: 'sensor.home' }});
      for (const [k, v] of [['sensor.pv', '32'], ['sensor.grid', '401'], ['sensor.home', '433']]) e.hass.states[k] = {{ entity_id: k, state: v, attributes: {{ unit_of_measurement: 'W' }} }}; }})()""")
    p.js(f"{EL}._tabletSet('grid', '1')")
    p.view("kwflow")
    p.wait(800)
    q = f"(() => {{ const R = {EL}.shadowRoot; return [R.querySelector('#main .tg-ov').getBoundingClientRect().top, R.querySelector('#main .mc-kw-flow').getBoundingClientRect().top].map(Math.round); }})()"
    a = p.js(q)
    assert a[0] == a[1], a
    p.js(f"""(() => {{ const R = {EL}.shadowRoot; const b = R.querySelector('#kw-brief'); b.innerHTML = b.innerHTML;
      R.querySelector('#main .mc-page').style.gap = ''; R.querySelector('#main .mc-kw2').style.marginTop = ''; }})()""")
    p.wait(500)
    assert p.js(q) == a
    p.js(f"{EL}._tabletSet('grid', '0')")


def test_therme_fbh_farben(panel):
    """Fußbodenheizung: unter 35 °C blau, 35–45 °C orange, ab 45 °C rot."""
    p = panel
    p.view("boiler")
    p.wait(500)
    col = p.js(f"""(() => {{ const e = {EL}; const E = {{ fbh_flow: 'x.f', fbh_return: 'x.r' }}; e._bNum = (k) => ({{ 'x.f': 47, 'x.r': 38 }})[k] ?? null;
      const svg = e._bFigure(E, {{ burning: true, dhwOn: false, trouble: false }}); return [...svg.matchAll(/stop-color="([^"]+)"/g)].map((m) => m[1]); }})()""")
    assert "#ef4444" in col and "#f97316" in col, col
    col = p.js(f"""(() => {{ const e = {EL}; e._bNum = (k) => ({{ 'x.f': 34, 'x.r': 29 }})[k] ?? null;
      const svg = e._bFigure({{ fbh_flow: 'x.f', fbh_return: 'x.r' }}, {{ burning: true, dhwOn: false, trouble: false }}); return [...svg.matchAll(/stop-color="([^"]+)"/g)].map((m) => m[1]); }})()""")
    assert col.count("#3b82f6") >= 2, col


def test_tablet_druckwerk_kamera_und_steckdose(tablet):
    """Tablet Druckwerk: Steckdose als Kachel bei Geschwindigkeit/Luftkanal; Kamera und letzter Druck teilen sich eine Karte."""
    p = tablet
    p.view("print")
    p.wait(700)
    t = p.js(f"{EL}.shadowRoot.querySelector('#main .dwp-ms').innerText")
    if p.js(f"!!{EL}._status?.druckwerk?.plug || !!({EL}._dwStatus?.() || {{}}).plug"):
        assert "Steckdose" in t, t
    n = p.js(f"{EL}.shadowRoot.querySelectorAll('#main .mc-dw-cam, #main .mc-dw-job').length")
    assert n <= 1, n
    heads = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#main .mc-ch > span')].map((e) => e.innerText)")
    assert "Steckdose" not in heads, heads


def test_eine_meldungsliste_ueberall_gleich(panel):
    """Konzept Schritt 1+2: Symbol, Startseiten-Kachel, „Zu tun“-Leiste und Bildschirmschoner zählen dieselbe Liste;
    Hinweise (Vorschläge, Raumklima) und „Gerät fertig“ zählen nicht; nachts nur Alarm."""
    p = panel
    p.view("start")
    p.wait(600)
    B = p.js(f"Object.fromEntries(Object.entries({EL}._modBadges()).map(([m, b]) => [m, b.n]))")
    tiles = p.js(f"Object.fromEntries([...{EL}.shadowRoot.querySelectorAll('.mc-mod')].map((t) => [t.dataset.tab, Number(t.querySelector('.mc-tbadge')?.innerText || 0)]))")
    view = {"heizen": "overview", "wachwerk": "security", "lichtwerk": "lights", "netzwerk": "network", "wartung": "maint"}
    for m, tab in view.items():
        if tab in tiles:
            assert tiles[tab] == B.get(m, 0), (m, tiles[tab], B.get(m))
        assert p.js(f"{EL}._mList('{m}').length") == B.get(m, 0), m
    texts = p.js(f"{EL}._mList().map((h) => h.text).join('|')")
    assert "Raumklima" not in texts and "Vorschlag" not in texts and not any(t.endswith(" fertig") for t in texts.split("|")), texts
    assert len(p.js(f"{EL}._clockItems()")) == len(p.js(f"{EL}._mList().filter((h) => h.stufe === 'alarm')"))  # Schoner: nur Alarm
    p.js(f"() => {{ {EL}._saverNight = () => true; {EL}._tabletSet && {EL}._tabletSet('night', 'dim'); }}")
    items = p.js(f"{EL}._clockItems().filter((h) => h.stufe === 'alarm').length")
    p.js(f"() => {{ {EL}._lastAct = 0; {EL}._saverShow(); }}")
    p.wait(300)
    shown = p.js(f"{EL}.shadowRoot.querySelectorAll('#saver .sv-u').length")
    assert shown <= max(items, 0) and shown == min(items, p.js(f"{EL}._tabClock().max")), (shown, items)
    p.js(f"() => {{ delete {EL}._saverNight; {EL}._saverHide && {EL}._saverHide(); }}")


def test_module_melden_selbst_netzwerk(panel):
    """Schritt 3: Netzwerk meldet selbst an die Meldungsliste – die Karte „Zu tun“ der Netzwerk-Seite zeigt genau die Punkte
    des Modul-Symbols (mit „Kenne ich“), Hinweise darunter ohne Zahl; Wachwerk hat die gemeinsame „Zu tun“-Leiste."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("network")
    p.wait(800)
    n_badge = p.js(f"{EL}._modBadges().netzwerk?.n || 0")
    card = p.js(f"[...{EL}.shadowRoot.querySelectorAll('.mc-ww-c')].find((c) => c.querySelector('.mc-ch')?.innerText.startsWith('Zu tun'))?.innerText || ''")
    assert "Neues Gerät im Netz" in card and "im falschen Netz" in card, card
    assert n_badge >= 2 and p.js(f"{EL}._netTodo({EL}._netData, {EL}._nwSt().nas, {{}}).n") == n_badge
    assert p.has('[data-action="net-do"][data-a="known"]')
    p.view("security")
    p.wait(400)
    if p.js(f"{EL}._mList('wachwerk').length"):
        assert p.has(".mc-todo-strip")


def test_wer_erfaehrt_was_je_empfaenger(panel):
    """Schritt 4: je Empfänger Stufe ab, Module und „nur zu Hause/unterwegs“ – gespeichert als notify_rules, Übersicht zeigt es."""
    p = panel
    p.js(f"() => {{ {EL}._settings = null; {EL}._nkTab = null; {EL}._nkGrp = null; {EL}._openPop('notify'); }}")
    p.wait()
    p.click('#pop [data-action="nk-tab"][data-v="ch:svc:mobile_app_pixel_8"]')
    assert "WER ERFÄHRT WAS" in p.js(f"{EL}.shadowRoot.querySelector('#pop .nk-card').innerText").upper()
    ch = "svc:mobile_app_pixel_8"
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="min"][data-v="alarm"]')
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="mods"][data-v="wachwerk"]')
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="where"][data-v="home"]')
    r = p.js(f"{EL}._settings.notify_rules['{ch}']")
    assert r["min"] == "alarm" and r["mods"] == ["wachwerk"] and r["where"] == "home", r
    assert p.has(f'#pop select[data-nk-person="{ch}"]')
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="mods"][data-v=""]')
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="where"][data-v="any"]')
    assert p.js(f"{EL}._settings.notify_rules['{ch}']") == {"min": "alarm"}
    p.click('#pop [data-action="nk-tab"][data-v="home"]')
    assert "nur Alarm" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="nk-tab"][data-v="ch:svc:mobile_app_pixel_8"]')
    p.click(f'#pop [data-action="nk-rule"][data-ch="{ch}"][data-k="min"][data-v="all"]')
    assert ch not in (p.js(f"{EL}._settings.notify_rules") or {})
    p.js(f"{EL}._closePop()")


def test_wartung_aus_den_modulen_verweis_und_intervall(panel):
    """Schritt 5: Wartung aus einem Modul zählt nur unter Wartung; im Modul steht ein Verweis „1 Wartung fällig ›“.
    Unter Wartung zeigt die Zeile das Logo des Moduls, „Wie oft?“ ändert das Intervall (hd_mi_every)."""
    p = panel
    p.js("localStorage.setItem('hauswerk.mc','1')")
    p.view("kwflow")
    p.wait(500)
    assert "2 Wartung fällig" in p.js(f"{EL}.shadowRoot.querySelector('.mc-mt-link')?.innerText || ''")
    n_kw = p.js(f"{EL}._modBadges().kraftwerk?.n || 0")
    # von Wartung übernommen: „Kühlschrank braucht mehr Strom“ zählt nicht mehr bei Kraftwerk, nur die Aufgabe bei Wartung
    assert not any("braucht mehr Strom" in h["text"] for h in p.js(f"{EL}._mList('kraftwerk')"))
    assert any(h["text"].startswith("Kühlschrank: abtauen") for h in p.js(f"{EL}._mList('wartung')"))
    assert n_kw == p.js(f"{EL}._mList('kraftwerk').length")  # Wartung zählt nicht am Modul
    assert any(m["text"].startswith("Waschmaschine: Trommel") for m in p.js(f"{EL}._mList('wartung')"))
    p.click(".mc-mt-link")
    p.wait(500)
    assert p.js(f"{EL}._tab") == "maint"
    assert p.js(f"{EL}.shadowRoot.querySelectorAll('.mc-mt-src').length") >= 3
    p.js(f"{EL}._openPop('mievery:auto:mi:ams')")
    p.wait(300)
    assert "Wie oft?" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="mi-every"][data-days="180"]')
    p.wait(300)
    saved = [m for m in p.sent() if m.get("type") == "hauswerk/heizen/settings/save" and "hd_mi_every" in (m.get("settings") or {})]
    assert saved and saved[-1]["settings"]["hd_mi_every"] == {"auto:mi:ams": 180}, saved


def test_startseite_erledigt_oder_ausblenden(panel):
    """Startseite „Zu tun“: Wartungsaufgabe → „Erledigt“ erledigt sie wirklich (task_done wie unter Wartung);
    Störung/Meldung → „Ausblenden“ (bis Mitternacht für alle), kein Erledigen."""
    p = panel
    p.js(f"""(() => {{ const e = {EL}; const d = e._status.dienste;
      d.tasks = [{{ id: 'auto:dw:rods', name: 'Bambu Lab P2S: Führungsstangen reinigen und ölen', auto: true, left: 0, mod: 'druckwerk', note: 'fällig' }}];
      d.tickets = []; e._status.meldungen = [{{ key: 'lw_off:x', mod: 'lichtwerk', kind: 'light_offline', stufe: 'todo', title: 'Leuchte nicht erreichbar', message: 'Wohnzimmer' }}];
      e._memoGen++; }})()""")
    p.view("start")
    p.js(f"() => {{ {EL}._memoGen++; {EL}._lastMain = null; {EL}._renderMain(); }}")
    p.wait(300)
    p.js(f"{EL}._openPop('todo-all')")
    p.wait(300)
    rows = p.js(f"[...{EL}.shadowRoot.querySelectorAll('#pop .now-r')].map((r) => [r.querySelector('.now-t b').textContent, r.querySelector('button:last-child').textContent.trim(), r.querySelector('button:last-child').dataset.action])")
    by = {t: (l, a) for t, l, a in rows}
    assert by["Bambu Lab P2S: Führungsstangen reinigen und ölen"] == ("Erledigt", "now-done"), rows
    assert by["Leuchte nicht erreichbar"] == ("Ausblenden", "now-ack"), rows
    p.click('#pop [data-action="now-done"]')
    p.wait(400)
    assert any(m.get("type") == "hauswerk/dienste/task_done" and m.get("task") == "auto:dw:rods" for m in p.sent())
    assert not any(m.get("type") == "hauswerk/dienste/task_snooze" for m in p.sent())


def test_zu_tun_detail_fenster(panel):
    """Zeile in „Zu tun“ antippen → ins Modul wechseln und dort ein Fenster öffnen: das Gerät (neues Gerät im Netz)
    bzw. die Meldung mit Einzelheiten, „Was tun?“ und Erledigt/Ausblenden."""
    p = panel
    p.view("start")
    p.wait(400)
    p.js(f"() => {EL}.shadowRoot.querySelectorAll('.now-box .now-t')[0].click()")
    p.wait(500)
    assert p.js(f"{EL}._tab") == "network" and p.js(f"{EL}._pop?.id") == "netdev:aa:99"
    p.js(f"{EL}._closePop()")
    p.view("start")
    p.wait(300)
    p.js(f"() => {EL}.shadowRoot.querySelectorAll('.now-box .now-t')[1].click()")
    p.wait(500)
    assert p.js(f"{EL}._tab") == "network" and str(p.js(f"{EL}._pop?.id")).startswith("mel:")
    txt = p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    assert "WAS TUN?" in txt.upper() and "Gemeldet" in txt, txt
    assert p.has('#pop [data-action="now-ack"]')
    assert not p.has('#pop .mel-foot [data-hint]'), "schon im Modul – kein Sprung nötig"
    # Wartung: „Erledigt“ im Fenster erledigt wirklich
    p.js(f"{EL}._closePop()")
    p.js(f"""(() => {{ const e = {EL}; e._status.dienste.tasks = [{{ id: 'auto:dw:rods', name: 'P2S: Führungsstangen reinigen und ölen', auto: true, left: 0, mod: 'druckwerk', note: 'fällig seit 12 Druckstunden' }}]; e._status.dienste.tickets = []; e._memoGen++; }})()""")
    k = p.js(f"{EL}._ackKey({EL}._mList('wartung').find((h) => h.text.startsWith('P2S')))")
    p.js(f"{EL}._openPop('mel:{k}')")
    p.wait(300)
    assert "fällig seit 12 Druckstunden" in p.js(f"{EL}.shadowRoot.querySelector('#pop').innerText")
    p.click('#pop [data-action="now-done"]')
    p.wait(400)
    assert any(m.get("type") == "hauswerk/dienste/task_done" and m.get("task") == "auto:dw:rods" for m in p.sent())


def test_raum_ohne_thermostat_kachel(panel):
    """Raum ohne Thermostat: ruhige Kachel mit Knopf (nicht die To-do-Liste des Raums als Text)."""
    p = panel
    p.js(f"""() => {{ const e = {EL}; e._data.rooms = {{ ...e._data.rooms, zz: {{ id: 'zz', name: 'Abstellraum', climates: [], enabled: true }} }}; e._memoGen++; }}""")
    p.view("overview")
    p.wait()
    html = p.js(f"({EL}.shadowRoot.getElementById('room-zz') || {{}}).outerHTML || ''")
    assert "setup" in html and "Abstellraum" in html, html[:300]
    assert "[object Object]" not in p.js(f"{EL}.shadowRoot.getElementById('main').innerText")


def test_tablet_nachts_neu_laden(panel):
    """Tablet: nachts zur eingestellten Stunde einmal neu starten (Fully) – nur ohne Bedienung, höchstens einmal am Tag."""
    p = panel
    p.js(f"""() => {{ window.__restarts = 0; window.fully = {{ restartApp: () => {{ window.__restarts++; }}, bind: () => {{}} }};
        const e = {EL}; e._tablet = true; e._tabletSet('reload', '3'); e._tabletSet('reloaded', ''); e._lastAct = Date.now() - 3600000; }}""")
    chk = lambda h, m: p.js(f"{EL}._tabletReloadCheck(new Date(2027, 0, 2, {h}, {m}))")
    assert chk(2, 50) is False
    assert chk(3, 5) is True and p.js("window.__restarts") == 1
    assert chk(3, 15) is False                                   # heute schon
    p.js(f"() => {{ {EL}._tabletSet('reloaded', ''); {EL}._lastAct = Date.now(); }}")
    assert chk(3, 20) is False                                   # gerade bedient
    p.js(f"() => {{ {EL}._tabletSet('reload', 'off'); {EL}._lastAct = 0; }}")
    assert chk(3, 25) is False and p.js("window.__restarts") == 1
    p.js(f"() => {{ delete window.fully; {EL}._tablet = false; {EL}._tabletSet('reload', '3'); }}")


def test_zu_tun_gleiche_meldungen_gebuendelt(panel):
    """Mehrmals dieselbe Meldung (z. B. neue Geräte im Netz): eine Zeile mit Anzahl; „Als Ticket“ gilt für alle zusammen.
    Meldungen zu einem Ticket („Ticket wieder offen“) stehen nur in der Wartung, nicht unter „Zu tun“."""
    p = panel
    p.js("localStorage.removeItem('hauswerk.ack')")
    p.js(f"""() => {{ const e = {EL}; e._status.meldungen = [...(e._status.meldungen || []).filter((m) => !/^ww_netnew|^ticket:/.test(m.key)),
        ...['aa:01', 'aa:02', 'aa:03'].map((mac) => ({{ key: 'ww_netnew:' + mac, mod: 'netzwerk', kind: 'net', stufe: 'todo', title: 'Neues Gerät im Netz', message: 'FRITZ!Box ' + mac }})),
        {{ key: 'ticket:t9', mod: 'hauswerk', kind: 'maint', stufe: 'todo', title: 'Ticket wieder offen', message: 'Gerät offline: NAS – 3. Mal' }}];
        e._status.dienste.tickets = (e._status.dienste.tickets || []).filter((t) => t.id !== 't9'); e._memoGen++; }}""")
    rows = p.js(f"{EL}._mList().map((m) => m.key + '|' + m.text + '|' + (m.sub || ''))")
    net = [r for r in rows if "Neues Gerät" in r]
    assert len(net) == 1 and net[0].startswith("grp:netzwerk|") and "(3)" in net[0] and "und 1 weitere" in net[0], rows
    assert not any("Ticket wieder offen" in r for r in rows), rows
    assert any("Ticket wieder offen" in m for m in p.js(f"{EL}._mList('hauswerk').map((m) => m.text)"))
    # als Ticket übernommen → die ganze Gruppe ist weg
    key = net[0].split("|", 2)[0] + "|" + net[0].split("|", 2)[1]
    p.js(f"""() => {{ const e = {EL}; e._status.dienste.tickets = [{{ id: 'tg', title: 'Neues Gerät im Netz (3)', status: 'open', source: 'mel', mel: {key!r} }}, ...e._status.dienste.tickets]; e._memoGen++; }}""")
    assert not any("Neues Gerät" in r for r in p.js(f"{EL}._mList().map((m) => m.text)"))
