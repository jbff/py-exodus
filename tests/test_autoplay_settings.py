"""The autoplay mode in Settings, the flags with no place in the menus, game
traces, and what a new party does to the roster."""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import GameApp, parse_args
from py_exodus.paths import party_save_path, roster_save_path
from py_exodus.save_system import SaveSystem
from py_exodus.screens.start import StartScreen


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _key(screen, key):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_no_raid_mode_setting(pygame_setup):
    """User 2026-12-09: autoplay raids the dungeons only; the Raid mode row
    and --raid-strategy are gone."""
    app = GameApp(headless=True, sound_enabled=False)
    assert not hasattr(app.autoplay, "raid_strategy")
    assert "raid_strategy" not in cfg.OPTION_BY_KEY
    with pytest.raises(SystemExit):
        parse_args(["--raid-strategy", "death-gulch"])


def test_autoplay_mode_row_switches_to_discovery(pygame_setup):
    """Two autoplay modes: walkthrough (the default) and discovery."""
    app = GameApp(headless=True, sound_enabled=False)
    screen = _settings_screen(app)
    assert screen.values["autoplay_mode"] == "walkthrough" and not app.autoplay.discovery
    screen.selected_idx = screen.rows.index("autoplay_mode")
    _key(screen, pygame.K_RETURN)
    assert screen.values["autoplay_mode"] == "discovery" and app.autoplay.discovery
    assert cfg.load_settings()["autoplay_mode"] == "discovery"
    args = parse_args(["--autoplay-mode", "walkthrough"])
    assert args.autoplay_mode == "walkthrough"


def test_the_mode_is_greyed_over_a_game_and_shows_what_is_on(pygame_setup):
    """User 2026-12-29."""
    app = GameApp(headless=True, sound_enabled=False, discovery=True)
    _overworld_game(app)
    _key(app.state_machine, pygame.K_F10)
    screen = app.state_machine.current_screen
    row = screen.rows.index("autoplay_mode")
    assert screen.locked("autoplay_mode") and screen._row_words(row) == ("Autoplay", "Discovery", True)
    screen.selected_idx = row
    _key(screen, pygame.K_RIGHT)
    assert app.autoplay.discovery and "autoplay_mode" not in cfg.load_saved()


def test_three_flags_have_no_place_in_the_menus(pygame_setup):
    """User 2026-12-29: Autoplay 1.0, the stop at the castle and the trace
    are flags only. An older settings file's values for them do nothing,
    and go at the next change."""
    cfg.settings_path().parent.mkdir(parents=True, exist_ok=True)
    cfg.settings_path().write_text(
        '{"autoplay_version": "1.0", "stop_before_exodus": "on", "trace": "on", "music_on": "off"}')
    args = parse_args([])
    assert cfg.resolve_args(args) == set()
    assert (args.autoplay_version, args.stop_before_exodus, args.trace, args.music_on) == ("2.0", "off", "off", "off")
    app = GameApp(headless=True, sound_enabled=False)
    screen = _settings_screen(app)
    assert not {"autoplay_version", "stop_before_exodus", "trace"} & set(screen.rows)
    screen.set_value("music_on", "on")
    assert "1.0" not in cfg.settings_path().read_text()
    args = parse_args(["--autoplay-version", "1.0", "--stop-before-exodus", "--trace"])
    assert cfg.resolve_args(args) == {"autoplay_version", "stop_before_exodus", "trace"}
    assert (args.autoplay_version, args.stop_before_exodus, args.trace) == ("1.0", "on", "on")


def _settings_screen(app):
    from py_exodus.screens.settings_screen import SettingsScreen

    sm = app.state_machine
    sm.set_screen(StartScreen(asset_mgr=app.asset_mgr))
    return SettingsScreen(asset_mgr=app.asset_mgr, audio=None, return_screen=sm.current_screen, manager=sm)


def _overworld_game(app, moves=0):
    from py_exodus.autoplay import batch
    from py_exodus.screens.overworld import OverworldScreen

    party = batch.build_party()
    party.moves = moves
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=app.asset_mgr, start_x=party.x,
                         start_y=party.y, random_encounters=False)
    app.state_machine.set_screen(ow)
    return party


def _rows(path):
    import gzip
    import json

    return [json.loads(line) for line in gzip.open(path, "rt")]


def test_a_trace_opens_at_the_first_action_and_stops(pygame_setup):
    """The trace opens at the game's first action, not at the menu."""
    from py_exodus.paths import save_dir

    app = GameApp(headless=True, sound_enabled=False)
    app.set_trace(True)
    assert app.autoplay.tracer is app.tracer and app.tracer.path is None
    _overworld_game(app)
    app._trace_manual_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    path = app.tracer.path
    assert path is not None and path.parent == save_dir() / "traces" and path.exists()
    app.set_trace(False)
    assert app.tracer is None and app.autoplay.tracer is None
    rows = _rows(path)
    assert rows[-1]["t"] == "end" and rows[-1]["outcome"].startswith("STOPPED")


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_the_trace_marks_each_key_manual_or_autoplay(pygame_setup, version):
    """Every key the player presses is its own row (src M), the same spot
    or not; autoplay's rows are src A."""
    app = GameApp(headless=True, sound_enabled=False, autoplay_version=version)
    app.set_trace(True)
    _overworld_game(app)
    for k, ch in ((pygame.K_z, "z"), (pygame.K_ESCAPE, ""), (pygame.K_LSHIFT, "")):
        app._trace_manual_key(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=ch))
    for _ in range(3):
        app.autoplay.enabled = True
        app.autoplay.step(app.state_machine)
    path = app.tracer.path
    app.set_trace(False)
    steps = [r for r in _rows(path) if r["t"] in ("s", "r")]
    manual = [r for r in steps if r.get("src") == "M"]
    assert [r["key"] for r in manual] == [pygame.K_z, pygame.K_ESCAPE]  # no shift row
    assert manual[0]["ch"] == "z" and "hp" in manual[0]
    assert any(r.get("src") == "A" for r in steps)
    assert all(r.get("src") in ("A", "M") for r in steps)


def test_a_trace_picked_up_mid_game_opens_with_the_game_as_it_stood(pygame_setup):
    """Journey Onward, or tracing turned on during play: a "resumed" row
    holds the party record and what moves about the map, the whirlpool first."""
    app = GameApp(headless=True, sound_enabled=False)
    app.set_trace(True)
    party = _overworld_game(app, moves=1234)
    app.state_machine.current_screen.creatures = [{"name": "pirate", "tile_name": "frigate", "x": 50, "y": 20}]
    app._trace_manual_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    path = app.tracer.path
    app.set_trace(False)
    rows = _rows(path)
    res = next(r for r in rows if r["t"] == "resumed")
    assert res["moves"] == 1234 and (res["x"], res["y"]) == (party.x, party.y)
    assert res["party"]["moves"] == 1234
    assert res["monsters"] == [
        {"name": "Whirlpool", "tile_name": "whirlpool", "x": 47, "y": 17, "dir": [1, 1]},
        {"name": "pirate", "tile_name": "frigate", "x": 50, "y": 20},
    ]


def test_a_settings_file_naming_the_raid_mode_still_loads():
    # A settings file from when there were two engines, and two raid modes.
    cfg.settings_path().parent.mkdir(parents=True, exist_ok=True)
    cfg.settings_path().write_text(
        '{"autoplay_policy": "general", "raid_strategy": "death-gulch", "tiles": "ega"}'
    )
    args = parse_args([])
    cli = cfg.resolve_args(args)
    assert not hasattr(args, "raid_strategy") and "raid_strategy" not in cli
    assert cfg.load_settings()["tiles"] == "ega"
    assert "raid_strategy" not in cfg.load_settings()


def test_new_party_keeps_what_the_dispersed_party_gained(pygame_setup, asset_mgr):
    """The party in use goes back to its roster records as it stands."""
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party

    install_new_party(generate_standard_party("2.0"))
    party = SaveSystem.load_game(party_save_path())
    party.members[0].character.exp = 777
    SaveSystem.save_game(party, party_save_path())

    install_new_party(generate_standard_party("2.0"))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 8
    assert loaded[0].exp == 777
    assert SaveSystem.load_game(party_save_path()).members[0].character.exp == 0


def test_new_party_keeps_a_roster_written_without_slots(pygame_setup, asset_mgr):
    """A roster whose records hold slot 0 (reset_new_game wrote those, and so
    did saves from before slots) is numbered before the new party takes its
    slots: dispersing the new party must not overwrite the old records."""
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party
    from py_exodus.screens.roster_screen import RosterScreen

    old = generate_standard_party("2.0")
    for i, c in enumerate(old):
        c.name = f"OLD{i}"
        c.roster_slot = 0
        c.exp = 100 + i
    roster_save_path().parent.mkdir(parents=True, exist_ok=True)
    SaveSystem.save_roster(old, roster_save_path())

    install_new_party(generate_standard_party("2.0"))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert [c.roster_slot for c in loaded] == list(range(1, 9))
    assert [c.name for c in loaded[:4]] == ["OLD0", "OLD1", "OLD2", "OLD3"]

    # The roster screen opens on the new party and disperses it (X).
    party = SaveSystem.load_game(party_save_path())
    screen = RosterScreen(party=party, roster=loaded, asset_mgr=asset_mgr)
    for member in party.members:
        idx = next(i for i, r in enumerate(screen.roster) if r.roster_slot == member.character.roster_slot)
        assert screen.roster[idx].name == member.character.name
    assert [c.exp for c in screen.roster[:4]] == [100, 101, 102, 103]


def test_each_game_gets_its_own_trace_file(pygame_setup):
    """User 2026-12-15: one trace file per game, not per run of the
    program. A new party, or an older save loaded (the game turn goes
    back), closes the file and opens the next."""
    app = GameApp(headless=True, sound_enabled=False)
    app.set_trace(True)
    up = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode="")
    first = _overworld_game(app, moves=500)
    app._trace_manual_key(up)
    p1 = app.tracer.path
    first.moves = 520  # the same game going on: same file
    app._trace_manual_key(up)
    assert app.tracer.path == p1
    _overworld_game(app, moves=100)  # same members, an older save
    app._trace_manual_key(up)
    p2 = app.tracer.path
    assert p2 != p1
    second = _overworld_game(app, moves=0)
    second.members[0].name = "OTHER"  # another party: a new game
    app._trace_manual_key(up)
    p3 = app.tracer.path
    app.set_trace(False)
    assert len({p1, p2, p3}) == 3
    r1 = _rows(p1)
    assert r1[0]["t"] == "start" and r1[-1]["t"] == "end" and r1[-1]["outcome"].startswith("NEW_GAME")
    assert sum(1 for r in r1 if r.get("src") == "M") == 2
    assert [r["t"] for r in _rows(p2)][:2] == ["start", "resumed"]
    assert _rows(p3)[-1]["outcome"].startswith("STOPPED")
