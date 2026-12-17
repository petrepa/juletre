# Flashing

Kvart kort må flashast éin gong. Har du ingen UPDI-programmerar, går ein NodeMCU
(ESP32 eller ESP8266 med CH340 eller CP2102) fint. Når `EN` ligg på GND, står ESP-en i
reset, og USB-brikka blir ein serieadapter.

![Kopling](kopling.svg)

- `TX` går rett til UPDI, og `RX` går gjennom 4,7 kΩ til UPDI (2,2 til 10 kΩ går òg).
  `GND` går til GND, og `3V3` til VDD.
- **Aldri 5 V.** Ta ut batteriet medan 3V3 er kopla.

Eitt kort (avrdude 7 eller nyare):

```sh
./flash.sh /dev/ttyUSB0          # Windows: .\flash.ps1 COM7
```

Mange kort, med statusside og lyd:

```sh
python3 -m http.server 8765 --bind 127.0.0.1 -d status &
./autoflash.sh COM7 0 20         # port, ferdige, totalt
```

Opne http://localhost:8765 og slå på lyden. Byt kort når skjermen blir grøn. På WSL
legg du `avrdude.exe` i denne mappa.

`juletre.hex` er v1.1.0 frå releasen. Får du `UPDI link initialization failed`, sjekk
at stiftlista ligg heilt inntil padane. Lyser kortet svakt, prøv eit nytt batteri.
