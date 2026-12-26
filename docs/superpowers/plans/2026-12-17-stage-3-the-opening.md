# Stage 3: The Opening

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the real game, a brand-new party plays by itself until three of its four members are level 5: the planner chooses every errand, the hands press every key.

**Architecture:** A new *player* stands between the two halves. Each step it looks, turns the picture into the planner's view, asks the planner which errand is on, gives the hands its order, and tells the planner how the order ended. What was learned in stage 2 goes into the tree and the cost rules as data. New jobs for the hands: cast, rest, hunt, hand gear on.

**Tech Stack:** Python 3, pygame events, pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-autoplay-2-design.md` (4, 5, 8) and `docs/superpowers/specs/2026-12-16-autoplay-2-hands-design.md` (3.5, 4, 5, 9 to 11). What stage 3 must do, and the user's decisions for it: `docs/analysis/hands-what-was-forgotten.md`. Facts about the keys: `docs/analysis/2026-12-16-key-interface.md`.

## Global Constraints

- Work on the branch `autoplay-2`, in its worktree. Nothing of it goes to `master`; no tag is made or moved.
- No attribution lines in commits. Only the controller pushes, and only after the full suite exits 0.
- **Simple code matters more than a better result.** A lesson goes in as a need, a way, a gate, a cost or an emergency in the tree's data. Never an if/then for one place, monster, shop, member or seed. If only an if/then would do, stop and report it.
- The planner decides and presses no key; the hands press keys and decide nothing: they never choose to heal, flee, spend or turn back.
- `py_exodus/quest/` keeps its wall (`tests/test_quest_wall.py`); the planner names no node but the last resort, gold and learning. `py_exodus/hands/` imports nothing from `py_exodus.autoplay`, and nothing from `py_exodus.quest` but `Spot` and `Book`. Only `py_exodus/player/` knows both halves.
- The old autoplay's files (`controller.py`, `planner.py`, `policy.py`, `equipment.py`, `nav.py`, `trip.py`, `threats.py`, `subgoal.py`) stay closed until Task 9.
- Only `keyboard.py` sends a key. Never more than two ways of counting tries in the hands: `tries` in the order's memory, and the headway of `Go`.
- Every key has a reason that can be named, passes included. Never pass a turn but for something named: health, magic, food, a monster that is coming.
- Every order ends: done, failed with a true reason, or a dead party. An errand that has set out is finished, short of an emergency.
- No change to the game's rules, messages, sounds or dice. The same seed gives the same keys.
- No file over 400 lines, tests and the old `sim.py` and `planner.py` excepted; `planner.py` does not grow past 520.
- Tests never write the user's saves (`PY_EXODUS_SAVE_DIR`).
- Plain, short English in docstrings, comments and printed text.

## Facts measured, 2026-12-17

- A new party starts at (44, 20) on Sosaria, beside Lord British's castle, with 150 food, 150 gold and 150 HP each, a dagger and cloth in each pack and nothing in use.
- A level takes 100 experience; level 5 takes 400 each.
- 20 games of a new party that stands there, readies its gear and fights whatever comes, for 1,500 turns, with no care at all: about 70 experience each, 595 gold, 17 fights; someone dead in 14 of 20, everyone in 3. Passing instead of attacking what stands beside the party gave no more and lost 6 parties. So level 5 is some 8,500 turns away, and most parties that are not looked after lose someone in the first 1,500.
- On paper (`scripts/quest_paper.py --seed 0`) the planner hunts by the castle, visits Lord British as levels are earned, and eats in Britain.
- Casting outside a fight: C, the caster (`cast:member`), W or C for a Druid or a Ranger (`cast:discipline`), the letter (`cast:letter`), and for a heal, a cure or a raising the member (`cast:target`). Heal C 10 MP, big heal K 50, cure H 35, raise N 65, recall P 75. A raising fails one time in four and leaves ashes.

## Decided by the user

- Cure before healing. The dead get an equal share of the food before they are raised.
- Spare gear goes to whoever can use it better, on the spot, when there is no danger; only what nobody can use is sold.
- The bow is the best weapon, before a sword and before the Exotic.
- A dropped chest is opened by the living member best at avoiding traps: a Thief first, then by dexterity. Every dropped chest is taken, short of an emergency.
- Squares under fire are looked at when there are real figures for hurts and deaths (Task 7).
- Nobody fights in a town.
- The old autoplay against the new one in a few set situations, for curiosity (Task 8).

## Review Focus

1. The planner and the hands disagree on whether something is done (a poisoned member at 94 percent, a sale that sold nothing): the same errand is sent out for ever.
2. An emergency in the middle of an order, inside a town, behind a door, at a counter or in a question: the old errand is gone back to, and no key of it reaches the wrong screen.
3. A party with no gold, no food and no magic: it always has something to do, and that is named.
4. A death far from a healer, with too little gold: food for the dead, gold kept back, and no dungeon or dangerous hunt meanwhile.
5. A monster too strong for a young party (a dragon, a pirate's broadsides) comes while it hunts or rests.

## Files

| File | Holds |
|---|---|
| `py_exodus/player/view.py` | new: the planner's `View` from the hands' `Sight` and the party |
| `py_exodus/player/orders.py` | new: an errand as an order for the hands |
| `py_exodus/player/player.py` | new: one step of the whole; the record of every choice |
| `py_exodus/hands/gear.py` | new: which piece is best, who gets a spare (out of `shops.py` and `town_jobs.py`) |
| `py_exodus/hands/field_jobs.py` | new: cast, rest, hunt |
| `py_exodus/quest/` | gates, ways and costs of stage 2's list |
| `assets/data/quest_tree.json`, `quest_costs.json` | the data |
| `scripts/watch_ap2.py` | new: watch a game, or play many without a window |

---

### Task 1: The best weapon, and a spare for a friend

**Files:** Create `py_exodus/hands/gear.py`. Modify `shops.py`, `town_jobs.py`, `eyes.py`, `hands.py`. Test: `tests/test_hands_shops.py`, `tests/test_hands_eyes.py`, `tests/test_hands_lord_british.py`

**Interfaces, produced:**
```python
# gear.py
BEST: dict[str, str]        # shop -> its pieces by their letters, best first. Weapons: the bows (n, j, f), then p, then the others from o down to b
def best(shop: str, pieces: str, allowed: str) -> str            # "a" if there is none
def hand_on(sight: Sight, shop: str) -> tuple[int, int, str] | None   # giver, taker, piece; the gift that helps most; None: nobody is helped
# eyes.py: Member gains
profession: str             # as Ztats shows it
dexterity: int
# jobs: "ready" now also hands spares on (H) until nobody is helped; "sell" does the same first
```

- [ ] Write the tests: a Thief with a bow in the pack readies the bow and keeps it although a sword is there; a Wizard's sword goes to the Fighter, who readies it, and the Fighter's dagger to whoever is bare; a piece nobody can use better is sold, and nothing else; a piece is never handed to and fro (run each case twice: the second run presses no key); the dead neither give nor take; a chest is opened by the Thief, with no Thief by the highest dexterity, never by the dead.
- [ ] See them fail, implement, see them pass. `--day --seeds 0-99` must not get worse than 97 finished; if its keys change, say why.
- [ ] Commit `Hands: the bow is best, and spares go to a friend`.

### Task 2: Food for the dead, casting and resting

**Files:** Create `py_exodus/hands/field_jobs.py`. Modify `order.py`, `town_jobs.py`, `jobs.py`. Test: create `tests/test_hands_field.py`; `tests/test_hands_shops.py`

**Interfaces, produced:**
```python
# Order.spot may be None: where the party stands
"share_food", need "fed_dead"     # like "shared", but the dead get an equal share too
"cast", need "hp" | "cured" | "alive"   # hp: until everyone living has `amount` percent or no caster has the magic
"rest", need "hp" | "heal_mp" | "cure_mp" | "raise_mp" | "healers_mp" | "mp_pct", amount   # passes until met
```
The spells are a table: need, letter, cost in MP, whom it is cast on. The caster is a living member who may cast it, with the most magic. A rest fails with a reason of its own when it cannot go on: `"hungry"` when a living member has no food left, `"poisoned"` when someone is poisoned. A hostile monster in sight ends neither; that is the planner's business.

- [ ] Tests in the real game: three hurt and one Cleric with 25 MP: two heals on the two worst off, then `Failed("no magic")`; a cure; a raising that works and one that leaves ashes (by seed); a Druid's extra question; a fight between C and the letter; a rest until 20 MP ends at 20 and passes only with Space; a rest that runs out of food ends `"hungry"`; three dead raised at the healer after `fed_dead`, all alive 100 turns later, on 20 seeds.
- [ ] Commit `Hands: casting, resting, and food for the dead`.

### Task 3: The hunt

**Files:** Modify `field_jobs.py`, `go.py`. Test: `tests/test_hands_field.py`

**Interfaces, produced:** `"hunt"`, at a town's gate on Sosaria, `need` as the tree has it. One outing: `Done()` after a fight is over and its chest fetched or left; `Failed("nothing came")` after 150 turns without a fight.

In range of the gate (8 steps) the party goes to a monster in sight that it can walk to, attacks it when it is beside the party, and otherwise passes: what it waits for is named. It never steps onto the gate, into a town, or beyond the range after a monster that goes away.

- [ ] Tests: a monster beside the party is attacked; one 5 squares off is met; one across the water is not chased; a pirate ship is never attacked; the chest is fetched by the one best at traps; nothing in 150 turns; interrupted by `give`, and given again.
- [ ] Measure, 100 seeds of ten hunts each from a new party: experience, gold, turns and hurts a hunt, how many died; write them into the report beside the cost table's (270 steps, 12 experience, 105 gold).
- [ ] Commit `Hands: the hunt`.

### Task 4: What stage 2 taught the planner

**Files:** Modify `assets/data/quest_tree.json`, `assets/data/quest_costs.json`, `py_exodus/quest/{tree,planner,view,from_game,costs,sim}.py`. Test: `tests/test_quest_{planner,tree,view,costs,sim,stuck}.py`

Each is data where it can be. The rules of the planner that change are two, both general:

1. **Gold in hand is free to an emergency.** When the ways out of an emergency are compared, only the gold still to be earned counts as steps.
2. **No second way there.** A party already in the place of a way does not pay for the visit, only for the counter: its own row in the cost table, `here`.

| In the tree | |
|---|---|
| `kitted` | need, and way `ready` (on the spot, free): nobody carries a piece that is better than what they or a comrade use. First need of the quest; asked for by every way to buy or sell gear |
| `armed`, `armoured` | in place of `geared`: two needs, each with its smith and the price of one piece a bare member |
| `sell_weapons`, `sell_armour` (and near death) | in place of `sell`: what that smith buys, and nothing a +2 piece |
| `fed_dead` | need, and way `feed_dead` (share, the dead too): asked for by the ways that pay a healer for a raising or a recall |
| the healer | `hp` asks for `cured` and `alive` first; the test for `hp` allows a poisoned member the same ten points the hands do |
| `reserve` | 500 gold kept back for a raising: a gate on buying beyond need (`stock`) and on nothing an emergency asks for |
| `bribe` | not offered unless a living member has 100 gold alone |

- [ ] Tests, each a position from `hands-what-was-forgotten.md`: at Yew's healer with 6,000 gold, someone at 20 percent and another poisoned, at levels 1, 5, 12 and 20: cure, then heal, at that healer; a new party readies its gear before anything; one cloth short asks for 75 gold; a +2 sword is no spare to sell; near death, broke, a spare cloth: no sale ordered twice; a dead member with no food, 600 gold: fed, then raised; a poisoned member at 91 percent needs no healing.
- [ ] The wall test and `test_the_planner_names_no_node` still hold. The paper game, seeds 0-199 in both modes, before and after: no more wiped or stuck; put both totals in the report.
- [ ] Commit `The planner learns from the hands' second stage`.

### Task 5: The player

**Files:** Create `py_exodus/player/{__init__,view,orders,player}.py`. Test: create `tests/test_player.py`, `tests/test_player_wall.py`

**Interfaces, produced:**
```python
# view.py
def view(sight: Sight, party: Any) -> View
# orders.py
def order_for(errand: Errand, way: Way) -> Order       # names the shop; amount and need from the errand
# player.py
@dataclass(frozen=True)
class Choice: turn: int; way: str; need: str; spot: Spot | None; why: str; result: str; keys: int; view: dict   # spec 9 of the hands' design
class Player:
    def __init__(self, assets: AssetManager, book: Book) -> None
    choices: list[Choice]
    def step(self, sm: Any) -> Answer        # at most one key
    def why(self) -> str                     # for the panel: goal, and the way as "now"
    def to_dict(self) -> dict; @classmethod def from_dict(...)
```
Rules of the player, and there are no others:
- The planner is asked when an order has ended, and at every look on a map while one is running (only an emergency can change the answer). An order given for an emergency is given with `leave_chests`.
- An errand taken up again gets its order back, memory and all, if the party is where it was.
- "In the way" and "no headway" are ordered again up to three times before the errand has failed. That count is the player's, kept beside the order.
- After `Done()` the need is looked at again by the planner's own test. If it is unmet and nothing changed, the errand has failed (Review Focus 1).
- What the hands can't do yet is closed to the planner, by `does`, in one list: raids, dungeons, ships and the rest of the later stages.
- A fight, the Book and a closing screen are the hands' business: no planner call.

- [ ] Tests: the first errand of a new party readies its gear, the second hunts; an emergency at the counter, behind a door, in a question, and the errand is gone back to; a sale that sells nothing is not ordered again; saved and loaded in the middle of an order, the same keys follow; the same seed presses the same keys; every `does` of the tree either has a job or is on the closed list; with random trouble (fights, moved people, stolen gold, sudden poison, a sudden death), 50 games of 3,000 keys: no exception, and never 500 turns without a change of place, health, magic, food, gold or experience.
- [ ] Commit `The planner and the hands play together`.

### Task 6: The opening, to watch

**Files:** Create `scripts/watch_ap2.py`; share what it can with `watch_hands.py`. Modify `docs/tinkering.md`, `README.md`. Test: `tests/test_player.py`

`scripts/watch_ap2.py [--seed N] [--seeds 0-99 --headless] [--delay S] [--level 5]`: a new party (`batch.build_party`) until all but one member are at the level, the party is dead, or 40,000 turns have gone. The panel's Goal is the planner's sentence. The terminal has a line an errand: turn, level, gold, why, place, how it ended. At the end the party's state. Headless: a line a game; then the totals: reached, dead, neither; turns in the median; deaths and what killed them; the commonest errands; the share of failed ones by reason.

- [ ] Tests: a short game ends at level 2; totals add up; nothing is written to the user's saves.
- [ ] Run seeds 0-99. Every game that is neither reached nor dead is traced to its cause, and so are the ten commonest failures of an errand. A fault of one part is mended in that part, with a test. What needs a new node is listed for Task 7.
- [ ] Commit `Watch the opening`.

### Task 7: What the first hundred games show

**Files:** by what they show: `quest_tree.json`, `quest_costs.json`, `py_exodus/player/`, `py_exodus/hands/`. Test: the position of each cause

- [ ] Sort the deaths of Task 6 by cause: what hit them, at what health, level and distance from a healer, and which errand was on. Put the table in `docs/analysis/stage-3-figures.md`.
- [ ] For the causes that make up most of the deaths, in order, at most three: a gate, a cost or an emergency that meets it. Candidates named by the spec: the signals `under_fire`, `pinned` and `shut_in` and their ways (move on, step out, engage, wait, bribe, walk through); squares under fire counting as ten in a route; the health a hunt asks for; which monsters a young party goes to meet. One at a time, each with 100 games before and after; kept only if it helps or makes things simpler.
- [ ] Replace the cost table's guesses for `hunt`, `town`, `rest`, `rest_heal`, `cast`, `cast_heal` and `sell` at levels 1 to 4, and the paper game's hurts and deaths for them, with what the games showed, in `scripts/quest_costs.py`'s format.
- [ ] Commit each change by itself; the last `The opening: real figures`.

### Task 8: Old against new

**Files:** Create `scripts/old_against_new.py`. Modify `docs/analysis/stage-3-figures.md`

The same positions and the same seeds, played by the old autoplay and by the new: a new party, for 5,000 turns; the wreck of `--day` with its 3,000 gold; the same wreck with 60. After the same number of turns: alive, health, food, gold, experience. It is for curiosity; it judges nothing.

- [ ] 100 seeds each, and the table. Say plainly where the old one is better, and why.
- [ ] Commit `The old autoplay against the new, in three places`.

### Task 9: What was forgotten

Open the old controller's hunting, healing, casting, resting, fleeing and gear. List what it deals with that the new parts do not, as after stages 1 and 2, in `docs/analysis/hands-what-was-forgotten.md`; bring the rows up to date that stage 3 has settled; say what stage 4 (dungeons) needs. No code is copied.

- [ ] Commit `What the old autoplay knew of the opening`.

## Done when

- A new party reaches level 5 in most of 100 games. No figure is set beforehand: the first hundred games give it, and the old autoplay's beside it.
- No game ends in neither: each reached the level or died, with a cause that is written down.
- The user can watch it: `uv run python scripts/watch_ap2.py --seed 1`.
