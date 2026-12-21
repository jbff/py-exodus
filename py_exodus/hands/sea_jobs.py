"""The jobs a ship is for: digging up the Exotics on their isles. The way
there, over land and sea, is Go's."""
from __future__ import annotations

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import ArmorType, WeaponType, sosaria_steps
from py_exodus.hands.answers import Do, Done
from py_exodus.hands.chart import SOSARIA, Chart
from py_exodus.hands.eyes import Member, Sight, letter
from py_exodus.hands.field_jobs import leg_of
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.world.grounds import WHIRLPOOL_LOOP

#: The Exotic's letter, by what the order's need names after its colon
#: ("exotic:weapon"): a ``Member``'s own words for what is in use, and with
#: an "s" for the pack.
_LETTERS = {"weapon": letter(WeaponType, WeaponType.EXOTIC), "armour": letter(ArmorType, ArmorType.EXOTIC)}


def dig(order: Order, sight: Sight, chart: Chart) -> Next:
    """Every living member has the Exotic the order's need names, in use or
    in the pack, from the site ``order.spot``: each who lacks it digs, one
    member a command. A dig is a turn, but no pass: under fire they dig on."""
    piece = order.need.rpartition(":")[2]
    lacking = [i for i, m in sight.living.items() if not _has(m, piece)]
    if not lacking:
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    site = order.spot.x, order.spot.y
    if (sight.x, sight.y) != site:
        return Walk(SOSARIA, (site,))
    who = str(lacking[0])
    return attempt(order, Do("o", (("other:word", "dig"), ("dig:member", who)), f"dig for {who}"))


def _has(m: Member, piece: str) -> bool:
    return _LETTERS[piece] in getattr(m, piece) + getattr(m, f"{piece}s")


def to_the_whirlpool(order: Order, sight: Sight, chart: Chart) -> Next:
    """Ambrosia is reached once the whirlpool has taken the ship. With it in
    sight, sail at it, aimed anew at each step (a new Go for each sighting,
    so its headway is its own); else along the sea's rim loop
    (world/grounds.py), from the waypoint nearest to where it was lost."""
    if sight.map_id == MAP_NAME_TO_ID["AMBROSIA"]:
        return Done()
    seen = {(f.x, f.y) for f in sight.figures if f.name == "whirlpool"}
    if seen:
        order.memory.pop("leg", None)
        return Walk(SOSARIA, tuple(sorted(seen)), trip="whirlpool")
    loop, here = WHIRLPOOL_LOOP.waypoints, (sight.x, sight.y)
    order.memory.setdefault("leg", min(range(len(loop)), key=lambda i: sosaria_steps(here, loop[i])))
    return leg_of(order, here, loop, frozenset(), frozenset(), waits=False)
