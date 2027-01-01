# Autoplay 2.0: needs and ways

**Date:** 2026-12-16
**Status:** built. Approved and revised after an independent review the same day (section 12); written on a branch of its own, on `master` and the default autoplay since 2026-12-26 (version 1.1.0b1), with Autoplay 1.0 still to choose. What was changed since is said where it stands, with its date. Sections 1, 3, 8 and 9 are as they were written: "today" there is 2026-12-16.

Text marked **(user)** was decided by the user. Text marked **(proposed)** is the writer's call, open to correction.

## 1. Why

Today's autoplay wins: 566 of 600 games on 2026-12-15. It got there one rule at a time, and it shows. The controller is 6,969 lines, with 125 remembered variables and well over 100 named numbers across the package. The goal is worked out afresh on every step from a long list of conditions, so parties change their minds: a median of 126 goal changes in a won walkthrough game and 302 in discovery (40 seeds each, the user's party). Most loops fixed in December were two rules taking turns.

The user's aim: "We build other nodes into our logic, but with it all an interconnected graph, not 1,000 competing special cases."

**The rule for every change (user):** "I don't mind adding 'special cases' (more nodes) but I want to avoid at all costs adding 'special cases' (if/then spaghetti that jumps us out of our elegant hierarchicus)." A lesson goes in as a need, way, gate, cost or emergency in the tree's data. If it can only be an if/then in the planner, the model is missing something, and that is what gets fixed.

## 2. Goals

1. **Simpler. (user)** This matters more than beating the old one's numbers. A few fewer wins is still a win if thousands of lines are gone and it plays cleanly.
2. **One graph. (user)** Quest items, strength, supplies and knowledge are all nodes in it.
3. **One player. (user)** Walkthrough is discovery that starts with everything known.
4. **Errands are finished. (user)**
5. **Every turn has a reason that can be named**, passes included. **(user)**
6. **Faster, if it comes.** A median walkthrough win takes 67,104 steps today and the fastest of 100 took 54,776. (On screen that is about 32,000 turns, but the turn counter stands still in dungeons, where a third of the steps are. The user guesses about 18,000 turns is the floor.)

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
- **Packed:** it is used up. HP, MP, food, torches, keys, gems, gold, and everyone alive. A packed need is checked **once, at the door**, when the errand that asks for it sets out. It is not checked again on every step.

Each need says whom it is about: everyone, everyone living, all but one, or any one member.

The end of the quest is a need like any other: EXODUS has fallen.

### 4.2 Ways

A way says where it happens, what it needs first, what it costs, and what carries it out. **A way exists only if the notebook holds what it depends on (user).** Examples:

| Need | Ways |
|---|---|
| HP | a healing fountain already found nearby; cast; rest; pay a healer |
| Cure poison | a cure fountain; cast; pay a healer |
| Gold | raid a dungeon's chests; hunt; sell spare gear; take a chest in view |
| Food | share out what the party carries; any known grocer |
| Everyone alive | cast; pay a healer (which needs gold) |
| Level | see Lord British (needs experience); experience needs fights: raid, clear or hunt |
| Mark of Fire | a rod known to give it |
| A fact or place not known | talk in a known town; buy a pub or oracle line; explore; search a dungeon; peer a gem |

A fountain shows how this stays simple **(user)**. It is one more way to heal. It is free, so it wins when it is near. When it is far or unknown it loses or is not on the list. It needs no rule of its own.

**A way lists everything it yields.** A raid brings gold and experience, so one raid can serve both needs. **An errand is one outing:** one raid, one hunt, one trip to Ambrosia. Needs that take many outings, such as level 25, are met one errand at a time, with a fresh choice between them.

### 4.3 Cost

Cost only chooses **between the ways to one need**. It never chooses between needs; the order of the tree does that (4.5).

Cost is in the **game's turns** (user, 2026-12-26: "turns MUST be used for costs because keypresses are absolutely meaningless"). A step is a turn, in a dungeon too, and so is a whole sale at a counter, however many keys it takes. A round of a fight is none; what a fight takes from the party is counted apart. What the party uses up follows from the turns: one off Sosaria, or a round of a fight, takes a quarter of the food, the healing and the poison of one on Sosaria. So the table keeps the two apart where food is packed for a long visit, and there it goes by the visits that ate the most but for one in ten, not by the middle one, whose food would leave every other party hungry far from a grocer. (Until then cost was in keys pressed, as it was thought that turns stand still in dungeons.)

- Travel: an estimate over the ground the party knows.
- Doing it: a figure per way (a raid, a rest until healed).
- **A raid is priced by the dungeon it goes to (proposed 2026-12-25; in force since the version the user chose to keep, 2026-12-26):** the walk the hands would make to every chest the party knows there, down to the raid's depth, and out again, and the gold of that many chests. What it eats and the experience it brings go by the length of that walk.
- Gold spent: a fixed price for each band of levels, taken from the recorded games. Real income swings too much from one raid to the next to be used live.
- Unmet needs of the way: their own cheapest cost, added.
- Danger: a way the party is too weak for is not dear, it is closed. Its gate says so.
- Tiles near a squid, a known gremlin or a firing lane add to the cost of a route. They are not walls.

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
| It reads "DON'T DRINK!" on a level | every fountain there not tasted yet counts as poisoned, so nobody drinks: the party believes what it reads, though on the Snake's sixth level it isn't true (user, 2026-12-28) |
| It hears "dig on isles" | the Exotics can be looked for |

**Walkthrough is a notebook filled in from the game's data before the first turn (user).** After that the two modes run the same code. Today's notebook records sightings, dungeons, fountains, Marks and clue lines. It does not record shops and healers, which is new work. Its save format is the starting point.

**One wall holds it all up (proposed):** the planner is handed the party and the notebook, and never a game map. In discovery it cannot cheat, because it has nothing to cheat with. A test enforces this. Today's trip planner reads the real map, so the planner's travel estimates need one that reads only what is known. Carrying out a way does use the screen, as a player's eyes do: the tiles and people in view.

### 4.5 Errands

The party chooses when it has no errand, and looks at the quest again whenever an errand ends **(after the game on paper, 2026-12-16)**: if a need earlier in the quest's order than the one the waiting errands are for can be met, those errands are dropped and it chooses afresh. An errand that has set out is always finished. In an emergency it looks at the ways out instead **(user, 2026-12-25)**: whenever an errand ends there, a way out that lacks nothing and costs less takes the place of one that still waits for something. The quest is not looked at until the emergency is over; then the same rule holds for the errands that only waited. To choose:

1. Work back from "EXODUS has fallen" and take **the first unmet need, in the order of the tree, that has an open way (user)**.
2. Take its cheapest known way.
3. If that way has unmet needs, the first of them becomes the errand, and so on down.
4. At the door, add up everything that must be packed. What is short becomes **one shopping list with one total in gold**, and the party gets it all before setting out. Gold reserved for an errand (`Errand.reserved`) may be spent on nothing else, except by an emergency, and on what an errand goes to a shop for (section 5).
5. Set out, and finish.

An errand ends when its need is met, when its one outing is over, when it fails, or when an emergency interrupts it. After an interruption the party goes back to it. A goal is never weighed again in the middle of an outing.

**Back at the door (after the build, 2026-12-16).** If the emergency came inside a place, such as a dungeon, a town or Ambrosia, and has taken the party out of it, the errand starts again from its door and is packed again. If the party is still in the place, or was interrupted in the open, it goes on as it was. So half the gold spent in Ambrosia does not send it home, and a ship shot at on the way there does not turn back for the food eaten since. **(2026-12-22)** The same holds on Sosaria: relieved where it was interrupted, the errand goes on as it was; relieved on another map, at a healer's or a grocer's in a town, it starts again from its door and is packed again, as another errand with a new order.

**When a way fails,** it is set aside (the word was "rests" until 2026-12-19; a rest is the party's) until something it depends on changes: more gold, a new clue, a higher level, or a number of the game's turns: ten times the errand's estimate, the walk there included, and at most 2,000 **(after the build, 2026-12-16)**. So a failed push past a squid is tried again after 10 turns, and a failed raid after 2,000. This one rule replaces the many separate cool-downs of today. Every errand also carries a budget of steps, several times its estimate; running past it counts as failing. No loop can outlive that. A failure counts as one step at least, so a party refused at the door cannot try for ever at no cost.

**An errand is done at a place of its own kind.** A hunt for an errand inside a castle is at the castle's gate, and a raid for a rod begins at the dungeon's. Nobody hunts in a town. An errand that waited keeps the place it was given. **In an emergency it goes to the place nearest the party as it sets out,** not the one that was nearest when it was chosen (2026-12-24: a starving party earned its gold in a town with a grocer, and walked past him to the one it had picked in the dungeon; discovery 909).

**Before the last resort, a party that does not yet know what the end asks it to know goes to find out (2026-12-24).** It did so by way of the look round the Castle of Death, while that asked for nothing itself.

**The last resort is always a hunt** near a known town. It needs nothing, so it is always open. It passes over towns where a hunt has just failed, and when all of them are set aside the party hunts where it stands, or at the gate if it stands in a town. That settles needs that go in a circle (raiding needs food, food needs gold, gold means raiding) and a party whose every other way is set aside.

**When no way is known,** finding one out is the errand. That is all curiosity is.

**Ambrosia (user, 2026-12-16).** The Cards are not what the first trips are for. At every shrine the party visits for stats it also searches for that shrine's Card; only near the end is there a trip for Cards alone, to the shrines never visited. In discovery the party finds the shrines by exploring: a shrine seen is written down as a shrine, and which one it is only once visited. It never knows them on arrival, nor that they take gold: a first trip goes to try all four with what gold there is, and the party saves up for none it has not tried (user, 2027-01-01). (Peering at a gem is the fallback if exploring is too slow or deadly: it would show where the four are, not which is which.) The way out is across water: a frigate taken there, and a key for the water door. So the party always keeps one key back. Counted on the game's map, the way out included: Strength 1 key, Dexterity 1, Wisdom 3, Intelligence 4, all four 5. The trip packs 8, since doors opened in error cost keys too and keys left over serve the next trip.

**When a game is saved,** its errands are saved with it. Loaded inside Ambrosia with half the gold spent, a party that chose afresh would find itself short and leave. Loaded into another version, an errand the tree no longer has is dropped, with all that was sent out for it.

### 4.6 Emergencies

Only these interrupt **(proposed list)**, in this order. Each is a node: what sets it off, what ends it, and its ways.

| Emergency | Set off by | Ended by | Ways |
|---|---|---|---|
| Under fire | in a lane or beside something dangerous | out of its reach, or it is dead | move on through; step out; engage |
| Pinned | every route closed for some turns | a route is open | walk through; engage |
| Shut in | people block every way out | a way out | wait a few turns; bribe; fight |
| About to die | HP below what the next fight here could take | HP filled to a higher line | the ways to heal |
| Poisoned | the poison would kill before the errand ends | cured | the ways to cure |
| Starving | food under 25 | 50 food each | the ways to get food |
| No light | in a dungeon, dark, and none to make | light, or outside | leave |
| Someone has died | a death; in the final castle, only while the way to Exodus is not known | everyone alive | the ways to raise (4.8) |

Changed **(after the build, 2026-12-16)**:

- **Shut in is gone (user, 2026-12-28).** It was raised where no door out of a town opens with the keys the party has, and all it could do was bribe a guard, who opens none. It never came up in 802 games. A guard who really stands in the only way on is bribed on the walk itself. A way whose job does not exist is refused when the tree is read.
- **Getting free comes before everything but fire.** A party that cannot move cannot get to a grocer or a healer. A try costs a step or two, and while a failed one is set aside, the party can cast or rest where it stands.
- **Starving ends at 50 food, not at food for the errand.** A broke party saved up for the whole amount and starved beside the grocer with 360 gold in hand.
- **After the dark the party does not go straight back in.** It packs again at the door (4.5), so it has torches.
- **A fountain in a dungeon is closed to a party with someone dead,** unless it is in a dungeon already (4.8).
- **Only a death calls the party out of the final castle, and only while it does not know the way to Exodus (user, 2026-12-24; before, nothing did).** One living member with the Cards can win, so who knows the way goes on, as a walkthrough always does. Who does not leaves, raises the dead, and sets out again with all that setting out asks for; what it saw of the castle it still knows. Being near death does not call it out. For the rest nothing has changed: inside, "about to die" is met by casting or resting only, and poison by casting; with none of these open the party carries on. (Hunger was met there by sharing food until 2026-12-26: in 400 games it never came to that.) In the tree an emergency can have gates of its own, and these have "inside" or "outside the Castle of Death".
- **In the Castle of Death the Exotic weapon is the best there is, and stays in hand (user, 2026-12-26).** Nothing else hits there. It is readied at the door, before going in. Everywhere else a bow comes before it, as it strikes from afar. Which is best follows from where the party is; nothing is remembered.
- **In the Castle of Death a monster in the only way on is fought (user, 2026-12-26).** It is the exception to the rule of 2026-12-22, that in towns, castles and on Ambrosia the party fights nobody who does not attack it, nor waits for them. The party goes where it would with no monster there: round it where a way round to the same place is known, and else through it. So it keeps to the place it was going to, also when another is nearer by then. Those who are not hostile are still never fought.

- **Two numbers, never one.** The line that sets it off is well short of the line that ends it, or a party heals one point, walks back in, and is stopped again.
- **Only an emergency higher on the list may interrupt one lower down.** They cannot take turns.
- The ways have gates like any others. Engaging needs the HP to take the blow; a healthy party moves on through and a hurt one steps out **(user's rulings of December, now nodes)**.

Changed **(stage 3, the opening, 2026-12-18 and 2026-12-19)**:

- **Under fire and Pinned are gone.** A shot's reach is a cost on every walk, never a wall: a walk goes around it where that is cheaper and through it where it is not (user, 2026-12-18; but see "near death out of a shooter's reach" below). Rests outside pack "out of every shot's reach", met by stepping out. No ways move on through or walk through.
- **No shooter emergency** (user, 2026-12-19, second ruling that day): pirates and dragons are monsters like any other: the hunt fights them as it fights what it sees, unless the shots on the way could kill. Cannon fire is only a cost on every walk, and a refusal to pass a turn in reach: every pass the hands make checks first and fails "in reach", and the planner chooses something else.
- **A shooter in sight is engaged (user, 2026-12-23; it replaces the two notes above wherever the party can get at the shooter).** "Reachable, firing (range attack on surface) monster (e.g. dragon, pirate) in sight, ENGAGE [if no emergency]"; a pirate ship lying by the coast is reachable from the shore. So is one the party has to change ships to get at: it counts the ships in sight, and the walk to the shooter boards those and no others, so that what it can get at from one square it can from the next (2026-12-28). "You go engage and get the shooter off the map ASAP so you no longer have to consider it ever again." Shooters are not a hazard: no dodging, no looking ahead at their shots, no holding on to a target under their fire. It is one entry in the list of emergencies (`shooter`), below being hunted, in the dark and near death under fire, and above poison, hunger, wounds, the dead, the chest, the gate and all errands; other monsters are not gone for. **A starving party goes for it too (settled by J. B., 2026-12-27; tried since 2026-12-25):** starving begins a thousand steps before the food is gone and a fight takes two or three, and a party that walked on to a grocer was shot nine times on the way. **So does a poisoned party (user, 2026-12-29): "they need to eliminate a worse threat than the slow poison".** Poison takes a hit point a turn, a shot up to 85. It is cured when the shooter is gone, also when the magic for it comes back on the way there. The other conditions stand: nobody near death, nobody dead, and everyone with more hit points than two shots take. **A shot that hits counts as seeing who fired it** (user, 2026-12-23), for that turn: it is engaged if there is a way to it, and if not, the party steps out of its reach and leaves it. The map learns the water a pirate's shot came from. A shot's reach stays a cost only on a walk in an emergency, or from a shooter nobody can get at. **Healthy, for a shooter, is counted in hit points (user, 2026-12-25: "i don't know what counts as healthy enough to fight a pirate, seems like something we could simulate/measure").** A shot takes the same from a member of any level, so the quarter of one's own hit points that "near death" means is no health at all for a small member: 38 for a new Cleric, against a shot of up to 85. Measured on 2,887 walks up to a shooter in 100 games: 8 of the 9 on which someone died began with a member under 150 hit points, none of 2,701 with everyone above 200, and 26 drew more than two volleys. So the `shooter` emergency has one more need, `shot_proof`: every living member with more hit points than two shots can take, the figure from the game's own shots (`world/shots.py`), nowhere typed in. Below it the party does what it does whenever it is not healthy: it goes on with its errand, and nothing looks ahead or steps aside. Played on 32 fresh discovery seeds and walkthrough 0 to 7 against the same games without it: wins level (30 against 29; 8 against 8), deaths at level 1 to 4 halved (5 against 10), the first ship no later. It does not save the party from shots, which fall on its other errands instead (a third more volleys there); it only keeps a small member from walking into them.
- **Near death under fire, the nearer of the shooter and a town (user, 2026-12-24).** While someone is near death and a shooter in sight could hit the party where it stands, nothing else comes first but a way out of a place and a light: the party goes to the shooter and fights it, or into a town or castle whose entrance is as near or nearer, by the steps to each (a monster beside the party is one step off: with a town a step away on the other side, the party steps to the town and goes in, and the monster can only follow); and only if it can't get at the shooter, out of its reach. It is looked at afresh at every turn and nothing of it is kept. In the town it stays, casts the heals it has the magic for and rests for more, until nobody is near death: going in and resting are one errand, so nothing about the shooter needs remembering (user, 2026-12-24). An errand that has chosen the town goes on in, also when a step on the way has left the fire. It breaks off at the starving line, and does not rest poisoned. So it is only for a party that could take that rest (user, 2026-12-25): not poisoned, on the mainland, over the starving line, and with the food the rest eats. Any other is not turned round, and goes on to what it needs, through the fire: one that fled into the town came out at once for a grocer and was shot again, 17 times over, and one that stepped out of reach walked back in for a chest, or on an isle for its ship. Whether it could rest is one test (`Tree.open_to`), the planner's, and the one that closes a shooter's squares below. It is one entry in the list of emergencies (`under_fire`), for any shooter. The party used to turn round at the gate into the same fire, and before that to break off the fight and walk home under the fire.
- **A party in a town or castle takes its rests there (user, 2026-12-25).** "Resting is slow in town but if you're resting in town that means you're doing it on purpose, and walking outside to rest more is one more step and risky." It takes four times the turns for the same food. The errand is given that time; its price stays the one outside, or a party near death would sooner hunt than rest. Anywhere else a rest is taken on Sosaria, out of a dungeon first. Nothing is remembered. So there is one way to rest, in a town and out of it (2026-12-26): also in a town on an isle, as no turn of Sosaria goes by there and its whirlpool takes no ship. The separate ways to rest in a town were taken 40 times in that day's trial games, always on such an isle, and are gone.
- **A healing spell's price is the casting; the wait for its magic is added by the game's own rule (2026-12-24).** The planner counts the magic the heals still take beyond what the healer holds, at the rate magic comes back, four times as long on Ambrosia. In a town it is priced as outside, like the rests there. Until then the table held two spells and a full refill on Sosaria, whatever the healer held and wherever the party stood.
- **Near death out of a shooter's reach, no walk goes into it (user, 2026-12-24).** While someone is near death and the party could rest where it stands (the way `rest_near_death` is open: nobody poisoned or starving, ashore, out of reach), the squares a shooter in sight can hit are closed to its walks, as people in the way are. It goes round, and with no way round it rests until nobody is near death; then the shooter is engaged like any other. A party that stands in reach is under the rule above, and one that can't rest takes its chances. It is worked out at every look from what is in sight, and nothing of it is kept. A healthy party's walks and fights are as they were.
- **Chest in sight**: a dropped chest in sight is opened on the spot, by the chest spell or by the best trap-avoider's hand. It ranks last. **Below ground the best trap-avoider opens them by hand** (user, 2026-12-25), and the magic is kept for heals and cures: it comes back only every fourth turn there. **Who opens a chest has room in their purse for the most it can hold** (user, 2026-12-28: at 9,999 the gold of 160 chests a walkthrough was lost): if not, they first share what they have more than the poorest of the living with them, unless everybody's purse is that full. The risk rule still weighs what a trap may cost against the gold a chest brings, so a chest that could kill somebody weak is left to the spell. **Outside, with nobody's magic in hand for the spell, also while someone is dead and there is not the gold to raise them** (user, 2026-12-26), as when the party starves or is poisoned: its gold is what the raising wants, and resting for the magic first kept the party round its chests. **A raid opens the chests it comes to as part of its own errand (2026-12-28),** also while a higher emergency is served, as when a poisoned party raids for the healer's price; by the same choice and the same risk rule. **So that the price says the same (2026-12-26),** the chest spell costs, beside its own turn, the turns its magic takes to come back where the party is, four times as many off Sosaria; what the caster lacks for the first chest is the rest's, and counted there. A cast is a turn or two, as an opening by hand is, and without this the magic would look free: weak parties would cast below ground, and rest by their chests with somebody dead.
- Poisoned ranks above starving, and starving above dying (user, 2026-12-18). **But who would not live to the cure is healed first** (user, 2026-12-23): a walk to a cure packs the HP the poison takes on the way, over the line of near death, before the gold for it is earned. Only the magic in hand is used, on the poisoned alone; with none the party goes as it is.
- **Below ground the poison is carried** (user, 2026-12-25: "blow through them chests and cure anybody who's left poisoned at the end"), by a party with somebody living who can cast the cure. It costs a hit point every fourth turn there. The party goes on with what it is doing, and whoever is still poisoned when it comes out is cured then. Somebody near death is healed first, poisoned or not: magic spent on a cure there is missing for the heal. A cure fountain it knows is gone to whenever that costs less than every other cure, the magic to be rested for counted ("don't forget them cure fountains when they're known"). With nobody who can cast the cure, a dungeon is no different: a poisoned party looks for one at once.
- **Nor is the cure's magic rested for on the way (user, 2026-12-28).** Out of a dungeon the cure is cast at once when somebody has the magic for it. With nobody who has it yet, the party goes on, poisoned, while it comes back, and casts it then: before that it rested by the dungeon's door, went in again and was poisoned within the next 25 turns. This holds only while the poison would bring nobody near death by the time the magic is back; who would not live to that is seen to first, as above.

In the user's example, two floors above the Mark with the healer dry and the weakest member at 40%: go to a known healing fountain on this level or one next to it; otherwise leave and heal outside; then come back for the Mark.

A party that cannot meet the need at all carries on. It walks through the fire rather than starve beside it **(user)**.

### 4.7 Taking the steps

Below the errand is the part that presses the keys: routes, boarding, moongates, shop counters, chests and traps. It is given one order and picks only the next step. It makes no choices about fighting, fleeing, healing or spending; those are nodes. If it cannot get on, the errand fails and the planner chooses again.

**Waiting is a way like the others.** It has a place, a cost and a named end: the moongate opens, Dawn rises, MP reaches 20. There is no other kind of pass.

### 4.8 When someone dies

"Death of one member often spirals, especially because it's often the healer who dies first" **(user)**. In the six older sets 102 of 134 wiped parties had someone dead for 300 steps or more, and 80 of those never held 500 gold again.

- **Everyone alive is packed for every dungeon and sea errand.** Until then those doors are closed, raids included **(user)**.
- **A death inside a dungeon** sets off the emergency: the party leaves.
- **Short of the gold, the party stays near a town with a healer and hunts for it (user).** The hunt's place is the nearest known healer's town. What it earns is reserved for the raising; only an emergency may spend it.
- **The way to a healer is never barred by this gate,** so a party that loses someone overseas can still come home. With no ship it may capture one for that, and for nothing else **(after the final review)**.
- It may still fail. "It's safer than a dungeon excursion" **(user)**.

## 5. The gates

Starting values came from the old autoplay's numbers. The user expected this to be the hard part: the right gates at the right times. The table is the tree's as of 2026-12-28; the tree file has them all, and is their home.

| Before | Earned | Packed |
|---|---|---|
| A hunt | nobody near death; which monsters it takes on depends on level | HP to the `fit` line, food for what its steps eat |
| A raid to the bottom | level for the floors it goes to | everyone alive, 20 torches, 100 food each, HP to the `fit` line, full magic |
| Mark of Kings | gear from the shops, level 5 (all but one member) | everyone alive, 4 torches, 100 food each, HP to the `fit` line, full magic |
| Other dungeon Marks | Mark of Kings, level 9 for all the living | everyone alive, 30 torches (20 to explore the depths), 100 food each, full HP, full magic |
| Digging up the Exotics | a ship, as soon as there is one; in discovery the clues too (user, 2026-12-21) | everyone alive, food |
| Dawn, the first visit (discovery; user, 2026-12-31) | nothing | food for the trip |
| Dawn's wizard (discovery), once he has been seen | Mark of Kings, level 12 (all but two) | everyone alive, three ways to stop time and gold for two bribes (user, 2026-12-22), food for the trip |
| Ambrosia, for stats | Mark of Kings, a ship, 450 max HP for the sea fights | everyone alive, HP to the `fit` line, food for the trip, 9,000 gold (the trip for the cure, 4,500), 8 keys |
| Ambrosia's shrines, not known yet (Discovery) | the same | the same without the gold |
| Ambrosia, for Cards still missing | the same | the same without the gold |
| Setting out for Exodus | level 25 **(user)**, the shrine stats bought, Marks, Cards, Exotics, a ship | everyone alive, 200 food each, full HP and MP **(user)** |
| Entering the castle | all of the quest, and the castle's plan known | nothing: HP and MP are asked for at setting out, as a rest inside loses HP (stage 6) |

Gates are data in the tree, so changing one means changing a number, and a set of games says whether it helped.

Changed **(after the game on paper, 2026-12-16)**, all in the tree file:

- **Food is packed only for outings that leave a town for a while** (raids, hunts, the rods, digging, exploring, searching), never for a shop errand (user, 2026-12-19).
- **A way's gold is reserved from the moment it is chosen,** also while its gates are seen to (the rule that gold reserved for one errand is never counted on by another). Its gates are still planned with the gold they were chosen with. **What an errand goes to a shop for is stocked from the whole purse,** the gold for the dead kept back, and what the errands of an emergency being served have reserved (user, 2026-12-28; from 2026-12-24 only while the reserved gold was still being earned): a party that saved for a shrine left the grocer hungry with thousands in hand. What is bought beside it, such as powders and gems, still takes only gold no errand has reserved.
- **At a guild for anything else, the party tops up its powders to 2** (user, 2026-12-23: "I'm at a guild, do i have extra money? i do? great, let me pick up a powder or two"), against guards in any town. It is the shop's `stock` in the tree, as the grocer's food is, paid with the gold no errand has reserved: an Ambrosia trip that is chosen keeps its gold. ALTAIR counts as one, as it does for Dawn. No trip is made for them, nothing is reserved or remembered, and in an emergency none are bought. Torches up to 30 are topped up the same way, after the powders, with what is left (they have a `stock` since 2026-12-24), and after them gems (user, 2026-12-28): as many as the dungeon visit takes that wants the most of them, of those the party is ready for, and so none where every plan is known. In discovery 15 trips a game were made for gems alone, nearly all with none left.
- **An exploration packs the food that the gremlins it knows of on its way will take (2026-12-24), and so does a raid (2026-12-28),** on top of its own: 100 for each such square, shared among the living. They are back on every visit, and one dungeon has 27 in a row: with nothing packed for them the party turned back at the same square for 170,000 turns (discovery seeds 808 and 911).
- **Nobody goes down with less than full magic** (user, 2026-12-25). It comes back every turn on Sosaria and every fourth below, so every way into a dungeon but the walk to a fountain packs it: the party rests for what the walk to the door does not bring by itself, everyone with magic counted. It is asked at the door, not of a party that is in the dungeon already.
- **What time uses up is packed last:** food after torches, gold, keys, HP and MP. Packed sooner, it is eaten while the rest is fetched, and fetched again.
- **A fountain is for a party that holds a torch** already; none is fetched for it (2026-12-20). The Mark of the Snake asks for no ship of its own: its dungeon is reached by ship or by moongate, whichever the party has (stage 5).
- **Levels past 5 wait for the Mark of Kings** ("the highest level"), not for experience, which nobody can use without it. And nobody sets out for the highest level before everyone's experience for it is there (user, 2026-12-28): waiting loses none, and it takes one visit.
- **A level that is asked for is fetched in one visit** (user, 2026-12-28): when the depths or a Mark want one, nobody walks to Lord British for it before the experience for all of it is there, for as many as it is asked for. Experience isn't lost by waiting. Levels worth the walk by themselves are still fetched before that (next line).
- **Levels earned are fetched** when the max HP they would add is worth the whole visit, the walk and the time inside, 10 turns for each percent (the weighing is the user's, 2026-12-23, the 10 is not; until then: once two members were ready, and until 2026-12-28 only the walk counted). It is the second need of the quest, after the best gear in use, so it is seen whenever an errand ends (4.5), and no other way asks for it.
- **Finding out never waits for finding out.** A way to learn that lacks a fact or a place itself is closed, also to an errand that came to lack one while it waited. The party then finds out by the cheapest open way.
- **Food is shared out** (H, Hand), free and on the spot: all the party carries, the dead included, in equal shares for the living. The way is open while the hungriest would gain the tree's share_gain (10) or more, whether or not that is enough; a hunt near death waits for it too; then the grocer is next. He only sells: what he sells is in one pack, and the planner shares it out the same way (list B, 2026-12-19). How much he sells is the planner's, never the hands': as the errand sets out, the need's bar, and up to the grocer's stock (800 each, in the tree; user, 2026-12-25 and 27: at 150 a grown party bought food 44 times a game) as far as the gold in the purse goes (user, 2026-12-28; before, only the gold no other errand had reserved).
- **A short raid:** the top three levels of a dungeon, which the recordings tell from a full raid by what the party said on the way in. It has its own row of costs and a light pack (4 torches, food for the trip), so that a poor party need not hunt for what a full raid wants. It earns experience as well as gold (user, 2026-12-24).
- **Nobody hunts near death while anything cheaper is open:** a hunt wants a quarter of the HP from every living member, the mark at which "dying" begins, so the party heals first, for free if it can. The last resort is a hunt that stakes the game ("stakes" in the tree: a lost game by the risk rule, `entities/risk`), which is part of its price. The planner compares it with every other way out, and takes it only from a danger that would cost more than that if nothing were done: a party that starves or is poisoned whole, not one member of four. It is closed while someone holds the magic for a heal, and while there is gear to sell. (Until 2026-12-20 a hidden measure, "stranded", worked out beforehand who could pay for a rest.)
- **Spare gear is sold one way, near death or not (2026-12-26;** until then a sale near death was a way of its own, which staked a healing). At any time, only a party that carries gear nobody has readied, which a shop would buy, sets out to sell. If the sale fails and every way to gold is closed, the hunt is still the last resort.
- **Hungry, with too little gold for the whole bill, the party buys what its gold reaches** when the rest of it could only be earned by a way with stakes, or not at all. **A party that starves now buys before it hunts or raids** (user, 2026-12-23: "if they have gold they should buy food, not hunt"), as soon as its gold brings the hungriest share_gain (10) more food, what the walk eats counted; with less it hunts. A chest at hand is still opened first, and gear nobody uses still sold.
- **A healer is one visit and a fee for each member hurt** when the ways to heal are compared. The party sets out with one fee: the worst off need not wait for the others' gold. **A visit that served somebody before the gold ran out is done, not failed (2026-12-24)**: the healer is not set aside, and whoever is left is the next errand's. It failed until then, and parties died of poison with the gold for the cure (discovery seeds 881 and 904). A grocer who sold food before the gold ran out is done the same way (2026-12-25).
- **A rest is taken only with the food to end it** (2026-12-20). A rest that hunger breaks off is chosen again at the price of one that ends: seeds 48 and 99 rested and bought food in turns for thousands of turns. With no way to that food the rest is closed, and the party earns the gold for a healer instead. With too little food for the whole rest but enough to get nobody near death, it rests that far ("up_to" in the tree), at the price of the whole one.
- **Too poor to raise its dead, the party pays a healer only for the nearly dead** (user, 2026-12-20): the rest of its gold is saved for the raising. It is the same "up_to".
- **Food is shared before anyone goes to be healed:** a fountain and a healer ask that there is nothing left to share, and no more. Members raised at 0 HP with no food starved on the way while the others had food. An even but hungry party goes straight to the cure, and "starving" takes over if it comes to that. Only a rest wants 25 food each, as it eats. It is a gate and not on the list, where earning the gold comes before everything else.
- **A shop behind a locked door is known once the party has been through the doors of that town;** those it can walk to are known on entering. A town with a shop behind its doors is written down as locked, like one with people there.
- **Nobody sails for the castle without its last two clues,** what to insert and in which order.
- **Healing is counted by how much one outing heals.** A rest and a spell no longer look as good as a fountain.
- **Ashes are not a body.** A resurrection, cast or paid for, wants a body; a recall from ashes costs 900 gold.
- **Lord British is asked about the Mark** once a member past level 4 has earned a level he will not give; he says nothing of it sooner.
- **Talking in a town has no level gate,** as that is where the grocers are found. Those behind locked doors are a trip of their own: level 5 (all but two), 8 keys, gold for six bribes, food for the trip.
- **A rod is touched by all who lack its Mark, at the first visit (user, 2026-12-26).** An exploration has one member touch a rod to learn what it is. As soon as it is known to give a Mark that others of the living lack, each of them touches it there and then, but nobody it could kill. Until then the others walked on, and the party came back another time for their Marks. Nothing is remembered: on a rod, whoever lacks what it can give touches it.
- **Finding out has an end.** Each place there is something to learn is crossed off when there is no more: towns, locked rooms, Lord British, parts of Sosaria by land and by ship, the top three levels of a dungeon (level 3) and the five below (level 9). So are the pubs, the oracles, the Circle of Light and Dawn once they have told everything, or the party pays Dawn's guards again for nothing. Whoever carries out the errands must write these down.
- **A prisoner's cell is done with once he has been heard (2026-12-27).** Its door stays shut on every later visit, unless more is known behind it: another door, someone not yet heard, or ground that goes on. That was so only while one errand lasted. The next opened the cell again to see its corners, and the prisoner, who follows the party, stood in his doorway: it waited, gave up and came back up to 20 times in one game (5 of 150 in discovery).
- **Whoever follows the party into its only way out is drawn aside and walked round (J. B., 2026-12-27).** He steps toward the party at every turn and never onto it, so to wait in front of him is no help: the party steps back, he comes after it, and it goes round him and on. The walk is worked out afresh at every step, he by the game's own rule and everyone else standing where they are; only where there is no room for it is a guard bribed.

Changed **(after the hands, 2026-12-17)**:

- **The best gear is in use first.** It is the first need of the quest, and every purchase and sale of gear asks for it. Pieces are handed to whoever can use them better; what is left over is spare.
- **Weapons and armour are two needs, each with its own smith,** and cost by the piece: 5 gold for a dagger, 75 for cloth, for each member who has none. Selling is two ways as well, for each smith buys only his own kind. Nobody buys a +2 piece.
- **A raising is priced at the healer's fee** (user, 2026-12-26), 500 gold, 900 from ashes, whoever could heal the raised afterwards. On trial until then: 200 more when nobody could.
- **The healer raises, then cures, then heals.** Before the party sets out to raise anyone, it has the gold or the magic, and then food: 25 for each, the dead counted, from a grocer if it is short. The raising itself, by a healer or a spell, begins with an equal share of the food for everyone, the dead too. The hands do that at the last moment, so it doesn't matter what was shared or eaten on the way. The hungry raise nobody: if that share would leave less than 25 each, the starving line, the raising ends with "too little food", nothing shared and nothing paid, and the planner sends the party for food first. A party too poor to raise anyone is healed all the same.
- **The poisoned need ten points less of health,** for the poison takes a point again before the others are served. The line at which "dying" begins is the same for all. A hunt and a sale are simply closed below it.
- **Gold in hand is free to an emergency.** Only what must still be earned counts as steps. If several are hurt, only the fees that gold pays count, one at least: the worst off is healed where the party stands.
- **There is no second visit to the town the party is in:** only the counter and the walk to it count (the row `here` of the cost table). Lord British has no counter: the next level always takes a hunt first.
- **The grocer leaves the gold for the dead** when the party stocks up beyond its need: the healer's fee for each of them, and nothing while all live (2026-12-18; until then 500 gold, always).
- **A bribe comes out of one living member's purse.** Nobody has the time to collect 100 gold.

## 6. The tree file

The tree is one data file, `assets/data/quest_tree.toml`; [Autoplay 2.0's data files](../../autoplay-2-data.md) explains it and the cost table. Each node has an id, a label, a sentence about it, what it needs (all of these, any one of those), its sort (earned, packed or learned) and its gates. It starts from the 51 boxes of the published quest tree, plus the strength and supply nodes.

The planner and the game's screen read it. The published drawing can follow once it plays. The party panel shows the live chain: "Walking to the fountain, to heal, for the Mark of Fire."

## 7. What is kept, learned and left

**Kept**, because it states facts or does one job: the shop map (`services.py`), the clue table (since 2026-12-21 a file of 2.0's own, `assets/data/clues.json`), the tracer, the batch runner and the moments. Combat is untouched. Route finding, the trip planner, gear choices, threat tiles, dungeon sight and the note taker are written new ([the Handz design](2026-12-16-autoplay-2-hands-design.md), section 7).

**Learned from, not copied:**
- The user's rulings, gathered into one short list in the plan: no town fights except Dawn and a prisoner shut in; every dropped chest is picked up short of an emergency; a dungeon visit takes the gold it passes; a healthy party crosses a firing lane and moves on; and so on.
- Every traced failure, as a small test position the new autoplay must get out of: pinned by a squid, the dungeon door, the frigate that never comes, the healer and the dig site taking turns, Dawn with no gold.

**Nothing is borrowed (user, 2026-12-16).** This design first let the old controller's key-pressing routines stand in for a while. [The Handz design](2026-12-16-autoplay-2-hands-design.md) replaces that: the hands are new from the start.

**Left** (to Autoplay 1.0, which stays to choose): `controller.py` as a whole, the goal ladder in `planner.py`, and `discovery.gate`. The planner is written from this design with those files closed. They are opened afterwards, to ask what was forgotten.

## 8. How we will know

Judged on totals and medians over the six sets of 100 (both modes, three kinds of party), not seed by seed **(user)**. The figures to set beside it are in `docs/analysis/open-questions.md`.

| | Today (2026-12-15) | Wanted **(proposed)** |
|---|---|---|
| Deciding code and key-pressing code together (controller, planner, discovery, dungeon raid and knowledge) | about 10,200 lines | planner under 1,500, key-pressing under 3,000 |
| Wins | 566 of 600 | within about 5 in 100 of it in every set |
| Median walkthrough win, the user's party | 67,104 steps | no slower |
| Errands dropped with neither a failure nor an emergency | not counted | none |
| Passes with no named reason | not counted | none |
| If/then rules for one place, seed or monster in the planner | many | none |

The same seed must still replay the same game.

## 9. The order of work

Each stage ends with something to look at, and the user decides whether to go on.

1. **On paper.** The tree file, the notebook and the planner, pressing no keys. The recorded games supply the cost table; they hold too little (no torches, gems, experience, stats or notebook) to test the planner. That is done with a small simulation that plays supplies and errands from a new party to the end, in both modes, and with the old stuck positions set up by hand. It must never loop, stall or leave the party without a reason.
2. **The hands**, in the eight stages of [the Handz design](2026-12-16-autoplay-2-hands-design.md), section 11: from walking to Lord British to the change-over.

The old autoplay gets bug fixes only while this goes on.

## 10. Risks

- **The costs could be wrong enough to make silly choices.** Stage 1 shows that before any game is played.
- **Finishing errands could kill a party that should have turned back.** The emergency list is where that gets settled. It had eight entries when this was written, and should grow slowly; each is tested by itself.
- **Searching has no known cost.** Nobody can say how long an unheard clue will take. Searches get a plain estimate and a budget, and the recordings correct them.
- **The hands are a large part of the old controller:** counters, locked doors, ships, crowds. Rewriting them will take longer than the planner. Simplicity has to be defended there too.
- **The level 25 and stats gates set the pace.** In the recorded games every quest item was in hand at about half the game. If 2.0 is to be faster, the gain is in how gold and levels are earned, and perhaps in those gates.

## 11. Left to the builder

Names and file layout, the form of the tree file, how turn costs are first estimated, how the note taker's facts are stored, and how the test positions are saved.

## 12. What the review changed

An independent reviewer read the first draft against the code and the recordings on 2026-12-16. Its verdict: build it, with changes. Taken from it: cost in steps instead of turns; the order of the tree, not cost, picks the need; fight-or-flee choices as emergency nodes; one shopping total with gold reserved; everyone alive as a gate; one outing per errand; a fixed gold price by level; two numbers for each emergency; errands saved with the game; a simulation for stage 1; and better targets.

## Proposed from the 25 lost games of the 400 (for J. B. to settle)

In the code since 2026-12-25, and on `master`. Tried one by one at the user's word ("try them all"), each on the games it was meant for and on fresh seeds, where none lost a game. None adds a flag, a counter or a number of its own.

- **The whirlpool and a ship.** Aboard with the whirlpool in sight, the ship gets out of its sight before anything else and passes no turn (no rest, no cast; a head wind is gone round). When the wind lets it go no way at all, it passes the turn there as anywhere (user, 2026-12-27). No ship is boarded that the whirlpool is beside, nor any in a calm with it in sight: with no other way the party waits ashore until it can. Its square and those beside it are no way for a ship but as the goal. From the losing moments of six games: taken to Ambrosia 20 times in 48 without it, 2 with it.
- **On foot, round a shooter's reach.** Settled (J. B., 2026-12-28). A party two shots could kill (the line of `shot_proof`) goes round a shooter's reach where there is a way round, and does not hunt it; where there is none it walks on. Aboard it does not go round: a ship can't get away from a ship, and turned about in the fire.
- **Near death, the rest in a town.** Settled (J. B., 2026-12-28). On Sosaria the rest of `rest_near_death` is taken in the nearest town or castle the party knows, when the walk to its gate is shorter than the rest is long (the game's own healing rate). Nobody attacks there. The price of the rest is unchanged.
- **A starving party and a shooter.** Settled (J. B., 2026-12-27): it goes for it, as said at the `shooter` emergency above.

