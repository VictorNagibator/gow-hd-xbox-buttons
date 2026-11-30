"""Patch a God of War II UI file so PlayStation button prompts become Xbox ones.

Face buttons: the symbol meshes of the XButton / CircleButton / SquareButton / TriangleButton
sprites, their copies and the QTE symbols (recognised by their three-material colours) are
reshaped into flat Xbox letters and recoloured (see letters.py; the HD renderer only tints
untextured meshes).  QTE symbols also have an outline and a shade sub-mesh, which are collapsed.

Shoulder/stick texts: GOW II sets them at run time from scripts that push the strings
"L1".."R3".  Those standalone strings are rewritten to "LB".."RS".  Object names that happened to
share the same string bytes are first pointed at an identical copy (the tail of
"/:StaticText<old>"), so only the displayed text changes.  All edits are in place.
"""
import struct, re
from flp import FLP
from mesh import Mesh
from flpscript import ops, all_scripts
from gmdl import GMDL
from letters import reshape

# Xbox colours, ARGB
COLORS = {'A': 0xff6ec83c, 'B': 0xffe8473c, 'X': 0xff3c8cf0, 'Y': 0xfff5c832}
NORMAL = {'XButton': 'A', 'CircleButton': 'B', 'SquareButton': 'X', 'TriangleButton': 'Y'}
# QTE symbols are 3-material meshes (symbol, black outline, shade); the symbol colour tells the button
GREEK_COL = {0xff9999ff: 'A', 0xffcc4b00: 'B', 0xffff6699: 'X', 0xff009955: 'Y'}
# PlayStation text -> Xbox text
SHOULDER = {'L1': 'LB', 'R1': 'RB', 'L2': 'LT', 'R2': 'RT', 'L3': 'LS', 'R3': 'RS'}


class Patcher2:
    def __init__(s, flp_b, mesh_b, gmdl_b, log=print):
        """flp_b / mesh_b / gmdl_b: the FLP, its PS2 mesh (measured only) and its GMDL mesh."""
        s.fb = bytearray(flp_b); s.mb = bytearray(mesh_b)
        s.g = GMDL(gmdl_b); s.gb = bytearray(gmdl_b)
        s.f = FLP(bytes(flp_b)); assert s.f.g2
        s.m = Mesh(bytes(mesh_b), g2=True)
        s.log = log
        f = s.f
        s.inv = {v: h for h, v in enumerate(f.handlers)}      # (type, index) -> handler number
        s.font = f.fonts[0]
        # indexes over every keyframe: by handler, the timelines using a handler, and by object name
        s.kfs_by_handler = {}; s.named = {}; s.parents = {}
        def scan(d, key):
            for kfs in d['anims']:
                for k in kfs:
                    s.kfs_by_handler.setdefault(k['handler'], []).append(k)
                    s.parents.setdefault(k['handler'], set()).add(key)
                    n = f.string(k['name'])
                    if n: s.named.setdefault(n, set()).add(k['handler'])
        for i, d in enumerate(f.d7): scan(d, ('d7', i))
        for i, (d, _) in enumerate(f.d6): scan(d, ('d6', i))
        scan(f.d8, ('d8', 0))

    def bbox(s, part):
        """(x0, x1, y0, y1) of a mesh part, measured on the PS2 mesh (same shape as the HD one)."""
        vs = [v for tr in s.m.part_tris(part) for v in tr]
        return min(v['x'] for v in vs), max(v['x'] for v in vs), min(v['y'] for v in vs), max(v['y'] for v in vs)

    def sprite_symbol(s, name):
        """Handler of the symbol mesh of the button sprite called `name` (its last mesh ref,
        drawn on top of the disc), or None."""
        for h in s.named.get(name, ()):
            t, i = s.f.handlers[h]
            if t != 7: continue
            kids = [kfs[0]['handler'] for kfs in s.f.d7[i]['anims']]
            mrefs = [k for k in kids if s.f.handlers[k][0] == 1]
            if len(mrefs) >= 2: return mrefs[-1]
        return None

    def run(s):
        """Apply all edits; returns (flp, ps2 mesh, gmdl) bytes of unchanged sizes."""
        f = s.f
        # ---- face buttons: (name, letter, handler)
        jobs = []
        for name, letter in NORMAL.items():
            h = s.sprite_symbol(name)
            if h is not None: jobs.append((name, letter, h))
            else: s.log(f'  sprite {name} not found')
        for mi, (part, mats) in enumerate(f.mrefs):
            if len(mats) == 3 and mats[0][0] in GREEK_COL and mats[1][0] == 0xff000000 and s.inv.get((1, mi)) is not None:
                jobs.append((f'QTE mref{mi}', GREEK_COL[mats[0][0]], s.inv[(1, mi)]))
        # other untextured mesh refs with the same colour and size (within 25%) are copies of a
        # symbol used elsewhere
        seen = {f.handlers[j[2]][1] for j in jobs}
        for name, letter, h in list(jobs):
            mi = f.handlers[h][1]; part, mats = f.mrefs[mi]
            if len(mats) != 1: continue
            b0 = s.bbox(part)
            for mj, (p2, m2) in enumerate(f.mrefs):
                if mj in seen or len(m2) != 1 or m2[0][0] != mats[0][0] or m2[0][1] not in (0xffff, 0xffffffff): continue
                if p2 < 0 or p2 >= len(s.m.parts) or s.inv.get((1, mj)) is None: continue
                b1 = s.bbox(p2)
                if abs((b1[1]-b1[0])/(b0[1]-b0[0]) - 1) < .25 and abs((b1[3]-b1[2])/(b0[3]-b0[2]) - 1) < .25:
                    seen.add(mj); jobs.append((f'{name} copy mref{mj}', letter, s.inv[(1, mj)]))
        # reshape each symbol's own flat mesh (GMDL) into the letter; the HD renderer tints flat meshes.
        # info: (name, letter, mesh ref, part, centre x, centre y, size, is_qte); a triangle is
        # centred on its centroid, 1/6 of its height below the box centre
        info = []
        for name, letter, h in jobs:
            mi = f.handlers[h][1]; part = f.mrefs[mi][0]
            x0, x1, y0, y1 = s.bbox(part)
            info.append((name, letter, mi, part, (x0 + x1) / 2, (y0 + y1) / 2 + ((y1 - y0) / 6 if letter == 'Y' else 0),
                         max(x1 - x0, y1 - y0), name.startswith('QTE')))
        # one letter height per group (normal / QTE) from the smallest symbol, so A/B/X/Y match
        height = {}
        for *_, size, qte in info: height[qte] = min(height.get(qte, 1e9), size * 0.8)
        # symbols of a group share one disc: snap them to the circle symbol's centre
        ref = {i[7]: (i[4], i[5]) for i in info if i[1] == 'B'}
        for j, i in enumerate(info):
            r = ref.get(i[7])
            if r and abs(i[4] - r[0]) < 8 and abs(i[5] - r[1]) < 14:
                info[j] = i[:4] + r + i[6:]
        done = set()
        for name, letter, mi, part, cx, cy, size, qte in info:
            if part not in done:
                reshape(s.g, s.gb, part, letter, cx, cy, height[qte]); done.add(part)
            struct.pack_into('<I', s.fb, f.mrefs[mi][1][0][2], COLORS[letter])
            s.log(f'  {name:28s} -> "{letter}" part{part} centre=({cx:.1f},{cy:.1f}) h={height[qte]:.1f}')
        # ---- shoulder texts.  A script does: push "/:StaticTextL1", push "L1", set variable.
        # The value string "L1" is rewritten in place.  Its bytes may also be shared (string
        # pooling) by object names and other scripts; those are moved to the identical "L1" at the
        # end of "/:StaticTextL1" first, so only the displayed text changes.
        S = bytes(s.fb[f.str_off:])
        for old, new in SHOULDER.items():
            tail = S.find(('/:StaticText' + old).encode() + b'\0')
            if tail < 0: s.log(f'  no StaticText{old}'); continue
            tail_off = tail + len('/:StaticText')
            # the value pushed right after "/:StaticText<old>"
            val_off = None
            for sp, ln in all_scripts(f):
                prev = None
                for o in ops(s.fb, sp, ln):
                    if o[0] == 'push_string':
                        if prev is not None and prev[2] == tail and S[o[2]:o[2]+3] == old.encode() + b'\0':
                            val_off = o[2]
                        prev = o
            if val_off is None or val_off == tail_off:
                s.log(f'  value for {old} not found'); continue
            # keyframe names that use the value string -> the identical tail
            moved = 0
            def fix(d):
                nonlocal moved
                for kfs in d['anims']:
                    for kf in kfs:
                        if kf['name'] == val_off:
                            struct.pack_into('<H', s.fb, kf['off'] + 8, tail_off); moved += 1
                for l in d['labels']:
                    assert l['name'] != val_off
            for d in f.d7: fix(d)
            for d, _ in f.d6: fix(d)
            fix(f.d8)
            # other script references (not the value push itself) -> the identical tail
            others = 0
            for sp, ln in all_scripts(f):
                prev = None
                for o in ops(s.fb, sp, ln):
                    if o[0] in ('push_string', 'strref') and o[2] == val_off:
                        if not (prev is not None and prev[2] == tail):
                            struct.pack_into('<H', s.fb, o[1], tail_off); others += 1
                    if o[0] == 'push_string': prev = o
            for dl in f.dlabels:
                assert dl['name'] != val_off and dl['ph'] != val_off
            s.fb[f.str_off + val_off:f.str_off + val_off + 2] = new.encode()
            s.log(f'  {old} -> {new}: names moved {moved}, other script refs moved {others}')
        return bytes(s.fb), bytes(s.mb), bytes(s.gb)
