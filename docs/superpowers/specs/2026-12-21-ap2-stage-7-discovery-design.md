# Autoplay 2.0, stage 7: discovery

2026-12-21. Design, from the draft `.superpowers/sdd/stage-7-draft-design.md` and the
user's six rulings at its end. Read against the code at c8ffdd5a. Built since, and on
`master` since 2026-12-26. Changed later: Dawn packs three ways to stop time and gold
for two bribes, not 1,000 gold (user, 2026-12-22); the search for the whirlpool is
priced from Autoplay 2.0's own games (`whirlpool` in the cost table); and a rod found
to give a Mark is touched at once by all who lack it, not by one member (user,
2026-12-26); and Dawn is seen before the party gets ready for its wizard (user,
2026-12-31). The tree is `assets/data/quest_tree.toml` now, `quest_tree.json` below.

## 1. Summary

- Discovery is the walkthrough's planner with an empty notebook and an empty map. The
  party knows only what it has seen or been told. No second planner is written.
- The planner's side exists and wins on paper (7 of 10). The hands lack the rest:
  nothing writes down what is seen or heard, ten of the eleven ways to find out have
  no job, and the map in the head is never empty or saved.
- New: **the pen**, which writes the notebook after every look; and **looking round**,
  a walk to the nearest square beside one not yet seen, used on Sosaria, on Ambrosia,
  in the Castle of Death and for an unknown way out.
- What to find out next is chosen by price, as any errand. Nobody guesses a clue.
- **Moongates (ruling 6).** A healthy, fed party steps through any open gate in sight
  whose far end it does not know, from the first turn, as it opens a chest in sight.
  "Fed" is food for the way home, reckoned from the moons' rule. The way home is an
  ordinary way by the gates, priced against what there is to find where it stands.
- **Rulings 1 to 5 are built in:** the whirlpool's loop is known; a gem for each
  dungeon level not mapped; empty isles of any size are dug; old chests get nothing of
  their own; the Exotics' clues keep the tree's order.
- **Checked in the game's code:** the Time Lord's order is the panels' order from west
  to east. Dawn is never drawn: only the jester's line finds it.
- Ten tasks. 1 to 3 come first, in order. 4, 5, 8 and 9 can be built together.
- The first whole game is judged by what it writes down and by a list of what would
  be stupid (section 12), not by its win.
- The speed branch is merged first; section 8 says what it must keep to.

## 2. What works today, and what does not (read at c8ffdd5a)

### Works (built and tested, some of it only on paper)

| What | Where |
|---|---|
| The Book: facts, spots, the kinds with something left to find out, crossing off, the gate table, saving | `quest/book.py:33-74`, `:103-124`, `:160-185` |
| A discovery Book: only the hunting circuits | `quest/fill.py:75-82` |
| The tree's need `learn` with eleven ways (talk, talk_locked, pub_line, oracle_line, ask_lord_british, pray, explore, explore_sea, explore_dungeon, explore_depths, dawn_wizard), and `knows` on every quest way | `assets/data/quest_tree.json` |
| The planner asks to learn when a way lacks a fact or a place | `quest/planner.py:345-346` |
| It takes the cheapest way to learn; a way to learn never waits on learning | `planner.py:369-373`, `:400-403` |
| A place with no known way there is closed, not tried | `planner.py:342`; `player/trips.py:104-108`, `:148-152` |
| The whole of discovery on paper: 7 of 10 won, against 17 of 20 in walkthrough | `quest/sim.py` (`_learn`, `_found`, `_talk` to `_dawn_wizard`); stage 6, task 6 report |
| An empty Chart; squares in sight are noted; a town is known whole on entering, where people leave the party alone (`strolled`) | `hands/chart.py:44-47`, `:51-75` |
| A square not known is a wall to every route | `hands/route.py:58`; `hands/levels.py:171-173` |
| Empty Levels, filled from what is lit: a trap by springing it, a fountain by its line, a rod by the Mark a member got, a wrong map by the game's refusal | `hands/levels.py:92-148` |
| The job that explores a dungeon, and the gem | `hands/dungeon_jobs.py:112-123`, `:160-170`, `:41-49` |
| Moongates: seen open, and landed on, into the Book; a gate to a site not known is never stood on by chance; the way by gate between two known sites | `hands/gates.py:37-50`, `:58-66`, `:87-103` |
| Empty ships and pirates, as seen | `hands/hands.py:160-161`; a pirate out of sight is struck out only when seen to go (`hands/sea.py:33-54`) |

### Does not work

| What | Where |
|---|---|
| The player always starts with the full Chart; the watch script with the full Book. There is no switch | `player/player.py:76`; `scripts/watch_ap2.py:123` |
| In a real game nothing writes a fact or a place into the Book, but gates and ships. Only the paper game does | `hands/hands.py:154-163`; `quest/sim.py`, `_learn` and `_found` |
| No reader of clues in Autoplay 2.0. The clue table and the list of facts live in the old autoplay; `book.FACTS` is a second copy held by a test | `quest/fill.py:17`, `quest/sim.py:42`; `quest/book.py:33-39` |
| No job for: talk, pub_line, oracle_line, pray, explore, dawn_wizard. Asking Lord British is marked not built. So ten of the eleven ways to learn are closed | `hands/jobs.py:83-115`; `player/orders.py:17` |
| Nothing sets the signal `shut_in` | `player/orders.py:18-19` |
| The Chart is not saved with the player; the Levels cannot be saved at all | `player/player.py:187`; `hands/chart.py:204` |
| A region of Sosaria costs nothing and is never "no way": only spots on other maps are checked | `player/trips.py:107-112` |
| The hunt walks a circuit over land it has not seen: with no way, its walk's `instead` is a turn passed | `hands/field_jobs.py:215`, `:225-234`; `hands/hands.py:131-132` |
| The hands read the game's data where discovery may not: Ambrosia's way out; the four shrines' squares and stats; the four panels and their order; which place a gate square leads to | `hands/chart.py:188-199`, `hands/order.py:83`; `hands/ambrosia_jobs.py:19-20`; `hands/castle_jobs.py:16-17`; `hands/chart.py:183-186` |
| Ambrosia's pirates are only in the walkthrough's Book | `quest/fill.py:131-134` |
| A way over Sosaria takes one moongate, never two in a row | `hands/gates.py:14-15`, `:85-101` |
| The cost table knows which places take a ship (`sea`) | `quest/costs.py:108-126`; the whirlpool's search is added to any trip whose way in is the whirlpool's square (`:118-119`) |

## 3. What the quest needs to know

"Fact" is one of `book.FACTS`. "Spot" is a kind of place in the Book. The lines are
from the clue survey (`docs/analysis/2026-12-08-discovery-mode-clue-survey.md`).

| Knowledge | Where the game lets a party learn it | Held in |
|---|---|---|
| Towns, dungeons, the other castle | Their tiles in sight on Sosaria (`towne`, `dungeon`, `castle`) | Chart; spots `town`, `dungeon`, `castle`, and with them `untalked`, `unexplored`, `undelved` |
| Shops and healers | Entering the town: all that can be walked to; the rest once a door is opened (user, 2026-12-16) | Chart; spots `grocer` ... `oracle` |
| Lord British, who raises levels | Talking to him, as to anybody in his castle: "EXPERIENCE MORE!" (user, 2027-01-01) | spot `lord_british`, `unasked` |
| Past level 5: the Mark of Kings | Lord British's own line (`screens/town.py:65`) | fact `mark_kings` |
| Marks come from rods in dungeons | Devil Guard (by moongate only); the oracle | facts `marks_dungeons`, `mark_names` |
| Where a rod is | Lit, in sight; most are behind secret doors, which a gem shows | Levels |
| Which Mark a rod gives | A member touches it (`hands/levels.py:144-147`) | Levels; spot `rod:<mark>` |
| What a fountain does | A member drinks | Levels; spot `fountain:<kind>` |
| Where a moongate stands | Seen open: Trammel's number (`gates.py:45-46`) | spot `moongate:<n>` |
| Where a gate leads | The rule is known from the start (`world/moons.py:54-65`, `screens/overworld.py:1839-1845`). The far site: by landing on it (`gates.py:47-50`) | spot `moongate:<n>` |
| Guards take bribes | Moon | fact `bribe` |
| Dawn: that it is, when, where | Britain, Moon; exactly: only the jester in the castle (a key, lava). It is never drawn (below). It can be entered only on a double new moon (`world/portal_entry.py:108-120`) | facts `dawn`, `dawn_where`; spot `dawn` |
| Exotics: needed, dug up, on isles | Britain, Grey; "dig" and "on isles" only from Dawn's wizards: one who blocks the way, heard before he is fought, and the one behind him | facts `exotics`, `dig`, `dig_isles` |
| Which squares | Digging: "EXOTICS!" or "NOT HERE!" (`special_commands.py:172-187`) | new spot `isle`; then `dig:weapon`, `dig:armour` |
| Ambrosia is past the whirlpool | Britain, Moon, pub lines 10, 50, 60 | facts `ambrosia`, `whirlpool` |
| Where the whirlpool is | The loop along the sea's rim is known (ruling 1); the whirlpool itself only in sight | spot `whirlpool`: the loop's first waypoint |
| Shrines; search them for Cards | Moon, Montor West (a bribe and a key), the oracle | facts `shrines`, `search` |
| Where a shrine is | Its tile in sight on Ambrosia (`shrine`) | Chart; new spot `shrine` |
| Which shrine it is | Entering: "WELCOME TO THE SHRINE OF ..." (`world/shrine.py:26-27`). Its Card: a member searches there and has it (`special_commands.py:204-222`) | spot `shrine:<card>` in place of `shrine` |
| The way home from Ambrosia | Its whirlpool tile in sight | Chart |
| Exodus is past the snake | Britain | fact `snake`; spots `serpent` (the snake's tiles seen), `castle` |
| The snake is passed with a Mark and a word | Fawn, Devil Guard. The yell needs the Mark of the Snake (`overworld.py:1250`) | facts `invoke`, `mark_snake` |
| The word | Praying on the middle square of Yew's circle (`special_commands.py:196-201`) | facts `pray`, `circle`, `evocare`; spot `circle` |
| Four Cards into four panels | Montor East, Death Gulch | fact `insert` |
| Their order | The Time Lord alone, in the Dungeon of Time (by moongate only) | fact `card_order`; spot `time_lord` |
| The Castle's inside, the panels | In sight | Chart |
| Ambrosia's pirates | In sight, each visit | the Book's pirates, as today |

Two of these are worked out, not read. The spot `dawn` from `dawn_where`: the line
gives "WEST-8, SOUTH-35" of the castle, and the party knows the castle's square. The
spot `circle`: the square in the middle of the four who say "WELCOME TO THE CIRCLE OF
LIGHT".

**The panels (checked).** The Time Lord says: "THE ONE WAY IS LOVE, SOL, MOONS & DEATH,
ALL ELSE FAILS." (`world/dungeon.py:101-102`). The panels stand in that order from west
to east: Love at x 30, Sol 31, Moons 32, Death 33 (`screens/final.py:102-107`). A Card
must be at its own panel and be the next of that order, or its holder dies
(`final.py:359-365`). No line of the game says that the order is also the panels' order
from the west. The party reads it so, as a reader would, and the code agrees. So the
hands put the first Card of the order into the westmost panel in sight, and go on east.

**Dawn (checked).** The window never draws Dawn. The renderer draws the map's own tile,
the things, the monsters, the people and the open moongate (`ui/renderer.py:155-224`);
Dawn's square is forest in the map file (tile 3 at 37,53 of `assets/maps/sosaria.json`).
On a double new moon the game only keeps monsters off that square
(`screens/overworld.py:2172-2188`) and lets Enter through (`portal_entry.py:108-120`).
So Dawn cannot be found by looking. The one way is the jester's line. The eyes need no
change, and nobody watches forests.

## 4. The pen: who writes the Book

One new part, in `player/` (it sees the Book, the Chart and the picture). After every
look on a map it writes down what is new. No job writes the Book. It holds:

- **Places.** A tile in sight that is a place becomes a spot, with its open kinds, as
  the paper game's `_found` does. On arriving in a town, its shops; a shop behind a
  locked door when the door has been opened.
- **Below ground.** A rod or fountain whose kind the Levels have learnt; the Time Lord.
- **Clues.** Every line the log shows is read against the clue table. The table moves
  out of the old autoplay into one home in the game's data, with the notes for each
  fact. `book.FACTS` and its test go: one list.
- **Ends.** It crosses off what has no more to tell (`book.py:11-18`): a town talked
  through, the pubs when the last line is bought, a region seen whole, a dungeon's
  levels looked over, a site whose three gates all lead to known sites.

At the start it adds the regions of Sosaria, 16 squares across, as `unseen` and
`unseen_sea`, as `quest/sim.py` does for its party. The size is the paper game's
`REGION`; it moves to the tree, its one place.

The pen also writes: a shrine seen on Ambrosia, as `shrine` until it is known which;
the snake's squares; and, once "dig on isles" is heard, each
square of a land seen whole that holds no town, dungeon, castle or gate site, as `isle`
(ruling 3: no cap on its size).

## 5. How the party decides what to find out next

It does not guess what a clue will say. "Choosing which to buy would assume the
answer" (user, 2026-12-08). The rule is the planner's own, unchanged:

1. The first unmet need of the quest with an open way is taken. If its cheapest way
   lacks a fact or a place, `learn` is asked (`quest/planner.py:345`).
2. Every way to learn is priced as any way: the walk to its nearest open spot, the
   outing's steps from the cost table, the trip's risk, and its gold as the steps to
   earn it (`planner.py:423`). The cheapest wins.
3. The tree's gates keep the dear and deadly ones late: level 3 to explore a region,
   the Mark of Kings and level 9 for the depths, level 12 and what it packs for Dawn,
   keys and a bribe for locked doors.
   - **But of several places, the one a clue sends the party to comes first (user,
     2026-12-28).** "SEEK THE JESTER IN CASTLE FIRE!" sends it to Lord British's castle
     before any other town; and a dungeon it knows by name is such a place too: Time once
     it has heard of its Lord, the Snake and Fire for their Marks. That is no guess at what
     will be said or found there. It only says which town or dungeon is the first: whether
     the party talks or explores goes by the cost as above, no place is ruled out, and the
     level a visit takes stays as it is. One table says which clues send it where and what
     for (`sends` in `clues.json`). The pen writes the place as `told`, and crosses it off
     once what it seeks is known, there or elsewhere; the planner knows only the spot.
     Going there ahead of all other finding out was tried: into the depths far too early,
     24,000 turns more a game.
   - **Dawn comes before all other finding out, once the jester has told where it is (user,
     2026-12-30).** His line says to go there. By cost alone the party bought every line of
     the oracles first, as each was cheaper than the trip to Dawn, and all of them together
     dearer. The tree says so of that way (`sent_by`, the facts that send the party there);
     while it is closed or set aside the party finds out by cost, as before.
   - **The first visit to Dawn is to a strange town (user, 2026-12-31).** Leveling up and
     buying powders for a wizard nobody has told the party of "feels like cheating". So
     Dawn is two places in the Book, as a town with locked doors is. `dawn` is written
     from the jester's line, and its visit (`visit_dawn`) has no gates and packs only
     food for the wait. It hears whoever can be got to, attacks nobody, and is over once
     it has seen the wizard whom two others wall in: that is `walled_in`, found by
     seeing him. Only from then on is there a way to him (`dawn_wizard`), with the gates
     and the pack it had; it comes before other finding out too. A party that has all of
     it in hand by then goes on to him without leaving.
4. A spot with no more to tell is crossed off. A spot with no known way there is
   closed. When no way to learn is open, the need is closed and the next need of the
   quest is taken. So a party never stands still for want of a clue.

**The Exotics' clues (ruling 5).** The tree's order stands. A party with a ship seeks
the dig clues before levels and Marks, while ways to learn are open; Dawn's own gate
then holds the last clue back and the party goes on. The first whole games are looked
at for this (section 12).

**Chests in an explored dungeon (ruling 4).** Nothing of its own. `raid` and
`raid_short` go to the chests the Levels know; a visit that brings nothing is set
aside by the planner's one rule.

## 6. Moongates

### What the rule alone tells

A gate stands at site T while Trammel shows T, three phases of four turns, and leads
to the site of Felucca's number (`world/moons.py:27-29`, `:54-65`;
`screens/overworld.py:1839-1845`). So from site T a party can only ever reach the
numbers 3T, 3T+1 and 3T+2, counted round 8. It knows this, and so the whole web of
numbers, before it has seen one far site. What it lacks is where each number lies.

### A gate in sight (ruling 6)

Built as the chest in sight is (`quest_tree.json`, emergency `chest`; signal `chest`
in `player/view.py`):

- **A signal, `gate`.** An open gate is in sight; the moons show, now or while it
  stays open, a number whose site is not in the Book; and the hands know a way to the
  site that is short enough to be on it then. `player/view.py` raises it, from the
  picture, the Book's table and the moons' rule.
- **An emergency, `gate`,** the last in the list, below the chest. Being last is the
  "no emergency" of your ruling: poison, hunger, a dying or dead member, the dark and
  a chest all come first.
- **Its one way, `step_through`,** with its two conditions as needs, in the tree's
  own words: `["hp", "fit", "living"]`, the party as healthy as it must be to set out
  to fight; and `["fed_for_gate"]`, food for the way home. An emergency's own way is
  open only when it lacks nothing (`planner.py:_relief`), so nobody is sent to heal or
  shop for a gate: a party that is not fit or not fed lets it pass.
- **No level is asked.**

The job walks beside the site and steps on when neither of the two phases the next
turn may be in would carry it to a site it knows: `gates.may_stand` turned round. The
wait beside it has a named goal, that gate. The landing is written down with
Felucca's number (`hands/gates.py:47-50`).

### The food for the way home

The party knows the numbers, not the places. That is enough.

- **Home** is a site it knows on a land where it knows a grocer. Before it knows any
  grocer, home is the site it steps from.
- From the number F it will land on, it reckons the gates back to a home site by the
  moons' rule alone: which gate opens when at F, where that one leads by its number,
  and so on. It needs no square of any site on the way: it lands on each and waits
  there. It takes the longest of the four turn counts the moons do not show.
- `fed_for_gate` is met when every living member holds the starving line and the
  rations those turns eat (a tenth of a ration a turn, `entities/upkeep.rations_eaten`).
- The figure is worked out each time and written down nowhere. It is reckoned by the
  hands' own rule for a gate (`gates.may_stand`), which takes only the first or the last
  gate of a site's round, as the one between can't be told in time (`gates.py:10-12`).
  Your table (132 turns at most from sites 0 and 3) and my own count (140 from the
  other six, back to the site left) both let any gate be taken, so the hands' figures
  are somewhat higher. Every number still leads to every other by first and last
  gates alone. Task 6's trial prints the table.

### The way home is an ordinary way

There is no emergency for it and no rule that sends the party home (your word: "it's
not like we can't find our way back or continue exploration from the destination").

- **`gates.way` plans over the numbers.** A way over Sosaria may take as many gates as
  it needs. A site whose square is not known may stand in the middle of it: the party
  lands on it, steps beside it, and steps on again for the next gate. The first site
  of a way must be known, with a walk to it; the last must be known, with a walk from
  it to the goal.
- **So every errand at home has a way from any pocket,** with its true length: the
  grocer, the healer, a hunt, Lord British. The trips give the planner those turns
  (`trips.over`), waits and all, in the place of the distance.
- **The planner prices it** against what there is to do where the party stands:
  looking round the pocket, a town there, the next unknown gate. Nothing else decides
  whether it stays or goes.
- **Hunger or a wound takes it home** by the errand that meets them: the grocer's or
  the healer's way is open, at its length by the gates.
- **Each landing is written down as it happens,** and the way is worked out again
  from there. An unknown site on the way becomes a known one.
- **Its ship** stays where it lies. The Book keeps its square (`book.ships`). A gate
  never carries a ship: the sites are land. The whirlpool may take a ship left alone,
  as it may today. A horse goes with the party (`gates.py:14-15`).
- **The errand under way** waits under the `gate` emergency, as under any. After the
  landing it is looked at again: its way is now the way by the gates, with that
  length. It is taken up from its door and packed again (the overall design, 4.5), or
  gives way to an earlier need that can be met where the party stands. As built, an errand
  carried off by a gate goes on with the pack it has, since the party is still on Sosaria:
  its budget and the hunger emergency catch it.

**Stepping on from a pocket.** `gate` is the last emergency and the only new one. On a
pocket the gate that opens is the one of the site the party landed on. If the moons
then show a number it does not know, the hands have a way to the site (it is beside
it), and the party is fit and fed for the way home from that next number, it steps
on. If it is not fed for that, it does not, and the grocer's errand takes it home by
the gates it knows.

**Three cases this leaves, each settled in the prices:**

1. *A rest.* A rest outside asks for `ashore`, which today is unmet when the way to
   the hunting grounds is by ship or gate (`player/trips.py:158`). With gates planned
   over the numbers that would send every party on a pocket home before it may rest.
   `ashore` is there for a ship that may be lost; a gate can't be. So `on_isle` is
   raised only when the way back needs a ship.
2. *A land seen in pieces.* The last site of a way must have a known walk to the goal.
   A home site seen from afar, with unseen squares between it and the town, is no end
   of a way yet. The site the party stepped from always is one: it walked there. If
   the reckoned way must end there, it is longer, and its price says so.
3. *An errand with no way though the party is well fed.* It can only be a place on a
   land with no site the party knows, such as an isle seen from a ship. That is closed
   as today, and the next need is taken. The numbers lead from every site to every
   other, so no place on a land with a known site is ever without a way.

**Two gates in a row** need nothing more: after each landing the same signal is read
and the same prices are asked.

### A gate not in sight

`explore_gate` is a way to learn, priced like the others. Its spot is the new open
kind `unstepped`: a site the party knows, with a gate to a number not in the table.
It has no level gate (your ruling). It packs `fit` and food for the walk, the wait and
the way home. The pen crosses a site off when all three of its numbers are known.

### What the hands must learn for this

A way over Sosaria takes one gate today (`gates.py:14-15`, `:85-101`), and only
between sites whose squares are known. Both change, as above. `gates.may_stand`
already treats a gate to an unknown site as leading elsewhere (`gates.py:58-66`).

## 7. Places it must enter without knowing them

**Looking round.** A square the party can stand on and knows a way to, beside one it
has not seen, is a frontier square. Looking round walks to the nearest, again and
again; of squares as near as each other the game's own number picks one (the hands'
design, 3.1). Standing there shows the squares beside it, so the frontier always shrinks. It
is the old autoplay's frontier (`autoplay/discovery.py:434-479`) without its cache and
bit map: the Chart is the record.

**A region of Sosaria.** The planner picks the region; the job looks round until every
square of it has been in sight (the pen crosses it off) or no frontier square of it
has a way (failed, "no way"). The trip's price says "no way" for such a region
(`player/trips.py`), so it stays closed until a ship, a gate or new land gives one.

**The hunt.** With no way to its circuit's next waypoint it walks to the known square
nearest it (the walk's `instead`, `hands/order.py:61`), and passes no turn. So a new
party sees its home ground by hunting on it.

**The whirlpool (ruling 1).** The loop along the sea's rim is known, like the hunting
circuits (`world/grounds.py:55`). The ship sails the part that lies on water it has
seen; where the next waypoint lies on water it has not seen, it looks round at sea
towards it. With the whirlpool in sight it sails at it, as today. The way's spot is
the loop's first waypoint, so the trip is open as soon as the clues are heard. The
cost table's 900 steps for the search stand (`quest/costs.py:118-119`).

**Ambrosia.** Nothing is known on arrival (user, 2026-12-16). The visit goes to a
shrine it knows and wants; else to the nearest shrine seen and not yet entered; else
it looks round. At a shrine not yet known, one member searches and one enters with an
offering of one point's gold, or of nothing if nobody has it: the Card found, the
welcome and what the gold does say which shrine it is
(`special_commands.py:204-222`, `world/shrine.py:26-27`). No clue speaks of gold there.
So the first trip, `try_shrines`, goes with what gold there is and tries all four, and
no gold is saved up for a shrine not tried yet (user, 2027-01-01): before the trip for
the cure those it comes by must be known, before the trips for stats all four. (All four
before the cure was tried first: in one game of 20 poison on the way to the last sent
the party home 36 times.) It is given
only where the points are wanted: the trip for the cure buys the cure first, as
`Member.cure` says today (`entities/stat_targets.cure_points`). The way home is
Ambrosia's whirlpool once its tile has been seen; until then leaving means looking
round. To any of these shrines with no way on foot it goes along the waters that lead
there for a pirate, whose ship is the way, whether it knows which shrine it is or not
(2026-12-24). The 8 keys of the trip cover doors opened in error. The gem stays the fallback
you named, not built.

**The Castle of Death.** A new need, `castle_plan` (your ruling of 2026-12-16: a need
of its own, with exploring as its one way): the Chart knows a way from the door to the
four panels. It stands last in `enter_castle`'s needs, after `at_castle`. Its way,
`explore_castle`, looks round inside, and asks for `at_castle` itself: so nobody looks
round without all that setting out for the Castle asks for, the Cards with it (2026-12-24). It goes in
at the gate first, as in every town (user, 2026-12-24; the hands' design, 3.1). In the walkthrough it is met from the start. The
panels are the squares under the machine's four tiles, known when seen. The Cards go
in by the Time Lord's order, the first at the westmost panel (section 3).

**Below ground (ruling 2).** `explore_dungeon` and `explore_depths` pack one gem for
each level of the visit whose plan the Levels do not know (`levels.plan_known`), bought
at a guild before setting out. On each such level a member peers first. The count is
read from the Levels and the tree's `top_levels`; no new number. An unknown fountain is
tasted by the fittest member over 60 percent, poisoned or not (2026-12-28)
(`docs/analysis/hands-what-was-forgotten.md:385`), but on a level whose
writing, once read, says "DON'T DRINK!" it counts as poisoned (user, 2026-12-28); an unknown rod is touched by one
member whom it would not kill. The Mark it gives opens the tree's own way to that rod
for the others. The depths wait for the Mark of Kings, as ruled.

## 8. A map that grows: what the speed branch must keep to

`ap2-speed` keeps tables per chart for `eyes.look`, the route and the Chart. Until now
a chart never grew. In discovery it grows at almost every step. This must hold:

1. **The Chart counts its changes,** as the Levels do (`hands/levels.py`, `changes`).
   The count moves when a square becomes known, or is known as something else: a door
   locked again on entering (`chart.py:62-75`), a machine tile turned to floor.
2. **Every table made from the Chart carries that count,** or is dropped when it
   moves: the lands, the walks, the exits and yells, any table of the route, and what
   the fire reckons from the water behind a forest. None is filled once when the Chart
   is made.
3. **"No way" is the answer that goes stale.** A way found stays a way as squares are
   added. A "no way", a land's edge, or "not on the same land" must never outlive the
   count.
4. **A full chart pays nothing for this.** Its count moves only where it does today,
   so the walkthrough keeps the speed the branch wins.
5. **An empty chart is cheap to make.** `Chart._strolled` makes a throwaway chart on
   every arrival in a town (`chart.py:80`); tables are built when first asked for.
6. **The eyes keep nothing from one look to the next** (`hands/eyes.py:1-3`). What the
   branch keeps there must be the game's own unchanging data, never what was in sight.
7. **Tables are not saved.** A loaded chart builds them anew.
8. **One test proves it:** a chart filled square by square, in two different orders,
   answers every route and land question as a chart given the same squares at once.

The speed branch is merged before task 1. Tasks 1, 3, 6 and 9 change the Chart, the
route or Go.

## 9. What the hands lack

- A switch: the player takes the Book and the Chart it is given (`player.py:76`).
- The Chart's count of changes; saving the Chart and the Levels with the player.
- Looking round, and the job `explore` on it; the hunt's walk towards its circuit.
- Town jobs: talk (everyone but guards), pub_line and oracle_line (as far as the
  reserved gold goes), pray, asking Lord British (`jobs.py:115`). The signal `shut_in`
  (gone since 2026-12-28: it never came up) and the way out of a prisoner's cell.
- `visit_dawn`: stand on Dawn's square, wait for the double new moon (a named goal),
  enter, and talk as in any town, till the walled-in wizard is seen (user, 2026-12-31).
- `dawn_wizard`: enter in the same way, or go on from there; beat one of the two wizards who block, talk to the one behind; then out,
  with time stopped (ALTAIR, else a powder) when a guard comes near, and a bribe
  only as the last means (user, 2026-12-22). Talking to the castle's jester means a key and lava.
- Below ground: the taster, the one touch, the gem on a level not mapped.
- `step_through`, for the gate in sight and `explore_gate`; ways by several gates,
  and through sites known only by their number.
- `dig_isle`: one member digs on an `isle` square. "EXOTICS!" makes it the site of the
  piece the member got; "NOT HERE!" crosses it off (`special_commands.py:172-187`).
- The whirlpool's loop over water not yet seen (`sea_jobs.py:53`). Ambrosia's visit
  and the Castle's Cards without the game's tables (`ambrosia_jobs.py:19-20`,
  `castle_jobs.py:16`).
  `chart.exits` only for squares seen (`chart.py:194`).
- In the trips: a region's frontier as its goals; the turns of a gate's way home.

The hands stand at 3,710 lines; their alarm is 3,800. This stage adds some 500 to 700.
By your rule of 2026-12-21 the alarm is answered with a look for fluff and then
raised; the whole-stage review gives the figure.

## 10. The tree, the Book and the numbers

**New in the tree.** Ways: `step_through`, `explore_gate`, `dig_isle`,
`explore_castle`, `buy_gems`. Needs: `castle_plan`, `gems`, and the condition
`fed_for_gate`. One emergency: `gate`, after `chest`.
Changed: `explore_dungeon` and `explore_depths` pack gems; `enter_castle` asks for
`castle_plan`; `ambrosia_cards` and `ambrosia_stats` take the loop's first waypoint as
their spot. A way whose job is not built yet is closed by itself
(`player/orders.py:17`), so the lines can all go in with task 2.

**New in the Book.** Kinds `shrine`, `isle`, `unstepped`. `book.FACTS` goes; the facts
are the clue table's.

**New signals.** `gate`; `shut_in` is set at last (gone since 2026-12-28). `on_isle` is raised only for a way
back that needs a ship.

**Numbers.** None is new. The region's 16 squares move from `quest/sim.py` to the
tree. The cost table gets rows for the new ways, each a plain estimate marked "guess"
until games are recorded. No gate, counter or tracker is added: `gate` is read
from the picture at every look and remembers nothing.

## 11. Build order

Each task ends with its trial, run capped as the project rules say.

| # | Task | Files it changes | Trial that proves it |
|---|---|---|---|
| 1 | The switch and the save; the Chart's count | `player/player.py`, `hands/chart.py`, `hands/levels.py`, `scripts/watch_ap2.py` | A discovery game starts, is saved at turn 200 and loaded: Book, Chart and Levels are equal. The test of section 8. The walkthrough's tests pass unchanged |
| 2 | The pen; the clue table's one home; all new lines of the tree, kinds of the Book and names of signals | new `player/pen.py`, new clue data and its reader in `quest/`, `quest/book.py`, `quest/fill.py`, `quest/sim.py`, `quest/view.py`, `quest_tree.json`, `player/player.py` | A walkthrough game with a second, empty Book beside it: at the end every place the party saw is in it, on the square the full Book has. Every line of the survey gives its facts. The paper game plays as before |
| 3 | Looking round; `explore` by land and sea; the regions' price; the hunt's walk | new `hands/look_round.py`, `hands/field_jobs.py`, `player/trips.py` | 10 seeds from the start, levels given: every town and dungeon of the mainland in the Book; with a ship, the isles and the whirlpool seen. No turn passed without a named goal |
| 4 | Town jobs and `shut_in` | `hands/town_jobs.py`, `player/view.py` | Each town once: everyone the paper game counts as reachable is heard; nine pub lines for 450 gold; the prayer gives the word; no fight in a town |
| 5 | Dungeons unknown: gem, taster, touch | `hands/dungeon_jobs.py` | Perinian's top from empty Levels: the rod of Kings found, touched, in the Book, 10 of 10 home. The Dungeon of Time with a level-9 party: the Time Lord heard |
| 6 | Gates: the signal, `step_through`, ways by several gates and over numbers, the reckoning, `on_isle` | `hands/gates.py`, `hands/go.py`, `player/view.py`, `player/trips.py` | From the first turn beside site 0 with an open gate: stepped through, home again, 24 of 24, nobody starved. A party at 30 food lets the gate pass. From sites 0 and 3 alone, all eight end in the Book. A hungry party on a pocket goes home to the grocer by the gates. The table of the ways home is printed |
| 7 | Dawn | new `hands/dawn_jobs.py`, `hands/town_jobs.py` (the jester) | 10 seeds at level 12 with 1,000 gold: the jester heard, Dawn entered on the double new moon, "on isles" heard, the party out alive |
| 8 | Isles and the whirlpool | `hands/sea_jobs.py` | With a ship and the clues: both Exotics dug, 10 of 10; the whirlpool reached from a Chart that holds what one voyage showed |
| 9 | Ambrosia and the Castle unknown | `hands/ambrosia_jobs.py`, `hands/castle_jobs.py`, `hands/order.py`, `hands/chart.py` (exits) | `watch_ambrosia` from an empty Chart: four shrines found, named and left, 5 of 5. `watch_castle` from an empty Chart with the kit: 10 of 10 won |
| 10 | The whole game; the test that knowledge closes (survey 10.10) on the tree; README; `fill.py` and `sim.py` no longer read the old autoplay | tests, `README.md`, `quest/fill.py`, `quest/sim.py` | Section 12 |

**What can be built at the same time.**

- 1, 2, 3: one after the other. 1 and 2 both change `player/player.py`; 3 needs both.
- 4, 5, 8, 9: together. Each has its own job file. Each adds one line to
  `hands/jobs.py`, which the controller joins at the merge.
- 6: not with 3 (`player/trips.py`), not with 4 (`player/view.py`), not with 9 (the
  Chart and Go under one way). It can run beside 5 and 8.
- 7: after 4 (the same town file, and it uses its talk).
- 10: last.

Your rule of one builder at a time for the usage stands unless you say otherwise; this
only says what would not collide.

## 12. The first whole game in discovery

Seed 0, `watch_ap2 --discovery --win`, read from its choices and its Book. A win is not
asked of the first game. It must show:

1. The Book at the end, by page: every fact with the line and place it was heard at;
   every town, dungeon and gate site with the turn it was first seen.
2. No fact and no place in the Book before the turn the party saw or heard it. The pen
   is checked against the trace for this.
3. The first gate in sight stepped through, the party home after it, and its food
   never under the starving line on the way.
4. The order things were learned in, beside the clue survey's reveal order.
5. Turns by kind of errand: learning, earning, the quest. The walkthrough's seed 0
   took 65,032 turns; the old discovery took about twice a walkthrough.
6. How far it got in the tree, and what it lacked when it stopped.

**Stupid, and mended at once:**

- a turn passed with no named goal;
- acting on what it was not told or has not seen (a dig before "on isles", a yell
  before the word, a walk straight to a town never in sight);
- the same person talked to twice, a pub line bought twice, a region looked over
  twice with nothing new in between;
- stepping through a gate while starving, poisoned or with someone near death;
- starving on a far pocket with a gate standing open beside it;
- a gem peered on a level whose plan is known, or a visit below without the gems it
  packed for;
- more than one point's gold given at a shrine before it is known which shrine it is;
- a Card put into a panel out of the Time Lord's order;
- walking back and forth between two frontier squares;
- leaving Ambrosia or the Castle for something the trip was packed for.

**Not stupid, only looked at:** a slow game; a death in a fight; the Exotics' clues
sought before levels (ruling 5); a win rate under the walkthrough's. Then a set of 16,
read for the stupid list only.

## 13. Risks

- **Time.** The old discovery had the land given. This one must see it too.
- **A far pocket.** A party may wait there well over a hundred turns for its gate. It
  is fed for it; it is not safe from what walks there. Nothing sends it home but the
  price of what it needs there.
- **Dawn's wizard** is the one fight in a town, and was the old mode's riskiest step.
- **The first Ambrosia trip** is longer than the cost table's figure; if trips are
  broken off, the figure is measured anew.
- **The jester** stands on lava behind a locked door. If parties die there, Dawn is
  not found and the game cannot be won; task 7's trial is the first to say.

## 14. Rulings this design rests on

2026-12-08: every pub and oracle line is bought; "on isles" is heard the originals'
way. 2026-12-16: Sosaria, Ambrosia and the Castle are known only as seen, a town whole
on entering; the Castle's plan is a need of its own; shrines are found by exploring,
the gem is the fallback. 2026-12-21: gates are learned by seeing and the moons' rule
is known; the depths only with the Mark of Kings; rods unknown until touched; and the
six rulings on the draft: (1) the loop is known, (2) a gem for each level not mapped,
(3) isles of any size, (4) nothing of its own for old chests, (5) the tree's order for
the Exotics' clues, (6) a gate in sight is stepped through by a healthy, fed party.

The README was changed with it: 2.0 finds the moongates for itself.
