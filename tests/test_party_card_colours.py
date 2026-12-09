"""Party cards carry colour in their values (option A, user 2026-11-26)."""
import pygame
import pytest

from py_exodus.constants import Profession, Race, Sex
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.ui import party_panel as pp


def test_health_colours_by_fraction():
    assert pp.health_colours(1.0)[0] == (70, 200, 90)
    assert pp.health_colours(0.5)[0] == (230, 190, 40)
    assert pp.health_colours(0.2)[0] == pp.HP_RED


def _drawn(monkeypatch, food=150, hp=150):
    seen = []
    real = pp._Flow.text

    def spy(self, font, text, color, tight=False):
        seen.append((text, tuple(color)))
        return real(self, font, text, color, tight)

    monkeypatch.setattr(pp._Flow, "text", spy)
    c = Character("A", Sex.MALE, Race.HUMAN, Profession.FIGHTER, hp=hp, max_hp=150, food=food)
    party = Party([PartyMember(c)])
    pp.PartyPanel().render(pygame.Surface((432, 600)), party, pygame.Rect(0, 0, 432, 600))
    first = {}
    for text, col in seen:  # the member card comes before the PARTY supplies
        first.setdefault(text, col)
    return first


def test_values_are_coloured_and_labels_quiet(pygame_setup, monkeypatch):
    drawn = _drawn(monkeypatch)
    assert drawn["HP"] == pp.LABEL and drawn["Food"] == pp.LABEL
    assert drawn["150/150"] == pp.health_colours(1.0)[1]
    assert drawn["Str"] == pp.STAT_LABEL["Str"] and drawn["Wis"] == pp.STAT_LABEL["Wis"]
    # No magic: the MP column keeps its place, label and dash dimmed.
    assert drawn["MP"] == pp.NO_MP and drawn["—"] == pp.NO_MP


def test_low_food_turns_red_and_low_hp_turns_red(pygame_setup, monkeypatch):
    drawn = _drawn(monkeypatch, food=64, hp=30)
    assert drawn["64"] == pp.FOOD_LOW
    assert drawn["30/150"] == pp.health_colours(0.2)[1]


# -- fields line up across the cards (fixed columns) -------------------------

def _positions(monkeypatch, party, width=432, height=720):
    """Each member card's drawn texts as (text, left x, right x), in order."""
    cards: list[list[tuple[str, int, int]]] = []
    real_text, real_member = pp._Flow.text, pp.PartyPanel._member

    def spy_text(self, font, text, color, tight=False):
        x = self.x
        w = real_text(self, font, text, color, tight)
        if cards and cards[-1] is not None:
            cards[-1].append((text, x, x + w))
        return w

    def spy_member(self, *a, **k):
        cards.append([])
        try:
            return real_member(self, *a, **k)
        finally:
            cards.append(None)

    monkeypatch.setattr(pp._Flow, "text", spy_text)
    monkeypatch.setattr(pp.PartyPanel, "_member", spy_member)
    pp.PartyPanel().render(pygame.Surface((width, height)), party,
                           pygame.Rect(0, 0, width, height))
    # fit() lays the panel out first on its own sample: the last four are ours.
    return [c for c in cards if c is not None][-4:]


def _mixed_party(late=False):
    """Fighter (no MP), Cleric, Wizard and Ranger; ``late`` gives every
    other member the widest values."""
    from py_exodus.autoplay import batch

    party = batch.build_party()  # Thief, Fighter, Cleric, Wizard
    party.members.pop(0)
    party.add_member(Character("LIRA", Sex.FEMALE, Race.ELF, Profession.RANGER, food=7, gold=12))
    for m in party.members[1::2] if late else ():
        m.hp = m.max_hp = 9999
        m.food = m.gold = m.exp = 9999
        m.str = m.dex = m.int = m.wis = 99
        if m.max_mp:
            m.mp = m.max_mp = 99
    return party


def _starts(card, label):
    return next(x for text, x, _ in card if text == label)


def _ends_after(card, label):
    """The right edge of the value drawn just after ``label``."""
    i = next(i for i, (text, _, _) in enumerate(card) if text == label)
    return card[i + 1][2]


@pytest.mark.parametrize("width,height", [(288, 480), (432, 720), (576, 960)])
@pytest.mark.parametrize("late", [False, True])
def test_card_fields_start_at_the_same_x_on_every_card(pygame_setup, monkeypatch,
                                                       width, height, late):
    """With and without MP, small numbers or the late game's widest, each
    field's label starts at one x on all four cards and its number ends at
    one x (right-aligned in its column)."""
    party = _mixed_party(late)
    cards = _positions(monkeypatch, party, width, height)
    assert len(cards) == 4
    for label in ("HP", "MP", "Food", "XP", "Str", "Dex", "Int", "Wis", "Gold"):
        assert len({_starts(c, label) for c in cards}) == 1, label
    for label in ("Food", "XP", "Str", "Dex", "Int", "Wis", "Gold"):
        assert len({_ends_after(c, label) for c in cards}) == 1, label
    # Left to right and never overlapping; XP and gold end together at the
    # card's right edge, under the level.
    for c in cards:
        xs = [_starts(c, label) for label in ("HP", "MP", "Food", "XP")]
        assert xs == sorted(xs) and _ends_after(c, "Food") < _starts(c, "XP")
        xs = [_starts(c, label) for label in ("Str", "Dex", "Int", "Wis", "Gold")]
        assert xs == sorted(xs) and _ends_after(c, "Wis") < _starts(c, "Gold")
    assert len({_ends_after(c, label) for c in cards for label in ("XP", "Gold")}) == 1


def test_hp_and_mp_values_line_up_on_the_slash(pygame_setup, monkeypatch):
    """"150/150" and "9,999/9,999" put their slash at one x; a class
    without MP shows its dash there."""

    class _Mono:  # every glyph 6 px, so a slash's x is easy to find
        def get_linesize(self):
            return 12

        def size(self, text):
            return (max(1, len(text) * 6), 12)

        def render(self, text, antialias, color):
            return pygame.Surface(self.size(text))

    cards: list[list[tuple[str, int]]] = []
    real_text, real_member = pp._Flow.text, pp.PartyPanel._member

    def spy_text(self, font, text, color, tight=False):
        if cards:
            cards[-1].append((text, self.x))
        return real_text(self, font, text, color, tight)

    def spy_member(self, *a, **k):
        cards.append([])
        return real_member(self, *a, **k)

    monkeypatch.setattr(pp._Flow, "text", spy_text)
    monkeypatch.setattr(pp.PartyPanel, "_member", spy_member)
    party = _mixed_party(late=True)
    pp.PartyPanel(font=_Mono()).render(pygame.Surface((432, 900)), party,
                                       pygame.Rect(0, 0, 432, 900))
    hp_slash, mp_slash = set(), set()
    for card in cards[:4]:
        values = [(t, x) for t, x in card if "/" in t]  # HP, then MP if any
        hp_slash.add(values[0][1] + 6 * values[0][0].index("/"))
        if len(values) > 1:
            mp_slash.add(values[1][1] + 6 * values[1][0].index("/"))
        else:  # the dash sits on the slash
            mp_slash.add(next(x for t, x in card if t == "—"))
    assert len(hp_slash) == 1 and len(mp_slash) == 1


def test_the_level_turns_green_when_lord_british_would_raise_it(pygame_setup, monkeypatch):
    """User 2026-12-09: the level number is green while a level is waiting
    at Lord British (enough experience, and the Mark of Kings past level 4)."""
    c = Character("A", Sex.MALE, Race.HUMAN, Profession.FIGHTER, hp=150, max_hp=150)
    c.level, c.exp = 1, 99
    assert not pp._ready_to_level(PartyMember(c))
    c.exp = 100
    assert pp._ready_to_level(PartyMember(c))
    c.level, c.exp = 5, 600  # past 4 without the Mark of Kings
    assert not pp._ready_to_level(PartyMember(c))
    c.marks = [1, 0, 0, 0]
    assert pp._ready_to_level(PartyMember(c))
    seen = []
    real = pp.get_hud_font(size=14)

    class _Recorder:  # one font for the whole panel, noting each text's colour
        def get_linesize(self):
            return real.get_linesize()

        def size(self, text):
            return real.size(text)

        def render(self, text, aa, color, *a):
            seen.append((text, tuple(color)[:3]))
            return real.render(text, aa, color, *a)

    pp.PartyPanel(font=_Recorder()).render(pygame.Surface((432, 600)), Party([PartyMember(c)]),
                                           pygame.Rect(0, 0, 432, 600))
    assert ("5", pp.LEVEL_READY) in seen
    assert ("600", pp.XP_TEXT) in seen


def test_gear_shows_in_title_case_on_the_cards():
    """User 2026-12-09: py-exodus's own screens show "Bow · Leather", the
    messages keep the C64's "BOW"."""
    from py_exodus.entities.gear import armour_titles, weapon_titles

    w, a = weapon_titles(), armour_titles()
    assert (w["BOW"], w["SWORD_2H"], w["SWORD_P2"], w["EXOTIC"]) == ("Bow", "2-H Sword", "+2 Sword", "Exotic")
    assert (a["LEATHER"], a["PLATE_P2"], a["EXOTIC"]) == ("Leather", "+2 Plate", "Exotic")


def _name_colours(show_active):
    seen = []
    real = pp.get_hud_font(size=14)

    class _Recorder:
        def get_linesize(self):
            return real.get_linesize()

        def size(self, text):
            return real.size(text)

        def render(self, text, aa, color, *a):
            seen.append((text, tuple(color)[:3]))
            return real.render(text, aa, color, *a)

    party = Party([PartyMember(Character(n, Sex.MALE, Race.HUMAN, Profession.FIGHTER))
                   for n in ("ANNA", "BORIS")])
    party.active_member_index = 1
    pp.PartyPanel(font=_Recorder()).render(pygame.Surface((432, 600)), party,
                                           pygame.Rect(0, 0, 432, 600), show_active=show_active)
    return dict(c for c in seen if c[0] in ("ANNA", "BORIS"))


def test_only_combat_lights_the_member_whose_turn_it_is(pygame_setup):
    """User 2026-12-09: out of combat no member is "active"."""
    assert _name_colours(False) == {"ANNA": pp.WHITE, "BORIS": pp.WHITE}
    assert _name_colours(True) == {"ANNA": pp.WHITE, "BORIS": pp.GOLDEN}


def test_c64_tiles_blink_the_member_whose_turn_it_is():
    """C64 $7FC7-$7FE9: the tile under the member one pass in four, the
    first; the member the other three. A new member starts the count."""
    from types import SimpleNamespace

    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.realtime import SURFACE_TICK_SECONDS as T

    scr = SimpleNamespace(_blink_member=None, _blink_clock=0.0)
    blink = lambda i: CombatScreen._c64_turn_blink(scr, i)  # noqa: E731
    assert blink(0)  # the first pass shows the floor
    shown = []
    for k in range(8):
        scr._blink_clock = (k + 0.5) * T
        shown.append(blink(0))
    assert shown == [True, False, False, False] * 2
    scr._blink_clock = 2.5 * T
    assert blink(1) and scr._blink_clock == 0.0  # the next member starts afresh
