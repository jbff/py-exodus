#!/usr/bin/env python3
"""Watch Autoplay 2.0 play the opening of a real game (py_exodus/player).

    uv run python scripts/watch_ap2.py --seed 1
    uv run python scripts/watch_ap2.py --seed 1 --level 2 --delay 0.02
    uv run python scripts/watch_ap2.py --seeds 0-99 --headless --workers 4
    uv run python scripts/watch_ap2.py --seed 1 --kit
    uv run python scripts/watch_ap2.py --seed 1 --win --headless
    uv run python scripts/watch_ap2.py --seed 1 --discovery --win
    uv run python scripts/watch_ap2.py --seeds 0-7 --win --headless --shadow

A new standard party (``--party randomish``: each seed's own random one)
starts beside Lord British's castle. The planner chooses
each errand and the hands carry it out: it readies its gear, hunts, eats,
heals and goes to Lord British for its levels. The game ends when all but one
of the living are at the level (the one past which Lord British wants the
Mark of Kings), when the party is dead, or after 40,000 turns. With ``--kit``
it ends when the party has all four Marks and both Exotics instead, as the
tree asks for them, and the turn each was had is printed. With ``--win`` it
ends when Exodus has fallen, or as "neither" after ``WIN_TURNS``, a game
going round in circles (``--turns`` sets another end): it prints the turns of ``--kit``, of the cure, of each Card, of the
highest level and of the win, and each trip for stats, with the points it
bought and the gold it gave. With ``--discovery`` the party begins with an
empty notebook, but for the hunting grounds, and an empty map: it knows only
what it has seen or been told. Else it plays the walkthrough, knowing it all.
A discovery game with ``--win`` ends with the party's Book by page: every
fact with its line, place and turn, every place with the turn it was first
seen, and what was left to look over.
With ``--shadow`` a walkthrough game keeps a second Book and map beside its
own, empty at first, and feeds them every look its hands note, as a discovery
game would (the pen writes the second Book): at the end it prints, by kind,
the spots of the second Book on the full Book's squares, those that are not
(only a shrine not yet known which, the open kinds and the regions may be),
the full Book's never seen, and each place seen with its turn.
The panel's
Goal is the planner's sentence; the terminal has a line an errand (the turn it
began, why, where, how it ended, and the levels and gold after it), and at
the end the party's state.

``--headless`` prints a line a game, then the totals, with the torches and
the dark turns of the visits to dungeons, by the errand they were made on. A seed plays the same
game in the window and without it. Nothing is saved. Esc closes the window;
after the last game any key does.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import math
import multiprocessing
import os
import random
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL, AssetManager  # noqa: E402
from py_exodus.constants import MARK_LEVEL, SOSARIA  # noqa: E402

# batch.py turns the window off for its own batches when it is imported; the
# window here is this script's choice (--headless), so its driver is put back.
_DRIVER = os.environ.get("SDL_VIDEODRIVER")
import line_ups  # noqa: E402

from py_exodus.autoplay.batch import build_party  # noqa: E402
from py_exodus.autoplay.notetaker import NoteTaker  # noqa: E402

if _DRIVER is None:
    os.environ.pop("SDL_VIDEODRIVER", None)
else:
    os.environ["SDL_VIDEODRIVER"] = _DRIVER
from py_exodus.entities.stat_targets import targets  # noqa: E402
from py_exodus.hands import gates, sea  # noqa: E402
from py_exodus.hands.answers import Failed, Press  # noqa: E402
from py_exodus.hands.chart import Chart  # noqa: E402
from py_exodus.hands.eyes import look  # noqa: E402
from py_exodus.player.pen import Pen  # noqa: E402
from py_exodus.player.player import Choice, Player  # noqa: E402
from py_exodus.quest import fill  # noqa: E402
from py_exodus.quest.book import COAST, GROUND, OPEN_KINDS, SPOT_KINDS, Book  # noqa: E402
from py_exodus.quest.clues import FACTS  # noqa: E402
from py_exodus.quest.tree import Ask  # noqa: E402
from py_exodus.quest.view import CARDS, DUNGEONS, EXOTIC_KINDS, MARKS, WHO_SLACK, Spot, measure  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402
from py_exodus.world.shrine import POINT  # noqa: E402

from ap2_records import Deaths, Outings, Visits, light  # noqa: E402

FRAME = 1 / 60
TURNS = 40_000  # a game's most, but for one played to the win
#: A game played to the win: wins take 50,000 to 80,000 turns, so one this
#: long is going round in circles (user, 2026-12-22: stop a stuck game).
WIN_TURNS = 200_000
#: Frames without a key (ten minutes of the game's time): the game ends as
#: "neither", stuck. A watcher's guard; it has never happened.
STILL = 60 * 60 * 10
ENDS = ("reached", "dead", "neither")
#: Whose game it is: the standard party, or the seed's own sensible random one,
#: the same that the old autoplay's batches play with ``--random-party``. A
#: line-up of ideal characters (line_ups.py) goes by its letters instead.
STANDARD, RANDOMISH = "standard", "randomish"
#: The needs of the tree a game with ``--kit`` is played for.
KIT = (*(f"mark:{m}" for m in MARKS), *(f"exotic:{k}" for k in EXOTIC_KINDS))

#: What a game with ``--win`` tells the turns of besides, the last of them the end.
WIN = (*KIT, "cure_learnt", *(f"card:{c}" for c in CARDS), "top_level", "win")

Shown = Callable[[Any, bool], None]


@dataclass
class Game:
    seed: int
    end: str = ""  # one of ENDS, or "stopped" (opening's stop_at)
    why: str = ""  # for "neither": what stopped it
    turns: int = 0
    keys: int = 0
    levels: str = ""
    gold: int = 0
    deaths: list[str] = field(default_factory=list)  # what killed each who died
    dead: list[dict] = field(default_factory=list)  # each death as it stood (Deaths.detail)
    choices: list[Choice] = field(default_factory=list)
    outings: list[dict] = field(default_factory=list)  # what each errand did to the party (Outings)
    visits: list[dict] = field(default_factory=list)  # each visit to a dungeon (Visits)
    state: str = ""  # the party at the end, as the terminal shows it
    secs: float = 0.0
    kit: dict[str, int] = field(default_factory=dict)  # each of KIT or WIN, and the turn the party had it
    trips: list[tuple[int, int, int]] = field(default_factory=list)  # for stats: the turn, the points, the gold
    shadow: list[str] = field(default_factory=list)  # with --shadow, what the second Book has (Shadow.lines)
    book: list[str] = field(default_factory=list)  # a discovery game for the win: its Book at the end (pages)


#: The kinds of spot whose every place seen is told with its turn.
PLACES = tuple(k for k in SPOT_KINDS if k not in (*OPEN_KINDS, GROUND, COAST, "whirlpool", "pirate"))


def seen(book: Book, chart: Chart) -> list[str]:
    """Each place the Book has, by kind, where it lies and the turn it was
    first seen; those crossed off too."""
    return [
        f"{kind} {_where(s, chart)} at turn {turn:,}"
        for kind in PLACES for s in (*book.spots(kind), *book.crossed(kind))
        if (turn := book.seen_at(kind, s)) is not None
    ]  # fmt: skip


def _where(spot: Spot, chart: Chart) -> str:
    """A place by its name: that of what is entered there, on Sosaria."""
    gate = chart.leads_to(spot.x, spot.y) if spot.map_id == SOSARIA else None
    level = f", level {spot.z + 1}" if spot.map_id in DUNGEONS else ""
    place = spot.map_id if gate is None else gate
    return f"{MAP_ID_TO_LABEL.get(place, place)} ({spot.x},{spot.y}){level}"


def pages(book: Book, chart: Chart) -> list[str]:
    """The Book by page: the facts as they were heard, the places, and what
    has something left to tell."""
    told = sorted(book.heard.items(), key=lambda one: one[1][2])
    out = [f"  the Book: {len(book.facts)} of {len(FACTS)} facts"]
    out += [f"    {fact}: heard {line!r} in {_where(at, chart)} at turn {turn:,}" for fact, (line, at, turn) in told]
    out.append("    never heard: " + (", ".join(f for f in FACTS if f not in book.facts) or "none"))
    out += ["  places:", *(f"    {place}" for place in seen(book, chart))]
    left = [f"{kind}: {len(book.spots(kind))} left" for kind in OPEN_KINDS if book.spots(kind)]
    return [*out, "  to look over: " + ("; ".join(left) or "nothing")]


class Shadow:
    """A second Book and map beside a walkthrough player's, empty at first:
    fed every look the player's hands note, as a discovery game's are, and
    written by a pen of their own."""

    def __init__(self, assets: AssetManager, player: Player) -> None:
        self.book, self.chart, self.full = fill.new(), Chart.blank(assets), player.book
        self.pen = Pen(self.book, self.chart, player.planner.tree)
        self._last = None
        hands, notice, write, answered = player.hands, player.hands._notice, player.pen.write, player.pen.answered

        def noticed(sight: Any) -> None:
            arrives = sight.map_id != hands._map_id
            notice(sight)
            if arrives:
                self.chart.enter(sight.map_id)
            self.chart.note(sight, hands._key)
            sea.note(sight, self.book)
            gates.note(sight, self.book, self._last)
            self._last = sight

        def written(sight: Any, order: Any = None) -> None:
            write(sight, order)
            self.pen.write(sight, order)

        def heard(sight: Any, asked: Any) -> None:
            answered(sight, asked)
            self.pen.answered(sight, asked)

        hands._notice, player.pen.write, player.pen.answered = noticed, written, heard

    def lines(self) -> list[str]:
        out = []
        for kind in SPOT_KINDS:
            written = (*self.book.spots(kind), *self.book.crossed(kind))
            same = [s for s in written if s in self.full.spots(kind)]
            off = [s for s in written if s not in same]
            unseen = [s for s in self.full.spots(kind) if s not in written]
            if written or unseen:
                allowed = kind == "shrine" or kind in OPEN_KINDS
                where = ", ".join(f"{s.map_id}:({s.x},{s.y},{s.z})" for s in off)
                out.append(f"  shadow {kind}: {len(same)} on the full Book's squares, {len(off)} off"
                           f"{' (' + where + ')' if off and not allowed else ''}{'' if allowed or not off else ' OFF'},"
                           f" {len(unseen)} of the full Book's never seen")
        return out + [f"  shadow seen: {place}" for place in seen(self.book, self.chart)]


def opening(seed: int, args: argparse.Namespace, assets: AssetManager, shown: Shown,
            say: Callable[..., None] = lambda *words, **how: None,
            stop_at: Callable[[Any, Player], bool] | None = None) -> Game:
    """One game, from the new party to its end, or to the frame at which
    ``stop_at(state machine, player)`` says yes ("stopped"; ap2_moment.py)."""
    random.seed(seed)
    if line_ups.is_line_up(args.party):
        party = line_ups.party(args.party)
    else:
        party = build_party(world_seed=seed, random_party=args.party == RANDOMISH, autoplay="2.0")
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    player = Player.new(assets, discovery=args.discovery)
    shadow = Shadow(assets, player) if args.shadow else None
    notes = None if args.headless else NoteTaker()  # the notebook, for the mini map
    game, began = Game(seed), time.monotonic()
    wanted, short = WIN if args.win else KIT if args.kit else (), _short(party)
    said, still, deaths, outings = 0, 0, Deaths(party, player), Outings(party, player)
    visits = Visits(party, player)
    goal = "the win" if args.win else "the Marks and the Exotics" if args.kit else f"level {args.level}"
    say(f"seed {seed}: to {goal}, " + (f"at most {args.turns:,} turns" if args.turns < math.inf else "however long"))
    while True:
        answer = player.step(sm)
        sm.update(FRAME)
        deaths.look(sm)
        outings.look(sm)
        game.keys += (pressed := isinstance(answer, Press))
        visits.look(sm, game.keys)
        still = 0 if pressed else still + 1
        for c in player.choices[said:]:
            outings.ended(c)
            say(errand_line(c, party))
            _have(game, player, sm, wanted)
            if (bought := short - _short(party)) > 0:
                game.trips.append((party.moves, bought, bought * POINT))
                say(f"  turn {party.moves:>6,}  {bought} points bought, {short - bought} still short")
            short = _short(party)
        said = len(player.choices)
        if not args.headless:  # for the window alone
            sm.autoplay_goal, sm.autoplay_subgoal = player.why(), SimpleNamespace(rows=player.said())
            notes.watch_map(sm.current_screen)
            notes.watch(sm.current_screen, quiet=True)
        shown(sm, pressed)
        living = [m for m in party.members if not m.is_disabled()]
        if party.exodus_defeated:  # at once: its errand has no line yet
            game.end, game.kit["win"] = "reached", party.moves
        elif answer == Failed("over") or not living:
            game.end = "dead"
        elif not args.win and (len(game.kit) == len(wanted) if wanted else _grown(living, party, args.level)):
            game.end = "reached"
        elif party.moves >= args.turns:
            game.end, game.why = "neither", f"{args.turns:,} turns"
        elif still >= STILL:
            game.end, game.why = "neither", f"no key in {STILL:,} frames"
        elif stop_at is not None and stop_at(sm, player):
            game.end = "stopped"
        if game.end:
            break
    game.turns, game.gold, game.deaths, game.dead = party.moves, party.gold, deaths.causes, deaths.details
    outings.over()
    visits.over(game.keys)
    game.outings, game.visits = outings.done, visits.done
    game.levels = "/".join("dead" if m.is_disabled() else str(m.level) for m in party.members)
    game.choices, game.state = list(player.choices), watch_hands._state(party)
    game.secs = time.monotonic() - began
    game.shadow = shadow.lines() if shadow else []
    game.book = pages(player.book, player.chart) if args.discovery and args.win else []
    say(f"{game.end}{': ' + game.why if game.why else ''}, turn {game.turns:,}")
    say(game.state)
    for told in (*game.shadow, *game.book):
        say(told)
    return game


def _grown(living: list, party: Any, level: int) -> bool:
    return sum(m.level >= level for m in living) >= len(party.members) - WHO_SLACK["all_but_one"]


def _have(game: Game, player: Player, sm: Any, wanted: Sequence[str]) -> None:
    """Write down what the party has of ``wanted`` since the last errand."""
    sight = look(sm)
    tree, view = player.planner.tree, player._view(sm, sight)
    for need in wanted:
        if need not in game.kit and measure(view, tree.test_of(Ask(need))):
            game.kit[need] = sight.turn


def _short(party: Any) -> int:
    """The points still to buy, the dead as if alive: a death buys nothing."""
    return sum(max(0, n - getattr(c, stat)) for c, w in zip(party.members, targets(party.members)) for stat, n in w.items())


def place(c: Choice) -> str:
    if c.spot is None:
        return "where it stood"
    return f"{MAP_ID_TO_LABEL.get(c.spot.map_id, c.spot.map_id)} ({c.spot.x},{c.spot.y})"


def errand_line(c: Choice, party: Any) -> str:
    levels = "/".join(str(m.level) for m in party.members)
    return (f"  turn {c.turn:>6,}  {c.why}; {place(c)}: {c.result}, {c.keys} keys"
            f"  (after: levels {levels}, gold {party.gold})")


def line(game: Game) -> str:
    end = f"{game.end} ({game.why})" if game.why else game.end
    died = f", died of {', '.join(game.deaths)}" if game.deaths else ""
    return (f"seed {game.seed:>3}: {end}, turn {game.turns:,}, levels {game.levels}, gold {game.gold}"
            f"{died}{_kit(game)}, {len(game.choices)} errands, {game.keys:,} keys, {game.secs:.0f} s")


def _kit(game: Game) -> str:
    had = "".join(f", {need.split(':')[-1]} {turn:,}" for need, turn in game.kit.items())
    trips = ", ".join(f"{points} for {gold:,} gold at {turn:,}" for turn, points, gold in game.trips)
    return had + (f", stats: {trips}" if trips else "")


def failure(c: Choice) -> str:
    return c.result.removeprefix("failed: ")


def totals(games: list[Game]) -> str:
    ends = Counter(g.end for g in games)
    out = [f"{len(games)} games: " + ", ".join(f"{ends[e]} {e}" for e in ENDS)]
    for end in ENDS:
        turns = [g.turns for g in games if g.end == end]
        if turns:
            out.append(f"{end}: median {statistics.median(turns):,.0f} turns")
    for need in WIN:
        if had := [g.kit[need] for g in games if need in g.kit]:
            out.append(f"{need}: {len(had)} games, median turn {statistics.median(had):,.0f}")
    deaths = Counter(d for g in games for d in g.deaths)
    out.append(f"deaths: {sum(deaths.values())}" + "".join(f"\n  {n:>4} {d}" for d, n in deaths.most_common()))
    choices = [c for g in games for c in g.choices]
    out.append(f"errands: {len(choices):,}, the commonest:")
    out += [f"  {n:>6,} {way}" for way, n in Counter(c.way for c in choices).most_common(10)]
    failed = Counter(failure(c) for c in choices if c.result.startswith("failed"))
    dropped = sum(c.result == "dropped" for c in choices)
    out.append(f"failed: {sum(failed.values()):,} ({_share(sum(failed.values()), len(choices))}); "
               f"dropped by the planner: {dropped:,} ({_share(dropped, len(choices))})")
    out += [f"  {_share(n, len(choices)):>6} {why} ({n:,})" for why, n in failed.most_common()]
    out += ["light on the visits to dungeons:", *(f"  {way}" for way in light([v for g in games for v in g.visits]))]
    out.append(f"{sum(g.keys for g in games):,} keys in {sum(g.secs for g in games):.0f} s")
    return "\n".join(out)


def _share(n: int, whole: int) -> str:
    return f"{100 * n / whole:.1f}%" if whole else "0%"


def party_kind(text: str) -> str:
    """What ``--party`` takes: one of the two kinds, or a line-up."""
    if text in (STANDARD, RANDOMISH) or line_ups.is_line_up(text):
        return text
    raise argparse.ArgumentTypeError(f"{text!r} is not {STANDARD}, {RANDOMISH} or a line-up such as TFCW")


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", "--seeds", dest="seeds", type=watch_hands._seeds, default=range(1), help="7, or 0-99")
    ap.add_argument("--level", type=int, default=MARK_LEVEL, help=f"the level all but one must reach ({MARK_LEVEL})")
    ap.add_argument("--kit", action="store_true", help="play till all four Marks and both Exotics are had instead")
    ap.add_argument("--win", action="store_true", help="play till Exodus has fallen instead")
    ap.add_argument("--turns", type=int, help=f"the most turns a game has ({TURNS:,}; with --win, {WIN_TURNS:,})")
    ap.add_argument("--discovery", action="store_true", help="the party knows nothing of the map or the quest at first")
    ap.add_argument("--party", type=party_kind, default=STANDARD, help="randomish: each seed's own random party, with a "
                    "Wizard-book caster, one who can learn ALCORT and good stats; or a line-up, such as TFCW, Autoplay 1.0's classes (standard)")
    ap.add_argument("--shadow", action="store_true", help="a walkthrough with a second Book, written as discovery would")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--workers", type=int, default=1, help="games at once, headless (1)")
    ap.add_argument("--delay", type=float, default=0.05, help="seconds between keys in the window")
    args = ap.parse_args(given)
    if args.turns is None:
        args.turns = WIN_TURNS if args.win else TURNS
    return args


_ASSETS: AssetManager | None = None


def load_assets() -> AssetManager:
    global _ASSETS
    if _ASSETS is None:
        pygame.init()
        _ASSETS = AssetManager()
        _ASSETS.load_tiles()
        _ASSETS.load_definitions()
    return _ASSETS


def _headless(seed: int, args: argparse.Namespace) -> Game:
    talk = print if len(args.seeds) == 1 else lambda *words, **how: None
    return opening(seed, args, load_assets(), lambda sm, pressed: None, talk)


def main() -> None:
    args = arguments()
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        games = []
        one = functools.partial(_headless, args=args)
        with multiprocessing.Pool(args.workers) if args.workers > 1 else contextlib.nullcontext() as pool:
            for game in pool.imap(one, args.seeds) if pool else map(one, args.seeds):
                games.append(game)
                print(line(game), flush=True)
                if len(args.seeds) > 1 and (told := [*game.shadow, *game.book]):
                    print("\n".join(told), flush=True)
        print(totals(games))
        return
    assets = load_assets()
    draw = watch_hands.window(args.delay)

    def shown(sm: Any, pressed: bool) -> None:
        pygame.display.set_caption(f"py-exodus, Autoplay 2.0: {sm.autoplay_goal}")
        draw(sm, pressed)

    games = [opening(seed, args, assets, shown, print) for seed in args.seeds]
    if len(games) > 1:
        print(totals(games))
    pygame.display.set_caption(f"Seed {games[-1].seed}: {games[-1].end}   (any key closes the window)")
    while pygame.event.wait().type not in (pygame.KEYDOWN, pygame.QUIT):
        pass


if __name__ == "__main__":
    main()
