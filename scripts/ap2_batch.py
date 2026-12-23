#!/usr/bin/env python3
"""Whole games of Autoplay 2.0, many at once, each written down.

    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-walk
    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-disco --discovery
    uv run python scripts/ap2_batch.py wipes traces/ap2-walk traces/ap2-disco
    uv run python scripts/ap2_batch.py same traces/before traces/after

``play`` plays each seed to the win or the wipe (or ``--turns``: a game going
round in circles) and writes a file a game, seedNNN.jsonl, a line each:

- ``state``: the party every 100 turns: its gold, food, health, magic, levels,
  torches, keys, gems and powders, where it is and the errand it is on;
- ``errand``: each as it sets out, and why; ``fight``: each, with the party
  before and after; ``death``: who, of what, where, on which errand;
- ``mark``: every 500 keys, a digest of all the game has come to since its
  beginning: the party after every key, and the dice;
- ``end``: how it ended, the turn, what was had when, the seconds it took,
  and the whole game's digest.

A seed whose file has its end is not played again, so a batch that was cut
off goes on. ``wipes`` counts the ends and groups the wipes by cause and
errand, over the batches named. ``same`` says of each seed in both whether it
was the same game, key for key, and if not, by which turn it had parted: that
a change made for speed changed nothing else.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import multiprocessing
import os
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"

import watch_ap2  # noqa: E402  (first: it points the saves at a temp folder)

from py_exodus.assets import MAP_ID_TO_LABEL  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.screens.combat_screen import CombatScreen  # noqa: E402

EVERY_TURNS, EVERY_KEYS = 100, 500
#: Discovery wins have taken up to 221,000 turns (2026-12-23).
MOST_TURNS = 300_000
CARRIED = ("torches", "keys", "gems", "powder")


def _party(party: Any) -> dict:
    """The party as it stands, a list by member."""
    members = party.members
    told = {
        "hp": [0 if m.is_disabled() else m.hp for m in members], "max": [m.max_hp for m in members],
        "mp": [m.mp for m in members], "food": [int(m.food) for m in members], "gold": [m.gold for m in members],
        "level": [m.level for m in members], "status": "".join(m.status.name[0] for m in members),
    }  # fmt: skip
    return told | {c: sum(getattr(m, c) for m in members) for c in CARRIED}


class Record:
    """One game's lines, written as it is played."""

    def __init__(self, seed: int, path: Path) -> None:
        self.seed, self.file = seed, path.open("w", encoding="utf-8", buffering=1)
        self.player: Player | None = None
        self.party: Any = None
        self.digest, self.keys, self.next = hashlib.sha256(), 0, 0
        self.out: Any = None  # the errand that was on at the last look
        self.fight: dict | None = None

    def line(self, kind: str, **what: Any) -> None:
        self.file.write(json.dumps({"kind": kind, **what}, default=str) + "\n")

    def _errand(self) -> dict:
        errand = self.out.errand if self.out else None
        return {"way": errand and errand.way, "emergency": errand and errand.emergency}

    def look(self, sm: Any, pressed: bool) -> None:
        """After every frame of the game."""
        party = self.party = self.party or next(s.party for s in sm.screen_stack if getattr(s, "party", None))
        at = (party.map_id, party.x, party.y)
        if self.player._now is not None and self.player._now is not self.out:
            self.out = self.player._now
            self.line("errand", turn=party.moves, at=at, **self._errand(), why=self.out.why, **_party(party))
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and self.fight is None:
            foes = sorted(m.name.lower() for m in fight.arena.monsters)
            self.fight = {"turn": party.moves, "at": at, **self._errand(), "foes": foes, "before": _party(party)}
        elif fight is None and self.fight is not None:
            self.line("fight", **self.fight, after=_party(party))
            self.fight = None
        if party.moves >= self.next:
            self.line("state", turn=party.moves, at=at, **self._errand(), **_party(party))
            self.next = party.moves + EVERY_TURNS
        if pressed:
            self.keys += 1
            self.digest.update(repr((party.moves, at, list(_party(party).values()))).encode())
            if self.keys % EVERY_KEYS == 0:
                self.mark()

    def mark(self) -> None:
        self.digest.update(repr(random.getstate()).encode())
        self.line("mark", presses=self.keys, turn=self.party.moves, digest=self.digest.hexdigest()[:16])

    def end(self, game: Any, cpu: float) -> dict:
        if self.fight is not None:  # a wipe ends the fight and the game at once
            self.line("fight", **self.fight, after=_party(self.party))
        for death in game.dead:
            self.line("death", **death)
        self.mark()
        told = {
            "seed": self.seed, "end": game.end, "why": game.why, "turn": game.turns, "presses": self.keys, "had": game.kit,
            "trips": game.trips, "seconds": round(game.secs, 1), "cpu": round(cpu, 1), "digest": self.digest.hexdigest()[:16],
        }  # fmt: skip
        self.line("end", **told, **_party(self.party))
        self.file.close()
        return told


def play(seed: int, out: Path, discovery: bool, turns: int) -> dict:
    record = Record(seed, out / f"seed{seed:03}.jsonl")
    args = watch_ap2.arguments(["--win", "--headless", "--turns", str(turns)] + ["--discovery"] * discovery)
    new = Player.new.__func__

    def noted(cls: type[Player], *a: Any, **k: Any) -> Player:
        record.player = new(cls, *a, **k)
        return record.player

    Player.new, began = classmethod(noted), time.process_time()
    try:
        game = watch_ap2.opening(seed, args, watch_ap2.load_assets(), record.look)
    finally:
        Player.new = classmethod(new)
    return record.end(game, time.process_time() - began)


def lines(path: Path) -> list[dict]:
    """A game's lines, without a last one that was cut off."""
    told = []
    for row in path.read_text(encoding="utf-8").splitlines():
        try:
            told.append(json.loads(row))
        except json.JSONDecodeError:
            break
    return told


def ended(path: Path) -> dict | None:
    told = lines(path) if path.exists() else []
    return told[-1] if told and told[-1]["kind"] == "end" else None


def wipe(path: Path) -> dict:
    """What there is to know of a wipe: the last death's cause, place, turn
    and errand; how long the party had been short of a member; and how it
    stood 200 turns before the end."""
    told = lines(path)
    end, deaths = told[-1], [x for x in told if x["kind"] == "death"]
    states = [x for x in told if x["kind"] in ("state", "errand")]
    last = deaths[-1] if deaths else {}
    whole = max((x["turn"] for x in states if not set(x["status"]) & set("DA")), default=0)
    before = next((x for x in reversed(states) if x["turn"] <= end["turn"] - 200), states[0])
    at = last.get("at") or states[-1]["at"]
    return {
        "seed": end["seed"], "turn": end["turn"], "cause": last.get("cause", "?"), "way": last.get("way"),
        "emergency": last.get("emergency"), "place": MAP_ID_TO_LABEL.get(at[0], str(at[0])), "at": at[1:3],
        "level": max(end["level"]), "gold": sum(end["gold"]), "food": max(end["food"]), "short_for": end["turn"] - whole,
        "before": {k: before[k] for k in ("turn", "way", "hp", "max", "food", "status")} | {"gold": sum(before["gold"])},
    }  # fmt: skip


def wipes(batches: list[Path]) -> str:
    text, groups = [], defaultdict(list)
    for batch in batches:
        paths = sorted(batch.glob("seed*.jsonl"))
        ends = {p: e for p in paths if (e := ended(p))}
        won = sorted(e["turn"] for e in ends.values() if e["end"] == "reached")
        stuck = [e["seed"] for e in ends.values() if e["end"] == "neither"]
        lost = [wipe(p) for p, e in ends.items() if e["end"] == "dead"]
        turns, cpu = sum(e["turn"] for e in ends.values()), sum(e["cpu"] for e in ends.values())
        text.append(
            f"{batch.name}: {len(ends)} games ended of {len(paths)}; {len(won)} won"
            + (f" (turns {won[0]:,} to {won[-1]:,}, median {statistics.median(won):,.0f})" if won else "")
            + f", {len(lost)} wiped, {len(stuck)} stuck {stuck or ''}; {1000 * cpu / max(1, turns):.2f} s of processor per 1,000 turns"
        )
        for w in lost:
            groups[w["cause"], w["emergency"] or w["way"]].append((batch.name, w))
    text.append("")
    for (cause, errand), group in sorted(groups.items(), key=lambda g: (-len({b for b, _ in g[1]}), -len(g[1]), str(g[0]))):
        count = ", ".join(f"{sum(b == n for b, _ in group)} in {n}" for n in sorted({b for b, _ in group}))
        text.append(f"{cause}, {errand}: {count}")
        for name, w in group:
            b = w["before"]
            text.append(
                f"  {name} seed {w['seed']}, turn {w['turn']:,}, {w['place']} {tuple(w['at'])}, on {w['way']}, level {w['level']}, "
                f"{w['gold']} gold, {w['food']} food, someone dead for the last {w['short_for']:,} turns; "
                f"200 turns before: hp {b['hp']} of {b['max']}, food {b['food']}, {b['gold']} gold, {b['status']}, on {b['way']}"
            )
    return "\n".join(text)


def parted(one: Path, other: Path) -> int | None:
    """The turn by which two games of a seed had parted; None: the same game."""
    marks = [[x for x in lines(p) if x["kind"] == "mark"] for p in (one, other)]
    for a, b in zip(*marks):
        if a != b:
            return max(a["turn"], b["turn"])
    return None if len(marks[0]) == len(marks[1]) else min(m[-1]["turn"] if m else 0 for m in marks)


def same(one: Path, other: Path) -> tuple[str, bool]:
    text, good = [], True
    names = sorted({p.name for p in one.glob("seed*.jsonl")} & {p.name for p in other.glob("seed*.jsonl")})
    for name in names:
        ends = ended(one / name), ended(other / name)
        turn = parted(one / name, other / name) if all(ends) else None
        good &= all(ends) and turn is None
        text.append(f"{name[:-6]}: " + (
            "not ended in both" if not all(ends) else f"parted by turn {turn:,}" if turn is not None
            else f"the same game, {ends[0]['turn']:,} turns, {ends[0]['cpu']} s then {ends[1]['cpu']} s of processor"
        ))  # fmt: skip
    return "\n".join(text or ["no seed in both"]), good and bool(names)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("play")
    p.add_argument("--seeds", type=watch_ap2.watch_hands._seeds, required=True, help="7, or 0-99")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--discovery", action="store_true")
    p.add_argument("--turns", type=int, default=MOST_TURNS)
    sub.add_parser("wipes").add_argument("batches", type=Path, nargs="+")
    p = sub.add_parser("same")
    p.add_argument("one", type=Path)
    p.add_argument("other", type=Path)
    args = ap.parse_args()
    if args.do == "wipes":
        print(wipes(args.batches))
    elif args.do == "same":
        text, good = same(args.one, args.other)
        print(text)
        return 0 if good else 1
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        left = [s for s in args.seeds if not ended(args.out / f"seed{s:03}.jsonl")]
        one = functools.partial(play, out=args.out, discovery=args.discovery, turns=args.turns)
        with multiprocessing.Pool(args.workers, maxtasksperchild=1) as pool:
            for told in pool.imap_unordered(one, left):
                print(f"seed {told['seed']}: {told['end']}, turn {told['turn']:,}, {told['seconds']} s", flush=True)
        print(wipes([args.out]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
