"""The map in the head: the land the party knows, square by square. Only what
stays put is on it, so no people, monsters or moongates, and a dropped chest
only on a square never seen without it.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Hashable, Iterable, Set
from functools import cache, lru_cache
from typing import Any

from py_exodus.assets import AssetManager, TileDef
from py_exodus.constants import EVOCARE_ROWS, SIZE, SOSARIA, Transport
from py_exodus.hands.eyes import Sight
from py_exodus.hands.levels import Levels
from py_exodus.lots import Lots
from py_exodus.screens.overworld import SNAKE_NORTH, SNAKE_SOUTH
from py_exodus.world.chests import floor_tile
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import GameMap
from py_exodus.world.tile_effects import lets_in

Square = tuple[int, int]
#: The four squares a step leads to, and all around with the middle.
BESIDE = ((0, -1), (-1, 0), (1, 0), (0, 1))
AROUND = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1))


@cache
def nexts(goes_round: bool, steps: tuple[Square, ...] = BESIDE) -> dict[Square, tuple[Square, ...]]:
    """By each square of a map, where ``steps`` from it lead: on a map that
    does not go round some are off it."""

    def to(x: int, y: int) -> Square:
        return (x % SIZE, y % SIZE) if goes_round else (x, y)

    return {(x, y): tuple(to(x + dx, y + dy) for dx, dy in steps) for y in range(SIZE) for x in range(SIZE)}


#: The squares of a map that does not go round, and those just off it.
_WITH_EDGE = tuple((x, y) for y in range(-1, SIZE + 1) for x in range(-1, SIZE + 1))


class Chart:
    def __init__(self, assets: AssetManager | None = None, lots: Lots | None = None) -> None:
        self._loader = MapLoader(assets or AssetManager())
        self._assets = self._loader.asset_mgr
        #: By map, the tile on each square, row after row; None: not known.
        self._lands: dict[int, list[str | None]] = {}
        self._asked: dict[int, tuple[str | None, ...]] = {}  # the same as ``land`` gives it, till a square changes
        self._exits: dict[int, tuple[Square, ...]] = {}
        #: By map and name, the tables made of it (``table``), each with what
        #: it says of a square.
        self._tables: dict[int, dict[Hashable, tuple[dict[Square, Any], Callable[[Square], Any]]]] = {}
        self._round: dict[int, bool] = {}  # ``wraps``
        self._gates: dict[Square, int] = {}  # ``_ways_in``
        #: How often a square has become known, or known as something else:
        #: a table made from the chart is stale once it has moved. A chart
        #: given its squares whole (``full``, ``from_dict``) begins at 0.
        self.changes = 0
        self.lots = lots or Lots()  # what settles a tie, for all who ask the chart
        self.levels = Levels(self._assets, self.lots)  # the dungeons

    @classmethod
    def full(cls, assets: AssetManager | None = None) -> Chart:
        """Walkthrough: everything is known."""
        chart = cls(assets)
        for map_id in chart._assets.map_defs:
            if chart._holds(map_id):
                chart._lands[map_id] = _names(chart._load(map_id))
        chart.levels.fill()
        return chart

    @classmethod
    def blank(cls, assets: AssetManager | None = None, lots: Lots | None = None) -> Chart:
        """Discovery: nothing is."""
        return cls(assets, lots)

    # --- learning --------------------------------------------------------------

    def note(self, sight: Sight, key: str = "") -> None:
        """The squares in sight are known from now on. ``key`` is the last
        one pressed: below ground, what the log said was its answer."""
        if sight.place == "dungeon":
            return self.levels.note(sight, key)
        for (x, y), name in sight.seen.items():
            # What these stand on can't be seen. A town's gates never move.
            # A chest on a square never seen is known as one till it is
            # opened: a step onto it is open to the party.
            if name == "moongate" and sight.place == "surface" or name == "chest" and self.tile(sight.map_id, x, y):
                continue
            self._put(sight.map_id, x, y, name)

    def note_sites(self, sites: Iterable[Square]) -> None:
        """The ground of the moongates' sites the party knows of, on Sosaria,
        which it may never see but with the gate on it: it is grass on each,
        as the game lays it at every turn (OverworldScreen._clear_gate_sites)."""
        for x, y in sites:
            if self.tile(SOSARIA, x, y) is None:
                self._put(SOSARIA, x, y, "grass")

    def enter(self, map_id: int) -> None:
        """The party arrives. Where people leave it alone, it knows all it can
        stroll to. A place is as new at each visit, so on the squares known
        from before the doors are locked again, and a dungeon is as it was."""
        self.levels.enter()
        if not self._holds(map_id):
            return
        game_map = self._load(map_id)
        names = _names(game_map)
        squares = {(i % SIZE, i // SIZE) for i, name in enumerate(self._lands.get(map_id, ())) if name}
        if self._assets.map_defs[map_id].strolled:
            squares |= self._strolled(game_map, names)
        for x, y in squares:
            self._put(map_id, x, y, names[y * SIZE + x])

    def _strolled(self, game_map: GameMap, names: list[str]) -> set[Square]:
        """Every square that can be walked to without a key, those around it,
        and the shopkeepers' across the counters."""
        place = Chart(self._assets)
        place._lands[game_map.id] = names
        gates = self._assets.map_defs[SOSARIA].portals
        street = place.walks(game_map.id, {(p.start_x, p.start_y) for p in gates if p.dest_map_id == game_map.id})
        known = {(x + dx, y + dy) for x, y in street for dx, dy in AROUND}
        for keeper in ((n.x, n.y) for n in game_map.npcs if n.vendor):
            pen = place.walks(game_map.id, {keeper})
            if any(not street.isdisjoint(place.stands(game_map.id, at)) for at in pen):
                known.add(keeper)
        return {(x, y) for x, y in known if 0 <= x < SIZE and 0 <= y < SIZE}

    def walks(
        self, map_id: int, start: set[Square], craft: Transport = Transport.FOOT, off: Collection[Square] = ()
    ) -> set[Square]:
        """Every square that can be walked, or sailed, to from ``start``
        without a step onto those ``off``. Between open squares every way
        goes both ways, so it is the same from each of them."""
        at = self.on_map(map_id, *next(iter(start))) if len(start) == 1 else None
        away = self.away_squares(map_id)
        if at not in self.open_squares(map_id, craft) or at in away or at in off:
            return set(self._steps(map_id, start, craft, off))
        walked = _walked(self, map_id, craft, frozenset(off), self.changes)
        if at not in walked:
            walk = self._steps(map_id, start, craft, off).keys()
            walked.update(dict.fromkeys(walk - away.keys(), walk))
        return set(walked[at])

    def _steps(
        self, map_id: int, start: set[Square], craft: Transport = Transport.FOOT, off: Collection[Square] = ()
    ) -> dict[Square, int]:
        """The same, each with the fewest steps to it."""
        return _flood(self, map_id, tuple(start), craft, frozenset(off), self.changes)

    def table(self, map_id: int, name: Hashable, says: Callable[[Square], Any]) -> dict[Square, Any]:
        """What ``says`` tells of each square of the map, and of those just
        off one that does not go round; the squares it says nothing true of
        are left out. It is asked once for each, and again for one that
        becomes known or another (``_put``): ``says`` may hang on nothing but
        its square of this map. For reading only."""
        tables = self._tables.setdefault(map_id, {})
        if name not in tables:
            squares = nexts(True) if self.wraps(map_id) else _WITH_EDGE
            tables[name] = {at: said for at in squares if (said := says(at))}, says
        return tables[name][0]

    def open_squares(self, map_id: int, craft: Transport) -> dict[Square, Any]:
        """Every square ``open_to`` the craft, with no Mark."""
        return self.table(map_id, ("open", craft), lambda at: self.open_to(map_id, *at, craft))

    def away_squares(self, map_id: int) -> dict[Square, Any]:
        """Every square that ``takes_away``."""
        return self.table(map_id, "away", lambda at: self._leads_away(map_id, *at))

    def locked_squares(self, map_id: int) -> dict[Square, Any]:
        """Every locked door."""
        return self.table(map_id, "locked", lambda at: self.locked(map_id, *at))

    def burning_squares(self, map_id: int) -> dict[Square, Any]:
        """Every known square of lava."""
        return self.table(map_id, "burning", lambda at: (ground := self.ground(map_id, *at)) and ground.burns)

    # --- asking ----------------------------------------------------------------

    def tile(self, map_id: int, x: int, y: int) -> str | None:
        """The name of the tile there; None: not known."""
        x, y = self.on_map(map_id, x, y)
        land = self._lands.get(map_id)
        return land[y * SIZE + x] if land and 0 <= x < SIZE and 0 <= y < SIZE else None

    def land(self, map_id: int) -> tuple[str | None, ...]:
        """Every tile of the map, row by row; empty: nothing of it is known."""
        if map_id not in self._asked:
            self._asked[map_id] = tuple(self._lands.get(map_id, ()))
        return self._asked[map_id]

    def ground(self, map_id: int, x: int, y: int) -> TileDef | None:
        """The same, with the game's rules for it."""
        name = self.tile(map_id, x, y)
        return None if name is None else self._assets.get_tile_by_name(name)

    def wraps(self, map_id: int) -> bool:
        if map_id not in self._round:  # asked for every square looked at
            land = self._assets.map_defs.get(map_id)
            self._round[map_id] = land is not None and land.border_behavior == "wrap"
        return self._round[map_id]

    def on_map(self, map_id: int, x: int, y: int) -> Square:
        """The square's own name on a map that goes round."""
        return (x % SIZE, y % SIZE) if self.wraps(map_id) else (x, y)

    def open_to(self, map_id: int, x: int, y: int, craft: Transport, marks: Set[str] = frozenset()) -> bool:
        """Known, and the game would let the party onto it: a force field
        with the Mark of Force among its ``marks`` (Sight.marks)."""
        ground = self.ground(map_id, x, y)
        if ground is None:
            return False
        return craft == Transport.FOOT and ground.rule == "energy" and "force" in marks or lets_in(ground, craft)

    def beside(self, map_id: int, squares: Iterable[Square], craft: Transport = Transport.FOOT) -> set[Square]:
        """The squares a step from any of ``squares`` that are ``open_to`` it."""
        near = {self.on_map(map_id, x + dx, y + dy) for x, y in squares for dx, dy in BESIDE}
        return {at for at in near if self.open_to(map_id, *at, craft)}

    def yells(self, map_id: int) -> dict[Square, Square]:
        """By each square beside the Great Earth Serpent, where a yell there
        carries the party: past it (OverworldScreen._yell)."""
        return _yells(self, map_id, self.land(map_id))

    def locked(self, map_id: int, x: int, y: int) -> bool:
        ground = self.ground(map_id, x, y)
        return ground is not None and ground.rule == "locked_door"

    def takes_away(self, map_id: int, x: int, y: int) -> bool:
        """A step onto it ends somewhere else: a castle's gate, and a town's
        edge, which is row 0, column 0 and all that is off the map. Ambrosia's
        edge is taken for one too, though it takes the party nowhere."""
        if 0 <= x < SIZE and 0 <= y < SIZE:
            return (x, y) in self.away_squares(map_id)
        return self._leads_away(map_id, x, y)

    def _leads_away(self, map_id: int, x: int, y: int) -> bool:
        if not self.wraps(map_id) and not (0 < x < SIZE and 0 < y < SIZE):
            return True
        ground = self.ground(map_id, x, y)
        return (x, y) in self.exits(map_id) or ground is not None and ground.throws

    def stands(self, map_id: int, keeper: Square) -> tuple[Square, ...]:
        """Where the party can stand to talk to a keeper there: two squares
        off, with a counter between. Some may be in another keeper's pen."""
        x, y = keeper
        return tuple(
            (x + 2 * dx, y + 2 * dy)
            for dx, dy in BESIDE
            if (counter := self.ground(map_id, x + dx, y + dy)) and counter.rule == "signs"
            and self.open_to(map_id, x + 2 * dx, y + 2 * dy, Transport.FOOT)
        )

    def shops(self, map_id: int) -> dict[str, Square]:
        """By the game's vendor type ("FOOD", "HEALER", ...), where to stand
        for the town's shop of that type: of the keepers there whose square is
        known, those with a stand that has a way from the town's way in over
        known squares and no locked door; of several, the fewest steps from
        the way in, then the smaller square."""
        steps = self._steps(map_id, set(self.doors(map_id)))
        best: dict[str, tuple[int, Square]] = {}
        for keeper in self._assets.get_vendors_for_map(map_id):
            if self.tile(map_id, keeper.start_x, keeper.start_y) is None:
                continue
            for stand in self.stands(map_id, (keeper.start_x, keeper.start_y)):
                if stand in steps:
                    rank = (steps[stand], stand)
                    best[keeper.vendor_type] = min(best.get(keeper.vendor_type, rank), rank)
        return {kind: stand for kind, (_, stand) in sorted(best.items())}

    def pen(self, map_id: int, stand: Square) -> frozenset[Square]:
        """Where the keeper across the counter from ``stand`` can walk. Ground
        that also leads to the stand is not a pen, but street behind a sign."""
        return _pen(self, map_id, stand, self.land(map_id))

    def ways_in(self, map_id: int) -> tuple[Square, ...]:
        """The squares of Sosaria where the place is entered, if known."""
        return tuple(at for at, to in self._ways_in().items() if to == map_id and self.tile(SOSARIA, *at))

    def leads_to(self, x: int, y: int) -> int | None:
        """The place entered from that square of Sosaria; None: none is."""
        return self._ways_in().get((x, y))

    def _ways_in(self) -> dict[Square, int]:
        """By square of Sosaria, the place entered there: the game's own data, which never changes."""
        if not self._gates:
            self._gates = {(p.x, p.y): p.dest_map_id for p in self._assets.map_defs[SOSARIA].portals}
        return self._gates

    def ways_out(self, map_id: int) -> tuple[Square, ...]:
        """The squares a step onto which leaves a map: those the game's own
        data leads back to Sosaria from, once known (Ambrosia's whirlpool:
        none till it is seen), or else a town's edge."""
        if self._portals_out(map_id):
            return self.exits(map_id)
        return tuple(at for i in range(SIZE) for at in ((i, 0), (0, i), (i, SIZE), (SIZE, i)))

    def exits(self, map_id: int) -> tuple[Square, ...]:
        """The squares of the map that lead to Sosaria, by its portals, that
        are known. The game takes the party off them before it asks what the
        ground allows."""
        return tuple(at for at in self._portals_out(map_id) if self.tile(map_id, *at))

    def _portals_out(self, map_id: int) -> tuple[Square, ...]:
        if map_id not in self._exits:  # asked for every square a route looks at
            land = self._assets.map_defs.get(map_id)
            self._exits[map_id] = tuple((p.x, p.y) for p in land.portals if p.dest_map_id == SOSARIA) if land else ()
        return self._exits[map_id]

    def doors(self, map_id: int) -> tuple[Square, ...]:
        """The squares of a place where the party comes in from Sosaria, if known."""
        gates = self._assets.map_defs[SOSARIA].portals
        return tuple((p.start_x, p.start_y) for p in gates if p.dest_map_id == map_id and self.tile(map_id, p.start_x, p.start_y))

    # --- keeping ---------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Tile numbers, as in the map files; None: not known."""
        numbers = {name: t.index for name, t in self._assets.tile_defs_by_name.items()}
        return {str(m): [numbers.get(name) for name in land] for m, land in self._lands.items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any], assets: AssetManager | None = None, lots: Lots | None = None) -> Chart:
        chart = cls(assets, lots)
        names = {t.index: t.name for t in chart._assets.tile_defs.values()}
        chart._lands = {int(m): [names.get(n) for n in land] for m, land in data.items()}
        return chart

    def _holds(self, map_id: int) -> bool:
        land = self._assets.map_defs.get(map_id)
        return land is not None and land.map_type in ("world", "city")

    def _load(self, map_id: int) -> GameMap:
        return self._loader.load_map(map_id)

    def _put(self, map_id: int, x: int, y: int, name: str) -> None:
        if map_id not in self._lands:
            self._lands[map_id] = [None] * (SIZE * SIZE)
        land = self._lands[map_id]
        if land[y * SIZE + x] != name:
            land[y * SIZE + x] = name
            self._asked.pop(map_id, None)
            self.changes += 1
            for table, says in tuple(self._tables.get(map_id, {}).values()):
                if said := says((x, y)):
                    table[x, y] = said
                else:
                    table.pop((x, y), None)


@lru_cache(maxsize=32)
def _flood(
    chart: Chart, map_id: int, start: tuple[Square, ...], craft: Transport, off: frozenset[Square], _changes: int
) -> dict[Square, int]:
    """Worked out once for the chart as it is (``_changes``, its count): a
    talk asks for the same ones at every step. For reading only."""
    steps = {chart.on_map(map_id, *at): 0 for at in start}
    queue, beside = list(steps), nexts(chart.wraps(map_id))
    ground, away = chart.open_squares(map_id, craft), chart.away_squares(map_id)
    for at in queue:
        if at in away or at not in beside:  # off the map
            continue
        on = steps[at] + 1
        for to in beside[at]:
            if to in ground and to not in steps and to not in off:
                steps[to] = on
                queue.append(to)
    return steps


@lru_cache(maxsize=32)
def _walked(chart: Chart, map_id: int, craft: Transport, off: frozenset[Square], _changes: int) -> dict[Square, Set[Square]]:
    """By square, what ``Chart.walks`` has from it, filled in there as it is
    asked for: for the chart as it is (``_changes``, its count)."""
    return {}


@lru_cache(maxsize=8)
def _pen(chart: Chart, map_id: int, stand: Square, land: tuple[str | None, ...]) -> frozenset[Square]:
    """Worked out once for ``land``, the map as it is known."""
    walks = [chart.walks(map_id, {at}) for at in chart.stands(map_id, stand)]
    return frozenset().union(*(walk for walk in walks if stand not in walk))


@lru_cache(maxsize=4)
def _yells(chart: Chart, map_id: int, land: tuple[str | None, ...]) -> dict[Square, Square]:
    """Worked out once for ``land``, the map as it is known."""
    beside = {chart._assets.tile_defs[SNAKE_NORTH].name: -1, chart._assets.tile_defs[SNAKE_SOUTH].name: 1}
    found = {}
    for x, y, side in ((i % SIZE, i // SIZE, beside[name]) for i, name in enumerate(land) if name in beside):
        start = chart.on_map(map_id, x, y + side)
        found[start] = chart.on_map(map_id, x, start[1] - side * EVOCARE_ROWS)
    return found


def _names(game_map: GameMap) -> list[str]:
    """The map's tiles. A chest is taken for the floor it leaves behind."""
    floor = floor_tile().name
    return [floor if t.rule == "chest" else t.name for t in game_map.tiles]
