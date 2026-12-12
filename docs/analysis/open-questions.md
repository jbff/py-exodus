# Open questions

The one list of what is open in py-exodus (user, 2026-12-07): rules questions, autoplay work and housekeeping, from every source. The numbered sections below hold the detail and the history; a section stays after it is settled, marked **Done** or **Decided**. Nothing here is worked unprompted: the user picks what comes next.

Standing rules for settling rules questions:
- Race and class rules follow the 1983 Book of Lore, even where the 1983 code differs.
- Other dice rolls follow the C64 where it and LairWare differ only by LairWare's roll including its top value (the 2026-12-04 rulings on spawning and dungeon encounters).
- Anything that could change autoplay's results gets a seed check before it is kept: a couple of seeds first, a 100-seed set only when the user asks.

## Open now

**Rules**
- None open: known-differences.md is gone through and its three open entries are ruled and built (section 8).

**Autoplay**
- **Done 2026-12-09 (user): the Death Gulch raid mode is removed.** It won fewer games (canonical 187 of 200 to 194, random-ish 183 to 195), took longer, needed keys and bribes and could strand the party on the strip. Gone: `--raid-strategy` (game and batch), the Autoplay Settings row (a settings file that names it still loads), the raid in Death Gulch, its wait at the gate for MP, its key stock and its key and gold floors. Kept: Death Gulch as the stranded party's refuge, rest spot and food run, and selling there on such a visit. The planner keeps one key stock, the trip's 8 (what dungeon mode already kept), and the Kings trip's 10 torches. Dungeon-mode games are unchanged: canonical seeds 101, 112, 130, 150, 177 and 199 replay their batch games step for step; seeds 25 and 45, which raided Death Gulch while stranded there, still win (69,142 and 80,912 steps, from 60,257 and 72,347), and seed 76, which went in without a raid, is unchanged. The items below about Death Gulch mode are history.
- **Found 2026-12-09, open (not caused by the removal):** a party sailing for Ambrosia flips back to raiding as it eats. `return_trip_gold` counts the food still to buy, so each meal on the way raises it. In a planner model (`test_raiding_and_sailing_never_bounce_at_the_new_line`, now an expected failure) the party turns back after about 47 meals, 49 gold short. HEAD's dungeon mode did the same; the test only passed because it modelled Death Gulch raids, where the key each raid spent changed the numbers. Not seen in the batches as a loop. Not changed.
- Fixed 2026-12-08: the one wipe of the dungeon-mode baseline (seed 3, step 13,963). The party stood on Moon's gate in a pirate's firing lane; the lane escape stepped it off and the trip stepped it back on until it died, because the "last steps into town" exception did not count the gate tile itself. Seed 3 now wins (84,789 steps); of the check seeds, 2, 9 and 13 play the same games and seed 5 a different one (won, 60,897 to 73,372 steps). This is the pattern of the earlier opening wipes (DODGING FIRE with pirate ships near); the paired batches below will show what is left.
- Dropped (user, 2026-12-08): the party stranded on Death Gulch's strip with no ship and no keys (3 of 100 Death Gulch-mode games, none in dungeon mode; section 14). Having no ship is hard to deal with; not to be worked on. (Moot since the mode went, 2026-12-09.)
- **Paired batches 2026-12-08 on 7fe51fa (C64 turns, gate fix), 100 seeds each:** dungeon mode 99 won, median 71,221 steps, one wipe (seed 1 at step 1,896); Death Gulch mode 95 won, median 74,061, five wipes (seeds 1 and 4 in the opening at 1,896 and 12,497; seeds 2, 51 and 87 starved on the Death Gulch side with no ship and no keys, the strand the user dropped). No loops or stalls. Traces: `traces/2026-12-08-dungeon-100-7fe51fa`, `traces/2026-12-08-deathgulch-100-7fe51fa`.
- Seed 1's wipe (both modes, the same game): at level 1 beside Britain the party lost about 100 HP each in nine steps with no fight (ship cannon fire), one dead; the goal stayed GRIND_AND_LEVEL with the others at 26, 9 and 30 HP, and they died one by one. Two things to look at if this is taken up: standing in a firing lane for several steps, and a crippled party going back to hunting. Not changed.
- **Other parties, 2026-12-08 on d2b3fe1, world seed 0, 100 parties each (2026-12-08-party-batches-seed0.md):** random-ish parties won 96 in dungeon mode and 92 in Death Gulch mode (three of those losses are the no-ship, no-keys starvation; one step cap); truly random parties won 38 in each mode, 59 of the 62 losses at level 5 or under and identical in both modes (39 on 2026-12-05, so unchanged). Death Gulch mode was slower for nearly every party (median 15,800 to 21,600 steps). Not acted on. Seen and not traced: truly random winners start with more magic points and less Strength + Dexterity than losers; a few parties at levels 14 to 25 wipe on the surface while grinding or fleeing.
- **A second hundred of every batch, 2026-12-09 on 3ff34c3 (2026-12-09-second-hundred.md):** over 200 games each, canonical 194 won in dungeon mode and 187 in Death Gulch mode; random-ish parties 195 and 183; truly random 82 and 84. Dungeon mode wins as often or more and sooner for every kind of party. New and not traced: Death Gulch-mode wipes late in the game (canonical seeds 102, 166 and 200 at 139,000 to 173,000 steps; seven random-ish parties at 47,000 to 138,000) and one step cap (random-ish party 124). A 100-seed canonical batch takes 11 minutes on 18 workers. Not acted on.
- **300 of every batch, 2026-12-09 on 70f6d9f (C64 shops, game data in py-exodus's JSON; 2026-12-09-five-hundred.md):** the first 200 of each kind replay their earlier results (canonical 99 and 95, random-ish 96 and 99, truly random 38 and 44 of each hundred). Over 300: canonical 290 won (median 70,204), random-ish 293 (80,496), truly random 124 (81,593). Canonical seed 266 looped (broke and starving, in and out of Dardin's Pit for 180,000 steps): the Mark of Kings now waits for food, as the other Marks did; seed 266 wins.
- **500 of every batch, 2026-12-09:** a fourth and fifth hundred of each on 3fc2c5f (with the Mark of Kings food fix). Over 500: canonical 484 won (median 70,347; 15 wipes, all before step 36,000, and the seed 266 loop), random-ish 491 (80,384), truly random 208 (81,529; 274 of 292 losses at level 5 or under). Each hundred: canonical 99/95/96/97/97, random-ish 96/99/98/100/98, truly random 38/44/42/42/42. No loops or step caps on 3fc2c5f.
- **Discovery mode, first iteration built 2026-12-11** (`--autoplay-mode discovery`, `py_exodus/autoplay/discovery.py`; design: 2026-12-08-discovery-mode-clue-survey.md). It canvasses every town, buys every pub and oracle line, asks Lord British, kills one Dawn wizard for ON ISLES, peers at a gem on every dungeon level before going down, seeks the Time Lord and prays in Yew before the Castle of Death. Facts heard are noted in the message log and kept in the save. First test games: most won, in about 78,000 to 197,000 steps (the walkthrough's median is about 70,000). The walkthrough is unchanged (seeds 1-4 replay beta5 step for step). Conceits left in this iteration: dungeons are walked with the walkthrough's knowledge of their layouts, fountains and marks once peered; Death Gulch is not canvassed.
- **Ruled (user 2026-12-11): discovery mode starts from the bare map.** Places are known once their gate is seen on Sosaria (the original's sight), or for Dawn once seen open or once the castle jester's WEST-8, SOUTH-35 is heard; being inside a place also counts. Curiosity explores (from level 3) while places are left; a goal whose place is unseen explores for it, and an unseen Dawn is watched for at forest posts, a full turn of the moons each ("Dawn rises in the dark forest"). Only seen isles are dug. Moongates being known, an unseen gate tile is explored for too: Devil Guard, the Dungeon of Time and the Castle of Death lie in mountain rings only a moongate opens. Built with the visible notebook (F5, and a pop-up over the map for each new fact or place). First bare-map games (seeds 2-7): four won (71,000 to 86,000 steps, every one of the 19 places found); two wiped early, a level 3-4 party under pirate fire (outside Moon; and off Fawn, its goal flipping between buying food and canvassing Fawn each step). Open then: whether far canvassing and exploring should wait for a stronger party; the food/canvass flip. **Fixed 2026-12-12 (user: fix both, then consider dungeon clearing):** the two wipes had their own causes, so no level gate on canvassing or exploring. (1) The foot escape judged a step by the pirate's present lanes, but a pirate moves before it fires: beside Moon one shadowed the party up and down the shore, a row behind, until it wiped. A step is now judged by the lanes of the pirate where its chase step will take it (`threats.pirate_chase_step`, parked ships and chests in the way; walking onto the party's own frigate stays a boarding). Shared code, so the walkthrough changes too. (2) The flip: Fawn is on the Exotic island, where the planner holds food back; the food run now leaves Fawn out while the goal would not be BUY_FOOD inside it. Replays then showed two more: a trip pacing two tiles for 2,500 turns past a pirate in an inlet south of Moon (now, after 16 turns of pacing, a party not low on HP walks on through the lanes for 6 turns), and Dawn's guards wiping a level 5 party after the wizard fight (that fight now waits for level 8; hearing Dawn's people stays at 5). Check games: discovery seeds 2-7 all won (80,170 to 101,790 steps); walkthrough seed 1 wipes at 1,896 as before, seeds 2-4 win in 57,420, 62,801 and 59,858 steps (beta 5: 85,254, 81,389, 80,844). Seed 2 first differs at the escape step (11,226); after that the games differ by their rolls, so three seeds do not show how much faster the walkthrough is. A 100-seed batch would. The filing, for the record:
- *Filed 2026-12-11: what the cloth map shows.* Decision 1 of 2026-12-08 ("geography is given: the map as the cloth map showed it") assumed the map marks places. The US cloth map marks none: it shows the land only, and the story says the cartographer died before adding the cities, dungeons and moongates; the names of the cities and castles are written in runic at its sides (Codex of Ultima Wisdom, "Ultima III map of Sosaria"). Only the Japanese Pony Canyon map places the cities and dungeons. A fan walkthrough says the moon phases are shown; unconfirmed. Discovery mode now knows every place, as if the map had been marked. The user, looking at the map online (2026-12-11): the mainland has no places marked; the edges discuss many towns, in runes only, which a player can work out in play with enough logic but is given no key to. Choices: keep that, or start from the bare land and learn places by seeing them (the user's "known places" idea, 2026-12-11).
- **Queued for discovery mode's next iterations (user ideas 2026-12-11, agreed):**
  - **Known places:** built 2026-12-11 (see the ruling above).
  - **Cleared places:** a town is cleared when everyone in it has been heard (lines never change, so once each); partly cleared when someone could not be reached, to come back with keys or a bribe. Shown in the notebook.
  - **Every dungeon level cleared:** built 2026-12-12 (user: "yes to all three, go ahead with dungeon clearing"; `py_exodus/autoplay/dungeon_knowledge.py`). (1) In a dungeon the party knows only what the 3D view has shown it: six cells ahead and one to each side, a wall or door ending the line; a secret door looks like a wall; unseen cells are rock to the route search. A gem's Peer is a shortcut, no longer needed before walking a level. (2) Fountains all look alike until someone drinks (the fittest member over 60% HP tastes an unknown one); marks until touched; a strange wind until stood in. A pit seen straight ahead (the only place the view draws one) is walked around; one never seen there can catch the party. Every other dungeon trip in discovery mode (marks, the Time Lord) also knows a fountain only once it has been drunk from. (3) Clearing comes from curiosity once nothing else is due: the nearest known dungeon with levels left at the party's strength (from level 3: levels 1-2, then one dungeon level per two character levels, all eight at 15), with 4 torches and 100 food each. The party walks every reachable cell, opens chests, tastes fountains, touches marks, heals at known fountains, cures at known cure fountains or with Alcort, and turns back hurt, hungry, in the dark or with a member down. A visit that finds nothing left notes those levels cleared (shown in the notebook, F5). When the deepest level reached has no way down in sight (a secret door), a gem is peered there, bought first if none is held. The walkthrough's chest raids wait in discovery mode until every dungeon is cleared to the bottom. Check games (seeds 2-7): four won, in 126,536 to 154,810 steps (before clearing: 80,170 to 101,790); three cleared all 56 levels and one cleared 20. Seeds 2 and 5 wiped (see below). The walkthrough is unchanged (seeds 1-4 replay 900b890 step for step).
  - **Found while checking dungeon clearing (2026-12-12), fixed:** a ladder down to an unseen level was turned on instead of taken, so dungeons were noted done after one or two levels; an unlearned heal fountain left a hurt party pressing Esc and Space for 5,000 turns; the Dawn wizard fight waits for level 12 (a guard wiped a level 8 party by the gate after it); talking in a town with thieves about, discovery mode stands where three ways stay open and, keeping clear of hunters, never steps into a dead end (seeds 2 and 7 starved, boxed in by two thieves); a following castle guard that blocks the way out is bribed (100 gold) when someone has it.
  - **Open, for the user (2026-12-12):** (a) *Followers can still trap a party.* Thieves and castle guards follow the party and never step aside; two of them across a corridor two wide shut it in for good (seed 5: Castle British, a guard and a thief, no gold to bribe the guard; it starved). Getting out would take a town fight, which autoplay never starts. Tried and dropped: putting off talks down narrow or dead-end ways (none of the measures flagged the three real traps). Choices: leave it as a rare loss; skip talking to people while two followers are near; or something else. (b) *Moon's shore under pirates.* A level 3 party canvassing Moon was wiped twice on or near Moon's gate by pirates shadowing the shore (seed 2; earlier seed 5 on 900b890's code before its fix). Ducking into Moon does not help: pirates do not move while the party is inside, so it is fired on each time it comes out. Choices: canvass Moon (and other shore towns) only from a level, or with no pirate in sight of the gate; or leave it.
  - **A visible notebook:** built 2026-12-11 (F5; a pop-up for each new fact or place).

**Deferred for possible future consideration** (user, 2026-12-08: results are good, leave well enough alone; kept here so they are not lost)
- Dungeon raids: the surface picks the shallow raid when food is 75-89, and the dungeon picks the depth again without looking at food (section 18). Discussed 2026-12-08, left as is.
- Keeping a path between steps (steadier walks, maybe faster; changes every seed's game): discussed 2026-12-08, left open (section 17).
- Indoor resting for a party with no Sanctu caster (section 11).
- Across-the-counter steal raids (section 12).
- A second caster's MP in parties with several half-casters (section 16).
- Torches for a deep Dardin crawl: never measured (section 15).
- Keys in dungeon mode: BUY_KEYS takes 13-20% of the steps (section 15).
- Selling at Death Gulch's shops (nearly moot since 2026-12-09: autoplay goes there only when stranded on the strip).
- A pirate hunt with no pirate to catch: fight the monsters the party can reach so the map has room for new spawns (it holds 32; in batch seed 41 it was full and the two pirate ships on it never moved). User's idea, 2026-12-08; a pinned pirate itself is not a bug and stays pinned.
- Two hand-written path floods remain in the controller (section 18).
- Batch speed: what is left is in section 17.

**Housekeeping**
- Code review of the rest of the code (`py_exodus/combat`, `entities`, `screens`, `world`, `ui`, the top-level modules): done 2026-12-08, section 19.
- The order the user set on 2026-12-08 is finished: the pruning, the 100-seed dungeon-mode baseline (99 won, one wipe in the opening at step 13,963 on seed 3, median winning game 71,563 steps, on commit 5900eb7; the README's table has it), the profile and speed work (section 17) and a review of the speed diff. The autoplay and rules items above are next.
- "Truly random" party stats: fixed 2026-12-08 (user). Every valid set of four stats (each 5-25, 50 in all) is now as likely as any other; before, sets with two equal cut points came up a third to a sixth as often. The same party seed now gives a different party.
- Batch speed: a game is about a third faster since 2026-12-08 (section 17).
- One autoplay engine since 2026-12-07 (40 full games on the standard party matched the profession-keyed engine row for row). Done 2026-12-08: the `policy=` argument is gone from the planner, the controller, the raid and the threat code, with the three profession-keyed fallbacks it switched to (`next_shrine_goal`, `raid_gold_target`, `party_has_alcort`); seeds 2, 5, 9 and 13 play the same games. Left for the pruning pass: the planner's profession-keyed shrine tables (`SHRINE_PLAN`, `RETURN_TRIP_STEPS`), which only tests read now.
- Dead code sweep (2026-12-08). Done, about 980 lines of code and 700 lines of tests that only exercised them, with seeds 2, 5, 9 and 13 playing the same games before and after:
  - the Java food and gold theft in a monster's blow and the monster ranged-attack routine with its GBC ship-fight cannon fire;
  - functions, constants and attributes nothing referenced (among them `arena.start_encounter`, `resolver.to_bcd`, the controller's `_rod_safe` and `_find_caster`, unused size constants);
  - monster definition fields nothing read (`ranged`, `ranged_hit_tile`, `teleports`, `divides`, `flies`, `resists`, `invincible` and others) and their camelCase aliases;
  - small helpers only their own tests called (`slowed_by_tile`, `Party.remove_member` / `revive_all` / `get_next_active_index`, the audio volume getters and setters, a few map and definition lookups).
  - (second round, user 2026-12-08) the fields the weapon, armour, vendor, portal and map definitions loaded and nothing read, with their camelCase aliases; the "negator" monster behaviour and the camouflage and visible flags; the original's binary roster record parser; `DungeonState.ignite`, `torch_save_data` and `apply_torch_state` (the game lights a torch through the WHOSE TORCH- prompt, which has its own tests, and never saves the counter); `CombatArena.execute_turn`, now `tests/kit_helpers.run_turn`, which makes the same two calls as the combat screen. Two tests stubbed `execute_turn` on a screen that never called it; the stubs are gone.
  - (third round, user 2026-12-08) every comment and docstring in the game code that cited or described the Java code is rewritten to say what py-exodus does (the credits line still names the Java port). Found on the way and removed: the Java monster-damage formula and the tile movement speeds (nothing rolled either), the resolver's two direction helpers, the `light_spell` alias and an unreachable branch in the overworld monster move.
  - (fourth round, user 2026-12-08) the same for the tests: no comment, docstring or test name cites the Java code, and headers that described removed behaviour (wound levels, monster teleport, the Java spawn tiers, the boolean torch) say what the tests check now.
  - (fifth round, 2026-12-08, the pruning pass) 22 unused imports and five unused locals (`ruff --select F401,F841` is clean); from the vulture list: the monster turn result's `monster_name` and `to_pos`, the arena's `last_monster_death_pos`, `roll_hit`'s ignored second argument, the `SexType` alias, two unused C64 text constants, and four one-line helpers only a test read (`_town_danger`, `moons_shown`, `solid_sprites`, `byte_value`). Seeds 2, 5, 9 and 13 unchanged.
- Dead code still in place:
  - To list again: `uvx vulture py_exodus --min-confidence 60`; most of what it still names are values read by name or helpers the tests use to inspect state.
- GitHub Actions' Node 20 warning: done 2026-12-08. release.yml uses checkout v5, setup-uv v7, upload-artifact v6 and download-artifact v7, the first majors of each on Node 24 (newer ones exist and change more). Not yet run: the next release build is its first test.

## 1. Wandering-monster limit for a weak party
- **Source:** c64-u3 AI_AND_LOS.md ($7857): the C64 rolls any of the 13 types from the first turn. LairWare limits a party whose every member has 150 max HP or less to Orcs, Thieves and Skeletons.
- **Now:** the C64 rule (2026-12-04, commit b0e1958).
- **100-seed result (seeds 1-100, 2026-12-04, with the other C64 changes of that day):** 70 won against beta 4's 87; wipes before 15,000 steps rose from 8 to 25. Weak parties fought 144 Wizard, 121 Giant, 58 Fighter, 31 Daemon, 12 Balron and 8 Dragon groups; seed 41 was burned out by three Dragons at step 255. Recommended: put LairWare's limit back, keep the C64's 6-in-134 chance, and say so in the README.
- **Decided 2026-12-04 (user-approved design), a py-exodus rule:** the C64's chance and roll, but a type worth more XP (the C64's own table, $833E) than 4 + 2 x the party's floored average level is rolled again: level 1 meets Orcs, Skeletons, Thieves, Pirates and Giants; 2 adds Fighters and Daemons; 3 Wizards and Pinchers; 6 Serpents and Dragons; 8 Men-o-War and Balrons. **Done** (see the commit of that day).
- **100-seed check (seeds 1-100 at 31014eb, with every 2026-12-04 ruling):** 90 won (beta 4: 87; plain C64 spawning: 70); median win 69,375 steps (beta 4: 69,216). No wipe before 9,000 steps (beta 4 had 6). The ten wipes come at 9,000-23,000 steps with the party around level 5 and the Cleric at 2-3: seven with pirate ships near (DODGING FIRE, then a Thief crew), four broke and starving.

## 2. Three spell rolls one lower
- **Source:** c64-u3 SPELLS.md (confirmed at commit 67b4f31). The C64's random routine returns 0..N-1 and always returns with the carry set, so an add without a cleared carry adds one more:
  - Mittar: `rand(40) | $10`, so 16-31 or 48-55;
  - Sanctu: `rand(20)` + 10 + carry, so 11-30;
  - Sanctu Mani: `rand(80)` + 20 + carry, so 21-100. A heal of exactly 100 converts to 00 and heals nothing (a 1-in-80 bug).
- **Now:** LairWare's: Mittar 16-31 or 48-56, Sanctu 10-30, Sanctu Mani 20-100.
- **Could change:** a point at the top or bottom end. Small; seed check. The Sanctu Mani 100 bug looks like one to leave out.
- **Decided 2026-12-05 (user):** the C64's dice, without the Sanctu Mani bug (a roll of 100 heals 100). **Done** (commit of that day).

## 3. Mentar's damage
- **Source:** c64-u3 SPELLS.md, confirmed at commit 67b4f31: Mentar ($555C) has its own `ASL` ($5566), so it does twice the caster's INT, as Dag Mentar does. LairWare, and py-exodus, use INT once for Mentar.
- **Could change:** Mentar would hit twice as hard. Autoplay's Wizard uses it; seed check.
- **Decided 2026-12-05 (user):** the C64's 2 x INT. **Done** (commit of that day). Auto-Combat never casts Mentar, so autoplay is not affected.

## 4. Druid MP regain
- **Source:** c64-u3 SURVIVAL_PROGRESSION.md, confirmed at commit 67b4f31: on the C64 a Druid gains +2 MP a tick only while under the lower of its two half-stat caps, then +1 up to the higher. The 1983 manual (both printings) says "Druids regain two points per turn".
- **Now:** +2 all the way up, the Book of Lore's "Druids regain two points per turn" (user ruling 2026-11-25).
- **Settle by:** the Book of Lore (a class rule). No seed check: the autoplay party has no Druid.
- **Decided 2026-12-05 (user):** closed as it is: +2 a tick all the way up, the Book of Lore.

## 5. Food per ration
- **Source:** c64-u3 SURVIVAL_PROGRESSION.md, confirmed at commit 67b4f31: 0.10 of a ration a tick, exactly 10 ticks a ration. Once starving, the hundredths keep counting down (buying food never touches them), so STARVING! hits every 10th tick (corrected at commit 5397999), not every tick as in LairWare and py-exodus.
- **Now:** 9.9 ticks a ration, after LairWare (see known-differences.md, Food).
- **Could change:** food runs out about 1% sooner, but a starving party loses 5 HP every 10th tick instead of every tick, so starving to death takes about ten times longer. That may cut the "broke and starving" wipes (19 of 87 in the 500-seed beta 4 batch). Seed check.
- **Decided 2026-12-05 (user):** the C64's way. **Done** (commit of that day): each member keeps a tenths counter (0-9, the C64's hundredths byte); a ration lasts exactly 10 ticks; at 0.0 the tick starves (5 HP) and the tenths wrap to 9, so the next blow is 10 ticks later; buying food never touches the tenths. A new character starts at 150.0, as on the C64. Old saves load their pool's whole tenths.

## 6. Wind and whirlpool timing
- **Source:** c64-u3 AI_AND_LOS.md and WIND_SHIPS_MOONS_COMBAT.md (commit 5397999). The C64 calls Wind and Whirlpool once per turn and once per idle tick while it waits for a key; after 36 idle ticks it passes a turn. The wind changes every 9 calls, the whirlpool moves every 4. On the surface an idle tick takes about 131 ms on real hardware (no delay loop: it is the time to redraw the view), so a pass comes after about 4.7 s (towns: 121 ms, 4.4 s). The wind is also called in towns, castles and Ambrosia; the whirlpool only moves on the surface; neither runs in dungeons or combat.
- **LairWare (py-exodus now):** the same loop on a 1/12 s tick, a pass after 60 ticks (5 s; its source says "SUPPOSED TO BE 0x25"), the wind every 33 ticks ("SUPPOSED TO BE 8!"), the whirlpool every 4.

  | | C64 | LairWare / py-exodus |
  |---|---|---|
  | Idle tick | ~131 ms | 83 ms |
  | Turn passes after idling | ~4.7 s | 5.0 s |
  | Wind, while idle | every ~1.2 s | every ~2.75 s |
  | Wind, playing fast (one call a turn) | every 9 turns | every 33 turns |
  | Whirlpool, while idle | every ~0.5 s | every ~0.33 s |
  | Whirlpool, playing fast | every 4 turns | every 4 turns |

- **Measured 2026-12-04** (seeds 3 and 7): autoplay gets about one tick per turn, so it sees the whirlpool every ~4.15 turns (as on the C64) and the wind only every ~30 turns (the C64's would be 9).
- **To match the C64:** count calls, once a turn plus once per idle tick of ~131 ms, with the C64's counters (wind 9, whirlpool 4, pass after 36). Mostly this makes the wind change about 3.5 times as often.
- **Could change:** calms and headwinds would last about a third as long; for a person the whirlpool would drift a little slower while idle. Deferred by the user; seed check.
- **Decided 2026-12-05 (user), to try with seeds before keeping it:** the C64's timing. **Done** (one commit, easy to revert): one call of the whirlpool and the wind as each command's wait begins and one per idle tick (131 ms on the surface and Ambrosia, 121 ms in towns and castles); the wind every 9th call, the whirlpool every 4th (Sosaria only); 36 idle ticks pass the turn; the wind no longer runs in fights; the dungeon's idle pass is the C64's ~17.1 s (LairWare 6 s).
- **Seed check 2026-12-05:** seeds 3, 10 and 18 won at +27%, -2% and +15% steps; the traces put the extra steps in levelling, not at sea (time on a ship and time stuck there barely changed). Under autoplay the wind now changes about every 10 Sosaria turns (was about 32). 100 seeds (1-100, with that day's other rulings): 89 won against 90 before, median win 68,096 steps (was 69,375). **Kept** (user-approved plan: keep it if the win rate holds).

## 7. The Book of Lore
- **Source:** the user, 2026-12-04. The book's text came from gdx-exodus and has since been edited for py-exodus.
- **Compared 2026-12-04** with the scans on mocagh.org: the 1983 Apple Book of Play, its Macintosh edition, the 1983 Book of Amber Runes, the 1983 (Mac) Ancient Liturgy of Truth, the 1983 reference cards and the 1989 Trilogy reprint.
  - The 1983 printings agree word for word on every rule, table and number. The Trilogy reprint is copy-edited but keeps the numbers.
  - gdx-exodus's text is a transcription of the 1983 books, except that its command list is the 1989 Trilogy card, and it has about 60 transcription errors. A few change the sense: a lost sentence in Magic about MP being half the lower stat; "Each" for "Either" in Chests; SANTU MANI; "second words" for "seven words".
  - Wizard spell I's text is not original in either copy: gdx-exodus turned Dag Lorum into an invented food spell, PABULUM, and py-exodus replaced that with its own Dag Lorum text.
  - py-exodus's own additions: the hotkeys section and the rewritten Look, Steal and Unlock lines.
- **Recommended base:** the 1983 Apple Book of Play and Amber Runes, the 1983 Mac Liturgy, and the 1983 Apple reference card for command wording. Keep py-exodus's additions, marked as its own.
- **Decided 2026-12-04:** the 1983 texts above, with py-exodus's keys section kept. The book is being corrected to them.
- **Done 2026-12-04 (commit b861d9b):** the book now follows the 1983 texts (87 transcription fixes, the 1983 card's command wording, the real Dag Lorum page); the keys section is kept.
- **Then:** check every rule the book states against the code. Where the corrected book already disagrees with py-exodus:
  1. **Unlock:** the card asks for the direction, then whose key; py-exodus asks for the player first, and only east or west doors open. **Done 2026-12-04:** py-exodus's order is the C64's (WHOSE KEY- then the direction), so the book's Unlock line now says so.
  2. **Name length:** the book allows 13 letters; py-exodus 12. **Done 2026-12-04:** 13 letters, and names are always in capitals (stored so when typed; old saves and rosters load in capitals).
  3. **Ztatus:** the card says Return scrolls through the list and Esc returns to play; py-exodus shows one screen that any key closes. **Done 2026-12-04:** the book's Ztatus line now describes py-exodus's Ztats.
  4. **Hand equipment:** the card says it trades equipment between two players; py-exodus's H gives food, gold or items from one member to another. **Closed 2026-12-08 (user):** "equipment" is what the prompt offers. py-exodus's H asks FROM PLR-, TO PLR-, then `F,G,E,W,A:` (food, gold, equipment `G,K,P,T:` for gems, keys, powder and torches, a weapon, an armour), the C64's own strings at $5D33 and $5DE3, and every option works. No change.
  5. **Space:** the card says Space passes a turn; in combat py-exodus uses P. **Done 2026-12-04:** Space passes everywhere; P is no longer a pass key in combat.
  6. **Poison:** the book says each step costs a poisoned character 1 HP; py-exodus (and the C64 code) take 1 HP a tick, every fourth turn off the surface. **Ruled 2026-12-04:** leave both as they are.
- **Book-vs-code audit, 2026-12-05** (every rule the book states, against the code at dbe378c; the report is kept outside the repository). Ruled the same day (user):
  - **Trap dodging and stealing:** every class may G-et a chest or steal; the chance is DEX out of 256 plus the C64's class bonus, and any Cleric-book caster may cast APPAR UNEM. The book's Steal and Disarm column names the classes with the bonus. Matches the C64; no change.
  - **Exotic weapon and armour:** every class may use them, as on the C64; the book's class table leaves them out by design. No change.
  - **Levelling:** the book says levels rise with experience; py-exodus raises them at Lord British, as the C64 and LairWare do. Loose wording; neither changes.
  - **Sanctu** "grows stronger with experience" and **Fal Divi** "often does not succeed": the code (a flat 11-30 heal; Fal Divi never fails, on the C64 and in LairWare) stands. Loose wording; the book is unchanged.
  - **Selling gear** (the book: any sale means re-equipping) and **Pinchers** (the book: any bite poisons; the code: 1 hit in 4): loose wording; no change.
  - **Mentar:** "in direct proportion to thine own intelligence" fits the C64's 2 x INT (item 3).
  - The audit's smaller points (APPAR UNEM failing 1 time in 4, chests never empty, moon glyphs, ships with no hull and the rest) are book flavour or py-exodus's interface; none is open.

## 8. known-differences.md
- **Gone through 2026-12-08.** The prompt, message and roster entries are fixed (listed in the file). Three are open, and in all three the C64 was read from its code (the game's RAM image, 2026-12-08):
  - **A turn on entering a map and after a fight.** The C64 and LairWare both run one: Enter (`$5965`, `$5973`) and the end of a fight (`$83A2`) jump to the end-of-turn routine `$6D38`, which ages the party (food, poison, regeneration, `$72EC`) and then moves the monsters or townspeople (`$780B`). py-exodus runs neither. Both references agree, so py-exodus is the odd one out; changing it changes every autoplay game (one more turn per town entry and per fight).
  - **The town exit step.** The C64 sets the map to Sosaria first (`$6D6F`), then ages the party and runs Sosaria's spawn and monster moves; the Castle Exodus fireball test (`$6E2A`) sees Sosaria, so no fireball. py-exodus ages at town pace. LairWare is noted as allowing a fireball on that step, which the C64 does not.
  - **Moongate sites.** The C64 and LairWare both rewrite the eight sites every surface turn (the C64: grass on all eight, then the open gate, `$6EBA-$6EE8`). A chest dropped on a site disappears the next turn. py-exodus keeps it.
- **Ruled and built 2026-12-08 (user): follow the C64 on all three.** A town turn ends Enter; a whole turn ends a fight won on the surface or in a town; the step out of a town is a Sosaria turn with the moons standing; the eight gate sites are cleared every surface turn. Dungeons are unchanged (the C64 runs no turn on entering one, `$597D`, or after a fight in one, `$839C`). Seeds 2, 3, 5, 9 and 13 all win (85,652, 81,600, 64,535, 59,853 and 60,703 steps); every game is a different game from before.
- Creation points: LairWare lets a character be made with points unspent (only an empty name blocks Create), so typed stats totalling under 50 stay allowed.

## 9. Smaller C64 differences (c64-u3 commits 67b4f31 and 5397999, checked against py-exodus 2026-12-04)
Each is the C64's behaviour against py-exodus's (which follows LairWare unless noted). **Ruled 2026-12-04 (user): follow the C64** for failed spells, gremlins, force fields, the wind roll, starting gear, the pirate frigate, and the Time Lord and misty writing (shown once). The trap EVADED!! message and the name of Wizard spell P were decided 2026-12-05 (below).
- **Failed spells:** the C64 and LairWare take the MP first, then print FAILED! for a wrong place or target. py-exodus refuses the cast first at no cost (ledger P-14, kept by an earlier ruling). **Done 2026-12-04:** follows the C64 (MP spent, FAILED!).
- **Gremlins:** the C64 takes 100 rations; a victim with fewer starves on the spot (food to 0, 5 HP). py-exodus takes food without that. The C64 does nothing when the chosen member is dead; py-exodus still prints GREMLINS!. **Done 2026-12-04:** follows the C64.
- **Force field:** the C64 checks every member in party order, the dead included; the first without the Mark of Force takes 99 damage and the move fails, on every try. py-exodus checks only the living. **Done 2026-12-04:** follows the C64.
- **Wind roll:** the C64's roll can come up with the current wind again (or calm again); LairWare and py-exodus always change it. **Done 2026-12-04:** the C64's roll (the timing is still question 6).
- **Starting gear:** the C64 starts the dagger and cloth armour unreadied; LairWare and py-exodus ready them. **Done 2026-12-04:** follows the C64; autoplay readies them at once.
- **Pirate frigate:** the C64 and LairWare leave the empty frigate when the fight starts; py-exodus only on a win, so fleeing leaves none. **Done 2026-12-04:** placed when the fight starts (the chest too).
- **Time Lord and misty writing:** the C64 clears the square after one use; LairWare and py-exodus show it each time. **Done 2026-12-04:** shown once.
- **Dungeon trap square:** the C64 prints EVADED!! on a dodge; py-exodus prints nothing. **Done 2026-12-05 (user):** prints EVADED!! ($8F67) under ARGH!! A TRAP!!.
- **Wizard spell P:** blank on the C64 and in LairWare; py-exodus names it UNSPEAKABLE. **Decided 2026-12-05 (user):** it keeps the name UNSPEAKABLE (no change).
- **Not carried over (C64 bugs):** the Sanctu Mani heal of 100 that heals nothing, WIS wrapping below 5 after Anju Sermani, and the `O` command matching only length and last letter.

## 10. Pre-1.0 tileset cleanup (queued 2026-12-06; DONE)
- Only the `ega` and `c64` tilesets ship; `lairware`, `apple2`, `mcga` and `ultima5` are gone. Nothing left to do.

## 11. Natural indoor resting when no `SANCTU` caster is available (queued 2026-12-06)
- **Source:** user (2026-12-06), observed on a truly-random party whose Cleric rolled `WIS = 9` (`max_mp = 9 < 10`).
- **Now:** `_can_rest_indoors` (`py_exodus/autoplay/controller.py`) requires `bool(self.policy.rod_healers(party))` (`max_mp >= 10`), so a party with no `SANCTU` caster leaves town at low HP (e.g. 1 HP after resurrection) instead of resting indoors.
- **Idea:** When `rod_healers` is empty, allow indoor `SPACE` resting for natural regen (+1 HP per 10 turns at 1 food per 10 turns per living member) as long as nobody is poisoned and everyone holds enough food above a safety floor to cover the HP gap.

## 12. Across-the-counter steal raid strategy & optimal alternate stealer (queued 2026-12-06)
- **Source:** user (2026-12-06).
- **Code facts (`special_commands.py`, town maps):**
  - Steal factor: `Thief = DEX + 129` (89.1% at 99 DEX); `Alchemist / Barbarian / Ranger / Illusionist = DEX + 65` (64.1% at 99 DEX); all others `= DEX` (38.7% at 99 DEX).
  - Steal succeeds with **0 traps** and **0 keys**; failed steals are silent (`FAILED!`) 75% of the time and aggro guards (`WATCH OUT!`) 25% of the time (2.7% aggro/attempt for 99-DEX Thief vs 9.0% for 99-DEX half-thief).
  - Reachable across-the-counter chests with **0 keys**: **Devil Guard (`devil.json`) = 15**, **Montor East (`montor_e.json`) = 15**, **Death Gulch (`death.json`) = 14** (28 total behind locked doors), **Montor West (`montor_w.json`) = 12**, **Britain (`lcb.json`) = 9**, **Dawn (`dawn.json`) = 9**.
- **To consider / simulate:** Compare Death Gulch `G`-raids against a 0-key, 0-trap, 0-bribe across-the-counter steal loop (e.g. Devil Guard or Montor East+West, exiting on `WATCH OUT!` or fighting off guards late-game) for both a 99-DEX Thief and an optimal alternate stealer (Elf/Fuzzy Ranger or Barbarian at 99 DEX).

## 13. Exodus vanquishing red burst under C64 tiles (queued 2026-12-06; built 2026-12-08)
- **Ruling (user, 2026-12-08):** the burst uses the C64 tiles when the C64 tiles are in use. The card flicker on Exodus's panels now draws the active tile set's own burst tile, as combat does; the drawn orb is only the fallback for a set without one.

## 14. The C64's random rolls (filed 2026-12-07; ruled and built 2026-12-08)
- **Ruling (user, 2026-12-08):** py-exodus rolls the wanderer chance, the wanderer type, the dungeon encounter and a magic monster's roll to cast as the C64 does (a random byte modulo N); the spawn tiers stay; dungeon is the default raid mode. Seven seeds on the built code gave the same outcome and step count as the measured batches below. Later the same day (user): the C64-sourced rolls that were still even follow too: Sanctu, Sanctu Mani, Mittar and the dungeon's monster roll. The combat rolls (monster HP, the strength part of damage, the armour roll, a monster's hit) and chest gold already were byte rolls, from the 2026-12-02 ruling. Rolls taken from LairWare, the GBC or Java (the player's to-hit, the ship fight's cannon fire, a monster's theft) are not the C64's and stay as they are.
- **Source:** c64-u3 commit 756b4f8 (AI_AND_LOS.md), checked against the game's RAM image on 2026-12-07. `rand(N)` (`$4A54`) takes one random byte (`$4E95`: the raster line plus the SID's third voice) and subtracts N until it is under N: the byte modulo N. So unless N divides 256 the low results come up more often, and a result of 128 or more can only come from a byte that was itself 128 or more.
- **What that changes** (assuming the byte is even over 0-255, which has not been measured):

  | Roll | py-exodus until 2026-12-08 | The C64 (py-exodus now, but for the last row) |
  |---|---|---|
  | Overworld spawn, `rand(134)` with bit 7 set | 6 in 134 (4.48%) | 6 in 256 (2.34%) |
  | Dungeon encounter, `rand(130+z)` with bit 7 set | (2+z) in (130+z): 1.5% on level 1, 6.6% on level 8 | (2+z) in 256: 0.8% and 3.5% |
  | Monster spellcasting, `rand(192)` with bit 7 set | 65 in 193 (33.7%, LairWare's) | 64 in 256 (25%) |
  | Spawn type, `rand(13) AND rand(13)` | 169 even pairs | the rare types rarer still (c64-u3's simulation: Dragon 0.43% of spawns, not 0.59%) |
  | Any other `rand(N)` (damage, Mittar, Sanctu) | even over 0..N-1 | a little low: with N near 99 the mean is about 4% lower |

- **Measured (2026-12-07, seeds 1-100, standard party, d5dc3c9 with the rolls behind a test-only switch; nothing shipped):** the C64 column above for all four rolls, with and without py-exodus's spawn tiers (section 1), in both raid modes.

  | Rolls | Raid mode | Won | Median win (steps) | Early wipes (under 20,000 steps) | Later wipes |
  |---|---|---|---|---|---|
  | Before (even rolls) | Dungeon | 95 | 56,267 | 5 | 0 |
  | Before (even rolls) | Death Gulch | 91 | 68,154 | 7 | 2 |
  | C64, tiers kept | Dungeon | 96 | 72,974 | 4 | 0 |
  | C64, tiers kept | Death Gulch | 91 | 74,682 | 5 | 4 |
  | C64, no tiers | Dungeon | 68 | 68,520 | 31 | 1 |
  | C64, no tiers | Death Gulch | 68 | 76,122 | 30 | 2 |

  - **Tiers:** without them a third of the parties die in the opening even at the C64's true spawn rate (most before step 6,000). The rate was not what made untiered spawning deadly; the mix is.
  - **C64 rates with tiers:** the win rate does not move. Games are longer: 27% in dungeon mode and 12% in Death Gulch mode (median over the seeds won under both rate sets), because the party needs the same XP and waits longer for each fight.
  - **Raid mode:** dungeon wins more under every rate set. At the old rates it is also 16% shorter (shorter in 82 of 91 seeds both won); at the C64 rates the two are about level (2% shorter, shorter in 54 of 90).
  - **Stranded on Death Gulch's strip:** three of the four later Death Gulch wipes at the C64 rates (seeds 41, 47, 59, at 133,000 to 163,000 steps) are a party on foot by Death Gulch with gold but no keys, so it cannot reach the grocer behind the door, waiting for a pirate ship. In seed 41 the map already held its 32 monsters, so nothing new could spawn, and the two pirate ships on it never moved in 20,000 turns. Checked 2026-12-08: both sat at the head of an inlet south-west of Death Gulch, at (50,53) and (29,58), with land on all three tiles the chase step tries (diagonal, vertical, horizontal toward the party, north-east of them). That step is LairWare's MoveMonsters (UltimaMisc.c:1191-1236) as written, so the snag is the original's behaviour, not a py-exodus bug: 74 of Sosaria's 1,668 water tiles snag a sea monster chasing a party on the strip, and a snagged monster stays until the party's bearing changes. With no despawning, the 32 slots fill with snagged monsters and spawning stops. None at the old rates in 100 seeds; none in dungeon mode.
  - Traces: `traces/2026-12-07-*` (the `r2-` sets and, for Death Gulch mode on seeds 1-50, the `death-gulch-50` and `c64rand-*-death-gulch-50` sets).
- **The new A-Z command notes** (COMMANDS_A_TO_Z.md) change nothing: Ignite's 255 turns, Negate's 10, Unlock east and west only, X-it only on water or grass, Hand with no check for the living, and EVOCARE by Yell alone are all what py-exodus does. Join Gold's overflow past 9,999 is a C64 bug, not carried over.

## 15. Dungeon raids (built 2026-12-06, another agent's work; reviewed 2026-12-07)
- **What:** `--raid-strategy dungeon` (Autoplay Settings: Raid mode) raids Dardin's Pit and the Mines of Morinia for gold and XP in place of Death Gulch. (The only raid since 2026-12-09; the flag and the setting are gone.) The design and the simulation behind the tiers are in 2026-12-06-dungeon-raid-strategy-handoff.md.
- **50 seeds of each (seeds 1-50, standard party, 978f600, 2026-12-07):**
  - Dungeon: 47 won, median win 56,861 steps (50,956 to 77,216).
  - Death Gulch: 45 won, median win 66,261 steps (57,684 to 77,948).
  - Of the 45 seeds both won, dungeon was shorter in 38; the median game is 14% shorter. Seeds 27, 31 and 38 wipe early under both (before any raid); 15 and 35 wipe at 10,090 and 16,791 steps under Death Gulch only.
- **Fixed 2026-12-07 (d5dc3c9):** the 30,000-gold ceiling ended a raid while a member still needed levels, and the party then walked in and out of the Mines until the step cap (6 of 50 games at the C64 rates). The ceiling now ends a raid only when everyone is level 25. Seeds 1-100 after the fix: 95 won, median 56,267 steps, no step caps.
- **Open:**
  - (Default raid mode since 2026-12-08, user ruling; the 100-seed table is in section 14.)
  - Torches for a deep Dardin crawl were never measured (a torch lights 255 dungeon turns; every entry or wind puts it out).
  - In the user's dungeon-mode traces BUY_KEYS is the goal for 13-20% of the steps, though the mode needs keys only for Ambrosia.

## 16. A second caster's MP (queued 2026-12-05)
- **Source:** the 300-random-party run (2026-12-05-300-random-parties-seed0.md).
- **Now:** the shrine plan raises only the cheapest ALCORT caster's WIS or INT; other half-casters stay at their starting MP (12 for a Druid).
- **Idea:** raise a second healer to 20 MP (a descent's two Sanctus) or 35 (a second ALCORT), and compare safety against speed.

## 17. Batch speed (queued 2026-12-07)
- **Source:** user, 2026-12-07.
- **Now:** a headless game takes 7-9 minutes on one core.
- **Profile (seed 3, 20,000 steps, 2026-12-07):** the 2D path search (`nav.find_2d_step_and_cost`) is two thirds of the time, nearly all of it asking whether a tile can be entered (`renderer.can_move_to`, 12 million calls); a quarter of the whole run was IntFlag's `&` on the tile flags. Town steps (walking out, raids) search most. The dungeon path search is about a tenth; the planner's goal about a twentieth.
- **Done 2026-12-07:** the tile flags are tested as plain ints.
- **Done 2026-12-07:** the path search works out what each kind of tile answers once per search, and reads the people and parked frigates once (`nav.passable_fn`). Seeds 3 and 7 in both raid modes play the same traces, about a quarter faster (Death Gulch 180-190 s to 127-145 s a game; dungeon 92-127 s to 79-86 s).
- **Profile (seed 5, a whole game, 2026-12-08):** the 2D path search a third, the planner's goal a fifth (most of it the shrine plan, built 369,000 times a game), the dungeon raid's searches a quarter, hashing `Direction` and `DungeonTile` members (Enum's Python-level hash, 165 million calls) about a tenth.
- **Done 2026-12-08:** the shrine plan is kept while the stats and statuses it is built from stand; `Direction` and `DungeonTile` hash by identity; the dungeon turns come from tables; `DungeonMap.get_tile` and the path search's tile reads are shorter; `_find_dungeon_tiles` reads the rows directly (it turned out to be 3% of a game, so no cache was added); the 2D search keeps each cell's answer for the search. Seeds 2, 5, 9 and 13 play the same traces row for row; the four games took 81-120 s before and 59-83 s after on an idle machine (about 29% less).
- **Tried and dropped 2026-12-08:** answering each 2D search once per autoplay step. Only 3% of a game's 30,000 searches are repeats within a step, so the chest walk's repeated search is not worth a cache.
- **Done 2026-12-08 (second round, user):** the dungeon raid's two searches read the dungeon's cells straight from its rows; the subgoal tracker and the tracer, which both ask for the goal after a step's key is played, share one answer; the tracer's five-second flush is gone (user: it never helped with what it was added for; it cost almost nothing, and a run killed from outside now loses the trace rows not yet written). Seeds 2, 5, 9 and 13 play the same traces; run back to back on a busy machine the four games took about 7% less.
- **Measured, for next time:** the tracer's own writing is under 2% of a game. Its cost was the goal it works out for every row; the goal is still worked out about 90,000 times a game (once before each key by the controller, once after by the tracer).
- **Left open (user, 2026-12-08): keep a path between steps while nothing has moved.** Not built. What it would change: where two routes tie, a fresh search can switch between them mid-walk and a kept path would not, so walks look steadier; every seed becomes a different game (one different tile shifts every later roll), so it cannot be checked by identical traces and the baseline would need re-running; the risk is a stale route when the "something moved" test misses a case (a guard in the way, the wind turning, a door opened); goals, purchases and fights are decided elsewhere and would not change. The speed gain is unmeasured. The user likes the steadier paths and the possible speed, and chose to leave well enough alone for now.

## 18. Review of `py_exodus/autoplay` (three cloud reviews, 2026-12-08)
- **Fixed 2026-12-08**, each checked against the code first, seeds 2, 5, 9 and 13 (dungeon mode) playing the same games after every one:
  - Autoplay tested "dead" where "dead or ashes" was meant, in about a hundred places: a member in ashes was picked to cast or to see Lord British, counted as hurt (a Sanctu every turn), as a key holder and among the living. Every such test in `py_exodus/autoplay` now covers ashes.
  - Lava and fire counted as walking tiles once one member had the Mark of Fire, though each living member without it burns for 50 a step. They are a route only when every living member has it.
  - The weapon shop bought the last affordable upgrade in price order (a 250-gold 2H Sword, then the 60-gold Sling that outranks it). It buys the best-ranked one.
  - A new-party action on a roster written without slot numbers (`scripts/reset_new_game.py` wrote those) gave the new characters slots the roster screen then renumbered, so dispersing the new party overwrote the old records. The roster is numbered first, and the script writes slots.
  - A trace file that could not be opened crashed the game on F9. The tracer stays off and says so once; a batch reports the seed as CRASHED@0.
  - The subgoal tracker armed the town-rest latch while it read it, so a traced game could rest where an untraced one left. It reads without writing.
  - Death Gulch's bribe check flooded with the wanderers as walls, so a thief in a corridor could cost a needless bribe (Death Gulch-mode seeds 2 and 5 unchanged).
  - A dungeon chest raid was labelled LEAVING DUNGEON; it reads RAIDING CHESTS.
  - Cleanup: one standard-party builder and one `run_seed` call in the batch; the planner's old profession-keyed shrine tables removed; one helper each for "holds all four cards" and "owns both Exotics".
- **Decided 2026-12-08 (user): the Mark of Kings trip keeps its chest raid** of Dardin's levels 1-3, and the trip is stocked for it. In dungeon mode the trip now wants the shallow raid's 10 torches, not the Mark trip's 8 (torches come in fives, so most games already carried 10; seeds 2, 5, 9 and 13 unchanged). In those four games the visit took 700 to 1,000 steps, brought 1,000 to 1,200 gold, cost 16 to 21 food and nobody dropped under 198 HP. Without the raid three of the four games were slower (seed 2: 86,451 to 78,478 steps; 5: 60,897 to 76,358; 9: 56,667 to 62,250; 13: 65,360 to 76,267).
- **Open: the low-food shallow raid goes deep.** The surface picks the shallow raid when the lowest food is 75-89; inside, the depth is picked again without looking at food, so the party raids levels 4-7 and leaves only under 25 food. Holding the visit to the surface's choice was tried: seeds 2 and 13 unchanged, seed 5 slower (60,897 to 73,675 steps), seed 9 slower (56,667 to 58,903); all four won either way. Not changed. **Discussed 2026-12-08 (user):** the food floors (75 shallow, 90 mid, 85 late) bind only at the door; inside, only the under-25 exit does. Two ways to settle it: hold the visit to the surface's depth (tidier and safer, longer games in two of four seeds), or drop the surface downgrade and call the under-25 exit the rule (what the 99-of-100 baseline was measured on). Nobody has starved in a deep raid in the batches. The user likes the food check binding before the depth changes, and chose to leave it as it is for now.
- **Open, small:**
  - "Truly random" party stats (`party_gen.random_stats`) are not uniform: splits with tied cut points come up a third to a sixth as often. Every result is valid. A fix changes which party each party seed gives.
  - The Exodus castle fallback flood and the Death Gulch guard flood in the controller still spell out the passability rule by hand instead of calling `nav.passable_fn`.

## 19. Review of the rest of the code (2026-12-08)
Read area by area: `py_exodus/combat`, `entities`, `world`, `screens`, then `ui` and the top-level modules. The drawing code (the intro, the Book, the panels, the fonts) and the asset and sound tables got a static check and a skim, not a line-by-line read.
- **Fixed 2026-12-08** (the full suite after each; seeds 2, 5, 9 and 13 in dungeon mode play the same games):
  - Ashes again, outside autoplay: the party's and the arena's "living" helpers counted a member in ashes, the cast prompt offered one, a chest's bomb trap and a fire or lava step damaged one (which turned ashes into a dead member), the red-hot rod branded one (ruling D-26 now covers ashes), and the combat board drew one.
  - A monster's spell that the armour roll stops read HIT!; it reads MISSED!.
  - A horse left in a town vanished, and a ship or horse left there could not be boarded again. Either stays for the visit.
  - A negative number at a shop gave gold away: -5 plates at the tavern paid the buyer and took food, a negative AMOUNT at the weapon and armour shops took items and paid for them (or sold below zero), and a negative Hand amount took from the taker. Every one takes the number's size, as LairWare's number prompt does. The tavern's plates also need the gold now and stop at 9999 food.
  - An opened or stolen chest tile became a "floor" with the forest's tile index in three places (the overworld, the towns, APPAR UNEM). All use the real floor tile.
  - Saves were written in place: a crash or a full disk part-way left a file that would not load. They are written beside the old save, which they then replace.
  - A crashed game closed with no error and exit code 0 (the exit sat in a `finally`). The error shows.
  - `MapNpc.vendor` named a type the module never imported.
- **Negate Time in combat (ruled and built 2026-12-08, user):** the member whose turn it is spends their own powder and the turn ends either way, as in LairWare (UltimaSpellCombat.c:1057-1060). Until then py-exodus spent the first powder any member held and the member kept the turn (from the GBC port, 2026-11-14). Autoplay never uses N in combat.
- **Seen, then settled 2026-12-09 (user: everything that can't change autoplay's games, before beta 5):**
  - The roster screen's lost changes: already fixed (creating or deleting a character saves at once; a party being chosen is a draft until Embark).
  - Typed stats may total under 50; the arrow keys insist on all 50. Kept (LairWare allows it, section 8).
  - An unreadable save: Journey Onward already says "The saved game could not be read" on the roster.
  - `_trigger_combat` on the overworld and in the dungeon swallowed every error. It reports it now (stderr, with the traceback), as do loading the game data, loading a map and the save at Embark (`py_exodus/errors.py`); the game goes on as before.
  - Found on the way: an unreadable roster file opened as an empty roster, which the next save wrote over. It is kept as `roster.unreadable.json` and the roster screen says so.
  - About 47 tests still stub `randrange` where the roll may now use `randint`.

## 20. The armour shop after a purchase (filed and ruled 2026-12-09)
- **C64 (SHP4 $951A):** after `Here you are may it serve you well!` the visit ends; the weapon shop (SHP3 $9534) asks `Your interest?-` again.
- **LairWare (UltimaMisc.c shop case 4):** both shops ask again (`goto shop4`).
- **Ruled (user 2026-12-09):** "if weapon loops, armor should too; even if diverges from c64". Both shops ask again. Closed.
