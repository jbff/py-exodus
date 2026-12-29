"""Start and title screen for Ultima III: Exodus."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from py_exodus.entities.party import Party
from py_exodus.screens.base import BaseScreen
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_GREEN,
    EGA_BRIGHT_RED,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_YELLOW,
    get_hud_font,
)

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager


class StartScreen(BaseScreen):
    """Title and main menu screen for py-exodus."""

    def __init__(
        self,
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        party: Party | None = None,
        return_screen: BaseScreen | None = None,
        game_over: bool = False,
        won: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.asset_mgr = asset_mgr
        self.audio = audio
        self.party = party
        # Task 2 death flow: True when routed here because the party perished
        self.game_over: bool = game_over
        # Back from the victory ending: the won party is kept only for
        # autoplay and the trace; the roster reads the save from disk.
        self.won: bool = won

        self.options = [
            ("Journey Onward", self._start_journey),
            ("New Game / Roster", self._new_game),
            ("Book of Lore", self._open_book),
            ("Return to the View", self._open_view),
            ("Settings", self._open_settings),
            ("Autoplay", self._open_autoplay_settings),
            ("Quit", self._quit),
        ]
        #: Set when Quit was chosen (the game loop gets a QUIT event).
        self.quit_requested: bool = False
        self.selected_idx = 0
        #: Each block's (top, bottom) on the screen last drawn: logo,
        #: tagline, menu, footer.
        self.layout: dict[str, tuple[int, int]] = {}

        # Title art (C64-style, assets/graphics/title)
        self.logo_image: pygame.Surface | None = None
        self.exodus_image: pygame.Surface | None = None
        self._load_visual_assets()

    def _load_visual_assets(self) -> None:
        """The C64-style title art: "Ultima III" and "pyExodus"."""
        if self.asset_mgr is None:
            return
        try:
            from py_exodus.assets import load_image_surface

            self.logo_image = load_image_surface(
                self.asset_mgr.resolve_path("graphics", "title", "ultima3.png"))
            self.exodus_image = load_image_surface(
                self.asset_mgr.resolve_path("graphics", "title", "pyexodus.png"))
        except Exception:
            pass

    def on_enter(self) -> None:
        super().on_enter()
        # The main menu is quiet. It used to loop the intro's dissolve noise
        # forever, which also kept the View's songs from
        # starting (user 2026-11-23).
        if self.audio is not None:
            self.audio.stop_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return

        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected_idx = (self.selected_idx - 1) % len(self.options)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected_idx = (self.selected_idx + 1) % len(self.options)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.options[self.selected_idx][1]()
        elif event.key in (pygame.K_1, pygame.K_j):
            self.selected_idx = 0
            self._start_journey()
        elif event.key in (pygame.K_2, pygame.K_m, pygame.K_n):
            self.selected_idx = 1
            self._new_game()
        elif event.key in (pygame.K_3, pygame.K_b):
            self.selected_idx = 2
            self._open_book()
        elif event.key in (pygame.K_4, pygame.K_r):  # LairWare MainMenu 'R'
            self.selected_idx = 3
            self._open_view()
        elif event.key in (pygame.K_5, pygame.K_o):  # Options
            self.selected_idx = 4
            self._open_settings()
        elif event.key in (pygame.K_6, pygame.K_a):  # Autoplay
            self.selected_idx = 5
            self._open_autoplay_settings()
        elif event.key in (pygame.K_7, pygame.K_q):
            self.selected_idx = 6
            self._quit()

    CREDITS = (
        "Ultima III: Exodus \u00a9 1983 Richard Garriott / Origin Systems  \u00b7  Music by Kenneth W. Arnold",
        "py-exodus \u00a9 2026  \u00b7  Java port gdx-exodus by Paul Antinori  \u00b7  Mac port by LairWare (Leon McNeill)",
    )

    #: Gaps of the title screen at 960 pixels wide (the layout scales with
    #: the width): logo to tagline, and the least room the menu keeps from
    #: the tagline above and the footer below. The menu sits in the middle
    #: of the space between the tagline and the footer.
    TAGLINE_GAP = 20
    MENU_MIN_GAP = 24
    MENU_BAR_COLOUR = (24, 72, 24)
    MENU_ROW_GAP = 3

    def render(self, surface: pygame.Surface) -> None:
        w, h = surface.get_width(), surface.get_height()
        surface.fill(EGA_BLACK)
        k = w / 960.0
        px = lambda v: max(1, int(round(v * k)))  # noqa: E731
        #: Each block's (top, bottom) on the screen last drawn (tests).
        layout: dict[str, tuple[int, int]] = {}

        def blit_pixel_art(img, times, y):
            """Whole-number nearest-neighbour scale: the art stays blocky."""
            n = max(1, round(times * k))
            sw, sh = img.get_width() * n, img.get_height() * n
            surface.blit(pygame.transform.scale(img, (sw, sh)), ((w - sw) // 2, y))
            return y + sh

        y = px(6)
        top = y
        if self.logo_image is not None:
            y = blit_pixel_art(self.logo_image, 2, y) + px(4)
        if self.exodus_image is not None:
            y = blit_pixel_art(self.exodus_image, 3, y)
        else:
            t = get_hud_font(size=px(48), font_name="BarlowSemiCondensed-SemiBold.ttf").render(
                "ULTIMA III: EXODUS", True, EGA_YELLOW)
            surface.blit(t, ((w - t.get_width()) // 2, y))
            y += t.get_height()
        layout["logo"] = (top, y)

        y += px(self.TAGLINE_GAP)
        top = y
        tag_font = get_hud_font(size=px(24), font_name="BarlowSemiCondensed-SemiBold.ttf")
        for line in ("From the depths of hell...", "...he comes for vengeance!"):
            t = tag_font.render(line, True, EGA_BRIGHT_RED)
            surface.blit(t, ((w - t.get_width()) // 2, y))
            y += t.get_height()
        layout["tagline"] = (top, y)
        tag_bottom = y

        # The footer: the key hint and the credits, at the bottom.
        small = get_hud_font(size=px(14))
        lines = [f"Arrows and Enter, or 1-{len(self.options)}"] + list(self.CREDITS)
        yb = h - px(8) - len(lines) * small.get_linesize()
        layout["footer"] = (yb, yb + len(lines) * small.get_linesize())

        menu_font = get_hud_font(size=px(20))
        # No word of the game just ended (user 2026-12-09): won or lost,
        # the menu is the menu.
        rows: list[tuple[pygame.Surface, bool]] = []
        for i, (label, _) in enumerate(self.options):
            sel = i == self.selected_idx
            rows.append((menu_font.render(
                label, True, EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY), sel))
        row_gap = px(self.MENU_ROW_GAP)
        block = sum(t.get_height() for t, _ in rows) + row_gap * (len(rows) - 1)
        # In the middle of the room between the tagline and the footer, but
        # never closer to the tagline than the least gap.
        room = yb - tag_bottom
        y = tag_bottom + max(px(self.MENU_MIN_GAP), (room - block) // 2)
        top = y
        # The chosen row: green text on a dark green bar as wide as the
        # widest item (user 2026-12-03: no ">" marker).
        bar_w = max(t.get_width() for t, _ in rows[-len(self.options):]) + px(32)
        bar_pad = max(1, row_gap // 2)
        for t, sel in rows:
            x = (w - t.get_width()) // 2
            if sel:
                bar = pygame.Rect(0, 0, bar_w, t.get_height() + bar_pad * 2)
                bar.center = (w // 2, y + t.get_height() // 2)
                pygame.draw.rect(surface, self.MENU_BAR_COLOUR, bar,
                                 border_radius=max(1, px(4)))
            surface.blit(t, (x, y))
            y += t.get_height() + row_gap
        layout["menu"] = (top, y - row_gap)

        for i, line in enumerate(lines):
            t = small.render(line, True, EGA_DARK_GRAY if i == 0 else EGA_LIGHT_GRAY)
            surface.blit(t, ((w - t.get_width()) // 2, yb + i * small.get_linesize()))

        from py_exodus import display_version

        v = small.render(display_version(), True, EGA_DARK_GRAY)
        surface.blit(v, (w - v.get_width() - px(8), h - px(8) - v.get_height()))
        self.layout = layout

    def _start_journey(self) -> None:
        """Begin or resume the adventure in the overworld.

        Journey Onward ALWAYS reads the on-disk party save
        (saves/party.json), never screen-attached state (after a wipe that
        would be a dead party). Save missing, unreadable, or its first member
        unnamed → the roster screen. There is no default party on this path.
        """
        party, world_state, unreadable = self.saved_journey(self.asset_mgr)
        if party is None:
            self._new_game(
                "The saved game could not be read. Form a party to start anew."
                if unreadable else None
            )
            return
        self.journey_onward(party, world_state)

    #: A member's whole-number fields, as a save holds them.
    _MEMBER_NUMBERS = (
        "strength", "dexterity", "intelligence", "wisdom", "hp", "max_hp", "mp",
        "level", "exp", "keys", "gems", "torches", "powder", "food", "gold", "food_tenths",
    )

    @classmethod
    def _check_save(cls, party: Party, world_state: Any, asset_mgr: Any) -> None:
        """Raise ValueError for a save the game cannot play: a member's
        number that is no number, or a Sosaria block the surface
        cannot rebuild (a whirlpool without its four numbers, a monster
        without a place). A monster of a kind the game does not have, as
        saves from before 1.0 hold, is left out on load. A block that is no
        dict counts as none."""
        def whole(v: Any) -> bool:
            return isinstance(v, (int, float)) and not isinstance(v, bool)

        for m in party.members:
            char = getattr(m, "character", m)
            if not all(whole(getattr(char, f, 0)) for f in cls._MEMBER_NUMBERS):
                raise ValueError("a member's number is not a number")
        if not isinstance(world_state, dict):
            return
        whirl = world_state.get("whirlpool")
        if whirl is not None and not (
            isinstance(whirl, dict) and all(whole(whirl.get(k)) for k in ("x", "y", "dx", "dy"))
        ):
            raise ValueError("the whirlpool is not four numbers")
        monsters = world_state.get("monsters")
        for mon in monsters if isinstance(monsters, list) else ():
            if not isinstance(mon, dict):
                raise ValueError("a monster is not a record")
            tile = str(mon.get("tile_name", "")).lower()
            if not tile:
                continue  # skipped on load
            if not (whole(mon.get("x", 0)) and whole(mon.get("y", 0)) and whole(mon.get("hp", 0) or 0)):
                raise ValueError("a monster's numbers are not numbers")
            if asset_mgr is not None and asset_mgr.get_creature(tile) is None:
                continue  # a kind the game no longer has: skipped on load

    @classmethod
    def saved_journey(cls, asset_mgr: Any = None) -> tuple[Party | None, dict[str, Any] | None, bool]:
        """The saved party Journey Onward would start, with its Sosaria
        state, and whether the save was unreadable. The party is None when
        there is none to start: no save, an unreadable one, the first member
        unnamed, or every member dead (a wiped save is never resumed).
        ``asset_mgr`` lets the check know the game's monsters."""
        party = None
        world_state: dict[str, Any] | None = None
        unreadable = False
        try:
            from py_exodus.save_system import SaveSystem

            from py_exodus.paths import party_save_path

            json_p = party_save_path()
            if json_p.exists():
                # The whole save record is read (party + per-map objects/monsters);
                # the screen extras (overworld/dungeon blocks) ride along in the
                # same document.
                data = SaveSystem.load_game_data(json_p)
                party = Party.from_dict(data)
                world_state = data.get("overworld")
                cls._check_save(party, world_state, asset_mgr)
        except Exception:
            party = None
            unreadable = True

        # The record must exist and its first member must be named, else the
        # party-management (roster) screen opens. Also fall back when every
        # member is dead so Journey Onward never resumes a wiped save.
        if (
            party is None
            or not party.members
            or not party.members[0].name.strip()
            or party.is_party_dead()
        ):
            return None, None, unreadable
        return party, world_state, unreadable

    def journey_onward(self, party: Party, world_state: dict[str, Any] | None) -> None:
        """Start ``party`` on Sosaria (as saved_journey read it)."""
        self.party = party
        # Journey Onward always resumes on Sosaria: the surface (LW Party[3]
        # 0).
        self.party.dungeon_level = 0

        from py_exodus.screens.overworld import OverworldScreen

        # The saved Sosaria objects and monsters are rebuilt onto the map
        # on load.
        overworld = OverworldScreen(
            party=self.party,
            asset_mgr=self.asset_mgr,
            audio=self.audio,
            return_screen=self,
            manager=self.manager,
            world_state=world_state,
        )
        if self.manager is not None:
            self.manager.set_screen(overworld)
        else:
            self.next_screen = overworld
            self.is_finished = True

    @classmethod
    def watch(cls, screen: BaseScreen, party: Party, world_state: dict[str, Any] | None) -> None:
        """Journey Onward with ``party`` from ``screen``, a menu over the
        title, with Full Autoplay on (as F9 turns it on)."""
        manager = screen.manager
        start = screen.return_screen
        if not isinstance(start, cls):
            start = cls(asset_mgr=screen.asset_mgr, audio=screen.audio, manager=manager)
        start.game_over = start.won = False
        start.journey_onward(party, world_state)
        turn_on = getattr(manager, "start_full_autoplay", None)
        if callable(turn_on):
            turn_on()
            return
        ctrl = getattr(manager, "autoplay_controller", None)
        if ctrl is not None and not ctrl.enabled:
            ctrl.toggle()
        if manager is not None:
            manager.autoplay_enabled = True

    def _new_game(self, note: str | None = None) -> None:
        """Open Roster and Party formation screen to select and assemble
        party; ``note`` is said there (why Journey Onward came here)."""
        from py_exodus.screens.roster_screen import RosterScreen

        active_party = (
            None
            if (
                self.game_over
                or self.won
                or (
                    self.party is not None
                    and self.party.members
                    and self.party.is_party_dead()
                )
            )
            else self.party
        )
        if active_party is None:
            # LairWare FormPartyDialog (UltimaNew.c:128-134): a saved party
            # in play is the existing party; the roster screen shows it and
            # won't form another until it is dispersed (user ruling Q2). A
            # wiped party too (user 2026-12-09): it stays formed, dead, until
            # dispersed.
            active_party = self._load_saved_party()
        roster_scr = RosterScreen(
            party=active_party,
            asset_mgr=self.asset_mgr,
            audio=self.audio,
            return_screen=self,
            manager=self.manager,
        )
        if note:
            roster_scr.text_log.add_message(note)
        if self.manager is not None:
            self.manager.push_screen(roster_scr)
        else:
            self.next_screen = roster_scr
            self.is_finished = True

    @staticmethod
    def _load_saved_party() -> Party | None:
        """The party in saves/party.json, living or dead, if there is one
        (Journey Onward never resumes a dead one: saved_journey)."""
        try:
            from py_exodus.save_system import SaveSystem

            from py_exodus.paths import party_save_path

            path = party_save_path()
            if not path.exists():
                return None
            party = Party.from_dict(SaveSystem.load_game_data(path))
        except Exception:
            return None
        return party if party.members else None

    def _open_view(self) -> None:
        """LairWare's 'R': the View (Demo()) until a key."""
        from py_exodus.screens.intro import IntroScreen

        view = IntroScreen(asset_mgr=self.asset_mgr, audio=self.audio, view_only=True)
        if self.manager is not None:
            self.manager.push_screen(view)
        else:
            self.next_screen = view
            self.is_finished = True

    def _open_settings(self) -> None:
        """The Settings screen (tile set, music, dungeon view, pictures,
        message font), over the main menu."""
        from py_exodus.screens.settings_screen import SettingsScreen

        screen = SettingsScreen(
            asset_mgr=self.asset_mgr, audio=self.audio, return_screen=self,
            manager=self.manager,
        )
        if self.manager is not None:
            self.manager.push_screen(screen)
        else:
            self.next_screen = screen
            self.is_finished = True

    def _open_autoplay_settings(self) -> None:
        """The Autoplay screen (its settings, and watching a party play),
        over the main menu."""
        from py_exodus.screens.autoplay_settings_screen import AutoplaySettingsScreen

        screen = AutoplaySettingsScreen(
            asset_mgr=self.asset_mgr, audio=self.audio, return_screen=self,
            manager=self.manager,
        )
        if self.manager is not None:
            self.manager.push_screen(screen)
        else:
            self.next_screen = screen
            self.is_finished = True

    def _quit(self) -> None:
        """Quit the program: the game loop's QUIT event ends it cleanly
        (GameApp.cleanup stops the music and closes pygame)."""
        self.quit_requested = True
        try:
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        except pygame.error:
            pass

    def _open_book(self) -> None:
        """Open the Book of Lore."""
        self.open_book()
