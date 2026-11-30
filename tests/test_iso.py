"""Self-contained check of the ISO reader, including multi-extent files (how ISO 9660 stores files
larger than 4 GB, such as gow1.psarc).  Builds a tiny image by hand.  Run: python tests/test_iso.py
"""
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from iso import ISO, SECTOR  # noqa: E402


def both(fmt_le, v):
    """ISO 9660 'both-endian' field: little-endian followed by big-endian."""
    return struct.pack('<' + fmt_le, v) + struct.pack('>' + fmt_le, v)


def record(name, lba, size, flags):
    n = name.encode('latin1')
    body = bytes([0]) + both('I', lba) + both('I', size) + bytes(7) + bytes([flags, 0, 0]) + both('H', 1) + bytes([len(n)]) + n
    body = bytes([len(body) + 1]) + body
    return body + (b'\0' if len(body) % 2 else b'')


def build(path, parts):
    """Root directory with one file BIG.BIN made of len(parts) extents."""
    root_lba, data_lba = 20, 21
    lbas, lba = [], data_lba
    for p in parts:
        lbas.append(lba); lba += (len(p) + SECTOR - 1) // SECTOR
    root = record('\0', root_lba, SECTOR, 2) + record('\1', root_lba, SECTOR, 2)
    for i, (p, l) in enumerate(zip(parts, lbas)):
        root += record('BIG.BIN;1', l, len(p), 0x80 if i < len(parts) - 1 else 0)   # 0x80 = more extents follow
    pvd = bytearray(SECTOR)
    pvd[0] = 1; pvd[1:6] = b'CD001'; pvd[6] = 1
    pvd[156:156 + 34] = record('\0', root_lba, SECTOR, 2)
    term = bytearray(SECTOR); term[0] = 255; term[1:6] = b'CD001'
    img = bytearray(lba * SECTOR)
    img[16 * SECTOR:17 * SECTOR] = pvd
    img[17 * SECTOR:18 * SECTOR] = term
    img[root_lba * SECTOR:root_lba * SECTOR + len(root)] = root
    for p, l in zip(parts, lbas):
        img[l * SECTOR:l * SECTOR + len(p)] = p
    with open(path, 'wb') as f:
        f.write(img)


def main():
    parts = [os.urandom(3 * SECTOR), os.urandom(5 * SECTOR + 123)]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 't.iso')
        build(path, parts)
        img = ISO(path)
        ent = img.find('big.bin')
        assert ent is not None and len(ent.extents) == 2, ent and ent.extents
        assert img.read(ent) == b''.join(parts)
        assert img.read(ent, 10) == parts[0][:10]
        out = os.path.join(d, 'out')
        img.extract_all(out)
        img.close()
        with open(os.path.join(out, 'BIG.BIN'), 'rb') as f:
            assert f.read() == b''.join(parts)
    print('iso reader: OK (multi-extent file read and extracted)')


if __name__ == '__main__':
    main()
