"""Places where the old autoplay lost games by going round in circles
(docs/analysis/open-questions.md), and what the planner does there.

Each test puts the party in such a place and answers 200 errands as the game
did: walking eats food, a hunt brings a little gold, and what failed then goes
on failing."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Callable, NamedTuple

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import TOP_LEVEL
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import Book
from py_exodus.quest.planner import (
    ASIDE_GOLD,
    ASIDE_STEPS,
    ASIDE_TIMES,
    Errand,
    Planner,
)
from py_exodus.quest.view import CARDS, MARKS, Spot, View, measure
from py_exodus.special_commands import BRIBE
from tests.quest_helpers import AMBROSIA_GOLD, ARMS, DEPTHS_LEVEL, DEPTHS_TORCHES, KEYS, discovery_book, everyone, nearest_ground, outcome, view

ERRANDS = 200
FIRE = MAP_NAME_TO_ID["FIRE"]
MEAL = 20  # steps in the open on which a member eats 1 food
RAIDS = ("raid", "raid_short")
DUNGEON_WAYS = {*RAIDS, "explore_dungeon", "explore_depths", "touch_kings", "touch_fire", "touch_force", "touch_snake"}

#: How an errand comes back: "done", "failed", or "stopped" by something that
#: has happened to the party on the way; and the party.
Answer = Callable[[Errand, View], tuple[str, View]]


class Turn(NamedTuple):
    way: str
    spot: Spot | None
    before: View
    after: View
    result: str
    start: int  # steps gone by
    aside: int  # how long its way is to be set aside if it failed
    book: int  # its changes, before
    learned: bool


@pytest.fixture(scope="module")
def t():
    return tree.load()


@pytest.fixture(scope="module")
def c():
    return costs.load()


@pytest.fixture
def full():
    return fill.everything()


@pytest.fixture
def p(t, c):
    return Planner(t, c)


def run(p: Planner, v: View, book: Book, answer: Answer, errands: int = ERRANDS) -> list[Turn]:
    """``answer`` is given the errand and the party as it arrives there,
    hungrier by the way and by what such an outing was recorded to eat; with
    no place it stays where it was."""
    log: list[Turn] = []
    clock = 0
    for _ in range(errands):
        e = p.now(v, book)
        walk = p.costs.travel(v.at, e.spot) if e.spot else 0
        cost, level = p.tree.ways[e.way].cost, v.members[0].level
        at_once = p.tree.ways[e.way].counter and costs.at_the_counter(cost, v.at, e.spot)  # the planner prices it so too
        steps = walk + p.costs.do(costs.HERE if at_once else cost, level)
        eaten = -p.costs.outcome(cost, level)["food"] // 4
        meals = math.ceil(walk / MEAL) + eaten if eaten else math.ceil(steps / MEAL)
        there = replace(v, at=e.spot or v.at)
        there = replace(there, members=tuple(replace(m, food=max(0, m.food - meals)) for m in v.members))
        known = book.changes
        result, after = answer(e, there)
        aside = min(ASIDE_STEPS, ASIDE_TIMES * steps)
        log.append(Turn(e.way, e.spot, v, after, result, clock, aside, known, book.changes > known))
        p.tick(steps)
        if result != "stopped":
            p.over(result, after, book, 0)
        v, clock = after, clock + steps
    nothing_repeated_for_nothing(log)
    return log


def nothing_repeated_for_nothing(log: list[Turn]) -> None:
    """What failed is not tried again at that place (or, with no place, on
    that square) until the steps, gold, level or notebook have changed (the
    gold at some time since: what the errand packs is bought with it); and
    what went well left the party with something it did not have."""

    def had(v: View) -> View:
        return replace(everyone(v, food=0), at=Spot(0, 0, 0))

    def fed(v: View) -> int:
        return sum(m.food for m in v.members)

    def hungriest(v: View) -> int:
        return min(m.food for m in v.members if m.alive)

    failed: dict[tuple, Turn] = {}
    since: dict[tuple, int] = {}  # by what failed, the most gold the party has had since
    for n, turn in enumerate(log):
        since = {k: max(gold, turn.before.gold) for k, gold in since.items()}
        key = (turn.way, turn.spot or turn.before.at)
        last = failed.pop(key, None)
        assert (
            last is None
            or turn.start >= last.start + last.aside
            or since[key] >= last.after.gold + ASIDE_GOLD
            or [m.level for m in turn.before.members] != [m.level for m in last.after.members]
            or turn.book != last.book
        ), (n, key)
        if turn.result == "failed":
            failed[key], since[key] = turn, turn.after.gold
        elif turn.result == "done":
            gained = fed(turn.after) > fed(turn.before) or had(turn.after) != had(turn.before)
            gained |= hungriest(turn.after) > hungriest(turn.before)
            assert gained or turn.learned, (n, key)


def ways(log: list[Turn]) -> list[str]:
    return [turn.way for turn in log]


def veteran(level=12, **kw) -> View:
    """Has the Marks and the Exotics; wants the stats next."""
    v = view(levels=(level,) * 4, hp=(1200,) * 4, **{"torches": 30, "keys": 8, **kw})
    return everyone(v, max_hp=1200, armed=True, armoured=True, marks=frozenset(MARKS), exotics=ARMS, stats_short=10)


def novice(level=DEPTHS_LEVEL, **kw) -> View:
    """Has the Mark of Kings; wants the Exotics, then the other Marks."""
    return everyone(view(levels=(level,) * 4, **{"torches": DEPTHS_TORCHES, **kw}), armed=True, armoured=True, marks=frozenset({"kings"}))


@pytest.fixture
def well(t, c) -> Answer:
    """It goes well. A level takes more hunts than these games have."""

    def answer(e, v):
        after = outcome(e, v, t, c)
        return "done", everyone(after, ready_to_rise=False) if e.way in ("hunt", *RAIDS) else after

    return answer


# --- the positions --------------------------------------------------------------


@pytest.mark.parametrize("dungeons", (1, 3, 7))
def test_the_dungeon_door(p, full, well, dungeons):
    """Every raid ended at the door, for want of a chest that could be
    reached, and the party was sent in again at once, to the step cap. This
    guards that a door that failed is left alone, and not for good. The food
    and the gold a raid wants space the tries out as well, so the length of
    the time it is set aside has a test of its own, below."""
    book = fill.everything()
    for door in book.spots("dungeon")[dungeons:]:
        book.cross_off("dungeon", door)

    def answer(e, v):
        return ("failed", v) if e.way in RAIDS else well(e, v)

    log = run(p, veteran(ship=True), book, answer)
    assert log[0].way in RAIDS
    last: dict[tuple[str, Spot], Turn] = {}
    for turn in log:
        if turn.way in RAIDS:
            door = (turn.way, turn.spot)
            if was := last.get(door):  # 500 gold more opens it early, and may go on its food before the party is back there
                back = turn.start >= was.start + was.aside  # ten times a short raid is under ASIDE_STEPS
                held = max(t.before.gold for t in log if was.start < t.start <= turn.start)
                assert back or held >= was.after.gold + ASIDE_GOLD
            last[door] = turn
    assert len({spot for _, spot in last}) > 1 or dungeons == 1
    assert sum(w in RAIDS for w in ways(log)) > len(last)  # and it does try again
    # Meanwhile it earns its gold by hunting, and eats.
    assert set(ways(log)) <= {*RAIDS, "hunt", "grocer", "ambrosia_stats"}
    assert ways(log).count("hunt") > ERRANDS / 3
    assert min(m.food for turn in log for m in turn.after.members) > 0


def test_the_dungeon_door_is_set_aside_for_all_its_steps(p, full):
    """One dungeon, and a party that stays as it is, so that nothing but the
    steps can open the door again."""
    for door in full.spots("dungeon")[1:]:
        full.cross_off("dungeon", door)
    v, steps = veteran(ship=True), 0
    assert p.now(v, full).way == "raid"
    p.over("failed", v, full, 10)
    while p.now(v, full).way != "raid":
        p.tick(100)
        p.over("done", v, full, 0)
        steps += 100
    assert steps == 2000


@pytest.mark.parametrize("dungeons", (1, 2))
def test_the_dungeon_door_is_tried_again(p, full, well, dungeons):
    """Each door open again after the first try. The 500 gold that open the
    raid go on food for it, which closes it while it waits at the grocer's:
    each failure sets it aside afresh, and it is still tried again soon."""
    for door in full.spots("dungeon")[dungeons:]:
        full.cross_off("dungeon", door)
    tried = set()

    def answer(e, v):
        if e.way in RAIDS and (e.way, e.spot) not in tried:
            tried.add((e.way, e.spot))
            return "failed", v
        return well(e, v)

    log = run(p, veteran(ship=True), full, answer)
    raids = [turn for turn in log if turn.way in RAIDS]
    again = next(turn for turn in raids if turn.result == "done")
    assert len({turn.spot for turn in raids[: raids.index(again)]}) == dungeons
    assert again.start < 3 * ASIDE_STEPS
    assert "ambrosia_stats" in ways(log)


@pytest.mark.parametrize("gold, food", ((0, 60), (0, 150), (300, 60)))
def test_no_frigate_comes(p, full, well, gold, food):
    """On a spit by Death Gulch, with every Mark and Card: 8,600 steps up and
    down for a ship, until the party starved. Here it hunts and eats, for
    nothing but a ship, and is still there to sail when one comes."""
    v = replace(veteran(TOP_LEVEL, gold=gold, food=(food,) * 4, at=Spot(0, 51, 57)), cards=frozenset(CARDS))
    v = everyone(v, stats_short=0)

    def answer(e, v):
        result, after = well(e, v)
        return result, replace(after, ship=False)

    log = run(p, v, full, answer)
    assert set(ways(log)) <= {"hunt", "grocer", "share_food"} and ways(log).count("hunt") > ERRANDS / 2
    assert min(m.food for turn in log for m in turn.after.members) > 0
    v = replace(log[-1].after, ship=True)
    for _ in range(30):  # one has come
        e = p.now(v, full)
        if e.way == "set_out":
            break
        v = well(e, v)[1]
        p.tick(100)
        p.over("done", v, full, 0)
    assert e.way == "set_out" and v.ship


def test_no_frigate_is_no_reason_to_leave_the_rest(p, full):
    """With the Marks still to be had, it goes for those."""

    def answer(e, v):
        return "done", replace(outcome(e, v, p.tree, p.costs), ship=False)

    log = run(p, novice(food=(60,) * 4, at=Spot(0, 51, 57)), full, answer)
    assert {"touch_fire", "touch_force", "touch_snake"} <= set(ways(log))
    assert log[-1].after.members[0].level == TOP_LEVEL
    assert min(m.food for turn in log for m in turn.after.members) > 0


@pytest.mark.parametrize("hp", (150, 60))
def test_healer_and_dig_site(p, full, well, hp):
    """One poisoned survivor with 438 gold took turns, on every step, between
    the healer's ship and the dig site. A curing fountain is nearer, in a
    dungeon 13 steps off, but that is no place for one alone."""
    v = novice(ship=True, dead=(1, 2, 3), hp=(hp,) * 4, food=(150, 0, 0, 0), gold=438, at=full.spots("dig:armour")[0])
    v = replace(v, members=(replace(v.members[0], poisoned=True), *v.members[1:]))
    healers = {p.costs.gate(s) for s in full.spots("healer")}
    first = p.now(v, full)
    assert (first.way, first.need, first.spot.map_id != 0) == ("pay_cure", "cured", True)
    # The way there, step by step, the poison at work.
    x, y = p.costs.gate(first.spot)
    while v.at[1:3] != (x, y):
        at = Spot(0, v.at.x + (x > v.at.x) - (x < v.at.x), v.at.y)
        if at == v.at:
            at = Spot(0, x, v.at.y + (y > v.at.y) - (y < v.at.y))
        v = everyone(replace(v, at=at), hp=v.members[0].hp - 1)
        p.tick(1)
        e = p.now(v, full)
        assert e.way in ("pay_cure", "pay_heal") and e.spot == first.spot
    log = run(p, v, full, well, 2 * ERRANDS)  # three raisings, at a hunt's gold
    cured = ways(log).index("pay_cure")
    assert set(ways(log)[:cured]) <= {"pay_heal"}
    # Then it hunts on the ground nearest a healer for what the dead cost, one by one.
    by_a_healer = {nearest_ground(p, full, Spot(0, *gate)) for gate in healers}
    raised = len(log) - ways(log)[::-1].index("pay_raise")
    for turn in log[cured:raised]:
        assert turn.way in ("pay_cure", "hunt", "pay_raise", "grocer", "rest", "rest_heal", "pay_heal", "pay_heal_poor", "fountain", "share_food"), turn
        assert turn.way != "hunt" or turn.spot in by_a_healer
    for turn in log:
        assert turn.way not in ("fountain", "cure_fountain") or all(m.alive for m in turn.before.members)
    assert all(m.alive for m in log[-1].after.members)
    assert log[-1].after.members[0].exotics == ARMS  # and back to the dig in the end


def test_dawn_without_gold(p, full, well):
    """Dawn's guards are held off by stopping time, three times, and by two bribes;
    parties that came without were killed. Here every way to find out more teaches nothing."""
    book = Book()
    book.learn("mark_kings")
    book.learn("dawn")
    for kind in ("town", "lord_british", "grocer", "healer", "guild", "pub", "oracle", "dungeon"):
        book.add(kind, full.spots(kind)[0])
    book.add("untalked", full.spots("town")[1])
    book.add("walled_in", full.spots("dawn")[0])
    book.add("unseen", discovery_book().spots("unseen")[0])
    v = novice(12, torches=0, at=Spot(0, 37, 52))

    def answer(e, v):
        if e.need == "learn":
            return "failed", replace(v, gold=v.gold - e.reserved)
        return ("failed", v) if e.way in RAIDS else well(e, v)

    log = run(p, v, book, answer)
    for turn in log:
        assert turn.way != "dawn_wizard" or turn.before.gold >= 2 * BRIBE and turn.before.powders >= 3
    assert {"talk", "pub_line", "explore"} <= set(ways(log))
    # It is those: with them in hand, and the rest tried, it goes.
    q, rich = Planner(p.tree, p.costs), replace(v, gold=2 * BRIBE, powders=3)
    for _ in range(8):
        e = q.now(rich, book)
        if e.way == "dawn_wizard":
            break
        q.over("failed", rich, book, 10)
    assert e.way == "dawn_wizard" and e.reserved == 2 * BRIBE


@pytest.mark.parametrize("food", (150, 120))
def test_keys_do_not_undo_the_trip(p, full, well, food):
    """What the keys cost must not send the party off to raid for the trip's
    gold, to come back short of something else."""
    log = run(p, veteran(ship=True, gold=AMBROSIA_GOLD + 1500, keys=0, food=(food,) * 4), full, well)
    trip = ways(log).index("ambrosia_stats")
    assert "buy_keys" in ways(log)[:trip] and set(ways(log)[:trip]) <= {"buy_keys", "grocer"} and trip <= 3
    assert log[trip].before.gold >= AMBROSIA_GOLD and log[trip].before.keys == KEYS
    assert ways(log).count("buy_keys") == 1


def test_keys_are_in_the_price_of_the_trip(p, full, well):
    """100 over the trip's gold would do without the keys. What is wanted in all comes first, and
    nothing is earned again once the keys are bought. It has food to spare:
    what it eats on the way to the keys is not the question here."""
    log = run(p, veteran(ship=True, gold=AMBROSIA_GOLD + 100, keys=0, food=(250,) * 4), full, well)
    keys, trip = ways(log).index("buy_keys"), ways(log).index("ambrosia_stats")
    assert log[keys].before.gold >= AMBROSIA_GOLD + 400
    assert set(ways(log)[keys + 1 : trip]) <= {"grocer"}


@pytest.mark.parametrize("gold", (0, 300))
def test_no_light(p, full, well, gold):
    """The last torch burns out on the way to the Mark of Fire, and nobody
    can make light. Parties went in and out of the door for good."""
    v = replace(everyone(novice(), exotics=ARMS), gold=gold)
    mark = p.now(v, full)
    assert (mark.way, mark.out) == ("touch_fire", True)
    dark = replace(v, torches=0, at=Spot(mark.spot.map_id, 1, 1, 3), signals=frozenset({"dark"}))

    def answer(e, v):
        if e.way == "leave":
            return "done", replace(v, signals=frozenset(), at=Spot(0, *p.costs.gate(v.at)))
        if e.way in DUNGEON_WAYS:
            if v.torches < 10:
                return "stopped", replace(v, torches=0, signals=frozenset({"dark"}))
            v = replace(v, torches=v.torches - 10)
        return well(e, v)

    log = run(p, dark, full, answer)
    assert (log[0].way, log[0].result) == ("leave", "done")
    assert ways(log).count("leave") == 1
    back = next(n for n, turn in enumerate(log) if turn.way in DUNGEON_WAYS)
    assert (log[back].way, log[back].spot) == ("touch_fire", mark.spot)
    assert log[back].before.torches >= 10 and "buy_torches" in ways(log)[:back]
    assert set(ways(log)[1:back]) <= {"hunt", "buy_torches"}
    assert {"touch_force", "touch_snake"} <= set(ways(log))


@pytest.mark.parametrize("learning", (True, False))
def test_no_light_and_no_guild_known(p, full, well, learning):
    """Out of the dark first, then to find a guild; but never back in
    without torches, even when nothing is to be learned."""
    book = Book()
    for fact in ("mark_kings", "marks_dungeons"):
        book.learn(fact)
    for kind in ("town", "lord_british", "grocer", "healer", "rod:fire"):
        book.add(kind, full.spots(kind)[0])
    book.add("unseen", discovery_book().spots("unseen")[0])
    v = replace(everyone(novice(), exotics=ARMS, stats_short=0), gold=300)
    mark = p.now(v, book)
    assert (mark.way, mark.out) == ("touch_fire", True)
    dark = replace(v, torches=0, at=Spot(mark.spot.map_id, 1, 1, 3), signals=frozenset({"dark"}))
    guild = full.spots("guild")[0]

    def answer(e, v):
        if e.way == "leave":
            return "done", replace(v, signals=frozenset(), at=Spot(0, *p.costs.gate(v.at)))
        if e.need == "learn":
            return ("done" if learning and book.add("guild", guild) else "failed"), v
        if e.way in DUNGEON_WAYS:
            assert v.torches >= 10
            v = replace(v, torches=v.torches - 10)
        return well(e, v)

    log = run(p, dark, book, answer, 60)
    assert log[0].way == "leave" and ways(log).count("leave") == 1
    if learning:
        assert log[1].way in p.tree.needs["learn"].ways and "buy_torches" in ways(log)
        assert "touch_fire" in ways(log)
    else:
        assert {"explore", "hunt"} <= set(ways(log)) and not DUNGEON_WAYS & set(ways(log))


@pytest.mark.parametrize("trouble", ("hungry", "poisoned", "dying"))
def test_no_light_and_something_worse(p, full, well, trouble):
    """That comes first, and takes the party out of the dungeon; but then it
    does not go back in without torches either."""
    v = replace(everyone(novice(), exotics=ARMS), gold=600)
    mark = p.now(v, full)
    dark = replace(v, torches=0, at=Spot(mark.spot.map_id, 9, 9, 3), signals=frozenset({"dark"}))
    for kind in ("fountain:heal", "fountain:cure"):
        for fountain in full.spots(kind):
            full.cross_off(kind, fountain)
    if trouble == "hungry":
        dark = everyone(dark, food=10)
    else:
        last = replace(dark.members[3], **({"poisoned": True} if trouble == "poisoned" else {"hp": 20}))
        dark = replace(dark, members=(*dark.members[:3], last))

    def answer(e, v):
        if e.way in DUNGEON_WAYS:
            assert v.torches >= 10
            v = replace(v, torches=v.torches - 10)
        if e.way == "leave":
            v = replace(v, at=Spot(0, *p.costs.gate(v.at)))
        return well(e, v if e.way in ("rest", "rest_heal") else replace(v, signals=frozenset()))

    log = run(p, dark, full, answer)
    back = next(n for n, turn in enumerate(log) if turn.way in DUNGEON_WAYS)
    assert (log[back].way, log[back].spot) == ("touch_fire", mark.spot)
    assert "buy_torches" in ways(log)[:back]


@pytest.mark.parametrize("trouble", ("hungry", "poisoned", "dying"))
def test_a_torch_in_hand_is_lit_before_the_way_out_for_something_worse(p, full, trouble):
    """One turn: the walk out for food or a cure is not made in the dark
    (the user, 2026-12-22)."""
    dark = replace(novice(torches=1, at=Spot(FIRE, 9, 9, 3)), signals=frozenset({"dark"}))
    if trouble == "hungry":
        dark = everyone(dark, food=10)
    else:
        last = replace(dark.members[3], **({"poisoned": True} if trouble == "poisoned" else {"hp": 20}))
        dark = replace(dark, members=(*dark.members[:3], last))
    e = p.now(dark, full)
    assert (e.way, e.emergency) == ("light_torch", "unlit")
    p.over("done", replace(dark, torches=0, signals=frozenset()), full, 1)
    after = p.now(replace(dark, torches=0, signals=frozenset()), full)
    assert after.emergency == {"hungry": "starving"}.get(trouble, trouble)


def test_out_of_the_dark_first_whatever_is_set_aside(p, full):
    """Every other way of every need has failed on this very square."""
    dark = replace(novice(torches=0, at=Spot(FIRE, 1, 1, 3)), signals=frozenset({"dark"}))
    p.now(dark, full)
    for way in p.tree.ways.values():
        for spot in full.spots(way.spot) if way.spot else ():
            p._aside[way.id, spot, False] = (full.changes, 9, 0, 0)
        if way.id != "leave":
            p._aside[way.id, dark.at, True] = (full.changes, 9, 0, 0)
    p.errands.clear()
    p._served.clear()
    for book in (full, Book()):
        e = p.now(dark, book)
        assert (e.way, e.emergency, e.out) == ("leave", "no_light", True)
        p.errands.clear()
        p._served.clear()


def test_nobody_can_heal(p, full, well):
    """No caster, hurt, 300 gold, and every hunt and raid hurts again. It
    eats before it goes to be healed."""
    v = novice(6, gold=300, hp=(30,) * 4)

    def answer(e, v):
        result, after = well(e, v)
        if e.way in ("hunt", *RAIDS, "touch_fire", "capture"):
            after = replace(after, members=tuple(replace(m, hp=max(1, m.hp - 40)) for m in after.members))
        return result, after

    log = run(p, v, full, answer)
    healing = {"pay_heal", "rest", "fountain"}
    assert log[0].way in healing
    assert "cast_heal" not in ways(log)
    for turn in log:
        if not measure(turn.before, p.tree.needs["not_dying"].test):
            hungry = min(m.food for m in turn.before.members) < p.tree.starving
            assert turn.way in healing or (hungry and turn.way == "grocer"), turn
    assert healing & set(ways(log)[1:]) and "hunt" in ways(log)
