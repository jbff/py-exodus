"""The main menu's Autoplay Settings screen: engine, raid mode, and party presets.

Two setting rows (Autoplay engine, Raid mode) persisted in ``settings.json``
and applied immediately to the active ``AutoPlayController``, plus three
one-press party creation actions. Each adds four new Level 1 characters to
the roster and forms them into the party, dispersing the party in use back
to the roster first, so nobody is lost (``party_gen.install_new_party``);
with no room in the roster for four more it changes nothing and says so:

- Create standard party (canonical Thief/Fighter/Cleric/Wizard)
- Create randomish party (constrained: Wizard-book caster + ALCORT-capable + optimal stats)
- Create truly random party (unconstrained race/class/sex/50-point split)
"""
from __future__ import annotations

import random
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


_PARTY_ACTIONS: tuple[tuple[str, str, str], ...] = (
    (
        "create_standard",
        "Create standard party",
        "Disperse the party, add a new Level 1 Thief/Fighter/Cleric/Wizard to the roster and form them up",
    ),
    (
        "create_randomish",
        "Create randomish party",
        "Disperse the party, add four random characters (a Wizard-book caster, an ALCORT caster) and form them up",
    ),
    (
        "create_truly_random",
        "Create truly random party",
        "Disperse the party, add four fully random Level 1 characters and form them up",
    ),
)


class AutoplaySettingsScreen(BaseScreen):
    """Autoplay settings and party presets over the main menu (Esc pops back)."""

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
        self.actions = _PARTY_ACTIONS
        self.selected_idx = 0
        self.status_message: str = ""
        self.status_detail: str = ""
        self.last_created_roster: list[Any] = []

        saved = cfg.load_settings()
        self.values: dict[str, str] = {
            o.key: saved.get(o.key, o.default) for o in self.options
        }
        ctrl = getattr(self.manager, "autoplay_controller", None)
        if ctrl is not None:
            pol_name = getattr(getattr(ctrl, "policy", None), "name", None)
            if pol_name in cfg.OPTION_BY_KEY["autoplay_policy"].choices:
                self.values["autoplay_policy"] = pol_name
            rs = getattr(ctrl, "raid_strategy", None)
            if rs in cfg.OPTION_BY_KEY["raid_strategy"].choices:
                self.values["raid_strategy"] = rs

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

    def cycle(self, step: int) -> str:
        """Cycle the currently selected setting option, apply and persist it."""
        option = self.options[self.selected_idx]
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
        if ctrl is not None:
            if key == "autoplay_policy":
                from py_exodus.autoplay.policy import policy_by_name

                ctrl.policy = policy_by_name(value)
            elif key == "raid_strategy":
                ctrl.raid_strategy = value
        saved = cfg.load_saved()
        saved[key] = value
        cfg.save_settings(saved)
        self.cli_keys.discard(key)
        cli = getattr(self.manager, "cli_settings", None)
        if isinstance(cli, set):
            cli.discard(key)

    def trigger_action(self, action_id: str, rng: random.Random | None = None) -> list[Any]:
        """Run one of the party-creation actions: the new four join the
        roster and become the party. Returns them, or [] when the roster has
        no room (nothing is changed; the status line says why)."""
        from py_exodus.autoplay.party_gen import (
            RosterFull,
            install_new_party,
            generate_random_party,
            generate_standard_party,
            generate_truly_random_party,
        )

        gen_rng = rng if rng is not None else random.Random()
        if action_id == "create_standard":
            roster = generate_standard_party()
            kind_label = "standard party"
        elif action_id == "create_randomish":
            roster = generate_random_party(gen_rng)
            kind_label = "randomish party"
        elif action_id == "create_truly_random":
            roster = generate_truly_random_party(gen_rng)
            kind_label = "truly random party"
        else:
            raise ValueError(f"Unknown autoplay action: {action_id!r}")

        try:
            install_new_party(roster)
        except RosterFull as exc:
            self.last_created_roster = []
            self.status_message = f"No {kind_label} created."
            self.status_detail = str(exc)
            return []
        self.last_created_roster = roster
        # Clear any stale in-memory party on the StartScreen so Roster / Journey
        # Onward reads the freshly written saves.
        if self.return_screen is not None:
            if hasattr(self.return_screen, "party"):
                self.return_screen.party = None
            if hasattr(self.return_screen, "game_over"):
                self.return_screen.game_over = False
            if hasattr(self.return_screen, "won"):
                self.return_screen.won = False

        summary = ", ".join(
            f"{c.name} ({c.race.value.title()} {c.profession.value.title()})"
            for c in roster
        )
        self.status_message = f"Created a {kind_label}: Journey Onward starts it. The old party is back in the roster."
        self.status_detail = summary
        return roster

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
        t = title_font.render("Autoplay Settings", True, EGA_YELLOW)
        surface.blit(t, ((w - t.get_width()) // 2, y))
        y += t.get_height() + px(36)

        mid = w // 2
        gap = px(24)
        opt_half = gap // 2 + px(16) + max(
            max(row_font.size(o.label)[0] for o in self.options),
            max(
                row_font.size(f"<  {cfg.display_name(o.key, c)} *  >")[0]
                for o in self.options
                for c in o.choices
            ),
        )
        act_half = max(row_font.size(label)[0] for _, label, _ in self.actions) // 2 + px(24)
        half = max(opt_half, act_half)
        line_h = row_font.get_linesize()

        from py_exodus.screens.start import StartScreen

        # 1. Setting rows
        for i, option in enumerate(self.options):
            sel = i == self.selected_idx
            if sel:
                bar = pygame.Rect(mid - half, y - px(4), half * 2, line_h + px(8) - px(2))
                pygame.draw.rect(
                    surface, StartScreen.MENU_BAR_COLOUR, bar, border_radius=max(1, px(4))
                )
            colour = EGA_BRIGHT_GREEN if sel else EGA_LIGHT_GRAY
            label = row_font.render(option.label, True, colour)
            surface.blit(label, (mid - gap // 2 - label.get_width(), y))
            name = cfg.display_name(option.key, self.values.get(option.key, option.default))
            if option.key in self.cli_keys:
                name += " *"
            text = f"<  {name}  >" if sel else name
            value_colour = EGA_YELLOW if sel else EGA_LIGHT_GRAY
            value = row_font.render(text, True, value_colour)
            surface.blit(value, (mid + gap // 2, y))
            y += line_h + px(8)

        y += px(16)

        # 2. Party-creation action rows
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
        if self.selected_idx < len(self.options):
            option = self.options[self.selected_idx]
            about = cfg.description(option.key, self.values.get(option.key, option.default))
        else:
            about = self.actions[self.selected_idx - len(self.options)][2]
        if about:
            about = about[0].upper() + about[1:]
            t = self._fit(small, about, w - px(32)).render(about, True, EGA_LIGHT_GRAY)
            surface.blit(t, ((w - t.get_width()) // 2, y))

        # Status feedback after creating a party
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
        lines.append("Up/Down: choose    Left/Right or Enter: change/run    Esc: back")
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
