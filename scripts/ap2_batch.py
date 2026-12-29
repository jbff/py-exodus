#!/usr/bin/env python3
"""Whole games of Autoplay 2.0, many at once, each written down.

    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-walk
    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-disco --discovery
    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap1-walk --ap1
    uv run python scripts/ap2_batch.py play --seeds 0-99 --workers 8 --out traces/ap2-rand --party randomish
    uv run python scripts/ap2_batch.py wipes traces/ap2-walk traces/ap2-disco
    uv run python scripts/ap2_batch.py same traces/before traces/after

``play`` plays each seed to the win or the wipe (or ``--turns``: a game going
round in circles) and writes a file a game, seedNNN.jsonl, a line each:

- ``party``: who they are, as they set out: name, race, class and stats;
- ``state``: the party every 100 turns: its gold, food, health, magic, levels,
  torches, keys, gems and powders, where it is and the errand it is on;
- ``errand``: each as it sets out, and why; ``fight``: each, with the party
  before and after; ``death``: who, of what, where, on which errand;
- ``blows``: with ``--blows``, each fight blow by blow (ap2_blows.py);
- ``place``, ``blow``, ``drink``: the party goes to another map, is hurt
  outside a fight, drinks at a fountain (ap2_records.Marches);
- ``outing``, ``visit``: what each errand and each visit to a dungeon did to
  the party, against what the planner reckoned (ap2_records.Outings and
  Visits), written at the end; what is 0 or none is left out, but
  for the keys and turns it took to arrive;
- ``mark``: every 500 keys, a digest of all the game has come to since its
  beginning: the party after every key, and the dice;
- ``end``: how it ended, the turn, what was had when, the seconds it took,
  and the whole game's digest.

``scripts/ap2_measures.py`` reads the settings of Autoplay 2.0 against them.
Nothing here is read by the game or its player: a seed plays the same game,
key for key, whatever is written down.

``--party randomish`` gives each seed a random party of its own, the one the
old autoplay's batches give it (``--random-party``). ``--party TFCW`` gives all seeds
that line-up of ideal characters (line_ups.py). Keep each kind in a folder of its own.

``--ap1`` plays the old autoplay instead, by its own batch runner
(py_exodus/autoplay/batch.py, untouched), and writes the same lines, but for
those about errands. The two are compared in the game's own turns
(``turn``), which both read off the party; ``presses`` are the keys the game
was sent, in both; ``cpu`` is the whole game's processor time, in both, with
the writing of its files (the old one's trace too).

A seed whose file has its end is not played again, so a batch that was cut
off goes on. ``wipes`` counts the ends and groups the wipes by cause and
errand, over the batches named. ``same`` says of each seed in both whether it
was the same game, key for key, and if not, by which turn it had parted: that
a change made for speed changed nothing else.
"""
from __future__ import annotations

import argparse
import contextlib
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

import pygame  # noqa: E402
import watch_ap2  # noqa: E402  (first: it points the saves at a temp folder)
from ap2_blows import Blows  # noqa: E402
from ap2_records import CARRIED, MAP_SCREENS, Marches  # noqa: E402

from py_exodus.assets import MAP_ID_TO_LABEL  # noqa: E402
from py_exodus.autoplay import batch as ap1  # noqa: E402
from py_exodus.hands.eyes import _where  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.screens.combat_screen import CombatScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402

EVERY_TURNS, EVERY_KEYS = 100, 500
ARRIVED = ("door", "there", "door_turns", "there_turns")  # 0 there is on the spot at once; none is never
#: Discovery wins have taken up to 221,000 turns (2026-12-23).
MOST_TURNS = 300_000
ENDS = {"WON": "reached", "WIPED": "dead"}  # the old autoplay's words for them; any other is "neither"


def _party(party: Any) -> dict:
    """The party as it stands, a list by member."""
    members = party.members
    told = {
        "hp": [0 if m.is_disabled() else m.hp for m in members], "max": [m.max_hp for m in members],
        "mp": [m.mp for m in members], "food": [int(m.food) for m in members], "gold": [m.gold for m in members],
        "level": [m.level for m in members], "due": [m.levels_due() for m in members], "status": "".join(m.status.name[0] for m in members),
    }  # fmt: skip
    return told | {c: sum(getattr(m, c) for m in members) for c in CARRIED}


def _who(member: Any) -> dict:
    """What a member was made as."""
    return {"name": member.name, "race": member.race.name, "class": member.profession.name,
            **{s: getattr(member, s) for s in ("strength", "dexterity", "intelligence", "wisdom")}}  # fmt: skip


def _exp(party: Any) -> list[int]:
    return [m.exp for m in party.members]


class Record:
    """One game's lines, written as it is played. ``player``: Autoplay 2.0's;
    None while the old autoplay plays."""

    def __init__(self, seed: int, path: Path, blows: Blows | None = None) -> None:
        self.seed, self.file = seed, path.open("w", encoding="utf-8", buffering=1)
        self.player: Player | None = None
        self.party: Any = None
        self.digest, self.keys, self.next = hashlib.sha256(), 0, 0
        self.out: Any = None  # the errand that was on at the last look
        self.fight: dict | None = None
        self.marches: Marches | None = None
        self.blows = blows

    def line(self, kind: str, **what: Any) -> None:
        self.file.write(json.dumps({"kind": kind, **what}, default=str) + "\n")

    def _errand(self) -> dict:
        errand = self.out.errand if self.out else None
        return {"way": errand and errand.way, "emergency": errand and errand.emergency}

    def look(self, sm: Any, pressed: bool) -> None:
        """After every frame of the game."""
        if self.party is None:
            self.party = next(s.party for s in sm.screen_stack if getattr(s, "party", None))
            self.line("party", members=[_who(m) for m in self.party.members])
        party = self.party
        at = (party.map_id, party.x, party.y)
        if self.player and self.player._now is not None and self.player._now is not self.out:
            self.out = self.player._now
            self.line("errand", turn=party.moves, at=at, **self._errand(), why=self.out.why, **_party(party))
        fight = next((s for s in reversed(sm.screen_stack) if isinstance(s, CombatScreen)), None)
        if fight is not None and self.fight is None:
            foes = sorted(m.name.lower() for m in fight.arena.monsters)
            z = _where(next((s for s in reversed(sm.screen_stack) if isinstance(s, MAP_SCREENS)), None))[3]
            self.fight = {"turn": party.moves, "at": at, "z": z, **self._errand(), "foes": foes,
                          "before": _party(party), "exp": _exp(party)}
        elif fight is None and self.fight is not None:
            self._fought()
        self.marches = self.marches or Marches(party, self.player)
        for kind, row in self.marches.look(sm):
            self.line(kind, **row)
        if party.moves >= self.next:
            self.line("state", turn=party.moves, at=at, **self._errand(), **_party(party))
            self.next = party.moves + EVERY_TURNS
        if pressed:
            self.keys += 1
            self.digest.update(repr((party.moves, at, list(_party(party).values()))).encode())
            if self.keys % EVERY_KEYS == 0:
                self.mark()

    def _fought(self) -> None:
        exp = [b - a for a, b in zip(self.fight.pop("exp"), _exp(self.party))]
        self.line("fight", **self.fight, after=_party(self.party), exp=exp, until=self.party.moves)
        if self.blows:
            self.line("blows", turn=self.fight["turn"], **self.blows.taken())
        self.fight = None

    def mark(self) -> None:
        self.digest.update(repr(random.getstate()).encode())
        self.line("mark", presses=self.keys, turn=self.party.moves, digest=self.digest.hexdigest()[:16])

    def end(self, game: Any, cpu: float) -> dict:
        if self.fight is not None:  # a wipe ends the fight and the game at once
            self._fought()
        for kind, rows in (("death", game.dead), ("outing", game.outings), ("visit", game.visits)):
            for row in rows:
                self.line(kind, **({k: v for k, v in row.items() if v or v == "" or (k in ARRIVED and v == 0)} if kind != "death" else row))
        self.mark()
        told = {
            "seed": self.seed, "end": game.end, "why": game.why, "turn": game.turns, "presses": self.keys, "had": game.kit,
            "trips": game.trips, "seconds": round(game.secs, 1), "cpu": round(cpu, 1), "digest": self.digest.hexdigest()[:16],
        }  # fmt: skip
        self.line("end", **told, **_party(self.party))
        self.file.close()
        return told


def game_file(folder: Path, seed: int) -> Path:
    return folder / f"seed{seed:03}.jsonl"


def play(seed: int, out: Path, discovery: bool, turns: int, party: str = watch_ap2.STANDARD, blows: bool = False) -> dict:
    record = Record(seed, game_file(out, seed), Blows() if blows else None)
    args = watch_ap2.arguments(["--win", "--headless", "--turns", str(turns), "--party", party] + ["--discovery"] * discovery)
    new = Player.new.__func__

    def noted(cls: type[Player], *a: Any, **k: Any) -> Player:
        record.player = new(cls, *a, **k)
        return record.player

    Player.new, began = classmethod(noted), time.process_time()
    try:
        with record.blows.noted() if record.blows else contextlib.nullcontext():
            game = watch_ap2.opening(seed, args, watch_ap2.load_assets(), record.look)
    finally:
        Player.new = classmethod(new)
    return record.end(game, time.process_time() - began)


def play_ap1(seed: int, out: Path, discovery: bool, turns: int, party: str = watch_ap2.STANDARD) -> dict:
    """The old autoplay's game, as its own batches play it, ended after
    ``turns`` turns if it hasn't by then. Its keys are counted where the game
    takes them, as Autoplay 2.0's hands send them."""
    record = Record(seed, game_file(out, seed))
    sent, take, began, clock = 0, StateMachine.handle_event, time.process_time(), time.monotonic()

    def counted(sm: StateMachine, event: Any) -> None:
        nonlocal sent
        sent += event.type == pygame.KEYDOWN
        take(sm, event)

    def look(sm: StateMachine, steps: int) -> bool:
        record.look(sm, sent > record.keys)
        record.keys = sent
        return record.party.moves >= turns

    StateMachine.handle_event = counted
    try:
        told = ap1.run_seed(seed, out, max_steps=sys.maxsize, discovery=discovery, stop_at=look,
                            random_party=party == watch_ap2.RANDOMISH)
    finally:
        StateMachine.handle_event = take
    how = told["outcome"].split("@")[0]
    game = watch_ap2.Game(seed, end=ENDS.get(how, "neither"), why="" if how in ENDS else how, turns=record.party.moves)
    game.secs = time.monotonic() - clock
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
    """A game's last line, if it is its end, whole; the rest is not read."""
    last = path.read_text(encoding="utf-8").rstrip().rpartition("\n")[2] if path.exists() else ""
    try:
        told = json.loads(last)
    except json.JSONDecodeError:
        return None
    return told if told["kind"] == "end" else None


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
    party = next((" ".join(m["class"].capitalize() for m in x["members"]) for x in told if x["kind"] == "party"), "?")
    return {
        "seed": end["seed"], "party": party, "turn": end["turn"], "cause": last.get("cause", "?"), "way": last.get("way"),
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
                f"  {name} seed {w['seed']} ({w['party']}), turn {w['turn']:,}, {w['place']} {tuple(w['at'])}, on {w['way']}, level {w['level']}, "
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
    p.add_argument("--party", type=watch_ap2.party_kind, default=watch_ap2.STANDARD,
                   help="randomish: a random one for each seed; or a line-up, such as TFCW")
    p.add_argument("--ap1", action="store_true", help="the old autoplay plays")
    p.add_argument("--blows", action="store_true", help="write each fight blow by blow too")
    p.add_argument("--turns", type=int, default=MOST_TURNS)
    sub.add_parser("wipes").add_argument("batches", type=Path, nargs="+")
    p = sub.add_parser("same")
    p.add_argument("one", type=Path)
    p.add_argument("other", type=Path)
    args = ap.parse_args()
    if getattr(args, "ap1", False) and watch_ap2.line_ups.is_line_up(args.party):
        ap.error("the old autoplay plays no line-ups")
    if getattr(args, "ap1", False) and args.blows:
        ap.error("the old autoplay's fights are not written blow by blow")
    if args.do == "wipes":
        print(wipes(args.batches))
    elif args.do == "same":
        text, good = same(args.one, args.other)
        print(text)
        return 0 if good else 1
    else:
        args.out.mkdir(parents=True, exist_ok=True)
        left = [s for s in args.seeds if not ended(game_file(args.out, s))]
        kind = play_ap1 if args.ap1 else functools.partial(play, blows=args.blows)
        one = functools.partial(kind, out=args.out, discovery=args.discovery, turns=args.turns,
                                party=args.party)
        with multiprocessing.Pool(args.workers, maxtasksperchild=1) as pool:
            for told in pool.imap_unordered(one, left):
                print(f"seed {told['seed']}: {told['end']}, turn {told['turn']:,}, {told['seconds']} s", flush=True)
        print(wipes([args.out]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
