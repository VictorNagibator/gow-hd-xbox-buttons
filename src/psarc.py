"""Reader for PSARC archives (gow1.psarc, gow2.psarc, bootloader.psarc).

Format (big-endian):
  header (32 bytes): 'PSAR', version, compression ('zlib'), TOC length, TOC entry size (30),
                     entry count, block size (64 KiB here), flags
  TOC: entry count x 30 bytes: MD5 of the path (16), first block index (4),
       uncompressed size (5), file offset (5); then one 16-bit compressed size per block
       (0 = a full uncompressed block)
  entry 0 is the manifest: the newline-separated list of paths of entries 1..n
Blocks are zlib streams; a block whose stored size equals its real size is stored raw.
"""
import struct
import zlib


class Entry:
    def __init__(s, idx, md5, block, usize, offset):
        s.idx, s.md5, s.block, s.usize, s.offset = idx, md5, block, usize, offset
        s.name = None


class Psarc:
    def __init__(s, path):
        s.path = path
        f = s.f = open(path, 'rb')
        h = f.read(32)
        (s.magic, s.ver, s.comp, s.toc_len, s.ent_size, s.n_ent,
         s.block_size, s.flags) = struct.unpack('>4sI4sIIIII', h)
        if s.magic != b'PSAR':
            f.close()
            raise ValueError(f'{path} is not a PSARC archive')
        toc = f.read(s.toc_len - 32)
        s.entries = []
        for i in range(s.n_ent):
            e = toc[i * s.ent_size:(i + 1) * s.ent_size]
            block, = struct.unpack('>I', e[16:20])
            s.entries.append(Entry(i, e[:16], block, int.from_bytes(e[20:25], 'big'), int.from_bytes(e[25:30], 'big')))
        # block size table: width depends on the block size
        bs = s.block_size
        s.zw = 2 if bs <= 0x10000 else (3 if bs <= 0x1000000 else 4)
        s.ztab_off = 32 + s.n_ent * s.ent_size
        zt = toc[s.n_ent * s.ent_size:]
        s.zsizes = [int.from_bytes(zt[i:i + s.zw], 'big') for i in range(0, len(zt) - len(zt) % s.zw, s.zw)]
        names = s.read(s.entries[0]).decode('utf-8', 'replace').split('\n')
        for e, n in zip(s.entries[1:], names):
            e.name = n
        # lookups are case-insensitive: the game hashes paths, the manifest keeps their case
        s.by_name = {e.name.lower(): e for e in s.entries[1:]}

    def blocks_of(s, e):
        return (e.usize + s.block_size - 1) // s.block_size if e.usize else 0

    def read(s, e):
        """Uncompressed contents of entry e."""
        out = bytearray()
        s.f.seek(e.offset)
        bi = e.block
        while len(out) < e.usize:
            z = s.zsizes[bi]
            want = min(s.block_size, e.usize - len(out))
            if z == 0:                                     # full raw block
                out += s.f.read(s.block_size)
            else:
                d = s.f.read(z)
                if z == want and d[:1] != b'\x78':        # stored raw (no zlib header)
                    out += d
                else:
                    try:
                        out += zlib.decompress(d)
                    except zlib.error:
                        out += d
            bi += 1
        return bytes(out[:e.usize])

    def close(s):
        s.f.close()

    def __enter__(s):
        return s

    def __exit__(s, *exc):
        s.close()
