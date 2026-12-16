"""2D World Viewport Renderer, Camera tracking, and Collision checking."""
from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

import pygame

from py_exodus.constants import (
    TILE_SIZE,
    VIEWPORT_TILES,
    TileAttrib,
    Transport,
)
from py_exodus.world.field_of_view import compute_fov
from py_exodus.world import tile_effects
from py_exodus.entities.party import objects_on

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.entities.party import Party
    from py_exodus.world.map import GameMap


#: How the party is drawn when it isn't on foot.
_AVATARS = {Transport.SHIP: "frigate", Transport.HORSE: "horse"}

# Plain ints: see assets._UNWALKABLE.
_SNAKE = int(TileAttrib.SNAKE)
_CREATUREUNWALKABLE = int(TileAttrib.CREATUREUNWALKABLE)


def can_move_to(
    game_map: GameMap,
    target_x: int,
    target_y: int,
    transport: Transport | str = Transport.FOOT,
    party: Party | None = None,
) -> bool:
    """Validate whether the party can traverse into (target_x, target_y).

    Respects map border behavior (wrap vs exit vs fixed), terrain tile attributes,
    transport modality (foot, horse, ship), and NPC presence.
    """
    if isinstance(transport, str):
        t_str = transport.strip().lower()
        if t_str == "ship":
            transport = Transport.SHIP
        elif t_str == "horse":
            transport = Transport.HORSE
        else:
            transport = Transport.FOOT

    # Map border behavior
    if game_map.border_behavior == "wrap":
        target_x = target_x % game_map.width
        target_y = target_y % game_map.height
    else:
        if not (0 <= target_x < game_map.width and 0 <= target_y < game_map.height):
            # Exit borders allow stepping off map; fixed borders block movement
            return game_map.border_behavior == "exit"

    # Check tile walkability / sailability
    tile = game_map.get_tile(target_x, target_y)
    if tile is None:
        return False

    if transport == Transport.SHIP:
        if not tile.sailable or int(tile.attribs) & _SNAKE:
            return False
        # LairWare ValidDir (UltimaMain.c:3174-3176): a ship enters only water
        # or the whirlpool. A parked frigate is its own map tile there (0x2C),
        # so another ship cannot sail onto it.
        if any(
            str(obj.get("tile", "")).lower() == "frigate"
            and obj.get("x") == target_x
            and obj.get("y") == target_y
            for obj in objects_on(party, game_map)
        ):
            return False
    elif transport == Transport.HORSE:
        if not tile.walkable or int(tile.attribs) & _CREATUREUNWALKABLE:
            return False
    else:  # Transport.FOOT
        # LairWare ValidDir (UltimaMain.c:3178-3192), user ruling 2026-11-25
        # (ledger T-05): the force field passes only when every member
        # carries the Mark of Force (marks[3]). The refused step's 99 to the
        # first unmarked member is applied by the move handler
        # (OverworldScreen._apply_force_field_block, the town's equivalent).
        if tile.rule == "energy":
            return tile_effects.all_members_mark_of_force(party)
        # An unwalkable (water) tile holding a frigate object is enterable
        # on foot, so the frigate a beaten pirate leaves can be boarded on
        # its own tile. "frigate" is the only ship tile.
        # The party's objects belong to the surface map they were left on
        # (Party.objects_map_id). Unscoped, a frigate parked on Sosaria at
        # (54,31) made Death Gulch's counter letter at (54,31) walkable: the
        # raid walked onto the pub counter, the merchant behind it attacked,
        # and the party looted the chests behind it (live traces 2026-11-22).
        if not tile.walkable:
            if any(
                str(obj.get("tile", "")).lower() == "frigate"
                and obj.get("x") == target_x
                and obj.get("y") == target_y
                for obj in objects_on(party, game_map)
            ):
                return True
            return False

    # Check NPC collision
    for npc in game_map.npcs:
        if npc.x == target_x and npc.y == target_y:
            return False

    return True


def _occupied_cells(
    game_map: GameMap, party: Party | None, monsters: Iterable[dict[str, Any]]
) -> set[tuple[int, int]]:
    """Cells holding a monster, person or object that the view draws."""
    return {
        *((t["x"], t["y"]) for t in (*objects_on(party, game_map), *monsters)),
        *((p.x, p.y) for p in game_map.npcs),
    }


class WorldRenderer:
    """Renders 11x11 tile viewport (176x176 pixels) for world, city, and combat maps."""

    def __init__(
        self,
        asset_manager: AssetManager,
        tile_size: int = TILE_SIZE,
        viewport_tiles: int = VIEWPORT_TILES,
    ) -> None:
        self.asset_manager = asset_manager
        self.tile_size = tile_size
        self.viewport_tiles = viewport_tiles
        self.viewport_pixels = viewport_tiles * tile_size

    def render_viewport(
        self,
        surface: pygame.Surface,
        game_map: GameMap,
        center_x: int,
        center_y: int,
        anim_frame: int = 0,
        party: Party | None = None,
        fov: set[tuple[int, int]] | None = None,
        dest_pos: tuple[int, int] = (0, 0),
        monsters: Iterable[dict[str, Any]] = (),
        moon_phase: int | None = None,
        avatar: str | None = None,
    ) -> None:
        """Render the 11x11 tile window centered at (center_x, center_y).

        - Handles map wrapping for Sosaria (64x64 wrap-around).
        - Handles fixed or exit borders (e.g. cities, combat arenas).
        - Renders base terrain tiles with animation frame cycling.
        - Applies line-of-sight shading if game_map.no_line_of_sight is False.
        - Renders dynamic map objects (frigate, horse, chest) and NPCs.
        - Renders the party at the centre: ``avatar``, else by its transport.
        """
        ox, oy = dest_pos
        half = self.viewport_tiles // 2  # 5 for 11x11

        # Fill viewport bounds with black background
        surface.fill(
            (0, 0, 0),
            pygame.Rect(ox, oy, self.viewport_pixels, self.viewport_pixels),
        )

        is_wrap = (game_map.border_behavior == "wrap")
        width = game_map.width
        height = game_map.height

        # Calculate FOV if not provided and line of sight is enabled. The
        # original keeps monsters, people and objects in the map grid, so
        # their cells hide nothing whatever terrain lies under them.
        if fov is None and not game_map.no_line_of_sight:
            fov = compute_fov(
                game_map,
                center_x,
                center_y,
                occupied=_occupied_cells(game_map, party, monsters),
            )

        # 1. Render base terrain tiles
        for row in range(self.viewport_tiles):
            for col in range(self.viewport_tiles):
                map_x = center_x + (col - half)
                map_y = center_y + (row - half)

                # Check FOV visibility
                if fov is not None:
                    check_x = map_x % width if is_wrap else map_x
                    check_y = map_y % height if is_wrap else map_y
                    if (check_x, check_y) not in fov and (map_x, map_y) not in fov:
                        continue

                tile = game_map.get_tile(map_x, map_y)
                if tile is None:
                    continue

                tile_surf = self.asset_manager.get_tile_surface(tile.name, anim_frame)
                px = ox + col * self.tile_size
                py = oy + row * self.tile_size
                surface.blit(tile_surf, (px, py))

        def draw(name: str, x: int, y: int, frame: int, seen_only: bool = True) -> None:
            """Draw a sprite on a map cell, if the cell is in view."""
            dx, dy = x - center_x, y - center_y
            if is_wrap:
                dx = (dx + width // 2) % width - width // 2
                dy = (dy + height // 2) % height - height // 2
            col, row = half + dx, half + dy
            if not (0 <= col < self.viewport_tiles and 0 <= row < self.viewport_tiles):
                return
            if seen_only and fov is not None:
                cell = (x % width, y % height) if is_wrap else (x, y)
                if cell not in fov and (x, y) not in fov:
                    return
            surface.blit(
                self.asset_manager.get_tile_surface(name, frame),
                (ox + col * self.tile_size, oy + row * self.tile_size),
            )

        # 2. Parked ships and horses, and dropped chests. A parked frigate is
        # one still frame: it must not cycle the ship's frames.
        for obj in objects_on(party, game_map):
            draw(obj["tile"], obj["x"], obj["y"], 0 if obj["tile"] == "frigate" else anim_frame)

        # 3. Monsters, then people
        for mon in monsters:
            draw(mon["tile_name"], mon["x"], mon["y"], anim_frame)
        for npc in game_map.npcs:
            draw(npc.tile_name, npc.x, npc.y, anim_frame)

        # 4. The visible moongate. The caller passes the SLOW moon's
        # phase as ``moon_phase`` (USER-DIRECTED GBC-RULES DEVIATION,
        # 2026-11-14): the gate is visible at site[slow] only and every other
        # site renders nothing (GBC funcs5.c:1134-1152; LW UltimaMisc.c:1511-
        # 1560; NES Bank0F MoonGateTbl:734-771).
        if moon_phase is not None:
            for gate in game_map.moongates:
                if gate.phase == moon_phase:
                    draw("moongate", gate.x, gate.y, anim_frame, seen_only=False)

        # 5. The party. LairWare's ship faces one way and twiddles its flag
        # (TwiddleFlags), so the frigate animates like any other tile.
        if party is not None:
            draw(
                avatar or _AVATARS.get(party.transport, "ranger"),
                center_x,
                center_y,
                anim_frame,
                seen_only=False,
            )
