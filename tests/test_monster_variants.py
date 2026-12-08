"""Monster variants: Brigand, Goblin, Devil... (user request 2026-11-22:
the original's three names per monster type), named the C64's way (user
ruling 2026-12-04): chosen when printed, from the party's position."""
from py_exodus.world.monster_variants import (
    variant_at,
    variant_name,
)


def test_each_named_type_has_lairwares_two_variant_names():
    assert variant_name("thief", 1) == "Brigand"
    assert variant_name("thief", 2) == "Cutpurse"
    assert variant_name("orc", 1) == "Goblin"
    assert variant_name("orc", 2) == "Troll"
    assert variant_name("balron", 1) == "Orcus"
    assert variant_name("balron", 2) == "Devil"
    assert variant_name("pincher", 2, plural=True) == "Bradles"
    assert variant_name("thief", 0) is None  # plain: base name
    assert variant_name("fighter", 1) is None  # LW names Thief..Balron only


def test_variant_comes_from_the_party_position():
    """C64: even Y plain; odd Y: even X variant 1, odd X variant 2."""
    assert variant_at(10, 20) == 0 and variant_at(11, 20) == 0
    assert variant_at(10, 21) == 1
    assert variant_at(11, 21) == 2
    assert variant_at(0, 63) == 1 and variant_at(63, 63) == 2


def _arena(asset_mgr, tile, x, y, count=2, **kw):
    from py_exodus.combat.arena import CombatArena
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party
    from tests.test_combat_parity import load_combat_map

    party = Party()
    party.add_member(Character("Hero", "M", hp=200, max_hp=200))
    party.x, party.y = x, y
    return CombatArena(party, load_combat_map(asset_mgr), creature_tile=tile,
                       asset_mgr=asset_mgr, monster_count=count, **kw)


def test_the_fight_names_its_monsters_from_the_party_position(asset_mgr):
    assert {m.name for m in _arena(asset_mgr, "thief", 11, 21).monsters} == {"Cutpurse"}
    assert {m.name for m in _arena(asset_mgr, "orc", 10, 21).monsters} == {"Goblin"}
    assert {m.name for m in _arena(asset_mgr, "thief", 11, 20, 1).monsters} == {"Thief"}
    # Types outside Thief..Balron are always plain.
    assert {m.name for m in _arena(asset_mgr, "fighter", 11, 21, 1).monsters} == {"Fighter"}
    # A caller's variant (the dungeon's x, y) wins over the party's x, y.
    named = _arena(asset_mgr, "balron", 10, 20, 1, creature_variant=2).monsters
    assert named[0].name == "Devil"


def test_every_fight_opens_with_the_c64_conflict_lines(asset_mgr):
    """C64 $7DFA-$7E1B: ---CONFLICT!!---, then -> and the name ($8270, by
    the party's position) with a bare S."""
    assert _arena(asset_mgr, "orc", 10, 20).log_messages[:2] == ["---CONFLICT!!---", "->ORCS"]
    assert _arena(asset_mgr, "orc", 11, 21).log_messages[:2] == ["---CONFLICT!!---", "->TROLLS"]
    assert _arena(asset_mgr, "thief", 10, 20).log_messages[1] == "->THIEFS"


def test_a_pirate_fight_opens_with_pirates_and_its_crew_are_thieves(asset_mgr):
    arena = _arena(asset_mgr, "pirate", 10, 21)
    assert arena.log_messages[:2] == ["---CONFLICT!!---", "->PIRATES"]
    assert {m.name for m in arena.monsters} == {"Brigand"}
    plain = _arena(asset_mgr, "pirate", 10, 20)
    assert {m.name for m in plain.monsters} == {"Thief"}


def test_overworld_spawn_carries_no_variant(asset_mgr, monkeypatch):
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party
    from py_exodus.screens import overworld as ow_mod
    from py_exodus.screens.overworld import OverworldScreen

    party = Party()
    party.add_member(Character("Hero", "M", hp=200, max_hp=200))
    ow = OverworldScreen(party=party, asset_mgr=asset_mgr, random_encounters=False)
    ow.creatures = []
    monkeypatch.setattr(ow, "_pick_creature_for_tile", lambda tile: "orc")
    monkeypatch.setattr(OverworldScreen, "_wanderer_due", staticmethod(lambda: True))
    monkeypatch.setattr(ow_mod.random, "randint", lambda a, b: (a + b) // 2)
    for _ in range(50):
        ow._spawn_wandering_creature()
        if ow.creatures:
            break
    orc = ow.creatures[0]
    assert "variant" not in orc and orc["name"] == "Orc"


def test_an_old_save_variant_is_ignored(asset_mgr):
    """Old saves carry a spawn variant and its name; both are dropped."""
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party
    from py_exodus.screens.overworld import OverworldScreen

    party = Party()
    party.add_member(Character("Hero", "M", hp=200, max_hp=200))
    ow = OverworldScreen(party=party, asset_mgr=asset_mgr, random_encounters=False)
    ow._restore_world_state({"monsters": [
        {"name": "Goblin", "tile_name": "orc", "tile": "orc", "x": 5, "y": 6, "variant": 1},
    ]})
    orc = next(c for c in ow.creatures if c["tile_name"] == "orc")
    assert orc["name"] == "Orc" and "variant" not in orc
    assert all("variant" not in e for e in ow._monster_block(ow.creatures))


def test_tiles_flag_loads_a_lairware_sheet_without_variant_art():
    """--tiles c64: every tile 0-63 comes from the C64 sheet, at our tile
    size; no variant art in any set (user 2026-12-04: a monster draws its
    base tile); the default is LairWare Standard."""
    from pathlib import Path

    from py_exodus.assets import LAIRWARE_TILESETS, AssetManager

    plain = AssetManager(assets_dir=Path("assets"))
    plain.load_tiles()
    for name in LAIRWARE_TILESETS:
        am = AssetManager(assets_dir=Path("assets"), tileset=name)
        am.load_tiles()
        assert am.tiles["grass"][0].get_size() == plain.tiles["grass"][0].get_size()
        assert len(am.tiles["orc"]) == 2
        assert "goblin" not in am.tiles and "devil" not in am.tiles
    c64 = AssetManager(assets_dir=Path("assets"), tileset="c64")
    c64.load_tiles()
    assert c64.tiles["orc"][0].get_at((8, 8)) != plain.tiles["orc"][0].get_at((8, 8)) or \
        c64.tiles["water"][0].get_at((3, 3)) != plain.tiles["water"][0].get_at((3, 3))
    assert "goblin" not in plain.tiles and plain.tileset is None


def test_unknown_tile_set_is_refused():
    import pytest

    from pathlib import Path

    from py_exodus.assets import AssetManager

    am = AssetManager(assets_dir=Path("assets"), tileset="atari")
    with pytest.raises(ValueError):
        am.load_tiles()


def test_lairware_sheet_does_not_animate_still_tiles():
    """User 2026-11-22: C64 town walls blinked with Exodus castle art. The
    cell beside a still tile is other art, not a second frame."""
    from pathlib import Path

    from py_exodus.assets import LAIRWARE_TILESETS, AssetManager

    plain = AssetManager(assets_dir=Path("assets"))
    plain.load_tiles()
    for sheet in LAIRWARE_TILESETS:  # c64 and ultima5 were both reported
        am = AssetManager(assets_dir=Path("assets"), tileset=sheet)
        am.load_tiles()
        for name, frames in plain.tiles.items():
            if name in am.tiles and len(frames) == 1:
                assert len(am.tiles[name]) == 1, (sheet, name)
        assert len(am.tiles["wall"]) == 1


def test_a_dungeon_fight_names_from_the_dungeon_position(asset_mgr, monkeypatch):
    """Below ground the party's position is the dungeon's x, y (the
    overworld x, y it entered from is not used)."""
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party
    from py_exodus.screens import combat_screen
    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.loader import MapLoader

    party = Party()
    party.add_member(Character("Hero", "M", hp=200, max_hp=200))
    party.x, party.y = 10, 10  # overworld: plain
    dmap = MapLoader(asset_mgr).load_map(15)
    ds = DungeonScreen(party=party, dungeon_map=dmap, asset_mgr=asset_mgr, map_id=15)
    ds.state.x, ds.state.y = 3, 5  # odd X, odd Y: variant 2
    seen = {}
    monkeypatch.setattr(combat_screen, "CombatScreen",
                        lambda **kw: seen.update(kw) or object())
    ds._trigger_combat("orc")
    assert seen["creature_variant"] == 2
