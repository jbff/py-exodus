"""Solid or overlay sprites, per tile set (user 2026-12-02: follow the set).

The C64 and Apple II originals draw a sprite in place of the tile under it,
black background and all (LairWare too, in play: CopyBits srcCopy). The
other sets keep the overlay: black is see-through.
"""
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.assets import (
    DEFAULT_TILESET,
    LAIRWARE_TILESETS,
    SOLID_SPRITES,
    AssetManager,
    sprites_solid,
)
from py_exodus.constants import TILE_SIZE, Profession, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.ui.renderer import WorldRenderer
from py_exodus.world.loader import MapLoader

EXPECTED = {
    "ega": False,
    "lairware": False,
    "apple2": True,
    "c64": True,
    "mcga": False,
    "ultima5": False,
}
SPRITES = ("ranger", "fighter", "orc", "frigate", "horse", "chest", "whirlpool",
           "moongate", "magic", "fire", "brigand")
GRASS_SPOT = (42, 20)  # Sosaria: grass all round


@pytest.fixture(scope="module")
def managers() -> dict[str, AssetManager]:
    pygame.init()
    out = {}
    for name in LAIRWARE_TILESETS:
        am = AssetManager(tileset=name)
        am.load_tiles()
        am.load_xml_definitions()
        out[name] = am
    return out


def test_every_set_has_a_rule() -> None:
    assert set(SOLID_SPRITES) == set(LAIRWARE_TILESETS)
    assert SOLID_SPRITES == EXPECTED
    assert sprites_solid(None) is SOLID_SPRITES[DEFAULT_TILESET] is False
    assert sprites_solid("C64") is True


@pytest.mark.parametrize("name", list(LAIRWARE_TILESETS))
def test_sprites_keyed_only_in_overlay_sets(managers, name) -> None:
    am = managers[name]
    assert am.solid_sprites is EXPECTED[name]
    for sprite in SPRITES:
        for frame in am.tiles[sprite]:
            keyed = frame.get_colorkey() is not None
            assert keyed is not EXPECTED[name], (name, sprite)
    # Terrain is never keyed.
    assert am.get_tile_surface("grass").get_colorkey() is None


@pytest.mark.parametrize("name", list(LAIRWARE_TILESETS))
def test_overlay_sprite_is_always_keyed(managers, name) -> None:
    """Portraits and the dungeon's 3D view keep the see-through figure."""
    am = managers[name]
    assert am.overlay_sprite("fighter").get_colorkey() is not None
    assert am.overlay_sprite("orc", 1).get_colorkey() is not None
    assert am.overlay_sprite("grass").get_colorkey() is None


def _cell(surf: pygame.Surface, col: int, row: int) -> list[tuple[int, int, int]]:
    return [tuple(surf.get_at((col * TILE_SIZE + x, row * TILE_SIZE + y)))[:3]
            for y in range(TILE_SIZE) for x in range(TILE_SIZE)]


def _pixels(tile: pygame.Surface) -> list[tuple[int, int, int]]:
    flat = pygame.Surface((TILE_SIZE, TILE_SIZE))
    flat.blit(tile, (0, 0))
    return _cell(flat, 0, 0)


def _party_on_grass(am: AssetManager) -> pygame.Surface:
    m = MapLoader(am).load_map(0)
    x, y = GRASS_SPOT
    assert m.get_tile(x, y).name == "grass"
    party = Party(members=[Character(name="A", profession=Profession.FIGHTER)],
                  x=x, y=y, transport=Transport.FOOT)
    surf = pygame.Surface((176, 176))
    WorldRenderer(am).render_viewport(surf, m, x, y, anim_frame=0, party=party)
    return surf


def test_c64_party_on_grass_shows_its_black(managers) -> None:
    am = managers["c64"]
    got = _cell(_party_on_grass(am), 5, 5)
    ranger = _pixels(am.get_tile_surface("ranger", 0))
    assert got == ranger
    assert (0, 0, 0) in got
    grass_only = set(_pixels(am.get_tile_surface("grass"))) - set(ranger)
    assert grass_only and not grass_only & set(got)


def test_ega_party_on_grass_shows_grass_through(managers) -> None:
    am = managers["ega"]
    got = _cell(_party_on_grass(am), 5, 5)
    ranger = _pixels(am.get_tile_surface("ranger", 0))
    grass = _pixels(am.get_tile_surface("grass"))
    holes = [i for i, px in enumerate(ranger) if px == (0, 0, 0)]
    assert holes
    assert all(got[i] == grass[i] for i in holes)
    assert any(grass[i] != (0, 0, 0) for i in holes)


def _burst_on_orc(am: AssetManager, tile: str) -> list[tuple[int, int, int]]:
    """Combat's own burst draw (_blit_ball) over an orc on grass."""
    surf = pygame.Surface((TILE_SIZE * 2, TILE_SIZE * 2))
    surf.blit(am.get_tile_surface("grass"), (TILE_SIZE, TILE_SIZE))
    surf.blit(am.get_tile_surface("orc"), (TILE_SIZE, TILE_SIZE))
    CombatScreen._blit_ball(SimpleNamespace(asset_mgr=am), surf, (1, 1), tile)
    return _cell(surf, 1, 1)


@pytest.mark.parametrize("tile", ["fire", "magic"])
def test_c64_burst_replaces_the_monster(managers, tile) -> None:
    am = managers["c64"]
    got = _burst_on_orc(am, tile)
    assert got == _pixels(am.get_tile_surface(tile))
    assert (0, 0, 0) in got


@pytest.mark.parametrize("tile", ["fire", "magic"])
def test_ega_burst_shows_the_monster_through(managers, tile) -> None:
    am = managers["ega"]
    got = _burst_on_orc(am, tile)
    burst = _pixels(am.get_tile_surface(tile))
    under = pygame.Surface((TILE_SIZE, TILE_SIZE))
    under.blit(am.get_tile_surface("grass"), (0, 0))
    under.blit(am.get_tile_surface("orc"), (0, 0))
    under_px = _cell(under, 0, 0)
    holes = [i for i, px in enumerate(burst) if px == (0, 0, 0)]
    assert holes
    assert all(got[i] == under_px[i] for i in holes)
    assert any(under_px[i] != (0, 0, 0) for i in holes)
