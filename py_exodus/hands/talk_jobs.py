"""The jobs that find out in a town (the stage 7 design, sections 3 and 9):
talking to its people, buying the lines of a pub or an oracle, praying in
the Circle of Light. They write nothing in the Book: what is said is the
pen's to read, and what a job finds out by doing it leaves in its order's
memory (``found``, ``no_more``).

A town is as new at every visit, and its people are the same: the picture
names each by a number (Figure.who), so nobody is talked to twice, over
visits, errands and saves (``Order.no_talk``). Nor is it looked over twice:
the Book keeps the squares that have been in sight, and where those were
first seen who are not yet heard (``note``): the town stays open for them. One
out of sight is walked to where he was last seen (the picture, known.py); one
who has walked off is looked for where he was first seen, and in all of it,
last of all. The job
remembers, in its order, where it first saw each.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from functools import partial
from typing import Any, NamedTuple

from py_exodus.constants import Transport
from py_exodus.entities.upkeep import lines_sold
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart, Square, nexts
from py_exodus.hands.eyes import REACH, Figure, Sight
from py_exodus.hands.go import KEYS, in_the_way
from py_exodus.hands import rounds
from py_exodus.hands.look_round import frontier
from py_exodus.hands.order import Next, Order, Walk, attempt, enter, onto
from py_exodus.hands.route import find
from py_exodus.hands.shops import visit
from py_exodus.hands.town_jobs import GUARD, forget_paid, in_our_way, pay_off, spendable
from py_exodus.quest.book import Book
from py_exodus.special_commands import VISION

#: The kinds of a talk's spot: those in the streets, and those behind locked doors.
STREETS, LOCKED = "untalked", "locked"
#: The trial of talking to someone, before their number.
_TALK = "talk "


def talk(order: Order, sight: Sight, chart: Chart) -> Next:
    """Everyone in the town whose way in is ``order.spot`` is talked to
    once, but the guards, the keepers and Lord British: the nearest in
    sight first; with none, the party goes on with its round of the town
    (``_go_on``); with all of it seen, the town has ``no_more``. Someone
    lost on the way fails it, "not there": another visit is due. So does a
    guard on his round who has walked into the only way on. Nobody is
    attacked. A town of the streets with a locked door, and ground behind it
    that goes on where the party has not seen, is ``found`` "locked".

    Of a spot of the kind "locked", behind the town's locked doors too: a
    door is opened only when the party has looked through every one it can
    walk up to, first one with a prisoner behind it, and never one with a
    monster there (``_judge``). A guard in the way is bribed. A prisoner let
    out would follow the party about: once he is heard, it leaves the town at
    once (``_leave``). The town is new when it goes in again for the next;
    the doors of those heard stay shut then, if there is
    nothing more behind them."""
    memory = order.memory
    if "out" in memory:
        if sight.map_id != SOSARIA:
            return enter(order, sight, chart, SOSARIA)  # type: ignore[return-value]
        if memory["out"] == "done":
            memory["no_more"] = True
            return Done()
        if not sight.keys:
            return Failed("no way")
        del memory["out"]
    town = chart.leads_to(order.spot.x, order.spot.y)
    if way := enter(order, sight, chart, town):
        return way
    here = (sight.x, sight.y)
    people = _folk(memory, sight)
    _first(memory, "guards", (f for f in sight.figures if f.name == GUARD))
    doors = order.shop == LOCKED
    if doors:  # those of the way in: a door it opens later makes no street of what is behind it
        plain = set(map(tuple, memory.setdefault("streets", sorted(map(list, streets(chart, sight.map_id, here))))))
    judged = _judge(order, sight, chart)
    if doors and (loose := _let_out(memory, people)) is not None:
        _leave(order, loose, sight, chart, plain, judged)
        return enter(order, sight, chart, SOSARIA)  # type: ignore[return-value]
    waiting = {i: f for i, f in people.items() if not _over(order, i)}
    for i, f in waiting.items():
        if direction := KEYS.get((f.x - sight.x, f.y - sight.y)):
            memory["to"] = [f.x, f.y]
            memory["last"] = i
            speaker = str(min(sight.living))
            return attempt(order, Do("t", (("talk:member", speaker), ("talk:direction", direction)), _name(i)))
    shut = judged.shut
    for through in (False, True)[: doors + 1]:  # a door only when nothing else leads on
        street = streets(chart, sight.map_id, here, through, shut)
        # In the streets a guard in the way is a wall, and one who stands is from afar too; behind the doors he is bribed.
        guards = frozenset() if doors else {
            (f.x, f.y) for f in sight.figures if f.name == GUARD and (f.stands or (f.x - sight.x, f.y - sight.y) in KEYS)
        }
        if through and looks:
            return _bribing(order, sight, chart, looks, shut) or Walk(sight.map_id, tuple(sorted(looks)), off=shut, trip="doors")
        near = partial(nearest, sight, chart, keys=sight.keys if through else 0, blocked=guards | shut)
        person = near({i: set(_beside(f)) & street for i, f in waiting.items()})
        if person is not None:
            goals = tuple(sorted(set(_beside(waiting[person])) & street))
            walk = Walk(sight.map_id, goals, off=shut, trip=_name(person), skips=(_name(person),))
            return _bribing(order, sight, chart, goals, shut) or walk
        if through and (calls := judged.calls & street):
            return _bribing(order, sight, chart, calls, shut) or Walk(sight.map_id, tuple(sorted(calls)), off=shut, trip="doors")
        unseen = to_see(order, sight, chart, street, near, through, guards)
        if unseen is not None:
            walk = Walk(sight.map_id, (unseen,), off=shut, trip=f"see {unseen}")
            return _bribing(order, sight, chart, (unseen,), shut) or walk
        if not through:
            behind = _behind(chart, sight.map_id, street) - shut
            looks = {(x + dx, y) for x, y in behind for dx in (-1, 1)} & street  # from there one sees through
    left = [{first, *_around(first)} & street for who, (first, _) in order.unheard.items() if not _over(order, who)]
    if any(left):  # someone who could be got to has walked off, and may be anywhere: it is not talked through
        searched = order.looked_now.union(sight.seen)
        lost = _go_on(order, sight, chart, street - guards, _unburnt(sight, chart, street - searched), searched, near)
        return Walk(sight.map_id, (lost,), off=shut, trip=f"see {lost}") if lost else Failed("not there")
    if not doors and _cut_off(order, sight, chart, street, guards, shut):
        return Failed("not there")
    # More behind the doors: as the visit there sees it, wherever the ground goes on past what has been seen.
    beyond = set() if doors else _unseen(order, sight, chart, streets(chart, sight.map_id, here, True, shut), True) - street
    if not doors and (beyond or left):
        found(memory, [LOCKED, SOSARIA, order.spot.x, order.spot.y, 0])
    memory["no_more"] = True
    return Done()


def note(sight: Sight, book: Book) -> None:
    """In a town (or Dawn): what is in sight of it, and who is there to be talked to."""
    if sight.place == "town":
        book.note_look(sight.map_id, sight.seen, {f.who: (f.x, f.y) for f in sight.figures if _townsfolk(f)})


def to_see(
    order: Order, sight: Sight, chart: Chart, street: set[Square], near: Callable[[dict], Any], doors: bool = False,
    guards: Collection[Square] = frozenset(),
) -> Square | None:
    """The square of the ``street`` to walk to next, to see what is not yet
    looked over, or where the Chart ends, as a room does that was seen
    through its door (``doors``: at a locked door too): the next of the
    party's round of the town (``_go_on``), which goes round the ``guards``.
    None: there is none."""
    unseen = _unseen(order, sight, chart, street, doors)
    return _go_on(order, sight, chart, street.difference(guards), unseen, order.looked.union(sight.seen), near)


def _go_on(
    order: Order, sight: Sight, chart: Chart, street: set[Square], squares: set[Square], seen: Collection[Square], near: Callable[[dict], Any]
) -> Square | None:  # fmt: skip
    """The next stop of the round (rounds.py) that shows the party any of
    the ``squares``: one already ``seen`` is walked to. The memory has the
    rest of the round, that one first: it is gone on with whoever was talked
    to on the way, and one with no way to it now comes last, so a guard who
    steps to and fro does not turn the party to and fro. The first round is
    in at the gate, for what is inside (rounds.inside); the next for all that
    is left. Behind the locked doors the party does not know what there is
    before it sees it, so there is no round to lay out: there, the nearest,
    until it is seen."""
    if not squares:
        return None
    here = (sight.x, sight.y)
    unseen, taken = squares.difference(seen), {(f.x, f.y) for f in sight.figures}

    def next_of(stops: Collection[Square]) -> list[Square]:
        good = squares if order.shop == LOCKED else squares | rounds.showing(chart, sight.map_id, stops, unseen) - taken - {here}
        left = [at for at in stops if at in good]
        on = next((i for i, at in enumerate(left) if near({at: {at}})), None)
        return [] if on is None else left[on:] + left[:on]

    left = next_of([*map(tuple, order.memory.get("round", ()))])
    if not left and order.shop != LOCKED:
        for part in (squares & rounds.inside(chart, sight.map_id), squares):
            left = left or next_of(rounds.plan(chart, sight.map_id, here, street, part, seen, taken))
    if not left and (square := near({at: {at} for at in squares})):
        left = [square]
    order.memory["round"] = list(map(list, left))
    return left[0] if left else None


def _unseen(order: Order, sight: Sight, chart: Chart, street: set[Square], doors: bool) -> set[Square]:
    """What the party has never seen of the ``street``, or where the Chart
    ends, or someone still to be talked to was first seen, of whom it knows
    no more (the picture has the others) and has not looked there since (Book.unheard)."""
    ends = frontier(chart, sight.map_id, Transport.FOOT, sight.seen, doors=doors) & street
    unseen = _unburnt(sight, chart, (street - order.looked).difference(sight.seen) | ends)
    known = {f.who for f in sight.figures}
    waiting = [at for who, (at, look) in order.unheard.items() if look and who not in known and not _over(order, who)]
    unseen |= {beside for at in waiting for beside in (at, *_around(at))} & street
    return unseen - chart.away_squares(sight.map_id).keys()


def _unburnt(sight: Sight, chart: Chart, squares: set[Square]) -> set[Square]:
    """Nobody walks out over ground that burns only to see more of the town;
    with the Mark of Fire none does."""
    return squares if "fire" in sight.marks else squares - chart.burning_squares(sight.map_id).keys()


def nearest(
    sight: Sight, chart: Chart, goals: dict, keys: int = 0, blocked: Collection[Square] = frozenset()
) -> Any | None:
    """Of the ``goals``, each a set of squares by its name, the one with
    the nearest square the party has a way to; None: no way to any."""
    names = {at: name for name, squares in goals.items() for at in squares}
    found = names and find(chart, sight.map_id, (sight.x, sight.y), names, craft=sight.craft, keys=keys, blocked=blocked)
    return names[((sight.x, sight.y), *found.squares)[-1]] if found else None


def _name(who: int) -> str:
    """The trial of talking to them."""
    return f"{_TALK}{who}"


def heard(order: Order) -> list[int]:
    """Who has been talked to on this order, by their numbers."""
    return [int(trial.removeprefix(_TALK)) for trial in order.memory.get("tries", ()) if trial.startswith(_TALK)]


def _over(order: Order, who: int) -> bool:
    """They were talked to, now or before, or attack, or no way to them was found."""
    return who in order.no_talk or who in heard(order) or _name(who) in order.memory.get("passed", ())


def _townsfolk(f: Figure) -> bool:
    return f.who >= 0 and not (f.name == GUARD or f.shop or f.lord_british or f.hostile)


def _folk(memory: dict, sight: Sight) -> dict[int, Figure]:
    """Those in sight to be talked to, by their numbers. The memory notes
    the square each was first seen on: a prisoner stands there till the door
    is opened."""
    folk = {f.who: f for f in sight.figures if _townsfolk(f)}
    _first(memory, "people", folk.values())
    return folk


def _first(memory: dict, kind: str, figures: Iterable[Figure]) -> dict[str, list[int]]:
    """The square each of the ``figures`` was first seen on, as the memory notes it."""
    first = memory.setdefault(kind, {})
    for f in figures:
        first.setdefault(str(f.who), [f.x, f.y])
    return first


def _cut_off(
    order: Order, sight: Sight, chart: Chart, street: set[Square], guards: Collection[Square], shut: Collection[Square]
) -> bool:
    """There is more to see past a guard beside the party who is elsewhere
    than at first: he walks about, and will not be there at the next visit.
    One who is where he was first seen is a wall."""
    first = order.memory["guards"]
    walls = {(f.x, f.y) for f in sight.figures if (f.x, f.y) in guards and [f.x, f.y] == first[str(f.who)]}
    goals = {at: {at} for at in _unseen(order, sight, chart, street, False)}
    return walls != set(guards) and nearest(sight, chart, goals, blocked=walls.union(shut)) is not None


def _beside(f: Figure) -> list[Square]:
    return _around((f.x, f.y))


def _around(at: Square) -> list[Square]:
    return [(at[0] + dx, at[1] + dy) for dx, dy in BESIDE]


class _Judged(NamedTuple):
    """The locked doors of a town with someone seen behind them."""

    shut: frozenset[Square]  # not opened
    calls: frozenset[Square]  # a prisoner is to be heard


def _judge(order: Order, sight: Sight, chart: Chart) -> _Judged:
    """Which doors are opened, by who was seen where they can walk to the
    door, by the Chart, and not to the party. With a monster there it stays
    shut: let out it would attack, and a fight sets every guard on the party.
    A person there is a prisoner to be heard, whatever they may say. A
    keeper is spoken to over the counter, and one who has been heard, on this
    errand or before, has no more to say: with only such the door stays shut,
    unless more is known behind it (``_cell``). A guard says nothing of a
    door: guards walk about where others are. With nobody seen, nothing is
    known against the door. The memory keeps where a monster, a keeper or one
    heard was seen, as they go out of sight again, and the doors of each
    prisoner."""
    memory, street = order.memory, chart.walks(sight.map_id, {(sight.x, sight.y)})
    notes = {(x, y): what for x, y, what in memory.get("behind", ())}
    held = memory.setdefault("held", {})

    def of(at: Square) -> set[Square]:
        return _doors(chart, sight.map_id, chart.walks(sight.map_id, {at}))

    for f in sight.figures:
        at = (f.x, f.y)
        if f.name == GUARD or f.who < 0 or at in street:
            continue
        if not _townsfolk(f):
            notes[at] = "monster" if f.hostile else "keeper"
        elif not _over(order, f.who) and (doors := of(at)):
            held[str(f.who)] = sorted(map(list, doors))
        elif f.who in order.no_talk and _cell(order, sight, chart, at):
            notes[at] = "heard"
    memory["behind"] = [[*at, what] for at, what in sorted(notes.items())]
    calls = {
        tuple(door) for i, doors in held.items() for door in doors
        if not _over(order, int(i)) and tuple(memory["people"][i]) not in street
    }  # fmt: skip
    seen: dict[Square, set[str]] = {door: {"prisoner"} for door in calls}
    for at, what in notes.items():
        for door in of(at) if at not in street else ():
            seen.setdefault(door, set()).add(what)
    shut = {at for at, who in seen.items() if "monster" in who or who <= {"keeper", "heard"}}
    return _Judged(frozenset(shut), frozenset(calls - shut))


def _cell(order: Order, sight: Sight, chart: Chart, at: Square) -> bool:
    """Nothing more is known behind the locked door of someone who stands
    ``at``: no other door, nobody unheard and no ground that goes on."""
    room = chart.walks(sight.map_id, {at})
    doors = _doors(chart, sight.map_id, room)
    unheard = any(first in room and not _over(order, who) for who, (first, _) in order.unheard.items())
    return len(doors) == 1 and not unheard and not _beyond(sight, chart, _unseen(order, sight, chart, room, True))


def _beyond(sight: Sight, chart: Chart, unseen: set[Square]) -> set[Square]:
    """Of the ``unseen`` squares behind a door, those that are more than the
    corners its doorway hides: a locked door, or ground that goes on past the
    edge of the picture. The corners are not worth a visit and its keys:
    every cell has them, and the keys packed are just enough for the castle's
    prisoners."""
    return {
        (x, y) for x, y in unseen
        if chart.locked(sight.map_id, x, y) or max(abs(x - sight.x), abs(y - sight.y)) >= REACH
    }  # fmt: skip


def _let_out(memory: dict, people: dict[int, Figure]) -> int | None:
    """The prisoner to leave the town for: the one talked to last, who has
    been heard and does not stand still (they are on another square than at
    first)."""
    last = memory.get("last")
    him = people.get(last) if str(last) in memory.get("held", {}) else None
    heard_out = him and memory.get("tries", {}).get(_name(last))
    return last if heard_out and [him.x, him.y] != memory["people"][str(last)] else None


def _leave(order: Order, loose: int, sight: Sight, chart: Chart, plain: set[Square], judged: _Judged) -> None:
    """The party is to go ``out``: then it is "done", or goes in "again" for
    a prisoner not yet heard, or with a key for what it has not seen. The
    doors of the one it leaves for stay shut then (he is noted as heard),
    unless more is known behind them: another prisoner, or more than corners
    (``_beyond``). It comes to an end: each is heard or given up once, and
    every visit takes a key."""
    memory, held = order.memory, order.memory["held"]
    doors = set(map(tuple, held.pop(str(loose))))
    start = min(plain, key=lambda at: (abs(at[0] - sight.x) + abs(at[1] - sight.y), at))
    whole = streets(chart, sight.map_id, start, True, judged.shut)
    street = streets(chart, sight.map_id, start, True, judged.shut | doors)  # without them
    others = [
        who for who, at in memory["people"].items()
        if tuple(at) in whole - street - doors and not _over(order, int(who))
    ]  # fmt: skip
    for who in others:  # the door is open now, and locked again at the next visit
        held.setdefault(who, sorted(map(list, doors)))
    unseen = _unseen(order, sight, chart, whole, True) - plain
    ground = _beyond(sight, chart, unseen - street - doors)
    if not (others or ground):
        memory["behind"].append([*memory["people"][str(loose)], "heard"])
    left = others or ground or judged.calls & street or sight.keys and unseen & street
    memory["out"] = "again" if left else "done"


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
    locked, beside = chart.locked_squares(map_id), nexts(chart.wraps(map_id))
    return {to for at in street if at in beside for to in beside[at] if to in locked}


def _behind(chart: Chart, map_id: int, street: set[Square]) -> set[Square]:
    """The locked doors by the ``street`` with a square not on the Chart on
    the side a door opens to (east or west): there is more behind them."""
    doors = _doors(chart, map_id, street) | {at for at in street if at in chart.locked_squares(map_id)}
    return {(x, y) for x, y in doors if chart.tile(map_id, x - 1, y) is None or chart.tile(map_id, x + 1, y) is None}


def _bribing(
    order: Order, sight: Sight, chart: Chart, goals: Collection[Square], shut: frozenset[Square]
) -> Do | Failed | None:
    """Behind locked doors: the bribe for a guard beside the party who
    stands in the one way on to ``goals``. None: no guard is in the way."""
    if order.shop != LOCKED:
        return None
    guards = [(f.x, f.y) for f in sight.figures if f.name == GUARD and (f.x - sight.x, f.y - sight.y) in KEYS]
    forget_paid(order, guards)
    if not guards:
        return None
    here, keys = (sight.x, sight.y), sight.keys
    if find(chart, sight.map_id, here, goals, craft=sight.craft, blocked=in_the_way(sight) | shut, keys=keys):
        return None
    guard = in_our_way(guards, list(goals), sight, chart)
    return guard and pay_off(order, sight, KEYS[guard[0] - sight.x, guard[1] - sight.y])


def said(sight: Sight, line: str) -> bool:
    """The log says it, over however many lines."""
    return line in " ".join(" ".join(sight.said).split()).upper()


def in_the_circle(order: Order, sight: Sight) -> Square | None:
    """Where the one talked to last stands, if they say the circle's line:
    they stand round it. The pen works out its middle."""
    return tuple(order.memory["to"]) if "to" in order.memory and said(sight, Book.CIRCLE_SAID) else None


def found(memory: dict, note: list) -> None:
    """What a job found out by doing it, for the pen (order.py)."""
    notes = memory.setdefault("found", [])
    if note not in notes:
        notes.append(note)


def pass_over(memory: dict, who: int) -> None:
    """There is no way to them: they are not talked to on this errand."""
    passed = memory.setdefault("passed", [])
    if _name(who) not in passed:
        passed.append(_name(who))


def pub_line(order: Order, sight: Sight, chart: Chart) -> Next:
    """The next lines of a pub, each for the price the game asks for it."""
    return _line(order, sight, chart, "shop:pay", 1)


def oracle_line(order: Order, sight: Sight, chart: Chart) -> Next:
    """The same of an oracle, offered in hundreds."""
    return _line(order, sight, chart, "shop:offer", 100)


def _line(order: Order, sight: Sight, chart: Chart, question: str, unit: int) -> Next:
    """The cheapest line the party has not heard (``order.lines``, the
    Book's: over visits, errands and saves), and the next, while the gold
    lasts: the planner packs that of the first. When all are heard there is
    ``no_more`` to be had anywhere: every pub sells the same, and every
    oracle. With too little gold for the first: "no gold"."""
    price = next((price for price in lines_sold(order.shop) if price not in order.lines), None)
    if price is None:
        order.memory["no_more"] = True
        return Done()
    first = order.memory.setdefault("line", price)  # when it came
    if spendable(sight) < price:
        return Done() if price != first else Failed("no gold")
    living = sight.living
    speaker = max(living, key=lambda i: living[i].gold)
    return visit(order, sight, chart, speaker, price, ((question, str(price // unit)),), f"line {price}")


def pray(order: Order, sight: Sight, chart: Chart) -> Next:
    """On ``order.spot``, the game's word for praying, until the vision is
    seen. The game asks nobody to pray: the party does."""
    if any(VISION in line for line in sight.said):
        return Done()
    return onto(order, sight, chart) or attempt(order, Do("o", (("other:word", "pray"),), "pray"))
