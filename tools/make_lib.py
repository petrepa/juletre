#!/usr/bin/env python3
"""Write the project footprint and the two simple 3D models.

BatteryHolder_QJ_BS-6_CR2032 (Q&J CR2032-BS-6-1, LCSC C70377)
    Source: Q&J drawing "QJ.BS-6 BATTERY HOLDER", 2011-02-14, LCSC datasheet
    for C70377, read 2026-11-30 (single page).
    - PCB layout, top view: pads span 26 mm (inner) to 32 mm (outer), so each
      pad is 3.0 mm wide with its centre at +-14.5 mm; pad height 4.2 mm.
    - "-" pad on the left, "+" on the right in that top view.
      Pad 1 = "+" (x = +14.5), pad 2 = "-" (x = -14.5).
    - Body 31.3 mm over the tabs (F), 28.5 mm housing (E), 16 mm deep (A),
      5.5 mm high (H/K), coin diameter 20 mm (C).
    - Both contacts are side tabs: no pad under the coin.
    Inferred, not read: the coin centre sits on the line through the pad
    centres. Only the keep-out on the back silk depends on it.

Models are VRML in KiCad units (1 unit = 0.1 inch). Boxes and a cylinder:
good enough to judge a render, not for an enclosure check.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "lib", "juletre.pretty")
M3D = os.path.join(ROOT, "3d")


def holder_footprint():
    return """(footprint "BatteryHolder_QJ_BS-6_CR2032"
	(version 20241229)
	(generator "make_lib.py")
	(layer "F.Cu")
	(descr "CR2032 holder Q&J CR2032-BS-6-1 (LCSC C70377). Pads from the maker's PCB layout, drawing QJ.BS-6 2011-02-14. Pad 1 +, pad 2 -. Coin centre on the pad line: inferred.")
	(tags "CR2032 coin cell holder BS-6")
	(property "Reference" "BT1" (at 0 -12 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
	(property "Value" "CR2032-BS-6-1" (at 0 12 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
	(attr smd)
	(fp_rect (start -14.25 -8) (end 14.25 8) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
	(fp_circle (center 0 0) (end 10 0) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))
	(fp_text user "+" (at 11 0 0) (layer "F.Fab") (effects (font (size 1.5 1.5) (thickness 0.2))))
	(fp_rect (start -16.25 -11.25) (end 16.25 11.25) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
	(pad "1" smd rect (at 14.5 0) (size 3 4.2) (layers "F.Cu" "F.Paste" "F.Mask"))
	(pad "2" smd rect (at -14.5 0) (size 3 4.2) (layers "F.Cu" "F.Paste" "F.Mask"))
	(model "${KIPRJMOD}/3d/BS-6_CR2032.wrl" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))
)
"""


U = 1 / 2.54


def box(cx, cy, cz, sx, sy, sz, rgb, shin=0.2):
    return (f"Transform {{ translation {cx*U:.4f} {cy*U:.4f} {cz*U:.4f} children Shape {{ "
            f"appearance Appearance {{ material Material {{ diffuseColor {rgb} shininess {shin} }} }} "
            f"geometry Box {{ size {sx*U:.4f} {sy*U:.4f} {sz*U:.4f} }} }} }}\n")


def cyl(cx, cy, cz, d, h, rgb, shin=0.6):
    # VRML cylinders stand on y; rotate onto z.
    return (f"Transform {{ translation {cx*U:.4f} {cy*U:.4f} {cz*U:.4f} rotation 1 0 0 1.5708 children Shape {{ "
            f"appearance Appearance {{ material Material {{ diffuseColor {rgb} shininess {shin} specularColor 0.6 0.6 0.6 }} }} "
            f"geometry Cylinder {{ radius {d/2*U:.4f} height {h*U:.4f} }} }} }}\n")


def write(path, body):
    with open(path, "w", newline="\n") as f:
        f.write(body)


def main():
    write(os.path.join(LIB, "BatteryHolder_QJ_BS-6_CR2032.kicad_mod"), holder_footprint())
    metal = "0.75 0.75 0.72"
    w = "#VRML V2.0 utf8\n"
    w += box(-12.9, 0, 2.75, 2.6, 16, 5.5, "0.92 0.90 0.84")     # housing walls
    w += box(12.9, 0, 2.75, 2.6, 16, 5.5, "0.92 0.90 0.84")
    w += box(0, 0, 0.3, 28.5, 16, 0.6, "0.92 0.90 0.84")          # floor
    w += box(-14.5, 0, 0.1, 3, 3.5, 0.2, metal)                   # tabs
    w += box(14.5, 0, 0.1, 3, 3.5, 0.2, metal)
    w += cyl(0, 0, 2.2, 20, 3.2, metal)                           # the coin
    w += box(0, 0, 4.6, 22, 3.5, 0.3, metal)                      # top spring
    write(os.path.join(M3D, "BS-6_CR2032.wrl"), w)
    s = "#VRML V2.0 utf8\n"
    s += box(0, 0, 0.6, 5.1, 5.1, 1.2, "0.55 0.56 0.58", 0.5)
    s += cyl(0, 0, 1.35, 2.0, 0.3, "0.15 0.15 0.15")
    for x in (-3, 3):
        for y in (-1.875, 1.875):
            s += box(x, y, 0.1, 1.4, 0.5, 0.2, "0.8 0.8 0.8")
    write(os.path.join(M3D, "SW_TS-1187A.wrl"), s)


if __name__ == "__main__":
    main()
