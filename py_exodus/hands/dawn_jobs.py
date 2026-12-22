"""Dawn (the stage 7 design, section 9): its gate, open only while both moons
are new; the wizard who tells where the Exotics lie, walled in by two others;
and the way out past the guards, who hunt the party after the fight.

The one fight it starts is with a wizard who blocks the way to the one behind
him (the user, 2026-12-22). A guard who comes near is held off by stopping
time, and only with nothing left to stop it by is he bribed.
"""
from __future__ import annotations

from functools import partial

from py_exodus.constants import SIZE, Spell, Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import shot_at
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.shops import join_gold
from py_exodus.hands.talk_jobs import nearest, note_seen, said, streets, to_see
from py_exodus.hands.town_jobs import GUARD, forget_paid, pay_off
from py_exodus.quest.book import Book

WIZARD = "wizard"  # a wizard's tile
#: Squares off at which a guard who hunts the party has time stopped: his
#: next step is beside the party, and the one after it a fight.
NEAR = 2


def dawn_wizard(order: Order, sight: Sight, chart: Chart) -> Next:
    """The line of the walled-in wizard is heard, and the party is out of
    Dawn, whose gate is ``order.spot``. If he can't be got to, or says
    something else, it goes out all the same, and has failed."""
    memory = order.memory
    if said(sight, Book.ISLES_SAID):
        memory["no_more"] = True
    if sight.map_id == chart.leads_to(order.spot.x, order.spot.y):
        note_seen(memory, sight)
        part = _hold_off(order, sight) or (None if memory.get("no_more") else _to_the_wizard(order, sight, chart))
        return _go_out(sight, chart) if part is None or isinstance(part, Failed) else part
    if memory.get("no_more"):
        return Done()
    return Failed("not there") if "seen" in memory else _go_in(order, sight, chart)


def _go_in(order: Order, sight: Sight, chart: Chart) -> Next:
    """Onto Dawn's square, and in when both moons are new: till then turns
    are passed there, but none in a shot's reach."""
    if way := enter(order, sight, chart, SOSARIA):
        return way
    gate = (order.spot.x, order.spot.y)
    if (sight.x, sight.y) != gate:
        return Walk(SOSARIA, (gate,), trip="dawn")
    if any(sight.moons):
        return shot_at(sight, chart) or Do("space")
    return attempt(order, Do("e", trial="enter"), "shut")


def _to_the_wizard(order: Order, sight: Sight, chart: Chart) -> Next:
    """He is looked for, one of those who wall him in is heard and then
    beaten, and he is talked to from that one's square. The party's gold is
    in one purse before the fight, as joining it takes a turn, and so does
    the talk; that one is asked once, whatever comes of it."""
    memory, here = order.memory, (sight.x, sight.y)
    if memory.get("passed"):
        return Failed("no way")
    if "behind" not in memory:
        behind = _walled_in(sight, chart)
        if behind is None:
            street = streets(chart, sight.map_id, here)
            square = to_see(memory, sight, chart, street, partial(nearest, sight, chart))
            return Walk(sight.map_id, (square,), trip=f"see {square}") if square else Failed("not there")
        memory["behind"] = list(behind)
    behind = tuple(memory["behind"])
    taken = {(f.x, f.y): f.name for f in sight.figures}
    sides = _open_beside(sight, chart, behind)
    if here in sides:
        return attempt(order, _talk(sight, _direction(sight, behind), "wizard"))
    if free := sides - taken.keys():
        return Walk(sight.map_id, tuple(sorted(free)), trip="wizard", skips=("wizard",))
    richest = max(sight.living, key=lambda i: sight.living[i].gold)
    if joining := join_gold(order, sight, richest, sum(m.gold for m in sight.members)):
        return joining
    blocking = sorted(at for at in sides if taken[at] == WIZARD)
    if beside := next(filter(None, (_direction(sight, at) for at in blocking)), None):
        if "asked" not in memory:
            memory["asked"] = True
            return _talk(sight, beside, "blocking")
        return attempt(order, Do("a", (("attack:direction", beside),), "attack"))
    goals = set().union(*(_open_beside(sight, chart, at) for at in blocking)) - taken.keys()
    return Walk(sight.map_id, tuple(sorted(goals)), trip="blocking", skips=("blocking",))


def _talk(sight: Sight, direction: str, trial: str) -> Do:
    return Do("t", (("talk:member", str(min(sight.living))), ("talk:direction", direction)), trial)


def _go_out(sight: Sight, chart: Chart) -> Walk:
    """Out by the row of the gate, as soon as it can be got to: there the
    guards come up all together, and one stop of time passes the lot. On the
    shortest way they come one after the other, round the woods."""
    rows = {y for _, y in chart.doors(sight.map_id)}
    others = frozenset((x, y) for y in set(range(SIZE)) - rows for x in range(SIZE))
    return Walk(sight.map_id, chart.ways_out(sight.map_id), wary=others)


def _walled_in(sight: Sight, chart: Chart) -> Square | None:
    """A wizard in sight with a wizard on every square beside him that the
    party could stand on."""
    wizards = {(f.x, f.y) for f in sight.figures if f.name == WIZARD}
    for at in sorted(wizards):
        sides = _open_beside(sight, chart, at)
        known = all(chart.tile(sight.map_id, at[0] + dx, at[1] + dy) for dx, dy in BESIDE)
        if known and sides and sides <= wizards:
            return at
    return None


def _open_beside(sight: Sight, chart: Chart, at: Square) -> set[Square]:
    """The squares beside it that the ground lets the party onto."""
    around = ((at[0] + dx, at[1] + dy) for dx, dy in BESIDE)
    return {to for to in around if chart.open_to(sight.map_id, *to, Transport(sight.craft))}


def _hold_off(order: Order, sight: Sight) -> Do | None:
    """Against the guards who hunt the party: time is stopped when one is
    near, by the spell if someone has the magic for it, else by a powder.
    With neither, one straight beside the party is bribed. None: no guard is
    near, time stands still, or nothing is left; the party goes on."""
    guards = [(f.x, f.y) for f in sight.figures if f.name == GUARD and f.hostile]
    beside = next(filter(None, (_direction(sight, at) for at in guards)), None)
    forget_paid(order, guards)
    if sight.time_stopped or not any(max(abs(x - sight.x), abs(y - sight.y)) <= NEAR for x, y in guards):
        return None
    casters = {i: m.mp for i, m in sight.living.items() if m.stops_time}
    if casters:
        caster = max(casters, key=casters.__getitem__)
        return Do("c", (("cast:member", str(caster)), ("cast:letter", Spell.ALTAIR.code.lower())))
    if holder := sight.holder("powders"):
        return Do("n", (("negate:member", str(holder)),))
    paying = pay_off(order, sight, beside) if beside else None
    return paying if isinstance(paying, Do) else None


def _direction(sight: Sight, at: Square) -> str | None:
    """The key towards a square straight beside the party."""
    return KEYS.get((at[0] - sight.x, at[1] - sight.y))
