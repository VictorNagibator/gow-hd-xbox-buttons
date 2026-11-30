"""Find which font slots hold the Latin capitals we need (L, R, B, T, S).

The original (English) font has them in the normal ASCII slots.  Some fan translations (for
example Russian ones) move Latin capitals to other slots.  To support both without guessing, every
glyph of the target font is compared with the reference glyph from an untouched language set
(French), which always has Latin capitals in the ASCII slots.
"""
import struct
from PIL import Image, ImageChops

import wadutil
from flp import FLP
from gmdl import GMDL

NEEDED = 'LRBTS'


def _spread(n):
    out = 0
    for b in range(10):
        out |= ((n >> b) & 1) << (2 * b)
    return out


def decode_argb_swizzled(data, off, w, h):
    """Level 0 of a swizzled (morton) 32-bit ARGB GTF texture -> PIL RGBA image."""
    assert w == h and w & (w - 1) == 0, (w, h)
    sp = [_spread(i) for i in range(w)]
    raw = memoryview(data)[off:off + w * h * 4]
    lin = bytearray(w * h * 4)
    for y in range(h):
        sy = sp[y] << 1
        row = y * w * 4
        for x in range(w):
            s = (sp[x] | sy) * 4
            lin[row + x * 4:row + x * 4 + 4] = raw[s:s + 4]
    a, r, g, b = Image.frombytes('RGBA', (w, h), bytes(lin)).split()
    return Image.merge('RGBA', (r, g, b, a))


def _font_texture(wad, tex_name):
    import gtf_lite
    key = tex_name[4:].lower() if tex_name.upper().startswith('TXR_') else tex_name.lower()
    for t in gtf_lite.find(wad):
        if key in t.name.lower() and t.fmt & 0x9f == 0x85 and not t.fmt & 0x20:
            return decode_argb_swizzled(wad, t.pix_off, t.w, t.h)
    raise KeyError(tex_name)


class Font:
    def __init__(s, wad, flp_name):
        fo, fs = wadutil.find_entry(wad, flp_name)
        s.flp = FLP(wad[fo:fo + fs])
        go, gs = wadutil.find_entry(wad, '~MD_' + flp_name[4:])
        s.gmdl = GMDL(wad[go:go + gs])
        s.font = s.flp.fonts[0]
        tex = s.flp.string(s.font['refs'][s.font['map'][ord('A')]][1][0][1])
        s.tex = _font_texture(wad, tex)

    def glyph(s, slot, size=(24, 24)):
        part = s.font['refs'][slot][0]
        if part < 0 or part >= len(s.gmdl.models): return None
        uv = s.gmdl.uv(s.gmdl.models[part])
        if not uv: return None
        W, H = s.tex.size
        us = [u for u, v in uv]; vs = [v for u, v in uv]
        box = (int(min(us) * W), int(min(vs) * H), int(round(max(us) * W)), int(round(max(vs) * H)))
        if box[2] - box[0] < 2 or box[3] - box[1] < 2: return None
        return s.tex.crop(box).getchannel('A').resize(size, Image.BILINEAR)

    def height(s, slot):
        part = s.font['refs'][slot][0]
        p = s.gmdl.pos(s.gmdl.models[part])
        return -min(q[1] for q in p)               # cap height above the baseline (tails ignored)

    def slots(s):
        return sorted({v for v in s.font['map'] if 0 <= v < len(s.font['refs'])})


def diff(a, b):
    return sum(ImageChops.difference(a, b).getdata())


def latin_slots(target_wad, target_flp, ref_wad, ref_flp, log=print):
    """{letter: slot} for NEEDED letters in the target font."""
    t = Font(target_wad, target_flp)
    r = Font(ref_wad, ref_flp)
    out = {}
    cands = [(sl, t.glyph(sl)) for sl in t.slots()]
    cands = [(sl, g) for sl, g in cands if g is not None]
    pick = lambda c, pool: min(pool, key=lambda x: diff(x[1], r.glyph(r.font['map'][ord(c)])))[0]
    out['L'] = pick('L', cands)
    # the other letters must come from glyphs of the same size as L (same case group): a
    # translated font may also contain look-alike letters (Cyrillic B/T) at another size
    hl = t.height(out['L'])
    same = [x for x in cands if abs(t.height(x[0]) - hl) <= 0.06 * hl]
    for c in NEEDED[1:]:
        out[c] = pick(c, same)
    std = all(out[c] == t.font['map'][ord(c)] for c in NEEDED)
    log(f'    font: {"standard" if std else "translated"} layout ({", ".join(f"{c}={v}" for c, v in out.items())})')
    return out
