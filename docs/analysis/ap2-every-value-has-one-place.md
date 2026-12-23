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
| The healer's prices: cure, heal, raise, recall | data/shops.json, via `entities/upkeep.healer_prices` | quest/tree (bars cure, heal, raise, recall), hands/shops, quest/sim |
| What bringing a member back costs; the gold kept for the dead | `entities/upkeep.fee`, `kept_for_the_dead` | quest/view (kept, too_poor), hands/town_jobs, quest/sim |
| Prices by the piece: food, torch, key, gem, powder, dagger, cloth | data/shops.json, via `entities/upkeep.piece_prices` | quest/costs (price), and through it the planner and the sim |
| The lines of the pubs and of the oracles, each at its price; and who sells them | data/shops.json, via `entities/upkeep.lines_sold`, `LINE_SELLERS`; which the party has heard, and so the next one's price, `quest/book.Book` (lines, next_line) | hands/talk_jobs, hands/shops, player/pen, quest/planner (the bar "line", Tree.packed), quest/sim |
| A guild's lots | data/shops.json, via `entities/upkeep.guild_lots` | hands/shops |
| The grocer's spare, and the rations asked for | `entities/upkeep.with_spare`, `spare_rations`, `rations_to_buy`, `spare_for_each` (one member's); the percent is a need's spare in the tree | hands/town_jobs, quest/sim (`_buy_food`, as the hands buy), quest/costs (`used`: what a party uses up till it holds what it bought, which the planner's bill and amount count) |
| The magic a heal packs for a percent: the HP a percent is, poison's share taken off, and the heals of average roll that `healing_spells` has the hands cast | `entities/upkeep.hp_at` (the inverse of the view's percent, with the poison's share), `combat/magic.PRAYER_HEALS` | quest/view (heal_magic), hands/shops (`hurt`, with the poison's share), hands/field_jobs (the rest's test of HP, `_RESTED`, which is `hurt`; it refuses anyone poisoned first), quest/sim (whom a healer or a spell heals, with it) |
| The grocer's bill: what is short and what is used up till it is bought, by the piece | `entities/upkeep.bill`; what is used up is the cost table's (quest/costs) | quest/planner (the price of a way that buys) |
| How far short of full health a poisoned member may be | `entities/upkeep.POISON` | quest/view, entities/upkeep (`hp_at`), and through it hands/shops |
| How fast the party eats: the turns a ration lasts on Sosaria (10 tenths, one a turn), and off Sosaria only every 4th turn counts | `entities/party.FOOD_TENTHS_PER_RATION`, `AGE_EVERY_OFF_SOSARIA` | entities/party (age_chars), entities/upkeep (`rations_eaten`: what an outing's steps eat), quest/tree (how long a rest off Sosaria is), hands/levels (step_cost), quest/sim (`_age`, `_eat`) |
| How fast the party heals at rest: a point of HP every 10th turn of aging | `entities/party.HEAL_EVERY` | entities/party (age_chars), quest/view (`rest_turns`: a rest's length, and so its food, budget and planner cost), quest/sim |
| The levels a member has earned and not yet got from Lord British | `entities/character.Character` (levels_due) | quest/from_game, and through the view the planner |
| The steps to Lord British a percent more of greatest HP is worth | quest_tree.json `rise_early` "gain_steps" | quest/planner |
| What one member lacks of a bar of their own ("this member has the food"): each eats and starves on what they hold | `entities/upkeep.lacking` | quest/view (`gap`, summed by `shortfall`), hands/town_jobs (the grocer buys it for each who is short) |
| Magic a member regains a turn of aging: two for a Druid, one for the rest | `entities/party.mana_a_tick` | entities/party (age_chars), quest/from_game (`Member.mp_a_turn`), quest/view (`rest_turns`), quest/sim (`_age`), scripts/costs_figures (what cast_heal waits for) |
| The food an outing packs: what its steps eat and the starving line, to come back over it; by a party under the line already, what the steps of a hunt eat | `quest/tree.STEPS`, `TRIP` (the bars "steps" and "trip" in quest_tree.json; Tree.packed makes them a number), from `entities/upkeep.rations_eaten` | the planner (the packs of hunt; of raid and raid_short) |
| The starving line | quest_tree.json "starving" | the tree's bars, Order.starving (hands), quest/sim |
| The near-death line | quest_tree.json "near_death" | the tree's bars (among them pay_heal_poor's "up_to": the healer of a party that saves for its dead serves only the nearly dead), scripts/watch_ap2 |
| The fit line: the health a party heals up to before it hunts or raids, and once it was near death | quest_tree.json "fit" | the tree's bars (the packs of hunt, raid and raid_short, the fills of dying and dying_held_in) |
| The fed line: the food each that ends starving | quest_tree.json "fed" | the tree's bars (the fills of starving and starving_held_in) |
| The depths: the level and the torches a trip into a dungeon's depths wants | quest_tree.json "depths_level", "depths_torches" | the tree's bars (touch_fire, touch_force, touch_snake, explore_depths) |
| The torches a trip to the top of a dungeon wants | quest_tree.json "top_torches" | the tree's bars (raid_short, explore_dungeon, touch_kings) |
| How many levels the top of a dungeon is (3) | quest_tree.json "top_levels" (Tree.top_levels) | the tree's ways raid_short and explore_dungeon (their "depth", which player/orders puts in the order and player/trips prices), quest/sim (the short raid, the exploration of the top). scripts/costs_recordings SHORT is not a reader: it is the old autoplay's words in its recordings, its own 3 |
| The levels a visit to a dungeon keeps to | a way's "depth" in quest_tree.json; with none, every level (`hands/order.Order` depth, from DungeonMap.levels) | player/orders (the order), hands/dungeon_jobs (the goals of a raid and an exploration, and their walk: `Walk.depth`), hands/go and hands/below (no ladder taken below it), player/trips |
| What a visit to a dungeon walks to, by job: the chests (raid), what is to be seen (explore_dungeon) | `hands/dungeon_jobs.VISITS` | hands/dungeon_jobs (the visit), player/trips (what a visit's trip is priced to) |
| The rest taken where the party stands, below ground too: the one for the chest spell's magic | quest_tree.json: the way rest_by_chest (does "rest_here") | player/orders (the order's job), hands/field_jobs (`rest_here`), quest/sim |
| How well a dungeon is known, for whoever keeps something worked out from it: a count that goes up when what a visit begins with is known better | `hands/levels.Levels` (changes) | player/trips |
| The levels as the next visit will find them | `hands/levels.Levels` (anew) | player/trips (a trip priced from outside) |
| What a trip below ground may cost: the traps and gremlins on the hands' way to its goals, by the risk rule; no end of gold where no goal has a way | `player/trips.Trips` (toll), `NO_WAY`; from `entities/risk.crossing` over `hands/below.spread` | the planner, through `quest/view.View` (trips): a way's cost and the choice of its spot (`Planner._risk`) |
| Whether the party is in a town or a castle: off Sosaria and Ambrosia, and not below ground | quest/view's measure "in_town" | the tree's need indoors (rest_town, rest_heal_town) |
| The most steps a fountain is walked to | quest_tree.json "fountain_near" | the tree's ways fountain and cure_fountain (near) |
| The share gain: the food an equal share must bring the hungriest for the food to be uneven | quest_tree.json "share_gain" | the tree's bars (uneven_food, shared), read by quest/view's measures |
| Food for a full party at the starving line | `quest/tree.load`: the bar "starving_all", starving × MAX_PARTY_MEMBERS | the tree's rations need |
| Members in a party | `constants.MAX_PARTY_MEMBERS` | entities/party, quest/tree, quest/sim, scripts/costs_figures (HEALED: a fountain heals every member) |
| A spell's magic, and who may cast it with what magic | `constants.Spell` (cost, castable_with) | quest/tree (bars sanctu, alcort, surmandum, appar_unem, two_heals), quest/from_game (can_heal and the like), quest/sim, scripts/costs_figures (cast_heal); the hands through hands/field_jobs `Prayer` (castable_by: the letters a member's class may cast, which hands/eyes reads from Spell.can_cast) |
| What the healing prayers heal, least and most | `combat/magic.SANCTU_HEAL`, `SANCTU_MANI_HEAL` | the spells; by spell in `PRAYER_HEALS`: quest/view (heal_magic), quest/sim, scripts/costs_figures (cast_heal: `_cast_heal`) |
| Which healing prayer is cast for how much is gone: the big one for who lacks more than the small one can give, else the small one | `combat/magic.healing_spells` | hands/field_jobs (SPELLS), quest/view (heal_magic), quest/sim (`_cast`), scripts/costs_figures (`_cast_heal`) |
| A bribe | `special_commands.BRIBE` | do_bribe, hands/town_jobs, quest/tree (bars bribe, two_bribes, six_bribes), autoplay/discovery |
| How often a party can count on stopping time: its powders, and the spell once | `entities/upkeep.time_stops` | quest/view (time_stops), hands/eyes (`Sight.time_stops`), and through it hands/town_jobs (the powders bought) |
| The top level | `constants.TOP_LEVEL` | entities/character, quest/tree (bar top_level), autoplay/planner |
| The level past which Lord British raises nobody without the Mark of Kings | `constants.MARK_LEVEL` | entities/character, quest/tree (bar mark_level: the eight gates at level 5), scripts/watch_ap2 (`--level`) |
| The experience a level takes | `constants.EXP_A_LEVEL` | entities/character, quest/tree (bar exp_a_level: experience's piece), scripts/costs_recordings |
| Max HP at a level | `entities/character.max_hp_at` | entities/character, autoplay/planner, examples/tier_odds, examples/fight_odds |
| The levels Lord British gives | `entities/character.Character` (meet_lord_british) | scripts/watch_hands |
| The most gold a member holds | `constants.MOST_GOLD` | entities/character, entities/party |
| The most food a member carries | `constants.MOST_FOOD` | screens/vendor_dialog, entities/upkeep (equal_share) |
| The most a stack of gear or supplies holds | `constants.MOST_ITEMS` | special_commands (add_item), screens/vendor_dialog |
| The places that are maps (where the hands give commands, and the planner is asked) | `hands/eyes.MAPS` | hands/command, player/player |
| How long a fresh torch lasts | `constants.TORCH_TURNS` | world/dungeon, screens/dungeon_screen, quest/sim |
| A stat's most | `constants.STAT_MOST` | world/shrine, autoplay/policy, entities/stat_targets |
| The most of each stat a race may have | `constants.Race` (max_str, max_dex, max_int, max_wis); by the stat's name: `constants.RACE_CAPS` | world/shrine, entities/stat_targets |
| Gold for one point at a shrine | `world/shrine.POINT` | world/shrine, hands/ambrosia_jobs, quest/sim, scripts/watch_ap2 |
| The most points a shrine sells at a time: its offering is one digit | `world/shrine.OFFERING_MOST` | hands/ambrosia_jobs, quest/sim (the game itself takes any one digit) |
| The stats autoplay buys at shrines | `entities/stat_targets.MELEE_STR`, `MELEE_DEX`, `SECOND_STR`, `SECOND_DEX`, `CASTER_DEX` | autoplay/policy, entities/stat_targets |
| Whether the cure is still to be learnt: nobody has ALCORT's magic, and somebody will once their stats are bought | `entities/stat_targets.cure_to_come` | quest/from_game (`View.done`, "cure_learnt": the tree's need of that name) |
| The points that bring the cure the soonest: whose, and of which stats | `entities/stat_targets.cure_points` | hands/eyes (Member.cure), and through it hands/ambrosia_jobs (the trip for the cure), quest/sim (`_cures`) |
| Who buys which stat, how far, how much they are short, and the order the shrines are visited in | `entities/stat_targets.targets`, `stats_short`, `BUYING_ORDER` | quest/from_game, quest/sim, hands/eyes, hands/ambrosia_jobs |
| How far a yell carries the party past the Great Earth Serpent | `constants.EVOCARE_ROWS` | screens/overworld, screens/town, hands/chart (`yells`), scripts/watch_castle |
| The Castle's machine: the Cards' order, their panels and letters | `screens/final.CARD_PANELS`, `PANEL_Y`, `CARD_LETTER_TO_NAME` | screens/final, hands/castle_jobs |
| Which Marks work for the party as it is (all have Force, the living Fire, one living the Snake's) | `world/tile_effects.all_members_mark_of_force`, `lava_is_safe`; the Snake's: `hands/eyes._working` | hands/eyes (`Sight.marks`), and through it hands/go, hands/gates (`way_over`), hands/route |
| Sosaria's map id; the size of Sosaria, a town and a castle | `constants.SOSARIA`, `SIZE` | hands/chart (and the hands through it), world/grounds, quest/costs, quest/fill, quest/planner, quest/sim, autoplay |
| Where a new party stands on Sosaria | `constants.START` | entities/party (its default square), examples/monster_heat, tests/test_grounds, scripts/quest_costs (`gates`: what is walked to from the start) |
| The squares on screen | `constants.VIEWPORT_TILES` | hands/eyes |
| A dungeon's size and levels | `world/map.DungeonMap` (width, height, levels) | hands/levels, hands/order (Order.depth: every level, when an order names none), hands/dungeon_jobs, autoplay/dungeon_knowledge, quest/sim |
| What a lit dungeon view shows: how far (`MAX_DEPTH`), which squares, and what each tile is drawn as | `world/dungeon.DungeonCamera`, `in_view`, `drawn_as` | hands/eyes (Sight.seen, underfoot), hands/levels (what is known against what is seen) |
| What a gem's plan tells apart | `ui/gem_view.dungeon_piece` | the gem's drawing, hands/eyes (Sight.plan; the rest is `hands/eyes.SOMETHING`) |
| What a red-hot rod takes from who touches it (50) | `world/dungeon.ROD_HURT` | world/dungeon (touch_mark), hands/dungeon_jobs (touch: nobody it would kill). The tree's touch_kings packs the fit line, which is over it for any member (max_hp_at(1) × fit / 100; tests/test_quest_tree checks it) |
| The food gremlins take (100) | `world/dungeon.GREMLINS_TAKE` | world/dungeon, hands/levels (step_cost), entities/risk (crossing: the food as the grocer sells it) |
| The way a party faces as it comes into a dungeon (east), and the square it comes in on (1, 1) | `world/dungeon.ENTRY_FACING`, `ENTRY_SQUARE` | world/dungeon (DungeonState), screens/dungeon_screen (the party as E leaves it), player/trips (where a trip from outside begins), quest/sim (where the paper party goes in; a town too, as its stand-in) |
| "INVALID MOVE!", the game's line for a step it refuses, anywhere | `c64_text.INVALID_MOVE` | world/dungeon (NO_STEP, a step into a wall), combat/arena, screens/overworld, world/tile_effects; through NO_STEP hands/levels (a wrong map, put right) |
| What the game says to K or D with no such ladder | `world/dungeon.NO_LADDER` | world/dungeon (its message), hands/levels (a wrong map, put right) |
| How badly a member lacks health, by a percent wanted; whether a member is poisoned, dead or in ashes | `hands/shops.hurt`, `poisoned`, `dead`, `ashes`, by need in `hands/shops.LACKS` | hands/shops (the healer), hands/field_jobs (the spells; `ashes`: a raising that can't be), hands/dungeon_jobs (who drinks at a fountain) |
| The line that tells what a dungeon square is: a trap, gremlins, a wind, a writing, the Time Lord, each kind of fountain | `world/dungeon.SAYS` | world/dungeon (its messages), hands/levels (the notes) |
| The dungeon tiles that are gone for the visit once stood on; the ladders K and D take; the doorways, where no turn is made | `world/dungeon.ONCE_TILES`, `LADDERS_UP`, `LADDERS_DOWN`, `DOORWAY_TILES` | world/dungeon, hands/levels |
| The bomb, by dungeon level: what it takes, roll by roll | `world/chests.bomb_hits`, from `c64_bomb` | world/shots (SURFACE_HITS is level 0's), hands/levels (a trap's cost on a route: its mean from each living member, by the first member's chance to fail the dodge), entities/risk (who the bomb of a chest or of a trap on that level may kill: `trap`, `crossing`) |
| What a step in a dungeon costs a route, in dungeon turns: a trap, gremlins; the squares that cost more than a step | `hands/levels.Levels` (step_cost), `DANGERS` | hands/below (the dungeon route), player/trips (what a trip crosses) |
| How long the way below ground is, for the planner: the turns of the hands' own route | `player/trips.Trips` (below, from hands/below) | View.below, read by the planner's walk (quest/costs `travel`). quest_costs.json "travel" "level" is the guess where no way is known: the paper game, and a dungeon not yet seen |
| What a hit point the party may expect to lose counts for on a route, in steps | `entities/risk.STEPS_A_HIT_POINT` | hands/fire (`SHOT_COST`), hands/levels (a trap's cost), player/trips |
| The chance that a trap is not dodged | `entities/risk.undodged`, from `world/chests.ROLLS` | entities/risk (a chest's trap), hands/levels (a dungeon's trap) |
| What a strange wind costs a route: turns, once for each stretch of wind entered (8) | `hands/below.WIND` | hands/below |
| The level K leaves a dungeon's top level for: Sosaria | `hands/below.ABOVE` | hands/below (the way out as a goal), hands/go |
| The dungeon keys that step and those that take a ladder | `hands/levels.STEP_KEYS`, `LADDER_KEYS` | hands/levels (which square a refusal was about), hands/below (the route's steps) |
| Map ids | `assets.MAP_NAME_TO_ID` | quest/sim, quest/view (HOLDS: the places a party can't just walk out of; the dungeons, Ambrosia), quest/fill (the castle, Dawn, Yew, the Time Lord's dungeon), scripts/costs_recordings |
| Lord British's tile | its name, lord_british, in the game's data | hands/eyes, quest/fill |
| The hunting circuits: their waypoints, the towns near, and which is the default (the first) | `world/grounds.circuits`, read from assets/data/hunting_circuits.json; chosen with examples/monster_heat.py | quest/fill (the "ground" spots every game's book begins with, one a circuit at its first waypoint, and so the planner, which picks one), hands/field_jobs (the hunt walks the one its spot names), examples/monster_heat (its table) |
| Who shoots, what stops a shot, how far it flies, from how far off the party it is fired (the screen), and how often a shooter fires (half its turns) | `world/shots.SHOOTERS`, `BLOCKERS`, `SHOT_RANGE`, `SHOT_VIEW`, `FIRES` | screens/overworld (the game's shot), hands/fire (reach, the reach cost), entities/risk (the shots' toll), world/grounds |
| The game's roll of a byte, 0-255 | `world/chests.ROLLS` | world/chests (its dice), world/shots, hands/fire, entities/upkeep (a chest's gold), entities/risk |
| A monster's step toward the party, the monsters that keep to the sea, the ground the others walk | `world/monster_step.step`, `SEA_KINDS`, `LAND_TERRAIN`, `terrain_ok` | screens/overworld (the game's step), hands/fire (where a shooter will fire from), hands/eyes (MONSTERS: those of the sea) |
| What a hit takes from each member, roll by roll (8 to 85) | `world/shots.SURFACE_HITS`, from `world/chests.c64_bomb` (the game's bomb) | hands/fire (`SHOT_COST`), entities/risk (who a shot or a bomb may kill) |
| The most a hit takes on Sosaria: a shot, or a chest's bomb | `world/shots.SURFACE_MOST`, the most of SURFACE_HITS | entities/risk (over it no hit kills: the sums of shots are worked out only where they may) |
| How well a member dodges a chest's trap | `world/chests.disarm_factor` | the game, hands/eyes (Member.disarm: who opens a chest by hand, `hands/field_jobs.opener_of`), player/view (the trap's toll for that opener) |
| A chest's gold roll, and its trap odds: one in TRAPPED, of kind trap_kind (the bomb leaves no booty), and what the acid takes, roll by roll | `world/chests.booty_gold`, `TRAPPED`, `TRAPS`, `TRAP_ACID`, `TRAP_POISON`, `BOMB`, `TRAP_GAS`, `trap_kind`, `trap_odds`, `acid` | the game (chest_booty, _chest_trap), entities/upkeep (chest_gold_spell, chest_gold_hand: `trap_odds`), entities/risk (the trap's toll: `trap_odds`) |
| The risk rule: what a danger may cost, in gold (each thing it may do, by its chance: a raising for a death, a cure for a poisoning, the game for a wipe), and that it is worth taking for what brings more gold | `entities/risk.shots`, `trap`, `crossing`, `worth`, `sure` | hands/fire (`toll`: a walk's shots), hands/field_jobs (the hunt's walk to prey), player/view (the tolls of the chest in sight, its trap by the level it lies on), player/trips (what a trip below ground crosses), quest/view (`worth`, and `unmet`: what a danger costs if nothing is done), and through it quest/planner (a way's `risks`, against the gold it brings, or in an emergency that needs that gold against the emergency unmet) |
| What a walk up to prey is worth: the chest a fight leaves | quest_tree.json: a hunt's "prey" (the bar "chest_gold_spell", `entities/upkeep.chest_gold_spell`) | player/orders (Order.prey), hands/field_jobs (the hunt) |
| What a lost game counts for: so many raisings | `entities/risk.LOST_IN_RAISINGS`, in gold `lost_game` | entities/risk, quest/tree (bar lost_game: what a hunt near death stakes) |
| What a last resort puts at risk whatever its trip may cost | a way's "stakes" in quest_tree.json ("lost_game"; "heal" for a sale) | quest/planner (the way's price, and whether the danger is worth it: `worth`) |
| Where a cast may be taken in a shot's reach: back in the town at whose gate the party stands, else a step out; a rest only by a step out | quest_tree.json: the needs in_shelter and out_of_reach, and the way go_back_in | the planner, hands/field_jobs (`go_back_in`, `step_out`) |
| What the party can notice, and the dangers in sight a way may name as its risks | `quest/view.SIGNALS`, `TOLLS` | quest/tree (a way's `risks`), player/view (which fills View.signals and View.tolls by these names), quest/view (`worth`) |
| The gold a chest brings, expected: opened by the spell (45), all its booty; by hand (41), less the bomb's share | `entities/upkeep.chest_gold_spell`, `chest_gold_hand` | quest/tree (bars chest_gold_spell, what cast_open brings of gold, and chest_gold_hand, what open_by_hand brings) |
| The walk to a chest in sight, at most half the screen across | scripts/costs_figures.py `_CHEST_WALK`, VIEWPORT_TILES // 2 | quest_costs.json, the guessed steps of open_cast and open_hand |
| What a square by the whirlpool costs a ship's way: more than any way round it, less than a door | `hands/route._WHIRL` | hands/route |
| The keys that change the craft, B and X, and what a change costs a way (a step) | `hands/route.CHANGES`, `hands/route.find` | hands/route, hands/go, hands/sea (`by_pirate`) |
| Where an empty ship lies, as far as the party knows | `quest/book.Book` (its ships), written by `hands/sea.note` | hands/hands (Go's ships), hands/sea (`has_ship`) |
| Where Ambrosia's pirates lie as the party arrives | the game's own map, read by `quest/fill` into the Book's spots of the kind "pirate" | quest/book (`pirates`, until the visit has moved them) |
| Where a pirate a ship may be won from is, as far as the party knows | `quest/book.Book` (its pirates), written by `hands/sea.note_pirates`; forgotten back on Sosaria, with the ships of elsewhere (`hands/sea.note`) | hands/hands (Go's pirates) |
| What a way by a pirate's ship costs beyond its steps: more than any way without | `hands/route.PIRATE` | hands/route (`price`), hands/sea (`by_pirate`) |
| Whether the party has a ship: aboard, or one it can walk to and step onto | `hands/sea.has_ship` | player/view (View.ship) |
| The heading a ship can't sail in | `entities/party.headwind` | screens/overworld (the game's step), hands/eyes (Sight.wind) |
| What a square in a shot's reach costs a walk | `hands/fire.SHOT_COST`, at `entities/risk.STEPS_A_HIT_POINT` | hands/route (and so hands/go, the hunt and the fight) |
| What a trip below ground costs as Autoplay 2.0 makes it: the Marks, the short raid, lighting a torch, a fountain, leaving (steps, for a rod and a fountain those beyond the way in, and for the two visits what they bring) | scripts/costs_below.py `BELOW` (keys mark_kings, mark, raid_short, light_torch, fountain, leave), each row saying where it was measured (real games, the dungeon day's party, the day's trials) | quest_costs.json (the rows marked "from": "ap2 games", "ap2 rig", "ap2 rods", "ap2 trials"; `quest_costs.py --below` puts them in), costs_figures.py's ESTIMATES for the same keys |
| What exploring the depths costs: nobody has measured it, so it is what the old autoplay's whole trips to their rods cost, a guess | `scripts/costs_below.GUESS` | quest_costs.json "explore_depths" (`quest_costs.py --below`), costs_figures.py's ESTIMATES |
| What the long visits cost: behind a town's locked doors, and Dawn | `scripts/costs_towns.LONG_VISITS` | quest_costs.json "talk_locked" and "dawn" (`quest_costs.py --below`) |
| The most errands a game on paper may take | `quest/sim.MOST_ERRANDS` | sim.play, scripts/quest_paper, tests/test_quest_sim |
| The cost table's level bands, and the band a level is in | quest_costs.json "bands"; `quest/costs.band` | quest/costs (Costs.uppers, Costs._band), scripts/opening_figures (TOP, the first band's top; the rows below ground by band), scripts/costs_recordings (band_of); scripts/costs_recordings BANDS writes the file |
| The cost table's keys for a visit to a town and for a party already in the town (its counter alone), and when the counter alone is what it costs | `quest/costs.VISIT`, `HERE` ("town", "here", the keys in quest_costs.json), `at_the_counter` | quest/costs (`used`), quest/planner (`_steps`), tests/test_quest_costs |
| A need's own test | the need, in quest_tree.json. A way's entry that names only the need (["food"]) is that test | quest/tree, the planner |
| Who uses which piece, and which gift helps most | `entities/gear.best_held`, `gift`, `settled` | hands/gear (best_of, hand_on), quest/from_game (kitted, spares and buys), quest/sim (`_ready`) |
| The order of weapons and armour | `entities/gear.BEST_WEAPONS`, `BEST_ARMORS` | hands/gear, quest/from_game, quest/sim |
| The smiths' kinds of gear ("weapons", "armour"), and by kind its pieces, their order, what the smiths deal in and its class in data/shops.json | `entities/gear.SMITH_KINDS`, `SMITH_GEAR` | quest/view, quest/from_game, hands/shops (deals_in), hands/gear, quest/sim |
| The order of the Marks in a Character | `entities/character.MARK_SLOTS` | world/dungeon (touch_mark), ui/party_panel (MARKS), hands/eyes (Member.marks), quest/fill (the rods), quest/view (MARKS, their names), quest/from_game, quest/sim |
| The dungeons' maps | `quest/view.DUNGEONS`, from assets.MAP_NAME_TO_ID | quest/view, quest/fill, quest/sim, scripts/quest_costs, scripts/costs_recordings |
| Ambrosia's shrines, where each card is searched for, by the order a Character holds the cards | `special_commands.CARD_SQUARES`; the order: `entities/character.CARD_SLOTS` | do_search, quest/fill (the shrines), hands/ambrosia_jobs, hands/eyes (Member.cards), quest/from_game (the cards a party holds) |
| Where the Exotics are dug up | `special_commands.DIGS`; which is whose, by `quest/view.EXOTIC_KINDS`: `quest/book.DIG_SITES` | do_dig, quest/book (the kinds of spot), quest/fill, quest/sim |
| What the walk to a place costs beyond the squares: the sea, a level below ground, a fight there, the search for the whirlpool | quest_costs.json "travel" | quest/costs (Costs.sea, per_level, fight_hp, whirlpool: the price of a trip, and the food it packs); scripts/costs_figures.TRAVEL reads them from the table and `quest_costs.py` writes them back |
| How often a hunt leaves a ship | scripts/costs_ships.py (`TURNS`, `BOARDED`: 48 real games) | quest_costs.json, the outcomes' column "ship" (`quest_costs.py --below` puts it in); quest/planner (the need "ship" is counted by it), quest/sim (`_hunt`) |
| A way closed on purpose, whatever the party has | `quest/tree.NOWHERE` (as a way's near) | player/orders (the ways the hands have no job for) |
| The square of Yew the prayer is answered on (the Circle of Light) | `special_commands.PRAY_SQUARE` | do_pray, quest/fill (the circle) |
| Where the whirlpool starts | `world/whirlpool.Whirlpool` (x, y) | the game, quest/fill (the whirlpool), and through it scripts/quest_costs (Ambrosia's gate) |
| The loop the hands sail to find the whirlpool: eight waypoints on the west edge (x = 2) and the south edge (y = 62) | `world/grounds.WHIRLPOOL_LOOP` (not one of the hunting circuits) | hands/sea_jobs (`to_the_whirlpool`, which walks it by field_jobs `leg_of`, as the hunt walks its circuit) |
| Where the whirlpool leaves the party on Ambrosia | `screens/overworld.AMBROSIA_LANDING` | screens/overworld, quest/sim |
| The silver snake's tiles; the squares EVOCARE crosses from are beside them | `screens/overworld.SNAKE_NORTH`, `SNAKE_SOUTH` | screens/overworld and screens/town (the yell), hands/chart (`yells`), quest/fill (`_serpent`, found on Sosaria's tiles) |
| Where each map opens on Sosaria, and whether by sea (ship or moongate only) | data/maps.json (Sosaria's portals: x, y, and start_x, start_y where a map is entered) and the whirlpool's start for Ambrosia. quest_costs.json "gates" is a generated copy, written by scripts/quest_costs.py `gates`, because quest/costs may not read the game's maps (tests/test_quest_wall); tests/test_quest_costs checks it against the maps | the portals: quest/fill (the book's gates), hands/chart (ways_in, leads_to), quest/sim (the Castle of Death's door); the copy: quest/costs (`Costs.gates`, travel), quest/sim (its gates, and what is by sea) |
| Of the places reached by sea, those a moongate leads to | `quest/sim.BY_GATE` (the clue survey) | quest/sim (passable) |
| What starving and poison take from a member | `entities/party.STARVING_HURT`, `POISON_HURT` | entities/party (age_chars), quest/sim (`_age`) |
| The chance SURMANDUM raises the dead (else ashes) | `combat/magic.SURMANDUM_TAKES` | the spell, quest/sim (`_cast`) |
| The healer's sacraments' numbers; the guild's keys (each name's first letter) | `screens/vendor_dialog.HealerVendorDialog` (NUMBERS), `GuildVendorDialog` (LIST_NAMES) | the shops, hands/shops (SERVICES, SUPPLIES) |
| The level the cost table counts: the second-lowest living member's | `quest/costs.level_of` | quest/planner, quest/sim, scripts/costs_recordings, scripts/ap2_records |
| The short way round Sosaria | `constants.sosaria_offset`, `sosaria_steps` | world/grounds (the nearest circuit), quest/costs (travel), quest/sim (`_toward`), hands/sea_jobs (the nearest waypoint), hands/gates (`note`: who was carried off) |
| A member's status in words: "good", "poisoned", "dead", "ashes" | `entities/upkeep.STATUS_WORDS` | hands/eyes (Member.status), quest/view (`_status`), entities/upkeep (`fee`) |
| The kinds of spot the book keeps | `quest/book.SPOT_KINDS`, `GROUND`, `TOWN` | quest/tree_check, quest/sim, quest/fill (SPOT_KINDS); quest/fill, quest/planner, player/player (GROUND); quest/planner (TOWN) |
| What the hands can do, and so what is closed to the planner | `hands/jobs.JOBS` | player/orders (`opened`: every way whose routine has no job), hands/jobs |
| No light lasts on a strange wind | `hands/levels.Levels` (windy) | hands/dungeon_jobs (ignite, where a level is looked at from), hands/below (the price of a step onto one), player/view (dark) |
| The party's keys and its gold, the dead's included; the phase the two moons show | `hands/eyes.Sight` (keys, gold, phase) | the hands' jobs, hands/go, hands/gates, player/view, player/trips |
| The towns' maps | data/maps.json (map type "city") | hands/chart (`_holds`), quest/sim (who can be spoken to, but in the Castle of Death and Dawn). tests/test_hands_route TOWNS (less Ambrosia). scripts/costs_recordings TOWNS takes the range of map ids from Lord British's castle to Fawn instead (left for round B: the two sets differ by Ambrosia) |
| What a heal brings in the cost table, and the steps of casting it | scripts/costs_figures.py `_cast_heal`, `HEALED`, from the game's spells, `mana_a_tick` and MAX_PARTY_MEMBERS; the healer it assumes (`_HEALER`) is the script's own | quest_costs.json (healed; cast_heal's steps) |
| The paper game's guesses | the odds the cost script writes: quest_costs.json "paper" (scripts/costs_figures PAPER); the rest of the model (the walk's length, the bad hurt, Dawn's wizard's share, the castle's blow, the raised member's HP and the like): literals in quest/sim.py, named in its docstring | quest/sim |
| An equal share of the food | `entities/upkeep.equal_share` (whole rations, no more than MOST_FOOD) | hands/town_jobs (the sharing out, and who may be raised), quest/view (share_would_bring), quest/sim (shared_out, _feed_dead) |

tests/test_one_place.py reads this table. Each name in backquotes is defined
in its home only (the first one names the module; the ones after it in the
same row live there too). Any module-level number, or tuple of numbers or
of words, in py_exodus (the old autoplay left out), scripts or tests that
has a listed name or a listed value fails it, unless it is listed below; and
so does a tuple of words written in two places. A number written inside a
function, or a value computed from others, is out of the test's reach:
there this table is the rule, and the reviewer checks it.

## Same number or name, different value

These equal a listed value's number or name by chance. Each means something else.

| number | where | what it is | what it is not |
|---|---|---|---|
| 1 | `audio.SONG_SOSARIA`, `hangwatch._REARM_EVERY`, `screens/final.FADE_OUT_TICKS`, `ui/gem_view.PIECE_SECRET_DOOR`, `scripts/watch_hands.CASTLE`, `tests/test_discovery_prisoners.LB_CASTLE`, `tests/test_one_place.YES` | a song; seconds; ticks; a gem view piece; a map's id (twice); a bar that is a yes | the steps a hit point counts for on a route |
| 8 | `audio.SONG_LORD_BRITISH`, `screens/quickref._SPELL_ROWS`, `title_dissolve.STRIP`, `world/realtime.WIND_CTR_RESET`, `tests/test_hands_go.A_FEW`, `tests/test_sight.MOUNTAINS` | a song; rows; a strip of the title's dissolve; the clock of Sosaria's wind; a few turns; a tile | a strange wind's cost on a route |
| 2 | `hands/order.TRIES` | tries at what the game may refuse silently | a chest's trap odds |
| 2 | `hands/pursuit.NEAR` | squares off at which a guard who hunts the party has time stopped | a chest's trap odds |
| 1000 | `hands/pursuit._FIGHT` | steps a fight that can't be kept out of counts for on the way out of a town | what a square by the whirlpool costs |
| half of it | `hands/pursuit._STOOD_ON` | steps a square on which someone stands counts for there: round him while there is any way, else through him once he moves | - |
| 2 | `title_dissolve.SOLID_PASSES` | the solid passes that end the title's dissolve | a chest's trap odds |
| 60 | `title_dissolve.ROW_HEAD` | cycles each row of the title's dissolve costs before and after its strips | the second stat target's dexterity |
| 4 | `quest/sim.PARTS` | looks at the party an outing | members in a party |
| 4 | `quest/sim.ALL_DOORS` | keys all four shrine doors take | members in a party |
| 4 | `entities/party.AGE_EVERY_OFF_SOSARIA` | turns off Sosaria to one of eating, healing and starving | members in a party |
| 4 | `player/pen._CIRCLE` | those who stand round the Circle of Light | members in a party; turns off Sosaria to one of eating |
| 2, 8 | `ui/minimap.CELL`, `DUNGEON_CELL` | pixels a square of the mini-map | a chest's trap odds; what a wind counts for on a route |
| - | `tests/test_autoplay_fawn_pace.PIRATE` | a square where a test's pirate lies | what a pirate's ship counts for on a route |
| - | `quest/view.CARDS` | the Cards in the order the paper game's dice are thrown for them: another order plays another game from the same seed | the order a Character holds them (`CARD_SLOTS`); the names are the same four |
| - | `ui/minimap.HERE` | the colour of the party on the mini-map | the planner's length of a way to where it stands |
| - | `ui/text_log.STEPS` | the commands the log counts as steps | the tree's |
| - | `tests/test_ui_layout.SIZE` | a window, in pixels | Sosaria's size |
| 12 | `ui/party_panel.SPREAD_MAX` | the most the party panel's rows are spread by | the row of the Castle's panels |
| 8, 9,000 | `scripts/watch_ambrosia.KEYS`, `GOLD` | what the trial party holds | what a wind counts for on a route; the paper game's most errands |
| 9 | `scripts/watch_ambrosia.LEVEL`, `tests/test_discovery_prisoners.MONTOR_WEST` | the trial party's level; a map's id | the points a shrine sells at a time |
| 8 | `constants.MOON_FACES` | faces of each moon, and moongates | what a wind counts for on a route |
| 4 | `world/moons.TURNS_PER_PHASE` | turns a moon keeps its phase | members in a party; the turns of eating off Sosaria |
| 3 | `world/shots.CANNON_RANGE` | squares the party's own shot flies | how far a pirate's or dragon's does |
| 10 | `hands/route._WARY` | steps a square to keep off counts for | a poisoned member's slack |
| 16 | `autoplay/dungeon_knowledge.SIZE` | a dungeon's width (DungeonMap's) | Sosaria's size |
| 0 | `audio.SONG_SILENCE`, `ui/gem_view.PIECE_DOOR` | a song's number; a piece of the gem view | Sosaria's map id |
| 2 | `audio.SONG_TOWNS`, `combat/auto_combat.LAG_LEVELS`, `screens/final.FADE_IN_TICKS`, `ui/gem_view.PIECE_WALL`, `tests/test_sight.GRASS`, `tests/test_autoplay_card_holder_and_horse_battle.CLERIC` | a song; levels of lag; ticks; a gem view piece; a tile; a member's place | a chest's trap odds |
| 3 | `audio.SONG_CASTLES`, `constants.SCALE`, `ui/gem_view.PIECE_LADDER_BOTH`, `scripts/render_sid_music.ONE_SHOT_TAIL` | a song; the window's scale; a gem view piece; seconds of sound | a shot's reach |
| 4 | `audio.SONG_DUNGEON`, `quest/planner.BUDGET_TIMES`, `ui/gem_view.PIECE_LADDER_UP`, `world/realtime.WHIRL_CTR_RESET` | a song; an errand's budget, in estimates; a gem view piece; the whirlpool's clock | members in a party |
| 5 | `audio.SONG_COMBAT`, `screens/final.CARD_FLICKERS`, `screens/roster_screen.CREATION_MIN_STAT`, `ui/gem_view.PIECE_LADDER_DOWN` | a song; flickers; a new member's least stat; a gem view piece | the Mark of Kings' level |
| 10 | `audio.SONG_SHRINE`, `combat/resolver.DUNGEON_HIT_BONUS`, `entities/risk.LOST_IN_RAISINGS`, `quest/planner.ASIDE_TIMES`, `screens/final.FLASH_TICKS`, `ui/roster_view.VISIBLE_ROWS`, `scripts/costs_figures.MIN_SAMPLES` | a song; a to-hit bonus; a lost game, in raisings; how long a failed way is set aside, in estimates; ticks; rows; samples | a poisoned member's slack |
| 11 | `audio.SONG_AMBROSIA`, `constants.COMBAT_WIDTH`, `COMBAT_HEIGHT` | a song; the fight's arena | the squares on screen |
| 25 | `screens/roster_screen.CREATION_MAX_STAT` | a new member's most stat | the top level |
| 50 | `combat/auto_combat.NEARLY_DEAD_HP`, `screens/roster_screen.CREATION_MAX_POINTS` | the health under which auto-combat takes a member for nearly dead; the points a new member's stats share | what a rod takes |
| 60 | `tests/test_autoplay_fawn_pace._FRAMES_PER_STEP` | frames a step | a second stat's dexterity |
| 100 | `ui/party_panel.FOOD_LOW_BELOW`, `world/dungeon.GREMLINS_TAKE` | food the panel shows as low; the food gremlins take | a bribe |
| 0.75 | `speaker.GAIN` | the speaker's output gain | the chance SURMANDUM raises the dead |
| 500 | `quest/planner.ASIDE_GOLD` | more gold that brings back a way set aside | a raising's price |

## Same bar in the tree

A number the tree writes as the same bar in two or more nodes is one value,
and a line at the tree's top (tree.LINES), unless it is listed here. A bar
of 1 is "at least one", a yes, and no line.

| bar | nodes | what each is |
|---|---|---|
| `level` 3 | `explore`, `explore_dungeon` | a party strong enough to roam Sosaria, and one strong enough for a dungeon's top |

Each value in quest_tree.json that is written once, such as a way's own
gate ("level 12" for Dawn) or a pub line's gold, has the tree as its home. Each value
in the planner (how long a failed way is set aside, and its budgets) or in the sim's model of a game has
that file as its home.

## What belongs where

- **quest/**: the planner's side: needs, ways, costs, the book and the
  paper game's model. It never reads the game's maps or screens.
- **hands/**: what a player sees and the keys it presses: walking, shops,
  fights, shots in sight. It never chooses an errand.
- **player/**: the join of the two halves: views, orders and signals.
- **world/grounds.py**: the hunting circuits, read from their data, and what
  a shot can reach.
- **entities/risk.py**: the risk rule, for the planner and the hands alike:
  what a danger may cost by the game's odds, and when it is worth it.
- **world/shots.py, world/monster_step.py**: the game's shot and the
  monsters' step, as pure facts the game and the hands both read.
- **quest/sim.py**: the paper game. It reads every game value from its
  home; only its model of chance is its own.
- **quest_tree.json**: the tree's choices: needs, ways, gates and lines. It
  writes a game value only by its name (`cure`, `bribe`, `top_level`,
  `starving`).
