"""The C64 original's 8x8 font in the message panel (--font c64).

assets/data/c64_font.json is the C64 release's character set ($B400, 96
glyphs), extracted to text by scripts/extract_c64_font.py. Only the panel
under the map uses it; py-exodus's own fonts stay the default and keep the
party panel, Ztats, menus and title.
"""
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame
import pytest

from py_exodus.__main__ import main, parse_args
from py_exodus.assets import DEFAULT_UI_FONT, UI_FONTS, AssetManager, font_listing
from py_exodus.constants import Profession, Race
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.ui.pixel_font import C64_GLYPHS, c64_font, c64_glyph_rows
from py_exodus.ui.text_log import TextLog
from py_exodus.world.loader import MapLoader

from tests.test_message_panel import LONGEST

pygame.init()

#: The windows the panel is checked at: the map pane is 176 px a side at
#: the window's scale, the panel the strip under it.
WINDOWS = [(640, 480), (960, 720), (1280, 960)]

#: A shop question longer than the panel's 32 columns.
SHOP_PROMPT = "Art thou here to Buy or Sell? (b or s)"


def _panel(w, h):
    pane = 176 * w // 320
    return pygame.Rect(0, pane, pane, h - pane)


# --- the glyph data ---------------------------------------------------------------


def test_the_font_has_96_glyphs_of_8_by_8():
    rows = c64_glyph_rows()
    assert len(rows) == C64_GLYPHS == 96
    for glyph in rows:
        assert len(glyph) == 8
        assert all(len(r) == 8 and set(r) <= {"#", "."} for r in glyph)
    assert rows[0x20] == ["." * 8] * 8  # space
    assert rows[0x40] == ["#" * 8] * 8  # the solid block
    assert rows[0x41] == [  # A
        "........", "..###...", ".##.##..", ".##.##..",
        ".##.##..", ".#####..", ".##.##..", ".##.##..",
    ]


def test_the_face_covers_what_the_port_prints():
    face = c64_font()
    assert face.height == 8 and face.spacing == 0
    printable = "".join(chr(c) for c in range(0x20, 0x7F) if chr(c) not in "@`{|}~")
    assert face.missing(printable) == set()
    assert face.missing("—–·…→›×▲") == set()
    # Every character is one 8-pixel column, as on the C64.
    assert face.width("EXODUS") == 48
    assert face.width("Ready for # - 1") == 8 * len("Ready for # - 1")


def test_lower_case_is_drawn_in_capitals_as_the_c64_prints():
    face = c64_font()
    assert face.ink("welcome friend!") == face.ink("WELCOME FRIEND!")
    # The brackets the port prints, not the C64's arrows at those codes.
    assert face.ink("[X]") == face.ink("(X)")


# --- --font -----------------------------------------------------------------------


def test_font_option_parses_like_dungeon():
    assert parse_args([]).font is None
    assert parse_args(["--font", "c64"]).font == "c64"
    assert parse_args(["--font", "list"]).font == "list"


def test_font_list_prints_the_fonts(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--font", "list"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == "Fonts: barlow [default], c64"
    assert font_listing() == "barlow [default], c64"
    assert set(UI_FONTS) == {"barlow", "c64"}


def test_an_unknown_font_is_refused(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--font", "comic"])
    assert exc.value.code == 2
    assert "Unknown font: comic" in capsys.readouterr().out


def test_ours_is_the_default():
    assert DEFAULT_UI_FONT == "barlow"
    assert AssetManager().ui_font == "barlow"
    assert AssetManager(font="C64").ui_font == "c64"
    assert AssetManager(font="bogus").ui_font == "barlow"
    assert not TextLog().c64


def _party():
    p = Party(food=200, gold=100)
    p.add_member(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100))
    return p


def _assets(font):
    am = AssetManager(assets_dir="assets", font=font)
    am.load_tiles()
    am.load_definitions()
    return am


def _screens(font):
    am = _assets(font)
    party = _party()
    yield OverworldScreen(party=party, asset_mgr=am, random_encounters=False)
    yield TownScreen(party=party, map_id=1, asset_mgr=am)
    yield DungeonScreen(party=party, map_id=18, asset_mgr=am, start_x=1, start_y=1, start_z=0)
    c_map = MapLoader(am).load_conflict_map("cnflct_g.json")
    yield CombatScreen(party=party, combat_map=c_map, asset_mgr=am, monster_count=1)


def test_the_map_and_combat_screens_log_takes_the_font():
    """The panel's TextLog follows --font; py-exodus's fonts by default."""
    assert [s.text_log.c64 for s in _screens("c64")] == [True] * 4
    assert [s.text_log.c64 for s in _screens(None)] == [False] * 4


# --- the panel in c64 mode ----------------------------------------------------------


SENTINEL = (1, 2, 3)


def _untouched(surface, rect):
    """Whether every pixel of ``rect`` on ``surface`` is still SENTINEL."""
    sub = surface.subsurface(rect)
    hits = pygame.mask.from_threshold(sub, SENTINEL, (1, 1, 1, 255)).count()
    return hits == rect.width * rect.height


def _drawn(log, size):
    w, h = size
    surf = pygame.Surface(size)
    surf.fill(SENTINEL)
    panel = _panel(w, h)
    log.render(surf, rect=panel)
    return surf, panel


@pytest.mark.parametrize("size", WINDOWS, ids=lambda s: f"{s[0]}x{s[1]}")
@pytest.mark.parametrize("name", sorted(LONGEST))
def test_the_longest_messages_fit_in_c64(size, name):
    log = TextLog(wrap_width=64, face="c64")
    for msg in LONGEST[name]:
        log.add_message(msg)
    surf, panel = _drawn(log, size)
    assert len(log.history) <= log.visible_rows - 1, (name, log.history)
    assert log.visible_line_texts() == log.history
    assert all(len(ln) <= TextLog.C64_COLS for ln in log.history)
    scale = TextLog.c64_scale(panel.width)
    assert all(c64_font().width(ln) * scale <= panel.width - 8 for ln in log.history)
    # Nothing is drawn right of or above the panel.
    assert _untouched(surf, pygame.Rect(panel.right, 0, size[0] - panel.right, size[1]))
    assert _untouched(surf, pygame.Rect(0, 0, panel.right, panel.top))


@pytest.mark.parametrize("size", WINDOWS, ids=lambda s: f"{s[0]}x{s[1]}")
def test_a_long_prompt_wraps_inside_the_panel(size):
    log = TextLog(wrap_width=64, face="c64")
    for i in range(20):
        log.add_message(f"LINE {i}")
    log.prompt(SHOP_PROMPT, callback=lambda _v: None)
    surf, panel = _drawn(log, size)
    assert log.prompt_rows == 3  # sixteen columns
    assert log.visible_line_texts(log.visible_rows - 3)[-1] == "LINE 19"
    assert _untouched(surf, pygame.Rect(panel.right, 0, size[0] - panel.right, size[1]))


def test_the_c64_panel_keeps_the_rows_of_ours():
    """At 960x720 the 8x8 font at scale 2 gives ten rows (ours: eight)."""
    log = TextLog(wrap_width=64, face="c64")
    log.render(pygame.Surface((960, 720)), rect=_panel(960, 720))
    assert TextLog.c64_scale(528) == 2
    assert log.visible_rows == 10 >= TextLog.TALL_ROWS


def test_a_long_word_is_cut_at_the_columns():
    log = TextLog(wrap_width=64, face="c64")
    log.add_message("X" * 40)
    assert log.history == ["X" * 16, "X" * 16, "X" * 8]


def test_c64_flag_sets_every_c64_option():
    """--c64 is short for the five C64 options (user 2026-12-02); one given
    by name as well keeps its own value."""
    from py_exodus.__main__ import parse_args

    a = parse_args(["--c64"])
    assert (a.tiles, a.music, a.dungeon, a.vignettes, a.font) == ("c64", "sid", "c64", "c64", "c64")
    a = parse_args(["--c64", "--tiles", "ega", "--music", "midi"])
    assert (a.tiles, a.music, a.dungeon) == ("ega", "midi", "c64")
    a = parse_args([])
    assert (a.tiles, a.music, a.dungeon, a.vignettes, a.font) == (None,) * 5
