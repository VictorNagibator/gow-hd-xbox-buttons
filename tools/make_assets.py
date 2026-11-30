"""Regenerate assets/icon.ico, assets/icon.png and patches/imported_patch.yml.

    python tools/make_assets.py

The icon is the four Xbox face buttons drawn with the same letter shapes the mod puts in the game;
the patch file is written from src/rpcs3.py so that both always agree.
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'src'))
from PIL import Image, ImageDraw  # noqa: E402
from letters import SHAPES        # noqa: E402
import rpcs3                      # noqa: E402

COLS = {'A': (110, 200, 60), 'B': (232, 71, 60), 'X': (60, 140, 240), 'Y': (245, 200, 50)}


def icon(size=256):
    S = 4                                           # supersampling
    im = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    r = size * S * 0.2                              # disc radius
    c = size * S / 2
    # Xbox layout: Y top, X left, B right, A bottom
    for letter, (dx, dy) in {'Y': (0, -1), 'X': (-1, 0), 'B': (1, 0), 'A': (0, 1)}.items():
        x, y = c + dx * r * 1.45, c + dy * r * 1.45
        dr.ellipse((x - r, y - r, x + r, y + r), fill=(28, 28, 32, 255))
        pts, tris = SHAPES[letter]()
        h = r * 1.05
        P = [(x + px * h, y + (0.5 - py) * h) for px, py in pts]
        for t in tris:
            dr.polygon([P[i] for i in t], fill=COLS[letter] + (255,))
    return im.resize((size, size), Image.LANCZOS)


def patch_yml():
    lines = ['Version: 1.2', '']
    for h in rpcs3.PATCHES:
        lines += [f'{h}:'] + rpcs3.block(h)[1:-1] + ['']   # without the installer's marker comments
    return '\n'.join(lines)


if __name__ == '__main__':
    im = icon()
    im.save(os.path.join(ROOT, 'assets', 'icon.png'))
    im.save(os.path.join(ROOT, 'assets', 'icon.ico'), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    with open(os.path.join(ROOT, 'patches', 'imported_patch.yml'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(patch_yml())
    print('assets written')
