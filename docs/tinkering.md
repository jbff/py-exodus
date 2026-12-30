# Tinkering with py-exodus

py-exodus can play itself, thousands of games over, without a window. Everything here grew out of that: tools to play batches of games, see why one failed, step into it at that moment, and try out a question in a few lines of Python.

This guide is for people who want to poke at the code. To play the game, see the [README](../README.md). To see the tools at work first, watch the [Tinker's Trailer](https://youtu.be/l9_E0DbpNhw) (4 minutes).

- [Setting up](#setting-up)
- [Command-line options](#command-line-options)
- [Which autoplay a tool is for](#which-autoplay-a-tool-is-for)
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
- [File formats](#file-formats)
- [Where things are](#where-things-are)

## Setting up

```
git clone https://github.com/jbff/py-exodus
cd py-exodus
uv sync
```

Run every command below from the repository's folder. Your own save is safe: batches, moments, tests and the examples use folders of their own. The exceptions are `scripts/reset_new_game.py` and the party generators' `--apply`, which are meant to change it.

## Command-line options

`uv run exodus` starts the game, and takes these:

| Flag | Effect |
|---|---|
| `--autoplay` | Start in Full Autoplay. |
| `--stop-before-exodus` | Autoplay stops at the Castle of Death's gate, so you play the final fight yourself. It stops there once in each game; `F9` then sends it in. |
| `--autoplay-mode NAME` | `walkthrough` (default) or `discovery`. |
| `--autoplay-version NAME` | `2.0` (default) or `1.0`, the autoplay of py-exodus 1.0. A saved game stays with the one that first played it. |
| `--look NAME` | Look and sound: `pyexodus` (default), `c64` (the five below at the C64 original's) or `custom` (each as set on its own). |
| `--c64` | Short for `--look c64`. |
| `--tiles NAME` | Tile set: `ega` (default) or `c64`. |
| `--music NAME` | Soundtrack: `midi` (default) or `sid` (the C64's). |
| `--dungeon NAME` | Dungeon view: `stone` (default) or `c64` (the C64's wireframe). |
| `--vignettes NAME` | Event pictures: `ours` (default) or `c64` (the C64's scenes). |
| `--font NAME` | Message font: `barlow` (default) or `c64` (the C64's 8x8). |
| `--trace` | Record the game, your keys and autoplay's, to `traces/` (in the folder you run from), or to `--trace-dir DIR`. |
| `--switch-autoplay` | For testing: go on with a game the other autoplay has played. See [Step into a game](#step-into-a-game). |

For the five from `--tiles` to `--font`, `NAME` may be `list` to print the choices. A flag wins over the game's Settings for that run and is not saved. `--stop-before-exodus`, `--autoplay-version` and `--trace` are on the command line only.

The environment variable `PY_EXODUS_SAVE_DIR` moves your saves and settings to another folder.

## Which autoplay a tool is for

There are two autoplays, and most tools work with only one of them:

- **Autoplay 2.0** is the game's default. Its code is in `py_exodus/quest/`, `hands/` and `player/`. Its plans and costs are data you can change: see [Autoplay 2.0's data files](autoplay-2-data.md).
- **Autoplay 1.0** came with py-exodus 1.0. Its code is in `py_exodus/autoplay/`.

| To | Autoplay 2.0 | Autoplay 1.0 |
|---|---|---|
| Play a batch | `scripts/ap2_batch.py play` | `python -m py_exodus.autoplay.batch` |
| Summarize a batch | `scripts/ap2_batch.py wipes`, `scripts/ap2_atlas.py`, `scripts/ap2_measures.py` | `scripts/autoplay_atlas.py` |
| Compare two batches | `examples/compare_batches.py`, `scripts/ap2_batch.py same` | `examples/compare_batches.py` |
| Read one game | A batch's game: open its file. A game you recorded: `examples/read_trace.py` | `examples/read_trace.py` |
| Step into a game | `scripts/ap2_moment.py` | `python -m py_exodus.autoplay.moment` |
| Film a game | `examples/film_game.py` | `examples/film_game.py --autoplay 1.0` |
| Watch the ambush | `examples/ambush.py` | `examples/ambush.py 1.0` |

**The two kinds of batch don't mix.** They write different files, and the summary and reading tools for Autoplay 1.0's can't read Autoplay 2.0's. They also count differently: Autoplay 1.0's batches in *steps* (keys, waits and the rounds of a fight), Autoplay 2.0's in the game's *turns*. To set the two autoplays side by side, play both with `ap2_batch.py`, the old one with `--ap1`: then both are counted in turns.

The lists under [Every script](#every-script) say the same of each script and example.

## Play a hundred games

**With Autoplay 2.0:**

```
uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-mine
```

Each seed is one whole game: the real game and its autoplay, without the drawing and the waiting. A line is printed as each game ends:

```
seed 4: reached, turn 41,021, 89.4 s
```

`reached` is a game won, here at the game's turn 41,021 after a minute and a half of computing. `dead` is a party wiped out, and `neither` a game that got stuck or ran out of turns. The totals come at the end.

| Option | Effect |
|---|---|
| `--seeds` | `7`, or `0-99` |
| `--workers` | Games played at once. Give it up to one per processor core. |
| `--out` | Where the games go, one file per seed (`seed007.jsonl`) |
| `--turns` | When to give up on a game |
| `--discovery` | Play in discovery mode |
| `--party randomish` | A sensible random party for each seed |
| `--party TFCW` | Four classes of your choice, by their first letters: see [Choose a party](#choose-a-party) |
| `--ap1` | Autoplay 1.0 plays instead, written down the same way |

A batch that was cut off goes on where it stopped: a seed whose game has ended is not played again. So give each kind of batch a folder of its own.

**With Autoplay 1.0:**

```
uv run python -m py_exodus.autoplay.batch --seeds 0-99 --workers 8 --out-dir traces/mine
```

It prints a line for each game too:

```
{'seed': 8, 'outcome': 'WON@58244', 'secs': 61.4, 'lv': [25, 25, 25, 25], 'gold': 13047, 'living': 4}
```

That game was won at autoplay's 58,244th step, after about a minute of computing.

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

**A seed replays the same game** every time, with either autoplay, as long as the code and the data files are the same. That is what makes the rest of this guide possible. It holds for batches only: the game in a window runs by the clock, so it goes differently each time.

**Don't edit the code while a batch runs.** The workers can load your half-made change. To keep working meanwhile, run the batch from a second checkout (`git worktree add ../py-exodus-batch`).

## Summarize a batch

**Autoplay 2.0:** `wipes` counts how the games ended, and groups the lost ones by what killed the party and what it was doing. It takes several folders at once.

```
uv run python scripts/ap2_batch.py wipes traces/ap2-mine
```

`ap2_atlas.py` tells how far the games got and where they dragged: when each milestone came, the last one each lost game reached, and the slowest stretches between two milestones with what the party was doing.

```
uv run python scripts/ap2_atlas.py traces/ap2-mine
```

```
100 games, 97 won, median turn 41,580

milestone         games     quick    median      slow
ship                100     2,103     4,831     8,781
...
mark:kings           97     6,586     7,548     9,099
...
the slowest stretches
  seed 1412: 21,356 turns from the start (0) to ship; hunt 43%, rest_near_death 19%, grocer 17%
```

`quick` and `slow` are the turns by which the quickest tenth had it, and all but the slowest tenth. `--slow N` lists more stretches, and `--list` adds a line for each game.

`ap2_measures.py` sets each of Autoplay 2.0's numbers beside what the games measured: what an errand really took against what the planner reckoned, food and torches packed against what was used, and so on. A `*` marks a row with 30 cases or more that is off by half or more: a place to look first.

```
uv run python scripts/ap2_measures.py traces/ap2-mine
```

**Autoplay 1.0:**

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

It also reads games you recorded yourself, by either autoplay ([Read one game](#read-one-game)). In a batch of Autoplay 2.0's it finds nothing: `no traces`.

## Compare two batches

Did a change help? Play the same seeds before and after it. One command serves the batches of either autoplay:

```
uv run python examples/compare_batches.py traces/before traces/after
```

```
32 seeds ended in both
  before  30 won, median win 114,697 turns
  after   30 won, median win 116,488 turns
  the same game, key for key: 0
  seed 1127: reached at 108,166 -> dead at 54,652
  seed 1140: dead at 14,926 -> reached at 133,864
  seed 1141: reached at 124,195 -> dead at 8,205
  seed 1153: dead at 8,052 -> reached at 113,560
  won in both: +3,900 turns (median), 10 sooner, 18 later
```

These are games of Autoplay 2.0, in Discovery. For Autoplay 1.0's own batches it counts in steps, says `WON` and `WIPED`, and leaves out the line on identical games. It won't set steps beside turns: to compare the two autoplays, play both with `ap2_batch.py`.

The totals are the same, but four games changed sides. Be careful with that: a change in the code also changes the dice from that point on, so some seeds flip by luck alone. Look at what happened in the flipped games before you blame or thank the change, and play 100 seeds or more before you trust a small difference.

To check that a change to Autoplay 2.0 made *no* difference, such as a tidied function, ask by which turn each pair of games had parted, if they did:

```
uv run python scripts/ap2_batch.py same traces/before traces/after
```

## Read one game

**A game of Autoplay 2.0's batches** is a plain text file with one JSON object on each line, and no tool to retell it. The `kind` field says what each line is: `errand` lines tell the story, with `why` in words, and `fight`, `death` and `end` lines the rest. The full list is at the top of `scripts/ap2_batch.py`.

**A trace** is what Autoplay 1.0's batches write, and what the game itself records, whichever autoplay plays. It is a gzipped text file, also with one JSON object on each line. `examples/read_trace.py` turns one into a story:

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
| `trip` | A journey planned: where to, what it costs, each leg (Autoplay 1.0 only) |
| `combat_start`, `combat_end` | Who was fought, and what it cost or won |
| `autoplay` | Autoplay switched on or off, and which one, 2.0 or 1.0 |
| `resumed` | A saved game picked up, with the whole party |
| `end` | The outcome |

In `s` and `r` lines, `src` is `A` for a key autoplay pressed and `M` for yours, and `why` names the line of code that chose Autoplay 1.0's key; for Autoplay 2.0 it names the errands under way, the one being done first (`hunt<buy_armour`: hunting, for the armour). When autoplay does something silly, `why` is the place to start:

```
"why": "_maybe_ready_bare_kit:4956<_step_2d:1388"
```

The full description is at the top of `py_exodus/autoplay/tracer.py`.

**Record your own games** with `uv run exodus --trace`. It works with both autoplays and with your own play.

**Film it.** `examples/film_game.py` plays a batch's seed again and writes what it sees to a video, from any point to any other. It needs `ffmpeg`. It films either autoplay:

- **Autoplay 2.0** unless you say otherwise. `--from` and `--to` are the game's turns. For a batch with `--party randomish`, give `--random-party`.
- **Autoplay 1.0** with `--autoplay 1.0`. `--from` and `--to` are the trace's steps. `--party-file`, `--random-party` and `--truly-random-party` work as in the batch.

```
uv run python examples/film_game.py 7 game.mp4 --from 5000 --to 6000
uv run python examples/film_game.py 7 game.mp4 --autoplay 1.0 --from 5000 --to 6000
```

## Step into a game

Take a batch's game over at the moment it went wrong. There is a tool for each autoplay.

**Autoplay 2.0:**

```
uv run python scripts/ap2_moment.py --seed 913 --discovery --play
```

It replays a seed of `ap2_batch.py`, key for key, up to its first death. It tells who died, of what, where and on which errand, saves the game there and opens it: choose **Journey Onward** and you are in charge. `F9` gives the party back to Autoplay 2.0.

| Option | Effect |
|---|---|
| `--turn N` | Stop at the game's turn N instead of the first death |
| `--play` | Open the game at once. Without it the moment is only saved. |
| `--resume` | Go on with the last moment you played |
| `--max-turns` | How long to look for the moment |
| `--discovery`, `--party randomish` | As the batch had them |

It stops at the first moment the party stands on Sosaria's surface. If the party dies out in a town or below before that, the moment is its last turn on the surface before the first death. In discovery, what the party has found out goes with it. Moments are kept under `traces/ap2-moments`.

**Autoplay 1.0:**

```
uv run python -m py_exodus.autoplay.moment --seed 43290 --discovery --play
```

It does the same for a seed of `py_exodus.autoplay.batch`, with `--step N` and `--max-steps` in that batch's steps. It takes the batch's party options too, but for `--party-seed`. Moments are kept under `traces/moments`.

With either, give the options the batch had, and use the code the batch was played with, or it will be a different game.

**Hand a game from one autoplay to the other.** A game stays with the autoplay that first plays it. To go on with the other all the same, start the game with `--switch-autoplay` and the version you want:

```
uv run python -m py_exodus --switch-autoplay --autoplay-version 1.0
```

Load the game and press `F9`. From then on it is that autoplay's, also without the flag once it is saved. In Discovery only the notebook goes with it: each autoplay keeps what else it has found out to itself, so the new one starts out knowing little. To try this on a copy, point `PY_EXODUS_SAVE_DIR` at a folder with the save in it.

## Choose a party

There are two tested parties, and the game's Roster starts either: the **Optimized Party**, a Thief, a Barbarian, a Thief and a Druid, and the **Standard Party**, a Thief, a Fighter, a Cleric and a Wizard. In the batches' options `--party standard` is the one that goes with the autoplay that plays: the Optimized Party for 2.0, the Standard Party for 1.0. **Autoplay 2.0's batches** have two other kinds. `--party randomish` is a sensible random party for each seed, the same one that `--random-party` gives. `--party TFCW` is four classes of your choice, in the order of the slots, by their first letters: here those of the Standard Party, a good second test because it has all the magic. Each class has one ideal character, with a race and stats to suit it; `scripts/tournament.py pool` lists them.

`scripts/tournament.py` plays every such party that has a healer, 875 of them, on the same seeds, and ranks them:

```
uv run python scripts/tournament.py play --seeds 0-1 --workers 8 --out traces/round1
uv run python scripts/tournament.py rank traces/round1 --best 200 --to round2.txt
```

`play --line-ups round2.txt` then plays only the best 200, on other seeds. The Optimized Party was found this way in December 2026: it won all 121 of its games.

**Autoplay 1.0's batches** have more:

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

`scripts/generate_truly_random_party.py` works the same way. With `--apply` instead of `--out`, either one puts the party in your own game, where both autoplays can play it.

**How the two compare.** The README has the results of each with its own parties. On 50 seeds of the Standard Party that neither had seen, 1.0 won 47 in Walkthrough and 43 in Discovery, and a 2.0 from shortly before the release won 48 and 41. Fully random parties (any race, class and stats, with at least one member who can heal) have only played such an earlier 2.0. It won 94 of 100 in Walkthrough and 65 in Discovery. 1.0 won 97 and 86, so it is the safer pick for them in Discovery. With the Optimized Party, 2.0 typically wins in about 37,000 turns, or 76,000 in Discovery.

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

**Build a scene nobody has seen.** `examples/ambush.py` puts a ring of dragons, balrons and daemons around the party outside Britain, then hands the keys to Autoplay 2.0, or to Autoplay 1.0 if you add `1.0`. Both take a good few of them along before the party falls. `examples/hello.py` is the first program every programmer writes, in lava, across Sosaria. Both scripts are under 35 lines and open the game's window; Esc closes it. They are the ones in the [Tinker's Trailer](https://youtu.be/l9_E0DbpNhw).

```
uv run python examples/ambush.py
uv run python examples/hello.py
```

**Or draw one from scratch.** `examples/christmas.py` needs no game at all, only the tiles and the sounds. The Ranger paints a Christmas scene as he walks, one step for each eighth note of Jingle Bells, and the children open the presents with APPAR UNEM. The picture is a small grid of characters at the top of the script, so it is easy to paint your own. `--c64` draws it in the Commodore 64's tiles.

```
uv run python examples/christmas.py
uv run python examples/christmas.py --c64
```

**Good to know:**
- Import `headless` before anything from `py_exodus`. It turns off the window and the sound and points saves at a temporary folder, and that has to happen first.
- `game.screen` changes as you enter towns and meet monsters. Ask for it again after a key; don't hold on to the old one.
- In a town, the party's square is `game.screen.avatar_x` and `avatar_y`; in a dungeon it is in `game.screen.state`. `game.where()` knows which to use.
- The same seed and the same keys give the same game in towns and on the surface. Dungeons roll dice of their own; the batch runner seeds those as well.

## One-off experiments

Most questions about the game take a page of code to answer. None of the examples in this section use an autoplay: the fights are fought by the game's own Auto-Combat, which both autoplays use too. Two questions that did:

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

`examples/tier_odds.py` does the same for every wandering monster at once, and shows beside each whether the spawn tiers let it meet a party of that level. It is how the tiers were set.

**Where do the monsters go?** The game keeps a wandering monster until it dies, 32 at most, and each walks straight at the party until water or mountains stop it. `examples/monster_heat.py` plays the game's own spawning and stepping thousands of times, with the party all over the mainland, and counts where they end stuck: land monsters, pirates and other sea monsters apart.

```
uv run python examples/monster_heat.py --runs 20000 --picture heat.png
```

It prints Sosaria with the piles on it and saves the same as a picture. Autoplay 2.0's hunting circuits (`assets/data/hunting_circuits.json`) were drawn from it: the table at the end says how many stuck monsters each circuit's walk brings on screen.

To see one of those fights instead of counting them, `examples/watch_fight.py` opens the window on it:

```
uv run python examples/watch_fight.py --monster dragon --level 5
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

Run the tests on Python 3.15. `uv` does that by itself: the version is in the file `.python-version`. The game runs on 3.11 and later, but some of the tests fail on 3.14.

The tests run without a window and never touch your save. `tests/play_driver.py` is another way to drive the game by key, made for tests. The examples in this guide are tested too (`tests/test_tinkering_guide.py`).

## Every script

The second column says which autoplay a script plays, measures or reads: 2.0, 1.0, both or neither.

| Script | Autoplay | What it does | Needs |
|---|---|---|---|
| `autoplay_atlas.py` | 1.0's batches; recorded games of both | Summarizes a folder of traces | |
| `watch_hands.py` | 2.0 | Watches Autoplay 2.0's hands press the keys in the real game: a party walks to Lord British and is raised. `--day` sends it shopping and to the healer instead, `--door` to a grocer behind a locked door. `--seeds 0-99 --headless` plays many | |
| `watch_dungeon.py` | 2.0 | The dungeon day: the 24 trials of the hands below ground (lighting a torch, the rod of Kings, fountains, a raid, chests, traps, gremlins, strange winds, a gem, exploring, leaving), each from a party walked to its start, and the last with fights thrown in. `--trial 4` shows one in the window, `--headless` plays the day and says which ended as written; `--raids 0-29` measures a short raid for the cost table instead | |
| `dungeon_trials.py` | 2.0 | Not run on its own: the trials of `watch_dungeon.py` | |
| `costs_below.py` | 2.0 | Not run on its own: what the trips below ground cost as Autoplay 2.0 makes them, and where each figure came from; `quest_costs.py` puts them in the cost table | |
| `costs_games.py` | 2.0 | Not run on its own: what Autoplay 2.0's outings took in its own whole games; `quest_costs.py` puts them in the cost table | |
| `costs_figures.py` | 2.0 | Not run on its own: the figures of the cost table that no recording gives, and its keys, for `quest_costs.py` | |
| `costs_words.py` | 2.0 | Not run on its own: the comments of the cost table, and how the file is written, for `quest_costs.py` | |
| `costs_recordings.py` | 2.0, from 1.0's games | Not run on its own: reads the outings out of recorded games, for `quest_costs.py` | |
| `watch_ap2.py` | 2.0 | Watches Autoplay 2.0 play the opening of a real game: the planner chooses each errand and the hands carry it out, until the party reaches level 5 or dies. The panel's Goal says why, the terminal has a line an errand. `--level 2` makes it short; `--kit` plays on until the party has all four Marks and both Exotics; `--win` plays the whole game, and tells the turns of the cure, each trip for stats, the Cards, level 25 and the win; `--discovery` starts it knowing nothing, and with `--win` prints its Book by page at the end: each fact with its line, place and turn, and each town, dungeon and gate with the turn it was seen; `--seeds 0-99 --headless --workers 8` plays many and prints the totals | |
| `ap2_batch.py` | 2.0; 1.0 with `--ap1` | Plays whole games of Autoplay 2.0 by the batch (`play --seeds 0-49 --workers 8 --out traces/DIR`, `--discovery`, `--party randomish` for a random party with each seed, `--blows` for every fight blow by blow), each to a win or a wipe, and writes each down: the party every 100 turns, every errand, fight and death, and how a wipe came about, and what each errand, dungeon visit and blow did, for the tuning. `--ap1` plays the old autoplay on the same seeds, with turns, keys and time counted the same way. `same DIR DIR` tells whether two runs of the seeds are the same games, key for key; `wipes DIR` counts the ends and groups the wipes by cause | |
| `ap2_moment.py` | 2.0 | Plays a seed of `ap2_batch.py` to its first death and opens the game there for you to take over ([Step into a game](#step-into-a-game)) | |
| `tournament.py` | 2.0 | Plays every party of four classes that has a healer on the same seeds, and ranks them ([Choose a party](#choose-a-party)); `pool` lists the ideal character of each class | |
| `line_ups.py` | 2.0 | Not run on its own: those characters, and the line-ups they make, for `tournament.py` and `--party TFCW` | |
| `ap2_atlas.py` | 2.0's batches | Tells when the games of a batch came to each milestone, how far the lost ones got, and which stretches were the slowest | |
| `ap2_measures.py` | 2.0 | Reads the games `ap2_batch.py` wrote and prints each of Autoplay 2.0's settings beside what the games measured: costs, walks, food and torches packed, health lines, budgets ([every setting](analysis/ap2-tunables.md)). `--won` takes the won games only, `--seeds 0-49` a part of them | |
| `ap2_records.py` | 2.0 | Not run on its own: `watch_ap2.py`'s records of a game: each death as it stood, what each outing brought, each visit to a dungeon, and each new map, blow and fountain | |
| `ap2_blows.py` | 2.0 | Not run on its own: the blows of each fight, one by one, for `ap2_batch.py play --blows`: who struck or healed whom, in which round, with what and for how much | |
| `watch_sea.py` | 2.0 | The sea day: the trials of the hands aboard a ship. `--voyages 0-19` sails real seas instead, `--gates 0-23` goes to the Dungeon of the Snake and home by moongate from each phase of the moons; `--headless` for no window | |
| `watch_ambrosia.py` | 2.0 | The Ambrosia day: a level 9 party at the landing visits the shrines and sails home. `--job stats`, `cards` or `home` says what for; with no ship it wins one from a pirate, `--ship` puts one in the pond; `--seeds 0-9 --headless` plays many | |
| `watch_explore.py` | 2.0 | Looking round: a party at `--level` (5) in discovery, knowing nothing of the map, looks Sosaria over till no region on foot has a way there; `--ship` puts a frigate in the bay and looks the sea over too. It tells the towns and dungeons it found against the map's, what each turn passed waited for, and the seconds a 1,000 turns; `--seeds 0-9 --headless` plays many | |
| `watch_castle.py` | 2.0 | The Castle day: a level 25 party with everything sails past the serpent, enters the Castle of Death and puts in the Cards. It says what the fights and the ball took; `--stats start` leaves out what the shrines sell, `--dead 1` sets out with one dead, `--fights` lists each fight, `--headless` for no window | |
| `depths_trials.py` | 2.0 | Not run on its own: the trips to the rods, for `watch_dungeon.py --rods` | |
| `fights_below.py` | 2.0 | Measures what a fight below ground takes from the party, by its level and the dungeon's, for the cost table | |
| `costs_ships.py` | 2.0 | Not run on its own: how often a hunt leaves the party a ship; `quest_costs.py` puts it in the cost table | |
| `costs_towns.py` | 2.0 | Not run on its own: what the long visits cost as Autoplay 2.0 makes them, behind a town's locked doors and to Dawn; `quest_costs.py` puts it in the cost table | |
| `opening_figures.py` | 2.0 | Plays the opening as `watch_ap2.py --headless` does (or reads games it saved with `--save`) and prints the deaths by cause and the cost rows of the opening's errands at levels 1-4; with `--level 6` also the rows of the trips below ground | |
| `quest_costs.py` | 2.0, from 1.0's games | Measures Autoplay 2.0's cost table from recorded games and prints it as the file to put in place, comments and all; `--apply` prints it with the opening's measured rows in, a record the planner does not use yet; `--below` prints it with the trips below ground as Autoplay 2.0 makes them, which needs no recording | Traces of whole games |
| `generate_random_party.py`, `generate_truly_random_party.py` | 1.0's batches; your own game with either | Make parties | |
| `reset_new_game.py` | Both | **Deletes your saved game** and puts the Optimized Party on the roster, or the Standard Party with `--autoplay-version 1.0` | |
| `render_maps.py` | Neither | Draws every map as a PNG, into `maps_rendered/` | |
| `readme_screenshots.py` | 2.0 | Takes the README's screenshots from a real game of Autoplay 2.0 (`--out DIR` to look at them first) | |
| `render_sid_music.py` | Neither | Records the C64's music as loops | A SID file from your own copy of the game, and `sidplayfp` |
| `transcode_music.py` | Neither | Turns the MIDI soundtrack into OGG files | The MIDI files |
| `extract_c64_font.py` | Neither | Reads the C64's font | A memory dump from your own copy of the game |
| `extract_lairware_rsrc.py` | Neither | Reads the intro's data from LairWare's Mac port | That port's source |

The last four made files that are already in the repository, so you only need them to make those files again. `--help` lists the options of every script that has some.

The examples, with their options under `--help`. (`examples/watch_castle.py` is not the script of the same name: it has an explorer of its own, and no autoplay.)

| Example | Autoplay | What it does |
|---|---|---|
| `examples/headless.py` | Neither | The helper the others use: a game without a window, played by key |
| `examples/meet_lord_british.py` | Neither | Sets up one scene and plays it |
| `examples/ambush.py` | Both: 2.0, or 1.0 with `1.0` | Rings the party with monsters and lets autoplay fight it out |
| `examples/hello.py` | Neither | Writes on Sosaria, in lava |
| `examples/christmas.py` | Neither | Paints a Christmas scene in tiles, and opens the presents |
| `examples/fight_odds.py` | Neither | Fights the same battle many times and counts the wins |
| `examples/tier_odds.py` | Neither | Pits young parties against 8 of every wandering monster, beside the spawn tiers |
| `examples/monster_heat.py` | Neither | Counts where wandering monsters get stuck, and draws the heat map |
| `examples/watch_fight.py` | Neither | Shows one such battle in the game's window |
| `examples/explore_castle.py` | Neither | Explores the Castle of Death knowing only what it has seen |
| `examples/watch_castle.py` | Neither | Shows that explorer at work, in the terminal or the game's window |
| `examples/compare_batches.py` | Batches of both | Compares two batches of games, seed by seed |
| `examples/read_trace.py` | 1.0's batches; recorded games of both | Turns one game's trace into a story |
| `examples/film_game.py` | Both: 2.0, or `--autoplay 1.0` | Films any part of a batch's game, to an mp4 |
| `examples/edit_save.py` | Neither | Shows a save, changes it, or mends its checksum |

## File formats

Everything the game reads is in `assets/`, and everything it writes is in your save folder. Nearly all of it is JSON you can open in an editor, and one file is TOML, which is as easy to read. Some rules live in the code instead, and this guide says which. Run the game from the repository's folder and it uses the `assets/` there, so a change shows the next time you start it. `git checkout assets` puts everything back.

- [Saves](#saves)
- [Settings](#settings)
- [Maps](#maps)
- [Townspeople and what they say](#townspeople-and-what-they-say)
- [Dungeons](#dungeons)
- [Battlefields](#battlefields)
- [Event pictures](#event-pictures)
- [The list of maps](#the-list-of-maps)
- [Tiles and tile sets](#tiles-and-tile-sets)
- [Monsters](#monsters)
- [Shops](#shops)
- [Text, fonts and the intro](#text-fonts-and-the-intro)
- [Sound and music](#sound-and-music)

### Saves

The save folder is `%APPDATA%\py-exodus` on Windows, `~/Library/Application Support/py-exodus` on macOS and `~/.local/share/py-exodus` on Linux. Set `PY_EXODUS_SAVE_DIR` to use another.

| File | What it is |
|---|---|
| `party.json` | The game in progress |
| `roster.json` | The characters in the roster |
| `settings.json` | Look, sound and autoplay settings |

`party.json` and `roster.json` come in a wrapper:

```
{"magic": "U3PY", "checksum": 293935292, "payload": ...}
```

In `party.json` the payload is the party; in `roster.json` it is a list of characters. The checksum is a CRC-32 of the payload, and the game refuses a file whose checksum doesn't match. So after changing a save in an editor, put the right one back:

```
uv run python examples/edit_save.py party.json --fix
```

The same script can make the common changes itself, here into a new file. With neither `--fix` nor `--out` it only shows what is in the save:

```
uv run python examples/edit_save.py party.json --gold 500 --level 10 --out rich.json
```

| Option | What it does |
|---|---|
| `--gold`, `--food` | Gives each member this much |
| `--level` | Sets everyone's level, with the HP that goes with it |
| `--at X Y` | Puts the party on this square of Sosaria |
| `--out FILE` | Writes the result to a new file |
| `--fix` | Writes the result back to the save itself |

Keep a copy of a save before you change it, and quit the game first: it writes its own over yours.

The party:

| Field | Meaning |
|---|---|
| `x`, `y` | The square on Sosaria |
| `map_id`, `dungeon_level` | 0 in a normal save: the game always resumes on Sosaria |
| `transport` | `foot`, `horse` or `ship` |
| `wind_direction` | Where the wind blows from: `NORTH`, `SOUTH`, `EAST`, `WEST`, or `null` for calm |
| `wind_from` | `true`. Saves without it are old ones, which stored where the wind blew to. |
| `moves` | Turns played |
| `moon_phase`, `moon_turns` | The moons, 0 to 23 (Trammel is the phase divided by 3, Felucca the remainder by 8), and the turns that move them |
| `age_count`, `heal_count` | Counters for eating and healing |
| `torch_duration` | Turns of torchlight left |
| `active_member_index` | Whose turn it is, 0 to 3 |
| `members` | One to four characters, below |
| `dynamic_objects` | Ships, horses and chests left on Sosaria: `{"tile": "chest", "x": 44, "y": 17}`. The tiles are `frigate`, `horse` and `chest`. |
| `overworld` | `monsters`: each one's `name`, `tile` and square. `whirlpool`: its square, `x` and `y`, and the way it drifts, `dx` and `dy`. |
| `discovery` | The notebook (`F5`), once begun |
| `autoplay_version` | The autoplay this game goes by, `2.0` or `1.0`, once one has played it |
| `autoplay2` | What Autoplay 2.0 has found out, in a Discovery game it plays, and `lots`, the number by which its equal choices fall |
| `objects_map_id`, `sosaria_objects`, `whirlpool_return` | Used while the party is on Ambrosia. Leave them alone. |

A character, in either file:

| Field | Meaning |
|---|---|
| `name` | Up to 13 capitals |
| `sex` | `M`, `F` or `O` |
| `race` | `human`, `elf`, `dwarf`, `bobbit`, `fuzzy` |
| `profession` | `fighter`, `cleric`, `wizard`, `thief`, `paladin`, `barbarian`, `lark`, `illusionist`, `druid`, `alchemist`, `ranger` |
| `status` | `G` good, `P` poisoned, `D` dead, `A` ashes |
| `hp`, `max_hp`, `mp`, `level`, `exp` | The most MP is worked out from class and stats, so it isn't stored. |
| `str`, `dex`, `int`, `wis` | The four stats |
| `weapon`, `armor` | What is readied and worn, by name: `BOW`, `LEATHER`, or `NONE` |
| `weapons`, `armors` | What is carried, with how many: `{"DAGGER": 2}` |
| `marks` | 1 for each Mark held: Kings, Fire, Snake, Force |
| `cards` | 1 for each Card held: Death, Sol, Moons, Love |
| `keys`, `gems`, `torches`, `powder`, `food`, `gold` | Each member carries their own |
| `food_tenths` | What is left of the ration being eaten, 0 to 9 |
| `portrait_index` | The portrait |
| `roster_slot` | Their place in the roster, from 1 |

Weapons: `DAGGER`, `MACE`, `SLING`, `AXE`, `BOW`, `SWORD`, `SWORD_2H`, `AXE_P2`, `BOW_P2`, `SWORD_P2`, `GLOVES`, `AXE_P4`, `BOW_P4`, `SWORD_P4`, `EXOTIC`. Armour: `CLOTH`, `LEATHER`, `CHAIN`, `PLATE`, `CHAIN_P2`, `PLATE_P2`, `EXOTIC`. Who may use what is in `py_exodus/entities/gear.py`.

### Settings

`settings.json` is a flat list of names and values, with no checksum. A missing or unknown value falls back to its default. The choices are the ones in the game's Settings, and are listed in `py_exodus/settings.py`. What is on the command line only is never read from here.

```
{"look": "pyexodus", "tiles": "ega", "music": "midi", "dungeon": "stone", "death_save": "on", ...}
```

### Maps

Sosaria, Ambrosia, the castles and the towns are 64 by 64 grids in `assets/maps/`:

| Field | Meaning |
|---|---|
| `tiles` | 64 rows of 64 tile numbers, the north row first: the square at x, y is `tiles[y][x]`. The numbers are in [Tiles and tile sets](#tiles-and-tile-sets). |
| `npcs` | The people and monsters in it (not in Sosaria's) |
| `conversations` | Up to eight lines they can say (not in Sosaria's or Ambrosia's, where nobody talks) |

Most files are named for their place. The odd ones are `lcb.json` (Britain), `british.json` (Lord British's castle), `exodus.json` (the Castle of Death), `death.json` (Death Gulch) and `devil.json` (Devil Guard).

Doors have no tile of their own: a lone letter I (46), with no letter to its left or right, becomes a locked door. The original did the same.

### Townspeople and what they say

Each entry in a town's `npcs`:

```
{"tile": 21, "underlying": 1, "x": 22, "y": 32, "ctrl": 1}
```

| Field | Meaning |
|---|---|
| `tile` | What they look like: 21 is a Cleric |
| `underlying` | The tile they stand on |
| `x`, `y` | Where they start. An entry of all zeros is an empty place. |
| `ctrl` | How they move, plus the number of their line |

`ctrl` is a movement plus a line number from 1 to 8 (0 for no line):

| Add | Movement |
|---|---|
| 0 | Stands still |
| 64 | Wanders |
| 128 | Follows the party |
| 192 | Attacks the party |

So 65 wanders and says the first line of `conversations`. To change what someone says, change that line: everyone with the same number says it too.

### Dungeons

A dungeon file has eight levels of 16 by 16 squares: `tiles[level][y][x]`, the top level first. `level_texts` is the message shown on each level. `m.json` is the Dungeon of Doom, `p.json` the Dungeon of the Snake and `mine.json` the Mines of Morinia.

Dungeons have their own numbers, not tile numbers:

| Number | Square |
|---|---|
| 0 | Floor |
| 1 | The Time Lord |
| 2 | A fountain |
| 3 | Strange winds, which blow out torches |
| 4 | A trap |
| 5 | A rod, which gives a Mark |
| 6 | Gremlins |
| 8 | Misty writing |
| 16 | A ladder up |
| 32 | A ladder down |
| 48 | A ladder both ways |
| 64 | A chest |
| 128 | A wall |
| 160 | A secret door |
| 192 | A door |

What a fountain or a rod does depends on its column, from the remainder of x divided by 4:

| x divided by 4 leaves | Fountain | Rod |
|---|---|---|
| 0 | Poisons | Force |
| 1 | Heals | Fire |
| 2 | Hurts | Snake |
| 3 | Cures | Kings |

### Battlefields

The `cnflct_*.json` files are 11 by 11 grids of tile numbers. `monster_starts` has eight squares and `player_starts` four, each `[x, y]`.

| File | Ground | File | Ground |
|---|---|---|---|
| `cnflct_g.json` | Grass | `cnflct_m.json` | Shore |
| `cnflct_b.json` | Brush | `cnflct_a.json` | Ship to the north |
| `cnflct_f.json` | Forest | `cnflct_q.json` | Ship |
| `cnflct_c.json` | Brick floor | `cnflct_r.json` | Ship to the south |
| | | `cnflct_s.json` | Two ships |

### Event pictures

The C64 look shows its event pictures as scenes built from map tiles, 11 by 11, in the `vignette_*.json` files: `fntn` (fountain), `brnd` (the rod), `time` (the Time Lord) and `shrn` (shrine). `tiles` is the grid, in tile numbers. `event` and `source` are notes.

The default pictures aren't files. They are drawn by code, in `py_exodus/ui/`.

### The list of maps

`assets/data/maps.json` ties the maps together, one entry for each:

| Field | Meaning |
|---|---|
| `id` | 0 Sosaria, 1 to 13 castles, towns and Ambrosia, 14 to 20 dungeons, 33 to 41 battlefields |
| `type` | `world`, `city`, `dungeon` or `combat` |
| `fname` | Its file in `assets/maps/` |
| `border_behavior` | `wrap` on Sosaria, which has no edge; `exit` in the other 64 by 64 maps |
| `strolled` | `true` where people leave the party alone, so that Autoplay 2.0 knows every street and shop it can walk to as soon as it enters. `false` where it has to explore: Sosaria, Ambrosia and the Castle of Death. The game's rules don't use it. |
| `portals` | The ways in: the square (`x`, `y`), the map it leads to (`dest`), and where you arrive (`start_x`, `start_y`). Dests 55 to 58 are the shrines. |
| `moongates` | The eight gates on Sosaria, by moon phase |

### Tiles and tile sets

`assets/data/tiles.json` gives each tile number its `name` and its `rule`, which says what the square does: `grass` can be walked on, `water` sailed on, `walls` stops you. What each rule means is in `RULE_ATTRIBS` in `py_exodus/assets.py`. The tiles that block the view are `SIGHT_BLOCKERS` in `py_exodus/world/field_of_view.py`.

The ones you need most in a map:

| Number | Tile | Number | Tile | Number | Tile |
|---|---|---|---|---|---|
| 0 | Water | 5 | Dungeon entrance | 32 | Force field |
| 1 | Grass | 6 | Town | 33 | Lava |
| 2 | Brush | 7 | Castle | 34 | Moongate |
| 3 | Forest | 8 | Floor | 35 | Wall |
| 4 | Mountains | 9 | Chest | 36 | Blank |

10 to 30 are the horse, ships, people and monsters, and 38 to 57 are letters for signs.

**The pictures** are one sheet for each tile set, in `assets/graphics/lairware/`: `ega.png` and `c64.gif`. Each is 192 by 256 pixels, 12 cells across and 16 down, 16 pixels to a cell. Tile n is in row n modulo 16, and in the first column of pair n divided by 16. The cell to its right is its second frame, for tiles that move. To draw your own set, copy a sheet, paint over it, and add its name to `LAIRWARE_TILESETS` and `SOLID_SPRITES` in `py_exodus/assets.py`. Then start the game with `--tiles` and that name.

`assets/graphics/title/` has the title art.

### Monsters

`assets/data/creatures.json`:

```
{"id": 17, "name": "Pincher", "tile": "pincher", "exp": 10, "poisons": true}
```

| Field | Meaning |
|---|---|
| `name`, `tile` | What it is called, and its tile's name |
| `exp` | Experience for a kill |
| `hp` | Give it this many HP. No monster has it today: without it, HP are rolled from the original's table, `LW_MONHPSTART` in `py_exodus/combat/resolver.py`. |
| `undead` | Pontori works on it |
| `swims`, `sails` | It fights at sea, or from a ship |
| `no_chest` | It leaves no chest |
| `poisons` | Auto-Combat goes for it sooner. Which monsters really poison is in the code. |

### Shops

`assets/data/shops.json` has a section for each kind: `WEAPON`, `ARMOR`, `FOOD`, `TAVERNINFO` (pubs), `HEALER`, `GUILDITEM` (guilds), `ORACLEINFO` and `HORSE`. Each has `shops`, where they are, and `items`, what they sell. A shop with `items` of its own sells those instead.

A shop's `x` and `y` must be the square where its merchant starts in the town's map. That is how the game knows who is a merchant.

| In `items` | Meaning |
|---|---|
| `price` | In gold |
| `quantity` | How many you get for it |
| `choice` | The letter to press |
| `weapon`, `armor`, `guild`, `heal` | What is sold |
| `line` | What a pub or an oracle tells you for that price |

### Text, fonts and the intro

| File | What it is |
|---|---|
| `assets/data/ultima3.txt` | The Book of Lore, plain text. A heading starts a chapter, and `*break` is a blank line. The headings are listed in `py_exodus/screens/book.py`. |
| `assets/data/c64_font.json` | The C64's font: 96 `glyphs` of eight rows, `#` for ink |
| `assets/data/lairware_intro.json` | `SGNT` draws Lord British's signature, a step at a time. `DEMO` is the little play under the title: 512 squares, then the 512 tiles to put on them, then the opening scene, 19 by 6. Its tile numbers are doubled. |
| `assets/data/quest_tree.toml`, `quest_costs.toml` | Autoplay 2.0's quest tree, and what each errand costs. Every field is explained in [Autoplay 2.0's data files](autoplay-2-data.md). |
| `assets/data/clues.json` | Autoplay 2.0's clue table: every fact a party can learn, and the lines of the game that tell it ([more](autoplay-2-data.md#cluesjson)). |
| `assets/data/hunting_circuits.json` | Autoplay 2.0's hunting circuits: closed walks by where monsters pile up, each a list of `waypoints` with a `name`, the `towns` near and `why`. Drawn from `examples/monster_heat.py` ([more](autoplay-2-data.md#hunting_circuitsjson)). |
| `assets/fonts/` | Barlow Semi Condensed |

The rest of the game's messages are in the code, beside what they belong to.

### Sound and music

Sound effects have no files: the game makes them, in `py_exodus/sound_effects.py`, from the timing of the original's speaker. Change a sound's routine there, or its line in the catalogue, to change the sound. Footsteps, hits and spells have dice in them, as in the original, so they never sound quite the same twice. To hear them all outside the game, write them as WAV files with `python -m py_exodus.sound_effects --out DIR`.

The default music is the OGG files in `assets/sound/`, named for where they play (`Towns.ogg`, `Combat.ogg`). The C64's is in `assets/music/sid/`, by the original's song numbers, with 0a and 0b for 10 and 11. `loops.json` there records how each was made: its length, its loudness, and whether it loops.

## Where things are

| Folder | What is in it |
|---|---|
| `py_exodus/screens/` | Each screen: the surface, towns, dungeons, fights, the menus |
| `py_exodus/world/` | Maps, line of sight, what each tile does |
| `py_exodus/combat/` | Fights and Auto-Combat |
| `py_exodus/quest/` | Autoplay 2.0's planner: the quest tree, the costs and what the party knows |
| `py_exodus/hands/` | Autoplay 2.0's hands: they look at the game and press the keys |
| `py_exodus/player/` | What joins the two: each errand of the planner's becomes an order for the hands |
| `py_exodus/ap2_controller.py` | Autoplay 2.0 in the game's window: `F9`, `F8`, the speed keys and the panel |
| `py_exodus/autoplay/` | Autoplay 1.0, with its batch runner and moments; and the tracer, which records both |
| `assets/` | Maps, monsters, text, tiles and sound |
| `examples/` | The examples in this guide |
| `docs/rules-decisions.md` | Which version's rule py-exodus follows where they disagree |
| `docs/analysis/` | Rules research, known differences and open questions |
