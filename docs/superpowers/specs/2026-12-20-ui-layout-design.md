# UI layout: messages under the party, mini-map, quest tracker toggle

**Branch:** `ui-layout`, a trial: merged to master only once the user settles on a layout.

**Why:** a first-time player should be able to play without the screen naming
the quest (Marks, Cards, Exotics) before they have heard of it; and the message
panel is wider than its sixteen-column text needs.

## Approaches

Four mockups were drawn (2026-12-20): messages under the party with a mini-map
beside them (D); the same with place and moons on one line under the map (B);
tracker stacked on place and moons (A); messages kept at the lower left (C).
The user picked D as the one to
build and change from there.

Two ways to even it up were then drawn (2026-12-21): a notebook strip under the
tracker and autoplay in the same window (S), or the window trimmed to 662 px with
eleven message rows and no strip (T). The user picked S.

## The design (960x720 window)

- Right, from the top: the four member cards and the party's supplies. Under
  them a 142 px column (moons, wind, turn, torchlight and stopped time, and under
  them the mini-map, headed in its own frame by the place and coordinates; user
  2026-12-21), then the messages at the window's edge (272 px, the
  C64's sixteen columns, fourteen rows).
- Under the map: the quest tracker (or the last clues) and autoplay, two boxes of
  one height, each a heading, a space and up to four rows. ON or OFF is in
  autoplay's heading.
- Under those, level with the bottom of the messages, the notebook's strip: the
  last clue heard and the last find, or the last two finds with the tracker off
  (the clues are in the box above). With a debug cheat on, its second row is the
  DEBUG tag.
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

- Whether the arrangement is final; README screenshots are retaken at the merge.
