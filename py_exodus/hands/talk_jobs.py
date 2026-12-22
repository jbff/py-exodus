"""The jobs that find out in a town (the stage 7 design, sections 3 and 9):
talking to its people, buying the lines of a pub or an oracle, praying in
the Circle of Light. They write nothing in the Book: what is said is the
pen's to read, and what a job finds out by doing it leaves in its order's
memory (``found``, ``no_more``).

A town is as new at every visit, and the picture names a person only by
tile and square. So the talk job remembers, in its order, everyone it has
seen there and where each was last, and the squares it has had in sight; a
person seen again is the one of that tile who could have walked there since
(Open for the user, 1: (a)).
"""
from __future__ import annotations

from collections.abc import Callable, Collection
from functools import partial
from typing import Any, NamedTuple

from py_exodus.constants import Transport
from py_exodus.entities.upkeep import line_prices
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Figure, Sight
from py_exodus.hands.go import KEYS
from py_exodus.hands.look_round import frontier
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.route import find
from py_exodus.hands.shops import visit
from py_exodus.hands.town_jobs import GUARD, in_our_way, pay_off, spendable
from py_exodus.quest.book import Book
from py_exodus.special_commands import VISION

#: The kinds of a talk's spot: those in the streets, and those behind locked doors.
STREETS, LOCKED = "untalked", "locked"
#: How many stand round the Circle of Light, the middle of whom is its square.
_CIRCLE = 4


def talk(order: Order, sight: Sight, chart: Chart) -> Next:
    """Everyone in the town whose way in is ``order.spot`` is talked to
    once, but the guards, the keepers and Lord British: the nearest in
    sight first; with none, the party walks to the nearest street square
    not yet in sight; with none left, the town has ``no_more``. Nobody is
    attacked. A town of the streets with a locked door that leads where the
    party has not seen is ``found`` "locked".

    Of a spot of the kind "locked", behind the town's locked doors too: a
    door is opened only when the party has looked through every one it can
    walk up to, first one with a prisoner behind it, and never one with a
    monster there (``_judge``). A guard in the way is bribed. A prisoner let
    out would follow the party about: once he is heard, it leaves the town at
    once (``_leave``). The town is new when it goes in again for the next;
    the doors of those heard stay shut then."""
    memory = order.memory
    if "out" in memory:
        if sight.map_id != SOSARIA:
            return enter(order, sight, chart, SOSARIA)  # type: ignore[return-value]
        if memory["out"] == "done":
            memory["no_more"] = True
            return Done()
        if not _keys(sight):
            return Failed("no way")
        del memory["out"]
    town = chart.leads_to(order.spot.x, order.spot.y)
    if way := enter(order, sight, chart, town):
        return way
    here = (sight.x, sight.y)
    people = _follow(memory, sight)
    note_seen(memory, sight)
    _hear_the_circle(order, sight)
    tries, passed = memory.get("tries", {}), set(memory.get("passed", ()))
    doors = order.shop == LOCKED
    if doors:  # those of the way in: a door it opens later makes no street of what is behind it
        plain = set(map(tuple, memory.setdefault("streets", sorted(map(list, streets(chart, sight.map_id, here))))))
    judged = _judge(memory, sight, chart, people)
    if doors and _let_out(memory):
        _leave(memory, sight, chart, plain, judged)
        return enter(order, sight, chart, SOSARIA)  # type: ignore[return-value]
    waiting = {i: f for i, f in people.items() if not tries.get(_name(i)) and _name(i) not in passed}
    for i, f in waiting.items():
        if direction := KEYS.get((f.x - sight.x, f.y - sight.y)):
            memory["to"] = [f.x, f.y]
            memory["last"] = i
            speaker = str(min(sight.living))
            return attempt(order, Do("t", (("talk:member", speaker), ("talk:direction", direction)), _name(i)))
    if doors:  # those in the streets were heard on the streets' visit
        waiting = {i: f for i, f in waiting.items() if not plain.intersection(_beside(f))}
    shut = judged.shut
    for through in (False, True)[: doors + 1]:  # a door only when nothing else leads on
        street = streets(chart, sight.map_id, here, through, shut)
        # In the streets a guard in the way is a wall; behind the doors he is bribed.
        guards = frozenset() if doors else {(f.x, f.y) for f in sight.figures if f.name == GUARD and (f.x - sight.x, f.y - sight.y) in KEYS}
        if through and looks:
            return _bribing(order, sight, chart, looks, shut) or Walk(sight.map_id, tuple(sorted(looks)), off=shut, trip="doors")
        near = partial(nearest, sight, chart, keys=_keys(sight) if through else 0, blocked=guards | shut)
        person = near({i: set(_beside(f)) & street for i, f in waiting.items()})
        if person is not None:
            goals = tuple(sorted(set(_beside(waiting[person])) & street))
            walk = Walk(sight.map_id, goals, off=shut, trip=_name(person), skips=(_name(person),))
            return _bribing(order, sight, chart, goals, shut) or walk
        if through and (calls := judged.calls & street):
            return _bribing(order, sight, chart, calls, shut) or Walk(sight.map_id, tuple(sorted(calls)), off=shut, trip="doors")
        unseen = to_see(memory, sight, chart, street, near, through)
        if unseen is not None:
            walk = Walk(sight.map_id, (unseen,), off=shut, trip=f"see {unseen}")
            return _bribing(order, sight, chart, (unseen,), shut) or walk
        if not through:
            behind = _behind(chart, sight.map_id, street) - shut
            looks = {(x + dx, y) for x, y in behind for dx in (-1, 1)} & street  # from there one sees through
    unheard = any(not tries.get(_name(i)) for i in range(len(memory["people"])))
    if not doors and (behind or unheard):
        _found(memory, [LOCKED, SOSARIA, order.spot.x, order.spot.y, 0])
    memory["no_more"] = True
    return Done()


def _keys(sight: Sight) -> int:
    return sum(m.keys for m in sight.members)


def note_seen(memory: dict, sight: Sight) -> None:
    """The squares of the town the order has had in sight."""
    memory["seen"] = sorted(map(list, {tuple(at) for at in memory.get("seen", ())} | set(sight.seen)))


def to_see(
    memory: dict, sight: Sight, chart: Chart, street: set[Square], near: Callable[[dict], Any], doors: bool = False
) -> Square | None:
    """The square of the ``street`` to walk to next, to see what is there:
    the nearest (``near``) not yet in sight, or where the Chart ends, as a
    room does that was seen through its door (``doors``: at a locked door
    too). It is kept while there is a way to it, so a guard who steps to and
    fro does not turn the party to and fro. None: there is none."""
    unseen = _unseen(memory, sight, chart, street, doors)
    kept = tuple(memory.get("square") or ())
    square = kept if kept in unseen and near({kept: {kept}}) else near({at: {at} for at in unseen})
    memory["square"] = square and list(square)
    return square


def _unseen(memory: dict, sight: Sight, chart: Chart, street: set[Square], doors: bool) -> set[Square]:
    """What the party has not seen of the ``street``, or where the Chart
    ends. Nobody walks out over ground that burns to see more of it."""
    ends = frontier(chart, sight.map_id, Transport.FOOT, sight.seen, doors=doors) & street
    unseen = street - {tuple(at) for at in memory["seen"]} | ends
    return {at for at in unseen if not (chart.takes_away(sight.map_id, *at) or chart.ground(sight.map_id, *at).burns)}


def nearest(
    sight: Sight, chart: Chart, goals: dict, keys: int = 0, blocked: Collection[Square] = frozenset()
) -> Any | None:
    """Of the ``goals``, each a set of squares by its name, the one with
    the nearest square the party has a way to; None: no way to any."""
    names = {at: name for name, squares in goals.items() for at in squares}
    found = names and find(chart, sight.map_id, (sight.x, sight.y), names, craft=sight.craft, keys=keys, blocked=blocked)
    return names[((sight.x, sight.y), *found.squares)[-1]] if found else None


def _name(i: int) -> str:
    """The trial of talking to the ``i``-th person the order has seen."""
    return f"talk {i}"


def _townsfolk(f: Figure) -> bool:
    return not (f.name == GUARD or f.shop or f.lord_british or f.hostile)


def _follow(memory: dict, sight: Sight) -> dict[int, Figure]:
    """Those in sight now, each by their place among all the order has
    seen. One standing where one of that tile was seen is them. One who
    stands on a square that was in sight at the last look walked there:
    they are whoever of that tile was last seen near enough to have
    wandered there since (a wanderer steps at random, so it gets about as
    far as the root of the turns), the nearest first. Anyone else is new.
    Only one seen to move wanders out of sight: one never seen to move is
    where they were, unless that square is in sight and they are not on it:
    a prisoner stands at his door till it is opened. The memory notes where
    each was seen first and last, since when they stand there, when they
    were seen last, and what was in sight at the last look."""
    people = memory.setdefault("people", [])
    folk = [f for f in sight.figures if _townsfolk(f)]
    watched = {tuple(at) for at in memory.get("view", ())}
    memory["view"] = sorted(map(list, sight.seen))

    def near(f: Figure, tile: str, x: int, y: int, first: int, since: int, last: int) -> int | None:
        steps = max(abs(f.x - x), abs(f.y - y))
        moves = (f.x, f.y) in watched and (since > first or (x, y) in sight.seen)
        return steps if tile == f.name and (not steps or moves and steps**2 <= sight.turn - last) else None

    pairs = sorted(
        (steps, i, j) for j, f in enumerate(folk) for i, p in enumerate(people) if (steps := near(f, *p)) is not None
    )
    found: dict[int, Figure] = {}
    for _, i, j in pairs:
        if i not in found and folk[j] not in found.values():
            found[i] = folk[j]
    for f in folk:
        if f not in found.values():
            found[len(people)] = f
            people.append([f.name, f.x, f.y, sight.turn, sight.turn, sight.turn])
    for i, f in found.items():
        _, x, y, first, since, _ = people[i]
        people[i] = [f.name, f.x, f.y, first, since if (x, y) == (f.x, f.y) else sight.turn, sight.turn]
    return found


def _beside(f: Figure) -> list[Square]:
    return [(f.x + dx, f.y + dy) for dx, dy in BESIDE]


class _Judged(NamedTuple):
    """The locked doors of a town with someone seen behind them."""

    shut: frozenset[Square]  # not opened
    calls: frozenset[Square]  # a prisoner is to be heard


def _judge(memory: dict, sight: Sight, chart: Chart, people: dict[int, Figure]) -> _Judged:
    """Which doors are opened, by who was seen where they can walk to the
    door, by the Chart, and not to the party. With a monster there it stays
    shut: let out it would attack, and a fight sets every guard on the party.
    A person there is a prisoner to be heard, whatever they may say. A
    keeper is spoken to over the counter: with only keepers the door stays
    shut. A guard says nothing of a door: guards walk about where others
    are. With nobody seen, nothing is known against the door. The memory
    keeps where each was seen, as they go out of sight again, and the doors
    of each prisoner."""
    street = chart.walks(sight.map_id, {(sight.x, sight.y)})
    notes = {(x, y): what for x, y, what in memory.get("behind", ())}
    held = memory.setdefault("held", {})
    index = {f: i for i, f in people.items()}

    def of(at: Square) -> set[Square]:
        return _doors(chart, sight.map_id, chart.walks(sight.map_id, {at}))

    for f in sight.figures:
        at = (f.x, f.y)
        if f.name == GUARD or at in street or f in index and memory.get("tries", {}).get(_name(index[f])):
            continue
        notes[at] = "monster" if f.hostile else "prisoner" if f in index else "keeper"
        if f in index and (doors := of(at)):
            held[str(index[f])] = sorted(map(list, doors))
    memory["behind"] = [[*at, what] for at, what in sorted(notes.items())]
    seen: dict[Square, set[str]] = {}
    for at, what in notes.items():
        for door in of(at) if at not in street else ():
            seen.setdefault(door, set()).add(what)
    shut = {at for at, who in seen.items() if "monster" in who or who == {"keeper"}}
    shut |= {tuple(at) for at in memory.get("heard", ())}
    return _Judged(frozenset(shut), frozenset(at for at, who in seen.items() if "prisoner" in who) - shut)


def _let_out(memory: dict) -> bool:
    """The one talked to last was a prisoner, and does not stand still: they
    are seen on another square than at first."""
    last = memory.get("last")
    if last is None or str(last) not in memory.get("held", {}):
        return False
    _, _, _, first, since, _ = memory["people"][last]
    return since > first


def _leave(memory: dict, sight: Sight, chart: Chart, plain: set[Square], judged: _Judged) -> None:
    """The party is to go ``out``: then it is "done", or goes in "again" for
    a prisoner not yet heard, or with a key for what it has not seen. The
    town is new then, its guards and its people too; the doors of those
    ``heard`` stay shut."""
    memory["heard"] = sorted([*memory.get("heard", ()), *memory["held"].pop(str(memory.pop("last")))])
    shut = judged.shut | set(map(tuple, memory["heard"]))
    start = min(plain, key=lambda at: (abs(at[0] - sight.x) + abs(at[1] - sight.y), at))
    street = streets(chart, sight.map_id, start, True, shut)
    left = judged.calls & street - shut or _keys(sight) and _unseen(memory, sight, chart, street, True) - plain
    memory["out"], memory["view"] = "again" if left else "done", []


def streets(
    chart: Chart, map_id: int, here: Square, doors: bool = False, shut: Collection[Square] = frozenset()
) -> set[Square]:
    """Where the party can walk from ``here``; with ``doors``, through the
    locked doors as well, each as if opened, but those that stay ``shut``."""
    street = chart.walks(map_id, {here}, off=shut)
    while doors:
        opened = _doors(chart, map_id, street) - street - set(shut)
        if not opened:
            break
        street |= chart.walks(map_id, opened | street, off=shut)
    return street


def _doors(chart: Chart, map_id: int, street: Collection[Square]) -> set[Square]:
    """The locked doors beside the ``street``."""
    return {
        (x + dx, y + dy) for x, y in street for dx, dy in BESIDE if chart.locked(map_id, x + dx, y + dy)
    }  # fmt: skip


def _behind(chart: Chart, map_id: int, street: set[Square]) -> set[Square]:
    """The locked doors by the ``street`` with a square not on the Chart on
    the side a door opens to (east or west): there is more behind them."""
    doors = _doors(chart, map_id, street) | {at for at in street if chart.locked(map_id, *at)}
    return {(x, y) for x, y in doors if chart.tile(map_id, x - 1, y) is None or chart.tile(map_id, x + 1, y) is None}


def _bribing(
    order: Order, sight: Sight, chart: Chart, goals: Collection[Square], shut: frozenset[Square]
) -> Do | Failed | None:
    """Behind locked doors: the bribe for a guard beside the party who
    stands in the one way on to ``goals``. None: no guard is in the way."""
    if order.shop != LOCKED:
        return None
    guards = [(f.x, f.y) for f in sight.figures if f.name == GUARD and (f.x - sight.x, f.y - sight.y) in KEYS]
    if not guards:  # the last one is paid off: the next is a new try
        order.memory.get("tries", {}).pop("bribe", None)
        return None
    here, keys = (sight.x, sight.y), sum(m.keys for m in sight.members)
    people = {(f.x, f.y) for f in sight.figures}
    if find(chart, sight.map_id, here, goals, craft=sight.craft, blocked=people | shut, keys=keys):
        return None
    guard = in_our_way(guards, list(goals), sight, chart)
    return guard and pay_off(order, sight, KEYS[guard[0] - sight.x, guard[1] - sight.y])


def said(sight: Sight, line: str) -> bool:
    """The log says it, over however many lines."""
    return line in " ".join(" ".join(sight.said).split()).upper()


def _hear_the_circle(order: Order, sight: Sight) -> None:
    """The one talked to last says the circle's line: their square is one
    of the four round it. With the fourth, the middle is ``found``."""
    memory = order.memory
    if "to" not in memory or not said(sight, Book.CIRCLE_SAID):
        return
    four = memory.setdefault("circle", [])
    if memory["to"] not in four:
        four.append(memory["to"])
    if len(four) == _CIRCLE:
        middle = [sum(at[k] for at in four) // _CIRCLE for k in (0, 1)]
        _found(memory, ["circle", sight.map_id, *middle, 0])


def _found(memory: dict, note: list) -> None:
    found = memory.setdefault("found", [])
    if note not in found:
        found.append(note)


def pub_line(order: Order, sight: Sight, chart: Chart) -> Next:
    """A pub's lines, the cheapest first: one at a time, for the price the
    game asks for it, while the gold lasts."""
    return _lines(order, sight, chart, "TAVERNINFO", "shop:pay", 1)


def oracle_line(order: Order, sight: Sight, chart: Chart) -> Next:
    """The same of an oracle's, offered in hundreds."""
    return _lines(order, sight, chart, "ORACLEINFO", "shop:offer", 100)


def _lines(order: Order, sight: Sight, chart: Chart, kind: str, question: str, unit: int) -> Next:
    """Each of the game's lines of the kind is bought once on this order.
    When none is left there is ``no_more`` to be had anywhere (pubs and
    oracles all sell the same lines). With too little gold for the next:
    "no gold"."""
    tries = order.memory.get("tries", {})
    left = [price for price in line_prices(kind) if not tries.get(f"line {price}")]
    if not left:
        order.memory["no_more"] = True
        return Done()
    price = left[0]
    if spendable(sight) < price:
        return Failed("no gold")
    living = sight.living
    speaker = max(living, key=lambda i: living[i].gold)
    return visit(order, sight, chart, speaker, price, ((question, str(price // unit)),), f"line {price}")


def pray(order: Order, sight: Sight, chart: Chart) -> Next:
    """On ``order.spot``, the game's word for praying, until the vision is
    seen. The game asks nobody to pray: the party does."""
    if any(VISION in line for line in sight.said):
        return Done()
    if way := enter(order, sight, chart):
        return way
    spot = (order.spot.x, order.spot.y)
    if (sight.x, sight.y) != spot:
        return Walk(sight.map_id, (spot,), trip="pray")
    return attempt(order, Do("o", (("other:word", "pray"),), "pray"))
