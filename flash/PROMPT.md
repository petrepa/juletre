Hjelp meg å programmere juletrekorta mine. Eg har klona juletre-repoet her på maskina.
Les `flash/README.md` heilt før du gjer noko.

Kontekst:
- Korta er ein PCB-juletre-ornament eg har designa: ATtiny414, 24 LED-ar, CR2032 på
  baksida, 32,768 kHz krystall. JLCPCB leverer ATtiny-en tom, så kvart kort må
  flashast éin gong over UPDI. 20 kort.
- Programmeringspadane er tre runde padar nedst på stammen, framme: VDD, UPDI, GND
  (frå venstre, 2,54 mm). Ingen merking på kortet. Sjå `docs/img/programmering.png`.
- Eg har ingen UPDI-programmerar. Eg brukar ein NodeMCU (ESP32 eller ESP8266-devkit med
  CP2102/CH340-brikke) som serialUPDI-adapter: `EN`/`RST` til GND held ESP-en i reset,
  `TX` direkte til UPDI, `RX` gjennom 4,7 kΩ til UPDI, GND til GND, 3V3 til VDD berre
  utan batteri. Detaljane står i `flash/README.md`.
- `juletre.hex` er ferdig bygd firmware (v1.1.0, commit e7a9154), sjekksum i
  `juletre.hex.sha256`. Ikkje bygg på nytt eller endre noko i firmwaren med mindre eg
  ber om det. Sikringane skal ikkje røyrast.

Det eg vil at du gjer:
1. Finn ut kva OS dette er, sjekk at `avrdude` 7.0+ finst (installer om eg seier ja),
   og finn porten til NodeMCU-en (helst ved å samanlikne lista før og etter at eg
   pluggar han i).
2. Gå gjennom koplinga med meg steg for steg før noko blir køyrt. Spør kva brikke
   NodeMCU-en har om det er uklart.
3. Køyr `flash.sh <port> test` (eller `flash.ps1 <port> test` på Windows) og sjekk at
   signaturen er `1E 92 22`. Feilar det: byt TX/RX først, så gå gjennom feiltabellen.
4. Flash første kortet og vent til eg har sett i batteriet og sett at det lyser, før
   vi gjer resten. Resten med `autoflash.sh` og statussida, så eg berre byter kort.
5. Til slutt: gi meg ei kort oppsummering til byggjeloggen (`programmed_with`):
   NodeMCU-type og brikke, baudrate som fungerte, firmware-fil og commit, kor mange
   kort som vart flasha og om nokon feila.

Viktig:
- Aldri 5 V til kortet. Aldri batteri i og 3V3 kopla samstundes.
- Ikkje skriv noko til ESP-en sin eigen flash; han skal berre stå i reset.
- Skriv til meg på nynorsk.
