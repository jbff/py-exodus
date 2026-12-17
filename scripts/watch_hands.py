#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands take a party to Lord British (py_exodus/hands).

    uv run python scripts/watch_hands.py --seed 7
    uv run python scripts/watch_hands.py --seeds 0-99 --headless

The standard party, its kit in hand, starts on a square of Sosaria's mainland
drawn by the seed. A seed plays the same game in the window and without it.
Nothing is saved. ``--headless`` prints a line a game, then the totals: raised,
failed (and why), died, keys, seconds. The shortest way is the keys it would
take with nobody about. Esc closes the window.
"""
from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["PY_EXODUS_SAVE_DIR"] = tempfile.mkdtemp(prefix="py-exodus-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402

from py_exodus.assets import AssetManager  # noqa: E402
from py_exodus.autoplay.party_gen import generate_standard_party  # noqa: E402
from py_exodus.constants import BASE_HEIGHT, BASE_WIDTH, ArmorType, WeaponType  # noqa: E402
from py_exodus.entities.party import Party  # noqa: E402
from py_exodus.hands.answers import Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import SIZE, SOSARIA, Chart  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.order import Order  # noqa: E402
from py_exodus.hands.route import find  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

FRAME = 1 / 60
CASTLE, GATE, INSIDE = 1, (45, 18), (32, 62)
BESIDE_HIM = Spot(CASTLE, 32, 15)
MAX_KEYS = 5000


@dataclass
class Game:
    seed: int
    start: tuple[int, int]
    end: str = f"failed: no end in {MAX_KEYS} keys"
    levels: str = ""
    shortest: int = 0
    keys: int = 0
    secs: float = 0.0


def play(seed: int, args: argparse.Namespace, assets: AssetManager, shown: Callable[[Any, bool], None]) -> Game:
    """One game. ``shown`` is called after each look, and told if a key was pressed."""
    random.seed(seed)
    chart = Chart.full(assets)
    party = Party()
    for member, exp in zip(generate_standard_party(), args.exp):
        member.weapon, member.armor, member.exp = WeaponType.DAGGER, ArmorType.CLOTH, exp
        party.add_member(member)
    party.x, party.y = args.start or _square(seed, chart)
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))

    game = Game(seed, (party.x, party.y), shortest=_shortest(chart, party))
    began = time.monotonic()
    hands = Hands(chart)
    hands.give(Order("see_lord_british", "level", BESIDE_HIM))
    while game.keys < MAX_KEYS:
        answer = hands.step(sm)
        if isinstance(answer, (Done, Failed)):
            game.end = "raised" if answer == Done() else "died" if answer == Failed("over") else f"failed: {answer.why}"
            break
        game.keys += isinstance(answer, Press)
        sm.update(FRAME)
        shown(sm, isinstance(answer, Press))
    game.levels = "/".join(str(m.level) if not m.is_disabled() else "dead" for m in party.members)
    game.secs = time.monotonic() - began
    return game


def _square(seed: int, chart: Chart) -> tuple[int, int]:
    """Any square that can be walked to the castle from."""
    dice = random.Random(seed)
    while True:
        at = dice.randrange(SIZE), dice.randrange(SIZE)
        if at != GATE and not chart.takes_away(SOSARIA, *at) and _steps(chart, SOSARIA, at, GATE):
            return at


def _steps(chart: Chart, map_id: int, start: tuple[int, int], goal: tuple[int, int]) -> int:
    way = find(chart, map_id, start, [goal])
    return len(way.squares) if way else 0


def _shortest(chart: Chart, party: Party) -> int:
    """To the gate, E, to him, and T, member and direction for each level."""
    inside = _steps(chart, CASTLE, INSIDE, BESIDE_HIM[1:3])
    levels = sum(max(0, min(5, m.exp // 100 + 1) - m.level) for m in party.members)
    return _steps(chart, SOSARIA, (party.x, party.y), GATE) + 1 + inside + 3 * levels


def window(delay: float) -> Callable[[Any, bool], None]:
    """Draws the game after each look, and stays a moment after each key,
    the game's time standing still."""
    surface = pygame.display.set_mode((BASE_WIDTH * 3, BASE_HEIGHT * 3))
    pygame.display.set_caption("py-exodus: the hands")
    clock = pygame.time.Clock()

    def show(sm: Any, pressed: bool) -> None:
        sm.render(surface)
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                raise SystemExit
        clock.tick(60)
        if pressed:
            pygame.time.wait(round(1000 * delay))

    return show


def line(game: Game) -> str:
    return (
        f"seed {game.seed:>3} from {game.start}: {game.end}, levels {game.levels}, {game.keys} keys"
        f" (shortest {game.shortest}), {game.secs:.1f} s"
    )


def totals(games: list[Game]) -> str:
    ends = Counter(g.end for g in games)
    out = [f"{len(games)} games: " + ", ".join(f"{n} {end}" for end, n in ends.most_common())]
    raised = [g for g in games if g.end == "raised"]
    if raised:
        keys, shortest = (statistics.median(getattr(g, name) for g in raised) for name in ("keys", "shortest"))
        more = statistics.median(g.keys - g.shortest for g in raised)
        out.append(f"raised, median: {keys:.0f} keys, shortest way {shortest:.0f}, {more:.0f} more than its own shortest")
    out.append(f"{sum(g.keys for g in games):,} keys in {sum(g.secs for g in games):.0f} s")
    return "\n".join(out)


def _seeds(text: str) -> range:
    first, _, last = text.partition("-")
    return range(int(first), int(last or first) + 1)


def _numbers(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in text.split(","))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", "--seeds", dest="seeds", type=_seeds, default=range(1), help="7, or 0-99")
    ap.add_argument("--from", dest="start", type=_numbers, metavar="X,Y", help="start on this square of Sosaria")
    ap.add_argument("--exp", type=_numbers, default=(100,) * 4, metavar="N,N,N,N", help="each member's experience (100)")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--delay", type=float, default=0.08, help="seconds between keys in the window")
    args = ap.parse_args()
    if len(args.exp) != 4 or len(args.start or (0, 0)) != 2:
        ap.error("--exp takes four numbers, --from two")

    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    assets = AssetManager()
    assets.load_tiles()
    assets.load_definitions()
    shown = (lambda sm, pressed: None) if args.headless else window(args.delay)
    games = []
    for seed in args.seeds:
        games.append(play(seed, args, assets, shown))
        print(line(games[-1]), flush=True)
    if len(games) > 1:
        print(totals(games))


if __name__ == "__main__":
    main()
