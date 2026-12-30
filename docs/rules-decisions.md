# Rules decisions

Where the versions of Ultima III disagree, these are py-exodus's choices and what they are based on. LairWare is LairWare's Mac port, and GBC the Game Boy Color version.

| Decision | Basis |
|---|---|
| Combat, trap and chest-gold numbers (location bonus, acid and bomb traps, armour roll, monster hit, chest gold) use the original's decimal values | C64, NES and GBC agree; LairWare read the C64's decimal constants as binary |
| The player's to-hit roll and the strength term of player damage | LairWare, NES and GBC agree; the C64's to-hit roll is a 1983 bug (DEX 41+ always hits) |
| Stealing uses the C64's roll; the Alchemist keeps its bonus | C64 for the roll; the Book of Lore, LairWare and GBC for the bonus |
| The Castle of Death's fireball | C64 (GBC agrees) |
| A swing at empty air prints `MISSED!` | C64 |
| A shrine asks for another offering after `SHAZAM!` | C64 (LairWare takes one offering a visit) |
| Perinian Depths level 4 has empty floor at (15,6) | C64 (its four mirrored quarters all have floor there) |
| Messages, prompts and shop talk | C64's text, with a few slips in its data corrected (Faun to Fawn, some misspellings and stray fragments) |
| No spell menu: cast by the spell's letter from the spell book | C64 |
| A spell cast in the wrong place or on the wrong target spends its MP and prints `FAILED!`; a heal on a member who can't use it spends its MP for nothing | C64 and LairWare |
| In a fight, `M.P. TOO LOW!` and `NOT A MAGE!` cost the member's turn | C64 (LairWare charges only the first) |
| The light spells can be cast anywhere, and one cast in a dungeon fight burns on after it | C64 and LairWare |
| Of two members equally near, a monster goes for the later in line | C64 (LairWare the earlier) |
| Inserting a Card asks for a direction first | C64 and LairWare |
| The dungeon travel spells land on any row or column as likely | C64 (LairWare's dice favour the first row and column) |
| A party can back through a dungeon door | LairWare (the C64 refuses it) |
| Mittar, Sanctu and Sanctu Mani roll the C64's dice (16-31 or 48-55, 11-30, 21-100) | C64 (LairWare's each reach one further); a Sanctu Mani of 100 heals 100, not the C64's 0 |
| Mentar does twice the caster's INT | C64 (LairWare uses INT once) |
| A ration lasts exactly 10 ticks; a starving member loses 5 HP every 10th tick | C64 (LairWare: 9.9 ticks, and 5 HP every tick) |
| Druids regain 2 MP per tick | The Book of Lore |
| New characters own a Dagger and Cloth armour but must ready and wear them | C64 (LairWare readies them) |
| Names have up to 13 letters, always in capitals | The Book of Lore (LairWare allows 12) |
| Casters start with full MP | py-exodus choice (the C64 and LairWare start at 0) |
| Eight guards answer a fight in town | The original; other townsfolk come alone, as in LairWare |
| Wandering monsters come at the C64's chance (6 in 256 a turn) and odds, among the monsters the party's average level is ready for, measured by the original's XP values; from level 6 every type wanders | py-exodus rule (LairWare limits a weak party to Orcs, Thieves and Skeletons); a new game starts with none, as in LairWare |
| Monster names (Brigand, Goblin, Devil and the rest) follow the C64: chosen when printed, by the party's position; a pirate ship's crew are Thieves | C64 (LairWare rolls the name when the monster appears) |
| The dungeon's encounter and monster rolls | C64 (LairWare's dice each run one higher) |
| Wandering monsters, dungeon encounters and monster spells roll as the C64 does, a random byte reduced to the roll's range: 6 in 256 a turn on Sosaria, 2 to 9 in 256 a step in a dungeon, and a spell 1 time in 4 | C64 |
| The Time Lord and the misty writing are seen once | C64 (LairWare repeats them) |
| The wind's roll can bring the same wind (or calm) again | C64 (LairWare always changes it) |
| Turns count in dungeons too, one a command | C64 (LairWare stops the count there; the C64 counts some commands twice, a bug not kept) |
| The wind and the whirlpool keep the C64's time: called once a command and about 8 times a second while waiting (the wind rolls every 9th call, the whirlpool moves every 4th; no wind in fights); an idle party passes after about 4.7 s, 17 s in a dungeon | C64 (LairWare's wind rolls about a third as often) |
| What the map view hides behind forest, mountains and walls | The original's sight, where the C64 and LairWare agree (gdx-exodus used its own) |
| The game ends when Exodus falls, with an added victory page | The 8-bit originals (LairWare lets you play on) |
| A dungeon trap is avoided on a good DEX roll | LairWare bug fixed: it avoids the trap on a failed roll |
| A force field lets the party through only when every member, the dead included, has the Mark of Force; else the first without it takes 99 | C64 (LairWare has a bug: one marked member early in the party lets everyone through) |
| Cancelling Fal Divi's second spell costs nothing more | LairWare bug fixed: a cancel charges 70 MP |
| The red-hot rod doesn't brand the dead | LairWare bug fixed: it brands any member, dead or alive |
| A healer asks whom before taking gold, and charges only when the cure works | py-exodus choice (LairWare takes the gold first) |
| `Q` saves only on Sosaria | C64 |
| No starter party; saves in JSON | py-exodus choices |
| The dungeon's Stone view and the event pictures | py-exodus's own look; the C64's are optional |

Everything else follows full logic audits against LairWare's Mac port and the C64 original. Where those two differ and nothing above covers it, the difference is an [open question](analysis/open-questions.md). Small [known differences](analysis/known-differences.md) have a list of their own.
