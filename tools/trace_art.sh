#!/bin/sh
# Trace art/teikning.pdf to art/teikning.geojson (filled polygons, 1200 dpi pixels, y up).
# The PDF's own paths are not used: they overlap in ways that fill wrongly once
# converted, so the page is rendered exactly as a viewer shows it and traced.
# Needs poppler-utils and potrace.
set -e
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
pdftoppm -r 1200 -mono art/teikning.pdf "$tmp/p"
potrace -b geojson -a 1.0 -O 0.5 -t 4 "$tmp"/p-1.pbm -o art/teikning.geojson
rm -rf "$tmp"
