"""The levels in the head: what the party knows of each dungeon, square by
square. A square holds the game's own tile for what it is, or for what it
looks like until the game says more: a trap not yet sprung is bare floor
here, a fountain not yet drunk from a fountain of no kind. Only the eyes'
pictures are written down, by ``note``; no job writes here.
"""
from __future__ import annotations

from typing import Any

from py_exodus.assets import AssetManager
from py_exodus.constants import MapType
from py_exodus.entities.party import FOOD_TENTHS_PER_RATION
from py_exodus.hands.eyes import SOMETHING, Member, Sight
from py_exodus.world.chests import ROLLS, bomb_hits
from py_exodus.world.dungeon import (
    DOORWAY_TILES,
    GREMLINS_TAKE,
    LADDERS_DOWN,
    LADDERS_UP,
    ONCE_TILES,
    SAYS,
    drawn_as,
)
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonMap, DungeonTile

Square = tuple[int, int]
Place = tuple[int, int, int, int]  # dungeon, level from 0, x, y


class Levels:
    def __init__(self, assets: AssetManager) -> None:
        self._assets = assets
        #: What each square is when a visit begins; not in it: not known.
        self._tiles: dict[Place, DungeonTile] = {}
        #: What this visit has changed: a chest taken, a trap sprung, a
        #: chest a fight left.
        self._visit: dict[Place, DungeonTile] = {}
        self._plans: set[tuple[int, int]] = set()  # dungeon and level: its plan is known
        #: What a writing or the Time Lord said, by its square: the log from
        #: its first line to the next key.
        self.words: dict[Place, tuple[str, ...]] = {}
        self._marks: tuple[frozenset[str], ...] = ()  # each member's, at the last look

    def fill(self) -> None:
        """Walkthrough: every level is known, from the game's maps."""
        loader = MapLoader(self._assets)
        for map_id, land in self._assets.map_defs.items():
            if land.map_type != MapType.DUNGEON:
                continue
            for z, level in enumerate(loader.load_map(map_id).tiles):
                self._plans.add((map_id, z))
                self._tiles.update({(map_id, z, x, y): t for y, row in enumerate(level) for x, t in enumerate(row)})

    # --- learning --------------------------------------------------------------

    def enter(self) -> None:
        """A visit is new every time: chests, traps, gremlins, writings and
        the Time Lord are all back."""
        self._visit.clear()

    def note(self, sight: Sight) -> None:
        """What a picture taken in a dungeon tells."""
        level = sight.map_id, sight.level
        here = (*level, sight.x, sight.y)
        for at, name in sight.seen.items():
            self._see((*level, *at), _tile(name), drawn_as)
        if sight.underfoot:
            self._see(here, _tile(sight.underfoot), drawn_as, lambda tile: drawn_as(tile, underfoot=True))
        for at, name in sight.plan.items():
            if name != SOMETHING:
                self._see((*level, *at), _tile(name), lambda tile: tile)
        if sight.plan:
            self._plans.add(level)
        self._told(sight, here)
        if self.tile(*here) in ONCE_TILES:
            self._visit[here] = DungeonTile.NOTHING

    def _see(self, place: Place, shown: DungeonTile, *looks: Any) -> None:
        """``shown`` is there, unless what is known there looks like it. A
        chest that has come or gone is this visit's change; anything else
        is the square better known."""
        known = self.tile(*place)
        if known is not None and any(look(known) == shown for look in looks):
            return
        if {known, shown} == {DungeonTile.CHEST, DungeonTile.NOTHING}:
            self._visit[place] = shown
        else:
            self._tiles[place] = shown
            self._visit.pop(place, None)

    def _told(self, sight: Sight, here: Place) -> None:
        """What the square under the party turned out to be: by the line the
        game gave for it, and a rod by the Mark a member has got."""
        for i, line in enumerate(sight.said):
            # The first such line is the game's; what a writing says comes after.
            tile = next((t for t, text in SAYS.items() if line and f"{text} ".startswith(f"{line} ")), None)
            if tile:
                self._tiles[here] = tile
                if tile in (DungeonTile.MISTY_WRITINGS, DungeonTile.TIME_LORD):
                    self.words[here] = sight.said[i:]
                break
        marks = tuple(m.marks for m in sight.members)
        for before, now in zip(self._marks, marks):
            for mark in now - before:
                self._tiles[here] = DungeonTile[f"MARK_{mark.upper()}"]
        self._marks = marks

    # --- asking ----------------------------------------------------------------

    def tile(self, map_id: int, z: int, x: int, y: int) -> DungeonTile | None:
        """What is there now; None: not known. A level goes round at its edges."""
        place = map_id, z, x % DungeonMap.width, y % DungeonMap.height
        return self._visit.get(place, self._tiles.get(place))

    def may_step(self, map_id: int, z: int, x: int, y: int) -> bool:
        """Only a wall stops a step; a square not known is one."""
        return self.tile(map_id, z, x, y) not in (None, DungeonTile.WALL)

    def is_door(self, map_id: int, z: int, x: int, y: int) -> bool:
        """A door or a secret door: no turning on it."""
        return self.tile(map_id, z, x, y) in DOORWAY_TILES

    def ladder(self, map_id: int, z: int, x: int, y: int) -> str:
        """"up", "down", "updown", or "": where K and D lead from there."""
        tile = self.tile(map_id, z, x, y)
        return ("up" if tile in LADDERS_UP else "") + ("down" if tile in LADDERS_DOWN else "")

    def step_cost(self, map_id: int, z: int, x: int, y: int, members: tuple[Member, ...]) -> int:
        """What a step onto the square counts for, in steps: one, and what
        the party may expect to lose there. A trap: the bomb of that level,
        on average, by the chance that the first member does not dodge it,
        a step for a hit point. Gremlins: the food they take, by the chance
        that the member they pick lives, as the steps on Sosaria it would
        have fed the party."""
        tile = self.tile(map_id, z, x, y)
        if tile == DungeonTile.PIT_TRAP and members:
            hits = bomb_hits(z)
            return 1 + round(sum(hits) / len(hits) * max(0, ROLLS - members[0].disarm) / ROLLS)
        if tile == DungeonTile.GREMLINS and members:
            living = sum(m.alive for m in members)
            return 1 + GREMLINS_TAKE * FOOD_TENTHS_PER_RATION * living // len(members) ** 2
        return 1

    def way_out(self, map_id: int) -> tuple[Square, ...]:
        """The squares of the top level from which K leaves for Sosaria."""
        return tuple(
            (x, y) for y in range(DungeonMap.height) for x in range(DungeonMap.width)
            if "up" in self.ladder(map_id, 0, x, y)
        )  # fmt: skip

    def plan_known(self, map_id: int, z: int) -> bool:
        """The level's layout is known whole: from the maps, or from a gem."""
        return (map_id, z) in self._plans


def _tile(name: str) -> DungeonTile:
    """The game's tile for the eyes' name of it."""
    return DungeonTile[name.upper()]
