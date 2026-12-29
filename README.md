# py-exodus

A Python 3 / Pygame-CE reimplementation of *Ultima III: Exodus* (1983), by Richard Garriott and Origin Systems. It plays the whole game, from forming a party to the fall of Exodus, and adds two helpers: **Auto-Combat**, which fights battles for you, and **Full Autoplay**, a watch mode that plays the entire game on its own.

## What it's based on

- **[gdx-exodus](https://github.com/pantinor/gdx-exodus)** (Paul Antinori's Java/LibGDX version): py-exodus began as a Python port of it. None of its files ship any more; the MIDI soundtrack was transcoded from the MIDI files it carries.
- **The 1983 documentation:** the Book of Lore is the original *Book of Play*, *Book of Amber Runes* and *Ancient Liturgy of Truth*, with the command list from the Apple reference card, checked word by word against scans of the 1983 printings.
- **LairWare's Mac port of Ultima III** (MIT): py-exodus's game logic was audited against it line by line. Its EGA and C64 tile sets and its intro and View data are used.
- **The C64 original:** py-exodus's game logic was also audited against it. Its words are py-exodus's messages and shop talk, and through the c64-u3 research project it supplies the optional C64 look: tiles, SID music, wireframe dungeon, event scenes and font.
- **The NES and Game Boy Color versions:** compared with the others to settle disagreements, mainly over the combat numbers (see [Rules decisions](#rules-decisions)).

## Features

- **The complete game:** Sosaria and Ambrosia, towns, castles, dungeons, moongates, ships, the whirlpool, the Marks, the Exotics, the Cards and the Castle of Death.
- **The original's look and sound, or py-exodus's:** the music and sound effects are the original game's, and py-exodus has its own interface, title art, dungeon view and event pictures over the PC EGA tiles. One setting (**Settings → Look and Sound**, or `--look`) picks py-exodus's look, the C64 original's (C64 tiles, SID music, wireframe dungeon, scenes and font; `--c64` for short), or Custom, where each of the five is set on its own.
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

### Command-line options

| Flag | Effect |
|---|---|
| `--autoplay` | Start in Full Autoplay. |
| `--stop-before-exodus` | Autoplay stops at the Castle of Death's gate, so you play the final fight yourself. It stops there once in each game; `F9` then sends it in. |
| `--autoplay-mode NAME` | `walkthrough` (default) or `discovery` (see Autoplay below). |
| `--autoplay-version NAME` | `2.0` (default) or `1.0`, the autoplay of py-exodus 1.0 (see Autoplay below). |
| `--look NAME` | Look and sound: `pyexodus` (default), `c64` (the five below at the C64 original's) or `custom` (each as set on its own). |
| `--c64` | Short for `--look c64`. |
| `--tiles NAME` | Tile set: `ega` (default) or `c64`. |
| `--music NAME` | Soundtrack: `midi` (default) or `sid` (the C64's). |
| `--dungeon NAME` | Dungeon view: `stone` (default) or `c64` (the C64's wireframe). |
| `--vignettes NAME` | Event pictures: `ours` (default) or `c64` (the C64's scenes). |
| `--font NAME` | Message font: `barlow` (default) or `c64` (the C64's 8x8). |
| `--trace` | Record the game, your keys and autoplay's, to `traces/` (in the folder you run from), or to `--trace-dir DIR`. |

For the five from `--tiles` to `--font`, `NAME` may be `list` to print the choices. The **Settings** screen, on the main menu or with `F10` in a game, sets the look and sound, **Save on Death**, the **Quest Tracker** and whether **Autoplay** plays as Walkthrough or Discovery (that one from the main menu only). Settings are kept for next time, and a flag on the command line wins for that run. The other autoplay flags and `--trace` are on the command line only.

The **Roster** starts a new party in one press, with autoplay on: `1` is the **Optimized Party** (two Thieves, a Barbarian and a Druid) and `2` the **Standard Party** (a Thief, a Fighter, a Cleric and a Wizard), each with random names. If you have a party it asks first, because this ends its game and sends it back to the roster. It changes nothing if the roster has no room for four more. To watch the party you have, choose Journey Onward and press `F9`.

## Controls

- **Movement:** arrow keys or the numpad.
- **Commands:** Ultima III's single-letter commands (`A`ttack, `B`oard, `C`ast, `E`nter, `G`et, and so on), listed in the Book of Lore (`F1`) and on the command card (`F3`).
- **`Space`** passes a turn, in a fight too. **`Enter`/`Space`** confirm, **`Esc`** cancels.
- **`TAB`** (or `F2`): Auto-Combat on or off.
- **`F9`:** Full Autoplay on or off; `[` and `]` change its speed. **`F8`:** autoplay until the next goal, then stop.
- **`F5`:** the notebook, kept for you in every game: the clues you have heard, by topic (ticked off as you follow them up), the places you have found, and what you have learned of the dungeons. New entries pop up over the map, except while Walkthrough autoplay is playing.
- **`F6`:** the quest tracker under the map, on or off (also in Settings). Off, for a first game: your last clues take its place, and Ztats shows only the Marks and Cards you hold. While autoplay runs, its mode picks the panel, the tracker for Walkthrough and the clues for Discovery; `F6` then switches it for that run only, and your own choice is back when autoplay stops.
- **The strip under the quest tracker** keeps your latest clue and find on screen.
- **The messages** show each command after a yellow prompt; a step repeated is counted on its line (`North x6`).
- **The mini-map** beside the messages shows the map you are on, land, town, castle or dungeon level. It fills in as you explore, or all at once when you peer at a gem, and is remembered for your next visit.
- **`F10`:** Settings, over the game: it waits, and goes on where it was. The cheats are there too (no fights, no damage, unlimited MP, unlimited supplies, heal party). They last for this run only and are never saved.

**Saving:** one save slot, saved automatically on entering a town, castle, dungeon or Ambrosia, and when a member dies (turn **Settings → Save on Death** off to keep the last save instead); `Q` also saves on Sosaria. Saves live in `%APPDATA%\py-exodus` (Windows), `~/Library/Application Support/py-exodus` (macOS) or `~/.local/share/py-exodus` (Linux); set `PY_EXODUS_SAVE_DIR` to use another folder. Autoplay never saves on its own, so a watched run leaves your save alone; `Q` still saves if you press it, and a party autoplay forms for you is written to the roster.

## Autoplay

**Auto-Combat** follows LairWare's auto-combat (heal the wounded, attack the nearest, step back when hurt), with a few additions: a lagging member gets the killing blows, casters below level 25 open with area spells, Wizards use area spells against big groups, and Wizards cast Fulgar at sea.

**Full Autoplay** plays the whole game: it outfits the party and levels it up, takes the Mark of Kings and the other Marks, digs up the Exotics, captures a pirate's ship, sails through the whirlpool to Ambrosia for the Cards and stats, then passes the Great Earth Serpent and wins in the Castle of Death. It plays any party of races and classes, working from what each member can cast and do. The Autoplay box under the map shows its goal, what it is doing now, and its route.

**Two versions.** **Autoplay 2.0**, the default, was written from scratch for 1.1. One half of it plans, with a single tree of quest goals; the other half looks at the game and presses the keys. It weighs each trip by what it costs and what it is worth: when to hunt, heal, shop, visit Lord British or raid a dungeon for gold. **Autoplay 1.0**, the one py-exodus 1.0 came with, is still there with `--autoplay-version 1.0`. A saved game stays with the autoplay that first played it.

**Two modes.** **Walkthrough** (the default) knows the whole game and goes the shortest way. **Discovery** (`--autoplay-mode discovery`, or Settings) knows only what it has seen or been told, beyond what came in the original's box: the Book of Lore and the cloth map, which shows the land but marks no town, castle or dungeon. It explores by land and sea, talks its way through the towns, buys pub and oracle lines, tastes the fountains and touches the rods in dungeons it doesn't know, and acts only on the clues it has found. (2.0 also finds the moongates for itself; 1.0 knows them from the start. And where two choices are equally good, 2.0 lets the dice decide, so no two new games explore quite alike.) What it learns pops up over the map and goes into the notebook (**`F5`**), which is kept with the save. A Discovery game takes about twice as long as a Walkthrough.

**Results**, games won with no cheats (December 2026):

| Party | 2.0 Walkthrough | 2.0 Discovery | 1.0 Walkthrough | 1.0 Discovery |
|---|---|---|---|---|
| Optimized Party: two Thieves, a Barbarian and a Druid | 196 of 200 | 187 of 200 | | |
| Standard Party: a Thief, a Fighter, a Cleric and a Wizard | 198 of 200 | 180 of 200 | 98 of 100 | 98 of 100 |
| Random, with a sensible mix of classes and good stats | 199 of 200 | 169 of 200 | 98 of 100 | 92 of 100 |

2.0 had never seen its seeds before. 1.0 played the seeds it was tuned on, so its numbers are a bit flattering. On 50 seeds new to both, 1.0 won 47 in Walkthrough and 43 in Discovery, and an earlier 2.0 won 48 and 41.

Fully random parties (any race, class and stats, with at least one member who can heal) have only played an earlier 2.0. It won 94 of 100 in Walkthrough and 65 in Discovery. 1.0 won 97 and 86, so it is the safer pick for them in Discovery.

With the Optimized Party, 2.0 typically wins in about 37,000 turns, or 76,000 in Discovery. Most lost games end early, with the party at level 5 or below. The Optimized Party won a tournament of all 875 line-ups of four classes with a healer. A party with no healer has a much harder time. `scripts/reset_new_game.py` writes the Optimized Party to the roster, or the Standard Party with `--autoplay-version 1.0`.

**Headless batches** play many games without a window, and a seed replays the same game every time. For 2.0: `uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 4 --out traces/batch` (`--discovery`, `--party randomish`). For 1.0: `uv run python -m py_exodus.autoplay.batch --seeds 0-99 --workers 4 --out-dir traces/batch`, with more kinds of party to choose from.

**Play a moment:** `uv run python scripts/ap2_moment.py --seed 913 --play` plays a batch seed of 2.0 to its first death (or to `--turn N`), saves it in a folder of its own and opens the game there: choose Journey Onward and take over. Your own save is left alone. `--resume` alone goes on with the last moment played. For 1.0 it is `uv run python -m py_exodus.autoplay.moment`.

The [tinkering guide](docs/tinkering.md) has the rest, and says which tools are for which autoplay. Autoplay 2.0's plans and costs are text files you can change: [here is what is in them](docs/autoplay-2-data.md).

## Rules decisions

Where the versions disagree, these are py-exodus's choices and what they are based on:

| Decision | Basis |
|---|---|
| Combat, trap and chest-gold numbers (location bonus, acid and bomb traps, armour roll, monster hit, chest gold) use the original's decimal values | C64, NES and GBC agree; LairWare read the C64's decimal constants as binary |
| The player's to-hit roll and the strength term of player damage | LairWare, NES and GBC agree; the C64's to-hit roll is a 1983 bug (DEX 41+ always hits) |
| Stealing uses the C64's roll; the Alchemist keeps its bonus | C64 for the roll; the Book of Lore, LairWare and GBC for the bonus |
| The Castle of Death's fireball | C64 (GBC agrees) |
| A swing at empty air prints `MISSED!` | C64 |
| A shrine asks for another offering after `SHAZAM!` | C64 (LairWare takes one offering a visit) |
| Perinian Depths level 4 has empty floor at (15,6) | C64 (its four mirrored quarters all have floor there) |
| Messages, prompts and shop talk | C64's text, with a few slips in its data corrected (Faun to Fawn, some misspellings and stray fragments) |
| No spell menu: cast by the spell's letter from the spell book | C64 |
| A spell cast in the wrong place or on the wrong target spends its MP and prints `FAILED!`; a heal on a member who can't use it spends its MP for nothing | C64 and LairWare |
| In a fight, `M.P. TOO LOW!` and `NOT A MAGE!` cost the member's turn | C64 (LairWare charges only the first) |
| The light spells can be cast anywhere, and one cast in a dungeon fight burns on after it | C64 and LairWare |
| Of two members equally near, a monster goes for the later in line | C64 (LairWare the earlier) |
| Inserting a Card asks for a direction first | C64 and LairWare |
| The dungeon travel spells land on any row or column as likely | C64 (LairWare's dice favour the first row and column) |
| A party can back through a dungeon door | LairWare (the C64 refuses it) |
| Mittar, Sanctu and Sanctu Mani roll the C64's dice (16-31 or 48-55, 11-30, 21-100) | C64 (LairWare's each reach one further); a Sanctu Mani of 100 heals 100, not the C64's 0 |
| Mentar does twice the caster's INT | C64 (LairWare uses INT once) |
| A ration lasts exactly 10 ticks; a starving member loses 5 HP every 10th tick | C64 (LairWare: 9.9 ticks, and 5 HP every tick) |
| Druids regain 2 MP per tick | The Book of Lore |
| New characters own a Dagger and Cloth armour but must ready and wear them | C64 (LairWare readies them) |
| Names have up to 13 letters, always in capitals | The Book of Lore (LairWare allows 12) |
| Casters start with full MP | py-exodus choice (the C64 and LairWare start at 0) |
| Eight guards answer a fight in town | The original; other townsfolk come alone, as in LairWare |
| Wandering monsters come at the C64's chance (6 in 256 a turn) and odds, among the monsters the party's average level is ready for, measured by the original's XP values; from level 6 every type wanders | py-exodus rule (LairWare limits a weak party to Orcs, Thieves and Skeletons); a new game starts with none, as in LairWare |
| Monster names (Brigand, Goblin, Devil and the rest) follow the C64: chosen when printed, by the party's position; a pirate ship's crew are Thieves | C64 (LairWare rolls the name when the monster appears) |
| The dungeon's encounter and monster rolls | C64 (LairWare's dice each run one higher) |
| Wandering monsters, dungeon encounters and monster spells roll as the C64 does, a random byte reduced to the roll's range: 6 in 256 a turn on Sosaria, 2 to 9 in 256 a step in a dungeon, and a spell 1 time in 4 | C64 |
| The Time Lord and the misty writing are seen once | C64 (LairWare repeats them) |
| The wind's roll can bring the same wind (or calm) again | C64 (LairWare always changes it) |
| Turns count in dungeons too, one a command | C64 (LairWare stops the count there; the C64 counts some commands twice, a bug not kept) |
| The wind and the whirlpool keep the C64's time: called once a command and about 8 times a second while waiting (the wind rolls every 9th call, the whirlpool moves every 4th; no wind in fights); an idle party passes after about 4.7 s, 17 s in a dungeon | C64 (LairWare's wind rolls about a third as often) |
| What the map view hides behind forest, mountains and walls | The original's sight, where the C64 and LairWare agree (gdx-exodus used its own) |
| The game ends when Exodus falls, with an added victory page | The 8-bit originals (LairWare lets you play on) |
| A dungeon trap is avoided on a good DEX roll | LairWare bug fixed: it avoids the trap on a failed roll |
| A force field lets the party through only when every member, the dead included, has the Mark of Force; else the first without it takes 99 | C64 (LairWare has a bug: one marked member early in the party lets everyone through) |
| Cancelling Fal Divi's second spell costs nothing more | LairWare bug fixed: a cancel charges 70 MP |
| The red-hot rod doesn't brand the dead | LairWare bug fixed: it brands any member, dead or alive |
| A healer asks whom before taking gold, and charges only when the cure works | py-exodus choice (LairWare takes the gold first) |
| `Q` saves only on Sosaria | C64 |
| No starter party; saves in JSON | py-exodus choices |
| The dungeon's Stone view and the event pictures | py-exodus's own look; the C64's are optional |

Everything else follows full logic audits against LairWare's Mac port and the C64 original; where those two differ and nothing above covers it, the difference is an open question ([`docs/analysis/open-questions.md`](docs/analysis/open-questions.md)). The decisions and audit notes are in [`docs/`](docs/), and small known differences are listed in [`docs/analysis/known-differences.md`](docs/analysis/known-differences.md).

## Development

- **Tinkering:** [`docs/tinkering.md`](docs/tinkering.md) is the guide to the tools: playing and comparing batches of games, reading traces, stepping into a game at any moment, driving the game from a few lines of Python ([`examples/`](examples/)), and the format of every file: saves, maps, tiles, shops and the rest. [`docs/autoplay-2-data.md`](docs/autoplay-2-data.md) explains the files Autoplay 2.0 plans by: its quests, costs, clues and hunting grounds.
- **Tests:** `uv run python -m pytest`, on Python 3.15, which uv picks for you ([`.python-version`](.python-version)).
- **Builds:** `.github/workflows/release.yml` builds the downloads with PyInstaller (`packaging/`) whenever a `v*` tag is pushed.
- **Tools:** `scripts/readme_screenshots.py` renders the README screenshots; `scripts/render_maps.py` renders the maps to PNGs.

## Credits

- **Original game:** [*Ultima III: Exodus*](https://wiki.ultimacodex.com/wiki/Ultima_III:_Exodus) (1983) by Richard Garriott and Origin Systems.
- **Code:** written by AI, directed and play-tested by John B. Fleming. GLM and Gemini got the earliest versions running; Claude (Anthropic) built them into 1.0.
- **Music:** composed by Kenneth W. Arnold for the original game. Both soundtracks, MIDI and C64 SID, play his score.
- **Versions and research:** gdx-exodus by Paul Antinori, LairWare's Mac port by Leon McNeill, and the c64-u3 research project.
- **Font:** [Barlow Semi Condensed](https://github.com/jpt/barlow) (SIL Open Font License).

## License

py-exodus's own code is [MIT](LICENSE). Material from elsewhere keeps its own terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). That covers LairWare's port (MIT), the Barlow font (OFL) and the original game's own material (its maps, data, Book of Lore and music); gdx-exodus, which py-exodus began as a port of, publishes no license, and none of its files ship. *Ultima III: Exodus* itself remains copyright © Richard Garriott / Origin Systems. This is an unofficial, non-commercial fan port.
