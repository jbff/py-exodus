# Autoplay 2.0's data files

Autoplay 2.0 keeps its plans, its prices and its knowledge of the world in text files, apart from the code: two in TOML, which have notes beside their entries, and two in JSON. You can change what it wants, what it packs and what it thinks a trip costs with a text editor. This page explains every field.

It is about Autoplay 2.0 only: Autoplay 1.0 reads none of these four files. For the tools named here, see the [tinkering guide](tinkering.md).

| File in `assets/data/` | What it holds |
|---|---|
| [`quest_tree.toml`](#quest_treetoml) | What the party wants, the ways to get it, and the dangers that interrupt |
| [`quest_costs.toml`](#quest_coststoml) | What each kind of trip costs in turns, and what it brings |
| [`clues.json`](#cluesjson) | The facts a party can learn, and the lines of the game that tell them |
| [`hunting_circuits.json`](#hunting_circuitsjson) | Where to walk when hunting |

It also reads the game's own files, such as the maps and the shops' prices: see [What it reads of the game's](#what-it-reads-of-the-games).

- [How it decides](#how-it-decides)
- [Change something and see](#change-something-and-see)
- [`quest_tree.toml`](#quest_treetoml): [the quest](#the-quest), [lines](#lines), [conditions](#conditions), [needs](#needs), [ways](#ways), [emergencies](#emergencies)
- [`quest_costs.toml`](#quest_coststoml)
- [`clues.json`](#cluesjson)
- [`hunting_circuits.json`](#hunting_circuitsjson)
- [Where the numbers come from](#where-the-numbers-come-from)

## How it decides

A **need** is something the party wants, such as food or the Mark of Fire. A **way** is something it can do about a need, such as visiting a grocer. Most ways have needs of their own, so together they make a tree.

Whenever the party is free to choose, the planner:

1. **Looks for an emergency.** The highest one in the list that it can do something about goes first.
2. **Otherwise takes the next need of the quest.** That is the first unmet one, in the order of the file, that has a way open. Cost never chooses between needs.
3. **Picks the cheapest way to meet it.**
4. **Goes down to the first thing that way lacks**, and picks the cheapest way to that, until it reaches something it can do now.

So the party may be "Visiting a grocer, to stock up on food, for experience, for a higher level". The panel in the game shows that chain.

**What a way costs** is counted in the game's turns:

- the walk there, a turn for each step, and the turns of the job itself, for as many outings as it takes;
- the time to earn the gold it needs, at what the party earns in 1,000 turns. In an emergency, gold in hand counts as free;
- the cost of everything else it lacks, worked out the same way.

An errand that has set out is finished. Only a higher emergency interrupts it. An errand that fails is set aside for a while, and tried again sooner if the party gains 500 gold or a level, or learns something. Those last numbers are in `py_exodus/quest/planner.py`, not in the data.

## Change something and see

Work on a copy of the repository, or undo with `git checkout assets`. The files are read when the program starts, so restart the game after a change. A slip in the tree or the prices stops the program with an error that names the place, such as `buy_weapons: Way.__init__() got an unexpected keyword argument 'buyz'`.

**See the real game.** This plays the opening, up to level 2, without a window:

```
uv run python scripts/watch_ap2.py --seed 1 --level 2 --headless
```

Three changes to try, each on its own:

| Change | What you see |
|---|---|
| In `quest_tree.toml`, in the needs of `enter_castle`, move `"outfitted:weapons"` and `"outfitted:armour"` to just before `"mark:kings"` | The party goes hunting at once, with the weapons it started with. Before, it bought weapons first. The command shows it in its first lines. |
| In `quest_tree.toml`, change `stock` in the way `grocer` from 800 to 200 | More trips to the grocer |
| In `quest_costs.toml`, multiply every `turns` of `errands.raid` and `errands.raid_short` by 10 | Raids look dear, so the party hunts for its gold instead |

To learn whether a change plays *better*, play real games before and after it: see [Play a hundred games](tinkering.md#play-a-hundred-games).

The test suite checks many of these numbers, so some tests fail after a change. That is expected while you try things out.

## `quest_tree.toml`

At the top are `root` (the need everything serves, `win`) and the [lines](#lines). Then come the needs and the ways, by subject, with each need beside the ways that meet it: the quest, gear, levels, the Marks and so on. The emergencies are at the end. Lines that start with `#` are notes, which the program does not read.

Where a need or a way stands makes no difference, with one exception: a guild's goods are stocked up on in the order of the file. The order inside `needs`, and that of the emergencies, does count.

### The quest

The quest is the list of needs of one way, `enter_castle`. **The order of that list is the order of the game:**

| | Need | What it asks |
|---|---|---|
| 1 | `kitted` | The best gear in the packs is in use |
| 2 | `risen` | The levels it has earned are taken from Lord British, when the gain is worth the visit |
| 3 | `armed`, `armoured` | A weapon and armour for everyone |
| 4 | `outfitted:weapons`, `outfitted:armour` | Better ones |
| 5 | `exotic:weapon`, `exotic:armour` | The Exotics. Passed over until the party has a ship. |
| 6 | `level` | Level 5 for all but one |
| 7 | `mark:kings` | The Mark of Kings |
| 8 | `cure_shrine` | What the shrine does by which the cure comes, found out on a first trip to Ambrosia with whatever gold there is. Walkthrough knows it from the start. |
| 9 | `cure_learnt` | The first trip there with gold saved up, for the magic to cure poison |
| 10 | `mark:fire`, `mark:force`, `mark:snake` | The other Marks |
| 11 | `shrines` | What the other shrines do, found out the same way |
| 12 | `stats` | Better stats, at Ambrosia's shrines |
| 13 | `top_level` | Level 25 |
| 14 | `card:love`, `card:sol`, `card:moons`, `card:death` | The Cards |
| 15 | `at_castle` | The voyage to the Castle of Death |
| 16 | `castle_plan` | The plan of the castle |

All the other needs in the file are there because some way or emergency asks for them.

### Lines

Limits that several places share. Each has one home here, and its name can stand wherever a number goes.

| Line | Now | Meaning |
|---|---|---|
| `starving` | 25 | Food each, under which the party counts as starving |
| `fed` | 50 | Food each that ends starving |
| `near_death` | 25 | Percent of a member's HP under which they are near death |
| `fit` | 70 | Percent of HP a party heals up to before it sets out to fight, and after someone was near death |
| `depths_level` | 9 | Level for a trip into a dungeon's depths |
| `depths_torches` | 30 | Torches for that trip, when it is for a rod |
| `top_levels` | 3 | How many levels count as the top of a dungeon |
| `top_torches` | 4 | Torches for a trip to the top |
| `fountain_near` | 84 | The most steps a fountain is walked to |
| `share_gain` | 10 | Food that sharing out must bring the hungriest to be worth it |
| `taster_pct` | 60 | Percent of HP a member must be over to taste an unknown fountain |
| `region` | 16 | Exploring Sosaria: the side, in squares, of each part looked over as one |

### Conditions

A condition says what must be true. It is written the same way everywhere:

| Form | Example |
|---|---|
| NAME | `"kitted"` |
| NAME at least AMOUNT | `"torches at least 20"` |
| NAME for WHO | `"cured for the living"` |
| NAME at least AMOUNT for WHO | `"level at least mark_level for all but one"` |

- **WHO** is `the living`, `everyone`, `anyone`, `all but one` or `all but two`.
- **AMOUNT** is a whole number, one of the [lines](#lines), or a name for a figure, such as `two_bribes`. In a way's `pack` it can also be a word for something worked out for the trip: `trip` is the food the trip eats.
- **NAME** is a need of the file, in `needs` and `pack`. What the condition leaves out is then as in that need's own `test`. In a `test`, `off` or `fill`, it is something the program measures, such as `food` or `mark:kings`.

The top of the file lists every name and amount, and what each means. A new one needs code. A misspelt one stops the program with an error that names the entry and the condition.

### Needs

```toml
[needs.torches]
label = "to have torches"
sort = "packed"
test = "torches at least 20"
ways = ["buy_torches"]
```

A name with a colon goes in quotes: `[needs."mark:fire"]`.

| Field | Meaning |
|---|---|
| `label` | Its words in the chain on the panel |
| `short` | Shorter words for the panel |
| `heard` | Facts, any one of which tells the party there is such a thing. Until then the panel's goal is to find out more. Display only. |
| `test` | When it is met: a [condition](#conditions) |
| `sort` | `earned`: a state to reach. `packed`: supplies, gold or health to have in hand when a trip sets out. `learned`: something to find out, with no test. |
| `ways` | The ways to meet it. Cost chooses among them, but for one a clue sends the party to (`sent_by`); the order only settles a tie. With no ways, nothing is done about it: it just closes the ways that ask for it while it is unmet. |
| `counted` | For a need met over several outings: the column of the cost table that says how much one outing brings |
| `piece` | How much of that column makes one unit of the test |
| `spare` | Percent to buy beyond the amount in the test |

### Ways

```toml
[ways.grocer]
label = "Visiting a grocer"
does = "buy"
cost = "town"
spot = "grocer"
pack = ["gold"]
buys = "food"
stock = 800
yields = ["food", "rations"]
```

**What it is:**

| Field | Meaning |
|---|---|
| `label`, `short` | Its words, as for a need |
| `shorts` | Other words for the panel for one need: a hunt for a ship says so |
| `does` | The job of the hands that carries it out. [All the jobs](#jobs) are below; a new one needs code. |
| `cost` | Its row in [`quest_costs.toml`](#quest_coststoml) |
| `yields` | The needs it meets |

**Where it goes:**

| Field | Meaning |
|---|---|
| `spot` | The kind of place, such as `grocer`, `dungeon` or `rod:fire`. [All the kinds](#kinds-of-places) are below. Without it, the job is done where the party stands. |
| `where` | Another kind of place for one need: a hunt for a ship goes to the `coast` |
| `near` | The most steps to walk there. Farther, the way is closed. |
| `depth` | How many dungeon levels the visit walks, from the top. Without it, all. |

**What it asks first:**

| Field | Meaning |
|---|---|
| `knows` | Facts of [`clues.json`](#cluesjson) the party must have. Without them it goes to find out first, which matters in Discovery. |
| `sent_by` | Facts of `clues.json` that send the party there. Once it knows them all, this way comes before the need's other ways, whatever it costs, as long as it is open: told where Dawn is, the party goes to Dawn before it finds out anything else. |
| `needs` | What must be true, in order: a list of [conditions](#conditions). "at least asked" is as much as the way itself is asked for, and for the same members: Lord British is visited once the experience for the level somebody has to have is there. |
| `pack` | What to have in hand, a list of conditions too. It is checked once, as the errand sets out. |

**What it buys, brings and risks:**

| Field | Meaning |
|---|---|
| `buys` | The thing bought, priced from the shops. It goes with a bare `"gold"` in `pack`, which is then the price of what is short. |
| `stock` | With gold to spare, buy on up to this much. For the gems it is `"unmapped"`: as many as the dungeon visit takes that wants the most of them |
| `each` | The fee is paid for each member who needs it |
| `up_to` | How far it helps. Past this amount it does not meet the need. |
| `brings` | What one outing brings, where the game itself says so. It replaces the cost table's figure. |
| `stakes` | Gold it puts at risk, added to its price. It keeps a desperate way for when no cheaper one is open. |
| `risks` | Dangers it must be worth: `chest_walk` and `chest_trap` |
| `gain_steps` | How many turns a visit to Lord British may cost for each percent of maximum HP the waiting levels would add |
| `prey` | The gold that reaching a monster is worth, weighed against its shots on the way |
| `shares` | What it shares out among the members |
| `takes` | The need it meets again and again as it goes, whatever it is for: a raid opens the chests it comes to |
| `ends_in_rest` | It may end in a rest, so it packs food for one |

#### Jobs

What a way `does`. Most jobs need a `spot` of the right kind.

| Job | What the party does |
|---|---|
| `buy` | Buys what the need asks for, at the shop |
| `sell` | Sells the smith the gear nobody wants |
| `pay_healer` | Pays a healer for what the need asks: healing, a cure, a raising or a recall |
| `see_lord_british` | Has Lord British raise everyone he will, or asks him about the Marks |
| `talk` | Talks to everyone in a town who has not been heard |
| `pub_line`, `oracle_line` | Buys the next lines of a pub, or of an oracle |
| `pray` | Prays in the Circle of Light |
| `visit_dawn` | Waits for Dawn to appear, goes in, and talks to everyone who can be reached, until it sees a wizard whom others wall in |
| `dawn_wizard` | Hears the walled-in wizard at Dawn, and gets out |
| `ready` | Puts the best gear it carries to use |
| `share_food` | Shares the food out evenly |
| `cast` | Casts the spell the need asks for: a heal, a cure or a raising |
| `rest` | Passes turns, in the town it is in or on Sosaria, until the need is met |
| `rest_safe` | The same, but goes into a town first if one is near enough |
| `rest_here` | The same, right where it stands |
| `hunt` | Walks a hunting circuit until it has had one fight |
| `engage` | Fights the pirate or dragon in sight that shoots |
| `step_out` | Steps out of every shot's reach |
| `end_shooting` | Ends the shooting the nearest way: a fight, a town to rest in, or a square out of reach |
| `open_cast`, `open_hand` | Opens the nearest chest, by the spell or by hand |
| `raid` | Visits a dungeon for its chests, and leaves |
| `explore_dungeon` | Visits a dungeon to see what is not known yet, and leaves |
| `touch` | Goes to a rod, and each member who lacks its Mark touches it |
| `drink` | Goes to a fountain and drinks |
| `ignite` | Lights a torch |
| `peer` | Looks at a gem for the plan of the dungeon level. No way uses it: the visits do it by themselves. |
| `leave` | Walks out of the dungeon or town |
| `explore` | Looks over a part of Sosaria |
| `step_through` | Steps through a moongate to see where it leads |
| `go_home` | Goes back to the land of the hunting grounds |
| `dig` | Digs up an Exotic at its site |
| `dig_isle` | Digs once on a square of an isle that may hide an Exotic |
| `ambrosia` | Goes to Ambrosia, to try its shrines, or for their stats or a Card |
| `set_out` | Goes to the Castle of Death, and in |
| `explore_castle` | Looks round the castle until its plan is known |
| `enter_castle` | Puts the Cards in the panels, and wins |

A job that is misspelt, or does not exist, stops the program with an error that names the way.

#### Kinds of places

What a `spot` can be. The party knows them all in Walkthrough; in Discovery it goes only to those it has found.

| Kind | The place |
|---|---|
| `grocer`, `healer`, `guild`, `weapons`, `armour`, `pub`, `oracle` | That shop. `weapons` and `armour` are the smiths. |
| `town` | A town's gate |
| `lord_british` | Beside Lord British, once he has been spoken to |
| `circle` | The middle of the Circle of Light |
| `in_circle` | One of those who stand round it |
| `told` | A town or a dungeon where the clues send the party (`sends` in `clues.json`), until what it is to find out about there is known. Of several towns or dungeons, it goes to that one first. |
| `dawn` | Dawn, until its first visit is over |
| `ground` | A hunting circuit |
| `coast` | A hunting circuit along the coast, for a pirate's ship |
| `pirate` | A pirate who is always there, on a map where no others come |
| `dungeon` | A dungeon's door |
| `rod:kings`, `rod:fire`, `rod:force`, `rod:snake` | The rod of that Mark |
| `fountain:heal`, `fountain:cure`, `fountain:poison`, `fountain:acid` | A fountain of that kind |
| `time_lord` | The Time Lord |
| `dig:weapon`, `dig:armour` | Where that Exotic lies |
| `moongate:0` to `moongate:7` | The site of that moongate |
| `whirlpool` | The way to Ambrosia |
| `shrine:love`, `shrine:sol`, `shrine:moons`, `shrine:death` | That shrine of Ambrosia |
| `shrine` | A shrine that has been seen, but not yet which one |
| `serpent` | The Great Earth Serpent |
| `castle` | The Castle of Death |

These are for finding out. Each is crossed off once it has no more to tell, and Walkthrough has none:

| Kind | The place |
|---|---|
| `untalked` | A town the party has not talked its way through |
| `locked` | A town where those left to hear are behind locked doors |
| `walled_in` | Dawn, once the party has seen the wizard there whom others wall in, until he is heard |
| `unasked` | Lord British, until the party knows of the Mark of Kings |
| `unseen`, `unseen_sea` | A part of Sosaria not looked over yet, on foot or by ship |
| `unexplored`, `undelved` | A dungeon whose top is not all looked over, or whose depths are not |
| `isle` | A square of an isle that may hide an Exotic |
| `unstepped` | A moongate that leads to a place not known |

### Emergencies

Each is an entry that starts with `[[emergencies]]`. They are dangers and chances that interrupt the errand in hand. **The list runs from the highest to the lowest:** `hunted`, `unlit`, `under_fire`, `shooter`, `poisoned`, `poisoned_by_fountain`, `poisoned_held_in`, `starving`, `dying`, `dying_held_in`, `no_light`, `death`, `chest`, `gate`.

The names ending in `held_in` are for a party in Dawn or the Castle of Death, which it can't just walk out of.

| Field | Meaning |
|---|---|
| `id` | Its name |
| `label`, `state`, `short` | Its words in the chain, and on the panel |
| `off` | What sets it off: this test failing |
| `signal` | Or something seen that sets it off, such as `chest`. [All the signals](#signals) are below. |
| `fill` | The test that ends it. Without one, `off` does. |
| `needs` | It counts only while these hold |
| `need` | The need it is met by, with that need's ways |
| `ways` | Only these ways, and only if they lack nothing |
| `best` | Only this way, and only while nothing else is cheaper |

#### Signals

| Signal | What is seen |
|---|---|
| `hunted` | The town has turned on the party |
| `dark` | The party is in a dungeon without a light |
| `under_fire` | A pirate or dragon in sight could hit the party where it stands |
| `shooter` | A pirate or dragon is in sight, and the party can get at it |
| `chest` | A chest is in sight that the party can get to |
| `gate` | A moongate in sight may lead somewhere not known |
| `in_reach` | The party stands within a shot's reach, seen or not. The measure `out_of_reach` reads it. |
| `on_isle` | No way by land leads to the hunting grounds. The measure `ashore` reads it. |

## `quest_costs.toml`

The price list. Costs are in the game's turns, not in keys pressed: a step is one turn, and so is a whole sale at a counter. A fight's rounds are not counted.

**Level ranges.** Most figures are given for four: `1-4`, `5-9`, `10-17` and `18-25`. The party's level is that of its second-lowest living member.

| Part | What it holds | Who reads it |
|---|---|---|
| `bands` | The four ranges | The planner |
| `errands` | What a trip costs and brings: one table for each errand, one line for each range | The planner |
| `gold_per_1000_turns` | What a party earns, by range. It turns a price in gold into turns. | The planner |
| `travel` | Extra turns and HP of a journey | The planner |
| `gates` | Where each map opens on Sosaria, by map number. `sea`: it can't be walked to from the start. | The planner |

A comment over each errand says what it is, and which of its figures were measured and which are guesses. The comments over `travel` do the same.

**On an errand's line:**

| Field | Meaning | The planner reads it |
|---|---|---|
| `turns` | Turns of one trip, once there. The walk is added from the map. The magic of a chest spell is added too, as the turns it takes to come back. | Yes |
| `counted` | How many trips `turns` was measured from. With fewer than 10 it is a guess. | No |
| `packed` | For long visits: the turns their food is packed for, on Sosaria and off it. A turn off Sosaria, or a round of a fight, eats a quarter as much. They are more than most visits take. | Yes |
| `gold` | Gold gained, or spent if below 0 | Yes |
| `exp` | Experience a member, 100 to a level | Yes |
| `healed` | Healing, in percent of one member's HP, all members together | Yes |
| `ship` | Trips in 1,000 that leave the party a ship | Yes |
| `food` | Food used by all four | For shopping trips |
| `hp` | HP change of all four | No, only a record |
| `poisoned`, `died` | Trips in 1,000 where someone was poisoned or died | No, only a record |

A figure left out is 0. The rests have no `turns`: how long they take is the game's rule. A raid is priced by its line only in part: where the party knows the dungeon, its length and gold are worked out from the chests it knows, scaled to these.

**A slip is refused.** An unknown name, a missing range of levels or a missing `turns` stops the program with an error that says where. So does an errand the quest tree asks for and this file lacks.

**A script writes this file.** The game only reads it. `scripts/quest_costs.py` makes it anew from recorded games, comments included, so what you changed by hand is gone if you put the script's file in its place. To compare the prices with your own games, use `scripts/ap2_measures.py`.

## `clues.json`

What Discovery can learn by talking, and in Walkthrough the facts the party starts with.

| Part | Meaning |
|---|---|
| `facts` | A name for each fact, and its short note in the party's Book. The names are what a way's `knows` asks for. |
| `clues` | Pairs of words from the game's text and the facts they tell. When the party reads a line that contains those words, it has learned those facts. |

Capitals and line breaks don't matter. If you change a townsperson's line in `assets/maps/`, change its words here too, or the party won't understand it. Not every fact is asked for by a way: some are only noted in the Book.

## `hunting_circuits.json`

Four closed walks past the places where monsters gather. A party that hunts walks one of them.

| Field | Meaning |
|---|---|
| `about` | How they were chosen. Not read by the program. |
| `name` | The circuit's name |
| `waypoints` | Its squares on Sosaria, as `[x, y]`, in order. The first is where it begins, and the walk ends there again. |
| `kind` | `coast`: for a party that needs a ship. Left out: for gold and experience. |
| `towns` | The towns it passes, as a note to the reader |
| `why` | Why it is a good walk, as a note to the reader |

They were drawn from the heat map of `examples/monster_heat.py`. The circuit by the whirlpool is in the code, in `py_exodus/world/grounds.py`.

## What it reads of the game's

These files are the game's, so a change to them changes the game too. The [tinkering guide](tinkering.md#file-formats) describes them.

- `assets/maps/` and `maps.json`: the land and the townspeople. The `strolled` field in `maps.json` is for Autoplay 2.0 alone.
- `shops.json`: prices, so what each errand costs.
- `tiles.json` and `creatures.json`: what can be walked on, and what the monsters can do.

What the party has found out in a game is not in any of these. It is saved with the game, in the `autoplay2` field of `party.json`.

## Where the numbers come from

Some were measured in recorded games, some were carried over from Autoplay 1.0, some were chosen by the author, and some are plain guesses. [`docs/analysis/ap2-tunables.md`](analysis/ap2-tunables.md) says which is which, setting by setting, and what would measure it. A few to know about:

- **Measured:** the `turns` with a `counted` of 10 or more, and `fight_hp`.
- **Carried over:** `near_death`, `fit`, `depths_level`, `depths_torches`, and the 4,500 gold for the trip to Ambrosia for the cure.
- **Guesses:** `starving`, `fed`, `top_levels`, `share_gain`, `taster_pct`, `sea` and `level`. These are good ones to try changing.

The reasons for the design are in the [design document](superpowers/specs/2026-12-16-autoplay-2-design.md).
