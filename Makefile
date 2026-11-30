# Juletre. Model A: tools/build.py writes the board; edits in the GUI are lost.
PCB := juletre.kicad_pcb
OUT := out

.PHONY: all board check fab render site firmware clean

all: check

board:
	python3 tools/make_lib.py
	python3 tools/build.py

check: board
	python3 tools/check.py
	kicad-cli pcb drc --severity-all --exit-code-violations -o $(OUT)/drc.rpt $(PCB)

fab: check firmware
	rm -rf $(OUT)/gerbers && mkdir -p $(OUT)/gerbers
	kicad-cli pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts -o $(OUT)/gerbers $(PCB)
	kicad-cli pcb export drill -o $(OUT)/gerbers $(PCB)
	python3 tools/jlc.py
	cd $(OUT) && python3 -m zipfile -c juletre-$${REV_ETCH:-DEV}-GERBERS.zip gerbers/
	@echo "upload $(OUT)/juletre-*-GERBERS.zip, $(OUT)/jlc/bom.csv, $(OUT)/jlc/cpl.csv"

render: board
	mkdir -p docs/render
	kicad-cli pcb render --side top --quality high --background opaque -w 1200 -h 1300 --zoom 0.92 -o docs/render/front.png $(PCB)
	kicad-cli pcb render --side bottom --quality high --background opaque -w 1200 -h 1300 --zoom 0.92 -o docs/render/back.png $(PCB)
	python3 tools/lit_preview.py

site: board
	python3 tools/site_assets.py

firmware:
	$(MAKE) -C firmware

clean:
	rm -rf $(OUT)
	$(MAKE) -C firmware clean
