"""The 960x720 window's panes, the mini-map and the quest tracker's switch
(docs/superpowers/specs/2026-12-20-ui-layout-design.md)."""
import json
from types import SimpleNamespace

import pygame
import pytest

from py_exodus import settings as cfg
from py_exodus.autoplay import discovery
from py_exodus.autoplay import dungeon_knowledge as dk
from py_exodus.autoplay.notetaker import NoteTaker
from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.ui import layout, minimap
from py_exodus.ui import party_panel as pp
from py_exodus.ui import ztats_view as zv
from py_exodus.ui.text_log import Command, TextLog, get_hud_font
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonTile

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
    rects = [p.side, p.log, p.sky, p.minimap, p.place, p.tracker, p.autoplay, p.strip,
             pygame.Rect(0, 0, layout.MAP_PANE, layout.MAP_PANE)]
    window = pygame.Rect((0, 0), SIZE)
    assert all(window.contains(r) for r in rects)
    assert all(not a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:])
    assert (p.tracker.y, p.tracker.height) == (p.autoplay.y, p.autoplay.height)
    assert p.strip.bottom == p.log.bottom == p.minimap.bottom and p.log.right == p.side.right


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
    party.discovery = {"heard": [["A LONG CLUE LINE " * 4, "DEVIL GUARD"]] * 9,
                       "finds": [["a very long find " * 9, "Castle of Death"]] * 2}
    party.torch_duration = 255
    panes = layout.panes(*SIZE)
    s = pygame.Surface(SIZE)
    s.fill((1, 2, 3))
    pp.PartyPanel().render_panes(
        s, party, panes, autoplay=autoplay, auto_combat=True, step_interval=0.08,
        location_text="Castle of Lord British (63,63)", goal="ambrosia_cards_shrines", sky=SKY,
        subgoal=pp._FitSample if autoplay else None, one_goal=True, mode="Walkthrough",
        tracker=tracker)
    for r in (panes.side, panes.sky, panes.place, panes.minimap, panes.tracker, panes.autoplay, panes.strip):
        s.fill((1, 2, 3), r)
    left = pygame.mask.from_threshold(s, (1, 2, 3), (1, 1, 1, 255))
    assert left.count() == SIZE[0] * SIZE[1]


@pytest.mark.parametrize("autoplay", [True, False])
@pytest.mark.parametrize("tracker", [True, False])
def test_the_moons_box_says_which_key_lists_the_keys(monkeypatch, tracker, autoplay):
    """User 2026-12-30: "All Keys" is always there, but for the one moment
    when the torch and the stopped time need its row too."""
    seen = _texts(monkeypatch)
    panel, panes, party = pp.PartyPanel(), layout.panes(*SIZE), _party()
    for torch, stopped, there in ((0, False, 1), (255, False, 1), (0, True, 1), (255, True, 0)):
        seen.clear()
        party.torch_duration = torch
        panel.render_panes(pygame.Surface(SIZE), party, panes, tracker=tracker, autoplay=autoplay,
                           sky={**SKY, "time_stopped": stopped})
        assert seen.count("All Keys") == there
        assert ("Time Stopped" in seen) == stopped


def test_autoplays_heading_has_room_for_everything_it_says(monkeypatch):
    seen = _texts(monkeypatch)
    _render(_party(), tracker=True, autoplay=True, step_interval=0.08, mode="Walkthrough", one_goal=True)
    assert {"AUTOPLAY", "ON (0.08s)", "· Walkthrough", "· 1 goal"} <= set(seen)
    f = pp.PartyPanel().fonts(432)[2]
    words = ("AUTOPLAY", "ON (0.08s)", "· Walkthrough", "· 1 goal")
    assert sum(f.size(w)[0] + 5 for w in words) <= layout.panes(*SIZE).autoplay.width - 14


def test_every_places_name_fits_the_maps_heading(monkeypatch):
    from py_exodus.assets import MAP_ID_TO_LABEL

    font = pp.PartyPanel().fonts(432)[1]
    room = layout.panes(*SIZE).place.width - 14
    for label in MAP_ID_TO_LABEL.values():
        assert font.size(label)[0] <= room, label
    seen = _texts(monkeypatch)
    pp.PartyPanel().render_panes(pygame.Surface(SIZE), _party(), layout.panes(*SIZE),
                                 location_text="Dungeon of the Snake L8 (15,15)", sky=SKY)
    assert seen[seen.index("Dungeon of the Snake") + 1] == "L8 (15,15)"


# --- the command prompt ----------------------------------------------------


def _press(screen, *keys):
    for k in keys:
        screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, unicode="", mod=0))


def _yellow(surface, rect):
    return pygame.mask.from_threshold(surface.subsurface(rect), (255, 255, 85), (2, 2, 2, 255)).count()


def _overworld(assets, face=None):
    screen = OverworldScreen(party=_party(), asset_mgr=assets)
    screen.random_encounters_enabled = False
    screen.creatures.clear()
    screen.text_log.face = face
    return screen


@pytest.mark.parametrize("make", [_overworld, lambda a: _town(a)])
def test_steps_are_shown_and_counted(assets, make):
    screen = make(assets)
    log, before = screen.text_log, len(screen.text_log.history)
    _press(screen, pygame.K_SPACE, pygame.K_SPACE, pygame.K_SPACE)
    assert list(log.history[before:]) == ["Pass x3"]
    _press(screen, pygame.K_RIGHT, pygame.K_LEFT)
    assert [c.word for c in log.history[before:] if isinstance(c, Command)] == ["Pass", "East", "West"]


def test_a_counted_step_is_no_new_line_and_an_answer_ends_the_count():
    log = TextLog(wrap_width=64)
    for _ in range(3):
        log.begin_command()
        log.add_message("North")
    assert list(log.history) == log.lines == ["North x3"] and log.history.total == 1
    log.add_message("STARVING!")
    log.begin_command()
    log.add_message("North")
    log.add_message("North")  # not a command: said by the game
    assert list(log.history) == ["North x3", "STARVING!", "North", "North"]
    assert [isinstance(x, Command) for x in log.history] == [True, False, True, False]


@pytest.mark.parametrize("face", [None, "c64"])
def test_the_prompt_waits_in_the_last_row_and_moves_no_line(assets, monkeypatch, face):
    screen, s = _overworld(assets, face), pygame.Surface(SIZE)
    log, rect = screen.text_log, layout.panes(*SIZE).log
    for n in range(40):
        log.add_message(f"LINE {n}")
    screen.render(s)
    assert _yellow(s, rect) > 40  # the triangle and the solid cursor
    shown = log.visible_line_texts(log._history_rows())
    monkeypatch.setattr(type(screen), "awaits_command", lambda self: False)
    screen.render(s)
    assert _yellow(s, rect) == 0
    assert log.visible_line_texts(log._history_rows()) == shown and shown[-1] == "LINE 39"


def test_a_commands_question_has_the_triangle_and_the_next_has_not(assets):
    screen, s = _overworld(assets), pygame.Surface(SIZE)
    log = layout.panes(*SIZE).log
    margin = pygame.Rect(log.x + 1, log.y, TextLog.GUTTER - 2, log.height)
    _press(screen, pygame.K_c)
    screen.render(s)
    assert screen.text_log.is_waiting_for_input and _yellow(s, margin) > 0
    screen.text_log.handle_char("1")
    if not screen.text_log.is_waiting_for_input:
        screen.text_log.prompt("AND THEN-")
    screen.render(s)
    assert _yellow(s, margin) == 0
    assert any(isinstance(x, Command) for x in screen.text_log.history)


# --- the notebook's strip --------------------------------------------------


def test_the_strip_shows_the_last_clue_and_find_or_two_finds(monkeypatch):
    party = _party()
    nb = party.discovery = discovery.new_notebook()
    nb["heard"] = [["OLD WORDS", "YEW"], ["NEW WORDS", "MOON"]]
    for n in (1, 2, 3):
        discovery.note_find(nb, "Found", f"thing {n}")
    discovery.note_find(nb, "The Snake", "a clue, not a find")
    assert discovery.last_finds(nb) == [["thing 3", ""], ["thing 2", ""]]
    seen = _texts(monkeypatch)
    _render(party, tracker=True)
    assert seen[seen.index("Heard"):] == ["Heard", '"NEW WORDS"', "Moon", "Found", "Thing 3"]
    seen.clear()
    _render(party, tracker=False)
    assert seen[seen.index("Found"):] == ["Found", "Thing 3", "Found", "Thing 2"]


def test_a_game_by_hand_and_a_walkthrough_keep_their_finds(assets):
    for quiet in (False, True):
        screen = OverworldScreen(party=_party(), asset_mgr=assets)
        NoteTaker().watch(screen, quiet=quiet)
        assert "lies at" in discovery.last_finds(screen.party.discovery)[0][0]


def test_the_cheats_tag_takes_the_strips_second_row(assets, monkeypatch):
    from py_exodus import debug
    from py_exodus.ui.stats_panel import StatsPanel

    screen, surface = OverworldScreen(party=_party(), asset_mgr=assets), pygame.Surface(SIZE)
    screen.party.discovery = {**discovery.new_notebook(), "finds": [["one", ""], ["two", ""]]}
    strip = layout.panes(*SIZE).strip
    red = lambda: pygame.mask.from_threshold(  # noqa: E731
        surface.subsurface(strip), (255, 85, 85), (30, 30, 30, 255)).count()
    screen.render(surface)
    assert red() == 0
    monkeypatch.setattr(debug.CHEATS, debug.CHEAT_LIST[0].attr, True)
    assert StatsPanel._cheats()
    screen.render(surface)
    assert red() > 0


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


def test_autoplay_2s_own_rows_fill_the_box_one_a_row(monkeypatch):
    from types import SimpleNamespace

    seen = _texts(monkeypatch)
    rows = [("Goal", "Higher level"), ("Need", "Gold"), ("Now", "Hunting near a town")]
    _render(_party(), tracker=False, autoplay=True, subgoal=SimpleNamespace(rows=rows))
    assert {"Goal", "Need", "Now", "Higher level", "Gold", "Hunting near a town"} <= set(seen)
    assert "Sail the Whirlpool" not in seen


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


def _playing(assets, discovery, choice):
    """A game on the map with the player's own ``choice``, autoplay running."""
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=_party(), asset_mgr=assets))
    sm.quest_tracker = choice
    sm.autoplay_controller = SimpleNamespace(discovery=discovery, tracer=None)
    sm.autoplay_enabled = True
    return sm


@pytest.mark.parametrize("choice", [True, False])
@pytest.mark.parametrize("discovery", [True, False])
def test_while_autoplay_runs_the_panel_follows_its_mode(assets, discovery, choice):
    sm = _playing(assets, discovery, choice)
    assert sm.tracker_shown is not discovery
    sm.autoplay_enabled = False
    assert sm.tracker_shown is choice


@pytest.mark.parametrize("discovery", [True, False])
def test_f6_while_autoplay_runs_is_for_that_run_only(assets, discovery):
    before = cfg.load_saved()
    sm = _playing(assets, discovery, True)
    f6 = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F6, unicode="", mod=0)
    sm.handle_event(f6)
    sm.autoplay_enabled = True  # the controller says so again as it plays
    assert sm.tracker_shown is discovery
    assert sm.quest_tracker is True and cfg.load_saved() == before
    sm.autoplay_enabled = False
    assert sm.tracker_shown is True
    sm.autoplay_enabled = True  # the next run starts afresh
    assert sm.tracker_shown is not discovery


def test_the_panel_and_ztats_draw_what_autoplay_shows(assets, monkeypatch):
    sm = _playing(assets, True, True)
    seen = _texts(monkeypatch)
    only_held = []
    monkeypatch.setattr(zv, "render_ztats", lambda *a, **kw: only_held.append(kw["only_held"]))
    sm.current_screen.stats_panel.inspect_index = 0
    surface = pygame.Surface(SIZE)
    sm.render(surface)
    assert "LAST CLUES" in seen and "QUEST" not in seen and only_held == [True]
    seen.clear()
    sm.autoplay_enabled = False
    sm.render(surface)
    assert "QUEST" in seen and "LAST CLUES" not in seen and only_held == [True, False]


# --- the mini-map ----------------------------------------------------------


def _lit(picture):
    """How many of the map's pixels are known."""
    w, h = picture.get_size()
    return w * h - pygame.mask.from_threshold(picture, minimap.UNSEEN, (1, 1, 1, 255)).count()


def _town(assets, map_id=4):
    from py_exodus.screens.town import TownScreen

    return TownScreen(party=_party(), map_id=map_id, asset_mgr=assets)


def _dungeon(assets):
    from py_exodus.screens.dungeon_screen import DungeonScreen

    return DungeonScreen(party=_party(), dungeon_map=load_map(15, assets), asset_mgr=assets, map_id=15)


def _drawn_place(monkeypatch, screen):
    calls = []
    monkeypatch.setattr(minimap, "render_minimap", lambda *a: calls.append(a[-1]))
    screen.render(pygame.Surface(SIZE))
    return calls[-1]


def test_the_minimap_shows_only_what_was_seen(assets):
    sosaria, nb = load_map(0, assets), discovery.new_notebook()
    assert _lit(minimap.land_map(assets, nb, 0, sosaria)) == 0
    discovery.see(nb, [(46, 19)])
    picture = minimap.land_map(assets, nb, 0, sosaria)
    assert picture.get_at((92, 38))[:3] != minimap.UNSEEN
    assert _lit(picture) == 4


@pytest.mark.parametrize("make", [_town, lambda a: OverworldScreen(party=_party(), map_id=13, asset_mgr=a)])
def test_a_town_and_ambrosia_fill_in_as_walked_and_whole_when_peered(assets, make):
    screen, notes = make(assets), NoteTaker()
    mid = 4 if hasattr(screen, "avatar_x") else 13
    notes.watch_map(screen)
    nb = screen.party.discovery
    first = _lit(minimap.land_map(assets, nb, mid, screen.game_map))
    assert 0 < first <= 121 * 4
    assert _lit(minimap.land_map(assets, nb, 1, load_map(1, assets))) == 0  # no other map
    if mid == 4:
        screen.avatar_x = screen.avatar_y = 32
    else:
        screen.party.x = screen.party.y = 32
    notes.watch_map(screen)
    assert _lit(minimap.land_map(assets, nb, mid, screen.game_map)) > first
    screen.gem_view_active = True
    notes.watch_map(screen)
    screen.gem_view_active = False
    again = json.loads(json.dumps(nb))  # as a save keeps it
    assert _lit(minimap.land_map(assets, again, mid, screen.game_map)) == 128 * 128


def test_peering_at_sosaria_fills_the_map_and_tells_autoplay_nothing(assets):
    screen = OverworldScreen(party=_party(), asset_mgr=assets)
    screen.gem_view_active = True
    NoteTaker().watch_map(screen)
    nb = screen.party.discovery
    assert _lit(minimap.land_map(assets, nb, 0, screen.game_map)) == 128 * 128
    assert discovery.seen_count(nb) == 0 and nb["places"] == discovery.new_notebook()["places"]


def test_a_dungeon_level_fills_in_as_seen_and_whole_when_peered(assets):
    dmap, nb = load_map(15, assets), discovery.new_notebook()
    dk.record_sight(nb, 15, 2, [(1, 1), (2, 1)])
    c = minimap.DUNGEON_CELL
    assert 0 < _lit(minimap.level_map(nb, 15, dmap, 2)) <= 2 * c * c
    assert _lit(minimap.level_map(nb, 15, dmap, 3)) == 0
    nb["peered"].append([15, 2])
    assert _lit(minimap.level_map(nb, 15, dmap, 2)) == (16 * c) ** 2


def test_a_dungeon_map_keeps_its_secrets_until_they_are_found():
    T = DungeonTile
    dmap = SimpleNamespace(width=3, height=1, get_tile=lambda x, y, z: (T.PIT_TRAP, T.SECRET_DOOR, T.FOUNTAIN_HEAL)[x])
    nb = discovery.new_notebook()
    dk.record_sight(nb, 15, 0, [(0, 0), (1, 0), (2, 0)])

    def known():
        return [cell[2:] for cell in dk.level_known(dmap, nb, 15, 0)]

    assert known() == [(T.NOTHING, False), (T.WALL, False), (T.FOUNTAIN_UNTYPED, False)]
    dk.learn_spot(nb, 15, 0, 0, 0, T.PIT_TRAP)
    dk.learn_spot(nb, 15, 2, 0, 0, T.FOUNTAIN_HEAL)
    assert known() == [(T.PIT_TRAP, True), (T.WALL, False), (T.FOUNTAIN_HEAL, True)]
    nb["peered"].append([15, 0])
    assert known()[1] == (T.SECRET_DOOR, False)


def test_the_minimap_is_the_map_the_party_is_on(assets, monkeypatch):
    town, dungeon = _town(assets), _dungeon(assets)
    assert _drawn_place(monkeypatch, town)[0::2] == (4, town.avatar_x, None)
    st = dungeon.state
    assert _drawn_place(monkeypatch, dungeon) == (15, st.dmap, st.x, st.y, st.z)
    amb = OverworldScreen(party=_party(), map_id=13, asset_mgr=assets)
    assert _drawn_place(monkeypatch, amb).map_id == 13


def test_a_fight_keeps_the_map_it_began_on(assets, monkeypatch):
    from py_exodus.screens.combat_screen import CombatScreen

    fight = CombatScreen.__new__(CombatScreen)
    town = _town(assets)
    fight.return_screen, fight.party, fight.manager = town, town.party, None
    fight.stats_panel = town.stats_panel
    calls = []
    monkeypatch.setattr(minimap, "render_minimap", lambda *a: calls.append(a[-1]))
    fight._render_stats_panel(pygame.Surface(SIZE), pygame.Rect(528, 0, 432, 720))
    assert calls[-1].map_id == 4 and calls[-1].x == town.avatar_x
