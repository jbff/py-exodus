"""The moons' rule (world/moons.py) and the moongate passages (hands/gates.py),
checked against the real OverworldScreen over all 24 phases."""
import random

import pytest

from py_exodus.constants import SOSARIA
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.gates import passages
from py_exodus.screens.overworld import moon_phases
from py_exodus.world import moons
from tests.play_driver import PlaySession
from tests.test_game_loop import _build_test_party

PHASES = range(24)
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


# --- passages ------------------------------------------------------------------


def arrive(play, p, count, passage, steps=400):
    """Play a passage out in the real game: the turn on which the party is
    carried to its end, or None. It stands on the site from the turn it gets
    there, or waits beside it and steps on in the turns after it sees the
    phase come."""
    world, party = play.screen, play.party
    world.moon_phase, party.moon_turns = p, count
    seen, changed = p, None  # the phase last shown, and the turn it came on
    for turn in range(1, steps):
        if passage.wait == "on":
            at = passage.src if turn >= max(passage.walk, 1) else OPEN_GROUND
        else:
            at = OPEN_GROUND if turn <= passage.walk else passage.beside
            if turn > passage.walk and seen == passage.phase and changed is not None and turn - changed <= 3:
                at = passage.src
        party.x, party.y = at
        world._finish_turn(None)
        if (party.x, party.y) != at:  # carried: to the right place, or not
            return turn if (party.x, party.y) == passage.dst else None
        if party.moon_phase != seen:
            seen, changed = party.moon_phase, turn
    return None


@pytest.mark.parametrize("phase", PHASES)
def test_every_passage_comes_when_it_says(play, full, phase):
    world, party = play.screen, play.party
    world.moon_phase = phase
    party.x, party.y = OPEN_GROUND
    sight = look(play.sm)
    table = sites(play)
    found = passages(full, sight)
    assert found
    for passage in found:
        assert passage.dst == table[moons.phases(passage.phase)[1]]
        assert passage.src == table[moons.phases(passage.phase)[0]]
        for count in range(4):
            got = arrive(play, phase, count, passage)
            assert got is not None and passage.earliest <= got <= passage.latest, (passage, count, got)


@pytest.mark.parametrize("phase", PHASES)
def test_a_known_count_narrows_it(play, full, phase):
    play.screen.moon_phase = phase
    play.party.x, play.party.y = OPEN_GROUND
    sight = look(play.sm)
    for passage in passages(full, sight):
        for count in range(4):
            known = {q.phase: q for q in passages(full, sight, age=count)}[passage.phase]
            if passage.wait == "on":
                assert known.wait == "on"
            if known.wait == passage.wait:  # a count known may let it stand on a site it could not before
                assert passage.earliest <= known.earliest <= known.latest <= passage.latest


def test_the_snake_and_the_way_home(play, full):
    """(8,8) leads to the Snake's gate (57,46) at phase 1, from which the way
    home, (36,58), opens at phase 3: by land, each is walked to only from
    its own side."""
    play.party.x, play.party.y = 8, 7
    for phase, wait in ((0, "on"), (2, "beside")):
        play.screen.moon_phase = phase
        found = {(p.src, p.dst): p for p in passages(full, look(play.sm))}
        assert found[(8, 8), (57, 46)].wait == wait
        assert found[(8, 8), (57, 46)].phase == 1
    play.party.x, play.party.y = 58, 46
    found = {(p.src, p.dst): p for p in passages(full, look(play.sm))}
    assert found[(57, 46), (36, 58)].phase == 3


def test_nothing_below_ground_or_in_towns(play, full):
    play.sm.push_screen(type(play.screen)(party=play.party, map_id=13, asset_mgr=play.asset_mgr, start_x=32, start_y=57))
    assert passages(full, look(play.sm)) == ()


def test_the_table_is_the_callers_to_give(play, full):
    """A discovery party knows no table until the notebook's ``moongates``."""
    play.party.x, play.party.y = OPEN_GROUND
    assert passages(full, look(play.sm), sites={}) == ()
