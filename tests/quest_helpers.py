"""Builders for Autoplay 2.0 tests: a View written as plain numbers, and a
game that answers the planner's errands."""
from __future__ import annotations

from dataclasses import replace
from functools import cache

from py_exodus.assets import MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import MARK_LEVEL, SOSARIA, TOP_LEVEL
from py_exodus.entities.upkeep import bill, equal_share, lots_sold, pieces_for
from py_exodus.quest import fill
from py_exodus.quest.book import Book
from py_exodus.quest.costs import Costs
from py_exodus.quest.planner import Errand, Planner
from py_exodus.quest.tree import Ask, Tree, Way
from py_exodus.quest.tree import load as load_tree
from py_exodus.quest.view import CARDS, EXOTIC_KINDS, Member, Spot, Test, View, shortfall
from py_exodus.world.dungeon import ENTRY_FACING, ENTRY_SQUARE
from py_exodus.world.loader import load_map
from py_exodus.world.shrine import POINT

#: Where the party stands on coming into a dungeon (level 1 counted from 0),
#: as the hands write a square below ground: x, y, level, facing.
ENTRY = (*ENTRY_SQUARE, 0, ENTRY_FACING.name.lower())


#: The lines of the quest tree that tests ask for by name.
_TREE = load_tree()
ARMS = frozenset(EXOTIC_KINDS)  # both, had
STARVING, NEAR_DEATH, FIT, FED = _TREE.starving, _TREE.near_death, _TREE.fit, _TREE.fed
DEPTHS_LEVEL, DEPTHS_TORCHES = _TREE.depths_level, _TREE.depths_torches
#: What the tree wants of a pack: keys and torches to have, the gold of Ambrosia's trip.
KEYS, TORCHES = _TREE.needs["keys"].test.at_least, _TREE.needs["torches"].test.at_least
AMBROSIA_GOLD = next(a.at_least for a in _TREE.ways["ambrosia_stats"].pack if a.need == "gold")


@cache
def the_book() -> Book:
    """The walkthrough's notebook, made once for every test that reads a map
    fact from it."""
    return fill.everything()


@cache
def gate(name: str) -> tuple[int, int]:
    """Where the Sosaria map's portal to the map ``name`` (as
    assets.MAP_NAME_TO_ID names it) stands."""
    assets = AssetManager()
    assets.load_definitions()
    where = MAP_NAME_TO_ID[name]
    portal = next(p for p in load_map(SOSARIA, assets).portals if p.dest_map_id == where)
    return portal.x, portal.y


def shops(kind: str, *names: str) -> list[Spot]:
    """The book's spots of shop ``kind`` in the towns ``names`` (as
    MAP_NAME_TO_ID names them), in the book's order; all if no town is named."""
    wanted = {MAP_NAME_TO_ID[n] for n in names}
    return [s for s in the_book().spots(kind) if not wanted or s.map_id in wanted]


def shop(kind: str, name: str) -> Spot:
    """The one spot of shop ``kind`` in the town ``name``."""
    (spot,) = shops(kind, name)
    return spot


def first(kind: str, name: str, z: int = 0) -> Spot:
    """The book's first spot of ``kind`` on level ``z`` of the dungeon
    ``name``: Perinian's first rod of Kings is ``first("rod:kings", "PERINIAN")``
    and its healing fountain on level 2 is ``first("fountain:heal", "PERINIAN", 1)``."""
    return next(s for s in the_book().spots(kind) if s.map_id == MAP_NAME_TO_ID[name] and s.z == z)


def member(**kw) -> Member:
    base = dict(level=1, hp=150, max_hp=150, mp=0, max_mp=0, food=150)
    base.update(kw)
    return Member(**base)


def view(*, levels=None, dead=(), food=None, hp=None, mp=None, max_mp=None, **kw) -> View:
    """Four living, unpoisoned members at level 1 with 150 HP, no MP and 150
    food, with nobody who could ever learn a cure; ``levels``, ``food``, ``hp``, ``mp``, ``max_mp`` are per member,
    ``dead`` is member indexes, and other keywords go to View."""
    def pick(seq, i, default):
        return default if seq is None else seq[i]

    members = tuple(
        member(
            level=pick(levels, i, 1),
            food=pick(food, i, 150),
            hp=pick(hp, i, 150),
            mp=pick(mp, i, 0),
            max_mp=pick(max_mp, i, 0),
            alive=i not in dead,
        )
        for i in range(4)
    )
    kw.setdefault("at", Spot(0, 42, 20))
    kw.setdefault("done", frozenset({"cure_learnt", "castle_plan", "shrines", "cure_shrine"}))  # the Castle's plan
    return View(members=members, **kw)


def everyone(v: View, **kw) -> View:
    """The same party with ``kw`` changed for every living member."""
    return replace(v, members=tuple(replace(m, **kw) if m.alive else m for m in v.members))


def capturing(tree: Tree) -> Tree:
    """The tree with a made-up way to a ship and no other: a way with no
    place of its own, which the tree itself has none of that a test can use."""
    capture = Way("capture", "Capturing a ship", does="capture", cost="dig", pack=(Ask("alive"),), yields=("ship",))
    ship = replace(tree.needs["ship"], ways=("capture",))
    return replace(tree, ways={**tree.ways, "capture": capture}, needs={**tree.needs, "ship": ship})


def discovery_book() -> Book:
    """Two towns, one of them not talked through, Lord British and a part of
    Sosaria not looked over yet; and the hunting grounds, as in every game."""
    book = fill.new()
    book.add("town", Spot(0, *gate("BRITISH")))
    book.add("lord_british", Spot(1, 32, 15))
    book.add("unasked", Spot(1, 32, 15))
    book.add("town", Spot(0, *gate("LCB")))
    book.add("untalked", Spot(0, *gate("LCB")))
    book.add("unseen", Spot(0, 40, 24))
    return book


def units(view: View, test: Test, item: str) -> int:
    """How many of ``item`` are bought at the counter: up to the test's bar,
    in the whole lots it is sold in, as far as the gold goes."""
    size, _ = lots_sold()[item]
    return min(-(-shortfall(view, test) // size) * size, pieces_for(item, view.gold))


def shared_out(food: list[int], living: list[int], rations: int = 0) -> list[int]:
    """The food of each after ``rations`` more, all of it handed round until
    the living have equal shares. The dead give what they carry."""
    held = [*food, rations]
    each = equal_share(held, len(living))
    over = sum(held) - each * len(living)
    return [each + (living.index(i) < over) if i in living else 0 for i in range(len(food))]


def points_given(short: list[int], points: int) -> list[int]:
    """Points bought for each who is short of some, the furthest short first."""
    given = [0] * len(short)
    for i in sorted(range(len(short)), key=lambda i: -short[i]):
        given[i] = min(short[i], points)
        points -= given[i]
    return given


def outcome(e: Errand, v: View, tree: Tree, costs: Costs) -> View:
    """The party after errand ``e`` has gone well, as the game would leave it:
    it stands where the errand was, what was paid is gone and what the way
    yields is had. What is sold by the piece is bought up to the errand's
    ``amount`` as counted at the counter, as far as the gold goes. A trip
    for stats buys what the gold allows and visits one shrine, one not
    yet visited first, whose Card it brings back; a trip for Cards brings
    all that are missing. A hunt for a ship finds one."""
    way = tree.ways[e.way]
    v = replace(v, at=e.spot or v.at)
    if way.buys:
        bought = units(v, tree.test_of(Ask(e.need, e.amount)), way.buys)
        v = replace(v, gold=v.gold - bill(way.buys, bought, 0))
        if e.need in ("armed", "armoured"):
            return everyone(v, **{e.need: True})
        if way.buys != "food":
            held = {"time_stops": "powders"}.get(e.need, e.need)  # as the view has them
            return replace(v, **{held: getattr(v, held) + bought})
        living = [i for i, m in enumerate(v.members) if m.alive]
        food = shared_out([m.food for m in v.members], living, bought)
        return replace(v, members=tuple(replace(m, food=f) for m, f in zip(v.members, food)))
    if way.does == "share_food":
        living = [i for i, m in enumerate(v.members) if m.alive]
        food = shared_out([m.food for m in v.members], living)
        return replace(v, members=tuple(replace(m, food=f) for m, f in zip(v.members, food)))
    if way.does == "ready":
        return replace(v, kitted=True)
    if way.does == "sell":
        return replace(v, spares=v.spares - {way.spot})
    if way.does == "pay_healer":
        v = replace(v, gold=v.gold - e.reserved)
    if way.does in ("hunt", "raid"):
        earned = costs.outcome(way.cost, min(m.level for m in v.members))["gold"]
        v = replace(v, gold=v.gold + earned, ship=v.ship or e.need == "ship")
        return replace(v, members=tuple(replace(m, ready_to_rise=int(m.alive and m.level < TOP_LEVEL), held_back=m.alive and m.level >= MARK_LEVEL and "kings" not in m.marks) for m in v.members))
    if "stats" in way.yields:
        given = points_given([m.stats_short for m in v.members], v.gold // POINT)
        members = [replace(m, stats_short=m.stats_short - n) for m, n in zip(v.members, given)]
        found = [card for card in CARDS if card not in v.cards][:1]
        return replace(v, members=tuple(members), gold=v.gold - sum(given) * POINT, cards=v.cards | set(found))
    if "alive" in way.yields:
        food = shared_out([m.food for m in v.members], list(range(len(v.members))))  # just before
        fed = [replace(m, food=f) for m, f in zip(v.members, food)]
        return replace(v, members=tuple(m if m.alive else replace(m, alive=True, hp=1) for m in fed))
    if {"level", "risen", "top_level"} & set(way.yields):
        members = (replace(m, level=m.level + m.ready_to_rise, ready_to_rise=0) if m.ready_to_rise else m for m in v.members)
        return replace(v, members=tuple(members))
    if way.id in ("rest", "rest_to_cure") or "hp" in way.yields:
        mp = way.id in ("rest", "rest_to_cure")
        return replace(
            v, members=tuple(replace(m, hp=m.max_hp, mp=m.max_mp if mp else m.mp) if m.alive else m for m in v.members)
        )
    gains = {"cured": {"poisoned": False}}
    for need in way.yields:
        if need in gains:
            v = everyone(v, **gains[need])
        elif need.startswith("exotic:"):
            v = replace(v, members=tuple(replace(m, exotics=m.exotics | {need[7:]}) for m in v.members))
        elif need.startswith("mark:"):
            v = replace(v, members=tuple(replace(m, marks=m.marks | {need[5:]}) for m in v.members))
        elif need.startswith("card:"):
            v = replace(v, cards=v.cards | {need[5:]})
        elif need == "ship":
            v = replace(v, ship=True)
    return v


def play(p: Planner, v: View, book: Book, errands: int, *, after=lambda v: v) -> tuple[View, list[str]]:
    """Carry out ``errands`` errands that all go well; ``after`` may change
    the party after each. The party at the end, and the ways taken."""
    ways = []
    for _ in range(errands):
        e = p.now(v, book)
        ways.append(e.way)
        v = after(outcome(e, v, p.tree, p.costs))
        p.over("done", v, book, 100)
    return v, ways


def eaten(outside: int, inside: int = 0) -> int:
    """Rations the game takes from a member in ``outside`` turns on Sosaria
    and then ``inside`` turns off it, counted by playing them
    (Party.age_chars): one whose last ration is used up, in a party whose
    next turn off Sosaria counts."""
    from py_exodus.constants import Profession
    from py_exodus.entities.character import Character
    from py_exodus.entities.party import Party

    party, start = Party(), 1000
    party.add_member(Character(name="Ann", profession=Profession.FIGHTER, hp=100, max_hp=100, food=start))
    party.members[0].food_tenths, party.age_count = 0, 1
    for turn in range(outside + inside):
        party.age_chars(sosaria=turn < outside)
    return start - party.members[0].food



def nearest_ground(p, book: Book, spot: Spot) -> Spot:
    """The hunting ground nearest ``spot``: where a hunt for what is done
    there goes."""
    return min(book.spots("ground"), key=lambda ground: p.costs.travel(Spot(0, *p.costs.gate(spot)), ground))


#: Map facts shared by many tests, read from the book and the Sosaria map the
#: first time a test file asks for them (a module's ``__getattr__``), so a
#: test that does not ask pays nothing.
_FACTS = {
    "PERINIAN_ROD": lambda: first("rod:kings", "PERINIAN"),  # a rod of Kings on its level 1
    "PERINIAN_FOUNTAIN": lambda: first("fountain:heal", "PERINIAN", 1),  # the healing one, on level 2
    "PERINIAN_DOOR": lambda: Spot(SOSARIA, *gate("PERINIAN")),  # on Sosaria
    "GULCH_GROCER": lambda: shop("grocer", "DEATH"),  # Death Gulch's, behind a locked door
    "BRITISH_GATE": lambda: gate("BRITISH"),  # Lord British's castle, on Sosaria
    "BRITAIN_GATE": lambda: gate("LCB"),
    "YEW_GATE": lambda: gate("YEW"),
}


def __getattr__(name: str):
    if name in _FACTS:
        return _FACTS[name]()
    raise AttributeError(name)
