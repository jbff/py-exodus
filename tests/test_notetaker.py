"""The notebook in every game (user 2026-12-15): kept while the player plays
by hand and while walkthrough autoplay plays, without changing either."""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import gzip
import json
from types import SimpleNamespace

import pygame
import pytest

from py_exodus.autoplay import batch, discovery
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.notetaker import NoteTaker
from py_exodus.entities.party import Party
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.ui import notebook
from py_exodus.world.dungeon import FOUNTAIN_TILES
from py_exodus.world.loader import load_map


@pytest.fixture(scope="module")
def am():
    pygame.init()
    yield batch._assets()


@pytest.fixture(autouse=True)
def _no_user_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _key(sm, key, ch=""):
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=ch))


def test_a_game_by_hand_notes_places_and_clues_with_pop_ups(am):
    party = batch.build_party()
    screen = OverworldScreen(party=party, asset_mgr=am)
    notes = NoteTaker()
    notes.watch(screen)
    nb = party.discovery
    assert {1, 3} <= set(nb["places"])
    assert any(t[0] == "A place found" for t in party.discovery_toasts)
    screen.text_log.add_message("<DIG> ON ISLES")
    before = list(screen.text_log.history)
    notes.watch(screen)
    assert nb["heard"] and nb["facts"]
    n = len(party.discovery_toasts)
    assert list(screen.text_log.history) == before  # the message window is left alone
    notes.watch(screen)
    assert len(party.discovery_toasts) == n  # said once
    assert discovery.notebook(party) is None  # and no autoplay decides by it


def test_f5_opens_the_notebook_in_any_game(am):
    party = batch.build_party()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    _key(sm, pygame.K_F5)
    assert isinstance(sm.current_screen, notebook.NotebookScreen)
    sm.render(pygame.Surface((960, 600)))


def test_walkthrough_autoplay_notes_without_pop_ups(am):
    party = batch.build_party()
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    ctrl = AutoPlayController(enabled=True)
    ctrl.notes = NoteTaker()
    ctrl.step(sm)
    assert {1, 3} <= set(party.discovery["places"])
    assert not party.__dict__.get("discovery_toasts")
    # Autoplay off: the next entry pops up again, with no backlog before it.
    sm.current_screen.text_log.add_message("<DIG> ON ISLES")
    ctrl.notes.watch(sm.current_screen)
    assert party.discovery_toasts
    assert all(t[0] != "A place found" for t in party.discovery_toasts)


def test_walkthrough_plays_the_same_with_the_note_taker(tmp_path, monkeypatch):
    def play(name):
        res = batch.run_seed(5, tmp_path / name, max_steps=4000)
        rows = [json.loads(line) for line in gzip.open(tmp_path / name / "trace_5.jsonl.gz", "rt")]
        return res["outcome"], res["lv"], res["gold"], rows[1:]  # all but the start row (its time)

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    plain = play("a")
    taker = NoteTaker()
    monkeypatch.setattr(AutoPlayController, "notes", taker)
    assert len(plain[3]) > 1000
    assert play("b") == plain
    assert taker._hist is not None  # it did watch


@pytest.mark.parametrize("z", (4, 5))
def test_a_writing_that_says_not_to_drink_is_noted_by_its_level(am, z):
    party = batch.build_party()
    snake = load_map(19, am)
    screen = DungeonScreen(party=party, dungeon_map=snake, asset_mgr=am, map_id=19)
    screen.state.z = z
    notes = NoteTaker()
    screen.text_log.add_message("MISTY WRITING:\n" + snake.level_texts[z])
    notes.watch(screen)
    screen.state.z = 6
    screen.text_log.add_message("NORTH")
    notes.watch(screen)  # the old line is no word of this level
    assert party.discovery["warned"] == [[19, z]]
    blocks = dict(notebook.dungeon_blocks(party.discovery))
    assert ("fact", "Poisoned fountains: a writing says don't drink", f"(level {z + 1})") in blocks["Snake Dungeon"]


def test_a_fountain_drunk_from_by_hand_is_learned(am):
    party = batch.build_party()
    dmap = load_map(15, am)
    spot = next(
        (x, y, z) for z in range(8) for y in range(16) for x in range(16)
        if dmap.get_tile(x, y, z) in FOUNTAIN_TILES
    )
    screen = DungeonScreen(party=party, dungeon_map=dmap, asset_mgr=am, map_id=15)
    screen.state.x, screen.state.y, screen.state.z = spot
    notes = NoteTaker()
    notes.watch(screen)
    assert not party.discovery.get("dlearned", {}).get("15")  # seen, not yet tasted
    screen._ask_fountain()
    screen.text_log.handle_char("1")
    notes.watch(screen)
    learned = party.discovery["dlearned"]["15"]
    assert learned[",".join(map(str, spot))] == dmap.get_tile(*spot).name
    assert any(t[0] == "Learned" for t in party.discovery_toasts)
    screen.state.sprung.append((2, 3, 1))
    screen.state.gremlins_met.append((4, 3, 1))
    notes.watch(screen)
    blocks = dict(notebook.dungeon_blocks(party.discovery))
    assert ("fact", "Traps: level 2 [2,3]", "") in blocks["Dardin's Pit"]
    assert ("fact", "Gremlins: level 2 [4,3]", "") in blocks["Dardin's Pit"]
    screen.gem_view_active = True
    notes.watch(screen)
    assert [15, spot[2]] in party.discovery["peered"]


def test_pub_lines_bought_out_of_order_leave_none_out_for_discovery(am):
    from py_exodus.screens.vendor_dialog import OracleVendorDialog

    party = batch.build_party()
    screen = OverworldScreen(party=party, asset_mgr=am)
    party.members[0].gold = 900
    items = [SimpleNamespace(item_type="ORACLEINFO", price=100 * k, description=f"line {k}") for k in range(1, 10)]
    notes = NoteTaker()
    for k, unbroken in ((3, 0), (1, 1), (2, 3)):
        d = OracleVendorDialog(
            SimpleNamespace(vendor_type="ORACLEINFO", items=items), party.members[0], screen.text_log, screen=screen)
        d.init()
        d.set_response(str(k))
        notes.watch(screen)
        assert party.discovery["oracle"] == unbroken
    assert discovery.lines_bought(party.discovery, "oracle") == 3


def test_towns_read_visited_and_the_notebook_is_saved():
    party = batch.build_party()
    nb = discovery.ensure_notebook(party)
    discovery.know_place(nb, 4)
    discovery.visit(nb, 3)
    assert dict(notebook.place_lines(nb)) == {"Yew": "not yet visited", "Britain": "visited"}
    again = Party.from_dict(json.loads(json.dumps(party.to_dict())))
    assert again.discovery == nb


def test_the_game_loop_keeps_the_notebook():
    from py_exodus.__main__ import GameApp

    app = GameApp(headless=True, sound_enabled=False)
    party = batch.build_party()
    app.state_machine.set_screen(OverworldScreen(party=party, asset_mgr=app.asset_mgr))
    app._run_loop(max_frames=2)
    assert {1, 3} <= set(party.discovery["places"])
