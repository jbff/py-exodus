"""How a party in Discovery chooses between things as good as each other: by
the dice (the user, 2026-12-26). They are thrown once, as the game begins: its
one number is saved with it, and settles every tie of that game in the same
way. Nothing is thrown again on the way, so no tie turns a party to and fro.

Of squares as near as each other the number gives a shuffled order. Of ways as
short as each other, to the same square, it only turns or mirrors the order
there is without it: so the party still walks in straight lines, and not in
stairs. A walkthrough has no number, nor has a game saved before there was one:
there the first in order is taken, as ever."""
from __future__ import annotations

import random
from collections.abc import Callable, Iterable
from typing import Any

from py_exodus.constants import SIZE, Direction


class Lots:
    def __init__(self, number: int | None = None) -> None:
        self.number = number
        #: By square, its place in the order of the squares; and for the ways,
        #: its place row by row, or column by column, from one of the corners;
        #: and of each facing, below ground. None: without a number.
        self._ranks: dict[tuple[int, int], int] = {}
        self.lines: dict[tuple[int, int], int] | None = None
        self.facings: dict[str, int] = {}
        if number is None:
            return
        own = random.Random(number)
        squares = [(x, y) for x in range(-1, SIZE + 1) for y in range(-1, SIZE + 1)]  # with those just off a town's map
        across, east, south = own.random() < 0.5, own.choice((1, -1)), own.choice((1, -1))
        lines = sorted(squares, key=lambda at: (at[0] * east, at[1] * south)[:: -1 if across else 1])
        self.lines = {at: i for i, at in enumerate(lines)}
        facings = [way.name.lower() for way in Direction]
        own.shuffle(squares), own.shuffle(facings)
        self._ranks = {at: i for i, at in enumerate(squares)}
        self.facings = {facing: i for i, facing in enumerate(facings)}

    @classmethod
    def thrown(cls) -> Lots:
        """For a new game. The number comes from how the game's own dice lie,
        and they are not thrown for it: a seed plays the same game every time,
        and the monsters have the luck they had."""
        return cls(random.Random(repr(random.getstate())).getrandbits(32))

    def __bool__(self) -> bool:
        return self.number is not None

    def rank(self, at: tuple[int, int]) -> Any:
        """The place of a square in the order: the least is taken."""
        return self._ranks[at] if self else at

    def mixed(self, things: Iterable[Any], square: Callable[[Any], tuple[int, int]] = lambda at: at) -> list[Any]:
        """The ``things``, each at a ``square``, in that order; without a number as they come."""
        things = list(things)
        return sorted(things, key=lambda thing: self.rank(square(thing))) if self and len(things) > 1 else things
