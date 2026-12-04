# Open rules questions

Rules questions to work through later, filed 2026-12-04. Most came from the C64 disassembly notes (the c64-u3 research project) and would move py-exodus from LairWare's behaviour to the C64's. Anything that could change autoplay's results needs a seed check before it is kept: a couple of seeds first, then a 100-seed set.

Standing rules for settling them:
- Race and class rules follow the Book of Lore, provided our copy is the original 1983 text, even where the 1983 code differs. (Whether our copy is the original is the Book of Lore item below.)
- Other dice rolls follow the C64 where it and LairWare differ only by LairWare's roll including its top value (the 2026-12-04 rulings on spawning and dungeon encounters).

## 1. Wandering-monster limit for a weak party
- **Source:** c64-u3 AI_AND_LOS.md ($7857): the C64 rolls any of the 13 types from the first turn. LairWare limits a party whose every member has 150 max HP or less to Orcs, Thieves and Skeletons.
- **Now:** the C64 rule (2026-12-04, commit b0e1958).
- **Could change:** early-game wipes. Waiting on the 100-seed result (seeds 1-100, against beta 4's 87 wins).

## 2. Three spell rolls one lower
- **Source:** c64-u3 SPELLS.md: Mittar `rand(0..39) | $10` (16-55), Sanctu `rand(0..19) + 10` (10-29), Sanctu Mani `rand(0..79) + 20` (20-99).
- **Now:** LairWare's: 16-56, 10-30, 20-100.
- **Could change:** a point of damage or healing at the top end. Small; seed check.

## 3. Mentar's damage
- **Source:** c64-u3 SPELLS.md says Mentar ($555C) does twice the caster's INT. LairWare, and py-exodus, use INT once; Dag Mentar is twice INT in both. Asked c64-u3 to confirm the doubling is in Mentar's own code.
- **Could change:** Mentar would hit twice as hard. Autoplay's Wizard uses it; seed check.

## 4. Druid MP regain
- **Source:** c64-u3 SURVIVAL_PROGRESSION.md: on the C64 a Druid gains +2 MP a tick only while under the lower of its two half-stat caps, then +1 up to the higher.
- **Now:** +2 all the way up, the Book of Lore's "Druids regain two points per turn" (user ruling 2026-11-25).
- **Settle by:** the Book of Lore (a class rule). No seed check: the autoplay party has no Druid.

## 5. Food per ration
- **Source:** c64-u3 SURVIVAL_PROGRESSION.md: 0.10 of a ration a tick, exactly 10 ticks a ration.
- **Now:** 9.9 ticks a ration, after LairWare (see known-differences.md, Food).
- **Could change:** food runs out about 1% sooner. Seed check (starvation is one of the wipe groups).

## 6. Wind and whirlpool on turns
- **Source:** c64-u3 AI_AND_LOS.md: the C64 changes the wind every 9 turns and moves the whirlpool every 4 turns. LairWare runs both on a real-time clock (its source notes the wind counter was "SUPPOSED TO BE 8").
- **Measured 2026-12-04** (seeds 3 and 7): under autoplay the whirlpool already moves about every 4.15 turns; the wind changes only about every 30 turns. For a person both depend on how fast they play, and the whirlpool drifts while they stand still.
- **Could change:** calms and headwinds would last about a third as long for autoplay. Deferred by the user; seed check.

## 7. The Book of Lore
- **Source:** the user, 2026-12-04. The book's text came from gdx-exodus and has since been edited for py-exodus.
- **To do:** find other copies of the 1983 Book of Lore online and see how far they agree with each other and with ours; settle on one text. Then check every rule the book states against the code, so the book and the game agree.

## 8. known-differences.md
- Go through it with the user, entry by entry, and decide which should change.
