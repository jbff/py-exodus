"""Asset management, texture atlas parsing, EGA tile slicing, and resource resolution."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
import sys
from pathlib import Path

import pygame

from py_exodus.constants import TILE_SIZE, TileAttrib, TileEffect, TileSpeed
from py_exodus.entities.defs import (
    ArmorDef,
    CaseInsensitiveDict,
    ConstraintDef,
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

# Maps enum name to integer map ID (matching classic Ultima III and maps.xml)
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

# Java exodus/Constants.java:47-71 — the Maps enum display labels, verbatim.
# Java prints the enum label ("Entering " + m.getLabel() + "!",
# GameScreen.java:334), NOT a maps.xml name attribute (the Java maps.xml has
# no name attributes either). The port's GameMap.name stays the enum KEY
# (MAP_ID_TO_NAME), so entry screens needing the player-facing town name use
# this table (playtest-1 fix batch, item 3).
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

# Rule movement speeds (Java Constants.java:190-210 TileRule table):
# swamp SLOW 1-in-8; brush VSLOW 1-in-4; hills plus the field rules
# (poison/energy/fire/lava) VVSLOW 1-in-2. Everything else is FAST.
RULE_SPEEDS: dict[str, TileSpeed] = {
    "swamp": TileSpeed.SLOW,
    "brush": TileSpeed.VSLOW,
    "hills": TileSpeed.VVSLOW,
    "poison": TileSpeed.VVSLOW,
    "energy": TileSpeed.VVSLOW,
    "fire": TileSpeed.VVSLOW,
    "lava": TileSpeed.VVSLOW,
}

# Rule effects (Java Constants.java:190-210 TileRule table).
RULE_EFFECTS: dict[str, TileEffect] = {
    "swamp": TileEffect.POISON,
    "poison": TileEffect.POISON,
    "energy": TileEffect.ELECTRICITY,
    "fire": TileEffect.FIRE,
    "lava": TileEffect.LAVA,
}

# Tile name to combat map ID mapping (matching Java TileSet rules)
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
        return not bool(self.attribs & TileAttrib.UNWALKABLE)

    @property
    def living(self) -> bool:
        """Check if tile represents a living creature or person."""
        return bool(self.attribs & TileAttrib.LIVINGTHING)

    @property
    def swimmable(self) -> bool:
        """Check if tile is water/swimmable."""
        return bool(self.attribs & TileAttrib.SWIMMABLE)

    @property
    def sailable(self) -> bool:
        """Check if tile can be sailed on with a ship."""
        return bool(self.attribs & TileAttrib.SAILABLE)

    @property
    def dispelable(self) -> bool:
        """Check if tile is a field a Mark of Force can open passage through."""
        return bool(self.attribs & TileAttrib.DISPELABLE)

    @property
    def speed(self) -> TileSpeed:
        """Rule movement speed (Java Constants.java:217 TileRule.speed)."""
        return RULE_SPEEDS.get(self.rule, TileSpeed.FAST)

    @property
    def effect(self) -> TileEffect:
        """Rule effect (Java Constants.java:218 TileRule.effect)."""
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
    "lairware": "lairware.png",
    "apple2": "apple2.png",
    "c64": "c64.gif",
    "ega": "ega.png",
    "mcga": "mcga.png",
    "ultima5": "ultima5.png",
}


DEFAULT_TILESET = "ega"  # user 2026-11-22: closest to the old Java art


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
    "lairware": True,
    "apple2": True,
    "c64": True,
    "ega": True,
    "mcga": True,
    "ultima5": True,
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
    "ours": "the port's drawn close-ups (no shrine picture)",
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
        # Lower-case names of the sprites (ENTITY_TILES, the variants and
        # the aliases of either).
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
        """Parse tileset-base.xml, then slice the LairWare tile sheet."""
        xml_path = self.resolve_path("xml", "tileset-base.xml")
        if not xml_path.exists():
            raise FileNotFoundError(f"Tileset XML not found: {xml_path}")
        self._load_tileset_xml(xml_path)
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
        cell beside it is unrelated art). The variants (Brigand ... Devil,
        cells 80-95) are added under their own names.
        """
        from py_exodus.world.monster_variants import VARIANT_NAMES, VARIANT_TILE_INDEX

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
        for base, cells in VARIANT_TILE_INDEX.items():
            for vname, index in zip(VARIANT_NAMES[base], cells):
                col, row = (index // 16) * 2, index % 16
                self.tiles[vname.lower()] = [raw(col, row, True), raw(col + 1, row, True)]
                self._sprite_names.add(vname.lower())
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

    def _load_tileset_xml(self, xml_path: Path) -> None:
        """Parse tileset-base.xml and build TileDef mapping."""
        tree = ET.parse(xml_path)
        root = tree.getroot()

        self.tile_defs.clear()
        self.tile_defs_by_name.clear()

        for tile_elem in root.findall("tile"):
            idx_str = tile_elem.get("index")
            if idx_str is None:
                continue
            index = int(idx_str)
            name = tile_elem.get("name", "")
            rule = tile_elem.get("rule", "none")
            opaque = tile_elem.get("opaque", "false").lower() == "true"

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

    @property
    def solid_sprites(self) -> bool:
        """This tile set draws its sprites solid (SOLID_SPRITES)."""
        return sprites_solid(self.tileset)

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
        """Load tileset atlas and all XML entity and map definitions."""
        self.load_tiles()
        self.load_xml_definitions()

    def load_xml_definitions(self) -> None:
        """Parse creatures.xml, weapons.xml, armors.xml, maps.xml, and vendor.xml."""
        self._load_creatures_xml()
        self._load_weapons_xml()
        self._load_armors_xml()
        self._load_maps_xml()
        self._load_vendor_xml()

    def _load_creatures_xml(self, xml_path: Path | None = None) -> None:
        """Parse creatures.xml and populate self.creatures."""
        path = xml_path or self.resolve_path("xml", "creatures.xml")
        if not path.exists():
            raise FileNotFoundError(f"Creatures XML not found: {path}")

        tree = ET.parse(path)
        root = tree.getroot()

        self.creatures.clear()
        for elem in root.findall("creature"):
            basehp = _parse_int(elem.get("basehp"), 48)
            hp_val = _parse_int(elem.get("hp", elem.get("basehp")), basehp)
            c = CreatureDef(
                id=_parse_int(elem.get("id")),
                name=elem.get("name", ""),
                tile=elem.get("tile", ""),
                basehp=basehp,
                hp=hp_val,
                exp=_parse_int(elem.get("exp"), 0),
                # ``encounterSize`` is parsed-but-unused dead data in BOTH Java
                # and the GBC port — encounter counts roll per funcs5.c:1573-1608
                # (see CombatArena._spawn_monsters); kept for XML fidelity only.
                encounter_size=_parse_int(elem.get("encounterSize"), 1),
                level=_parse_int(elem.get("level"), 0),
                nes_exp=_parse_int(elem.get("nesExp"), 0),
                good=_parse_bool(elem.get("good")),
                wont_attack=_parse_bool(elem.get("wontattack")),
                is_walkable_over=_parse_bool(elem.get("isWalkableOver")),
                no_chest=_parse_bool(elem.get("nochest")),
                invincible=_parse_bool(elem.get("invincible")),
                undead=_parse_bool(elem.get("undead")),
                steals=elem.get("steals"),
                weak_against=elem.get("weakAgainst"),
                ranged=_parse_bool(elem.get("ranged")),
                ranged_hit_tile=elem.get("rangedhittile"),
                ranged_miss_tile=elem.get("rangedmisstile"),
                poisons=_parse_bool(elem.get("poisons")),
                sails=_parse_bool(elem.get("sails")),
                swims=_parse_bool(elem.get("swims")),
                camouflage=_parse_bool(elem.get("camouflage")),
                camouflage_tile=elem.get("camouflageTile"),
                can_move_onto_avatar=_parse_bool(elem.get("canMoveOntoAvatar")),
                casts=elem.get("casts"),
                divides=_parse_bool(elem.get("divides")),
                flies=_parse_bool(elem.get("flies")),
                force_of_nature=_parse_bool(elem.get("forceOfNature")),
                incorporeal=_parse_bool(elem.get("incorporeal")),
                leaves_tile=_parse_bool(elem.get("leavestile")),
                resists=elem.get("resists"),
                spawns_on_death=_parse_bool(elem.get("spawnsOnDeath")),
                teleports=_parse_bool(elem.get("teleports")),
            )
            if c.tile:
                self.creatures[c.tile.lower()] = c
            if c.name:
                self.creatures[c.name.lower()] = c

    def _load_weapons_xml(self, xml_path: Path | None = None) -> None:
        """Parse weapons.xml and populate self.weapons."""
        path = xml_path or self.resolve_path("xml", "weapons.xml")
        if not path.exists():
            raise FileNotFoundError(f"Weapons XML not found: {path}")

        tree = ET.parse(path)
        root = tree.getroot()

        self.weapons.clear()
        for elem in root.findall("weapon"):
            range_val = _parse_int(elem.get("range"), 1)
            abs_range = _parse_int(
                elem.get("absolute_range", elem.get("range")), range_val
            )

            constraints: list[ConstraintDef] = []
            for c_elem in elem.findall("constraint"):
                constraints.append(
                    ConstraintDef(
                        can_use=_parse_bool(c_elem.get("canuse"), True),
                        char_class=c_elem.get("class", "all"),
                    )
                )

            w = WeaponDef(
                type=elem.get("type", ""),
                name=elem.get("name", ""),
                abbr=elem.get("abbr", ""),
                range=range_val,
                absolute_range=abs_range,
                dmin=_parse_int(elem.get("dmin"), 0),
                dmax=_parse_int(elem.get("dmax"), 0),
                attack_through_objects=_parse_bool(elem.get("attackthroughobjects")),
                hit_tile=elem.get("hittile", "none"),
                leave_tile=elem.get("leavetile"),
                lose=_parse_bool(elem.get("lose")),
                lose_when_ranged=_parse_bool(elem.get("losewhenranged")),
                magic=_parse_bool(elem.get("magic")),
                miss_tile=elem.get("misstile"),
                returns=_parse_bool(elem.get("returns")),
                constraints=constraints,
            )
            if w.type:
                self.weapons[w.type.lower()] = w
            if w.name:
                self.weapons[w.name.lower()] = w

    def _load_armors_xml(self, xml_path: Path | None = None) -> None:
        """Parse armors.xml and populate self.armors."""
        path = xml_path or self.resolve_path("xml", "armors.xml")
        if not path.exists():
            raise FileNotFoundError(f"Armors XML not found: {path}")

        tree = ET.parse(path)
        root = tree.getroot()

        self.armors.clear()
        for elem in root.findall("armor"):
            constraints: list[ConstraintDef] = []
            for c_elem in elem.findall("constraint"):
                constraints.append(
                    ConstraintDef(
                        can_use=_parse_bool(c_elem.get("canuse"), True),
                        char_class=c_elem.get("class", "all"),
                    )
                )

            a = ArmorDef(
                type=elem.get("type", ""),
                name=elem.get("name", ""),
                defense=_parse_int(elem.get("defense"), 128),
                constraints=constraints,
            )
            if a.type:
                self.armors[a.type.lower()] = a
            if a.name:
                self.armors[a.name.lower()] = a

    def _load_maps_xml(self, xml_path: Path | None = None) -> None:
        """Parse maps.xml and populate self.map_defs."""
        path = xml_path or self.resolve_path("xml", "maps.xml")
        if not path.exists():
            raise FileNotFoundError(f"Maps XML not found: {path}")

        tree = ET.parse(path)
        root = tree.getroot()

        self.map_defs.clear()
        for elem in root.findall("map"):
            map_id = _parse_int(elem.get("id"))

            portals: list[PortalDef] = []
            for p_elem in elem.findall("portal"):
                portals.append(
                    PortalDef(
                        x=_parse_int(p_elem.get("x")),
                        y=_parse_int(p_elem.get("y")),
                        dest_map_id=_parse_int(p_elem.get("destmapid")),
                        z=_parse_int(p_elem.get("z"), 0),
                        start_x=_parse_int(p_elem.get("startx"), 0),
                        start_y=_parse_int(p_elem.get("starty"), 0),
                        start_level=_parse_int(p_elem.get("startlevel"), 0),
                        name=p_elem.get("name"),
                        exit_direction=p_elem.get("exitDirection"),
                        condition=p_elem.get("condition"),
                        save_location=_parse_bool(p_elem.get("savelocation")),
                        message=p_elem.get("message"),
                        transport=p_elem.get("transport"),
                    )
                )

            moongates: list[MoongateDef] = []
            for m_elem in elem.findall("moongate"):
                moongates.append(
                    MoongateDef(
                        name=m_elem.get("name", ""),
                        phase=_parse_int(m_elem.get("phase")),
                        x=_parse_int(m_elem.get("x")),
                        y=_parse_int(m_elem.get("y")),
                    )
                )

            labels: list[LabelDef] = []
            for l_elem in elem.findall("label"):
                labels.append(
                    LabelDef(
                        name=l_elem.get("name", ""),
                        x=_parse_int(l_elem.get("x")),
                        y=_parse_int(l_elem.get("y")),
                        z=_parse_int(l_elem.get("z"), 0),
                    )
                )

            m_def = MapDef(
                id=map_id,
                map_type=elem.get("type", "world"),
                fname=elem.get("fname", ""),
                width=_parse_int(elem.get("width"), 64),
                height=_parse_int(elem.get("height"), 64),
                levels=_parse_int(elem.get("levels"), 1),
                border_behavior=elem.get("borderbehavior", "exit"),
                music=elem.get("music", ""),
                no_line_of_sight=_parse_bool(elem.get("nolineofsight")),
                tileset=elem.get("tileset", "base"),
                tilemap=elem.get("tilemap", "base"),
                portals=portals,
                moongates=moongates,
                labels=labels,
            )
            self.map_defs[map_id] = m_def

    @staticmethod
    def _parse_vendor_item(elem: ET.Element, fallback_type: str = "") -> VendorItemDef:
        """Parse a VendorItemDef from an item XML element."""
        return VendorItemDef(
            choice=elem.get("choice", ""),
            item_type=elem.get("type", fallback_type),
            name=elem.get("name", ""),
            price=_parse_int(elem.get("price")),
            quantity=_parse_int(elem.get("quant")),
            weapon_type=elem.get("weaponType"),
            armor_type=elem.get("armorType"),
            heal_type=elem.get("healType"),
            guild_item_type=elem.get("guildItemType"),
            description=elem.get("description"),
            room_x=_parse_int(elem.get("x")),
            room_y=_parse_int(elem.get("y")),
            hidden=_parse_bool(elem.get("hidden")),
        )

    def _load_vendor_xml(self, xml_path: Path | None = None) -> None:
        """Parse vendor.xml and populate self.vendors and self.vendor_classes."""
        path = xml_path or self.resolve_path("xml", "vendor.xml")
        if not path.exists():
            raise FileNotFoundError(f"Vendor XML not found: {path}")

        tree = ET.parse(path)
        root = tree.getroot()

        self.vendors.clear()
        self.vendor_classes.clear()

        for class_elem in root.findall("vendorClass"):
            class_type = class_elem.get("type", "")
            music = class_elem.get("music", "SHOPPING")

            item_catalog: list[VendorItemDef] = [
                self._parse_vendor_item(i_elem, class_type)
                for i_elem in class_elem.findall("item")
            ]

            vendor_list: list[VendorDef] = []
            for v_elem in class_elem.findall("vendor"):
                v_items: list[VendorItemDef] = [
                    self._parse_vendor_item(i_elem, class_type)
                    for i_elem in v_elem.findall("item")
                ]

                if not v_items and item_catalog:
                    v_items = list(item_catalog)

                v = VendorDef(
                    id=v_elem.get("id", ""),
                    name=v_elem.get("name", ""),
                    owner=v_elem.get("owner", ""),
                    vendor_type=v_elem.get("type", class_type),
                    start_x=_parse_int(v_elem.get("startX")),
                    start_y=_parse_int(v_elem.get("startY")),
                    generic_field1=v_elem.get("genericField1"),
                    items=v_items,
                )
                vendor_list.append(v)

                if v.owner:
                    self.vendors[v.owner.lower()] = v
                if v.name:
                    self.vendors[v.name.lower()] = v
                if v.id and v.vendor_type:
                    self.vendors[f"{v.id.lower()}_{v.vendor_type.lower()}"] = v
                if v.id and v.owner:
                    self.vendors[f"{v.id.lower()}_{v.owner.lower()}"] = v
                if v.id:
                    self.vendors[f"{v.id.lower()}_{v.start_x}_{v.start_y}"] = v
                    if v.id.lower() not in self.vendors:
                        self.vendors[v.id.lower()] = v

            self.vendor_classes[class_type] = VendorClassDef(
                type=class_type,
                music=music,
                item_catalog=item_catalog,
                vendors=vendor_list,
            )

            # Java VendorClassSet.java:48-56 — every vendor of a class holds a
            # reference back to its class (the sell flow reads the FULL class
            # item catalog through it).
            cls_def = self.vendor_classes[class_type]
            for v in vendor_list:
                v.vendor_class = cls_def

    def get_creature(self, name_or_tile: str) -> CreatureDef | None:
        """Look up CreatureDef by name or tile (case-insensitive)."""
        if not self.creatures:
            self.load_xml_definitions()
        return self.creatures.get(name_or_tile)

    def get_weapon(self, name_or_type: str) -> WeaponDef | None:
        """Look up WeaponDef by name or type (case-insensitive)."""
        if not self.weapons:
            self.load_xml_definitions()
        return self.weapons.get(name_or_type)

    def get_armor(self, name_or_type: str) -> ArmorDef | None:
        """Look up ArmorDef by name or type (case-insensitive)."""
        if not self.armors:
            self.load_xml_definitions()
        return self.armors.get(name_or_type)

    def get_map_def(self, id_or_name: int | str) -> MapDef | None:
        """Look up MapDef by map ID or filename/name."""
        if not self.map_defs:
            self.load_xml_definitions()
        if isinstance(id_or_name, int):
            return self.map_defs.get(id_or_name)
        if isinstance(id_or_name, str) and id_or_name.isdigit():
            return self.map_defs.get(int(id_or_name))
        query = str(id_or_name).strip().lower()
        query_stem = Path(query).stem.lower()
        if query.upper() in MAP_NAME_TO_ID:
            return self.map_defs.get(MAP_NAME_TO_ID[query.upper()])
        for m in self.map_defs.values():
            fname_stem = Path(m.fname).stem.lower()
            if (
                m.fname.lower() == query
                or (query_stem and fname_stem == query_stem)
            ):
                return m
        return None

    def get_vendor(self, map_id: str | int, x: int, y: int) -> VendorDef | None:
        """Find vendor by map id/name and starting coordinates."""
        if not self.vendors:
            self.load_xml_definitions()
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
            self.load_xml_definitions()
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
