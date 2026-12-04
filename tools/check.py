#!/usr/bin/env python3
"""Verify the schematic netlist (as KiCad sees it) matches design.py exactly."""
import sys
import design
from gen_pcb import read_netlist

pins, _ = read_netlist()
bad = 0
for p in design.build():
    for pad, net in p['nets'].items():
        got = pins.get((p['ref'], pad), '').lstrip('/')
        if net is None:
            if got and not got.startswith('unconnected'):
                print(f"{p['ref']}.{pad}: expected NC, got {got}"); bad += 1
        elif got != net:
            print(f"{p['ref']}.{pad}: expected {net}, got {got or 'nothing'}"); bad += 1
nets = {}
for k, v in pins.items():
    nets.setdefault(v, []).append(k)
single = [n for n, v in nets.items() if len(v) == 1 and not n.startswith('unconnected')]
print(f'{bad} mismatches, {len(nets)} nets, single-pin nets: {single or "none"}')
print('GND pins:', len(nets.get('GND', [])), '| +5V pins:', len(nets.get('+5V', [])),
      '| +3V3 pins:', len(nets.get('+3V3', [])))
sys.exit(1 if bad or single else 0)
