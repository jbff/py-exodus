"""A moongate's two inverted maps, played in game time.

Shared by the surface's gates and the town gates (LairWare HandleMoonStep,
UltimaMisc.c:1569-1596; the C64's $778F). The party has already moved when
it starts; the screen draws its map centred on ``view`` and inverts it
while ``inverted``. Input waits for it, autoplay never does (combat.fx:
``waits_for_sound``, ``autoplay_budget``).
"""
from __future__ import annotations

from typing import Any

from py_exodus.combat import fx


class MoongateFx:
    def __init__(self, screen: Any) -> None:
        self.screen = screen
        self.timeline: fx.FxTimeline | None = None

    @property
    def playing(self) -> bool:
        return self.timeline is not None

    @property
    def inverted(self) -> bool:
        """The map shows inverted: the whole effect."""
        return self.playing

    def view(self, here: tuple[int, int]) -> tuple[int, int]:
        """The square the map shows centred on: the gate, then the
        destination, while it plays; ``here`` otherwise."""
        step = self.timeline.current if self.timeline is not None else None
        if step is None or step.pos is None:
            return here
        return step.pos

    def start(self, gate: tuple[int, int], dest: tuple[int, int]) -> None:
        screen = self.screen
        self.timeline = fx.FxTimeline(
            fx.moongate_steps(gate, dest),
            lambda name: fx.sound_length_of(getattr(screen, "audio", None), name),
            sound_on=fx.waits_for_sound(screen),
            budget=fx.autoplay_budget(screen),
        )
        finished, started = self.timeline.start()
        self._play(started)
        if self.timeline.done:
            self.timeline = None

    def advance(self, dt: float) -> None:
        if self.timeline is None:
            return
        _finished, started = self.timeline.advance(dt)
        self._play(started)
        if self.timeline.done:
            self.timeline = None

    def flush(self, sound: bool = True) -> None:
        """End at once; a sound not yet started is asked for now (none with
        ``sound`` False)."""
        if self.timeline is None:
            return
        rest = self.timeline.skip()
        if sound:
            self._play(rest)
        self.timeline = None

    def _play(self, steps: list[fx.FxStep]) -> None:
        audio = getattr(self.screen, "audio", None)
        if audio is None:
            return
        for step in steps:
            if step.sound and step.starts:
                audio.play_sfx(step.sound)
