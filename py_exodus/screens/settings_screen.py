"""The main menu's Settings screen: the look and sound options.

A row per setting (py_exodus/settings.py OPTIONS). Up/Down pick a row,
Left/Right or Enter cycle its value, Esc goes back. A change takes effect
at once (the tile set reloads, the music switches soundtrack or goes on or
off, the sound effects go on or off; every screen a game builds from here
on uses the dungeon view, pictures and font) and is saved for the next
start. A flag given on the command line still wins at each start that
gives it.

"Look and sound" is a preset over five rows: C64 original and py-exodus
set them to their values and grey them out (Up/Down pass them by), except
a row given by name on the command line; Custom puts back the values they
had (their own saved settings) and lets each be changed.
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
        if "look" in self.cli_keys:
            self.values["look"] = getattr(self.manager, "cli_look", None) or "c64"
        if self.manager is not None and hasattr(self.manager, "death_save"):
            self.values["death_save"] = "on" if self.manager.death_save else "off"
        if self.manager is not None and hasattr(self.manager, "quest_tracker"):
            self.values["quest_tracker"] = "on" if self.manager.quest_tracker else "off"
        # What is in effect this run (--trace may have set it).
        ctrl = getattr(self.manager, "autoplay_controller", None)
        if ctrl is not None and callable(getattr(self.manager, "set_trace", None)):
            self.values["trace"] = "on" if ctrl.tracer is not None else "off"

    @property
    def look(self) -> str:
        return self.values.get("look", cfg.OPTION_BY_KEY["look"].default)

    def locked(self, key: str) -> bool:
        """A row the look preset holds: greyed out, not changed."""
        return (
            self.look in cfg.LOOK_VALUES
            and key in cfg.LOOK_KEYS
            and key not in self.cli_keys
        )

    def _step(self, step: int) -> None:
        """Up/Down: the next row that is not locked."""
        n = len(self.options)
        i = self.selected_idx
        for _ in range(n):
            i = (i + step) % n
            if not self.locked(self.options[i].key):
                break
        self.selected_idx = i

    # -- input --------------------------------------------------------------

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if key in (pygame.K_UP, pygame.K_w):
            self._step(-1)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self._step(1)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.cycle(-1)
        elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN, pygame.K_KP_ENTER,
                     pygame.K_SPACE):
            self.cycle(1)
        elif key == pygame.K_ESCAPE:
            self.exit_screen()

    def cycle(self, step: int) -> str:
        """Move the selected setting ``step`` choices on, apply and save it
        (a locked row stays as it is)."""
        option = self.options[self.selected_idx]
        if self.locked(option.key):
            return self.values.get(option.key, option.default)
        names = list(option.choices)
        current = self.values.get(option.key, option.default)
        i = names.index(current) if current in names else 0
        value = names[(i + step) % len(names)]
        self.set_value(option.key, value)
        return value

    def set_value(self, key: str, value: str) -> None:
        """Apply ``value`` now and save it with the other saved settings
        (a command-line value of another setting is not saved)."""
        if key == "look":
            self._set_look(value)
        cfg.apply_setting(key, value, self.asset_mgr, self.audio)
        if key in ("death_save", "quest_tracker") and self.manager is not None:
            setattr(self.manager, key, value == "on")
        if key == "trace":
            set_trace = getattr(self.manager, "set_trace", None)
            if callable(set_trace):
                set_trace(value == "on")
        self.values[key] = value
        saved = cfg.load_saved()  # only what was saved: no defaults pinned
        saved[key] = value
        cfg.save_settings(saved)
        self.cli_keys.discard(key)
        cli = getattr(self.manager, "cli_settings", None)
        if isinstance(cli, set):
            cli.discard(key)

    def _set_look(self, look: str) -> None:
        """A preset (C64 original, py-exodus): its five rows (not those
        given by name on the command line) take its values, not saved over
        their own. Custom: they go back to their own saved values (else the
        defaults)."""
        saved = cfg.load_saved()
        preset = cfg.LOOK_VALUES.get(look)
        for key in cfg.LOOK_KEYS:
            if key in self.cli_keys:
                continue
            value = (
                preset[key] if preset is not None
                else saved.get(key, cfg.OPTION_BY_KEY[key].default)
            )
            if self.values.get(key) != value:
                cfg.apply_setting(key, value, self.asset_mgr, self.audio)
            self.values[key] = value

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
        t = title_font.render("Settings", True, EGA_YELLOW)
        surface.blit(t, ((w - t.get_width()) // 2, y))
        y += t.get_height() + px(36)

        # Two columns: labels right-aligned to the middle, values after it.
        mid = w // 2
        gap = px(24)
        # The chosen row sits on the main menu's dark green bar (no ">"),
        # one fixed width: the widest label and the widest value with its
        # arrows, on either side of the middle.
        half = gap // 2 + px(16) + max(
            max(row_font.size(o.label)[0] for o in self.options),
            max(row_font.size(f"<  {cfg.display_name(o.key, c)} *  >")[0]
                for o in self.options for c in o.choices),
        )
        line_h = row_font.get_linesize()
        from py_exodus.screens.start import StartScreen
        for i, option in enumerate(self.options):
            if i == self.selected_idx:
                bar = pygame.Rect(mid - half, y - px(4), half * 2, line_h + px(8) - px(2))
                pygame.draw.rect(surface, StartScreen.MENU_BAR_COLOUR, bar,
                                 border_radius=max(1, px(4)))
            sel = i == self.selected_idx
            locked = self.locked(option.key)
            colour = EGA_DARK_GRAY if locked else EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY
            label = row_font.render(option.label, True, colour)
            surface.blit(label, (mid - gap // 2 - label.get_width(), y))
            name = cfg.display_name(option.key, self.values.get(option.key, option.default))
            if option.key in self.cli_keys:
                name += " *"
            text = f"<  {name}  >" if sel and not locked else name
            value_colour = EGA_DARK_GRAY if locked else EGA_YELLOW if sel else EGA_LIGHT_GRAY
            value = row_font.render(text, True, value_colour)
            surface.blit(value, (mid + gap // 2, y))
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
        if self.look in cfg.LOOK_VALUES:
            lines.append(
                f"Greyed rows are set by {cfg.display_name('look', self.look)}: "
                "choose Custom to change them."
            )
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
