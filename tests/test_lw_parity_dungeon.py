"""LairWare parity, batch D (dungeons): pins LairWare dungeon rules.

Each test pins one rule from the LairWare Mac port (refs/ultima3/Sources),
the rules authority; the docstring quotes the File.c:line it ports. Ledger:
docs/superpowers/plans/lw-parity-ledger.md, table "D - Dungeon".
"""
from __future__ import annotations

import random

import pytest

from py_exodus.constants import Direction, Profession, Race, Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.world.dungeon import DungeonEventType, DungeonState
from py_exodus.world.map import DungeonMap, DungeonTile


def _party(*members: Character) -> Party:
    p = Party(food=200, gold=0)
    for m in members or (
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=500, max_hp=500, torches=5),
        Character("Mage", "F", Race.ELF, Profession.WIZARD, hp=400, max_hp=400, torches=0),
    ):
        p.add_member(m)
    return p


def _dmap(fill: DungeonTile = DungeonTile.NOTHING) -> DungeonMap:
    dmap = DungeonMap(id=98, name="Test", width=16, height=16, levels=8)
    dmap.tiles = [[[fill for _x in range(16)] for _y in range(16)] for _z in range(8)]
    return dmap


class SeqRNG(random.Random):
    """randint answers from a script (LairWare RandNum(a, b) is inclusive)."""

    def __init__(self, ints):
        super().__init__(0)
        self.ints = list(ints)
        self.calls: list[tuple[int, int]] = []

    def randint(self, a, b):
        self.calls.append((a, b))
        return self.ints.pop(0)


# --- D-02 RelocateDungeon, DownLevel --------------------------------------


def test_relocatedungeon_rolls_0_to_15_until_an_empty_tile():
    """UltimaSpellCombat.c:576-586:
        value = -1;
        while (value != 0) {
            xs = RandNum(0, 16);
            ys = RandNum(0, 16);
            value = GetXYDng(xs, ys);
        }
    GetXYDng (758-768) wraps 16 to 0. The C64 rolls 0 to 15, each as likely
    ($56AB-$56BC; user ruling 2026-12-28)."""
    dmap = _dmap(DungeonTile.WALL)
    dmap.set_tile(0, 3, 1, DungeonTile.NOTHING)
    # 40 misses (more than the port's 32 tries), then x=0, y=3.
    rng = SeqRNG([5, 5] * 40 + [0, 3])
    state = DungeonState(dmap, start_x=1, start_y=1, start_z=0, party=_party(), rng=rng)
    state.spell_down()
    assert (state.x, state.y, state.z) == (0, 3, 1)
    assert set(rng.calls) == {(0, 15)}


def test_downlevel_spell_down_never_steps_past_the_last_level():
    """UltimaSpellCombat.c:594-597: `if (dungeonLevel > 6) { Failed(); return; }`.
    The port's spell_down stepped z to 8, a level that does not exist."""
    state = DungeonState(_dmap(), start_x=3, start_y=3, start_z=7, party=_party())
    evt = state.spell_down()
    assert state.z == 7
    assert (state.x, state.y) == (3, 3)
    assert evt.success is False


# --- D-05 dungeonmech encounters --------------------------------------------


@pytest.mark.parametrize(
    "roll, fights", [(127, False), (128, True), (132, True), (133, False), (255, False)]
)
def test_dungeonmech_encounter_roll_on_an_empty_tile(roll, fights):
    """C64 $8DF4-$8E13 (user rulings 2026-12-04 and 2026-12-08): on an empty
    tile rand(130 + level) >= 128 fights, and the C64's rand(N) is a random
    byte modulo N, so only the bytes 128..129 + level pass: a fight comes
    (2 + level) times in 256 per command, level 0..7 (here level 3: bytes
    128-132; 133 wraps to 0). LairWare's ``RandNum(0, 0x82 + dungeonLevel)``
    (UltimaDngn.c:196-200) was (3 + level) in (131 + level)."""
    rng = SeqRNG([roll, 0])
    state = DungeonState(_dmap(), start_x=4, start_y=4, start_z=3, party=_party(), rng=rng)
    evt = state._tick_turn()
    assert rng.calls[0] == (0, 255)
    assert (evt is not None and evt.type == DungeonEventType.COMBAT) is fights


@pytest.mark.parametrize(
    "z, roll, tile",
    [(0, 0, "orc"), (0, 1, "skeleton"), (3, 4, "pincher"), (7, 6, "balron"), (7, 8, "balron")],
)
def test_dungeonmech_monster_by_level(z, roll, tile):
    """C64 $8DF4-$8E13 (user ruling 2026-12-04): the monster is
    min(rand(0..level + 1), 6) into Orc, Skeleton, Giant, Daemon, Pincher,
    Dragon, Balron (Tiles.plist 24-30), so level 1 (z=0) brings only Orcs
    and Skeletons. LairWare's ``RandNum(0, dungeonLevel + 2)``
    (UltimaDngn.c:201-205) went one higher. No Thief comes in a dungeon."""
    rng = SeqRNG([128, roll])
    state = DungeonState(_dmap(), start_x=4, start_y=4, start_z=z, party=_party(), rng=rng)
    evt = state._tick_turn()
    assert rng.calls[1] == (0, 255)
    assert evt.creature.tile == tile


def test_dungeonmech_chest_is_left_before_the_fight():
    """UltimaDngn.c:206-207: `PutXYDng(0x40, xpos, ypos); Combat();` the
    chest goes on the party's tile before the fight, whatever its end. The
    port dropped one only after a won fight with a monster that carries one."""
    rng = SeqRNG([128, 0])
    dmap = _dmap()
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=_party(), rng=rng)
    state._tick_turn()
    assert dmap.get_tile(4, 4, 0) == DungeonTile.CHEST


@pytest.mark.parametrize(
    "tile", [DungeonTile.CHEST, DungeonTile.LADDER_UP, DungeonTile.MARK, DungeonTile.FOUNTAIN_HEAL]
)
def test_dungeonmech_no_fight_on_a_tile_that_holds_something(tile):
    """UltimaDngn.c:196-198: `value = GetXYDng(xs, ys); if (value != 0)
    goto dngnotcombat;` only an empty tile rolls for a fight."""
    rng = SeqRNG([128, 0])
    dmap = _dmap()
    dmap.set_tile(4, 4, 0, tile)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=_party(), rng=rng)
    assert state._tick_turn() is None
    assert rng.calls == []


def test_dungeonmech_pit_tile_does_not_roll_a_fight_the_same_turn():
    """UltimaDngn.c:196-198, 285-294: the pass that finds the trap (value 4)
    clears it and springs it; it does not also roll for a fight."""
    rng = SeqRNG([128] * 20)  # 128 would pass the encounter roll
    dmap = _dmap()
    dmap.set_tile(4, 3, 0, DungeonTile.PIT_TRAP)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=_party(), rng=rng)
    evt = state.move_forward()
    assert evt.type == DungeonEventType.PIT_TRAP
    assert dmap.get_tile(4, 3, 0) != DungeonTile.CHEST  # no fight was rolled


# --- D-03 every dungeon command ends in dungeonmech --------------------------


@pytest.mark.parametrize("turn", ["turn_left", "turn_right"])
def test_dungeonmech_turning_takes_the_turn(turn):
    """UltimaDngn.c:172-177, 183-193: Left()/Right() fall through to
    dungeonmech like every command: AgeChars, the torch burns one, and the
    encounter roll comes."""
    rng = SeqRNG([128, 0])
    party = _party()
    party.members[0].food_tenths = 9
    state = DungeonState(_dmap(), start_x=4, start_y=4, start_z=0, party=party, rng=rng)
    state.torchtime = 50
    evt = getattr(state, turn)()
    assert state.torchtime == 49
    # AgeChars: the first call acts (gTime[0] starts at 0) and eats a tenth
    # of a ration (UltimaMisc.c:1405-1410, 1449-1453; C64 $73D1).
    assert party.members[0].food_tenths == 8
    assert evt.type == DungeonEventType.COMBAT


@pytest.mark.parametrize("tile", [DungeonTile.DOOR, DungeonTile.SECRET_DOOR])
@pytest.mark.parametrize("turn", ["turn_left", "turn_right"])
def test_right_left_no_turning_in_a_doorway(tile, turn):
    """UltimaDngn.c:382-408: `if (GetXYDng(xs, ys) >= 0xA0) { NoGo(); return; }`
    a party standing on a door (0xC0) or secret door (0xA0) cannot turn."""
    dmap = _dmap()
    dmap.set_tile(4, 4, 0, tile)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=_party(),
                         start_dir=Direction.NORTH, random_encounters=False)
    evt = getattr(state, turn)()
    assert state.dir == Direction.NORTH
    assert evt.type == DungeonEventType.BLOCKED
    # C64 $8C76/$8CA2, then $8C92 -> $8CCD (user ruling 2026-12-28).
    assert (evt.word, evt.message) == ("Turn " + turn[5:], "INVALID MOVE!")


def test_dungeon_screen_z_and_m_take_the_turn(asset_mgr):
    """UltimaDngn.c:146, 159, 161: M (ModifyOrder) and Z (Stats) go to
    dungeonmech too."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    party = _party()
    screen = DungeonScreen(party=party, dungeon_map=_dmap(), asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    screen.state.torchtime = 50
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z))
    # Stats asks whose Ztats (UltimaMain.c:2595); dungeonmech follows it.
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, unicode="1"))
    assert screen.state.torchtime == 49
    # Ztats is modal (DoStats, UltimaMacIF.c:1390-1394): the next key only
    # closes it, and takes no turn.
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert screen.stats_panel.inspect_index is None
    assert screen.state.torchtime == 49
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    screen.text_log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, unicode="1"))
    screen.text_log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2, unicode="2"))
    assert screen.state.torchtime == 48


# --- D-06 entering --------------------------------------------------------------


def test_enter_dungeon_faces_east(asset_mgr):
    """UltimaMain.c:1430-1433: `dungeonLevel = 0; xpos = 1; ypos = 1;
    heading = 1;` (HeadX/HeadY 72: heading 1 is east). The port faced north."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    screen = DungeonScreen(party=_party(), dungeon_map=_dmap(), asset_mgr=asset_mgr)
    assert (screen.state.x, screen.state.y, screen.state.z) == (1, 1, 0)
    assert screen.state.dir == Direction.EAST


def test_autoplay_route_does_not_turn_in_a_doorway():
    """Autoplay follows D-04 (UltimaDngn.c:386, 400): standing on a door it
    steps back out with DOWN rather than pressing a turn that is refused."""
    import pygame

    from py_exodus.autoplay.nav import find_dungeon_step

    dmap = _dmap(DungeonTile.WALL)
    for y in range(3, 7):
        dmap.set_tile(4, y, 0, DungeonTile.NOTHING)
    dmap.set_tile(4, 4, 0, DungeonTile.DOOR)
    dmap.set_tile(4, 3, 0, DungeonTile.WALL)
    key = find_dungeon_step(dmap, 4, 4, 0, Direction.NORTH, {(4, 6, 0)})
    assert key == pygame.K_DOWN


# --- D-07 fountains: CheckAlive ---------------------------------------------------


@pytest.mark.parametrize("tile", [DungeonTile.FOUNTAIN_HEAL, DungeonTile.FOUNTAIN_CURE])
@pytest.mark.parametrize("status", [Status.DEAD, Status.ASHES])
def test_fountain_drinker_must_be_alive(tile, status):
    """UltimaDngn.c:237-241: `if (CheckAlive(chnum - 1) == FALSE) {
    UPrintMessage(153); ...}` ("Can't"): the dead and ashes cannot drink.
    The port healed a dead drinker to full HP and the cure fountain set a
    dead one back to Good."""
    party = _party()
    m = party.members[0]
    m.status = status
    m.hp = 0
    dmap = _dmap()
    dmap.set_tile(4, 4, 0, tile)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party)
    evt = state.drink_fountain(0)
    assert m.status == status
    assert m.hp == 0
    assert evt.success is False
    assert evt.message == "CAN'T!"


# --- D-19 dungeon chests: CheckAlive -------------------------------------------


@pytest.mark.parametrize("status", [Status.DEAD, Status.ASHES])
def test_getchest_dungeon_opener_must_be_alive(status, asset_mgr):
    """UltimaMain.c:1601-1604: `if (CheckAlive(chnum - 1) == FALSE) {
    Incap(); return; }` before the tile is even looked at, in the dungeon
    as on the surface. The port's dungeon G opened it for a dead member."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    party = _party()
    party.members[0].status = status
    dmap = _dmap()
    dmap.set_tile(1, 1, 0, DungeonTile.CHEST)
    screen = DungeonScreen(party=party, dungeon_map=dmap, asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    gold = party.members[0].gold
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g))
    screen.text_log.submit_input("1")
    assert dmap.get_tile(1, 1, 0) == DungeonTile.CHEST
    assert party.members[0].gold == gold
    assert any("INCAPACITATED!" in line for line in screen.text_log.history)


def test_dungeon_open_chest_opener_must_be_alive():
    """UltimaMain.c:1601-1604 (CheckAlive) on the search path's chest too."""
    party = _party()
    party.members[0].status = Status.DEAD
    dmap = _dmap()
    dmap.set_tile(4, 4, 0, DungeonTile.CHEST)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party)
    evt = state.open_chest(0)
    assert dmap.get_tile(4, 4, 0) == DungeonTile.CHEST
    assert evt.success is False


# --- D-08 the dungeon map's bytes decide, not the 2015 labels ----------------


def _load_dungeon(asset_mgr, map_id):
    from py_exodus.world.loader import MapLoader

    return MapLoader(asset_mgr).load_map(map_id)


def test_getxydng_writing_stays_writing(asset_mgr):
    """UltimaDngn.c:196, 334-338: GetXYDng decides; byte 8 is Misty Writing
    ("Don't drink!" on the Snake dungeon's fifth level). The port's
    maps.xml label FOUNTAIN_POISON turned (9, 9, 4) into a poison fountain."""
    dmap = _load_dungeon(asset_mgr, 19)
    assert dmap.get_tile(9, 9, 4) == DungeonTile.MISTY_WRITINGS


def test_mark_kind_follows_xpos_and_3(asset_mgr):
    """UltimaDngn.c:311: `Player[rosNum][14] |= bits[(xpos & 3) + 4];` the
    mark is x & 3 (0 Force, 1 Fire, 2 Snake, 3 Kings) for every mark tile.
    The Time dungeon's (11, 15, 7) is labelled MARK_FIRE; 11 & 3 is Kings."""
    dmap = _load_dungeon(asset_mgr, 20)
    assert dmap.get_tile(11, 15, 7) == DungeonTile.MARK_KINGS
    kinds = (DungeonTile.MARK_FORCE, DungeonTile.MARK_FIRE,
             DungeonTile.MARK_SNAKE, DungeonTile.MARK_KINGS)
    for map_id in range(14, 21):
        dmap = _load_dungeon(asset_mgr, map_id)
        for z in range(8):
            for y in range(16):
                for x in range(16):
                    tile = dmap.get_tile(x, y, z)
                    if tile in kinds or tile == DungeonTile.MARK:
                        assert tile == kinds[x & 3], (map_id, x, y, z)


# --- D-14 Ignite --------------------------------------------------------------------


def _torch_screen(asset_mgr, party):
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    screen = DungeonScreen(party=party, dungeon_map=_dmap(), asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    return screen


def _press_i(screen, who: str) -> None:
    import pygame

    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_i))
    screen.text_log.submit_input(who)


def test_ignite_asks_whose_torch(asset_mgr):
    """UltimaMain.c:1962-1973: "Whose torch-", GetChar, that member's torch
    (byte 15) goes: `Player[rosNum][15]--; gTorch = 255;`. The port burned
    the first member's torch without asking."""
    party = _party()
    party.members[0].torches = 3
    party.members[1].torches = 2
    screen = _torch_screen(asset_mgr, party)
    _press_i(screen, "2")
    assert (party.members[0].torches, party.members[1].torches) == (3, 1)
    assert screen.state.torchtime == 254  # 255, then dungeonmech burns one


def test_ignite_none_left(asset_mgr):
    """UltimaMain.c:1967-1970: `if (Player[rosNum][15] < 1) { UPrintMessage(67);
    return; }` ("NONE LEFT!"): nothing lit, even if another member has one."""
    party = _party()
    party.members[0].torches = 3
    party.members[1].torches = 0
    screen = _torch_screen(asset_mgr, party)
    _press_i(screen, "2")
    assert screen.state.torchtime == 0
    assert party.members[0].torches == 3
    assert any("NONE LEFT!" in line for line in screen.text_log.history)


def test_ignite_while_lit_lights_a_fresh_torch(asset_mgr):
    """UltimaMain.c:1955-1974: Ignite never puts a torch out; another torch
    sets gTorch back to 255."""
    party = _party()
    party.members[0].torches = 3
    screen = _torch_screen(asset_mgr, party)
    screen.state.torchtime = 40
    _press_i(screen, "1")
    assert screen.state.torchtime == 254
    assert party.members[0].torches == 2


# --- D-18 the dungeon's letter commands ----------------------------------------


def _letter_screen(asset_mgr):
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    party = _party()
    screen = DungeonScreen(party=party, dungeon_map=_dmap(), asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    screen.state.torchtime = 50
    return screen, party


def _key(screen, key):
    import pygame

    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))


def test_dungeon_h_hands_equipment(asset_mgr):
    """UltimaDngn.c:141: `case 'H': HandEquip(0, 0, 0, 0, 0); break;` the
    port's dungeon had no H (it passed)."""
    import pygame

    screen, party = _letter_screen(asset_mgr)
    party.members[0].torches = 5
    party.members[1].torches = 0
    _key(screen, pygame.K_h)
    for answer in ("1", "2", "E", "T", "3"):
        screen.text_log.submit_input(answer)
    assert (party.members[0].torches, party.members[1].torches) == (2, 3)
    assert screen.state.torchtime == 49


def test_dungeon_j_joins_gold(asset_mgr):
    """UltimaDngn.c:143: `case 'J': JoinGold(0); break;` (UltimaMain.c:1976-2006)."""
    import pygame

    screen, party = _letter_screen(asset_mgr)
    party.members[0].gold, party.members[1].gold = 100, 50
    _key(screen, pygame.K_j)
    screen.text_log.submit_input("2")
    assert (party.members[0].gold, party.members[1].gold) == (0, 150)
    assert screen.state.torchtime == 49


def test_dungeon_n_negates_time_with_a_powder(asset_mgr):
    """UltimaDngn.c:147: `case 'N': NegateTime(0, 0); break;`
    (UltimaMain.c:2122-2139): whose powder, one is spent."""
    import pygame

    screen, party = _letter_screen(asset_mgr)
    party.members[1].powder = 2
    _key(screen, pygame.K_n)
    screen.text_log.submit_input("2")
    assert party.members[1].powder == 1
    assert screen.state.torchtime == 49


def test_dungeon_y_yells_an_other_word(asset_mgr):
    """UltimaDngn.c:158: `case 'Y': Yell(0); break;` and Yell(0) is
    OtherCommand(1) (UltimaMain.c:2544-2550): a yelled word works as an
    Other command. The port's dungeon had no Y."""
    import pygame

    screen, party = _letter_screen(asset_mgr)
    _key(screen, pygame.K_y)
    screen.text_log.submit_input("1")
    screen.text_log.submit_input("XYZZY")
    assert screen.state.torchtime == 49
    assert not any(line.strip() == "Pass" for line in screen.text_log.history)


def test_dungeon_yell_refuses_a_member_who_is_out(asset_mgr):
    """OtherCommand (UltimaMisc.c:2277-2281): CheckAlive comes before the
    word is asked; the command still ends in dungeonmech."""
    import pygame

    from py_exodus.constants import Status

    screen, party = _letter_screen(asset_mgr)
    party.members[0].status = Status.DEAD
    torch = screen.state.torchtime
    _key(screen, pygame.K_y)
    screen.text_log.submit_input("1")
    assert any("INCAPACITATED!" in line for line in screen.text_log.history)
    assert not screen.text_log.is_waiting_for_input
    assert screen.state.torchtime == torch - 1


# --- Fix round 1: dungeonmech runs exactly once per command ---------------


def _count_ticks(state) -> list:
    calls = []
    real = state._tick_turn

    def counted(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    state._tick_turn = counted
    return calls


@pytest.mark.parametrize("method", ["klimb_up", "klimb_down"])
def test_dkl_failed_ladder_still_ends_in_dungeonmech(method):
    """UltimaDngn.c:410-438: a D or K with no ladder is InvalCmd(), and the
    command still falls through to dungeonmech (UltimaDngn.c:137, 144, 161,
    183-209): one turn tick."""
    state = DungeonState(_dmap(), start_x=4, start_y=4, start_z=0, party=_party(),
                         random_encounters=False)
    calls = _count_ticks(state)
    evt = getattr(state, method)()
    assert evt.type == DungeonEventType.BLOCKED
    assert len(calls) == 1


def test_dkl_descend_on_the_deepest_level_still_ticks():
    """The level-8 guard on D (D-02) ends in dungeonmech like InvalCmd."""
    dmap = _dmap()
    dmap.set_tile(4, 4, 7, DungeonTile.LADDER_DOWN)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=7, party=_party(),
                         random_encounters=False)
    calls = _count_ticks(state)
    state.klimb_down()
    assert len(calls) == 1


@pytest.mark.parametrize(
    "key, answers",
    [
        ("r", ["1", "A"]),
        ("w", ["1", "A"]),
        ("s", ["1"]),
        ("g", ["1"]),
        ("g", ["9"]),
        ("h", ["1", "2", "E", "T", "1"]),
        ("j", ["1"]),
        ("n", ["1"]),
        ("y", ["1", "XYZZY"]),
        ("i", ["1"]),
        ("c", []),
        ("o", ["XYZZY"]),
        ("m", ["1", "2"]),
        ("z", []),
        ("p", []),
        ("space", []),
    ],
)
def test_dungeonmech_once_per_command(asset_mgr, key, answers):
    """UltimaDngn.c:132-193: every command, valid or not, is followed by
    exactly one dungeonmech pass (one torch unit, one AgeChars, one fight
    roll). The port ticked R, W, S and G twice (at the press and again
    after the prompt)."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    party = _party()
    dmap = _dmap()
    dmap.set_tile(1, 1, 0, DungeonTile.CHEST)
    screen = DungeonScreen(party=party, dungeon_map=dmap, asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    calls = _count_ticks(screen.state)
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.key.key_code(key)))
    for answer in answers:
        if screen.text_log.is_waiting_for_input:
            screen.text_log.submit_input(answer)
    while screen.text_log.is_waiting_for_input:
        screen.text_log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))
    assert len(calls) == 1


@pytest.mark.parametrize("key", ["s", "g"])
def test_dungeonmech_once_when_the_prompt_is_cancelled(asset_mgr, key):
    """A cancelled S or G still ends in one dungeonmech pass."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    screen = DungeonScreen(party=_party(), dungeon_map=_dmap(), asset_mgr=asset_mgr)
    screen.state.random_encounters_enabled = False
    calls = _count_ticks(screen.state)
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.key.key_code(key)))
    screen.text_log.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode=""))
    assert not screen.text_log.is_waiting_for_input
    assert len(calls) == 1


# --- D-01: AgeChars after every dungeon command, every 4th acts -------------


def test_dungeonmech_agechars_every_fourth_command():
    """UltimaDngn.c:183-189 (dungeonmech):

        dungeonmech: /* $8FC2 */
            ...
            AgeChars();
            ShowChars(false);

    With Party[3] = 1 AgeChars acts on every 4th call (UltimaMisc.c:1405-1410):
    poison, food, mana and healing tick every 4th dungeon command. Each counts
    a turn (C64 $8DCD, user ruling 2026-12-21) and the moons stand still (MoonGateUpdate, UltimaMisc.c:1490-1493).
    """
    sick = Character("Sick", "M", Race.HUMAN, Profession.FIGHTER, hp=300, max_hp=300,
                     status=Status.POISONED)
    party = _party(sick)
    state = DungeonState(_dmap(), start_x=4, start_y=4, start_z=0, party=party)
    phase = party.moon_phase
    for _ in range(8):
        state._tick_turn(roll_encounter=False)
    assert sick.hp == 298
    assert party.moves == 8 and party.moon_phase == phase


# --- D-13: the trap (user ruling 2026-11-25) --------------------------------


def _trap_party():
    lead = Character("Lead", "M", Race.HUMAN, Profession.FIGHTER, hp=0, max_hp=500,
                     dexterity=20, status=Status.DEAD)
    a = Character("A", "M", Race.HUMAN, Profession.FIGHTER, hp=500, max_hp=500)
    b = Character("B", "M", Race.HUMAN, Profession.FIGHTER, hp=0, max_hp=500,
                  status=Status.ASHES)
    return _party(lead, a, b)


def test_trap_first_members_roll_decides_then_bombtrap():
    """UltimaDngn.c:285-294 (trap) and UltimaMain.c:1728-1740 (BombTrap):

        PutXYDng(0, xs, ys);
        ...
        if (StealDisarmFail(Party[7])) { ... }
        BombTrap();
        ...
            HPSubtract(Party[7 + chnum], RandNum(0, 255) & 0x77);
            HPSubtract(Party[7 + chnum], (zp[0x13] + 1) * 8);

    The tile clears; the FIRST member's evade decides for everyone, dead or
    not; a failure is BombTrap: each living member takes the C64's bomb
    ($5BA9, user ruling 2026-12-02): rand & $77 read as BCD plus the level
    term ($23 + 1) << 3 read as BCD, $18 = 18 on level 3. User ruling
    2026-11-25.
    """
    party = _trap_party()
    rng = SeqRNG([21, 0xFF] + [0] * 20)  # 21 > DEX 20: fails; A rolls 255
    dmap = _dmap()
    dmap.set_tile(4, 3, 2, DungeonTile.PIT_TRAP)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=2, party=party, rng=rng)
    state.move_forward()
    assert dmap.get_tile(4, 3, 2) == DungeonTile.NOTHING
    assert rng.calls[:2] == [(0, 255), (0, 255)]
    assert party.members[1].hp == 500 - 77 - 18
    assert party.members[0].hp == 0 and party.members[2].hp == 0


def test_trap_evaded_by_the_first_members_roll():
    """The C64's evade ($8F62 -> $7425): a roll under the factor (DEX 20
    here) passes, and nobody is hurt."""
    party = _trap_party()
    rng = SeqRNG([19] + [0] * 20)
    dmap = _dmap()
    dmap.set_tile(4, 3, 0, DungeonTile.PIT_TRAP)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party, rng=rng)
    state.move_forward()
    assert party.members[1].hp == 500


# --- D-14: gremlins (user ruling 2026-11-25) --------------------------------


def _gremlin_state(food: int, slot: int, status: Status = Status.GOOD):
    members = [Character(f"M{i}", "M", Race.HUMAN, Profession.FIGHTER, hp=300, max_hp=300)
               for i in range(3)]
    for m in members:
        m.food = food
        m.food_tenths = 9  # no new ration on the gremlins' tick
    members[slot].status = status
    party = _party(*members)
    rng = SeqRNG([slot] + [0] * 20)
    dmap = _dmap()
    dmap.set_tile(4, 3, 0, DungeonTile.GREMLINS)
    state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party, rng=rng)
    return state, party, rng, dmap


def test_gremlins_take_a_hundreds_of_food_from_a_random_slot():
    """UltimaDngn.c:319-333 (gremlins):

        PutXYDng(0, xs, ys);
        chnum = RandNum(0, Party[2] - 1);
        if (CheckAlive(chnum) == FALSE)
            goto dungstart;
        ...
        if (Player[rosNum][32] < 1) {
            Player[rosNum][32] = 0;
        } else {
            Player[rosNum][32]--;

    The hundreds byte drops by one: 150 becomes 50. Under 100 the C64 rule
    holds (user ruling 2026-12-04, C64 $90DF -> $7481): the food is zeroed
    and the member starves at once, 5 HP.
    """
    state, party, rng, dmap = _gremlin_state(150, 2)
    ev = state.move_forward()
    assert rng.calls[0] == (0, 2)
    assert [m.food for m in party.members] == [150, 150, 50]
    assert dmap.get_tile(4, 3, 0) == DungeonTile.NOTHING
    assert ev.message == "GREMLINS!"

    state, party, _, _ = _gremlin_state(99, 1)
    hp = party.members[1].hp
    ev = state.move_forward()
    assert [m.food for m in party.members] == [99, 0, 99]
    assert party.members[1].hp == hp - 5
    assert ev.message == "STARVING!\nGREMLINS!"


def test_gremlins_at_a_dead_slot_do_nothing():
    """CheckAlive false (dead or ashes): `goto dungstart`, nobody loses food."""
    state, party, _, dmap = _gremlin_state(500, 1, Status.ASHES)
    ev = state.move_forward()
    assert [m.food for m in party.members] == [500, 500, 500]
    assert ev.message == ""  # the C64 prints nothing (user ruling 2026-12-04)
    assert dmap.get_tile(4, 3, 0) == DungeonTile.NOTHING


# --- D-23 (user ruling 2026-11-25): the dungeon's idle pass ----------------------


def test_dungeon_passes_after_the_c64s_17_idle_seconds(pygame_setup, asset_mgr):
    """C64 $8B54-$8B73 (user ruling 2026-12-05): the dungeon's key wait
    busy-waits 5 x 65,536 keyboard polls, ~17.1 s on real hardware, then
    PASS (LairWare's PASSTIME was 6 s, UltimaDngn.c:55). A key starts the
    wait afresh, and a prompt never passes. DoAutoHeal is not ported."""
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world.realtime import DUNGEON_PASS_SECONDS

    assert DUNGEON_PASS_SECONDS == 17.1
    frames = round(DUNGEON_PASS_SECONDS * 60)  # 1026 frames of 1/60 s

    def passes(s) -> int:
        return sum(1 for m in s.text_log.history if m == "Pass")

    screen = DungeonScreen(party=_party(), dungeon_map=_dmap(), asset_mgr=asset_mgr)
    for _ in range(frames - 1):
        screen.update(1 / 60)
    assert passes(screen) == 0
    screen.update(1 / 60)
    assert passes(screen) == 1

    for _ in range(16 * 60):
        screen.update(1 / 60)
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F2, unicode=""))
    n = passes(screen)
    for _ in range(frames - 1):
        screen.update(1 / 60)
    assert passes(screen) == n

    screen = DungeonScreen(party=_party(), dungeon_map=_dmap(), asset_mgr=asset_mgr)
    screen.text_log.prompt("Other command! CMD:-", callback=lambda s: None)
    for _ in range(40 * 60):
        screen.update(1 / 60)
    assert passes(screen) == 0


# --- D-12 dungeonmech fixtures after every command (user ruling 2026-11-25) ---


def _fixture_screen(asset_mgr, tile, x=5, y=5, party=None):
    import pygame

    from py_exodus.screens.dungeon_screen import DungeonScreen

    pygame.init()
    dmap = _dmap()
    dmap.set_tile(x, y, 0, tile)
    screen = DungeonScreen(party=party or _party(), dungeon_map=dmap, asset_mgr=asset_mgr,
                           start_x=x, start_y=y)
    screen.state.random_encounters_enabled = False
    screen.state.torchtime = 100
    return screen


def _press(screen, key, uni=""):
    import pygame

    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=uni))


def test_dungeonmech_fountain_asks_after_every_command(asset_mgr):
    """UltimaDngn.c:224-279 (dungeonmech, after every command):

        case 2: /* fountain */ ...
        fountain:
            UPrintMessage(152);            // "A fountain, who will drink?"
            chnum = GetChar();
            if (chnum < 1 || chnum > 4) { ...; goto dungstart; }
            ...
            case 1:    // Heal fountain
                Player[rosNum][26] = Player[rosNum][28]; ... goto fountain;

    Standing on a fountain, any command (here Space) asks who drinks, asks
    again after each drink, and leaves on an invalid key. The answers take
    no turn. The port asked only through S (search), once."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.FOUNTAIN_HEAL)
    hero, mage = screen.party.members[0], screen.party.members[1]
    hero.hp, mage.hp = 10, 20
    _press(screen, pygame.K_SPACE, " ")
    assert screen.text_log.is_waiting_for_input
    assert "drink" in screen.text_log.current_prompt.lower()
    torch = screen.state.torchtime
    _press(screen, pygame.K_1, "1")
    assert hero.hp == hero.max_hp
    assert screen.text_log.is_waiting_for_input  # goto fountain: asked again
    _press(screen, pygame.K_2, "2")
    assert mage.hp == mage.max_hp
    assert screen.text_log.is_waiting_for_input
    _press(screen, pygame.K_x, "x")  # invalid key: goto dungstart
    assert not screen.text_log.is_waiting_for_input
    assert screen.state.torchtime == torch
    _press(screen, pygame.K_z, "z")  # Z: Stats (modal), then dungeonmech
    _press(screen, pygame.K_1, "1")  # Ztats for #-
    assert not screen.text_log.is_waiting_for_input
    _press(screen, pygame.K_ESCAPE)  # closes Ztats: asked again
    assert screen.text_log.is_waiting_for_input
    assert "drink" in screen.text_log.current_prompt.lower()


def test_dungeonmech_fountain_dead_drinker_cant_and_asks_again(asset_mgr):
    """UltimaDngn.c:237-241: ``if (CheckAlive(chnum - 1) == FALSE) {
    UPrintMessage(153); ErrorTone(); goto fountain; }`` -- "Can't", and the
    question comes again."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.FOUNTAIN_HEAL)
    dead = screen.party.members[0]
    dead.status, dead.hp = Status.DEAD, 0
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_1, "1")
    assert dead.hp == 0
    assert "CAN'T!" in screen.text_log.history
    assert "drink" in screen.text_log.current_prompt.lower()


def test_dungeonmech_fountain_on_the_step_onto_it(asset_mgr):
    """UltimaDngn.c:170-183: Forward() then ``dungeonmech``: the step onto a
    fountain asks at once."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.FOUNTAIN_HEAL, x=6, y=5)
    screen.state.x = 5
    screen.state.dir = Direction.EAST
    _press(screen, pygame.K_UP)
    assert (screen.state.x, screen.state.y) == (6, 5)
    assert "drink" in screen.text_log.current_prompt.lower()


def test_dungeonmech_rod_one_mark_per_command(asset_mgr):
    """UltimaDngn.c:300-318:

        case 5: /* brand */
            UPrintMessage(161);            // "...who will touch?"
            chnum = GetChar();
            if (chnum < 1 || chnum > 4) { mark: ...; goto dungstart; }
            Player[rosNum][14] = Player[rosNum][14] | bits[(xpos & 3) + 4];
            ...
            HPSubtract(rosNum, 50);
            UPrintMessage(162);            // "It left a mark!"
            goto mark;

    One member is marked per command (then the prompt is gone); the next
    command asks again."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.MARK_KINGS, x=7)
    hero, mage = screen.party.members[0], screen.party.members[1]
    _press(screen, pygame.K_SPACE, " ")
    assert "touch" in screen.text_log.current_prompt.lower()
    torch = screen.state.torchtime
    _press(screen, pygame.K_1, "1")
    assert hero.marks[0] == 1 and hero.hp == hero.max_hp - 50
    assert not screen.text_log.is_waiting_for_input
    assert screen.state.torchtime == torch
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_2, "2")
    assert mage.marks[0] == 1


def test_dungeonmech_rod_invalid_key_marks_nobody(asset_mgr):
    """UltimaDngn.c:305-311: ``if (chnum < 1 || chnum > 4) { mark: ...
    goto dungstart; }`` -- no mark, no damage."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.MARK_KINGS, x=7)
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_ESCAPE)
    assert not screen.text_log.is_waiting_for_input
    assert all(m.marks[0] == 0 and m.hp == m.max_hp for m in screen.party.members)


def test_dungeonmech_rod_dead_member_takes_no_mark(asset_mgr):
    """USER-DIRECTED DEVIATION (ruling 2026-11-25; ledger D-26): LW's brand
    case (UltimaDngn.c:300-318) has no CheckAlive, so a dead member took the
    mark. Here picking a dead member does what a key outside 1-4 does: no
    mark, no damage, the prompt closes and play goes on."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.MARK_KINGS, x=7)
    dead = screen.party.members[0]
    dead.status, dead.hp = Status.DEAD, 0
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_1, "1")
    assert dead.marks == [0, 0, 0, 0] and dead.hp == 0
    assert not screen.text_log.is_waiting_for_input
    assert screen.state.touch_mark(0).success is False
    assert dead.marks == [0, 0, 0, 0] and dead.hp == 0


def test_dungeonmech_rod_member_in_ashes_stays_in_ashes(asset_mgr):
    """D-26 for ashes: the rod's 50 would turn a member in ashes (0 HP)
    into a dead one, so it is refused like a dead member."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.MARK_KINGS, x=7)
    ashes = screen.party.members[0]
    ashes.status, ashes.hp = Status.ASH, 0
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_1, "1")
    assert ashes.marks == [0, 0, 0, 0] and ashes.status == Status.ASH
    assert screen.state.touch_mark(0).success is False
    assert ashes.marks == [0, 0, 0, 0] and ashes.status == Status.ASH


def test_dungeonmech_strange_wind_every_command(asset_mgr):
    """UltimaDngn.c:280-283: ``case 3: /* strange wind */ UPrintMessage(158);
    gTorch = 0;`` -- on every command while the party stands there, not just
    on the step onto it."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.WIND_TRAP)
    _press(screen, pygame.K_SPACE, " ")
    assert screen.state.torchtime == 0
    screen.state.torchtime = 255
    _press(screen, pygame.K_SPACE, " ")
    assert screen.state.torchtime == 0


@pytest.mark.parametrize("tile, words", [
    (DungeonTile.TIME_LORD, "TIME LORD"),
    (DungeonTile.MISTY_WRITINGS, "MISTY WRITING"),
])
def test_dungeonmech_time_lord_and_writing_speak_once(asset_mgr, tile, words):
    """The C64 clears the Time Lord's ($8E81) and the writing's ($8E57)
    square (user ruling 2026-12-04): each speaks once. LairWare
    (UltimaDngn.c:213-223, 334-338) repeats them after every command. The
    Time Lord's picture still waits for a key (``WaitKeyMouse();``), which
    is not a command."""
    import pygame

    screen = _fixture_screen(asset_mgr, tile)
    _press(screen, pygame.K_SPACE, " ")
    assert sum(1 for m in screen.text_log.history if words in m) == 1
    if tile == DungeonTile.TIME_LORD:
        _press(screen, pygame.K_SPACE, " ")  # ends the picture, swallowed
    _press(screen, pygame.K_SPACE, " ")
    _press(screen, pygame.K_SPACE, " ")
    assert sum(1 for m in screen.text_log.history if words in m) == 1
    assert screen.state.current_tile == DungeonTile.NOTHING


def test_fixture_prompt_holds_the_idle_pass(asset_mgr):
    """UltimaDngn.c:110-121: the idle pass (PASSTIME) waits only at the
    command prompt; the fountain's GetChar (230) waits for a key."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.FOUNTAIN_HEAL)
    _press(screen, pygame.K_SPACE, " ")
    torch = screen.state.torchtime
    passes = sum(1 for m in screen.text_log.history if m == "Pass")
    for _ in range(20 * 60):
        screen.update(1 / 60)
    assert screen.text_log.is_waiting_for_input
    assert screen.state.torchtime == torch
    assert sum(1 for m in screen.text_log.history if m == "Pass") == passes


def test_dungeon_s_and_l_are_not_dungeon_commands(asset_mgr):
    """UltimaDngn.c:145, 152: ``case 'L': NotDngCmd(); break;`` and ``case
    'S': NotDngCmd(); break;``, then ``goto dungeonmech`` (161): no prompt,
    the turn passes."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.NOTHING)
    screen.state.torchtime = 50
    for k, ch in ((pygame.K_s, "s"), (pygame.K_l, "l")):
        _press(screen, k, ch)
        assert not screen.text_log.is_waiting_for_input
    assert screen.state.torchtime == 48


@pytest.mark.parametrize("letter", "ABEFLQSTUX")
def test_notdngcmd_says_not_a_dungeon_command(asset_mgr, letter):
    """UltimaDngn.c:134-157 and 492-495:

        case 'A': NotDngCmd(); break; ...
        void NotDngCmd(void) { UPrintMessage(172); ErrorTone(); }

    Message 172 is "NOT A DNG CMD!"; then dungeonmech takes the turn (161)."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.NOTHING)
    screen.state.torchtime = 50
    _press(screen, getattr(pygame, f"K_{letter.lower()}"), letter.lower())
    assert screen.text_log.history[-1] == "NOT A DNG CMD!"
    assert "Pass" not in screen.text_log.history
    assert screen.state.torchtime == 49


def test_space_still_passes_in_the_dungeon(asset_mgr):
    """UltimaDngn.c:172 (``case ' ': dPass();``), 344-346: Space is "Pass"."""
    import pygame

    screen = _fixture_screen(asset_mgr, DungeonTile.NOTHING)
    _press(screen, pygame.K_SPACE, " ")
    assert screen.text_log.history[-1] == "Pass"


def test_drink_fountain_accepts_every_fountain_tile():
    """UltimaDngn.c:224 (``case 2: /* fountain */``): every fountain byte is a
    fountain; the screen's fixture set (FOUNTAIN_TILES) and drink_fountain
    must agree, the untyped one included."""
    from py_exodus.world.dungeon import FOUNTAIN_TILES

    for tile in FOUNTAIN_TILES:
        dmap = _dmap()
        dmap.set_tile(4, 4, 0, tile)
        state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=_party())
        assert state.drink_fountain(0).type == DungeonEventType.FOUNTAIN, tile
