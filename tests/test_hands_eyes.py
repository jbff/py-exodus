"""The eyes (py_exodus/hands/eyes.py): one picture of the game, holding what a
player can tell from the screen and nothing more."""
import copy
import random

import pytest

from py_exodus.constants import Direction, Status, Transport
from py_exodus.hands.eyes import look
from py_exodus.screens.book import BookScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.final import FinalScreen
from py_exodus.screens.roster_screen import RosterScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.field_of_view import in_sight
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party

BRITISH, EXODUS, DEVIL, MOON = 1, 2, 7, 5
OPEN = ("grass", "brush", "floor")


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    return session


def town(play, map_id, x=32, y=60):
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=x, start_y=y)
    )
    return play.screen


def dungeon(play, map_id=14):
    play.sm.push_screen(DungeonScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr))
    return play.screen


def monster(tile, x, y):
    return {"name": tile.title(), "tile": tile, "tile_name": tile, "x": x, "y": y}


def named(sight, name):
    return [f for f in sight.figures if f.name == name]


def person(screen, tile, movement=None):
    return next(
        n for n in screen.game_map.npcs
        if n.tile_name == tile and movement in (None, n.movement)
    )


def behind_a(game_map, blocker):
    """(party, hidden): open ground with ``blocker`` next to it on the north,
    and the square behind that."""
    for y in range(2, game_map.height):
        for x in range(game_map.width):
            if game_map.get_tile(x, y).name in OPEN and game_map.get_tile(x, y - 1).name == blocker:
                return (x, y), (x, y - 2)
    raise AssertionError(blocker)


# --- where the party is --------------------------------------------------------


def test_on_sosaria(play):
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("surface", 0, 45, 19)
    assert (s.level, s.facing, s.waiting, s.question) == (0, None, "command", None)


def test_in_a_town_it_is_not_the_square_of_the_entrance(play):
    town(play, MOON, 30, 40)
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("town", MOON, 30, 40)
    assert (play.party.x, play.party.y) == (45, 19)


def test_in_a_dungeon_it_has_a_level_and_a_facing(play):
    state = dungeon(play).state
    state.x, state.y, state.z, state.dir = 3, 5, 2, Direction.SOUTH
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y, s.level, s.facing) == ("dungeon", 14, 3, 5, 2, "south")
    assert not s.seen and not s.figures


def test_a_fight_is_where_it_started(play):
    town(play, MOON, 30, 40)
    play.enter_combat()
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("fight", MOON, 30, 40)
    assert not s.seen and not s.figures and len(s.members) == 4


def test_no_screen_makes_it_raise(play, assets):
    assert look(StateMachine(asset_mgr=assets)).place == "other"  # the start
    for screen in (
        RosterScreen(asset_mgr=assets),
        FinalScreen(party=play.party, asset_mgr=assets),
        BookScreen(asset_mgr=assets),
    ):
        play.sm.push_screen(screen)
        s = look(play.sm)
        assert s.place == "other" and not s.seen and not s.figures
    play.sm.screen_stack.clear()
    s = look(play.sm)
    assert (s.place, s.waiting) == ("other", "closed")


def test_a_map_that_did_not_load_shows_nothing(play):
    play.screen.game_map = None
    s = look(play.sm)
    assert (s.place, s.x, s.y) == ("surface", 45, 19) and not s.seen


# --- what is waiting -----------------------------------------------------------


def test_the_open_question_by_name(play):
    town(play, MOON)
    play.press("T")
    s = look(play.sm)
    assert (s.waiting, s.question) == ("question", "talk:member")
    play.press("1")
    assert look(play.sm).question == "talk:direction"


# --- the squares in sight ------------------------------------------------------


@pytest.mark.parametrize("blocker", ["mountains", "forest"])
def test_what_is_behind_a_mountain_or_a_forest_is_not_in_sight(play, blocker):
    world = play.screen
    (px, py), hidden = behind_a(world.game_map, blocker)
    play.party.x, play.party.y = px, py
    world.creatures = [monster("orc", *hidden)]
    s = look(play.sm)
    assert s.seen[px, py - 1] == blocker
    assert hidden not in s.seen and not named(s, "orc")
    world.creatures = [monster("orc", px, py - 1)]  # in front of it, it shows
    assert [(f.x, f.y) for f in named(look(play.sm), "orc")] == [(px, py - 1)]


def test_a_person_behind_a_wall_is_not_in_sight(play):
    screen = town(play, MOON)
    (px, py), (hx, hy) = behind_a(screen.game_map, "wall")
    screen.avatar_x, screen.avatar_y = px, py
    guard = person(screen, "guard")
    screen.game_map.npcs = [guard]
    guard.x, guard.y = hx, hy
    assert not look(play.sm).figures
    guard.x, guard.y = px - 1, py
    assert named(look(play.sm), "guard")


def test_the_eyes_see_the_squares_the_drawing_draws(play):
    world = play.screen
    for x, y in ((45, 19), (10, 50), (30, 30), (20, 5)):
        play.party.x, play.party.y = x, y
        drawn = in_sight(world.game_map, x, y, play.party, world.map_creatures())
        assert set(look(play.sm).seen) == {(a % 64, b % 64) for a, b in drawn}


def test_sosaria_is_wrapped_onto_the_map(play):
    play.party.x = play.party.y = 0
    play.screen.creatures = [monster("pirate", 63, 63)]
    play.screen.game_map.set_tile(63, 63, play.asset_mgr.get_tile_by_name("water"))
    s = look(play.sm)
    assert all(0 <= x < 64 and 0 <= y < 64 for x, y in s.seen)
    assert (63, 63) in s.seen and [(f.x, f.y) for f in named(s, "pirate")] == [(63, 63)]


def test_a_town_ends_at_its_edge(play):
    town(play, MOON, 0, 0)
    assert all(0 <= x <= 5 and 0 <= y <= 5 for x, y in look(play.sm).seen)


def test_seen_cannot_be_changed(play):
    with pytest.raises(TypeError):
        look(play.sm).seen[0, 0] = "grass"


def test_a_dropped_chest_is_seen_on_its_square(play):
    play.party.dynamic_objects = [{"tile": "chest", "x": 46, "y": 19}]
    s = look(play.sm)
    assert s.seen[46, 19] == "chest" and not named(s, "chest")


def test_a_moongate_is_seen_while_it_stands_there(play):
    world = play.screen
    gate = world.game_map.moongates[0]
    play.party.x, play.party.y = (gate.x + 1) % 64, gate.y
    world.moon_phase = gate.phase * 3
    assert look(play.sm).seen[gate.x, gate.y] == "moongate"
    world.moon_phase = (gate.phase + 1) % 8 * 3
    assert look(play.sm).seen[gate.x, gate.y] != "moongate"


# --- who is in sight -----------------------------------------------------------


def test_monsters_our_own_craft_and_the_whirlpool(play):
    world = play.screen
    play.party.x, play.party.y = x, y = 45, 19
    world.creatures = [monster("orc", x + 1, y)]
    play.party.dynamic_objects = [{"tile": "horse", "x": x, "y": y + 1}]
    world.whirlpool.x, world.whirlpool.y = x - 1, y
    s = look(play.sm)
    assert {(f.name, f.hostile) for f in s.figures} == {
        ("orc", True), ("horse", False), ("whirlpool", False)
    }


def test_people_in_a_town(play):
    screen = town(play, DEVIL)
    npcs = {
        "shop": next(n for n in screen.game_map.npcs if n.vendor and n.movement == "FOLLOW_AVATAR"),
        "guard": person(screen, "guard"),
        "horse": person(screen, "horse"),
    }
    screen.game_map.npcs = list(npcs.values())
    screen.avatar_x, screen.avatar_y = 30, 30
    for i, n in enumerate(screen.game_map.npcs):
        n.x, n.y = 29 + i, 29
    figures = {f.name: f for f in look(play.sm).figures}
    assert figures["merchant"].shop and not figures["guard"].shop
    assert not any(f.hostile or f.lord_british for f in figures.values())
    npcs["guard"].movement = "ATTACK_AVATAR"
    assert named(look(play.sm), "guard")[0].hostile


def test_a_monster_that_stands_still_is_still_a_monster(play):
    screen = town(play, MOON)
    daemon = person(screen, "daemon", "FIXED")
    screen.avatar_x, screen.avatar_y = daemon.x + 1, daemon.y
    assert all(f.hostile for f in named(look(play.sm), "daemon"))
    assert named(look(play.sm), "daemon")


def test_lord_british(play):
    screen = town(play, BRITISH)
    king = person(screen, "lord_british")
    screen.avatar_x, screen.avatar_y = king.x, king.y + 1
    (f,) = [f for f in look(play.sm).figures if f.lord_british]
    assert (f.x, f.y, f.hostile) == (king.x, king.y, False)


@pytest.mark.parametrize("looks", ["floor", "grass", "chest"])
def test_the_castle_of_deaths_hidden_monsters_look_like_what_they_hide_as(play, looks):
    screen = town(play, EXODUS)
    hidden = person(screen, looks)
    screen.game_map.npcs = [hidden]
    screen.avatar_x, screen.avatar_y = hidden.x + 1, hidden.y
    s = look(play.sm)
    assert not s.figures and s.seen[hidden.x, hidden.y] == looks


# --- the party -----------------------------------------------------------------


def test_the_members_in_plain_numbers(play):
    a, b, c, d = play.party.members
    a.level, a.exp, a.hp, a.max_hp, a.gold, a.food = 1, 100, 33, 150, 77, 12
    b.level, b.exp, b.status = 1, 100, Status.DEAD
    c.level, c.exp = 5, 900  # wants the Mark of Kings
    d.level, d.exp = 2, 199
    m = look(play.sm).members
    assert (m[0].level, m[0].hp, m[0].max_hp, m[0].gold, m[0].food) == (1, 33, 150, 77, 12)
    assert [x.alive for x in m] == [True, False, True, True]
    assert [x.rising for x in m] == [True, False, False, False]
    c.marks[0] = 1
    assert look(play.sm).members[2].rising
    c.status = Status.ASHES
    assert not look(play.sm).members[2].rising


def test_craft_and_turn(play):
    assert look(play.sm).craft == "foot"
    play.party.transport = Transport.SHIP
    play.party.moves = 41
    s = look(play.sm)
    assert (s.craft, s.turn) == ("ship", 41)


def test_over_when_everyone_is_dead_or_exodus_has_fallen(play):
    assert not look(play.sm).over
    play.party.exodus_defeated = 1
    assert look(play.sm).over
    play.party.exodus_defeated = 0
    play.party.kill_all()
    assert look(play.sm).over
    play.screen.check_party_death()  # on to the title screen
    s = look(play.sm)
    assert (s.place, s.over) == ("other", True)


# --- looking is free -----------------------------------------------------------


def test_looking_changes_nothing_and_rolls_no_dice(play):
    world = play.screen
    world.creatures = [monster("orc", 46, 19)]
    for screen in (world, town(play, BRITISH), dungeon(play)):
        before = (
            random.getstate(), play.party.to_dict(), copy.deepcopy(world.creatures),
            world.whirlpool.to_dict(), len(screen.text_log.history), list(play.sm.screen_stack),
            [(n.x, n.y, n.movement) for n in getattr(getattr(screen, "game_map", None), "npcs", ())],
        )
        first = look(play.sm)
        assert look(play.sm) == first
        assert before == (
            random.getstate(), play.party.to_dict(), world.creatures,
            world.whirlpool.to_dict(), len(screen.text_log.history), list(play.sm.screen_stack),
            [(n.x, n.y, n.movement) for n in getattr(getattr(screen, "game_map", None), "npcs", ())],
        )


def test_the_picture_does_not_move_with_the_game(play):
    play.screen.creatures = [monster("orc", 46, 19)]
    s = look(play.sm)
    play.screen.creatures[0]["x"] = 47
    play.party.members[0].hp = 1
    assert named(s, "orc")[0].x == 46 and s.members[0].hp == 150
