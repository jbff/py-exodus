# Known small differences and loose ends

Small things noted during development and left for now; some may already be moot. They were listed in the README until the 1.0 beta 4 cleanup.

## Rules (py-exodus against LairWare)
- **Missed turns:** LairWare runs a turn on entering a new map, and after a fight or an entry that a command started. py-exodus skips both.
- **The town exit step** ages the party at town pace. LairWare uses Sosaria's pace, so an Exodus fireball is possible on that step.
- **Moongate sites:** LairWare wipes objects on the eight gate sites every Sosaria turn; py-exodus doesn't.
- **Stopped time:** the overworld countdown may be off by one turn, and some commands skip it.
- **Food (resolved 2026-12-05):** py-exodus now eats food as the C64 does, a tenth of a ration a tick (exactly 10 ticks a ration; LairWare 9.9), and a starving member takes 5 HP every 10th tick (LairWare every tick). User ruling, open-questions item 5.
- **Hand (`H`) (resolved 2026-12-08):** a negative amount is taken as its size.
- **The oracle and the pub:** an empty or non-digit answer to the oracle counts as an offering of 1. An empty answer in the pub pays 7 gold; LairWare treats it as 0 and throws you out.
- **Dor Acron and Rec Du:** refused on a dungeon's lowest level, they print no "Failed".
- **Yell in a dungeon** doesn't check for a living member.
- **Join gold (`J`)** says nothing for an invalid member.
- **`Z` on Sosaria and in towns** ends the turn before the stats close. LairWare ends it after.
- **The roster:** a free roster slot can collide with a party member's slot, which is rare. Disperse hides save errors.

## Autoplay
- **Odd parties:** without a Cleric, Thief or Wizard, some routines use rough fallbacks.
- **A stuck pirate:** a pirate pinned somewhere the party can't reach may keep a capture hunt waiting on the coast.
- **Small edge cases:** joining gold just before a bribe costs a turn; the "not enough room" check reads 25 lines of message history; the Grey exit walk ignores the roaming thief's reach after a second pass.

## Housekeeping
- **The parity ledger's cites:** some still need correcting.
