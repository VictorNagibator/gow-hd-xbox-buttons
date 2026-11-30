<p align="center"><img src="assets/icon.png" width="96" alt=""></p>

<h1 align="center">Xbox Button Prompts for God of War Collection</h1>

<p align="center">
Shows <b>Xbox buttons</b> instead of PlayStation symbols in <b>God of War HD</b> and <b>God of War II HD</b><br>
(God of War Collection, PS3, played in the <a href="https://rpcs3.net">RPCS3</a> emulator).<br>
Switch it on and off at any time in RPCS3's patch manager.
</p>

<p align="center"><img src="docs/images/preview.png" alt="PlayStation symbols vs. Xbox buttons"></p>

## What changes

| PlayStation | Xbox | Where |
|---|---|---|
| ✕ ○ □ △ | **A B X Y** in Xbox colours (green, red, blue, yellow) | every prompt, menus, tutorials, QTEs |
| L1 R1 / L2 R2 / L3 R3 | **LB RB / LT RT / LS RS** | HUD, pause and upgrade menus |
| the 3D ○ over grabbable enemies (God of War) | a red 3D **B** | in game |
| ✕ = SELECT | **A** = SELECT | the collection's game-select menu |

The game itself is not altered: the installer adds a modified *copy* of the interface files next
to the original ones, and the RPCS3 patch tells the game to load that copy. Untick the patch and
the game uses the original files again.

## Requirements

- **God of War Collection, European disc version `BCES00791`**, as an extracted game folder or a
  **decrypted** ISO. English is the main target; the Russian fan translation is supported too.
- **Update 01.01** installed in RPCS3 (the PPU patch addresses are for this version).
- RPCS3 (any recent build).
- About 150 MB of free space next to the game (300 MB more, plus the game size, when extracting an ISO).

Other versions of the collection (`BCUS98229`, `NPUA`/`NPEA` digital releases, …) are **not**
supported: their executables differ, and the installer refuses them.

## Install

1. **Download** the latest release:
   - `GoW-Xbox-Buttons.exe`: just run it (Windows, nothing else needed), **or**
   - the source zip: run `Start.bat` (Windows) or `./start.sh` (Linux/macOS). These need
     [Python 3.8+](https://www.python.org/downloads/); Pillow is installed automatically.
2. **Game:** click **Folder…** and choose the game folder (the one that contains `PS3_GAME`), or
   **ISO…** and choose a decrypted ISO. An ISO is first extracted to a folder (RPCS3 runs the
   game from there: *File → Add Games*).
3. **RPCS3:** the folder is usually detected automatically; otherwise click **Browse…** and pick
   the folder that contains `rpcs3.exe` (on Linux: `~/.config/rpcs3`).
4. Click **Install**. It takes about half a minute.
5. In RPCS3: right-click the game → **Manage Game Patches**, tick
   **Xbox button prompts (A/B/X/Y, LB/RB/LT/RT/LS/RS)** for all three entries and press **Save**:
   - *God of War® Collection*: the game-select menu
   - *God of War: HD*
   - *God of War: II HD*

<p align="center"><img src="docs/images/installer.png" width="560" alt="The installer window"></p>

### Turn it off / uninstall

- **Turn off:** untick the patches in *Manage Game Patches*. The original prompts are back.
- **Uninstall:** open the tool and press **Uninstall**. It restores the game archives byte for
  byte from the backups it made and removes its entries from RPCS3's patch list.

### Command line

```
python src/main.py install   "<game folder or .iso>" [--rpcs3 <RPCS3 folder>] [--extract-to <folder>]
python src/main.py uninstall "<game folder>"          [--rpcs3 <RPCS3 folder>]
python src/main.py status    "<game folder>"
```

## Troubleshooting

| Problem | Fix |
|---|---|
| *"Only BCES00791 is supported"* | Your copy is a different release; see Requirements. |
| *"… not readable … encrypted"* | The ISO is an encrypted (Redump-style) dump. Decrypt it first, or use an extracted folder. |
| The patch is not in *Manage Game Patches* | Choose the right RPCS3 folder and press Install again. The entries are written to `patches/imported_patch.yml`; you can also copy them by hand from [`patches/imported_patch.yml`](patches/imported_patch.yml). |
| Patch is listed but nothing changes | Install update 01.01 for BCES00791 (*File → Install Packages/Raps/Edats*) and start the game once so RPCS3 decrypts it. |
| Symbols disappeared but no letters appear | The patch is on but the files are missing (for example after the game was re-copied): press Install again. |
| Anything else | Press Uninstall to go back to the original files, and open an issue with the log text from the tool. |

## How it works

The HD collection still uses the PS2 interface data (*FLP* layouts, meshes and fonts) inside
`gow1.psarc` / `gow2.psarc`, but draws the meshes from Bluepoint's PS3 copies (*GMDL*). The game
picks the interface files by a language letter (`r_permu`, `r_shellu`, `r_plocu` for English).

- **Installer:** copies those files to a new language letter **X** (`r_permx`, …), with every
  internal name renamed to match. It appends them to the archives without moving the original
  data. The archive header is backed up, so uninstall is exact.
- **RPCS3 patch:** one PPU patch per executable makes the language function return `X`. The
  game-select menu gets its images from a new `/data/X/` folder.
- **Face buttons:** each symbol mesh (✕○□△) is rebuilt in place as flat letter geometry with the
  same vertex budget and recoloured. The HD renderer tints only untextured meshes, so font glyphs
  would stay white.
- **Shoulder buttons:** the static labels "L1"… get Latin glyphs from the same font. The glyphs
  are found by comparing images with the untouched French font, which also makes translated fonts
  work. In God of War II these texts come from strings in the UI scripts, which are rewritten.
- **Grab prompt:** the 3D ring model `Minigamecircle` becomes a two-sided **B**.

Code overview (`src/`):

| File | Role |
|---|---|
| `main.py`, `gui.py` | entry point (command line / window) |
| `installer.py` | checks, ISO extraction, backups, install / uninstall |
| `builder.py` | builds the modified files from the game's own archives |
| `patch_gow1.py`, `patch_gow2.py` | the interface edits for each game |
| `letters.py`, `minigame.py` | letter geometry, the 3D grab prompt |
| `launcher_menu.py` | game-select menu images |
| `fontmatch.py` | finds Latin glyphs in (possibly translated) fonts |
| `rpcs3.py` | patch entries, RPCS3 folder and update checks |
| `psarc.py`, `psarc_add.py`, `iso.py`, `sfo.py` | PSARC archives, ISO 9660, PARAM.SFO |
| `flp.py`, `slabel.py`, `flpscript.py`, `mesh.py`, `gmdl.py`, `wadutil.py`, `gtf_lite.py` | game file formats |

Tests: `python tests/test_iso.py`, `python tests/test_rpcs3.py`.

Build the Windows executable: `build_exe.bat` (uses PyInstaller).

## Tested

- BCES00791 with update 01.01 in RPCS3 0.0.43, with the Russian fan translation: both games and
  the menu were checked in play (prompts, menus, QTEs, grab prompt, shoulder buttons).
- The interface patches were also run on the untouched stock language files (same layout as the
  English ones). Reports from players of the English version are welcome.

## Credits

- File format research builds on [god_of_war_browser](https://github.com/mogaika/god_of_war_browser) by mogaika.
- [RPCS3](https://rpcs3.net) team for the emulator and its patch system.

## Legal

This project contains **no game data**. Everything it changes is built on your computer from your
own copy of the game. God of War is a trademark of Sony Interactive Entertainment; Xbox is a
trademark of Microsoft. This is an unofficial fan project, not affiliated with either.

Released under the [MIT License](LICENSE).
