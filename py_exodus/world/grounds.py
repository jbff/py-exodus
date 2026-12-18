"""Hunting grounds on Sosaria: the land near a town that no pirate's shot can
reach, as the cloth map shows it. These are facts of the world, as the map
is: nobody here decides anything about them.

A shot flies ``REACH`` squares along a row, a column or a diagonal. A pirate
keeps to the water, so land with no water within a shot's flight on any line
is out of every pirate's reach (dragons, which shoot from land, are prey).
"""
from __future__ import annotations

from functools import cache
from typing import Protocol

from py_exodus.assets import AssetManager, TileDef
from py_exodus.constants import Transport
from py_exodus.world.loader import load_map
from py_exodus.world.map import SIZE, SOSARIA
from py_exodus.world.tile_effects import lets_in

Square = tuple[int, int]

REACH = 3  # squares a shot flies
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


class Sosaria:
    """The whole land, as the cloth map shows it. Where the hands' chart knows
    Sosaria, it knows the same."""

    def __init__(self, assets: AssetManager) -> None:
        self._tiles = load_map(SOSARIA, assets).tiles

    def _at(self, x: int, y: int) -> TileDef:
        return self._tiles[(y % SIZE) * SIZE + x % SIZE]

    def tile(self, map_id: int, x: int, y: int) -> str | None:
        return self._at(x, y).name

    def open_to(self, map_id: int, x: int, y: int, craft: Transport) -> bool:
        return lets_in(self._at(x, y), craft)

    def takes_away(self, map_id: int, x: int, y: int) -> bool:
        return self._at(x, y).throws


def ashore(land: Land, square: Square) -> bool:
    """No water on any line within a shot's flight: out of every pirate's
    reach, wherever one comes. A square not known may be water."""
    return all(
        land.tile(SOSARIA, square[0] + k * sx, square[1] + k * sy) not in (None, "water")
        for sx in (-1, 0, 1) for sy in (-1, 0, 1) if sx or sy for k in range(1, REACH + 1)
    )  # fmt: skip


def gates(spot: Square, places: tuple[Square, ...]) -> tuple[Square, ...]:
    """The spot, and the gates among ``places`` of the towns that share its
    ground: those whose ranges meet its own, or those of one that does."""
    near, edge = {spot}, [spot]
    while edge:
        at = edge.pop()
        new = {place for place in places if place not in near and steps(at, place) <= LINK}
        near |= new
        edge += new
    return spot, *sorted(near - {spot})


def spots(land: Land, towns: tuple[Square, ...]) -> list[Square]:
    """A hunting ground's spot for each ground there is land on: the first of
    its towns, in the order given. Towns that share one have one."""
    found, shared = [], set()
    for town in towns:
        if town not in shared:
            near = gates(town, towns)
            shared |= set(near)
            if ground(land, near):
                found.append(town)
    return found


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
