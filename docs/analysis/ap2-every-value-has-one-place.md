# Every value has one place

- Different values may differ. Two food lines that mean different things
  are two values, each with its own name and its own home.
- Anything that is ONE value (the price of a raising, the starving line,
  the map's size) lives in ONE place. Everyone reads it there, so changing
  it changes it everywhere.
- Before writing a number, look it up here. When you add a value, add it
  here.

## The values

| value | its one home | who reads it |
|---|---|---|
| The healer's prices: cure, heal, raise, recall | data/shops.json, via `entities/upkeep.healer_prices` | quest/view, quest/tree (bars `cure`, `heal`, `raise`, `recall`), hands/shops, quest/sim |
| What bringing a member back costs; the gold kept for the dead | `entities/upkeep.fee`, `kept_for_the_dead` | quest/view (`kept`, `too_poor`), hands/town_jobs, quest/sim, quest/from_game |
| Prices by the piece: food, torch, key, gem, powder, dagger, cloth | data/shops.json, via `entities/upkeep.piece_prices` | quest/costs (`price`), and through it the planner and the sim |
| A guild's lots | data/shops.json, via `entities/upkeep.guild_lots` | hands/shops |
| The grocer's spare, and the rations asked for | `entities/upkeep.with_spare`, `rations_to_buy`; the percent is a need's `spare` in the tree | hands/town_jobs, quest/sim |
| How far a poisoned member counts as hurt | `entities/upkeep.POISON` | quest/view, hands/shops |
| The starving line | quest_tree.json `starving` | the tree's bars, `Order.starving` (hands), quest/sim |
| The near-death line | quest_tree.json `near_death` | the tree's bars, `Order.near_death` (hands), scripts/watch_ap2 |
| Food for a full party at the starving line | quest/tree.py `load`: the bar `starving_all`, which is `starving` × `MAX_PARTY_MEMBERS` | the tree's `rations` need |
| Members in a party | `constants.MAX_PARTY_MEMBERS` | entities/party, quest/tree |
| A spell's magic | `constants.Spell` | quest/tree (bars `sanctu`, `alcort`, `surmandum`, `two_heals`), hands/field_jobs, quest/sim |
| What the healing prayers heal, least and most | `combat/magic.SANCTU_HEAL`, `SANCTU_MANI_HEAL` | the spells, hands/field_jobs (the small heal), quest/sim |
| A bribe | `special_commands.BRIBE` | `do_bribe`, hands/town_jobs, quest/sim, quest/tree (bar `bribe`), autoplay/discovery |
| The top level | `constants.TOP_LEVEL` | entities/character, quest/tree (bar `top_level`), autoplay/planner |
| Max HP at a level | `entities/character.max_hp_at` | entities/character, autoplay/planner, examples/tier_odds, examples/fight_odds |
| The levels Lord British gives | `Character.meet_lord_british` | scripts/watch_hands |
| The most gold a member holds | `constants.MOST_GOLD` | entities/character, entities/party |
| The most food a member carries | `constants.MOST_FOOD` | screens/vendor_dialog, hands/town_jobs |
| How long a fresh torch lasts | `constants.TORCH_TURNS` | world/dungeon, screens/dungeon_screen, quest/sim |
| A stat's most | `constants.STAT_MOST` | world/shrine, autoplay/policy, quest/from_game |
| Gold for one point at a shrine | `world/shrine.POINT` | world/shrine, quest/sim |
| The stats autoplay buys at shrines | `entities/stat_targets` | autoplay/policy, quest/from_game |
| Sosaria's map id and size | `constants.SOSARIA`, `SIZE` | hands/chart (and the hands through it), world/grounds, quest/costs, quest/fill, quest/planner, quest/sim, autoplay |
| Map ids | `assets.MAP_NAME_TO_ID` | quest/sim |
| Lord British's tile | its name, `lord_british`, in the game's data | hands/eyes, quest/fill |
| A shot's reach, and the hunt's range, link, legs and rim | `world/grounds` | hands/fire, hands/field_jobs |
| The most a shot hurts | `world/chests.c64_bomb_damage`, as `hands/fire.SHOT_MOST` | hands/fire (`kills`) |
| The hands' "under fire" answers | `hands/fire.UNDER_FIRE`, `UNSEEN_FIRE` | hands/go, hands/field_jobs, player (the `pinned` signal) |
| A need's own test | the need, in quest_tree.json. A way's entry that names only the need (`["food"]`) is that test | quest/tree, the planner |
| The order of weapons and armour | `entities/gear.BEST_WEAPONS`, `BEST_ARMORS` | hands/gear, quest/from_game, quest/sim |

Each value in quest_tree.json that is written once, such as a way's own
gate ("level 5") or a pub line's gold, has the tree as its home. Each value
in the planner (its rests and budgets) or in the sim's model of a game has
that file as its home.

## What belongs where

- **quest/**: the planner's side: needs, ways, costs, the book and the
  paper game's model. It never reads the game's maps or screens.
- **hands/**: what a player sees and the keys it presses: walking, shops,
  fights, shots in sight. It never chooses an errand.
- **player/**: the join of the two halves: views, orders and signals.
- **world/grounds.py**: what the cloth map shows of where to hunt and what
  a shot can reach.
- **quest/sim.py**: the paper game. It reads every game value from its
  home; only its model of chance is its own.
- **quest_tree.json**: the tree's choices: needs, ways, gates and lines. It
  writes a game value only by its name (`cure`, `bribe`, `top_level`,
  `starving`).
