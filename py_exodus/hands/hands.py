"""The hands: look, ask the job what is next, press at most one key."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from py_exodus.hands.answers import Answer, Do, Done, Failed, Press, Wait
from py_exodus.hands import gates, pursuit, sea, talk_jobs
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.command import Command
from py_exodus.hands.eyes import Figure, Sight, glimpse, look
from py_exodus.hands.go import Go
from py_exodus.hands.jobs import JOBS, count, not_taken, what_next
from py_exodus.hands.keyboard import press
from py_exodus.hands.known import known
from py_exodus.hands.order import Next, Order, Walk
from py_exodus.quest.book import Book


class Hands:
    """They carry out one order at a time. The game's time must be let run
    between the steps."""

    def __init__(self, chart: Chart, book: Book | None = None) -> None:
        self._chart = chart
        self._book = book or Book()
        self._order: Order | None = None
        self._end: Done | Failed = Done()  # of the last order
        #: The game's switches that were turned on: whose, which, and how each was found.
        self._found: list[tuple[Any, str, bool]] = []
        self._fight: tuple[Any, ...] | None = None  # the fight it waits for, as it was at the last look
        # The part at work.
        self._command: Command | None = None
        self._doing: Do | None = None  # what the command is, until its last key
        self.closed: frozenset[Square] = frozenset()  # squares a shot can hit, closed to the walks: whose orders these are says it
        self.shunned: frozenset[Square] = frozenset()  # and these its walks go round where there is a way, and its hunt
        self._go: Go | None = None
        self._trip: tuple[int, str] | None = None  # the map of its walk, and which trip
        # What has changed since the last look at a map.
        self._map_id: int | None = None  # None: no look yet
        self._heard: int | None = None  # the log's lines before the last key
        self._key = ""  # that key
        self._last: Sight | None = None  # the last look at a map
        self._known: tuple[Figure, ...] = ()  # everyone it knows of on the map it is on (known.py)

    def give(self, order: Order) -> None:
        """Do this now, instead of any order before it. ValueError for an
        order the hands don't know."""
        if order.does not in JOBS:
            raise ValueError(f"the hands don't know how to {order.does!r}")
        self._order = order
        self._known = tuple(replace(f, stands=False) for f in self._known)  # it may go and see again
        self._drop_parts()

    def stop(self, sm: Any) -> None:
        """Leave the game to somebody else: what happens until the next order
        is not seen, so a door the hands opened may be locked again by then. It
        is needed too after an order that ended by itself, if somebody else
        plays before the next one; but not between two orders."""
        if self._order:
            self._finish(Failed("stopped"))
        self._map_id, self._heard, self._key, self._last = None, None, "", None  # so the next look is an arrival

    def _finish(self, end: Done | Failed) -> None:
        """The order is over, and the game's switches as they were found. The
        doors it opened stay open for the next one."""
        self._order, self._end = None, end
        self._drop_parts()
        for owner, switch, was in self._found:
            setattr(owner, switch, was)
        self._found.clear()

    def look(self, sm: Any) -> Sight:
        """The picture as it is now, with what the log said since the last key."""
        return look(sm, self._heard, self._book.foes)

    def fights_on(self, sm: Any) -> bool:
        """The fight it waits for goes on by itself, with nothing new for it:
        a look would find what the last one did, and the answer is ``Wait``."""
        return self._fight is not None and glimpse(sm) == self._fight

    def step(self, sm: Any, sight: Sight | None = None) -> Answer:
        """One look and at most one key. Once the order has ended, its end.
        ``sight``: ``look``'s picture, if the caller had it already in this step."""
        if self._order is None:
            return self._end
        # No turn passes by the clock; it doesn't start the old autoplay.
        self._turn_on(sm, "autoplay_enabled")
        sight = sight or self.look(sm)
        if sight.place == "fight":
            self._turn_on(sm.current_screen, "auto_combat")
        answer = self._next(self._order, sight)
        self._fight = glimpse(sm) if sight.place == "fight" and answer == Wait() else None
        if isinstance(answer, Press):
            self._heard, self._key = sight.heard, answer.key  # what the log says from here on is this key's
            press(sm, answer.key)
        elif isinstance(answer, (Done, Failed)):
            self._finish(answer)
        return answer

    def _drop_parts(self) -> None:
        self._command = self._doing = self._go = self._trip = self._fight = None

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
            self.note(sight)
            sight = replace(sight, figures=self._known)  # the picture the jobs choose by
            order.sites = [[n, *at] for n, at in sorted(gates.sites(self._book, SOSARIA).items())]
            order.towns, order.bribes = self._book.towns(), self._book.knows("bribe")
            order.ships, order.closed = sea.ships(self._book, sight.map_id), self.closed
            order.shy = bool(self.shunned)
            order.no_talk = sorted(self._book.heard_in(sight.map_id) | self._book.foes(sight.map_id))
            order.looked, order.looked_now = self._book.looked(sight.map_id), self._book.looked_now(sight.map_id)
            order.unheard, order.lines = self._book.unheard(sight.map_id), self._book.lines(order.shop)
            order.guards = pursuit.guards(sight)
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
            self._known = pursuit.paid(self._known, self._doing, sight)
            count(order, self._doing, sight, self._chart)
            self._doing = None
        return answer

    def _do(self, order: Order, part: Next, sight: Sight) -> Answer:
        """The first or next key of a part."""
        if isinstance(part, Walk):
            under_way = self._trip, self._go
            walk, part = part, self._walk(part, sight, order.word)
            if walk.skips and part == Failed("no way"):  # the job may have something else to do
                order.memory.setdefault("passed", []).extend(walk.skips)
                return self._do(order, what_next(order, sight, self._chart), sight)
            if walk.instead and part == Failed("no way"):
                self._trip, self._go = under_way  # it may be on that one already, with its own patience
                return self._do(order, walk.instead, sight)
        else:
            self._trip = None  # any has got there
        if isinstance(part, Do):
            self._command, self._doing = Command(part.key, part.answers), part
            return self._carry_on(order, self._command, sight)
        return part

    def _walk(self, part: Walk, sight: Sight, word: str) -> Answer | Do:
        """The same trip goes on after a door is unlocked, or is not; a walk
        with another ``trip`` is a new one. ``word``: the order's."""
        if (part.map_id, part.trip) != self._trip or self._go is None:
            self._trip, self._go = (part.map_id, part.trip), Go(part.goals, part.map_id)
        self._go.goals, self._go.meet = part.goals, part.meet  # people move
        self._go.off, self._go.wary, self._go.prey, self._go.depth = part.off, part.wary, part.prey, part.depth
        self._go.closed = self.closed
        self._go.shunned = self.shunned
        self._go.ships = sea.ships(self._book, part.map_id) if part.ships is None else part.ships
        self._go.pirates = sea.pirates(self._book, part.map_id)
        self._go.sites, self._go.word = gates.sites(self._book, part.map_id), word
        self._go.grounds = self._book.grounds()
        answer = self._go.step(sight, self._chart)
        # There, and still sent there: what it came for is not.
        return Failed("not there") if answer == Done() else answer

    def note(self, sight: Sight) -> None:
        """What a look on a map shows is known from then on: once for each look.
        In the Book: ships, pirates, moongates and the town's page of who was
        met and what was looked over; the rest there is the pen's (player/pen.py)."""
        if sight is not self._last:
            self._notice(sight)

    def _notice(self, sight: Sight) -> None:
        """On a map: what is new there."""
        if sight.map_id != self._map_id:
            self._chart.enter(sight.map_id)
            self._map_id = sight.map_id
        self._chart.note(sight, self._key)
        sea.note(sight, self._book)
        sea.note_pirates(sight, self._book, self._chart, self._last)
        gates.note(sight, self._book, self._last)
        self._chart.note_sites(gates.sites(self._book, SOSARIA).values())
        self._known = known(self._known, self._last, sight, self._chart)
        talk_jobs.note(replace(sight, figures=self._known), self._book)
        self._last = sight
