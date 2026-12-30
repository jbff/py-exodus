"""The right-hand party panel (approved mockup, 2026-11-22).

Framed member cards on top, every field in a fixed column so the cards line
up (user 2026-12-09):

    NAME [TAG]                                Race Class · Sex · Lv 25
    HP ▬▬ 9,999/9,999   MP ▬▬ 99/99         Food 9,999      XP 9,999
    Str 99  Dex 99  Int 99  Wis 99    2-H-SWD · +2 PLATE  Gold 9,999

with a status edge and tag; then the party's supplies, the quest chips (marks, cards, exotics)
and location / turn / autoplay (with its goal) / autocombat.
"""
from __future__ import annotations

from functools import lru_cache
from types import SimpleNamespace

import pygame

from py_exodus.constants import ArmorType, Status, WeaponType
from py_exodus.entities.character import MARK_SLOTS
from py_exodus.ui.text_log import drawn, get_hud_font

BOLD_FONT = "BarlowSemiCondensed-SemiBold.ttf"

INK = (216, 216, 216)
WHITE = (255, 255, 255)
DIM = (170, 170, 170)
FAINT = (102, 102, 102)
FRAME = (58, 58, 58)
SECTION = (51, 51, 51)
HEADER = (125, 143, 160)
WHO = (143, 176, 200)
GEAR = (208, 168, 96)
GOLDEN = (255, 216, 74)
ACTIVE_FRAME = (107, 90, 26)
HP_RED = (232, 48, 48)
MP_BLUE = (32, 192, 224)
BAR_BG = (58, 58, 58)
CYAN = (95, 224, 255)
ON_GREEN = (125, 255, 125)
OFF = (119, 119, 119)
GOAL_DIM = (176, 150, 80)
ROUTE_NOW = (95, 224, 255)
ROUTE_TEXT = (190, 190, 190)

# Member card colours (option A, user 2026-11-26): labels go quiet and the
# values carry the colour, so a detail stands out at a glance.
LABEL = (140, 140, 140)
NO_MP = (90, 90, 90)
NO_BAR = (34, 34, 34)  # the empty MP bar of a class without magic
MP_TEXT = (120, 220, 255)
FOOD_TEXT = (230, 190, 120)
FOOD_LOW = (255, 110, 90)
FOOD_LOW_BELOW = 100
GOLD_TEXT = (255, 216, 74)
XP_TEXT = (150, 220, 230)
LEVEL_READY = (140, 255, 140)  # Lord British would raise the level (user 2026-12-09)
STAT_LABEL = {"Str": (255, 120, 100), "Dex": (120, 230, 120), "Int": (110, 170, 255), "Wis": (200, 150, 255)}


def health_colours(frac: float) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """(bar, text) colours for an HP fraction: green above two thirds,
    yellow above one third, red below."""
    if frac > 2 / 3:
        return (70, 200, 90), (110, 230, 110)
    if frac > 1 / 3:
        return (230, 190, 40), (240, 210, 80)
    return HP_RED, (255, 90, 80)

# Card edge and tag per status (spec item 5: status-colored edge).
STATUS_LOOK = {
    Status.POISONED: ((63, 212, 63), "POISONED", (31, 111, 31), (191, 255, 191)),
    Status.DEAD: ((200, 48, 48), "DEAD", (110, 24, 24), (255, 200, 200)),
    Status.ASH: ((150, 150, 150), "ASHES", (70, 70, 70), (230, 230, 230)),
}

MARKS = tuple((name.title(), slot) for slot, name in enumerate(MARK_SLOTS))
CARDS = (("Love", 3), ("Sol", 1), ("Moons", 2), ("Death", 0))
MARK_ON, CARD_ON, EXOTIC_ON = (224, 176, 64), (127, 200, 255), (200, 139, 255)

GOAL_LABELS = {
    "setup_party": "Form the Party",
    "buy_food": "Buy Food",
    "resurrect_dead": "Raise the Dead",
    "cure_poison": "Cure Poison",
    "outfit": "Buy Gear",
    "grind_and_level": "Level Up",
    "buy_gems": "Buy Gems",
    "buy_torches": "Buy Torches",
    "get_mark_kings": "Mark of Kings",
    "buy_keys": "Buy Keys",
    "sail_whirlpool": "Sail the Whirlpool",
    "ambrosia_cards_shrines": "Ambrosia: Cards, Shrines",
    "exit_ambrosia": "Leave Ambrosia",
    "get_remaining_marks": "The Other Marks",
    "dig_exotics": "Dig the Exotics",
    "conquer_exodus": "Conquer Exodus",
    "done": "Done",
    # Discovery mode's errands
    "canvass_town": "Talk to Everyone",
    "ask_lord_british": "Ask Lord British",
    "explore": "Explore Sosaria",
    "clear_dungeon": "Clear Dungeons",
    "watch_for_dawn": "Watch for Dawn",
    "buy_clues": "Buy Clues",
    "dawn_wizards": "Dawn's Wizards",
    "pray_yew": "Pray in Yew",
    "seek_time_lord": "Seek the Time Lord",
}


def _fmt(n: int) -> str:
    return f"{n:,}"


def _title(enum_value) -> str:
    return str(getattr(enum_value, "name", enum_value) or "?").replace("_", " ").title()


def sky_wind_text(sky: dict) -> str | None:
    """The wind words after the moons; None where LairWare hides the wind
    (dungeons, combat)."""
    if not sky.get("show_wind", True):
        return None
    wind = sky.get("wind")
    return "Wind CALM" if wind is None else f"Wind {wind.name}"


def _ready_to_level(m) -> bool:
    """Lord British would raise this member a level now (enough
    experience, under 25, and the Mark of Kings past level 4)."""
    refusal = getattr(getattr(m, "character", m), "lord_british_refusal", None)
    return callable(refusal) and not m.is_disabled() and refusal() is None


@lru_cache(maxsize=4096)
def _text_w(font, text) -> int:
    """The width of ``text`` in ``font``: asked many times a frame for the same words."""
    size = getattr(font, "size", None)
    return size(text)[0] if size else font.render(text, True, INK).get_width()


def _wrap(font, text, width) -> list[str]:
    """``text`` in lines of whole words no wider than ``width``."""
    lines = [""]
    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if lines[-1] and _text_w(font, joined) > width:
            lines.append(word)
        else:
            lines[-1] = joined
    return lines


class _Flow:
    """Left-to-right runs of text and widgets that wrap inside a width."""

    def __init__(self, surface, x, y, width, line_h, gap):
        self.s, self.x0, self.x, self.y = surface, x, x, y
        self.right, self.line_h, self.gap = x + width, line_h, gap

    def _place(self, w):
        if self.x > self.x0 and self.x + w > self.right:
            self.x, self.y = self.x0, self.y + self.line_h
        pos = (self.x, self.y)
        self.x += w + self.gap
        return pos

    def text(self, font, text, color, tight=False):
        img = drawn(font, text, color)
        x, y = self._place(img.get_width())
        self.s.blit(img, (x, y + (self.line_h - img.get_height()) // 2))
        if tight:
            self.x -= self.gap // 2
        return img.get_width()

    def bar(self, frac, color, w=50, h=9, bg=BAR_BG):
        x, y = self._place(w)
        top = y + (self.line_h - h) // 2
        pygame.draw.rect(self.s, bg, (x, top, w, h), border_radius=2)
        fill = int(round(w * max(0.0, min(1.0, frac))))
        if fill:
            pygame.draw.rect(self.s, color, (x, top, fill, h), border_radius=2)

    def chip(self, font, text, lit_color):
        img = drawn(font, text, (0, 0, 0) if lit_color else FAINT)
        w = img.get_width() + 12
        x, y = self._place(w)
        r = pygame.Rect(x, y + 1, w, self.line_h - 2)
        if lit_color:
            pygame.draw.rect(self.s, lit_color, r, border_radius=r.height // 2)
        else:
            pygame.draw.rect(self.s, (68, 68, 68), r, width=1, border_radius=r.height // 2)
        self.s.blit(img, (x + 6, r.y + (r.height - img.get_height()) // 2))

    def step_chip(self, font, text, state):
        """A route step: "done" (faint), "now" (lit) or "next" (outlined)."""
        lit = state == "now"
        ink = (0, 0, 0) if lit else FAINT if state == "done" else ROUTE_TEXT
        img = drawn(font, text, ink)
        w = img.get_width() + 12
        x, y = self._place(w)
        r = pygame.Rect(x, y + 1, w, self.line_h - 2)
        if lit:
            pygame.draw.rect(self.s, ROUTE_NOW, r, border_radius=r.height // 2)
        elif state == "next":
            pygame.draw.rect(self.s, (68, 68, 68), r, width=1, border_radius=r.height // 2)
        self.s.blit(img, (x + 6, r.y + (r.height - img.get_height()) // 2))

    def key_hint(self, f_key, f_text, key, text):
        """A key cap and what it does."""
        img = drawn(f_key, key, HEADER)
        w = img.get_width() + 10
        x, y = self._place(w)
        r = pygame.Rect(x, y + 2, w, self.line_h - 4)
        pygame.draw.rect(self.s, (68, 68, 68), r, width=1, border_radius=3)
        self.s.blit(img, (x + 5, r.y + (r.height - img.get_height()) // 2))
        self.x -= self.gap // 2
        self.text(f_text, text, FAINT)

    def moon(self, phase, radius):
        from py_exodus.screens.overworld import draw_moon_glyph

        size = 2 * radius + 3
        x, y = self._place(size)
        if phase is not None:  # None: the space only (fit measures)
            draw_moon_glyph(self.s, x + size // 2, y + self.line_h // 2, radius, phase)

    def text_clip(self, font, text, color, tight=False):
        """Text cut to what is left of this line, ending "…" where cut
        (never wraps)."""
        room = self.right - self.x
        if _text_w(font, text) > room:
            while text and _text_w(font, text.rstrip() + "…") > room:
                text = text[:-1]
            text = text.rstrip() + "…"
        img = drawn(font, text, color)
        self.s.blit(img, (self.x, self.y + (self.line_h - img.get_height()) // 2))
        self.x += img.get_width() + (self.gap - self.gap // 2 if tight else self.gap)
        return img.get_width()

    def newline(self):
        self.x, self.y = self.x0, self.y + self.line_h

    def end_at(self, y):
        """Close the flow at ``y`` (a block of fixed height)."""
        self.x, self.y = self.x0, max(y, self.bottom())

    def bottom(self):
        return self.y + self.line_h if self.x > self.x0 else self.y


# Font scales tried to fill the panel's height, largest first. Sizes keep the
# 432-px design's proportions at any width, then grow into the height the
# panel has (960x720) or shrink where it is short (narrow windows hit the
# 10-px font floor). What a scale step leaves over is shared out between the
# blocks, up to SPREAD_MAX pixels a gap, so the panel ends one pad above
# its bottom edge instead of over a strip of empty black.
FIT_SCALES = (1.16, 1.12, 1.08, 1.04, 1.0, 0.96, 0.92, 0.88, 0.84, 0.8, 0.76, 0.72)
SPREAD_MAX = 12
_FIT: dict[tuple, tuple[float, int]] = {}


class _FitSample:
    """The tallest autoplay block (fit makes room for it)."""

    label = "MOONGATE TO MONTOR WEST"
    detail = "For: The Marks of Fire and Force"
    route = ("CAPTURE", "SAIL", "GATE", "WALK", "MARKS")
    leg = 1


# The widest sky row: room for both moons (not drawn), the longest wind
# and the Time Stopped chip.
_FIT_SKY = {"trammel": None, "felucca": None, "wind": SimpleNamespace(name="NORTHWEST"),
            "time_stopped": True}


def _fit_key(party, rect) -> tuple:
    return (rect.width, rect.height, len(party.members))


def _widest(party):
    """A copy of ``party`` with every number at its widest (9,999 HP,
    food, gold and experience, stats 99) and the longest gear names, so the
    layout fit once holds for the whole game."""
    import copy

    sample = SimpleNamespace(
        members=[copy.deepcopy(getattr(m, "character", m)) for m in party.members],
        active_member_index=0, torch_duration=1000,
    )
    for m in sample.members:
        m.level, m.hp, m.max_hp = 25, 9999, 9999
        if m.max_mp > 0:
            m.mp = m.max_mp = 99
        m.food = m.gold = m.exp = 9999
        m.str = m.dex = m.int = m.wis = 99
        m.weapon, m.armor = WeaponType.SWORD_2H, ArmorType.PLATE_P2
    sample.food = sample.gold = 39996
    sample.moves = 999_999
    return sample


def _pad(rect) -> int:
    return max(4, rect.width // 72)


def fit(panel: PartyPanel, party, rect) -> tuple[float, int]:
    """(font scale, extra gap) for ``rect``: the largest FIT_SCALES entry at
    which the panel, with the tallest autoplay block, ends a pad above the
    bottom and the member cards' columns fit their width, and the height
    left over shared between its blocks. Cached per panel size and member
    count, so the layout never moves with autoplay's text or on/off."""
    if panel.font is not None:
        return 1.0, 0
    key = _fit_key(party, rect)
    if key not in _FIT:
        party = _widest(party)
        scratch = pygame.Surface(rect.size)
        area = scratch.get_rect()
        limit = area.bottom - _pad(area)
        _FIT[key] = (FIT_SCALES[-1], 0)
        gaps = len(party.members) + 3
        for s in FIT_SCALES:
            panel._too_wide = False
            bottom = panel.render(
                scratch, party, area, autoplay=True, auto_combat=True, step_interval=0.08,
                location_text="Castle of Lord British (63,63)",
                goal="ambrosia_cards_shrines", sky=_FIT_SKY, subgoal=_FitSample,
                scale=s, spread=0, one_goal=True,
            )
            if bottom <= limit and not panel._too_wide:
                _FIT[key] = (s, min(SPREAD_MAX, (limit - bottom) // gaps))
                break
    return _FIT[key]


def shrink_fit(party, rect) -> bool:
    """After an overflow (content taller than the fit measured, e.g. a long
    gear name wrapping): drop the spread, then one size down. False at the
    smallest."""
    key = _fit_key(party, rect)
    cur, spread = _FIT.get(key, (1.0, 0))
    if spread:
        _FIT[key] = (cur, 0)
        return True
    smaller = [s for s in FIT_SCALES if s < cur]
    if not smaller:
        return False
    _FIT[key] = (smaller[0], 0)
    return True


class PartyPanel:
    """Draws the panel into a rect of at least 240 pixels' width."""

    def __init__(self, names: tuple[dict, dict] = ({}, {}), font=None):
        self.weapon_names, self.armor_names = names
        self.font = font  # one font for everything (tests)

    def fonts(self, width: int, scale: float = 1.0):
        if self.font is not None:
            return (self.font,) * 4
        k = width / 432.0 * scale
        size = lambda px: max(10, int(round(px * k)))  # noqa: E731
        return (
            get_hud_font(size(19), BOLD_FONT),  # name
            get_hud_font(size(14)),  # body
            get_hud_font(size(12), BOLD_FONT),  # section header, tags
            get_hud_font(size(14), BOLD_FONT),  # values
        )

    def render(self, surface, party, rect, *, autoplay=False, auto_combat=False,
               step_interval=None, location_text=None, goal=None, sky=None,
               subgoal=None, scale=None, spread=None, one_goal=False,
               show_active=False, mode=None) -> int:
        """Draw the panel; returns the y below its last block. ``goal`` is
        the planner's goal (shown as the next goal while autoplay is off),
        ``subgoal`` autoplay's (autoplay.subgoal.Subgoal), ``one_goal``
        F8's mode (autoplay stops when the goal changes). ``scale`` and
        ``spread`` (extra pixels between blocks) default to fit()'s.
        ``show_active`` lights the member whose turn it is: in combat only
        (user 2026-12-09)."""
        if scale is None or spread is None:
            fit_scale, fit_spread = fit(self, party, rect)
            scale = fit_scale if scale is None else scale
            spread = fit_spread if spread is None else spread
        self._spread = spread
        f_name, f_body, f_small, f_bold = self.fonts(rect.width, scale)
        # Bars and gaps scale with the fonts (k is 1 at the 432-px design).
        self._k = 1.0 if self.font is not None else rect.width / 432.0 * scale
        pad = _pad(rect)
        line_h = f_body.get_linesize() + self._px(5, 2)
        y = rect.y + pad
        inner = pygame.Rect(rect.x + pad, 0, rect.width - 2 * pad, 0)

        for i, m in enumerate(party.members):
            y = self._member(surface, m, show_active and i == party.active_member_index, inner, y,
                             f_name, f_body, f_small, line_h) + self._px(6, 3) + spread

        # Party supplies
        y = self._section(surface, inner, y, "PARTY", f_small, lambda fl: self._supplies(
            fl, party, f_body, f_bold), line_h)
        # Quest
        y = self._section(surface, inner, y, "QUEST", f_small, lambda fl: self._quest(
            fl, party, f_body, f_small), line_h + self._px(2, 1))
        # Where / turn / sky
        y = self._section(surface, inner, y, None, f_small, lambda fl: self._status(
            fl, party, f_body, f_bold, location_text, sky), line_h)
        # Autoplay: on or off, the goal, what it does now, the trip's route
        y = self._section(surface, inner, y, None, f_small, lambda fl: self._autoplay(
            fl, f_body, f_small, f_bold, autoplay, auto_combat, step_interval,
            goal, subgoal, one_goal, mode), line_h)
        return y - self._px(6, 3) - spread

    def render_panes(self, surface, party, panes, *, autoplay=False, auto_combat=False,
                     step_interval=None, location_text=None, goal=None, sky=None,
                     subgoal=None, one_goal=False, show_active=False, mode=None,
                     tracker=True, spare_row=False) -> int:
        """The same blocks laid out in ``panes`` (ui/layout.py), at the design
        size. With ``tracker`` off the last clues heard take the quest
        tracker's place, and the goal autoplay would take up next, which
        names the quest, is not shown. ``spare_row`` leaves the strip's second
        row empty (the Cheats tag's). Returns the y below the strip's rows."""
        self._k, self._spread = 1.0, 0
        f_name, f_body, f_small, f_bold = self.fonts(432)
        line_h = f_body.get_linesize() + self._px(5, 2)
        y = panes.side.y
        for i, m in enumerate(party.members):
            y = self._member(surface, m, show_active and i == party.active_member_index,
                             panes.side, y, f_name, f_body, f_small, line_h) + self._px(6, 3)
        self._section(surface, panes.side, y, "PARTY", f_small, lambda fl: self._supplies(
            fl, party, f_body, f_bold, one_row=True), line_h)
        self._sky_box(surface, panes.sky, party, f_body, f_small, f_bold, line_h, sky)
        self._map_heading(surface, panes, f_body, location_text)
        if tracker:
            self._quest(self._headed(surface, panes.tracker, "QUEST", f_small, 3, gap=5), party, f_body, f_small)
        else:
            self._clues(self._headed(surface, panes.tracker, "LAST CLUES", f_small, 4),
                        party, f_body, panes.tracker.bottom)
        state = [("OFF", OFF)]
        if autoplay:
            state = [(f"ON ({step_interval:.2f}s)" if step_interval is not None else "ON", ON_GREEN)]
            state += [(f"· {mode}", ON_GREEN)] if mode else []
            state += [("· 1 goal", GOLDEN)] if one_goal else []
        self._autoplay_rows(self._headed(surface, panes.autoplay, "AUTOPLAY", f_small, 4, gap=8, state=state),
                            f_body, f_small, f_bold, autoplay, auto_combat,
                            goal if tracker or autoplay else None, subgoal)
        return self._strip(surface, panes.strip, party, f_body, line_h, tracker, 1 if spare_row else 2)

    def _headed(self, s, rect, title, f_small, rows, gap=12, state=()):
        """A box filling ``rect``: its heading (``state``: coloured words
        after it), a space, and the flow for ``rows`` rows spread over the
        rest, so boxes side by side come out even."""
        pygame.draw.rect(s, SECTION, rect, width=1, border_radius=2)
        x, w, small_h = rect.x + 7, rect.width - 14, f_small.get_height()
        head = _Flow(s, x, rect.y + 5, w, small_h, 5)
        head.text(f_small, title, HEADER)
        for word, colour in state:
            head.text_clip(f_small, word, colour)
        top = rect.y + 5 + small_h + 6
        return _Flow(s, x, top, w, min(30, (rect.bottom - 5 - top) // rows), gap)

    def _strip(self, s, rect, party, f_body, line_h, tracker, rows):
        """The notebook's newest: the last clue and the last find, or the last
        two finds where the clues have the tracker's box. Returns the y below."""
        from py_exodus.autoplay.discovery import last_finds
        from py_exodus.ui.notebook import cap, nice

        pygame.draw.rect(s, SECTION, rect, width=1, border_radius=2)
        nb = getattr(party, "discovery", None) or {}
        lines = [("Found", cap(text), source) for text, source in last_finds(nb)]
        if tracker and nb.get("heard"):
            text, where = nb["heard"][-1]
            lines.insert(0, ("Heard", f'"{text}"', nice(where) if where else ""))
        fl = _Flow(s, rect.x + 7, rect.y + 4, rect.width - 14, line_h, 8)
        if not lines:
            fl.text(f_body, "What you hear and find is noted here, and in the notebook (F5).", LABEL)
            fl.newline()
        for kind, text, source in lines[:rows]:
            fl.text(f_body, kind, HEADER)
            fl.text_clip(f_body, text, WHITE)
            if source and fl.right - fl.x > 40:
                fl.text_clip(f_body, source, WHO)
            fl.newline()
        return fl.y

    # -- pieces ---------------------------------------------------------

    _k = 1.0
    _spread = 0
    _too_wide = False  # set by a render whose card columns overran the card

    def _px(self, design: int, least: int, grow: bool = True) -> int:
        """A design-size length (at the 432-px panel) scaled to this one;
        with ``grow`` False never past the design size (the HP/MP bars, so
        larger text keeps its line)."""
        k = self._k if grow else min(1.0, self._k)
        return max(least, int(round(design * k)))

    def _card_columns(self, f_body, w, gap):
        """Where each field of a member card starts, measured on the widest
        late-game values (HP 9,999/9,999, MP 99/99, food, gold and XP 9,999,
        stats 99), so the fields line up across the cards whatever each
        member holds. Numbers are measured in the widest digit (Barlow's
        digits differ in width). Row 2: HP and MP from the left, food spread
        between, XP ending at the card's right edge under the level. Row 3:
        the stats a gap apart, the gear after them, gold ending at the right
        edge. Offsets are from the card's text x."""
        tw = lambda t: _text_w(f_body, t)  # noqa: E731
        lg = gap - gap // 2  # a label's gap to its value (the flow's tight)
        bar_w, bar_h = self._px(50, 24, grow=False), self._px(9, 6, grow=False)
        digit = max(tw(d) for d in "0123456789")
        num, slash, two = 4 * digit + tw(","), tw("/"), 2 * digit
        hp = tw("HP") + lg + bar_w + gap + num + slash + num
        mp = tw("MP") + lg + bar_w + gap + two + slash + two
        food = tw("Food") + lg + num
        xp = tw("XP") + lg + num
        slack = w - hp - mp - food - xp
        if slack < 3 * gap:  # the columns would touch: fit() takes a smaller size
            self._too_wide = True
        sep = max(2, slack // 3)
        row2 = {"HP": 0, "MP": hp + sep, "Food": hp + mp + 2 * sep, "XP": w - xp}
        row3, x = {}, 0
        for label in STAT_LABEL:
            row3[label] = x
            x += tw(label) + lg + two + gap
        row3["gear"] = x + gap // 2
        row3["Gold"] = w - tw("Gold") - lg - num
        return SimpleNamespace(row2=row2, row3=row3, lg=lg, gap=gap, bar_w=bar_w, bar_h=bar_h,
                               num=num, two=two, slash=slash)

    def _field(self, fl, f_body, c, x, label, value, color, width, label_col=LABEL):
        """``label`` at ``x``, its value right-aligned in ``width`` after it."""
        fl.x = x
        fl.text(f_body, label, label_col, tight=True)
        self._right(fl, f_body, value, color, x + _text_w(f_body, label) + c.lg + width)

    @staticmethod
    def _right(fl, font, text, color, right):
        """``text`` ending at ``right`` (a right-aligned number)."""
        fl.x = right - _text_w(font, text)
        fl.text(font, text, color)

    def _meter(self, fl, f_body, c, x, label, value, top, width, bar_col, text_col):
        """A label, a bar and value/top with the slash at a fixed x (the
        values line up on it); ``top`` 0 is a class without the meter: the
        label, an empty bar and a dash, dimmed, in the same width."""
        fl.x = x
        fl.text(f_body, label, LABEL if top else NO_MP, tight=True)
        fl.x = x + _text_w(f_body, label) + c.lg
        if top:
            fl.bar(value / top, bar_col, c.bar_w, c.bar_h)
        else:
            fl.bar(0.0, bar_col, c.bar_w, c.bar_h, bg=NO_BAR)
        slash_x = fl.x - fl.gap + c.gap + width
        if top:
            fl.x = slash_x - _text_w(f_body, _fmt(value))
            fl.text(f_body, f"{_fmt(value)}/{_fmt(top)}", text_col)
        else:
            dash = "—"
            fl.x = slash_x + (c.slash - _text_w(f_body, dash)) // 2
            fl.text(f_body, dash, NO_MP)

    def _member(self, s, m, active, inner, y, f_name, f_body, f_small, line_h):
        look = STATUS_LOOK.get(m.status)
        edge = GOLDEN if active else (look[0] if look else (85, 85, 85))
        frame = ACTIVE_FRAME if active else FRAME
        x = inner.x + 4 + 7
        w = inner.width - 4 - 14
        top = y
        y += self._px(5, 3)
        # line 1: name (+ tag) ... who, then the level in its own column
        name_img = drawn(f_name, m.name.upper(), GOLDEN if active else WHITE)
        s.blit(name_img, (x, y))
        nx = x + name_img.get_width() + 6
        if look:
            tag = drawn(f_small, look[1], look[3])
            tr = pygame.Rect(nx, y + (name_img.get_height() - tag.get_height()) // 2,
                             tag.get_width() + 8, tag.get_height())
            pygame.draw.rect(s, look[2], tr, border_radius=2)
            s.blit(tag, (nx + 4, tr.y))
        sex = getattr(getattr(m, "sex", None), "value", getattr(m, "sex", ""))
        base = y + name_img.get_height()
        lv_x = x + w - _text_w(f_body, "25") - _text_w(f_body, " ") - _text_w(f_body, "Lv")
        who = drawn(f_body, f"{_title(m.race)} {_title(m.profession)} · {sex} · ", WHO)
        s.blit(who, (lv_x - who.get_width(), base - who.get_height()))
        lv_img = drawn(f_body, "Lv", LABEL)
        s.blit(lv_img, (lv_x, base - lv_img.get_height()))
        # Green while Lord British would raise it (user 2026-12-09).
        lv_num = drawn(f_body, str(m.level), LEVEL_READY if _ready_to_level(m) else WHITE)
        s.blit(lv_num, (x + w - lv_num.get_width(), base - lv_num.get_height()))
        y = base
        # line 2: HP, MP, food, gold, each in its column
        gap = self._px(9, 4)
        c = self._card_columns(f_body, w, gap)
        fl = _Flow(s, x, y, w, line_h, gap)
        frac = m.hp / m.max_hp if m.max_hp else 0
        bar_col, hp_col = health_colours(frac)
        self._meter(fl, f_body, c, x, "HP", m.hp, m.max_hp, c.num, bar_col, hp_col)
        self._meter(fl, f_body, c, x + c.row2["MP"], "MP", m.mp, m.max_mp if m.max_mp > 0 else 0,
                    c.two, MP_BLUE, MP_TEXT)
        for label, value, col in (
            ("Food", m.food, FOOD_LOW if m.food < FOOD_LOW_BELOW else FOOD_TEXT),
            ("XP", m.exp, XP_TEXT),
        ):
            self._field(fl, f_body, c, x + c.row2[label], label, _fmt(value), col, c.num)
        fl.newline()
        # line 3: stats, gear, gold
        for label, value in zip(STAT_LABEL, (m.str, m.dex, m.int, m.wis)):
            self._field(fl, f_body, c, x + c.row3[label], label, _fmt(value), WHITE, c.two,
                        label_col=STAT_LABEL[label])
        gear = self._gear(m)
        gold_x = x + c.row3["Gold"]
        fl.x = x + c.row3["gear"]
        if fl.x + _text_w(f_body, gear) > gold_x - c.gap:
            self._too_wide = True  # fit() takes a smaller size
        right, fl.right = fl.right, gold_x - c.gap
        fl.text_clip(f_body, gear, GEAR)
        fl.right = right
        self._field(fl, f_body, c, gold_x, "Gold", _fmt(m.gold), GOLD_TEXT, c.num)
        y = fl.bottom() + self._px(4, 2)
        box = pygame.Rect(inner.x, top, inner.width, y - top)
        pygame.draw.rect(s, frame, box, width=1, border_radius=2)
        pygame.draw.rect(s, edge, (inner.x, top, 4, box.height),
                         border_top_left_radius=2, border_bottom_left_radius=2)
        return y

    def _gear(self, m) -> str:
        def name(kind, names):
            key = getattr(kind, "name", "NONE")
            return names.get(key, _title(kind))
        return f"{name(m.weapon, self.weapon_names)} · {name(m.armor, self.armor_names)}"

    def _section(self, s, inner, y, title, f_small, body, line_h, gap=12):
        top = y
        x, w = inner.x + 7, inner.width - 14
        y += self._px(5, 3)
        if title:
            img = drawn(f_small, title, HEADER)
            s.blit(img, (x, y))
            y += img.get_height()
        fl = _Flow(s, x, y, w, line_h, self._px(gap, 5))
        body(fl)
        y = fl.bottom() + self._px(5, 3)
        pygame.draw.rect(s, SECTION, (inner.x, top, inner.width, y - top), width=1, border_radius=2)
        return y + self._px(6, 3) + self._spread

    @staticmethod
    def _kv(fl, f_body, f_bold, label, value):
        fl.text(f_body, label, INK, tight=True)
        fl.text(f_bold, value, WHITE)

    def _supplies(self, fl, party, f_body, f_bold, one_row=False):
        """The party's totals; ``one_row`` closes the gaps up as far as large
        numbers need to stay on one line, and leaves the torchlight out."""
        tot = lambda a: sum(getattr(m, a) for m in party.members)  # noqa: E731
        items = [(label, _fmt(value)) for label, value in (
            ("Food", party.food), ("Gold", party.gold), ("Keys", tot("keys")),
            ("Gems", tot("gems")), ("Torches", tot("torches")), ("Powders", tot("powder")))]
        if one_row:
            words = sum(_text_w(f_body, a) + _text_w(f_bold, b) for a, b in items)
            # Six pairs: half a gap inside each, a whole one between them.
            fl.gap = max(3, min(fl.gap, (fl.right - fl.x0 - words) // 9))
        for label, value in items:
            self._kv(fl, f_body, f_bold, label, value)
        if party.torch_duration > 0 and not one_row:
            self._kv(fl, f_body, f_bold, "Torchlight", str(party.torch_duration))

    def _quest(self, fl, party, f_body, f_small):
        members = party.members
        fl.text(f_body, "Marks", INK)
        for label, i in MARKS:
            # Lit only when the quest is done: every member holds the mark
            # (the force fields and the castle want it on each one).
            fl.chip(f_body, label, MARK_ON if members and all(m.marks[i] for m in members) else None)
        fl.newline()
        fl.text(f_body, "Cards", INK)
        for label, i in CARDS:
            fl.chip(f_body, label, CARD_ON if any(m.cards[i] for m in members) else None)
        fl.newline()
        ew = sum(1 for m in members if m.weapon == WeaponType.EXOTIC
                 or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
        ea = sum(1 for m in members if m.armor == ArmorType.EXOTIC
                 or m.armors.get(ArmorType.EXOTIC, 0) > 0)
        n = len(members)
        # Like the marks: lit once every member has one, no count.
        fl.text(f_body, "Exotics", INK)
        fl.chip(f_body, "Weapons", EXOTIC_ON if n and ew >= n else None)
        fl.chip(f_body, "Armor", EXOTIC_ON if n and ea >= n else None)

    def _status(self, fl, party, f_body, f_bold, location_text, sky=None):
        if location_text:
            fl.text(f_body, location_text, CYAN)
        self._kv(fl, f_body, f_bold, "Turn", _fmt(party.moves))
        if sky is not None:
            fl.newline()
            # Moons first (Trammel, Felucca) so they never move with the
            # wind's length, then the wind where it is shown.
            fl.text(f_body, "Moons", INK)
            radius = max(3, fl.line_h // 3)
            fl.moon(sky["trammel"], radius)
            fl.moon(sky["felucca"], radius)
            fl.x += fl.gap
            wind = sky_wind_text(sky)
            if wind:
                fl.text(f_body, wind, INK)
            if sky.get("time_stopped"):
                fl.chip(f_body, "Time Stopped", GOLDEN)

    def _sky_box(self, s, rect, party, f_body, f_small, f_bold, line_h, sky):
        """Moons, wind and turn, then what is running out: the torch, and
        stopped time. The last of the five rows says which key lists the keys
        (user 2026-12-30), and gives way when all the rest are there."""
        pygame.draw.rect(s, SECTION, rect, width=1, border_radius=2)
        fl = _Flow(s, rect.x + 7, rect.y + 5, rect.width - 14, min(line_h + 2, (rect.height - 10) // 5), 12)
        if sky is not None:
            radius = max(3, f_body.get_linesize() // 3)
            fl.text(f_body, "Moons", INK)
            fl.moon(sky["trammel"], radius)
            fl.moon(sky["felucca"], radius)
            fl.newline()
            wind = sky_wind_text(sky)
            if wind:
                fl.text(f_body, wind, INK)
                fl.newline()
        self._kv(fl, f_body, f_bold, "Turn", _fmt(party.moves))
        if party.torch_duration > 0:
            fl.newline()
            self._kv(fl, f_body, f_bold, "Torchlight", str(party.torch_duration))
        if sky is not None and sky.get("time_stopped"):
            fl.newline()
            fl.chip(f_body, "Time Stopped", GOLDEN)
        last = rect.y + 5 + 4 * fl.line_h
        if fl.y < last:
            fl.end_at(last)
            fl.key_hint(f_small, f_body, "F1", "All Keys")

    @staticmethod
    def _map_heading(s, panes, f_body, location_text):
        """The mini-map's frame, headed by where the party is: the name, and
        under it the dungeon level, if any, and the coordinates."""
        pygame.draw.rect(s, SECTION, panes.place.union(panes.minimap), width=1, border_radius=2)
        name, sep, at = (location_text or "").partition(" (")
        at = f"({at}" if sep else ""
        head, sep, last = name.rpartition(" ")
        if sep and last[0] == "L" and last[1:].isdigit():
            name, at = head, f"{last} {at}"
        r = panes.place
        fl = _Flow(s, r.x + 7, r.y + 4, r.width - 14, (r.height - 4) // 2, 12)
        fl.text_clip(f_body, name, CYAN)
        fl.newline()
        fl.text(f_body, at, CYAN)

    def _clues(self, fl, party, f_body, bottom):
        """The notebook's latest clue lines, word for word with where each
        was heard, newest first: as many whole ones as fit above ``bottom``."""
        from py_exodus.ui.notebook import nice

        heard = (getattr(party, "discovery", None) or {}).get("heard") or ()
        if not heard:
            fl.text(f_body, "None yet: talk to people.", LABEL)
            return
        limit = bottom - self._px(5, 3)
        for text, where in reversed(heard):
            lines = [(t, WHITE) for t in _wrap(f_body, f'"{text}"', fl.right - fl.x0)]
            if where:
                lines.append((nice(where), WHO))
            if fl.y + len(lines) * fl.line_h > limit:
                break
            for t, colour in lines:
                fl.text_clip(f_body, t, colour)
                fl.newline()

    # The autoplay block's rows, on or off, used or not: its box keeps one
    # size, so nothing below it moves as the subgoal changes.
    AUTOPLAY_ROWS = 5

    def _autoplay(self, fl, f_body, f_small, f_bold, autoplay, auto_combat, step_interval,
                  goal, subgoal, one_goal=False, mode=None):
        """Five rows, each one line (cut, never wrapped). Autoplay on: ON/OFF,
        the goal, the subgoal (what this step is for), its detail ("For:
        The Exotics", the tag dimmed) and a planned trip's route as chips
        with the current leg lit; "· 1 goal" after ON in F8's one-goal
        mode, and which autoplay plays (``mode``: Walkthrough or Discovery).
        A subgoal with ``rows`` has those in place of the goal, the subgoal
        and its detail. Off: ON/OFF, the goal autoplay would take up next,
        and the keys."""
        top = fl.y
        fl.text(f_body, "Autoplay", INK, tight=True)
        if autoplay:
            speed = f" ({step_interval:.2f}s)" if step_interval is not None else ""
            fl.text(f_bold, f"ON{speed}", ON_GREEN, tight=bool(one_goal or mode))
            if mode:
                fl.text(f_body, f"· {mode}", ON_GREEN, tight=one_goal)
            if one_goal:
                fl.text(f_body, "· 1 goal", GOLDEN)
        else:
            fl.text(f_body, "OFF", OFF)
        on = bool(autoplay or auto_combat)
        fl.text(f_body, "Autocombat", INK, tight=True)
        fl.text(f_bold if on else f_body, "ON" if on else "OFF", ON_GREEN if on else OFF)
        fl.newline()
        goal_text = GOAL_LABELS.get(goal, goal) if goal and goal != "done" else None
        if not autoplay:
            if goal_text:
                fl.text(f_body, "Next goal", LABEL, tight=True)
                fl.text_clip(f_body, goal_text, GOAL_DIM)
                fl.newline()
            fl.key_hint(f_small, f_body, "F9", "Full Autoplay")
            fl.newline()
            fl.key_hint(f_small, f_body, "F8", "One Goal")
            fl.newline()
            fl.key_hint(f_small, f_body, "TAB", "Auto-Combat")
        elif getattr(subgoal, "rows", None):
            self._own_rows(fl, f_body, f_bold, subgoal.rows, self.AUTOPLAY_ROWS - 1)
        else:
            self._goal_rows(fl, f_body, f_small, f_bold, goal_text, subgoal)
        fl.end_at(top + self.AUTOPLAY_ROWS * fl.line_h)

    def _autoplay_rows(self, fl, f_body, f_small, f_bold, autoplay, auto_combat, goal, subgoal):
        """Autoplay's four rows under its heading, which says ON or OFF: what
        it is doing, or the keys and the goal it would take up next."""
        goal_text = GOAL_LABELS.get(goal, goal) if goal and goal != "done" else None
        if autoplay and getattr(subgoal, "rows", None):
            self._own_rows(fl, f_body, f_bold, subgoal.rows, 4)
            return
        if autoplay:
            self._goal_rows(fl, f_body, f_small, f_bold, goal_text, subgoal)
            return
        fl.key_hint(f_small, f_body, "F9", "Full Autoplay")
        fl.newline()
        fl.key_hint(f_small, f_body, "F8", "One Goal")
        fl.newline()
        fl.key_hint(f_small, f_body, "TAB", "Auto-Combat")
        fl.text(f_bold if auto_combat else f_body, "ON" if auto_combat else "OFF", ON_GREEN if auto_combat else OFF)
        if goal_text:
            fl.newline()
            fl.text(f_body, "Next goal", LABEL, tight=True)
            fl.text_clip(f_body, goal_text, GOAL_DIM)

    @staticmethod
    def _own_rows(fl, f_body, f_bold, rows, most):
        """A subgoal's own rows, ``most`` at most: (label, text[, "alarm"])."""
        for i, (label, text, *style) in enumerate(rows[:most]):
            colour = HP_RED if style == ["alarm"] else GOLDEN if i == 0 else WHITE
            fl.text(f_body, label, LABEL, tight=True)
            fl.text_clip(f_bold, text or "—", colour if text else FAINT)
            fl.newline()

    def _goal_rows(self, fl, f_body, f_small, f_bold, goal_text, subgoal):
        """Autoplay on: the goal, this step's subgoal, its detail, the route."""
        fl.text(f_body, "Goal", LABEL, tight=True)
        fl.text_clip(f_bold, goal_text or "—", GOLDEN)
        fl.newline()
        fl.text(f_body, "Now", LABEL, tight=True)
        label = getattr(subgoal, "label", None)
        fl.text_clip(f_bold, label or "—", WHITE if label else FAINT)
        fl.newline()
        detail = getattr(subgoal, "detail", None)
        if detail:
            tag, sep, value = detail.partition(": ")
            if sep:
                fl.text(f_body, tag, LABEL, tight=True)
                fl.text_clip(f_body, value, DIM)
            else:
                fl.text_clip(f_body, detail, DIM)
        fl.newline()
        route = tuple(getattr(subgoal, "route", ()) or ())
        if route:
            self._route(fl, f_body, f_small, route, getattr(subgoal, "leg", -1))

    @staticmethod
    def _route(fl, f_body, f_small, route, leg):
        """The route's steps on one line; where they don't fit, the done
        steps give way to a leading "…" (the current leg stays in view)."""
        half = fl.gap - fl.gap // 2
        sep_w = _text_w(f_body, "›") + half
        widths = [_text_w(f_small, step) + 12 + fl.gap for step in route]
        first = 0
        while first < max(leg, 0) and (
            (sep_w if first else 0) + sum(widths[first:]) + sep_w * (len(route) - first - 1)
            > fl.right - fl.x0
        ):
            first += 1
        if first:
            fl.text(f_body, "…", FAINT, tight=True)
        for i in range(first, len(route)):
            if i > first or first:
                fl.text(f_body, "›", FAINT, tight=True)
            fl.step_chip(f_small, route[i], "done" if i < leg else "now" if i == leg else "next")
