"""Perinian Depths level 4, (15,6): empty floor, as on the C64 (MAPQ), not
LairWare's lone gremlins. The level's four mirrored quarters all have floor
in that spot (user ruling 2026-12-02)."""
import json
from pathlib import Path


def test_perinian_level_4_cell_15_6_is_floor():
    tiles = json.loads(Path("assets/maps/perinian.json").read_text())["tiles"]
    assert tiles[3][6][15] == 0
    assert tiles[3][6][1] == 0  # its mirror in the pit-trap quarter
