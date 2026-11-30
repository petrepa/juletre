#!/usr/bin/env python3
"""Read the saved board back and check every pad's net against tables typed by hand.

    python3 tools/check.py      prints PASS or FAIL lines, exits 1 on any FAIL

The MCU table is typed from the ATtiny214/414/814 datasheet DS40001912A, section 4.1
(14-pin SOIC pinout, p. 15), not from the build script.
"""
import itertools
import os
import sys

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = pcbnew.LoadBoard(os.path.join(ROOT, "juletre.kicad_pcb"))

U1 = {  # pin: net (datasheet name in the comment)
    "1": "VDD",     # VDD
    "2": "PA4", "3": "PA5", "4": "PA6",
    "5": "",        # PA7 unused
    "6": "TOSC1",   # TOSC1/PB3
    "7": "TOSC2",   # TOSC2/PB2
    "8": "BTN",     # PB1
    "9": "",        # PB0 unused
    "10": "UPDI",   # PA0/RESET/UPDI
    "11": "PA1", "12": "PA2", "13": "PA3",
    "14": "GND",    # GND
}
LINES = ["PA1", "PA2", "PA3", "PA4", "PA5", "PA6"]
fails = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


fps = {f.GetReference(): f for f in b.GetFootprints()}
nets = {r: {p.GetNumber(): p.GetNetname() for p in f.Pads()} for r, f in fps.items()}

check(all(nets["U1"].get(k, "") == v for k, v in U1.items()), "U1 pins match the datasheet table")

# each line: MCU pin -> resistor pad 1, resistor pad 2 -> bus net L_<line>
rmap = {}
for r in (f"R{i}" for i in range(1, 7)):
    a, c = nets[r]["1"], nets[r]["2"]
    rmap[a] = r
    check(a in LINES and c == "L_" + a, f"{r}: {a} -> {c}")
check(sorted(rmap) == LINES, "one resistor per line")

leds = sorted((r for r in fps if r.startswith("D")), key=lambda r: int(r[1:]))
check(len(leds) == 24, f"{len(leds)} LEDs")
pairs = []
for r in leds:
    an, ca = nets[r]["2"], nets[r]["1"]   # LED_0603: pad 1 cathode, pad 2 anode
    ok = an.startswith("L_") and ca.startswith("L_") and an != ca
    check(ok, f"{r}: anode {an}, cathode {ca}")
    pairs.append((an, ca))
check(len(set(pairs)) == len(pairs), "every LED has its own (anode, cathode) pair")

check(nets["C1"] == {"1": "VDD", "2": "GND"}, "C1 across VDD/GND")
check(nets["BT1"] == {"1": "VDD", "2": "GND"}, "BT1 pad 1 (+) VDD, pad 2 (-) GND")
check(fps["BT1"].IsFlipped(), "BT1 on the back")
check(all(not fps[r].IsFlipped() for r in fps if r != "BT1"), "everything else on the front")
check(set(nets["SW1"].values()) == {"BTN", "GND"}, "SW1 between BTN and GND")
check(sorted(nets["Y1"].values()) == ["TOSC1", "TOSC2"], "Y1 across TOSC1/TOSC2")
check(sorted(nets["C2"].values()) == ["GND", "TOSC1"], "C2 from TOSC1 to GND")
check(sorted(nets["C3"].values()) == ["GND", "TOSC2"], "C3 from TOSC2 to GND")
check([nets[t]["1"] for t in ("TP1", "TP2", "TP3")] == ["VDD", "UPDI", "GND"], "programming pads VDD, UPDI, GND")

# LCSC field on every assembled part
for r, f in fps.items():
    if r.startswith(("D", "R", "C", "U", "SW", "BT", "Y")):
        check(bool(f.GetFieldText("LCSC")) if f.HasField("LCSC") else False, f"{r} has an LCSC number")

sys.exit(1 if fails else 0)
