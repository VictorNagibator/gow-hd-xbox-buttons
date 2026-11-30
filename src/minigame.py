"""Turn the 3D 'O' ring of ~MD_Minigamecircle (the grab prompt shown over enemies) into a 'B'.

The ring is 48 orange vertices / 48 triangles in model 1 (front face z=+1.31, back face z=-1.31).
They are reused for a flat chamfered 'B' (21 verts, 23 tris per face); leftover slots become
degenerate.  The back face is mirrored so the letter reads correctly from behind.  Only the
Bluepoint GMDL (what the HD renderer draws) is changed; size is unchanged.
"""
import struct
from gmdl import GMDL

RING_COL = bytes.fromhex('3a4e353529863c00')       # COL0 (4 half floats) of the orange ring vertices
B_COL = struct.pack('>4e', 0.86, 0.22, 0.17, 1.0)     # Xbox B red


def b_shape(H=14.0, a=10.0, t=3.0, c=2.6, ci=1.2, m=6.6):
    """Vertices and triangles of a chamfered B, centred at the origin, y up.

    H height, a width, t stroke, c outer chamfer, ci inner chamfer, m height of the middle bar.
    The outline is triangulated by hand as bands between the outer edge and the two counters
    (h* = upper counter, g* = lower counter), plus the middle bar and the stem."""
    hb = m + t / 2; gt = m - t / 2
    V = {
        'BL': (0, 0), 'TL': (0, H), 'T1': (a - c, H), 'T2': (a, H - c), 'R1': (a, m + c), 'N': (a - c, m),
        'R2': (a, m - c), 'R3': (a, c), 'B1': (a - c, 0),
        'h0': (t, hb), 'h1': (t, H - t), 'h2': (a - t - ci, H - t), 'h3': (a - t, H - t - ci),
        'h4': (a - t, hb + ci), 'h5': (a - t - ci, hb),
        'g0': (t, t), 'g1': (t, gt), 'g2': (a - t - ci, gt), 'g3': (a - t, gt - ci),
        'g4': (a - t, t + ci), 'g5': (a - t - ci, t),
    }
    quads = [('TL', 'T1', 'h2', 'h1'), ('T1', 'T2', 'h3', 'h2'), ('T2', 'R1', 'h4', 'h3'), ('R1', 'N', 'h5', 'h4'),
             ('N', 'R2', 'g3', 'g2'), ('R2', 'R3', 'g4', 'g3'), ('R3', 'B1', 'g5', 'g4'), ('B1', 'BL', 'g0', 'g5')]
    tris = []
    for q in quads:
        tris += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    tris += [('h0', 'h5', 'N'), ('h0', 'N', 'g2'), ('h0', 'g2', 'g1')]          # middle bar
    tris += [('BL', 'g0', 'g1'), ('BL', 'g1', 'h0'), ('BL', 'h0', 'h1'), ('BL', 'h1', 'TL')]  # stem
    names = list(V)
    pts = [(V[n][0] - a / 2, V[n][1] - H / 2) for n in names]
    return pts, [tuple(names.index(v) for v in t) for t in tris]


def patch(gmdl_bytes, log=print):
    g = GMDL(gmdl_bytes); b = bytearray(gmdl_bytes)
    m = g.models[1]
    pos = g.pos(m)
    co = m['streams']['COL0']['off']
    ring = [i for i in range(len(pos)) if gmdl_bytes[co + 8 * i:co + 8 * i + 8] == RING_COL]
    assert len(ring) == 48, len(ring)
    idx = m['idx']
    slots = [k for k in range(0, len(idx), 3) if all(v in ring for v in idx[k:k + 3])]
    assert len(slots) == 48, len(slots)
    front = [i for i in ring if pos[i][2] > 0]; back = [i for i in ring if pos[i][2] < 0]
    zf, zb = pos[front[0]][2], pos[back[0]][2]
    pts, tris = b_shape()
    assert len(pts) <= 24 and len(tris) <= 24
    po = m['streams']['POS0']['off']
    new_tris = []
    for verts, z, mirror in ((front, zf, False), (back, zb, True)):
        for j, vi in enumerate(verts):
            x, y = pts[j] if j < len(pts) else pts[0]
            struct.pack_into('>4f', b, po + 16 * vi, -x if mirror else x, y, z, 1.0)
            b[co + 8 * vi:co + 8 * vi + 8] = B_COL
        new_tris += [tuple(verts[k] for k in t) for t in tris]
        new_tris += [(verts[0],) * 3] * (24 - len(tris))
    ib = _index_base(g, m)
    for slot, t in zip(slots, new_tris):
        struct.pack_into('>3I', b, ib + 4 * slot, *t)
    log(f'  Minigamecircle: ring -> "B" ({len(pts)} verts, {len(tris)} tris per face)')
    return bytes(b)


def _index_base(g, m):
    """Absolute offset of the first u32 index of model m."""
    o = m['off']
    idx_off = struct.unpack_from('>I', g.b, o + 8)[0]
    return o + 0xc + idx_off + 4
