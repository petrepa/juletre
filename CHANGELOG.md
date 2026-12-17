# Changelog

## [Unreleased]

- `flash/`: flashing with a NodeMCU/ESP32 devkit as serialUPDI (ESP held in reset),
  `flash.sh`/`flash.ps1` for one board, `autoflash.sh` with a browser status page for a
  batch, and the v1.1.0 hex with its sha256. Wiring diagram `docs/img/kopling-nodemcu.svg`.
- Build record JTR2611A: programmed_with filled in, flashing log for the 20 boards.

## [1.1.0] - 2026-11-30

v1.0.0 was never manufactured.

- Load capacitors C2, C3 (6.8 pF C0G) for the crystal, placed by JLC: the
  load is now about 7 pF, as the crystal is specified, not about 4 pF.
- VDD via for the programming pad moved to make room for them.
- JLCJLCJLCJLC order-number text removed: ordered with "Remove Mark".

## [1.0.0] - 2026-11-30

First release, for the first order of 10.

- Tree outline 91 x 99 mm with a hanging hole, green, 2 layers.
- 24 warm-white 0603 LEDs placed at random, day numbers 1-23 shuffled beside
  them, 24 alone at the top; charlieplexed by an ATtiny414 on six lines.
- LED lines routed mostly on the back by tools/router.py.
- 32.768 kHz crystal so the tree keeps date and time: an advent calendar,
  lit 06-10 and 15-23, set with the one button.
- CR2032 holder on the back, soldered by hand; UPDI pads on the trunk.
- Front silk hand-drawn: outline, star, baubles. Back silk: greeting, the
  drawing, a QR code to petrepa.com/juletre mirrored by a "Jul 2026" box.
