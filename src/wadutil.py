"""Helpers for GOW .wad_ps3 files: find named entries and rename language-suffixed names.

A WAD is a stream of 32-byte entry headers (u16 tag, u16 flags, u32 data size, 24-byte name)
each followed by its data.  Data entries use tag 0x1e (GOW I) or 0x01 (GOW II).
"""
import re
import struct

NAMECH = rb'[A-Za-z0-9_~]'


def find_entry(d, name):
    """(data offset, size) of the WAD entry called exactly `name`."""
    nb = name.encode() + b'\0'
    for m in re.finditer(re.escape(nb), d):
        h = m.start() - 8                      # name starts 8 bytes into the header
        if h < 0: continue
        tag, flags, size = struct.unpack_from('<HHI', d, h)
        if tag in (0x1e, 0x01) and 0 < size < len(d):
            return h + 32, size
    raise KeyError(name)


def rename_lang(d, base, old, new):
    """Change the language letter in every name derived from `base`, e.g. HUDU -> HUDX.

    The game builds the names it loads from a template plus the language letter (R_PermU,
    FLP_HUDU, ...).  A copied WAD must use the new letter everywhere or the game will not find
    its contents.  Handles R_<Base><L> group names (with optional prefixes), FLP_/MDL_/~MD_ names,
    <Base><L>_0 and the lowercase forms.  Only whole NUL-terminated names are changed and
    lengths never change.  Returns (new data, number of names changed)."""
    d = bytearray(d)
    b = base.encode(); n = new.encode()
    count = 0

    def sub(pattern, repl_fn):
        nonlocal count
        for m in list(re.finditer(pattern, bytes(d))):
            s, e = m.span(1)
            rep = repl_fn(bytes(d[s:e]))
            assert len(rep) == e - s
            d[s:e] = rep; count += 1

    up = b + old.encode(); upn = b + n
    lo = b.lower() + old.lower().encode(); lon = b.lower() + new.lower().encode()
    # group names such as R_PermU or XXXX_R_PermU
    sub(rb'(?<!' + NAMECH + rb')((?:[A-Z]{2,4}_)*R_' + up + rb')(?=\x00)', lambda s: s[:-1] + n)
    # FLP_HUDU, MDL_HUDU, ~MD_HUDU, HUDU, HUDU_0
    sub(rb'(?<!' + NAMECH + rb')((?:FLP_|MDL_|~MD_)?' + up + rb'(?:_0)?)(?=\x00)', lambda s: s.replace(up, upn))
    # lowercase forms: hudu, gohudu
    sub(rb'(?<!' + NAMECH + rb')((?:go)?' + lo + rb')(?=\x00)', lambda s: s[:len(s) - len(lon)] + lon)
    return bytes(d), count
