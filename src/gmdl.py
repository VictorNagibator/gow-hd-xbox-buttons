"""Parser for Bluepoint GMDL meshes (the '~MD_<name>' WAD entries).

The HD port draws the UI from these PS3 meshes, not from the original PS2 meshes, so every
geometry edit has to be made here.  Big-endian.

  GMDL header: 'GMDL', ..., model count at +0x10, model offsets from +0x18
  model:       'MODL', u16 id, u16 flags, u32 index-buffer offset (relative to model + 0xc),
               u32 stream count, then 16-byte stream records:
                 4-char name, u16 id, u16 flags, u32 data offset, u32 data size
               streams: POS0 (4 floats per vertex), TEX0 (2 half floats), NRM0, COL0 (4 halves), BONI
  index buffer: u32 count, then u32 indices (triangle list); after it a sub-mesh table
               (see letters.submeshes)
One model corresponds to one mesh part of the PS2 data (same index).
"""
import struct


def be(fmt, b, o):
    return struct.unpack_from('>' + fmt, b, o)


def half(v):
    return struct.unpack('>e', struct.pack('>H', v))[0]


class GMDL:
    def __init__(s, b):
        s.b = b
        # the WAD entry may carry a 4-byte prefix before 'GMDL'
        s.base = base = 0 if b[:4] == b'GMDL' else 4
        magic, _, _, _, n, _ = be('6I', b, base)
        assert magic == 0x474d444c, hex(magic)
        offs = be(f'{n}I', b, base + 0x18)
        s.models = [s.parse_model(base + o) for o in offs]

    def parse_model(s, o):
        """{'off': model offset, 'id', 'streams': {name: {id, off, size}}, 'idx': [indices]}."""
        b = s.b
        magic, mid, flags, idx_off = be('IHHI', b, o)
        assert magic == 0x4d4f444c
        data = o + 0xc
        ns = be('I', b, data)[0]
        streams = {}
        for i in range(ns):
            so = data + 4 + 16 * i
            name = b[so:so + 4].decode('latin1')
            sid, fl, doff, dsz = be('HHII', b, so + 4)
            streams[name] = dict(id=sid, off=data + doff, size=dsz)
        io = data + idx_off
        nidx = be('I', b, io)[0]
        idx = list(be(f'{nidx}I', b, io + 4))
        return dict(off=o, id=mid, streams=streams, idx=idx)

    def pos(s, m):
        """Vertex positions of model m as (x, y, z, w); for UI meshes x/y are screen units, y down."""
        st = m['streams']['POS0']
        return [be('4f', s.b, st['off'] + 16 * i) for i in range(st['size'] // 16)]

    def uv(s, m):
        """Texture coordinates of model m, or None for untextured meshes."""
        st = m['streams'].get('TEX0')
        if not st: return None
        return [tuple(half(x) for x in be('2H', s.b, st['off'] + 4 * i)) for i in range(st['size'] // 4)]
