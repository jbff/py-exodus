"""Where the game screens' panes go (design: docs/superpowers/specs/
2026-12-20-ui-layout-design.md).

In the 960x720 window: the map top left; the member cards and the party's
supplies on the right; under those the moons, wind and turn over the mini-map,
which the place heads, and the messages at the window's edge. Under the map: the quest tracker
(or the last clues) and autoplay, one height, over the notebook's strip. A pane
never moves or changes size with what it shows. ``panes`` is None at any other
size, which keeps the sidebar at full height and the messages under the map.
"""
from __future__ import annotations

from dataclasses import dataclass

import pygame

#: The map pane at the big scale (11 tiles of 16 pixels, 3x).
MAP_PANE = 528
#: The game's window, the only size laid out this way.
WINDOW = (960, 720)
_PAD = 6
#: Under four member cards and the supplies.
_LOG_TOP = 394
#: The C64's sixteen columns at 2x (256) and the log's margins.
_LOG_WIDTH = 272
#: The 64x64 mini-map at 2 pixels a tile, and its margins; the place over it.
_MINIMAP = 140
_PLACE = 46
_TRACKER_WIDTH = 252
#: A heading and four rows: the tracker's and autoplay's.
_TRACKER_HEIGHT = 122


@dataclass(frozen=True)
class Panes:
    side: pygame.Rect  # the member cards and the supplies
    log: pygame.Rect
    sky: pygame.Rect  # moons, wind, turn, and what is running out
    place: pygame.Rect  # the map's heading: one frame holds the two
    minimap: pygame.Rect
    tracker: pygame.Rect
    autoplay: pygame.Rect
    strip: pygame.Rect  # the notebook's newest lines


def panes(width: int, height: int) -> Panes | None:
    """The panes of a ``width`` x ``height`` surface; None: the old layout."""
    if (width, height) != WINDOW:
        return None
    left, bottom = MAP_PANE + _PAD, height - _PAD
    right = width - _PAD
    log = pygame.Rect(right - _LOG_WIDTH, _LOG_TOP, _LOG_WIDTH, bottom - _LOG_TOP)
    beside = log.x - _PAD - left
    minimap = pygame.Rect(left, bottom - _MINIMAP, beside, _MINIMAP)
    place = pygame.Rect(left, minimap.y - _PLACE, beside, _PLACE)
    under = MAP_PANE + _PAD
    tracker = pygame.Rect(_PAD, under, _TRACKER_WIDTH, _TRACKER_HEIGHT)
    auto_x = tracker.right + _PAD
    strip_y = tracker.bottom + _PAD
    return Panes(
        side=pygame.Rect(left, _PAD, right - left, _LOG_TOP - 2 * _PAD),
        log=log,
        sky=pygame.Rect(left, _LOG_TOP, beside, place.y - _PAD - _LOG_TOP),
        place=place,
        minimap=minimap,
        tracker=tracker,
        autoplay=pygame.Rect(auto_x, under, MAP_PANE - _PAD - auto_x, _TRACKER_HEIGHT),
        strip=pygame.Rect(_PAD, strip_y, MAP_PANE - 2 * _PAD, bottom - strip_y),
    )


def log_rect(width: int, height: int, pane: int) -> pygame.Rect:
    """The messages' rect; ``pane`` is the map pane's side."""
    p = panes(width, height)
    return p.log if p is not None else pygame.Rect(0, pane, pane, height - pane)
