"""The game's own data: every fact Autoplay 2.0 can need is told by someone
or something the party can reach."""
from functools import cache

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.autoplay import discovery
from py_exodus.constants import SOSARIA
from py_exodus.entities.upkeep import LINE_SELLERS, lines_sold
from py_exodus.hands.chart import BESIDE
from py_exodus.quest import clues, fill, tree
from py_exodus.quest.book import Book
from py_exodus.quest.view import DUNGEONS
from py_exodus.world.loader import load_map

CASTLE, DAWN, SNAKE = (MAP_NAME_TO_ID[name] for name in ("EXODUS", "DAWN", "SNAKE"))
#: Told by no person, pub, oracle or writing of the data: the two wizards of
#: Dawn, Lord British, the prayer at the Circle and the Time Lord.
ELSEWHERE = (
    "<DIG> CAREFULLY", Book.ISLES_SAID, "SEEK YE, THE MARK OF KINGS", "YELL 'EVOCARE'", "WAY IS LOVE, SOL, MOONS & DEATH",
)  # fmt: skip


def facts_in(line: str) -> set[str]:
    return {f for _, facts in clues.read(line) for f in facts}


@cache
def people() -> dict[int, list[tuple[set[str], bool]]]:
    """By town or castle, what each person one can stand beside tells, and
    whether that takes a key."""
    assets = AssetManager()
    assets.load_definitions()
    out = {}
    for portal in load_map(SOSARIA, assets).portals:
        mid = portal.dest_map_id
        if assets.map_defs[mid].map_type != "city" or mid in (CASTLE, DAWN):
            continue
        free, with_keys = (chart.walks(mid, {(portal.start_x, portal.start_y)}) for chart in fill.towns())
        out[mid] = said = []
        for n in load_map(mid, assets).npcs:
            beside = {(n.x + dx, n.y + dy) for dx, dy in BESIDE}
            if n.tile_name != "lord_british" and beside & set(with_keys):
                said.append((facts_in(n.conversation or ""), not beside & set(free)))
    return out


def told() -> set[str]:
    assets = AssetManager()
    assets.load_definitions()
    lines = [line for seller in LINE_SELLERS for line in lines_sold(seller).values()]
    # The Snake's fourth level has a line in the data, and no writing in the game.
    lines += [text for mid in DUNGEONS for z, text in enumerate(load_map(mid, assets).level_texts) if (mid, z) != (SNAKE, 3)]
    said = [facts for those in people().values() for facts, _ in those]
    return set().union(*said, *map(facts_in, (*lines, *ELSEWHERE)))


def test_every_fact_is_told_somewhere():
    """A fact no one tells would end the game."""
    assert told() == set(discovery.FACT_NOTES)


def test_every_fact_a_way_asks_for_can_be_heard():
    asked = {f for way in tree.load().ways.values() for f in way.knows}
    assert "search" in asked and asked <= told()


def test_nobody_out_of_reach_is_listened_to():
    """In Lord British's castle only the one behind a door has a clue."""
    assert [p for p in people()[discovery.CASTLE_MAP] if p[0]] == [({"dawn", "dawn_where"}, True)]
