"""The quest tree's checks (quest/tree ``load``): each slip is a ValueError
naming the node it is in."""

from __future__ import annotations

from typing import Any, Iterable

from py_exodus.entities.upkeep import LINE_SELLERS
from py_exodus.hands.jobs import JOBS
from py_exodus.quest import costs
from py_exodus.quest.book import SPOT_KINDS
from py_exodus.quest.clues import FACTS
from py_exodus.quest.tree import LAST_RESORT, LINE, LINES, SORTS, UNMAPPED, Ask, Emergency, Need, Tree, Way
from py_exodus.quest.view import SIGNALS, TOLLS, Test, check


def check_top(data: dict[str, Any]) -> None:
    """The names at the top of the file: every one of them, each line a whole
    number, and no other. A line left out would ask for nothing."""
    top, names = "the top of the file", (*LINES, "root", "needs", "ways", "emergencies")
    _known(top, "name", data, names)
    for name in names:
        if name not in data:
            raise ValueError(f"{top}: {name!r} is missing")
        if name in LINES and type(data[name]) is not int:
            raise ValueError(f"{top}: {name!r} is a whole number, not {data[name]!r}")


def check_tree(tree: Tree) -> None:
    """Every node of ``tree`` read right, and every packed need sound."""
    _known("root", "need", [tree.root], tree.needs)
    table = costs.load()
    _known("a visit to a town", "row of the cost table", (costs.VISIT, costs.HERE), table.do_)
    for need in tree.needs.values():
        _check_need(tree, need)
    for way in tree.ways.values():
        _check_way(tree, way)
        # A rest has its own length (Way.rests), not a row's.
        _known(way.id, "row of the cost table", [way.cost], table.outcomes if way.rests else table.do_)
    ids = [e.id for e in tree.emergencies]
    for emergency in tree.emergencies:
        if ids.count(emergency.id) > 1:
            raise ValueError(f"{emergency.id}: an emergency listed twice")
        _check_emergency(tree, emergency)
    for need in tree.needs.values():
        for way in need.ways:
            if need.id not in tree.ways[way].yields:
                raise ValueError(f"{need.id}: its way {way!r} does not yield it")
        if need.sort == "packed" and not _sound(tree, need):
            raise ValueError(f"{need.id}: a packed need that comes down to no free way")


def _known(node: str, what: str, names: Iterable[str], known: Iterable[str]) -> None:
    for name in names:
        if name not in known:
            raise ValueError(f"{node}: unknown {what} {name!r}")


def _check_test(tree: Tree, node: str, test: Test, said: str) -> None:
    """``said``: the condition as the file has it, to name in the error."""
    try:
        check(test)
    except KeyError as e:
        raise ValueError(f"{node}: unknown measure {test.measure!r} in {said!r}") from e
    except ValueError as e:
        raise ValueError(f"{node}: {e}, in {said!r}") from e
    head, _, done = test.measure.partition(":")
    if head == "done":
        _known(node, "need", [done], tree.needs)


def _check_need(tree: Tree, need: Need) -> None:
    _known(need.id, "sort", [need.sort], SORTS)
    _known(need.id, "way", need.ways, tree.ways)
    _known(need.id, "fact", need.heard, FACTS)
    if (need.test is None) != (need.sort == "learned"):
        raise ValueError(f"{need.id}: only a learned need has no test")
    if need.test:
        _check_test(tree, need.id, need.test, need.test.said)
    if type(need.spare) is not int:
        raise ValueError(f"{need.id}: 'spare' is a whole number")
    if type(need.piece) is not int:
        raise ValueError(f"{need.id}: 'piece' is a whole number")


def _check_asks(tree: Tree, node: str, asks: Iterable[Ask]) -> None:
    for ask in asks:
        if ask.need not in tree.needs:
            raise ValueError(f"{node}: unknown need {ask.need!r} in {ask.said!r}")
        test = tree.test_of(ask)
        if test:
            _check_test(tree, node, test, ask.said)
        elif ask != Ask(ask.need):
            raise ValueError(f"{node}: {ask.need!r} has no test to change, in {ask.said!r}")


def _check_way(tree: Tree, way: Way) -> None:
    _known(way.id, "job", [way.does], JOBS)
    if way.spot is not None:
        _known(way.id, "spot kind", [way.spot], SPOT_KINDS)
    _known(way.id, "need", (*(way.where or ()), *(way.shorts or ())), way.yields)
    _known(way.id, "spot kind", (way.where or {}).values(), SPOT_KINDS)
    _known(way.id, "fact", way.knows + way.sent_by, FACTS)
    _known(way.id, "need", way.yields, tree.needs)
    _known(way.id, "need", [way.takes] if way.takes else [], tree.needs)
    _check_asks(tree, way.id, way.needs + way.pack)
    if any(a.outing == LINE for a in way.pack) and way.spot not in LINE_SELLERS:
        raise ValueError(f"{way.id}: only a pub or an oracle sells a line")
    if (way.buys is None) == (Ask("gold") in way.pack):
        raise ValueError(f"{way.id}: 'buys' and a bare gold go together")
    if way.near is not None and type(way.near) is not int:
        raise ValueError(f"{way.id}: 'near' is a whole number")
    if way.gain_steps is not None and type(way.gain_steps) is not int:
        raise ValueError(f"{way.id}: 'gain_steps' is a whole number")
    if way.depth is not None and (type(way.depth) is not int or way.depth < 1):
        raise ValueError(f"{way.id}: 'depth' is a whole number of levels")
    if way.stock is not None and (way.buys is None or type(way.stock) is not int and way.stock != UNMAPPED):
        raise ValueError(f"{way.id}: 'stock' is a whole number or {UNMAPPED!r}, for what is bought by the piece")
    if type(way.stakes) is not int or way.stakes < 0:
        raise ValueError(f"{way.id}: 'stakes' is a whole number of gold")
    if type(way.prey) is not int or (way.prey > 0) != (way.does == "hunt"):
        raise ValueError(f"{way.id}: 'prey' is a whole number of gold, for a hunt")
    if way.up_to is not None and type(way.up_to) is not int:
        raise ValueError(f"{way.id}: 'up_to' is a whole number")
    for need, amount in (way.brings or {}).items():
        if need not in way.yields or tree.needs[need].counted is None or type(amount) is not int:
            raise ValueError(f"{way.id}: it brings a whole number of a counted need it yields, not {need!r}")
    _known(way.id, "toll", way.risks, TOLLS)
    if way.risks and "gold" not in (way.brings or {}):
        raise ValueError(f"{way.id}: a way with risks says the gold it brings")
    if way.each and (way.each is not True or not any(a.need == "gold" and a.at_least for a in way.pack)):
        raise ValueError(f"{way.id}: 'each' is true or left out, for a way with a price of its own")


def _check_emergency(tree: Tree, e: Emergency) -> None:
    if (e.signal is None) == (e.off is None):
        raise ValueError(f"{e.id}: set off by a signal or by a test, one of the two")
    if e.need is None and not e.ways:
        raise ValueError(f"{e.id}: met by a need, by ways of its own, or by some of the need's")
    if e.signal is not None:
        _known(e.id, "signal", [e.signal], SIGNALS)
    if e.need is not None:
        _known(e.id, "need", [e.need], tree.needs)
    _known(e.id, "way", e.ways, tree.ways)
    for way in e.ways:
        if e.need and e.need not in tree.ways[way].yields:
            raise ValueError(f"{e.id}: its way {way!r} does not yield {e.need!r}")
    if e.best is not None and (e.ways or e.need is None or e.best not in tree.needs[e.need].ways):
        raise ValueError(f"{e.id}: its best way {e.best!r} is none of its need's")
    _check_asks(tree, e.id, e.needs)
    for test in (e.off, e.fill):
        if test:
            _check_test(tree, e.id, test, test.said)


def _sound(tree: Tree, need: Need, asked: tuple[str, ...] = ()) -> bool:
    """It has the last resort, which is taken whatever it needs or packs (it
    settles needs that go in a circle), or a way with no ``needs`` whose
    every packed need is itself sound (or may be lacking), without going round in a circle
    (``asked``: the needs above)."""
    asked = (*asked, need.id)
    return any(
        way.id == LAST_RESORT
        or (not way.needs and all(a.may_lack or a.need not in asked and _sound(tree, tree.needs[a.need], asked) for a in way.pack))
        for way in (tree.ways[w] for w in need.ways)
    )
