#!/bin/sh
# Render README images of the board into ../images/ (transparent PNGs, margins trimmed).
set -e
cd "$(dirname "$0")/.."
mkdir -p images
kicad-cli pcb render --quality high --background transparent --perspective \
    --rotate "-40,0,-30" --zoom 0.72 -w 1600 -h 1100 -o images/board_3d.png pmod_hub75.kicad_pcb >/dev/null
for side in top bottom; do
    kicad-cli pcb render --quality basic --background transparent --side $side --zoom 1.1 \
        -w 1200 -h 900 -o images/board_$side.png pmod_hub75.kicad_pcb >/dev/null
done
python3 - <<'PY'
from PIL import Image
for name in ('board_3d', 'board_top', 'board_bottom'):
    path = f'images/{name}.png'
    im = Image.open(path).convert('RGBA')
    l, t, r, b = im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
    pad = 12
    im.crop((max(l - pad, 0), max(t - pad, 0), min(r + pad, im.width), min(b + pad, im.height))).save(path, optimize=True)
    print(path, Image.open(path).size)
PY
