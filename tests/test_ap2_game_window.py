"""--ap2: Autoplay 2.0 in the game's own window, behind the old autoplay's
keys (F9, [ and ], F8, the Autoplay screen's Watch actions)."""
import random
from types import SimpleNamespace

import pygame
import pytest

from py_exodus import __main__ as entry
from py_exodus.autoplay import AutoPlayController
from py_exodus.autoplay.batch import build_party
from py_exodus.ap2_controller import EXODUS_GATE, Ap2Controller
from py_exodus.screens.overworld import OverworldScreen


@pytest.fixture
def app(pygame_setup):
    made = []

    def make(**kw):
        a = entry.GameApp(headless=True, sound_enabled=False, ap2=True, **kw)
        # A frame is always 1/60 s: nothing here hangs on the clock.
        a.clock = SimpleNamespace(tick=lambda fps: 1000 / 60)
        made.append(a)
        return a

    yield make
    for a in made:
        a.cleanup()


def _on_sosaria(app, seed=0):
    random.seed(seed)
    party = build_party(world_seed=seed)
    sm = app.state_machine
    sm.set_screen(OverworldScreen(party=party, map_id=0, asset_mgr=app.asset_mgr, manager=sm))
    return party


def _key(app, key, frames=1, unicode=""):
    pygame.event.clear()
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=unicode))
    app.run(max_frames=frames)


def test_the_flag_picks_the_controller():
    assert entry.parse_args(["--ap2"]).ap2
    assert not entry.parse_args([]).ap2


def test_without_the_flag_the_old_autoplay_plays(pygame_setup):
    a = entry.GameApp(headless=True, sound_enabled=False)
    try:
        assert type(a.autoplay) is AutoPlayController
    finally:
        a.cleanup()


def test_discovery_is_refused(capsys):
    with pytest.raises(SystemExit) as end:
        entry.main(["--ap2", "--autoplay-mode", "discovery"])
    assert end.value.code == 2
    assert "walkthrough only" in capsys.readouterr().out


def test_f9_plays_turns_and_shows_the_goal(app):
    a = app()
    assert type(a.autoplay) is Ap2Controller
    party = _on_sosaria(a)
    sm = a.state_machine
    _key(a, pygame.K_F9)
    assert a.autoplay.enabled and sm.autoplay_enabled
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    pressed = []
    real = sm.handle_event
    sm.handle_event = lambda e: (pressed.append(e.key) if e.type == pygame.KEYDOWN else None, real(e))[1]
    a.run(max_frames=600)
    assert len(pressed) > 20
    assert party.moves > 10
    assert sm.autoplay_goal  # the panel's goal is Autoplay 2.0's
    assert [r[0] for r in sm.autoplay_subgoal.rows][0] == "Goal"
    _key(a, pygame.K_F9)
    assert not a.autoplay.enabled and not sm.autoplay_enabled and sm.autoplay_goal is None
    moves = party.moves
    a.run(max_frames=60)
    assert party.moves == moves  # off: nothing plays


def test_turned_on_again_a_fresh_player_takes_over(app):
    a = app()
    _on_sosaria(a)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    _key(a, pygame.K_F9, frames=30)
    first = a.autoplay._player
    _key(a, pygame.K_F9)
    assert a.autoplay._player is None
    _key(a, pygame.K_F9, frames=30)
    assert a.autoplay._player is not None and a.autoplay._player is not first


def test_the_speed_keys(app):
    a = app()
    _on_sosaria(a)
    _key(a, pygame.K_F9)
    before = a.autoplay.step_interval
    _key(a, pygame.K_RIGHTBRACKET)
    assert a.autoplay.step_interval < before
    _key(a, pygame.K_LEFTBRACKET, unicode="[")
    _key(a, pygame.K_LEFTBRACKET, unicode="[")
    assert a.autoplay.step_interval > before
    assert a.state_machine.autoplay_step_interval == a.autoplay.step_interval


def test_the_step_interval_paces_the_keys(app):
    a = app()
    _on_sosaria(a)
    a.autoplay.enabled = True
    a.autoplay.step_interval = 0.5  # one key in 30 frames at most
    a.run(max_frames=90)
    turns = a.state_machine.current_screen.party.moves
    assert turns <= 3


def test_f8_says_there_is_no_one_goal_mode(app):
    a = app()
    _on_sosaria(a)
    _key(a, pygame.K_F8)
    assert not a.autoplay.enabled and not a.state_machine.autoplay_one_goal
    assert "no one-goal mode" in " ".join(map(str, a.state_machine.current_screen.text_log.lines))


def test_it_stops_at_the_castle_of_death(app):
    a = app()
    party = _on_sosaria(a)
    party.x, party.y = EXODUS_GATE
    screen = a.state_machine.current_screen
    screen.avatar_x, screen.avatar_y = EXODUS_GATE
    a.autoplay.stop_before_exodus = True
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled
    assert "Castle of Death" in " ".join(map(str, screen.text_log.lines))
    _key(a, pygame.K_F9, frames=5)  # F9 resumes: once a game
    assert a.autoplay.enabled


def test_a_dead_party_turns_it_off(app):
    a = app()
    party = _on_sosaria(a)
    party.kill_all()
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled


def test_the_panel_follows_the_mode_and_f6_switches_it_for_the_run(app):
    a = app()
    _on_sosaria(a)
    sm = a.state_machine
    sm.quest_tracker = False  # the player's own choice
    _key(a, pygame.K_F9, frames=5)
    assert a.autoplay.enabled and sm.tracker_shown  # Walkthrough: the quest tracker
    _key(a, pygame.K_F6, frames=120)  # the hands press keys meanwhile, and errands end
    assert a.autoplay.enabled and not sm.tracker_shown
    _key(a, pygame.K_F9, frames=5)
    assert not a.autoplay.enabled and not sm.tracker_shown and not sm.quest_tracker


def test_discovery_stays_off():
    c = Ap2Controller()
    c.discovery = True
    assert c.discovery is False


def test_autoplay_flag_starts_a_game_from_the_title(app):
    """--ap2 --autoplay: the title and the roster are passed as the old
    autoplay passes them, then Autoplay 2.0 plays."""
    a = app(autoplay=True)
    a.autoplay.step_interval = a.autoplay.MIN_INTERVAL
    a.run(max_frames=1500)
    party = getattr(a.state_machine.current_screen, "party", None)
    assert type(a.state_machine.current_screen).__name__ not in ("StartScreen", "RosterScreen")
    assert a.autoplay._player is not None and party is not None and party.moves > 0
