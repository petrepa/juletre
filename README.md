# Juletre

A PCB Christmas ornament: a tree about 9 x 10 cm with 24 warm-white LEDs that glow
and twinkle, a coin cell on the back, a hole at the top for a string, and a greeting
from Amanda and Peter drawn on the back. Ten to be made at JLCPCB.

| Front | Back | Lit (mock-up) |
|---|---|---|
| ![front](docs/render/front.png) | ![back](docs/render/back.png) | ![lit](docs/render/lit.png) |

The lit picture is painted over the render to show the idea. Real brightness is set
in firmware and has not been seen yet.

**Status:** design v1.0.0 drafted, not ordered, not built. Model A: `tools/build.py`
is the source of the board. GUI edits are lost on the next run.

PCB method, KiCad traps and JLCPCB ordering: `pcb-playbook` (read its AGENTS.md first).

## What it is

| | |
|---|---|
| Board | 91 x 99 mm, 2 layers, 1.6 mm, green, white silk, HASL. Inside 100 x 100 for the cheap price class |
| LEDs | 24 x XL-1608WWC-06, 0603 warm white 2500-3000 K (LCSC C965810) |
| Controller | ATtiny414 (C189365), charlieplexing 24 LEDs on six lines, 33 ohm per line |
| Power | one CR2032 in a Q&J CR2032-BS-6-1 holder on the back (C70377) |
| Button | TS-1187A (C318884): on/off |
| Hanging | 3.2 mm hole in a tab at the top |
| Programming | three pads in the trunk: VDD, UPDI, GND at 2.54 mm |

The six LED lines run up the tree as a bus of six parallel tracks: the garland. Each
LED sits just above it. A pad whose line is the bus's nearest track joins it on the
front; any other pad drops through a via, crosses under the bus on the back, and comes
up on its own track (30 of 48 pads).

## Blinking without software?

Possible, but not better. Self-flashing LEDs come in cold colours and blink harshly; a
555 or a CMOS counter blinks everything together and adds parts and current. One small
microcontroller is the fewest parts and the lowest current: at most one LED is ever on,
so the battery only sees one LED's current times how much of the time it is lit. The
firmware is 1.6 kB (`firmware/main.c`), already compiles, and needs flashing once per
board.

## Battery life (estimate, not measured)

| | |
|---|---|
| LED peak current | about 2.5 mA: (3.0 V - 2.65 V) over 2 x 33 ohm plus pin and cell resistance. Inferred from the LED's V-I curve (datasheet p. 6) |
| LEDs, average while on | about 0.4 to 0.5 mA: steady glow at about 15 % of each LED's slot plus twinkles |
| ATtiny414 while on | about 0.2 mA: OSC20M 125 uA + idle at 1.25 MHz (DS40001912A tables 34-4, 34-9) |
| Off / dark phase | about 0.7 uA: power-down with the RTC (table 34-5) |
| CR2032 | about 220 mAh nominal; count 180 at this load |

So about 0.65 mA while lit:

- **lit all the time: about 11 days**
- **6 h a day (the default timer): about 6 to 7 weeks**

Brightness and battery trade one for one: `BASE` in `firmware/main.c`. Warm-white LEDs
need about 2.6 V, close to the cell's 3.0 V, so the light would fade as the cell
drops; the firmware measures VDD every minute and lengthens the on-times to keep the
light level (capped at 3x).

## How it behaves

- Battery in: lights for a few seconds, then off.
- Press: on. Lit 6 h, dark 18 h, repeating, so it comes on at the same time each day
  (drifts by the internal oscillator's error, a few percent).
- Press again: off until the next press.

## Build and check

```sh
python3 tools/make_lib.py      # project footprint and the simple 3D models
python3 tools/build.py         # writes juletre.kicad_pcb and firmware/leds.h
python3 tools/check.py         # pad nets against tables typed from the datasheets
kicad-cli pcb drc --severity-all juletre.kicad_pcb   # 0 errors, 0 warnings, 0 unconnected
python3 tools/jlc.py           # out/jlc/bom.csv and cpl.csv
make -C firmware               # firmware
```

`make fab` runs all of it and zips Gerbers, drill, BOM and CPL into `out/`. Renders:
`make render`. The drawing on the back is traced from `art/teikning.pdf` by
`tools/trace_art.sh` (poppler + potrace) into `art/teikning.geojson`.

Made with KiCad 9.0.8 on Linux. KiCad 10 opens it and upgrades the file on save; after
that, rebuild with the script rather than editing.

## Order (JLCPCB)

Read `pcb-playbook/docs/jlcpcb.md` first. Stock was checked 2026-11-30: check it again
the day of the order.

- PCB: 10 pcs, 2 layers, 1.6 mm, green, HASL lead-free, everything else default.
  Remove order number: "Specify location": `JLCJLCJLCJLC` is drawn on the back under
  the battery holder.
- Assembly: Economic, top side, 10 boards. Upload `out/jlc/bom.csv` and `cpl.csv`.
  Two extended part types (LED, ATtiny414), three basic.
- In the placement preview, check before paying: U1 pin 1 (dot) is top left, next to
  C1. Every LED's cathode (pad 1, green mark) sits on the pad whose net is its cathode
  line; in KiCad, pad 1 is the left end at rotation 0. If JLC shows the LEDs turned
  180 degrees, fix it in the preview and note it here.
- Buy 12 or more battery holders C70377 (JLC parts order or LCSC) and CR2032 cells.
  The holder goes on the back by hand: its + tab on the pad marked + on the back
  silk. Turned round, it puts the cell in backwards across the ATtiny.

Price estimate (quote prices read 2026-11-30, fees from the playbook's 2026-11-18
quote, not a quote for this board): parts about 1.30 USD per board, Economic setup
8.18 + stencil 1.53, two extended types 6.14, boards a few dollars, plus shipping.
About 35 to 45 USD before shipping and VAT for ten.

## Flashing

A USB-serial adapter as serialUPDI: adapter TX through a 4.7 kohm resistor to UPDI,
adapter RX straight to UPDI, GND to GND. Battery in (or 3.3 V on VDD, not both).
Hold a 3-pin header against the pads and run:

```sh
make -C firmware flash PORT=/dev/ttyUSB0
```

## Not done yet

- No KiCad schematic. The netlist lives in `tools/build.py` and is checked by
  `tools/check.py` against tables typed from the datasheets.
- The holder's coin position is inferred from the drawing (only the back-silk keep-out
  depends on it).
- LED current, brightness and battery life are estimates. Measure at bring-up and set
  `BASE`, `VF_CV`.
- JLC rotations not seen in their preview yet.
- Firmware compiles; it has not run on hardware.
