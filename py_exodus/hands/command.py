"""One command: its key, then the answers to the questions the game asks."""
from __future__ import annotations

from collections.abc import Mapping

from py_exodus.hands.answers import Answer, Done, Failed, Press, Wait
from py_exodus.hands.eyes import Sight

#: Where the hands give commands. Auto-combat does the fighting.
_PLACES = ("surface", "town", "dungeon")


class Command:
    """One command, given in the place it is first asked in. Each answer is
    one key, by its question's name, and is given once: a question asked again
    did not take it.

    Done means that the command is over, not that it worked; the picture tells
    that. The game acts on a key at once, so if it waits for a command again
    after the key, the command is over. Nor is Failed proof that nothing happened:
    one that takes the party elsewhere ends as any change of place does, in
    Failed("interrupted"), and a fountain asks its own question afterwards."""

    def __init__(self, key: str, answers: Mapping[str, str]) -> None:
        self._key = key
        self._answers = dict(answers)  # those not given yet
        self._at: tuple[str, int] | None = None  # the place and its map
        self._pressed = False
        self._unexpected: str | None = None  # the first question without an answer
        self._end: Done | Failed | None = None

    @property
    def given(self) -> bool:
        """The key and every answer have been given."""
        return self._pressed and not self._answers

    def step(self, sight: Sight) -> Answer:
        """The next key, or the end."""
        if self._end is None:
            answer = self._next(sight)
            if not isinstance(answer, (Done, Failed)):
                return answer
            self._end = answer
        return self._end

    def _next(self, sight: Sight) -> Answer:
        at = sight.place, sight.map_id
        self._at = self._at or at
        if at != self._at or sight.place not in _PLACES:
            return Failed("interrupted")
        if sight.waiting == "view":
            return Press("return")
        if sight.waiting == "question":
            return self._answer(str(sight.question))
        if sight.waiting != "command":  # a shot is playing, or the screen is closing
            return Wait()
        if self._unexpected:
            return Failed(f"unexpected: {self._unexpected}")
        if self._pressed:
            return Done()
        self._pressed = True
        return Press(self._key)

    def _answer(self, question: str) -> Press:
        if self._pressed and not self._unexpected and question in self._answers:
            return Press(self._answers.pop(question))
        self._unexpected = self._unexpected or question
        return Press("escape")
