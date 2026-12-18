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

## The cost table's rows at levels 1-4

Measured from the same games (each errand's keys, the walk there taken off
by the planner's estimate; medians, `exp` a mean; poisoned, died and hurt
in 1000 outings). See `scripts/quest_costs.py`'s `OPENING`.

| key | outings | steps (guess) | steps | gold | food | hp | exp | healed (guess) | healed | poisoned | died | hurt |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hunt | 3,958 | 270 | 55 | 27 | -16 | 2 | 5 | 0 | 2 | 42 | 18 | 77 |
| town | 1,515 | 136 | 80 | -104 | 0 | 6 | 3 | 100 | 1 | 18 | 35 | 74 |
| rest_heal | 232 | 160 | 641 | 0 | -64 | 48 | 2 | 130 | 16 | 56 | 13 | 9 |
| cast_heal | 449 | 32 | 8 | 0 | 0 | 38 | 0 | 14 | 15 | 0 | 0 | 0 |
| sell | 35 | 540 | 88 | 150 | 0 | -24 | 9 | 0 | 0 | 29 | 171 | 0 |
| rest | 4 | 40 | (13) | | | | | | | | | |
| cast | 0 | 6 | - | | | | | | | | | |

`rest` (4 outings) and `cast` (none at levels 1-4) are too few to measure
and keep their guesses. A town's `healed` is the table's rule (a healer's
fee heals one member), not the median of every town errand, most of which
are a grocer or Lord British.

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
