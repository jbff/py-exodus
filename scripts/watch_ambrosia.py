#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands on Ambrosia: the Ambrosia day.

    uv run python scripts/watch_ambrosia.py --job home --ship --seeds 0-9 --headless
    uv run python scripts/watch_ambrosia.py --job cards --seeds 3
    uv run python scripts/watch_ambrosia.py --job stats --ship --seeds 0-9 --headless
    uv run python scripts/watch_ambrosia.py --job stats --ship --blank --seeds 0-4 --headless

A level-9 party with both Exotics, 8 keys and 9,000 gold is set down at the
landing, as the whirlpool leaves it, with the game's own monsters of
Ambrosia. ``--ship`` puts a frigate in the pond beside the landing; with none
the party has no way off the landing by water, and winning one from a pirate
is the walk's own business (``--job`` says what is asked):

    home            be on Sosaria, by the way the game's data names
    stats           the visit, for the stats, then home
    cards           the visit, for the Cards, then home

``--blank`` knows nothing of Ambrosia: a blank Chart, and a discovery Book
with the clues for the visit heard; the line then names the shrines the
visit found out. Nothing is saved. ``--headless`` plays without the window; Esc closes it.
"""
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager  # noqa: E402
from py_exodus.constants import SOSARIA, START, ArmorType, WeaponType  # noqa: E402
from py_exodus.entities.character import max_hp_at  # noqa: E402
from py_exodus.hands.answers import Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import Chart  # noqa: E402
from py_exodus.hands.eyes import look  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.jobs import JOBS  # noqa: E402
from py_exodus.hands.order import Order, enter  # noqa: E402
from py_exodus.player.orders import from_the_book  # noqa: E402
from py_exodus.quest.book import Book  # noqa: E402
from py_exodus.quest.fill import everything, new  # noqa: E402
from py_exodus.quest.tree import load  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.screens.overworld import AMBROSIA_LANDING  # noqa: E402

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
LEVEL, KEYS, GOLD = 9, 8, 9_000
POND = (32, 55)  # the water beside the landing, where --ship puts the frigate
HOME = "home"  # the job of the day for the way back
#: What the visit is for, by the job: a Card's trip goes to every shrine whose Card is not held.
NEEDS = {"stats": "stats", "cards": "card:love"}


def _home(order: Order, sight, chart) -> Done | Failed:
    """Be on Sosaria: by the way out, walked to by ``order.enter``."""
    return Done() if sight.map_id == SOSARIA else enter(order, sight, chart, SOSARIA) or Done()


def _party(seed: int, assets: AssetManager):
    """The party at the landing, as the whirlpool leaves it."""
    party, sm = watch_hands._new_game(seed, START, (0,) * 4, assets)
    for member in party.members:
        c = member.character
        c.level, c.max_hp = LEVEL, max_hp_at(LEVEL)
        member.hp, member.food = member.max_hp, 2000
        c.mp = c.max_mp
    party.members[0].character.weapons[WeaponType.EXOTIC] = 1
    party.members[1].character.armors[ArmorType.EXOTIC] = 1
    party.keys, party.gold = KEYS, GOLD
    world = sm.current_screen
    party.whirlpool_return = START
    world._sosaria_creatures = []
    world.map_id = AMBROSIA
    world._load_world_map()
    party.x, party.y = AMBROSIA_LANDING
    return party, sm, world


def _book(blank: bool) -> Book:
    """The walkthrough's; or, blank, one that has heard only what the visit asks."""
    if not blank:
        return everything()  # where the pirates are too
    book = new()
    for fact in load().ways["ambrosia_stats"].knows:
        book.learn(fact)
    return book


def _orders(job: str, book: Book) -> list[Order]:
    home = Order(HOME, "", Spot(SOSARIA, *START))
    if job == "home":
        return [home]
    return [Order("ambrosia", NEEDS[job], Spot(AMBROSIA, *AMBROSIA_LANDING), **from_the_book(book)), home]


def said(end: Done | Failed) -> str:
    return "done" if end == Done() else f"failed: {end.why}"


def play(seed: int, job: str, ship: bool, blank: bool, assets: AssetManager, shown: watch_hands.Shown) -> tuple[bool, str]:
    """One game: whether every order of the job was done, and the line."""
    party, sm, world = _party(seed, assets)
    book = _book(blank)
    if ship:
        party.dynamic_objects.append({"tile": "frigate", "x": POND[0], "y": POND[1]})
        book.note_ships(AMBROSIA, (), {POND})
    hands = Hands(Chart.blank(assets) if blank else Chart.full(assets), book)
    keys, ends, orders = 0, [], _orders(job, book)
    for order in orders:
        hands.give(order)
        while keys < watch_hands.MAX_KEYS:
            answer = hands.step(sm)
            if isinstance(answer, (Done, Failed)):
                ends.append(answer)
                break
            keys += isinstance(answer, Press)
            sm.update(watch_hands.FRAME)
            shown(sm, isinstance(answer, Press))
        else:
            ends.append(Failed(f"no end in {watch_hands.MAX_KEYS} keys"))
        if ends[-1] != Done():
            break
    home = look(sm).map_id == SOSARIA
    hurt = sum(m.max_hp - m.hp for m in party.members)
    ok = all(end == Done() for end in ends) and len(ends) == len(orders) and home
    line = (f"seed {seed:>3}: {', '.join(map(said, ends))}; {'home' if home else 'not home'}, {keys} keys, "
            f"{party.moves} turns, {hurt} HP short, gold {party.gold}")
    named = [f"{kind[len('shrine:'):]} at {x},{y}" for kind, _, x, y, _ in orders[0].memory.get("found", ())]
    return ok, line + (f"; named: {', '.join(named) or 'none'}" if blank and job != HOME else "")


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", default="home", choices=(HOME, *NEEDS), help="home, stats or cards")
    ap.add_argument("--seeds", type=watch_hands._seeds, default=range(0, 10), metavar="A-B")
    ap.add_argument("--ship", action="store_true", help="a frigate in the pond beside the landing")
    ap.add_argument("--blank", action="store_true", help="nothing of Ambrosia known")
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
    JOBS[HOME] = _home
    shown = (lambda sm, pressed: None) if args.headless else watch_hands.window(args.delay)
    results = []
    for seed in args.seeds:
        ok, line = play(seed, args.job, args.ship, args.blank, assets, shown)
        print(line, flush=True)
        results.append(ok)
    print(f"{sum(results)} of {len(results)} did the job")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
