"""Tokenizer for FLP action scripts (Flash-like byte code; see god_of_war_browser script.go).

Only what is needed to retarget strings is decoded: every opcode that references the string
table is reported with the absolute offset of its u16 string-offset field, so the reference can
be rewritten in place.  GOW II sets the shoulder button texts ("L1", "R2", ...) from such scripts.
"""
import struct

def ops(buf, start, length):
    """Yield ('push_string' | 'strref', field_offset, string_offset) and ('op', offset, code)."""
    p = start; end = start + length
    while p < end:
        code = buf[p]; p += 1
        if code & 0x80:                                   # opcodes >= 0x80 carry operands
            if code == 0x81: n = 2
            elif code == 0x83:
                yield ('strref', p, struct.unpack_from('<H', buf, p)[0])
                yield ('strref', p + 2, struct.unpack_from('<H', buf, p + 2)[0]); n = 4
            elif code in (0x8b, 0x8c):
                yield ('strref', p, struct.unpack_from('<H', buf, p)[0]); n = 2
            elif code == 0x96:                            # push: type byte decides the layout
                if buf[p] == 1: n = 5
                elif buf[p] != 0:
                    yield ('push_string', p, struct.unpack_from('<H', buf, p)[0]); n = 2
                else:
                    yield ('push_string', p + 1, struct.unpack_from('<H', buf, p + 1)[0]); n = 3
            elif code in (0x99, 0x9d): n = 2
            elif code == 0x9e: n = 0
            elif code == 0x9f: n = 1
            else:
                raise ValueError(f'unknown opcode {code:#x} at {p-1:#x}')
            p += n
        else:
            yield ('op', p - 1, code)

def all_scripts(f):
    """Yield (offset, length) of every script block in an FLP (frame labels and d6 blocks)."""
    def from_d6s1(d):
        for l in d['labels']:
            for (sp, ln) in l['subs']:
                yield sp, ln
    for d in f.d7:
        yield from from_d6s1(d)
    for d, sub2 in f.d6:
        yield from from_d6s1(d)
        for mask, sp, ln in sub2:
            yield sp, ln
    yield from from_d6s1(f.d8)
