"""Vorschau mit echten Daten: jede Seite mit einem Schnappschuss aus Home Assistant öffnen (Handy, Tablet, Computer).

Läuft nur, wenn ein Schnappschuss unter dev/snap/*.json liegt (Antwort der Aktion „hauswerk.vorschau_daten“);
der Ordner kommt nicht ins Repository. Geprüft: keine Fehler in der Konsole, keine „undefined/NaN“-Texte,
nichts ragt rechts über den Bildschirm.
"""
from pathlib import Path

import pytest

SNAPS = sorted(Path(__file__).resolve().parent.parent.joinpath("dev", "snap").glob("*.json"))
if not SNAPS:
    pytest.skip("kein Schnappschuss unter dev/snap/", allow_module_level=True)
pytest.importorskip("playwright")

from test_panel_ui import EL, Panel, browser, server  # noqa: E402,F401

CHECK = """(() => {
  const root = %s.shadowRoot, out = [], main = root.getElementById('main');
  const txt = main ? main.innerText : '';
  for (const bad of ['undefined', 'NaN', '[object Object]', 'Infinity']) {
    const i = txt.indexOf(bad); if (i >= 0) out.push('Text „' + bad + '“: ' + txt.slice(Math.max(0, i - 40), i + 20).replace(/\\n/g, ' '));
  }
  const vw = document.documentElement.clientWidth, seen = new Set();
  for (const el of root.querySelectorAll('#main *')) {
    const r = el.getBoundingClientRect();
    if (!r.width || r.right <= vw + 2) continue;
    let p = el.parentElement, clipped = false;
    while (p && p !== main) { if (['auto', 'scroll', 'hidden', 'clip'].includes(getComputedStyle(p).overflowX)) { clipped = true; break; } p = p.parentElement; }
    const k = el.tagName + '.' + (typeof el.className === 'string' ? el.className : '');
    if (!clipped && !seen.has(k)) { seen.add(k); out.push('ragt heraus: ' + k.slice(0, 60) + ' bis ' + Math.round(r.right) + ' px'); }
  }
  return out.slice(0, 10);
})()""" % EL


@pytest.mark.parametrize("snap", SNAPS, ids=[s.stem for s in SNAPS])
def test_alle_seiten_mit_echten_daten(browser, server, snap):  # noqa: F811
    problems = []
    for name, vp, q in (("Handy", (390, 844), ""), ("Tablet", (1280, 800), "&tablet"), ("Computer", (1440, 900), "")):
        page = browser.new_page(viewport={"width": vp[0], "height": vp[1]})
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.goto(f"{server}/dev/vorschau.html?snap=snap/{snap.name}{q}")
        page.wait_for_function(f"{EL} && {EL}._data")
        assert page.evaluate("!!window.hwSnap"), "Schnappschuss nicht geladen"
        p = Panel(page)
        room = p.js(f"Object.keys({EL}._data.rooms)[0] || ''")
        for v in p.js("Object.keys(SLUGS)"):
            if v == "room":
                if not room:
                    continue
                p.js(f"{EL}._roomId = '{room}'")
            n0 = len(errs)
            p.view(v)
            p.wait(300)
            found = p.js(CHECK) + [f"Fehler: {e}" for e in errs[n0:]]
            problems += [f"{name} · {v}: {f}" for f in found]
        page.close()
    assert not problems, "\n".join(problems)
