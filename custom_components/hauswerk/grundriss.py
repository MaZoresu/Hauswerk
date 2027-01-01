"""Grundriss aus dem Kartenbild des Saugroboters: echte Raumformen statt Rechtecke.

Das Kartenbild (z. B. „Robiboter EG_custom“ der Roborock-Integration) färbt jeden Raum in einer eigenen Farbe und
liefert Kalibrierpunkte (Roboter-Koordinaten ↔ Bildpunkte). Je Raum wird die Farbe in der Mitte seines Rechtecks
bestimmt, dann in einem Raster (CELL mm) gezählt, welche Zellen diese Farbe tragen. Die Umrisse der Zellen werden zu
geschlossenen Linienzügen verbunden – in Roboter-Koordinaten, also passend zu Station und Fahrspur.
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


def loops(cells: set[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Umrisse einer Zellmenge (Spalte, Zeile) als geschlossene Linienzüge in Rasterpunkten, gerade Stücke zusammengefasst."""
    nxt: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def edge(a: tuple[int, int], b: tuple[int, int]) -> None:
        nxt.setdefault(a, []).append(b)

    for (i, j) in cells:
        if (i, j - 1) not in cells:
            edge((i, j), (i + 1, j))
        if (i + 1, j) not in cells:
            edge((i + 1, j), (i + 1, j + 1))
        if (i, j + 1) not in cells:
            edge((i + 1, j + 1), (i, j + 1))
        if (i - 1, j) not in cells:
            edge((i, j + 1), (i, j))
    out = []
    while nxt:
        start = next(iter(nxt))
        path = [start]
        cur = start
        while True:
            ends = nxt.get(cur)
            if not ends:
                break
            n = ends.pop()
            if not ends:
                del nxt[cur]
            cur = n
            if cur == start:
                break
            path.append(cur)
        # gerade Stücke zusammenfassen
        simp = []
        for k, p in enumerate(path):
            a, b = path[k - 1], path[(k + 1) % len(path)]
            if (a[0] == p[0] == b[0]) or (a[1] == p[1] == b[1]):
                continue
            simp.append(p)
        if len(simp) >= 4:
            out.append(simp)
    return out


def shapes(img: Any, cal: list[dict[str, Any]], rooms: dict[str, list[float]]) -> dict[str, list[list[list[int]]]]:
    """Raumformen je Segment: {seg: [[[x, y], …], …]} in Roboter-Koordinaten (mm). img = PIL-Bild."""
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
    out: dict[str, list[list[list[int]]]] = {}
    for seg, (x0, y0, x1, y1) in rooms.items():
        # Raumfarbe: häufigste Farbe im mittleren Teil des Rechtecks
        cnt: Counter = Counter()
        mx, my = (x1 - x0) / 4, (y1 - y0) / 4
        yy = y0 + my
        while yy <= y1 - my:
            xx = x0 + mx
            while xx <= x1 - mx:
                p = at(xx, yy)
                if p is not None:
                    cnt[p[:3]] += 1
                xx += step * 2
            yy += step * 2
        if not cnt:
            continue
        col = cnt.most_common(1)[0][0]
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
        if len(cells) < 4:
            continue
        out[str(seg)] = [[[p[0] * CELL, p[1] * CELL] for p in lp] for lp in loops(cells)]
    return out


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
