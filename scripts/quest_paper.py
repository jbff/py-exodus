#!/usr/bin/env python3
"""Play Autoplay 2.0 on paper (py_exodus/quest/sim.py): no key is pressed.

    uv run python scripts/quest_paper.py --seed 0 [--discovery]
    uv run python scripts/quest_paper.py --seeds 0-199 [--discovery]

``--seed`` prints one game, an errand a line: the steps gone by, the level
(the second-lowest living member's) and the gold as it set out, why, and how
it ended if not well. ``--seeds`` prints the totals of many.
"""
from __future__ import annotations

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import argparse
import statistics
from collections import Counter

from py_exodus.autoplay.batch import build_party
from py_exodus.quest import sim


def told(line: sim.Line) -> str:
    """One errand, as a line to read."""
    place = f" [{line.place}]" if line.place else ""
    dead = f" ({line.alive} alive)" if line.alive < 4 else ""
    end = "" if line.result == "done" else f" -- {line.result.upper()}"
    note = f" -- {line.note}" if line.note else ""
    return f"{line.steps:>7,}  L{line.level:<2} {line.gold:>6,} g  {line.why}{place}{dead}{end}{note}"


def ending(log: sim.Log) -> str:
    how = "WON" if log.won else "WIPED" if log.wiped else "NEITHER WON NOR WIPED"
    return f"{how} after {log.steps:,} steps and {len(log.lines)} errands"


def totals(logs: list[sim.Log]) -> str:
    won = [log for log in logs if log.won]
    wiped = [log for log in logs if log.wiped]
    steps, times = Counter(), Counter()
    for log in logs:
        for line in log.lines:
            steps[line.way] += line.took
            times[line.way] += 1
    everything = sum(steps.values())
    out = [
        f"{len(logs)} games: {len(won)} won, {len(wiped)} wiped, {len(logs) - len(won) - len(wiped)} neither",
        f"median steps: {_median([g.steps for g in won])} won, {_median([g.steps for g in wiped])} wiped",
        f"median errands a game: {_median([len(g.lines) for g in logs])}",
        "the commonest errands, a game, and their share of the steps:",
    ]
    out += [f"  {way:<18} {n / len(logs):6.1f}  {100 * steps[way] / everything:5.1f}%" for way, n in times.most_common(10)]
    return "\n".join(out)


def _median(values: list[int]) -> str:
    return f"{statistics.median(values):,.0f}" if values else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--seed", type=int)
    which.add_argument("--seeds", help="the first and the last, as 0-199")
    parser.add_argument("--discovery", action="store_true")
    args = parser.parse_args()
    if args.seed is not None:
        log = sim.play(args.seed, args.discovery, build_party(autoplay="2.0"))
        print(*map(told, log.lines), ending(log), sep="\n")
    else:
        first, last = map(int, args.seeds.split("-"))
        print(totals([sim.play(seed, args.discovery, build_party(autoplay="2.0")) for seed in range(first, last + 1)]))


if __name__ == "__main__":
    main()
