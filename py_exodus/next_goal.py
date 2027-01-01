"""The goal Autoplay 2.0 would take up, for the panel's "Next goal" while it
is off.

It asks a player made as F8 makes one, with what the party's discovery knows
and no more, and throws it away: no key is pressed, and nothing of it reaches
the game or the autoplay that plays later. The answer can take a second, so
it is worked out beside the game, in a thread, from a copy of the party, once
the player has stopped for a moment. Until there is another the last one
stays. An emergency is no goal here either (ap2_controller.py): a chest in
sight or a poisoned member changes nothing.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from py_exodus.entities.party import Party
from py_exodus.hands.eyes import look
from py_exodus.ui.notebook import titled
from py_exodus.ui.text_log import shared_history


def asking(sm: Any, party: Any, discovery: bool) -> Callable[[], str]:
    """Looks at the game now; what it gives works the goal out, whatever the
    game does meanwhile. "": there is none any more."""
    known = party.autoplay2_knows() if discovery else None
    foes = known["book"].get("foes", {}) if known else {}
    sight = look(sm, foes=lambda map_id: foes.get(str(map_id), ()))
    copy = SimpleNamespace(screen_stack=[SimpleNamespace(party=Party.from_dict(party.to_dict()))])

    def work() -> str:
        from py_exodus.player.player import Player  # here: the first time it takes a while

        return Player.for_game(known, sm.asset_mgr, discovery).goal(copy, sight)

    return work


def next_goal(sm: Any, party: Any, discovery: bool) -> str:
    """The goal as the panel has it, waited for."""
    return titled(asking(sm, party, discovery)())


class NextGoal:
    #: Seconds without a turn or a line in the log before it asks.
    STILL = 0.5

    def __init__(self) -> None:
        self.words = ""  # "": not known yet, or none
        self._game: tuple[Any, bool] = (None, False)  # the party and the mode the words are for
        self._seen: Any = None  # the game's turn and log, at the last frame
        self._asked: Any = None  # the same, when it last asked
        self._still = 0.0
        self._thread: threading.Thread | None = None

    @property
    def busy(self) -> bool:
        """It still works one out. No player may play meanwhile: they share
        what they have worked out of the maps."""
        return self._thread is not None and self._thread.is_alive()

    def forget(self) -> None:
        """Autoplay plays on from here: what was the next goal before it is not
        the one after it. It asks anew when autoplay is off, turn or no turn."""
        self.words, self._asked = "", None

    def look(self, dt: float, sm: Any, discovery: bool) -> str:
        """One frame of a game played by hand: the words to show."""
        from py_exodus.autoplay.controller import _safe_stop

        party = sm.game_party()
        if party is not self._game[0] or discovery != self._game[1]:
            self._game, self._asked, self.words = (party, discovery), None, ""
        if party is None:
            return ""
        now = party.moves, shared_history(party).total, sm.current_screen
        self._still = self._still + dt if now == self._seen else 0.0
        self._seen = now
        # With the tracker off the panel does not show it.
        if self._still >= self.STILL and now != self._asked and not self.busy and sm.tracker_shown and _safe_stop(sm.current_screen):
            self._asked = now
            work = asking(sm, party, discovery)
            self._thread = threading.Thread(target=self._work, args=(work, self._game), daemon=True)
            self._thread.start()
        return self.words

    def _work(self, work: Callable[[], str], game: tuple[Any, bool]) -> None:
        words = titled(work())
        if game is self._game:  # not another game, or mode, by now
            self.words = words
