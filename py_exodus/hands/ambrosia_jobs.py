"""One trip to Ambrosia: into the whirlpool, and from shrine to shrine, for the Cards and the stats.
The way to each, over land and sea, is Go's."""
from __future__ import annotations

from collections.abc import Callable, Set
from dataclasses import replace

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SIZE
from py_exodus.entities.character import CARD_SLOTS
from py_exodus.entities.stat_targets import BUYING_ORDER, cure_shares
from py_exodus.hands import look_round, sea
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.hands.sea_jobs import to_the_whirlpool
from py_exodus.hands.shops import join_gold
from py_exodus.world.shrine import OFFERING_MOST, POINT, SHRINE_STATS, shrine_stat, welcome

AMBROSIA = MAP_NAME_TO_ID["AMBROSIA"]
SHRINE = "shrine"  # its tile


def visit(order: Order, sight: Sight, chart: Chart) -> Next:
    """There first, by the whirlpool. Then, for any need but a Card, to the
    shrines where one of the living is short of points, in the buying order,
    while there is gold for one; on the trip for the cure, to those that
    bring it first (``_cure``). For a Card, to each whose Card none of the
    living holds, the nearest first. At a shrine every living member without
    its Card searches, and then the gold is given. With no way to one, it
    goes along the waters that lead there for a pirate, whose ship is the
    way (look_round.along_the_water); with none on all their shore the
    shrine is passed over.

    Which shrine is which the Book says (``order.shrines``), or the visit
    finds out: while something is wanted that no shrine known brings, to the
    nearest shrine in sight on the Chart not yet entered, else it looks
    round. At a shrine not known one member searches and one enters and
    offers nothing: the Card found and the welcome say which it is (the
    note ``found``); gold is given only after that. Done when nothing is
    left that it can do; if it did nothing, it says why."""
    if sight.map_id != AMBROSIA:
        return enter(order, sight, chart, SOSARIA) or to_the_whirlpool(order, sight, chart)
    here = (sight.x, sight.y)
    welcomed, heard = order.memory.setdefault("welcomed", []), " ".join(sight.said)
    if chart.tile(AMBROSIA, *here) == SHRINE and any(welcome(stat) in heard for stat in SHRINE_STATS):
        welcomed += [list(here)] * (list(here) not in welcomed)
    known = _known(order)
    card = next((c for c, at in known.items() if at == here), None)
    todo = None if card or chart.tile(AMBROSIA, *here) != SHRINE else _learn(order, sight, known, here)
    known = _known(order)
    card = card or next((c for c, at in known.items() if at == here), None)
    look = _look(order, sight, chart, known) if _unknown(order, sight, known) else None
    unseen = _unseen(order, sight, known) if look else set()
    first = _first(order, sight, chart, known, unseen)
    todo = todo or card and (_search(order, sight, card) or _give(order, sight, chart, card, unseen, first))
    if todo:
        order.memory["served"] = True
        return todo
    served, wanted = order.memory.get("served"), _wanted(order, sight, chart, known, unseen)
    left = [card for card in wanted if _open(order, chart, known, card)]
    if not (wanted or look):
        return Done()
    if _for_stats(order) and not _points(sight):
        return Done() if served else Failed("no gold")
    if left and not (look and first in unseen):
        goals = tuple(left[:1] if _for_stats(order) else left)
        return _to(order, sight, chart, tuple(known[card] for card in goals), " ".join(goals), goals)
    return look or (Done() if served else Failed("no way"))


def _look(order: Order, sight: Sight, chart: Chart, known: dict[str, Square]) -> Walk | None:
    """Where to find a shrine not known which: the nearest seen and not yet
    entered, with no walk to it that found no way; else round, on its land
    and its water. None: nowhere."""
    land, named, passed = chart.land(AMBROSIA), set(known.values()), order.memory.get("passed", ())
    entered = {tuple(at) for at in order.memory["welcomed"]}
    squares = ((i % SIZE, i // SIZE) for i, name in enumerate(land) if name == SHRINE)
    seen = tuple(at for at in squares if at not in named | entered and f"{at[0]},{at[1]}" not in passed)
    if seen:
        return _to(order, sight, chart, seen, "shrines", tuple(f"{x},{y}" for x, y in seen))
    return look_round.about(order, sight, chart)


def _to(order: Order, sight: Sight, chart: Chart, squares: tuple[Square, ...], trip: str, skips: tuple[str, ...]) -> Walk:
    """To the nearest of the shrines on ``squares``; with no way to any, along
    the waters that lead there for a pirate, whose ship is the way; with
    none on all their shore they are passed over."""
    waters = sea.waters_to(chart, AMBROSIA, frozenset(squares), sight.keys > 0)
    along = look_round.along_the_water(order, sight, chart, waters, "shore to " + trip)
    walk = Walk(AMBROSIA, squares, trip=trip, skips=skips)
    return replace(walk, instead=replace(along, skips=skips), skips=()) if along else walk


def _known(order: Order) -> dict[str, Square]:
    """By Card, the square of each shrine known which: the Book's, and those
    this visit has named."""
    named = {kind.split(":")[1]: (x, y) for kind, _, x, y, _ in order.memory.get("found", ()) if kind.startswith("shrine:")}
    return {card: (x, y) for card, (x, y) in order.shrines.items()} | named


def _learn(order: Order, sight: Sight, known: dict[str, Square], here: Square) -> Do | Failed | None:
    """At a shrine not known which: one of the living who lacks a Card
    searches, and the first of them enters and offers nothing. Its Card is
    the one the search gave; when it gave none the searcher had it already,
    so it is theirs whose shrine is not known, if there is just one. So the
    searcher is who holds the fewest such Cards: they tell the most. The
    order remembers who ``searched`` where, and which such Cards they held:
    what was found at another shrine names nothing here. None: it is named
    now, or can't be."""
    living, trial = sight.living, f"search {here}"
    unnamed = {i: m.cards - known.keys() for i, m in enumerate(sight.members, 1)}
    at, who, had = order.memory.get("searched", (None, 0, []))
    if at != list(here) or not order.memory.get("tries", {}).get(f"{trial} by {who}"):
        who = min((i for i, m in living.items() if len(m.cards) < len(CARD_SLOTS)), key=lambda i: len(unnamed[i]), default=0)
        if who:
            order.memory["searched"] = [list(here), who, sorted(unnamed[who])]
            return attempt(order, Do("o", (("other:word", "search"), ("search:member", str(who))), f"{trial} by {who}"))
        had = []  # every one of the living holds all the Cards
    if list(here) not in order.memory["welcomed"]:
        enters = (("shrine:member", str(next(iter(living)))), ("shrine:offer", "0"))
        return attempt(order, Do("e", enters, f"enter {here}"))
    of = unnamed[who or next(iter(living))]
    told = of - set(had) or of
    if len(told) == 1:
        order.memory.setdefault("found", []).append([f"{SHRINE}:{min(told)}", AMBROSIA, *here, 0])
    return None


def _for_stats(order: Order) -> bool:
    return not order.need.startswith("card:")


def _open(order: Order, chart: Chart, known: dict[str, Square], card: str) -> bool:
    """The shrine is known, and it is not passed over (``visit``)."""
    return card in known and card not in order.memory.get("passed", ()) and chart.tile(AMBROSIA, *known[card]) is not None


def _stat(known: dict[str, Square], card: str) -> str:
    """What the shrine sells, as its welcome said (the game's rule by its square)."""
    return shrine_stat(known[card][0])


def _cure(order: Order, sight: Sight, chart: Chart, known: dict[str, Square], unseen: Set[str]) -> dict[str, int]:
    """On the trip for the cure (user, 2026-12-21: as early as possible), the
    points that still bring it the soonest, at the shrines open to it, or
    still to be found: as many as the gold in hand buys, two stats raised
    together (``cure_shares``)."""
    if order.need != "cure_learnt":
        return {}
    stats = {_stat(known, card) for card in known if _open(order, chart, known, card)} | unseen
    wanted = {stat: n for m in sight.living.values() for stat, n in m.cure.items() if stat in stats}
    return cure_shares(wanted, _points(sight))


def _turn(cure: dict[str, int]) -> Callable[[str], tuple[bool, int]]:
    """When a stat is bought: the cure's first, then by the buying order."""
    return lambda stat: (stat not in cure, BUYING_ORDER.index(stat))


def _wanted(order: Order, sight: Sight, chart: Chart, known: dict[str, Square], unseen: Set[str]) -> list[str]:
    """The shrines known there is something to do at, in order, by their Cards."""
    if _for_stats(order):
        short, turn = _short(sight), _turn(_cure(order, sight, chart, known, unseen))
        return sorted((c for c in known if _stat(known, c) in short), key=lambda c: turn(_stat(known, c)))
    return [card for card in known if not any(card in m.cards for m in sight.living.values())]


def _first(order: Order, sight: Sight, chart: Chart, known: dict[str, Square], unseen: Set[str]) -> str | None:
    """On a trip for stats, the stat to buy next: of those short at a shrine
    open to the party or still to be found."""
    if not _for_stats(order):
        return None
    sold = {_stat(known, card) for card in known if _open(order, chart, known, card)} | unseen
    return min(_short(sight) & sold, key=_turn(_cure(order, sight, chart, known, unseen)), default=None)


def _unknown(order: Order, sight: Sight, known: dict[str, Square]) -> bool:
    """Something is wanted that no shrine known brings."""
    if _for_stats(order):
        return bool(_unseen(order, sight, known))
    return any(c not in known and not any(c in m.cards for m in sight.living.values()) for c in CARD_SLOTS)


def _unseen(order: Order, sight: Sight, known: dict[str, Square]) -> set[str]:
    """The stats short that no shrine known sells."""
    return _short(sight) - {_stat(known, card) for card in known} if _for_stats(order) else set()


def _short(sight: Sight) -> set[str]:
    return {stat for m in sight.living.values() for stat in m.short}


def _points(sight: Sight) -> int:
    return sight.gold // POINT


def _search(order: Order, sight: Sight, card: str) -> Do | Failed | None:
    """The first of the living without the Card searches; None: all have it."""
    who = next((str(i) for i, m in sight.living.items() if card not in m.cards), None)
    return who and attempt(order, Do("o", (("other:word", "search"), ("search:member", who)), f"{card} for {who}"))


def _give(order: Order, sight: Sight, chart: Chart, card: str, unseen: Set[str], first: str | None) -> Do | Failed | None:
    """All the gold to the one furthest short of the shrine's stat (while the
    cure is to be bought, to the one it comes by, for that alone), who
    gives it in one visit: a digit at a time, as it asks again after each. No
    more than they are short: the shrine keeps what the race can't use.
    None: nobody is short, there is no gold for a point, it is wanted for
    the cure at another shrine, or for a stat to buy ``first`` at a shrine
    still to be found."""
    known = _known(order)
    if not _for_stats(order) or first in unseen and first != _stat(known, card):
        return None
    stat, cure = _stat(known, card), _cure(order, sight, chart, known, unseen)
    short = {i: cure.get(stat, 0) * (stat in m.cure) if cure else m.short.get(stat, 0) for i, m in sight.living.items()}
    who = max(short, key=short.__getitem__)
    points = min(short[who], _points(sight))
    if not points:
        return None
    whole, rest = divmod(points, OFFERING_MOST)
    digits = [OFFERING_MOST] * whole + [rest] * (rest > 0)
    answers = ("shrine:member", str(who)), *(("shrine:offer", str(n)) for n in digits)
    offering = Do("e", answers, f"{short[who]} {stat} for {who}")
    return join_gold(order, sight, who, points * POINT) or attempt(order, offering)
