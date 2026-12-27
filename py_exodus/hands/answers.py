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
      "in the way"    someone is, with no way around, in a shot's reach
      "no headway"    the party got no closer for too long
      "by the whirlpool"  aboard with it in sight: no rest there, and no landing on an isle
      "elsewhere"     it was taken to another map
    A command:
      "interrupted"   the place changed under it, as when a fight begins
      "unexpected: <question>"  the game asked something else
    A job:
      "no question"   the game did not ask what it should
      "refused"       the game would not, again and again, though it should
      "shut"          the gate did not open
      "not there"     what the party came for is not
      "no gold"       too little for all that was wanted; what could be had was.
                      A healer, a grocer, a pub or a shrine that served
                      somebody is done
      "no magic"      the same of magic; or a rest could never bring enough
      "ashes"         nobody is dead any more, but someone is in ashes
      "hungry"        someone has no food left to rest on
      "too little food"  to raise anyone: a share with the dead would starve the living
      "poisoned"      someone is, and would lose by a rest
      "in reach"      a pass, a rest, a wait or a cast would be a turn in a shot's reach
      "not in a town" a rest in a town, with the party outside one
      "nobody living" to do it
      "strange wind"  a torch lit on one would not last the turn
      "no torch"      nobody holds one to light
      "no gem"        nobody holds one to peer at
      "no plan"       the Castle's machine is not known, so nor are its panels
      "too hurt"      only members the rod would kill are left to touch it
      "dark"          below ground with no light, a chest underfoot can't be seen
      "not built"     the hands can't do this yet
    The whole order:
      "stopped"       by whoever gave it
      "over"          the game is: won, or everyone dead
    """

    why: str


#: Of those words, the ones about the square the party stands on, not the
#: place it was going to: a step away, the same order may well be done.
STANDING = frozenset({"in the way", "in reach", "by the whirlpool"})

Answer = Press | Wait | Done | Failed


@dataclass(frozen=True)
class Do:
    """Give this command. A ``trial`` is one the game may refuse: the job
    counts it under that name."""

    key: str
    answers: tuple[tuple[str, str], ...] = ()  # (question, answer), in order; a question may come more than once
    trial: str = ""
