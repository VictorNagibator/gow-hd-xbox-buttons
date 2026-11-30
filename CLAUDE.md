# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Python 3.8+ (Tkinter + Pillow) installer that swaps PlayStation button prompts for Xbox ones in
God of War Collection, **only the EU disc `BCES00791` with update 01.01**, running in RPCS3. It
builds everything from the user's own game files, and the repo must never contain game data. The
main target is the English version; the Russian fan translation must keep working too. The README,
code comments and UI text are all in English.

## Code standards

- Keep comments thorough. The binary formats and in-place patching are not obvious, so explain
  why each step exists: offsets, size and vertex budgets, invariants, and what a structure means.
  Don't just restate the code.
- Every module starts with a docstring that describes its role. Public functions get docstrings
  covering their arguments, return values and side effects.
- Keep the code clean and readable: small focused functions, clear names, no dead code or
  leftover debug output. Match the style of the surrounding code.

## Commands

```
python src/main.py                       # GUI
python src/main.py install   "<game folder | decrypted .iso>" [--rpcs3 DIR] [--extract-to DIR]
python src/main.py uninstall "<game folder>" [--rpcs3 DIR]
python src/main.py status    "<game folder>"
python tests/test_iso.py                 # tests are plain scripts (assert + print), no pytest
python tests/test_rpcs3.py
python tools/make_assets.py              # regenerate assets/icon.* and patches/imported_patch.yml
build_exe.bat                            # PyInstaller --onefile --windowed -> dist\GoW-Xbox-Buttons.exe
```

- Modules import each other flat (`import rpcs3`), so scripts put `src/` on `sys.path` themselves.
- The exe is built `--windowed`, so its CLI commands print nothing to a console. Test CLI output
  from source.
- After changing `rpcs3.PATCHES`, rerun `tools/make_assets.py`. `test_rpcs3.py` fails if
  `patches/imported_patch.yml` is out of date.

## Architecture

### How the mod switches on and off

The game picks its UI files by a language letter (`U` for English: `r_permu`, `r_shellu`,
`r_plocu`).

1. `builder.py` copies those files to a new letter **X**, renaming internal names to match, and
   applies the prompt edits.
2. `installer.py` appends the X files to `gow1.psarc` / `gow2.psarc` with `psarc_add.add_files()`:
   - Original entries keep their data and offsets.
   - The overwritten archive head is backed up to `PS3_GAME/USRDIR/xbox_buttons_backup/`, so
     `restore()` is byte-exact.
   - `bootloader.psarc` is small, so it is rebuilt with `rebuild()` from a full backup copy.
3. `rpcs3.py` merges PPU patches into RPCS3's `patches/imported_patch.yml`:
   - The patches make the language function return `X`, and point the launcher at `/data/X/`.
   - They are plain text between `# >>> TAG` marker comments, so other patches stay untouched and
     removal restores the file exactly.

Unticking the patch in RPCS3 brings back the stock prompts, because the originals are never
modified. Keep that invariant: never overwrite original archive entries.

### Prompt edits

- `patch_gow1.py` and `patch_gow2.py` work on FLP/mesh/GMDL. Each edit must keep the file sizes
  unchanged.
- **Face buttons (✕○□△):** the symbol meshes are rebuilt in place as flat letter geometry
  (`letters.py`) within the same vertex budget, then recoloured through the FLP material colour.
  The HD renderer tints only untextured meshes, so font glyphs would stay white.
- **L1/R1… labels:**
  - God of War uses static labels; Latin glyph slots come from `fontmatch.py`, which compares
    glyphs against the untouched French font. This is what makes translated fonts work.
  - God of War II sets these texts from UI script strings. They are rewritten in place, after
    first moving pooled string references (`flpscript.py`).
- **Grab prompt:** `minigame.py` turns the 3D `Minigamecircle` model into a two-sided **B**.
- **Launcher menu:** `launcher_menu.py` writes edited GTF images to `/data/X/`.

### File-format modules

`psarc`, `psarc_add`, `iso`, `sfo`, `flp`, `slabel`, `flpscript`, `mesh`, `gmdl`, `wadutil` and
`gtf_lite` are format readers and writers, built on mogaika's god_of_war_browser research.

`installer.py` is the single entry point used by both `gui.py` and `main.py`. It handles version
checks (BCES00791 only), ISO extraction, backups, verification and uninstall.

## Local environment notes

- The parent folder (`E:\Games\GOW 1-2`) holds the user's game copies, RPCS3 and scratch work.
  None of it belongs in the repo.
- The GitHub repo is private (`VictorNagibator/gow-hd-xbox-buttons`), and releases attach the
  built exe.
