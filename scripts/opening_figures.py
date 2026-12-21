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
  ``scripts/quest_costs.py`` writes them (its ``OPENING``): the mean keys of
  an outing, the walk there taken off (by the planner's own estimate); the
  mean change in gold, food and HP (not what is paid at a counter or
  bought there), the mean experience a member earned,
  ``healed`` the mean HP healed in hundredths of a member's, ``poisoned``
  and ``died`` outings in 1000 in which someone was newly poisoned or died,
  and ``hurt`` those in which someone fell to a quarter of the HP or less.
  ``n`` is how many outings, ``rate`` the gold a thousand steps (all their
  gold over all their steps) and ``done`` the median steps of those done.
  An errand an emergency broke into counts what happened while its order
  was the one being done, up to the worst.

With ``--level 6`` the games go on past the Mark of Kings, and a third thing
is printed, the rows of the trips below ground (``BELOW`` in
``scripts/quest_costs.py``), by level band: a visit to a dungeon, from going
in to coming out, under the Mark's errand or a raid's (the median keys and
changes, as the table counts a raid); and the own keys of lighting a
torch, leaving, and a walk to a fountain, the walk there taken off.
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

#: The keys the opening measures, and the levels it measures them at: the
#: cost table's first band.
KEYS = ("hunt", "town", "rest", "rest_town", "rest_heal", "rest_heal_town", "cast", "cast_heal", "sell")
TOP = cost_table.load().uppers[0]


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
    """Each errand's outing at levels 1-4, by the cost key of its way, with
    the walk there taken off. One an emergency broke into counts what
    happened while it was its own order, the worst too."""
    ways, costs = tree.load().ways, cost_table.load()
    by: dict[str, list[dict]] = defaultdict(list)
    for g in games:
        for o in g.outings:
            key = ways[o["way"]].cost
            if o["level"] > TOP or key not in KEYS or o["keys"] == 0:
                continue
            walk = costs.travel(Spot(*o["at"]), o["spot"]) if o["spot"] else 0
            by[key].append({**o, "steps": max(1, o["keys"] - walk)})
    return by


#: The cost keys of the trips below ground: those counted by the visit, and
#: those by the errand's own keys.
BY_VISIT = ("mark_kings", "mark", "raid_short", "raid", "explore_dungeon", "explore_depths")
BY_ERRAND = ("light_torch", "leave", "fountain")


def below(games: list) -> dict[str, dict]:
    """The rows of the trips below ground, by cost key and level band."""
    ways, costs = tree.load().ways, cost_table.load()
    bands = json.loads(cost_table.DEFAULT_PATH.read_text(encoding="utf-8"))["bands"]
    by: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for g in games:
        for v in g.visits:
            key = ways[v["way"]].cost if v["way"] else None  # the errand's own way, not one waiting under it
            if key in BY_VISIT:
                by[key, v["level"]].append({**v, "steps": v["keys"]})
        walked: dict[tuple, dict] = {}  # an errand given again inside the dungeon: its walk to the door
        for o in g.outings:
            if ways[o["way"]].cost not in BY_ERRAND:
                continue
            same = o["way"], o["spot"]
            first = walked.pop(same, o)
            keys = o["keys"] + (first["keys"] if first is not o else 0)
            if o["result"] == "dropped: another place":
                walked[same] = {**first, "keys": keys}
            elif keys:
                walk = costs.travel(Spot(*first["at"]), o["spot"]) if o["spot"] else 0
                by[ways[o["way"]].cost, o["level"]].append({**o, "steps": max(1, keys - walk)})
    rows: dict[str, dict] = defaultdict(dict)
    for (key, level), os_ in sorted(by.items()):
        band = bands[costs._band(level)]
        rows[key].setdefault(band, []).extend(os_)
    return {
        key: {
            band: {
                "steps": _median([o["steps"] for o in os_]),
                **{k: _median([o[k] for o in os_]) for k in ("gold", "food", "hp")},
                "exp": _mean([o["exp"] for o in os_]), "poisoned": _per_1000([o["poisoned"] for o in os_]),
                "died": _per_1000([o["died"] for o in os_]), "n": len(os_),
            }
            for band, os_ in in_band.items()
        }
        for key, in_band in rows.items()
    }  # fmt: skip


def _own(way: str, field: str) -> bool:
    """Whether the outing's change in ``field`` is its own. What a way pays
    at a counter, and what it buys there, the planner counts apart: the
    price, and the need it meets."""
    w = tree.load().ways[way]
    return not w.counter or (field != "gold" and field not in w.yields)


def _mean(values: list[float]) -> int:
    return round(statistics.mean(values)) if values else 0


def rows(games: list) -> dict[str, dict]:
    """The cost table's rows, as quest_costs.py's OPENING holds them."""
    out = {}
    for key, os_ in sorted(outings(games).items()):
        out[key] = {
            "steps": round(statistics.mean(o["steps"] for o in os_)),
            **{k: _mean([o[k] for o in os_ if _own(o["way"], k)]) for k in ("gold", "food", "hp", "exp", "healed")},
            "poisoned": _per_1000([o["poisoned"] for o in os_]), "died": _per_1000([o["died"] for o in os_]),
            "hurt": _per_1000([o["hurt"] for o in os_]), "n": len(os_),
            "rate": round(1000 * sum(o["gold"] for o in os_) / sum(o["steps"] for o in os_)),
            "done": _median([o["steps"] for o in os_ if o["result"] == "done"]),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=watch_ap2.watch_hands._seeds, default=range(100))
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--level", type=int, help="play to this level (the Mark of Kings' level)")
    ap.add_argument("--save", type=Path, help="keep the games in this file")
    ap.add_argument("--load", type=Path, help="read the games from this file and play none")
    args = ap.parse_args()
    if args.load:
        games = pickle.loads(args.load.read_bytes())
    else:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        game_args = watch_ap2.arguments(["--headless", *(["--level", str(args.level)] if args.level else [])])
        game_args.seeds = args.seeds  # more than one: each game plays without a word
        one = functools.partial(watch_ap2._headless, args=game_args)
        with multiprocessing.Pool(args.workers) as pool:
            games = list(pool.imap(one, args.seeds))
        if args.save:
            args.save.write_bytes(pickle.dumps(games))
        print(watch_ap2.totals(games))
    print(deaths(games))
    print(json.dumps(rows(games), indent=1))
    if any(g.visits for g in games):
        print(json.dumps(below(games), indent=1))


if __name__ == "__main__":
    main()
