# AP2 stage 4b: the dungeon hands, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the hands can do in a dungeon anything a later goal needs, and the planner sends parties in for the Mark of Kings and raids.

**Architecture:** the dungeon parts join the surface hands without changing their shape: eyes that also read a dungeon, a map in the head that also holds levels, Go over square, level and facing, and seven jobs. The planner gains data only (ways, a depth field, `top_levels`), and `player/orders.CLOSED` opens. Runs after Tasks 1, 1b and 2 of `2026-12-19-ap2-stage-4-dungeons.md`.

**Tech Stack:** Python 3, pygame-ce, pytest; `scripts/watch_hands.py` (the dungeon day), `scripts/watch_ap2.py` (real games).

**Spec:** `docs/superpowers/specs/2026-12-20-ap2-dungeon-hands-design.md` (approved 2026-12-20, with the controller's calls at its end), under `docs/superpowers/specs/2026-12-19-ap2-stage-4-dungeons-design.md`.

## Global Constraints

- Every rule of the stage 4 plan's Global Constraints holds (constraints.md in `.superpowers/sdd/2026-12-19-stage-4-dungeons/`).
- The user's rename (2026-12-20): `search_dungeon` → `explore_dungeon`, `search_depths` → `explore_depths`, the spot `unsearched` → `unexplored`, everywhere (tree, code, tests, docs, the design). "Search" stays the game's command only.
- Two counts in a dungeon as everywhere: `hands/go.NO_HEADWAY` and `hands/order.TRIES`. A place that seems to need a third: stop, NEEDS USER.
- The hands stay within 3,000 lines in all (2,065 today), each file under 400.
- The game's own code is the authority on every key, question and log line (`screens/dungeon_screen.py`, `world/dungeon.py`, `world/map.py`).
- Every value named in the design's "Values and their homes" table gets exactly that home; the one-place doc is updated.
- Anything that makes no sense is reported under "Makes no sense" (user, 2026-12-19).

## Review Focus

- Dark and no torch anywhere below ground: `leave` walks out, never a pass, never I (Task 5's test; day trial 8).
- A fight between any two keys of any dungeon job: the job goes on from where the party stands and ends done or with a true reason (Task 5's test; day trial 24).
- A bad fountain on the route: its question is closed, nobody drinks (Task 5's test; trial 12).
- A member whom the rod would kill: not touched, "too hurt" once only they are left (Task 5's test; trial 5).
- An order for a place outside while the party is below ground: it walks out first (Task 5's test; trial 23).

---

### Task 3: Dungeon eyes, the levels in the head, the rename

**Files:**
- Modify: `py_exodus/hands/eyes.py` (dungeon fields), `py_exodus/hands/chart.py` (or a new `py_exodus/hands/levels.py`, the builder's choice), `py_exodus/world/dungeon.py` (names: the rod's 50, gremlins' 100; one in-view function beside `DungeonCamera`; a turn clock on `DungeonState` no rule reads), the Marks' order moved from `quest/from_game.MARK_SLOTS` to the game's side (with the character), the rename across the tree and code
- Test: `tests/test_hands_eyes.py`, a new `tests/test_hands_levels.py`, `tests/test_dungeon.py` (every down ladder lands on an up ladder)

**Interfaces:**
- Produces: the picture's dungeon fields (level, facing, x, y, lit, underfoot, in view, log lines, the dungeon clock); the levels in the head: `may_step`, `is_door`, `ladder` (up/down/none), `step_cost`, `way_out` for (dungeon, level, x, y); reset of a visit's changes on going in.

- [ ] **Step 1: Failing tests**: `test_picture_in_a_dungeon_lit` and `..._dark` (Perinian, map 14: the fields of design section 4 at a set square and facing); `test_the_log_lines_are_read` (each line of section 4's list); `test_levels_filled_from_the_maps_in_walkthrough`; `test_going_in_puts_back_a_visit` (chest taken, trap sprung: back on entry); `test_every_down_ladder_lands_on_an_up_ladder`; `test_no_search_dungeon_left` (no `search_dungeon`, `search_depths`, `unsearched` in tree or code).
- [ ] **Step 2: Run**: `PY_EXODUS_SAVE_DIR=$(mktemp -d) .venv/bin/python -m pytest tests/test_hands_eyes.py tests/test_hands_levels.py tests/test_dungeon.py -v`, expected FAIL.
- [ ] **Step 3: Build**, names first in the game, then the eyes and the levels. Notes for stage 7 are written by the note-taking part only, never by a job.
- [ ] **Step 4: Run**, expected PASS; the hands' tests all pass; seeds 0-3 play key for key as before (nothing goes below ground yet).
- [ ] **Step 5: Commit** each piece by name.

### Task 4: The dungeon walk

**Files:**
- Modify: `py_exodus/hands/go.py`, `py_exodus/hands/route.py` (place = square, level, facing; step = forward, back, turn, K, D), a dungeon route file if `route.py` would pass 400 (builder's choice), `py_exodus/hands/fire.py` (the HP-to-steps rate made reachable for traps: one rate, one home)
- Test: `tests/test_hands_go.py`, `tests/test_hands_route.py`

**Interfaces:**
- Consumes: Task 3's levels.
- Produces: Go walks to a (dungeon, level, x, y) goal and to the way out; going in (walk to the door, E) and out (way out, K) shared by every job, as `order.enter` is.

- [ ] **Step 1: Failing tests**: `test_no_turn_planned_on_a_door`; `test_ladders_join_levels`; `test_a_trap_costs_and_is_never_a_wall` (the only way crosses one: the route goes through); `test_gremlins_round_when_cheaper_through_when_not`; `test_a_wind_costs_eight_turns_once_a_stretch`; `test_headway_reads_the_dungeon_clock` (a fight costs no headway); `test_invalid_move_marks_a_wall_and_routes_again`; `test_an_outside_goal_walks_out_first`.
- [ ] **Step 2: Run**, expected FAIL.
- [ ] **Step 3: Build.** The walk never lights a torch and never waits; the dark is not its business.
- [ ] **Step 4: Run**, expected PASS; the surface Go tests unchanged.
- [ ] **Step 5: Commit**.

### Task 5: The jobs

**Files:**
- Create: `py_exodus/hands/dungeon_jobs.py`
- Modify: `py_exodus/hands/jobs.py` (the list), `py_exodus/hands/answers.py` ("strange wind", "no torch", "no gem", "too hurt"), `py_exodus/hands/field_jobs.py` (chest jobs below ground: the chest underfoot; the `chest` reading not Sosaria-only), `py_exodus/hands/order.py` (the depth field)
- Test: a new `tests/test_hands_dungeon.py`

**Interfaces:**
- Consumes: Tasks 3-4.
- Produces: jobs `ignite`, `peer`, `touch`, `drink`, `raid`, `explore_dungeon`, `leave`, each with design section 7's Done and failures; the raid's and the exploration's memory (squares stood on, the walk's route and headway) kept within one visit, fresh on a new visit.

- [ ] **Step 1: Failing tests**, one per row of section 7 and one per Review Focus line: `test_ignite_lights_from_who_holds_most`, `test_ignite_on_a_wind_fails`, `test_ignite_no_torch_fails`, `test_peer_notes_the_plan`, `test_peer_no_gem`, `test_touch_marks_each_who_lives_through_it`, `test_touch_too_hurt`, `test_drink_only_at_the_orders_fountain`, `test_a_bad_fountain_is_closed`, `test_raid_stands_on_each_chest_square_then_out`, `test_raid_cut_short_starts_fresh_at_the_door`, `test_explore_sees_what_it_can_reach`, `test_leave_in_the_dark_without_a_torch_never_passes`, `test_a_fight_mid_job_goes_on`, `test_an_outside_order_walks_out_first`.
- [ ] **Step 2: Run**, expected FAIL.
- [ ] **Step 3: Build.** Whose torch, gem or turn by numbers the eyes have, never by class.
- [ ] **Step 4: Run**, expected PASS; hands under 3,000 lines (`wc -l py_exodus/hands/*.py`).
- [ ] **Step 5: Commit**.

### Task 6: The planner's side (data first)

**Files:**
- Modify: `assets/data/quest_tree.json` (`no_light` → `["light_torch", "leave"]`; new way `light_torch`; line `top_levels` 3; a depth on `raid`, `raid_short`, `explore_dungeon`, `explore_depths`; `touch_kings`'s pack: each living member above the rod's hurt, torches by the walk, not ten), `py_exodus/quest/tree.py` (the depth field), `py_exodus/quest/sim.py` and `quest/book.py` (read `top_levels`), `py_exodus/entities/risk.py` and `py_exodus/player/view.py` (the trap's toll, `risk.trap`, by the bomb of the level the party is on; `bomb_proof` is gone since stage 4's Task 2), `assets/data/quest_costs.json` / `scripts/quest_costs.py` (`light_torch`; Mark trip and fountain costs re-measured when the jobs run), `py_exodus/player/view.py` (signals `dark`, `chest` below ground), `py_exodus/player/orders.py` (CLOSED loses `raid`, `explore_dungeon`, `touch`, `drink`, `leave`; the depth into the order)
- Test: `tests/test_quest_tree.py`, `tests/test_quest_planner.py`, `tests/test_player_orders.py` (or where orders are tested)

**Interfaces:**
- Consumes: Task 5's jobs.
- Produces: the planner choosing the Mark of Kings (Perinian, rod at (15, 11) level 1, door (56, 6)) and raids at a level-5 party; `rest` never chosen below ground except the chest spell's wait.

- [ ] **Step 1: Failing tests**: `test_dark_with_a_torch_lights`, `test_dark_without_one_leaves`; `test_top_levels_has_one_home`; `test_the_raid_carries_its_depth_into_the_order`; `test_kings_picked_cheapest_at_perinian`; `test_touch_pack_heals_above_the_rod`; `test_the_trap_toll_reads_the_party_s_level`; `test_rest_below_ground_walks_out_first`; `test_closed_lost_the_dungeon_ways`.
- [ ] **Step 2: Run**, expected FAIL.
- [ ] **Step 3: Build**, tree first; the planner names no node, stays within 520 lines.
- [ ] **Step 4: Run**, expected PASS; seeds 0-3.
- [ ] **Step 5: Commit**.

### Task 7: The dungeon day

**Files:**
- Modify: `scripts/watch_hands.py` (a dungeon day beside the town day; split to a new file if it would pass 400 lines)
- Test: `tests/test_hands_day.py`

- [ ] **Step 1: Write the 24 trials** of design section 9 as written, every start one the game can produce (walked there), `PY_EXODUS_SAVE_DIR` a temp folder; trial 24 throws fights in at random between keys.
- [ ] **Step 2: Run the day**; every trial ends as its row says. A trial that ends otherwise is a bug in Tasks 3-6, fixed there with a test, never in the trial.
- [ ] **Step 3: A test** that the day's trial list matches the design's (count and names).
- [ ] **Step 4: Commit**.

### Task 8: Real games, the README, the stage's review (controller)

- [ ] **Step 1:** 100 real games (seeds 0-99) from a snapshot; tell the user when it starts. Count Marks of Kings taken, raids made, the dark left, deaths below ground. Trace the lost; fix the stupid, never chase a dip.
- [ ] **Step 2:** the whole stage reviewed (strongest model): every gate, counter and flag listed for the user (list B's way), the one-place doc checked.
- [ ] **Step 3:** README's "where it stands" note: stage 4 done, what it does, next stage. Memory `ap2-handoff` updated.
- [ ] **Step 4:** full suite, exit code 0; push.
