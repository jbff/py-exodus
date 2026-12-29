"""One picture of the game, made new before every key: what a player can tell
from the screen, and nothing more. It remembers nothing and decides nothing.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cache
from string import ascii_lowercase
from types import MappingProxyType
from typing import Any, Literal

from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import VIEWPORT_TILES, ArmorType, Spell, WeaponType
from py_exodus.entities.character import CARD_SLOTS, MARK_SLOTS, while_unchanged
from py_exodus.entities.gear import can_ready, can_wear
from py_exodus.entities.party import headwind, objects_on
from py_exodus.entities.stat_targets import cure_points, stats_short
from py_exodus.entities.upkeep import STATUS_WORDS, time_stops
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.ui.gem_view import PIECE_OTHER, dungeon_piece
from py_exodus.ui.text_log import shared_history
from py_exodus.world.chests import disarm_factor
from py_exodus.world.dungeon import DUNGEON_MONSTERS, in_view
from py_exodus.world.field_of_view import in_sight
from py_exodus.world import moons
from py_exodus.world.map import DungeonTile
from py_exodus.world.monster_step import SEA_KINDS
from py_exodus.world.tile_effects import all_members_mark_of_force, lava_is_safe

Place = Literal["surface", "town", "dungeon", "fight", "other"]

GUARD = "guard"  # a guard's tile
#: Those that are monsters by their looks, whatever they are doing.
MONSTERS = frozenset({*DUNGEON_MONSTERS, *SEA_KINDS})
#: Things a "person" of the game can be drawn as: the Castle of Death's hidden
#: monsters. To a player they are the floor, the grass and a chest.
_THINGS = frozenset({"floor", "grass", "chest"})
#: What roams the surface and looks as peaceful as it does in a town. The rest
#: of those out there are all among the Book of Lore's monsters.
_HARMLESS = frozenset({"whirlpool", "horse", "jester"})

_PLACES: dict[type, Place] = {OverworldScreen: "surface", TownScreen: "town", DungeonScreen: "dungeon"}
MAPS = tuple(_PLACES.values())  # the places that are maps
REACH = VIEWPORT_TILES // 2  # squares drawn each way from the party
#: What a dungeon's question shows under the party, lit or not: its picture.
_ASKED = {"fountain:member": DungeonTile.FOUNTAIN_UNTYPED, "rod:member": DungeonTile.MARK}
SOMETHING = "something"  # on a gem's plan: all it does not tell apart


@dataclass(frozen=True)
class Figure:
    """A person, a monster or a craft in sight. ``name`` is its tile's.
    ``stands``, ``follows`` and ``came`` are what the looks before told of them: the
    eyes leave them unset, and the hands' picture has them (known.py), with
    those out of sight that the party knows of."""

    name: str
    x: int
    y: int
    hostile: bool = False  # a monster by its looks, or a person seen to turn on the party
    shop: bool = False
    lord_british: bool = False
    who: int = -1  # a person of a town: their number there, the same at every visit
    stands: bool = False
    follows: bool = False
    came: bool = False


@dataclass(frozen=True)
class Member:
    level: int
    hp: int
    max_hp: int
    mp: int
    max_mp: int
    gold: int
    food: int
    alive: bool
    ready_to_rise: bool  # Lord British would raise them now
    status: str  # "good", "poisoned", "dead", "ashes"
    keys: int
    torches: int
    gems: int
    powders: int  # each stops time once
    # Pieces by their letters, as the game's R and W name them; "a" is bare
    # hands, or skin. What a class may use, a player has from the manual.
    weapon: str  # the one readied
    armour: str  # the one worn
    weapons: str  # the others in the pack, a letter for each: "bbd"
    armours: str
    may_ready: str
    may_wear: str
    # Spells by their letters, whatever they cost: from the manual too.
    books: str  # "w", "c" or "wc"
    prayers: str  # those of the Cleric's book that their class may cast
    stops_time: bool  # has the magic in hand to stop time by the spell
    #: A chest's trap is dodged on a roll of 0-255 under it: DEX and the
    #: class, from Ztats and the manual (world/chests.disarm_factor).
    disarm: int
    marks: frozenset[str]  # as Ztats shows them: "kings"
    cards: frozenset[str]  # and "love"
    #: The points they still want of each stat they are short of: from
    #: Ztats and what is worth buying (entities/stat_targets).
    short: Mapping[str, int]
    #: Of those, the ones that bring the party its cure the soonest: all
    #: empty but for one member's (stat_targets.cure_points).
    cure: Mapping[str, int]
    #: Lord British would raise them but for the Mark of Kings: he says so.
    held_back: bool = False


@dataclass(frozen=True)
class Sight:
    """In a fight, and under the Book, the position is that of the map
    beneath; with no map beneath, ``map_id`` is -1.

    In a dungeon a square is named as the game names what is drawn there
    (world/dungeon.drawn_as), in small letters: "wall", "door", "nothing"
    for bare floor, "ladder_up", "chest", "fountain_untyped", "mark" for a
    rod. What a square is behind its look is not in the picture."""

    place: Place
    map_id: int
    x: int
    y: int
    level: int  # in a dungeon, counted from 0
    facing: str | None  # in a dungeon
    waiting: str  # BaseScreen.waiting
    question: str | None  # the open prompt's tag
    #: What is typed so far at a question that ends with Return; None: it
    #: takes one key, or there is none.
    typed: str | None
    figures: tuple[Figure, ...]
    #: Each square in sight and the tile drawn there, whoever stands on it.
    #: In a dungeon: lit only, and but for the party's own.
    seen: Mapping[tuple[int, int], str]
    craft: str  # "foot", "horse", "ship"
    members: tuple[Member, ...]
    turn: int  # the game's count of moves
    over: bool  # won, or everyone dead
    #: The heading a ship can't sail in, by the panel's wind: "north"; None:
    #: a calm, in which it sails nowhere.
    wind: str | None = None
    # In a dungeon only.
    lit: bool = False  # the view is not black
    #: What is drawn at the party's feet when lit, or shown by a fountain's
    #: or a rod's question; None: it can't be seen.
    underfoot: str | None = None
    #: The level's plan while a gem shows it: every square, as ``seen``,
    #: with ``SOMETHING`` for all that is neither floor, wall, door nor ladder.
    plan: Mapping[tuple[int, int], str] = MappingProxyType({})
    #: The two moons on the panel, Trammel and Felucca (0-7), as the game shows
    #: them: standing still off Sosaria. They fix the phase (world/moons).
    moons: tuple[int, int] = (0, 0)
    # Everywhere.
    time_stopped: bool = False  # as the panel says: nobody else moves
    #: The log's lines since it had ``look``'s ``heard`` lines; none without one.
    said: tuple[str, ...] = ()
    heard: int = 0  # lines the log has had in all
    #: The Marks that work for the party as it is (``_working``).
    marks: frozenset[str] = frozenset()
    #: Guards of the town hunt the party till it leaves, as after any fight or
    #: theft there: known from then on, whoever is in sight.
    hunted: bool = False
    #: In a fight in a town: the number of who came at the party, but a guard
    #: who hunts it. The player saw them step up to it.
    foe: int | None = None

    @property
    def living(self) -> dict[int, Member]:
        """By their number in the party."""
        return {i: m for i, m in enumerate(self.members, 1) if m.alive}

    def holder(self, things: str) -> int | None:
        """Who holds the most of them, by their number in the party; None: nobody any."""
        held = {i: getattr(m, things) for i, m in enumerate(self.members, 1)}
        return max((i for i in held if held[i]), key=held.__getitem__, default=None)

    @property
    def keys(self) -> int:
        """The party's, the dead included: they open its doors."""
        return sum(m.keys for m in self.members)

    @property
    def gold(self) -> int:
        """All the party has, the dead included."""
        return sum(m.gold for m in self.members)

    @property
    def phase(self) -> int | None:
        """What the two moons on the panel show of their round (world/moons)."""
        return moons.celestial(*self.moons)

    @property
    def time_stops(self) -> int:
        """How often the party can stop time (entities/upkeep ``time_stops``)."""
        return time_stops((m.powders for m in self.members), (m.stops_time for m in self.members))


def look(sm: Any, heard: int | None = None, foes: Callable[[int], Collection[int]] = lambda map_id: ()) -> Sight:
    """The picture of the game as it is now. It changes nothing. ``heard``
    is an earlier picture's: the log's lines since then are in this one.
    ``foes``: by map, the numbers of those known to attack: hostile, too."""
    screen = sm.current_screen
    place = _place(screen)
    under = next((s for s in reversed(sm.screen_stack) if _place(s) in _PLACES.values()), None)
    party = getattr(screen, "party", None) or getattr(under, "party", None)
    map_id, x, y, level, facing = _where(under)
    figures, seen = _in_view(screen, x, y, foes(map_id)) if place in ("surface", "town") else ((), {})
    waiting = "closed" if screen is None else screen.waiting
    log = screen.text_log if waiting == "question" else None
    # Asked of the characters, not through the party's hold on them: at every look.
    people = () if party is None else tuple(getattr(m, "character", m) for m in party.members)
    history = shared_history(party)
    refused = None if party is None else headwind(party.wind_direction)
    below = _below(screen, log.prompt_tag if log else None) if place == "dungeon" else {}
    return Sight(
        place=place,
        map_id=map_id,
        x=x,
        y=y,
        level=level,
        facing=facing,
        waiting=waiting,
        question=log.prompt_tag if log else None,
        typed=log.input_buffer if log and not log.single_char else None,
        figures=figures,
        seen=MappingProxyType(below.pop("seen", seen)),
        craft="foot" if party is None else party.transport.value,
        members=_members(people),
        turn=0 if party is None else party.moves,
        over=party is not None
        and bool(party.exodus_defeated or (party.members and party.is_party_dead())),
        wind=refused and refused.name.lower(),
        moons=(0, 0) if party is None else moons.phases(party.moon_phase),
        time_stopped=party is not None and party.time_stopped > 0,
        said=() if heard is None or party is None else tuple(history.since(heard)),
        heard=0 if party is None else history.total,
        marks=frozenset() if party is None else _working(party),
        **_turned_on(under, place),
        **below,
    )


def glimpse(sm: Any) -> tuple[Any, ...] | None:
    """Of a fight, all that can change between two frames without a key and
    that a player who lets it go on by itself would do something about: which
    it is, whether it wants a key, the game's end and turn, the log's lines and
    the switches that play it. None: there is no fight on the screen."""
    fight = sm.current_screen
    if _place(fight) != "fight":
        return None
    party, asks = fight.party, fight.waiting in ("question", "view")
    over = bool(party.exodus_defeated or (party.members and party.is_party_dead()))
    return fight, asks, over, party.moves, shared_history(party).total, sm.autoplay_enabled, fight.auto_combat


def _working(party: Any) -> frozenset[str]:
    """The Marks that work for the party as it is: Force, for its fields, and
    Fire, for its lava, by the game's own rules; the Snake's when one of the
    living has it, who yells. None when nobody lives."""
    living = [m for m in party.members if not m.is_disabled()]
    snake = MARK_SLOTS.index("snake")
    works = {"force": all_members_mark_of_force(party), "fire": lava_is_safe(party), "snake": any(m.marks[snake] for m in living)}
    return frozenset(mark for mark, does in works.items() if living and does)


def _turned_on(screen: Any, place: Place) -> dict[str, Any]:
    """Whether a town has turned on the party, on this visit to it, and who came at it, if it is in that fight."""
    if not isinstance(screen, TownScreen) or screen.game_map is None:
        return {}
    him = screen._combat_npc if place == "fight" else None
    return {
        "hunted": screen.game_map.alarmed,
        "foe": None if him is None or him.turned else him.number,
    }


def _place(screen: Any) -> Place:
    for kind, place in _PLACES.items():
        if isinstance(screen, kind):
            return place
    return "fight" if isinstance(screen, CombatScreen) else "other"


def _where(screen: Any) -> tuple[int, int, int, int, str | None]:
    """Map, x, y, level and facing on a map's screen: each kind keeps them
    under its own names."""
    if screen is None:
        return -1, 0, 0, 0, None
    if isinstance(screen, DungeonScreen):
        at = screen.state
        return screen.dungeon_map.id, at.x, at.y, at.z, at.dir.name.lower()
    map_id = -1 if screen.game_map is None else screen.game_map.id
    if isinstance(screen, TownScreen):
        return map_id, screen.avatar_x, screen.avatar_y, 0, None
    return map_id, screen.party.x, screen.party.y, 0, None


def _below(screen: Any, question: str | None) -> dict[str, Any]:
    """What a dungeon's screen shows: the corridor when lit; or in its
    place, lit or not, the picture of the fountain or the rod that asks, or
    the level's plan."""
    at = screen.state
    here = at.x, at.y
    if screen.gem_view_active:
        squares = ((x, y, at.dmap.get_tile(x, y, at.z)) for y in range(at.dmap.height) for x in range(at.dmap.width))
        plan = {(x, y): _name(tile, dungeon_piece(tile) == PIECE_OTHER) for x, y, tile in squares}
        return {"plan": MappingProxyType(plan), "lit": at.is_torch_on}
    asked = _ASKED.get(question)
    drawn = {} if asked or not at.is_torch_on else in_view(at.dmap, *here, at.z, at.dir)
    underfoot = asked or drawn.pop(here, None)
    return {
        "seen": {square: _name(tile) for square, tile in drawn.items()},
        "underfoot": underfoot and _name(underfoot),
        "lit": at.is_torch_on,
    }


def _name(tile: DungeonTile, other: bool = False) -> str:
    return SOMETHING if other else tile.name.lower()


def _in_view(screen: Any, x: int, y: int, foes: Collection[int]) -> tuple[tuple[Figure, ...], dict[tuple[int, int], str]]:
    """Who is in sight, and the squares in sight, on the surface or in a town."""
    game_map, party = screen.game_map, screen.party
    if game_map is None:
        return (), {}
    surface = isinstance(screen, OverworldScreen)
    monsters = screen.map_creatures() if surface else screen.creatures
    wide, high = game_map.width, game_map.height
    # On a map that wraps, the cells come both wrapped and not.
    seen = {
        (cx, cy): game_map.get_tile(cx, cy).name
        for cx, cy in in_sight(game_map, x, y, party, monsters)
        if 0 <= cx < wide and 0 <= cy < high
    }
    figures = []
    for thing in objects_on(party, game_map):
        at = thing["x"], thing["y"]
        if at not in seen:
            continue
        if thing["tile"] == "chest":
            seen[at] = "chest"
        else:
            figures.append(Figure(thing["tile"], *at))
    for m in monsters:
        if (m["x"], m["y"]) in seen:
            name = m["tile_name"]
            # In a town it is a horse or ship of the party's.
            hostile = surface and name not in _HARMLESS
            figures.append(Figure(name, m["x"], m["y"], hostile))
    for p in game_map.npcs:
        if (p.x, p.y) not in seen:
            continue
        if p.tile_name in _THINGS:
            seen[p.x, p.y] = p.tile_name
        else:
            figures.append(_person(p, foes))
    # A shot that hits is seen to come: whoever fired it counts as in sight
    # for the turn, its own square hidden as it is (the user, 2026-12-23). A
    # pirate's is water, and so the map learns what shots can come from there.
    if surface and screen.struck_from and (at := screen.struck_from[1:]) not in seen:
        figures.append(Figure(*screen.struck_from, hostile=True))
        if screen.struck_from[0] == "pirate":
            seen[at] = game_map.get_tile(*at).name
    if surface:
        _add_gate(seen, game_map, x, y, screen.trammel_phase)
    return tuple(figures), seen


def _person(p: Any, foes: Collection[int]) -> Figure:
    return Figure(
        p.tile_name,
        p.x,
        p.y,
        hostile=p.turned or p.tile_name in MONSTERS or p.number in foes,
        shop=p.vendor is not None,
        lord_british=p.tile_name == "lord_british",
        who=p.number,
    )


def _add_gate(seen: dict[tuple[int, int], str], game_map: Any, x: int, y: int, phase: int) -> None:
    """The moongate that stands now. The game draws it even where a mountain
    hides its square."""
    for gate in game_map.moongates:
        if gate.phase == phase:
            dx, dy = gate.x - x + REACH, gate.y - y + REACH
            if game_map.border_behavior == "wrap":
                dx, dy = dx % game_map.width, dy % game_map.height
            if 0 <= dx <= 2 * REACH and 0 <= dy <= 2 * REACH:
                seen[gate.x, gate.y] = "moongate"


@cache
def letter(kinds: type[Enum], piece: Any) -> str:
    """The piece's, as the game's R and W name it."""
    return ascii_lowercase[list(kinds).index(piece)]


def _letters(kinds: type[Enum], pieces: Iterable[Any]) -> str:
    """The letter of each piece, in the game's order."""
    return "".join(sorted(letter(kinds, piece) for piece in pieces))


def _pack(stacks: Mapping[Any, int]) -> list[Any]:
    return [kind for kind, n in stacks.items() for _ in range(n)]


@cache
def _manual(profession: Any) -> dict[str, str]:
    """What the manual says of the class: what it may use, and its spells."""
    return {
        "may_ready": _letters(WeaponType, (w for w in WeaponType if can_ready(profession, w))),
        "may_wear": _letters(ArmorType, (a for a in ArmorType if can_wear(profession, a))),
        "books": "".join(book[0] for book in get_castable_spell_types(profession)),
        "prayers": "".join(s.code.lower() for s in Spell if s.spell_type == "cleric" and s.can_cast(profession)),
    }


@while_unchanged
def _members(people: Sequence[Any]) -> tuple[Member, ...]:
    return tuple(map(_member, people, stats_short(people), cure_points(people)))


def _member(m: Any, short: Mapping[str, int], cure: Mapping[str, int]) -> Member:
    alive = not m.is_disabled()
    refusal = m.lord_british_refusal() if alive else None
    return Member(
        level=m.level,
        hp=m.hp,
        max_hp=m.max_hp,
        mp=m.mp,
        max_mp=m.max_mp,
        gold=m.gold,
        food=m.food,
        alive=alive,
        ready_to_rise=alive and refusal is None,
        held_back=refusal == "mark",
        status=STATUS_WORDS[m.status],
        keys=m.keys,
        torches=m.torches,
        gems=m.gems,
        powders=m.powder,
        weapon=letter(WeaponType, m.weapon),
        armour=letter(ArmorType, m.armor),
        weapons=_letters(WeaponType, _pack(m.weapons)),
        armours=_letters(ArmorType, _pack(m.armors)),
        **_manual(m.profession),
        stops_time=alive and Spell.ALTAIR.castable_with(m.profession, m.mp),
        disarm=disarm_factor(m),
        marks=frozenset(name for name, has in zip(MARK_SLOTS, m.marks) if has),
        cards=frozenset(name for name, has in zip(CARD_SLOTS, m.cards) if has),
        short=MappingProxyType(short),
        cure=MappingProxyType(cure),
    )
