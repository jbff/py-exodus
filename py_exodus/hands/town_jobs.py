"""The jobs done in towns: buying, selling, the healer, what the party
does with its own food and gear, and bribing a guard."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from functools import partial

from py_exodus.entities.gear import to_buy
from py_exodus.entities.upkeep import FOOD, equal_share, kept_for_the_dead, lacking, piece_prices, rations_to_buy, spare_for_each, with_spare
from py_exodus.hands.answers import Do, Done, Failed
from py_exodus.hands.chart import Chart, Square
from py_exodus.hands.eyes import GUARD, Member, Sight
from py_exodus.hands.followers import round_them
from py_exodus.hands.gear import best_of, hand_on, prices, ranked
from py_exodus.hands.go import KEYS, NO_HEADWAY, in_the_way
from py_exodus.hands.order import Next, Order, Walk, attempt, forget_served
from py_exodus.hands.route import find
from py_exodus.hands.shops import SERVICES, SMITHS, SUPPLIES, join_gold, visit
from py_exodus.screens.final import EXODUS_MAP_ID
from py_exodus.special_commands import BRIBE


def buy(order: Order, sight: Sight, chart: Chart) -> Next:
    """``order.need`` from the shop at ``order.spot``; and, while the party
    is in that town, what else it is to buy there, as far as that goes."""
    row = _BUYING.get((order.shop, order.need))
    turn = row(order, sight, chart) if row else Failed("not built")
    if turn == Done() and sight.map_id == order.spot.map_id:
        for need, amount in order.also:
            more = _BUYING[order.shop, need](replace(order, need=need, amount=amount), sight, chart)
            if not isinstance(more, (Done, Failed)):
                return more
    return turn


def _at_the_counter(serving: Next) -> bool:
    return isinstance(serving, Do) and serving.key == "t"


def _paying(order: Order, sight: Sight, serving: Next) -> Next:
    """``serving``, with the gold in hand noted at the counter: less than
    this at a later look, and it was paid (``_out_of_gold``)."""
    if _at_the_counter(serving):
        order.memory["purse"] = sight.gold
    return serving


def _out_of_gold(order: Order, sight: Sight) -> Done | Failed:
    """The gold has run out: done if any was paid at this counter, else failed."""
    return Done() if sight.gold < order.memory.get("purse", 0) else Failed("no gold")


def _buy_food(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living holds ``order.amount``, as the planner measures it
    (entities/upkeep ``lacking``): the planner sets how much, from the gold it may
    spend. Who is short buys what they lack and a spare ration, through
    themselves; the dead cannot trade. With the gold run out it is done, if
    any was paid at this counter, as at a healer's (``pay_healer``)."""
    short = {i: lack for i, m in sight.living.items() if (lack := lacking(m.food, order.amount))}
    if not short:
        return Done()
    if not sight.gold:
        return _out_of_gold(order, sight)
    who = min(short, key=lambda i: sight.living[i].food)  # the hungriest first
    price = piece_prices()[FOOD]
    rations = min(spare_for_each(short[who]), sight.gold // price)  # and a spare: they eat on
    asked = (("shop:rations", str(rations)),)
    return _paying(order, sight, visit(order, sight, chart, who, rations * price, asked, f"{rations} food for {who}"))


def _buy_rations(order: Order, sight: Sight, chart: Chart) -> Next:
    """The party holds ``order.amount`` in all, the dead included: food to
    share with those about to be raised. The order's spare is bought too, to
    be eaten on the way to the healer."""
    held = sum(m.food for m in sight.members)
    if held >= order.amount:
        return Done()
    if not sight.gold:
        return Failed("no gold")
    living, wanted = sight.living, with_spare(order.amount, order.spare)
    price = piece_prices()[FOOD]
    rations = min(rations_to_buy(wanted, held, len(living)), sight.gold // price)
    speaker = max(living, key=lambda i: living[i].gold)
    return visit(order, sight, chart, speaker, rations * price, (("shop:rations", str(rations)),), f"{rations} food")


def _buy_supplies(order: Order, sight: Sight, chart: Chart) -> Next:
    """The party holds ``order.amount`` in all, the dead included; of what
    stops time, the spell counts too."""
    lot = SUPPLIES[order.shop, order.need]
    held = {i: getattr(m, lot.held) for i, m in enumerate(sight.members, 1)}
    lacking = order.amount - (sight.time_stops if order.need == "time_stops" else sum(held.values()))
    if lacking <= 0:
        return Done()
    lots = min(-(-lacking // lot.size), sight.gold // lot.price)
    if not lots:
        return Failed("no gold")
    living = sight.living
    speaker = min(living, key=lambda i: (held[i], -living[i].gold))  # who has room for it
    asked = (("shop:item", lot.letter), ("shop:more", "y")) * lots
    return visit(order, sight, chart, speaker, lots * lot.price, asked[:-1], f"{lacking} {order.need}")


def _buy_gear(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living uses something: the best in their pack, or else the
    cheapest piece there is."""
    smith = SMITHS[order.shop]
    bare = {i: m for i, m in sight.living.items() if smith.used(m) == "a"}
    if not bare:
        return Done()
    better = use_best(order, bare, order.shop)
    if better:
        return better
    piece, price = min(prices(order.shop).items(), key=lambda sold: sold[1])  # one every class may use
    if sight.gold < price:
        return Failed("no gold")
    wearer = min(bare)
    asked = ("shop:list", "n"), ("shop:buy_sell", "b"), ("shop:item", piece)
    return visit(order, sight, chart, wearer, price, asked, f"{order.shop} for {wearer}")


def _buy_better(order: Order, sight: Sight, chart: Chart) -> Next:
    """The best piece the gold buys, beyond what is kept for the dead,
    for whom it betters most; each uses their best first. Done: the gold
    buys nobody anything better."""
    better = use_best(order, sight.living, order.shop)
    if better:
        return better
    smith, rank, sold = SMITHS[order.shop], ranked(order.shop).index, prices(order.shop)
    members = {i: (smith.allowed(m), best_of(order.shop, m)) for i, m in sight.living.items()}
    pick = to_buy(rank, sold, members, spendable(sight))
    if pick is None:
        return Done()
    who, piece = pick
    asked = ("shop:list", "n"), ("shop:buy_sell", "b"), ("shop:item", piece)
    return visit(order, sight, chart, who, sold[piece], asked, f"{piece} for {who}")


_BUYING = {
    ("grocer", "food"): _buy_food,
    ("grocer", "rations"): _buy_rations,
    **dict.fromkeys(SUPPLIES, _buy_supplies),
    ("weapons", "armed"): _buy_gear,
    ("armour", "armoured"): _buy_gear,
    ("weapons", "outfitted:weapons"): _buy_better,
    ("armour", "outfitted:armour"): _buy_better,
}


def sell(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living has a piece to spare that the smith deals in: they use
    their best, hand on what helps another, and sell the others."""
    smith = SMITHS.get(order.shop)
    if not smith or order.need != "gold":
        return Failed("not built")
    better = _use_well(order, sight, order.shop)
    if better:
        return better
    for i, m in sight.living.items():
        spare = [piece for piece in smith.pack(m) if piece in smith.deals_in]
        if spare:
            first, *others = spare
            asked = ("shop:list", "n"), ("shop:buy_sell", "s"), ("shop:sell_item", first)
            asked += tuple(("shop:sell_again", piece) for piece in others)
            return visit(order, sight, chart, i, 0, asked, f"{''.join(spare)} of {i}")
    return Done()


def pay_healer(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody lacks ``order.need``. One is served at a visit: who needs it
    most of those there is gold for, or else the first in the party. With
    the gold run out it is done, if any was paid at this counter: the others
    are another errand's, which the planner packs anew."""
    services = SERVICES.get((order.shop, order.need))
    if not services:
        return Failed("not built")
    lacks = {
        (i, s): lack
        for i, m in enumerate(sight.members, 1) for s in services if (lack := s.lack(m, order.amount))
    }
    trials = {(i, s): f"{s.number} for {i}" for i, s in lacks}
    forget_served(order, trials.values())
    if not lacks:
        return Done()
    paid = [(i, s) for i, s in lacks if s.price <= sight.gold]
    if not paid:
        return _out_of_gold(order, sight)
    who, service = max(paid, key=lambda p: (lacks[p], -sight.members[p[0] - 1].hp))  # of two as badly off, the weaker
    living = sight.living
    speaker = max(living, key=lambda i: living[i].gold)
    asked = ("shop:item", service.number), ("shop:who", str(who)), ("shop:confirm", "y")
    serving = _paying(order, sight, visit(order, sight, chart, speaker, service.price, asked, trials[who, service]))
    return (_at_the_counter(serving) and fed_first(order, sight)) or serving


def ready(order: Order, sight: Sight, chart: Chart) -> Next:
    """Each of the living uses the best they carry, and nobody has a spare
    that would help another."""
    return next((better for shop in SMITHS if (better := _use_well(order, sight, shop))), Done())


def _use_well(order: Order, sight: Sight, shop: str) -> Do | Failed | None:
    """The shop's kind of gear: everyone uses their best, then what helps
    another is handed on. None: all that is done."""
    better = use_best(order, sight.living, shop, sight.map_id == EXODUS_MAP_ID)
    gift = hand_on(sight, shop)
    if better or not gift:
        return better
    (giver, taker, piece), smith = gift, SMITHS[shop]
    asked = ("hand:from", str(giver)), ("hand:to", str(taker)), ("hand:what", smith.kind), (smith.hand_which, piece)
    return attempt(order, Do("h", asked, f"{smith.hand_which} {piece} from {giver} to {taker}"))


def use_best(order: Order, members: dict[int, Member], shop: str, castle: bool = False) -> Do | Failed | None:
    """The first of the members who has a better piece than the one in use
    takes it; ``castle``: better in the Castle of Death. None: nobody has."""
    smith = SMITHS[shop]
    for i, m in members.items():
        best = best_of(shop, m, castle)
        if best != smith.used(m):
            asked = (smith.who, str(i)), (smith.which, best)
            return attempt(order, Do(smith.key, asked, f"{smith.which} {best} for {i}"))
    return None


def share_food(order: Order, sight: Sight, chart: Chart) -> Next:
    """Nobody living is more than one ration short of an equal share of all
    the party carries, or without any. The dead need none."""
    return _share_out(order, sight, sight.living) or Done()


def fed_first(order: Order, sight: Sight) -> Do | Failed | None:
    """The last step before someone is raised: an equal share for the dead
    too, who come back with no hit points and die again of hunger. The hungry
    raise nobody: the share would leave them under the order's starving
    line. None: the dead have theirs, or nobody is to be raised."""
    if order.need != "alive":
        return None
    everyone = dict(enumerate(sight.members, 1))
    starving = _equal_share(sight, len(everyone)) < order.starving
    return Failed("too little food") if starving else _share_out(order, sight, everyone)


def _share_out(order: Order, sight: Sight, eaters: dict[int, Member]) -> Do | Failed | None:
    """The next gift towards an equal share for the eaters of all the party
    carries. None: they have it."""
    members = dict(enumerate(sight.members, 1))
    share = _equal_share(sight, len(eaters))
    hungriest = min(eaters, key=lambda i: eaters[i].food)
    short = share - eaters[hungriest].food
    if short <= bool(eaters[hungriest].food):
        return None
    over = {i: m.food - (share if i in eaters else 0) for i, m in members.items()}
    giver = max(over, key=over.__getitem__)
    food = str(min(short, over[giver]))
    answers = ("hand:from", str(giver)), ("hand:to", str(hungriest)), ("hand:what", "f"), ("hand:amount", food)
    trial = f"{food} of {sum(m.food for m in sight.members)} food from {giver} to {hungriest}"
    return attempt(order, Do("h", answers, trial))


def bribe(order: Order, sight: Sight, chart: Chart) -> Next:
    """The guard in the way to ``order.spot`` is gone from his square, beside
    the party. If the spot is on another map, or there is none (the party is
    shut in), the way is out of the town."""
    guards = [(f.x, f.y) for f in sight.figures if f.name == GUARD]
    if "guard" not in order.memory:
        beside = [(x, y) for x, y in guards if (x - sight.x, y - sight.y) in KEYS]
        if not beside:
            return Failed("not there")
        spot = order.spot
        goals = [(spot.x, spot.y)] if spot and spot.map_id == sight.map_id else chart.ways_out(sight.map_id)
        chosen = in_our_way(beside, goals, sight, chart)
        if not chosen:
            return Failed("no way")
        order.memory["guard"] = list(chosen)
    x, y = order.memory["guard"]
    direction = KEYS.get((x - sight.x, y - sight.y))
    if not direction:  # the party was moved
        return Failed("not there")
    if (x, y) not in guards:
        return Done()
    return pay_off(order, sight, direction)


_BRIBE = "bribe at "  # the trial of one, and the guard's square


def _bribe_at(at: Square) -> str:
    return f"{_BRIBE}{at[0]},{at[1]}"


def forget_paid(order: Order, guards: Collection[Square]) -> None:
    """A bribe that took a guard away counts no more as a try: only those
    for the squares where one of the ``guards`` stands are kept."""
    forget_served(order, {_bribe_at(at) for at in guards}, _BRIBE)


def pay_off(order: Order, sight: Sight, direction: str) -> Do | Failed:
    """The bribe for the guard in ``direction``, beside the party, from a
    member who has it, the others' gold joined to them if need be. The trial
    is for the guard on that square: one who stays was tried in vain."""
    living = sight.living
    dx, dy = next(way for way, key in KEYS.items() if key == direction)
    speaker = next((i for i, m in living.items() if m.gold >= BRIBE), min(living))
    asked = ("other:word", "bribe"), ("bribe:member", str(speaker)), ("bribe:direction", direction)
    bribing = attempt(order, Do("o", asked, _bribe_at((sight.x + dx, sight.y + dy))))
    if isinstance(bribing, Failed):
        return bribing
    if sight.gold < BRIBE:
        return Failed("no gold")
    return join_gold(order, sight, speaker, BRIBE) or bribing


def past_a_guard(order: Order, sight: Sight, chart: Chart, walk: Walk) -> Do | None:
    """In a town: the bribe for a guard beside the party who stands in the
    way on, when the only way round him is over lava (the user, 2026-12-24),
    or there is none, and he follows the party and leaves it no room to walk
    round him (followers.py): to wait is no help then, he
    stays beside it. None: no guard does; or he may go by himself; or the
    party walks on lava unhurt, by the Mark of Fire; or it has not heard of
    bribes, has not the gold, or has tried in vain, and takes its chances on
    the lava, or waits."""
    if not order.bribes or sight.place != "town" or walk.map_id != sight.map_id:
        return None
    beside = [f for f in sight.figures if f.name == GUARD and (f.x - sight.x, f.y - sight.y) in KEYS]
    if not beside:
        return None
    burning = set() if "fire" in sight.marks else set(chart.burning_squares(sight.map_id))
    people = in_the_way(sight)
    way = partial(find, chart, sight.map_id, (sight.x, sight.y), walk.goals, craft=sight.craft, keys=sight.keys)
    if way(blocked=people | burning | walk.off):
        return None
    over_lava = way(blocked=people | walk.off)
    guards = [(f.x, f.y) for f in beside if over_lava or f.follows]
    past = way(blocked=people - set(guards) | burning | walk.off)
    guard = past and next((at for at in past.squares if at in guards), None)
    if not guard or not over_lava and round_them(sight, chart, past.squares, walk.off, NO_HEADWAY):
        return None
    forget_paid(order, guards)
    paying = pay_off(order, sight, KEYS[guard[0] - sight.x, guard[1] - sight.y])
    return paying if isinstance(paying, Do) else None


def in_our_way(guards: list[Square], goals: list[Square], sight: Sight, chart: Chart) -> Square | None:
    """Of the ``guards``, the one from whose square the way on to ``goals``
    is shortest, past everyone else in sight; or if there is none, with
    nobody else there. A way back through the party is none."""
    party, people = {(sight.x, sight.y)}, {(f.x, f.y) for f in sight.figures}
    for blocked in (party | people, party):
        way_on = partial(find, chart, sight.map_id, goals=goals, craft=sight.craft, blocked=blocked, keys=sight.keys)
        steps = {at: way.steps for at in guards if (way := way_on(at))}
        if steps:
            return min(steps, key=steps.__getitem__)
    return None


def spendable(sight: Sight) -> int:
    """The gold the party may spend: all it has, but what is kept for the dead."""
    return sight.gold - kept_for_the_dead(m.status for m in sight.members)


def _equal_share(sight: Sight, eaters: int) -> int:
    return equal_share((m.food for m in sight.members), eaters)
