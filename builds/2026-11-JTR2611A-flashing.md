# Flashing, lot JTR2611A, 17.12.2026

**Resultat:** alle 20 korta vart flasha og verifiserte med v1.1.0, og ingen feila.
Kort 1 er sett lyse med batteri i.

Loggen er skriven av Claude (Claude Code) ut frå køyringane i økta. Batterispenninga,
padrekkjefølgja og talet på kort er stadfesta av Peter. Alt anna er lese ut frå
avrdude-utskrifta og `firmware/main.c`. Kortnumra under fylgjer rekkjefølgja dei vart
flasha i, for korta har ikkje eigne serienummer.

## Oppsett

| | |
|---|---|
| Programmerar | NodeMCU-32S (ESP32, CH340) som serialUPDI, ESP32 halden i reset (`EN` til GND). Sjå [flash/](../flash/README.md) |
| Kopling | `TX` direkte til UPDI, `RX` gjennom 5,1 kΩ til UPDI, `3V3` til VDD, batteriet ute |
| Verktøy | avrdude 8.3, Windows x64 (`avrdude-v8.3-windows-x64.zip`, sha256 sjekka mot GitHub-releasen), `-c serialupdi -p t414 -b 115200`, COM7 |
| Maskin | Windows med WSL2. WSL ser ikkje USB-portane, så avrdude køyrde i Windows |
| Firmware | `juletre.hex` v1.1.0, commit e7a9154, sha256 `97829fb7…90628526`. Byte for byte lik `juletre-v1.1.0-20261130-e7a9154-firmware.hex` på releasen. Ikkje bygd på nytt |
| Sikringar | Ikkje rørte |

## Gang

1. **Signatur:** svaret var `1E 92 22` (ATtiny414) på 115200 baud. Det første forsøket
   feila med `UPDI link initialization failed`, for kortet var ikkje lagt på stiftlista.
2. **Kort 1–8:** flasha ein for ein med `flash/flash.ps1 COM7`. Kort 2 feila éin gong
   på grunn av dårleg kontakt, og det gjekk ved neste forsøk.
3. **Kort 9–20:** flasha med [`flash/autoflash.sh`](../flash/autoflash.sh) og ei
   statusside i nettlesaren, så Peter berre bytte kort. Først gav skriptet lyd frå
   bakgrunnen, men den nådde ikkje høgtalarane, så lyden vart flytta til statussida.
   Grensa for å sjå etter kort vart sett ned frå 3,3 s til 2 s. Etter det tok kvart kort
   om lag 12 s.

| Kort | Tid | Korleis |
|---|---|---|
| 1–8 | ikkje loggført | `flash.ps1`, eitt om gongen |
| 9, 10 | 16:00:27, 16:00:59 | `autoflash.sh` |
| 11 | 16:06:05 | `autoflash.sh` |
| 12–20 | 16:07:39 til 16:09:38 | `autoflash.sh` med 2 s-grense |

Alle fekk 2246 byte skrivne, lesne tilbake og verifiserte. `autoflash.sh` fann ingen kort
som alt hadde firmwaren.

## Observasjonar

- **Kort 1, med batteri:** firmwaren køyrer, lysa kjem, og knappen verkar.
- **Lysstyrke:** med ein CR2032 på 2,4 V (målt) lyste kortet svakt. Med nytt batteri
  lyser det fint. Lysdiodane treng om lag 2,6 V, og kompenseringa i firmwaren tek
  berre igjen opp til 3x.
- **Glitringa:** ho vart oppfatta som intens blinking. Ifølgje `main.c` hoppar den
  nyaste lysdioden til full styrke (`SPARK 255`) om lag 2 gonger i sekundet
  (`NEW_CHANCE 10`), og «ferdig»-signalet er 2 s med tilfeldig blink, 50 gonger i
  sekundet. Ingenting er endra i v1.1.0. Ei rolegare glitring krev ein ny versjon.
- **Dato og klokke:** dei går tapt når batteriet blir teke ut, fordi dei berre ligg i
  RAM. Det er slik firmwaren er laga.
- **Teljinga:** `autoflash.sh` tel vellukka flashingar. Byter ein kort svært fort, kan
  eit kort i teorien bli talt to gonger. Ei fysisk teljing stadfestar talet.

## Står att

- Test kort 2–20 med batteri.
- Sjekk over nokre dagar at klokka går rett, og mål avviket (`XTAL_PPM`).
