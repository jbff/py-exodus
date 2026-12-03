# py-exodus

A Python 3 / Pygame-CE reimplementation of *Ultima III: Exodus* (1983), by Richard Garriott and Origin Systems. It plays the whole game, from forming a party to the fall of Exodus. It adds two helpers: **Auto-Combat**, which fights battles for you, and **Full Autoplay**, a watch mode that plays the entire game on its own.

### Lineage

- **[pantinor/gdx-exodus](https://github.com/pantinor/gdx-exodus):** py-exodus began as a port of Paul Antinori's LibGDX version in Java. It still supplies the XML game definitions, the maps and roster (now JSON), the MIDI soundtrack files and the commands text in the Book of Lore.
- **LairWare's Mac port of Ultima III (MIT):** the rules authority. The game logic was brought to parity with it, rule by rule. Six of its tile sets and its intro and View data are used.
- **The C64 original:** where the versions disagree on numbers, the C64 wins when the NES and Game Boy Color versions agree with it (the combat, trap and chest-gold math). The messages and shop talk are its words, and it supplies the optional SID soundtrack, wireframe dungeon, event scenes and 8x8 font, through the c64-u3 research project.
- **Music:** composed by Kenneth W. Arnold for the original game. The default soundtrack is the MIDI version, transcoded; `--music sid` plays the C64's own SID music, rendered loop-exact. Either way the songs play where the original plays them.
- **Sound effects:** the original game's own sounds at the original's moments, regenerated from their algorithms by `scripts/gen_original_sfx.py`; the title's logo dissolves use the C64's own dissolve sound.
- **Honourable mentions:** the NES and Game Boy Color versions settle the combat math together with the C64 (see above), and were consulted early on for the moongates and ship combat.

---

## Features

- **The complete game:** Sosaria and Ambrosia, the towns and castles, the dungeons, the moongates, ships and the whirlpool, the Marks, the Exotics, the Cards, and Castle of Death.
- **LairWare's rules.** The game logic follows LairWare's Mac port: monster movement and attacks, combat maths, spells, shops, wind, time and food, dungeon fixtures, autosaves and more. Where the versions disagree, LairWare wins, apart from a few deliberate changes (listed below), most of them following the C64 original.
- **The original's words:** the messages, prompts, town talk, shopkeepers and dungeon writings are the C64 original's text: `Cast by whom?-`, `HEAL WHOM?-`, `NOT HERE!`, `GOLD+`, `PLR-1-HIT!`, `MISTY WRITING:`, `Buy or Sell?-`, `RATIONS: 1g EACH,` and the rest. Combat says only what the original says (hit, missed, killed and the experience), with no wound levels. The few slips in the original's data are corrected (`PEACE BE WITH YOU.` in Yew, Fawn for "Faun"); the ledger, [`docs/analysis/c64-text-ledger.md`](docs/analysis/c64-text-ledger.md), lists every change.
- **Classic graphics:** LairWare's tile sheets, with the PC EGA set by default (its bare white "fire" dot is drawn as a red ball). The LairWare, Apple II, C64, MCGA and Ultima V sets are also available. Every set draws the party, monsters, ships, chests and combat bursts solid, replacing the tile under them as the originals did. Tiles animate as in the original.
- **Its own look:** its own title art and intro, a party panel with cards for each member (every field in a fixed column, so the four cards line up) and an autoplay block, a Ztats window over the map with one member's full sheet, a quest tracker, a message panel under the map tall enough for the longest messages (the window is 960x720), and a party and roster screen with a step-by-step character creator. The look and UI are deliberately not LairWare's. `--font c64` draws the message panel under the map in the C64 original's 8x8 font, in capitals; the party panel, Ztats and menus keep py-exodus's fonts.
- **Settings in the main menu:** a C64 original switch, the tile set, the soundtrack, the dungeon view, the event pictures, the message font, and music and sound effects on or off, changed in the game and kept for next time. **Quit** in the main menu closes the game.
- **Auto-Combat (`TAB`):** each living member heals, cures, casts or attacks, following LairWare's auto-combat with a few additions (see Autoplay). You can take back control at any moment.
- **Full Autoplay (`F9`):** plays the whole game through the real UI, pressing the same keys you would.
- **One goal (`F8`):** autoplay just until the next main goal, to skip a dull stretch; it then hands the party back.

## Screenshots

| The intro | The View | The main menu |
|---|---|---|
| ![The intro: the py-exodus title art, Ultima III by Lord British, the credits with the music by Kenneth W. Arnold, and the party facing the dragon](docs/screenshots/intro.png) | ![The View: the title over a strip of Sosaria with castles, a ship and daemons](docs/screenshots/view.png) | ![The main menu: Journey Onward on a green bar, then New Game / Roster, Book of Lore, Return to the View, Settings and Quit, with the credits and the version, 1.0 beta 4](docs/screenshots/menu.png) |

| Settings | Settings with C64 original on |
|---|---|
| ![The Settings screen at its defaults: C64 original off, the EGA tile set chosen with a sample row of its tiles, MIDI, the Stone dungeon, py-exodus pictures, the Barlow font, music and sound effects on](docs/screenshots/settings.png) | ![The Settings screen with C64 original on: the tile set, soundtrack, dungeon view, event pictures and message font greyed out at their C64 values, and the sample row in the C64 tiles](docs/screenshots/settings_c64.png) |

| Sosaria | A dungeon |
|---|---|
| ![Sosaria: the party in the grassland by the mountains with two orcs closing in, beside the party panel with member cards, the party's supplies, the quest, the moons and wind, and the autoplay block](docs/screenshots/sosaria.png) | ![The Dungeon of Fire on level 5: a torchlit stone corridor with a ladder ahead, beside the party panel](docs/screenshots/dungeon.png) |

| Sosaria, C64 original | A dungeon, C64 original |
|---|---|
| ![The same Sosaria moment in the C64 original's look: the C64 tiles and the message panel in the C64's 8x8 capitals](docs/screenshots/sosaria_c64.png) | ![The same dungeon moment in the C64 original's wireframe view, with the messages in the C64's 8x8 capitals](docs/screenshots/dungeon_c64.png) |

### The interface

| The party and roster | A new adventurer |
|---|---|
| ![THE PARTY: four party cards, the roster list, and the chosen character's sheet with stats against their race's maximum](docs/screenshots/roster.png) | ![A NEW ADVENTURER: an Elf Druid's preview card and the stats step, sharing 50 points with bars](docs/screenshots/creation.png) |

| Ztats (`Z`) | Peer at a gem (`P`) |
|---|---|
| ![Ztats: the Wizard's full sheet over the map, with stats, gear, marks, cards and the spells castable now](docs/screenshots/ztats.png) | ![Peer: the whole of Sosaria in shrunken tiles over the map pane](docs/screenshots/peer.png) |

| The Book of Lore (`F1`): contents | The Book of Lore: a spread |
|---|---|
| ![The Book of Lore's contents page: 18 chapters with their keys](docs/screenshots/book_contents.png) | ![An open-book spread of the Combat chapter](docs/screenshots/book_spread.png) |

| Commands card (`F3`) | Spell cards (`F4`) |
|---|---|
| ![The commands card: every letter command, what it does and where it works](docs/screenshots/card_commands.png) | ![The Wizard spells card: each spell's MP, where it works and what it does](docs/screenshots/card_wizard.png) |

## Videos

*These videos show 1.0 beta 2 and are out of date; new ones for beta 4 are coming.*

- **[Trailer](https://youtu.be/NSkHrhCzFNI)** (2 minutes)
- **[The whole game, played by Full Autoplay](https://youtu.be/fbnxUt94lIw)** (2 h 52 min, with chapters): one complete game from Castle British's gate to the fall of Exodus, with no one at the keyboard.
- **[The same game as a timelapse](https://youtu.be/0SD7NINuQpg)** (4 minutes)

## Download

Ready-to-play builds are attached to each [release](https://github.com/jbff/py-exodus/releases), with no Python needed:

- **Windows:** `py-exodus-<version>-windows-setup.exe` installs the game with a Start-menu entry. `…-windows-portable.zip` runs from any folder.
- **macOS:** `…-macos-arm64.dmg` for Apple silicon, `…-macos-intel.dmg` for Intel Macs. Drag py-exodus to Applications.
- **Linux:** `…-linux-x86_64.tar.gz`. Unpack it and run `py-exodus/py-exodus`. Sound needs PortAudio (`libportaudio2` on Debian and Ubuntu).

The builds aren't code-signed, so the system warns on first launch:
- **Windows SmartScreen:** click **More info**, then **Run anyway**.
- **macOS:** open the app once, then go to System Settings → Privacy & Security and click **Open Anyway**. If macOS says the app "is damaged", run `xattr -dr com.apple.quarantine /Applications/py-exodus.app` in Terminal.

The builds are made by `.github/workflows/release.yml` with PyInstaller (`packaging/`), whenever a `v*` tag is pushed.

## Installation & running from source

Managed with [uv](https://docs.astral.sh/uv/) and a committed `uv.lock`. Needs Python 3.10 or later, tested through 3.14.

```bash
git clone https://github.com/jbff/py-exodus.git
cd py-exodus
uv sync
uv run exodus          # or: uv run py-exodus
```

Without `uv`:

```bash
pip install pygame-ce sounddevice soundfile
python3 -m py_exodus
```

### Command-line options

| Flag | Effect |
|---|---|
| `--autoplay` | Start in Full Autoplay. `F9` still toggles it, and `F8` plays one goal. |
| `--stop-before-exodus` | Autoplay stops at the Castle of Death's gate, healed and full of MP, so you play the final fight and see the ending yourself. `F9` resumes it. |
| `--trace` | Record the run to `traces/trace_<time>.jsonl.gz`. It is flushed every few seconds, and a frozen game writes its stack to `traces/hang_<time>.txt`. |
| `--tiles NAME` | Tile set: `ega` (default), `lairware`, `apple2`, `c64`, `mcga` or `ultima5`. `--tiles list` prints them. |
| `--music NAME` | Soundtrack: `midi` (default) or `sid`, the C64's SID music. `--music list` prints them. |
| `--dungeon NAME` | Dungeon view: `stone` (default) or `c64`, the C64 original's wireframe view. `--dungeon list` prints them. |
| `--vignettes NAME` | Event pictures: `ours` (default) or `c64`, the C64 original's 11x11 tile scenes for the fountain, the rod, the Time Lord and the shrines, drawn with the chosen tile set. `--vignettes list` prints them. |
| `--font NAME` | Message panel font: `barlow` (default, py-exodus's own) or `c64`, the C64 original's 8x8 font. `--font list` prints them. |
| `--c64` | The C64 original's look and sound in one flag: short for `--tiles c64 --music sid --dungeon c64 --vignettes c64 --font c64`. Any of those also given by name keeps its own value. |
| `--debug` | Enable the cheat menu (`F10`): NOFIGHT, NOHURT, FULL MP, SUPPLIES and HEAL ALL. |

The main menu's **Settings** screen sets the same options in the game: `Up`/`Down` pick a row, `Left`/`Right` or `Enter` change it, `Esc` goes back. Its top row, **C64 original**, is `--c64`: while it is on, the five rows it sets are greyed out at their C64 values, and turning it off brings back the values they had. **Music** and **Sound effects** turn each on or off; they have no flags. A change applies at once and is saved in `settings.json`, in the save folder (see below). A flag given on the command line wins for that run and is marked `*`; otherwise the saved setting is used, otherwise the default.

## Controls

- **Movement:** arrow keys or the numpad. In dungeons, `DOWN` steps backward.
- **Commands:** the classic single-letter commands, as in LairWare. Examples are `A`ttack, `B`oard, `C`ast, `E`nter, `G`et, `H`and, `I`gnite, `J`oin gold, `K`limb, `L`ook, `N`egate time, `O`ther, `P`eer, `Q`uit & save, `R`eady, `S`teal, `T`ransact, `U`nlock, `W`ear, `X`-it, `Y`ell and `Z`tats.
- **Confirming and cancelling:** `Enter` or `Space` confirms, and `Esc` cancels.
- **`F1`:** the Book of Lore, the spell books and the command reference, from any screen.
- **`F3`:** a quick-reference card of the letter commands, with where each one works (Sosaria, towns, dungeons, combat). The game is paused while it is open; any key closes it.
- **`F4`:** quick-reference cards of the Wizard and Cleric spells, with cost, where they work and what they do. `Tab` switches between the two; `F3` shows the commands.
- **`TAB`** (or `F2`): Auto-Combat on or off, in a battle or outside one (it then applies to the next battle).
- **`F9`:** Full Autoplay on or off. `[` slows it down and `]` speeds it up.
- **`F8`:** autoplay until the next main goal (the panel's *Goal*). When the goal changes it stops by itself at the first safe moment (back on the map, never in a fight or at a prompt) with `Autoplay stops. Next: <goal>.` `F8` again turns it off; `F9` carries on as Full Autoplay. With `--stop-before-exodus`, the stop at the Castle of Death's gate wins. Traced runs (`--trace`) start tracing on `F8` as on `F9`.
- **`F10`:** the cheat menu, with `--debug` only. Pick by number, as many as you like; `Esc` closes it. NOFIGHT: monsters never attack, on the surface or in dungeons. NOHURT: HP never drops and nothing poisons you (turning it on cures poison). FULL MP: MP never drops. SUPPLIES: keys, gems, torches, powder and food never run out, and gremlins and food thieves take none. HEAL ALL: revives, cures and fills HP and MP for everyone, once. Cheats are never saved, and autoplay batches refuse to run with any on.

Saving follows LairWare's classic AutoSave, with one save slot. Saves live in your user data folder: `%APPDATA%\py-exodus` on Windows, `~/Library/Application Support/py-exodus` on macOS, `~/.local/share/py-exodus` on Linux (set `PY_EXODUS_SAVE_DIR` to use another). A source checkout's old `saves/` folder is copied there the first time you play. The game saves when you enter or leave a town, castle or dungeon, on the whirlpool trip, and when a member dies. `Q` also saves, on Sosaria only. Nothing is saved while autoplay is on, or after the ending.

## Autoplay

**Auto-Combat** follows LairWare's rules:
- casters cast Mittar along rows and columns;
- a member under 50 HP steps away from adjacent monsters;
- healers cast Sanctu on anyone under 75 HP;
- bows and slings shoot the nearest monster in line.

Its additions:
- When a member is 2 or more levels behind the party's best, the others leave it the monsters next to it that its blow can kill, as long as nobody needs healing. Experience goes to whoever lands the killing blow, so this keeps a healing Cleric from falling far behind.
- A caster below level 25, while another member is already 25, opens a fight with its strongest area spell, so it catches up on experience.
- Against 3 or more monsters and a real threat, a Wizard casts its area spells (Noxum, Dag Mentar, Necorp).
- At sea, a Wizard casts Fulgar at sea monsters and pirates. Members with hand weapons keep back from a sea monster beside the hull that no blade can reach, and step in to fight it when it comes up beside a gap in the rail.

**Full Autoplay** runs a goal planner. It works through these steps:
1. outfits the party;
2. earns gold by raiding Death Gulch (once the Cleric can cast ALCORT, the Thief opens the chests with G and the party cures and heals once a raid is done; the Cleric buys wisdom only up to ALCORT, then the Thief's dexterity comes first), buying keys in bulk (up to 20) while it is rich;
3. levels the party, including Lord British's level-ups. When no monster on the mainland can reach it (they never leave, and the ones stuck in walled-in valleys or on islands can fill every slot), it goes after one by ship or moongate;
4. captures a frigate and digs up the Exotics;
5. clears the dungeons for the Marks, carrying enough torches to keep them lit and stepping around strange winds;
6. sails through the whirlpool to Ambrosia for the Cards and shrine stats (every living member takes each Card, so one death doesn't lose them). Once it holds the Cards and every Mark, it saves up to 20,000 gold from Death Gulch raids for each return trip, so there are fewer, bigger trips. It hands gold between members so no purse passes the 9,999 cap, and joins it on whoever makes the offering;
7. passes the Great Earth Serpent and wins in the Castle of Death.

Between fights it heals with Sanctu and rests in towns (at Death Gulch, just inside the gate). For a big loss (200 HP or more) it pays a town Healer instead, as long as 500 gold stays in hand and a healer is a short walk away. Before it sails for the Castle of Death, with food bought for the trip, it spends the last of its gold on Healer's Heals, most hurt member first.

It only knows what a seasoned player would know, such as the dungeon layouts and where the treasure is. It inserts the four Cards itself and plays through to the ending screen.

**The panel** shows what autoplay is doing, at the bottom of the party panel:
- **Goal:** the planner's step, such as *Dig the Exotics*.
- **Now:** what this move is for, such as `CAPTURE FRIGATE`, `SAIL TO WHIRLPOOL`, `MOONGATE TO DAWN`, `RESTING`, `FLEEING TO YEW`, `RAIDING CHESTS`, `DESCENDING TO LEVEL 7` or `IN COMBAT`.
- **Detail:** a note under it with a short tag, such as *For: The Exotics*, *With: Orcs ×3*, *To: Cure Poison*, *Why: Too Hurt to Fight* or *Gold: 3,585 of 18,640*.
- **Route:** a trip with several legs as steps, the current one lit, such as `CAPTURE › SAIL › WALK › DIG`.

| Full Autoplay raiding Death Gulch |
|---|
| ![Full Autoplay raiding Death Gulch: the party among the treasure chests, the Thief opening them one by one (PLR TO SEARCH- 1, GOLD+, GET CHEST!), and the autoplay block reading Goal: Level Up, Now: RAIDING CHESTS, Gold: 1,132 of 19,000](docs/screenshots/deathgulch.png) |

In one-goal mode (`F8`) the first row reads *ON (0.08s) · 1 goal*. With autoplay off, the block shows the goal autoplay would take up next and the `F9`, `F8` and `TAB` keys. The panel's text is sized once for the window, and the autoplay block keeps one size whatever it shows, so nothing moves when autoplay starts, stops or changes subgoal.

- **Tested party:** autoplay is tuned and tested with one party: a Thief, a Fighter, a Cleric and a Wizard. `scripts/reset_new_game.py` writes this party to the roster. Autoplay is meant to run without crashing or looping with any party, but other parties are untested.
- **Results:** with that party (the one `scripts/reset_new_game.py` writes and the headless batches use), 87 of 100 runs won from a fresh game, with no cheats (seeds 1–100, December 2026). Other party compositions will do differently, likely worse. The median winning game took about 69,000 steps. Most of the losses were early-game wipes; a couple were parties stranded at Death Gulch.

### Headless batches and traces

```bash
uv run python -m py_exodus.autoplay.batch --seeds 0-99 --workers 2 --out-dir traces/batch
```

- **Reproducible:** a seed replays the same game every time, in any batch. Live play runs on the clock, so it doesn't replay.
- **Output:** each seed prints `WON@<steps>`, `WIPED@<steps>` or `STEP_CAP@<steps>`, and writes a trace.
- **Trace rows:** each row records the position, the game turn, the goal, the party's state, the key pressed, the subgoal (`sub`), and `why`, which names the autoplay code that chose that key. A loop or stall in a trace therefore points at the code that caused it. Each trip autoplay plans on the map gets a `trip` row of its own: where to, the cost and the legs (or that none was found).
- **Utilities:**
  - `scripts/autoplay_atlas.py` summarizes traces.
  - `scripts/render_maps.py` renders the JSON maps to PNGs in `maps_rendered/`.
  - `scripts/readme_screenshots.py` renders the README screenshots into `docs/screenshots/`.

### Tests

```bash
uv run python -m pytest
```

There are **3,114 tests**. They cover the mechanics, parity with LairWare, Java and the Game Boy Color port, the shops, the dungeons, combat, rendering and autoplay. Most autoplay fixes come with a test that fails on the old code.

---

## Deliberate deviations from LairWare

The rest of the rules follow LairWare. Every rule decision, with its LairWare source lines, is recorded in the parity ledger, [`docs/superpowers/plans/lw-parity-ledger.md`](docs/superpowers/plans/lw-parity-ledger.md); its "User rulings" section lists the deliberate changes.

1. **The game ends when Exodus falls,** as in the 8-bit originals. LairWare's play after the win is not ported. Each Card flickers its panel as it goes in. The ending is LairWare's: the congratulations, the colour flashes over the map, and the closing words fading in. An "EXODUS VANQUISHED" page with the move count and the party is added between the flashes and the closing words. A key closes the page, and another the closing words.
2. **No starter party:** the roster starts empty. The Magical Orbs are gone.
3. **Dungeons:** only the look differs. They are drawn in a first-person "Stone" view: torchlit stone blocks that fade with distance. `--dungeon c64` draws the C64 original's wireframe view instead, a pixel-exact port of its 1983 renderer (DDRW) from the c64-u3 research project. Both have close-up pictures for the fountains, the red-hot rod and the Time Lord, shown while each one's event lasts; a shrine shows its own picture (a golden ankh in a candlelit alcove) over the map while a member is inside. `--vignettes c64` shows the C64 original's tile scenes in their place (FNTN, BRND, TIME, and SHRN for the shrines). The rules are LairWare's: there is no free map, `P` peers at a gem, and Vieda shows the level map.

   | The event pictures, a fountain, a Mark and a shrine: py-exodus's own (above) and the C64 original's scenes (below, `--vignettes c64`) |
   |---|
   | ![py-exodus's own pictures: a stone fountain playing into its pool, the red-hot rod glowing on an altar over the word FIRE, and a golden ankh in a candlelit alcove over a pool](docs/screenshots/pictures.png) |
   | ![The same three as the C64 original's tile scenes (--vignettes c64), in the C64 tile set: the fountain, the rod's brand, and the ankh in the shrine's arch](docs/screenshots/pictures_c64.png) |
4. **Spells:** no spell menu, as in the original: `C`, `Cast by whom?-`, `SPELL TYPE W/C-` for a Druid or Ranger, then `WIZARD SPELL-` or `CLERIC SPELL-` and the spell's letter from the spell book (`F1`, `F4`). The letters are fixed, A–P. `M.P. TOO LOW!` and `NOT HERE!` refuse before any target is asked.
5. **Druids:** they regain 2 MP per tick, as the Book of Lore says.
6. **Shrines:** as on the C64, a shrine asks for another offering after `SHAZAM!` until you offer 0 (LairWare takes one offering a visit).
7. **Combat and trap numbers:** combat and trap damage follow the C64 original's numbers where LairWare read its decimal constants as binary, wherever the other versions agree with the C64: the place bonus on a monster's hit (0/10/20/30), acid and bomb traps, chest gold (12-27 or 48-63), the monster hit's level term, the armour roll and the dice that leave out their top value. A trap names itself before `TRAP EVADED!`, a swing at empty air prints `MISSED!`, and in Castle of Death a non-Exotic weapon swings and misses. Stealing follows the C64's roll, with the Alchemist's bonus from the Book of Lore, and Castle of Death's fireballs follow the C64.
8. **LairWare bugs not copied:**
   - a dungeon trap is avoided by a *good* DEX roll;
   - a force field needs the Mark of Force on every living member;
   - a cancelled Fal Divi charges nothing more;
   - the red-hot rod doesn't mark the dead.
9. **Quality of life:**
   - `Q` saves only on Sosaria;
   - `APPAR UNEM` opens the chest underfoot without asking for a direction;
   - saves and rosters are JSON;
   - a shopkeeper asks each question once;
   - the wind is named in words.

## Possible loose ends

These are small things noted in development and left for now. Some of them may already be moot.

**Autoplay**
- **The Death Gulch strip:** autoplay stops waiting at Death Gulch's gate for MP and goes in when the whirlpool comes near the parked ship, but a ship can still be lost there. A party stranded on the strip with no ship can only wait for a pirate to capture. It stocks up on food at Death Gulch's grocer (1 key a trip), but if no pirate comes it can still starve.
- **A stuck pirate:** a pirate pinned somewhere the party can't reach may still keep a capture hunt waiting on the coast.
- **The Cleric falls behind in level:** in most combat losses the Cleric is the lowest-level member and dies first. Changing this would mean changing autoplay tactics.
- **Odd parties:** without a Cleric, Thief or Wizard, some routines use rough fallbacks.
- **Small autoplay edge cases:**
  - joining gold just before a bribe costs a turn;
  - the "not enough room" check reads 25 lines of message history;
  - the Grey exit walk ignores the roaming thief's reach after a second pass.

**Rules**
- **Missed turns:** LairWare runs a turn on entering a new map, and after a fight or an entry that a command started. The port skips both.
- **The town exit step** ages the party at town pace. LairWare uses Sosaria's pace, so an Exodus fireball is possible on that step.
- **Moongate sites:** LairWare wipes objects on the eight gate sites every Sosaria turn, and the port doesn't.
- **Stopped time:** the overworld countdown may be off by one turn, and some commands skip it.
- **Food:** the food clock resets and loses a fraction of a ration, so rations last about 10% longer than in LairWare.
- **Hand (`H`)** accepts a negative amount.
- **The oracle and the pub:** an empty or non-digit answer to the oracle counts as an offering of 1. An empty answer in the pub pays 7 gold; LairWare treats it as 0 and throws you out.
- **Dor Acron and Rec Du:** refused on a dungeon's lowest level, they print no "Failed".
- **Yell in a dungeon** doesn't check for a living member.
- **Join gold (`J`)** says nothing for an invalid member.
- **`Z` on Sosaria and in towns** ends the turn before the stats close. LairWare ends it after.
- **The roster:** a free roster slot can collide with a party member's slot, which is rare. Disperse hides save errors.

**Housekeeping**
- **The parity ledger's cites:** some still need correcting.

---

## Credits

- **Original game:** [*Ultima III: Exodus*](https://wiki.ultimacodex.com/wiki/Ultima_III:_Exodus) (1983) by Richard Garriott and Origin Systems.
- **Music:** composed by Kenneth W. Arnold for the original game (1983). Both soundtracks, the MIDI and the C64 SID, play his score.
- **Ports and research:** gdx-exodus, LairWare's port and the c64-u3 research project, as described under Lineage at the top.
- **Font:** [Barlow Semi Condensed](https://github.com/jpt/barlow) (SIL Open Font License).
- **Project history:** design notes, plans and the parity ledger are in [`docs/`](docs/). The git history holds the reasoning behind each change. Earlier versions of this README describe every ported rule in detail.

## License

py-exodus's own code is [MIT](LICENSE). Material from elsewhere keeps its own terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). That covers LairWare's port (MIT), the Barlow font (OFL), and what still derives from gdx-exodus (the XML game data, the maps and roster, the MIDI soundtrack files and the commands text), which publishes no license; rights to that remain with its author. *Ultima III: Exodus* itself remains copyright © Richard Garriott / Origin Systems. This is an unofficial, non-commercial fan port.
