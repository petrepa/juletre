# Programmering

Kvart kort må programmerast éin gong. JLC leverer ATtiny414 tom. Det tek nokre sekund
per kort.

![Programmeringspadane på stammen](img/programmering.png)

Dei tre runde padane nedst på stammen, framme, frå venstre: **VDD, UPDI, GND**, 2,54 mm
mellom dei. Det er med vilje ikkje skrive noko ved dei på kortet.

## Det du treng

- Ein UPDI-programmerar. Anten:
  - ein ferdig **UPDI Friend** (Adafruit 5879, om lag 100 kr): USB inn, UPDI/GND/VDD ut, eller
  - ein vanleg **USB-serieadapter på 3,3 V** (CH340, CP2102, FTDI) og ein **4,7 kΩ** motstand
    (serialUPDI, sjå koplinga under), eller
  - ein **NodeMCU / ESP32-devkit** med ESP-en halden i reset: sjå [flash/](../flash/README.md),
    som òg har eit skript som flashar mange kort på rad.
- Ei **3-pinners stiftlist** med 2,54 mm deling. Hald henne mot padane med fingeren mens
  du programmerer, eller lodd henne fast mellombels. Ein klype med fjørpinnar gjer det
  raskare for ti kort.
- `avrdude` 7.0 eller nyare (har `serialupdi`). På VPS-en: `sudo apt install avrdude`.
  Windows: last ned frå github.com/avrdudes/avrdude/releases.

## Kopling

| Pad på kortet | UPDI Friend | USB-serieadapter (serialUPDI) |
|---|---|---|
| VDD | 3V3 (berre om batteriet er ute) | 3V3 (berre om batteriet er ute) |
| UPDI | UPDI | RX direkte, og TX gjennom 4,7 kΩ |
| GND | GND | GND |

**Straum: anten batteriet i, eller 3,3 V frå programmeraren på VDD. Aldri begge.**
Bruk ikkje 5 V: ATtiny-en går på batteriet sine 3 V, og 5 V på UPDI-pinnen er over
grensa hans.

## Programmere

Firmwaren ligg i release-zippen (`juletre.hex`), eller byggjer du ho sjølv:

```sh
make -C firmware                      # firmware/juletre.hex
```

Linux (VPS eller Mac med avrdude):

```sh
make -C firmware flash PORT=/dev/ttyUSB0
# same som: avrdude -c serialupdi -p t414 -P /dev/ttyUSB0 -b 115200 -U flash:w:juletre.hex:i
```

Windows (avrdude.exe i PowerShell, porten står i Einingshandsamar):

```
avrdude -c serialupdi -p t414 -P COM5 -b 115200 -U flash:w:juletre.hex:i
```

avrdude skriv, les tilbake og samanliknar sjølv. «flash verified» betyr at det gjekk.
Sikringane treng ikkje endrast: firmwaren brukar standardoppsettet (intern 20 MHz
oscillator delt på 16).

WSL ser ikkje USB-einingar utan `usbipd`. Køyr heller avrdude rett i Windows.

## Etter programmering

1. Ta av programmeraren og set i batteriet, + opp.
2. Lysa skal vise 24 (datosteg). Trykk deg fram til dagens dato og vent 5 sekund.
3. Lysa blinkar (timesteg). Trykk til rett time og vent 5 sekund.
4. Alle glitrar kort: ferdig. Treet følgjer no klokka (06-10, 15-23), og eit kort trykk
   tenner det utanom.

## Når noko ikkje verkar

| Det som skjer | Sjekk |
|---|---|
| `UPDI initialisation failed` | GND kopla? Straum på kortet (batteri eller 3V3)? TX-motstanden på plass? Stiftlista heilt inntil padane? |
| Programmert, men ingen lys | Batteriet rett veg? Mål 2,8 til 3,2 V mellom VDD- og GND-padane |
| Svakt lys | Mål batteriet: ved 2,4 V lyste kortet svakt, med nytt batteri fint |
| Lysa kjem, men klokka står | Krystallen startar ikkje: sjekk lodding på Y1, C2 og C3 |
| Lyset er for sterkt eller svakt | `BASE` i `firmware/main.c`, programmer på nytt |
