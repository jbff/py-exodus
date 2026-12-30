# Known small differences and loose ends

Small things noted during development and left for now; some may already be moot. They were listed in the README until the 1.0 beta 4 cleanup.

## Rules (py-exodus against LairWare)
- **Turns around a town and a fight (resolved 2026-12-08, user: follow the C64):** Enter ends with a town turn (the party ages, the people move); a fight won on the surface or in a town ends with a whole turn; the step that leaves a town is a Sosaria turn (Sosaria's ageing and monsters, the moons standing, no Exodus fireball). Dungeons are unchanged: the C64 runs no turn on entering one or after a fight in one.
- **Moongate sites (resolved 2026-12-08, user: follow the C64):** every surface turn clears the eight sites, so a chest dropped on one, or a horse left on one, is gone the next turn.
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

## Autoplay 1.0

What is open about Autoplay 2.0 is in [open-questions.md](open-questions.md).

- **Odd parties:** Autoplay 1.0 has one engine that works from what each member can cast and do (2026-12-07), so the class-keyed fallbacks are gone. What a party without the usual casters still lacks is in open-questions: resting indoors without a Sanctu caster (section 11) and a second caster's MP (section 16). The random parties of the batches are measured too, but no single odd party is.
- **A stuck pirate:** a pirate pinned somewhere the party can't reach may keep a capture hunt waiting on the coast. Not a bug (user, 2026-12-08): a pinned pirate stays pinned. One idea is filed as deferred in open-questions.
- **Small edge cases:** joining gold just before a bribe costs a turn; the "not enough room" check reads 25 lines of message history; the Grey exit walk ignores the roaming thief's reach after a second pass.

## Housekeeping
- **The parity ledger's cites:** some still need correcting.
