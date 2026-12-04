#!/usr/bin/env python3
"""Generate pmod_hub75.kicad_sch from design.py (label-per-pin style)."""
import copy
import math
import os
import sys
import uuid

import sexp
from sexp import Sym, find, findall
import design

LIBDIR = '/usr/share/kicad/symbols'
PROJECT = 'pmod_hub75'
OUT = os.path.join(os.path.dirname(__file__), '..', f'{PROJECT}.kicad_sch')
ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, 'pmod_hub75/root'))
POWER_NETS = {'GND': 'power:GND', '+5V': 'power:+5V', '+3V3': 'power:+3V3'}
STUB = 2.54


def uid(*key):
    """Deterministic UUIDs so regenerating keeps PCB links stable."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'pmod_hub75/' + '/'.join(map(str, key))))


# --------------------------------------------------------------------------
# Library handling
# --------------------------------------------------------------------------
_libcache = {}


def lib_symbol(lib_id):
    lib, name = lib_id.split(':')
    if lib not in _libcache:
        _libcache[lib] = sexp.parse(open(f'{LIBDIR}/{lib}.kicad_sym').read())
    tree = _libcache[lib]
    node = next(c for c in tree if isinstance(c, list) and c[0] == 'symbol' and c[1] == name)
    node = copy.deepcopy(node)
    ext = find(node, 'extends')
    if ext:
        parent = lib_symbol(f'{lib}:{ext[1]}')
        pname = parent[1].split(':')[1]
        child_props = {p[1]: p for p in findall(node, 'property')}
        flat = [Sym('symbol'), name]
        for c in parent[2:]:
            if isinstance(c, list) and c[0] == 'property' and c[1] in child_props:
                flat.append(child_props.pop(c[1]))
            elif isinstance(c, list) and c[0] == 'symbol':
                c = copy.deepcopy(c)
                c[1] = c[1].replace(pname, name, 1)
                flat.append(c)
            else:
                flat.append(c)
        # extra child-only properties go before the unit symbols
        idx = next(i for i, c in enumerate(flat) if isinstance(c, list) and c[0] == 'symbol')
        for p in child_props.values():
            flat.insert(idx, p)
        node = flat
    node[1] = lib_id
    return node


def lib_pins(libsym):
    pins = {}
    for unit in findall(libsym, 'symbol'):
        for p in findall(unit, 'pin'):
            at = find(p, 'at')
            pins[find(p, 'number')[1]] = (float(at[1]), float(at[2]), float(at[3]))
    return pins


def lib_props(libsym):
    return {p[1]: p for p in findall(libsym, 'property')}


# --------------------------------------------------------------------------
# Geometry (schematic: y down; library: y up; rotation CCW on screen)
# --------------------------------------------------------------------------
def xform(px, py, rot):
    x, y = px, -py
    r = math.radians(rot)
    c, s = round(math.cos(r)), round(math.sin(r))
    return x * c + y * s, -x * s + y * c


def outward(angle, rot):
    a = math.radians(angle)
    dx, dy = -round(math.cos(a)), -round(math.sin(a))  # lib coords, away from body
    return xform(dx, dy, rot)


def r2(v):
    return round(v, 4)


# --------------------------------------------------------------------------
# Placement (schematic mm)
# --------------------------------------------------------------------------
PLACE = {
    'J1': (45.72, 55.88), 'J2': (45.72, 106.68),
    'U1': (111.76, 60.96), 'U2': (111.76, 116.84),
    'RN1': (162.56, 40.64), 'RN2': (162.56, 68.58),
    'RN3': (162.56, 96.52), 'RN4': (162.56, 124.46),
    'J3': (226.06, 76.2), 'JP1': (226.06, 119.38),
    'R1': (66.04, 137.16),
    'L1': (27.94, 171.45), 'U3': (53.34, 171.45),
    'C4': (78.74, 171.45), 'C1': (91.44, 171.45), 'C2': (104.14, 171.45),
    'C3': (116.84, 171.45), 'R2': (132.08, 168.91), 'D2': (147.32, 177.8),
    'H1': (215.9, 157.48), 'H2': (238.76, 157.48),
    '#FLG01': (139.7, 152.4), '#FLG02': (160.02, 152.4), '#FLG03': (180.34, 152.4),
}
ROT = {'D2': 0}

FLAGS = [('#FLG01', 'SW'), ('#FLG02', 'GND'), ('#FLG03', '+3V3')]


def effects(size=1.27, justify=None, hide=False):
    e = [Sym('effects'), [Sym('font'), [Sym('size'), size, size]]]
    if justify:
        e.append([Sym('justify')] + [Sym(j) for j in justify])
    if hide:
        e.append([Sym('hide'), Sym('yes')])
    return e


def symbol_instance(ref, lib_id, value, fp, pos, rot, libsym, in_bom=True, on_board=True,
                    datasheet=None, description=None, extra=None):
    x, y = pos
    props = lib_props(libsym)
    node = [Sym('symbol'), [Sym('lib_id'), lib_id], [Sym('at'), x, y, rot], [Sym('unit'), 1],
            [Sym('exclude_from_sim'), Sym('no')], [Sym('in_bom'), Sym('yes' if in_bom else 'no')],
            [Sym('on_board'), Sym('yes' if on_board else 'no')], [Sym('dnp'), Sym('no')],
            [Sym('uuid'), uid('sym', ref)]]
    for key, val in (('Reference', ref), ('Value', value), ('Footprint', fp),
                     ('Datasheet', datasheet or props.get('Datasheet', [0, 0, ''])[2]),
                     ('Description', description or props.get('Description', [0, 0, ''])[2])):
        lp = props.get(key)
        if lp is not None:
            at = find(lp, 'at')
            dx, dy = xform(float(at[1]), float(at[2]), rot)
            eff = copy.deepcopy(find(lp, 'effects')) or effects()
            hide = find(lp, 'hide')
            ang = float(at[3]) if (len(at) > 3 and rot == 0) else 0
            p = [Sym('property'), key, val, [Sym('at'), r2(x + dx), r2(y + dy), ang]]
            if hide:
                p.append(hide)
            p.append(eff)
        else:
            p = [Sym('property'), key, val, [Sym('at'), x, y, 0], effects(hide=True)]
        node.append(p)
    for key, val in (extra or {}).items():
        node.append([Sym('property'), key, val, [Sym('at'), x, y, 0], effects(hide=True)])
    for num in lib_pins(libsym):
        node.append([Sym('pin'), num, [Sym('uuid'), uid('pin', ref, num)]])
    node.append([Sym('instances'), [Sym('project'), PROJECT,
                 [Sym('path'), f'/{ROOT_UUID}', [Sym('reference'), ref], [Sym('unit'), 1]]]])
    return node


def main():
    parts = design.build()
    used_libs = {}
    items = []
    pwr_n = [0]

    def libsym(lib_id):
        if lib_id not in used_libs:
            used_libs[lib_id] = lib_symbol(lib_id)
        return used_libs[lib_id]

    def power_symbol(net, x, y, d):
        pwr_n[0] += 1
        ref = f'#PWR{pwr_n[0]:02d}'
        lib_id = POWER_NETS[net]
        # GND graphic points down by default, supplies point up
        if net == 'GND':
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
        else:
            rot = {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[d]
        items.append(symbol_instance(ref, lib_id, net, '', (x, y), rot, libsym(lib_id),
                                     in_bom=False, on_board=False))

    def label(net, x, y, d):
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
        just = ['left'] if ang in (0, 90) else ['right']
        items.append([Sym('label'), net, [Sym('at'), x, y, ang],
                      [Sym('fields_autoplaced'), Sym('yes')],
                      effects(justify=just + ['bottom'] if ang in (0, 180) else just),
                      [Sym('uuid'), uid('label', net, x, y)]])

    def global_label(net, x, y, d):
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
        just = ['left'] if ang in (0, 90) else ['right']
        items.append([Sym('global_label'), net, [Sym('shape'), Sym('passive')],
                      [Sym('at'), x, y, ang], [Sym('fields_autoplaced'), Sym('yes')],
                      effects(justify=just), [Sym('uuid'), uid('glabel', net, x, y)],
                      [Sym('property'), 'Intersheetrefs', '${INTERSHEET_REFS}',
                       [Sym('at'), x, y, 0], effects(justify=just, hide=True)]])

    def wire(a, b, key):
        items.append([Sym('wire'), [Sym('pts'), [Sym('xy'), *a], [Sym('xy'), *b]],
                      [Sym('stroke'), [Sym('width'), 0], [Sym('type'), Sym('default')]],
                      [Sym('uuid'), uid('wire', *key)]])

    all_parts = parts + [dict(ref=r, lib_id='power:PWR_FLAG', value='PWR_FLAG', fp='',
                              nets={'1': n}) for r, n in FLAGS]
    for p in all_parts:
        ref = p['ref']
        ls = libsym(p['lib_id'])
        pos = PLACE[ref]
        rot = ROT.get(ref, 0)
        virtual = ref.startswith('#')
        items.append(symbol_instance(ref, p['lib_id'], p['value'], p['fp'], pos, rot, ls,
                                     in_bom=p.get('in_bom', True) and not virtual,
                                     on_board=not virtual, datasheet=p.get('datasheet'),
                                     description=p.get('description'),
                                     extra={k.upper(): p[k] for k in ('mpn', 'lcsc') if k in p}))
        for num, (px, py, pa) in lib_pins(ls).items():
            net = p['nets'].get(num)
            dx, dy = xform(px, py, rot)
            ex, ey = r2(pos[0] + dx), r2(pos[1] + dy)
            if net is None:
                items.append([Sym('no_connect'), [Sym('at'), ex, ey], [Sym('uuid'), uid('nc', ref, num)]])
                continue
            if virtual:  # PWR_FLAG: short wire to the right, then the power symbol
                wire((ex, ey), (r2(ex + 10.16), ey), (ref, num))
                if net in POWER_NETS:
                    power_symbol(net, r2(ex + 10.16), ey, (0, 1) if net == 'GND' else (0, -1))
                else:
                    label(net, r2(ex + 10.16), ey, (1, 0))
                continue
            od = outward(pa, rot)
            sx, sy = r2(ex + od[0] * STUB), r2(ey + od[1] * STUB)
            wire((ex, ey), (sx, sy), (ref, num))
            if net in POWER_NETS and od[1] == 0:
                global_label(net, sx, sy, od)   # merges with the power net of the same name
            elif net in POWER_NETS:
                power_symbol(net, sx, sy, od)
            else:
                label(net, sx, sy, od)

    notes = [
        ((25.4, 25.4), 'PMOD (3.3 V, FPGA side)'),
        ((91.44, 25.4), '3.3 V -> 5 V buffers (74AHCT245, DIR=A->B)'),
        ((154.94, 25.4), '33R series termination'),
        ((25.4, 33.02), 'Header pads use KiCad odd/even numbering:\n'
                        'PMOD pins 1-6 (upper row) = pads 11,9,7,5,3,1\n'
                        'PMOD pins 7-12 (lower row) = pads 12,10,8,6,4,2'),
        ((213.36, 50.8), 'HUB75 output'),
        ((25.4, 154.94), 'Buffer supply: PMOD 3.3 V -> 5 V boost (TPS61222)'),
        ((25.4, 160.02), 'Powers the buffers only - the panel LEDs need their own 5 V supply.\n'
                         'Keep L1, C4, C1 tight to U3.'),
        ((198.12, 106.68), 'JP1: pin 8 = E (default, 64-row panels)\n'
                           'cut 1-2, bridge 2-3 for panels with GND on pin 8'),
        ((25.4, 137.16), 'R1 keeps OE high (panel blank)\nwhile the FPGA is unconfigured'),
    ]
    for (x, y), t in notes:
        items.append([Sym('text'), t, [Sym('exclude_from_sim'), Sym('no')], [Sym('at'), x, y, 0],
                      effects(1.524 if '\n' not in t else 1.27, justify=['left', 'bottom']),
                      [Sym('uuid'), uid('text', t)]])

    sch = [Sym('kicad_sch'), [Sym('version'), 20250114], [Sym('generator'), 'eeschema'],
           [Sym('generator_version'), '9.0'], [Sym('uuid'), ROOT_UUID], [Sym('paper'), 'A4'],
           [Sym('title_block'), [Sym('title'), 'PMOD to HUB75 adapter'],
            [Sym('rev'), '3'],
            [Sym('comment'), 1, 'Dual PMOD (16 I/O) -> 74AHCT245 x2 -> 33R -> HUB75 2x8']],
           [Sym('lib_symbols')] + list(used_libs.values())]
    sch += items
    sch += [[Sym('sheet_instances'), [Sym('path'), '/', [Sym('page'), '1']]],
            [Sym('embedded_fonts'), Sym('no')]]
    with open(OUT, 'w') as f:
        f.write(sexp.dump(sch) + '\n')
    print(f'wrote {os.path.normpath(OUT)}: {len(parts)} parts')


if __name__ == '__main__':
    sys.exit(main())
