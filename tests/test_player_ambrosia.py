"""A party on Ambrosia in trouble (py_exodus/player): the planner names an
errand of Sosaria, and the hands get there by the way out. And a won game is
told as won. In the real game."""
import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, START, TOP_LEVEL, Status
from py_exodus.entities.character import max_hp_at
from py_exodus.entities.stat_targets import stats_short
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.eyes import look
from py_exodus.player.player import Player
from py_exodus.quest.fill import everything
from py_exodus.screens.final import CARD_PANELS, PANEL_Y
from tests.test_hands_ambrosia import AMBROSIA, POND, on_ambrosia
from tests.test_hands_castle import inside, ready  # noqa: F401
from tests.test_hands_go import assets, full, play  # noqa: F401

FRAME = 1 / 60


@pytest.fixture
def there(play, assets):  # noqa: F811
    """The party at the landing at level 9, with gold for a healer or a
    grocer, and a frigate by the shore; and its player."""
    on_ambrosia(play)
    for m in play.party.members:
        m.character.level, m.character.max_hp = 9, max_hp_at(9)
        m.hp, m.food, m.gold, m.mp = m.max_hp, 150, 500, 0
    play.party.dynamic_objects.append({"tile": "frigate", "x": POND[0], "y": POND[1] - 2})
    return play, Player(assets, everything())


def dead(party):
    party.members[0].hp, party.members[0].status = 0, Status.DEAD


def poison(party):
    party.members[0].status = Status.POISONED


def starve(party):
    for m in party.members:
        m.food = 5


def near_death(party):
    party.members[0].hp = 50


@pytest.mark.parametrize("trouble, wanted", ((dead, "alive"), (poison, "cured"), (starve, "food"), (near_death, "hp")))
def test_in_trouble_it_goes_to_sosaria_for_help(there, trouble, wanted):
    play, player = there  # noqa: F811
    trouble(play.party)
    errand = None
    for _ in range(20_000):
        player.step(play.sm)
        play.sm.update(FRAME)
        errand = errand or player.planner.errands[-1]
        if look(play.sm).map_id == SOSARIA:
            break
    assert errand.need == wanted and errand.spot.map_id not in (SOSARIA, AMBROSIA)  # a shop of a town
    assert look(play.sm).map_id == SOSARIA and (play.party.x, play.party.y) == START
    assert [c.result for c in player.choices if c.result.startswith("failed")] == []


def test_a_gate_of_sosaria_is_none_on_ambrosia(there, full):  # noqa: F811
    """Where a town of Sosaria has its gate, Ambrosia has none to go back into."""
    play, player = there  # noqa: F811
    play.party.x, play.party.y = next(at for at in full.ways_in(MAP_NAME_TO_ID["LCB"]))
    assert "at_gate" not in player._view(play.sm, look(play.sm)).signals


def test_a_won_game_is_told_as_won(ready, assets):  # noqa: F811
    """The game sets its flag as the fourth Card goes in: the errand is done,
    and so is the quest."""
    for m, short in zip(ready.party.members, stats_short(ready.party.members)):
        m.character.level = TOP_LEVEL
        for stat, points in short.items():
            setattr(m.character, stat, getattr(m, stat) + points)
        m.mp = m.max_mp
    inside(ready, (CARD_PANELS["love"][0], PANEL_Y))
    player, answer = Player(assets, everything()), None
    for _ in range(20_000):
        answer = player.step(ready.sm)
        ready.sm.update(FRAME)
        if answer in (Done(), Failed("over")):
            break
    assert ready.party.exodus_defeated and answer == Done()
    assert (player.choices[-1].way, player.choices[-1].result) == ("enter_castle", "done")
    assert player.step(ready.sm) == Done()


def test_the_dead_are_told_as_over(there):
    play, player = there  # noqa: F811
    player.step(play.sm)
    for m in play.party.members:
        m.hp, m.status = 0, Status.DEAD
    assert player.step(play.sm) == Failed("over") == player.step(play.sm)
