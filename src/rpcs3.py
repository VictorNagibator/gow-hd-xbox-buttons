"""RPCS3 integration: find the patches folder, check the 1.01 update, add/remove our patch entries.

Our entries are merged into patches/imported_patch.yml as plain text between marker comments, so
other patches in that file are left exactly as they are.
"""
import os
import sys

import sfo

TAG = 'gow-hd-xbox-buttons'
TITLE = 'BCES00791'
NAME = 'Xbox button prompts (A/B/X/Y, LB/RB/LT/RT/LS/RS)'

# PPU hash -> (game title shown by RPCS3, notes, patch lines)  -- BCES00791 v01.01
PATCHES = {
    'PPU-23ce02a466f9c6b601308f00194e8da80cfad97a': (
        'God of War® Collection',
        'Game-select menu: Xbox A instead of the cross. Needs the files from the gow-hd-xbox-buttons installer.',
        ['- [ be32, 0x001ab698, 0x582f0000 ] # default image folder "" -> "X/"',
         '- [ be32, 0x000123c4, 0x83a28164 ] # use it for every system language']),
    'PPU-e8e29268437430a42b01ccbdea814560150bc037': (
        'God of War: HD',
        'Xbox prompts in God of War. Needs the files from the gow-hd-xbox-buttons installer.',
        ['- [ be32, 0x00035398, 0x38600058 ] # UI language letter -> X',
         '- [ be32, 0x0003539c, 0x4e800020 ] # blr']),
    'PPU-13e4d424f118d4305110d0218be9e8fa3fa27a87': (
        'God of War: II HD',
        'Xbox prompts in God of War II. Needs the files from the gow-hd-xbox-buttons installer.',
        ['- [ be32, 0x000443e0, 0x38600058 ] # UI language letter -> X',
         '- [ be32, 0x000443e4, 0x4e800020 ] # blr']),
}


def block(hash_):
    game, notes, lines = PATCHES[hash_]
    out = [f'  # >>> {TAG}',
           f'  "{NAME}":',
           '    Games:',
           f'      "{game}":',
           f'        {TITLE}: [ 01.01 ]',
           f'    Author: "{TAG}"',
           f'    Notes: "{notes}"',
           '    Patch Version: 1.0',
           '    Patch:']
    out += ['      ' + l for l in lines]
    out.append(f'  # <<< {TAG}')
    return out


def candidates(game_dir=None):
    """Likely RPCS3 folders (the folder that contains 'patches' / rpcs3.exe)."""
    c = []
    if sys.platform.startswith('linux'):
        c.append(os.path.expanduser('~/.config/rpcs3'))
    elif sys.platform == 'darwin':
        c.append(os.path.expanduser('~/Library/Application Support/rpcs3'))
    d = os.path.abspath(game_dir) if game_dir else None
    for _ in range(4):
        if not d: break
        try:
            for n in os.listdir(d):
                p = os.path.join(d, n)
                if os.path.isdir(p) and (os.path.exists(os.path.join(p, 'rpcs3.exe')) or os.path.isdir(os.path.join(p, 'patches'))):
                    c.append(p)
        except OSError:
            pass
        if os.path.exists(os.path.join(d, 'rpcs3.exe')): c.append(d)
        d = os.path.dirname(d) if os.path.dirname(d) != d else None
    seen = []
    for p in c:
        if is_rpcs3(p) and p not in seen: seen.append(p)
    return seen


def is_rpcs3(path):
    """True if `path` looks like an RPCS3 folder.  A 'patches' folder alone is not enough: this
    project's own source tree has one too (patches/imported_patch.yml), and auto-detection
    walking up from a game folder must not mistake it for the emulator."""
    return bool(path) and os.path.isdir(path) and any(os.path.exists(os.path.join(path, n)) for n in
                                                      ('rpcs3.exe', 'config.yml', 'config', 'dev_hdd0'))


def patch_file(rpcs3_dir):
    return os.path.join(rpcs3_dir, 'patches', 'imported_patch.yml')


def update_version(rpcs3_dir):
    """APP_VER of the installed BCES00791 update, or None."""
    for base in (os.path.join(rpcs3_dir, 'dev_hdd0'), os.path.join(rpcs3_dir, 'config', 'dev_hdd0')):
        p = os.path.join(base, 'game', TITLE, 'PARAM.SFO')
        if os.path.exists(p):
            try:
                return sfo.read(p).get('APP_VER')
            except Exception:
                return '?'
    return None


def _strip(lines):
    out, skip = [], False
    for l in lines:
        s = l.strip()
        if s == f'# >>> {TAG}': skip = True; continue
        if s == f'# <<< {TAG}': skip = False; continue
        if not skip: out.append(l)
    # drop hash keys we added that are now empty
    res = []
    for i, l in enumerate(out):
        if l.rstrip().endswith(f'# added by {TAG}'):
            nxt = next((x for x in out[i + 1:] if x.strip() and not x.lstrip().startswith('#')), '')
            if not nxt.startswith(' '): continue
        res.append(l)
    return res


def install_patch(rpcs3_dir):
    path = patch_file(rpcs3_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = open(path, encoding='utf-8').read().splitlines() if os.path.exists(path) else []
    lines = _strip(lines)
    if not any(l.startswith('Version:') for l in lines):
        lines = ['Version: 1.2', ''] + lines
    for h in PATCHES:
        idx = next((i for i, l in enumerate(lines) if l.split('#')[0].strip() == h + ':'), None)
        if idx is None:
            if lines and lines[-1].strip(): lines.append('')
            lines += [f'{h}:  # added by {TAG}'] + block(h)
        else:
            lines[idx + 1:idx + 1] = block(h)      # our entry goes first under the existing key
    _write(path, lines)
    return path


def remove_patch(rpcs3_dir):
    path = patch_file(rpcs3_dir)
    if not os.path.exists(path): return False
    lines = open(path, encoding='utf-8').read().splitlines()
    new = _strip(lines)
    if new != lines:
        _write(path, new)
        return True
    return False


def _write(path, lines):
    """Write lines, collapsing runs of blank lines left behind by removed blocks."""
    out = []
    for l in lines:
        if not l.strip() and out and not out[-1].strip():
            continue
        out.append(l)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out).strip() + '\n')


def patch_installed(rpcs3_dir):
    path = patch_file(rpcs3_dir)
    return os.path.exists(path) and f'# >>> {TAG}' in open(path, encoding='utf-8').read()
