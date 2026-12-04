#!/usr/bin/env python3
"""Generate pmod_hub75.kicad_pcb (placement, nets, outline, GND pours).

Footprints are linked to the schematic symbols via deterministic UUIDs, so
"Update PCB from Schematic" in KiCad works after this.
"""
import json
import os
import subprocess
import tempfile

import pcbnew
from pcbnew import VECTOR2I_MM as V

import design
import sexp
from gen_sch import uid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROJECT = 'pmod_hub75'
PCB = os.path.join(ROOT, f'{PROJECT}.kicad_pcb')
PRO = os.path.join(ROOT, f'{PROJECT}.kicad_pro')
FPDIR = '/usr/share/kicad/footprints'

# ---- placement (mm, rotation deg) -----------------------------------------
PMOD_X = 108.0
PMOD_PITCH = 22.86                 # 0.9" dual-Pmod spacing (pin 1 to pin 1)
J1_Y = 121.0                       # y of pad 1 (pad 11 = PMOD pin 1 is 12.7 above)
EDGE_L = PMOD_X - 2.54 - 3.81      # Pmod spec fig. 2: outer pin column 0.15" from edge
# Board spans exactly two Pmod ports along the host edge (spec: 0.8" module + 0.9" pitch
# = 1.7"), i.e. 0.15" beyond the first/last pin of the two headers.
EDGE_T = J1_Y - 12.7 - 3.81                    # 0.15" above PMOD A pin 1
EDGE_B = J1_Y + PMOD_PITCH + 3.81              # 0.15" below PMOD B pin 6
EDGE_R = 159.0
UX, UY = 123.0, 124.6                          # boost converter U3, between U1 and U2

PLACE = {
    'J1': (PMOD_X, J1_Y, 180),
    'J2': (PMOD_X, J1_Y + PMOD_PITCH, 180),
    'U1': (123.0, 114.6, 0),
    'U2': (123.0, 137.5, 0),
    'RN1': (134.5, 111.5, 0), 'RN2': (134.5, 117.5, 0),
    'RN3': (134.5, 134.5, 0), 'RN4': (134.5, 140.5, 0),
    'J3': (146.5, 117.0, 0),
    'JP1': (139.5, 126.0, 270),           # pad 1 (E) at top
    'R1': (114.5, 144.3, 90),
    'C2': (128.5, 106.3, 0),
    'C3': (131.0, 129.8, 0),
    # 3.3 V -> 5 V boost in the gap between the two buffers it feeds, close to the PMOD
    # 3.3 V pins. Tight loops: C4 across VIN/GND (left pins), L1 beside the L pin,
    # C1 across VOUT/GND under the chip.
    'U3': (UX, UY, 0),
    'C4': (UX - 2.9, UY, 270),            # pad 1 (+3V3) top, next to VIN
    'L1': (UX + 3.7, UY, 270),            # pad 1 (+3V3) top, pad 2 (SW) bottom
    'C1': (UX - 0.3, UY + 2.9, 180),      # pad 1 (+5V) right, next to VOUT
    'R2': (132.2, 106.3, 0),              # power LED next to C2 (already on +5V)
    'D2': (135.6, 106.3, 180),
    'H1': (155.5, 108.3, 0),
    'H2': (155.5, 143.6, 0),
}

NETCLASSES = {
    'Power': dict(pattern=['GND', '+5V', '+3V3', '/SW'], track_width=0.4, clearance=0.2),
}


def write_project():
    pro = {
        'meta': {'filename': f'{PROJECT}.kicad_pro', 'version': 3},
        'board': {'design_settings': {'rules': {
            'min_clearance': 0.15, 'min_track_width': 0.15, 'min_via_diameter': 0.5,
            'min_through_hole_diameter': 0.3, 'min_copper_edge_clearance': 0.3}}},
        'net_settings': {
            'classes': [
                {'name': 'Default', 'clearance': 0.2, 'track_width': 0.25,
                 'via_diameter': 0.6, 'via_drill': 0.3, 'priority': 2147483647},
                {'name': 'Power', 'clearance': 0.2, 'track_width': 0.4,
                 'via_diameter': 0.8, 'via_drill': 0.4, 'priority': 0},
            ],
            'netclass_patterns': [{'netclass': 'Power', 'pattern': p}
                                  for p in NETCLASSES['Power']['pattern']],
            'meta': {'version': 4},
        },
    }
    with open(PRO, 'w') as f:
        json.dump(pro, f, indent=2)


def silk(board, text, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS, justify=None):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(V(size, size))
    t.SetTextThickness(pcbnew.FromMM(max(0.15, size * 0.15)))   # JLCPCB min silk line
    t.SetTextAngleDegrees(rot)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    if justify == 'left':
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    elif justify == 'right':
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT)
    board.Add(t)


def rect(board, x0, y0, x1, y1, layer=pcbnew.Edge_Cuts, width=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(V(x0, y0))
    s.SetEnd(V(x1, y1))
    s.SetLayer(layer)
    s.SetWidth(pcbnew.FromMM(width))
    board.Add(s)


def zone(board, net, layer, inset=0.0):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetLocalClearance(pcbnew.FromMM(0.3))
    z.SetMinThickness(pcbnew.FromMM(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)   # solid SMD, relieved THT
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    z.SetThermalReliefGap(pcbnew.FromMM(0.3))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.4))
    o = z.Outline()
    o.NewOutline()
    for x, y in ((EDGE_L, EDGE_T), (EDGE_R, EDGE_T), (EDGE_R, EDGE_B), (EDGE_L, EDGE_B)):
        o.Append(V(x, y))
    z.SetZoneName(f'GND_{board.GetLayerName(layer)}')
    board.Add(z)


def read_netlist():
    """Export the schematic netlist with kicad-cli so PCB net names match exactly."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, 'n.net')
        subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr',
                        '-o', out, os.path.join(ROOT, f'{PROJECT}.kicad_sch')],
                       check=True, capture_output=True)
        t = sexp.parse(open(out).read())
    pins, comps = {}, {}
    for n in sexp.findall(sexp.find(t, 'nets'), 'net'):
        name = sexp.find(n, 'name')[1]
        for nd in sexp.findall(n, 'node'):
            pins[(sexp.find(nd, 'ref')[1], sexp.find(nd, 'pin')[1])] = name
    for c in sexp.findall(sexp.find(t, 'components'), 'comp'):
        comps[sexp.find(c, 'ref')[1]] = {k: (sexp.find(c, k) or [0, ''])[1]
                                         for k in ('datasheet', 'description')}
    return pins, comps


def main():
    write_project()
    sch_pins, sch_comps = read_netlist()
    if os.path.exists(PCB):
        os.remove(PCB)
    board = pcbnew.NewBoard(PCB)
    board.SetCopperLayerCount(2)

    nets = {}

    def net(name):
        if name not in nets:
            n = pcbnew.NETINFO_ITEM(board, name)
            board.Add(n)
            nets[name] = n
        return nets[name]

    for p in design.build():
        lib, name = p['fp'].split(':')
        fp = pcbnew.FootprintLoad(f'{FPDIR}/{lib}.pretty', name)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(p['ref'])
        fp.SetValue(p['value'])
        fp.SetPath(pcbnew.KIID_PATH(f"/{uid('sym', p['ref'])}"))
        fp.SetSheetfile(f'{PROJECT}.kicad_sch')
        fp.SetSheetname('Root')
        board.Add(fp)
        x, y, r = PLACE[p['ref']]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(r)
        # KiCad ships no STEP model for the NR-30xx footprint; use the same-size
        # (3.0 x 3.0 x 1.5 mm) Changjiang FNR3015S model so L1 shows in the 3D view.
        if name.startswith('L_Taiyo-Yuden_NR-30xx'):
            fp.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = '${KICAD10_3DMODEL_DIR}/Inductor_SMD.3dshapes/L_Changjiang_FNR3015S.step'
            fp.Add3DModel(m)
        for key in ('mpn', 'lcsc'):          # mirror the schematic sourcing fields
            if key in p:
                fp.SetField(key.upper(), p[key])
                f = fp.GetField(key.upper())
                f.SetVisible(False)
                f.SetLayer(pcbnew.F_Fab)
        info = sch_comps[p['ref']]
        fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(info['datasheet'])
        fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(info['description'])
        fp.SetBoardOnly(False)
        fp.SetExcludedFromBOM(not p.get('in_bom', True))
        for pad in fp.Pads():
            n = sch_pins.get((p['ref'], pad.GetNumber()))
            if n:
                pad.SetNet(net(n))
        fp.Reference().SetTextSize(V(0.9, 0.9))
        fp.Reference().SetTextThickness(pcbnew.FromMM(0.15))   # JLCPCB min silk line
        if p['ref'] == 'J3':     # connector GND pins: solid to the pours
            fp.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        if p['ref'].startswith('H') or p['ref'] in ('J3', 'U3', 'C4', 'C1'):  # tiny/crowded
            fp.Reference().SetVisible(False)

    # outline + pours
    rect(board, EDGE_L, EDGE_T, EDGE_R, EDGE_B)
    zone(board, net(sch_pins[('C1', '2')]), pcbnew.F_Cu)
    zone(board, net(sch_pins[('C1', '2')]), pcbnew.B_Cu)

    # silkscreen
    for ref, label in (('J1', 'PMOD A'), ('J2', 'PMOD B')):
        x, y, _ = PLACE[ref]
        top = y - 12.7
        silk(board, label, x + 6.0, top + 6.35, 1.0, rot=90)
        silk(board, '1', x + 1.6, top, 0.8, justify='left')
        silk(board, 'GND', x + 1.6, y - 2.54, 0.8, justify='left')
        silk(board, '3V3', x + 1.6, y, 0.8, justify='left')
    jx3, jy3, _ = PLACE['J3']
    silk(board, 'HUB75', jx3 + 1.27, jy3 - 6.6, 1.0)
    silk(board, 'E', PLACE['JP1'][0] - 1.6, PLACE['JP1'][1] - 1.3, 0.8, justify='right')
    silk(board, 'GND', PLACE['JP1'][0] - 1.6, PLACE['JP1'][1] + 1.3, 0.8, justify='right')
    silk(board, 'P8', PLACE['JP1'][0] - 1.6, PLACE['JP1'][1], 0.8, justify='right')
    cx = (EDGE_L + EDGE_R) / 2
    silk(board, 'PMOD > HUB75', cx, (EDGE_T + EDGE_B) / 2, 1.5, layer=pcbnew.B_SilkS)
    silk(board, 'rev 3', cx, (EDGE_T + EDGE_B) / 2 + 3.0, 1.0, layer=pcbnew.B_SilkS)
    silk(board, 'Toby Wenman 2026', cx, (EDGE_T + EDGE_B) / 2 + 6.0, 1.0, layer=pcbnew.B_SilkS)

    # Zones are filled afterwards by `kicad-cli pcb drc --refill-zones` (see make.sh)
    board.Save(PCB)
    print(f'wrote {PCB}: {len(list(board.GetFootprints()))} footprints, '
          f'{EDGE_R - EDGE_L:.1f} x {EDGE_B - EDGE_T:.1f} mm')


if __name__ == '__main__':
    main()
