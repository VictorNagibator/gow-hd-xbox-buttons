"""Install / uninstall logic shared by the GUI and the command line.

Nothing in the game is overwritten:
  * gow1.psarc / gow2.psarc: new files are appended; the original entries stay byte-identical.
    The overwritten archive header is backed up, so uninstall restores the archive exactly.
  * bootloader.psarc (40 MB launcher menu): a full copy of the original is kept and the archive is
    rebuilt with five extra images.
Backups live in PS3_GAME/USRDIR/xbox_buttons_backup/.
"""
import json
import os
import shutil

import builder
import launcher_menu
import psarc
import psarc_add
import rpcs3
import sfo
from iso import ISO

VERSION = '1.0.0'
TITLE = 'BCES00791'
BACKUP_DIR = 'xbox_buttons_backup'
ARCHIVES = {'gow1': 'GOW1/exec/gow1.psarc', 'gow2': 'GOW2/exec/gow2.psarc', 'boot': 'bootloader.psarc'}


class InstallError(Exception):
    pass


# ---------------------------------------------------------------- locating the game
def find_usrdir(path):
    """Accept the game folder, PS3_GAME, USRDIR or anything one level above; return USRDIR."""
    path = os.path.abspath(path)
    cands = [path, os.path.join(path, 'USRDIR'), os.path.join(path, 'PS3_GAME', 'USRDIR')]
    try:
        for n in os.listdir(path):
            cands.append(os.path.join(path, n, 'PS3_GAME', 'USRDIR'))
    except OSError:
        pass
    for c in cands:
        if os.path.basename(c).upper() == 'USRDIR' and os.path.exists(os.path.join(c, ARCHIVES['gow1'])):
            return c
    raise InstallError('God of War Collection was not found in this folder.\n'
                       'Choose the game folder (the one that contains PS3_GAME).')


def game_info(usrdir):
    p = os.path.join(os.path.dirname(usrdir), 'PARAM.SFO')
    try:
        return sfo.read(p)
    except Exception:
        return {}


def check_game(usrdir, log=print):
    info = game_info(usrdir)
    tid = info.get('TITLE_ID', '?')
    log(f'Game: {info.get("TITLE", "?")} [{tid}]')
    if tid != TITLE:
        raise InstallError(f'Only the European disc version {TITLE} is supported (this game is {tid}).')
    for k, rel in ARCHIVES.items():
        p = os.path.join(usrdir, rel)
        if not os.path.exists(p):
            raise InstallError(f'Missing file: {rel}')
        with open(p, 'rb') as f:
            if f.read(4) != b'PSAR':
                raise InstallError(f'{rel} is not readable. If the game comes from an encrypted (Redump) ISO, '
                                   'use a decrypted image or an extracted game folder.')


# ---------------------------------------------------------------- ISO
def iso_default_dest(iso_path):
    stem = os.path.splitext(os.path.basename(iso_path))[0]
    return os.path.join(os.path.dirname(os.path.abspath(iso_path)), stem)


def extract_iso(iso_path, dest, log=print, progress=None):
    img = ISO(iso_path)
    try:
        if not img.find('PS3_GAME/USRDIR'):
            raise InstallError('This ISO is not a PS3 game image (no PS3_GAME/USRDIR).')
        sfo_ent = img.find('PS3_GAME/PARAM.SFO')
        if sfo_ent:
            try:
                tid = sfo.parse(img.read(sfo_ent)).get('TITLE_ID')
            except Exception:
                tid = None
            if tid and tid != TITLE:
                raise InstallError(f'Only {TITLE} is supported (this image is {tid}).')
        ent = img.find('PS3_GAME/USRDIR/GOW1/exec/gow1.psarc')
        if not ent or img.read(ent, 4) != b'PSAR':
            raise InstallError('The game files in this ISO are not readable; it is probably encrypted. '
                               'Use a decrypted ISO (or an extracted folder).')
        need = sum(c.size for _, c in img.walk()) + (300 << 20)
        os.makedirs(dest, exist_ok=True)
        free = shutil.disk_usage(dest).free
        if free < need:
            raise InstallError(f'Not enough free space in {dest}: need {need / 2**30:.1f} GB, '
                               f'free {free / 2**30:.1f} GB.')
        log(f'Extracting the ISO to {dest} ({need / 2**30:.1f} GB)...')
        n = img.extract_all(dest, progress)
        log(f'Extracted {n} files.')
    finally:
        img.close()
    return find_usrdir(dest)


# ---------------------------------------------------------------- state
def backup_dir(usrdir):
    return os.path.join(usrdir, BACKUP_DIR)


def status(usrdir):
    """'installed', 'not installed' or 'partial'."""
    b = backup_dir(usrdir)
    have = [os.path.exists(os.path.join(b, n)) for n in ('gow1.psarc.head.bak', 'gow2.psarc.head.bak', 'bootloader.psarc.orig')]
    return 'installed' if all(have) else ('partial' if any(have) else 'not installed')


# ---------------------------------------------------------------- install / uninstall
def _restore_appended(arc, bak, log):
    if os.path.exists(bak):
        psarc_add.restore(arc, bak)
        log(f'  restored original {os.path.basename(arc)}')


def install(usrdir, rpcs3_dir=None, log=print, progress=None):
    check_game(usrdir, log)
    b = backup_dir(usrdir); os.makedirs(b, exist_ok=True)
    def prog(x):
        if progress: progress(x)

    for key, build, lo, hi in (('gow1', builder.build_gow1, 0.0, 0.45), ('gow2', builder.build_gow2, 0.45, 0.85)):
        arc = os.path.join(usrdir, ARCHIVES[key]); bak = os.path.join(b, f'{key}.psarc.head.bak')
        log(f'{"God of War" if key == "gow1" else "God of War II"}:')
        _restore_appended(arc, bak, log)                  # start from the pristine archive every time
        prog(lo)
        p = psarc.Psarc(arc)
        try:
            files = build(p, log=log)
        finally:
            p.f.close()
        prog((lo + hi) / 2)
        log('  writing files into the archive...')
        psarc_add.add_files(arc, files, bak)
        _verify(arc, files)
        prog(hi)

    log('Collection menu:')
    arc = os.path.join(usrdir, ARCHIVES['boot']); orig = os.path.join(b, 'bootloader.psarc.orig')
    if not os.path.exists(orig):
        shutil.copyfile(arc, orig)
    p = psarc.Psarc(orig)
    try:
        files = launcher_menu.build(p, log=log)
    finally:
        p.f.close()
    tmp = arc + '.tmp'
    psarc_add.rebuild(orig, tmp, files)
    _verify(tmp, files)
    os.replace(tmp, arc)
    prog(0.95)

    with open(os.path.join(b, 'state.json'), 'w') as f:
        json.dump({'version': VERSION}, f)
    if rpcs3_dir:
        _install_rpcs3(rpcs3_dir, log)
    prog(1.0)
    log('Done.')


def _install_rpcs3(rpcs3_dir, log):
    path = rpcs3.install_patch(rpcs3_dir)
    log(f'RPCS3 patch written to {path}')
    v = rpcs3.update_version(rpcs3_dir)
    if v is None:
        log(f'WARNING: update 01.01 for {TITLE} is not installed in this RPCS3. The patch only works with '
            'update 01.01: install it (File > Install Packages/Raps/Edats) and start the game once.')
    elif v != '01.01':
        log(f'WARNING: installed update is {v}; the patch is made for 01.01.')
    else:
        log('Update 01.01 found.')


def _verify(arc, files):
    p = psarc.Psarc(arc)
    try:
        for name, data in files:
            if p.read(p.by_name[name.lower()]) != data:
                raise InstallError(f'verification failed for {name}')
    finally:
        p.f.close()


def uninstall(usrdir, rpcs3_dir=None, log=print):
    b = backup_dir(usrdir)
    for key in ('gow1', 'gow2'):
        bak = os.path.join(b, f'{key}.psarc.head.bak')
        if os.path.exists(bak):
            _restore_appended(os.path.join(usrdir, ARCHIVES[key]), bak, log); os.remove(bak)
    orig = os.path.join(b, 'bootloader.psarc.orig')
    if os.path.exists(orig):
        shutil.copyfile(orig, os.path.join(usrdir, ARCHIVES['boot'])); os.remove(orig)
        log('  restored original bootloader.psarc')
    st = os.path.join(b, 'state.json')
    if os.path.exists(st): os.remove(st)
    if os.path.isdir(b) and not os.listdir(b): os.rmdir(b)
    if rpcs3_dir and rpcs3.remove_patch(rpcs3_dir):
        log('Removed the RPCS3 patch entries.')
    log('Done. The game is back to its original state.')
