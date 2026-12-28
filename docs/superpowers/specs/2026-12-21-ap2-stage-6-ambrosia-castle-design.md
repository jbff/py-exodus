# Autoplay 2.0, stage 6: Ambrosia and the Castle of Death

2026-12-21. The design, with the user's rulings of today in it. Approved by the user on 2026-12-21. Built, and on `master` since 2026-12-26.

**Changed since.** Trips for stats go with 9,000 gold, and only the first, for the cure, with 4,500 (user, 2026-12-27). In the Castle a death does call the party out while it does not know the way to Exodus (user, 2026-12-24), and a monster in the only way on is fought (user, 2026-12-26): the main design, 4.6. The "standard party" here is the one of that day, a Thief, a Fighter, a Cleric and a Wizard, which Autoplay 1.0 keeps; Autoplay 2.0's own is a Thief, a Barbarian, a Thief and a Druid since 2026-12-27.

**(user)** marks a ruling of yours. **(map)** marks something I worked out on the game's maps with a flood fill, without playing. **(odds)** marks arithmetic from the game's formulas, not a played game. **(drift)** marks a simulation of the whirlpool's drift alone on the game's map, with no game played. The rest is my call. `OW` is `py_exodus/screens/overworld.py`.

## 1. What you will be able to watch

A party that, once it has its Marks, Exotics and a ship:

- finds the whirlpool and sails into it;
- on Ambrosia wins a frigate from a pirate, gives gold at the shrines, searches each shrine it visits for its Card, and sails home through the way out;
- goes again until the stats are bought, and once more for any Card still missing **(user, 2026-12-16)**;
- at level 25 sails to the Great Earth Serpent, yells, enters the Castle of Death, walks to the panels and inserts the four Cards.

That is the first whole game AP2 plays.

## 2. What the code says

### The whirlpool and the way back

- **It takes a ship only, and only on its own square** (`OW:1514-1529`). The party lands on foot at (32,54); ship and crew are gone; nobody is hurt (`OW:1563-1568`). The game saves first.
- **It starts at (47,17) and drifts in straight lines** until something stops it, then takes a new heading; it moves about once in four commands (`OW:2215-2245`, `world/realtime.py:34`). After it has taken a ship it is put at (2,62) (`world/whirlpool.py:23-26`).
- **The way back is the square (32,58) on Ambrosia,** in a pond. A step onto it returns the party to the square of Sosaria where it was taken (`world/portal_entry.py:34-64`, `OW:1343-1353`).
- **A corner case, not a danger:** the way out lies in open water, so on foot it can only be stepped onto after an X out at sea right beside it. Our step does not look at the craft (`portal_entry.py:43-60`); LairWare refuses it on foot (its ValidDir lets only a ship onto a whirlpool). The hands never X beside it, so it does not arise; they sail in.

### Ambrosia

- **No ship comes along, and none waits.** Sosaria's ships are put away while the party is there; Ambrosia starts with none and forgets its own when the party leaves (`entities/party.py:735-750`).
- **Sixteen monsters, the same every visit,** back on their squares each time, all hostile, none new ever (`OW:486-517`, `OW:1884-1887`). Three are pirates: (43,60) south sea, (18,56) west lake, (35,10) north bay. Two dragons stand by the north bay at (31,6) and (32,6); a daemon beside the shrine of Strength; a balron near the shrine of Intelligence.
- **Pirates and dragons fire there as on Sosaria** (`OW:2040-2130`, `2276`). The wind blows there too (`OW:399-401`).
- **A pirate fought on foot leaves its frigate** as on Sosaria (`combat/arena.py:1154-1205`). Fought from aboard, or sunk by cannon, it leaves nothing.
- **Time runs at a quarter:** food, healing and magic tick every 4th turn; the moons stand still (`entities/party.py:609-650`). A ration lasts 40 turns, one HP comes back in 40.
- **Every monster blow is 30 HP harder** than on Sosaria, as in the Castle (`combat/resolver.py:270-292`).
- **The whirlpool does not move there,** and nothing else destroys a ship (`OW:2226`). A ship won on Ambrosia can't be lost during the visit.

**The lie of the land (map).** The pond with the way out and the west lake are one water (96 squares), and the landing touches it. The south sea is another, joined to it by one water door at (39,61).

| Shrine | Stat | Card | Way from the landing |
|---|---|---|---|
| (4,36) | Strength | Love | on foot, 106 steps, no key |
| (45,52) | Dexterity | Sol | by ship only: the south pirate's (no key), or the west lake's through the water door (1 key) |
| (55,27) | Wisdom | Death | on foot, 124 steps, 2 keys: (45,17), (58,3) |
| (6,6) | Intelligence | Moons | only by the north bay's ship: 2 keys to its shore, (45,17) and (50,6), then 1 for (10,6) |

- **Pirates:** the south one is 47 steps from the landing, the west one 89, neither behind a door. The west lake's ship reaches the way out in 22 squares with no key.
- **So:** every trip needs one ship (home). Intelligence and Moons need a second. All four shrines take 5 doors; your 8 keys stand.

### Shrines and Cards

- **Enter on a shrine,** a member, then a digit 0 to 9: that many hundred gold from **that member's own purse** for that many points (`world/shrine.py:14-49`, `OW:1731-1790`). After SHAZAM it asks again.
- **Makes no sense:** the whole offering is charged even when the race's cap grants less (`shrine.py:44-48`). The job must never offer more than a member is short.
- **Search** on the same square gives that shrine's Card to the member who searches, once (`special_commands.py:72-75`, `205-225`).
- **A flaw of ours:** the planner counts a Card as held when any member has it, the dead too (`quest/from_game.py:175`). Only the living can insert. It should count the living, and every living member should search, as with the digs.

### The stats, counted

The targets in `entities/stat_targets.py`, capped by race, for the standard party: **443 points, 44,300 gold** (ran: Strength 131, Dexterity 164, Wisdom 74, Intelligence 74). A hundred random parties: 270 to 469, median 360. A purse holds 9,999, so four hold 39,996.

### The serpent and the sea way in

- The castle's gate is (10,53) on an isle; the serpent lies on (10,57) and (10,58) in the only channel. A ship can't sail onto it (`world/tile_effects.py:29-30`).
- **YELL, a member, EVOCARE** on the square just south, (10,59), carries the party three rows north to (10,56), ship and all, if that member is alive and has the Mark of the Snake. From (10,56) it carries it back (`OW:1233-1268`).
- Then two squares north, X on the water at (10,54), a step onto the gate, E. The ship lies in a pond the whirlpool can't reach.

### The Castle of Death

- **It is as new at every entry,** and the Cards put in are forgotten when the party leaves (`screens/town.py:114-117`, `850-856`). All four go in on one visit.
- **A ball falls every turn;** one turn in 121 it hits the party: 8 to 85 HP from each living member, 46 on average (`town.py:703-737`). That is 0.38 HP a member a turn. **A rest heals 0.025 a turn there, so a rest in the Castle loses fifteen times what it heals (odds).** Magic comes back at 0.25 a turn.
- **Stopped time does nothing there** (`town.py:721-723`, `arena.py:818-824`).
- **Every fight is against eight** (`town.py:604-612`). A weapon that is not Exotic always misses (`arena.py:571-578`); armour that is not Exotic is always hit (`resolver.py:209-218`).
- **Force fields:** the party passes only if every member has the Mark of Force, the dead too; else the first without it takes 99 at every try (`tile_effects.py:19-52`, `90-106`). **Lava:** 50 HP to each living member without the Mark of Fire, on stepping onto it (`tile_effects.py:109-119`).
- **Monsters walk on grass and floor only,** so not through a field or over lava (`town.py:770-793`). Those drawn as floor, grass or a chest can't be seen; a step onto one starts the fight (`town.py:515-528`).
- **No shot is fired in the Castle:** the dragons there only fight (`town.py:795-848`).
- **The panels** are (30..33,12): Love, Sol, Moons, Death from the west. A Card at a wrong panel, or out of order, kills the member who inserts it (`screens/final.py:101-108`, `359-388`). The Card is kept. The panel's square north of it turns to floor, which can be seen.
- **The way in (map):** 96 steps from the gate to the first panel, by the west side or its mirror in the east; 9 squares of force field, 13 of lava. Certain fights: two dragons in cells of force field that the way crosses, and the four floors on the only two squares before the panels. Likely: the two grass monsters outside, which roam the whole lawn, and two dragons and a balron loose in the south-west rooms. The daemons and the balron at the door never move or attack. The middle hall with the cleric is a dead end.

## 3. Where there is a real choice

### 3.1 How Ambrosia is asked for: one visit (my pick, and your ruling)

**A. One errand is one trip (user, 2026-12-16).** The tree's two ways stay as they are: a trip for stats that also searches every shrine it visits, and a trip for the Cards still missing. The planner decides to go, with what, and when the party is fit. Inside, one job walks to each shrine it has something to do at: on a stats trip in the buying order (3.4), for Cards the nearest first, as a raid walks to its chests.

**B. Each shrine an errand.** Eight ways, the planner picks each shrine. Against: gold and keys are packed as an errand sets out, so the second shrine would send the party home to refill. And it is not what you ruled.

### 3.2 Who wins the ship on Ambrosia: the walk (your ruling, as a starter)

**A. A pirate is a door that opens by a fight.** (Corrected when it was built: Ambrosia's pirates walk at the party like every monster, but never leave their own water, and none ever comes new.) Go already unlocks a door only when no way without one is known, and takes a ship only when there is no way by land. One rule more of the same kind: with no way by any ship it knows, it walks up to a pirate the notebook has on that map, fights it on foot and boards what it leaves. The planner is told the price of that way, as of every way.

- For: the errand still says only "be at the shrine" or "be at the healer in Yew". Leaving Ambrosia needs nothing of its own. The north bay's ship is won only by a trip that goes there. A party taken to Ambrosia by accident comes home by the same rule. It needs no map knowledge in the tree, so discovery can use it.
- Against: Go starts a fight. It is the largest thing Go has been given yet.
- Only on a map for which the notebook holds pirates, which is Ambrosia. On Sosaria your ruling stands: no ship is looked for, the hunt brings one.

**B. Capture as a way of the planner's,** as the tree's closed `capture` foresaw, set off by a new emergency "no way home".

- For: the fight is the planner's choice and shows in the panel.
- Against: it wins the first ship, but nothing in the tree can say "the shrine of Intelligence needs the *north bay's* ship" without the map in the tree. It would need a signal that knows which shrine the errand wants, which is one part reading another's mind.

The old code's fault was that the trip planner *chose* to capture. In A nothing is chosen: it is the only way there.

**If A does not work, what the old autoplay does there** (to look at then, not to copy): its goal on Ambrosia is always "the way out, by ship", so it hunts a pirate first thing, and that hunt may open doors; it then picks its next square itself, in this order: Wisdom while the healer is short of ALCORT, a Card to search for where it stands, the Cards still missing, the next shrine of its buying plan; and it keeps one key back for the way out (`autoplay/controller.py:4048`, `autoplay/planner.py:110`). In its 100 games: 509 trips, all came home aboard, one death; 295 last boarded in the pond or the west lake, 214 in the south sea; median 629 turns and 4 keys a trip.

### 3.3 Finding the whirlpool: sail until it is in sight (your ruling); a gem if trials show it slow

The hands see 11 squares by 11. The whirlpool is one square on 1,668 of sea.

**Where it is (drift, 2 million moves).** It visits nearly all the sea (1,633 squares), but not evenly: the map's rim holds it most of the time, since the sea wraps round the edges and it runs long straight lines there. The inland sea in the south-west and Britain's bay hold it now and then; the narrow waters hardly ever.

**A. Sail a loop of the rim (the pick).** Two straight runs that cross: down the west edge (the column x = 2) and along the south edge (the row y = 62). Both wrap round the map, so each is a ring; joined they are a loop of 138 squares, eight waypoints, kept as data beside the hunting circuits. From the ring the eyes see five squares to each side, across the edge too.

- **The walk.** The errand is "be on the whirlpool's square". While the eyes see the whirlpool, Go sails at it, aimed anew every step, as at a pirate that moves. While they don't, Go sails to the loop's next waypoint, by the same walk the hunt uses on its circuits. Nothing else: no place remembered, no time counted.
- **What ends it.** The whirlpool takes the ship: the errand is done. Or there is no ship or no way to the loop: failed, as any errand. It never gives up by itself; that would be a count. Hunger and the other emergencies break in as on any voyage and the search is taken up again after.
- **Measured (drift, 1,500 searches, the whirlpool wherever a long drift left it, the ship held up by the wind one turn in three):**

| Search | Median turns until in sight | 9 in 10 within | Longest |
|---|---|---|---|
| **The loop, begun on it** | **132** | 792 | 4,701 |
| The loop, begun in Britain's bay | 157 | 759 | 5,696 |
| The west column alone | 368 | 2,555 | 10,058 |
| The south row alone | 405 | 2,840 | 10,397 |
| The loop with a turn into the inland sea | 143 | 673 | 3,964 |
| Waiting at (2,62), where it is put after a trip | 1,012 | 3,808 | 14,088 |
| Waiting where it is seen most, (29,41) | 5,848 | 1 in 10 not within 20,000 | |

  So: about **130 to 160 turns for the usual search**, some 15 rations each. The long ones are when it sits in the inland sea or a bay; a turn into the inland sea shortens those a little and lengthens the rest, so I leave it out. Then add the sail onto it once seen, a few turns. Not in the sum: fights on the way (about 1.3 per 100 squares) and land in the line of sight, which I did not model; the rim is open sea.
- **For discovery:** the same walk. The loop is knowledge, like the hunting circuits; what a party that has seen little sails instead is stage 7's to say.

**B. A gem (the fallback).** If the trials show the search slow: aboard, with the whirlpool not in sight, a member peers at a gem; the game's own plan shows it (`ui/gem_view.py:121-126`); the hands sail there. 75 gold a gem, about 25 lines more in the eyes, and a number of gems in the tree.

**C. Sail to where it was last seen and wait.** By the table, eight times slower. Not offered.

### 3.4 The stat targets: read from the game, in one home

Today the targets are a ladder of classes (`quest/from_game.py:37-51`) over five numbers (`entities/stat_targets.py`). You ruled: by a score from the game's own factors, never by class; the same play for the standard party, better for odd ones.

**What each stat does, by the code**

| Stat | What it does | Depends on class? | How much is enough? |
|---|---|---|---|
| Strength | a blow is rand(Str) + Str/2 + 3 x weapon + 4, about one HP a point (`combat/resolver.py:112-151`) | no | no knee: every point the same, up to the race's cap |
| Dexterity | half the swings always land; the other half miss when Dex is below a roll of 0 to 99: 50.5% + 0.5% a point (`resolver.py:56-66`). And the chest trap: Dex + 129 for a Thief, + 65 for four other classes (`world/chests.py:178-192`) | to hit: no. Traps: yes | no knee either |
| Intelligence, Wisdom | most magic: the stat itself for a Wizard or Cleric, half of it for six classes, none for three (`entities/character.py:290-305`) | yes | each spell's price (`constants.py:270-300`): ALCORT 35, SANCTU MANI 50, SURMANDUM 65; and every point is fuel |
| All | the race's cap (`constants.py:195-228`) | by race | |

**What can be derived, and what can't. Plainly:**

- **The caster's 99 can.** "A stat that gives magic point for point is bought to the cap." That reads `mp_max_parts`, names no class, and gives today's Cleric and Wizard.
- **66/74 and 55/60 can't.** They came from an experiment of 2026-12-02 ("nearer LairWare's swings-to-kill sweet spot", the old planner's note). The formulas have no sweet spot: to hit and damage are straight lines, and by them the best use of 140 points with an Exotic is Strength 96, Dexterity 44, not 66/74. I won't dress them up with a formula that merely fits. They stay tuned numbers, in the one home, until someone runs that experiment again.
- **40 can't either.** It is the Dexterity at which the C64's rule always hits. The game keeps LairWare's to-hit, where 40 is no special point. It stays because you said not to mess with what works.
- **Who gets the fighters' pair can, nearly.** To hit, damage and HP are the same for every class; once all hold Exotics a Thief's blow is a Fighter's. The one game table that tells fighters apart is which weapons a class may ready (`entities/gear.py`): Fighter, Paladin, Barbarian and Lark all of them, Ranger all but the Gloves and the +4s, a Thief no further than the sword, the rest dagger or mace. "May ready a +2 weapon" gives today's four fighters **and the Lark**. That is the one change for an odd party; whether a Lark with 66/74 plays better than with 55/60 I can't show without games.

**The rule (user, 2026-12-21)** (`entities/stat_targets.py` holds the numbers and the one function; the planner, the hands and the old autoplay read it):

1. Strength and Dexterity: the fighters' pair (66, 74) for a member whose class may ready a +2 weapon; else the seconds' pair (55, 60).
2. A member with a stat that gives magic point for point buys it to the cap, and takes the casters' pair (55, 40) instead, as today: its gold goes to magic.
3. **New, for parties with no Cleric:** if nobody's Wisdom gives magic point for point, the one member whose Wisdom gives the most (half rate, the highest cap) buys it until ALCORT is in reach (35 magic: Wisdom 70) or the cap. ALCORT because poison stands above hunger and it is the dearest healing spell a half-caster can ever reach (49 magic at most). That member keeps its fighting pair. A Ranger's magic is the lower of two halves, so it must buy both stats, and raises them together, trip by trip, so that some of the magic comes with the first (user, 2026-12-26); a Druid's is the higher, so one: whichever takes fewer points from what it has (user, 2026-12-26).
4. Everything is capped by the race, as today. Points a cap leaves over are not moved elsewhere, as today.

Not proposed: Intelligence for a half-caster. Nothing the hands or auto-combat cast with it is worth 7,000 gold.

**The table** (Str / Dex / caster stat, after the race's cap; **bold** is a change)

| Party | Member | Today | Stage 6 |
|---|---|---|---|
| Standard | Elf Thief | 55 / 60 | 55 / 60 |
| | Dwarf Fighter | 66 / 74 | 66 / 74 |
| | Bobbit Cleric | 55 / 40 / Wis 99 | 55 / 40 / Wis 99 |
| | Fuzzy Wizard | 25 / 40 / Int 99 | 25 / 40 / Int 99 |
| Four Wizards (Fuzzy) | each | 25 / 40 / Int 99 | the same; nobody can heal, and no stat mends that |
| No Cleric | Human Paladin | 66 / 74 | 66 / 74 / **Wis 70** (ALCORT; about 65 points) |
| | Dwarf Fighter, Elf Thief, Fuzzy Wizard | as above | the same |
| All Fighters (Dwarf) | each | 66 / 74 | the same |
| Druid, Lark, Alchemist, Illusionist | Bobbit Druid | 55 / 50 | 55 / 50 / **Wis 70** |
| | Human Lark | 55 / 60 | **66 / 74** |
| | Fuzzy Alchemist | 25 / 60 | the same |
| | Elf Illusionist | 55 / 60 | the same (Wisdom cap 50: SANCTU only, the Druid is the healer) |
| Low caps | Fuzzy Fighter | 25 / 74 | the same |
| | Bobbit Thief | 55 / 50 | the same |
| | Elf Paladin, no Cleric | 66 / 74 | 66 / 74 / **Wis 50** (the cap: 25 magic, SANCTU, no ALCORT) |

The standard party: the same 443 points, member by member.

**The order of buying matters, and today AP2 has none.** At 45 points a trip the first trips decide how the rest of the game goes. With "the nearest shrine first" (my first draft) the first three trips would all go to Strength. Your ruling of 2026-11-22 for the old autoplay was the healer's Wisdom early, since every later trip then comes sooner. So the home also holds the order, and the visit goes to the shrines in it while the gold lasts: **Wisdom, Intelligence, Dexterity, Strength (user, 2026-12-21).** Magic first; then Dexterity before Strength, as the old plan had it. That puts the two dear shrines first (Wisdom 2 keys, Intelligence 3 and the north bay); if the north bay kills early parties, the order is one line to change. **(user, 2026-12-21)** The cure as early as possible: on the trip for `cure_learnt` the gold goes first to the member who comes to ALCORT with the fewest points, for the stat that brings it, and that stat's shrine comes first; what is left over is spent in the order above.

## 4. The tree

Everything here is data in the quest tree (`assets/data/quest_tree.toml`) unless said.

**Needs**
- `win`: met when the game says Exodus has fallen. Today its test is a word only the paper game sets (`from_game.py`, one line).
- `at_castle`: "a party inside the Castle of Death", the test the tree already has for it. Same reason.
- The Cards: held by a living member (above).

**Ways**
- `ambrosia_stats`, `ambrosia_cards`: opened. Needs as today (Mark of Kings, 450 HP, a ship). Pack as you ruled: everyone alive, 8 keys, 4,500 gold for stats. Added: HP to the `fit` line, as every outing with fights. The way's first step is the search of 3.3.
- **Food for the trip:** today a number, 150 each. By the game's pace a trip of 630 turns eats 16. I would write the bar as `trip`, the word the tree already has for "an outing into a place, one turn in four", and drop the number.
- `set_out`: opened. It also packs full HP and full magic, moved from `enter_castle`: those must be met before the Castle, since a rest inside loses HP.
- `enter_castle`: opened, with nothing to pack.
- `capture`, `capture_hurt`, `passage`, `pay_raise_sail`, `pay_recall_sail`: with 3.2 A nothing opens them. Go sails to a healer by itself since stage 5. The five go **(user, 2026-12-21)**.

**Places in the notebook**
- The search loop, with the hunting circuits (no place is kept for the whirlpool itself: it is sailed at while seen). The pirates of Ambrosia (walkthrough: from the game's table). The ships of Ambrosia, forgotten on leaving, as the game forgets them. The way out, (32,58). All else is there already: shrines, the serpent's two squares, the castle.

**Emergencies:** none new. On Ambrosia the present ones work as on Sosaria once the hands know the way out: a cure, a raising or food is cast, or bought in a town of Sosaria, whichever is cheaper. Poison stays above hunger.

**In the Castle,** as you ruled after the final review: nothing calls the party out; a death sets off nothing. "About to die" is met by casting there; the rest is not built as a way to heal, since it loses HP (section 2). It is not forbidden **(user, 2026-12-21)**: between force fields no monster reaches the party, and the magic won may be worth the odd ball. The old autoplay never rests there and wins, so it is not dwelt on. If the trials show parties out of magic in the Castle, that rest is the first thing to try.

**A rest on Ambrosia** is priced at a quarter pace. Today the tree prices it at Sosaria's (`quest/tree.py:205`, one line).

**Order.** Stats stand before level 25 and the Cards in the quest, so the stats trips come first and pick up the Cards on the way, as you ruled. In the walkthrough the party is at level 9 with both Exotics by then: the Marks come first and ask for it.

## 5. The hands' new jobs

| Job | What it does | Lines |
|---|---|---|
| Surface, not Sosaria | Shots, the hunt's attack, stepping out of reach and the rest read "the surface map the party is on". Today some twenty places say Sosaria | about 5 |
| Into and out of Ambrosia | The one shared "going in" learns two doors: the whirlpool's square, by ship, and (32,58), by ship. A walk the whirlpool ends is done, as one a castle's gate ends | 25 |
| The pirate as a door (3.2 A) | Route, Go, the notebook's pirates | 45 |
| The visit to Ambrosia | At each shrine with something to do and a way to it: every living member without its Card searches; then, on a stats trip, the gold is joined to whoever is furthest short of that stat, who enters and offers, never more than they are short. Done when nothing is left that it can do | 80 |
| Finding the whirlpool (3.3 A) | Sail at it while seen; else to the loop's next waypoint, by the hunt's own circuit walk. The loop is data | 20 |
| What the eyes add | A member's Cards and the points each is short; the whirlpool when in view | 15 |
| The Marks on the map | A force field is open ground when every member has the Mark of Force, and lava a plain step when every living one has the Mark of Fire; both read from the picture | 10 |
| The yell | A step of Go's route, like B and X: on a serpent square the notebook has, with a living member who has the Snake's Mark. Both ways, for every errand | 25 |
| Setting out | Into the castle through the one "going in" | 5 |
| The Cards | The first panel whose square to the north still shows the machine; walk onto it; insert the Card that panel is for, by a living member who holds it. The panel order is the game's own table (`final.py`), read, not copied. Then the ending's two key waits | 35 |

Never passed: a turn in a shot's reach, on Ambrosia as on Sosaria. The only waits are for the wind and, in a town, for someone to move.

**The cannon on Ambrosia** needs no rule. A pirate sunk there costs nothing: the ship the party fires from reaches all that pirate's would, and can't be lost.

**The stat targets** and the buying order move to `entities/stat_targets.py` as one function (3.4); `quest/from_game.py` loses its class lists, so the planner and the hands read one home.

## 6. What a party must hold, and why

### Before Ambrosia

| Holds | Why |
|---|---|
| A ship | the whirlpool takes nothing else |
| Both Exotics, in use | by the quest's order, not a new gate. A pirate crew is up to 8, each 15 to 239 HP, each blow 31 to 65 at level 4. In plate, with shop weapons, some 14 rounds and about 1,000 HP of a party's 1,800 **(odds)**. With Exotics about 6 rounds and 500 |
| 450 HP each (tree) | always met in the walkthrough: the party is at level 9 by then |
| Everyone alive, HP at the `fit` line | a fight within 50 to 90 steps of landing is certain |
| 8 keys **(user)** | 5 doors for all four shrines **(map)** |
| Food for the trip | 16 rations for 630 turns; the tree's 150 is far more than the game eats |
| 4,500 gold, for stats **(user, until two whole games show what a trip costs)** | 45 points. The standard party needs 443: **about ten trips**. The old autoplay made about seven a game |

### Before the Castle

| Holds | Why |
|---|---|
| Mark of the Snake, one living member | the yell |
| Mark of Force, every member, the dead too | 9 squares of field on the only way |
| Mark of Fire, every living member | 13 squares of lava: 650 HP each without it |
| Exotic weapon and armour, in use | others always miss and are always hit. `kitted` already counts them |
| The four Cards, with the living | the dead insert nothing |
| Level 25, full HP and magic | below |
| The stats, all of them **(user, for now)** | below |

**The Castle's price (odds, not played).** At level 25 a party has 10,200 HP. A dragon's blow is 31 to 95, a floor's 31 to 73; Exotic armour is hit 35 times in 100. An Exotic blow is 61 to 85 at Strength 25 and 82 to 147 at 66; it lands 58 times in 100 at Dexterity 15 and 87 at 74. A floor dies at one blow. Eight dragons take about 6 rounds with starting stats and 2.5 with bought ones. Summed over the six certain fights and five likely ones: roughly **3,000 to 3,500 HP with starting stats, 1,800 with bought ones**, plus about 40 each from the ball. So level 25 and the Exotics carry the Castle; the stats halve its price and give the Cleric the magic to heal there. These sums assume every monster reaches someone each round; the first building round measures them.

## 7. When it goes wrong

| What | What happens |
|---|---|
| Landed, no ship (always) | the first walk that needs water wins one; the west lake's needs no key |
| Someone dead on Ambrosia | the emergency as on Sosaria: a resurrection cast, or a healer of Sosaria by the way out. Back from there, the trip is packed again from its door, as designed |
| A fight for a ship lost in part | the same. Three pirates, each a ship; the party can't strand itself by sinking them (section 5) |
| Low food there | a grocer of Sosaria by the way out; at a quarter pace the way there eats little |
| No key left for a door | that shrine has no way and is left for the next trip |
| No gold left, stats still short | the trip is done; gold is earned on Sosaria and the party goes again |
| Taken by the whirlpool on another errand | the errand goes on: Go finds the way out. Stage 5's risk 3 is closed |
| The ship lost on Sosaria | as stage 5: the hunt brings another |
| The whirlpool not in sight for long | the search sails on; 9 in 10 end within 800 turns (3.3). Hunger breaks in and is met as on any voyage |
| Someone dies in the Castle | the party goes on **(user)**. A Card's holder dead: another living member holds it too |
| About to die in the Castle, no magic | it goes on. Leaving would mean all eleven fights again |

## 8. Tests and trials

- **Ambrosia day:** a party set down at the landing with one job. To each shrine; home with no ship, from three seeds; with three members; becalmed in the pond; a pirate that has moved; a door with no key.
- **Whirlpool day:** aboard in Britain's bay, the whirlpool far, near, and drifting off as the ship comes.
- **Castle day:** a level 25 party aboard south of the serpent, to the win. Also with starting stats, with one dead, with the Snake's bearer dead (it must not sail), and with the ball forced to fall.
- **Unit tests:** the yell both ways; the field and the lava with and without the Marks; no offering above what is short; a Card held only by the dead counts for nothing; a rest on Ambrosia priced at a quarter pace; the tree's checks.
- **Whole games:** two seeds first, to see how long a game is. Then 16. A hundred when you say so.

## 9. The order of building

Wave 1, each in its own worktree, none touching another's files:

| Task | Built | Proof |
|---|---|---|
| 1 | Surface not Sosaria; into and out of Ambrosia; the rest's pace | Ambrosia day with a frigate put in the pond |
| 2 | The pirate as a door | Ambrosia day with none |
| 3 | The visit job; the eyes' Cards and points; the targets' one home and order (3.4) | trials at each shrine; a test that the standard party's targets are today's, member by member |
| 4 | The Marks on the map; the yell; setting out; the Cards; the ending; `win` and `at_castle` | Castle day. The Castle's real price is measured here |
| 5 | Finding the whirlpool: the loop as data, the search | Whirlpool day; the turns until in sight, against 3.3's table |

Wave 2: **6.** The tree's changes, the ways opened, what a trip to and from Ambrosia costs the planner. Two whole games, then 16.

Wave 3: **7.** Whole-stage review; measured costs replace the guesses; the README's "where it stands".

## 10. Does it fit?

| File | Today | Stage 6 | Limit |
|---|---|---|---|
| `quest/planner.py` | 518 | **0.** Nothing in this design touches it. A round that finds it must grow stops and comes to you | 520 |
| `quest/view.py` | 399 | **0.** The Cards and `win` are read in `from_game.py`; the rest's pace is one line in `tree.py` | 400 |
| The hands | 3,295 | **about +240: 3,535** | 3,500 |

**The hands do not fit, by about 35 lines.** The sail in place of the gem saved about 10 (the gem's plan in the eyes went, the search came). `quest/from_game.py` (186) loses about 15 lines to the targets' home. What could give:

- With capture as the planner's way (3.2 B): about 30 fewer in the hands, more in the player, and the north bay unsolved.
- The sweep in task 1 may merge Sosaria-only twins in `fire.py` and `field_jobs.py`; I can't promise a number before it is done.
- Or the limit goes up for this stage.

**(user, 2026-12-21)** The hands' limit is **5,900** lines in all (3,600 until the whole-stage review, 3,800 until the speed work's caches, 3,900 until stage 7). Stage 7, discovery, is in, and the fluff was read out of it before the figure was raised (2026-12-22). It is an alarm, not a wall: near it one looks for fluff, and with none to find it goes up; clear code is never squeezed to save lines. This is the one place it is written.

**All these figures are guides, not limits (user, 2026-12-24):** code size is something to watch, never something to force code into. That goes for the 5,900, the planner's 520 and the 400 lines of any other file, here and in the other designs. On 2026-12-28 the hands have about 5,800 lines, blank ones not counted, `quest/planner.py` 696 and `quest/view.py` 519; five files of the hands are over 400: `eyes.py` 449, `gates.py` 461, `talk_jobs.py` 468, `go.py` 494 and `field_jobs.py` 549.

The new jobs get two new files; `eyes.py` (340) and `field_jobs.py` (355) are near their 400.

## 11. Risks

1. **A whole game is long.** Level 25 and 44,300 gold of stats are most of it. Nobody has seen AP2 past level 9. Two seeds first, before any batch is planned.
2. **Go is given a fight.** The guard is the same as for ships: only when there is no other way, only where the notebook holds a pirate.
3. **The north bay** is the dearest place on Ambrosia: two doors, two dragons at the shore, the pirate's fire. If trips there kill, the answer is a number in the tree, not a rule.
4. **The Castle is unmeasured.** Section 6 is arithmetic.
5. **The cost table's Ambrosia figures are the old autoplay's** (621 to 763 steps a trip). They stand until round 6 measures AP2's.
6. **Ten trips** means ten whirlpool searches (about 150 turns each, one in ten over 800) and ten pirate fights. If that is where games die or drag, the answer is the 4,500, or the gem.
7. **Go without headway in the Castle** fails the errand, and the last resort would then be a hunt at the gate, outside. A monster in the way attacks, so the wait ends in a fight; the trials must show it.
8. **The search's tail.** One search in ten runs past 800 turns; the longest of 1,500 took 4,700. Nothing cuts it short, by design; the trials must show whether that is ever seen.
9. **The buying order sends the first trips to the dear shrines** (3.4).

## 12. Every gate, count, flag and threshold

**New counts, trackers, cool-downs:** none. `NO_HEADWAY` and `TRIES` stay the only two.

**New gates by which one part overrules another:** none.

**New emergencies or signals:** none (3.2 A). With 3.2 B: one emergency and one signal.

**Numbers:**
- In the tree, yours already: 450 HP, 8 keys, 4,500 gold, 200 food for the Castle.
- In the tree, new: none (a number of gems only if the fallback 3.3 B is taken).
- In `entities/stat_targets.py`: the five tuned numbers as today, and ALCORT's price read from the spell table, not written again.
- Taken out: `ambrosia_food` 150.
- In the route: the price of a pirate's ship, a rank like the door's 10,000: dearer than any way with a known ship, cheaper than none.

**Facts the hands hold:** the party passes fields; lava does not burn it (both read from the Marks on the screen); where Ambrosia's pirates and ships are. The search keeps only which waypoint is next, as the hunt does.

**For discovery (stage 7), learnt by seeing, not designed here:** the whirlpool; Ambrosia's land; a shrine, and which it is once entered; pirates, and that they stay; the way out; the serpent's squares; the Castle's inside; the hidden monsters, by walking into them.

## 13. Rulings

**Ruled 2026-12-21:** the walk wins the ship on Ambrosia, as a starter; the sail finds the whirlpool, the gem is the fallback; all stats before the Castle, at 4,500 gold a trip, until two whole games show the cost; the stat targets and the buying order as in 3.4; casting only in the Castle for now, a rest between force fields if it proves needed.

Also: the hands' limit is as in section 10, and the whole-stage review looks for lines to give back; the five closed ship nodes (`capture`, `capture_hurt`, `passage`, `pay_raise_sail`, `pay_recall_sail`) go.
