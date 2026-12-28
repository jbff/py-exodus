"""1.0.1: saves the game cannot play are refused, not crashed on."""
import pytest
def _journey(tmp_path, monkeypatch, party_edit=None, world=None):
    from py_exodus.assets import AssetManager
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party
    from py_exodus.save_system import SaveSystem
    from py_exodus.screens.start import StartScreen

    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    party = Party(members=[Character(name="HERO")])
    data = party.to_dict()
    if party_edit:
        party_edit(data)
    from py_exodus.save_system import _wrap_save, _write_json

    if world is not None:
        data["overworld"] = world
    _write_json(tmp_path / "party.json", _wrap_save(data))
    am = AssetManager(assets_dir="assets")
    am.load_definitions()
    return StartScreen.saved_journey(am)


def test_a_sound_save_is_started(tmp_path, monkeypatch):
    world = {"whirlpool": {"x": 47, "y": 17, "dx": 1, "dy": 0},
             "monsters": [{"tile_name": "orc", "x": 3, "y": 4, "hp": 9}, {"tile_name": ""}]}
    party, got, unreadable = _journey(tmp_path, monkeypatch, world=world)
    assert party is not None and got == world and not unreadable


@pytest.mark.parametrize("world", [
    {"whirlpool": {"x": 47, "y": 17, "dy": 0}},                      # no dx
    {"whirlpool": [47, 17, 1, 0]},
    {"monsters": [{"tile_name": "orc", "x": "three", "y": 4}]},
    {"monsters": ["orc"]},
])
def test_a_sosaria_block_the_surface_cannot_rebuild_is_unreadable(tmp_path, monkeypatch, world):
    party, _world, unreadable = _journey(tmp_path, monkeypatch, world=world)
    assert party is None and unreadable


def test_a_monster_of_a_kind_the_game_no_longer_has_is_left_out(tmp_path, monkeypatch, pygame_setup):
    """A save from before 1.0 starts; it used to strand the party at the
    roster ("A party is in use" and "could not be read" at once)."""
    from py_exodus.assets import AssetManager
    from py_exodus.screens.overworld import OverworldScreen

    world = {"monsters": [{"tile_name": "whirlpool", "x": 3, "y": 4},
                          {"tile_name": "orc", "x": 5, "y": 6, "hp": 9}]}
    party, got, unreadable = _journey(tmp_path, monkeypatch, world=world)
    assert party is not None and not unreadable
    am = AssetManager(assets_dir="assets")
    am.load_tiles()
    am.load_definitions()
    scr = OverworldScreen(party=party, asset_mgr=am, world_state=got)
    assert [c["tile_name"] for c in scr.creatures] == ["orc"]


def test_a_member_number_that_is_no_number_is_unreadable(tmp_path, monkeypatch):
    def edit(data):
        data["members"][0]["food_tenths"] = "many"

    party, _world, unreadable = _journey(tmp_path, monkeypatch, party_edit=edit)
    assert party is None and unreadable
