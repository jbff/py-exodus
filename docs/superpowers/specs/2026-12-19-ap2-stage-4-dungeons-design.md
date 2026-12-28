# Autoplay 2.0, stage 4: dungeons (design)

Date: 2026-12-19. Status: built, and on `master` since 2026-12-26; the gates as they are now are in [the main design](2026-12-16-autoplay-2-design.md), section 5. Branch `autoplay-2`. Follows stage 3, "the opening" (closed at f222fd8: a new party reaches level 5 in about 98 games of 100).
Text marked **(user)** was decided by the user; the rest is the writer's call, open to correction.

## Intent

A party can do anything a later goal might need it to do in a dungeon **(user)**: light a torch, climb and go down ladders, peer with a gem, walk the levels and get round what is known to be in the way, fight there, open chests, drink at the good fountains for what they are good for and never at the bad ones, touch rods, and leave when the dark, a death or an emergency says so. Stage 4 is dungeon competence, not a trophy: later stages (the other Marks, Ambrosia, the end) send the party down and must find it able.

Stage 4 itself uses that competence for what the party needs next: the **Mark of Kings**, without which Lord British raises nobody past level 5, and **raids** for gold and experience. The other dungeon Marks (Fire, Force, Snake) wait for later stages, as they come after ships and the Exotics in AP1's games **(user)**.

Before the dungeons, the two pieces held over from stage 3 **(user, order agreed 2026-12-18/19)**: food for the trip, and risk in the costs.

## Goals

1. **Food for the trip (round 1).** The planner weighs food against the length of an outing and against what the party earns. It does not stock food ahead of gear, and it does not spend its last gold on food it will not live to eat. This is where the hunger spirals of stage 3's last batch (seeds 9 and 25 at 74a172b) are fixed: a party with little gold that keeps buying food and keeps having its hunts dropped.
2. **Risk in the costs (round 2).** The chance of a death is a cost the planner weighs, not a wall. The first users: opening a chest by hand (today walled off below 85 HP for everyone, so a starving party dies beside unopened chests; "opening it could kill everybody; not opening it WILL kill everybody" **(user)**), the gold in a chest when a danger needs it, and how many squares of cannon fire a walk is worth.
3. **The dungeon hands (rounds 3 and on).** Eyes for the first-person view, a walk through levels and ladders, torches, the gem, fights below ground, chests, fountains, rods, and leaving. Each ends done or failed with a true reason.
4. **The dungeon day.** Like stage 2's town day: trials that start a party at a set place in a set dungeon with one job (reach the rod, drink at a known healing fountain, climb out in the dark, raid a level and come back), each ending done or failed with a true reason.
5. **The ways switched on.** Raid, search, touch and drink are opened to the planner (today they are closed in `player/orders.py`). The tree's packs for them already exist: everyone alive, torches, food for the floors, level for the floor.
6. **Real games.** A party from a new game plays through the opening, takes the Mark of Kings, and goes on levelling with raids. The finish line for the batch is set when the dungeon day works, from what it shows.

## Non-goals

- The other dungeon Marks, ships, moongates, the Exotics, Ambrosia, the end of the game.
- Discovery mode. Stage 4 plays in **walkthrough**: every dungeon level is known from the game's data, as towns are today **(user: "your pick is fine")**. The dungeon eyes record what they see, so stage 7 can build discovery on them.
- Tuning for a better win rate. Fix what is stupidly broken; don't chase a dip; later stages change the balance **(user, 2026-12-19)**.

## Anti-goals (a failure even if it works)

- A tug-of-war patch: a gate, counter, tracker or loop-breaker whose job is to stop two of our own parts undoing each other **(user rule, 2026-12-17)**.
- A value with two homes **(user rule, 2026-12-18)**.
- A member picked by class ("Thief first, then...") rather than by a score from the game's own numbers **(user rule, 2026-12-19)**.
- The hands deciding anything: they carry out, the planner decides **(the design)**.
- AP1's dungeon code copied, or its structure, counters or thresholds taken over.

## Constraints

Everything in stage 3's `constraints.md` carries over, among them: shots are a route cost, never a wall, and there is no shooter emergency; nobody passes a turn in a shot's reach, nor ever without a named end; food is packed only for outings that leave a town a while, never for a shop errand; only the keyboard sends keys; at most two counts in the hands (the order's tries and Go's headway); no file over 400 lines and `planner.py` no bigger than 520 (guides since, not limits: [the stage 6 design](2026-12-21-ap2-stage-6-ambrosia-castle-design.md), section 10); the game's rules, messages and dice unchanged; tests only of what the game can produce; push only on the full suite's exit code 0.

## Approaches

- **A. Surface first, then dungeons.** Food, then risk, then the dungeon hands, the day, the ways, real games. Each round measured on today's games; dungeons arrive on sound food and risk. The largest unknown starts last.
- **B. Dungeon hands first.** The hard part early, but the hunger spirals stay meanwhile, and food and risk are surface problems first anyway.
- **C. A, with the dungeon hands designed alongside (chosen, user).** While rounds 1-2 change the code, one design agent (Fable) reads the game's dungeon code and AP1's dungeon files (`autoplay/dungeon_raid.py`, `dungeon_knowledge.py`, `nav.py`) for facts only, the way stage 3's Task 9 did: what AP1 learned and why, never its code. It writes the dungeon hands' design on paper and touches no code. Building it starts when round 2 lands. One builder in the code at a time; the long design time is off the critical path.

## How each part is proven

- Rounds 1-2: 100 real games of the opening (`watch_ap2`), against f222fd8; and the lost seeds traced, for anything stupid.
- The dungeon hands: the dungeon day, as the town day proved the town hands.
- The ways: paper games for the numbers, real games for the rules **(user, 2026-12-18)**.
- Every round: a review; at the end, one whole-stage review that lists every gate, counter and flag for the user, as stage 3's did.

## Tooling (user idea, 2026-12-19)

A **second opinion from AP1**: when AP2 makes a doubtful decision on Sosaria, save the whole state there (party, square, monsters, dice), run AP1 from it for a few hundred turns, and log its choices. Both start from one world, so their first decisions compare. Built when it is first wanted, likely in round 1 or 2.

## Facts the plan rests on (from the game's data)

- **What walkthrough knows of a dungeon:** every level's layout, its ladders, its fountains by kind (heal, cure, poison, acid) and its rods by Mark, read from the game's maps by `quest/fill.everything` before the first turn. Monsters come at random, so they are known only when seen. "What is known to be in the way" is the map's fixed things; monsters met are a fight or a route cost, as on Sosaria.
- **The Mark of Kings:** rods that give it lie in several dungeons, some on the first level (for example in the first dungeon). A level-5 party can reach one cheaply; that is the first real use of the dungeon hands.
- **Fountains and rods in walkthrough:** each one's effect is known; drinking or touching is a choice by the planner, not a gamble.

## The writer's calls (open to correction)

- **When a round lands:** it is measured (100 real games) and its lost seeds traced. A drop is traced, never chased; it blocks the round only if the trace shows something stupid (user rule).
- **Pricing a death:** a member's death costs what bringing them back costs (the raising's gold, through the cost table's steps for earning it, and the walk to a healer); a whole party's death is the game lost. A risk is weighed by its chance against the chance of what the other choice costs, so a chance of a wipe beats a sure starvation (user: "a chance of death beats a sure one").
- **Counts in the dungeon hands:** the same two as everywhere (the order's tries and Go's headway). A design that needs a third stops and comes to the user.
- **Where new rules live:** needs, ways, packs and lines in the tree's JSON; the planner names no node.
- **The AP1 second opinion:** optional, built in the round that first wants it.

## Left to the builder

The form of the dungeon eyes and of the dungeon walk; the names of new needs and ways in the tree; how the food against an outing's length is put (a pack sized by the cost table's steps, or a need of its own); how risk is priced (a death's cost in steps, from the measured outcomes); the dungeon day's trial list; file names.
