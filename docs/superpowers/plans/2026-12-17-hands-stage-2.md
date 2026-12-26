# The Hands, Stage 2: A Day in Town

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the real game, a battered party goes shopping: the healer, the smiths, the guild and the grocer, with gold passed over, food evened out, locked doors opened and a guard bribed, every key chosen by the hands.

**Architecture:** As in stage 1: look, ask the job, press one key. New are one part, the *visit* (gold to the speaker, up to the counter, the conversation), and tables that say what each shop is asked for. A locked door is a dear square of the route, opened by *go*.

**Tech Stack:** Python 3, pygame events, pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-autoplay-2-hands-design.md` (3.2, 3.4, 3.5, 4, 5). Facts about the keys: `docs/analysis/2026-12-16-key-interface.md`. What the old autoplay knew: `docs/analysis/hands-what-was-forgotten.md`.

## Global Constraints

- Work on the branch `autoplay-2`, in its worktree. Nothing of it goes to `master` or `rc1`.
- No attribution lines in commits. Only the controller pushes, and only after the full suite exits 0.
- `py_exodus/hands/` imports nothing from `py_exodus.autoplay`, and nothing from `py_exodus.quest` but `Spot` and `Book`. The old autoplay's files stay closed until Task 7.
- The hands never choose to heal, flee, spend or turn back. An order names what to get; they get that and no more.
- Only `keyboard.py` sends a key. Never Q, V, Tab, or a function key.
- No part reads another part's memory. What a job must remember is in its order's `memory`, as plain data.
- Never more than two ways of counting tries: `tries` in the order's memory, and the headway of `Go`. A new wait or refusal uses one of them.
- Shops are tables, not code. No exception for one place, monster, shop or seed.
- The hands see what a player sees (`eyes.py`); they press keys only by the picture.
- A change to the game itself is a reading aid only: no rule, message, sound or random roll changes.
- The same seed gives the same keys.
- No file over 400 lines, tests excepted.
- Tests never write the user's saves (`PY_EXODUS_SAVE_DIR`).
- Plain, short English in docstrings and comments, as in the files there.

## Facts measured on the maps, 2026-12-17

- A keeper stands behind a counter: a `signs` tile between them and the party, so two squares away in a straight line. T reaches across it.
- The squares a keeper can walk to (the *pen*) never touch the street, and every pen holds keepers of one kind of shop only. Up to three share one. Most follow the party along the counter (`FOLLOW_AVATAR`), some wander; a pen has 3 to 10 squares that can be served from, and others that cannot.
- On foot from Lord British: healers in maps 1, 4, 5; smiths in 3, 6, 8, 9; grocers in 3, 4, 5, 6, 9; the only guild is in 6 (Grey). Death Gulch (10) and the guilds of 7 and 12 are not reached on foot.
- Behind locked doors: Death Gulch's grocer, stand (52, 33). Its armour shop is nearer through a door (35 steps against 39), its weapon shop too (38 against 60).
- Prices: ration 1, 5 torches 30, key 50, gem 75, dagger 5, cloth 75; cure 100, heal 200, raise 500, recall 900.
- Ordinary weapon shops deal in letters B-H, armour shops in B-E. They pay the full price for a piece.

## Review Focus

1. The keeper walks off between T and the direction: "NOT HERE!", and the visit is tried again, not for ever.
2. The gold is split four ways, or lies with a dead member: it is joined to the speaker and nothing is refused as too dear.
3. Too little gold: the party buys what it can, then the order ends in `Failed("no gold")`; it never stands at the counter for ever.
4. A fight in the middle of typing "120": no digit reaches the fight, and the amount is not typed twice.
5. A locked door with no key left, or opened by a key while a free way exists: no key is wasted.

## Files

| File | Holds |
|---|---|
| `py_exodus/hands/answers.py` | also `Do`, the command a part or a job asks for (moved from `jobs.py`) |
| `py_exodus/hands/command.py` | answers of several keys, and the same question asked again |
| `py_exodus/hands/eyes.py` | also what is typed so far, and each member's purse, pack and health |
| `py_exodus/hands/chart.py` | also the pen behind a counter, and where to stand for it |
| `py_exodus/hands/route.py`, `go.py` | also locked doors, and waiting at the goal for someone |
| `py_exodus/hands/shops.py` | new: the tables, and the visit |
| `py_exodus/hands/town_jobs.py` | new: buy, sell, pay_healer, share_food, ready, bribe |
| `py_exodus/hands/jobs.py` | `Order`, the counting, Lord British, and the list of jobs |
| `scripts/watch_hands.py` | also `--day` |

---

### Task 1: Answers of more than one key

**Files:** Modify `answers.py`, `command.py`, `eyes.py`, `jobs.py`, `hands.py`. Test: `tests/test_hands_command.py`, `tests/test_hands_eyes.py`

**Interfaces, produced:**
```python
# eyes.py: Sight gains
typed: str | None     # what is typed so far at a question that ends with Return; None: it takes one key
# answers.py: moved here from jobs.py, same fields
@dataclass(frozen=True)
class Do:
    key: str
    answers: tuple[tuple[str, str], ...] = ()   # (question, answer), in order; a question may come more than once
    trial: str = ""
# command.py
class Command:
    def __init__(self, key: str, answers: Iterable[tuple[str, str]]) -> None
```
- A question is given the first unused answer under its name. `"120"` at a typed question is `1`, `2`, `0`, `return`, one key a look; the next key is worked out from `sight.typed`, not from a count of keys. If what is typed is not the beginning of the answer, `backspace`.
- An answer is used up by its last key (`return` at a typed question). `given` means every answer is used up.
- Once all are given, any further question is closed with `escape` and the command ends in `Done`: that is how a conversation is ended. Before that, a question without an answer is `Failed("unexpected: <question>")`, as now.

- [ ] **Step 1: Failing tests.** In the real game: `hand:amount` gets "25" and 25 gold moves; the grocer's `shop:rations` gets "120" and 120 rations are bought with one T; the guild's `item`, `more`, `item` answered `t`, `y`, `t` buys 10 torches; a character typed beforehand by someone else is taken back first; a fight put in after "12" of "120" gets no key, and the command is `Failed("interrupted")`; a question after the last answer is closed and the end is `Done`; `typed` is `None` at a one-key question and `""` at a fresh typed one.
- [ ] **Steps 2-4:** see them fail, implement, see them pass, with all of `tests/test_hands_*.py`. `--seeds 0-20 --headless` gives the same keys as before.
- [ ] **Step 5: Commit** `Hands: answers of more than one key`.

### Task 2: At the counter, and the grocer

**Files:** Create `shops.py`, `town_jobs.py`. Modify `eyes.py`, `chart.py`, `go.py`, `jobs.py`, `hands.py`, `answers.py` (the words). Test: `tests/test_hands_shops.py`, `tests/test_hands_route.py`, `tests/test_hands_go.py`, `tests/test_hands_eyes.py`

**Interfaces, consumed:** Task 1's `Do` and `Command`.

**Produced:**
```python
# eyes.py: Member gains
status: str            # "good", "poisoned", "dead", "ashes"
keys: int; torches: int; gems: int
weapon: str; armour: str                  # the letter readied, "a" for hands or skin
weapons: str; armours: str                # letters in the pack, one for each piece, sorted: "bbd"
may_ready: str; may_wear: str             # letters the class may use
# chart.py
def pen(self, map_id: int, stand: Square) -> frozenset[Square]    # where the keeper across the counter from `stand` can walk
def stands(self, map_id: int, keeper: Square) -> tuple[Square, ...]   # where the party can stand to talk to a keeper there
# jobs.py
class Order: ...; shop: str = ""          # the kind of shop, in the tree's words: "grocer", "guild", "weapons", "armour", "healer"
class Walk: ...; meet: bool = False       # wait there for someone
# go.py
class Go: def __init__(self, goals, map_id, *, meet: bool = False)
# shops.py
def visit(order: Order, sight: Sight, chart: Chart, speaker: int, cost: int,
          answers: tuple[tuple[str, str], ...], trial: str) -> Walk | Do | Failed
```
- **Meeting.** With `meet`, a party on its goal passes turns instead of being done, under the headway rule there is: `NO_HEADWAY` turns without getting closer and it is `Failed("not there")`. No new counter.
- **The visit, read from the end.** In another place: `_enter`, as for Lord British. The speaker has less than `cost` and the others have gold: J, `join:member`, the speaker. A keeper (`Figure.shop`) in the pen across from `order.spot` is two squares off across a counter: T, `talk:member`, `talk:direction`, then `answers`. A keeper in sight who can be served from somewhere: walk to their `stands`. Otherwise: walk to `order.spot`, to meet them. The speaker is always living.
- **Buying food** (`does="buy"`, `shop="grocer"`, `need="food"`): `amount` is what each of the living must have. Read from the end: all have it: done. An equal share of all the party carries, the dead included, would do, or there is no gold left: share. Otherwise visit, and ask for what is missing in all plus one ration each, or as many as there is gold for. No gold and still short after sharing: `Failed("no gold")`.
- **Sharing** (`does="share_food"`): H, `hand:from`, `hand:to`, `hand:what` `f`, `hand:amount`. Each time from whoever has most over the equal share (a dead member's share is 0) to the hungriest of the living, as much as brings that one to the share. Done when nobody living is more than one ration short of it.

- [ ] **Step 1: Failing tests,** in the real game: `pen` and `stands` right for every shop of the maps that can be walked to (each keeper's start is in the pen of their stand; every pen holds one kind of shop); from Sosaria to 100 food each at each of the five grocers reached on foot (maps 3, 4, 5, 6, 9); gold split four ways, and all of it with a dead member; 37 gold in all and 100 wanted: 37 bought, shared, `Failed("no gold")`; a keeper who is moved away between T and the direction; a keeper who is gone: `Failed("not there")` within 40 turns; a keeper who wanders; the dead hand their food over and get none; sharing takes at most 4 H; a saved and loaded order goes on; the same seed gives the same keys.
- [ ] **Steps 2-4:** fail, implement, pass; all of `tests/test_hands_*.py`.
- [ ] **Step 5: Commit** `Hands: at the counter, and the grocer`.

### Task 3: The guild, the smiths and the healer

**Files:** Modify `shops.py`, `town_jobs.py`, `jobs.py`. Test: `tests/test_hands_shops.py`

**Interfaces, consumed:** `visit`, `Order.shop`, `Member`'s new fields.

**Produced:** orders, all with `spot` the stand:

| `does` | `shop` | `need` | Done when |
|---|---|---|---|
| `buy` | `guild` | `torches`, `keys`, `gems` | the party holds `amount` in all, the dead included |
| `buy` | `weapons`, `armour` | `geared` | each of the living has a weapon readied, or armour on |
| `sell` | `weapons`, `armour` | `gold` | nobody living has a spare piece the shop deals in |
| `pay_healer` | `healer` | `hp` (each of the living at `amount` percent), `cured`, `alive` | nobody is short of it |
| `ready` | | `geared` | each of the living uses the best they carry |

- The tables in `shops.py` say, for each shop and need, the letter, the lot and the price; for the healer the number, price and whom it helps (`alive`: 3 for the dead, 4 for ashes); for the smiths the letters they deal in (B-H, B-E). A test holds every price and letter against `assets/data/shops.json`.
- The best piece is the highest letter the class may use.
- `geared` buys letter `b` (dagger, cloth) for whoever has nothing, the wearer being the speaker, then readies it. Something usable in the pack is readied first, and nothing bought for that member.
- `sell` readies the best first, so that only what is left over is sold, and sells all a member's spares in one visit.
- The healer serves one a visit: the worst off first for `hp`, else in party order; one the gold does not reach is passed over for one it does. The speaker is a living member, so a dead one can be raised.
- Too little gold for a lot or a service: what can be had is had, then `Failed("no gold")`.
- A service without effect is counted under its own trial and ends in `Failed("refused")`.

- [ ] **Step 1: Failing tests,** in the real game: each row of the table from Sosaria to done; 12 torches wanted with 3 in hand buys 2 lots in one visit; 99 keys held by the buyer does not loop; a Wizard is not made to ready what a Wizard may not use; a spare Exotic or +2 piece is kept and `sell` ends `Done`; the sword in the pack is readied and the dagger in hand sold; one dead and one in ashes with 1,400 gold: both up, with 500: one up and `no gold`; everyone dead but one; a saved and loaded order goes on.
- [ ] **Steps 2-4:** fail, implement, pass; all of `tests/test_hands_*.py`. **Step 5: Commit** `Hands: the guild, the smiths and the healer`.

### Task 4: Locked doors

**Files:** Modify `route.py`, `go.py`, `hands.py`. Test: `tests/test_hands_route.py`, `tests/test_hands_go.py`

**Produced:** `find(..., doors: bool = False)`: with `doors`, a locked door can be stepped onto from the west or east and left only to the west or east. `Go.step` may answer a `Do`: U, `unlock:member` (the first member with a key, dead or alive), `unlock:direction`; `Hands` runs it as any command.
- A door is in the route only when somebody has a key and no way without a door is known, people left out of it: a free way is always taken, however long, and a crowd is no reason to spend a key.
- A door that does not open ends in `no headway` like any other lack of it. No count of its own.

- [ ] **Step 1: Failing tests,** in the real game: from Death Gulch's gate to its grocer's stand with 2 keys, keys spent as the route says; with none, `Failed("no way")`; its armour shop is reached without spending one; a door to the north or south is no way; food is bought there (Task 2's job); the last key is stolen at the door: an end, not a loop; a blank chart opens a door it has seen if the square beyond is known.
- [ ] **Steps 2-4:** fail, implement, pass; `--seeds 0-20 --headless` same keys as before. **Step 5: Commit** `Hands: locked doors`.

### Task 5: Bribing a guard

**Files:** Modify `town_jobs.py`, `jobs.py`. Test: `tests/test_hands_bribe.py`

**Produced:** `Order("bribe", "shut_in", spot)`, `spot` being where the party wants to go. One order, one guard, 100 gold.
- Read from the end: the guard chosen is gone: done. Nobody has chosen yet: of the guards beside the party (`name == "guard"`), the one without whom the way to `spot` is shortest, the others standing; if none opens a way, the one without whom it would be shortest with nobody there. Noted in `memory`. None beside the party: `Failed("not there")`.
- The speaker is the first living member with 100 gold; else J first; under 100 in all: `Failed("no gold")`.
- O, `other:word` `bribe`, `bribe:member`, `bribe:direction`. Still there after `TRIES`: `Failed("refused")`.

- [ ] **Step 1: Failing tests,** in the real game: stage 1's party shut in by a guard (`test_shut_in_by_a_guard_it_says_so`) bribes him and then reaches Lord British; of two guards the right one; split gold; 99 gold; a merchant is never bribed; no more than 100 gold goes on one order, unless the guard stepped aside and another took his square, and then never more than 200.
- [ ] **Steps 2-4:** fail, implement, pass. **Step 5: Commit** `Hands: bribing a guard`.

### Task 6: A day in town

**Files:** Modify `scripts/watch_hands.py` (split into a second script file if it passes 400 lines). Test: `tests/test_hands_day.py`

**Produced:** `scripts/watch_hands.py --day [--seed N] [--seeds 0-99 --headless] [--delay S]`. The party starts on a square of the mainland drawn by the seed: one member dead, one poisoned, one at a fifth of their hit points, food 5, 60, 150 and 0, 3,000 gold split unevenly, a spare sword and two spare daggers, two with bare hands or skin. A list of orders, each at the shop of its kind nearest on foot: raise, cure, heal, sell weapons, weapons and armour for all, 10 torches, 2 keys, 100 food each. `in the way` and `no headway` are ordered again, at most 3 times; any other failure ends the day. A line for each errand in the window's title or on the terminal, in plain words.
`--from X,Y` still works, so Death Gulch's door can be watched: `--door` starts at its gate with 2 keys and buys food there.

- [ ] **Step 1: Failing tests:** seed 1's day ends with everyone alive, cured, healed, geared and fed, 10 torches and 2 keys or more; twice the same seed, the same keys.
- [ ] **Step 2: Interruptions:** 50 seeds of single town orders (each `does` in turn) with a fight, a moved person, a keeper moved away, a pushed party or lost gold thrown in between keys: each ends in `Done`, `Failed` or a dead party within 2,000 keys.
- [ ] **Steps 3-5:** fail, implement, pass; full suite, exit 0.
- [ ] **Step 6:** `--day --seeds 0-99 --headless` and `--seeds 0-99 --headless`: the figures in the report, every failure with its cause. A cause that is a fault of the hands is mended in the part it belongs to, with a test.
- [ ] **Step 7: Commit** `Hands: a day in town`.

### Task 7: What was forgotten

Open the old controller's town work: counters, shopping, healing, selling, gear, doors, bribes and gold. List what it deals with that the new parts do not, as in stage 1: a test that shows it works, a fix in one part, a node for the planner, a later stage, or "not needed" with the reason. Add it to `docs/analysis/hands-what-was-forgotten.md`, and bring the rows up to date that stage 2 has settled. Note there what stage 3 must do in Planz: name the shop in its orders, and turn `geared` into two visits. No code is copied.

- [ ] **Commit** `Hands: what the old autoplay knew of towns`.
