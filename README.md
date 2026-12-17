# Juletre

A PCB Christmas ornament and advent calendar: a tree about 9 x 10 cm with 24
warm-white LEDs. On 8 December LEDs 1-8 are lit, the newest one twinkling; from the
25th all 24 glow and twinkle. A crystal keeps the date and the time, so it lights
06-10 and 15-23 on its own. A coin cell on the back, a hole at the top for a string,
and a greeting from Amanda and Peter drawn on the back. Ten to be made at JLCPCB.

| Front | Back | Lit (mock-up) |
|---|---|---|
| ![front](docs/render/front.png) | ![back](docs/render/back.png) | ![lit](docs/render/lit.png) |

The lit picture is painted over the render to show the idea. Real brightness is set
in firmware: on the first board it is fine with a fresh cell and faint with a 2.4 V one.

**Status:** v1.1.0 released 2026-11-30 (order files on the GitHub release), ordered from JLC
the same day ([build record](builds/2026-11-JTR2611A.yaml)). 20 boards flashed 2026-12-17
([log](builds/2026-11-JTR2611A-flashing.md)); the first one lights and answers the button. Model A: `tools/build.py`
is the source of the board. GUI edits are lost on the next run.

PCB method, KiCad traps and JLCPCB ordering: `pcb-playbook` (read its AGENTS.md first).

## What it is

| | |
|---|---|
| Board | 91 x 99 mm, 2 layers, 1.6 mm, green, white silk, HASL. Inside 100 x 100 for the cheap price class |
| LEDs | 24 x XL-1608WWC-06, 0603 warm white 2500-3000 K (LCSC C965810) |
| Controller | ATtiny414 (C189365), charlieplexing 24 LEDs on six lines, 33 ohm per line |
| Power | one CR2032 in a Q&J CR2032-BS-6-1 holder on the back (C70377) |
| Clock | 32.768 kHz crystal, Epson FC-135 7 pF (C48615) with 6.8 pF C0G load capacitors (C1679) on TOSC1/TOSC2, the RTC's periodic interrupt once a second |
| Button | TS-1187A (C318884): set date and hour, lights on/off |
| Hanging | 3.2 mm hole in a tab at the top |
| QR code | back, left of the holder, mirrored by a box with "Jul 2026" on the right, both in sketched frames: `https://petrepa.com/juletre`, version 2-L (L: version 3-M would not fit beside the drawing), 0.42 mm modules, 12.2 mm with quiet zone. Silk is the light part (modules cut out), so it reads dark-on-light; no vias under it. Decoded with zbarimg from the 3D render, not yet from a printed board |
| Programming | three pads in the trunk: VDD, UPDI, GND at 2.54 mm |

The LEDs come first: they are spread at random but evenly over the tree
(best-candidate sampling with a fixed seed, `SEED` in `tools/build.py`), LED 24 alone
at the top under the star, and the day numbers 1-23 are shuffled over the others.
Then `tools/router.py`, a small grid router written for this board, connects the six
lines: on the back wherever it can, with short hops on the front where two nets
must cross (about 830 mm on the back, 95 mm on the front, 65 vias). It settles
conflicts the PathFinder way and keeps vias out of the day numbers and the two boxes
on the back. KiCad's DRC is the judge: 0 errors, 0 warnings, 0 unconnected.
Freerouting was the first choice but its binary was not allowed to run here.

## Blinking without software?

Possible, but not better. Self-flashing LEDs come in cold colours and blink harshly; a
555 or a CMOS counter blinks everything together and adds parts and current. One small
microcontroller is the fewest parts and the lowest current: at most one LED is ever on,
so the battery only sees one LED's current times how much of the time it is lit. The
firmware is 2.2 kB (`firmware/main.c`), already compiles, and needs flashing once per
board.

## Knowing the date

The trees are given on Christmas Eve, so this year the advent counting shows nothing
(all 24 are lit from the 24th); it is for the Decembers after. The crystal is needed
anyway for the daily lit hours.


The ATtiny has no calendar, only a counter. The recipient tells it the day and the
hour once with the button, and a 32.768 kHz crystal keeps time from there: ±20 ppm
so under a minute by New Year (load capacitors C2, C3 bring the load to the
crystal's 7 pF). The internal 32 kHz oscillator was the free option: ±3 % at 25 °C
(DS40001912A table 34-15), up to 17 hours wrong by the 24th, so the 24th light could
come a day early or late. The crystal costs about 0.20 USD a board plus one extended
part fee.

## Battery life (estimate, not measured)

| | |
|---|---|
| LED peak current | about 2.5 mA: (3.0 V - 2.65 V) over 2 x 33 ohm plus pin and cell resistance. Inferred from the LED's V-I curve (datasheet p. 6) |
| LEDs, average while lit | about 0.45 mA with all 24 glowing (about 15 % of each LED's slot plus twinkles); less in advent, roughly in proportion to the day |
| ATtiny414 while lit | about 0.2 mA: OSC20M 125 uA + idle at 1.25 MHz (DS40001912A tables 34-4, 34-9) |
| Dark | about 0.7 uA: power-down, RTC on the crystal (table 34-5), waking once a second |
| CR2032 | about 220 mAh nominal; count 180 at this load |

Lit 12 hours a day (06-10, 15-23). The trees are given on 24 December, when all 24
LEDs are lit: about 7.8 mAh a day, so **about three weeks per cell, to mid-January**.
In a later advent fewer LEDs are lit early in December and a cell lasts longer.

Brightness and battery trade one for one: `BASE` in `firmware/main.c`. A good part of
the current is the ATtiny's own oscillator while lit, so dimming gains less than it
seems. Warm-white LEDs need about 2.6 V, close to the cell's 3.0 V, so the light would
fade as the cell drops; the firmware measures VDD every minute and lengthens the
on-times to keep the light level (capped at 3x).

## How it behaves

Instructions for the recipient, in Norwegian: `site/` (`index.html`, pictures made from
the board by `tools/site_assets.py`). Not published yet. It is meant to go live with
this repo's own GitHub Pages at https://petrepa.com/juletre, the URL in the QR code on
the back, when the repo is made public. Until then a private preview runs behind the
login at https://juletre.apps.petrepa.com.
A printable copy: [docs/bruksrettleiing.md](docs/bruksrettleiing.md).

The front silk follows the hand-drawn style of the drawing: a sketched line inside the
outline, a sketched star under the hole and a few baubles, all kept off pads, LEDs and
vias. Each LED has its day number in silk just above it, so finding today's light is a
small hunt.

- Battery in: setting starts at once.
  1. Date: LEDs 1..n glow, n = day of December, starting at 24 (the trees are given
     on Christmas Eve). Each press adds one (24 wraps to 1). Leave it 5 s.
  2. Hour: the LEDs blink and count the hour (24 = midnight). Leave it 5 s. The clock
     starts at that hour, 00 minutes. All LEDs twinkle for 2 s: done.
- Then: lit 06-10 and 15-23, dark otherwise.
- Short press: lights on or off until the next scheduled change.
- Hold 2 s: set the date and hour again.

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
  Four extended part types (LED, ATtiny414, crystal, 6.8 pF), three basic.
- In the placement preview, check before paying: U1 pin 1 (dot) is top left, next to
  C1. Every LED's cathode (pad 1, green mark) sits on the pad whose net is its cathode
  line; in KiCad, pad 1 is the left end at rotation 0. If JLC shows the LEDs turned
  180 degrees, fix it in the preview and note it here.
- Buy 12 or more battery holders C70377 (JLC parts order or LCSC) and CR2032 cells.
  The holder goes on the back by hand: its + tab on the pad marked + on the back
  silk. Turned round, it puts the cell in backwards across the ATtiny.

Price estimate (quote prices read 2026-11-30, fees from the playbook's 2026-11-18
quote, not a quote for this board): parts about 1.50 USD per board, Economic setup
8.18 + stencil 1.53, three extended types 9.21, boards a few dollars, plus shipping.
About 40 to 50 USD before shipping and VAT for ten.

## Flashing

Full guide in Norwegian, with a picture of the pads: [docs/programmering.md](docs/programmering.md).
Order options and checklist: [docs/bestilling.md](docs/bestilling.md).


A USB-serial adapter as serialUPDI: adapter TX through a 4.7 kohm resistor to UPDI,
adapter RX straight to UPDI, GND to GND. Battery in (or 3.3 V on VDD, not both).
Hold a 3-pin header against the pads and run:

```sh
make -C firmware flash PORT=/dev/ttyUSB0
```

No programmer or adapter? A NodeMCU or other ESP32/ESP8266 devkit with a CH340 or CP2102
works as one, with the ESP held in reset: [flash/](flash/README.md) has the wiring, the
release hex with its checksum, and `autoflash.sh`, which flashes a batch while you swap
boards (about 12 s a board, with a status page and sounds in the browser).

## Not done yet

- No KiCad schematic. The netlist lives in `tools/build.py` and is checked by
  `tools/check.py` against tables typed from the datasheets.
- The cell goes in + up (the drawing shows the negative spring under the coin):
  inferred, check with the first holder before printing the instructions.
- The holder's coin position is inferred from the drawing (only the back-silk keep-out
  depends on it).
- LED current, brightness and battery life are estimates. Measure at bring-up and set
  `BASE`, `VF_CV`.
- JLC rotations not seen in their preview yet.
- Firmware runs on the first board (LEDs, button). Check that the crystal keeps time
  (the clock stands still if it does not start), and measure its drift over a few days
  to set `XTAL_PPM`.
