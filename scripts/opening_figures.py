#!/usr/bin/env python3
"""What the opening's games show: deaths by cause, and what the errands cost.

    uv run python scripts/opening_figures.py --seeds 0-99 --workers 10 --save games.pkl
    uv run python scripts/opening_figures.py --load games.pkl

Plays new parties as ``watch_ap2.py --headless`` does (or reads the games a
run saved) and prints two things:

* the deaths by cause, with the member's level and health (in 100, as the
  errand set out and, in a fight, as the fight began), the planner's steps
  to the nearest healer, the gold in hand, and the errands that were on;
* the cost table's rows for the opening's keys, at levels 1-4, as
  ``scripts/quest_costs.py`` writes them (its ``OPENING``): the median keys
  of an outing, the walk there taken off (by the planner's own estimate);
  the median change in gold, food and HP, the mean experience a member
  earned, ``healed`` the median HP healed in hundredths of a member's,
  ``poisoned`` and ``died`` outings in 1000 in which someone was newly
  poisoned or died, and ``hurt`` those in which someone fell to a quarter of
  the HP or less. ``n`` is how many outings. An errand an emergency broke
  into is left out: the emergency's keys and spending are not its own.
"""
from __future__ import annotations

import argparse
import functools
import json
import multiprocessing
import os
import pickle
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import watch_ap2  # noqa: E402, I001  (it points the saves at a temp folder)

from py_exodus.quest import costs as cost_table, tree  # noqa: E402
from py_exodus.quest.view import Spot  # noqa: E402

#: The keys the opening measures, and the levels it measures them at.
KEYS = ("hunt", "town", "rest", "rest_heal", "cast", "cast_heal", "sell")
TOP = 4
#: An errand whose turns outrun its keys by more than this was broken into
#: by an emergency, whose keys and spending are not its own: it is left out.
BROKEN = 2


def _median(values: list[float]) -> int:
    return round(statistics.median(values)) if values else 0


def _per_1000(flags: list[int]) -> int:
    return round(1000 * sum(flags) / len(flags)) if flags else 0


def deaths(games: list) -> str:
    """A table, in Markdown: a row a cause, commonest first."""
    by: dict[str, list[dict]] = defaultdict(list)
    for g in games:
        for d in g.dead:
            by[_kind(d["cause"])].append(d)
    rows = [
        "| cause | deaths | games | level (median) | health as the errand set out | health as the fight began "
        "| steps to a healer | gold in hand | errands on (commonest) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for cause, ds in sorted(by.items(), key=lambda kv: -len(kv[1])):
        games_ = len({id(g) for g in games for d in g.dead if _kind(d["cause"]) == cause})
        fight = [d["hp_fight"] for d in ds if d["hp_fight"] is not None]
        on = Counter(f"{d['way']}" + (f" ({d['emergency']})" if d["emergency"] else "") for d in ds)
        rows.append(
            f"| {cause} | {len(ds)} | {games_} | {_median([d['level'] for d in ds])} "
            f"| {_median([d['hp_errand'] for d in ds if d['hp_errand'] is not None])} "
            f"| {_median(fight) if fight else '-'} "
            f"| {_median([d['healer'] for d in ds if d['healer'] is not None])} "
            f"| {_median([d['gold'] for d in ds])} | {', '.join(f'{w} {n}' for w, n in on.most_common(3))} |"
        )
    return "\n".join(rows)


#: Monsters met in fights, as the table groups them.
def _kind(cause: str) -> str:
    plain = ("hunger", "poison", "bomb trap", "acid trap", "a chest's trap")
    if cause in plain or cause.startswith(("shot", "outside")):
        return "a chest's trap" if cause.endswith("trap") else cause
    return f"a fight: {cause}"


def outings(games: list) -> dict[str, list[dict]]:
    """Each errand's outing at levels 1-4 that no emergency broke into, by
    the cost key of its way, with the walk there taken off."""
    ways, costs = tree.load().ways, cost_table.load()
    by: dict[str, list[dict]] = defaultdict(list)
    for g in games:
        for c, o in zip(g.choices, g.outings):
            key = ways[c.way].cost
            if not o or o["level"] > TOP or key not in KEYS or c.keys == 0 or o["turns"] > o["keys"] + BROKEN:
                continue
            walk = costs.travel(Spot(*c.view["at"]), c.spot) if c.spot else 0
            by[key].append({**o, "steps": max(1, o["keys"] - walk), "result": c.result})
    return by


def rows(games: list) -> dict[str, dict]:
    """The cost table's rows, as quest_costs.py's OPENING holds them."""
    out = {}
    for key, os_ in sorted(outings(games).items()):
        out[key] = {
            "steps": _median([o["steps"] for o in os_]),
            "gold": _median([o["gold"] for o in os_]), "food": _median([o["food"] for o in os_]),
            "hp": _median([o["hp"] for o in os_]), "exp": round(statistics.mean(o["exp"] for o in os_)),
            "healed": _median([o["healed"] for o in os_]),
            "poisoned": _per_1000([o["poisoned"] for o in os_]), "died": _per_1000([o["died"] for o in os_]),
            "hurt": _per_1000([o["hurt"] for o in os_]), "n": len(os_),
            "done": _median([o["steps"] for o in os_ if o["result"] == "done"]),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=watch_ap2.watch_hands._seeds, default=range(100))
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--save", type=Path, help="keep the games in this file")
    ap.add_argument("--load", type=Path, help="read the games from this file and play none")
    args = ap.parse_args()
    if args.load:
        games = pickle.loads(args.load.read_bytes())
    else:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        game_args = watch_ap2.arguments(["--headless"])
        game_args.seeds = args.seeds  # more than one: each game plays without a word
        one = functools.partial(watch_ap2._headless, args=game_args)
        with multiprocessing.Pool(args.workers) as pool:
            games = list(pool.imap(one, args.seeds))
        if args.save:
            args.save.write_bytes(pickle.dumps(games))
        print(watch_ap2.totals(games))
    print(deaths(games))
    print(json.dumps(rows(games), indent=1))


if __name__ == "__main__":
    main()
