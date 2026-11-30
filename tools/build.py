#!/usr/bin/env python3
"""Generate juletre.kicad_pcb. Model A: this script is the source, GUI edits are lost.

    python3 tools/make_lib.py && python3 tools/build.py

Coordinates below are board-relative mm, y down, x = 0 on the tree's axis, y = 0 at
the top of the hanging tab. The board sits at (X0, Y0) on the KiCad sheet.

Circuit: ATtiny414 drives 24 warm-white LEDs by charlieplexing on six lines
(PA1..PA6), one 33 ohm resistor per line, so any LED sees two in series. One LED
is lit at a time; brightness and twinkle are firmware. A button on PB1 wakes it.
Power is one CR2032 in a holder on the back. UPDI pads on the front for flashing.

The six lines run up the tree as a bus of parallel tracks on F.Cu: the garland.
Each LED sits beside the bus. A pad whose line is the bus's nearest track joins it
on F.Cu; any other pad drops through a via, runs under the bus on B.Cu and comes
up on its own track.
"""
import glob
import math
import os
import re
import sys
import uuid

import pcbnew
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "juletre"
PCB = os.path.join(ROOT, NAME + ".kicad_pcb")
KLIB = "/usr/share/kicad/footprints"
PLIB = os.path.join(ROOT, "lib", "juletre.pretty")
NS = uuid.UUID("5b1c7a52-3f0e-4d55-9a33-6a0c2b8e2026")

X0, Y0 = 100.0, 40.0
MM = pcbnew.FromMM


def P(x, y):
    return pcbnew.VECTOR2I(MM(X0 + x), MM(Y0 + y))


def unP(v):
    return (pcbnew.ToMM(v.x) - X0, pcbnew.ToMM(v.y) - Y0)


# ---------------------------------------------------------------- design rules
TRACK = 0.2          # signal width
PITCH = 0.8          # bus track pitch
NTRK = 6
HALF = (NTRK - 1) / 2 * PITCH + TRACK / 2      # 2.1: bus copper half-width
VIA_D, VIA_DRILL = 0.6, 0.3
VIA1_S = 2.75        # |offset| of the escape via beside the bus
LED_S = 4.2          # |offset| of the LED centre from the bus centre line
EDGE = 0.5           # copper to board edge, as drawn
R_TURN = 2.6         # bus turn radius at the centre line (innermost track 0.6)
PWR = 0.4            # VDD/GND width

# ---------------------------------------------------------------- outline
# Right half, clockwise from the apex. Four tiers, then the trunk.
HALF_OUTLINE = [(0, 6), (15, 25), (9, 25), (27, 44), (20, 44), (38, 63), (30, 63),
                (47, 82), (18, 82), (18, 99), (0, 99)]
TAB_C, TAB_R, HOLE_D = (0, 4.0), 4.0, 3.2


def outline_poly():
    right = HALF_OUTLINE
    left = [(-x, y) for x, y in reversed(right[1:-1])]
    poly = Polygon(right + [(0, 99)] + [(-18, 99)] + left[1:])
    poly = unary_union([poly, Point(TAB_C).buffer(TAB_R, 64)])
    r = 1.2
    poly = poly.buffer(r, 16, join_style=1).buffer(-2 * r, 16, join_style=1).buffer(r, 16, join_style=1)
    return poly.simplify(0.005)


# ---------------------------------------------------------------- garland path
# Bus centre line. Tracks offset along the left normal by s_k = (2.5 - k) * PITCH.
# Turn radius per vertex: R_TURN at corners, large on the shallow sag of a row.
PATH = [((-12, 82.2), None),
        ((-12, 79.0), R_TURN),     # up into tier 4, turn left
        ((-40, 79.0), R_TURN),     # bottom run, hairpin up
        ((-34, 72.0), R_TURN),     # row 4 starts, going right
        ((0, 73.5), 25),
        ((34, 72.0), R_TURN),      # hairpin up-left past the tier 3 notch
        ((26, 64.0), R_TURN),
        ((26.5, 55.0), R_TURN),    # row 3, going left
        ((0, 56.5), 25),
        ((-26.5, 55.0), R_TURN),   # hairpin up-right past the tier 2 notch
        ((-17, 45.5), R_TURN),
        ((-15.5, 36.0), R_TURN),   # row 2, going right
        ((0, 37.5), 25),
        ((15.5, 36.0), R_TURN),    # hairpin up-left past the tier 1 notch
        ((6, 26.5), R_TURN),
        ((5.5, 19.0), R_TURN),     # row 1, going left
        ((-4.5, 19.0), None)]

# Line on each track, by index k (k = 0 has the largest offset). MCU pin order.
LINES = ["PA6", "PA5", "PA4", "PA3", "PA2", "PA1"]

# LED x positions per row, and the path segment of each row (index of its first
# vertex in PATH). Rows with a sag have two straight halves; the code picks the
# half whose x range holds the LED.
ROWS = [  # (first vertex, last vertex, x list, preferred side: +1 above, -1 below)
    (3, 5, [-30.5, -25.5, -20.5, -15.5, -10.5, -5.5, 3.0, 8.0, 13.0, 18.0]),
    (7, 9, [21.0, 15.0, 9.0, 3.0, -4.0, -10.0, -16.0]),
    (11, 13, [-11.5, -7.7, -4.0, 3.85, 7.05]),
    (15, 16, [1.5, -3.0]),
]


def unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n)


def lnorm(d):  # left normal in y-down coordinates
    return (d[1], -d[0])


def add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k)


def build_path():
    """Centre line as primitives: ('L', a, b) and ('A', centre, t1, t2, sign, R).

    sign = +1 for a left turn (centre on the left-normal side)."""
    pts = [p for p, _ in PATH]
    prims = []
    cur = pts[0]
    for i in range(1, len(pts) - 1):
        p, r = PATH[i]
        d1 = unit((p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]))
        d2 = unit((pts[i + 1][0] - p[0], pts[i + 1][1] - p[1]))
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        theta = math.acos(max(-1, min(1, d1[0] * d2[0] + d1[1] * d2[1])))
        t = r * math.tan(theta / 2)
        t1 = add(p, d1, -t)
        t2 = add(p, d2, t)
        sign = 1 if cross < 0 else -1
        c = add(t1, lnorm(d1), sign * r)
        prims.append(("L", cur, t1))
        prims.append(("A", c, t1, t2, sign, r))
        cur = t2
    prims.append(("L", cur, pts[-1]))
    for pr in prims:
        if pr[0] == "L":
            assert math.dist(pr[1], pr[2]) > 0.3, f"segment eaten by turns near {pr}"
    return prims


def s_of(k):
    return (NTRK - 1) / 2 * PITCH - k * PITCH


def centreline(prims, step=0.2):
    pts = []
    for pr in prims:
        if pr[0] == "L":
            pts += [pr[1], pr[2]]
        else:
            _, c, t1, t2, sign, r = pr
            a1 = math.atan2(t1[1] - c[1], t1[0] - c[0])
            a2 = math.atan2(t2[1] - c[1], t2[0] - c[0])
            da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
            n = max(4, int(abs(da) * r / step))
            pts += [(c[0] + r * math.cos(a1 + da * j / n), c[1] + r * math.sin(a1 + da * j / n))
                    for j in range(n + 1)]
    return LineString(pts)


# ---------------------------------------------------------------- footprints
FP = {
    "LED": (f"{KLIB}/LED_SMD.pretty", "LED_0603_1608Metric", "3d/LED_0603_1608Metric.step"),
    "R": (f"{KLIB}/Resistor_SMD.pretty", "R_0603_1608Metric", "3d/R_0603_1608Metric.step"),
    "C": (f"{KLIB}/Capacitor_SMD.pretty", "C_0603_1608Metric", "3d/C_0603_1608Metric.step"),
    "U": (f"{KLIB}/Package_SO.pretty", "SOIC-14_3.9x8.7mm_P1.27mm", "3d/SOIC-14_3.9x8.7mm_P1.27mm.step"),
    "Y": (f"{KLIB}/Crystal.pretty", "Crystal_SMD_3215-2Pin_3.2x1.5mm", "3d/Crystal_SMD_3215-2Pin_3.2x1.5mm.step"),
    "SW": (f"{KLIB}/Button_Switch_SMD.pretty", "SW_Push_1P1T_XKB_TS-1187A", "3d/SW_TS-1187A.wrl"),
    "BT": (PLIB, "BatteryHolder_QJ_BS-6_CR2032", "3d/BS-6_CR2032.wrl"),
    "TP": (f"{KLIB}/TestPoint.pretty", "TestPoint_Pad_D1.5mm", None),
    "H": (f"{KLIB}/MountingHole.pretty", "MountingHole_3.2mm_M3", None),
}

# Parts: value, MPN, LCSC (checked 2026-11-30 with pcb-playbook/tools/lcsc.py)
PART = {
    "LED": ("warm white 2500-3000K", "XL-1608WWC-06", "C965810"),
    "R": ("33", "0603WAF330JT5E", "C23140"),
    "C": ("100n", "CC0603KRX7R9BB104", "C14663"),
    "U": ("ATtiny414", "ATTINY414-SSNR", "C189365"),
    "SW": ("TS-1187A-B-A-B", "TS-1187A-B-A-B", "C318884"),
    # Epson FC-135, 7 pF, ESR 70 k max: inside the ATtiny's 80 k at CL 7.5 pF
    # (DS40001912A table 34-16). The 12.5 pF basic part (C32346, 70 k) is not: 40 k max.
    "Y": ("32.768kHz 7pF", "Q13FC13500002", "C48615"),
    "BT": ("CR2032-BS-6-1", "CR2032-BS-6-1", "C70377"),
}


class Board:
    def __init__(self):
        for f in glob.glob(os.path.join(ROOT, "~*.lck")) + glob.glob(os.path.join(ROOT, "*.lck")):
            sys.exit(f"lock file {f}: close KiCad first")
        if os.path.exists(PCB):
            os.remove(PCB)
        self.b = pcbnew.NewBoard(PCB)
        self.nets = {}
        self.fps = {}
        self.tracks = []  # (layer, a, b, net) board-relative, for checks

    def net(self, name):
        if name not in self.nets:
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.nets[name] = ni
        return self.nets[name]

    def fp(self, kind, ref, x, y, rot=0.0, back=False, nets=None, value=None):
        lib, name, model = FP[kind]
        f = pcbnew.FootprintLoad(lib, name)
        assert f is not None, name
        f.SetReference(ref)
        v, mpn, lcsc = PART.get(kind, (name, "", ""))
        f.SetValue(value or v)
        f.SetPath(pcbnew.KIID_PATH("/" + str(uuid.uuid5(NS, ref))))
        if mpn:
            f.SetField("Manufacturer Part Number", mpn)
            f.SetField("LCSC", lcsc)
            for k in ("Manufacturer Part Number", "LCSC"):
                f.GetFieldByName(k).SetVisible(False)
        if model:
            f.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = "${KIPRJMOD}/" + model
            f.Models().push_back(m)
        f.Reference().SetVisible(False)
        self.b.Add(f)
        f.SetOrientationDegrees(rot)
        f.SetPosition(P(x, y))
        if back:
            f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        for pad in f.Pads():
            n = (nets or {}).get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))
        self.fps[ref] = f
        return f

    def pad(self, ref, num):
        for p in self.fps[ref].Pads():
            if p.GetNumber() == num:
                return unP(p.GetPosition())
        raise KeyError((ref, num))

    def track(self, pts, net, layer=pcbnew.F_Cu, w=TRACK):
        for a, b in zip(pts, pts[1:]):
            if math.dist(a, b) < 1e-4:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(P(*a)); t.SetEnd(P(*b)); t.SetWidth(MM(w))
            t.SetLayer(layer); t.SetNet(self.net(net))
            self.b.Add(t)
            self.tracks.append((layer, a, b, net, w))

    def arc(self, a, m, b, net, w=TRACK):
        t = pcbnew.PCB_ARC(self.b)
        t.SetStart(P(*a)); t.SetMid(P(*m)); t.SetEnd(P(*b)); t.SetWidth(MM(w))
        t.SetLayer(pcbnew.F_Cu); t.SetNet(self.net(net))
        self.b.Add(t)

    def via(self, p, net):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(P(*p))
        try:
            v.SetWidth(MM(VIA_D))
        except TypeError:
            v.SetWidth(pcbnew.F_Cu, MM(VIA_D))
        v.SetDrill(MM(VIA_DRILL))
        v.SetNet(self.net(net))
        self.b.Add(v)

    def poly(self, geom, layer):
        """Filled polygons (shapely) on a layer, holes fractured."""
        geoms = geom.geoms if hasattr(geom, "geoms") else [geom]
        for g in geoms:
            if g.is_empty or g.area < 1e-4:
                continue
            ps = pcbnew.SHAPE_POLY_SET()

            def chain(coords):
                lc = pcbnew.SHAPE_LINE_CHAIN()
                for x, y in list(coords)[:-1]:
                    lc.Append(MM(X0 + x), MM(Y0 + y))
                lc.SetClosed(True)
                return lc
            # NewOutline/NewHole + Append(x, y, 0, -1) built wrong holes here
            ps.AddOutline(chain(g.exterior.coords))
            for hole in g.interiors:
                ps.AddHole(chain(hole.coords))
            want = g.area
            got = ps.Area() / 1e12
            assert abs(got - want) < 0.01 * want + 1e-3, f"polygon area {got} != {want}"
            ps.Fracture()
            s = pcbnew.PCB_SHAPE(self.b)
            s.SetShape(pcbnew.SHAPE_T_POLY)
            s.SetPolyShape(ps)
            s.SetFilled(True)
            s.SetWidth(0)
            s.SetLayer(layer)
            self.b.Add(s)


def frange(a, b, step):
    out, v = [], a
    while v < b:
        out.append(v)
        v += step
    return out


class Rng:
    """Small deterministic generator, so a rebuild draws the same lines."""
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF or 1

    def rand(self):
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def randint(self, a, b):
        return a + int(self.rand() * (b - a + 1))


def densify(pts, step):
    out = [pts[0]]
    for a, c in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, c) / step))
        out += [(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


def sketch(pts, rnd, width, wobble):
    """A marker stroke: the polyline nudged sideways by a slow random wobble, its
    width swelling a little along the way, round ends."""
    ph1, ph2 = rnd.rand() * 6.28, rnd.rand() * 6.28
    out = []
    for k, (x, y) in enumerate(pts):
        a = pts[max(k - 1, 0)]
        c = pts[min(k + 1, len(pts) - 1)]
        d = unit((c[0] - a[0], c[1] - a[1])) if a != c else (1.0, 0.0)
        n = lnorm(d)
        o = wobble * (math.sin(k * 0.21 + ph1) + 0.6 * math.sin(k * 0.53 + ph2))
        out.append(add((x, y), n, o))
    parts = []
    for k in range(len(out) - 1):
        w = width * (0.85 + 0.3 * (0.5 + 0.5 * math.sin(k * 0.17 + ph2)))
        parts.append(LineString([out[k], out[k + 1]]).buffer(w / 2, 8, cap_style=1))
    return unary_union(parts)


def chamfer(pts, c=0.5):
    """Replace 90 degree corners of an orthogonal/45 polyline with 45 degree cuts."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, p, b = pts[i - 1], pts[i], pts[i + 1]
        d1 = unit((p[0] - a[0], p[1] - a[1]))
        d2 = unit((b[0] - p[0], b[1] - p[1]))
        dot = d1[0] * d2[0] + d1[1] * d2[1]
        if abs(dot) < 0.05:  # right angle
            cc = min(c, math.dist(a, p) / 2, math.dist(p, b) / 2)
            out += [add(p, d1, -cc), add(p, d2, cc)]
        else:
            out.append(p)
    out.append(pts[-1])
    return out


# ---------------------------------------------------------------- art (back silk)
def art_polys():
    """The drawing as filled polygons, from art/teikning.geojson (tools/trace_art.sh).

    Units are 1200 dpi pixels with y up; returned with y down, still in pixels."""
    import json
    from shapely.geometry import shape
    with open(os.path.join(ROOT, "art", "teikning.geojson")) as fh:
        feats = json.load(fh)["features"]
    art = unary_union([shape(f["geometry"]).buffer(0) for f in feats])
    art = affinity.scale(art, 1, -1, origin=(0, 0))
    return art.simplify(1.0)


def text_poly(board, text, size, font="Caveat", bold=False):
    """Text as shapely polygons, origin at the text centre, readable from the front."""
    t = pcbnew.PCB_TEXT(board.b)
    t.SetText(text)
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetUnresolvedFontName(font)
    t.ResolveFont(None)
    t.SetBold(bold)
    t.SetPosition(P(0, 0))
    ps = pcbnew.SHAPE_POLY_SET()
    t.TransformTextToPolySet(ps, 0, MM(0.005), pcbnew.ERROR_INSIDE)
    polys = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        pts = [unP(o.CPoint(j)) for j in range(o.PointCount())]
        holes = []
        for h in range(ps.HoleCount(i)):
            hh = ps.Hole(i, h)
            holes.append([unP(hh.CPoint(j)) for j in range(hh.PointCount())])
        polys.append(Polygon(pts, holes).buffer(0))
    g = unary_union(polys)
    cx, cy = g.centroid.x, (g.bounds[1] + g.bounds[3]) / 2
    return affinity.translate(g, -(g.bounds[0] + g.bounds[2]) / 2, -cy)


QR_URL = "https://petrepa.com/juletre"   # GitHub Pages of this repo, once it is public
QR_MOD = 0.42                        # module size, mm
QR_QUIET = 2                          # quiet zone, modules (silk)
QR_ECC = "L"     # version 2 (25 x 25) holds the URL only at L; M needs version 3, too big here


def qr_poly(text, mod, quiet):
    """QR code as a silk square with the dark modules cut out, centred on 0,0.

    Matrix from qrencode (apt package qrencode), error correction QR_ECC."""
    import subprocess
    rows = subprocess.run(["qrencode", "-l", QR_ECC, "-m", "0", "-t", "ASCII", text],
                          capture_output=True, text=True, check=True).stdout.splitlines()
    rows = [r[::2] for r in rows if r]
    n = len(rows)
    assert all(len(r) == n for r in rows), "qrencode output is not square"
    dark = [box(c * mod, r * mod, (c + 1) * mod, (r + 1) * mod)
            for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == "#"]
    full = box(-quiet * mod, -quiet * mod, (n + quiet) * mod, (n + quiet) * mod)
    g = full.difference(unary_union(dark))
    half = n * mod / 2
    return affinity.translate(g, -half, -half)


# ---------------------------------------------------------------- build
def main():
    outline = outline_poly()
    minx, miny, maxx, maxy = outline.bounds
    W, H = maxx - minx, maxy - miny
    print(f"board {W:.2f} x {H:.2f} mm")
    assert W <= 100 and H <= 100, "keep inside 100 x 100 for the cheap price class"

    bd = Board()
    b = bd.b

    # outline
    ring = list(outline.exterior.coords)
    for a, c in zip(ring, ring[1:]):
        s = pcbnew.PCB_SHAPE(b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a)); s.SetEnd(P(*c))
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.05))
        b.Add(s)
    bd.fp("H", "H1", *TAB_C)

    # ---------------- bus
    prims = build_path()
    cl = centreline(prims)
    band = cl.buffer(HALF, cap_style=2, join_style=1)
    inside = outline.buffer(-EDGE)
    assert band.within(inside), "garland bus too close to the edge: " + str(band.difference(inside).bounds)

    # ---------------- LEDs
    lines_used = {}
    led_keepouts = []
    leds = []
    pairs = [(a, c) for a in range(NTRK) for c in range(NTRK) if a != c]
    ref = 1
    for (v0, v1, xs) in ROWS:
        segs = [pr for pr in prims if pr[0] == "L"]
        for x in xs:
            seg = None
            for pr in segs:
                a, c = pr[1], pr[2]
                lo, hi = sorted((a[0], c[0]))
                if lo + 1.4 <= x <= hi - 1.4 and abs(a[1] - c[1]) < abs(a[0] - c[0]):
                    ya = a[1] + (c[1] - a[1]) * (x - a[0]) / (c[0] - a[0])
                    # the row whose vertex y is nearest
                    if abs(ya - PATH[v0][0][1]) < 4:
                        seg = (a, c, ya)
                        break
            assert seg, f"no straight row segment at x={x} row {v0}"
            a, c, ya = seg
            d = unit((c[0] - a[0], c[1] - a[1]))
            n = lnorm(d)
            base = (x, ya)
            placed = None
            for side in (1, -1):
                sg = side if n[1] < 0 else -side   # side +1 = above (up on the board)
                centre = add(base, n, sg * LED_S)
                ko = Polygon([add(add(base, d, du), n, sg * ds) for du, ds in
                              ((-1.6, HALF + 0.25), (1.6, HALF + 0.25), (1.6, LED_S + 0.8), (-1.6, LED_S + 0.8))])
                hits = band.intersection(ko).area > 1e-6
                if not hits and ko.within(inside) and not any(ko.intersects(k) for k in led_keepouts):
                    placed = (sg, centre, ko)
                    break
            assert placed, f"no room for LED at x={x}, row {v0}"
            sg, centre, ko = placed
            led_keepouts.append(ko)
            ang = -math.degrees(math.atan2(d[1], d[0]))
            above = (sg * n[1]) < 0
            if not above:
                print(f"  note: D{ref} at x={x} sits below the garland")
            leds.append(dict(ref=f"D{ref}", centre=centre, ang=ang, d=d, n=n, sg=sg, base=base))
            ref += 1
    assert len(leds) == 24, len(leds)

    # charlieplex assignment: fewest vias first
    used = set()
    for L in leds:
        near = 0 if L["sg"] > 0 else NTRK - 1
        best = min((p for p in pairs if p not in used),
                   key=lambda p: ((p[0] != near) + (p[1] != near), abs(p[0] - p[1]), p))
        used.add(best)
        L["anode"], L["cathode"] = best
        L["near"] = near

    # place LEDs, read pads back
    junctions = {k: [] for k in range(NTRK)}  # track k: (point, via?)
    for L in leds:
        an, ca = LINES[L["anode"]], LINES[L["cathode"]]
        f = bd.fp("LED", L["ref"], *L["centre"], rot=L["ang"],
                  nets={"2": "L_" + an, "1": "L_" + ca})
        for num, k in (("2", L["anode"]), ("1", L["cathode"])):
            px, py = bd.pad(L["ref"], num)
            rel = (px - L["base"][0], py - L["base"][1])
            u = rel[0] * L["d"][0] + rel[1] * L["d"][1]
            s = rel[0] * L["n"][0] + rel[1] * L["n"][1]
            assert abs(abs(s) - LED_S) < 0.01, "LED not parallel to bus"
            foot = add(L["base"], L["d"], u)
            net = "L_" + LINES[k]
            sg = 1 if s > 0 else -1
            if k == L["near"]:
                j = add(foot, L["n"], s_of(k))
                bd.track([(px, py), j], net)
                junctions[k].append(j)
            else:
                v1 = add(foot, L["n"], sg * VIA1_S)
                v2 = add(foot, L["n"], s_of(k))
                bd.track([(px, py), v1], net)
                bd.via(v1, net)
                bd.track([v1, v2], net, layer=pcbnew.B_Cu)
                bd.via(v2, net)
                junctions[k].append(v2)

    # bus tracks, split at junctions, each cut back to its last junction
    for k in range(NTRK):
        s = s_of(k)
        net = "L_" + LINES[k]
        pieces = []  # ("L", a, b) or ("A", a, m, b), in path order
        for pr in prims:
            if pr[0] == "L":
                a, c = pr[1], pr[2]
                d = unit((c[0] - a[0], c[1] - a[1]))
                n = lnorm(d)
                A, C = add(a, n, s), add(c, n, s)
                L = math.dist(A, C)
                cuts = []
                for j in junctions[k]:
                    t = (j[0] - A[0]) * d[0] + (j[1] - A[1]) * d[1]
                    off = math.dist(j, add(A, d, t))
                    if off < 1e-3 and 1e-3 < t < L - 1e-3:
                        cuts.append(t)
                pts = [A] + [add(A, d, t) for t in sorted(cuts)] + [C]
                pieces += [("L", p, q) for p, q in zip(pts, pts[1:])]
            else:
                _, c0, t1, t2, sign, r = pr
                rr = r - sign * s
                assert rr >= 0.5, "track turn radius too tight"
                a1 = math.atan2(t1[1] - c0[1], t1[0] - c0[0])
                a2 = math.atan2(t2[1] - c0[1], t2[0] - c0[0])
                da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
                pa = (c0[0] + rr * math.cos(a1), c0[1] + rr * math.sin(a1))
                pm = (c0[0] + rr * math.cos(a1 + da / 2), c0[1] + rr * math.sin(a1 + da / 2))
                pb = (c0[0] + rr * math.cos(a2), c0[1] + rr * math.sin(a2))
                pieces.append(("A", pa, pm, pb))
        jset = junctions[k]
        while pieces and not any(math.dist(pieces[-1][-1], j) < 1e-3 for j in jset):
            pieces.pop()
        assert pieces, f"track {k} has no junction"
        for pc in pieces:
            if pc[0] == "L":
                bd.track([pc[1], pc[2]], net)
            else:
                bd.arc(pc[1], pc[2], pc[3], net)
    # LED table for the firmware, in garland order (D1 bottom left ... D24 top)
    with open(os.path.join(ROOT, "firmware", "leds.h"), "w", newline="\n") as fh:
        fh.write("/* Generated by tools/build.py. Do not edit. Charlieplex map: PORTA bit of\n"
                 " * the anode line and the cathode line of D1..D24, along the garland. */\n")
        fh.write("#define N_LEDS %d\n" % len(leds))
        fh.write("static const uint8_t led_map[N_LEDS][2] = {\n")
        for L in leds:
            a, c = LINES[L["anode"]], LINES[L["cathode"]]
            fh.write("    {%s, %s},  /* %s */\n" % (a[2], c[2], L["ref"]))
        fh.write("};\n")
    used_j = sum(len(v) for v in junctions.values())
    nvias = sum(1 for L in leds for k in (L["anode"], L["cathode"]) if k != L["near"])
    print(f"LEDs {len(leds)}, junctions {used_j}, pads through vias {nvias}")

    # ---------------- trunk: MCU, resistors, button, programming pads
    UX, UY = 0.0, 91.0
    bd.fp("U", "U1", UX, UY, nets={"1": "VDD", "14": "GND", "2": "PA4", "3": "PA5", "4": "PA6",
                                    "11": "PA1", "12": "PA2", "13": "PA3", "10": "UPDI", "8": "BTN",
                                    "6": "TOSC1", "7": "TOSC2"})
    pin = lambda n: bd.pad("U1", n)
    # resistors: pad 1 on the MCU side
    RPOS = {"PA4": (-5.4, 180), "PA5": (-8.4, 180), "PA6": (-5.4, 180),
            "PA3": (5.4, 0), "PA2": (8.4, 0), "PA1": (5.4, 0)}
    RPIN = {"PA4": "2", "PA5": "3", "PA6": "4", "PA3": "13", "PA2": "12", "PA1": "11"}
    for i, (ln, (rx, rot)) in enumerate(sorted(RPOS.items())):
        py = pin(RPIN[ln])[1]
        bd.fp("R", f"R{i + 1}", rx, py, rot=rot, nets={"1": ln, "2": "L_" + ln})
        RPOS[ln] = (f"R{i + 1}", rx, rot)
    # bus start: track k at x = -12 - s_k, y = 82.2
    top = PATH[0][0][1]
    bx = {LINES[k]: PATH[0][0][0] - s_of(k) for k in range(NTRK)}
    # left lines: pin -> R -> left -> up into the bus
    for ln in ("PA4", "PA5", "PA6"):
        r = RPOS[ln][0]
        bd.track([pin(RPIN[ln]), bd.pad(r, "1")], ln)
        p2 = bd.pad(r, "2")
        bd.track(chamfer([p2, (bx[ln], p2[1]), (bx[ln], top)]), "L_" + ln)
    # right lines: pin -> R -> right -> up -> left over the chip -> up into the bus
    RIGHT = {"PA3": (11.0, 84.6), "PA2": (11.8, 83.8), "PA1": (12.6, 83.0)}
    for ln, (xr, yh) in RIGHT.items():
        r = RPOS[ln][0]
        bd.track([pin(RPIN[ln]), bd.pad(r, "1")], ln)
        p2 = bd.pad(r, "2")
        bd.track(chamfer([p2, (xr, p2[1]), (xr, yh), (bx[ln], yh), (bx[ln], top)]), "L_" + ln)

    # 32.768 kHz crystal on TOSC1 (PB3, pin 6) and TOSC2 (PB2, pin 7), right beside
    # the pins. Footprint = Epson's recommended land (FC-135 sheet: 1.0 x 1.8 pads,
    # 2.5 mm apart); nothing routed between the pads. No load capacitors: the pins'
    # own 5.5 pF each (table 34-16) plus stray give about 4 pF against the crystal's
    # 7 pF, so it runs fast by roughly 100 ppm (inferred). Firmware corrects that.
    bd.fp("Y", "Y1", -6.6, 94.2, nets={"1": "TOSC2", "2": "TOSC1"})
    y_r, y_l = bd.pad("Y1", "1"), bd.pad("Y1", "2")
    assert y_r[0] > y_l[0], "crystal pad 1 should face the MCU"
    p6, p7 = pin("6"), pin("7")
    bd.track([p7, (y_r[0], p7[1])], "TOSC2")
    yt = 92.7
    bd.track([p6, (-4.1, p6[1]), (-4.1 - (p6[1] - yt), yt), (y_l[0] + (y_l[1] - 0.65 - yt), yt),
              (y_l[0], y_l[1] - 0.65), y_l], "TOSC1")

    # decoupling across pins 1 and 14
    bd.fp("C", "C1", 0, 85.6, nets={"1": "VDD", "2": "GND"})
    c1, c2 = bd.pad("C1", "1"), bd.pad("C1", "2")
    p1, p14 = pin("1"), pin("14")
    bd.track([c1, (p1[0] + (p1[1] - c1[1]), c1[1]), p1], "VDD", w=0.3)
    bd.track([c2, (p14[0] - (p14[1] - c2[1]), c2[1]), p14], "GND", w=0.3)

    # battery on the back, pad 1 (+) ends up on the left after the flip
    BY = 89.0
    bd.fp("BT", "BT1", 0, BY, back=True, nets={"1": "VDD", "2": "GND"})
    bp, bm = bd.pad("BT1", "1"), bd.pad("BT1", "2")
    assert bp[0] < 0 < bm[0], "battery + should be on the left"
    # polarity marks beside the holder pads, read from the back
    for txt, px in (("+", bp[0] - 2.3), ("-", bm[0] + 2.3)):
        t = pcbnew.PCB_TEXT(b)
        t.SetText(txt)
        t.SetLayer(pcbnew.B_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(1.6), MM(1.6)))
        t.SetTextThickness(MM(0.3))
        t.SetMirrored(True)
        t.SetPosition(P(px, BY))
        b.Add(t)
    vv, vg = (-4.0, 86.6), (4.0, 86.6)
    bd.via(vv, "VDD"); bd.via(vg, "GND")
    bd.track([vv, (p1[0] - 0.59, p1[1] - 0.59 + 0.0), p1], "VDD", w=0.3)
    bd.track([vg, (p14[0] + 0.59, p14[1] - 0.59 + 0.0), p14], "GND", w=0.3)
    bd.track([bp, (bp[0] + 2.4, vv[1]), vv], "VDD", layer=pcbnew.B_Cu, w=PWR)
    bd.track([bm, (bm[0] - 2.4, vg[1]), vg], "GND", layer=pcbnew.B_Cu, w=PWR)

    # button: pads 1 = BTN, pads 2 = GND
    bd.fp("SW", "SW1", 11.0, 96.0, nets={"1": "BTN", "2": "GND"})
    p8 = pin("8")
    sw = sorted([p.GetPosition() for p in bd.fps["SW1"].Pads() if p.GetNumber() == "1"], key=lambda v: v.x)
    s1 = unP(sw[0])
    bd.track([p8, (s1[0] - (p8[1] - s1[1]), p8[1]), s1], "BTN")
    bd.track([unP(sw[0]), unP(sw[1])], "BTN")  # both pads 1, KiCad wants them joined
    sg = sorted([unP(p.GetPosition()) for p in bd.fps["SW1"].Pads() if p.GetNumber() == "2"])
    vg2 = (sg[1][0], 96.0)
    bd.track([sg[1], vg2], "GND", w=0.3)
    bd.track([sg[0], sg[1]], "GND", w=0.3)
    bd.via(vg2, "GND")
    bd.track([vg2, (vg2[0], bm[1])], "GND", layer=pcbnew.B_Cu, w=PWR)

    # programming pads: VDD, UPDI, GND at 2.54 mm
    TPY = 97.4
    bd.fp("TP", "TP1", -2.54, TPY, nets={"1": "VDD"}, value="VDD")
    bd.fp("TP", "TP2", 0.0, TPY, nets={"1": "UPDI"}, value="UPDI")
    bd.fp("TP", "TP3", 2.54, TPY, nets={"1": "GND"}, value="GND")
    p10 = pin("10")
    bd.track([p10, (0.5, p10[1]), (0.0, p10[1] + 0.5), (0.0, TPY)], "UPDI")
    bd.track([(2.54, TPY), (2.54 + (sg[0][1] - TPY), sg[0][1]), sg[0]], "GND", w=0.3)
    vv2 = (-4.6, TPY)
    bd.track([(-2.54, TPY), vv2], "VDD", w=0.3)
    bd.via(vv2, "VDD")
    bd.track([vv2, (bp[0] + 2.9, TPY), (bp[0], TPY - 2.9), bp], "VDD", layer=pcbnew.B_Cu, w=PWR)

    # Day numbers on the front: LED n is lit from day n of December, so each LED
    # carries its number just above it (outside, away from the garland).
    pad_ko = []
    for f in b.GetFootprints():
        for pd in f.Pads():
            bb = pd.GetBoundingBox()
            (x0_, y0_), (x1_, y1_) = unP(bb.GetOrigin()), unP(bb.GetEnd())
            pad_ko.append(box(min(x0_, x1_), min(y0_, y1_), max(x0_, x1_), max(y0_, y1_)).buffer(0.2))
    pad_ko = unary_union(pad_ko)
    labels = []
    for k, L in enumerate(leds):
        g = text_poly(bd, str(k + 1), 2.0)
        c = add(L["base"], L["n"], L["sg"] * (LED_S + 1.9))
        g = affinity.translate(g, c[0], c[1])
        assert g.within(outline.buffer(-0.5)), f"day {k + 1} label off the board"
        assert not g.intersects(pad_ko), f"day {k + 1} label on a pad"
        assert not any(g.buffer(0.3).intersects(o) for o in labels), f"day {k + 1} label overlaps"
        labels.append(g)
    bd.poly(unary_union(labels), pcbnew.F_SilkS)

    # Front decoration, in the hand-drawn marker style of the drawing on the back:
    # a sketched line inside the outline, a sketched star at the top and a few
    # baubles. Kept off pads, LEDs, day numbers and the garland.
    keep = unary_union([pad_ko, unary_union(led_keepouts).buffer(0.2),
                        unary_union(labels).buffer(0.45), Point(TAB_C).buffer(TAB_R + 0.3)])
    deco = []

    # sketched outline: broken strokes 1.4 mm inside the edge, above the trunk
    ring = outline.buffer(-1.4, 16).exterior
    pts = [ring.interpolate(d) for d in frange(0, ring.length, 0.4)]
    pts = [(p.x, p.y) for p in pts]
    rnd = Rng(2026)
    i = 0
    while i < len(pts) - 3:
        n = rnd.randint(18, 60)          # stroke length in 0.4 mm steps
        seg = pts[i:i + n]
        i += n + rnd.randint(2, 4)       # gap
        seg = [q for q in seg if 15.0 < q[1] < 81.0]   # not round the star or the trunk
        if len(seg) > 3:
            deco.append(sketch(seg, rnd, 0.35, 0.08))

    # sketched star, drawn in one stroke that overshoots where it closes
    sc, sy = 1.45, 10.0
    star_pts = [(math.sin(math.radians(144 * k)) * sc, sy - math.cos(math.radians(144 * k)) * sc)
                for k in range(6)]
    star_pts.append(add(star_pts[-1], unit((star_pts[1][0] - star_pts[0][0], star_pts[1][1] - star_pts[0][1])), 0.5))
    star = sketch(densify(star_pts, 0.3), rnd, 0.35, 0.05)
    assert not star.intersects(keep), "star touches something"
    deco.append(star)

    # baubles: a circle, a cap and a hook, in empty spots away from the garland
    avoid = unary_union([keep, band.buffer(0.8), star.buffer(1.0)])
    free = outline.buffer(-4.0).difference(avoid)
    spots = []
    for y in frange(16, 78, 0.5):
        for x in frange(-40, 40, 0.5):
            if free.contains(Point(x, y).buffer(2.3)) and all(math.dist((x, y), o) > 13 for o in spots):
                spots.append((x, y))
    for (x, y) in spots[:9]:
        r = 1.3
        circ = [(x + r * math.cos(t), y + 0.4 + r * math.sin(t)) for t in frange(-1.2, 2 * math.pi - 1.0, 0.25)]
        deco.append(sketch(circ, rnd, 0.3, 0.04))
        deco.append(LineString([(x - 0.45, y - 1.05), (x + 0.45, y - 1.05)]).buffer(0.2, cap_style=1))
        deco.append(LineString([(x, y - 1.25), (x + 0.25, y - 1.75), (x - 0.1, y - 2.05)]).buffer(0.12, cap_style=1))
        deco.append(LineString([(x + 0.55, y + 0.0), (x + 0.75, y + 0.45)]).buffer(0.13, cap_style=1))  # shine
    print(f"front decoration: {len(spots[:9])} baubles")
    d = unary_union(deco).difference(keep)
    assert d.within(outline.buffer(-0.6)), "decoration too close to the edge"
    bd.poly(d, pcbnew.F_SilkS)

    # ---------------- back silkscreen: greeting, drawing, keep-out of the holder
    def place_back(g, cx, cy):
        # mirror so it reads correctly from the back
        g = affinity.scale(g, -1, 1, origin=(0, 0))
        return affinity.translate(g, cx, cy)

    holder_ko = box(-17.0, BY - 11.5, 17.0, 99.5)
    region = outline.buffer(-1.6).difference(holder_ko.buffer(1.0))

    # QR code to the instructions page. Silk is the light part and the modules are
    # holes in it, so it reads dark-on-light: JLC's own codes print white modules on
    # green, which phone cameras fail to read (pcb-playbook docs/release.md).
    qr = qr_poly(QR_URL, QR_MOD, QR_QUIET)
    qs = qr.bounds[2] - qr.bounds[0]
    # no vias under it: a drilled via is a dark dot in the silk and can flip a
    # module. Back copper is fine: the silk covers it.
    under = []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            under.append(Point(unP(t.GetPosition())).buffer(VIA_D / 2 + 0.3))
    under = unary_union(under)
    region_qr = region.difference(under)
    spot = None
    y = 99.0
    while spot is None and y > 40:
        for x in [sgn * v / 4 for v in range(0, 180) for sgn in (1, -1)]:
            sq = box(x - qs / 2, y - qs / 2, x + qs / 2, y + qs / 2)
            if sq.within(region_qr):
                spot = (x, y)
                break
        y -= 0.25
    assert spot, "no room for the QR code"
    qrg = place_back(qr, *spot)
    print(f"QR {QR_URL}: {qs:.1f} mm square at {spot}")
    region = region.difference(box(*qrg.bounds).buffer(1.2))

    hello = text_poly(bd, "God jul", 7.0)
    frm = text_poly(bd, "frå Amanda og Peter", 4.2)
    year = text_poly(bd, "2026", 3.4)
    art = art_polys()
    ax0, ay0, ax1, ay1 = art.bounds
    art = affinity.translate(art, -(ax0 + ax1) / 2, -(ay0 + ay1) / 2)
    # Top down: year, "God jul", the drawing as large as fits, the names.
    def first_fit(g, y_from, step=0.25):
        h = g.bounds[3] - g.bounds[1]
        y = y_from
        while y < 90:
            p = place_back(g, 0, y + h / 2)
            if p.within(region):
                return p, y + h
            y += step
        sys.exit("silk text does not fit")

    yr, y = first_fit(year, 10.0)
    hel, y = first_fit(hello, y + 1.2)
    y_hel = y

    def fit_art(top_y, names_below):
        best = None
        fh = frm.bounds[3] - frm.bounds[1]
        for sc in [x / 100000 for x in range(400, 2000, 10)]:  # 1200 dpi pixels to mm
            g = affinity.scale(art, sc, sc, origin=(0, 0))
            h = g.bounds[3] - g.bounds[1]
            g = place_back(g, 0, top_y + h / 2)
            ok = g.buffer(0.3).within(region)
            f = None
            if names_below:
                f = place_back(frm, 0, top_y + h + 1.5 + fh / 2)
                ok = ok and f.within(region)
            if ok:
                best = (sc, g, f)
        return best

    # names under the drawing, or between "God jul" and the drawing: take the
    # layout that gives the larger drawing
    a = fit_art(y_hel + 1.5, True)
    frm_top, y2 = first_fit(frm, y_hel + 1.0)
    b2 = fit_art(y2 + 1.5, False)
    if b2 and (not a or b2[0] > a[0]):
        sc, artg, _ = b2
        frmg = frm_top
    else:
        assert a, "drawing does not fit"
        sc, artg, frmg = a
    print(f"drawing scale {sc*1200/25.4:.3f} of the original ({(artg.bounds[2]-artg.bounds[0]):.1f} x "
          f"{(artg.bounds[3]-artg.bounds[1]):.1f} mm)")
    bd.poly(unary_union([artg, frmg, hel, yr]), pcbnew.B_SilkS)
    bd.poly(qrg, pcbnew.B_SilkS)
    # JLC order number goes under the battery holder
    t = pcbnew.PCB_TEXT(b)
    t.SetText("JLCJLCJLCJLC")
    t.SetLayer(pcbnew.B_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(1.0), MM(1.0)))
    t.SetTextThickness(MM(0.15))
    t.SetMirrored(True)
    t.SetPosition(P(0, BY + 4.5))
    b.Add(t)
    # revision, front, in the trunk
    t = pcbnew.PCB_TEXT(b)
    t.SetText("${REV_ETCH}")
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
    t.SetTextThickness(MM(0.15))
    t.SetPosition(P(-11.0, 97.6))
    b.Add(t)

    # ---------------- design rules
    ds = b.GetDesignSettings()
    ds.m_MinClearance = MM(0.2)
    ds.m_TrackMinWidth = MM(0.15)
    ds.m_ViasMinSize = MM(0.5)
    ds.m_MinThroughDrill = MM(0.3)
    ds.m_CopperEdgeClearance = MM(0.3)
    ds.m_HoleClearance = MM(0.25)
    ds.m_HoleToHoleMin = MM(0.25)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(MM(0.2)); nc.SetTrackWidth(MM(TRACK))
    nc.SetViaDiameter(MM(VIA_D)); nc.SetViaDrill(MM(VIA_DRILL))

    b.Save(PCB)
    # project text variable for the revision mark
    import json
    pro = os.path.join(ROOT, NAME + ".kicad_pro")
    with open(pro) as fh:
        j = json.load(fh)
    j.setdefault("text_variables", {})["REV_ETCH"] = os.environ.get("REV_ETCH", "DEV")
    with open(pro, "w", newline="\n") as fh:
        json.dump(j, fh, indent=2)
        fh.write("\n")
    print("wrote", PCB)


if __name__ == "__main__":
    main()
