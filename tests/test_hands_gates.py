"""The moons' rule (world/moons.py) and the ways by moongate (hands/gates.py),
checked against the real OverworldScreen over all 24 phases."""
import random
from itertools import pairwise

import pytest

from py_exodus.constants import SOSARIA, Direction, Transport
from py_exodus.hands import gates, sea
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.fire import in_reach
from py_exodus.hands.go import NO_HEADWAY, Go
from py_exodus.hands.route import find
from py_exodus.hands.sea import lands
from py_exodus.quest.book import Book
from py_exodus.quest.fill import everything
from py_exodus.quest.view import Spot
from py_exodus.screens.overworld import moon_phases
from py_exodus.world import moons
from tests.play_driver import PlaySession
from tests.quest_helpers import gate
from tests.test_game_loop import _build_test_party
from tests.test_hands_go import let_run, monsters, walk

PHASES = range(24)
SITES = gates.sites(everything(), SOSARIA)
OPEN_GROUND = (30, 30)  # open ground for a party that waits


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
    session.sm.autoplay_enabled = True  # as the hands have it: a key ends a gate's flash
    for member in session.party.members:  # a round of the moons is 96 turns, and many are waited
        member.food, member.hp = 9999, member.max_hp
    return session


def sites(play):
    return {g.phase: (g.x, g.y) for g in play.screen.game_map.moongates}


@pytest.mark.parametrize("phase", PHASES)
def test_the_screen_shows_what_the_rule_says(play, phase):
    world = play.screen
    world.moon_phase = phase
    assert moons.phases(phase) == world.moons == moon_phases(phase) == look(play.sm).moons


def test_the_two_moons_fix_the_phase():
    shown = {moons.phases(p): p for p in PHASES}
    assert len(shown) == 24
    assert all(moons.celestial(*pair) == p for pair, p in shown.items())
    assert moons.celestial(7, 0) is None  # a pair that is never shown


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("count", range(4))
def test_the_count_goes_on_as_the_game_turns_it(play, phase, count):
    party = play.party
    party.moon_phase, party.moon_turns = phase, count + 4 * random.randrange(5)
    for k in range(1, 10):
        play.screen._finish_turn(None)
        assert party.moon_phase == moons.phase_after(phase, count, k)


def test_they_stand_still_where_the_game_holds_them(play):
    world = play.screen
    world.moon_phase = 5
    world._finish_turn(None, moons=False)  # the step that leaves a town
    assert world.moon_phase == 5


@pytest.mark.parametrize("phase", PHASES)
def test_the_open_gate_and_where_it_leads(play, phase):
    """The rule against ``_check_moongates`` with the party on every site."""
    world, table = play.screen, sites(play)
    for site_phase, at in table.items():
        world.moon_phase = phase
        play.party.x, play.party.y = at
        world._check_moongates()
        where = (play.party.x, play.party.y)
        want = moons.gate(table, phase)
        if want and want[0] == at:
            assert where == want[1]
        else:
            assert where == at


# --- standing on a site ----------------------------------------------------------

SNAKE_SITE, SNAKE_DOOR, MAINLAND, SOUTH = (57, 46), gate("SNAKE"), (8, 8), (36, 58)
HOPS = [(p, moons.phases(p)) for p in PHASES if moons.phases(p)[0] != moons.phases(p)[1]]
#: Neither the first nor the last its site opens to in a round: not to be told apart in time.
IN_THE_MIDDLE = [p for p, (slow, _) in HOPS if {p - 1, p + 1} <= {q for q, (other, _) in HOPS if other == slow}]


def carried(table, hop, phase, walk):
    """The turn, counted from now, on which the gate carries a party that has
    ``walk`` turns to its site: the latest, over the counts the moons don't
    show. None: it never may stand there when the gate opens."""
    site, to = gates._numbered(table, hop)
    turns = [gates._turn(site, frozenset({to}), gates._clock(phase, count), walk) for count in gates._COUNTS]
    return None if None in turns else max(turns)


@pytest.mark.parametrize("opens", [p for p, _ in HOPS])
def test_a_party_that_stands_there_by_the_rule_is_carried_where_it_goes(play, opens):
    """Whatever the phase, the count within it and the walk: played out in
    the real game by ``may_stand`` alone, no later than ``carried`` says."""
    world, party, table = play.screen, play.party, sites(play)
    hop = moons.gate(table, opens)
    if opens in IN_THE_MIDDLE:
        assert {carried(table, hop, p, 5) for p in PHASES} == {None}
        return
    for phase, walk in ((p, w) for p in PHASES for w in (0, 1, 7)):
        said, turns = carried(table, hop, phase, walk), []
        for count in range(4):
            world.moon_phase, party.moon_turns = phase, count
            for turn in range(1, said + 1):
                on = turn >= walk and gates.may_stand(table, hop, party.moon_phase)
                party.x, party.y = hop[0] if on else OPEN_GROUND
                was = (party.x, party.y)
                world._finish_turn(None)
                if (party.x, party.y) != was:
                    break
            assert (party.x, party.y) == hop[1], (phase, count, walk)
            turns.append(turn)
        assert max(turns) == said <= max(walk, 1) + moons.CYCLE


def test_a_gate_is_known_once_it_is_seen_open(play):
    """User, 2026-12-21: discovery starts with none, and learns a gate's
    square and its number from an open one in sight, past mountains too."""
    book, party = Book(), play.party
    assert gates.sites(book, SOSARIA) == {}
    for number, (x, y) in sites(play).items():
        party.x, party.y = x + 2, y
        party.moon_phase = (3 * number + 3) % 24  # another's
        gates.note(look(play.sm), book)
        assert number not in gates.sites(book, SOSARIA) or number == 0
        party.moon_phase = 3 * number
        gates.note(look(play.sm), book)
        assert gates.sites(book, SOSARIA)[number] == (x, y)
    assert gates.sites(book, SOSARIA) == sites(play) == gates.sites(everything(), SOSARIA)
    assert gates.sites(book, 13) == {} and gates.sites(Book.from_dict(book.to_dict()), SOSARIA) == sites(play)


def test_a_site_not_known_is_somewhere_else(play):
    """With two gates known, the way between them is; and the party keeps
    off the site while a moon it knows no site for would carry it off."""
    every = sites(play)
    two, hop = {n: every[n] for n in (0, 1)}, (every[0], every[1])
    assert gates.taken(two, hop) == hop
    for phase in PHASES:
        assert gates.may_stand(two, hop, phase) == gates.may_stand(every, hop, phase)


def test_the_landing_of_a_gate_is_known_from_then_on(play):
    """User, 2026-12-21: a party carried off learns the square it lands on,
    and that its number is Felucca's. A walk teaches nothing."""
    every, book, party = sites(play), Book(), play.party
    party.x, party.y = every[0]
    party.moon_phase = 1
    was = look(play.sm)
    party.x, party.y = every[1]
    gates.note(look(play.sm), book, was)
    assert look(play.sm).moons == (0, 1) and gates.sites(book, SOSARIA) == {1: every[1]}
    fresh, was = Book(), look(play.sm)
    party.x += 1
    gates.note(look(play.sm), fresh, was)
    assert not gates.sites(fresh, SOSARIA)


# --- Go by gate --------------------------------------------------------------------


def trip(full, goal, ships=()):
    way = Go([goal], SOSARIA)
    way.sites, way.ships = SITES, set(ships)
    return way


def stand(play, at, phase, count=0):
    play.party.x, play.party.y = at
    play.screen.moon_phase, play.party.moon_turns = phase, count


@pytest.mark.parametrize("phase", PHASES)
def test_to_the_snake_and_home_from_every_phase(play, full, phase):
    """No ship. To the dungeon's door by the gate of (8, 8), and home by that
    of (57, 46), or by several where that is sooner: each time carried where
    the way said, and no later than it was priced."""
    for start, goal in (((12, 10), SNAKE_DOOR), (SNAKE_DOOR, (40, 57))):
        stand(play, start, phase, count=phase % 4)
        go = trip(full, goal)
        priced = gates.way_over(look(play.sm), full, start, {goal}, sites=go.sites)
        end, keys, squares = walk(play, go, full)
        landings = [b for a, b in pairwise(squares) if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1]
        said = [b for a, b in pairwise(priced.squares) if {a, b} <= set(SITES.values())]
        assert end == Done() and landings == said and (len(said) == 1 or phase in (21, 22))
        most = len(priced.squares) + gates.wait(go.sites, (start, *priced.squares), phase)
        assert most - 4 < len(keys) <= most


def test_a_gate_that_moves_on_while_the_party_walks_to_it(play, full):
    """Held up by fights, it comes when the site leads elsewhere: it waits
    beside it, and goes with the right moon the next time."""
    stand(play, (12, 8), 0)
    go, late = trip(full, SNAKE_DOOR), []

    def held_up(turn):
        if turn == 2:
            play.screen.moon_phase = 2  # it leads to (15, 27) now
            late.append(turn)

    end, keys, squares = walk(play, go, full, held_up)
    assert late and end == Done() and SNAKE_SITE in squares and (15, 27) not in squares
    assert keys.count("space") > NO_HEADWAY


def test_caught_on_the_site_by_a_wrong_moon_it_steps_off(play, full):
    stand(play, (8, 7), 0)
    go = trip(full, SNAKE_DOOR)

    def held_up(turn):
        if (play.party.x, play.party.y) == MAINLAND and turn < 3:
            play.screen.moon_phase = 1  # and 2 may be next

    end, _, squares = walk(play, go, full, held_up)
    assert end == Done() and (15, 27) not in squares and squares[squares.index(MAINLAND) + 1] != MAINLAND


def test_a_monster_on_the_gates_square(play, full):
    """It waits for it as for anyone in the way; gone, the way goes on."""
    stand(play, (8, 6), 20)
    monsters(play, ("orc", *MAINLAND))
    go = trip(full, SNAKE_DOOR)
    play.screen._update_creatures = lambda: None

    def dies(turn):
        if turn == 6:
            play.screen.creatures.clear()

    end, _, squares = walk(play, go, full, dies)
    assert end == Done() and MAINLAND not in squares[:7] and SNAKE_SITE in squares


def test_a_monster_that_stays_on_the_gates_square_ends_the_walk(play, full):
    stand(play, (8, 6), 5)
    monsters(play, ("orc", *MAINLAND))
    play.screen._update_creatures = lambda: None
    end, keys, _ = walk(play, trip(full, SNAKE_DOOR), full)
    assert end == Failed("no headway")


@pytest.mark.parametrize("phase", (20, 8, 14))
def test_it_waits_for_a_gate_out_of_a_shots_reach(play, full, phase):
    """Seed 9 (2026-12-21): a poisoned party with no ship stood by the one
    way off the Snake's isle, in a shooter's reach. The wait failed there,
    the planner sent it back at once, and so for 90 turns till it was dead."""
    stand(play, MAINLAND, phase)
    monsters(play, ("dragon", 8, 5))
    play.screen._update_creatures = lambda: None  # it stays
    waited = []

    def note(turn):
        sight = look(play.sm)
        if sight.map_id == SOSARIA and sight.y < 20:
            waited.append(in_reach(sight, (sight.x, sight.y), full))

    end, keys, squares = walk(play, trip(full, SNAKE_DOOR), full, note, limit=200)
    assert end == Done() and SNAKE_SITE in squares
    assert len(waited) >= 20 and sum(waited) <= 10  # out of it, and back when the gate is due


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("start", [(8, 6), MAINLAND])
def test_it_waits_beside_the_site_until_the_gate_is_nearly_due(play, full, start, phase):
    """Whether it walks up to the site or stands on it already (the user,
    2026-12-27): on it for a phase of the moons and the turn that carries it."""
    stand(play, start, phase)
    end, _, squares = walk(play, trip(full, SNAKE_DOOR), full)
    assert end == Done() and squares[1:].count(MAINLAND) <= moons.TURNS_PER_PHASE + 1


def test_a_shooter_not_seen_from_beside_the_site_does_not_draw_it_back(play, full):
    """The tournament (2026-12-27): on the Snake's isle the square beside the
    site is out of a pirate's reach and out of his sight. The party forgot
    him there, stepped back on, was shot at, stepped off: 18 parties died so."""
    stand(play, SITES[1], 8)
    monsters(play, ("pirate", 52, 44))
    play.screen._update_creatures = lambda: None  # it stays
    end, _, squares = walk(play, trip(full, (40, 57)), full)
    assert end == Done() and squares[1:].count(SITES[1]) <= moons.TURNS_PER_PHASE + 1


def test_with_nowhere_out_of_reach_it_waits_for_the_gate_all_the_same(play, full, monkeypatch):
    stand(play, MAINLAND, 20)
    monsters(play, ("dragon", 8, 5))
    monkeypatch.setattr(Go, "_out", lambda *a: ())
    assert trip(full, SNAKE_DOOR).step(look(play.sm), full) == Press("space")


def test_with_the_gates_not_known_there_is_no_way(play, full):
    stand(play, (12, 10), 0)
    assert Go([SNAKE_DOOR], SOSARIA).step(look(play.sm), full) == Failed("no way")


@pytest.mark.parametrize("phase", PHASES)
def test_by_land_whenever_there_is_a_way(play, full, phase):
    stand(play, (12, 10), phase)
    here, goal = (12, 10), (36, 56)
    assert gates.way_over(look(play.sm), full, here, {goal}, sites=SITES) == find(full, SOSARIA, here, [goal])


@pytest.mark.parametrize("phase", (0, 2))
def test_the_cheaper_of_ship_and_gate(play, full, phase):
    """A frigate by Fawn's strait, and the party by the gate: with the gate
    about to open it takes that; just after, the ship."""
    here = (8, 7)
    stand(play, here, phase)
    sight = look(play.sm)
    coast = min((s for s in ships_by_land(full)), key=lambda s: len(find(full, SOSARIA, here, [s], ships=set(ships_by_land(full))).squares))
    by_sea = gates.way_over(sight, full, here, {SNAKE_DOOR}, ships={coast})
    by_gate = gates.way_over(sight, full, here, {SNAKE_DOOR}, sites=SITES)
    either = gates.way_over(sight, full, here, {SNAKE_DOOR}, ships={coast}, sites=SITES)
    assert either == min(by_sea, by_gate, key=lambda way: way.steps)
    assert (either == by_gate) == (phase == 0)


def ships_by_land(full):
    """Some water a step from the mainland."""
    on = lands(full, SOSARIA)
    return [
        (x, y) for x in range(0, 24) for y in range(0, 24)
        if full.tile(SOSARIA, x, y) == "water" and on.get(((x + 1) % 64, y)) == on[MAINLAND]
    ]


def test_a_gate_that_opens_on_a_way_by_land_is_walked_round(play, full):
    """It was shut when the way was chosen."""
    stand(play, (56, 46), 0)
    go = trip(full, (58, 46))

    assert go.step(look(play.sm), full) == Press("right")
    play.screen.moon_phase = 4
    end, _, squares = walk(play, go, full)
    assert end == Done() and SNAKE_SITE not in squares


@pytest.mark.parametrize("more", range(3))  # steps it can still make while the gate stands
def test_a_gate_that_stands_open_is_not_early(more):
    """Discovery seed 10 (2026-12-22): beside site 3 for the gate to site 2,
    open only while the moons show (3, 2). Just then the wait was taken for
    early, by the latest turn over the counts the moons don't show, which
    was a whole round on; the party stepped out of a pirate's fire and
    missed the gate, round after round, 1,100 turns, till three had starved."""
    way = ((SITES[3][0], SITES[3][1] + 1), SITES[3], SITES[2])
    assert not gates.early(SITES, way, moons.celestial(3, 2), more)
    assert gates.early(SITES, way, moons.celestial(3, 2) - 2, more)  # a phase and more to go


@pytest.mark.parametrize("count", range(4))
def test_under_fire_beside_its_gate_it_steps_on_when_the_gate_opens(play, full, count):
    """Seed 10's spot: on the isle of site 3, a pirate's fire on the square
    beside it, the gate to site 2 next. It went through at the first opening
    it could not miss, and never to a way that only looked cheaper."""
    stand(play, (SITES[3][0] + 1, SITES[3][1] + 1), moons.celestial(3, 1), count)
    monsters(play, ("pirate", 33, 59), ("squid", 34, 59))
    end, keys, squares = walk(play, trip(full, (18, 31)), full, lambda turn: let_run(play))
    assert end == Done() and SITES[2] in squares and squares.index(SITES[2]) <= 12


@pytest.mark.parametrize("to", [3, 4])
def test_it_waits_for_a_gate_out_of_the_reach_of_one_who_followed_and_is_held(play, full, to):
    """A pirate that stepped nearer and is held by the shore, his reach on
    the gate's site, the gate not yet due: where it waits is asked of every
    shot (the review, 2026-12-22: it stood in his fire till all were dead)."""
    stand(play, SITES[1], 8)
    monsters(play, ("pirate", 53, 42))
    goal = next(at for at in ((SITES[to][0] + dx, SITES[to][1] + dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))) if full.open_to(SOSARIA, *at, "foot"))
    shot = []
    end, _, squares = walk(play, trip(full, goal), full, lambda turn: let_run(play), sees=lambda s: shot.append(in_reach(s, (s.x, s.y), full)))
    assert end == Done() and sum(shot) <= 6, sum(shot)


def test_by_the_gates_and_then_the_ship_it_left_there(play, full):
    """Discovery seeds 1, 30 and 43 (2026-12-23): the party sailed to a gate
    and stepped through, and from the isles the gates go round by it knew no
    way home: none led to a land it could walk home from, only back to its
    ship. Two sat there to the end of the game, and one starved."""
    isle, ship, goal = SITES[7], (4, 8), (30, 2)  # an isle with no site, and none by land from any
    on, sight = lands(full, SOSARIA), look(play.sm)
    assert on[goal] not in {on[at] for at in SITES.values()} | {on[isle]}
    assert gates.way_over(sight, full, isle, {goal}, sites=SITES) is None
    assert gates.way_over(sight, full, isle, {goal}, ships={ship}) is None
    way = gates.way_over(sight, full, isle, {goal}, ships={ship}, sites=SITES)
    assert way and SITES[0] in way.squares and way.squares.index(SITES[0]) < way.squares.index("b")
    play.party.x, play.party.y = isle
    play.screen.whirlpool.x, play.screen.whirlpool.y = 47, 55
    play.party.dynamic_objects = [{"tile": "frigate", "x": ship[0], "y": ship[1]}]
    go = Go([goal], SOSARIA)
    go.ships, go.sites = {ship}, SITES

    def shifting(turn):  # it sails south first, and then north
        let_run(play)
        play.party.wind_direction = (Direction.SOUTH, Direction.NORTH)[turn % 2]

    end, _, squares = walk(play, go, full, shifting)
    assert end == Done() and SITES[0] in squares


@pytest.mark.parametrize("craft", ["foot", "ship"])
def test_from_a_ship_in_a_closed_lake_it_goes_ashore_to_the_gate(play, full, craft):
    """Discovery seed 772 (2026-12-24): by the Castle the party stepped onto
    the ship in its closed lake and saw no way anywhere, to the end of the
    game. A step ashore is a gate. So too for one that has gone aboard."""
    lake, goal = (11, 54), (40, 57)
    play.party.x, play.party.y = lake
    play.screen.whirlpool.x, play.screen.whirlpool.y = 47, 55
    ships = {lake} if craft == "foot" else set()
    play.party.dynamic_objects = [{"tile": "frigate", "x": x, "y": y} for x, y in ships]
    play.party.transport = Transport(craft)
    assert look(play.sm).craft == craft and lake not in lands(full, SOSARIA)
    go = trip(full, goal)
    go.ships = ships
    end, _, squares = walk(play, go, full)
    assert end == Done() and SITES[3] in squares  # where the gate by the lake led


@pytest.mark.parametrize("start", [(8, 54), (9, 55)])
def test_with_a_ship_across_the_water_and_then_the_gate(play, full, start):
    """Discovery seeds 1305 and 93 (2026-12-26): on the shore west of the
    Castle's closed lake, with its ship beside them, the parties saw no way
    anywhere to the end of the game. The ship takes them to the gate."""
    ship, goal = (10, 55), (40, 57)
    play.party.x, play.party.y = start
    play.screen.whirlpool.x, play.screen.whirlpool.y = 47, 55
    play.party.dynamic_objects = [{"tile": "frigate", "x": 10, "y": 55}]
    go = trip(full, goal)
    go.ships = {ship}
    end, _, squares = walk(play, go, full)
    assert end == Done() and ship in squares and SITES[3] in squares  # where the gate led


def test_a_ship_is_gone_to_for_a_gate_only_with_no_other_way(play, full):
    """Where the party has a way, by land, by ship alone or by the gates it can
    walk to, no way with a ship before a gate is looked for."""
    here, ship, goal = (9, 55), (10, 55), {(40, 57)}
    play.party.x, play.party.y = here
    sight = look(play.sm)
    assert gates.way_over(sight, full, here, goal, sites=SITES) is None  # it has no ship
    assert gates.way_over(sight, full, here, goal, ships={(4, 7)}, sites=SITES) is None  # nor one it can get to
    assert gates.way_over(sight, full, here, goal, ships={ship}, sites={}) is None  # or knows of no gate
    assert gates.way_over(sight, full, here, goal, ships={ship}, sites=SITES)
    on = lands(full, SOSARIA)
    assert not gates.linked(full, SITES, here, goal) and gates.linked(full, SITES, here, goal, {ship})
    assert gates._ashore(full, here) == {on[here]} and gates._ashore(full, here, {ship}) == gates._ashore(full, ship) >= {on[here], on[SITES[5]]}


def test_from_a_ship_it_goes_ashore_only_where_it_can_stand(full):
    """The lands a party on the water has are those with a square beside
    that water it can walk on: a mountain is none."""
    on = lands(full, SOSARIA)
    lake = full.walks(SOSARIA, {(11, 54)}, Transport.SHIP)
    shore = full.beside(SOSARIA, lake)
    assert gates._ashore(full, (11, 54)) == {on[at] for at in shore} and (12, 54) in shore
    assert (7, 54) not in shore and all(full.open_to(SOSARIA, *at, "foot") for at in shore)
    assert gates._ashore(full, (12, 54)) == {on[12, 54]}


def test_every_square_of_a_sea_has_the_lands_worked_out_for_it_once(assets, monkeypatch):
    """Of the whole map, and of one known in part."""
    part = Chart.blank(assets)
    whole = Chart.full(assets)
    for x, y in ((x, y) for y in range(20, 60) for x in range(5, 40)):
        part._put(SOSARIA, x, y, whole.tile(SOSARIA, x, y))
    for chart in (whole, part):
        on, floods = lands(chart, SOSARIA), []
        walks = chart.walks
        monkeypatch.setattr(chart, "walks", lambda *a: floods.append(a) or walks(*a))
        water = [at for at in chart.open_squares(SOSARIA, Transport.SHIP) if at not in on]
        told = {at: gates._ashore(chart, at) for at in water}
        assert len(floods) < len(water) / 10
        assert told == {at: {on[to] for to in chart.beside(SOSARIA, walks(SOSARIA, {at}, Transport.SHIP))} for at in water}


@pytest.mark.parametrize("sites, has", [(SITES, True), ({}, False)])
def test_a_ship_by_a_land_the_gates_lead_to_is_the_partys_too(play, full, sites, has):
    """It hunted for another, some 600 turns a game, and walked to that one by
    the gates as soon as it had a trip of its own (review, 2026-12-28)."""
    ship, book = (10, 55), Book()
    play.party.x, play.party.y = 46, 20
    sight = look(play.sm)
    book.note_ships(SOSARIA, (), {ship})
    for number, at in sites.items():
        book.add_gate(number, Spot(SOSARIA, *at))
    assert not sea.has_ship(sight, full, book)
    assert gates.has_ship(sight, full, book) == has
    assert (gates.way_over(sight, full, (46, 20), {ship}, ships={ship}, sites=sites) is not None) == has  # as it would go
