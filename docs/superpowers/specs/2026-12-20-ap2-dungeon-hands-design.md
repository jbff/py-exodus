# Autoplay 2.0, stage 4: the dungeon hands (design)

Date: 2026-12-20. Branch `autoplay-2`. Task D of
[the stage 4 plan](../plans/2026-12-19-ap2-stage-4-dungeons.md); goes with
[the stage 4 design](2026-12-19-ap2-stage-4-dungeons-design.md) and
[the hands' design](2026-12-16-autoplay-2-hands-design.md).
Status: built (stage 4b). Written on paper first: where the build differs, "As built"
in section 8 says so. Section 13 is what was seen on 2026-12-19. Since then: the
tree is `assets/data/quest_tree.toml`; the costs named here have been measured anew
in whole games ([the settings](../../analysis/ap2-tunables.md)) and are in turns; the
Mark of Kings packs four torches and health; every way into a dungeon but a
fountain's packs full magic (user, 2026-12-25); all who lack a rod's Mark touch it at
the first visit, an exploration's too (user, 2026-12-26); and a raid opens the chests
it comes to itself (2026-12-28).

Text marked **(game)** was read in the game's code (`screens/dungeon_screen.py`,
`world/dungeon.py`, `world/map.py`, `world/chests.py`, `combat/magic.py`,
`entities/party.py`) or measured on its maps on 2026-12-19. Text marked **(user)** is a
user rule. The rest is the writer's call.

Levels are named as the screen shows them: level 1 is the top. The code counts from 0
(`Sight.level`, `Spot.z`).

## 1. Intent

In a dungeon the party can do anything a later goal needs **(user)**: light a torch,
climb and go down, peer at a gem, walk the levels and get round what is known to be in
the way, fight, open chests, drink at the good fountains and never at the bad ones,
touch rods, and leave when the dark, a death or another emergency says so.

The planner decides all of it. The hands look, press, and fail with a true reason.

Stage 4 plays in walkthrough: every level is known from the game's maps. The eyes still
see only what a player sees, and what they see is written down, so stage 7 can play
with an empty map and the same hands.

**A failure even if it works:** a job that decides to heal, turn back, skip or spend; a
third count; a value written twice; AP1's structure, counters or thresholds.

## 2. How a dungeon works (game)

Everything below is the game's, and the design rests on it.

- **Going in.** E on the dungeon's square of Sosaria. The party arrives on level 1 at
  (1, 1), facing east, in the dark. That square is an up ladder in all seven dungeons
  (an up-and-down one in the Mines). The game saves at the door; a loaded game is on
  Sosaria.
- **A level** is 16 by 16 and goes round at its edges. Eight levels.
- **A visit is new every time.** The map is loaded again at each entry: chests, traps,
  gremlins, writings and the Time Lord are all back.
- **Keys.** Up: one step the way the party faces. Down: one step backward, facing kept.
  Left, Right: turn. K: climb. D: descend. I: light a torch. P: peer at a gem. G: get
  the chest underfoot. C: cast. Space, or any key with no meaning: "Pass". A, B, E, F,
  L, Q, S, T, U, X: "NOT A DNG CMD!". Each one is a command.
- **Every command takes a turn,** a refused one too: a bump into a wall, a turn in a
  doorway, a K with no ladder. A turn burns one unit of light, and on every 4th turn
  ages the party (food, poison, healing, magic), as a town does. The game's move
  counter stands still below ground.
- **Only a wall stops a step** ("INVALID MOVE!"). Doors and secret doors are walked
  through. On a door or secret door the party cannot turn ("NOT HERE!").
- **Ladders.** K on an up ladder goes up a level, same square; on level 1 it leaves for
  Sosaria ("EXIT TO SOSARIA!"). D on a down ladder goes down. With no such ladder
  underfoot: "INVALID CMD!". Measured: every down ladder of every dungeon lands on an
  up ladder.
- **Light.** One number, `torchtime`. I asks whose torch; that member loses one and the
  light is `TORCH_TURNS` (255), never shortened. No check that the member lives: a dead
  member's torch lights. With no light the view is black; nothing else changes: every
  command works in the dark.
- **Fights come by chance.** There are no monsters to see or to walk round. After a
  command that leaves the party on empty floor, a fight starts with chance
  (1 + level) in 256, against one of the first (1 + level) kinds of orc, skeleton,
  giant, daemon, pincher, dragon, balron. A chest is put under the party before the
  fight, whatever its end. On any square that is not empty floor (a ladder, a door, a
  chest, a fountain, a rod) no fight ever starts.
- **What looks like floor.** A trap: sprung by stepping on it, then gone for the visit;
  the first member's dodge (`world/chests.disarm_factor`, dead or not) saves everyone,
  else every living member takes the bomb for that level (`world/chests.c64_bomb`).
  Gremlins: gone once met; one member at random loses 100 food, or starts starving;
  nothing happens if that member is dead. A strange wind: stays; it puts the light out
  after every command made while standing on it. Misty writing: read once, then gone.
  None of the first three starts a fight on its turn.
- **Fixtures ask after every command** made while standing on them. A fountain: "WHO
  WILL DRINK?" (`fountain:member`); 1-4 drinks, and it asks again; any other key
  leaves; the answers take no turn. Healing: full health. Cure: poison gone. Poison:
  poisoned. Acid: 25 off, death under 26. The dead "CAN'T!". A rod: "WHO WILL TOUCH?"
  (`rod:member`), once for each command; the living member named gets the Mark and
  loses 50; it can kill. The Time Lord speaks once and is gone.
- **Chests.** G asks who (`get:member`) and opens the chest underfoot; "NOT HERE!"
  without one. Traps as on Sosaria, but the bomb is the level's. APPAR UNEM opens the
  one underfoot without a trap. Both take a turn.
- **The gem.** P asks whose (`peer:member`); the member loses one, and the level's plan
  is shown until any key: walls, doors, secret doors (told from walls), ladders, the
  party's square, and one "something here" for all else.
- **Spells that move the party** (up, down, at random, out) drop it on a random empty
  square, or outside. Stage 4 casts none of them.
- **Death.** A dead member cannot drink, touch or get. Everyone dead ends the game.

Measured on the maps, for the Mark of Kings: Perinian (map 14, door at (56, 6), the
nearest to the start) has two rods of Kings on level 1, at (15, 11) and (11, 15), each
24 squares from the ladder, with no trap, wind, gremlins or secret door on the way. A
cure fountain is at (15, 15) on level 1, a healing one at (1, 1) on level 2, 35 squares
in. Level 1 also has two poison fountains, which look the same.

## 3. The parts, and what is new

Nothing of the surface hands changes shape. Look, then press; one order; one job; the
parts.

| Part | Today | Added |
|---|---|---|
| Eyes | `place`, `map_id`, x, y, `level`, `facing` in a dungeon | The light, the tile underfoot, the squares in view, what the log said, a clock (section 4) |
| The map in the head | Sosaria, towns | The levels: by dungeon and level, the tile on each square, or not known (section 5) |
| Go | One walk on a flat map | The same walk over squares, levels and facings (section 6) |
| Command, keyboard | As they are | Nothing. The keys above are all on the keyboard already |
| Jobs | Town and field jobs | `ignite`, `peer`, `touch`, `drink`, `raid`, `explore_dungeon`, `leave`; the chest jobs and the way in and out learn dungeons (section 7) |
| The fight | Auto-combat, one door | Nothing |

Size: the hands are about 2,070 lines of their 3,000. The dungeon parts must fit in
what is left, in files under 400 lines. See the risks.

## 4. The dungeon eyes

One picture before every key, as everywhere. In a dungeon it holds:

| What | From | Fact or guess |
|---|---|---|
| Level, facing | The status line ("LVL: 3 DIR: EAST") | Fact |
| x, y | Counted by the player: every step is answered ("Advance", "INVALID MOVE!"), and the start is known. Read from the game, as a player who counts never loses it | Fact, **except** after a spell that drops the party at random: then not known until a gem is peered at. Stage 4 casts none; the eyes say so when it happens later |
| Lit | The view is black, or not | Fact. How long the light will last is not seen, and not guessed |
| The tile underfoot | The view draws a ladder (up, down, both) or a chest at the party's feet; a fountain or rod shows by its question | Fact when lit, or when asked. In the dark the eyes do not know it: it is the map's, through the levels in the head (section 5), and a head that knows nothing of the square does not know what it stands on |
| Squares in view | Lit only: straight ahead up to `DungeonCamera.MAX_DEPTH` squares, and the square on each side of each, ending at the first wall, door or secret door (the user's rule for discovery, 2026-12-12) | Fact for what is drawn: wall, door, floor, ladders, chest, "a fountain", "a rod", the Time Lord |
| Looks | A secret door is drawn as a wall. A trap, a wind, gremlins and writing are drawn as floor. All fountains look alike, and all rods | What a square **is** behind its look is a guess until the map or the game says |
| What the log said | The new lines since the last key: "ARGH!! A TRAP!!", "EVADED!!", "GREMLINS!", "STRANGE WIND!", "MISTY WRITING:" and its text, the Time Lord's words, "HOW WONDERFUL!", "AH! THAT'S NICE!", "YUCK! HORRIBLE!", "ARGH! BLAH! YUK!", "IT LEFT A MARK!", "INVALID MOVE!", "INVALID CMD!", "NOT HERE!", "NONE LEFT!" | Fact. This is how a player learns what looked like floor, and which fountain it was |
| The question | Its tag, as today: `fountain:member`, `rod:member`, `ignite:member`, `peer:member`, `get:member`, the cast ones | Fact |
| The gem's plan | While it is up (`waiting` is "view"): the level's layout | Fact |
| The clock | Turns taken in this dungeon | Fact for a player who counts keys. See below |
| Figures | None, ever: no monster walks a dungeon in this game | Fact |
| The party | As today, and each member's Marks, as Ztats shows them | Fact |

**The clock** (gone since 2026-12-21: the game counts its dungeon turns, and `Sight.turn` is the one clock). `Sight.turn` is the game's move counter, which does not move below
ground. Go's headway needs a clock. Proposed: a reading aid in the game, a number
`DungeonState` adds one to at each turn it takes; no rule reads it (the hands' design,
section 6, allows such aids). It is the clock of the one headway, not a count of tries.

**One function for what is in view,** in `world/dungeon.py`, used by the eyes (and
open to the drawing), as the surface has `field_of_view.in_sight`.

**What is written down (for stage 7).** By the note-taking part, into the map in the
head, never by a job:
- each square seen, as it looked;
- what a square turned out to be: a trap sprung, gremlins met, a wind stood on, a
  fountain's kind by the line it gave, a rod's Mark by the Mark a member got, a
  writing's text, the Time Lord's words;
- a level whose plan a gem showed, with its secret doors.

In walkthrough the map already holds all of it; the notes are written all the same and
tested against the map in the dungeon day.

## 5. The levels in the head

By dungeon and level, the tile on each square or "not known". Its own small part
beside `hands/chart.py`; the builder names the file.

- **Walkthrough:** filled from the game's maps at the start.
- **Discovery (stage 7):** empty; filled by the notes above. A square not known is a
  wall to the route, as on Sosaria.
- **On going in,** what a visit changes is put back (chests, traps, gremlins,
  writings), as a town's doors are locked again on entering: the game's own rule.
- **During a visit** it follows what is seen: a chest taken is floor, a fight's chest
  is a chest, a sprung trap is floor.
- It answers what the route asks: may a step go there, is it a door, a ladder up or
  down, what does a step there cost. And where the way out is: the up ladders of
  level 1, read from the map, no square written in the hands.

## 6. The walk

Go as it is: one route kept while it is open, found over the map in the head with
costs, redone only when the party is pushed off it or it turns out shut. What changes
is what a place and a step are.

- **A place** is square, level and facing. **A step** is one key and one turn: forward
  (Up), backward (Down), a turn left or right, K on a ladder up, D on a ladder down.
  Turning costs a turn, so the route counts it.
- **Walls** are the only thing shut. A level goes round at its edges.
- **Doors and secret doors** are walked through. No turn is ever planned on one: the
  route steps on through, or backs out with Down.
- **Ladders** join the same square of two levels. A goal is a square and a level.
- **The way out** is K on an up ladder of level 1. It takes the party to Sosaria: for
  Go that is a goal that takes the party elsewhere, as a town's edge is.
- **Fixed hazards cost; none is a wall** (as cannon fire: a cost, never a wall, user
  2026-12-18):

| Square | Costs a route | Home of the number |
|---|---|---|
| Trap | What the party may expect to lose, in hit points as steps at the one rate `fire.SHOT_COST` uses (`entities/risk.STEPS_A_HIT_POINT`): the bomb's mean on that level from each living member, times the chance the first member fails to dodge (`risk.undodged`) | `world/chests.bomb_hits`, `disarm_factor`, `ROLLS`; the cost is computed in one place, `hands/levels.Levels.step_cost` |
| Gremlins | The food they take, as the dungeon turns it would have fed the party (a route's cost below ground is in dungeon turns, and the party eats there every 4th): 1,000 for four living | `world/dungeon.GREMLINS_TAKE`, `entities/party.FOOD_TENTHS_PER_RATION`, `AGE_EVERY_OFF_SOSARIA` |
| Strange wind | 8 turns, once for each stretch of wind entered (user, 2026-12-01: a detour of up to that many turns to stay clear of one) | `hands/below.WIND` |
| Poison or acid fountain | Nothing: walking over one is harmless. Its question is closed with Escape, as the hands already close any question no command asked for | - |
| Writing, the Time Lord | Nothing. They are read on the way, and noted | - |

- **Monsters met.** There is nothing to route round. A fight may start after any step.
  The hands' rule is the surface one: the command in flight ends "interrupted", the
  fight is fought through its one door, the order's memory notes `fought`, and the walk
  goes on from where the party stands. A chest lies under it now: that is the
  planner's (section 8).
- **The dark.** The walk does not stop for it and does not light a torch. In
  walkthrough the party knows the way, as a player with the map on the table does.
  Light is the planner's, through the dark's emergency (section 8).
- **A wrong map** (stage 7, or a bug): "INVALID MOVE!" marks the square ahead a wall
  (behind, for a step backward); "INVALID CMD!" marks the square as no such ladder; the
  route is found again. The note-taking part writes both, from the line and the key
  that met it; a writing's words are never taken for either line.

### The two counts

1. **Headway,** Go's, unchanged: the fewest steps left along the route so far; no new
   fewest within `hands/go.NO_HEADWAY` turns and it fails "no headway". Steps are keys
   here, turns in place among them. The turns are the game's own count. A fight takes no
   dungeon turn, so it costs no headway. Nothing in a dungeon stands in the way, so the
   walk never waits.
2. **The order's tries,** unchanged: `hands/order.TRIES` at a command the game may
   refuse without the hands seeing why. Used for: going in (E), lighting, peering,
   drinking and touching for a member, the one try at a chest.

**No third count is needed.** The raid and the exploration remember which squares they have
stood on: a set of squares in the order's memory, which the hands' design allows
("which squares it has searched"). It is not a count, and nothing gives up on it. If
the builder finds a place where only a third count would do: **NEEDS USER**.

### Passes, each with its named end

- Space on a fountain or rod square, **to be asked its question**: the game asks only
  after a command (section 7).
- The rest that waits for magic for the chest spell, on the chest's square, where no
  fight starts (the existing rest; see the open questions for where it may be done).

No other pass below ground. A party in the dark with no torch leaves; it never passes
**(the plan's review focus)**.

## 7. The jobs

Each is a short list read from the end, as on the surface. Keys and questions are the
game's. "Failed" words are added to the answers' list in `hands/answers.py`.

**Going in and out (shared by every job, as `order.enter` is today).**
The order's spot is in a dungeon and the party is on Sosaria: walk to that dungeon's
door, then E (trial "enter", "shut" if refused). The party is in a dungeon and the
order's spot is somewhere else (another dungeon, a town, Sosaria): walk to the way out
and K. So leaving for an errand elsewhere needs no order of its own, as leaving a town
needs none.

| Job | Read from the end | Keys | Done | Fails with |
|---|---|---|---|---|
| `ignite` | Lit? Done. On a strange wind? Fail. Nobody holds a torch? Fail. Else light one: the member who holds the most, dead or alive | I, then the member at `ignite:member` | The view is lit | "strange wind": a light would not last the turn here. "no torch". "refused" after the tries |
| `peer` | The level's plan known? Done. Nobody holds a gem? Fail. Else peer; the plan is noted while it is up; Return closes it | P, the member at `peer:member`, Return | The plan of the level the party is on is known | "no gem". "refused" |
| `touch` | Every living member has the order's Mark? Done. On the rod's square: the first living member without it who has more HP than the rod takes. In the dungeon: walk to the rod. Else go in | Space, then the member at `rod:member`; one member a command | All the living have the Mark | "too hurt": only members the rod would kill are left. "not there": the square has no rod. "refused". The walk's reasons |
| `drink` | Nobody living lacks what the order is for (health up to its amount, or no poison)? Done. On the order's fountain: every living member who lacks it drinks, in one command. In the dungeon: walk there. Else go in | Space, then a member at each `fountain:member`; Escape ends it | As the first line | "not there": no fountain on the square. "refused": they drank and still lack it. The walk's reasons |
| `raid` | On Sosaria, having been in? Done. In the dungeon: walk to the nearest chest square on the order's levels not stood on in this visit; none left, walk out. Else go in | The walk's | Out again, after a visit | "no way": not even the way out is known. The walk's reasons |
| `explore_dungeon` | As the raid, but its goals are the squares of the order's levels from which something not yet seen can be seen, and each chest, fountain and rod square not stood on | The walk's | Out again, with nothing left to look at that the party knows a way to | As the raid |
| `leave` | On Sosaria? Done. Else walk to the way out and K. It works in the dark | The walk's, K | The party is on Sosaria | "no way". "no headway" |
| `open_cast`, `open_hand` (existing) | Below ground the chest in reach is the one underfoot. The rest is as on Sosaria: one try, by the caster with the most magic, or by the member with the best `disarm` | C and the cast questions; G and `get:member` | As today | As today |
| `cast`, `ready`, `share_food` (existing) | Work where the party stands; the same keys and questions below ground | As today | As today | As today |
| `rest` (existing) | Out of the dungeon first (in a town it stays, user, 2026-12-25): the game ages the party at every 4th turn below ground too. See the open questions | As today | As today | As today |

Notes on them:

- **Climbing, going down** are steps of the walk, not jobs: K and D where the route
  says, with their refusals handled as a wrong map (section 6).
- **The fight** is not a job. Nothing can be attacked; a fight comes or does not. The
  hands fight it through the one door.
- **Never at a bad fountain.** The hands answer a fountain's question only under a
  `drink` order, standing on the order's own spot. The planner takes that spot from
  the notebook's `fountain:heal` or `fountain:cure`. Every other fountain's question
  is closed. The hands need no table of fountain kinds.
- **The rod hurts.** 50 is a bare number in `DungeonState.touch_mark` today: it gets
  a name in `world/dungeon.py`, and the tree's pack and the job's check both read it.
  The job's check is the hands checking before acting; whether to heal first is the
  planner's, through the pack.
- **Whose torch, whose gem, who opens:** by a number the eyes have (torches held, gems
  held, `disarm`), never by class **(user, 2026-12-19)**.
- **What the raid and the exploration remember:** the squares stood on, in the order's
  memory, so an order taken up again after an emergency goes on where it was. A chest
  the planner chose to leave is passed by: its square has been stood on.

New words for `Failed`: "strange wind", "no torch", "no gem", "too hurt". The others
are in the list already.

As built (stage 4b, Task 5, `hands/dungeon_jobs.py`):

- **A raid's and an exploration's memory** is the squares stood on in this visit and
  the one goal walked to: the nearest the party knows a way to, kept until stood on.
  With none left the goal is the way out, and the order is done once outside. Found
  outside before that, the visit was cut short: the memory is dropped and the next
  visit begins at the door.
- **A new goal is a new walk:** when the route Go holds ends on no goal of the walk,
  its headway starts again. Whoever sends a walk holds its goal steady until the
  party stands on it.
- **What an exploration does to see:** the lit view shows ahead and to both sides. On
  a square with a neighbour not known (it is behind the party) it turns once; in a
  doorway, where no turn is made, it steps back onto it. It also walks to the foot of
  each ladder down within its depth. In the dark it sees nothing and turns nowhere:
  light is the planner's.
- **"not there"** is said from the map in the head: the order's square is known and
  holds no rod, or no fountain. A square not known is walked to and asked.
- **`touch` fails "too hurt" before any walk** when only members the rod would kill
  lack the Mark. **The chest jobs fail "dark"** below ground with no light: the chest
  underfoot cannot be seen.
- **A drink that changes nobody** counts as a try; after the two tries it is "refused".

## 8. The planner's ways, and the orders

`player/orders.py` builds the order from the errand and the way, as today. The spot
the planner chose goes with it: a rod or a fountain by its square and level, a raid or
an exploration by the dungeon's door on Sosaria.

| Way | Order | What ends it |
|---|---|---|
| `touch_kings` (and later `touch_fire`, `touch_force`, `touch_snake`) | `touch`, the need's Mark, the rod's spot | All the living marked. The party stays at the rod: the next errand walks it out |
| `fountain`, `cure_fountain` | `drink`, need `hp` or `cured`, the fountain's spot | Nobody lacks it |
| `raid`, `raid_short` | `raid`, the dungeon's door, the way's depth | Out again |
| `explore_dungeon`, `explore_depths` | `explore_dungeon`, the door, the way's depth. Walkthrough has no such spots, so it is never chosen there | Out again |
| `leave` | `leave` | On Sosaria |
| `light_torch` (new) | `ignite` | Lit |
| `cast_open`, `open_by_hand` | As today; below ground the chest underfoot | As today |

**One raid is one visit:** in, the chests down to the way's depth, out. That is what
the cost table's `raid` and `raid_short` were measured as. On the way: a fight leaves a
chest underfoot, the `chest` signal goes up, the planner's chest ways open it or leave
it, and the raid is taken up again with its memory. The same holds for someone dying,
poisoned, starving, dead, or the dark: the emergency is served (a spell on the spot, a
fountain near, or an errand elsewhere, which walks out), and the raid is taken up
again if the party is still inside, or waits at its door and is packed again if not.
All of that is the planner's stack as it is today.

**The Mark of Kings, start to end:** the planner picks the cheapest rod it knows
(Perinian's, by the cost table); the pack is met in town; `touch` walks to the door,
goes in; the dark sets off `light_torch`; `touch` is taken up again, walks 24 squares,
and each member touches in turn; the planner chooses again, and whatever comes next
walks the party out. Lord British then raises past level 5.

### Signals (set in `player/view.py`, from the picture)

- `dark`: in a dungeon, with no light, on a square where a light would last. On a
  strange wind it is off: the dark there is the wind's, and ends a step on. This is a
  statement about the world; it is listed here so the user sees it.
- `chest`: below ground, a chest under the party.
- Nothing new for a death, hunger or poison: the view has them.

### Tree changes (data only, in the quest tree)

1. The dark is two emergencies: `unlit`, way `light_torch`, which comes before hunger,
   poison and wounds, as a party that left for those walked out in the dark with torches
   in hand; and `no_light`, way `leave`, for a party with none (2026-12-22; it was one).
2. A new way `light_torch`: does `ignite`, needs a torch in the party (a need with no
   ways of its own, as `can_heal` is), a small cost of its own in the cost table.
3. A line `top_levels` (3): how deep "the top of a dungeon" goes. Today it is
   `quest/sim.TOP` and a sentence in `quest/book.py`; the line becomes its one home.
4. A depth on each of `raid`, `raid_short`, `explore_dungeon`, `explore_depths`:
   `top_levels`, or every level (`DungeonMap.levels`). It goes into the order. This
   needs a field on the way and on the order to carry it (`quest/tree.py`,
   `hands/order.py`, `player/orders.py`), not a rule.
5. The touch ways' pack: each living member has more HP than the rod takes (a bar
   named from the game, as `cure` and `bribe` are).
6. The trap's toll (`entities/risk.trap`, the risk rule that took `bomb_proof`'s place
   in stage 4's Task 2) reads the bomb of the level the party is on
   (`world/chests.c64_bomb`), not Sosaria's alone. `player/view.py` passes the level;
   the tree does not change.
7. `player/orders.CLOSED` loses `raid`, `explore_dungeon`, `touch`, `drink`, `leave`.

Asked of the user below, not assumed: `raid`'s gate, and where a rest may be taken.

### Values and their homes

| Value | Home | Change |
|---|---|---|
| A dungeon's size and levels | `world/map.DungeonMap` | None |
| How long a torch lasts | `constants.TORCH_TURNS` | None |
| How far the view shows | `world/dungeon.DungeonCamera.MAX_DEPTH`; the function for what is in view beside it | The function is new |
| What a rod takes (50) | `world/dungeon.py` | Gets a name; the number is not new |
| What gremlins take (100) | `world/dungeon.py` | Gets a name |
| The bomb, by level | `world/chests.c64_bomb` | The most and the mean for a level are computed from it, in one place; `world/shots.SURFACE_MOST` is level 1's |
| The chance of a fight, by level | `world/dungeon.DungeonState._encounter_roll` | Named only if the cost table comes to read it; the hands do not |
| The order of the Marks | `quest/from_game.MARK_SLOTS` today | The eyes need it and may not import `quest`: its home moves to the game's side (with the character), and both read it there |
| A wind's cost on a route (8) | The hands' dungeon route | New home; AP1's copy stays until AP1 goes |
| Headway, tries | `hands/go.NO_HEADWAY`, `hands/order.TRIES` | None: the dungeon walk reads the same two |
| The top levels (3) | The tree's line `top_levels` | Moves from `quest/sim.TOP` |
| The way in, the way out | The Sosaria map's portals; the up ladders of level 1 on the map | Nothing written in the hands |
| The good fountains, the rods | The notebook (`quest/fill.py`, from the maps) | None |

Every new home is added to `docs/analysis/ap2-every-value-has-one-place.md` by the
builder.

As built (stage 4b, Task 6):

- **The touch pack** (tree change 5) is the fit line (`["hp", "fit", "living"]`), not a
  bar of the rod's 50: the `hp` need is a percent, so a bar in hit points would be a
  second healing need for the rest, the spells and the healer to learn. The fit line is
  what `raid_short` packs for the same walk's fights, and it leaves any member more
  than the rod takes (`max_hp_at(1)` × fit / 100 is over `ROD_HURT`; a test holds the
  two together). Its torches are `top_torches`.
- **`raid`'s gate** is `depths_level` for every living member (open question 2's pick);
  `raid_short` keeps level 5.
- **A visit keeps to its depth** (the controller, 2026-12-20). The cheapest way to 24 of
  the 29 chests on Perinian's top three levels is through level 8 (Doom: 10 of 15, Time:
  31 of 44, through level 4). A raid or an exploration takes no ladder below its
  order's depth: the depth goes from the order to the walk (`Walk.depth`) and to the
  route (`hands/below.py`). A chest with no way within the depth is passed by.
  Perinian's short raid is five chests.
- **A trip's risk is part of its cost** (the controller's call on Task 6).
  `player/trips.py` prices a trip below ground for the planner: the traps (by level)
  and the gremlins on the hands' own cheapest way to each goal, by the risk rule
  (`entities/risk.crossing`, death-aware as a chest's trap is). The view carries it as
  something to ask (`View.trips(way, spot)`, in gold); the planner adds it to a way's
  cost as the steps that gold takes to earn, and chooses a way's spot by travel and
  risk together. The hands' step costs are as they were. Each trap is weighed at the
  hit points the party has now; what an earlier trap took is not taken off first.
- **No way, no trip.** A trip none of whose goals has a way (a raid whose depth holds
  no chest the party can walk to, a rod walled in) costs no end of gold, and the
  planner leaves that spot out. It is read from the levels in the head. A dungeon
  never seen costs nothing: nothing is known against it. But it is no raid: a raid
  goes to chests the party has seen, and there it has seen none (user, 2026-12-27: in
  the tournament 3,350 of 5,850 games made such visits, 11,211 in all, each over after
  one turn). Exploring it is open, and shows them.
- **Rest below ground.** `rest` walks out first, as out of a town; the wait for the
  chest spell's magic is a way of its own, `rest_by_chest` (does `rest_here`), taken
  where the party stands.
  "In a town or a castle" is the measure `in_town`: off Sosaria used to be enough,
  which a dungeon is too.
- **Closed for later.** `touch_fire`, `touch_force` and `touch_snake` stay closed by
  way (`player/orders.LATER`; opened and gone since stage 5), as `touch` itself is open for the rod of Kings.
- **A fountain is for a party that holds a torch** (the controller, 2026-12-20). The
  two fountain ways ask for the way-less need `torch` and pack nothing; they used to
  pack one torch, which sent a starving party and a poisoned one to a far guild for it
  (seeds 0 and 13, both lost on the way). The general cause is open, not fixed: an
  emergency's way is chosen by its steps, without the harm each step does while the
  emergency lasts (poison a hit point a turn, hunger), so a long plan for a poisoned or
  starving party can be the cheapest on paper and deadly.
- **The paper game** (`quest/sim.py`) no longer lights torches by itself: it carries
  out `light_torch` when the planner chooses it, as the real game does.

As built (stage 4b, Task 7, after Task 6's review):

- **A visit with nothing left to walk to** is priced as the walk out from where the
  party stands, as `leave` would walk it (the traps and gremlins on that way), not as
  nothing: `player/trips.py`.
- **The costs of the trips below ground are AP2's own** (`scripts/costs_below.py`,
  in the table the planner reads, each row saying where it was measured): the Mark of
  Kings' visit 69 steps (it was the old autoplay's 830), a short raid 174 steps and
  280 gold (467 and 1,072), lighting a torch 2, a fountain 60 beyond the walk the
  planner counts (a guess of 12), leaving 27 (a guess of 4). The deep raid and the
  exploration keep the old autoplay's figures: no party of AP2's has made either, and
  they are to be measured when one does.
- **The way below ground is part of the planner's walk** (stage 5, 2026-12-21): the
  turns of the hands' own route (`player/trips.py`, `View.below`), in the place of 20
  steps a level, which is left for where no way is known. So a rod's row and a
  fountain's in the table are what is done beyond the way in: 11 steps for a rod, 36
  for a fountain. A raid's row stays the whole visit's (proposed, 2026-12-25: a raid
  is counted by the chests known in its dungeon, `View.haul`). `fountain_near` went from 60 to
  84 with it, as the healing fountain of Perinian is 24 steps longer by the true way.
- **A trip from outside begins as the game begins it,** facing east
  (`world/dungeon.ENTRY_FACING`).

## 9. The dungeon day

As stage 2's town day: `scripts/watch_hands.py` gets a dungeon day. Each trial starts a
party at a set place with one order, and ends done or failed with a true reason. Every
start is one the game can produce: the party walked there. No trial starts from a save
inside a dungeon; there is no such save. `PY_EXODUS_SAVE_DIR` is a temp folder.
"Perinian" is map 14, door at (56, 6).

| # | Start | Order | Expected end |
|---|---|---|---|
| 1 | Perinian, the entry ladder, dark; member 3 holds the only torch | `ignite` | Done. Lit; member 3 has one torch less |
| 2 | The same, nobody holds a torch | `ignite` | Failed "no torch". I is never pressed |
| 3 | On a strange wind (the Dungeon of Fire, level 1), dark, torches held | `ignite` | Failed "strange wind". No torch spent |
| 4 | Sosaria, beside Perinian's door; all alive, full health | `touch`, the Mark of Kings, the rod at (15, 11) level 1 | Done. All four marked, each 50 HP down; the party on the rod's square |
| 5 | As 4, one member at 50 HP or less | `touch` | Failed "too hurt". The others are marked; that member is not touched and lives |
| 6 | As 4, one member dead | `touch` | Done. The living are marked; the dead one is not |
| 7 | Perinian, the rod's square, lit | `leave` | Done. On Sosaria at (56, 6) |
| 8 | Perinian, level 2, at the healing fountain; dark, no torch in the party | `leave` | Done, on Sosaria. Never a pass, never an I **(the plan's review focus)** |
| 9 | Perinian, level 1, standing on a door, facing the way the route does not go | `leave` | Done. "NOT HERE!" is never seen: no turn in a doorway |
| 10 | Perinian, the entry; two members hurt | `drink`, `hp`, the healing fountain at (1, 1) level 2 | Done. All the living at full health, by one pass and two answers |
| 11 | Perinian, the entry; one member poisoned | `drink`, `cured`, the cure fountain at (15, 15) level 1 | Done. Nobody poisoned |
| 12 | Perinian, level 1, a start from which the cheapest way out crosses a poison fountain | `leave` | Done. Its question was closed; nobody drank; nobody poisoned |
| 13 | Sosaria, beside Perinian's door; four torches | `raid`, depth 1 | Done, on Sosaria. The four chest squares of level 1 stood on; fights fought as they came |
| 14 | Perinian, standing on a chest of level 1, lit (in the dark the chest jobs fail "dark") | `open_hand` | Done. The chest is gone; one G |
| 15 | The same, lit, a caster with the magic | `open_cast` | Done. One cast (it may fail: one try) |
| 16 | A walk of trial 4 with a fight started between two of its keys | `touch` | Done as in 4. A chest lies where the fight was; the order's memory says `fought` |
| 17 | Sosaria, beside the door of the Dungeon of the Snake: every way to its rod of Kings (level 8) crosses the trap at (15, 14) on level 5 | a walk to the goal (`touch`) | Done. The walk goes through; it never fails for the trap |
| 18 | The Snake, level 1, at (14, 11): the shortest way out crosses gremlins, a way 11 keys longer goes round. Then Dardin's Pit from its door: two chests of level 1 have no way but over gremlins | `leave`; then `raid`, depth 1 | Round them the first time, through them the second |
| 19 | A walk through a stretch of strange wind, torches held | `leave` | Done. The light is out on the far side; the walk did not light one |
| 20 | Perinian, level 1, the map of that level empty; member 2 holds a gem | `peer` | Done. The level's plan is known, secret doors as doors; one gem less |
| 21 | The same, nobody holds a gem | `peer` | Failed "no gem" |
| 22 | Sosaria, beside Perinian's door; the dungeon's map empty; torches held, one lit whenever it is dark, as the planner will have it | `explore_dungeon`, depth 1 | Done, on Sosaria. Every square of level 1 reached without a secret door has been seen; what was noted agrees with the game's map, look for look |
| 23 | Perinian, level 1; the order's spot is the grocer of a town | `buy` | The party walks out first, then goes on as on the surface |
| 24 | Every trial above, with fights thrown in at random between keys | - | Each still ends done or failed with a true reason |

As built (stage 4b, Task 7: `scripts/watch_dungeon.py`, the trials in
`scripts/dungeon_trials.py`):

- **The party** is a standard one at level 5, set down on Sosaria beside the dungeon's
  door. It is walked to where a row begins by the hands' own keys (a job of the
  script's that only walks, known to the hands for that walk alone), with the game's
  switch for fights off. The dungeon's dice are the seed's.
- **Fights:** off in every trial but 13 (as the dice fall), 16 (one thrown in six
  turns into the visit) and 24 (one thrown in at one key in twenty, by a roll the
  game's own fight roll reads). In 24 each trial's end is judged against its row, as
  without fights. In its place only what a fight may rightly bring, listed by trial
  (`dungeon_trials.WITH_FIGHTS`, `TOO_HURT`): trial 5 may end done (the fights'
  turns heal the hurt member past the rod's line); a touch (4, 6, 16, 17) may fail
  "too hurt" if a fight has left one of the living at the rod's hurt or less; any
  trial may end "over" if nobody is left alive, and never otherwise. What else a row
  claims (hit points, keys) a fight may change, and 24 does not judge it.
- **Rows changed since they were written.** 14, 15: the party is lit, since the chest
  jobs fail "dark". 22: the rename, and a torch lit in the dark as the planner will
  have it (an exploration sees nothing in the dark). 4, 16: the rod's 50 less a hit
  point, which the turns of touching give back.
- **Rows that could not be played as written.** A trap and gremlins are gone once
  stepped on, dodged or not: a party that walked in over them cannot walk out over
  them. 17: Perinian's level 8 has no rod or fountain behind a trap (every one has
  a way clear of them; its traps guard chests only), so the row is played at the
  Snake's rod of Kings, by `touch`. 18: the second half is a raid to chests
  behind gremlins, not a `leave`; they have no way round. The row's other case, a way
  round that costs more than the gremlins do, is not tried: the maps offer none. From
  no square of any dungeon does a full party's cheapest way out cross gremlins where a
  way round them exists.
- **13** is the hands alone: they walk the raid in the dark and leave the chests,
  which are the planner's.

Also, as tests of the eyes alone: the picture at a set square and facing, lit and dark,
against the list in section 4; and a test of the maps that every down ladder lands on
an up ladder.

## 10. Facts from AP1

Read in `autoplay/dungeon_raid.py`, `dungeon_knowledge.py` and `nav.py`, for facts
only. Each is restated as the game's fact, the hands' fact, or a need, way, gate, cost
or emergency. Nothing of its code, counters or thresholds is taken.

| # | What AP1 learned (and how, where it says) | Here |
|---|---|---|
| 1 | Only walls block; doors and secret doors are walked through; no turning in a doorway, so step on or back out | Hands fact: the walk (section 6) |
| 2 | A route's places include the facing; a turn costs a move | Hands fact: the walk |
| 3 | A strange wind puts the light out, and the next step lights another torch; a detour of up to 8 turns to stay clear, charged once a stretch, never a wall (user, 2026-12-01) | Cost on the route. Lighting is the planner's `light_torch` |
| 4 | Gremlins: cross as few as possible, then the shortest way | Cost on the route, from the food they take |
| 5 | Traps, winds, gremlins, poison and acid fountains were walls to a raid | Not taken as walls: costs (user, 2026-12-18: a cost, never a wall). Bad fountains cost nothing; they are never drunk from |
| 6 | Before every move in the dark, a torch was lit | Emergency `unlit`, way `light_torch` |
| 7 | Leave when anyone is dead, when food is low, or when there is no light and nothing to make it | Emergencies `death`, `starving`, `no_light`; their ways lead out. The food line is the tree's `starving` |
| 8 | Hurt: drink at a healing fountain within the raid's levels; badly hurt: cast, else leave; go on only when healed up | Need `hp` with ways `fountain` (near), `cast_heal`, the rests; emergency `dying` with its `off` and `fill` lines. AP1's own percentages are not taken |
| 9 | Poisoned: cure by spell on the spot, else a cure fountain within the levels, else leave | Emergency `poisoned`; ways `cast_cure`, `cure_fountain`, `pay_cure` |
| 10 | A chest underfoot is opened at once; a caster short of magic for the chest spell passes on the chest until it has it | The `chest` signal and the chest ways. Hands fact: no fight starts on a chest's square, so the wait is safe there |
| 11 | Raids by strength: levels 1-3 before character level 9, deeper after, the Mines' shaft late; more torches and food for the deeper ones | Ways `raid_short` and `raid` with gates and packs. Depth is a line on the way. The level at which the deep raid opens: **open question 2** |
| 12 | Which dungeon: Dardin's Pit for its many chests and its healing fountain, the Mines for fights by the step | **Tangle: needs user.** The planner's costs treat every dungeon alike. What a dungeon holds is a fact of its map and could become a yield by place; not built here |
| 13 | Raids only with everyone alive, nobody poisoned, health up, nobody due a level | Packs and the order of needs in the tree. Already so |
| 14 | Raids only after the Exotics | Not taken: stage 4 raids after the Mark of Kings (the stage's design) |
| 15 | One torch and a light caster were enough to go in | A later way: cast light (LORUM, LUMINAE, SOMINAE, DAG LORUM). Data, when casters have the magic |
| 16 | Leaving at a gold ceiling walked the party in and out for good when someone still needed levels (6 of 50 seeds, 2026-12-07) | Was two rules disagreeing. Here one planner asks one question: does a need want a raid? No ceiling |
| 17 | A pause of 40 turns before going back in after giving up | Not taken: a patch between two of its parts. Here a way that failed is set aside by the planner's one rule |
| 18 | Deciding inside a dungeon by another test than outside sent the party in and out without a turn passing (seeds 11491, 54068, 2026-12-15) | Design rule: a way's gates are the tree's, the same wherever the party stands |
| 19 | Choosing the nearest dungeon afresh each step made the party step to and fro for about 830 turns between two as near (2026-12-14) | Already so: an errand that has set out is finished |
| 20 | Waited at a ladder for magic before going deeper | Pack `full_mp` on every way into a dungeon (user, 2026-12-25). AP1's rule itself is in a closed file; only this much is taken |
| 21 | Sight below ground: six squares ahead and one to each side, stopped by a wall or door; a secret door looks like a wall; unlit, only the own square (user, 2026-12-12) | The dungeon eyes |
| 22 | Fountains and rods are known by use; a trap by springing it, a wind by standing on it, gremlins by being robbed (user, 2026-12-15) | The eyes' notes, for stage 7 |
| 23 | Traps and gremlins are gone once met and back at the next visit; chests come back each visit | Game fact: the levels in the head are put back on going in |
| 24 | A gem shows a level's layout and secret doors, and "something here" for the rest; it is wanted when no way down is found | `peer`; in stage 7 a need (the level's plan) with the gem as its way |
| 25 | Clearing a dungeon level by level, deeper as the party levels | Stage 7: `explore_dungeon` and `explore_depths` with their gates. AP1's formula is not taken |
| 26 | A poor party went back over cleared levels for the chests; a visit that brought little rested that dungeon 3,000 moves | **Tangle: needs user, at stage 7.** In walkthrough chests always come back. The rest is a tracker; the planner's set-aside may cover it |
| 27 | A raid that found no chest it knew a way to was not tried again until more was seen (seeds 12 and 40, 2026-12-15) | Stage 7. Here `raid` with nothing to fetch ends done with nothing changed, which the player already counts as failed |
| 28 | A rich party stocked 40 torches and 900 food (user, 2026-12-14) | Packs, and the food for the trip of round 1. Not the hands' |
| 29 | "The last visit ended at the door": a dungeon left alone a while | Not understood without the closed controller. **Tangle: needs user** only if it turns up again |

## 11. Risks

1. **An errand taken up again below ground.** The design leans on the planner's stack:
   the dark, a chest, a hurt each interrupt a raid, and the raid goes on. This is used
   far more below ground than on Sosaria (a torch every 255 turns, a chest after every
   fight). If it turns out heavy or wrong, the fix is in the planner, not a patch in
   the hands.
2. **The price of a trap is not yet the planner's.** The walk charges a trap and goes
   through if there is no other way. Whether a trip is worth its traps needs round 2's
   risk cost and the number of traps on the way to a spot, from the map. Stage 4's own
   targets (Perinian's rod, the top levels) have clear ways.
3. **Size.** About 930 lines are left of the hands' 3,000. If the dungeon parts need
   more, that is a question for the user, not a reason to squeeze.
4. **Fights are not chosen.** A raid earns experience only by walking empty floor. The
   cost table's raid figures are AP1's and may not hold; they are measured again once
   real raids run (paper for numbers, real games for rules).
5. **Position after a spell that drops the party at random** is not known to a player.
   Harmless now; it must be faced when such spells become ways.
6. **`explore_dungeon` is the least proven part:** it is never chosen in walkthrough, so
   only the dungeon day runs it.

## 12. Open questions for the user

Ranked. Each has the writer's pick.

1. **Who lights the torch?** Picked: the planner, as a way under the dark's emergency
   (`light_torch`, else `leave`), and the walk never lights one. The other way is the
   walk lighting a torch itself, as Go unlocks a door with a key: fewer interruptions,
   but the hands then spend a torch unasked.
2. **What is a raid, and when does the deep one open?** Picked: one raid is one visit
   (in, the chests down to its depth, out), with chests opened through the planner's
   chest ways. The tree opens the raid to the bottom at level 5 today, where balrons
   come; picked: its gate becomes `depths_level`, as for the other trips to the depths,
   and `raid_short` (the top three levels) is what a level-5 party does.
3. **A trap on the only way: walk through?** Picked: yes, a cost and never a wall, as
   with cannon fire, even where the bomb could kill; the planner's risk cost decides
   whether to go at all. The other choice is a walk that fails "a trap could kill",
   which is the hands turning back.
4. **Resting below ground.** A dungeon ages the party every 4th turn, as a town does,
   and no fight starts on a square that is not empty floor. Picked: waiting for the
   chest spell's magic is done on the chest's square (the user's chest rule); every
   other rest leaves the dungeon first. The other choice: count such a square
   as a town is counted.
5. **Which dungeon a raid goes to.** Today the nearest by cost; AP1 knew Dardin's Pit
   pays best. Picked: leave it for now, and bring it back with real raid figures.
6. **The wind's 8 turns** (your figure of 2026-12-01 for AP1): keep it as the route's
   cost here? Picked: yes.
7. **`explore_dungeon` now or at stage 7?** It is only reachable in discovery. Picked:
   build the job and its day trial now, since it shares the raid's list, and judge it
   on real games at stage 7.

## 13. Makes no sense

Asked for by the user through the controller: what looked wrong along the way, in or
out of this task. None of it was changed. Each is as read on 2026-12-19; those marked
"not checked further" were seen in passing.

**In AP2's tree and costs**

1. **The deep raid opens at level 5.** `raid` (to the bottom) and `raid_short` (the top
   three levels) have the same gate, `mark_level`. On level 8 balrons come. And the
   cost table cannot tell them apart at levels 5-9: `raid` there was measured on 1,242
   outings and `raid_short` on 1,240, so almost every "raid" in that band was a short
   one, and the deep raid is priced as a short one (468 against 467 steps).
2. **`touch_kings` packs no health.** The rod takes 50 from each member and can kill.
   The other three touch ways pack `hp`; this one packs only the living, torches and
   food.
3. **`touch_kings` packs ten torches** (the `torches` need's own bar) for a walk of 24
   squares to Perinian's rod. One torch lasts 255 turns. `raid_short` asks four.
4. **The Mark trip's cost is AP1's, not the map's.** `mark` is 830 steps at levels 5-9,
   from AP1's trips. The nearest rod of Kings is 24 squares inside a dungeon whose
   door is a short walk from the castle. The planner will think the Mark far dearer
   than it is.
5. **The fountain's cost is a guess of 12 steps** in every band (no outings measured).
   The nearest healing fountain is 35 squares inside Perinian, on level 2, turns and
   the walk to the door not counted. `fountain_near` is 60 steps; whether any fountain
   is ever "near" by the planner's sums was not checked further.
6. **`leave` costs 4 steps** in every band, a guess, plus 20 a level. From Perinian's
   rod it is 24 squares and the turns.
7. **An exploration opens before a raid of the same levels.** `explore_dungeon` needs level 3
   (all but two), `raid_short` level 5 (all but one); both walk the top three levels
   and meet the same fights. The one-place list records the 3 as meant; it is listed
   here because the two gates still disagree about how strong the top levels need a
   party to be.
8. **`quest/fill.py` reads AP1** (`autoplay.discovery`, `autoplay.services`) for the
   notebook's facts, the castle, Yew's circle and the shops. AP1 is to be deleted;
   these homes go with it.

**In AP2's hands**

9. **The clock stands still below ground** (mended 2026-12-21: the game counts them)**.** `Sight.turn` is the party's move counter,
   which the game does not move in a dungeon. Go's headway, as written, could never
   fail there, and every choice written down below ground would carry the same turn
   (section 4 proposes the mending).
10. **`rest` given below ground would walk to a town's edge.** It sends the party "out"
    by `chart.ways_out()`, which are a town's edge squares, on whatever map it is on.
    It cannot happen today, as the dungeon ways are closed; it will once they open.
11. **The chest jobs and the `chest` signal say "Sosaria" by name** (`to_a_chest`,
    `_open`), so a chest under the party in a dungeon is not seen at all.

**In the game's dungeon code**

12. **A stale comment about Q.** `_dispatch_command`'s last branch says Q "has no
    handler and lands here: it logs Pass". Q is in `_NOT_DNG_CMD_KEYS`, so it prints
    "NOT A DNG CMD!" two branches earlier. One of the two is wrong; the code does the
    second.
13. **Two ways to open a chest and to see.** `DungeonState.open_chest` exists beside
    the screen's own `_finish_dungeon_chest`; the screen uses its own, and a search
    found no caller of the first outside AP1. Likewise the drawing looks three
    squares to each side (`MAX_LATERAL`), while AP1's sight rule counts one.
14. **Bare numbers that are rules:** the rod's 50, the gremlins' 100, the acid's 25 and
    26, the fight's odds. Each is written once, inside a function, so nothing can read
    it; anything that needs one must write it again.
15. **The dead can light a torch and lend a gem, but cannot touch a rod or drink.**
    The first is LairWare's (no check); the second is a user ruling. Both stand; it is
    listed because a player would not expect it, and the `ignite` job relies on it.
16. **A refused command still takes a turn,** and so can start a fight: a bump into a
    wall, a turn in a doorway, K with no ladder. Faithful to the original, and worth
    knowing: a wrong map costs more than keys.

**In AP1's facts**

17. **Its hazard walls hid a great deal.** With traps, winds and gremlins as walls,
    measured on the maps: none of Perinian's chests below level 2 can be reached; a
    rod of Fire only in the Mines, a rod of Force only in Doom, and the rod of the
    Snake not at all. So AP1 has a second route rule for those trips (gremlins as a
    heavy cost, traps and winds walked through). Two rules for one walk is the thing
    this design avoids.
18. **Its raid lines and the tree's are the same numbers by chance:** leave under 25
    food (the tree's `starving`), go on at 70 percent health (the tree's `fit`). They
    are not copies, but a reader will take them for one value.
19. **The pause of 40 turns, the gold ceiling, the "resting door", the dry dungeon's
    3,000 moves:** four trackers that each mend a loop between two of AP1's own rules.
    None describes the game.

## The controller's calls after the builder check (2026-12-20)

The document's own picks on its open questions are accepted (the planner lights torches; a raid is one visit and deep raids open at `depths_level`; a trap is a cost, never a wall; only the chest spell's wait rests in place; the nearest dungeon by cost; the wind's 8 turns a cost; exploration built now). Then:

1. **A raid cut short.** If an emergency takes the party out, the raid starts again from its door as a new visit (spec 4.5, "back at the door"), its memory fresh: the dungeon reset, so its chests and traps are new. The errand's budget ends a raid that keeps being cut short; no new count.
2. **When stage 4b is done.** All 24 dungeon-day trials end as written; then 100 real games from a new party in which parties take the Mark of Kings and raid. A drop is traced, never chased (user rule).
3. **A failure inside a dungeon.** The planner chooses next as anywhere else; any order whose place is outside the dungeon begins by walking out, as an order for another place begins by leaving a town.
4. **The trap's cost.** HP is turned into steps by the same rate `fire.SHOT_COST` uses: one exchange rate, one home.
5. **An interruption inside one visit** (the dark, a chest): withdrawn by the controller, 2026-12-20. The walk's route and headway are not kept: an order taken up again walks again, a new walk. A memory kept so that another order cannot reset the walk's patience would be a patch between two parts. What a raid and an exploration keep is their own goal memory: the squares stood on.
6. **Stage 4b's touches.** The Mark of Kings only; Fire, Force and Snake come with later stages.
