"""The moongates of a party that knows the moons' rule and not where each site
lies (hands/gates.py): the way home over the numbers, the gate in sight, ways
by several gates, and the step through to somewhere new
(field_jobs.step_through), in the real game."""
import random
from dataclasses import replace
from functools import cache, partial
from itertools import product

import pytest

from py_exodus.constants import SOSARIA, START, Transport
from py_exodus.entities.upkeep import rations_eaten
from py_exodus.hands import gates
from py_exodus.hands.answers import Do, Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import step_out, step_through
from py_exodus.hands.fire import chasers, in_reach
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order, Walk
from py_exodus.player.player import Player
from py_exodus.player.trips import NO_WAY, Trips
from py_exodus.player.view import view
from py_exodus.quest import costs, tree
from py_exodus.quest.book import UNSEEN, UNSTEPPED, Book
from py_exodus.quest.fill import everything
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import Spot, measure
from py_exodus.world import moons
from tests.quest_helpers import FIT, STARVING
from tests.test_hands_gates import PHASES, SITES, assets, full, play, stand  # noqa: F401 (fixtures)
from tests.test_hands_go import monsters

NUMBERS = range(8)
HOME = (0, 3)  # the sites on the land the game begins on
FOUR_OFF = (8, 4)  # four turns from site 0
HOPS = [(p, *moons.phases(p)) for p in PHASES if len(set(moons.phases(p))) == 2]
T = tree.load()
STEP = T.ways["step_through"].id


def knowing(*numbers, kinds=("grocer", "ground")):
    """A Book with the sites of those numbers, and what the full one has of ``kinds``."""
    book, whole = Book(), everything()
    for n in numbers:
        book.add_gate(n, Spot(SOSARIA, *SITES[n]), 0)
    for kind in kinds:
        for spot in whole.spots(kind):
            book.add(kind, spot)
    return book


def near(full, number):
    """A square beside the site."""
    return min(full.beside(SOSARIA, {SITES[number]}))


def signals(play, full, book):
    return view(look(play.sm), play.party, full, book=book).signals


def carry_out(play, order, chart, book, limit=250, each=lambda sight: None):
    """The order, by the hands in the real game: its end and the squares stood on."""
    hands, squares = Hands(chart, book), []
    hands.give(order)
    for _ in range(60 * limit):
        sight = look(play.sm)
        each(sight)
        if not squares or squares[-1] != (sight.x, sight.y):
            squares.append((sight.x, sight.y))
        answer = hands.step(play.sm)
        play.sm.update(1 / 60)
        if isinstance(answer, (Done, Failed)):
            return answer, squares
        assert play.party.moves < limit, squares
    raise AssertionError("no end")


# --- the way home over the numbers ---------------------------------------------------


def test_the_web_is_the_moons_rule():
    assert dict(gates.web()) == {n: tuple(sorted({(3 * n + i) % 8 for i in range(3)} - {n})) for n in NUMBERS}


@cache
def hop(at, to, clock):
    """The turns from ``clock``, a turn of the moons' round, till a party that
    waits by the site is carried from ``at`` to ``to`` by the hands' rule,
    played turn by turn; None: never."""
    alike = {n: n for n in NUMBERS}
    for turn in range(1, 1 + moons.CYCLE):
        shown, then = ((clock + t) // moons.TURNS_PER_PHASE % moons.PHASES for t in (turn - 1, turn))
        if moons.gate(alike, then) == (at, to) and gates.may_stand(alike, (at, to), shown):
            return turn
    return None


def paths(landed, homes, been=()):
    """Every way over the numbers to one of ``homes``, none twice."""
    if landed in homes:
        yield (*been, landed)
        return
    for to in gates.web()[landed]:
        if to not in (*been, landed) and hop(landed, to, 0):
            yield from paths(to, homes, (*been, landed))


def longest(path, phase):
    """How long that way takes, the most over the four counts."""
    turns = []
    for clock in range(phase * moons.TURNS_PER_PHASE, (phase + 1) * moons.TURNS_PER_PHASE):
        gone = 0
        for leg in zip(path, path[1:]):
            gone += hop(*leg, (clock + gone) % moons.CYCLE)
        turns.append(gone)
    return max(turns)


def test_from_every_number_every_other_is_reached_by_first_and_last_gates():
    for landed, home, phase in ((a, b, p) for a in NUMBERS for b in NUMBERS for p in PHASES):
        turns = gates.turns_home(landed, frozenset({home}), phase)
        assert turns is not None and (turns == 0) == (landed == home)


@pytest.mark.parametrize("homes", [frozenset({n}) for n in NUMBERS] + [frozenset(HOME)], ids=str)
def test_the_turns_home_are_the_longest_of_the_four_counts(homes):
    for landed, phase in ((n, p) for n in NUMBERS for p in PHASES):
        assert gates.turns_home(landed, homes, phase) == min(longest(path, phase) for path in paths(landed, homes))


def test_the_table_of_ways_home():
    """From each site, by where its gates lead: back to it, and to a home at
    0 or 3. The user's table has 132 turns at most from sites 0 and 3, the
    designer's 140 from the others, both with any gate of a round taken; the
    hands take the first and the last alone."""
    def table(site, homes):
        return {f: gates.turns_home(f, homes, p) for p, t, f in HOPS if t == site}

    back = {n: table(n, frozenset({n})) for n in NUMBERS}
    to_grocer = {n: table(n, frozenset(HOME)) for n in NUMBERS}
    for n in NUMBERS:
        print(f"from {n}: back to it {back[n]}, to a home at 0 or 3 {to_grocer[n]}")
    most = {n: max(turns.values()) for n, turns in back.items()}
    assert max(most[n] for n in HOME) >= 132 and max(most[n] for n in NUMBERS if n not in HOME) >= 140
    assert max(max(turns.values()) for turns in to_grocer.values()) == 176 == to_grocer[2][7]


# --- the gate in sight ------------------------------------------------------------------


@pytest.mark.parametrize("phase, up", [(0, True), (1, True), (2, True), (3, False), (23, False)])
def test_a_gate_to_an_unknown_site_in_sight_raises_the_signal(play, full, phase, up):  # noqa: F811
    """Site 0's stands for three phases: at the first it leads to itself, and
    then to 1 and to 2."""
    stand(play, near(full, 0), phase)
    assert ("gate" in signals(play, full, knowing(0))) == up


def test_a_gate_to_a_known_site_does_not(play, full):  # noqa: F811
    for phase in PHASES:
        stand(play, near(full, 0), phase)
        assert "gate" not in signals(play, full, knowing(0, 1, 2))
        assert "gate" not in signals(play, full, everything())


def test_a_gate_there_is_no_time_or_no_way_to_does_not(play, full):  # noqa: F811
    """Four turns off as its last phase begins, it is shut before the party
    is there. Over the mountains the walk is longer than it stands."""
    stand(play, FOUR_OFF, 2)
    assert look(play.sm).seen[SITES[0]] == "moongate" and "gate" not in signals(play, full, knowing(0))
    stand(play, FOUR_OFF, 0)
    assert "gate" in signals(play, full, knowing(0))
    stand(play, (12, 8), 0)
    assert look(play.sm).seen[SITES[0]] == "moongate" and "gate" not in signals(play, full, knowing(0))


def test_a_gate_whose_one_unknown_number_is_in_the_middle_is_let_be(play, full):  # noqa: F811
    """Site 1's gates lead to 3, 4 and 5: that to 4 can't be told in time."""
    for phase in PHASES:
        stand(play, near(full, 1), phase)
        assert "gate" not in signals(play, full, knowing(0, 1, 2, 3, 5, 6, 7))
        assert ("gate" in signals(play, full, knowing(0, 1, 2, 3, 6, 7))) == (phase in (3, 4, 5))


def new_game(play, full, book, phase=1, food=100, hp_pct=100):  # noqa: F811
    """Autoplay 2.0's player, its party beside site 0."""
    stand(play, near(full, 0), phase)
    for member in play.party.members:
        member.food, member.hp = food, member.max_hp * hp_pct // 100
    player = Player(play.asset_mgr, book, full)
    player.step(play.sm)
    return player


def test_a_fit_and_fed_party_steps_through(play, full):  # noqa: F811
    assert new_game(play, full, knowing(0)).planner.errands[-1].way == STEP


def test_a_party_not_fed_for_the_way_home_lets_it_pass(play, full):  # noqa: F811
    """The food is the starving line, and what the way home eats: here with
    the gate to 1 or to 2 next, to home at 0, as site 3 is not known."""
    assert new_game(play, full, knowing(0), food=30).planner.errands[-1].way != STEP
    home = max(1 + gates.turns_home(1, frozenset({0}), 1), 1 + gates.turns_home(2, frozenset({0}), 2))
    enough = STARVING + rations_eaten(home)
    assert new_game(play, full, knowing(0), food=enough).planner.errands[-1].way == STEP
    assert new_game(play, full, knowing(0), food=enough - 1).planner.errands[-1].way != STEP


def test_a_party_not_fit_lets_it_pass(play, full):  # noqa: F811
    assert new_game(play, full, knowing(0), hp_pct=FIT - 5).planner.errands[-1].way != STEP


def test_with_no_grocer_known_home_is_the_site_it_steps_from(play, full):  # noqa: F811
    """From 1, by the gate to 5 at its last: with a grocer known, home is by 0 or 3."""
    stand(play, near(full, 1), 5)
    turns = {}
    for kinds in ((), ("grocer",)):
        book = knowing(0, 1, 3, kinds=kinds)
        turns[kinds] = Trips(full, T, book)._gate_turns(look(play.sm))
    assert turns[()] == 1 + gates.turns_home(5, frozenset({1}), 5)
    assert turns["grocer",] == 1 + gates.turns_home(5, frozenset(HOME), 5) != turns[()]


def test_a_new_party_steps_through_the_gate_it_sees_first(play, full):  # noqa: F811
    """Discovery, its first look, with nothing in the Book: the gate is known
    by the time the planner is asked."""
    stand(play, near(full, 0), 1)
    player = Player.new(play.asset_mgr, discovery=True)
    player.step(play.sm)
    assert player.planner.errands[-1].way == STEP


def test_a_site_in_the_middle_of_an_unseen_region_is_itself(play, full):  # noqa: F811
    """Site 0 is the middle square of a region too: from a pocket, the walk to the site
    is to the site, and that to the region to its frontier."""
    book, spot = knowing(0, 1), Spot(SOSARIA, *SITES[0])
    book.add(UNSTEPPED, spot)
    book.add(UNSEEN, spot)
    chart = Chart.blank(play.asset_mgr)
    stand(play, near(full, 1), 0)
    chart.enter(SOSARIA)
    for start in (near(full, 0), near(full, 1)):  # it has seen both ends
        stand(play, start, 0)
        chart.note(look(play.sm), "")
    chart.note_sites(gates.sites(book, SOSARIA).values())
    sight, trips = look(play.sm), Trips(chart, T, book)
    to_site, to_region = trips.over(sight, spot, UNSTEPPED), trips.over(sight, spot, UNSEEN)
    assert to_site == gates.length(gates.sites(book, SOSARIA), near(full, 1), trips._walk(sight, (SITES[0],)), 0)
    assert to_region is not None and to_region != to_site
    p = Planner(T, costs.load())
    p._look(player_view(play, trips, sight, chart, book), book)
    assert p._travel(spot, UNSTEPPED) == to_site and p._travel(spot, UNSEEN) == to_region


def player_view(play, trips, sight, chart, book):  # noqa: F811
    return view(sight, play.party, chart, book=book, over=partial(trips.over, sight))


# --- the step through ----------------------------------------------------------------------


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("known, number", [((0,), 0), ((0, 1), 0), ((0, 2, 3), 3), ((0, 1, 3), 1)])
def test_it_steps_on_only_when_no_phase_leads_somewhere_known(play, full, phase, known, number):  # noqa: F811
    """Ordered to the site at any phase, it is carried once, to a number whose
    site it did not know, and the Book has that from then on. It takes no
    turn that ends on the site when that may carry it to one it knows."""
    stand(play, near(full, number), phase, count=phase % 4)
    book, table, before = knowing(*known), {n: SITES[n] for n in known}, {}

    def note(sight):
        if sight.turn - 1 in before and (sight.x, sight.y) == SITES[number]:
            assert gates.may_try(table, number, before[sight.turn - 1])
        before[sight.turn] = moons.celestial(*sight.moons)

    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[number]), shop=UNSTEPPED)
    end, squares = carry_out(play, order, full, book, each=note)
    landed = [n for n, at in SITES.items() if at == squares[-1]]
    assert end == Done() and landed and landed[0] in gates.web()[number] and landed[0] not in known
    assert gates.sites(book, SOSARIA) == {**table, landed[0]: SITES[landed[0]]}


def test_the_gate_in_sight_is_stepped_through_or_given_up_when_it_shuts(play, full):  # noqa: F811
    stand(play, FOUR_OFF, 0)
    end, squares = carry_out(play, Order("step_through", "gate", None), full, knowing(0))
    assert end == Done() and squares[-1] == SITES[1]
    stand(play, FOUR_OFF, 0)
    play.party.moves = 0

    def gone(sight):
        if sight.turn == 2:
            play.screen.moon_phase = 3

    end, squares = carry_out(play, Order("step_through", "gate", None), full, knowing(0), each=gone)
    assert end == Failed("shut") and SITES[0] not in squares


def test_an_errand_to_a_site_is_over_once_another_has_stepped_through(play, full):  # noqa: F811
    """The gate in sight comes before the errand to it: landed, that errand
    has what it was for, and does not send the party back."""
    stand(play, near(full, 0), 1)
    book, errand = knowing(0), Order("step_through", "learn", Spot(SOSARIA, *SITES[0]), shop=UNSTEPPED)
    hands = Hands(full, book)
    hands.give(errand)
    hands.look(play.sm)
    errand.memory["knew"] = [0]  # its first look
    assert carry_out(play, Order("step_through", "gate", None), full, book)[0] == Done()
    where = play.party.x, play.party.y
    assert carry_out(play, errand, full, book) == (Done(), [where])


def test_an_order_with_no_gate_to_wait_for_is_no_way(play, full):  # noqa: F811
    stand(play, near(full, 1), 3)
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[1]), shop=UNSTEPPED)
    assert carry_out(play, order, full, knowing(0, 1, 2, 3, 5, 6, 7))[0] == Failed("no way")
    trips = Trips(full, T, knowing(0, 1, 2, 3, 5, 6, 7))
    assert trips.toll(look(play.sm), "explore_gate", order.spot) == NO_WAY
    assert Trips(full, T, knowing(0, 1, 2, 3, 6, 7)).toll(look(play.sm), "explore_gate", order.spot) < NO_WAY


def through(play, chart, number, *known):
    """An order to the site numbered ``number``, carried out: its end, the
    square of each turn, whether it was in a shot's reach, and the fights."""
    stood, reach, fights = {}, {}, []

    def note(sight):
        stood[sight.turn] = here = (sight.x, sight.y)
        reach[sight.turn] = in_reach(sight, here, chart)

    fight = play.screen._trigger_combat
    play.screen._trigger_combat = lambda *a, **k: (fights.append(play.party.moves), fight(*a, **k))[1]
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[number]), shop=UNSTEPPED)
    end = carry_out(play, order, chart, knowing(number, *known), limit=play.party.moves + 250, each=note)[0]
    return end, [stood[t] for t in sorted(stood)], sum(reach.values()), len(fights)


#: Dragons that can walk up to the site or to the way there: the number, the
#: dragon, where the party begins, and the phase; the gate is not due for long.
DRAGONS = [(0, (5, 6), (8, 8), 4), (0, (10, 5), (8, 8), 12), (0, (10, 9), (12, 10), 12), (0, (10, 10), (14, 12), 8),
           (0, (8, 5), (12, 10), 14), (0, (8, 5), (7, 8), 14)]  # fmt: skip


@pytest.mark.parametrize("number, dragon, start, phase", DRAGONS)
def test_a_party_that_waits_for_a_gate_fights_a_shooter_near(play, full, number, dragon, start, phase):  # noqa: F811
    """The user, 2026-12-22: it goes away then, and the wait is as any other."""
    stand(play, start, phase)
    monsters(play, ("dragon", *dragon))
    end, stood, reach, fights = through(play, full, number, *gates.web()[number][:1])
    assert end == Done() and stood[-1] in SITES.values()
    assert fights == 1 and not play.screen.creatures and reach <= 8


@pytest.mark.parametrize("number, start, dragon", [(0, (7, 8), (5, 6)), (0, (8, 7), (10, 5)), (0, (12, 10), (10, 9))])
def test_the_wait_turns_on_a_shooter_that_follows(play, full, number, start, dragon):  # noqa: F811
    """With nothing to weigh: a wait goes nowhere the shots would follow it."""
    stand(play, start, 10)
    monsters(play, ("dragon", *dragon))
    sight = look(play.sm)
    assert chasers(sight, full) == {dragon}
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[number]), shop=UNSTEPPED)
    order.sites = [[number, *SITES[number]]]
    turn = step_through(order, sight, full)
    assert turn.key == "a" if isinstance(turn, Do) else turn.prey == {dragon}


def test_out_of_reach_is_never_on_a_gates_site(play, full):  # noqa: F811
    """Or the rest there would end in another land."""
    stand(play, (7, 8), 10)
    monsters(play, ("dragon", 5, 6))
    sight, order = look(play.sm), Order("step_out", "out_of_reach", None)
    free = step_out(order, sight, full).goals
    order.sites = [[0, *free[0]]]
    assert step_out(order, sight, full).goals == free[1:]


def test_carried_off_as_a_fight_ends_it_knows_where_it_is(play, full):  # noqa: F811
    """The fight has a turn no look on the map sees: the landing counts."""
    random.seed(1)
    stand(play, SITES[0], 0)
    monsters(play, ("dragon", 5, 6))
    end, stood, _, fights = through(play, full, 0, 2)
    assert fights == 1 and stood[-1] == SITES[1] and end == Done()


@pytest.mark.parametrize("knows", ["nothing", "the site it left", "both", "all but the landing"])
def test_a_landing_with_a_fight_is_learnt_when_the_moons_leave_no_doubt(play, knows):  # noqa: F811
    """Two turns between the looks, the carry on the first (the fight after
    it) or on the second (before it), at every phase and turn of it. No
    wrong number is ever learnt, and the right one is just when every such
    history that looks the same to the party agrees on it."""
    learnt, truth = {}, {}
    for phase, count, first, beside in product(PHASES, range(4), (True, False), (True, False)):
        stand(play, (0, 0), phase, count)
        was = look(play.sm)
        play.party.advance_moons()
        if not first:
            play.party.advance_moons()
        gate = moons.gate({n: n for n in NUMBERS}, play.party.moon_phase)
        if gate is None:
            continue
        left, landed = gate
        if first:
            play.party.advance_moons()
        x, y = SITES[left]
        was = replace(was, x=x + beside, y=y)
        play.party.x, play.party.y = SITES[landed]
        now = replace(look(play.sm), turn=was.turn + 2)
        table = {"nothing": {}, "the site it left": {left}, "both": {left, landed}}.get(knows, set(NUMBERS) - {landed})
        book = knowing(*table, kinds=())
        gates.note(now, book, was)
        alike = was.moons, now.moons, beside, tuple(sorted(table))
        truth.setdefault(alike, set()).add(landed)
        new = {n: at for n, at in gates.sites(book, SOSARIA).items() if n not in table}
        assert all(SITES[n] == at for n, at in new.items()), (phase, count, first, new)
        learnt.setdefault(alike, set()).add(landed in gates.sites(book, SOSARIA))
    for alike, numbers in truth.items():
        if knows != "the site it left" or not alike[2]:  # beside it, a site not known might be as near
            assert learnt[alike] == {len(numbers) == 1}, (alike, numbers)


def test_an_errand_that_cannot_tell_where_it_landed_ends(play, full):  # noqa: F811
    """Landed beside an orc, the moons doubtful: "no way", and it does not
    wait or go to and fro. The Book has no number for the landing."""
    stand(play, SITES[0], 1, count=2)
    monsters(play)
    check, orcs = play.screen._check_moongates, [("orc", 58, 46)]

    def carried():
        check()
        if (play.party.x, play.party.y) == SITES[1] and orcs:
            monsters(play, orcs.pop())

    play.screen._check_moongates, book = carried, knowing(0)
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[0]), shop=UNSTEPPED)
    assert carry_out(play, order, full, book) == (Failed("no way"), [SITES[0], SITES[1]])
    assert gates.sites(book, SOSARIA) == {0: SITES[0]}


def test_a_gate_that_is_due_comes_before_the_shooter(play, full):  # noqa: F811
    """One step from the site, and its gate to somewhere new is open."""
    stand(play, (8, 7), 1)
    monsters(play, ("dragon", 8, 4))
    end, stood, _, fights = through(play, full, 0)
    assert end == Done() and len(stood) <= 3 and not fights


#: Pirates that lie still at sea with the site, or squares beside it, in reach.
PIRATES = [(0, (4, 8)), (0, (3, 7)), (1, (54, 46)), (1, (56, 48)), (1, (53, 45)), (3, (34, 59)), (3, (36, 60)),
           (3, (33, 59)), (5, (10, 55))]  # fmt: skip


@pytest.mark.parametrize("number, pirate", PIRATES)
@pytest.mark.parametrize("phase", [4, 12, 20])
@pytest.mark.parametrize("nth", [0, 1])
def test_from_a_shooter_it_cannot_get_at_it_waits_on_one_square(play, full, monkeypatch, number, pirate, phase, nth):  # noqa: F811
    """It goes to one square out of its reach and comes back once. In reach
    it is only while it steps out, and for the turns the moons don't show
    before the gate opens; or, with the one square beside in reach (3), a
    phase more, while the site might carry it to where it was."""
    monkeypatch.setattr("py_exodus.hands.field_jobs.chasers", lambda sight, chart: frozenset())  # held where it lies
    stand(play, SITES[number], phase)
    monsters(play, ("pirate", *pirate))
    play.screen._update_creatures = lambda: None
    end, stood, reach, _ = through(play, full, number, gates.web()[number][nth])
    assert end == Done()
    squares = [now for was, now in zip([None, *stood], stood) if was != now]
    assert max(map(squares.count, squares)) <= 2, squares
    assert reach <= (8 if number == 3 else 4), stood


@pytest.mark.parametrize("a, b", [(a, b) for a in NUMBERS for b in NUMBERS if a != b])
def test_on_a_site_it_goes_on_and_passes_no_turn_there(play, full, a, b):  # noqa: F811
    """Just carried to one site, sent to another it knows, a dragon in sight:
    the way may lead over sites not known. To wait for that is Go's part, that
    knows which gates may open there; a turn just passed might carry it off."""
    for phase in PHASES:
        for dx, dy in ((4, 0), (-4, 0), (0, 4), (0, -4)):
            stand(play, SITES[a], phase)
            monsters(play, ("dragon", (SITES[a][0] + dx) % 64, (SITES[a][1] + dy) % 64))
            order = Order("step_through", "learn", Spot(SOSARIA, *SITES[b]), shop=UNSTEPPED)
            order.sites = [[n, *SITES[n]] for n in (a, b)]
            assert isinstance(step_through(order, look(play.sm), full), Walk)


@pytest.mark.parametrize("phase", PHASES)
def test_aboard_with_a_shooter_in_sight_the_way_may_begin_with_leaving_the_ship(play, full, phase):  # noqa: F811
    stand(play, (0, 3), phase)
    play.party.transport = Transport.SHIP
    monsters(play, ("dragon", 60, 3))
    sight = look(play.sm)
    way = gates.way_over(sight, full, (0, 3), full.beside(SOSARIA, {SITES[0]}), sites={0: SITES[0]})
    assert way.squares[0] == "x"
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[0]), shop=UNSTEPPED)
    order.sites = [[0, *SITES[0]]]
    assert isinstance(step_through(order, sight, full), (Walk, Do))


# --- food for the way there and home ---------------------------------------------------------


@pytest.mark.parametrize("phase", PHASES[::3])
@pytest.mark.parametrize("start, number", [((51, 31), 3), ((12, 10), 0)])
def test_the_food_is_for_the_walk_as_the_hands_walk_it(play, full, start, number, phase):  # noqa: F811
    """Behind the mountains the walk to the site is far longer than the
    distance, and the gate it is in time for another: what is reckoned is no
    less than the turn it is carried, and the way home from there."""
    book = knowing(number)
    book.add(UNSTEPPED, Spot(SOSARIA, *SITES[number]))
    stand(play, start, phase)
    said, began, shown = Trips(full, T, book)._gate_turns(look(play.sm)), play.party.moves, []
    order = Order("step_through", "learn", Spot(SOSARIA, *SITES[number]), shop=UNSTEPPED)
    end, squares = carry_out(play, order, full, book, each=lambda sight: shown.append(moons.celestial(*sight.moons)))
    landed = next(n for n, at in SITES.items() if at == squares[-1])
    home = gates.turns_home(landed, frozenset({number}), shown[-1])
    print(start, phase, "said", said, "took", play.party.moves - began, "+", home)
    assert end == Done() and said >= play.party.moves - began + home


def test_the_ways_to_the_unstepped_sites_are_worked_out_only_when_asked(play, full, monkeypatch):  # noqa: F811
    book = knowing(0, 3)
    for n in HOME:
        book.add(UNSTEPPED, Spot(SOSARIA, *SITES[n]))
    stand(play, START, 0)
    player, asked = Player(play.asset_mgr, book, full), []
    reckon = Trips._gate_turns
    monkeypatch.setattr(Trips, "_gate_turns", lambda self, sight: asked.append(sight) or reckon(self, sight))
    seen = player._view(play.sm, look(play.sm))
    assert not asked
    assert measure(seen, T.needs["fed_for_gate"].test) and measure(seen, T.needs["fed_for_gate"].test)
    assert len(asked) == 1


# --- ways by several gates -----------------------------------------------------------------


def go_there(play, full, book, goal, chart=None):  # noqa: F811
    """A walk there by the hands, for the job "walk"."""
    from py_exodus.hands.go import Go

    chart, squares = chart or full, []
    hands, go = Hands(chart, book), Go([goal], SOSARIA)
    for _ in range(400):
        sight = look(play.sm)
        hands.note(sight)
        go.sites = gates.sites(book, SOSARIA)
        squares.append((sight.x, sight.y))
        answer = go.step(sight, chart)
        if not isinstance(answer, Press):
            return answer, squares
        play.press({"space": "SPACE"}.get(answer.key, answer.key.upper()))
    raise AssertionError("no end")


def lands_on(squares):
    """The numbers of the sites the party was carried to, in order."""
    number = {at: n for n, at in SITES.items()}
    jumps = [b for a, b in zip(squares, squares[1:]) if abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1 and b in number]
    return [number[b] for b in jumps]


@pytest.mark.parametrize("phase", PHASES)
def test_a_way_by_two_gates(play, full, phase):  # noqa: F811
    """From site 7's isle, whose gates lead to 5 and 6, to the mainland: with
    every site known, by two gates or more, and no later than was reckoned:
    that is for the count of the turns that misses the most gates."""
    start, book = near(full, 7), everything()
    stand(play, start, phase, count=phase % 4)
    trips = Trips(full, T, book)
    said = trips.over(look(play.sm), Spot(SOSARIA, *START))
    end, squares = go_there(play, full, book, START)
    assert end == Done() and len(lands_on(squares)) >= 2
    assert len(squares) - 1 <= said


@pytest.mark.parametrize("phase", PHASES)
def test_a_way_over_a_site_known_only_by_its_number(play, full, phase):  # noqa: F811
    """The same with the sites between not known: they are in the way by
    their numbers, and in the Book once the party has landed there."""
    start, book = near(full, 7), knowing(0, 3, 7)
    stand(play, start, phase, count=phase % 4)
    way = gates.way_over(look(play.sm), full, start, {START}, sites=gates.sites(book, SOSARIA))
    between = [step for step in way.squares if isinstance(step, str)]
    assert between and set(between) <= {gates.unseen(n) for n in (1, 2, 4, 5, 6)}
    end, squares = go_there(play, full, book, START)
    landed = lands_on(squares)
    assert end == Done() and landed[-1] in HOME
    assert gates.sites(book, SOSARIA).items() >= {n: SITES[n] for n in landed}.items()


def test_no_way_from_a_land_with_no_known_site_or_to_one(play, full):  # noqa: F811
    stand(play, near(full, 7), 0)
    for known in ((0, 3), (7,)):
        table = {n: SITES[n] for n in known}
        assert gates.way_over(look(play.sm), full, near(full, 7), {START}, sites=table) is None


def test_the_ground_of_a_site_seen_only_with_its_gate_open(play, full):  # noqa: F811
    """Discovery: the party steps on without ever having seen what is under
    the gate. It is grass on every site, so the way home may end there."""
    stand(play, near(full, 0), 1)
    chart, book = Chart.blank(play.asset_mgr), Book()
    hands = Hands(chart, book)
    hands.note(look(play.sm))
    assert gates.sites(book, SOSARIA) == {0: SITES[0]}
    assert chart.tile(SOSARIA, *SITES[0]) == full.tile(SOSARIA, *SITES[0])


# --- on a pocket ------------------------------------------------------------------------------


@pytest.mark.parametrize("number", [n for n in NUMBERS if n not in HOME])
def test_on_a_pocket_reached_by_gate_a_rest_needs_no_ship(play, full, number):  # noqa: F811
    stand(play, SITES[number], 0)
    book = knowing(0, number)
    assert not Trips(full, T, book).on_isle(look(play.sm))
    book.note_ships(SOSARIA, (), {(44, 15)})  # nor with one: it can go home without
    assert not Trips(full, T, book).on_isle(look(play.sm))


@pytest.mark.parametrize("number", [n for n in NUMBERS if n not in HOME])
def test_the_grocer_at_home_has_a_way_from_any_pocket(play, full, number):  # noqa: F811
    """Knowing only the site it stepped from and the one it stands on."""
    book = knowing(0, number)
    trips, home = Trips(full, T, book), full.ways_in(3)[0]
    grocer = next(s for s in book.spots("grocer") if s.map_id == 3)
    for phase in PHASES:
        stand(play, SITES[number], phase)
        sight = look(play.sm)
        assert trips.toll(sight, "grocer", grocer) < NO_WAY
        walk = sum(abs(a - b) for a, b in zip(home, SITES[0])) // 2
        assert trips.over(sight, grocer) >= walk + 1


def test_a_hungry_party_on_a_pocket_goes_home_to_the_grocer(play, full):  # noqa: F811
    book = knowing(0, 7)
    stand(play, near(full, 7), 0)
    for member in play.party.members:
        member.food, member.gold = STARVING - 1, 200
    player = Player(play.asset_mgr, book, full)
    player.step(play.sm)
    errand = player.planner.errands[-1]
    assert (errand.way, errand.emergency) == ("grocer", "starving")
