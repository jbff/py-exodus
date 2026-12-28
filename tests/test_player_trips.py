"""What a trip below ground may cost the party (py_exodus/player/trips.py):
the risk rule over the hands' own way, from the levels in the head. Every
picture is the real game's."""
import math
from dataclasses import replace
from functools import partial

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, START, Status
from py_exodus.entities import risk
from py_exodus.entities.character import max_hp_at
from py_exodus.hands import below, gates, look_round
from py_exodus.hands.chart import Chart
from py_exodus.hands.answers import Done
from py_exodus.hands.eyes import Figure, look
from py_exodus.hands.go import Go
from py_exodus.hands.levels import DANGERS, Levels
from py_exodus.player import trips as trips_module
from py_exodus.player.trips import NO_WAY, Trips
from py_exodus.player.view import view
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import UNSEEN, Book
from py_exodus.quest.fill import everything
from py_exodus.quest.planner import Planner
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import Spot, no_trips
from py_exodus.world import moons
from py_exodus.world.chests import bomb_hits
from py_exodus.world.dungeon import GREMLINS_TAKE, NO_STEP, fight_odds
from py_exodus.world.map import DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import BRITAIN_GATE, PERINIAN_ROD, YEW_GATE
from tests.test_hands_below import play  # noqa: F401 (a fixture)
from tests.test_hands_eyes import DARDIN, PERINIAN, TIME
from tests.test_hands_eyes import below as underground

CORRIDOR = 15  # the dungeon with the longest row of gremlins
MINE = MAP_NAME_TO_ID["MINE"]
ROD = PERINIAN_ROD  # a rod of Kings on Perinian's level 1
DEEP_ROD = Spot(DARDIN, 3, 3, 7)  # one on the bottom of Dardin's Pit, past twelve traps
BEHIND_GREMLINS = (12, 4, 1)  # a chest square of the Dungeon of Time's level 2: gremlins on every way out
SHUT_ROD = Spot(MINE, 3, 5, 2)  # one of the Mines, walled in


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture(scope="module")
def t():
    return tree.load()


@pytest.fixture
def chart(assets):
    return Chart.full(assets)


def door(chart, dungeon):
    return Spot(SOSARIA, *chart.ways_in(dungeon)[0])


def hurt(play, hp):
    for member in play.party.members:
        member.hp = hp
    sight = look(play.sm)
    return sight, [m.hp for m in sight.living.values()], sight.members[0].disarm


def test_the_way_to_perinians_rod_crosses_nothing(play, chart, t):
    """The Mark of Kings' trip of stage 4: no trap, no gremlins, however hurt."""
    sight, _, _ = hurt(play, 1)
    assert sight.place == "surface" and Trips(chart, t).toll(sight, "touch_kings", ROD) == 0


def test_a_short_raid_is_priced_by_what_its_ways_cross(play, chart, t):
    """Dardin's Pit, the top three levels: the ways to its chests cross one
    trap, on level 2, and one square of gremlins. A fit party pays the
    gremlins' food; one the bomb could kill pays for that too."""
    trips = Trips(chart, t)
    sight, hps, disarm = hurt(play, max(bomb_hits(1)) + 1)
    assert trips.toll(sight, "raid_short", door(chart, DARDIN)) == risk.crossing(hps, disarm, [], 1, 4) > 0
    sight, hps, disarm = hurt(play, 20)
    toll = trips.toll(sight, "raid_short", door(chart, DARDIN))
    assert toll == risk.crossing(hps, disarm, [1], 1, 4) > risk.crossing(hps, disarm, [], 1, 4)
    # Perinian's five chests within its top three levels: nothing on the way.
    assert trips.toll(sight, "raid_short", door(chart, PERINIAN)) == 0


def test_a_raid_to_the_bottom_crosses_more(play, chart, t):
    sight, hps, disarm = hurt(play, 60)
    trips = Trips(chart, t)
    short, deep = (trips.toll(sight, way, door(chart, PERINIAN)) for way in ("raid_short", "raid"))
    assert short == 0 and deep == risk.crossing(hps, disarm, [6] * 8 + [7] * 4, 4, 4) > 0


def test_a_visit_with_no_chest_it_can_walk_to_is_no_way(play, chart, t):
    """The Dungeon of Time has no chest on its first level: a raid of one
    level has nothing to walk to there, and of three it has. Read from the
    levels, whatever the dungeon is called."""
    sight = look(play.sm)
    shallow = replace(t, ways={**t.ways, "raid_short": replace(t.ways["raid_short"], depth=1)})
    assert Trips(chart, shallow).toll(sight, "raid_short", door(chart, PERINIAN)) == 0
    assert Trips(chart, t).toll(sight, "raid_short", door(chart, TIME)) == NO_WAY == math.inf  # on an isle
    play.party.x, play.party.y = 58, 31  # there, by moongate
    sight = look(play.sm)
    assert Trips(chart, shallow).toll(sight, "raid_short", door(chart, TIME)) == NO_WAY
    assert Trips(chart, t).toll(sight, "raid_short", door(chart, TIME)) < NO_WAY


def test_a_visit_with_nothing_left_is_priced_as_the_walk_out(play, chart, t):
    """In the middle of a visit, with nothing left to walk to, the trip is
    the way out from where the party stands, as ``leave`` would walk it:
    from the ladder it crosses nothing; from behind the gremlins of the
    Dungeon of Time's level 2 it crosses them."""
    shallow = replace(t, ways={**t.ways, "raid_short": replace(t.ways["raid_short"], depth=1)})
    state = underground(play, TIME).state
    inside = look(play.sm)
    assert inside.place == "dungeon" and Trips(chart, shallow).toll(inside, "raid_short", door(chart, TIME)) == 0
    assert Trips(chart, shallow).toll(inside, "raid_short", door(chart, PERINIAN)) == NO_WAY  # none off the isle
    state.x, state.y, state.z = BEHIND_GREMLINS
    play.party.dungeon_level = state.z
    behind, hps, disarm = hurt(play, 100)
    out = below.find(chart.levels, TIME, (*BEHIND_GREMLINS, behind.facing), below.way_out(chart.levels, TIME), behind.members)
    assert [chart.levels.tile(TIME, z, x, y) for x, y, z, _ in out.squares].count(DungeonTile.GREMLINS) == 1
    assert Trips(chart, shallow).toll(behind, "raid_short", door(chart, TIME)) == risk.crossing(hps, disarm, [], 1, 4) > 0
    # With no way out known either, it is no way.
    blind = Chart.full(play.asset_mgr)
    for x, y in blind.levels.way_out(TIME):
        blind.levels._learn((TIME, 0, x, y), DungeonTile.NOTHING)
    assert Trips(blind, shallow).toll(behind, "raid_short", door(chart, TIME)) == NO_WAY


def test_a_rod_with_no_way_to_it_is_no_way(play, chart, t):
    assert chart.levels.tile(SHUT_ROD.map_id, SHUT_ROD.z, SHUT_ROD.x, SHUT_ROD.y) == DungeonTile.MARK_KINGS
    assert Trips(chart, t).toll(look(play.sm), "touch_kings", SHUT_ROD) == NO_WAY


def test_nothing_is_known_against_a_dungeon_never_seen(play, assets, chart, t):
    """Discovery: with no level in the head there is nothing to weigh. But no
    chest is known there to raid for: such raids were over after one turn, up
    to seven in a row (the tournament; the user, 2026-12-27)."""
    blank, sight = Trips(Chart.blank(assets), t), look(play.sm)
    assert blank.toll(sight, "explore_dungeon", door(chart, DARDIN)) == 0
    assert blank.toll(sight, "touch_kings", DEEP_ROD) == 0
    assert blank.toll(sight, "raid_short", door(chart, DARDIN)) == NO_WAY
    assert blank.toll(sight, "raid", door(chart, DARDIN)) == NO_WAY


def test_a_chest_seen_with_a_way_to_it_opens_the_raid(play, assets, chart, t):
    seen = Chart.full(assets)
    seen.levels = Levels.from_dict({"tiles": [[PERINIAN, 0, 1, 1, "LADDER_UP"], [PERINIAN, 0, 2, 1, "CHEST"]],
                                    "plans": [], "words": []}, assets)  # fmt: skip
    assert Trips(seen, t).toll(look(play.sm), "raid_short", door(chart, PERINIAN)) < NO_WAY


def test_only_trips_below_ground_are_priced(play, chart, t):
    sight, book = look(play.sm), everything()
    trips = Trips(chart, t)
    assert trips.toll(sight, "hunt", book.spots("ground")[0]) == 0
    assert trips.toll(sight, "grocer", book.spots("grocer")[0]) == 0
    assert trips.toll(sight, "rest", None) == 0
    assert trips.toll(sight, "hunt", door(chart, DARDIN)) == 0  # a walk to a door is not a visit
    assert no_trips("raid", door(chart, DARDIN)) == 0  # what a view has when nobody prices trips


def test_inside_the_trip_starts_where_the_party_stands(play, chart, t):
    """From Sosaria the way to the rod at the bottom of Dardin's Pit crosses
    twelve traps of level 8; standing on it, none."""
    sight, hps, disarm = hurt(play, 60)
    outside = Trips(chart, t).toll(sight, "touch_kings", DEEP_ROD)
    assert outside == risk.crossing(hps, disarm, [7] * 12, 0, 4) > 0
    state = underground(play, DARDIN).state
    state.x, state.y, state.z = DEEP_ROD.x, DEEP_ROD.y, DEEP_ROD.z
    play.party.dungeon_level = state.z
    sight = look(play.sm)
    assert (sight.place, sight.map_id, sight.level) == ("dungeon", DARDIN, DEEP_ROD.z)
    assert Trips(chart, t).toll(sight, "touch_kings", DEEP_ROD) == 0
    assert Trips(chart, t).toll(sight, "touch_kings", ROD) == 0  # another dungeon's: from its door


def test_a_dungeon_is_walked_over_once_until_it_is_known_better(play, chart, t, monkeypatch):
    """Asked at every look: the ways from a dungeon's door are worked out
    anew only when the levels are known better, or another party walks."""
    walked, real = [], trips_module.Crossed
    monkeypatch.setattr(trips_module, "Crossed", lambda *a: walked.append(a[1:3]) or real(*a))
    trips, at = Trips(chart, t), door(chart, DARDIN)
    first = trips.toll(look(play.sm), "raid_short", at)
    for _ in range(3):
        assert trips.toll(look(play.sm), "raid_short", at) == first
    assert len(walked) == 1
    trips.toll(look(play.sm), "raid", at)  # another depth: another walk
    trips.toll(look(play.sm), "raid_short", door(chart, PERINIAN))
    assert len(walked) == 3
    underground(play)  # at (1, 1) of Perinian, facing east
    chart.note(replace(look(play.sm), said=(NO_STEP,)), "up")  # a wall where the map had floor
    play.sm.pop_screen()
    trips.toll(look(play.sm), "raid_short", at)
    assert len(walked) == 4
    play.party.members[3].hp = 0
    play.party.members[3].status = play.party.members[3].status.__class__.DEAD
    assert look(play.sm).place == "surface" and len(look(play.sm).living) == 3
    trips.toll(look(play.sm), "raid_short", at)
    assert len(walked) == 5


@pytest.mark.parametrize("hp", [100, 300])
def test_a_walk_through_a_shooters_reach_is_priced_by_the_risk_rule(assets, chart, t, hp):
    """Seeds 39, 54 and 96: a hurt cleric walked a line of pirate fire to a
    fountain and was shot dead; only a chest's walk was weighed. Every walk
    over Sosaria to a way's spot is priced as the chest's is: the turns of
    the hands' way there in a shot's reach, by the game's odds for these
    living (risk.shots). The bay north of Yew: from (26, 10), two squares up
    the shore in the reach of the pirate at (26, 6); none the other way."""
    from tests.test_player import _shooter_by

    sm, _ = _shooter_by(assets, 3, (26, 10), ("pirate", 26, 6), hp)
    sight = look(sm)
    trips = Trips(chart, t)
    assert trips.toll(sight, "hunt", Spot(SOSARIA, 26, 8)) == risk.shots([hp] * 4, 2)
    assert trips.toll(sight, "hunt", Spot(SOSARIA, 26, 13)) == 0
    assert (risk.shots([hp] * 4, 2) > 0) == (hp == 100)


def test_a_voyage_through_a_shooters_reach_is_priced_too(assets, chart, t):
    """Seed 3 at level 6 (2026-12-21): under fire by a town's gate, the
    healers by land were priced with the shots on the way and Fawn's, over
    the sea, without: so the party sailed there, hurt, for a healer."""
    from tests.test_player import _shooter_by

    sm, _ = _shooter_by(assets, 3, (26, 10), ("pirate", 26, 6), 100)
    sight, fawn, book = look(sm), door(chart, MAP_NAME_TO_ID["FAWN"]), Book()
    ship = next(at for at in ((x, y) for y in range(9, 4, -1) for x in range(23, 30)) if chart.tile(SOSARIA, *at) == "water")
    assert Trips(chart, t, book).toll(sight, "hunt", fawn) == 0  # no way
    book.note_ships(SOSARIA, (), [ship])
    # Up the shore and aboard, past the pirate.
    assert Trips(chart, t, book).toll(sight, "hunt", fawn) >= risk.shots([100] * 4, 2) > 0


def test_the_squares_under_fire_are_worked_out_once_a_look(assets, chart, t, monkeypatch):
    """The squares in sight under fire are the same for every walk from where
    the party stands: worked out once a look, however many spots are priced,
    and anew for a new look. Each walk is found once for as long as all it is
    found by is the same, and anew once the party, the moons, the shots or
    what it knows of ships are others."""
    from tests.test_player import _shooter_by

    counted = {"under_fire": 0, "way_over": 0}

    def counting(where, name):
        real = getattr(where, name)

        def count(*args, **kwargs):
            counted[name] += 1
            return real(*args, **kwargs)

        monkeypatch.setattr(where, name, count)

    counting(trips_module, "under_fire")
    counting(gates, "way_over")
    sm, _ = _shooter_by(assets, 3, (26, 10), ("pirate", 26, 6), 100)
    trips = Trips(chart, t)
    spots = [Spot(SOSARIA, 26, 8), Spot(SOSARIA, 26, 13), Spot(SOSARIA, 24, 10), Spot(SOSARIA, 26, 8)]
    sight = look(sm)
    for spot in spots:
        trips.toll(sight, "hunt", spot)
    trips.toll(sight, "fountain", spots[0])  # another way to the same square: the same walk
    assert counted == {"under_fire": 1, "way_over": 3}
    again = look(sm)
    for spot in spots:
        trips.toll(again, "hunt", spot)
    assert counted == {"under_fire": 2, "way_over": 3}
    trammel, felucca = again.moons
    others = [replace(again, x=25), replace(again, moons=(trammel, felucca + 1)), replace(again, marks=frozenset({"snake"})),
              replace(again, figures=(*again.figures, Figure("pirate", 24, 6)))]  # fmt: skip
    for n, other in enumerate(others, 1):
        trips.toll(other, "hunt", spots[0])
        assert counted["way_over"] == 3 + n
    trips._book.note_ships(SOSARIA, (), {(28, 8)})
    trips.toll(others[-1], "hunt", spots[0])  # what the shots cost is for one look
    trips.toll(replace(others[-1]), "hunt", spots[0])
    assert counted["way_over"] == 3 + len(others) + 1


# --- by moongate (View.over) -----------------------------------------------------


SNAKE_ROD = Spot(MAP_NAME_TO_ID["SNAKE"], 15, 15, 7)
BY_THE_GATE = (12, 10)  # eight squares from the site that leads to the Snake's island


def by_the_gate(play, phase):
    play.party.x, play.party.y = BY_THE_GATE
    play.party.moon_phase, play.party.moon_turns = phase, phase % 4
    play.sm.autoplay_enabled = True  # as the hands have it: a key ends a gate's flash
    return look(play.sm)


@pytest.mark.parametrize("phase", range(24))
def test_the_walk_by_gate_is_as_long_as_the_hands_take(play, chart, t, phase):
    """To the Dungeon of the Snake, and home from inside it, where the moons
    stand still: the planner's walk is the keys the hands press, but for the
    up to 3 turns the moons don't show."""
    from tests.test_hands_go import walk

    book = everything()
    trips, snake = Trips(chart, t, book), door(chart, SNAKE_ROD.map_id)
    said = trips.over(by_the_gate(play, phase), SNAKE_ROD)
    assert said == trips.over(look(play.sm), snake)
    go = Go([(snake.x, snake.y)], SOSARIA)
    go.sites = gates.sites(book, SOSARIA)
    end, keys, _ = walk(play, go, chart)
    assert end == Done() and said - 4 < len(keys) <= said
    home = Spot(SOSARIA, 40, 57)
    outside = trips.over(look(play.sm), home)
    underground(play, SNAKE_ROD.map_id)
    assert trips.over(look(play.sm), home) == outside
    play.sm.pop_screen()
    go = Go([(home.x, home.y)], SOSARIA)
    go.sites = gates.sites(book, SOSARIA)
    end, keys, _ = walk(play, go, chart)
    assert end == Done() and outside - 4 < len(keys) <= outside


def test_the_searches_from_the_gates_kept_on_a_walk_change_no_way(play, chart, t):
    """The party walks and the moons turn: the ways it has are those of
    one that looks for the first time."""
    book = everything()
    trips, asked = Trips(chart, t, book), (SNAKE_ROD, door(chart, SNAKE_ROD.map_id), *book.spots("shrine"), *book.spots("grocer"))
    by_the_gate(play, 0)
    play.screen.creatures.clear()
    x, y, gates_taken = play.party.x, play.party.y, 0
    street = sorted(chart.walks(SOSARIA, {(x, y)}), key=lambda at: abs(at[0] - x) + abs(at[1] - y))[:40:5]
    for phase, at in enumerate(street):
        play.party.x, play.party.y = at
        sight = replace(look(play.sm), moons=moons.phases(phase))
        ways = [trips.over(sight, spot) for spot in asked]
        assert ways == [Trips(chart, t, book).over(replace(sight), spot) for spot in asked]
        gates_taken += any(ways)
    assert gates_taken > 3


def test_no_gate_where_there_is_a_way_by_land_or_none_is_known(play, chart, t):
    sight, book = by_the_gate(play, 0), everything()
    trips = Trips(chart, t, book)
    assert trips.over(sight, ROD) is None and trips.over(sight, None) is None
    assert trips.toll(sight, "touch_snake", SNAKE_ROD) < NO_WAY
    unlearnt = Trips(chart, t, Book())
    assert unlearnt.over(sight, SNAKE_ROD) is None
    assert unlearnt.toll(sight, "touch_snake", SNAKE_ROD) == NO_WAY  # nor a ship
    assert unlearnt.toll(sight, "touch_kings", ROD) < NO_WAY


def test_with_a_ship_it_is_no_way_by_gate_if_the_ship_is_cheaper(play, chart, t):
    """Just missed, the gate is a round of the moons away."""
    book, bay = everything(), (45, 17)
    book.note_ships(SOSARIA, (), {bay})
    for start, phase, by_gate in (((44, 20), 0, False), (BY_THE_GATE, 0, True)):
        by_the_gate(play, phase)
        play.party.x, play.party.y = start
        trips = Trips(chart, t, book)
        assert (trips.over(look(play.sm), SNAKE_ROD) is not None) == by_gate
        assert trips.toll(look(play.sm), "touch_snake", SNAKE_ROD) < NO_WAY


# --- how long the way below ground is (View.below) ---------------------------------


def deep(chart, t, sight, spot, party):
    """The planner's walk to ``spot``, and what it is made of."""
    trips = Trips(chart, t)
    v = view(sight, party, chart, partial(trips.toll, sight), partial(trips.below, sight))
    p = Planner(t, costs.load())
    p._look(v, everything())
    return p, p._travel(spot)


def turns(chart, dungeon, way, sight):
    """What a route counts for, its traps and gremlins as bare floor, and
    with the fights the game's odds bring on its empty squares."""
    stood = {at[:3] for at in way.squares}
    bad = [at for at in stood if chart.levels.tile(dungeon, at[2], *at[:2]) in DANGERS]
    fights, hp = 0.0, costs.load().fight_hp
    for x, y, z, *_ in way.squares:
        if chart.levels.tile(dungeon, z, x, y) == DungeonTile.NOTHING:
            fights += (2 + z) / 256 * hp[z]
    return fights + way.steps - sum(chart.levels.step_cost(dungeon, z, x, y, sight.members) - 1 for x, y, z in bad)


@pytest.mark.parametrize("rod", ["rod:fire", "rod:force", "rod:snake", "rod:kings", "fountain:heal"])
def test_the_way_below_is_the_hands_own_in_the_place_of_the_flat_charge(play, chart, t, rod):
    """The planner's walk to a spot in a dungeon: over Sosaria to its door,
    and what the hands' route counts from the ladder, less what its traps
    and gremlins count for, which have their toll; no steps by the level on
    top of it."""
    sight = look(play.sm)
    for spot in everything().spots(rod):
        way = below.find(chart.levels, spot.map_id, (1, 1, 0, "east"), [tuple(spot[1:])], sight.members)
        p, walk = deep(chart, t, sight, spot, play.party)
        if way:
            assert walk == p.costs.travel(p._view.at, Spot(spot.map_id, 1, 1)) + round(turns(chart, spot.map_id, way, sight))
        else:  # walled in: a guess by the level, and the trip is no way there
            assert walk == p.costs.travel(p._view.at, spot) and Trips(chart, t).toll(sight, "touch_kings", spot) == NO_WAY


def test_from_below_the_way_out_is_counted(play, chart, t):
    """From where the party stands in a dungeon: to a spot of the same one
    straight there; to anywhere else, out by the nearest way and, if that is
    a dungeon too, in."""
    state = underground(play, DARDIN).state
    state.x, state.y, state.z = DEEP_ROD.x, DEEP_ROD.y, DEEP_ROD.z
    play.party.dungeon_level = state.z
    sight = look(play.sm)
    here = (*DEEP_ROD[1:], sight.facing)
    trips, levels = Trips(chart, t), chart.levels

    def keys(dungeon, start, goals):
        return turns(chart, dungeon, below.find(levels, dungeon, start, goals, sight.members), sight)

    out = keys(DARDIN, here, below.way_out(levels, DARDIN))
    assert out > 100
    assert trips.below(sight, DEEP_ROD) == 0
    assert trips.below(sight, Spot(DARDIN, 13, 13, 2)) == round(keys(DARDIN, here, [(13, 13, 2)]))
    assert trips.below(sight, Spot(SOSARIA, 44, 20)) == trips.below(sight, everything().spots("grocer")[0]) == round(out)
    assert trips.below(sight, ROD) == round(out + keys(PERINIAN, (1, 1, 0, "east"), [tuple(ROD[1:])]))
    _, walk = deep(chart, t, sight, door(chart, DARDIN), play.party)
    assert walk == round(out)


def test_a_way_below_is_looked_for_no_further_than_asked(play, chart, t, monkeypatch):
    """As over Sosaria (route.Ways): a near square is found without the whole
    dungeon, a further one goes on from there, and each has the passage a
    search of its own gives it."""
    sight, popped, spread = look(play.sm), [], below.spread
    monkeypatch.setattr(below, "spread", lambda *a: (popped.append(1) or found for found in spread(*a)))
    ways = trips_module.Crossed(chart.levels, DARDIN, (1, 1, 0, "east"), sight.members, 8)
    seen = []
    for square in ((1, 1, 0), (13, 13, 2), tuple(DEEP_ROD[1:]), (13, 13, 2)):
        alone = trips_module.Crossed(chart.levels, DARDIN, (1, 1, 0, "east"), sight.members, 8)
        before = len(popped)
        got = ways.get(square)
        seen.append(len(popped) - before)
        assert got == alone.get(square) is not None
    assert seen[0] == 1 < seen[1] and seen[2] > 0 == seen[3]
    assert ways.get((0, 0, 0)) is None and ways.get((0, 0, 0)) is None  # rock: no way


def test_no_way_below_is_known_where_there_is_none(play, assets, chart, t):
    sight = look(play.sm)
    assert Trips(chart, t).below(sight, None) is None
    assert Trips(chart, t).below(sight, Spot(SOSARIA, 44, 20)) is None  # none of it is below ground
    assert Trips(Chart.blank(assets), t).below(sight, DEEP_ROD) is None  # discovery: the guess by the level


@pytest.mark.parametrize("way, dungeon", [("touch_fire", "PERINIAN"), ("touch_force", "DOOM")])
def test_the_rods_of_the_depths_are_sought_by_the_short_ways(play, chart, t, way, dungeon):
    """A level-9 party by Britain: Fire in Perinian, 55 keys and nine of its
    turns on level 8, where the Mines' 45 have 39 there, among the worst
    fights (30 trips of 30 had the Mark in Perinian, 26 in the Mines), and
    the Dungeon of Fire, much nearer, takes 182. Force in Doom."""
    for member in play.party.members:
        member.character.level, member.character.max_hp = t.depths_level, max_hp_at(t.depths_level)
        member.hp = member.max_hp
    play.party.x, play.party.y = 44, 20
    sight = look(play.sm)
    p, _ = deep(chart, t, sight, None, play.party)
    assert p._look_at(t.ways[way]).spot.map_id == MAP_NAME_TO_ID[dungeon]


def test_a_visit_is_not_charged_its_way_twice(play, chart, t):
    """A raid's figure in the cost table is the whole visit's: the walk the
    planner counts for it is the one to the door."""
    sight = look(play.sm)
    at = door(chart, DARDIN)
    p, walk = deep(chart, t, sight, at, play.party)
    assert p._steps(t.ways["raid_short"], at) == p.costs.travel(p._view.at, at) + p.costs.do("raid_short", 1)
    assert walk == p.costs.travel(p._view.at, at)


@pytest.mark.parametrize("at", [(46, 28), (10, 39), YEW_GATE, BRITAIN_GATE])
def test_the_mark_of_kings_is_fetched_near_the_top(play, chart, t, at):
    """User, 2026-12-21: a walkthrough goes to Perinian's first level because
    it is the cheapest, with no limit on the depth. From the west the Mines'
    shaft to level 8 is fewer keys, but the fights down there are not."""
    play.party.x, play.party.y = at
    sight = look(play.sm)
    p, _ = deep(chart, t, sight, ROD, play.party)
    chosen = p._nearest(t.ways["touch_kings"], everything().spots("rod:kings"))
    assert (chosen.map_id, chosen.z) == (PERINIAN, 0)


def test_the_odds_of_a_fight_are_the_games(play):
    """C64 $8DF4: (2+L)/256 a turn on an empty square."""
    assert [fight_odds(z) for z in range(8)] == [(2 + z) / 256 for z in range(8)]


@pytest.mark.parametrize("ship", (True, False))
def test_on_an_isle_with_a_way_off_the_party_rests_at_home(play, chart, t, ship):  # noqa: F811
    """It sails to the mainland for a rest, near death too: seed 98's rest
    until nobody was near death took 461 turns, and its ship was gone after.
    With no way off it is no isle to leave, and it rests there."""
    book = everything()
    if ship:
        book.note_ships(SOSARIA, (), {(34, 3)})
    play.party.x, play.party.y = 33, 3
    trips = Trips(chart, t, book)
    assert trips.on_isle(look(play.sm)) == ship
    play.party.x, play.party.y = START
    assert not trips.on_isle(look(play.sm))
    # A way out of a shooter's fire ends in a rest, so it asks for what the rest does.
    rests = {"rest", "rest_to_cure", "rest_heal", "rest_near_death"}
    assert {w.id for w in t.ways.values() if Ask("ashore") in w.pack} == {*rests, "end_shooting"}


def test_a_healer_the_party_knows_no_way_to_is_no_way(play, chart, t):
    """Devil Guard's is on an isle: no way there on foot, and none to look
    for from its own counter. The one in a town by land is open."""
    devil, yew = Spot(MAP_NAME_TO_ID["DEVIL"], 5, 5), Spot(MAP_NAME_TO_ID["YEW"], 5, 5)
    trips = Trips(chart, t, Book())
    assert trips.toll(look(play.sm), "pay_cure", devil) == NO_WAY
    assert trips.toll(look(play.sm), "pay_cure", yew) < NO_WAY


# --- a region of Sosaria to look over (stage 7) -----------------------------------


@pytest.fixture
def t_blank(assets):
    """The trips of a discovery game: a blank chart and a new Book."""
    return Trips(Chart.blank(assets), tree.load(), fill.new())


def patched(trips, squares):
    """Those squares of Sosaria put on the trips' chart, as the full one has them."""
    full = Chart.full(trips._chart._assets)
    for x, y in squares:
        trips._chart._put(SOSARIA, x, y, full.tile(SOSARIA, x, y))


def box(x0, x1, y0, y1):
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def test_a_region_with_no_frontier_the_party_can_walk_to_is_no_way(play, t_blank):
    sight = look(play.sm)
    t_blank._chart.note(sight)
    assert t_blank.toll(sight, "explore", Spot(SOSARIA, 8, 56)) == NO_WAY  # the far corner's: nothing of it known


def test_the_region_the_party_stands_in_costs_nothing_at_peace(play, t_blank):
    sight = look(play.sm)
    t_blank._chart.note(sight)
    home = Spot(SOSARIA, sight.x // 16 * 16 + 8, sight.y // 16 * 16 + 8)
    assert home in t_blank._book.spots(UNSEEN) and t_blank.toll(sight, "explore", home) == 0


def test_a_region_whose_frontier_is_all_at_sea_is_open_only_by_ship(play, t_blank):
    """North-east of the castle, all that is known of the region is water."""
    sight, north_east = look(play.sm), Spot(SOSARIA, 56, 8)
    patched(t_blank, box(40, 50, 0, 24))
    assert t_blank.toll(sight, "explore", north_east) == NO_WAY
    assert t_blank.toll(sight, "explore_sea", north_east) == NO_WAY  # no ship known
    t_blank._book.note_ships(SOSARIA, (), [(45, 17)])
    assert t_blank.toll(look(play.sm), "explore_sea", north_east) == 0


def test_a_region_seen_from_afar_opens_when_land_leads_there(play, t_blank):
    """Seen across the unknown, its land is no way there; once the squares
    between are known, it is (the answer that goes stale, the design, 8.3)."""
    sight, east = look(play.sm), Spot(SOSARIA, 56, 24)
    patched(t_blank, box(40, 46, 15, 24) + box(52, 58, 20, 26))
    assert t_blank.toll(sight, "explore", east) == NO_WAY
    patched(t_blank, box(47, 51, 20, 24))
    assert t_blank.toll(look(play.sm), "explore", east) == 0


def test_the_frontiers_are_worked_out_once_for_the_chart_as_it_is(play, t_blank, monkeypatch):
    counted = []
    real = look_round.frontier
    monkeypatch.setattr(look_round, "frontier", lambda *a, **k: counted.append(a) or real(*a, **k))
    sight = look(play.sm)
    t_blank._chart.note(sight)
    home = Spot(SOSARIA, sight.x // 16 * 16 + 8, sight.y // 16 * 16 + 8)
    t_blank.toll(sight, "explore", home)
    t_blank.toll(look(play.sm), "explore", home)
    assert len(counted) == 1
    patched(t_blank, [(sight.x + 6, sight.y)])
    t_blank.toll(look(play.sm), "explore", home)
    assert len(counted) == 2


SEES = "explore_dungeon"


def test_the_food_the_gremlins_known_on_the_way_will_take(play, assets, t):
    """Level 5 of the dungeon behind them has 27 gremlins in a row, along its
    east wall and its south wall. Known as far as (15, 5) from the north and
    (2, 15) from the west: 5 on the ways to what is left to see. They rob one
    member of 100 at a time, and the living share what is left."""
    chart = Chart.full(assets)
    tiles, z = chart.levels._tiles, 4
    row = [(15, y) for y in range(2, 16)] + [(x, 15) for x in range(14, 1, -1)]
    assert all(tiles[CORRIDOR, z, x, y] == DungeonTile.GREMLINS for x, y in row) and len(row) == 27
    trips, sight, mouth = Trips(chart, t), look(play.sm), door(chart, CORRIDOR)
    assert trips.robbed(sight, SEES, mouth, None) == 0  # nothing left to see
    tiles[CORRIDOR, z, 15, 6] = DungeonTile.NOTHING  # it looks like floor
    for x, y in row[5:-1]:
        del tiles[CORRIDOR, z, x, y]
    chart = Chart.full(assets)
    chart.levels._tiles = tiles
    trips = Trips(chart, t)
    assert trips.robbed(sight, SEES, mouth, None) == 5 * GREMLINS_TAKE // 4
    assert trips.robbed(sight, SEES, mouth, t.top_levels) == 0  # not on the levels it goes to
    play.party.members[3].status = Status.DEAD
    assert trips.robbed(look(play.sm), SEES, mouth, None) == math.ceil(5 * GREMLINS_TAKE / 3)
    assert trips.robbed(sight, SEES, None, None) == trips.robbed(sight, SEES, Spot(SOSARIA, *START), None) == 0
    # A raid packs for those on its way to the chests: one gremlin to this one.
    chart.levels._tiles[CORRIDOR, z, 15, 7] = DungeonTile.CHEST
    assert Trips(chart, t).robbed(look(play.sm), "raid", mouth, None) == math.ceil(GREMLINS_TAKE / 3)
    assert trips.robbed(sight, "fetch", mouth, None) == 0


def test_a_gem_is_packed_for_each_level_not_mapped(play, assets, chart, t):
    """The gems a visit through a dungeon's door wants: one for each of its
    levels, down to its depth, whose plan the levels do not know. Blank
    levels, the top three: three; with one plan known: two; all known: none.
    Every level, for a way with no depth."""
    sight, peri = look(play.sm), door(chart, PERINIAN)
    assert Trips(chart, t).unmapped(sight, peri, t.top_levels) == 0
    assert Trips(chart, t).unmapped(sight, peri, None) == 0
    blank = Chart.full(assets)
    blank.levels = Levels(assets)
    assert Trips(blank, t).unmapped(sight, peri, t.top_levels) == 3
    assert Trips(blank, t).unmapped(sight, peri, None) == 8
    blank.levels = Levels.from_dict({"tiles": [], "plans": [[PERINIAN, 1]], "words": []}, assets)
    assert Trips(blank, t).unmapped(sight, peri, t.top_levels) == 2
    assert Trips(blank, t).unmapped(sight, None, t.top_levels) == 0  # no spot: no dungeon
    assert Trips(blank, t).unmapped(sight, Spot(SOSARIA, *START), t.top_levels) == 0  # no dungeon's door


def test_a_dungeon_with_nothing_to_learn_is_no_way_to_learn(play, assets, chart, t):
    """Its chests are a raid's: an exploration of a dungeon the party knows
    whole walks to nothing, and is no way there; one not looked over is."""
    sight, peri = look(play.sm), door(chart, PERINIAN)
    assert Trips(chart, t).toll(sight, "explore_dungeon", peri) == NO_WAY
    assert Trips(chart, t).toll(sight, "raid_short", peri) < NO_WAY
    seen = Chart.full(assets)
    seen.levels = Levels.from_dict({"tiles": [[PERINIAN, 0, 1, 1, "LADDER_UP"], [PERINIAN, 0, 2, 1, "NOTHING"]],
                                    "plans": [], "words": []}, assets)  # fmt: skip
    assert Trips(seen, t).toll(sight, "explore_dungeon", peri) < NO_WAY


def test_a_raid_is_as_long_as_the_hands_walk_to_the_chests_known(assets, play, chart, t):
    """To every chest of its levels with a way to it, and out; a raid through
    a door whose dungeon nobody has seen is not counted."""
    sight = look(play.sm)
    trips = Trips(chart, t)
    (short, few), (deep, many) = (trips.haul(sight, "raid", door(chart, PERINIAN), depth) for depth in (t.top_levels, None))
    assert few == 5 and many > 100 and 100 < short < 200 < deep  # its other top chests lie past the depth
    assert trips.haul(sight, "raid", door(chart, PERINIAN), t.top_levels) == (short, few)
    assert trips.haul(sight, "raid", Spot(0, 45, 18), None) is None  # a castle's door
    assert trips.haul(sight, "explore_dungeon", door(chart, PERINIAN), None) is None  # not for the chests
    chart.levels = Levels(assets)
    assert Trips(chart, t).haul(sight, "raid", door(chart, PERINIAN), None) is None


def test_a_raid_is_counted_again_when_its_own_dungeon_is_better_known(play, chart, t, monkeypatch):
    sight, counts = look(play.sm), []
    trips, raid = Trips(chart, t), Trips._raid
    monkeypatch.setattr(Trips, "_raid", staticmethod(lambda *a: counts.append(a[2]) or raid(*a)))
    before = trips.haul(sight, "raid", door(chart, PERINIAN), 3)
    x, y, z = next(at for at, tile in chart.levels.known(PERINIAN) if tile == DungeonTile.CHEST)
    chart.levels._learn((DARDIN, 0, 1, 1), DungeonTile.CHEST)
    assert trips.haul(sight, "raid", door(chart, PERINIAN), 3) == before and len(counts) == 1
    chart.levels._learn((PERINIAN, z, x, y), DungeonTile.NOTHING)
    assert trips.haul(sight, "raid", door(chart, PERINIAN), 3)[1] == before[1] - 1 and len(counts) == 2
