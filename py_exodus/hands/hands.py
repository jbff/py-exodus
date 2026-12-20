"""The hands: look, ask the job what is next, press at most one key."""
from __future__ import annotations

from typing import Any

from py_exodus.hands.answers import Answer, Do, Done, Failed, Press, Wait
from py_exodus.hands.chart import Chart
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import Sight, look
from py_exodus.hands.go import Go
from py_exodus.hands.jobs import JOBS, count, not_taken, what_next
from py_exodus.hands.keyboard import press
from py_exodus.hands.order import Next, Order, Walk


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
        self._trip: tuple[int, str] | None = None  # the map of its walk, and which trip
        # What has changed since the last look at a map.
        self._map_id: int | None = None  # None: no look yet
        self._heard: int | None = None  # the log's lines before the last key
        self._key = ""  # that key

    def give(self, order: Order) -> None:
        """Do this now, instead of any order before it. ValueError for an
        order the hands don't know."""
        if order.does not in JOBS:
            raise ValueError(f"the hands don't know how to {order.does!r}")
        self._order = order
        self._drop_parts()

    def stop(self, sm: Any) -> None:
        """Leave the game to somebody else: what happens until the next order
        is not seen, so a door the hands opened may be locked again by then. It
        is needed too after an order that ended by itself, if somebody else
        plays before the next one; but not between two orders."""
        if self._order:
            self._finish(Failed("stopped"))
        self._map_id, self._heard, self._key = None, None, ""  # so the next look is an arrival

    def _finish(self, end: Done | Failed) -> None:
        """The order is over, and the game's switches as they were found. The
        doors it opened stay open for the next one."""
        self._order, self._end = None, end
        self._drop_parts()
        for owner, switch, was in self._found:
            setattr(owner, switch, was)
        self._found.clear()

    def step(self, sm: Any) -> Answer:
        """One look and at most one key. Once the order has ended, its end."""
        if self._order is None:
            return self._end
        # No turn passes by the clock; it doesn't start the old autoplay.
        self._turn_on(sm, "autoplay_enabled")
        sight = look(sm, self._heard)
        if sight.place == "fight":
            self._turn_on(sm.current_screen, "auto_combat")
        answer = self._next(self._order, sight)
        if isinstance(answer, Press):
            self._heard, self._key = sight.heard, answer.key  # what the log says from here on is this key's
            press(sm, answer.key)
        elif isinstance(answer, (Done, Failed)):
            self._finish(answer)
        return answer

    def _drop_parts(self) -> None:
        self._command = self._doing = self._go = self._trip = None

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
            self._command, self._doing = None, None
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
            part = self._walk(order, part, sight)
        else:
            self._trip = None  # any has got there
        if isinstance(part, Do):
            self._command, self._doing = Command(part.key, part.answers), part
            return self._carry_on(order, self._command, sight)
        return part

    def _walk(self, order: Order, part: Walk, sight: Sight) -> Answer | Do:
        """The same trip goes on after a door is unlocked, or is not; a walk
        with another ``trip`` is a new one. Below ground the walk is kept in
        the order's memory, and one left for another order in the same
        visit (the dark, a chest) is taken up where it was."""
        deep = self._chart.levels.holds(part.map_id)
        if (part.map_id, part.trip) != self._trip or self._go is None:
            self._trip, self._go = (part.map_id, part.trip), Go(part.goals, part.map_id)
            kept = order.memory.get("walk")
            if deep and kept and kept["trip"] == list(self._trip):
                self._go.take_up(kept, sight, self._chart.levels)
        self._go.goals, self._go.meet = part.goals, part.meet  # people move
        self._go.off, self._go.wary, self._go.prey = part.off, part.wary, part.prey
        answer = self._go.step(sight, self._chart)
        if deep:
            order.memory["walk"] = {"trip": list(self._trip), **self._go.kept(sight.clock)}
        # There, and still sent there: what it came for is not.
        return Failed("not there") if answer == Done() else answer

    def _notice(self, sight: Sight) -> None:
        """On a map: what is new there."""
        if sight.map_id != self._map_id:
            self._chart.enter(sight.map_id)
            self._map_id = sight.map_id
            self._order.memory.pop("walk", None)  # a walk below ground was another visit's
        self._chart.note(sight, self._key)
