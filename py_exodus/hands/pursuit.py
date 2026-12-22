"""A town, or Dawn, that has turned on the party: its guards held off, and
the way out past them. Time is stopped when one is near; with nothing left to
stop it by, he is kept away from, or bribed while the gold lasts. No fight is
begun.

Who hunts the party steps toward it at every turn. That step is the game's
own rule (world/monster_step.py) and has no dice in it: a wall between him
and the party holds him. So the party works out where each guard it has seen
on this visit is by now, and the way it can go on which none gets to it.
"""
from __future__ import annotations

from collections.abc import Collection
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count

from py_exodus.constants import SIZE, Spell, Transport
from py_exodus.hands.answers import Do
from py_exodus.hands.chart import BESIDE, Chart, Square
from py_exodus.hands.eyes import MONSTERS, Figure, Sight
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Next, Order, Walk
from py_exodus.hands.shops import join_gold
from py_exodus.hands.town_jobs import GUARD, forget_paid, pay_off
from py_exodus.special_commands import BRIBE
from py_exodus.world.monster_step import step, terrain_ok

#: Squares off at which a guard who hunts the party has time stopped: his
#: next step is beside the party, and the one after it a fight.
NEAR = 2
#: How many ways it could stand with the party and those after it are looked
#: at, at most, for a way out past them.
_LOOKED_AT = 200_000
#: Steps a fight counts for: more than any way round it.
_FIGHT = 1_000
_KING = "lord_british"  # he hunts the party as the guards do, and takes no bribe

Him = tuple[str, int, int]  # what he looks like, and where he is
Them = tuple[tuple[int, Him], ...]
_State = tuple[Square, Them, int]  # the party, those after it, and the bribes it can pay


def hold_off(order: Order, sight: Sight) -> Do | None:
    """While the party has something to do among those who hunt it: time is
    stopped when a guard is near; with nothing left to stop it by, one
    straight beside the party is bribed. None: no guard is near, time stands
    still, or nothing is left; the party goes on."""
    if stopping := _stop_time(sight):
        return stopping
    guards = [(f.x, f.y) for f in _hunters(sight) if f.name == GUARD]
    forget_paid(order, guards)
    beside = next(((x, y) for x, y in guards if (x - sight.x, y - sight.y) in KEYS), None)
    return None if sight.time_stopped or beside is None else _pay(order, sight, beside)


def out_of_town(order: Order, sight: Sight, chart: Chart, wary: frozenset[Square] = frozenset()) -> Next:
    """The next thing on the way out to Sosaria, past those who hunt the
    party if any do. ``wary``: squares to keep off while nobody is to be
    dodged. The gold is in one purse before a guard is near: a bribe is one
    member's, and joining it takes a turn."""
    out = Walk(sight.map_id, chart.ways_out(sight.map_id), wary=wary)
    if stopping := _stop_time(sight):
        return stopping
    if not sight.hunted or sight.time_stopped or sight.time_stops:
        return out
    living, all_of_it = sight.living, sum(m.gold for m in sight.members)
    richest = max(living, key=lambda i: living[i].gold)
    if all_of_it >= BRIBE and not _near(sight) and isinstance(joining := join_gold(order, sight, richest, all_of_it), Do):
        return joining
    them = {who: (name, x, y) for who, name, x, y in order.guards}
    here, now = [sight.x, sight.y], [list(him) for him in order.guards]
    way = order.memory.get("past", [])[1:]
    if not way or way[0][1:] != [here, now] or tuple(way[0][0]) in {(f.x, f.y) for f in sight.figures if f.who not in them}:
        way = _way_past(sight, chart, them)
    order.memory["past"] = way
    if not way:
        return out
    to = tuple(way[0][0])
    guards = {him[1:] for him in them.values()}
    forget_paid(order, guards)
    if to in guards:
        return _pay(order, sight, to) or out
    return Do("space") if to == (sight.x, sight.y) else Walk(sight.map_id, (to,), trip=f"past {to}")


def _stop_time(sight: Sight) -> Do | None:
    """By the spell if someone has the magic for it, else by a powder, when a
    guard who hunts the party is near and time does not stand still."""
    if sight.time_stopped or not _near(sight):
        return None
    casters = {i: m.mp for i, m in sight.living.items() if m.stops_time}
    if casters:
        caster = max(casters, key=casters.__getitem__)
        return Do("c", (("cast:member", str(caster)), ("cast:letter", Spell.ALTAIR.code.lower())))
    holder = sight.holder("powders")
    return Do("n", (("negate:member", str(holder)),)) if holder else None


def _near(sight: Sight) -> bool:
    guards = (f for f in _hunters(sight) if f.name == GUARD)
    return any(max(abs(f.x - sight.x), abs(f.y - sight.y)) <= NEAR for f in guards)


def _pay(order: Order, sight: Sight, guard: Square) -> Do | None:
    paying = pay_off(order, sight, KEYS[guard[0] - sight.x, guard[1] - sight.y])
    return paying if isinstance(paying, Do) else None


def _hunters(sight: Sight) -> list[Figure]:
    """Those in sight who come at the party."""
    return [f for f in sight.figures if f.hostile and f.who >= 0 and f.name not in MONSTERS]


def known(before: dict[int, Him], last: Sight | None, sight: Sight, chart: Chart) -> dict[int, Him]:
    """The guards of the town, and who else would come at the party, by their
    numbers: where each in sight is; and one seen before on this visit,
    where he must be now, by the step they take at each turn once they hunt
    the party. One who is not where he should be is no longer known."""
    if sight.place != "town" or last is None or last.map_id != sight.map_id:
        before = {}
    elif sight.hunted and sight.turn != last.turn and not (last.time_stopped or sight.time_stopped):
        then = _follow((sight.x, sight.y), tuple(before.items()), _ground(sight, chart, before))
        before = dict(then[0])
    in_sight = {f.who: (f.name, f.x, f.y) for f in sight.figures if f.name in (GUARD, _KING) or f in _hunters(sight)}
    return {who: him for who, him in before.items() if him[1:] not in sight.seen} | in_sight


def _ground(sight: Sight, chart: Chart, them: Collection[int]) -> frozenset[Square]:
    """Where those who hunt the party can step in the town: on the ground
    they walk on, but not onto the others in sight."""
    others = {(f.x, f.y) for f in sight.figures if f.who not in them}
    return _walked(chart, sight.map_id, chart.land(sight.map_id)) - others


def _follow(party: Square, them: Them, ground: frozenset[Square]) -> tuple[Them, bool]:
    """Those who hunt the party a turn later, the last in the town's list
    first, as the game moves them; and whether one of them got to it. He is
    gone then: the fight is won or it is all over. It costs the rest a turn."""
    now = dict(them)
    for who in sorted(now, reverse=True):
        name, *at = now[who]
        taken = {him[1:] for him in now.values()}
        to = step(tuple(at), party, (SIZE, SIZE), False, lambda x, y: (x, y) in ground and (x, y) not in taken)
        if to == "attack":
            del now[who]
            return tuple(now.items()), True
        if to:
            now[who] = (name, *to)
    return tuple(now.items()), False


def _way_past(sight: Sight, chart: Chart, them: dict[int, Him]) -> list[list]:
    """The cheapest way out of the town past ``them``, turn by turn: the
    square the party does something to (a step, a turn passed on its own, a
    guard bribed), and where it and they are before. It is counted in steps
    and what counts for steps: a bribe one for each piece of gold, a fight
    that can't be kept out of more than any way round it. None is found:
    the best there was when it had looked long enough. Empty: no way out is
    known from here."""
    out, here = _steps_out(chart, sight.map_id, chart.land(sight.map_id)), (sight.x, sight.y)
    if here not in out:
        return []
    ground, purses = _ground(sight, chart, them), max(m.gold for m in sight.members) // BRIBE
    still = {(f.x, f.y) for f in sight.figures if f.who not in them}
    begin: _State = here, tuple(sorted(them.items())), purses
    came: dict[_State, tuple[_State, Square] | None] = {begin: None}  # from where, and by what
    ahead, order = [(out[here], 0, 0, begin)], count(1)
    while ahead:
        _, _, cost, state = heappop(ahead)
        (x, y), after, bribes = state
        if state[0] not in out or len(came) > _LOOKED_AT:
            break
        guards = {him[1:]: i for i, (_, him) in enumerate(after)}
        for to in ((x, y), *((x + dx, y + dy) for dx, dy in BESIDE)):
            party, left, paid = to, after, 0
            if to in guards:
                i = guards[to]
                if not bribes or after[i][1][0] != GUARD:
                    continue
                party, left, paid = (x, y), after[:i] + after[i + 1 :], 1
            elif to in still or to not in out and not chart.takes_away(sight.map_id, *to):
                continue
            left, fought = _follow(party, left, ground) if party in out else (left, False)
            if fought:  # a turn ends the fight
                left, _ = _follow(party, left, ground)
            then = party, left, bribes - paid
            if then not in came:
                came[then] = state, to
                spent = cost + 1 + paid * BRIBE + fought * _FIGHT
                heappush(ahead, (spent + out.get(party, 0), next(order), spent, then))
    way = []
    while came[state]:
        state, to = came[state]
        way.append([list(to), list(state[0]), [[who, *him] for who, him in state[1]]])
    return way[::-1]


@lru_cache(maxsize=2)
def _walked(chart: Chart, map_id: int, land: tuple[str | None, ...]) -> frozenset[Square]:
    """The ground people walk on, as far as the map is known."""
    return frozenset((i % SIZE, i // SIZE) for i, name in enumerate(land) if terrain_ok(GUARD, name))


@lru_cache(maxsize=2)
def _steps_out(chart: Chart, map_id: int, land: tuple[str | None, ...]) -> dict[Square, int]:
    """By each square with a way out of the town, the steps of it: worked
    out once for ``land``, the map as it is known."""
    doors = {
        (x + dx, y + dy) for x, y in chart.ways_out(map_id) for dx, dy in BESIDE
        if not chart.takes_away(map_id, x + dx, y + dy) and chart.open_to(map_id, x + dx, y + dy, Transport.FOOT)
    }  # fmt: skip
    return {at: steps + 1 for at, steps in chart._steps(map_id, doors).items() if not chart.takes_away(map_id, *at)}
