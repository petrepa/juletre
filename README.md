# Juletre

A little Christmas tree made from a circuit board: 24 warm-white LEDs, a coin cell and
an ATtiny414, with a drawing and a greeting from Amanda and Peter on the back.

It is an advent calendar too. On 8 December lights 1-8 glow and the newest one
twinkles, and from Christmas Eve all 24 do. A crystal keeps the time, so it lights up
by itself 06-10 and 15-23.

| Front | Back | Lit (mock-up) |
|---|---|---|
| ![front](docs/render/front.png) | ![back](docs/render/back.png) | ![lit](docs/render/lit.png) |

## Using it

Put in a CR2032, + up. The lights count the date: press until it is today and wait 5 s.
Then they blink the hour: press until it is right and wait 5 s. A short press turns
the lights on or off, and holding for 2 s sets the clock again. Taking the cell out
forgets the date.

The QR code on the back points to petrepa.com/juletre, the page in [site/](site/index.html).

## Making one

- **Board:** order files are on the [v1.1.0 release](https://github.com/petrepa/juletre/releases/tag/v1.1.0),
  for JLCPCB with Economic assembly. Solder the battery holder (LCSC C22363833) on the
  back by hand.
- **Firmware:** flash each board once. See [flash/](flash/README.md).
- **Changes:** `tools/build.py` writes `juletre.kicad_pcb` and `firmware/leds.h`, so edit
  the script, not the board, then run `make check`. Brightness is `BASE` in
  `firmware/main.c`. Made with KiCad 9.
