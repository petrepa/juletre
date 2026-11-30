#!/usr/bin/env python3
"""JLCPCB assembly files from the board: out/jlc/bom.csv and out/jlc/cpl.csv.

    python3 tools/jlc.py

BOM columns: Comment, Designator, Footprint, JLCPCB Part #
CPL columns: Designator, Mid X, Mid Y, Layer, Rotation
Positions are mm from the board's bottom-left corner, y up (JLC rejected KiCad's own
position file: pcb-playbook docs/jlcpcb.md). Only top-side parts with an LCSC
number are listed: BT1 sits on the back and is soldered by hand (Economic
assembly places one face only).

Rotations are KiCad's, with no per-package correction. Check pin 1 of U1 and the
cathode of every LED in JLC's placement preview before paying (README, "Order").
"""
import csv
import os
from collections import defaultdict

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = pcbnew.LoadBoard(os.path.join(ROOT, "juletre.kicad_pcb"))
bb = b.GetBoardEdgesBoundingBox()
x0, y1 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetBottom())
out = os.path.join(ROOT, "out", "jlc")
os.makedirs(out, exist_ok=True)

HAND = {"BT1"}
groups = defaultdict(list)
rows = []
for f in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    ref = f.GetReference()
    lcsc = f.GetFieldText("LCSC") if f.HasField("LCSC") else ""
    if not lcsc or ref in HAND:
        continue
    assert not f.IsFlipped(), ref
    fpn = f.GetFPID().GetLibItemName().wx_str()
    groups[(f.GetValue(), fpn, lcsc)].append(ref)
    p = f.GetPosition()
    rows.append([ref, f"{pcbnew.ToMM(p.x) - x0:.3f}", f"{y1 - pcbnew.ToMM(p.y):.3f}", "Top",
                 f"{f.GetOrientationDegrees() % 360:.1f}"])

with open(os.path.join(out, "bom.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Comment", "Designator", "Footprint", "JLCPCB Part #"])
    for (val, fpn, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[0][2]):
        refs.sort(key=lambda r: (r.rstrip("0123456789"), int(r[len(r.rstrip("0123456789")):] or 0)))
        w.writerow([val, ",".join(refs), fpn, lcsc])
with open(os.path.join(out, "cpl.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    w.writerows(rows)
print(f"{len(rows)} placements, {len(groups)} BOM lines -> {out}")
for (val, fpn, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[0][2]):
    print(f"  {lcsc:<9} x{len(refs):<3} {val}")
