#!/usr/bin/env python3
"""Generate juletre.kicad_pcb. Model A: this script is the source, GUI edits are lost.

    python3 tools/make_lib.py && python3 tools/build.py

Coordinates below are board-relative mm, y down, x = 0 on the tree's axis, y = 0 at
the top of the hanging tab. The board sits at (X0, Y0) on the KiCad sheet.

Circuit: ATtiny414 drives 24 warm-white LEDs by charlieplexing on six lines
(PA1..PA6), one 33 ohm resistor per line, so any LED sees two in series. One LED
is lit at a time; brightness and twinkle are firmware. A button on PB1 wakes it.
Power is one CR2032 in a holder on the back. UPDI pads on the front for flashing.

The LEDs are placed first, at random but evenly spread (best-candidate sampling,
fixed seed), LED 24 alone at the top; their day numbers are shuffled. Then
tools/router.py routes the six lines, on the back where it can, with short hops on
the front where two nets must cross.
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
VIA_D, VIA_DRILL = 0.6, 0.3
PWR = 0.4            # VDD/GND width
NTRK = 6
LINES = ["PA6", "PA5", "PA4", "PA3", "PA2", "PA1"]   # the six charlieplex lines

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


# ---------------------------------------------------------------- LED placement
SEED = 24            # change to get another random layout
LED_TOP = (0.0, 16.0)        # LED 24, alone under the star
LED_ZONE_Y = (27.0, 77.5)    # the others: from tier 2 down to above the trunk


def unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n)


def lnorm(d):  # left normal in y-down coordinates
    return (d[1], -d[0])


def add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k)


def place_leds(outline):
    """23 LEDs by best-candidate sampling (each new one is the farthest of 40 random
    candidates from those already placed), then numbers 1..23 shuffled over them.
    The LED body and its number above it must sit 1.2 mm inside the edge."""
    rnd = Rng(SEED)
    inner = outline.buffer(-1.2)
    x0, _, x1, _ = outline.bounds
    y0, y1 = LED_ZONE_Y

    def fits(c):
        body = box(c[0] - 1.6, c[1] - 3.2, c[0] + 1.6, c[1] + 0.9)  # LED and number
        return body.within(inner)

    pts = []
    while len(pts) < 23:
        best, bd_ = None, -1
        for _ in range(40):
            c = (round(x0 + rnd.rand() * (x1 - x0), 2), round(y0 + rnd.rand() * (y1 - y0), 2))
            if not fits(c):
                continue
            d = min([math.dist(c, p) for p in pts] + [math.dist(c, LED_TOP) * 1.0, 1e9])
            if d > bd_:
                best, bd_ = c, d
        if best:
            pts.append(best)
    assert fits(LED_TOP), "LED 24 does not fit at the top"
    days = list(range(1, 24))
    for k in range(len(days) - 1, 0, -1):     # Fisher-Yates
        j = int(rnd.rand() * (k + 1))
        days[k], days[j] = days[j], days[k]
    leds = [dict(ref=f"D{d}", day=d, centre=p) for d, p in zip(days, pts)]
    leds.append(dict(ref="D24", day=24, centre=LED_TOP))
    leds.sort(key=lambda L: L["day"])
    gap = min(math.dist(a["centre"], b["centre"]) for a in leds for b in leds if a is not b)
    print(f"LEDs placed, closest pair {gap:.1f} mm apart")
    return leds


def assign_lines(leds):
    """Give each LED an (anode, cathode) line pair, each pair used once. Lines get a
    home area (k-means over the LEDs), and an LED takes the free pair whose homes are
    nearest it, so each net stays in its part of the tree."""
    pts = [L["centre"] for L in leds]
    homes = [pts[int(k * (len(pts) - 1) / (NTRK - 1))] for k in range(NTRK)]
    for _ in range(30):
        groups = [[] for _ in homes]
        for p in pts:
            groups[min(range(NTRK), key=lambda k: math.dist(p, homes[k]))].append(p)
        homes = [(sum(q[0] for q in g) / len(g), sum(q[1] for q in g) / len(g)) if g else h
                 for g, h in zip(groups, homes)]
    pairs = [(a, c) for a in range(NTRK) for c in range(NTRK) if a != c]
    cand = sorted(((math.dist(L["centre"], homes[a]) + math.dist(L["centre"], homes[c]), i, (a, c))
                   for i, L in enumerate(leds) for (a, c) in pairs))
    done, used = set(), set()
    for cost, i, pr in cand:
        if i in done or pr in used:
            continue
        leds[i]["anode"], leds[i]["cathode"] = pr
        done.add(i)
        used.add(pr)
    assert len(done) == len(leds)


FRAME_GAP = 0.5      # QR quiet zone edge to its sketched frame


def do_route(bd, leds, outline, via_free, extra=None):
    """Route the six LED lines with tools/router.py and add the copper to the board."""
    import router
    b = bd.b
    x0, y0, x1, y1 = outline.bounds
    g = router.Grid(x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    # outside the board, the hanging hole
    inside = outline.buffer(-router.EDGE_R)
    from shapely.prepared import prep
    pin_ = prep(inside)
    for c in range(g.nx * g.ny):
        if not pin_.contains(Point(*g.xy(c))):
            g.allow[0][c] = g.allow[1][c] = -1
    hole = Point(TAB_C).buffer(HOLE_D / 2 + 0.25 + 0.46)
    for c in g.cells_near(hole, 0.01):
        g.allow[0][c] = g.allow[1][c] = -1
    # fixed copper: pads and the tracks already drawn
    smd = []
    for f in b.GetFootprints():
        for pd in f.Pads():
            bb = pd.GetBoundingBox()
            (ax, ay), (cx_, cy_) = unP(bb.GetOrigin()), unP(bb.GetEnd())
            shp = box(min(ax, cx_), min(ay, cy_), max(ax, cx_), max(ay, cy_))
            net = pd.GetNetname() or "~"
            for layer, lid in ((0, pcbnew.F_Cu), (1, pcbnew.B_Cu)):
                if pd.IsOnLayer(lid):
                    cells = g.cells_near(shp, router.FIXED_R)
                    if net == "~":
                        g.block(layer, cells)
                    else:
                        g.reserve(layer, cells, net)
            if pd.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                smd.append(shp)
    for t in b.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            shp = Point(unP(t.GetPosition())).buffer(VIA_D / 2)
            for layer in (0, 1):
                g.reserve(layer, g.cells_near(shp, router.FIXED_R), net)
        else:
            shp = LineString([unP(t.GetStart()), unP(t.GetEnd())]).buffer(pcbnew.ToMM(t.GetWidth()) / 2)
            layer = 0 if t.GetLayer() == pcbnew.F_Cu else 1
            g.reserve(layer, g.cells_near(shp, router.FIXED_R), net)
    for c in g.cells_near(unary_union(smd), router.VIA_PAD_R):
        g.novia[c] = True
    for c in g.cells_near(unary_union(via_free), 0.6):
        g.novia[c] = True

    # terminals: the grid cell inside each pad nearest its centre
    def term(ref, num):
        px, py = bd.pad(ref, num)
        best = min((c for c in g.cells_near(Point(px, py), 0.45)), key=lambda c: math.dist(g.xy(c), (px, py)))
        return best, (px, py)

    nets, stubs = {}, []
    for ln in LINES:
        net = "L_" + ln
        r = [f for f in b.GetFootprints() if f.GetReference().startswith("R")
             and any(p.GetNetname() == net for p in f.Pads())][0].GetReference()
        ts = [term(r, "2")]
        for L in leds:
            if LINES[L["anode"]] == ln:
                ts.append(term(L["ref"], "2"))
            if LINES[L["cathode"]] == ln:
                ts.append(term(L["ref"], "1"))
        nets[net] = [c for c, _ in ts]
        stubs += [(net, pc, g.xy(c)) for c, pc in ts]
    for net, pads in (extra or {}).items():
        ts = [term(r, n) for r, n in pads]
        nets[net] = [c for c, _ in ts]
        stubs += [(net, pc, g.xy(c)) for c, pc in ts]
    res = router.route(g, nets, iterations=int(os.environ.get("ROUTE_ITER", "40")))

    # who uses each cell, to know where right angles may be cut
    users = {}
    for net, paths in res.items():
        for path in paths:
            for lc in path:
                users.setdefault(lc, set()).add(net)

    nf = nb = nv = 0
    for net, paths in res.items():
        def other(l, c, net=net):
            if not g.ok(l, c, net):
                return 1
            return len(users.get((l, c), set()) - {net})
        joins = {pth[0] for pth in paths} | {pth[-1] for pth in paths}
        for path in paths:
            runs, vias = router.to_geometry(g, path, other, joins)
            for l, pts in runs:
                if len(pts) > 1:
                    bd.track(pts, net, layer=pcbnew.F_Cu if l == 0 else pcbnew.B_Cu)
                    length = sum(math.dist(a, c) for a, c in zip(pts, pts[1:]))
                    if l == 0:
                        nf += length
                    else:
                        nb += length
            for v in vias:
                bd.via(v, net)
                nv += 1
    for net, a, c in stubs:
        if math.dist(a, c) > 1e-6:
            bd.track([a, c], net)
    print(f"routed: {nb:.0f} mm on the back, {nf:.0f} mm on the front, {nv} vias")


# ---------------------------------------------------------------- footprints
FP = {
    "LED": (f"{KLIB}/LED_SMD.pretty", "LED_0603_1608Metric", "3d/LED_0603_1608Metric.step"),
    "R": (f"{KLIB}/Resistor_SMD.pretty", "R_0603_1608Metric", "3d/R_0603_1608Metric.step"),
    "C": (f"{KLIB}/Capacitor_SMD.pretty", "C_0603_1608Metric", "3d/C_0603_1608Metric.step"),
    "U": (f"{KLIB}/Package_SO.pretty", "SOIC-14_3.9x8.7mm_P1.27mm", "3d/SOIC-14_3.9x8.7mm_P1.27mm.step"),
    "CY": (f"{KLIB}/Capacitor_SMD.pretty", "C_0603_1608Metric", "3d/C_0603_1608Metric.step"),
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
    # crystal load: (6.8 + 5.5 pin) / 2 + ~1 stray = 7.15 pF against the crystal's 7 pF
    "CY": ("6.8p C0G", "0603CG6R8C500NT", "C1679"),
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
    for ln in LINES:
        bd.track([pin(RPIN[ln]), bd.pad(RPOS[ln][0], "1")], ln)

    # 32.768 kHz crystal on TOSC1 (PB3, pin 6) and TOSC2 (PB2, pin 7), right beside
    # the pins. Footprint = Epson's recommended land (FC-135 sheet: 1.0 x 1.8 pads,
    # 2.5 mm apart); nothing routed between the pads. Load capacitors C2, C3 (6.8 pF)
    # straight below the pads, their ground ends joined and routed to GND by the
    # router: with the pins' own 5.5 pF (table 34-16) the load is about 7 pF.
    bd.fp("Y", "Y1", -6.6, 94.2, nets={"1": "TOSC2", "2": "TOSC1"})
    y_r, y_l = bd.pad("Y1", "1"), bd.pad("Y1", "2")
    assert y_r[0] > y_l[0], "crystal pad 1 should face the MCU"
    p6, p7 = pin("6"), pin("7")
    bd.track([p7, (y_r[0], p7[1])], "TOSC2")
    yt = 92.7
    bd.track([p6, (-4.1, p6[1]), (-4.1 - (p6[1] - yt), yt), (y_l[0] + (y_l[1] - 0.65 - yt), yt),
              (y_l[0], y_l[1] - 0.65), y_l], "TOSC1")
    CAP_Y = 96.85
    gnd_ends = []
    for ref, (cx_, _), net in (("C2", y_l, "TOSC1"), ("C3", y_r, "TOSC2")):
        f = bd.fp("CY", ref, cx_, CAP_Y, rot=90)
        pads = sorted(f.Pads(), key=lambda pd: pd.GetPosition().y)
        pads[0].SetNet(bd.net(net))
        pads[1].SetNet(bd.net("GND"))
        top, bot = unP(pads[0].GetPosition()), unP(pads[1].GetPosition())
        bd.track([(cx_, y_l[1]), top], net)
        gnd_ends.append((ref, pads[1].GetNumber(), bot))
    bd.track([gnd_ends[0][2], gnd_ends[1][2]], "GND", w=0.3)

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
    # VDD pad to the battery: a via just above the pad, then on the back round the
    # bottom of the trunk (the crystal's capacitors sit where the via used to be)
    vv2 = (-2.54, 95.95)
    bd.track([(-2.54, TPY), vv2], "VDD", w=0.3)
    bd.via(vv2, "VDD")
    yb = 97.9
    bd.track([vv2, (vv2[0] - (yb - vv2[1]), yb), (bp[0] + 2.9, yb), (bp[0], yb - 2.9), bp], "VDD",
             layer=pcbnew.B_Cu, w=PWR)

    # ---------------- LEDs: placed first, routed after
    leds = place_leds(outline)
    assign_lines(leds)
    for L in leds:
        bd.fp("LED", L["ref"], *L["centre"], rot=0,
              nets={"2": "L_" + LINES[L["anode"]], "1": "L_" + LINES[L["cathode"]]})
    led_keepouts = [box(L["centre"][0] - 1.6, L["centre"][1] - 0.9, L["centre"][0] + 1.6, L["centre"][1] + 0.9)
                    for L in leds]

    # QR code and its partner box, mirrored either side of the battery holder on the
    # back. Found before routing so the router keeps vias out of both.
    holder_ko = box(-17.0, BY - 11.5, 17.0, 99.5)
    back_region = outline.buffer(-1.6).difference(holder_ko.buffer(1.0))
    # the two boxes sit beside the holder: a little tighter there
    box_region = outline.buffer(-1.1).difference(holder_ko.buffer(0.6))
    qr = qr_poly(QR_URL, QR_MOD, QR_QUIET)
    qs = qr.bounds[2] - qr.bounds[0]
    fs = qs + 2 * FRAME_GAP
    spot = None
    for y in [99 - v / 4 for v in range(0, 240)]:
        for x in [fs / 2 + 1.0 + v / 4 for v in range(0, 160)]:
            sq1 = box(x - fs / 2, y - fs / 2, x + fs / 2, y + fs / 2)
            sq2 = box(-x - fs / 2, y - fs / 2, -x + fs / 2, y + fs / 2)
            if sq1.within(box_region) and sq2.within(box_region):
                spot = (x, y)
                break
        if spot:
            break
    assert spot, "no room for the QR code and its partner"
    assert spot[1] > BY - 16, "QR boxes ended up above the holder, not beside it"
    boxes = [box(sx * spot[0] - fs / 2, spot[1] - fs / 2, sx * spot[0] + fs / 2, spot[1] + fs / 2)
             for sx in (1, -1)]

    # no vias under the day numbers (drawn just above each LED) either
    label_zones = [box(L["centre"][0] - 2.2, L["centre"][1] - 3.3, L["centre"][0] + 2.2, L["centre"][1] - 0.6)
                   for L in leds]
    do_route(bd, leds, outline, boxes + label_zones,
             extra={"GND": [(gnd_ends[0][0], gnd_ends[0][1]), ("TP3", "1")]})

    # LED table for the firmware: D<n> is the LED of day n
    with open(os.path.join(ROOT, "firmware", "leds.h"), "w", newline="\n") as fh:
        fh.write("/* Generated by tools/build.py. Do not edit. Charlieplex map: PORTA bit of\n"
                 " * the anode line and the cathode line of the LED for day 1..24. */\n")
        fh.write("#define N_LEDS %d\n" % len(leds))
        fh.write("static const uint8_t led_map[N_LEDS][2] = {\n")
        for L in leds:
            a_, c_ = LINES[L["anode"]], LINES[L["cathode"]]
            fh.write("    {%s, %s},  /* %s */\n" % (a_[2], c_[2], L["ref"]))
        fh.write("};\n")

    # Day numbers on the front, just above each LED.
    pad_ko = []
    for f in b.GetFootprints():
        for pd in f.Pads():
            bb = pd.GetBoundingBox()
            (x0_, y0_), (x1_, y1_) = unP(bb.GetOrigin()), unP(bb.GetEnd())
            pad_ko.append(box(min(x0_, x1_), min(y0_, y1_), max(x0_, x1_), max(y0_, y1_)).buffer(0.2))
    pad_ko = unary_union(pad_ko)
    labels = []
    vias_g = unary_union([Point(unP(t.GetPosition())).buffer(VIA_D / 2 + 0.15)
                          for t in b.GetTracks() if t.GetClass() == "PCB_VIA"])
    for k, L in enumerate(leds):
        g = text_poly(bd, str(k + 1), 2.0)
        c = (L["centre"][0], L["centre"][1] - 1.95)
        g = affinity.translate(g, c[0], c[1])
        assert g.within(outline.buffer(-0.5)), f"day {k + 1} label off the board"
        assert not g.intersects(pad_ko), f"day {k + 1} label on a pad"
        if g.intersects(vias_g):
            print(f"  note: day {k + 1} label crosses a via")
        assert not any(g.buffer(0.3).intersects(o) for o in labels), f"day {k + 1} label overlaps"
        labels.append(g)
    bd.poly(unary_union(labels), pcbnew.F_SilkS)

    # Front decoration, in the hand-drawn marker style of the drawing on the back:
    # a sketched line inside the outline, a sketched star at the top and a few
    # baubles. Kept off pads, LEDs, day numbers and the garland.
    keep = unary_union([pad_ko, unary_union(led_keepouts).buffer(0.2), vias_g,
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
    avoid = unary_union([keep, unary_union(led_keepouts).buffer(3.5), star.buffer(1.0)])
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

    region = back_region
    qrg = place_back(qr, *spot)
    print(f"QR {QR_URL}: {qs:.1f} mm, frames {fs:.1f} mm, at x = +-{spot[0]}, y = {spot[1]}")
    rnd2 = Rng(1224)
    frames = []
    for bx_ in boxes:
        x0_, y0_, x1_, y1_ = bx_.buffer(-0.2).bounds
        corners = [(x0_, y0_), (x1_, y0_), (x1_, y1_), (x0_, y1_), (x0_, y0_ + 0.6)]
        frames.append(sketch(densify(corners, 0.3), rnd2, 0.38, 0.06))
    # the partner: "Jul" over "2026", hand-written, filling the other frame
    pcx = -spot[0]
    jul = text_poly(bd, "Jul", 5.4)
    yr2 = text_poly(bd, "2026", 3.8)
    partner = unary_union([place_back(jul, pcx, spot[1] - 2.0), place_back(yr2, pcx, spot[1] + 3.1)])
    assert partner.within(boxes[1].buffer(-0.8)), "partner text too big for its frame"
    region = region.difference(unary_union(boxes).buffer(1.2))

    hello = text_poly(bd, "God jul", 7.0)
    frm = text_poly(bd, "frå Amanda og Peter", 4.2)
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

    hel, y = first_fit(hello, 12.0)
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
    bd.poly(unary_union([artg, frmg, hel, partner, unary_union(frames)]), pcbnew.B_SilkS)
    bd.poly(qrg, pcbnew.B_SilkS)
    # revision, front, in the trunk
    t = pcbnew.PCB_TEXT(b)
    t.SetText("REV ${REV_ETCH}")
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
    t.SetTextThickness(MM(0.15))
    t.SetPosition(P(-12.6, 97.9))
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
