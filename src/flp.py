"""Parser for FLP, the Flash-like UI format of God of War I and II (PS2 data reused by the HD port).

Ported from the god_of_war_browser project (pack/wad/flp).  Only the parts needed to find and
edit button prompts are kept; every parsed item remembers its byte offset so it can be patched
in place.

Layout (after the header, in this order; all little-endian):
  handlers     n1 x (u16 type, u16 index)  - what a keyframe draws.  Types:
                 1 = mesh ref, 3 = font, 4 = static label, 5 = dynamic label, 6/7 = sprites
  mesh refs    n2 headers (s16 mesh part, u16 material count), then the materials of each:
                 (u32 ARGB colour, u32 texture name string offset or 0xffff[ffff])
  fonts        n3 headers, then per font: glyph mesh refs, glyph advance widths, char -> glyph map
  static labels n4 headers (transform), then their render command streams
  dynamic labels n5 x 0x20 bytes
  d6 sprites   n6 (timeline + script blocks)
  d7 sprites   n7 (timelines: lists of animations, each a list of keyframes)
  d8           the root timeline
  transforms   n9 x 0x14: 2x2 matrix (16.16 fixed) + translation (s16 / 16)
  colours      n10 x 8 bytes
  strings      NUL-terminated names referenced by offset

GOW II uses a different header (magic 0x1b) and some records carry 4 extra leading bytes ('mo').
"""
import struct

u16 = lambda b, o: struct.unpack_from('<H', b, o)[0]
s16 = lambda b, o: struct.unpack_from('<h', b, o)[0]
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]
pad4 = lambda p: (p + 3) & ~3


def cstr(b, o):
    e = b.index(b'\0', o)
    return b[o:e].decode('latin1')


class FLP:
    def __init__(s, buf):
        s.buf = buf
        magic = u32(buf, 0)
        assert magic in (0x21, 0x1b), hex(magic)            # 0x21 = GOW I, 0x1b = GOW II
        s.g2 = g2 = magic == 0x1b
        # section counts
        if not g2:
            n1 = u32(buf, 0xc); n2 = u32(buf, 0x14); n3 = u32(buf, 0x1c); n4 = u32(buf, 0x24)
            n5 = u32(buf, 0x2c); n6 = u32(buf, 0x34); n7 = u32(buf, 0x3c)
            n9 = u16(buf, 0x48); n10 = u16(buf, 0x50)
            p = 0x60
        else:
            n1 = u32(buf, 0x38); n2 = u32(buf, 0x3c); n3 = u32(buf, 0x40); n4 = u32(buf, 0x44)
            n5 = u32(buf, 0x48); n6 = u32(buf, 0x4c); n7 = u32(buf, 0x50)
            n9 = u16(buf, 0x54); n10 = u16(buf, 0x56)
            p = 0x5c
        mo = 4 if g2 else 0                                 # extra leading bytes in GOW II records
        s.lab_tr = 4 if g2 else 0                           # offset of a static label's transform
        s.handlers = [(u16(buf, p + i * 4), u16(buf, p + i * 4 + 2)) for i in range(n1)]
        p += 4 * n1

        # mesh refs: [part, [[colour, texture, offset_of_material], ...]]
        s.mrefs = []
        hdrs = []
        for i in range(n2):
            hdrs.append((s16(buf, p + mo), u16(buf, p + 2 + mo))); p += 8
        for part, nm in hdrs:
            mats = []
            for j in range(nm):
                mats.append([u32(buf, p), u32(buf, p + 4), p]); p += 8
            s.mrefs.append([part, mats])

        # fonts: each glyph is a mesh ref (a textured quad); 'map' converts a character code to a
        # glyph index, 'widths' are advances in 1/16 units
        s.fonts = []
        fh = []
        for i in range(n3):
            if g2: fh.append(dict(off=p, chars=u32(buf, p + 0x10), size=s16(buf, p + 0x1a), flags=u16(buf, p + 0x20)))
            else: fh.append(dict(off=p, chars=u32(buf, p), size=s16(buf, p + 6), flags=u16(buf, p + 0xc)))
            p += 0x24
        for f in fh:
            refs = []
            if f['flags'] & 6:
                hh = []
                for i in range(f['chars']):
                    hh.append((s16(buf, p + mo), u16(buf, p + 2 + mo))); p += 8
                for part, nm in hh:
                    mats = []
                    for j in range(nm):
                        mats.append([u32(buf, p), u32(buf, p + 4), p]); p += 8
                    refs.append([part, mats])
            f['refs'] = refs
            f['widths_off'] = p
            f['widths'] = [s16(buf, p + 2 * i) for i in range(f['chars'])]; p += 2 * f['chars']
            p = pad4(p)
            cnt = 0x100 if f['flags'] & 1 else f['chars']
            f['map_off'] = p
            f['map'] = [s16(buf, p + 2 * i) for i in range(cnt)]; p += 2 * cnt
            p = pad4(p)
            s.fonts.append(f)

        # static labels: fixed text drawn from a command stream (see slabel.py)
        s.slabels = []
        sh = []
        for i in range(n4):
            if g2: sh.append((p, u32(buf, p + 0x18))); p += 0x1c
            else: sh.append((p, u32(buf, p + 0x14))); p += 0x24
        for off, ln in sh:
            s.slabels.append(dict(off=off, cmd_off=p, cmd=buf[p:p + ln])); p = pad4(p + ln)

        # dynamic labels: text set at run time (name = string offset, ph = placeholder text)
        s.dlabels_off = p
        s.dlabels = []
        for i in range(n5):
            s.dlabels.append(dict(off=p, name=u16(buf, p), ph=u16(buf, p + 2), font=u16(buf, p + 4))); p += 0x20

        # d6 sprites: a timeline plus script blocks (mask, offset, length)
        s.d6 = []
        d6h = []
        for i in range(n6):
            d6h.append(u16(buf, p + 8)); p += 0xc
        for nsub2 in d6h:
            p = pad4(p)
            sub1, p = s.parse_timeline(p)
            sub2 = []
            hh = []
            for i in range(nsub2):
                hh.append((u32(buf, p + mo), u32(buf, p + 8))); p += 0x10
            for ln, mask in hh:
                p = pad4(p); sub2.append((mask, p, ln)); p += ln
            s.d6.append((sub1, sub2))
        p = pad4(p)

        # d7 sprites: all headers first, then all bodies
        s.d7 = []
        headers = []
        for i in range(n7):
            headers.append(p); p += 0x18
        for h in headers:
            sub, p = s.parse_timeline(h, body=p)
            s.d7.append(sub)
        p = pad4(p)
        s.d8, p = s.parse_timeline(p)
        p = pad4(p)

        s.trans_off = p
        p += 0x14 * n9
        s.colors_off = p
        s.colors = [struct.unpack_from('<4H', buf, p + 8 * i) for i in range(n10)]
        p += 8 * n10
        s.str_off = p
        s.end = p

    def parse_timeline(s, hpos, body=None):
        """Timeline at header hpos (body follows the header unless given).

        Returns ({'anims': [[keyframe, ...], ...], 'labels': [...]}, end).  A keyframe is 10 bytes:
        u16 end frame, u16 handler, u16 transform index, u16 colour index, u16 name string offset.
        Each animation's first keyframe says which child (handler) the animation draws.
        """
        b = s.buf
        if s.g2:
            nanim = u16(b, hpos + 0xa); nlab = u16(b, hpos + 0xc)
            d = dict(off=hpos, frames=u16(b, hpos + 8), anims=[], labels=[])
        else:
            nanim = u16(b, hpos + 2); nlab = u16(b, hpos + 4)
            d = dict(off=hpos, frames=u16(b, hpos), anims=[], labels=[])
        mo = 4 if s.g2 else 0
        p = (hpos + 0x18) if body is None else body
        p = pad4(p)
        ah = []
        for i in range(nanim):
            ah.append(u16(b, p + 2 + mo)); p += 8
        for nk in ah:
            p = pad4(p)
            kfs = []
            for k in range(nk):
                kfs.append(dict(off=p, end=u16(b, p), handler=u16(b, p + 2), trans=u16(b, p + 4),
                                color=u16(b, p + 6), name=u16(b, p + 8)))
                p += 0xa
            d['anims'].append(kfs)
        p = pad4(p)
        # frame labels with attached scripts
        lh = []
        for i in range(nlab):
            lh.append((u16(b, p + mo), u16(b, p + 2 + mo), u16(b, p + 8))); p += 0xc
        for trig, nsub, nameoff in lh:
            p = pad4(p)
            subs = []
            hs = []
            for i in range(nsub):
                hs.append(u32(b, p + mo)); p += 8
            for ln in hs:
                p = pad4(p); subs.append((p, ln)); p += ln
            d['labels'].append(dict(trig=trig, name=nameoff, subs=subs))
        return d, p

    def string(s, off):
        """String at offset `off` in the string table (None for the 'no string' markers)."""
        if off in (0xffff, 0xffffffff):
            return None
        return cstr(s.buf, s.str_off + off)


def _transform_at(b, p):
    m = [struct.unpack_from('<i', b, p + 4 * k)[0] / 65536 for k in range(4)]
    ox, oy = struct.unpack_from('<hh', b, p + 0x10)
    return m, ox / 16, oy / 16


def transform(f, i):
    """Keyframe transform i -> ([a, b, c, d], tx, ty)."""
    return _transform_at(f.buf, f.trans_off + 0x14 * i)


def slabel_transform(f, i):
    """Transform stored in the header of static label i -> ([a, b, c, d], tx, ty)."""
    return _transform_at(f.buf, f.slabels[i]['off'] + f.lab_tr)
