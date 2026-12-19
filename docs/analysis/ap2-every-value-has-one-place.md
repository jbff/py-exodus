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
| The healer's prices: cure, heal, raise, recall | data/shops.json, via `entities/upkeep.healer_prices` | quest/view, quest/tree (bars cure, heal, raise, recall), hands/shops, quest/sim |
| What bringing a member back costs; the gold kept for the dead | `entities/upkeep.fee`, `kept_for_the_dead` | quest/view (kept, too_poor), hands/town_jobs, quest/sim |
| Prices by the piece: food, torch, key, gem, powder, dagger, cloth | data/shops.json, via `entities/upkeep.piece_prices` | quest/costs (price), and through it the planner and the sim |
| A guild's lots | data/shops.json, via `entities/upkeep.guild_lots` | hands/shops |
| The grocer's spare, and the rations asked for | `entities/upkeep.with_spare`, `rations_to_buy`; the percent is a need's spare in the tree | hands/town_jobs, quest/sim |
| How far short of full health a poisoned member may be | `entities/upkeep.POISON` | quest/view, hands/shops |
| The starving line | quest_tree.json "starving" | the tree's bars, Order.starving (hands), quest/sim |
| The near-death line | quest_tree.json "near_death" | the tree's bars, scripts/watch_ap2 |
| The fit line: the health a party heals up to before it hunts or raids, and once it was near death | quest_tree.json "fit" | the tree's bars (the packs of hunt, raid and raid_short, the fills of dying and dying_in_castle) |
| Food for a full party at the starving line | `quest/tree.load`: the bar "starving_all", starving × MAX_PARTY_MEMBERS | the tree's rations need |
| Members in a party | `constants.MAX_PARTY_MEMBERS` | entities/party, quest/tree |
| A spell's magic | `constants.Spell` | quest/tree (bars sanctu, alcort, surmandum, appar_unem, two_heals), hands/field_jobs, quest/sim |
| What the healing prayers heal, least and most | `combat/magic.SANCTU_HEAL`, `SANCTU_MANI_HEAL` | the spells, hands/field_jobs (the small heal), quest/sim |
| A bribe | `special_commands.BRIBE` | do_bribe, hands/town_jobs, quest/sim, quest/tree (bar bribe), autoplay/discovery |
| The top level | `constants.TOP_LEVEL` | entities/character, quest/tree (bar top_level), autoplay/planner |
| Max HP at a level | `entities/character.max_hp_at` | entities/character, autoplay/planner, examples/tier_odds, examples/fight_odds |
| The levels Lord British gives | `entities/character.Character` (meet_lord_british) | scripts/watch_hands |
| The most gold a member holds | `constants.MOST_GOLD` | entities/character, entities/party |
| The most food a member carries | `constants.MOST_FOOD` | screens/vendor_dialog, hands/town_jobs |
| How long a fresh torch lasts | `constants.TORCH_TURNS` | world/dungeon, screens/dungeon_screen, quest/sim |
| A stat's most | `constants.STAT_MOST` | world/shrine, autoplay/policy, quest/from_game |
| Gold for one point at a shrine | `world/shrine.POINT` | world/shrine, quest/sim |
| The stats autoplay buys at shrines | `entities/stat_targets.MELEE_STR`, `MELEE_DEX`, `SECOND_STR`, `SECOND_DEX`, `CASTER_DEX` | autoplay/policy, quest/from_game |
| Sosaria's map id and size | `constants.SOSARIA`, `SIZE` | hands/chart (and the hands through it), world/grounds, quest/costs, quest/fill, quest/planner, quest/sim, autoplay |
| The squares on screen | `constants.VIEWPORT_TILES` | hands/eyes |
| A dungeon's size and levels | `world/map.DungeonMap` (width, levels) | autoplay/dungeon_knowledge, quest/sim |
| Map ids | `assets.MAP_NAME_TO_ID` | quest/sim |
| Lord British's tile | its name, lord_british, in the game's data | hands/eyes, quest/fill |
| The hunt's range, link, legs and rim | `world/grounds.RANGE`, `LINK`, `LEGS`, `RIM` | hands/field_jobs |
| Who shoots, what stops a shot, how far it flies, from how far off the party it is fired (the screen), the roll and how often a shooter fires (half its turns) | `world/shots.SHOOTERS`, `BLOCKERS`, `SHOT_RANGE`, `SHOT_VIEW`, `ROLLS`, `FIRES` | screens/overworld (the game's shot), hands/fire (reach, kills, the reach cost), world/grounds, scripts/watch_ap2 |
| A monster's step toward the party, the monsters that keep to the sea, the ground the others walk | `world/monster_step.step`, `SEA_KINDS`, `LAND_TERRAIN`, `terrain_ok` | screens/overworld (the game's step), hands/fire (where a shooter will fire from) |
| What a hit takes from each member, roll by roll (8 to 85) | `world/shots.SURFACE_HITS`, from `world/chests.c64_bomb` (the game's bomb) | hands/fire (`SHOT_COST`) |
| The most a hit takes on Sosaria: a shot, or a chest's bomb | `world/shots.SURFACE_MOST`, the most of SURFACE_HITS | hands/fire (kills: may the party walk up to a shooter or a chest in sight), quest/from_game (bomb_proof: may a chest be opened by hand) |
| How well a member dodges a chest's trap | `world/chests.disarm_factor` | the game, hands/eyes (Member.disarm: who opens a chest by hand) |
| A chest's gold roll, and its trap odds: one in TRAPPED, of kind trap_kind (the bomb leaves no booty) | `world/chests.booty_gold`, `TRAPPED`, `TRAPS`, `BOMB`, `trap_kind` | the game (chest_booty, _chest_trap), entities/upkeep (chest_gold_spell, chest_gold_hand) |
| The gold a chest brings, expected: opened by the spell (45), all its booty; by hand (41), less the bomb's share | `entities/upkeep.chest_gold_spell`, `chest_gold_hand` | quest/tree (bars chest_gold_spell, what cast_open brings of gold, and chest_gold_hand, what open_by_hand brings) |
| The walk to a chest in sight, at most half the screen across | scripts/quest_costs.py `_CHEST_WALK`, VIEWPORT_TILES // 2 | quest_costs.json, the guessed steps of open_cast and open_hand |
| What a square in a shot's reach costs a walk | `hands/fire.SHOT_COST` | hands/route (and so hands/go, the hunt and the fight) |
| A need's own test | the need, in quest_tree.json. A way's entry that names only the need (["food"]) is that test | quest/tree, the planner |
| The order of weapons and armour | `entities/gear.BEST_WEAPONS`, `BEST_ARMORS` | hands/gear, quest/from_game, quest/sim |

tests/test_one_place.py reads this table. Each name in backquotes is defined
in its home only (the first one names the module; the ones after it in the
same row live there too). Any module-level number, or tuple of numbers,
in quest, hands, player, world/grounds or scripts/watch_* that has a listed
name or a listed value fails it, unless it is listed below. A number written
inside a function, or a value computed from others, is out of the test's
reach: there this table is the rule, and the reviewer checks it.

## Same number or name, different value

These equal a listed value's number or name by chance. Each means something else.

| number | where | what it is | what it is not |
|---|---|---|---|
| 2 | `hands/order.TRIES` | tries at what the game may refuse silently | the rim |
| 2 | `quest/sim.SHRINES_A_TRIP` | shrines a trip for stats visits | the rim |
| 3 | `quest/sim.TOP` | dungeon levels of "unsearched" | a shot's reach |
| 3 | `player/player.AGAIN` | times an errand is ordered again | a shot's reach |
| 4 | `quest/sim.PARTS` | looks at the party an outing | members in a party |
| 4 | `quest/sim.ALL_DOORS` | keys all four shrine doors take | members in a party |
| 10 | `hands/route._WARY` | steps a square to keep off counts for | a poisoned member's slack |
| 10 | `quest/view.SHARE_GAIN` | food an even share must bring the hungriest | a poisoned member's slack |
| 8 | `hands/go.PATIENCE` | turns to wait for someone in the way | the hunt's range |
| 16 | `autoplay/dungeon_knowledge.SIZE` | a dungeon's width (DungeonMap's) | Sosaria's size |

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
- **world/shots.py, world/monster_step.py**: the game's shot and the
  monsters' step, as pure facts the game and the hands both read.
- **quest/sim.py**: the paper game. It reads every game value from its
  home; only its model of chance is its own.
- **quest_tree.json**: the tree's choices: needs, ways, gates and lines. It
  writes a game value only by its name (`cure`, `bribe`, `top_level`,
  `starving`).
