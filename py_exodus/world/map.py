"""Map data structures for py-exodus (World, City, Conflict, and Dungeon maps)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

from py_exodus.constants import DUNGEON_SIZE, MapType

if TYPE_CHECKING:
    from py_exodus.assets import TileDef
    from py_exodus.entities.defs import MoongateDef, PortalDef


class DungeonTile(Enum):
    """Tiles and features appearing inside 3D dungeons."""

    display_name: str
    tile_name: str

    NOTHING = (0x00, "Nothing", "floor")
    LADDER_UP = (0x10, "Ladder Up", "up_ladder")
    LADDER_DOWN = (0x20, "Ladder Down", "down_ladder")
    LADDER_UP_DOWN = (0x30, "Ladder Up & Down", "down_ladder")
    CHEST = (0x40, "Treasure Chest", "chest")
    MARK = (0x05, "Mark", "whirlpool")
    MARK_SNAKE = (0x0A_00, "Mark of the Snake", "whirlpool")
    MARK_KINGS = (0x0B_00, "Mark of Kings", "whirlpool")
    MARK_FORCE = (0x0C_00, "Mark of Force", "whirlpool")
    MARK_FIRE = (0x0D_00, "Mark of Fire", "whirlpool")
    WIND_TRAP = (0x03, "Winds/Darkness Trap", "magic")
    GREMLINS = (0x06, "Gremlins", "jester")
    PIT_TRAP = (0x04, "Pit Trap", "fire")
    FOUNTAIN_HEAL = (0x02, "Healing Fountain", "H")
    FOUNTAIN_ACID = (0x0F_00, "Acid Fountain", "A")
    FOUNTAIN_CURE = (0x10_00, "Cure Fountain", "C")
    FOUNTAIN_POISON = (0x11_00, "Poison Fountain", "P")
    #: Untyped raw 0x02 fountain: the loader maps every such byte here and
    #: build_dungeon_map re-types it by x&3 immediately after load, because
    #: the byte alone does not say which fountain it is.
    FOUNTAIN_UNTYPED = (0x16_00, "Fountain", "Z")
    DOOR = (0xC0, "Door", "door")
    SECRET_DOOR = (0xA0, "Secret Door", "secret_door")
    TIME_LORD = (0x01, "Time Lord", "lord_british")
    MISTY_WRITINGS = (0x08, "Misty Writings", "shrine")
    WALL = (0x80, "Wall", "brick_wall")

    def __new__(
        cls,
        val: int,
        display_name: str,
        tile_name: str,
    ):
        obj = object.__new__(cls)
        obj._value_ = val
        obj.display_name = display_name
        obj.tile_name = tile_name
        return obj

    # Identity hashes a member (see constants.Direction): the dungeon
    # searches test a tile against a set millions of times a game.
    __hash__ = object.__hash__

    @classmethod
    def get_tile_by_value(cls, byte_val: int) -> DungeonTile:
        """The DungeonTile a dungeon map's byte value stands for."""
        mapping = {
            0x00: cls.NOTHING,
            0x01: cls.TIME_LORD,
            # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): a raw 0x02
            # fountain byte alone cannot carry its type — build_dungeon_map
            # re-types the returned FOUNTAIN_UNTYPED by the tile's x&3
            # (0=poison, 1=heal, 2=acid, 3=cure) right after load
            # (GBC dungfunc.c:1277-1310; LairWare corroborates x&3).
            0x02: cls.FOUNTAIN_UNTYPED,
            0x03: cls.WIND_TRAP,
            0x04: cls.PIT_TRAP,
            0x05: cls.MARK,
            0x06: cls.GREMLINS,
            0x08: cls.MISTY_WRITINGS,
            0x10: cls.LADDER_UP,
            0x20: cls.LADDER_DOWN,
            0x30: cls.LADDER_UP_DOWN,
            0x40: cls.CHEST,
            0x80: cls.WALL,
            0xA0: cls.SECRET_DOOR,
            0xC0: cls.DOOR,
        }
        return mapping.get(byte_val & 0xFF, cls.NOTHING)



@dataclass
class MapNpc:
    """One townsperson in a town or castle map."""

    tile_index: int
    tile_name: str
    x: int
    y: int
    start_x: int
    start_y: int
    tile_def: TileDef | None = None
    dialog_id: int = 0
    movement: str = "FIXED"
    conversation: str | None = None
    vendor: Any | None = None
    #: A theft's alarm or a fight in town has set them on the party. A
    #: reading aid for autoplay's eyes: no rule reads it.
    turned: bool = field(default=False, compare=False)
    #: Their place in the town's own list, the same at every visit. As the
    #: above, for autoplay's eyes only.
    number: int = field(default=-1, compare=False)


@dataclass
class GameMap:
    """2D tile grid map for Overworld, Cities, Castles, and Shrines."""

    id: int = 0
    name: str = ""
    fname: str = ""
    map_type: MapType = MapType.WORLD
    width: int = 64
    height: int = 64
    levels: int = 1
    border_behavior: str = "exit"
    no_line_of_sight: bool = False
    tiles: list[TileDef] = field(default_factory=list)
    npcs: list[MapNpc] = field(default_factory=list)
    portals: list[PortalDef] = field(default_factory=list)
    moongates: list[MoongateDef] = field(default_factory=list)
    revision = 0  # tile-edit counter (not a dataclass field)
    #: A town: a fight or a theft's alarm on this visit has turned its guards
    #: on the party. As MapNpc.turned, for autoplay's eyes only.
    alarmed = False

    def get_tile(self, x: int, y: int) -> TileDef | None:
        """Get TileDef at (x, y), handling border wrapping when configured."""
        if self.border_behavior == "wrap":
            x = x % self.width
            y = y % self.height
        elif not (0 <= x < self.width and 0 <= y < self.height):
            return None
        idx = y * self.width + x
        if 0 <= idx < len(self.tiles):
            return self.tiles[idx]
        return None

    def set_tile(self, x: int, y: int, tile: TileDef) -> None:
        """Set TileDef at (x, y)."""
        if self.border_behavior == "wrap":
            x = x % self.width
            y = y % self.height
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = y * self.width + x
            if idx < len(self.tiles):
                self.tiles[idx] = tile
                # Bumped on every edit so caches built from the tiles (the
                # autoplay terrain) see opened snakes, chests and doors.
                self.revision = self.revision + 1

    def get_portal(self, x: int, y: int) -> PortalDef | None:
        """Find teleport portal at grid coordinate (x, y)."""
        for p in self.portals:
            if p.x == x and p.y == y:
                return p
        return None

@dataclass
class ConflictMap(GameMap):
    """11x11 tactical combat arena map with monster and player spawn coordinates."""

    map_type: MapType = MapType.COMBAT
    width: int = 11
    height: int = 11
    monster_starts: list[tuple[int, int]] = field(default_factory=list)
    player_starts: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class DungeonMap:
    """Dungeon map (16x16x8 levels)."""

    id: int = 0
    name: str = ""
    fname: str = ""
    map_type: MapType = MapType.DUNGEON
    width: int = DUNGEON_SIZE
    height: int = DUNGEON_SIZE
    levels: int = 8
    border_behavior: str = "exit"
    level_texts: list[str] = field(default_factory=list)
    tiles: list[list[list[DungeonTile]]] = field(default_factory=list)

    def get_tile(self, x: int, y: int, z: int) -> DungeonTile:
        """Get DungeonTile at coordinate (x, y, z) where z is level (0-7);
        a wall anywhere off the map or past the rows loaded."""
        if 0 <= z < self.levels and 0 <= y < self.height and 0 <= x < self.width:
            try:
                return self.tiles[z][y][x]
            except IndexError:
                pass
        return DungeonTile.WALL

    def set_tile(self, x: int, y: int, z: int, tile: DungeonTile) -> None:
        """Set DungeonTile at coordinate (x, y, z)."""
        if 0 <= z < self.levels and 0 <= y < self.height and 0 <= x < self.width:
            self.tiles[z][y][x] = tile
