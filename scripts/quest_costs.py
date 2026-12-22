#!/usr/bin/env python3
"""Measure Autoplay 2.0's cost table from recorded walkthrough games.

    uv run python scripts/quest_costs.py TRACE_DIR [--discovery DIR]... > assets/data/quest_costs.json
    uv run python scripts/quest_costs.py --apply assets/data/quest_costs.json > measured.json
    uv run python scripts/quest_costs.py --below assets/data/quest_costs.json > new.json

TRACE_DIR holds the walkthrough games' ``trace_<n>.jsonl.gz``; each
``--discovery DIR`` another folder of them from discovery games (weaker
parties, which die). Both are only read. A check of ``exp`` goes to stderr. What the games do not say (where
each map opens on Sosaria, which places need a ship or a moongate) is read
from the game's own data; the shop prices are not written here at all
(entities/upkeep.py reads them). The same recordings give the
same file, byte for byte. ``--below`` reads no recording: it prints the
table there is with the trips below ground as Autoplay 2.0 makes them
(``scripts/costs_below.py``), its long visits to towns
(``scripts/costs_towns.py``) and the ships its hunts bring
(``scripts/costs_ships.py``), which the recordings do not show.

An outing is what one trip costs, the walking there left out (``travel`` has
that):

* raid, mark, mark_kings: from entering a dungeon to leaving it; a Mark trip is
  one whose goal at entry names a mark, the Mark of Kings (near a dungeon's
  top) or one of the others (in the depths). raid_short is a raid that says, on the way in,
  that it is for levels 1 to 3: it counts as a raid as well;
* hunt: one unbroken stretch on Sosaria under the grinding goal in which the
  party fought, cut at 300 steps (a stretch with no fight is a walk);
* town: from entering a town to leaving it; dawn and ambrosia likewise (the
  castle is not measured: the walkthrough only steps in and out of it to heal
  before the one visit that ends the game, so its entries say nothing of that
  visit and ``castle`` is a plain estimate);
* fight: from the start of a combat to its end;
* the goals only discovery games have: ``talk`` is a town visit entered under
  CANVASS_TOWN, ``explore_dungeon`` a dungeon visit under CLEAR_DUNGEON (also a
  raid), ``explore`` a stretch on Sosaria under EXPLORE (capped at 300),
  ``dawn`` a visit to map 11; ``dig`` is a run of records whose sub says
  DIGGING. ``rest`` has no clean mark in the recordings and
  stays an estimate;
* a wiped party's last outing never ends: it counts, as one in which someone
  died.

``poisoned`` and ``died`` are outings in 1000. For hunt, raid and mark they
come from the discovery games, in every band, and together. Experience is
earned in fights: for each stretch between two level gains of a party, the
points the levels stand for (100 a level a member) are shared among the
fights since the last gain, and each outing gets the share of the fights
fought in it (a raid, Mark trip, hunt, explore or search; a town, Ambrosia
and the rest get 0).

The level is the second-lowest living member's, at the start.
"""
from __future__ import annotations

import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")  # the banner would land in the JSON

import json
import statistics
import sys
from collections import deque
from pathlib import Path
from typing import Iterable

from py_exodus.constants import START
from py_exodus.quest.view import DUNGEONS
from py_exodus.world.moons import CYCLE, TURNS_PER_PHASE

sys.path.insert(0, str(Path(__file__).resolve().parent))
import costs_below  # noqa: E402
import costs_recordings  # noqa: E402,F401
import costs_ships  # noqa: E402
import costs_towns  # noqa: E402
from costs_figures import (  # noqa: E402
    ESTIMATES, HEALED, HUNT_FIRST_FIGHT, KEYS, MIN_SAMPLES, NOTE, OPENING, OPENING_NOTE, OUTCOME_FIELDS, PAPER,
    PAPER_OPENING, RESTS, TRAVEL,
)  # fmt: skip
from costs_recordings import AMBROSIA, BANDS, LABELS, TOWNS, Outing, Scan, band_of, read  # noqa: E402

#: What only discovery games show, by their goal.
DISC_KEYS = ("talk", "explore_dungeon", "dawn", "explore")
#: The moongates' rows, from the moons' rule alone: ``gate``, the turns a
#: gate stands open, three phases; ``explore_gate``, half a round of the
#: moons, the wait for a gate to a number not known yet and the step through;
#: ``dawn_gate``, a whole round, the longest wait for Dawn to appear.
MOONS = {"gate": 3 * TURNS_PER_PHASE, "explore_gate": CYCLE // 2, "dawn_gate": CYCLE}
#: Whose poisoned and died come from discovery games.
RISKY = ("hunt", "raid", "mark")


def _median(values: list[int]) -> int:
    return round(statistics.median(values))


def _mean_exp(os: list[Outing]) -> int:
    """A member's mean points an outing, over those whose fights are all
    measured."""
    known = [o.exp for o in os if o.exp is not None]
    return round(sum(known) / len(known)) if known else 0


def _per_thousand(count: int, n: int) -> int:
    return round(1000 * count / n)


def _row(os: list[Outing]) -> dict:
    n = len(os)
    return {
        "steps": _median([o.steps for o in os]),
        "outcome": {
            "gold": _median([o.gold for o in os]),
            "food": _median([o.food for o in os]),
            "hp": _median([o.hp for o in os]),
            "exp": _mean_exp(os),
            "poisoned": _per_thousand(sum(o.poisoned for o in os), n),
            "died": _per_thousand(sum(o.died for o in os), n),
        },
        "n": n,
    }


def _measure(all_outings: Iterable[Outing]) -> dict[tuple[str, int], dict]:
    by: dict[tuple[str, int], list[Outing]] = {}
    for o in all_outings:
        by.setdefault((o.key, band_of(o.level)), []).append(o)
    return {k: _row(v) for k, v in by.items()}


def _nearest(good: Iterable[int], b: int) -> int:
    """The band in ``good`` nearest ``b``, the lower on a tie."""
    return min(good, key=lambda g: (abs(g - b), g))


def table(walk: Iterable[Outing], disc: Iterable[Outing] = ()) -> dict:
    """``do``, ``outcome``, ``risk`` and ``gold_per_1000_steps`` from the
    walkthrough's outings and (optional) discovery games'."""
    mw, md = _measure(walk), _measure(disc)

    def n_of(m: dict, key: str, b: int) -> int:
        return m.get((key, b), {"n": 0})["n"]

    do: dict[str, dict] = {}
    outcome: dict[str, dict] = {}
    risk: dict[str, dict] = {}
    rows: dict[tuple[str, int], dict] = {}
    for key in KEYS:
        # steps, gold, food, hp, exp: the walkthrough's, but discovery's for the
        # keys only it shows, and wherever the walkthrough has too few
        order = [(True, md)] if key in DISC_KEYS else [(False, mw), (True, md)]
        # discovery games stand in for the walkthrough in the lowest band only
        usable = {(flag, b): m[(key, b)] for flag, m in order for b in range(len(BANDS))
                  if n_of(m, key, b) >= MIN_SAMPLES and (b == 0 or key in DISC_KEYS or not flag)}
        for b in range(len(BANDS)):
            n = max(n_of(m, key, b) for flag, m in order if b == 0 or key in DISC_KEYS or not flag)
            band = b
            if not any((flag, b) in usable for flag, _m in order) and usable:
                band = _nearest({k[1] for k in usable}, b)  # the lower band on a tie
            pick = next(((flag, band) for flag, _m in order if (flag, band) in usable), None)
            if pick:
                src, from_disc = usable[pick], pick[0]
                n = src["n"] if band == b else n
            elif key == "sell":
                hunt = rows[("hunt", b)]
                src = {"steps": 2 * hunt["steps"], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
                from_disc = False
            else:
                steps = ESTIMATES.get(key, 0)  # none for a rest: it keeps no steps
                src = {"steps": steps if isinstance(steps, int) else steps[b], "outcome": dict.fromkeys(OUTCOME_FIELDS, 0)}
                from_disc = False
            entry: dict = {"steps": src["steps"], "n": n}
            if n < MIN_SAMPLES:
                entry["guess"] = True
            if from_disc:
                entry["from"] = "discovery"
            if key not in RESTS:
                do.setdefault(key, {})[LABELS[b]] = entry
            outcome.setdefault(key, {})[LABELS[b]] = {**src["outcome"], "healed": HEALED.get(key, (0,) * 4)[b]}
            rows[(key, b)] = src
    for key in RISKY:  # poisoned and died: discovery's, in every band, as a pair
        good = [b for b in range(len(BANDS)) if n_of(md, key, b) >= MIN_SAMPLES]
        for b in range(len(BANDS)):
            n = n_of(md, key, b)
            if good:
                src = md[(key, _nearest(good, b))]["outcome"]
                outcome[key][LABELS[b]]["poisoned"] = src["poisoned"]
                outcome[key][LABELS[b]]["died"] = src["died"]
            risk.setdefault(key, {})[LABELS[b]] = {"n": n, **({"guess": True} if n < MIN_SAMPLES else {})}
    return {"do": do, "outcome": outcome, "risk": risk, "gold_per_1000_steps": _gold_rates(do, outcome)}


def opening(data: dict) -> dict:
    """The table with the measured rows of OPENING in band 1-4, and the gold
    a step earns there as measured: all the hunts' gold over all their steps.
    A record only: the file the planner reads does not have them."""
    label = LABELS[0]
    data["note"] = NOTE + OPENING_NOTE
    data["paper"] = {**data["paper"], "opening": {
        "note": "Measured in the real game at levels 1-4 (OPENING in scripts/quest_costs.py): an outing of these "
        "keys in that band is risky with these hurt and died, in 1000, the road there included.",
        **{k: {"hurt": OPENING[k]["hurt"], "died": OPENING[k]["died"]} for k in PAPER_OPENING},
    }}
    for key, row in OPENING.items():
        if row["n"] < MIN_SAMPLES:
            continue
        if "steps" in row and key not in RESTS:  # the hunt's have one home: HUNT_FIRST_FIGHT
            data["do"][key][label] = {"steps": row["steps"], "n": row["n"], "from": "opening"}
        fields = (*OUTCOME_FIELDS, *(("healed",) if "healed" in row else ()))
        data["outcome"][key][label] = {**data["outcome"][key][label], **{f: row[f] for f in fields}}
    data["gold_per_1000_steps"] = {**_gold_rates(data["do"], data["outcome"]), label: OPENING["hunt"]["rate"]}
    return data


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
    return {label: rates[_nearest(rates, b)] for b, label in enumerate(LABELS)}


def gates() -> dict[str, dict]:
    """Where each map opens on Sosaria, and whether the way there is by sea
    (no walk on foot from where a new party starts: a ship or a moongate).
    Ambrosia opens where the Book has the whirlpool: the first waypoint of
    the loop it is looked for on (quest/fill.py)."""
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
        if p.dest_map_id in TOWNS or p.dest_map_id in DUNGEONS
    }
    whirl = fill.everything().spots("whirlpool")[0]
    out[AMBROSIA] = (whirl.x, whirl.y, True)
    return {str(m): {"x": x, "y": y, "sea": sea} for m, (x, y, sea) in sorted(out.items())}


def _own(data: dict) -> dict:
    """The table with what was counted in Autoplay 2.0's own games in, and
    the moongates' rows."""
    own = costs_towns.towns(costs_below.below(data, MIN_SAMPLES), MIN_SAMPLES)
    return costs_ships.ships(_moons(own), MIN_SAMPLES)


def _moons(data: dict) -> dict:
    """The rows of MOONS, a guess in every band, and nothing they bring."""
    for key, steps in MOONS.items():
        for label in data["bands"]:
            data["do"].setdefault(key, {})[label] = {"steps": steps, "n": 0, "guess": True}
            data["outcome"].setdefault(key, {})[label] = {**dict.fromkeys(OUTCOME_FIELDS, 0), "healed": 0}
    return data


def _dump(obj, depth: int = 0) -> str:
    """JSON, one line to a row: the rows are the bottom two levels."""
    if not isinstance(obj, dict) or all(not isinstance(v, dict) for v in obj.values()) and depth >= 1:
        return json.dumps(obj, sort_keys=True)
    pad = " " * (depth + 1)
    body = ",\n".join(f"{pad}{json.dumps(k)}: {_dump(v, depth + 1)}" for k, v in obj.items())
    return "{\n" + body + "\n" + " " * depth + "}"


def build(walk_dir: Path, disc_dirs: list[Path]) -> tuple[dict, str]:
    """The file's data, and the check of ``exp`` against the levels gained."""
    walk = list(read(walk_dir))
    discs = [(d, list(read(d))) for d in disc_dirs]
    disc = [g for _d, games in discs for g in games]
    data = {
        "note": NOTE,
        "bands": list(LABELS),
        **table((o for g in walk for o in g.outings), (o for g in disc for o in g.outings)),
        "gates": gates(),
        "travel": TRAVEL,
        "paper": PAPER,
    }
    data["do"]["hunt"][LABELS[0]] = {**HUNT_FIRST_FIGHT, "from": "ap2"}  # after the gold rates
    return _own(data), "".join(exp_check(games, d.name) for d, games in [(walk_dir, walk), *discs])


def exp_check(games: list[Scan], name: str) -> str:
    """Per band, the points a member gained in the games against what the
    outings' exp (the mean in the file times how many) comes to."""
    gained = [0.0] * len(BANDS)
    credited = [0.0] * len(BANDS)
    lost = 0.0
    for g in games:
        lost += g.lost
        for b, points in g.gains:
            gained[b] += points
        for o in g.outings:
            if o.key in ("raid", "mark", "mark_kings", "hunt"):
                credited[band_of(o.level)] += o.exp or 0.0
    lines = [f"{name}: exp check, games (points a member gained / credited to raids, marks, hunts):"]
    for b, label in enumerate(LABELS):
        lines.append(f"  {label}: gained {gained[b]:.0f}, credited {credited[b]:.0f}")
    lines.append(f"  gains with no fight before them: {lost:.0f}; in all: gained {sum(gained):.0f}, credited {sum(credited):.0f}")
    wipes = [g.seed for g in games if g.wiped]
    lines.append(f"  wiped games: {len(wipes)} of {len(games)}, seeds {wipes}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> None:
    args = argv[1:]
    if args[:1] == ["--below"]:  # the table there is, with BELOW's rows in: no recording is read
        data = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        data["note"] = NOTE
        sys.stdout.write(_dump(_own(data)) + "\n")
        return
    if args[:1] == ["--apply"]:  # the record: OPENING over the table there is
        data = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        data["note"], data["paper"] = NOTE, PAPER
        sys.stdout.write(_dump(opening(data)) + "\n")
        return
    disc: list[Path] = []
    while "--discovery" in args:
        i = args.index("--discovery")
        disc.append(Path(args[i + 1]))
        del args[i : i + 2]
    if len(args) != 1:
        raise SystemExit(__doc__)
    data, check = build(Path(args[0]), disc)
    sys.stderr.write(check)
    sys.stdout.write(_dump(data) + "\n")


if __name__ == "__main__":
    main(sys.argv)
