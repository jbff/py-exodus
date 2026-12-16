"""The game on paper: whole games played by the planner with no key pressed."""
from __future__ import annotations

import pytest

from py_exodus.autoplay import discovery
from py_exodus.constants import Status
from py_exodus.quest import fill, sim
from py_exodus.quest.costs import SOSARIA
from py_exodus.quest.planner import LAST_RESORT, Errand, Planner
from py_exodus.quest.view import CARDS, Spot

SEEDS = range(50)


@pytest.fixture(scope="module")
def games():
    """Every game the tests look at, played once."""
    return {(seed, mode): sim.play(seed, mode) for mode in (False, True) for seed in SEEDS}


def finish(outing, game):
    """Carry an outing to its end, whatever happens on the way."""
    while True:
        try:
            game.clock += next(outing)
        except StopIteration as end:
            return end.value


def errand(way, need, spot=None, **kw):
    return Errand(way, need, spot, kw.pop("steps", 100), out=True, **kw)


@pytest.mark.parametrize("mode", (False, True))
def test_the_planner_always_finishes_or_dies_trying(games, mode):
    for seed in SEEDS:
        log = games[seed, mode]
        assert log.won or log.wiped, (seed, log.lines[-3:])
        assert not (log.won and log.wiped)
        assert all(line.why for line in log.lines)


def test_no_errand_is_repeated_for_nothing(games):
    """Never the same way at the same place failing three times running."""
    for key, log in games.items():
        for a, b, c in zip(log.lines, log.lines[1:], log.lines[2:]):
            same = len({(x.way, x.spot) for x in (a, b, c)}) == 1
            assert not (same and {a.result, b.result, c.result} == {"failed"}), (key, a, b, c)


def test_discovery_has_something_to_do_at_once():
    assert sim.play(0, True).lines[0].why


def test_the_same_seed_plays_the_same_game(games):
    assert sim.play(7, True).lines == games[7, True].lines
    assert sim.play(7, False).lines == games[7, False].lines
    assert games[7, True].lines != games[8, True].lines


def test_the_planner_never_names_what_it_has_not_learned(monkeypatch):
    """Discovery: every errand's spot was in the planner's own book."""
    seen = []

    class Watched(Planner):
        def now(self, view, book):
            e = super().now(view, book)
            if e and e.spot and not (seen and seen[-1] is e):
                seen.append(e)
                spots = [s for spots in book.to_dict()["spots"].values() for s in spots]
                known = e.spot in map(lambda s: Spot(*s), spots)
                assert known or (e.way == LAST_RESORT and e.spot == view.at), e
            return e

    monkeypatch.setattr(sim, "Planner", Watched)
    for seed in range(5):
        sim.play(seed, True)
    assert len(seen) > 500


def test_a_discovery_game_starts_with_what_can_be_seen():
    book = sim.Game(0, True).book
    assert not book.facts
    assert {k: len(v) for k, v in book.to_dict()["spots"].items()} == {
        "town": 2, "untalked": 2, "lord_british": 1, "unasked": 1, "unseen": 16, "unseen_sea": 16,
    }  # fmt: skip


def test_max_errands_ends_a_game_that_is_neither_won_nor_lost():
    log = sim.play(0, False, max_errands=3)
    assert len(log.lines) == 3 and not log.won and not log.wiped


def test_dawns_shops_are_never_written_down():
    """The town is only there at dawn."""
    for seed in range(10):
        g = sim.Game(seed, True)
        g.party.gold = 5000
        dawn = sim.world().book.spots("dawn")[0]
        finish(g.outing(errand("dawn_wizard", "learn", dawn)), g)
        shops = [s for kind in fill._SHOPS for s in g.book.spots(kind)]
        assert not [s for s in shops if s.map_id == discovery.DAWN_MAP]


# --- the game's own rules ---


@pytest.mark.parametrize("sosaria", (True, False))
def test_the_party_ages_as_in_the_game(sosaria):
    """Poison, magic and starving over 200 turns, against ``Party.end_turn``."""
    paper, real = sim.Game(0, False), sim.Game(0, False)
    for game in (paper, real):
        game.at = Spot(SOSARIA if sosaria else 14, 1, 1)
        a, b, *_ = game.party.members
        a.status = Status.POISONED
        b.food = b.food_tenths = 0
        game.party.age_count = 4
    paper._age(200)
    for _ in range(200):
        real.party.end_turn(sosaria=sosaria)
    for p, r in zip(paper.party.members, real.party.members):
        assert p.mp == r.mp
        assert p.status == r.status
        assert abs(p.hp - r.hp) <= 25  # the game heals 1 in 10 turns, and starves in fives


def test_lord_british_raises_whoever_is_ready_and_teaches_the_mark_once():
    g = sim.Game(0, True)
    a, b, *_ = g.party.members
    a.exp, b.exp = 250, 100
    lb = g.book.spots("lord_british")[0]
    assert finish(g.outing(errand("see_lord_british", "level", lb)), g) == "done"
    assert [m.level for m in g.party.members] == [3, 2, 1, 1]
    ask = errand("ask_lord_british", "learn", lb)
    a.level, a.exp = 5, 499
    assert not g.view().members[0].held_back
    assert finish(g.outing(ask), g) == "failed"
    a.exp = 500
    assert g.view().members[0].held_back and not g.view().members[0].ready_to_rise
    assert finish(g.outing(ask), g) == "done" and g.book.knows("mark_kings")
    assert finish(g.outing(ask), g) == "failed"


def test_lord_british_is_not_asked_for_what_a_pub_has_told():
    """With the Mark earned nobody is turned down, and a party that still
    meant to ask would hunt for it for good."""
    g = sim.Game(0, True)
    assert g.book.spots("unasked")
    g._learn(("mark_kings",))
    assert not g.book.spots("unasked")


def test_a_purchase_goes_up_to_the_amount_and_the_gold():
    g = sim.Game(0, False)
    guild = g.book.spots("guild")[0]
    g.party.gold = 1000
    assert finish(g.outing(errand("buy_torches", "torches", guild, amount=10)), g) == "done"
    assert g.party.torches == 10 and g.party.gold == 1000 - 60
    g.party.gold = 60
    assert finish(g.outing(errand("buy_keys", "keys", guild, amount=8)), g) == "done"
    assert g.party.keys == 1 and g.party.gold == 10


def test_one_key_is_kept_for_the_way_out_of_ambrosia():
    for seed in range(30):
        g = sim.Game(seed, seed % 2 == 0)
        g.ship, g.party.gold, g.party.keys = True, 9000, 8
        whirlpool = Spot(SOSARIA, 47, 17)
        end = finish(g.outing(errand("ambrosia_stats", "stats", whirlpool)), g)
        assert g.at.map_id == SOSARIA
        assert g.party.keys <= 8 - (end == "done") and g.keys_to_leave_failed == 0


def test_a_trip_for_stats_brings_the_cards_of_the_shrines_it_visits():
    g = sim.Game(1, False)
    g.ship, g.party.gold, g.party.keys = True, 4900, 8
    before = sum(m.stats_short for m in g.view().members)
    assert finish(g.outing(errand("ambrosia_stats", "stats", Spot(SOSARIA, 47, 17))), g) == "done"
    v = g.view()
    assert len(v.cards) == sim.SHRINES_A_TRIP < len(CARDS)
    assert before - sum(m.stats_short for m in v.members) == (4900 - v.gold) // sim.POINT > 0


def test_an_outing_by_sea_fails_without_a_ship():
    g = sim.Game(0, False)
    assert finish(g.outing(errand("dig", "exotics", Spot(SOSARIA, 33, 3))), g) == "failed"


def test_nobody_is_raised_from_ashes_for_the_price_of_the_dead():
    healer = sim.world().book.spots("healer")[0]
    for status, gold, ends in ((Status.ASHES, 899, "failed"), (Status.ASHES, 900, "done"), (Status.DEAD, 500, "done")):
        g = sim.Game(0, False)
        g.party.members[1].hp, g.party.members[1].status, g.party.gold = 0, status, gold
        assert g.view().members[1].ashes == (status == Status.ASHES)
        assert finish(g.outing(errand("pay_recall", "alive", healer)), g) == ends
        assert g.view().members[1].alive == (ends == "done")


def test_a_wipe_ends_the_game():
    g = sim.Game(0, False)
    for m in g.party.members:
        m.hp, m.food, m.food_tenths = 1, 0, 0
        m.status = Status.POISONED
    log = g.play(50)
    assert log.wiped and not log.won


# --- what there is to learn ---


def test_every_fact_is_told_somewhere():
    """In the game's own data: people, pubs, oracles, writing, the Time Lord,
    Lord British and the prayer. ``fact`` no one tells would end the game."""
    assert sim.told() == set(discovery.FACT_NOTES)


def explored(g, way, kind):
    """Every place of that kind done until none is left; the book."""
    g.ship = True
    for _ in range(400):
        spots = g.book.spots(kind)
        if not spots:
            return g.book
        for m in g.party.members:
            m.hp, m.food, m.status = m.max_hp, 200, Status.GOOD
        g.party.torches = 50
        g.at = Spot(SOSARIA, *g.costs.gate(spots[0]))
        finish(g.outing(errand(way, "learn", spots[0])), g)
    raise AssertionError(f"still {kind}: {g.book.spots(kind)}")


def test_there_is_an_end_to_finding_out():
    """Each place is crossed off once it has no more to show, and by then
    everything that is told or seen there is in the book."""
    g, full = sim.Game(3, True), fill.everything()
    explored(g, "explore", "unseen")
    book = explored(g, "explore_sea", "unseen_sea")
    for kind in ("town", "dungeon", "dig", "whirlpool", "castle", "serpent"):
        assert set(book.spots(kind)) == set(full.spots(kind)), kind
    explored(g, "search_dungeon", "unsearched")
    explored(g, "search_depths", "undelved")
    for kind in ("rod:kings", "rod:fire", "rod:force", "rod:snake", "fountain:heal", "fountain:cure", "time_lord"):
        assert set(book.spots(kind)) == set(full.spots(kind)), kind
    explored(g, "talk", "untalked")
    g.party.keys, g.party.gold = 99, 9999
    explored(g, "talk_locked", "locked")
    assert book.knows(*(f for people in sim.world().people.values() for p in people for f in p.facts))


def test_nobody_out_of_reach_is_listened_to():
    castle = [p for p in sim.world().people[discovery.CASTLE_MAP]]
    assert [(p.facts, p.locked) for p in castle] == [(("dawn", "dawn_where"), True)]
    assert not sim.world().people.get(2)


def test_the_places_to_be_found_are_the_walkthroughs():
    full = fill.everything()
    places = {(kind, spot) for kind, spot in sim.world().places}
    for kind in ("town", "dungeon", "dig", "whirlpool", "castle", "dawn", "serpent"):
        assert {s for k, s in places if k == kind} == set(full.spots(kind)), kind
