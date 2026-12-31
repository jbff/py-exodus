"""The party's notebook: what it knows and where, and nothing else.

The planner can only do what the notebook holds. A walkthrough game starts
with it full (``fill.everything``); a discovery game starts almost empty
(``fill.new``: only where to hunt, which is no secret of the game's) and the
party adds to it as it sees things.

Spots are kept in the order they were added, so a book reads the same from
run to run. A spot crossed off never comes back.

Finding out has an end, and whoever carries the errands out must write it
down: each of the ``OPEN_KINDS``, and a ``pub``, an ``oracle``, the
``circle`` and ``dawn``, is crossed off as soon as it has no more to tell.
All pubs sell the same lines, and all oracles theirs, so when the last line
of the one or the other is heard every one of them is. The ``circle`` is crossed off too when somebody else
has told what is heard there. The planner goes back to what is not crossed
off, and pays again.

The ships the party has seen lying empty are kept by map. A ship may be back
where one was struck out, so they are no kind of spot. Nor is where a pirate
is now: the spots of the kind ``pirate`` are where each lies as the party
arrives, the same at every visit.
"""
from __future__ import annotations

from collections.abc import Collection

from py_exodus.constants import MOON_FACES
from py_exodus.entities.upkeep import lines_sold
from py_exodus.quest import clues
from py_exodus.quest.view import EXOTIC_KINDS, Spot
from py_exodus.special_commands import DIGS

#: The kind of spot that is a hunting circuit.
GROUND = "ground"
#: And of one along the coast, walked to find a pirate's ship.
COAST = "coast"
#: The kind of a town's gate on Sosaria.
TOWN = "town"
#: Where each Exotic is dug up, by the kind of spot: a square of Sosaria.
DIG_SITES = {f"dig:{piece}": square for piece, square in zip(EXOTIC_KINDS, DIGS)}
#: The kinds of the moongates' sites, by number: the face of Trammel at which
#: a site's gate stands open, and of Felucca at which another leads to it.
MOONGATES = tuple(f"moongate:{n}" for n in range(MOON_FACES))
#: The parts of Sosaria not looked over yet, on foot and by ship: each a
#: spot at its middle, as big as the tree's ``region`` says.
UNSEEN, UNSEEN_SEA = "unseen", "unseen_sea"
#: A moongate's site whose gates lead to a number whose site is not known.
UNSTEPPED = "unstepped"
#: A town or a dungeon where a clue sends the party (clues.SENDS), till what it is to find out about there is known.
TOLD = "told"
#: Every kind of spot. ``castle`` is the Castle of Death, ``circle`` the Circle
#: of Light, ``ground`` a hunting circuit of Sosaria, at its first waypoint,
#: ``pirate`` one of a map where none comes but those that are always there,
#: ``shrine`` a shrine of Ambrosia seen and not yet known which, ``in_circle``
#: one of those who stand round the Circle of Light, till all are found.
SPOT_KINDS = (
    TOWN, GROUND, COAST, "dungeon", "castle", "dawn", "lord_british", "time_lord", "circle",
    "grocer", "healer", "guild", "weapons", "armour", "pub", "oracle",
    "fountain:heal", "fountain:cure", "fountain:poison", "fountain:acid",
    "rod:kings", "rod:fire", "rod:force", "rod:snake",
    "shrine:love", "shrine:sol", "shrine:moons", "shrine:death", "shrine",
    *DIG_SITES, "serpent", "whirlpool", "pirate", *MOONGATES, "in_circle", TOLD,
    "untalked", "locked", "walled_in", "unasked", UNSEEN, UNSEEN_SEA, "unexplored", "undelved", "isle", UNSTEPPED,
)  # fmt: skip
#: Those where there is still something to find out, each crossed off when
#: there is not; the walkthrough has none. ``untalked`` is a town the party
#: knows and has not talked its way through, ``locked`` one where those left
#: are behind locked doors, ``walled_in`` Dawn once a wizard was seen there
#: whom others wall in, till he is heard, ``unasked`` Lord British until the Mark of Kings
#: is known, whoever tells of it. ``unseen`` is a part of Sosaria not looked
#: over yet, ``unseen_sea`` the same for what only a ship gets to.
#: ``unexplored`` is a dungeon whose top levels (the tree's line
#: ``top_levels``) have not all been looked over, ``undelved`` the same of
#: those below. ``isle`` is a square of a land seen whole that may hide an
#: Exotic, once "dig on isles" is heard; ``unstepped`` a moongate's site whose
#: gates lead to a number whose site is not known.
OPEN_KINDS = SPOT_KINDS[SPOT_KINDS.index("untalked"):]
#: What each of the four who stand round the Circle of Light says: the clue
#: table's line that tells of the circle and nothing else.
CIRCLE_SAID = next(frag for frag, facts in clues.CLUES if facts == ("circle",))
#: And what the wizard says whom two others wall in at Dawn.
ISLES_SAID = next(frag for frag, facts in clues.CLUES if facts == ("dig_isles",))
#: The writing that warns of the fountains of its level.
DRINK_SAID = next(frag for frag, facts in clues.CLUES if facts == ("dont_drink",))



class Book:
    #: The kinds of the parts of Sosaria not looked over yet, here too for the
    #: hands, which import nothing of the quest but Spot and Book.
    UNSEEN, UNSEEN_SEA = UNSEEN, UNSEEN_SEA
    CIRCLE_SAID, ISLES_SAID, DRINK_SAID = CIRCLE_SAID, ISLES_SAID, DRINK_SAID

    def __init__(self) -> None:
        self.facts: set[str] = set()
        self.changes = 0
        self._spots: dict[str, list[Spot]] = {}
        self._crossed: dict[str, list[Spot]] = {}
        self._ships: dict[int, list[Spot]] = {}  # by map
        self._pirates: dict[int, list[Spot]] = {}  # by map, those left on this visit; none for a map not seen on it
        #: By town (its map), those known by their number there: who has been
        #: heard, and who has come at the party to fight. Not among the changes.
        self._heard_in: dict[int, set[int]] = {}
        self._foes: dict[int, set[int]] = {}
        #: By town as well, the squares looked over, and where each who can be
        #: talked to was first seen, by their number; and of this visit, the
        #: squares looked over: a save begins those anew. Where each is now is
        #: not the Book's: the hands know, while they are in the town.
        self._looked: dict[int, set[tuple[int, int]]] = {}
        self._met: dict[int, dict[int, tuple[int, int]]] = {}
        self._looked_now: dict[int, set[tuple[int, int]]] = {}
        self._sought: dict[int, set[int]] = {}
        #: The lines heard at the pubs and at the oracles, by the price of each. Not among the changes.
        self._lines: dict[str, set[int]] = {}
        #: By fact, the line it was heard in, where and at which turn; and by
        #: kind and spot, the turn it was first written. Not among the changes.
        self.heard: dict[str, tuple[str, Spot | None, int]] = {}
        self._seen: dict[tuple[str, Spot], int] = {}

    def knows(self, *facts: str) -> bool:
        return all(f in self.facts for f in facts)

    def learn(self, fact: str, line: str = "", at: Spot | None = None, turn: int = 0) -> bool:
        """True when the fact is new; then it is kept with the ``line`` it
        was heard in, where and when, if a line is given."""
        if fact in self.facts:
            return False
        self.facts.add(fact)
        self.changes += 1
        if line:
            self.heard[fact] = (line, at and Spot(*at), turn)
        return True

    def spots(self, kind: str) -> tuple[Spot, ...]:
        return tuple(self._spots.get(kind, ()))

    def towns(self) -> frozenset[tuple[int, int]]:
        """Where on Sosaria each town or castle known that is a shelter is entered."""
        return frozenset((at.x, at.y) for at in self.spots(TOWN))

    def grounds(self) -> frozenset[tuple[int, int]]:
        """Where on Sosaria each hunting circuit known begins."""
        return frozenset((at.x, at.y) for at in self.spots(GROUND))

    def crossed(self, kind: str) -> tuple[Spot, ...]:
        """Those of the kind crossed off."""
        return tuple(self._crossed.get(kind, ()))

    def add(self, kind: str, spot: Spot, turn: int | None = None) -> bool:
        """True when the spot is new (not held, not crossed off); then the
        ``turn`` it was seen at is kept, if one is given."""
        spot = Spot(*spot)
        if spot in self._spots.get(kind, ()) or spot in self._crossed.get(kind, ()):
            return False
        self._spots.setdefault(kind, []).append(spot)
        self.changes += 1
        if turn is not None:
            self._seen[kind, spot] = turn
        return True

    def seen_at(self, kind: str, spot: Spot) -> int | None:
        """The turn the spot was first written; None: not kept."""
        return self._seen.get((kind, Spot(*spot)))

    def cross_off(self, kind: str, spot: Spot) -> None:
        """Strike a spot out for good: it is not held and cannot be added."""
        spot = Spot(*spot)
        crossed = self._crossed.setdefault(kind, [])
        if spot in crossed:
            return
        crossed.append(spot)
        held = self._spots.get(kind, [])
        if spot in held:
            held.remove(spot)
        self.changes += 1

    def add_gate(self, number: int, spot: Spot, turn: int | None = None) -> bool:
        """The site of the moongate of that number."""
        return self.add(MOONGATES[number], spot, turn)

    def gates(self) -> dict[int, Spot]:
        """The sites of the moongates it knows, by number."""
        return {n: spots[0] for n, kind in enumerate(MOONGATES) if (spots := self.spots(kind))}

    def heard_in(self, map_id: int) -> frozenset[int]:
        """Who has been talked to in the town: nobody is twice."""
        return frozenset(self._heard_in.get(map_id, ()))

    def note_heard(self, map_id: int, who: Collection[int]) -> None:
        self._heard_in.setdefault(map_id, set()).update(who)

    def foes(self, map_id: int) -> frozenset[int]:
        """Who has come at the party in the town, and would again."""
        return frozenset(self._foes.get(map_id, ()))

    def note_foe(self, map_id: int, who: int) -> None:
        self._foes.setdefault(map_id, set()).add(who)

    def lines(self, seller: str) -> frozenset[int]:
        """The lines heard at the pubs, or at the oracles, by their price: none is bought twice."""
        return frozenset(self._lines.get(seller, ()))

    def note_line(self, seller: str, price: int) -> None:
        self._lines.setdefault(seller, set()).add(price)

    def next_line(self, seller: str) -> int:
        """The price of the cheapest line not heard; 0: all are."""
        return next((price for price in lines_sold(seller) if price not in self.lines(seller)), 0)

    def looked(self, map_id: int) -> frozenset[tuple[int, int]]:
        """The squares of the town that have been in sight, on any visit."""
        return frozenset(self._looked.get(map_id, ()))

    def looked_now(self, map_id: int) -> frozenset[tuple[int, int]]:
        """Those that have been in sight on this visit."""
        return frozenset(self._looked_now.get(map_id, ()))

    def unheard(self, map_id: int) -> dict[int, tuple[tuple[int, int], bool]]:
        """Of each met there who is still to be talked to: where they were
        first seen, and whether that square is still to be looked at for them."""
        over, sought = self.heard_in(map_id) | self.foes(map_id), self._sought.get(map_id, ())
        return {who: (at, who not in sought) for who, at in self._met.get(map_id, {}).items() if who not in over}

    def note_look(self, map_id: int, seen: Collection[tuple[int, int]], folk: dict[int, tuple[int, int]]) -> None:
        """The squares in sight in the town, and who stands there to be talked
        to, in sight or where the party takes them to be (hands/known.py).
        Nobody met is forgotten: where each was first seen is kept, and one of
        whom no more is known is looked for there, till it is seen without
        them; then wherever the party has not looked on this visit."""
        for page in (self._looked, self._looked_now):
            page.setdefault(map_id, set()).update(seen)
        met = self._met.setdefault(map_id, {})
        for who, at in folk.items():
            met.setdefault(who, at)
        sought = self._sought.setdefault(map_id, set())
        sought.difference_update(folk)
        sought.update(who for who, first in met.items() if who not in folk and first in seen)

    def ships(self, map_id: int) -> tuple[Spot, ...]:
        """Where the party last saw an empty frigate on that map."""
        return tuple(self._ships.get(map_id, ()))

    def note_ships(
        self, map_id: int, seen: Collection[tuple[int, int]], frigates: Collection[tuple[int, int]]
    ) -> None:
        """Of the squares in sight, ``frigates`` have one: those are held,
        and one held on another of them is gone. It is not counted among the
        ``changes``: at each of those the planner takes up again what failed,
        and the party's own ship comes and goes as it is left and boarded."""
        self._ships[map_id] = _seen_now(map_id, self.ships(map_id), seen, frigates)

    def pirates(self, map_id: int) -> tuple[Spot, ...]:
        """Where the pirates of that map are, as far as the party knows."""
        berths = (s for s in self.spots("pirate") if s.map_id == map_id)
        return tuple(self._pirates.get(map_id, berths))

    def note_pirates(
        self, map_id: int, gone: Collection[tuple[int, int]], pirates: Collection[tuple[int, int]]
    ) -> None:
        """Those in sight are held where they are, and none on the squares
        ``gone``. As the ships, they are not counted among the ``changes``."""
        self._pirates[map_id] = _seen_now(map_id, self.pirates(map_id), gone, pirates)

    def leave_all_but(self, map_id: int) -> None:
        """The party is on that map: any other is as new at its next visit,
        with its pirates back on their squares, nothing looked over, and no ship."""
        for page in (self._ships, self._pirates, self._looked_now, self._sought):
            for other in [m for m in page if m != map_id]:
                del page[other]

    def to_dict(self) -> dict:
        return {
            "facts": sorted(self.facts),
            "changes": self.changes,
            "spots": {k: [list(s) for s in v] for k, v in sorted(self._spots.items()) if v},
            "crossed": {k: [list(s) for s in v] for k, v in sorted(self._crossed.items()) if v},
            "ships": [list(s) for _, ships in sorted(self._ships.items()) for s in ships],
            "pirates": {str(m): [list(s) for s in pirates] for m, pirates in sorted(self._pirates.items())},
            "heard_in": {str(m): sorted(who) for m, who in sorted(self._heard_in.items()) if who},
            "foes": {str(m): sorted(who) for m, who in sorted(self._foes.items())},
            "lines": {seller: sorted(prices) for seller, prices in sorted(self._lines.items())},
            "looked": {str(m): sorted(map(list, seen)) for m, seen in sorted(self._looked.items())},
            "met": {str(m): [[who, *at] for who, at in sorted(met.items())] for m, met in sorted(self._met.items()) if met},
            "heard": {f: [line, at and list(at), turn] for f, (line, at, turn) in sorted(self.heard.items())},
            "seen": [[kind, *spot, turn] for (kind, spot), turn in self._seen.items()],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Book":
        book = cls()
        # A book from another version may lack a page.
        book.facts = set(d.get("facts", ()))
        book._spots = {k: [Spot(*s) for s in v] for k, v in d.get("spots", {}).items()}
        book._crossed = {k: [Spot(*s) for s in v] for k, v in d.get("crossed", {}).items()}
        for ship in d.get("ships", ()):
            book._ships.setdefault(ship[0], []).append(Spot(*ship))
        book._pirates = {int(m): [Spot(*s) for s in pirates] for m, pirates in d.get("pirates", {}).items()}
        book._heard_in = {int(m): set(who) for m, who in d.get("heard_in", {}).items()}
        book._foes = {int(m): set(who) for m, who in d.get("foes", {}).items()}
        book._lines = {seller: set(prices) for seller, prices in d.get("lines", {}).items()}
        book._looked = {int(m): {(x, y) for x, y in seen} for m, seen in d.get("looked", {}).items()}
        book._met = {int(m): {who: (x, y) for who, x, y in met} for m, met in d.get("met", {}).items()}
        book.changes = d.get("changes", 0)
        book.heard = {f: (line, at and Spot(*at), turn) for f, (line, at, turn) in d.get("heard", {}).items()}
        book._seen = {(kind, Spot(*spot)): turn for kind, *spot, turn in d.get("seen", ())}
        for page in (book._spots, book._crossed):  # a book from when both sites were one kind, "dig"
            for spot in page.pop("dig", ()):
                page.setdefault(next(k for k, at in DIG_SITES.items() if at == (spot.x, spot.y)), []).append(spot)
        return book


def _seen_now(
    map_id: int, held: Collection[Spot], seen: Collection[tuple[int, int]], there: Collection[tuple[int, int]]
) -> list[Spot]:
    """Those held, but for one whose square is ``seen`` to be without it, and those ``there``."""
    kept = [s for s in held if (s.x, s.y) not in seen or (s.x, s.y) in there]
    return [*kept, *sorted({Spot(map_id, *at) for at in there}.difference(kept))]
