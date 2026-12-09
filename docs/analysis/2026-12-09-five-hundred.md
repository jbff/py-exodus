# 500 games of every kind (2026-12-09)

After the shops went to the C64's flow and words (1639636) and the game data
moved to py-exodus's own JSON (70f6d9f), every batch was run again and
extended to 300 games on commit `70f6d9f`, then to 500 on `3fc2c5f` (the
same game plus the Mark of Kings food fix, finding 3; c86608f onward
changed only the screens). Standard party: world seeds 1-500. Random-ish
and truly random parties: world seed 0, party seeds 0-499.
Raw data (not in the repo): `traces/2026-12-09-canonical-<seeds>-<commit>`
and `traces/2026-12-09-parties-<kind>-seed0-<parties>-<commit>`. No game
crashed.

## Per hundred

| Party | Games | Won | Wiped | Step cap | Median winning game | Earlier run |
|---|---|---:|---:|---:|---:|---|
| Standard | seeds 1-100 | 99 | 1 | 0 | 71,055 | 99 (7fe51fa) |
| Standard | seeds 101-200 | 95 | 5 | 0 | 69,953 | 95, same five seeds (3ff34c3) |
| Standard | seeds 201-300 | 96 | 3 | 1 | 70,133 | new |
| Standard | seeds 301-400 | 97 | 3 | 0 | 70,171 | new (3fc2c5f) |
| Standard | seeds 401-500 | 97 | 3 | 0 | 70,625 | new (3fc2c5f) |
| Random-ish | parties 0-99 | 96 | 4 | 0 | 81,940 | 96 (d2b3fe1) |
| Random-ish | parties 100-199 | 99 | 1 | 0 | 82,198 | 99 (3ff34c3) |
| Random-ish | parties 200-299 | 98 | 2 | 0 | 77,442 | new |
| Random-ish | parties 300-399 | 100 | 0 | 0 | 80,775 | new (3fc2c5f) |
| Random-ish | parties 400-499 | 98 | 2 | 0 | 79,608 | new (3fc2c5f) |
| Truly random | parties 0-99 | 38 | 62 | 0 | 79,328 | 38, every game the same outcome (d2b3fe1) |
| Truly random | parties 100-199 | 44 | 56 | 0 | 84,171 | 44 (3ff34c3) |
| Truly random | parties 200-299 | 42 | 58 | 0 | 80,036 | new |
| Truly random | parties 300-399 | 42 | 58 | 0 | 80,637 | new (3fc2c5f) |
| Truly random | parties 400-499 | 42 | 58 | 0 | 82,974 | new (3fc2c5f) |

## All 300

| Party | Won of 300 | Median winning game | Losses at level 5 or under |
|---|---:|---:|---:|
| Standard | 290 | 70,204 | 5 of 9 wipes (plus the seed 266 loop) |
| Random-ish | 293 | 80,496 | 6 of 7 |
| Truly random | 124 | 81,593 | 166 of 176 |

## All 500

| Party | Won of 500 | Median winning game | Middle 80% of wins | Losses at level 5 or under |
|---|---:|---:|---|---:|
| Standard | 484 | 70,347 | 60,754 to 84,929 | 9 of 15 wipes (plus the seed 266 loop) |
| Random-ish | 491 | 80,384 | 63,880 to 105,344 | 7 of 9 |
| Truly random | 208 | 81,529 | 61,421 to 109,299 | 274 of 292 |

The rates hold steady from hundred to hundred (standard 95-99, random-ish
96-100, truly random 42-44 after the first hundred's 38): 500 games pin
them to about a point either way for the first two kinds.

## Findings

1. **The shop and data changes did not move the results.** Every earlier
   hundred won the same number of games; the truly random hundred that was
   compared game by game ended every game the same way.
2. **Standard-party wipes are all early:** nine wipes, all before step
   31,000, at levels 1-10 with the Cleric behind.
3. **One loop, fixed:** standard seed 266 reached level 5 with no food and no
   gold, and the Mark of Kings sent it into Dardin's Pit, where the starving
   exit sent it straight out, for 180,000 steps (entering and leaving pass no
   turns, so nobody starved). The later Marks already sent such a party to
   grind for gold (cab7a2a); the Mark of Kings now does too. Seed 266 then
   wins at 79,350 steps; seeds 25 and 45 replay step for step.
4. **Late truly random wipes are few:** 18 of 292 losses came past level 5,
   all before step 63,000.
5. **The fourth and fifth hundreds (3fc2c5f) add nothing new:** no loops or
   step caps. Standard-party wipes stay early (steps 8,400 to 35,942, the
   Cleric behind); random-ish party 408 wiped at levels 5-6 with no gold at
   step 43,659 (not traced).
