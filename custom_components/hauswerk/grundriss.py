"""Grundriss aus dem Kartenbild des Saugroboters: je Raum das Rechteck, das die echte Raumform am besten trifft.

Das Kartenbild (z. B. „Robiboter EG_custom“ der Roborock-Integration) färbt jeden Raum in einer eigenen Farbe und
liefert Kalibrierpunkte (Roboter-Koordinaten ↔ Bildpunkte). Je Raum wird die Farbe in der Mitte seines Rechtecks
bestimmt, dann in einem Raster (CELL mm) gezählt, welche Zellen diese Farbe tragen. Daraus das Rechteck mit der
meisten eigenen und der wenigsten fremden Fläche – die Angaben des Roboters (Umriss aller Teile) sind oft zu groß.
Reine Logik ohne Home Assistant; das Bild kommt als PIL-Bild herein.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

CELL = 100          # Rastergröße in mm
MIN_SHARE = 0.35    # so viel der Zelle muss die Raumfarbe tragen
TOL = 18            # Farbtoleranz je Kanal


def affine(cal: list[dict[str, Any]]) -> tuple[float, float, float, float, float, float] | None:
    """Aus drei Kalibrierpunkten: px = a·x + b·y + c, py = d·x + e·y + f."""
    try:
        pts = [(float(p["vacuum"]["x"]), float(p["vacuum"]["y"]), float(p["map"]["x"]), float(p["map"]["y"])) for p in cal[:3]]
    except (KeyError, TypeError, ValueError, IndexError):
        return None
    if len(pts) < 3:
        return None
    (x1, y1, u1, v1), (x2, y2, u2, v2), (x3, y3, u3, v3) = pts
    det = (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)
    if abs(det) < 1e-9:
        return None

    def solve(w1: float, w2: float, w3: float) -> tuple[float, float, float]:
        a = ((w2 - w1) * (y3 - y1) - (w3 - w1) * (y2 - y1)) / det
        b = ((x2 - x1) * (w3 - w1) - (x3 - x1) * (w2 - w1)) / det
        return a, b, w1 - a * x1 - b * y1

    a, b, c = solve(u1, u2, u3)
    d, e, f = solve(v1, v2, v3)
    return a, b, c, d, e, f


def _near(p: tuple, q: tuple) -> bool:
    return abs(p[0] - q[0]) <= TOL and abs(p[1] - q[1]) <= TOL and abs(p[2] - q[2]) <= TOL


def shapes(img: Any, cal: list[dict[str, Any]], rooms: dict[str, list[float]]) -> dict[str, list[int]]:
    """Je Segment das Rechteck [x0, y0, x1, y1] (mm, Roboter-Koordinaten), das die Raumform im Kartenbild am besten trifft."""
    tr = affine(cal)
    if tr is None:
        return {}
    a, b, c, d, e, f = tr
    im = img.convert("RGBA")
    W, H = im.size
    px = im.load()

    def at(x: float, y: float) -> tuple | None:
        u, v = int(a * x + b * y + c), int(d * x + e * y + f)
        if 0 <= u < W and 0 <= v < H:
            p = px[u, v]
            return p if p[3] >= 128 else None
        return None

    step = max(1.0, 1 / max(1e-6, (a * a + d * d) ** 0.5))  # etwa ein Bildpunkt in mm
    out: dict[str, list[int]] = {}
    fine: dict[str, set[tuple[int, int]]] = {}
    # Raumfarben: Anteile je Farbe im Rechteck des Roboters; die Rechtecke überlappen, daher nacheinander vergeben –
    # zuerst die eindeutigsten Paare (Raum, Farbe), jede Farbe nur einmal
    hist: dict[str, Counter] = {}
    for seg, (x0, y0, x1, y1) in rooms.items():
        cnt: Counter = Counter()
        yy = y0
        while yy <= y1:
            xx = x0
            while xx <= x1:
                p = at(xx, yy)
                if p is not None and max(p[:3]) - min(p[:3]) > 12:  # Grau/Weiß/Schwarz = Wände, Hintergrund, Fahrspur
                    cnt[p[:3]] += 1
                xx += step * 2
            yy += step * 2
        if cnt:
            hist[seg] = cnt
    pairs = sorted(((n / sum(cnt.values()), seg, col) for seg, cnt in hist.items() for col, n in cnt.most_common(4)), reverse=True)
    color: dict[str, tuple] = {}
    used: list[tuple] = []
    for share, seg, col in pairs:
        if seg in color or share < 0.05 or any(_near(col, u) for u in used):
            continue
        color[seg] = col
        used.append(col)
    for seg, (x0, y0, x1, y1) in rooms.items():
        if seg not in color:
            continue
        col = color[seg]
        # Zellen mit dieser Farbe – im Rechteck plus Rand (Räume sind selten rechteckig)
        pad = 4 * CELL
        i0, i1 = int((x0 - pad) // CELL), int((x1 + pad) // CELL)
        j0, j1 = int((y0 - pad) // CELL), int((y1 + pad) // CELL)
        cells: set[tuple[int, int]] = set()
        n = max(2, min(5, int(CELL / step)))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                hit = tot = 0
                for s in range(n):
                    for t in range(n):
                        p = at(i * CELL + (s + 0.5) * CELL / n, j * CELL + (t + 0.5) * CELL / n)
                        tot += 1
                        if p is not None and _near(p, col):
                            hit += 1
                if tot and hit / tot >= MIN_SHARE:
                    cells.add((i, j))
        # nur das größte zusammenhängende Stück (andere Räume derselben Farbe weiter weg zählen nicht)
        cells = _largest(cells)
        if len(cells) >= 4:
            fine[str(seg)] = cells
    # je Raum das Rechteck, das die Form am besten trifft (Fläche des Raums darin minus fremde Fläche)
    taken = {c: seg for seg, cells in fine.items() for c in cells}
    for seg, cells in fine.items():
        r = best_rect(cells, taken, seg)
        if r:
            out[seg] = [r[0] * CELL, r[1] * CELL, (r[2] + 1) * CELL, (r[3] + 1) * CELL]
    return out


def best_rect(cells: set[tuple[int, int]], taken: dict[tuple[int, int], str], seg: str) -> tuple[int, int, int, int] | None:
    """Rechteck (i0, j0, i1, j1) mit der größten Summe: +1 je Zelle des Raums, −1 je Zelle eines anderen Raums,
    −0,4 je leerer Zelle – so bleibt der Hauptteil, Zipfel und Flure fallen weg (2D-Kadane)."""
    if not cells:
        return None
    i0, i1 = min(c[0] for c in cells), max(c[0] for c in cells)
    j0, j1 = min(c[1] for c in cells), max(c[1] for c in cells)
    W, H = i1 - i0 + 1, j1 - j0 + 1
    w = [[(1.0 if (i0 + x, j0 + y) in cells else -1.0 if taken.get((i0 + x, j0 + y), seg) != seg else -0.4) for x in range(W)] for y in range(H)]
    best, res = float("-inf"), None
    for top in range(H):
        col = [0.0] * W
        for bot in range(top, H):
            row = w[bot]
            for x in range(W):
                col[x] += row[x]
            cur, start = 0.0, 0
            for x in range(W):
                if cur <= 0:
                    cur, start = col[x], x
                else:
                    cur += col[x]
                if cur > best:
                    best, res = cur, (i0 + start, j0 + top, i0 + x, j0 + bot)
    return res


def _largest(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
    left, best = set(cells), set()
    while left:
        start = left.pop()
        comp, todo = {start}, [start]
        while todo:
            i, j = todo.pop()
            for q in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if q in left:
                    left.discard(q)
                    comp.add(q)
                    todo.append(q)
        if len(comp) > len(best):
            best = comp
    return best
