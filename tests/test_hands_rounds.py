"""The round of a town (py_exodus/hands/rounds.py): in at the gate first."""
import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, Transport
from py_exodus.hands import rounds
from py_exodus.hands.chart import Chart
from tests.test_hands_go import assets  # noqa: F401
from tests.test_hands_talk import streets

BRITISH, BRITAIN, YEW, CASTLE = (MAP_NAME_TO_ID[name] for name in ("BRITISH", "LCB", "YEW", "EXODUS"))
TOWNS = [m for name, m in MAP_NAME_TO_ID.items() if name in ("LCB", "YEW", "MOON", "GREY", "DEVIL", "MONTOR_E", "MONTOR_W", "DEATH", "FAWN")]


def entered(assets, town):  # noqa: F811
    chart = Chart.blank(assets)
    chart.enter(town)
    gate = next(p for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == town)
    return chart, (gate.start_x, gate.start_y)


def round_of(assets, town):  # noqa: F811
    chart, here = entered(assets, town)
    street = set(streets(assets, town))
    return here, rounds.plan(chart, town, here, street, street & rounds.inside(chart, town), (), ())


@pytest.mark.parametrize("town, at, within", [
    (YEW, (22, 32), False),  # in line with the way in, so the edge is in sight from it
    (YEW, (22, 30), True),  # the first clearing, beside the signs
    (YEW, (10, 45), True),  # by the temple's west fountain
    (YEW, (30, 25), False),  # in the woods
    (YEW, (30, 1), False),  # the grass round them
    (BRITISH, (32, 40), True),  # the hall behind the gate
    (BRITISH, (57, 30), False),  # the lawn between the wall and the moat
    (CASTLE, (5, 30), False),  # the lawn there
])  # fmt: skip
def test_inside_is_what_is_built_or_closed_in(assets, town, at, within):  # noqa: F811
    assert (at in rounds.inside(Chart.full(assets), town)) == within


def test_yew_is_entered_between_its_signs(assets):  # noqa: F811
    """The user, 2026-12-24: not north round the woods."""
    (x, y), stops = round_of(assets, YEW)
    assert stops[0][0] > x + 5 and abs(stops[0][1] - y) <= 3


@pytest.mark.parametrize("town", TOWNS + [BRITISH])
def test_the_first_round_begins_where_the_way_in_leads(assets, town):  # noqa: F811
    """At the nearest of its stops, and it shows all there is inside."""
    chart, here = entered(assets, town)
    street = set(streets(assets, town))
    want = street & rounds.inside(chart, town)
    stops = rounds.plan(chart, town, here, street, want, (), ())
    steps = chart._steps(town, {here})
    assert steps[stops[0]] == min(steps[at] for at in stops)
    assert all(rounds.showing(chart, town, stops, {at}) for at in want)


@pytest.mark.parametrize("town", (YEW, MAP_NAME_TO_ID["DAWN"]))
def test_no_stop_is_on_the_edge_that_leads_out(assets, town):  # noqa: F811
    """A step there ends the visit, and Dawn's gate may be shut by then
    (Discovery seeds 7412, 7414 and 7418, 2026-12-31)."""
    chart = Chart.full(assets)
    street, away = set(chart.open_squares(town, Transport.FOOT)), chart.away_squares(town).keys()
    for here in sorted(at for at in street if at[0] == 1 and at[1] % 4 == 0):
        want = {at for at in street - away if at[0] <= 3 and abs(at[1] - here[1]) <= 6}
        stops = rounds.plan(chart, town, here, street, want, (), ())
        assert stops and not away & set(stops), here
