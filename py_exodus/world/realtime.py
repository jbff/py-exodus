"""The real-time clocks of the command wait, kept in game time.

py-exodus follows the C64's main loop (ULT3 $5092-$50F4; user ruling
2026-12-05, open question 6). Each pass of its key wait calls the whirlpool
($74AB) and the wind ($4C91) once, then redraws the view: every command
calls them once as the wait begins, and once more per idle tick while no key
comes (about 131 ms on the surface, 121 ms in towns, the time the redraw
takes on real hardware). After 36 ticks with no key the turn passes. The
wind rolls every 9th call, the whirlpool moves every 4th. The wind runs on
the surface, in towns, castles and Ambrosia; the whirlpool only moves on
Sosaria; neither runs in a dungeon or a fight.

The ticks are counted from the dt the screens' update() gets, never from the
wall clock, so a headless batch stepping a fixed FRAME_DT stays
deterministic. Combat keeps LairWare's 5/60 s polls for its own idle pass
(``PollClock``).
"""
from __future__ import annotations

import random
from typing import Any

from py_exodus.constants import Direction

# One LairWare GetKeyMouse wait: ``constrain * 5`` ticks of 1/60 s
# (UltimaMain.c:3458); combat's idle pass counts these.
LW_POLL_SECONDS = 5 / 60
# C64 idle tick ($5096 and the redraw), real NTSC hardware: ~131 ms on the
# surface (Sosaria and Ambrosia), ~121 ms in towns and castles.
SURFACE_TICK_SECONDS = 0.131
TOWN_TICK_SECONDS = 0.121
# C64 wind ($4C91, $4D28): counts 8 down past 0, so it rolls every 9th call.
WIND_CTR_RESET = 8
# C64 whirlpool ($74AB, $756A): ``DEC``, reset to 4: every 4th call.
WHIRL_CTR_RESET = 4
# C64 $5092: ``$22 = $25``: 36 ticks of the wait with no key pass the turn.
IDLE_PASS_TICKS = 36
# C64 dungeon wait ($8B54-$8B73): 5 x 65,536 keyboard polls, ~17.1 s on real
# hardware, then PASS; no wind or whirlpool there.
DUNGEON_PASS_SECONDS = 17.1


class CommandWait:
    """The C64 main loop's key wait ($5092-$50F4), in game time.

    ``advance(dt)`` returns how many wind/whirlpool calls fall due and
    whether the turn passes: one call as a fresh wait begins (the call every
    command makes), then one per ``tick`` seconds while it lasts; the tick
    that would be the 37th call passes the turn instead (36 calls, ~4.7 s on
    the surface). With ``can_pass`` False (autoplay) the calls go on and
    nothing passes. ``reset()`` starts a fresh wait: a key, a prompt, a
    screen coming back."""

    def __init__(self, tick: float) -> None:
        self.tick = tick
        self.reset()

    def reset(self) -> None:
        self.started = False
        self.acc = 0.0
        self.ticks = 0

    def advance(self, dt: float, can_pass: bool = True) -> tuple[int, bool]:
        if not self.started:
            self.started = True
            return 1, False
        self.acc += max(0.0, dt)
        calls = 0
        # The epsilon keeps 1/60 s frames from landing a hair short.
        while self.acc + 1e-9 >= self.tick:
            self.acc -= self.tick
            self.ticks += 1
            if can_pass and self.ticks >= IDLE_PASS_TICKS:
                return calls, True
            calls += 1
        return calls, False


def space_event() -> Any:
    """The Space key the idle pass presses (``gKeyPress = ' ';``)."""
    import pygame

    return pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" ")


def autoplay_on(screen: Any) -> bool:
    """Autoplay answers every wait itself, as LairWare's Macro keys answer
    GetKeyMouse at once (UltimaMain.c:3449-3454): its pauses are never idle
    time, so the idle pass holds while it runs."""
    return bool(getattr(getattr(screen, "manager", None), "autoplay_enabled", False))

# WindDir 0..4: calm, then MoreMessages 43-47 "NORTH/EAST/SOUTH/WEST WIND";
# North() passes 1, East() 2, South() 3, West() 4 to ValidTrans.
WIND_CODES: tuple[Direction | None, ...] = (
    None,
    Direction.NORTH,
    Direction.EAST,
    Direction.SOUTH,
    Direction.WEST,
)


class PollClock:
    """Counts whole 5/60 s polls out of the dt fed to it (combat's idle
    pass)."""

    def __init__(self) -> None:
        self.acc = 0.0

    def polls(self, dt: float) -> int:
        self.acc += max(0.0, dt)
        # The epsilon keeps five 1/60 s frames from landing a hair short.
        n = int((self.acc + 1e-9) // LW_POLL_SECONDS)
        if n:
            self.acc = max(0.0, self.acc - n * LW_POLL_SECONDS)
        return n


def roll_wind(current: Direction | None) -> Direction | None:
    """The C64's wind roll ($4C91-$4D28; user ruling 2026-12-04)::

        r = rand(9)                 ; 0..8 ($4C9B)
        if r < 5: wind = r          ; 0 calm, 1 N, 2 E, 3 S, 4 W
        else:     r -= 4            ; 1..4
                  if r == wind: re-roll from the top
                  else: wind = r

    So r < 5 can repeat the current wind (or keep it calm); only r >= 5
    landing on the current wind rolls again. From a wind: calm 1/8, the
    same wind 1/8, each other 2/8. From calm: calm 1/9, each wind 2/9.
    (LairWare re-rolls until the wind changes.)
    """
    old = WIND_CODES.index(current) if current in WIND_CODES else 0
    while True:
        r = random.randint(0, 8)
        if r < 5:
            return WIND_CODES[r]
        r -= 4
        if r != old:
            return WIND_CODES[r]


def do_wind(party: Any) -> bool:
    """One call of the C64's wind ($4C91-$4D28); True when the wind
    changed. The counter ($4D28) counts down from 8; past 0 it resets and
    the wind rolls: every 9th call."""
    party.wind_ctr -= 1
    if party.wind_ctr < 0:
        party.wind_ctr = WIND_CTR_RESET
        old = party.wind_direction
        party.wind_direction = roll_wind(old)
        return party.wind_direction != old
    return False
