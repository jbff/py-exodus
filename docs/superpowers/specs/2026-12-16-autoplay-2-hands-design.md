# Autoplay 2.0: the hands

Status: approved by the user, 2026-12-16, and built. Goes with
[the design of Autoplay 2.0](2026-12-16-autoplay-2-design.md). It replaces that
design's "Borrowed for a while" (section 7), its stages 2 to 5 (section 9) and
the two risks about borrowed routines and the size of the hands (section 10).

What the game's keys do is written down in
[the survey of the key interface](../../analysis/2026-12-16-key-interface.md).

## 1. What it is for

The planner says what to do: "buy 120 food at Montor West". The hands press the
keys that do it. They never ask whether it is a good idea.

**Why new (user):** "I don't want to taint it from the beginning by borrowing a
bunch of janky code, and then modifying/rewriting it." The old controller
decides and presses keys in the same code: 6,969 lines, 154 methods, 137
remembered values. Nothing of it is used, not even for a while.

**Goals**
- Each job in the tree can be carried out, in the real game, by key presses alone.
- A reader can say why any key was pressed from three things: the order, the
  job's step, and what is on the screen.
- Each part can be tested by itself.
- Fast. Many games an hour, as a later learning autoplay would need (section 9).

**Not goals**
- Every command a player has. Only what a job in the tree needs.
- Fighting. The game's auto-combat does that (section 8).

**What would make it a failure, even if it won games**
- A choice about healing, fleeing, spending or turning back, made in the hands.
- A remembered value that one part sets for another to obey.
- A cool-down or an exception for one place, monster or seed.

## 2. Three ways to build it

1. **A script for each job,** which remembers the line it has reached. Easy to
   write. But a fight, a shot or an emergency can come between any two keys, and
   then the line it remembers is wrong. Most of the old timers exist to mend that.
2. **Look, then press (chosen).** Nothing is remembered that can be seen. Each
   time, a job is asked what its next key is, given the screen as it is now. An
   interruption needs no mending: the party is somewhere else, so the answer is
   different.
3. **A table of every state and its key.** Nothing to go wrong in the code, but the
   table would be huge, and unreadable.

## 3. The parts

```
            ┌──────────────── eyes ◄──────────────── the game
            │ what can be seen now                      ▲
   note-taker          │                                │ one key
            │          ▼                                │
   notebook ─► planner ─► order ─► job ─► part ─────────┘
                  ▲                 │
                  └── going, done, failed (and why)
```

| Part | Does | Never |
|---|---|---|
| **Eyes** | Reads the game into one picture: where, what is waiting for a key, who and what is in sight, the light, the wind, the moons, the party | Remembers; decides |
| **Note-taker** | Writes what the eyes see into the notebook, and says when an emergency's signal is on (under fire, shut in, dark, and the others of the tree) | Presses a key |
| **Jobs** | One for each `does` in the tree. Says which part is next | Chooses another job |
| **Parts** | *Go*, *command*, *visit*: the three things every job is made of | Know what they are for |
| **Keyboard** | The only place a key is sent. Refuses Q, V, Tab and the function keys | Changes a key |

### 3.1 The eyes

The game keeps its position under three names, its monsters in two forms, and
its open question in about eight flags. The eyes hide that. They give one picture
for every screen, made new before every key.

**They see what a player sees.** In discovery, a fountain is a fountain, not a
healing one; a pit looks like floor; a secret door looks like a wall. In
walkthrough the notebook already knows better. Both run the same eyes.

**Looking is not enough to find the way (user, 2026-12-16).** The castle is
seldom on the screen. The hands have what a player has:

| | From | Holds |
|---|---|---|
| The map in the head | the notebook | Land, water, towns, dungeons, gates, shops: what does not move. Walkthrough: all of it from the start. Discovery: only squares that have been in sight, and see below |
| Last seen | the notebook | Our own parked ship or horse: where it was left. It may be gone |
| Now | the eyes | Monsters, pirates, the whirlpool, people: only while in sight. In both modes |

**How a place is learned in discovery (user, 2026-12-16)**

| Place | Known on entering | Found by exploring |
|---|---|---|
| A town, Lord British's castle | Every street and shop that can be walked to | What is behind a locked door, such as the castle's oracle: once the door is opened |
| Sosaria, Ambrosia, the Castle of Death | Nothing but what is in sight | Everything else |

**How any town or castle is walked through (user, 2026-12-24):** "START by going
through the gate, and then once you have no more guidance (gates, roads, walls, water,
other impassables) then you can revert to the algorithm to find the places you didn't
get to yet." First comes what is inside: all that is built, and the open ground that
walls, trees or mountains close in on every side. Then a round of what is left. It is
one rule for every town and both castles (`hands/rounds.py`), read off the map, with
no list of towns. It need not be the shortest walk; it must make sense to someone
watching. Behind locked doors the party cannot plan, and goes to the nearest.

**Equal choices fall by the dice in discovery (user, 2026-12-26):** first "heading
through the gate", then "making different judged-equal choices randomly". It holds
wherever a discovery party chooses a square, a way or a place: in towns and castles,
on Sosaria and Ambrosia, below ground (`lots.py`). Only what is exactly as good counts
as equal. The dice are thrown once: each new game has one number, saved with it, that
settles all its ties, so none turns the party to and fro. It is read off the state of
the game's own dice without throwing them, so a seed still plays one game and the
monsters' luck is not touched. Of squares as near as each other it gives a shuffled
order; of ways as short as each other it only turns or mirrors the order, so the party
still walks in straight lines. A walkthrough has no number, nor has a discovery saved
before this: there the first in order is taken, as before.

The line between them: a party can stroll round a place where people leave it alone.
Which kind a place is stands in the data with the place; the code has no exception
for it. The Castle of Death measured on its map, without its monsters: 95 steps to
the panels by the shortest way, about 270 to 450 for a party that knows only what it
has seen. So in discovery the castle's plan is a need of its own. **It starts
with one way, exploring (user, 2026-12-16): "i'd like to see discovery parties explore
the castle - but if that fails a bunch, we can make the gem the canonical way".** The
gem (75 gold, bought before setting out) is then a line of data to add, judged on real
games. In walkthrough the need is met from the start. It went into the tree at stage 7.

The route is worked out on the map in the head. What is in sight now corrects it
step by step.

### 3.2 Go

One part gets the party from where it is to a place: on foot, on a horse, by
ship, through a moongate, in a dungeon with its turns and ladders, through a
locked door, into and out of towns.

- One route finder for all of it, over the map in the head, with costs. In
  discovery, if no known ground leads there, *go* fails and says so; exploring is
  the planner's to choose.
  Dangerous squares cost more; they are not walls.
- It keeps to its route while the route is open, and looks for another when it
  is not. So it can't swing between two routes as good as each other.
- A shot that can now reach the route is a reason to look again (user,
  2026-12-20): a route chosen before the pirate came into sight was priced
  without it. *Go* prices the ways again by the rule it chose the route by
  (a shot's reach is a cost, and a wall only to a party with someone near death that could rest) and changes only to one cheaper
  than what is left of its own. The new route is a new walk: its count of
  headway starts again (section 4).
- People move, so they are no wall to the route chosen. With someone on the
  next square it takes any way around them at once, however long, and waits
  a turn only when there is none (fix round 1, 2026-12-19). Its headway ends
  a wait that goes on. In a shot's reach it never waits: with no way around
  it fails "in the way".
- The way out past the guards of a town that hunts the party follows the same
  rule (user, 2026-12-23): it goes round the people who stand about, and where
  they shut every way it goes through them and waits. That there was no way
  is never remembered.
- On the way to a fight no monster it may begin a fight with is gone round
  (2026-12-24; a dragon on Ambrosia stays a wall): whoever stands
  between the party and its prey is fought on the way, as beside it on a hunt.
  Going round, the party stepped to and fro before a wizard while the dragon
  behind him, who stepped along, shot it dead.
- Lava is the only other way round a guard (user, 2026-12-24): a party with
  the Mark of Fire on all its living walks on the lava; else it bribes him, if
  it knows of bribes and has the gold; and with neither it takes its chances on
  the lava. The guard in Lord British's castle follows the party and never
  leaves its side, so waiting is no way past him. So one who follows is paid as
  well where he leaves no way round him at all: let out on the way to the
  oracle, he stood in the gap by Lord British's throne, and two parties waited
  there for good (2026-12-27). He is paid on the spot from
  the gold the party has, as a guard behind a locked door is and one who hunts
  it: whatever the walk in the town is for, and no gold is packed for him.
- It may wait only for something with a name: the wind, the moon, a person.

### 3.3 Command

One command and its questions: T, member, direction. It sends a key only when the
question it expects is the one on the screen. Anything else, such as a fight that
has started, and it stops; no key is ever sent blind.

It knows it worked by comparing the game before and after, since many commands
say nothing when they succeed.

### 3.4 Visit

A conversation at a counter: the grocer, the pub, the oracle, the stable, the
smiths, the guild, the healer. Each is a short table of question and answer. It
also gets the gold into the speaker's purse first. The planner counts the party's
gold as one pot, and that stays so.

### 3.5 A job

A job is a short list, read from the end:

> **Buy food.** Enough food? *Done.* At the counter? *Visit.* In the town? *Go to
> the counter.* Otherwise *go to the town.*

Jobs may share a list: raid, search and touch differ only in what they look for.

**What a job may remember** is kept with the order, in one place, and is saved
with the game: whom it has talked to, what it has spent, which squares it has
searched; and where it last saw the monster it is walking to, till that square
is seen empty (user, 2026-12-23: a step of the way may hide it, and the hunt and
the engagement of a shooter then paced). Nothing else, and no other part may read it.

## 4. How a job ends

| Answer | When | Then |
|---|---|---|
| Going | A key was pressed | The planner is asked only whether an emergency is on |
| Done | The game shows it | The planner chooses again |
| Failed, and why | The game refused, the way is shut, or no headway | That way is set aside, and the planner chooses again |

**One rule for getting stuck.** *Go* counts the steps left **along its route**,
not in a straight line, so walking around a mountain counts as getting closer. It
keeps the smallest number reached so far. If no new smallest comes within a set
number of turns, it has failed. Stepping aside or fighting is fine as long as it
gets on afterwards; walking to and fro is not. Waiting for something named, such as
a moongate, has its own limit instead. This one rule takes the place of the old
stalls, shuns, holds and cool-downs. If the route itself changes (the ship is
gone, or a cheaper way under fire), the count starts again, and the errand's own budget of steps is behind it.

## 5. Small things that are not jobs

In the old autoplay these are what interrupts a trip. Each has one place here:

| Thing | Where it goes |
|---|---|
| A chest dropped in a fight | The emergency `chest`, the last but one of the list: always, short of a higher one (the user's rule). A raid opens those it comes to itself (2026-12-28) |
| A ship's cannons | *Go*'s: in a calm, at a monster in line |
| Putting on better gear, evening out food | Ways in the tree that cost nothing and are done on the spot |
| A whirlpool near the ship | *Go*'s: it sails out of its sight first, and no ship is boarded beside it (the main design, last section) |
| A monster in the only way through | *Go* fights it on Sosaria and in the Castle of Death. "Pinned" is gone (the main design, 4.6) |

If something new turns up that belongs nowhere, it becomes a node or it waits. It
does not become an exception.

## 6. Small changes to the game

Reading aids; nothing a player sees or any rule changes,
and a recorded game must replay key for key.

- Every question on the screen gets a name. Only the shops' have one now.
- One place to ask what is waiting for a key.
- What the party can see is worked out in one function, used by the drawing and
  by the eyes.

## 7. What stays from 1.0

| File | Verdict |
|---|---|
| `services.py` (which town sells what), the clue table, the tracer, the batch runner, the moments, party making | Stay: facts and tools. The shop list is the truth, so neither planner nor hands read it: it fills the walkthrough notebook at the start, and in discovery entering a town writes down all its shops at once (user, 2026-12-16: "if you've ever entered yew, you know there's a grocer"). Nobody talks to a merchant just to find out what they sell |
| `nav.py`, `trip.py`, `threats.py`, `equipment.py` | **New.** They mix facts with choices: the trip planner decides to capture a ship, the threat code decides where to flee |
| Dungeon sight, the note-taker | **New,** on top of the eyes |
| `controller.py`, the old planner, `discovery.gate`, raids, subgoals | Not used |

This overrules section 7 of the first design, which kept the second and third rows.

The panel's line needs no detective work: it is the planner's own sentence.

## 8. Auto-combat

It stays as it is for now. It is already outside autoplay and already has the
right shape: one function looks at the battlefield and answers with one action,
and the fight carries it out. It is 896 lines of rules in order, so its inside
could be cleaner, but it can be replaced later without touching anything here.

2.0 uses it through one door: *fight until it is over*. Any later fighter, written
or trained, goes behind the same door.

## 9. Room for a learning autoplay

The user hopes for an Autoplay 3 that learns. What this design does for it:

- **Every choice of the planner is recorded:** the party and notebook as numbers,
  the ways that were open, the one taken, and what came of it.
- The planner's choice sits behind one call: given this state and these open ways,
  which one? A trained chooser can answer the same question.
- A game has a few hundred such choices and many tens of thousands of keys. That is
  what makes learning them thinkable.

Nothing else is built for it now.

Before that, the numbers in the tree (levels, torches, keys, food) could be tuned
by evolution: vary them, play, keep the best. Real games are the judge of that, not
paper ones (user, 2026-12-16), on seeds the winner has not seen.

## 10. How it is tested

- **Each part on its own,** in the real game without a display, from positions set
  up by hand: a guard in the corridor, a head wind, a shopkeeper who walks off, a
  fight between two keys.
- **Every old stuck position that was the hands' fault** becomes one of these.
- **Interruptions at random.** Every job is run with fights, shots and moved people
  thrown in between keys. It must still end in done or failed.
- **Rules as tests.** The hands import nothing from the planner or the old
  autoplay. Only the keyboard sends keys. No part reads another's memory.
- **Size.** A limit on the lines in all, which is an alarm and not a wall: the figure is in [the stage 6 design](2026-12-21-ap2-stage-6-ambrosia-castle-design.md), section 10. No file over 400.

## 11. The order of building

Each stage ends in something to watch on your own machine.

1. **To Lord British.** A party with the experience for its next level walks to the
   castle, finds him, and levels up. (Eyes, keyboard, command, *go* on foot.)
2. **A day in town.** The grocer, the healer, the guild, the smith; gold passed
   over, food evened out.
3. **The opening.** Planz and Handz together, from a new party: hunt, eat, heal,
   raise the dead, reach level 5. The first real games, and the first real figures
   for hurts and deaths.
4. **Dungeons.** Raids, fountains, and the Mark of Kings.
5. **Ships and moongates.** Captures, the other Marks, the dig sites.
6. **Ambrosia and the Castle of Death.** The first whole walkthrough.
7. **Discovery.** The same code with an empty notebook.
8. **The change-over,** when the user is content. Made on 2026-12-26: 2.0 is the default, and the old autoplay stays to choose, as Autoplay 1.0 (it was to go).

After stage 3, and again after 6, the paper game's guesses are replaced with what
real games show.

## 12. Risks

- **It is a lot of work.** The stages keep it visible, and any of them can be where
  the user says stop or turn.
- **Look-then-press can dither** if two looks give two answers. Keeping to a route,
  one order at a time, and the headway rule are there for that.
- **The old autoplay knows things nobody wrote down.** Its files stay shut while a
  part is written, and are opened after, to ask what was forgotten.
- **Speed.** A new picture before every key must be cheap. It is measured from
  stage 1 on.

## 13. Left to the builder

File names, the exact form of the picture and of the question names, and the
number of turns in the headway rule.
