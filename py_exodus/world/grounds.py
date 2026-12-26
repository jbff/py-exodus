"""Hunting on Sosaria: the circuits a hunt walks, and the land a pirate's
shot can reach, as the cloth map shows it. These are facts of the world, as
the map is: nobody here decides anything about them.

Every monster walks straight at the party and stops at the first water or
mountains, and the game keeps it until it dies. A circuit is a closed walk
by the squares where they stop; a hunt walks the one nearest to it. The
circuits are data
(assets/data/hunting_circuits.json), chosen with examples/monster_heat.py.

A shot flies ``SHOT_RANGE`` squares (world/shots.py) along a row, a column or a diagonal. A pirate
keeps to the water, so land with no water within a shot's flight on any line
is out of every pirate's reach (dragons, which shoot from land, are prey).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from typing import Protocol

from py_exodus.assets import AssetManager
from py_exodus.constants import SOSARIA, sosaria_steps
from py_exodus.world.shots import SHOT_RANGE

Square = tuple[int, int]


@dataclass(frozen=True)
class Circuit:
    name: str
    towns: tuple[str, ...]  # near it
    why: str
    waypoints: tuple[Square, ...]  # walked one to the next, and round again
    kind: str = "ground"  # the kind of its spot in the book: "coast" is for a party that looks for a ship

    @property
    def start(self) -> Square:
        """Its first waypoint: where it is."""
        return self.waypoints[0]


@cache
def circuits() -> tuple[Circuit, ...]:
    """Every circuit, the default first."""
    path = AssetManager().resolve_path("data", "hunting_circuits.json")
    rows = json.loads(path.read_text(encoding="utf-8"))["circuits"]
    return tuple(
        Circuit(r["name"], tuple(r["towns"]), r["why"], tuple((x, y) for x, y in r["waypoints"]), r.get("kind", "ground"))
        for r in rows
    )


#: Where to look for the whirlpool: down the west edge and along the south
#: edge of the sea, where it drifts longest (measured with the drift on two
#: million moves), with a look into the west bay, where the rim's sight never
#: reaches and it hides a seventh of the time (400 searches in the game: the
#: 90th percentile 930 turns without it, 544 with). Not a hunting circuit:
#: nobody picks it by a town.
WHIRLPOOL_LOOP = Circuit(
    "whirlpool", (), "the rim of the sea",
    ((2, 10), (2, 24), (2, 38), (20, 46), (2, 52), (2, 62), (20, 62), (38, 62), (56, 62)),
)  # fmt: skip


def circuit(spot: Square) -> Circuit:
    """The circuit that begins at ``spot``; for any other spot, the hunting
    ground that begins nearest to it."""
    near = [c for c in circuits() if c.kind == "ground" or c.start == spot]
    return min(near, key=lambda c: sosaria_steps(spot, c.start))


class Land(Protocol):
    """What is known of a map, square by square."""

    def tile(self, map_id: int, x: int, y: int) -> str | None: ...

    def takes_away(self, map_id: int, x: int, y: int) -> bool: ...

    def walks(self, map_id: int, start: set[Square]) -> set[Square]: ...


def ashore(land: Land, square: Square) -> bool:
    """No water on any line within a shot's flight: out of every pirate's
    reach, wherever one comes. A square not known may be water."""
    return all(
        land.tile(SOSARIA, square[0] + k * sx, square[1] + k * sy) not in (None, "water")
        for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy for k in range(1, SHOT_RANGE + 1)
    )  # fmt: skip


def landmass(land: Land, spot: Square) -> frozenset[Square]:
    """Every square of Sosaria that can be walked to from ``spot``."""
    return frozenset(land.walks(SOSARIA, {spot}))


def shore(land: Land, mass: frozenset[Square]) -> list[Square]:
    """The land of ``mass`` a pirate may reach."""
    return sorted(at for at in mass if not ashore(land, at))


def gates(land: Land, mass: frozenset[Square]) -> list[Square]:
    """The squares of ``mass`` a step onto which ends somewhere else."""
    return sorted(at for at in mass if land.takes_away(SOSARIA, *at))
