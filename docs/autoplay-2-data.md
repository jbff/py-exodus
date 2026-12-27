# Autoplay 2.0's data files

Autoplay 2.0 keeps its plans, its prices and its knowledge of the world in text files, apart from the code: one in TOML, which has notes beside its entries, and three in JSON. You can change what it wants, what it packs and what it thinks a trip costs with a text editor. This page explains every field.

It is about Autoplay 2.0 only: Autoplay 1.0 reads none of these four files. For the tools named here, see the [tinkering guide](tinkering.md).

| File in `assets/data/` | What it holds |
|---|---|
| [`quest_tree.toml`](#quest_treetoml) | What the party wants, the ways to get it, and the dangers that interrupt |
| [`quest_costs.json`](#quest_costsjson) | What each kind of trip costs in turns, and what it brings |
| [`clues.json`](#cluesjson) | The facts a party can learn, and the lines of the game that tell them |
| [`hunting_circuits.json`](#hunting_circuitsjson) | Where to walk when hunting |

It also reads the game's own files, such as the maps and the shops' prices: see [What it reads of the game's](#what-it-reads-of-the-games).

- [How it decides](#how-it-decides)
- [Change something and see](#change-something-and-see)
- [`quest_tree.toml`](#quest_treetoml): [the quest](#the-quest), [lines](#lines), [conditions](#conditions), [needs](#needs), [ways](#ways), [emergencies](#emergencies)
- [`quest_costs.json`](#quest_costsjson)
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

Work on a copy of the repository, or undo with `git checkout assets`. The files are read when the program starts, so restart the game after a change. A slip in the tree stops the program with an error that names the place, such as `buy_weapons: Way.__init__() got an unexpected keyword argument 'buyz'`.

**See the plan on paper.** This plays a whole game in a few seconds, without the real game, and prints each errand:

```
uv run python scripts/quest_paper.py --seed 0
```

**See the real game.** This plays the opening, up to level 2, without a window:

```
uv run python scripts/watch_ap2.py --seed 1 --level 2 --headless
```

Three changes to try, each on its own:

| Change | What you see |
|---|---|
| In `quest_tree.toml`, in the needs of `enter_castle`, move `"outfitted:weapons"` and `"outfitted:armour"` to just before `"mark:kings"` | The party goes hunting at once, with the weapons it started with. Before, it bought weapons first. Both commands show it in their first lines. |
| In `quest_tree.toml`, change `stock` in the way `grocer` from 400 to 100 | More trips to the grocer: 399 a game on paper instead of 290, over seeds 0 to 19 |
| In `quest_costs.json`, multiply every `turns` under `do` for `raid` and `raid_short` by 10 | Raids look dear, so the party hunts for its gold instead |

**The game on paper tests choices, not fights.** Its wins and losses are rolled from rough guesses. To learn whether a change plays *better*, play real games before and after it: see [Play a hundred games](tinkering.md#play-a-hundred-games).

The test suite checks many of these numbers, so some tests fail after a change. That is expected while you try things out.

## `quest_tree.toml`

At the top are `root` (the need everything serves, `win`) and the [lines](#lines). Then come the needs and the ways, by subject, with each need beside the ways that meet it: the quest, gear, levels, the Marks and so on. The emergencies are at the end. Lines that start with `#` are notes, which the program does not read.

Where a need or a way stands makes no difference, with one exception: a guild's goods are stocked up on in the order of the file. The order inside `needs`, and that of the emergencies, does count.

### The quest

The quest is the list of needs of one way, `enter_castle`. **The order of that list is the order of the game:**

| | Need | What it asks |
|---|---|---|
| 1 | `kitted` | The best gear in the packs is in use |
| 2 | `risen` | The levels it has earned are taken from Lord British, when the visit is worth the walk |
| 3 | `armed`, `armoured` | A weapon and armour for everyone |
| 4 | `outfitted:weapons`, `outfitted:armour` | Better ones |
| 5 | `exotic:weapon`, `exotic:armour` | The Exotics. Passed over until the party has a ship. |
| 6 | `level` | Level 5 for all but one |
| 7 | `mark:kings` | The Mark of Kings |
| 8 | `cure_learnt` | The first trip to Ambrosia, for the magic to cure poison |
| 9 | `mark:fire`, `mark:force`, `mark:snake` | The other Marks |
| 10 | `stats` | Better stats, at Ambrosia's shrines |
| 11 | `top_level` | Level 25 |
| 12 | `card:love`, `card:sol`, `card:moons`, `card:death` | The Cards |
| 13 | `at_castle` | The voyage to the Castle of Death |
| 14 | `castle_plan` | The plan of the castle |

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
| `depths_torches` | 30 | Torches for that trip |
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
| `test` | When it is met: a [condition](#conditions) |
| `sort` | `earned`: a state to reach. `packed`: supplies, gold or health to have in hand when a trip sets out. `learned`: something to find out, with no test. |
| `ways` | The ways to meet it. Cost chooses among them; the order only settles a tie. With no ways, nothing is done about it: it just closes the ways that ask for it while it is unmet. |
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
stock = 400
yields = ["food", "rations"]
```

**What it is:**

| Field | Meaning |
|---|---|
| `label`, `short` | Its words, as for a need |
| `does` | The job of the hands that carries it out. [All the jobs](#jobs) are below; a new one needs code. |
| `cost` | Its row in [`quest_costs.json`](#quest_costsjson) |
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
| `needs` | What must be true, in order: a list of [conditions](#conditions) |
| `pack` | What to have in hand, a list of conditions too. It is checked once, as the errand sets out. |

**What it buys, brings and risks:**

| Field | Meaning |
|---|---|
| `buys` | The thing bought, priced from the shops. It goes with a bare `"gold"` in `pack`, which is then the price of what is short. |
| `stock` | With gold to spare, buy on up to this much |
| `each` | The fee is paid for each member who needs it |
| `up_to` | How far it helps. Past this amount it does not meet the need. |
| `brings` | What one outing brings, where the game itself says so. It replaces the cost table's figure. |
| `stakes` | Gold it puts at risk, added to its price. It keeps a desperate way for when no cheaper one is open. |
| `risks` | Dangers it must be worth: `chest_walk` and `chest_trap` |
| `gain_steps` | How many turns a visit to Lord British may cost for each percent of maximum HP the waiting levels would add |
| `prey` | The gold that reaching a monster is worth, weighed against its shots on the way |
| `shares` | What it shares out among the members |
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
| `dawn_wizard` | Hears the walled-in wizard at Dawn, and gets out |
| `bribe` | Bribes the guard in the way |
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
| `ambrosia` | Goes to Ambrosia, for its shrines' stats or a Card |
| `set_out` | Goes to the Castle of Death, and in |
| `explore_castle` | Looks round the castle until its plan is known |
| `enter_castle` | Puts the Cards in the panels, and wins |
| `wait`, `fight` | Named in the tree, but not built: a way with one of these is never taken |

A job that is misspelt is not refused. Its way is never taken, like those two.

#### Kinds of places

What a `spot` can be. The party knows them all in Walkthrough; in Discovery it goes only to those it has found.

| Kind | The place |
|---|---|
| `grocer`, `healer`, `guild`, `weapons`, `armour`, `pub`, `oracle` | That shop. `weapons` and `armour` are the smiths. |
| `town` | A town's gate |
| `lord_british` | Beside Lord British |
| `circle` | The middle of the Circle of Light |
| `in_circle` | One of those who stand round it |
| `dawn` | Dawn |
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
| `unasked` | Lord British, until the party knows of the Mark of Kings |
| `unseen`, `unseen_sea` | A part of Sosaria not looked over yet, on foot or by ship |
| `unexplored`, `undelved` | A dungeon whose top is not all looked over, or whose depths are not |
| `isle` | A square of an isle that may hide an Exotic |
| `unstepped` | A moongate that leads to a place not known |

### Emergencies

Each is an entry that starts with `[[emergencies]]`. They are dangers and chances that interrupt the errand in hand. **The list runs from the highest to the lowest:** `shut_in`, `hunted`, `unlit`, `under_fire`, `poisoned`, `poisoned_by_fountain`, `poisoned_held_in`, `shooter`, `starving`, `dying`, `dying_held_in`, `no_light`, `death`, `chest`, `gate`.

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

Two ways in `shut_in`, `wait` and `fight`, have no job in the hands yet, so they are never taken. Only `bribe` is.

#### Signals

| Signal | What is seen |
|---|---|
| `shut_in` | The party is in a town, and its keys open no way out |
| `hunted` | The town has turned on the party |
| `dark` | The party is in a dungeon without a light |
| `under_fire` | A pirate or dragon in sight could hit the party where it stands |
| `shooter` | A pirate or dragon is in sight, and the party can get at it |
| `chest` | A chest is in sight that the party can get to |
| `gate` | A moongate in sight may lead somewhere not known |
| `in_reach` | The party stands within a shot's reach, seen or not. The measure `out_of_reach` reads it. |
| `on_isle` | No way by land leads to the hunting grounds. The measure `ashore` reads it. |

## `quest_costs.json`

The price list. Costs are in the game's turns, not in keys pressed: a step is one turn, and so is a whole sale at a counter. A fight's rounds are not counted. The magic of a chest spell is added by the planner, as the turns it takes to come back.

**Level bands.** Most figures are given for four bands: `1-4`, `5-9`, `10-17` and `18-25`. The party's band is that of its second-lowest living member.

| Part | What it holds | Who reads it |
|---|---|---|
| `note` | How the table was made | Nobody |
| `bands` | The four bands | The planner |
| `do` | What one outing costs, by row and band | The planner |
| `outcome` | What one outing changes, by row and band | The planner, in part |
| `gold_per_1000_turns` | What a party earns, by band. It turns a price in gold into turns. | The planner |
| `gates` | Where each map opens on Sosaria, by map number. `sea`: it can't be walked to from the start. | The planner |
| `travel` | Extra turns and HP of a journey: see below | The planner |
| `risk`, `ships` | How many outings some figures are from | The scripts |
| `paper` | Dangers for the game on paper, in 1,000 | `quest_paper.py` only |

**In `do`:**

| Field | Meaning |
|---|---|
| `turns` | Turns of one outing at its place. The walk there is added from the map. |
| `packed` | On the long visits: the turns their food is packed for, on Sosaria and off it. A turn off Sosaria, or a round of a fight, eats a quarter as much. They are more than most visits take. |
| `n` | How many outings it was measured from |
| `guess` | `true` if there were too few to measure |
| `from` | Which games it was measured in, if not Autoplay 1.0's recordings |

Only `turns` and `packed` change what the party does. A raid is the exception: where the party knows the dungeon, its length and gold are worked out from the chests it knows, scaled to this row.

**In `outcome`**, for one outing:

| Field | Meaning | The planner reads it |
|---|---|---|
| `gold` | Gold gained or spent | Yes |
| `exp` | Experience a member, 100 to a level | Yes |
| `healed` | Healing, in hundredths of a member's HP, all members together | Yes |
| `ship` | Outings in 1,000 that leave the party a ship | Yes |
| `food` | Food used by all four | For shopping trips |
| `hp` | HP change of all four | No, only the game on paper |
| `poisoned`, `died` | Outings in 1,000 where someone was poisoned or died | No, only the game on paper |

**In `travel`:**

| Field | Now | Meaning |
|---|---|---|
| `sea` | 100 | Turns added for a place across the sea |
| `level` | 20 | Turns for each dungeon level, where the way down is not known |
| `whirlpool` | 500 | Turns added to a trip to Ambrosia, for finding the whirlpool at sea |
| `way_out` | 1800 | Turns added from inside Ambrosia, while no way out is known |
| `fight_hp` | 13 to 157 | HP a fight takes from the party, for dungeon levels 1 to 8 |

**This file is written by a script.** `scripts/quest_costs.py` makes it from recorded games, so what you change by hand is lost when someone runs that. To compare it with your own games, use `scripts/ap2_measures.py`.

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

- **Measured:** the `turns` without `guess`, and `fight_hp`.
- **Carried over:** `near_death`, `fit`, `depths_level`, `depths_torches`, and the 4,500 gold for Ambrosia.
- **Guesses:** `starving`, `fed`, `top_levels`, `share_gain`, `taster_pct`, `sea` and `level`. These are good ones to try changing.

The reasons for the design are in the [design document](superpowers/specs/2026-12-16-autoplay-2-design.md).
