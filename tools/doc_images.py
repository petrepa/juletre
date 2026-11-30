#!/usr/bin/env python3
"""docs/img/programmering.png: the trunk from the front with the three programming
pads, the button and the crystal labelled. Made from docs/render/front.png and the
pad positions in the board, so it stays right if the trunk moves."""
import os

import pcbnew
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = pcbnew.LoadBoard(os.path.join(ROOT, "juletre.kicad_pcb"))
bb = b.GetBoardEdgesBoundingBox()
bx0, by0 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
bw, bh = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())

im = Image.open(os.path.join(ROOT, "docs", "render", "front.png")).convert("RGB")
px = im.load()
W, H = im.size
xs, ys = [], []
for y in range(0, H, 2):
    for x in range(0, W, 2):
        r, g, bl = px[x, y]
        if g > r + 12 and g > bl + 4 and g < 140:
            xs.append(x); ys.append(y)
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
sx, sy = (x1 - x0) / bw, (y1 - y0) / bh


def to_px(mx, my):
    return (x0 + (mx - bx0) * sx, y0 + (my - by0) * sy)


fps = {f.GetReference(): f for f in b.GetFootprints()}


def pos(ref):
    p = fps[ref].GetPosition()
    return to_px(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


# crop round the trunk, scale up
tp = [pos(r) for r in ("TP1", "TP2", "TP3")]
cx = sum(p[0] for p in tp) / 3
top = pos("U1")[1] - 95
crop = (int(cx - 240), int(top), int(cx + 240), int(tp[0][1] + 84))
k = 2
img = im.crop(crop).resize(((crop[2] - crop[0]) * k, (crop[3] - crop[1]) * k), Image.LANCZOS)
d = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype(os.path.join(ROOT, "art", "fonts", "Caveat.ttf"), 46)
    small = ImageFont.truetype(os.path.join(ROOT, "art", "fonts", "Caveat.ttf"), 36)
except OSError:
    font = small = ImageFont.load_default()
warm = (255, 179, 71)


def P(p):
    return ((p[0] - crop[0]) * k, (p[1] - crop[1]) * k)


# labels spread out below the pads, each with a line to its pad
for (p, name, ox) in zip(tp, ("VDD", "UPDI", "GND"), (-150, 0, 150)):
    q = P(p)
    d.ellipse((q[0] - 24, q[1] - 24, q[0] + 24, q[1] + 24), outline=warm, width=5)
    lx, ly = q[0] + ox, q[1] + 70
    d.line((q[0], q[1] + 24, lx, ly - 8), fill=warm, width=3)
    w = d.textlength(name, font=font)
    d.text((lx - w / 2, ly - 6), name, fill=warm, font=font)
ink = (244, 239, 226)
for ref, name, dx, dy in (("SW1", "knappen", -45, -120), ("Y1", "krystall", -215, -22), ("U1", "ATtiny414", 120, -150)):
    q = P(pos(ref))
    d.text((q[0] + dx, q[1] + dy), name, fill=ink, font=small)
os.makedirs(os.path.join(ROOT, "docs", "img"), exist_ok=True)
img.save(os.path.join(ROOT, "docs", "img", "programmering.png"))
print("wrote docs/img/programmering.png", img.size)
