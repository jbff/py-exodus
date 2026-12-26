"""The only place a key is sent."""
from __future__ import annotations

import string
from typing import Any

import pygame

#: Every key the hands may press: its key code and the character it types.
#: Not Q (saves), Tab (auto-combat) or a function key; and V only in a word:
#: as a command it turns the sound off.
_KEYS: dict[str, tuple[int, str]] = {
    "up": (pygame.K_UP, ""),
    "down": (pygame.K_DOWN, ""),
    "left": (pygame.K_LEFT, ""),
    "right": (pygame.K_RIGHT, ""),
    "return": (pygame.K_RETURN, "\r"),
    "escape": (pygame.K_ESCAPE, "\x1b"),
    "backspace": (pygame.K_BACKSPACE, "\b"),
    "space": (pygame.K_SPACE, " "),
    **{c: (ord(c), c) for c in string.ascii_lowercase + string.digits if c != "q"},
}


def key_code(key: str) -> int:
    """The game's code for a key the hands press."""
    return _KEYS[key][0]


def press(sm: Any, key: str) -> None:
    """Send one key to the game; ValueError for one the hands never press."""
    if key not in _KEYS or key == "v" and sm.current_screen.waiting != "question":
        raise ValueError(f"the hands never press {key!r}")
    code, char = _KEYS[key]
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, unicode=char))
