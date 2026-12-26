#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands at sea: the sea day.

    uv run python scripts/watch_sea.py --trial 1
    uv run python scripts/watch_sea.py --headless
    uv run python scripts/watch_sea.py --voyages 0-19 --headless
    uv run python scripts/watch_sea.py --gates 0-23 --headless
    python scripts/watch_sea.py --whirlpool 0-9 --blank --headless
    python scripts/watch_sea.py --digs 0-9 --blank --headless --workers 2

A party by Britain's bay with one errand: be on a square of Sosaria. A
frigate lies in the bay. Each trial is a row of ``TRIALS``: where the
party and the ships are, what the wind and the sea do, and how it must
end. The wind and the whirlpool are the game's own, by the seed, but for
what a row says; no monster comes but those a row puts there.

``--voyages`` plays no trial: it sails from the bay to Fawn and home, a
seed each, with the game's own monsters, wind and whirlpool, and measures
it. ``--gates`` does the same with no ship, to the door of the Dungeon of
the Snake and home by moongate, a phase of the moons each (and the seed).
``--whirlpool`` sails from the bay until the whirlpool has taken the ship
(hands/sea_jobs.to_the_whirlpool), a seed each. ``--digs`` plays the whole
player, from where a new game starts, a frigate in the bay and the three
clues of the digs heard, until everyone has both Exotics (or ``DIG_TURNS``),
a seed each. ``--blank`` starts each from an empty map: the whirlpool's
search from a map that holds only what one voyage to Fawn and home showed,
and the digs in discovery (a Book of the clues and the hunting grounds), so
the isles are looked for and dug.
Nothing is saved. ``--headless`` plays without the window; Esc closes it.
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

import functools  # noqa: E402
import multiprocessing  # noqa: E402

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager  # noqa: E402
from py_exodus.constants import MARK_LEVEL, SOSARIA, START, ArmorType, Direction, Transport, WeaponType  # noqa: E402
from py_exodus.entities.character import max_hp_at  # noqa: E402
from py_exodus.hands import go  # noqa: E402
from py_exodus.hands.answers import Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import Chart, Square  # noqa: E402
from py_exodus.hands.eyes import Sight, look  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.jobs import JOBS  # noqa: E402
from py_exodus.hands.order import Next, Order, Walk  # noqa: E402
from py_exodus.hands.sea_jobs import to_the_whirlpool  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.quest import tree  # noqa: E402
from py_exodus.quest.book import Book  # noqa: E402
from py_exodus.quest.fill import everything  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.special_commands import DIGS  # noqa: E402

TO = "to"  # the job of the day: be on the order's spot
BAY = (45, 17)  # where the frigate lies, a step from the mainland
FAR = (5, 60)  # the sea in the southwest, away from where the day sails
WHIRL = "to_the_whirlpool"  # the job, by the name the tree will give it
DIG_TURNS = 30_000  # the most a game of --digs plays
#: The Exotics, as a member has them: in use, and the pack.
EXOTICS = (("weapon", "weapons", WeaponType.EXOTIC), ("armor", "armors", ArmorType.EXOTIC))


def _to(order: Order, sight: Sight, chart: Chart) -> Next:
    here = (sight.x, sight.y)
    return Done() if here == order.spot[1:3] else Walk(SOSARIA, (order.spot[1:3],))


@dataclass(frozen=True)
class Trial:
    n: int
    words: str
    goals: tuple[Square, ...]  # an order each
    ends: tuple[Done | Failed, ...]
    start: Square = START
    aboard: bool = False
    ship: Square | None = BAY  # where one lies
    known: Square | None = BAY  # where the book has one
    wind: Direction | None = Direction.SOUTH  # as it begins; None: a calm
    held: int = 0  # so many turns the wind stays as it began
    monsters: tuple[tuple[str, Square], ...] = ()
    whirlpool: Square = FAR
    still: bool = False  # the whirlpool stays there
    fights: bool = False  # one before every key
    landings: int | None = None  # how often the party leaves a ship; None: not looked at


def trials(chart: Chart) -> tuple[Trial, ...]:
    fawn, yew = (chart.ways_in(MAP_NAME_TO_ID[name])[0] for name in ("FAWN", "YEW"))
    there, home = (fawn,), (fawn, START)
    ok, no_way = Done(), Failed("no way")
    winds = (*Direction, None)
    return (
        *(Trial(i, f"to Fawn and home, setting sail {'in a calm' if w is None else 'with the wind in the ' + w.name.lower()}",
                home, (ok, ok), wind=w, held=15, landings=2) for i, w in enumerate(winds, 1)),
        Trial(6, "a fight before every key, to Fawn and home", home, (ok, ok), fights=True, landings=2),
        Trial(7, "a calm longer than its patience", there, (ok,), wind=None, held=40),
        Trial(8, "the ship it remembers is gone", there, (no_way,), start=(37, 24), ship=None),
        Trial(9, "no ship is known", there, (no_way,), start=(40, 24), known=None),
        Trial(10, "the ship lies out of every step's reach", there, (no_way,), ship=(50, 12), known=(50, 12)),
        Trial(11, "a pirate in line with the way", home, (ok, ok), monsters=(("pirate", (50, 8)),)),
        Trial(12, "the whirlpool on the way out of the bay", there, (ok,), whirlpool=(46, 12), still=True),
        Trial(13, "aboard off Fawn, with a goal on the mainland", (yew,), (ok,), start=(30, 1), aboard=True, ship=None, known=None, landings=1),
        Trial(14, "to both isles of the Exotics and home", (*DIGS, START), (ok,) * 3, landings=3),
        Trial(15, "a goal on land, though a ship lies by", (yew,), (ok,), landings=0),
    )  # fmt: skip


class Game:
    """One party, and what its voyage was like."""

    def __init__(self, seed: int, assets: AssetManager, shown: watch_hands.Shown, start: Square = START) -> None:
        self.party, self.sm = watch_hands._new_game(seed, start, (0,) * 4, assets)
        self.shown, self.map = shown, self.sm.current_screen
        self.book = Book()
        self.hands = Hands(Chart.full(assets), self.book)
        for member in self.party.members:
            member.character.level, member.character.max_hp = MARK_LEVEL, max_hp_at(MARK_LEVEL)
            member.hp, member.food = member.max_hp, 2000
        self.keys: list[str] = []
        self.squares: list[Square] = []
        self.fights = 0
        self.noted: Chart | None = None  # a map besides the hands' that learns every look on Sosaria

    def ship(self, at: Square) -> None:
        self.party.dynamic_objects.append({"tile": "frigate", "x": at[0], "y": at[1]})

    def run(self, goal: Square | None, before: Callable[[], None] = lambda: None, order: Order | None = None) -> Done | Failed:
        """The order (with none, to be on ``goal``), to its end. ``before``
        is called when a key is due."""
        self.hands.give(order or Order(TO, "", Spot(SOSARIA, *goal)))
        first, due = len(self.keys), True
        while len(self.keys) - first < watch_hands.MAX_KEYS:
            sight = look(self.sm)
            if self.noted is not None and sight.place == "surface":
                self.noted.note(sight)
            if due and sight.waiting == "command" and sight.place == "surface":
                due = False
                self.squares.append((sight.x, sight.y))
                before()
            fighting = look(self.sm).place == "fight"
            answer = self.hands.step(self.sm)
            if isinstance(answer, (Done, Failed)):
                return answer
            if isinstance(answer, Press) and not fighting:
                self.keys.append(answer.key)
                due = True
            self.sm.update(watch_hands.FRAME)
            self.fights += look(self.sm).place == "fight" and not fighting
            self.shown(self.sm, isinstance(answer, Press))
        return Failed(f"no end in {watch_hands.MAX_KEYS} keys")


def play(trial: Trial, seed: int, assets: AssetManager, shown: watch_hands.Shown) -> tuple[Game, list[str]]:
    """The trial: its game, and what was not as its row says."""
    game = Game(seed, assets, shown, trial.start)
    party, world = game.party, game.map
    world.creatures[:] = [{"name": k, "tile_name": k, "tile": k, "variant": 0, "x": x, "y": y} for k, (x, y) in trial.monsters]
    world.random_encounters_enabled = bool(trial.monsters)
    world._spawn_wandering_creature = lambda: None
    party.wind_direction = trial.wind
    world.whirlpool.x, world.whirlpool.y = trial.whirlpool
    if trial.aboard:
        party.transport = Transport.SHIP
    if trial.ship:
        game.ship(trial.ship)
    if trial.known:
        game.book.note_ships(SOSARIA, (), {trial.known})

    def before() -> None:
        for member in party.members:
            member.character.max_hp = member.hp = 9999  # what is tried is the way, not the party
        if party.moves < trial.held:
            party.wind_direction = trial.wind
        if trial.still:
            world.whirlpool.x, world.whirlpool.y = trial.whirlpool
        if trial.fights:
            world._trigger_combat("serpent")
            game.fights += 1

    ends = tuple(game.run(goal, before) for goal in trial.goals)
    wrong = [f"ended {', '.join(map(said, ends))}"] * (ends != trial.ends)
    landings = game.keys.count("x")
    if trial.landings not in (None, landings):
        wrong.append(f"left a ship {landings} times")
    if trial.still and any(max(abs(x - trial.whirlpool[0]), abs(y - trial.whirlpool[1])) < 2 for x, y in game.squares):
        wrong.append("sailed beside the whirlpool")
    return game, wrong


def said(end: Done | Failed) -> str:
    return "done" if end == Done() else f"failed: {end.why}"


def voyage(seed: int, goals: Sequence[Square], assets: AssetManager, shown: watch_hands.Shown) -> tuple[str, dict[str, float] | None]:
    """To Fawn and home with all that is the game's own; the numbers of a
    voyage that came home."""
    game = Game(seed, assets, shown)
    game.ship(BAY)
    game.book.note_ships(SOSARIA, (), {BAY})
    ends = [game.run(goal) for goal in goals]
    row = {"keys": len(game.keys), "waits": game.keys.count("space"), "fights": game.fights,
           "hp lost": sum(m.max_hp - m.hp for m in game.party.members)}  # fmt: skip
    line = ", ".join([f"seed {seed:>3}: " + "; ".join(map(said, ends)), *(f"{v} {k}" for k, v in row.items())])
    return line, row if all(end == Done() for end in ends) else None


def by_gate(phase: int, assets: AssetManager, shown: watch_hands.Shown) -> tuple[str, dict[str, float] | None]:
    """To the Dungeon of the Snake and home with no ship, the moons at
    ``phase`` as it sets out, with the game's own monsters."""
    game = Game(phase, assets, shown)
    game.book = everything()
    game.hands = Hands(Chart.full(assets), game.book)
    game.party.moon_phase = phase
    snake, legs, ends = game.hands._chart.ways_in(MAP_NAME_TO_ID["SNAKE"])[0], [], []
    for goal in (snake, START):
        first, then = len(game.keys), game.party.moon_phase
        ends.append(game.run(goal))
        keys = game.keys[first:]
        legs.append((then, len(keys), keys.count("space")))
    row = {"keys there": legs[0][1], "waits there": legs[0][2], "keys home": legs[1][1], "waits home": legs[1][2],
           "fights": game.fights, "hp lost": sum(m.max_hp - m.hp for m in game.party.members)}  # fmt: skip
    line = ", ".join([f"phase {phase:>2}: " + "; ".join(map(said, ends)), *(f"{v} {k}" for k, v in row.items())])
    return line, row if all(end == Done() for end in ends) else None


def whirlpool(seed: int, blank: bool, assets: AssetManager, shown: watch_hands.Shown) -> tuple[str, bool]:
    """From the bay, with the game's own whirlpool and monsters, until it
    has taken the ship. ``blank``: from a map that holds what one voyage to
    Fawn and home showed, made first."""
    game = Game(seed, assets, shown)
    game.ship(BAY)
    game.book.note_ships(SOSARIA, (), {BAY})
    voyage = ""
    if blank:
        game.noted = Chart.blank(assets)
        ends = [game.run(goal) for goal in trials(Chart.full(assets))[0].goals]
        game.hands, game.noted = Hands(game.noted, game.book), None
        voyage = f"after a voyage ({'; '.join(map(said, ends))}, {len(game.keys)} keys), "
    first = len(game.keys)
    end = game.run(None, order=Order(WHIRL, "afloat", None))
    keys = game.keys[first:]
    there = str(game.sm.current_screen.map_id) == str(MAP_NAME_TO_ID["AMBROSIA"])
    return (f"seed {seed:>3}: {voyage}{said(end)}{', on Ambrosia' if there else ''}, {len(keys)} keys,"
            f" {keys.count('space')} waits, {game.fights} fights"), end == Done() and there


def _held(party) -> bool:
    """Every living member has both Exotics, in use or in the pack."""
    living = [m.character for m in party.members if not m.is_disabled()]
    return bool(living) and all(getattr(c, used) == kind or getattr(c, pack).get(kind, 0) for c in living for used, pack, kind in EXOTICS)


def digs(seed: int, blank: bool, assets: AssetManager, shown: watch_hands.Shown, say=lambda line: None) -> tuple[str, bool]:
    """The whole player, from where a new game starts, at the Mark of Kings'
    level, a frigate in the bay and the dig clues heard, until everyone has
    both Exotics. ``blank``: discovery. ``say`` is given each errand's line."""
    from ap2_records import Deaths
    from watch_ap2 import FRAME, errand_line
    from watch_explore import party_at

    sm, party = party_at(seed, MARK_LEVEL, assets, ship=True)
    player = Player.new(assets, discovery=blank)
    for fact in tree.load().ways["dig_isle"].knows:
        player.book.learn(fact)
    began, end, said, deaths = time.monotonic(), f"{DIG_TURNS:,} turns", 0, Deaths(party, player)
    while party.moves < DIG_TURNS:
        answer = player.step(sm)
        sm.update(FRAME)
        deaths.look(sm)
        shown(sm, isinstance(answer, Press))
        for c in player.choices[said:]:
            say(errand_line(c, party))
        said = len(player.choices)
        if _held(party):
            end = "both dug"
            break
        if answer == Failed("over") or not any(not m.is_disabled() for m in party.members):
            end = "dead"
            break
    kinds = ("dig_weapon", "dig_armour", "dig_isle", "explore_sea", "explore")
    done = {k: [c.result for c in player.choices if c.way == k] for k in kinds}
    tally = "; ".join(f"{k} {len(r)} ({sum(x == 'done' for x in r)} done)" for k, r in done.items() if r)
    sites = ", ".join(f"{k} {s.x},{s.y}" for k in ("dig:weapon", "dig:armour") for s in player.book.spots(k))
    return (f"seed {seed:>3}: {end}, turn {party.moves:,}, {time.monotonic() - began:.0f} s; {tally};"
            f" sites in the Book: {sites or 'none'}" + (f"; died of {', '.join(deaths.causes)}" if deaths.causes else "")), end == "both dug"


def _headless_digs(seed: int, blank: bool) -> tuple[str, bool]:
    from watch_ap2 import load_assets

    return digs(seed, blank, load_assets(), lambda sm, pressed: None)


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", type=watch_hands._seeds, default=range(1, 16), help="7, or 1-6 (all 15)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--voyages", type=watch_hands._seeds, metavar="SEEDS", help="instead: to Fawn and home, 0-19, measured")
    ap.add_argument("--gates", type=watch_hands._seeds, metavar="PHASES", help="instead: to the Snake and home by moongate, 0-23")
    ap.add_argument("--whirlpool", type=watch_hands._seeds, metavar="SEEDS", help="instead: from the bay into the whirlpool")
    ap.add_argument("--digs", type=watch_hands._seeds, metavar="SEEDS", help="instead: the whole player, until both Exotics are dug")
    ap.add_argument("--blank", action="store_true", help="--whirlpool and --digs: from an empty map")
    ap.add_argument("--workers", type=int, default=1, help="--digs: games at once, headless (1)")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--delay", type=float, default=0.08, help="seconds between keys in the window")
    return ap.parse_args(given)


def _to_ambrosia(order: Order, sight, chart):
    """The job until the whirlpool has the ship, as the visit asks for it."""
    return Done() if sight.map_id == MAP_NAME_TO_ID["AMBROSIA"] else to_the_whirlpool(order, sight, chart)


def main() -> None:
    args = arguments()
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    assets = AssetManager()
    assets.load_tiles()
    assets.load_definitions()
    shown = (lambda sm, pressed: None) if args.headless else watch_hands.window(args.delay)
    JOBS[TO] = _to
    JOBS[WHIRL] = _to_ambrosia
    if args.digs is not None:
        if args.headless and args.workers > 1:
            with multiprocessing.Pool(args.workers) as pool:
                games = list(pool.imap(functools.partial(_headless_digs, blank=args.blank), args.digs))
        else:
            say = print if len(args.digs) == 1 else lambda line: None
            games = [digs(seed, args.blank, assets, shown, say) for seed in args.digs]
        for line, _ok in games:
            print(line, flush=True)
        print(f"{sum(ok for _line, ok in games)} of {len(games)}: both Exotics dug")
        return
    if args.whirlpool is not None:
        games = []
        for seed in args.whirlpool:
            games.append(whirlpool(seed, args.blank, assets, shown))
            print(games[-1][0], flush=True)
        print(f"{sum(ok for _line, ok in games)} of {len(games)} reached Ambrosia")
        return
    find, searches = go.find, []
    go.find = lambda *a, **how: searches.append(how.get("ships") is not None) or find(*a, **how)
    rows = trials(Chart.full(assets))
    many = args.voyages if args.gates is None else args.gates
    if many is not None:
        kept = []
        for seed in many:
            searches.clear()
            line, row = voyage(seed, rows[0].goals, assets, shown) if args.gates is None else by_gate(seed, assets, shown)
            print(f"{line}, {sum(searches)} searches by sea", flush=True)
            kept += [row] * (row is not None)
        print(f"{len(kept)} of {len(many)} came home; medians: "
              + ", ".join(f"{statistics.median(r[k] for r in kept):.0f} {k}" for k in (kept[0] if kept else ())))  # fmt: skip
        return
    bad = []
    for trial in rows:
        if trial.n not in args.trial:
            continue
        searches.clear()
        began = time.monotonic()
        game, wrong = play(trial, args.seed, assets, shown)
        bad += [trial.n] * bool(wrong)
        print(f"{trial.n:>2}  {trial.words}\n      {', '.join(map(said, trial.ends))}: "
              + ("as its row says" if not wrong else "NOT as its row says: " + "; ".join(wrong))
              + f" ({len(game.keys)} keys, {game.keys.count('space')} waits, {game.fights} fights, "
              f"{sum(searches)} searches by sea, {time.monotonic() - began:.1f} s)", flush=True)  # fmt: skip
    print("all as their rows say" if not bad else f"not as their rows say: {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
