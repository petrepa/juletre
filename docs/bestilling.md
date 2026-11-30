# Bestilling hos JLCPCB

Last opp filene frå GitHub-releasen (v1.1.0), ikkje frå `out/`. Lagerstatus vart sjekka
2026-11-30: sjekk på nytt same dag som du bestiller.

## 1. Kortet

Last opp `juletre-v1.1.0-…-GERBERS.zip`. Sjekk at JLC finn **91,0 x 99,0 mm** og **2 lag**.

| Val | Set til |
|---|---|
| Base material | FR-4 |
| Layers | 2 |
| Dimension | 91 x 99 mm (frå fila) |
| PCB Qty | 10 |
| Product type | Industrial/Consumer electronics |
| Different design | 1 |
| Delivery format | Single PCB |
| PCB thickness | 1.6 mm |
| PCB color | Green |
| Silkscreen | White |
| Surface finish | HASL (with lead) eller LeadFree HASL, det som er billegast |
| Outer copper weight | 1 oz |
| Via covering | **Tented** |
| Mark on PCB | **Remove Mark** (ingen ordrenummer på kortet) |
| Resten | standard |

## 2. Montering (PCB Assembly)

| Val | Set til |
|---|---|
| PCBA type | **Economic** (Standard krev kantskinner og gjer kortet 101 x 99 mm) |
| Assembly side | **Top side** |
| PCBA Qty | 10 |
| Tooling holes | Added by JLCPCB |
| Confirm Parts Placement | **Yes** (gratis: JLC-ingeniørar sjekkar polaritet før produksjon) |

Last opp `…-BOM.csv` og `…-CPL.csv`. Ved BOM-steget skal alle 7 linjene finnast:

| LCSC | Del | Antal per kort | Type |
|---|---|---|---|
| C965810 | XL-1608WWC-06, varmkvit LED 0603 | 24 | extended |
| C189365 | ATTINY414-SSNR | 1 | extended |
| C48615 | Q13FC13500002, 32,768 kHz krystall 7 pF | 1 | extended |
| C1679 | 0603CG6R8C500NT, 6,8 pF C0G (lastkondensatorar til krystallen) | 2 | extended |
| C23140 | 33 Ω 0603 | 6 | basic |
| C14663 | 100 nF 0603 | 1 | basic |
| C318884 | TS-1187A-B-A-B knapp | 1 | basic |

Batteriholdaren (BT1) er ikkje med: han sit bak og blir lodda for hand.

### Placeringsførehandsvisinga: sjekk før du betaler

- **LED-ane:** katodemerket (det grøne merket på LED-en) skal vere på **venstre** ende av
  kvar LED, sett frå framsida. Alle LED-ane står same veg, så står éin feil, står alle
  feil: snu alle 180° i førehandsvisinga.
- **U1 (ATtiny):** pinne 1 (prikken) oppe til venstre, ved kondensatoren C1.
- **Y1, SW1, C2, C3:** ikkje polariserte.

## 3. Kjøp samtidig (frå LCSC, eller "Parts" hos JLC i same handlekorg)

| Del | Antal | Kvifor |
|---|---|---|
| **C22363833** Lian Xin CR2032-BS-6 batteriholdar (LCSC) | 20 | 15 + reserve, loddast bak for hand. Q&J C70377 finst ikkje hos LCSC. Mål kva tapp som er + med eit batteri i før du loddar: databladet seier det ikkje |
| CR2032-batteri | 10 eller fleire | eitt per tre, pluss til testing |
| UPDI-programmerar (Adafruit UPDI Friend) | 1 | sjå `docs/programmering.md`, eller USB-serie 3,3 V + 4,7 kΩ |

## 4. Ved betaling

- Bruk kupongane JLC tilbyr (skjemaet viste «Save $30» og «Save $20»).
- Product Description for tollen: noko sant og enkelt, til dømes «Others» → «LED Christmas ornament, assembled PCB».

## 5. Etter bestilling

Fyll inn ordrenummer, pris og frakt i `builds/2026-11-JTR2611A.yaml` same dag.
