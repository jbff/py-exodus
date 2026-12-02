# C64 Text Ledger

User ruling (2026-12-02): the C64 original's text (Ultima III, C64 disk, as catalogued from `u3gold.d64`) is the authority for what the game prints, where it reads right. LairWare stays the rules authority; its `Messages.plist` holds the same strings in the same order, which gives each C64 string its event. Our own affordances stay ours: the turn markers, the autoplay lines, the Book of Lore and quick-reference cards, the victory page.

C64 addresses are in the `ULT3`/`SUBS` binary unless a file is named (`SHNE`, `END`, `TLKA`-`TLKS`). Prompts that span two C64 lines print the first line and ask on the second (`Negate time!` then `WHOSE POWD?-`). The C64's 16-column line breaks are a narrow-window artifact: prose is reflowed, lists stay line-based.

## Corrections to the C64 data

| C64 | Shown | Why |
|-----|-------|-----|
| TLKE #5 `CE BE / WITH YOU.` | `PEACE BE WITH YOU.` | A bug on the 1983 disk: a terminator overwrote "\nPEA". TLKD #5 has the full line. |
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
| `KILLED!!!` $85F4 | `Serana falls!` | `KILLED!!!` | arena.py, resolver.py (cannon) |
| `-PILFERRED!` $867F, `-POISONED!` $86BC | `PILFERED!`, `POISONED!`, `Poisoned!`, `Electrified!`, `Fiery Hit!` | `PLR-n-PILFERED!`, `PLR-n-POISONED!` before the hit line; the rest dropped | arena.py, resolver.py |
| (none) | `Magic Blast!` (a monster's spell) | dropped: the hit line only | resolver.py |
| (none) | `Cannonball barrage!`, `Pirate cannonfire hits X (-n).` | `PLR-n-HIT!` per member hit | resolver.py |
| (none) | `Last One!` (a thrown dagger) | dropped | arena.py |
| `INVALID MOVE!` $808A | `X is blocked by terrain.` / `by an ally.` / `by Orc.` | `INVALID MOVE!` | arena.py |
| `North` ... $803C | `X moves north.` | `North` / `South` / `East` / `West` | arena.py |
| ` ATTACK / DIR-` $8188 | `Direction? (N,S,E,W):` | `DAGGER ATTACK DIR-` (the readied weapon's name) | combat_screen.py `_prompt_attack` |
| `NEGATE TIME!` $8110, `NONE LEFT!` | `Stop time with a powder!`, `None!` | `NEGATE TIME!`, `NEGATE TIME!` / `NONE LEFT!` | combat_screen.py |
| ` READY` $65C0, `NOT ALLOWED!` $65A6 | `Success!` / `Failed!` (Auto-Combat readying a weapon) | `DAGGER READY` / `NOT ALLOWED!` | arena.py |
| `READY A WEAPON!` $8128, `WEAPON-` | `-- Ready Weapon for X --`, the item rows, `Ready Weapon? (A-P):`, `Success!`/`Failed!` | `READY A WEAPON!`, one line of owned letters (ours), `WEAPON-`, then `DAGGER READY` / `NOT OWNED!` / `NOT ALLOWED!` | combat_screen.py, screens/member_prompts.py |
| `****VICTORY!****` $835A | `Victory!` | `****VICTORY!****` | combat_screen.py |
| `----PLAYER-n----` $7F91 | `X's turn.` | kept ours (turn marker, user ruling) | combat_screen.py |
| kept ours | `Press Enter to continue.` after a wipe, `Auto-combat ON/OFF` | kept: our dismissal and Auto-Combat lines | combat_screen.py |

Autoplay reads none of these lines (it reads only prompts, and the log for `not enough room`), so dropping the wound narration changed no autoplay code. The tests that quoted the old lines were updated.

## Letter commands

| C64 | Old | New | Where |
|-----|-----|-----|-------|
| `Attack-` $5233 | `Attack Direction? (N,S,E,W):` | `Attack-` | screens/overworld.py, screens/town.py |
| `NOT HERE!` | `You attack the empty air!`, `Funny, no response!`, `Can't!` (Unlock), `Not Here!` | `NOT HERE!` | overworld.py, town.py, dungeon_screen.py, special_commands.py, world/chests.py, world/dungeon.py |
| `Board` `<-WHAT?` $528F/$520F | `Board What?`, `Board: Can't!` | `Board <-WHAT?` | overworld.py, town.py |
| `Mount horse!` $52BC, `Board frigate!` $52DA | `Mount Horse!`, `Board Frigate!` | C64 | overworld.py, town.py |
| `X-it ` `craft` $6935/$695A | `Dismounted horse.`, `Disembarked frigate.` | `X-it craft` | overworld.py, town.py |
| `Fire` `DIRECT-` $59E0/$59F1 | `Fire Direct-`, `Invalid firing direction!` | `Fire DIRECT-`, `WHAT?` | overworld.py |
| `S / DESTROYED!` $5A7F | `Pirate destroyed!` | `PIRATES` / `DESTROYED!` | overworld.py |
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
| `DIR-` $61EE/$634C | `BRIBE> Direction? (N,S,E,W):` | `DIR-` | special_commands.py |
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
| `INVALID CMD!` $8CE7 | `No ladder up here!`, `No ladder down here!` | C64 | world/dungeon.py |
| `Klimb` $8D46, `Descend` $8D1B | `Climbed up to level N.`, `Climbed down to level N.` | C64 | world/dungeon.py |
| `MISTY WRITING:` $8E5E | `Misty Writings: X` | `MISTY WRITING:` / the line | world/dungeon.py |
| Time Lord $8EA0 | `You see a vision of the Time Lord. He says... There is only one way. ...` | the C64's, reflowed | world/dungeon.py |
| `ARGH!! A TRAP!!` $8F45 | `Pit!` | C64 | world/dungeon.py |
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

## The fallback shop

The generic shop in `screens/town.py` (for vendor classes the dialogs don't cover) keeps its flow and prompt (autoplay answers it), but its lines are the C64 shops': `Thank you, come again!` (SHP5), `I'm sorry but you haven't the gold!` (SHP3), `Here you are may it serve well!` / `... you well!` (SHP3/SHP4), `May you ride fast and true!` (SHP7, a horse), `WHAT?` for an unknown ware. Lines with no C64 twin take its style: `BOUGHT 5 TORCHES`, `BOUGHT 25 FOOD`, `SERANA HEALED` / `CURED` / `RESURRECTED`.

## Not changed in this pass

- **Shops** (`screens/vendor_dialog.py`, the C64's SHP0-SHP7): the shops still run the Java dialogs' flow and words. Their C64 text belongs to a different flow (`list (Y/N)?-`, `Buy or Sell?-`, `Your interest?-`, `AMOUNT-`), and autoplay's shop answers key on the Java prompts (`wouldst you sell`, `like to sell`, `deal`, `take it`, `wat'l it be`, `how many rations`, `food er ale`) in `autoplay/controller.py`, which other work is changing now. A follow-up should port the shop flows and their prompts together.
- The Castle of Death fireball prints nothing, as on the C64 ($6E17-$6E27; the port's `A fireball strikes the party!` was dropped 2026-12-02). The Dawn line (`The mythical city of Dawn only appears during a double new moon!`) and the dungeon `Pass` for an unknown key: no C64 line was checked for them yet.
- The Ztats window, the party panel, the roster and the creator are our own screens and keep their own words.

## The message panel

The window grows from 960x600 to 960x720 (`BASE_HEIGHT` 200 to 240). The map stays 528x528; the panel under it grows from 528x72 (3 rows) to 528x192 (8 rows at the same font size, 18). Lines now wrap to the panel's pixel width (520px) instead of 64 characters, since the C64's capitals ran past the edge (the whirlpool's first line was cut off). The longest messages meant to be read together, measured: the whirlpool's three texts 5 rows, a group spell killing eight 9 rows with the spell's name (11 with the `CAST SPELL!` and prompt echoes), the full Ready list 6 rows with its prompts, a chest with its trap and find 4 rows, the Time Lord 2. The roster and the creator are letterboxed at 960x600 inside the taller window; every `--tiles` set gets the same 8 rows.
