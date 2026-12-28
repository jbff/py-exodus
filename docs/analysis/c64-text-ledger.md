# C64 Text Ledger

User ruling (2026-12-02): the C64 original's text (Ultima III, C64 disk, as catalogued from `u3gold.d64`) is the authority for what the game prints, where it reads right. LairWare stays the rules authority; its `Messages.plist` holds the same strings in the same order, which gives each C64 string its event. Our own affordances stay ours: the turn markers, the autoplay lines, the Book of Lore and quick-reference cards, the victory page.

C64 addresses are in the `ULT3`/`SUBS` binary unless a file is named (`SHNE`, `END`, `TLKA`-`TLKS`). Prompts that span two C64 lines print the first line and ask on the second (`Negate time!` then `WHOSE POWD?-`). The C64's 16-column line breaks are a narrow-window artifact: prose is reflowed, lists stay line-based.

## Corrections to the C64 data

| C64 | Shown | Why |
|-----|-------|-----|
| TLKE #5 `CE BE / WITH YOU.` | `PEACE BE WITH YOU.` | Not a correction to the game: the extracted copy is a RAM artifact of an earlier edit. The full line is on the disk (TLKD #5). |
| TLKL #6, #7 `FAUN` | `FAWN` | The town is Fawn (TLKK #5, #6, the same lines). |
| Weapon table `HAND` | `HANDS` | The Ztats line `02-HANDS-(A)` ($6CC6) spells it in full. |
| Monster table `D` | `DEVIL` | The table is cut short; the 16th dungeon monster is the Devil. |
| Wizard spell table (15 names) | `UNSPEAKABLE` kept for P | The 16th name is missing from the table. |
| `-PILFERRED!` ($867F) | `PLR-n-PILFERED!` | Spelling; LairWare message 148 spells it PILFERED. |
| TLKR #7 `DARK PREVAILES` | `DARK PREVAILS!` | Spelling (LairWare's dungeon text: "Dark prevails!"). |
| TLKS #7 `COLLASAL CAVERN!` | `COLOSSAL CAVERN!` | Spelling. |
| TLKF #8 `WERE A / JESTER!`, TLKG #8 `LAUGHS: / DRINK UP!`, TLKL #8 `THEE WELL!` | no answer | Fragments of other towns' lines left in the file; not sensible on their own. |
| TLKB has 5 lines | #6 `ALL MAY ENTER, NONE SHALL LEAVE` (ours, as before), #7-8 no answer | The port's old #8 `hall leave` was a fragment. |
| TLKH has 6, TLKJ 7, TLKK 6 lines | the rest no answer | The port's old extra entries were fragments or replacement characters. |
| SHP0 $94B0 `Thank you,` (a drink of 7-9 gold) | `Thank you, kindly!` | Cut short on the disk; LairWare Pub[0] has the full line. |
| SHP0 $9519 `The conjuction` | `The conjunction` | Spelling (LairWare Pub[3]). |
| SHP6 $95DA `Innumerable`, $966B `guidence` | `innumerable`, `guidance` | Case and spelling (LairWare Radrion[5], [7]). |
| SHP2 $95AB `Resurect whom-` | `Resurrect whom?-` | Spelling, and the `?` the other three prompts have (LairWare message 203). |

## Casting (no spell menu)

| C64 | Old | New | Where |
|-----|-----|-----|-------|
| `Cast by whom?-` $52F8 | `CAST> Which member? (1-4):` | `Cast by whom?-` | spell_menu.py `CAST_BY_PROMPT`; combat/magic.py `prompt_cast_party` |
| `CAST SPELL!` $83A9 | (none) | `CAST SPELL!` (combat: the active member casts) | screens/combat_screen.py `_prompt_cast` |
| `INCAPACITATED!` $5312 | `X cannot cast spells while incapacitated.` | `INCAPACITATED!` | spell_menu.py, magic.py |
| `NOT A MAGE!` $5355 | `No spells to cast!`, `X cannot cast Y.` | `NOT A MAGE!` | spell_menu.py, magic.py, combat_screen.py |
| `SPELL TYPE W/C-` $5368 | `Spell type? (W/C):` | `SPELL TYPE W/C-` (other keys ask again) | spell_menu.py `ask_discipline` |
| `CLERIC SPELL-` / `WIZARD SPELL-` $5388/$53AC | the 16-row menu and `Cleric Spell? (A-P):` | `CLERIC SPELL-` / `WIZARD SPELL-`, no rows (other keys ask again) | spell_menu.py `ask_letter` |
| `M.P. TOO LOW!` $53F5 | `Thou dost not have enough magic points!`, `M.P. too low!` | `M.P. TOO LOW!` | spell_menu.py, magic.py |
| `DIRECT-` $54B4 | `Direction? (N,S,E,W):` | `DIRECT-` | spell_menu.py, magic.py, combat_screen.py |
| `HEAL WHOM?-` $5677, `CURE WHOM?-` $56C9, `RESURRECT WHOM?-` $5746, `RECALL WHOM?-` $579B | `On who? (1-4):` | the C64 prompt for each spell | spell_menu.py `TARGET_PROMPTS` |
| `FAILED!` $57EF | `FAILED`, `The spell fails! X crumbles to ashes!`, a projectile that hits nothing (silent) | `FAILED!` | magic.py |
| `NOT HERE!` $521E | `Not Here!`, `X cannot be cast in combat!`, `X cannot be cast here!`, `Not a spell!` | `NOT HERE!`; a key that is not a letter asks again | magic.py, spell_menu.py |
| spell name tables $8996/$8A10 | `X casts Sanctu! Y heals 25 HP.` and the like | the spell's name (`SANCTU`, `APPAR UNEM`) after the MP is spent (LairWare ProcessMagic's PrintSpell), then only `FAILED!` or kill lines | magic.py `_named` |
| (none) | `Holy power turns N undead creatures!`, `Repond destroys N ...`, `X blasts N monsters for N total damage!`, `Necorp weakens ...`, `X sweeps across the battlefield.`, `Altair stops time!`, `X illuminates the darkness.`, `Vieda reveals ...`, `X cast successfully.`, `Holy power dispels evil.`, `Repond resonates across the area.` | dropped | magic.py |
| kept ours | `already at full health` and the other pre-checks of the direct API | kept: they guard callers that skip the prompts | magic.py |

## Combat

| C64 | Old | New | Where |
|-----|-----|-----|-------|
| `HIT!` $8293 after the monster's name | `Orc Barely Wounded!` / `Lightly` / `Heavily` / `Critically` | `ORC` / `HIT!` | combat/resolver.py `creature_wound_message` |
| `KILLED! EXP.-` $82F6 | `Orc Killed! Exp. 7` | `KILLED! EXP.-7` (after `ORC` / `HIT!`; alone for spell kills) | resolver.py `kill_line`, magic.py `_kill_line` |
| `MISSED!` $822D | `Missed!` (a swing or shot at nothing was silent) | `MISSED!`, also for a swing or shot at nothing ($820C/$81EB, 2026-12-02) | resolver.py, combat/arena.py |
| `PLR-` `-HIT!` / `-MISSED!` $8534-$8586 | `Giant hits Serana (-34).` (misses were silent) | `PLR-2-HIT!` / `PLR-2-MISSED!` | combat/arena.py `_monster_hit_affordance_lines` |
| Monster names $8A97 (Brigand ... Devil) | LairWare's variant, rolled when the monster appeared | Chosen when printed, by the party's position: even Y plain; odd Y, even X variant 1; odd Y, odd X variant 2 (land, sea and dungeon, where it is the dungeon's x, y). Only Thief..Balron have variants (2026-12-04) | world/monster_variants.py `variant_at`; combat/arena.py, overworld.py, town.py, dungeon_screen.py |
| `---CONFLICT!!--- / ->` $7DFA, name $8270, `S` $7E15 | nothing (a fight opened silently) | `---CONFLICT!!---` / `->ORCS` for every fight: the name by the position rule above, with a bare `S` added (`->THIEFS`); a pirate ship opens `->PIRATES` (named before its crew become Thieves, $7E2D) (2026-12-04) | combat/arena.py `conflict_opening` |
| `KILLED!!!` $85F4 | `Serana falls!` | `KILLED!!!` | arena.py, resolver.py (cannon) |
| `-PILFERRED!` $867F, `-POISONED!` $86BC | `PILFERED!`, `POISONED!`, `Poisoned!`, `Electrified!`, `Fiery Hit!` | `PLR-n-PILFERED!`, `PLR-n-POISONED!` before the hit line; the rest dropped | arena.py, resolver.py |
| (none) | `Magic Blast!` (a monster's spell) | dropped: the hit line only | resolver.py |
| (none) | `Cannonball barrage!`, `Pirate cannonfire hits X (-n).` | `PLR-n-HIT!` per member hit | resolver.py |
| (none) | `Last One!` (a thrown dagger) | dropped | arena.py |
| `INVALID MOVE!` $808A | `X is blocked by terrain.` / `by an ally.` / `by Orc.` | `INVALID MOVE!` | arena.py |
| `NOT USABLE CMD!` $8157 | (nothing: only the beep) | `NOT USABLE CMD!`, the WHAT? beep, the member keeps the turn (1.0.1) | combat_screen.py |
| `North` ... $803C | `X moves north.` | `North` / `South` / `East` / `West` | arena.py |
| ` ATTACK / DIR-` $8188 | `Direction? (N,S,E,W):` | `DAGGER ATTACK DIR-` (the readied weapon's name) | combat_screen.py `_prompt_attack` |
| `NEGATE TIME!` $8110, `NONE LEFT!` | `Stop time with a powder!`, `None!` | `NEGATE TIME!`, `NEGATE TIME!` / `NONE LEFT!` | combat_screen.py |
| ` READY` $65C0, `NOT ALLOWED!` $65A6 | `Success!` / `Failed!` (Auto-Combat readying a weapon) | `DAGGER READY` / `NOT ALLOWED!` | arena.py |
| `READY A WEAPON!` $8128, `WEAPON-` | `-- Ready Weapon for X --`, the item rows, `Ready Weapon? (A-P):`, `Success!`/`Failed!` | `READY A WEAPON!`, one line of owned letters (ours), `WEAPON-`, then `DAGGER READY` / `NOT OWNED!` / `NOT ALLOWED!` | combat_screen.py, screens/member_prompts.py |
| `****VICTORY!****` $835A | `Victory!` | `****VICTORY!****` | combat_screen.py |
| `----PLAYER-n----` $7F91 | `X's turn.` | kept ours (turn marker, user ruling) | combat_screen.py |
| kept ours | `Press Enter to continue.` after a wipe, `Auto-combat ON/OFF` | kept: our dismissal and Auto-Combat lines | combat_screen.py |

Autoplay reads none of these lines (it reads only prompts; shops by their prompt tags, below), so dropping the wound narration changed no autoplay code. The tests that quoted the old lines were updated.

## Letter commands

| C64 | Old | New | Where |
|-----|-----|-----|-------|
| `Attack-` $5233 | `Attack Direction? (N,S,E,W):` | `Attack-` | screens/overworld.py, screens/town.py |
| `NOT HERE!` | `You attack the empty air!`, `Funny, no response!`, `Can't!` (Unlock), `Not Here!` | `NOT HERE!` | overworld.py, town.py, dungeon_screen.py, special_commands.py, world/chests.py, world/dungeon.py |
| `Board` `<-WHAT?` $528F/$520F | `Board What?`, `Board: Can't!` | `Board <-WHAT?` | overworld.py, town.py |
| `Mount horse!` $52BC, `Board frigate!` $52DA | `Mount Horse!`, `Board Frigate!` | C64 | overworld.py, town.py |
| `X-it ` `craft` $6935/$695A | `Dismounted horse.`, `Disembarked frigate.` | `X-it craft` | overworld.py, town.py |
| `Fire` `DIRECT-` $59E0/$59F1 | `Fire Direct-`, `Invalid firing direction!` | `Fire DIRECT-`, `WHAT?` | overworld.py |
| `S / DESTROYED!` $5A7F | `Pirate destroyed!` | `PIRATES` / `DESTROYED!`; other monsters' plural names by the party's position (2026-12-04) | overworld.py |
| `GET CHEST! / PLR TO SEARCH-` $5AB4 | `GET> Which party member? (1-4):`, `Who gets the chest? (1-4):` | `GET CHEST!` / `PLR TO SEARCH-` | overworld.py, town.py, dungeon_screen.py |
| `ACID TRAP!` ... `GAS TRAP!`, `TRAP EVADED!` $5B3E-$5C1F | `Acid Trap!`, `Evaded!` | C64; the trap's name first, then `TRAP EVADED!` on a dodge ($5B23 types and prints, then $5C19 checks; was `TRAP EVADED!` alone, 2026-12-02) | world/chests.py |
| `GOLD+` $5C3A, `AND A ` $5C78, `AND ` $5CAF | `The Chest Holds: N Gold`, `You found a Dagger!` | `GOLD+87`, `AND A DAGGER`, `AND CLOTH` | chests.py, world/dungeon.py |
| `Hand equipment! / FROM PLR-`, `TO PLR-`, `AMOUNT-`, `NOT ENOUGH!`, `DONE!`, `HOW MANY-`, `WHICH WEAPON:`, `NONE!`, `WHICH ARMOUR:`, `IN USE!` $5CD5-$5EF5 | `HAND> From plr- (1-4):` and mixed case | C64 | member_prompts.py `prompt_hand` |
| `Ignite a torch / WHOSE TORCH-` $5F37 | `IGNITE> Whose torch? (1-4):` | C64 | dungeon_screen.py |
| `NONE LEFT!` $5F74 | `None left!`, `You need a key!`, `None owned!` | `NONE LEFT!` | member_prompts.py, overworld.py, town.py, final.py |
| `Join gold to-` $5F94 | `JOIN GOLD> To party member? (1-4):` | `Join gold to-` | overworld.py, town.py, dungeon_screen.py |
| `Look-` `->` $6018/$6024 | `Look-Direction? (N,S,E,W):`, `Look-> Orc` | `Look-`, `->ORC` | special_commands.py `look_flow` |
| terrain table $8797 | `Water`, `Lord British` ... | `WATER`, `LORD BRITISH` ... | special_commands.py `LW_TILE_NAMES` |
| `Modify order! / PLR:-`, `PLR:-`, `EXCHANGED!`, `ABORTED!` $603D-$60D8 | `Modify Order:`, `exchange #:` (`exhange #:` in dungeons), `What?` | C64 | member_prompts.py `prompt_modify_order` |
| `Negate time! / WHOSE POWD?-` $60E8 | `NEGATE TIME> Whose powder? (1-4):`, `Stop time with a powder!` | C64; no line after | overworld.py, town.py, dungeon_screen.py |
| `Other command! / WHOSE ACTION-`, `CMD:-` $612E/$615E | `Other Command?`, `BRIBE> Which party member? (1-4):` | `Other command! CMD:-`, `WHOSE ACTION-` (asked after the word, as before) | overworld.py, town.py, dungeon_screen.py, special_commands.py |
| `NO EFFECT!` $61DA | `No effect.`, `'X': Nothing happened.` | `NO EFFECT!` | special_commands.py, overworld.py, town.py, dungeon_screen.py |
| `DIR-` $61EE/$634C | `BRIBE> Direction? (N,S,E,W):` | `DIR-` | special_commands.py, screens/final.py |
| `D, S, L, M-` $6203 | `D, S, L, M:` | C64 | screens/final.py |
| `A CARD, WITH / STRANGE MARKS!` $62DB | `You found a Card with Strange Marks.` | C64 | special_commands.py |
| `EXOTICS!` $633C | `Exotics.` | C64 | special_commands.py |
| `NOT ENOUGH GOLD!` $636A | `Cannot pay.` | C64 | special_commands.py |
| `YELL 'EVOCARE'` $63C6 | `A vision appears: Yell 'EVOCARE'!` | C64 | special_commands.py |
| `Peer at gem! / WHOSE GEM-` $63E1; dungeon `Peer at a gem! / WHO'S GEM-` $8D6F | `PEER> Whose gem? (1-4):`, `Peer at a Gem!` | C64 | overworld.py, town.py, dungeon_screen.py, ui/gem_view.py |
| `Quit & save...` $6445, ` MOVES` | `Saved Game.` | `Quit & save...` / `1234 MOVES` | overworld.py |
| `ONLY ON SURFACE!` $645C | `Cannot save here!` | C64 | overworld.py, town.py, dungeon_screen.py |
| `Ready for # - ` $6512, `NO SUCH PLAYER!` $6529, `WEAPON-`, `NOT ALLOWED!`, `NOT OWNED!`, ` READY` $6548-$65C0 | `Ready Weapon: Which member? (1-4):`, `Invalid member #!`, the item rows, `Ready Weapon? (A-P):`, `Success!`/`Failed!` | C64, with one line of the member's owned letters kept as ours | member_prompts.py |
| `Wear for # - `, `ARMOUR-`, ` READY` $6884-$68FD | `Wear Armor: Which member? (1-4):` and the rest | C64 | member_prompts.py |
| `Plr to steal-` $65D7, `DIRECT-` $65F8, `FAILED!` $6612, `WATCH OUT!` $6632 | `STEAL> Which party member? (1-4):`, `STEAL> Direction? (N,S,E,W):`, `Failed.`, `Watch out!` | C64 | special_commands.py |
| `Who will / Transact-` $6676, `DIRECT-` $669C | `TALK> Which party member? (1-4):`, `Direction? (N,S,E,W):` | `Who will Transact-`, `DIRECT-` | overworld.py, town.py |
| talk lines (TLK files) | `"Is it not lovely"` (quoted, mixed case) | the line as the C64 prints it, no quotes | town.py; assets/maps/*.json |
| `WELCOME MY CHILD`, `EXPERIENCE MORE!`, `NO MORE!`, `SEEK YE, THE / MARK OF KINGS!`, `THOU ART GREATER` $6744-$67E8 | `Lord British says: 'Welcome my child.. Experience more!'`, `Thou hast been advanced!` | `WELCOME MY CHILD` / the answer | town.py |
| `Unlock-` `WHOSE KEY-` $680A/$6823 | `UNLOCK> Which party member? (1-4):`, `Unlocked!` | `Unlock- WHOSE KEY-` then `DIRECT-` (the port keeps member first; arrows don't answer the member prompt), silent on success, `NOT HERE!` | overworld.py, town.py, ui/text_log.py |
| `CAN'T!` $8FE7 | `Can't!` (Unlock with no door, a locked door the key won't open) | `CAN'T!` | overworld.py, town.py |
| `Volume ` `ON!`/`OFF!` $685A-$6878 | `Volume: Sound and Music ENABLED.` / `MUTED.` | `Volume ON!` / `Volume OFF!` | overworld.py, town.py |
| `Yell, whom?-` $696C, `CMD:-` | `YELL> Which party member? (1-4):`, `Yell what?` | C64 | overworld.py, town.py, dungeon_screen.py |
| `Ztats for # - ` $69C7 | `Ztats for #-`, `Zstats: X (WIZARD)` | `Ztats for # - `; the window, no line | member_prompts.py |
| `EXIT TO SOSARIA!` $6D79 | `Leaving city...`, `Leaving dungeon...`, `Leaving Dungeon!`, `You climb out of the dungeon to the surface!` | `EXIT TO SOSARIA!` | town.py, dungeon_screen.py, world/dungeon.py |
| `A SHIP WAS / DESTROYED!` $7506 | `A ship was destroyed!` | C64 | overworld.py |
| whirlpool $7572, $7652, $76BB | `A huge swirling Whirlpool engulfs you ...` (4 lines) | the C64's three, reflowed | overworld.py `ENGULF_LINES` |
| `INVALID MOVE!` $51F5 | `The ship is becalmed!`, `Headwinds block thy ship!` | `INVALID MOVE!` (LairWare NoGo) | overworld.py |
| `INVALID MOVE!` $51F5 (force field, $713C-$7178) | `FORCE FIELD!` | `INVALID MOVE!` (2026-12-04) | world/tile_effects.py |
| `INVALID MOVE!` $51F5 (any refused step) | (nothing: only the buzz) | `INVALID MOVE!` on the surface and in towns (1.0.1) | overworld.py, town.py |
| `INVALID MOVE!` $51F5 (a step onto a monster, $5111-$5122 with $70E1) | the step was taken and the fight began on the party's tile | refused, the turn used; the monster attacks from its own tile and its chest lands there (1.0.1) | overworld.py |
| `STARVING!` $748B, `POISON!` $73E6 (AgeChars) | (nothing: the hit sound and the HP only) | C64, one line for each member hit, every tick the hunger or the poison bites, on every screen the turn passes (2026-12-05); the gremlins' own `STARVING!` unchanged | entities/party.py `age_chars`; overworld.py, town.py, dungeon_screen.py, combat/arena.py |
| wind display $4CC0-$4D18 | `Wind CALM`, `Wind NORTH` (sky strip) | `CALM WINDS`, `NORTH WIND` | overworld.py |
| (none) | `Entering Sosaria!`, `The wind is calm.` / `North wind.` | dropped | overworld.py |
| (none) | `Stepped through mystical moongate!` | dropped | overworld.py |
| `WHAT?` $50F5 | `Invalid direction!` | `WHAT?` | overworld.py, town.py, special_commands.py |
| `<-WHAT?` $520F | `What?` (a wrong card letter) | `<-WHAT?` | final.py |
| (none) | `The Card of X vanishes into the machine!`, `The machine screams! Spirits strike X!` | dropped (the flicker or the death is the answer) | final.py |
| `CONGRATULATIONS! / THOU HAST / COMPLEATED / EXODUS: ULTIMA 3 / IN` END $9400 | `CONGRATULATIONS! Thou hast compleated EXODUS: ULTIMA III in` | the C64's, in one line | final.py (the victory page keeps its own) |
| END epilogue $9496-$958F | already the same | unchanged | final.py |
| (the victory page) | `CONGRATULATIONS! THOU HAST COMPLEATED EXODUS: ULTIMA III IN` | kept ours: the log line is the C64's `ULTIMA 3`, the page (our own screen) keeps `ULTIMA III` | final.py `PAGE_LINES` |

## Dungeons and shrines

| C64 | Old | New | Where |
|-----|-----|-----|-------|
| `Advance` $8C01, `Turn right` $8C76, `Turn left` $8CA2 | `Moved forward.`, `Turned right, now facing EAST.` | C64 | world/dungeon.py |
| `INVALID MOVE!` $8CCD | `Blocked! You bump into a wall.` | C64 | world/dungeon.py |
| `IT'S DARK!` $8B3D | (nothing) | `IT'S DARK!` at each command wait while no torch burns (LairWare message 150, UltimaDngn.c:102-105; 1.0.1) | dungeon_screen.py |
| `Retreat` $8C3B | `Advance` | `Retreat` for a backward step (1.0.1) | world/dungeon.py |
| `Advance` / `Retreat`, then `INVALID MOVE!` ($8C01, $8C3B, $8CCD) | `INVALID MOVE!` alone | the step's word first, before a wall's refusal, a trap or anything else the step meets (1.0.1) | world/dungeon.py `DungeonEvent.word` |
| `INVALID CMD!` $8CE7 | `No ladder up here!`, `No ladder down here!` | C64 | world/dungeon.py |
| `Klimb` $8D46, `Descend` $8D1B | `Climbed up to level N.`, `Climbed down to level N.` | C64 | world/dungeon.py |
| `MISTY WRITING:` $8E5E | `Misty Writings: X` | `MISTY WRITING:` / the line | world/dungeon.py |
| Time Lord $8EA0 | `You see a vision of the Time Lord. He says... There is only one way. ...` | the C64's, reflowed | world/dungeon.py |
| `ARGH!! A TRAP!!` $8F45 | `Pit!` | C64 | world/dungeon.py |
| `EVADED!!` $8F67 | (nothing) | C64, after `ARGH!! A TRAP!!` when the first member dodges (2026-12-05) | world/dungeon.py |
| `A FOUNTAIN, WHO / WILL DRINK? - ` $8FA4 | `A fountain, who will drink? (1-4):` | C64 | dungeon_screen.py |
| `CAN'T!` $8FE7 | `Can't` | C64 | world/dungeon.py, dungeon_screen.py |
| `AH! THAT'S NICE!` (cure), `YUCK! HORRIBLE!` (poison), `HOW WONDERFUL!` (heal), `ARGH! BLAH! YUK!` (acid) $900E-$9092 | `Hmmm--Delicious!`, `Argh-Choke-Gasp!`, `Ahh-Refreshing!`, `Bleck--Nasty!` | C64 (LairWare's fountain cases give the mapping) | world/dungeon.py |
| `NO EFFECT!` | `Hmm--No Effect!` (plain fountain) | C64 | world/dungeon.py |
| `STRANGE WIND!` $90C6 | `Strange wind! Your torch goes out!` | C64 | world/dungeon.py |
| `GREMLINS!` $910D | `Gremlins!` | C64 | world/dungeon.py |
| `A RED HOT ROD / IN THE WALL, WHO / WILL TOUCH?-` $9148, `IT LEFT A MARK!` $91BD | `... who will touch? (1-4):`, `You touch the Mark of Kings!` | C64 | dungeon_screen.py, world/dungeon.py |
| misty writings TLKM-TLKS | mixed-case copies | the C64 lines (two spelling fixes above) | assets/maps/m, fire, time, p, perinian, mine, dardin.json |
| `WHO ENTERS?-` $5992, `OFFERING*100-`, `THEN BE OFF!`, `WELCOME TO THE / SHRINE OF` (SHNE) | `Who enters?-`, `Offering*100-`, `Then be off!`, `Welcome to the Shrine of Wisdom` | C64 | world/shrine.py |
| `NOT HERE!` $521E | `No fountain here!`, `No Mark here!` | `NOT HERE!` | world/dungeon.py |
| `NO SUCH PLAYER!` $6529 | `Invalid member #!` (dungeon member prompts) | `NO SUCH PLAYER!` | dungeon_screen.py |
| kept ours | `LVL: 1  DIR: NORTH` (dungeon HUD) | kept: the C64's `LVL:00` and heading sit in its own frame | dungeon_screen.py |

## Shops

The shops follow the C64's flow and say only the C64's words (SHP0-SHP7; words 2026-12-02, flow 2026-12-09: "no gdx special addition text"), with LairWare's prices and rules. The Java dialogs' extra steps and lines are gone (listed under "Dropped" below). The Java shop and owner names are gone from the data (data/shops.json keeps town, stand, prices and stock): the C64 names the shop kind only. Long lists go one entry to a row, a page at a time, a key at "(more)" between pages, as the C64 paged them (2026-12-19; until then they were packed three to a line). The keys are the C64's: `K`/`T`/`P`/`G` at the guild, `1`-`4` at the healer, the list letters at the weapon and armour shops.

The flow, shop by shop:

- **Weapons, armour** (SHP3/SHP4, LairWare shop cases 3/4): `list (Y/N)?-`, `Buy or Sell?-` (anything but B sells). One piece per letter, no amount and no confirmation; each piece asks `Your interest?-` / `for sale?-` again, as LairWare's `goto shop3`. The C64's armour shop ends the visit after a purchase; the user ruled both loop (2026-12-09, open-questions item 20). A letter the shop does not sell ends the visit with its goodbye. Too little gold, or a sale of something not owned, ends it with the shop's line. The C64's `AMOUNT-` (SHP3 $9795, daggers only) is not asked: LairWare sells daggers one at a time too.
- **Grocer** (SHP1): `RATIONS: 1g EACH, How many?-`, then `anything else?`; Y asks again.
- **Pub** (SHP0): a drink only, `YOU PAY?-`, the line for what was paid, `another?`; under 7 gold or more than the purse ends the visit.
- **Guild** (SHP5): one screen; a key buys one lot, then `Anything else?`; Y shows the screen again, any other key says goodbye.
- **Healer** (SHP2): the sacrament's number, then whom, then its price and `Wilt thou pay?` (py-exodus's order and charge, ruling 14 of the parity ledger: whom before the gold, and the gold taken only when the service takes effect; both originals take it first). One service per visit, then `Fare thee well, my children.`; a needless one says nothing more.
- **Oracle** (SHP6): a digit, the line, `More?`.
- **Horses** (SHP7): one Y/N.

Autoplay answers a shop by what the question asks, not by its words: each question is asked with a `shop:` prompt tag (`TextLog.prompt_tag`: `list`, `buy_sell`, `item`, `again` (the item question after a piece bought), `sell_item`, `sell_again`, `rations`, `who`, `confirm`, `more`, `full`, `pay`, `offer`), and `AutoPlayController._answer_shop` maps the tag to a key. No autoplay code reads a shop's text any more (it read `wouldst you sell`, `take it`, `wat'l it be`, `see more`, `not enough room` and the rest).

| Shop | C64 | Old | New |
|------|-----|-----|-----|
| Weapons | `Welcome to the / WEAPONS SHOP!` SHP3 $9410 | `Welcome to Osbert's Weaponry` / `Osbert says:` / `Welcome friend!` | `Welcome to the WEAPONS SHOP!` |
| Armour | `Welcome to the / ARMOUR SHOP!` SHP4 $9410 | the same with the armourer's names | `Welcome to the ARMOUR SHOP!` |
| Weapons, armour | `Buy or Sell?-` $9450 | `Art thou here to Buy or Sell?` | `Buy or Sell?-` |
| Weapons, armour | `AVAILABLE:` and `B:DAGGERS-5g` ... $95C2-$96E9; `B:CLOTH-75gp` ... SHP4 $95D0-$9653 | `Very Good!` / `We Have:` / `B - Dagger for 5gp.` | `AVAILABLE:` / `B:DAGGERS-5g  C:MACES-30g  D:SLINGS-60g` (vendor.xml's prices; armour in `gp`, as the C64) |
| Weapons, armour | `Your interest?-` $9474 | `Your Interest?` | `Your interest?-` |
| Weapons, armour | `AMOUNT-` SHP3 $9795 | `How many would you like?`, `How many would thee like to sell?` | not asked: one piece per letter (LairWare) |
| Weapons | `I'm sorry / but you haven't / the gold!` $94B2 | `You have not the funds for even one!` (after the ware's description), `I fear you have not the funds, perhaps something else.` | `I'm sorry but you haven't the gold!` |
| Armour | `I'm very sorry / but you haven't / the gold!` SHP4 $94B1 | the same two | `I'm very sorry but you haven't the gold!` |
| Weapons | `Here you are / may it serve / well!` $950E | `Osbert says: A fine choice!` | `Here you are may it serve well!` |
| Armour | `Here you are / may it serve / you well!` SHP4 $951A | `... says: A fine choice!` | `Here you are may it serve you well!` |
| Weapons, armour | `for sale?-` $953A | `Which wouldst you sell?` | `for sale?-` |
| Weapons, armour | `Thank you!` $95AE | `Fine!` (a sale) | `Thank you!` |
| Weapons, armour | `You don't own / one of those!` $957B | the same | unchanged |
| Weapons | `very well, then.` $94DD | `Osbert says: Fare thee well!` | `very well, then.` |
| Armour | `oh well, maybe / next time.` SHP4 $94E1 | `... says: Fare thee well!` | `oh well, maybe next time.` |
| Guild | `Anything else?` SHP5 $9512 | `Anything else?`, `Freddy says: See more?` | `Anything else?` (the guild only) |
| Grocer | `YE LOCAL GROCER` SHP1 $9400 | `Welcome to The Market` / `Max says: Good day, and Welcome friend.` | `YE LOCAL GROCER` |
| Grocer | `RATIONS: / 1g EACH, / How many?-` $9415 | `We have the best adventure rations, 1gp each.` / `How many rations would you like?` | `RATIONS: 1g EACH,` / `How many?-` |
| Grocer | `anything else?` $9460 | `Thank you.` / `Anything else?` | `anything else?` |
| Grocer | `OUT! YOU SCUM!` $9440 | `You can only afford N rations.` | `OUT! YOU SCUM!` |
| Grocer | `thanks, / come again!` $947B | `Goodbye. Come again!` | `thanks, come again!` |
| Pub | `WELCOME TO / THE PUB!` SHP0 $9400 | `Sam says: Welcome to Sam's Canteen` | `WELCOME TO THE PUB!` |
| Pub | `Here friend, / have a drink! / IT COST 7g / YOU PAY?-` $941E | `Here's a mug of our best. That'll be 7gp.` / `You pay?` | `Here friend, have a drink! IT COST 7g` / `YOU PAY?-` |
| Pub | `LEAVE MY SHOP! / YOU SCUM!!` $9466 | `Won't pay, eh. Ya scum, be gone fore ey call the guards!` then `See ya mate!` | `LEAVE MY SHOP! YOU SCUM!!`, no farewell after |
| Pub | `WHAT? CAN'T PAY!` $9492 | `It seems that you have not the gold. Good Day!` then `See ya mate!` | `WHAT? CAN'T PAY!`, no farewell after |
| Pub | the tips $94B0-$96D1 | `Sam says: Ambrosia, ever heard of it?` ... (vendor.xml) | the C64's ten lines, no speaker (two corrections above) |
| Pub | (a drink) | `Here ye arr.` before the tip | dropped: the C64 pours and speaks the tip |
| Pub | `another?` $9714 | `Somethin' else?` | `another?` (Y/N) |
| Pub | `'been a / pleasure!!` $9731 | `See ya mate!` | `'been a pleasure!!` |
| Guild | `THE GUILD` SHP5 $9400 | `Avast ye mate!` / `Shure ye wishes to buy from ol' Freddy?` / `Welcome to The Guild.` | `THE GUILD` |
| Guild | `WE HAVE:` / ` Keys-50g` / ` Torches-5/30g` / ` Powders-90g` / ` Gems-75g` / `YOUR NEED:` $9400 | `Freddy says: Good Mate! Ya see I gots:` / `A - Torches (5) for 30gp` ... / `Wat'l it be?` | `WE HAVE:` / ` Torches-5/30g` / ` Gems-75g` / ` Keys-50g` / ` Powders-90g` / `YOUR NEED:` (keyed by the first letter) |
| Guild | `I'm sorry, / but you have / not the funds!` $94E0 | `What? Can't pay! Buzz off swine!` then `See ya matie!` | `I'm sorry, but you have not the funds!`, no farewell after (LairWare GuildPay returns) |
| Guild | `Thank you, / come again!` $9465 | `See ya matie!` | `Thank you, come again!` |
| Guild | (none) | `Hmmm...Grmbl...` (Java's unreachable decline branch) | dropped |
| Healer | `CLERICAL HEALING` SHP2 $9400 | `Welcome unto The Royal Healer` / `Pendragon says: Peace and Joy be with you friend.` | `CLERICAL HEALING` |
| Healer | `SACRAMENTS: / 1-Curing, / 2-Healing, / 3-Resurrection, / 4-Recallings. / Your needs:` $9400 | `We can perform:` / `A - Curing for 100gp.` ... / `Your Need?` | the C64's, `1`-`4` |
| Healer | `Cure whom?-`, `Heal whom?-`, `Resurect whom-`, `Recall whom?-` $94EE-$960C | `Who is in need?` | the C64 prompt for the sacrament, before the price (ruling 14; `Resurrect whom?-` spelled right) |
| Healer | `A curing will / cost 100 g.p. / Wilt thou pay?`, `Healings cost / 200 g.p. ...`, `Resurrection / cost 500 g.p. ...`, `Recallings / cost 900 g.p. ...` $94B7-$95D8 | `A curing will cost thee 100 gp.` / `Wilt thou pay?` | `A curing will cost 100 g.p.` / `Wilt thou pay?` (and the others) |
| Healer | `Without proper / offerings I / can not help!` $9641 | (silent) declining to pay | `Without proper offerings I can not help!` |
| Healer | `I'm sorry but / thou hast not / gold enough.` $967F | `I see by thy purse that thou hast not enough gold. I cannot aid thee.` | `I'm sorry but thou hast not gold enough.` |
| Healer | `Fare thee well, / my children.` $947C | `Pendragon says: May thy life be guarded by the powers of good.` | `Fare thee well, my children.` |
| Oracle | `RADRION / PROPHET OF LIFE` SHP6 $9400 | `Radrion:` / `Prophet of Life!` (Dawn: `The Oracle:`) | `RADRION` / `PROPHET OF LIFE` (both oracles, as the C64) |
| Oracle | `How many 100g / do you offer?` $941D | `How may 100 gp is your offering?`, `Your offering? (0-9, in 100 gp units)` | `How many 100g do you offer?` |
| Oracle | `BE OFF!` $945F | `It seems thou hast not gold enough to pay!` | `BE OFF!` |
| Oracle | `And so the sage / said unto thee / 'If thou can / solve my rhyme,` $9477 | `And so the sage said unto thee, if thou can solve my rhyme..` (an offering of 0) | the C64's |
| Oracle | the rhyme $94BE-$96F3 | `Radrion says: You'll learn of marks and playing cards ...` (vendor.xml) | the C64's nine lines, no speaker (two corrections above) |
| Oracle | `More?` $9731, `goodbye` $974B | `More offering?`, `Fare thee well and good luck!` | `More?`, `goodbye` |
| Horses | `EQUINE EMPORIUM:` SHP7 $9404 | `Welcome friend!` | `EQUINE EMPORIUM:` |
| Horses | `-Horses cost,` / `00gp. will you / buy?` $941E-$9438 | `4-Horses cost 800g.p. Thou can have the best.` / `Wilt thou buy?` | `4-Horses cost, 800gp.` / `will you buy?` |
| Horses | `May you ride / fast and true!` $94A2 | `Here, a better breed thou shalt not find ever!` | `May you ride fast and true!` |
| Horses | `I'm sorry but / you haven't / the gold!` $9471 | `It seems thou hast not gold enough to pay!` then `Fare thee well!` | `I'm sorry but you haven't the gold!`, no farewell after |
| Horses | `Ah, too bad.` $9457 | `A shame, thou looks like thou could use a good horse!`, `Fare thee well!` | `Ah, too bad.` |
| All | (none) | `I cannot help thee with that.` / `ya` / `you` | nothing: a key that is no answer is ignored or ends the visit, as the C64 |

Kept from LairWare (rules the C64 does not have): `Not enough room!` (message 260) and `More gold than thou can carry! Sale cancelled.` (214).

Dropped 2026-12-09 (the Java dialogs' own lines, no C64 twin): the openers `May I interest you in some rations?`, `Like to see my goods?`, `Are you in need of help?`, `Can I interest thee in horses?`; `Take it?`, `Will ya buy?`, `Deal?` and the wares' vendor.xml descriptions before them; the sale's `Excellent!` list, `I will give you 800gp each.`, `I will give you 5gp for that Dagger.`, `You don't have that many swine!`; the pub's food (`What'll it be, Food er Ale?`, `Our specialty is Lamb Chops ...`, `How many plates would you like?`, `Here ye arr.`) and `Thank you, kindly!` (the C64's `Thank you,`); the healer's `There you are. Please be more careful next time.`, `thou art not in need of such service`, and the blood offer; the hints after a prompt (`(y or n)`, `(b or s)`, `(letter)`, `(f, a or n)`, `(0-9)`); the fallback shop in `screens/town.py` with its `Welcome to X!`, `Owner: Y` and `BOUGHT 5 TORCHES` lines (every vendor type has its dialog; an unknown one now says nothing).

## Not changed in this pass

- The Castle of Death fireball prints nothing, as on the C64 ($6E17-$6E27; the port's `A fireball strikes the party!` was dropped 2026-12-02). The Dawn line (`The mythical city of Dawn only appears during a double new moon!`) and the dungeon `Pass` for an unknown key: no C64 line was checked for them yet.
- The Ztats window, the party panel, the roster and the creator are our own screens and keep their own words. Their gear names are the C64's in title case ("Bow · Leather", "2-H Sword", user 2026-12-09); the messages keep the C64's capitals ("BOW READY").

## The message panel

**Changed 2026-12-19 (user):** the log wraps at the C64's sixteen columns at the same text size (half the panel's width, 260px, in the Barlow font), so the right half stays empty; the whirlpool and Time Lord texts keep the C64's own rows; the whirlpool's three passages wait for a key at "(more)"; the Ready, Wear and shop lists go one entry to a row, a page at a time. The widths and row counts below are from before that.

The window grows from 960x600 to 960x720 (`BASE_HEIGHT` 200 to 240). The map stays 528x528; the panel under it grows from 528x72 (3 rows) to 528x192 (8 rows at the same font size, 18). Lines now wrap to the panel's pixel width (520px) instead of 64 characters, since the C64's capitals ran past the edge (the whirlpool's first line was cut off). The longest messages meant to be read together, measured: the whirlpool's three texts 5 rows, a group spell killing eight 9 rows with the spell's name (11 with the `CAST SPELL!` and prompt echoes), the full Ready list 6 rows with its prompts, a chest with its trap and find 4 rows, the Time Lord 2. The roster and the creator are letterboxed at 960x600 inside the taller window; every `--tiles` set gets the same 8 rows.
