"""Flat (untextured) letter geometry for A/B/X/Y and a GMDL mesh rewriter.

The HD renderer tints only untextured meshes with the FLP material colour, so the PlayStation
symbol meshes themselves are reshaped into letters (same vertex/index counts; spare vertices and
triangles become degenerate).  Shapes are defined y-up with height 1 and centred at the origin.
"""
import struct
from minigame import b_shape


def quad_tris(base):
    """Two triangles of the convex quad made of vertices base..base+3."""
    return [(base, base + 1, base + 2), (base, base + 2, base + 3)]


def shape_A():
    """Two slanted legs and a crossbar (overlapping quads; same colour, so overlaps are invisible)."""
    H, W, t, ap = 1.0, 0.86, 0.21, 0.13
    L = [(-W / 2, 0), (-W / 2 + t, 0), (ap / 2, H), (-ap / 2, H)]        # left leg
    R = [(W / 2 - t, 0), (W / 2, 0), (ap / 2, H), (-ap / 2, H)]          # right leg
    yb0, yb1 = 0.24, 0.24 + 0.16                                         # crossbar
    k = (W / 2 - ap / 2) / H                                             # half-width shrink per unit y
    xb = lambda y: W / 2 - t / 2 - k * y
    C = [(-xb(yb0), yb0), (xb(yb0), yb0), (xb(yb1), yb1), (-xb(yb1), yb1)]
    pts = L + R + C
    return pts, quad_tris(0) + quad_tris(4) + quad_tris(8)


def shape_X():
    """Two crossing diagonal strokes."""
    H, W, t = 1.0, 0.82, 0.22
    P = [(-W / 2, 0), (-W / 2 + t, 0), (W / 2, H), (W / 2 - t, H)]
    Q = [(W / 2 - t, 0), (W / 2, 0), (-W / 2 + t, H), (-W / 2, H)]
    pts = P + Q
    return pts, quad_tris(0) + quad_tris(4)


def shape_Y():
    """One 9-point outline (two arms on a stem), fits the 9-vertex triangle symbol."""
    H, W, a, s, yj = 1.0, 0.86, 0.23, 0.11, 0.47
    cx = 0.0
    yc = yj + (H - yj) * 0.42
    pts = [(-W / 2, H), (-W / 2 + a, H), (cx, yc), (W / 2 - a, H), (W / 2, H),
           (cx + s, yj), (cx + s, 0), (cx - s, 0), (cx - s, yj)]
    tris = [(7, 6, 5), (7, 5, 8), (8, 5, 2), (0, 1, 2), (0, 2, 8), (3, 4, 5), (3, 5, 2)]
    return pts, tris


def shape_B():
    """Chamfered B with two counters (21 vertices); also used for the 3D grab prompt."""
    pts, tris = b_shape()
    return [(x / 14.0, y / 14.0 + 0.5) for x, y in pts], tris


# letter -> function returning (points, triangles); width/height ratios are tuned to read well
# at the ~25 px the prompts are drawn at
SHAPES = {'A': shape_A, 'B': shape_B, 'X': shape_X, 'Y': shape_Y}


def submeshes(gmdl, m):
    """[(vstart, vcount, istart, icount)] from the table after the index buffer.

    The table is: u32 id, u32 count, a bounding box, then per sub-mesh a record (u32 id, vertex
    start, vertex count, index start, index count, ...) followed by its bounding box.  Its exact
    alignment varies, so it is located by searching for records that tile the model's vertices
    and indices exactly."""
    b = gmdl.b
    e = m['off'] + 0xc + struct.unpack_from('>I', b, m['off'] + 8)[0] + 4 + 4 * len(m['idx'])
    for skip in range(0, 16):
        k = struct.unpack_from('>I', b, e + skip + 4)[0]
        if not 1 <= k <= 8: continue
        for r in range(16, 40):                      # bbox block length is not fixed-aligned
            for stride in range(44, 60):
                recs = []; o = e + skip + 8 + r
                for _ in range(k):
                    vs, vc, is_, ic = struct.unpack_from('>4I', b, o + 4); recs.append((vs, vc, is_, ic)); o += stride
                if recs[0][0] == 0 and recs[0][2] == 0 and sum(x[3] for x in recs) == len(m['idx'])                         and sum(x[1] for x in recs) == len(gmdl.pos(m))                         and all(recs[i + 1][0] == recs[i][0] + recs[i][1] and recs[i + 1][2] == recs[i][2] + recs[i][3]
                                for i in range(k - 1)):
                    return recs
    raise ValueError('no submesh table')


def reshape(gmdl, gbuf, part, letter, cx, cy, height):
    """Rewrite GMDL model `part` (FLP 2D space, y down) into `letter` centred at (cx, cy).
    With several sub-meshes the letter goes into the first (the symbol colour); the rest collapse."""
    pts, tris = SHAPES[letter]()
    m = gmdl.models[part]
    pos = gmdl.pos(m)
    sub = submeshes(gmdl, m)
    n = sub[0][1]; ni = sub[0][3] // 3
    if len(pts) > n or len(tris) > ni:
        raise ValueError(f'part {part}: {letter} needs {len(pts)}v/{len(tris)}t, has {n}v/{ni}t')
    z, w = pos[0][2], pos[0][3]
    po = m['streams']['POS0']['off']
    for i in range(len(pos)):
        x, y = pts[i] if i < min(n, len(pts)) else pts[0]
        X = cx + x * height
        Y = cy + (0.5 - y) * height              # y-up unit shape -> y-down screen, centred
        struct.pack_into('>4f', gbuf, po + 16 * i, X, Y, z, w)
    ib = m['off'] + 0xc + struct.unpack_from('>I', gmdl.b, m['off'] + 8)[0] + 4
    full = list(tris) + [(0, 0, 0)] * (ni - len(tris))
    for vs, vc, is_, ic in sub[1:]:                  # collapse the other sub-meshes inside their own range
        full += [(vs, vs, vs)] * (ic // 3)
    for k, t in enumerate(full):
        struct.pack_into('>3I', gbuf, ib + 12 * k, *t)
    for name in ('TEX0', 'COL0'):
        assert name not in m['streams'], (part, name)
