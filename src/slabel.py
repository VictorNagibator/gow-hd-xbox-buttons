"""Decoder for FLP static-label render commands (the text of fixed UI labels).

A command stream is a sequence of:
  0x80 | flags   start a text run; the flags say which fields follow:
                   8: u16 font handler + s16 scale (1/1024)
                   4: u32 colour (bytes B, G, R, A)
                   2: s16 x (1/16 units)      1: s16 y (1/16 units, baseline)
  n (< 0x80)     n glyphs follow, each u16 glyph index + s16 advance (1/16 units)
Offsets are kept so that patchers can rewrite glyphs and positions in place.
"""
import struct


def parse_cmds(data):
    """List of runs: {'flags', 'start', 'font', 'color', 'x', 'y', 'glyphs': [(glyph, advance, offset)]}.
    A truncated stream is returned with 'broken': True on the last run."""
    cmds = []; cur = None; i = 0
    while i < len(data):
        op = data[i]; i += 1
        if op & 0x80:
            cur = dict(flags=op & 0x7f, glyphs=[], start=i - 1)
            if op & 8: cur['font'] = struct.unpack_from('<Hh', data, i); i += 4
            if op & 4: cur['color'] = data[i:i + 4].hex(); i += 4
            if op & 2: cur['x'] = struct.unpack_from('<h', data, i)[0] / 16; i += 2
            if op & 1: cur['y'] = struct.unpack_from('<h', data, i)[0] / 16; i += 2
            cmds.append(cur)
        else:
            if cur is None or i + op * 4 > len(data):
                cur = cur or dict(flags=0, glyphs=[], start=i - 1)
                cur['broken'] = True
                break
            for j in range(op):
                g, w = struct.unpack_from('<Hh', data, i)
                cur['glyphs'].append((g, w / 16, i)); i += 4
    return cmds
