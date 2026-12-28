# Autoplay 2.0, stage 5: ships and moongates design

2026-12-20, corrected 2026-12-21 after a check against the game's code and a count of ships in 48 real games. Your rulings of 2026-12-21 are in (section 7). Built, and on `master` since 2026-12-26. Changed later: a hunt for a ship goes round the coasts (2026-12-25), and is over once the party is aboard one on Sosaria (2026-12-27).

**(user)** marks a ruling of yours. **(map)** marks something I worked out on the game's map, without playing a game. The rest is my call. Code references are in the appendix.

## 1. What you will be able to watch

A party that:

- remembers the frigate a pirate left it, and goes to it when it needs a ship;
- boards, sails, waits when the wind is against it, and lands;
- digs up both Exotics as soon as it has a ship, every member at both sites;
- takes the Mark of Kings, grows to level 9, then takes the Marks of Fire, Force and the Snake;
- uses a moongate when that is the better way, or the only one.

**Four facts that shape the stage**

1. **One ocean joins everything we need (map):** Britain's bay, both dig islets, the Snake's island, Fawn, Death Gulch, the serpent and the whirlpool. The bay is 3 steps from where a new party starts.
2. **Pirates are rare.** The game makes a new one about every 1,640 turns from level 5, and none while the map holds its 32 monsters. In 48 real AP2 games a pirate fight on foot came about once in 3,100 turns.
3. **Most parties already have a frigate, and forget it.** Every pirate fought on foot leaves one. By the Mark of Kings 37 of the 48 games had one or more, 36 of them with one that could be boarded on foot, typically about 40 steps from Perinian's door. By the end of the run (level 6) it was 40 of 48. The whirlpool took 10 of 122.
4. **In walkthrough only the Snake can use a moongate, and a ship gets there too.** Nothing before stage 7 has to have gates.

## 2. Three ways to do it

**A. One walk that can cross water (my pick).** The part that walks the party (*Go*) gets a bigger map in its head: land, sea, "board here", "leave here", "this gate, at this moon". An errand still says only "be at the dig site". Go finds the whole way.

- For: every errand can cross the sea at once, a trip to a healer included. The planner does not change. The hands' design already describes Go this way.
- Against: Go gets bigger, and is the hardest part to test.

**B. Each leg is an errand.** "Walk to the ship", "sail to the islet" and "wait for the gate" become needs and ways in the tree.

- For: each leg shows in the panel and can fail by itself.
- Against: almost every way would need a "be on the right shore" gate, and the planner may not see the map, so it can't tell which shore. It is also at its size limit.

**C. Sea lanes as data,** like the hunting circuits.

- For: the least code.
- Against: it breaks when the ship lies somewhere else, and discovery would have to start again.

You picked no search for a ship: the hunt is the way to one (section 7).

**Land first.** Go looks for a way on land, as today. Only if there is none does it take the cheapest way by ship or gate (section 7).

## 3. The parts

Sizes are my estimates, in lines.

### 3.1 Getting a ship, and knowing where it is

- **The planner is told:** "we have a ship" when the party is aboard, or knows of a frigate it can walk to and step onto. One function answers this, for the hands and the planner both.
- **The memory** is the parked ship in the notebook, by map, as the approved hands design says. (The map in the head is not saved with the game.) A frigate seen is written down; one whose square is seen empty is struck out. Most parties need nothing more than this.
- **A party with no ship** goes on with the hunts it needs for level 9 anyway, and takes the ship when one comes (user, 2026-12-21). In the tree, the hunt is the way that meets the `ship` need; if everything else is done, it hunts on for that alone. Since 2026-12-28 a ship the moongates lead to is one it has (`gates.has_ship`), as the walker goes to it.
- **A capture at a place** is needed in stage 6: on Ambrosia the only ships are won from pirates that stay where they are. It is built there, not here.
- **Exists:** the hunt, the circuits, the pirate fight, the `ship` need. **New:** the memory.
- **Not opened by accident:** the healer's passage by sea (`capture_hurt`, `pay_raise_sail`, `pay_recall_sail`) hangs on the same switch as `capture`; each is opened on purpose or stays shut.
- **Size:** hands about 40, outside 45.

### 3.2 Sailing and the wind

- **The planner is told:** nothing new.
- **The hands** step onto the frigate, B, sail, X beside the shore, step off.
- **Wind:** read from the panel. One heading is blocked about a third of the time (12% calm, 22% headwind). If another heading gets the party just as close, it takes that. In a full calm (12%) no heading is open, and it waits for the wind: a pass with a name. A roll comes about every 10 turns. The turns the wind holds the ship do not count against Go's 30 turns without headway (user, 2026-12-21: 4 of 80 real legs were given up for bad wind alone).
- **The whirlpool:** Go keeps off its square and those round it, unless it was sent there. It is priced as a danger, high enough that Go goes round it whenever there is a way round; touching it lands the party in Ambrosia. **And no ship is left for it (digs 2026-12-25, every isle and all chests 2026-12-26):** a party that comes to dig does not leave its ship while the whirlpool is in sight (user, 2026-12-25). For a chest it does not either, on the mainland too: with the whirlpool in sight no chest is chosen that the party would leave its ship for, and that is asked afresh at every step. (Until 2026-12-26 it reckoned whether the whirlpool could get to the ship first.) The walk to an isle fails as "by the whirlpool", about the square it stands on: the party stays aboard and takes its next errand, and digs when it comes by again. Worked out at the look, nothing kept. Towns and dungeons, where the stay has no known length, are as they were.
- **Chests on the shore** seen from the ship: the party lands, opens the chest and boards again **(user: always picked up, short of an emergency)**.
- **Exists:** the route finder already takes a craft. **New:** the rest.
- **Size:** hands 165.

### 3.3 Sea fights and their price

- Serpents come from level 4 and Men-o-War from level 6. Neither leaves a chest, the Man-O-War poisons, and no fight can be fled. A pirate beaten from aboard leaves no ship.
- **Shots** are already priced on every route, at sea too.
- **Fights:** 100 recorded games of the old autoplay give about 1.3 fights and 40 HP for the whole party per 100 squares sailed, and 22 HP more from shots; one death in 47,000 squares. Most were land monsters met along the coast. That figure goes in the cost table, and round 3 replaces it with AP2's own.
- **The cannon (user, 2026-12-21):** in a full calm, when a monster is in line within three squares, the party fires instead of passing. The turn is spent either way; a shot sinks a pirate one time in four and anything else one time in two. With nothing in line it waits for the wind.
- **Size:** hands about 15.

### 3.4 Moongates

- **The planner is told:** nothing new. A place reached by gate gets its own surcharge in the cost table, apart from the ship's.
- **The hands** read the two moons, know which gate opens when and where it leads, and walk there. They wait **beside** it until the gate is nearly due, and only then step on (user, 2026-12-27; it was on it before). So a wrong moon carries nobody off, and a party that has stepped out of a pirate's fire has no reason to step back into it: in the tournament 18 parties died stepping on and off one site, as the pirate was out of sight from the square beside it.
- **The wait** has a name, the moongate: at most about 95 turns, about 45 on average. The moons say how long it is, so the wait is its own step with that known end, not a walk without headway.
- **The Snake by gate:** (8,8) at phase 1 lands 3 steps from the dungeon's door. The moons stand still below ground, so the gate home, (57,46) at phase 3, opens within 8 turns of coming out. By ship the island is 70 to 72 squares from Britain's bay, and 24 from the armour's islet.
- **Exists:** Go walks round open gates. **New:** taking one.
- **Size:** hands 90. The moon table moves to one small file that the game and the hands both read (30, outside).

### 3.5 The Marks of Fire, Force and the Snake

The touching job works; stage 4 proved it with Kings. What is new is depth: all these rods are on level 8. The tree already asks for level 9, 30 torches, full HP and healers' magic.

Cheapest ways in, one way **(map)**:

| Mark | Dungeon | Keys | On the way |
|---|---|---|---|
| Fire | **Mines** | 45 | nothing |
| Fire | Perinian | 55 | 1 strange wind |
| Fire | Fire | 182 | 4 winds |
| Force | **Doom** | 113 | nothing |
| Force | Fire | 159 | 3 traps, 2 gremlins, 5 winds |
| Snake | Snake | 148 | 1 trap, 5 winds |

- **Two Marks in one visit is not worth building.** In the Dungeon of Fire the two rods are 112 keys apart, past gremlins. Two clean trips are better.
- **A flaw to fix:** the planner compares rods by distance and by what the dangers cost in gold. It does not see how long the way below is. Today it picks the Dungeon of Fire for the Mark of Fire (182 keys, where Mines takes 45). The hands' route knows the true cost, and the trip estimate should pass it on **in place of** the flat charge by level, not on top of it.
- **The Snake's way asked for a ship** until the gates were built; it asks for none now.
- **Size:** hands 0, outside 30, and data.

### 3.6 The digs

- **The planner is told:** the Exotics are two needs, weapon and armour, each with its own site. Today they are one need with two sites, which works but stutters: a second order at the first site fails before the other is tried.
- **The hands:** at the site, each member who lacks the piece digs, one turn each.
- **When (user, 2026-12-21):** as soon as the party has a ship. In discovery, also only once it has the clues that tell it where and how to dig.
- **Under a dragon's fire** the party still digs, for a dig is not a pass: four digs and it leaves. The one game on record lost at the armour's islet (the old autoplay's seed 94) stepped to and fro there for 25 turns. No level or HP line of its own: a shooter in sight is priced by the one risk rule, as everywhere.
- **Exists:** the sites, the packs. **New:** the job.
- **Size:** hands 30, outside 10.

### 3.7 Does it fit?

| | Lines |
|---|---|
| Hands today | 2,854 |
| Ship memory, sailing, wind, cannon, digs | about +250 |
| Moongates | about +80 |
| **Hands after stage 5** | **about 3,185** |

**No, not in 3,000**, even without gates (about 3,105). Stage 6 may need 250 more, plus the capture. The limit went to 3,500 (section 7), and has been raised since: see the stage 6 design, section 10.

- `planner.py`: no growth. A round that finds it must grow stops and comes to you.
- New jobs get a file of their own, as two hands files are near their 400. `quest/view.py` is at 389.
- Outside the hands: about 115 lines, plus a script of trials.

## 4. What stage 6 needs from this stage

- **Sailing to a goal that moves,** the whirlpool. Go already follows moving goals.
- **Ships remembered per map.** The way home from Ambrosia is now settled. No ship waits there. The party walks 91 turns to a pirate in the western lake (no key), or takes the southern one and passes a water door (one key, quicker), then sails to the way out and comes home aboard. Only three pirates are there and none comes after them, so none may be sunk.
- **Two captures there,** one in the south and one in the north bay, to reach all four Cards. The tree's 8 keys are enough.
- **No price for the ship the whirlpool takes:** the party comes home in another.
- **All four Marks and both Exotics.** The yell at the serpent is stage 6's.

## 5. The build order

The "sea day" is a set of trials like the dungeon day's: a party at a set place with one job.

| Round | Built | You watch | Proof |
|---|---|---|---|
| 1 | Ship memory, boarding, sailing, wind, landing | A party by Britain's bay sails to Fawn and home | Sea-day trials in every wind, with fights between any two keys, and with the ship gone |
| 2 | Digs, whirlpool, chests from the ship, the cannon in a calm | Both Exotics dug up in one voyage | Trials: three dragons by the armour's islet; becalmed near a pirate |
| 3 | Ships and digs opened to the planner | Real games: a remembered ship, the digs, Kings | 16 seeds, then 100 if you say so. Measured figures replace the guesses |
| 4 | Fire, Force, and the Snake by ship | A party goes to level 8 and comes back | Trials to each rod, then real games. The raid's real cost is measured here too, as you decided |
| 5 | Moongates | A party without a ship goes to the Snake and back | Trials from all 24 moon phases |
| 6 | Whole-stage review | Games from Kings to all Marks and Exotics | Every gate, count and flag listed for you |

## 6. Risks

1. **Go becomes the new controller.** The guard: finding the way stays apart from pressing the keys, land trips run as today, and Go remembers only its route.
2. **No pirate comes,** and the Exotics come late. 11 of 48 games had no ship by the Mark of Kings. How many have none by level 9 is not known; round 3 counts it. If it is many, a better coast circuit is data, simulated and shown to you first.
3. **The party lands in Ambrosia by accident.** A becalmed ship can't dodge the whirlpool. Until stage 6 such a game is stuck, and the runs must report it as that.
4. **The whirlpool takes a moored ship.** The party finds it gone and needs another. On a dig islet it would be stranded, but only a few turns are at risk. (It happened: discovery seed 1044, 2026-12-25, stranded to the turn limit. See "no ship is left for it" above.) A way on foot may lead over empty ships, from one to the next; it is no way any more once one of them is gone, like the ship it was to go aboard, and Go takes a new one at that look (discovery seed 1079, 2026-12-25: it got off to walk over two that were gone, and the whirlpool took its own).
5. **Level 8 is too hard at level 9.** Nobody has seen AP2 try. If it fails, the answer is a number in the tree, not a rule.
6. **Speed.** The larger search must run only when a route is chosen, never at every key.

## 7. Your rulings (2026-12-21)

1. **No ship when one is needed:** the party goes on hunting and takes one when a pirate leaves one. No errand of its own.
2. **The Exotics:** as soon as the party has a ship; in discovery, also only with all the clues to find and dig them.
3. **A full calm:** fire the cannon if a monster is in line, else wait for the wind.
4. **Moongates:** in this stage, as the last building round.
5. **The hands' limit:** 3,500 lines, that day. The 3,000 was a goal, set to keep the new code much smaller than the old.
6. **The ship:** only when there is no way by land. A party already aboard lands where the whole way left is cheapest.

### Already answered before

- **Which rods, and two Marks in one visit?** The map: Mines and Doom, two trips.
- **Dig with someone dead?** Everyone alive for every sea errand **(user)**.
- **Where to leave the ship?** Beside the landing. In December you ruled that being without a ship is not to be worked on. That was about Death Gulch; I read it as covering this too.
- **Hull, the wind's roll, how gates and the whirlpool work, a shooter emergency:** all ruled.

## Appendix: where it is in the code

`OW` is `py_exodus/screens/overworld.py`. The groundwork file has the rest.

- Frigate left by a fight: `combat/arena.py` `_place_encounter_reward`. Board and leave: `OW` `_board_transport`, `_exit_transport`.
- Wind: `world/realtime.py` `roll_wind` (12% and 22% are its long-run odds); `OW` `_move_avatar`.
- Pirate rate: `OW` `_spawn_wandering_creature`, `_ORIGINAL_SPAWN_TABLE`, over 1,668 water and 1,062 grass squares.
- Cannon: `OW` `_fire_cannons`. Whirlpool: `_move_whirlpool`, `_check_whirlpool_engulf`. Gates: `_check_moongates`, `moon_phases`.
- Digs: `special_commands.py` `do_dig`. Shots: `world/shots.py`. HP by level: `entities/character.py` `max_hp_at`.
- Go: `hands/go.py`, `route.py`, `chart.py`; hands design 3.2. "Moored": `quest/from_game.py` `view_of`, never passed by `player/view.py`.
- Trip estimate: `player/trips.py`, `entities/risk.py` `crossing`. Closed ways: `player/orders.py`.
- Map figures: flood fills, and `hands/below.find` with a made-up party of four.
- **Not confirmed:** what AP2 itself loses at sea; how many parties have a ship by level 9; whether level 9 is enough for level 8. The check: `stage-5-draft-check.md`. The ship count: `stage-5-frigate-count.md`.
