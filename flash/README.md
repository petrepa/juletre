# Flashe juletrekorta med ein NodeMCU

JLC leverer ATtiny414 tom, så kvart kort må flashast éin gong over UPDI. Denne mappa
gjer det med eit vanleg NodeMCU- eller ESP32/ESP8266-devkit som programmerar, utan
UPDI-programmerar. `autoflash.sh` flashar kort etter kort utan tastetrykk. Slik vart
dei 20 korta i lot JTR2611A flasha 17.12.2026, sjå
[byggjeloggen](../builds/2026-11-JTR2611A-flashing.md).

| Fil | Kva |
|---|---|
| `juletre.hex` | Firmware v1.1.0 (commit e7a9154), byte for byte lik `…-firmware.hex` på v1.1.0-releasen |
| `juletre.hex.sha256` | Sjekksum. Skripta nektar å flashe om fila er endra |
| `flash.sh`, `flash.ps1` | Eitt kort: `./flash.sh /dev/ttyUSB0 [test]`, `.\flash.ps1 COM5 [test]` |
| `autoflash.sh`, `status/` | Mange kort på rad, med ei statusside i nettlesaren |
| `selftest.sh` | Prøvekøyrer `autoflash.sh` mot ein falsk avrdude, utan maskinvare |
| `PROMPT.md` | Prompt til Claude Code for å gjere jobben saman med deg |

## Kvifor ein NodeMCU fungerer

Ved USB-kontakten har NodeMCU-en ei USB-serie-brikke (CH340, CP2102 eller CH9102).
Ligg `EN` (ESP8266: `RST`) på GND, står ESP-en i reset og slepp pinnane sine. Då
snakkar `TX`/`RX`-pinnane rett med USB-brikka, og ho blir ein serialUPDI-adapter.
Ingenting på ESP-en blir endra, og når jumperen er borte, startar han som før. Kort
med innebygd USB og utan slik brikke (ESP32-C3/S3 «SuperMini») fungerer ikkje.

## Kopling

![Kopling NodeMCU-32S til juletrekortet](../docs/img/kopling-nodemcu.svg)

| NodeMCU | Til |
|---|---|
| `EN` (ESP8266: `RST`) | GND på NodeMCU-en, heile tida |
| `TX` | UPDI (midtre pad), direkte |
| `RX` | 4,7 kΩ til UPDI (2,2 til 10 kΩ går òg; 5,1 kΩ vart brukt) |
| `GND` | GND (høgre pad) |
| `3V3` | VDD (venstre pad) |

Pinnenamna er ESP-en sine. På `RX` er det USB-brikka som sender, og difor går
motstanden der.

**Aldri 5 V-pinnen. Aldri batteri i kortet medan 3V3 er kopla.** Juletrekortet må
liggje på stiftlista før du testar: utan kort får du `UPDI link initialization failed`.

## Eitt kort

Du treng `avrdude` 7.0 eller nyare. På Windows kan `avrdude.exe` liggje i denne mappa.

```sh
./flash.sh /dev/ttyUSB0 test    # les berre signaturen: OK betyr ATtiny414 (1E 92 22)
./flash.sh /dev/ttyUSB0         # skriv, les tilbake og samanliknar
```

WSL ser ikkje USB-portane utan `usbipd`. Bruk Windows-utgåva av avrdude, `avrdude.exe`
lagd i denne mappa, og porten sitt COM-namn.

## Mange kort: `autoflash.sh`

```sh
python3 -m http.server 8765 --bind 127.0.0.1 -d status &
./autoflash.sh COM7 0 20        # port, kor mange som er ferdige, kor mange totalt
```

Opne http://localhost:8765 og klikk **Slå på lyd** éin gong. Legg kortet mot
stiftlista. Skjermen blir gul medan kortet blir flasha og grøn med to pip når det er
ferdig. Ta då av kortet og legg på det neste.

- **Lyseblått** tyder at kortet alt har firmwaren. Det blir ikkje talt.
- **Raudt** tyder feil, nesten alltid dårleg kontakt. Lyft stiftlista og set henne på att.

Det tek om lag 12 s per kort. Skriptet stoppar etter det siste kortet, eller etter
30 minutt utan kort. Det brukar `./avrdude.exe` om fila finst, elles `avrdude` frå PATH.

## Etter flashing

Set i batteriet med + opp. Lysa viser først datoen: trykk fram til rett dag og vent
5 s. Så blinkar dei for timen: trykk fram til rett time og vent 5 s. Når alt glitrar,
er det ferdig. Kortet gløymer dato og klokke når batteriet blir teke ut.

## Når noko ikkje verkar

| Det som skjer | Sjekk |
|---|---|
| `UPDI link initialization failed` | Ligg kortet på stiftlista? `EN` på GND? GND og 3V3 kopla? Byt `TX` og `RX` viss pinnane er merkte frå USB-brikka si side |
| Feilar av og til | Hald stiftlista heilt inntil og i ro. Kortare leidningar |
| Svakt lys | Mål batteriet: ved 2,4 V lyste kortet svakt, med nytt batteri lyste det fint. Ein CR2032 skal ha 2,8 til 3,2 V |
| Porten finst ikkje | Datakabel, ikkje ladekabel. Windows: driver for CH340 eller CP210x |
| Lys, men klokka står | Krystallen: lodding på Y1, C2 og C3 |
