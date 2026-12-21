# UI layout: messages under the party, mini-map, quest tracker toggle

**Branch:** `ui-layout`, a trial: merged to master only once the user settles on a layout.

**Why:** a first-time player should be able to play without the screen naming
the quest (Marks, Cards, Exotics) before they have heard of it; and the message
panel is wider than its sixteen-column text needs.

## Approaches

Four mockups were drawn (2026-12-20): messages under the party with a mini-map
beside them (D); the same with place and moons on one line under the map (B);
tracker stacked on place and moons (A); messages kept at the lower left (C).
None is final. The user picked D as the one to build and change from there.

## The design (960x720 window)

- Right, from the top: the four member cards, the party's supplies, then the
  messages (272 px, the C64's sixteen columns) with a 140 px column beside them:
  the mini-map, and under it place, turn, moons, wind, torchlight, stopped time.
- Under the map: the quest tracker (or the last clues), and autoplay.
- Every pane keeps its place and size whatever it shows.
- Shorter or smaller surfaces (tests) keep the old layout.

**Quest tracker** (Settings, on by default). Off:
- the last clues heard take its place, from the notebook, word for word;
- the "Next goal" line is not shown while autoplay is off (it names the quest);
- Ztats shows only the marks and cards the member holds, and no Exotic hints.

**Mini-map** (user 2026-12-21, in place of Sosaria alone): the map the party is
on: Sosaria, Ambrosia, a town, a castle or a dungeon level; a fight keeps the
one it began on.
- It fills in with what the party sees, and whole, for good, when a gem or Vieda
  shows it (a dungeon: that level). Both are kept in the save's notebook.
- Only the place is drawn: people and monsters are the gem's alone.
- In a dungeon a trap, gremlins or a strange wind looks like floor until met,
  and a secret door like wall. On a level a gem has shown, each is as the gem
  drew it. Fountains and marks are "something here" until used, then coloured.
- Discovery autoplay learns nothing from it that it did not know before.
- Left out for now: looking at the maps of places the party is not in.

## Open, for the user

- What the final arrangement is; README screenshots are retaken at the merge.
