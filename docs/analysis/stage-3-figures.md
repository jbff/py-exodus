# Stage 3: what the first hundred games show

Autoplay 2.0 (branch autoplay-2) playing new parties from beside Lord
British's castle, seeds 0-99, until all but one are at level 5, the party
is dead, or 40,000 turns. Played and counted by `scripts/opening_figures.py`
(which plays them as `scripts/watch_ap2.py --headless` does), at commit
4c50b4d, the code of b0e3ba6 (Task 6's last): 3 reached, 97 dead, 0
neither; 414 deaths.

## Deaths by cause

Health is in 100 of the member's HP: as the errand that was on set out, and,
for a death in a fight, as the fight began. Steps to a healer are the
planner's own estimate from where the party stood to the nearest healer.
Gold is the party's at the death. The errands on are the way, and in
brackets the emergency it served.

| cause | deaths | games | level (median) | health as the errand set out | health as the fight began | steps to a healer | gold in hand | errands on (commonest) |
|---|---|---|---|---|---|---|---|---|
| shot by a pirate | 57 | 20 | 1 | 32 | - | 26 | 805 | rest_heal (dying) 23, pay_heal (dying) 14, hunt 6 |
| hunger | 52 | 27 | 2 | 26 | - | 7 | 126 | hunt (dying) 14, grocer (dying) 13, hunt_hurt (dying) 8 |
| poison | 52 | 31 | 2 | 28 | - | 5 | 160 | pay_cure (dying) 17, hunt_hurt (dying) 12, hunt (dying) 10 |
| a chest's trap | 37 | 27 | 1 | 30 | - | 6 | 719 | pay_heal (dying) 11, grocer (dying) 6, hunt 5 |
| a fight: thief | 34 | 21 | 1 | 30 | 34 | 14 | 452 | hunt 6, rest_heal (dying) 6, pay_cure (dying) 5 |
| a fight: brigand | 33 | 14 | 1 | 37 | 38 | 5 | 326 | hunt (dying) 8, pay_cure (dying) 7, pay_heal (dying) 6 |
| a fight: orc | 18 | 12 | 2 | 36 | 30 | 6 | 122 | hunt (dying) 8, hunt 3, rest_heal (dying) 2 |
| a fight: ghoul | 16 | 6 | 1 | 32 | 20 | 7 | 253 | rest_heal (dying) 5, hunt_hurt (dying) 4, pay_cure (dying) 4 |
| a fight: giant | 15 | 8 | 2 | 24 | 17 | 8 | 198 | grocer (dying) 6, hunt (dying) 3, sell_weapons_hurt (dying) 2 |
| a fight: skeleton | 15 | 11 | 1 | 24 | 22 | 9 | 389 | rest_heal (dying) 3, sell_weapons_hurt (dying) 3, hunt (starving) 2 |
| outside a fight (nothing said) | 15 | 11 | 1 | 23 | - | 7 | 271 | hunt (dying) 5, rest_heal (dying) 5, pay_heal_poor (dying) 3 |
| a fight: troll | 13 | 8 | 2 | 34 | 42 | 6 | 59 | hunt (dying) 4, hunt 3, pay_cure (dying) 3 |
| a fight: fighter | 11 | 7 | 3 | 50 | 43 | 5 | 394 | pay_heal_poor (dying) 3, hunt (dying) 3, pay_heal (dying) 2 |
| a fight: goblin | 9 | 6 | 2 | 30 | 28 | 2 | 92 | hunt (dying) 3, grocer (dying) 2, pay_cure (dying) 2 |
| a fight: wizard | 9 | 5 | 4 | 28 | 12 | 14 | 395 | pay_heal (dying) 5, pay_cure (dying) 2, hunt (death) 2 |
| a fight: titan | 8 | 3 | 1 | 51 | 37 | 14 | 890 | see_lord_british 4, pay_heal_poor (dying) 3, rest_heal (dying) 1 |
| a fight: cutpurse | 7 | 4 | 1 | 32 | 38 | 11 | 391 | pay_heal_poor (dying) 3, grocer (starving) 2, pay_heal (dying) 1 |
| a fight: gargoyle | 5 | 2 | 2 | 13 | 22 | 7 | 296 | pay_heal_poor (dying) 3, sell_weapons_hurt (dying) 2 |
| a fight: golem | 4 | 4 | 2 | 26 | 38 | 11 | 624 | rest_heal (dying) 2, hunt (dying) 2 |
| a fight: daemon | 3 | 3 | 2 | 43 | 33 | 6 | 148 | hunt (dying) 1, hunt (starving) 1, pay_heal (dying) 1 |
| a fight: zombie | 1 | 1 | 2 | 71 | 19 | 22 | 432 | pay_heal (dying) 1 |

- 351 of the 414 deaths came while the "dying" emergency was being served:
  someone was under a quarter of their HP. 153 of them came in an errand
  that set out with the member already under a quarter.
- By level: 213 deaths at level 1, 120 at 2, 39 at 3, 26 at 4, 16 at 5.
- Shots: all on the coast (the commonest squares (41,44), (40,36), (41,56),
  (40,38)); in 49 of the 57 the party had 200 gold or more. Most came while
  resting to heal by the sea (23) or walking to a healer (14).
- Hunger: 33 of 52 died with 100 gold or more in hand, 17 with 200 or more.
- Poison: 32 of 52 died with 100 gold or more (a cure costs 100), 23 with
  200 or more.
- "A chest's trap" is the bomb (27) and acid (10) traps together.

## What a rest is worth

On Sosaria a rest heals one HP a member every 10 turns and the living eat
a ration each every 10; in a town or castle the game ages the party only
every 4th turn, so both come every 40 (`Party.age_chars`). The planner's
guess was a rest that heals 130 hundredths in 160 steps. Measured: 232
rests at levels 1-4, 203 of them in a town (where the party stood after the
grocer or the healer) and 29 on Sosaria. 197 were cut at their budget of
641 keys (4 times the guessed 160, and one), having healed a median 16
hundredths; 6 ended done (median 292 keys, 9 hundredths). The 29 on
Sosaria healed a median 38 hundredths and all failed, hungry (16) or
poisoned (13): the fights and the shots find a party resting in the open.
Magic, too, comes back at a quarter of the rate in a town: a point every
4 turns, not every turn.

## The cost table's rows at levels 1-4

Measured again in fix round 1, at commit 0a4caed (seeds 0-99): every
outing counts, one an emergency broke into with what happened while its
own order was being done (the fall to a quarter, the poison, the death
too); each errand's keys with the walk there taken off by the planner's
estimate; means; poisoned, died and hurt in 1000 outings. What is paid at
a counter and bought there is left out of a town's row (the planner counts
the price and the need met apart), and gold and experience are only the
hunt's. These are `scripts/quest_costs.py`'s `OPENING`, as the table has
them; the table's own `healed` for a town is its rule (a healer's fee heals
one member).

| key | outings | steps (guess) | steps | gold | food | hp | exp | healed (guess) | healed | poisoned | died | hurt |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hunt | 4,808 | 270 | 67 | 33 | -23 | -24 | 4 | 0 | - | 38 | 27 | 95 |
| town | 1,764 | 136 | 70 | 0 | -9 | -21 | 0 | 100 | 100 | 20 | 47 | 79 |
| rest_heal | 150 | 160 | 160 | 0 | -14 | 10 | 0 | 130 | 5 | 2 | 7 | 0 |
| cast_heal | 629 | 32 | 7 | 0 | 0 | 33 | 0 | 14 | 15 | 2 | 6 | 0 |
| sell | 49 | 540 | 58 | 0 | -4 | -76 | 0 | 0 | - | 0 | 286 | 0 |
| rest | 60 | 40 | 13 | 0 | -2 | -7 | 0 | 0 | - | 0 | 17 | 0 |
| cast | 0 | 6 | - | | | | | | | | | |

The gold a thousand steps earn at levels 1-4 is all the hunts' gold over
all their steps: 495 (it was 388 guessed, then 892 as a median over a
median). A rest to heal is cut at its budget, so it keeps a 160-step
outing, and what a measured one did (579 steps: 17 hundredths healed, 50
rations, 7 poisoned and 27 died in 1000) is scaled to it. A sale brought a
mean 84 gold but stays at none: the planner cannot know what it brings.
`cast` (none at levels 1-4) keeps its guess. The game on paper takes the
hurt and died of every row here.

Before fix round 1, the rows left out the outings an emergency broke into,
and so the ones that went wrong: the hunt read 11 died and 55 hurt in
1000, against 27 and 95 now.

## After Task 7

The cost table now has these rows at levels 1-4 (a rest to heal keeps its
160-turn outing, with 4 hundredths healed, the measured rate; a sale still
brings no gold, as the planner cannot know what it brings), and the
`under_fire` emergency is on: within a shot's reach the party steps out of
it, and a square under fire counts as ten in a route. Two other changes
were tried and taken back (some food for the gold in hand; one cure to whom
the poison kills first): neither helped. Seeds 0-99:

| | before (b0e3ba6) | measured costs | and under fire (final) |
|---|---|---|---|
| reached | 3 | 0 | 0 |
| dead | 97 | 100 | 100 |
| median turns, dead | 5,159 | 4,950 | 5,146 |
| mean turns, all | 5,837 | 5,592 | 5,978 |
| deaths | 414 | 436 | 435 |
| hunger | 52 | 66 | 71 |
| shot by a pirate | 57 | 58 | 40 |
| poison | 52 | 55 | 54 |
| chest traps | 37 | 44 | 48 |
| highest level reached: 1 / 2 / 3 / 4 / 5 | 27 / 25 / 15 / 17 / 16 | 16 / 20 / 28 / 26 / 10 | 15 / 22 / 29 / 21 / 13 |

Deaths by cause in the final games:

| cause | deaths | games | level (median) | health as the errand set out | health as the fight began | steps to a healer | gold in hand | errands on (commonest) |
|---|---|---|---|---|---|---|---|---|
| hunger | 71 | 37 | 2 | 18 | - | 5 | 61 | hunt_hurt (dying) 29, hunt (dying) 21, grocer (dying) 7 |
| poison | 54 | 33 | 2 | 27 | - | 5 | 159 | hunt (dying) 16, pay_cure (dying) 14, step_out (under_fire) 6 |
| a fight: thief | 50 | 29 | 2 | 34 | 34 | 7 | 231 | grocer (dying) 16, hunt 6, hunt (dying) 5 |
| a chest's trap | 48 | 30 | 1 | 39 | - | 6 | 234 | pay_heal (dying) 16, hunt (dying) 8, pay_cure (dying) 6 |
| shot by a pirate | 40 | 18 | 1 | 30 | - | 9 | 198 | step_out (under_fire) 16, hunt (dying) 10, hunt 3 |
| a fight: orc | 34 | 22 | 1 | 36 | 58 | 5 | 170 | hunt (dying) 10, hunt 5, grocer (dying) 4 |
| a fight: giant | 26 | 16 | 2 | 32 | 22 | 4 | 222 | pay_heal (dying) 8, hunt (dying) 6, sell_weapons_hurt (dying) 5 |
| a fight: fighter | 19 | 5 | 3 | 25 | 26 | 11 | 267 | step_out (under_fire) 4, pay_heal (dying) 4, rest_heal (dying) 4 |
| a fight: skeleton | 15 | 12 | 2 | 28 | 54 | 6 | 201 | grocer (dying) 3, hunt (dying) 3, pay_heal (dying) 2 |
| a fight: troll | 13 | 8 | 1 | 52 | 57 | 6 | 140 | hunt (dying) 6, hunt 3, rest_heal (dying) 3 |
| a fight: goblin | 11 | 6 | 2 | 21 | 28 | 8 | 253 | grocer (dying) 7, hunt_hurt (dying) 1, pay_heal_poor (dying) 1 |
| a fight: cutpurse | 11 | 8 | 1 | 38 | 38 | 6 | 378 | pay_raise (death) 3, hunt (dying) 2, hunt (death) 2 |
| a fight: ghoul | 11 | 5 | 1 | 33 | 8 | 5 | 178 | hunt_hurt (dying) 4, hunt 3, hunt (dying) 2 |
| outside a fight (nothing said) | 10 | 5 | 2 | 19 | - | 7 | 179 | grocer (dying) 4, hunt (dying) 3, pay_heal_poor (dying) 3 |
| a fight: golem | 6 | 4 | 2 | 42 | 29 | 6 | 110 | hunt (dying) 4, grocer (dying) 1, hunt (death) 1 |
| a fight: titan | 5 | 3 | 1 | 35 | 11 | 5 | 388 | pay_cure (dying) 2, pay_heal (dying) 2, hunt (death) 1 |
| a fight: brigand | 3 | 3 | 3 | 62 | 33 | 4 | 31 | hunt_hurt (dying) 1, pay_cure (dying) 1, hunt (dying) 1 |
| a fight: wizard | 3 | 3 | 5 | 41 | 31 | 25 | 136 | hunt (death) 2, grocer (starving) 1 |
| a fight: gargoyle | 3 | 2 | 3 | 6 | 1 | 7 | 25 | hunt_hurt (dying) 2, grocer (dying) 1 |
| outside a fight (and a dagger) | 1 | 1 | 2 | 8 | - | 5 | 349 | pay_heal (dying) 1 |
| a fight: zombie | 1 | 1 | 1 | 47 | 91 | 1 | 39 | hunt_hurt (dying) 1 |

Most deaths still come in the "dying" emergency, of poverty: no gold for a
healer, a cure or food, and too little HP to hunt. Two questions for the
user bear on it (which emergency comes first, dying or starving; who opens
a chest in an emergency). With starving put before dying, the same 100
games gave 2 reached, 98 dead, median 6,092 turns; hunger 52 deaths,
poison 75.

## Fix round 1

Three fixes, then the same 100 games again:

- Out of a shot's reach, the hunt and every trip no longer step into it.
  Where the only way does, the order fails, "under fire", and the planner
  chooses what comes next. Inside reach, a trip still leaves by the fewest
  squares in it.
- An outing is measured while its order is the one being done, the
  outings an emergency broke into too (above).
- The costs at levels 1-4 are the means above, and the gold rate is 495.

| | before (b0e3ba6) | under fire, no step in (0a4caed) | and the costs again (e49cb23) |
|---|---|---|---|
| reached | 3 | 0 | 2 |
| dead | 97 | 100 | 98 |
| median turns, dead | 5,159 | 5,146 | 6,170 |
| mean turns, all | 5,837 | 5,757 | 6,579 |
| deaths | 414 | 434 | 417 |
| hunger | 52 | 73 | 91 |
| shot by a pirate | 57 | 33 | 27 |
| poison | 52 | 50 | 48 |
| chest traps | 37 | 52 | 45 |
| highest level reached: 1 / 2 / 3 / 4 / 5 | 27 / 25 / 15 / 17 / 16 | 19 / 19 / 31 / 22 / 9 | 20 / 19 / 20 / 24 / 17 |

Steps out of reach, seeds 0-99. Before (869cde7): 107 in 32 games, seed
76 alone 30; of the 75 gaps between one and the next in a game, 40 were 2
turns or less (the hunt walking back in), and seed 76 had a chain of 23.
After (e49cb23): 49 in 25 games, at most 8 in a game; of 24 gaps, 3 are 2
turns or less and 19 are over 100 (median 1,038 turns); the longest chain
is 3. The close ones are a pirate that moves: the party leaves Lord
British's castle into its reach, steps out, and its next trip fails under
fire.

At 0a4caed two games (13 and 89) were shut in on a strip of coast by a
pirate: every trip failed "under fire" at once, and the planner chose the
next one in the same turn, 3,700 times in all (seed 89 starved there).
The planner has no way to wait for a shooter to move, or to cross its
reach on purpose; the design's "pinned" emergency (walk through, engage)
is that, and it is not built.

Deaths by cause at e49cb23:

| cause | deaths | games | level (median) | health as the errand set out | health as the fight began | steps to a healer | gold in hand | errands on (commonest) |
|---|---|---|---|---|---|---|---|---|
| hunger | 91 | 44 | 2 | 20 | - | 5 | 58 | hunt_hurt (dying) 33, hunt (dying) 24, grocer (dying) 11 |
| poison | 48 | 35 | 2 | 27 | - | 6 | 204 | pay_cure (dying) 22, hunt (dying) 12, sell_weapons_hurt (dying) 4 |
| a chest's trap | 45 | 26 | 1 | 33 | - | 6 | 270 | pay_heal (dying) 11, hunt (dying) 7, hunt 5 |
| a fight: orc | 41 | 24 | 1 | 32 | 56 | 6 | 136 | hunt (dying) 10, pay_cure (dying) 6, sell_weapons_hurt (dying) 6 |
| a fight: thief | 34 | 17 | 1 | 42 | 30 | 8 | 592 | grocer (dying) 6, pay_raise (death) 6, hunt 5 |
| shot by a pirate | 27 | 11 | 1 | 39 | - | 27 | 185 | step_out (under_fire) 11, rest_heal (dying) 6, hunt (dying) 3 |
| a fight: giant | 23 | 15 | 2 | 34 | 38 | 6 | 245 | pay_heal (dying) 7, grocer (dying) 7, hunt (dying) 2 |
| a fight: cutpurse | 17 | 11 | 2 | 34 | 29 | 7 | 178 | hunt (dying) 6, sell_weapons_hurt (dying) 3, pay_heal (dying) 3 |
| a fight: skeleton | 14 | 10 | 2 | 29 | 38 | 6 | 72 | grocer (dying) 2, hunt_hurt (dying) 2, hunt 2 |
| others (12 causes) | 77 | | | | | | | |

The game on paper (seeds 0-199) at e49cb23: 3 won, 197 wiped as a
walkthrough; 0 won, 200 wiped in discovery (b0e3ba6: 177/23 and 156/44).
With none of the measured risks it is 20/180 and 6/194, and with one
figure of the hunt's put back at a time it stays low (its deaths at 11:
7/193; its HP at 0: 11/189; the rate at 892: 3/197). No one figure does
it: the measured rows together bring the paper's opening down to what the
real game shows, 2 parties in 100 at level 5.

## Fix round 2: back on the guessed table

The user chose (2026-12-18) to keep the measured rows as a record and to
put the planner back on the guessed table until it has the pieces those
figures need: food against a plan's length, getting well when poor and
hurt, "pinned", the risk of death, and outfitting. The rows above stay in
`scripts/quest_costs.py` (`OPENING`); `quest_costs.py --apply` prints the
table with them in, but `assets/data/quest_costs.json` holds the guesses
of b0e3ba6, and the game on paper takes its own risks again.
