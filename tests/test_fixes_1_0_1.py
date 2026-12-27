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


# --- the small ones ---------------------------------------------------------

def _dungeon(party=None):
    from tests.test_dungeon_commands import make_party as dparty, make_screen

    return make_screen(party or dparty())


def test_its_dark_is_said_at_each_command_wait_with_no_torch():
    scr = _dungeon()
    scr.state.torchtime = 0
    _key(scr, pygame.K_SPACE, " ")
    assert scr.text_log.history[-1] == "IT'S DARK!"
    scr.state.torchtime = 50
    _key(scr, pygame.K_SPACE, " ")
    assert scr.text_log.history[-1] != "IT'S DARK!"


def test_a_backward_step_is_a_retreat():
    scr = _dungeon()
    scr.state.torchtime = 50
    scr.state.random_encounters_enabled = False
    evt = scr.state.move_backward()
    assert evt.message in ("Retreat", "INVALID MOVE!")
    assert scr.state.move_forward().message in ("Advance", "INVALID MOVE!")


def test_modify_order_cancelled_takes_its_turn():
    from py_exodus.screens.member_prompts import prompt_modify_order
    from py_exodus.ui.text_log import TextLog

    turns = []
    log = TextLog()
    prompt_modify_order(log, make_party((1, 1)), turn_callback=lambda: turns.append(1))
    log.handle_escape()
    assert turns == [1] and not log.is_waiting_for_input


def test_a_refused_step_on_the_surface_says_invalid_move(world, monkeypatch):
    from py_exodus.screens import overworld as overworld_module

    scr, party = world
    monkeypatch.setattr(overworld_module, "can_move_to", lambda *a, **k: False)
    moves = party.moves
    _key(scr, pygame.K_UP)
    assert scr.text_log.history[-1] == "INVALID MOVE!" and party.moves == moves + 1


def test_buying_horses_while_riding_leaves_no_spare_horse():
    from tests.test_vendor_flows import make_horse_vendor

    def riding(member):
        pass

    party = make_party((1000,))
    party.transport = Transport.HORSE
    town = TownScreen(party=party, map_id=1)
    creatures = len(town.creatures)
    town._start_vendor_shopping(make_horse_vendor(price=100), buyer=party.members[0])
    town.text_log.submit_input("y")
    assert party.transport == Transport.HORSE and len(town.creatures) == creatures
    assert "Board <-WHAT?" not in logtext(town)
    assert party.members[0].gold < 1000


def test_every_new_character_starts_with_full_mp():
    """User ruling 2026-12-20: one rule for the creator and for the parties
    autoplay forms (which started casters at 0)."""
    import random

    from py_exodus.autoplay import party_gen

    parties = [
        party_gen.generate_standard_party("1.0"),
        party_gen.generate_random_party(random.Random(3)),
        party_gen.generate_truly_random_party(random.Random(3)),
    ]
    for roster in parties:
        for c in roster:
            assert c.mp == c.compute_max_mp()
    assert any(c.mp > 0 for c in parties[0])


# --- autoplay ----------------------------------------------------------------

def test_perinian_depths_is_off_the_surface_for_the_planner():
    from py_exodus.autoplay import dungeon_knowledge, planner

    assert set(dungeon_knowledge.DUNGEONS) <= set(planner._OFF_SURFACE)
    assert 13 in planner._OFF_SURFACE and 14 in planner._OFF_SURFACE


def test_a_second_game_does_not_inherit_the_firsts_deadlines():
    from py_exodus.autoplay.controller import AutoPlayController

    ctrl = AutoPlayController()
    first, second = make_party((1, 1)), make_party((1, 1))
    ctrl._note_game(first)
    ctrl._refuge_until, ctrl._stopped_before_exodus = 9000, True
    ctrl._blocked_tiles[(3, 3)] = 9000
    ctrl._note_game(first)  # the same game: nothing is touched
    assert ctrl._refuge_until == 9000 and ctrl._stopped_before_exodus
    ctrl._note_game(second)
    assert ctrl._refuge_until == 0 and not ctrl._stopped_before_exodus
    assert ctrl._blocked_tiles == {}


# --- the C64's lines, read from its code 2026-12-20 --------------------------

def test_a_refused_dungeon_step_prints_its_word_first():
    scr = _dungeon()
    st = scr.state
    st.torchtime = 50
    st.random_encounters_enabled = False
    from py_exodus.world.map import DungeonTile

    w, h = st.dmap.width, st.dmap.height
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        st.dmap.set_tile((st.x + dx) % w, (st.y + dy) % h, st.z, DungeonTile.WALL)
    before = len(scr.text_log.history)
    _key(scr, pygame.K_UP)
    _key(scr, pygame.K_DOWN)
    assert scr.text_log.history[before:] == ["Advance", "INVALID MOVE!", "Retreat", "INVALID MOVE!"]


def test_a_letter_that_is_no_command_in_a_fight_says_so_and_keeps_the_turn(asset_mgr, pygame_setup):
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    party = make_party((1, 1))
    scr = CombatScreen(party=party, combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"),
                       creature_tile="orc", asset_mgr=asset_mgr)
    who = scr.arena.active_party_member_idx
    _key(scr, pygame.K_x, "x")
    assert scr.text_log.history[-1] == "NOT USABLE CMD!"
    assert scr.arena.active_party_member_idx == who


def test_the_idle_pass_waits_for_the_fights_opening_sound(asset_mgr, pygame_setup):
    """Played by hand: the first member's turn was passed while the
    opening warbles were still sounding (found by the user, 2026-12-20)."""
    from py_exodus.screens.combat_screen import CombatScreen
    from py_exodus.world.loader import MapLoader

    scr = CombatScreen(party=make_party((1, 1)), creature_tile="orc", asset_mgr=asset_mgr,
                       combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"))
    who = scr.arena.active_party_member_idx
    scr._await_start_sfx = True  # the warbles are playing
    for _ in range(600):  # ten seconds of frames
        scr._combat_idle(1 / 60)
    assert scr.arena.active_party_member_idx == who and scr._idle_polls == 0
    scr._await_start_sfx = False  # they have ended: the count starts now
    for _ in range(600):
        scr._combat_idle(1 / 60)
    assert scr.arena.active_party_member_idx != who or "Pass" in scr.text_log.history[-3:]


def test_the_turn_marker_shows_only_while_the_member_can_act(asset_mgr, pygame_setup):
    """User, 2026-12-20: no yellow box on a member while the monsters'
    moves (or any action) play out; it comes back with the turn."""
    from py_exodus.screens.combat_screen import EGA_YELLOW, TILE_SIZE, CombatScreen
    from py_exodus.world.loader import MapLoader

    scr = CombatScreen(party=make_party((1, 1)), creature_tile="orc", asset_mgr=asset_mgr,
                       combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"))
    scr._c64_tiles = lambda: False
    x, y = scr.arena.player_positions[scr.arena.active_party_member_idx]

    def boxed():
        surf = pygame.Surface((11 * TILE_SIZE, 11 * TILE_SIZE))
        scr._render_players(surf)
        return surf.get_at((x * TILE_SIZE, y * TILE_SIZE))[:3] == tuple(EGA_YELLOW)[:3]

    assert boxed()
    scr._anim_stage = object()  # something is playing out
    assert not boxed()
    scr._anim_stage = None
    assert boxed()


def test_a_step_onto_a_monster_is_refused_and_the_chest_lands_where_it_stood(world, monkeypatch):
    """C64 $5111-$5122 (user, 2026-12-20): the step is INVALID MOVE!, the
    turn is used, the monster attacks from its own tile."""
    scr, party = world
    fights = []
    monkeypatch.setattr(scr, "_trigger_combat", lambda name, c=None: fights.append((c["x"], c["y"])))
    scr.random_encounters_enabled = True  # the monsters take their turn
    monkeypatch.setattr(scr, "_spawn_wandering_creature", lambda: None)
    here = (party.x, party.y)
    there = (party.x, (party.y - 1) % scr.game_map.height)
    scr.creatures[:] = [{"tile": "orc", "tile_name": "orc", "x": there[0], "y": there[1]}]
    moves = party.moves
    _key(scr, pygame.K_UP)
    assert (party.x, party.y) == here and party.moves == moves + 1
    assert "INVALID MOVE!" in scr.text_log.history[-3:]
    assert fights == [there]  # it attacks from where it stands


class _SoundingAudio:
    """Sound effects on, each two seconds long: a cast is waited for."""
    enabled = True
    sfx_audible = True

    def __init__(self):
        self.played = []

    def play_sfx(self, name):
        self.played.append(name)
        return True

    def sfx_length(self, name):
        return 2.0

    def __getattr__(self, name):  # songs and the rest: nothing
        return lambda *a, **k: None


def _cast_appar_unem(scr):
    _key(scr, pygame.K_c, "c")
    scr.text_log.handle_char("3")  # the Cleric
    scr.text_log.handle_char("B")  # APPAR UNEM


def test_a_spell_off_the_battlefield_flashes_and_waits_for_its_sound(world):
    """User, 2026-12-20 (Flashriek, C64 $5885): the view is inverted under
    the cast's sound; the spell's line and the turn come when it ends, and
    no key moves the party meanwhile."""
    scr, party = world
    scr.audio = _SoundingAudio()
    here, moves = (party.x, party.y), party.moves
    before = len(scr.text_log.history)
    _cast_appar_unem(scr)
    assert scr.cast_flash.playing and scr.cast_flash.holding
    said = scr.text_log.history[before:]
    assert not any("FAILED" in line or "NOT HERE" in line for line in said)  # the line waits
    assert party.moves == moves  # and so does the turn
    _key(scr, pygame.K_UP)
    assert (party.x, party.y) == here  # keys wait
    scr.update(2.5)
    assert not scr.cast_flash.playing
    assert party.moves == moves + 1
    assert len(scr.text_log.history) > before + len(said)


def test_under_autoplay_the_flash_shows_and_nothing_waits(world, monkeypatch):
    from py_exodus.world import realtime

    scr, party = world
    scr.audio = _SoundingAudio()
    monkeypatch.setattr(realtime, "autoplay_on", lambda screen: True)
    moves = party.moves
    _cast_appar_unem(scr)
    assert scr.cast_flash.playing and not scr.cast_flash.holding
    scr._settle_letter_turn()  # as the screen does once the prompts close
    assert party.moves == moves + 1  # the turn was not held


@pytest.mark.parametrize("discovery, word", [(False, "WALKTHROUGH"), (True, "DISCOVERY")])
def test_the_panel_names_autoplays_mode_while_it_is_on(world, discovery, word):
    """User, 2026-12-20: with autoplay on, the panel says which mode plays."""
    from types import SimpleNamespace

    from py_exodus.ui.stats_panel import autoplay_mode_name

    scr, party = world
    manager = SimpleNamespace(autoplay_controller=SimpleNamespace(discovery=discovery))
    assert autoplay_mode_name(manager).upper() == word
    shots = []
    for on in (False, True):
        surface = pygame.Surface((1280, 800))
        scr.stats_panel.render(
            surface, party, rect=pygame.Rect(900, 0, 380, 800), autoplay=on, manager=manager,
        )
        shots.append(surface)
    # One more line is drawn while autoplay is on: the lines under it move.
    off = pygame.Surface((1280, 800))
    scr.stats_panel.render(off, party, rect=pygame.Rect(900, 0, 380, 800), autoplay=True, manager=None)
    assert pygame.image.tobytes(shots[1], "RGB") != pygame.image.tobytes(off, "RGB")
