"""Hunting grounds on Sosaria: the land near a town that no pirate's shot can
reach, as the cloth map shows it. These are facts of the world, as the map
is: nobody here decides anything about them.

A shot flies ``SHOT_RANGE`` squares (world/shots.py) along a row, a column or a diagonal. A pirate
keeps to the water, so land with no water within a shot's flight on any line
is out of every pirate's reach (a dragon, which shoots from land, the
planner meets as a shooter).
"""
from __future__ import annotations

from functools import cache
from typing import Protocol

from py_exodus.constants import SIZE, SOSARIA, Transport
from py_exodus.world.shots import SHOT_RANGE

Square = tuple[int, int]

RANGE = 8  # steps from a town's gate: near enough to duck in
LINK = 2 * RANGE  # two towns whose ranges meet share their ground
#: The round of the hunting ground: its edge north, east, south and west of
#: the towns' middle, ``RIM`` steps deep.
LEGS = ((0, -1), (1, 0), (0, 1), (-1, 0))
RIM = 2


class Land(Protocol):
    """What is known of a map, square by square."""

    def tile(self, map_id: int, x: int, y: int) -> str | None: ...

    def open_to(self, map_id: int, x: int, y: int, craft: Transport) -> bool: ...

    def takes_away(self, map_id: int, x: int, y: int) -> bool: ...


def ashore(land: Land, square: Square) -> bool:
    """No water on any line within a shot's flight: out of every pirate's
    reach, wherever one comes. A square not known may be water."""
    return all(
        land.tile(SOSARIA, square[0] + k * sx, square[1] + k * sy) not in (None, "water")
        for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy for k in range(1, SHOT_RANGE + 1)
    )  # fmt: skip


def gates(spot: Square, places: tuple[Square, ...]) -> tuple[Square, ...]:
    """The spot, and the gates among ``places`` of the towns that share its
    ground."""
    near = {place for place in places if 0 < steps(spot, place) <= LINK}
    return spot, *sorted(near)


def ground(land: Land, gates: tuple[Square, ...]) -> list[Square]:
    """The land in range of the gates out of every pirate's reach."""
    return sorted(
        at for at in in_range(gates)
        if land.open_to(SOSARIA, *at, Transport.FOOT) and not land.takes_away(SOSARIA, *at) and ashore(land, at)
    )  # fmt: skip


def legs(gates: tuple[Square, ...], ground: set[Square]) -> list[set[Square]]:
    """The ground's edge on each side of the towns' middle."""
    offsets = [offset(gates[0], gate) for gate in gates]
    middle = tuple((p + round(sum(d) / len(gates))) % SIZE for p, d in zip(gates[0], zip(*offsets)))
    sides = []
    for ux, uy in LEGS:
        side = {
            at: steps(middle, at) for at in ground
            if (d := offset(middle, at)) and d[0] * ux + d[1] * uy >= max(abs(d[0] * uy), abs(d[1] * ux))
        }  # fmt: skip
        far = max(side.values(), default=0)
        sides.append({at for at, n in side.items() if n >= far - RIM})
    return sides


def offset(a: Square, b: Square) -> Square:
    """From ``a`` to ``b`` the short way, on Sosaria, which goes round."""
    return ((b[0] - a[0] + SIZE // 2) % SIZE - SIZE // 2, (b[1] - a[1] + SIZE // 2) % SIZE - SIZE // 2)


def steps(a: Square, b: Square) -> int:
    """Between two squares of Sosaria, as if nothing were in the way."""
    return sum(map(abs, offset(a, b)))


@cache
def in_range(gates: tuple[Square, ...]) -> frozenset[Square]:
    return frozenset(
        ((gx + dx) % SIZE, (gy + dy) % SIZE)
        for gx, gy in gates for dx in range(-RANGE, RANGE + 1) for dy in range(-RANGE, RANGE + 1)
        if abs(dx) + abs(dy) <= RANGE
    )  # fmt: skip


@cache
def edge(gates: tuple[Square, ...]) -> frozenset[Square]:
    """The squares just out of range."""
    far = RANGE + 1
    ring = {
        ((gx + dx) % SIZE, (gy + dy) % SIZE)
        for gx, gy in gates for dx in range(-far, far + 1) for dy in (abs(dx) - far, far - abs(dx))
    }  # fmt: skip
    return frozenset(ring - in_range(gates))
