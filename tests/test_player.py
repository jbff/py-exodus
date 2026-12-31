"""The player: the planner and the hands play together, in the real game."""
import importlib.util
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from py_exodus.autoplay.batch import build_party
from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, ArmorType, Status, WeaponType
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.hands import talk_jobs
from py_exodus.hands.answers import Done, Failed, Press
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.jobs import JOBS
from py_exodus.hands.order import Order
from py_exodus.hands.town_jobs import ready
from py_exodus.player import player as player_module
from py_exodus.player.orders import order_for
from py_exodus.player.player import MAPS, Player
from py_exodus.player.view import view
from py_exodus.quest import fill, tree
from py_exodus.quest.book import Book
from py_exodus.quest.clues import FACTS
from py_exodus.quest.fill import everything
from py_exodus.quest.view import DUNGEONS, Spot
from py_exodus.quest.planner import Errand
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.world.loader import load_map
from py_exodus.world.map import DungeonMap
from py_exodus.special_commands import PRAY_SQUARE
from py_exodus.state_machine import StateMachine
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game
from tests.test_hands_talk import into
from tests.test_hands_shops import CLERIC, WEAPONS, carry, party, town
from tests.quest_helpers import GULCH_GROCER

FRAME = 1 / 60
GULCH = GULCH_GROCER  # Death Gulch's grocer, behind a locked door
GULCH_DOOR_X = 33


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


def opening(assets, seed):
    """A new party beside Lord British's castle, monsters about."""
    random.seed(seed)
    party = build_party(world_seed=seed)
    sm = StateMachine(asset_mgr=assets, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=assets))
    return sm, party


def play(sm, player, keys, trouble=lambda sight: None, limit=None):
    """Until so many keys, or the game is over. ``trouble`` sees every look."""
    pressed = []
    for _ in range(limit or 60 * keys):
        trouble(look(sm))
        answer = player.step(sm)
        sm.update(FRAME)
        if isinstance(answer, Press):
            pressed.append(answer.key)
        if len(pressed) == keys or answer == Failed("over"):
            break
    return pressed


def gives(player):
    """Every order the hands are given."""
    given, give = [], player.hands.give

    def logged(order):
        given.append(order)
        give(order)

    player.hands.give = logged
    return given


def ways(player):
    return [c.way for c in player.choices]


# --- what the tree may ask of the hands ----------------------------------------


def test_every_way_has_a_job():
    """The tree refuses one that has none (quest/tree_check)."""
    assert {w.does for w in tree.load().ways.values()} <= set(JOBS)


def test_the_raid_carries_its_depth_into_the_order():
    """The short raid and the exploration of the top keep to the tree's top
    levels; a way with no depth has every level, the order's own."""
    t, at = tree.load(), everything().spots("dungeon")[0]
    depths = {
        way: order_for(Errand(way, "gold", at, 10), t.ways[way], t).depth
        for way in ("raid_short", "explore_dungeon", "raid", "touch_kings", "hunt")
    }
    assert depths == {"raid_short": t.top_levels, "explore_dungeon": t.top_levels, "raid": 8, "touch_kings": 8, "hunt": 8}
    assert Order.depth == DungeonMap.levels == 8
    order = order_for(Errand("raid_short", "gold", at, 10), t.ways["raid_short"], t)
    assert (order.does, order.starving) == ("raid", t.starving)
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order


def test_an_order_carries_the_trees_starving_line_region_and_spare():
    t = tree.load()
    raising = Errand("pay_raise", "alive", GULCH, 10, amount=1)
    order = order_for(raising, t.ways["pay_raise"], t)
    assert order == Order("pay_healer", "alive", GULCH, 1, "healer", starving=t.starving, spare=0, region=t.region, taster=t.taster_pct)
    rations = Errand("grocer", "rations", GULCH, 10, amount=100)
    assert order_for(rations, t.ways["grocer"], t).spare == t.needs["rations"].spare == 10
    starving = next(e for e in t.emergencies if e.id == "starving")
    assert starving.off.at_least == t.starving and ("food", t.starving, "living") in [
        (a.need, a.at_least, a.who) for a in t.ways["rest"].pack
    ]


def test_a_hunt_is_given_where_its_circuit_begins():
    t, ground = tree.load(), everything().spots("ground")[0]
    order = order_for(Errand("hunt", "experience", ground, 10), t.ways["hunt"], t)
    assert order.spot == ground
    assert Order.from_dict(json.loads(json.dumps(order.to_dict()))) == order


# --- a new party ---------------------------------------------------------------


@pytest.mark.parametrize("seed", range(2))
def test_a_new_party_readies_its_gear_then_buys_better_weapons(assets, seed):
    """Its 600 gold buys better weapons before armour and before the hunt."""
    sm, _ = opening(assets, seed)
    player = Player(assets, everything())
    given = gives(player)
    play(sm, player, 300)
    assert [order.does for order in given[:2]] == ["ready", "buy"], player.choices[:2]
    assert (given[1].shop, given[1].need) == ("weapons", "outfitted:weapons")
    assert player.choices[0].result == "done" and player.choices[0].turn == 0
    assert player.choices[0].view["kitted"] is False
    assert "hunting" in player.why().lower() or player.why()


@pytest.mark.parametrize("way, reasons, said", [
    # "Paying a healer, to cure poison, to keep someone alive, to stop the
    # poison, for experience, for a higher level"
    ("pay_cure", ["cured", "dying", "poisoned", "experience", "level"],
     [("Goal", "Higher level"), ("Problem", "Someone dying › Poisoned", "alarm"), ("Need", "Cure"),
      ("Now", "Paying a healer")]),
    # "Hunting near a town, to earn gold, to raise the dead, for experience, for a higher level"
    ("hunt", ["gold", "death", "experience", "level"],
     [("Goal", "Higher level"), ("Problem", "Someone dead", "alarm"), ("Need", "Gold"), ("Now", "Hunting near town")]),
    ("hunt", ["experience", "level"], [("Goal", "Higher level"), ("Need", "Experience"), ("Now", "Hunting near town")]),
    # A hunt for a ship is called one (the user, 2026-12-27).
    ("hunt", ["ship", "at_castle"], [("Goal", "Way to the Castle of Death"), ("Need", "Ship"), ("Now", "Hunting for a ship")]),
    # Poison shows once.
    ("pay_cure", ["cured", "poisoned_held_in", "poisoned", "win"],
     [("Goal", "Fall of Exodus"), ("Problem", "Poisoned", "alarm"), ("Need", "Cure"), ("Now", "Paying a healer")]),
])
def test_the_panel_has_goal_problem_need_and_now(assets, way, reasons, said):
    """The user (2026-12-18): from the least changing to the most, in short
    words; the tree's ``short`` and ``state`` where it has them."""
    player = Player(assets, everything())
    t = player.planner.tree
    nodes = {**t.needs, **{e.id: e for e in t.emergencies}}
    player.planner.reasons = lambda: [nodes[r] for r in reasons]
    player.planner.errands = [Errand(way=way, need=reasons[0], spot=None, steps=0)]
    assert player.said() == said


@pytest.mark.parametrize("facts, way, reasons, under, said, title", [
    # Not heard of: no word of it, and the Need would say the same as the Goal.
    ((), "talk", ["learn", "exotic:weapon"], "dig_weapon", [("Goal", "Find out more"), ("Now", "Talking to the townspeople")],
     "Find out more. Now: talking to the townspeople"),
    ((), "hunt", ["gold", "learn", "exotic:weapon"], "dig_weapon",
     [("Goal", "Find out more"), ("Need", "Gold"), ("Now", "Hunting near town")], "Find out more. Now: hunting near a town"),
    # Digging says nothing of what is dug up.
    (("dig_isles",), "talk", ["learn", "exotic:armour"], "dig_armour",
     [("Goal", "Find out more"), ("Now", "Talking to the townspeople")], "Find out more. Now: talking to the townspeople"),
    # Heard of, but not that they are dug up, and then not where.
    (("exotics",), "talk", ["learn", "exotic:weapon"], "dig_weapon",
     [("Goal", "Exotic weapons"), ("Need", "Find out how"), ("Now", "Talking to the townspeople")],
     "Exotic weapons. Now: talking to the townspeople"),
    (("exotics", "dig", "dig_isles"), "talk", ["learn", "exotic:weapon"], "dig_weapon",
     [("Goal", "Exotic weapons"), ("Need", "Find out where"), ("Now", "Talking to the townspeople")],
     "Exotic weapons. Now: talking to the townspeople"),
    # Told where Dawn is, it knows of nobody there (the user, 2026-12-30).
    (("exotics", "dawn", "dawn_where"), "visit_dawn", ["learn", "exotic:weapon"], "dig_weapon",
     [("Goal", "Exotic weapons"), ("Need", "Find out how"), ("Now", "Visiting Dawn")], "Exotic weapons. Now: visiting dawn"),
    # Nor, once it has seen him, anything but that.
    (("exotics", "dawn", "dawn_where", "dig"), "dawn_wizard", ["learn", "exotic:weapon"], "dig_weapon",
     [("Goal", "Exotic weapons"), ("Need", "Find out how"), ("Now", "Seeking Dawn's wizard")],
     "Exotic weapons. Now: seeking dawn's wizard"),
    # What everybody knows of needs no clue.
    ((), "talk", ["learn", "outfitted:weapons"], "buy_weapons",
     [("Goal", "Weapons"), ("Need", "Find out where"), ("Now", "Talking to the townspeople")],
     "Better weapons. Now: talking to the townspeople"),
])
def test_the_goal_is_nothing_the_party_has_not_heard_of(assets, facts, way, reasons, under, said, title):
    """The user, 2026-12-28: in Discovery the goal said "Exotic weapons" to
    a party that had never heard of them."""
    player = Player.new(assets, discovery=True)
    for fact in facts:
        player.book.learn(fact)
    player.planner.errands = [Errand(way=under, need=n, spot=None, steps=0) for n in reversed(reasons)]
    player.planner.errands[-1].way = way
    assert (player.said(), player.why()) == (said, title)


def test_the_panel_before_any_errand(assets):
    assert Player(assets, everything()).said() == [("Goal", ""), ("Need", ""), ("Now", "")]


def test_the_same_seed_presses_the_same_keys(assets):
    runs = []
    for _ in range(2):
        sm, _ = opening(assets, 3)
        runs.append(play(sm, Player(assets, everything()), 1500))
    assert runs[0] == runs[1] and len(runs[0]) == 1500


# Each a moment with no question on the screen: one half answered is escaped
# after loading, and the command given anew.
@pytest.mark.parametrize("seed, at", [(0, 150), (1, 403), (2, 777)])
def test_saved_and_loaded_the_same_keys_follow(assets, seed, at):
    sm, _ = opening(assets, seed)
    whole = play(sm, Player(assets, everything()), at + 600)
    sm, _ = opening(assets, seed)
    player = Player(assets, everything())
    first = play(sm, player, at)
    assert player._now is not None  # in the middle of an order
    saved = json.loads(json.dumps(player.to_dict()))
    loaded = Player.from_dict(saved, assets)
    assert json.loads(json.dumps(loaded.to_dict())) == saved
    assert first + play(sm, loaded, 600) == whole


def test_an_errand_packed_again_never_gets_its_old_order_back(assets):
    """Not even with the party on the map where the order was given: its
    memory is of before the packing. And a game saved by an older version,
    which kept that map, still loads."""
    sm, _ = opening(assets, 0)
    player = Player(assets, everything())
    play(sm, player, 3)
    left = player._now
    old = player.to_dict()
    old["outs"][0]["map_id"] = SOSARIA
    assert Player.from_dict(json.loads(json.dumps(old)), assets)._now.order.to_dict() == left.order.to_dict()
    left.errand.inside = MAP_NAME_TO_ID["MOON"]  # interrupted there, and relieved here
    play(sm, player, 1)
    assert player.choices[0].result == "dropped" and player._now.errand.way == left.errand.way
    assert player._now.errand is not left.errand and player._now.order is not left.order


def test_the_planner_counts_the_games_turns_and_a_budget_the_keys(assets):
    """What failed is set aside for ten times a price in turns (the user,
    2026-12-26): the keys of a menu pass none."""
    (sm, party), player = opening(assets, 3), Player.new(assets)
    player.step(sm)
    began, keys = party.moves, len(play(sm, player, 150))
    turns = party.moves - began
    assert player.planner.to_dict()["clock"] in (turns, turns - 1) and turns < keys == 150


def test_a_discovery_game_saved_and_loaded_is_the_same(assets):
    sm, _ = opening(assets, 0)
    whole = play(sm, Player.new(assets, discovery=True), 500)
    assert len(whole) == 500  # it plays
    sm, _ = opening(assets, 0)
    player = Player.new(assets, discovery=True)
    first = play(sm, player, 200)
    while player.hands._command is not None:  # saved between two commands, as the game saves
        first += play(sm, player, 1)
    saved = json.loads(json.dumps(player.to_dict()))
    loaded = Player.from_dict(saved, assets)
    assert json.loads(json.dumps(loaded.to_dict())) == saved  # Book, Chart and Levels
    assert None in saved["chart"][str(SOSARIA)]  # not the full one
    assert first + play(sm, loaded, 500 - len(first)) == whole


def test_a_save_from_before_the_chart_was_kept_loads_with_the_full_one(assets):
    saved = Player.new(assets).to_dict()
    del saved["chart"], saved["levels"]
    loaded = Player.from_dict(json.loads(json.dumps(saved)), assets)
    assert None not in loaded.chart.land(SOSARIA) and loaded.chart.levels.plan_known(DUNGEONS[0], 0)


def test_no_table_is_saved(assets):
    saved = Player.new(assets, discovery=True).to_dict()
    assert saved.keys() == {"planner", "book", "choices", "outs", "now", "turn", "chart", "levels", "lots"}
    assert saved["levels"].keys() == {"tiles", "plans", "words", "rods"}


# --- an emergency in the middle of an errand -----------------------------------


def bare_in_moon(assets):
    """Everyone uses a weapon but the Wizard, who has none to use: the
    planner sends them to Moon's smith for one."""
    game = new_game(assets, 1, exp=0)
    party(game, (150,) * 4, (400, 0, 0, 0))
    for i, m in enumerate(game.party.members):
        m.character.weapon = WeaponType.NONE if i == 3 else WeaponType.DAGGER
        m.character.armor = ArmorType.CLOTH
        m.character.weapons.clear()
        m.character.armors.clear()
    cleric = game.party.members[CLERIC].character
    cleric.max_mp = cleric.mp = 99  # cures on the spot
    town(game, WEAPONS[0], away=6)
    return game


def poison(game):
    game.party.members[0].character.status = Status.POISONED


def at_the_counter(game, struck):
    """Two squares from the keeper, with the counter between."""
    def trouble(sight):
        keepers = [f for f in sight.figures if f.shop]
        near = any(max(abs(f.x - sight.x), abs(f.y - sight.y)) == 2 for f in keepers)
        if not struck and sight.waiting == "command" and sight.place == "town" and near:
            struck.append(1)
            poison(game)
    return trouble


def in_a_question(game, struck):
    def trouble(sight):
        if not struck and sight.waiting == "question" and sight.place == "town":
            struck.append(1)
            poison(game)
    return trouble


@pytest.mark.parametrize("when", [at_the_counter, in_a_question])
def test_an_emergency_at_the_smiths_and_the_errand_is_gone_back_to(assets, when):
    game = bare_in_moon(assets)
    player = Player(assets, everything())
    given, struck = gives(player), []
    play(game.sm, player, 400, when(game, struck), limit=20000)
    assert struck and ways(player)[:2] == ["cast_cure", "buy_weapons"], player.choices
    assert [c.result for c in player.choices[:2]] == ["done", "done"]
    buy = given[0]
    assert buy.does == "buy" and given[1].does == "cast"
    assert given[2] is buy  # its order back, memory and all
    assert game.party.members[3].character.weapon != WeaponType.NONE


def test_poison_behind_a_door_and_the_food_is_gone_back_to(assets):
    """Poison first: it takes a hit point a turn, hunger five in ten. The cure
    is cast behind the door, and the grocer for the starving goes on."""
    game = new_game(assets, 1, exp=0)
    party(game, (20,) * 4, (2000, 0, 0, 0))
    carry(game, "keys", 1, 0, 0, 0)
    cleric = game.party.members[CLERIC].character
    cleric.max_mp = cleric.mp = 99
    town(game, GULCH, away=51)
    player = Player(assets, everything())
    given, struck = gives(player), []

    def trouble(sight):
        if not struck and sight.map_id == GULCH.map_id and sight.x > GULCH_DOOR_X and sight.waiting == "command":
            struck.append(1)
            poison(game)

    play(game.sm, player, 400, trouble, limit=20000)
    assert struck and ways(player)[:2] == ["cast_cure", "grocer"], player.choices
    assert given[2] is given[0]  # the grocer for starving: an emergency too
    assert [c.result for c in player.choices[:2]] == ["done", "done"]


def test_what_is_said_as_an_emergency_breaks_in_is_noted_all_the_same(assets):
    """The planner goes on to the cure in the very look that shows the line:
    it still answers the talk (discovery seed 808 lost one of the four who
    stand round the circle to hunger, and never learned the word)."""
    game = new_game(assets, 4, exp=0)
    party(game, (900,) * 4, (0,) * 4)
    cleric = game.party.members[CLERIC].character
    cleric.max_mp = cleric.mp = 99
    yew = MAP_NAME_TO_ID["YEW"]
    book, gate = fill.new(), into(game, yew)
    for kind in ("town", "untalked"):
        book.add(kind, gate)
    book.note_heard(yew, {n.number for n in load_map(yew, assets).npcs if Book.CIRCLE_SAID not in (n.conversation or "")})
    game.screen.avatar_x, game.screen.avatar_y = PRAY_SQUARE  # in the middle of the four
    player, broken = Player(assets, book, Chart.blank(assets)), []

    def trouble(_):
        sight = player.hands.look(game.sm)  # with what was said
        here = (sight.x, sight.y)
        if sight.waiting == "command" and talk_jobs.said(sight, Book.CIRCLE_SAID) and here not in broken:
            broken.append(here)
            cleric.mp = 99
            poison(game)

    given = gives(player)
    play(game.sm, player, 1500, trouble, limit=20000)
    assert len(broken) == 4 and [o.does for o in given].count("cast") >= 4, player.choices
    assert book.spots("circle") == (Spot(yew, *PRAY_SQUARE),)


# --- what the player decides on its own: nothing but these ---------------------


def test_a_sale_that_sells_nothing_is_not_ordered_again(assets, monkeypatch):
    """Near death, broke and out of magic, and the planner believes there is a
    spare to sell; the hands find none. Each smith is tried once by each way
    to a sale, for no key: the failed way is set aside there, as every failed
    way is. (Once healed by spell out of near death, the sale that is not
    "though near death" is another way, cheaper than a hunt that must heal
    first.)"""
    game = bare_in_moon(assets)
    party(game, (10,) * 4, (0, 0, 0, 0))
    game.party.members[CLERIC].character.mp = 0
    for m in game.party.members:
        m.hp = m.max_hp // 5
    real = player_module.view
    monkeypatch.setattr(player_module, "view", lambda sight, p, *how: _with_spares(real(sight, p, *how)))
    player = Player(assets, everything())
    play(game.sm, player, 300, limit=20000)
    sales = [c for c in player.choices if c.way.startswith("sell")]
    assert sales and all(c.result == "failed: nothing changed" and c.keys == 0 for c in sales), player.choices
    tried = {(c.way, c.spot) for c in sales}
    assert len(tried) == len(sales) <= 2 * len(everything().spots("weapons")), player.choices
    # Then it hunts, walking its round, and heals as the magic for a heal
    # comes back. (Its food does not last a hunt and it has nothing to buy any
    # with: it hunts with the food it has, healed first all the same.)
    after = player.choices[player.choices.index(sales[-1]) + 1 :]
    assert after and {c.way for c in after} == {"cast_heal"}, player.choices
    assert player._now.errand.way.startswith("hunt"), player.choices


def _with_spares(v):
    from dataclasses import replace

    return replace(v, spares=frozenset({"weapons"}))


class Barred:
    """Hands whose way is always barred."""

    def __init__(self, why):
        self.why, self.given = why, []

    def give(self, order):
        self.given.append(order)

    def fights_on(self, sm):
        return False

    def look(self, sm):
        return look(sm)

    def note(self, sight):
        pass

    def step(self, sm, sight):
        return Failed(self.why)

    def stop(self, sm):
        pass


def test_the_player_and_the_hands_share_one_look_a_step(assets, monkeypatch):
    looks = []
    monkeypatch.setattr("py_exodus.hands.hands.look", lambda *a: looks.append(a) or look(*a))
    sm, _ = opening(assets, 0)
    player = Player(assets, everything())
    for n in range(1, 4):
        assert isinstance(player.step(sm), Press)
        assert len(looks) == n


def test_a_fight_looked_at_when_something_is_new_is_the_same_fight(assets, monkeypatch):
    """Nothing is missed in the frames that are not looked at: every frame has
    the answer it had, and the party ends as it did."""

    def played(watched):
        with monkeypatch.context() as patch:
            if watched:
                patch.setattr(Hands, "fights_on", lambda self, sm: False)
            looks, frames = [], []
            patch.setattr("py_exodus.hands.hands.look", lambda *a: looks.append(a) or look(*a))
            sm, party = opening(assets, 0)
            player = Player(assets, everything())
            for _ in range(6000):
                answer = player.step(sm)
                frames.append((str(answer), type(sm.current_screen).__name__, party.moves, tuple(m.hp for m in party.members)))
                sm.update(1 / 60)
            return frames, len(looks), player.book.to_dict()

    (every, all_looks, book), (some, looks, same_book) = played(True), played(False)
    assert some == every and same_book == book
    assert any(screen == "CombatScreen" for _, screen, *_ in every) and looks < all_looks


@pytest.mark.parametrize("why", ["in the way", "no headway", "shut"])
def test_a_barred_way_has_failed_at_once(assets, why):
    """The hands' tries and Go's headway are the only counts: the player
    orders nothing again, and the planner chooses afresh."""
    sm, _ = opening(assets, 0)
    player = Player(assets, everything())
    player.hands = Barred(why)
    player.step(sm)
    assert player.choices[0].result == f"failed: {why}"
    assert player.hands.given[1] is not player.hands.given[0]  # a new errand's order


@pytest.mark.parametrize("why, here", [("in the way", True), ("no way", False)])
def test_a_failure_where_the_party_stands_is_told_as_such(assets, why, here):
    """Seeds 8 and 12: a monster on the next square in a shot's reach is no
    fault of the place the errand went to, so no spot is set aside for it."""
    sm, _ = opening(assets, 0)
    player = Player(assets, everything())
    player.hands = Barred(why)
    while not any(c.spot for c in player.choices):
        player.step(sm)
    went = next(c for c in player.choices if c.spot)
    stood = {way: stood for way, spot, stood, *_ in player.planner.to_dict()["aside"]}
    assert stood[went.way] == here


def test_kitted_agrees_with_the_hands_ready(assets):
    """The planner orders "ready" exactly while the hands would do something."""
    r, met, chart = random.Random(5), 0, Chart.full(assets)
    weapons, armours = list(WeaponType), list(ArmorType)
    for _ in range(60):
        game = new_game(assets, 1, exp=0)
        for m in game.party.members:
            c = m.character
            c.weapons.clear()
            c.armors.clear()
            c.weapon, c.armor = WeaponType.DAGGER, ArmorType.CLOTH
            if r.random() < 0.2:
                c.weapon, c.armor = r.choice(weapons), r.choice(armours)
            if r.random() < 0.2:
                c.weapons[r.choice(weapons[1:])] = 1
            if r.random() < 0.2:
                c.armors[r.choice(armours[1:])] = 1
        sight = look(game.sm)
        done = ready(Order("ready", "kitted", None), sight, None) == Done()
        assert view(sight, game.party, chart).kitted == done
        met += done
    assert 5 < met < 55


# --- random trouble ------------------------------------------------------------


def _state(party, sight):
    return (sight.map_id, sight.x, sight.y) + tuple((m.hp, m.mp, m.food, m.gold, m.exp) for m in party.members)


def troubled_game(assets, seed, keys=3000):
    """Fights, people moved, gold stolen, poison and a death at random. No
    exception; never 500 turns without a change; the planner is asked only
    on a map."""
    sm, party = opening(assets, seed)
    player = Player(assets, everything())
    r = random.Random(seed)
    asked = player.planner.now

    def now(*args):
        assert look(sm).place in MAPS
        return asked(*args)

    player.planner.now = now
    state, since, pressed, sight = None, 0, 0, look(sm)
    for _ in range(60 * keys):
        sight = look(sm)
        if sight.over:
            break
        if _state(party, sight) != state:
            state, since = _state(party, sight), sight.turn
        assert sight.turn - since < 500, (seed, player.choices[-5:])
        if r.random() < TROUBLE:
            _trouble(r, sm, party, sight)
        answer = player.step(sm)
        if isinstance(answer, Press):
            pressed += 1
            if pressed == keys:
                break
        sm.update(FRAME)
    return player, pressed, sight.over


TROUBLE = 0.001  # a chance at each look: some three times in a thousand keys
#: What comes, as often as it is named.
KINDS = (0, 0, 0, 1, 1, 1, 2, 3, 3, 4)


def _trouble(r, sm, party, sight):
    members = party.members
    kind = r.choice(KINDS)
    if kind == 0 and sight.place == "surface" and sight.waiting == "command":
        PlaySession.enter_combat(_Session(sm, party), r.choice(["orc", "goblin", "skeleton"]), monster_count=r.randint(1, 3))
    elif kind == 1 and sight.place == "town":
        for p in sm.current_screen.game_map.npcs:
            p.x, p.y = p.x + r.choice((-1, 0, 1)), p.y + r.choice((-1, 0, 1))
    elif kind == 2:
        for m in members:
            m.gold = 0
    elif kind == 3:
        r.choice([m for m in members if not m.is_disabled()] or members).character.status = Status.POISONED
    elif kind == 4 and sum(not m.is_disabled() for m in members) > 1:
        m = r.choice([m for m in members if not m.is_disabled()])
        m.character.status, m.hp = Status.DEAD, 0


class _Session:
    """What ``PlaySession.enter_combat`` needs of a session."""

    def __init__(self, sm, party):
        self.sm, self.party, self.asset_mgr = sm, party, sm.asset_mgr

    def _drain(self, screen=None):
        pass


@pytest.mark.parametrize("seed", range(4))
def test_random_trouble(assets, seed):
    """Fifty games of 3,000 keys were run once (see the task's report); the
    suite plays four, for time."""
    player, pressed, over = troubled_game(assets, seed)
    assert player.choices and (pressed == 3000 or over)


# --- the opening, to watch (scripts/watch_ap2.py) -------------------------------

WATCH = Path(__file__).resolve().parent.parent / "scripts" / "watch_ap2.py"


@pytest.fixture(scope="module")
def watch():
    spec = importlib.util.spec_from_file_location("watch_ap2_script", WATCH)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


@pytest.fixture(scope="module")
def short_game(assets, watch):
    """The seed, 7, is arbitrary: any seed whose game reaches level 2 will
    do, and which game that is changes as play does."""
    said = []
    args = watch.arguments(["--seed", "7", "--level", "2", "--headless"])
    return watch.opening(7, args, assets, lambda sm, pressed: None, said.append), said


def test_the_kit_is_had_as_the_tree_asks_for_it(assets, watch):
    """``--kit``: each Mark on everyone and each Exotic held, with the turn."""
    session = PlaySession(assets).start(party=build_party())
    party, game = session.party, watch.Game(0)
    player = Player(assets, everything())
    watch._have(game, player, session.sm, watch.KIT)
    assert game.kit == {}
    party.moves = 70
    for m in party.members:
        m.marks[watch.MARKS.index("fire")] = True
    watch._have(game, player, session.sm, watch.KIT)
    party.moves = 90
    party.members[0].marks[watch.MARKS.index("kings")] = True  # not on everyone
    watch._have(game, player, session.sm, watch.KIT)
    assert game.kit == {"mark:fire": 70} and set(game.kit) < set(watch.KIT)
    assert "fire 70" in watch.line(game)


def test_a_game_for_the_win_tells_the_cure_the_cards_and_the_trips(assets, watch):
    """``--win``: the needs of the tree again, and what each trip bought."""
    assert all(need in tree.load().needs for need in watch.WIN)
    session = PlaySession(assets).start(party=build_party())
    party, game, player = session.party, watch.Game(0), Player(assets, everything())
    healer, before = max(party.members, key=lambda m: m.wisdom), watch._short(party)
    healer.character.wisdom += 45
    healer.cards[CARD_SLOTS.index("love")], party.moves = 1, 80
    watch._have(game, player, session.sm, watch.WIN)
    assert set(game.kit) == {"cure_learnt", "card:love"} and before - watch._short(party) == 45
    game.trips.append((80, 45, 4500))
    assert "cure_learnt 80" in watch.line(game) and "45 for 4,500 gold at 80" in watch.line(game)
    assert watch.arguments(["--win"]).turns == watch.WIN_TURNS and watch.arguments([]).turns == watch.TURNS


def test_a_discovery_game_for_the_win_prints_its_book_by_page(assets, watch):
    """Each fact with its line, place and turn, and each place with its turn."""
    book, chart, yew, grey = Book(), Chart.full(assets), MAP_NAME_TO_ID["YEW"], MAP_NAME_TO_ID["GREY"]
    book.learn("pray", "<PRAY> FOR THE INVOCATION", Spot(yew, 3, 4), 900)
    book.learn("bribe", "<BRIBE> GUARDS", Spot(grey, 1, 2), 70)
    book.add("town", Spot(SOSARIA, *chart.ways_in(yew)[0]), 12)
    book.add("untalked", Spot(SOSARIA, *chart.ways_in(yew)[0]), 12)
    book.add("dungeon", Spot(SOSARIA, *chart.ways_in(MAP_NAME_TO_ID["FIRE"])[0]), 45)
    book.add_gate(3, Spot(SOSARIA, 9, 9), 60)
    book.add("rod:fire", Spot(MAP_NAME_TO_ID["FIRE"], 5, 6, 7), 800)
    lines = watch.pages(book, chart)
    assert lines[0] == f"  the Book: 2 of {len(FACTS)} facts"
    heard = [line for line in lines if "heard" in line and "never" not in line]  # as they were heard
    assert ["<BRIBE> GUARDS" in heard[0], "<PRAY> FOR THE INVOCATION" in heard[1]] == [True, True]
    assert "Yew (3,4)" in heard[1] and "turn 900" in heard[1]
    assert next(line for line in lines if "never heard" in line).count(",") == len(FACTS) - 3
    text = "\n".join(lines)
    for said in ("town Yew", "turn 12", "dungeon Dungeon of Fire", "turn 45", "moongate:3", "turn 60", "rod:fire", "level 8"):
        assert said in text, said
    assert "untalked: 1 left" in text


def test_the_book_is_printed_for_discovery_and_the_win_only(assets, watch):
    def printed(*flags):
        said = []
        args = watch.arguments(["--turns", "5", "--headless", *flags])
        game = watch.opening(1, args, assets, lambda sm, pressed: None, said.append)
        assert all(line in said for line in game.book)
        return bool(game.book)

    assert printed("--discovery", "--win") and not printed("--win") and not printed("--discovery")


def test_a_short_game_ends_at_level_2(short_game):
    game, said = short_game
    living = [level for level in game.levels.split("/") if level != "dead"]
    assert game.end == "reached" and sum(int(level) >= 2 for level in living) >= 3
    assert game.choices[0].way == "ready" and any(c.way == "rise_early" for c in game.choices)
    lines = [line for line in said if line.startswith("  turn")]
    assert len(lines) == len(game.choices)  # a line an errand
    assert "levels" in lines[0] and "gold" in lines[0] and game.choices[0].result in lines[0]
    assert said[-1] == game.state and "KUMPAN" in game.state  # the party at the end
    # What each errand did: those that ended, and any still open at the end.
    assert [(o["way"], o["result"]) for o in game.outings[: len(game.choices)]] == [
        (c.way, c.result) for c in game.choices
    ]
    assert all(o["result"] == "over" for o in game.outings[len(game.choices) :])
    ready = game.outings[0]
    assert ready["gold"] == 0 and ready["died"] == 0 and ready["level"] == 1 and ready["keys"] == game.choices[0].keys
    hunts = [o for o in game.outings if o["way"] == "hunt" and o["result"] == "done"]
    assert hunts and sum(o["exp"] for o in hunts) > 0


def test_the_totals_add_up(assets, watch, short_game):
    game, _ = short_game
    args = watch.arguments(["--seed", "2", "--turns", "300", "--headless"])
    cut_short = watch.opening(2, args, assets, lambda sm, pressed: None)
    assert cut_short.end == "neither" and cut_short.turns >= 300
    dead = watch.Game(9, "dead", turns=500, deaths=["orc", "orc", "hunger", "acid trap"])
    games = [game, cut_short, dead]
    out = watch.totals(games).splitlines()
    assert out[0] == "3 games: 1 reached, 1 dead, 1 neither"
    assert "deaths: 4" in out and "     2 orc" in out
    choices = [c for g in games for c in g.choices]
    assert f"errands: {len(choices):,}, the commonest:" in out
    failed = [c for c in choices if c.result.startswith("failed")]
    shares = [line for line in out if line.startswith("  ") and line.rstrip().endswith(")") and "%" in line]
    assert sum(int(line.rsplit("(", 1)[1].rstrip(")").replace(",", "")) for line in shares) == len(failed)
    assert all(watch.line(g).startswith(f"seed {g.seed:>3}: {g.end}") for g in games)


@pytest.mark.parametrize("words, food, poisoned, pirate, cause", [
    (["Pass", "STARVING!"], 0, False, (2, 2), "hunger"),  # the game's word, though a pirate is in reach
    (["Pass", "POISON!"], 40, True, (0, 3), "poison"),
    (["Pass"], 40, False, (3, 0), "shot by a pirate"),
    (["Pass"], 40, False, (-2, -2), "shot by a pirate"),
    (["Pass"], 40, False, (2, 1), "outside a fight (pass)"),  # no shot flies there
    (["Pass"], 40, False, (4, 4), "outside a fight (pass)"),  # out of reach
    (["GET CHEST!", "BOMB TRAP!"], 40, False, (1, 1), "bomb trap"),
    (["Pass", "GET CHEST!"], 40, False, None, "a chest's trap"),
])
def test_what_killed_a_member_outside_a_fight(watch, words, food, poisoned, pirate, cause):
    party = build_party()
    member = party.members[0]
    deaths = watch.Deaths(party)
    member.food = food
    member.character.status = Status.POISONED if poisoned else Status.GOOD
    pirates = [{"tile_name": "pirate", "x": party.x + pirate[0], "y": party.y + pirate[1]}] if pirate else []
    screen = SimpleNamespace(text_log=SimpleNamespace(lines=words), creatures=pirates)
    sm = SimpleNamespace(screen_stack=[screen])
    deaths.look(sm)
    member.character.status, member.character.hp = Status.DEAD, 0
    deaths.look(sm)
    assert deaths.causes == [cause]


def test_watching_writes_nothing_to_the_users_saves(tmp_path):
    """The saves folder is one made for the run, under the temp folder, and
    gone when the run ends; the user's own (``PY_EXODUS_SAVE_DIR``, or the
    one in the home folder) is never touched."""
    home, saves, temp = tmp_path / "home", tmp_path / "saves", tmp_path / "temp"
    for folder in (home, saves, temp):
        folder.mkdir()
    env = {**os.environ, "HOME": str(home), "XDG_DATA_HOME": str(home / "data"),
           "PY_EXODUS_SAVE_DIR": str(saves), "TMPDIR": str(temp), "SDL_VIDEODRIVER": "dummy"}
    run = subprocess.run(
        [sys.executable, str(WATCH), "--seed", "12", "--level", "2", "--headless"],
        env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    assert "1 reached" in run.stdout
    assert not any(home.rglob("*")) and not any(saves.rglob("*"))
    load = f"import importlib.util as u, os; s = u.spec_from_file_location('w', {str(WATCH)!r}); " \
        "s.loader.exec_module(u.module_from_spec(s)); print(os.environ['PY_EXODUS_SAVE_DIR'])"
    told = subprocess.run([sys.executable, "-c", load], env=env, capture_output=True, text=True)
    assert Path(told.stdout.strip()).parent == temp  # what the game is told
    assert told.stdout.strip().startswith(str(temp / "py-exodus-"))
    assert not any(temp.iterdir())  # and gone when the run ends


def test_an_outing_keeps_what_happened_while_it_was_the_order(watch):
    """An emergency breaks in: what it does is not the hunt's, what the hunt
    did up to then is, the fall to a quarter too. Then the hunt goes on."""
    member = SimpleNamespace(level=1, hp=100, max_hp=100, food=50, exp=0, status=SimpleNamespace(name="GOOD"),
                             is_disabled=lambda: False, torches=3, keys=0, gems=0, powder=0)
    party = SimpleNamespace(members=[member], gold=10, moves=0)
    hunt, heal = (SimpleNamespace(turn=0, errand=SimpleNamespace(way=w, spot=None, need="exp", emergency="", steps=5, spent=k, budget=200),
                                  view={"at": [1, 1], "ship": False}, keys=k) for w, k in (("hunt", 9), ("cast_heal", 1)))
    player = SimpleNamespace(_now=hunt, _outs=[hunt, heal], book=SimpleNamespace(facts=()),
                             planner=SimpleNamespace(tree=tree.load(), _travel=lambda spot, kind: 0))
    outings = watch.Outings(party, player)
    outings.look()
    party.moves, party.gold, member.hp, member.exp = 5, 40, 20, 8  # the hunt's fight
    outings.look()
    player._now = heal
    outings.look()
    party.moves, member.hp = 6, 90  # the emergency's heal
    outings.look()
    player._now, player._outs = hunt, [hunt]
    outings.look()
    outings.ended(watch.Choice(0, "cast_heal", "hp", None, "", "done", 1, {}))
    party.moves, party.gold, member.torches = 9, 30, 1  # and the hunt's own spending
    outings.over()
    heal_, hunt_ = outings.done
    assert (heal_["way"], heal_["turns"], heal_["hp"], heal_["healed"], heal_["hurt"]) == ("cast_heal", 1, 70, 70, 0)
    assert (hunt_["way"], hunt_["result"], hunt_["keys"]) == ("hunt", "over", 9)
    assert (hunt_["turns"], hunt_["gold"], hunt_["hp"], hunt_["exp"], hunt_["hurt"]) == (8, 20, -80, 8, 1)
    assert (hunt_["keys"], hunt_["supplies"]["torches"], hunt_["estimate"], hunt_["until"]) == (9, -2, 5, 9)


def test_the_figures_of_the_opening(short_game):
    """Deaths by cause, and the cost rows of the errands it ran."""
    path = WATCH.parent / "opening_figures.py"
    spec = importlib.util.spec_from_file_location("opening_figures_script", path)
    figures = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(figures)
    game, _ = short_game
    dead = SimpleNamespace(dead=[{"cause": "orc", "level": 1, "hp_errand": 40, "hp_fight": 30, "healer": 12,
                                  "gold": 90, "way": "hunt", "emergency": None}])
    table = figures.deaths([game, dead]).splitlines()
    assert table[2] == "| a fight: orc | 1 | 1 | 1 | 40 | 30 | 12 | 90 | hunt 1 |"
    rows = figures.rows([game])
    hunts = [o for o in game.outings if o["way"] == "hunt" and o["keys"] > 0 and o["level"] <= figures.TOP]
    assert rows["hunt"]["n"] == len(hunts) > 0  # those an emergency broke into too
    assert rows["hunt"]["rate"] == round(1000 * sum(o["gold"] for o in hunts) / sum(o["steps"] for o in figures.outings([game])["hunt"]))
    assert set(rows) <= set(figures.KEYS)



# --- under fire (py_exodus/hands/fire.py) ----------------------------------------


@pytest.mark.parametrize("shooter, tiles, hits", [
    ((0, 3), {}, True),  # three squares straight
    ((-2, -2), {}, True),  # on the diagonal
    ((3, -3), {}, True),
    ((0, 4), {}, False),  # too far
    ((1, 2), {}, False),  # no shot flies there
    ((0, 3), {(0, 1): "mountains"}, False),  # the mountain stops it
    ((3, 3), {(1, 1): None}, False),  # a square the party does not see stops it
])
def test_what_a_shot_can_reach(assets, shooter, tiles, hits):
    from py_exodus.hands.eyes import Figure
    from py_exodus.hands.fire import in_reach

    here = (40, 40)
    seen = {(here[0] + dx, here[1] + dy): "grass" for dx in range(-5, 6) for dy in range(-5, 6)}
    for (dx, dy), tile in tiles.items():
        if tile is None:
            del seen[here[0] + dx, here[1] + dy]
        else:
            seen[here[0] + dx, here[1] + dy] = tile
    pirate = Figure("pirate", here[0] + shooter[0], here[1] + shooter[1], hostile=True)
    sight = SimpleNamespace(figures=(pirate, Figure("orc", 41, 41, hostile=True)), seen=seen, map_id=SOSARIA)
    assert in_reach(sight, here, Chart.blank(assets)) == hits


@pytest.mark.parametrize("shooter, hits", [
    ((0, -4), True),  # it steps to three squares off, then fires
    ((1, -4), True),  # a diagonal step brings it into line
    ((2, -5), False),  # one step is not enough
    ((1, -2), True),  # it steps beside the party and fires from there
    ((1, -1), False),  # beside the party, it fights instead
    ((0, -1), False),
])
def test_a_shooter_steps_before_it_fires(assets, shooter, hits):
    """The game moves each monster toward the party before a pirate fires
    (``_update_creatures``), a pass included: the shore runs east and west
    through the party's square, the sea to the north."""
    from py_exodus.hands.eyes import Figure
    from py_exodus.hands.fire import in_reach

    here = (40, 40)
    seen = {(here[0] + dx, here[1] + dy): "water" if dy < 0 else "grass" for dx in range(-5, 6) for dy in range(-5, 6)}
    pirate = Figure("pirate", here[0] + shooter[0], here[1] + shooter[1], hostile=True)
    sight = SimpleNamespace(figures=(pirate,), seen=seen, map_id=SOSARIA)
    assert in_reach(sight, here, Chart.blank(assets)) == hits


def _shooter_by(assets, seed, at, shooter, hp, mp=None):
    """A party on Sosaria with one shooter about and no other monster."""
    sm, party = opening(assets, seed)
    screen = sm.current_screen
    screen.random_encounters_enabled = False
    screen._spawn_wandering_creature = lambda: None
    party.x, party.y = at
    name, x, y = shooter
    screen.creatures = [{"name": name.title(), "tile_name": name, "tile": name, "variant": 0, "x": x, "y": y}]
    for m in party.members:
        m.max_hp, m.hp = 150, hp
        m.mp = m.mp if mp is None else mp
        m.character.weapons.clear()  # nothing to ready first
        m.character.armors.clear()
        m.gold = 0  # nothing to buy: a hurt party would rest
    return sm, party


CHEST_WAYS = {"cast_open", "open_by_hand"}


@pytest.mark.parametrize("hp, food, taken, engaged", [
    (300, 150, False, True),  # no emergency: the pirate, by the coast, is engaged first (the user, 2026-12-23)
    (100, 150, False, False),  # two shots could kill: neither the pirate (2026-12-25) nor the chest in its reach
    (100, 0, True, False),  # but not when the danger needs its gold: starving, it is walked to
])
def test_a_chest_in_a_shooters_reach_is_weighed(assets, hp, food, taken, engaged):
    """Under the bay north of Yew, a chest two squares up the shore, both in
    the reach of the pirate at (26, 6). The view prices the walk and the
    trap by the game's odds (entities/risk.py); the planner weighs them
    against the chest's gold, and in an emergency that needs the gold goes
    all the same (the user: a chance of death beats a sure one)."""
    from py_exodus.entities import risk
    from py_exodus.entities.upkeep import chest_gold_hand

    sm, party = _shooter_by(assets, 3, (26, 10), ("pirate", 26, 6), hp, mp=20)  # magic for the chest spell
    party.dynamic_objects[:] = [{"tile": "chest", "x": 26, "y": 8}]
    for m in party.members:
        m.max_hp, m.food = 300, food
    player = Player(assets, everything())
    seen = player._view(sm, look(sm))
    assert "chest" in seen.signals and set(seen.tolls) == {"chest_walk", "chest_trap"}
    assert seen.tolls["chest_walk"] == risk.shots([hp] * 4, 3)
    assert risk.worth(sum(seen.tolls.values()), chest_gold_hand()) == (hp == 300)
    player.step(sm)
    ways = {e.way for e in player.planner.errands}
    assert bool(ways & CHEST_WAYS) == taken and ("engage" in ways) == engaged, ways
    if food == 0:
        assert {e.emergency for e in player.planner.errands} == {"starving"}


@pytest.mark.parametrize("hp, on_foot, shunned", [(100, True, True), (300, True, False), (100, False, False)])
def test_on_foot_a_party_two_shots_could_kill_shuns_a_shooters_reach(assets, hp, on_foot, shunned):
    """Proposed (the user, 2026-12-25, "try them all"): it goes round where there is a way and does not
    hunt the shooter; a healthy party engages it, and a ship can't get away from a ship."""
    from py_exodus.constants import Transport

    sm, party = _shooter_by(assets, 3, (41, 44), ("pirate", 41, 41), hp)
    for m in party.members:
        m.max_hp = max(m.max_hp, hp)
        m.hp = hp
    party.transport = Transport.FOOT if on_foot else Transport.SHIP
    player = Player(assets, everything())
    player._view(sm, look(sm))
    assert bool(player.hands.shunned) == shunned and player.hands.shunned == player.trips.shunned


MOVES = {"up", "down", "left", "right"}


@pytest.mark.parametrize("seed, at, shooter, hp", [
    (3, (41, 44), ("pirate", 41, 41), 150),  # a fight it can afford
    (3, (41, 44), ("pirate", 41, 41), 80),  # one it can't: a hit could kill
    (3, (41, 44), ("pirate", 41, 41), 30),  # near death: out of reach, then the rest
    (3, (41, 44), ("dragon", 41, 41), 80),  # a dragon is a shooter as a pirate is
    (1, (40, 57), ("pirate", 40, 59), 30),  # out of sight behind a forest: its shot still flies
])
def test_in_a_shooters_reach_no_turn_is_passed(assets, seed, at, shooter, hp):
    """User 2026-12-18: every monster steps toward the party at every turn
    or stays put, so waiting never helps. A hurt party with no magic would
    rest; in a shot's reach it never passes, and its first key moves or
    fights. It rests only once out of every reach."""
    from py_exodus.hands.fire import in_reach

    sm, party = _shooter_by(assets, seed, at, shooter, hp, mp=0)
    player = Player(assets, everything())
    assert "in_reach" in player._view(sm, look(sm)).signals
    pressed, step = [], player.step

    def stepped(sm):
        sight = look(sm)
        answer = step(sm)
        if isinstance(answer, Press):
            reach = sight.place == "surface" and in_reach(sight, (sight.x, sight.y), player.chart)
            pressed.append((answer.key, reach))
        return answer

    player.step = stepped
    play(sm, player, 30, limit=6000)
    assert pressed[0][0] in MOVES | {"a"}
    assert ("space", True) not in pressed


@pytest.mark.parametrize("to, result", [((41, 47), "done"), ((41, 44), "failed: nothing changed")])
def test_a_step_out_of_the_fire_is_no_failure(assets, to, result):
    """It heals nobody, but it is what the errand was for. Taken for a failure
    it was set aside, and with the pirate back in reach there was nothing to do."""
    sm, party = _shooter_by(assets, 3, (41, 44), ("pirate", 41, 41), 30, mp=0)
    player = Player(assets, everything())
    player._ask(sm, look(sm), player._view(sm, look(sm)))
    assert player.planner.errands[-1].way == "end_shooting"
    party.x, party.y = to
    player._ended(Done(), sm)
    assert (player.choices[-1].way, player.choices[-1].result) == ("end_shooting", result)
    assert any("end_shooting" in key for key in player.planner._aside) == (result != "done")


@pytest.mark.parametrize("food, poison, flees", [(150, False, True), (20, False, False), (27, False, False), (150, True, False)])
def test_only_a_party_that_could_rest_gets_out_of_the_fire(assets, food, poison, flees):
    """Getting out of a shooter's fire is for the rest it ends in. A party
    that starves, has not the food for that rest or is poisoned could not take
    it: 1126 went into the town, came out for a grocer, was shot and went in
    again, 17 times, to its death. It goes on to what it needs."""
    sm, party = _shooter_by(assets, 3, (41, 44), ("pirate", 41, 41), 30, mp=0)
    for m in party.members:
        m.food, m.gold = food, 100
        if poison:
            m.character.status = Status.POISONED
    player = Player(assets, everything())
    assert "under_fire" in player._view(sm, look(sm)).signals
    player._ask(sm, look(sm), player._view(sm, look(sm)))
    assert (player.planner.errands[-1].way == "end_shooting") == flees, player.planner.errands


def test_watching_keeps_the_window_unless_headless(tmp_path):
    """Loading the script leaves the video driver as it found it: batch.py's
    own "no window" must not turn the watcher's window off."""
    env = {k: v for k, v in os.environ.items() if k != "SDL_VIDEODRIVER"}
    env["PY_EXODUS_SAVE_DIR"] = str(tmp_path)
    load = f"import importlib.util as u, os; s = u.spec_from_file_location('w', {str(WATCH)!r}); " \
        "s.loader.exec_module(u.module_from_spec(s)); print(os.environ.get('SDL_VIDEODRIVER'))"
    told = subprocess.run([sys.executable, "-c", load], env=env, capture_output=True, text=True)
    assert told.returncode == 0, told.stderr
    assert told.stdout.strip().splitlines()[-1] == "None"


def _chest_by(assets, mp):
    """A new party beside Lord British's castle, a chest two squares off and
    no monster about; each member with ``mp`` magic, if they have a pool."""
    sm, party = opening(assets, 3)
    screen = sm.current_screen
    screen.random_encounters_enabled = False
    screen._spawn_wandering_creature = lambda: None
    screen.creatures = []
    party.dynamic_objects[:] = [{"tile": "chest", "x": party.x - 2, "y": party.y}]
    for m in party.members:
        m.mp = min(mp, m.max_mp)
        m.character.weapons.clear()  # nothing to ready first
        m.character.armors.clear()
    return sm, party


@pytest.mark.parametrize("mp", [99, 0])
def test_a_chest_in_sight_is_opened_with_the_spell(assets, mp):
    """With no magic, a rest for the spell's comes first: a pass with a named end."""
    sm, party = _chest_by(assets, mp)
    player = Player(assets, everything())
    assert "chest" in player._view(sm, look(sm)).signals
    keys = []
    for _ in range(40):
        keys += play(sm, player, 10)
        if not party.dynamic_objects:
            break
    assert not party.dynamic_objects and "b" in keys and "g" not in keys
    assert set(ways(player)) <= {"rest_by_chest", "cast_open"} and ("rest_by_chest" in ways(player)) == (mp == 0)


def test_a_hurt_party_heals_by_spell_before_it_hunts(assets):
    """Round 5: under the fit line, the Cleric's magic heals the party up to
    it before the hunt sets out, and no further than it. (No gold: nothing
    to buy first.)"""
    sm, party = opening(assets, 3)
    screen = sm.current_screen
    screen.random_encounters_enabled = False
    screen._spawn_wandering_creature = lambda: None
    screen.creatures = []
    party.gold = 0
    fit = tree.load().fit
    for m in party.members:
        m.hp, m.mp = m.max_hp * (fit - 15) // 100, m.max_mp
    player = Player(assets, everything())
    for _ in range(40):
        play(sm, player, 5)
        if player._now and player._now.errand.way == "hunt":
            break
    done = ways(player)  # the rests are for the heals' magic; the last few HP may be rested for
    assert player._now.errand.way == "hunt" and done[:2] == ["ready", "cast_heal"]
    assert {"cast_heal", "rest"} <= set(done[1:]) <= {"cast_heal", "rest", "rest_heal"}
    assert all(100 * m.hp >= fit * m.max_hp for m in party.members)
    assert any(m.hp < m.max_hp for m in party.members)  # not all the way
