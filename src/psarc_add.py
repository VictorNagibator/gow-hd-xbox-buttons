"""Write new files into PSARC archives.

add_files()  in place, for the 9 GB game archives: new data is appended at the end, the manifest
             (entry 0, which sits right after the TOC) is moved to the end as well, and its old
             space is used to grow the TOC.  Existing entries keep their data and offsets, so
             the original game files stay valid.  Before anything is written, the archive head
             and original size are saved, and restore() undoes the change byte-exactly.
rebuild()    for small archives whose TOC has no room to grow (bootloader.psarc): writes a new
             archive with all original entries (compressed blocks copied as-is) plus new files.
"""
import hashlib
import os
import struct
import zlib

import psarc

def compress_blocks(data, bs):
    """Split data into blocks of bs bytes and zlib them; [(stored bytes, size field)]."""
    blocks = []
    for i in range(0, max(len(data), 1), bs):
        raw = data[i:i+bs]
        z = zlib.compress(raw, 9)
        if len(z) >= len(raw):
            blocks.append((raw, 0 if len(raw) == bs else len(raw)))
        else:
            blocks.append((z, len(z)))
    return blocks

def add_files(path, files, backup_path):
    """files: list of (name, bytes). Replaces data of an existing same-named file if present."""
    p = psarc.Psarc(path)
    bs = p.block_size; zw = p.zw
    assert zw == 2
    names = [e.name for e in p.entries[1:]]
    man = p.entries[0]
    nblk_man = p.blocks_of(man)
    man_clen = sum((z or bs) for z in p.zsizes[man.block:man.block + nblk_man])
    head_end = man.offset + man_clen
    orig_size = os.path.getsize(path)
    p.f.close()

    with open(path, 'rb') as f:
        head = f.read(head_end)
    if not os.path.exists(backup_path):
        with open(backup_path, 'wb') as b:
            b.write(struct.pack('<Q', orig_size)); b.write(head)

    entries = [[e.md5, e.block, e.usize, e.offset] for e in p.entries]
    zsizes = list(p.zsizes)
    name_idx = {n.lower(): i + 1 for i, n in enumerate(names)}

    with open(path, 'r+b') as f:
        f.seek(0, 2)
        def append(data):
            off = f.tell()
            blk = len(zsizes)
            for chunk, zs in compress_blocks(data, bs):
                f.write(chunk); zsizes.append(zs)
            return blk, off
        for name, data in files:
            blk, off = append(data)
            md5 = hashlib.md5(name.encode()).digest()
            if name.lower() in name_idx:
                entries[name_idx[name.lower()]] = [md5, blk, len(data), off]
            else:
                entries.append([md5, blk, len(data), off]); names.append(name)
                name_idx[name.lower()] = len(entries) - 1
        manifest = '\n'.join(names).encode()
        blk, off = append(manifest)
        entries[0] = [b'\0' * 16, blk, len(manifest), off]

        toc = bytearray()
        for md5, blk, us, off in entries:
            toc += md5 + struct.pack('>I', blk) + us.to_bytes(5, 'big') + off.to_bytes(5, 'big')
        for z in zsizes:
            toc += struct.pack('>H', z)
        toc_len = 32 + len(toc)
        assert toc_len <= head_end, f'TOC does not fit: {toc_len} > {head_end}'
        hdr = struct.pack('>4sI4sIIIII', b'PSAR', p.ver, p.comp, toc_len, 30, len(entries), bs, p.flags)
        f.seek(0); f.write(hdr + toc)
        # zero the rest of the old manifest region
        f.write(b'\0' * (head_end - toc_len))
    return toc_len, head_end

def rebuild(src, dst, files):
    """Write a new archive = every entry of src (compressed blocks copied verbatim) + files (name, bytes)."""
    p = psarc.Psarc(src)
    bs = p.block_size
    assert p.zw == 2
    names = [e.name for e in p.entries[1:]]
    chunks = []          # per entry: list of (raw_bytes, zsize)
    for e in p.entries[1:]:
        n = p.blocks_of(e)
        zs = p.zsizes[e.block:e.block + n]
        p.f.seek(e.offset)
        chunks.append([(p.f.read(z or bs), z) for z in zs])
    low = {n.lower(): i for i, n in enumerate(names)}
    for name, data in files:
        c = list(compress_blocks(data, bs))
        if name.lower() in low:
            chunks[low[name.lower()]] = c
        else:
            low[name.lower()] = len(names); names.append(name); chunks.append(c)
    p.f.close()
    manifest = '\n'.join(names).encode()
    all_chunks = [list(compress_blocks(manifest, bs))] + chunks
    nblocks = sum(len(c) for c in all_chunks)
    toc_len = 32 + 30 * len(all_chunks) + 2 * nblocks
    toc = bytearray(); zt = bytearray(); off = toc_len; blk = 0; body = []
    datas = {}
    for name, data in files: datas[name.lower()] = len(data)
    orig = {e.name.lower(): e.usize for e in p.entries[1:]}
    for i, c in enumerate(all_chunks):
        if i == 0:
            md5 = bytes(16); us = len(manifest)
        else:
            nm = names[i - 1]
            md5 = hashlib.md5(nm.encode()).digest()
            us = datas.get(nm.lower(), orig.get(nm.lower()))
        toc += md5 + struct.pack('>I', blk) + us.to_bytes(5, 'big') + off.to_bytes(5, 'big')
        for raw, z in c:
            zt += struct.pack('>H', z); body.append(raw); off += len(raw); blk += 1
    hdr = struct.pack('>4sI4sIIIII', b'PSAR', p.ver, p.comp, toc_len, 30, len(all_chunks), bs, p.flags)
    with open(dst, 'wb') as f:
        f.write(hdr + toc + zt)
        for raw in body: f.write(raw)


def restore(path, backup_path):
    with open(backup_path, 'rb') as b:
        size = struct.unpack('<Q', b.read(8))[0]; head = b.read()
    with open(path, 'r+b') as f:
        f.seek(0); f.write(head); f.truncate(size)
