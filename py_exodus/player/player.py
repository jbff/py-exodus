"""The player: one step of the whole. It looks, asks the planner which errand
is on, gives the hands its order, and tells the planner how the order ended.

Its rules, and there are no others:

- The planner is asked when an order has ended, and at every look on a map
  while one is running: only an emergency changes the answer. An order given
  for an emergency leaves the chests of the last fight.
- An errand taken up again gets its order back, memory and all, if the party
  is on the map where it last was.
- "In the way" and "no headway" are ordered again up to ``AGAIN`` times
  before the errand has failed. That count is kept beside the order.
- After ``Done`` the need is looked at again by the planner's own test. If it
  is unmet and nothing changed, the errand has failed.
- "Under fire", every way on through a shot's reach, is the signal
  ``pinned`` in the view the planner is told the end with. An errand the
  planner keeps (an emergency interrupted it) keeps its order.
- What the hands can't do yet is closed to the planner (orders.py).
- A fight, the Book and a closing screen are the hands' business.

Each order that ends is written down as a ``Choice``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from py_exodus.assets import AssetManager
from py_exodus.hands.answers import Answer, Done, Failed, Press, Wait
from py_exodus.hands.chart import Chart
from py_exodus.hands.eyes import Sight, look
from py_exodus.hands.fire import UNDER_FIRE
from py_exodus.hands.hands import Hands
from py_exodus.hands.order import Order
from py_exodus.player.orders import opened, order_for
from py_exodus.player.view import view
from py_exodus.quest import costs, tree
from py_exodus.quest.book import Book
from py_exodus.quest.planner import Errand, Planner
from py_exodus.quest.tree import Ask
from py_exodus.quest.view import Spot, View, measure

AGAIN = 3  # times an errand is ordered again when the way was barred
PASSING = (
    Failed("in the way"),
    Failed("no headway"),
)  # what may be gone at the next try
MAPS = ("surface", "town", "dungeon")  # where the planner is asked
PINNED = Failed(UNDER_FIRE)  # the hands' answer that is the signal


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
    map_id: int  # where the party last was while it was being done
    keys: int = 0
    again: int = 0


class Player:
    def __init__(self, assets: AssetManager, book: Book) -> None:
        self.book = book
        self.planner = Planner(opened(tree.load()), costs.load())
        self.chart = Chart.full(assets)
        self.hands = Hands(self.chart)
        self.choices: list[Choice] = []
        self._outs: list[_Out] = []  # those the planner still has
        self._now: _Out | None = None

    def step(self, sm: Any) -> Answer:
        """One look and at most one key. ``Done`` once the quest is won,
        ``Failed("over")`` once the game is."""
        sight = look(sm)
        on_a_map = sight.place in MAPS and not sight.over
        if on_a_map:
            self._ask(sm, sight)
        if self._now is None:
            return Failed("over") if sight.over else Done() if on_a_map else Wait()
        answer = self.hands.step(sm)
        if isinstance(answer, Press):
            self._now.keys += 1
            self.planner.tick(1)
        elif isinstance(answer, (Done, Failed)):
            self._ended(answer, sm)
        return answer

    def why(self) -> str:
        """The goal, and the way as what is done now: for the window's title."""
        way, *reasons = self.planner.why().split(", ")
        return f"{_short(reasons[-1])}. Now: {way.lower()}" if reasons else way

    def said(self) -> list[tuple[str, ...]]:
        """For the panel, from the planner's chain of reasons: the goal; the
        plights of the emergencies above the first reason, in red; that
        reason, the need the way serves; and the way. Short words, display
        only: the tree's ``short`` and ``state`` where it has them."""
        reasons = self.planner.reasons()
        if not reasons:
            return [("Goal", ""), ("Need", ""), ("Now", "")]
        way = self.planner.tree.ways[self.planner.errands[-1].way]
        now = way.short or way.label
        plights = dict.fromkeys(r.state for r in reasons[1:] if getattr(r, "state", None))
        problem = [("Problem", " › ".join(plights), "alarm")] if plights else []
        return [("Goal", _short(reasons[-1])), *problem, ("Need", _short(reasons[0])), ("Now", now)]

    # --- the errands and their orders ---
    def _ask(self, sm: Any, sight: Sight) -> None:
        errand = self.planner.now(self._view(sm, sight), self.book)
        now = self._now
        if now and errand is now.errand:
            now.map_id = sight.map_id
            return
        for out in [o for o in self._outs if not any(o.errand is e for e in self.planner.errands)]:
            self._drop(out, "dropped")
        self._now = None
        if errand is None:  # the quest is won
            self.hands.stop(sm)
            return
        out = next((o for o in self._outs if o.errand is errand), None)
        if out and out.map_id != sight.map_id:  # its memory is of another place
            self._drop(out, "dropped")
            out = None
        if out is None:
            way = self.planner.tree.ways[errand.way]
            numbers = _numbers(self._view(sm, sight))
            waiting = self.planner.errands[: next(i for i, e in enumerate(self.planner.errands) if e is errand)]
            order = order_for(errand, way, self.planner.tree, self.book, waiting)
            out = _Out(errand, order, sight.turn, self.planner.why(), numbers, sight.map_id)
            self._outs.append(out)
        self._give(out)

    def _give(self, out: _Out) -> None:
        self._now = out
        self.hands.give(out.order, leave_chests=out.errand.emergency is not None)

    def _ended(self, answer: Done | Failed, sm: Any) -> None:
        out = self._now
        if answer in PASSING and out.again < AGAIN:
            out.again += 1
            self._give(out)
            return
        sight = look(sm)
        now = view(sight, _party(sm), self.chart, pinned=answer == PINNED)
        result = "done" if answer == Done() else f"failed: {answer.why}"
        if answer == Done() and self._unmet(out.errand, now) and _same(out.view, _numbers(now)):
            result = "failed: nothing changed"
        self._drop(out, result)
        self._now = None
        if sight.over:
            return
        self.planner.over("done" if result == "done" else "failed", now, self.book, 0)
        if any(out.errand is e for e in self.planner.errands):  # it waits, and keeps its order
            out.keys = 0  # those are written down
            self._outs.append(out)
        if sight.place in MAPS:
            self._ask(sm, sight)

    def _drop(self, out: _Out, result: str) -> None:
        e = out.errand
        self.choices.append(Choice(out.turn, e.way, e.need, e.spot, out.why, result, out.keys, out.view))
        self._outs.remove(out)

    def _unmet(self, errand: Errand, now: View) -> bool:
        if errand.need not in self.planner.tree.needs:  # an emergency's own
            return False
        test = self.planner.tree.test_of(Ask(errand.need, errand.amount))
        return test is not None and not measure(now, test)

    def _view(self, sm: Any, sight: Sight) -> View:
        return view(sight, _party(sm), self.chart)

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
            "book": self.book.to_dict(),
            "choices": [{**asdict(c), "spot": c.spot and list(c.spot)} for c in self.choices],
            "outs": outs,
            "now": self._outs.index(self._now) if self._now else None,
        }

    @classmethod
    def from_dict(cls, data: dict, assets: AssetManager) -> Player:
        """An order the planner no longer has is dropped with its errand."""
        player = cls(assets, Book.from_dict(data["book"]))
        player.planner.from_dict(data["planner"])
        errands = player.planner.errands
        player.choices = [Choice(**{**c, "spot": c["spot"] and Spot(*c["spot"])}) for c in data["choices"]]
        outs = [
            _Out(**{**d, "errand": errands[d["errand"]], "order": Order.from_dict(d["order"])})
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
    """The view as plain data, sets as sorted lists."""

    def plain(x: Any) -> Any:
        return sorted(x) if isinstance(x, frozenset) else x

    d = asdict(v)
    d["members"] = [{k: plain(x) for k, x in m.items()} for m in d["members"]]
    return {k: list(x) if k == "at" else plain(x) for k, x in d.items()}


_WHERE = ("at", "signals")


def _same(a: dict, b: dict) -> bool:
    """Nothing changed but where the party is."""
    return {k: x for k, x in a.items() if k not in _WHERE} == {k: x for k, x in b.items() if k not in _WHERE}


def _short(reason: Any) -> str:
    """The tree's short word, or its label: "for a higher level", "Higher level"."""
    if not isinstance(reason, str):
        return reason.short or _short(reason.label)
    for leads in (("to ", "for "), ("a ", "the ")):
        reason = next((reason.removeprefix(lead) for lead in leads if reason.startswith(lead)), reason)
    return reason[:1].upper() + reason[1:]
