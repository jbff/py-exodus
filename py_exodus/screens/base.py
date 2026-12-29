"""BaseScreen abstract interface for py-exodus screens."""
from __future__ import annotations

from abc import ABC
from typing import Any

import pygame
from py_exodus import audio as sfx


class BaseScreen(ABC):
    """Abstract base class for all game screens in py-exodus."""

    #: F3/F4 open the quick-reference cards over this screen (the map,
    #: town, dungeon and combat screens; not the title, intro or roster).
    allows_quick_reference: bool = False
    #: F1 opens the Book of Lore over this screen (StateMachine.handle_event).
    allows_book: bool = True
    #: MapType value spells are cast under on this screen (None: no casting).
    spell_map_type: str | None = None
    #: An overlay (the Book, a quick-reference card) pauses the screen under
    #: it and leaves its music alone: the screen keeps what plays (Lord
    #: British's song, a shrine's, a shop's) when the overlay closes.
    is_overlay: bool = False
    #: Set by the StateMachine while an overlay opens over this screen
    #: (``covered``: in on_exit) or closes back to it (``overlay_return``:
    #: in on_enter), so the screen leaves its music as it is.
    covered: bool = False
    overlay_return: bool = False
    #: The screen's message log and prompt line; None on a screen without one.
    text_log: Any = None

    def __init__(
        self,
        return_screen: BaseScreen | None = None,
        manager: Any | None = None,
        **kwargs: Any,
    ) -> None:
        self.return_screen: BaseScreen | None = return_screen
        self.next_screen: BaseScreen | None = None
        self.manager: Any | None = manager
        self.is_finished: bool = False
        self.is_active: bool = True

    @property
    def waiting(self) -> str:
        """What the screen is waiting for: ``command``, ``question`` (a
        prompt is open), ``view`` (Return closes it: Ztats, a gem or the Time
        Lord's picture on any key, a lost fight on Return, Space or Esc),
        ``playing`` (keys are swallowed or only skip) or ``closed`` (no
        longer the current screen, or takes no more commands). A reading
        aid: nothing acts on it."""
        current = getattr(self.manager, "current_screen", self)
        if self.is_finished or current is not self:
            return "closed"
        if self.text_log is not None and self.text_log.is_waiting_for_input:
            return "question"
        return "command"

    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle an incoming pygame input event."""

    def update(self, dt: float) -> None:
        """Advance time-dependent animations, timers, and game logic."""

    def awaits_command(self) -> bool:
        """The game waits for a key here: no question open and nothing playing
        out. The message window then shows its prompt (under a gem's view or
        the Ztats window too, which leave the window as it is)."""
        return not (
            self.is_finished
            or self.text_log.is_waiting_for_input
            or getattr(self, "cannon_fx_playing", False)
            or getattr(getattr(self, "moongate_fx", None), "playing", False)
            or getattr(getattr(self, "cast_flash", None), "holding", False)
        )

    def render(self, surface: pygame.Surface) -> None:
        """Draw the screen contents onto the target display surface."""

    def look_changed(self) -> None:
        """Settings changed the look while this screen waits under it: what
        it took from the assets when it was made is taken afresh."""
        if self.text_log is not None:
            self.text_log.face = getattr(getattr(self, "asset_mgr", None), "ui_font", None)

    def exit_screen(self) -> None:
        """Mark screen as finished and schedule return to previous screen."""
        self.is_finished = True
        self.is_active = False
        self.next_screen = self.return_screen

    def error_tone(self) -> None:
        """The original's error buzz ($FF) at a refusal: INVALID MOVE!,
        <-WHAT?, NOT HERE! (LairWare's ErrorTone, What2 and NotHere,
        UltimaMain.c:2776-2784)."""
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_sfx(sfx.ERROR)

    # -- the original's songs (audio.SONG_*) ---------------------------------

    def place_song(self) -> int | None:
        """The song the original keeps on this screen's place (None: no
        place song)."""
        return None

    def play_song(self, song: int, then: int | None = None) -> None:
        """Play the original's ``song`` here: kept, or once and then
        ``then`` (see audio.play_song). Music only: nothing in the game
        waits on it, and without audio (batches, tests) it does nothing."""
        sfx.play_song(getattr(self, "audio", None), song, then)

    def play_place_song(self) -> None:
        """The place's own song, kept (on entering, back from a fight)."""
        song = self.place_song()
        if song is not None:
            self.play_song(song)

    def song_then_place(self) -> None:
        """``gSongNext`` = the place's song: what plays now finishes its
        pass, then the place's song (after a shop, a shrine, the Time
        Lord)."""
        song = self.place_song()
        if song is not None:
            sfx.then_song(getattr(self, "audio", None), song)

    def peer_song(self) -> None:
        """A peer at a gem (or Vieda): the vision's song once, then the
        place's (C64 $643A, $8DC1; LairWare DrawMiniMap, DrawMiniDng)."""
        self.play_song(sfx.SONG_SHRINE, then=self.place_song())

    def what_tone(self) -> None:
        """The original's WHAT? beep ($FE), LairWare's What()
        (UltimaMain.c:2771-2774, "was 0xFE")."""
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.play_sfx(sfx.WHAT)

    def log_party_messages(self) -> None:
        """Log the lines the party's AgeChars left (STARVING!, POISON!:
        C64 $748B, $73E6), one per member hit. Plain log lines: they never
        wait for a key."""
        party = getattr(self, "party", None)
        take = getattr(party, "take_messages", None)
        text_log = getattr(self, "text_log", None)
        if not callable(take):
            return
        for line in take():
            if text_log is not None:
                text_log.add_message(line)

    def check_party_death(self) -> bool:
        """Route a fully-dead party to the StartScreen game over.

        When combat ends, or a ``PartyDeathException`` surfaces, the start
        screen is set without reviving anyone.

        This is the single screening entry point for the death flow:
        call it immediately after any damage application (tile effects,
        starvation, chest traps, monster attacks, spells — including damage
        applied through the ``chests`` pipeline, which never raises itself)
        and return early when it returns True. Returns True when the party
        is dead and the game-over transition was scheduled.
        """
        party = getattr(self, "party", None)
        if party is None or not party.is_party_dead():
            return False

        # LairWare CheckAllDead (UltimaMain.c:2798-2810): "ALL PLAYERS
        # OUT!", then classic AutoSave writes the dead party before the
        # game-over alert (user ruling 2026-11-25).
        run_hook = getattr(party, "run_autosave_hook", None)
        if callable(run_hook):
            run_hook()
        # ...and the music stops (gSongCurrent = gSongNext = 0, 2809).
        audio = getattr(self, "audio", None)
        if audio is not None and hasattr(audio, "stop_music"):
            audio.stop_music()

        if getattr(self.manager, "autoplay_enabled", False):
            self.manager.autoplay_enabled = False
            text_log = getattr(self, "text_log", None)
            if text_log is not None:
                text_log.add_message(
                    f"PARTY DEAD on turn {party.moves}! Autoplay stopped."
                )
            return True

        self.return_to_title(game_over=True)
        return True

    def return_to_title(self, game_over: bool = False, won: bool = False) -> BaseScreen:
        """End the game: the title screen replaces every screen.

        Shared by the dead party's game over (``check_party_death``) and the
        victory ending (user ruling 2026-11-25: the game ends when Exodus
        falls, as the 8-bit originals did). ``game_over`` marks the dead
        party; the ending passes ``won``. The menu says nothing of either
        (user 2026-12-09). The title keeps the party
        only so autoplay and the trace can tell how the game ended: after
        either end it never hands it on (``StartScreen._new_game``).
        """
        from py_exodus.screens.start import StartScreen

        start_screen = StartScreen(
            asset_mgr=getattr(self, "asset_mgr", None),
            audio=getattr(self, "audio", None),
            party=getattr(self, "party", None),
            manager=self.manager,
            game_over=game_over,
            won=won,
        )
        if self.manager is not None:
            self.manager.set_screen(start_screen)
        else:
            self.is_finished = True
            self.is_active = False
            self.next_screen = start_screen
        return start_screen

    def on_enter(self) -> None:
        """Hook called when screen becomes the active screen."""
        self.is_active = True
        self.is_finished = False

    def _render_stats_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
    ) -> None:
        """Render the sidebar StatsPanel with autoplay, auto-combat, location, and turn count."""
        from py_exodus.assets import MAP_ID_TO_LABEL
        from py_exodus.autoplay.controller import AutoPlayController
        from py_exodus.ui.minimap import Place

        autoplay_on = bool(getattr(self.manager, "autoplay_enabled", False))
        autocombat_on = (
            autoplay_on
            or bool(getattr(self, "auto_combat", False))
            or bool(getattr(self.manager, "auto_combat_enabled", False))
        )
        step_interval = (
            getattr(self.manager, "autoplay_step_interval", None)
            if autoplay_on
            else None
        )
        # A screen with no map of its own (combat) shows where it was
        # raised from: party.map_id stays 0 on Ambrosia and doesn't name
        # the town or dungeon level.
        src = self
        while (
            not hasattr(src, "map_id")
            and getattr(src, "return_screen", None) is not None
        ):
            src = src.return_screen
        map_id = getattr(src, "map_id", getattr(self.party, "map_id", 0))
        label = MAP_ID_TO_LABEL.get(map_id) or f"Map {map_id}"
        state = getattr(src, "state", None)
        place = None  # where the party is, for the mini-map: a fight's is where it began
        game_map = getattr(src, "game_map", None)
        number = AutoPlayController._screen_map_id(src, self.party)
        if state is not None and hasattr(state, "z"):
            if state.dmap is not None:
                place = Place(number, state.dmap, state.x, state.y, state.z)
        elif game_map is not None:
            place = Place(number, game_map, getattr(src, "avatar_x", self.party.x),
                          getattr(src, "avatar_y", self.party.y))
        if state is not None and hasattr(state, "z"):
            location_text = f"{label} L{state.z + 1} ({state.x},{state.y})"
        elif hasattr(src, "avatar_x"):
            location_text = f"{label} ({src.avatar_x},{src.avatar_y})"
        else:
            location_text = f"{label} ({self.party.x},{self.party.y})"
        self.stats_panel.render(
            surface,
            self.party,
            rect=rect,
            autoplay=autoplay_on,
            auto_combat=autocombat_on,
            step_interval=step_interval,
            location_text=location_text,
            sky=self._panel_sky(src),
            subgoal=getattr(self.manager, "autoplay_subgoal", None) if autoplay_on else None,
            one_goal=autoplay_on and bool(getattr(self.manager, "autoplay_one_goal", False)),
            # The goal for the map the party is on, as autoplay reads it
            # (Ambrosia's goal is the Cards, not Sosaria's level-ups).
            goal_map_id=getattr(getattr(src, "game_map", None), "id", None) or map_id,
            manager=self.manager,
            place=place,
            # Only combat has a member whose turn it is (user 2026-12-09).
            show_active=bool(getattr(self, "shows_active_member", False)),
        )

    def _render_ztats(self, surface: pygame.Surface, pane: int) -> None:
        """The Ztats window over the ``pane``-px map pane while it is up
        (``stats_panel.inspect_index`` names the member; see
        py_exodus/ui/ztats_view.py). The party panel and log stay up."""
        stats_panel = getattr(self, "stats_panel", None)
        index = getattr(stats_panel, "inspect_index", None)
        party = getattr(self, "party", None)
        if index is None or party is None or not 0 <= index < len(party.members):
            return
        from py_exodus.ui.stats_panel import _equipment_display_names
        from py_exodus.ui.ztats_view import render_ztats

        from py_exodus.constants import MapType

        asset_mgr = getattr(self, "asset_mgr", None)
        render_ztats(
            surface,
            pygame.Rect(0, 0, pane, pane),
            party.members[index],
            index + 1,
            asset_mgr,
            _equipment_display_names(asset_mgr),
            map_type=MapType(self.spell_map_type) if self.spell_map_type else None,
            only_held=not getattr(self.manager, "tracker_shown", True),
        )

    def _panel_sky(self, src: Any) -> dict | None:
        """The panel's sky row. LairWare's frame always draws the moons
        (UltimaGraphics.c:133) but ShowWind hides the wind in dungeons and
        combat (UltimaMain.c:3305-3340), so screens without their own sky
        (combat, dungeons) show the moons alone; the panel keeps one layout."""
        own = getattr(self, "sky_info", None)
        if callable(own):
            info = own()
            if info is not None:
                return info
        party = getattr(self, "party", None)
        if party is None:
            return None
        parent = getattr(src, "sky_info", None) if src is not self else None
        info = parent() if callable(parent) else None
        if info is None:
            from py_exodus.screens.overworld import sky_info

            info = sky_info(party)
        return {**info, "wind": None, "show_wind": False}

    def on_exit(self) -> None:
        """Hook called when screen transitions away."""
        self.is_active = False

    def open_book(self) -> Any:
        """Open the Book of Lore over this screen.

        F1 anywhere, plus the title menu entry.
        """
        from py_exodus.screens.book import BookScreen

        book = BookScreen(
            return_screen=self,
            manager=self.manager,
            asset_mgr=getattr(self, "asset_mgr", None),
        )
        if self.manager is not None:
            self.manager.push_screen(book)
        else:
            self.next_screen = book
            self.is_finished = True
        return book

    def open_quick_reference(self, card: str = "commands") -> Any:
        """Push a quick-reference card over this screen (F3/F4). Like the
        Book, the screen beneath gets no update while the card is up, so
        the game is paused."""
        from py_exodus.screens.quickref import QuickRefScreen

        ref = QuickRefScreen(card=card, return_screen=self, manager=self.manager)
        if self.manager is not None:
            self.manager.push_screen(ref)
        else:
            self.next_screen = ref
            self.is_finished = True
        return ref
