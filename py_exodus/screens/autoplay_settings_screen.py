"""The main menu's Autoplay screen: autoplay's settings, and watching a
party play.

Setting rows for ``settings.AUTOPLAY_OPTIONS`` (which autoplay plays, Stop
Before Castle of Death, the autoplay mode), kept in ``settings.json`` and put into effect at once.

Then the Watch actions (user 2026-12-09: one press from the menu to a
watched game). Each starts the game on Sosaria with Full Autoplay on:

- Watch the current party: Journey Onward, with autoplay.
- Watch a standard party (that of the autoplay that will play it), a
  reference party (1.0's standard one, with random names, for either
  autoplay), a randomish party (a Wizard-book caster and an ALCORT caster,
  good stats) or a truly random party (any race, class, sex and 50-point
  split), or one of those with somebody who can cast Sanctu: four
  new Level 1 characters join the roster and become the party, the party
  in use going back to the roster first, so nobody is lost
  (``party_gen.install_new_party``). With a game in progress it asks
  first (Y/N); with no room in the roster for four more it changes
  nothing and says so.

A game goes by one autoplay for good (user 2026-12-26). Once the saved game
has, its Autoplay Version row shows that one, greyed, and can't be changed.
The setting itself is for the next game: the question before a new party
starts names it, and Left/Right change it there.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any

import pygame

from py_exodus import settings as cfg
from py_exodus.save_system import SaveChecksumError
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
        "watch_current",
        "Watch the current party",
        "Journey Onward with Full Autoplay on",
    ),
    (
        "watch_standard",
        "Watch a standard party",
        "A new game: a new Level 1 {standard}, with Full Autoplay on",
    ),
    (
        "watch_reference",
        "Watch a reference party",
        "A new game: a new Level 1 Thief, Fighter, Cleric and Wizard with random names, with Full Autoplay on",
    ),
    (
        "watch_randomish",
        "Watch a randomish party",
        "A new game: four random characters (a Wizard-book caster, an ALCORT caster), with Full Autoplay on",
    ),
    (
        "watch_truly_random",
        "Watch a truly random party",
        "A new game: four fully random Level 1 characters, with Full Autoplay on",
    ),
    (
        "watch_truly_random_healer",
        "Watch a truly random party with a healer",
        "A new game: four fully random Level 1 characters, at least one able to cast Sanctu, with Full Autoplay on",
    ),
)

#: The bar and the words of a greyed row that is selected.
GREYED_BAR, GREYED_SELECTED = (45, 45, 45), (140, 140, 140)

_KIND_LABELS = {
    "standard": "standard party",
    "reference": "reference party",
    "randomish": "randomish party",
    "truly_random": "truly random party",
    "truly_random_healer": "truly random party with a healer",
}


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
        self.actions = _PARTY_ACTIONS
        self.selected_idx = 0
        self.status_message: str = ""
        self.status_detail: str = ""
        #: A Watch action waiting for Y/N (a game in progress would end).
        self.pending: tuple[str, random.Random | None] | None = None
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
        if self.pending is not None:
            if key == pygame.K_y:
                action_id, rng = self.pending
                self.pending = None
                self.trigger_action(action_id, rng=rng, confirmed=True)
            elif key in (pygame.K_n, pygame.K_ESCAPE):
                self.pending = None
                self.status_message = self.status_detail = ""
            elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                self.cycle(1 if key in (pygame.K_RIGHT, pygame.K_d) else -1, self._version_row)
                self._ask()
            return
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
        """The saved game's autoplay is settled (not while asking about a new game)."""
        return self.committed is not None and self.pending is None and row == self._version_row

    def about(self) -> str:
        """What the selected row does."""
        from py_exodus.autoplay.party_gen import STANDARD_PARTIES

        if self.selected_idx >= len(self.options):
            *others, last = (row[3].capitalize() for row in STANDARD_PARTIES[self.values["autoplay_version"]])
            told = self.actions[self.selected_idx - len(self.options)][2]
            return told.format(standard=f"{', '.join(others)} and {last}")
        option = self.options[self.selected_idx]
        if self._greyed(self.selected_idx):
            return (f"{cfg.display_name(option.key, self.committed)} has played your saved game, "
                    "so that game stays with it. A new game can have the other.")
        return cfg.description(option.key, self.values.get(option.key, option.default))

    def _ask(self) -> None:
        """Y/N: a new game over the one in progress, and which autoplay plays it."""
        kind = self.pending[0].removeprefix("watch_")
        version = cfg.display_name("autoplay_version", self.values["autoplay_version"])
        self.status_message = f"Start a new game with a {_KIND_LABELS[kind]}, played by {version}?"
        self.status_detail = "Your party goes back to the roster.   Y: yes   N: no   Left/Right: the other autoplay"

    def cycle(self, step: int, row: int | None = None) -> str:
        """Cycle a setting option (the selected one), apply and persist it."""
        row = self.selected_idx if row is None else row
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
        saved = cfg.load_saved()
        saved[key] = value
        cfg.save_settings(saved)
        self.cli_keys.discard(key)
        cli = getattr(self.manager, "cli_settings", None)
        if isinstance(cli, set):
            cli.discard(key)

    def trigger_action(
        self, action_id: str, rng: random.Random | None = None, confirmed: bool = False
    ) -> bool:
        """Run a Watch action. True when the game started with Full
        Autoplay on; False when it waits for Y/N (a game in progress would
        end: ``pending``), or nothing could start (the status line says
        why)."""
        from py_exodus.screens.start import StartScreen

        if action_id == "watch_current":
            party, world_state, _unreadable = StartScreen.saved_journey(self.asset_mgr)
            if party is None:
                self.status_message = "No party to watch."
                self.status_detail = "Form one in New Game / Roster, or watch a new party."
                return False
            return self._start_watching(party, world_state)
        kind = action_id.removeprefix("watch_")
        if kind not in _KIND_LABELS:
            raise ValueError(f"Unknown autoplay action: {action_id!r}")
        if not confirmed and StartScreen.saved_journey(self.asset_mgr)[0] is not None:
            self.pending = (action_id, rng)
            self._ask()
            return False
        if not self.create_party(kind, rng):
            return False
        party, world_state, _unreadable = StartScreen.saved_journey(self.asset_mgr)
        if party is None:  # the save just written can't be read back
            self.status_message = "The new party could not be started."
            self.status_detail = ""
            return False
        return self._start_watching(party, world_state)

    def _start_watching(self, party: Any, world_state: Any) -> bool:
        """Journey Onward with ``party``, then Full Autoplay on (as F9)."""
        from py_exodus.screens.start import StartScreen

        start = self.return_screen
        if not isinstance(start, StartScreen):
            start = StartScreen(asset_mgr=self.asset_mgr, audio=self.audio, manager=self.manager)
        start.game_over = start.won = False
        start.journey_onward(party, world_state)
        turn_on = getattr(self.manager, "start_full_autoplay", None)
        if callable(turn_on):
            turn_on()
        else:
            ctrl = getattr(self.manager, "autoplay_controller", None)
            if ctrl is not None and not ctrl.enabled:
                ctrl.toggle()
            if self.manager is not None:
                self.manager.autoplay_enabled = True
        return True

    def create_party(self, kind: str, rng: random.Random | None = None) -> list[Any]:
        """Four new Level 1 characters of ``kind`` (a key of
        ``_KIND_LABELS``) join the roster and become the party.
        Returns them, or [] when the roster has no room (nothing is changed;
        the status line says why)."""
        from py_exodus.autoplay.party_gen import (
            RosterFull,
            install_new_party,
            generate_random_party,
            generate_reference_party,
            generate_standard_party,
            generate_truly_random_party,
            generate_truly_random_party_with_healer,
        )

        gen_rng = rng if rng is not None else random.Random()
        if kind == "standard":
            roster = generate_standard_party(self.values["autoplay_version"])
        elif kind == "reference":
            roster = generate_reference_party(gen_rng)
        elif kind == "randomish":
            roster = generate_random_party(gen_rng)
        elif kind == "truly_random":
            roster = generate_truly_random_party(gen_rng)
        elif kind == "truly_random_healer":
            roster = generate_truly_random_party_with_healer(gen_rng)
        else:
            raise ValueError(f"Unknown party kind: {kind!r}")
        kind_label = _KIND_LABELS[kind]

        try:
            install_new_party(roster)
        except RosterFull as exc:
            self.status_message = f"No {kind_label} created."
            self.status_detail = str(exc)
            return []
        except (SaveChecksumError, OSError, ValueError):
            # A roster file that cannot be read is left as it is (the
            # roster screen sets it aside); one that cannot be written too.
            self.status_message = f"No {kind_label} created."
            self.status_detail = "The roster or the saved game could not be read or written."
            return []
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
        about = self.about()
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
