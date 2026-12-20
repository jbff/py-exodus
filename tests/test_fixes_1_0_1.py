"""Bugs found by the whole-game review before 1.0.1 (2026-12-19)."""
import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.autoplay import batch
from py_exodus.constants import Status, Transport
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import MODIFIER_KEYS, StateMachine
from tests.test_vendor_flows import _drive, logtext, make_food_vendor, make_party


def _key(target, k, unicode=""):
    target.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=unicode))


@pytest.fixture
def world():
    pygame.init()
    random.seed(3)
    party = batch.build_party()
    return OverworldScreen(party=party, asset_mgr=batch._assets(), random_encounters=False), party


@pytest.mark.parametrize("k", sorted(MODIFIER_KEYS))
def test_a_modifier_key_alone_passes_no_turn(world, k):
    scr, party = world
    sm = StateMachine(asset_mgr=None, audio=None)
    sm.set_screen(scr)
    moves = party.moves
    _key(sm, k)
    assert party.moves == moves
    _key(sm, pygame.K_SPACE, " ")
    assert party.moves == moves + 1


@pytest.mark.parametrize("digit", ["\u00b2", "\u00b3", "\u0663"])
def test_a_digit_that_is_no_ascii_digit_is_no_such_player(digit):
    town = TownScreen(party=make_party(), map_id=1)
    _key(town, pygame.K_t, "t")
    assert town.text_log.is_waiting_for_input
    town.text_log.handle_char(digit)
    assert "NO SUCH PLAYER!" in logtext(town)


def test_the_oracle_ignores_a_digit_that_is_no_ascii_digit():
    from tests.test_vendor_flows import make_oracle_vendor

    town, member = _drive(make_oracle_vendor(), ["\u00b2"], gold=900)
    assert member.gold == 900 and town.text_log.is_waiting_for_input


def test_the_grocer_asks_a_typed_number_again_after_not_enough_room():
    town, member = _drive(make_food_vendor(price=1, quant=1), [], gold=9999, setup=lambda m: setattr(m, "food", 500))
    log = town.text_log
    for ch in "9999":
        log.handle_char(ch)
    assert log.is_waiting_for_input and member.food == 500  # typed: waits for RETURN
    log.handle_enter()
    assert "Not enough room!" in logtext(town) and log.prompt_tag == "shop:full"
    for ch in "9000":
        log.handle_char(ch)
    assert member.food == 500  # one key is not the order
    log.handle_enter()
    assert member.food == 9500 and member.gold == 999


def test_the_trip_back_from_ambrosia_takes_a_turn(world):
    scr, party = world
    party.x, party.y = 47, 17
    party.transport = Transport.SHIP
    scr._check_whirlpool_engulf()
    while scr.text_log.is_waiting_for_input:
        scr.text_log.handle_char(" ")
    assert scr.map_id == 13
    party.transport = Transport.SHIP
    party.x, party.y = 32, 57
    scr.heading = None
    moves, finish_alls = party.moves, scr._finish_all_count
    for _ in range(2):  # the first press may only turn the ship
        if scr.map_id == 13:
            _key(scr, pygame.K_DOWN)
    assert scr.map_id == 0 and (party.x, party.y) == (47, 17)
    assert party.moves > moves and scr._finish_all_count > finish_alls


def test_no_monster_starts_a_fight_once_the_party_is_dead(world):
    scr, party = world
    scr.creatures = [{"name": "Orc", "tile_name": "orc", "tile": "orc", "x": party.x + 1, "y": party.y}]
    fights = []
    scr._trigger_combat = lambda *a, **k: fights.append(a)
    for m in party.members:
        m.hp, m.status = 0, Status.DEAD
    scr._update_creatures()
    assert not fights and len(scr.creatures) == 1


def test_q_writes_the_roster_with_the_party(world, tmp_path, monkeypatch):
    from py_exodus.save_system import SaveSystem

    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    scr, party = world
    for slot, m in enumerate(party.members, 1):
        m.character.roster_slot = slot
    party.members[0].gold = 4321
    scr._save_game()
    assert "Quit & save..." in " ".join(scr.text_log.history)
    roster = SaveSystem.load_roster(tmp_path / "roster.json")
    assert [c.gold for c in roster if c.roster_slot == 1] == [4321]
