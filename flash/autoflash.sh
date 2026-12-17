#!/usr/bin/env bash
# Flash a batch of boards without touching the keyboard: put a board on the pads,
# wait for the beep, take it off, put on the next.
#
#   ./autoflash.sh COM7 0 20      # port, boards already done, boards in total
#
# For each board: wait until an ATtiny414 answers on the pads, skip it if it already
# holds juletre.hex, otherwise write and verify, then wait until it is taken off.
# Stops after the last board, or after 30 minutes without one.
#
# State goes to status/ for the browser page (colours and sounds):
#   python3 -m http.server 8765 --bind 127.0.0.1 -d status
#
# Uses ./avrdude.exe beside this script if it is there (WSL: Windows sees the USB
# port, WSL does not), else avrdude from PATH. Needs GNU timeout (coreutils).
set -u
cd "$(dirname "$0")"
PORT=${1:?Bruk: ./autoflash.sh <port> [ferdige] [totalt]}
DONE=${2:-0}
TOTAL=${3:-20}
UI=status
IDLE_MAX=${IDLE_MAX:-1800}   # seconds without a board before it stops
if [ -x ./avrdude.exe ]; then AVRDUDE=./avrdude.exe; else AVRDUDE=avrdude; fi
AVR=("$AVRDUDE" -c serialupdi -p t414 -P "$PORT" -b 115200)
new=0; old=0; fail=0

ts() { date +%H:%M:%S; }
st() {  # state (wait, busy, ok, old, fail, end), message
  printf '{"state":"%s","msg":"%s","done":%d,"total":%d,"t":"%s"}\n' \
    "$1" "$2" $((DONE + new)) "$TOTAL" "$(ts)$RANDOM" >"$UI/status.tmp"
  mv "$UI/status.tmp" "$UI/status.json"
}
log() { echo "$1 $(ts) $2"; echo "$(ts)  $2" >>"$UI/log.txt"; }
# A probe without a board takes avrdude 3.3 s to give up. Cut at 2 s, a new board is
# noticed sooner; a probe with a board finished inside 2 s on all 9 boards it met.
present() { timeout -k 0.5 2 "${AVR[@]}" -U signature:r:-:h 2>&1 | tr -d '\r' | grep -qi '0x1e,0x92,0x22'; }

sha256sum -c juletre.hex.sha256 >/dev/null || { st end "juletre.hex stemmer ikkje med sha256"; echo "HEX FEIL"; exit 1; }
log KLAR "klar på $PORT, $DONE av $TOTAL var ferdige"
st wait "Batteriet ute, stiftlista mot padane"
while :; do
  idle=$SECONDS
  until present; do
    if (( SECONDS - idle > IDLE_MAX )); then
      st end "Ingen kort på 30 min"
      log SLUTT "ingen kort på 30 min. nye: $new, allereie: $old, feil: $fail"
      exit 0
    fi
  done
  st busy "Kort funne"
  if "${AVR[@]}" -U flash:v:juletre.hex:i >/dev/null 2>&1; then
    old=$((old + 1))
    st old "Kortet har alt firmwaren, ikkje talt"
    log ALLEREIE "kortet hadde alt firmwaren (ikkje talt)"
  elif "${AVR[@]}" -U flash:w:juletre.hex:i >"$UI/last.log" 2>&1 && grep -q 'bytes of flash verified' "$UI/last.log"; then
    new=$((new + 1))
    st ok "Kort $((DONE + new)) flasha og verifisert"
    log OK "kort $((DONE + new)) flasha og verifisert"
    if (( DONE + new >= TOTAL )); then
      sleep 2
      st end "Alle $TOTAL kort er flasha"
      log SLUTT "alle $TOTAL ferdige. nye: $new, allereie: $old, feil: $fail"
      exit 0
    fi
  else
    fail=$((fail + 1))
    err=$(tr -d '\r"' <"$UI/last.log" | grep -m1 -i error)
    st fail "$err"
    log FEIL "feil: $err"
  fi
  until ! present; do :; done
  st wait "Batteriet ute, stiftlista mot padane"
done
