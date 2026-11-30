"""Build the mod files from the user's own game archives.

Every UI file of the default language set ('U') is copied to a new 'X' language set with the
button prompts changed.  The originals are never modified: the RPCS3 patch makes the game load the
'X' set instead of 'U', so turning the patch off restores the stock prompts.
"""
import wadutil
import minigame
import fontmatch
from patch_gow1 import Patcher
from patch_gow2 import Patcher2


def _patch_wad(d, flp_name, mesh_name, patcher, log):
    d = bytearray(d)
    fo, fs = wadutil.find_entry(d, flp_name)
    mo, ms = wadutil.find_entry(d, mesh_name)
    go, gs = wadutil.find_entry(d, '~MD_' + flp_name[4:])
    fb, mb, gb = patcher(bytes(d[fo:fo + fs]), bytes(d[mo:mo + ms]), bytes(d[go:go + gs])).run()
    assert (len(fb), len(mb), len(gb)) == (fs, ms, gs), 'size changed'
    d[fo:fo + fs] = fb; d[mo:mo + ms] = mb; d[go:go + gs] = gb
    return d


def _rename(d, bases, log):
    d = bytes(d); total = 0
    for b in bases:
        d, n = wadutil.rename_lang(d, b, 'U', 'X'); total += n
    log(f'    {total} internal names moved to the X set')
    return d


def _latin(arc, wad, flp, ref_wad, ref_flp, log):
    try:
        return fontmatch.latin_slots(wad, flp, arc.read(arc.by_name[ref_wad]), ref_flp, log=log)
    except Exception as e:                       # no reference font: assume the standard layout
        log(f'    font check skipped ({e}); assuming the standard layout')
        return None


def build_gow1(arc, log=print):
    """arc: psarc.Psarc of GOW1/exec/gow1.psarc -> [(name, bytes)]."""
    out = []
    jobs = [('/wad/r_permu.wad_ps3', '/wad/r_permx.wad_ps3', 'FLP_HUDU', 'HUDU_0', ['Perm', 'HUD'],
             '/wad/r_permf.wad_ps3', 'FLP_HUDF'),
            ('/wad/r_shellu.wad_ps3', '/wad/r_shellx.wad_ps3', 'FLP_ShellU', 'ShellU_0', ['Shell'],
             '/wad/r_shellf.wad_ps3', 'FLP_ShellF')]
    for src, dst, flp, mesh, bases, ref, ref_flp in jobs:
        log(f'  God of War {src[5:]}')
        d = arc.read(arc.by_name[src])
        latin = _latin(arc, d, flp, ref, ref_flp, log)
        d = _patch_wad(d, flp, mesh, lambda f, m, g: Patcher(f, m, g, latin=latin, log=lambda s: log('  ' + s)), log)
        try:
            co, cs = wadutil.find_entry(d, '~MD_Minigamecircle')       # 3D grab prompt over enemies
            d[co:co + cs] = minigame.patch(bytes(d[co:co + cs]), log=lambda s: log('  ' + s))
        except KeyError:
            pass
        out.append((dst, _rename(d, bases, log)))
    return out


def build_gow2(arc, log=print):
    """arc: psarc.Psarc of GOW2/exec/gow2.psarc -> [(name, bytes)]."""
    out = []
    jobs = [('/wad/r_plocu.wad_ps3', '/wad/r_plocx.wad_ps3', 'FLP_HUDU', 'MDL_HUDU_0', ['HUD', 'PLoc']),
            ('/wad/r_shellu.wad_ps3', '/wad/r_shellx.wad_ps3', 'FLP_ShellU', 'MDL_ShellU_0', ['Shell'])]
    for src, dst, flp, mesh, bases in jobs:
        log(f'  God of War II {src[5:]}')
        d = arc.read(arc.by_name[src])
        d = _patch_wad(d, flp, mesh, lambda f, m, g: Patcher2(f, m, g, log=lambda s: log('  ' + s)), log)
        out.append((dst, _rename(d, bases, log)))
    return out
