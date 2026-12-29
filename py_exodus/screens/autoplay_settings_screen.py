"""The main menu's Autoplay screen: autoplay's settings, and watching the
party play.

Setting rows for ``settings.AUTOPLAY_OPTIONS`` (which autoplay plays, Stop
Before Castle of Death, the autoplay mode), kept in ``settings.json`` and put into effect at once.

Then "Watch the current party" (user 2026-12-09: one press from the menu to
a watched game): Journey Onward, with Full Autoplay on. A new party to watch
is started from the roster screen (user 2026-12-29).

A game goes by one autoplay for good (user 2026-12-26). Once the saved game
has, its Autoplay Version row shows that one, greyed, and can't be changed.
The setting itself is for the next game: the roster's question before a new
party starts names it, and Left/Right change it there.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from py_exodus import settings as cfg
from py_exodus.screens.base import BaseScreen
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_CYAN,
    EGA_BRIGHT_GREEN,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_YELLOW,
    get_hud_font,
)

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager


#: The rows under the settings: (id, label, what it does).
ACTIONS: tuple[tuple[str, str, str], ...] = (
    (
        "watch_current",
        "Watch the current party",
        "Journey Onward with Full Autoplay on",
    ),
)

#: The bar and the words of a greyed row that is selected.
GREYED_BAR, GREYED_SELECTED = (45, 45, 45), (140, 140, 140)


class AutoplaySettingsScreen(BaseScreen):
    """Autoplay settings and Watch actions over the main menu (Esc pops back)."""

    def __init__(
        self,
        asset_mgr: AssetManager | None = None,
        audio: AudioManager | None = None,
        return_screen: BaseScreen | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(return_screen=return_screen, **kwargs)
        self.asset_mgr = asset_mgr
        self.audio = audio
        self.options = cfg.AUTOPLAY_OPTIONS
        self.actions = ACTIONS
        self.selected_idx = 0
        self.status_message: str = ""
        self.status_detail: str = ""
        #: The autoplay the saved game goes by; None: free to choose.
        self.committed: str | None = None
        if self.manager is not None:
            from py_exodus.screens.start import StartScreen

            self.committed = self.manager.committed_autoplay(StartScreen.saved_journey(asset_mgr)[0])

        saved = cfg.load_settings()
        self.values: dict[str, str] = {
            o.key: saved.get(o.key, o.default) for o in self.options
        }
        # What is in effect this run (a command-line flag may have set it).
        ctrl = getattr(self.manager, "autoplay_controller", None)
        if ctrl is not None:
            self.values["stop_before_exodus"] = "on" if ctrl.stop_before_exodus else "off"
            self.values["autoplay_mode"] = "discovery" if ctrl.discovery else "walkthrough"
        if self.manager is not None:
            self.values["autoplay_version"] = self.manager.autoplay_version
        all_cli = set(getattr(self.manager, "cli_settings", ()) or ())
        self.cli_keys: set[str] = {o.key for o in self.options if o.key in all_cli}

    @property
    def _row_count(self) -> int:
        return len(self.options) + len(self.actions)

    # -- input --------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if key in (pygame.K_UP, pygame.K_w):
            self.selected_idx = (self.selected_idx - 1) % self._row_count
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.selected_idx = (self.selected_idx + 1) % self._row_count
        elif key in (pygame.K_LEFT, pygame.K_a):
            if self.selected_idx < len(self.options):
                self.cycle(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d):
            if self.selected_idx < len(self.options):
                self.cycle(1)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if self.selected_idx < len(self.options):
                self.cycle(1)
            else:
                action_id = self.actions[self.selected_idx - len(self.options)][0]
                self.trigger_action(action_id)
        elif key == pygame.K_ESCAPE:
            self.exit_screen()

    @property
    def _version_row(self) -> int:
        return [o.key for o in self.options].index("autoplay_version")

    def _greyed(self, row: int) -> bool:
        """The saved game's autoplay is settled."""
        return self.committed is not None and row == self._version_row

    def about(self) -> str:
        """What the selected row does."""
        if self.selected_idx >= len(self.options):
            return self.actions[self.selected_idx - len(self.options)][2]
        option = self.options[self.selected_idx]
        if self._greyed(self.selected_idx):
            return (f"{cfg.display_name(option.key, self.committed)} has played your saved game, "
                    "so that game stays with it. A new game can have the other.")
        return cfg.description(option.key, self.values.get(option.key, option.default))

    def cycle(self, step: int) -> str:
        """Cycle the selected setting option, apply and persist it."""
        row = self.selected_idx
        option = self.options[row]
        if self._greyed(row):
            return self.committed
        names = list(option.choices)
        current = self.values.get(option.key, option.default)
        i = names.index(current) if current in names else 0
        value = names[(i + step) % len(names)]
        self.set_value(option.key, value)
        return value

    def set_value(self, key: str, value: str) -> None:
        """Apply an autoplay setting immediately and save it to settings.json."""
        cfg.apply_setting(key, value, self.asset_mgr, self.audio)
        self.values[key] = value
        ctrl = getattr(self.manager, "autoplay_controller", None)
        if key == "stop_before_exodus" and ctrl is not None:
            ctrl.stop_before_exodus = value == "on"
        if key == "autoplay_version" and self.manager is not None:
            self.manager.autoplay_version = value
        if key == "autoplay_mode" and ctrl is not None:
            ctrl.discovery = value == "discovery"
        cfg.keep_setting(key, value, self.manager)
        self.cli_keys.discard(key)

    def trigger_action(self, action_id: str) -> bool:
        """Run a Watch action. True when the game started with Full
        Autoplay on; False when nothing could start (the status line says
        why)."""
        from py_exodus.screens.start import StartScreen

        if action_id != "watch_current":
            raise ValueError(f"Unknown autoplay action: {action_id!r}")
        party, world_state, _unreadable = StartScreen.saved_journey(self.asset_mgr)
        if party is None:
            self.status_message = "No party to watch."
            self.status_detail = "Form or start one in New Game / Roster."
            return False
        StartScreen.watch(self, party, world_state)
        return True

    # -- drawing ------------------------------------------------------------

    def render(self, surface: pygame.Surface) -> None:
        w, h = surface.get_width(), surface.get_height()
        surface.fill(EGA_BLACK)
        k = w / 960.0
        px = lambda v: max(1, int(round(v * k)))  # noqa: E731

        title_font = get_hud_font(size=px(36), font_name="BarlowSemiCondensed-SemiBold.ttf")
        row_font = get_hud_font(size=px(24))
        small = get_hud_font(size=px(16))

        y = px(40)
        t = title_font.render("Autoplay", True, EGA_YELLOW)
        surface.blit(t, ((w - t.get_width()) // 2, y))
        y += t.get_height() + px(36)

        mid = w // 2
        gap = px(24)
        opt_half = gap // 2 + px(16) + max(
            max((row_font.size(o.label)[0] for o in self.options), default=0),
            max(
                (
                    row_font.size(f"<  {cfg.display_name(o.key, c)} *  >")[0]
                    for o in self.options
                    for c in o.choices
                ),
                default=0,
            ),
        ) if self.options else 0
        act_half = max(row_font.size(label)[0] for _, label, _ in self.actions) // 2 + px(24)
        half = max(opt_half, act_half)
        line_h = row_font.get_linesize()

        from py_exodus.screens.start import StartScreen

        # 1. Setting rows
        for i, option in enumerate(self.options):
            sel, greyed = i == self.selected_idx, self._greyed(i)
            if sel:
                bar = pygame.Rect(mid - half, y - px(4), half * 2, line_h + px(8) - px(2))
                bar_colour = GREYED_BAR if greyed else StartScreen.MENU_BAR_COLOUR
                pygame.draw.rect(surface, bar_colour, bar, border_radius=max(1, px(4)))
            grey = GREYED_SELECTED if sel else EGA_DARK_GRAY
            colour = grey if greyed else EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY
            label = row_font.render(option.label, True, colour)
            surface.blit(label, (mid - gap // 2 - label.get_width(), y))
            name = cfg.display_name(
                option.key, self.committed if greyed else self.values.get(option.key, option.default)
            )
            if option.key in self.cli_keys and not greyed:
                name += " *"
            text = f"<  {name}  >" if sel and not greyed else name
            value_colour = grey if greyed else EGA_YELLOW if sel else EGA_LIGHT_GRAY
            value = row_font.render(text, True, value_colour)
            surface.blit(value, (mid + gap // 2, y))
            y += line_h + px(8)

        y += px(16)

        # 2. The Watch rows
        for j, (_, label_text, _) in enumerate(self.actions):
            idx = len(self.options) + j
            sel = idx == self.selected_idx
            if sel:
                bar = pygame.Rect(mid - half, y - px(4), half * 2, line_h + px(8) - px(2))
                pygame.draw.rect(
                    surface, StartScreen.MENU_BAR_COLOUR, bar, border_radius=max(1, px(4))
                )
            colour = EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY
            rendered = row_font.render(label_text, True, colour)
            surface.blit(rendered, ((w - rendered.get_width()) // 2, y))
            y += line_h + px(8)

        # Selected row description
        y += px(16)
        about = self.about()
        if about:
            about = about[0].upper() + about[1:]
            t = self._fit(small, about, w - px(32)).render(about, True, EGA_LIGHT_GRAY)
            surface.blit(t, ((w - t.get_width()) // 2, y))

        # Why nothing started
        if self.status_message:
            y += small.get_linesize() + px(20)
            msg = self._fit(small, self.status_message, w - px(32)).render(
                self.status_message, True, EGA_BRIGHT_CYAN
            )
            surface.blit(msg, ((w - msg.get_width()) // 2, y))
            if self.status_detail:
                y += small.get_linesize() + px(4)
                det = self._fit(small, self.status_detail, w - px(32)).render(
                    self.status_detail, True, EGA_YELLOW
                )
                surface.blit(det, ((w - det.get_width()) // 2, y))

        lines = ["Changes apply now and are kept for next time."]
        if self.cli_keys:
            lines.append("* given on the command line for this run.")
        lines.append("Up/Down: choose    Left/Right or Enter: change/watch    Esc: back")
        yb = h - px(16) - len(lines) * small.get_linesize()
        for i, line in enumerate(lines):
            colour = EGA_DARK_GRAY if i == len(lines) - 1 else EGA_LIGHT_GRAY
            t = self._fit(small, line, w - px(32)).render(line, True, colour)
            surface.blit(t, ((w - t.get_width()) // 2, yb + i * small.get_linesize()))

    @staticmethod
    def _fit(font: pygame.font.Font, text: str, width: int) -> pygame.font.Font:
        if font.size(text)[0] <= width:
            return font
        size = font.get_height()
        while size > 6:
            size -= 1
            smaller = get_hud_font(size=size)
            if smaller.size(text)[0] <= width:
                return smaller
        return get_hud_font(size=6)
