#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands below ground: the dungeon day.

    uv run python scripts/watch_dungeon.py --trial 4
    uv run python scripts/watch_dungeon.py --headless
    uv run python scripts/watch_dungeon.py --trial 24 --seed 3 --headless

The 24 trials of the dungeon hands' design (section 9), in
``dungeon_trials.py``. Each starts a party at the Mark of Kings' level on Sosaria beside a
dungeon's door, walks it to where the trial begins with the hands' own
keys, gives the one order, and says whether it ended as its row says.
Trial 24 is every other trial again, with fights thrown in at random
between the keys: each must still end done, or failed with one of the
hands' own reasons.

The dungeon's dice are the seed's. Until the trial's order is given they
start no fight; then as the trial says. Nothing is saved. With no
``--trial`` the whole day is played; ``--headless`` plays without the
window. Esc closes the window.

``--raids 0-19`` plays no trial: it measures a short raid for the cost
table, a seed each. ``--rods 0-9`` measures the trips to the rods of Fire,
Force and the Snake and back (``depths_trials.py``), the whole of Autoplay 2.0
playing, one visit each (``--on``: till it has the Mark); ``--kings`` with it those to the Mark of Kings; ``--trace`` says what
each did; ``--blank``: nothing known below ground, so the rod is explored
for first. ``--drinks 0-9``: visits to a fountain, for the table.
``--time 0-9``: the Dungeon of Time explored from nothing known, till the
Time Lord is heard.
"""
from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL, MAP_NAME_TO_ID, AssetManager  # noqa: E402
from py_exodus.constants import MARK_LEVEL, SOSARIA, Transport  # noqa: E402
from py_exodus.entities.character import MARK_SLOTS, max_hp_at  # noqa: E402
from py_exodus.hands.answers import Do, Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import Chart  # noqa: E402
from py_exodus.hands.eyes import Sight, look  # noqa: E402
from py_exodus.hands.field_jobs import CHEST_SPELL  # noqa: E402
from py_exodus.hands.go import KEYS  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.jobs import JOBS  # noqa: E402
from py_exodus.hands.levels import Levels  # noqa: E402
from py_exodus.hands.order import Next, Order, Walk, enter  # noqa: E402
from py_exodus.world.dungeon import ROD_HURT  # noqa: E402
from py_exodus.player.orders import order_for  # noqa: E402
from py_exodus.player.pen import Pen  # noqa: E402
from py_exodus.player.trips import Trips  # noqa: E402
from py_exodus.quest import fill, tree  # noqa: E402
from py_exodus.quest.planner import Errand  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.screens.dungeon_screen import DungeonScreen  # noqa: E402
from py_exodus.ui.text_log import shared_history  # noqa: E402

import depths_trials  # noqa: E402
from dungeon_trials import ENDED, NONE, ONCE, PERINIAN, REAL, THROWN, TOO_HURT, TRIALS, WITH_FIGHTS, Trial, said  # noqa: E402

TIME = MAP_NAME_TO_ID["TIME"]
#: A roll that starts a fight on any level (DungeonState._encounter_roll).
FIGHT = 129
#: Fights thrown in (dungeon_trials.ONCE, THROWN): one some turns into the
#: visit; one in ``RATE`` keys.
RATE, SOME_TURNS = 20, 6
TO = "to"  # the job that walks a party to where a trial begins


class Dice(random.Random):
    """The dungeon's dice, by the seed. With ``throw`` up, the next roll
    of a byte is one that starts a fight."""

    throw = False

    def randint(self, a: int, b: int) -> int:
        if self.throw and (a, b) == (0, 255):
            self.throw = False
            return FIGHT
        return super().randint(a, b)


def _to(order: Order, sight: Sight, chart: Chart) -> Next:
    """Be on the order's spot below ground, facing as its memory says."""
    way = enter(order, sight, chart)
    if way or sight.place != "dungeon":
        return way or Done()
    if (sight.x, sight.y, sight.level) != tuple(order.spot[1:]):
        return Walk(order.spot.map_id, (tuple(order.spot[1:]),))
    return Done() if order.memory.get("facing", sight.facing) == sight.facing else Do("left")


@contextmanager
def _walking() -> Iterator[None]:
    """The hands know ``TO`` only while a party is walked to its start."""
    JOBS[TO] = _to
    try:
        yield
    finally:
        del JOBS[TO]


class Game:
    """One party, from beside a dungeon's door. ``run`` gives the trial's
    order; the walk before it is ``to``, ``go_in`` and ``light``."""

    def __init__(self, day: Day, dungeon: int, mapped: bool = True) -> None:
        self.day, self.dungeon = day, dungeon
        self.chart = Chart.full(day.assets)
        #: Where E leaves the party: the foot of the ladder out, on level 1.
        self.entry = (*self.chart.levels.way_out(dungeon)[0], 0)
        if not mapped:  # Sosaria known, the dungeons not
            self.chart.levels = Levels(day.assets)
        door = self.chart.ways_in(dungeon)[0]
        self.door = Spot(SOSARIA, *door)
        beside = next(
            (door[0] + dx, door[1] + dy) for dx, dy in KEYS
            if self.chart.open_to(SOSARIA, door[0] + dx, door[1] + dy, Transport.FOOT)
        )  # fmt: skip
        self.party, self.sm = watch_hands._new_game(day.seed, beside, (0,) * 4, day.assets)
        for member in self.party.members:
            c = member.character
            c.level, c.max_hp, c.torches = MARK_LEVEL, max_hp_at(MARK_LEVEL), 0
            member.hp, member.mp, member.gold = c.max_hp, 0, 500
        self.hands = Hands(self.chart)
        self.dice, self._chance = Dice(day.seed), random.Random(day.seed)
        self._turn = -1  # the dungeon turn the last throw was decided at
        self._visit, self._entered = None, 0  # the dungeon being visited, and the turn it was entered
        self.dmap: Any = None  # the game's map of the dungeon last seen
        self.sights: list[Sight] = []  # the picture before each key of ``run``
        self.ends: list[Done | Failed] = []  # of each order ``run`` gave
        self.fights = 0  # fought under the orders of ``run``
        self._heard = 0

    # --- what a trial reads ---
    @property
    def members(self) -> list[Any]:
        return self.party.members

    def sight(self) -> Sight:
        return look(self.sm)

    def said(self) -> list[str]:
        """The log's lines since the last order of ``run`` was given."""
        return shared_history(self.party).since(self._heard)

    def held(self, things: str) -> list[int]:
        return [getattr(m, things) for m in self.members]

    # --- the walk to where a trial begins: no fight comes ---
    def to(self, x: int, y: int, z: int, facing: str | None = None) -> None:
        memory = {"facing": facing} if facing else {}
        with _walking():
            self._must(Order(TO, "", Spot(self.dungeon, x, y, z), memory=memory))

    def go_in(self) -> None:
        """As E leaves the party: at the foot of the ladder, in the dark."""
        self.to(*self.entry)

    def light(self) -> None:
        self.members[0].torches += 1
        self._must(Order("ignite", "", None))

    def _must(self, order: Order) -> None:
        end, _ = self._carry_out(order, NONE)
        if end != Done():
            raise RuntimeError(f"the party could not be walked to the trial's start: {order.does}, {end}")

    # --- the trial's order ---
    def run(self, order: Order, fights: str = NONE, planner: bool = False) -> tuple[Done | Failed, list[str]]:
        """Its end and its keys. With ``planner``, two of the planner's
        calls are made for it (``_first``)."""
        self._heard = shared_history(self.party).total
        end, keys = self._carry_out(order, THROWN if self.day.thrown else fights, planner, self.sights)
        self.ends.append(end)
        return end, keys

    def _carry_out(
        self, order: Order, fights: str, planner: bool = False, sights: list[Sight] | None = None
    ) -> tuple[Done | Failed, list[str]]:  # fmt: skip
        self.hands.give(order)
        now, keys, left = order, [], set()
        while len(keys) < watch_hands.MAX_KEYS:
            sight, before = self.sight(), self.sm.current_screen
            self._roll(order, fights)
            first = self._first(sight, left) if planner and now is order else None
            if first:
                now = first
                self.hands.give(now)
            answer = self.hands.step(self.sm)
            if isinstance(answer, (Done, Failed)):
                if now is order:
                    return answer, keys
                if answer != Done():  # it could not be: the order goes on without
                    left.add((now.does, sight.x, sight.y, sight.level))
                now = order
                self.hands.give(order)
            elif isinstance(answer, Press):
                keys.append(answer.key)
                if sights is not None:
                    sights.append(sight)
            self.sm.update(watch_hands.FRAME)
            self.day.shown(self.sm, isinstance(answer, Press))
            if sights is not None and sight.place != "fight" and self.sight().place == "fight":
                self.fights += self.sm.current_screen is not before
        return Failed(f"no end in {watch_hands.MAX_KEYS} keys"), keys

    @staticmethod
    def _first(sight: Sight, left: set[tuple]) -> Order | None:
        """As the planner will have it below ground: in the dark a torch
        is lit, if one is held; a chest seen underfoot is opened, by the
        spell if someone has the magic for it, else by hand. Not what
        failed on this square before."""
        if sight.place != "dungeon" or sight.waiting != "command":
            return None
        if not sight.lit:
            does = "ignite" if any(m.torches for m in sight.members) else ""
        elif sight.underfoot == "chest":
            able = any(CHEST_SPELL.letter in m.prayers and m.mp >= CHEST_SPELL.cost for m in sight.living.values())
            does = "open_cast" if able else "open_hand"
        else:
            return None
        return Order(does, "opened", None) if does and (does, sight.x, sight.y, sight.level) not in left else None

    def _roll(self, order: Order, fights: str) -> None:
        """Before each look below ground: the dice are the seed's, and
        throw a fight in as ``fights`` says, decided once a turn."""
        screen = self.sm.current_screen
        if not isinstance(screen, DungeonScreen):
            return
        state, self.dmap = screen.state, screen.dungeon_map
        state.rng = self.dice
        turn = screen.party.moves
        if state is not self._visit:  # a new visit
            self._visit, self._entered = state, turn
        if turn != self._turn:
            self._turn = turn
            once = fights == ONCE and turn - self._entered >= SOME_TURNS and not order.memory.get("fought")
            self.dice.throw = once or (fights == THROWN and not self._chance.randrange(RATE))
        state.random_encounters_enabled = fights in (REAL, THROWN) or self.dice.throw


@dataclass
class Day:
    seed: int
    assets: AssetManager
    shown: watch_hands.Shown
    thrown: bool = False  # trial 24: fights are thrown into every order
    games: list[Game] = field(default_factory=list)

    def game(self, dungeon: int, mapped: bool = True) -> Game:
        self.games.append(Game(self, dungeon, mapped))
        pygame.display.set_caption(f"py-exodus, the dungeon day: {MAP_ID_TO_LABEL[dungeon]}")
        return self.games[-1]


@dataclass(frozen=True)
class Result:
    n: int
    does: str
    start: str
    got: str  # how it ended
    wrong: tuple[str, ...]  # what was not as the row says; none: it was
    keys: int
    secs: float


def play(trial: Trial, day: Day) -> Result:
    """One trial of 1 to 23, as its row says."""
    began = time.monotonic()
    problems = trial.play(day)
    ends = [end for game in day.games for end in game.ends]
    keys = sum(len(game.sights) for game in day.games)
    return Result(trial.n, trial.does, trial.start, ", ".join(map(said, ends)), tuple(problems), keys, time.monotonic() - began)


def thrown(trials: Sequence[Trial], last: Trial, seed: int, assets: AssetManager, shown: watch_hands.Shown) -> Result:
    """Trial 24: each of the others with fights thrown in. Its end is
    judged against its row as without them (the trial's own judgement of
    the end; what else the row claims, a fight may change). In its place
    only: an end listed for the trial (``WITH_FIGHTS``, ``TOO_HURT``), and
    "over" with nobody left alive."""
    began, got, problems, keys = time.monotonic(), [], [], 0
    for trial in trials:
        day = Day(seed, assets, shown, thrown=True)
        ended = [p for p in trial.play(day) if p.startswith(ENDED)]
        ends = [end for game in day.games for end in game.ends]
        keys += sum(len(game.sights) for game in day.games)
        fights = sum(game.fights for game in day.games)
        got.append(f"{trial.n}: {', '.join(map(said, ends))} ({fights} fights)")
        wiped = any(all(m.is_disabled() for m in game.members) for game in day.games)
        hurt = any(not m.is_disabled() and m.hp <= ROD_HURT for game in day.games for m in game.members)
        may = [*WITH_FIGHTS.get(trial.n, ()), *[Failed("over")] * wiped, *[Failed("too hurt")] * (hurt and trial.n in TOO_HURT)]
        problems += [f"{trial.n} {p}" for p in ended if p not in [f"{ENDED}{said(end)}" for end in may]]
        problems += [f"{trial.n} gave no order"] * (not ends)
    return Result(last.n, last.does, last.start, "; ".join(got), tuple(problems), keys, time.monotonic() - began)


def the_day(numbers: Sequence[int], seed: int, assets: AssetManager, shown: watch_hands.Shown) -> Iterator[Result]:
    *trials, last = TRIALS
    for trial in TRIALS:
        if trial.n in numbers:
            yield thrown(trials, last, seed, assets, shown) if trial is last else play(trial, Day(seed, assets, shown))


def raids(seeds: Sequence[int], assets: AssetManager, shown: watch_hands.Shown) -> str:
    """A raid of the top levels of the dungeon nearest the start, as the
    cost table counts one (scripts/quest_costs.py, BELOW): from going in
    to coming out, with the dice's fights, a torch lit in the dark and
    each chest underfoot opened. A line a seed, then the medians."""
    top, rows = tree.load().top_levels, []
    for seed in seeds:
        g = Day(seed, assets, shown).game(PERINIAN)
        for member in g.members:
            member.mp, member.torches = member.max_mp, 1
        was = [sum(g.held(what)) for what in ("gold", "food", "hp", "exp")]
        order = Order("raid", "gold", g.door, depth=top)
        end, keys = g.run(order, REAL, planner=True)
        gold, food, hp, exp = (sum(g.held(what)) - before for what, before in zip(("gold", "food", "hp", "exp"), was))
        opened = sum(key in "gc" for key in keys)
        rows.append({"steps": len(keys), "gold": gold, "food": food, "hp": hp, "exp": exp / len(g.members)})
        print(f"seed {seed:>3}: {said(end)}, {len(keys)} keys, {g.fights} fights, {opened} tries at a chest, "
              f"gold {gold:+}, food {food:+}, hp {hp:+}, exp {exp / len(g.members):+.1f} each")  # fmt: skip
    return f"medians of {len(rows)}: " + ", ".join(f"{k} {statistics.median(r[k] for r in rows):.0f}" for k in rows[0])


def rods(args: argparse.Namespace, assets: AssetManager, shown: watch_hands.Shown) -> None:
    """The trips to the rods and back: a line a seed, then a rod's medians."""
    every = []
    for rod in depths_trials.KINGS if args.kings else depths_trials.rods(args.level):
        if args.mark in (None, rod.mark):
            trips = []
            for seed in args.rods:
                trips.append(depths_trials.play(rod, seed, assets, shown, Dice, args.on, args.blank))
                print("\n".join([depths_trials.line(trips[-1]), *(trips[-1].log if args.trace else ())]), flush=True)
            every += trips
            print(depths_trials.summary(trips), flush=True)
    print(f"All: {depths_trials.summary(every)}")


def time_lord(seeds: Sequence[int], assets: AssetManager, shown: watch_hands.Shown) -> None:
    """The Dungeon of Time explored with nothing known below ground, as
    discovery's party of level 9 with the Mark of Kings would: the gems its
    pack asks for, the depths' torches, the dungeon's own fights. A line a
    seed: whether the Time Lord was heard and the Book has the Cards' order."""
    t, heard = tree.load(), 0
    for seed in seeds:
        g = Day(seed, assets, shown).game(TIME, mapped=False)
        depths_trials.outfit(g.party, depths_trials.Rod("kings", "TIME", t.depths_level), t.depths_torches)
        for member in g.members:
            member.marks[MARK_SLOTS.index("kings")] = 1
        g.members[0].gems = Trips(g.chart, t).unmapped(g.sight(), g.door, t.ways["explore_depths"].depth)
        order = order_for(Errand("explore_depths", "learn", g.door, 0), t.ways["explore_depths"], t)
        end, keys = g.run(order, REAL, planner=True)
        book = fill.new()
        pen = Pen(book, g.chart, t)
        for sight in g.sights:
            pen.write(sight)
        lord = [place for place in g.chart.levels.words if place[0] == TIME]
        heard += bool(lord) and book.knows("card_order")
        living = sum(not m.is_disabled() for m in g.members)
        print(f"seed {seed:>2}: {said(end)}, {len(keys)} keys, {g.fights} fights, {living} living, "
              f"Time Lord heard: {bool(lord)}, card_order in the Book: {book.knows('card_order')}, "
              f"time_lord spot: {list(book.spots('time_lord'))}, gems left {sum(g.held('gems'))}, no_more: {order.memory.get('no_more')}",
              flush=True)  # fmt: skip
    print(f"heard, and in the Book: {heard} of {len(seeds)}")


def line(r: Result) -> str:
    how = "as its row says" if not r.wrong else "NOT as its row says: " + "; ".join(r.wrong)
    return f"{r.n:>2}  {r.does or '-':15} {r.start}\n      {r.got}: {how} ({r.keys} keys, {r.secs:.1f} s)"


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", type=watch_hands._seeds, default=range(1, 25), help="7, or 1-23 (all 24)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--raids", type=watch_hands._seeds, metavar="SEEDS", help="instead: short raids, 0-19, measured")
    ap.add_argument("--drinks", type=watch_hands._seeds, metavar="SEEDS", help="instead: visits to a fountain, measured")
    ap.add_argument("--rods", type=watch_hands._seeds, metavar="SEEDS", help="instead: trips to the rods, 0-9, measured")
    ap.add_argument("--mark", help="with --rods: this one only (fire, force, snake)")
    ap.add_argument("--level", type=int, default=tree.load().depths_level, help="with --rods: the party's level")
    ap.add_argument("--kings", action="store_true", help="with --rods: the Mark of Kings instead, at its level")
    ap.add_argument("--on", action="store_true", help="with --rods: till it is out with the Mark, not one visit")
    ap.add_argument("--trace", action="store_true", help="with --rods: each errand and fight")
    ap.add_argument("--blank", action="store_true", help="with --rods: nothing known below ground; the rod is explored for")
    ap.add_argument("--time", type=watch_hands._seeds, metavar="SEEDS", help="instead: the Dungeon of Time explored, nothing known")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--delay", type=float, default=0.08, help="seconds between keys in the window")
    return ap.parse_args(given)


def main() -> None:
    args = arguments()
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    assets = AssetManager()
    assets.load_tiles()
    assets.load_definitions()
    shown = (lambda sm, pressed: None) if args.headless else watch_hands.window(args.delay)
    if args.raids:
        print(raids(args.raids, assets, shown))
        return
    if args.time:
        time_lord(args.time, assets, shown)
        return
    if args.drinks:
        beyond = [n for seed in args.drinks for n in depths_trials.drinks(Day(seed, assets, shown), REAL)]
        print(f"a fountain's visit, beyond the walk in: median {statistics.median(beyond):.0f} of {len(beyond)}: {sorted(beyond)}")
    if args.rods:
        rods(args, assets, shown)
    if args.rods or args.drinks:
        return
    results = []
    for result in the_day(args.trial, args.seed, assets, shown):
        results.append(result)
        print(line(result), flush=True)
    bad = [r.n for r in results if r.wrong]
    print(f"{len(results)} trials: {len(results) - len(bad)} as their rows say" + (f"; not: {bad}" if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
