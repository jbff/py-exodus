# Known small differences and loose ends

Small things noted during development and left for now; some may already be moot. They were listed in the README until the 1.0 beta 4 cleanup.

## Rules (py-exodus against LairWare)
- **Missed turns:** LairWare runs a turn on entering a new map, and after a fight or an entry that a command started. py-exodus skips both. The C64 does as LairWare: Enter and the end of a fight both jump to the end-of-turn routine (`$5965`/`$5973` and `$83A2` to `$6D38`), which ages the party and moves the monsters. Open (open-questions section 8).
- **The town exit step** ages the party at town pace. LairWare uses Sosaria's pace, so an Exodus fireball is possible on that step. On the C64 the map is set to Sosaria before the party is aged and the monsters move (`$6D6F`), and the fireball test that follows sees Sosaria, so no fireball. Open (section 8).
- **Moongate sites:** LairWare wipes objects on the eight gate sites every Sosaria turn; py-exodus doesn't. The C64 does as LairWare: every surface turn it writes grass to all eight sites and then the open gate (`$6EBA-$6EE8`), so a chest dropped on a site is gone next turn. Open (section 8).
- **Stopped time:** the overworld countdown may be off by one turn, and some commands skip it.
- **Food (resolved 2026-12-05):** py-exodus now eats food as the C64 does, a tenth of a ration a tick (exactly 10 ticks a ration; LairWare 9.9), and a starving member takes 5 HP every 10th tick (LairWare every tick). User ruling, open-questions item 5.
- **Hand (`H`) (resolved 2026-12-08):** a negative amount is taken as its size.
- **Resolved 2026-12-08 (user: fix what is known to be wrong):**
  - The oracle waits for a digit; any other key is not an answer (it used to count as an offering of 1).
  - An empty answer to the pub's YOU PAY is 0 gold and gets you thrown out (it used to end the visit quietly).
  - Dor Acron and Rec Du on a dungeon's lowest level say FAILED! (already so since 2026-12-04).
  - Yell in a dungeon refuses a member who is dead or ashes before asking the word.
  - Join gold (`J`) says NO SUCH PLAYER! for anything but 1-4.
  - `Z` on Sosaria and in towns takes its turn when the stats are closed, not when they open.
  - The roster: a new adventurer never takes a slot a party member holds; a renumbered record never takes another's good slot; Disperse says when the roster or the old save could not be written; a created or deleted adventurer is saved at once; Journey Onward says when the save could not be read.

## Autoplay
- **Odd parties:** autoplay has one engine that works from what each member can cast and do (2026-12-07), so the class-keyed fallbacks are gone. What a party without the usual casters still lacks is in open-questions: resting indoors without a Sanctu caster (section 11) and a second caster's MP (section 16). Only the standard party is measured.
- **A stuck pirate:** a pirate pinned somewhere the party can't reach may keep a capture hunt waiting on the coast. Not a bug (user, 2026-12-08): a pinned pirate stays pinned. One idea is filed as deferred in open-questions.
- **Small edge cases:** joining gold just before a bribe costs a turn; the "not enough room" check reads 25 lines of message history; the Grey exit walk ignores the roaming thief's reach after a second pass.

## Housekeeping
- **The parity ledger's cites:** some still need correcting.
