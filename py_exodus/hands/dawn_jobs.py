"""Dawn (the stage 7 design, section 9): its gate, open only while both moons
are new; the visit in which its people are heard; the wizard who tells where
the Exotics lie, walled in by two others; and the way out past the guards,
who hunt the party after the fight.

The one fight it starts is with a wizard who blocks the way to the one behind
him (the user, 2026-12-22). The guards are held off as in any town that has
turned on the party (pursuit.py).
"""
from __future__ import annotations

from functools import partial

from py_exodus.constants import SIZE, Transport
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import BESIDE, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import shot_at
from py_exodus.hands.go import KEYS
from py_exodus.hands.order import Next, Order, Walk, attempt, onto
from py_exodus.hands.pursuit import hold_off, out_of_town
from py_exodus.hands.shops import join_gold
from py_exodus.hands.talk_jobs import found, nearest, pass_over, said, streets, talk, to_see
from py_exodus.quest.book import Book

WIZARD = "wizard"  # a wizard's tile
#: The kind of spot that is Dawn once someone has been seen there whom others wall in.
WALLED_IN = "walled_in"


def visit_dawn(order: Order, sight: Sight, chart: Chart) -> Next:
    """The people of Dawn are heard as in any town (talk_jobs.talk), till a
    wizard is seen whom others wall in, and those in sight are heard. Nobody
    is attacked. There is no way to him, so he is passed over, and Dawn is
    ``found`` "walled_in": what is left to find out there is his to tell."""
    if sight.map_id != chart.leads_to(order.spot.x, order.spot.y):
        return _go_in(order, sight, chart)
    memory = order.memory
    if at := _walled_in(sight, chart):
        pass_over(memory, next(f.who for f in sight.figures if (f.x, f.y) == at))
        found(memory, [WALLED_IN, *order.spot])
    part = talk(order, sight, chart)
    if memory.get("found") and isinstance(part, Walk) and not part.skips:  # to nobody: only to see more
        memory["no_more"] = True
        return Done()
    return part


def dawn_wizard(order: Order, sight: Sight, chart: Chart) -> Next:
    """The line of the walled-in wizard is heard, and the party is out of
    Dawn, whose gate is ``order.spot``. If he can't be got to, or says
    something else, it goes out all the same, and has failed."""
    memory = order.memory
    if said(sight, Book.ISLES_SAID):
        memory["no_more"] = True
    if sight.map_id == chart.leads_to(order.spot.x, order.spot.y):
        memory["in"] = True
        part = None if memory.get("no_more") else hold_off(order, sight) or _to_the_wizard(order, sight, chart)
        return _go_out(order, sight, chart) if part is None or isinstance(part, Failed) else part
    if memory.get("no_more"):
        return Done()
    return Failed("not there") if "in" in memory else _go_in(order, sight, chart)


def _go_in(order: Order, sight: Sight, chart: Chart) -> Next:
    """Onto Dawn's square, and in when both moons are new: till then turns
    are passed there, but none in a shot's reach."""
    if way := onto(order, sight, chart):
        return way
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
            square = to_see(order, sight, chart, street, partial(nearest, sight, chart))
            return Walk(sight.map_id, (square,), trip=f"see {square}") if square else Failed("not there")
        memory["behind"] = list(behind)
    behind = tuple(memory["behind"])
    taken = {(f.x, f.y): f.name for f in sight.figures}
    sides = chart.beside(sight.map_id, {behind}, Transport(sight.craft))
    if here in sides:
        return attempt(order, _talk(sight, _direction(sight, behind), "wizard"))
    if free := sides - taken.keys():
        return Walk(sight.map_id, tuple(sorted(free)), trip="wizard", skips=("wizard",))
    richest = max(sight.living, key=lambda i: sight.living[i].gold)
    if joining := join_gold(order, sight, richest, sight.gold):
        return joining
    blocking = sorted(at for at in sides if taken[at] == WIZARD)
    if beside := next(filter(None, (_direction(sight, at) for at in blocking)), None):
        heard = next(f.who for f in sight.figures if KEYS.get((f.x - sight.x, f.y - sight.y)) == beside) in order.no_talk
        if not heard and not memory.get("tries", {}).get("blocking"):
            return _talk(sight, beside, "blocking")
        return attempt(order, Do("a", (("attack:direction", beside),), "attack"))
    goals = chart.beside(sight.map_id, blocking, Transport(sight.craft)) - taken.keys()
    return Walk(sight.map_id, tuple(sorted(goals)), trip="blocking", skips=("blocking",))


def _talk(sight: Sight, direction: str, trial: str) -> Do:
    return Do("t", (("talk:member", str(min(sight.living))), ("talk:direction", direction)), trial)


def _go_out(order: Order, sight: Sight, chart: Chart) -> Next:
    """Out by the row of the gate, as soon as it can be got to: there the
    guards come up all together, and one stop of time passes the lot. On the
    shortest way they come one after the other, round the woods."""
    rows = {y for _, y in chart.doors(sight.map_id)}
    others = frozenset((x, y) for y in set(range(SIZE)) - rows for x in range(SIZE))
    return out_of_town(order, sight, chart, wary=others)


def _walled_in(sight: Sight, chart: Chart) -> Square | None:
    """A wizard in sight with a wizard on every square beside him that the
    party could stand on."""
    wizards = {(f.x, f.y) for f in sight.figures if f.name == WIZARD}
    for at in sorted(wizards):
        sides = chart.beside(sight.map_id, {at}, Transport(sight.craft))
        known = all(chart.tile(sight.map_id, at[0] + dx, at[1] + dy) for dx, dy in BESIDE)
        if known and sides and sides <= wizards:
            return at
    return None


def _direction(sight: Sight, at: Square) -> str | None:
    """The key towards a square straight beside the party."""
    return KEYS.get((at[0] - sight.x, at[1] - sight.y))
