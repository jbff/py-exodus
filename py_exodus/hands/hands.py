"""The hands: look, ask the job what is next, press at most one key."""
from __future__ import annotations

from typing import Any

from py_exodus.hands.answers import Answer, Do, Done, Failed, Press, Wait
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import Sight, look
from py_exodus.hands.go import Go
from py_exodus.hands.jobs import JOBS, count, not_taken, what_next
from py_exodus.hands.keyboard import press
from py_exodus.hands.order import Next, Order, Walk
from py_exodus.hands.route import find

CHEST_STEPS = 3  # a chest dropped in a fight is fetched from this far


class Hands:
    """They carry out one order at a time. The game's time must be let run
    between the steps."""

    def __init__(self, chart: Chart) -> None:
        self._chart = chart
        self._order: Order | None = None
        self._end: Done | Failed = Done()  # of the last order
        #: The game's switches that were turned on: whose, which, and how each was found.
        self._found: list[tuple[Any, str, bool]] = []
        # The part at work.
        self._command: Command | None = None
        self._doing: Do | None = None  # what the command is, until its last key
        self._go: Go | None = None
        self._trip: tuple[int, bool] | None = None  # its map, and whether it is to a chest
        # What has changed since the last look at a map.
        self._map_id: int | None = None  # None: no look yet
        self._fought = False
        self._chests: set[Square] | None = None  # in sight; None: no look yet
        self._dropped: set[Square] = set()  # those to fetch

    def give(self, order: Order, *, leave_chests: bool = False) -> None:
        """Do this now, instead of any order before it. The chests of the last
        fight are still fetched first, unless an emergency is to leave them.
        ValueError for an order the hands don't know."""
        if order.does not in JOBS:
            raise ValueError(f"the hands don't know how to {order.does!r}")
        self._order = order
        self._drop_parts()
        if leave_chests:
            self._forget_chests()

    def stop(self, sm: Any) -> None:
        """Leave the game to somebody else: what happens until the next order
        is not seen, so a door the hands opened may be locked again by then. It
        is needed too after an order that ended by itself, if somebody else
        plays before the next one; but not between two orders."""
        if self._order:
            self._finish(Failed("stopped"))
        self._map_id = None  # so the next look is an arrival

    def _finish(self, end: Done | Failed) -> None:
        """The order is over, and the game's switches as they were found. The
        doors it opened stay open for the next one."""
        self._order, self._end = None, end
        self._drop_parts()
        self._forget_chests()
        for owner, switch, was in self._found:
            setattr(owner, switch, was)
        self._found.clear()

    def step(self, sm: Any) -> Answer:
        """One look and at most one key. Once the order has ended, its end."""
        if self._order is None:
            return self._end
        # No turn passes by the clock; it doesn't start the old autoplay.
        self._turn_on(sm, "autoplay_enabled")
        sight = look(sm)
        if sight.place == "fight":
            self._turn_on(sm.current_screen, "auto_combat")
        answer = self._next(self._order, sight)
        if isinstance(answer, Press):
            press(sm, answer.key)
        elif isinstance(answer, (Done, Failed)):
            self._finish(answer)
        return answer

    def _drop_parts(self) -> None:
        self._command = self._doing = self._go = self._trip = None

    def _forget_chests(self) -> None:
        self._chests = None
        self._dropped.clear()

    def _turn_on(self, owner: Any, switch: str) -> None:
        if not any(o is owner and s == switch for o, s, _ in self._found):
            self._found.append((owner, switch, getattr(owner, switch)))
        setattr(owner, switch, True)

    def _next(self, order: Order, sight: Sight) -> Answer:
        if sight.over:
            return Failed("over")
        if sight.place == "other":  # somebody reads the Book
            return Wait()
        if sight.place == "fight":
            self._command, self._doing, self._fought = None, None, True
            order.memory["fought"] = True
        else:
            self._notice(sight)
        if self._command:
            answer = self._carry_on(order, self._command, sight)
            if not isinstance(answer, (Done, Failed)):
                return answer
            failed = not_taken(order, self._doing, answer) if self._doing else None
            if failed:
                return failed
            self._command = self._doing = None  # what came of it is in the picture
        if sight.waiting == "question":
            return Press("escape")
        if sight.waiting == "view":
            return Press("return")
        if sight.waiting != "command" or sight.place == "fight":
            return Wait()
        if self._dropped and _opener(sight, order.near_death):  # else the chests wait
            answer = self._do(order, self._fetch(sight, order.near_death), sight)
            if not isinstance(answer, Failed):
                return answer
            self._dropped.clear()
        return self._do(order, what_next(order, sight, self._chart), sight)

    def _carry_on(self, order: Order, command: Command, sight: Sight) -> Answer:
        answer = command.step(sight)
        if self._doing and command.given:
            count(order, self._doing, sight, self._chart)
            self._doing = None
        return answer

    def _do(self, order: Order, part: Next, sight: Sight) -> Answer:
        """The first or next key of a part."""
        if isinstance(part, Walk):
            part = self._walk(part, sight)
        else:
            self._trip = None  # any has got there
        if isinstance(part, Do):
            self._command, self._doing = Command(part.key, part.answers), part
            return self._carry_on(order, self._command, sight)
        return part

    def _walk(self, part: Walk, sight: Sight) -> Answer | Do:
        """The same trip goes on after a door is unlocked, or is not."""
        trip = part.map_id, bool(self._dropped)
        if trip != self._trip or self._go is None:
            self._trip, self._go = trip, Go(part.goals, part.map_id)
        self._go.goals, self._go.meet, self._go.through = part.goals, part.meet, part.through  # people move
        answer = self._go.step(sight, self._chart)
        # There, and still sent there: what it came for is not.
        return Failed("not there") if answer == Done() else answer

    def _fetch(self, sight: Sight, near_death: int) -> Walk | Do:
        """The chests of the last fight, each tried once."""
        here = sight.x, sight.y
        if here in self._dropped:
            self._dropped.remove(here)
            return Do("g", (("get:member", str(_opener(sight, near_death))),))
        return Walk(sight.map_id, tuple(sorted(self._dropped)))

    def _notice(self, sight: Sight) -> None:
        """On a map: what is new there."""
        if sight.map_id != self._map_id:
            self._chart.enter(sight.map_id)
            self._map_id = sight.map_id
            self._forget_chests()
        self._chart.note(sight)
        chests = {at for at, name in sight.seen.items() if name == "chest"}
        if self._fought and self._chests is not None:  # else any may be old
            self._dropped |= {at for at in chests - self._chests if self._near(sight, at)}
        self._chests, self._fought = chests, False
        self._dropped &= chests  # the others are taken, or out of sight

    def _near(self, sight: Sight, at: Square) -> bool:
        way = find(self._chart, sight.map_id, (sight.x, sight.y), [at], craft=sight.craft)
        return way is not None and len(way.squares) <= CHEST_STEPS


def _opener(sight: Sight, near_death: int) -> int | None:
    """Who is best at evading a chest's trap, of the living not near death
    (under ``near_death`` percent of their HP): a Thief, or else by dexterity.
    None: everyone is near death, and the chests wait."""
    fit = {i: m for i, m in sight.living.items() if 100 * m.hp >= near_death * m.max_hp}
    return max(fit, key=lambda i: (fit[i].profession == "Thief", fit[i].dexterity), default=None)
