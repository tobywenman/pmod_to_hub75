"""Single source of truth for the PMOD -> HUB75 adapter netlist.

Both gen_sch.py and gen_pcb.py read from here.
"""

# ---------------------------------------------------------------------------
# PMOD pin -> footprint pad mapping.
#
# KiCad's PinHeader_2x06 footprint numbers pads odd/even (1,2 side by side),
# while the Digilent Pmod spec numbers 1-6 along the upper row and 7-12 along
# the lower row. The header is placed pointing LEFT (rotated 180 deg), which
# puts the odd pads on the upper bent row and pad 11 at the top.
#
# With this table: PMOD pin 1 is at the TOP of the connector (header pointing
# left, component side up), pins 1-6 on the upper row, 7-12 on the lower row,
# GND = 5/11 and VCC = 6/12 at the bottom end.  If your host board is the
# other way round, swap to the commented alternative and re-run make.sh.
# ---------------------------------------------------------------------------
def pmod_pad(pin):
    k = pin if pin <= 6 else pin - 6
    upper = pin <= 6
    return (13 - 2 * k) if upper else (14 - 2 * k)
    # Alternative (pin 1 at the bottom): return (2*k - 1) if upper else (2*k)


PMOD_A = {1: 'R1', 2: 'G1', 3: 'B1', 4: 'CLK', 7: 'R2', 8: 'G2', 9: 'B2', 10: 'LAT'}
PMOD_B = {1: 'A', 2: 'B', 3: 'C', 4: 'D', 7: 'E', 8: 'OE', 9: None, 10: None}

# Buffer channel assignment (A0..A7 -> B0..B7)
U1_CH = ['R1', 'G1', 'B1', 'R2', 'G2', 'B2', 'CLK', 'LAT']
U2_CH = ['A', 'B', 'C', 'D', 'E', 'OE', None, None]

# 33R series resistor packs (R_Pack04: 1-8, 2-7, 3-6, 4-5)
RN = {
    'RN1': ['R1', 'G1', 'B1', 'R2'],
    'RN2': ['G2', 'B2', 'CLK', 'LAT'],
    'RN3': ['A', 'B', 'C', 'D'],
    'RN4': ['E', 'OE', None, None],
}

# HUB75 2x8 IDC header (standard pinout, viewed with key at the left)
HUB75 = {1: 'R1', 2: 'G1', 3: 'B1', 4: 'GND', 5: 'R2', 6: 'G2', 7: 'B2',
         8: 'HUB_P8', 9: 'A', 10: 'B', 11: 'C', 12: 'D', 13: 'CLK',
         14: 'LAT', 15: 'OE', 16: 'GND'}

FP = {
    'pmod': 'Connector_PinHeader_2.54mm:PinHeader_2x06_P2.54mm_Horizontal',
    'idc': 'Connector_IDC:IDC-Header_2x08_P2.54mm_Vertical',
    'tssop20': 'Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm',   # TI 'PW' package
    'rpack': 'Resistor_SMD:R_Array_Convex_4x0603',
    'r0603': 'Resistor_SMD:R_0603_1608Metric',
    'c0603': 'Capacitor_SMD:C_0603_1608Metric',
    'c0805': 'Capacitor_SMD:C_0805_2012Metric',
    'led0603': 'LED_SMD:LED_0603_1608Metric',
    'sc70': 'Package_TO_SOT_SMD:Texas_R-PDSO-G6',
    'ind3015': 'Inductor_SMD:L_Taiyo-Yuden_NR-30xx_HandSoldering',
    'sj3': 'Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm_NumberLabels',
    'hole': 'MountingHole:MountingHole_2.7mm_M2.5',
}


def build():
    """Return list of parts: dict(ref, lib_id, value, fp, nets{pad: net}, desc)."""
    parts = []

    def add(ref, lib_id, value, fp, nets, **kw):
        parts.append(dict(ref=ref, lib_id=lib_id, value=value, fp=FP.get(fp, fp),
                          nets={str(k): v for k, v in nets.items()}, **kw))

    # PMOD headers
    for ref, table, val in (('J1', PMOD_A, 'PMOD_A'), ('J2', PMOD_B, 'PMOD_B')):
        nets = {}
        for pin in range(1, 13):
            if pin in (5, 11):
                net = 'GND'
            elif pin in (6, 12):
                net = '+3V3'
            else:
                sig = table.get(pin)
                net = f'{sig}_3V3' if sig else None
            nets[pmod_pad(pin)] = net
        add(ref, 'Connector_Generic:Conn_02x06_Odd_Even', val, 'pmod', nets)

    # Buffers: 74xx 245 pinout. 1=DIR(A->B when high), 2-9=A0-A7, 10=GND,
    # 18..11=B0..B7, 19=~OE, 20=VCC
    for ref, ch in (('U1', U1_CH), ('U2', U2_CH)):
        nets = {1: '+5V', 10: 'GND', 19: 'GND', 20: '+5V'}
        for i, sig in enumerate(ch):
            nets[2 + i] = f'{sig}_3V3' if sig else 'GND'      # tie unused inputs low
            nets[18 - i] = f'{sig}_5V' if sig else None
        add(ref, '74xx:74HC245', '74AHCT245', 'tssop20', nets,
            datasheet='https://www.ti.com/lit/ds/symlink/sn74ahct245.pdf',
            description='Octal bus transceiver, TTL-compatible inputs, 5 V')

    # Series resistor packs
    for ref, sigs in RN.items():
        nets = {}
        for i, sig in enumerate(sigs):
            nets[1 + i] = f'{sig}_5V' if sig else None
            nets[8 - i] = sig if sig else None
        add(ref, 'Device:R_Pack04', '33R', 'rpack', nets)

    # HUB75 output
    add('J3', 'Connector_Generic:Conn_02x08_Odd_Even', 'HUB75', 'idc', HUB75)

    # Pin 8: E (64-row panels, default) or GND (some 32-row panels)
    add('JP1', 'Jumper:SolderJumper_3_Bridged12', 'P8_E/GND', 'sj3',
        {1: 'E', 2: 'HUB_P8', 3: 'GND'}, in_bom=False)

    # OE pull-up keeps the panel blanked while the FPGA is unconfigured
    add('R1', 'Device:R', '10k', 'r0603', {1: '+3V3', 2: 'OE_3V3'})

    # 5 V for the buffers only, boosted from the PMOD 3.3 V (the panel LEDs still need
    # their own 5 V supply). TPS61222 = fixed 5 V: FB tied to VOUT, EN tied to VIN.
    add('U3', 'Regulator_Switching:TPS61222DCK', 'TPS61222', 'sc70',
        {1: '+3V3', 2: '+5V', 3: 'GND', 4: '+5V', 5: 'SW', 6: '+3V3'},
        datasheet='https://www.ti.com/lit/ds/symlink/tps61222.pdf')
    add('L1', 'Device:L', '4.7u', 'ind3015', {1: '+3V3', 2: 'SW'},
        description='4.7 uH, Isat >= 0.6 A, 3x3 mm (Sunlord SWPA3015 / Taiyo Yuden NR3015)')
    add('C4', 'Device:C', '10u', 'c0805', {1: '+3V3', 2: 'GND'})          # boost input
    add('C1', 'Device:C', '10u', 'c0805', {1: '+5V', 2: 'GND'})           # boost output
    add('C2', 'Device:C', '100n', 'c0603', {1: '+5V', 2: 'GND'})
    add('C3', 'Device:C', '100n', 'c0603', {1: '+5V', 2: 'GND'})
    add('R2', 'Device:R', '2k2', 'r0603', {1: '+5V', 2: 'LED_A'})      # ~1.3 mA
    add('D2', 'Device:LED', 'PWR', 'led0603', {1: 'GND', 2: 'LED_A'})  # 1=K 2=A

    add('H1', 'Mechanical:MountingHole', 'MountingHole', 'hole', {}, in_bom=False)
    add('H2', 'Mechanical:MountingHole', 'MountingHole', 'hole', {}, in_bom=False)

    for p in parts:
        if p['ref'] in SOURCING:
            p['mpn'], p['lcsc'] = SOURCING[p['ref']]
    return parts


# Manufacturer part number + LCSC code for JLCPCB assembly (checked on lcsc.com/jlcpcb.com, Dec 2026;
# re-check stock when ordering). (B) = JLCPCB "Basic" part: no extra setup fee.
_R33 = ('4D03WGJ0330T5E', 'C25508')                         # UNI-ROYAL 4x0603 33R
SOURCING = {
    'U1': ('SN74AHCT245PWR', 'C10910'), 'U2': ('SN74AHCT245PWR', 'C10910'),
    'U3': ('TPS61222DCKR', 'C116461'),
    'L1': ('SWPA3015S4R7MT', 'C19398'),                      # Sunlord 4.7u 3x3x1.5
    'RN1': _R33, 'RN2': _R33, 'RN3': _R33, 'RN4': _R33,
    'C1': ('CL21A106KAYNNNE', 'C15850'), 'C4': ('CL21A106KAYNNNE', 'C15850'),     # (B)
    'C2': ('CC0603KRX7R9BB104', 'C14663'), 'C3': ('CC0603KRX7R9BB104', 'C14663'), # (B)
    'R1': ('0603WAF1002T5E', 'C25804'),                                           # (B)
    'R2': ('0603WAF2201T5E', 'C4190'),                                            # (B)
    'D2': ('KT-0603R', 'C2286'),                             # red 0603             (B)
    'J1': ('2.54-2*6PWZ', 'C60565'), 'J2': ('2.54-2*6PWZ', 'C60565'),  # R/A 2x6 male
    'J3': ('2.54-2*8P', 'C3406'),                            # BOOMELE 2x8 box header (JLCPCB lib)
}
