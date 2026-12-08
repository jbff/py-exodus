# Discovery mode: clue survey and reveal order

2026-12-08. A survey of every clue in py-exodus, read as a player who knows
nothing, and an order for learning them. It is the first part of a proposed
autoplay mode that plays "the long way": it may only act on what it has been
told or has seen. Nothing here is built.

All lines are quoted from the game data (`assets/maps/*.json`,
`assets/xml/vendor.xml`) and the screens. Positions are map coordinates.
"Needs" is what it takes to stand next to the speaker, worked out by a flood
from the town gate over the map tiles.

## 1. What the player must end up knowing

Thirteen facts win the game. Everything else is colour.

| # | Fact | Told by |
|---|---|---|
| F1 | Levels past 5 need the Mark of Kings | Lord British himself |
| F2 | Marks are got in dungeons, from hot metal; there are four, each with a use | Devil Guard, oracle |
| F3 | Guards can be bribed away | Moon |
| F4 | Moongates link places, by the moons | pub (30 gold), and seeing one |
| F5 | Dawn exists, when and where it appears | Britain, Moon, the jester in the fire |
| F6 | Exotics exist, are needed to win, and are dug up on isles | Britain, Grey, Dawn |
| F7 | Ambrosia lies beyond the whirlpool | Britain, Moon, pubs |
| F8 | Ambrosia's shrines hold the cards; Search them | Montor West, Moon, oracle |
| F9 | Exodus lies beyond the silver snake | Britain |
| F10 | The snake is passed by an invocation, with a Mark | Fawn, Devil Guard |
| F11 | The invocation is learned by praying in Yew's circle: EVOCARE | Fawn, Yew, the prayer |
| F12 | Four cards go into four panels: Insert | Montor East, Death Gulch |
| F13 | The order is Love, Sol, Moons, Death | the Time Lord, nowhere else |

## 2. Every clue, by source

### 2.1 Pubs

Every pub gives the same nine lines. A drink costs 7 gold; the line depends
on what is paid (paid / 10). All nine cost 450 gold. Pubs: Britain (two
barmen), Moon, Grey, Fawn, Devil Guard, Montor East, Montor West (two),
Dawn, Death Gulch.

| Paid | Line | Worth |
|---|---|---|
| 7-9 | Thank you, kindly! | nothing |
| 10 | Ambrosia, ever heard of it? | F7, a name only |
| 20 | Dawn, the city of myths & magic! | F5, a name only |
| 30 | The conjunction of the moons finds link! | F4 |
| 40 | Nasty creatures, nasty dark, sure thee ready, fore thee embark | dungeons are dangerous |
| 50 | None return or so I'm told from the pool dark and cold! | F7: the whirlpool |
| 60 | Shrines of knowledge, shrines of strength, all are lost into the brink! | F7 + F8: shrines are past the whirlpool |
| 70 | Fountains fair & fountains foul all are found in dungeons bowel | fountains heal or harm |
| 80 | EXODUS: Ultima III which is next? Now could it be. | nothing |
| 90 | Seek ye out the Lord of Time, and the one way is a sure find! | F13: who to ask |

### 2.2 The oracle

Two oracles, the same nine lines: Castle of Lord British (20,44, behind a
locked door: one key) and Dawn (36,48, open). An offering is 100 to 900
gold; all nine cost 4,500. Offering nothing gives the opening of the rhyme.

| Gold | Line | Worth |
|---|---|---|
| 0 | And so the sage said unto thee 'If thou can solve my rhyme, | |
| 100 | you'll learn of marks & playing cards & hidden holy shrines. | a table of contents |
| 200 | Of marks I say there are but 4 of fire, force, snake & king. | F2: the four names |
| 300 | Learn their use in Devil Guard, or death you'll surely bring. | points to Devil Guard |
| 400 | Shrines there are again but 4 to which you go and pray. | F8 |
| 500 | Their uses are innumerable and clues throughout I say | |
| 600 | The cards their suits do number 4, called sol, moon, death and love. | F12: the four names |
| 700 | Unto the Montors thou must go for guidance from above. | points to the Montors |
| 800 | To aid thee in thy cryptic search, to dungeons thou must fare. | F13 |
| 900 | There seek out the Lord of Time to help you if he cares.' | F13 |

The oracle is a paid index: it names the four marks and four cards and
says where the real clues are (Devil Guard, the Montors, a dungeon). The
only facts it alone gives are the names.

### 2.3 Townspeople

Mainland towns (walk from the start):

**Britain** (the town beside the castle)

| Who, where | Line | Needs | Worth |
|---|---|---|---|
| Wizard 32,4 (in the north wood) | QUEST YE UNTO LOST AMBROSIA! | nothing | F7 |
| Thief 44,18 (wood behind the shops) | ONLY WITH EXOTIC ARMS CAN YOU WIN | nothing | F6 |
| Thief 13,20 | EXODUS LIES BEYOND THE SILVER SNAKE! | nothing | F9 |
| Merchant 12,51 | 'DAWN' COMES EACH NEW PAIR! | nothing | F5: when |
| Thief 54,22 (in the armoury) | ROUND BACK! | nothing | look behind buildings |
| Cleric, Dupre, three jesters | IS IT NOT LOVELY / DRINK UP! / HO! HO! | | colour |

**Castle of Lord British**

| Who, where | Line | Needs | Worth |
|---|---|---|---|
| Lord British 32,14 | EXPERIENCE MORE! / THOU ART GREATER / SEEK YE, THE MARK OF KINGS! / NO MORE! | nothing | F1 |
| Jester 48,50 (on the lava of the torture room) | WEST-8, SOUTH-35, AND AWAIT DAWN! | a key, and the lava (burns without the Mark of Fire) | F5: where, exactly |
| Wise Cleric 49,10 | 4 CARDS, 4 SLOTS | across water; no way on foot found | F12 |
| Guard 43,32 | ENTER... IF YOU DARE! | nothing | |
| Cookie, Iolo, Gwino, Chuckles, Phantom Fighter | songs and food jokes | | colour |

The castle is at (45,18) and Dawn at (37,53): west 8, south 35. The jester's
directions are exact.

**Yew**

| Who, where | Line | Worth |
|---|---|---|
| Cleric 22,32 | SEARCH, AND YE SHALL FIND! | F8, weakly |
| Four clerics 45,45 / 51,45 / 45,51 / 51,51 | WELCOME TO THE CIRCLE OF LIGHT! | F11: the place |
| Ten clerics | BONIM ANIMA TEURI, AMEN! | colour |
| Four wandering clerics | KNOW YE WELL THY FOES!! | colour |
| Praying at the centre (48,48) | YELL 'EVOCARE' | F11: the word |

**Moon**

| Who, where | Line | Worth |
|---|---|---|
| Wizard 7,7 (in a wood, NW corner) | DAWN RISES IN THE DARK FOREST. | F5: where, roughly |
| Cleric 14,16 | SEEK YE, THE SHRINES OF TRUTH | F8 |
| Cleric 43,53 | I'VE BEEN BEYOND THE WHIRLPOOL! | F7 |
| Fighter 48,18 | <BRIBE> GUARDS! THEY WILL LEAVE! | F3 |
| Fighters, clerics, merchant, two daemons | TO ARMS! / PEACE BE WITH YOU. / WE ARE HONORED! / DEPART! OR DIE!!! | colour |

**Grey**

| Who, where | Line | Worth |
|---|---|---|
| Fighter 26,47 | EXOTIC CLUES FOUND AT DAWN! | F6: go to Dawn |
| Wizard 33,26 | ONLY EXOTICS WILL PROTECT FROM GREAT EVIL! | F6 |
| Four thieves | EVER SEEN, EXOTIC ARMS? | F6, a name only |
| Thieves, guards, jesters | YO! HO! HO! / WATCH IT BUB! / DON'T YOU WISH YOU WERE A JESTER! | colour |

**Montor East**

| Who, where | Line | Worth |
|---|---|---|
| Cleric 7,36 | <INSERT> CARDS INTO PANELS! | F12 |
| Cleric 7,28 | 4 CARDS, 4 PANELS | F12 |
| Three fighters | 'CARDS' / 'MARKS' / 'EXOTICS' ARE USEFUL! | the three things to collect |
| Jolly Joe, Baby Bob | | colour |

**Montor West**

| Who, where | Line | Needs | Worth |
|---|---|---|---|
| Fighter 53,30 | SEEK THE JESTER IN CASTLE FIRE! | nothing | F5: who knows where Dawn is |
| Thief 26,12 | <SEARCH> THE SHRINES! | bribe the gate guard, one key | F8 |
| Thief 38,16 | <SEARCH> FOR CARDS! | bribe the gate guard, one key | F8 |
| Guard 32,19 | NONE SHALL PASS! | nothing | a guard to bribe |
| Sentri, Shamino, a thief | | | colour |

**Dawn** (mainland, but only there while both moons are new)

| Who, where | Line | Needs | Worth |
|---|---|---|---|
| Wizard 57,56 (far SE corner, in the wood) | <DIG> UP EXOTICS | nothing | F6: the command |
| Wizard 56,57 | <DIG> CAREFULLY! | nothing | |
| Wizard 57,57 (the corner itself) | <DIG> ON ISLES | cannot be reached: the other two block him | F6: where |
| Wizard 46,46 | AMBROSIA AWAITS! | nothing | F7 |
| Five wizards | DAWN LASTS BUT A BRIEF MOMENT! | nothing | F5 |
| Wizard 8,32, wizard 43,47, four fighters | WELCOME, TO DAWN! / SEEK YE THY FORTUNE! / JOLLY GOOD DAY! | | colour |

Off the mainland:

**Fawn** (ship)

| Who, where | Line | Worth |
|---|---|---|
| Cleric 28,28 | 'INVOKE' THE SILVER SNAKE! | F10 |
| Cleric 52,13 | TO PASS YOU NEED A MARK! | F10 |
| Cleric 45,36 | <PRAY> FOR THE INVOCATION! | F11 |
| Cleric 28,36 | <PRAY> IN THE CIRCLE OF LIGHT! | F11: where |
| Cleric, thief | FAWN IS A NICE PLACE! / WELCOME TO FAWN, CITY OF THE SEA! | colour |

**Devil Guard** (moongate only: its land touches no open sea)

| Who, where | Line | Worth |
|---|---|---|
| Fighter 26,44 | 'MARKS' GAINED IN DUNGEONS! | F2 |
| Fighter 52,57 | HOT METAL LEAVES A 'MARK'! | F2: what to look for |
| Fighter 53,35 | THE KING FAVORS A 'MARK'! | F1 |
| Fighter 56,33 | A 'MARK' HELPS INVOKE THE SNAKE | F10 |
| Fighter 46,29 | 4 'MARKS', 4 USES! | F2 |
| Fighter 36,20 | SEEK YE THE DUNGEON OF FIRE! | F2: a dungeon by name |
| Thief 14,21 | MARK THEE WELL! | colour |

**Death Gulch** (ship)

| Who, where | Line | Needs | Worth |
|---|---|---|---|
| Fifteen guards | <BRIBE> ME TO ENTER! | some behind keys | F3 |
| Daemon 61,32 (on the lava, far east) | EXODUS IS FOUR AS ONE! | a key and the lava | F12/F13: all four cards, one act |
| Daemon 4,32 | BEGONE FOOL! | | colour |

**Castle of Death**

| Who, where | Line | Worth |
|---|---|---|
| Two daemons at the gate | ALL MAY ENTER, NONE SHALL LEAVE | |
| Balron 32,49 | CHOOSE WELL, YOUR WAY! | |
| Cleric 32,25 (past force fields) | SAVE ME, PLEASE!!! | |
| Rangers, thieves (keys and force fields) | DEATH IS HERE! / LEAVE, QUICKLY! | |

No clue here that is needed; by now it is too late for one.

### 2.4 Dungeon writing

Each level has one line. Most are warnings or names. The ones that say
something about the quest:

| Dungeon | Level | Line | Worth |
|---|---|---|---|
| Snake | 1 | CLUES TO FOLLOW! | read on |
| Snake | 2 | <INSERT> CARDS INTO EXODUS! | F12 |
| Snake | 3 | <SEARCH> THE SHRINES! | F8 |
| Snake | 5, 6 | DON'T DRINK! | fountains |
| Time | 1 | TIME AWAITS! | this is the Time Lord's dungeon |
| Time | 5 | TIME RUNS SHORT! | |
| Time | 8 | VERY NEAR NOW! | |
| Fire | 8 | CHAMBER OF FIRE! | the Mark of Fire is here |
| Perinian | 3 | NOT HERE! | |
| Mines | 8 | DRY HOLE | |

Snake level 4 has a line (DEATH BELOW!) and no writing tile, so it is never
read.

The rest, for completeness. Perinian: PERINIAN DEPTHS, GO BACK!, NOT HERE!,
QUARTER EACH!, DEATH AWAITS!, MAP WELL!, GREMLINS!, GO BACK!. Dardin:
DARDIN'S PIT!, SECRET SLIDES!, BEWARE TRAPS!, EVER ADVENTURE!, GREMLINS!,
CIRCLE DEATH!, COLOSSAL CAVERN!, TRAPS TO GOLD!. Mines: MINES OF MORINIA,
TERROR TUNNELS!, LONG MARCH!, MISTY MINES!, MINES OF MADNESS, G, T & G!,
DARK PREVAILS!, DRY HOLE. Fire: BEWARE, THE FIRES OF HELL!, TRAPPED DOOR!,
TWISTY MAZE!, WINDY WALK!, GREMLIN CITY!, DEVILS DEN!, GO BACK! PITS!,
CHAMBER OF FIRE!. Doom: WELCOME FOOLS, TO YOUR DOOM!!, SECRET CORNERS!,
TRAPS & TREASURE, BEWARE THE WINDS, DANGER!, MAP WELL!!!, REACH UP!, WINDY
SECRET. Snake: CLUES TO FOLLOW!, <INSERT> CARDS INTO EXODUS!, <SEARCH> THE
SHRINES!, (DEATH BELOW!), DON'T DRINK!, DON'T DRINK!, GREMLINS!, WINDY
GOLD!. Time: TIME AWAITS!, GREMLIN GOLD!, GOLDEN CENTER!, STAIR TO HEAVEN!,
TIME RUNS SHORT!, LONG MARCH!, TRAP!, VERY NEAR NOW!.

### 2.5 The Time Lord

Dungeon of Time, level 8, (1,1). Seen once:

> YOU SEE A VISION OF THE TIME LORD. HE TELLS YOU THE ONE WAY IS LOVE, SOL,
> MOONS & DEATH, ALL ELSE FAILS.

The only source of F13. The Dungeon of Time stands on a two-tile pocket in
the mountains beside Death Gulch, reached only by the moongate that opens
beside it.

### 2.6 What the game says when you do the thing

Feedback that confirms a guess: `EXOTICS!` on a good dig, `A CARD, WITH
STRANGE MARKS!` on a good search, `WELCOME TO THE SHRINE OF <STAT>` at a
shrine, `NOT HERE!` / `NO EFFECT!` on a wrong one. Lord British's four
answers. A discovery player learns as much from these as from talk.

## 3. How the clues chain

```
Lord British: SEEK YE, THE MARK OF KINGS ─┐
Oracle 300: learn their use in Devil Guard ┼─> Devil Guard (by moongate)
Pub 30: the moons find link ───────────────┘      │
                                                  ├─> marks are in dungeons, from hot metal
                                                  ├─> the Dungeon of Fire
                                                  └─> a mark helps invoke the snake

Britain: DAWN COMES EACH NEW PAIR ─┐
Moon: DAWN RISES IN THE DARK FOREST ┼─> Dawn ─> <DIG> UP EXOTICS (on isles) ─> ship ─> the Exotics
Montor W: SEEK THE JESTER IN        │
   CASTLE FIRE ─> WEST-8, SOUTH-35 ─┘
Grey: EXOTIC CLUES FOUND AT DAWN ───┘

Britain: QUEST YE UNTO LOST AMBROSIA ─┐
Moon: BEYOND THE WHIRLPOOL ───────────┼─> ship into the whirlpool ─> Ambrosia
Pub 50, 60 ───────────────────────────┘        │
Montor W: <SEARCH> THE SHRINES / FOR CARDS ────┴─> the four cards

Britain: EXODUS LIES BEYOND THE SILVER SNAKE ─┐
Fawn: INVOKE THE SNAKE, YOU NEED A MARK ──────┼─> Mark of Snake + EVOCARE
Fawn: PRAY IN THE CIRCLE OF LIGHT ─> Yew ─────┘

Montor E: INSERT CARDS INTO PANELS ─┐
Pub 90 / Oracle 900: the Lord of Time ─> Dungeon of Time (by moongate) ─> LOVE, SOL, MOONS, DEATH
```

## 4. A reveal order

Ordered by what each clue unlocks and when the party can use it. The
gating facts are what the world allows, not just what is tidy:

- Mainland, on foot: Castle of Lord British, Britain, Yew, Moon, Grey, both
  Montors, Dawn, and the dungeons Perinian, Dardin, Mines, Fire and Doom.
- Ship: Fawn, Death Gulch, the Dungeon of the Snake, the isles, the
  whirlpool, the Castle of Death.
- Moongate only: Devil Guard and the Dungeon of Time.

### Stage 1: the home towns (level 1-2, no money)

Free talk in Britain and the castle.

1. Lord British: EXPERIENCE MORE! The loop of the whole early game.
2. EXODUS LIES BEYOND THE SILVER SNAKE! The goal, named.
3. ONLY WITH EXOTIC ARMS CAN YOU WIN. A thing to find.
4. QUEST YE UNTO LOST AMBROSIA! A place to find.
5. 'DAWN' COMES EACH NEW PAIR! Kept for later; means nothing yet.
6. ROUND BACK! Teaches the habit that finds the hidden speakers.

Unlocks: a list of open questions (snake, Exotics, Ambrosia, Dawn).

### Stage 2: the first wall (level 5, wanting 6)

7. Lord British: SEEK YE, THE MARK OF KINGS! Arrives by itself when the
   first level-5 member asks to rise. The first hard need.
8. Pub, 30 gold: the conjunction of the moons finds link. Cheap, and by now
   the party has seen a gate come and go.
9. Pub, 40 and 70: dungeons are dangerous; fountains help and harm.

Unlocks: a reason to enter dungeons. The Mark of Kings is on level 1 of
Perinian, so the nearest dungeon answers the need without another clue.
The cheap route to "what is a mark" is to go in and touch the hot rod.

### Stage 3: walking the mainland (levels 5-8, a few hundred gold)

Yew, Moon, Grey and the Montors, in whatever order the walking gives.

10. Moon: <BRIBE> GUARDS! THEY WILL LEAVE! Opens Montor West's rooms and,
    later, Death Gulch.
11. Montor East: CARDS, MARKS, EXOTICS ARE USEFUL. The shopping list.
12. Montor East: 4 CARDS, 4 PANELS; <INSERT> CARDS INTO PANELS!
13. Grey: EXOTIC CLUES FOUND AT DAWN! Dawn now matters.
14. Moon: DAWN RISES IN THE DARK FOREST.
15. Montor West: SEEK THE JESTER IN CASTLE FIRE!
16. Castle jester (one key, and a walk over lava): WEST-8, SOUTH-35, AND
    AWAIT DAWN!
17. Montor West, behind the guard (100 gold and two keys): <SEARCH> THE
    SHRINES! <SEARCH> FOR CARDS!
18. Moon: SEEK YE, THE SHRINES OF TRUTH; I'VE BEEN BEYOND THE WHIRLPOOL!
19. Yew: WELCOME TO THE CIRCLE OF LIGHT! Noted; no use yet.

Unlocks: Dawn (when and where), and the whole card plan except the order.

### Stage 4: Dawn (needs stage 3; a double new moon)

20. Dawn: <DIG> UP EXOTICS, <DIG> CAREFULLY!, then, after the fight
    section 8 describes, <DIG> ON ISLES.
21. Dawn: AMBROSIA AWAITS!
22. Dawn's oracle, as gold allows. 200 (the four marks) and 600 (the four
    cards) are the two worth buying; 300 and 700 only confirm.

Unlocks: the reason to want a ship.

### Stage 5: the ship (levels 8-12)

23. Dig on the isles: the Exotics. Needed last, but they are also the best
    weapon and armour in the game, so early is right.
24. Fawn: 'INVOKE' THE SILVER SNAKE! TO PASS YOU NEED A MARK! <PRAY> FOR
    THE INVOCATION! <PRAY> IN THE CIRCLE OF LIGHT!
25. Back to Yew, pray at the centre: YELL 'EVOCARE'.
26. Pub, 50 and 60: the pool, and the shrines lost into it. Confirms the
    whirlpool before the party risks the ship on it.

Unlocks: Ambrosia, and the word for the snake. EVOCARE can wait until the
end, but Fawn is a short sail and Yew is on the way home, so it costs
little to finish here.

### Stage 6: the marks (levels 10-15)

27. Devil Guard, by moongate: MARKS GAINED IN DUNGEONS, HOT METAL, 4 MARKS
    4 USES, A MARK HELPS INVOKE THE SNAKE, SEEK YE THE DUNGEON OF FIRE!
28. Dungeon of Fire, level 8: Fire and Force.
29. Dungeon of the Snake: CLUES TO FOLLOW!, <INSERT> CARDS INTO EXODUS!,
    <SEARCH> THE SHRINES!, and the Mark of Snake on level 8.

Devil Guard is the town of marks and the hardest to reach, which is why
it sits here and not in stage 2. A party that got the Mark of Kings by
walking into Perinian does not need it for that; it needs it for Fire and
for the link between marks and the snake.

### Stage 7: Ambrosia

30. Through the whirlpool; Search the four shrines; raise stats while
    there.

### Stage 8: the order, then the end

31. Pub, 90 gold, or oracle, 800 and 900: seek the Lord of Time.
32. Dungeon of Time, by moongate: TIME AWAITS! on level 1 says this is
    the place; the Time Lord on level 8 gives LOVE, SOL, MOONS & DEATH.
33. Death Gulch, optional: EXODUS IS FOUR AS ONE!
34. The snake, EVOCARE, the Castle of Death, the four cards.

## 5. What no clue tells you

A discovery player has to find these by looking or trying:

- **Where anything is.** No line gives a town's or dungeon's position
  except the jester's Dawn. The original shipped a cloth map; discovery
  mode needs either that map as given knowledge or real exploration.
- **Which isles.** ON ISLES is all there is. Ten small islands a ship can
  reach hold 74 tiles between them; the two that matter are two-tile
  islands at (33,3) and (19,44). Digging each tile is feasible.
- **Where the Mark of Snake is.** No one sends you to the Dungeon of the
  Snake. Its name, shown on entering, and its first writing, CLUES TO
  FOLLOW!, are the pull; so the party has to have found it (by ship, or
  by the gate beside it).
- **Where the Time Lord is.** "To dungeons thou must fare." The name of
  the dungeon, shown on entering, and TIME AWAITS! are the pull.
- **Where the moongates go.** The pub line says they link. The eight
  sites and the rule have to be mapped by stepping through.
- **That ships are taken from pirates.** From the Book of Lore, not the
  game.
- **Which mark does what.** "4 marks, 4 uses", and the names. Kings is
  given by Lord British; Fire, Force and Snake are guessed from the names
  and proved by walking in.
- **That shrines raise stats.** Found on entering one.
- **That only Exotics work in the Castle of Death.** Said twice, loosely.

## 6. Oddities found

1. **<DIG> ON ISLES cannot be heard without a fight.** The wizard stands
   in the walled corner of Dawn at (57,57); the two other dig wizards
   stand on his only two open sides and never move. Checked 2026-12-08:
   the C64's Dawn map is tile for tile ours (0 of 4,096 differ) and its
   three wizards are at the same squares, all set to stand still;
   LairWare loads the same map and people, and its talk reaches one
   square only (two across a shop counter). So in both originals the
   line is heard only after one of the flanking wizards is killed. A
   fight in a town turns every guard on the party for the rest of the
   visit; Dawn's eight guards stand at the west gate, the wizards in the
   far south-east corner, and the town is whole again on the next entry.
   Dawn is walled all round with that gate the only way out. See section
   8 for what was decided.
2. **The Wise Cleric (4 CARDS, 4 SLOTS)** stands on a pocket of grass in
   the castle's north-east, cut off by water and walls. I found no way to
   him on foot. Montor East says the same thing, so nothing is lost.
3. **Lord British's talk line is the jester's.** Both carry line 1 (WEST-8,
   SOUTH-35); Lord British never says it because his talk is the level
   check.
4. **Lines no one says.** Yew's and Death Gulch's data carry four lines
   each left over from Moon and Fawn, and Ambrosia carries Britain's
   eight; no person there is set to speak them.
5. **Castle Fire.** Montor West's line calls the place "Castle Fire";
   the jester it means stands in the fire in the Castle of Lord British.
   A naive reader could take it for the Castle of Death. (The line stays
   as the C64 has it.)
6. **Death Gulch's daemon** (EXODUS IS FOUR AS ONE!) needs a key and a
   walk over lava for a line that only hints.

## 7. Thoughts on a discovery-mode autoplay

**Knowledge as state.** Give the autoplay a notebook: a set of facts
(F1-F13 and the smaller ones), each false until a line that carries it has
been shown in the message window, or the thing has been seen. Goals are
gated on facts, not on the plan's order: no digging before F6, no sailing
into the whirlpool before F7, no EVOCARE before the prayer, no cards
before the Time Lord. The existing goals and routing stay; what changes
is what the planner is allowed to want.

**Clue lines map to facts in a table.** A fixed table (line text to fact)
is honest enough: it is the reading a player does. It should record the
source, so the notebook can be shown on screen ("heard in Moon: ...").
That panel would be the fun part to watch.

**Three kinds of ignorance.**
- *Quest knowledge* (the thirteen facts): always gated. This is the mode.
- *Geography* (where towns, castles and dungeons are): given (section 8).
  The moongates' links and the dig isles are not on the cloth map and
  stay to be found.
- *Interior knowledge* (dungeon layouts, where the rod is on level 8,
  where a town's speakers stand): the present autoplay knows all of it.
  Talking to everyone in a town is cheap to do honestly (walk to each
  person in sight, look round back). Dungeons are the hard case; a first
  version could keep the known layouts and only gate *which* dungeon it
  has a reason to enter.

**Curiosity needs a rule.** A naive player talks to everyone, pays the
barman a little more each time, and tries the oracle when rich. On first
entering a town, a TALK_TO_ALL goal; at pubs and oracles, the buying in
section 9.

**Trial and error is part of it.** Some facts come only from trying:
touching the rod, stepping into a gate, entering a shrine, digging on an
isle. The mode needs an "experiment" goal for a thing seen and not
understood, with a danger check (a force field without the mark costs 99
HP; a wrong card, or a right card out of
  order, kills the member who inserts it).

**It conflicts with two standing autoplay rules, both solvable.**
- No town fights: ON ISLES needs one, in Dawn. Decided: the one
  exception, as section 8 sets out.
- Towns reset on entry: bribed guards come back, so Montor West's rooms
  cost 100 gold and two keys on each visit; the mode should take both
  lines in one visit.

**What it will cost in steps.** The order is forced into more travel:
Dawn's double new moon is a wait, Devil Guard and the Dungeon of Time
need gate timing, and the oracle needs gold the present autoplay spends
on gear. I would expect games well over the present 71,000 steps, and
some new ways to fail (waiting on Dawn with food running down). A
couple of seeds will show it; no batch until asked.

**The smallest first version.** Map given, interiors known, quest facts
gated, talk-to-all in towns, pub lines bought, a notebook panel. That is
a planner change and a table, with no change to navigation or combat,
and it already plays visibly differently: it goes to Dawn before it
digs, to Fawn and Yew before the snake, and to the Time Lord before the
cards.

## 8. Decisions (user, 2026-12-08)

1. **Geography is given.** The mode knows the map as the cloth map
   showed it: where the towns, castles and dungeons are.
2. **The Book of Lore is known:** ships are taken from pirates, what
   moongates are, what the commands do.
3. **Every pub line and every oracle line is bought.** Choosing which to
   buy would assume the answer. Schedule in section 9.
4. **<DIG> ON ISLES is heard the originals' way: by killing a wizard.**
   Dawn stays as the C64 and LairWare have it. Without ON ISLES a player
   would not know to dig on isles at all and would be digging across
   Sosaria, so the line has to be heard. The mode does it for a reason
   it can show:
   - it hears <DIG> UP EXOTICS and <DIG> CAREFULLY! and sees a third
     wizard it cannot reach;
   - the notebook holds an open question, "dig where?";
   - only then does it attack one of the two flanking wizards, talk to
     the third, and leave.
   This is the one exception to "no town fights": in Dawn, once a game,
   and only with that question open.

   **Getting out.** Dawn is walled all round, from (5,5) to (58,58), with
   one opening on the west side at rows 29 to 35. The eight guards stand
   just inside it, four on each side; the wizards' corner is about fifty
   columns away at the other end. After the fight the guards hunt the
   party for the rest of the visit, and the only way out is that
   opening. Three ways, none tested:
   - *Slip past:* the guards leave their posts to come for the party,
     and the middle of Dawn is open grass, so the party circles round
     them to the opening. A guard that gets next to the party starts a
     fight.
   - *Bribe:* the bribe removes a guard for 100 gold, hostile or not, so
     at most 800 gold clears all eight. Moon's <BRIBE> GUARDS! THEY WILL
     LEAVE! is heard before Dawn (stage 3), so the mode knows it can.
   - *Fight:* a guard has 128 base hit points to a wizard's 112, and
     there are eight. Expected to go badly at the level the party
     reaches Dawn.

   Plan: slip past, and bribe a guard that blocks the opening. This is
   the riskiest single step of the mode; try it on a seed or two by
   itself before anything is built on it.

## 9. Buying the pub and oracle lines

A naive player does not know what a payment buys, so both are bought
upward from the cheapest, one step at a time. That is also the cheapest
honest order.

**Pubs** (450 gold for the nine): at any pub, buy the next unheard line
when the gold left over keeps the party fed and equipped. One payment of
100 after the 90 line shows there is nothing more (it buys only "Thank
you, kindly!"), and the buying stops.

| Lines | By when | Why then |
|---|---|---|
| 10, 20, 30 | stage 2 | names, and the moons: 60 gold, and moongates matter from here |
| 40 to 70 | stage 3 | dungeons, fountains, the whirlpool and its shrines, before the ship |
| 80, 90 | stage 5 | the Lord of Time: not needed until stage 8, but cheap |

**Oracle** (4,500 gold for the nine; the question takes one digit, so 900
is plainly the top): the castle's oracle is behind one locked door, so it
opens with the first key; Dawn's is open.

| Lines | By when | Why then |
|---|---|---|
| 100, 200, 300 | before stage 6 | the four marks and "Devil Guard": 600 gold, and it is what sends the party through a gate to Devil Guard |
| 400 to 700 | before stage 7 | shrines and cards before Ambrosia: 2,200 gold, a real saving-up |
| 800, 900 | before stage 8 | the Lord of Time: 1,700 gold |

Two gates follow from this:
- The Dungeon of Time is not entered for the Time Lord until a line has
  named him (pub 90, or oracle 900).
- The Castle of Death is not entered until all eighteen lines are in the
  notebook. This is the rule that makes the mode buy everything, and it
  puts about 5,000 gold of clues on top of what the present autoplay
  spends.

## 10. Filling in the design (2026-12-08)

What can be pinned down now, and how well each part is likely to work.
The guide throughout: gate what the party *wants*, not how it walks or
fights. Every piece that touches navigation or combat is a piece that can
break 99-of-100 play; every piece that only adds a reason, an errand or a
purchase is cheap and safe.

### 10.1 The notebook

One object, saved with the game:

- **Facts:** the thirteen of section 1 and the smaller ones (names of the
  marks and cards, "bribe", "dig", "search", "insert", "pray").
- **Lines heard:** every line shown, with where and from whom. A fixed
  table maps a line to the facts it carries.
- **Open questions:** a fact wanted and not held ("dig where?", "what
  order?", "where is the Lord of Time?"). A question names its leads:
  places or people the notebook has been pointed to.
- **Places known:** levels peered, isles dug, gate hops taken, towns
  canvassed, who could not be reached and why (door, guard, lava).

The notebook panel on screen shows the last few entries and the open
questions. It is what makes the mode watchable.

### 10.2 What gates what

| Goal (today's, or new) | Not before |
|---|---|
| GRIND_AND_LEVEL, OUTFIT, food, healing | free, as now |
| GET_MARK_KINGS | Lord British has asked for it |
| DIG_EXOTICS | "dig" + "Exotics" + ON ISLES |
| SAIL_WHIRLPOOL | Ambrosia is beyond the whirlpool (two of: Moon, pub 50, pub 60) |
| Search at a shrine | <SEARCH> THE SHRINES / FOR CARDS (Montor West or the Snake's writing) |
| GET_REMAINING_MARKS (Fire, Force) | marks are in dungeons + the Dungeon of Fire named |
| Mark of Snake | "a mark helps invoke the snake" (or the oracle's four names) |
| Pray in Yew (new) | Fawn's two <PRAY> lines |
| Yell EVOCARE | the prayer's answer |
| Time Lord trip (new) | pub 90 or oracle 900 |
| Insert the cards | <INSERT> + the Time Lord's order |
| CONQUER_EXODUS | all of the above, and all eighteen bought lines |

New goals: CANVASS_TOWN (talk to everyone), BUY_PUB_LINE, BUY_ORACLE_LINE,
BUY_GEMS, SCOUT_DUNGEON, WAIT_FOR_DAWN, DAWN_WIZARDS, SEARCH_ISLES,
PRAY_YEW, SEEK_TIME_LORD.

### 10.3 What the party does when it has no lead

The order of section 4 should come out of the gates, not be scripted.
When no quest goal is open, the party is curious, in this order:

1. Canvass the nearest town it can reach and has not canvassed (the
   level it dares to walk at is the present grind rule's business).
2. Go back to a person it could not reach, once it has what he needed
   (a key, 100 gold for a guard, the Mark of Fire for lava).
3. Buy the next pub line, then the next oracle line, when gold allows.
4. Grind.

With the map given this yields Britain and the castle, then Yew, Moon,
Grey, the Montors by distance, Dawn when the clues point there, and the
ship towns once there is a ship. Devil Guard comes when the oracle's 300
line or Lord British's demand makes a lead of it.

### 10.4 Towns

Honest part: the party must walk to each person and talk, and must hear
the line on screen for it to count. Conceit: it knows where the people
stand, including the ones in the woods. A real player finds those by
wandering; simulating that search is line-of-sight work for no visible
gain. Shop merchants are traded with as now; everyone else is spoken to
once, lines or no lines, since a naive player cannot tell who has one.
Likely to work well: the controller already walks to merchants and talks;
this is the same act with more targets. Wanderers move, so a target is
chased for a bounded number of steps and then left for the next visit.

### 10.5 Dungeons: gems

Recommended: **a level is known once a gem has been peered on it.** Not
exploration.

- Known levels are walked exactly as today. An unknown level is entered
  only to peer it. No gem in hand and an unknown level ahead: leave and
  BUY_GEMS (75 gold; Grey on the mainland, Dawn, Fawn, Devil Guard).
- What the gem shows is what the notebook learns: ladders, the rod, the
  Time Lord's square. So finding a mark is a scout: peer level 1, look
  for a rod, go down, peer again. Which mark a rod gives is learned by
  touching it.
- Which dungeon: by name where a clue or a need matches a name on the map
  (Fire; Snake for the Mark of Snake; Time for the Lord of Time). For the
  Mark of Kings there is no name, so the nearest dungeon, level by level:
  from the castle that is Dardin (rod on level 2), not Perinian.
- Cost: the quest needs about 26 levels peered (2 in Dardin, 8 each in
  Fire, Snake and Time), near 2,000 gold, plus a few shallow levels for
  the gold raids.
- Autoplay peered a gem on every level until 2026-11-23, when it was
  taken out as a conceit because navigation never used it. Here it is
  the opposite: the peer is what navigation is allowed to use.

How well: good. It is a purchase and a gate in front of code that
already works. To check before building: that the gem view shows rods and
the Time Lord, and what it shows of secret doors.

**Exploration instead** (a level known only where the party has been)
would need a seen-set per level, a frontier walk in the dark with
torches going out in the winds, secret doors, pits and traps met blind,
and a blind search of level 8 for a rod. It would take the dungeon code
from proven to new, lengthen every dungeon visit several times over, and
kill parties in ways that have nothing to do with clues. Not
recommended, now or as a second step.

The same gem can serve Ambrosia: one peer shows the four shrines, which
is how a player with the Book of Lore would find them. Towns could use
it too (a gem shows the people in the woods) but 75 gold a town for
something section 10.4 already allows is not worth it.

### 10.6 The isles

After ON ISLES: one member digs on each tile of each island, smallest
island first, until EXOTICS! comes twice; then every member digs there.
The two sites are both on two-tile islands, and the seven smallest
islands hold 15 tiles, so this is short. A new search loop over a list
of tiles from a ship; the dig itself exists. Likely to work.

### 10.7 Dawn

Not a waiting problem: the moons' whole cycle is 96 turns on Sosaria and
Dawn is open for 4 of them, so the party stands beside (37,53) for at
most 96 turns. The work is inside: canvass, the oracle, the two wizards,
the fight, the third wizard, and out past the guards (section 8). The
fight and the escape are the only place in the mode where new combat
behaviour is needed, and the only real unknown. Try it alone first.

### 10.8 Moongates

The weakest fit. The trip planner today knows the whole table. Two ways:

- *Known:* the rule (a gate stands where one moon says and leads where
  the other says) is treated as Book of Lore knowledge. No new code.
  Devil Guard and the Dungeon of Time are then gated by reasons only.
- *Learned:* a hop may be planned only after the party has taken it;
  the notebook holds "this phase leads there" for the eight phases, and
  an errand of stepping through gates to see where they go fills it.
  Honest, and fun to watch, but it strands the party on the three small
  gate pockets while it waits for the gate to come back, and it puts new
  rules into the trip planner, which every journey depends on.

Suggested: known in the first version, learned as a later step if the
rest holds up. To settle: what the Book of Lore itself says about where
gates lead (its text is not in the repo).

### 10.9 Trying things

A few facts come only by doing: touching a rod, entering a shrine,
stepping into a force field or onto lava. The first three are safe
enough to do when met (the rod already has an HP rule). Fields and lava
are not experiments: the party stays off them until a mark's use is
known, which for Force and Fire is the name plus the first safe step
after holding the mark.

### 10.10 A test that it cannot deadlock on knowledge

The clue graph is fixed data, so a unit test can prove it closes:
start with nothing, the mainland and no ship; repeatedly add every line
whose speaker can be reached with what is held and every goal whose
facts are held; assert the Castle of Death is reached. If a later change
moves a person or a gate rule so that the mode would stall, the test
fails instead of a batch quietly starving. Cheap, and it should be the
first thing written.

In play, a party with open questions and no lead says so in the trace
("DISCOVERY: no lead for <question>") and grinds; it never falls back to
knowing.

### 10.11 How well each part should work

| Part | New code touches | Confidence |
|---|---|---|
| Notebook, line table, panel | planner, UI | high |
| Goal gates | planner | high |
| Clue-graph test | tests | high |
| Canvassing towns | controller (talk errand) | high |
| Pub and oracle buying | controller (two dialogs) | high |
| Praying in Yew, Time Lord trip | controller (small errands) | high |
| Gems for dungeons and Ambrosia | planner, nav gate | good |
| Isle search | controller (ship errand) | good |
| Dawn fight and escape | town fights, escape | uncertain: test first |
| Moongates learned | trip planner | uncertain: later, or never |
| Dungeon exploration, map fog, searching towns by sight | everything | poor: not planned |

Overall: the mode is mostly reasons and errands laid over an autoplay
that already wins, so most of it should work. It will be much slower (a
dozen towns canvassed, about 5,000 gold of clues, 2,000 of gems, the
Time dungeon to level 8, which today's game never visits), and the gold
has to come from more raiding. Expect a lower win rate than 99 of 100,
from the Dawn fight and from the longer game; how much lower is for a
couple of seeds to say.

### 10.12 Build order

1. The clue-graph test and the notebook (no behaviour change).
2. Gates, canvassing, pub and oracle buying, Yew, the panel. Dungeons
   known, gates known, isles known once ON ISLES is "heard" by a stub.
   A couple of seeds.
3. Dawn: the wizards, the fight, the way out. A couple of seeds on this
   alone.
4. Gems. The isle search.
5. Moongates learned, if wanted.

### 10.13 Decided (user, 2026-12-08)

1. **Dungeons by gems**, as section 10.5: a level is known once a gem
   has been peered on it. No exploration. Ambrosia's shrines by a gem
   too.
2. **Moongates known** in the first version (where each leads is not
   something the party has to learn). Learning them by stepping through
   stays a possible later step.
3. **Towns:** the party knows where people stand and must go to each
   and hear the line.
