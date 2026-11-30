"""Locate GTF textures embedded in GOW HD .wad_ps3 files (no decoding)."""
import re, struct

ENTRY_RE = re.compile(rb'(?:\x1e\x00\x00\x00|\x01\x00\x00\x00)(....)(~[\x20-\x7e]{1,23})\x00', re.S)

class Tex:
    pass

def find(data):
    res = []
    for m in ENTRY_RE.finditer(data):
        size = struct.unpack('<I', m.group(1))[0]
        name = m.group(2).decode()
        doff = m.start() + 32
        if doff + 0x84 > len(data):
            continue
        g = doff + 4
        ver, tsize, ntex = struct.unpack_from('>III', data, g)
        if ntex != 1:
            continue
        tid, otex, texsize = struct.unpack_from('>III', data, g + 12)
        fmt, mips, dim, cube = data[g+24:g+28]
        remap, = struct.unpack_from('>I', data, g + 28)
        w, h, depth = struct.unpack_from('>HHH', data, g + 32)
        pitch, = struct.unpack_from('>I', data, g + 40)
        t = Tex()
        t.name, t.entry_off, t.size, t.gtf_off = name, m.start(), size, g
        t.fmt, t.mips, t.w, t.h, t.pitch = fmt, mips, w, h, pitch
        t.pix_off = g + otex
        t.texsize = texsize
        res.append(t)
    return res
