# Autoplay 2.0, stage 1: the quest on paper

2026-12-16. The design is `docs/superpowers/specs/2026-12-16-autoplay-2-design.md`.

Stage 1 is the planner: one quest tree, a notebook of what the party knows, and the rules for choosing the next errand. It presses no keys. To try it, a small simulation plays the errands out: it charges the steps, food, gold and wounds that such errands cost in our recorded games, and rolls dice for the rest.

**A win on paper is not a win in the game.** It shows that in these games the planner always had an errand to send the party on, and that the errands lead to the end. It doesn't show that each one was the right one, or that the party would live through the real thing.

## The totals

200 games in each mode, seeds 0 to 199, the standard party:

| | Won | Wiped | Stuck | Median win |
|---|---|---|---|---|
| Walkthrough | 185 | 15 | 0 | 82,266 steps |
| Discovery | 152 | 48 | 0 | 204,397 steps |

Both modes run the same code. Walkthrough starts with a full notebook, discovery with an empty one.

All the walkthrough losses are in the last castle, where the simulation kills the whole party once in 20 tries, whatever it does. So a few wins more or less are luck.

For scale, the median walkthrough win of today's autoplay, in the real game, was 67,104 steps. The two figures don't measure the same thing, but the paper games are long: in the game below, the shrine stats took 11 trips, and most of the game went on earning gold for them.

## A walkthrough game (seed 0, won)

| Step | Level | What it did |
|---|---|---|
| 0 | 1 | Hunts by Lord British's castle up to level 5, with trips to the grocer and the king |
| 11,176 | 5 | Buys torches and food in Grey, then takes the Mark of Kings from Perinian Depths, level 1 |
| 11,941 | 5 | Captures a ship and digs up the Exotics on both isles |
| 12,122 | 5 | Hunts up to level 9 |
| 18,592 | 9 | Marks of Fire and Force, with a stop at a healing fountain before each, then the Snake |
| 25,894 | 12 | First trip to Ambrosia that gets there: 62 points of stats, and the Cards of Love and Sol |
| 30,456 | 13 | Second trip: 51 points, and the last two Cards |
| 31,503 | 13 | Raids for gold, then Ambrosia, again and again, to level 25 and full stats |
| 85,625 | 25 | Enters the Castle of Death and is driven back |
| 88,702 | 25 | Enters again. Two die, and the others go on |
| 89,003 | 25 | EXODUS falls |

## A discovery game (seed 0, won)

| Step | Level | What it did |
|---|---|---|
| 0 | 1 | Hunts. When food runs low it doesn't know a grocer, so it asks around and finds one in Britain |
| 11,064 | 5 | Spends 360 gold in the pub on clues about what to do next |
| 12,522 | 5 | Lord British tells it about the Mark of Kings |
| 12,840 | 5 | Explores on foot and then by ship, and finds nearly every town and dungeon |
| 28,431 | 5 | Finds the rod of Kings in the Mines of Morinia, and takes the Mark |
| 29,358 | 10 | Looks for where the Exotics are: dungeons, towns, the sea, people behind locked doors |
| 77,864 | 25 | Dawn's wizard tells it. It digs them up |
| 78,467 | 25 | Searches dungeon after dungeon for the Mark of Fire. The gold goes on healers, the oracle and Dawn's guards |
| 121,960 | 25 | Takes the Marks of Fire and Force, and the Snake's at 141,770 |
| 144,560 | 25 | Ambrosia, again and again, with hunts and raids between to pay for it. It finds the shrines as it goes |
| 204,725 | 25 | Enters the Castle of Death. One is badly hurt, and is healed by magic there |
| 205,473 | 25 | EXODUS falls |

Most discovery games that are lost are not lost in one bad fight. A poor party loses members faster than it can pay to raise them.

## What changed from the design, and why

The whole list is in the design, sections 4.5, 4.6 and 5. The ones that matter most:

- **The quest is looked at again whenever an errand ends.** If something earlier in the tree can now be done, the party does that. An errand under way is still finished.
- **Getting free comes before everything but being under fire.** A party that can't move can't walk to a healer.
- **Healing comes first, with whatever is on tap.** Nobody goes hunting or selling near death unless there is no other way out. If food runs out in the middle, that is simply the next emergency.
- **Food is shared out before anyone walks to a grocer or healer.** Members starved while others had food.
- **Starving is over at 50 food, not at a full pack.** A broke party saved up for the full pack and starved beside the grocer.
- **Food is packed last.** Packed sooner, it was eaten while the rest was fetched.
- **A failed errand rests for ten times its own length, at most 2,000 steps.** This one rule replaces today's many separate delays.
- **A short raid was added:** the top three floors, with a light pack, for a party too poor for a full one.

## What the paper can't show

- **Much of the danger never happens on paper.** Being under fire, pinned or shut in never comes up, and the dark hardly does. Only small tests cover what the planner does then.
- **Getting there always works.** The ship is never lost, and a moored one serves from anywhere. Towns, shops and healers are always reached.
- **Most of the dice are guesses.** Only the death rates of hunts, raids and Marks are measured. Wounds, deaths on the road, the last castle and how often an errand fails are guesses.
- **Any poison counts as an emergency.** The design says only poison that would kill. The simulation has no HP turn by turn, so it sees more trips to be cured than there should be.
- **"Dying" and "starving" are fixed lines** (25% of HP, 25 food), not what the next fight could really do.
- **Some figures are estimates.** The recordings tell us little about searches, locked rooms or the wizard, and the death rates come from the old autoplay's discovery games.
- **Ashes cost 900 gold to recall, and the oracle's dearest line costs 900.** A poor party can be held up by either for a long time.
- **Gear is never bought.** A dagger and cloth count as geared, and the simulation has no gear in chests. So selling spare gear is covered by tests only: no paper party ever had any.
- **A party can still hunt near death,** either because it has no food or gold to rest and no magic, or because its rest has failed and it can't pay a healer. It happened in 57 of the 200 discovery games, 395 hunts in all, and in one walkthrough game.
- **The last castle takes no longer in discovery** than with everything known. It should.

## The size of it

| | Lines |
|---|---|
| Planner, notebook, tree reader, costs | 1,374 |
| The tree itself (data) | 359 |
| The simulation and its script | 1,180 |
| The cost table (data), and the script that measures it from recorded games | 975 |
| Tests | 4,666 |

The part that decides, `planner.py`, is 480 lines. The design allowed 1,500.

## What comes next

Handz, the part that presses the keys, in the design approved on 2026-12-16. It is all new code: nothing is borrowed from the old controller. Its first stage walks a party to Lord British to level up. Its third, a new party reaching level 5 by itself in the real game, will be the first true test of the planner too.
