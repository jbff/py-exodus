"""What the hands answer at each look: a key, or how it ended."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Press:
    key: str


@dataclass(frozen=True)
class Wait:
    """Press nothing now, and look again: the game is busy."""


@dataclass(frozen=True)
class Done:
    pass


@dataclass(frozen=True)
class Failed:
    """Why, in one of these words.

    Going somewhere:
      "no way"        no way there is known
      "in the way"    someone is, and would not move
      "no headway"    the party got no closer for too long
      "elsewhere"     it was taken to another map
    A command:
      "interrupted"   the place changed under it, as when a fight begins
      "unexpected: <question>"  the game asked something else
    A job:
      "no question"   the game did not ask what it should
      "refused"       Lord British would not, though he should
      "shut"          the gate did not open
      "not there"     what the party came for is not
      "not built"     the hands can't do this yet
    The whole order:
      "stopped"       by whoever gave it
      "over"          the game is: won, or everyone dead
    """

    why: str


Answer = Press | Wait | Done | Failed
