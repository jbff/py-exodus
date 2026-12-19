# AP2 stage 4: dungeons, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a party that eats for its trips, weighs risk, and can do in a dungeon anything a later goal needs, first used for the Mark of Kings and raids.

**Architecture:** the planner/hands split of stages 1-3: lessons go into `assets/data/quest_tree.json` (needs, ways, packs, lines) and the cost table; the planner (`py_exodus/quest/`) decides and names no node; the hands (`py_exodus/hands/`) look, press and fail with true reasons; `py_exodus/player/` joins them. Rounds 1-2 change surface play; Task D writes the dungeon hands' design on paper in parallel; Tasks 3+ are planned from it.

**Tech Stack:** Python 3, pygame-ce, pytest; real games through `scripts/watch_ap2.py`, town/dungeon days through `scripts/watch_hands.py`.

**Spec:** `docs/superpowers/specs/2026-12-19-ap2-stage-4-dungeons-design.md` (and the AP2 specs `2026-12-16-autoplay-2-design.md`, `2026-12-16-autoplay-2-hands-design.md`).

## Global Constraints

- Every rule in `.superpowers/sdd/2026-12-17-stage-3-the-opening/constraints.md` holds; it is copied to the stage-4 SDD folder as the first act of execution.
- No gate, counter, tracker or loop-breaker that stops two of our parts undoing each other; if one seems the only way, stop and ask the user.
- One value, one place: look each value up in `docs/analysis/ap2-every-value-has-one-place.md`; add every new home there; `tests/test_one_place.py` passes.
- Pick a member by a score from the game's own numbers, never by class.
- The hands decide nothing; the planner decides.
- No shooter emergency; shots are a route cost; no pass in a shot's reach, and none without a named end.
- Food is packed only for outings that leave a town a while, never for a shop errand.
- At most two counts in the hands (the order's tries, Go's headway).
- No file over 400 lines (tests and `quest/sim.py` excepted); `quest/planner.py` at most 520.
- AP1 (`py_exodus/autoplay/`) is never edited; read only for facts, never its code.
- Tests and batches set `PY_EXODUS_SAVE_DIR` to a temp folder; tests only of situations the game can produce.
- Commits name their files, carry no attribution lines; push only on the full suite's exit code 0, by the controller.
- Batches run from a `git archive` snapshot with `PYTHONPATH` set to it; one 100-game batch at a time; the user is told when one starts.
- Fix what is stupidly broken; never chase a win-rate dip.

## Review Focus

- A party with almost no gold and food low: it must earn before it starves, never spend its last gold on food it cannot outlive (Task 1's test: the seeds 9 and 25 situation).
- A starving party beside an unopened chest with nobody above 85 HP: it opens the chest (Task 2's test).
- A grocer trip packed for an outing while gold is reserved for another errand: the reservation holds (Task 1's test).
- An outing whose food runs out before its end because the outing ran long: the planner's next look must catch it as starving, not the hands (Task 1's test).
- A dungeon with a party in the dark and no torches: leave, never pass (Task D names it in the dungeon day).

---

### Task 1: Food for the trip

**Files:**
- Modify: `assets/data/quest_tree.json` (food packs and lines), `py_exodus/quest/planner.py` (only if the amount rule needs it), `py_exodus/quest/view.py` (measures), `assets/data/quest_costs.json` / `scripts/quest_costs.py` (an outing's steps if read for food)
- Test: `tests/test_quest_planner.py`, `tests/test_quest_tree.py`, `tests/test_hands_town.py` as they apply

**Interfaces:**
- Consumes: the planner's grocer amount rule (`_stocked`, 129369b..55faf7d), `entities/upkeep.rations_to_buy`, `Errand.reserved`.
- Produces: an outing's food pack sized by the outing's length (steps × the party's eating rate, one home), read by every outing way (hunt, raid, raid_short and later dungeon ways).

- [ ] **Step 1: Find the cause first.** Run seeds 9 and 25 at f222fd8 headless from a snapshot; trace food, gold and errands; write in the round report what makes the spiral (why hunts are dropped, what the grocer buys and when). No code before this.
- [ ] **Step 2: Write the failing tests**: `test_an_outing_packs_food_for_its_length` (a hunt's pack asks the food its estimated steps eat, for all the living); `test_no_last_gold_on_food_past_the_outing` (poor party, food enough for the outing: the grocer is not visited); `test_a_reserved_errand_keeps_its_gold_through_a_food_pack` (Review Focus); `test_an_outing_that_runs_long_starves_into_the_emergency` (the planner sees starving on its next look).
- [ ] **Step 3: Run them**: `PY_EXODUS_SAVE_DIR=$(mktemp -d) .venv/bin/python -m pytest tests/test_quest_planner.py -k "food or outing or reserved" -v`, expected FAIL.
- [ ] **Step 4: Build it in the tree first**: the food an outing packs is a line computed from the way's steps; one home for the eating rate (the game's `FOOD_TENTHS_PER_RATION` and the party size).
- [ ] **Step 5: Run the tests**, expected PASS; then seeds 0-15, 9, 25.
- [ ] **Step 6: Commit** each piece by name.
- [ ] **Step 7: Controller**: 100 real games (seeds 0-99) against f222fd8 (98/2/0); trace the lost; review (sonnet); full suite; push.

### Task 1b: The monster wall (user, 2026-12-20: option a, with b's fix)

The game keeps 32 monsters until they die and spawns only into free slots; monsters stuck at water or mountains away from the hunt fill the slots, and by about turn 9,000 nothing comes (Task 1's trace, seeds 9 and 25). The game's spawning stays as the original's.

**Files:**
- Modify: `py_exodus/world/grounds.py` (the hunting round), `py_exodus/hands/field_jobs.py` (the hunt walks the round), the tree/notebook if the round's spots live there
- Test: `tests/test_hands_field.py`, `tests/test_grounds.py` (or where grounds are tested)

- [ ] **Step 1: Failing tests**: `test_the_hunting_round_links_towns_across_the_landmass` (Britain's round reaches where Task 1's trace found monsters stuck, the south coast y 56-59, within the landmass); `test_every_ground_has_a_way` (no ground with a spot like (30, 2) that is "no way"); `test_a_hunt_on_a_full_board_meets_stuck_monsters` (32 slots full of stuck land monsters on the party's landmass: the hunt fights within its estimate).
- [ ] **Step 2: Run**, expected FAIL.
- [ ] **Step 3: Build**: the round is map data, read from the game's maps; no memory of monsters, no gate or counter. The planner's hunt cost reads the round's length.
- [ ] **Step 4: Run**, expected PASS; seeds 9 and 25 with the wall measured (monsters killed after turn 9,000); seeds 0-15.
- [ ] **Step 5: Commit**; controller: 100 games, trace, review, suite, push.

### Task 2: Risk in the costs

**Files:**
- Modify: `assets/data/quest_tree.json` (`bomb_proof` and the chest ways), `py_exodus/quest/planner.py` or `py_exodus/quest/costs.py` (risk as a cost), `py_exodus/quest/from_game.py` (measures)
- Test: `tests/test_quest_planner.py`, `tests/test_quest_view.py`

**Interfaces:**
- Consumes: `world/shots.SURFACE_MOST`, `world/chests.TRAPPED`/`TRAPS`/`BOMB` (the bomb's chance, from the game), `entities/upkeep.fee` (a member's death).
- Produces: a risk cost on a way (chance × what it loses: a raising's price for a member, the game for a wipe), used by Task 3+ for raids.

- [ ] **Step 1: Write the failing tests**: `test_a_starving_party_opens_a_chest_by_hand_though_hurt` (Review Focus; the sure starvation outweighs the bomb's chance); `test_a_fed_hurt_party_leaves_the_chest` (no need, the bomb's chance not worth it); `test_a_chest_gold_needed_by_a_danger_is_not_left` (the user's chest refinement).
- [ ] **Step 2: Run them**, expected FAIL.
- [ ] **Step 3: Build**: `bomb_proof` becomes a weighed risk: the chance of each trap from the game's own odds, what it would take, against the need's own cost of not being met. No class names, no node named in the planner.
- [ ] **Step 4: Run the tests**, expected PASS; seeds 0-15 and the starving-by-chests seed (1080 at 3515368's state if it still shows it).
- [ ] **Step 5: Commit**.
- [ ] **Step 6: Controller**: 100 real games against Task 1's; trace; review; suite; push.

### Task D: The dungeon hands, on paper (parallel to Tasks 1-2; Fable; no code)

**Files:**
- Create: `docs/superpowers/specs/2026-12-2x-ap2-dungeon-hands-design.md`
- Read only: `py_exodus/screens/dungeon_screen.py`, `py_exodus/world/dungeon.py`, `py_exodus/world/map.py`, `py_exodus/quest/fill.py`, `assets/data/quest_tree.json` (the dungeon ways), the AP2 hands spec; AP1's `autoplay/dungeon_raid.py`, `dungeon_knowledge.py`, `nav.py` for facts only.

**Interfaces:**
- Produces: the design Tasks 3+ are planned from: the dungeon eyes (what a player sees in the first-person view, and what they record for stage 7), the walk (levels, ladders, turning, doors, fixed hazards), each job (ignite, klimb/descend, peer, fight, get a chest, drink, touch a rod, leave) with its true failure reasons, the dungeon day's trial list, and a facts list from AP1 (what, why, measured how; anything tangled flagged "needs user").

- [ ] **Step 1: Write the design** under the hands spec's rules and the constraints above; every count named, and none beyond the two.
- [ ] **Step 2: Controller**: a builder check; the user approves; then Tasks 3+ are written as their own plan.

### Tasks 3 and on: to be planned from Task D

The dungeon hands, the dungeon day, the ways switched on (raid, search, touch, drink; `player/orders.py` CLOSED), real games through the Mark of Kings, and the stage's whole review with its list of gates, counters and flags. Planned when Task D is approved, as `docs/superpowers/plans/2026-12-2x-ap2-stage-4b-dungeon-hands.md`.
