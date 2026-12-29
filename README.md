# Nobunaga no Yabou: Shouseiroku with Power-Up Kit — English Translation

A fan translation of **Nobunaga no Yabou: Shouseiroku with Power-Up Kit** (信長の野望・将星録 with
パワーアップキット, Koei) for the PlayStation into English. *Shouseiroku* is the seventh *Nobunaga's
Ambition*: you lead a clan in Sengoku-era Japan on one large map of the country, send out units to
farm, trade, build, negotiate and plot, train your officers, and fight field battles and sieges to
unify the realm. It was never released in English; the Power-Up Kit edition adds scenarios,
castle and officer editors and more.

> **This is a full machine translation.** All of the game's text was translated from
> Japanese by an AI model, not by a human translator, and it has not been
> proofread by a fluent Japanese speaker. Expect occasional mistranslations, awkward
> phrasing and inconsistent terms. Corrections are welcome.

> **Beta.** Versions 0.9.x are beta releases: the whole game is in English, and the tutorial, the
> main map, the commands, lists, diplomacy, a field battle and a siege have been played in an
> emulator, but not every event and ending has been seen in game yet. Please report text that is cut off, overlaps or reads
> wrongly (a screenshot helps).

This repository contains the English text and the tools that build the patch.
It does **not** contain the game, any of its data, or the Japanese script — you need
your own copy of the game.

## Screenshots

| | | |
|:-:|:-:|:-:|
| ![Title menu](docs/screenshots/01_menu.png) | ![Scenario select](docs/screenshots/02_scenario.png) | ![Clan select](docs/screenshots/03_clan_select.png) |
| Title menu | Scenario select | Clan select |
| ![Main map](docs/screenshots/04_map.png) | ![Officer list](docs/screenshots/05_officer_list.png) | ![Biography](docs/screenshots/06_bio.png) |
| Main map | Officer list | Biography |
| ![Dialogue](docs/screenshots/07_dialogue.png) | ![Tutorial](docs/screenshots/08_tutorial.png) | ![Siege](docs/screenshots/09_siege.png) |
| Dialogue | Tutorial | Siege |

## What's translated

- All in-game text: dialogue, events, diplomacy and plots, notices, menus, forms, lists, the
  complete tutorial (6 chapters), the 600 officer biographies, the castle and treasure
  descriptions, the battle tales, the settings, save/load and editor screens.
- Names: officers (with macrons: Hōjō, Mōri, Ōuchi), princesses, clans, castles, treasures and
  offices. Names that do not fit their field are shortened.
- Text drawn as graphics: the field battle and siege command buttons, the weather, the list
  buttons and the small marks.
- A proportional English font (original drawings) with word wrap; windows, buttons and list
  columns laid out in pixels.

Not translated: the title logo (kept as the original artwork).

## Applying the patch (players)

1. Download the release zip (`Nobunaga_Shouseiroku_PUK_English_v<version>.zip`) from the Releases
   page. It contains the patch `nobunaga_shouseiroku_puk_en_v<version>.xdelta`, a `.cue` file and
   a README.txt.
2. You need an unmodified image of the Japanese disc (serial `SLPM-86194`) in the usual
   2-track BIN/CUE form (Redump). Only track 1 is patched:

   | Track 1 | |
   |---|---|
   | Size  | 589,218,336 bytes |
   | CRC32 | `75033F2B` |
   | MD5   | `8a9505b7795a36af6415409f80679945` |
   | SHA-1 | `789dc6121e0a3b970a68c68b0bbf8c3ba4d44510` |

   Track 2 (CD audio) is used unchanged.
3. Apply the patch to track 1 with an xdelta tool, e.g.
   [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher) or the command line:

   ```
   xdelta3 -d -s "Nobunaga no Yabou - Shouseiroku with Power-Up Kit (Japan) (Track 1).bin" nobunaga_shouseiroku_puk_en_v<version>.xdelta "Nobunaga no Yabou - Shouseiroku with Power-Up Kit (English v<version>) (Track 1).bin"
   ```

4. Put the zip's `Nobunaga no Yabou - Shouseiroku with Power-Up Kit (English v<version>).cue` next to
   the patched track 1 and the original track 2, and open the `.cue` in your emulator.

The patched disc has the same serial, so it uses the same memory card saves as the Japanese game.

## Building from source

Requirements: Python 3.10+, `xdelta3` (for the patch file).

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt
# copy both tracks of your disc into the repository folder as
#   nobunaga_shouseiroku_puk_track01.bin and nobunaga_shouseiroku_puk_track02.bin
.venv/bin/python tools/setup.py      # checks the disc, extracts script/ from it
.venv/bin/python tools/build.py      # writes build/nobunaga_shouseiroku_puk_en_track01.bin, a .cue and the .xdelta
```

`tools/setup.py` checks the disc's SHA-1 and generates `script/`, the Japanese text of your disc.
`script/` and `build/` are never committed.

To make a release package, run `.venv/bin/python tools/package.py <version>` after building.
No disc data is ever packaged.

## Repository layout

| Path | Contents |
|---|---|
| `tl/msg/` | English for the message files, one file per block |
| `tl/progstr/` | English for strings in the game program, by address |
| `tl/names/` | English names: officers, castles, treasures, offices |
| `tl/gfx.txt` | Text for the redrawn graphics |
| `tools/setup.py`, `tools/build.py` | Create `script/`; build the patched disc and the patch |
| `tools/tl.py`, `heads.py` | Validate translations (`show`, `check`, `stats`); name headers |
| `tools/iso.py`, `msgfile.py`, `text.py` | Disc image (ISO 9660, EDC/ECC), message file, text and word wrap |
| `tools/progstr.py`, `fmtlimit.py` | Program strings, format-string limits |
| `tools/vwf.py`, `pixfont.py`, `asm.py` | Proportional font (original drawings), layout patches, small MIPS assembler |
| `tools/names.py`, `namehook.py` | English names in the game |
| `tools/gfx.py`, `tinyfont.py` | Redraw the Japanese graphics from the disc with English text |
| `tools/package.py` | Makes the release zip (patch + .cue + README.txt with checksums) |
| `tools/dev/`, `tools/emu/` | Development helpers (tests, disassembly, DuckStation automation) |
| `docs/screenshots/` | README screenshots |

## Known issues

- Machine translation: some lines will read oddly, and terms may vary between messages.
- Many labels are abbreviated to fit the original fixed-width boxes (for example "Diplo.",
  "Comm.", "Ofcrs"), and some long officer names are cut in lists ("Utsunomiya Hirotsu.").
- Tested in DuckStation only.

## Credits

- Translation and hacking: [damon-daemon](https://github.com/damon-daemon)
- Nobunaga no Yabou: Shouseiroku with Power-Up Kit © Koei Tecmo. This is an unofficial fan
  project, not affiliated with or endorsed by Koei Tecmo. Please support the official releases.

## License

The tools, fonts, documentation and English translation text in this repository
are released under the [MIT License](LICENSE). This covers only original work in
this repository: the game itself and all of its content (code, Japanese text,
graphics, audio) are copyright Koei Tecmo and are not included or licensed here.
