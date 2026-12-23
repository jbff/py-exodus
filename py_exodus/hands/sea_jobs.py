"""The jobs a ship is for: digging up the Exotics on their isles, digging
on an isle to find out whether one is there, and the search for the
whirlpool. The way there, over land and sea, is Go's."""
from __future__ import annotations

from dataclasses import replace

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import ArmorType, Transport, WeaponType, sosaria_steps
from py_exodus.hands import look_round
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import SOSARIA, Chart
from py_exodus.hands.eyes import Member, Sight, letter
from py_exodus.hands.field_jobs import leg_of
from py_exodus.hands.order import Next, Order, Walk, attempt, enter
from py_exodus.special_commands import EXOTICS, NOT_HERE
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
    return _dig(order, lacking[0])


def _dig(order: Order, who: int) -> Do | Failed:
    return attempt(order, Do("o", (("other:word", "dig"), ("dig:member", str(who))), f"dig for {who}"))


def lacks(m: Member) -> list[str]:
    """The Exotics the member has not, in use or in the pack."""
    return [piece for piece in _LETTERS if not _has(m, piece)]


def _has(m: Member, piece: str) -> bool:
    return _LETTERS[piece] in getattr(m, piece) + getattr(m, f"{piece}s")


def dig_isle(order: Order, sight: Sight, chart: Chart) -> Next:
    """One dig on ``order.spot``, a square of an isle seen whole, by the
    living member ``dig`` would pick first: one who lacks both Exotics if
    any does, so what is found is told by what that member holds after. The
    game says (special_commands.do_dig): "EXOTICS!", and the square is the
    site of the piece the member now holds that it lacked (or else of the
    one it had); "NOT HERE!". Either way the square has no more to tell."""
    dug = order.memory.get("dug")
    if dug and (EXOTICS in sight.said or NOT_HERE in sight.said):
        order.memory["no_more"] = True
        who, lacked = dug
        member = sight.members[who - 1]
        if EXOTICS in sight.said:
            new = [p for p in lacked if _has(member, p)] or [p for p in _LETTERS if p not in lacked]
            order.memory["found"] = [[f"dig:{new[0]}", SOSARIA, order.spot.x, order.spot.y, 0]]
        return Done()
    way = enter(order, sight, chart)
    if way:
        return way
    site = order.spot.x, order.spot.y
    if (sight.x, sight.y) != site:
        return Walk(SOSARIA, (site,))
    lacking = {i: lacks(m) for i, m in sight.living.items()}
    who = max((i for i in lacking if lacking[i]), key=lambda i: (len(lacking[i]), -i), default=None)
    if who is None:
        return Done()  # nobody could tell what was found
    order.memory["dug"] = [who, lacking[who]]
    return _dig(order, who)


def to_the_whirlpool(order: Order, sight: Sight, chart: Chart) -> Next:
    """Ambrosia is reached once the whirlpool has taken the ship. With it in
    sight, sail at it, aimed anew at each step (a new Go for each sighting,
    so its headway is its own). Lost, it sails first to where it was last
    seen, which it drifts slowly from; then along the sea's rim loop
    (world/grounds.py), from the waypoint nearest to there.
    With no way known to the next waypoint (on water not seen), it looks
    round at sea towards it (look_round.py), and with no way known to that
    either, at the frontier at sea it has a way to."""
    if sight.map_id == MAP_NAME_TO_ID["AMBROSIA"]:
        return Done()
    seen = {(f.x, f.y) for f in sight.figures if f.name == "whirlpool"}
    here = sight.x, sight.y
    if seen:
        order.memory.pop("leg", None)
        order.memory["lost"] = list(min(seen))
        return Walk(SOSARIA, tuple(sorted(seen)), trip="whirlpool")
    lost = tuple(order.memory.get("lost", ()))
    if lost and here != lost:
        return Walk(SOSARIA, (lost,), trip="lost")
    order.memory.pop("lost", None)
    loop = WHIRLPOOL_LOOP.waypoints
    order.memory.setdefault("leg", min(range(len(loop)), key=lambda i: sosaria_steps(here, loop[i])))
    leg = leg_of(order, here, loop, frozenset(), frozenset(), waits=False)
    edge = look_round.frontier(chart, SOSARIA, Transport.SHIP, sight.seen)
    nearest = look_round.walk(sight, chart, edge)  # what is known of the sea may not reach that far yet
    return replace(leg, instead=look_round.walk(sight, chart, edge, towards=leg.goals[0], instead=nearest))
