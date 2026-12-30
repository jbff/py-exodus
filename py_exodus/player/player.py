"""The player: one step of the whole. It looks, asks the planner which errand
is on, gives the hands its order, and tells the planner how the order ended.

Its rules, and there are no others:

- The planner is asked when an order has ended, and at every look on a map
  while one is running: only an emergency changes the answer.
- An errand taken up again gets its order back, memory and all. One that is
  packed again first, as the party has changed maps, is another errand to the
  planner, and gets an order of its own.
- A failure about where the party stands (answers.STANDING) is told as such:
  the place it went to is not to blame.
- After ``Done`` the need is looked at again by the planner's own test. If it
  is unmet and nothing changed, the errand has failed.
- An errand the planner keeps when its order ends (an emergency
  interrupted it) keeps its order.
- What the hands can't do yet is closed to the planner (orders.py).
- A fight, a closing screen and, in the Book, the ships, pirates and
  moongates and the page of the town the party is in (what was looked over,
  who was met: the talk needs it in the same look) are the hands' business;
  the rest of the Book is the pen's (pen.py), written once a step, after the
  hands have looked.

Each order that ends is written down as a ``Choice``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from functools import partial
from typing import Any

from py_exodus.assets import AssetManager
from py_exodus.hands import sea
from py_exodus.hands.answers import STANDING, Answer, Done, Failed, Press, Wait
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import MAPS, Sight, look
from py_exodus.hands.fire import aimed_at
from py_exodus.hands.hands import Hands
from py_exodus.hands.levels import Levels
from py_exodus.hands.order import Order
from py_exodus.lots import Lots
from py_exodus.player.orders import order_for
from py_exodus.player.pen import Pen
from py_exodus.player.trips import Trips
from py_exodus.player.view import view
from py_exodus.quest import costs, fill, tree
from py_exodus.quest.book import COAST, GROUND, Book
from py_exodus.quest.planner import LEARN, Errand, Planner
from py_exodus.quest.tree import Ask, Emergency, Need
from py_exodus.constants import Transport
from py_exodus.quest.view import Spot, View, measure

#: The way that rests until nobody is near death.
_REST = "rest_near_death"


@dataclass(frozen=True)
class Choice:
    """An errand's order and what came of it (the hands' design, section 9)."""

    turn: int  # when it was first given
    way: str
    need: str
    spot: Spot | None
    why: str  # the planner's sentence
    result: str  # "done", "dropped" (by the planner), or "failed: " and why
    keys: int
    view: dict  # the party as the planner saw it then


@dataclass
class _Out:
    """An errand that has an order, and what is kept beside the order."""

    errand: Errand
    order: Order
    turn: int
    why: str
    view: dict  # as it was given
    keys: int = 0


class Player:
    def __init__(self, assets: AssetManager, book: Book, chart: Chart | None = None) -> None:
        self.book = book
        self.chart = chart if chart is not None else Chart.full(assets)
        self.planner = Planner(tree.load(), costs.load(), self.chart.lots)
        self.hands = Hands(self.chart, book)
        self.trips = Trips(self.chart, self.planner.tree, book)
        self.pen = Pen(book, self.chart, self.planner.tree)
        self.choices: list[Choice] = []
        self._outs: list[_Out] = []  # those the planner still has
        self._now: _Out | None = None
        self._turn: int | None = None  # the game's, at the last look

    @classmethod
    def new(cls, assets: AssetManager, *, discovery: bool = False) -> Player:
        """A new game's player. Walkthrough: it knows everything. Discovery:
        only the hunting grounds, and nothing of the map; and it has a number
        of its own, by which choices as good as each other fall (lots.py)."""
        if discovery:
            return cls(assets, fill.new(), Chart.blank(assets, Lots.thrown()))
        return cls(assets, fill.everything(), Chart.full(assets))

    @classmethod
    def for_game(cls, known: dict | None, assets: AssetManager, discovery: bool) -> Player:
        """A fresh player for a game under way. ``known``: what the party's
        discovery knows; None: there is none yet, or it is a walkthrough."""
        return cls.new(assets, discovery=discovery) if known is None else cls.knowing(known, assets)

    def step(self, sm: Any) -> Answer:
        """One look and at most one key. ``Done`` once the quest is won,
        ``Failed("over")`` once the game is. A fight that goes on by itself
        is looked at again when there is something new in it."""
        if self.hands.fights_on(sm):
            return Wait()
        sight = self.hands.look(sm)
        self.planner.tick(0, sight.turn - (sight.turn if self._turn is None else self._turn))
        self._turn = sight.turn
        on_a_map = sight.place in MAPS and not sight.over
        asked = self._now and self._now.order  # the last key was its, and this look the answer
        if on_a_map:
            self.hands.note(sight)  # first: the planner is asked by what this look shows
            self._ask(sm, sight, self._view(sm, sight))
        if asked is not None:
            self.pen.answered(sight, asked)
        over = Done() if sight.over and _party(sm).exodus_defeated else Failed("over")
        if self._now is None:
            return over if sight.over else Done() if on_a_map else Wait()
        answer = self.hands.step(sm, sight)
        self.pen.write(sight, self._now.order)  # the hands have noted the look; the errand's end is heard after
        if answer == Failed("over"):  # the hands can't tell a win from a dead party
            answer = over
        if isinstance(answer, Press):
            self._now.keys += 1
            self.planner.tick(1, 0)  # its turns are counted at the next look
        elif isinstance(answer, (Done, Failed)):
            self._ended(answer, sm)
        return answer

    def goal(self, sm: Any, sight: Sight) -> str:
        """What a fresh player would play for from here, emergencies aside, as
        the Goal line of ``said`` has it; "" once the quest is won. It only
        asks: no order is given and no key pressed."""
        self.hands.note(sight)
        need = self.planner.goal(self._view(sm, sight), self.book)
        return _short(need if self._heard_of(need) else self._learn) if need else ""

    def why(self) -> str:
        """The goal, and the way as what is done now: for the window's title."""
        way, *reasons = self.planner.why().split(", ")
        if not reasons:
            return way
        goal = reasons[-1] if self._heard_of(self.planner.reasons()[-1]) else self._learn.label
        return f"{_short(goal)}. Now: {way.lower()}"

    def said(self) -> list[tuple[str, ...]]:
        """For the panel, from the planner's chain of reasons: the goal; the
        plights of the emergencies above the first reason, in red; that
        reason, the need the way serves; and the way. Short words, display
        only: the tree's ``short`` and ``state`` where it has them. A goal
        the party has not heard of is not named: it finds out more (the
        user, 2026-12-28)."""
        reasons = self.planner.reasons()
        if not reasons:
            return [("Goal", ""), ("Need", ""), ("Now", "")]
        doing = self.planner.errands[-1]
        now = self.planner.tree.ways[doing.way].words(doing.need)
        plights = dict.fromkeys(r.state for r in reasons[1:] if getattr(r, "state", None))
        problem = [("Problem", " › ".join(plights), "alarm")] if plights else []
        need = [("Need", self._to_learn() if reasons[0] is self._learn else _short(reasons[0]))]
        if self._heard_of(reasons[-1]):
            goal = reasons[-1]
        else:
            goal, need = self._learn, [] if reasons[0] is self._learn else need
        return [("Goal", _short(goal)), *problem, *need, ("Now", now)]

    @property
    def _learn(self) -> Need:
        return self.planner.tree.needs[LEARN.need]

    def _heard_of(self, reason: Need | Emergency) -> bool:
        """Whether the party knows there is such a thing (the tree's ``heard``)."""
        heard = getattr(reason, "heard", ())
        return not heard or any(map(self.book.knows, heard))

    def _to_learn(self) -> str:
        """What it finds out for the way that waits for it, if that is for
        the goal itself: how it is done, or, knowing that, where."""
        if len(self.planner.errands) != 2:
            return _short(self._learn)
        way = self.planner.tree.ways[self.planner.errands[0].way]
        return "Find out where" if self.book.knows(*way.knows) else "Find out how"

    # --- the errands and their orders ---
    def _ask(self, sm: Any, sight: Sight, now: View) -> None:
        """``now``: the party as ``sight`` shows it."""
        errand = self.planner.now(now, self.book)
        if self._now and errand is self._now.errand:
            return
        for out in [o for o in self._outs if not any(o.errand is e for e in self.planner.errands)]:
            self._drop(out, "dropped")
        self._now = None
        if errand is None:  # the quest is won
            self.hands.stop(sm)
            return
        out = next((o for o in self._outs if o.errand is errand), None)
        if out is None:
            way = self.planner.tree.ways[errand.way]
            order = order_for(errand, way, self.planner.tree, self.book)
            out = _Out(errand, order, sight.turn, self.planner.why(), _numbers(now))
            self._outs.append(out)
        self._give(out)

    def _give(self, out: _Out) -> None:
        self._now = out
        self.hands.give(out.order)

    def _ended(self, answer: Done | Failed, sm: Any) -> None:
        out = self._now
        sight = look(sm)
        now = self._view(sm, sight)
        result = "done" if answer == Done() else f"failed: {answer.why}"
        if answer == Done() and self._unmet(out.errand, now) and _same(out.view, _numbers(now)):
            result = "failed: nothing changed"
        self._drop(out, result)
        self._now = None
        if sight.over:
            return
        here = isinstance(answer, Failed) and answer.why in STANDING
        self.planner.over("done" if result == "done" else "failed", now, self.book, 0, here=here)
        if any(out.errand is e for e in self.planner.errands):  # it waits, and keeps its order
            out.keys = 0  # those are written down
            self._outs.append(out)
        if sight.place in MAPS:
            self._ask(sm, sight, now)

    def _drop(self, out: _Out, result: str) -> None:
        e = out.errand
        self.choices.append(Choice(out.turn, e.way, e.need, e.spot, out.why, result, out.keys, out.view))
        self._outs.remove(out)

    def _unmet(self, errand: Errand, now: View) -> bool:
        if errand.need not in self.planner.tree.needs or self.planner.relieved(now, self.book):  # an emergency's own
            return False
        test = self.planner.tree.test_of(Ask(errand.need, errand.amount))
        return test is not None and not measure(now, test)

    def _view(self, sm: Any, sight: Sight) -> View:
        sea.note(sight, self.book)  # a ship in sight counts at once
        self.trips.closed = self.trips.shunned = frozenset()
        trips, below = partial(self.trips.toll, sight), partial(self.trips.below, sight)
        over, isle, known = partial(self.trips.over, sight), self.trips.on_isle(sight), self.trips.known(sight)
        fed = partial(self.trips.fed_for_gate, sight)
        seen = view(sight, _party(sm), self.chart, trips, below, self.book, over, isle, known, fed)
        # With someone near death who could rest here, the squares a shooter can hit are no way (the user, 2026-12-24).
        rest = self.planner.tree.ways[_REST]
        rests = self.planner.tree.open_to(rest, seen, Ask("hp"))
        aimed = aimed_at(sight, self.chart)
        self.hands.closed = self.trips.closed = aimed if rests else frozenset()
        # And a party two shots could kill a member of goes round them where there is a way (the user, 2026-12-25).
        proof = measure(seen, self.planner.tree.test_of(Ask("shot_proof")))
        # On foot only: a ship can't get away from a ship, and turned about in its fire (trial 2c).
        afloat = sight.craft == Transport.SHIP
        self.hands.shunned = self.trips.shunned = frozenset() if proof or rests or afloat else aimed
        unmapped, robbed, haul = (partial(f, sight) for f in (self.trips.unmapped, self.trips.robbed, self.trips.haul))
        return replace(seen, unmapped=unmapped, robbed=robbed, haul=haul)

    # --- saving ---
    def to_dict(self) -> dict:
        errands = self.planner.errands
        index = {id(e): i for i, e in enumerate(errands)}
        outs = [
            {**{k: v for k, v in vars(o).items() if k not in ("errand", "order")},
             "errand": index[id(o.errand)], "order": o.order.to_dict()}
            for o in self._outs
        ]  # fmt: skip
        return {
            "planner": self.planner.to_dict(),
            "choices": [{**asdict(c), "spot": c.spot and list(c.spot)} for c in self.choices],
            "outs": outs,
            "now": self._outs.index(self._now) if self._now else None,
            "turn": self._turn,
            **self.known(),
        }

    def known(self) -> dict:
        """What the party knows, without what it is about: for a game's save. A discovery's number goes with it."""
        known = {"book": self.book.to_dict(), "chart": self.chart.to_dict(), "levels": self.chart.levels.to_dict()}
        return {**known, "lots": self.chart.lots.number} if self.chart.lots else known

    @classmethod
    def knowing(cls, data: dict, assets: AssetManager) -> Player:
        """A fresh player that knows what another did (``known``). A game
        saved before the chart was kept knows everything of the map; one from
        before there were lots goes on without."""
        book = Book.from_dict(data["book"])
        for kind in (GROUND, COAST):  # a book saved before there were hunting grounds
            for ground in fill.new().spots(kind):
                book.add(kind, ground)
        chart = None
        if "chart" in data:
            chart = Chart.from_dict(data["chart"], assets, Lots(data.get("lots")))
            chart.levels = Levels.from_dict(data["levels"], assets, chart.lots)
        return cls(assets, book, chart)

    @classmethod
    def from_dict(cls, data: dict, assets: AssetManager) -> Player:
        """An order the planner no longer has is dropped with its errand.
        Older games kept the map an order was last on (``map_id``)."""
        player = cls.knowing(data, assets)
        player.planner.from_dict(data["planner"])
        player._turn = data.get("turn")
        errands = player.planner.errands
        player.choices = [Choice(**{**c, "spot": c["spot"] and Spot(*c["spot"])}) for c in data["choices"]]
        outs = [
            _Out(**{**{k: v for k, v in d.items() if k != "map_id"}, "errand": errands[d["errand"]], "order": Order.from_dict(d["order"])})
            if d["errand"] < len(errands) else None
            for d in data["outs"]
        ]  # fmt: skip
        player._outs = [o for o in outs if o]
        now = data["now"]
        if now is not None and outs[now]:
            player._give(outs[now])
        return player


def _party(sm: Any) -> Any:
    return next(s.party for s in reversed(sm.screen_stack) if getattr(s, "party", None) is not None)


def _numbers(v: View) -> dict:
    """The view as plain data, sets as sorted lists. What a trip may cost,
    how long it is and the gems it packs are no part of it: they are asked
    for, not held (the fields that are not compared)."""

    def plain(x: Any) -> Any:
        return sorted(x) if isinstance(x, frozenset) else dict(x) if isinstance(x, dict) else x

    d = {f.name: plain(getattr(v, f.name)) for f in fields(v) if f.compare}
    d["members"] = [{k: plain(x) for k, x in asdict(m).items()} for m in v.members]
    return {**d, "at": list(v.at)}


_WHERE = ("at", "signals", "tolls")


def _same(a: dict, b: dict) -> bool:
    """Nothing changed but where the party is, and what it sees there."""
    return {k: x for k, x in a.items() if k not in _WHERE} == {k: x for k, x in b.items() if k not in _WHERE}


def _short(reason: Any) -> str:
    """The tree's short word, or its label: "for a higher level", "Higher level"."""
    if not isinstance(reason, str):
        return reason.short or _short(reason.label)
    for leads in (("to ", "for "), ("a ", "the ")):
        reason = next((reason.removeprefix(lead) for lead in leads if reason.startswith(lead)), reason)
    return reason[:1].upper() + reason[1:]
