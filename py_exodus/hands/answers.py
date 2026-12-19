"""What the hands answer at each look: a key, or how it ended; and ``Do``,
one command to give."""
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
      "refused"       the game would not, again and again, though it should
      "shut"          the gate did not open
      "not there"     what the party came for is not
      "no gold"       too little for all that was wanted; what could be had was
      "no magic"      the same of magic; or a rest could never bring enough
      "ashes"         nobody is dead any more, but someone is in ashes
      "hungry"        someone has no food left to rest on
      "too little food"  to raise anyone: a share with the dead would starve the living
      "poisoned"      someone is, and would lose by a rest
      "nothing came"  no monster did, or none that could be fought
      "no ground"     the hunt's town has no land out of every pirate's reach
      "in reach"      a rest outside would pass turns in a shot's reach
      "not in a town" a rest in a town, with the party outside one
      "nobody to fight"  no shooter is in sight
      "would kill"    the shots on the way to it could kill someone
      "nobody living" to do it
      "not built"     the hands can't do this yet
    The whole order:
      "stopped"       by whoever gave it
      "over"          the game is: won, or everyone dead
    """

    why: str


Answer = Press | Wait | Done | Failed


@dataclass(frozen=True)
class Do:
    """Give this command. A ``trial`` is one the game may refuse: the job
    counts it under that name."""

    key: str
    answers: tuple[tuple[str, str], ...] = ()  # (question, answer), in order; a question may come more than once
    trial: str = ""
