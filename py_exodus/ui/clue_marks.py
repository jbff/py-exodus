"""The boxes on the notebook's Quest page (user, 2026-12-28): a clue that
sends the party somewhere is ticked once it has been followed up, and says
how far it is when it is half done. Display only.

Every mark is worked out when the notebook is opened, from the notebook and
the party. It tells nothing the party has not learned: what is left is said
only of those it has seen, and never how many. A clue that only tells
something has no box.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from py_exodus.autoplay import discovery, map_memory, town_folk
from py_exodus.autoplay.dungeon_knowledge import LEVELS, level_seen_count
from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import SOSARIA, ArmorType, WeaponType
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS

OPEN, HALF, DONE = "open", "half", "done"
#: Stands for a small tick in a note: the notebook draws it, whatever the font.
TICK = "✓"

DAWN, FIRE, EXODUS = (MAP_NAME_TO_ID[name] for name in ("DAWN", "FIRE", "EXODUS"))
DEVIL_GUARD, MONTOR_EAST, MONTOR_WEST = (MAP_NAME_TO_ID[name] for name in ("DEVIL", "MONTOR_E", "MONTOR_W"))
#: The clues about a town: who is there is to be heard. Each town with the
#: short name a note has for it, where the clue is about more than one.
TOWNS: dict[str, dict[int, str]] = {
    "montors": {MONTOR_EAST: "East", MONTOR_WEST: "West"},
    "devil_guard": {DEVIL_GUARD: ""},
    "exotics_dawn": {DAWN: ""},
}
#: The clues about someone who knows something: what they tell.
TOLD = {"jester": "dawn_where", "time_lord": "card_order", "pray": "evocare", "circle": "evocare"}
#: A fact of any of these, and the party knows there are four cards.
_FOUR_CARDS = ("card_names", "insert", "card_order")


class Mark(NamedTuple):
    state: str = OPEN
    note: str = ""  # what is done, or left


def _so_far(done: bool, begun: bool, note: str = "") -> Mark:
    return Mark(DONE) if done else Mark(HALF, note) if begun else Mark()


def been_in(nb: dict, map_id: int) -> bool:
    """The party has been inside the town, the castle or on Ambrosia."""
    return map_id in nb.get("visited", ()) or bool(map_memory.seen_hex(nb, map_id)) or map_memory.is_mapped(nb, map_id)


def _town(party: Any, nb: dict, map_id: int, assets: Any) -> Mark:
    from py_exodus.world.loader import load_map

    if not been_in(nb, map_id):
        return Mark()
    gate = next(p for p in assets.map_defs[SOSARIA].portals if p.dest_map_id == map_id)
    left = town_folk.left(party, nb, map_id, load_map(map_id, assets), (gate.start_x, gate.start_y))
    for still, note in (
        (left.people, "someone's still to be heard"),
        (left.shut_in, "someone's still behind a door"),
        (left.unseen, "not all of it seen yet"),
    ):
        if still:
            return Mark(HALF, note)
    return Mark(DONE)


def _towns(party: Any, nb: dict, towns: dict[int, str], assets: Any) -> Mark:
    marks = {name: _town(party, nb, map_id, assets) for map_id, name in towns.items()}
    if len(marks) == 1:
        return next(iter(marks.values()))
    if all(m.state == OPEN for m in marks.values()):
        return Mark()
    notes = (f"{name} {TICK}" if m.state == DONE else f"{name}: {m.note or 'not been there yet'}" for name, m in marks.items())
    return _so_far(all(m.state == DONE for m in marks.values()), True, ", ".join(notes))


def _kings(members: list[Any]) -> Mark:
    have = sum(1 for m in members if m.marks[MARK_SLOTS.index("kings")] > 0)
    return _so_far(bool(members) and have == len(members), have > 0, f"{have} of {len(members)} have it")


def _cards(nb: dict, members: list[Any]) -> Mark:
    held = [name for i, name in enumerate(CARD_SLOTS) if any(m.cards[i] > 0 for m in members)]
    all_known = any(discovery.has(nb, fact) for fact in _FOUR_CARDS)
    return _so_far(len(held) == len(CARD_SLOTS) and all_known, bool(held), ", ".join(f"{name.capitalize()} {TICK}" for name in held))


def _exotics(nb: dict, members: list[Any]) -> Mark:
    dug = {site[2] for site in nb.get("dig_sites", ()) if len(site) > 2}
    if any(m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) for m in members):
        dug.add("weapon")
    if any(m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) for m in members):
        dug.add("armour")
    return _so_far(len(dug) == 2, bool(dug), ", ".join(f"{kind.capitalize()} {TICK}" for kind in sorted(dug)))


def marks(party: Any, nb: dict, assets: Any) -> dict[str, Mark]:
    """The box of each clue the party has heard that has one, by its fact."""
    members = list(party.members)
    fire = level_seen_count(nb, FIRE, LEVELS - 1) > 0
    ambrosia = been_in(nb, map_memory.AMBROSIA) or any(any(m.cards) for m in members)
    ways = {
        **{fact: lambda towns=towns: _towns(party, nb, towns, assets) for fact, towns in TOWNS.items()},
        **{fact: lambda told=told: _so_far(discovery.has(nb, told), False) for fact, told in TOLD.items()},
        "dawn_where": lambda: _so_far(been_in(nb, DAWN), False),
        "ambrosia": lambda: _so_far(ambrosia, False),
        "snake": lambda: _so_far(been_in(nb, EXODUS), False),
        "fire_dungeon": lambda: _so_far(fire, str(FIRE) in nb.get("dseen", {}), "been in, not to the bottom yet"),
        "mark_kings": lambda: _kings(members),
        "search": lambda: _cards(nb, members),
        "dig_isles": lambda: _exotics(nb, members),
    }
    return {fact: ways[fact]() for fact in nb.get("facts", ()) if fact in ways}
