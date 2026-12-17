#!/usr/bin/env sh
# Bruk: ./flash.sh <port> [test]
#   ./flash.sh /dev/ttyUSB0 test   -> les berre signaturen
#   ./flash.sh /dev/ttyUSB0        -> flashar juletre.hex
set -u
PORT="${1:?Bruk: ./flash.sh <port> [test]}"
MODE="${2:-flash}"
cd "$(dirname "$0")"
command -v avrdude >/dev/null || { echo "Fann ikkje avrdude. Sjå LESMEG.md"; exit 1; }
if [ "$MODE" != test ] && command -v sha256sum >/dev/null; then
  sha256sum -c juletre.hex.sha256 || { echo "juletre.hex er endra eller øydelagd"; exit 1; }
fi
for BAUD in 115200 57600; do
  echo "== $BAUD baud =="
  if [ "$MODE" = test ]; then
    avrdude -c serialupdi -p t414 -P "$PORT" -b "$BAUD" && exit 0
  else
    avrdude -c serialupdi -p t414 -P "$PORT" -b "$BAUD" -U flash:w:juletre.hex:i && exit 0
  fi
done
echo "Mislukka. Sjå «Når noko ikkje verkar» i LESMEG.md (byt TX/RX først)."
exit 1
