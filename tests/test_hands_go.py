"""Going somewhere (py_exodus/hands/go.py): one key at a time, in the real
game, until the party is there or can't be."""
import random
from dataclasses import replace

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Status, Transport
from py_exodus.hands.answers import Do, Done, Failed, Press, Wait
from py_exodus.hands.chart import SIZE, Chart
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import MAPS, Figure, look
from py_exodus.hands.fire import under_fire
from py_exodus.hands.go import KEYS, NO_HEADWAY, Go, in_line
from py_exodus.hands.keyboard import press
from py_exodus.hands.known import known
from py_exodus.hands.route import find
from py_exodus.screens.town import TownScreen
from py_exodus.ui.renderer import can_move_to
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party
from tests.quest_helpers import BRITISH_GATE, GULCH_GROCER, YEW_GATE

BRITISH, BRITAIN, YEW, MOON, MONTOR, GULCH = (MAP_NAME_TO_ID[name] for name in ("BRITISH", "LCB", "YEW", "MOON", "MONTOR_E", "DEATH"))
#: Lord British's castle has a corridor two wide, columns 12 and 13, with no
#: other way from one end to the other.
SOUTH, NORTH = (12, 36), (12, 25)
#: Moon has one a single square wide on row 51, with no other way either.
WEST, EAST = (15, 51), (22, 51)


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture(scope="module")
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    session.screen.random_encounters_enabled = False
    return session


def town(play, map_id, at, people=()):
    """In a town with nobody there but ``people``, who stand where they are put."""
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=at[0], start_y=at[1])
    )
    folk = play.screen.game_map.npcs
    stay = [n for n in folk if n.tile_name in ("guard", "cleric", "merchant") and not n.vendor][: len(people)]
    assert len(stay) == len(people)
    for person, (x, y) in zip(stay, people):
        person.x, person.y, person.movement = x, y, "FIXED"
    play.screen.game_map.npcs = stay
    return stay


def put(play, at):
    """Something moves the party."""
    play.screen.avatar_x, play.screen.avatar_y = at


class Picture:
    """Who is where, as the hands keep it from look to look (known.py)."""

    def __init__(self, chart):
        self.chart, self.last, self.figures = chart, None, ()

    def of(self, sight):
        if sight.place not in MAPS:
            return sight
        self.figures = known(self.figures, self.last, sight, self.chart)
        self.last = sight
        return replace(sight, figures=self.figures)


def walk(play, go, chart, before_each=lambda turn: None, limit=400, picture=None, sees=lambda sight: None):
    """Ask and press until it ends: the end, the keys, and every square stood
    on. ``sees``: called with each picture before Go is asked."""
    keys, squares, command, picture = [], [], None, picture or Picture(chart)
    for turn in range(limit):
        before_each(turn)
        sight = picture.of(look(play.sm))
        sees(sight)
        squares.append((sight.x, sight.y))
        answer = command.step(sight) if command else Done()
        if isinstance(answer, (Done, Failed)):
            command, answer = None, go.step(sight, chart)
        if isinstance(answer, Do):
            command = Command(answer.key, answer.answers)
            answer = command.step(sight)
        if isinstance(answer, Wait):  # a shot in flight
            play.sm.update(1 / 60)
            continue
        if not isinstance(answer, Press):
            return answer, keys, squares
        keys.append(answer.key)
        press(play.sm, answer.key)
        for _ in range(60 if play.screen.is_finished else 0):
            play.sm.update(1 / 60)
    raise AssertionError(f"no end after {limit} keys: {squares[-12:]}")


# --- there ---------------------------------------------------------------------


def test_from_castle_britishs_gate_to_yews(play, full):
    play.party.x, play.party.y = BRITISH_GATE
    end, keys, squares = walk(play, Go([YEW_GATE], SOSARIA), full)
    assert end == Done() and squares[-1] == YEW_GATE
    assert len(keys) == 25 and "space" not in keys


def test_already_there(play, full):
    assert Go([(1, 1), (45, 19)], SOSARIA).step(look(play.sm), full) == Done()


def test_over_the_edge_of_sosaria(play, full):
    world = play.screen.game_map
    y = next(y for y in range(SIZE) if all(can_move_to(world, x, y) for x in (0, 63)))
    x = next(x for x in range(SIZE) if all(can_move_to(world, x, y) for y in (0, 63)))
    for start, goal, key in (
        ((0, y), (63, y), "left"), ((63, y), (0, y), "right"),
        ((x, 0), (x, 63), "up"), ((x, 63), (x, 0), "down"),
    ):
        play.party.x, play.party.y = start
        assert walk(play, Go([goal], SOSARIA), full)[:2] == (Done(), [key])


@pytest.mark.parametrize("map_id, start, goal, keys", [
    (BRITISH, (32, 61), (32, 64), ["down"] * 3),
    (BRITAIN, (2, 32), (0, 32), ["left"] * 2),
])
def test_out_of_a_town(play, full, map_id, start, goal, keys):
    town(play, map_id, start)
    assert walk(play, Go([goal], map_id), full)[:2] == (Done(), keys)
    assert look(play.sm).map_id == SOSARIA


def test_through_a_castles_gate(play, full):
    """It throws the party to some other square of the castle."""
    town(play, BRITISH, (21, 44))
    end, keys, squares = walk(play, Go([(20, 43)], BRITISH), full)
    assert end == Done() and len(keys) == 2 and squares[-1] != (20, 43)


def test_pushed_from_the_last_step_out_of_a_town_it_is_not_done(play, full):
    """Elsewhere in the same town is not out of it."""
    town(play, BRITAIN, (1, 32))
    go = Go([(0, 32)], BRITAIN)
    assert go.step(look(play.sm), full) == Press("left")
    put(play, (9, 36))
    end, keys, _ = walk(play, go, full)
    assert end == Done() and len(keys) == 13 and look(play.sm).map_id == SOSARIA


def test_round_a_moongate(play, full):
    """It would throw the party across Sosaria."""
    world = play.screen
    gate = next(g for g in world.game_map.moongates if (g.x, g.y) == (57, 46))
    world.moon_phase = gate.phase * 3
    play.party.x, play.party.y = 56, 46
    assert look(play.sm).seen[57, 46] == "moongate"
    end, keys, squares = walk(play, Go([(58, 46)], SOSARIA), full)
    assert end == Done() and len(keys) == 4 and (57, 46) not in squares


def test_into_a_moongate_that_is_the_goal(play, full):
    world = play.screen
    gate = next(g for g in world.game_map.moongates if (g.x, g.y) == (57, 46))
    world.moon_phase = gate.phase * 3
    play.party.x, play.party.y = 56, 46
    assert Go([(57, 46)], SOSARIA).step(look(play.sm), full) == Press("right")


# --- no way --------------------------------------------------------------------


def test_where_no_way_leads_it_fails_at_once(play, full, assets):
    sight = look(play.sm)
    assert Go([(30, 2)], SOSARIA).step(sight, full) == Failed("no way")
    assert Go([YEW_GATE], SOSARIA).step(sight, Chart.blank(assets)) == Failed("no way")


def test_taken_to_another_map_on_the_way_it_fails(play, full):
    go = Go([YEW_GATE], SOSARIA)
    assert isinstance(go.step(look(play.sm), full), Press)
    town(play, BRITISH, (32, 60))
    assert go.step(look(play.sm), full) == Failed("elsewhere")


# --- people --------------------------------------------------------------------


def test_round_a_person_in_a_corridor_two_wide(play, full):
    town(play, BRITISH, SOUTH, [(12, 30)])
    end, keys, squares = walk(play, Go([NORTH], BRITISH), full)
    assert end == Done() and "space" not in keys
    assert len(keys) == 13 and len(set(squares)) == len(squares)


def test_waits_in_a_corridor_one_wide_and_goes_on_when_they_move(play, full):
    person, = town(play, MOON, WEST, [(18, 51)])

    def leaves(turn):
        if turn == 6:
            person.x, person.y = 30, 40

    end, keys, _ = walk(play, Go([EAST], MOON), full, leaves)
    assert end == Done()
    assert keys == ["right"] * 2 + ["space"] * 4 + ["right"] * 5


def test_it_waits_afresh_each_time(play, full):
    """A person who goes ahead of the party, eight turns to a square: more
    waiting in all than one headway."""
    person, = town(play, MOON, WEST, [(16, 51)])

    def ambles(turn):
        person.x = 16 + turn // 8

    end, keys, _ = walk(play, Go([(20, 51)], MOON), full, ambles)
    assert end == Done() and keys.count("space") > NO_HEADWAY and keys.count("right") == 5


def waited(keys):
    """Keys pressed while it waited."""
    return keys.count("space")


def test_with_no_way_around_it_waits_until_its_headway_ends(play, full):
    """Someone who never moves: there is no other end to a wait."""
    town(play, MOON, WEST, [(18, 51)])
    end, keys, _ = walk(play, Go([EAST], MOON), full)
    assert end == Failed("no headway") and keys == ["right"] * 2 + ["space"] * NO_HEADWAY


def test_pushed_to_someone_else_it_waits_afresh(play, full):
    """From one side of a person to the other, and someone there too."""
    town(play, MOON, WEST, [(17, 51), (20, 51)])

    def push(turn):
        if turn == 6:
            put(play, (19, 51))

    end, keys, _ = walk(play, Go([EAST], MOON), full, push)
    assert end == Failed("no headway") and keys[0] == "right" and set(keys[1:]) == {"space"}


def test_someone_stands_on_the_goal(play, full):
    town(play, MOON, WEST, [EAST])
    end, keys, squares = walk(play, Go([EAST], MOON), full)
    assert end == Failed("no headway") and squares[-1] == (21, 51) and waited(keys) == NO_HEADWAY


def test_two_ways_both_held(play, full):
    town(play, BRITISH, SOUTH, [(12, 30), (13, 29)])
    end, keys, squares = walk(play, Go([(12, 20)], BRITISH), full)
    assert end == Failed("no headway") and waited(keys) == NO_HEADWAY


def test_one_in_sight_from_the_start_it_goes_around_at_once_however_long(play, full):
    """In Montor, the long way round one who stands between two squares,
    chosen at the first step: no wait."""
    town(play, MONTOR, (28, 57), [(30, 57)])
    end, keys, squares = walk(play, Go([(31, 57)], MONTOR), full)
    assert end == Done() and "space" not in keys and len(keys) > 60 and (30, 57) not in squares


def test_a_way_round_longer_than_its_headway_from_the_next_square_is_walked(play, full):
    """Met only on the next square, the same one: the way round leads away
    for longer than its headway, and is a new walk with its own (until
    2026-12-22 it was given up half way)."""
    town(play, MONTOR, (24, 57), [(30, 57)])
    end, keys, squares = walk(play, Go([(31, 57)], MONTOR), full)
    assert end == Done() and squares[-1] == (31, 57)
    assert keys[:5] == ["right"] * 5 and "space" not in keys and len(keys) > 5 + NO_HEADWAY


@pytest.mark.parametrize("map_id, start, around", [(BRITAIN, (16, 12), 10), (YEW, (15, 46), 12)])
def test_a_short_way_round_is_taken_at_once(play, full, map_id, start, around):
    x, y = start
    town(play, map_id, start, [(x + 1, y)])
    end, keys, _ = walk(play, Go([(x + 2, y)], map_id), full)
    assert end == Done() and "space" not in keys and len(keys) == around


def test_a_monster_by_its_looks_is_given_room(play, full):
    person, = town(play, BRITAIN, (6, 32), [(10, 32)])
    for turned, nearest in ((False, 1), (True, 2)):
        person.turned = turned
        put(play, (6, 32))
        end, _, squares = walk(play, Go([(14, 32)], BRITAIN), full)
        assert end == Done() and min(max(abs(x - 10), abs(y - 32)) for x, y in squares) == nearest


def test_a_horse_left_on_the_road_is_not_in_the_way(play, full):
    play.party.dynamic_objects = [{"tile": "horse", "x": 45, "y": 18}]
    end, keys, _ = walk(play, Go([BRITISH_GATE], SOSARIA), full)
    assert end == Done() and keys == ["up"]


# --- where the old autoplay got stuck -------------------------------------------


def monsters(play, *them):
    """These and no others on Sosaria, and they move, shoot and attack."""
    play.screen.random_encounters_enabled = True
    play.screen._spawn_wandering_creature = lambda: None
    play.screen.creatures[:] = [{"name": k, "tile_name": k, "tile": k, "variant": 0, "x": x, "y": y} for k, x, y in them]
    for m in play.party.members:
        m.max_hp = m.hp = 1000


def hurt(play):
    return any(m.hp < m.max_hp for m in play.party.members)


def let_run(play):
    """Shots, fights and whatever else is playing come to their end; nobody dies."""
    for _ in range(60 * 600):
        sight = look(play.sm)
        if sight.place == "fight":
            play.screen.auto_combat = True
            for m in play.party.members:
                m.hp = m.max_hp
        elif sight.waiting == "command":
            return
        play.sm.update(1 / 60)
    raise AssertionError(f"still {sight.waiting} in {sight.place}")


@pytest.mark.parametrize("start, gate, pirate", [
    ((9, 44), (7, 44), (5, 44)),  # in and out of its fire, beside the gate, until it starved
    ((12, 8), (6, 13), (12, 12)),  # to and fro on two squares for 2,500 turns
    ((27, 2), (30, 2), (32, 2)),  # held by the party's own ship, it shoots along the road
    ((45, 21), BRITISH_GATE, (48, 18)),  # it waited outside the castle until it starved
])
def test_a_pirate_by_the_road_does_not_stop_the_trip(play, full, start, gate, pirate):
    """A shot's reach is a cost, not a wall: the party takes the cheapest way,
    through the reach where that is it, and gets there without a turn passed
    (user redesign 2026-12-18), however the pirate moves."""
    monsters(play, ("pirate", *pirate))
    play.party.dynamic_objects = [{"tile": "frigate", "x": 31, "y": 2}]
    play.party.x, play.party.y = start
    end, taken, _ = walk(play, Go([gate], SOSARIA), full, lambda turn: let_run(play))
    assert end == Done() and taken and "space" not in taken


@pytest.mark.parametrize("x", [8, 9])
@pytest.mark.parametrize("seed", range(3))
def test_a_pirate_that_follows_from_way_to_way_does_not_make_it_pace(play, full, x, seed):
    """Two ways to the castle, one past each side of the pirate, who steps
    into line with either: from the one the other always looked cheaper, and
    the party went to and fro on two squares for 830 turns, till all were
    dead of hunger (discovery seed 6, 2026-12-22)."""
    monsters(play, ("pirate", x, 3))
    random.seed(seed)
    play.party.x, play.party.y = x, 7
    for m in play.party.members:
        m.hp = 300
    end, keys, squares = walk(play, Go([BRITISH_GATE], SOSARIA), full, lambda turn: let_run(play))
    assert end == Done() and "space" not in keys
    assert max(map(squares.count, squares)) <= 3  # it may turn back once, and a fight's end is a look more


def comes_into_sight(play, chart, start, goal, pirate):
    """A trip that has chosen its route with nobody in sight, and then a
    pirate: the trip, its route till then, and what the pirate can hit."""
    play.party.x, play.party.y = start
    go = Go([goal], SOSARIA)
    go.step(look(play.sm), chart)
    chosen = go._route
    monsters(play, ("pirate", *pirate))
    return go, chosen, under_fire(look(play.sm), chart)


@pytest.mark.parametrize("start, goal, pirate", [
    ((41, 38), (48, 40), (42, 41)),
    ((13, 19), (19, 19), (14, 16)),
    ((44, 20), (44, 14), (48, 19)),
])
def test_a_route_a_shot_can_now_reach_is_priced_again(play, full, start, goal, pirate):
    """Chosen with no pirate in sight; the way round costs less than the shots."""
    go, chosen, fire = comes_into_sight(play, full, start, goal, pirate)
    assert fire & set(chosen)
    go._fewest, go._since = 1, -NO_HEADWAY  # as after a long walk that had all but arrived
    assert isinstance(go.step(look(play.sm), full), Press)
    assert not fire & set(go._route) and len(go._route) > len(chosen)
    assert go._fewest == len(go._route)  # a new walk, with its own headway
    end, keys, squares = walk(play, go, full, lambda turn: let_run(play))
    assert end == Done() and "space" not in keys and not returns(squares)


@pytest.mark.parametrize("start, goal", [((25, 55), (26, 25)), ((28, 54), (24, 55))])
def test_a_forest_that_may_hide_a_pirate_costs_the_same_in_sight_and_out(play, full, start, goal):
    """Seed 2 at level 6 (2026-12-20): the squares behind the forests at the
    south counted only while they were in sight, so each step made the other
    way look cheaper, and the party went to and fro till it starved."""
    play.party.x, play.party.y = start
    end, keys, squares = walk(play, Go([goal], SOSARIA), full, lambda turn: let_run(play))
    assert end == Done() and not returns(squares)


def test_a_square_in_a_shooters_reach_costs_the_same_in_sight_and_out(play, full):
    """Discovery seed 1 (2026-12-23): two pirates held on the river, a ship
    beside them. The square past the ship was in their reach, and counted
    only from where the party saw it: a step on the way round looked dearer,
    a step back cheaper, for 640 turns."""
    monsters(play, ("pirate", 15, 10), ("pirate", 16, 10))
    reach = []
    for play.party.x, play.party.y in ((11, 11), (12, 11)):
        reach.append(under_fire(look(play.sm), full))
    assert (17, 10) in reach[0] and reach[0] == reach[1]


def test_a_monster_at_its_side_does_not_turn_it_from_a_lane_the_map_marks(play, full):
    """Seed 126 at level 6 (2026-12-21): the lane ahead lies behind forests
    that may hide a pirate, as the map always said, so the way was priced
    again at every look, and a wizard beside the party turned it back nine
    turns running. No shooter was about."""
    play.party.x, play.party.y = 38, 37
    go = Go([(49, 34)], SOSARIA)
    go.step(look(play.sm), full)
    chosen, (x, y) = go._route, go._route[0]
    assert not under_fire(look(play.sm), full).isdisjoint(chosen)
    play.party.x, play.party.y = x, y
    ahead = chosen[1]
    for beside in ((ahead[0], ahead[1] - 1), (ahead[0], ahead[1] + 1)):
        monsters(play, ("wizard", *beside))
        go.step(look(play.sm), full)
        assert go._route == chosen[1:]


def test_under_fire_it_keeps_its_route_when_no_other_is_cheaper(play, full):
    """A strip of shore: no way but through the reach."""
    go, chosen, fire = comes_into_sight(play, full, (44, 37), (48, 37), (52, 38))
    go._since = here = look(play.sm).turn - NO_HEADWAY + 1
    assert fire & set(chosen) and isinstance(go.step(look(play.sm), full), Press)
    assert go._route == chosen and go._since == here  # and no new headway


def test_under_fire_it_does_not_change_to_a_route_just_as_good(play, full, monkeypatch):
    """Every way in reach alike: the other way round the same square costs the same."""
    play.party.x, play.party.y = 45, 22
    go = Go([(46, 23)], SOSARIA)
    go.step(look(play.sm), full)
    chosen, other = go._route, ((45, 23), (46, 23))
    if chosen == other:
        other = ((46, 22), (46, 23))
    sight = look(play.sm)
    monkeypatch.setattr("py_exodus.hands.go.under_fire", lambda *a: frozenset(sight.seen))
    for route in (chosen, other):
        go._route = route
        go.step(sight, full)
        assert go._route == route


def test_a_dragon_that_follows_does_not_turn_it_back(play, full):
    monsters(play, ("dragon", 45, 33))
    play.party.x, play.party.y = 45, 30
    end, keys, _ = walk(play, Go([BRITISH_GATE], SOSARIA), full, lambda turn: let_run(play))
    assert end == Done() and len(keys) == 12 and hurt(play)


@pytest.mark.parametrize("monster", ["pirate", "squid", "serpent"])
def test_a_sea_monster_beside_a_narrow_shore_does_not_shut_it(play, full, monster):
    """The old one passed up to 2,500 turns next to one. It is one square wide
    here, and a pirate's shots reach all of it."""
    monsters(play, (monster, 52, 38))
    play.party.x, play.party.y = 53, 41
    end, keys, _ = walk(play, Go([(53, 37)], SOSARIA), full, lambda turn: let_run(play))
    assert end == Done() and keys == ["up"] * 4  # through the pirate's reach: no other way


@pytest.mark.parametrize("shooter", [[("pirate", 52, 38)], []])  # none: the map says one may lie unseen
def test_in_a_shots_reach_it_attacks_the_monster_in_the_only_lane(play, full, shooter):
    """The way out of a dungeon (discovery seeds 4, 5 and 7, 2026-12-22): it
    failed, and so did every errand after it on that square."""
    monsters(play, *shooter, ("orc", 47, 37))
    play.party.x, play.party.y = 48, 37
    sight = look(play.sm)
    assert (48, 37) in under_fire(sight, full)
    assert Go([(44, 37)], SOSARIA).step(sight, full) == Do("a", (("attack:direction", "left"),))


def test_out_of_a_shots_reach_it_waits_for_the_monster_in_the_only_lane(play, full, monkeypatch):
    monkeypatch.setattr("py_exodus.hands.go.under_fire", lambda *a: frozenset())
    monsters(play, ("orc", 47, 37))
    play.party.x, play.party.y = 48, 37
    assert Go([(44, 37)], SOSARIA).step(look(play.sm), full) == Press("space")


def test_off_sosaria_whoever_is_in_the_only_way_under_fire_is_not_attacked(play, full, monkeypatch):
    monkeypatch.setattr("py_exodus.hands.go.under_fire", lambda *a: frozenset({SOUTH}))
    town(play, BRITISH, SOUTH, [(12, 35), (13, 35)])
    assert Go([NORTH], BRITISH).step(look(play.sm), full) == Failed("in the way")


def test_in_a_shots_reach_it_goes_around_someone_in_the_way(play, full):
    monsters(play, ("pirate", 48, 18), ("orc", 45, 20))
    play.party.x, play.party.y = 45, 21
    sight = look(play.sm)
    assert (45, 21) in under_fire(sight, full)
    answer = Go([BRITISH_GATE], SOSARIA).step(sight, full)
    assert isinstance(answer, Press) and answer.key in KEYS.values()


def test_round_a_few_people_one_after_another(play, full):
    """Three in the corridor two wide: around each, and its headway holds."""
    town(play, BRITISH, SOUTH, [(12, 33), (13, 30), (12, 27)])
    end, keys, _ = walk(play, Go([NORTH], BRITISH), full)
    assert end == Done() and "space" not in keys


def test_a_moongate_that_opens_underfoot(play, full):
    """Nothing showed it: the party is thrown across Sosaria, and the trip says so."""
    play.party.moon_phase, play.party.moon_turns = 2, 3
    play.party.x, play.party.y = 57, 45
    assert look(play.sm).seen[57, 46] != "moongate"
    end, keys, squares = walk(play, Go([(57, 47)], SOSARIA), full)
    assert end == Failed("no way") and keys == ["down"] and squares[-1] == (36, 58)


def test_a_step_the_game_refuses_is_not_tried_for_ever(play, full, monkeypatch):
    monkeypatch.setattr("py_exodus.screens.overworld.can_move_to", lambda *a, **k: False)
    end, keys, _ = walk(play, Go([BRITISH_GATE], SOSARIA), full)
    assert end == Failed("no headway") and keys == ["up"] * NO_HEADWAY


@pytest.mark.parametrize("map_id, start, goal", [
    (6, (1, 32), (33, 21)),  # the guild behind the crowded pub
    (12, (1, 32), (25, 49)),  # the grocer, four thieves across the only row
])
@pytest.mark.parametrize("seed", range(3))
def test_through_a_crowd_that_moves(play, full, map_id, start, goal, seed):
    random.seed(seed)
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=start[0], start_y=start[1])
    )
    assert len(play.screen.game_map.npcs) > 20
    end, _, _ = walk(play, Go([goal], map_id), full, lambda turn: let_run(play))
    assert end == Done()


# --- never to and fro ----------------------------------------------------------


A_FEW = 8  # turns: what "soon again" means to the eye watching it


def returns(squares, within=A_FEW):
    """Squares left and stood on again within a few turns."""
    return [
        at for i, at in enumerate(squares)
        if at in squares[max(0, i - within):i] and at != squares[i - 1]
    ]


def test_two_people_changing_places_do_not_make_it_dance(play, full):
    one, other = town(play, BRITISH, SOUTH, [(12, 35), (13, 34)])

    def swap(turn):
        """Between them they hold both lanes, until they leave."""
        if turn < 7:
            (one.x, one.y), (other.x, other.y) = ((12, 35), (13, 34)) if turn % 2 else ((13, 34), (12, 35))
        else:
            one.x, other.x = 40, 41

    end, keys, squares = walk(play, Go([NORTH], BRITISH), full, swap)
    assert end == Done() and keys == ["space"] * 7 + ["up"] * 11 and not returns(squares)


@pytest.mark.parametrize("goal", [NORTH, (13, 25)])
@pytest.mark.parametrize("beat", [1, 2, 3])
def test_people_crossing_a_corridor_hold_it_up_no_longer_than_its_headway(play, full, goal, beat):
    """It may step to and fro as they cross: each time the cheaper way."""
    one, other = town(play, BRITISH, SOUTH, [(12, 33), (13, 33)])
    other.y = 31

    def cross(turn):
        if (turn // beat) % 2:
            one.x, other.x = 13, 12
        else:
            one.x, other.x = 12, 13
        for person in (one, other):  # nobody steps onto the party
            if (person.x, person.y) == (play.screen.avatar_x, play.screen.avatar_y):
                person.x = 25 - person.x

    end, keys, _ = walk(play, Go([goal], BRITISH), full, cross)
    assert end in (Done(), Failed("no headway")) and len(keys) < 2 * NO_HEADWAY


def test_one_who_always_steps_before_the_party_is_given_up_on(play, full):
    person, = town(play, BRITISH, SOUTH, [(12, 35)])

    def shadow(turn):
        person.x, person.y = play.screen.avatar_x, play.screen.avatar_y - 1

    end, keys, _ = walk(play, Go([NORTH], BRITISH), full, shadow)
    assert end == Failed("no headway") and NO_HEADWAY <= len(keys) <= 2 * NO_HEADWAY


def test_it_keeps_to_one_of_two_equal_ways(play, full):
    """Someone in sight, but not on the next square, changes nothing."""
    town(play, BRITAIN, (2, 31), [(40, 40)])
    end, _, plain = walk(play, Go([(12, 33)], BRITAIN), full)
    assert end == Done()
    person, = play.screen.game_map.npcs
    put(play, (2, 31))

    def flits(turn):
        near = [(x, y) for x in range(4, 14) for y in (30, 34)]
        person.x, person.y = near[turn % len(near)]

    assert walk(play, Go([(12, 33)], BRITAIN), full, flits)[2] == plain


# --- a goal that moves -----------------------------------------------------------


def test_the_route_is_kept_while_it_ends_at_a_goal(play, full):
    """Of two ways as good as each other, the first one chosen."""
    town(play, BRITAIN, (2, 32))
    go = Go([(12, 32)], BRITAIN)
    go.step(look(play.sm), full)
    route = go._route
    go.goals = [(12, 32), (2, 31)]  # a nearer one, but it has set out
    go.step(look(play.sm), full)
    assert go._route == route
    go.goals = [(2, 31)]
    assert walk(play, go, full)[:2] == (Done(), ["up"])


def test_a_goal_now_here_now_there_is_given_up_on(play, full):
    town(play, BRITAIN, (6, 32))
    go = Go([(12, 32)], BRITAIN)

    def moves(turn):
        go.goals = [(2, 32)] if turn % 2 else [(12, 32)]

    end, keys, _ = walk(play, go, full, moves)
    assert end == Failed("no headway") and keys == ["right", "left"] * (NO_HEADWAY // 2) + ["right"]


# --- pushed ----------------------------------------------------------------------


def test_pushed_off_its_route_it_goes_on_from_there(play, full):
    town(play, BRITAIN, (2, 32))

    def push(turn):
        if turn == 4:
            put(play, (9, 36))

    end, keys, _ = walk(play, Go([(12, 32)], BRITAIN), full, push)
    assert end == Done() and len(keys) == 4 + 7 and "space" not in keys


def test_pushed_back_each_turn_it_fails_after_thirty(play, full):
    town(play, BRITAIN, (2, 32))
    end, keys, _ = walk(play, Go([(12, 32)], BRITAIN), full, lambda turn: put(play, (2, 32)))
    assert end == Failed("no headway") and keys == ["right"] * NO_HEADWAY


def test_the_same_game_gives_the_same_keys(play, full, assets):
    runs = []
    for _ in range(2):
        random.seed(5)
        session = PlaySession(assets).start(party=_build_test_party())
        session.sm.push_screen(TownScreen(
            party=session.party, map_id=BRITAIN, asset_mgr=assets, start_x=1, start_y=32))
        runs.append(walk(session, Go([(48, 48)], BRITAIN), full))
    assert runs[0] == runs[1] and runs[0][0] == Done()


# --- meeting someone ----------------------------------------------------------------


def test_waits_at_the_goal_for_someone_but_not_for_ever(play, full):
    town(play, BRITAIN, (2, 32))
    go = Go([(4, 32)], BRITAIN)
    go.meet = True
    end, keys, _ = walk(play, go, full)
    assert end == Failed("not there") and keys == ["right"] * 2 + ["space"] * NO_HEADWAY


def test_pushed_off_while_it_waits_it_comes_back(play, full):
    """That gives it no new patience."""
    town(play, BRITAIN, (4, 32))

    def push(turn):
        if turn == 5:
            put(play, (6, 32))

    go = Go([(4, 32)], BRITAIN)
    go.meet = True
    end, keys, _ = walk(play, go, full, push)
    assert end == Failed("not there") and keys.count("left") == 2 and len(keys) == NO_HEADWAY


# --- locked doors ------------------------------------------------------------------

#: Death Gulch's way in, its one door that nothing leads around, and a way
#: in to its grocer. Another door, at (12, 32), only makes the way shorter.
GATE, DOOR, GROCER = (1, 32), (33, 32), (GULCH_GROCER.x, GULCH_GROCER.y)
BEFORE, BEHIND = (32, 32), (34, 32)


def keyring(play, *keys):
    for m, n in zip(play.party.members, keys):
        m.character.keys = n


def carried(play):
    return [m.keys for m in play.party.members]


def walk_on(play, goal, chart, before_each=lambda turn: None, map_id=GULCH):
    """As ``walk``, and the chart learns what comes in sight."""
    def note(turn):
        before_each(turn)
        chart.note(look(play.sm))

    return walk(play, Go([goal], map_id), chart, note)


@pytest.mark.parametrize("craft", ["foot", "horse"])
def test_through_two_locked_doors(play, assets, craft):
    """In Lord British's castle, both from the east."""
    town(play, BRITISH, (30, 18))
    play.party.transport = Transport(craft)
    keyring(play, 0, 1, 1, 0)
    end, keys, squares = walk_on(play, (24, 9), Chart.full(assets), map_id=BRITISH)
    assert end == Done() and {(28, 18), (25, 9)} < set(squares) and carried(play) == [0] * 4
    assert keys[:5] == ["left", "u", "2", "left", "left"] and keys.count("u") == 2 and keys[-5:-2] == ["u", "3", "left"]


def test_no_key_is_spent_on_a_way_with_more_doors_than_keys(play, full):
    """The same two doors."""
    town(play, BRITISH, (30, 18))
    keyring(play, 0, 1, 0, 0)
    assert walk(play, Go([(24, 9)], BRITISH), full)[:2] == (Failed("no way"), [])
    assert carried(play) == [0, 1, 0, 0]


def test_only_the_door_that_nothing_leads_around_costs_a_key(play, assets):
    """138 steps with one key, where they could be 118 with two."""
    town(play, GULCH, GATE)
    keyring(play, 2, 0, 0, 0)
    end, keys, squares = walk_on(play, GROCER, Chart.full(assets))
    assert end == Done() and squares[-1] == GROCER and DOOR in squares and (12, 32) not in squares
    assert carried(play) == [1, 0, 0, 0] and len(keys) == 138 + 3


def test_the_dead_have_keys_too(play, assets):
    town(play, GULCH, BEFORE)
    keyring(play, 0, 0, 2, 0)
    play.party.members[2].character.status = Status.DEAD
    end, keys, _ = walk_on(play, BEHIND, Chart.full(assets))
    assert end == Done() and keys == ["u", "3", "right"] + ["right"] * 2 and carried(play) == [0, 0, 1, 0]


def test_without_a_key_it_fails_at_once(play, full):
    town(play, GULCH, GATE)
    keyring(play, 0, 0, 0, 0)
    assert walk(play, Go([GROCER], GULCH), full)[:2] == (Failed("no way"), [])


def test_a_free_way_is_taken_though_it_is_longer(play, full):
    """Death Gulch's smith, 35 steps away through a door."""
    town(play, GULCH, GATE)
    keyring(play, 2, 0, 0, 0)
    end, keys, _ = walk(play, Go([(16, 52)], GULCH), full)
    assert end == Done() and len(keys) == 39 and carried(play) == [2, 0, 0, 0]


@pytest.mark.parametrize("goal", [(16, 52), BEHIND])  # one without a door, and one past the other door
def test_a_crowd_costs_no_key(play, full, goal):
    """Someone stands where only a door leads around them."""
    free = find(full, GULCH, GATE, [BEFORE]).squares
    narrow = next(at for at in free if not find(full, GULCH, GATE, [BEFORE], blocked={at}))
    town(play, GULCH, GATE, [narrow])
    keyring(play, 2, 0, 0, 0)
    end, _, _ = walk(play, Go([goal], GULCH), full)
    assert end == Failed("no headway") and carried(play) == [2, 0, 0, 0]


def test_round_a_person_on_the_way_to_a_door(play, assets):
    town(play, GULCH, (22, 32), [(26, 32)])
    keyring(play, 1, 0, 0, 0)
    end, keys, _ = walk_on(play, BEHIND, Chart.full(assets))
    assert end == Done() and "space" not in keys and len(keys) == 12 + 2 + 3


def test_the_last_key_is_stolen_at_the_door(play, full):
    town(play, GULCH, (30, 32))
    keyring(play, 2, 0, 0, 0)

    def steal(turn):
        if turn == 2:
            keyring(play, 0, 0, 0, 0)

    end, keys, _ = walk(play, Go([GROCER], GULCH), full, steal)
    assert end == Failed("no way") and keys == ["right"] * 2


def test_a_door_that_never_opens_is_not_tried_for_ever(play, full):
    """The key is gone between the two questions, again and again."""
    town(play, GULCH, BEFORE)

    def steal(_):
        keyring(play, int(look(play.sm).question != "unlock:direction"), 0, 0, 0)

    end, keys, _ = walk(play, Go([GROCER], GULCH), full, steal)
    assert end == Failed("no headway") and keys == ["u", "1", "right"] * NO_HEADWAY


def test_a_free_way_learned_on_the_way_to_the_door_is_taken(play, assets):
    """A gap in the wall beside it, seen from nearer."""
    town(play, GULCH, (26, 32))
    keyring(play, 1, 0, 0, 0)
    play.screen.game_map.set_tile(33, 31, play.asset_mgr.get_tile_by_name("grass"))
    end, keys, _ = walk_on(play, BEHIND, Chart.full(assets))
    assert end == Done() and "u" not in keys and len(keys) == 10 and carried(play) == [1, 0, 0, 0]


def test_a_party_that_knows_little_opens_a_door_if_it_knows_what_is_beyond(play, assets):
    """In discovery: at first the streets on this side of the door, then also
    what can be seen over it."""
    chart = Chart.blank(assets)
    chart.enter(GULCH)
    town(play, GULCH, BEFORE)
    keyring(play, 1, 0, 0, 0)
    assert chart.tile(GULCH, *DOOR) == "locked_door"
    assert walk(play, Go([BEHIND], GULCH), chart)[:2] == (Failed("no way"), [])
    end, keys, _ = walk_on(play, BEHIND, chart)
    assert end == Done() and keys == ["u", "1", "right"] + ["right"] * 2


# --- strolling over a map that wraps ------------------------------------------------


def test_a_stroll_over_a_map_that_wraps_ends(full):
    walked = full.walks(SOSARIA, {(45, 19)})
    assert {BRITISH_GATE, YEW_GATE} <= walked and (30, 2) not in walked
    assert all(0 <= x < SIZE and 0 <= y < SIZE and full.open_to(SOSARIA, x, y, Transport.FOOT) for x, y in walked)


# --- another goal --------------------------------------------------------------


def test_to_another_goal_is_a_new_walk_once(play, full):
    """Someone stands on the near goal as the party comes up to it: the far
    one was a goal all along, and the way there has its own headway, though it
    is longer than the party may go without any. Each goal gives it once."""
    near, far = (12, 30), (24, 20)
    guard = town(play, BRITISH, SOUTH, [NORTH])[0]
    assert len(find(full, BRITISH, near, {far}, craft=Transport.FOOT).squares) > NO_HEADWAY

    def stands(turn):
        if look(play.sm).y == near[1] + 1:
            guard.x, guard.y = near

    go = Go([near, far], BRITISH)
    end, keys, squares = walk(play, go, full, stands)
    assert end == Done() and squares[-1] == far and (near[0], near[1] + 1) in squares
    assert [way[0] for way in go._ways] == [near, far]


@pytest.mark.parametrize("both", [False, True])
def test_the_way_round_someone_to_the_same_goal_is_a_new_walk_once(play, full, both):
    """In the castle's meadow 107 steps are left when someone stands on the
    next square, and the way round is 141: a new walk, once for that square.
    With somebody who shuts the way round too, as soon as it is taken, and
    then the first again, the party doesn't pace between them for ever."""
    lane, goal, back = (43, 63), (39, 1), (40, 63)
    guard = town(play, BRITISH, (39, 63), [(0, 0)])[0]

    def stands(turn):
        x = look(play.sm).x
        if (x, look(play.sm).y) == (42, 63):
            guard.x, guard.y = lane
        elif both and guard.x == lane[0] and x == 41:
            guard.x, guard.y = back

    end, keys, squares = walk(play, Go([goal], BRITISH), full, stands)
    assert (42, 63) in squares
    assert end == (Failed("no headway") if both else Done())


def test_the_cannon_is_aimed_only_at_whom_the_party_may_fight(play):
    """On Ambrosia at pirates alone (fire.foes); on Sosaria at any monster."""
    sight = look(play.sm)
    for name, map_id, key in (("dragon", SOSARIA, "right"), ("dragon", SOSARIA + 13, ""), ("pirate", SOSARIA + 13, "right")):
        there = replace(sight, map_id=map_id, figures=(Figure(name, sight.x + 2, sight.y, hostile=True),))
        assert in_line(there) == key
