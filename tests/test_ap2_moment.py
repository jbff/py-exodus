"""Play this moment, for Autoplay 2.0 (scripts/ap2_moment.py): a batch's seed
is played to a decision point and saved there for a person to take over."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ap2_batch  # noqa: E402
import ap2_moment  # noqa: E402
import watch_ap2  # noqa: E402

from py_exodus.ap2_controller import Ap2Controller  # noqa: E402
from py_exodus.constants import Status  # noqa: E402
from py_exodus.entities.party import Party  # noqa: E402
from py_exodus.player.player import Player  # noqa: E402
from py_exodus.save_system import SaveSystem  # noqa: E402
from py_exodus.screens.start import StartScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402


@pytest.fixture(autouse=True)
def own_saves(tmp_path, monkeypatch):
    """The player's own save folder, with a save and settings in it."""
    own = tmp_path / "own"
    own.mkdir()
    (own / "party.json").write_text("the player's game")
    (own / "settings.json").write_text(json.dumps({"tiles": "c64", "look": "custom", "trace": "off"}))
    monkeypatch.setattr(ap2_moment, "OWN", own)
    return own


@pytest.fixture
def frail(monkeypatch):
    """The first member drops dead at turn 30."""
    step = Player.step

    def stepped(self, sm):
        party = getattr(sm.current_screen, "party", None)
        if party and party.moves >= 30:
            party.members[0].hp, party.members[0].status = 0, Status.DEAD
        return step(self, sm)

    monkeypatch.setattr(Player, "step", stepped)


@pytest.mark.parametrize("discovery", [False, True])
def test_the_game_is_the_batchs_key_for_key(tmp_path, monkeypatch, discovery):
    ap2_batch.play(3, tmp_path, discovery, 300)  # the batch's own game, to turn 300
    marks = [x for x in ap2_batch.lines(tmp_path / "seed003.jsonl") if x["kind"] == "mark"]
    record = ap2_batch.Record(3, tmp_path / "moment.jsonl")
    opening = watch_ap2.opening
    monkeypatch.setattr(watch_ap2, "opening", lambda s, a, am, shown, **kw: opening(s, a, am, record.look, **kw))
    ap2_moment.make_moment(3, tmp_path / "m", discovery=discovery, turn=10_000, most=300)
    record.mark()
    record.file.close()
    mine = [x for x in ap2_batch.lines(tmp_path / "moment.jsonl") if x["kind"] == "mark"]
    assert mine and mine == marks


def test_a_discovery_moment_is_a_game_to_resume_with_what_it_has_found_out(tmp_path, monkeypatch):
    got = ap2_moment.make_moment(3, tmp_path / "m", discovery=True, turn=150)
    assert got.game.turns >= 150 and got.folder.name == f"3-discovery-{got.game.turns}"
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(got.folder))
    party, world, unreadable = StartScreen.saved_journey()
    assert party.moves == got.game.turns and "monsters" in world and not unreadable
    assert party.discovery is not None  # the notebook, for the mini map
    # F9 there: Autoplay 2.0 goes on from what the party knew.
    saved = json.loads((got.folder / "party.json").read_text())["payload"]["autoplay2"]
    assets = watch_ap2.load_assets()
    controller = Ap2Controller(enabled=True)
    controller.discovery = True
    controller._new_player(StateMachine(asset_mgr=assets, audio=None), party)
    knows = json.loads(json.dumps(controller._player.known()))
    assert knows == saved
    assert knows["chart"] != json.loads(json.dumps(Player.new(assets, discovery=True).known()))["chart"]


def test_a_walkthrough_moment_and_the_players_own_files(tmp_path, own_saves):
    before = {p.name: p.read_bytes() for p in own_saves.iterdir()}
    got = ap2_moment.make_moment(3, tmp_path / "m", turn=50)
    assert {p.name: p.read_bytes() for p in own_saves.iterdir()} == before
    settings = json.loads((got.folder / "settings.json").read_text())
    assert settings["tiles"] == "c64"  # the player's look
    assert settings["autoplay_mode"] == "walkthrough"
    assert "autoplay2" not in json.loads((got.folder / "party.json").read_text())["payload"]


def test_the_players_save_folder_is_refused(own_saves):
    with pytest.raises(ValueError):
        ap2_moment.make_moment(3, own_saves, turn=10)


def test_without_a_turn_it_is_the_first_death(tmp_path, frail):
    got = ap2_moment.make_moment(1, tmp_path / "m", most=2_000)
    party = SaveSystem.load_game(got.folder / "party.json")
    assert isinstance(party, Party) and party.members[0].is_disabled() and not party.is_party_dead()
    assert "dead: the level 1 thief" in ap2_moment.death_line(got.dead[0])


def test_a_party_that_dies_out_below_or_in_a_town_is_saved_before_it_went_in(tmp_path, frail, monkeypatch):
    on_the_surface = ap2_moment._on_the_surface

    def never_after_a_death(sm):
        return on_the_surface(sm) and not any(m.is_disabled() for m in sm.current_screen.party.members)

    monkeypatch.setattr(ap2_moment, "_on_the_surface", never_after_a_death)
    got = ap2_moment.make_moment(1, tmp_path / "m", most=60)
    assert got.before and got.dead and got.game.turns < got.dead[0]["turn"]
    party = SaveSystem.load_game(got.folder / "party.json")
    assert party.moves == got.game.turns and not any(m.is_disabled() for m in party.members)


def test_a_game_that_ends_first_gives_no_moment(tmp_path, capsys):
    out = tmp_path / "m"
    assert ap2_moment.main(["--seed", "3", "--turn", "500", "--max-turns", "50", "--out-dir", str(out)]) == 1
    assert "before the moment came" in capsys.readouterr().out
    assert not list(out.glob("*/party.json"))


def test_the_game_opens_with_autoplay_2_and_a_window(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(ap2_moment.subprocess, "run", lambda *a, **k: opened.append((a, k)) or SimpleNamespace(returncode=0))
    assert ap2_moment.open_game(tmp_path) == 0
    (command,), how = opened[0]
    assert command[1:] == ["-m", "py_exodus", "--autoplay-version", "2.0", *ap2_moment.trace_flags(tmp_path)] and how["env"]["PY_EXODUS_SAVE_DIR"] == str(tmp_path)
    monkeypatch.undo()
    # The batch's dummy drivers are not the game's; in a process of its own, as this one has them set.
    env = {k: v for k, v in os.environ.items() if not k.startswith("SDL_")} | {"PY_EXODUS_SAVE_DIR": "mine"}
    said = subprocess.run(
        [sys.executable, "-c", ("import sys; sys.path.insert(0, 'scripts'); import ap2_moment as m;"
         "e = m.game_env('here'); print([k for k in ('SDL_VIDEODRIVER', 'SDL_AUDIODRIVER') if k in e], m.OWN)")],
        env=env, cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    assert said.splitlines()[-1] == "[] mine"


def test_resume_opens_the_last_moment_as_it_was_left(tmp_path, monkeypatch):
    opened, out = [], tmp_path / "moments"
    monkeypatch.setattr(ap2_moment, "open_game", lambda folder: opened.append(folder.name) or 0)
    assert ap2_moment.main(["--resume", "--out-dir", str(out)]) == 1  # none yet
    for i, name in enumerate(("1-walkthrough-100", "2-discovery-200")):
        (out / name).mkdir(parents=True)
        (out / name / "party.json").write_text("{}")
        os.utime(out / name / "party.json", (1000 + i, 1000 + i))
    assert ap2_moment.main(["--resume", "--out-dir", str(out)]) == 0
    assert opened == ["2-discovery-200"]
