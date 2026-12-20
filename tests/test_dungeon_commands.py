"""Task 10 — dungeon command surface (R/W/M/V/P), movement, torch, ladders.

Movement, K/D ladders, the V/I/P/M keys and the member commands. USER
RULING 2026-11-10: there is no dungeon Q-save (see the Q test) —
Q-save lives ONLY on the Sosaria overland.
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import pygame

from py_exodus.constants import (
    ArmorType,
    Direction,
    WeaponType,
)
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.world.dungeon import DungeonEventType, DungeonState
from py_exodus.world.map import DungeonMap, DungeonTile


@pytest.fixture(scope="module")
def pygame_setup():
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield
    pygame.quit()


def turn_meter(party: Party):
    """LairWare dungeonmech (UltimaDngn.c:183-189) runs AgeChars once per
    dungeon command and party.moves does not tick while exploring, so the
    AgeChars calls are the turn meter: it reads 99 less one per turn."""
    left = [99]
    real = party.age_chars

    def counted(*a, **k):
        left[0] -= 1
        return real(*a, **k)

    party.age_chars = counted
    return lambda: left[0]


def make_dmap() -> DungeonMap:
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    tiles = []
    for z in range(8):
        grid = []
        for y in range(16):
            row = []
            for x in range(16):
                if x == 0 or x == 15 or y == 0 or y == 15:
                    row.append(DungeonTile.WALL)
                else:
                    row.append(DungeonTile.NOTHING)
            grid.append(row)
        tiles.append(grid)
    dmap.tiles = tiles
    return dmap


def make_party() -> Party:
    p = Party(food=200, gold=100)
    c1 = Character("Hero", "M", "HUMAN", "FIGHTER", hp=100, max_hp=100, torches=5)
    c2 = Character("Mage", "F", "ELF", "WIZARD", hp=80, max_hp=80, torches=0)
    p.add_member(c1)
    p.add_member(c2)
    return p


def make_screen(party: Party | None = None, dmap: DungeonMap | None = None) -> DungeonScreen:
    return DungeonScreen(
        party=party or make_party(),
        dungeon_map=dmap or make_dmap(),
        map_id=99,
        asset_mgr=None,
        audio=MagicMock(),
    )


def press(screen: DungeonScreen, key: int) -> None:
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


# --- (a) new command keys R / W / M / V / P / Q ------------------------


def test_dungeon_r_ready_weapon(pygame_setup):
    party = make_party()
    party.members[0].weapons[WeaponType.DAGGER] = 1
    party.members[0].weapon = WeaponType.NONE
    scr = make_screen(party)

    moves_before = party.moves
    ticks = turn_meter(party)
    press(scr, pygame.K_r)
    # LairWare: one dungeonmech pass per command (UltimaDngn.c:151, 183),
    # taken once the questions are over (1.0.1: a fight the turn rolled
    # used to start under the open question).
    assert party.moves == moves_before
    assert ticks() == 99
    assert scr.text_log.is_waiting_for_input
    scr.text_log.submit_input("1")
    assert any("Ready for #" in m for m in scr.text_log.history)
    assert ticks() == 99
    scr.text_log.submit_input("B")  # B = DAGGER (2nd WeaponType entry)
    assert ticks() == 98
    assert party.members[0].weapon == WeaponType.DAGGER
    assert any(m == "DAGGER READY" for m in scr.text_log.history)  # C64 $65C0
    # No second tick after the letter (batch D fix round 1).
    assert ticks() == 98


def test_dungeon_w_wear_armor(pygame_setup):
    party = make_party()
    party.members[1].armors[ArmorType.LEATHER] = 1
    party.members[1].armor = ArmorType.NONE
    scr = make_screen(party)

    press(scr, pygame.K_w)
    scr.text_log.submit_input("2")
    assert any("Wear for #" in m for m in scr.text_log.history)
    scr.text_log.submit_input("C")  # C = LEATHER (3rd ArmorType entry)
    assert party.members[1].armor == ArmorType.LEATHER
    assert any(m == "LEATHER READY" for m in scr.text_log.history)

    # C64 $68E0: a wear of armour not owned logs "NOT OWNED!"
    scr = make_screen(party)
    press(scr, pygame.K_w)
    scr.text_log.submit_input("2")
    scr.text_log.submit_input("D")  # D = CHAIN, not owned
    assert any(m == "NOT OWNED!" for m in scr.text_log.history)


def test_dungeon_m_modify_order(pygame_setup):
    party = make_party()
    scr = make_screen(party)
    moves_before = party.moves

    press(scr, pygame.K_m)
    assert any("Modify order!" in m for m in scr.text_log.history)
    assert scr.text_log.is_waiting_for_input
    scr.text_log.submit_input("1")
    scr.text_log.submit_input("2")
    assert party.members[0].name == "Mage"
    assert party.members[1].name == "Hero"
    # LairWare M ends in dungeonmech (the turn tick runs), but the dungeon
    # never counts moves.
    assert party.moves == moves_before


def test_dungeon_v_music_toggle(pygame_setup):
    scr = make_screen()
    audio = scr.audio
    enabled_before = audio.enabled
    ticks = turn_meter(scr.party)

    press(scr, pygame.K_v)
    assert audio.enabled != enabled_before
    # V ends the turn.
    assert ticks() == 98


def test_dungeon_p_is_peer_and_takes_the_turn(pygame_setup):
    """LairWare dPeer (UltimaDngn.c:149, 440-454): P asks whose gem, and a
    key outside 1-4 ends it; like every dungeon command it ends in
    dungeonmech, so the turn passes (more in test_dungeon_peer)."""
    scr = make_screen()
    ticks = turn_meter(scr.party)

    press(scr, pygame.K_p)
    assert "GEM-" in scr.text_log.current_prompt
    assert ticks() == 99
    scr.text_log.handle_char("X")
    assert not scr.text_log.is_waiting_for_input
    assert ticks() == 98


def test_dungeon_q_is_an_unhandled_pass_key(pygame_setup, monkeypatch, tmp_path):
    """USER RULING 2026-11-10: Q-save is disabled inside dungeons (Q-save is
    allowed ONLY on the Sosaria overland), so dungeon Q has no handler and
    is treated like every other unhandled key. LairWare refuses it
    (NotDngCmd, UltimaDngn.c:149, 492-495: "NOT A DNG CMD!") and consumes
    a turn, and no save file is written."""
    monkeypatch.chdir(tmp_path)
    party = make_party()
    scr = make_screen(party)

    from py_exodus import save_system

    calls: list = []
    monkeypatch.setattr(
        save_system.SaveSystem, "save_game", staticmethod(lambda *a, **k: calls.append(a))
    )

    moves_before = party.moves
    ticks = turn_meter(party)
    press(scr, pygame.K_q)
    assert "NOT A DNG CMD!" in scr.text_log.history[-2:]
    # An unhandled key ends the turn — a turn is consumed.
    assert ticks() == 98
    assert party.moves == moves_before
    assert calls == []  # no save call from a dungeon
    assert not (tmp_path / "saves" / "party.json").exists()


# --- (b) DOWN arrow = one step backward, not a 180-degree turn ---------


def test_dungeon_down_arrow_backsteps(pygame_setup):
    scr = make_screen()
    scr.state.x, scr.state.y = 5, 5
    scr.state.dir = Direction.EAST
    moves_before = scr.party.moves
    ticks = turn_meter(scr.party)

    press(scr, pygame.K_DOWN)
    assert scr.state.x == 4
    assert scr.state.y == 5
    assert scr.state.dir == Direction.EAST
    assert ticks() == 98


def test_dungeon_down_arrow_backstep_wraps(pygame_setup):
    dmap = make_dmap()
    dmap.set_tile(15, 5, 0, DungeonTile.NOTHING)  # the wrapped target is open
    scr = make_screen(dmap=dmap)
    scr.state.x, scr.state.y = 0, 5
    scr.state.z = 0
    scr.state.dir = Direction.EAST

    press(scr, pygame.K_DOWN)
    assert scr.state.x == 15  # wrapped, not turned to WEST
    assert scr.state.dir == Direction.EAST


def test_dungeon_left_right_change_facing_without_turn_tick(pygame_setup):
    scr = make_screen()
    scr.state.dir = Direction.NORTH
    moves_before = scr.party.moves

    press(scr, pygame.K_LEFT)
    assert scr.state.dir == Direction.WEST
    # LEFT/RIGHT only rotate the camera: facing changes never consume a
    # turn.
    assert scr.party.moves == moves_before


# --- (c) torch is a boolean toggle, not a rounds/dim model --------------


def test_dungeon_torch_toggle_consumption(pygame_setup):
    party = make_party()
    scr = make_screen(party)
    scr.state.x, scr.state.y = 5, 5
    scr.state.z = 0
    ticks = turn_meter(party)

    # LairWare Ignite asks whose torch (UltimaMain.c:1962-1973).
    press(scr, pygame.K_i)
    scr.text_log.submit_input("1")
    assert scr.state.is_torch_on is True
    assert party.members[0].torches == 4  # one torch consumed
    assert not hasattr(scr.state, "torch_rounds")
    assert ticks() == 98  # Ignite ends in dungeonmech

    # A second I lights a fresh torch; it never puts one out.
    press(scr, pygame.K_i)
    scr.text_log.submit_input("1")
    assert scr.state.is_torch_on is True
    assert party.members[0].torches == 3
    assert ticks() == 97

    party.members[0].torches = 0
    scr.state.is_torch_on = False
    press(scr, pygame.K_i)
    scr.text_log.submit_input("1")
    assert scr.state.is_torch_on is False
    assert any("NONE LEFT!" in m for m in scr.text_log.history)




def test_dungeon_wind_trap_extinguishes_boolean(pygame_setup):
    dmap = make_dmap()
    dmap.set_tile(5, 4, 0, DungeonTile.WIND_TRAP)
    party = make_party()
    state = DungeonState(dmap, start_x=5, start_y=5, start_z=0, start_dir=Direction.NORTH, party=party)
    state.is_torch_on = True

    state.move_forward()
    ev = state.take_fixture()  # dungeonmech after the step (LW D-12)
    assert ev.type == DungeonEventType.WIND_TRAP
    assert state.is_torch_on is False
    assert not hasattr(state, "torch_rounds")


# --- Task 24: GBC torch durations through the screen pipeline -----------
# USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): finite torch durations
# (GBC dungfun2.c:852-853,962,1128,1168-1191; dungfunc.c:719-734).


def test_dungeon_ignite_screen_pipeline_pins_counter(pygame_setup):
    """GBC dungfun2.c:1168-1191 — the I handler burns one torch and loads
    torchtime 255; the ignite turn is itself consumed, so the
    keypress completes with the counter one lower (dungfunc.c:719-734 runs
    under every consumed turn)."""
    scr = make_screen()
    scr.state.x, scr.state.y = 5, 5
    scr.state.z = 0
    scr.party.members[0].torches = 5

    press(scr, pygame.K_i)
    scr.text_log.submit_input("1")  # LairWare Ignite: whose torch?
    assert scr.party.members[0].torches == 4
    assert scr.state.torchtime == 254
    assert scr.state.is_torch_on is True


def test_dungeon_dark_view_after_last_round(pygame_setup):
    """At torchtime 0 the screen's lighting read (dungeon_screen.py:558)
    goes dark; the render path consumes the same state without breaking."""
    scr = make_screen()
    scr.state.torchtime = 1
    assert scr.state.is_torch_on is True
    scr._consume_turn()
    assert scr.state.torchtime == 0
    scr.render(pygame.Surface((320, 200)))
    assert scr.state.is_torch_on is False


# --- refused and unhandled keys consume a turn -------------------------


def test_dungeon_unhandled_keys_pass_and_consume_turn(pygame_setup):
    party = make_party()
    scr = make_screen(party)
    ticks = turn_meter(party)

    # U and T are NotDngCmd in LairWare (UltimaDngn.c:153-154, 492-495).
    press(scr, pygame.K_u)
    # No torch burns: IT'S DARK! follows at the next command wait (1.0.1).
    assert scr.text_log.history[-2:] == ["NOT A DNG CMD!", "IT'S DARK!"]
    assert ticks() == 98

    press(scr, pygame.K_t)
    assert ticks() == 97

    press(scr, pygame.K_SPACE)
    assert ticks() == 96


# USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): ladders consume a turn
# (GBC ult3.c:1388-1429; LW free-action ladders disagree, no LW+NES
# agreement — GBC retained). A climb runs the same turn tick a normal
# move runs, so it is metered by the AgeChars call count (the
# party.moves move counter does not tick while exploring a dungeon).
def test_dungeon_ladders_consume_turns(pygame_setup):
    party = make_party()
    scr = make_screen(party)
    scr.dungeon_map.set_tile(scr.state.x, scr.state.y, scr.state.z, DungeonTile.LADDER_DOWN)
    ticks = turn_meter(party)

    press(scr, pygame.K_d)
    assert scr.state.z == 1
    assert any(m == "Descend" for m in scr.text_log.history)
    assert ticks() == 98

    scr.dungeon_map.set_tile(scr.state.x, scr.state.y, scr.state.z, DungeonTile.LADDER_UP)
    press(scr, pygame.K_k)
    assert scr.state.z == 0
    assert ticks() == 97


# --- (e) ladder bounds clamp ---------


def test_deepest_ladder_down_clamps_at_dungeon_levels():
    dmap = make_dmap()  # levels == 8
    dmap.set_tile(5, 5, 7, DungeonTile.LADDER_DOWN)
    state = DungeonState(dmap, start_x=5, start_y=5, start_z=7)

    ev = state.klimb_down()
    # No ninth level: the descent from level 8 is refused (D-02 guard).
    assert ev.type == DungeonEventType.BLOCKED
    assert state.z == 7


def test_ladder_up_at_surface_exits():
    dmap = make_dmap()
    dmap.set_tile(5, 5, 0, DungeonTile.LADDER_UP)
    state = DungeonState(dmap, start_x=5, start_y=5, start_z=0)

    ev = state.klimb_up()
    assert ev.type == DungeonEventType.EXIT_DUNGEON
    assert state.z == 0


def test_town_r_w_m_use_shared_member_flow(pygame_setup, asset_mgr):
    """In town R/W route to the shared member flow (one turn at the letter)
    and M to the shared order flow (one turn after the second digit). Town
    must not keep its own zero-turn forks."""
    from py_exodus.screens.town import TownScreen

    party = make_party()
    party.members[0].weapons[WeaponType.DAGGER] = 1
    party.members[0].armors[ArmorType.LEATHER] = 1
    town = TownScreen(party=party, map_id=1, asset_mgr=asset_mgr)
    moves = party.moves

    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    town.text_log.submit_input("1")
    town.text_log.submit_input("B")  # B = DAGGER
    assert party.members[0].weapon == WeaponType.DAGGER
    assert any(m.endswith(" READY") for m in town.text_log.history)
    # The turn passes once, at the weapon letter.
    assert party.moves == moves + 1

    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w))
    town.text_log.submit_input("1")
    town.text_log.submit_input("C")  # C = LEATHER
    assert party.members[0].armor == ArmorType.LEATHER
    assert party.moves == moves + 2

    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    assert any("Modify order!" in m for m in town.text_log.history)  # C64 $603D
    town.text_log.submit_input("1")
    town.text_log.submit_input("2")
    assert party.members[0].name == "Mage"
    assert party.moves == moves + 3  # the order exchange takes a turn


# --- overworld / town save restrictions and unhandled keys -------------


def test_overworld_save_allowed_only_on_sosaria(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus import save_system

    calls: list = []
    monkeypatch.setattr(
        save_system.SaveSystem, "save_game", staticmethod(lambda *a, **k: calls.append(a))
    )

    sosaria = OverworldScreen(party=make_party(), map_id=0, asset_mgr=asset_mgr)
    sosaria.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    assert any("Quit & save..." in m for m in sosaria.text_log.history)
    assert calls  # save happened

    ambrosia = OverworldScreen(party=make_party(), map_id=13, asset_mgr=asset_mgr)
    ambrosia.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    assert any("ONLY ON SURFACE!" in m for m in ambrosia.text_log.history)
    assert len(calls) == 1  # no save outside Sosaria


def test_town_save_always_refused(pygame_setup, asset_mgr):
    from py_exodus.screens.town import TownScreen

    town = TownScreen(party=make_party(), map_id=1, asset_mgr=asset_mgr)
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    assert any("ONLY ON SURFACE!" in m for m in town.text_log.history)


def test_overworld_b_x_e_f_fall_through_ticks(pygame_setup, asset_mgr):
    """B and X consume a turn on every press, E consumes a turn only when no
    portal is on the tile, and F off-ship ends the turn silently with no
    invented message."""
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.constants import Transport

    ow = OverworldScreen(party=make_party(), map_id=0, asset_mgr=asset_mgr)
    party = ow.party
    moves = party.moves

    # F not on a ship: silent turn
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f))
    assert not any("Only frigates" in m for m in ow.text_log.history)
    assert party.moves == moves + 1

    # X on foot: silent, but the turn still ticks
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    assert not any("Already on foot" in m for m in ow.text_log.history)
    assert party.moves == moves + 2

    # B with nothing to board: "Board <-WHAT?" + tail turn
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert any(m == "Board <-WHAT?" for m in ow.text_log.history)
    assert party.moves == moves + 3

    # B already mounted: "Board <-WHAT?" + tail turn
    party.transport = Transport.HORSE
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert any("Board <-WHAT?" in m for m in ow.text_log.history)
    assert party.moves == moves + 4
    party.transport = Transport.FOOT

    # E with a portal: early return, no turn consumed;
    # a command that leads into a new map is given no turn on the old one.
    # (Until Q28 the 500 seeded wanderers made this pass by a chance fight
    # with a same-map portal; a town portal pins it.)
    from py_exodus.entities.defs import PortalDef
    ow.game_map.portals.append(PortalDef(x=party.x, y=party.y, dest_map_id=1, start_x=1, start_y=32))
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert party.moves == moves + 4
    assert ow.next_screen is not None

    # E with no portal: silent tail turn
    ow.game_map.portals.clear()
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert party.moves == moves + 5


def test_overworld_d_i_k_are_unhandled_consumes_turn(pygame_setup, asset_mgr):
    from py_exodus.screens.overworld import OverworldScreen

    ow = OverworldScreen(party=make_party(), map_id=0, asset_mgr=asset_mgr)
    party = ow.party
    moves = party.moves

    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_i))
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert ow.text_log.history[-3:] == [] or not any(
        ("Descend:" in m or "Klimb:" in m or "Torch ignited" in m) for m in ow.text_log.history
    )
    assert party.moves == moves + 3
    assert party.members[0].torches == 5  # I no longer invents a torch burn


def test_dungeon_g_c_s_press_consumes_turn(pygame_setup):
    scr = make_screen()
    ticks = turn_meter(scr.party)
    press(scr, pygame.K_s)
    # S is not a dungeon command (LairWare NotDngCmd, UltimaDngn.c:152):
    # no prompt, and dungeonmech takes the turn at once.
    assert not scr.text_log.is_waiting_for_input
    assert ticks() == 98
    ticks = turn_meter(scr.party)
    press(scr, pygame.K_c)
    # C's turn waits for its questions (1.0.1); cancelled, it is still taken.
    assert scr.text_log.is_waiting_for_input and ticks() == 99
    press(scr, pygame.K_ESCAPE)
    assert not scr.text_log.is_waiting_for_input and ticks() == 98
