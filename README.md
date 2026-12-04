# PMOD to HUB75 adapter

Plugs into two adjacent 12-pin Pmod ports (designed for the Digilent Arty A7) and drives a
HUB75 RGB LED matrix panel.

![3D render of the PMOD to HUB75 adapter](images/board_3d.png)

| Top | Bottom |
|---|---|
| ![Top view](images/board_top.png) | ![Bottom view](images/board_bottom.png) |

- 14 signals (R1 G1 B1 R2 G2 B2, A-E, CLK, LAT, OE) buffered 3.3 V -> 5 V by two
  SN74AHCT245 (TSSOP-20), with 33R series termination on every line.
- On-board TPS61222 boost makes 5 V for the buffers from the Pmod 3.3 V.
  **The panel still needs its own 5 V supply**; board and panel share ground via the ribbon.
- JP1 selects HUB75 pin 8 = E (default, 64-row panels) or GND (some 32-row panels).
- R1 pulls OE high so the panel stays blank while the FPGA is unconfigured.
- 57.4 x 43.2 mm, 2 layers; fits within two Pmod ports per the Digilent Pmod spec 1.2.0.

## Pin mapping

| PMOD A (J1) | Signal | PMOD B (J2) | Signal |
|---|---|---|---|
| 1 | R1 | 1 | A |
| 2 | G1 | 2 | B |
| 3 | B1 | 3 | C |
| 4 | CLK | 4 | D |
| 7 | R2 | 7 | E |
| 8 | G2 | 8 | OE |
| 9 | B2 | 9 | (unused) |
| 10 | LAT | 10 | (unused) |

## Layout

| Path | What |
|---|---|
| `pmod_hub75.kicad_*` | KiCad 10 project (schematic + routed PCB) |
| `tools/design.py` | Single source of truth: parts, nets, pin mapping, LCSC codes |
| `tools/gen_sch.py`, `gen_pcb.py` | Generate schematic and placed PCB from `design.py` |
| `tools/route.py` | Autoroute with Freerouting, refill zones, stitch isolated GND islands |
| `tools/check.py` | Verify KiCad's netlist matches `design.py` |
| `tools/jlc.py` | JLCPCB Gerbers/drill zip, BOM and CPL (with rotation/position fixes) |
| `tools/render_images.sh` | Re-render the README images in `images/` |
| `jlcpcb/` | Generated JLCPCB order files + ordering notes |
| `docs/` | Local copy of the Digilent Pmod interface spec (not in git; get it from digilent.com) |

## Rebuilding

```sh
./make.sh
```

Regenerates schematic and PCB, autoroutes, runs DRC (fails on any error) and writes the
JLCPCB files. **It overwrites both KiCad files, including any manual edits.**

Needs KiCad 10 (`kicad-cli` + `pcbnew` Python module), Java 25+, and the Freerouting jar
at `~/.local/share/freerouting/freerouting-2.6.0.jar` (or set `FREEROUTING_JAR`).

## License

MIT, covering the hardware design files, generated outputs and scripts. See [LICENSE](LICENSE).

Toby Wenman, 2026
