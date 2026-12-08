"""LairWare parity, batch M (monsters outside combat).

Each test pins one rule from the LairWare Mac port (refs/ultima3/Sources),
the rules authority; the docstring quotes the File.c:line it ports. Ledger:
docs/superpowers/plans/lw-parity-ledger.md, table "M - Monsters".
"""
from __future__ import annotations

import random

import pygame
import pytest

from py_exodus.aura import AuraType
from py_exodus.constants import Profession, Status, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.world.map import MapNpc


def _member(name: str = "Hero", hp: int = 200, max_hp: int = 300) -> Character:
    return Character(
        name=name,
        profession=Profession.FIGHTER,
        hp=hp,
        max_hp=max_hp,
        mp=0,
        max_mp=0,
        food=150,
        gold=100,
        status=Status.GOOD,
    )


def _party(*members: Character) -> Party:
    party = Party()
    for m in members or (_member(),):
        party.add_member(m)
    for m in party.members:
        m.food_tenths = 9  # no new ration inside a short test
    return party


def _key(screen, k: int) -> None:
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=""))


@pytest.fixture
def overworld(pygame_setup, asset_mgr):
    from py_exodus.screens.overworld import OverworldScreen

    def make(x: int, y: int, party: Party | None = None, encounters: bool = False,
             clear: bool = True):
        scr = OverworldScreen(
            party=party or _party(),
            map_id=0,
            asset_mgr=asset_mgr,
            start_x=x,
            start_y=y,
            random_encounters=encounters,
        )
        scr.party.x, scr.party.y = x, y
        scr.party.objects_map_id = 0
        if clear:
            scr.creatures = []
        scr._check_moongates = lambda: None  # type: ignore[method-assign]
        return scr

    return make


class _Rolls:
    """random.randint stand-in: answers by bounds from a table of queues.

    ``table[(a, b)]`` is a list; each call pops the first value, and the last
    value repeats once the list is down to one. Unlisted bounds return ``a``.
    """

    def __init__(self, table: dict[tuple[int, int], list[int]]) -> None:
        self.table = {k: list(v) for k, v in table.items()}
        self.calls: list[tuple[int, int]] = []

    def __call__(self, a: int, b: int) -> int:
        self.calls.append((a, b))
        q = self.table.get((a, b))
        if not q:
            return a
        return q.pop(0) if len(q) > 1 else q[0]


def _monster(kind: str, x: int, y: int, **extra) -> dict:
    return {"name": kind.capitalize(), "tile_name": kind, "tile": kind, "x": x, "y": y, **extra}


def _whirlpools(scr) -> list[dict]:
    return [c for c in scr.creatures if c.get("tile_name") == "whirlpool"]


# --- M-03: spawn start terrain ----------------------------------------------


def test_spawnmonster_start_terrain_is_plain_water_or_grass_without_objects(
    overworld, monkeypatch
):
    """UltimaMisc.c:1165-1180 (SpawnMonster):

        Monsters[offset + TILEON] = MonBegin[type];
        ...
        if (GetXYVal(Monsters[offset + XMON], Monsters[offset + YMON]) != Monsters[offset + TILEON]) {
            Monsters[offset] = 0;
            goto spawn;

    MonBegin is 0 (water) for the sea types and 4 (grass) for the land types,
    and the map value must equal it exactly: a sea monster never starts on a
    snake tile, and nothing starts on a parked ship (0x2C), a horse (0x28) or
    a dropped chest (0x24), which are map values of their own in LairWare.
    """
    ow = overworld(20, 20)
    for m in ow.party.members:
        m.level = 8  # ready for every type (the spawn XP allowance)
    snake = ow.game_map.get_tile(10, 57)
    water = ow.game_map.get_tile(10, 56)
    rolls = _Rolls({(0, 255): [6]})  # 6 & 6 = type 6, the Sea Serpent
    monkeypatch.setattr(random, "randint", rolls)
    assert ow._pick_creature_for_tile(water) == "serpent"
    assert ow._pick_creature_for_tile(snake) is None

    # A parked frigate at (10, 56): the serpent cannot start there.
    ow.party.dynamic_objects = [{"tile": "frigate", "x": 10, "y": 56}]
    monkeypatch.setattr(type(ow), "_wanderer_due", staticmethod(lambda: True))
    rolls = _Rolls({(0, 255): [6], (0, 63): [10, 56] * 40, (0, 1): [0]})
    monkeypatch.setattr(random, "randint", rolls)
    ow._spawn_wandering_creature()
    assert ow.creatures == []
    # Without the frigate the same rolls place it.
    ow.party.dynamic_objects = []
    ow._spawn_wandering_creature()
    assert [(c["tile_name"], c["x"], c["y"]) for c in ow.creatures] == [("serpent", 10, 56)]


# --- M-04: monster terrain ----------------------------------------------------


def test_validmonsterdir_land_and_sea_terrain(overworld, asset_mgr):
    """UltimaMisc.c:263-272 (ValidMonsterDir):

        if (montype > 0x28 && montype < 0x40) {   // pirate/sea monster
            return (tile == 0) ? 0 : 255;
        } else {
            if (tile == 4 || tile == 8 || tile == 12 || tile == 32)
                return 0;

    Land monsters walk only on grass, brush, forest and floor; the serpent,
    Man-O-War and pirate only on plain water. Lava, snakes and the tiles of a
    parked ship, horse or dropped chest are closed to them.
    """
    ow = overworld(20, 20)
    orc = _monster("orc", 49, 36)
    orc_def = asset_mgr.get_creature("orc")
    assert ow._creature_can_enter(orc, orc_def, 49, 37) is False  # mountains
    assert ow._creature_can_enter(orc, orc_def, 48, 36) is True  # forest
    assert ow._creature_can_enter(orc, orc_def, 48, 35) is False  # lava
    ow.party.dynamic_objects = [{"tile": "chest", "x": 48, "y": 36}]
    assert ow._creature_can_enter(orc, orc_def, 48, 36) is False  # dropped chest

    serpent = _monster("serpent", 10, 56)
    s_def = asset_mgr.get_creature("serpent")
    assert ow._creature_can_enter(serpent, s_def, 10, 55) is True  # water
    assert ow._creature_can_enter(serpent, s_def, 10, 57) is False  # snake
    pirate = _monster("pirate", 10, 56)
    p_def = asset_mgr.get_creature("pirate")
    ow.party.dynamic_objects = [{"tile": "frigate", "x": 10, "y": 55}]
    assert ow._creature_can_enter(pirate, p_def, 10, 55) is False  # parked ship


# --- M-08 removed: the game ends when Exodus falls (user ruling 2026-11-25) ----


def test_spawnmonster_never_makes_wanderers(overworld, monkeypatch):
    """LW SpawnMonster (UltimaMisc.c:1177-1184) gave a monster spawned after
    the fall HPMON 0x40 (wander). User ruling 2026-11-25: the game ends when
    Exodus falls (8-bit originals), so there is no after; even an old save
    with the flag set spawns hunters (0xC0)."""
    ow = overworld(20, 20)
    ow.party.exodus_defeated = 1  # an old save, won under play-on
    monkeypatch.setattr(type(ow), "_wanderer_due", staticmethod(lambda: True))
    monkeypatch.setattr(random, "randint", _Rolls(
        {(0, 255): [0], (0, 63): [49, 36], (0, 1): [0]}))
    ow._spawn_wandering_creature()
    assert ow.creatures[-1]["tile_name"] == "orc"
    assert "wander" not in ow.creatures[-1]


def test_old_save_wanderer_loads_as_a_hunter(overworld, monkeypatch):
    """An old save's ``wander`` flag (HPMON 0x40, M-08, now removed) is
    ignored on load: the monster hunts and attacks from the next tile."""
    ow = overworld(49, 36, encounters=False, clear=False)
    ow._restore_world_state({"monsters": [
        {"name": "Orc", "tile_name": "orc", "tile": "orc", "x": 50, "y": 36, "wander": True},
    ]})
    orc = next(c for c in ow.creatures if c["tile_name"] == "orc")
    assert "wander" not in orc
    fights: list[str] = []
    monkeypatch.setattr(ow, "_trigger_combat", lambda name, c=None: fights.append(name))
    ow.creatures = [orc]
    ow._update_creatures()
    assert fights == ["orc"]


# --- M-11: stopped time freezes town people -------------------------------------


def test_finishall_stopped_time_freezes_town_people(pygame_setup, asset_mgr):
    """UltimaMisc.c:1120-1125 (FinishAll), run from Routine6E35 in towns too:

        if (gTimeNegate != 0) {
            gTimeNegate--;
            return;
        }
        SpawnMonster();
        MoveMonsters();

    While time is stopped nobody in a town or castle moves.
    """
    from py_exodus.screens.town import TownScreen

    tw = TownScreen(party=_party(), map_id=3, asset_mgr=asset_mgr, start_x=32, start_y=32)
    gm = tw.game_map
    spot = next(
        (x, y) for y in range(2, 60) for x in range(2, 60)
        if all(gm.get_tile(x + i, y).name == "floor" for i in range(4))
    )
    x, y = spot
    tw.avatar_x, tw.avatar_y = x, y
    follower = MapNpc(tile_index=0, tile_name="cleric", x=x + 3, y=y, start_x=x + 3,
                      start_y=y, movement="FOLLOW_AVATAR")
    gm.npcs = [follower]
    tw.party.aura.set(AuraType.QUICKNESS, 10)
    tw._finish_turn(None)
    assert (follower.x, follower.y) == (x + 3, y)
    tw.party.aura.set(AuraType.NONE, 0)
    tw._finish_turn(None)
    assert (follower.x, follower.y) == (x + 2, y)


# --- M-13: one whirlpool, LairWare's drift --------------------------------------


def test_whirlpool_single_lairware_start(overworld):
    """UltimaMisc.c:913-917 (LoadUltimaMap) with the Sosaria map resource
    MAPS 420, whose four bytes after the 64x64 grid are 47, 17, 1, 1:

        WhirlX = *(*gCurrentMap + mapLength + 1);
        WhirlY = *(*gCurrentMap + mapLength + 2);
        WhirlDX = *(*gCurrentMap + mapLength + 3);
        WhirlDY = *(*gCurrentMap + mapLength + 4);

    Sosaria has one whirlpool, starting at (47, 17) heading (+1, +1); the
    port (Java) had two, at (50, 13) and (17, 48).
    """
    ow = overworld(20, 20, clear=False)
    wps = _whirlpools(ow)
    assert [(c["x"], c["y"]) for c in wps] == [(47, 17)]
    assert tuple(wps[0]["dir"]) == (1, 1)


def test_whirlpool_drifts_on_its_heading(overworld, monkeypatch):
    """UltimaMain.c:65-66, 2973-3013 (WhirlPool):

        const char WhirlXtable[8] = {0,1,1,1,0,-1,-1,-1};
        const char WhirlYtable[8] = {1,1,0,-1,-1,-1,0,1};
        byte = RandNum(0, 7);
        if (byte == 0)
            goto Whirl1;
        newx = MapConstrain(WhirlX + WhirlDX);
        newy = MapConstrain(WhirlY + WhirlDY);
        byte = GetXYVal(newx, newy);
        if (byte == 0)
            goto Whirl2;
        if (byte != 0x2C)
            goto Whirl1;
        PutXYVal(0x30, newx, newy);   (a parked ship sinks: message 110)
        ...
    Whirl1:
        byte = RandNum(0, 7);
        WhirlDX = WhirlXtable[byte];
        WhirlDY = WhirlYtable[byte];

    Seven times in eight the whirlpool moves one tile on its heading (any of
    eight directions) onto open water; one time in eight, or when the tile
    ahead is not open water, it stays and takes a new heading. It runs over
    a parked ship, which is destroyed.
    """
    ow = overworld(20, 20)
    wp = _monster("whirlpool", 47, 17, dir=[1, 1], wontattack=True)
    ow.creatures = [wp]
    # Moves on its heading.
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [3]}))
    ow._move_whirlpool()
    assert (wp["x"], wp["y"]) == (48, 18)
    # One in eight: new heading from the table, no move.
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [0, 5]}))
    ow._move_whirlpool()
    assert (wp["x"], wp["y"]) == (48, 18)
    assert tuple(wp["dir"]) == (-1, -1)
    # Land ahead: stays, new heading.
    wp["x"], wp["y"], wp["dir"] = 49, 19, [1, 1]  # (50, 20) is grass
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [3, 2]}))
    ow._move_whirlpool()
    assert (wp["x"], wp["y"]) == (49, 19)
    assert tuple(wp["dir"]) == (1, 0)
    # A monster ahead also turns it.
    wp["x"], wp["y"], wp["dir"] = 47, 17, [1, 1]
    ow.creatures.append(_monster("serpent", 48, 18))
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [3, 4]}))
    ow._move_whirlpool()
    assert (wp["x"], wp["y"]) == (47, 17)
    assert tuple(wp["dir"]) == (0, -1)
    ow.creatures.pop()
    # A parked ship ahead sinks.
    wp["dir"] = [1, 1]
    ow.party.dynamic_objects = [{"tile": "frigate", "x": 48, "y": 18}]
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [3]}))
    ow._move_whirlpool()
    assert (wp["x"], wp["y"]) == (48, 18)
    assert ow.party.dynamic_objects == []
    assert any("SHIP WAS" in str(m) for m in ow.text_log.lines)


# --- M-14: the whirlpool is not part of FinishAll ---------------------------------


_POLL = 5 / 60


_TICK = 0.131


def test_whirlpool_moves_every_4th_call_aboard_ship_and_in_stopped_time(overworld, monkeypatch):
    """C64 $74AB, $756A (user ruling 2026-12-05; LairWare WhirlPool,
    UltimaMain.c:2963-2967, the same counter)::

        gWhirlCtr--;
        if (gWhirlCtr > 0)
            return;
        gWhirlCtr = 4;

    The main loop's key wait calls it once as the wait begins and once per
    ~131 ms idle tick, so idle it moves every 4th tick. It runs from the
    key wait, not from FinishAll (UltimaMisc.c:1112-1126), so neither the
    ship's every-other-turn flip nor stopped time holds it.
    """
    party = _party()
    party.transport = Transport.SHIP
    ow = overworld(20, 1, party=party)
    moves: list[int] = []
    monkeypatch.setattr(ow, "_move_whirlpool", lambda: moves.append(1))
    ow._whirl_ctr = 4  # just reset
    ow.update(1 / 60)  # the wait begins: call 1
    ow.update(_TICK)
    ow.update(_TICK)
    assert moves == []
    ow.update(_TICK)  # call 4
    assert len(moves) == 1
    ow.party.aura.set(AuraType.QUICKNESS, 10)
    for _ in range(8):
        ow.update(_TICK)
    assert len(moves) == 3


def test_whirlpool_moves_every_4th_command(overworld, monkeypatch):
    """Each command's wait calls the whirlpool once as it begins, so a
    party pressing keys faster than the idle tick sees it move every 4th
    command."""
    ow = overworld(20, 1)
    moves: list[int] = []
    monkeypatch.setattr(ow, "_move_whirlpool", lambda: moves.append(1))
    ow._whirl_ctr = 4
    for _ in range(8):
        ow.update(1 / 60)
        _key(ow, pygame.K_SPACE)
    assert len(moves) == 2


def test_whirlpool_does_not_move_with_turns(overworld, monkeypatch):
    """The whirlpool is called from the key wait only, never from the turn
    (Routine6E35, FinishAll): ten keys with no update between them (no wait
    begun) leave it where it was; the port used to move it once a turn."""
    ow = overworld(20, 1)
    moves: list[int] = []
    monkeypatch.setattr(ow, "_move_whirlpool", lambda: moves.append(1))
    for _ in range(10):
        _key(ow, pygame.K_SPACE)
    assert moves == []


def test_whirlpool_waits_while_a_prompt_is_open(overworld, monkeypatch):
    """UltimaMain.c:1042-1043: only the main loop's command wait calls
    WhirlPool. A command's own prompt waits in GetKeyMouse alone (e.g.
    Attack's direction, GetDirection), so the whirlpool stands still until
    the party is back at the command prompt."""
    ow = overworld(20, 1)
    moves: list[int] = []
    monkeypatch.setattr(ow, "_move_whirlpool", lambda: moves.append(1))
    _key(ow, pygame.K_a)
    assert ow.text_log.is_waiting_for_input
    for _ in range(12):
        ow.update(_TICK)
    assert moves == []


def test_whirlpool_only_moves_on_sosaria(overworld, monkeypatch):
    """UltimaMain.c:2969-2972: ``if (Party[3] != 0) { DrawMap(xpos, ypos);
    return; }`` -- the counter runs, but the whirlpool moves only on
    Sosaria."""
    ow = overworld(20, 1)
    moves: list[int] = []
    monkeypatch.setattr(ow, "_move_whirlpool", lambda: moves.append(1))
    ow.map_id = 13
    for _ in range(12):
        ow.update(_TICK)
    assert moves == []


def test_whirlpool_engulfs_ship_in_stopped_time_and_on_its_own_move(overworld, monkeypatch):
    """UltimaMain.c:3010-3012 (WhirlPool, Whirl3) and UltimaMisc.c:1373-1376
    (Routine6E35):

        if ((WhirlX == xpos) && (WhirlY == ypos)) { /* Whirlpool hit party */
            GoWhirlPool();
        ...
        if (temp == 48)
            GoWhirlPool();

    The whirlpool takes the ship when it drifts onto it on its real-time
    move, with no key pressed, and stopped time does not stop it.
    """
    party = _party()
    party.transport = Transport.SHIP
    ow = overworld(48, 18, party=party)
    ow.creatures = [_monster("whirlpool", 47, 17, dir=[1, 1], wontattack=True)]
    ow.party.aura.set(AuraType.QUICKNESS, 10)
    monkeypatch.setattr(random, "randint", _Rolls({(0, 7): [3]}))
    ow._whirl_ctr = 1
    ow.update(_POLL)
    assert ow.map_id == 13
    assert party.whirlpool_return == (48, 18)


# --- M-15: Sosaria's monsters wait out the Ambrosia trip ---------------------------


def test_pushsosaria_keeps_monsters_and_whirlpool_through_ambrosia(overworld):
    """UltimaMain.c:3041-3053, 3080-3093 (GoWhirlPool) and UltimaMisc.c:923-968
    (PushSosaria/PullSosaria):

        WhirlX = 2;
        WhirlY = 0x3E;
        Party[1] = 0x16; /* frigate */
        PushSosaria();
        ...
        PullSosaria();

    The engulfing whirlpool is moved to (2, 62) and the Sosaria map, with
    its monsters and the whirlpool, is put aside and brought back on the
    return. The port re-seeded fresh wanderers and Java's whirlpools.
    """
    from py_exodus.world import portal_entry

    party = _party()
    party.transport = Transport.SHIP
    ow = overworld(30, 1, party=party)
    orc = _monster("orc", 49, 36)
    ow.creatures = [_monster("whirlpool", 30, 1, dir=[0, 1], wontattack=True), orc]
    ow._check_whirlpool_engulf()
    assert ow.map_id == 13
    assert portal_entry.step_in_whirlpool_portal(ow, 32, 58)
    assert ow.map_id == 0
    kept = sorted((c["tile_name"], c["x"], c["y"]) for c in ow.creatures)
    assert kept == [("orc", 49, 36), ("whirlpool", 2, 62)]


# --- M-16: the save keeps every monster ------------------------------------------


def test_putsosaria_saves_every_monster(overworld, monkeypatch, tmp_path):
    """UltimaMisc.c:839-857 (PutSosaria):

        *(*gCurrentMap + mapLength + 1) = (unsigned char)(WhirlX & 0xFF);
        ...
        for (mark = 0; mark < 256; mark++) {
            *(*gCurrentMon + mark) = Monsters[mark];

    The whole 32-slot monster table and the whirlpool (place and heading)
    are saved; the port (Java) kept only the first 8 creatures.
    """
    from py_exodus import save_system

    ow = overworld(20, 20)
    ow.creatures = [_monster("whirlpool", 47, 17, dir=[-1, 0], wontattack=True)]
    ow.creatures += [_monster("orc", 30 + i, 40, variant=1) for i in range(11)]
    ow.creatures.append(_monster("thief", 5, 5))
    saved: dict = {}
    monkeypatch.setattr(save_system.SaveSystem, "save_game",
                        staticmethod(lambda party, path, extra=None: saved.update(extra or {})))
    ow._save_game()
    block = saved["overworld"]["monsters"]
    assert len(block) == 13
    assert block[0]["dir"] == [-1, 0]
    assert all("wander" not in m for m in block)  # M-08 removed

    ow2 = overworld(20, 20, clear=False)
    ow2._restore_world_state({"monsters": block})
    assert len(ow2.creatures) == 13
    assert tuple(_whirlpools(ow2)[0]["dir"]) == (-1, 0)


def test_restore_old_save_block_with_two_java_whirlpools(overworld):
    """Old saves (before batch M) hold Java's two whirlpools without a
    heading and no ``wander`` flags. They still load: the first whirlpool is
    LairWare's one (heading (+1, +1), the map resource's), the second is
    dropped, and every monster hunts (0xC0, as LairWare's monsters out
    before Exodus fell)."""
    block = [
        {"name": "Whirlpool", "tile_name": "whirlpool", "tile": "whirlpool", "x": 50, "y": 13},
        {"name": "Whirlpool", "tile_name": "whirlpool", "tile": "whirlpool", "x": 17, "y": 48},
        {"name": "Orc", "tile_name": "orc", "tile": "orc", "x": 49, "y": 36, "hp": 12},
    ]
    ow = overworld(20, 20, clear=False)
    ow._restore_world_state({"monsters": block})
    wps = _whirlpools(ow)
    assert [(c["x"], c["y"]) for c in wps] == [(50, 13)]
    assert tuple(wps[0]["dir"]) == (1, 1)
    orc = next(c for c in ow.creatures if c["tile_name"] == "orc")
    assert not orc.get("wander") and orc["hp"] == 12
    # A block with no whirlpool gets LairWare's start one.
    ow._restore_world_state({"monsters": block[2:]})
    assert [(c["x"], c["y"]) for c in _whirlpools(ow)] == [(47, 17)]


# --- M-18 (user ruling Q28): a new game starts with no monsters ---------------


def test_resetsosaria_new_game_starts_with_no_monsters(pygame_setup, asset_mgr):
    """UltimaMisc.c:779-786 (ResetSosaria) copies the original monster table
    (MONS 420, all zero) over the current one:

        OrgSos = GetResource('MONS', BASERES + 20);
        CurSos = GetResource('MONS', BASERES + 19);
        for (byte = 0; byte < 256; byte++) {
            *(*CurSos + byte) = *(*OrgSos + byte);

    so a new standard game has no monsters on Sosaria; they arrive by
    the C64's 6-in-134 spawn chance a turn. The 500 SpawnMonster calls
    (UltimaMain.c:2051-2058) run only after CreateNewMap, LairWare's "Kreate"
    random world, which the port doesn't have. User ruling Q28: follow
    LairWare. Only the map's one whirlpool is there at the start.
    """
    from py_exodus.screens.overworld import OverworldScreen

    for seed in range(5):
        random.seed(seed)
        ow = OverworldScreen(party=_party(), map_id=0, asset_mgr=asset_mgr, random_encounters=True)
        assert [c["tile_name"] for c in ow.creatures] == ["whirlpool"], seed


# --- M-12 (user ruling Q29): Ambrosia's horses and jester hunt the party ------


@pytest.mark.parametrize("tile", ["horse", "jester"])
def test_movemonsters_ambrosia_horse_and_jester_hunt(pygame_setup, asset_mgr, monkeypatch, tile):
    """Ambrosia's monster table (MAPS/MONS 421) gives every entry the control
    byte 0xC0, the two horses (tile 10) and the jester (tile 17) included.
    MoveMonsters (UltimaMisc.c:1276-1330) sends 0xC0 to ``goto moveoutside``:
    the monster steps toward the party and a step onto it starts the fight
    (AttackCode). User ruling Q29: follow LairWare (the port, after Java, let
    them wander without ever attacking)."""
    from py_exodus.screens.overworld import OverworldScreen

    ow = OverworldScreen(party=_party(), map_id=13, asset_mgr=asset_mgr, random_encounters=False)
    mon = next(c for c in ow.creatures if c["tile_name"] == tile)
    ow.creatures = [mon]
    ow.party.x, ow.party.y = mon["x"] + 1, mon["y"]
    fights = []
    monkeypatch.setattr(ow, "_trigger_combat", lambda name, c=None: fights.append(name))
    ow._update_creatures()
    assert fights == [tile]


@pytest.mark.parametrize("tile", ["horse", "jester"])
def test_attackcode_ambrosia_horse_and_jester_are_fought_as_themselves(pygame_setup, asset_mgr, tile):
    """UltimaMain.c:1342 (AttackCode) sets gMonType from the monster's own
    tile, and Combat (UltimaSpellCombat.c:864) fills the board with that
    type: a horse brings horses to the fight, the jester jesters (Q29). The
    port turned any name outside its Sosaria list into orcs."""
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.state_machine import StateMachine

    sm = StateMachine(asset_mgr=asset_mgr, audio=None)
    ow = OverworldScreen(party=_party(), map_id=13, asset_mgr=asset_mgr, random_encounters=False)
    sm.set_screen(ow)
    mon = next(c for c in ow.creatures if c["tile_name"] == tile)
    ow._trigger_combat(tile, mon)
    arena = sm.current_screen.arena
    assert arena.monsters and {m.tile for m in arena.monsters} == {tile}


# --- M-17 (user ruling Q30): shots stop where the party can't see -------------


def test_moveshoot_stops_at_the_first_hidden_tile(overworld, monkeypatch):
    """UltimaMisc.c:1255-1266 (moveshoot): the shot is traced over the
    screen DrawMap has just drawn, and DrawMap blacks out every tile hidden
    from the party (UltimaGraphics.c:603-625 sets them to 0x48):

        DrawMap(xpos, ypos);
        ...
        value = GetXY(xs, ys);
        if (value == 0x08 || value == 0x46 || value == 0x48)
            goto movemon;

    So a pirate's or dragon's shot stops at the first square the party
    can't see, behind forest as behind mountains. The port uses its own
    view (world/field_of_view.py) for "can see" (user ruling Q30).
    """
    from py_exodus.screens import overworld as overworld_module

    ow = overworld(20, 20)
    grass = ow.asset_mgr.get_tile_by_name("grass")
    forest = ow.asset_mgr.get_tile_by_name("forest")
    for x in range(14, 27):
        for y in range(14, 27):
            ow.game_map.set_tile(x, y, grass)
    hero = ow.party.members[0]
    hp = hero.hp

    def fire(seq):
        seq = list(seq)
        monkeypatch.setattr(overworld_module.random, "randint", lambda a, b: seq.pop(0))
        ow._lw_monster_shoot({"tile_name": "pirate", "x": 23, "y": 20})

    # Open ground: the shot lands (fires on 0; damage roll 0 & 0x77 -> 8).
    fire([0, 0])
    assert hero.hp == hp - 8
    # A forest tile beside the party hides (22, 20) and (23, 20) behind it:
    # the shot stops on its first step and nothing lands.
    ow.game_map.set_tile(21, 20, forest)
    fire([0, 0])
    assert hero.hp == hp - 8
    assert not any(step.kind == "burst" for step in ow.last_cannon_fx)
