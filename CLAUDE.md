# juletre

PCB method, KiCad traps and JLCPCB ordering: `~/src/pcb-playbook` (read its AGENTS.md first).

- Model A: `tools/build.py` is the source of `juletre.kicad_pcb` and `firmware/leds.h`.
  Change the numbers in the script, never the board file. `make check` must pass
  (`tools/check.py` and DRC with all severities: 0 errors, 0 warnings, 0 unconnected).
- Made with KiCad 9.0.8 (Linux, apt). Do not open and save in KiCad 10 and then run the
  script again with 9: 9 cannot read a 10 file.
- Deliberate things that look like mistakes:
  - The back silk is decoration (drawing, greeting), not inverted labels.
  - `+`/`-` beside the battery pads are plain silk: they must be readable next to a
    part soldered by hand.
  - The LED tracks are drawn by `tools/router.py` on a 0.5 mm grid, so they look
    like an autorouter's, with 45 degree corners cut where the grid allows. Change
    `SEED` to get another LED layout; the routing follows.
  - BT1 is on the back but not in the JLC files: soldered by hand (Economic assembly
    is one face).
  - `JLCJLCJLCJLC` under the battery holder is where JLC puts its order number.
- The drawing on the back is traced from the PDF (`tools/trace_art.sh`), not converted
  from its paths: the paths fill wrongly once converted.
