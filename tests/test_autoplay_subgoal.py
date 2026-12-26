"""Autoplay's subgoal (what this step is for) and the panel block that shows it."""
from __future__ import annotations

from tests.kit_helpers import readied_party
import gzip
import json
import re
from collections import deque
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.autoplay import batch, subgoal
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal
from py_exodus.autoplay.subgoal import Before, Subgoal, SubgoalTracker
from py_exodus.autoplay.trip import Destination, Leg, TripPlan
from py_exodus.constants import Status, Transport
from py_exodus.world.map import DungeonTile

FOOT, SHIP = Transport.FOOT, Transport.SHIP


# Stand-ins named like the real screens (the subgoal goes by the class name).
class OverworldScreen(SimpleNamespace):
    pass


class TownScreen(SimpleNamespace):
    pass


class DungeonScreen(SimpleNamespace):
    pass


class CombatScreen(SimpleNamespace):
    pass


def _portal(x, y, dest):
    return SimpleNamespace(x=x, y=y, dest_map_id=dest)


def _sosaria(portals=(), moongates=()):
    return SimpleNamespace(id=0, portals=list(portals), moongates=list(moongates))


def _ctrl(**attrs):
    ctrl = AutoPlayController(enabled=True)
    for k, v in attrs.items():
        setattr(ctrl, k, v)
    return ctrl


def _describe(ctrl, screen, chain, key=pygame.K_UP, **before):
    b = subgoal.Before(obj=screen, screen=type(screen).__name__, **before)
    return SubgoalTracker().update(ctrl, None, b, key, tuple(chain))


TRIP_CHAIN = ("_move_toward", "_trip_drive", "_step_overworld", "_step_2d")


def test_a_dig_trip_without_a_ship_captures_a_frigate_first():
    """The user's case: dig the Exotics, no ship. The subgoal is the
    capture, and the route shows what follows (sail, walk, dig)."""
    party = readied_party()
    plan = TripPlan(
        Destination(frozenset({(30, 50)}), FOOT, "dig30,50"),
        [Leg(FOOT, (40, 20), "CAPTURE"), Leg(SHIP, (31, 50), "X"), Leg(FOOT, (30, 50), "ARRIVE")],
        900.0, 0,
    )
    ctrl = _ctrl(_trip=plan)
    screen = OverworldScreen(party=party, game_map=_sosaria())
    tracker = SubgoalTracker()
    b = Before(obj=screen, screen="OverworldScreen", map_id=0, pos=(40, 21))
    sub = tracker.update(ctrl, None, b, pygame.K_UP, ("_drive_capture", "_trip_drive",
                                                      "_step_overworld", "_step_2d"))
    assert sub.label == "CAPTURE FRIGATE"
    assert sub.detail == "For: The Exotics"
    assert sub.route == ("CAPTURE", "SAIL", "WALK", "DIG") and sub.leg == 0
    # Captured: the trip drops the leg; the same plan now sails.
    plan.legs.pop(0)
    sub = tracker.update(ctrl, None, b, pygame.K_UP, TRIP_CHAIN)
    assert sub.label == "SAIL TO DIG SITE"
    assert sub.route == ("CAPTURE", "SAIL", "WALK", "DIG") and sub.leg == 1


def test_a_trip_names_its_town_and_moongate():
    party = readied_party()
    gmap = _sosaria(
        portals=[_portal(34, 16, 4), _portal(58, 44, 19)],
        moongates=[SimpleNamespace(x=8, y=8), SimpleNamespace(x=57, y=46)],
    )
    walk = TripPlan(Destination(frozenset({(34, 16)}), FOOT, "food"),
                    [Leg(FOOT, (34, 16), "ARRIVE")], 10.0, 0)
    sub = _describe(_ctrl(_trip=walk), OverworldScreen(party=party, game_map=gmap), TRIP_CHAIN)
    assert sub == Subgoal("WALK TO YEW", "To: Buy Food")  # one leg: no route
    gate = TripPlan(
        Destination(frozenset({(58, 44)}), FOOT, "dungeon_snake"),
        [Leg(FOOT, (8, 8), "GATE", gate_src=0, gate_dest=1), Leg(FOOT, (58, 44), "ARRIVE")],
        80.0, 0,
    )
    sub = _describe(_ctrl(_trip=gate), OverworldScreen(party=party, game_map=gmap),
                    ("_drive_gate_inner", "_drive_gate", "_trip_drive", "_step_overworld"))
    assert sub.label == "MOONGATE TO SNAKE DUNGEON"
    assert sub.route == ("GATE", "WALK", "MARK")


def test_fleeing_to_town_and_dodging_fire():
    party = readied_party()
    gmap = _sosaria(portals=[_portal(34, 16, 4)])
    rest = TripPlan(Destination(frozenset({(34, 16)}), FOOT, "rest"),
                    [Leg(FOOT, (34, 16), "ARRIVE")], 10.0, 0)
    screen = OverworldScreen(party=party, game_map=gmap)
    sub = _describe(_ctrl(_trip=rest), screen, ("_move_toward", "_trip_drive", "_flee_plan",
                                               "_step_overworld", "_step_2d"))
    assert sub.label == "FLEEING TO YEW"
    sub = _describe(_ctrl(_trip=None), screen, ("_threat_escape", "_step_2d"))
    assert sub.label == "DODGING FIRE"


def test_resting_in_town(monkeypatch):
    party = readied_party()
    ctrl = _ctrl()
    monkeypatch.setattr(ctrl, "_town_heal_wanted", lambda screen, p: True)
    screen = TownScreen(party=party, game_map=SimpleNamespace(id=5))
    sub = _describe(ctrl, screen, ("_step_town", "_step_2d"), key=pygame.K_SPACE, map_id=5)
    assert sub == Subgoal("RESTING", "In: Moon")


def test_death_gulch_visit(monkeypatch):
    """No raid since 2026-12-09: a visit (stranded on the strip) bribes a
    hunting guard and leaves."""
    party = readied_party()
    party.members[0].gold = 1500
    monkeypatch.setattr(subgoal, "evaluate_goal", lambda p, map_id=None, **_k: Goal.GRIND_AND_LEVEL)
    screen = TownScreen(party=party, game_map=SimpleNamespace(id=10))
    town = ("_step_town", "_step_2d")
    sub = _describe(_ctrl(), screen, ("_town_step_patient",) + town, map_id=10)
    assert sub.label != "RAIDING CHESTS"
    ctrl = _ctrl(_key_queue=deque([pygame.K_b, pygame.K_r, pygame.K_i, pygame.K_b, pygame.K_e]))
    sub = _describe(ctrl, screen, town, key=pygame.K_o, map_id=10)
    assert sub.label == "BRIBING GUARD"
    sub = _describe(_ctrl(), screen, ("_walk_out_of_town",) + town, map_id=10)
    assert sub.label == "LEAVING DEATH GULCH"


class _DMap:
    levels, width, height = 8, 16, 16

    def __init__(self, tiles):
        self.tiles = tiles

    def get_tile(self, x, y, z):
        return self.tiles.get((x, y, z), DungeonTile.NOTHING)


def test_dungeon_descends_to_the_mark(monkeypatch):
    party = readied_party()
    monkeypatch.setattr(subgoal, "evaluate_goal", lambda p, map_id=None, **_k: Goal.GET_MARK_KINGS)
    dmap = _DMap({(3, 4, 5): DungeonTile.MARK_KINGS})
    state = SimpleNamespace(dmap=dmap, x=1, y=1, z=0)
    screen = DungeonScreen(party=party, state=state)
    ctrl = _ctrl()
    monkeypatch.setattr(ctrl, "_fountain_goals", lambda *a, **k: set())
    sub = _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=14, z=0)
    assert sub == Subgoal("DESCENDING TO LEVEL 6", "For: The Mark of Kings")
    state.z = 5
    sub = _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=14, z=5)
    assert sub.label == "TO THE MARK OF KINGS"
    ctrl._retreating = True
    assert _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=14).label == "TURNING BACK"
    sub = _describe(ctrl, screen, ("_ladder_wait", "_step_dungeon"), key=pygame.K_SPACE)
    assert sub.label == "WAITING FOR MP"


def test_a_dungeon_chest_raid_is_named(monkeypatch):
    """The raid moves through _move_lit like any dungeon walk: it is told
    apart by the visit's raid depth, not by the call chain."""
    party = readied_party()
    monkeypatch.setattr(subgoal, "evaluate_goal", lambda p, map_id=None, **_k: Goal.GRIND_AND_LEVEL)
    state = SimpleNamespace(dmap=_DMap({}), x=1, y=1, z=0)
    screen = DungeonScreen(party=party, state=state)
    ctrl = _ctrl(_raid_visit_state=state, _raid_visit_max_z=2)
    monkeypatch.setattr(ctrl, "_fountain_goals", lambda *a, **k: set())
    sub = _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=15, z=0)
    assert sub == Subgoal("RAIDING CHESTS", "Levels: 1 to 3")
    ctrl._raid_retreating = True
    assert _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=15).label == "TURNING BACK"
    # Another visit, or one that is no raid, keeps the plain label.
    ctrl._raid_retreating = False
    ctrl._raid_visit_max_z = None
    assert _describe(ctrl, screen, ("_move_lit", "_step_dungeon"), map_id=15).label == "LEAVING DUNGEON"


def test_plural_monster_names():
    assert subgoal.plural("Orc") == "Orcs"
    assert subgoal.plural("Thief") == "Thieves"
    assert subgoal.plural("Snatch") == "Snatches"
    assert subgoal.plural("Orcus") == "Orcuses"
    assert subgoal.plural("Cleric") == "Clerics"


def test_combat_names_a_lone_foe_without_a_count():
    mons = [SimpleNamespace(name="thief", hp=10), SimpleNamespace(name="orc", hp=5)]
    screen = CombatScreen(party=readied_party(), arena=SimpleNamespace(monsters=mons))
    assert _describe(_ctrl(), screen, ()).detail in ("With: Thief and 1 More", "With: Orc and 1 More")


def test_every_detail_has_a_tag_and_a_title_case_value():
    """Each detail reads "Tag: Value": a capitalised tag (For, To, Why ...)
    the panel dims, then the value in Title Case."""
    import ast
    import inspect

    src = inspect.getsource(subgoal)
    details = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Subgoal" and len(node.args) > 1:
            arg = node.args[1]
            details += [arg.body, arg.orelse] if isinstance(arg, ast.IfExp) else [arg]
    for k, v in subgoal._DEST.items():
        if v[2] is not None:
            details.append(ast.Constant(v[2]))
    texts = []
    for d in details:
        if isinstance(d, ast.Constant) and isinstance(d.value, str):
            texts.append(d.value)
        elif isinstance(d, ast.JoinedStr):
            texts.append("".join(p.value if isinstance(p, ast.Constant) else "X" for p in d.values))
    assert len(texts) > 40
    small = {"a", "an", "and", "at", "by", "for", "in", "of", "the", "to"}
    for t in texts:
        tag, sep, value = t.partition(": ")
        assert sep and re.fullmatch(r"[A-Z][a-z]+( of)?", tag), t
        words = value.split()
        assert words[0][0].isupper() or words[0][0].isdigit() or words[0] == "X", t
        for w in words[1:]:
            assert w in small or w[0].isupper() or w[0].isdigit() or w[0] in "X×", t


def test_combat_names_the_foes():
    mons = [SimpleNamespace(name="goblin", hp=10)] * 3 + [SimpleNamespace(name="orc", hp=5)]
    screen = CombatScreen(party=readied_party(), arena=SimpleNamespace(monsters=mons))
    sub = _describe(_ctrl(), screen, ())
    assert sub == Subgoal("IN COMBAT", "With: Goblins ×3 and 1 More")


def test_a_step_it_cannot_name_keeps_the_last_subgoal():
    """Queued keys (no chain), a prompt being answered, food handed over:
    the panel keeps what the party was doing."""
    tracker = SubgoalTracker()
    party = readied_party()
    screen = OverworldScreen(party=party, game_map=_sosaria())
    b = Before(obj=screen, screen="OverworldScreen", map_id=0)
    first = tracker.update(_ctrl(), None, b, pygame.K_UP, ("_grind_local", "_step_overworld"))
    assert first.label in ("HUNTING MONSTERS", "PATROLLING")
    assert tracker.update(_ctrl(), None, b, pygame.K_a, ()) is first
    assert tracker.update(_ctrl(), None, b, pygame.K_h, ("_maybe_feed", "_step_2d")) is first


def test_surface_casts_are_named_by_need():
    party = readied_party()
    screen = OverworldScreen(party=party, game_map=_sosaria())
    assert _describe(_ctrl(), screen, ("_step_2d",), key=pygame.K_c).label == "HEALING"
    party.members[1].status = Status.POISONED
    assert _describe(_ctrl(), screen, ("_step_2d",), key=pygame.K_c).label == "CURING POISON"


def _trace_rows(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def test_the_subgoal_changes_no_decision(tmp_path, monkeypatch):
    """Byte for byte the same game with and without the subgoal: the same
    trace rows (ignoring "sub"), the same random stream after."""
    import random

    def play(out, with_subgoal):
        if not with_subgoal:
            monkeypatch.setattr(SubgoalTracker, "update", lambda self, *a, **k: None)
        res = batch.run_seed(4, out, max_steps=1500)
        monkeypatch.undo()
        return res, random.random(), _trace_rows(out / "trace_4.jsonl.gz")

    with_res, with_rng, with_rows = play(tmp_path / "with", True)
    without_res, without_rng, without_rows = play(tmp_path / "without", False)
    assert with_res["outcome"] == without_res["outcome"] and with_rng == without_rng
    subs = [r.pop("sub") for r in with_rows if r["t"] == "s" and "sub" in r]
    for r in with_rows + without_rows:
        r.pop("when", None)
    assert with_rows == without_rows
    assert subs and all(s == s.upper() or "(" in s for s in subs)
    assert not any("sub" in r for r in without_rows)


def test_the_controller_publishes_its_subgoal(tmp_path):
    """step() sets controller.subgoal and the state machine's
    autoplay_subgoal (what the panel reads) from the same object."""
    from py_exodus.screens.overworld import OverworldScreen as Ow
    from py_exodus.state_machine import StateMachine

    am = batch._assets()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(Ow(party=readied_party(), asset_mgr=am))
    ctrl = AutoPlayController(enabled=True)
    for _ in range(5):
        ctrl.step(sm)
    assert ctrl.subgoal is not None and sm.autoplay_subgoal is ctrl.subgoal
    assert re.fullmatch(r"[A-Z0-9' ]+", ctrl.subgoal.label)


# -- the panel ---------------------------------------------------------------

LONG = Subgoal("MOONGATE TO MONTOR WEST", "For: The Marks of Fire and Force",
               ("CAPTURE", "SAIL", "GATE", "WALK", "MARKS"), 2)


def _late_game_party():
    party = readied_party()
    for m in party.members:
        m.level, m.hp, m.max_hp, m.food, m.gold, m.exp = 25, 2550, 2550, 9999, 9999, 9999
        if m.max_mp:
            m.mp = m.max_mp = 99
    party.moves = 123_456
    return party


@pytest.mark.parametrize("scale", [2, 3, 4])
@pytest.mark.parametrize("autoplay", [True, False])
@pytest.mark.parametrize("late", [False, True])
def test_the_panel_fits_every_window_size(pygame_setup, scale, autoplay, late):
    """At 640x480, 960x720 and 1280x960 the panel, autoplay block and its
    route included, draws inside its rect: nothing past the right edge or
    the bottom, early game or late (the widest numbers)."""
    from py_exodus.ui import party_panel
    from py_exodus.ui.stats_panel import StatsPanel

    party = _late_game_party() if late else readied_party()
    w, h = 320 * scale, 240 * scale
    rect = pygame.Rect(176 * scale, 0, w - 176 * scale, h)
    margin = 40
    surf = pygame.Surface((w + margin, h + margin))
    sky = {"trammel": 2, "felucca": 6, "wind": None, "show_wind": True}
    StatsPanel().render(surf, party, rect=rect, autoplay=autoplay, auto_combat=autoplay,
                        step_interval=0.08, location_text="Sosaria (63,63)", sky=sky,
                        subgoal=LONG)
    black = surf.map_rgb((0, 0, 0))
    px = pygame.PixelArray(surf)
    try:
        right = any(px[x, y] != black for x in range(w, w + margin) for y in range(h + margin))
        below = any(px[x, y] != black for x in range(rect.x, w) for y in range(h, h + margin))
    finally:
        del px
    assert not right and not below
    if scale == 3:  # the game's window: fixed panes (tests/test_ui_layout.py)
        return
    # Laid out once per size: the fonts never jump with autoplay's text.
    key = (rect.width, rect.height, len(party.members))
    assert key in party_panel._FIT


def test_the_autoplay_block_shows_goal_subgoal_and_route(pygame_setup):
    from py_exodus.ui.party_panel import PartyPanel

    captured: list[str] = []

    class _FakeFont:
        def get_linesize(self):
            return 12

        def size(self, text):
            return (max(1, len(text) * 6), 12)

        def render(self, text, antialias, color):
            captured.append(text)
            return pygame.Surface(self.size(text))

    party = readied_party()
    surf = pygame.Surface((432, 900))
    sub = Subgoal("CAPTURE FRIGATE", "For: The Exotics", ("CAPTURE", "SAIL", "WALK", "DIG"), 0)
    PartyPanel(font=_FakeFont()).render(surf, party, surf.get_rect(), autoplay=True,
                                        goal="dig_exotics", subgoal=sub)
    i = captured.index("Goal")
    assert captured[i + 1] == "Dig the Exotics"
    assert captured[captured.index("Now") + 1] == "CAPTURE FRIGATE"
    assert captured[captured.index("For") + 1] == "The Exotics"  # tag, then value
    assert [t for t in captured if t in ("CAPTURE", "SAIL", "WALK", "DIG")] == ["CAPTURE", "SAIL", "WALK", "DIG"]
    captured.clear()
    PartyPanel(font=_FakeFont()).render(surf, party, surf.get_rect(), autoplay=False,
                                        goal="dig_exotics", subgoal=sub)
    assert "CAPTURE FRIGATE" not in captured and "Now" not in captured
    assert captured[captured.index("Next goal") + 1] == "Dig the Exotics"
    assert "F9" in captured and "TAB" in captured


def test_a_subgoal_with_rows_has_them_in_place_of_goal_and_now(pygame_setup):
    """Autoplay 2.0 names its own rows (the user, 2026-12-18), a problem in
    red; AP1's subgoal, with none, keeps Goal, Now and the detail, as the
    test above."""

    from py_exodus.ui.party_panel import PartyPanel

    captured: list[str] = []

    class _FakeFont:
        def get_linesize(self):
            return 12

        def size(self, text):
            return (max(1, len(text) * 6), 12)

        def render(self, text, antialias, color):
            captured.append(text)
            return pygame.Surface(self.size(text))

    rows = [("Goal", "Higher level"), ("Problem", "Someone dead", "alarm"), ("Need", "Gold"), ("Now", "Hunting near town")]
    surf = pygame.Surface((432, 900))
    PartyPanel(font=_FakeFont()).render(surf, readied_party(), surf.get_rect(), autoplay=True,
                                        goal="Higher level. Now: hunting near a town",
                                        subgoal=SimpleNamespace(rows=rows))
    shown = captured[captured.index("Goal"):captured.index("Goal") + 8]
    assert shown == ["Goal", "Higher level", "Problem", "Someone dead", "Need", "Gold", "Now", "Hunting near town"]


@pytest.mark.parametrize("given, shown", [
    ("Buying food, 100 each", "Buying food, 100 each"), (None, "buy_food"),
])
def test_whoever_plays_may_say_the_goal(pygame_setup, asset_mgr, monkeypatch, given, shown):
    """The state machine's autoplay_goal, in their words; without one, the planner's."""
    from py_exodus.autoplay import planner
    from py_exodus.screens.overworld import OverworldScreen as Ow
    from py_exodus.state_machine import StateMachine
    from py_exodus.ui.party_panel import PartyPanel

    goals, render = [], PartyPanel.render_panes
    monkeypatch.setattr(planner, "goal_for", lambda *_: Goal.BUY_FOOD)
    monkeypatch.setattr(PartyPanel, "render_panes", lambda *a, **k: (goals.append(k["goal"]), render(*a, **k))[1])
    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    sm.set_screen(Ow(party=readied_party(), asset_mgr=asset_mgr))
    sm.autoplay_enabled = True
    assert sm.autoplay_goal is None
    sm.autoplay_goal = given
    sm.render(pygame.Surface((960, 720)))
    assert set(goals) == {shown}


@pytest.mark.parametrize("scale", [2, 3, 4])
def test_the_autoplay_box_keeps_its_size(pygame_setup, scale):
    """On or off, with a route or not, a detail or not, a long detail or
    none: the autoplay box ends at the same y, so nothing around it moves."""
    from py_exodus.ui import party_panel

    party = readied_party()
    w, h = 320 * scale, 240 * scale
    rect = pygame.Rect(176 * scale, 0, w - 176 * scale, h)
    cases = [
        (True, LONG),
        (True, Subgoal("RESTING", "In: Moon")),
        (True, Subgoal("WAITING")),
        (True, None),
        (True, Subgoal("CASTING EVOCARE", "To: Get Past the Great Earth Serpent and Beyond the Sea")),
        (True, Subgoal("SAIL TO DAWN", None, ("CAPTURE", "SAIL", "GATE", "WALK", "SAIL", "WALK", "LEVEL UP"), 5)),
        (True, SimpleNamespace(rows=[("Goal", "Higher level"), ("Problem", "Someone dying › Poisoned", "alarm"),
                                     ("Need", "Cure"), ("Now", "Paying a healer")])),
        (True, SimpleNamespace(rows=[("Goal", ""), ("Need", ""), ("Now", "")])),
        (False, LONG),
        (False, None),
    ]
    bottoms = set()
    for autoplay, sub in cases:
        for goal in ("dig_exotics", "done"):
            surf = pygame.Surface((rect.width, h))
            bottoms.add(party_panel.PartyPanel().render(
                surf, party, surf.get_rect(), autoplay=autoplay, step_interval=0.08,
                location_text="Sosaria (63,63)", goal=goal,
                sky={"trammel": 2, "felucca": 6, "wind": None}, subgoal=sub))
    assert len(bottoms) == 1, bottoms
