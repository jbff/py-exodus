#!/usr/bin/env python3
"""Watch Autoplay 2.0's hands play (py_exodus/hands).

    uv run python scripts/watch_hands.py --seed 7
    uv run python scripts/watch_hands.py --day --seed 7
    uv run python scripts/watch_hands.py --door
    uv run python scripts/watch_hands.py --day --seeds 0-99 --headless

They take the party to Lord British. With ``--day`` a party in a bad way goes
shopping instead: the healer, the smiths, the guild and the grocer, each time
the nearest on foot. With ``--door`` it only buys food, behind a locked door in
Death Gulch. The window says what they are doing, in its title and its panel,
and the terminal how each errand ended.

The standard party starts on a square of Sosaria's mainland drawn by the seed.
A seed plays the same game in the window and without it. Nothing is saved.
``--headless`` prints a line a game, then the totals: how they ended, keys,
seconds. The shortest way to Lord British is the keys it would take with nobody
about. Esc closes the window; after the last game any key does.
"""
from __future__ import annotations

import argparse
import atexit
import os
import random
import shutil
import statistics
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# A temp folder for the saves, gone when the run ends.
os.environ["PY_EXODUS_SAVE_DIR"] = tempfile.mkdtemp(prefix="py-exodus-")
atexit.register(shutil.rmtree, os.environ["PY_EXODUS_SAVE_DIR"], True)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL, AssetManager  # noqa: E402
from py_exodus.autoplay.party_gen import generate_standard_party  # noqa: E402
from py_exodus.constants import (  # noqa: E402
    BASE_HEIGHT,
    BASE_WIDTH,
    ArmorType,
    Status,
    Transport,
    WeaponType,
)
from py_exodus.entities.party import Party  # noqa: E402
from py_exodus.hands.answers import Done, Failed, Press  # noqa: E402
from py_exodus.hands.chart import SIZE, SOSARIA, Chart  # noqa: E402
from py_exodus.hands.eyes import Sight, look  # noqa: E402
from py_exodus.hands.hands import Hands  # noqa: E402
from py_exodus.hands.order import Order  # noqa: E402
from py_exodus.hands.route import find  # noqa: E402
from py_exodus.player.player import AGAIN, PASSING  # noqa: E402  (the player's rule)
from py_exodus.quest.fill import everything  # noqa: E402
from py_exodus.quest.tree import load  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

FRAME = 1 / 60
CASTLE, GATE, INSIDE = 1, (45, 18), (32, 62)
GULCH_GATE = 56, 31
STARVING = load().starving  # the tree's line: the hungry raise nobody
BESIDE_HIM = Spot(CASTLE, 32, 15)
MAX_KEYS = 5000  # an order

Shown = Callable[[Any, bool], None]


@dataclass(frozen=True)
class Errand:
    words: str
    does: str
    need: str
    shop: str = ""
    amount: int = 0


FOOD = Errand("Buying food, 100 each", "buy", "food", "grocer", 100)
#: The raised have no hit points: they are healed soon. The poisoned are cured
#: before that.
DAY = (
    Errand("Raising the dead", "pay_healer", "alive", "healer"),
    Errand("Curing the poisoned", "pay_healer", "cured", "healer"),
    Errand("Healing everyone", "pay_healer", "hp", "healer", 100),
    Errand("Selling spare weapons", "sell", "gold", "weapons"),
    Errand("Buying weapons", "buy", "armed", "weapons"),
    Errand("Buying armour", "buy", "armoured", "armour"),
    Errand("Buying torches, 10 in all", "buy", "torches", "guild", 10),
    Errand("Buying keys, 2 in all", "buy", "keys", "guild", 2),
    FOOD,
)


@dataclass
class Game:
    seed: int
    start: tuple[int, int]
    end: str = ""
    levels: str = ""
    shortest: int = 0
    again: int = 0  # errands ordered again
    before: str = ""  # for the title: the last errand, and how it ended
    keys: int = 0
    secs: float = 0.0


def play(seed: int, args: argparse.Namespace, assets: AssetManager, shown: Shown) -> Game:
    """To Lord British."""
    chart = Chart.full(assets)
    party, sm = _new_game(seed, args.start or _square(seed, chart), args.exp, assets)
    game = Game(seed, (party.x, party.y), shortest=_shortest(chart, party))
    began = time.monotonic()
    _tell(sm, "Seeing Lord British", CASTLE)
    end, game.keys = carry_out(sm, Hands(chart), Order("see_lord_british", "level", BESIDE_HIM), shown)
    game.end = "raised" if end == Done() else "died" if end == Failed("over") else f"failed: {end.why}"
    game.levels = "/".join(str(m.level) if not m.is_disabled() else "dead" for m in party.members)
    game.secs = time.monotonic() - began
    return game


def day(seed: int, args: argparse.Namespace, assets: AssetManager, shown: Shown) -> Game:
    """The errands, one after the other. This is the planner's work, done in
    the simplest way: always the nearest shop, and the same errand again if
    somebody was in the way."""
    chart = Chart.full(assets)
    start = args.start or (GULCH_GATE if args.door else _square(seed, chart, land=True))
    party, sm = _new_game(seed, start, args.exp, assets)
    distress(party)
    party.members[0].keys = 2 if args.door else 0
    game, hands, shops = Game(seed, (party.x, party.y), "finished"), Hands(chart), everything()
    talk = not args.headless or len(args.seeds) == 1
    say = print if talk else lambda *words, **how: None
    say(f"seed {seed}, from {game.start}")
    began = time.monotonic()
    for errand in (FOOD,) if args.door else DAY:
        end = _run_errand(errand, shops.spots(errand.shop), game, chart, sm, hands, shown, say)
        if end != Done():
            doing = errand.words.lower()
            game.end = f"died: {doing}" if end == Failed("over") else f"stopped: {doing}, {end.why}"
            break
    if game.end == "finished" and any(m.is_disabled() for m in party.members):
        game.end = "finished, but not all alive"
    game.secs = time.monotonic() - began
    say(_state(party))
    return game


def _run_errand(
    errand: Errand, shops: tuple[Spot, ...], game: Game, chart: Chart, sm: Any, hands: Hands, shown: Shown,
    say: Callable[..., None],
) -> Done | Failed:
    """One errand, and again if somebody was in the way: how it ended."""
    for again in range(1 + AGAIN):
        spot = _nearest(shops, chart, look(sm))
        words = f"{errand.words}, in {MAP_ID_TO_LABEL[spot.map_id]}"
        pygame.display.set_caption(words + game.before)
        _tell(sm, errand.words, spot.map_id)
        say(f"  {words}: ", end="", flush=True)
        order = Order(errand.does, errand.need, spot, errand.amount, shop=errand.shop, starving=STARVING)
        end, keys = carry_out(sm, hands, order, shown)
        how = "done" if end == Done() else "everyone died" if end == Failed("over") else end.why
        say(f"{how}, {keys} keys")
        game.before = f"   (before: {errand.words}: {how})"
        game.keys += keys
        game.again += again > 0
        if end not in PASSING:
            break
    return end


def _tell(sm: Any, goal: str, map_id: int) -> None:
    """For the panel beside the map."""
    sm.autoplay_goal, sm.autoplay_subgoal = goal, SimpleNamespace(label=f"In {MAP_ID_TO_LABEL[map_id]}")


def carry_out(sm: Any, hands: Hands, order: Order, shown: Shown) -> tuple[Done | Failed, int]:
    """One order: its end and its keys. ``shown`` is called after each look,
    and told if a key was pressed."""
    hands.give(order)
    keys = 0
    while keys < MAX_KEYS:
        answer = hands.step(sm)
        if isinstance(answer, (Done, Failed)):
            return answer, keys
        keys += isinstance(answer, Press)
        sm.update(FRAME)
        shown(sm, isinstance(answer, Press))
    return Failed(f"no end in {MAX_KEYS} keys"), keys


def _new_game(
    seed: int, start: tuple[int, int], exp: tuple[int, ...], assets: AssetManager
) -> tuple[Party, StateMachine]:
    random.seed(seed)
    party = Party()
    for member, points in zip(generate_standard_party(), exp):
        member.weapon, member.armor, member.exp = WeaponType.DAGGER, ArmorType.CLOTH, points
        party.add_member(member)
    party.x, party.y = start
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    return party, sm


def distress(party: Party) -> None:
    """Something for every errand to mend. The healthy one has no food; it is
    shared out before the dead are raised."""
    for m, food, gold in zip(party.members, (0, 60, 150, 5), (1400, 100, 900, 600)):
        m.food, m.gold = food, gold
        m.character.weapons, m.character.armors = {}, {}
    thief, fighter, cleric, wizard = (m.character for m in party.members)
    wizard.status, wizard.hp = Status.DEAD, 0
    cleric.status = Status.POISONED
    fighter.hp = fighter.max_hp // 5
    for bare in (thief, wizard):
        bare.weapon, bare.armor = WeaponType.NONE, ArmorType.NONE
    cleric.weapons = {WeaponType.SWORD: 1, WeaponType.DAGGER: 2}


def _nearest(shops: tuple[Spot, ...], chart: Chart, sight: Sight) -> Spot:
    """By the steps over land to its town, from a town's own gate. If there is
    no way to any, the first: the hands will say so. With no shops, here."""
    here = Spot(sight.map_id, sight.x, sight.y)
    at = (sight.x, sight.y) if sight.map_id == SOSARIA else chart.ways_in(sight.map_id)[0]
    gates = {chart.ways_in(spot.map_id)[0]: spot for spot in shops}
    way = find(chart, SOSARIA, at, gates)
    return gates[(at, *way.squares)[-1]] if way else (*shops, here)[0]


def _state(party: Party) -> str:
    rows = [f"  {'':10} level  health    food  gold  in hand     worn"]
    for m in party.members:
        health = "dead" if m.is_disabled() else f"{m.hp}/{m.max_hp}"
        gear = f"{m.weapon.name.lower():10}  {m.armor.name.lower()}"
        rows.append(f"  {m.name:10} {m.level:>5}  {health:8}{m.food:>6}{m.gold:>6}  {gear}")
    torches, keys = (sum(getattr(m, name) for m in party.members) for name in ("torches", "keys"))
    return "\n".join([*rows, f"  torches {torches}, keys {keys}"])


def _square(seed: int, chart: Chart, land: bool = False) -> tuple[int, int]:
    """Any square that can be walked to the castle from, even out of the water
    or the mountains; with ``land``, only one that can be walked back to."""
    dice = random.Random(seed)
    while True:
        at = dice.randrange(SIZE), dice.randrange(SIZE)
        if at == GATE or chart.takes_away(SOSARIA, *at) or not _steps(chart, SOSARIA, at, GATE):
            continue
        if not land or chart.open_to(SOSARIA, *at, Transport.FOOT):
            return at


def _steps(chart: Chart, map_id: int, start: tuple[int, int], goal: tuple[int, int]) -> int:
    way = find(chart, map_id, start, [goal])
    return len(way.squares) if way else 0


def _lord_british_levels(member: Any) -> int:
    """The levels he would give the member now, one visit at a time: the
    game's own rule, on a copy."""
    copy, given = deepcopy(getattr(member, "character", member)), 0
    while copy.meet_lord_british():
        given += 1
    return given


def _shortest(chart: Chart, party: Party) -> int:
    """To the gate, E, to him, and T, member and direction for each level."""
    inside = _steps(chart, CASTLE, INSIDE, BESIDE_HIM[1:3])
    levels = sum(map(_lord_british_levels, party.members))
    return _steps(chart, SOSARIA, (party.x, party.y), GATE) + 1 + inside + 3 * levels


def frames_per_picture(delay: float) -> int:
    """How many of the game's frames go by for each one drawn while no key
    is pressed (fights, walks): 1 at the default 0.05, more as the delay
    shrinks, at most 8. The game plays the same; it is only shown faster."""
    return 8 if delay <= 0 else max(1, min(8, round(0.05 / delay)))


def window(delay: float) -> Shown:
    """Draws the game after each look, and stays a moment after each key,
    the game's time standing still. A shorter delay also skips pictures
    between keys, so fights go faster too."""
    surface = pygame.display.set_mode((BASE_WIDTH * 3, BASE_HEIGHT * 3))
    pygame.display.set_caption("py-exodus: the hands")
    clock = pygame.time.Clock()
    skip, frames = frames_per_picture(delay), [0]

    def show(sm: Any, pressed: bool) -> None:
        frames[0] += 1
        if not pressed and frames[0] % skip:
            return
        sm.render(surface)
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                raise SystemExit
        clock.tick(60)
        if pressed:
            pygame.time.wait(round(1000 * delay))

    return show


def stay_open(game: Game) -> None:
    """The last picture, until a key is pressed or the window is closed."""
    pygame.display.set_caption(f"Seed {game.seed}: {game.end}   (any key closes the window)")
    while pygame.event.wait().type not in (pygame.KEYDOWN, pygame.QUIT):
        pass


def line(game: Game) -> str:
    if game.levels:
        how = f"levels {game.levels}, {game.keys} keys (shortest {game.shortest})"
    else:
        how = f"{game.again} ordered again, {game.keys} keys"
    return f"seed {game.seed:>3} from {game.start}: {game.end}, {how}, {game.secs:.1f} s"


def totals(games: list[Game]) -> str:
    ends = Counter(g.end for g in games)
    out = [f"{len(games)} games: " + ", ".join(f"{n} {end}" for end, n in ends.most_common())]
    raised = [g for g in games if g.end == "raised"]
    if raised:
        keys, shortest = (statistics.median(getattr(g, name) for g in raised) for name in ("keys", "shortest"))
        more = statistics.median(g.keys - g.shortest for g in raised)
        out.append(f"raised, median: {keys:.0f} keys, shortest way {shortest:.0f}, {more:.0f} more than its own shortest")
    finished = [g.keys for g in games if g.end.startswith("finished")]
    if finished:
        again = sum(g.again for g in games)
        out.append(f"finished, median: {statistics.median(finished):.0f} keys; {again} errands ordered again")
    out.append(f"{sum(g.keys for g in games):,} keys in {sum(g.secs for g in games):.0f} s")
    return "\n".join(out)


def _seeds(text: str) -> range:
    first, _, last = text.partition("-")
    return range(int(first), int(last or first) + 1)


def _numbers(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in text.split(","))


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--day", action="store_true", help="a day in town")
    mode.add_argument("--door", action="store_true", help="food from behind Death Gulch's locked door")
    ap.add_argument("--seed", "--seeds", dest="seeds", type=_seeds, default=range(1), help="7, or 0-99")
    ap.add_argument("--from", dest="start", type=_numbers, metavar="X,Y", help="start on this square of Sosaria")
    ap.add_argument("--exp", type=_numbers, default=(100,) * 4, metavar="N,N,N,N", help="each member's experience (100)")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--delay", type=float, default=0.08, help="seconds between keys in the window")
    args = ap.parse_args(given)
    if len(args.exp) != 4 or len(args.start or (0, 0)) != 2:
        ap.error("--exp takes four numbers, --from two")
    return args


def main() -> None:
    args = arguments()
    if args.headless:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    pygame.init()
    assets = AssetManager()
    assets.load_tiles()
    assets.load_definitions()
    shown = (lambda sm, pressed: None) if args.headless else window(args.delay)
    one = day if args.day or args.door else play
    games = []
    for seed in args.seeds:
        games.append(one(seed, args, assets, shown))
        print(line(games[-1]), flush=True)
    if len(games) > 1:
        print(totals(games))
    if not args.headless:
        stay_open(games[-1])


if __name__ == "__main__":
    main()
