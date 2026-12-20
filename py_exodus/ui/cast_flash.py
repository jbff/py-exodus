"""A spell's flash on the map screens (the surface, towns, dungeons).

The originals cast with the view inverted under the spell's sound, and
only then does the spell do its work (C64 $5885; LairWare Flashriek,
UltimaSpellCombat.c:543-574: InverseTiles, the sound played to its end,
InverseTiles). Fights play it through ``combat.fx``; off the battlefield
the spell's line and its gold came at once and the party could walk away
under the sound.

While the sound is waited for (``combat.fx.waits_for_sound``: sound
effects on, autoplay off) the view stays inverted, keys wait, and the
spell's line, its view or exit and the command's turn come when it ends.
Otherwise nothing waits: the rest follows at once, under a short flash
(``SILENT_FLASH``), so autoplay shows the flash and moves on.
"""
from __future__ import annotations

from typing import Any, Callable

from py_exodus.combat import fx


class CastFlash:
    def __init__(self, screen: Any) -> None:
        self.screen = screen
        self.left = 0.0
        self._then: Callable[[], None] | None = None

    @property
    def playing(self) -> bool:
        """The view is inverted."""
        return self.left > 0

    @property
    def holding(self) -> bool:
        """Keys and the command's turn wait for the flash to end."""
        return self._then is not None

    def start(
        self, sounds: list[str], then: Callable[[], None], turn: Callable[[], None] | None = None
    ) -> None:
        """Invert the view for the cast's ``sounds``; ``then`` is the rest
        of the cast (its line, a view, the way out). ``turn`` takes the
        command's turn after a flash that was waited for; with nothing to
        wait for the screen takes it as it always has, when the cast's
        prompts close."""
        self.flush()
        if fx.waits_for_sound(self.screen):
            audio = getattr(self.screen, "audio", None)
            self.left = max(fx.SILENT_FLASH, sum(fx.sound_length_of(audio, s) for s in sounds))

            def _end() -> None:
                then()
                if turn is not None:
                    turn()

            self._then = _end
            return
        self.left = fx.SILENT_FLASH
        then()

    def advance(self, dt: float) -> None:
        if self.left <= 0:
            return
        self.left -= dt
        if self.left <= 0:
            self.flush()

    def flush(self) -> None:
        """End the flash now and run what waited for it."""
        self.left = 0.0
        then, self._then = self._then, None
        if then is not None:
            then()
