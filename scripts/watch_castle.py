#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands end the game: the Castle day.

    uv run python scripts/watch_castle.py --seeds 0
    uv run python scripts/watch_castle.py --seeds 0-19 --headless
    uv run python scripts/watch_castle.py --seeds 0-19 --stats start --headless
    uv run python scripts/watch_castle.py --seeds 0-9 --blank --headless

A Thief, a Fighter, a Cleric and a Wizard at the top level, aboard south of the Great Earth
Serpent, with all four Marks and Cards, the Exotics in use, and full
health and magic. ``--stats bought`` (the default) has all it would buy
at the shrines, ``--stats start`` what it was made with; ``--dead N`` has
its first N members dead. It has two orders, one after the other: into
the Castle of Death, and the Cards into the machine. No planner is asked,
so nobody is healed but in the fights. ``--blank`` knows nothing of the
Castle (the Chart knows Sosaria, so the way there is found): a third
order, between the two, looks it over until its plan is known, and the
Cards go in by the order the Time Lord's line tells. An order that fails
there is given again, as the planner would (``AGAIN``).

A line a seed: how it ended, the turns in the Castle, the hit points lost
to fights and to the ball, the magic left, who died of what, and with
``--fights`` what each fight took. Then the medians. Nothing is saved.
``--headless`` plays without the window; Esc closes it.
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import AssetManager  # noqa: E402
from py_exodus.constants import EVOCARE_ROWS, TOP_LEVEL, ArmorType, Status, Transport, WeaponType  # noqa: E402
from py_exodus.entities.character import max_hp_at  # noqa: E402
from py_exodus.entities.stat_targets import stats_short  # noqa: E402
from py_exodus.hands.answers import Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import Chart  # noqa: E402
from py_exodus.hands.eyes import look  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.order import TRIES, Order  # noqa: E402
from py_exodus.hands.chart import SOSARIA  # noqa: E402
from py_exodus.player.orders import from_the_book  # noqa: E402
from py_exodus.quest.fill import everything  # noqa: E402
from py_exodus.quest.tree import load  # noqa: E402
from py_exodus.screens.town import TownScreen  # noqa: E402

STATS = ("bought", "start")
#: With --blank, how often an order that failed is given (the planner would
#: give it again): as often as the hands try what the game may refuse.
AGAIN = TRIES


@dataclass
class Game:
    seed: int
    end: str = ""
    won: bool = False
    turns: int = 0  # in the Castle
    ball: int = 0  # hit points it took from the party
    fights: list[tuple[str, int]] = field(default_factory=list)  # against whom, and the hit points lost
    other: int = 0  # hit points lost to anything else
    magic: int = 0  # percent left
    hp: str = ""
    deaths: list[str] = field(default_factory=list)
    again: int = 0  # orders given again after a failure

    @property
    def fought(self) -> int:
        return sum(lost for _, lost in self.fights)


def ready(party: Any, stats: str, dead: int) -> None:
    """What the quest asks of a party before it sets out."""
    food = next(ask.at_least for ask in load().ways["set_out"].pack if ask.need == "food")
    short = stats_short(party.members)
    for i, member in enumerate(party.members):
        c = member.character
        c.level, c.max_hp = TOP_LEVEL, max_hp_at(TOP_LEVEL)
        c.weapon, c.armor, c.food = WeaponType.EXOTIC, ArmorType.EXOTIC, food
        c.marks, c.cards = [1] * 4, [1] * 4
        if stats == "bought":
            for stat, points in short[i].items():
                setattr(c, stat, getattr(c, stat) + points)
        c.hp, c.mp = c.max_hp, c.max_mp
        if i < dead:
            c.status, c.hp = Status.DEAD, 0


def _chart(blank: bool, assets: AssetManager) -> Chart:
    """The full Chart; or, blank, one that knows Sosaria alone."""
    full = Chart.full(assets)
    return Chart.from_dict({str(SOSARIA): full.to_dict()[str(SOSARIA)]}, assets) if blank else full


def play(seed: int, args: argparse.Namespace, assets: AssetManager, shown: watch_hands.Shown) -> Game:
    book, chart, game = everything(), _chart(args.blank, assets), Game(seed)
    south = max(spot.y for spot in book.spots("serpent"))
    x = book.spots("serpent")[0].x
    party, sm = watch_hands._new_game(seed, (x, south + EVOCARE_ROWS), (0,) * 4, assets)
    ready(party, args.stats, args.dead)
    party.transport = Transport.SHIP
    hands, castle = Hands(chart, book), book.spots("castle")[0]
    ball = TownScreen._exodus_castle_ball

    def hps() -> list[int]:
        return [m.hp for m in party.members]

    def note(before: list[int], what: str) -> int:
        """The hit points lost since ``before``, and who died of it."""
        game.deaths.extend(f"{m.profession.value.title()} ({what})" for m, had in zip(party.members, before) if had > 0 >= m.hp)
        return sum(max(0, had - m.hp) for had, m in zip(before, party.members))

    def falls(screen: TownScreen) -> None:
        nonlocal had
        before = hps()
        try:
            ball(screen)
        finally:
            game.ball += note(before, "the ball")
            had = hps()

    had, entered, foe = hps(), None, ""
    TownScreen._exodus_castle_ball = falls
    try:
        looks = (("explore_castle", "castle_plan"),) if args.blank else ()
        orders = [(does, need) for does, need in (("set_out", "at_castle"), *looks, ("enter_castle", "win"))]
        given = 0
        while orders:
            does, need = orders[0]
            hands.give(Order(does, need, castle, **from_the_book(book)))
            given += 1
            answer: Any = None
            while not isinstance(answer, (Done, Failed)):
                answer = hands.step(sm)
                sm.update(watch_hands.FRAME)
                fighting = look(sm).place == "fight"
                if fighting and not foe:
                    foe = sm.current_screen.creature_tile
                    game.fights.append((foe, 0))
                lost = note(had, foe or "the way")
                if foe:
                    game.fights[-1] = (foe, game.fights[-1][1] + lost)
                else:
                    game.other += lost
                had, foe = hps(), foe if fighting else ""
                shown(sm, isinstance(answer, Press))
            if does == "set_out":
                entered = party.moves
            if answer == Done() or answer != Failed("over") and args.blank and given < AGAIN:
                game.again += answer != Done()
                given = given * (answer != Done())
                orders = orders[answer == Done():]
                continue
            break
    finally:
        TownScreen._exodus_castle_ball = ball
    living = [m for m in party.members if not m.is_disabled()]
    game.won = bool(party.exodus_defeated)
    game.end = "won" if game.won else "died" if not living else f"{does} failed: {answer.why}"
    game.turns = party.moves - (entered or party.moves)
    most = sum(m.max_mp for m in party.members)
    game.magic = 100 * sum(m.mp for m in living) // most if most else 0
    game.hp = "/".join(str(m.hp) for m in party.members)
    return game


def line(game: Game, fights: bool) -> str:
    out = (f"seed {game.seed:>3}: {game.end}, {game.turns} turns, {len(game.fights)} fights took {game.fought} HP, "
           f"the ball {game.ball}, else {game.other}, magic left {game.magic}%, HP {game.hp}"
           + (f", dead: {', '.join(game.deaths)}" if game.deaths else "")
           + (f", given again {game.again}" if game.again else ""))  # fmt: skip
    return out + "".join(f"\n      {foe}: {lost}" for foe, lost in game.fights) if fights else out


def totals(games: Sequence[Game]) -> str:
    def middle(what: str) -> str:
        values = sorted(getattr(g, what) for g in games)
        return f"{statistics.median(values):.0f} ({values[0]}-{values[-1]})"

    by: dict[str, list[int]] = {}
    for foe, lost in (f for g in games for f in g.fights):
        by.setdefault(foe, []).append(lost)
    return "\n".join([
        f"{sum(g.won for g in games)} of {len(games)} won, {sum(len(g.deaths) for g in games)} deaths; medians (least-most): "
        f"{middle('turns')} turns, fights {middle('fought')} HP, the ball {middle('ball')} HP, magic left {middle('magic')}%",
        *(f"  {foe}: {len(v)} fights, {statistics.mean(v):.0f} HP each, {max(v)} at most" for foe, v in sorted(by.items())),
    ])  # fmt: skip


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", "--seed", type=watch_hands._seeds, default=range(1), help="7, or 0-19")
    ap.add_argument("--stats", choices=STATS, default=STATS[0])
    ap.add_argument("--dead", type=int, default=0, metavar="N", help="so many are dead as it sets out")
    ap.add_argument("--fights", action="store_true", help="what each fight took")
    ap.add_argument("--blank", action="store_true", help="nothing of the Castle known")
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
    games = []
    for seed in args.seeds:
        games.append(play(seed, args, assets, shown))
        print(line(games[-1], args.fights), flush=True)
    print(totals(games))


if __name__ == "__main__":
    main()
