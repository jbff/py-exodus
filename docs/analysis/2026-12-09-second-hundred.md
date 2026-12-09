# A second hundred of every batch (2026-12-09)

Every batch run so far, run again on 100 new seeds or parties, so each now
has 200 games. Commit `3ff34c3`; no game code changed since `7fe51fa`
(the first canonical hundred) or `d2b3fe1` (the first party hundreds), so
the old and new games add up. Raw data (not in the repo):
`traces/2026-12-09-dungeon-101-200-3ff34c3`,
`traces/2026-12-09-deathgulch-101-200-3ff34c3` and
`traces/2026-12-09-parties-<kind>-<mode>-seed0-p100-199-3ff34c3`.
No game crashed; nothing was written to stderr.

## Timing

Seeds 101 to 200, canonical party, dungeon mode, the batch runner's default
18 workers on a 20-core machine: **11 min 3 s** from launch to the last game
finishing (05:00:17 to 05:11:21). A game took 116 s at the median and 180 s
at most; the games add up to 3 h 8 min, so the batch ran about 17 times
faster than one game after another. The other batches, run one after
another: canonical Death Gulch 18 min 23 s, random-ish dungeon 12 min 51 s,
random-ish Death Gulch 28 min 43 s, truly random dungeon 7 min 10 s, truly
random Death Gulch 14 min 10 s (18 workers each).

## The new hundreds

| Party | Mode | Seeds | Won | Wiped | Step cap | Median winning game |
|---|---|---|---:|---:|---:|---:|
| Canonical | Dungeon | world 101-200 | 95 | 5 | 0 | 70,200 |
| Canonical | Death Gulch | world 101-200 | 92 | 8 | 0 | 73,513 |
| Random-ish | Dungeon | world 0, parties 100-199 | 99 | 1 | 0 | 83,124 |
| Random-ish | Death Gulch | world 0, parties 100-199 | 91 | 8 | 1 | 100,314 |
| Truly random | Dungeon | world 0, parties 100-199 | 44 | 56 | 0 | 84,474 |
| Truly random | Death Gulch | world 0, parties 100-199 | 46 | 54 | 0 | 109,403 |

## All 200 of each

| Party | Mode | Won of 200 | Median winning game |
|---|---|---:|---:|
| Canonical | Dungeon | 194 | 70,552 |
| Canonical | Death Gulch | 187 | 73,920 |
| Random-ish | Dungeon | 195 | 82,387 |
| Random-ish | Death Gulch | 183 | 99,418 |
| Truly random | Dungeon | 82 | 82,148 |
| Truly random | Death Gulch | 84 | 107,101 |

## Findings

1. **Dungeon mode is the stronger raid mode for every kind of party.** It
   wins as often or more often and wins sooner: canonical 194 against 187,
   random-ish 195 against 183. For truly random parties the two modes win
   alike (82 and 84), but Death Gulch games run about 25,000 steps longer.
2. **Canonical dungeon-mode losses are all early.** The five new wipes
   (seeds 112, 130, 138, 160, 177) come at steps 9,767 to 21,741 with the
   party at levels 3 to 8 and the Cleric two to five levels behind the
   others. This is the weak-early-party pattern already on the open list.
3. **Canonical Death Gulch mode adds late wipes.** Five of its eight new
   wipes are early like those above (seeds 112 and 130 wipe in both modes,
   at the same or a nearby step). Three (seeds 102, 166, 200) wipe at
   139,000 to 173,000 steps with the party around level 15. Not traced; the
   first hundred's late Death Gulch losses were parties stranded on the
   Death Gulch side without a ship or keys.
4. **Random-ish parties.** Dungeon mode lost one game, party 135
   (Illusionist, Druid, Lark, Cleric), wiped at step 1,261 at level 1; it
   wipes the same way in Death Gulch mode. Death Gulch mode also lost seven
   games late (47,000 to 138,000 steps, levels 7 to 25; party 183 at levels
   13 to 25 with no gold) and hit the step cap once (party 124, Thief,
   Fighter, Ranger, Thief, at level 25). Not traced.
5. **Truly random parties still mostly fail in the opening.** 53 of the 56
   dungeon-mode losses and 53 of the 54 Death Gulch losses come with no
   member past level 5, and those 53 are the same parties at the same step
   in both modes. The rest: parties 110, 166 and 175 in dungeon mode (levels
   8 to 18, under 500 gold) and party 157 in Death Gulch mode (all level 25,
   wiped at step 108,763). 44 and 46 wins against 38 and 38 in the first
   hundred: within what 100 random parties can vary by.

Nothing here was acted on.
