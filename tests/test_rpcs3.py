"""Checks the RPCS3 patch-file merging: other patches survive, reinstalling does not duplicate,
removing restores the file exactly, and patches/imported_patch.yml matches src/rpcs3.py.
Run: python tests/test_rpcs3.py
"""
import os
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'src'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import rpcs3        # noqa: E402
import make_assets  # noqa: E402

OTHER = """Version: 1.2

PPU-e8e29268437430a42b01ccbdea814560150bc037:
  "Some other patch":
    Games:
      "God of War: HD":
        BCES00791: [ 01.01 ]
    Patch Version: 1.0
    Patch:
      - [ be32, 0x00001000, 0x60000000 ]

PPU-ffffffffffffffffffffffffffffffffffffffff:
  "Unrelated":
    Patch:
      - [ be32, 0x10, 0x0 ]
"""


def main():
    with tempfile.TemporaryDirectory() as emu:
        os.makedirs(os.path.join(emu, 'patches'))
        path = rpcs3.patch_file(emu)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(OTHER)
        rpcs3.install_patch(emu)
        rpcs3.install_patch(emu)                        # twice: must not duplicate
        text = open(path, encoding='utf-8').read()
        assert text.count(f'# >>> {rpcs3.TAG}') == len(rpcs3.PATCHES), text
        assert '"Some other patch"' in text and '"Unrelated"' in text
        assert text.count('PPU-e8e29268437430a42b01ccbdea814560150bc037:') == 1   # key reused, not repeated
        assert rpcs3.patch_installed(emu)
        rpcs3.remove_patch(emu)
        assert open(path, encoding='utf-8').read() == OTHER, 'remove did not restore the file'

        os.remove(path)                                 # fresh file: created, then emptied cleanly
        rpcs3.install_patch(emu)
        rpcs3.remove_patch(emu)
        assert open(path, encoding='utf-8').read().strip() == 'Version: 1.2'

    shipped = open(os.path.join(ROOT, 'patches', 'imported_patch.yml'), encoding='utf-8').read()
    assert shipped == make_assets.patch_yml(), 'patches/imported_patch.yml is stale: run tools/make_assets.py'
    print('rpcs3 patch file: OK')


if __name__ == '__main__':
    main()
