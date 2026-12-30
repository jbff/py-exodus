"""Game state machine and screen transition manager for py-exodus."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from py_exodus.screens.base import BaseScreen

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager
    from py_exodus.entities.party import Party


#: Keys that are only modifiers or locks (held for a chord): never an
#: action, never traced, never a card's "any key".
MODIFIER_KEYS = frozenset((
    pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL,
    pygame.K_LALT, pygame.K_RALT, pygame.K_LMETA, pygame.K_RMETA,
    pygame.K_LGUI, pygame.K_RGUI, pygame.K_CAPSLOCK, pygame.K_NUMLOCK,
    pygame.K_SCROLLOCK, pygame.K_MODE,
))


#: The screens with no game in play.
MENUS = ("StartScreen", "RosterScreen")


class StateMachine:
    """Manages active screen, screen stack transitions, event routing, updates, and rendering."""

    def __init__(
        self,
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        initial_screen: BaseScreen | None = None,
        party: Party | None = None,
        **kwargs: Any,
    ) -> None:
        self.asset_mgr = asset_mgr
        self.audio = audio
        self.party = party
        self.screen_stack: list[BaseScreen] = []
        #: F6 while autoplay runs: the panel for that run only (tracker_shown).
        self._run_tracker: bool | None = None
        self.autoplay_enabled = False
        self.autoplay_step_interval: float | None = None
        self.autoplay_one_goal: bool = False  # F8: autoplay until the goal changes
        #: The panel's Goal line, or its Next goal, in the words of whoever plays,
        #: or would ("": none to show); None: the old autoplay's planner's goal.
        self.autoplay_goal: str | None = None
        self.autoplay_controller: Any = None
        self.auto_combat_enabled: bool = False
        # LairWare classic AutoSave (user ruling 2026-11-25): only the
        # player's own windowed game turns it on (GameApp); headless runs,
        # batches and tests never write the save (save_system.autosave_allowed).
        self.autosave_enabled: bool = False
        # Settings -> Save on Death (user ruling 2026-12-04): whether a
        # death or a wipe runs that autosave. On, as on the C64.
        self.death_save: bool = True
        # Settings -> Quest Tracker, F6 in the game (user 2026-12-20): the
        # player's own choice; what is on screen is ``tracker_shown``.
        self.quest_tracker: bool = True
        # --autoplay-version, for
        # a game no autoplay has played yet (``autoplay_for``).
        from py_exodus.settings import OPTION_BY_KEY

        self.autoplay_version: str = OPTION_BY_KEY["autoplay_version"].default
        # --switch-autoplay, for testing: that setting counts for every game.
        self.switch_autoplay = False
        # The spell card F4 opens: the one last shown (Tab switches it).
        self.quickref_spell_card: str = "wizard"
        # The settings given on the command line this run (main sets it;
        # the Settings screen marks them).
        self.cli_settings: set[str] = set()
        #: The look in effect at start-up (settings.resolve_args).
        self.cli_look: str | None = None

        if initial_screen is not None:
            self.set_screen(initial_screen)
        else:
            # Default to StartScreen
            from py_exodus.screens.start import StartScreen

            start_screen = StartScreen(
                asset_mgr=self.asset_mgr,
                audio=self.audio,
                party=self.party,
                manager=self,
            )
            self.set_screen(start_screen)

    @property
    def current_screen(self) -> BaseScreen | None:
        """Return currently active screen on top of the stack."""
        if self.screen_stack:
            return self.screen_stack[-1]
        return None

    def game_party(self) -> Party | None:
        """The party of the game in play; None on the title and the roster."""
        if any(type(s).__name__ in MENUS for s in self.screen_stack):
            return None
        return next((p for s in reversed(self.screen_stack) if (p := getattr(s, "party", None)) is not None), None)

    def committed_autoplay(self, party: Party | None) -> str | None:
        """The autoplay ``party``'s game must go on with; None: the setting decides."""
        from py_exodus.settings import OPTION_BY_KEY

        version = getattr(party, "autoplay_version", None)
        if self.switch_autoplay:
            return None
        return version if version in OPTION_BY_KEY["autoplay_version"].choices else None

    def autoplay_for(self, party: Party | None) -> str:
        """Which autoplay plays ``party``'s game."""
        return self.committed_autoplay(party) or self.autoplay_version

    def set_screen(self, screen: BaseScreen) -> None:
        """Set active screen, replacing the current screen stack."""
        if self.current_screen is not None:
            self.current_screen.on_exit()

        screen.manager = self
        self.screen_stack = [screen]
        self._clear_sfx()
        screen.on_enter()

    def _clear_sfx(self) -> None:
        """A new screen starts with no sound effect left over from the
        last (it enters, and may start its own, after this)."""
        clear = getattr(self.audio, "clear_sfx", None)
        if callable(clear):
            clear()

    def push_screen(self, screen: BaseScreen) -> None:
        """Push a screen onto the stack (e.g. CombatScreen or ShrineScreen)."""
        if self.current_screen is not None:
            under = self.current_screen
            under.covered = bool(getattr(screen, "is_overlay", False))
            try:
                under.on_exit()
            finally:
                under.covered = False
            if screen.return_screen is None:
                screen.return_screen = self.current_screen

        screen.manager = self
        self.screen_stack.append(screen)
        self._clear_sfx()
        screen.on_enter()

    def pop_screen(self) -> BaseScreen | None:
        """Pop the current screen and restore the previous screen on stack."""
        if len(self.screen_stack) > 1:
            popped = self.screen_stack.pop()
            popped.on_exit()

            top = self.screen_stack[-1]
            self._clear_sfx()
            # Back from the Book or a card: the screen's music goes on as
            # it was (a once-only song keeps its next, a fixture's song its
            # place); back from anything else, the screen sets its own.
            top.overlay_return = bool(getattr(popped, "is_overlay", False))
            try:
                top.on_enter()
            finally:
                top.overlay_return = False
            return popped
        return None

    @property
    def autoplay_enabled(self) -> bool:
        """Whether autoplay is playing."""
        return self._autoplay_enabled

    @autoplay_enabled.setter
    def autoplay_enabled(self, on: bool) -> None:
        self._autoplay_enabled = on
        if not on:  # the run is over, and F6's choice for it
            self._run_tracker = None

    @property
    def tracker_shown(self) -> bool:
        """Whether the quest tracker is on screen, or the last clues (user
        2026-12-22): while autoplay runs its mode says, the tracker for
        Walkthrough and the clues for Discovery, unless F6 switched them for
        this run; else the player's own choice."""
        if not self.autoplay_enabled:
            return self.quest_tracker
        if self._run_tracker is not None:
            return self._run_tracker
        return not getattr(self.autoplay_controller, "discovery", False)

    def toggle_quest_tracker(self) -> None:
        """F6: the quest tracker on or off, kept like the Settings row; while
        autoplay runs, for that run only."""
        from py_exodus import settings

        if self.autoplay_enabled:
            self._run_tracker = not self.tracker_shown
            return
        self.quest_tracker = not self.quest_tracker
        saved = settings.load_saved()
        saved["quest_tracker"] = "on" if self.quest_tracker else "off"
        settings.save_settings(saved)

    def handle_event(self, event: pygame.event.Event) -> None:
        """Route input event to active screen and process any triggered transitions."""
        cur = self.current_screen
        if cur is None:
            return
        # A modifier or lock key alone is no key to the game: Shift before a
        # letter, or Alt+Tab away, passed a turn on the map screens.
        if event.type == pygame.KEYDOWN and event.key in MODIFIER_KEYS:
            return

        # F1 is bound globally so the Book of Lore can be opened from the
        # title screen and each game screen.
        # Quick-reference cards (py-exodus addition): F3 commands, F4 spells,
        # over any game screen. An open card takes F3/F4 itself (switch or
        # close) and F1 closes it like any other key.
        from py_exodus.screens.quickref import QuickRefScreen

        if (
            event.type == pygame.KEYDOWN
            and event.key in (pygame.K_F3, pygame.K_F4)
            and not isinstance(cur, QuickRefScreen)
        ):
            if getattr(cur, "allows_quick_reference", False) and not cur.is_finished:
                cur.open_quick_reference(
                    "commands" if event.key == pygame.K_F3 else self.quickref_spell_card
                )
            return

        # F5: the notebook (ui/notebook.py), over any game screen.
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F6 and getattr(
            self.current_screen, "stats_panel", None
        ) is not None:
            self.toggle_quest_tracker()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F5:
            from py_exodus.ui.notebook import NotebookScreen

            if isinstance(cur, NotebookScreen):
                cur.exit_screen()
                self._check_screen_transition(cur)
                return
            if getattr(cur, "allows_quick_reference", False) and not cur.is_finished:
                party = getattr(cur, "party", None)
                if party is not None:
                    self.push_screen(NotebookScreen(party, return_screen=cur, manager=self))
                return

        # F10: Settings, the cheats with them, over any game screen; F10
        # again (or Esc) goes back to it (user 2026-12-29).
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F10:
            from py_exodus.screens.settings_screen import SettingsScreen

            if isinstance(cur, SettingsScreen):
                cur.exit_screen()
                self._check_screen_transition(cur)
                return
            if getattr(cur, "allows_quick_reference", False) and not cur.is_finished:
                self.push_screen(SettingsScreen(
                    asset_mgr=self.asset_mgr, audio=self.audio, return_screen=cur, manager=self,
                    party=self.game_party(),
                ))
                return

        if event.type == pygame.KEYDOWN and event.key == pygame.K_F1:
            from py_exodus.screens.book import BookScreen

            # Defensive: never mount the book over a finished screen whose
            # transition is still pending.
            # A screen can opt out (``allows_book``): the ending does, and
            # F1 is then a key like any other to it.
            if (
                not isinstance(cur, (BookScreen, QuickRefScreen))
                and not cur.is_finished
                and getattr(cur, "allows_book", True)
            ):
                cur.open_book()
                return

        cur.handle_event(event)
        self._check_screen_transition(cur)

    def update(self, dt: float) -> None:
        """Advance time-dependent logic on active screen and check transitions."""
        cur = self.current_screen
        if cur is None:
            return

        cur.update(dt)
        self._check_screen_transition(cur)

    def render(self, surface: pygame.Surface) -> None:
        """Render active screen contents onto target surface."""
        cur = self.current_screen
        if cur is not None:
            cur.render(surface)

    def _check_screen_transition(self, cur: BaseScreen) -> None:
        """Process screen completion or requested transition."""
        if cur is not self.current_screen:
            return

        if not cur.is_finished:
            return

        next_scr = cur.next_screen
        cur.next_screen = None

        if next_scr is not None and next_scr is not cur.return_screen:
            # Genuine transition to a new screen
            self.set_screen(next_scr)
        elif len(self.screen_stack) > 1:
            # Pop the finished screen to reveal the parent screen on stack
            self.pop_screen()
        elif next_scr is not None:
            self.set_screen(next_scr)
        elif cur.return_screen is not None:
            self.set_screen(cur.return_screen)
