"""Party Stats Panel and Character Inspection Sidebar for Ultima III HUD."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from py_exodus.ui import layout
from py_exodus.constants import ArmorType, WeaponType
from py_exodus.entities.party import Party
from py_exodus.ui.text_log import (
    EGA_BLACK,
    EGA_BRIGHT_CYAN,
    EGA_BRIGHT_GREEN,
    EGA_BRIGHT_RED,
    EGA_DARK_GRAY,
    EGA_LIGHT_GRAY,
    EGA_WHITE,
    EGA_YELLOW,
    get_hud_font,
)

if TYPE_CHECKING:
    from py_exodus.ui.minimap import Place


# Mark and card row pairs in zstats order:
# "MARK KINGS"/"MARK FIRE", "MARK SNAKE"/"MARK FORCE", "CARD DEATH"/"CARD SOL",
# "CARD MOONS"/"CARD LOVE" over marks[0..3] and cards[0..3].
MARK_CARD_ROW_PAIRS = (
    ("MARK KINGS", 0, "MARK FIRE", 1, "marks"),
    ("MARK SNAKE", 2, "MARK FORCE", 3, "marks"),
    ("CARD DEATH", 0, "CARD SOL", 1, "cards"),
    ("CARD MOONS", 2, "CARD LOVE", 3, "cards"),
)


def _zstats_cell(label: str, values: list[int], idx: int) -> str | None:
    """One "LABEL: n" cell, or None when 0 (only non-zero counts show)."""
    if idx < len(values) and values[idx] > 0:
        return f"{label}: {values[idx]}"
    return None


def mark_and_card_rows(pm: object) -> list[str]:
    """Zstats MARK/CARD rows for a party member."""
    rows = []
    for label_l, i_l, label_r, i_r, field in MARK_CARD_ROW_PAIRS:
        values = getattr(pm, field, None) or []
        cells = [
            cell
            for cell in (_zstats_cell(label_l, values, i_l), _zstats_cell(label_r, values, i_r))
            if cell
        ]
        if cells:
            rows.append("  ".join(cells))
    return rows


def _pair_list_rows(cells: list[str], per_row: int = 2) -> list[str]:
    """Inventory entries packed per_row per line (the sidebar asks for 3 at
    the 3x resolution so the whole listing fits)."""
    return [" " + "  ".join(cells[i : i + per_row]) for i in range(0, len(cells), per_row)]# Lazily loaded display names for when StatsPanel has no AssetManager.
def _equipment_display_names(
    asset_mgr: object | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Display names by enum key for py-exodus's own screens: the C64's in
    title case (entities.gear, e.g. "2-H Sword", "+2 Plate"); the messages
    keep the C64's capitals. ``asset_mgr`` is unused (kept for callers)."""
    from py_exodus.entities.gear import armour_titles, weapon_titles

    return weapon_titles(), armour_titles()


def _equipment_rows(
    counts: dict,
    enum_cls: type,
    names: dict[str, str],
    per_row: int = 2,
) -> list[str]:
    """The zstats listing rule: every standard type EXCEPT NONE is listed
    with its count — even 0 — and the EXOTIC entry is appended only when its
    count is > 0. Cells go per_row per line."""
    std = [e for e in enum_cls if e not in (enum_cls.NONE, enum_cls.EXOTIC)]
    cells = [f"{names.get(e.name, e.name)}: {counts.get(e, 0)}" for e in std]
    exotic = enum_cls.EXOTIC if hasattr(enum_cls, "EXOTIC") else None
    if exotic is not None and counts.get(exotic, 0) > 0:
        cells.append(f"{names.get(exotic.name, exotic.name)}: {counts[exotic]}")
    return _pair_list_rows(cells, per_row)


def inspect_rows(
    pm: object,
    asset_mgr: object | None = None,
    per_row: int = 2,
) -> list[str]:
    """Kept for tests only (the Ztats window replaced the sidebar listing).

    Zstats inspection rows for one member: the name/race/class/sex/status identity
    line, HEALTH/MAXHEALTH, MANA/LV, the STR/DEX/INT/WIS stat pairs with
    EXP, the readied weapon and worn armor, torch/gem/key/powder counts,
    per-member GOLD and FOOD, then the full armor and weapon inventory
    listings and the mark/card rows.

    The compact WPN:/ARM:/TORCH:/KEYS: label abbreviations stay — the panel
    width cannot fit the full labels — and the identity line keeps its
    uppercase compact style. Inventory values carry the full names
    ("2-Handed Sword"): standard types always, even 0-count, and EXOTIC only
    when > 0 (see _equipment_rows). EXP rides with the INT/WIS row and
    the inventory packs per_row cells per line so the rows down to the last
    mark/card fit the panel.
    """
    race = getattr(getattr(pm, "race", None), "name", "")
    sex = getattr(getattr(pm, "sex", None), "value", "")
    prof = getattr(getattr(pm, "profession", None), "name", "")
    status = getattr(pm.status, "value", str(pm.status))
    st = status[0].upper() if status else "?"
    name = str(getattr(pm, "name", "")).upper()
    rows = [
        f"{name} {race} {sex} {prof} ST:{st}",
        f"HP:{pm.hp}/{pm.max_hp}",
        f"MANA:{pm.mp} LV:{pm.level}",
        f"STR:{pm.str} DEX:{pm.dex}",
        f"INT:{pm.int} WIS:{pm.wis} EXP:{pm.exp}",
        f"WPN: {getattr(pm.weapon, 'value', str(pm.weapon))}",
        f"ARM: {getattr(pm.armor, 'value', str(pm.armor))}",
        f"TORCH:{pm.torches} GEMS:{pm.gems}",
        f"KEYS:{pm.keys} POWD:{pm.powder}",
        f"GOLD:{pm.gold} FOOD:{pm.food}",
    ]
    weap_names, arm_names = _equipment_display_names(asset_mgr)
    rows.extend(_equipment_rows(pm.armors, ArmorType, arm_names, per_row))
    rows.extend(_equipment_rows(pm.weapons, WeaponType, weap_names, per_row))
    rows.extend(mark_and_card_rows(pm))
    return rows


def inspect_row_color(row: str) -> tuple[int, int, int]:
    """Draw color for an inspect row: inventory gray, supplies/mark rows green."""
    if row.startswith(" "):
        return EGA_LIGHT_GRAY
    if row.startswith(("MARK", "CARD", "TORCH", "KEYS")):
        return EGA_BRIGHT_GREEN
    return EGA_WHITE


def autoplay_mode_name(manager: object | None) -> str | None:
    """Which autoplay is playing, for the panel while it is on (user,
    2026-12-20): the mode as Autoplay Settings names it."""
    ctrl = getattr(manager, "autoplay_controller", None)
    if ctrl is None:
        return None
    from py_exodus.settings import DISPLAY_NAMES

    mode = "discovery" if getattr(ctrl, "discovery", False) else "walkthrough"
    return DISPLAY_NAMES["autoplay_mode"][mode]


class StatsPanel:
    """Renders the party sidebar with member stats, status conditions, active transport,

    and detailed item/stat inspection mode (torches, gems, keys, powder, equipment).
    """

    def __init__(
        self,
        font: pygame.font.Font | None = None,
        small_font: pygame.font.Font | None = None,
        inspect_index: int | None = None,
        asset_mgr: object | None = None,
    ) -> None:
        self.font = font
        self.small_font = small_font
        self.inspect_index: int | None = inspect_index
        # Optional AssetManager, for the gear's full names.
        self.asset_mgr = asset_mgr


    def render(
        self,
        surface: pygame.Surface,
        party: Party,
        inspect_index: int | None = None,
        rect: pygame.Rect | tuple[int, int, int, int] | None = None,
        draw_border: bool = True,
        autoplay: bool = False,
        auto_combat: bool = False,
        step_interval: float | None = None,
        location_text: str | None = None,
        sky: dict | None = None,
        subgoal: object | None = None,
        goal_map_id: int | str | None = None,
        one_goal: bool = False,
        manager: object | None = None,
        show_active: bool = False,
        place: Place | None = None,
    ) -> None:
        """Render party status sidebar to surface. ``sky`` (wind, moons,
        stopped time) adds the sky row where the screen shows one; ``subgoal`` is
        autoplay's (autoplay.subgoal.Subgoal), shown while it is on;
        ``place`` is where the party is, for the mini-map (None: no map)."""
        w, h = surface.get_width(), surface.get_height()

        # Compute sidebar target rect (right portion of screen)
        if rect is None:
            if w <= 320:
                target_rect = pygame.Rect(176, 0, w - 176, h)
            else:
                scale = w / 320.0
                target_rect = pygame.Rect(int(176 * scale), 0, w - int(176 * scale), h)
        else:
            target_rect = pygame.Rect(rect)

        # Fill background
        surface.fill(EGA_BLACK, target_rect)
        panes = (
            layout.panes(target_rect.right, target_rect.bottom)
            if target_rect.topleft == (layout.MAP_PANE, 0) else None
        )
        if draw_border and panes is None:
            pygame.draw.rect(surface, EGA_DARK_GRAY, target_rect, width=1)

        # Dynamic font sizing based on target width
        is_large = target_rect.width >= 240
        f_title = self.font or get_hud_font(size=22 if is_large else 14)
        f_text = self.small_font or get_hud_font(size=18 if is_large else 12)

        line_h = max(10, f_text.get_linesize())
        x_left = target_rect.x + (10 if is_large else 4)
        curr_y = target_rect.y + (6 if is_large else 3)

        def draw_line(
            text: str,
            col: tuple[int, int, int] = EGA_WHITE,
            use_title_font: bool = False,
        ) -> None:
            nonlocal curr_y
            f = f_title if use_title_font else f_text
            txt_surf = f.render(text, True, col)
            surface.blit(txt_surf, (x_left, curr_y))
            curr_y += f.get_linesize() + (2 if is_large else 1)

        def draw_separator() -> None:
            nonlocal curr_y
            sep_y = curr_y + (2 if is_large else 1)
            pygame.draw.line(
                surface,
                EGA_DARK_GRAY,
                (target_rect.x + 2, sep_y),
                (target_rect.right - 2, sep_y),
            )
            curr_y += 5 if is_large else 3

        # In member-inspect mode the panel becomes the single-member zstats
        # page: the party header strip and the
        # 4-member summary are suppressed so the stat rows plus the complete
        # equipment listings down to the mark/card rows fit the panel height.
        # ``self.inspect_index`` is the open Ztats window's member: the
        # screen draws that window over its map pane and the sidebar stays
        # the party panel. Only an explicit ``inspect_index`` argument asks
        # for the old text listing here.
        member_inspect_index = inspect_index
        member_inspect_active = (
            member_inspect_index is not None and 0 <= member_inspect_index < len(party.members)
        )
        if is_large and member_inspect_index is None:
            from py_exodus.autoplay.planner import goal_for
            from py_exodus.ui.minimap import render_minimap
            from py_exodus.ui.party_panel import PartyPanel, shrink_fit

            # The goal shows either way: autoplay's, or the one it would
            # take up next while it is off (``manager``: the state machine,
            # whose autoplay settings the goal follows).
            # Whoever plays may say it in their own words.
            goal = getattr(manager, "autoplay_goal", None)
            if goal is None and party.members:
                goal = goal_for(manager, party, goal_map_id).value
            panel = PartyPanel(_equipment_display_names(self.asset_mgr), self.font)
            if panes is not None:
                surface.fill(EGA_BLACK, (0, layout.MAP_PANE, layout.MAP_PANE, target_rect.bottom - layout.MAP_PANE))
                bottom = panel.render_panes(
                    surface, party, panes, autoplay=autoplay, auto_combat=auto_combat,
                    step_interval=step_interval, location_text=location_text, goal=goal,
                    sky=sky, subgoal=subgoal if autoplay else None,
                    one_goal=bool(one_goal and autoplay), show_active=show_active,
                    mode=autoplay_mode_name(manager) if autoplay else None,
                    tracker=getattr(manager, "quest_tracker", True), spare_row=bool(self._cheats()),
                )
                if place is not None and self.asset_mgr is not None:
                    render_minimap(surface, panes.minimap, self.asset_mgr, party, place)
                self._render_debug(surface, f_text, panes.strip.x + 7, bottom, panes.strip, is_large)
                return
            while True:
                curr_y = panel.render(
                    surface, party, target_rect, autoplay=autoplay, auto_combat=auto_combat,
                    step_interval=step_interval, location_text=location_text, goal=goal,
                    sky=sky, subgoal=subgoal if autoplay else None,
                    one_goal=bool(one_goal and autoplay), show_active=show_active,
                    mode=autoplay_mode_name(manager) if autoplay else None,
                )
                # Taller than the fit measured (a long gear name wrapped):
                # one size down, drawn again.
                if curr_y <= target_rect.bottom or self.font is not None or not shrink_fit(
                    party, target_rect
                ):
                    break
                surface.fill(EGA_BLACK, target_rect)
                if draw_border:
                    pygame.draw.rect(surface, EGA_DARK_GRAY, target_rect, width=1)
            self._render_debug(surface, f_text, x_left, curr_y, target_rect, is_large)
            return
        if not member_inspect_active:
            # Party Members (up to 4), hidden while in member-inspect mode:
            # the full per-member zstats page needs
            # the whole panel height for its stat rows plus the complete
            # equipment listings down to the mark/card rows.
            if member_inspect_index is None:
                for i, pm in enumerate(party.members):
                    is_active = show_active and i == party.active_member_index
                    marker = ">" if is_active else " "

                    # Status abbreviation
                    st_val = getattr(pm.status, "value", str(pm.status))
                    st_abbr = str(st_val)[0].upper()

                    # Sex / Race / Class 3-letter code (e.g. ODF)
                    sex_ch = str(getattr(getattr(pm, "sex", None), "value", getattr(pm, "sex", "")) or "?")[:1].upper()
                    race_ch = str(getattr(getattr(pm, "race", None), "name", getattr(pm, "race", "")) or "?")[:1].upper()
                    prof_ch = str(getattr(getattr(pm, "profession", None), "name", getattr(pm, "profession", "")) or "?")[:1].upper()
                    src_code = f"{sex_ch}{race_ch}{prof_ch}"

                    # Status-dependent text color
                    if is_active:
                        member_col = EGA_YELLOW
                    elif st_abbr == "P":
                        member_col = EGA_BRIGHT_GREEN
                    elif st_abbr == "A":
                        member_col = EGA_BRIGHT_RED
                    elif st_abbr == "D":
                        member_col = EGA_DARK_GRAY
                    elif pm.food <= 0:
                        member_col = EGA_WHITE
                    elif pm.hp < 25:
                        member_col = EGA_BRIGHT_RED
                    else:
                        member_col = EGA_WHITE

                    char_name = pm.name.upper()[:8]
                    draw_line(f"{marker}[{i+1}] {char_name:<8} {src_code} {st_abbr} L:{pm.level}", member_col)
                    draw_line(
                        f" H:{pm.hp} M:{pm.mp} F:{pm.food} E:{pm.exp}",
                        EGA_LIGHT_GRAY if not is_active else EGA_YELLOW,
                    )
        # 5. Inspection Section
        eff_inspect = inspect_index
        if eff_inspect is not None:
            draw_separator()
            if eff_inspect == -1:
                # Pooled party supplies inspection
                draw_line("-- SUPPLIES --", EGA_BRIGHT_CYAN)
                draw_line(f"GOLD:{party.gold} FOOD:{party.food}", EGA_YELLOW)
                draw_line(f"TORCH DUR: {party.torch_duration}", EGA_WHITE)
                tot_keys = sum(m.keys for m in party.members)
                tot_gems = sum(m.gems for m in party.members)
                tot_torches = sum(m.torches for m in party.members)
                tot_powder = sum(m.powder for m in party.members)
                draw_line(f"KEYS:{tot_keys:<3} GEMS:{tot_gems:<3}", EGA_BRIGHT_GREEN)
                draw_line(f"TORCH:{tot_torches:<2} POWD:{tot_powder:<2}", EGA_BRIGHT_GREEN)
            elif 0 <= eff_inspect < len(party.members):
                target_pm = party.members[eff_inspect]
                # Full zstats inspection, colors
                # per row kind via inspect_row_color; the identity row already
                # carries the name. Pack 3 inventory
                # cells per line at the 3x resolution so the listing down to
                # the mark/card rows fits, drawn with gapless line spacing.
                ls = f_text.get_linesize()
                for row in inspect_rows(
                    target_pm, self.asset_mgr, per_row=(3 if is_large else 2)
                ):
                    surface.blit(
                        f_text.render(row, True, inspect_row_color(row)),
                        (x_left, curr_y),
                    )
                    curr_y += ls
                    if curr_y > target_rect.bottom:
                        break
        else:
            # When not in detailed inspect mode, show summary inventory if space permits
            if target_rect.bottom - curr_y > line_h * 3 + 10:
                draw_separator()
                draw_line(f"FOOD:{party.food:<5} GOLD:{party.gold}", EGA_WHITE)
                tot_keys = sum(m.keys for m in party.members)
                tot_gems = sum(m.gems for m in party.members)
                tot_torches = sum(m.torches for m in party.members)
                tot_powder = sum(m.powder for m in party.members)
                draw_line(
                    f"KEYS:{tot_keys} GEMS:{tot_gems} TOR:{tot_torches} POWD:{tot_powder}",
                    EGA_LIGHT_GRAY,
                )
                if party.torch_duration > 0:
                    draw_line(f"TORCH LIGHT: {party.torch_duration}", EGA_YELLOW)
                if sky is not None and target_rect.bottom - curr_y >= line_h:
                    from py_exodus.ui.party_panel import sky_wind_text
                    from py_exodus.screens.overworld import draw_moon_glyph

                    txt = f_text.render("MOONS", True, EGA_LIGHT_GRAY)
                    surface.blit(txt, (x_left, curr_y))
                    r = max(2, line_h // 3)
                    gx = x_left + txt.get_width() + r + 4
                    cy = curr_y + line_h // 2
                    draw_moon_glyph(surface, gx, cy, r, sky["trammel"])
                    draw_moon_glyph(surface, gx + 2 * r + 4, cy, r, sky["felucca"])
                    wind = sky_wind_text(sky)
                    if wind:
                        surface.blit(
                            f_text.render(wind.upper(), True, EGA_LIGHT_GRAY),
                            (gx + 3 * r + 12, curr_y),
                        )
                    curr_y += line_h
            if target_rect.bottom - curr_y >= line_h * 3 + 6:
                draw_separator()
                eff_auto_combat = bool(autoplay or auto_combat)
                speed_txt = (
                    f" ({step_interval:.2f}s)"
                    if autoplay and step_interval is not None
                    else ""
                )
                draw_line(
                    f"AUTOPLAY:   {'ON' if autoplay else 'OFF'}{speed_txt}",
                    EGA_BRIGHT_GREEN if autoplay else EGA_LIGHT_GRAY,
                )
                mode = autoplay_mode_name(manager) if autoplay else None
                if mode and target_rect.bottom - curr_y >= line_h * 3 + 6:
                    draw_line(f"MODE:       {mode.upper()}", EGA_BRIGHT_GREEN)
                draw_line(
                    f"AUTOCOMBAT: {'ON' if eff_auto_combat else 'OFF'}",
                    EGA_BRIGHT_GREEN if eff_auto_combat else EGA_LIGHT_GRAY,
                )
                draw_line(f"TURN: {party.moves}", EGA_WHITE)
                self._render_debug(surface, f_text, x_left, curr_y, target_rect, is_large)

    @staticmethod
    def _cheats() -> list[tuple[int, str]]:
        """The debug cheats that are on: (number, name)."""
        from py_exodus import debug as _dbg

        return [
            (idx + 1, label.replace(" ", ""))
            for idx, (label, _, attr) in enumerate(_dbg._MENU_ITEMS)
            if getattr(_dbg.CHEATS, attr, False)
        ]

    @staticmethod
    def _render_debug(surface, f_text, x_left, curr_y, target_rect, is_large) -> None:
        """The DEBUG tag and the active cheat flags, when any are on."""
        active_cheats = StatsPanel._cheats()
        if not active_cheats:
            return
        if curr_y + f_text.get_linesize() > target_rect.bottom:
            return
        dbg_surf = f_text.render("DEBUG", True, EGA_BRIGHT_RED)
        surface.blit(dbg_surf, (x_left, curr_y))
        if active_cheats:
            flags_txt = (
                " " + " ".join(f"{num}:{lbl}" for num, lbl in active_cheats)
                if is_large
                else " " + "".join(str(num) for num, _ in active_cheats)
            )
            flags_surf = f_text.render(flags_txt, True, EGA_YELLOW)
            surface.blit(flags_surf, (x_left + dbg_surf.get_width(), curr_y))
