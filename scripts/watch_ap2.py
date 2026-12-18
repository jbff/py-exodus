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
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# First: it points PY_EXODUS_SAVE_DIR at a new temp folder, before the game
# is imported. Nothing is saved to the user's own.
import watch_hands  # noqa: E402, I001
import pygame  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL, AssetManager  # noqa: E402

# batch.py turns the window off for its own batches when it is imported; the
# window here is this script's choice (--headless), so its driver is put back.
_DRIVER = os.environ.get("SDL_VIDEODRIVER")
from py_exodus.autoplay.batch import build_party  # noqa: E402

if _DRIVER is None:
    os.environ.pop("SDL_VIDEODRIVER", None)
else:
    os.environ["SDL_VIDEODRIVER"] = _DRIVER
from py_exodus.hands.answers import Failed, Press  # noqa: E402
from py_exodus.hands.eyes import _where  # noqa: E402
from py_exodus.player.player import Choice, Player  # noqa: E402
from py_exodus.quest.fill import everything  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402
from py_exodus.screens.combat_screen import CombatScreen  # noqa: E402
from py_exodus.screens.dungeon_screen import DungeonScreen  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.screens.town import TownScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

FRAME = 1 / 60
TURNS = 40_000  # a game's most
#: Frames without a key (ten minutes of the game's time): the game ends as
#: "neither", stuck. A watcher's guard; it has never happened.
STILL = 60 * 60 * 10
ENDS = ("reached", "dead", "neither")
HURTING_TRAPS = ("ACID TRAP!", "BOMB TRAP!")  # a chest's, as the game says them
MAP_SCREENS = (OverworldScreen, TownScreen, DungeonScreen)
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
    dead: list[dict] = field(default_factory=list)  # each death as it stood (_Deaths.detail)
    choices: list[Choice] = field(default_factory=list)
    outings: list[dict] = field(default_factory=list)  # what each errand did to the party (_Outings)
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
    said, still, deaths, outings = 0, 0, _Deaths(party, player), _Outings(party, player)
    say(f"seed {seed}: to level {args.level}, at most {args.turns:,} turns")
    while True:
        answer = player.step(sm)
        sm.update(FRAME)
        deaths.look(sm)
        outings.look()
        goal, now, why = player.said()
        sm.autoplay_goal, sm.autoplay_subgoal = goal, SimpleNamespace(label=now, detail=why and f"Why: {why}")
        game.keys += (pressed := isinstance(answer, Press))
        still = 0 if pressed else still + 1
        for c in player.choices[said:]:
            outings.ended(c)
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
    game.turns, game.gold, game.deaths, game.dead = party.moves, party.gold, deaths.causes, deaths.details
    outings.over()
    game.outings = outings.done
    game.levels = "/".join("dead" if m.is_disabled() else str(m.level) for m in party.members)
    game.choices, game.state = list(player.choices), watch_hands._state(party)
    game.secs = time.monotonic() - began
    say(f"{game.end}{': ' + game.why if game.why else ''}, turn {game.turns:,}")
    say(game.state)
    return game


class _Deaths:
    """What killed each member who died: the monsters of the fight they died
    in, a trap, hunger or poison; else the game's last words."""

    def __init__(self, party: Any, player: Any = None) -> None:
        self.party, self.player, self.causes, self.details = party, player, [], []
        self._hp_fight: list[int] = []  # each member's health, in 100, as the fight began
        self._alive, self._poisoned = [not m.is_disabled() for m in party.members], [False] * len(party.members)
        self._fight: tuple[int, str] | None = None
        self._fighting = False  # at the last look: a wipe ends the fight and the game at once
        self._place: Any = None  # the last screen with a log: a wipe leaves the game at once
        self._map: Any = None  # the last screen with a map

    def look(self, sm: Any) -> None:
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and (self._fight is None or self._fight[0] != id(fight)):
            names = sorted({m.name.lower() for m in fight.arena.monsters}) or [str(fight.creature_tile)]
            self._fight = id(fight), " and ".join(names)
            self._hp_fight = [_pct(m) for m in self.party.members]
        for i, m in enumerate(self.party.members):
            alive = not m.is_disabled()
            if self._alive[i] and not alive:
                in_fight = bool(fight or self._fighting)
                self.causes.append(self._fight[1] if in_fight else self._cause(m, i, sm))
                self.details.append(self.detail(m, i, in_fight))
            self._alive[i] = alive
            self._poisoned[i] = alive and m.status.name == "POISONED"
        self._fighting = fight is not None
        if hasattr(sm.screen_stack[-1], "text_log"):
            self._place = sm.screen_stack[-1]
        self._map = next((s for s in reversed(sm.screen_stack) if isinstance(s, MAP_SCREENS)), self._map)

    def detail(self, m: Any, i: int, in_fight: bool) -> dict:
        """The death as it stood: who, at what level and health (in 100, as
        the errand set out and, in a fight, as it began), where, how far from
        the nearest healer in the planner's steps, and the errand that was on."""
        out = self.player and self.player._now
        member = out.view["members"][i] if out else None
        at = Spot(*_where(self._map)[:3]) if self._map else None
        healers = self.player.book.spots("healer") if self.player else ()
        costs = self.player.planner.costs if self.player else None
        return {
            "cause": self.causes[-1], "level": m.level, "max_hp": m.max_hp, "food": m.food,
            "class": m.profession.value, "turn": self.party.moves, "gold": self.party.gold,
            "hp_errand": member and 100 * member["hp"] // max(1, member["max_hp"]),
            "hp_fight": self._hp_fight[i] if in_fight and self._hp_fight else None,
            "at": at and tuple(at[:3]),
            "healer": min((costs.travel(at, h) for h in healers), default=None) if at and costs else None,
            "way": out.errand.way if out else None, "emergency": out.errand.emergency if out else None,
            "living": sum(not p.is_disabled() for p in self.party.members),
        }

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


def _pct(m: Any) -> int:
    return 0 if m.is_disabled() else 100 * m.hp // max(1, m.max_hp)


class _Outings:
    """What each errand did to the party while its order was being done
    (opening_figures.py measures the costs from them): when another takes
    over, it stops, keeping what happened, and goes on if its order is given
    again. One still open when the game ends is kept as "over"."""

    def __init__(self, party: Any, player: Any) -> None:
        self.party, self.player, self.done = party, player, []
        self._kept: dict[int, tuple[Any, dict]] = {}  # id of an order -> (it, its record so far)
        self._now: tuple[Any, dict] | None = None  # the order being done, and the party as it took over

    def _party(self) -> dict:
        members = self.party.members
        living = sorted(m.level for m in members if not m.is_disabled()) or [1]
        return {
            "turn": self.party.moves, "gold": self.party.gold, "food": sum(m.food for m in members),
            "hp": [0 if m.is_disabled() else m.hp for m in members], "max": [m.max_hp for m in members],
            "exp": [m.exp for m in members], "alive": [not m.is_disabled() for m in members],
            "poisoned": [m.status.name == "POISONED" for m in members],
            "level": living[min(1, len(living) - 1)],  # as the cost table counts it
        }

    def look(self) -> None:
        """At every frame: the worst the errand being done has come to."""
        out, now = self.player._now, self._party()
        if self._now and self._now[0] is not out:
            self._stop(now)
        if out is None:
            return
        if self._now is None:
            self._now = out, now
            sums = dict.fromkeys(("poisoned", "died", "turns", "gold", "food", "hp", "healed", "exp"), 0)
            self._kept.setdefault(id(out), (out, {**sums, "level": now["level"], "least": 101, "set_out": _least(now)}))
        r, s = self._kept[id(out)][1], self._now[1]
        r["least"] = min(r["least"], _least(now))
        r["poisoned"] |= any(b and not a for a, b in zip(s["poisoned"], now["poisoned"]))
        r["died"] |= any(a and not b for a, b in zip(s["alive"], now["alive"]))

    def _stop(self, e: dict) -> None:
        """Another order takes over: what this one's stretch did."""
        out, s = self._now
        self._now = None
        r, alive = self._kept[id(out)][1], s["alive"]
        r["turns"] += e["turn"] - s["turn"]
        r["gold"] += e["gold"] - s["gold"]
        r["food"] += e["food"] - s["food"]
        r["hp"] += sum(e["hp"]) - sum(s["hp"])
        r["healed"] += sum(max(0, 100 * (b - a) // m) for a, b, m in zip(s["hp"], e["hp"], e["max"]))
        r["exp"] += sum(b - a for a, b, live in zip(s["exp"], e["exp"], alive) if live) / max(1, sum(alive))
        r["died"] |= any(a and not b for a, b in zip(alive, e["alive"]))

    def ended(self, c: Choice) -> None:
        key = next((k for k, (o, _) in self._kept.items()
                    if (o.turn, o.errand.way) == (c.turn, c.way) and o not in self.player._outs), None)
        if key is not None:
            self._keep(key, c.result, c.keys)

    def over(self) -> None:
        """The game has ended: the errands still open, as they stand."""
        for key, (out, _) in list(self._kept.items()):
            self._keep(key, "over", out.keys)

    def _keep(self, key: int, result: str, keys: int) -> None:
        if self._now and id(self._now[0]) == key:
            self._stop(self._party())
        out, r = self._kept.pop(key)
        hurt = int(r.pop("set_out") > 25 >= r.pop("least"))
        self.done.append({**r, "way": out.errand.way, "spot": out.errand.spot, "at": out.view["at"],
                          "result": result, "keys": keys, "hurt": hurt})


def _least(p: dict) -> int:
    """The health of the worst off of the living, in 100."""
    return min((100 * h // m for h, m, a in zip(p["hp"], p["max"], p["alive"]) if a), default=0)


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
        pygame.display.set_caption(f"py-exodus, Autoplay 2.0: {sm.autoplay_goal}. Now: {sm.autoplay_subgoal.label}")
        draw(sm, pressed)

    games = [opening(seed, args, assets, shown, print) for seed in args.seeds]
    if len(games) > 1:
        print(totals(games))
    pygame.display.set_caption(f"Seed {games[-1].seed}: {games[-1].end}   (any key closes the window)")
    while pygame.event.wait().type not in (pygame.KEYDOWN, pygame.QUIT):
        pass


if __name__ == "__main__":
    main()
