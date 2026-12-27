#!/usr/bin/env python3
"""Watch Autoplay 2.0 find its way about a world it has never seen (stage 7,
task 3: looking round).

    python scripts/watch_explore.py --seeds 0-9 --headless --workers 2
    python scripts/watch_explore.py --seeds 0-9 --ship --headless --workers 2
    python scripts/watch_explore.py --seed 3 --level 7

A new party of the seed, every member at ``--level`` (5) with the HP of it
and food for a long while, plays discovery (``Player.new(assets,
discovery=True)``): an empty notebook but for the hunting grounds, and an
empty map. ``--ship`` puts a frigate in the bay beside the start. It plays
until no region of Sosaria still to look over on foot has a way there
(with ``--ship``: nor one by ship, with a ship in hand, as a ship lost is
won again), or ``--turns`` (20,000).

For each seed it prints the towns and dungeons in the Book against those
on the land the party began on, as the full map has them (with
``--ship``: on every land whose shore a ship from the bay reaches), and
whether the whirlpool was in sight; what killed whoever died; every turn
passed (``space``), with the order that passed it, the walk it was on and
what it waited for; the turns, and the seconds a thousand turns took.
Nothing is saved. ``--headless`` plays without the window.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import multiprocessing
import os
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import watch_hands  # noqa: E402, I001  (first: saves go to a temp folder)
from watch_ap2 import FRAME, build_party, errand_line, load_assets  # noqa: E402
from watch_sea import BAY  # noqa: E402
from ap2_records import Deaths  # noqa: E402
import pygame  # noqa: E402

from py_exodus.assets import AssetManager  # noqa: E402
from py_exodus.constants import SIZE, SOSARIA, Transport  # noqa: E402
from py_exodus.entities.character import max_hp_at  # noqa: E402
from py_exodus.hands import sea  # noqa: E402
from py_exodus.hands.answers import Failed, Press  # noqa: E402
from py_exodus.hands.chart import BESIDE, Chart  # noqa: E402
from py_exodus.hands.eyes import look  # noqa: E402
from py_exodus.hands.go import in_the_way  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.player.trips import NO_WAY  # noqa: E402
from py_exodus.quest import tree  # noqa: E402
from py_exodus.quest.book import TOWN, UNSEEN, UNSEEN_SEA  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

TURNS = 20_000
FOOD = 2000  # each, as the sea day has it (watch_sea): the trial is of looking round, not of the grocer
#: The places' tiles on Sosaria, and the Book's kinds for them.
PLACES = {"towne": TOWN, "castle": TOWN, "dungeon": "dungeon"}
#: The tree's way for each kind of region.
_WAYS = {w.spot: w.id for w in tree.load().ways.values() if w.does == "explore"}


@dataclass
class Game:
    seed: int
    turns: int = 0
    secs: float = 0.0
    end: str = ""
    found: list[str] = field(default_factory=list)  # places of the land(s) asked for, in the Book
    missed: list[str] = field(default_factory=list)  # and not
    whirlpool: bool = False
    deaths: list[str] = field(default_factory=list)  # what killed each who died
    passed: list[str] = field(default_factory=list)  # each space key: the turn, the order and its walk
    errands: list[str] = field(default_factory=list)


def party_at(seed: int, level: int, assets: AssetManager, ship: bool = False) -> tuple[Any, Any]:
    """A new party of the seed beside Lord British's castle, every member at
    ``level`` with its HP full and ``FOOD``; ``ship``: a frigate in the bay."""
    random.seed(seed)
    party = build_party(world_seed=seed, autoplay="2.0")
    for member in party.members:
        member.character.level, member.character.max_hp = level, max_hp_at(level)
        member.hp, member.food = member.max_hp, FOOD
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    if ship:  # after the map is loaded: it takes the objects of the map it loads
        party.dynamic_objects.append({"tile": "frigate", "x": BAY[0], "y": BAY[1]})
    return sm, party


def places(assets: AssetManager, start: tuple[int, int], by_ship: bool) -> dict[tuple[int, int], str]:
    """By square, the Book's kind of each town, castle and dungeon on the
    land the party begins on (``by_ship``: or on a land whose shore a ship
    from the bay reaches), as the full map has them."""
    full = Chart.full(assets)
    lands = sea.lands(full, SOSARIA)
    reached = {lands[start]}
    if by_ship:
        water = full.walks(SOSARIA, {BAY}, Transport.SHIP)
        reached |= {lands.get(full.on_map(SOSARIA, x + dx, y + dy)) for x, y in water for dx, dy in BESIDE}
    found = {}
    for (x, y), name in (((i % SIZE, i // SIZE), n) for i, n in enumerate(full.land(SOSARIA))):
        near = {lands.get(full.on_map(SOSARIA, x + dx, y + dy)) for dx, dy in ((0, 0), *BESIDE)}
        if name in PLACES and near & reached - {None}:
            found[x, y] = PLACES[name]
    return found


def explored(player: Player, sight: Any, ship: bool) -> bool:
    """No region still to look over on foot has a way there; with ``ship``,
    nor one by ship, while the party has a ship: one the whirlpool sank is
    won again from a pirate (the tree's need "ship")."""
    kinds = (UNSEEN, UNSEEN_SEA) if ship else (UNSEEN,)
    if ship and not sea.has_ship(sight, player.chart, player.book):
        return False
    return all(player.trips.toll(sight, _WAYS[k], s) == NO_WAY for k in kinds for s in player.book.spots(k))


def waited_for(player: Player, sight: Any, order: Any) -> str:
    """What a turn passed was for, as Go (hands/go.py) or the job has it."""
    go, here = player.hands._go, (sight.x, sight.y)
    if go is None or not go._route:
        return f"the order's {order.need}"  # a rest's HP or magic, a hunt's prey
    if go._windbound(sight, player.chart, here):
        return f"the wind ({sight.wind or 'a calm'})"
    if go._hop(here):
        return "a moongate"
    return "someone in the way" if go._route[0] in in_the_way(sight) else "nothing named"


def play(seed: int, args: argparse.Namespace, assets: AssetManager, shown: watch_hands.Shown, say=lambda *a: None) -> Game:
    sm, party = party_at(seed, args.level, assets, args.ship)
    player, game, began = Player.new(assets, discovery=True), Game(seed), time.monotonic()
    wanted = places(assets, (party.x, party.y), args.ship)
    said, deaths = 0, Deaths(party, player)
    while True:
        sight = look(sm)
        game.whirlpool |= any(f.name == "whirlpool" for f in sight.figures)
        answer = player.step(sm)
        sm.update(FRAME)
        deaths.look(sm)
        sm.autoplay_goal = player.why()
        order = player.hands._order  # the one that pressed it: an emergency may have taken over at this look
        if answer == Press("space") and order is not None:
            trip = player.hands._trip
            game.passed.append(f"turn {sight.turn:,}: {order.does} for {order.need} {order.shop}".rstrip()
                               + f" at ({sight.x},{sight.y}) {sight.craft}" + (f", walk {trip[1]!r}" if trip else ", no walk")
                               + f", for {waited_for(player, sight, order)}")
        shown(sm, isinstance(answer, Press))
        for c in player.choices[said:]:
            game.errands.append(errand_line(c, party))
            say(game.errands[-1])
        if len(player.choices) > said and explored(player, look(sm), args.ship):
            game.end = "explored"
        said = len(player.choices)
        if answer == Failed("over") or not [m for m in party.members if not m.is_disabled()]:
            game.end = "dead"
        elif party.moves >= args.turns:
            game.end = f"{args.turns:,} turns"
        if game.end:
            break
    book = player.book
    for at, kind in sorted(wanted.items()):
        name = f"{kind} ({at[0]},{at[1]})"
        written = (*book.spots(kind), *book.crossed(kind), *book.spots("castle"))
        (game.found if any(s[1:3] == at for s in written) else game.missed).append(name)
    game.turns, game.secs, game.deaths = party.moves, time.monotonic() - began, deaths.causes
    return game


def lines(game: Game, ship: bool) -> list[str]:
    where = "the lands a ship reaches" if ship else "the land it began on"
    out = [f"seed {game.seed:>3}: {game.end}, turn {game.turns:,}, {1000 * game.secs / max(game.turns, 1):.1f} s a 1,000 turns;"
           f" of {where}: {len(game.found)} of {len(game.found) + len(game.missed)} places in the Book"
           + (f", whirlpool {'seen' if game.whirlpool else 'not seen'}" if ship else "")
           + (f"; died of {', '.join(game.deaths)}" if game.deaths else "")]
    out += [f"  missed {m}" for m in game.missed]
    out += [f"  passed {p}" for p in game.passed]
    return out


def _headless(seed: int, args: argparse.Namespace) -> Game:
    talk = print if len(args.seeds) == 1 else lambda *words: None
    return play(seed, args, load_assets(), lambda sm, pressed: None, talk)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", "--seeds", dest="seeds", type=watch_hands._seeds, default=range(1), help="7, or 0-9")
    ap.add_argument("--ship", action="store_true", help="a frigate in the bay; look over the sea too")
    ap.add_argument("--level", type=int, default=5, help="every member's level (5)")
    ap.add_argument("--turns", type=int, default=TURNS, help=f"the most turns a game has ({TURNS:,})")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--workers", type=int, default=1, help="games at once, headless (1)")
    ap.add_argument("--delay", type=float, default=0.02, help="seconds between keys in the window")
    args = ap.parse_args()
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        one = functools.partial(_headless, args=args)
        with multiprocessing.Pool(args.workers) if args.workers > 1 else contextlib.nullcontext() as pool:
            games = list(pool.imap(one, args.seeds) if pool else map(one, args.seeds))
            for game in games:
                print("\n".join(lines(game, args.ship)), flush=True)
        whole = sum(not g.missed and (g.whirlpool or not args.ship) for g in games)
        print(f"{whole} of {len(games)} found every place{' and the whirlpool' if args.ship else ''};"
              f" {sum(len(g.passed) for g in games)} turns passed;"
              f" {1000 * sum(g.secs for g in games) / max(1, sum(g.turns for g in games)):.1f} s a 1,000 turns")
        return
    assets, draw = load_assets(), watch_hands.window(args.delay)

    def shown(sm: Any, pressed: bool) -> None:
        pygame.display.set_caption(f"py-exodus, looking round: {sm.autoplay_goal}")
        draw(sm, pressed)

    for seed in args.seeds:
        print("\n".join(lines(play(seed, args, assets, shown, print), args.ship)))


if __name__ == "__main__":
    main()
