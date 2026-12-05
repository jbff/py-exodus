"""Overworld exploration screen for Sosaria and Ambrosia."""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any

import pygame

from py_exodus import debug
from py_exodus.aura import AuraType
from py_exodus.combat.magic import prompt_cast_party
from py_exodus.constants import (
    BASE_HEIGHT,
    BASE_WIDTH,
    TILE_SIZE,
    Direction,
    MapType,
    Status,
    TileAttrib,
    TileEffect,
    Transport,
)
from py_exodus.entities.party import PartyDeathException, headwind, objects_on
from py_exodus import special_commands
from py_exodus.screens.base import BaseScreen
from py_exodus.screens.member_prompts import (
    prompt_ztats,
    prompt_hand,
    prompt_modify_order,
    prompt_ready_weapon,
    prompt_wear_armor,
    prompt_whose_item,
)
from py_exodus.screens.final import (
    prompt_insert_card,
)
from py_exodus.ui.renderer import WorldRenderer, can_move_to
from py_exodus.ui.stats_panel import StatsPanel
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_CYAN,
    EGA_BRIGHT_GREEN,
    EGA_BRIGHT_RED,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_WHITE,
    EGA_YELLOW,
    TextLog,
    get_hud_font,
)
from py_exodus.world.monster_variants import variant_at
from py_exodus.world import doors as door_module
from py_exodus.world import portal_entry
from py_exodus.world import tile_effects
from py_exodus.world import realtime
from py_exodus import audio as sfx

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager
    from py_exodus.entities.defs import CreatureDef
    from py_exodus.entities.party import Party
    from py_exodus.world.map import GameMap


#: LairWare BackGround (UltimaSpellCombat.c:797-810): the party's tile picks
#: a land fight's arena; any other tile is the grass arena.
LW_BACKGROUND_BY_PARTY_TILE: dict[str, int] = {
    "grass": 37,         # BASERES + 4, CONFLICT_GRASS (G)
    "brush": 34,         # BASERES + 1, CONFLICT_GRASS_BRUSH (B)
    "forest": 36,        # BASERES + 3, CONFLICT_GRASS_FOREST (F)
    "floor": 35,         # BASERES + 2, CONFLICT_BRICK_FLOOR (C)
    "energy_field": 35,  # tile 0x40
    "lava": 35,          # tile 0x42
}


def get_combat_map_id(
    creature: CreatureDef | str,
    creature_x: int,
    creature_y: int,
    party_x: int,
    party_y: int,
    transport: Transport,
    game_map: GameMap | None,
) -> int:
    """LairWare ``BackGround`` (UltimaSpellCombat.c:774-810).

    A pirate is fought ship to ship from the party's ship (S), else on the
    pirate arena (A). From the party's ship a sea monster is fought on Q and
    a land monster on R; a sea monster met from land on the shore (M).
    Every other fight takes its arena from the PARTY's own tile (grass G,
    brush B, forest F, floor/energy field/lava C, anything else G); Java's
    ``Context.getCombatMap`` used the creature's tile.
    """

    swims = getattr(creature, "swims", False) if not isinstance(creature, str) else False
    sails = getattr(creature, "sails", False) if not isinstance(creature, str) else False
    tile_name = getattr(
        creature, "tile", creature if isinstance(creature, str) else ""
    ).lower()
    pirate = sails or tile_name == "pirate"

    # BackGround's first tests (UltimaSpellCombat.c:778-781): a floor
    # monster is fought on the floor, a grass monster on grass, wherever the
    # party stands (a chest left by a beaten floor monster is not a floor).
    if tile_name == "floor":
        return 35  # BASERES + 2, CONFLICT_BRICK_FLOOR (C)
    if tile_name == "grass":
        return 37  # BASERES + 4, CONFLICT_GRASS (G)
    if transport == Transport.SHIP:
        if pirate:
            return 41  # BASERES + 8, CONFLICT_BOTH_SHIPS (S)
        if swims:
            return 39  # BASERES + 6, CONFLICT_SHIP (Q)
        return 40      # BASERES + 7, CONFLICT_SHIP_BOTTOM (R)
    if pirate:
        return 33      # BASERES, CONFLICT_SHIP_TOP (A)
    if swims:
        return 38      # BASERES + 5, CONFLICT_SHORE (M)

    party_tile = game_map.get_tile(party_x, party_y) if game_map is not None else None
    name = str(getattr(party_tile, "name", "") or "").lower()
    return LW_BACKGROUND_BY_PARTY_TILE.get(name, 37)


# --- moveObjects creature-half helpers (Java objects/BaseMap.java:421-610) --- #

# Original U3 monster table size (LairWare UltimaMisc.c:1148, 32 slots).
MAX_WANDERERS = 32

_DIRECTION_VALUES = (Direction.WEST, Direction.NORTH, Direction.EAST, Direction.SOUTH)

#: Letters with no branch here that LairWare refuses with a beep off the
#: dungeon: Descend and Klimb are What2 (UltimaMain.c:1391, 2015), Ignite
#: NotHere (1959).
_BEEP_LETTERS = frozenset({pygame.K_d, pygame.K_i, pygame.K_k})


def get_relative_direction_mask(
    width: int, height: int, to_x: int, to_y: int, from_x: int, from_y: int
) -> int:
    """Java ``util/Utils.java:359-401`` ``getRelativeDirection`` — the mask of
    directions leading from (from_x, from_y) toward (to_x, to_y), with the
    same wrap adjustments the Java helper applies (which, as there, reuse
    ``width`` for the Y axis)."""

    def _shortest(f: int, t: int, span: int) -> int:
        if abs(f - t) > abs(f + span - t):
            return f + span
        if abs(f - t) > abs(f - span - t):
            return f - span
        return f

    from_x = _shortest(from_x, to_x, width)
    # Java quirk (Utils.java:371-376 / 328-332): the Y wrap compares against
    # width-sized shifts but shifts by height — identical outcomes on square
    # maps, so this port compares and shifts with width for both axes.
    from_y = _shortest(from_y, to_y, width)

    dirmask = 0
    dx = from_x - to_x
    dy = from_y - to_y
    if dx < 0:
        dirmask |= Direction.EAST.mask
    elif dx > 0:
        dirmask |= Direction.WEST.mask
    if dy < 0:
        dirmask |= Direction.SOUTH.mask
    elif dy > 0:
        dirmask |= Direction.NORTH.mask
    return dirmask


def movement_distance(
    width: int, height: int, from_x: int, from_y: int, to_x: int, to_y: int
) -> int:
    """Java ``util/Utils.java:314-357`` ``movementDistance`` — the directional
    walk-step count between two tiles over the wrap seams."""

    def _shortest(f: int, t: int, span: int) -> int:
        if abs(f - t) > abs(f + span - t):
            return f + span
        if abs(f - t) > abs(f - span - t):
            return f - span
        return f

    from_x = _shortest(from_x, to_x, width)
    # Java quirk (Utils.java:328-332): compares against width, shifts by
    # height — equal outcomes on square maps; width is used for both here.
    from_y = _shortest(from_y, to_y, width)

    dirmask = get_relative_direction_mask(width, height, to_x, to_y, from_x, from_y)

    dist = 0
    while from_x != to_x or from_y != to_y:
        if from_x != to_x:
            from_x = from_x - 1 if dirmask & Direction.WEST.mask else from_x + 1
            dist += 1
        if from_y != to_y:
            from_y = from_y - 1 if dirmask & Direction.NORTH.mask else from_y + 1
            dist += 1
    return dist


def direction_by_mask(mask: int) -> Direction | None:
    """Java ``Constants.java:360-368`` ``getByMask`` — the single direction
    matching an exactly-one-bit mask."""
    for d in _DIRECTION_VALUES:
        if d.mask == mask:
            return d
    return None


def random_valid_direction(mask: int) -> Direction | None:
    """Java ``Constants.java:319-333`` ``getRandomValidDirection`` — a random
    direction among the masked set, value order."""
    valid = [d for d in _DIRECTION_VALUES if mask & d.mask]
    if not valid:
        return None
    return random.choice(valid)


def can_creature_move_on(tile, creature) -> bool:
    """Java ``objects/BaseMap.java:700-717`` ``canCreatureMoveOn``."""
    if creature.sails:
        return bool(tile.attribs & TileAttrib.SAILABLE)
    if creature.swims:
        return bool(tile.attribs & TileAttrib.SWIMMABLE)
    if creature.flies:
        return not bool(tile.attribs & TileAttrib.UNFLYABLE)
    if bool(tile.attribs & TileAttrib.CREATUREUNWALKABLE):
        return False
    return creature.incorporeal or not bool(tile.attribs & TileAttrib.UNWALKABLE)


def has_ship_object_at(party, x: int, y: int) -> bool:
    """Java ``objects/BaseMap.java:786-793`` ``hasShipObjectAt`` — a frigate
    object sits on that tile. Java matches a tile carrying TileRule.ship;
    "frigate" is the only rule-"ship" tile (tileset-base.xml:13), so the
    exact name equals the rule check."""
    return any(
        str(obj.get("tile", "")).lower() == "frigate"
        and obj.get("x") == x
        and obj.get("y") == y
        for obj in party.dynamic_objects
    )



# --- Overworld HUD sky strip (Java GameScreen.java:180-196) ------------------ #
# On Sosaria (map id 0) Java draws two moon-phase icons (Trammel and Felucca),
# the "Wind <direction>" text, the aura label while active, and "Hull: N" when
# on a ship. Port adaptation (documented per the strip ruling): the phase atlas
# icons become clipped circle-with-shadow EGA glyphs and the wind/aura text
# keeps the port's font-drawn text style. Hull is NOT duplicated here — the
# stats panel transport row already carries "SHIP (HULL:n)".
# User ruling 2026-11-22: the wind reads "Wind NORTH" etc., no arrow glyph.

# The wind's re-roll and clock live in world/realtime.py (LairWare DoWind).


def sky_strip_texts(
    wind_direction: "Direction | None",
    trammel_phase: int,
    felucca_phase: int,
    aura: "AuraType | None" = None,
) -> list[str]:
    """Text lines of the sky strip (wind + moons, plus the aura label first
    when active — Java GameScreen.java:184,188-189). USER-DIRECTED GBC-RULES
    DEVIATION (2026-11-14): a None (becalmed) wind displays as "Wind CALM"
    with no arrow."""
    texts: list[str] = []
    if aura is not None and aura != AuraType.NONE:
        texts.append(aura.name)
    if wind_direction is None:
        texts.append("CALM WINDS")  # C64 $4CC0
    else:
        texts.append(f"{wind_direction.name} WIND")  # C64 $4CD7-$4D18
    return texts


def draw_moon_glyph(
    surface: pygame.Surface,
    cx: int,
    cy: int,
    radius: int,
    phase: int,
    lit_color: tuple[int, int, int] = EGA_WHITE,
    dark_color: tuple[int, int, int] = EGA_DARK_GRAY,
) -> None:
    """One 8-phase moon glyph clipped to its disc (Java draws the phase_0..7
    atlas icons; the port renders a circle-with-shadow glyph from EGA colors).
    Phase 0 is new moon (fully dark disc), 4 is full — the same counting the
    Dawn double-new-moon gate restriction uses."""

    def _rgba(c: tuple[int, int, int]) -> tuple[int, int, int, int]:
        return (c[0], c[1], c[2], 255)

    size = 2 * radius + 3
    glyph = pygame.Surface((size, size), pygame.SRCALPHA)
    center = (size // 2, size // 2)
    pygame.draw.circle(glyph, _rgba(lit_color), center, radius)
    # Dark shadow disc slides across: offset 0 = eclipsed (new moon), 2r =
    # fully clear (full moon); waxing phases shadow from the left, waning
    # from the right.
    mag = (0, radius // 2, radius, 2 * radius - 1, 0, 2 * radius - 1, radius, radius // 2)[
        phase % 8
    ]
    if phase % 8 != 4:
        # Phase 4 (full) skips the shadow entirely; phase 0 keeps its
        # centered shadow (mag 0) so the new moon is an eclipsed dark disc,
        # visually distinct from the fully lit full moon.
        from_left = phase % 8 < 4
        sx = center[0] - mag if from_left else center[0] + mag
        pygame.draw.circle(glyph, _rgba(dark_color), (sx, center[1]), radius)
    # Circular clip: everything outside the moon disc is removed.
    mask = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), center, radius)
    glyph.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(glyph, (cx - size // 2, cy - size // 2))


def moon_phases(moon_phase: int) -> tuple[int, int]:
    """Trammel and Felucca (0-7) from the party's 0..23 celestial phase."""
    return (min(7, moon_phase // 3), moon_phase % 8)


def sky_info(party: Any, trammel: int | None = None, felucca: int | None = None) -> dict[str, Any]:
    """What the right panel shows of the sky: the wind, both moons and an
    active aura. LairWare draws the moons and wind in its frame around the
    map (UltimaGraphics.c:89-133; DrawMoonGateStuff, UltimaMisc.c:1510-1550;
    ShowWind, UltimaMain.c:3305-3340), never over it; py-exodus has no frame,
    so they sit in the panel. The moons only turn on Sosaria, so in towns,
    castles and on Ambrosia they show frozen."""
    if trammel is None or felucca is None:
        trammel, felucca = moon_phases(int(getattr(party, "moon_phase", 0)))
    return {
        "wind": party.wind_direction,
        "trammel": trammel,
        "felucca": felucca,
        "aura": party.aura.get_type(),
    }


class OverworldScreen(BaseScreen):
    """Exploration screen for the Sosaria world map and Ambrosia continent."""

    #: Where spells are cast from here (the Ztats window's spell chips).
    spell_map_type = "world"

    allows_quick_reference = True

    def __init__(
        self,
        party: Party,
        map_id: int | str = 0,
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        return_screen: BaseScreen | None = None,
        random_encounters: bool = True,
        world_state: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.party = party
        self.map_id = map_id
        self.asset_mgr = asset_mgr
        self.audio = audio
        self.random_encounters_enabled = random_encounters

        self.game_map: GameMap | None = None
        # Wandering overland creatures visible on Sosaria (declared before the
        # first map load so _load_world_map can purge stale fixtures)
        self.creatures: list[dict[str, Any]] = []
        # PushSosaria's copy of Sosaria's monsters and whirlpool while the
        # party is on Ambrosia (UltimaMisc.c:923-968); None otherwise.
        self._sosaria_creatures: list[dict[str, Any]] | None = None
        self._load_world_map()
        # Java GameScreen.java:280-330 restore-on-load: the Journey Onward
        # starter rebuilds the saved SOSARIA monsters onto the map before any
        # new wandering spawn. The map's own objects come back through
        # party.dynamic_objects (serialized with the party record).
        self._restore_world_state(world_state)

        self.anim_frame = 0
        # Peer Gem (P) view state (Java PeerGemInputAdapter, see gem_view).
        self.gem_view_active = False
        self.anim_timer = 0.0
        # LairWare's real-time clocks run from update(dt): the wind (DoWind,
        # on party.wind_clock) and the whirlpool (WhirlPool, gWhirlCtr:
        # a plain global, not saved, starting at 0).
        self._whirl_ctr = 0
        self._poll_clock = realtime.PollClock()
        # The main loop's idle count (UltimaMain.c:1040-1056), in polls.
        self._idle_polls = 0
        # FinishAll runs so far (_update_creatures), for the letter turn.
        self._finish_all_count = 0

        self.world_renderer = (
            WorldRenderer(asset_mgr) if asset_mgr is not None else None
        )
        self.stats_panel = StatsPanel(asset_mgr=self.asset_mgr)
        self.text_log = TextLog(
            max_lines=5, wrap_width=64, face=getattr(asset_mgr, "ui_font", None)
        )

        # Cannon fire in LairWare's order (Fire, UltimaMain.c:1523-1580;
        # moveshoot, UltimaMisc.c:1245-1278), played in game time as
        # combat.fx timelines: the steps of the latest shot (tests), the
        # timeline playing, and the monsters a shot destroyed, still drawn
        # until their burst is over.
        self.last_cannon_fx: list[Any] = []
        self._cannon_timeline: Any = None
        self._cannon_ghosts: list[dict[str, Any]] = []
        # LairWare shrine (world.shrine): the member at the shrine while its
        # picture is up, and the picture itself (loaded on first use).
        self.shrine_member: int | None = None
        # No arrival line: the C64 says nothing on Sosaria, and the wind is
        # on the sky strip (CALM WINDS / NORTH WIND, C64 $4CC0-$4D18).

    @property
    def moon_phase(self) -> int:
        """The combined 0..23 celestial phase, hosted on the party record so
        the move-driven clock (and its save round-trip) lives in one place."""
        return self.party.moon_phase

    @moon_phase.setter
    def moon_phase(self, val: int) -> None:
        self.party.moon_phase = val % 24

    @property
    def trammel_phase(self) -> int:
        return min(7, self.moon_phase // 3)

    @property
    def felucca_phase(self) -> int:
        return self.moon_phase % 8

    @property
    def moons(self) -> tuple[int, int]:
        return (self.trammel_phase, self.felucca_phase)

    @property
    def sky_strip_active(self) -> bool:
        """Sosaria and Ambrosia. LairWare ShowWind (UltimaMain.c:3305-3340)
        hides the wind only in dungeons and combat, and ValidTrans applies it
        to every ship, Ambrosia included (user report 2026-11-22: the wind
        steered there unseen). Java gated the HUD on Sosaria only."""
        return str(self.map_id) in ("0", "13")

    @property
    def moons_shown(self) -> bool:
        """Wherever the strip shows: LairWare's game frame always draws the
        moons (UltimaGraphics.c:133). They only TURN on Sosaria
        (MoonGateUpdate, UltimaMisc.c:1489-1491)."""
        return self.sky_strip_active

    def sky_strip_texts(self) -> list[str]:
        """The strip's text lines from the LIVE state: the phases come from
        self.trammel_phase / self.felucca_phase (the same properties the
        moongate routing reads) and the wind from party.wind_direction —
        never copies. Empty when the strip is not active."""
        if not self.sky_strip_active:
            return []
        return sky_strip_texts(
            self.party.wind_direction,
            self.trammel_phase,
            self.felucca_phase,
            aura=self.party.aura.get_type(),
        )

    def sky_info(self) -> dict[str, Any] | None:
        """The right panel's sky row; None where the strip isn't shown."""
        if not self.sky_strip_active:
            return None
        return sky_info(self.party, self.trammel_phase, self.felucca_phase)

    def _load_world_map(self) -> None:
        # A map switch drops every standing creature (wanderer or whirlpool
        # fixture).
        self.creatures.clear()
        if self.asset_mgr is None:
            return
        try:
            from py_exodus.world.loader import MapLoader

            loader = MapLoader(self.asset_mgr)
            loaded = loader.load_map(self.map_id)
            if hasattr(loaded, "width"):
                self.game_map = loaded
        except Exception:
            pass

        # Parked ships/horses belong to the map they were left on (LairWare
        # Push/PullSosaria; see Party.enter_surface_map).
        try:
            surface_id = int(self.map_id)
        except (TypeError, ValueError):
            surface_id = -1
        if hasattr(self.party, "enter_surface_map"):
            self.party.enter_surface_map(surface_id)
        if surface_id == 13:
            self._load_ambrosia_monsters()

        # LairWare's Sosaria has ONE whirlpool: LoadUltimaMap reads WhirlX,
        # WhirlY, WhirlDX, WhirlDY from the four bytes after the map grid
        # (UltimaMisc.c:913-917); the Sosaria resource (MAPS 420) holds
        # 47, 17, 1, 1. (Java added two, at (50, 13) and (17, 48).)
        if str(self.map_id) == "0":
            # PullSosaria (UltimaMisc.c:946-968): back from Ambrosia, the
            # Sosaria monsters and whirlpool are as they were left.
            stash = getattr(self, "_sosaria_creatures", None)
            if stash is not None:
                self.creatures = stash
                self._sosaria_creatures = None
                return
            self.creatures.append(self._lw_start_whirlpool())
        # A fresh Sosaria has no wanderers (user ruling Q28): LairWare's new
        # game copies the all-zero MONS 420 table (ResetSosaria,
        # UltimaMisc.c:779-786), and monsters arrive only by SpawnMonster's
        # 6-in-134 a turn (C64). Its 500 SpawnMonster calls (UltimaMain.c:
        # 2051-2058) follow only CreateNewMap, the "Kreate" random world.

    @staticmethod
    def _is_whirlpool(c: dict[str, Any]) -> bool:
        return str(c.get("tile_name") or c.get("tile") or "").lower() == "whirlpool"

    @staticmethod
    def _lw_start_whirlpool() -> dict[str, Any]:
        """The Sosaria whirlpool as the LairWare map resource starts it."""
        return {
            "name": "Whirlpool",
            "tile_name": "whirlpool",
            "tile": "whirlpool",
            "x": 47,
            "y": 17,
            "dir": [1, 1],
            "wontattack": True,
        }

    # LairWare monster tile index (Tiles.plist) -> creatures.xml tile key, for
    # the monster table Ambrosia loads with its map.
    _AMBROSIA_MONSTER_TILES: dict[int, str] = {
        10: "horse", 13: "serpent", 14: "squid", 15: "pirate", 16: "merchant",
        17: "jester", 18: "guard", 20: "fighter", 21: "cleric", 22: "wizard",
        23: "thief", 24: "orc", 25: "skeleton", 26: "giant", 27: "daemon",
        28: "pincher", 29: "dragon", 30: "balron",
    }

    def _load_ambrosia_monsters(self) -> None:
        """Ambrosia's monster table as live monsters.

        LairWare loads Ambrosia's 'MONS' resource with its map on every visit
        (LoadUltimaMap(421), UltimaMisc.c:861-901), so these monsters are back
        at their start tiles each time. On Ambrosia MoveMonsters takes the
        per-monster behaviour byte (UltimaMisc.c:1276-1330); every Ambrosia
        entry has 0xC0, which is ``goto moveoutside``: the Sosaria behaviour
        (close in, attack, pirates fire broadsides). A pirate fought from land
        leaves its ship (AttackCode, UltimaMain.c:1355-1357) — the only way
        off Ambrosia (the whirlpool takes only a ship). The port loaded them
        as frozen town people (Ambrosia is a "city" map in maps.xml); they
        move to the creature list here. The horses and the jester carry 0xC0
        too, so they hunt and fight like the rest ("hunts" overrides their
        creatures.xml wontattack; user ruling Q29).
        """
        if self.game_map is None:
            return
        keep = []
        for npc in list(getattr(self.game_map, "npcs", ()) or ()):
            key = self._AMBROSIA_MONSTER_TILES.get(getattr(npc, "tile_index", -1))
            if key is None:
                keep.append(npc)
                continue
            c_def = self.asset_mgr.get_creature(key) if self.asset_mgr else None
            self.creatures.append({
                "name": (c_def.name if c_def else key.capitalize()),
                "tile_name": key,
                "tile": key,
                "x": npc.x,
                "y": npc.y,
                # MONS 421 control byte 0xC0 for every entry (UltimaMisc.c:
                # 1276-1330 goto moveoutside): close in and attack.
                "hunts": True,
            })
        self.game_map.npcs = keep

    def on_enter(self) -> None:
        super().on_enter()
        # A shot still playing when a screen went over this one (a fight
        # the same turn) ends with its lines logged, silently.
        self.flush_cannon_fx(sound=False)
        # Classic AutoSave at each death and at a wipe, wherever the party
        # is (towns, dungeons and fights sit above this screen).
        self.party.autosave_hook = self.death_autosave
        # Back from another screen (the Book, a fight): the command wait
        # starts its idle count afresh (UltimaMain.c:1040).
        self._idle_polls = 0
        if not self.overlay_return:  # the Book leaves the music as it was
            self._play_overworld_music()
        # Purge any creature at the party's tile to prevent combat re-trigger
        # loops. Never the whirlpool: LairWare keeps it outside Monsters[]
        # (WhirlX/WhirlY), where nothing removes it.
        self.creatures = [
            c for c in self.creatures
            if self._is_whirlpool(c)
            or not (c.get("x") == self.party.x and c.get("y") == self.party.y)
        ]

    def place_song(self) -> int | None:
        """Sosaria's song; Ambrosia's ($0B: C64 $76A7, LairWare GoWhirlPool
        ``gSongNext = 0x0B``)."""
        if str(self.map_id) in ("13", "ambrosia"):
            return sfx.SONG_AMBROSIA
        return sfx.SONG_SOSARIA

    def _play_overworld_music(self) -> None:
        if self.audio is None:
            return
        self.play_place_song()

    def handle_event(self, event: pygame.event.Event) -> None:
        # Mouse wheel scrolls the shared text log back through history
        # (Java LogScrollPane affordance). The peer-gem view owns all input,
        # so the wheel neither scrolls nor closes it (GameScreen.java:1146-1152).
        if event.type == pygame.MOUSEWHEEL:
            if not self.gem_view_active:
                self.text_log.handle_wheel(event)
            return

        if event.type != pygame.KEYDOWN:
            return
        # Any key ends the main loop's wait (UltimaMain.c:1045-1047); the
        # next wait counts its 60 idle polls afresh.
        self._idle_polls = 0

        # A key during a cannon shot's playback skips it, and is swallowed
        # (as combat's skip): it never also moves the ship or fires again.
        # Autoplay never waits on a playback: its key ends it and acts.
        if self.cannon_fx_playing:
            self.flush_cannon_fx()
            if not realtime.autoplay_on(self):
                return

        # Java PeerGemInputAdapter.keyUp (GameScreen.java:1146-1152): while
        # the gem view is up it owns ALL input; any key closes it and
        # restores the timer, with no turn passing.
        if self.gem_view_active:
            self.gem_view_active = False
            return

        # LairWare DoStats (UltimaMacIF.c:1385-1395): Ztats waits in its own
        # loop (``while (gStatsActive) { GetKeyMouse(1); if (gKeyPress)
        # gStatsActive = FALSE; }``), so nothing in the world acts while it
        # is up and the key that ends it, any key, is swallowed.
        if self.stats_panel.inspect_index is not None:
            self.stats_panel.inspect_index = None
            return

        if self.text_log.is_waiting_for_input:
            self.text_log.handle_event(event)
            self._settle_letter_turn()
            return

        # PageUp/PageDown always scroll the text log back (arrow keys scroll
        # only inside the log's own prompt handling, when they cannot act as
        # direction/command answers).
        if self.text_log.handle_scroll_key(event.key):
            return

        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): debug cheat harness
        # (GBC cheat.c:768-825 docheat) — F10 opens the cheat menu, only
        # when the game runs with --debug. Non-debug F10 stays inert.
        if debug.DEBUG_MODE and event.key == pygame.K_F10:
            debug.open_cheat_menu(self.text_log, self.party)
            return

        # Directional Movement: Arrow keys and Keypad ONLY (no WASD)
        # LairWare main loop (UltimaMain.c:1057-1059): ``LetterCommand();
        # Routine6E35();`` -- every letter ends the turn once, whatever the
        # command did; _settle_letter_turn adds it when the command didn't.
        if pygame.K_a <= event.key <= pygame.K_z:
            self._letter_turn = (self.party.moves, self.map_id, self._finish_all_count)
        if event.key in (pygame.K_UP, pygame.K_KP8):
            self._move_avatar(Direction.NORTH)
        elif event.key in (pygame.K_DOWN, pygame.K_KP2):
            self._move_avatar(Direction.SOUTH)
        elif event.key in (pygame.K_LEFT, pygame.K_KP4):
            self._move_avatar(Direction.WEST)
        elif event.key in (pygame.K_RIGHT, pygame.K_KP6):
            self._move_avatar(Direction.EAST)
        elif event.key == pygame.K_SPACE:
            self._pass_turn()
        # Complete Ultima III Alphabetical Commands A-Z:
        elif event.key == pygame.K_a:
            self._prompt_attack_overworld()
        elif event.key == pygame.K_b:
            # Java GameScreen.java:578-580 — B runs board() and falls through
            # the keyUp tail, so every board attempt consumes a turn.
            self._board_transport()
            self._consume_pass_turn()
        elif event.key == pygame.K_c:
            self._prompt_cast()
        elif event.key == pygame.K_e:
            self._enter_portal()
        elif event.key == pygame.K_f:
            # LairWare Fire (UltimaMain.c:1523-1528): only aboard a ship;
            # otherwise "Fire <-WHAT?" (What2), and the turn passes.
            if self.party.transport == Transport.SHIP:
                self._prompt_fire_cannons()
            else:
                self.text_log.add_message("Fire <-WHAT?")
                self.error_tone()  # What2, UltimaMain.c:1527
                self._consume_pass_turn()
        elif event.key == pygame.K_g:
            self._get_chest()
        elif event.key == pygame.K_h:
            self._prompt_hand_equipment()
        elif event.key == pygame.K_j:
            self._join_gold()
        elif event.key == pygame.K_l:
            # LairWare LetterCommand (UltimaMain.c:1179): L is Look.
            self._look()
        elif event.key == pygame.K_m:
            self._prompt_modify_order()
        elif event.key == pygame.K_n:
            self._negate_time()
        elif event.key == pygame.K_o:
            self._prompt_other()
        elif event.key == pygame.K_p:
            self._peer_gem()
        elif event.key == pygame.K_q:
            self._save_game()
        elif event.key == pygame.K_r:
            self._prompt_ready_weapon()
        elif event.key == pygame.K_s:
            # LairWare LetterCommand (UltimaMain.c:1186): S is Steal (user
            # ruling 2026-11-25, ledger C-23; Java's Search is gone).
            special_commands.steal_flow(
                self.text_log, self.party, self.party.x, self.party.y, self.game_map
            )
        elif event.key == pygame.K_t:
            self._talk()
        elif event.key == pygame.K_u:
            self._unlock()
        elif event.key == pygame.K_v:
            self._toggle_volume()
        elif event.key == pygame.K_w:
            self._prompt_wear_armor()
        elif event.key == pygame.K_x:
            # Java GameScreen.java:584-596 — X has no early return; every
            # dismount press consumes a turn.
            self._exit_transport()
            self._consume_pass_turn()
        elif event.key == pygame.K_y:
            self._prompt_yell()
        elif event.key == pygame.K_z:
            self._toggle_zstats()
        else:
            # Java GameScreen.keyUp tail (GameScreen.java:628): every key that
            # has no explicit early return — including the unhandled D, I and
            # K — falls through to finishTurn(v.x, v.y) with no message.
            if event.key in _BEEP_LETTERS:
                self.error_tone()
            self._consume_pass_turn()
        self._settle_letter_turn()

    def _settle_letter_turn(self) -> None:
        """Once a letter command's prompts are done, take its turn if the
        command didn't (LairWare Routine6E35 after every LetterCommand,
        UltimaMain.c:1057-1059)."""
        mark = getattr(self, "_letter_turn", None)
        if mark is None or self.text_log.is_waiting_for_input:
            return
        self._letter_turn = None
        moves, map_id, finish_alls = mark
        # A command that left the map (Enter, a whirlpool) already set the
        # new one up; its turn is not replayed there. A command that pushed
        # a screen (a fight, a town, the Final screen) is not given a turn
        # underneath it: LW runs Routine6E35 only once the fight is over,
        # and a turn here would move the next attacker into a second fight.
        pushed = self.manager is not None and self.manager.current_screen is not self
        if self.is_finished or pushed or self.map_id != map_id:
            return
        if self.party.moves == moves:
            self._consume_pass_turn()
            return
        # The command took its turn itself (Get) through _finish_turn alone:
        # Routine6E35 still ends in FinishAll (UltimaMisc.c:1357-1401,
        # 1112-1130), so the monsters move and stopped time counts down,
        # once (T-28).
        if self._finish_all_count == finish_alls and not self.party.is_party_dead():
            self._update_creatures()

    def _consume_pass_turn(self) -> None:
        """Java GameScreen.keyUp tail (GameScreen.java:628): finishTurn on the
        party's tile, with no message. Used by the unhandled-key fall-through
        and by handled keys that Java lets reach the tail (Q, Z, H, P, N, V)."""
        # No standing tile effect: LairWare hurts only on the step onto lava
        # (ValidDir, UltimaMain.c:3194-3207).
        self._finish_turn(None)
        self._update_creatures()

    def _pass_turn(self) -> None:
        """Pass turn in place without moving avatar.

        Java truth: ``GameScreen.java:624-628`` — the pass key ends the key
        handler with ``finishTurn(v.x, v.y)``, so passing consumes the turn
        and applies the rule effect of the party's tile exactly like a move.
        """
        self.text_log.add_message("Pass")  # Java GameScreen.java:626-627
        # No standing tile effect (LairWare ValidDir burns only on entry,
        # UltimaMain.c:3194-3207).
        self._finish_turn(None)
        self._update_creatures()

    def _toggle_zstats(self) -> None:
        """Z: LairWare Stats (UltimaMain.c:2592-2602) asks whose Ztats and
        shows that member only. The letter's turn (Routine6E35,
        UltimaMain.c:1057-1059) comes once, after the answer or Esc, through
        _settle_letter_turn. User ruling 2026-11-25: no paging."""
        prompt_ztats(self.text_log, self.stats_panel, self.party)

    def _prompt_cast(self) -> None:
        """Prompt active member to cast an overland spell."""
        prompt_cast_party(
            self.text_log,
            self.party,
            world_map=self.game_map,
            audio=self.audio,
            view_callback=self._show_vieda_view,
            occupied=self._dag_acron_taken,
        )

    def _dag_acron_taken(self, x: int, y: int) -> bool:
        """DAG ACRON never lands on a monster or a parked ship/horse/chest
        (LairWare keeps them in the map, so GetXYVal never matches there;
        UltimaSpellCombat.c:217-222)."""
        if any(c.get("x") == x and c.get("y") == y for c in self.creatures):
            return True
        return any(o.get("x") == x and o.get("y") == y for o in self.party.objects_on(self.game_map))

    def _show_vieda_view(self) -> None:
        """USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): VIEDA renders the
        peer-gem view (GBC menucmd.c:1379-1390; LW UltimaSpellCombat.c
        corroboration) through the SAME screen path as the P command —
        dopeergem(1) skips the spell branch's choosechar2 and gem decrement
        (menucmd.c:695-712 runs only for dopeergem(0)), so casting VIEDA
        opens the view without consuming a gem and without the "Peer at a
        Gem!" log. Java's spellView (SpellUtil.java:494-499) likewise hands
        input straight to the peer-gem adapter."""
        # The view owns input and the render override draws the gem picture.
        self.gem_view_active = True
        self.peer_song()

    def _get_chest(self) -> None:
        """GET: pick the opening member, then check ONLY the party's own tile
        (fix round 2 — final ruling).

        Java truth: ``exodus/SecondaryInputProcessor.java:126-160, 308-318`` —
        x/y is a per-event local copy; the G branch fires only when a member
        digit follows G, and on that event x/y are the unshifted
        ``currentX/currentY`` (arrows never reach ``getChest``). So the chest
        under the party's feet IS the openable chest — no direction step, no
        adjacency scan — and ``GameScreen.getChest`` (GameScreen.java:
        1036-1074) falls back to the chest *tile* at the same coordinates.
        Non-digit input logs NOTHING (Java falls through silently); the
        keydown still consumes a turn (SIP ``finishTurn`` at line 459, which
        passes the party's tile — so the tile-rule effect uses it too).
        """
        from py_exodus.assets import TileDef
        from py_exodus.world.chests import ChestNotFound, open_chest, take_chest_object

        def _on_who(who_str: str) -> None:
            member = self._parse_member(who_str)
            if member is None:
                # Non-digits fall through silently (Java), but the keydown
                # still consumes the turn at the party's tile (SIP:459).
                self.error_tone()  # No such player, UltimaMain.c:1598
                self._finish_turn(None)  # no standing effect (LW ValidDir)
                return
            # LairWare GetChest (UltimaMain.c:1600-1603): the opener must be
            # alive (CheckAlive: good or poisoned), else "INCAPACITATED!".
            if member.is_disabled():
                self.text_log.add_message("INCAPACITATED!")
                self.error_tone()  # Incap, UltimaSpellCombat.c:178
                self._finish_turn(None)
                return

            px, py = self.party.x, self.party.y
            try:
                take_chest_object(self.party, px, py, self.game_map)
            except ChestNotFound:
                # Java getChest: a chest *tile* under the party is replaced
                # with floor (GameScreen.java:1069-1071).
                tile = self.game_map.get_tile(px, py) if self.game_map else None
                if tile is None or getattr(tile, "rule", "") != "chest":
                    self.text_log.add_message("NOT HERE!")
                    self.error_tone()  # NotHere, UltimaMain.c:1612
                    self._finish_turn(None)  # no standing effect (LW ValidDir)
                    return
                self.game_map.set_tile(px, py, TileDef(index=3, name="floor"))

            # Task 2 death flow: a chest trap (gas) can leave the whole party
            # dead; route game over (Java GameScreen.java:444-446 partyDeath
            # → start screen). The chests pipeline does not currently raise —
            # the try/except is future-proofing for later tasks routing it
            # through PartyMember.apply_damage; the post-check covers both.
            try:
                for line in open_chest(self.party, member):
                    self.text_log.add_message(line)
            except PartyDeathException:
                pass
            if self.check_party_death():
                return
            self._finish_turn(None)  # no standing effect (LW ValidDir)

        self.text_log.add_message("GET CHEST!")  # C64 $5AB4
        self.text_log.prompt("PLR TO SEARCH-", callback=_on_who, single_char=True)

    def _join_gold(self) -> None:
        """JOIN GOLD: prompt a member 1-4 and pool every purse into theirs.

        Java truth: ``exodus/SecondaryInputProcessor.java:271-277`` — the J key
        logs ``JOIN GOLD> To party member? (1-4)`` and calls
        ``Party.poolGold(index)`` (Party.java:88-97); nothing is logged.
        """
        self.text_log.prompt(
            "Join gold to-",
            callback=self._pool_to_member,
            single_char=True,
        )

    def _pool_to_member(self, who_str: str) -> None:
        member = self._parse_member(who_str)
        if member is None:
            self.error_tone()  # No such player, UltimaMain.c:1985
            return  # non-digits fall through silently (Java)
        self.party.pool_gold(self.party.members.index(member))

    def _peer_gem(self) -> None:
        """PEER AT GEM: LairWare PeerGem (UltimaMain.c:2143-2159) asks whose
        gem; that member spends one and the map shows. The turn passes
        either way; closing the view costs none."""

        def _spent(_member) -> None:
            self.gem_view_active = True
            self.peer_song()

        prompt_whose_item(
            self.text_log, self.party, "Peer at gem!\nWHOSE GEM-", "gems",
            _spent, turn_callback=self._consume_pass_turn,
        )

    def _exit_transport(self) -> None:
        """Dismount horse or ship onto foot, persisting transport on map.

        Java truth: ``exodus/GameScreen.java:584-596`` — X while on a ship
        drops the frigate object on the tile and records it as
        ``Context.lastShip``.
        """
        # Java GameScreen.java:584-596 — X is silent on foot (it only resets
        # the transport and sets the avatar anim); the keyUp tail still ticks.
        if self.party.transport == Transport.FOOT:
            self.error_tone()  # X-it <-WHAT?, UltimaMain.c:2525
            return

        old_t = self.party.transport
        # LairWare Exit (UltimaMain.c:2523-2538): the craft is left only on
        # water or grass (tile value <= 4); anywhere else "Not here!". No
        # shoreline is needed to leave a ship.
        tile = self.game_map.get_tile(self.party.x, self.party.y) if self.game_map else None
        if tile is None or getattr(tile, "index", 99) > 1:
            self.text_log.add_message("NOT HERE!")
            self.error_tone()  # UltimaMain.c:2532
            return

        self.party.transport = Transport.FOOT
        if old_t == Transport.HORSE:
            self.party.dynamic_objects.append({"tile": "horse", "x": self.party.x, "y": self.party.y})
            self.text_log.add_message("X-it craft")
        else:
            existing = next(
                (
                    obj
                    for obj in self.party.dynamic_objects
                    if str(obj.get("tile", "")).lower() == "frigate"
                    and obj.get("x") == self.party.x
                    and obj.get("y") == self.party.y
                ),
                None,
            )
            if existing is None:
                ship = {"tile": "frigate", "x": self.party.x, "y": self.party.y}
                self.party.dynamic_objects.append(ship)
            else:
                ship = existing
            self.party.last_ship = ship
            self.text_log.add_message("X-it craft")

    def _board_transport(self) -> None:
        """Board the frigate or horse exactly on the party's tile (Java ``B``).

        Java truth: ``exodus/GameScreen.java:945-979`` ``board(x, y)`` —
        already mounted: "Board <-WHAT?"; a frigate object with
        ``cx == x && cy == y`` boards (LairWare ships have no hull), then a horse creature on the exact tile
        mounts, otherwise "Board <-WHAT?". There is no auto-mounting and no
        Chebyshev-1 adjacency.
        """
        if self.party.transport != Transport.FOOT:
            self.text_log.add_message("Board <-WHAT?")
            self.error_tone()  # What2, UltimaMain.c:1366
            return

        px, py = self.party.x, self.party.y

        # Frigate object on the party's exact tile
        for idx, obj in enumerate(self.party.dynamic_objects):
            tile = str(obj.get("tile", "")).lower()
            # Java matches the exact tile name: `"frigate".equals(
            # d.getTile().getName())` (GameScreen.java:955) — no "ship"
            # superset ("ship" is not a tile name Java can match).
            if tile == "frigate" and obj.get("x") == px and obj.get("y") == py:
                self.party.dynamic_objects.pop(idx)
                self.party.transport = Transport.SHIP
                self.party.last_ship = obj
                self.text_log.add_message("Board frigate!")
                return

        # Horse object on the party's exact tile
        for obj in self.party.dynamic_objects:
            if obj.get("x") == px and obj.get("y") == py:
                if str(obj.get("tile", "")).lower() == "horse":
                    self.party.dynamic_objects.remove(obj)
                    self.party.transport = Transport.HORSE
                    # UltimaMain.c:1373's MountHorse dropped (user ruling 2026-12-01).
                    self.text_log.add_message("Mount horse!")
                    return

        # Wandering horse creature on the party's exact tile
        # (Java: getCreatureAt(x, y) with tile name "horse")
        for c in self.creatures:
            if (
                c.get("tile_name") == "horse"
                and c.get("x") == px
                and c.get("y") == py
            ):
                self.creatures.remove(c)
                self.party.transport = Transport.HORSE
                # UltimaMain.c:1373's MountHorse dropped (user ruling 2026-12-01).
                self.text_log.add_message("Mount horse!")
                return

        self.text_log.add_message("Board <-WHAT?")
        self.error_tone()  # What2, UltimaMain.c:1381

    def _parse_member(self, who_str: str):
        """Resolve a 1-4 member prompt answer to a PartyMember (or None)."""
        try:
            idx = int(who_str.strip()) - 1
            return self.party.get_member(idx)
        except ValueError:
            return None

    def _look(self) -> None:
        """L = Look (LairWare UltimaMain.c:2063-2094): the monster in that
        direction, plural on the surface (``Party[3] != 2 && != 3``), else
        the tile's name."""
        def _name_at(d: Direction) -> str:
            w = self.game_map.width if self.game_map else 64
            h = self.game_map.height if self.game_map else 64
            tx, ty = (self.party.x + d.dx) % w, (self.party.y + d.dy) % h
            for c in self.creatures:
                if c.get("x") == tx and c.get("y") == ty:
                    tile = c.get("tile_name") or c.get("tile") or "orc"
                    return special_commands.look_monster_name(
                        tile, variant_at(self.party.x, self.party.y), plural=True
                    )
            for obj in self.party.objects_on(self.game_map):
                if obj.get("x") == tx and obj.get("y") == ty:
                    return special_commands.look_monster_name(
                        str(obj.get("tile", "")), asset_mgr=self.asset_mgr
                    )
            tile = self.game_map.get_tile(tx, ty) if self.game_map else None
            return special_commands.look_tile_name(tile)

        special_commands.look_flow(self.text_log, _name_at)

    def _prompt_hand_equipment(self) -> None:
        """LairWare HandEquip (UltimaMain.c:1744-1944): food, gold,
        supplies, a weapon or an armour (member_prompts.prompt_hand). The
        turn passes at the press (Java GameScreen.java:574-576)."""
        self._consume_pass_turn()
        prompt_hand(self.text_log, self.party)

    def _prompt_modify_order(self) -> None:
        """Modify marching order of party (Java BaseScreen.java:165-204
        NewOrderInputAdapter — shared member_prompts flow)."""
        prompt_modify_order(self.text_log, self.party, turn_callback=self._consume_pass_turn)

    def _negate_time(self) -> None:
        """NEGATE TIME: LairWare NegateTime (UltimaMain.c:2122-2139) asks
        whose powder; that member spends one and time stops for 10 turns
        (gTimeNegate = 10)."""

        def _spent(_member) -> None:
            self.party.aura.set(AuraType.QUICKNESS, 10)

        prompt_whose_item(
            self.text_log, self.party, "Negate time!\nWHOSE POWD?-", "powder",
            _spent, turn_callback=self._consume_pass_turn,
        )

    def _prompt_other(self) -> None:
        """Prompt for custom other command (PRAY, BRIBE, STEAL, DIG, etc.).

        USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): functional Other
        command (GBC menucmd3.c:1019-1236; menucmd2.c:1440-1540; LW
        UltimaMisc.c:2262-2503) — both this and the town prompt delegate to
        py_exodus.special_commands so the commands share one implementation.
        KISS is NOT in U3 (K is Klimb; the LW menu lacks it too — user ruling
        2026-11-14): it falls through to the generic "Nothing happened.".
        """
        self.text_log.prompt("Other command! CMD:-", callback=self._run_other)

    def _run_other(self, cmd: str) -> None:
        """One Other word (LairWare OtherCommand, UltimaMisc.c:2262-2510);
        Yell runs the same words (Yell(0) is OtherCommand(1))."""
        c = cmd.strip().upper()
        if not c:
            return
        if c == "PRAY":
            self.text_log.add_message(
                special_commands.do_pray(
                    self.party.x,
                    self.party.y,
                    self.map_id,
                    str(getattr(self.game_map, "name", "") or ""),
                )
            )
        elif c == "BRIBE":
            special_commands.bribe_flow(
                self.text_log,
                self.party,
                self.party.x,
                self.party.y,
                self.game_map,
                creatures=self.creatures,
            )
        elif c == "DIG":
            special_commands.dig_flow(
                self.text_log, self.party, self.party.x, self.party.y, self.game_map
            )
        elif c == "SEARCH":
            special_commands.search_flow(
                self.text_log, self.party, self.party.x, self.party.y, self.game_map
            )
        elif c == "INSERT":
            prompt_insert_card(self, self.party.x, self.party.y)
        else:
            self.text_log.add_message("NO EFFECT!")

    def _prompt_ready_weapon(self) -> None:
        """Equip weapon on selected party member with A-P selection and inventory tracking.

        Java truth: GameScreen.java:608-613 routes R to the shared
        SecondaryInputProcessor / ReadyWearInputAdapter flow; the shared
        implementation now lives in member_prompts.prompt_ready_weapon.
        """
        prompt_ready_weapon(self.text_log, self.party, self.asset_mgr, turn_callback=self._consume_pass_turn)

    def _talk(self) -> None:
        """TALK: a member 1-4 speaks at a chosen direction (Java SIP:152-210).

        Java truth: ``SecondaryInputProcessor.java:163-179`` — only a ``signs``
        rule tile steps the gaze one tile further (the vendor sits behind its
        sign); any other blocking tile is just a miss.
        """
        def _on_member(m_str: str) -> None:
            member = self._parse_member(m_str)
            if member is None:
                self.text_log.add_message("NO SUCH PLAYER!")
                return
            self.text_log.prompt(
                "DIRECT-",
                callback=lambda d_str: self._talk_direction(d_str, member),
                single_char=True,
            )

        self.text_log.prompt("Who will Transact-", callback=_on_member, single_char=True)

    def _talk_direction(self, d_str: str, speaker) -> None:
        d = Direction.from_name_or_key(d_str)
        if d is None:
            self.text_log.add_message("WHAT?")
            return

        x = self.party.x + d.dx
        y = self.party.y + d.dy

        tile = self.game_map.get_tile(x, y) if self.game_map else None
        if tile is not None and getattr(tile, "rule", "") == "signs":
            # talking to vendor so get the vendor on other side of sign
            x += d.dx
            y += d.dy

        npc = None
        if self.game_map is not None:
            for n in self.game_map.npcs:
                if n.x == x and n.y == y:
                    npc = n
                    break

        if npc is None or getattr(npc, "conversation", None) is None:
            self.text_log.add_message("NOT HERE!")
            if npc is None:
                self.error_tone()  # Transact's NotHere, UltimaMain.c:2314
            return

        self.text_log.add_message(getattr(npc, "conversation"))

    def _unlock(self) -> None:
        """UNLOCK: a member 1-4 unlocks a chosen direction with one of their
        keys (Java SIP:221-238 — ``member.getPlayer().keys > 0 &&
        bm.unlockDoor(x, y)``, then ``keys--``)."""
        def _on_member(m_str: str) -> None:
            member = self._parse_member(m_str)
            if member is None:
                self.text_log.add_message("NO SUCH PLAYER!")
                self.error_tone()  # No such player, UltimaMain.c:2420
                return
            self.text_log.prompt(
                "DIRECT-",
                callback=lambda d_str: self._unlock_direction(d_str, member),
                single_char=True,
            )

        self.text_log.prompt("Unlock- WHOSE KEY-", callback=_on_member, single_char=True)

    def _unlock_direction(self, d_str: str, member) -> None:
        d = Direction.from_name_or_key(d_str)
        if d is None:
            self.text_log.add_message("WHAT?")
            return
        if d in (Direction.NORTH, Direction.SOUTH):
            # LairWare Unlock (UltimaMain.c:2400-2408): doors open only east
            # or west (``(ys != ypos) && (xs == xpos)`` is NotHere).
            self.text_log.add_message("NOT HERE!")
            self.error_tone()  # NotHere, UltimaMain.c:2408
            return
        if self.game_map is None:
            self.text_log.add_message("CAN'T!")  # C64 $8FE7
            self.error_tone()  # NotHere, UltimaMain.c:2412
            return
        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): unlocking consumes one key (GBC menucmd2.c:1595-1650)
        # — the acting member is the member 1-4 the U flow already prompts for,
        # and unlock_door itself checks its keys and spends one ONLY on the
        # locked-door conversion (GBC menucmd2.c:1655-1657; anything else is
        # dounlock's else: no conversion, no spend). A keyless
        # member is refused with "NONE LEFT!" (GBC refusal message).
        tx, ty = self.party.x + d.dx, self.party.y + d.dy
        if door_module.unlock_door(self.game_map, tx, ty, member=member):
            # The door becomes the tile west of it (doors.unlock_door, LW
            # UltimaMain.c:2428-2433): Ambrosia's water door opens into water.
            pass  # the door opens: no words (LairWare Unlock)
        else:
            if getattr(member, "keys", 0) <= 0:
                self.text_log.add_message("NONE LEFT!")
            else:
                self.text_log.add_message("CAN'T!")  # C64 $8FE7
                self.error_tone()  # not a door: NotHere, UltimaMain.c:2412

    def _toggle_volume(self) -> None:
        """Toggle game music and sound effects on/off."""
        if self.audio is not None:
            self.audio.enabled = not self.audio.enabled
            if not self.audio.enabled:
                self.audio.stop_music()
                self.text_log.add_message("Volume OFF!")
            else:
                self._play_overworld_music()
                self.text_log.add_message("Volume ON!")
        else:
            self.text_log.add_message("Volume OFF only!")
        # Java GameScreen.java:615-622 — V has no early return; consumes a turn.
        self._consume_pass_turn()

    def _prompt_wear_armor(self) -> None:
        """Equip armor on selected party member with A-H selection and inventory tracking.

        Java truth: GameScreen.java:608-613 routes W to the shared member
        flow (member_prompts.prompt_wear_armor).
        """
        prompt_wear_armor(self.text_log, self.party, self.asset_mgr, turn_callback=self._consume_pass_turn)

    def _prompt_yell(self) -> None:
        """YELL: a member 1-4, then a word (Java SIP:252-260 + YellInputAdapter
        522-577 — EVOCARE next to snake tiles, gated on marks[2])."""
        def _on_member(m_str: str) -> None:
            member = self._parse_member(m_str)
            if member is None:
                self.text_log.add_message("NO SUCH PLAYER!")
                return
            # Java SecondaryInputProcessor.java:535-538: empty ENTER keeps the
            # prompt open, while ESC remains available so keyboard players cannot softlock.
            self.text_log.prompt(
                "CMD:-",
                callback=lambda phrase: self._yell(member, phrase),
                allow_empty=False,
            )

        self.text_log.prompt("Yell, whom?-", callback=_on_member, single_char=True)

    def _yell(self, member, phrase: str) -> None:
        """LairWare Yell (UltimaMain.c:2544-2590): EVOCARE, with the Mark of
        Snake, carries the party three rows past the Great Earth Serpent
        (a serpent tile 236 north, or 232 south); the serpent stays. Any
        other word is an Other command (Yell(0) is OtherCommand(1))."""
        word = phrase.strip().upper()
        if not word:
            return
        if word != "EVOCARE":
            self._run_other(word)
            return
        if member.is_disabled():
            self.text_log.add_message("INCAPACITATED!")  # OtherCommand CheckAlive
            self.error_tone()  # UltimaMisc.c:2279
            return
        if getattr(member, "marks", [0, 0, 0, 0])[2] <= 0:  # Mark of Snake
            self.text_log.add_message("NO EFFECT!")
            return
        gm = self.game_map
        x, y = self.party.x, self.party.y

        def _index(tx: int, ty: int) -> int:
            tile = gm.get_tile(tx, ty) if gm else None
            return getattr(tile, "index", -1)

        oy = y
        if _index(x, y - 1) == 59:  # snake2, LW tile value 236
            oy -= 3
        if _index(x, y + 1) == 58:  # snake1, LW tile value 232
            oy += 3
        if oy == y:
            self.text_log.add_message("NO EFFECT!")
            return
        if self.audio is not None:  # past the serpent: $FD($C0,$40) ($69BD)
            self.audio.play_sfx(sfx.EVOCARE)
        self.party.y = oy

    def _prompt_attack_overworld(self) -> None:
        """Attack direction in overland map."""
        def _on_dir(d_str: str) -> None:
            d = Direction.from_name_or_key(d_str)
            if d is None:
                self.text_log.add_message("WHAT?")
                return
            tx = (self.party.x + d.dx) % (self.game_map.width if self.game_map else 64)
            ty = (self.party.y + d.dy) % (self.game_map.height if self.game_map else 64)

            # Check if wandering creature at target
            found_creature = None
            found_idx = -1
            for idx, c in enumerate(self.creatures):
                # LairWare Attack: MonsterHere, Monsters[] only
                # (UltimaMain.c:1329-1340): never the whirlpool.
                if c["x"] == tx and c["y"] == ty and not self._is_whirlpool(c):
                    found_creature = c
                    found_idx = idx
                    break

            if found_creature is not None:
                self.creatures.pop(found_idx)
                self._trigger_combat(
                    found_creature.get("tile_name", "orc"), found_creature
                )
            else:
                self.text_log.add_message("NOT HERE!")
                self.error_tone()  # NotHere, UltimaMain.c:1336

        self.text_log.prompt("Attack-", callback=_on_dir, single_char=True)

    def _step_sound(self, tile) -> None:
        """A step's sound in the original ($710A-$7130): two footstep ticks
        on foot, three on horseback, the force field's buzz first ($FC,
        $7143) when the marked party walks through one; a ship sails
        silently."""
        if self.audio is None or self.party.transport == Transport.SHIP:
            return
        if getattr(tile, "rule", "") == "energy":
            self.audio.play_sfx(sfx.FORCE_FIELD)
        self.audio.play_sfx(sfx.RIDE if self.party.transport == Transport.HORSE else sfx.WALK)

    def _move_avatar(self, direction: Direction) -> None:
        if self.game_map is None:
            return

        # LairWare ships sail straight off in any direction the wind allows
        # (UltimaMain.c North()/ValidTrans): no turn-to-face press, no heading.

        # Frigate sailing rules: LairWare ValidTrans (UltimaMain.c:3222-3236).
        # LW's ``if (Party[16]) return TRUE;`` (no wind once Exodus falls)
        # never applies: the game ends when Exodus falls (user ruling
        # 2026-11-25; W-18). A becalmed ship (WindDir 0) cannot sail at all, and sailing into the wind's own heading is
        # refused. Like any refused step the turn still passes (North()
        # NoGo, then the main loop's Routine6E35, UltimaMain.c:1057-1091,
        # 1203-1207).
        if self.party.transport == Transport.SHIP:
            wind = self.party.wind_direction
            if wind is None:
                self.text_log.add_message("INVALID MOVE!")
                self._refused_step_turn()
                return
            # LairWare ValidTrans (UltimaMain.c:3229): a NORTH wind blows
            # from the north and stops sailing north (user ruling Q25).
            if direction == headwind(wind):
                self.text_log.add_message("INVALID MOVE!")
                self._refused_step_turn()
                return

        nx = (self.party.x + direction.dx) % self.game_map.width
        ny = (self.party.y + direction.dy) % self.game_map.height

        # Java preMove intercepts the step onto Ambrosia's WHIRLPOOL portal
        # before tile walkability / valid-moves mask checks and ferries the
        # party to a random Sosaria coast tile (GameScreen.java:661-670).
        if portal_entry.step_in_whirlpool_portal(self, nx, ny):
            return

        if can_move_to(self.game_map, nx, ny, transport=self.party.transport, party=self.party):
            # Java exploration movement is never slowed (slowedByTile's only
            # caller is CombatScreen.java:937, combat creatures only) — no
            # speed roll on the 2D move paths.
            self.party.x = nx
            self.party.y = ny
            entered = self.game_map.get_tile(nx, ny)
            lava = getattr(entered, "effect", None) in (TileEffect.LAVA, TileEffect.FIRE)
            if not lava:
                self._step_sound(entered)

            # LairWare ValidDir (UltimaMain.c:3194-3207) burns the party as it
            # steps ONTO lava; standing or passing there does nothing. So the
            # tile effect is the entered tile's, on a move only.
            # (_finish_turn ends with the moongate check, LW Routine6E35.)
            self._finish_turn(entered)
            if lava:
                self._step_sound(entered)  # after the burn, as the original

            # Check random encounters
            if self.random_encounters_enabled:
                self._check_random_encounter()
        else:
            # LairWare ValidDir (UltimaMain.c:3178-3192), user ruling
            # 2026-11-25 (T-05): a refused force-field step strikes the first
            # unmarked living member for 99 before the block plays out; no sfx
            # change (the blocked step keeps its usual sound, per Task 20's
            # refusal shape).
            self._apply_force_field_block(nx, ny)
            if self.audio is not None:
                self.audio.play_sfx(sfx.ERROR)  # INVALID MOVE! ($5209)
            if not self.party.is_party_dead():
                self._refused_step_turn()

    def _refused_step_turn(self) -> None:
        """A refused step still takes the turn: LairWare's North()..West()
        print INVALID MOVE! (NoGo) and the main loop then runs Routine6E35
        (IncMoves, AgeChars, FinishAll) for every arrow key
        (UltimaMain.c:1057-1091, 1203-1215, 3278-3282). No tile effect: the
        party has not entered anything."""
        self._finish_turn(None)
        if self.random_encounters_enabled and not self.party.is_party_dead():
            self._check_random_encounter()

    def _apply_force_field_block(self, nx: int, ny: int) -> None:
        """Apply the force-field strike to a refused energy-field entry.

        LairWare ValidDir (UltimaMain.c:3178-3192), user ruling 2026-11-25
        (ledger T-05): the first unmarked living member takes 99; the party
        passes only when every living member is marked. The strike is the shared
        ``tile_effects.apply_force_field_strike`` (the movement validator
        fires in any context, town screens included); a wipe raises
        ``PartyDeathException`` from the strike, which this catches and
        routes through the death flow (``check_party_death``) — never
        swallowed without it.
        """
        if self.game_map is None:
            return
        try:
            tile_effects.apply_force_field_strike(
                self.party,
                self.game_map.get_tile(nx, ny),
                self.text_log.add_message,
            )
        except PartyDeathException:
            pass
        self.check_party_death()

    def _finish_turn(self, effect_tile=None) -> None:
        """End the movement turn: Routine6E35's IncMoves, moons and AgeChars, tile
        effect, then the whirlpool engulf scan.

        Java truth: ``exodus/GameScreen.java:706-754`` ``finishTurn`` —
        ``checkHullIntegrity`` runs first, then turn end runs ``endTurn``,
        ``aura.passTurn`` and applies ``effect_tile``'s rule effect. Java
        used the tile being left; LairWare ValidDir (UltimaMain.c:3194-3207)
        burns on the step ONTO lava, so callers pass the entered tile on a
        move and None on a pass or refused step. The
        whirlpool engulf sits inside ``moveObjects``
        (``BaseMap.java:540-553`` at ``movementDistance`` ≤ 1 — same tile or
        an orthogonal neighbor, no diagonals); ``_check_whirlpool_engulf``
        below supersedes that ring with the ruled same-tile-only contact
        (GBC/LW, 2026-11-14). A wipe raises

        ``PartyDeathException``; the post-check routes the game-over flow
        (Task 2). ``sosaria`` (map 0) is LairWare's Party[3] == 0: AgeChars
        every turn and the moons turn; on Ambrosia (13) AgeChars acts every
        4th turn and the moons stand still. Stopped time counts down in
        ``_update_creatures`` (FinishAll), not here.
        """
        map_id = str(getattr(self.game_map, "id", self.map_id))
        sosaria = map_id == "0"
        try:
            # LairWare Routine6E35 (UltimaMisc.c:1357-1374): IncMoves,
            # MoonGateUpdate (Sosaria only) and AgeChars, which ticks every
            # turn on Sosaria and every 4th on Ambrosia (Party[3] > 0).
            self.party.end_turn(sosaria=sosaria)
            # The wind does not turn with the turn: LairWare's DoWind runs
            # on its own real-time clock (see update()).
            tile_effects.apply_rule_effect(self.party, effect_tile)
        except PartyDeathException:
            pass
        self.log_party_messages()  # STARVING!, POISON!
        if self.check_party_death():
            return
        self._check_whirlpool_engulf()
        # LairWare Routine6E35 (UltimaMisc.c:1357-1377): every turn, a pass,
        # a refused step or a letter command as well as a step, ends with
        # ``if (GetXYVal(xpos, ypos) == 136) HandleMoonStep();`` after
        # MoonGateUpdate, so a gate that appears under the party sends it on.
        self._check_moongates()

    ENGULF_LINES = (
        # C64 $7572, $7652, $76BB, their 16-column breaks reflowed.
        "A HUGE SWIRLING --WHIRLPOOL-- ENGULFS YOU AND YOUR SHIP DRAGGING BOTH TO A WATERY GRAVE!",
        "AS THE WATER ENTERS YOUR LUNGS YOU PASS INTO DARKNESS!",
        "YOU AWAKEN ON THE SHORES OF A FORGOTTEN LAND. YOUR SHIP AND CREW LOST TO THE SEA!",
    )

    def _check_whirlpool_engulf(self) -> None:
        """Sailing onto a whirlpool tile engulfs the party's ship.

        The engulf sequence stays Java's whirlpool branch
        (``objects/BaseMap.java:540-553``): four log lines, transport set to
        FOOT (ship and crew lost), and the party ferried to Ambrosia (32, 54).
        Sosaria has LairWare's one whirlpool (``_lw_start_whirlpool``; Java
        placed two). Stopped time does not hold it off.
        """
        if self.game_map is None:
            return
        # No stopped-time gate: LairWare's WhirlPool and Routine6E35 engulf
        # checks (UltimaMain.c:3010-3012; UltimaMisc.c:1375-1376) do not look
        # at gTimeNegate.
        # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): whirlpool engulfs ships only on same-tile contact (GBC ult3.c:2418; LW UltimaMain.c:2959-3003 engulf on tile equality — ships-only per GBC ruling; supersedes Java distance<=1 fan-out)
        for c in self.creatures:
            if c.get("tile_name") != "whirlpool":
                continue
            wx, wy = c.get("x", -99), c.get("y", -99)
            if not (0 <= wx < self.game_map.width and 0 <= wy < self.game_map.height):
                # Never engulf from an off-map position.
                continue
            if wx != self.party.x or wy != self.party.y:
                # Same-tile contact only: no wrap-aware distance ring.
                continue
            if self.party.transport == Transport.SHIP:
                # The original's siren as the whirlpool takes the ship
                # ($75DA); on the far shore $7782 runs into the moongate's
                # two warbles ($778F).
                if self.audio is not None:
                    self.audio.play_sfx(sfx.SIREN)
                for line in self.ENGULF_LINES:
                    self.text_log.add_message(line)
                if self.audio is not None:
                    self.audio.play_sfx(sfx.MOONGATE)
                # GoWhirlPool moves the whirlpool to (2, 62) and PushSosaria
                # keeps the map with its monsters for the return
                # (UltimaMain.c:3047-3053; UltimaMisc.c:923-945).
                c["x"], c["y"] = 2, 62
                # Classic AutoSave (UltimaMain.c:3048-3060): the party on its
                # frigate at the engulf spot, before Ambrosia loads.
                self.autosave()
                self.party.transport = Transport.FOOT
                # LairWare GoWhirlPool saves the engulf spot (Party[4]/[5])
                # and returns the party there (UltimaMain.c:3043-3046, 3093).
                self.party.whirlpool_return = (self.party.x, self.party.y)
                self._sosaria_creatures = list(self.creatures)
                self.party.x, self.party.y = 32, 54
                self.map_id = 13
                self._load_world_map()
                self._play_overworld_music()
                return

    def _prompt_fire_cannons(self) -> None:
        """Fire frigate broadside cannons in a given direction."""
        def _on_dir(d_str: str) -> None:
            d = Direction.from_name_or_key(d_str)
            if d is None:
                self.text_log.add_message("WHAT?")
                return
            self._fire_cannons(d)

        self.text_log.prompt("Fire DIRECT-", callback=_on_dir, single_char=True)

    def _fire_cannons(self, direction: Direction) -> None:
        """LairWare Fire (UltimaMain.c:1523-1580): the shot flies up to three
        tiles in any direction, wrapping round the map, and stops at the
        first monster: half the time it misses silently (a pirate shrugs
        it off half again: Monsters[] holds map values, 0x3C is the Pirate), otherwise the monster is destroyed. Empty ships
        and terrain don't stop it."""
        from py_exodus.world.monster_variants import plural_name

        if self.game_map is None:
            return
        from py_exodus.combat import fx

        cx, cy = self.party.x, self.party.y
        path: list[tuple[int, int]] = []
        # PlaySoundFile("Shoot", TRUE): the broadside ($FB, $5A02), played
        # async as the ball leaves.
        steps = fx.sound_step(sfx.CANNON, wait=False)
        for step in range(1, 4):
            tx = (cx + direction.dx * step) % self.game_map.width
            ty = (cy + direction.dy * step) % self.game_map.height
            path.append((tx, ty))
            # MonsterHere scans Monsters[] only (UltimaMisc.c:429-442); the
            # whirlpool (WhirlX/WhirlY) is outside it, so the shot flies on.
            target = next(
                (
                    c for c in self.creatures
                    if c.get("x") == tx and c.get("y") == ty and not self._is_whirlpool(c)
                ),
                None,
            )
            if target is None:
                continue
            # The ball flies over the empty tiles, one DrawMapPause each
            # (fireloop), then firehit draws it on the monster and the Hit
            # sound plays, synchronously, always: before the rolls.
            if path[:-1]:
                steps.append(fx.FxStep("missile", path=path[:-1], tile=fx.FIRE_TILE))
            steps.append(fx.FxStep("burst", pos=(tx, ty), tile=fx.FIRE_TILE, sound=sfx.HIT))
            tile_name = str(target.get("tile_name") or target.get("tile") or "").lower()
            if (tile_name == "pirate" and random.randint(0, 255) < 128) or random.randint(0, 255) < 128:
                break  # shrugged off: the ball comes off, the monster stays
            # ShowHit's burst (0x7A) on it, then "<names> DESTROYED!" and
            # the monster leaves the map. The game state changes now; the
            # monster stays drawn until its burst is over.
            self.creatures.remove(target)
            self._cannon_ghosts.append(dict(target))
            name = plural_name(tile_name, variant_at(self.party.x, self.party.y))
            steps.append(fx.FxStep("burst", pos=(tx, ty), tile=fx.FIRE_TILE))
            # C64 $5A7F (the name is plural)
            steps.append(fx.FxStep("log", text=f"{str(name).upper()}\nDESTROYED!", pos=(tx, ty)))
            break
        else:
            # Nothing in range: three tiles of flight, and the shot is gone.
            steps.append(fx.FxStep("missile", path=list(path), tile=fx.FIRE_TILE))
        self._play_cannon_fx(steps)

    # --- A shot's playback (combat.fx timelines) ---------------------------
    @property
    def cannon_fx_playing(self) -> bool:
        return self._cannon_timeline is not None

    def _cannon_budget(self) -> float | None:
        """Autoplay never waits on a shot: it squeezes into one autoplay
        step (as combat's _fx_budget); otherwise it takes its own time."""
        if not realtime.autoplay_on(self):
            return None
        step = getattr(self.manager, "autoplay_step_interval", None)
        return float(step) if step else 0.0

    def _cannon_sound_on(self) -> bool:
        """Whether the steps wait for their sounds (LairWare's synchronous
        PlaySoundFile): not without sound, and never under autoplay."""
        if self.audio is None or not getattr(self.audio, "sfx_audible",
                                             getattr(self.audio, "enabled", True)):
            return False
        return not realtime.autoplay_on(self)

    def _cannon_sound_length(self, name: str) -> float:
        length_of = getattr(self.audio, "sfx_length", None)
        if callable(length_of):
            try:
                return float(length_of(name))
            except Exception:
                return 0.0
        return sfx.sound_length(name)

    def _play_cannon_fx(self, steps: list[Any]) -> None:
        """Play a shot's steps; a second shot in the same turn (a pirate
        firing back) plays after the first, as LairWare's synchronous shots
        do."""
        from py_exodus.combat import fx

        self.last_cannon_fx = list(steps)
        if not steps:
            return
        timeline = self._cannon_timeline
        if timeline is not None and not timeline.done:
            timeline.extend(steps)
            return
        self._cannon_timeline = fx.FxTimeline(
            steps,
            self._cannon_sound_length,
            sound_on=self._cannon_sound_on(),
            budget=self._cannon_budget(),
        )
        self._cannon_map = self.map_id
        finished, started = self._cannon_timeline.start()
        self._on_cannon_steps(finished, started)
        if self._cannon_timeline is not None and self._cannon_timeline.done:
            self._end_cannon_fx()

    def _on_cannon_steps(self, finished: list[Any], started: list[Any], sound: bool = True) -> None:
        for step in started:
            if step.kind == "log":
                if step.text:
                    self.text_log.add_message(step.text)
                if step.pos is not None:  # the monster destroyed leaves the map
                    self._cannon_ghosts = [
                        g for g in self._cannon_ghosts
                        if (g.get("x"), g.get("y")) != tuple(step.pos)
                    ]
            if sound and step.sound and self.audio is not None:
                self.audio.play_sfx(step.sound)

    def _end_cannon_fx(self) -> None:
        self._cannon_timeline = None
        self._cannon_ghosts = []

    def flush_cannon_fx(self, sound: bool = True) -> None:
        """End a shot's playback at once: the steps not yet shown are
        skipped, their sounds asked for together (one event, played in
        order; none with ``sound`` False) and their lines logged."""
        timeline = self._cannon_timeline
        if timeline is not None:
            rest = timeline.skip()
            self._on_cannon_steps(rest, rest, sound=sound)
        self._end_cannon_fx()

    def begin_shrine(self) -> None:
        """LairWare Enter on an Ambrosia shrine: "Who enters?-" (1-4)."""
        from py_exodus.world import shrine

        self.text_log.add_message(shrine.MSG_WHO)
        self.text_log.prompt(shrine.PROMPT_WHO, callback=self._shrine_who, single_char=True)

    def _shrine_who(self, ch: str) -> None:
        from py_exodus.world import shrine

        idx = int(ch) - 1 if ch in ("1", "2", "3", "4") else -1
        member = self.party.get_member(idx) if 0 <= idx < len(self.party.members) else None
        if member is None:
            if self.audio is not None:
                self.audio.play_sfx(sfx.ERROR)  # ErrorTone, UltimaMain.c:1474
            return
        if member.is_disabled():  # LairWare CheckAlive: Good or Poisoned only
            self.text_log.add_message(shrine.MSG_INCAP)
            self.error_tone()  # Incap, UltimaMain.c:1478
            return
        self.shrine_member = idx
        # The shrine's song, kept while the member is inside (C64 $59D4,
        # UltimaMain.c:1481 ``gSongCurrent = gSongNext = 0x0A``).
        self.play_song(sfx.SONG_SHRINE)
        self.text_log.add_message(shrine.welcome(shrine.shrine_stat(self.party.x)))
        self.text_log.prompt(
            shrine.PROMPT_OFFER, callback=self._shrine_offer, single_char=True,
            on_cancel=self._shrine_close,
        )

    def _shrine_offer(self, ch: str) -> None:
        from py_exodus.world import shrine

        if not ch.isdigit():  # LairWare waits for a digit
            self.text_log.prompt(
                shrine.PROMPT_OFFER, callback=self._shrine_offer, single_char=True,
                on_cancel=self._shrine_close,
            )
            return
        member = self.party.get_member(self.shrine_member or 0)
        msg = shrine.offer(self.party, member, shrine.shrine_stat(self.party.x), int(ch))
        self.text_log.add_message(msg)
        # SHAZAM! is the shrine's warble ($FD($D8,$30), SHNE $9612); too
        # little gold is YOU CAN'T CHEAT THE GODS!'s error buzz (SHNE $953C).
        if self.audio is not None and msg == shrine.MSG_CHEAT:
            self.audio.play_sfx(sfx.ERROR)
        elif self.audio is not None and msg == shrine.MSG_SHAZAM:
            self.audio.play_sfx(sfx.SHRINE)
        if msg == shrine.MSG_SHAZAM:
            # The C64 asks for another offering after SHAZAM! (JMP $94BD,
            # SHNE $957E; user ruling 2026-12-02 over LairWare's single
            # offering, UltimaMisc.c:1060-1093). An offering of 0 (THEN BE
            # OFF!) or too little gold leaves.
            self.text_log.prompt(
                shrine.PROMPT_OFFER, callback=self._shrine_offer, single_char=True,
                on_cancel=self._shrine_close,
            )
            return
        self._shrine_close()

    def _shrine_close(self) -> None:
        if self.shrine_member is not None:
            # Out of the shrine: its song finishes its pass, then
            # Ambrosia's (C64 $59D9, UltimaMain.c:1483 ``gSongNext = 0x0B``).
            self.song_then_place()
        self.shrine_member = None

    def _enter_portal(self) -> None:
        """Enter the portal at the party's tile (Java GameScreen.java:538-556).

        E is available on every map. The Ambrosia→Sosaria WHIRLPOOL portal
        goes to the portal's fixed startx/starty (maps.xml ``startx="1"``
        starty="1"``); stepping onto it instead uses Java ``preMove``'s
        random coast (``GameScreen.java:661-670``) — see
        ``world.portal_entry.step_in_whirlpool_portal``.
        """
        if self.game_map is None:
            return
        if not portal_entry.enter_portal(self, self.party.x, self.party.y):
            # Java GameScreen.java:538-556 — no portal on the tile: E falls
            # through SILENTLY to the keyUp tail, which consumes the turn.
            # LairWare's Enter <-WHAT? beeps (What2, UltimaMain.c:1418, 1464).
            self.error_tone()
            self._consume_pass_turn()

    _toggle_board_transport = _board_transport

    def _check_moongates(self) -> None:
        """Check if party stepped onto the visible moongate (site[slow moon]).

        USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): moongate model per
        refs — one visible gate at the slow-moon site, entry teleports to the
        fast-moon site (GBC funcs5.c:1134-1152; LW UltimaMisc.c:1511-1560;
        NES Bank0F MoonGateTbl:734-771). The 8 fixed gate sites ARE the
        destination table: the gate is visible at site[trammel_phase] (the
        SLOW moon) and stepping on it repositions the party to
        site[felucca_phase] (the FAST moon) — GBC teleportsscreenx/y from
        moongates[(moon2<<1)] — replacing the per-gate d1/d2/d3 tables (a
        Java invention the refs do not have). Same-map teleport, overworld
        only; Dawn's double-new-moon portal rule is separate (portal_entry).
        """
        if self.game_map is None:
            return

        # Only the slow-moon site is active (GBC moon1 gate; funcs5.c:1134-1152).
        active_gate = None
        for gate in self.game_map.moongates:
            if gate.phase == self.trammel_phase:
                active_gate = gate
                break

        if active_gate is None:
            return

        if active_gate.x == self.party.x and active_gate.y == self.party.y:
            # Destination is site[fast moon]; equal moons means the gate
            # teleports to itself, i.e. nothing happens.
            dest_gate = None
            for g in self.game_map.moongates:
                if g.phase == self.felucca_phase:
                    dest_gate = g
                    break
            if dest_gate is None or dest_gate is active_gate:
                return

            self.party.x = dest_gate.x
            self.party.y = dest_gate.y
            # The original's moongate ($6DCD -> $778F): $FD($C0,$20), the
            # party moves by the moon's phase, $FD($C0,$20).
            if self.audio is not None:
                self.audio.play_sfx(sfx.MOONGATE)

    def _spawn_wandering_creature(self) -> None:
        """One call of the original ``SpawnMonster`` (once per turn).

        USER-DIRECTED DEVIATION FROM JAVA (2026-11-21, user ruling: wanderer
        spawning must be faithful to the ORIGINAL game). LairWare
        refs/ultima3/Sources/UltimaMisc.c:1141-1186 ($7A0C):

        - rate: the C64's 6/134 per turn (user ruling 2026-12-04: the C64
          wins over LairWare here). C64 $783F-$7846 ``LDA #$86; JSR $46ED``
          is rand(0..133), and a wanderer spawns iff the roll is >= 128.
          LairWare's ``if (RandNum(0, 134) < 128) return;`` includes 134,
          so its rate was 7/135;
        - population: 32 monster slots (whirlpool fixtures are not slots);
        - placement: a RANDOM tile anywhere on the map, never in the party's
          column or row; the tile must show the rolled type's start terrain
          (``_pick_creature_for_tile``). A failed pick moves on to the next
          free slot (``goto spawn``), so the number of tries equals the
          number of free slots.

        Port guards kept: never onto another creature or a portal (the
        original's monsters live in the map grid, so a monster tile is never
        the start terrain of another one, and portals are not grass/water).
        Java's 8..12-tile ring, forced spawn and distance despawn are gone.
        """
        if self.game_map is None:
            return
        # LairWare SpawnMonster: ``if (Party[3] != 0) return;`` — no
        # wanderers on Ambrosia (UltimaMisc.c:1144-1145).
        if str(self.map_id) != "0":
            return
        if random.randint(0, 133) < 128:  # C64 rand(0..133), 6/134
            return

        free_slots = MAX_WANDERERS - sum(
            1 for c in self.creatures if c.get("tile_name") != "whirlpool"
        )
        width, height = self.game_map.width, self.game_map.height
        portal_coords = {(p.x, p.y) for p in getattr(self.game_map, "portals", ())}
        occupied = {(c.get("x"), c.get("y")) for c in self.creatures}
        # A parked ship, horse or dropped chest is a map value of its own in
        # LairWare (0x2C, 0x28, 0x24), never a type's start terrain
        # (UltimaMisc.c:1176-1180).
        occupied |= {
            (o.get("x"), o.get("y")) for o in objects_on(self.party, self.game_map)
        }
        # The visible gate is no start terrain either (UltimaMisc.c:1555-1566).
        occupied |= self._lw_moon_tiles()
        for _ in range(max(0, free_slots)):
            sx = random.randint(0, width - 1)
            if sx == self.party.x:
                continue
            sy = random.randint(0, height - 1)
            if sy == self.party.y:
                continue
            if (sx, sy) in occupied or (sx, sy) in portal_coords:
                continue

            tile = self.game_map.get_tile(sx, sy)
            if tile is None:
                continue

            c_name = self._pick_creature_for_tile(tile)
            if c_name is None:
                continue

            c_def = self.asset_mgr.get_creature(c_name) if self.asset_mgr else None
            # No variant at spawn: the C64 names a Thief..Balron when it
            # prints it, from the party's position (monster_variants).
            self.creatures.append({
                # Display name from creatures.xml (e.g. "Man-O-War" for the
                # squid tile).
                "name": c_def.name if c_def else c_name.capitalize(),
                "tile_name": c_name,
                "tile": c_name,
                "x": sx,
                "y": sy,
                # Java Creature.sailDir defaults to EAST (Creature.java:63).
                # LW SpawnMonster's after-the-fall wanderer (HPMON 0x40,
                # UltimaMisc.c:1177-1184) is gone: the game ends when Exodus
                # falls (user ruling 2026-11-25). Every monster hunts.
                **({"sail_dir": "EAST"} if c_name == "pirate" else {}),
            })
            return

    # USER-DIRECTED DEVIATION FROM JAVA (2026-11-21, user ruling: wanderer
    # spawning must be faithful to the ORIGINAL game). Java's
    # getRandomCreatureForTile (health tiers + an exclusive-bound bug) never
    # spawned Pincher, Dragon, Balron or Man-O-War (Squid) and invented
    # party-strength tiers the original does not have. This is the original's
    # SpawnMonster (LairWare refs/ultima3/Sources/UltimaMisc.c:1141-1186,
    # $7A0C; table at :36-37; tile names refs/ultima3/Resources/English.lproj/
    # Strings/Tiles.plist):
    #   type = RandNum(0,12) & RandNum(0,12)            (inclusive bounds;
    #          the bitwise AND skews hard to low types: Orc 42%, Thief and
    #          Skeleton 12.4% each, Giant/Wizard 10.1%, Fighter 4.1%, Daemon,
    #          Serpent, Man-O-War, Pirate 1.8% each, Pincher/Dragon/Balron
    #          0.6% each)
    # The type roll follows the C64 (user ruling 2026-12-04): $7857-$7865
    # rolls rand(0..12) AND rand(0..12). LairWare adds a gate
    # (UltimaMisc.c:1161-1164): while EVERY member's max HP is <= 150 it
    # rolls RandNum(0,2) instead (Orc/Thief/Skeleton only), and opens every
    # type at once past that. py-exodus's own rule (user ruling 2026-12-04)
    # replaces it: a rolled type worth more XP (the C64's own table, $833E)
    # than the party is ready for (SPAWN_XP_ALLOWANCE) is rolled again.
    # and the picked tile must already show the type's start terrain
    # (MonBegin): land types only on plain grass, sea types only on water;
    # otherwise the spawn attempt fails and spawnCreature retries elsewhere.
    # Entries: (creatures.xml id, needs_water).
    #: The C64's XP per kill ($833E) for each type of the table below, in
    #: its order. A pirate is fought as Thieves (5).
    SPAWN_TYPE_XP: tuple[int, ...] = (3, 5, 4, 8, 6, 8, 15, 10, 10, 20, 5, 15, 20)

    @staticmethod
    def spawn_xp_allowance(party) -> int:
        """py-exodus rule (user ruling 2026-12-04), replacing LairWare's
        150-max-HP limit: a wandering type may spawn only when its C64 XP
        value is at most 4 + 2 x the party's average level (living members,
        floored). Level 1 meets Orcs, Skeletons, Thieves, Pirates and
        Giants; 2 adds Fighters and Daemons; 3 Wizards and Pinchers; 6
        Serpents and Dragons; 8 Men-o-War and Balrons."""
        living = [m for m in getattr(party, "members", ()) if not m.is_disabled()]
        if not living:
            return 4 + 2 * 1
        avg = sum(int(m.level) for m in living) // len(living)
        return 4 + 2 * avg

    _ORIGINAL_SPAWN_TABLE: tuple[tuple[int, bool], ...] = (
        (10, False),  # 0  Orc
        (12, False),  # 1  Thief
        (11, False),  # 2  Skeleton
        (15, False),  # 3  Fighter
        (13, False),  # 4  Giant
        (14, False),  # 5  Daemon
        (21, True),   # 6  Sea Serpent
        (17, False),  # 7  Pincher (variants Snatch, Bradle)
        (16, False),  # 8  Wizard
        (22, True),   # 9  Man-O-War (Squid)
        (20, True),   # 10 Pirate
        (18, False),  # 11 Dragon (variants Griffon, Wyvern)
        (19, False),  # 12 Balron (variants Orcus, Devil)
    )

    def _pick_creature_for_tile(self, tile) -> str | None:
        """Original SpawnMonster type roll + terrain check (see table above).

        Returns the creatures.xml tile key, or None when the rolled type does
        not suit the tile (the caller re-tries another tile).
        """
        if self.asset_mgr is None:
            return None

        if bool(getattr(tile, "attribs", 0) & TileAttrib.CREATUREUNWALKABLE):
            return None

        # C64 $7857-$7865's roll, rolled again while the type is worth more
        # XP than the party is ready for (py-exodus rule, see above). Orc,
        # Skeleton, Thief and Pirate always pass (allowance >= 6), so it
        # ends; the cap is only a guard.
        allowance = self.spawn_xp_allowance(self.party)
        for _ in range(1000):
            idx = random.randint(0, 12) & random.randint(0, 12)
            if self.SPAWN_TYPE_XP[idx] <= allowance:
                break
        else:
            idx = 0  # Orc
        cid, needs_water = self._ORIGINAL_SPAWN_TABLE[idx]
        if needs_water:
            # MonBegin 0: plain water only, not the swimmable snake tiles.
            if str(getattr(tile, "name", "")).lower() != "water":
                return None
        elif tile.swimmable or str(getattr(tile, "name", "")).lower() != "grass":
            return None

        for c_def in self.asset_mgr.creatures.values():
            if c_def.id == cid:
                return c_def.tile.lower()
        return None

    def _update_creatures(self) -> None:
        """Java ``objects/BaseMap.java:421-610`` ``moveObjects`` creature half.

        The QUICKNESS aura skips ``moveObjects`` for the turn
        (``GameScreen.java:728-731``). Per creature, in Java's order:

        1. No distance despawn: Java removes creatures beyond 24 tiles
           (BaseMap.java:505-509); the original keeps them (user-directed
           original-game spawning, 2026-11-21).
        2. Pirate broadsides (BaseMap.java:511-538): with the avatar in the
           same row/column, range 2-3 on a broadsides heading fires the enemy
           cannons (and eats the tick); 2-3 misaligned turns to a broadsides
           heading 1-in-2; distance <= 1 battles when aligned, else turns.
        3. Distance <= 1 for other creatures: attack-capable ones ENGAGE
           (battle, creature removed) — engagement is by proximity, not
           same-tile contact; wontattack creatures (whirlpools included)
           never battle — the whirlpool engulf scan in ``_finish_turn``
           carries Java's 542-553 engulf branch.
        4. Movement inside ``getValidMovesMask`` (BaseMap.java:633-717):
           wontattack creatures random-walk, attackers path toward the
           avatar; a zero intersection means no move this tick. PIRATES obey
           the rotate-then-move rule (BaseMap.java:573-578): sailing only
           when the intended dir equals ``sail_dir``, else the turn consumes
           the tick.
        """
        # Counted for the letter-command turn (T-28): FinishAll once a turn.
        self._finish_all_count += 1
        # The whirlpool is not moved here: LairWare WhirlPool runs from the
        # key-wait loop on its own real-time clock (see _whirlpool_poll).

        # LairWare FinishAll (UltimaMisc.c:1112-1126): on horseback or aboard
        # ship the monsters act only every other turn (zp[0xCD] flips
        # 255/0 each mounted turn and runs on 255); on foot, every turn.
        # The flip byte is the party's, shared with towns (T-29).
        if self.party.finish_all_skips():
            return

        # FinishAll: while time is stopped (gTimeNegate) neither SpawnMonster
        # nor MoveMonsters runs, and only here does the count drop
        # (UltimaMisc.c:1120-1125): 10 turns on foot, 20 mounted (T-13).
        if self.party.aura.get_type() == AuraType.QUICKNESS:
            self.party.aura.pass_turn()
            return

        # SpawnMonster then MoveMonsters; the 6/134 gate lives in the spawn
        # call.
        if self.random_encounters_enabled:
            self._spawn_wandering_creature()

        if self.game_map is None:
            return
        width = self.game_map.width
        height = self.game_map.height

        survivors: list[dict[str, Any]] = []
        encounter_creature: dict[str, Any] | None = None
        engaged = False
        snapshot = list(self.creatures)

        for i, c in enumerate(snapshot):
            tile_name = str(c.get("tile_name", ""))
            cx, cy = c["x"], c["y"]
            if tile_name == "whirlpool":
                # Moved by _move_whirlpool above, not by MoveMonsters.
                survivors.append(c)
                continue

            cr_def = (
                self.asset_mgr.get_creature(tile_name)
                if self.asset_mgr is not None
                else None
            )
            wontattack = (
                cr_def.wontattack if cr_def is not None else bool(c.get("wontattack"))
            ) and not c.get("hunts")  # Ambrosia's 0xC0 horses/jester (Q29)

            # 1. Java despawns beyond MAX_CREATURE_DISTANCE; the original
            # keeps every monster on the map until it dies (USER-DIRECTED
            # DEVIATION, original-game spawning, 2026-11-21).
            dist = movement_distance(width, height, cx, cy, self.party.x, self.party.y)

            # 3. Hostile creatures: engage at distance <= 1 (BaseMap.java:540-558).
            if dist <= 1 and not wontattack:
                encounter_creature = c
                # Java 557 attackAt + break — see above.
                self.creatures = survivors + snapshot[i + 1:]
                engaged = True
                break

            # 4. LairWare MoveMonsters (UltimaMisc.c:1191-1236, user ruling
            # 2026-11-22): a hostile non-pirate tries the diagonal step toward
            # the party, then the vertical one, then the horizontal one; a
            # diagonal step onto the party starts the fight. Java's cardinal-
            # only step left monsters snagged on terrain for good, and since
            # the original never despawns, 32 snagged monsters stopped all
            # spawning (seed 3 starved grinding near Britain).
            if not wontattack:
                step = self._lw_monster_step(c, cr_def, width, height)
                if step == "attack":
                    encounter_creature = c
                    self.creatures = survivors + snapshot[i + 1:]
                    engaged = True
                    break
                if step is not None:
                    c["x"], c["y"] = step
                survivors.append(c)
                # LairWare moveshoot: pirates fire, dragons breathe. A hunter
                # (0xC0) still takes this path after Exodus falls
                # (UltimaMisc.c:1195, 1327-1328), so the shots go on too.
                if tile_name in self.LW_SHOOTERS:
                    self._lw_monster_shoot(c)
                continue

            # Movement inside the valid-moves mask (BaseMap.java:562-608).
            mask = self._creature_valid_moves_mask(c, cr_def, wontattack)
            if wontattack:
                move_dir = random_valid_direction(mask)
            else:
                toward = get_relative_direction_mask(
                    width, height, self.party.x, self.party.y, cx, cy
                )
                toward &= mask
                if toward > 0:
                    move_dir = random_valid_direction(toward)
                else:
                    move_dir = None  # Java getPath null → no move this tick
            if move_dir is None:
                survivors.append(c)
                continue

            c["x"] = cx + move_dir.dx
            c["y"] = cy + move_dir.dy
            if self.game_map.border_behavior == "wrap":
                c["x"] %= width
                c["y"] %= height
            else:
                c["x"] = max(0, min(width - 1, c["x"]))
                c["y"] = max(0, min(height - 1, c["y"]))

            survivors.append(c)

        if not engaged:
            self.creatures = survivors

        if encounter_creature is not None:
            # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): debug cheat
            # harness (GBC cheat.c:414-825) — NOFIGHT: no random battles; the
            # creature-contact engagement resolves without entering combat
            # (the engaged creature is still consumed by the contact scan).
            if not debug.CHEATS.nofight:
                self._trigger_combat(
                    encounter_creature.get("tile_name", "orc"), encounter_creature
                )

    def _lw_monster_step(self, c: dict[str, Any], cr_def, width: int, height: int):
        """LairWare GetMonsterDir + MoveMonsters: the step toward the party
        (shortest way over the wrap seams, as LW's byte-wrapped delta * 4
        sign gives), trying (dx, dy), then (0, dy), then (dx, 0). Returns
        "attack" when the first step lands on the party, the new (x, y), or
        None (stays put)."""
        wrap = self.game_map.border_behavior == "wrap"

        def heading(delta: int, span: int) -> int:
            if wrap:
                delta = ((delta + span // 2) % span) - span // 2
            return (delta > 0) - (delta < 0)

        cx, cy = c["x"], c["y"]
        dx = heading(self.party.x - cx, width)
        dy = heading(self.party.y - cy, height)

        def norm(x: int, y: int) -> tuple[int, int]:
            if wrap:
                return x % width, y % height
            return max(0, min(width - 1, x)), max(0, min(height - 1, y))

        first = norm(cx + dx, cy + dy)
        if first == (self.party.x, self.party.y):
            return "attack"
        for sx, sy in ((dx, dy), (0, dy), (dx, 0)):
            if sx == 0 and sy == 0:
                continue
            tx, ty = norm(cx + sx, cy + sy)
            if (tx, ty) == (cx, cy) or (tx, ty) == (self.party.x, self.party.y):
                continue
            if self._creature_can_enter(c, cr_def, tx, ty):
                return (tx, ty)
        return None

    # LairWare ValidMonsterDir (UltimaMisc.c:263-272): map values 0x29..0x3F
    # (serpent 0x34, Man-O-War 0x38, pirate 0x3C) move only onto water (0);
    # every other monster only onto grass, brush, forest or floor (4, 8, 12,
    # 32). Lava, snakes, shrines and the like are closed to them.
    LW_SEA_MONSTERS = frozenset({"serpent", "squid", "pirate"})
    LW_LAND_TERRAIN = frozenset({"grass", "brush", "forest", "floor"})

    def _lw_monster_terrain_ok(self, kind: str, tx: int, ty: int) -> bool:
        """ValidMonsterDir on the port's map: the terrain test above, and no
        parked ship, horse or dropped chest there (map values 0x2C, 0x28 and
        0x24 of their own in LairWare's grid, so never 0 or 4/8/12/32)."""
        tile = self.game_map.get_tile(tx, ty)
        name = str(getattr(tile, "name", "")).lower()
        # The whirlpool also moves only onto water (WhirlPool, UltimaMain.c:2973-2978).
        if kind in self.LW_SEA_MONSTERS or kind == "whirlpool":
            if name != "water":
                return False
        elif name not in self.LW_LAND_TERRAIN:
            return False
        if (tx, ty) in self._lw_moon_tiles():
            return False
        return not any(
            o.get("x") == tx and o.get("y") == ty
            for o in objects_on(self.party, self.game_map)
        )

    def _lw_moon_tiles(self) -> set[tuple[int, int]]:
        """Sosaria tiles MoonGateUpdate writes into LairWare's map
        (UltimaMisc.c:1555-1566): the gate (136) at the Trammel site, and
        Dawn's town (24) at LocationX/Y[8] on a double new moon. Neither is a
        value ValidMonsterDir or SpawnMonster accepts (UltimaMisc.c:263-272,
        1177-1180), so no monster steps or spawns there."""
        if self.game_map is None or str(self.map_id) != "0":
            return set()
        tiles = {
            (g.x, g.y) for g in self.game_map.moongates if g.phase == self.trammel_phase
        }
        if self.trammel_phase == 0 and self.felucca_phase == 0:
            tiles |= {
                (p.x, p.y) for p in getattr(self.game_map, "portals", ())
                if p.dest_map_id == 11
            }
        return tiles

    # LairWare WhirlXtable / WhirlYtable (UltimaMain.c:65-66).
    WHIRL_HEADINGS: tuple[tuple[int, int], ...] = (
        (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1),
    )

    def _whirlpool_poll(self) -> None:
        """One call of LairWare WhirlPool from the main loop's key wait
        (UltimaMain.c:1042-1043, 2963-2972)::

            gWhirlCtr--;
            if (gWhirlCtr > 0) return;
            gWhirlCtr = 4;
            if (Party[3] != 0) { DrawMap(xpos, ypos); return; }

        so it moves every 4th 5/60 s poll, Sosaria only. When it drifts onto
        the ship, GoWhirlPool takes the party (Whirl3, :3010-3012)."""
        self._whirl_ctr -= 1
        if self._whirl_ctr > 0:
            return
        self._whirl_ctr = realtime.WHIRL_CTR_RESET
        if str(self.map_id) != "0":
            return
        self._move_whirlpool()
        self._check_whirlpool_engulf()

    def _move_whirlpool(self) -> None:
        """LairWare WhirlPool (UltimaMain.c:2959-3013), one step.

        Seven times in eight (``RandNum(0, 7) != 0``) the whirlpool moves one
        tile along its heading (WhirlDX, WhirlDY: any of eight directions)
        when that tile is open water (map value 0). A parked ship there
        (0x2C) is destroyed and the whirlpool takes its place ("A ship was
        destroyed!", message 110). Otherwise (the 1-in-8 roll, land, a
        monster, a chest) it stays and takes a new heading from the table.
        Sosaria only (``Party[3] != 0`` returns at once). The party's own
        ship is no map value, so the whirlpool moves onto it (and engulfs)."""
        if self.game_map is None or str(self.map_id) != "0":
            return
        w, h = self.game_map.width, self.game_map.height
        for c in self.creatures:
            if c.get("tile_name") != "whirlpool":
                continue
            dx, dy = c.get("dir") or (1, 1)
            if random.randint(0, 7) != 0:
                nx, ny = (c["x"] + dx) % w, (c["y"] + dy) % h
                tile = self.game_map.get_tile(nx, ny)
                water = str(getattr(tile, "name", "")).lower() == "water"
                monster = any(
                    o is not c and o.get("x") == nx and o.get("y") == ny
                    for o in self.creatures
                )
                objs = [
                    o for o in objects_on(self.party, self.game_map)
                    if (o.get("x"), o.get("y")) == (nx, ny)
                ]
                if water and not monster and not objs:
                    c["x"], c["y"] = nx, ny
                    continue
                if water and not monster and all(
                    str(o.get("tile", "")).lower() == "frigate" for o in objs
                ):
                    for o in objs:
                        self.party.dynamic_objects.remove(o)
                    c["x"], c["y"] = nx, ny
                    if self.audio is not None:
                        self.audio.play_sfx(sfx.SIREN)  # the original's siren ($7503)
                    self.text_log.add_message("A SHIP WAS DESTROYED!")
                    continue
            c["dir"] = list(self.WHIRL_HEADINGS[random.randint(0, 7)])

    def _creature_can_enter(self, c: dict[str, Any], cr_def, tx: int, ty: int) -> bool:
        """One tile of the valid-moves test: terrain (LairWare
        ValidMonsterDir), no portal, no other creature, not the party's tile
        unless the creature may step on it."""
        if cr_def is None:
            return False
        if (tx, ty) in {(p.x, p.y) for p in getattr(self.game_map, "portals", ())}:
            return False
        kind = str(c.get("tile_name", "")).lower()
        if not self._lw_monster_terrain_ok(kind, tx, ty):
            return False
        if tx == self.party.x and ty == self.party.y and not cr_def.can_move_onto_avatar:
            return False
        return not any(
            other is not c and other.get("x") == tx and other.get("y") == ty
            for other in self.creatures
        )

    def _creature_valid_moves_mask(self, c: dict[str, Any], cr_def, wontattack: bool) -> int:
        """Java ``objects/BaseMap.java:637-698`` ``getValidMovesMask`` for a
        creature: each direction passes ``canCreatureMoveOn`` (rule-based
        sailable/swimmable/unwalkable gating), never steps onto the avatar's
        tile unless the creature can move onto the avatar, and never onto a
        tile another creature occupies (``hasBlockingCreatureAt``).
        """
        # deferred (review minors): Java's mask also excludes tiles held by
        # map people (hasBlockingPersonAt, BaseMap.java:746-760) — the
        # Sosaria creature map carries no people, so this is inert here.
        mask = 0
        if self.game_map is None or cr_def is None:
            return mask
        wrap = self.game_map.border_behavior == "wrap"
        portal_coords = {(p.x, p.y) for p in getattr(self.game_map, "portals", ())}
        for d in _DIRECTION_VALUES:
            tx = c["x"] + d.dx
            ty = c["y"] + d.dy
            if not wrap and not (
                0 <= tx < self.game_map.width and 0 <= ty < self.game_map.height
            ):
                # Off-map: Java adds the direction only for fleeing monsters.
                continue
            tx %= self.game_map.width
            ty %= self.game_map.height
            if (tx, ty) in portal_coords:
                continue
            tile = self.game_map.get_tile(tx, ty)
            if tile is None:
                continue
            # LairWare ValidMonsterDir (UltimaMisc.c:263-272).
            canmove = self._lw_monster_terrain_ok(
                str(c.get("tile_name", "")).lower(), tx, ty
            )
            if (
                tx == self.party.x
                and ty == self.party.y
                and not cr_def.can_move_onto_avatar
            ):
                canmove = False
            if any(
                other is not c and other.get("x") == tx and other.get("y") == ty
                for other in self.creatures
            ):
                canmove = False
            if canmove:
                mask |= d.mask
        return mask

    # LairWare map values 0x3C and 0x74 (UltimaMisc.c:1224, 1242).
    LW_SHOOTERS = ("pirate", "dragon")
    # GetXY values 0x08, 0x46, 0x48 stop the shot (screen tiles, tile * 2).
    LW_SHOT_BLOCKERS = ("mountains", "wall", "blank")

    def _lw_monster_shoot(self, c: dict[str, Any]) -> None:
        """LairWare moveshoot (UltimaMisc.c:1245-1278): half the time a pirate
        or dragon in the 11x11 view fires toward the party, each axis
        stepping toward it on its own (so diagonals too), up to 3 tiles,
        stopped by mountains, walls, the void and any tile the party can't
        see. Reaching the party is
        BombTrap (UltimaMain.c:1728): every living member loses
        (rand & 0x77) + 8 hit points."""
        if random.randint(0, 255) > 127:
            return
        rx, ry = self.party.x - c["x"], self.party.y - c["y"]
        if abs(rx) > 5 or abs(ry) > 5:  # off the 11x11 screen
            return
        dx, dy = (rx > 0) - (rx < 0), (ry > 0) - (ry < 0)
        from py_exodus.combat import fx

        # PlaySoundFile("Shoot", TRUE): a pirate's broadside ($FB, $7987),
        # async, then the ball (0x7A) one tile per DrawMapPause.
        steps = fx.sound_step(sfx.CANNON, wait=False)
        w, h = self.game_map.width, self.game_map.height
        # LairWare traces the shot over the screen DrawMap just drew, where
        # every tile hidden from the party is void (0x48, UltimaGraphics.c:
        # 603-625; moveshoot UltimaMisc.c:1255-1266): the shot stops at the
        # first tile the party can't see. The port's own view decides what
        # it sees (user ruling Q30): the original's sight (field_of_view),
        # where a cell holding a monster or object never blocks.
        from py_exodus.world.field_of_view import compute_fov

        seen = (
            None
            if self.game_map.no_line_of_sight
            else compute_fov(
                self.game_map,
                self.party.x,
                self.party.y,
                occupied=[
                    (o["x"], o["y"])
                    for o in self.creatures + objects_on(self.party, self.game_map)
                ],
            )
        )
        x, y = c["x"], c["y"]
        path: list[tuple[int, int]] = []
        struck: list[int] = []
        reached = False
        for _ in range(3):
            x, y = x + dx, y + dy
            if abs(self.party.x - x) > 5 or abs(self.party.y - y) > 5:
                break
            tile = self.game_map.get_tile(x % w, y % h)
            if getattr(tile, "name", tile) in self.LW_SHOT_BLOCKERS:
                break
            if seen is not None and (x % w, y % h) not in seen:
                break
            path.append((x % w, y % h))
            if (x, y) == (self.party.x, self.party.y):
                reached = True
                struck = self._lw_bomb_party()
                break
        if path:
            steps.append(fx.FxStep("missile", path=list(path), tile=fx.FIRE_TILE))
        # BombTrap at the party (UltimaMain.c:1728-1742): each living member
        # in turn takes the Hit sound, synchronously (their row inverted in
        # LairWare; here the burst on the ship).
        party_pos = (self.party.x, self.party.y)
        for _ in struck:
            steps.append(fx.FxStep("burst", pos=party_pos, tile=fx.FIRE_TILE, sound=sfx.HIT))
        self._play_cannon_fx(steps)
        if reached:
            if self.party.is_party_dead():
                self.flush_cannon_fx()  # the shot plays out at once, before the end
            self.check_party_death()

    def _lw_bomb_party(self) -> list[int]:
        """BombTrap's damage (UltimaMain.c:1728-1742): every living member
        loses chests.c64_bomb_damage on the surface (C64 $5BA9: the BCD
        ``rand & $77`` plus 8). Returns the members struck, in order; their
        Hit sounds play in the shot's timeline."""
        from py_exodus.world.chests import c64_bomb_damage

        struck: list[int] = []
        for i, m in enumerate(self.party.members):
            if m.is_disabled():  # CheckAlive
                continue
            struck.append(i)
            m.apply_damage(c64_bomb_damage(0, random), True)  # C64 $79CD -> $5BA9
            if m.hp < 1 and not m.is_dead():  # HPSubtract: under 1 is dead
                m.status = Status.DEAD
        return struck

    def _trigger_combat(self, creature_name: str, creature: dict[str, Any] | None = None) -> None:
        """Initiate tactical combat screen with creature.

        Java truth: the arena map comes from ``Context.getCombatMap``
        (Context.java:303-326) — the tile-rule combat map of the tile the
        CREATURE stands on, overridden by the swim/sail variants and the
        party's transport.
        """
        if self.asset_mgr is None:
            return
        # The turn's shots end before the fight: their lines go to the log
        # first; the fight's own warble would cut their sounds off.
        self.flush_cannon_fx(sound=False)

        c_tile = creature_name.lower()
        # Ambrosia's horses and jester fight as themselves: AttackCode takes
        # gMonType from the monster's tile (UltimaMain.c:1342; user ruling Q29).
        if c_tile not in ("orc", "skeleton", "giant", "thief", "daemon", "fighter", "wizard", "pincher", "dragon", "balron", "pirate", "serpent", "squid", "horse", "jester"):
            c_tile = "orc"

        creature_x = int(creature.get("x", self.party.x)) if creature else self.party.x
        creature_y = int(creature.get("y", self.party.y)) if creature else self.party.y
        c_def = self.asset_mgr.get_creature(c_tile)
        if c_def is None:
            c_def = self.asset_mgr.get_creature("thief" if c_tile == "pirate" else c_tile)

        conflict_map_id = get_combat_map_id(
            c_def if c_def is not None else creature_name,
            creature_x,
            creature_y,
            self.party.x,
            self.party.y,
            self.party.transport,
            self.game_map,
        )

        # Java GameScreen.endCombat (GameScreen.java:416-431) re-reads the
        # encounter CREATURE's overworld tile at combat end: the chest lands
        # there when the tile is walkable, a pirate otherwise leaves a frigate (only when the party is not
        # aboard a ship: LairWare AttackCode, UltimaMain.c:1354-1357).
        encounter_tile = self.game_map.get_tile(creature_x, creature_y) if self.game_map else None
        encounter_unwalkable = bool(
            getattr(encounter_tile, "attribs", 0) & TileAttrib.UNWALKABLE
        ) if encounter_tile is not None else False

        try:
            from py_exodus.screens.combat_screen import CombatScreen
            from py_exodus.world.loader import MapLoader

            loader = MapLoader(self.asset_mgr)
            c_map = loader.load_conflict_map(conflict_map_id)
            combat_scr = CombatScreen(
                party=self.party,
                combat_map=c_map,
                creature_tile=c_tile,
                asset_mgr=self.asset_mgr,
                audio=self.audio,
                return_screen=self,
                manager=self.manager,
                context_map_id=self.game_map.id if self.game_map else None,
                encounter_x=creature_x,
                encounter_y=creature_y,
                encounter_tile_walkable=not encounter_unwalkable,
                # C64: the name comes from the party's position.
                creature_variant=variant_at(self.party.x, self.party.y),
            )
            if self.manager is not None:
                self.manager.push_screen(combat_scr)
            else:
                self.next_screen = combat_scr
                self.is_finished = True
        except Exception:
            pass

    def _check_random_encounter(self) -> None:
        """Advance wandering creatures and check proximity encounters."""
        self._update_creatures()

    def _restore_world_state(self, world_state: dict[str, Any] | None) -> None:
        """Rebuild the saved wandering/sea creatures onto the Sosaria map.

        Java truth: ``GameScreen.java:300-312`` — after loading the save game,
        the saved monsters are re-created on the SOSARIA map from the saved
        tile ids/positions (all of them, as LairWare's LoadUltimaMap reloads
        the whole MONS table; Java took 8). User ruling (2026-11-10 amendment): whirlpools
        are NOT excluded, so a saved block owns the fixtures too — the free
        re-seed from ``_load_world_map`` is dropped here (exactly those
        entries are replaced by the saved ones, so there can never be
        duplicates); without a block (legacy saves) the Task 9 re-seed
        fallback stays untouched. Mid-session map prepares (Ambrosia
        round trips) keep re-seeding via ``_load_world_map`` per Java
        GameScreen.java:111-121. ``on_enter`` then purges any creature
        standing on the party's tile (combat re-trigger guard). Saved world
        state only ever originates from a Sosaria Q-save, so non-Sosaria
        loads ignore it. Documented deviation (user ruling 2026-11-10,
        R2 rider): a saved creature's ``hp`` is restored too — Java's
        GameScreen.java:300-312 rebuilds monsters at full health and
        discards the saved hp.
        """
        if not world_state or str(self.map_id) != "0":
            return
        # Guard a malformed block (R1): a hand-edited save can carry a
        # non-dict "overworld" value (e.g. a bare list). Treat it as absent
        # — the free re-seed fallback stays (Java degrades to the roster
        # screen on an unreadable record rather than crashing).
        if not isinstance(world_state, dict):
            return
        saved_monsters = world_state.get("monsters")
        if not isinstance(saved_monsters, list) or not saved_monsters:
            return
        # The block owns the whirlpool fixtures at load: drop the free
        # re-seed before restoring, so the saved fixtures replace them
        # (no duplicates).
        # The saved block also replaces anything a fresh map started with.
        self.creatures = []
        # LairWare PutSosaria/LoadUltimaMap keep the whole 32-slot monster
        # table and the one whirlpool (UltimaMisc.c:839-857, 893-917); Java
        # restored only 8. A block from before batch M can hold Java's two
        # whirlpools: the first one is kept.
        has_whirlpool = False
        for m in saved_monsters:
            tile_name = str(m.get("tile_name", "")).lower()
            if not tile_name:
                continue
            if tile_name == "whirlpool":
                if has_whirlpool:
                    continue
                has_whirlpool = True
            creature = {
                "name": str(m.get("name", "")),
                "tile_name": tile_name,
                "tile": str(m.get("tile", m.get("tile_name", ""))),
                "x": int(m.get("x", 0)),
                "y": int(m.get("y", 0)),
            }
            if tile_name == "whirlpool":
                # Fixture whirlpools carry the wontattack flag for saves
                # without a creatures.xml-backed asset manager: they never
                # attack, only random-walk over water (BaseMap.java:564-565).
                creature["wontattack"] = True
            if m.get("hp") is not None:
                creature["hp"] = int(m["hp"])
            # An old save's spawn "variant" (and its variant name) is
            # ignored: names come from the party's position (C64).
            if c_def_name := self._base_creature_name(tile_name):
                creature["name"] = c_def_name
            if tile_name == "whirlpool":
                # WhirlDX/WhirlDY; saves before batch M carry none, so the
                # map resource's (+1, +1).
                d = m.get("dir")
                creature["dir"] = [int(d[0]), int(d[1])] if d else [1, 1]
            # An old save's "wander" flag (LW HPMON 0x40, after the fall)
            # is ignored: the game ends when Exodus falls (user ruling
            # 2026-11-25), so every monster hunts.
            self.creatures.append(creature)
        if not has_whirlpool:
            self.creatures.insert(0, self._lw_start_whirlpool())

    def _base_creature_name(self, tile_name: str) -> str | None:
        """creatures.xml's plain name for a tile ("Man-O-War" for squid)."""
        c_def = self.asset_mgr.get_creature(tile_name) if self.asset_mgr else None
        return c_def.name if c_def is not None else None

    @staticmethod
    def _monster_block(creatures: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The saved Sosaria monster table.

        Every creature, the whirlpool included (user ruling 2026-11-10:
        whirlpools save like any other creature). LairWare PutSosaria
        (UltimaMisc.c:839-857) writes the whole monster table and the
        whirlpool; Java kept the first 8.
        """
        saved_monsters = []
        for c in creatures:
            entry = {
                "name": c.get("name", ""),
                "tile_name": c.get("tile_name", ""),
                "tile": c.get("tile", ""),
                "x": int(c.get("x", 0)),
                "y": int(c.get("y", 0)),
            }
            if c.get("hp") is not None:
                entry["hp"] = int(c["hp"])
            if c.get("dir"):
                entry["dir"] = [int(v) for v in c["dir"]]  # WhirlDX/DY
            saved_monsters.append(entry)
        return saved_monsters

    def death_autosave(self) -> bool:
        """The autosave at each death and at a wipe, unless Settings -> Save
        at a death is off (``manager.death_save``, user ruling 2026-12-04):
        then the save stays as it was, as when a C64 player popped the disk
        out, and Journey Onward resumes from the last save."""
        if not getattr(self.manager, "death_save", True):
            return False
        return self.autosave()

    def autosave(self) -> bool:
        """LairWare's classic AutoSave (user ruling 2026-11-25).

        LW's classic preferences set U3PrefAutoSave (PrefsDialog.m:111), so
        PutRoster/PutParty/PutSosaria run on entering a town, castle or
        dungeon (enterdone, UltimaMain.c:1486-1494), on the whirlpool trip into
        Ambrosia (UltimaMain.c:3048-3060), at each death
        (HPSubtract, UltimaMain.c:3254-3266) and at a wipe (CheckAllDead,
        UltimaMain.c:2798-2810). Every one writes the single save slot as
        the game stands on Sosaria: the party at its Sosaria square (its
        place in a town or dungeon is not kept, as Journey Onward resumes on
        Sosaria and towns reset on entry) with Sosaria's monsters. On
        Ambrosia that is the spot the whirlpool took it from, on its ship,
        with the Sosaria map it left (GoWhirlPool's own save). Silent, and
        only in the player's own game (``save_system.autosave_allowed``).

        LW also saves on leaving one (Routine6E6B, UltimaMisc.c:1336-1347)
        and on the whirlpool trip back from Ambrosia, which counts as a town
        (UltimaMain.c:3094-3104); those leave-time saves were dropped by
        user ruling 2026-12-04, so the
        save matches the 1983 manual's rule that the game resumes "where
        you last saved or entered a town".
        """
        from py_exodus.paths import party_save_path
        from py_exodus.save_system import (
            SaveSystem,
            autosave_allowed,
            sync_roster,
        )

        if not autosave_allowed(self.manager):
            return False
        creatures = self.creatures
        extra: dict[str, Any] = {}
        if str(self.map_id) != "0":
            stash = getattr(self, "_sosaria_creatures", None)
            creatures = stash if stash is not None else []
            ret = getattr(self.party, "whirlpool_return", None)
            if ret is not None:
                extra.update(x=int(ret[0]), y=int(ret[1]))
            extra["transport"] = Transport.SHIP.value
            extra["whirlpool_return"] = None
        extra["overworld"] = {"monsters": self._monster_block(creatures)}
        # A Sosaria record is on the surface, even from inside a dungeon.
        extra["dungeon_level"] = 0
        try:
            SaveSystem.save_game(self.party, party_save_path(), extra=extra)
            # PutRoster goes with every PutParty (UltimaMain.c:1490, 2803,
            # 3051, 3100, 3261; UltimaMisc.c:1344).
            sync_roster(self.party)
        except Exception:
            return False
        return True

    def _save_game(self) -> None:
        """Save party progress to JSON file.

        Java truth: GameScreen.java:557-563 — Q is the save command on every
        GameScreen map, but only SOSARIA (map id 0) accepts it: "Saved Game."
        there, "ONLY ON SURFACE!" anywhere else. Both paths fall through the
        keyUp tail and consume a turn.

        Java Context.saveGame (Context.java:138-193) additionally serializes
        the SOSARIA map's dynamic state into the party record: the map
        creatures in list order with positions and tile ids (every one, as
        LairWare's PutSosaria; Java kept the first 8), and the map
        objects (embarked frigates/chests) — the objects already live in
        ``party.dynamic_objects`` here and ride along in the party dict.
        GameScreen.java:280-330 restores both on the next load.
        Documented deviation (user ruling 2026-11-10): whirlpool entries are
        NOT skipped the way Java's Context.saveGame does (Java `continue`s
        whirlpools without freeing the slot); every creature saves
        regardless of kind, so the whirlpool rides in the block.
        Documented deviation (user ruling 2026-11-10, R2 rider): a
        creature's current ``hp`` persists in the block — Java's
        Context.saveGame records tile ids/positions only and discards hp,
        so a restored monster here resumes at the health it had.
        """
        if getattr(self.game_map, "id", None) == 0:
            try:
                from py_exodus.paths import party_save_path
                from py_exodus.save_system import SaveSystem

                SaveSystem.save_game(
                    self.party,
                    party_save_path(),
                    extra={"overworld": {"monsters": self._monster_block(self.creatures)}},
                )
                # C64 $6445 "Quit & save...", LairWare QuitSave's
                # move count (UltimaMain.c:2175-2182).
                self.text_log.add_message(f"Quit & save...\n{self.party.moves} MOVES")
            except Exception:
                self.text_log.add_message("Save failed!")
        else:
            self.text_log.add_message("ONLY ON SURFACE!")
            self.error_tone()  # Only on surface!, UltimaMain.c:2170
        self._consume_pass_turn()

    def update(self, dt: float) -> None:
        self.anim_timer += dt
        if self.anim_timer >= 0.2:
            self.anim_timer = 0.0
            self.anim_frame = (self.anim_frame + 1) % 16  # LW scrolls water in 16 steps

        # The moon phase is move-driven — Party.advance_moons runs from
        # _finish_turn per consumed turn (GBC funcs5.c:1272-1279).
        self.party.moons = self.moons

        # LairWare GetKeyMouse (UltimaMain.c:3456-3471) runs FullUpdate, and
        # so DoWind (:3284-3300), on every 5/60 s poll while gUpdateWhere is
        # 3, idle or not, prompts included. The Peer Gem picture
        # (UltimaGraphics.c:1496-1497, gUpdateWhere 20), the shrine picture
        # (ImageDisplay, UltimaMacIF.c:1998-2001) and Ztats
        # (UltimaMacIF.c:1384-1386, gUpdateWhere 9) stop it.
        if (
            not self.gem_view_active
            and self.shrine_member is None
            and self.stats_panel.inspect_index is None
        ):
            realtime.advance_wind(self.party, dt)

        self._main_loop_polls(dt)

        if self._cannon_timeline is not None and getattr(self, "_cannon_map", self.map_id) != self.map_id:
            self.flush_cannon_fx(sound=False)  # the map changed under it
        if self._cannon_timeline is not None:
            # Game time, as the sounds run; autoplay squeezes a shot into
            # its step through the budget (_cannon_budget).
            finished, started = self._cannon_timeline.advance(dt)
            self._on_cannon_steps(finished, started)
            if self._cannon_timeline is not None and self._cannon_timeline.done:
                self._end_cannon_fx()

    def _main_loop_polls(self, dt: float) -> None:
        """LairWare main loop (UltimaMain.c:1040-1056)::

            count = 60; /* SUPPOSED TO BE 0x25! */
            while (count > 0) {
                WhirlPool();
                key = GetKeyMouse(0);
                if (key) count = 0;
                count--;
                if (count == 40) DoAutoHeal();
            }
            ...
            if (!key) gKeyPress = ' ';

        While the party waits for a command, each 5/60 s poll calls
        WhirlPool once; after 60 polls (5 s) with no key the turn passes as
        Space would. DoAutoHeal is not ported (user ruling). A command's own
        prompt, Ztats and the pictures wait in GetKeyMouse alone: no
        whirlpool, no idle pass, and the count starts afresh after them."""
        polls = self._poll_clock.polls(dt)
        if not polls:
            return
        if not self._at_command_wait():
            self._idle_polls = 0
            return
        map_before = self.map_id
        for _ in range(polls):
            self._whirlpool_poll()
            if self.map_id != map_before or not self._at_command_wait():
                self._idle_polls = 0
                return
            if realtime.autoplay_on(self):
                self._idle_polls = 0
                continue
            self._idle_polls += 1
            if self._idle_polls >= realtime.IDLE_PASS_POLLS:
                self.handle_event(realtime.space_event())
                return

    def _at_command_wait(self) -> bool:
        """The main loop's own key wait (UltimaMain.c:1040-1050): no prompt,
        Ztats or picture up, and a live party on a screen still running."""
        return (
            not self.gem_view_active
            and self.shrine_member is None
            and self.stats_panel.inspect_index is None
            and not self.text_log.is_waiting_for_input
            and not self.is_finished
            and self.party.is_anyone_alive()
            # LairWare's shot is synchronous: the wait starts once it ends
            # (autoplay's own pace is never held: realtime.autoplay_on).
            and not (self.cannon_fx_playing and not realtime.autoplay_on(self))
        )

    def _render_cannon_fx(self, surface: pygame.Surface) -> None:
        """The step of a shot showing: the ball on its tile of the flight
        (one tile per DrawMapPause), or on the monster or ship it reached,
        or the burst on a monster destroyed."""
        timeline = self._cannon_timeline
        step = timeline.current if timeline is not None else None
        if step is None or self.game_map is None:
            return
        if step.kind == "missile" and step.path:
            i = min(len(step.path) - 1, int(timeline.progress() * len(step.path)))
            self._blit_cannon_ball(surface, step.path[i], step.tile)
        elif step.kind == "burst" and step.pos is not None:
            self._blit_cannon_ball(surface, step.pos, step.tile)

    def _blit_cannon_ball(self, surface: pygame.Surface, pos: tuple[int, int], tile: str) -> None:
        from py_exodus.ui.hit_orb import HIT_ORB_COLOURS, draw_hit_orb

        half = 5
        dx, dy = pos[0] - self.party.x, pos[1] - self.party.y
        if self.game_map.border_behavior == "wrap":
            map_w, map_h = self.game_map.width, self.game_map.height
            dx = (dx + map_w // 2) % map_w - map_w // 2
            dy = (dy + map_h // 2) % map_h - map_h // 2
        if abs(dx) > half or abs(dy) > half:
            return
        left, top = (half + dx) * TILE_SIZE, (half + dy) * TILE_SIZE
        if self.asset_mgr is not None:
            try:
                img = self.asset_mgr.get_tile_surface(tile)
                if img is not None:
                    surface.blit(img, (left, top))
                    return
            except Exception:
                pass
        draw_hit_orb(
            surface,
            (left + TILE_SIZE // 2, top + TILE_SIZE // 2),
            HIT_ORB_COLOURS.get(tile, HIT_ORB_COLOURS["fire"]),
        )

    def render(self, surface: pygame.Surface) -> None:
        surface.fill(EGA_BLACK)
        w, h = surface.get_width(), surface.get_height()

        scale = 3 if w >= 640 else 1
        v_size = 176 * scale

        if scale > 1:
            temp_v = pygame.Surface((176, 176))
            if self.world_renderer is not None and self.game_map is not None:
                self.world_renderer.render_viewport(
                    temp_v,
                    self.game_map,
                    center_x=self.party.x,
                    center_y=self.party.y,
                    anim_frame=self.anim_frame,
                    party=self.party,
                    dest_pos=(0, 0),
                    monsters=self.creatures + self._cannon_ghosts,
                    # moongate model per refs (GBC funcs5.c:1134-1152; LW
                    # UltimaMisc.c:1511-1560; NES Bank0F MoonGateTbl:734-771):
                    # the kwarg is the SLOW phase — only site[trammel] renders.
                    moon_phase=self.trammel_phase,
                )
            self._render_cannon_fx(temp_v)
            scaled_v = pygame.transform.scale(temp_v, (v_size, v_size))
            surface.blit(scaled_v, (0, 0))

            # Right Sidebar (Party Stats) at native high resolution
            self._render_stats_panel(
                surface,
                pygame.Rect(v_size, 0, w - v_size, h),
            )

            # Bottom HUD Text Log at native resolution
            self.text_log.render(
                surface,
                rect=pygame.Rect(0, v_size, v_size, h - v_size),
                draw_border=True,
            )
        else:
            if self.world_renderer is not None and self.game_map is not None:
                self.world_renderer.render_viewport(
                    surface,
                    self.game_map,
                    center_x=self.party.x,
                    center_y=self.party.y,
                    anim_frame=self.anim_frame,
                    party=self.party,
                    dest_pos=(0, 0),
                    monsters=self.creatures + self._cannon_ghosts,
                    # Same SLOW-phase gate visibility contract as above.
                    moon_phase=self.trammel_phase,
                )
            self._render_cannon_fx(surface)
            self._render_stats_panel(
                surface,
                pygame.Rect(176, 0, w - 176, h),
            )
            log_h = max(24, h - 176)
            self.text_log.render(
                surface,
                rect=pygame.Rect(0, 176, 176, log_h),
                draw_border=True,
            )

        if self.gem_view_active and self.game_map is not None:
            self._render_peer(surface, v_size)
        if self.shrine_member is not None:
            self._render_shrine_picture(surface, v_size)
        self._render_ztats(surface, v_size)

    def _render_shrine_picture(self, surface: pygame.Surface, pane: int) -> None:
        """The shrine picture over the map pane while a member is inside,
        from WHO ENTERS? to the last offering (shrine_member): ours (an ankh
        in a candlelit alcove, drawn like the dungeon close-ups), or the C64
        original's scene (SHRN) under ``--vignettes c64``."""
        from py_exodus.ui.vignettes import uses_c64
        from py_exodus.world.dungeon import DungeonCamera

        style = "c64" if uses_c64(self.asset_mgr) else "ours"
        cached = getattr(self, "_shrine_pic", None)
        if cached is None or cached[0] != style:
            camera = DungeonCamera(asset_mgr=self.asset_mgr)
            cached = self._shrine_pic = (style, camera.closeup_picture("shrine"))
        pic = cached[1]
        if pic.get_width() != pane:
            pic = pygame.transform.scale(pic, (pane, pane))
        surface.blit(pic, (0, 0))

    def _render_peer(self, surface: pygame.Surface, pane: int) -> None:
        """Peer Gem picture over the map pane (LairWare DrawMiniMap, see
        py_exodus/ui/gem_view.py); the party panel and log stay up."""
        from py_exodus.ui.gem_view import marker_visible, peer_sprites, render_gem_view

        transport = self.party.transport
        party_tile = (
            "frigate" if transport == Transport.SHIP
            else "horse" if transport == Transport.HORSE
            else "ranger"
        )
        render_gem_view(
            surface,
            pygame.Rect(0, 0, pane, pane),
            self.game_map,
            self.asset_mgr,
            (self.party.x, self.party.y),
            sprites=peer_sprites(self.game_map, self.party, self.creatures, self.asset_mgr),
            party_tile=party_tile,
            marker_on=marker_visible(self.anim_frame),
        )
