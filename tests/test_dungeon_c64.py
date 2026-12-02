"""The C64 original's wireframe dungeon view (--dungeon c64).

py_exodus/ui/dungeon_c64.py is the c64-u3 project's port of DDRW.bin, the
1983 C64 dungeon renderer. The hashes below were taken by running the
original 6502 DDRW.bin in an emulator on this port's own dungeon maps (the
same bytes as the C64's MAPM-MAPS): the port must match them pixel for
pixel. The Stone view stays the default.
"""
import hashlib
import json
from pathlib import Path

import pygame
import pytest

from py_exodus.__main__ import main, parse_args
from py_exodus.assets import (
    DEFAULT_DUNGEON_VIEW,
    DUNGEON_VIEWS,
    AssetManager,
    dungeon_view_listing,
)
from py_exodus.constants import BASE_HEIGHT, BASE_WIDTH, SCALE, Direction, Profession, Race
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.ui.dungeon_c64 import render_classic_dungeon_surface
from py_exodus.world.dungeon import DungeonCamera, c64_level_bytes
from py_exodus.world.loader import MapLoader
from py_exodus.world.map import DungeonTile

DUNGEON_FILES = {
    "m": "m.json", "p": "p.json", "fire": "fire.json", "time": "time.json",
    "perinian": "perinian.json", "mine": "mine.json", "dardin": "dardin.json",
}

#: (dungeon, level, x, y, facing 0-3 = N/E/S/W, sha1 of the 176x176 RGB view)
#: from the original 6502 DDRW.bin. The first 40 are the c64-u3 self-test's
#: views (Dungeon of Doom, levels 1-2); the last five each have a feature
#: one step ahead: ladder up, secret door, chest, door, ladder down.
DDRW_VIEWS = [
    ('m', 0, 1, 1, 0, 'c622e62539f9716a66d09947dc903d74a85d7753'),
    ('m', 0, 1, 1, 1, 'f4529692f02c4c7d026613bc22ec4b908659625b'),
    ('m', 0, 1, 1, 2, '89490ddf7a1ce2d6f1242bcd042828842cc552c5'),
    ('m', 0, 1, 1, 3, 'e1a4e46e48615643acab3ed290150e56e7e7e406'),
    ('m', 0, 3, 1, 0, 'c1554fdec7b3b3fd40ef2424895599c36f9bdd42'),
    ('m', 0, 3, 1, 1, '4c067bf1c657415d787f83d63ed08a5e195381f2'),
    ('m', 0, 3, 1, 2, '18ffaf8394b59fc2f24ca38105a4fb18ae01553c'),
    ('m', 0, 3, 1, 3, '72d22956212c767c7d7e2e634b416d7d2f0d1ce1'),
    ('m', 0, 5, 5, 0, '5cadda3b34162fcfc18665e249346b90ffee2656'),
    ('m', 0, 5, 5, 1, 'deca0d93d49f30386f1e4ff64f27e4389c190799'),
    ('m', 0, 5, 5, 2, 'ed4941c6fbb2733699a8f1ca86cbda23741c2f89'),
    ('m', 0, 5, 5, 3, '7c36e7ea343d7345aac32285b77d2dd321280191'),
    ('m', 0, 8, 8, 0, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 0, 8, 8, 1, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 0, 8, 8, 2, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 0, 8, 8, 3, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 0, 12, 4, 0, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 0, 12, 4, 1, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 0, 12, 4, 2, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 0, 12, 4, 3, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 1, 1, 1, 0, '1ae9eebe6923954b9fe8c2a0646cb08ceb950a94'),
    ('m', 1, 1, 1, 1, 'a3b13eaa4dad1826ec2db3765fdee47307ce6a60'),
    ('m', 1, 1, 1, 2, '1ae9eebe6923954b9fe8c2a0646cb08ceb950a94'),
    ('m', 1, 1, 1, 3, 'a3b13eaa4dad1826ec2db3765fdee47307ce6a60'),
    ('m', 1, 3, 1, 0, 'ed4941c6fbb2733699a8f1ca86cbda23741c2f89'),
    ('m', 1, 3, 1, 1, '8ef4710bff21ab34d34193d873a13e803dddbf3f'),
    ('m', 1, 3, 1, 2, '5c4ac74120bd006b4fbd76d9173b01a901b3fe42'),
    ('m', 1, 3, 1, 3, 'deca0d93d49f30386f1e4ff64f27e4389c190799'),
    ('m', 1, 5, 5, 0, 'f27089df6c68c49fc1cfda83f9fc54aa744b8775'),
    ('m', 1, 5, 5, 1, '13ae3ba350e21570e7a863f22bcfa163332e5ede'),
    ('m', 1, 5, 5, 2, '7d0cafaf8f5f0f40b435925e42bce2bd75ae478c'),
    ('m', 1, 5, 5, 3, '9ce7d44eb6104625cb9cdcd196d10a5e41e7ad65'),
    ('m', 1, 8, 8, 0, '0272c1e000794a91f9228e3790814db990841c2b'),
    ('m', 1, 8, 8, 1, 'f187013c001f756bb16fa689ff3c584633b2dac9'),
    ('m', 1, 8, 8, 2, '0272c1e000794a91f9228e3790814db990841c2b'),
    ('m', 1, 8, 8, 3, 'f187013c001f756bb16fa689ff3c584633b2dac9'),
    ('m', 1, 12, 4, 0, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 1, 12, 4, 1, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 1, 12, 4, 2, 'd14b78142d20888cb058287981adea3ddffc92b6'),
    ('m', 1, 12, 4, 3, 'c0045795c8a4d361da3bcaaf9683d08e430a4de1'),
    ('m', 0, 2, 1, 3, '85a33ebef6fc00dce5651c50ff838204edb70a1d'),
    ('m', 0, 4, 1, 1, 'c28b095730b1313ba7cc9e4fc7a8cabe5ac97641'),
    ('m', 0, 7, 1, 3, '5403957e157fd0f3e2a830c127e4121519ee3e16'),
    ('m', 0, 9, 1, 1, 'ba6a709617d5f9841ab5cd2d892213770093e48f'),
    ('m', 0, 11, 12, 0, '29d9e995b92af8725ad6c8d2a22d2a80bae1afad'),
]

#: The window (960 x 720) and the view pane the Stone view fills.
WINDOW = (BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE)
PANE = 176 * SCALE
#: The pane below the "LVL: DIR:" line drawn over the top of the view.
PANE_BELOW_STATUS = pygame.Rect(0, 48, PANE, PANE - 48)

#: Spots on the Dungeon of Doom's first level with a feature one step ahead
#: in the given direction (among the last five DDRW_VIEWS).
DOOR = (9, 1, Direction.EAST)
LADDER = (2, 1, Direction.WEST)
CHEST = (7, 1, Direction.WEST)

FACING = {Direction.NORTH: 0, Direction.EAST: 1, Direction.SOUTH: 2, Direction.WEST: 3}


def _sha1(surface):
    return hashlib.sha1(pygame.image.tobytes(surface, "RGB")).hexdigest()


def _ddrw_hash(x, y, facing):
    """The 6502's view from (x, y) on the Dungeon of Doom's first level."""
    table = {(r[2], r[3], r[4]): r[5] for r in DDRW_VIEWS if r[0] == "m" and r[1] == 0}
    return table[(x, y, facing)]


@pytest.fixture(scope="module")
def maps():
    pygame.init()
    loader = MapLoader(AssetManager(assets_dir="src/main/resources/assets"))
    return {name: loader.load_dungeon_map(f) for name, f in DUNGEON_FILES.items()}


# --- the adopted renderer: pixel-identical to the 6502 ------------------------


@pytest.mark.parametrize("name,level,x,y,facing,expected", DDRW_VIEWS)
def test_view_matches_the_6502_ddrw(maps, name, level, x, y, facing, expected):
    grid = c64_level_bytes(maps[name], level)
    assert _sha1(render_classic_dungeon_surface(grid, x, y, facing, lit=True)) == expected


def test_the_views_cover_doors_ladders_and_a_chest(maps):
    seen = set()
    for name, level, x, y, facing, _ in DDRW_VIEWS:
        dx, dy = [(0, -1), (1, 0), (0, 1), (-1, 0)][facing]
        seen.add(maps[name].get_tile((x + dx) % 16, (y + dy) % 16, level))
    assert {
        DungeonTile.DOOR, DungeonTile.SECRET_DOOR, DungeonTile.CHEST,
        DungeonTile.LADDER_UP, DungeonTile.LADDER_DOWN,
    } <= seen


def test_level_bytes_are_the_originals_drawn_bits(maps):
    """The port's tiles go back to the C64 bytes the renderer reads: walls
    and doors whole, ladders and chests by their bits, the specials (the low
    nibble) as floor."""
    am = AssetManager(assets_dir="src/main/resources/assets")
    for name, fname in DUNGEON_FILES.items():
        raw = json.loads(Path(am.resolve_path("maps", fname)).read_text())["tiles"]
        for z in range(8):
            want = bytes(b & 0xF0 for row in raw[z] for b in row)
            assert c64_level_bytes(maps[name], z) == want, (name, z)


def test_unlit_is_black():
    view = render_classic_dungeon_surface(bytes(256), 5, 5, 0, lit=False)
    assert view.get_size() == (176, 176)
    assert pygame.transform.average_color(view)[:3] == (0, 0, 0)


# --- --dungeon -----------------------------------------------------------------


def test_dungeon_option_parses_like_tiles():
    assert parse_args([]).dungeon is None
    assert parse_args(["--dungeon", "c64"]).dungeon == "c64"
    assert parse_args(["--dungeon", "list"]).dungeon == "list"


def test_dungeon_list_prints_the_views(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--dungeon", "list"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "Dungeon views: stone [default], c64"
    assert dungeon_view_listing() == "stone [default], c64"
    assert set(DUNGEON_VIEWS) == {"stone", "c64"}


def test_an_unknown_dungeon_view_is_refused(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--dungeon", "wolf3d"])
    assert exc.value.code == 2
    assert "Unknown dungeon view: wolf3d" in capsys.readouterr().out


def test_stone_is_the_default():
    assert DEFAULT_DUNGEON_VIEW == "stone"
    assert AssetManager().dungeon_view == "stone"
    assert AssetManager(dungeon_view="C64").dungeon_view == "c64"
    assert AssetManager(dungeon_view="bogus").dungeon_view == "stone"
    assert DungeonCamera().view == "stone"
    assert DungeonCamera(asset_mgr=AssetManager(dungeon_view="c64")).view == "c64"


# --- the dungeon screen in c64 mode ---------------------------------------------


def _party():
    p = Party(food=200, gold=100)
    p.add_member(
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100, torches=5)
    )
    return p


def _screen(view, x, y, d, lit=True):
    """The Dungeon of Doom's first level (map 18), torch lit or not."""
    am = AssetManager(assets_dir="src/main/resources/assets", dungeon_view=view)
    am.load_tiles()
    am.load_xml_definitions()
    scr = DungeonScreen(
        party=_party(), map_id=18, asset_mgr=am,
        start_x=x, start_y=y, start_z=0, start_dir=d,
    )
    assert scr.dungeon_map.fname == "m.json"
    scr.state.torchtime = 255 if lit else 0
    assert scr.state.is_torch_on is lit
    return scr


def _window(scr):
    surface = pygame.Surface(WINDOW)
    scr.render(surface)
    return surface


@pytest.mark.parametrize("spot", [DOOR, LADDER, CHEST], ids=["door", "ladder", "chest"])
def test_screen_draws_the_wireframe_in_the_stone_pane(pygame_setup, spot):
    x, y, d = spot
    scr = _screen("c64", x, y, d)
    window = _window(scr)
    assert _sha1(scr.camera._view) == _ddrw_hash(x, y, FACING[d])
    # Enlarged 3x into the same 528 x 528 pane the Stone view fills.
    big = pygame.transform.scale(scr.camera._view, (PANE, PANE))
    assert _sha1(window.subsurface(PANE_BELOW_STATUS)) == _sha1(big.subsurface(PANE_BELOW_STATUS))
    stone = _window(_screen("stone", x, y, d))
    assert _sha1(stone.subsurface(PANE_BELOW_STATUS)) != _sha1(window.subsurface(PANE_BELOW_STATUS))


def test_facings_follow_the_c64s_north_east_south_west(pygame_setup):
    """(1, 1) on the Dungeon of Doom's first level, every way round: the
    port's directions give the 6502's facings 0-3 (north is y - 1 in both)."""
    for d, facing in FACING.items():
        scr = _screen("c64", 1, 1, d)
        _window(scr)
        assert _sha1(scr.camera._view) == _ddrw_hash(1, 1, facing), d


def test_screen_turns_in_c64_mode(pygame_setup):
    scr = _screen("c64", 3, 1, Direction.SOUTH)
    before = _sha1(_window(scr))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT))
    after = _sha1(_window(scr))
    assert scr.state.dir == Direction.EAST
    assert _sha1(scr.camera._view) == _ddrw_hash(3, 1, 1)
    assert after != before


def test_dark_and_closeups_are_unchanged_in_c64_mode(pygame_setup):
    """No light: black, as in the Stone view. A close-up (the fountain here)
    is the same picture in both."""
    dark = _window(_screen("c64", *DOOR, lit=False))
    stone_dark = _window(_screen("stone", *DOOR, lit=False))
    assert _sha1(dark.subsurface(PANE_BELOW_STATUS)) == _sha1(
        stone_dark.subsurface(PANE_BELOW_STATUS)
    )
    shots = []
    for view in ("c64", "stone"):
        scr = _screen(view, *DOOR)
        scr.dungeon_map.set_tile(9, 1, 0, DungeonTile.FOUNTAIN_HEAL)
        scr._picture = "fountain"
        shots.append(_sha1(_window(scr).subsurface(PANE_BELOW_STATUS)))
    assert shots[0] == shots[1]
