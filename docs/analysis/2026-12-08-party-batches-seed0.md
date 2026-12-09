# Random parties on world seed 0, both raid modes (2026-12-08)

How the present autoplay does with parties other than the standard one.
Commit `d2b3fe1`. World seed 0 throughout; party seeds 0 to 99, so each
party plays once in each raid mode. "Random-ish" is
`party_gen.generate_random_party` (a Wizard-book caster, a member who can
reach ALCORT, the best stats for each class, the best trap-evader first);
"truly random" is `generate_truly_random_party` (any race, class and
50-point split). Raw data: `traces/2026-12-08-parties-<kind>-<mode>-seed0-d2b3fe1/summary.json`
(not in the repo). No game crashed.

| Party | Mode | Won | Wiped | Step cap | Median winning game | Range |
|---|---|---:|---:|---:|---:|---|
| Standard (1 game) | Dungeon | 1 | | | 83,480 | |
| Standard (1 game) | Death Gulch | 1 | | | 79,088 | |
| 100 random-ish | Dungeon | 96 | 4 | 0 | 82,185 | 53,383 to 136,694 |
| 100 random-ish | Death Gulch | 92 | 7 | 1 | 97,445 | 66,952 to 181,789 |
| 100 truly random | Dungeon | 38 | 62 | 0 | 79,578 | 54,127 to 128,523 |
| 100 truly random | Death Gulch | 38 | 62 | 0 | 104,710 | 75,694 to 167,424 |

World seed 0 is slower than most for the standard party (the 100-seed
medians are about 71,000 and 74,000). The standard party's 99 and 95 of
100 are over 100 world seeds, so they are not directly comparable with
100 parties on one seed.

## Findings

1. **Random-ish parties do well in dungeon mode:** 96 of 100, at about the
   standard party's speed on this seed.
2. **Dungeon mode is the better mode for other parties.** Death Gulch mode
   lost four more random-ish parties and was slower for almost everyone:
   of the 91 random-ish parties that won in both, it was faster for 11
   (median 15,800 steps longer); of the 37 truly random, for 3 (median
   21,600 longer). The standard party went the other way on this seed.
3. **Truly random parties fail in the opening or not at all.** 59 of the
   62 losses ended with nobody above level 5, at the identical step in
   both modes; 25 were over within 5,000 steps. All were on the surface.
   The 2026-12-05 run on this seed had 39 of 100, on older code and the
   old stat rolls, so nothing since has helped or hurt them. A truly
   random party that gets past level 5 wins as fast as any other.
4. **For a truly random party, early magic goes with winning, early
   muscle with losing** (dungeon mode): winners started with 27.0 magic
   points and 95.1 Strength + Dexterity in total, losers with 19.5 and
   101.6. By quarter of Strength + Dexterity, lowest to highest: 12, 13,
   8 and 5 of 25 won. A correlation on one world seed; the cause is not
   traced. (A random-ish party starts with 62 Strength and 38 magic
   points; a truly random one averages 48 and 22.)
5. **Late wipes on the surface:** a few parties at levels 14 to 25 died
   while grinding or fleeing. Random-ish p74 (dungeon mode, step 75,882,
   levels 25/25/24/17) and p94 (Death Gulch mode); truly random p67 and
   p79 in both modes, p83 in dungeon mode, p98 in Death Gulch mode.

## Losses, random-ish

| Party | Dungeon mode | Death Gulch mode | Members |
|---|---|---|---|
| p84 | wiped 1,255, level 1 | the same | Elf Cleric, Fuzzy Cleric, Elf Druid, Dwarf Lark |
| p71 | wiped 2,001, level 1 | the same | Bobbit Thief, Dwarf Paladin, Elf Cleric, Fuzzy Lark |
| p70 | wiped 16,476, levels 5/5/5/3 | wiped 13,706, levels 6/6/6/3 | Elf Alchemist, Bobbit Wizard, Fuzzy Druid, Bobbit Cleric |
| p74 | wiped 75,882, levels 25/25/24/17 | won | Bobbit Thief, Dwarf Paladin, Human Lark, Elf Cleric |
| p94 | won | wiped 27,054, levels 14/11/11/7 | Elf Barbarian, Bobbit Druid, Human Lark, Fuzzy Illusionist |
| p16 | won | starved 148,770, levels 12/15/11/14 | Dwarf Illusionist, Dwarf Druid, Dwarf Illusionist, Elf Lark |
| p20 | won | starved 153,068, levels 14/11/9/9 | Fuzzy Thief, Bobbit Paladin, Fuzzy Alchemist, Fuzzy Wizard |
| p92 | won | starved 191,669, levels 14/13/11/9 | Bobbit Barbarian, Dwarf Fighter, Bobbit Ranger, Bobbit Alchemist |
| p67 | won | step cap, levels 25/25/24/25, all alive | Elf Thief, Dwarf Cleric, Bobbit Thief, Dwarf Wizard |

The three starvations are one pattern: on foot, no food, no keys, trying
to capture a ship. It matches the Death Gulch stranding dropped on
2026-12-08 (open-questions section 14); the positions were not checked.

## By class

Parties with at least one member of the class: won of parties, and the
median winning game.

| Class | Random-ish, dungeon | Random-ish, Death Gulch | Truly random, dungeon | Truly random, Death Gulch |
|---|---|---|---|---|
| Fighter | 24/24, 88,748 | 23/24, 105,781 | 13/32, 81,673 | 13/32, 115,096 |
| Illusionist | 27/27, 86,743 | 25/27, 113,180 | 11/32, 81,673 | 11/32, 120,802 |
| Ranger | 35/35, 78,469 | 34/35, 97,764 | 12/32, 84,257 | 11/32, 99,285 |
| Barbarian | 20/20, 90,574 | 18/20, 117,988 | 8/34, 77,350 | 8/34, 122,213 |
| Alchemist | 38/39, 81,622 | 36/39, 97,129 | 14/37, 79,578 | 14/37, 98,463 |
| Wizard | 33/34, 77,035 | 31/34, 93,802 | 6/30, 77,613 | 6/30, 106,045 |
| Druid | 38/40, 71,710 | 36/40, 85,190 | 15/28, 71,081 | 16/28, 86,254 |
| Paladin | 32/34, 84,529 | 32/34, 104,934 | 14/31, 80,250 | not taken down |
| Thief | 27/29, 86,722 | 26/29, 99,412 | 7/25, 76,025 | 7/25, 107,002 |
| Lark | 35/38, 82,387 | 34/38, 99,879 | 14/31, 79,100 | 13/31, 99,311 |
| Cleric | 32/36, 79,959 | 32/36, 93,460 | 21/32, 80,545 | 21/32, 105,430 |

Druid parties are the fastest in every column. A Cleric is the best
single thing a truly random party can have (66% won, against 20% with a
Wizard); among random-ish parties, where every party already has its
casters and the best stats, Cleric parties had the lowest share.
