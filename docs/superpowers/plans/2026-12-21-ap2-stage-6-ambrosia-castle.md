# AP2 stage 6: Ambrosia and the Castle of Death, implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the first whole game: a party finds the whirlpool, buys its stats and finds the Cards on Ambrosia, enters the Castle of Death and wins.

**Architecture:** the planner decides the trip, one job carries it out, and Go alone finds the way: it wins a ship from a pirate only when there is no other way. Tasks 1 to 5 are built at once, each in its own worktree; Task 6 joins them and opens the ways in the tree.

**Tech Stack:** Python 3, pygame-ce, pytest; `scripts/watch_ap2.py`, and a new `scripts/watch_ambrosia.py` and `scripts/watch_castle.py`.

**Spec:** `docs/superpowers/specs/2026-12-21-ap2-stage-6-ambrosia-castle-design.md` (approved 2026-12-21).

## Global Constraints

- The standing rules of the project hold, newest ruling first: no gate, counter, tracker, emergency or signal that is not in the spec (stop and report NEEDS USER); one value, one home; members are picked by score, never class; monsters are not steered or predicted.
- The planner decides, the hands carry out. Hands import only `Spot` and `Book` from `quest`; `quest` never imports `py_exodus.world`. `py_exodus/autoplay/` is not edited: it goes on reading the five numbers of `entities/stat_targets.py`, whose names and values stay.
- The hands' limit in lines is an alarm, and stands in the spec's section 10; `quest/planner.py` (518) and `quest/view.py` (399) do not grow; every other file under 400, `quest/sim.py` excepted.
- The game's own code is the authority on every key, question, square and log line. The spec's `file:line` references are where to look, not a substitute for looking.
- Two counts only: `hands/go.NO_HEADWAY` and `hands/order.TRIES`.
- Never a pass in a shot's reach, but where Go already allows it (a calm; a gate with no safe square near).
- No offering above what the member is short: the game keeps the rest.
- Commits have no attribution lines. No pushes, merges or tags by an agent.
- CPU: 8 workers in total for the whole project. An agent runs only named test files, in one process, through the wrapper it is given; never the full suite, never a batch.
- No test depends on the clock, the machine's load or another test.

## Review Focus

- The party is on Ambrosia with no ship and someone is dead or poisoned: the next errand on Sosaria wins a ship and goes home (Task 2).
- A pirate the notebook has is not where it was, or was sunk: struck out once its square is seen empty, and the next one is tried; with none left the walk fails "no way" (Task 2).
- A Card held only by the dead: it does not count, and a living member searches again (Task 3).
- The bearer of the Mark of the Snake is dead: no yell is tried, the walk ends "no way", not a loop at the serpent (Task 4).
- The whirlpool drifts out of sight as the ship nears it: the search goes on from the nearest waypoint, not from the first (Task 5).

---

### Task 1: The surface the party is on, and the doors of Ambrosia

**Files:** Modify `hands/fire.py`, `hands/field_jobs.py`, `hands/order.py`, `hands/chart.py`, `quest/tree.py` (one line). Create `scripts/watch_ambrosia.py`, `tests/test_hands_ambrosia.py`.

**Interfaces, produced:**
- What reads the surface (shots, the hunt's attack, `step_out`, the rest) uses `sight.map_id`, not `SOSARIA`. The hunting circuits, the towns' gates, the digs and the moongates stay Sosaria's.
- `Chart.ways_in(AMBROSIA)`: the whirlpool's square of Sosaria is not a fixed door, so it is empty; `Chart.ways_out(AMBROSIA) -> tuple[Square, ...]`: the way out, read from the game's own data (`world/portal_entry.py`), not written again.
- `order.enter(...)` from Ambrosia to any place of Sosaria walks to that way out; a walk the game ends by carrying the party off is done, as one a castle's gate ends (`Go._taken_away`).
- A rest on Ambrosia is priced at a quarter pace, by the same rule as indoors.
- `scripts/watch_ambrosia.py --job home|shrine:<stat>|cards|stats --seeds A-B [--ship] [--headless]`: a level-9 party with both Exotics, 8 keys and 9,000 gold set down at the landing; `--ship` puts a frigate in the pond. Shaped after `scripts/watch_sea.py`.

- [ ] Failing tests: `test_a_shot_is_seen_on_ambrosia`, `test_the_way_home_from_ambrosia_is_by_the_way_out` (aboard, an order for a healer in Sosaria ends on Sosaria), `test_a_rest_on_ambrosia_takes_four_times_the_turns`, `test_step_out_on_ambrosia`.
- [ ] Build; `tests/test_hands_field.py`, `test_hands_go.py`, `test_hands_sea.py`, `test_quest_tree.py` pass unchanged.
- [ ] `watch_ambrosia.py --job home --ship`, seeds 0-9: ten of ten home.
- [ ] Commit.

### Task 2: The pirate as a door that opens by a fight

**Files:** Modify `hands/route.py`, `hands/go.py`, `hands/hands.py`, `quest/book.py`, `quest/fill.py`, `hands/sea.py`. Test: `tests/test_hands_pirate.py`.

**Interfaces, produced:**
- `Book.pirates(map_id) -> tuple[Spot, ...]` and `Book.note_pirates(map_id, seen, pirates)`: as `ships`/`note_ships`, saved with the book, and a book without them loads. The walkthrough's are filled from the game's own table of Ambrosia's monsters. Nothing is kept for Sosaria, where they move.
- `Go.pirates: frozenset[Square]`, set by `Hands._walk` as `ships` is. With no way by land, by a known ship or by a gate, the route may go to a square beside one of them on foot and on from its square as from a ship's. Its price is one rank, `route.PIRATE`, dearer than any way with a known ship and cheaper than no way, defined beside `route.DOOR`.
- Beside it, Go says the attack (`Do("a", (("attack:direction", key),))`). After the fight the frigate is a known ship and the route goes aboard by the present rules.
- A pirate in sight is aimed at where it is; one not in sight, where the notebook has it.

- [ ] Failing tests, one for each line above and the first two of the Review Focus; also `test_on_sosaria_no_pirate_is_gone_to` and `test_a_shrine_on_foot_needs_no_pirate`.
- [ ] Build. Walks on Sosaria press the same keys as today: `tests/test_hands_go.py`, `test_hands_route.py`, `test_hands_sea.py`, `test_hands_gates.py` pass unchanged.
- [ ] From the landing with no ship, by a script in the scratch directory: the way out is reached aboard, seeds 0-9; and the shrine at (6,6), which needs the north bay's ship.
- [ ] Commit.

### Task 3: The visit to Ambrosia, and the stat targets' one home

**Files:** Create `hands/ambrosia_jobs.py`, `tests/test_hands_shrines.py`, `tests/test_stat_targets.py`. Modify `entities/stat_targets.py`, `quest/from_game.py`, `hands/eyes.py`, `hands/jobs.py`.

**Interfaces, produced:**
- `stat_targets.targets(party: Sequence[Character]) -> list[dict[str, int]]`: by member, stat to wanted, capped by the race; and `stat_targets.BUYING_ORDER = ("wisdom", "intelligence", "dexterity", "strength")`. The rules of the spec's 3.4: the fighters' pair by `can_ready` of a +2 weapon; a stat that gives magic point for point (`mp_max_parts`) to the cap with the casters' pair; with no such Wisdom in the party, the one whose Wisdom gives most buys it to what ALCORT costs, read from the spell table. No `Profession` is named.
- `from_game.stats_short(party) -> list[dict[str, int]]` reads it; `_targets`, `_MELEE`, `_DEX_SECOND`, `_HYBRIDS` go. A Card counts as held only with a living member.
- `eyes.Member.cards: frozenset[str]` and `eyes.Member.short: Mapping[str, int]`.
- `ambrosia_jobs.visit(order, sight, chart) -> Next`, on Ambrosia: the shrines are those the chart shows, which is which by the game's own table. For `order.need == "stats"`, in the buying order while gold is left; for a Card, the nearest first. At a shrine every living member without its Card searches, one command each; then on a stats trip the gold is joined (`shops.join_gold`) to the living member furthest short of that stat, who enters and offers `min(short, gold // 100, 9)` hundreds until nobody is short or the gold is gone. A shrine with no way is passed over. Done when nothing is left that it can do; `Failed` with the last reason if it did nothing.
- `JOBS["ambrosia"]`: `visit` for now; on Sosaria it returns `Failed("not built")` until Task 6. The way in the tree stays closed.

- [ ] Failing tests: `test_the_standard_partys_targets_are_as_they_were` (Thief 55/60, Fighter 66/74, Cleric 55/40/Wis 99, Wizard 25/40/Int 99; 443 points short in all at the start), each row of the spec's table, `test_no_offering_above_what_is_short`, `test_a_card_held_by_the_dead_does_not_count`, `test_every_living_member_searches`, `test_magic_first`, `test_a_shrine_with_no_way_is_passed_over`.
- [ ] Build. `tests/test_quest_view.py`, `test_quest_planner.py`, `test_hands_eyes.py`, `test_player_wall.py`, `test_quest_wall.py` pass.
- [ ] A party set beside each shrine in turn, with a ship where one is needed: Cards and points as the test expects.
- [ ] Commit.

### Task 4: The serpent and the Castle

**Files:** Create `hands/castle_jobs.py`, `tests/test_hands_castle.py`, `scripts/watch_castle.py`. Modify `hands/chart.py` and `hands/route.py` (what ground is open), `hands/go.py` (the yell), `hands/eyes.py`, `hands/jobs.py`, `quest/from_game.py` (`win`, `at_castle`).

**Interfaces, produced:**
- A force field is open ground when every member, the dead too, has the Mark of Force; lava is a plain step when every living one has the Mark of Fire; otherwise both as today. Read from `Sight.members`.
- The yell is a step of a route by ship, as B and X are: from a serpent's square to the one the game carries the party to, both ways, only with a living member who has the Mark of the Snake. Go says it as a `Do`; the word is the game's.
- `castle_jobs.set_out(order, sight, chart) -> Next`: into the castle by `order.enter`; Done inside.
- `castle_jobs.insert_cards(order, sight, chart) -> Next`, job `enter_castle`: the first panel not yet done, by the picture, walked onto, and its Card inserted by a living member who holds it. The panels and their order are the game's table in `screens/final.py`, read, not copied. A death stops nothing. Then the ending's keys, to `sight.over`.
- `done:at_castle` holds inside the Castle of Death, `done:win` when the game says Exodus has fallen.
- `scripts/watch_castle.py --seeds A-B [--stats start|bought] [--dead N] [--headless]`: a level-25 party aboard south of the serpent, with everything; prints HP lost by fights and by the ball, turns, magic left, deaths, and whether it won.

- [ ] Failing tests: the field and the lava with and without the Marks, the yell both ways, `test_no_yell_with_the_snakes_bearer_dead`, the panels in order, a Card's holder dead with another living one, `test_the_ball_does_not_stop_the_walk`.
- [ ] Build; `tests/test_hands_go.py`, `test_hands_route.py`, `test_hands_sea.py` pass unchanged.
- [ ] The Castle day, seeds 0-19, bought stats, then starting stats: the table of what it costs goes in the report.
- [ ] Commit.

### Task 5: Finding the whirlpool

**Files:** Modify `world/grounds.py` (the loop as data), `hands/field_jobs.py` (the circuit walk shared), `hands/sea_jobs.py`. Test: `tests/test_hands_whirlpool.py`.

**Interfaces, produced:**
- `grounds.WHIRLPOOL_LOOP`: eight waypoints on the column x = 2 and the row y = 62, in the same type as the hunting circuits, but not one of them.
- The hunt's `_leg` becomes one function both use, with no change to the hunt's keys. The loop is begun at its nearest waypoint.
- `sea_jobs.to_the_whirlpool(order, sight, chart) -> Next`: `Done()` on Ambrosia; the whirlpool in sight: `Walk(SOSARIA, (its square,))`; else the leg to the next waypoint. With no ship or no way: `Failed`, as any errand. It ends in no other way.

- [ ] Failing tests: seen, it is sailed at, and followed as it drifts; not seen, the next waypoint; lost again, the nearest waypoint; taken by it, `Done`; no ship, `Failed("no way")`; `test_every_waypoint_and_leg_is_open_sea`.
- [ ] Build; `tests/test_hands_field.py`, `test_hands_sea.py` pass unchanged.
- [ ] Trials: 40 searches from Britain's bay in the real game, whirlpool wherever a long drift left it: median and 9 in 10, against the spec's 157 and 759.
- [ ] Commit.

### Task 6: Joined: the tree opens

**Files:** Modify `assets/data/quest_tree.json`, `quest_costs.json`, `hands/jobs.py`, `hands/ambrosia_jobs.py`, `player/trips.py`, `player/orders.py`, `quest/sim.py`, `docs/tinkering.md`, tests beside them.

- [ ] Merge 1 to 5. `JOBS["ambrosia"]` on Sosaria is `to_the_whirlpool`, on Ambrosia `visit`.
- [ ] The tree, as the spec's section 4: `ambrosia_stats`, `ambrosia_cards`, `set_out`, `enter_castle` open; HP at the `fit` line before Ambrosia; food as `trip`, `ambrosia_food` out; full HP and magic packed by `set_out`, not `enter_castle`; "about to die" in the Castle met by casting; the five closed ship nodes and the need `passage` out.
- [ ] The paper game plays the same tree: `tests/test_quest_sim.py`, `test_quest_planner.py`, `test_quest_tree.py`, `test_quest_stuck.py`.
- [ ] `watch_ambrosia.py --job stats` and `--job cards`, seeds 0-9, with no ship: the trip and home again.
- [ ] Two whole games, seeds 0 and 1; what is stupid is fixed; then 16. The full suite.

### Task 7: The whole-stage review

- [ ] A fresh reviewer on the whole diff: every gate, count and flag listed; the hands' lines, and what can be given back.
- [ ] Measured costs in place of the old autoplay's; the README's note on the branch; the hand-off.
