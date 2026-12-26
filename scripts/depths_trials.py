"""The trips to the rods, played by Autoplay 2.0 itself (scripts/watch_dungeon.py
``--rods``): the planner chooses and the hands walk, with the game's dice.

Not run on its own. A party as a real one is by then stands beside a
dungeon's door with only the marks before the one it seeks, and plays until
it is out again on Sosaria, with the Mark or without, or dead: one visit; or,
with ``on``, till it is out with the Mark, however many visits it takes. Its gear is what the
gold of the hunts has bought by then (the bow for whoever can use one, mail
for whoever can wear it). Nothing is thrown in and nothing is held
back: the fights are the dungeon's own, by the seed.
"""
from __future__ import annotations

import statistics
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from py_exodus.assets import MAP_ID_TO_LABEL, MAP_NAME_TO_ID, AssetManager
from py_exodus.constants import MARK_LEVEL, SOSARIA, ArmorType, Transport, WeaponType
from py_exodus.entities.character import MARK_SLOTS, max_hp_at
from py_exodus.entities.gear import can_ready, can_wear
from py_exodus.hands.answers import Failed, Press
from py_exodus.hands.eyes import look
from py_exodus.hands.go import KEYS
from py_exodus.hands.levels import Levels
from py_exodus.hands.order import Order
from py_exodus.player.orders import opened
from py_exodus.player.player import Player
from py_exodus.player.trips import Trips
from py_exodus.quest import costs, tree
from py_exodus.quest.book import Book
from py_exodus.quest.fill import BY_TILE, everything
from py_exodus.quest.planner import Planner
from py_exodus.quest.view import Spot
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen

import ap2_records
import watch_hands

#: The best first, by what a member may use: what each gets of it.
WEAPONS = (WeaponType.BOW, WeaponType.MACE, WeaponType.DAGGER)
ARMOURS = (ArmorType.CHAIN, ArmorType.LEATHER, ArmorType.CLOTH)
QUEST = ("kings", "fire", "force", "snake")  # the marks, as the tree's quest seeks them
FOOD, GOLD = 150, 75  # each
MOST_KEYS = 6000
ISLE_FOOD = 2000  # each, in the Dungeon of Time's trial
#: The kinds of spot that are below ground (quest/fill.py).
BELOW = frozenset((*BY_TILE.values(), "time_lord"))
#: The healing fountains real games drink at: Perinian's on level 2, Dardin's
#: on level 3, and the Dungeon of Fire's on level 2.
FOUNTAINS = tuple(Spot(MAP_NAME_TO_ID[name], *at) for name, at in
                  (("PERINIAN", (1, 1, 1)), ("DARDIN", (13, 13, 2)), ("FIRE", (13, 5, 1))))  # fmt: skip


@dataclass(frozen=True)
class Rod:
    mark: str
    dungeon: str  # as assets.MAP_NAME_TO_ID has it
    level: int  # the party's


def rods(level: int) -> tuple[Rod, ...]:
    return (Rod("fire", "MINE", level), Rod("force", "DOOM", level), Rod("snake", "SNAKE", level))


#: The Mark of Kings by the Mines' shaft, 27 keys down to level 8, and by
#: Perinian's first level: at the level that seeks it.
KINGS = (Rod("kings", "MINE", MARK_LEVEL), Rod("kings", "PERINIAN", MARK_LEVEL))


@dataclass
class Trip:
    seed: int
    rod: Rod
    end: str = ""
    visits: int = 1
    keys_in: int = 0  # below ground, till the last of them had the Mark
    keys: int = 0  # below ground, there and back
    beyond: int = 0  # the touch's own turns, less the way in as the planner counts it: the cost table's row
    turns: int = 0  # the dungeon's
    torches: int = 0  # lit
    lost: int = 0  # hit points, all the falls between two looks, the party together
    least: int = 100  # the worst off's health, in 100
    poisoned: int = 0  # members newly poisoned
    brought: dict[str, float] = field(default_factory=dict)  # what the visit did to the party (cost table)
    dead: list[str] = field(default_factory=list)  # each death's cause
    fights: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)  # each errand that ended
    secs: float = 0.0


def outfit(party: Any, rod: Rod, torches: int) -> None:
    """As a party is that has come to ``rod.level`` by the hunts."""
    had = QUEST[: QUEST.index(rod.mark)]
    for i, m in enumerate(party.members):
        c = m.character
        c.level, c.max_hp = rod.level, max_hp_at(rod.level)
        c.hp, c.mp, c.food, c.gold, c.exp = c.max_hp, c.max_mp, FOOD, GOLD, 100 * (rod.level - 1)
        c.weapon = next(w for w in WEAPONS if can_ready(c.profession, w))
        c.armor = next(a for a in ARMOURS if can_wear(c.profession, a))
        c.weapons, c.armors = {}, {}
        c.torches = torches * (i == 0)
        for slot, name in enumerate(MARK_SLOTS):
            c.marks[slot] = int(name in had)


def quest(rod: Rod) -> tree.Tree:
    """The planner's tree as the game has it, but a rod still closed to it is
    open, and asks for no ship, as the party stands at the door, and for no
    level, as the trial's party has the one it is about. The trip to Ambrosia
    for the cure, which the quest has before the depths, is no part of it."""
    t = tree.load()
    way = t.ways[f"touch_{rod.mark}"]
    here = replace(way, needs=tuple(a for a in way.needs if a.need not in ("ship", "level")))
    shut = opened(t)
    end = shut.ways["enter_castle"]
    end = replace(end, needs=tuple(a for a in end.needs if a.need != "cure_learnt"))
    return replace(shut, ways={**shut.ways, way.id: here, end.id: end})


def unknown_below(book: Book) -> Book:
    """The Book without a spot below ground: no rod, fountain or Time Lord."""
    page = book.to_dict()
    page["spots"] = {kind: spots for kind, spots in page["spots"].items() if kind not in BELOW}
    return Book.from_dict(page)


def play(rod: Rod, seed: int, assets: AssetManager, shown: watch_hands.Shown, dice: Callable[[int], Any],
         on: bool = False, blank: bool = False) -> Trip:  # fmt: skip
    """``blank``: nothing is known below ground, and the dungeon's top is
    still to explore: the rod is found there first."""
    began, t = time.monotonic(), quest(rod)
    book = unknown_below(everything()) if blank else everything()
    dungeon = MAP_NAME_TO_ID[rod.dungeon]
    for spot in book.spots(f"rod:{rod.mark}"):  # the trial's is the rod it is about
        if spot.map_id != dungeon:
            book.cross_off(f"rod:{rod.mark}", spot)
    player = Player(assets, book)
    player.planner, player.trips = Planner(t, costs.load()), Trips(player.chart, t)
    x, y = player.chart.ways_in(dungeon)[0]
    if blank:
        player.chart.levels = Levels(assets)
        book.add("unexplored", Spot(SOSARIA, x, y))
    beside = next((x + dx, y + dy) for dx, dy in KEYS if player.chart.open_to(SOSARIA, x + dx, y + dy, Transport.FOOT))
    party, sm = watch_hands._new_game(seed, beside, (0,) * 4, assets)
    outfit(party, rod, t.top_torches if rod.mark == "kings" else t.depths_torches)
    trip, deaths, roll = Trip(seed, rod), ap2_records.Deaths(party, player), dice(seed)
    way = t.ways[f"touch_{rod.mark}"]
    ways_in = (player.trips.way_below(look(sm), spot) for spot in book.spots(way.spot))
    walk = min((found[0] for found in ways_in if found is not None), default=0)
    slot, had, held = MARK_SLOTS.index(rod.mark), False, sum(m.torches for m in party.members)
    hp, ill, said, fight, last = _hp(party), _ill(party), 0, None, None
    was = ap2_records._party(party)
    total = turns = 0  # the keys; the dungeon turns of the visits before, less the party's as this one began
    while total < MOST_KEYS:
        screen = next((s for s in reversed(sm.screen_stack) if isinstance(s, DungeonScreen)), None)
        if screen is not None and screen is not last:
            trip.visits += last is not None
            last, screen.state.rng, turns = screen, roll, trip.turns - party.moves
        answer = player.step(sm)
        sm.update(watch_hands.FRAME)
        deaths.look(sm)
        shown(sm, isinstance(answer, Press))
        total += isinstance(answer, Press)
        trip.keys += isinstance(answer, Press) and screen is not None
        now, sick = _hp(party), _ill(party)
        trip.lost += sum(max(0, a - b) for a, b in zip(hp, now))
        trip.poisoned += sum(b and not a for a, b in zip(ill, sick))
        living = [m for m in party.members if not m.is_disabled()]
        trip.least = min([trip.least, *(100 * m.hp // m.max_hp for m in living)])
        hp, ill = now, sick
        arena = next((s for s in sm.screen_stack if isinstance(s, CombatScreen)), None)
        if arena is not None and arena is not fight:
            names = sorted({m.name.lower() for m in arena.arena.monsters})
            trip.fights.append(f"{len(arena.arena.monsters)} {' and '.join(names)}")
            trip.log.append(f"    fight {trip.fights[-1]} on level {screen.state.z + 1 if screen else 0}, health {now}")
        if fight is not None and arena is None:
            ill_now = [m.name for m in party.members if m.status.name == "POISONED"]
            trip.log.append(f"      over: health {now}" + (f", poisoned: {' and '.join(ill_now)}" if ill_now else ""))
        fight = arena
        for c in player.choices[said:]:
            at = tuple(player.planner._view.at)
            trip.log.append(f"  {at}: {c.way} at {tuple(c.spot) if c.spot else '-'}: {c.result}, {c.keys} keys, health {now}")
            if c.way == way.id:
                trip.beyond += party.moves - c.turn
        said = len(player.choices)
        if screen is not None:
            trip.turns = turns + party.moves
        if living and all(m.marks[slot] for m in living) and not had:
            had, trip.keys_in = True, trip.keys
        if isinstance(answer, Failed) and answer.why == "over" or not living:
            trip.end = "dead"
            break
        if last is not None and screen is None and not fight:
            trip.end = "out with the Mark" if had else "out without it"
            if had or not on:
                break
    trip.end = "no end" if total >= MOST_KEYS else trip.end
    trip.torches = held - sum(m.torches for m in party.members)
    trip.beyond -= walk
    now = ap2_records._party(party)
    trip.brought = {what: now[what] - was[what] for what in ("gold", "food")}
    trip.brought |= {"hp": sum(now["hp"]) - sum(was["hp"]), "exp": (sum(now["exp"]) - sum(was["exp"])) / len(party.members)}
    trip.dead, trip.secs = deaths.causes, time.monotonic() - began
    return trip


def time_lord(seed: int, assets: AssetManager, shown: watch_hands.Shown, dice: Callable[[int], Any]) -> str:
    """The Dungeon of Time's depths explored by Autoplay 2.0 from nothing
    known below ground, by a party of the depths' level with the Mark of
    Kings, the gems its pack asks for and the depths' torches, standing at
    the door, with the food of many visits: its quest is only to learn, and the
    Book lacks the Cards' order. It has the word heard in the circle, so the
    circle is crossed off, as the pen does on hearing it. Till the Book has
    that order and the party is out, or it is dead."""
    t = replace(opened(tree.load()), root="learn")
    page = unknown_below(everything()).to_dict()
    page["facts"] = [f for f in page["facts"] if f != "card_order"]
    book = Book.from_dict(page)
    for spot in book.spots("circle"):
        book.cross_off("circle", spot)
    player = Player(assets, book)
    player.chart.levels = Levels(assets)
    player.planner, player.trips = Planner(t, costs.load()), Trips(player.chart, t, book)
    dungeon = MAP_NAME_TO_ID["TIME"]
    x, y = player.chart.ways_in(dungeon)[0]
    book.add("undelved", Spot(SOSARIA, x, y))
    beside = next((x + dx, y + dy) for dx, dy in KEYS if player.chart.open_to(SOSARIA, x + dx, y + dy, Transport.FOOT))
    party, sm = watch_hands._new_game(seed, beside, (0,) * 4, assets)
    outfit(party, Rod("kings", "TIME", t.depths_level), t.depths_torches)
    for m in party.members:  # food for every visit: the isle's way back from a town takes two gates (task 6)
        m.marks[MARK_SLOTS.index("kings")], m.food = 1, ISLE_FOOD
    party.members[0].gems = player.trips.unmapped(look(sm), Spot(SOSARIA, x, y), t.ways["explore_depths"].depth)
    roll, last, keys, fights, fight = dice(seed), None, 0, 0, None
    while keys < 4 * MOST_KEYS:
        screen = next((s for s in reversed(sm.screen_stack) if isinstance(s, DungeonScreen)), None)
        if screen is not None and screen is not last:
            last, screen.state.rng = screen, roll
        answer = player.step(sm)
        sm.update(watch_hands.FRAME)
        shown(sm, isinstance(answer, Press))
        keys += isinstance(answer, Press)
        arena = next((s for s in sm.screen_stack if isinstance(s, CombatScreen)), None)
        fights += arena is not None and arena is not fight
        fight = arena
        living = sum(not m.is_disabled() for m in party.members)
        if not living or isinstance(answer, Failed) and answer.why == "over":
            break
        if book.knows("card_order") and screen is None and not arena:
            break
    ways = sorted({c.way for c in player.choices})
    return (f"seed {seed:>2}: card_order in the Book: {book.knows('card_order')}, time_lord: {list(book.spots('time_lord'))}, "
            f"{keys} keys, {fights} fights, {living} living, gems left {party.gems}, ways: {', '.join(ways)}")  # fmt: skip


def drinks(day: Any, real: str) -> list[int]:
    """The turns of a visit to a fountain beyond the walk there as the planner
    counts it (the cost table's ``fountain``): a hurt party of level 5 at
    each of ``FOUNTAINS``, from the dungeon's door, with the dice's fights."""
    beyond = []
    for spot in FOUNTAINS:
        g = day.game(spot.map_id)
        for m in g.members:
            m.hp, m.torches, m.mp = m.max_hp // 3, 1, m.max_mp
        walk = Trips(g.chart, tree.load()).way_below(g.sight(), spot)[0]
        began = g.party.moves
        g.run(Order("drink", "hp", spot, 100), real, planner=True)
        beyond.append(g.party.moves - began - walk)
    return beyond


def _hp(party: Any) -> list[int]:
    return [0 if m.is_disabled() else m.hp for m in party.members]


def _ill(party: Any) -> list[bool]:
    return [m.status.name == "POISONED" for m in party.members]


def line(t: Trip) -> str:
    where = MAP_ID_TO_LABEL[MAP_NAME_TO_ID[t.rod.dungeon]]
    died = f", died: {'; '.join(t.dead)}" if t.dead else ""
    return (f"{t.rod.mark} in {where}, level {t.rod.level}, seed {t.seed:>2}: {t.end}, {t.visits} visits, {t.keys_in} keys in, {t.keys} in all, "
            f"{t.turns} turns, {len(t.fights)} fights, {t.lost} HP lost, least health {t.least}%, "
            f"{t.poisoned} poisoned, {t.torches} torches{died} ({t.secs:.0f} s)")  # fmt: skip


def summary(trips: Sequence[Trip]) -> str:
    def mid(name: str) -> str:
        values = [getattr(t, name) if name != "fights" else len(t.fights) for t in trips]
        return f"{statistics.median(values):.0f} ({min(values)}-{max(values)})"

    got = sum(t.end == "out with the Mark" for t in trips)
    whole = sum(not t.dead for t in trips)
    table = {what: round(statistics.median(t.brought[what] for t in trips)) for what in trips[0].brought}
    table |= {"poisoned": round(1000 * sum(t.poisoned > 0 for t in trips) / len(trips)),
              "died": round(1000 * sum(bool(t.dead) for t in trips) / len(trips))}  # fmt: skip
    names = ("visits", "keys_in", "keys", "beyond", "turns", "fights", "lost", "least", "poisoned", "torches")
    return (f"{trips[0].rod.mark}, {trips[0].rod.dungeon}, level {trips[0].rod.level}, {len(trips)} seeds: out with the Mark {got}, "
            f"nobody died {whole}; median (least-most): " + ", ".join(f"{n} {mid(n)}" for n in names) + f"\n  as the cost table counts it: {table}")  # fmt: skip
