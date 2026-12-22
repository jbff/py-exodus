"""The long visits, by the player: those behind a town's locked doors and
Dawn's each end in one errand, inside the budget the planner gives it."""
import pytest

from py_exodus.constants import SOSARIA, Profession, Status
from py_exodus.hands.eyes import look
from py_exodus.player.player import Player
from py_exodus.quest import costs
from py_exodus.quest.planner import Errand
from py_exodus.quest.view import Spot
from py_exodus.screens.town import TownScreen
from py_exodus.special_commands import BRIBE
from tests.play_driver import PlaySession
from tests.quest_helpers import gate
from tests.test_hands_dawn import DAWN, heard
from tests.test_hands_lord_british import new_game

COSTS = costs.load()
#: The lowest level of each band.
LEVELS = (1, *(top + 1 for top in COSTS.uppers[:-1]))


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def play_on(game, player, errand):
    """Till the errand is over, or the party, or another errand is on outside."""
    while any(e is errand for e in player.planner.errands) and any(m.hp > 0 for m in game.party.members):
        player.step(game.sm)
        game.sm.update(1 / 60)
        if player.planner.errands[-1:] != [errand] and getattr(game.screen, "map_id", None) == SOSARIA:
            break


def sent(assets, name, way, kind, level, food=500, phase=0, casters=True):
    """The errand, sent out from the place's own square on Sosaria with
    nothing added for the walk there, and played as far as ``play_on`` goes.
    ``food`` each; None: what its pack asks for. Without ``casters`` there is
    nobody to heal or to stop time by magic."""
    game, spot = new_game(assets, seed=0), Spot(SOSARIA, *gate(name))
    for m in game.party.members:
        m.character.level, m.character.max_hp, m.hp, m.food = level, 1200, 1200, food or 0
        m.mp = m.gold = m.keys = m.powder = 0
        m.character.profession = m.character.profession if casters else Profession.FIGHTER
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
    play_on(game, player, errand)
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


def well_out_of_dawn(game, player, errand, spot, ways=()):
    """The wizard heard and everyone out alive, with no errand between but
    those of ``ways``, seen to in Dawn. What ails the party is seen to
    outside; once that is over the errand is done where the party stands,
    with no second visit."""
    assert "dig_isles" in heard(game) and game.screen.map_id == SOSARIA
    assert player.planner.errands[0] is errand and errand.inside is None
    assert {(c.way, c.result) for c in player.choices} == {(way, "done") for way in ways}
    for m in game.party.members:
        m.hp, m.food, m.status = 1200, 500, Status.GOOD
    while any(e is errand for e in player.planner.errands):
        assert getattr(game.screen, "map_id", None) != DAWN
        player.step(game.sm)
        game.sm.update(1 / 60)
    assert [c.result for c in player.choices if c.way == "dawn_wizard"] == ["done"]
    assert spot not in player.book.spots("dawn")


@pytest.mark.parametrize("food", (49, 47))
def test_hunger_in_dawn_calls_nobody_out(assets, food):
    """At the longest wait they come under the starving line in Dawn: with 49
    on the way out, with 47 before the fight. Only the errand that is on stops
    time for the guards, so it is carried through; the food is seen to outside."""
    game, player, errand, spot = sent(assets, "DAWN", "dawn_wizard", "dawn", 12, food=food, phase=1)
    assert all(0 < m.food < player.planner.tree.starving and m.hp > 0 for m in game.party.members)
    assert player.planner.errands[1].emergency == "starving"
    well_out_of_dawn(game, player, errand, spot)


ILL = {"near death": dict(hp=60), "poisoned": dict(status=Status.POISONED), "dead": dict(hp=0, status=Status.DEAD)}


@pytest.fixture
def ill(request, monkeypatch):
    """The second in line, as the fight with the wizard leaves them."""
    ended = TownScreen.end_combat

    def end(screen, *args, **kw):
        ended(screen, *args, **kw)
        for name, value in ILL[request.param].items():
            setattr(screen.party.members[1], name, value)

    monkeypatch.setattr(TownScreen, "end_combat", end)
    return request.param


@pytest.mark.parametrize("ill, casters, ways", [
    ("near death", True, ("cast_heal",)), ("near death", False, ()), ("poisoned", True, ()), ("dead", True, ()),
], indirect=["ill"])  # fmt: skip
def test_whoever_the_fight_in_dawn_hurt_is_seen_to_there(assets, ill, casters, ways):
    """By magic, if there is any, and never at a healer's: the guards are
    after the party, and only the errand that is on stops time for them."""
    game, player, errand, spot = sent(assets, "DAWN", "dawn_wizard", "dawn", 12, casters=casters)
    assert [m.hp > 0 for m in game.party.members] == [True, ill != "dead", True, True]
    well_out_of_dawn(game, player, errand, spot, ways)
