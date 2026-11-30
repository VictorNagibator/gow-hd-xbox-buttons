"""Parser for the original PS2 meshes (GOW I and II), used for measuring UI shapes.

A mesh is parts -> groups -> objects; each object holds DMA chains whose VIF packets unpack
vertex data for the PS2 vector unit:
  16-bit x4  positions (x, y, z in 1/16 units; bit 15 of w = 'skip', i.e. strip restart)
  16-bit x2 / 32-bit x2  texture coordinates (1/4096)
  8-bit x4   vertex colours
Vertices form triangle strips.  The HD renderer uses the GMDL copies of these meshes (gmdl.py);
this data is only read to find the size and position of symbols.
"""
import struct

u16 = lambda b, o: struct.unpack_from('<H', b, o)[0]
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]

class Packet:
    def __init__(s):
        s.xyzw = None; s.uv = None; s.uvw = 0; s.rgba = None  # (abs_offset, count)

class Mesh:
    def __init__(s, b, base=0, g2=False):
        """b: mesh tag data; base: absolute offset of b inside the file (for reporting)."""
        s.b = b; s.base = base; s.g2 = g2
        assert u32(b, 0) == 0x1000f
        end = u32(b, 4)
        if g2:
            n = u16(b, 8); offs = [u32(b, 0x18 + i*4) for i in range(n)]
        else:
            n = u32(b, 8); offs = [u32(b, 0x50 + i*4) for i in range(n)]
        s.parts = []
        for i, po in enumerate(offs):
            pe = offs[i+1] if i + 1 < n else end
            s.parts.append(s.parse_part(po, pe))

    def parse_part(s, po, pe):
        b = s.b
        ng = u16(b, po + 2)
        goffs = [u32(b, po + 4 + i*4) for i in range(ng)]
        groups = []
        for gi, go in enumerate(goffs):
            ge = goffs[gi+1] if gi + 1 < ng else pe - po
            gpos = po + go
            if s.g2:
                nobj = u16(b, gpos + 4); ooffs = [u32(b, gpos + 8 + i*4) for i in range(nobj)]
            else:
                nobj = u32(b, gpos + 4); ooffs = [u32(b, gpos + 0xc + i*4) for i in range(nobj)]
            objs = []
            for oi, oo in enumerate(ooffs):
                opos = gpos + oo
                objs.append(s.parse_obj(opos))
            groups.append(objs)
        return groups

    def parse_obj(s, opos):
        b = s.b
        o = dict(off=opos, mat=u16(b, opos + 8), dmacount=u32(b, opos + 4),
                 inst=u32(b, opos + 0xc), layers=b[opos + 0x18], packets=[])
        calls = o['inst'] * o['layers']
        for c in range(calls):
            st = {}
            pk = []
            base = opos + 0x20 + c * o['dmacount'] * 0x10
            for i in range(o['dmacount']):
                tp = base + i * 0x10
                tag = struct.unpack_from('<Q', b, tp)[0]
                qwc = tag & 0xffff; tid = (tag >> 28) & 7; addr = (tag >> 32) & 0x7fffffff
                s.vif(tp + 8, tp + 0x10, st, pk)
                if tid == 3:  # REF
                    ds = addr + opos
                    s.vif(ds, ds + qwc * 16, st, pk)
            if st:
                pk.append(st.copy())
            o['packets'].append(pk)
        return o

    def vif(s, start, end, st, pk):
        """Walk VIF codes in [start, end); UNPACK commands record (offset, count) in `st`, and
        each MSCAL (microprogram call) closes a packet into `pk`."""
        b = s.b; p = start
        while p < end:
            p = (p + 3) & ~3
            if p >= end: break
            code = u32(b, p); p += 4
            cmd = (code >> 24) & 0x7f; num = (code >> 16) & 0xff; imm = code & 0xffff
            if num == 0 and cmd >= 0x60: num = 256
            if cmd >= 0x60:
                comps = ((cmd >> 2) & 3) + 1; width = [32, 16, 8, 4][cmd & 3]
                size = comps * width * num // 8
                signed = not ((imm >> 14) & 1)
                if width == 16 and comps == 4: st['xyzw'] = (p, num)
                elif width == 16 and comps == 2: st['uv'] = (p, num, 2)
                elif width == 32 and comps == 2: st['uv'] = (p, num, 4)
                elif width == 8 and comps == 4: st['rgba'] = (p, num)
                p += size
            else:
                if cmd == 0x14 or cmd == 0x15 or cmd == 0x17:  # MSCAL/MSCALF/MSCNT
                    if st:
                        pk.append(st.copy()); st.clear()
                elif cmd == 0x30 or cmd == 0x31:  # STROW/STCOL
                    p += 16

    def verts(s, pkt):
        """Vertices of one packet: dicts with x, y, z, skip, u, v and the byte offsets."""
        b = s.b
        out = []
        if 'xyzw' not in pkt: return out
        xp, n = pkt['xyzw']
        for i in range(n):
            x, y, z, w = struct.unpack_from('<hhhH', b, xp + i*8)
            v = dict(x=x/16, y=y/16, z=z/16, skip=bool(w & 0x8000), off=xp + i*8)
            if 'uv' in pkt:
                up, un, uw = pkt['uv']
                if i < un:
                    if uw == 2:
                        uu, vv = struct.unpack_from('<hh', b, up + i*4)
                    else:
                        uu, vv = struct.unpack_from('<ii', b, up + i*8)
                    v['u'] = uu/4096; v['v'] = vv/4096; v['uvoff'] = up + i*(4 if uw == 2 else 8)
            if 'rgba' in pkt:
                rp, rn = pkt['rgba']
                if i < rn:
                    v['rgba'] = b[rp + i*4: rp + i*4 + 4]; v['rgbaoff'] = rp + i*4
            out.append(v)
        return out

    def part_tris(s, pi):
        """All triangles (as vertex triples) of mesh part pi, expanded from the strips."""
        tris = []
        for objs in s.parts[pi]:
            for o in objs:
                for call in o['packets'][:1]:
                    for pkt in call:
                        vs = s.verts(pkt)
                        for i in range(2, len(vs)):
                            if not vs[i]['skip']:
                                tris.append((vs[i-2], vs[i-1], vs[i]))
        return tris
