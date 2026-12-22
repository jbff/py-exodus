# AP2 stage 7: discovery, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a party that starts with an empty notebook and an empty map plays the whole game with the walkthrough's planner, knowing only what it has seen or been told.

**Architecture:** no second planner. A new part of the player, the pen, writes the Book after every look; a new routine of the hands, looking round, walks to the nearest square beside one not yet seen. The Chart counts its changes, so every table made from it can tell when it is stale. The tree gets the lines for moongates, isles, gems and the Castle's plan; each way opens by itself when its job is built.

**Tech Stack:** Python 3, pygame-ce, pytest with pytest-xdist; `scripts/watch_ap2.py`, `watch_ambrosia.py`, `watch_castle.py`, `watch_dungeon.py`, `watch_sea.py`, and a new `scripts/watch_explore.py`.

**Spec:** `docs/superpowers/specs/2026-12-21-ap2-stage-7-discovery-design.md` (approved 2026-12-21). Its draft and the user's six rulings: `.superpowers/sdd/stage-7-draft-design.md`. The planner and hands split: `docs/superpowers/specs/2026-12-16-autoplay-2-design.md` and `2026-12-16-autoplay-2-hands-design.md`.

The spec's `file:line` references are of c8ffdd5a. This plan's are of b0592b78 (the speed branch merged, the hunt's `prey_seen` in). A builder still looks before trusting either.

## Global Constraints

- No tug-of-war gate, counter or tracker. The signal `gate` is read from the picture at every look and remembers nothing. Anything of that kind not in the spec: stop and report NEEDS USER.
- One value, one place, in the game's data where possible. A number or a table written twice is a failed task.
- Members are picked by a score from the game's own factors, never by class.
- The planner decides, the hands carry out. Hands import only `Spot` and `Book` from `quest`; `quest/view.py`, `book.py`, `tree.py`, `costs.py`, `planner.py` never import `py_exodus.world`, `screens` or `autoplay`.
- `py_exodus/autoplay/` (the old autoplay) is never edited. The clue table moves out of it by copying; the old file stays as it is.
- Fix what is stupid; do not chase numbers. A win rate is not a goal of any task.
- No turn is passed without a named goal (a gate, the wind, the moons, prey to come, HP, MP, Dawn).
- No job writes the Book. The pen does (Task 2), from the picture, the Chart, and two notes a job may leave in its order's memory.
- No test depends on the clock, the machine's load or another test.
- No source is edited in a worktree while a whole game runs from it: whole games run from a `git archive` snapshot.
- The walkthrough must not get worse: no seed that wins today may lose. Tasks 1, 2 and 3 each end with whole walkthrough games on seeds 0 to 7, set against the base in `/tmp/claude-1000/s/403923249987/scratchpad/all100.log`.
- The game's own code is the authority on every key, question, square and log line.
- Two counts only: `hands/go.NO_HEADWAY` and `hands/order.TRIES`.
- The hands' line alarm is 3,900 (written once, in the stage 6 design, line 315); the hands are at 3,828. It is an alarm, not a wall. This stage adds some 500 to 700 lines, so it is crossed in Task 3 at the latest. Each builder reports `cat py_exodus/hands/*.py | wc -l` before and after; nobody squeezes clear code. Task 10 looks for fluff and then writes the new figure in that one place. The same holds for `quest/view.py` (399) and `quest/planner.py` (518): they grow only by what a new measure needs, and the builder says by how much.
- Commits have no attribution lines. No pushes, merges or tags by a builder.
- CPU: 8 processes for the whole project at once. `$WORKERS` in each task is set by the controller: 8 for a builder that runs alone, 2 when four run together. A builder runs the test files its task names; the controller runs the full suite at each merge.

## How the build runs

- Tasks 1, 2, 3 in order, one builder each. Then 4, 5, 8 and 9 side by side. 6 may run beside 5 and 8, but not beside 3 (`player/trips.py`), 4 (`player/view.py`) or 9 (the Chart and Go under one way). 7 after 4. 10 last.
- Each task has its own worktree and branch, `ap2-s7-tN`, made from `autoplay-2` at the time it starts: `/sto/prj/py-exodus/.worktrees/ap2-s7-tN`, with `.venv` a link to `../autoplay-2/.venv`. The controller reviews, merges into `autoplay-2`, and runs the full suite with `-n 8` before the next task starts from it.
- Tasks 4, 5, 6, 7, 8 and 9 each add one line to `hands/jobs.py` (`JOBS`). The controller joins those lines at the merge.
- Another builder is changing how a walk on an errand treats a shooter that follows the party (in `hands/go.py` or `hands/field_jobs.py`). It may land before Task 1. Nothing here is planned around it. If it lands, the controller runs the walkthrough base again on that commit, and Tasks 1 to 3 compare against the new base.

**Commands.** Every run is capped and niced. From the task's worktree:

```bash
# tests
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest <files> -n $WORKERS -q

# a script (never `uv run`)
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python scripts/<script>.py <arguments>

# whole games, from a snapshot of the commit; $SCRATCH is the builder's scratch directory
SNAP=$(mktemp -d) && git archive HEAD | tar -x -C "$SNAP" && VENV=$PWD/.venv && cd "$SNAP" && \
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy PYTHONPATH="$SNAP" "$VENV/bin/python" scripts/watch_ap2.py --seeds 0-7 --win --headless --workers $WORKERS > $SCRATCH/s7-tN-walk.log

# the walkthrough against the base: turns, keys and errands of each seed
diff <(grep -E '^seed +[0-7]:' $SCRATCH/s7-tN-walk.log | sed 's/, [0-9]* s$//' | sort) \
     <(grep -E '^seed +[0-7]:' /tmp/claude-1000/s/403923249987/scratchpad/all100.log | sed 's/, [0-9]* s$//' | sort)
```

Eight whole games take about 25 minutes with 8 workers. In the base, seven of the eight win and seed 3 dies at turn 3,567; that is what "the same" means.

## Review Focus

What the spec implies and no trial of its section 11 shows, most likely first. Each has its test in the task named.

- A game saved before this stage has no Chart in it: it loads as a walkthrough, with the full Chart, and plays on (Task 1).
- A chest, or an open moongate, lies on a square never seen: the Chart does not learn that square while it lies there, so it must be no frontier, or the party stands beside it for ever (Task 3).
- Squares that can never be seen (the inside of a mountain range): a region that holds some is never "seen whole". Its exploring ends "no way" and its price is "no way"; nobody walks there twice with nothing new (Task 3).
- A clue the log broke over two lines, or one heard while a shop's or a shrine's screen is up and not a map: it is read all the same (Task 2).
- A party set down on land it has never seen (a gate's landing, the shore of Ambrosia): after one look it knows its own square and those around, and looking round has a goal (Task 3; Task 6 lands there).

---

### Task 1: The switch and the save; the Chart's count

**Worktree:** `ap2-s7-t1`. **Workers:** `$WORKERS`.

**Files:**
- Modify: `py_exodus/hands/chart.py`, `py_exodus/hands/levels.py`, `py_exodus/hands/field_jobs.py` (`_land` only), `py_exodus/player/player.py`, `scripts/watch_ap2.py`
- Create: `tests/test_hands_chart_grows.py`
- Test: also `tests/test_player.py`, `tests/test_hands_levels.py`, `tests/test_hands_field.py`

**Interfaces, produced:**
- `Chart.changes: int`, 0 on a new chart. `Chart._put` adds one when a square becomes known, or is known as something else; a square put as it is known adds nothing. (`chart.py:221-227`.) `Chart.full`, `Chart.from_dict` and `_strolled`'s throwaway chart set `_lands` directly on a new chart and leave it at 0: that is right, a new chart has no table yet.
- `Levels.to_dict() -> dict[str, Any]` and `Levels.from_dict(data: dict[str, Any], assets: AssetManager) -> Levels`: what a visit begins with (`_tiles`, by the tiles' names), the plans known (`_plans`) and the words heard (`words`), as plain sorted data. What a visit changed (`_visit`) and the members' Marks at the last look (`_marks`) are not saved: a loaded game looks at the dungeon as on arriving, as it does today.
- `Player.__init__(self, assets: AssetManager, book: Book, chart: Chart | None = None)`: with no chart, `Chart.full(assets)`, as today.
- `Player.new(assets: AssetManager, *, discovery: bool = False) -> Player` (classmethod): the one place a mode becomes a Book and a Chart. Walkthrough: `fill.everything()` and `Chart.full(assets)`. Discovery: `fill.new()` and `Chart.blank(assets)`. Nothing else in the player asks which mode it is.
- `Player.to_dict()` gains `"chart": self.chart.to_dict()` and `"levels": self.chart.levels.to_dict()`. `Player.from_dict` reads them; a save without `"chart"` gets `Chart.full(assets)`. No table is saved.
- `scripts/watch_ap2.py --discovery`: `opening()` makes its player with `Player.new(assets, discovery=args.discovery)` (`watch_ap2.py:123`). Its docstring says so.
- `field_jobs._land(order, chart)` (`field_jobs.py:240-246`) keeps nothing in the order's memory: it asks `_shore_and_gates(chart, spot, chart.land(SOSARIA))` at every step. An order saved with `shore` and `gates` in its memory loads; the two are not read.

**The tables made from the Chart, each checked for a chart that grows** (spec, section 8). "Holds" means: the builder changes nothing, and the test of Step 1 proves it.

| Table | Where | What it is keyed by | For a chart that grows |
|---|---|---|---|
| `Chart._asked`, given by `land(map_id)` | `hands/chart.py:32`, `:115-119`, dropped at `:227` | the map; dropped by `_put` when a square changes | Holds. Every table below that takes `land` gets a new tuple after a change |
| `Chart._exits` | `chart.py:33`, `:192-198` | the map | Holds: the game's own portals, which never change. (Task 9 makes `exits` answer only for squares seen.) |
| `_pen` | `chart.py:230-234`, `lru_cache(8)` | chart, map, stand, `land` | Holds |
| `_yells` | `chart.py:237-245`, `lru_cache(4)` | chart, map, `land` | Holds |
| `_ground_of` | `hands/route.py:175-192`, `lru_cache(8)`, asked by `_ground` at `:171` | chart, map, craft, marks, `land` | Holds |
| `_beside` | `route.py:195-206`, `@cache` | whether the map goes round, the craft | Holds: no chart in it |
| `Ways` (`_grounds`, `_best`, `_came`, `_reached`, `_queue`) | `route.py:43-116` | one start, on the chart as it was when made | Stale after any change. Holds only because nobody keeps one past a change: `find` (`:119-122`) makes and drops it; the one keeper is next |
| `gates.Begun`, kept as `Trips._begun` | `hands/gates.py:35`, `:116-122`; `player/trips.py:94`, `:149` | start, squares off, ships | Holds: dropped with `_walks` when `found_by` changes, and `found_by` has `chart.land(SOSARIA)` in it (`trips.py:147`) |
| `Trips._walks` | `trips.py:93`, `:142-153` | the goals, under `found_by` | Holds, as above |
| `Trips._tolls`, `_here`, `_shot`, `_lands`, `_fire` | `trips.py:95-102`, dropped at `:246-249` | one look (`sight is self._sight`) | Holds: the Chart changes only between looks |
| `Trips._kept` | `trips.py:89`, `:260-270` | dungeon, depth, `levels.changes`, who walks | Holds |
| `Levels._ways_out` | `hands/levels.py:55`, `:200-207` | the dungeon, `Levels.changes` | Holds |
| `sea._lands` | `hands/sea.py:140-147`, `lru_cache(4)` | chart, map, `land` | Holds |
| `fire._behind_forests` | `hands/fire.py:104-123`, `lru_cache(2)` | `land` alone | Holds |
| `field_jobs._shore_and_gates` | `hands/field_jobs.py:249-256`, `lru_cache(4)` | chart, the circuit's spot, `land` | Holds |
| **the hunt's copy of it, in `order.memory["shore"]` and `["gates"]`** | `field_jobs.py:240-246` | nothing: "as the chart had them when the hunt began" | **Stale. Dropped in this task** (the interface above). With a full chart the answer is the same at every step, so the walkthrough presses the same keys |
| `eyes.letter`, `eyes._manual`; `gear.prices`; `stat_targets._targets` and the others on class and race; `grounds.circuits` | `hands/eyes.py:320`, `:335`; `hands/gear.py:16`; `entities/stat_targets.py:33-127`; `world/grounds.py:42` | the game's own data | Holds: nothing that was in sight is in any of them (spec 8.6) |

No table is re-keyed on `Chart.changes` here: those keyed by `land` are already dropped when the Chart changes, and a full chart pays nothing (spec 8.4). `changes` is for the tables Tasks 2 and 3 add (the pen's, the trips' frontier).

- [ ] **Step 1: Write the failing tests**

`tests/test_hands_chart_grows.py`, with the fixtures `assets`, `play` and `full` as `tests/test_hands_go.py` has them:

```python
HOME = [(x, y) for y in range(32) for x in range(30, 64)]  # the quarter of Sosaria the game begins in


def given_at_once(assets, full, squares):
    numbers, keep = full.to_dict()[str(SOSARIA)], {y * SIZE + x for x, y in squares}
    return Chart.from_dict({str(SOSARIA): [n if i in keep else None for i, n in enumerate(numbers)]}, assets)


def grown(assets, full, order, sight, asks):
    chart = Chart.blank(assets)
    trips = Trips(chart, tree.load(), fill.new())
    for i, (x, y) in enumerate(order):
        chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))
        if i % 50 == 0:
            asks(chart, trips, replace(sight))  # every table is filled while the chart is small
    return chart, trips


@pytest.mark.parametrize("order", [HOME, random.Random(7).sample(HOME, len(HOME))], ids=["by rows", "shuffled"])
def test_a_chart_that_grew_answers_as_one_given_the_same_squares(assets, play, full, order):
    sight = look(play.sm)  # a party on foot beside Lord British's castle
    chart, trips = grown(assets, full, order, sight, answers)
    once = given_at_once(assets, full, HOME)
    assert answers(chart, trips, replace(sight)) == answers(once, Trips(once, tree.load(), fill.new()), replace(sight))
```

`answers(chart, trips, sight)` returns one dict of plain values. It must hold all of these, each for the six squares `CORNERS` the builder picks in `HOME` (the party's own, a town's gate, two squares on the far side of water, one at sea, one not in `HOME`):
- `sea.lands(chart, SOSARIA)` as a set of frozensets of squares;
- `route.find(chart, SOSARIA, a, [b])` for every pair, on foot, and from the square at sea by ship: `None` or `(steps, squares)`;
- `chart.yells(SOSARIA)`, `fire.unseen_reach(chart, SOSARIA)`;
- `field_jobs._land(order, chart)` for one hunt order that is made before the chart grows and kept through it;
- `trips._walk(sight, (b,))` for each corner, and `trips.on_isle(sight)`.

`replace(sight)` gives each asking a look of its own, as a real game does.

In the same file:

```python
def test_the_chart_counts_what_it_learns(assets):
    chart = Chart.blank(assets)
    assert chart.changes == 0
    chart._put(SOSARIA, 5, 5, "grass")
    chart._put(SOSARIA, 5, 5, "grass")  # known already
    assert chart.changes == 1
    chart._put(SOSARIA, 5, 5, "floor")  # known as something else
    assert chart.changes == 2


def test_a_full_charts_count_stands_still_on_sosaria(play, full):
    before = full.changes
    full.note(look(play.sm))
    assert full.changes == before


def test_a_door_locked_again_on_entering_moves_the_count(assets, full):
    # Death Gulch's grocer's door (tests/quest_helpers.GULCH_GROCER): noted open, then the town is entered again
    ...  # put "floor" on the door's square; before = full.changes; full.enter(GULCH map); assert full.changes == before + 1 and full.locked(...)


def test_an_empty_chart_reads_no_map(assets, monkeypatch):
    monkeypatch.setattr(MapLoader, "load_map", lambda *a, **k: pytest.fail("a map was read"))
    assert Chart.blank(assets).land(SOSARIA) == ()


def test_a_town_filled_in_two_orders_has_the_same_pens_and_ways(assets, full):
    ...  # Britain's squares by rows and shuffled, `chart.pen` asked at every 50th: pen of each stand and find() from the gate to each stand equal the full chart's


def test_the_hunts_shore_is_the_charts_as_it_is_now(assets, full):
    ...  # a hunt order begun on a chart of 200 squares; the chart grows to HOME; _land(order, chart) == _land(a new order, chart), and "shore" not in order.memory
```

`tests/test_hands_levels.py`:

```python
def test_levels_saved_and_loaded_know_the_same(assets, play):
    ...  # blank Levels after the walk of test_what_is_met_once_is_gone_for_the_visit_in_the_dark_too
    loaded = Levels.from_dict(json.loads(json.dumps(levels.to_dict())), assets)
    assert loaded.to_dict() == levels.to_dict()
    assert loaded.way_out(map_id) == levels.way_out(map_id) and loaded.words == levels.words
    assert all(loaded.plan_known(map_id, z) == levels.plan_known(map_id, z) for z in range(8))
    assert loaded.tile(map_id, z, x, y) == levels.anew().tile(map_id, z, x, y)  # the chest taken on this visit is back
```

`tests/test_player.py`:

```python
def test_a_discovery_game_saved_and_loaded_is_the_same(assets):
    sm, _ = opening(assets, 0)
    whole = play(sm, Player.new(assets, discovery=True), 500)
    sm, _ = opening(assets, 0)
    player = Player.new(assets, discovery=True)
    first = play(sm, player, 200)
    saved = json.loads(json.dumps(player.to_dict()))
    loaded = Player.from_dict(saved, assets)
    assert json.loads(json.dumps(loaded.to_dict())) == saved  # Book, Chart and Levels
    assert None in saved["chart"][str(SOSARIA)]  # not the full one
    assert first + play(sm, loaded, 300) == whole


def test_a_save_from_before_the_chart_was_kept_loads_with_the_full_one(assets):
    saved = Player.new(assets).to_dict()
    del saved["chart"], saved["levels"]
    loaded = Player.from_dict(json.loads(json.dumps(saved)), assets)
    assert None not in loaded.chart.land(SOSARIA) and loaded.chart.levels.plan_known(DUNGEONS[0], 0)


def test_no_table_is_saved(assets):
    saved = Player.new(assets, discovery=True).to_dict()
    assert saved.keys() == {"planner", "book", "choices", "outs", "now", "chart", "levels"}
    assert saved["levels"].keys() == {"tiles", "plans", "words"}
```

- [ ] **Step 2: Run them; they fail**

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_hands_chart_grows.py tests/test_hands_levels.py tests/test_player.py -n $WORKERS -q
```

Expected: the new tests fail with `AttributeError` (`changes`, `Player.new`, `Levels.to_dict`), `test_the_hunts_shore_is_the_charts_as_it_is_now` on its assertion. If `test_a_chart_that_grew_answers_as_one_given_the_same_squares` fails on anything but `changes` or the hunt's memory, a table in the list above does not hold: fix that table by keying it on `chart.changes` or dropping it, and say which in the report.

- [ ] **Step 3: Build** the interfaces above. Nothing else in the hands changes.

- [ ] **Step 4: Run the tests; all pass**

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_hands_chart_grows.py tests/test_hands_levels.py tests/test_player.py tests/test_player_trips.py tests/test_player_wall.py tests/test_hands_field.py tests/test_hands_route.py tests/test_hands_go.py tests/test_hands_sea.py tests/test_hands_gates.py tests/test_hands_dig.py -n $WORKERS -q
```

Expected: exit code 0. `test_the_same_seed_presses_the_same_keys` and `test_saved_and_loaded_the_same_keys_follow` pass unchanged.

- [ ] **Step 5: The trial.** A discovery game runs and is watched for 2,000 turns, to see that the switch works; it is not asked to be clever yet (the hunt still passes turns on unknown land: Task 3).

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python scripts/watch_ap2.py --seed 0 --discovery --headless --turns 2000
```

Expected: it ends "neither (2,000 turns)" or "reached", with no traceback. The report has its last ten errand lines.

- [ ] **Step 6: Commit**

```bash
git add -- py_exodus/hands/chart.py py_exodus/hands/levels.py py_exodus/hands/field_jobs.py py_exodus/player/player.py scripts/watch_ap2.py tests/test_hands_chart_grows.py tests/test_hands_levels.py tests/test_player.py
git commit -m "The player takes the Chart it is given and saves it; the Chart counts its changes"
```

- [ ] **Step 7: The walkthrough, seeds 0 to 7,** by the whole-game command and the `diff` of the Commands section, with `tN` as `t1`. Expected: the `diff` prints nothing. Nothing in this task can touch a walkthrough's keys; a difference is a bug to find before the task is handed in.

---

### Task 2: The pen; the clue table's one home; the tree's new lines

**Worktree:** `ap2-s7-t2`. **Workers:** `$WORKERS`.

**Files:**
- Create: `py_exodus/player/pen.py`, `py_exodus/quest/clues.py`, `assets/data/clues.json`, `tests/test_player_pen.py`, `tests/test_quest_clues.py`
- Modify: `py_exodus/quest/book.py`, `quest/fill.py`, `quest/sim.py`, `quest/view.py`, `quest/tree.py`, `quest/tree_check.py`, `quest/from_game.py`, `assets/data/quest_tree.json`, `assets/data/quest_costs.json`, `scripts/quest_costs.py`, `py_exodus/player/player.py`, `player/view.py`, `player/orders.py`, `hands/chart.py`, `hands/levels.py`, `hands/shops.py`, `hands/order.py`, `scripts/watch_ap2.py`
- Test: also `tests/test_quest_tree.py`, `test_quest_book.py`, `test_quest_planner.py`, `test_quest_sim.py`, `test_player.py`, `test_hands_shops.py`

**Interfaces, consumed:** `Chart.changes`, `Player.new` (Task 1).

**Interfaces, produced:**

*The clues.*
- `assets/data/clues.json`: `{"note": ..., "facts": {fact: its short note, ...}, "clues": [[fragment, [fact, ...]], ...]}`, copied from `FACT_NOTES` and `CLUES` of `py_exodus/autoplay/discovery.py:49-139`, in their order. The old file is not touched.
- `quest/clues.py`: `FACTS: tuple[str, ...]`, `NOTES: dict[str, str]`, `CLUES: tuple[tuple[str, tuple[str, ...]], ...]`, and `read(text: str) -> list[tuple[str, tuple[str, ...]]]`: each fragment found in `text` with its facts; `text` is matched upper-case with runs of white space as one space, so a line the log broke still matches.
- `book.FACTS` goes (`quest/book.py:32-39`). `tree_check.py:8`, `tests/test_quest_tree.py:15`, `tests/test_quest_planner.py:22` read `clues.FACTS`. `fill.everything` learns `clues.FACTS` (`fill.py:79`); `sim.facts_in` reads `clues.read` (`sim.py:133-134`) and its notes `clues.NOTES` (`sim.py:557`).

*The Book.*
- New kinds in `SPOT_KINDS`: `shrine` (a shrine seen and not yet known which), and, among `OPEN_KINDS`, `isle` and `unstepped`. Names for two there are: `UNSEEN = "unseen"`, `UNSEEN_SEA = "unseen_sea"`.
- `Book.learn(fact, line: str = "", at: Spot | None = None, turn: int = 0) -> bool` and `Book.add(kind, spot, turn: int | None = None) -> bool` keep, for what is new, the line and place a fact was heard at and the turn a spot was first written: `Book.heard: dict[str, tuple[str, Spot | None, int]]`, `Book.seen_at(kind: str, spot: Spot) -> int | None`. Both are saved with the book; a book without them loads. They do not count among `changes`.
- `fill.new()` is the discovery book's whole beginning: the hunting circuits, and the regions of Sosaria as `unseen` and `unseen_sea`, one spot at the middle of each (`sim.py:364-368` moves here). `fill.everything()` no longer starts from `new()`: it adds the circuits itself, and has no region. `fill.BY_TILE` is public (`fill.py:28-30`).
- The region's size is the tree's: `"region": 16` in `quest_tree.json`, in `tree.LINES` and `Tree.region`. `sim.REGION` goes (`sim.py:83`, `:227`, `:364`); the sim reads the tree's.

*The tree* (`quest_tree.json`; its `note` gets a sentence for each). None of these changes what a walkthrough is asked or chooses:
- Emergency, last in the list, after `chest`: `{"id": "gate", "label": "to step through the moongate in sight", "state": "Moongate in sight", "short": "Moongate", "signal": "gate", "ways": ["step_through"]}`.
- Ways: `step_through` (`does: "step_through"`, `cost: "gate"`, no spot, `needs: [["hp", "fit", "living"], ["fed_for_gate"]]`); `explore_gate` (`does: "step_through"`, `cost: "explore_gate"`, `spot: "unstepped"`, `pack: [["alive"], ["hp", "fit", "living"], ["fed_for_gate"]]`, `yields: ["learn"]`); `dig_isle` (`does: "dig_isle"`, `cost: "dig"`, `spot: "isle"`, `knows`, `needs` and `pack` as `dig_weapon`, `yields: ["learn"]`); `explore_castle` (`does: "explore_castle"`, `cost: "castle"`, `spot: "castle"`, `knows` as `enter_castle`, `yields: ["castle_plan"]`); `buy_gems` (as `buy_torches`, `buys: "gem"`, `yields: ["gems"]`).
- Needs: `castle_plan` (`test: ["done:castle_plan"]`, `ways: ["explore_castle"]`); `gems` (`sort: "packed"`, `test: ["gems", 1]`, `ways: ["buy_gems"]`); `gate_seen` (`test: ["gate_seen"]`, no ways); `fed_for_gate` (`test: ["done:fed_for_gate"]`, no ways). `learn` gets `explore_gate` and `dig_isle` at the end of its ways. `enter_castle` asks `["castle_plan"]` last, after `["at_castle"]`.
- Left for later tasks, because each changes a price or a pack: the gems in the packs of `explore_dungeon` and `explore_depths` (Task 5); the whirlpool's spot (Task 8).
- `quest_costs.json` gets two rows of `do`, written by `scripts/quest_costs.py` from `world/moons` and marked `guess` in every band: `gate`, the turns a gate stands open (three phases of `TURNS_PER_PHASE`); `explore_gate`, half a round of the moons (`CYCLE // 2`).
- `quest/view.py`: `SIGNALS` gets `"gate"` at its end; the measure `gate_seen` reads it as `chest_seen` reads `chest`. `player/view.py:49` unpacks one more name and leaves it down (Task 6 raises it).
- `View.done` gets `castle_plan` and `fed_for_gate` from the player: `from_game.view_of(..., known: frozenset[str] = frozenset())` adds them to `done` (`from_game.py:138`), and `player/view.view(..., known=...)` passes on what `Trips.known(sight) -> frozenset[str]` gives. In this task `Trips.known` gives `castle_plan` when no square of the Castle of Death is unknown on the Chart, and never `fed_for_gate`. Task 9 makes the first the spec's (a way from the door to the four panels); Task 6 builds the second. The paper game has `castle_plan` in every view.

*The Chart, for the pen.*
- `shops.KINDS`: the Book's kind for each of the game's vendor types (`FOOD` grocer, `HEALER` healer, `GUILDITEM` guild, `WEAPON` weapons, `ARMOR` armour, `TAVERNINFO` pub, `ORACLEINFO` oracle). Its one home; Task 10 makes `fill.py` read it.
- `Chart.shops(map_id: int) -> dict[str, Square]`: by kind, where to stand for the town's shop of that kind, of those whose keeper's square the Chart knows and whose stand (`Chart.stands`) has a way from the town's way in over known squares with no locked door. Of several of a kind, the fewest steps from the way in, then the smaller square. The keepers and their kinds are the game's vendors of that map (`assets.get_vendors_for_map`): a town is known whole on entering (user, 2026-12-16).
- `Levels.found() -> Iterator[tuple[Place, DungeonTile]]`: every rod whose Mark is known, every fountain whose kind is known, and the Time Lord, of what a visit begins with.

*The pen* (`player/pen.py`):
- `Pen(book: Book, chart: Chart, tree: Tree)` and `Pen.write(sight: Sight, order: Order | None = None) -> None`. It holds nothing that is saved; it may keep `chart.changes` and `levels.changes` of its last writing, to skip what cannot be new.
- `Player.step` calls it once a step, right after `self.hands.step(sm, sight)` and before `_ended` is looked at (`player.py:93-100`), with the order that was at work: the hands have noted the look by then, and the planner hears of an errand's end with the Book already written. The order of looking and asking does not change.
- At every look, whatever the place: each line of `sight.said` joined is read by `clues.read`; a new fact is learned with its fragment, the party's `Spot` and `sight.turn`.
- On Sosaria, from `sight.seen`: a `towne` tile is a `town` and, when new, `untalked`; a `dungeon` tile a `dungeon` and, when new, `unexplored` and `undelved`; a `castle` tile a `town` if the Book has no town on a castle's tile yet, else the `castle` (one function, `_castle_kind`; see Open for the user, 2); the squares north of the snake's north tile and south of its south tile are `serpent` (the keys of `chart.yells`); a known gate site with a gate to a number the Book has no site for, by the moons' rule (`world/moons.phases` over a round), is `unstepped`.
- In a town whose way in is a `town` of the Book (so never Dawn): each of `chart.shops(map_id)`; a pub or an oracle only while none of its kind is crossed off. Lord British in sight (`Figure.lord_british`): `lord_british` on the first open square beside him in the order south, north, east, west (`fill.py:51`), and, when new, `unasked`.
- On Ambrosia: a `shrine` tile is a `shrine`, unless a `shrine:<card>` is on that square.
- Below ground, when `levels.changes` has moved: each of `levels.found()` by `fill.BY_TILE`, and the Time Lord as `time_lord`.
- From a fact: on `dawn_where`, the spot `dawn`, west and south of the Book's castle-town by the numbers in the line itself (the fragment's "WEST-8, SOUTH-35" is read, not written again); on `mark_kings`, `unasked` is crossed off; on `evocare`, `circle`.
- Isles: while the Book knows `dig_isles` and lacks a dig site, each square of a land the Chart shows whole (no square of it beside one not known) that holds no town, dungeon, castle or gate site is an `isle`.
- Ends: a region is crossed off, under both kinds, when the Chart knows every square of it; an `unstepped` site when the Book has a site for each of its three numbers.
- Two notes a job may leave in its order's memory, read at every look: `memory["no_more"] = True`: the place the order is for has no more to tell, and `order.spot` is crossed off under `order.shop`, the way's kind (for `pub` and `oracle`, every spot of the kind); `memory["found"] = [[kind, map_id, x, y, z], ...]`: what the job found out by doing, each added. This is how Tasks 3 to 9 tell the Book without writing it.
- The pen crosses off only what the Book holds, and adds nothing the Book has: in a walkthrough `book.changes` never moves by it.
- `Order.region: int = 0`, the tree's region, set by `orders.order_for` as `starving` is (`player/orders.py:29-30`): Task 3's job needs it.
- `scripts/watch_ap2.py --shadow`: beside the walkthrough's player, a second Book (`fill.new()`), Chart (`Chart.blank`) and Pen are fed every look the player's hands noted (`chart.enter` on a new map, `chart.note`, `gates.note`, `sea.note`, `pen.write`). At the end it prints, by kind, the spots of the second Book that the full Book has on the same square, those it has not (there must be none but `shrine`, the open kinds and the regions), and the full Book's that were never seen.

- [ ] **Step 1: Write the failing tests**

`tests/test_quest_clues.py`:

```python
def test_the_clue_table_is_the_old_autoplays():
    assert clues.NOTES == discovery.FACT_NOTES and list(clues.NOTES) == list(discovery.FACT_NOTES)
    assert tuple((f, tuple(facts)) for f, facts in clues.CLUES) == discovery.CLUES


@pytest.mark.parametrize("line", every_line_of_the_game())  # each person's, each pub's and oracle's, each writing, Lord British's, the Time Lord's
def test_every_line_gives_its_facts(line):
    told = list(dict.fromkeys(f for _, facts in clues.read(line) for f in facts))  # each once, in the table's order
    assert told == discovery.learn(discovery.new_notebook(), line, "")


def test_a_line_the_log_broke_is_still_read():
    assert clues.read("THE ONE WAY IS LOVE, SOL,\n  MOONS & DEATH, ALL ELSE FAILS.") == [("WAY IS LOVE, SOL, MOONS & DEATH", ("card_order",))]


def test_all_the_lines_together_tell_every_fact():
    assert {f for line in every_line_of_the_game() for _, facts in clues.read(line) for f in facts} == set(clues.FACTS)
```

`every_line_of_the_game()` is `sim.world()`'s sources read again from the game's data in the test file. If the last test fails because some fact has no line in the game, the report names the fact; the assertion then lists those facts by name.

`tests/test_player_pen.py` (fixtures `assets`, `play`, `full` as the hands' tests; `pen(book, chart)` makes `Pen(book, chart, tree.load())`):

```python
def test_a_town_in_sight_is_written_with_its_open_kind(assets, play):
    book, chart = fill.new(), Chart.blank(assets)
    sight = look(play.sm)  # beside Lord British's castle; Britain's tile is in sight
    chart.note(sight)
    pen(book, chart).write(sight)
    assert Spot(SOSARIA, 46, 19) in book.spots("town") and Spot(SOSARIA, 46, 19) in book.spots("untalked")
    assert book.spots("town")[0] == Spot(SOSARIA, 45, 18) and not book.spots("castle")  # his castle is a town
    assert book.seen_at("town", Spot(SOSARIA, 46, 19)) == sight.turn


def test_the_other_castle_is_the_castle(assets, play): ...      # with a castle-town in the Book, the tile at (10, 53) in sight: "castle", no "untalked"
def test_a_dungeon_in_sight_has_both_open_kinds(assets, play): ...  # (56, 6): dungeon, unexplored, undelved
def test_a_clue_is_learned_with_its_line_place_and_turn(assets, play):
    ...  # a sight with said=("<BRIBE> GUARDS",) in Moon at turn 77
    assert book.knows("bribe") and book.heard["bribe"] == ("<BRIBE> GUARDS", Spot(moon, x, y), 77)
def test_a_clue_is_read_under_a_screen_that_is_no_map(assets, play): ...  # place "other", the same line: learned
def test_dawn_is_worked_out_from_the_line_and_the_castle(assets, play): ...  # "WEST-8, SOUTH-35, AND AWAIT DAWN" heard: book.spots("dawn") == (Spot(SOSARIA, 37, 53),)
def test_the_mark_of_kings_heard_crosses_lord_british_off(assets, play): ...  # "unasked" held, then "SEEK YE, THE MARK OF KINGS": not held
def test_the_shops_of_a_town_entered_are_where_the_full_book_has_them(assets, full_book, town): ...  # parametrized over every town of services.GATES but Dawn and the Castle of Death: chart.enter(town) on a blank chart; pen writes; for each kind, book.spots(kind) of that town <= full_book's; none behind a locked door
def test_a_shop_behind_a_door_is_written_once_the_door_is_seen_open(assets): ...  # Death Gulch's grocer (GULCH_GROCER): not after enter; after the door's square is put as floor: its spot is the full book's
def test_dawns_shops_are_not_written(assets): ...
def test_lord_british_seen_is_on_the_full_books_square(assets, play, full_book): ...
def test_a_rod_touched_is_written_with_its_mark(assets): ...  # Levels learn MARK_KINGS at a place: "rod:kings" on it; a rod not touched: nothing
def test_a_shrine_seen_is_a_shrine_until_it_is_known_which(assets): ...
def test_a_site_with_a_gate_to_a_number_not_known_is_unstepped(assets):
    ...  # the Book has site 0 only: Spot of site 0 in "unstepped"; with sites for all three numbers the moons give site 0, it is crossed off
def test_a_region_seen_whole_is_crossed_off(assets, full): ...  # all 256 squares of one region put on the chart: gone from "unseen" and "unseen_sea"; one square short: still held
def test_isles_are_written_only_with_the_clue_and_a_dig_still_to_find(assets, full): ...  # the isle of the weapon dig seen whole: no "isle" without dig_isles; with it, every square of it; none on the mainland; none once both dig sites are in the Book
def test_a_jobs_notes_are_written(assets, play):
    order = Order("talk", "learn", Spot(SOSARIA, 46, 19), shop="untalked", memory={"no_more": True, "found": [["circle", 4, 48, 48, 0]]})
    ...
    assert Spot(SOSARIA, 46, 19) not in book.spots("untalked") and book.spots("circle") == (Spot(4, 48, 48),)
def test_the_last_pub_line_closes_every_pub(assets): ...  # two pubs held; an order with shop "pub" and no_more: neither held, and a pub seen later is not written
def test_the_pen_writes_nothing_into_a_full_book(assets):
    sm, _ = opening(assets, 3)
    player = Player.new(assets)
    before = player.book.to_dict()
    play(sm, player, 1500)
    after = player.book.to_dict()
    assert {k: v for k, v in after.items() if k not in ("ships", "pirates")} == {k: v for k, v in before.items() if k not in ("ships", "pirates")}
```

`tests/test_quest_tree.py`: `test_the_region_is_the_trees` (`tree.load().region == 16`, and `sim` has no `REGION`); `test_the_gate_is_the_last_emergency` (`tree.load().emergencies[-1].id == "gate"` and the one before is `chest`); `test_the_new_ways_are_closed_until_their_jobs_are_built` (each of `step_through`, `explore_gate`, `dig_isle`, `explore_castle` has `near == NOWHERE` in `opened(tree.load())` while its `does` is not in `JOBS`). `tests/test_quest_book.py`: `test_a_new_book_has_the_circuits_and_the_regions` (16 `unseen`, 16 `unseen_sea`, nothing else but `ground`), `test_the_walkthrough_has_no_region`, `test_what_was_heard_and_when_survives_a_save`; `test_every_kind_is_filled_but_those_for_finding_out` lets `shrine` be empty too. `tests/test_quest_sim.py` and `test_quest_planner.py` pass with `FACTS` read from `clues` and nothing else changed: the paper game's figures (17 of 20 and 7 of 10 in its tests) are the same.

- [ ] **Step 2: Run them; they fail** (no `clues`, no `pen`).

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_quest_clues.py tests/test_player_pen.py tests/test_quest_tree.py tests/test_quest_book.py -n $WORKERS -q
```

- [ ] **Step 3: Build, in this order,** each with its tests green before the next: the clues and `FACTS`; the Book's kinds, notes and `fill.new`; the region in the tree; the tree's new lines, the costs' two rows, the signal's name and `known`; `Chart.shops` and `Levels.found`; the pen and its call in `Player.step`; `--shadow`.

- [ ] **Step 4: Run the tests; all pass**

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_quest_clues.py tests/test_player_pen.py tests/test_quest_tree.py tests/test_quest_book.py tests/test_quest_planner.py tests/test_quest_sim.py tests/test_quest_stuck.py tests/test_quest_view.py tests/test_quest_costs.py tests/test_quest_costs_script.py tests/test_quest_wall.py tests/test_player_wall.py tests/test_player.py tests/test_player_trips.py tests/test_hands_shops.py tests/test_hands_levels.py tests/test_hands_chart_grows.py -n $WORKERS -q
```

Expected: exit code 0.

- [ ] **Step 5: Commit** (the files of this task by name; message "The pen writes the Book; the clue table and the region have one home; the tree's lines for stage 7").

- [ ] **Step 6: The trial and the walkthrough, in one run.** Seeds 0 to 7 by the whole-game command with `--shadow` added, then the `diff`. Expected: the `diff` prints nothing (the pen adds nothing to a full Book, and the new lines of the tree are closed or met). For each winning seed the shadow's last lines say: no spot of the second Book off the full Book's square; the towns, dungeons, shops, rods, fountains, shrines and gate sites the party saw, each with its turn. The report has seed 0's lines whole, and for all eight the count of spots by kind.

---

### Task 3: Looking round; `explore` by land and sea; the regions' price; the hunt's walk

**Worktree:** `ap2-s7-t3`. **Workers:** `$WORKERS`.

**Files:**
- Create: `py_exodus/hands/look_round.py`, `scripts/watch_explore.py`, `tests/test_hands_look_round.py`
- Modify: `py_exodus/hands/field_jobs.py` (the hunt), `hands/jobs.py`, `py_exodus/player/trips.py`
- Test: also `tests/test_hands_field.py`, `tests/test_player_trips.py`, `tests/test_player.py`

**Interfaces, consumed:** `Chart.changes` (Task 1); `Order.region`, `book.UNSEEN`, `book.UNSEEN_SEA`, the pen crossing a region off when it is seen whole (Task 2).

**Interfaces, produced:**
- `look_round.frontier(chart: Chart, map_id: int, craft: Transport, seen: Collection[Square] = ()) -> frozenset[Square]`: every known square open to `craft` (`Chart.open_to`) with, among the eight around it (`chart.AROUND`), one that is not on the Chart and not in `seen`. `seen` is `sight.seen`: a chest or an open gate lies on a square the Chart may not learn, and the party sees it all the same. No square that takes the party elsewhere is one (`Chart.takes_away`).
- `look_round.region(spot: Spot, size: int) -> Callable[[Square], bool]`: whether a square is in the region whose middle `spot` is.
- `look_round.of(squares: Set[Square], chart: Chart, map_id: int, within: Callable[[Square], bool]) -> frozenset[Square]`: those of a frontier that have an unknown square `within` beside them. So a region's frontier may stand a step outside it.
- `look_round.walk(sight: Sight, chart: Chart, squares: Set[Square], towards: Square | None = None, **walk) -> Walk | None`: the walk to one frontier square. With no `towards`: the nearest by `route.find` in the craft the party is in; if that craft has no way to any, all of them as goals, for Go to find a way by ship or gate. With `towards`: the one nearest that square by `sosaria_steps`. The walk's `trip` names its goal (`f"look {x},{y}"`), so each has a Go and a headway of its own. None: `squares` is empty. `**walk` are `Walk`'s own fields (`off`, `wary`, `instead`).
- `look_round.explore(order: Order, sight: Sight, chart: Chart) -> Next`, the job `explore` in `JOBS`: first `order.enter(order, sight, chart, SOSARIA)`. Then, with `craft` foot for `order.shop == "unseen"` and ship for `"unseen_sea"`: `Done()` when no square of the region is unknown; else the walk to the region's frontier; `Failed("no way")` with none. It never presses a key itself and never waits.
- The hunt (`field_jobs.py:169-218`, `leg_of` at `:228-237`): where its walk to the waypoint has no way, its `instead` is the walk to the frontier square of Sosaria nearest that waypoint (`look_round.walk(..., towards=waypoint, instead=<what it is today>)`), and only with no frontier square at all what it is today, the wait for prey. With a full chart there is no frontier, so a walkthrough's hunt is as it was.
- `Trips._toll` (`trips.py:111-116`): for a way whose `spot` kind is `UNSEEN` or `UNSEEN_SEA`, the goals are the region's frontier for that craft, and the toll is `NO_WAY` when there is none or the hands know no way to any (`_no_way`); else the shots on that walk, as for any walk over Sosaria. `Trips._goals` gives the same squares, so `over` counts a gate's way to them. The frontier of all regions is worked out once for `chart.changes` and kept by it (`Trips._frontiers`), not once a look.
- `scripts/watch_explore.py --seeds A-B [--ship] [--level N] [--turns N] [--headless] [--workers N]`, shaped after `scripts/watch_sea.py`: a new party with every member at `--level` (5 if not given) and its HP to match, `Player.new(assets, discovery=True)`; `--ship` puts a frigate beside the start. It plays until no `unseen` (with `--ship`: nor `unseen_sea`) region has a way, or `--turns` (20,000). It prints, for each seed: the towns and dungeons in the Book against those on the land the party began on (read from a full chart by `sea.lands`); with `--ship`, the same for every land, and whether the whirlpool was in sight; every `space` key with the order that pressed it and what it waited for; the turns; seconds per 1,000 turns.

- [ ] **Step 1: Write the failing tests**

`tests/test_hands_look_round.py`:

```python
def test_every_square_around_the_party_is_in_sight(assets):
    sosaria = load_map(SOSARIA, assets)
    for x, y in ((x, y) for x in range(SIZE) for y in range(SIZE)):
        seen = compute_fov(sosaria, x, y)
        assert all(((x + dx) % SIZE, (y + dy) % SIZE) in seen for dx, dy in AROUND)  # so a frontier always shrinks


def patch(assets, full, squares):  # a blank chart with those squares of Sosaria as the full one has them
    ...


def test_a_frontier_square_is_open_known_and_beside_the_unknown(assets, full):
    chart = patch(assets, full, [(x, y) for x in range(40, 51) for y in range(13, 24)])
    edge = look_round.frontier(chart, SOSARIA, Transport.FOOT)
    assert edge and all(chart.open_to(SOSARIA, *at, Transport.FOOT) for at in edge)
    assert all(40 in at or 50 in at or 13 in at or 23 in at for at in edge)  # only the patch's rim
    assert not look_round.frontier(full, SOSARIA, Transport.FOOT)            # a full chart has none


def test_at_sea_the_frontier_is_water(assets, full): ...          # craft SHIP: every square of it is water
def test_a_chest_or_an_open_gate_on_a_square_never_seen_is_no_frontier(assets, full):
    ...  # one unknown square in the middle of a known patch: its neighbours are frontier; with that square in `seen`: none is
def test_a_regions_frontier_may_stand_a_step_outside_it(assets, full): ...
def test_the_walk_is_to_the_nearest_and_named_after_it(assets, play, full):
    ...  # walk = look_round.walk(sight, chart, edge); walk.goals == (nearest,); walk.trip == f"look {nearest[0]},{nearest[1]}"
def test_with_no_way_in_the_crafts_own_all_are_goals(assets, play, full): ...  # the frontier lies across water: goals == every square, sorted
def test_looking_round_never_goes_back_and_forth(assets):
    ...  # a real game, seed 0, level 5, Player.new(discovery=True) given only explore orders for the home region for 400 keys:
    #     the count of unknown squares in the region never rises, and no square is stood on more than twice running
def test_a_region_known_whole_is_done(assets, play, full): ...      # explore on a full chart: Done()
def test_a_region_with_no_frontier_left_fails_no_way(assets, play, full):
    ...  # the region known but for one square inside mountains: Failed("no way"), no Walk
def test_from_a_town_it_first_goes_out(assets, play): ...           # in Britain: the Walk is the way out
```

`tests/test_hands_field.py`:

```python
def test_a_hunt_with_no_way_to_its_circuit_walks_towards_it(assets, play):
    ...  # blank chart, three looks noted; hunt order for the default circuit
    part = hunt(order, sight, chart)
    assert isinstance(part.instead, Walk) and part.instead.trip.startswith("look ")
    assert sosaria_steps(part.instead.goals[0], waypoint) == min(sosaria_steps(at, waypoint) for at in look_round.frontier(chart, SOSARIA, Transport.FOOT, sight.seen))
def test_on_a_full_chart_the_hunt_waits_as_it_did(play, full): ...  # the isle case of today: instead == Do("space")
def test_a_new_party_in_discovery_passes_no_turn_hunting(assets):
    sm, _ = opening(assets, 0)
    keys = play(sm, Player.new(assets, discovery=True), 100)
    assert "space" not in keys  # today the hunt's first walk has no way, and it passes
def test_set_down_on_land_never_seen_it_has_a_goal_after_one_look(assets, play):
    ...  # the party put on a gate's far site, a blank chart, one look noted: hunt's `instead` and explore both give a Walk
```

`tests/test_player_trips.py`:

```python
def test_a_region_with_no_frontier_the_party_can_walk_to_is_no_way(assets, play, t_blank): ...   # the far corner's region at turn 0: t.toll(sight, "explore", spot) == NO_WAY
def test_the_region_the_party_stands_in_costs_nothing_at_peace(assets, play, t_blank): ...       # == 0
def test_a_region_whose_frontier_is_all_at_sea_is_open_only_by_ship(assets, play, t_blank): ... # "explore" NO_WAY; "explore_sea" with a ship in the Book: not
def test_a_region_seen_from_afar_opens_when_land_leads_there(assets, play, t_blank): ...        # NO_WAY, then the squares between are put: not NO_WAY (the answer that goes stale, spec 8.3)
def test_the_frontiers_are_worked_out_once_for_the_chart_as_it_is(assets, play, t_blank, monkeypatch): ...  # two looks, no change: look_round.frontier called once; one square put: again
```

- [ ] **Step 2: Run them; they fail** (no `look_round`).

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_hands_look_round.py tests/test_hands_field.py tests/test_player_trips.py -n $WORKERS -q
```

- [ ] **Step 3: Build** the interfaces above. `explore` goes into `JOBS`; `orders.CLOSED` then opens `explore` and `explore_sea` by itself.

- [ ] **Step 4: Run the tests; all pass**

```bash
systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=4G -- nice -n 10 env PY_EXODUS_SAVE_DIR=$(mktemp -d) SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -m pytest tests/test_hands_look_round.py tests/test_hands_field.py tests/test_player_trips.py tests/test_player.py tests/test_player_pen.py tests/test_hands_go.py tests/test_hands_route.py tests/test_hands_sea.py tests/test_hands_gates.py tests/test_hands_chart_grows.py tests/test_quest_planner.py -n $WORKERS -q
```

Expected: exit code 0.

- [ ] **Step 5: Commit** (message "Looking round: the job explore, the regions' price, the hunt's walk towards its circuit").

- [ ] **Step 6: The trial,** from a snapshot, twice:

the whole-game command of the Commands section, with its script and arguments replaced by

```bash
scripts/watch_explore.py --seeds 0-9 --headless --workers $WORKERS > $SCRATCH/s7-t3-land.log
scripts/watch_explore.py --seeds 0-9 --ship --headless --workers $WORKERS > $SCRATCH/s7-t3-sea.log
```

Expected, 10 of 10 in each: on foot, every town and dungeon of the land the party began on is in the Book; with the ship, those of the isles too, and the whirlpool was in sight. No `space` was pressed by an `explore` order; every other `space` has a named goal (a gate, the wind, prey on an isle). A seed that falls short is read from its errand lines; what is stupid is fixed here, and what is not (a death in a fight) is reported. The report has the seconds per 1,000 turns: nobody tunes it in this task.

- [ ] **Step 7: The walkthrough, seeds 0 to 7,** and the `diff`. Expected: nothing printed. A full chart has no frontier and no region, so a difference is a bug.

---

### Task 4: Town jobs and `shut_in`

**Worktree:** `ap2-s7-t4`. **Workers:** `$WORKERS`. Beside 5, 8, 9.

**Files:** Create `py_exodus/hands/talk_jobs.py` (`town_jobs.py` is at 283 of its 400, and these do not fit), `tests/test_hands_talk.py`. Modify `hands/jobs.py` (the `JOBS` lines; `_see_lord_british` at `:55-80` and `NOT_BUILT` at `:113-115`), `player/view.py` (`:49-50`), `player/orders.py` (the note at `:18-19`).

**Interfaces, consumed:** the pen's two notes, `memory["no_more"]` and `memory["found"]`; `order.shop` as the way's kind (Task 2).

**Interfaces, produced:**
- `talk_jobs.talk(order, sight, chart) -> Next`, for `untalked` and `locked`: into the town; then to the nearest person in sight who is no guard, no shopkeeper and not yet talked to on this order, and `Do("t", ...)` at them; with none in sight, the walk to the nearest street square not yet in sight on this order; with none left, `no_more` and `Done()`. For `locked` it goes through doors with the keys it packed and a guard is bribed when in the way (`town_jobs.bribe`'s own part, shared, not copied). It attacks nobody. Whom it talked to and what it has seen are in the order's memory (see Open for the user, 1).
- Yew's circle: the four who say the fragment `clues` gives for `circle` stand round one square; when the fourth is heard, `found` gets `["circle", map, x, y, 0]`, the middle of the four.
- `talk_jobs.pub_line` and `oracle_line`: at the counter, one line for the gold of the next price the game asks, while the gold above what the way packed for lasts; `no_more` when the game's answer is a line the order has heard already or it offers none. The prices are the game's (`data/shops.json`), not written again.
- `talk_jobs.pray(order, sight, chart)`: onto `order.spot`, then the game's pray command by a living member; `Done()` when the word's line is in `sight.said` (the pen learns it).
- Asking Lord British: `_see_lord_british` with `order.need == "learn"` talks once with the member the game holds back; `NOT_BUILT` loses its one entry.
- The signal `shut_in` (`player/view.py`): the party is in a town, on a square from which the Chart knows no way out without a key it has not got. The emergency's ways `wait`, `bribe`, `fight` are in the tree; `wait` here has the named goal "the guard to move", and `fight` stays closed (no town fights, user 2026-11-25) unless it is the only way: then NEEDS USER.

- [ ] Failing tests: `test_everyone_but_guards_and_keepers_is_talked_to_once` (Britain: the set talked to equals the people of `sim.world().people` not behind a door, and no square of the log shows a second talk to one), `test_a_guard_is_never_talked_to`, `test_with_nobody_left_the_town_has_no_more`, `test_behind_doors_a_key_is_spent_only_with_no_other_way`, `test_the_circle_is_the_middle_of_the_four`, `test_nine_pub_lines_cost_what_the_game_asks` (450 gold in all, as the survey has it; the test reads the prices from the game), `test_no_line_is_bought_twice`, `test_the_prayer_on_the_circle_gives_the_word`, `test_lord_british_is_asked_once_and_the_mark_is_learned`, `test_shut_in_is_raised_behind_a_door_with_no_key`, `test_nobody_is_attacked_in_a_town`.
- [ ] Build; `tests/test_hands_bribe.py`, `test_hands_shops.py`, `test_hands_lord_british.py`, `test_player.py`, `test_player_wall.py` pass unchanged.
- [ ] Trial (spec 11, row 4), by a script in the scratch directory: each town once from its gate with a level-6 party, 2 keys and 1,000 gold. Everyone the paper game counts as reachable is heard; nine pub lines for 450 gold; the prayer gives the word; no fight in a town.
- [ ] Commit.

### Task 5: Dungeons unknown: the gem, the taster, the touch

**Worktree:** `ap2-s7-t5`. **Workers:** `$WORKERS`. Beside 4, 8, 9 (and 6).

**Files:** Modify `py_exodus/hands/dungeon_jobs.py` (`peer` at `:41-49`, `touch` `:58-73`, `drink` `:75-84`, `explore_dungeon` `:112-123`, `_to_see` `:165-176`), `assets/data/quest_tree.json` (two packs), `quest/tree.py` (one bar), `player/trips.py` (the count), `quest/sim.py` (the same pack on paper). Test: `tests/test_hands_dungeon.py`, `test_quest_tree.py`, `test_player_below.py`.

**Interfaces, produced:**
- A pack's bar `"unmapped"` (with `steps`, `trip` and the `PER_ASK` words in `tree._packed`): the gems a visit wants, one for each level of it whose plan the Levels do not know (`Levels.plan_known`), down to the way's `depth`. The count is asked of the player as the way below is (`View.below`'s kind of callable): `Trips.unmapped(sight, spot, depth) -> int`. `explore_dungeon` and `explore_depths` pack `["gems", "unmapped"]`. No new number.
- On a level whose plan is not known, the visit's first act is `peer` by a member who holds a gem; with no gem left it walks on as today. Never on a level whose plan is known.
- An unknown fountain on the way is tasted by the living member with the most HP, and only if that is over 60 percent of their most (`docs/analysis/hands-what-was-forgotten.md:385`; the figure moves to the tree as `taster_pct` if it is not there in a line already). An unknown rod is touched by one living member whom `world/dungeon.ROD_HURT` would not kill, the one with the most HP. What each is, the Levels learn (`levels.py:127-148`) and the pen writes.
- `explore_dungeon` sets `no_more` when `_to_see` has nothing left within its depth; the Time Lord's words are heard by standing before him (the pen reads the line).

- [ ] Failing tests: `test_a_gem_is_packed_for_each_level_not_mapped` (blank Levels, top 3: 3; one plan known: 2; full: 0), `test_a_member_peers_first_on_a_level_not_mapped`, `test_no_gem_is_peered_on_a_level_whose_plan_is_known`, `test_with_no_gem_the_visit_goes_on`, `test_the_fittest_over_sixty_percent_tastes`, `test_nobody_tastes_under_sixty_percent`, `test_one_member_the_rod_would_not_kill_touches_it`, `test_a_dungeon_with_nothing_left_to_see_has_no_more`.
- [ ] Build; `tests/test_hands_below.py`, `test_hands_levels.py`, `test_player_trips.py`, `test_quest_sim.py` pass.
- [ ] Trial (row 5), with `scripts/watch_dungeon.py` given a switch for blank Levels: Perinian's top, seeds 0-9: the rod of Kings found, touched, in the Book, 10 of 10 home. The Dungeon of Time with a level-9 party that has the Mark of Kings, seeds 0-9: the Time Lord heard, `card_order` in the Book.
- [ ] Commit.

### Task 6: Gates

**Worktree:** `ap2-s7-t6`. **Workers:** `$WORKERS`. After 3, 4 and 9 are merged, or beside 5 and 8 only.

**Files:** Modify `py_exodus/hands/gates.py` (`may_stand` `:60-67`, `carried` `:70-84`, `way` `:87-102`, `_by` `:129-140`, `_hops` `:143-151`, `taken` `:154-158`), `hands/go.py` (`_hop` `:323-325`, the wait at `:173-177`), `hands/jobs.py`, `player/view.py`, `player/trips.py` (`on_isle` `:166-173`, `over` `:175-188`, `known`). Create `tests/test_hands_gate_web.py`. Test: also `tests/test_hands_gates.py`, `test_player_trips.py`, `test_player.py`.

**Interfaces, produced:**
- `gates.web() -> dict[int, tuple[int, ...]]`: for each site's number, the numbers its gates lead to, read from `world/moons` over one round. The party knows this from the start.
- `gates.home(table: Sites, grocers: Set[int]) -> frozenset[int]` and `gates.turns_home(table: Sites, landed: int, homes: Set[int], phase: int) -> int | None`: the turns from a landing on the number `landed` back to a home number, by the moons' rule alone, each gate taken as `carried` takes it (the first or the last of a site's round), the longest over the four turn counts the moons do not show. It needs no square of any site on the way. None: no way (there is none such; the test proves it for all eight).
- `Trips.known(sight)` gives `fed_for_gate` when every living member holds the tree's starving line and the rations `turns_home` eats (`upkeep.rations_eaten`), for the number the gate in sight, or the order's site, leads to. Home is a site on a land where the Book has a grocer; with no grocer known, the site stepped from. Worked out at each asking, written nowhere.
- The signal `gate` (`player/view.py`): an open gate in sight; the moons show, now or while it stays open, a number the Book has no site for; and `gates.way_over` finds a way to its site short enough to be on it then.
- `gates.step_through(order, sight, chart) -> Next`, in `JOBS`: beside the site, then onto it when neither of the two phases the next turn may be in would carry the party to a site it knows (`may_stand` turned round); the wait beside it is `Do("space")` with the gate as its goal. With `order.spot` (the way `explore_gate`), the same at that site, waiting for a moon that shows an unknown number. `Done()` on landing (the hands' `gates.note` writes the landing; the pen crosses the site off).
- `gates.way` may take several gates in a row, and a site whose square is not known may stand in the middle of a way: the route then has a marker for "wait here for the gate to number n", and Go waits on the landing, steps aside and on again. The first site must be known with a walk to it; the last known with a walk from it to the goal.
- `Trips.over` counts such a way's turns, its waits too. `Trips.on_isle` is raised only when the way back needs a ship (spec 6, case 1).

- [ ] Failing tests: `test_from_every_number_every_other_is_reached_by_first_and_last_gates`, `test_the_turns_home_are_the_longest_of_the_four_counts`, `test_the_table_of_ways_home` (prints it; every figure at or above the user's and the designer's: 132 from sites 0 and 3, 140 from the others), `test_a_gate_to_an_unknown_site_in_sight_raises_the_signal`, `test_a_gate_to_a_known_site_does_not`, `test_a_party_not_fed_for_the_way_home_lets_it_pass` (30 food each), `test_a_party_not_fit_lets_it_pass`, `test_it_steps_on_only_when_no_phase_leads_somewhere_known`, `test_a_way_by_two_gates`, `test_a_way_over_a_site_known_only_by_its_number`, `test_on_a_pocket_reached_by_gate_a_rest_needs_no_ship`, `test_the_grocer_at_home_has_a_way_from_any_pocket`.
- [ ] Build; `tests/test_hands_gates.py`, `test_hands_go.py`, `test_player_trips.py` pass unchanged where they test one gate.
- [ ] Trial (row 6), by a script in the scratch directory: from the first turn beside site 0 with its gate open: stepped through and home again, 24 of 24 phases, nobody starved. A party at 30 food lets the gate pass. From sites 0 and 3 alone, all eight sites end in the Book. A hungry party on a pocket goes home to the grocer by the gates. The table of the ways home is in the report.
- [ ] Commit.

### Task 7: Dawn

*Rewritten 2026-12-22 on the user's ruling: "use a powder, or if we have enough MP and an appropriate caster by the time we get to this stage, cast the analogous spell"; and, the same day, a fight is started in Dawn only with the wizard who blocks the way.*

**Worktree:** `ap2-s7-t7`. **Workers:** `$WORKERS`. After 4; it may run beside 6.

**Files:** Create `py_exodus/hands/dawn_jobs.py`, `tests/test_hands_dawn.py`. Modify `hands/talk_jobs.py` (the jester), `hands/jobs.py`, `hands/eyes.py` (each member's powders), `quest/view.py`, `quest/from_game.py`, `quest/tree.py`, `quest/sim.py`, `assets/data/quest_tree.json`.

**Read in the game's code first** (`screens/town.py`: `_start_exodus_combat`, `_move_people`, `_negate_time`; `special_commands.do_bribe`; `constants.Spell.ALTAIR`):
- The wizard who says "<DIG> ON ISLES" stands at (57,57), walled in by the wizards at (57,56) and (56,57). Nobody can talk to him until one of the two is beaten; the beaten one leaves a chest, which can be stood on.
- Any fight in a town sets every guard on the party for the rest of the visit. Dawn has eight, by its one gate in the west, some 80 steps off. One who gets to the party's eight neighbours attacks: a fight with eight guards. He can be bribed (100 gold, one purse) only from the four straight ones.
- A powder (Negate Time, `n`, and whose) stops everyone for 10 turns; 90 gold at a guild. ALTAIR, the Wizard's (60 MP), does so for 20, and can be cast in a town.
- Measured on the real town screen, 26 starts, guard fights counted (`dawnvary.py` in the ledger's folder): walking out 3 fights; bribing whoever is beside 0 or 1; holding a pocket 0 or 1; one powder when a guard is 2 squares off, none in all 26.

**Interfaces, consumed:** `talk_jobs.talk` (Task 4); `town_jobs.pay_off` and `join_gold`; the spot `dawn`, which the pen works out from the jester's line (Task 2); Go.

**Interfaces, produced:**
- The castle's jester: `talk` for `locked` reaches a person who stands on lava behind a door: the door with a key, the lava as Go prices it (`route._WARY`), the talk from the square beside. No rule of its own.
- A measure `time_stops`: the party's powders, and one more if someone living can cast ALTAIR with the MP they have. Never more than one for the spell: the magic may go in the wizard's fight, so a powder is always there. The spell's cost and who may cast it are read from the game's own spell table.
- The need `time_stops` (packed), met by the new way `buy_powders` (as `buy_gems`, `"buys": "powder"`). `dawn_wizard` packs `["time_stops", 2]` and gold for two bribes (from the game's `BRIBE`, not a number written again) in the place of 1,000 gold; its other lines stay.
- `dawn_jobs.dawn_wizard(order, sight, chart) -> Next`, in `JOBS`:
  1. Onto `order.spot`; there `Do("space")` while the moons are not both new, its named goal the double new moon (`world/portal_entry.py`); then the game's enter.
  2. Inside, to a square beside one of the two who block. The gold for the bribes is joined in one purse before the fight, as joining takes a turn. Then the attack on him, the one fight the job starts.
  3. Onto his square, `Do("t", ...)` to the wizard behind him.
  4. Out by the gate. With a guard who hunts the party within 2 squares and time not stopped: ALTAIR if someone can cast it, else a powder. Stopped, the party walks round the guards. With neither left, a guard straight beside the party is bribed.
  5. `Done()` outside with the line heard. A visit entered with the line known, or broken off, only goes out.
- How long time stands still is read from the picture if the window shows it (`ui/party_panel.py`, `time_stopped`); a stop is never spent while one runs. If it can't be read, stop and report: do not count turns.

- [ ] Failing tests: `test_the_jester_is_heard_from_beside_the_lava`, `test_it_waits_on_dawns_square_for_the_double_new_moon_and_for_nothing_else`, `test_it_enters_on_the_double_new_moon`, `test_the_gold_is_in_one_purse_before_the_fight`, `test_only_the_wizard_who_blocks_is_attacked`, `test_the_wizard_behind_is_heard_from_the_beaten_ones_square`, `test_a_guard_two_squares_off_time_is_stopped`, `test_the_spell_goes_before_a_powder`, `test_no_second_stop_while_time_stands_still`, `test_with_no_stop_left_a_guard_straight_beside_is_bribed`, `test_a_spell_counts_for_one_stop_and_a_powder_is_packed`, `test_powders_are_bought_at_a_guild`, `test_the_party_leaves_with_the_line_heard`.
- [ ] Build; `tests/test_hands_talk.py`, `test_hands_bribe.py` pass unchanged.
- [ ] Trial (row 7), by a script in the scratch directory, fights played for real, seeds 0-9, level 12: once with 2 powders, 200 gold and 2 keys, once with 1 powder and a Wizard who can cast ALTAIR. The jester heard, Dawn entered on the double new moon, "on isles" heard, the party out alive; the guard fights, stops and bribes of each. If parties die at the jester, at the wizard or in Dawn, the report says how many and of what; the user decides.
- [ ] Commit.

---

### Task 8: Isles and the whirlpool

**Worktree:** `ap2-s7-t8`. **Workers:** `$WORKERS`. Beside 4, 5, 9 (and 6).

**Files:** Modify `py_exodus/hands/sea_jobs.py` (`dig` `:20-36`, `to_the_whirlpool` `:42-55`), `hands/jobs.py`, `quest/fill.py` (`:129`), `quest/costs.py` (`:117-118`), `scripts/quest_costs.py`, `assets/data/quest_costs.json`. Test: `tests/test_hands_dig.py`, `test_hands_whirlpool.py`, `test_quest_costs.py`, `test_quest_book.py`.

**Interfaces, consumed:** `look_round` (Task 3); the pen's `isle` spots and `found` (Task 2).

**Interfaces, produced:**
- `sea_jobs.dig_isle(order, sight, chart) -> Next`, in `JOBS`: to `order.spot`; one living member digs, the one `dig` would pick first. The game's "EXOTICS!" line: `found` gets the dig site of the piece that member now holds (`dig:weapon` or `dig:armour`), and `no_more`; its "NOT HERE!": `no_more` (`special_commands.py:172-187`; both lines are read from there).
- The Book's `whirlpool` is the loop's first waypoint (`grounds.WHIRLPOOL_LOOP.start`) in both books: `fill.new()` has it, as it has the circuits, and `fill.everything()` in the place of the whirlpool's first square. The cost table's gate for Ambrosia is that square too, so `Costs.travel` still adds the search (`travel.whirlpool`, 170 steps, its one home `assets/data/quest_costs.json`; the spec's "900" is stale).
- `to_the_whirlpool`: where the next waypoint lies on water the Chart does not know, or no way to it is known, the walk's `instead` is `look_round.walk` at sea towards that waypoint. With the whirlpool in sight it sails at it, as today.

- [ ] Failing tests: `test_one_member_digs_on_an_isle`, `test_exotics_makes_it_the_site_of_the_piece_found`, `test_not_here_crosses_the_isle_off`, `test_no_dig_before_the_clue` (the way is closed: the tree's `knows`), `test_the_whirlpools_spot_is_the_loops_first_waypoint`, `test_the_search_is_still_added_to_the_way_to_ambrosia` (170), `test_the_loop_over_water_not_seen_looks_round_towards_the_waypoint`, `test_on_a_full_chart_the_search_is_as_it_was`.
- [ ] Build; `tests/test_hands_sea.py`, `test_quest_planner.py`, `test_quest_sim.py` pass.
- [ ] Trial (row 8), with `scripts/watch_sea.py` given a switch for a blank Chart: with a ship and the three dig clues, both Exotics dug, seeds 0-9, 10 of 10; the whirlpool reached from a Chart that holds what one voyage showed.
- [ ] Commit.
- [ ] The walkthrough, seeds 0 to 7. This task moves the spot the Ambrosia trips are priced to, so turn counts may differ from the base. Expected: the seven that won win; the report sets the turns of each beside the base's.

### Task 9: Ambrosia and the Castle unknown

**Worktree:** `ap2-s7-t9`. **Workers:** `$WORKERS`. Beside 4, 5, 8.

**Files:** Modify `py_exodus/hands/ambrosia_jobs.py` (`_SQUARES`, `_STATS` at `:19-20`), `hands/castle_jobs.py` (`_PANELS` at `:16-17`, `insert_cards` `:25-44`), `hands/order.py` (`enter` `:84-98`), `hands/chart.py` (`ways_out` `:186-190`, `exits` `:192-198`), `hands/jobs.py`, `player/trips.py` (`known`), `scripts/watch_ambrosia.py`, `scripts/watch_castle.py`. Test: `tests/test_hands_ambrosia.py`, `test_hands_shrines.py`, `test_hands_castle.py`, `test_player_ambrosia.py`.

**Interfaces, consumed:** `look_round` (Task 3); the pen's `shrine` and `found` (Task 2).

**Interfaces, produced:**
- `Chart.exits(map_id)` gives only the game's ways out whose square the Chart knows; `ways_out` of Ambrosia is empty until its whirlpool has been seen, and `order.enter` from Ambrosia then looks round (`look_round.walk`) in the place of a walk.
- `ambrosia_jobs.visit`: which shrine is which comes from the Book's spots the order is given and from its own findings, not from the game's table: to a shrine it knows and wants; else the nearest `shrine` tile on the Chart not yet entered on this order; else it looks round. At a shrine not yet known, one member searches and one enters and offers nothing: the Card found, and the welcome's line (`world/shrine.py:26-27`), say which it is, and `found` gets `["shrine:<card>", ...]`. Gold is given only after that, and only where points are wanted, the cure's first (`stat_targets.cure_points`).
- `castle_jobs.explore_castle(order, sight, chart) -> Next`, in `JOBS`: inside the Castle, `look_round.walk` until the plan is known; `Done()` then.
- `Trips.known` gives `castle_plan` when the Chart shows the machine (four squares side by side, each a machine tile or floor where one was, one at least a machine tile) and the hands know a way from the Castle's door to the square under each machine tile that is left.
- `insert_cards`: the panels are the squares under the machine's tiles on the Chart, from the west; the Cards go in by the Time Lord's order as the Book heard it (the `card_order` line in `Book.heard`), the first at the westmost. The game's `CARD_PANELS` is read no more.
- `watch_ambrosia.py` and `watch_castle.py` get `--blank`: a blank Chart and a discovery Book with the clues given.

- [ ] Failing tests: `test_no_way_out_of_ambrosia_is_known_until_it_is_seen`, `test_leaving_looks_round_until_the_whirlpool_is_seen`, `test_a_shrine_not_known_is_searched_and_entered_with_nothing`, `test_no_gold_before_it_is_known_which_shrine_it_is`, `test_the_card_and_the_welcome_name_the_shrine`, `test_the_visit_looks_round_with_no_shrine_in_the_chart`, `test_the_castles_plan_is_known_when_the_machine_and_a_way_are`, `test_the_plan_stays_known_as_the_machine_turns_to_floor`, `test_the_first_card_goes_into_the_westmost_panel`, `test_the_order_is_the_one_heard`.
- [ ] Build; with a full Chart and Book `tests/test_hands_ambrosia.py`, `test_hands_shrines.py`, `test_hands_castle.py` pass unchanged.
- [ ] Trial (row 9): `watch_ambrosia.py --job stats --blank --ship`, seeds 0-4: four shrines found, named and left, 5 of 5. `watch_castle.py --blank`, seeds 0-9, bought stats: 10 of 10 won.
- [ ] Commit.

### Task 10: The whole game

**Worktree:** `ap2-s7-t10`. **Workers:** `$WORKERS`. Last.

**Files:** Modify `py_exodus/quest/fill.py`, `quest/sim.py` (neither reads `py_exodus.autoplay` any more: the shops by `shops.KINDS` and the town maps, the party by the game's own), `tests/test_quest_wall.py` (`fill` and `sim` join the walled), `README.md`, `docs/tinkering.md`, the stage 6 design's line 315 (the hands' figure), `scripts/watch_ap2.py` (the Book printed by page). Create `tests/test_quest_closes.py`.

- [ ] `test_knowledge_closes_on_the_tree` (survey 10.10): from `fill.new()`, taking every open way to learn in turn on paper, every fact of `clues.FACTS` and every kind of spot a quest way asks for is reached; none is asked for that nothing can teach.
- [ ] `test_the_hands_read_no_table_discovery_may_not`: no file of the hands imports `CARD_SQUARES`, `CARD_PANELS`, `PRAY_SQUARE` or `DIGS`.
- [ ] `Chart.ways_in` and `Chart.leads_to` (`chart.py:176-184`) still read Sosaria's portals. Checked in the whole game's trace: each is asked only of a place whose gate the party has seen, and a spot inside a place is in the Book only after the party entered it. If not, it is mended here.
- [ ] `watch_ap2.py --discovery --win` at the end prints the Book by page: every fact with its line, place and turn; every town, dungeon and gate site with its turn.
- [ ] Seed 0, `--discovery --win`, from a snapshot. Read by the spec's section 12: its six points go in the report; each item of the stupid list is looked for in the trace by name, and what is found is mended at once and the game run again. A win is not asked.
- [ ] Then seeds 0-15, `--discovery --win`, 8 workers, read for the stupid list only.
- [ ] The walkthrough, seeds 0-7, against the base (Task 8's figures where they differ). The full suite with `-n 8`, exit code 0.
- [ ] The whole-stage review by a fresh reviewer: every gate, count and flag in the diff listed; the hands' lines and what can be given back; then the new figure in its one place.
- [ ] README: discovery starts with nothing but what is in sight and learns the moongates by seeing them; the branch's "where it stands". Commit.

---

## Open for the user

Each is built as picked, behind one function, unless you say otherwise.

1. **Whom the party has talked to, from one visit to the next** (Task 4). A town is as new at every visit, people walk about, and the picture names a person only by tile and square. (a) The talk job remembers in its order whom it talked to and which streets it has seen; a visit broken off by an emergency that takes the party out of town starts that town again. (b) The picture gives each person a number (their place in the town's list, the same at every visit), and the Book keeps who was heard, so nobody is ever talked to twice. *My pick: (a)* for now, with (b) if the first whole games show a town talked through twice. (b) puts a page in the Book that the spec does not have.
2. **Which castle is which** (Task 2). Lord British's castle and the Castle of Death are drawn with the same tile, so the pen cannot tell a town from the last castle by looking. (a) The first castle written is Lord British's (the game begins beside it, as the paper game already takes for granted); any other is the Castle of Death. (b) A castle is of no kind until the party has entered it. *My pick: (a).*
3. **A region "seen whole"** (Tasks 2 and 3). Squares inside a mountain range are never in sight, so many regions can never be seen whole in the plain sense. (a) A region is crossed off only when every square is known; one with nothing left that can be walked or sailed to is closed by its price ("no way") and its exploring fails "no way", so it is not tried again until the Chart changes there. (b) A region is crossed off when it has no frontier square left on any land or water the party has reached. *My pick: (a)*: it needs no rule about what "reached" means, and nothing is ever crossed off too early.
