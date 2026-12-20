"""The title's dissolve, as the C64 ran it (EXOD $844A), on py-exodus's own
title art.

The C64 draws a logo in passes, one byte (an 8-pixel strip) at a time. A
strip with nothing lit is skipped. On each pass a lit strip rolls the
game's dice: if the roll is at or under the pass's threshold, the strip is
drawn and the speaker clicks once ($84D5: JSR $B818); if not, it is drawn
black. The threshold rises every pass (by 8 over 32 passes for the first
logo, by 4 over 64 for the second), so the picture fizzes in from a few
sparks to the whole, and two last solid passes draw it all without a
sound. Each strip costs the cycles the C64 spent on it, and those cycles
are the time between clicks: the picture and its sound are the same dice.
(Cycle costs: the c64-u3 research's count of the routine, checked against
an emulator to the cycle; the C64's page-crossing extras are its own
memory's and are left out.)

``plan`` rolls a whole dissolve at once; the title screen draws its passes
and plays ``speaker.render`` of its clicks together, fresh dice every
showing.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pygame

from py_exodus.speaker import CLOCK_HZ

#: Cycles a strip costs: nothing lit; lit, not drawn this pass; drawn, with
#: its click; drawn when the roll equals the threshold; lit, in a solid pass.
BLANK = 44
SKIPPED = 91
DRAWN = 120
DRAWN_EQUAL = 122
SOLID = 53
#: Cycles each row costs before its first strip and after its last.
ROW_HEAD = 60
ROW_TAIL = 23
#: The cycle of a drawn strip at which the cone flips. Only the gaps
#: between clicks are heard, so this sets where the clicks sit, not how
#: they sound.
CLICK_AT = 93
#: Pixels in a strip (a C64 bitmap byte).
STRIP = 8
#: The solid passes that end a dissolve.
SOLID_PASSES = 2


@dataclass
class Dissolve:
    passes: list[np.ndarray]  # (rows, cols) bool: the strips drawn, pass by pass
    seconds: list[float]  # each pass's length
    flips: list[int]  # the cycle of every click
    length: int  # cycles in all


def strips(px: np.ndarray) -> np.ndarray:
    """(rows, cols) bool from a (rows, width) lit-pixel mask: a strip is lit
    when any of its 8 pixels is."""
    rows, width = px.shape
    cols = -(-width // STRIP)
    padded = np.zeros((rows, cols * STRIP), dtype=bool)
    padded[:, :width] = px
    return padded.reshape(rows, cols, STRIP).any(axis=2)


def lit_pixels(img: pygame.Surface) -> np.ndarray:
    """(rows, width) bool: the art's lit (not black) pixels."""
    return pygame.surfarray.array3d(img).sum(axis=2).T > 0


def run_pass(lit: np.ndarray, rolls: np.ndarray, threshold: int, t0: int) -> tuple[np.ndarray, list[int], int]:
    """One dissolving pass from cycle ``t0``: (the strips drawn, the cycle of
    each click, the pass's cycles)."""
    drawn = lit & (rolls <= threshold)
    cost = np.where(~lit, BLANK, np.where(drawn, np.where(rolls == threshold, DRAWN_EQUAL, DRAWN), SKIPPED))
    flips: list[int] = []
    t = t0
    for row_cost, row_drawn in zip(cost, drawn):
        t += ROW_HEAD
        starts = t + np.concatenate(([0], np.cumsum(row_cost)[:-1]))
        flips.extend((starts[row_drawn] + CLICK_AT).tolist())
        t += int(row_cost.sum()) + ROW_TAIL
    return drawn, flips, t - t0


def plan(lit: np.ndarray, step: int, rng: np.random.Generator) -> Dissolve:
    """A whole dissolve of the lit strips ``lit`` (see ``strips``), its
    threshold rising ``step`` a pass from 0, then the solid passes."""
    rows = lit.shape[0]
    passes, seconds, flips = [], [], []
    t = 0
    for threshold in range(0, 256, step):
        drawn, f, cycles = run_pass(lit, rng.integers(0, 256, size=lit.shape), threshold, t)
        passes.append(drawn)
        flips.extend(f)
        seconds.append(cycles / CLOCK_HZ)
        t += cycles
    solid = rows * (ROW_HEAD + ROW_TAIL) + int(np.where(lit, SOLID, BLANK).sum())
    for _ in range(SOLID_PASSES):
        passes.append(lit.copy())
        seconds.append(solid / CLOCK_HZ)
        t += solid
    return Dissolve(passes, seconds, flips, t)
