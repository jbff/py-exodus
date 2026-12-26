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

from collections.abc import Collection, Set
from dataclasses import replace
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

Him = tuple[str, int, int]  # what he looks like, and where he is
Them = tuple[Square | None, ...]  # where each is, the last in the town's list first; None: gone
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
    living, all_of_it = sight.living, sight.gold
    richest = max(living, key=lambda i: living[i].gold)
    if all_of_it >= BRIBE and not _near(sight) and isinstance(joining := join_gold(order, sight, richest, all_of_it), Do):
        return joining
    them = {who: (name, x, y) for who, name, x, y in order.guards}
    here, now = [sight.x, sight.y], [list(him) for him in order.guards]
    way = order.memory.get("past", [])[1:]
    if not way or way[0][1:] != [here, now] or tuple(way[0][0]) in _others(sight, them):
        way = _way_past(sight, chart, them)
    order.memory["past"] = way
    if not way:
        return hold_off(order, sight) or out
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
    return [f for f in sight.figures if f.hostile and f.who >= 0 and f.name not in MONSTERS and (f.x, f.y) in sight.seen]


def guards(sight: Sight) -> list[list]:
    """``Order.guards``: of the picture, the guards and who else hunts the party in sight."""
    them = [f for f in sight.figures if f.name == GUARD or f in _hunters(sight)]
    return [[f.who, f.name, f.x, f.y] for f in sorted(them, key=lambda f: f.who)]


def moved_on(known: tuple[Figure, ...], last: Sight, sight: Sight, chart: Chart) -> tuple[Figure, ...]:
    """Those known of at ``last``, the look before, with the guards of a town
    that hunts the party, and whoever else was seen to, where they must be
    by now: by the step each takes at every turn. One who got to the party
    is gone.

    This is the memory of the guards (the user, 2026-12-22), kept with
    everyone the party knows of (known.py): of this visit only, and it was
    needed. In Grey, on seeds 0-19, one party was wiped out when it was
    tried; 18 with the same search past the guards in sight only, which
    turned from a guard, lost sight of him and walked back to him; and 16
    with the nearest way out, round those in sight."""
    if sight.place != "town" or not sight.hunted or sight.turn == last.turn or last.time_stopped or sight.time_stopped:
        return known
    came = {f.who for f in _hunters(last)}
    them = sorted((f for f in known if f.name == GUARD or f.who in came), key=lambda f: -f.who)
    ground = _ground(sight, chart, {f.who for f in them})
    then: Them = tuple((f.x, f.y) for f in them)
    # A fight takes a turn more, without whom was fought. The first of the
    # visit sets the guards on the party: they have taken only that one.
    turns = sight.turn - last.turn
    for _ in range(turns if last.hunted else min(turns, 1)):
        then, _ = _follow((sight.x, sight.y), then, ground, {})
    at = {f.who: to for f, to in zip(them, then)}
    return tuple(replace(f, x=at[f.who][0], y=at[f.who][1]) if at.get(f.who) else f for f in known if at.get(f.who, f))


def paid(known: tuple[Figure, ...], done: Do, sight: Sight) -> tuple[Figure, ...]:
    """Those known of but the one a bribe is given to, who is gone before the
    others step. One it fails with is still in sight."""
    ways = {(sight.x + dx, sight.y + dy) for (dx, dy), key in KEYS.items() if ("bribe:direction", key) in done.answers}
    return tuple(f for f in known if (f.x, f.y) not in ways)


def _ground(sight: Sight, chart: Chart, them: Collection[int]) -> frozenset[Square]:
    """Where those who hunt the party can step in the town: on the ground
    they walk on, but not onto the others in sight."""
    return _walked(chart.land(sight.map_id)) - _others(sight, them)


def _others(sight: Sight, them: Collection[int]) -> set[Square]:
    """Where those in sight stand who do not hunt the party: of one it only
    remembers, the square may be free by now."""
    return {(f.x, f.y) for f in sight.figures if f.who not in them and (f.x, f.y) in sight.seen}


def _follow(party: Square, them: Them, ground: frozenset[Square], wants: dict) -> tuple[Them, bool]:
    """Those who hunt the party a turn later, as the game moves them, one
    after the other; and whether one of them got to it. He is gone then: the
    fight is won or it is all over. It costs the rest a turn. ``wants`` keeps,
    by a hunter's square and the party's, where he would go."""
    now = list(them)
    for i, at in enumerate(them):
        if at is None:
            continue
        to = wants.get((at, party))
        if to is None:
            to = wants[at, party] = _wanted(at, party, ground)
        if to == "attack":
            now[i] = None
            return tuple(now), True
        for square in to:
            if square not in now:
                now[i] = square
                break
    return tuple(now), False


def _wanted(at: Square, party: Square, ground: frozenset[Square]) -> str | list[Square]:
    """The squares one who hunts the party would step to, the first that is
    free; or "attack": by the game's rule, asked with every one taken."""
    asked: list[Square] = []

    def taken(x: int, y: int) -> bool:
        if (x, y) in ground:
            asked.append((x, y))
        return False

    return step(at, party, (SIZE, SIZE), False, taken) or asked


def _way_past(sight: Sight, chart: Chart, them: dict[int, Him]) -> list[list]:
    """The cheapest way out of the town past ``them``, turn by turn: the
    square the party does something to (a step, a turn passed on its own, a
    guard bribed), and where it and they are before. It is counted in steps
    and what counts for steps: a bribe one for each piece of gold, a fight
    that can't be kept out of more than any way round it. When it
    has looked long enough and found none, the best there is so far: it takes
    the party away from them, and is gone on with from there. (Dawn without
    powders, seeds 0-9: 6 get out so, none by the plain way.) Empty: there is
    none at all. The others in sight are walked round; where they shut every
    way, they are no wall, for people move: the way goes through them, and
    Go waits for whoever stands on its next square."""
    out, here = _steps_out(chart, sight.map_id, chart.land(sight.map_id)), (sight.x, sight.y)
    if here not in out:
        return []
    whos, ground, wants = sorted(them, reverse=True), _ground(sight, chart, them), {}
    still = _others(sight, them)
    still = still if _gets_out(out, here, still) else set()
    begin: _State = here, tuple(them[who][1:] for who in whos), max(m.gold for m in sight.living.values()) // BRIBE
    came: dict[_State, tuple[_State, Square] | None] = {begin: None}  # from where, and by what
    # Of ways that look as dear, the one with the fewest steps still to go.
    ahead, nth = [(out[here], out[here], 0, 0, begin)], count(1)
    onto: dict[Square, list[Square]] = {}  # by its square, where the party may go
    while ahead:
        _, _, _, cost, state = heappop(ahead)
        at, after, bribes = state
        if at not in out or len(came) > _LOOKED_AT:
            break
        if at not in onto:
            beside = [(at[0] + dx, at[1] + dy) for dx, dy in BESIDE]
            onto[at] = [at, *(to for to in beside if to not in still and (to in out or chart.takes_away(sight.map_id, *to)))]
        for to in onto[at]:
            party, left, spent = to, after, cost + 1
            if to in after:
                i = after.index(to)
                if not bribes or them[whos[i]][0] != GUARD:
                    continue
                party, left, spent = at, (*after[:i], None, *after[i + 1 :]), spent + BRIBE
            if party in out:
                left, fought = _follow(party, left, ground, wants)
                if fought:  # a turn ends the fight
                    left, _ = _follow(party, left, ground, wants)
                    spent += _FIGHT
            then = party, left, bribes - (party != to)
            if then not in came:
                came[then] = state, to
                to_go = out.get(party, 0)
                heappush(ahead, (spent + to_go, to_go, next(nth), spent, then))
    else:
        return []
    way = []
    while came[state]:
        state, to = came[state]
        way.append([list(to), list(state[0]), sorted([who, them[who][0], *at] for who, at in zip(whos, state[1]) if at)])
    return way[::-1]


def _gets_out(out: dict[Square, int], here: Square, still: Set[Square]) -> bool:
    """Whether a way out of the town is left round those who stand ``still``."""
    ahead, been = [here], {here}
    while ahead:
        x, y = at = ahead.pop()
        if out[at] == 1:
            return True
        onto = {(x + dx, y + dy) for dx, dy in BESIDE} & out.keys() - still - been
        been |= onto
        ahead.extend(onto)
    return False


@lru_cache(maxsize=2)
def _walked(land: tuple[str | None, ...]) -> frozenset[Square]:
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
