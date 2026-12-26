"""One command: its key, then the answers to the questions the game asks."""
from __future__ import annotations

from collections.abc import Iterable

from py_exodus.hands.answers import Answer, Done, Failed, Press, Wait
from py_exodus.hands.eyes import MAPS, Sight
from py_exodus.ui.text_log import TextLog


class Command:
    """One command, given in the place it is first asked in. A question gets
    the first answer under its name that is left, so one asked again needs
    another. An answer is one key, or at a question that ends with Return the
    characters to type. A question after the last answer is closed: that is
    how a conversation is ended. The wait between the pages of a long list
    ("(more)") is no question: the page is turned, by the key that closes.

    Done means that the command is over, not that it worked; the picture tells
    that. The game acts on a key at once, so if it waits for a command again
    after the key, the command is over. Nor is Failed proof that nothing happened:
    one that takes the party elsewhere ends as any change of place does, in
    Failed("interrupted")."""

    def __init__(self, key: str, answers: Iterable[tuple[str, str]]) -> None:
        self._key = key
        self._answers = list(answers)  # those not given yet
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
        if at != self._at or sight.place not in MAPS:  # commands are given on maps; auto-combat fights
            return Failed("interrupted")
        if sight.waiting == "view":
            return Press("return")
        if sight.waiting == "question":
            return self._answer(str(sight.question), sight.typed)
        if sight.waiting != "command":  # a shot is playing, or the screen is closing
            return Wait()
        if self._unexpected:
            return Failed(f"unexpected: {self._unexpected}")
        if self._pressed:
            return Done()
        self._pressed = True
        return Press(self._key)

    def _answer(self, question: str, typed: str | None) -> Press:
        if self.given or question == TextLog.PAGE_TAG:
            return Press("escape")
        answer = next((a for a in self._answers if a[0] == question), None)
        if not self._pressed or self._unexpected or not answer:
            self._unexpected = self._unexpected or question
            return Press("escape")
        text = answer[1]
        if typed is not None and typed != text:
            return Press(text[len(typed)] if text.startswith(typed) else "backspace")
        self._answers.remove(answer)  # its last key
        return Press(text if typed is None else "return")
