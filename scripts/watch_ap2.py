#!/usr/bin/env python3
"""Watch Autoplay 2.0 play the opening of a real game (py_exodus/player).

    uv run python scripts/watch_ap2.py --seed 1
    uv run python scripts/watch_ap2.py --seed 1 --level 2 --delay 0.02
    uv run python scripts/watch_ap2.py --seeds 0-99 --headless --workers 4

A new standard party starts beside Lord British's castle. The planner chooses
each errand and the hands carry it out: it readies its gear, hunts, eats,
heals and goes to Lord British for its levels. The game ends when all but one
of the living are at the level (5), when the party is dead, or after 40,000
turns. The panel's Goal is the planner's sentence; the terminal has a line an
errand (the turn it began, why, where, how it ended, and the levels and gold
after it), and at the end the party's state.

``--headless`` prints a line a game, then the totals. A seed plays the same
game in the window and without it. Nothing is saved. Esc closes the window;
after the last game any key does.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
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
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL, AssetManager  # noqa: E402
from py_exodus.autoplay.batch import build_party  # noqa: E402
from py_exodus.hands.answers import Failed, Press  # noqa: E402
from py_exodus.player.player import Choice, Player  # noqa: E402
from py_exodus.quest.fill import everything  # noqa: E402
from py_exodus.screens.combat_screen import CombatScreen  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

FRAME = 1 / 60
TURNS = 40_000  # a game's most
#: Frames without a key (ten minutes of the game's time): the game ends as
#: "neither", stuck. A watcher's guard; it has never happened.
STILL = 60 * 60 * 10
ENDS = ("reached", "dead", "neither")
HURTING_TRAPS = ("ACID TRAP!", "BOMB TRAP!")  # a chest's, as the game says them
SHOOTERS = OverworldScreen.LW_SHOOTERS  # they fire at the party on the surface

Shown = Callable[[Any, bool], None]


@dataclass
class Game:
    seed: int
    end: str = ""  # one of ENDS
    why: str = ""  # for "neither": what stopped it
    turns: int = 0
    keys: int = 0
    levels: str = ""
    gold: int = 0
    deaths: list[str] = field(default_factory=list)  # what killed each who died
    choices: list[Choice] = field(default_factory=list)
    state: str = ""  # the party at the end, as the terminal shows it
    secs: float = 0.0


def opening(seed: int, args: argparse.Namespace, assets: AssetManager, shown: Shown,
            say: Callable[..., None] = lambda *words, **how: None) -> Game:
    """One game, from the new party to its end."""
    random.seed(seed)
    party = build_party(world_seed=seed)
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    player = Player(assets, everything())
    game, began = Game(seed), time.monotonic()
    said, still, deaths = 0, 0, _Deaths(party)
    say(f"seed {seed}: to level {args.level}, at most {args.turns:,} turns")
    while True:
        answer = player.step(sm)
        sm.update(FRAME)
        deaths.look(sm)
        sm.autoplay_goal = player.why()
        pressed = isinstance(answer, Press)
        game.keys += pressed
        still = 0 if pressed else still + 1
        for c in player.choices[said:]:
            say(errand_line(c, party))
        said = len(player.choices)
        shown(sm, pressed)
        living = [m for m in party.members if not m.is_disabled()]
        if answer == Failed("over") or not living:
            game.end = "dead"
        elif sum(m.level >= args.level for m in living) >= len(party.members) - 1:
            game.end = "reached"
        elif party.moves >= args.turns:
            game.end, game.why = "neither", f"{args.turns:,} turns"
        elif still >= STILL:
            game.end, game.why = "neither", f"no key in {STILL:,} frames"
        if game.end:
            break
    game.turns, game.gold, game.deaths = party.moves, party.gold, deaths.causes
    game.levels = "/".join("dead" if m.is_disabled() else str(m.level) for m in party.members)
    game.choices, game.state = list(player.choices), watch_hands._state(party)
    game.secs = time.monotonic() - began
    say(f"{game.end}{': ' + game.why if game.why else ''}, turn {game.turns:,}")
    say(game.state)
    return game


class _Deaths:
    """What killed each member who died: the monsters of the fight they died
    in, a trap, hunger or poison; else the game's last words."""

    def __init__(self, party: Any) -> None:
        self.party, self.causes = party, []
        self._alive = [not m.is_disabled() for m in party.members]
        self._poisoned = [False] * len(party.members)
        self._fight: tuple[int, str] | None = None
        self._fighting = False  # at the last look: a wipe ends the fight and the game at once
        self._place: Any = None  # the last screen with a map: a wipe leaves the game at once

    def look(self, sm: Any) -> None:
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and (self._fight is None or self._fight[0] != id(fight)):
            names = sorted({m.name.lower() for m in fight.arena.monsters}) or [str(fight.creature_tile)]
            self._fight = id(fight), " and ".join(names)
        for i, m in enumerate(self.party.members):
            alive = not m.is_disabled()
            if self._alive[i] and not alive:
                self.causes.append(self._fight[1] if fight or self._fighting else self._cause(m, i, sm))
            self._alive[i] = alive
            self._poisoned[i] = alive and m.status.name == "POISONED"
        self._fighting = fight is not None
        if hasattr(sm.screen_stack[-1], "text_log"):
            self._place = sm.screen_stack[-1]

    def _cause(self, m: Any, i: int, sm: Any) -> str:
        """The game's own words first; a shot is silent."""
        screen = sm.screen_stack[-1] if hasattr(sm.screen_stack[-1], "text_log") else self._place
        log = getattr(screen, "text_log", None)
        said = [line.strip() for line in (log.lines[-4:] if log else [])]
        trap = next((line for line in reversed(said[-2:]) if line in HURTING_TRAPS), None)
        if trap:
            return trap.rstrip("!").lower()
        if said[-1:] == ["GET CHEST!"]:  # the trap's line is lost when it ends the game
            return "a chest's trap"
        if m.food <= 0 and "STARVING!" in said:
            return "hunger"
        if self._poisoned[i] and "POISON!" in said:
            return "poison"
        shooters = {
            str(c.get("tile_name", "")).lower() for c in getattr(screen, "creatures", ())
            if str(c.get("tile_name", "")).lower() in SHOOTERS and _in_reach(c, self.party)
        }  # fmt: skip
        if shooters:
            return f"shot by a {' or a '.join(sorted(shooters))}"
        return f"outside a fight ({said[-1].lower() if said else 'nothing said'})"


def _in_reach(c: dict, party: Any) -> bool:
    """A shot flies straight or on the diagonal, three squares at most (the
    overworld's ``_lw_monster_shoot``)."""
    dx, dy = abs(party.x - c["x"]), abs(party.y - c["y"])
    return max(dx, dy) <= 3 and (dx == 0 or dy == 0 or dx == dy)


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
            f"{died}, {len(game.choices)} errands, {game.keys:,} keys, {game.secs:.0f} s")


def failure(c: Choice) -> str:
    return c.result.removeprefix("failed: ")


def totals(games: list[Game]) -> str:
    ends = Counter(g.end for g in games)
    out = [f"{len(games)} games: " + ", ".join(f"{ends[e]} {e}" for e in ENDS)]
    for end in ENDS:
        turns = [g.turns for g in games if g.end == end]
        if turns:
            out.append(f"{end}: median {statistics.median(turns):,.0f} turns")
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
    out.append(f"{sum(g.keys for g in games):,} keys in {sum(g.secs for g in games):.0f} s")
    return "\n".join(out)


def _share(n: int, whole: int) -> str:
    return f"{100 * n / whole:.1f}%" if whole else "0%"


def arguments(given: Sequence[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", "--seeds", dest="seeds", type=watch_hands._seeds, default=range(1), help="7, or 0-99")
    ap.add_argument("--level", type=int, default=5, help="the level all but one must reach (5)")
    ap.add_argument("--turns", type=int, default=TURNS, help=f"the most turns a game has ({TURNS:,})")
    ap.add_argument("--headless", action="store_true", help="no window")
    ap.add_argument("--workers", type=int, default=1, help="games at once, headless (1)")
    ap.add_argument("--delay", type=float, default=0.05, help="seconds between keys in the window")
    return ap.parse_args(given)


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
