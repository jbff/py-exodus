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


def test_the_players_save_folder_is_refused(own_saves):
    with pytest.raises(ValueError):
        moment.make_moment(3, own_saves, step=100)


def test_without_a_step_it_is_the_first_death(tmp_path, own_saves, monkeypatch):
    from py_exodus.autoplay import batch

    deal = batch.build_party

    def frail(**kw):  # one member a few poisoned steps from the end
        party = deal(**kw)
        party.members[0].hp = party.members[0].max_hp = 1
        party.members[0].status = type(party.members[0].status).POISONED
        return party

    monkeypatch.setattr(batch, "build_party", frail)
    got = moment.make_moment(1, tmp_path / "m", max_steps=20_000)
    party = SaveSystem.load_game(got["folder"] / "party.json")
    assert sum(m.is_disabled() for m in party.members) >= 1
    assert not party.is_party_dead()


def test_a_game_that_ends_first_gives_no_moment(tmp_path, own_saves):
    assert moment.make_moment(3, tmp_path / "m", step=500, max_steps=200) is None
    assert not list((tmp_path / "m").glob("*/party.json"))


def test_the_game_opened_has_a_window(tmp_path):
    """The batch plays with SDL's dummy drivers, and --play's game inherited
    them: it ran with no window (user 2026-12-15)."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if not k.startswith("SDL_")}
    out = subprocess.run(
        [sys.executable, "-c",
         "from py_exodus.autoplay.moment import game_env; e = game_env('here');"
         "print([k for k in e if k in ('SDL_VIDEODRIVER', 'SDL_AUDIODRIVER')], e['PY_EXODUS_SAVE_DIR'])"],
        env=env, capture_output=True, text=True, check=True,
    ).stdout
    assert out.splitlines()[-1] == "[] here"


def test_the_game_opened_is_autoplay_1s(tmp_path, monkeypatch):
    from types import SimpleNamespace

    ran = []
    monkeypatch.setattr(moment.subprocess, "run", lambda c, **k: ran.append(c) or SimpleNamespace(returncode=0))
    assert moment._open_game(tmp_path) == 0
    assert ran[0][1:] == ["-m", "py_exodus", "--autoplay-version", "1.0", *moment.trace_flags(tmp_path)]


def test_the_game_opened_is_recorded_beside_the_moment(tmp_path):
    from py_exodus.__main__ import parse_args
    from py_exodus.settings import resolve_args

    args = parse_args(moment.trace_flags(tmp_path))
    resolve_args(args, saved={})
    assert args.trace == "on" and args.trace_dir == str(tmp_path / "traces")


def test_resume_opens_the_last_moment_as_it_was_left(tmp_path, own_saves, monkeypatch, capsys):
    import os

    opened = []
    out = tmp_path / "moments"
    monkeypatch.setattr(moment, "_open_game", lambda folder: opened.append(folder) or 0)
    assert moment.main(["--resume", "--out-dir", str(out)]) == 1  # none yet
    for i, name in enumerate(("1-100", "2-200")):
        (out / name).mkdir(parents=True)
        (out / name / "party.json").write_text("{}")
        os.utime(out / name / "party.json", (1000 + i, 1000 + i))
    assert moment.main(["--resume", "--out-dir", str(out)]) == 0
    assert [f.name for f in opened] == ["2-200"]
    assert "PY_EXODUS_SAVE_DIR" not in capsys.readouterr().out
