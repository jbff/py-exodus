"""The hunting round (py_exodus/world/grounds.py), read from the game's map."""
import pytest

from py_exodus.constants import VIEWPORT_TILES
from py_exodus.hands.chart import Chart
from py_exodus.hands.route import find
from py_exodus.quest.fill import everything
from py_exodus.world import grounds
from tests.play_driver import PlaySession

BRITAIN, YEW, MOON, GREY, MONTOR, FAWN = (46, 19), (34, 16), (6, 13), (7, 44), (47, 58), (30, 2)  # their gates
#: Where monsters stood stuck while the party hunted by Britain: the south
#: coast, in seed 25 at turn 10,000.
SOUTH_COAST = ((38, 59), (44, 59), (46, 58))


@pytest.fixture(scope="module")
def full():
    return Chart.full(PlaySession().asset_mgr)


@pytest.fixture(scope="module")
def towns():
    return tuple((spot.x, spot.y) for spot in everything().spots("town"))


def squares(legs):
    return set().union(*legs)


def test_the_hunting_round_links_towns_across_the_landmass(full, towns):
    """Britain's round is on land the party can walk to. It goes by Yew, Grey
    and Montor, and comes in sight of the south coast."""
    round_ = squares(grounds.round_(full, BRITAIN, towns))
    assert round_ <= grounds.landmass(full, BRITAIN)
    assert all(min(grounds.steps(town, at) for at in round_) <= grounds.RANGE for town in (YEW, GREY, MONTOR))
    sight = VIEWPORT_TILES // 2
    for stuck in SOUTH_COAST:
        assert any(max(map(abs, grounds.offset(at, stuck))) <= sight for at in round_)


def test_the_round_keeps_away_from_the_coast(full, towns):
    """Patrol away from the coast (the user, 2026-12-18). The only walk to
    Moon is along the shore, in the pirates' reach, and one square within 8
    steps' walk of its gate is out of it: Britain's round leaves Moon out,
    and Moon has no round. The reach is the game's (world/shots.py)."""
    round_ = squares(grounds.round_(full, BRITAIN, towns))
    assert min(grounds.steps(MOON, at) for at in round_) > grounds.LINK
    assert all(grounds.ashore(full, at) for at in round_)
    assert grounds.round_(full, MOON, towns) == []


def test_a_ground_is_counted_by_walking_from_the_gate(full, towns):
    """Never across water or mountains: each square of a town's own round
    is within 8 steps' walk of a gate that shares its ground."""
    for town in (BRITAIN, YEW, GREY, MONTOR):
        shared = grounds.gates(town, towns)
        own = [leg for leg in grounds.round_(full, town, towns) if min(grounds.steps(leg[0], g) for g in shared) <= 8]
        assert own
        for at in squares(own):
            assert any(find(full, 0, gate, {at}).steps <= grounds.RANGE for gate in shared)


def test_the_round_begins_on_the_spots_own_ground(full, towns):
    shared = grounds.gates(BRITAIN, towns)
    first = grounds.round_(full, BRITAIN, towns)[0]
    assert all(min(grounds.steps(at, gate) for gate in shared) <= grounds.RANGE for at in first)


def test_every_ground_has_a_way(full, towns):
    """A town's ground is land the party can walk to from its gate: never,
    as Fawn's was, a square of the mainland across the water. A town whose
    land holds no round has no ground at all: Fawn on its islet, Death Gulch
    in its pocket. Every other round has two squares at least to walk
    between."""
    for town in towns:
        round_ = squares(grounds.round_(full, town, towns))
        assert round_ <= grounds.landmass(full, town) and len(round_) != 1
    assert grounds.round_(full, FAWN, towns) == [] and grounds.round_(full, (56, 31), towns) == []
