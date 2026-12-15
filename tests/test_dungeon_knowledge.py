"""Discovery mode in the dungeons (autoplay/dungeon_knowledge.py): the
party knows what it has seen, learns fixtures by use, and clears levels by
strength (user decisions 2026-12-12)."""
from __future__ import annotations

from py_exodus.autoplay import batch
from py_exodus.autoplay import dungeon_knowledge as dk
from py_exodus.constants import Direction
from py_exodus.world.map import DungeonMap, DungeonTile

W, F = DungeonTile.WALL, DungeonTile.NOTHING


def _dmap(corridor=range(1, 11), row=5) -> DungeonMap:
    """All rock but one east-west corridor on level 1."""
    tiles = [[[W] * 16 for _ in range(16)] for _ in range(8)]
    for x in corridor:
        tiles[0][row][x] = F
    return DungeonMap(id=15, tiles=tiles)


def _see(nb, dmap, x, y, facing, lit=True):
    cells = dk.look(dmap, x, y, 0, facing, lit=lit)
    dk.record_sight(nb, 15, 0, cells)
    return cells


def test_sight_runs_down_the_corridor_and_stops_at_a_wall():
    dmap = _dmap()
    cells = dk.look(dmap, 1, 5, 0, Direction.EAST)
    assert {(x, 5) for x in range(1, 8)} <= cells  # six ahead
    assert (8, 5) not in cells
    assert (2, 4) in cells and (2, 6) in cells  # a side cell each way
    dmap.tiles[0][5][4] = W
    cells = dk.look(dmap, 1, 5, 0, Direction.EAST)
    assert (4, 5) in cells and (5, 5) not in cells


def test_in_the_dark_only_the_cell_underfoot_is_seen():
    cells = dk.look(_dmap(), 3, 5, 0, Direction.EAST, lit=False)
    assert cells == {(3, 5)}


def test_the_known_map_is_rock_where_nothing_was_seen():
    dmap = _dmap()
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    known = dk.known_map(dmap, nb, 15)
    assert known.get_tile(5, 5, 0) == F
    assert known.get_tile(9, 5, 0) == W  # real floor, never seen


def test_a_trap_looks_like_floor_even_straight_ahead():
    """User ruling 2026-12-15 (the C64 and LairWare draw nothing there)."""
    dmap = _dmap()
    dmap.tiles[0][5][4] = DungeonTile.PIT_TRAP
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == F  # it can catch the party


def test_a_trap_is_found_by_springing_it_and_kept_off_the_next_visit():
    from types import SimpleNamespace

    dmap = _dmap()
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    dk.learn_traps(nb, 15, SimpleNamespace(sprung=[(4, 5, 0)], gremlins_met=[]))
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == F  # sprung: gone this visit
    dmap.tiles[0][5][4] = dmap.tiles[0][5][6] = DungeonTile.PIT_TRAP  # the next visit
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == DungeonTile.PIT_TRAP
    raid = dk.without_unknown_traps(dmap, nb, 15)
    assert raid.get_tile(4, 5, 0) == DungeonTile.PIT_TRAP
    assert raid.get_tile(6, 5, 0) == F  # not found yet
    assert dmap.tiles[0][5][6] == DungeonTile.PIT_TRAP  # the real map is untouched


def test_gremlins_are_learned_by_meeting_them():
    """Seed 58872 was robbed 724 times on one tile (2026-12-15)."""
    from types import SimpleNamespace

    dmap = _dmap()
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    dk.learn_traps(nb, 15, SimpleNamespace(sprung=[], gremlins_met=[(4, 5, 0)]))
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == F  # gone this visit
    dmap.tiles[0][5][4] = dmap.tiles[0][5][6] = DungeonTile.GREMLINS  # the next
    known = dk.known_map(dmap, nb, 15)
    assert known.get_tile(4, 5, 0) == DungeonTile.GREMLINS
    assert known.get_tile(6, 5, 0) == F  # not met yet


def _clearing(dmap, nb_extra, at, facing=Direction.EAST):
    """A strong party clearing dungeon 15, standing at ``at``."""
    from types import SimpleNamespace

    from py_exodus.autoplay import discovery
    from py_exodus.autoplay.controller import AutoPlayController

    party = batch.build_party()
    party.discovery_active = True
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.food, m.torches = 15, 900, 3
        m.hp = m.max_hp
    nb["places"] = list(dk.DUNGEONS)
    nb.update(nb_extra)
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._emit_key = lambda _sm, key: key
    ctrl._screen_map_id = lambda *_a: 15
    ctrl._disc_dungeon_name = lambda *_a: "Dardin's Pit"
    x, y, z = at
    st = SimpleNamespace(x=x, y=y, z=z, dir=facing, is_torch_on=True)
    screen = SimpleNamespace(state=st, party=party, gem_view_active=False, text_log=None)
    return ctrl, screen, party, nb


def test_a_clearing_party_walks_round_gremlins_it_has_met():
    import pygame

    dmap = _dmap()
    for x in range(1, 6):  # a way round, one row down
        dmap.tiles[0][6][x] = F
    dmap.tiles[0][5][2] = DungeonTile.GREMLINS
    dmap.tiles[0][5][5] = DungeonTile.CHEST
    ctrl, screen, party, nb = _clearing(dmap, {}, (1, 5, 0))
    for y in range(16):
        dk.record_sight(nb, 15, 0, {(x, y) for x in range(16)})
    assert ctrl._disc_clear(None, screen, dmap, party, F) == pygame.K_UP  # not met: straight on
    dk.learn_spot(nb, 15, 2, 5, 0, DungeonTile.GREMLINS)
    assert ctrl._disc_clear(None, screen, dmap, party, F) == pygame.K_RIGHT


def test_a_gem_view_is_noted_on_a_cleared_level_too():
    """Seed 91334 spent 400,000 steps peering at a level it had cleared."""
    ctrl, screen, party, nb = _clearing(_dmap(), {"dcleared": [[15, 1]], "peering": 15}, (1, 5, 1))
    screen.gem_view_active = True
    ctrl._disc_peer_dungeon(None, screen, party)
    assert dk.level_peered(nb, 15, 1)
    assert "peering" not in nb


def test_fountains_and_marks_look_alike_until_used():
    dmap = _dmap()
    dmap.tiles[0][5][3] = DungeonTile.FOUNTAIN_HEAL
    dmap.tiles[0][5][5] = DungeonTile.MARK_FIRE
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    known = dk.known_map(dmap, nb, 15)
    assert known.get_tile(3, 5, 0) == DungeonTile.FOUNTAIN_UNTYPED
    assert known.get_tile(5, 5, 0) == DungeonTile.MARK
    assert {(3, 5, 0), (5, 5, 0)} <= dk.targets(known, nb, 15, 0)
    assert dk.learn_spot(nb, 15, 3, 5, 0, DungeonTile.FOUNTAIN_HEAL)
    assert not dk.learn_spot(nb, 15, 3, 5, 0, DungeonTile.FOUNTAIN_HEAL)
    known = dk.known_map(dmap, nb, 15)
    assert known.get_tile(3, 5, 0) == DungeonTile.FOUNTAIN_HEAL
    assert (3, 5, 0) not in dk.targets(known, nb, 15, 0)


def test_a_secret_door_is_a_wall_until_a_gem_shows_it():
    dmap = _dmap()
    dmap.tiles[0][5][4] = DungeonTile.SECRET_DOOR
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == W
    nb["peered"] = [[15, 0]]
    assert dk.known_map(dmap, nb, 15).get_tile(4, 5, 0) == DungeonTile.SECRET_DOOR


def test_the_edge_of_what_was_seen_is_where_to_go_next():
    dmap = _dmap()
    nb: dict = {}
    _see(nb, dmap, 1, 5, Direction.EAST)
    goals = dk.targets(dk.known_map(dmap, nb, 15), nb, 15, 0)
    assert (7, 5, 0) in goals  # the far end: (8, 5) not seen
    _see(nb, dmap, 10, 5, Direction.WEST)
    _see(nb, dmap, 1, 5, Direction.WEST)
    _see(nb, dmap, 10, 5, Direction.EAST)
    assert dk.targets(dk.known_map(dmap, nb, 15), nb, 15, 0) == set()


def test_clearing_goes_deeper_as_the_party_levels():
    party = batch.build_party()
    for lv, depth in ((1, -1), (2, -1), (3, 1), (6, 2), (9, 4), (15, 7), (25, 7)):
        for m in party.members:
            m.level = lv
        assert dk.clear_depth(party) == depth


def test_a_visit_with_nothing_left_clears_the_levels_seen():
    dmap = _dmap()
    nb: dict = {"places": [15]}
    _see(nb, dmap, 1, 5, Direction.EAST)
    assert dk.clearable(nb, 15, 1)
    assert dk.finish_visit(nb, 15, 1) == [0]  # level 2 was never reached
    assert dk.level_cleared(nb, 15, 0) and not dk.clearable(nb, 15, 1)
    assert dk.clearable(nb, 15, 2)  # stronger, it comes back deeper
    assert not dk.all_cleared(nb)


def test_raids_go_over_known_ground():
    """User 2026-12-14: a raid is a deliberate reharvest of a dungeon the
    party has gone through down to the raid's depth; all seven cleared, any."""
    party = batch.build_party()
    party.discovery_active = True
    party.discovery = {"dexhausted": {str(m): 7 for m in dk.DUNGEONS[:-1]}}
    last = dk.DUNGEONS[-1]
    assert not dk.raids_allowed(party)  # which dungeon not said: not yet
    assert dk.raids_allowed(party, dk.DUNGEONS[0], 6)
    party.discovery["dexhausted"][str(last)] = 2
    assert dk.raids_allowed(party, last, 2) and not dk.raids_allowed(party, last, 3)
    assert not dk.raids_allowed(party, last)  # the whole dungeon: not yet
    party.discovery["dexhausted"][str(last)] = 7
    assert dk.raids_allowed(party)
    party.discovery_active = False
    party.discovery = {}
    assert dk.raids_allowed(party)  # the walkthrough raids as before


def test_no_way_down_found_waits_for_a_gem():
    dmap = _dmap()
    party = batch.build_party()
    for m in party.members:
        m.level, m.gems = 9, 0  # clears down to level 5
    nb: dict = {"places": [15]}
    party.discovery = nb
    _see(nb, dmap, 1, 5, Direction.EAST)
    depth = dk.clear_depth(party)
    assert dk.stuck_level(nb, 15, depth) == 0  # a secret door, maybe
    nb["dstuck"] = {"15": 0}
    dk.finish_visit(nb, 15, 0)
    assert dk.waits_for_gem(nb, 15) and dk.clearable(nb, 15, depth)
    assert dk.clear_target(party, nb) is None  # not without a gem
    party.members[0].gems = 1
    assert dk.clear_target(party, nb) == 15
    nb["peered"] = [[15, 0]]  # the gem showed the level: no longer stuck
    assert not dk.waits_for_gem(nb, 15) and dk.stuck_level(nb, 15, depth) is None


def test_a_discovery_raid_takes_the_known_tier():
    """A tier not gone through gives way to a shallower one that is."""
    from py_exodus.autoplay import dungeon_raid as dr

    party = batch.build_party()
    for m in party.members:
        m.level = 12
        m.marks[0] = 1
    living = [m for m in party.members if not m.is_disabled()]
    want = dr._tier_for(party, living)
    party.discovery_active = True
    party.discovery = {"dexhausted": {}}
    import py_exodus.autoplay.dungeon_raid as mod
    orig = mod.all_own_exotics
    mod.all_own_exotics = lambda _m: True
    try:
        assert dr.select_raid_tier(party) is None  # nothing gone through
        party.discovery["dexhausted"][str(dr.DARDIN_MAP_ID)] = dr.TIER_SHALLOW.max_z
        got = dr.select_raid_tier(party)
        assert got is dr.TIER_SHALLOW or got is want
        party.discovery_active = False
        assert dr.select_raid_tier(party) is want  # the walkthrough as before
    finally:
        mod.all_own_exotics = orig


def test_the_dungeon_set_out_for_is_kept():
    """User trace 2026-12-14: the nearest dungeon to clear, worked out afresh
    each step, flipped between two outside Britain (one by foot, one by
    ship) for ~830 turns. The one set out for is kept while it has levels
    left."""
    from py_exodus.autoplay import discovery

    party = batch.build_party()
    for m in party.members:
        m.level = 10
    nb = discovery.new_notebook()
    nb["places"] = list(dk.DUNGEONS)
    a, b = dk.DUNGEONS[0], dk.DUNGEONS[1]
    nearest = dk.clear_target(party, nb)
    other = b if nearest == a else a
    assert dk.clear_target(party, nb, keep=other) == other
    nb.setdefault("dexhausted", {})[str(other)] = 7  # nothing left there
    assert dk.clear_target(party, nb, keep=other) == nearest
