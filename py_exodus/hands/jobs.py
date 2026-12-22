"""The jobs. Each looks at the picture, reads its own list from the end, and
says what is next. It never says whether that is a good idea. Those done in
towns are in town_jobs.py, those below ground in dungeon_jobs.py, those a ship
is for in sea_jobs.py, looking round in look_round.py, the visit to Ambrosia
in ambrosia_jobs.py, the Castle of Death's in castle_jobs.py, finding out
in a town in talk_jobs.py, at Dawn in dawn_jobs.py, the others in field_jobs.py.
"""
from __future__ import annotations

from collections.abc import Callable

from py_exodus.hands.ambrosia_jobs import visit
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.castle_jobs import explore_castle, insert_cards, set_out
from py_exodus.hands.chart import Chart
from py_exodus.hands.dawn_jobs import dawn_wizard
from py_exodus.hands.dungeon_jobs import drink, explore_dungeon, ignite, leave, peer, raid, touch
from py_exodus.hands.eyes import Sight
from py_exodus.hands.field_jobs import cast, go_back_in, go_home, hunt, open_cast, open_hand, rest, rest_here, rest_in, step_out, step_through
from py_exodus.hands.go import KEYS
from py_exodus.hands.look_round import explore
from py_exodus.hands.order import TRIES, Next, Order, Walk, enter
from py_exodus.hands.sea_jobs import dig, dig_isle
from py_exodus.hands.talk_jobs import oracle_line, pray, pub_line, talk
from py_exodus.hands.town_jobs import bribe, buy, pay_healer, ready, sell, share_food


def what_next(order: Order, sight: Sight, chart: Chart) -> Next:
    """What the job wants done, on a map."""
    if (order.does, order.need) in NOT_BUILT:
        return Failed("not built")
    return JOBS[order.does](order, sight, chart)


def count(order: Order, part: Do, sight: Sight, chart: Chart) -> None:
    """The last key of a command is about to be pressed. It counts as tried if
    the job would still give it: nobody has been moved since its first key.
    Asking the job again is harmless: it notes only what this sight shows."""
    if not part.trial:
        return
    tries = order.memory.setdefault("tries", {})
    tries.pop("not taken", None)
    if what_next(order, sight, chart) == part:
        tries[part.trial] = tries.get(part.trial, 0) + 1


def not_taken(order: Order, part: Do, end: Done | Failed) -> Failed | None:
    """A command ended before its last key. If the game would not take it, and
    not for the first time in a row, the job has failed."""
    if not part.trial or end == Failed("interrupted"):
        return None
    tries = order.memory.setdefault("tries", {})
    tries["not taken"] = tries.get("not taken", 0) + 1
    if tries["not taken"] < TRIES:
        return None
    return end if isinstance(end, Failed) else Failed("no question")


def _see_lord_british(order: Order, sight: Sight, chart: Chart) -> Next:
    """Everyone he will raise is raised. ``order.spot`` is a square beside him.
    To learn (``order.need``): the first he holds back asks him, once."""
    if order.need == "learn":
        asking = next((str(i) for i, m in enumerate(sight.members, 1) if m.held_back), None)
        rising = {"ask": asking} if asking and not order.memory.get("tries", {}).get("ask") else {}
    else:  # by member and level: one who is raised is asked for afresh
        rising = {f"{i}:{m.level}": str(i) for i, m in enumerate(sight.members, 1) if m.ready_to_rise}
    if not rising:
        return Done()
    tries = order.memory.get("tries", {})
    willing = [who for who in rising if tries.get(who, 0) < TRIES]
    if not willing:
        return Failed("refused")
    way = enter(order, sight, chart)
    if way:
        order.memory.pop("he", None)  # a place is new at each visit
        return way

    he = next(([f.x, f.y] for f in sight.figures if f.lord_british), None)
    if he:
        order.memory["he"] = he
        direction = KEYS.get((he[0] - sight.x, he[1] - sight.y))
        if direction:
            who = willing[0]
            return Do("t", (("talk:member", rising[who]), ("talk:direction", direction)), trial=who)
    if "he" not in order.memory:
        return Walk(sight.map_id, ((order.spot.x, order.spot.y),))
    x, y = order.memory["he"]
    return Walk(sight.map_id, tuple((x + dx, y + dy) for dx, dy in KEYS))


JOBS: dict[str, Callable[[Order, Sight, Chart], Next]] = {
    "see_lord_british": _see_lord_british,
    "buy": buy,
    "sell": sell,
    "pay_healer": pay_healer,
    "ready": ready,
    "share_food": share_food,
    "bribe": bribe,
    "cast": cast,
    "rest": rest,
    "rest_here": rest_here,
    "rest_in": rest_in,
    "hunt": hunt,
    "step_out": step_out,
    "go_home": go_home,
    "go_back_in": go_back_in,
    "open_cast": open_cast,
    "open_hand": open_hand,
    "step_through": step_through,
    "ignite": ignite,
    "peer": peer,
    "touch": touch,
    "drink": drink,
    "raid": raid,
    "explore_dungeon": explore_dungeon,
    "leave": leave,
    "dig": dig,
    "dig_isle": dig_isle,
    "set_out": set_out,
    "enter_castle": insert_cards,
    "ambrosia": visit,
    "explore": explore,
    "talk": talk,
    "pub_line": pub_line,
    "oracle_line": oracle_line,
    "pray": pray,
    "explore_castle": explore_castle,
    "dawn_wizard": dawn_wizard,
}
#: What a job is ordered for and can't do yet, as (does, need): none now. The
#: ways for such are closed to the planner (player/orders).
NOT_BUILT: frozenset[tuple[str, str]] = frozenset()
