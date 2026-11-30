"""Minimal PARAM.SFO reader."""
import struct


def parse(data):
    magic, ver, key_off, data_off, n = struct.unpack_from('<4sIIII', data, 0)
    if magic != b'\0PSF':
        raise ValueError('not a PARAM.SFO')
    out = {}
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from('<HHIII', data, 20 + 16 * i)
        key = data[key_off + ko:data.index(b'\0', key_off + ko)].decode('ascii', 'replace')
        raw = data[data_off + do:data_off + do + ln]
        if fmt == 0x0404:
            out[key] = struct.unpack('<I', raw[:4])[0]
        else:
            out[key] = raw.split(b'\0')[0].decode('utf-8', 'replace')
    return out


def read(path):
    with open(path, 'rb') as f:
        return parse(f.read())
