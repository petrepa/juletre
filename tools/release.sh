#!/bin/sh
# Build the order files for a tag, from that tag's committed board, never a working tree.
#
#   tools/release.sh v1.0.0
#
# Exports from the committed juletre.kicad_pcb (no rebuild: the router gives tracks new
# UUIDs on every run), with REV_ETCH set from the tag, so the board says "REV 1.0".
# Output: out/release/<tag>/
set -eu
TAG=$1
cd "$(dirname "$0")/.."
git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || { echo "no tag $TAG" >&2; exit 1; }
SHA=$(git rev-list -n1 "$TAG" | cut -c1-7)
DATE=$(git log -1 --format=%cd --date=format:%Y%m%d "$TAG")
REV=$(echo "$TAG" | sed -E 's/^v([0-9]+)\.([0-9]+).*/\1.\2/')
NAME="juletre-$TAG-$DATE-$SHA"
OUT="$PWD/out/release/$TAG"
WT=$(mktemp -d)
git worktree add -q --detach "$WT" "$TAG"
trap 'git worktree remove --force "$WT"' EXIT
rm -rf "$OUT" && mkdir -p "$OUT/gerbers"
(
  cd "$WT"
  kicad-cli pcb drc --severity-all --exit-code-violations -D REV_ETCH="$REV" -o "$OUT/drc.rpt" juletre.kicad_pcb
  python3 tools/check.py > "$OUT/check.txt"
  kicad-cli pcb export gerbers -D REV_ETCH="$REV" --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts -o "$OUT/gerbers" juletre.kicad_pcb >/dev/null
  kicad-cli pcb export drill -o "$OUT/gerbers" juletre.kicad_pcb >/dev/null
  python3 tools/jlc.py >/dev/null
  cp out/jlc/bom.csv "$OUT/$NAME-BOM.csv"
  cp out/jlc/cpl.csv "$OUT/$NAME-CPL.csv"
  make -s -C firmware >/dev/null
  cp firmware/juletre.hex "$OUT/$NAME-firmware.hex"
)
(cd "$OUT/gerbers" && python3 -m zipfile -c "../$NAME-GERBERS.zip" *)
echo "$OUT:"
ls -1 "$OUT"
