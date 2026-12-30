# py-exodus

A Python 3 / Pygame-CE reimplementation of *Ultima III: Exodus* (1983), by Richard Garriott and Origin Systems. It plays the whole game, from forming a party to the fall of Exodus, and adds two helpers: **Auto-Combat**, which fights battles for you, and **Full Autoplay**, a watch mode that plays the entire game on its own.

## What it's based on

- **[gdx-exodus](https://github.com/pantinor/gdx-exodus)** (Paul Antinori's Java/LibGDX version): py-exodus began as a Python port of it. None of its files ship any more; the MIDI soundtrack was transcoded from the MIDI files it carries.
- **The 1983 documentation:** the Book of Lore is the original *Book of Play*, *Book of Amber Runes* and *Ancient Liturgy of Truth*, with the command list from the Apple reference card, checked word by word against scans of the 1983 printings.
- **LairWare's Mac port of Ultima III** (MIT): py-exodus's game logic was audited against it line by line. Its EGA and C64 tile sets and its intro and View data are used.
- **The C64 original:** py-exodus's game logic was also audited against it. Its words are py-exodus's messages and shop talk, and through the c64-u3 research project it supplies the optional C64 look: tiles, SID music, wireframe dungeon, event scenes and font.
- **The NES and Game Boy Color versions:** compared with the others to settle disagreements, mainly over the combat numbers (see [Rules](#rules)).

## Features

- **The complete game:** Sosaria and Ambrosia, towns, castles, dungeons, moongates, ships, the whirlpool, the Marks, the Exotics, the Cards and the Castle of Death.
- **The original's look and sound, or py-exodus's:** the music and sound effects are the original game's, and py-exodus has its own interface, title art, dungeon view and event pictures over the PC EGA tiles. One setting (**Settings → Look and Sound**) picks py-exodus's look, the C64 original's (tiles, SID music, wireframe dungeon, scenes and font), or Custom, where each of the five is set on its own.
- **Auto-Combat (`TAB`):** fights battles for you; take back control at any moment.
- **Full Autoplay (`F9`):** plays the whole game through the real interface, pressing the same keys you would, either knowing the way (Walkthrough) or finding it out (Discovery). **`F8`** plays just until the next goal, to skip a dull stretch.
- **A map that fills in:** a mini-map of wherever you are, land, town, castle or dungeon level, drawn as you explore and remembered. New to the game? Switch the quest tracker off (`F6`) and nothing on screen gives the quest away.
- **Help in the game:** the Book of Lore (`F1`), a command card (`F3`), spell cards (`F4`) and a notebook that collects your clues and finds (`F5`).

## Screenshots

| The intro | The View | The main menu |
|---|---|---|
| ![The intro: the py-exodus title art, Ultima III by Lord British, the credits and the party facing the dragon](docs/screenshots/intro.png) | ![The View: the title over a strip of Sosaria with castles, a ship and daemons](docs/screenshots/view.png) | ![The main menu, with the version in the corner](docs/screenshots/menu.png) |

| Sosaria | A dungeon |
|---|---|
| ![Sosaria: the party's ship on a wooded coast, with a town and a second ship nearby; the party, the mini-map and the messages at the right, the quest tracker and the latest clue and find below](docs/screenshots/sosaria.png) | ![The Mines of Morinia, level 1: a ladder up and down, torchlit stone passages, and the mini-map of the level](docs/screenshots/dungeon.png) |

| Sosaria, C64 original | A dungeon, C64 original |
|---|---|
| ![The same Sosaria moment in the C64 original's look](docs/screenshots/sosaria_c64.png) | ![The same dungeon moment in the C64 original's wireframe view](docs/screenshots/dungeon_c64.png) |

| Settings | Settings with the C64 original's look |
|---|---|
| ![The Settings screen at its defaults](docs/screenshots/settings.png) | ![The Settings screen with Look and Sound at C64, its five rows greyed out at their C64 values](docs/screenshots/settings_c64.png) |

| The party and roster | A new character |
|---|---|
| ![The party: four party cards, the roster list and a character sheet](docs/screenshots/roster.png) | ![New character: the step-by-step character creator](docs/screenshots/creation.png) |

| The notebook (`F5`): the quest | The notebook: every clue heard |
|---|---|
| ![The notebook's Quest page: clues about the Snake, the Marks, the Exotics, Ambrosia and the Time Lord, each with where it was heard, and ticked once followed up](docs/screenshots/notebook_quest.png) | ![The notebook's Log page: fifty-five clues, word for word, each with its town](docs/screenshots/notebook_log.png) |

| Ztats (`Z`) | Peer at a gem (`P`) |
|---|---|
| ![Ztats: the Druid's full sheet over the map](docs/screenshots/ztats.png) | ![Peer: the whole of Sosaria in shrunken tiles](docs/screenshots/peer.png) |

| The Book of Lore (`F1`) | A spread |
|---|---|
| ![The Book of Lore's contents page](docs/screenshots/book_contents.png) | ![An open-book spread of the Combat chapter](docs/screenshots/book_spread.png) |

| Commands card (`F3`) | Spell cards (`F4`) |
|---|---|
| ![The commands card](docs/screenshots/card_commands.png) | ![The Wizard spells card](docs/screenshots/card_wizard.png) |

| Event pictures: py-exodus's (above) and the C64 original's (below) |
|---|
| ![py-exodus's pictures: a fountain, the red-hot rod that leaves a Mark, and a golden ankh in a shrine](docs/screenshots/pictures.png) |
| ![The C64 original's scenes for the same three](docs/screenshots/pictures_c64.png) |

## Videos

- **[Trailer](https://youtu.be/dP7p3JGvkpU)** (3 minutes)
- **[A whole game in Discovery mode](https://youtu.be/v4guSsdH9WU)** (2 h 37 min, with chapters): autoplay starts with only the Book of Lore and the cloth map, and finds out the rest. Or **[the same game as a timelapse](https://youtu.be/SLGcpRSfr6Q)** (4 minutes).
- **[A whole game in Walkthrough mode](https://youtu.be/onaR90_jIc4)** (1 h 5 min, with chapters), with a party rolled at random, recorded on beta 5. The same game **[in the C64 original's look](https://youtu.be/GRbeHl31TB8)**, or as a timelapse **[in py-exodus's look](https://youtu.be/zFIQWPly5_8)** or **[the C64's](https://youtu.be/uXXPsL3qsRA)**.
- **[The Tinker's Trailer](https://youtu.be/l9_E0DbpNhw)** (4 minutes): taking the game apart, from a lost batch game to its fix, for people who like a terminal. The guide to the tools is [here](docs/tinkering.md).
- **[A Very Ultima III Christmas](https://youtu.be/uNPG6ZoilZI)** (1 minute): the Ranger paints a Christmas scene in the game's tiles, one step for each eighth note of Jingle Bells. [`examples/christmas.py`](examples/christmas.py) plays it on your own screen, and `--c64` draws it in the Commodore 64's tiles.
- **[Santa Visits Ultima III](https://youtu.be/henr2SS0X5w)** (2 minutes): the same scene in the Commodore 64's tiles, with a sleigh at the windows and Santa bringing the presents by moongate.

## Download

Ready-to-play builds are attached to each [release](https://github.com/jbff/py-exodus/releases), with no Python needed:

- **Windows:** `…-windows-setup.exe` (installer) or `…-windows-portable.zip`.
- **macOS:** `…-macos-arm64.dmg` (Apple silicon) or `…-macos-intel.dmg`. Drag py-exodus to Applications.
- **Linux:** `…-linux-x86_64.tar.gz`. Unpack it and run `py-exodus/py-exodus`. Sound needs PortAudio (`libportaudio2` on Debian and Ubuntu).

The builds aren't code-signed, so the system warns on first launch:
- **Windows SmartScreen:** click **More info**, then **Run anyway**.
- **macOS:** open the app once, then go to System Settings → Privacy & Security and click **Open Anyway**. If macOS says the app "is damaged", run `xattr -dr com.apple.quarantine /Applications/py-exodus.app` in Terminal.

## Running from source

Needs Python 3.11 or later. With [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/jbff/py-exodus.git
cd py-exodus
uv sync
uv run exodus
```

Without uv: `pip install pygame-ce sounddevice soundfile`, then `python3 -m py_exodus`.

The [command-line options](docs/tinkering.md#command-line-options) are in the tinkering guide.

## Playing

To watch a party play the whole game, press `1` or `2` on the **Roster**: `1` is the **Optimized Party** (two Thieves, a Barbarian and a Druid) and `2` the **Standard Party** (a Thief, a Fighter, a Cleric and a Wizard). If you already have a party it asks first, because this ends its game and sends it back to the roster. To watch the party you have, choose Journey Onward and press `F9`.

- **Movement:** arrow keys or the numpad.
- **Commands:** Ultima III's single-letter commands (`A`ttack, `B`oard, `C`ast, `E`nter, `G`et, and so on), listed in the Book of Lore and on the command card.
- **`Space`** passes a turn, in a fight too. **`Enter`/`Space`** confirm, **`Esc`** cancels.
- **`TAB`** (or `F2`): Auto-Combat on or off.
- **`F9`:** Full Autoplay on or off; `[` and `]` change its speed. **`F8`:** autoplay until the next goal, then stop.
- **`F1`:** the Book of Lore. **`F3`:** the command card. **`F4`:** the spell cards.
- **`F5`:** the notebook, kept for you in every game: the clues you have heard (ticked off as you follow them up), the places you have found, and what you have learned of the dungeons.
- **`F6`:** the quest tracker under the map, on or off. Turn it off for a first game, and your last clues take its place.
- **`F10`:** Settings, without leaving the game: the look and sound, saving, the quest tracker and the cheats (no fights, no damage, unlimited MP, unlimited supplies, heal party). Cheats last until you quit and are never saved.

**The mini-map** beside the messages shows the map you are on, land, town, castle or dungeon level. It fills in as you explore, or all at once when you peer at a gem, and is remembered for your next visit.

**Saving:** one save slot, saved automatically on entering a town, castle, dungeon or Ambrosia, and when a member dies (turn **Settings → Save on Death** off to keep the last save instead); `Q` also saves on Sosaria. Saves live in `%APPDATA%\py-exodus` (Windows), `~/Library/Application Support/py-exodus` (macOS) or `~/.local/share/py-exodus` (Linux). Autoplay never saves on its own, so watching your own party leaves your save alone unless you press `Q`.

## Autoplay

**Auto-Combat** follows LairWare's auto-combat (heal the wounded, attack the nearest, step back when hurt), with a few additions. It uses area spells against big groups, for example, and leaves the killing blows to members who have fallen behind in levels.

**Full Autoplay** plays the whole game: it outfits the party and levels it up, takes the Mark of Kings and the other Marks, digs up the Exotics, captures a pirate's ship, sails through the whirlpool to Ambrosia for the Cards and stats, then passes the Great Earth Serpent and wins in the Castle of Death. It plays any party of races and classes, working from what each member can cast and do. The Autoplay box under the map shows its goal, what it is doing now, and its route.

**Two versions.** **Autoplay 2.0**, the default, was written from scratch for 1.1. One half of it plans, with a single tree of quest goals; the other half looks at the game and presses the keys. It weighs each trip by what it costs and what it is worth: when to hunt, heal, shop, visit Lord British or raid a dungeon for gold. **Autoplay 1.0**, the one py-exodus 1.0 came with, can still be chosen [from the command line](docs/tinkering.md#command-line-options). A saved game stays with the autoplay that first played it.

**Two modes.** **Walkthrough** (the default) knows the whole game and goes the shortest way. **Discovery** (choose it in Settings on the main menu) knows only what it has seen or been told, beyond what came in the original's box: the Book of Lore and the cloth map, which shows the land but marks no town, castle or dungeon. It explores by land and sea, talks its way through the towns, buys pub and oracle lines, tastes the fountains and touches the rods in dungeons it doesn't know, and acts only on the clues it has found. What it learns goes into the notebook (`F5`). A Discovery game takes about twice as long as a Walkthrough.

**Results**, games won with no cheats (December 2026):

| Party | 2.0 Walkthrough | 2.0 Discovery | 1.0 Walkthrough | 1.0 Discovery |
|---|---|---|---|---|
| Optimized Party: two Thieves, a Barbarian and a Druid | 196 of 200 | 187 of 200 | | |
| Standard Party: a Thief, a Fighter, a Cleric and a Wizard | 198 of 200 | 180 of 200 | 98 of 100 | 98 of 100 |
| Random, with a sensible mix of classes and good stats | 199 of 200 | 169 of 200 | 98 of 100 | 92 of 100 |

2.0 had never seen these games' seeds before. 1.0 played the seeds it was tuned on, so its numbers are a bit flattering. Most lost games end early, with the party at level 5 or below. A party with no healer has a much harder time.

The [tinkering guide](docs/tinkering.md) shows how to play batches of games like these, watch one from any moment, and compare the two autoplays. Autoplay 2.0's plans and costs are text files you can change: [here is what is in them](docs/autoplay-2-data.md).

## Rules

The game's logic was checked line by line against LairWare's Mac port and the C64 original. Where they disagree, [Rules decisions](docs/rules-decisions.md) says which one py-exodus follows and why. Race and class rules follow the 1983 Book of Lore. A few things are py-exodus's own choice: casters start with full MP, for example, and there is no ready-made starter party.

## Development

- **Tinkering:** the [tinkering guide](docs/tinkering.md) covers the tools, driving the game from a few lines of Python ([`examples/`](examples/)), and the format of every file: saves, maps, tiles, shops and the rest.
- **Tests:** `uv run python -m pytest`, on Python 3.15, which uv picks for you ([`.python-version`](.python-version)).
- **Builds:** `.github/workflows/release.yml` builds the downloads with PyInstaller (`packaging/`) whenever a `v*` tag is pushed.
- **Notes:** rules research, [known differences](docs/analysis/known-differences.md) and [open questions](docs/analysis/open-questions.md) are in [`docs/analysis/`](docs/analysis/).

## Credits

- **Original game:** [*Ultima III: Exodus*](https://wiki.ultimacodex.com/wiki/Ultima_III:_Exodus) (1983) by Richard Garriott and Origin Systems.
- **Code:** written by AI, directed and play-tested by John B. Fleming. GLM and Gemini got the earliest versions running; Claude (Anthropic) built them into 1.0.
- **Music:** composed by Kenneth W. Arnold for the original game. Both soundtracks, MIDI and C64 SID, play his score.
- **Versions and research:** gdx-exodus by Paul Antinori, LairWare's Mac port by Leon McNeill, and the c64-u3 research project.
- **Font:** [Barlow Semi Condensed](https://github.com/jpt/barlow) (SIL Open Font License).

## License

py-exodus's own code is [MIT](LICENSE). Material from elsewhere keeps its own terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). That covers LairWare's port (MIT), the Barlow font (OFL) and the original game's own material (its maps, data, Book of Lore and music); gdx-exodus, which py-exodus began as a port of, publishes no license, and none of its files ship. *Ultima III: Exodus* itself remains copyright © Richard Garriott / Origin Systems. This is an unofficial, non-commercial fan port.
