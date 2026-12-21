"""The eyes (py_exodus/hands/eyes.py): one picture of the game, holding what a
player can tell from the screen and nothing more."""
import copy
import random
from itertools import product

import pygame
import pytest

from py_exodus.c64_text import ITS_DARK

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.constants import TORCH_TURNS, ArmorType, Direction, Profession, Status, Transport, WeaponType
from py_exodus.hands.eyes import SOMETHING, look
from py_exodus.hands.keyboard import press
from py_exodus.screens.book import BookScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.final import FinalScreen
from py_exodus.screens.roster_screen import RosterScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.dungeon import ROD_HURT, SAYS
from py_exodus.world.map import DungeonTile
from tests.play_driver import PlaySession
from tests.quest_helpers import PERINIAN_ROD
from tests.test_game_loop import _build_test_party

BRITISH, EXODUS, MOON, GREY, DEVIL, DEATH_GULCH, DAWN = (MAP_NAME_TO_ID[name] for name in ("BRITISH", "EXODUS", "MOON", "GREY", "DEVIL", "DEATH", "DAWN"))
PERINIAN, DARDIN, TIME = (MAP_NAME_TO_ID[name] for name in ("PERINIAN", "DARDIN", "TIME"))
OPEN = ("grass", "brush", "floor")


@pytest.fixture(scope="module")
def assets():
    return PlaySession().asset_mgr


@pytest.fixture
def play(assets):
    random.seed(1)
    session = PlaySession(assets).start(party=_build_test_party())
    session.screen.creatures.clear()
    return session


def town(play, map_id, x=32, y=60):
    play.sm.push_screen(
        TownScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr, start_x=x, start_y=y)
    )
    return play.screen


def dungeon(play, map_id=14):
    play.sm.push_screen(DungeonScreen(party=play.party, map_id=map_id, asset_mgr=play.asset_mgr))
    return play.screen


def monster(tile, x, y):
    return {"name": tile.title(), "tile": tile, "tile_name": tile, "x": x, "y": y}


def named(sight, name):
    return [f for f in sight.figures if f.name == name]


def person(screen, tile, movement=None):
    return next(
        n for n in screen.game_map.npcs
        if n.tile_name == tile and movement in (None, n.movement)
    )


def behind_a(game_map, blocker):
    """(party, hidden): open ground with ``blocker`` next to it on the north,
    and the square behind that."""
    for y in range(2, game_map.height):
        for x in range(game_map.width):
            if game_map.get_tile(x, y).name in OPEN and game_map.get_tile(x, y - 1).name == blocker:
                return (x, y), (x, y - 2)
    raise AssertionError(blocker)


# --- where the party is --------------------------------------------------------


def test_on_sosaria(play):
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("surface", 0, 45, 19)
    assert (s.level, s.facing, s.waiting, s.question) == (0, None, "command", None)


def test_in_a_town_it_is_not_the_square_of_the_entrance(play):
    town(play, MOON, 30, 40)
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("town", MOON, 30, 40)
    assert (play.party.x, play.party.y) == (45, 19)


def test_in_a_dungeon_it_has_a_level_and_a_facing(play):
    state = dungeon(play).state
    state.x, state.y, state.z, state.dir = 3, 5, 2, Direction.SOUTH
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y, s.level, s.facing) == ("dungeon", 14, 3, 5, 2, "south")
    assert not s.seen and not s.figures


def test_a_fight_is_where_it_started(play):
    town(play, MOON, 30, 40)
    play.enter_combat()
    s = look(play.sm)
    assert (s.place, s.map_id, s.x, s.y) == ("fight", MOON, 30, 40)
    assert not s.seen and not s.figures and len(s.members) == 4


def test_no_screen_makes_it_raise(play, assets):
    assert look(StateMachine(asset_mgr=assets)).place == "other"  # the start
    for screen in (
        RosterScreen(asset_mgr=assets),
        FinalScreen(party=play.party, asset_mgr=assets),
        BookScreen(asset_mgr=assets),
    ):
        play.sm.push_screen(screen)
        s = look(play.sm)
        assert s.place == "other" and not s.seen and not s.figures
    play.sm.screen_stack.clear()
    s = look(play.sm)
    assert (s.place, s.waiting) == ("other", "closed")


def test_a_map_that_did_not_load_shows_nothing(play):
    play.screen.game_map = None
    s = look(play.sm)
    assert (s.place, s.x, s.y) == ("surface", 45, 19) and not s.seen


# --- what is waiting -----------------------------------------------------------


def test_the_open_question_by_name(play):
    town(play, MOON)
    play.press("T")
    s = look(play.sm)
    assert (s.waiting, s.question) == ("question", "talk:member")
    play.press("1")
    assert look(play.sm).question == "talk:direction"


def test_what_is_typed_so_far(play):
    assert look(play.sm).typed is None  # no question
    for key in "h12g":
        press(play.sm, key)
        one_key = look(play.sm).question != "hand:amount"
        assert look(play.sm).typed == (None if one_key else "")
    press(play.sm, "2")
    press(play.sm, "5")
    assert look(play.sm).typed == "25"
    press(play.sm, "backspace")
    assert look(play.sm).typed == "2"


# --- the squares in sight ------------------------------------------------------


@pytest.mark.parametrize("blocker", ["mountains", "forest"])
def test_what_is_behind_a_mountain_or_a_forest_is_not_in_sight(play, blocker):
    world = play.screen
    (px, py), hidden = behind_a(world.game_map, blocker)
    play.party.x, play.party.y = px, py
    world.creatures = [monster("orc", *hidden)]
    s = look(play.sm)
    assert s.seen[px, py - 1] == blocker
    assert hidden not in s.seen and not named(s, "orc")
    world.creatures = [monster("orc", px, py - 1)]  # in front of it, it shows
    assert [(f.x, f.y) for f in named(look(play.sm), "orc")] == [(px, py - 1)]


def test_a_person_behind_a_wall_is_not_in_sight(play):
    screen = town(play, MOON)
    (px, py), (hx, hy) = behind_a(screen.game_map, "wall")
    screen.avatar_x, screen.avatar_y = px, py
    guard = person(screen, "guard")
    screen.game_map.npcs = [guard]
    guard.x, guard.y = hx, hy
    assert not look(play.sm).figures
    guard.x, guard.y = px - 1, py
    assert named(look(play.sm), "guard")


def painted(sight, assets, avatar):
    """The map view as the picture alone tells it."""
    surface = pygame.Surface((176, 176))

    def put(name, x, y):
        dx, dy = x - sight.x + 5, y - sight.y + 5
        if sight.map_id == 0:
            dx, dy = dx % 64, dy % 64
        surface.blit(assets.get_tile_surface(name, 0), (dx * 16, dy * 16))

    for (x, y), name in sight.seen.items():
        put(name, x, y)
    for f in sight.figures:
        put(f.name, f.x, f.y)
    put(avatar, sight.x, sight.y)
    return pygame.image.tobytes(surface, "RGB")


def drawn(screen):
    """The map view as the game draws it."""
    screen.anim_frame = 0
    surface = pygame.Surface((320, 200))
    screen.render(surface)
    return pygame.image.tobytes(surface.subsurface((0, 0, 176, 176)), "RGB")


@pytest.mark.parametrize("at", [(45, 19), (10, 50), (30, 30), (20, 5), (0, 0), (63, 40)])
def test_the_picture_is_what_the_game_draws_on_sosaria(play, at):
    world = play.screen
    x, y = play.party.x, play.party.y = at
    world.creatures = [monster("orc", (x + 2) % 64, (y - 3) % 64), monster("dragon", (x - 4) % 64, y)]
    world.whirlpool.x, world.whirlpool.y = (x + 1) % 64, (y + 4) % 64
    play.party.dynamic_objects = [{"tile": "frigate", "x": (x - 1) % 64, "y": (y - 2) % 64}]
    assert painted(look(play.sm), play.asset_mgr, "ranger") == drawn(world)


def test_a_monster_on_a_mountain_hides_nothing_in_either(play):
    world = play.screen
    (x, y), beyond = behind_a(world.game_map, "mountains")
    play.party.x, play.party.y = x, y
    world.creatures = [monster("orc", x, y - 1)]
    s = look(play.sm)
    assert beyond in s.seen and painted(s, play.asset_mgr, "ranger") == drawn(world)


@pytest.mark.parametrize("map_id, at", [(BRITISH, (32, 55)), (BRITISH, (48, 40)), (MOON, (30, 30)), (MOON, (2, 2))])
def test_the_picture_is_what_the_game_draws_in_a_town(play, map_id, at):
    screen = town(play, map_id, *at)
    assert painted(look(play.sm), play.asset_mgr, "ranger") == drawn(screen)


def test_sosaria_is_wrapped_onto_the_map(play):
    play.party.x = play.party.y = 0
    play.screen.creatures = [monster("pirate", 63, 63)]
    play.screen.game_map.set_tile(63, 63, play.asset_mgr.get_tile_by_name("water"))
    s = look(play.sm)
    assert all(0 <= x < 64 and 0 <= y < 64 for x, y in s.seen)
    assert (63, 63) in s.seen and [(f.x, f.y) for f in named(s, "pirate")] == [(63, 63)]


def test_a_town_ends_at_its_edge(play):
    town(play, MOON, 0, 0)
    assert all(0 <= x <= 5 and 0 <= y <= 5 for x, y in look(play.sm).seen)


def test_seen_cannot_be_changed(play):
    with pytest.raises(TypeError):
        look(play.sm).seen[0, 0] = "grass"


def test_a_dropped_chest_is_seen_on_its_square(play):
    play.party.dynamic_objects = [{"tile": "chest", "x": 46, "y": 19}]
    s = look(play.sm)
    assert s.seen[46, 19] == "chest" and not named(s, "chest")


def test_a_moongate_is_seen_while_it_stands_there(play):
    world = play.screen
    gate = world.game_map.moongates[0]
    play.party.x, play.party.y = (gate.x + 1) % 64, gate.y
    world.moon_phase = gate.phase * 3
    assert look(play.sm).seen[gate.x, gate.y] == "moongate"
    world.moon_phase = (gate.phase + 1) % 8 * 3
    assert look(play.sm).seen[gate.x, gate.y] != "moongate"


# --- who is in sight -----------------------------------------------------------


def test_monsters_our_own_craft_and_the_whirlpool(play):
    world = play.screen
    play.party.x, play.party.y = x, y = 45, 19
    world.creatures = [monster("orc", x + 1, y)]
    play.party.dynamic_objects = [{"tile": "horse", "x": x, "y": y + 1}]
    world.whirlpool.x, world.whirlpool.y = x - 1, y
    s = look(play.sm)
    assert {(f.name, f.hostile) for f in s.figures} == {
        ("orc", True), ("horse", False), ("whirlpool", False)
    }


def test_people_in_a_town(play):
    screen = town(play, DEVIL)
    npcs = {
        "shop": next(n for n in screen.game_map.npcs if n.vendor and n.movement == "FOLLOW_AVATAR"),
        "guard": person(screen, "guard"),
        "horse": person(screen, "horse"),
    }
    screen.game_map.npcs = list(npcs.values())
    screen.avatar_x, screen.avatar_y = 30, 30
    for i, n in enumerate(screen.game_map.npcs):
        n.x, n.y = 29 + i, 29
    figures = {f.name: f for f in look(play.sm).figures}
    assert figures["merchant"].shop and not figures["guard"].shop
    assert not any(f.hostile or f.lord_british for f in figures.values())


@pytest.mark.parametrize("map_id, who, at", [
    (DEVIL, "merchant", (11, 13)),
    *((DEATH_GULCH, "merchant", at) for at in ((16, 54), (16, 9), (52, 30), (52, 35))),
    (DAWN, "merchant", (42, 21)),
    (DAWN, "merchant", (40, 21)),
    (GREY, "thief", (40, 42)),
    (BRITISH, "thief", (48, 44)),
])
def test_who_will_attack_looks_peaceful_on_arrival(play, map_id, who, at):
    """``at`` is where the map has them; the arrival's turn moves them."""
    screen = town(play, map_id)
    attacker = next(n for n in screen.game_map.npcs if (n.start_x, n.start_y) == at)
    assert (attacker.tile_name, attacker.movement) == (who, "ATTACK_AVATAR")
    screen.avatar_x, screen.avatar_y = attacker.x, attacker.y + 1
    (f,) = [f for f in look(play.sm).figures if (f.x, f.y) == (attacker.x, attacker.y)]
    assert f.name == who and not f.hostile


def beside_a_guard(play):
    """In Moon, with a peaceful guard and a fighter next to the party."""
    screen = town(play, MOON, 30, 30)
    guard, fighter = person(screen, "guard"), person(screen, "fighter")
    screen.game_map.npcs = [guard, fighter]
    fighter.movement = "FIXED"
    for dx, dy in ((0, 0), (0, -1), (-1, 0), (1, 0), (2, 0), (3, 0)):
        screen.game_map.set_tile(30 + dx, 30 + dy, play.asset_mgr.get_tile_by_name("floor"))
    guard.x, guard.y = 33, 30
    fighter.x, fighter.y = 30, 29
    assert not any(f.hostile for f in look(play.sm).figures)
    return screen


def test_a_failed_theft_turns_the_guards_and_only_them(play):
    screen = beside_a_guard(play)
    for _ in range(60):
        for key in ("s", "1", "left"):
            press(play.sm, key)
        if "WATCH OUT!" in screen.text_log.history:
            break
        assert not named(look(play.sm), "guard")[0].hostile
    s = look(play.sm)
    assert named(s, "guard")[0].hostile and not named(s, "fighter")[0].hostile


def test_a_fight_in_town_turns_the_guards(play):
    screen = beside_a_guard(play)
    for m in play.party.members:
        m.hp = m.max_hp = 9000
    press(play.sm, "a")
    press(play.sm, "up")
    fight = play.screen
    assert look(play.sm).place == "fight"
    fight.auto_combat = True
    for _ in range(60 * 600):
        play.sm.update(1 / 60)
        if fight.arena.is_finished:
            break
    assert fight.arena.is_victory
    for _ in range(60 * 10):  # the fight closes itself, and a turn is run
        if play.screen is screen:
            break
        play.sm.update(1 / 60)
    s = look(play.sm)
    assert s.place == "town" and named(s, "guard")[0].hostile


def test_on_ambrosia_what_looks_harmless_is_not_hostile(play):
    world = play.screen
    world.map_id = 13
    world._load_world_map()
    for tile, hostile in (("horse", False), ("jester", False), ("daemon", True)):
        c = next(c for c in world.creatures if c["tile_name"] == tile)
        play.party.x, play.party.y = c["x"], c["y"]
        assert {f.hostile for f in named(look(play.sm), tile)} == {hostile}


@pytest.mark.parametrize("tile", ["thief", "fighter", "wizard", "pirate"])
def test_whoever_roams_sosaria_is_a_monster(play, tile):
    """The Book of Lore has them all among its monsters."""
    play.screen.creatures = [monster(tile, 46, 19)]
    assert named(look(play.sm), tile)[0].hostile


def test_a_monster_that_stands_still_is_still_a_monster(play):
    screen = town(play, MOON)
    daemon = person(screen, "daemon", "FIXED")
    screen.avatar_x, screen.avatar_y = daemon.x + 1, daemon.y
    assert all(f.hostile for f in named(look(play.sm), "daemon"))
    assert named(look(play.sm), "daemon")


def test_lord_british(play):
    screen = town(play, BRITISH)
    king = person(screen, "lord_british")
    screen.avatar_x, screen.avatar_y = king.x, king.y + 1
    (f,) = [f for f in look(play.sm).figures if f.lord_british]
    assert (f.x, f.y, f.hostile) == (king.x, king.y, False)


@pytest.mark.parametrize("looks", ["floor", "grass", "chest"])
def test_the_castle_of_deaths_hidden_monsters_look_like_what_they_hide_as(play, looks):
    screen = town(play, EXODUS)
    hidden = person(screen, looks)
    screen.game_map.npcs = [hidden]
    screen.avatar_x, screen.avatar_y = hidden.x + 1, hidden.y
    s = look(play.sm)
    assert not s.figures and s.seen[hidden.x, hidden.y] == looks


# --- the party -----------------------------------------------------------------


def test_the_members_in_plain_numbers(play):
    a, b, c, d = play.party.members
    a.level, a.exp, a.hp, a.max_hp, a.gold, a.food = 1, 100, 33, 150, 77, 12
    b.level, b.exp, b.status = 1, 100, Status.DEAD
    c.level, c.exp = 5, 900  # wants the Mark of Kings
    d.level, d.exp = 2, 199
    m = look(play.sm).members
    assert (m[0].level, m[0].hp, m[0].max_hp, m[0].gold, m[0].food) == (1, 33, 150, 77, 12)
    assert [x.alive for x in m] == [True, False, True, True]
    assert [x.ready_to_rise for x in m] == [True, False, False, False]
    c.marks[0] = 1
    assert look(play.sm).members[2].ready_to_rise
    c.status = Status.ASHES
    assert not look(play.sm).members[2].ready_to_rise


def test_the_members_health_and_packs(play):
    a, b, c, d = play.party.members
    for m, status in zip((a, b, c, d), (Status.GOOD, Status.POISONED, Status.DEAD, Status.ASHES)):
        m.status = status
    a.keys, a.torches, a.gems = 3, 4, 5
    a.weapon, a.armor = WeaponType.SWORD, ArmorType.NONE
    a.weapons.update({WeaponType.DAGGER: 2, WeaponType.AXE: 1, WeaponType.EXOTIC: 1})
    a.armors.update({ArmorType.CLOTH: 1, ArmorType.PLATE: 1})
    m = look(play.sm).members
    assert [x.status for x in m] == ["good", "poisoned", "dead", "ashes"]
    assert (m[0].keys, m[0].torches, m[0].gems) == (3, 4, 5)
    assert (m[0].weapon, m[0].weapons, m[0].armour, m[0].armours) == ("g", "bbep", "a", "be")


def test_the_members_class_and_dexterity(play):
    """As Ztats shows them."""
    m = look(play.sm).members
    assert [x.profession for x in m] == ["Paladin", "Cleric", "Wizard", "Thief"]
    assert [x.dexterity for x in m] == [15, 14, 14, 25]


def test_what_a_class_may_use_is_what_the_game_lets_it_ready_and_wear(play):
    """Every letter tried on every member with the game's own R and W."""
    play.screen.random_encounters_enabled = False
    for who, m in enumerate(play.party.members):
        sight = look(play.sm).members[who]
        for command, letters, may in (("r", "abcdefghijklmnop", sight.may_ready), ("w", "abcdefgh", sight.may_wear)):
            m.weapons.update({kind: 2 for kind in WeaponType})
            m.armors.update({kind: 2 for kind in ArmorType})
            for letter in letters:
                for key in (command, str(who + 1), letter):
                    press(play.sm, key)
                now = look(play.sm).members[who]
                assert ((now.weapon if command == "r" else now.armour) == letter) == (letter in may), (who, letter)


def test_the_members_magic_and_prayers(play):
    """As Ztats shows them; the letters of the Cleric's book are the manual's."""
    m = look(play.sm).members
    assert [(x.mp, x.max_mp) for x in m] == [(7, 7), (24, 24), (25, 25), (0, 0)]
    assert [x.books for x in m] == ["c", "c", "w", ""]
    assert [x.prayers for x in m] == ["abcdefghijk", "abcdefghijklmnop", "", ""]
    play.party.members[0].character.profession = Profession.DRUID
    assert look(play.sm).members[0].books == "wc"


def test_craft_and_turn(play):
    assert look(play.sm).craft == "foot"
    play.party.transport = Transport.SHIP
    play.party.moves = 41
    s = look(play.sm)
    assert (s.craft, s.turn) == ("ship", 41)


def test_over_when_everyone_is_dead_or_exodus_has_fallen(play):
    assert not look(play.sm).over
    play.party.exodus_defeated = 1
    assert look(play.sm).over
    play.party.exodus_defeated = 0
    play.party.kill_all()
    assert look(play.sm).over
    play.screen.check_party_death()  # on to the title screen
    s = look(play.sm)
    assert (s.place, s.over) == ("other", True)


# --- in a dungeon ----------------------------------------------------------------


def below(play, map_id=PERINIAN, seed=1):
    """As E leaves the party: on level 1 at (1, 1), facing east, in the dark.
    The dungeon's dice are set, so the same fights come every time."""
    screen = dungeon(play, map_id)
    screen.state.rng = random.Random(seed)
    return screen


def light(play):
    play.party.members[0].torches += 1
    press(play.sm, "i")
    press(play.sm, "1")


def beside(play, tile, map_id=PERINIAN, lit=True, level=None):
    """The party on bare floor next to the dungeon's first ``tile`` (of
    ``level``, from 0), facing it, as if it had walked there."""
    screen = below(play, map_id)
    dmap, state = screen.dungeon_map, screen.state
    levels = range(dmap.levels) if level is None else [level]
    for z, y, x, facing in product(levels, range(dmap.height), range(dmap.width), Direction):
        back = (x - facing.dx) % dmap.width, (y - facing.dy) % dmap.height
        if dmap.get_tile(x, y, z) == tile and dmap.get_tile(*back, z) == DungeonTile.NOTHING:
            state.x, state.y, state.z, state.dir = *back, z, facing
            play.party.dungeon_level = z
            state.torchtime = TORCH_TURNS if lit else 0
            return screen
    raise AssertionError(tile)


def said(play, *keys):
    """The log's lines since the first of the keys."""
    heard = look(play.sm).heard
    for key in keys:
        press(play.sm, key)
    return look(play.sm, heard).said


def test_picture_in_a_dungeon_dark(play):
    below(play)
    s = look(play.sm)
    assert (s.place, s.map_id, s.level, s.facing, s.x, s.y) == ("dungeon", PERINIAN, 0, "east", 1, 1)
    assert (s.lit, s.underfoot, dict(s.seen), s.figures, s.clock, dict(s.plan)) == (False, None, {}, (), 0, {})


def test_picture_in_a_dungeon_lit(play):
    below(play)
    light(play)
    s = look(play.sm)
    assert (s.level, s.facing, s.x, s.y, s.lit, s.underfoot, s.clock) == (0, "east", 1, 1, True, "ladder_up", 1)
    # East of the ladder: three squares to a wall, and the square on each
    # side of each. The writings at (2, 1) and (1, 2) look like bare floor.
    wall, floor = "wall", "nothing"
    assert dict(s.seen) == {
        (1, 0): wall, (2, 0): wall, (3, 0): wall, (4, 0): wall, (5, 0): wall,
        (2, 1): floor, (3, 1): floor, (4, 1): floor, (5, 1): wall,
        (1, 2): floor, (2, 2): wall, (3, 2): wall, (4, 2): floor, (5, 2): wall,
    }  # fmt: skip
    assert not s.figures


def ahead(screen):
    at = screen.state
    return (at.x + at.dir.dx) % 16, (at.y + at.dir.dy) % 16


def test_a_secret_door_looks_like_a_wall_and_a_chest_like_one(play):
    screen = beside(play, DungeonTile.SECRET_DOOR)
    s = look(play.sm)
    assert s.seen[ahead(screen)] == "wall" and "secret_door" not in s.seen.values()
    screen = beside(play, DungeonTile.CHEST)
    assert look(play.sm).seen[ahead(screen)] == "chest"
    press(play.sm, "up")
    assert look(play.sm).underfoot == "chest"


def test_the_view_ends_at_a_door_and_goes_round_the_edge(play):
    below(play)
    light(play)
    state = play.screen.state
    rod = PERINIAN_ROD
    state.x, state.y, state.dir = rod.x - 2, rod.y, Direction.EAST  # two squares west of a rod, at the level's east edge
    s = look(play.sm)
    assert s.seen[rod.x, rod.y] == "mark" and s.seen[0, rod.y] == "wall"  # round the edge, and no further
    assert (1, rod.y) not in s.seen
    assert {square[0] for square in s.seen} == {rod.x - 2, rod.x - 1, rod.x, 0}


def test_a_fountain_and_a_rod_show_by_their_question_lit_or_not(play):
    beside(play, DungeonTile.MARK_KINGS, lit=False)
    press(play.sm, "up")
    s = look(play.sm)
    assert (s.question, s.underfoot, s.lit, dict(s.seen)) == ("rod:member", "mark", False, {})
    press(play.sm, "escape")
    assert look(play.sm).underfoot is None  # dark, and nothing asked
    beside(play, DungeonTile.FOUNTAIN_CURE)
    press(play.sm, "up")
    s = look(play.sm)
    assert (s.question, s.underfoot, dict(s.seen)) == ("fountain:member", "fountain_untyped", {})  # its picture is up
    press(play.sm, "escape")
    s = look(play.sm)
    assert s.underfoot == "nothing" and s.seen  # a fountain is not drawn at the party's feet


def test_a_rod_leaves_its_mark_on_who_touches_it(play):
    beside(play, DungeonTile.MARK_KINGS)
    assert all(not m.marks for m in look(play.sm).members)
    lines = said(play, "up", "2")
    s = look(play.sm)
    assert "IT LEFT A MARK!" in lines
    assert [m.marks for m in s.members] == [frozenset(), frozenset({"kings"}), frozenset(), frozenset()]
    assert s.members[1].hp == s.members[1].max_hp - ROD_HURT


def test_the_gems_plan(play):
    screen = below(play)
    play.party.members[1].gems = 1
    press(play.sm, "p")
    press(play.sm, "2")
    s = look(play.sm)
    assert (s.waiting, len(s.plan), dict(s.seen)) == ("view", 16 * 16, {})
    level = screen.dungeon_map.tiles[0]
    told = {"nothing", "wall", "door", "secret_door", "ladder_up", "ladder_down", "ladder_up_down"}
    for (x, y), name in s.plan.items():
        tile = level[y][x].name.lower()
        assert name == (tile if tile in told else SOMETHING)
    assert s.plan[5, 6] == "secret_door" and s.plan[PERINIAN_ROD.x, PERINIAN_ROD.y] == SOMETHING  # told from a wall; a rod is not told
    press(play.sm, "return")
    assert not look(play.sm).plan


def test_the_clock_counts_every_command_and_no_other_key(play):
    below(play)
    press(play.sm, "left")  # north, to the wall
    press(play.sm, "up")  # refused
    press(play.sm, "d")  # no ladder down
    assert look(play.sm).clock == 3
    press(play.sm, "i")
    assert look(play.sm).clock == 3  # the question is open
    press(play.sm, "escape")
    assert look(play.sm).clock == 4
    assert look(play.sm).turn == play.party.moves == 0  # the game's own counter stands still


def lines_of(tile, map_id=PERINIAN, keys=("up",)):
    return pytest.param(tile, map_id, keys, id=tile.name.lower())


@pytest.mark.parametrize(
    "tile, map_id, keys",
    [
        lines_of(DungeonTile.GREMLINS),
        lines_of(DungeonTile.WIND_TRAP),
        lines_of(DungeonTile.MISTY_WRITINGS),
        lines_of(DungeonTile.TIME_LORD, TIME),
        lines_of(DungeonTile.FOUNTAIN_HEAL, keys=("up", "1")),
        lines_of(DungeonTile.FOUNTAIN_CURE, keys=("up", "1")),
        lines_of(DungeonTile.FOUNTAIN_POISON, keys=("up", "1")),
        lines_of(DungeonTile.FOUNTAIN_ACID, DARDIN, ("up", "1")),
    ],
)
def test_the_log_lines_are_read(play, tile, map_id, keys):
    """What looked like floor says what it was, and a fountain its kind."""
    screen = beside(play, tile, map_id)
    lines = said(play, *keys)
    text = SAYS[tile]
    assert any(line and text.startswith(line) for line in lines)  # its first line, as the log breaks it
    assert "".join(text.split()) in "".join("".join(lines).split())
    if tile == DungeonTile.MISTY_WRITINGS:
        assert screen.dungeon_map.level_texts[screen.state.z] in lines
    if tile == DungeonTile.WIND_TRAP:
        assert not look(play.sm).lit


@pytest.mark.parametrize("dodged", [True, False])
def test_a_trap_is_read_sprung_or_evaded(play, dodged):
    screen = beside(play, DungeonTile.PIT_TRAP)
    dodge = look(play.sm).members[0].disarm
    seed = next(n for n in range(99) if (random.Random(n).randint(0, 255) < dodge) == dodged)
    screen.state.rng = random.Random(seed)
    lines = said(play, "up")
    assert SAYS[DungeonTile.PIT_TRAP] in lines and ("EVADED!!" in lines) == dodged


def test_the_refusals_are_read(play):
    below(play)
    assert "INVALID CMD!" in said(play, "d")  # the way in is a ladder up only
    assert "INVALID MOVE!" in said(play, "left", "up")  # north of it is a wall
    assert "NONE LEFT!" in said(play, "i", "1")
    play.party.members[0].torches = 0
    beside(play, DungeonTile.DOOR)
    assert "NOT HERE!" in said(play, "up", "left")  # no turning in a doorway
    assert look(play.sm).facing == play.screen.state.dir.name.lower()


def test_nothing_is_said_without_an_earlier_picture(play):
    below(play)
    press(play.sm, "space")
    s = look(play.sm)
    assert s.said == () and s.heard == len(play.screen.text_log.history)
    assert look(play.sm, s.heard).said == ()
    press(play.sm, "space")
    assert look(play.sm, s.heard).said == ("Pass", ITS_DARK)  # no torch burns


# --- looking is free -----------------------------------------------------------


def test_looking_changes_nothing_and_rolls_no_dice(play):
    world = play.screen
    world.creatures = [monster("orc", 46, 19)]
    for screen in (world, town(play, BRITISH), dungeon(play)):
        before = (
            random.getstate(), play.party.to_dict(), copy.deepcopy(world.creatures),
            world.whirlpool.to_dict(), len(screen.text_log.history), list(play.sm.screen_stack),
            [(n.x, n.y, n.movement) for n in getattr(getattr(screen, "game_map", None), "npcs", ())],
        )
        first = look(play.sm)
        assert look(play.sm) == first
        assert before == (
            random.getstate(), play.party.to_dict(), world.creatures,
            world.whirlpool.to_dict(), len(screen.text_log.history), list(play.sm.screen_stack),
            [(n.x, n.y, n.movement) for n in getattr(getattr(screen, "game_map", None), "npcs", ())],
        )


def test_the_picture_does_not_move_with_the_game(play):
    play.screen.creatures = [monster("orc", 46, 19)]
    s = look(play.sm)
    play.screen.creatures[0]["x"] = 47
    play.party.members[0].hp = 1
    assert named(s, "orc")[0].x == 46 and s.members[0].hp == 150
