"""The levels in the head: what the party knows of each dungeon, square by
square. A square holds the game's own tile for what it is, or for what it
looks like until the game says more: a trap not yet sprung is bare floor
here, a fountain not yet drunk from a fountain of no kind; on a level with
a writing that says not to drink, once it is read, a poisoned one: the party
believes what it reads (user, 2026-12-28), and what it has tasted before that. Only the eyes'
pictures are written down, by ``note``; no job writes here.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Iterator
from copy import copy
from itertools import product
from typing import Any

from py_exodus.assets import AssetManager
from py_exodus.constants import Direction, MapType
from py_exodus.entities import risk
from py_exodus.entities.character import MARK_SLOTS
from py_exodus.entities.party import AGE_EVERY_OFF_SOSARIA, FOOD_TENTHS_PER_RATION
from py_exodus.hands.eyes import SOMETHING, Member, Sight
from py_exodus.lots import Lots
from py_exodus.quest.book import Book
from py_exodus.world.chests import bomb_hits
from py_exodus.world.dungeon import (
    DOORWAY_TILES,
    GREMLINS_TAKE,
    LADDERS_DOWN,
    LEFT_A_MARK,
    LADDERS_UP,
    MARK_TILES,
    NO_LADDER,
    NO_STEP,
    ONCE_TILES,
    SAYS,
    drawn_as,
)
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonMap, DungeonTile

Square = tuple[int, int]
Place = tuple[int, int, int, int]  # dungeon, level from 0, x, y
#: The keys that step, each with its way by the facing; and those that take
#: a ladder, each with the ladder it wants.
STEP_KEYS = {"up": 1, "down": -1}
LADDER_KEYS = {"k": "up", "d": "down"}
_FACINGS = tuple(way.name.lower() for way in Direction)
#: The squares a route prices above a step (``step_cost``): a trap, gremlins.
DANGERS = (DungeonTile.PIT_TRAP, DungeonTile.GREMLINS)
_LADDERS = {"": DungeonTile.NOTHING, "up": DungeonTile.LADDER_UP, "down": DungeonTile.LADDER_DOWN}
#: What there is to find below ground, once it is known what it is: a rod by
#: its Mark, a fountain by its kind, and the Time Lord.
FOUND = frozenset(
    t for t in DungeonTile
    if t.name.startswith("MARK_") or t.name.startswith("FOUNTAIN_") and t != DungeonTile.FOUNTAIN_UNTYPED
) | {DungeonTile.TIME_LORD}  # fmt: skip


class Tables:
    """What is worked out of the levels, and kept while they stay as they
    are: ``Levels._changed`` drops what hangs on a square that may be another."""

    def __init__(self) -> None:
        #: What each place leads to, for the ways below ground (below.py), by
        #: the dungeon and what else it hangs on.
        self.led: dict[tuple[int, *tuple[Hashable, ...]], dict[tuple[int, int, int, str], Any]] = {}
        self.known: dict[int, tuple[tuple[tuple[int, int, int], DungeonTile], ...]] = {}  # ``Levels.known``


class Levels:
    def __init__(self, assets: AssetManager, lots: Lots | None = None) -> None:
        self._assets = assets
        self.lots = lots or Lots()  # the Chart's
        #: What each square is when a visit begins; not in it: not known.
        self._tiles: dict[Place, DungeonTile] = {}
        #: What this visit has changed: a chest taken, a trap sprung, a
        #: chest a fight left.
        self._visit: dict[Place, DungeonTile] = {}
        self.tables, self._anew = Tables(), Tables()  # of the levels as they are now, and as ``anew`` has them
        self._plans: set[tuple[int, int]] = set()  # dungeon and level: its plan is known
        self.changes = 0  # how often what a visit begins with has been known better
        self.changes_in: Counter[int] = Counter()  # and that of each dungeon
        #: By dungeon, ``way_out``'s squares, and how often the levels had changed then.
        self._ways_out: dict[int, tuple[int, tuple[Square, ...]]] = {}
        #: What a writing or the Time Lord said, by its square: the log from
        #: its first line to the next key.
        self.words: dict[Place, tuple[str, ...]] = {}
        self._marks: tuple[frozenset[str], ...] = ()  # each member's, at the last look
        #: By a rod's square, the Marks it can be one of, where a touch has
        #: told that much and no more.
        self._rods: dict[Place, frozenset[str]] = {}

    def fill(self) -> None:
        """Walkthrough: every level is known, from the game's maps."""
        loader = MapLoader(self._assets)
        for map_id in filter(self.holds, self._assets.map_defs):
            for z, level in enumerate(loader.load_map(map_id).tiles):
                self._plans.add((map_id, z))
                self.changes_in[map_id] += 1
                self._tiles.update({(map_id, z, x, y): t for y, row in enumerate(level) for x, t in enumerate(row)})
        self.changes += 1
        self.tables, self._anew = Tables(), Tables()

    def holds(self, map_id: int) -> bool:
        """The map is a dungeon's."""
        land = self._assets.map_defs.get(map_id)
        return land is not None and land.map_type == MapType.DUNGEON

    # --- learning --------------------------------------------------------------

    def enter(self) -> None:
        """A visit is new every time: chests, traps, gremlins, writings and
        the Time Lord are all back."""
        self._visit.clear()
        self.tables = Tables()
        self._marks = ()  # the party may be another by now

    def anew(self) -> Levels:
        """The levels as the next visit finds them, whatever this one
        changed. For reading only: it shares what is known (the tiles, the
        plans, the words, the rods) with these levels, and a note written on it
        would be written on both."""
        fresh = copy(self)
        fresh._visit, fresh.tables = {}, self._anew
        return fresh

    def _warned(self, map_id: int, z: int) -> bool:
        """A writing read on the level says not to drink."""
        return any(at[:2] == (map_id, z) and Book.DRINK_SAID in " ".join(said).upper() for at, said in self.words.items())

    def _learn(self, place: Place, tile: DungeonTile) -> None:
        if tile == DungeonTile.FOUNTAIN_UNTYPED and self._warned(*place[:2]):
            tile = DungeonTile.FOUNTAIN_POISON
        new = self._tiles.get(place) != tile
        self.changes += new
        self.changes_in[place[0]] += new
        self._tiles[place] = tile
        self._changed(place)

    def _changed(self, place: Place) -> None:
        """The square may be another now: what it leads to, and what leads
        onto it, is worked out again when it is next asked for."""
        map_id, z, x, y = place
        near = [self._on(map_id, z, x + dx, y + dy)[2:] for dx, dy in ((0, 0), (0, -1), (-1, 0), (1, 0), (0, 1))]
        for tables in (self.tables, self._anew):
            tables.known.pop(map_id, None)
            for led in (led for asked, led in tables.led.items() if asked[0] == map_id):
                for at, facing in product(near, _FACINGS):
                    led.pop((*at, z, facing), None)

    def note(self, sight: Sight, key: str = "") -> None:
        """What a picture taken in a dungeon tells; ``key`` is the one that
        brought what the log said."""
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
        self._told(sight, here, key)
        if self.tile(*here) in ONCE_TILES:
            self._visit[here] = DungeonTile.NOTHING
            self._changed(here)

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
            self._learn(place, shown)
            self._visit.pop(place, None)
        self._changed(place)

    def _told(self, sight: Sight, here: Place, key: str) -> None:
        """What the square under the party turned out to be: by the line the
        game gave for it, and a rod by the Mark a member has got; one that
        gave none is one of those its toucher had. And a map
        that was wrong: a step the game refused was into a wall, a K or a D
        it refused had no such ladder."""
        for i, line in enumerate(sight.said):
            if line == NO_STEP and key in STEP_KEYS:
                way, by = Direction[sight.facing.upper()], STEP_KEYS[key]
                self._learn(self._on(here[0], here[1], here[2] + by * way.dx, here[3] + by * way.dy), DungeonTile.WALL)
            if line == NO_LADDER and LADDER_KEYS.get(key, "none") in self.ladder(*here):
                self._learn(here, _LADDERS[self.ladder(*here).replace(LADDER_KEYS[key], "")])
            # The first such line is the game's; what a writing says comes
            # after, and is never taken for a line of the game's.
            tile = next((t for t, text in SAYS.items() if _says(sight.said[i:], text)), None)
            if tile:
                self._learn(here, tile)
                if tile in (DungeonTile.MISTY_WRITINGS, DungeonTile.TIME_LORD):
                    self.words[here] = sight.said[i:]
                    for at in [at for at, t in self._tiles.items() if at[:2] == here[:2] and t == DungeonTile.FOUNTAIN_UNTYPED]:
                        self._learn(at, DungeonTile.FOUNTAIN_UNTYPED)  # a poisoned one, if that is what it says
                break
        marks = tuple(m.marks for m in sight.members)
        new = {mark for before, now in zip(self._marks, marks) for mark in now - before}
        # A rod that gave nobody a new Mark gave one the member who touched it
        # (the key that answered) had: once that leaves only one, it is known.
        had = marks[int(key) - 1] if key.isdigit() and 0 < int(key) <= len(marks) else frozenset()
        rod = self.tile(*here) == DungeonTile.MARK and LEFT_A_MARK in " ".join(sight.said)
        can = self.may_be(here) & had if rod and self._marks and not new else frozenset()
        if len(can) == 1:
            new = can
        elif can and can != self.may_be(here):
            self._rods[here] = can
            self.changes += 1
        for mark in new:
            self._learn(here, DungeonTile[f"MARK_{mark.upper()}"])
        self._marks = marks

    # --- asking ----------------------------------------------------------------

    def tile(self, map_id: int, z: int, x: int, y: int) -> DungeonTile | None:
        """What is there now; None: not known. A level goes round at its edges."""
        place = self._on(map_id, z, x, y)
        return self._visit.get(place, self._tiles.get(place))

    def known(self, map_id: int) -> tuple[tuple[tuple[int, int, int], DungeonTile], ...]:
        """Each square of the dungeon that is known (x, y, level), the top
        level first, and what is there now."""
        if map_id not in self.tables.known:
            squares = product(range(DungeonMap.levels), range(DungeonMap.height), range(DungeonMap.width))
            tiles = (((x, y, z), self.tile(map_id, z, x, y)) for z, y, x in squares)
            self.tables.known[map_id] = tuple((at, tile) for at, tile in tiles if tile is not None)
        return self.tables.known[map_id]

    def may_be(self, rod: Place) -> frozenset[str]:
        """The Marks a rod can be one of: its own, once that is known; until
        then any, or those a touch has left."""
        tile = self.tile(*rod)
        if tile in MARK_TILES and tile != DungeonTile.MARK:
            return frozenset({tile.name.removeprefix("MARK_").lower()})
        return self._rods.get(rod, frozenset(MARK_SLOTS))

    @staticmethod
    def _on(map_id: int, z: int, x: int, y: int) -> Place:
        return map_id, z, x % DungeonMap.width, y % DungeonMap.height

    def windy(self, map_id: int, z: int, x: int, y: int) -> bool:
        """A strange wind: no light lasts the turn there."""
        return self.tile(map_id, z, x, y) == DungeonTile.WIND_TRAP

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
        """What a step onto the square counts for, in dungeon turns (a key
        is a turn): one, and what the party may expect to lose there. A
        trap: the bomb of that level, on average, from each living member,
        by the chance that the first member does not dodge it
        (risk.undodged), as steps (risk.STEPS_A_HIT_POINT). Gremlins: the
        food they take, by the chance that the member they pick lives, as
        the dungeon turns it would have fed the living (the dead eat
        nothing), who eat there only every ``AGE_EVERY_OFF_SOSARIA``th
        turn: the same however many live."""
        tile = self.tile(map_id, z, x, y)
        living = sum(m.alive for m in members)
        if tile == DungeonTile.PIT_TRAP and members:
            hits = bomb_hits(z)
            lost = sum(hits) / len(hits) * living * risk.undodged(members[0].disarm)
            return 1 + round(lost * risk.STEPS_A_HIT_POINT)
        if tile == DungeonTile.GREMLINS and living:
            return 1 + GREMLINS_TAKE * FOOD_TENTHS_PER_RATION * AGE_EVERY_OFF_SOSARIA // len(members)
        return 1

    def way_out(self, map_id: int) -> tuple[Square, ...]:
        """The squares of the top level from which K leaves for Sosaria. A
        visit changes no ladder: they stay till the levels are better known."""
        if self._ways_out.get(map_id, (None,))[0] != self.changes:
            squares = product(range(DungeonMap.height), range(DungeonMap.width))
            found = tuple((x, y) for y, x in squares if "up" in self.ladder(map_id, 0, x, y))
            self._ways_out[map_id] = self.changes, found
        return self._ways_out[map_id][1]

    def found(self) -> Iterator[tuple[Place, DungeonTile]]:
        """Of what a visit begins with: every rod whose Mark is known, every
        fountain whose kind is, and the Time Lord."""
        return ((place, tile) for place, tile in self._tiles.items() if tile in FOUND)

    def plan_known(self, map_id: int, z: int) -> bool:
        """The level's layout is known whole: from the maps, or from a gem."""
        return (map_id, z) in self._plans

    # --- keeping ---------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """What a visit begins with, by the tiles' names; the plans known; the
        words heard. Not what this visit changed, nor the Marks at the last
        look: a game loaded looks at the dungeon as on arriving. A game saved
        before a touch was noted has no "rods": each can still be any."""
        return {
            "tiles": [[*place, tile.name] for place, tile in sorted(self._tiles.items())],
            "plans": sorted(map(list, self._plans)),
            "words": [[*place, list(said)] for place, said in sorted(self.words.items())],
            "rods": [[*place, sorted(can)] for place, can in sorted(self._rods.items())],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], assets: AssetManager, lots: Lots | None = None) -> Levels:
        levels = cls(assets, lots)
        levels._tiles = {(m, z, x, y): DungeonTile[name] for m, z, x, y, name in data["tiles"]}
        levels._plans = {(m, z) for m, z in data["plans"]}
        levels.words = {(m, z, x, y): tuple(said) for m, z, x, y, said in data["words"]}
        levels._rods = {(m, z, x, y): frozenset(can) for m, z, x, y, can in data.get("rods", ())}
        return levels


def _says(lines: tuple[str, ...], text: str) -> bool:
    """Whether the log's ``lines`` begin with ``text``, whole line by whole
    line: a long one is broken over several, where the game breaks it or
    where the log does."""
    want, words = text.split(), []
    for line in lines:
        words += line.split()
        if len(words) >= len(want):
            return words == want
    return False


def _tile(name: str) -> DungeonTile:
    """The game's tile for the eyes' name of it."""
    return DungeonTile[name.upper()]
