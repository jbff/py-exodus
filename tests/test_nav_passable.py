"""The path search's per-search tile lookup (nav.passable_fn) answers as
the spelled-out rule (nav._reference_passable) on every tile of the game's
surface, town and castle maps, for each transport and each state of the
party's Marks, with parked frigates and locked doors in play."""
from __future__ import annotations

import pytest

from py_exodus.autoplay import batch, nav
from py_exodus.constants import Transport
from py_exodus.world import tile_effects
from py_exodus.world.loader import load_map

MAP_IDS = (0, 13, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)


def _maps():
    am = batch._assets()
    out = []
    for mid in MAP_IDS:
        try:
            out.append(load_map(mid, am))
        except Exception:  # a map id this build does not have
            continue
    return out


def _party(game_map, marks: str):
    party = batch.build_party()
    for m in party.members:
        if marks == "all":
            m.marks = [1, 1, 1, 1]
        elif marks == "one":
            m.marks = [0, 0, 0, 0]
    if marks == "one":
        party.members[1].marks = [0, 1, 0, 1]
    # Frigates parked on this map: on water and on land, where walkable
    # and unwalkable tiles are, so both kinds of answer are exercised.
    party.objects_map_id = game_map.id
    w, h = game_map.width, game_map.height
    party.dynamic_objects = [
        {"tile": "frigate", "x": x, "y": y}
        for x, y in ((3, 3), (w // 2, h // 2), (w - 2, 1), (5, h - 3), (10, 10))
    ]
    return party


@pytest.mark.parametrize("marks", ["none", "one", "all"])
def test_lookup_answers_as_the_rule_on_every_tile(pygame_setup, marks):
    maps = _maps()
    assert len(maps) >= 10
    checked = 0
    for game_map in maps:
        party = _party(game_map, marks)
        has_fire = any(not m.is_dead() and m.marks[1] > 0 for m in party.members)
        has_force = tile_effects.all_members_mark_of_force(party)
        for transport in (Transport.FOOT, Transport.HORSE, Transport.SHIP, "ship"):
            for doors in (False, True):
                fast = nav.passable_fn(game_map, transport, party, doors)
                for y in range(game_map.height):
                    for x in range(game_map.width):
                        want = nav._reference_passable(
                            game_map, x, y, transport, party, doors, has_fire, has_force
                        )
                        assert fast(x, y) == want, (game_map.id, x, y, transport, doors)
                        checked += 1
    assert checked > 100_000


def test_lookup_without_a_party(pygame_setup):
    game_map = _maps()[0]
    fast = nav.passable_fn(game_map, Transport.FOOT, None)
    for y in range(game_map.height):
        for x in range(game_map.width):
            assert fast(x, y) == nav._reference_passable(
                game_map, x, y, Transport.FOOT, None, False, False, False
            )
