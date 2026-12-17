"""The hands: look, ask the job what is next, press at most one key."""
from __future__ import annotations

from typing import Any

from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import Sight, look
from py_exodus.hands.go import Answer, Done, Failed, Go, Press, Wait
from py_exodus.hands.jobs import Next, Order, Walk, what_next
from py_exodus.hands.keyboard import press
from py_exodus.hands.route import find

CHEST_STEPS = 3  # a chest dropped in a fight is fetched from this far


class Hands:
    """They carry out one order at a time. The game's time must be let run
    between the steps."""

    def __init__(self, chart: Chart) -> None:
        self._chart = chart
        self._order: Order | None = None
        self._end: Done | Failed = Done()  # of the last order
        #: The game's autoplay switch as it was found: on, no turn passes by
        #: the clock. It doesn't start the old autoplay.
        self._found: bool | None = None
        # The part at work.
        self._command: Command | None = None
        self._walk: Walk | None = None
        self._go: Go | None = None
        # What has changed since the last look at a map.
        self._map_id: int | None = None
        self._fought = False
        self._chests: set[Square] = set()  # in sight
        self._dropped: set[Square] = set()  # those to fetch

    def give(self, order: Order) -> None:
        """Do this now, instead of any order before it."""
        self._order = order
        self._command = self._walk = self._go = None

    def step(self, sm: Any) -> Answer:
        """One look and at most one key. Once the order has ended, its end."""
        if self._order is None:
            return self._end
        if self._found is None:
            self._found = sm.autoplay_enabled
        sm.autoplay_enabled = True
        sight = look(sm)
        if sight.place == "fight":
            sm.current_screen.auto_combat = True
        answer = self._next(self._order, sight)
        if isinstance(answer, Press):
            press(sm, answer.key)
        elif isinstance(answer, (Done, Failed)):
            self._order, self._end = None, answer
            sm.autoplay_enabled, self._found = self._found, None
        return answer

    def _next(self, order: Order, sight: Sight) -> Answer:
        if sight.over:
            return Failed("over")
        if sight.place == "other":  # somebody reads the Book
            return Wait()
        if sight.place == "fight":
            self._command, self._fought = None, True
        else:
            self._notice(sight)
        if self._command:
            answer = self._command.step(sight)
            if not isinstance(answer, (Done, Failed)):
                return answer
            self._command = None  # what came of it is in the picture
        if sight.waiting == "question":
            return Press("escape")
        if sight.waiting == "view":
            return Press("return")
        if sight.waiting != "command" or sight.place == "fight":
            return Wait()
        if self._dropped:
            answer = self._do(self._fetch(sight), sight)
            if not isinstance(answer, Failed):
                return answer
            self._dropped.clear()
        return self._do(what_next(order, sight, self._chart), sight)

    def _do(self, part: Next, sight: Sight) -> Answer:
        """The first or next key of a part."""
        if isinstance(part, Command):
            self._command, self._walk = part, None  # any trip has got there
            return part.step(sight)
        if not isinstance(part, Walk):
            return part
        if part != self._walk or self._go is None:
            self._walk, self._go = part, Go(part.goals, part.map_id)
        answer = self._go.step(sight, self._chart)
        # There, and still sent there: what it came for is not.
        return Failed("not there") if answer == Done() else answer

    def _fetch(self, sight: Sight) -> Walk | Command:
        """The chests of the last fight."""
        if (sight.x, sight.y) in self._dropped:
            first = next(i for i, m in enumerate(sight.members, 1) if m.alive)
            return Command("g", {"get:member": str(first)})
        return Walk(sight.map_id, tuple(sorted(self._dropped)))

    def _notice(self, sight: Sight) -> None:
        """On a map: what is new there."""
        if sight.map_id != self._map_id:
            if self._map_id is not None:  # else it was there before the hands
                self._chart.enter(sight.map_id)
            self._map_id = sight.map_id
            self._dropped.clear()
        self._chart.note(sight)
        chests = {at for at, name in sight.seen.items() if name == "chest"}
        if self._fought:
            self._dropped |= {at for at in chests - self._chests if self._near(sight, at)}
            self._fought = False
        self._chests = chests
        self._dropped &= chests  # the others are taken, or out of sight

    def _near(self, sight: Sight, at: Square) -> bool:
        way = find(self._chart, sight.map_id, (sight.x, sight.y), [at], craft=sight.craft)
        return way is not None and len(way.squares) <= CHEST_STEPS
