"""The moongates: a way over the land that takes one or several, when the party
may stand on a site, and what a gate in sight may show it. It presses
nothing, and what it learns of the sites is the Book's (``note``).

What the moons say. The two moons on the panel fix the phase (world/moons).
They do not show how many turns of it have gone, so after the next turn it
is this phase or the one that follows. The party stands on a site only while
neither of the two would carry it anywhere but where it is going
(``may_stand``), and beside it else; and beside it too until the gate is
nearly due (``early``; user, 2026-12-27). A gate that is neither the first nor the last of its
site's in a round of the moons can't be told from its neighbours in time,
and is no way (``carried``).

From a site the gates lead to three numbers at most (``web``), so the party
knows the way between any two numbers before it has seen either site. A way
takes as many gates as it needs, on foot or on a horse: by land to the first
site (from a ship, or on foot on its square, ashore first), by land from the last or in a ship that lies by that land, both known,
and between two by land or by waiting where it landed. With no other way at all,
it goes to a site with a ship that lies by the land it is on. It is a route with the square each gate leads to after its
site's; for a site known only by its number, ``unseen`` stands there. The
party learns its square as it lands, and the way is worked out again.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from functools import cache, lru_cache, partial
from heapq import heappop, heappush
from itertools import count as counting, pairwise
from types import MappingProxyType
from typing import NamedTuple

from py_exodus.constants import MOON_FACES, SOSARIA, Transport, sosaria_offset
from py_exodus.hands import sea
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import Sight
from py_exodus.hands.route import Route, Step, Ways
from py_exodus.hands.sea import afloat, lands
from py_exodus.quest.book import Book
from py_exodus.quest.view import Spot
from py_exodus.world import moons

Sites = Mapping[int, Square]  # by the number of the moon's phase
Hop = tuple[Step, Step]  # a gate's site, and where it leads: squares, or ``unseen``
Walks = Iterable[tuple[int, Route]]  # the walk to each site, by its number
#: The turns the gate of a site stands open, once in a round of the moons.
OPEN = moons.CYCLE // MOON_FACES
_NUMBERS = frozenset(range(MOON_FACES))
_COUNTS = range(moons.TURNS_PER_PHASE)  # the turns gone of a phase, which the moons don't show
_HERE = Route((), 0)  # no walk at all
#: By where they start, the squares never to step on, the ships (None: none is boarded), and the craft.
Begun = dict[tuple[Square, Set[Square], Set[Square] | None, str], Ways]


def note(sight: Sight, book: Book, was: Sight | None = None) -> None:
    """A gate that stands open in sight is known from now on, with its
    number: Trammel's. And a party carried off by a gate since ``was``, the
    look before, stands on the site of the number Felucca showed then. A key
    takes a turn, and a fight one more that no look here sees, before the
    carry or after it: so the moons were those of this look or of the last.
    If both can have carried it here nothing is learnt, never a guess: the
    number comes when that site's gate stands in sight. That the moons link
    the sites so, the party knows from the start (user, 2026-12-21): of any
    two sites it knows, it knows the way between."""
    if sight.place != "surface" or sight.map_id != SOSARIA:
        return
    if at := opened(sight):
        book.add_gate(sight.moons[0], Spot(SOSARIA, *at), sight.turn)
    if was is None or (was.place, was.map_id) != ("surface", SOSARIA) or sight.turn - was.turn > 2:
        return
    left, here = (was.x, was.y), (sight.x, sight.y)
    if _apart(left, here) > 1 and sight.craft != Transport.SHIP:  # aboard, the yell past the serpent does it too
        table, shown = sites(book, SOSARIA), {sight.moons, was.moons if sight.turn - was.turn == 2 else sight.moons}
        numbers = {pair[1] for pair in shown if _may_carry(table, pair, left, here)}
        if len(numbers) == 1:
            book.add_gate(*numbers, Spot(SOSARIA, *here), sight.turn)


def _may_carry(table: Sites, shown: tuple[int, int], left: Square, here: Square) -> bool:
    """Whether the gate under the moons ``shown`` may have carried a party
    from ``left``, or a step from it, to ``here``, by the sites it knows."""
    (from_, to), known = shown, table.values()
    begins = _apart(table[from_], left) <= 1 if from_ in table else left not in known
    ends = table[to] == here if to in table else here not in known
    return from_ != to and begins and ends


def _apart(a: Square, b: Square) -> int:
    return max(map(abs, sosaria_offset(a, b)))


def sites(book: Book, map_id: int) -> Sites:
    """The sites the party knows of: Sosaria's, by number."""
    return {n: (spot.x, spot.y) for n, spot in book.gates().items()} if map_id == SOSARIA else {}


@cache
def web() -> Mapping[int, tuple[int, ...]]:
    """By each site's number, those its gates lead to, by the moons' rule."""
    shown = sorted(map(moons.phases, range(moons.PHASES)))
    return MappingProxyType({n: tuple(f for t, f in shown if t == n != f) for n in sorted(_NUMBERS)})


def unseen(number: int) -> str:
    """What stands in a route for the site of that number while its square is
    not known: the party waits there for the next gate."""
    return f"gate {number}"


def _whole(table: Sites) -> dict[int, Step]:
    """Every site by its number, those not known as ``unseen``."""
    return {n: table.get(n, unseen(n)) for n in sorted(_NUMBERS)}


def _numbered(table: Sites, hop: Hop) -> tuple[int, int]:
    number = {at: n for n, at in _whole(table).items()}
    return number[hop[0]], number[hop[1]]


# --- when a gate carries the party ---------------------------------------------


def _safe(site: int, wanted: Set[int], phase: int) -> bool:
    """Whether a party on the site when the next turn ends is carried to no
    number but a ``wanted`` one: it is in the ``phase`` shown then, or the next."""
    shown = (moons.phases(p % moons.PHASES) for p in (phase, phase + 1))
    return all(trammel != site or felucca == site or felucca in wanted for trammel, felucca in shown)


@cache
def _late(site: int, wanted: frozenset[int], clock: int) -> int | None:
    """The turns a party waits by the site for a gate to one of ``wanted``,
    when its walk's last turn begins at ``clock``, a turn of the moons' round.
    None: it never may stand there when such a gate opens."""
    for late in range(moons.CYCLE):
        shown, then = ((clock + late + n) // moons.TURNS_PER_PHASE % moons.PHASES for n in (0, 1))
        trammel, felucca = moons.phases(then)
        if trammel == site != felucca and felucca in wanted and _safe(site, wanted, shown):
            return late
    return None


def _turn(site: int, wanted: frozenset[int], clock: int, walk: int) -> int | None:
    """The turn, counted from ``clock``, on which the gate carries a party
    that has ``walk`` turns to the site."""
    first = max(walk, 1)
    late = _late(site, wanted, (clock + first - 1) % moons.CYCLE)
    return None if late is None else first + late


def _clock(phase: int, count: int) -> int:
    return phase * moons.TURNS_PER_PHASE + count


def may_stand(table: Sites, hop: Hop, phase: int) -> bool:
    """Whether a party that is on the site when the next turn ends goes
    nowhere but where it wants to, by the ``phase`` the moons show. A site
    not known is somewhere else."""
    site, to = _numbered(table, hop)
    return _safe(site, {to}, phase)


def carried(table: Sites, hop: Hop, phase: int, walk: int) -> int | None:
    """The turn, counted from now, on which the gate carries a party that has
    ``walk`` turns to its site: the latest, over the counts the moons don't
    show. None: it never may stand there when the gate opens."""
    site, to = _numbered(table, hop)
    turns = [_turn(site, frozenset({to}), _clock(phase, count), walk) for count in _COUNTS]
    return None if None in turns else max(turns)


# --- a gate to a number with no known site ----------------------------------------


def may_try(table: Sites, site: int, phase: int) -> bool:
    """``may_stand`` turned round, for a party that wants to see where the
    gates of the site numbered ``site`` lead: whether the next turn carries
    it to no site it knows."""
    return _safe(site, _NUMBERS.difference(table), phase)


def _unknown(table: Sites, site: int) -> frozenset[int]:
    """The numbers a gate of ``site`` may lead to whose site is not known."""
    return _NUMBERS.difference(table, {site})


def news(table: Sites, site: int, phase: int, walk: int, last: int | None = None) -> frozenset[tuple[int, int]]:
    """When a gate of the site numbered ``site`` may carry a party that has
    ``walk`` turns to it to a number whose site is not known: the turn,
    counted from now, and the phase then, for each count the moons don't
    show. None is later than ``last`` turns (none given: than a whole round of
    the moons after the walk); empty: no gate will."""
    last = walk + moons.CYCLE if last is None else last
    unknown = _unknown(table, site)
    turns = {(_turn(site, unknown, _clock(phase, count), walk), count) for count in _COUNTS}
    return frozenset((t, moons.phase_after(phase, count, t)) for t, count in turns if t is not None and t <= last)


def opened(sight: Sight) -> Square | None:
    """Where a gate stands open in sight, on Sosaria: there is only ever one."""
    if sight.place != "surface" or sight.map_id != SOSARIA:
        return None
    return next((at for at, name in sight.seen.items() if name == "moongate"), None)


def in_sight(
    sight: Sight, chart: Chart, table: Sites, ships: Set[Square] = frozenset(), word: str = ""
) -> frozenset[tuple[int, int]]:
    """``news`` of the gate that stands open in sight, while it stands open,
    for a party that goes there by land or with one of ``ships`` (and the
    ``word`` it may have heard)."""
    site, here = opened(sight), (sight.x, sight.y)
    if site is None or not _unknown(table, sight.moons[0]):
        return frozenset()
    way = _HERE if site == here else way_over(sight, chart, here, chart.beside(SOSARIA, {site}), ships=ships, word=word)
    if way is None:
        return frozenset()
    trammel, _ = sight.moons
    return news(table, trammel, sight.phase, len(way.squares) + (site != here), OPEN)


# --- the ways ----------------------------------------------------------------------


class _Landing(NamedTuple):
    """Where one of the gates of a way leads."""

    steps: int  # what the way there counts for, with the longest wait
    number: int
    squares: tuple[Step, ...]  # the way there, this landing its last
    turns: tuple[int, ...]  # how long it takes, by the count the moons don't show


def _landings(table: Sites, phase: int, start: Walks, walks: Callable[[int], Walks]) -> Iterator[_Landing]:
    """Every number the gates take the party to, the cheapest way to each,
    the nearest first. ``start``: the walks to the sites it can set out from;
    ``walks``: those from where it lands to the sites it can go on by."""
    squares, done, queue, order = _whole(table), set(), [], counting()

    def set_out(at: _Landing, walks: Walks) -> None:
        for (site, walk), to in ((leg, to) for leg in walks for to in web()[leg[0]] if to not in done):
            clocks = [_clock(phase, count) + gone for count, gone in enumerate(at.turns)]
            turns = [_turn(site, frozenset({to}), clock, len(walk.squares)) for clock in clocks]
            if None in turns:
                continue
            then = tuple(gone + turn for gone, turn in zip(at.turns, turns))
            toll = at.steps - max(at.turns) + walk.steps - len(walk.squares)  # beyond a step for each turn
            landing = _Landing(toll + max(then), to, (*at.squares, *walk.squares, squares[to]), then)
            heappush(queue, (landing.steps, next(order), landing))

    set_out(_Landing(0, -1, (), (0,) * len(_COUNTS)), start)
    while queue:
        *_, landing = heappop(queue)
        if landing.number not in done:
            done.add(landing.number)
            yield landing
            set_out(landing, walks(landing.number))


@cache
def turns_home(landed: int, homes: frozenset[int], phase: int) -> int | None:
    """The turns from the landing on the number ``landed``, in that
    ``phase``, back to one of ``homes``, by the moons' rule alone: it waits
    where each gate sets it down, and asks no square of any. Of the ways, the
    one whose longest, over the counts the moons don't show, is the shortest:
    it can't tell them apart. None: no way (there is none such)."""
    if landed in homes:
        return 0
    landings = _landings({}, phase, ((landed, _HERE),), lambda number: ((number, _HERE),))
    return next((landing.steps for landing in landings if landing.number in homes), None)


def home(chart: Chart, table: Sites, grocers: Set[Square]) -> frozenset[int]:
    """The numbers of the sites on a land with one of ``grocers``, the gates
    of the towns that have one."""
    on = lands(chart, SOSARIA)
    fed = {on[at] for at in grocers if at in on}
    return frozenset(n for n, at in table.items() if on.get(at) in fed)


def way(
    chart: Chart, look: Callable[..., Route | None], start: Square, goals: Set[Square], *, aboard: bool,
    ships: Set[Square], table: Sites, phase: int,
) -> Route | None:  # fmt: skip
    """The way there: by land if there is any, and from aboard by ship; else
    the cheapest by ship or by the gates, a turn of waiting for a gate counted as a
    step; with none of these, by a ship to a gate and on (discovery seeds 1305
    and 93, 2026-12-26). ``look(start, goals, last, ships)`` finds the cheapest without a
    gate, never on from one of ``last``; with no ``ships`` (None), in the craft it is in,
    or the ``craft`` given."""
    as_it_is = look(start, goals, frozenset(), ships if aboard else None)
    if as_it_is:
        return as_it_is
    by_sea = look(start, goals, frozenset(), ships) if ships and not aboard else None
    ends = goals | chart.beside(SOSARIA, ships) if ships else goals  # the last gate's land has one of these
    by_gates = _by_gates(chart, look, start, goals, table, phase, ships, aboard) if linked(chart, table, start, ends) else None
    if by_sea or by_gates or not ships or not linked(chart, table, start, ends, ships):
        return min(filter(None, (by_sea, by_gates)), key=lambda route: route.steps, default=None)
    return _by_gates(chart, look, start, goals, table, phase, ships, aboard, ships)


def way_over(
    sight: Sight, chart: Chart, start: Square, goals: Set[Square], fire: frozenset[Square] = frozenset(),
    ships: Set[Square] = frozenset(), sites: Sites = MappingProxyType({}), begun: Begun | None = None,
    word: str = "", closed: frozenset[Square] = frozenset(),
) -> Route | None:  # fmt: skip
    """The way over Sosaria from ``start`` to one of ``goals``, as the hands
    would go (``way``): by land if there is any way by land, else with one
    of ``ships`` or by the gates of ``sites``. ``fire``: ``under_fire(sight,
    chart)``, worked out once for all the walks from where the party stands;
    ``begun``: the ways looked for on those walks, for the next to go on with.
    ``word``: what is yelled past the serpent, once heard (route.yells).
    ``closed``: squares no way is over."""
    ships, begun = frozenset(ships), {} if begun is None else begun

    def look(
        start: Square, goals: Set[Square], last: Set[Square], ships: Set[Square] | None, craft: str = sight.craft
    ) -> Route | None:
        if ships is None and apart(chart, start, goals):
            return None
        if (start, last, ships, craft) not in begun:
            terms = {"craft": craft, "blocked": closed, "last": last, "fire": fire, "ships": ships, "marks": sight.marks,
                     "word": word}  # fmt: skip
            begun[start, last, ships, craft] = Ways(chart, SOSARIA, start, **terms)
        return begun[start, last, ships, craft].to(goals)

    aboard, phase = sight.craft == Transport.SHIP, sight.phase
    return way(chart, look, start, goals, aboard=aboard, ships=ships, table=sites, phase=phase)


def apart(chart: Chart, start: Square, goals: Iterable[Square]) -> bool:
    """Whether none of ``goals`` is on the land of Sosaria that ``start`` is
    on: known without walking all over that land. False on the water."""
    on = lands(chart, SOSARIA)
    return start in on and on[start] not in map(on.get, goals)


def linked(chart: Chart, table: Sites, start: Square, goals: Set[Square], sails: Set[Square] = frozenset()) -> bool:
    """Whether the gates lead from the land ``start`` is on, or one the ships
    of ``sails`` take it to (``_ashore``), to one with a goal: each has a site
    that is known. From any number they lead to all."""
    if not table:
        return False
    on = lands(chart, SOSARIA)
    known = {on.get(at) for at in table.values()} - {None}
    return not known.isdisjoint(_ashore(chart, start, sails)) and not known.isdisjoint(on.get(at) for at in goals)


def has_ship(sight: Sight, chart: Chart, book: Book) -> bool:
    """The party has a ship: at hand (``sea.has_ship``), or one it knows of
    lies by a land the gates lead to, as the way there goes (``way_over``)."""
    if sea.has_ship(sight, chart, book):
        return True
    start = (sight.x, sight.y) if sight.map_id == SOSARIA else next(iter(chart.ways_in(sight.map_id)), None)
    known = sea.ships(book, SOSARIA)
    return bool(start and known) and linked(chart, sites(book, SOSARIA), start, chart.beside(SOSARIA, known))


def cut_off(chart: Chart, table: Sites, at: Square, grounds: Set[Square]) -> bool:
    """On an isle: no way by land or by the moongates from ``at`` to any of
    the hunting ``grounds``, so that only a ship leads off it. With none of
    them known it can't be told, and nothing is one."""
    on = lands(chart, SOSARIA)
    by_land = at in on and on[at] in map(on.get, grounds)
    return bool(grounds) and not by_land and not linked(chart, table, at, grounds)


def _ashore(chart: Chart, start: Square, sails: Set[Square] = frozenset()) -> set[Square]:
    """The land ``start`` is on, as ``lands`` has it, and those that the ships
    of ``sails`` that lie by it can sail to. A party on the water, aboard or on
    foot on a ship's square, has every land it can step onto from there or sail to."""
    on = lands(chart, SOSARIA)
    if not afloat(chart, SOSARIA, start):
        moored = (ship for ship in sails if on[start] in map(on.get, chart.beside(SOSARIA, {ship})))
        return {on[start]}.union(*(_ashore(chart, ship) for ship in moored))
    shores = _shores(chart, chart.land(SOSARIA))
    if start not in shores:
        sea = chart.walks(SOSARIA, {start}, Transport.SHIP)
        touched = {on[at] for at in chart.beside(SOSARIA, sea) if at in on}
        # The same from every square of that sea, but one the party can't sail on from.
        away, open_ = chart.away_squares(SOSARIA), chart.open_squares(SOSARIA, Transport.SHIP)
        whole = start in open_ and start not in away
        shores.update(dict.fromkeys(sea - away.keys() if whole else {start}, touched))
    return shores[start]


@lru_cache(maxsize=2)
def _shores(chart: Chart, land: tuple[str | None, ...]) -> dict[Square, set[Square]]:
    """By square of the water, the lands its sea touches, as ``_ashore`` has
    worked it out for ``land``, the map as it is known: once for each sea."""
    return {}


def _by_gates(
    chart: Chart, look: Callable[..., Route | None], start: Square, goals: Set[Square], table: Sites, phase: int,
    ships: Set[Square], aboard: bool, sails: Set[Square] = frozenset(),
) -> Route | None:  # fmt: skip
    """The cheapest way by the gates, however many, and from the last by land
    or, where there is no way by land, with one of ``ships`` that lies by the
    land it leads to. To a gate it goes by land, or with one of ``sails``. No
    other site is walked over on the way to one: a gate might open there."""
    on = lands(chart, SOSARIA)
    moored = {on.get(at) for at in chart.beside(SOSARIA, ships)} - {None} if ships else set()

    sites = frozenset(table.values())
    landed = partial(look, craft=Transport.FOOT) if aboard else look  # no gate takes the ship along

    def walks(at: Square, look: Callable[..., Route | None] = landed) -> Walks:
        ashore, by = _ashore(chart, at, sails), ships if afloat(chart, SOSARIA, at) else sails or None  # from the water it may sail ashore
        near = {n: site for n, site in table.items() if on.get(site) in ashore}
        found = ((n, look(at, {site}, sites, by)) for n, site in near.items())  # one search for them all
        return [(n, walk) for n, walk in found if walk]

    best = None
    for landing in _landings(table, phase, walks(start, look), lambda n: walks(table[n]) if table.get(n) in on else ((n, _HERE),)):
        if best and landing.steps >= best.steps:
            break
        site = table.get(landing.number)
        beyond = landed(site, goals, frozenset(), None) if site else None
        if site and not beyond and on.get(site) in moored:
            beyond = landed(site, goals, frozenset(), ships)
        if beyond and (best is None or landing.steps + beyond.steps < best.steps):
            best = Route((*landing.squares, *beyond.squares), landing.steps + beyond.steps)
    return best


def _hops(table: Sites, squares: Sequence[Step]) -> list[tuple[int, Hop]]:
    """The gates a way takes, with the square it starts from, each with the
    turns of the walk to its site. No two sites are a step apart."""
    every, found, since = set(_whole(table).values()), [], 0
    for i, hop in enumerate(pairwise(squares)):
        if every.issuperset(hop):
            found.append((i - since, hop))
            since = i + 1
    return found


def taken(table: Sites, squares: Sequence[Step]) -> Hop | None:
    """The first gate a way takes, with the square it starts from; None: it
    takes none."""
    return next((hop for _, hop in _hops(table, squares)), None)


def wait(table: Sites, squares: Sequence[Step], phase: int) -> int:
    """The turns such a way takes beyond one for each square: those it waits,
    the most over the counts the moons don't show."""
    hops, waits = _hops(table, squares), []
    for count in _COUNTS:
        turns = 0
        for walk, hop in hops:
            site, to = _numbered(table, hop)
            turns += _turn(site, frozenset({to}), _clock(phase, count) + turns, walk)
        waits.append(turns - sum(walk + 1 for walk, _ in hops))
    return max(waits)


def length(table: Sites, start: Square, route: Route, phase: int) -> int:
    """The turns of a way over Sosaria from ``start``, its waits for gates too."""
    return len(route.squares) + wait(table, (start, *route.squares), phase)


def early(table: Sites, squares: Sequence[Step], phase: int, more: int = 0) -> bool:
    """Whether the first gate of such a way is not due yet: a party with ``more``
    steps to go than it has would catch the same gate if it set out as the
    next phase of the moons shows. False too for a way with no gate."""
    hop = taken(table, squares)
    if hop is None:
        return False
    walk, (site, to) = squares.index(hop[0]) + more, _numbered(table, hop)
    turn = partial(_turn, site, frozenset({to}), walk=walk)
    then = turn(_clock((phase + 1) % moons.PHASES, 0))
    # Whatever the count the moons don't show: a whole round apart is another gate.
    return then is not None and all(turn(_clock(phase, count)) == moons.TURNS_PER_PHASE - count + then for count in _COUNTS)
