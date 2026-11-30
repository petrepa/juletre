#!/usr/bin/env python3
"""SVG pictures for the instructions page (site/), drawn from the board itself.

    python3 tools/site_assets.py

site/img/teikning.svg   the drawing from the back, white, from art/teikning.geojson
site/img/tre.svg        the tree: sketched outline, the garland, each LED as a warm
                        dot with its day number, the button and the star, so the page
                        always matches the board
"""
import json
import math
import os

import pcbnew
from shapely import affinity
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import polygonize, unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "site", "img")
os.makedirs(OUT, exist_ok=True)


def path_d(geom, nd=2):
    geoms = geom.geoms if hasattr(geom, "geoms") else [geom]
    parts = []
    for g in geoms:
        for ring in [g.exterior] + list(g.interiors):
            c = list(ring.coords)
            parts.append("M" + " L".join(f"{x:.{nd}f} {y:.{nd}f}" for x, y in c) + "Z")
    return "".join(parts)


# ---- the drawing
with open(os.path.join(ROOT, "art", "teikning.geojson")) as fh:
    feats = json.load(fh)["features"]
art = unary_union([shape(f["geometry"]).buffer(0) for f in feats])
art = affinity.scale(art, 1, -1, origin=(0, 0)).simplify(2.0)
x0, y0, x1, y1 = art.bounds
art = affinity.translate(art, -x0, -y0)
art = affinity.scale(art, 0.1, 0.1, origin=(0, 0))
w, h = (x1 - x0) * 0.1, (y1 - y0) * 0.1
with open(os.path.join(OUT, "teikning.svg"), "w", newline="\n") as fh:
    fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}" role="img" '
             f'aria-label="Teikning av Peter og Amanda">'
             f'<path fill="#f4efe2" fill-rule="evenodd" d="{path_d(art, 1)}"/></svg>\n')

# ---- the tree, from the board
b = pcbnew.LoadBoard(os.path.join(ROOT, "juletre.kicad_pcb"))
segs = []
for d in b.GetDrawings():
    if d.GetLayer() == pcbnew.Edge_Cuts:
        a, c = d.GetStart(), d.GetEnd()
        segs.append(LineString([(pcbnew.ToMM(a.x), pcbnew.ToMM(a.y)), (pcbnew.ToMM(c.x), pcbnew.ToMM(c.y))]))
outline = max(polygonize(unary_union(segs)), key=lambda p: p.area)
bx0, by0, bx1, by1 = outline.bounds
M = 2.0
T = lambda x, y: ((x - bx0 + M), (y - by0 + M))
W, H = bx1 - bx0 + 2 * M, by1 - by0 + 2 * M

# garland: the bus centre line, from the same path definition as the board
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402
cl = build.centreline(build.build_path())
garland = [((build.X0 + a[0], build.Y0 + a[1]), (build.X0 + c[0], build.Y0 + c[1]))
           for a, c in zip(cl.coords, list(cl.coords)[1:])]

leds, extra = [], {}
for f in b.GetFootprints():
    r = f.GetReference()
    p = f.GetPosition()
    xy = (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))
    if r.startswith("D"):
        leds.append((int(r[1:]), xy))
    elif r in ("SW1", "U1"):
        extra[r] = xy
leds.sort()

svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {H:.1f}" role="img" '
       f'aria-label="Treet med lys nummerert 1 til 24">',
       '<defs><radialGradient id="g"><stop offset="0" stop-color="#ffe2a8"/>'
       '<stop offset=".35" stop-color="#ffb347" stop-opacity=".9"/>'
       '<stop offset="1" stop-color="#ff9a2e" stop-opacity="0"/></radialGradient></defs>']
oc = " L".join(f"{T(x, y)[0]:.2f} {T(x, y)[1]:.2f}" for x, y in outline.exterior.coords)
svg.append(f'<path d="M{oc}Z" fill="#1d4a33" stroke="#f4efe2" stroke-width=".55" '
           f'stroke-linejoin="round" stroke-linecap="round"/>')
gl = "".join(f'M{T(*a)[0]:.2f} {T(*a)[1]:.2f}L{T(*c)[0]:.2f} {T(*c)[1]:.2f}' for a, c in garland)
svg.append(f'<path d="{gl}" fill="none" stroke="#c9b27a" stroke-opacity=".55" stroke-width="2.2" '
           f'stroke-linecap="round"/>')
for n, (x, y) in leds:
    X, Y = T(x, y)
    svg.append(f'<circle class="led" data-day="{n}" cx="{X:.2f}" cy="{Y:.2f}" r="3.2" fill="url(#g)"/>')
    svg.append(f'<circle cx="{X:.2f}" cy="{Y:.2f}" r=".7" fill="#fff6e0"/>')
    svg.append(f'<text x="{X:.2f}" y="{Y - 2.4:.2f}" text-anchor="middle" font-family="Caveat, cursive" '
               f'font-size="3.6" fill="#f4efe2">{n}</text>')
if "SW1" in extra:
    X, Y = T(*extra["SW1"])
    svg.append(f'<rect x="{X - 2.6:.2f}" y="{Y - 2.6:.2f}" width="5.2" height="5.2" rx=".8" fill="none" '
               f'stroke="#ffb347" stroke-width=".5"/><circle cx="{X:.2f}" cy="{Y:.2f}" r="1" fill="#ffb347"/>')
    svg.append(f'<text x="{X + 4:.2f}" y="{Y + 1.2:.2f}" font-family="Caveat, cursive" font-size="4.2" '
               f'fill="#ffb347">knappen</text>')
# the hanging hole and the star under it
cx = build.X0
X, Y = T(cx + build.TAB_C[0], build.Y0 + build.TAB_C[1])
svg.append(f'<circle cx="{X:.2f}" cy="{Y:.2f}" r="{build.HOLE_D / 2:.2f}" fill="#0f2a1d" stroke="#f4efe2" stroke-width=".4"/>')
X, Y = T(cx, build.Y0 + 9.6)
star = " L".join(f"{X + math.sin(math.radians(144 * k)) * 1.3:.2f} {Y - math.cos(math.radians(144 * k)) * 1.3:.2f}"
                 for k in range(6))
svg.append(f'<path d="M{star}" fill="none" stroke="#f4efe2" stroke-width=".45" stroke-linejoin="round"/>')
svg.append("</svg>\n")
with open(os.path.join(OUT, "tre.svg"), "w", newline="\n") as fh:
    fh.write("\n".join(svg))
print("wrote", OUT, f"({len(leds)} LEDs)")
