"""Entry point: GUI without arguments, command line with them.

  main.py                                    open the window
  main.py install   <game folder | .iso> [--rpcs3 DIR] [--extract-to DIR]
  main.py uninstall <game folder>          [--rpcs3 DIR]
  main.py status    <game folder>
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import installer  # noqa: E402
import rpcs3      # noqa: E402


def cli(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog='gow-xbox-buttons', description='Xbox button prompts for God of War Collection (RPCS3).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('install', 'uninstall', 'status'):
        p = sub.add_parser(name)
        p.add_argument('game', help='game folder (contains PS3_GAME) or, for install, a decrypted .iso')
        if name != 'status':
            p.add_argument('--rpcs3', help='RPCS3 folder (the one with rpcs3.exe / patches); auto-detected if omitted')
        if name == 'install':
            p.add_argument('--extract-to', help='where to extract an ISO (default: next to the ISO)')
    a = ap.parse_args(argv)

    def emu():
        if getattr(a, 'rpcs3', None): return a.rpcs3
        c = rpcs3.candidates(a.game)
        if c: print(f'RPCS3: {c[0]}')
        return c[0] if c else None

    def bar(x):
        n = int(x * 30)
        print(f'\r[{"#" * n}{"." * (30 - n)}] {x * 100:5.1f}%', end='', flush=True)
        if x >= 1: print()

    try:
        if a.cmd == 'status':
            u = installer.find_usrdir(a.game); info = installer.game_info(u)
            print(f'{info.get("TITLE")} [{info.get("TITLE_ID")}]: mod {installer.status(u)}')
        elif a.cmd == 'install':
            if a.game.lower().endswith('.iso') and os.path.isfile(a.game):
                u = installer.extract_iso(a.game, a.extract_to or installer.iso_default_dest(a.game),
                                          progress=lambda f, p: bar(f))
            else:
                u = installer.find_usrdir(a.game)
            installer.install(u, emu())
        else:
            installer.uninstall(installer.find_usrdir(a.game), emu())
    except installer.InstallError as e:
        print('ERROR:', e); return 1
    return 0


if __name__ == '__main__':
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv[1:]))
    import gui
    gui.main()
