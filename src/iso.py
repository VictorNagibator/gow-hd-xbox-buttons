"""Read-only ISO 9660 reader for PS3 disc images (supports multi-extent files larger than 4 GB).

Only decrypted images work (the files on the disc must be readable as-is); an encrypted image is
reported by the installer when the archives inside it do not start with the PSARC signature.
"""
import os
import struct

SECTOR = 2048


class Entry:
    def __init__(s, name, is_dir):
        s.name, s.is_dir, s.extents, s.children = name, is_dir, [], None

    @property
    def size(s):
        return sum(n for _, n in s.extents)


JOLIET_ESCAPES = (b'%/@', b'%/C', b'%/E')


class ISO:
    def __init__(s, path):
        s.path = path
        s.f = open(path, 'rb')
        primary = joliet = None
        # volume descriptors start at sector 16 and end with type 255
        for sec in range(16, 64):
            s.f.seek(sec * SECTOR)
            vd = s.f.read(SECTOR)
            if vd[1:6] != b'CD001':
                break
            if vd[0] == 1 and primary is None:
                primary = vd
            elif vd[0] == 2 and vd[88:91] in JOLIET_ESCAPES:
                joliet = vd
            elif vd[0] == 255:
                break
        if primary is None:
            raise ValueError('not an ISO 9660 image')
        # Joliet keeps the real upper/lower case of names (the primary tree is often upper-case
        # only), which matters on case-sensitive file systems
        s.joliet = joliet is not None
        vd = joliet or primary
        s.root = Entry('', True)
        s.root.extents = [s._extent(vd[156:156 + 34])]

    @staticmethod
    def _extent(rec):
        return struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]

    def _list(s, ent):
        if ent.children is not None:
            return ent.children
        lba, size = ent.extents[0]
        s.f.seek(lba * SECTOR)
        data = s.f.read(size)
        kids = {}
        order = []
        pos = 0
        while pos < len(data):
            ln = data[pos]
            if ln == 0:                                  # records never cross a sector boundary
                pos = (pos // SECTOR + 1) * SECTOR
                continue
            rec = data[pos:pos + ln]
            flags = rec[25]
            nlen = rec[32]
            raw = rec[33:33 + nlen]
            pos += ln
            if raw in (b'\0', b'\1'):
                continue
            name = (raw.decode('utf-16-be', 'replace') if s.joliet else raw.decode('latin1'))
            name = name.split(';')[0].rstrip('.')
            key = name.upper()
            if key not in kids:
                kids[key] = Entry(name, bool(flags & 2)); order.append(key)
            kids[key].extents.append(s._extent(rec))      # multi-extent: same name, several records
        ent.children = kids
        return kids

    def find(s, path):
        ent = s.root
        for part in [p for p in path.replace('\\', '/').split('/') if p]:
            kids = s._list(ent)
            if part.upper() not in kids:
                return None
            ent = kids[part.upper()]
        return ent

    def read(s, ent, limit=None):
        out = bytearray()
        for lba, n in ent.extents:
            s.f.seek(lba * SECTOR)
            out += s.f.read(n if limit is None else min(n, limit - len(out)))
            if limit is not None and len(out) >= limit:
                break
        return bytes(out)

    def walk(s, ent=None, prefix=''):
        ent = ent or s.root
        for k, c in s._list(ent).items():
            p = prefix + '/' + c.name
            if c.is_dir:
                yield from s.walk(c, p)
            else:
                yield p, c

    def extract_all(s, dest, progress=None, chunk=8 << 20):
        files = list(s.walk())
        total = sum(c.size for _, c in files) or 1
        done = 0
        for p, c in files:
            out = os.path.join(dest, *p.strip('/').split('/'))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as o:
                for lba, n in c.extents:
                    s.f.seek(lba * SECTOR)
                    left = n
                    while left:
                        b = s.f.read(min(chunk, left))
                        if not b:
                            raise IOError(f'image is truncated while reading {p}')
                        o.write(b); left -= len(b); done += len(b)
                        if progress: progress(done / total, p)
        return len(files)

    def close(s):
        s.f.close()
