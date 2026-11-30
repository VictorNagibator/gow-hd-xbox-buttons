"""Collection launcher menu (bootloader.psarc).

The "(X) = SELECT" hint is baked into full-screen 1280x720 GTF images.  Copies are written to
/data/X/<name> with the cross replaced by a green Xbox "A"; the RPCS3 patch for EBOOT.BIN points
the launcher at the X/ folder, so the original images stay untouched and the patch can be toggled.
"""
import struct
from PIL import Image, ImageDraw

from letters import SHAPES

NAMES = ['gow_i1080.gtf', 'gow_ii1080.gtf', 'gow_bonus1080.gtf', 'gow_credits1080.gtf', 'gow_bonusoverlay1080.gtf']
GREEN = (110, 200, 60)
SEARCH = (90, 580, 220, 690)          # where the button disc lives (x0, y0, x1, y1)


def load(d):
    otex = struct.unpack_from('>I', d, 16)[0]
    fmt = d[24]
    w, h = struct.unpack_from('>HH', d, 32)
    pitch = struct.unpack_from('>I', d, 40)[0]
    assert fmt == 0xa5 and pitch == w * 4, (hex(fmt), pitch)       # linear 32-bit ARGB
    a, r, g, b = Image.frombytes('RGBA', (w, h), d[otex:otex + w * h * 4]).split()
    return otex, Image.merge('RGBA', (r, g, b, a))


def store(d, otex, img):
    r, g, b, a = img.split()
    px = Image.merge('RGBA', (a, r, g, b)).tobytes()
    out = bytearray(d)
    out[otex:otex + len(px)] = px
    return bytes(out)


def tinted(p):
    r, g, b = p[:3]
    return abs(b - g) > 12 or abs(r - g) > 12


def replace_cross(img, log):
    px = img.load()
    x0, y0, x1, y1 = SEARCH
    purple = [(x, y) for y in range(y0, y1) for x in range(x0, x1)
              if px[x, y][2] > px[x, y][1] + 40 and px[x, y][0] > px[x, y][1] + 10]
    if len(purple) < 30:
        log('    no cross found (left unchanged)')
        return False
    xs = [p[0] for p in purple]; ys = [p[1] for p in purple]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    R = 13
    # paint the purple cross out with the grey of each row of the disc
    for y in range(int(cy - R), int(cy + R) + 1):
        row = [x for x in range(int(cx - R), int(cx + R) + 1) if (x - cx) ** 2 + (y - cy) ** 2 <= R * R]
        clean = sorted((px[x, y] for x in row if not tinted(px[x, y])), key=sum)
        if not clean: continue
        g = clean[len(clean) // 2]
        for x in row:
            if tinted(px[x, y]): px[x, y] = g
    # draw the same geometric "A" that the games use, supersampled
    S, box, height = 8, 34, 19
    mask = Image.new('L', (box * S, box * S), 0)
    dr = ImageDraw.Draw(mask)
    pts, tris = SHAPES['A']()
    c = box * S / 2
    P = [(c + x * height * S, c + (0.5 - y) * height * S) for x, y in pts]
    for t in tris:
        dr.polygon([P[i] for i in t], fill=255)
    mask = mask.resize((box, box), Image.LANCZOS)
    bx, by = int(round(cx - box / 2)), int(round(cy - box / 2))
    img.paste(Image.new('RGBA', (box, box), GREEN + (255,)), (bx, by), mask)
    log(f'    cross at ({cx:.0f},{cy:.0f}) -> A')
    return True


def build(arc, log=print):
    """arc: psarc.Psarc of bootloader.psarc -> [(name, bytes)] for /data/X/."""
    files = []
    for n in NAMES:
        d = arc.read(arc.by_name['/data/' + n])
        otex, img = load(d)
        log(f'  {n}')
        changed = replace_cross(img, log)
        files.append(('/data/X/' + n, store(d, otex, img) if changed else d))   # all five must exist
    return files
