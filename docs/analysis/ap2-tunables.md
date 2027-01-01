# Autoplay 2.0's settings, and what measures each

Written on 2026-12-24, the numbers as they are in version 1.1 (2026-12-30) (user: "build anything you need to to collect the data
for tuning from real games"). Every number of Autoplay 2.0 that is a choice
and not a rule of the game, where it came from, and what the games of a batch
say about it. Nothing here is a proposal to change one.

`scripts/ap2_batch.py play` writes the games down, and
`scripts/ap2_measures.py FOLDER` prints each measured value beside the setting.
The values are not kept up to date here: the script reads them where they live
([the list of homes](ap2-every-value-has-one-place.md)).

**Where from:**
*guess* (nobody measured it) ·
*paper* (set on the game on paper, a simulation from before the hands were built, since removed) ·
*old* (the old autoplay's number, or its recorded games) ·
*measured* (Autoplay 2.0's own games or trials) ·
*user* (J. B.'s ruling).

**Logged:** *before* (the batches up to 2026-12-24 hold it) ·
*part* (they hold some of it) ·
*new* (written down from this change on) ·
*play* (no log can say: only the same seeds at two or more values).

## Lines of the tree (`assets/data/quest_tree.toml`)

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `starving`, the food each under which hunger is an emergency | 25 | design draft, a guess | food left as each trip ended, and how often that was under the line; hunger errands a game | part |
| `fed`, the food that ends it | 50 | guess, after runs where 100 starved a poor party; 100 was tried again on 2026-12-24 and sent a robbed party out to a grocer where sharing was enough | how soon the next hunger errand comes; grocer visits a game | new |
| `near_death`, percent of HP | 25 | design draft (old); user, 2026-12-18, kept it as the one line | the worst hit member's loss in one fight, 90th and 99th percentile by level; deaths by health at setting out | before |
| `fit`, percent of HP healed up to before a fight | 70 | old (its rests began at 70) | lowest health and deaths of the outings that set out at 70 to 84 against 85 and up; then *play* | new |
| `depths_level`, for the depths and the full raid | 9 | old | lowest health and deaths of raids and rod trips by level | new |
| `depths_torches`, for the rods | 30 | old | torches burnt a visit; dark turns; visits that ran out | new |
| `torches` of a full raid, and to explore the depths (30 until 2026-12-27: 100 discoveries each took 2.5% fewer turns with 20) | 20 | the user asked for more light, 2026-12-21; the 20 is a guess, and a raid that set out with 17 ran out below | the same | new |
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
| gold for a trip for stats | 9,000; for the cure, 4,500 | the user, 2026-12-27: fewer and richer trips; the 4,500 old | gold spent and points bought a visit; keys a trip; then *play*, for fewer and richer trips | part |
| `keys` for Ambrosia, and behind locked doors | 8 | counted on the map (7 and one home) | keys used a trip | new |
| food for the rods, digging, the sea and a full raid | 100 | old | food eaten, and left at the end | new |
| food to explore a dungeon | 100, and what the gremlins known on the way take | old; the gremlins' part is the game's rule | the same | new |
| food to set out for the castle | 200 | old | the same | new |
| grocer's `stock` | 800 (150, then 400 until 2026-12-27) | Autoplay 1's figure with 1,500 gold; seven discovery games took 11% fewer turns with it, and half the trips to a grocer | grocer visits a game, what each bought, what the party had left | new |
| `rations` spare, percent | 10 | guess | what was left after a raising | new |
| torches' `stock`, what a guild sells up to with gold to spare | 30 | since 2026-12-21; the same number as `depths_torches` | torches bought a visit, and in hand as each trip set out | new |
| powders' `stock` | 2 | user, 2026-12-23 | powders used in towns; bribes | new |
| `time_stops` for Dawn | 3 | user, 2026-12-22, after 26 trials | powders used there | new |
| `two_bribes`, `six_bribes` | 2, 6 | trials, 2026-12-22 | gold used there | new |
| the last resort's `stakes` (`lost_game`) | - | the risk rule | how often they are taken, and die | new |

## The cost table (`assets/data/quest_costs.toml`)

By band of levels. The turns are from Autoplay 2.0's own games. Much of what a
trip does to the party is still from the old autoplay's, which played
otherwise; the script sets every row beside what the new games did, in turns
and in gold, food, HP, experience, poison and deaths. "Its own games" are 600 of
2026-12-26. The rows that were clearly off in the party tournament's 5,850
games were taken from those on 2026-12-27; `scripts/costs_games.py` lists them.

| setting | from | logged |
|---|---|---|
| hunt | turns and what it brings, the chests of its own fight counted in: measured in the tournament's 5,850 games, 2026-12-27 | new |
| raid | turns, gold and experience: measured in 600 of its own games, 2026-12-26; to level 4 a guess; what else it does to the party: old | new |
| raid_short | turns and gold: measured in 600 of its own games, 2026-12-26; the rest 30 trial raids at level 5 to 9, guesses from there in the other bands | new |
| mark, mark_kings | turns: measured in 600 of its own games, 2026-12-26; what they do to the party: 90 and 30 trials, one band; the rest guesses | new |
| fight, leave | turns: measured in 600 of its own games, 2026-12-26 | new |
| castle, set_out | turns: measured in the tournament's games, 2026-12-27; below level 18 a guess | new |
| fountain | turns: measured in 600 of its own games, 2026-12-26; what it brings: 134 errands, one band | new |
| town, talk, sell | turns: measured in 600 of its own games, 2026-12-26, but sell to level 4 in the tournament's; what they do to the party: old, sell a guess | new |
| ambrosia, explore, explore_dungeon | turns: measured in 600 of its own games, 2026-12-26, but explore from level 10 in the tournament's; what they do to the party: old | new |
| shrines | the first trip there, in Discovery: a guess, 2027-01-01 | new |
| explore_depths | turns: 1,128, measured: the median of 1,587 dungeons in the discovery games won of 300, all the visits to one together, 2026-12-26; what it does to the party: a guess, the old autoplay's trips to the rods | new |
| talk_locked, dawn | turns: measured in 600 of its own games, 2026-12-26; talk_locked was off in the tournament's too, and keeps its price, as an errand's time limit is four times that and a whole round of the cells needs it; what they do to the party: 20 and 10 trials a band | new |
| `packed`, what the food of a long visit is packed for | measured in the same games: the turns on Sosaria and off it of a visit at the 90th percentile of what it ate | new |
| cast_heal | the casting: a turn, measured in 600 of its own games, 2026-12-26; the wait for its magic is the game's own rule, added at the look | new |
| cast, open_cast, open_hand, light_torch, dig, here | turns: measured in 600 of its own games, 2026-12-26, but dig at levels 5 to 9 in the tournament's | new |
| step | one turn, the game's rule | new |
| gate, explore_gate | worked out from the moons, not a choice | new |
| ship, how often a hunt leaves one | measured: 48 games, levels 1 to 4; the same rate above is a guess. They are of the time before a hunt for a ship went round the coasts (2026-12-25) | new |
| gold_per_1000_turns | measured in 600 of its own games, 2026-12-26 | new |
| travel: sea | 100, guess | new |
| travel: way_out, from inside Ambrosia with no way home known | 1,800, measured: the middle of 8 visits in 200 discovery games | new |
| travel: level, only where the way below is not known | 20, guess | *play* |
| travel: whirlpool | 400, measured: 47,918 searches; the user asked for the 85th to 90th percentile | new |
| travel: fight_hp, by dungeon level | measured: 100 staged fights a level, at level 9; dungeon levels 6 to 8 from the tournament's games, 2026-12-27 | new |

## The planner (`py_exodus/quest/planner.py`) and the risk rule (`entities/risk.py`)

| setting | now | from | what tells whether it is right | logged |
|---|---|---|---|---|
| `BUDGET_TIMES` | 4 | paper | keys of the errands done, in estimates (90th, 99th percentile); errands that ran past it | new |
| `BUDGET_LEAST` | 200 | paper | keys of the short errands done | new |
| `ASIDE_TIMES`, `ASIDE_STEPS` | 10, 2,000 | paper | when a failed way was tried again, and whether it was done then | new |
| `ASIDE_GOLD` | 500 | paper | gold gained by then | new |
| `STEPS_A_HIT_POINT` (so `SHOT_COST`) | 1 | guess | HP lost to shots; then *play* | new |
| `two_shots`, the hit points every living member needs to go for a shooter (the tree's `shot_proof`) | 171 | two of the hardest shots and one more, worked out from the game's shot table; that it is two: 2,887 walks up to a shooter (user, 2026-12-25) | deaths on the way to a shooter, by hit points as it set out; first ship | new |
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
| the hunting circuits (hunting_circuits.json) | 3, and the coasts for a hunt for a ship | simulation of the game's monsters; the coasts for a ship: user, 2026-12-25 | gold, experience and deaths by circuit; for the coasts, the ships a hunt leaves | new |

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
