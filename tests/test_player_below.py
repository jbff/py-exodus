"""The player below ground: the planner's signals and tolls there
(py_exodus/player/view.py), and the two together in the real game, down to
the rod of Kings and out."""
import pytest

from py_exodus.constants import ArmorType, WeaponType
from py_exodus.entities import risk
from py_exodus.entities.character import max_hp_at
from py_exodus.hands.chart import Chart
from py_exodus.hands.dungeon_jobs import VISITS
from py_exodus.hands.eyes import look
from py_exodus.hands.field_jobs import opener_of
from py_exodus.player.player import Player
from py_exodus.player.view import view
from py_exodus.quest import tree
from py_exodus.quest.fill import everything
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.world.dungeon import ROD_HURT
from py_exodus.world.map import DungeonTile
from tests.play_driver import PlaySession
from tests.test_hands_below import Dice, stand
from tests.test_hands_dungeon import DOOR, FIRE, GUST
from tests.test_hands_eyes import PERINIAN, light
from tests.test_hands_lord_british import new_game
from tests.test_player import gives, play, ways

NEAREST_ROD = (PERINIAN, 11, 15, 0)  # from the ladder: the level's other, ROD, is a key farther
BY_THE_ROD = (15, 10, 0)  # a step north of it


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def game(assets):
    """At level 5 with the experience for more: held back for the Mark of
    Kings. Geared, fit, and nothing to buy with; six torches on member 3."""
    game = new_game(assets, 1, exp=600)
    for member in game.party.members:
        c = member.character
        c.level, c.max_hp = 5, max_hp_at(5)
        c.weapon, c.armor = WeaponType.DAGGER, ArmorType.CLOTH
        c.weapons.clear()
        c.armors.clear()
        member.hp, member.gold, member.food, c.torches = c.max_hp, 0, 150, 0
    game.party.members[2].character.torches = 6
    return game


def no_fights(game):
    """Before each look: the dungeon's dice start no fight and dodge every trap."""

    def trouble(sight):
        screen = game.sm.current_screen
        if isinstance(screen, DungeonScreen) and not isinstance(screen.state.rng, Dice):
            screen.state.rng = Dice()

    return trouble


def seen(game, assets):
    return view(look(game.sm), game.party, Chart.full(assets))


# --- the signals ---------------------------------------------------------------


def test_the_dark_is_a_signal_below_ground_only(game, assets):
    assert "dark" not in seen(game, assets).signals  # on Sosaria, where nothing is lit either
    stand(game, BY_THE_ROD)
    assert not look(game.sm).lit and "dark" in seen(game, assets).signals
    light(game)
    assert look(game.sm).lit and "dark" not in seen(game, assets).signals


def test_on_a_strange_wind_the_dark_is_the_winds(game, assets):
    """No torch stays lit there: the dark calls for nothing, and ends a step on."""
    stand(game, (1, 1, 0))
    game.sm.pop_screen()
    game.sm.push_screen(DungeonScreen(party=game.party, map_id=FIRE, asset_mgr=game.asset_mgr))
    state = game.sm.current_screen.state
    state.x, state.y, state.z = GUST
    assert state.current_tile == DungeonTile.WIND_TRAP and not look(game.sm).lit
    assert "dark" not in seen(game, assets).signals


def test_the_trap_toll_reads_the_party_s_level(game, assets):
    """A chest underfoot below ground is the chest signal, with no walk to
    it; its trap is weighed with the bomb of the level it lies on."""
    chests = list(VISITS["raid"](Chart.full(assets).levels, PERINIAN, 8))
    tolls = {}
    for level in (0, 2, 7):
        stand(game, next(at for at in chests if at[2] == level))
        assert "chest" not in seen(game, assets).signals  # in the dark none is seen
        light(game)
        sight = look(game.sm)
        v = seen(game, assets)
        living, opener = sight.living, opener_of(sight)
        hps = [m.hp for m in living.values()]
        tolls[level] = v.tolls["chest_trap"]
        assert "chest" in v.signals and v.tolls["chest_walk"] == 0
        assert tolls[level] == risk.trap(hps, list(living).index(opener), living[opener].disarm, level)
        game.sm.pop_screen()
    hurt = [60] * 4  # under the bomb of every level, and more often under a deeper one's
    assert risk.trap(hurt, 0, 20, 0) < risk.trap(hurt, 0, 20, 2) < risk.trap(hurt, 0, 20, 7)
    assert tolls[0] <= tolls[2] <= tolls[7]


# --- the dark's two ways -------------------------------------------------------


def test_dark_with_a_torch_lights(game, assets):
    """The planner's own way, before anything else: the torch of whoever holds most."""
    stand(game, BY_THE_ROD)
    player = Player(assets, everything())
    given = gives(player)
    keys = play(game.sm, player, 2, no_fights(game))
    assert keys == ["i", "3"] and given[0].does == "ignite"
    play(game.sm, player, 1, no_fights(game))
    assert ways(player) == ["light_torch"] and player.choices[0].result == "done"
    assert look(game.sm).lit and game.party.members[2].character.torches == 5


def test_dark_without_one_leaves(game, assets):
    """No torch in the party: the only way is out, walked in the dark with
    never a turn passed."""
    game.party.members[2].character.torches = 0
    stand(game, BY_THE_ROD)
    player = Player(assets, everything())
    given = gives(player)
    keys = []
    while look(game.sm).place == "dungeon":
        keys += play(game.sm, player, 1, no_fights(game))
        assert len(keys) < 100
    assert given[0].does == "leave" and [o.does for o in given].count("leave") == 1
    assert keys[-1] == "k" and not {"i", "space"} & set(keys) and not look(game.sm).lit
    play(game.sm, player, 1)
    assert ways(player) == ["leave"] and player.choices[0].result == "done"


# --- the Mark of Kings ---------------------------------------------------------


def test_a_party_held_back_takes_the_mark_of_kings(game, assets):
    """From beside Perinian's door: in, a torch lit in the dark, to the rod
    on level 1, each member marked for the rod's hurt, and out again."""
    game.party.x, game.party.y = DOOR.x, DOOR.y + 1
    player = Player(assets, everything())
    given = gives(player)
    keys, hp = [], [m.hp for m in game.party.members]
    while not all(m.marks for m in look(game.sm).members):
        keys += play(game.sm, player, 1, no_fights(game))
        assert len(keys) < 200, keys[-12:]
    sight = look(game.sm)
    assert (sight.map_id, sight.x, sight.y, sight.level) == NEAREST_ROD
    assert [sorted(m.marks) for m in sight.members] == [["kings"]] * 4
    # The rod took its hurt from each (a turn or two of healing since).
    assert all(was - ROD_HURT <= m.hp <= was - ROD_HURT + 2 for m, was in zip(game.party.members, hp))
    assert keys[:2] == ["up", "e"] and keys[2:4] == ["i", "3"] and keys.count("i") == 1
    # The first order was given on Sosaria; the dark came first once inside.
    assert [o.does for o in given] == ["touch", "ignite", "touch"]
    assert ways(player) == ["light_torch", "touch_kings"]
    assert player.choices[1].result == "dropped: another place"
    while look(game.sm).place == "dungeon":
        keys += play(game.sm, player, 1, no_fights(game))
        assert len(keys) < 400, keys[-12:]
    assert ways(player)[:3] == ["light_torch", "touch_kings", "touch_kings"] and player.choices[2].result == "done"
    assert player._now.errand.way == "see_lord_british"  # held back no longer


def test_the_fit_line_is_over_the_rods_hurt():
    """Why touch_kings packs "fit" and no bar of its own (the tree's note)."""
    assert max_hp_at(1) * tree.load().fit // 100 > ROD_HURT
