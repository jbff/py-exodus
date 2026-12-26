#!/usr/bin/env python3
"""How far the games of an Autoplay 2.0 batch got, and where they dragged.

    uv run python scripts/ap2_atlas.py traces/ap2-walk
    uv run python scripts/ap2_atlas.py traces/ap2-walk --list --slow 20

Reads the files of ``ap2_batch.py play`` and prints:

- each milestone (the Marks, Exotics and Cards, the levels, a ship, Ambrosia,
  the Castle of Death, the win): how many games came to it, and at what turn
  the quickest tenth, the middle one and the slowest tenth did;
- each game that was not won: the last milestone it came to, and how long it
  went on after it;
- the slowest stretches of the batch, from one milestone to the next, and the
  errands the party was on meanwhile (of its states, one every 100 turns);
- ``--list``: a line for each game.

What killed the lost ones is told by ``ap2_batch.py wipes``, and what each
kind of errand took by ``ap2_measures.py``. The games ``ap2_batch.py --ap1``
writes can be read too, but they say nothing of the Marks, Exotics, Cards or
errands.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ap2_batch import ended, lines  # noqa: E402  (first: it points the saves at a temp folder)

from py_exodus.assets import MAP_ID_TO_LABEL  # noqa: E402
from py_exodus.quest.view import AMBROSIA, CASTLE  # noqa: E402


def milestones(rows: list[dict]) -> dict[str, int]:
    """What a game came to and the turn it did, in the order it came."""
    end = rows[-1]
    came = dict(end["had"])

    def first(name: str, kind: str, true: Callable[[dict], bool]) -> None:
        turn = next((r["turn"] for r in rows if r["kind"] == kind and true(r)), None)
        if turn is not None:
            came[name] = turn

    first("all at level 5", "state", lambda r: min(r["level"]) >= 5)
    for place in (AMBROSIA, CASTLE):
        first(MAP_ID_TO_LABEL[place], "place", lambda r, place=place: r["at"][0] == place)
    if end.get("ship") is not None:
        came["ship"] = end["ship"]
    return dict(sorted(came.items(), key=lambda m: m[1]))


def stretches(rows: list[dict]) -> list[dict]:
    """A game cut at its milestones: from which to which, the turns, and the
    errands of the states between, the commonest first."""
    end, cuts = rows[-1], [("the start", 0), *milestones(rows).items()]
    if end["end"] != "reached":
        cuts.append((end["end"], end["turn"]))
    states = [(r["turn"], r["way"]) for r in rows if r["kind"] == "state"]
    out = []
    for (a, begun), (b, until) in zip(cuts, cuts[1:]):
        ways = Counter(way for turn, way in states if begun <= turn < until and way)
        out.append({"seed": end["seed"], "from": a, "to": b, "at": begun, "turns": until - begun, "ways": ways})
    return out


def _ways(ways: Counter, most: int = 3) -> str:
    return "; " * bool(ways) + ", ".join(f"{way} {100 * n / ways.total():.0f}%" for way, n in ways.most_common(most))


def atlas(games: list[list[dict]], slow: int = 10, one_by_one: bool = False) -> str:
    ends = [rows[-1] for rows in games]
    n, won = len(games), [e["turn"] for e in ends if e["end"] == "reached"]
    text = [f"{n} games, {len(won)} won" + (f", median turn {statistics.median(won):,.0f}" if won else ""), ""]

    came = [milestones(rows) for rows in games]
    turns = {name: sorted(c[name] for c in came if name in c) for name in {name for c in came for name in c}}
    text += [f"{'milestone':<17}{'games':>6}{'quick':>10}{'median':>10}{'slow':>10}"]
    for name, at in sorted(turns.items(), key=lambda t: statistics.median(t[1])):
        quick, late = at[len(at) // 10], at[-1 - len(at) // 10]
        text.append(f"{name:<17}{len(at):>6}{quick:>10,}{statistics.median(at):>10,.0f}{late:>10,}")

    cut = [stretches(rows) for rows in games]
    if lost := [(e, c[-1]) for e, c in zip(ends, cut) if e["end"] != "reached"]:
        text += ["", "not won: the last milestone, and the turns after it"]
        for e, last in sorted(lost, key=lambda x: x[0]["turn"]):
            text.append(f"  seed {e['seed']}: {e['end']} at {e['turn']:,}, {last['turns']:,} after {last['from']}{_ways(last['ways'])}")

    text += ["", "the slowest stretches"]
    for s in sorted((s for c in cut for s in c), key=lambda s: -s["turns"])[:slow]:
        text.append(f"  seed {s['seed']}: {s['turns']:,} turns from {s['from']} ({s['at']:,}) to {s['to']}{_ways(s['ways'])}")

    if one_by_one:
        text += ["", f"{'seed':>5}  {'end':<8}{'turn':>9}  {'levels':<17}{'gold':>7}  slowest stretch"]
        for e, c in zip(ends, cut):
            s = max(c, key=lambda s: s["turns"])
            text.append(f"{e['seed']:>5}  {e['end']:<8}{e['turn']:>9,}  {str(e['level']):<17}{sum(e['gold']):>7,}  "
                        f"{s['turns']:,} from {s['from']} to {s['to']}")
    return "\n".join(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch", type=Path)
    ap.add_argument("--slow", type=int, default=10, help="how many of the slowest stretches to list")
    ap.add_argument("--list", action="store_true", help="a line for each game")
    args = ap.parse_args()
    games = [lines(path) for path in sorted(args.batch.glob("seed*.jsonl")) if ended(path)]
    if not games:
        print("no games that have ended")
        return 1
    print(atlas(games, args.slow, args.list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
