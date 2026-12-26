# AP2 stage 5: ships and moongates, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a party remembers its frigate, sails, digs up the Exotics, takes the Marks of Fire, Force and the Snake, and uses a moongate.

**Architecture:** Go finds one way over land and sea; an errand still says only where to be. The notebook holds the ships seen. The planner gains data, not lines. Tasks 1 to 4 touch different files and are built at once, each in its own worktree; Tasks 5 to 7 join them.

**Tech Stack:** Python 3, pygame-ce, pytest; `scripts/watch_ap2.py`, `scripts/watch_dungeon.py`, and a new `scripts/watch_sea.py`.

**Spec:** `docs/superpowers/specs/2026-12-21-ap2-stage-5-ships-design.md` (approved 2026-12-21).

## Global Constraints

- The standing rules in `.superpowers/sdd/2026-12-19-stage-4-dungeons/constraints.md` hold, newest ruling first. In short: no gate, counter or tracker that is not in the spec (stop and report NEEDS USER); one value, one home; members are picked by score, never class; no shooter emergency; monsters are not steered or predicted beyond their next step.
- The planner decides, the hands carry out. Hands import only `Spot` and `Book` from `quest`. `py_exodus/autoplay/` is not edited.
- Hands at most 3,500 lines; `quest/planner.py` at most 520 (517 today, and no growth is planned); every other file under 400, `quest/sim.py` excepted.
- The game's own code is the authority on every key, question and log line.
- Two counts only: `hands/go.NO_HEADWAY` and `hands/order.TRIES`.
- Commits have no attribution lines. No pushes, no merges, no tags by an agent.
- CPU: 8 workers in total for the whole project. An agent runs only named test files, in one process, through the lock wrapper it is given; never the full suite, never a batch.
- No test depends on the clock, the machine's load or another test.

## Review Focus

- A fight between any two keys of a voyage: the trip goes on from where the party stands (Task 1; the sea day).
- The remembered ship is gone, taken by the whirlpool: the square is struck out once it is seen empty, and the walk ends with a true reason (Task 1).
- A full calm longer than the headway allows: the walk fails "no headway", and is ordered again, never a loop without turns (Task 1).
- A frigate that stands where no step can reach it: it does not count as a ship (Task 1).
- A member dead or already holding the piece at a dig: the others dig, and the job ends done (Task 2).

---

### Task 1: One way over land and sea

**Files:** Modify `hands/go.py`, `hands/route.py`, `hands/eyes.py` (wind), `hands/hands.py`, `quest/book.py` (ships), `player/view.py`, `player/player.py`. Create `hands/sea.py`, `scripts/watch_sea.py`, `tests/test_hands_sea.py`.

**Interfaces, produced:**
- `Sight.wind: str | None`: the heading that is refused ("north"...), None in a full calm; by the game's own `headwind`.
- `Book.ships(map_id) -> tuple[Spot, ...]`, `Book.note_ships(map_id, seen: Collection[Square], frigates: Collection[Square])`: adds those seen, strikes out a held one whose square is in `seen` without a frigate. Saved with the book. A square struck out can come back, so this is not a spot kind.
- `sea.has_ship(sight, chart, book) -> bool`: aboard, or a known frigate the party can walk to and step onto. The one answer for the hands and for `view_of(moored=...)`.
- Go finds a way by land first; only with none, by land, a known ship, sea and land again (`hands/route.py`), and says B and X where the way changes craft. From aboard, the cheapest whole way left, on whichever shore it lands.
- Whirlpool: its square and those round it are dear (a cost), unless one is the goal.
- Headwind on the next step: another heading that is as close, else the wait. Full calm: the wait, a Press("space"). The headway count runs on; no exemption.

- [ ] Failing tests, one for each line above and for the first four of the Review Focus.
- [ ] Build. Land walks press the same keys as today: `tests/test_hands_go.py` and `tests/test_hands_route.py` pass unchanged.
- [ ] The sea day in `scripts/watch_sea.py`, after `watch_dungeon.py`: from the bay to Fawn and home; from each wind; calm; fights between any two keys; the ship gone; a pirate in line; aboard with a goal on the mainland.
- [ ] Commit in small steps.

### Task 2: The digs, and what the planner knows of ships

**Files:** Create `hands/sea_jobs.py`, `tests/test_hands_dig.py`. Modify `hands/jobs.py`, `hands/eyes.py` only if a member's pieces can't be told from `Member.weapon(s)`/`armour(s)`, `quest_tree.json`, `quest/view.py`, `quest/from_game.py`, `quest/fill.py`, `quest/book.py` (spot kinds only), `quest/sim.py`, `quest_costs.json`, `player/orders.py`.

**Interfaces, produced:**
- `sea_jobs.dig(order, sight, chart) -> Next`: at the site, each living member who lacks the piece digs, one command each; Done when none lacks it; `Failed("refused")` by TRIES.
- Needs `exotic:weapon` and `exotic:armour` in place of `exotics`, each with its site (spot kinds `dig:weapon`, `dig:armour`, from `special_commands.DIGS`), one job, both saves and old books still loading.
- A dig needs a ship and the clues (`knows`), and no longer the Mark of Kings (user, 2026-12-21: as soon as it has a ship).
- The `ship` need is met by hunting. `capture`, `capture_hurt` and the two `*_sail` ways stay closed, in one place, with the reason.

- [ ] Failing tests, build, the paper game's digs brought into line, commits.

### Task 3: The rods of the depths

**Files:** Modify `player/trips.py`, `player/orders.py`, `entities/risk.py` if need be, `quest_costs.json`, `scripts/watch_dungeon.py`, `scripts/dungeon_trials.py`, tests beside them.

**Interfaces, produced:**
- The way below ground, in keys, from the hands' own route (`hands/below`), is part of what a way's trip costs the planner, in place of the flat `travel.level`, not beside it.
- With it a level-9 party by Britain picks Mines for Fire and Doom for Force.
- `touch_fire` and `touch_force` open to the planner; `touch_snake` stays in `LATER` until Task 5.
- Trials to each of the three rods and back with a level-9 party and 30 torches, with the game's real dice, and what they cost.

- [ ] Failing tests, build, trials, commits.

### Task 4: The moons and the gates

**Files:** Create `world/moons.py`, `hands/gates.py`, `tests/test_hands_gates.py`. Modify `screens/overworld.py` (reads the table from its new home, plays the same), `hands/eyes.py` (moons).

**Interfaces, produced:**
- `world/moons.py`: `phases(celestial) -> (trammel, felucca)` and how the count goes on with the turns; the game reads it from here.
- `Sight.moons: tuple[int, int]` and what else a player sees of the count.
- `gates.passages(chart, sight) -> tuple[Passage, ...]`: from which site, to which site, in how many turns it can first be taken by a party standing there after a walk of `n` turns; and whether to wait on the site or beside it.

- [ ] Failing tests over all 24 phases, checked against the real `OverworldScreen`; build; commits. Nothing calls it yet.

### Task 5: Joined: real games by ship

- [ ] Merge 1, 2 and 3. Chests on the shore from aboard; the cannon in a full calm when a monster is in line within three squares; the whole dig voyage as a trial.
- [ ] `touch_snake` by ship opens. Sea surcharges and the old autoplay's sea-fight figure in the cost table.
- [ ] Seeds 0-15 with `--level 9`, then the full suite, then 100 games.

### Task 6: Moongates in Go

- [ ] Merge 4. Go may take a gate where there is no way by land, at the cost of the wait; the Snake by gate and home; trials from all 24 phases.

### Task 7: The whole-stage review

- [ ] Every gate, count and flag listed; the README; the hand-off.
