# Autoplay 2.0, Stage 1 (On Paper) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The quest tree as a data file, a planner that chooses errands from it, and a small simulation that proves the planner reaches the end in both modes without looping or stalling. It presses no keys.

**Architecture:** A new package, `py_exodus/quest/`. The planner sees two things: a `View` (plain numbers about the party) and a `Book` (what the party knows). Needs, ways, gates, emergencies and costs are data in two JSON files; the planner has one general rule and no knowledge of any one place. The simulation carries errands out on paper, with a seeded random stream.

**Tech Stack:** Python, the standard library, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-16-autoplay-2-design.md`

## Global Constraints

- Work on the branch `autoplay-2`, made from `master`. Nothing of it goes to `master` or `rc1`.
- No attribution lines in commits. Push only after the full suite exits 0.
- **No if/then in the planner for one place, seed, monster or node.** A lesson is a need, way, gate, cost or emergency in the data.
- `view.py`, `book.py`, `tree.py`, `costs.py` and `planner.py` import nothing from `py_exodus.world`, `py_exodus.screens` or `py_exodus.autoplay`.
- `controller.py`, the goal ladder in `planner.py` (the old one) and `discovery.gate` stay closed while this is written.
- Cost is in steps. Cost chooses between ways to one need, never between needs.
- The same seed gives the same simulated game.
- The old autoplay is not touched.
- Planner target for the whole project: under 1,500 lines. Stage 1's `planner.py` should be under 400.

## Review Focus

1. **A game loaded halfway through an errand** goes on with that errand, not a fresh choice. (Task 5)
2. **Buying one item from the shopping list** never makes the party short again and sends it back for gold. (Task 5)
3. **A member dies overseas with no gold:** the party can still go home to a healer it knows. (Task 5)
4. **Discovery with an empty notebook on turn one** has something to do at once. (Task 7)
5. **A party with no healing caster at all** still has a way to heal and is never told to cast. (Task 6)

---

### Task 1: The party as the planner sees it

**Files:**
- Create: `py_exodus/quest/__init__.py`, `py_exodus/quest/view.py`, `py_exodus/quest/from_game.py`
- Modify: `pyproject.toml` (add `"py_exodus.quest"` to `packages`)
- Test: `tests/test_quest_view.py`

**Interfaces:**
- Produces:
  - `Spot(NamedTuple)`: `map_id: int, x: int, y: int, z: int = 0`
  - `Member` (frozen dataclass): `level, hp, max_hp, mp, max_mp, food: int`; `alive, poisoned, ready_to_rise, geared, can_heal, can_cure, can_raise: bool`; `marks: frozenset[str]` (of `kings fire force snake`); `exotics: bool`; `stats_short: int` (shrine points still wanted)
  - `View` (frozen dataclass): `members: tuple[Member, ...]`; `gold, torches, keys, gems: int`; `cards: frozenset[str]` (of `love sol moons death`); `ship: bool`; `at: Spot`; `signals: frozenset[str]` (of `under_fire pinned shut_in dark`); `done: frozenset[str]`
  - `Test` (frozen dataclass): `measure: str, at_least: int = 1, who: str = "party"`
  - `measure(view: View, test: Test) -> bool`
  - `shortfall(view: View, test: Test) -> int` (units still missing, summed over members for `everyone` and `living`)
  - `from_game.view_of(party, at: Spot, signals=frozenset()) -> View`
- `who` is one of `everyone`, `living`, `all_but_one`, `all_but_two`, `any`, `party`. Per-member measures: `level max_hp hp_pct mp food alive cured mark:<name> exotics geared stats rise_seen heal_mp cure_mp raise_mp healers_mp mp_pct`. Party measures: `gold torches keys gems ship card:<name> done:<id>`. An unknown measure raises `KeyError`.
  - `heal_mp`, `cure_mp`, `raise_mp`: the member's MP if alive and able to cast that spell, else 0. `healers_mp`: met by a member who cannot heal, and by one who can when `mp >= min(at_least, max_mp)`, so a party with no healer, or one with a small pool, is never shut out. `mp_pct` and `hp_pct` are 100 when the maximum is 0. `stats` is 1 when `stats_short == 0`. `rise_seen` is 1 when `ready_to_rise`.

- [ ] **Step 1: Write the failing tests**

```python
def test_who_a_test_is_about():
    v = view(levels=(5, 5, 2, 5))
    assert measure(v, Test("level", 5, "all_but_one"))
    assert not measure(v, Test("level", 5, "everyone"))
    v = view(levels=(5, 5, 5, 5), dead=(2,), food=(150, 150, 0, 150))
    assert measure(v, Test("food", 150, "living"))
    assert not measure(v, Test("food", 150, "everyone"))
    assert not measure(v, Test("alive", 1, "everyone"))

def test_shortfall_adds_up_over_members():
    v = view(food=(150, 100, 140, 200), keys=3)
    assert shortfall(v, Test("food", 150, "living")) == 60
    assert shortfall(v, Test("keys", 8)) == 5

def test_an_unknown_measure_is_an_error():
    with pytest.raises(KeyError):
        measure(view(), Test("luck", 1))
```

  `view(...)` is a helper in `tests/quest_helpers.py`: four living, unpoisoned members, level 1, full HP of 150, MP 0, food 150, no marks, 0 gold, at `Spot(0, 42, 20)`, each changed by keyword.
  Add `test_view_of_a_real_party`: the canonical party from `batch.PARTY_SETUP`, with one member poisoned and gold split between two purses; check `gold` is the sum, `poisoned`, `marks` and `cards` by name.

  Add `test_a_party_without_a_healer_is_not_shut_out`: with nobody able to heal, `healers_mp` 20 (living) is met and `heal_mp` 10 (any) is not.

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_view.py`. Expected: FAIL, no module `py_exodus.quest`.
- [ ] **Step 3: Implement** `view.py` (one table, measure name to function) and `from_game.py`, the only file here that reads a real `Party`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `Quest: the party as the planner sees it`

---

### Task 2: The notebook

**Files:**
- Create: `py_exodus/quest/book.py`, `py_exodus/quest/fill.py`
- Test: `tests/test_quest_book.py`

**Interfaces:**
- Consumes: `Spot`
- Produces:
  - `Book`: `facts: set[str]`; `knows(*facts: str) -> bool`; `learn(fact: str) -> bool` (True when new); `spots(kind: str) -> tuple[Spot, ...]`; `add(kind: str, spot: Spot) -> bool`; `cross_off(kind: str, spot: Spot) -> None` (it never comes back); `changes: int` (goes up with every new fact, spot or crossing-off); `to_dict() -> dict`; `Book.from_dict(d) -> Book`
  - `fill.everything() -> Book`: the walkthrough's notebook, read from the game's maps and shop data
- Fact names are those of `discovery.FACT_NOTES`. Spot kinds: `town dungeon grocer healer guild weapons armour pub oracle lord_british fountain:heal fountain:cure fountain:poison fountain:acid rod:kings rod:fire rod:force rod:snake shrine:love shrine:sol shrine:moons shrine:death dig whirlpool serpent castle time_lord dawn untalked`. `untalked` is a town the party knows and has not talked its way through.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_poison_fountain_stays_crossed_off():
    b, s = Book(), Spot(15, 3, 4, 2)
    b.add("fountain:heal", s)
    n = b.changes
    b.cross_off("fountain:heal", s)
    assert b.spots("fountain:heal") == () and b.changes == n + 1
    assert b.add("fountain:heal", s) is False and b.spots("fountain:heal") == ()

def test_the_walkthrough_knows_everything():
    b = fill.everything()
    assert b.knows(*discovery.FACT_NOTES)
    assert {s.map_id for s in b.spots("healer")} == set(services.HEALERS)
    assert {s.map_id for s in b.spots("grocer")} == set(services.GROCERS)
    assert {s.map_id for s in b.spots("rod:snake")} == {19}
    assert 17 in {s.map_id for s in b.spots("rod:fire")}
    assert b.spots("untalked") == ()

def test_a_book_survives_a_save():
    b = fill.everything()
    assert Book.from_dict(json.loads(json.dumps(b.to_dict()))).to_dict() == b.to_dict()
```

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_book.py`. Expected: FAIL.
- [ ] **Step 3: Implement.** `fill.py` may read maps, `services` and `discovery.FACT_NOTES`; `book.py` may not. Rods and fountains come from scanning dungeons 14 to 20 for their `DungeonTile`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Quest: the notebook, empty or full`

---

### Task 3: The tree file

**Files:**
- Create: `assets/data/quest_tree.json`, `py_exodus/quest/tree.py`
- Test: `tests/test_quest_tree.py`

**Interfaces:**
- Consumes: `Test`
- Produces:
  - `Ask` (frozen): `need: str, at_least: int | None = None, who: str | None = None` (overrides the need's own test)
  - `Need`: `id, label, sort: str` (`earned packed learned`), `test: Test | None` (None only for `learn`, which is unmet whenever it is asked for), `ways: tuple[str, ...]`
  - `Way`: `id, label, does: str, spot: str | None, knows: tuple[str, ...], needs: tuple[Ask, ...]` (earned gates, in order), `pack: tuple[Ask, ...], yields: tuple[str, ...]` (need ids), `near: int | None` (steps; farther than this, the way is closed), `cost: str` (key in the cost table)
  - `Emergency`: `id, label, signal: str | None, off: Test | None` (set off when this fails), `fill: Test | None, need: str | None, ways: tuple[str, ...]`
  - `Tree`: `needs: dict[str, Need], ways: dict[str, Way], emergencies: tuple[Emergency, ...]` (highest first), `root: str`
  - `load(path: Path | None = None) -> Tree`; raises `ValueError` naming the node for an unknown id, measure or spot kind, and for a packed need that does not come down to a free way. (A way is free when it has no needs and no pack. A packed need is sound when it has a free way, or a way that asks only for gold and gold has a free way.)

**What goes in the file**

The order of the quest is the order of the `needs` of `enter_castle`, the one way to the root, taken from the order in use today:

`geared` → `level 5 (all_but_one)` → `mark:kings` → `exotics` → `cards` → `mark:fire, mark:force, mark:snake` → `stats` → `level 25 (everyone)` → `at_castle`

`cards` stands for four needs, `card:love card:sol card:moons card:death`, each met by `ambrosia_cards`. `level` is met by `see_lord_british` (at a `lord_british` spot), which needs `experience` (`rise_seen`, any), which is met by `raid` and `hunt`.

| Way | Knows | Needs | Pack |
|---|---|---|---|
| `hunt` | | | |
| `raid` | | level 5 (all but one) | alive, torches 10, food 100, hp 70% |
| `touch_kings` | `mark_kings` | geared, level 5 (all but one) | alive, torches 10, food 100 |
| `touch_fire`, `touch_force`, `touch_snake` | `marks_dungeons` | `mark:kings`, level 9 (living) | alive, torches 30, food 100, hp 100%, healers_mp 20 (living) |
| `dig` | `exotics`, `dig`, `dig_isles` | `mark:kings`, ship | alive, food 100 |
| `ambrosia_cards`, `ambrosia_stats` | `ambrosia`, `whirlpool`, `shrines`, `search` | `mark:kings`, max_hp 450 (living), ship | alive, food 150, gold 4,500, keys 8 |
| `dawn_wizard` | `dawn` | level 12 (second best) | alive, gold 1,000 |
| `set_out` (meets `at_castle`) | `snake`, `invoke`, `evocare` | all Marks, Cards and Exotics, `stats`, level 25, ship | alive, food 200 |
| `enter_castle` (meets `win`) | `insert`, `card_order` | the whole order above, `at_castle` last | hp 100%, mp_pct 100 |

  (`keys 8` is seven for the shrines and one for the way out. `max_hp 450` is what today's sea-fight rule works out to for a party under 1,000 HP. "Second best" is `who: "all_but_two"`. `at_castle` is `done:at_castle`, lost again if the party leaves. Full HP and MP are asked at the castle's door, as the user set it, and resting there is how they are met.)

- Ways to learn, for any fact or spot not known: `talk` (an `untalked` town, level 3), `pub_line` (gold 150 kept), `oracle_line` (gold 800 kept), `ask_lord_british` (ready to rise), `explore` (level 3), `search_dungeon` (level 3, alive, torches 4, food 100), `dawn_wizard`.
- Ways to heal: `fountain` (`near` 60, free), `cast_heal` (heal_mp 10), `rest`, `pay_heal` (200). To cure: `cure_fountain` (`near` 60), `cast_cure` (cure_mp, at the spell's real cost), `pay_cure` (100). To raise: `cast_raise` (raise_mp, at the spell's real cost), `pay_raise` (500). Food: `grocer`. Gold: `raid`, `hunt`, `sell`. Ship: `capture`.
- A way that is paid for lists the money in `pack`, as gold.
  - A fixed price is `Ask("gold", N)`. A way that buys a countable good (food, torches, keys, gems) lists `Ask("gold")` with no number: the planner works it out as the price of what is short.
  - Ways to buy: `buy_gear` (for `geared`, at a `weapons` spot), `buy_torches` and `buy_keys` (at a `guild`), `grocer`.
  - `capture` needs level 5 (all but one) and packs everyone alive.
- After review (2026-12-16):
  - `ship` means the party has a ship it can go back to, aboard or moored. `view_of` takes `moored: bool = False`; `View.ship` is true when aboard or moored.
  - `rest` packs `cured` (living) and food 25 (living): resting while poisoned or starving loses more HP than it gives.
  - A packed need is sound when it has a way with no `needs` whose every packed need is itself sound, going round no circle. This replaces the rule about gold alone.
  - `can_heal`, `can_cure`, `can_raise` are measures of the members' own flags (living), not of MP.
  - `dawn_wizard` needs `mark:kings`, then level 12. `ask_lord_british` is gated on level 5 (any) and yields only `learn`.
- Emergencies, in the spec's order: `under_fire`, `dying` (off hp 25%, fill 70%), `poisoned`, `starving` (off food 25, fill 100), `no_light`, `death`, `pinned`, `shut_in`. Their own ways: `move_on` (hp 50%), `step_out`, `engage` (hp 70%) under fire; `leave` with no light; `walk_through`, `engage` when pinned; `wait`, `bribe` (gold), `fight` (hp 50%) when shut in. In stage 1 `poisoned` is set off by any poison.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_tree_loads_and_reaches_the_end():
    t = tree.load()
    assert t.root == "win" and "hunt" in t.ways
    assert t.ways["hunt"].needs == () and t.ways["hunt"].pack == ()

def test_every_dungeon_and_sea_errand_wants_everyone_alive():
    t = tree.load()
    for w in ("raid", "touch_kings", "touch_fire", "dig", "ambrosia_stats", "search_dungeon", "set_out"):
        assert Ask("alive", 1, "everyone") in t.ways[w].pack, w
    for w in ("hunt", "pay_raise", "cast_raise", "grocer"):
        assert "alive" not in [a.need for a in t.ways[w].pack], w

def test_emergencies_stop_well_above_where_they_start():
    for e in tree.load().emergencies:
        if e.off and e.fill:
            assert e.fill.at_least > e.off.at_least, e.id

def test_a_typing_slip_names_the_node(tmp_path): ...   # unknown need in "raid": ValueError matching "raid"
```

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_tree.py`. Expected: FAIL.
- [ ] **Step 3: Implement** the loader and write the file. Labels are what the player reads: "the Mark of Fire", "to heal", "Raiding Dardin's Pit".
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Quest: the tree file`

---

### Task 4: The cost table

**Files:**
- Create: `scripts/quest_costs.py`, `assets/data/quest_costs.json`, `py_exodus/quest/costs.py`
- Test: `tests/test_quest_costs.py`

**Interfaces:**
- Consumes: `View`, `Spot`
- Produces:
  - `Costs`: `do(key: str, level: int) -> int` (steps); `gold_steps(gold: int, level: int) -> int`; `price(item: str) -> int`; `travel(a: Spot, b: Spot) -> int`; `gate(spot: Spot) -> tuple[int, int]` (where its map opens on Sosaria; a spot on Sosaria is its own); `outcome(key: str, level: int) -> dict[str, int]` (median change in gold, food, hp per outing, for the simulation); `load(path=None) -> Costs`
- `level` is the second-lowest living member's. Bands: 1-4, 5-9, 10-17, 18-25.
- `travel` in stage 1 is the wrapped distance between the two places' Sosaria gates, plus 100 when either is reached only by sea or moongate, plus 20 a dungeon level. It reads only the two spots and a table in the cost file that gives each map's gate and whether it needs a ship or moongate.
- `outcome` also gives, for the simulation: `exp` (points a member gains per outing, from the levels gained in the recordings at 100 a level), `poisoned` and `died` (outings in 100 in which someone was newly poisoned, or died).
- Every way in the tree has a `cost` key, and every one of those keys has a row: hunt, raid, mark, dig, ambrosia, capture, set_out, castle, town, talk, explore, search_dungeon, dawn, fountain, cast, rest, step, fight, leave, wait. `sell` gets its own key, priced dear (more than a hunt), because the View cannot see whether there is spare gear; its way in the tree file is changed to use it.
- Prices of keys, gems, torches and food come from the shopkeepers' own lists (`AssetManager.get_vendors_for_map`), read by `quest_costs.py` and written into the file; `shops.json` holds arms and armour only. The healer's are 100 to cure, 200 to heal, 500 to raise, 900 from ashes.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_raid_is_not_free():
    c = costs.load()
    assert 300 < c.do("raid", 7) < 800          # 470 steps in 30 recorded games
    assert 700 < c.outcome("raid", 7)["gold"] < 1500   # 1,060 gold

def test_gold_is_dearer_to_the_weak():
    c = costs.load()
    assert c.gold_steps(500, 2) > c.gold_steps(500, 7) > 0

def test_travel_wraps_round_the_world():
    c = costs.load()
    assert c.travel(Spot(0, 1, 10), Spot(0, 63, 10)) == 2
```

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_costs.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `costs.py`, then `quest_costs.py TRACE_DIR`, which reads `trace_*.jsonl.gz` and prints the JSON: medians per band for a raid, a Mark trip, a hunt outing, a town errand and an Ambrosia trip. Write the file from the 2026-12-15 walkthrough set. Where the recordings say nothing (searches), put a plain estimate and `"guess": true`. Commit the table, never the traces.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `Quest: what errands cost, from the recorded games`

---

### Task 5: The planner

**Files:**
- Create: `py_exodus/quest/planner.py`
- Test: `tests/test_quest_planner.py`, `tests/test_quest_wall.py`

**Interfaces:**
- Consumes: everything above
- Produces:
  - `Errand` (dataclass): `way: str, need: str, spot: Spot | None, budget: int, spent: int = 0, set_aside: int = 0, emergency: str | None = None, out: bool = False` (True once it has passed its door)
  - `Planner(tree, costs)`: `errands: list[Errand]` (the last is being done; the ones below wait); `now(view, book) -> Errand` (never None until the quest is won); `over(result: str, view, book, steps: int) -> None` with `result` one of `done failed`; `why() -> str`; `to_dict() -> dict`; `from_dict(d) -> None`

**The rule** (the one algorithm the tests do not settle):

```text
now(view, book):
  for e in emergencies, highest first, above the rank of the one being served:
      if e is set off and one of its ways is open: serve e; push chain(that way); return errands[-1]
  while an emergency is being served and errands above the interrupted one are gone:
      fill met -> stop serving it; otherwise push chain(its cheapest open way) again
  if errands: e = errands[-1]
      e.out -> return e                       (never weighed again, even after an interruption)
      its needs or pack still short -> push chain below it: the next item short; return errands[-1]
      else e.out = True; return e
  for need in the quest's order, then the root:
      if unmet: w = choose(need, path=()); if w: push chain(w); return errands[-1]
  push hunt; return it

choose(need, path): the cheapest open way of need, or None
open(way, path): not in path, not resting, its spot known and near enough,
  every unmet "needs" and every short "pack" has an open way (path + way)
  an unknown fact or spot counts as the need "learn", whose ways are the ways to learn
cost(way) = travel + do + gold_steps(gold it spends) + cost of each unmet need's cheapest way
chain(way): push way; first unmet need of way, in order -> choose it, go down;
  else its shopping; else way.out = True
shopping(way): total = gold packed + price of every item short
  view.gold < total  -> the need "gold", at_least total, with set_aside = total
  otherwise          -> the first item short, by its cheapest way
```

- A waiting errand's `set_aside` lowers the gold any other errand may count on. Emergencies may spend it.
- `over("failed")` rests the way at that spot until `book.changes`, the party's level or its gold (up by 500) has moved, or 2,000 steps have passed. `now` fails an errand itself when `spent > budget`; `budget` is four times the estimate, at least 200.
- `spent` and the clock both come from the `steps` passed to `over`, plus a `tick(steps: int)` for long errands.
- A way that can be done at the place where a waiting errand stands (the same Sosaria gate as a known spot of the way's kind, by `Costs.gate`) is done there, at the waiting errand's own spot; otherwise at the nearest known spot of its kind. `hunt` has the spot kind `town`, so a party short of the healer's 500 gold hunts beside that healer, and the planner needs no rule about death. With no town known, `hunt` is done where the party stands.
- An emergency's own ways (`move_on`, `engage`, `bribe` and the like) are open only when their pack is met already. Nobody goes shopping or resting under fire.
- A way to learn that taught nothing new is reported `failed`, so it rests. Remember results within one choice: walking every path by hand took up to 120,000 visits in discovery.
- After the build (2026-12-16): a way's steps count once for every outing its need takes (`Need.counted`, the outcome column, and `Need.piece`), so raids win for large sums and hunts for small ones. An errand that earns gold for a waiting one may spend that one's gold on its own pack. `Errand.amount` is how much to buy, made up at the counter. `planner.py` may reach 450 lines.
- A waiting errand whose way has closed fails, and the one below it chooses again.
- The emergency being served is part of `to_dict`.
- `why()`: the labels from the errand up to the quest need: `"Walking to the fountain, to heal, for the Mark of Fire"`.

- [ ] **Step 1: Write the failing tests**, each one situation from the spec. Every `...` below is a test to be written in full, asserting what its name and comment say:

```python
def test_a_new_party_buys_gear_then_hunts(): ...            # ways in order: buy gear, then "hunt", with "level" below it on the stack
def test_the_tree_picks_the_need_not_the_cost(): ...        # level 1, ship at hand: never "dig"
def test_a_near_fountain_beats_the_healer(): ...            # known, 10 steps: "fountain"; unknown: "pay_heal" or "rest"
def test_no_gold_for_the_dead_means_a_hunt_by_the_healer(): # one dead, 120 gold
    e = p.now(v, full)
    assert e.way == "hunt" and e.spot.map_id in services.HEALERS
    assert p.errands[-2].set_aside == 500
def test_a_death_closes_dungeon_and_sea(): ...              # over 50 errands with one dead and gold kept at 0: no raid, dig, touch or ambrosia
def test_a_death_overseas_can_come_home(): ...              # at Fawn, 500 gold, only Yew's healer known: "pay_raise" at map 4
def test_one_total_at_the_door():                           # Ambrosia: 0 keys, 6,000 gold
    ...                                                     # buys keys; after the purchase the next errand is not "raid"
def test_a_failed_way_rests_until_something_changes(): ...
def test_an_errand_over_its_budget_fails(): ...
def test_emergencies_do_not_take_turns(): ...               # poisoned and starving: serves poison until cured, then food
def test_a_dry_party_at_level_six_goes_to_the_fountain_then_back(): ...
def test_a_loaded_game_goes_on_with_its_errand(): ...       # to_dict/from_dict in Ambrosia, 2,000 gold left: same errand
def test_nothing_known_means_finding_out(): ...             # empty book, level 3: a way to learn
def test_why_reads_as_a_sentence():
    assert p.why() == "Walking to the fountain, to heal, for the Mark of Fire"
```

  `test_quest_wall.py`: parse the imports of the five walled files with `ast`; fail on `py_exodus.world`, `.screens` or `.autoplay`. Also fail if `planner.py` contains any need, way or emergency id from the tree file as a string, other than `hunt`, `gold`, `learn` and the root.

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_planner.py tests/test_quest_wall.py`. Expected: FAIL.
- [ ] **Step 3: Implement** by the rule above.
- [ ] **Step 4: Run.** Expected: PASS. `wc -l py_exodus/quest/planner.py` under 400.
- [ ] **Step 5: Commit** `Quest: the planner`

---

### Task 5b: The Cards come with the stats (user, 2026-12-16)

**Files:**
- Modify: `assets/data/quest_tree.json`, `tests/quest_helpers.py`, and the tests that hold the old order (`tests/test_quest_tree.py`, `tests/test_quest_planner.py`)

This table is newer than Task 3's and wins.

- The root's order: `geared`, `level 5 (all_but_one)`, `mark:kings`, `exotics`, `mark:fire, mark:force, mark:snake`, `stats`, `level 25 (everyone)`, `card:love, card:sol, card:moons, card:death`, `at_castle`. The needs of `set_out` and `enter_castle` stay the same set, in the new order.
- `ambrosia_cards`: no `gold` in its pack; it yields the four Cards and not `stats`. `ambrosia_stats` keeps its pack and yields `stats` and the four Cards. Each Card's ways stay `["ambrosia_cards"]`.
- In a game on paper (the `play` helper, and Task 7's simulator) a stats trip brings the Cards of the shrines it visited, not all four; a Cards trip brings those still missing.

- [ ] **Step 1: Write the tests.** With everything before the stats done and no Card, the first Ambrosia errand is `ambrosia_stats`. With the stats bought, level 25 and two Cards, the next is `ambrosia_cards`, and 0 gold does not close it when the keys and food are there. With all four Cards from stats trips, no `ambrosia_cards` in a whole game.
- [ ] **Step 2: Run them, change the data, run** all `tests/test_quest_*.py`. Planner tests that used `ambrosia_cards` as their 4,500-gold errand use `ambrosia_stats`; what each one proves stays.
- [ ] **Step 3: Commit** `Quest: the Cards come with the stats`

---

### Task 6: The old stuck positions

**Files:**
- Test: `tests/test_quest_stuck.py`
- Modify: the two data files, as the tests demand

**Interfaces:** Consumes `Planner`, `tests/quest_helpers.py`.

- [ ] **Step 1: Write the tests.** Each sets up a position where a recorded game was lost, runs 200 errands with the position answering as it did then, and asserts the party leaves it:

| Test | The position | Must |
|---|---|---|
| `test_pinned_by_a_squid` | signal `pinned`, no route | walk through or engage within 2 errands |
| `test_the_dungeon_door` | raids end at the door, 0 gold | raid that dungeon at most once in 2,000 steps |
| `test_no_frigate_comes` | `capture` always fails, food falling | do something else; buy food before starving |
| `test_healer_and_dig_site` | one poisoned survivor, 438 gold, at the dig site | go to the healer, with no other errand between |
| `test_dawn_without_gold` | Dawn known, 0 gold | never `dawn_wizard` |
| `test_keys_do_not_undo_the_trip` | 6,000 gold, 0 keys | reach `ambrosia_stats` without a raid |
| `test_no_light` | dark, no torches, no light spell | leave; next dungeon errand packs torches |
| `test_nobody_can_heal` | no caster, hurt, 300 gold | `pay_heal`, `rest` or a fountain; never `cast_heal` |

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_stuck.py`. Note which fail.
- [ ] **Step 3: Fix each failure in the data files.** If one can only be fixed in `planner.py`, change the general rule for every node, or stop and tell the user what the model lacks.
- [ ] **Step 4: Run** all `tests/test_quest_*.py`. Expected: PASS.
- [ ] **Step 5: Commit** `Quest: the old stuck positions, and a way out of each`

---

### Task 7: The game on paper

**Files:**
- Create: `py_exodus/quest/sim.py`, `scripts/quest_paper.py`
- Test: `tests/test_quest_sim.py`

**Interfaces:**
- Consumes: `Planner`, `Costs`, `fill.everything()`
- Produces: `sim.play(seed: int, discovery: bool, max_errands: int = 3000) -> Log`; `Log`: `won: bool, wiped: bool, steps: int, lines: list[Line]`; `Line`: `steps, way, need, why, level, gold, alive, result`
- A discovery game starts with a notebook holding only what can be seen from the starting square, Lord British's castle and the town beside it (`town`, `untalked`, `lord_british`).
- The simulation holds the truth (a full `Book`, and which town tells which fact, from where each clue line is spoken in the game's data) and gives the planner only what has been learned. An outing changes the party by `Costs.outcome`, scaled by a seeded random factor from 0.5 to 1.5. Hurt, poison and deaths come at rates per band, kept in the cost file. It is crude on purpose: it tests choices, not fights.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("discovery", (False, True))
def test_the_planner_always_finishes_or_dies_trying(discovery):
    for seed in range(50):
        log = sim.play(seed, discovery)
        assert log.won or log.wiped, (seed, log.lines[-3:])
        assert all(line.why for line in log.lines)

def test_no_errand_is_repeated_for_nothing():
    """Never the same way at the same place failing three times running."""

def test_discovery_has_something_to_do_at_once():
    assert sim.play(0, True).lines[0].why

def test_the_same_seed_plays_the_same_game():
    assert sim.play(7, True).lines == sim.play(7, True).lines

def test_the_planner_never_names_what_it_has_not_learned():
    """Discovery: every errand's spot was in the planner's own book."""
```

- [ ] **Step 2: Run** `uv run pytest -q tests/test_quest_sim.py`. Expected: FAIL.
- [ ] **Step 3: Implement** `sim.py`, and `quest_paper.py --seed N [--discovery]`, which prints a game one errand a line: steps, level, gold, and the `why` sentence. With `--seeds 0-199` it prints totals: won, wiped, median steps, errands per game, and the ten commonest errands with their share of the steps.
- [ ] **Step 4: Run** the tests, then `quest_paper.py --seeds 0-199` in both modes. Expected: tests PASS; no game ends without a win or a wipe.
- [ ] **Step 5: Run the full suite.** Expected: exit code 0.
- [ ] **Step 6: Commit** `Quest: a whole game on paper`, and push the branch.

---

### Task 8: Show the user

**Files:**
- Create: `docs/analysis/autoplay-2-stage-1.md`

- [ ] **Step 1: Write it up**, one page: a walkthrough game and a discovery game as a list of errands in plain words; the totals over 200 seeds in each mode; which gates and costs were changed from the spec's, and why; anything the model could not express; the line counts.
- [ ] **Step 2: Commit, push the branch, and ask the user** whether to go on to stage 2. Say plainly that a win on paper is not a win in the game.
