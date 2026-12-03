"""The C64 original's event scenes (--vignettes c64): the fountain (FNTN),
the Mark's red-hot rod (BRND), the Time Lord (TIME) and a shrine (SHRN),
11x11 tile grids drawn with the active tile set in the map pane."""
from __future__ import annotations

import hashlib
import json

import pygame
import pytest

from py_exodus.__main__ import main, parse_args
from py_exodus.assets import (
    DEFAULT_VIGNETTES,
    VIGNETTE_SETS,
    AssetManager,
    vignettes_listing,
)
from py_exodus.constants import BASE_HEIGHT, BASE_WIDTH, SCALE, Direction, Profession, Race
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.ui.vignettes import VIGNETTE_CODES, load_grid, render_vignette
from py_exodus.world import shrine
from py_exodus.world.map import DungeonTile

WINDOW = (BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE)  # 960 x 720
PANE = 176 * SCALE
#: The pane below the dungeon's "LVL: DIR:" line.
BELOW_STATUS = pygame.Rect(0, 48, PANE, PANE - 48)

#: The tiles each scene uses (water 0, force field 32, lava 33, moongate
#: 34, wall 35, blank 36), and one row of each as the C64 files hold it.
SCENE_TILES = {
    "fountain": {0, 35, 36},
    "rod": {33, 35, 36},
    "timelord": {32, 34, 35, 36},
    "shrine": {0, 32, 35, 36},
}
ROWS = {
    "fountain": (7, [36, 35, 0, 0, 0, 0, 0, 0, 35, 35, 36]),
    "rod": (5, [35, 35, 35, 35, 35, 33, 35, 35, 35, 35, 35]),
    "timelord": (7, [32, 35, 36, 35, 35, 34, 35, 35, 36, 35, 32]),
    "shrine": (3, [35, 36, 36, 36, 32, 32, 32, 36, 36, 36, 35]),
}

#: The dungeon tile the party stands on for each close-up.
DUNGEON_TILES = {
    "fountain": DungeonTile.FOUNTAIN_HEAL,
    "rod": DungeonTile.MARK_FIRE,
    "timelord": DungeonTile.TIME_LORD,
}


def _sha1(surface):
    return hashlib.sha1(pygame.image.tobytes(surface, "RGB")).hexdigest()


def _assets(vignettes=None, tiles=None):
    am = AssetManager(assets_dir="assets", tileset=tiles, vignettes=vignettes)
    am.load_tiles()
    am.load_xml_definitions()
    return am


# --- the grids ------------------------------------------------------------------


@pytest.mark.parametrize("kind", sorted(VIGNETTE_CODES))
def test_grid_json_loads_and_is_11_by_11(kind):
    am = AssetManager(assets_dir="assets")
    path = am.resolve_path("maps", f"vignette_{VIGNETTE_CODES[kind].lower()}.json")
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert VIGNETTE_CODES[kind] in doc["source"]
    grid = load_grid(am, kind)
    assert grid == doc["tiles"]
    assert len(grid) == 11 and all(len(row) == 11 for row in grid)
    assert {t for row in grid for t in row} == SCENE_TILES[kind]
    y, row = ROWS[kind]
    assert grid[y] == row


def test_codes_are_the_c64_files():
    assert VIGNETTE_CODES == {
        "fountain": "FNTN", "rod": "BRND", "timelord": "TIME", "shrine": "SHRN",
    }


# --- --vignettes ------------------------------------------------------------------


def test_vignettes_option_parses_with_ours_the_default():
    assert parse_args([]).vignettes is None
    assert parse_args(["--vignettes", "c64"]).vignettes == "c64"
    assert parse_args(["--vignettes", "list"]).vignettes == "list"
    assert DEFAULT_VIGNETTES == "ours"
    assert set(VIGNETTE_SETS) == {"ours", "c64"}
    assert AssetManager().vignettes == "ours"
    assert AssetManager(vignettes="C64").vignettes == "c64"
    assert AssetManager(vignettes="bogus").vignettes == "ours"


def test_vignettes_list_prints_them(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--vignettes", "list"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "Vignettes: ours [default], c64"
    assert vignettes_listing() == "ours [default], c64"


def test_unknown_vignettes_are_refused(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--vignettes", "apple"])
    assert exc.value.code == 2
    assert "Unknown vignettes: apple" in capsys.readouterr().out


# --- drawing --------------------------------------------------------------------


@pytest.mark.parametrize("tiles", ["c64", "ega"])
@pytest.mark.parametrize("kind", sorted(VIGNETTE_CODES))
def test_scene_is_the_grid_in_the_active_tile_set(pygame_setup, kind, tiles):
    am = _assets("c64", tiles)
    pic = render_vignette(am, kind)
    assert pic.get_size() == (176, 176)
    for y, row in enumerate(load_grid(am, kind)):
        for x, index in enumerate(row):
            tile = am.get_tile_surface(am.get_tile_by_index(index).name, 0)
            cell = pic.subsurface(pygame.Rect(x * 16, y * 16, 16, 16))
            assert _sha1(cell) == _sha1(tile), (kind, x, y)


def test_scene_follows_the_tile_set(pygame_setup):
    assert _sha1(render_vignette(_assets("c64", "c64"), "fountain")) != _sha1(
        render_vignette(_assets("c64", "ega"), "fountain")
    )


def _dungeon(vignettes, kind):
    p = Party(food=200, gold=100)
    p.add_member(
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100, torches=5)
    )
    scr = DungeonScreen(
        party=p, map_id=18, asset_mgr=_assets(vignettes, "c64"),
        start_x=9, start_y=1, start_z=0, start_dir=Direction.EAST,
    )
    scr.state.torchtime = 255
    scr.dungeon_map.set_tile(9, 1, 0, DUNGEON_TILES[kind])
    scr._picture = kind
    return scr


@pytest.mark.parametrize("kind", sorted(DUNGEON_TILES))
def test_dungeon_closeup_is_the_c64_scene_in_c64_mode(pygame_setup, kind):
    window = pygame.Surface(WINDOW)
    scr = _dungeon("c64", kind)
    scr.render(window)
    big = pygame.transform.scale(render_vignette(scr.asset_mgr, kind), (PANE, PANE))
    assert _sha1(window.subsurface(BELOW_STATUS)) == _sha1(big.subsurface(BELOW_STATUS))
    ours = pygame.Surface(WINDOW)
    _dungeon("ours", kind).render(ours)
    assert _sha1(ours.subsurface(BELOW_STATUS)) != _sha1(window.subsurface(BELOW_STATUS))
    # The picture goes with the event, as ours does.
    scr._picture = None
    scr.render(window)
    assert _sha1(window.subsurface(BELOW_STATUS)) != _sha1(big.subsurface(BELOW_STATUS))


def _ambrosia(vignettes):
    party = Party()
    hero = Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, strength=20)
    hero.gold = 2000
    party.add_member(hero)
    ow = OverworldScreen(
        party=party, map_id=13, asset_mgr=_assets(vignettes, "c64"), random_encounters=False
    )
    ow.party.x, ow.party.y = 4, 36  # the shrine of strength
    return ow


def _key(ow, ch):
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=ord(ch), unicode=ch))


def test_shrine_scene_covers_the_map_pane_while_a_member_is_inside(pygame_setup):
    ow = _ambrosia("c64")
    pane = pygame.Rect(0, 0, PANE, PANE)
    big = pygame.transform.scale(render_vignette(ow.asset_mgr, "shrine"), (PANE, PANE))
    window = pygame.Surface(WINDOW)
    _key(ow, "e")
    assert ow.text_log.current_prompt == shrine.PROMPT_WHO
    ow.render(window)
    assert _sha1(window.subsurface(pane)) != _sha1(big)  # not in yet
    _key(ow, "1")
    assert ow.shrine_member == 0
    ow.render(window)
    assert _sha1(window.subsurface(pane)) == _sha1(big)
    _key(ow, "0")  # THEN BE OFF!
    assert ow.shrine_member is None
    ow.render(window)
    assert _sha1(window.subsurface(pane)) != _sha1(big)


def _our_shrine(ow):
    from py_exodus.world.dungeon import DungeonCamera

    pic = DungeonCamera(asset_mgr=ow.asset_mgr).closeup_picture("shrine")
    return pygame.transform.scale(pic, (PANE, PANE))


def test_our_shrine_picture_is_drawn_at_the_close_up_size(pygame_setup):
    from py_exodus.world.dungeon import DungeonCamera

    camera = DungeonCamera(asset_mgr=_assets())
    pic = camera.closeup_picture("shrine")
    assert pic.get_size() == (DungeonCamera.SIZE, DungeonCamera.SIZE) == (176, 176)
    assert pic.get_size() == camera.closeup_picture("fountain").get_size()
    # Drawn, not the C64 grid, and not the bare backdrop.
    assert _sha1(pic) != _sha1(render_vignette(_assets("c64"), "shrine"))
    assert len({pic.get_at((x, y))[:3] for x in range(0, 176, 4) for y in range(0, 176, 4)}) > 20
    # The ankh's gold stands in the alcove.
    r, g, b, _ = pic.get_at((88, 80))
    assert r > 200 and g > 150 and b < 120


def test_our_shrine_picture_covers_the_map_pane_while_a_member_is_inside(pygame_setup):
    ow = _ambrosia("ours")
    pane = pygame.Rect(0, 0, PANE, PANE)
    ours = _our_shrine(ow)
    window = pygame.Surface(WINDOW)
    ow.render(window)
    before = _sha1(window.subsurface(pane))
    _key(ow, "e")
    assert ow.text_log.current_prompt == shrine.PROMPT_WHO
    ow.render(window)
    assert _sha1(window.subsurface(pane)) == before  # not in yet
    _key(ow, "1")
    assert ow.shrine_member == 0
    ow.render(window)
    assert _sha1(window.subsurface(pane)) == _sha1(ours)
    big = pygame.transform.scale(render_vignette(ow.asset_mgr, "shrine"), (PANE, PANE))
    assert _sha1(ours) != _sha1(big)
    _key(ow, "0")  # THEN BE OFF!
    assert ow.shrine_member is None
    ow.render(window)
    assert _sha1(window.subsurface(pane)) != _sha1(ours)

