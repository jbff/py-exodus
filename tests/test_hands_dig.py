"""Digging up the Exotics (py_exodus/hands/sea_jobs.py), in the real game:
the party is put on the isle, as a ship would bring it there."""
import json

import pytest

from py_exodus.constants import ArmorType, Status, Transport, WeaponType, sosaria_offset
from py_exodus.hands.answers import Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart
from py_exodus.hands.eyes import look
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.player.orders import opened, order_for
from py_exodus.player.player import Player
from py_exodus.quest import tree
from py_exodus.quest.book import DIG_SITES
from py_exodus.quest.fill import everything
from py_exodus.quest.from_game import view_of
from py_exodus.quest.planner import Errand
from py_exodus.quest.view import EXOTIC_KINDS, Spot, Test, measure
from tests.play_driver import PlaySession
from tests.test_hands_lord_british import new_game, run
from tests.test_hands_shops import ordered

SITES = {piece: Spot(SOSARIA, *DIG_SITES[f"dig:{piece}"]) for piece in EXOTIC_KINDS}
KINDS = {"weapon": ("weapon", "weapons", WeaponType.EXOTIC), "armour": ("armor", "armors", ArmorType.EXOTIC)}
DIG = ["o", *"dig", "return"]


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def full(assets):
    return Chart.full(assets)


@pytest.fixture
def play(assets):
    return new_game(assets)


def put(play, at):
    play.party.x, play.party.y = at
    return play


def beside(chart, piece):
    x, y = SITES[piece][1:3]
    return next((x + dx, y + dy) for dx, dy in BESIDE if chart.open_to(SOSARIA, x + dx, y + dy, Transport.FOOT))


def order(piece, spot=None):
    return Order("dig", f"exotic:{piece}", spot or SITES[piece])


def has(play, piece):
    used, pack, exotic = KINDS[piece]
    return [getattr(m.character, used) == exotic or getattr(m.character, pack).get(exotic, 0) == 1 for m in play.party.members]


def digs(*who):
    return [key for i in who for key in (*DIG, str(i))]


@pytest.mark.parametrize("piece", EXOTIC_KINDS)
def test_every_member_digs_once(play, full, piece):
    put(play, SITES[piece][1:3])
    assert run(play, ordered(full, order(piece))) == (Done(), digs(1, 2, 3, 4))
    assert has(play, piece) == [True] * 4
    other, = set(EXOTIC_KINDS) - {piece}
    assert has(play, other) == [False] * 4


@pytest.mark.parametrize("piece", EXOTIC_KINDS)
def test_who_has_it_does_not_dig(play, full, piece):
    """In use, or in the pack."""
    used, pack, exotic = KINDS[piece]
    first, second = (m.character for m in play.party.members[:2])
    setattr(first, used, exotic)
    getattr(second, pack)[exotic] = 1
    put(play, SITES[piece][1:3])
    assert run(play, ordered(full, order(piece))) == (Done(), digs(3, 4))
    assert has(play, piece) == [True] * 4


def test_the_dead_do_not_dig(play, full):
    """The others do, and the job is done."""
    dead = play.party.members[1]
    dead.character.status, dead.hp = Status.DEAD, 0
    put(play, SITES["weapon"][1:3])
    assert run(play, ordered(full, order("weapon"))) == (Done(), digs(1, 3, 4))
    assert has(play, "weapon") == [True, False, True, True]


def test_nobody_lacks_it(play, full):
    """Done wherever the party is."""
    for m in play.party.members:
        m.character.weapon = WeaponType.EXOTIC
    assert run(play, ordered(full, order("weapon"))) == (Done(), [])


def test_it_walks_to_the_site_first(play, full):
    end, keys = run(put(play, beside(full, "armour")), ordered(full, order("armour")))
    assert end == Done() and keys[1:] == digs(1, 2, 3, 4) and has(play, "armour") == [True] * 4


def test_nothing_to_dig_up_is_refused(play, full):
    """Twice the same member, and it gives up: a spot that is no site."""
    here = Spot(SOSARIA, play.party.x, play.party.y)
    assert run(play, ordered(full, order("weapon", here))) == (Failed("refused"), digs(1, 1))


def test_no_way_there_is_said(play, full):
    """On the mainland, with no ship."""
    end, keys = run(play, ordered(full, order("weapon")))
    assert end == Failed("no way") and not keys


def test_a_fight_between_two_digs(play, full):
    """It digs on from where it was, and nobody digs twice."""
    put(play, SITES["weapon"][1:3])
    fights, (x, y) = [], beside(full, "weapon")
    orc = {"tile_name": "orc", "x": x, "y": y}

    def ambush(n):
        if look(play.sm).place == "fight":
            fights.append(n)
        elif not fights and has(play, "weapon")[1] and not play.screen.creatures:
            for m in play.party.members:
                m.hp = m.character.max_hp = 5000
            play.screen._trigger_combat("orc", orc)

    end, keys = run(play, ordered(full, order("weapon")), ambush)
    assert fights and end == Done() and has(play, "weapon") == [True] * 4
    assert sum(a == "o" for a in keys) in (4, 5)  # the fight may break into one command


# --- the planner's side ---------------------------------------------------------


def test_the_order_names_the_piece_and_its_site():
    t, book = opened(tree.load()), everything()
    for piece in EXOTIC_KINDS:
        way = t.ways[f"dig_{piece}"]
        assert way.near is None and way.does == "dig"  # open to the planner
        given = order_for(Errand(way.id, f"exotic:{piece}", book.spots(way.spot)[0], 4), way, t)
        assert (given.does, given.need, given.spot) == ("dig", f"exotic:{piece}", SITES[piece])


def test_the_planner_and_the_hands_dig_in_a_real_game(assets, monkeypatch):
    """At each site in turn, with a ship moored (what the party knows of
    ships is another's): the planner sends the hands, all four dig, and it
    asks for nothing more there."""
    from py_exodus.player import view as player_view

    monkeypatch.setattr(player_view, "view_of", lambda *a, **kw: view_of(*a, **{**kw, "moored": True}))
    play = new_game(assets, exp=0)
    player = Player(assets, everything())
    for m in play.party.members:
        m.character.weapon, m.character.armor = WeaponType.DAGGER, ArmorType.CLOTH
        m.character.weapons, m.character.armors = {}, {}
        m.food, m.gold = 150, 0
    for piece in EXOTIC_KINDS:
        put(play, SITES[piece][1:3])
        for _ in range(6000):
            if all(has(play, piece)):
                break
            player.step(play.sm)
            play.sm.update(1 / 60)
        assert has(play, piece) == [True] * 4
        assert measure(view_of(play.party, SITES[piece]), Test(f"exotic:{piece}", 1, "everyone"))
    done = [(c.way, c.result) for c in player.choices if c.way.startswith("dig")]
    assert done[0] == ("dig_weapon", "done")
    assert json.dumps(player.to_dict())  # plain data, to be saved


def test_a_game_saved_before_the_digs_were_two_still_loads(assets):
    """Its book had both sites under one kind, and its errand for them is
    gone from the tree: it is dropped, and the party chooses afresh."""
    saved = Player(assets, everything()).to_dict()
    spots = saved["book"]["spots"]
    spots["dig"] = [*spots.pop("dig:weapon"), *spots.pop("dig:armour")]
    errand = {"way": "dig", "need": "exotics", "spot": spots["dig"][0], "steps": 40, "out": True}
    saved["planner"]["errands"] = [errand]
    player = Player.from_dict(json.loads(json.dumps(saved)), assets)
    assert not player.planner.errands
    assert [player.book.spots(kind) for kind in DIG_SITES] == [(SITES[piece],) for piece in EXOTIC_KINDS]


# --- digging on an isle: where the Exotics are is found by digging ---------------


def isle(at):
    """The order the planner gives for a square of an isle seen whole."""
    return Order("dig_isle", "learn", Spot(SOSARIA, *at), shop="isle")


@pytest.mark.parametrize("piece", EXOTIC_KINDS)
def test_one_member_digs_on_an_isle(play, full, piece):
    put(play, SITES[piece][1:3])
    assert run(play, ordered(full, isle(SITES[piece][1:3]))) == (Done(), digs(1))
    assert has(play, piece) == [True, False, False, False]


@pytest.mark.parametrize("piece", EXOTIC_KINDS)
def test_exotics_makes_it_the_site_of_the_piece_found(play, full, piece):
    at = SITES[piece][1:3]
    order = isle(at)
    run(put(play, beside(full, piece)), ordered(full, order))
    assert order.memory["found"] == [[f"dig:{piece}", SOSARIA, *at, 0]] and order.memory["no_more"]


def test_who_digs_is_one_who_lacks_both(play, full):
    """So what is found is told by what that member holds after."""
    first = play.party.members[0].character
    first.weapon = WeaponType.EXOTIC
    order = isle(SITES["armour"][1:3])
    assert run(put(play, SITES["armour"][1:3]), ordered(full, order)) == (Done(), digs(2))
    assert order.memory["found"] == [["dig:armour", SOSARIA, *SITES["armour"][1:3], 0]]


def test_not_here_crosses_the_isle_off(play, full):
    from py_exodus.player.pen import Pen

    here = (play.party.x, play.party.y)
    order, book = isle(here), everything()
    book.add("isle", order.spot)
    assert run(play, ordered(full, order)) == (Done(), digs(1))
    assert order.memory["no_more"] and "found" not in order.memory
    Pen(book, full, tree.load()).write(look(play.sm), order)
    assert order.spot in book.crossed("isle") and order.spot not in book.spots("isle")


def test_no_dig_before_the_clue():
    """The tree's ``knows``: no isle is dug before "dig on isles" is heard,
    though the Book has one. Heard, it is how the party finds out."""
    from py_exodus.quest import costs
    from py_exodus.quest.book import Book
    from py_exodus.quest.planner import Planner
    from tests.quest_helpers import everyone, view

    party = everyone(view(levels=(9,) * 4, ship=True), armed=True, armoured=True, marks=frozenset({"kings"}))
    book = Book()
    book.add("isle", Spot(SOSARIA, *SITES["weapon"][1:3]))
    planner = Planner(opened(tree.load()), costs.load())
    planner.now(party, book)
    assert "dig_isle" not in [e.way for e in planner.errands]
    for fact in tree.load().ways["dig_isle"].knows:
        book.learn(fact)
    planner.errands.clear()
    planner.now(party, book)
    assert [e.way for e in planner.errands][-2:] == ["dig_weapon", "dig_isle"]


def moor(play, at, whirl):
    """Aboard at ``at``, nothing else on the water, the whirlpool at ``whirl``."""
    play.party.transport, play.party.dynamic_objects = Transport.SHIP, []
    play.party.x, play.party.y = at
    play.screen.creatures = []
    play.screen.whirlpool.x, play.screen.whirlpool.y = whirl
    play.screen._move_whirlpool = lambda: None  # it stays where the test puts it
    return play


@pytest.mark.parametrize("job, whirl, lands", [
    (isle, (30, 4), False),  # discovery seed 1044: beside the ship, which it took three turns later
    (lambda at: order("weapon"), (28, 3), False),  # discovery seed 1134: it took the ship while they dug both squares
    (isle, (26, 3), False),  # at the edge of the picture
    (isle, (25, 3), True),
    (lambda at: order("weapon"), (25, 3), True),
])  # fmt: skip
def test_it_does_not_leave_its_ship_to_dig_with_the_whirlpool_in_sight(play, full, job, whirl, lands):
    """The user, 2026-12-25. Discovery seeds 1044 and 1134: off the ship at
    (31, 3) to dig on the isle, the whirlpool near; the ship was sunk, and
    the party stood there to the turn limit."""
    site = SITES["weapon"][1:3]
    hands = Hands(full, everything())  # it knows the mainland by its hunting grounds
    hands.give(job(site))
    end, keys = run(moor(play, (31, 3), whirl), hands)
    if lands:
        assert end == Done() and keys[0] == "x" and has(play, "weapon")[0]
    else:
        assert (end, keys) == (Failed("by the whirlpool"), []) and play.party.transport == Transport.SHIP


def test_kept_aboard_by_the_whirlpool_the_party_sails_on_and_digs_later(assets, monkeypatch):
    """What it does meanwhile: the failure is about the square, so the planner
    sets the dig aside there only and gives the party its next errand, which
    it sails off on at once (here, with nothing else to do, a hunt on the
    mainland). It does not wait beside the isle. Later it comes back and digs."""
    play = moor(new_game(assets, exp=0), (31, 3), (30, 4))
    player = Player(assets, everything())
    for m in play.party.members:
        m.character.weapon, m.character.armor = WeaponType.DAGGER, ArmorType.EXOTIC
        m.character.weapons, m.character.armors = {}, {}
        m.food, m.gold = 150, 0
    start = play.party.moves
    for _ in range(3000):
        player.step(play.sm)
        play.sm.update(1 / 60)
        assert play.party.transport == Transport.SHIP or any(o["tile"] == "frigate" for o in play.party.dynamic_objects)
        if play.party.moves - start == 1:
            assert (play.party.x, play.party.y) != (31, 3)  # under way with its first turn
        if play.party.moves - start >= 40:
            break
    assert [(c.way, c.result) for c in player.choices] == [("dig_weapon", "failed: by the whirlpool")]
    assert player.planner.errands[-1].way != "dig_weapon" and not any(has(play, "weapon"))
    assert max(map(abs, sosaria_offset((play.party.x, play.party.y), (31, 3)))) > 10  # well away on its next errand
    play.screen.whirlpool.x, play.screen.whirlpool.y = 50, 12
    for _ in range(40000):
        if all(has(play, "weapon")):
            break
        player.step(play.sm)
        play.sm.update(1 / 60)
    assert has(play, "weapon") == [True] * 4
