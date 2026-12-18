"""What things cost, in steps, for the planner.

All of it is data (``assets/data/quest_costs.json``, measured from recorded
games by ``scripts/quest_costs.py``). This file only reads it. A ``level`` is
the second-lowest living member's; the bands are 1-4, 5-9, 10-17 and 18-25.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from py_exodus.assets import AssetManager
from py_exodus.quest.view import Spot

SOSARIA = 0
#: Sosaria wraps at its edges: 64 squares each way.
SIZE = 64
DEFAULT_PATH = AssetManager().resolve_path("data", "quest_costs.json")


@dataclass(frozen=True)
class Costs:
    uppers: tuple[int, ...]  # the highest level of each band
    do_: dict[str, tuple[int, ...]]  # key -> steps of an outing, by band
    outcomes: dict[str, tuple[dict[str, int], ...]]
    rates: tuple[int, ...]  # gold per 1000 steps, by band
    prices: dict[str, int]
    gates: dict[int, tuple[int, int, bool]]  # map -> (x, y, by sea)
    sea: int  # added to a trip to or from a place by sea
    per_level: int  # added for each dungeon level

    def _band(self, level: int) -> int:
        return next((i for i, top in enumerate(self.uppers) if level <= top), len(self.uppers) - 1)

    def do(self, key: str, level: int) -> int:
        """Steps one outing of ``key`` takes a party at ``level``."""
        return self.do_[key][self._band(level)]

    def outcome(self, key: str, level: int) -> dict[str, int]:
        """What it does to the party, as a median: ``gold``, ``food`` (all
        members) and ``hp`` (all members) changed, ``exp`` a member gains, and of 1000 outings how
        many left someone newly ``poisoned`` or ``died``; ``healed`` is what
        it brings a party that is there to be healed, in hundredths of a
        member's HP summed over the members. ``fight`` and
        ``search_dungeon`` carry their own ``exp``: do not add it to that of
        the raid they happened in."""
        return dict(self.outcomes[key][self._band(level)])

    def gold_steps(self, gold: int, level: int) -> int:
        """Steps to earn ``gold``, at the best a raid or a hunt pays there."""
        return math.ceil(max(0, gold) * 1000 / self.rates[self._band(level)])

    def price(self, item: str) -> int:
        """Gold for one: food, torch, key, gem, powder, dagger, cloth;
        cure, heal, raise and ashes at the healer's."""
        return self.prices[item]

    def gate(self, spot: Spot) -> tuple[int, int]:
        """Where the spot's map opens on Sosaria; a Sosaria spot is its own."""
        if spot.map_id == SOSARIA:
            return (spot.x, spot.y)
        x, y, _sea = self.gates[spot.map_id]
        return (x, y)

    def travel(self, a: Spot, b: Spot) -> int:
        """Steps between two spots: inside one map the walk and the dungeon
        levels between; otherwise the wrapped distance between their gates,
        plus the sea surcharge if either place is reached only by ship or
        moongate, plus the levels down to each. A place's gate square on
        Sosaria is reached as the place is; from it to the place is no trip."""
        if a.map_id == b.map_id != SOSARIA:
            return abs(a.x - b.x) + abs(a.y - b.y) + self.per_level * abs(a.z - b.z)
        steps = _wrapped(Spot(SOSARIA, *self.gate(a)), Spot(SOSARIA, *self.gate(b)))
        by_sea = self.gate(a) != self.gate(b) and (self._by_sea(a) or self._by_sea(b))
        return steps + (self.sea if by_sea else 0) + self.per_level * (a.z + b.z)

    def _by_sea(self, spot: Spot) -> bool:
        if spot.map_id != SOSARIA:
            return self.gates[spot.map_id][2]
        return any(sea and (x, y) == spot[1:3] for x, y, sea in self.gates.values())


def _wrapped(a: Spot, b: Spot) -> int:
    return sum(min(abs(i - j), SIZE - abs(i - j)) for i, j in ((a.x, b.x), (a.y, b.y)))


def load(path: Path | None = None) -> Costs:
    data: dict[str, Any] = json.loads((path or DEFAULT_PATH).read_text(encoding="utf-8"))
    bands = data["bands"]
    return Costs(
        uppers=tuple(int(b.split("-")[1]) for b in bands),
        do_={k: tuple(rows[b]["steps"] for b in bands) for k, rows in data["do"].items()},
        outcomes={k: tuple(rows[b] for b in bands) for k, rows in data["outcome"].items()},
        rates=tuple(data["gold_per_1000_steps"][b] for b in bands),
        prices=dict(data["prices"]),
        gates={int(m): (g["x"], g["y"], g["sea"]) for m, g in data["gates"].items()},
        sea=data["travel"]["sea"],
        per_level=data["travel"]["level"],
    )
