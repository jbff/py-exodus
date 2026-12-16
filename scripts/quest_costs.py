#!/usr/bin/env python3
"""Measure Autoplay 2.0's cost table from recorded walkthrough games.

    uv run python scripts/quest_costs.py TRACE_DIR > assets/data/quest_costs.json

TRACE_DIR holds ``trace_<n>.jsonl.gz``. What the games do not say (the shop
prices, where each map opens on Sosaria, which places need a ship or a
moongate) is read from the game's own data. The same recordings give the
same file, byte for byte.

An outing is what one trip costs, the walking there left out (``travel`` has
that):

* raid, mark: from entering a dungeon to leaving it; a Mark trip is one whose
  goal at entry names a mark;
* hunt: one unbroken stretch on Sosaria under the grinding goal in which the
  party fought, cut at 300 steps (a stretch with no fight is a walk);
* town: from entering a town to leaving it; dawn and ambrosia likewise (the
  castle is not measured: the walkthrough only steps in and out of it to heal
  before the one visit that ends the game, so its entries say nothing of that
  visit and ``castle`` is a plain estimate);
* fight: from the start of a combat to its end.

The level is the second-lowest living member's, at the start.
"""
from __future__ import annotations

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # the banner would land in the JSON

import gzip
import json
import re
import statistics
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

BANDS = ((1, 4), (5, 9), (10, 17), (18, 25))
LABELS = tuple(f"{lo}-{hi}" for lo, hi in BANDS)
MIN_SAMPLES = 10
HUNT_CAP = 300
EXP_PER_LEVEL = 100
GRIND = "GRIND_AND_LEVEL"
DUNGEONS = range(14, 21)
CASTLE, DAWN, AMBROSIA = 2, 11, 13
START = (44, 20)  # where a new party stands on Sosaria
TRAVEL = {"sea": 100, "level": 20}

#: Plain estimates, in steps, for what the recordings do not say. Searching,
#: capturing and the rest are not outings the walkthrough makes; a spell, a
#: rest or a step is a few keys. ``sell`` is priced dear on purpose (twice a
#: hunt, see ``table``): the View cannot see whether there is spare gear.
ESTIMATES = {
    "capture": 80, "cast": 6, "dig": 150, "explore": 200, "fountain": 12,
    "leave": 4, "rest": 40, "search_dungeon": 300, "set_out": 400,
    "step": 1, "talk": 40, "wait": 1, "castle": 400, "dawn": 150,
    "ambrosia": 800, "town": 60, "hunt": 150, "raid": 400, "mark": 600,
    "fight": 12,
}
KEYS = tuple(sorted({*ESTIMATES, "sell"}))
OUTCOME_FIELDS = ("gold", "food", "hp", "exp", "poisoned", "died")


@dataclass
class Outing:
    key: str
    level: int
    steps: int
    gold: int
    food: int
    hp: int
    exp: int
    poisoned: int
    died: int


def _level(r: dict) -> int:
    living = sorted(lv for lv, st in zip(r["lv"], r["st"]) if st in "GP")
    return living[min(1, len(living) - 1)] if living else min(r["lv"])


def _newly(start: dict, r: dict, bad: str) -> bool:
    return any(a not in bad and b in bad for a, b in zip(start["st"], r["st"]))


@dataclass
class _Open:
    key: str
    ident: tuple
    start: dict
    poisoned: bool = False
    died: bool = False
    fights: int = 0

    def watch(self, r: dict) -> None:
        self.poisoned = self.poisoned or _newly(self.start, r, "P")
        self.died = self.died or _newly(self.start, r, "DA")

    def close(self, end: dict) -> Outing:
        self.watch(end)
        s = self.start
        return Outing(
            self.key, _level(s), end["step"] - s["step"], end["gold"] - s["gold"],
            sum(end["food"]) - sum(s["food"]), sum(end["hp"]) - sum(s["hp"]),
            (sum(end["lv"]) - sum(s["lv"])) * EXP_PER_LEVEL // len(s["lv"]),
            int(self.poisoned), int(self.died),
        )


def _where(r: dict) -> tuple[str, tuple] | None:
    """(key, identity of the place) the record is an outing in, if any."""
    m = r["map"]
    if m == 0:
        return ("hunt", ("sosaria",)) if r["goal"] == GRIND else None
    if m in DUNGEONS:
        return ("mark" if "MARK" in r["goal"] else "raid"), ("map", m)
    if m == DAWN:
        return "dawn", ("map", m)
    if m == AMBROSIA:
        return "ambrosia", ("map", m)
    if 1 <= m <= 12 and m != CASTLE:
        return "town", ("map", m)
    return None


def outings(lines: Iterable[str]) -> Iterator[Outing]:
    """The outings of one game, from its trace lines."""
    cur: _Open | None = None
    capped: tuple | None = None  # the hunt stretch whose 300 steps are spent
    last: dict | None = None
    fight: tuple[int, dict] | None = None
    for line in lines:
        if line[:8] == '{"t":"s"':
            r = json.loads(line)
            place = _where(r)
            ident = place[1] if place else None
            if cur and (ident != cur.ident or (cur.key == "hunt" and r["step"] - cur.start["step"] >= HUNT_CAP)):
                if ident == cur.ident:
                    capped = ident
                old, cur = cur, None
                if old.key != "hunt" or old.fights:
                    yield old.close(r)
            if ident != capped:
                capped = None
            if cur is None and place and ident != capped:
                cur = _Open(place[0], ident, r)
            elif cur:
                cur.watch(r)
            last = r
        elif line[:15] == '{"t":"combat_st' and last is not None:
            fight = (json.loads(line)["step"], last)
            if cur:
                cur.fights += 1
        elif line[:15] == '{"t":"combat_en' and fight is not None:
            r = json.loads(line)
            step, before = fight
            fight = None
            fought = _Open("fight", ("fight",), before)
            fought.watch(r)
            out = fought.close({**r, "step": r["step"]})
            out.steps = r["step"] - step
            yield out


def _median(values: list[int]) -> int:
    return round(statistics.median(values))


def _row(os: list[Outing]) -> dict:
    n = len(os)
    return {
        "steps": _median([o.steps for o in os]),
        "outcome": {
            "gold": _median([o.gold for o in os]),
            "food": _median([o.food for o in os]),
            "hp": _median([o.hp for o in os]),
            "exp": round(sum(o.exp for o in os) / n),
            "poisoned": round(100 * sum(o.poisoned for o in os) / n),
            "died": round(100 * sum(o.died for o in os) / n),
        },
        "n": n,
    }


def band_of(level: int) -> int:
    return next((i for i, (lo, hi) in enumerate(BANDS) if level <= hi), len(BANDS) - 1)


def table(all_outings: Iterable[Outing]) -> dict:
    """``do``, ``outcome`` and ``gold_per_1000_steps`` from the outings."""
    by: dict[tuple[str, int], list[Outing]] = {}
    for o in all_outings:
        by.setdefault((o.key, band_of(o.level)), []).append(o)
    measured = {k: _row(v) for k, v in by.items()}
    do: dict[str, dict] = {}
    outcome: dict[str, dict] = {}
    rows: dict[tuple[str, int], dict] = {}
    for key in KEYS:
        good = [b for b in range(len(BANDS)) if measured.get((key, b), {"n": 0})["n"] >= MIN_SAMPLES]
        for b in range(len(BANDS)):
            row = measured.get((key, b))
            n = row["n"] if row else 0
            if n >= MIN_SAMPLES:
                src = row
            elif good:  # the nearest band with enough samples, the lower on a tie
                src = measured[(key, min(good, key=lambda g: (abs(g - b), g)))]
            elif key == "sell":
                hunt = rows[("hunt", b)]
                src = {"steps": 2 * hunt["steps"], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
            else:
                src = {"steps": ESTIMATES[key], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
            rows[(key, b)] = src
            entry = {"steps": src["steps"], "n": n}
            if n < MIN_SAMPLES:
                entry["guess"] = True
            do.setdefault(key, {})[LABELS[b]] = entry
            outcome.setdefault(key, {})[LABELS[b]] = src["outcome"]
    return {"do": do, "outcome": outcome, "gold_per_1000_steps": _gold_rates(do, outcome)}


def _gold_rates(do: dict, outcome: dict) -> dict:
    """The best gold a step earns in each band, from measured raids and hunts
    only; a band with none takes the nearest band's."""
    rates: dict[int, int] = {}
    for b, label in enumerate(LABELS):
        found = [
            1000 * outcome[k][label]["gold"] // do[k][label]["steps"]
            for k in ("hunt", "raid")
            if not do[k][label].get("guess") and outcome[k][label]["gold"] > 0
        ]
        if found:
            rates[b] = max(found)
    if not rates:
        raise SystemExit("no hunt or raid in the recordings earned any gold")
    return {label: rates[min(rates, key=lambda g: (abs(g - b), g))] for b, label in enumerate(LABELS)}


def prices() -> dict[str, int]:
    """Gold for one of each, from the shopkeepers' own lists."""
    from py_exodus.assets import AssetManager

    assets = AssetManager()
    assets.load_definitions()

    def one(kind: str, pick) -> int:
        found = {
            pick(i)
            for v in assets.vendor_classes[kind].vendors
            for i in v.items
            if pick(i) is not None
        }
        if len(found) != 1:
            raise SystemExit(f"the {kind} lists disagree: {sorted(found)}")
        return found.pop()

    def guild(what: str) -> int:
        def pick(i):
            if i.guild_item_type != what:
                return None
            if i.price % (i.quantity or 1):
                raise SystemExit(f"{what}: {i.price} gold for {i.quantity} does not divide")
            return i.price // (i.quantity or 1)

        return one("GUILDITEM", pick)

    def healer(what: str) -> int:
        return one("HEALER", lambda i: i.price if i.heal_type == what else None)

    return {
        "food": one("FOOD", lambda i: i.price // (i.quantity or 1)),
        "torch": guild("torch"), "gem": guild("gem"), "key": guild("key"), "powder": guild("powder"),
        "cure": healer("CURE"), "heal": healer("FULLHEAL"),
        "raise": healer("RESURRECT"), "ashes": healer("RECALL"),
    }


def gates() -> dict[str, dict]:
    """Where each map opens on Sosaria, and whether the way there is by sea
    (no walk on foot from where a new party starts: a ship or a moongate)."""
    from py_exodus.assets import AssetManager
    from py_exodus.constants import Transport
    from py_exodus.quest import fill
    from py_exodus.screens.overworld import can_move_to
    from py_exodus.world.loader import load_map

    assets = AssetManager()
    assets.load_definitions()
    sosaria = load_map(0, assets)
    sosaria.npcs = []
    w, h = sosaria.width, sosaria.height
    dry = {START}
    queue = deque([START])
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
            n = ((x + dx) % w, (y + dy) % h)
            if n not in dry and can_move_to(sosaria, *n, transport=Transport.FOOT):
                dry.add(n)
                queue.append(n)

    def by_sea(x: int, y: int) -> bool:
        around = ((0, 0), (0, -1), (0, 1), (1, 0), (-1, 0))
        return not any(((x + dx) % w, (y + dy) % h) in dry for dx, dy in around)

    out = {
        p.dest_map_id: (p.x, p.y, by_sea(p.x, p.y))
        for p in sosaria.portals
        if p.dest_map_id in range(1, 13) or p.dest_map_id in DUNGEONS
    }
    whirl = fill.everything().spots("whirlpool")[0]
    out[AMBROSIA] = (whirl.x, whirl.y, True)
    return {str(m): {"x": x, "y": y, "sea": sea} for m, (x, y, sea) in sorted(out.items())}


def read(trace_dir: Path) -> Iterator[Outing]:
    files = sorted(trace_dir.glob("trace_*.jsonl.gz"), key=lambda p: int(re.search(r"\d+", p.stem).group()))
    if not files:
        raise SystemExit(f"no trace_*.jsonl.gz in {trace_dir}")
    for path in files:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            yield from outings(f)


NOTE = (
    "Autoplay 2.0's cost table (py_exodus/quest/costs.py), written by "
    "scripts/quest_costs.py from the 2026-12-15 walkthrough set (100 games). "
    "Costs are steps. do: the median steps of one outing by level band (the "
    "second-lowest living member's), n the outings measured; a band with fewer "
    "than 10 takes the nearest band's figure, or a plain estimate where the "
    "recordings say nothing, and is marked guess. outcome: the median change in "
    "gold, food (all four members) and hp per outing; exp a member's mean gain "
    "at 100 a level; poisoned and died the outings in 100 in which someone was "
    "newly poisoned or died. gold_per_1000_steps: the best a raid or hunt "
    "earned in the band. prices: gold for one, from the shopkeepers' lists. "
    "gates: where a map opens on Sosaria; sea: no walk there from the start, "
    "so a ship or a moongate. travel: the steps added for a place by sea and "
    "for each dungeon level."
)


def _dump(obj, depth: int = 0) -> str:
    """JSON, one line to a row: the rows are the bottom two levels."""
    if not isinstance(obj, dict) or all(not isinstance(v, dict) for v in obj.values()) and depth >= 1:
        return json.dumps(obj, sort_keys=True)
    pad = " " * (depth + 1)
    body = ",\n".join(f"{pad}{json.dumps(k)}: {_dump(v, depth + 1)}" for k, v in obj.items())
    return "{\n" + body + "\n" + " " * depth + "}"


def build(trace_dir: Path) -> dict:
    return {
        "note": NOTE,
        "bands": list(LABELS),
        **table(read(trace_dir)),
        "prices": prices(),
        "gates": gates(),
        "travel": TRAVEL,
    }


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    sys.stdout.write(_dump(build(Path(argv[1]))) + "\n")


if __name__ == "__main__":
    main(sys.argv)
