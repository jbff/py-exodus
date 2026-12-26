# py-exodus

> **This is the `autoplay-2` branch, a workshop.** The released game is on [`master`](https://github.com/jbff/py-exodus/tree/master), whose changes are merged in here regularly.
>
> **What it's for:** Autoplay 2.0, a new Full Autoplay written from scratch to be simpler than the old one. It has two halves: one *plans*, with a single tree of quest goals, and the other is the *hands*, which look at the game and press the keys. Here it is the autoplay the game uses; the old one, Autoplay 1.0, can still be chosen on the Autoplay screen. This branch is to be merged back into `master`.
>
> **Where it stands (December 25, 2026):**
> - **7 of 8 stages done, and it wins.** The two halves now play whole games, from a new party to the fall of Exodus. Of 100 games played to the end (seeds 0-99), 96 were won.
> - **What it does:** hunts on circuits that pass where monsters pile up, heals with the Cleric's magic, opens chests by spell or by hand, eats, outfits itself at the smiths, has its dead raised, and visits Lord British as soon as the health the levels would add is worth the walk. Pirates and dragons are monsters like any other; cannon fire is a cost on a route, never a wall. It goes for one in sight once everyone has more hit points than two of its shots can take. A chest's trap and a walk under fire are weighed by the game's own odds against the gold they are for, or, when a danger needs that gold, against what the danger would cost if left alone.
> - **Below ground:** it packs food and torches for the trip, finds its way by the ladders, drinks at the fountains that heal and cure, and takes the Marks. It can raid a dungeon for gold too, but rarely finds that worth more than a hunt.
> - **At sea and by moongate:** when it needs a ship it hunts along the coast, where the pirates are, and takes the one they leave; it sails with the wind where there is no way by land, and digs up the Exotics. It reads the moons, waits for the gate it wants and rides it, or several in a row. From a land only its ship can leave it goes back to the mainland for a long rest, so that the loss of its ship can't strand it.
> - **Ambrosia and the Castle of Death:** it searches the sea for the whirlpool, takes a pirate's ship to get about and home again, finds the Cards and buys the stats it needs, the magic to cure poison first. Then it sails past the Great Earth Serpent, fights through the Castle and puts the Cards in.
> - **Discovery wins too:** the same game by a party that knows only what it has seen or been told. It takes about twice the turns of a party that knows the way. It starts from an empty map and notebook, learns places and clues by seeing and hearing them, explores by land and sea, talks its way through towns, in at the gate first and to nobody twice, and gets out past the guards when a fight sets them on it, lets out each prisoner and leaves once they are heard, buys pub and oracle lines, none twice, peers, tastes and touches in dungeons it doesn't know, digs on isles, names Ambrosia's shrines by what it finds in them, steps through any moongate in sight that leads somewhere new when it is fit and has the food for the way home, hears the wizard at Dawn, leaving past the guards with time stopped, and explores the Castle of Death on foot. Out of sight, people and monsters are remembered where they were last seen.
> - **Against the old autoplay:** on 50 new seeds (1024-1073) the new one won 48 games with the way known and 41 in Discovery, the old one 47 and 43. The new one still takes more turns: about 61,000 against 47,000, and 132,000 against 92,000 in Discovery.
> - **Still to come:** the last stage, and tuning: poor parties still die early, and some trips are longer than they need be.
>
> **Watch the hands:** `uv run python scripts/watch_hands.py --day --seed 1`
>
> **Watch a whole game:** `uv run python scripts/watch_ap2.py --seed 1 --win` (`--kit` stops it at all the Marks and Exotics, `--level 6` sooner still; `--discovery` lets it find out everything for itself)
>
> **Play with it in the game itself:** `uv run python -m py_exodus` has Autoplay 2.0 behind the usual keys (`F9`, `F8`, `[` and `]`, the Autoplay screen's Watch actions). Add `--autoplay-mode discovery` for a party that finds everything out: what it has learned is saved with the game.
>
> **Take over where it got into trouble:** `uv run python scripts/ap2_moment.py --seed 913 --play` plays one of its batch seeds to the first death and opens the game there: choose Journey Onward (`--discovery` for a discovery game).

A Python 3 / Pygame-CE reimplementation of *Ultima III: Exodus* (1983), by Richard Garriott and Origin Systems. It plays the whole game, from forming a party to the fall of Exodus, and adds two helpers: **Auto-Combat**, which fights battles for you, and **Full Autoplay**, a watch mode that plays the entire game on its own.

## What it's based on

- **[gdx-exodus](https://github.com/pantinor/gdx-exodus)** (Paul Antinori's Java/LibGDX version): py-exodus began as a Python port of it. None of its files ship any more; the MIDI soundtrack was transcoded from the MIDI files it carries.
- **The 1983 documentation:** the Book of Lore is the original *Book of Play*, *Book of Amber Runes* and *Ancient Liturgy of Truth*, with the command list from the Apple reference card, checked word by word against scans of the 1983 printings.
- **LairWare's Mac port of Ultima III** (MIT): py-exodus's game logic was audited against it line by line. Its EGA and C64 tile sets and its intro and View data are used.
- **The C64 original:** py-exodus's game logic was also audited against it. Its words are py-exodus's messages and shop talk, and through the c64-u3 research project it supplies the optional C64 look: tiles, SID music, wireframe dungeon, event scenes and font.
- **The NES and Game Boy Color versions:** compared with the others to settle disagreements, mainly over the combat numbers (see [Rules decisions](#rules-decisions)).

## Features

- **The complete game:** Sosaria and Ambrosia, towns, castles, dungeons, moongates, ships, the whirlpool, the Marks, the Exotics, the Cards and the Castle of Death.
- **The original's look and sound, or py-exodus's:** the music and sound effects are the original game's, and py-exodus has its own interface, title art, dungeon view and event pictures over the PC EGA tiles. One setting (**Settings → Look and sound**, or `--look`) picks py-exodus's look, the C64 original's (C64 tiles, SID music, wireframe dungeon, scenes and font; `--c64` for short), or Custom, where each of the five is set on its own.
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
| ![Sosaria: the party's ship on the coast, with a chest, a town and an orc beside it; the party, the mini-map and the messages at the right, the quest tracker and the latest clue and find below](docs/screenshots/sosaria.png) | ![Dardin's Pit, level 2: a ladder up, torchlit stone and doors, more ladders beyond, and the mini-map of the level](docs/screenshots/dungeon.png) |

| Sosaria, C64 original | A dungeon, C64 original |
|---|---|
| ![The same Sosaria moment in the C64 original's look](docs/screenshots/sosaria_c64.png) | ![The same dungeon moment in the C64 original's wireframe view](docs/screenshots/dungeon_c64.png) |

| Settings | Settings with the C64 original's look |
|---|---|
| ![The Settings screen at its defaults](docs/screenshots/settings.png) | ![The Settings screen with Look and sound at C64 original, its five rows greyed out at their C64 values](docs/screenshots/settings_c64.png) |

| The party and roster | A new adventurer |
|---|---|
| ![THE PARTY: four party cards, the roster list and a character sheet](docs/screenshots/roster.png) | ![A NEW ADVENTURER: the step-by-step character creator](docs/screenshots/creation.png) |

| The notebook (`F5`): the quest | The notebook: every clue heard |
|---|---|
| ![The notebook's Quest page: clues about the Snake, the Marks, the Exotics, Ambrosia and the Time Lord, each with where it was heard](docs/screenshots/notebook_quest.png) | ![The notebook's Log page: forty-three clues, word for word, each with its town](docs/screenshots/notebook_log.png) |

| Ztats (`Z`) | Peer at a gem (`P`) |
|---|---|
| ![Ztats: the Wizard's full sheet over the map](docs/screenshots/ztats.png) | ![Peer: the whole of Sosaria in shrunken tiles](docs/screenshots/peer.png) |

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

## Download

Ready-to-play builds are attached to each [release](https://github.com/jbff/py-exodus/releases), with no Python needed:

- **Windows:** `…-windows-setup.exe` (installer) or `…-windows-portable.zip`.
- **macOS:** `…-macos-arm64.dmg` (Apple silicon) or `…-macos-intel.dmg`. Drag py-exodus to Applications.
- **Linux:** `…-linux-x86_64.tar.gz`. Unpack it and run `py-exodus/py-exodus`. Sound needs PortAudio (`libportaudio2` on Debian and Ubuntu).

The builds aren't code-signed, so the system warns on first launch:
- **Windows SmartScreen:** click **More info**, then **Run anyway**.
- **macOS:** open the app once, then go to System Settings → Privacy & Security and click **Open Anyway**. If macOS says the app "is damaged", run `xattr -dr com.apple.quarantine /Applications/py-exodus.app` in Terminal.

## Running from source

Needs Python 3.10 or later. With [uv](https://docs.astral.sh/uv/):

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
| `--trace` | Record the game, your keys and autoplay's, to `traces/` (in the folder you run from). |

For the five from `--tiles` to `--font`, `NAME` may be `list` to print the choices. The main menu's **Settings** screen sets the look and sound options in the game (plus music and sound effects on or off, **Save at a death** and **Record Game Trace**, which records every game, your keys and autoplay's alike, one file per game in a `traces` folder beside the saves), and the **Autoplay** screen sets the **Autoplay Version**, **Stop Before Castle of Death** and the **Autoplay Mode**; all settings are kept for next time, and a flag on the command line wins for that run. The Autoplay screen also starts a watched game in one press: the current party, or a new standard, randomish or truly random one. A new party's four join the roster and the party you had goes back to it (it asks first if a game is in progress, and changes nothing if the roster has no room for four more).

## Controls

- **Movement:** arrow keys or the numpad.
- **Commands:** Ultima III's single-letter commands (`A`ttack, `B`oard, `C`ast, `E`nter, `G`et, and so on), listed in the Book of Lore (`F1`) and on the command card (`F3`).
- **`Space`** passes a turn, in a fight too. **`Enter`/`Space`** confirm, **`Esc`** cancels.
- **`TAB`** (or `F2`): Auto-Combat on or off.
- **`F9`:** Full Autoplay on or off; `[` and `]` change its speed. **`F8`:** autoplay until the next goal, then stop.
- **`F5`:** the notebook, kept for you in every game: the clues you have heard, by topic, the places you have found, and what you have learned of the dungeons. New entries pop up over the map, except while Walkthrough autoplay is playing.
- **`F6`:** the quest tracker under the map, on or off (also in Settings). Off, for a first game: your last clues take its place, and Ztats shows only the Marks and Cards you hold. While autoplay runs, its mode picks the panel, the tracker for Walkthrough and the clues for Discovery; `F6` then switches it for that run only, and your own choice is back when autoplay stops.
- **The strip under the quest tracker** keeps your latest clue and find on screen.
- **The messages** show each command after a yellow prompt; a step repeated is counted on its line (`North x6`).
- **The mini-map** beside the messages shows the map you are on, land, town, castle or dungeon level. It fills in as you explore, or all at once when you peer at a gem, and is remembered for your next visit.
- **`F10`**: cheats (no fights, no damage, full MP, endless supplies, heal all). Cheats are never saved.

**Saving:** one save slot, saved automatically on entering a town, castle, dungeon or Ambrosia, and when a member dies (turn **Settings → Save at a death** off to keep the last save instead); `Q` also saves on Sosaria. Saves live in `%APPDATA%\py-exodus` (Windows), `~/Library/Application Support/py-exodus` (macOS) or `~/.local/share/py-exodus` (Linux); set `PY_EXODUS_SAVE_DIR` to use another folder. Autoplay never saves on its own, so a watched run leaves your save alone; `Q` still saves if you press it, and a party autoplay forms for you is written to the roster.

## Autoplay

**Auto-Combat** follows LairWare's auto-combat (heal the wounded, attack the nearest, step back when hurt), with a few additions: a lagging member gets the killing blows, casters below level 25 open with area spells, Wizards use area spells against big groups, and Wizards cast Fulgar at sea.

**Two autoplays.** Autoplay 2.0, the default, plans everything from one tree of quest goals. Autoplay 1.0, the one py-exodus 1.0 came with, can still be chosen on the Autoplay screen (**Autoplay Version**). A game stays with the autoplay that first plays it: the setting is then greyed out, until you start a new game. The walk through the game, the results and the batch tools below are 1.0's; 2.0's figures are at the top of this page.

**Full Autoplay** works through the game in steps: outfit the party and level it up, take the Mark of Kings, capture a frigate and dig up the Exotics, visit the dungeons for the other Marks, sail through the whirlpool to Ambrosia for the Cards and stats, raid the chests of Dardin's Pit and the Mines of Morinia for gold to buy more stats, then pass the Great Earth Serpent and win in the Castle of Death. It plays any party of races and classes, working from what each member can cast and do, and it knows only what a seasoned player would. The Autoplay box under the map shows its current goal, what it is doing now, and its route.

**Two modes.** **Walkthrough** (the default, everything above) knows the whole game and goes the shortest way. **Discovery** (`--autoplay-mode discovery` or the Autoplay screen) starts with what the original's box gave a player: the Book of Lore and the cloth map, which shows the land but marks no town, castle or dungeon. It knows the moongates, finds places by seeing them (exploring by land and sea, and watching the forests for Dawn), and acts only on what it is told: it talks to everyone in each town but the guards (after hearing a prisoner it let out, it leaves; shut in for good, it fights its way out), buys every pub and oracle line, asks Lord British, hears the isles clue from a Dawn wizard (it goes in with the gold to bribe every guard, then holds a dead-end room and bribes each one as it steps up), seeks the Time Lord and prays in Yew's Circle of Light, and only then sails for the Castle of Death. In the dungeons it knows only what it has seen: it clears them level by level, deeper as the party grows, learning each fountain by drinking from it and each mark by touching it; traps, gremlins and strange winds look like floor, and it learns where they are by walking into them, and the Marks lie behind secret doors, so it buys gems, whose Peer shows the doors, and searches until it finds them. Once it has been through a dungeon it may go back for the chests, which come back on every visit. What it learns pops up over the map; **`F5`** opens its notebook, in pages: the quest by topic (the snake, marks, Exotics, Ambrosia and the cards, time), each with what it has learned, where, and what it still wants to know; the places found and how far each is explored; each dungeon's cleared levels and finds; and every clue line as heard. The notebook is kept with the save. It takes about twice as long as a walkthrough game.

**Results**, 100 games each with no cheats (December 2026):

| Party | Walkthrough won | Discovery won |
|---|---|---|
| The standard party: a Thief, a Fighter, a Cleric and a Wizard | 98 (typically about 66,000 autoplay steps) | 98 (about 134,000) |
| Random, with a sensible mix of classes and good stats | 98 (about 78,000) | 92 (about 132,000) |
| Fully random (any race, class and stats), with at least one member who can heal | 97 (about 79,000) | 86 (about 149,000) |

Most losses are weak young parties, before level 5. Autoplay is tuned with the standard party (`scripts/reset_new_game.py` writes it to the roster). A fully random party with no healer loses more often than not.

**Headless batches:** `uv run python -m py_exodus.autoplay.batch --seeds 1-100 --workers 4 --out-dir traces/batch` plays many games without a window (pass `--party-file <roster.json>`, `--random-party` (a sensible random party per seed), `--truly-random-party` (any race, class and stats per seed, dealt again until someone can cast Sanctu), or `--party-seed N` to test other parties; `--discovery` plays in discovery mode; `scripts/generate_random_party.py` and `scripts/generate_truly_random_party.py` generate random rosters). A seed replays the same game every time; `scripts/autoplay_atlas.py` summarizes the traces. With the default workers, 100 seeds take about 11 minutes on a 20-core machine. The [tinkering guide](docs/tinkering.md) has the rest.

**Play a moment:** `uv run python -m py_exodus.autoplay.moment --seed 43290 --discovery --play` plays a batch seed to its first death (or to `--step N`), saves it in a folder of its own under `traces/moments` and opens the game there: choose Journey Onward and take over. Your own save is left alone, and your keys are recorded in that folder. `--resume` alone goes on with the last moment played.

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

- **Tinkering:** [`docs/tinkering.md`](docs/tinkering.md) is the guide to the tools: playing and comparing batches of games, reading traces, stepping into a game at any moment, driving the game from a few lines of Python ([`examples/`](examples/)), and the format of every file: saves, maps, tiles, shops and the rest.
- **Tests:** `uv run python -m pytest`.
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
