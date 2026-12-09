"""Asset management, texture atlas parsing, EGA tile slicing, and resource resolution."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import pygame

from py_exodus.constants import TILE_SIZE, TileAttrib, TileEffect
from py_exodus.entities.defs import (
    ArmorDef,
    CaseInsensitiveDict,
    CreatureDef,
    LabelDef,
    MapDef,
    MoongateDef,
    PortalDef,
    VendorClassDef,
    VendorDef,
    VendorItemDef,
    WeaponDef,
)

# Combat Map ID and Filename mappings (matching classic Ultima III conflict arenas)
COMBAT_MAPS: dict[int, str] = {
    33: "cnflct_a.json",  # CONFLICT_SHIP_TOP
    34: "cnflct_b.json",  # CONFLICT_GRASS_BRUSH
    35: "cnflct_c.json",  # CONFLICT_BRICK_FLOOR
    36: "cnflct_f.json",  # CONFLICT_GRASS_FOREST
    37: "cnflct_g.json",  # CONFLICT_GRASS
    38: "cnflct_m.json",  # CONFLICT_SHORE
    39: "cnflct_q.json",  # CONFLICT_SHIP
    40: "cnflct_r.json",  # CONFLICT_SHIP_BOTTOM
    41: "cnflct_s.json",  # CONFLICT_BOTH_SHIPS
}

# Maps enum name to integer map ID (matching classic Ultima III and data/maps.json)
MAP_NAME_TO_ID: dict[str, int] = {
    "SOSARIA": 0,
    "BRITISH": 1,
    "EXODUS": 2,
    "LCB": 3,
    "YEW": 4,
    "MOON": 5,
    "GREY": 6,
    "DEVIL": 7,
    "MONTOR_E": 8,
    "MONTOR_W": 9,
    "DEATH": 10,
    "DAWN": 11,
    "FAWN": 12,
    "AMBROSIA": 13,
    "PERINIAN": 14,
    "DARDIN": 15,
    "MINE": 16,
    "FIRE": 17,
    "DOOM": 18,
    "SNAKE": 19,
    "TIME": 20,
    "CONFLICT_SHIP_TOP": 33,
    "CONFLICT_GRASS_BRUSH": 34,
    "CONFLICT_BRICK_FLOOR": 35,
    "CONFLICT_GRASS_FOREST": 36,
    "CONFLICT_GRASS": 37,
    "CONFLICT_SHORE": 38,
    "CONFLICT_SHIP": 39,
    "CONFLICT_SHIP_BOTTOM": 40,
    "CONFLICT_BOTH_SHIPS": 41,
    "SHRINE_WISDOM": 55,
    "SHRINE_DEXTERITY": 56,
    "SHRINE_INTELLIGENCE": 57,
    "SHRINE_STRENGTH": 58,
}
MAP_ID_TO_NAME: dict[int, str] = {v: k for k, v in MAP_NAME_TO_ID.items()}

# The maps' display labels, as printed on entry ("Entering <label>!").
# GameMap.name stays the enum KEY (MAP_ID_TO_NAME), so entry screens
# needing the player-facing town name use this table (playtest-1 fix
# batch, item 3).
MAP_ID_TO_LABEL: dict[int, str] = {
    0: "Sosaria",
    1: "Castle of Lord British",
    2: "Castle of Death",
    3: "Britain",
    4: "Yew",
    5: "Moon",
    6: "Grey",
    7: "Devil Guard",
    8: "Montor East",
    9: "Montor West",
    10: "Death Gulch",
    11: "Dawn",
    12: "Fawn",
    13: "Ambrosia",
    14: "Perinian Depths",
    15: "Dardin's Pit",
    16: "Mines of Morinia",
    17: "Dungeon of Fire",
    18: "Dungeon of Doom",
    19: "Dungeon of the Snake",
    20: "Dungeon of Time",
    33: "",
    34: "",
    35: "",
    36: "",
    37: "",
    38: "",
    39: "",
    40: "",
    41: "",
    55: "Shrine of Wisdom",
    56: "Shrine of Dexterity",
    57: "Shrine of Intelligence",
    58: "Shrine of Strength",
}

# Rule attributes mapping from XML rule string to TileAttrib IntFlag
RULE_ATTRIBS: dict[str, TileAttrib] = {
    "none": TileAttrib.NONE,
    "water": (
        TileAttrib.UNWALKABLE
        | TileAttrib.SWIMMABLE
        | TileAttrib.SAILABLE
        | TileAttrib.RANGEATTACKOVER
    ),
    "shallows": (
        TileAttrib.UNWALKABLE
        | TileAttrib.SWIMMABLE
        | TileAttrib.RANGEATTACKOVER
    ),
    "swamp": TileAttrib.NONE,
    "grass": TileAttrib.REPLACEMENT,
    "brush": TileAttrib.NONE,
    "hills": TileAttrib.NONE,
    "mountains": (
        TileAttrib.UNWALKABLE
        | TileAttrib.UNFLYABLE
        | TileAttrib.CREATUREUNWALKABLE
    ),
    "lcb": TileAttrib.UNWALKABLE | TileAttrib.CREATUREUNWALKABLE,
    "lcb_entrance": TileAttrib.CREATUREUNWALKABLE,
    "ship": TileAttrib.SHIP | TileAttrib.CREATUREUNWALKABLE,
    "horse": TileAttrib.HORSE | TileAttrib.CREATUREUNWALKABLE,
    "floors": TileAttrib.REPLACEMENT,
    "person": TileAttrib.LIVINGTHING | TileAttrib.UNWALKABLE,
    "merchant": TileAttrib.LIVINGTHING | TileAttrib.UNWALKABLE,
    "solid": TileAttrib.UNWALKABLE | TileAttrib.RANGEATTACKOVER,
    "walls": TileAttrib.UNWALKABLE | TileAttrib.UNFLYABLE,
    "locked_door": (
        TileAttrib.UNWALKABLE
        | TileAttrib.LOCKEDDOOR
        | TileAttrib.CREATUREUNWALKABLE
        | TileAttrib.UNFLYABLE
    ),
    "door": (
        TileAttrib.UNWALKABLE
        | TileAttrib.DOOR
        | TileAttrib.CREATUREUNWALKABLE
        | TileAttrib.UNFLYABLE
    ),
    "secret_door": (
        TileAttrib.SECRETDOOR
        | TileAttrib.CREATUREUNWALKABLE
        | TileAttrib.UNFLYABLE
    ),
    "chest": TileAttrib.CHEST,
    "poison": TileAttrib.DISPELABLE,
    "energy": (
        TileAttrib.DISPELABLE
        | TileAttrib.UNFLYABLE
        | TileAttrib.UNWALKABLE
        | TileAttrib.CREATUREUNWALKABLE
    ),
    "fire": TileAttrib.DISPELABLE,
    "lava": TileAttrib.REPLACEMENT,
    "signs": (
        TileAttrib.UNWALKABLE
        | TileAttrib.UNFLYABLE
        | TileAttrib.RANGEATTACKOVER
    ),
    "spacers": TileAttrib.UNWALKABLE | TileAttrib.RANGEATTACKOVER,
    "snake": (
        TileAttrib.SNAKE
        | TileAttrib.UNWALKABLE
        | TileAttrib.SWIMMABLE
        | TileAttrib.SAILABLE
    ),
    "monster": TileAttrib.LIVINGTHING | TileAttrib.UNWALKABLE,
}

# Rule effects.
RULE_EFFECTS: dict[str, TileEffect] = {
    "swamp": TileEffect.POISON,
    "poison": TileEffect.POISON,
    "energy": TileEffect.ELECTRICITY,
    "fire": TileEffect.FIRE,
    "lava": TileEffect.LAVA,
}

# Tile name to combat map ID mapping
TILE_COMBAT_MAP_IDS: dict[str, int] = {
    "water": 41,       # CONFLICT_BOTH_SHIPS
    "sea": 41,         # CONFLICT_BOTH_SHIPS
    "horse": 37,       # CONFLICT_GRASS
    "grass": 37,       # CONFLICT_GRASS
    "moongate": 37,    # CONFLICT_GRASS
    "brush": 34,       # CONFLICT_GRASS_BRUSH
    "shrine": 34,      # CONFLICT_GRASS_BRUSH
    "forest": 36,      # CONFLICT_GRASS_FOREST
    "dungeon": 35,     # CONFLICT_BRICK_FLOOR
    "city": 35,        # CONFLICT_BRICK_FLOOR
    "castle": 35,      # CONFLICT_BRICK_FLOOR
    "towne": 35,       # CONFLICT_BRICK_FLOOR
    "lcb_entrance": 35,# CONFLICT_BRICK_FLOOR
    "chest": 35,       # CONFLICT_BRICK_FLOOR
    "floor": 35,       # CONFLICT_BRICK_FLOOR
    "door": 35,        # CONFLICT_BRICK_FLOOR
    "secret_door": 35, # CONFLICT_BRICK_FLOOR
    "locked_door": 35, # CONFLICT_BRICK_FLOOR
    "energy_field": 35,# CONFLICT_BRICK_FLOOR
    "lava": 35,        # CONFLICT_BRICK_FLOOR
}


# The flags as plain ints: these tests run millions of times a game under
# autoplay's path search, where IntFlag's own ``&`` took a quarter of a
# headless batch's time (profile 2026-12-07).
_UNWALKABLE = int(TileAttrib.UNWALKABLE)
_LIVINGTHING = int(TileAttrib.LIVINGTHING)
_SWIMMABLE = int(TileAttrib.SWIMMABLE)
_SAILABLE = int(TileAttrib.SAILABLE)
_DISPELABLE = int(TileAttrib.DISPELABLE)


@dataclass
class TileDef:
    """Definition and attributes for a map tile."""

    index: int
    name: str
    rule: str = "none"
    opaque: bool = False
    attribs: TileAttrib = TileAttrib.NONE
    combat_map_id: int = 37
    combat_map_fname: str = "cnflct_g.json"

    @property
    def combat_map(self) -> int:
        """Alias for combat_map_id."""
        return self.combat_map_id

    @property
    def walkable(self) -> bool:
        """Check if party can walk on this tile."""
        return not bool(int(self.attribs) & _UNWALKABLE)

    @property
    def living(self) -> bool:
        """Check if tile represents a living creature or person."""
        return bool(int(self.attribs) & _LIVINGTHING)

    @property
    def swimmable(self) -> bool:
        """Check if tile is water/swimmable."""
        return bool(int(self.attribs) & _SWIMMABLE)

    @property
    def sailable(self) -> bool:
        """Check if tile can be sailed on with a ship."""
        return bool(int(self.attribs) & _SAILABLE)

    @property
    def dispelable(self) -> bool:
        """Check if tile is a field a Mark of Force can open passage through."""
        return bool(int(self.attribs) & _DISPELABLE)

    @property
    def effect(self) -> TileEffect:
        """Rule effect."""
        return RULE_EFFECTS.get(self.rule, TileEffect.NONE)


ENTITY_TILES: set[str] = {
    "fighter", "cleric", "wizard", "thief", "ranger", "guard", "jester", "merchant", "lord_british",
    "orc", "skeleton", "giant", "daemon", "pincher", "dragon", "balron", "pirate", "serpent", "squid",
    "horse", "frigate", "chest", "whirlpool", "moongate", "corpse", "magic", "fire",
}


# LairWare tile sheets (assets/graphics/lairware, from refs/ultima3), chosen
# with --tiles. Every sheet is a 12 x 16 grid: tile n at column pair n // 16,
# row n % 16, animation frame 0 on the left and 1 on the right
# (UltimaGraphics.c GetTileRectForIndex). Our tile indexes 0-63 are
# LairWare's, so a sheet maps onto our tiles by index.
LAIRWARE_TILESETS: dict[str, str] = {
    "c64": "c64.gif",
    "ega": "ega.png",
}


DEFAULT_TILESET = "ega"  # user 2026-11-22


# How each tile set draws its sprites (ENTITY_TILES: the party, people,
# monsters, ships, horses, chests, the whirlpool and moongate, missiles and
# hit bursts) on the map and combat views. True is SOLID: the sprite
# replaces the tile under it, black background and all, as the C64 and
# Apple II originals did (LairWare too, in play: CopyBits srcCopy). False
# is OVERLAY: black is see-through and the terrain shows around the figure.
# User 2026-12-02: follow the tile set; the original-platform sets are
# solid. Change a set's look here and nowhere else.
SOLID_SPRITES: dict[str, bool] = {
    # User 2026-12-02: every set draws solid, as the C64, Apple II and PC
    # EGA releases (and LairWare in play) did. Overlaying a monster's black
    # onto water or grass is not original and made sea monsters look off.
    "c64": True,
    "ega": True,
}


def sprites_solid(tileset: str | None) -> bool:
    """True when ``tileset`` (None: the default) draws its sprites solid."""
    return SOLID_SPRITES.get((tileset or DEFAULT_TILESET).lower(), False)


def tileset_listing() -> str:
    """The '--tiles list' line: the default set first, marked [default]."""
    rest = [name for name in LAIRWARE_TILESETS if name != DEFAULT_TILESET]
    return ", ".join([f"{DEFAULT_TILESET} [default]", *rest])


# The first-person dungeon view, chosen with --dungeon. Only the look
# differs: the rules, the close-ups and the level map are the same.
DUNGEON_VIEWS: dict[str, str] = {
    "stone": "the torchlit Stone view",
    "c64": "the C64 original's wireframe view (a port of its DDRW renderer)",
}
DEFAULT_DUNGEON_VIEW = "stone"


def dungeon_view_listing() -> str:
    """The '--dungeon list' line: the default view first, marked [default]."""
    rest = [name for name in DUNGEON_VIEWS if name != DEFAULT_DUNGEON_VIEW]
    return ", ".join([f"{DEFAULT_DUNGEON_VIEW} [default]", *rest])


# The event pictures (fountain, rod, Time Lord, shrine), chosen with
# --vignettes. Only the picture differs: where and when it shows, its
# sounds and the rules are the same (py_exodus/ui/vignettes.py).
VIGNETTE_SETS: dict[str, str] = {
    "ours": "the port's drawn close-ups and shrine picture",
    "c64": "the C64 original's 11x11 tile scenes, drawn with the tile set",
}
DEFAULT_VIGNETTES = "ours"


def vignettes_listing() -> str:
    """The '--vignettes list' line: the default first, marked [default]."""
    rest = [name for name in VIGNETTE_SETS if name != DEFAULT_VIGNETTES]
    return ", ".join([f"{DEFAULT_VIGNETTES} [default]", *rest])
# The message panel's font, chosen with --font. Only the panel under the map
# (messages, prompts, talk and shop dialogue) changes: the party panel,
# Ztats, menus and title keep py-exodus's fonts, whose fixed sizes and
# columns a monospaced 8x8 face would overflow.
UI_FONTS: dict[str, str] = {
    "barlow": "py-exodus's own fonts (Barlow Semi Condensed)",
    "c64": "the C64 original's 8x8 font in the message panel",
}
DEFAULT_UI_FONT = "barlow"


def font_listing() -> str:
    """The '--font list' line: the default font first, marked [default]."""
    rest = [name for name in UI_FONTS if name != DEFAULT_UI_FONT]
    return ", ".join([f"{DEFAULT_UI_FONT} [default]", *rest])
# LairWare tile indexes that animate, and how (UltimaMain.c FullUpdate):
# AnimateTiles (UltimaMain.c:3384-3407): temp 0x44/0x46 swap the serpent and
# Man-O-War (13, 14; the pirate, 15, is never reached), and temp 62 is
# turned into 24, the whirlpool (12).
LW_SWAPPED = {6, 7, 11, 12, 13, 14, *range(16, 31), 63}  # two cells side by side
LW_SCROLL_STEP = {0: 1, 33: 1, 32: 2, 34: 2}  # water, lava: slow; field, moongate: fast
LW_EXODUS = 31  # four light frames at column 5, rows 0-3 (ExodusLights)


def load_image_surface(path: Path | str) -> pygame.Surface:
    """Load an image into a Pygame Surface with PNG and BMP fallback support."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")

    # If SDL_image has extended format support, attempt standard load
    if pygame.image.get_extended():
        try:
            return pygame.image.load(str(path))
        except Exception:
            pass

    # Fallback using Pillow (PIL) for systems without SDL_image PNG support
    try:
        from PIL import Image

        with Image.open(str(path)) as pil_img:
            rgba = pil_img.convert("RGBA")
            data = rgba.tobytes()
            size = rgba.size
            if hasattr(pygame.image, "frombytes"):
                return pygame.image.frombytes(data, size, "RGBA")
            return pygame.image.fromstring(data, size, "RGBA")
    except Exception:
        # Final attempt with standard pygame load
        return pygame.image.load(str(path))


def _parse_bool(val: str | None, default: bool = False) -> bool:
    """Parse boolean from XML attribute string."""
    if val is None:
        return default
    return val.strip().lower() in ("true", "1", "yes")


def _parse_int(val: str | None, default: int = 0) -> int:
    """Parse integer from XML attribute string safely."""
    if val is None or not val.strip():
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


class AssetManager:
    """Central asset manager for Ultima III assets, tilesets, and definitions."""

    def __init__(
        self,
        assets_dir: str | Path | None = None,
        tileset: str | None = None,
        dungeon_view: str | None = None,
        vignettes: str | None = None,
        font: str | None = None,
    ) -> None:
        self.assets_dir: Path = self._resolve_assets_dir(assets_dir)
        # --font NAME: a UI_FONTS key (the message panel's font).
        ui_font = (font or DEFAULT_UI_FONT).lower()
        self.ui_font: str = ui_font if ui_font in UI_FONTS else DEFAULT_UI_FONT
        # --tiles NAME: a LAIRWARE_TILESETS key, or None for the default art.
        self.tileset: str | None = tileset
        # --dungeon NAME: a DUNGEON_VIEWS key (the dungeon screen's look).
        view = (dungeon_view or DEFAULT_DUNGEON_VIEW).lower()
        self.dungeon_view: str = view if view in DUNGEON_VIEWS else DEFAULT_DUNGEON_VIEW
        # --vignettes NAME: a VIGNETTE_SETS key (the event pictures).
        pics = (vignettes or DEFAULT_VIGNETTES).lower()
        self.vignettes: str = pics if pics in VIGNETTE_SETS else DEFAULT_VIGNETTES
        self.tiles: dict[str, list[pygame.Surface]] = {}
        # Keyed copies of solid sprites, for views outside the map
        # (overlay_sprite).
        self._overlay: dict[tuple[str, int], pygame.Surface] = {}
        # Lower-case names of the sprites (ENTITY_TILES and their aliases).
        self._sprite_names: set[str] = set(ENTITY_TILES) | {"troll", "avatar", "player"}
        self.tile_defs: dict[int, TileDef] = {}
        self.tile_defs_by_name: dict[str, TileDef] = {}

        # XML entity, equipment, vendor, and map definitions
        self.creatures: dict[str, CreatureDef] = CaseInsensitiveDict()
        self.weapons: dict[str, WeaponDef] = CaseInsensitiveDict()
        self.armors: dict[str, ArmorDef] = CaseInsensitiveDict()
        self.vendors: dict[str, VendorDef] = CaseInsensitiveDict()
        self.vendor_classes: dict[str, VendorClassDef] = {}
        self.map_defs: dict[int, MapDef] = {}

    @classmethod
    def _resolve_assets_dir(cls, custom_path: str | Path | None = None) -> Path:
        """Find the root assets directory across repo and runtime layouts."""
        candidates: list[Path] = []
        if custom_path:
            candidates.append(Path(custom_path))

        repo_root = Path(__file__).resolve().parent.parent
        cwd = Path.cwd()

        if getattr(sys, "frozen", False):
            # A packaged build (PyInstaller) carries its own assets beside
            # the package; never pick up an unrelated assets/ from the cwd.
            candidates.append(repo_root / "assets")
        candidates.extend([
            cwd / "src/main/resources/assets",
            cwd / "assets",
            repo_root / "src/main/resources/assets",
            repo_root / "assets",
        ])

        for candidate in candidates:
            if candidate.is_dir():
                return candidate.resolve()

        # Fallback to custom_path or default
        return Path(custom_path or "src/main/resources/assets").resolve()

    def resolve_path(self, *parts: str | Path) -> Path:
        """Resolve a path relative to assets_dir case-insensitively and normalized."""
        curr = self.assets_dir

        for part in parts:
            part_str = str(part).replace("\\", "/")
            segments = [s for s in part_str.split("/") if s and s != "."]

            for seg in segments:
                if seg == "..":
                    curr = curr.parent
                    continue

                direct = curr / seg
                if direct.exists():
                    curr = direct
                    continue

                # Case-insensitive search inside current directory
                matched = None
                seg_lower = seg.lower()
                if curr.is_dir():
                    try:
                        for entry in curr.iterdir():
                            if entry.name.lower() == seg_lower:
                                matched = entry
                                break
                    except (OSError, PermissionError):
                        pass

                if matched is not None:
                    curr = matched
                else:
                    curr = curr / seg

        return curr

    def load_tiles(self) -> None:
        """Read data/tiles.json, then slice the LairWare tile sheet."""
        self._load_tile_defs(self.resolve_path("data", "tiles.json"))
        self._load_lairware_sheet(self.tileset or DEFAULT_TILESET)

    def set_tileset(self, name: str) -> None:
        """Switch to tile set ``name`` (a LAIRWARE_TILESETS key) and reload
        the tiles now (the Settings screen). Unknown names raise ValueError
        and leave the tiles as they were."""
        name = name.lower()
        if name not in LAIRWARE_TILESETS:
            raise ValueError(
                f"Unknown tile set {name!r}; choose from {', '.join(LAIRWARE_TILESETS)}"
            )
        self.tileset = name
        if self.tile_defs:
            self._load_lairware_sheet(name)
        else:
            self.load_tiles()

    def _load_lairware_sheet(self, name: str) -> None:
        """Build every tile's frames from a LairWare sheet, scaled to TILE_SIZE.

        Animation follows LairWare's main loop (UltimaMain.c FullUpdate):
        TwiddleFlags/AnimateTiles swap the people, monsters, flags and ships
        with the cell beside them; ScrollThings scrolls water, lava, force
        fields and moongates; ExodusLights cycles Exodus through the four
        cells at column 5, rows 0-3. Every other tile is one still frame (the
        cell beside it is unrelated art). The sheets' variant art (Brigand
        ... Devil, cells 80-95) is not used: a monster always draws its base
        tile (user ruling 2026-12-04).
        """
        filename = LAIRWARE_TILESETS.get(name.lower())
        if filename is None:
            raise ValueError(
                f"Unknown tile set {name!r}; choose from {', '.join(LAIRWARE_TILESETS)}"
            )
        sheet = load_image_surface(self.resolve_path("graphics", "lairware", filename))
        cell_w, cell_h = sheet.get_width() // 12, sheet.get_height() // 16
        size = (TILE_SIZE, TILE_SIZE)
        # A solid set's sprites keep their black: they replace the tile
        # under them (SOLID_SPRITES).
        solid = sprites_solid(name)

        def raw(col: int, row: int, entity: bool) -> pygame.Surface:
            surf = sheet.subsurface(pygame.Rect(col * cell_w, row * cell_h, cell_w, cell_h)).copy()
            if surf.get_size() != size:
                surf = pygame.transform.scale(surf, size)
            if entity and not solid:
                surf.set_colorkey((0, 0, 0))
            return surf

        def scrolled(base: pygame.Surface, step: int) -> list[pygame.Surface]:
            # ScrollShape (UltimaGraphics.c:484-499): ScrollRect(0, amount)
            # moves the picture down, the bottom rows wrapping to the top
            # (the C64's $491B too).
            frames = []
            for off in range(0, TILE_SIZE, step):
                f = pygame.Surface(size)
                f.blit(base, (0, off))
                f.blit(base, (0, off - TILE_SIZE))
                if base.get_colorkey() is not None:  # an overlay moongate
                    f.set_colorkey((0, 0, 0))
                frames.append(f)
            return frames

        self.tiles.clear()
        self._overlay.clear()
        for index, tdef in self.tile_defs.items():
            if not 0 <= index < 64:
                continue
            entity = tdef.name.lower() in ENTITY_TILES
            col, row = (index // 16) * 2, index % 16
            first = raw(col, row, entity)
            if index == LW_EXODUS:
                frames = [raw(5, r, entity) for r in (3, 2, 1, 0)]
            elif index in LW_SCROLL_STEP:
                frames = scrolled(first, LW_SCROLL_STEP[index])
            elif index in LW_SWAPPED:
                frames = [first, raw(col + 1, row, entity)]
            else:
                frames = [first]
            self.tiles[tdef.name] = frames
        # LairWare draws a town's lone "I" (tile 46, no letter to its left,
        # right or above) as a door: the cell beside the I
        # (UltimaGraphics.c:585-597). Our map builder names those tiles
        # locked_door (the only door: Unlock turns it into the tile west of
        # it, UltimaMain.c:2428-2433); "door" keeps the art for old data.
        door = raw(5, 14, False)
        self.tiles["locked_door"] = [door]
        self.tiles["door"] = [door]
        # The EGA sheet's 'fire' (attack ball, cannon ball, fire field) is a
        # bare white dot. User 2026-12-02: draw combat's red orb instead, the
        # red twin of the sheet's cyan magic ball and the C64's red burst.
        if name.lower() == "ega" and self.tiles.get("fire"):
            from py_exodus.ui.hit_orb import HIT_ORB_COLOURS, draw_hit_orb

            dot = self.tiles["fire"][0]
            orb = pygame.Surface(dot.get_size())
            orb.fill((0, 0, 0))
            w, h = orb.get_size()
            draw_hit_orb(orb, (w // 2, h // 2), HIT_ORB_COLOURS["fire"], w / 16)
            if not solid:
                orb.set_colorkey((0, 0, 0))
            self.tiles["fire"] = [orb]

    def _load_tile_defs(self, path: Path) -> None:
        """Build the TileDef mapping from data/tiles.json."""
        self.tile_defs.clear()
        self.tile_defs_by_name.clear()

        for row in _read_json(path)["tiles"]:
            index = int(row["index"])
            name = row.get("name", "")
            rule = row.get("rule", "none")
            opaque = bool(row.get("opaque", False))

            # Derive attributes from rule
            attribs = RULE_ATTRIBS.get(rule.lower(), TileAttrib.NONE)

            # Derive combat map association
            combat_map_id = TILE_COMBAT_MAP_IDS.get(name.lower(), 37)
            combat_map_fname = COMBAT_MAPS.get(combat_map_id, "cnflct_g.json")

            tile_def = TileDef(
                index=index,
                name=name,
                rule=rule,
                opaque=opaque,
                attribs=attribs,
                combat_map_id=combat_map_id,
                combat_map_fname=combat_map_fname,
            )

            self.tile_defs[index] = tile_def
            self.tile_defs_by_name[name] = tile_def

    def get_tile_surface(self, name: str, frame: int = 0) -> pygame.Surface:
        """Get the pygame Surface for a tile name and animation frame."""
        if not self.tiles:
            self.load_tiles()

        if name not in self.tiles:
            aliases = {
                "troll": "giant",
                "avatar": "ranger",
                "player": "ranger",
            }
            if name.lower() in aliases and aliases[name.lower()] in self.tiles:
                name = aliases[name.lower()]
            else:
                raise KeyError(f"Tile name '{name}' not found in loaded texture atlas.")

        frames = self.tiles[name]
        if not frames:
            raise KeyError(f"No frames found for tile '{name}'.")

        # Modulo wrap-around so animations can simply pass incrementing tick counts
        return frames[frame % len(frames)]

    def overlay_sprite(self, name: str, frame: int = 0) -> pygame.Surface:
        """A sprite with black see-through, whatever the set's rule: for a
        figure drawn off the map and combat views (the roster and Ztats
        portraits, the dungeon's 3D view, the title demo). Terrain comes
        back as it is."""
        surf = self.get_tile_surface(name, frame)
        if surf.get_colorkey() is not None or name.lower() not in self._sprite_names:
            return surf
        key = (name, frame % len(self.tiles.get(name) or [surf]))
        hit = self._overlay.get(key)
        if hit is None:
            hit = surf.copy()
            hit.set_colorkey((0, 0, 0))
            self._overlay[key] = hit
        return hit

    def get_tile_by_index(self, index: int) -> TileDef:
        """Get TileDef by numeric index."""
        if not self.tile_defs:
            self.load_tiles()

        if index not in self.tile_defs:
            raise KeyError(f"Tile index {index} not found in tileset.")

        return self.tile_defs[index]

    def get_tile_by_name(self, name: str) -> TileDef | None:
        """Get TileDef by tile name."""
        if not self.tile_defs:
            self.load_tiles()

        return self.tile_defs_by_name.get(name)

    def load_all(self) -> None:
        """Load the tile sheet and every game definition."""
        self.load_tiles()
        self.load_definitions()

    def load_definitions(self) -> None:
        """Read the creatures, maps and shops (assets/data) and build the
        weapon and armour rules (entities/gear.py)."""
        self._load_creatures()
        self._load_gear()
        self._load_maps()
        self._load_shops()

    def _load_creatures(self, path: Path | None = None) -> None:
        self.creatures.clear()
        for row in _read_json(path or self.resolve_path("data", "creatures.json"))["creatures"]:
            c = CreatureDef(
                id=int(row["id"]),
                name=row.get("name", ""),
                tile=row.get("tile", ""),
                basehp=int(row.get("basehp", 48)),
                hp=int(row.get("hp", row.get("basehp", 48))),
                exp=int(row.get("exp", 0)),
                wont_attack=bool(row.get("wont_attack", False)),
                no_chest=bool(row.get("no_chest", False)),
                poisons=bool(row.get("poisons", False)),
                can_move_onto_avatar=bool(row.get("can_move_onto_avatar", False)),
                undead=bool(row.get("undead", False)),
                sails=bool(row.get("sails", False)),
                swims=bool(row.get("swims", False)),
            )
            if c.tile:
                self.creatures[c.tile.lower()] = c
            if c.name:
                self.creatures[c.name.lower()] = c

    def _load_gear(self) -> None:
        from py_exodus.c64_text import ARMOUR_NAMES, WEAPON_NAMES
        from py_exodus.constants import ArmorType, WeaponType
        from py_exodus.entities.gear import (
            LOST_WHEN_THROWN,
            MISSILE_RANGE,
            RANGED_WEAPONS,
        )

        self.weapons.clear()
        for wt in WeaponType:
            self.weapons[wt.name] = WeaponDef(
                type=wt.name,
                name=WEAPON_NAMES[wt],
                range=MISSILE_RANGE if wt in RANGED_WEAPONS else 1,
                lose_when_ranged=wt in LOST_WHEN_THROWN,
            )
        self.armors.clear()
        for at in ArmorType:
            self.armors[at.name] = ArmorDef(type=at.name, name=ARMOUR_NAMES[at])

    def _load_maps(self, path: Path | None = None) -> None:
        self.map_defs.clear()
        for row in _read_json(path or self.resolve_path("data", "maps.json"))["maps"]:
            m_def = MapDef(
                id=int(row["id"]),
                map_type=row.get("type", "world"),
                fname=row.get("fname", ""),
                width=int(row.get("width", 64)),
                height=int(row.get("height", 64)),
                levels=int(row.get("levels", 1)),
                border_behavior=row.get("border_behavior", "exit"),
                music=row.get("music", ""),
                no_line_of_sight=bool(row.get("no_line_of_sight", False)),
                tileset=row.get("tileset", "base"),
                portals=[
                    PortalDef(
                        x=p["x"], y=p["y"], dest_map_id=p["dest"], z=p.get("z", 0),
                        start_x=p.get("start_x", 0), start_y=p.get("start_y", 0),
                        name=p.get("name"), message=p.get("message"), transport=p.get("transport"),
                    )
                    for p in row.get("portals", ())
                ],
                moongates=[
                    MoongateDef(name=g.get("name", ""), phase=g["phase"], x=g["x"], y=g["y"])
                    for g in row.get("moongates", ())
                ],
                labels=[
                    LabelDef(name=lb.get("name", ""), x=lb["x"], y=lb["y"], z=lb.get("z", 0))
                    for lb in row.get("labels", ())
                ],
            )
            self.map_defs[m_def.id] = m_def

    @staticmethod
    def _shop_item(row: dict, vendor_type: str) -> VendorItemDef:
        return VendorItemDef(
            choice=row.get("choice", ""),
            item_type=row.get("type", vendor_type),
            price=int(row.get("price", 0)),
            quantity=int(row.get("quantity", 0)),
            weapon_type=row.get("weapon"),
            armor_type=row.get("armor"),
            heal_type=row.get("heal"),
            guild_item_type=row.get("guild"),
            description=row.get("line"),
        )

    def _load_shops(self, path: Path | None = None) -> None:
        """data/shops.json: each shop's town, stand and wares. A class's
        ``items`` serve every shop of it that lists none of its own."""
        self.vendors.clear()
        self.vendor_classes.clear()
        data = _read_json(path or self.resolve_path("data", "shops.json"))
        for class_type, cls in data["classes"].items():
            catalog = [self._shop_item(r, class_type) for r in cls.get("items", ())]
            shops: list[VendorDef] = []
            for row in cls["shops"]:
                v = VendorDef(
                    id=row["town"],
                    vendor_type=row.get("type", class_type),
                    start_x=int(row["x"]),
                    start_y=int(row["y"]),
                    items=[self._shop_item(r, class_type) for r in row["items"]] if "items" in row else list(catalog),
                )
                shops.append(v)
                self.vendors[f"{v.id.lower()}_{v.vendor_type.lower()}"] = v
                self.vendors[f"{v.id.lower()}_{v.start_x}_{v.start_y}"] = v
            self.vendor_classes[class_type] = VendorClassDef(
                type=class_type, item_catalog=catalog, vendors=shops,
            )

    def get_creature(self, name_or_tile: str) -> CreatureDef | None:
        """Look up CreatureDef by name or tile (case-insensitive)."""
        if not self.creatures:
            self.load_definitions()
        return self.creatures.get(name_or_tile)

    def get_weapon(self, name_or_type: str) -> WeaponDef | None:
        """Look up WeaponDef by name or type (case-insensitive)."""
        if not self.weapons:
            self.load_definitions()
        return self.weapons.get(name_or_type)

    def get_armor(self, name_or_type: str) -> ArmorDef | None:
        """Look up ArmorDef by name or type (case-insensitive)."""
        if not self.armors:
            self.load_definitions()
        return self.armors.get(name_or_type)


    def get_vendor(self, map_id: str | int, x: int, y: int) -> VendorDef | None:
        """Find vendor by map id/name and starting coordinates."""
        if not self.vendors:
            self.load_definitions()
        mid = int(map_id) if isinstance(map_id, str) and map_id.isdigit() else map_id
        map_str = (
            MAP_ID_TO_NAME.get(mid, str(mid))
            if isinstance(mid, int)
            else str(mid)
        ).upper()
        key = f"{map_str.lower()}_{x}_{y}"
        if key in self.vendors:
            return self.vendors[key]
        for vc in self.vendor_classes.values():
            for v in vc.vendors:
                if v.id.upper() == map_str and v.start_x == x and v.start_y == y:
                    return v
        return None

    def get_vendors_for_map(self, map_id: str | int) -> list[VendorDef]:
        """Find all vendors located in a map."""
        if not self.vendors:
            self.load_definitions()
        mid = int(map_id) if isinstance(map_id, str) and map_id.isdigit() else map_id
        map_str = (
            MAP_ID_TO_NAME.get(mid, str(mid))
            if isinstance(mid, int)
            else str(mid)
        ).upper()
        results: list[VendorDef] = []
        for vc in self.vendor_classes.values():
            for v in vc.vendors:
                if v.id.upper() == map_str:
                    results.append(v)
        return results


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Game data not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))
