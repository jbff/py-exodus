# The key interface of py-exodus, for a new key-pressing layer

Read from `master` at 82691f5. Paths are under `py_exodus/` unless they start with `tests/` or `assets/`.
"Checked" means I drove the real state machine headless and saw it. Anything not marked so is read from the code.
`quest_tree.json` is not on `master`; section 6 uses the copy on `autoplay-2`.
The old autoplay's controller, planner, discovery, dungeon_raid and subgoal files were not opened.

## 1. Screens

### How a key gets in

- A key is a pygame `KEYDOWN` event handed to `StateMachine.handle_event` (state_machine.py:125-179), which gives it to the top of `screen_stack` (state_machine.py:30, 66-70). There is no queue: a key is acted on at once or swallowed.
- The event needs `unicode` as well as `key`. Prompts read `event.unicode` (ui/text_log.py:569-572); commands read `event.key`. tests/play_driver.py:198-212 is a working example.
- The live program calls events, then autoplay, then `state_machine.update(dt)`, once a frame (__main__.py:238-291). The headless batch does the last two at 1/60 s (autoplay/batch.py:189-204).
- Screens change inside `handle_event` or `update` (state_machine.py:196-216), so read `current_screen` afresh before every key.

Keys the hands must never press:

| Key | Why |
|---|---|
| Q on Sosaria | writes the save (screens/overworld.py:2661-2691) |
| F10 | cheat menu (overworld.py:616, dungeon_screen.py:228, combat_screen.py:303) |
| F1, F3, F4, F5 | push the Book, the cards or the notebook (state_machine.py:138-176) |
| F8, F9 | autoplay switches, caught in __main__.py:251-260 before the state machine |
| Tab, F2 | auto-combat (combat_screen.py:258-262; __main__.py:261-273 outside a fight) |
| V | sound or music, and spends a turn (overworld.py:1169; dungeon_screen.py:791) |

### Reading what is on screen

| Wanted | Attribute |
|---|---|
| Current screen | `manager.current_screen` (state_machine.py:66) |
| Prompt open | `screen.text_log.is_waiting_for_input` (ui/text_log.py:181) |
| Its words | `text_log.current_prompt` (:182) |
| Its identity | `text_log.prompt_tag` (:186); set only by shops (vendor_dialog.py:155) |
| One key, or typed and Return | `text_log.single_char` (:188) |
| Typed so far | `text_log.input_buffer` (:187) |
| Messages since a moment | `shared_history(party)`: `.total` as a mark, `.since(mark)` (text_log.py:130-154). One history is shared by all screens |
| Ztats up | `stats_panel.inspect_index is not None` (overworld.py:595) |
| Gem or Vieda view up | `gem_view_active` (overworld.py:334; dungeon_screen.py:585-597) |
| Shrine open | `shrine_member is not None` (overworld.py:363), as well as its prompt |
| Time Lord picture | `_picture == "timelord"` (dungeon_screen.py:213) |
| Cannon shot playing | `cannon_fx_playing` (overworld.py:1594) |
| Fight playback | `_anim_stage is not None` (combat_screen.py:166) |
| Won fight closing | `victory_exit_pending` (combat_screen.py:888) |
| Final screen stage | `phase` (final.py:224 on) |

### Prompt rules

- A single-character prompt takes the first printable character (text_log.py:427-433). A typed one needs Return (:562); Backspace works (:565).
- Esc cancels and runs only `on_cancel`, never the answer (:481-497). On the surface and in towns the letter's turn still passes (checked: A then Esc, moves went up by one).
- Arrows answer only prompts whose words contain "dir", "n,s,e,w", "where", "attack-" or "look-" (:530-548). The letters n, s, e, w work there too. In any other prompt Up and Down only scroll (:549-552).
- Return on an empty typed prompt submits "", except the yell word, which keeps asking (:452; overworld.py:1202; checked).

### The screens

| Screen | In | Out | Keys |
|---|---|---|---|
| `StartScreen` | program start; a wipe with autoplay off (base.py:118-185) | 1 or J resumes the save; 2, M or N opens the roster; Up, Down and Return also work (start.py:91-120) | No `text_log` (checked) |
| `RosterScreen` | from Start (start.py:301-338) | its own menus and prompts | A batch skips it and builds a party (batch.py:58-93) |
| `OverworldScreen` | Sosaria is `map_id` 0, Ambrosia is 13, the same object (overworld.py:314) | E, a whirlpool, a fight | Section 2 |
| `TownScreen` | E on a town or castle (portal_entry.py:171-184) | walking off the edge (town.py:461-535) | Section 2 |
| `DungeonScreen` | E on a dungeon (portal_entry.py:150-162) | K on the top ladder, Sequitu, or Sur Acron or Rec Su on level 1 (dungeon_screen.py:664, 801; combat/magic.py:753-785) | Section 2 |
| `CombatScreen` | pushed by the other three | closes itself after a win (combat_screen.py:892-913) | Below |
| `FinalScreen` | each card inserted (final.py:154-221) | back to the castle by itself, or to the title after the fourth card | No `text_log` (checked) |

A town or dungeon is pushed over the surface screen, and `party.x, party.y` stay at the entrance.

### Fight keys (combat_screen.py:366-394)

- Arrows move the active member; Space passes; A then a direction attacks; C casts; N negates; R readies; W wears; Z shows Ztats and then passes when closed (:340-352, 266-276).
- The active member is `arena.active_party_member_idx` (arena.py:303). Squares are `arena.player_positions` and each `arena.monsters[i].x, .y, .hp` (arena.py:283, 299).
- Other letters beep and cost nothing (:390-394). A blocked step says "INVALID MOVE!" and spends the member's turn (arena.py:542-563, 500-501); stepping off the board is blocked without a word (:538-540). There is no fleeing.
- C asks no caster. "M.P. TOO LOW!" and "NOT A MAGE!" keep the turn; a spell barred in battle costs the MP and the turn (combat_screen.py:435-482).
- A successful R or W spends the turn; a refused one does not (:535-569).
- Auto-combat can fight the whole battle: `screen.auto_combat = True` (:171, 862-885), or `manager.auto_combat_enabled` before the fight (:205-211). Checked: a fight ran to its end with no keys.

### When a key is ignored or swallowed

- Fight playback: the key only skips the playback (combat_screen.py:278-283; checked). Wait until `_anim_stage` is None, or press and expect nothing.
- A won fight ignores keys until it closes: 3.74 s, or one autoplay step (combat_screen.py:84, 313-321, 902-906).
- Ztats, gem view: any key closes it and does nothing else (overworld.py:587-600; dungeon_screen.py:199-209).
- Time Lord picture: swallows one key when autoplay is off (dungeon_screen.py:211-216, 369-388; checked).
- Cannon shot: keys swallowed unless autoplay is on (overworld.py:580-583).
- Card flicker on the final screen: all keys swallowed for about 2.5 s (final.py:224 on; checked).

### Real time

- With autoplay off, waiting passes the turn: about 4.7 s on the surface and in towns (world/realtime.py; overworld.py:2717-2746), 17.1 s in a dungeon (dungeon_screen.py:821-847), 3.8 s in a fight (combat_screen.py:919-951). All were checked.
- With `manager.autoplay_enabled` True none of that happens (realtime.py:86-90; checked on the surface), but the wind and the whirlpool still move while nothing is pressed (overworld.py:2717-2746).

## 2. Commands

### How a turn is counted

- On the surface and in towns every letter A-Z spends exactly one turn, even when refused or cancelled, settled when its prompts are done (overworld.py:707-734; town.py:408). H takes its turn at the press (overworld.py:994-999). Any other unknown key is a silent turn (overworld.py:699-704; checked with 5 and Esc).
- In a dungeon every command takes a turn. R, W, C, O and H take it at the press (dungeon_screen.py:276-322). Fountain and rod answers take none (:398-485).
- `party.moves` counts surface and town turns but not dungeon turns (world/dungeon.py:1229; checked). So `moves` cannot tell whether a dungeon key took effect.
- PageUp, PageDown and the key that closes a view cost nothing.

### Surface and town commands

Member answers are 1-4. "T" = spends a turn.

| Order | Keys | What failure looks like | T |
|---|---|---|---|
| Step | arrow | On foot: no message, only the error sound; position unchanged (overworld.py:1343-1354; town.py:461-535; checked). On a ship: "INVALID MOVE!" (overworld.py:1300-1311) | yes |
| Pass | Space | "Pass" | yes |
| Enter | E on the tile | nothing there: beep, no message (overworld.py:1741-1755; checked). Dawn while shut: "<-WHAT?" (portal_entry.py:114-123) | yes |
| Board | B on the craft's own tile | "Board <-WHAT?" (overworld.py:912-960). Success: "Board frigate!", "Mount horse!" | yes |
| Exit craft | X | on foot: beep only; not on water or grass: "NOT HERE!" (overworld.py:872-910; town.py:1229-1254). Success: "X-it craft" | yes |
| Attack | A, direction | "NOT HERE!" (overworld.py:1244-1274). Success: the screen becomes `CombatScreen` | yes |
| Talk | T, member, direction | "NO SUCH PLAYER!", "INCAPACITATED!", "NOT HERE!" (town.py:860-939) | yes |
| Unlock | U, member, direction | not east or west: "NOT HERE!"; "NONE LEFT!"; "CAN'T!" (overworld.py:1119-1167; town.py:1029-1076). **Success is silent**: the key count drops and the tile changes (checked) | yes |
| Get chest | G, member, standing on it | "NOT HERE!", "INCAPACITATED!" (overworld.py:791-840; town.py:1086-1139). Success: "GOLD+n" | yes |
| Steal | S, member, direction | "FAILED!", or "WATCH OUT!" and every guard turns hostile. Needs a counter next to the thief and a chest three tiles out (special_commands.py:114-159) | yes |
| Bribe | O, `BRIBE`, Return, member, direction | "NOT HERE!", "NOT ENOUGH GOLD!", "NO EFFECT!" (the 100 gold is gone). **Success is silent**: the guard is gone (special_commands.py:68-111, 220-250; checked) | yes |
| Dig | O, `DIG`, Return, member | "NO EFFECT!". Success "EXOTICS!" at Sosaria (33,3) weapon, (19,44) armour, for the named member (special_commands.py:162-176; checked) | yes |
| Pray | O, `PRAY`, Return | "NO EFFECT!". At Yew (48,48): "YELL 'EVOCARE'" (:185-190; checked). Asks no member | yes |
| Search | O, `SEARCH`, Return, member | "NO EFFECT!"; a card already held: **silent** (:193-213). Success "A CARD, WITH STRANGE MARKS!" | yes |
| Insert | O, `INSERT`, Return, member, direction, D/S/L/M | Section 6 (final.py:154-221) | yes |
| Yell | Y, member, `EVOCARE`, Return | "NO EFFECT!", "INCAPACITATED!" (overworld.py:1189-1242; town.py:1337-1372). **Success is silent**: the party is 3 rows on (checked) | yes |
| Peer | P, member, any key | "NONE LEFT!". Opens `gem_view_active` (overworld.py:858-870) | yes |
| Negate | N, member | "NONE LEFT!". Success is silent: `party.aura` is QUICKNESS for 10 turns (overworld.py:1005-1016; checked) | yes |
| Look | L, direction | always "->NAME" (special_commands.py:332-347) | yes |
| Fire | F, direction, on a ship | on foot "Fire <-WHAT?" (overworld.py:1525-1590); range 3, one monster, often a miss | yes |
| Hand food or gold | H, from, to, F or G, amount, Return | "NOT ENOUGH!", "TOO MUCH!" (cap 9999). Success "DONE!" (member_prompts.py:247-346; checked) | yes |
| Hand supplies | H, from, to, E, then G/K/P/T (gems, keys, powders, torches), amount, Return | the same, cap 99 (:301-311) | yes |
| Hand weapon, armour | H, from, to, W then B-P, or A then B-H | "IN USE!" for the readied piece, "NONE!" (:313-326) | yes |
| Join gold | J, member | **no message at all** (overworld.py:842-856); read the purses | yes |
| Ready | R, member, A-P | "NOT OWNED!", "NOT ALLOWED!". Success "X READY" (member_prompts.py:76-139; checked) | yes |
| Wear | W, member, A-H | the same (:92-174; checked) | yes |
| Change order | M, member, member | "ABORTED!". Both questions read "PLR:-" (:177-211; checked). Success "EXCHANGED!" | yes |
| Ztats | Z, member, any key | | yes |

Differences by place:

- **Town or castle:** Q says "ONLY ON SURFACE!"; F, D, I and K beep (town.py:263-406). E does nothing useful.
- **Ambrosia:** as Sosaria; E on a shrine opens it; Search finds the cards.
- **Horse:** the same keys. Monsters act every other turn (overworld.py:1982-2108). A horse cannot step on horse, ship, door or field tiles (ui/renderer.py:83-85; assets.py:142-176). X leaves it on the tile (checked).
- **Frigate:** steps need wind (section 3); F fires.
- **Bribe, dig, steal, insert** do not work in dungeons.

### Letters

- Weapons A-P and armour A-H follow the enum order, A being bare hands or skin (constants.py:338-369).
- Spells (constants.py:259-306). Cleric: B open chest 5, C heal 10, D light 15, E up 20, F down 25, G random teleport 30, H cure 35, I leave dungeon 40, J long light 45, K big heal 50, L view 55, N raise 65, P recall from ashes 75. Wizard: C light 10, D down 15, E up 20, G random grass tile on Sosaria 30, I long light 40, J cast a cleric spell 45, M stop time 60.

### Casting outside a fight

Keys: C, caster, W or C for a Druid or Ranger only, the spell letter, then a member if the prompt asks "HEAL WHOM?-", "CURE WHOM?-", "RESURRECT WHOM?-" or "RECALL WHOM?-" (combat/magic.py:1170-1330; spell_menu.py:82-150).

- Costs nothing but the turn: "NOT A MAGE!", "INCAPACITATED!", "M.P. TOO LOW!" (magic.py:1229-1256; checked).
- Costs the MP as well: "FAILED!" for the wrong place or a target that does not need it (magic.py:320-324, 374-386, 423-454; checked with a light spell outdoors).
- A letter outside A-P asks again (checked).
- Heal and big heal print only the spell's name; read `hp`. Healing a dead member adds HP and leaves them dead (magic.py:359-362).
- Raise: 75% works; otherwise the member becomes ashes (magic.py:598-621). A raised member keeps 0 HP. Recall costs the caster 5 wisdom (magic.py:623-634).
- Open chest (B) fails one time in four and leaves the chest (magic.py:823-918).

### Talking

T, member, direction. The person must be next to the party. If the next tile is a `signs` tile (a shop counter), the one behind it is tried instead (town.py:898-905; checked). Use the person's **present** x, y: most shopkeepers walk, and had already moved a tile before the first key in my tests (town.py:756-809). `npc.vendor` says it is a shop (world/map.py:124).

- Someone with a line: the line is printed. No line: "GOOD DAY!" (town.py:929-939).
- **Lord British** (`tile_index` 19): only the speaker rises. "WELCOME MY CHILD" then "THOU ART GREATER", "EXPERIENCE MORE!", "NO MORE!" or "SEEK YE, THE MARK OF KINGS!" (town.py:59-63, 959-982). One level a talk; talk again for the next (checked, three in a row). It needs 100 experience per present level, and the Mark of Kings above level 4 (entities/character.py:366-399). Max HP rises by 100; HP does not.

### Shops (screens/vendor_dialog.py)

Prompts carry a tag, shown here without its `shop:`. Esc, or an empty answer, ends the visit (:155-169). The speaker pays and receives. The whole visit is one turn (checked).

| Shop | Dialogue | Ends badly with |
|---|---|---|
| Food (:222-270) | `rations` "How many?-" number, Return; `more` y/n | too dear "OUT! YOU SCUM!"; over 9999 "Not enough room!", then `full`, which takes **one digit** (checked) |
| Pub (:273-336) | `pay` "YOU PAY?-" two digits, Return; the line depends on paid // 10; `more` y/n | under 7 "LEAVE MY SHOP!" |
| Oracle (:339-384) | `offer` one digit, times 100; `more` y/n | "BE OFF!" when short. 0 gave a line and charged nothing (checked) |
| Stable (:387-428) | `confirm` y/n; 200 a member; the speaker pays all; the party is mounted at once (checked, 800) | "I'm sorry but..." |
| Weapons, armour (:445-638) | `list` y/n; `buy_sell` b, anything else sells (Space sold, checked); buying: `item`, then `again`, a letter each; selling: `sell_item`, `sell_again` | a letter not on offer ends it; "You don't own one of those!"; no gold ends it |
| Guild (:641-709) | `item` T (5 torches, 30), G (gem, 75), K (key, 50), P (powder, 90); `more` **y first**, then the next letter | any letter but y at `more` ends it (checked) |
| Healer (:712-799) | `item` 1 cure 100, 2 heal 200, 3 raise 500, 4 recall 900, 0 leaves; `who` member; `confirm` y/n. One service a visit | short of gold: "I'm sorry but thou hast not gold enough." A service not needed says only "Fare thee well", the same words as success, and takes no gold (checked) |

A raised member has 0 HP, so a heal must follow; the healer's heal then filled them up (checked).
Prices and stands are in assets/data/shops.json.

### Dungeon keys (dungeon_screen.py:235-344)

| Keys | Does | Failure |
|---|---|---|
| Up, Down | a step forward, or back without turning | "INVALID MOVE!" |
| Left, Right | a quarter turn, costs a turn | "INVALID MOVE!" when standing in a doorway (checked) |
| K, D | ladder up, down | "INVALID CMD!" (world/dungeon.py:1378-1465) |
| I, member | burns that member's torch; light 255 (:774-789) | "NONE LEFT!" |
| G, member | opens the chest underfoot (:678-726) | "NOT HERE!", "INCAPACITATED!" |
| P, member, any key | the level's map | "NONE LEFT!" |
| C, R, W, H, J, M, N, Y, O, Z | as on the surface | |
| A, B, E, F, L, Q, S, T, U, X | "NOT A DNG CMD!" and a turn (:327-336) | |
| Space or any other key | "Pass" and a turn | |

## 3. Getting about

### What blocks a step (ui/renderer.py:35-125)

- **On foot:** water, mountains, walls, counters, locked doors, people. A water tile holding a frigate can be entered (:110-118). A monster on the surface map does not block: the party steps onto its tile and the fight starts (checked).
- **On a horse:** also blocked as in section 2.
- **On a ship:** only water, never a serpent tile or another parked frigate (:70-82).
- Monsters: sea ones move on water; land ones on grass, brush, forest and floor; none onto craft, chests, gates or portals (overworld.py:2145-2192, 2260-2276).
- Nobody ever steps onto the party's tile in a town (town.py:756-809). A person standing in a one-tile passage blocks it until they move, are bribed (guards) or fought.

### Edges

Sosaria wraps both ways (overworld.py:1314-1315); dungeon levels wrap at 16 (world/dungeon.py:1031-1043). Ambrosia cannot be left by its edge: no edge tile can be walked or sailed (checked). Towns: the step onto row 0 or column 0, or past the far edge, leaves (town.py:461-535; checked west and south). Leaving Lord British's castle always puts the party at (45,18) (town.py:852-858).

### Wind and sailing (overworld.py:1300-1311)

`party.wind_direction` is where the wind blows **from**. A ship cannot sail that way. None is calm, and nothing sails (checked all three). A refused step spends the turn. The wind is re-rolled in real time as well as per command (realtime.py:143-153), so it can change between deciding and pressing.

### Moongates (overworld.py:1759-1801)

Sites by phase: 0 (8,8), 1 (57,46), 2 (15,27), 3 (36,58), 4 (15,29), 5 (12,55), 6 (31,31), 7 (58,31).
The gate stands at site[`trammel_phase`] and leads to site[`felucca_phase`]; equal phases do nothing. Standing still works: the party is moved when the phase changes under it (checked: four passes at (15,29) led to (12,55)). The moons move one phase in 24 for every 4 Sosaria turns, Trammel being phase // 3 and Felucca phase % 8 (entities/party.py:723-732). Chests and horses left on any of the 8 sites vanish (overworld.py:1428-1438).

**Dawn** at (37,53) opens only when both phases are 0: 4 turns in every 96.

### Doors, fields, lava

- Locked doors open only from the west or east, one key each, and stay open for the visit (world/doors.py). They are in maps 1, 2, 7, 9, 10, 11 and 13. Dungeon doors need no key.
- Force fields on foot need the Mark of Force on every member, the dead included (world/tile_effects.py:52-63). Refused: "INVALID MOVE!" and 99 damage to the first unmarked member (overworld.py:1366-1388; checked). Only the Castle of Death has them, 84 tiles.
- Lava burns 50 on entering, each member without the Mark of Fire (world/tile_effects.py:138-143). Passing a turn on it does nothing.
- Gate tiles in the two castles throw the party to a random grass tile (town.py:632-658).

### Getting a ship

1. Stand on land next to a pirate ship and attack it (or let it attack).
2. A frigate is put on its tile as the fight starts, but only if the party is not already aboard one (combat/arena.py:1197-1249; checked).
3. After the win, step onto the frigate's tile and press B (checked).

### Ambrosia

- **In:** aboard a ship, share a tile with the whirlpool (overworld.py:1472-1523; checked by sailing into it). It starts at (47,17) and wanders on water in real time. The ship is lost; the party is on foot at (32,54), and `map_id` becomes 13 **on the same screen object**.
- **Out:** the whirlpool at (32,58) has water on all four sides, so a ship is needed. Ambrosia's pirates are the only source (overworld.py:491-526). Stepping in returns the party, still aboard, to the tile where it was taken (portal_entry.py:24-69; checked). Do not press E there: it leads to (1,1) instead (portal_entry.py:130-137).
- Craft left on Sosaria are kept and come back (entities/party.py:764-781).

### The way to the Castle of Death

Sail to (10,59), under the serpent at (10,58)-(10,57). Y, a member with the Mark of the Snake, `EVOCARE`, Return: the party lands 3 rows on, at (10,56). Sail north to (10,54), press X, step north onto the castle (10,53), press E. All checked, with no lava crossed. A north wind stops it.

## 4. What can happen unasked between two keys

| Event | How it shows in the state |
|---|---|
| A fight starts | `current_screen` is a `CombatScreen`. My queued Space keys went into the fight, so check before each key. Causes: a hostile beside the party on the surface (overworld.py:1982-2108), hostile people in towns (town.py:756-809), the roll on an empty dungeon tile, (2 + level) in 256, level counted from 0 (world/dungeon.py:1329-1363) |
| A fight ends | the screen is popped; a turn is then run on the surface or in town (overworld.py:1444-1466; town.py:593-613) |
| Shot at | pirates and dragons within 3 tiles (overworld.py:2329-2417). **No message**; compare `hp` |
| People move, block | `game_map.npcs[i].x, .y`; hostile is `movement == "ATTACK_AVATAR"` (world/map.py:110-124) |
| Guards turn hostile | any town fight does it to every guard and Lord British (town.py:545-555), as does "WATCH OUT!" |
| A chest appears | surface: `party.objects_on(game_map)`, as the fight starts (arena.py:277-280). Town: the person's tile becomes `chest` (town.py:593-613). Dungeon: the party's tile becomes CHEST, win or lose (dungeon.py:1355) |
| Poison | `member.status`; "POISON!" as it hurts |
| Starving | `member.food` at 0; "STARVING!" |
| Theft in a fight | a thief takes a whole stack of spares (combat/resolver.py:567-594); "PLR-n-PILFERED!" |
| Light fades | `screen.state.torchtime`, down 1 a turn (dungeon.py:1253). `party.torch_duration` is **not** the dungeon's light |
| Strange wind | `torchtime` is 0; "STRANGE WIND!". The tile stays, and blows again on every command there (checked) |
| Pit | `state.sprung` gains (x,y,z); "ARGH!! A TRAP!!"; the tile is cleared |
| Gremlins | `state.gremlins_met`; one member loses 100 food; the tile is cleared |
| Fixture question | a prompt opens by itself on a fountain or rod |
| Whirlpool | `map_id` 13 and `transport` FOOT |
| Parked ship destroyed | gone from `party.dynamic_objects`; "A SHIP WAS DESTROYED!" (overworld.py:2215-2258) |
| Castle of Death ball | 1 in 121 a turn it hits everyone, **no message**; it also ends stopped time (town.py:664-698) |
| Wind changes | `party.wind_direction` |
| Party dead | autoplay on: the screen stays and `manager.autoplay_enabled` turns False; otherwise `StartScreen` (base.py:118-185; both checked). Ask `party.is_party_dead()` |

## 5. Dungeon movement

- State is `screen.state`: `x`, `y`, `z` (0 is the top level), `dir`, `torchtime`, `current_tile`, `dmap` (world/dungeon.py:825-989). Entry is (1,1), level 0, facing east (dungeon_screen.py:76-81).
- Left and Right change `dir`; Up follows it; Down is a step back.
- Only walls and energy fields block (dungeon.py:1055-1079), and the shipped dungeons hold no energy fields. Plain and secret doors are walked through. **No turning in a doorway**, so line up before entering or walk on.

| Tile | Effect |
|---|---|
| Ladders | K and D on LADDER_UP, LADDER_DOWN, LADDER_UP_DOWN. K on level 0 leaves |
| CHEST | nothing until G |
| PIT_TRAP | springs once, then floor (dungeon.py:1092-1132) |
| GREMLINS | once, then floor (:1141-1179) |
| WIND_TRAP | the light goes out, every command there |
| MISTY_WRITINGS, TIME_LORD | a message, once, then floor (:1286-1312) |
| FOUNTAIN_* | after **every** command there: "A FOUNTAIN, WHO WILL DRINK? -". 1-4 drinks, free, and asks again; another key or Esc leaves (dungeon_screen.py:398-440; checked) |
| MARK_* | after every command there: "A RED HOT ROD IN THE WALL, WHO WILL TOUCH?-". One member, then it closes; press Space to be asked again (:442-485; checked). Mark, and 50 damage, whoever already has it (dungeon.py:1594-1661). The dead are refused silently (checked) |

- Fountains: HEAL fills HP, CURE clears poison, ACID does 25, POISON poisons (dungeon.py:1509-1581). A player learns which by drinking; a layer reading `current_tile` knows at once. The same holds for which rod it is. Discovery mode must not use that.
- The display shows 6 tiles ahead and 3 to each side (dungeon.py:221-227, 376-389), and is black with no light (:363-369). Secret doors look like walls; pits, winds, gremlins and writings look like floor (:125-129, 631-634). A close-up picture replaces it on a fixture, even in the dark.
- The surface and town view is 11x11, cut by forest, mountains and walls: `compute_fov(map, x, y, occupied=...)` (world/field_of_view.py:33, 67-128).
- No dungeon move is possible while a fixture prompt is open: the arrow only scrolls (checked). Press Esc first.

Rods of each kind (read from the maps; levels counted from 0):
Kings: many, the shallowest at Perinian level 0 (15,11) and (11,15); I did not check whether those can be reached on foot. Fire: Perinian 7 (5,5), Mine 7 (13,15), Fire 7 (5,14). Force: Fire 7 (4,10), Doom 7 (8,9). Snake: Snake 7 (6,15) only.

## 6. What each order needs from the hands

"Walk" means arrows, reading the position after each.

| `does` | Key-level steps | Succeeded | Failed |
|---|---|---|---|
| `hunt` | Walk or pass near a town; A, direction when a monster is beside you, or let it come; fight; step to the chest; G, member | experience and gold up, chest gone | HP low, or nothing comes |
| `raid` | Walk to the dungeon, E; I, member; walk, K, D; fight; G on chests; return to the top ladder, K | back on the surface with more gold | light, HP or food short |
| `sell` | Enter town, walk to the counter, T, member, direction; n, s, a letter for each piece; Esc | gold up, stack down | "You don't own..." |
| `see_lord_british` | E at (45,18); walk next to him; T, member, direction, for each member, again while they rise | `level` up | the three refusals |
| `touch` | As `raid`, down to the rod; answer 1; then Space, 2; Space, 3; Space, 4; Esc; climb out or cast I | `marks[i]` set: 0 Kings, 1 Fire, 2 Snake, 3 Force | member too weak for 50 damage |
| `dig` | By ship to (33,3) and (19,44); X and land; O, `DIG`, Return, member, for each member; R, member, P; W, member, H | `weapons`, `armors`, then `weapon`, `armor` | "NO EFFECT!" |
| `ambrosia` | Sail into the whirlpool. Walk to the shrines: Love (4,36), Sol (45,52), Moons (6,6), Death (55,27); U, member, direction at doors. O, `SEARCH`, Return, member. For stats E, member, digit (times 100), 0 to finish. Then capture a pirate there and sail into (32,58) | `cards[i]` (0 Death, 1 Sol, 2 Moons, 3 Love); the stat; `map_id` back to 0 | "YOU CAN'T CHEAT THE GODS!"; no pirate comes to shore |
| `capture` | Section 3 | `transport` SHIP | fight lost; the frigate sunk by the whirlpool |
| `set_out` | Board, sail to the serpent, yell, sail on | past the serpent | "NO EFFECT!", calm or head wind |
| `enter_castle` | X, step, E; walk through fields and lava; at y 12 stand at x 30, 31, 32, 33 and insert L, S, M, D: O, `INSERT`, Return, member, up, letter. Wait out each flicker | `party.exodus_cards_status` 1, 3, 7, 15; then `party.exodus_defeated` (checked) | "NONE LEFT!", "NOT HERE!"; a wrong card or order kills the member. Leaving the castle resets the cards (town.py:811-818). The walk inside the castle was not driven |
| `talk` | Enter, walk to each person, T, member, direction; U at locked doors | the line in the history | "NOT HERE!" if they moved |
| `pub_line` | Pub: amount, Return | the line; `party.lines_bought` (vendor_dialog.py:128-133) | "LEAVE MY SHOP!" |
| `oracle_line` | Oracle: one digit | the same | "BE OFF!" |
| `pray` | Yew, walk to (48,48), O, `PRAY`, Return | "YELL 'EVOCARE'" | "NO EFFECT!" |
| `explore` | Walk or sail to the edge of what is seen; E on what is found | more tiles seen | no way through |
| `explore_dungeon` | As `raid`, covering levels | more tiles seen | as `raid` |
| `dawn_wizard` | Be at (37,53) when both moons are 0; pass turns nearby; E; talk | `TownScreen`, map 11 | "<-WHAT?" |
| `drink` | Reach the fountain; a digit for each who needs it; Esc | `hp` full, or `status` GOOD | "CAN'T!" for the dead |
| `cast` | C, caster, (W or C), letter, member | `hp` or `status`; MP down | "FAILED!", "M.P. TOO LOW!" |
| `rest` | Space, watching for fights, poison and food | MP, HP up | food runs low |
| `pay_healer` | T, payer, direction, 1-4, member, y | `status`, `hp`; gold down | unchanged gold |
| `buy` | Food: number, Return, n. Guild: T, y, T, ..., n. Gear: n, b, letters, Esc; then R and W | the buyer's counts | the closing words of each shop |
| `move_on` | Keep walking the route | further along | blocked |
| `step_out` | One step off the shooter's line, or past 3 tiles | not in range | |
| `engage`, `fight` | A, direction, then the fight | back from `CombatScreen` | wipe |
| `leave` | Nearest ladder up, K, repeated; or Sequitu | `OverworldScreen` | no light, lost |
| `walk_through` | The step toward the goal; if a monster is in it, A | free | still blocked |
| `wait` | Space until a person moves | the way is clear | they never move |
| `bribe` | O, `BRIBE`, Return, member, direction | the guard gone from `npcs` | "NO EFFECT!" |

Gold is each member's own. Before buying, J to the buyer, then H to share out food, torches and keys.

## 7. What is missing or awkward

Proposals only. None changes what a player sees or how a rule works.

1. **Prompts have no identity outside shops.** Several share their words: "PLR:-" twice in a row, "DIRECT-" for talk, unlock, steal and spells, "WHOSE ACTION-" for bribe, dig, search and insert, "CMD:-". *Fix:* pass the existing `tag=` argument (text_log.py:365-377) at each `prompt(` call, as vendor_dialog does.
2. **No single answer to "what is waiting for a key?"** It is spread over the flags listed in section 1. *Fix:* a read-only property on `BaseScreen`, say `input_state`: command, prompt, view, playing or closed.
3. **Outcomes seen only as text, or not at all.** Silent success: unlock, bribe, Evocare, join gold, negate. Silent failure: a refused step on foot, E on nothing, a card already held, a dead member at a rod. Same words for both: the healer. No message: cannon shots from pirates, the castle ball. *Fix:* a small `last_result` (command, ok, reason) on the screen, filled where the sound or message is made now. Until then, compare the state before and after.
4. **Position has three names:** `party.x/y`, `avatar_x/avatar_y` (town.py:118-119), `state.x/y/z/dir`. In a town or dungeon `party.x/y` is a plausible but wrong answer. *Fix:* one `place` property on each screen giving map id, x, y, level, facing. `get_current_map_coords` (town.py:219) is a start.
5. **Monsters are dicts on the surface (`creatures`) and `MapNpc` objects in towns.** Chests are objects, map tiles or dungeon tiles. *Fix:* one `things_in_view()` on each screen, in one shape.
6. **What the party can see is worked out only inside drawing** (ui/renderer.py:222; dungeon.py:376-389). Discovery mode needs it. *Fix:* move each into a function that drawing and the hands both call.
7. **Turns cannot be counted in a dungeon**, as `party.moves` stands still. *Fix:* a `commands_taken` counter on the screen.
8. **`FinalScreen` and `StartScreen` have no `text_log`,** so code that assumes one crashes (mine did). *Fix:* `text_log = None` on `BaseScreen`.
9. **`party.torch_duration` looks like the light but is not.** *Fix:* a `light_left` property on the dungeon screen.
10. **`manager.autoplay_enabled` does two jobs:** it stops idle passing and unblocks keys, and it also changes what a wipe does. The hands need it on. *Fix:* none needed now; just know it.
11. **The grocer's second "How many?-" takes one digit** (vendor_dialog.py:175-178, 240-246), though the first took a number. This is player-visible behaviour, so it is a question for the user rather than a proposal. The hands can avoid it by never asking for more than fits.
