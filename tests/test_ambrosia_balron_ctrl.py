"""Every Ambrosia monster carries LairWare's control byte 0xC0 (MONS 421):
close in and attack, no talk link. Slot 15's balron had 0xC5."""
import json
from pathlib import Path

MAP = Path(__file__).resolve().parents[1] / "assets" / "maps" / "ambrosia.json"


def test_every_ambrosia_monster_is_0xc0() -> None:
    npcs = [n for n in json.loads(MAP.read_text())["npcs"] if n["tile"]]
    assert npcs
    assert {n["ctrl"] for n in npcs} == {0xC0}
