"""Tests for the main menu's Autoplay screen: its settings, new parties and
the Watch actions."""
from __future__ import annotations

import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import GameApp, parse_args
from py_exodus.autoplay import party_gen
from py_exodus.autoplay.party_gen import STANDARD_PARTIES
from py_exodus.autoplay.party_gen import can_reach_alcort
from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.paths import party_save_path, roster_save_path
from py_exodus.save_system import SaveSystem
from py_exodus.screens.autoplay_settings_screen import AutoplaySettingsScreen
from py_exodus.screens.start import StartScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _key(screen, key):
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_start_screen_opens_autoplay_settings_and_esc_returns(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    start = sm.current_screen
    _key(start, pygame.K_6)
    assert isinstance(sm.current_screen, AutoplaySettingsScreen)
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert sm.current_screen is start

    # Shortcut 'A' also opens the Autoplay screen
    _key(start, pygame.K_a)
    assert isinstance(sm.current_screen, AutoplaySettingsScreen)


def test_no_raid_mode_setting(pygame_setup):
    """User 2026-12-09: autoplay raids the dungeons only; the Raid mode row
    and --raid-strategy are gone."""
    app = GameApp(headless=True, sound_enabled=False)
    assert not hasattr(app.autoplay, "raid_strategy")
    assert "raid_strategy" not in cfg.OPTION_BY_KEY
    with pytest.raises(SystemExit):
        parse_args(["--raid-strategy", "death-gulch"])


def _autoplay_screen(app):
    sm = app.state_machine
    return AutoplaySettingsScreen(
        asset_mgr=app.asset_mgr, audio=None, return_screen=sm.current_screen, manager=sm
    )


def test_stop_at_the_castle_row_sets_the_live_controller(pygame_setup):
    """User 2026-12-09: what --stop-before-exodus does, in the menus too."""
    app = GameApp(headless=True, sound_enabled=False)
    screen = _autoplay_screen(app)
    assert [o.key for o in screen.options] == ["autoplay_version", "stop_before_exodus", "autoplay_mode"]
    assert screen.values["stop_before_exodus"] == "off" and not app.autoplay.stop_before_exodus
    _key(screen, pygame.K_DOWN)
    _key(screen, pygame.K_RETURN)  # row 1
    assert screen.values["stop_before_exodus"] == "on"
    assert app.autoplay.stop_before_exodus
    assert cfg.load_settings()["stop_before_exodus"] == "on"
    screen.render(pygame.Surface((960, 600)))
    # Kept for next time.
    args = parse_args([])
    cfg.resolve_args(args)
    assert args.stop_before_exodus == "on"


def test_autoplay_mode_row_switches_to_discovery(pygame_setup):
    """Two autoplay modes: walkthrough (the default) and discovery."""
    app = GameApp(headless=True, sound_enabled=False)
    screen = _autoplay_screen(app)
    assert screen.values["autoplay_mode"] == "walkthrough" and not app.autoplay.discovery
    _key(screen, pygame.K_DOWN)
    _key(screen, pygame.K_DOWN)
    _key(screen, pygame.K_RETURN)  # row 2
    assert screen.values["autoplay_mode"] == "discovery"
    assert app.autoplay.discovery
    assert cfg.load_settings()["autoplay_mode"] == "discovery"
    args = parse_args(["--autoplay-mode", "walkthrough"])
    assert args.autoplay_mode == "walkthrough"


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


def test_record_game_trace_is_a_general_setting(pygame_setup):
    """User 2026-12-15: Record Game Trace sits on the Settings screen, not
    the Autoplay screen; the trace goes in the traces folder beside the
    saves and opens at the game's first action, not at the menu."""
    from py_exodus.paths import save_dir

    app = GameApp(headless=True, sound_enabled=False)
    screen = _settings_screen(app)
    assert "trace" in [o.key for o in screen.options]
    assert app.tracer is None and screen.values["trace"] == "off"
    screen.selected_idx = [o.key for o in screen.options].index("trace")
    screen.cycle(1)
    assert screen.values["trace"] == "on" and cfg.load_settings()["trace"] == "on"
    assert app.tracer is not None and app.autoplay.tracer is app.tracer
    screen.render(pygame.Surface((960, 600)))
    assert app.tracer.path is None  # nothing written at the menu
    _overworld_game(app)
    app._trace_manual_key(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP, unicode=""))
    path = app.tracer.path
    assert path is not None and path.parent == save_dir() / "traces" and path.exists()
    # Off: the trace so far is closed and kept, and nothing more is recorded.
    screen.cycle(1)
    assert app.tracer is None and app.autoplay.tracer is None
    assert screen.values["trace"] == "off"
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


def test_trace_flag_and_saved_setting():
    """--trace wins for its run and keeps writing to traces/ where the game
    runs; with no flag the saved setting decides."""
    args = parse_args(["--trace"])
    assert "trace" in cfg.resolve_args(args) and args.trace == "on"
    cfg.settings_path().parent.mkdir(parents=True, exist_ok=True)
    cfg.save_settings({"trace": "on"})
    args = parse_args([])
    assert "trace" not in cfg.resolve_args(args) and args.trace == "on"
    cfg.save_settings({})
    args = parse_args([])
    cfg.resolve_args(args)
    assert args.trace == "off"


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


def _saved_party_names():
    return [m.name for m in SaveSystem.load_game(party_save_path()).members]


def test_new_parties_add_to_the_roster_and_form_the_party(pygame_setup, asset_mgr):
    start = StartScreen(asset_mgr=asset_mgr, game_over=True, won=True)
    start.party = object()
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr, return_screen=start)

    # 1. Standard party: four new records, formed into the party.
    roster = screen.create_party("standard")
    loaded = SaveSystem.load_roster(roster_save_path())
    assert [c.name for c in loaded] == [row[0] for row in STANDARD_PARTIES["2.0"]]
    assert [c.roster_slot for c in loaded] == [1, 2, 3, 4]
    assert _saved_party_names() == [row[0] for row in STANDARD_PARTIES["2.0"]]
    assert start.party is None
    assert start.game_over is False
    assert start.won is False
    assert "standard party" in screen.status_message.lower()

    # 2. Randomish party (constrained): the first four stay in the roster.
    roster = screen.create_party("randomish", rng=random.Random(42))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 8
    assert [c.roster_slot for c in loaded] == list(range(1, 9))
    assert [c.name for c in loaded[:4]] == [row[0] for row in STANDARD_PARTIES["2.0"]]
    assert _saved_party_names() == [c.name for c in roster]
    assert any("wizard" in get_castable_spell_types(c.profession) for c in roster)
    assert any(can_reach_alcort(c.race, c.profession) for c in roster)
    assert "randomish party" in screen.status_message.lower()

    # 3. Truly random party (unconstrained, valid 50-point split)
    roster = screen.create_party("truly_random", rng=random.Random(99))
    loaded = SaveSystem.load_roster(roster_save_path())
    assert len(loaded) == 12
    assert _saved_party_names() == [c.name for c in roster]
    for c in roster:
        assert c.str + c.dex + c.int + c.wis == 50
        assert all(5 <= v <= 25 for v in (c.str, c.dex, c.int, c.wis))
    assert "truly random party" in screen.status_message.lower()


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


def test_full_roster_refuses_a_new_party_and_changes_nothing(pygame_setup, asset_mgr):
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr)
    for _ in range(4):  # 16 records
        assert screen.create_party("standard")
    assert screen.create_party("standard")  # 20: full
    before = roster_save_path().read_bytes(), party_save_path().read_bytes()
    assert screen.create_party("truly_random", rng=random.Random(1)) == []
    assert (roster_save_path().read_bytes(), party_save_path().read_bytes()) == before
    assert "no truly random party" in screen.status_message.lower()
    assert "room for 0" in screen.status_detail


@pytest.mark.parametrize("size", [(640, 480), (960, 720), (1920, 1440)])
def test_autoplay_settings_renders_cleanly_at_all_sizes(pygame_setup, asset_mgr, size):
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr)
    screen.create_party("standard")
    surface = pygame.Surface(size)
    screen.render(surface)


# --- the Watch actions (user 2026-12-09) ----------------------------------------


def _menu_app():
    """A game at the main menu, with the Autoplay screen open over it."""
    app = GameApp(headless=True, sound_enabled=False)
    sm = app.state_machine
    start = StartScreen(asset_mgr=app.asset_mgr, audio=None, manager=sm)
    sm.set_screen(start)
    screen = AutoplaySettingsScreen(
        asset_mgr=app.asset_mgr, audio=None, return_screen=start, manager=sm
    )
    sm.push_screen(screen)
    return app, sm, screen


def _select(screen, action_id):
    ids = [a[0] for a in screen.actions]
    screen.selected_idx = len(screen.options) + ids.index(action_id)
    _key(screen, pygame.K_RETURN)


def test_the_screen_is_called_autoplay(pygame_setup):
    app, sm, screen = _menu_app()
    assert [a[1] for a in screen.actions] == [
        "Watch the current party", "Watch a standard party",
        "Watch a reference party", "Watch a randomish party",
        "Watch a truly random party", "Watch a truly random party with a healer",
    ]
    assert screen.options[1].label == "Stop Before Castle of Death"


@pytest.mark.parametrize("version, told, classes", [
    ("2.0", "Thief, Barbarian, Thief and Druid", ["THIEF", "BARBARIAN", "THIEF", "DRUID"]),
    ("1.0", "Thief, Fighter, Cleric and Wizard", ["THIEF", "FIGHTER", "CLERIC", "WIZARD"]),
])
def test_a_standard_party_is_that_of_the_autoplay_that_will_play_it(pygame_setup, version, told, classes):
    """User 2026-12-27: the tournament's winner for 2.0; 1.0 keeps the old four."""
    app, sm, screen = _menu_app()
    screen.set_value("autoplay_version", version)
    screen.selected_idx = len(screen.options) + [a[0] for a in screen.actions].index("watch_standard")
    assert told in screen.about()
    _key(screen, pygame.K_RETURN)
    party = sm.current_screen.party
    assert [m.profession.name for m in party.members] == classes
    assert sm.autoplay_for(party) == version


@pytest.mark.parametrize("version", ["2.0", "1.0"])
def test_a_reference_party_is_the_old_four_under_new_names(pygame_setup, version):
    """User 2026-12-27: whichever autoplay plays it; names as the random parties get them."""
    app, sm, screen = _menu_app()
    screen.set_value("autoplay_version", version)
    assert screen.trigger_action("watch_reference", rng=random.Random(7))
    party = sm.current_screen.party
    told = [(m.sex.value, m.race.name, m.profession.name, m.str, m.dex, m.int, m.wis) for m in party.members]
    assert told == [row[1:] for row in STANDARD_PARTIES["1.0"]]
    assert [m.name for m in party.members] == random.Random(7).sample(party_gen._NAMES, 4)
    assert sm.autoplay_for(party) == version


def test_the_healer_choice_deals_until_somebody_can_heal(pygame_setup, asset_mgr):
    """User 2026-12-27. The plain choice still deals whoever comes."""
    seed = next(s for s in range(100) if not any(
        party_gen.can_cast_sanctu(c) for c in party_gen.generate_truly_random_party(random.Random(s))))
    screen = AutoplaySettingsScreen(asset_mgr=asset_mgr)
    assert not any(map(party_gen.can_cast_sanctu, screen.create_party("truly_random", rng=random.Random(seed))))
    assert any(map(party_gen.can_cast_sanctu, screen.create_party("truly_random_healer", rng=random.Random(seed))))
    assert "truly random party with a healer" in screen.status_message


def test_watch_a_new_party_starts_the_game_with_autoplay_on(pygame_setup):
    """No game in progress: one press makes the party and starts it, watched."""
    from py_exodus.screens.overworld import OverworldScreen

    app, sm, screen = _menu_app()
    _select(screen, "watch_standard")
    assert isinstance(sm.current_screen, OverworldScreen)
    assert len(sm.screen_stack) == 1
    assert [m.name for m in sm.current_screen.party.members] == [r[0] for r in STANDARD_PARTIES["2.0"]]
    assert app.autoplay.enabled and sm.autoplay_enabled and not app.autoplay.one_goal_mode


def test_watch_a_new_party_asks_first_over_a_game_in_progress(pygame_setup):
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party
    from py_exodus.screens.overworld import OverworldScreen

    install_new_party(generate_standard_party("2.0"))
    before = party_save_path().read_bytes()
    app, sm, screen = _menu_app()
    _select(screen, "watch_truly_random")
    assert sm.current_screen is screen and screen.pending is not None
    assert "new game" in screen.status_message.lower()
    screen.render(pygame.Surface((960, 600)))
    _key(screen, pygame.K_n)  # no: nothing changes
    assert screen.pending is None and party_save_path().read_bytes() == before
    assert sm.current_screen is screen and not app.autoplay.enabled
    _select(screen, "watch_truly_random")
    _key(screen, pygame.K_y)
    assert isinstance(sm.current_screen, OverworldScreen) and app.autoplay.enabled
    assert _saved_party_names() != [r[0] for r in STANDARD_PARTIES["2.0"]]
    assert len(SaveSystem.load_roster(roster_save_path())) == 8  # nobody lost


def test_watch_the_current_party(pygame_setup):
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party
    from py_exodus.screens.overworld import OverworldScreen

    app, sm, screen = _menu_app()
    _select(screen, "watch_current")  # nothing saved: nothing to watch
    assert sm.current_screen is screen and not app.autoplay.enabled
    assert "no party" in screen.status_message.lower()
    install_new_party(generate_standard_party("2.0"))
    _select(screen, "watch_current")
    assert isinstance(sm.current_screen, OverworldScreen) and app.autoplay.enabled
    assert len(SaveSystem.load_roster(roster_save_path())) == 4  # no new party


def test_watch_turns_a_one_goal_run_into_full_autoplay(pygame_setup):
    from py_exodus.autoplay.party_gen import generate_standard_party, install_new_party

    install_new_party(generate_standard_party("2.0"))
    app, sm, screen = _menu_app()
    app.autoplay.enabled, app.autoplay.one_goal_mode = True, True
    _select(screen, "watch_current")
    assert app.autoplay.enabled and not app.autoplay.one_goal_mode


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
