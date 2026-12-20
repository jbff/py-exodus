"""The original's screen inversion: every pixel of the map turned over.

The C64's $5843 EORs the map's bitmap with $FF and LairWare's InverseTiles
does the same to the tiles: a cast's flash in combat (Flashriek, monmagic)
and a moongate's two maps (HandleMoonStep, $778F) show this way.
"""
from __future__ import annotations

import pygame


def invert(surface: pygame.Surface) -> None:
    """Turn every pixel of ``surface`` over, in place (255 minus each
    colour)."""
    inv = pygame.Surface(surface.get_size())
    inv.fill((255, 255, 255))
    inv.blit(surface, (0, 0), special_flags=pygame.BLEND_SUB)
    surface.blit(inv, (0, 0))
