"""Autoplay 2.0 behind the game's own autoplay controls.

The game window drives the old autoplay through its controller (F9, the
speed keys [ and ], the panel's goal, the roster's quick starts).
This stands in for it with the player of Autoplay 2.0. Each time it is
turned on it starts a fresh player. A walkthrough's has the full Book, so a
game picked up anywhere (a loaded save, autoplay turned on mid-game) loses
nothing but the hands' small memory. A discovery's knows what the party's
discovery has found out so far, which is saved with the game
(``Party.autoplay2``); in a game it has not played before it knows nothing.

It presses at most one key a frame, as scripts/watch_ap2.py does, and no
faster than the step interval the speed keys set. The title and roster
screens are not the player's: there the old autoplay's menu steps start or
form the party, as they do for the old autoplay. That is why this file is
not in py_exodus/player: the player imports nothing of the old autoplay.

F8 plays until the next goal: the need of the quest that all the errands
under way are for, the panel's Goal line. An emergency met on the way (a
wound healed, a chest opened) is no goal of its own. While it is off the
panel's "Next goal" is the one F8 would begin with (next_goal.py).

The trace gets a row for each key, as the old autoplay's: ``goal`` is the
need of the quest (or the emergency) the errands are for, ``why`` the ways
under way, the one being done first, and ``sub`` the panel's lines. It has no
``trip`` rows: the player plans errands, and finds its way a key at a time.
The notebook (F5) and the mini map are the game loop's, in both modes: the
player keeps its own Book.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA
from py_exodus.hands.answers import Failed, Press
from py_exodus.hands.keyboard import key_code
from py_exodus.next_goal import NextGoal
from py_exodus.state_machine import MENUS


class Ap2Controller:
    """The old controller's face (enabled, toggle, F9, F8, [ ], update) on
    Autoplay 2.0's player."""

    MIN_INTERVAL = 0.01
    MAX_INTERVAL = 0.50

    def __init__(self, enabled: bool = False, step_interval: float = 0.08, tracer: Any = None) -> None:
        self.enabled = enabled
        self.tracer = tracer
        self.step_interval = max(self.MIN_INTERVAL, min(self.MAX_INTERVAL, step_interval))
        self.stop_before_exodus = False
        self.one_goal_mode = False
        self.one_goal: str | None = None  # None: taken at the first look that has one
        self.notes: Any = None
        self.subgoal: Any = None
        self._timer = 0.0
        self._player: Any = None
        self._party: Any = None  # the party the player was made for
        self._stopped_before_exodus = False
        self._menus: Any = None  # the old autoplay, for the title and roster
        self._discovery = self._changed = False
        self._next = NextGoal()

    @property
    def discovery(self) -> bool:
        """The mode; changed while it plays, a fresh player takes over."""
        return self._discovery

    @discovery.setter
    def discovery(self, value: bool) -> None:
        self._changed = self._player is not None and value != self._discovery
        self._discovery = value

    # --- the keys -------------------------------------------------------
    def toggle(self) -> bool:
        self.enabled = not self.enabled
        self.one_goal_mode, self.one_goal = False, None
        self._timer = 0.0
        return self.enabled

    def full_autoplay_key(self) -> bool:
        """F9: on or off; in one-goal mode, on without the stop."""
        if self.enabled and self.one_goal_mode:
            self.one_goal_mode, self.one_goal = False, None
            return True
        return self.toggle()

    def one_goal_key(self, state_machine: Any) -> bool:
        """F8: play until the next goal; in one-goal mode, off."""
        if self.enabled and self.one_goal_mode:
            return self.toggle()
        if not self.enabled:
            self.toggle()
        self.one_goal_mode, self.one_goal = True, self._goal()
        return True

    def adjust_speed(self, faster: bool) -> float:
        """[ and ]: the step interval, as the old autoplay's."""
        if faster:
            self.step_interval = max(self.MIN_INTERVAL, round(self.step_interval * 0.7, 3))
        else:
            self.step_interval = min(self.MAX_INTERVAL, round(self.step_interval / 0.7, 3))
        return self.step_interval

    # --- each frame -----------------------------------------------------
    def update(self, dt: float, state_machine: Any) -> bool:
        """One frame: at most one step, once the step interval has passed.
        True when a key was pressed."""
        sm = state_machine
        if not self.enabled and self._player is not None:
            self._player.hands.stop(sm)  # the switches the hands turned on go back
            self._player = None
            if self._party is not None:  # what it knew stays with the party, without the player
                self._party.autoplay2 = self._party.autoplay2_knows()
        sm.autoplay_enabled = self.enabled
        sm.autoplay_step_interval = self.step_interval
        sm.autoplay_one_goal = self.one_goal_mode
        if not self.enabled:
            sm.autoplay_goal = self._next.look(dt, sm, self.discovery)
            return False
        if self._next.busy:  # a second at most
            sm.autoplay_subgoal = None
            return False
        self._next.forget()
        screen = sm.current_screen
        if getattr(screen, "victory_exit_pending", False):
            self._timer = 0.0
            return False
        if hasattr(screen, "auto_combat_interval"):  # the speed keys reach the fights
            screen.auto_combat_interval = self.step_interval
        self._timer = min(self._timer + dt, self.step_interval)
        if self._timer < self.step_interval:
            return False
        if type(screen).__name__ in MENUS:  # not the player's: the old autoplay's menu steps play them
            return self._menu_step(sm)
        if self._at_the_gate(sm) or self._at_the_next_goal(sm):
            return False
        answer = self.step(sm)
        if isinstance(answer, Press):
            self._timer = 0.0
        return isinstance(answer, Press)

    def step(self, sm: Any) -> Any:
        """One step of the player (a fresh one for a new party), and the
        panel's goal from it."""
        party = getattr(sm.current_screen, "party", None)
        if self._player is None or self._changed or (party is not None and party is not self._party):
            self._new_player(sm, party)
        answer = self._player.step(sm)
        sm.autoplay_goal = self._player.why()
        self.subgoal = SimpleNamespace(rows=self._player.said())
        sm.autoplay_subgoal = self.subgoal
        if self.tracer is not None and isinstance(answer, Press):
            self._trace(sm, answer.key)
        party = getattr(sm.current_screen, "party", party)
        over = party is not None and (
            party.exodus_defeated or (party.members and party.is_party_dead())
        )
        if answer == Failed("over") or over:
            self._off(sm)
        return answer

    def _trace(self, sm: Any, key: str) -> None:
        errands = self._player.planner.errands
        goal = SimpleNamespace(name=errands[0].emergency or errands[0].need) if errands else None
        self.tracer.record_step(
            sm, key_code(key), goal=goal, why="<".join(e.way for e in reversed(errands)) or None,
            sub="; ".join(f"{row[0]}: {row[1]}" for row in self.subgoal.rows),
        )

    def _new_player(self, sm: Any, party: Any) -> None:
        from py_exodus.player.player import Player

        if self._player is not None:
            self._player.hands.stop(sm)
        if party is not self._party:
            self._stopped_before_exodus = False  # a new game stops at the gate again
        known = party.autoplay2_knows() if self.discovery and party is not None else None
        self._player = Player.for_game(known, sm.asset_mgr, self.discovery)
        if self.discovery and party is not None:
            party.autoplay2 = self._player.known
        self._party, self._changed = party, False

    def _menu_step(self, sm: Any) -> bool:
        """The title or the roster: the old autoplay's menu steps."""
        from py_exodus.autoplay.controller import AutoPlayController

        if self._menus is None:
            self._menus = AutoPlayController(enabled=True)
        self._menus.enabled = True
        self._menus.tracer = self.tracer
        key = self._menus.step(sm)
        if not self._menus.enabled:  # a game over on the title, a dead party
            self._off(sm)
        sm.autoplay_subgoal = self.subgoal
        self._timer = 0.0
        return key is not None

    def _at_the_gate(self, sm: Any) -> bool:
        """Stop Before Castle of Death: at its gate, once a game, autoplay
        goes off so the player goes in."""
        if not self.stop_before_exodus or self._stopped_before_exodus:
            return False
        screen = sm.current_screen
        party = getattr(screen, "party", None)
        if (
            type(screen).__name__ != "OverworldScreen"
            or getattr(screen, "map_id", SOSARIA) != SOSARIA
            or party is None
            or not any(
                gate.dest_map_id == MAP_NAME_TO_ID["EXODUS"] and (gate.x, gate.y) == (party.x, party.y)
                for gate in sm.asset_mgr.map_defs[SOSARIA].portals
            )
        ):
            return False
        self._stopped_before_exodus = True
        self._off(sm)
        log = getattr(screen, "text_log", None)
        if log is not None:
            log.add_message("Autoplay stops at the Castle of Death.")
            log.add_message("Enter when ready (F9 resumes).")
        return True

    def _goal(self) -> str | None:
        """The need of the quest the errands are for; None before the first,
        and while there is only an emergency to see to."""
        errands = self._player.planner.errands if self._player is not None else ()
        return errands[0].need if errands and not errands[0].emergency else None

    def _at_the_next_goal(self, sm: Any) -> bool:
        """One-goal mode: off once the goal is another, back on a map with
        nothing pending."""
        from py_exodus.autoplay.controller import _safe_stop

        goal = self._goal() if self.one_goal_mode else None
        if goal is None or not _safe_stop(sm.current_screen):
            return False
        if self.one_goal is None:
            self.one_goal = goal
        if goal == self.one_goal:
            return False
        label = self._player.said()[0][1]
        self._off(sm)
        sm.current_screen.text_log.add_message(f"Autoplay stops. Next: {label}.")
        return True

    def _off(self, sm: Any) -> None:
        self.enabled = False
        self.one_goal_mode, self.one_goal = False, None
        self._timer = 0.0
        sm.autoplay_enabled = sm.autoplay_one_goal = False
        sm.autoplay_goal = ""  # what it was doing is over: the panel's next goal is not this
