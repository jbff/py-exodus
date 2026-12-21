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
Pubs and oracles all sell the same lines, so when the last line is heard
every one of them is. The ``circle`` is crossed off too when somebody else
has told what is heard there. The planner goes back to what is not crossed
off, and pays again.

The ships the party has seen lying empty are kept by map. A ship may be back
where one was struck out, so they are no kind of spot.
"""
from __future__ import annotations

from collections.abc import Collection

from py_exodus.constants import MOON_FACES
from py_exodus.quest.view import EXOTIC_KINDS, Spot
from py_exodus.special_commands import DIGS

#: Every fact there is to learn (``autoplay.discovery.FACT_NOTES``, which this
#: package's walled files may not import; a test keeps the two the same).
FACTS = (
    "mark_kings", "marks_dungeons", "mark_names", "devil_guard", "fire_dungeon", "mark_snake",
    "bribe", "moongates", "dawn", "exotics", "exotics_dawn", "dig", "dig_isles", "ambrosia",
    "whirlpool", "shrines", "search", "snake", "invoke", "pray", "circle", "evocare", "insert",
    "card_names", "time_lord", "time_dungeon", "card_order", "dawn_where",
)
#: The kind of spot that is a hunting circuit.
GROUND = "ground"
#: The kind of a town's gate on Sosaria.
TOWN = "town"
#: Where each Exotic is dug up, by the kind of spot: a square of Sosaria.
DIG_SITES = {f"dig:{piece}": square for piece, square in zip(EXOTIC_KINDS, DIGS)}
#: The kinds of the moongates' sites, by number: the face of Trammel at which
#: a site's gate stands open, and of Felucca at which another leads to it.
MOONGATES = tuple(f"moongate:{n}" for n in range(MOON_FACES))
#: Every kind of spot. ``castle`` is the Castle of Death, ``circle`` the Circle
#: of Light, ``ground`` a hunting circuit of Sosaria, at its first waypoint.
SPOT_KINDS = (
    TOWN, GROUND, "dungeon", "castle", "dawn", "lord_british", "time_lord", "circle",
    "grocer", "healer", "guild", "weapons", "armour", "pub", "oracle",
    "fountain:heal", "fountain:cure", "fountain:poison", "fountain:acid",
    "rod:kings", "rod:fire", "rod:force", "rod:snake",
    "shrine:love", "shrine:sol", "shrine:moons", "shrine:death",
    *DIG_SITES, "serpent", "whirlpool", *MOONGATES,
    "untalked", "locked", "unasked", "unseen", "unseen_sea", "unexplored", "undelved",
)  # fmt: skip
#: Those where there is still something to find out, each crossed off when
#: there is not; the walkthrough has none. ``untalked`` is a town the party
#: knows and has not talked its way through, ``locked`` one where those left
#: are behind locked doors, ``unasked`` Lord British until the Mark of Kings
#: is known, whoever tells of it. ``unseen`` is a part of Sosaria not looked
#: over yet, ``unseen_sea`` the same for what only a ship gets to.
#: ``unexplored`` is a dungeon whose top levels (the tree's line
#: ``top_levels``) have not all been looked over, ``undelved`` the same of
#: those below.
OPEN_KINDS = SPOT_KINDS[SPOT_KINDS.index("untalked"):]



class Book:
    def __init__(self) -> None:
        self.facts: set[str] = set()
        self.changes = 0
        self._spots: dict[str, list[Spot]] = {}
        self._crossed: dict[str, list[Spot]] = {}
        self._ships: dict[int, list[Spot]] = {}  # by map

    def knows(self, *facts: str) -> bool:
        return all(f in self.facts for f in facts)

    def learn(self, fact: str) -> bool:
        """True when the fact is new."""
        if fact in self.facts:
            return False
        self.facts.add(fact)
        self.changes += 1
        return True

    def spots(self, kind: str) -> tuple[Spot, ...]:
        return tuple(self._spots.get(kind, ()))

    def add(self, kind: str, spot: Spot) -> bool:
        """True when the spot is new (not held, not crossed off)."""
        spot = Spot(*spot)
        if spot in self._spots.get(kind, ()) or spot in self._crossed.get(kind, ()):
            return False
        self._spots.setdefault(kind, []).append(spot)
        self.changes += 1
        return True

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

    def add_gate(self, number: int, spot: Spot) -> bool:
        """The site of the moongate of that number."""
        return self.add(MOONGATES[number], spot)

    def gates(self) -> dict[int, Spot]:
        """The sites of the moongates it knows, by number."""
        return {n: spots[0] for n, kind in enumerate(MOONGATES) if (spots := self.spots(kind))}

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
        kept = [s for s in self._ships.get(map_id, ()) if (s.x, s.y) not in seen or (s.x, s.y) in frigates]
        new = {Spot(map_id, *at) for at in frigates}.difference(kept)
        self._ships[map_id] = [*kept, *sorted(new)]

    def to_dict(self) -> dict:
        return {
            "facts": sorted(self.facts),
            "changes": self.changes,
            "spots": {k: [list(s) for s in v] for k, v in sorted(self._spots.items()) if v},
            "crossed": {k: [list(s) for s in v] for k, v in sorted(self._crossed.items()) if v},
            "ships": [list(s) for _, ships in sorted(self._ships.items()) for s in ships],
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
        book.changes = d.get("changes", 0)
        for page in (book._spots, book._crossed):  # a book from when both sites were one kind, "dig"
            for spot in page.pop("dig", ()):
                page.setdefault(next(k for k, at in DIG_SITES.items() if at == (spot.x, spot.y)), []).append(spot)
        return book
