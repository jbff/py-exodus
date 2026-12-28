#!/usr/bin/env python3
"""What the games of a batch say of Autoplay 2.0's settings: each measured
value beside the setting as it stands.

    uv run python scripts/ap2_measures.py traces/ap2-walk
    uv run python scripts/ap2_measures.py traces/ap2-walk traces/ap2-disco --won
    uv run python scripts/ap2_measures.py traces/ap2-walk --seeds 0-49

Reads the files of ``ap2_batch.py play`` and changes nothing. The settings
are read where they live (quest_tree.toml, quest_costs.toml, the planner), so
the left side is always today's. docs/analysis/ap2-tunables.md lists every
setting, where its number came from, and which of these measures it.

A row with a ``*`` is 30 cases or more, and off its setting by half or more:
a place to look first, not a verdict. Some settings are bars and not
averages: a pack is right if it lasts nine trips in ten, so those are shown
by their 90th percentile. A measure says what happened at today's setting
only; where another might do better, the same seeds are played at each
(``--seeds`` keeps the tuning's seeds apart from those that check it).

Walkthrough and discovery games are best read apart: name one batch at a time.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ap2_batch  # noqa: E402, I001  (first: it points the saves at a temp folder)

from py_exodus.assets import MAP_ID_TO_LABEL  # noqa: E402
from py_exodus.constants import SOSARIA  # noqa: E402
from py_exodus.quest import costs as cost_table, planner, tree as quest_tree  # noqa: E402
from py_exodus.quest.view import AMBROSIA, DUNGEONS  # noqa: E402

TREE, COSTS = quest_tree.load(), cost_table.load()
#: The cost rows that are counted by the visit to the dungeon, not by the errand.
BY_VISIT = ("raid", "raid_short", "explore_dungeon", "explore_depths")
#: Those whose turns begin at the very square, the way below ground counted apart.
AT_THE_SQUARE = ("mark", "mark_kings", "fountain", "dig")
FIELDS = ("gold", "food", "hp", "exp")


def pct(values: Iterable[float], share: int) -> float:
    """The value that ``share`` in 100 do not go over."""
    ranked = sorted(values)
    return ranked[min(len(ranked) - 1, share * len(ranked) // 100)] if ranked else 0


def spread(values: list[float]) -> str:
    """The middle, and the 90th percentile, of ``values``."""
    return f"{whole(statistics.median(values))} (p90 {whole(pct(values, 90))})" if values else "none"


def whole(value: float) -> str:
    return f"{round(value):,}"  # an int has no -0


def per_1000(flags: Iterable[Any]) -> int:
    told = [bool(f) for f in flags]
    return round(1000 * sum(told) / len(told)) if told else 0


def off(now: float, measured: float, n: int) -> str:
    """A star for enough cases that are off by half or more."""
    low, high = sorted((abs(now), abs(measured)))
    return "*" if n >= 30 and (high >= 1.5 * max(low, 1) or now * measured < 0) else ""


class Games:
    """The lines of every game that ended, by kind; ``seed`` in each."""

    def __init__(self, batches: list[Path], seeds: Iterable[int] | None = None, won: bool = False) -> None:
        self.rows: dict[str, list[dict]] = defaultdict(list)
        for path in (p for b in batches for p in sorted(b.glob("seed*.jsonl"))):
            told = ap2_batch.lines(path)
            if not told or told[-1]["kind"] != "end" or (won and told[-1]["end"] != "reached"):
                continue
            if seeds is not None and told[-1]["seed"] not in seeds:
                continue
            for row in told:
                self.rows[row["kind"]].append(row | {"game": str(path)})
        self.n = len(self.rows["end"])
        self.outings = [o for o in self.rows["outing"] if o["way"] in TREE.ways]
        for o in self.outings:
            o["cost"] = TREE.ways[o["way"]].cost
        trips = _by_game(o for o in self.outings if o["cost"] == "ambrosia")
        for p in self.rows["place"]:
            if p["at"][0] == AMBROSIA:
                o = next((o for o in trips[p["game"]] if o.get("turn", 0) <= p["turn"] <= o["until"]), None)
                if o:
                    o.setdefault("landed", p["turn"])

    def of(self, *ways: str) -> list[dict]:
        return [o for o in self.outings if o["way"] in ways and o.get("keys")]

    def a_game(self, count: float) -> str:
        return f"{count / max(1, self.n):,.1f} a game"


def own_turns(o: dict) -> int | None:
    """The game's turns of an outing at its place, the way there taken off: from
    its map's door, or for ``AT_THE_SQUARE`` from its square, or from the
    landing on Ambrosia; where it began on that map already, less the walk the
    planner reckoned. None: it never got there, or the batch is of before
    2026-12-26, when only the keys were written down on arrival."""
    turns, spot = o.get("turns", 0), o.get("spot")
    if o["cost"] == "ambrosia":
        return min(turns, o["until"] - o["landed"]) if "landed" in o else None
    if not spot:
        return turns
    if o["cost"] in AT_THE_SQUARE:
        return turns - o["there_turns"] if "there_turns" in o else None
    if spot[0] == SOSARIA or o["at"][0] == spot[0]:
        return max(0, turns - o.get("walk", 0))
    return turns - o["door_turns"] if "door_turns" in o else None


def table(title: str, head: tuple[str, ...], rows: list[tuple]) -> list[str]:
    if not rows:
        return []
    return ["", f"## {title}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in row) + " |" for row in rows)]


def costs(g: Games) -> list[str]:
    """quest_costs.toml, row by row: the median turns of the outings that
    were done, and what an outing did to the party, whatever its end."""
    by: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for v in g.rows["visit"]:
        way = TREE.ways.get(v.get("way") or "")
        if way and way.cost in BY_VISIT:
            by[way.cost, COSTS._band(v["level"])].append(v | {"own": v.get("turns", 0), "result": "done"})
    for o in g.outings:
        if o["cost"] not in BY_VISIT and o.get("keys"):
            by[o["cost"], COSTS._band(o["level"])].append(o | {"own": own_turns(o)})
    turns, brings = [], []
    for (key, band), rows in sorted(by.items()):
        name = f"{key}, to level {COSTS.uppers[band]}"
        own = [r["own"] for r in rows if r["result"] == "done" and r["own"] is not None]
        if own and key in COSTS.do_:
            now, middle = COSTS.do_[key][band], statistics.median(own)
            turns.append((name, now, f"{middle:,.0f}", f"{pct(own, 90):,.0f}", len(own), off(now, middle, len(own))))
        now = COSTS.outcomes[key][band]
        told = {f: statistics.median([r.get(f, 0) for r in rows]) for f in ("gold", "food", "hp")}
        told |= {"exp": statistics.mean([r.get("exp", 0) for r in rows])}
        told |= {f: per_1000(r.get(f) for r in rows) for f in ("poisoned", "died")}
        brings.append((name, *(f"{now[f]} / {whole(told[f])}" for f in (*FIELDS, "poisoned", "died")), len(rows)))
    rates = []
    earners = [w.cost for w in TREE.ways.values() if w.does in ("raid", "hunt")]
    for band, now in enumerate(COSTS.rates):
        of = {k: [r for r in by.get((k, band), ()) if r["own"] is not None] for k in dict.fromkeys(earners)}
        # The whole of what it took, the walk there too, is what the gold costs the party.
        paid = {k: (sum(r.get("gold", 0) for r in rs), sum(r.get("turns", 0) for r in rs), len(rs)) for k, rs in of.items() if rs}
        for k, (gold, took, n) in paid.items():
            rate = 1000 * gold / max(1, took)
            exp = 1000 * sum(r.get("exp", 0) for r in of[k]) / max(1, took)
            rates.append((f"{k}, to level {COSTS.uppers[band]}", now, f"{rate:,.0f}", f"{exp:,.0f}", n))
            if k == "hunt":  # the chests its fights leave are errands of their own
                chests = [o for c in ("open_cast", "open_hand") for o in by.get((c, band), ()) if o["at"][0] == SOSARIA]
                gold, took = (paid[k][i] + sum(o.get(f, 0) for o in chests) for i, f in enumerate(("gold", "turns")))
                rates.append((f"hunt and the chests of Sosaria, to level {COSTS.uppers[band]}", now, f"{1000 * gold / max(1, took):,.0f}", "-", n))
    return [
        *table("Turns of an outing, at its place (quest_costs.toml, turns)", ("row", "now", "measured", "p90", "n", ""), turns),
        *table("What an outing does: now / measured (quest_costs.toml; medians, exp a mean)",
               ("row", *FIELDS, "poisoned in 1000", "died in 1000", "n"), brings),
        *table("Gold and experience a 1000 turns (gold_per_1000_turns: the best a raid or a hunt pays; raids: from the door in)",
               ("row", "gold now", "gold", "exp a member", "n"), rates),
    ]  # fmt: skip


def travel(g: Games) -> list[str]:
    """The walks the planner reckoned against the keys it took to arrive."""
    walks: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for o in g.outings:
        spot = o.get("spot")
        if not spot or not o.get("walk"):
            continue
        across = spot[0] != o["at"][0] and spot[0] != SOSARIA
        took = o.get("door") if across else o.get("there")
        if took is None or spot[0] in DUNGEONS:  # its walk has the way below in it
            continue
        gate = COSTS.gates.get(spot[0]) or COSTS.gates.get(o["at"][0])
        walks["by sea" if across and gate and gate[2] else "by land"].append((o["walk"], took))
    rows = []
    for how, pairs in sorted(walks.items()):
        beyond = [took - walk for walk, took in pairs]
        setting = f"sea {COSTS.sea}, in the walk" if how == "by sea" else "the walk alone"
        rows.append((f"a walk {how}", setting, f"reckoned {spread([w for w, _ in pairs])}, took {spread([t for _, t in pairs])}; "
                     f"beyond it {spread(beyond)}", len(pairs)))  # fmt: skip
    # What it took to land there, less the walk without the search; from Ambrosia itself there is none.
    search = [
        o["landed"] - o.get("turn", 0) - (o["walk"] - COSTS.whirlpool) for o in g.outings if "landed" in o and o["walk"] >= COSTS.whirlpool
    ]
    if search:
        rows.append(("the search for the whirlpool", COSTS.whirlpool, f"{spread(search)}, p85 {pct(search, 85):,.0f}", len(search)))
    below: dict[int, list[int]] = defaultdict(list)
    for f in g.rows["fight"]:
        if "z" in f and f["at"][0] in DUNGEONS:
            below[f["z"]].append(sum(f["before"]["hp"]) - sum(f["after"]["hp"]))
    for z, lost in sorted(below.items()):
        now, mean = COSTS.fight_hp[z], statistics.mean(lost)
        rows.append((f"HP a fight takes, dungeon level {z + 1}", now, f"{mean:,.0f} {off(now, mean, len(lost))}", len(lost)))
    return table("Travel (quest_costs.toml, travel)", ("what", "now", "measured", "n"), rows)


def _by_game(rows: Iterable[dict]) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by[row["game"]].append(row)
    return by


def health(g: Games) -> list[str]:
    """What the lines near_death, fit and poison are for."""
    rows: list[tuple] = []
    worst: dict[int, list[int]] = defaultdict(list)
    for f in g.rows["fight"]:
        a, b = f["before"], f["after"]
        drops = [100 * (x - y) // m for x, y, m in zip(a["hp"], b["hp"], a["max"]) if x]
        worst[COSTS._band(cost_table.level_of(a["level"]))].append(max(drops, default=0))
    for band, drops in sorted(worst.items()):
        rows.append((f"near_death: the worst hit member's loss in one fight, percent, to level {COSTS.uppers[band]}",
                     TREE.near_death, f"p90 {pct(drops, 90)}, p99 {pct(drops, 99)}", len(drops)))  # fmt: skip
    dead = [d for d in g.rows["death"] if d.get("hp_errand") is not None]
    if dead:
        near = sum(d["hp_errand"] < TREE.near_death for d in dead)
        fit = sum(d["hp_errand"] >= TREE.fit for d in dead)
        rows.append(("near_death, fit: deaths by the member's health as the errand set out", f"{TREE.near_death}, {TREE.fit}",
                     f"{near} under near_death, {len(dead) - near - fit} between, {fit} from fit up", len(dead)))  # fmt: skip
    fighters = g.of("hunt", "raid", "raid_short", "explore", "explore_dungeon")
    for low, high in ((0, TREE.fit), (TREE.fit, (100 + TREE.fit) // 2), ((100 + TREE.fit) // 2, 101)):
        of = [o for o in fighters if low <= o.get("set_out", 0) < high]
        if of:
            rows.append((f"fit: outings into fights that set out at {low} to {high - 1} percent (the worst off)", TREE.fit,
                         f"lowest {spread([o.get('least', 0) for o in of])}, died {per_1000(o.get('died') for o in of)} in 1000", len(of)))  # fmt: skip
    tasted = Counter((d["fountain"], TREE.ways[d["way"]].does if d.get("way") in TREE.ways else None) for d in g.rows["drink"])
    if tasted:
        unknown = {kind: n for (kind, does), n in tasted.most_common() if does == "explore_dungeon"}
        rows.append(("taster_pct: fountains tasted unknown, by kind", TREE.taster_pct,
                     ", ".join(f"{kind} {n}" for kind, n in unknown.items()) or "none", sum(unknown.values())))  # fmt: skip
        acid = [max(d["lost"]) for d in g.rows["drink"] if any(d["lost"])]
        rows.append(("taster_pct: HP a bad drink took", TREE.taster_pct, spread(acid), len(acid)))
    for name, ways, healed in (("a fountain", ("fountain",), 1), ("a rest", ("rest_heal", "rest_near_death"), 1),
                               ("a spell", ("cast_heal",), 1), ("a healer", ("pay_heal", "pay_heal_poor"), 1)):  # fmt: skip
        of = [o for o in g.of(*ways) if o.get("healed")]
        if of:
            cost = [o["keys"] / o["healed"] * 100 for o in of]
            note = f"; walked {spread([o.get('walk', 0) for o in of])}" if name == "a fountain" else ""
            rows.append((f"fountain_near: keys for a member's whole HP by {name}", TREE.fountain_near, spread(cost) + note, len(of)))
    rises = [o for o in g.of("rise_early") if o.get("grown")]
    if rises:
        each = [o["keys"] / (100 * o["grown"] / (o["most"] / 4)) for o in rises]
        rows.append(("gain_steps: keys paid for each percent of a member's most HP", TREE.ways["rise_early"].gain_steps, spread(each), len(rises)))
    return table("Health", ("setting", "now", "measured", "n"), rows)


def packs(g: Games) -> list[str]:
    """What the outings pack against what they used."""
    rows: list[tuple] = []
    trips = [w.id for w in TREE.ways.values() if any(a.need == "food" for a in w.pack) and not w.rests]
    for way in trips:
        of = [o for o in g.of(way) if o["result"] == "done"]
        if of:
            ate = [-o.get("food", 0) / 4 for o in of]
            left = [o.get("food_end", 0) for o in of]
            rows.append((f"food: {way}", _bar(way, "food"), f"ate {spread(ate)} each; the least fed had {statistics.median(left):.0f} left, "
                         f"one in ten {pct(left, 10):.0f} or less; {per_1000(x < TREE.starving for x in left)} in 1000 ended under "
                         f"starving ({TREE.starving})", len(of)))  # fmt: skip
    for way in dict.fromkeys(v.get("way") for v in g.rows["visit"]):
        of = [v for v in g.rows["visit"] if v.get("way") == way]
        if way in TREE.ways and _bar(way, "torches") != "-":
            burnt = [v.get("torches", 0) - v.get("torches_left", 0) for v in of]
            turns, dark = sum(v.get("turns", 0) for v in of), sum(v.get("dark", 0) for v in of)
            rows.append((f"torches: {way}", _bar(way, "torches"), f"burnt {spread(burnt)}; {100 * dark / max(1, turns):.0f}% of the turns dark, "
                         f"{sum(v.get('dark_none', 0) > 0 for v in of)} visits ran out", len(of)))  # fmt: skip
    for thing, need in (("keys", "keys"), ("powder", "time_stops"), ("gems", "gems"), ("gold", "gold")):
        for w in TREE.ways.values():
            if any(a.need == need for a in w.pack) and not w.buys and w.spot not in ("healer", "pub", "oracle"):
                used = [-(o.get("gold", 0) if thing == "gold" else _got(o, thing)) for o in g.of(w.id) if o["result"] == "done"]
                if used:
                    rows.append((f"{need}: {w.id}", _bar(w.id, need), f"used {spread(used)}, most {max(used)}", len(used)))
    for w in (w for w in TREE.ways.values() if w.buys):
        of = [o for o in g.of(w.id) if o["result"] == "done"]
        if of:
            carried = "food" if w.buys == "food" else {"torch": "torches", "key": "keys", "gem": "gems", "powder": "powder"}.get(w.buys)
            got = f"bought {spread([o.get('food', 0) if carried == 'food' else _got(o, carried) for o in of])}, " if carried else ""
            began = f"began with {spread([o.get('food_out', 0) for o in of])} each, " if carried == "food" else ""
            rows.append((f"stock: {w.id}", w.stock or "-", f"{g.a_game(len(of))}, {began}{got}{g.a_game(sum(o['keys'] for o in of))} in keys", len(of)))
    hungry = [o for o in g.outings if o.get("emergency") == "starving"]
    rows.append(("starving, fed: errands for hunger", f"{TREE.starving}, {TREE.fed}", g.a_game(len(hungry)), len(hungry)))
    shared = g.of("share_food")
    rows.append(("share_gain: times the food was shared out", TREE.share_gain, g.a_game(len(shared)), len(shared)))
    points = [(b, gold) for e in g.rows["end"] for _turn, b, gold in e.get("trips", ())]
    if points:
        stats = [o for o in g.of("ambrosia_stats") if o["result"] == "done"]
        rows.append(("gold: ambrosia_stats, a visit for stats", _bar("ambrosia_stats", "gold"), f"{g.a_game(len(points))}, gold spent "
                     f"{spread([x for _, x in points])}; keys a trip {spread([o['keys'] for o in stats])}", len(points)))  # fmt: skip
    return table("What is packed and bought", ("setting", "now", "measured", "n"), rows)


def _got(o: dict, thing: str) -> int:
    """What an outing brought of the supplies; under nothing, what it used."""
    return o.get("supplies", {}).get(thing, 0)


def _bar(way: str, need: str) -> str:
    """What the way packs of ``need``, as the tree has it."""
    ask = next((a for a in TREE.ways[way].pack if a.need == need), None)
    if ask is None:
        return "-"
    test = TREE.test_of(ask)
    return ask.outing or str(test.at_least if test else "-")


def gates(g: Games) -> list[str]:
    """The levels a way asks, by how it went at each level."""
    rows = []
    for way in (w for w in TREE.ways.values() if any(a.need == "level" for a in w.needs)):
        by: dict[int, list[dict]] = defaultdict(list)
        for o in g.of(way.id):
            by[o["level"]].append(o)
        for level, of in sorted(by.items())[:4]:  # those nearest the gate
            rows.append((way.id, next(TREE.test_of(a).at_least for a in way.needs if a.need == "level"), level,
                         spread([o.get("least", 0) for o in of]), per_1000(o.get("died") for o in of), len(of)))  # fmt: skip
    depth = Counter((v.get("way"), v.get("deepest", 0)) for v in g.rows["visit"] if "deepest" in v)
    deep = [(f"{way}, to level {z}", TREE.ways[way].depth or "all", "-", "-", "-", n)
            for (way, z), n in sorted(depth.items(), key=str) if way in TREE.ways]  # fmt: skip
    return table("Levels, and how deep", ("way", "gate", "at level", "lowest health", "died in 1000", "n"), rows + deep)


def plans(g: Games) -> list[str]:
    """The planner's own numbers: the budget, and how long a failed way is set aside."""
    rows: list[tuple] = []
    done = [o["keys"] / o["estimate"] for o in g.outings if o["result"] == "done" and o.get("estimate") and o.get("keys")]
    if done:
        rows.append(("BUDGET_TIMES: keys of an errand done, in estimates", planner.BUDGET_TIMES,
                     f"{statistics.median(done):.1f}, p90 {pct(done, 90):.1f}, p99 {pct(done, 99):.1f}", len(done)))  # fmt: skip
        small = [o["keys"] for o in g.outings if o["result"] == "done" and o.get("keys") and planner.BUDGET_TIMES * o.get("estimate", 0) < planner.BUDGET_LEAST]
        rows.append(("BUDGET_LEAST: keys of the errands it is the budget of", planner.BUDGET_LEAST, f"{spread(small)}, p99 {pct(small, 99)}", len(small)))
    over = Counter(o["way"] for o in g.outings if o.get("spent", 0) > o.get("budget", 0) and o["result"] != "done")
    rows.append(("BUDGET_TIMES: errands that ran past it", planner.BUDGET_TIMES, f"{g.a_game(over.total())}: "
                 + (", ".join(f"{w} {n}" for w, n in over.most_common(5)) or "none"), over.total()))  # fmt: skip
    again: dict[bool, list[int]] = defaultdict(list)
    richer = []
    for of in _by_game(g.outings).values():
        failed: dict[tuple, dict] = {}
        for o in sorted(of, key=lambda o: o.get("turn", 0)):
            key = o["way"], tuple(o.get("spot") or ())
            if key in failed:
                before = failed.pop(key)
                again[o["result"] == "done"].append(o.get("turn", 0) - before["until"])
                richer.append(o.get("gold_out", 0) - before.get("gold_out", 0))
            if o["result"].startswith("failed"):
                failed[key] = o
    tries = sum(map(len, again.values()))
    if tries:
        rows.append(("ASIDE_TIMES, ASIDE_STEPS: turns till a failed way is tried again there", f"{planner.ASIDE_TIMES}, {planner.ASIDE_STEPS}",
                     f"done {len(again[True])}, after {spread(again[True])}; not done {len(again[False])}, after {spread(again[False])}", tries))  # fmt: skip
        rows.append(("ASIDE_GOLD: gold more by then", planner.ASIDE_GOLD, spread(richer), tries))
    for why, n in Counter(o["result"] for o in g.outings if o["result"].startswith("failed")).most_common(12):
        lost = sum(o.get("keys", 0) for o in g.outings if o["result"] == why)
        rows.append((why, "NO_HEADWAY" if "headway" in why else "-", f"{g.a_game(n)}, {g.a_game(lost)} in keys", n))
    return table("The planner and the hands", ("setting", "now", "measured", "n"), rows)


def dangers(g: Games) -> list[str]:
    """Blows outside fights, and what a chest brings."""
    rows: list[tuple] = []
    turns = sum(e["turn"] for e in g.rows["end"])
    blows: dict[str, list[int]] = defaultdict(list)
    for b in g.rows["blow"]:
        blows["a shot" if b["shooters"] and b["at"][0] in (SOSARIA, AMBROSIA) else b["said"] if "!" in (b["said"] or "") else "what no word tells"].append(sum(b["lost"]))
    for what, lost in sorted(blows.items(), key=lambda kv: -sum(kv[1]))[:10]:
        rows.append((f"HP lost to {what}", "STEPS_A_HIT_POINT" if what == "a shot" else "-", f"{spread(lost)}; {1000 * sum(lost) / max(1, turns):,.0f} a 1000 turns", len(lost)))
    for way in ("cast_open", "open_by_hand"):
        gold = [o.get("gold", 0) for o in g.of(way) if o["result"] == "done"]
        if gold:
            now, mean = TREE.ways[way].brings["gold"], statistics.mean(gold)
            rows.append((f"gold a chest brings: {way}", now, f"{mean:.0f} {off(now, mean, len(gold))}", len(gold)))
    staked = [o for o in g.outings if TREE.ways[o["way"]].stakes]
    if staked:
        rows.append(("LOST_IN_RAISINGS: last resorts taken", TREE.ways["hunt_hurt"].stakes,
                     f"{g.a_game(len(staked))}, died {per_1000(o.get('died') for o in staked)} in 1000", len(staked)))  # fmt: skip
    grounds: dict[tuple, list[dict]] = defaultdict(list)
    for o in g.of("hunt"):
        grounds[tuple(o["spot"])].append(o)
    for spot, of in sorted(grounds.items(), key=lambda kv: -len(kv[1])):
        keys = sum(o["keys"] for o in of)
        rows.append((f"the circuit at {spot[1:3]}", "-", f"{1000 * sum(o.get('gold', 0) for o in of) / keys:,.0f} gold and "
                     f"{1000 * sum(o.get('exp', 0) for o in of) / keys:,.0f} exp a 1000 keys, died {per_1000(o.get('died') for o in of)} in 1000", len(of)))  # fmt: skip
    looked = [o for o in g.of("explore", "explore_sea") if o["result"] == "done"]
    if looked:
        rows.append(("region: a part of Sosaria looked over", TREE.region, f"{spread([o['keys'] for o in looked])} keys", len(looked)))
    return table("Dangers, chests and grounds", ("setting", "now", "measured", "n"), rows)


def where(g: Games) -> list[str]:
    """Where the games' keys and turns went."""
    keys: Counter = Counter()
    times: Counter = Counter()
    for o in g.outings:
        keys[o["way"]] += o.get("keys", 0)
        times[o["way"]] += 1
    all_keys = max(1, keys.total())
    rows = [(w, f"{times[w] / max(1, g.n):.1f}", f"{n / max(1, g.n):,.0f}", f"{100 * n / all_keys:.1f}%") for w, n in keys.most_common(20)]
    visits = Counter(p["at"][0] for p in g.rows["place"])
    maps = [(f"into {MAP_ID_TO_LABEL.get(m, m)}", f"{n / max(1, g.n):.1f}", "-", "-") for m, n in visits.most_common(8)]
    return table("Where the keys went", ("errand", "times a game", "keys a game", "share"), rows + maps)


def report(g: Games, names: str) -> str:
    ends = Counter(e["end"] for e in g.rows["end"])
    won = [e["turn"] for e in g.rows["end"] if e["end"] == "reached"]
    text = [f"# {names}: {g.n} games, {ends['reached']} won, {ends['dead']} wiped" + (f"; turns to win {spread(won)}" if won else "")]
    if not g.outings:
        text += ["", "These games were written down before the outings were (or the old autoplay played them): "
                 "only what fights and deaths tell is here."]  # fmt: skip
    parts = [where, costs, travel, health, packs, gates, plans, dangers] if g.outings else [travel, health]
    return "\n".join(text + [line for part in parts for line in part(g)])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batches", type=Path, nargs="+", help="folders ap2_batch.py wrote")
    ap.add_argument("--seeds", type=ap2_batch.watch_ap2.watch_hands._seeds, help="only these, 0-49")
    ap.add_argument("--won", action="store_true", help="only the games that were won")
    args = ap.parse_args()
    games = Games(args.batches, args.seeds, args.won)
    if not games.n:
        sys.exit("no game that ended there")
    print(report(games, ", ".join(b.name for b in args.batches)))


if __name__ == "__main__":
    main()
