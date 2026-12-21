"""The 960x720 window's panes, the mini-map and the quest tracker's switch
(docs/superpowers/specs/2026-12-20-ui-layout-design.md)."""
from types import SimpleNamespace

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.autoplay import discovery
from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.ui import layout, minimap
from py_exodus.ui import party_panel as pp
from py_exodus.ui import ztats_view as zv
from py_exodus.ui.text_log import TextLog, get_hud_font

SIZE = (960, 720)


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()


@pytest.fixture(scope="module")
def assets():
    from py_exodus.autoplay import batch

    pygame.init()
    return batch._assets()


def _party(n=4):
    p = Party([PartyMember(Character(f"HERO{i}", Sex.MALE, Race.HUMAN, Profession.FIGHTER))
               for i in range(n)])
    p.x, p.y = 46, 20
    return p


def _texts(monkeypatch):
    seen = []
    for name in ("text", "text_clip"):
        real = getattr(pp._Flow, name)

        def spy(self, font, text, color, tight=False, _real=real):
            seen.append(text)
            return _real(self, font, text, color, tight)

        monkeypatch.setattr(pp._Flow, name, spy)
    chip = pp._Flow.chip
    monkeypatch.setattr(pp._Flow, "chip", lambda s, f, t, c: (seen.append(t), chip(s, f, t, c))[1])
    return seen


SKY = {"trammel": 0, "felucca": 0, "wind": SimpleNamespace(name="NORTHWEST"), "time_stopped": True}


# --- the panes -------------------------------------------------------------


def test_the_panes_share_no_pixel_and_stay_in_the_window():
    p = layout.panes(*SIZE)
    rects = [p.side, p.log, p.minimap, p.place, p.tracker, p.autoplay,
             pygame.Rect(0, 0, layout.MAP_PANE, layout.MAP_PANE)]
    window = pygame.Rect((0, 0), SIZE)
    assert all(window.contains(r) for r in rects)
    assert all(not a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:])


@pytest.mark.parametrize("size", [(960, 600), (320, 200), (1280, 960)])
def test_a_short_or_small_surface_keeps_the_old_layout(size):
    pane = 176 if size[0] < 640 else 528
    assert layout.panes(*size) is None
    assert layout.log_rect(*size, pane) == pygame.Rect(0, pane, pane, size[1] - pane)


def test_sixteen_columns_fit_the_message_pane():
    log = layout.panes(*SIZE).log
    assert TextLog.c64_scale(log.width) * 8 * TextLog.C64_COLS <= log.width - 8
    t = TextLog(wrap_width=64)
    t.add_message("WWWW " * 30)
    t.render(pygame.Surface(SIZE), rect=log)
    font = get_hud_font(size=t.font_size)
    assert all(font.size(line)[0] <= log.width - 8 for line in t.history)
    assert t.visible_rows > TextLog.TALL_ROWS


@pytest.mark.parametrize("tracker", [True, False])
@pytest.mark.parametrize("autoplay", [True, False])
def test_the_widest_content_stays_in_its_pane(tracker, autoplay):
    """The largest numbers, longest place, goal, route and clue."""
    party = pp._widest(_party())
    party.discovery = {"heard": [["A LONG CLUE LINE " * 4, "DEVIL GUARD"]] * 9}
    panes = layout.panes(*SIZE)
    s = pygame.Surface(SIZE)
    s.fill((1, 2, 3))
    pp.PartyPanel().render_panes(
        s, party, panes, autoplay=autoplay, auto_combat=True, step_interval=0.08,
        location_text="Castle of Lord British (63,63)", goal="ambrosia_cards_shrines", sky=SKY,
        subgoal=pp._FitSample if autoplay else None, one_goal=True, mode="Walkthrough",
        tracker=tracker)
    for r in (panes.side, panes.place, panes.tracker, panes.autoplay):
        s.fill((1, 2, 3), r)
    left = pygame.mask.from_threshold(s, (1, 2, 3), (1, 1, 1, 255))
    assert left.count() == SIZE[0] * SIZE[1]


# --- the quest tracker -----------------------------------------------------


def _render(party, tracker, **kw):
    pp.PartyPanel().render_panes(pygame.Surface(SIZE), party, layout.panes(*SIZE),
                                 location_text="Sosaria (1,1)", sky=SKY, tracker=tracker,
                                 goal="sail_whirlpool", **kw)


def test_the_tracker_off_names_nothing_of_the_quest(monkeypatch):
    party = _party()
    party.discovery = {"heard": [["OLD WORDS", "YEW"], ["NEW WORDS", "MOON"]]}
    seen = _texts(monkeypatch)
    _render(party, tracker=False)
    quest = {"Marks", "Cards", "Exotics", "Sail the Whirlpool", "Next goal"}
    quest |= {label for label, _ in pp.MARKS + pp.CARDS}
    quest.discard("Moons")  # the sky's label too
    assert quest & set(seen) == set()
    assert seen.index('"NEW WORDS"') < seen.index('"OLD WORDS"')
    assert "Moon" in seen


def test_the_tracker_on_shows_the_quest_and_the_next_goal(monkeypatch):
    seen = _texts(monkeypatch)
    _render(_party(), tracker=True)
    assert {"Marks", "Cards", "Exotics", "Sail the Whirlpool"} <= set(seen)


def test_autoplays_own_goal_shows_with_the_tracker_off(monkeypatch):
    seen = _texts(monkeypatch)
    _render(_party(), tracker=False, autoplay=True)
    assert "Sail the Whirlpool" in seen


def test_no_clue_heard_yet(monkeypatch):
    seen = _texts(monkeypatch)
    _render(_party(), tracker=False)
    assert "None yet: talk to people." in seen


@pytest.mark.parametrize("marks, shown", [([False] * 4, set()), ([True, False, False, False], {"Marks", "Kings"})])
def test_ztats_shows_only_what_is_held(monkeypatch, marks, shown):
    party = _party(1)
    m = party.members[0]
    m.character.marks[:] = marks
    seen = _texts(monkeypatch)
    pane = pygame.Rect(0, 0, 528, 528)
    zv.render_ztats(pygame.Surface(SIZE), pane, m, 1, only_held=True)
    names = {"Marks", "Cards"} | {label for label, _ in pp.MARKS + pp.CARDS}
    assert names & set(seen) == shown
    zv.render_ztats(pygame.Surface(SIZE), pane, m, 1)
    assert names <= set(seen)


def test_f6_switches_the_tracker_and_keeps_it(assets):
    sm = StateMachine(asset_mgr=assets, audio=None)
    f6 = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F6, unicode="", mod=0)
    sm.handle_event(f6)  # the main menu has no tracker
    assert sm.quest_tracker is True
    sm.set_screen(OverworldScreen(party=_party(), asset_mgr=assets))
    sm.handle_event(f6)
    assert sm.quest_tracker is False and cfg.load_settings()["quest_tracker"] == "off"
    sm.handle_event(f6)
    assert sm.quest_tracker is True and cfg.load_settings()["quest_tracker"] == "on"


# --- the mini-map ----------------------------------------------------------


def test_the_minimap_shows_only_what_was_seen(assets):
    nb = discovery.new_notebook()
    blank = minimap.seen_map(assets, nb)
    assert pygame.mask.from_threshold(blank, minimap.UNSEEN, (1, 1, 1, 255)).count() == 128 * 128
    discovery.see(nb, [(46, 19)])
    lit = minimap.seen_map(assets, nb)
    assert lit.get_at((92, 38))[:3] != minimap.UNSEEN
    assert pygame.mask.from_threshold(lit, minimap.UNSEEN, (1, 1, 1, 255)).count() == 128 * 128 - 4


@pytest.mark.parametrize("map_id, drawn", [(0, True), (13, False)])
def test_ambrosia_has_no_minimap(assets, monkeypatch, map_id, drawn):
    calls = []
    monkeypatch.setattr(minimap, "render_minimap", lambda *a: calls.append(a[-1]))
    from py_exodus.ui import stats_panel

    monkeypatch.setattr(stats_panel, "render_minimap", minimap.render_minimap, raising=False)
    screen = OverworldScreen(party=_party(), map_id=map_id, asset_mgr=assets)
    screen.render(pygame.Surface(SIZE))
    assert bool(calls) is drawn
