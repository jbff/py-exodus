"""The map view's line of sight: the original's bent ray (user ruling
2026-12-04). C64 UPDT $CA99-$CAFF and LairWare DrawMap
(UltimaGraphics.c:567-640) share it; it replaced gdx-exodus's
shadowcasting."""
import random

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.entities.party import Party
from py_exodus.ui.renderer import _occupied_cells
from py_exodus.world.field_of_view import compute_fov, sight_mask
from py_exodus.world.map import GameMap, MapNpc

FOREST, MOUNTAINS, WALL, VOID, GRASS = 6, 8, 0x46, 0x48, 2


def drawmap_reference(tiles: list[int]) -> list[int]:
    """LairWare DrawMap's hiding loop (UltimaGraphics.c:597-632), line for
    line, over the 121 shifted tile values; returns the array it leaves."""
    xhide = [1, 1, 1, 1, 1, 0, -1, -1, -1, -1, -1]
    yhide = [11, 11, 11, 11, 11, 0, -11, -11, -11, -11, -11]
    tile_array = list(tiles)
    flag1 = False
    offset, xm, ym = 120, 10, 10
    xt = yt = offset2 = 0
    while ym < 11 and offset >= 0:  # unsigned ym wraps to 255 past row 0
        if not flag1:
            xt, yt, offset2 = xm, ym, offset
        value = offset2 + xhide[xt] + yhide[yt]
        if value != 0x3C:
            offset2 = value
            value = tile_array[offset2]
            flag1 = False
            if value in (6, 8, 0x46, 0x48):
                tile_array[offset] = 0x48
            else:
                xt = xt + xhide[xt]
                yt = yt + xhide[yt]
                flag1 = True
        else:
            flag1 = False
        if not flag1:
            offset -= 1
            xm -= 1
            if xm < 0:
                xm = 10
                ym -= 1
    return tile_array


def hidden_by_reference(tiles: list[int]) -> list[bool]:
    out = drawmap_reference(tiles)
    return [a == 0x48 and b != 0x48 for a, b in zip(out, tiles)]


def mask_of(tiles: list[int]) -> list[bool]:
    return sight_mask([t in (FOREST, MOUNTAINS, WALL, VOID) for t in tiles])


def grid(**cells: int) -> list[int]:
    """An 11x11 grass view; keys like ``n1_e2`` = 1 north, 2 east."""
    tiles = [GRASS] * 121
    for key, value in cells.items():
        dx = dy = 0
        for part in key.split("_"):
            d, n = part[0], int(part[1:])
            dx += {"e": n, "w": -n}.get(d, 0)
            dy += {"s": n, "n": -n}.get(d, 0)
        tiles[(5 + dy) * 11 + 5 + dx] = value
    return tiles


def hidden_cells(mask: list[bool]) -> set[tuple[int, int]]:
    """Hidden cells as (dx, dy) from the party."""
    return {(i % 11 - 5, i // 11 - 5) for i, h in enumerate(mask) if h}


def test_open_ground_shows_the_whole_square():
    assert hidden_cells(mask_of([GRASS] * 121)) == set()


def test_forest_north_hides_the_column_behind_it():
    hidden = hidden_cells(mask_of(grid(n1=FOREST)))
    assert (0, -1) not in hidden  # the near face is seen
    for dy in range(-5, -1):
        assert (0, dy) in hidden
    # (1,-2) and (2,-3) walk in through the forest; (2,-2) goes diagonal.
    assert {(1, -2), (-1, -2), (2, -3), (-2, -3)} <= hidden
    assert (2, -2) not in hidden and (3, -3) not in hidden


def test_diagonal_forest_hides_only_its_own_diagonal_walks():
    hidden = hidden_cells(mask_of(grid(s1_e1=FOREST)))
    assert (2, 2) in hidden and (3, 3) in hidden and (5, 5) in hidden
    # (2,1) steps diagonal to (1,0) then home: seen. So are (3,2), (2,3).
    assert (2, 1) not in hidden and (3, 2) not in hidden and (2, 3) not in hidden
    # (4,3) -> (3,2) -> (2,1) -> (1,0): seen; (3,4) likewise.
    assert (4, 3) not in hidden and (3, 4) not in hidden
    assert (1, 1) not in hidden


def test_near_face_of_a_mountain_and_a_wall_is_seen():
    hidden = hidden_cells(mask_of(grid(s1=MOUNTAINS, w3=WALL)))
    assert (0, 1) not in hidden and (-3, 0) not in hidden
    assert (0, 2) in hidden and (-4, 0) in hidden and (-5, 0) in hidden
    assert (-2, 0) not in hidden


def test_top_left_cascade_through_hidden_cells():
    """Rays from the top-left pass through cells hidden earlier in the
    120-down order; the result matches the C loop."""
    tiles = grid(n1_w1=FOREST, n2=MOUNTAINS, w2=WALL)
    mask = mask_of(tiles)
    assert mask == hidden_by_reference(tiles)
    hidden = hidden_cells(mask)
    assert {(-2, -2), (-5, -5), (-3, -1), (0, -3), (-3, 0)} <= hidden
    assert (-3, -2) not in hidden  # (-2,-1), (-1,0), home
    assert (-1, -1) not in hidden and (0, -2) not in hidden


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6, 7, 8])
def test_matches_a_straight_transcription_of_drawmap(seed):
    rng = random.Random(seed)
    tiles = [rng.choice([GRASS] * 5 + [FOREST, MOUNTAINS, WALL]) for _ in range(121)]
    tiles[60] = GRASS
    assert mask_of(tiles) == hidden_by_reference(tiles)


# --- compute_fov on real maps -------------------------------------------------


@pytest.fixture(scope="module")
def asset_mgr() -> AssetManager:
    pygame.init()
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_definitions()
    return am


def _map(asset_mgr, border="fixed", size=20, no_los=False):
    grass = asset_mgr.get_tile_by_name("grass")
    return GameMap(
        id=99,
        name="Test",
        width=size,
        height=size,
        border_behavior=border,
        no_line_of_sight=no_los,
        tiles=[grass] * (size * size),
    )


def test_blockers_are_forest_mountains_and_wall_only(asset_mgr):
    m = _map(asset_mgr)
    for name in ("brush", "water", "lava", "energy_field", "locked_door", "towne"):
        m.set_tile(10, 9, asset_mgr.get_tile_by_name(name))
        assert (10, 7) in compute_fov(m, 10, 10), name
    for name in ("forest", "mountains", "wall"):
        m.set_tile(10, 9, asset_mgr.get_tile_by_name(name))
        fov = compute_fov(m, 10, 10)
        assert (10, 9) in fov and (10, 7) not in fov, name


def test_view_is_the_11x11_square_corners_included(asset_mgr):
    fov = compute_fov(_map(asset_mgr), 10, 10)
    assert (15, 15) in fov and (5, 5) in fov
    assert (16, 10) not in fov and (10, 4) not in fov
    assert len(fov) == 121


def test_a_monster_in_the_forest_does_not_block(asset_mgr):
    """The original keeps monsters in the map grid: the cell holds the
    monster's byte, not the forest's."""
    m = _map(asset_mgr)
    m.set_tile(10, 9, asset_mgr.get_tile_by_name("forest"))
    assert (10, 8) not in compute_fov(m, 10, 10)
    assert (10, 8) in compute_fov(m, 10, 10, occupied=[(10, 9)])


def test_wrapping_map_returns_raw_and_wrapped_cells(asset_mgr):
    m = _map(asset_mgr, border="wrap", size=64)
    m.set_tile(63, 0, asset_mgr.get_tile_by_name("mountains"))
    fov = compute_fov(m, 0, 0, occupied=[(-64, 64)])
    assert (63, 63) in fov and (-1, -1) in fov
    assert (63, 0) in fov and (-1, 0) in fov
    assert (62, 0) not in fov and (-2, 0) not in fov
    # occupied cells are matched after wrapping: (0, 0) is the party anyway,
    # so pass the mountain's cell in another wrap and it stops blocking.
    assert (62, 0) in compute_fov(m, 0, 0, occupied=[(-1, 64)])


def test_town_edge_cells_off_the_map_are_not_returned(asset_mgr):
    m = _map(asset_mgr)
    fov = compute_fov(m, 1, 1)
    assert all(0 <= x < 20 and 0 <= y < 20 for x, y in fov)
    assert (0, 0) in fov and (6, 6) in fov


def test_no_line_of_sight_maps_see_everything(asset_mgr):
    m = _map(asset_mgr, no_los=True)
    m.set_tile(10, 9, asset_mgr.get_tile_by_name("wall"))
    assert len(compute_fov(m, 10, 10)) == 121


def test_renderer_passes_monsters_people_and_objects_as_occupied(asset_mgr):
    m = _map(asset_mgr)
    m.npcs = [MapNpc(tile_index=20, tile_name="fighter", x=3, y=4, start_x=3, start_y=4)]
    party = Party()
    party.dynamic_objects = [{"tile": "chest", "x": 1, "y": 2}]
    party.objects_map_id = m.id
    cells = _occupied_cells(m, party, [{"x": 7, "y": 8}])
    assert cells == {(7, 8), (1, 2), (3, 4)}
