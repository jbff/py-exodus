"""Hunting grounds on Sosaria: the land near a town that no pirate's shot can
reach, as the cloth map shows it, and the round that links them, from town
to town across the land the party can walk. These are facts of the world, as
the map is: nobody here decides anything about them.

A shot flies ``SHOT_RANGE`` squares (world/shots.py) along a row, a column or a diagonal. A pirate
keeps to the water, so land with no water within a shot's flight on any line
is out of every pirate's reach (dragons, which shoot from land, are prey).
"""
from __future__ import annotations

from collections.abc import Set
from typing import Protocol

from py_exodus.constants import SIZE, SOSARIA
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

    def takes_away(self, map_id: int, x: int, y: int) -> bool: ...

    def walks(self, map_id: int, start: set[Square]) -> set[Square]: ...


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


def landmass(land: Land, spot: Square) -> frozenset[Square]:
    """Every square of Sosaria that can be walked to from ``spot``."""
    return frozenset(land.walks(SOSARIA, {spot}))


def shore(land: Land, mass: frozenset[Square]) -> list[Square]:
    """The land of ``mass`` a pirate may reach."""
    return sorted(at for at in mass if not ashore(land, at))


def ground(gates: tuple[Square, ...], dry: set[Square], mass: frozenset[Square]) -> set[Square]:
    """The gates' ground: the land of ``dry`` within ``RANGE`` steps of one
    of them, walked over ``mass``, never counted across water."""
    return _walked(set(gates), mass, RANGE) & dry


def round_(
    land: Land, spot: Square, places: tuple[Square, ...], wet: list[Square] | None = None
) -> list[list[Square]]:
    """The hunting round from ``spot``, a leg after another: the edge of its
    own ground on each side, then of the ground of each town of ``places``
    that can be walked to from it with no step in a pirate's reach, from town
    to town, the nearest next. A ground is the land out of every pirate's
    reach within ``RANGE`` steps' walk of the gates that share it. A round of
    fewer than two squares can't be walked: there is none, as for a town on
    an islet or a shore with no such land.

    Every monster walks straight at the party and stops at the first water
    or mountains; the round across the land comes by where they stand.
    ``wet`` is the landmass's shore, if the caller has it."""
    mass = landmass(land, spot)
    wet = shore(land, mass) if wet is None else wet
    dry = {at for at in mass - set(wet) if not land.takes_away(SOSARIA, *at)}
    towns, left = [spot], {place for place in places if place in mass} - {spot}
    while left:
        towns.append(min(sorted(left), key=lambda place: steps(towns[-1], place)))
        left.remove(towns[-1])
    inland = _walked(ground(gates(spot, tuple(towns)), dry, mass), dry)
    grounds, round_ = [], []
    for town in towns:
        shared = gates(town, tuple(towns))
        if set(shared) not in grounds:  # towns that share a ground are one stop
            grounds.append(set(shared))
            round_ += [sorted(leg) for leg in legs(shared, ground(shared, dry, mass) & inland) if leg]
    return round_ if len(set().union(*round_)) > 1 else []


def _walked(start: set[Square], over: Set[Square], far: int = SIZE * SIZE) -> set[Square]:
    """The squares of ``over`` within ``far`` steps' walk on it from ``start``."""
    walked, edge = set(start), set(start)
    for _ in range(far):
        edge = {
            to for x, y in edge for dx, dy in LEGS
            if (to := ((x + dx) % SIZE, (y + dy) % SIZE)) in over and to not in walked
        }  # fmt: skip
        if not edge:
            break
        walked |= edge
    return walked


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
