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
- [`quest_tree.toml`](#quest_treetoml): [the quest](#the-quest), [lines](#lines), [bars](#bars), [needs](#needs), [ways](#ways), [emergencies](#emergencies)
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
| In `quest_tree.toml`, in the needs of `enter_castle`, move `["outfitted:weapons"]` and `["outfitted:armour"]` to just before `["mark:kings"]` | The party goes hunting at once, with the weapons it started with. Before, it bought weapons first. Both commands show it in their first lines. |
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

### Bars

A **bar** is how much of something is enough. It can be:

- **a number**, such as `8`;
- **a line**, such as `"fit"`. `"starving_all"` is `starving` for all four;
- **a figure of the game's**, which the program works out, so you can't change it here:

  | Name | Figure |
  |---|---|
  | `cure`, `heal`, `raise`, `recall` | A healer's prices |
  | `sanctu`, `alcort`, `surmandum`, `appar_unem` | The magic those spells take |
  | `most_magic` | The most magic a member can have |
  | `bribe`, `two_bribes`, `six_bribes` | What guards take |
  | `mark_level`, `top_level` | The levels past which Lord British wants the Mark of Kings (5), and raises nobody (25) |
  | `exp_a_level` | The experience a level takes (100) |
  | `chest_gold_spell`, `chest_gold_hand` | The gold a chest brings, opened by the spell or by hand |
  | `two_shots` | The HP that survives two shots |
  | `lost_game` | The price put on losing the game, as gold: ten raisings |

- **in a way's `pack`, a word for something worked out for the trip:**

  | Word | What it packs |
  |---|---|
  | `steps` | Food for the steps of an outing on Sosaria, and `starving` on top |
  | `trip` | The same for an outing into a place, where the game counts one turn in four. Both go by `packed` in the cost table, where the row has it |
  | `rest` | Food for the turns the rest takes, and `starving` on top |
  | `robbed` | The usual food, and what gremlins may steal |
  | `full` | The magic to set out with so as to arrive with full magic |
  | `heals` | Magic for the healing asked for |
  | `poison` | HP to live until the cure |
  | `unmapped` | A gem for each dungeon level whose plan is unknown |
  | `line` | The price of the cheapest line not yet heard at a pub or an oracle |
  | `raising`, `recalling` | The healer's fee |

### Needs

```toml
[needs.torches]
label = "to have torches"
sort = "packed"
test = ["torches", 20]
ways = ["buy_torches"]
```

A name with a colon goes in quotes: `[needs."mark:fire"]`.

| Field | Meaning |
|---|---|
| `label` | Its words in the chain on the panel |
| `short` | Shorter words for the panel |
| `test` | When it is met: `[measure, bar, who]`. Without a bar it is 1, without `who` it is the party. |
| `sort` | `earned`: a state to reach. `packed`: supplies, gold or health to have in hand when a trip sets out. `learned`: something to find out, with no test. |
| `ways` | The ways to meet it. Cost chooses among them; the order only settles a tie. With no ways, nothing is done about it: it just closes the ways that ask for it while it is unmet. |
| `counted` | For a need met over several outings: the column of the cost table that says how much one outing brings |
| `piece` | How much of that column makes one unit of the test |
| `spare` | Percent to buy beyond the bar |

**Who** is `party` (one figure for all), `living`, `everyone`, `any`, `all_but_one` or `all_but_two`.

**Measures** are what the planner can see of the party, such as `gold`, `torches`, `food`, `level` or `mark:kings`. The names are listed in `py_exodus/quest/view.py`. A new measure needs code there.

### Ways

```toml
[ways.grocer]
label = "Visiting a grocer"
does = "buy"
cost = "town"
spot = "grocer"
pack = [["gold"]]
buys = "food"
stock = 400
yields = ["food", "rations"]
```

**What it is:**

| Field | Meaning |
|---|---|
| `label`, `short` | Its words, as for a need |
| `does` | The job of the hands that carries it out. The jobs are listed in `py_exodus/hands/jobs.py`; a new one needs code. |
| `cost` | Its row in [`quest_costs.json`](#quest_costsjson) |
| `yields` | The needs it meets |

**Where it goes:**

| Field | Meaning |
|---|---|
| `spot` | The kind of place, such as `grocer`, `dungeon` or `rod:fire`. The kinds are listed in `py_exodus/quest/book.py`. Without it, the job is done where the party stands. |
| `where` | Another kind of place for one need: a hunt for a ship goes to the `coast` |
| `near` | The most steps to walk there. Farther, the way is closed. |
| `depth` | How many dungeon levels the visit walks, from the top. Without it, all. |

**What it asks first:**

| Field | Meaning |
|---|---|
| `knows` | Facts of [`clues.json`](#cluesjson) the party must have. Without them it goes to find out first, which matters in Discovery. |
| `needs` | What must be true, in order: `[need, bar, who]`. What is left out is the need's own test. |
| `pack` | What to have in hand, written the same way. It is checked once, as the errand sets out. |

**What it buys, brings and risks:**

| Field | Meaning |
|---|---|
| `buys` | The thing bought, priced from the shops. It goes with a bare `["gold"]` in `pack`, which is then the price of what is short. |
| `stock` | With gold to spare, buy on up to this much |
| `each` | The fee is paid for each member who needs it |
| `up_to` | How far it helps. Past this bar it does not meet the need. |
| `brings` | What one outing brings, where the game itself says so. It replaces the cost table's figure. |
| `stakes` | Gold it puts at risk, added to its price. It keeps a desperate way for when no cheaper one is open. |
| `risks` | Dangers it must be worth: `chest_walk` and `chest_trap` |
| `gain_steps` | How many turns a visit to Lord British may cost for each percent of maximum HP the waiting levels would add |
| `prey` | The gold that reaching a monster is worth, weighed against its shots on the way |
| `shares` | What it shares out among the members |
| `ends_in_rest` | It may end in a rest, so it packs food for one |

### Emergencies

Each is an entry that starts with `[[emergencies]]`. They are dangers and chances that interrupt the errand in hand. **The list runs from the highest to the lowest:** `shut_in`, `hunted`, `unlit`, `under_fire`, `poisoned`, `poisoned_by_fountain`, `poisoned_held_in`, `shooter`, `starving`, `dying`, `dying_held_in`, `no_light`, `death`, `chest`, `gate`.

The names ending in `held_in` are for a party in Dawn or the Castle of Death, which it can't just walk out of.

| Field | Meaning |
|---|---|
| `id` | Its name |
| `label`, `state`, `short` | Its words in the chain, and on the panel |
| `off` | What sets it off: this test failing |
| `signal` | Or something seen that sets it off, such as `chest` or `shooter`. The hands report it. |
| `fill` | The test that ends it. Without one, `off` does. |
| `needs` | It counts only while these hold |
| `need` | The need it is met by, with that need's ways |
| `ways` | Only these ways, and only if they lack nothing |
| `best` | Only this way, and only while nothing else is cheaper |

Two ways in `shut_in`, `wait` and `fight`, have no job in the hands yet, so they are never taken. Only `bribe` is.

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
