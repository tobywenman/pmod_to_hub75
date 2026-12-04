#!/usr/bin/env python3
"""Autoroute pmod_hub75.kicad_pcb with Freerouting (DSN -> SES), then refill zones.

Needs Java 25+ and the Freerouting jar (override with FREEROUTING_JAR).
GND is exported as a plane, so Freerouting only drops fan-out vias for it.
"""
import math
import os
import subprocess
import sys
import tempfile

import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, 'pmod_hub75.kicad_pcb')
JAR = os.environ.get('FREEROUTING_JAR',
                     os.path.expanduser('~/.local/share/freerouting/freerouting-2.6.0.jar'))

if not os.path.exists(JAR):
    sys.exit(f'Freerouting jar not found: {JAR}')

with tempfile.TemporaryDirectory() as d:
    dsn, ses = os.path.join(d, 'board.dsn'), os.path.join(d, 'board.ses')
    board = pcbnew.LoadBoard(PCB)
    for t in list(board.GetTracks()):          # start from a clean slate
        board.Remove(t)
    assert pcbnew.ExportSpecctraDSN(board, dsn)
    subprocess.run(['java', '-jar', JAR, '--gui.enabled=false', '-de', dsn, '-do', ses,
                    '-mp', '100'], check=True, cwd=d, stdout=subprocess.DEVNULL)
    assert pcbnew.ImportSpecctraSES(board, ses)
    board.Save(PCB)

def refill():
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--save-board', '-o', os.devnull,
                    PCB], check=True, stdout=subprocess.DEVNULL)


def stitch_orphan_islands():
    """Add a GND via to any top-pour island that holds GND SMD pads but has no path to the
    bottom plane (no via / through-hole GND pad inside it). Returns number of vias added."""
    board = pcbnew.LoadBoard(PCB)
    gnd = board.GetNetcodeFromNetname('GND')
    zf = next(z for z in board.Zones() if z.GetLayer() == pcbnew.F_Cu)
    zb = next(z for z in board.Zones() if z.GetLayer() == pcbnew.B_Cu)
    fpoly, bpoly = zf.GetFilledPolysList(pcbnew.F_Cu), zb.GetFilledPolysList(pcbnew.B_Cu)
    anchors = [t.GetPosition() for t in board.GetTracks()
               if t.GetClass() == 'PCB_VIA' and t.GetNetCode() == gnd]
    anchors += [p.GetPosition() for p in board.GetPads()
                if p.GetNetCode() == gnd and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    smd = [p.GetPosition() for p in board.GetPads()
           if p.GetNetCode() == gnd and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    via_d, via_drill, margin = 0.6, 0.3, 0.05
    ring = [pcbnew.VECTOR2I(int(pcbnew.FromMM((via_d / 2 + margin) * math.cos(a))),
                            int(pcbnew.FromMM((via_d / 2 + margin) * math.sin(a))))
            for a in [i * math.pi / 8 for i in range(16)]]

    def fits(pt, outline):
        return outline.PointInside(pt) and all(outline.PointInside(pt + r) for r in ring) \
            and any(all(bpoly.Outline(j).PointInside(pt + r) for r in ring) and
                    bpoly.Outline(j).PointInside(pt) for j in range(bpoly.OutlineCount()))

    added = 0
    for i in range(fpoly.OutlineCount()):
        o = fpoly.Outline(i)
        pads = [q for q in smd if o.PointInside(q)]
        if not pads or any(o.PointInside(q) for q in anchors):
            continue
        bb = o.BBox()
        step = pcbnew.FromMM(0.25)
        cands = [pcbnew.VECTOR2I(x, y)
                 for x in range(bb.GetLeft(), bb.GetRight(), step)
                 for y in range(bb.GetTop(), bb.GetBottom(), step)]
        cands.sort(key=lambda c: min((c - q).EuclideanNorm() for q in pads))  # near the pads
        spot = next((c for c in cands if fits(c, o)), None)
        if spot is None:
            sys.exit(f'could not place a stitching via for island at {pcbnew.ToMM(bb.GetX()):.1f},'
                     f'{pcbnew.ToMM(bb.GetY()):.1f} mm')
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(spot)
        v.SetWidth(pcbnew.FromMM(via_d))
        v.SetDrill(pcbnew.FromMM(via_drill))
        v.SetNetCode(gnd)
        board.Add(v)
        added += 1
    if added:
        board.Save(PCB)
    return added


refill()
for _ in range(3):
    n = stitch_orphan_islands()
    if not n:
        break
    print(f'added {n} GND stitching via(s) to isolated top-pour islands')
    refill()

tracks = list(pcbnew.LoadBoard(PCB).GetTracks())
print(f"routed: {sum(t.GetClass() == 'PCB_TRACK' for t in tracks)} track segments, "
      f"{sum(t.GetClass() == 'PCB_VIA' for t in tracks)} vias")
