"""The party's notebook: what it knows and where, and nothing else.

The planner can only do what the notebook holds. A walkthrough game starts
with it full (``fill.everything``); a discovery game starts almost empty and
the party adds to it as it sees things.

Spots are kept in the order they were added, so a book reads the same from
run to run. A spot crossed off never comes back.
"""
from __future__ import annotations

from py_exodus.quest.view import Spot


class Book:
    def __init__(self) -> None:
        self.facts: set[str] = set()
        self.changes = 0
        self._spots: dict[str, list[Spot]] = {}
        self._crossed: dict[str, list[Spot]] = {}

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

    def to_dict(self) -> dict:
        return {
            "facts": sorted(self.facts),
            "changes": self.changes,
            "spots": {k: [list(s) for s in v] for k, v in sorted(self._spots.items()) if v},
            "crossed": {k: [list(s) for s in v] for k, v in sorted(self._crossed.items()) if v},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Book":
        book = cls()
        book.facts = set(d["facts"])
        book._spots = {k: [Spot(*s) for s in v] for k, v in d["spots"].items()}
        book._crossed = {k: [Spot(*s) for s in v] for k, v in d["crossed"].items()}
        book.changes = d["changes"]
        return book
