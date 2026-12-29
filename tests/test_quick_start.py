"""The roster's two quick starts (user 2026-12-29): a tested party with
random names sets out at once, with Full Autoplay on."""
from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.__main__ import GameApp
from py_exodus.autoplay.party_gen import STANDARD_PARTIES, generate_standard_party, install_new_party
from py_exodus.constants import Status
from py_exodus.paths import party_save_path, roster_save_path
from py_exodus.save_system import SaveSystem
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.roster_screen import QUICK_STARTS, RosterScreen
from py_exodus.screens.start import StartScreen
from py_exodus.ui import roster_view

OURS = {row[0] for party in STANDARD_PARTIES.values() for row in party}


@pytest.fixture(autouse=True)
def _own_save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path / "saves"))


def _press(sm, key, text=""):
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=text, mod=0))


def _roster(**kw):
    """The game at its menu, with the roster screen opened from it."""
    app = GameApp(headless=True, sound_enabled=False, **kw)
    app.clock = SimpleNamespace(tick=lambda fps: 1000 / 60)
    sm = app.state_machine
    sm.set_screen(StartScreen(asset_mgr=app.asset_mgr, audio=None, manager=sm))
    _press(sm, pygame.K_2)
    assert isinstance(sm.current_screen, RosterScreen)
    return app, sm, sm.current_screen


def _saved():
    return party_save_path().read_bytes(), roster_save_path().read_bytes()


def _old_party():
    install_new_party(generate_standard_party("2.0"))


@pytest.mark.parametrize("key, whose", QUICK_STARTS)
@pytest.mark.parametrize("version", ["2.0", "1.0"])
def test_with_no_party_it_sets_out_at_once(pygame_setup, key, whose, version):
    app, sm, _ = _roster(autoplay_version=version)
    _press(sm, getattr(pygame, f"K_{key}"), key)
    screen = sm.current_screen
    assert isinstance(screen, OverworldScreen) and len(sm.screen_stack) == 1
    told = [(m.sex.value, m.race.name, m.profession.name, m.str, m.dex, m.int, m.wis) for m in screen.party.members]
    assert told == [row[1:] for row in STANDARD_PARTIES[whose]]
    names = {m.name for m in screen.party.members}
    assert len(names) == 4 and not names & OURS
    assert app.autoplay.enabled and sm.autoplay_enabled and not app.autoplay.one_goal_mode
    assert sm.autoplay_for(screen.party) == version  # either plays either


def test_with_a_game_in_progress_it_asks_and_no_changes_nothing(pygame_setup):
    _old_party()
    before = _saved()
    app, sm, scr = _roster()
    for key, text in ((pygame.K_n, "n"), (pygame.K_ESCAPE, "")):
        _press(sm, pygame.K_1, "1")
        assert scr.quick == "2.0" and "game in progress ends" in scr.quick_note
        _press(sm, key, text)
        assert scr.quick is None and sm.current_screen is scr
        assert _saved() == before and not app.autoplay.enabled


def test_yes_sends_the_old_party_back_to_the_roster(pygame_setup):
    _old_party()
    app, sm, scr = _roster()
    _press(sm, pygame.K_2, "2")
    _press(sm, pygame.K_y, "y")
    party = sm.current_screen.party
    assert [m.profession.name for m in party.members] == ["THIEF", "FIGHTER", "CLERIC", "WIZARD"]
    assert app.autoplay.enabled
    roster = SaveSystem.load_roster(roster_save_path())
    assert [c.name for c in roster[:4]] == [row[0] for row in STANDARD_PARTIES["2.0"]] and len(roster) == 8


def test_a_party_still_being_chosen_goes_back_too(pygame_setup):
    SaveSystem.save_roster(_numbered(4), roster_save_path())
    app, sm, scr = _roster()
    _press(sm, pygame.K_a, "a")
    _press(sm, pygame.K_1, "1")
    assert "were choosing" in scr.quick_note
    _press(sm, pygame.K_y, "y")
    assert isinstance(sm.current_screen, OverworldScreen)
    assert len(SaveSystem.load_roster(roster_save_path())) == 8


def _numbered(n):
    roster = [generate_standard_party("1.0")[i % 4] for i in range(n)]
    for slot, c in enumerate(roster, start=1):
        c.name, c.roster_slot = f"OLD{slot}", slot
    roster_save_path().parent.mkdir(parents=True, exist_ok=True)
    return roster


def test_a_dead_party_can_be_replaced(pygame_setup):
    _old_party()
    party = SaveSystem.load_game(party_save_path())
    for m in party.members:
        m.character.status, m.character.hp = Status.DEAD, 0
    SaveSystem.save_game(party, party_save_path())
    app, sm, scr = _roster()
    _press(sm, pygame.K_1, "1")
    _press(sm, pygame.K_y, "y")
    assert isinstance(sm.current_screen, OverworldScreen)
    assert all(m.hp == 150 for m in sm.current_screen.party.members)
    assert len(SaveSystem.load_roster(roster_save_path())) == 8


def test_a_full_roster_changes_nothing_and_says_so(pygame_setup):
    SaveSystem.save_roster(_numbered(17), roster_save_path())
    before = roster_save_path().read_bytes()
    app, sm, scr = _roster()
    _press(sm, pygame.K_1, "1")
    assert sm.current_screen is scr and scr.quick is None and not app.autoplay.enabled
    assert "room for 3 more" in " ".join(scr.text_log.history)
    assert roster_save_path().read_bytes() == before and not party_save_path().exists()


def test_the_question_can_choose_the_other_autoplay(pygame_setup):
    """The Autoplay screen's row is greyed by the old game's; this is for the new one."""
    _old_party()
    party = SaveSystem.load_game(party_save_path())
    party.autoplay_version = "2.0"
    SaveSystem.save_game(party, party_save_path())
    app, sm, scr = _roster()
    _press(sm, pygame.K_1, "1")
    _press(sm, pygame.K_RIGHT)
    assert sm.autoplay_version == "1.0" and cfg.load_saved() == {"autoplay_version": "1.0"}
    _press(sm, pygame.K_y, "y")
    assert sm.autoplay_for(sm.current_screen.party) == "1.0" and app.autoplay.enabled


def test_a_digit_in_a_new_name_starts_nothing(pygame_setup):
    app, sm, scr = _roster()
    _press(sm, pygame.K_c, "c")
    _press(sm, pygame.K_1, "1")
    assert sm.current_screen is scr and scr.quick is None and not party_save_path().exists()


@pytest.mark.parametrize("asking", [False, True])
def test_the_look_stays_inside_its_boxes(pygame_setup, monkeypatch, asking):
    _old_party()
    app, sm, scr = _roster()
    made, init = [], roster_view.Canvas.__init__
    monkeypatch.setattr(roster_view.Canvas, "__init__", lambda self, *a, **k: (init(self, *a, **k), made.append(self))[0])
    if asking:
        _press(sm, pygame.K_1, "1")
    for size in ((960, 720), (640, 480), (320, 200)):
        sm.render(pygame.Surface(size))
    page = made[0]
    said = " ".join(str(text) for text, _, _ in page.log)
    assert "Optimized Party" in said and "Standard Party" in said and "tournament" not in said
    assert ("game in progress ends" in said) is asking
    for text, r, box in page.log:
        assert page.s.get_rect().contains(r), text
        assert box.left <= r.left and r.right <= box.right, text
