"""The long visits, by the player: those behind a town's locked doors and
Dawn's each end in one errand, inside the budget the planner gives it."""
import pytest

from py_exodus.constants import SOSARIA
from py_exodus.hands.eyes import look
from py_exodus.player.player import Player
from py_exodus.quest import costs
from py_exodus.quest.planner import Errand
from py_exodus.quest.view import Spot
from py_exodus.special_commands import BRIBE
from tests.play_driver import PlaySession
from tests.quest_helpers import gate
from tests.test_hands_dawn import heard
from tests.test_hands_lord_british import new_game

COSTS = costs.load()
#: The lowest level of each band.
LEVELS = (1, *(top + 1 for top in COSTS.uppers[:-1]))


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def sent(assets, name, way, kind, level, food=500, phase=0):
    """The errand, sent out from the place's own square on Sosaria with
    nothing added for the walk there, and played to its end. ``food`` each;
    None: what its pack asks for."""
    game, spot = new_game(assets, seed=0), Spot(SOSARIA, *gate(name))
    for m in game.party.members:
        m.character.level, m.character.max_hp, m.hp, m.food = level, 1200, 1200, food or 0
        m.mp = m.gold = m.keys = m.powder = 0
    game.party.x, game.party.y = spot.x, spot.y
    game.party.moon_phase = phase
    first = game.party.members[0]
    if way == "dawn_wizard":
        first.gold, first.powder = 2 * BRIBE, 3
    else:
        first.gold, first.keys = 6 * BRIBE, 8
    player = Player.new(assets, discovery=True)
    player.book.add("town" if way == "talk_locked" else "dawn", spot, 0)
    player.book.add(kind, spot, 0)
    errand = Errand(way, "learn", spot, COSTS.do(player.planner.tree.ways[way].cost, level), out=True)
    if food is None:  # what the planner has the way pack here, short of all of it
        player.planner._look(player._view(game.sm, look(game.sm)), player.book)
        lacks = player.planner._look_at(player.planner.tree.ways[way]).items
        for m in game.party.members:
            m.food = next((ask.at_least for ask in lacks if ask.need == "food"), 30)
    player.planner.errands = [errand]
    while any(e is errand for e in player.planner.errands):
        player.step(game.sm)
        game.sm.update(1 / 60)
    return game, player, errand, spot


@pytest.mark.parametrize(
    "name, way, kind, clues",
    [
        ("BRITISH", "talk_locked", "locked", {"dawn_where"}),
        ("MONTOR_W", "talk_locked", "locked", {"search", "shrines"}),
        ("DAWN", "dawn_wizard", "dawn", {"dig_isles"}),
    ],
)
def test_a_long_visit_is_one_errand_and_its_place_is_crossed_off(assets, name, way, kind, clues):
    """At the level the table gives the least for; it is no longer at any other."""
    key = Player.new(assets).planner.tree.ways[way].cost
    level = min(LEVELS, key=lambda at: COSTS.do(key, at))
    game, player, errand, spot = sent(assets, name, way, kind, level)
    assert [(c.way, c.result) for c in player.choices] == [(way, "done")]
    assert spot not in player.book.spots(kind)
    assert clues <= heard(game) and errand.spent <= errand.budget


def test_dawns_pack_has_food_for_the_longest_wait_at_its_gate(assets):
    """Both moons new are a turn past: nearly a whole round till the gate
    stands again, at Sosaria's rate of food. Nobody comes under the line."""
    game, player, errand, spot = sent(assets, "DAWN", "dawn_wizard", "dawn", 12, food=None, phase=1)
    assert [(c.way, c.result) for c in player.choices] == [("dawn_wizard", "done")]
    assert "dig_isles" in heard(game) and spot not in player.book.spots("dawn")
    assert all(m.food >= player.planner.tree.starving for m in game.party.members)
