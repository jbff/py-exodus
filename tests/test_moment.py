"""Play this moment (autoplay/moment.py): a seed is played to a decision
point and saved there, in a folder of its own, for a person to take over."""
from __future__ import annotations

import json

import pytest

from py_exodus.autoplay import moment
from py_exodus.save_system import SaveSystem


@pytest.fixture
def own_saves(tmp_path, monkeypatch):
    """The player's own save folder, with a save and settings in it."""
    own = tmp_path / "own"
    own.mkdir()
    (own / "party.json").write_text("the player's game")
    (own / "settings.json").write_text(json.dumps({"tiles": "c64", "look": "custom", "trace": "off"}))
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(own))
    return own


def test_a_step_is_saved_as_a_game_to_resume(tmp_path, own_saves, monkeypatch):
    got = moment.make_moment(3, tmp_path / "m", step=300, discovery=True)
    assert got["step"] >= 300
    folder = got["folder"]
    party = SaveSystem.load_game(folder / "party.json")
    assert party.map_id == 0 and not party.is_party_dead()
    assert party.moves == got["moves"]
    assert party.discovery is not None  # the notebook goes with it
    from py_exodus.screens.start import StartScreen

    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(folder))
    resumed, world, unreadable = StartScreen.saved_journey()
    assert resumed is not None and not unreadable
    assert "monsters" in world


def test_the_players_own_files_are_left_alone(tmp_path, own_saves):
    before = {p.name: p.read_bytes() for p in own_saves.iterdir()}
    got = moment.make_moment(3, tmp_path / "m", step=100)
    assert {p.name: p.read_bytes() for p in own_saves.iterdir()} == before
    settings = json.loads((got["folder"] / "settings.json").read_text())
    assert settings["tiles"] == "c64"  # the player's look
    assert settings["trace"] == "on"  # and the moment is recorded


def test_the_players_save_folder_is_refused(own_saves):
    with pytest.raises(ValueError):
        moment.make_moment(3, own_saves, step=100)


def test_without_a_step_it_is_the_first_death(tmp_path, own_saves):
    got = moment.make_moment(89587, tmp_path / "m", truly_random_party=True, discovery=True)
    party = SaveSystem.load_game(got["folder"] / "party.json")
    assert sum(m.is_disabled() for m in party.members) >= 1
    assert not party.is_party_dead()


def test_a_game_that_ends_first_gives_no_moment(tmp_path, own_saves):
    assert moment.make_moment(3, tmp_path / "m", step=500, max_steps=200) is None
    assert not list((tmp_path / "m").glob("*/party.json"))
