#!/usr/bin/env bash
# Dry run of autoflash.sh against a fake avrdude, no hardware: a blank board is
# flashed, an already flashed one is skipped, the run stops after the last board.
#   flash/selftest.sh
set -eu
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cd "$(dirname "$0")"
mkdir "$T/status"; cp autoflash.sh juletre.hex juletre.hex.sha256 "$T/"
cat >"$T/avrdude.exe" <<'FAKE'
#!/usr/bin/env bash
b=$(cat "$(dirname "$0")/board")          # none, blank or flashed
case "$*" in
  *signature*) [ "$b" != none ] && echo "0x1e,0x92,0x22" && exit 0; sleep 3; exit 1;;
  *flash:v*) [ "$b" = flashed ];;
  *flash:w*) echo flashed >"$(dirname "$0")/board"; echo "2246 bytes of flash verified";;
esac
FAKE
chmod +x "$T/avrdude.exe"; echo blank >"$T/board"
# board 1 blank, taken off, board 1 put back, taken off, board 2 blank
( sleep 6; echo none >"$T/board"; sleep 5; echo flashed >"$T/board"
  sleep 5; echo none >"$T/board"; sleep 5; echo blank >"$T/board" ) &
out=$(timeout 60 bash "$T/autoflash.sh" FAKE 0 2)
echo "$out"
[ "$(grep -c '^OK' <<<"$out")" = 2 ] && grep -q '^ALLEREIE' <<<"$out" && grep -q '^SLUTT.*nye: 2, allereie: 1, feil: 0' <<<"$out"
echo "selftest ok"
