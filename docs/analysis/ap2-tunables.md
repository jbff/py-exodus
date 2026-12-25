# Autoplay 2.0's settings, and what measures each

Written on 2026-12-24 (user: "build anything you need to to collect the data
for tuning from real games"). Every number of Autoplay 2.0 that is a choice
and not a rule of the game, where it came from, and what the games of a batch
say about it. Nothing here is a proposal to change one.

`scripts/ap2_batch.py play` writes the games down, and
`scripts/ap2_measures.py FOLDER` prints each measured value beside the setting.
The values are not kept up to date here: the script reads them where they live
([the list of homes](ap2-every-value-has-one-place.md)).

**Where from:**
*guess* (nobody measured it) ·
*paper* (set on the game on paper, before the hands were built) ·
*old* (the old autoplay's number, or its recorded games) ·
*measured* (Autoplay 2.0's own games or trials) ·
*user* (J. B.'s ruling).

**Logged:** *before* (the batches up to 2026-12-24 hold it) ·
*part* (they hold some of it) ·
*new* (written down from this change on) ·
*play* (no log can say: only the same seeds at two or more values).

## Lines of the tree (`assets/data/quest_tree.json`)

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `starving`, the food each at which hunger is an emergency | 25 | design draft, a guess | food left as each trip ended, and how often that was under the line; hunger errands a game | part |
| `fed`, the food that ends it | 50 | guess, after a run where 100 starved a poor party | how soon the next hunger errand comes; grocer visits a game | new |
| `near_death`, percent of HP | 25 | design draft (old); user, 2026-12-18, kept it as the one line | the worst hit member's loss in one fight, 90th and 99th percentile by level; deaths by health at setting out | before |
| `fit`, percent of HP healed up to before a fight | 70 | old (its rests began at 70) | lowest health and deaths of the outings that set out at 70 to 84 against 85 and up; then *play* | new |
| `depths_level`, for the depths and the full raid | 9 | old | lowest health and deaths of raids and rod trips by level | new |
| `depths_torches` | 30 | old | torches burnt a visit; dark turns; visits that ran out | new |
| `torches` of a full raid | 20 | the user asked for more light, 2026-12-21; the 20 is a guess | the same | new |
| `top_torches` | 4 | old, a guess for a short raid | the same | new |
| `top_levels`, how deep a short raid goes | 3 | guess | gold, experience and HP a visit by the lowest level it came to; the cost of a fight by level | new |
| `fountain_near`, steps | 84 | paper (60), then 24 more for the way in | keys for a member's whole HP by fountain, rest, spell and healer; how far fountains were walked to | new |
| `share_gain`, food | 10 | guess | how often food is shared out, and the keys it takes | new |
| `taster_pct` | 60 | guess | what unknown fountains were, and the HP a bad one took | new |
| `region`, squares | 16 | paper | keys to look one over; what it taught | new |

## Gates, packs and stocks of the tree

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `rise_early` gain_steps, for each percent of HP | 10 | the weighing is the user's, 2026-12-23; the 10 a guess | keys paid for each percent; then *play* | new |
| level to explore, by land or a dungeon's top | 3 | guess | lowest health and deaths by level | new |
| level for Dawn | 12 | old | the same; few games try it at another level, so *play* | new |
| `mark_level` for the short raid, Kings, locked doors | 5 | the game's own level, used as a gate: guess | the same | new |
| `max_hp` for Ambrosia | 450 | old (its sea-fight rule worked out) | HP and deaths on the trips; then *play* | new |
| gold for a trip for stats | 4,500 | old | gold spent and points bought a visit; keys a trip; then *play*, for fewer and richer trips | part |
| `keys` for Ambrosia, and behind locked doors | 8 | counted on the map (7 and one home) | keys used a trip | new |
| food for the rods, digging, the sea, a dungeon's top | 100 | old | food eaten, and left at the end | new |
| food to set out for the castle | 200 | old | the same | new |
| grocer's `stock` | 400 (was 150) | Autoplay 1's figure with 1,500 gold; seven discovery games took 11% fewer turns with it, and half the trips to a grocer | grocer visits a game, what each bought, what the party had left | new |
| `rations` spare, percent | 10 | guess | what was left after a raising | new |
| powders' `stock` | 2 | user, 2026-12-23 | powders used in towns; bribes | new |
| `time_stops` for Dawn | 3 | user, 2026-12-22, after 26 trials | powders used there | new |
| `two_bribes`, `six_bribes` | 2, 6 | trials, 2026-12-22 | gold used there | new |
| HP to fight a way out | 50 | guess | lowest health of those fights | new |
| the two last resorts' `stakes` (`lost_game`, a healing) | - | the risk rule | how often they are taken, and die | new |

## The cost table (`assets/data/quest_costs.json`)

By band of levels. The old autoplay's games gave most of it, and those play
otherwise than Autoplay 2.0; the script sets every row beside what the new
games did, in steps and in gold, food, HP, experience, poison and deaths.

| setting | from | logged |
|---|---|---|
| hunt | steps: measured to level 4, old above; what it brings: old | new |
| raid | old in every band; to level 4 a guess | new |
| raid_short | measured: 30 trial raids at level 5 to 9, guesses from there in the other bands | new |
| mark, mark_kings | measured: 90 and 30 trials, one band; the rest guesses | new |
| fountain, light_torch, leave | measured: 134 and 168 errands and 5 trials, one band | new |
| town, talk, ambrosia, explore, explore_dungeon | old | new |
| explore_depths | guess (the old autoplay's trips to the rods) | new |
| talk_locked, dawn | measured: 20 and 10 trials a band; talk_locked a 90th percentile on purpose | new |
| cast, cast_heal, here, step, wait, open_cast, open_hand | guess, or worked out from the game's rules | new |
| sell, set_out, castle | guess; sell is dear on purpose | new |
| gate, explore_gate, dawn_gate | worked out from the moons, not a choice | new |
| ship, how often a hunt leaves one | measured: 48 games, levels 1 to 4; the same rate above is a guess | new |
| gold_per_1000_steps | old | new |
| travel: sea | 100, guess | new |
| travel: level, only where the way below is not known | 20, guess | *play* |
| travel: whirlpool | 500, measured: 400 searches; the user asked for the 85th to 90th percentile | new |
| travel: fight_hp, by dungeon level | measured: 100 staged fights a level, at level 9 | new |

`paper` in the same file is read by the game on paper alone, and is left out.

## The planner (`py_exodus/quest/planner.py`) and the risk rule (`entities/risk.py`)

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `BUDGET_TIMES` | 4 | paper | keys of the errands done, in estimates (90th, 99th percentile); errands that ran past it | new |
| `BUDGET_LEAST` | 200 | paper | keys of the short errands done | new |
| `ASIDE_TIMES`, `ASIDE_STEPS` | 10, 2,000 | paper | when a failed way was tried again, and whether it was done then | new |
| `ASIDE_GOLD` | 500 | paper | gold gained by then | new |
| `STEPS_A_HIT_POINT` (so `SHOT_COST`) | 1 | guess | HP lost to shots; then *play* | new |
| `LOST_IN_RAISINGS` | 10 | guess | last resorts taken, and how they ended | new |

## The hands, and the stats

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `NO_HEADWAY` (hands/go), turns | 30 | guess | errands that failed for it, and their keys | new |
| `TRIES` (hands/order) | 2 | guess | errands refused | new |
| `_WARY` (hands/route), steps for a square beside a monster | 10 | guess | nothing in a log | *play* |
| `WIND` (hands/below), turns | 8 | user, 2026-12-01 | dark turns with a torch in hand | new |
| `NEAR` (hands/pursuit), squares | 2 | a guard's step: from 2 squares his next is beside the party | powders used in towns | new |
| `POISON` (entities/upkeep), percent | 10 | guess | a cure's HP lost on the way | new |
| `BUYING_ORDER`, the stats bought first | - | user, 2026-12-21 (the cure first) | the turn each thing was had | before |
| `MELEE_STR`, `MELEE_DEX`, `SECOND_STR`, `SECOND_DEX`, `CASTER_DEX` | 66, 74, 55, 60, 40 | old (an experiment of 2026-12-02) | points bought and what they cost; then *play* | before |
| the hunting circuits (hunting_circuits.json) | 3 | simulation of the game's monsters | gold, experience and deaths by circuit | new |

Left out, as they are walls and not settings: `DOOR`, `PIRATE`, `_WHIRL`,
`_FIGHT` ("more than any way round") and `_LOOKED_AT` (a limit on the search).

## Reading them

- Tune on some seeds and check on others that no tuning has seen (user,
  2026-12-24): `--seeds` takes a part of a batch.
- Read walkthrough and discovery apart, and compare one batch with another by
  turns to win, deaths and trips before the win rate.
- An outing's own steps are its keys less the way there. For a hunt the way is
  the planner's reckoning, so an error in the walk shows in the hunt's row.
- The gold of a hunt is in the chests its fights leave, and opening one is an
  errand of its own: read *hunt and the chests of Sosaria* for what hunting
  pays (chests of fights met on the way are in it too).
- A game cut off has no outings: they are written at its end.

## The old autoplay beside it

`ap2_batch.py play --ap1` plays the old autoplay by its own batch runner,
untouched, on the same seeds and the same party, and writes the same kind of
file. The common measure is the game's own turn counter (`party.moves`, the
`turn` of every line): both play the same game, and it counts a step on
Sosaria, in a town and below ground alike; rounds of a fight are not in it.
The old one's *steps* are not turns: they count its waits and a fight's rounds
too. `presses` is the keys sent to the game, counted alike in both, and `cpu`
the processor time of the whole game, files and all. On a machine with
fast and slow cores the same game has taken from 160 to 220 seconds, by the
core it ran on and what else was running: for a fair time play both on the
fast cores (`taskset`) at the same load, or count instructions (`perf stat`). Batches of the old
autoplay from before 2026-12-21 can't be set beside it: until then the counter
stood still below ground.
