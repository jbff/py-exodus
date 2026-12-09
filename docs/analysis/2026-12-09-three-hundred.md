# 300 games of every kind (2026-12-09)

After the shops went to the C64's flow and words (1639636) and the game data
moved to py-exodus's own JSON (70f6d9f), every batch was run again and
extended to 300 games, all on commit `70f6d9f`. Standard party: world seeds
1-300. Random-ish and truly random parties: world seed 0, party seeds 0-299.
Raw data (not in the repo): `traces/2026-12-09-canonical-<seeds>-70f6d9f`
and `traces/2026-12-09-parties-<kind>-seed0-<parties>-70f6d9f`. No game
crashed.

## Per hundred

| Party | Games | Won | Wiped | Step cap | Median winning game | Earlier run |
|---|---|---:|---:|---:|---:|---|
| Standard | seeds 1-100 | 99 | 1 | 0 | 71,055 | 99 (7fe51fa) |
| Standard | seeds 101-200 | 95 | 5 | 0 | 69,953 | 95, same five seeds (3ff34c3) |
| Standard | seeds 201-300 | 96 | 3 | 1 | 70,133 | new |
| Random-ish | parties 0-99 | 96 | 4 | 0 | 81,940 | 96 (d2b3fe1) |
| Random-ish | parties 100-199 | 99 | 1 | 0 | 82,198 | 99 (3ff34c3) |
| Random-ish | parties 200-299 | 98 | 2 | 0 | 77,442 | new |
| Truly random | parties 0-99 | 38 | 62 | 0 | 79,328 | 38, every game the same outcome (d2b3fe1) |
| Truly random | parties 100-199 | 44 | 56 | 0 | 84,171 | 44 (3ff34c3) |
| Truly random | parties 200-299 | 42 | 58 | 0 | 80,036 | new |

## All 300

| Party | Won of 300 | Median winning game | Losses at level 5 or under |
|---|---:|---:|---:|
| Standard | 290 | 70,204 | 5 of 9 wipes (plus the seed 266 loop) |
| Random-ish | 293 | 80,496 | 6 of 7 |
| Truly random | 124 | 81,593 | 166 of 176 |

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
4. **Late truly random wipes are few:** 4 of the third hundred's 58 losses
   came past level 5 (parties 207, 209, 225, 297).
