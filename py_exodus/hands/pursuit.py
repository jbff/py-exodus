"""A town, or Dawn, that has turned on the party: its guards held off, and
the way out of the town. What is done goes by who is in sight at this look;
nothing is kept from one to the next. No fight is begun.
"""
from __future__ import annotations

from py_exodus.constants import Spell
from py_exodus.hands.answers import Do
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Next, Order, Walk
from py_exodus.hands.shops import join_gold
from py_exodus.hands.town_jobs import GUARD, forget_paid, pay_off
from py_exodus.special_commands import BRIBE

#: Squares off at which a guard who hunts the party has time stopped: his
#: next step is beside the party, and the one after it a fight.
NEAR = 2


def hold_off(order: Order, sight: Sight) -> Do | None:
    """Against the guards who hunt the party: time is stopped when one is
    near, by the spell if someone has the magic for it, else by a powder.
    With neither, one straight beside the party is bribed. None: no guard is
    near, time stands still, or nothing is left; the party goes on."""
    guards = _guards(sight)
    forget_paid(order, guards)
    if sight.time_stopped or not _near(sight):
        return None
    casters = {i: m.mp for i, m in sight.living.items() if m.stops_time}
    if casters:
        caster = max(casters, key=casters.__getitem__)
        return Do("c", (("cast:member", str(caster)), ("cast:letter", Spell.ALTAIR.code.lower())))
    if holder := sight.holder("powders"):
        return Do("n", (("negate:member", str(holder)),))
    beside = next(filter(None, (KEYS.get((x - sight.x, y - sight.y)) for x, y in guards)), None)
    paying = pay_off(order, sight, beside) if beside else None
    return paying if isinstance(paying, Do) else None


def out_of_town(order: Order, sight: Sight, chart: Chart) -> Next:
    """By the nearest way out, round whoever is in sight, and wide of those
    who hunt the party (Go's). If time can't be stopped, the gold is put in
    one purse before a guard is near: a bribe is one member's, and joining
    it takes a turn."""
    if sight.hunted and not (sight.time_stopped or sight.time_stops or _near(sight)):
        gold = {i: m.gold for i, m in sight.living.items()}
        all_of_it = sum(m.gold for m in sight.members)
        joining = join_gold(order, sight, max(gold, key=gold.__getitem__), all_of_it) if all_of_it >= BRIBE else None
        if isinstance(joining, Do):
            return joining
    return hold_off(order, sight) or Walk(sight.map_id, chart.ways_out(sight.map_id))


def _guards(sight: Sight) -> list[Square]:
    """Where the guards in sight stand who hunt the party."""
    return [(f.x, f.y) for f in sight.figures if f.name == GUARD and f.hostile]


def _near(sight: Sight) -> bool:
    return any(max(abs(x - sight.x), abs(y - sight.y)) <= NEAR for x, y in _guards(sight))
