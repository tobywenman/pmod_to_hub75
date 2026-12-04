#!/usr/bin/env python3
"""Generate JLCPCB fabrication + assembly files into ../jlcpcb/.

  pmod_hub75_gerbers.zip  - Gerbers + Excellon drill (upload on the PCB order page)
  pmod_hub75_bom.csv      - Comment, Designator, Footprint, LCSC Part #
  pmod_hub75_cpl.csv      - Designator, Mid X, Mid Y, Layer, Rotation (top side only)

Rotations are KiCad's footprint orientations plus the per-package corrections in ROT_FIX
(JLCPCB's part models use a different zero orientation for some packages). Still check
every part in JLCPCB's placement preview before confirming (see jlcpcb/README.md).
"""
import csv
import os
import re
import subprocess
import tempfile
import zipfile
from collections import OrderedDict

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, 'pmod_hub75.kicad_pcb')
OUT = os.path.join(ROOT, 'jlcpcb')
NAME = 'pmod_hub75'
LAYERS = 'F.Cu,B.Cu,F.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts'

# Degrees added to KiCad's rotation (CCW positive), matched against the footprint name.
# Derived from JLCPCB's placement preview for this board (Dec 2026).
ROT_FIX = [
    (r'^TSSOP-', -90),                              # U1, U2: preview had pin 1 bottom-left
    (r'^R_Array_Convex_', -90),                     # RN1-RN4
    (r'^IDC-Header_', -90),                         # J3: preview had key on bottom edge
    (r'^PinHeader_2x\d+_P2\.54mm_Horizontal', 90),  # J1, J2: preview had pins pointing up
    (r'^Texas_R-PDSO-G6', 180),                     # U3 (SC-70-6): preview pin 1 bottom-right
    (r'^LED_0603_', 180),                           # D2: preview pin 1 (cathode) on wrong end
]


def rot_fix(fpname):
    return next((d for pat, d in ROT_FIX if re.match(pat, fpname)), 0)


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def gerbers():
    with tempfile.TemporaryDirectory() as d:
        run('kicad-cli', 'pcb', 'export', 'gerbers', '--layers', LAYERS, '--no-x2',
            '--no-netlist', '--subtract-soldermask', '-o', d + '/', PCB)
        run('kicad-cli', 'pcb', 'export', 'drill', '--format', 'excellon', '--excellon-units',
            'mm', '--drill-origin', 'absolute', '--excellon-zeros-format', 'decimal',
            '--excellon-oval-format', 'alternate', '--excellon-separate-th', '-o', d + '/', PCB)
        files = sorted(os.listdir(d))
        path = os.path.join(OUT, f'{NAME}_gerbers.zip')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(os.path.join(d, f), f)
    return path, files


def assembly():
    board = pcbnew.LoadBoard(PCB)
    groups = OrderedDict()
    cpl = []
    missing = []
    for fp in sorted(board.GetFootprints(), key=lambda f: (f.GetReference()[0], len(f.GetReference()), f.GetReference())):
        ref = fp.GetReference()
        if fp.IsExcludedFromBOM() or fp.IsDNP():
            continue
        lcsc = fp.GetFieldText('LCSC') if fp.HasField('LCSC') else ''
        if not lcsc:
            missing.append(ref)
        fpname = fp.GetFPID().GetLibItemName().wx_str()
        key = (fp.GetValue(), fpname, lcsc)
        groups.setdefault(key, []).append(ref)
        # JLCPCB places parts by their centre; KiCad's origin is pin 1 on the connectors.
        # Use the centre of the pads' bounding box (same as the origin for SMD parts).
        xs, ys = [], []
        for pad in fp.Pads():
            pb = pad.GetBoundingBox()
            xs += [pb.GetLeft(), pb.GetRight()]
            ys += [pb.GetTop(), pb.GetBottom()]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        cpl.append([ref, f'{pcbnew.ToMM(cx):.4f}mm', f'{-pcbnew.ToMM(cy):.4f}mm',
                    'Top' if fp.GetLayer() == pcbnew.F_Cu else 'Bottom',
                    f'{(fp.GetOrientationDegrees() + rot_fix(fpname)) % 360:g}'])
    bom_path = os.path.join(OUT, f'{NAME}_bom.csv')
    with open(bom_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
        for (value, fpname, lcsc), refs in groups.items():
            w.writerow([value, ','.join(refs), fpname, lcsc])
    cpl_path = os.path.join(OUT, f'{NAME}_cpl.csv')
    with open(cpl_path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
        w.writerows(cpl)
    return bom_path, cpl_path, len(groups), len(cpl), missing


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            if f.startswith(NAME + '_'):
                os.remove(os.path.join(OUT, f))
    os.makedirs(OUT, exist_ok=True)
    z, files = gerbers()
    bom, cpl, nlines, nparts, missing = assembly()
    print(f'{os.path.relpath(z, ROOT)}: {len(files)} files ({", ".join(files)})')
    print(f'{os.path.relpath(bom, ROOT)}: {nlines} lines | {os.path.relpath(cpl, ROOT)}: {nparts} parts')
    if missing:
        raise SystemExit(f'parts without an LCSC code: {", ".join(missing)}')


if __name__ == '__main__':
    main()
