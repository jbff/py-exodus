"""The main menu's Settings screen: the look and sound options.

A row per setting (py_exodus/settings.py OPTIONS). Up/Down pick a row,
Left/Right or Enter cycle its value, Esc goes back. A change takes effect
at once (the tile set reloads, the music switches soundtrack; every screen
a game builds from here on uses the dungeon view, pictures and font) and is
saved for the next start. A flag given on the command line still wins at
each start that gives it.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pygame

from py_exodus import settings as cfg
from py_exodus.screens.base import BaseScreen
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_GREEN,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_YELLOW,
    get_hud_font,
)

if TYPE_CHECKING:
    from py_exodus.assets import AssetManager
    from py_exodus.audio import AudioManager


#: The tiles the Settings screen shows as a sample of the tile set.
PREVIEW_TILES = (
    "water", "grass", "brush", "forest", "mountains", "towne", "castle",
    "dungeon", "fighter", "cleric", "wizard", "thief", "frigate", "dragon",
)


class SettingsScreen(BaseScreen):
    """Settings over the main menu (pushed; Esc pops back to it)."""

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
        self.options = cfg.OPTIONS
        self.selected_idx = 0
        self.values = cfg.current_values(asset_mgr, audio)
        # The settings given on the command line for this run.
        self.cli_keys: set[str] = set(getattr(self.manager, "cli_settings", ()) or ())

    # -- input --------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if key in (pygame.K_UP, pygame.K_w):
            self.selected_idx = (self.selected_idx - 1) % len(self.options)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.selected_idx = (self.selected_idx + 1) % len(self.options)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.cycle(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN, pygame.K_KP_ENTER,
                     pygame.K_SPACE):
            self.cycle(1)
        elif key == pygame.K_ESCAPE:
            self.exit_screen()

    def cycle(self, step: int) -> str:
        """Move the selected setting ``step`` choices on, apply and save it."""
        option = self.options[self.selected_idx]
        names = list(option.choices)
        current = self.values.get(option.key, option.default)
        i = names.index(current) if current in names else 0
        value = names[(i + step) % len(names)]
        self.set_value(option.key, value)
        return value

    def set_value(self, key: str, value: str) -> None:
        """Apply ``value`` now and save it with the other saved settings
        (a command-line value of another setting is not saved)."""
        cfg.apply_setting(key, value, self.asset_mgr, self.audio)
        self.values[key] = value
        saved = cfg.load_saved()  # only what was saved: no defaults pinned
        saved[key] = value
        cfg.save_settings(saved)
        self.cli_keys.discard(key)
        cli = getattr(self.manager, "cli_settings", None)
        if isinstance(cli, set):
            cli.discard(key)

    # -- drawing ------------------------------------------------------------

    def render(self, surface: pygame.Surface) -> None:
        w, h = surface.get_width(), surface.get_height()
        surface.fill(EGA_BLACK)
        k = w / 960.0
        px = lambda v: max(1, int(round(v * k)))  # noqa: E731

        title_font = get_hud_font(size=px(36), font_name="ultima.ttf")
        row_font = get_hud_font(size=px(24))
        small = get_hud_font(size=px(16))

        y = px(40)
        t = title_font.render("Settings", True, EGA_YELLOW)
        surface.blit(t, ((w - t.get_width()) // 2, y))
        y += t.get_height() + px(36)

        # Two columns: labels right-aligned to the middle, values after it.
        mid = w // 2
        gap = px(24)
        for i, option in enumerate(self.options):
            sel = i == self.selected_idx
            colour = EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY
            label = row_font.render(option.label, True, colour)
            surface.blit(label, (mid - gap // 2 - label.get_width(), y))
            name = cfg.display_name(option.key, self.values.get(option.key, option.default))
            if option.key in self.cli_keys:
                name += " *"
            text = f"<  {name}  >" if sel else name
            value = row_font.render(text, True, EGA_YELLOW if sel else EGA_LIGHT_GRAY)
            surface.blit(value, (mid + gap // 2, y))
            if sel:
                arrow = row_font.render(">", True, EGA_BRIGHT_GREEN)
                surface.blit(arrow, (mid - gap // 2 - label.get_width() - arrow.get_width()
                                     - px(10), y))
            y += row_font.get_linesize() + px(8)

        # The selected value, in a line.
        option = self.options[self.selected_idx]
        about = cfg.description(option.key, self.values.get(option.key, option.default))
        y += px(16)
        if about:
            about = about[0].upper() + about[1:]
            t = self._fit(small, about, w - px(32)).render(about, True, EGA_LIGHT_GRAY)
            surface.blit(t, ((w - t.get_width()) // 2, y))

        y += small.get_linesize() + px(24)
        self._render_preview(surface, y, px(32), px(4))

        lines = ["Changes apply now and are kept for next time."]
        if self.cli_keys:
            lines.append("* given on the command line for this run.")
        lines.append("Up/Down: choose    Left/Right or Enter: change    Esc: back")
        yb = h - px(16) - len(lines) * small.get_linesize()
        for i, line in enumerate(lines):
            colour = EGA_DARK_GRAY if i == len(lines) - 1 else EGA_LIGHT_GRAY
            t = self._fit(small, line, w - px(32)).render(line, True, colour)
            surface.blit(t, ((w - t.get_width()) // 2, yb + i * small.get_linesize()))

    def _render_preview(self, surface: pygame.Surface, y: int, size: int, gap: int) -> None:
        """A row of tiles from the tile set in use (it changes as you go)."""
        tiles = getattr(self.asset_mgr, "tiles", None) or {}
        frames = [tiles[name][0] for name in PREVIEW_TILES if tiles.get(name)]
        if not frames:
            return
        total = len(frames) * size + (len(frames) - 1) * gap
        x = (surface.get_width() - total) // 2
        for frame in frames:
            surface.blit(pygame.transform.scale(frame, (size, size)), (x, y))
            x += size + gap

    @staticmethod
    def _fit(font: pygame.font.Font, text: str, width: int) -> pygame.font.Font:
        """``font``, or a smaller size of the HUD font when ``text`` would
        overflow ``width`` (tiny windows)."""
        if font.size(text)[0] <= width:
            return font
        size = font.get_height()
        while size > 6:
            size -= 1
            smaller = get_hud_font(size=size)
            if smaller.size(text)[0] <= width:
                return smaller
        return get_hud_font(size=6)
