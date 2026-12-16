# Tinkering with py-exodus

py-exodus can play itself, thousands of games over, without a window. Everything here grew out of that: tools to play batches of games, see why one failed, step into it at that moment, and try out a question in a few lines of Python.

This guide is for people who want to poke at the code. To play the game, see the [README](../README.md).

- [Setting up](#setting-up)
- [Play a hundred games](#play-a-hundred-games)
- [Summarize a batch](#summarize-a-batch)
- [Compare two batches](#compare-two-batches)
- [Read one game](#read-one-game)
- [Step into a game](#step-into-a-game)
- [Choose a party](#choose-a-party)
- [Drive the game from Python](#drive-the-game-from-python)
- [One-off experiments](#one-off-experiments)
- [Tests](#tests)
- [Every script](#every-script)
- [Where things are](#where-things-are)

## Setting up

```
git clone https://github.com/jbff/py-exodus
cd py-exodus
uv sync
```

Run every command below from the repository's folder. Your own save is safe: batches, moments, tests and the examples use folders of their own. The exceptions are `scripts/reset_new_game.py` and the party generators' `--apply`, which are meant to change it.

## Play a hundred games

```
uv run python -m py_exodus.autoplay.batch --seeds 0-99 --workers 8 --out-dir traces/mine
```

Each seed is one whole game: the real game and its autoplay, without the drawing and the waiting. A line is printed as each game ends:

```
{'seed': 8, 'outcome': 'WON@58244', 'secs': 61.4, 'lv': [25, 25, 25, 25], 'gold': 13047, 'living': 4}
```

That game was won at autoplay's 58,244th step (a step is a key pressed), after about a minute of computing.

| Outcome | Meaning |
|---|---|
| `WON` | Exodus fell. |
| `WIPED` | The whole party died. |
| `STEP_CAP` | Still playing at `--max-steps` (200,000 unless you say otherwise). |
| `CRASHED` | A bug in the code. The trace ends with the Python traceback. |

| Option | Effect |
|---|---|
| `--seeds` | `0-99`, or `1,5,9`, or `3 7 11` |
| `--workers` | Games played at once. Give it up to one per processor core. |
| `--out-dir` | Where the traces go, one file per seed |
| `--max-steps` | When to give up on a game. Discovery games are longer: 600,000 is roomy. |
| `--discovery` | Play in discovery mode |
| `--party-file`, `--random-party`, `--truly-random-party`, `--party-seed` | Other parties: see [Choose a party](#choose-a-party) |

**A seed replays the same game** every time, as long as the code is the same. That is what makes the rest of this guide possible. It holds for batches only: the game in a window runs by the clock, so it goes differently each time.

**Don't edit the code while a batch runs.** The workers can load your half-made change. To keep working meanwhile, run the batch from a second checkout (`git worktree add ../py-exodus-batch`).

## Summarize a batch

```
uv run python scripts/autoplay_atlas.py traces/mine --list
```

It prints the results, how many games reached each milestone and when, what killed the parties that died, and where the steps went. From eight games:

```
runs: 8   outcomes: {'WON': 8}

milestone reach (runs that ever got there, median step):
  all lv>=5         8/8   median step 21057
  Mark of Kings     8/8   median step 11001
  on a ship         8/8   median step 12220
  ...
share of steps by goal (incl. combat): GRIND_AND_LEVEL=71%, AMBROSIA_CARDS_SHRINES=6%, ...
```

`--list` adds a line for each seed. `--seed-min` and `--seed-max` look at some of them.

## Compare two batches

Did a change help? Play the same seeds before and after it, then:

```
uv run python examples/compare_batches.py traces/before traces/after
```

```
50 seeds in both
  before  47 won, median win 56,861 steps
  after   48 won, median win 72,330 steps
  seed 25: WON at 61,108 -> WIPED at 3,722
  seed 27: WIPED at 518 -> WON at 69,381
  seed 31: WIPED at 1,258 -> WON at 62,236
  seed 34: WON at 71,329 -> WIPED at 11,670
  seed 38: WIPED at 10,476 -> WON at 75,034
  won in both: +15,181 steps (median)
```

The total moved by one, but five games changed sides. Be careful with that: a change in the code also changes the dice from that point on, so some seeds flip by luck alone. Look at what happened in the flipped games before you blame or thank the change, and play 100 seeds or more before you trust a small difference.

## Read one game

A trace is a gzipped text file with one JSON object on each line. `examples/read_trace.py` turns one into a story:

```
uv run python examples/read_trace.py traces/mine/trace_7.jsonl.gz
```

```
step       1  levels 1/1/1/1      gold   600  food  150  OUTFIT_BRITAIN
step      99  levels 1/1/1/1      gold    25  food  147  GRIND_AND_LEVEL
...
step  54,524  levels 25/25/25/25  gold   267  food  148  CONQUER_EXODUS
```

The `t` field says what kind of line it is:

| `t` | What it records |
|---|---|
| `start`, `party` | The seed, and the four members |
| `s` | A step: the map and square, the goal, the key, and everyone's HP, MP, food and level |
| `r` | A key pressed while standing still |
| `trip` | A journey planned: where to, what it costs, each leg |
| `combat_start`, `combat_end` | Who was fought, and what it cost or won |
| `autoplay` | Autoplay switched on or off |
| `resumed` | A saved game picked up, with the whole party |
| `end` | The outcome |

In `s` and `r` lines, `src` is `A` for a key autoplay pressed and `M` for yours, and `why` names the line of code that chose autoplay's key. When autoplay does something silly, `why` is the place to start:

```
"why": "_maybe_ready_bare_kit:4956<_step_2d:1388"
```

The full description is at the top of `py_exodus/autoplay/tracer.py`.

**Record your own games** with `uv run exodus --trace`, or turn on **Record Game Trace** in the game's Settings.

## Step into a game

```
uv run python -m py_exodus.autoplay.moment --seed 43290 --discovery --play
```

This replays a batch seed up to its first death, saves it there and opens the game: choose **Journey Onward** and you are in charge. It stops at the first moment the party stands on Sosaria's surface.

| Option | Effect |
|---|---|
| `--step N` | Stop at step N instead of the first death |
| `--play` | Open the game at once. Without it the moment is only saved. |
| `--resume` | Go on with the last moment you played |
| `--max-steps` | How long to look for the moment |

It takes the batch's party options too. Give it the same ones the batch had, or it will be a different game. Moments are kept under `traces/moments`.

## Choose a party

The standard party is a Thief, a Fighter, a Cleric and a Wizard. To test others:

| Option | Party |
|---|---|
| `--random-party` | A sensible random party for each seed |
| `--truly-random-party` | Any race, class and stats for each seed |
| `--party-seed N` | One sensible random party, the same for every seed |
| `--party-file FILE` | Your own |

To make a file, and play it:

```
uv run python scripts/generate_random_party.py --seed 42 --out my_party.json
uv run python -m py_exodus.autoplay.batch --seeds 0-9 --party-file my_party.json --out-dir traces/my-party
```

`scripts/generate_truly_random_party.py` works the same way. With `--apply` instead of `--out`, either one puts the party in your own game.

## Drive the game from Python

`examples/headless.py` opens the real game with no window and no sound, for you to set up and play by key. Put your scripts beside it in `examples/`, so they can import it:

```python
from headless import Game

game = Game(seed=7)
game.press("e")               # Enter: there is nothing here to enter
print(game.where())           # the screen, and the party's square
print(game.said())            # what the message window has said since you last asked
```

| | |
|---|---|
| `Game(seed, party, at)` | A new game on Sosaria. All three are optional; `at` is a square such as `(45, 18)`. |
| `game.press("t", "1", "up")` | Keys, one after another: letters, digits, `up`, `down`, `left`, `right`, `space`, `return`, `esc` |
| `game.wait(seconds)` | Let the game's time pass |
| `game.where()` | The screen's name, and the party's square |
| `game.said()` | New lines in the message window |
| `Game(window=True)`, `game.show(seconds)` | Open the game's window, and draw the game in it |
| `game.picture("shot.png")` | Save what the game would show. It needs no window. |
| `game.party` | The party, to read or change: `game.party.members[0].hp = 1` |
| `game.screen` | The screen on top, with its map, people and monsters |

**Set the scene instead of playing up to it.** `examples/meet_lord_british.py` wants to know what Lord British does for a Thief with 450 experience. It doesn't hunt for the 450: it writes it in, puts the party on the castle's square, enters, and sets it down in front of the throne. Then it plays by key.

```
uv run python examples/meet_lord_british.py
```

```
inside: ('TownScreen', 32, 62)
level 1 -> 2    WELCOME MY CHILD / THOU ART GREATER
level 2 -> 3    WELCOME MY CHILD / THOU ART GREATER
level 3 -> 4    WELCOME MY CHILD / THOU ART GREATER
level 4 -> 5    WELCOME MY CHILD / THOU ART GREATER
level 5 -> 5    WELCOME MY CHILD / EXPERIENCE MORE!
```

**Good to know:**
- Import `headless` before anything from `py_exodus`. It turns off the window and the sound and points saves at a temporary folder, and that has to happen first.
- `game.screen` changes as you enter towns and meet monsters. Ask for it again after a key; don't hold on to the old one.
- In a town, the party's square is `game.screen.avatar_x` and `avatar_y`; in a dungeon it is in `game.screen.state`. `game.where()` knows which to use.
- The same seed and the same keys give the same game in towns and on the surface. Dungeons roll dice of their own; the batch runner seeds those as well.

## One-off experiments

Most questions about the game take a page of code to answer. Two that did:

**How much does a party's level matter?** `examples/fight_odds.py` sets up the same fight many times and lets the game's own Auto-Combat play it.

```
uv run python examples/fight_odds.py --monster dragon --fights 20 --levels 1,5,10
```

```
8 x dragon, 20 fights at each level
  level  1: won   5%   HP lost 100% (median)   3.9 dead a fight
  level  5: won 100%   HP lost  35% (median)   0.0 dead a fight
  level 10: won 100%   HP lost  25% (median)   0.0 dead a fight
```

**How much longer is the way through the Castle of Death if you have never seen it?** `examples/explore_castle.py` never opens the castle in the game at all. It borrows the game's map, its rules for where you can walk and its line of sight, and sends a simple explorer through.

```
uv run python examples/explore_castle.py
```

```
knows the way: 95 steps
exploring: 266 to 463 steps, median 434 (20 tries)
```

**Watch it think.** `examples/watch_castle.py` runs the same explorer where you can see it. In the terminal, the castle's map fills in as the party sees it, with a line underneath saying what it is doing and why:

```
uv run python examples/watch_castle.py
```

With `--window` it is the real game in a window, and the explorer presses the arrow keys:

```
uv run python examples/watch_castle.py --window --seed 3 --delay 0.1
```

**To write your own:**
1. Ask one question that a number can answer.
2. Use the game's own rules and maps wherever you can, so the answer is about the game and not about your copy of it.
3. Seed the dice, and run it enough times to see the spread.
4. Say what you left out. The castle explorer meets no monsters, so it measures the walk and not the danger.

## Tests

```
uv run python -m pytest
uv run python -m pytest tests/test_play_driver.py -q
```

The tests run without a window and never touch your save. `tests/play_driver.py` is another way to drive the game by key, made for tests. The examples in this guide are tested too (`tests/test_tinkering_guide.py`).

## Every script

| Script | What it does | Needs |
|---|---|---|
| `autoplay_atlas.py` | Summarizes a folder of traces | |
| `generate_random_party.py`, `generate_truly_random_party.py` | Make parties | |
| `reset_new_game.py` | **Deletes your saved game** and puts the standard party on the roster | |
| `render_maps.py` | Draws every map as a PNG, into `maps_rendered/` | |
| `readme_screenshots.py` | Takes the README's screenshots from a real autoplay game | |
| `gen_original_sfx.py` | Works out the original's sound effects from its speaker timing and writes them as WAV files | |
| `render_sid_music.py` | Records the C64's music as loops | A SID file from your own copy of the game, and `sidplayfp` |
| `transcode_music.py` | Turns the MIDI soundtrack into OGG files | The MIDI files |
| `extract_c64_font.py` | Reads the C64's font | A memory dump from your own copy of the game |
| `extract_lairware_rsrc.py` | Reads the intro's data from LairWare's Mac port | That port's source |
| `convert_maps.py` | Converted the original's roster and maps to JSON; kept for the record | |

The last five made files that are already in the repository, so you only need them to make those files again. `--help` lists the options of every script that has some.

## Where things are

| Folder | What is in it |
|---|---|
| `py_exodus/screens/` | Each screen: the surface, towns, dungeons, fights, the menus |
| `py_exodus/world/` | Maps, line of sight, what each tile does |
| `py_exodus/combat/` | Fights and Auto-Combat |
| `py_exodus/autoplay/` | Full Autoplay, the tracer, the batch runner and moments |
| `assets/` | Maps, monsters, text, tiles and sound |
| `examples/` | The examples in this guide |
| `docs/analysis/` | Rules research, known differences and open questions |
