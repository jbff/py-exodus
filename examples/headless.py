"""The real game with no window and no sound, for one-off experiments.

    from headless import Game

    game = Game(seed=7)
    game.press("up", "up", "e")     # walk north twice, Enter
    print(game.where(), game.said())

Everything is the game itself: the same screens, rules and dice as in the
window. Nothing is saved to your own game: saves go to a temporary folder.

To watch, ask for the window: Game(window=True), and game.show() after each key.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
from pathlib import Path

_VIDEO = os.environ.get("SDL_VIDEODRIVER")
# Before pygame or the game is imported: no window, no sound, no real saves.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PY_EXODUS_SAVE_DIR"] = tempfile.mkdtemp(prefix="py-exodus-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402

from py_exodus.assets import AssetManager  # noqa: E402
from py_exodus.autoplay.batch import build_party  # noqa: E402
from py_exodus.constants import BASE_HEIGHT, BASE_WIDTH  # noqa: E402
from py_exodus.screens.overworld import OverworldScreen  # noqa: E402
from py_exodus.state_machine import StateMachine  # noqa: E402
from py_exodus.world import tile_effects  # noqa: E402

FRAME = 1 / 60
SCALE = 3
_NAMED = {
    "up": pygame.K_UP, "down": pygame.K_DOWN, "left": pygame.K_LEFT, "right": pygame.K_RIGHT,
    "space": pygame.K_SPACE, "return": pygame.K_RETURN, "esc": pygame.K_ESCAPE,
}


class Game:
    """One game on Sosaria, outside Lord British's castle. ``party`` is the
    standard Thief, Fighter, Cleric and Wizard unless you bring your own."""

    def __init__(self, seed: int = 0, party=None, at: tuple[int, int] | None = None, window: bool = False) -> None:
        if window:
            pygame.display.quit()  # an earlier Game may have started it with no window
            os.environ.pop("SDL_VIDEODRIVER", None)
            if _VIDEO:
                os.environ["SDL_VIDEODRIVER"] = _VIDEO
        pygame.init()
        self.window = None
        if window:
            self.window = pygame.display.set_mode((BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE))
            pygame.display.set_caption("py-exodus")
        random.seed(seed)
        tile_effects._rng.seed(seed)  # swamp and lava keep dice of their own
        self.party = party or build_party()
        if at is not None:
            self.party.x, self.party.y = at
        assets = AssetManager()
        assets.load_tiles()
        assets.load_definitions()
        self.sm = StateMachine(asset_mgr=assets, audio=None)
        self.sm.set_screen(OverworldScreen(party=self.party, asset_mgr=assets))
        self._read = 0

    @property
    def screen(self):
        """The screen on top: OverworldScreen, TownScreen, DungeonScreen,
        CombatScreen ... It changes under you, so ask again after each key."""
        return self.sm.current_screen

    def press(self, *keys: str) -> None:
        """Press keys one after another: "t", "1", "up", "space", "return"."""
        for key in keys:
            code = _NAMED.get(key) or pygame.key.key_code(key)
            text = key if len(key) == 1 else {"space": " ", "return": "\r"}.get(key, "")
            self.sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode=text))

    def wait(self, seconds: float) -> None:
        """Let time pass, as it does between keys."""
        for _ in range(round(seconds / FRAME)):
            self.sm.update(FRAME)

    def show(self, seconds: float = 0.1) -> None:
        """Draw the game in its window for this long, its time standing still.
        Closing the window, or Esc, ends the script."""
        until = pygame.time.get_ticks() + 1000 * seconds
        while True:
            self.sm.render(self.window)
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE):
                    raise SystemExit
            if pygame.time.get_ticks() >= until:
                return
            pygame.time.wait(10)

    def picture(self, path: str | Path) -> None:
        """Save what the game would show, as a PNG. It needs no window."""
        surface = pygame.Surface((BASE_WIDTH * SCALE, BASE_HEIGHT * SCALE))
        self.sm.render(surface)
        pygame.image.save(surface, str(path))

    def where(self) -> tuple[str, int, int]:
        """The screen's name and the party's square on it."""
        s = self.screen
        name = type(s).__name__
        if hasattr(s, "avatar_x"):  # a town: the party's own x, y stay at the gate
            return name, s.avatar_x, s.avatar_y
        if hasattr(s, "state"):  # a dungeon
            return name, s.state.x, s.state.y
        return name, self.party.x, self.party.y

    def said(self) -> list[str]:
        """The message window's lines since you last asked."""
        from py_exodus.ui.text_log import shared_history

        history = shared_history(self.party)
        new = [str(line) for line in history.since(self._read)]
        self._read = history.total
        return new
