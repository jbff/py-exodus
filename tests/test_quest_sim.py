"""The game on paper: whole games played by the planner with no key pressed."""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest

from py_exodus.autoplay import discovery
from py_exodus.autoplay.batch import build_party
from py_exodus.constants import ArmorType, Profession, Race, Status, WeaponType
from py_exodus.entities.character import max_hp_at
from py_exodus.entities.upkeep import RAISE, RECALL, healer_prices, piece_prices, rations_eaten, spare_for_each
from py_exodus.quest import fill, sim, tree
from py_exodus.constants import SOSARIA
from py_exodus.quest.planner import LAST_RESORT, Errand, Planner
from py_exodus.quest.book import DIG_SITES
from py_exodus.quest.view import CARDS, EXOTIC_KINDS, Spot, share_would_bring
from py_exodus.screens.overworld import AMBROSIA_LANDING
from tests.quest_helpers import BRITISH_GATE, KEYS, TORCHES, paper_game, paper_play

PIECE = piece_prices()

SEEDS = range(20)  # scripts/quest_paper.py plays 0-199


def finish(outing, game):
    """Carry an outing to its end, whatever happens on the way."""
    while True:
        try:
            game.clock += next(outing)
        except StopIteration as end:
            return end.value


def kitted_game(seed, discovering=False):
    """A new party that has readied its gear."""
    g = paper_game(seed, discovering)
    finish(g.outing(errand("ready", "kitted")), g)
    return g


def errand(way, need, spot=None, **kw):
    return Errand(way, need, spot, kw.pop("steps", 100), out=True, **kw)


@pytest.mark.parametrize("mode, seed", [(mode, seed) for mode in (False, True) for seed in SEEDS])
def test_a_whole_game(mode, seed):
    """Everything asked of a whole game, in one test, so that the parallel
    suite plays each game once and not once in every worker."""
    log = paper_play(seed, mode)
    it_finishes_or_dies_trying(log)
    no_errand_is_repeated_for_nothing(log)
    there_is_no_to_and_fro_between_needs(log)
    no_outing_is_gone_back_to_for_nothing(log)


def it_finishes_or_dies_trying(log):
    assert all(line.why for line in log.lines) and not (log.won and log.wiped)
    assert log.won or log.wiped, log.lines[-3:]


def no_errand_is_repeated_for_nothing(log):
    """Never the same way at the same place failing three times running."""
    for a, b, c in zip(log.lines, log.lines[1:], log.lines[2:]):
        same = len({(x.way, x.spot) for x in (a, b, c)}) == 1
        assert not (same and {a.result, b.result, c.result} == {"failed"}), (a, b, c)


def there_is_no_to_and_fro_between_needs(log):
    """A need earlier in the quest may call the party off another again and
    again, but each time something comes of it."""
    stretches = []  # the quest's need, and whether anything was done for it
    for line in log.lines:
        need = line.why.split(", for ")[-1]
        if not stretches or stretches[-1][0] != need:
            stretches.append([need, False])
        stretches[-1][1] |= line.result == "done"
    for a, b, c, d in zip(stretches, stretches[1:], stretches[2:], stretches[3:]):
        if (a[0], b[0]) == (c[0], d[0]):
            assert any(s[1] for s in (a, b, c, d)), (a, b)
    trips = [x.result for x in log.lines if x.way == "see_lord_british" and x.result != "interrupted"]
    assert len(trips) < 10 or trips.count("done") >= 0.8 * len(trips)


def no_outing_is_gone_back_to_for_nothing(log):
    for line in log.lines:
        assert line.took or line.way not in ("hunt", "raid", "raid_short", "grocer"), line


def test_discovery_has_something_to_do_at_once():
    assert paper_play(0, True, max_errands=1).lines[0].why


@pytest.mark.parametrize("mode", (False, True))
def test_the_same_seed_plays_the_same_game(mode):
    lines = paper_play(2, mode).lines
    assert paper_play(2, mode).lines == lines
    assert paper_play(3, mode, max_errands=len(lines)).lines != lines


@pytest.mark.parametrize("seed", range(5))
def test_the_planner_never_names_what_it_has_not_learned(monkeypatch, seed):
    """Discovery: every errand's spot was in the planner's own book when it
    was chosen. (One taken up again after an emergency may find its place
    crossed off meanwhile, as the emergency's own talk can do.)"""
    seen = []

    class Watched(Planner):
        def now(self, view, book):
            e = super().now(view, book)
            if e and e.spot and not any(s is e for s in seen):
                seen.append(e)
                spots = [s for spots in book.to_dict()["spots"].values() for s in spots]
                known = e.spot in map(lambda s: Spot(*s), spots)
                kind = self.tree.ways[e.way].spot
                assert e.spot in book.spots(kind) or e.way == LAST_RESORT, (e, kind)
                assert known or (e.way == LAST_RESORT and e.spot == view.at), e
            return e

    monkeypatch.setattr(sim, "Planner", Watched)
    paper_play(seed, True)
    assert len(seen) > 100


def test_a_discovery_game_starts_with_what_can_be_seen():
    book = paper_game(0, True).book
    assert not book.facts
    assert {k: len(v) for k, v in book.to_dict()["spots"].items()} == {
        "town": 2, "untalked": 2, "lord_british": 1, "unasked": 1, "unseen": 16, "unseen_sea": 16,
        "ground": len(fill.new().spots("ground")),  # where to hunt is no secret
        "coast": 1,  # nor where the pirates come
        "whirlpool": 1,  # nor the loop it is looked for on
    }  # fmt: skip


def test_max_errands_ends_a_game_that_is_neither_won_nor_lost():
    log = paper_play(0, False, max_errands=3)
    assert len(log.lines) == 3 and not log.won and not log.wiped


def test_dawns_shops_are_never_written_down():
    """The town is only there at dawn."""
    for seed in range(10):
        g = paper_game(seed, True)
        g.party.gold = 5000
        dawn = sim.world().book.spots("dawn")[0]
        finish(g.outing(errand("dawn_wizard", "learn", dawn)), g)
        shops = [s for kind in fill.SHOPS for s in g.book.spots(kind)]
        assert not [s for s in shops if s.map_id == discovery.DAWN_MAP]


# --- the game's own rules ---


@pytest.mark.parametrize("sosaria", (True, False))
def test_the_party_ages_as_in_the_game(sosaria):
    """Poison, magic and starving over 200 turns, against ``Party.end_turn``."""
    paper, real = paper_game(0, False), paper_game(0, False)
    for game in (paper, real):
        game.at = Spot(SOSARIA if sosaria else 14, 1, 1)
        a, b, _, druid = game.party.members
        a.status = Status.POISONED
        druid.profession, druid.wisdom, druid.intelligence, druid.mp = Profession.DRUID, 99, 99, 0
        b.food = b.food_tenths = 0
        game.party.age_count = 4
    paper._age(20)
    for _ in range(20):
        real.party.end_turn(sosaria=sosaria)
    assert paper.party.members[3].mp == real.party.members[3].mp == (40 if sosaria else 10)  # two a turn that counts
    paper._age(180)
    for _ in range(180):
        real.party.end_turn(sosaria=sosaria)
    for p, r in zip(paper.party.members, real.party.members):
        assert p.mp == r.mp
        assert p.status == r.status
        assert abs(p.hp - r.hp) <= 25  # the game heals 1 in 10 turns, and starves in fives


def test_lord_british_raises_whoever_is_ready_and_teaches_the_mark_once():
    g = paper_game(0, True)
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
    g = paper_game(0, True)
    assert g.book.spots("unasked")
    g._learn(("mark_kings",))
    assert not g.book.spots("unasked")


def test_a_purchase_goes_up_to_the_amount_and_the_gold():
    g = paper_game(0, False)
    guild = g.book.spots("guild")[0]
    g.party.gold = 1000
    assert finish(g.outing(errand("buy_torches", "torches", guild, amount=TORCHES)), g) == "done"
    assert g.party.torches == TORCHES and g.party.gold == 1000 - TORCHES * PIECE["torch"]
    assert g.notes[-1] == f"bought {TORCHES} torches"
    g.party.gold = PIECE["key"] * 3 // 2  # one key and a half
    assert finish(g.outing(errand("buy_keys", "keys", guild, amount=KEYS)), g) == "done"
    assert g.party.keys == 1 and g.party.gold == PIECE["key"] // 2
    assert g.notes[-1] == "bought 1 key"


def test_one_key_is_kept_for_the_way_out_of_ambrosia():
    for seed in range(30):
        g = paper_game(seed, seed % 2 == 0)
        g.ship, g.party.gold, g.party.keys = True, 9000, 8
        whirlpool = Spot(SOSARIA, 47, 17)
        end = finish(g.outing(errand("ambrosia_stats", "stats", whirlpool)), g)
        assert g.at.map_id == SOSARIA
        assert g.party.keys <= 8 - (end == "done") and g.keys_to_leave_failed == 0


def test_a_trip_for_stats_buys_in_order_and_brings_the_cards_of_the_shrines_it_visits():
    """Wisdom first, where the healer is short of 74: all the gold goes there."""
    g = paper_game(1, False)
    g.ship, g.party.gold, g.party.keys = True, 4900, 8
    before = sum(m.stats_short for m in g.view().members)
    assert finish(g.outing(errand("ambrosia_stats", "stats", Spot(SOSARIA, 47, 17))), g) == "done"
    v = g.view()
    assert v.cards == {"death"}
    assert before - sum(m.stats_short for m in v.members) == (4900 - v.gold) // sim.POINT > 0


def test_the_trip_for_the_cure_buys_it_first(monkeypatch):
    """As the hands do: an Elf Druid's Intelligence before the Wizard's."""
    monkeypatch.setattr(sim.Game, "_fails", lambda self, what: False)

    def bought(need):
        g = paper_game(1, False)
        g.ship, g.party.gold, g.party.keys = True, 4500, 8
        druid, wizard = g.party.members[2:]
        druid.profession, druid.race, druid.wisdom, druid.intelligence = Profession.DRUID, Race.ELF, 10, 10
        before = druid.intelligence, wizard.intelligence
        assert finish(g.outing(errand("ambrosia_stats", need, Spot(SOSARIA, 47, 17))), g) == "done"
        return druid.intelligence - before[0], wizard.intelligence - before[1]

    assert bought("cure_learnt") == (45, 0) and bought("stats") == (0, 45)


def test_an_outing_by_sea_fails_without_a_ship():
    g = paper_game(0, False)
    assert finish(g.outing(errand("dig_weapon", "exotic:weapon", Spot(SOSARIA, 33, 3))), g) == "failed"


def test_each_isle_has_its_own_exotic(monkeypatch):
    """All the living dig there; the ship is still theirs."""
    monkeypatch.setattr(sim.Game, "_fails", lambda self, what: False)
    g, had = paper_game(0, False), set()
    g.ship = True
    for piece in EXOTIC_KINDS:
        isle, = g.book.spots(f"dig:{piece}")
        assert finish(g.outing(errand(f"dig_{piece}", f"exotic:{piece}", isle)), g) == "done"
        had.add(piece)
        assert {m.exotics for m in g.view().members} == {frozenset(had)}
    assert g.view().ship


def test_a_ship_comes_from_a_hunt_as_often_as_the_table_says():
    """And from nothing else: the paper game captures none."""
    ground = sim.world().book.spots("ground")[0]
    hunts, came = 3000, 0
    g = paper_game(0, False)
    for _ in range(hunts):
        for m in g.party.members:
            m.hp, m.food, m.status, m.exp = m.max_hp, 200, Status.GOOD, 0
        g.at, g.ship = ground, False
        finish(g.outing(errand("hunt", "ship", ground)), g)
        came += g.ship
    assert abs(came - hunts * g.costs.outcome("hunt", 1)["ship"] / 1000) < 20  # 45, and three times its spread
    assert not hasattr(sim.Game, "_capture")


def test_nobody_is_raised_from_ashes_for_the_price_of_the_dead():
    healer = sim.world().book.spots("healer")[0]
    recall, raising = healer_prices()[RECALL], healer_prices()[RAISE]
    for status, gold, ends in (
        (Status.ASHES, recall - 1, "failed"), (Status.ASHES, recall, "done"), (Status.DEAD, raising, "done"),
    ):  # fmt: skip
        g = paper_game(0, False)
        g.party.members[1].hp, g.party.members[1].status, g.party.gold = 0, status, gold
        assert g.view().members[1].ashes == (status == Status.ASHES)
        assert finish(g.outing(errand("pay_recall", "alive", healer)), g) == ends
        assert g.view().members[1].alive == (ends == "done")


def _all_dead_but_one(game, gold):
    for m in game.party.members[1:]:
        m.hp, m.status = 0, Status.DEAD
    game.party.gold = gold
    return [i for i, m in enumerate(game.view().members) if m.can_heal]


def test_whoever_can_heal_by_magic_is_raised_first():
    """The healer raised by the party's order, and a fighter at 0 HP cannot
    be healed for nothing. After the healers the order is the party's."""
    for gold, up in ((500, 1), (1000, 2), (1500, 3)):
        game = paper_game(0, False)
        game.at = game.book.spots("healer")[0]
        healers = _all_dead_but_one(game, gold)
        assert healers == [2]  # GURL, the Cleric: not next in the party's order
        assert finish(game.outing(errand("pay_raise", "alive", game.at)), game) == "done"
        assert [i for i, m in enumerate(game.view().members) if m.alive] == sorted([0, *[2, 1, 3][:up]])


def test_a_spell_raises_whoever_can_heal_first_too(monkeypatch):
    game = paper_game(0, False)
    _all_dead_but_one(game, 0)
    caster = game.party.members[0]
    monkeypatch.setattr(game, "_caster", lambda spell: caster if caster.mp >= spell.cost else None)
    monkeypatch.setattr(game, "_chance", lambda per_thousand: False)
    caster.max_mp = caster.mp = sim.Spell.SURMANDUM.cost
    assert finish(game.outing(errand("cast_raise", "alive")), game) == "done"
    assert [i for i, m in enumerate(game.view().members) if m.alive] == [0, 2]


def test_death_and_a_raising_leave_the_magic_as_it_was():
    """In the game neither touches it, and the dead get theirs back as the
    living do (Party.age_chars)."""
    game = paper_game(0, False)
    cleric = game.party.members[2]
    game._living = lambda: [cleric]
    cleric.mp = 3
    game._die()
    assert (cleric.is_dead(), cleric.mp) == (True, 3)
    game._age(4)
    assert cleric.mp == 7
    assert cleric.heal("RESURRECT") and (cleric.hp, cleric.mp) == (0, 7)


def test_a_bad_hurt_leaves_its_victim_alive():
    """``died`` is the only figure that kills; so do hunger and poison."""
    g = paper_game(0, False)
    for hp in (150, 40, 5, 1):
        for m in g.party.members:
            m.hp = hp
        for _ in range(30):
            g._hurt()
        assert all(1 <= m.hp <= min(hp, m.max_hp // 4) for m in g.party.members)
    g.paper = {**g.paper, "died": [0] * 4, "follows": 0}
    g.costs = replace(g.costs, outcomes={k: tuple({**b, "died": 0, "poisoned": 0, "hp": -900} for b in v) for k, v in g.costs.outcomes.items()})
    for key in ("raid", "hunt", "mark", "mark_kings"):
        for m in g.party.members:
            m.food = 200
        list(g._work(key))
    assert len(g._living()) == 4


@pytest.mark.parametrize("sosaria", (True, False))
def test_starving_takes_what_the_game_takes(sosaria):
    """5 HP every tenth tick, the turn of it included; a member raised at 0
    HP lives until then."""
    for hp, tenths in ((100, 0), (100, 9), (0, 9), (0, 4)):
        paper, real = paper_game(0, False), paper_game(0, False)
        for game in (paper, real):
            game.at = Spot(SOSARIA if sosaria else 14, 1, 1)
            game.party.age_count, game.party.heal_count = 4, 10**6
            m = game.party.members[0]
            m.hp, m.food, m.food_tenths = hp, 0, tenths
        for turn in range(100):
            paper._age(1)
            real.party.end_turn(sosaria=sosaria)
            p, r = paper.party.members[0], real.party.members[0]
            assert (p.hp, p.status) == (r.hp, r.status), (hp, tenths, turn)


def test_hunger_stands_still_for_the_dead():
    """The blow that kills is the last turn counted, so whoever is raised has
    ten turns. A spell takes one turn, though more keys than that."""
    g = paper_game(0, False)
    caster, m = g.party.members[3], g.party.members[0]
    m.hp, m.food, m.food_tenths = 3, 0, 2
    for other in g.party.members:
        other.food = 0 if other is m else 34  # a share for the raised, and no more
    g._age(30)
    assert m.is_dead() and m.food_tenths == 9
    caster.wisdom = caster.intelligence = 99
    caster.mp = 99
    g._caster = lambda spell: caster
    g._chance = lambda n: False
    had = g.clock
    end = finish(g.outing(errand("cast_raise", "alive")), g)
    assert end == "done" and not m.is_disabled() and m.food >= g.planner.tree.starving
    assert g.clock - had == g.costs.do("cast", 1)


@pytest.mark.parametrize("way", ("cast_raise", "pay_raise"))
def test_the_hungry_raise_nobody(way):
    """A share with the dead would leave the living starving: no gold or
    magic is spent."""
    g = paper_game(0, False)
    healer = next(s for s in sim.world().book.spots("healer") if s.map_id == 4)
    g.at, g.party.gold = healer, 600
    caster, m = g.party.members[3], g.party.members[0]
    m.hp, m.status = 0, Status.DEAD
    caster.wisdom = caster.intelligence = 99
    caster.mp = 99
    for other in g.party.members:
        other.food = 0 if other is m else 30
    g._caster = lambda spell: caster
    assert finish(g.outing(errand(way, "alive", healer if way == "pay_raise" else None)), g) == "failed"
    assert m.is_dead() and not m.food and g.party.gold == 600 and caster.mp == 99


def test_food_is_shared_out_evenly():
    """What the living and the dead carry, and what is bought."""
    assert sim.shared_out([120, 0, 0, 0], [0, 1, 2, 3]) == [30] * 4
    assert sim.shared_out([10, 80, 0, 0], [0, 2, 3]) == [30, 0, 30, 30]
    assert sim.shared_out([10, 5, 0, 0], [0, 1], 6) == [11, 10, 0, 0]
    whole = sim.shared_out([130, 0, 0, 0], [0, 1, 2, 3])
    assert whole == [33, 33, 32, 32] and sum(whole) == 130
    for food in range(1, 60):
        assert sum(sim.shared_out([food, 7, 0, 3], [0, 2, 3], 5)) == food + 15
    even = paper_game(0, False).view()
    even = replace(even, members=tuple(replace(m, food=f) for m, f in zip(even.members, whole)))
    assert share_would_bring(even) == 0  # so the way is closed
    g = paper_game(0, False)
    for m, food in zip(g.party.members, (10, 80, 0, 0)):
        m.food = food
    g.party.members[1].hp, g.party.members[1].status = 0, Status.DEAD
    g._eat = lambda *a: None
    assert finish(g.outing(errand("share_food", "food", amount=50)), g) == "done"
    assert [m.food for m in g.party.members] == [30, 0, 30, 30]


def test_one_raised_with_no_food_lives_to_be_healed():
    """The commonest death after a resurrection was hunger, before the
    planner was asked: one at 0 HP, whatever the turn. Now nobody is raised
    without a share of the food. The rest packs the food it eats (round 3 of
    Task 8's fixes): the ashes' share first, then what the gold left buys
    at the nearest grocer, and the walk there comes before the healing. The
    gold does not reach the food of a whole rest: it rests till nobody is
    near death."""
    healer = next(s for s in sim.world().book.spots("healer") if s.map_id == 4)
    lived = 0
    for seed in range(20):
        g = paper_game(seed, False)
        g.at, g.party.gold = healer, healer_prices()[RAISE] + 54
        for i, m in enumerate(g.party.members):
            m.food, m.mp = 110 if i == 0 else 0, 0
            if i:
                m.hp, m.status = 0, Status.ASHES if i > 1 else Status.DEAD
        assert finish(g.outing(errand("pay_raise", "alive", healer)), g) == "done"
        assert g.party.gold == 54 and g.party.members[1].hp == 0
        assert min(m.food for m in g._living()) >= g.planner.tree.starving
        g._risk = lambda *a: None
        then = g.planner.now(g.view(), g.book)
        while then.way in ("share_food", "grocer"):
            g._carry_out(then, g.outing(then))
            then = g.planner.now(g.view(), g.book)
        assert then.way == "rest_near_death" and then.spot is None and "keep someone alive" in g.planner.why()
        g._carry_out(then, g.outing(then))
        lived += len(g._living()) == 2 and g.party.members[1].hp > 0
    assert lived == 20


def test_a_short_raid_stays_in_the_top_levels():
    g = paper_game(0, False)
    for m in g.party.members:
        m.level = 25
    g._fails = lambda what: False
    dungeon = g.book.spots("dungeon")[0]
    for way, deep in (("raid_short", False), ("raid", True)):
        g.at, out = Spot(SOSARIA, 44, 20), g.outing(errand(way, "gold", dungeon))
        levels = set()
        for _ in out:
            levels |= {g.at.z} if g.at.map_id != SOSARIA else set()
        assert (max(levels) >= g.planner.tree.top_levels) == deep


def test_a_failed_raid_pays_nothing():
    for level in (5, 25):
        g = paper_game(0, False)
        g.paper = {**g.paper, "fails": {**g.paper["fails"], "raid": 1000}}
        for m in g.party.members:
            m.level = level
        dungeon = g.book.spots("dungeon")[0]
        g.party.gold = 100
        assert finish(g.outing(errand("raid", "gold", dungeon)), g) == "failed" and g.party.gold == 100


def test_a_rest_that_helps_nobody_has_failed():
    """No caster: a point of HP in ten turns is no healing."""
    g = paper_game(0, False)
    g._risk = lambda *a: None
    for m in g.party.members:
        m.level, m.max_hp, m.hp, m.mp, m.food = 20, max_hp_at(20), 100, 0, 200
        m.wisdom = m.intelligence = 0
    assert finish(g.outing(errand("rest_heal", "hp", amount=tree.load().fit)), g) == "failed"
    for m in g.party.members:
        m.hp = m.max_hp - 20
    assert finish(g.outing(errand("rest_heal", "hp", amount=tree.load().fit)), g) == "done"


@pytest.mark.parametrize("amount", [50, 150])
def test_a_grocer_sells_what_the_errand_says(amount):
    """As far as its amount, which the planner sets, and a spare ration each
    (they eat on), as the hands buy; never more, however rich the party."""
    grocer = sim.world().book.spots("grocer")[0]
    g = paper_game(0, False)
    g.at, g.party.gold = grocer, 2000
    buying = errand("grocer", "food", grocer, amount=amount)
    g.planner.errands = [buying]
    for m in g.party.members:
        m.food, m.food_tenths = 0, 0
    g._eat = lambda *a: None
    finish(g.outing(buying), g)
    each = spare_for_each(amount)
    assert [m.food for m in g.party.members] == [each] * 4 and g.party.gold == 2000 - 4 * each


def test_who_is_short_buys_their_own_food_the_hungriest_first():
    """As the hands: each holds what they buy, and who has enough gives none."""
    grocer = sim.world().book.spots("grocer")[0]
    g = paper_game(0, False)
    g.at = grocer
    for m, food in zip(g.party.members, (100, 30, 10, 0)):
        m.food = food
    g._eat = lambda *a: None
    g.party.gold = spare_for_each(50) + spare_for_each(40) + 5
    assert finish(g.outing(errand("grocer", "food", grocer, amount=50)), g) == "done"
    assert [m.food for m in g.party.members] == [100, 35, 51, 51] and not g.party.gold


def test_a_rest_eats_what_its_turns_eat():
    """Each key of a rest is a turn: a ration in ten, as the planner packs."""
    g = paper_game(0, False)
    for m in g.party.members:
        m.food, m.food_tenths = 100, 9
    for _ in range(20):
        list(g._road(10, resting=True))
    assert {m.food for m in g.party.members} == {100 - rations_eaten(200)}


def test_the_poisons_share_is_off_the_bar_of_a_heal():
    """What the planner counts as well enough the healer is not paid for."""
    healer, fit = sim.world().book.spots("healer")[0], tree.load().fit
    for poisoned, heals in ((True, False), (False, True)):
        g = paper_game(0, False)
        g.at, g.party.gold, m = healer, 1000, g.party.members[0]
        m.max_hp, m.hp = 1000, 10 * fit - 50  # five in a hundred short
        m.status = Status.POISONED if poisoned else Status.GOOD
        g._age = lambda steps: None
        finish(g.outing(errand("pay_heal", "hp", healer, amount=fit)), g)
        assert (m.hp == m.max_hp) == heals


def test_the_whirlpool_leaves_the_party_where_the_game_does(monkeypatch):
    g = paper_game(0, False)
    g._fails = lambda what: False
    monkeypatch.setattr(g, "_next_shrine", lambda visited, stats: None)
    out = g._ambrosia(errand("ambrosia_cards", "card:love"))
    next(out)
    assert g.at == Spot(sim.AMBROSIA, *AMBROSIA_LANDING)


def test_a_wipe_ends_the_game():
    g = paper_game(0, False)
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


def test_every_fact_a_way_asks_for_can_be_heard():
    """No cell with a monster in it has to be opened for one."""
    asked = {f for way in tree.load().ways.values() for f in way.knows}
    assert "search" in asked and asked <= sim.told()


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
    g, full = paper_game(3, True), fill.everything()
    explored(g, "explore", "unseen")
    book = explored(g, "explore_sea", "unseen_sea")
    assert not any(map(book.spots, DIG_SITES))  # two isles seen, and nothing known of digging
    g._learn(("dig_isles",))
    for kind in ("town", "dungeon", *DIG_SITES, "whirlpool", "castle", "serpent"):
        assert set(book.spots(kind)) == set(full.spots(kind)), kind
    explored(g, "explore_dungeon", "unexplored")
    explored(g, "explore_depths", "undelved")
    for kind in ("rod:kings", "rod:fire", "rod:force", "rod:snake", "fountain:heal", "fountain:cure", "time_lord"):
        assert set(book.spots(kind)) == set(full.spots(kind)), kind
    explored(g, "talk", "untalked")
    g.party.keys, g.party.gold = 99, 9999
    explored(g, "talk_locked", "locked")
    assert book.knows(*(f for people in sim.world().people.values() for p in people for f in p.facts))


def test_a_missed_place_leaves_no_trace():
    """After the same visit a part of Sosaria that hides nothing and one whose
    place was missed look alike in the notebook: it goes by what the party
    looked over, not by what is there."""
    for way, kind in (
        ("explore", "unseen"), ("explore_sea", "unseen_sea"),
    ):  # fmt: skip
        by_sea = kind == "unseen_sea"
        parts = paper_game(0, True).book.spots(kind)
        none = next(s for s in parts if not sim.hidden(s, by_sea))
        some = next(s for s in parts if sim.hidden(s, by_sea))
        ends = set()
        for seed in range(60):
            left = []
            for spot in (none, some):
                g = paper_game(seed, True)
                g.ship, g.at = True, spot
                finish(g.outing(errand(way, "learn", spot)), g)
                left.append(spot in g.book.spots(kind))
            assert left[0] == left[1], (kind, seed)
            ends.add(left[0])
        assert ends == {True, False}  # some visits see all of it, some do not


def test_a_town_is_crossed_off_by_whom_the_party_has_spoken_to():
    """Useful or not; and a town with people behind doors is written down as
    ``locked`` whatever they may have to say."""
    people = sim.world().people
    assert all(len(ps) > 10 for ps in people.values())
    doors = {mid for mid, ps in people.items() if any(p.locked for p in ps)}
    useful = {mid for mid, ps in people.items() if any(p.locked and p.facts for p in ps)}
    assert useful < doors
    g = paper_game(0, True)
    for spot in sim.world().book.spots("town"):
        g._found("town", spot)
    explored(g, "talk", "untalked")
    assert {sim.world().maps[s.x, s.y] for s in g.book.spots("locked")} == doors


def test_a_shop_behind_a_door_is_not_known_before_the_door_is_opened():
    """On entering, the shops one can walk to are known. The oracle in Lord
    British's castle is not, until the party has been through the doors."""
    town = {sim.world().maps[s.x, s.y]: s for s in sim.world().book.spots("town")}
    castle, yew = town[discovery.CASTLE_MAP], town[discovery.YEW_MAP]
    g = paper_game(0, True)
    for spot in (castle, yew):
        g._found("town", spot)
        g.at = spot
        finish(g.outing(errand("talk", "learn", spot)), g)
    assert [s.map_id for s in g.book.spots("grocer")] == [discovery.YEW_MAP]
    assert discovery.CASTLE_MAP in {s.map_id for s in g.book.spots("healer")}
    assert not g.book.spots("oracle")
    g.at, g.party.keys, g.party.gold = castle, 8, 500
    finish(g.outing(errand("talk_locked", "learn", castle)), g)
    assert [s.map_id for s in g.book.spots("oracle")] == [discovery.CASTLE_MAP]
    assert paper_game(0, False).book.spots("oracle")


@pytest.mark.parametrize("way, need", (("grocer", "food"), ("pub_line", "learn"), ("oracle_line", "learn")))
def test_a_shop_behind_a_door_takes_a_key(way, need):
    """One a visit, as a town is as it was each time one comes back."""
    g = paper_game(0, False)
    kind = g.planner.tree.ways[way].spot
    behind = next(s for s in g.book.spots(kind) if s in sim.world().behind)
    for spot in (behind, *[s for s in g.book.spots(kind) if s not in sim.world().behind][:1]):
        for keys in (0, 2):
            g.at, g.ship, g.party.keys, g.party.gold = spot, True, keys, 900
            g.party.members[0].food = 0
            g.notes.clear()
            g.book._lines.clear()
            opens = keys or spot != behind
            end = finish(g.outing(errand(way, need, spot, amount=100, reserved=900)), g)
            assert need == "learn" or (end == "done") == bool(opens), (spot, keys)
            assert (g.party.gold < 900) == bool(opens)
            assert g.party.keys == keys - (1 if keys and spot == behind else 0)
            assert any("no key" in n for n in g.notes) == (not opens)


def test_a_town_with_only_a_shop_behind_its_doors_is_locked_too(monkeypatch):
    yew = next(s for s in sim.world().book.spots("town") if sim.world().maps[s.x, s.y] == discovery.YEW_MAP)
    grocer = next(s for s in sim.world().book.spots("grocer") if s.map_id == discovery.YEW_MAP)
    there = replace(sim.world(), behind=frozenset({grocer}))
    monkeypatch.setattr(sim, "world", lambda: there)
    g = paper_game(0, True)
    g._found("town", yew)
    g._fails = lambda what: False
    g.at = yew
    finish(g.outing(errand("talk", "learn", yew)), g)
    assert yew in g.book.spots("locked") and grocer not in g.book.spots("grocer")
    g.at, g.party.keys = yew, 8
    finish(g.outing(errand("talk_locked", "learn", yew)), g)
    assert yew not in g.book.spots("locked") and grocer in g.book.spots("grocer")


def test_what_is_over_is_not_interrupted():
    """A hunt whose last fight poisoned someone was "interrupted", and the
    party went back to it afterwards, to do nothing: two hunts at one step."""
    g = kitted_game(0)
    g.party.gold = 20  # too little for a better piece (a mace is 30): it hunts
    e = g.planner.now(g.view(), g.book)
    assert e.way == "hunt"
    g.at = e.spot
    parts = []

    def last_fight(*chances):
        parts.append(1)
        if len(parts) == sim.PARTS:
            for m in g.party.members:
                m.status = Status.POISONED

    g._risk = last_fight
    assert g._carry_out(e, g.outing(e)) == "done"
    assert e not in g.planner.errands


@pytest.mark.parametrize("mode", (False, True))
def test_a_party_near_death_heals_or_finds_the_means_to(mode):
    """Near Moon's healer. One who is hungry, poisoned and broke, the healer
    of the party dead, went to sell gear it did not have until it died."""
    for seed in range(10):
        for broke in (False, True):
            g = kitted_game(seed, mode)
            for m in g.party.members:
                m.level, m.max_hp, m.hp, m.food = 25, 2550, 1, 0 if broke else 40
            for i in (1, 2, 3) if broke else (1, 3):
                g.party.members[i].hp, g.party.members[i].status, g.party.members[i].food = 0, Status.DEAD, 0
            first = g.party.members[0 if broke else 2]
            first.mp, g.party.gold = 0, 0 if broke else 10
            if broke:
                first.status, first.hp = Status.POISONED, 600  # enough for a while
            g.at = Spot(SOSARIA, *BRITISH_GATE)
            first = g.play(1).lines[0]
            if mode:  # it may go and ask for a healer: it knows none
                # Poison first: the broke one is poisoned.
                assert first.way in ("talk", "rest_heal", "rest", "hunt_hurt")  # a hunt: broke, for a bribe to go in with
                assert ("stop the poison" if broke else "keep someone alive") in first.why
            else:
                # With food: a rest for the healer's magic, far shorter than one to heal.
                assert first.way == ("hunt_hurt" if broke else "rest")


def test_a_party_near_death_casts_what_it_can_before_it_hunts():
    """Hungry and broke, the Cleric with magic for a few spells."""
    for level in (5, 25):
        for seed in range(10):
            g = paper_game(seed, False)
            for m in g.party.members:
                m.level, m.max_hp, m.hp, m.food = level, max_hp_at(level), 1, 0
                m.wisdom = m.intelligence = 50
            for i in (1, 3):
                g.party.members[i].hp, g.party.members[i].status = 0, Status.DEAD
            g.party.members[2].mp, g.party.gold = 40, 0
            g.at = Spot(SOSARIA, *BRITISH_GATE)
            assert g.play(1).lines[0].way == "cast_heal"


def test_a_party_near_death_sells_before_it_hunts():
    """No magic and no gold. Gear on the dead is out of reach: they cannot
    trade."""
    for whose, first in ((0, "sell_weapons_hurt"), (1, "hunt_hurt")):
        g = kitted_game(0)
        for i, m in enumerate(g.party.members):
            m.level, m.max_hp, m.hp, m.food, m.mp = 25, max_hp_at(25), 600, 0, 0  # enough for a while
            m.weapon = WeaponType.EXOTIC
            if i in (1, 3):
                m.hp, m.status = 0, Status.DEAD
        g.party.members[whose].weapons[WeaponType.DAGGER] = 1
        g.party.gold, g.at = 0, Spot(SOSARIA, *BRITISH_GATE)
        assert g.play(1).lines[0].way == first
        assert g.party.members[1].weapons.get(WeaponType.DAGGER, 0) == whose
        if not whose:
            assert not g.party.members[0].weapons[WeaponType.DAGGER]


def test_a_new_party_readies_its_gear_first():
    g = paper_game(0, False)
    assert {(m.weapon, m.armor) for m in g.party.members} == {(WeaponType.NONE, ArmorType.NONE)}
    log = g.play(1)
    assert (log.lines[0].way, log.lines[0].result) == ("ready", "done")
    assert {(m.weapon, m.armor) for m in g.party.members} == {(WeaponType.DAGGER, ArmorType.CLOTH)}


def test_each_smith_arms_the_bare_and_buys_his_own_kind():
    for smith, buys, need in (("weapons", "buy_weapons", "armed"), ("armour", "buy_armour", "armoured")):
        g = paper_game(0, False)
        shop, (a, b, *_) = sim.world().book.spots(smith)[0], g.party.members
        for m in g.party.members:
            m.weapon, m.armor = WeaponType.DAGGER, ArmorType.CLOTH
            m.weapons, m.armors = {}, {}
        a.weapon, a.armor, g.at, g.party.gold = WeaponType.NONE, ArmorType.NONE, shop, 100
        assert finish(g.outing(errand(buys, need, shop, amount=1)), g) == "done"
        assert (a.weapon, a.armor) == ((WeaponType.DAGGER, ArmorType.NONE) if smith == "weapons" else (WeaponType.NONE, ArmorType.CLOTH))
        piece = PIECE["dagger" if smith == "weapons" else "cloth"]  # the cheapest, and what is sold back
        assert g.party.gold == 100 - piece
        b.weapons[WeaponType.DAGGER] = b.weapons[WeaponType.SWORD_P2] = b.armors[ArmorType.CLOTH] = 1
        g.party.gold = 0
        assert finish(g.outing(errand(f"sell_{smith}", "gold", shop)), g) == "done"
        assert g.party.gold == piece
        assert b.weapons[WeaponType.SWORD_P2] == 1  # no smith deals in it


@pytest.mark.parametrize("way", ("pay_raise", "cast_raise"))
def test_the_dead_are_handed_food_before_they_are_raised(way):
    g = paper_game(0, False)
    g.party.gold = 500
    g.party.members[2].max_mp = g.party.members[2].mp = 99
    for m in g.party.members:
        m.food = 100
    dead = g.party.members[1]
    dead.hp, dead.status, dead.food = 0, Status.DEAD, 0
    assert finish(g.outing(errand(way, "alive", sim.world().book.spots("healer")[0])), g) == "done"
    food = [m.food for m in g.party.members]
    assert max(food) - min(food) <= 1 and sum(food) > 280 and not dead.is_dead()  # what was eaten on the way is gone


def test_nothing_in_a_game_is_kept_by_an_address():
    """Python gives the address of a thing that is gone to the next one."""
    source = Path(sim.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\bid\(", source)


def test_nobody_out_of_reach_is_listened_to():
    castle = [p for p in sim.world().people[discovery.CASTLE_MAP]]
    assert [(p.facts, p.locked) for p in castle if p.facts] == [(("dawn", "dawn_where"), True)]
    assert not sim.world().people.get(2)


def test_the_places_to_be_found_are_the_walkthroughs():
    full = fill.everything()
    places = {(kind, spot) for kind, spot in sim.world().places}
    for kind in ("town", "dungeon", *DIG_SITES, "whirlpool", "castle", "dawn", "serpent"):
        assert {s for k, s in places if k == kind} == set(full.spots(kind)), kind


def test_dawn_tells_only_what_the_hands_hear_there():
    """The wizard who blocks the way and the one behind him; the others'
    lines, and what they would teach, the party has to come by elsewhere."""
    for seed in range(10):
        g = paper_game(seed, True)
        g.book.add("dawn", dawn := sim.world().book.spots("dawn")[0])
        before = set(g.book.facts)
        while dawn in g.book.spots("dawn"):
            finish(g.outing(errand("dawn_wizard", "learn", dawn)), g)
            g.at = dawn
        assert set(g.book.facts) - before == {"dig", "dig_isles"}


def test_dawn_is_crossed_off_once_it_has_told_all():
    """Each visit costs the powders, and the party comes back until the
    walled-in wizard has told his line."""
    for seed in range(10):
        g = paper_game(seed, True)
        dawn = sim.world().book.spots("dawn")[0]
        g.book.add("dawn", dawn)
        while dawn in g.book.spots("dawn"):
            g.party.powder = 5
            finish(g.outing(errand("dawn_wizard", "learn", dawn)), g)
            assert g.party.powder == 2
            g.at = dawn
        assert g.book.knows("dig_isles", "dig")
        assert not g.book.add("dawn", dawn)


def test_the_circle_is_crossed_off_when_another_has_told_what_to_yell():
    g = paper_game(0, True)
    circle = sim.world().book.spots("circle")[0]
    g.book.add("circle", circle)
    g._learn(("evocare",))
    assert not g.book.spots("circle") and not g.book.add("circle", circle)


def test_a_wound_in_the_last_castle_is_seen_to_there():
    """Nobody walks out for a healer and back in: a party that leaves has been
    driven back."""
    inside = []

    class Watched(sim.Game):
        def _carry_out(self, e, outing):
            was = self.at.map_id
            result = super()._carry_out(e, outing)
            if was == sim.CASTLE and e.way != "enter_castle":
                inside.append((e.way, e.spot))
            return result

    for seed in range(12):
        Watched(seed, False, build_party()).play(sim.MOST_ERRANDS)
    assert inside and {way for way, _ in inside} <= {"cast_heal", "rest_heal_town", "cast_cure", "share_food"}


def test_a_party_on_foot_sees_the_whirlpool_and_stays_on_land(monkeypatch):
    """It is seen from the shore, at sea: the party is not put there."""
    g = paper_game(0, True)
    monkeypatch.setattr(g, "_fails", lambda what: False)
    whirlpool = sim.world().book.spots("whirlpool")[0]
    size = tree.load().region
    region = next(s for s in g.book.spots("unseen") if (s.x // size, s.y // size) == (
        whirlpool.x // size, whirlpool.y // size))
    g.at = Spot(SOSARIA, *g.costs.gate(region))
    finish(g.outing(errand("explore", "learn", region)), g)
    assert whirlpool in g.book.spots("whirlpool") and not g.ship
    assert g.at != whirlpool and g._passable(g.at)
