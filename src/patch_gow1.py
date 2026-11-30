"""Patch a God of War (I) UI file so PlayStation button prompts become Xbox ones.

Works on one FLP (UI layout) together with its PS2 mesh (read for measuring) and its GMDL mesh
(what the HD renderer actually draws).  All edits are in place; no sizes change.

Face buttons (cross, circle, square, triangle) are found as the symbol mesh of the sprites named
XButton / CircleButton / SquareButton / TriangleButton, their QTE ("Greek") variants and copies
of them with the same colour and size.  Each symbol mesh is reshaped into a flat letter
(letters.py) and recoloured: the HD renderer applies the FLP colour only to untextured meshes,
which is why letters are geometry and not font glyphs.

Shoulder and stick labels are static labels whose text is two glyphs "<L|R><1|2|3>"; they become
LB/RB/LT/RT/LS/RS using Latin glyphs of the same font (see fontmatch.py for translated fonts),
keeping the original cap height and centring the text on its button plate.
"""
import struct
from flp import FLP, transform
from slabel import parse_cmds
from mesh import Mesh
from gmdl import GMDL
from letters import reshape

# Xbox colours, ARGB
COLORS = {'A': 0xff6ec83c, 'B': 0xffe8473c, 'X': 0xff3c8cf0, 'Y': 0xfff5c832}
FACE = {'XButton': 'A', 'CircleButton': 'B', 'SquareButton': 'X', 'TriangleButton': 'Y'}
GREEK = {'XButtonGreek': 'A', 'CircleButtonGreek': 'B', 'SquareButtonGreek': 'X', 'TriangleButtonGreek': 'Y'}


class Patcher:
    def __init__(s, flp_bytes, mesh_bytes, gmdl_bytes, latin=None, log=print):
        """latin: {letter: font slot} for L, R, B, T, S (see fontmatch); None = standard ASCII slots."""
        s.latin_map = latin
        s.buf = bytearray(flp_bytes)
        s.f = FLP(bytes(flp_bytes))
        s.m = Mesh(mesh_bytes, g2=s.f.g2); s.mb = bytearray(mesh_bytes)
        s.g = GMDL(gmdl_bytes); s.gb = bytearray(gmdl_bytes)
        s.log = log
        f = s.f
        s.inv = {v: h for h, v in enumerate(f.handlers)}      # (type, index) -> handler number
        s.font = f.fonts[0]
        # indexes over every keyframe: by object name, by handler, and the timelines using a handler
        s.named = {}; s.kfs_by_handler = {}; s.parents = {}
        def scan(d, key):
            for kfs in d['anims']:
                for k in kfs:
                    n = f.string(k['name'])
                    if n: s.named.setdefault(n, set()).add(k['handler'])
                    s.kfs_by_handler.setdefault(k['handler'], []).append(k)
                    s.parents.setdefault(k['handler'], set()).add(key)
        for i, d in enumerate(f.d7): scan(d, ('d7', i))
        for i, (d, _) in enumerate(f.d6): scan(d, ('d6', i))
        scan(f.d8, ('d8', 0))

    # ---------- helpers
    def part_bbox(s, part):
        """(x0, x1, y0, y1) of a mesh part, measured on the PS2 mesh (same shape as the HD one)."""
        vs = [v for tr in s.m.part_tris(part) for v in tr]
        xs = [v['x'] for v in vs]; ys = [v['y'] for v in vs]
        return min(xs), max(xs), min(ys), max(ys)

    def d7_children(s, d7i):
        """Handlers drawn by sprite d7i (one per animation track)."""
        return [kfs[0]['handler'] for kfs in s.f.d7[d7i]['anims']]

    def sprite(s, name):
        """Index of the d7 sprite instantiated under `name`, or None."""
        for h in s.named.get(name, ()):
            t, i = s.f.handlers[h]
            if t == 7: return i
        return None

    def symbol_handler(s, d7i):
        """The button symbol inside a button sprite: its last mesh ref (drawn on top of the disc),
        looking through single-child wrapper sprites."""
        kids = s.d7_children(d7i)
        mrefs = [h for h in kids if s.f.handlers[h][0] == 1]
        if len(mrefs) >= 2:
            return mrefs[-1]
        subs = [h for h in kids if s.f.handlers[h][0] == 7]
        if len(subs) == 1:
            return s.symbol_handler(s.f.handlers[subs[0]][1])
        return None

    def labels_in(s, d7i, depth=0):
        """Static labels anywhere below sprite d7i."""
        out = []
        for h in s.d7_children(d7i):
            t, i = s.f.handlers[h]
            if t == 4: out.append(i)
            elif t == 7 and depth < 3: out += s.labels_in(i, depth + 1)
        return out

    # ---------- labels
    def glyph_h(s, slot):
        """Cap height of a font glyph (its quad rises from the baseline y=0 to negative y)."""
        p = s.g.pos(s.g.models[s.font['refs'][slot][0]])
        return -min(q[1] for q in p)

    def kf_transform(s, parent, child):
        """Transform with which sprite `parent` places handler `child` (first keyframe)."""
        for kfs in s.f.d7[parent]['anims']:
            k = kfs[0]
            if k['handler'] == child:
                return transform(s.f, k['trans']) if k['trans'] != 0xffff else ([1, 0, 0, 1], 0, 0)
        return None

    def centred_y(s, li, glyphs, scale):
        """Baseline y that centres the new text on the button plate drawn next to it (or None).

        Shoulder prompts are a sprite holding [plate mesh, sprite holding the label].  Some fan
        translations moved the text off the plate, so the baseline is recomputed from the plate's
        centre; on the stock files the result matches the original position."""
        f = s.f
        h = s.inv[(4, li)]
        p1 = [k[1] for k in s.parents.get(h, ()) if k[0] == 'd7']
        if len(p1) != 1: return None
        h1 = s.inv[(7, p1[0])]
        p2 = [k[1] for k in s.parents.get(h1, ()) if k[0] == 'd7']
        if len(p2) != 1: return None
        t1 = s.kf_transform(p1[0], h); t2 = s.kf_transform(p2[0], h1)
        boxes = []
        for kfs in f.d7[p2[0]]['anims']:
            hh = kfs[0]['handler']
            if f.handlers[hh][0] != 1: continue
            k = kfs[0]
            tt = transform(f, k['trans']) if k['trans'] != 0xffff else ([1, 0, 0, 1], 0, 0)
            _, _, y0, y1 = s.part_bbox(f.mrefs[f.handlers[hh][1]][0])
            boxes.append(tt[2] + tt[0][3] * (y0 + y1) / 2)
        if len(boxes) != 1 or t1[0][3] < .9 or abs(t1[0][1]) + abs(t1[0][2]) > .01: return None
        sc = scale / 1024
        tops = []
        for g in glyphs:
            p = s.g.pos(s.g.models[s.font['refs'][g][0]]); tops.append(min(q[1] for q in p))
        gh = -min(tops) * sc
        s2 = t2[0][3]
        # box centre = t2y + s2 * (t1y + base - gh/2)
        return (boxes[0] - t2[2]) / s2 - t1[2] + gh / 2

    def write_label(s, li, glyphs, scale, color, new_y=None):
        """Replace the text of single-run static label li with `glyphs`, keeping its horizontal
        centre.  Spare glyph slots of the original text are blanked (glyph 0, zero advance)."""
        lab = s.f.slabels[li]
        cmds = parse_cmds(lab['cmd'])
        assert lab['cmd'][0] == 0x8f
        base = lab['cmd_off']; b = s.buf
        p = base + cmds[0]['start'] + 1
        font_h, _ = struct.unpack_from('<Hh', b, p)
        old_x = struct.unpack_from('<h', b, p + 8)[0] / 16
        old_y = struct.unpack_from('<h', b, p + 10)[0] / 16
        sc = scale / 1024.0
        # advances in screen units; 2 units of extra spacing between letters
        adv = [s.font['widths'][g] / 16 * sc + (2.0 if i < len(glyphs) - 1 else 0) for i, g in enumerate(glyphs)]
        pen = sum(adv)
        hp = lab['off'] + s.f.lab_tr
        old_ox = struct.unpack_from('<h', b, hp + 0x10)[0] / 16
        old_w = sum(gw for c in cmds for _, gw, _ in c['glyphs'])
        centre = old_ox + old_x + old_w / 2
        # the run now starts at x=0 and the label transform carries the horizontal position
        struct.pack_into('<h', b, hp + 0x10, int(round((centre - pen / 2) * 16)))
        struct.pack_into('<Hh', b, p, font_h, int(round(scale)))
        struct.pack_into('<I', b, p + 4, color)
        struct.pack_into('<hh', b, p + 8, 0, int(round((old_y if new_y is None else new_y) * 16)))
        slots = [gl for c in cmds for gl in c['glyphs']]
        for i, (_, _, off) in enumerate(slots):
            if i < len(glyphs):
                struct.pack_into('<Hh', b, base + off, glyphs[i], int(round(adv[i] * 16)))
            else:
                struct.pack_into('<Hh', b, base + off, 0, 0)

    # ---------- main
    def run(s):
        """Apply all edits; returns (flp, ps2 mesh, gmdl) bytes of unchanged sizes."""
        f = s.f
        mp = s.font['map']
        latin = (lambda c: s.latin_map[c]) if s.latin_map else (lambda c: mp[ord(c)])
        # ---- face buttons: (name, letter, mesh ref, is_qte)
        jobs = []
        for name, letter in list(FACE.items()) + list(GREEK.items()):
            d7i = s.sprite(name)
            if d7i is None: s.log(f'  sprite {name} not found'); continue
            h = s.symbol_handler(d7i)
            if h is not None: jobs.append((name, letter, f.handlers[h][1], name in GREEK))
        # other mesh refs that look exactly like a symbol (same colour, size within 25%) are copies
        # of it used elsewhere, e.g. inline in tutorial text
        seen = {j[2] for j in jobs}
        for name, letter, mi, greek in list(jobs):
            col = f.mrefs[mi][1][0][0]
            bx = s.part_bbox(f.mrefs[mi][0]); w0, h0 = bx[1] - bx[0], bx[3] - bx[2]
            for mj, (part, mats) in enumerate(f.mrefs):
                if mj in seen or len(mats) != 1 or mats[0][0] != col or f.string(mats[0][1]): continue
                if part < 0 or part >= len(s.m.parts) or s.inv.get((1, mj)) is None: continue
                b2 = s.part_bbox(part)
                if abs((b2[1] - b2[0]) / w0 - 1) < .25 and abs((b2[3] - b2[2]) / h0 - 1) < .25:
                    seen.add(mj); jobs.append((f'{name} copy mref{mj}', letter, mj, greek))
        for name, letter, mi, greek in jobs:
            assert len(f.mrefs[mi][1]) == 1, name
        # reshape each symbol's own flat mesh (GMDL) into the letter; the HD renderer tints flat meshes.
        # One letter height per group (normal / QTE), from the smallest symbol, so A/B/X/Y match.
        sizes = {}
        for name, letter, mi, greek in jobs:
            x0, x1, y0, y1 = s.part_bbox(f.mrefs[mi][0])
            sizes.setdefault(greek, []).append(max(x1 - x0, y1 - y0))
        height = {k: 0.8 * min(v) for k, v in sizes.items()}
        used = {}
        for mi, (part, mats) in enumerate(f.mrefs):
            used.setdefault(part, set()).add(mi)
        job_mrefs = {j[2] for j in jobs}
        done_parts = set()
        # all symbols of a group sit on the same disc: centre letters on the circle symbol's centre
        # (the triangle's bounding box is off-centre)
        ref = {}
        for name, letter, mi, greek in jobs:
            if letter == 'B' and greek not in ref:
                x0, x1, y0, y1 = s.part_bbox(f.mrefs[mi][0]); ref[greek] = ((x0 + x1) / 2, (y0 + y1) / 2)
        for name, letter, mi, greek in jobs:
            part = f.mrefs[mi][0]
            others = used[part] - job_mrefs
            if others: s.log(f'  WARNING part {part} also used by mrefs {sorted(others)}')
            x0, x1, y0, y1 = s.part_bbox(part)
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            r = ref.get(greek)
            if r and abs(cx - r[0]) < 8 and abs(cy - r[1]) < 14:
                cx, cy = r                                  # circle centre = disc centre
            if part not in done_parts:
                reshape(s.g, s.gb, part, letter, cx, cy, height[greek]); done_parts.add(part)
            struct.pack_into('<I', s.buf, f.mrefs[mi][1][0][2], COLORS[letter])
            s.log(f'  {name:28s} -> "{letter}" part{part} centre=({cx:.1f},{cy:.1f}) h={height[greek]:.1f}')
        # ---- shoulder / stick labels: any single-command 2-glyph label "<L|R><1|2|3>"
        Ls = {mp[ord('L')], latin('L')}
        Rs = {mp[ord('R')], mp[ord('Z')], latin('R')}   # 'Z' slot: Cyrillic 'P' in Russian fan fonts
        digits = {mp[ord('1')]: 'B', mp[ord('2')]: 'T', mp[ord('3')]: 'S'}
        done = set()
        for li, lab in enumerate(f.slabels):
            if lab['cmd'][:1] != bytes([0x8f]): continue
            cmds = parse_cmds(lab['cmd'])
            if len(cmds) != 1: continue
            gl = [g for g, _, _ in cmds[0]['glyphs']]
            if len(gl) == 2 and (gl[0] in Ls or gl[0] in Rs) and gl[1] in digits:
                txt = ('L' if gl[0] in Ls else 'R') + digits[gl[1]]
                glyphs = [latin(c) for c in txt]
                sc = cmds[0]['font'][1] * s.glyph_h(gl[0]) / s.glyph_h(glyphs[0])   # keep the cap height
                y = s.centred_y(li, glyphs, sc)
                old_y = cmds[0].get('y')
                if y is not None and old_y is not None and abs(y - old_y) < 2: y = None
                s.write_label(li, glyphs, sc, 0xffffffff, y)
                done.add(li)
                s.log(f'  label {li} -> "{txt}"' + (f' y {old_y:.1f} -> {y:.1f}' if y is not None else ''))
        # the R2 'press' prompt draws "R" and "2" as two separate labels
        d7i = s.sprite('R2ButtonPress')
        if d7i is not None:
            for li in s.labels_in(d7i):
                if li in done or f.slabels[li]['cmd'][:1] != bytes([0x8f]): continue
                cmds = parse_cmds(f.slabels[li]['cmd'])
                g = cmds[0]['glyphs'][0][0]
                txt = 'T' if g == mp[ord('2')] else 'R'
                s.write_label(li, [latin(txt)], cmds[0]['font'][1] * s.glyph_h(g) / s.glyph_h(latin(txt)), 0xffffffff)
                s.log(f'  R2ButtonPress label {li} -> "{txt}"')
        return bytes(s.buf), bytes(s.mb), bytes(s.gb)
