# Dungeon-raid gold strategy: handoff for a future agent (2026-12-06)

Nothing in this doc is built yet. No code was changed for it. The analysis
scripts live in the session scratch dir (see "Scripts" at the end); copy them
into the repo if you want them kept.

## 1. Goal (user request)

Add an autoplay option, e.g. `--gold-strategy {town,dungeon}` (the user is open
to a better name and option list, e.g. `--raid-strategy {death-gulch,dungeon}`),
that swaps a **dungeon raid** in for the **Death Gulch (DG) raid** as the way the
party gets gold (and XP). The user wants it tiered:

- **pre-first-Ambrosia:** shallow, e.g. Dardin `z<=2`;
- **mid-game** (after one Ambrosia trip, has ALCORT, working toward the next
  stats goal, still needs XP);
- **later game** (levels 15+, still levelling).

The user will let the agent optimise the triggers and the specific
dungeons/levels per tier against the gold needs, the stats strategy and the
planned Ambrosia trips. Keep the existing DG behaviour as the default until the
new mode is batch-validated. The user also likes it because dungeon crawls are
more interesting to watch than DG raids, and they give lots of XP.

Light is out of scope for the simulation ("assume plenty of light sources"),
but the real feature must budget torches (see section 6).

## 2. Dungeon map analysis

Dungeons are maps 14-20 (`assets/xml/maps.xml`, 16x16x8 levels). Entry is
`(1, 1, 0)`; `K` climbs up, `D` climbs down. In `_execute_move`
(`py_exodus/world/dungeon.py`) only `WALL` and `FIELD_ENERGY` block movement:
doors, locked doors and secret doors all pass, so **no keys are needed**.
Encounters: `_encounter_roll` fires with chance (2+z)/(130+z) per empty tile,
monster `min(rand(0..z+1), 6)` into Orc..Balron, and every fight leaves a chest
on the party's tile. Fixture tiles (fountains, marks, winds) never roll.

BFS from `(1,1,0)` with steps counted as tiles/ladders. "Safe" means avoiding
`PIT_TRAP`, `WIND_TRAP`, `GREMLINS`, poison/acid fountains and poison/fire fields.

| Dungeon (id) | total chests | safe-reachable | notes |
|---|---:|---:|---|
| Dardin's Pit (15) | 113 | **88** | z1: 5 (31-51 steps); z2: **17** (32-56) with a Heal fountain at (13,13) 34 steps in; z3: 13 (59-75); z4: 6 with Heal (13,13) and Cure (7,7); z5: **28** (81-91); z6: **19** (72-88); z7's 18 are behind hazards. |
| Mines of Morinia (16) | 127 | 24 | z7: **24 chests in 30-51 steps**, a direct shaft; the other levels' chests are gated by hazards. |
| Snake (19) | 53 | 25 | z0: **18** chests in 16-30 steps with a Cure fountain 4 steps in; z3: 7. |
| Fire (17) | 69 | 29 | deep walk, few chests (z7: 10 at 166-172 steps). |
| Time (20) | 116 | 26 | the big z2 (34) and z4 (24) caches are behind hazards; z6: 22 at 131-158 steps. |
| Doom (18) | 81 | 17 | the 54 chests on z7 are behind hazards. |
| Perinian (14) | 114 | 5 | z2-z7 are behind hazards. |

Per-level chest counts (all, not only safe) came from a tile census: e.g.
Dardin z0..z7 = 2/9/17/14/6/28/19/18; Mines = 6/10/0/25/32/21/9/24.

## 3. Simulation results

Method: 30 seeds per scenario; the real `StateMachine` + `DungeonScreen` +
`CombatScreen` + `choose_auto_combat_action`; canonical Thief (Bobbit) / Fighter
(Human) / Cleric (Fuzzy) / Wizard (Elf) party with Exotic weapon and armour.
Mid-game party: level 9, primary ~80-85, secondary ~45 (capped by race). Late
party: level 15, race-max stats. The crawl bot walks a hazard-avoiding BFS,
drinks Cure when poisoned and Heal when someone is under 65% HP, opens chests
with the highest-DEX member, and aborts to the exit when anyone dies or total HP
falls under 30%. Light was forced on.

| Scenario | wipes | aborts | steps | fights | chests | fountain drinks | gold | XP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L9 Snake z0 | 0/30 | 0 | 242 | 2.2 | 20.2 | 1.2 | 874 | 37 |
| L9 Dardin z<=2 | 0/30 | 0 | 434 | 5.4 | 27.4 | 0.3 | 1,213 | 114 |
| L9 Mines z<=7 | 0/30 | 0 | 551 | 11.1 | 19.6 | 5.2 | 844 | 497 |
| L9 Dardin z<=6 | 0/30 | 1 | 2,323 | 42.0 | 129.3 | 33.6 | 5,671 | 1,564 |
| L15 Mines z<=7 | 0/30 | 0 | 689 | 14.7 | 24.7 | 6.8 | 1,032 | 690 |
| L15 Dardin z<=6 | 0/30 | 0 | 2,645 | 52.2 | 140.2 | 41.6 | 6,002 | 1,881 |

Caveats a future agent should not forget:

- "chests" counts include the extra chests left by fights, so it exceeds the
  map's chest count; it is the number of chest-open attempts, not map chests.
- The bot does not model torches, food use over a ~2,500-step crawl, the 9,999
  gold-per-member cap, or the real controller's retreat/turn-back logic. The
  real controller must handle all of these.
- Death Gulch averages 859 gold and 0.98 keys a visit (planner.py comment,
  from 6,628 batch visits); Dardin z<=2 beats that per trip with no keys or
  bribes in the sim.

## 4. Proposed tiers (starting point; the user wants the agent to tune them)

1. **Pre-first-Ambrosia:** Dardin `z<=2` (~1,213 gp + 114 XP, 434 steps; 17
   safe chests on z2, Heal fountain on z2) or Snake `z=0` (~874 gp, safest).
2. **Mid-game:** Dardin `z<=6` (~5,671 gp + 1,564 XP in ~2,300 steps, with
   Heal/Cure fountains on the route; roughly an Ambrosia trip's gold in one go).
3. **Late-game (levels 15+):** Mines `z<=7` for XP and gold per step (~690 XP +
   ~1,030 gp in ~690 steps) or Dardin `z<=6` for gold.

Note the user's observation: by the time stats are high, raiding for gold
matters less; gold is mostly needed while stats are being built up.

## 5. What needs to be built (estimate: medium, 1-2 focused sessions, ~200-350 LOC + tests)

Existing machinery in `AutoPlayController._step_dungeon`
(`py_exodus/autoplay/controller.py`, starts ~line 965) to reuse: 3D pathing
(`find_dungeon_step` with `penalty_tiles`), heal/cure fountain routing
(`_fountain_goals`, `_fountain_drinker`), safe chest opening (`_chest_opener`,
`_open_chest`: APPAR UNEM or G), torch handling (`_move_lit`), retreat/resume
hysteresis (`_retreating`, planner `dungeon_turn_back` / `dungeon_may_resume`),
ALCORT poison cure, `_maybe_feed`, `_maybe_spread_gold`.

Current `_step_dungeon` only opens a chest it is standing on and "never goes
looking for chests (user 2026-11-22)"; the new mode needs the chest-seeking.

1. **CLI and plumbing (~30 LOC):** new option in `py_exodus/__main__.py`
   (autoplay options at ~line 284 / 416), `py_exodus/autoplay/batch.py`
   (`--policy` is at line 230; add the new flag beside it), `AutoPlayController`
   and the planner. Default = current Death Gulch behaviour.
2. **Tier selector and planner changes (~80-120 LOC):** a function choosing
   (dungeon id, max z) from party state (has first Ambrosia trip been done,
   levels, stats vs goal, gold need). Replace the DG key stocking
   (`death_gulch_key_stock`, `DEATH_GULCH_KEYS`, `DEATH_GULCH_BRIBE_GOLD`,
   `DEATH_GULCH_GOLD_PER_KEY`, `KEY_BULK_RESERVE` in `planner.py`) with
   Ambrosia-only key needs when in dungeon mode; stock torches (`wants_torches`,
   `TORCHES_DEEP_TRIP` = 30 etc.) for the raid.
3. **Controller raid loop (~100-150 LOC):** in the overworld replace
   `_wants_death_gulch` (controller ~line 3415) with a dungeon-raid wish when
   the goal is `GRIND_AND_LEVEL` and gold/XP is wanted; in `_step_dungeon`, when
   no mark is wanted, route to the nearest hazard-safe `CHEST` with
   `z <= tier max`, and exit when gold target reached, chests exhausted, or the
   retreat latch fires. Hard-avoid pits, wind traps, gremlins, poison/acid
   fountains and fields (the simulation's BFS is a model).
4. **Edge cases to guard:** member gold cap 9,999 (spread gold with
   `_maybe_spread_gold` on a ~6,000 gp run); food/torch floors for a ~2,500-step
   crawl; a loop guard so a weak or hungry party does not bounce in and out of
   the door; a dead member means leave; starvation means leave.
5. **Tests and validation (~80 LOC + batch run):** unit tests for tier choice,
   chest routing, hazard avoidance; a 20-30 seed batch comparing win rate, steps
   to win, and gold/XP against the default; confirm default mode is unchanged.

## 6. Open questions for the user or the next agent

- Final option name and values.
- Exact triggers per tier (the user delegated this to the agent).
- How raid XP should interact with `GRIND_AND_LEVEL` level targets.
- Torch supply: the sim assumed unlimited; the real run needs ~14-15 torches
  per Fire/Snake dungeon trip per the planner comment (Dardin trips were p95 3
  torches for the Kings mark only), so a 2,500-step Dardin z<=6 crawl needs a
  fresh measurement (a torch lights 255 dungeon turns and every entry or wind
  puts it out).

## 7. Scripts (session scratch, not in the repo)

Directory: `/sto/hom/.gemini/antigravity-cli/brain/a4404a47-de2a-4c44-b0b7-921ad04a1114/scratch/`

- `analyze_dungeons.py`: reachability / safe-chest / fountain table (run with
  `PYTHONPATH=.` from the repo root).
- `sim_dungeon_raids.py`: the 6-scenario crawl simulation above.
- `sim_steal_raids.py`, `verify_parity.py`: steal-raid sims and the
  Classic-vs-General full-game parity check (section 8).

## 8. Classic vs General policy parity (default switch)

Check run 2026-12-06 (`verify_parity.py`): canonical Thief/Fighter/Cleric/Wizard
party via `batch.run_seed(seed, max_steps=60000, policy=...)`, seeds 0, 1, 2,
comparing outcome, level, gold and every trace event (wall-clock keys removed).

| seed | classic | general | trace events (each) | identical |
|---:|---|---|---:|---|
| 0 | STEP_CAP@60000 | STEP_CAP@60000 | 36,154 | yes |
| 1 | STEP_CAP@60000 | STEP_CAP@60000 | 40,649 | yes |
| 2 | STEP_CAP@60000 | STEP_CAP@60000 | 41,885 | yes |

Interpretation: the two policies made identical decisions on all 3 seeds for
the whole trace. **None of the three runs reached a win**: all hit the 60,000
step cap, so parity is shown only up to that point, not through the endgame
(Castle Exodus, vanquishing). Before flipping the default to `general`, run at
least one seed to `WON@` (raise `max_steps`, or find out why these seeds stall
at the cap; the cap may be too low for a full game, or the stall may be a real
autoplay problem) and confirm parity there. The committed test
`tests/test_autoplay_parity.py` only checks seed 0 at `max_steps=1000`.

Still to do when switching the default: change the `"classic"` defaults in
`py_exodus/__main__.py` (`autoplay_policy`, `--autoplay-policy`) and
`py_exodus/autoplay/batch.py` (`--policy`) to `general`, keep `classic` as an
option, and run the test suite.
