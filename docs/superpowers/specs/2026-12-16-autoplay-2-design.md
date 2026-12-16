# Autoplay 2.0: needs and ways

**Date:** 2026-12-16
**Status:** design, for the user's approval. No code yet. Plans go on `master`; the code gets its own branch. Nothing here is for 1.0.

Text marked **(user)** was decided by the user. Text marked **(proposed)** is the writer's call, open to correction.

## 1. Why

Today's autoplay wins: 566 of 600 games on 2026-12-15. It got there one rule at a time, and it shows. The controller is 6,969 lines, with 125 remembered variables and well over 100 named numbers across the package. The goal is worked out afresh on every step from a long list of conditions, so parties change their minds: a median of 126 goal changes in a won walkthrough game and 302 in discovery (40 seeds each, the user's party). Most loops fixed in December were two rules taking turns.

The user's aim: "We build other nodes into our logic, but with it all an interconnected graph, not 1,000 competing special cases."

## 2. Goals

1. **Simpler. (user)** This matters more than beating the old one's numbers. A few fewer wins is still a win if thousands of lines are gone and it plays cleanly.
2. **One graph. (user)** Quest items, strength, supplies and knowledge are all nodes in it.
3. **One player. (user)** Walkthrough is discovery that starts with everything known.
4. **Errands are finished. (user)**
5. **Every turn has a reason that can be named**, passes included. **(user)**
6. **Faster, if it comes.** A median walkthrough win takes 32,375 turns today and the fastest of 40 took 26,180. The user guesses about 18,000 is the floor.

**Not goals:** changing any game rule; changing combat; neural nets or language models; matching the old autoplay move for move.

**It would be a failure if:** the planner grew rules for single seeds or single towns; the old controller were copied over and trimmed; or the planner read the real map in discovery.

## 3. Approaches considered

1. **Needs and ways (chosen by the user).** Work back from the end of the quest to the first unmet need and take the cheapest known way to meet it. The costs are estimates and need tuning, but they sit in one place.
2. **A fixed checklist.** The least code, and fine for walkthrough. Discovery learns things in a different order every game, so the special cases would return.
3. **A planner that looks ahead.** Might find the fastest games. It would have to predict fights and treasure, would be slow, and its reasons would be hard to see.

## 4. The model

Five words cover it.

| Word | Meaning | Example |
|---|---|---|
| **Need** | Something that must be true | Everyone wears the Mark of Fire; 4,500 gold; full HP |
| **Way** | One method of meeting a need, at a known place, with its own needs and a cost | Touch the rod in the Fires of Hell, level 8 |
| **Notebook** | Everything the party knows. Ways come from it and from nowhere else | "Yew has a healer" |
| **Errand** | The way being carried out now, and the errands it interrupted | Walk to the fountain, to heal, for the Mark of Fire |
| **Emergency** | One of a short list of things that may interrupt an errand | Someone is about to die |

### 4.1 Needs

A need has a test on the party (is it met?) and a list of kinds of way. There are two sorts.

- **Earned:** once met, it stays met. Marks, Cards, Exotics, level 25, shrine stats, a clue heard, a place found.
- **Packed:** it is used up. HP, MP, food, torches, keys, gems, gold. A packed need is checked **once, at the door**, when the errand that asks for it sets out. It is not checked again on every step.

The end of the quest is a need like any other: EXODUS has fallen.

### 4.2 Ways

A way says where it happens, what it needs first, what it costs, and what carries it out. **A way exists only if the notebook holds what it depends on (user).** Examples:

| Need | Ways |
|---|---|
| HP | a healing fountain already found nearby; cast; rest; pay a healer |
| Cure poison | a cure fountain; cast; pay a healer |
| Gold | raid a dungeon's chests; hunt; sell spare gear |
| Food | any known grocer |
| Everyone alive | cast; pay a healer (which needs gold) |
| Level | see Lord British (needs experience); experience needs fights: raid, clear or hunt |
| Mark of Fire | a rod known to give it |
| A fact or place not known | talk in a known town; buy a pub or oracle line; explore; search a dungeon; peer a gem |

A fountain shows how this stays simple **(user)**. It is one more way to heal. It is free, so it wins when it is near. When it is far or unknown it loses or is not on the list. It needs no rule of its own.

### 4.3 Cost

Cost is in **turns**, the number the player sees. **(proposed)**

- Travel: the trip planner's estimate.
- Doing it: a figure per way (a raid, a rest until healed).
- Gold spent: the turns it takes this party to earn that much. A poor party finds paying dear and a rich one finds it cheap, with no separate rule for either.
- Unmet needs of the way: their own cheapest cost, added.
- Danger: a way the party is too weak for is not dear, it is closed. Its gate says so.

All the figures live in one table, and the recorded games supply the first values.

### 4.4 The notebook

Everything learned adds ways or crosses them off **(user)**:

| What happens | What the party knows now |
|---|---|
| Yew comes into sight | a place to visit and talk |
| It walks through Yew | Yew's healer and grocer: ways to heal, cure, raise and buy food |
| It finds Perinian Depths | a dungeon to raid, clear and search |
| It touches a rod | which Mark that rod gives, and where |
| It drinks from a fountain | heals: a way to heal. Poison: never drink there again |
| It hears "dig on isles" | the Exotics can be looked for |

**Walkthrough is a notebook filled in from the game's data before the first turn (user).** After that the two modes run the same code. Today's notebook already records most of this, and its save format is the starting point.

**One wall holds it all up (proposed):** the planner is handed the party and the notebook, and never a game map. In discovery it cannot cheat, because it has nothing to cheat with. A test enforces this. Carrying out a way does use the screen, as a player's eyes do: the tiles and people in view.

### 4.5 Errands

The party chooses only when it has no errand. Then:

1. Start at "EXODUS has fallen" and collect the unmet needs that stand behind it.
2. For each need that can be worked on, find its cheapest known way, counting that way's own needs.
3. Take the cheapest of those. Ties go by the order in the tree.
4. If it has unmet needs, the first of them becomes the errand, and so on down.
5. Set out. At the door, check what it must have packed. If something is short, getting it becomes the errand and this one waits underneath.

An errand ends when its need is met, when it fails, or when an emergency interrupts it. After an interruption the party goes back to it. A goal is never weighed again in the middle of one.

**When a way fails,** it rests until something it depends on changes: more gold, a new clue, a higher level, or a set number of turns. This one rule replaces the many separate cool-downs of today. Every errand also carries a turn budget, several times its estimate; running past it counts as failing. No loop can outlive that.

**When needs go in a circle,** that way is closed for now. If raiding needs food, food needs gold and gold means raiding, the party falls back on a way with no needs, such as hunting near town. Every packed need must have one such way, however poor.

**When one trip is not enough,** the way meets part of the need and the errand ends. The stats cost several trips to Ambrosia: each trip is one errand, and the next is chosen afresh.

**When a game is loaded,** the party and the notebook are there but the errand is not. The planner chooses again.

**When no way is known,** finding one out is the errand. That is all curiosity is.

**Things by the roadside** such as a chest two steps away are short errands: allowed when the detour is small beside what it brings, and finished once begun.

### 4.6 Emergencies

Only these interrupt **(proposed list)**:

1. **About to die:** a living member's HP is below what the next fight here could take.
2. **Poisoned,** when the poison would kill before the errand ends.
3. **Starving:** food will not last to the nearest known grocer.
4. **No light** in a dungeon, and none to make.
5. **Someone has died,** when there is a way to raise them that the party can pay for now.

An emergency opens the matching need, and its cheapest way is taken from where the party stands. In the user's example, two floors above the Mark with the healer dry and the weakest member at 40%: go to a known healing fountain on this level or one next to it; otherwise leave and heal outside; then come back for the Mark.

A party that cannot meet the need at all carries on. It walks through the fire rather than starve beside it **(user)**.

### 4.7 Moving and reflexes

Below the errand is the part that takes steps: routes, boarding, moongates, shop counters, firing lanes, chests and traps. It may pick how to take the next step. It may not change the errand. If it cannot get on, the errand fails and the planner chooses again.

**Waiting is a way like the others.** It has a place, a cost and a named end: the moongate opens, Dawn rises, MP reaches 20. There is no other kind of pass.

## 5. The gates

Starting values come from today's numbers. The user expects this to be the hard part: the right gates at the right times.

| Before | Earned | Packed |
|---|---|---|
| Mark of Kings | level 5, one member may lag | 10 torches, food for the trip |
| Other dungeon Marks | level for the floor (9 for the deepest) | 30 torches, full HP and MP |
| Digging up the Exotics | a ship | food |
| Dawn's wizard (discovery) | level 12 | 1,000 gold for the guards |
| Ambrosia | Mark of Kings, HP for the sea fights | everyone alive, 150 food each, keys, 4,500 gold for stats |
| Setting out for Exodus | level 25 **(user)**, the shrine stats bought | 200 food each |
| Entering the castle | Marks, Cards, Exotics, the snake passed | full HP and MP **(user)** |

Gates are data in the tree, so changing one means changing a number, and a set of games says whether it helped.

## 6. The tree file

The tree is one data file. Each node has an id, a label, a sentence about it, what it needs (all of these, any one of those), its sort (earned, packed or learned) and its gates. It starts from the 51 boxes of the published quest tree, plus the strength and supply nodes.

Three things read it: the planner, the game's screen, and the published drawing. The party panel shows the live chain: "Walking to the fountain, to heal, for the Mark of Fire."

## 7. What is kept, learned and left

**Kept**, because it states facts or does one job: the shop map (`services.py`), route finding (`nav.py`), the trip planner (`trip.py`), gear choices (`equipment.py`), threat tiles (`threats.py`), the clue table and notebook, the note taker, dungeon sight, the tracer, the batch runner and the moments. Combat is untouched. Each is checked on the way in; any that makes decisions gives them up to the planner.

**Learned from, not copied:**
- The user's rulings, gathered into one short list in the plan: no town fights except Dawn and a prisoner shut in; every dropped chest is picked up short of an emergency; a dungeon visit takes the gold it passes; a healthy party crosses a firing lane and moves on; and so on.
- Every traced failure, as a small test position the new autoplay must get out of: pinned by a squid, the dungeon door, the frigate that never comes, the healer and the dig site taking turns, Dawn with no gold.

**Left:** `controller.py`, the goal ladder in `planner.py`, and `discovery.gate`. The new code is written from this design with those files closed. They are opened afterwards, to ask what was forgotten.

## 8. How we will know

Judged on totals and medians over the six sets of 100 (both modes, three kinds of party), not seed by seed **(user)**. The figures to set beside it are in `docs/analysis/open-questions.md`.

| | Today (2026-12-15) | Wanted **(proposed)** |
|---|---|---|
| Deciding code (controller, planner, discovery, dungeon raid and knowledge) | about 10,200 lines | under 3,000 |
| Wins | 566 of 600 | within about 5 in 100 of it in every set |
| Median walkthrough win, the user's party | 32,375 turns | no slower |
| Goal changes in a won walkthrough game | 126 | under half |
| Turns with no named reason | not counted | none |

The same seed must still replay the same game.

## 9. The order of work

Each stage ends with something to look at, and the user decides whether to go on.

1. **On paper.** The tree file, the notebook and the planner, with no hands. Run it over the recorded walkthrough games and see what it would have chosen at each point, and why. Discovery recordings lack the notebook, so they need new ones.
2. **The opening.** It plays from a new party to the Mark of Kings. This is the hardest test of the gates: 21 of the 31 wipes had nobody above level 5.
3. **The whole walkthrough.** Three sets.
4. **Discovery.** The same code with an empty notebook. Three sets.
5. **The change-over.** When the user is content, 2.0 becomes the autoplay and the old one is deleted. Until then the old one stays the default and the new one is an option.

The old autoplay gets bug fixes only while this goes on.

## 10. Risks

- **The costs could be wrong enough to make silly choices.** Stage 1 shows that before any game is played.
- **Finishing errands could kill a party that should have turned back.** The emergency list is where that gets settled, so it must stay short and be tested by itself.
- **Searching has no known cost.** Nobody can say how long an unheard clue will take. Searches get a plain estimate and a budget, and the recordings correct them.
- **The hands are a large part of the old controller:** counters, locked doors, ships, crowds. Rewriting them will take longer than the planner. Simplicity has to be defended there too.
- **The level 25 and stats gates set the pace.** In the recorded games every quest item was in hand at about half the game. If 2.0 is to be faster, the gain is in how gold and levels are earned, and perhaps in those gates.

## 11. Left to the builder

Names and file layout, the form of the tree file, how turn costs are first estimated, how the note taker's facts are stored, and how the test positions are saved.
