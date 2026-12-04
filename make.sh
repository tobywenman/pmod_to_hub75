#!/bin/sh
# Regenerate schematic + PCB from tools/design.py, autoroute, and verify.
# WARNING: overwrites pmod_hub75.kicad_sch and pmod_hub75.kicad_pcb (including any manual routing).
set -e
cd "$(dirname "$0")/tools"
python3 gen_sch.py
python3 gen_pcb.py
python3 check.py
python3 route.py
kicad-cli pcb drc --schematic-parity --severity-error --exit-code-violations -o /dev/null ../pmod_hub75.kicad_pcb
echo "DRC: no errors"
python3 jlc.py
