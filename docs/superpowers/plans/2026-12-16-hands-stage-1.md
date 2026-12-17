# The Hands, Stage 1: To Lord British

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the real game, a party with the experience for its next level walks from anywhere on Sosaria's mainland to Lord British, and everyone he will raise is raised, with every key chosen by the new hands.

**Architecture:** Before each key the *eyes* make one picture of the game. The *job* looks at it and asks one *part* (go, command) for the next key, and the *keyboard* sends it. Nothing that can be seen is remembered.

**Tech Stack:** Python 3, pygame events, pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-autoplay-2-hands-design.md`. Facts about the keys: `docs/analysis/2026-12-16-key-interface.md`.

## Global Constraints

- Work on the branch `autoplay-2`. Nothing of it goes to `master` or `rc1`.
- No attribution lines in commits. Push only after the full suite exits 0.
- New package `py_exodus/hands/`. It imports nothing from `py_exodus.autoplay`, and nothing from `py_exodus.quest` but `Spot` and `Book`. `controller.py`, the old `planner.py`, `nav.py`, `trip.py`, `threats.py` and `discovery.py` stay closed while a part is written.
- The hands never choose to heal, flee, spend or turn back.
- Only `keyboard.py` sends a key. Never Q, V, Tab, or a function key.
- No part reads another part's memory. What a job remembers is on its `Order`.
- No exception for one place, monster or seed.
- A change to the game itself is a reading aid only: no rule, message, sound or random roll changes.
- The same seed gives the same keys.
- No file over 400 lines.
- Tests never write the user's saves (`PY_EXODUS_SAVE_DIR`).

## Review Focus

1. A fight that starts between two keys of a command: no key meant for the command reaches the fight.
2. A person standing in the only doorway: wait, then go on, or fail; never to and fro.
3. Lord British's answer is a refusal: the job ends, and does not ask him for ever.
4. A dead member, or one in ashes: never the speaker.
5. Sosaria wraps round: the short way over the edge is taken.

## Files

| File | Holds |
|---|---|
| `py_exodus/hands/answers.py` | what the hands answer: a key, wait, done, failed and why |
| `py_exodus/hands/eyes.py` | `look()` and the picture, `Sight` |
| `py_exodus/hands/keyboard.py` | sending one key |
| `py_exodus/hands/chart.py` | the map in the head |
| `py_exodus/hands/route.py` | the way from here to there |
| `py_exodus/hands/go.py` | the next step, and the headway rule |
| `py_exodus/hands/command.py` | one command and its questions |
| `py_exodus/hands/jobs.py` | the jobs, and `Order` |
| `py_exodus/hands/hands.py` | `Hands.step()`: look, ask the job, press |
| `scripts/watch_hands.py` | watch it, or run many without a display |

---

### Task 1: Every question has a name

**Files:** Modify every `text_log.prompt(` call in `py_exodus/screens/`, `py_exodus/combat/magic.py`, `py_exodus/screens/base.py`. Test: `tests/test_prompt_names.py`

**Produces:**
- Each prompt passes `tag="<command>:<question>"`, such as `talk:member`, `talk:direction`, `cast:letter`, `hand:amount`. The shops' tags stay as they are.
- `BaseScreen.waiting -> str`: `"command"`, `"question"`, `"view"` (any key closes it), `"playing"` (keys are swallowed) or `"closed"`.
- `BaseScreen.text_log = None` by default, so every screen has one.

- [ ] **Step 1: Failing tests:** `test_every_prompt_is_named` (walk the syntax tree of `py_exodus/screens` and `combat/magic.py`; every `prompt(` call has `tag`), `test_no_two_questions_of_one_command_share_a_name`, and one test of `waiting` for each of its five answers on a real screen.
- [ ] **Step 2: Run, see them fail. Step 3: Implement. Step 4: Run, see them pass.**
- [ ] **Step 5:** Replay check: seeds 2 and 5 of the old autoplay, 20,000 steps, before and after: the traces are identical apart from the time stamp.
- [ ] **Step 6: Full suite, exit 0. Commit** `Every question on the screen has a name`.

### Task 2: The eyes and the keyboard

**Files:** Create `eyes.py`, `keyboard.py`. Test: `tests/test_hands_eyes.py`, `tests/test_hands_keyboard.py`

**Produces:**
```python
Place = Literal["surface", "town", "dungeon", "fight", "other"]

@dataclass(frozen=True)
class Figure:          # a person or monster in sight
    name: str; x: int; y: int; hostile: bool; shop: bool; lord_british: bool

@dataclass(frozen=True)
class Sight:
    place: Place; map_id: int; x: int; y: int; level: int; facing: str | None
    waiting: str; question: str | None      # the open prompt's tag
    figures: tuple[Figure, ...]             # in sight only, in both modes
    seen: frozenset[tuple[int, int]]        # squares in sight now
    craft: str                              # "foot", "horse", "ship"
    members: tuple[Member, ...]             # plain numbers, copied
    turn: int; over: bool                   # over: won, or everyone dead

def look(sm) -> Sight
def press(sm, key: str) -> None    # "up", "return", "t", "3"; ValueError if forbidden
```
`Member` here: `level, hp, max_hp, gold, food, alive, ready_to_rise: bool` (`ready_to_rise`: Lord British would raise them now).

- [ ] **Step 1: Failing tests:** position right on Sosaria, in a town and in a dungeon (where `party.x` is wrong); a monster behind a mountain is not in `figures`; `look` changes nothing and rolls no dice (`random.getstate()` equal before and after); `press` refuses `q`, `v`, `tab`, `f10`; `press("3")` answers a member question.
- [ ] **Steps 2-4: fail, implement, pass. Step 5:** `look` takes under 1 ms on average on Sosaria; print the figure in the report.
- [ ] **Step 6: Commit** `Hands: the eyes and the keyboard`.

### Task 3: The map in the head, and the way

**Files:** Create `chart.py`, `route.py`. Test: `tests/test_hands_route.py`

**Produces:**
```python
class Chart:
    @classmethod
    def full(cls) -> "Chart"            # walkthrough
    @classmethod
    def blank(cls) -> "Chart"           # discovery
    def note(self, sight: Sight) -> None       # squares in sight are known from now on
    def enter(self, map_id: int) -> None       # what can be strolled to is known on entering
    def tile(self, map_id: int, x: int, y: int) -> str | None   # None: not known
    def to_dict / from_dict

@dataclass(frozen=True)
class Route:
    squares: tuple[tuple[int, int], ...]   # from the next square to the last
    steps: int                             # its cost

def find(chart, map_id, start, goals, *, craft="foot", blocked=frozenset(), wary=frozenset()) -> Route | None
```
Discovery (user, 2026-12-16): `enter` gives what can be walked to without a key; squares behind a locked door are known once it is opened or they are in sight. Ambrosia and the Castle of Death are explored by sight, as Sosaria is, and `enter` gives nothing there. Which places are so is a list in the data, not a condition in the code.

`blocked` squares are walls for now; `wary` ones cost 10 steps each. Sosaria wraps; towns do not. A locked door is a wall in this stage.

- [ ] **Step 1: Failing tests:** every square `find` walks over can be walked over in the game (`can_move_to`, on Sosaria and in all towns); a route over the edge is found when shorter; a blank chart gives no route through squares never seen; entering Yew gives all that can be walked to in Yew; Lord British's oracle is not known until a door is opened; arriving in the Castle of Death gives only what is in sight; arriving in Ambrosia gives only what is in sight; two calls give the same route; `wary` squares are walked around when a way of under 10 more steps exists, and crossed when not.
- [ ] **Steps 2-4: fail, implement, pass. Step 5:** across Sosaria in under 20 ms.
- [ ] **Step 6: Commit** `Hands: the map in the head, and the way`.

### Task 4: Go

**Files:** Create `go.py`. Test: `tests/test_hands_go.py`

**Produces:**
```python
@dataclass(frozen=True)
class Press:  key: str
@dataclass(frozen=True)
class Done:   pass
@dataclass(frozen=True)
class Failed: why: str          # "no way", "in the way", "no headway", "elsewhere"; all words: answers.py
Answer = Press | Done | Failed

class Go:                       # one for each trip; its memory is the route and the headway
    def __init__(self, goals, map_id): ...
    def step(self, sight: Sight, chart: Chart) -> Answer
```
Headway: the fewest steps left so far; `NO_HEADWAY = 30` turns without fewer is a failure. A person in the way is `blocked`, and the route is made again only if the next square is blocked or the party is off it. No way around: press Space for at most `PATIENCE = 8` turns, then `Failed("in the way")`.

- [ ] **Step 1: Failing tests,** each in the real game: walks from Castle British's gate to Yew's; goes round a person in a corridor two wide; waits for one in a corridor one wide and goes on when they move; fails after 8 turns if they never do; a party pushed off its route goes on from where it is; pushed back each turn, it fails after 30; crosses the edge of Sosaria.
- [ ] **Steps 2-4: fail, implement, pass. Step 5: Commit** `Hands: going somewhere`.

### Task 5: One command

**Files:** Create `command.py`. Test: `tests/test_hands_command.py`

**Produces:**
```python
class Command:
    def __init__(self, key: str, answers: dict[str, str]): ...   # question name -> answer
    def step(self, sight: Sight) -> Answer
```
It presses `key` when `waiting` is `"command"`, then the answer to the question that is open. A question it has no answer for: Esc, then `Failed("unexpected: <name>")`. A change of place: `Failed("interrupted")`, with no key pressed.

- [ ] **Step 1: Failing tests:** T, 2, north speaks to the person there; a fight put in after the first key gets no key; an unknown question is closed with Esc; a view or a playing shot is waited for or closed first.
- [ ] **Steps 2-4: fail, implement, pass. Step 5: Commit** `Hands: one command and its questions`.

### Task 6: To Lord British

**Files:** Create `jobs.py`, `hands.py`, `scripts/watch_hands.py`. Test: `tests/test_hands_lord_british.py`

**Produces:**
```python
@dataclass
class Order:
    does: str; need: str; spot: Spot; amount: int = 0
    memory: dict[str, Any] = field(default_factory=dict)

class Hands:
    def __init__(self, chart: Chart): ...
    def give(self, order: Order) -> None
    def step(self, sm) -> Answer      # looks, asks the job, presses at most one key
```
The job `see_lord_british`, read from the end: nobody alive is `ready_to_rise`: done. Beside him: T, the first who is `ready_to_rise`, his direction. In his castle: go to a square beside where he stands now, or where he was last seen. Otherwise: go to the castle and press E. A member he does not raise after two askings is noted in `memory` and not asked again; if only such are left: `Failed("refused")`.

In a fight `Hands.step` turns the game's auto-combat on and waits for the end. A chest the fight dropped within 3 steps is fetched before the job goes on (G, the first living member).

`watch_hands.py --seed N [--from X,Y] [--exp 100,100,100,100]` opens the game and plays it; `--seeds 0-99 --headless` prints: raised, failed (why), died, keys pressed, seconds.

- [ ] **Step 1: Failing tests:** from beside the castle, and from 40 steps away, everyone with the experience goes up a level; a member with the experience for three levels goes up three; one dead member is never the speaker; level 5 without the Mark of Kings ends in `Done`, since he would not raise them; a saved and loaded `Order` goes on.
- [ ] **Step 2: A test of interruptions:** 50 seeds, with a fight, a moved person or a pushed party put in at random between keys: each ends in `Done`, `Failed` or a dead party within 2,000 keys.
- [ ] **Steps 3-5: fail, implement, pass; full suite, exit 0.**
- [ ] **Step 6:** `--seeds 0-99 --headless` from random mainland squares; the figures go in the report, every failure with its cause.
- [ ] **Step 7: Commit** `Hands: to Lord British`, and push the branch after the review.

### Task 7: What was forgotten

Open the old controller's town walking, `nav.py` and the stuck positions recorded for towns and Sosaria on foot. List what they deal with that the new parts do not. Each is: a test that shows it already works; a fix in one part; a node for the planner; or "not needed", with the reason. Write it as a table in `docs/analysis/hands-what-was-forgotten.md`. No code is copied.

- [ ] **Commit** `Hands: what the old autoplay knew`.
