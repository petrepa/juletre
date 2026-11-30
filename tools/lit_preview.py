#!/usr/bin/env python3
"""Mock-up of the tree lit in a dark room, from docs/render/front.png.

Finds the board in the render by colour, maps board mm to pixels from its bounding
box, darkens the image and paints a warm glow at each LED. An impression only:
real brightness and colour depend on the firmware and the LED bin.
"""
import os
import random

import pcbnew
from PIL import Image, ImageDraw, ImageFilter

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


def to_px(mmx, mmy):
    return (x0 + (mmx - bx0) * sx, y0 + (mmy - by0) * sy)


dark = Image.eval(im, lambda v: int(v * 0.33))
glow = Image.new("RGB", im.size, (0, 0, 0))
dg = ImageDraw.Draw(glow)
core = Image.new("RGB", im.size, (0, 0, 0))
dc = ImageDraw.Draw(core)
random.seed(4)
for f in b.GetFootprints():
    if not f.GetReference().startswith("D"):
        continue
    p = f.GetPosition()
    cx, cy = to_px(pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))
    k = random.uniform(0.45, 1.0)  # twinkle: not all at full brightness
    R = 22 * sx / 12
    dg.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(int(255 * k), int(150 * k), int(50 * k)))
    r = 4 * sx / 12
    dc.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, int(235 * k), int(170 * k)))
glow = glow.filter(ImageFilter.GaussianBlur(14 * sx / 12))
core = core.filter(ImageFilter.GaussianBlur(2))
out = Image.eval(Image.merge("RGB", [Image.eval(c, lambda v: v) for c in dark.split()]), lambda v: v)
from PIL import ImageChops
out = ImageChops.add(out, glow)
out = ImageChops.add(out, core)
out.save(os.path.join(ROOT, "docs", "render", "lit.png"))
print("board px", x0, y0, x1, y1)
