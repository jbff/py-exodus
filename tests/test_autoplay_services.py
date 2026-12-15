"""Autoplay's map of which town sells what (autoplay/services.py), checked
against the game's own shop data: every grocer, healer, guild, weapon and
armour shop, pub and oracle is on it, and autoplay can use the ones it
was missing (user 2026-12-15: Moon's grocer, with the party inside Moon)."""
from __future__ import annotations

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.autoplay import AutoPlayController, services
from py_exodus.autoplay.nav import find_2d_step
from py_exodus.autoplay.planner import GUILD_TOWN_IDS, Goal
from py_exodus.constants import ArmorType, Profession, Race, Sex, Status, Transport, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine
from py_exodus.world.loader import load_map

TABLES = {
    "FOOD": services.GROCERS,
    "HEALER": services.HEALERS,
    "GUILDITEM": services.GUILDS,
    "WEAPON": services.WEAPON_SHOPS,
    "ARMOR": services.ARMOUR_SHOPS,
    "TAVERNINFO": services.PUBS,
    "ORACLEINFO": services.ORACLES,
}
#: Behind locked doors (Death Gulch's way in is _death_gulch_way) or, at
#: Fawn's grocer, across a row of wandering thieves and a door.
NOT_ON_AN_OPEN_WALK = {("FOOD", 10), ("TAVERNINFO", 9), ("TAVERNINFO", 10), ("ORACLEINFO", 1), ("FOOD", 12)}


@pytest.fixture(scope="module")
def am():
    pygame.init()
    mgr = AssetManager("data")
    mgr.load_all()
    yield mgr
    pygame.quit()


@pytest.fixture(autouse=True)
def _no_user_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _vendors(am, mid):
    """(type, x, y) of every shopkeeper on map ``mid``."""
    out = []
    for npc in load_map(mid, am).npcs:
        v = getattr(npc, "vendor", None) or am.get_vendor(mid, npc.x, npc.y)
        if v is not None:
            out.append((v.vendor_type, npc.x, npc.y))
    return out


def test_every_shop_in_the_game_is_on_the_map(am):
    real = {kind: set() for kind in TABLES}
    for mid in range(1, 13):
        for kind, _x, _y in _vendors(am, mid):
            if kind in real:
                real[kind].add(mid)
    assert real["FOOD"] and real["HEALER"]
    assert {kind: set(table) for kind, table in TABLES.items()} == real
    assert GUILD_TOWN_IDS == frozenset(services.GUILDS)


def test_every_gate_is_the_towns_own(am):
    gates = {p.dest_map_id: (p.x, p.y) for p in load_map(0, am).portals if 1 <= p.dest_map_id <= 12}
    for table in TABLES.values():
        for mid in table:
            assert services.GATES[mid] == gates[mid]


def test_every_stand_faces_its_shopkeeper_and_can_be_walked_to(am):
    portals = {p.dest_map_id: (p.start_x, p.start_y) for p in load_map(0, am).portals}
    for kind, table in TABLES.items():
        for mid, stand in table.items():
            keepers = [(x, y) for k, x, y in _vendors(am, mid) if k == kind]
            assert any(abs(stand[0] - x) + abs(stand[1] - y) <= 2 for x, y in keepers), (kind, mid)
            if (kind, mid) in NOT_ON_AN_OPEN_WALK:
                continue
            tmap = load_map(mid, am)
            tmap.npcs = []
            assert find_2d_step(tmap, portals[mid], stand, Transport.FOOT) is not None, (kind, mid)


def _party(gold_each=300, food=40, level=5):
    party = Party(members=[], x=44, y=20, map_id=0, transport=Transport.FOOT, gold=0, food=0)
    for name, sex, race, prof in (
        ("SHADOW", Sex.MALE, Race.FUZZY, Profession.THIEF),
        ("GRUMM", Sex.MALE, Race.DWARF, Profession.FIGHTER),
        ("SERENA", Sex.FEMALE, Race.HUMAN, Profession.CLERIC),
        ("ZIRCON", Sex.MALE, Race.ELF, Profession.WIZARD),
    ):
        c = Character(name=name, sex=sex, race=race, profession=prof, gold=gold_each)
        c.level, c.exp = level, level * 100
        c.max_hp = c.hp = level * 100 + 50
        c.weapons[WeaponType.SWORD] = 1
        c.weapon = WeaponType.SWORD
        c.armors[ArmorType.PLATE] = 1
        c.armor = ArmorType.PLATE
        party.add_member(c)
    for m in party.members:
        m.food, m.gold = food, gold_each
    return party


def _play_inside(am, party, mid, done, steps=900):
    """Autoplay from the town's entrance until ``done``; never outside."""
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=mid, start_x=1, start_y=32)
    sm.set_screen(ts)
    ctrl = AutoPlayController(enabled=True)
    for _ in range(steps):
        ctrl.step(sm)
        if done() or sm.current_screen is not ts:
            break
    return done()


@pytest.mark.parametrize("mid", [5, 7, 9])
def test_a_hungry_party_inside_buys_its_food_there(am, mid):
    """Moon, Devil Guard and Montor West: the party used to walk out to
    another town's grocer."""
    party = _party()
    assert _play_inside(am, party, mid, lambda: all(m.food >= 100 for m in party.members))


@pytest.mark.parametrize("mid", [7, 12])
def test_the_dead_are_raised_by_the_healer_there(am, mid):
    party = _party(food=400)
    party.members[1].status, party.members[1].hp = Status.DEAD, 0
    if mid == 12:  # the Exotics in hand: the island no longer holds errands back
        for m in party.members:
            m.weapons[WeaponType.EXOTIC] = m.armors[ArmorType.EXOTIC] = 1
    assert _play_inside(am, party, mid, lambda: party.members[1].status == Status.GOOD)


def test_raised_and_hungry_in_moon_eats_before_it_leaves(am):
    """43290's moment: the Cleric raised in Moon with 845 gold and 72
    rations; the party set off for Yew's grocer with the Cleric at 2 HP."""
    party = _party(gold_each=212, food=73, level=3)
    party.members[2].status, party.members[2].hp = Status.DEAD, 0
    assert _play_inside(
        am, party, 5,
        lambda: party.members[2].status == Status.GOOD and all(m.food >= 75 for m in party.members),
        steps=2000,
    )


def _choices(am, party, goal):
    sm = StateMachine(asset_mgr=am, audio=None)
    ow = OverworldScreen(party=party, asset_mgr=am, random_encounters=False)
    ow.creatures = []
    sm.set_screen(ow)
    living = [m for m in party.members if not m.is_dead()]
    dest, _ = AutoPlayController(enabled=True)._destination_for(
        sm, ow, ow.game_map, party, party.x, party.y, goal, living, 0
    )
    return dest.tiles


def test_every_grocer_is_a_choice_for_a_food_run(am):
    tiles = _choices(am, _party(food=20), Goal.BUY_FOOD)
    assert {services.GATES[m] for m in (3, 4, 5, 6, 7, 9, 12)} <= tiles


@pytest.mark.parametrize("has_exotics", [False, True])
def test_fawns_healer_only_while_the_goal_holds_inside(am, has_exotics):
    """The Exotics' island holds the healer's errands back from a party
    still to dig there: sailing for Fawn would turn the goal off on arrival
    and on again away from it, as its grocer once did."""
    party = _party(food=400)
    party.members[1].status, party.members[1].hp = Status.DEAD, 0
    if has_exotics:
        for m in party.members:
            m.weapons[WeaponType.EXOTIC] = m.armors[ArmorType.EXOTIC] = 1
    tiles = _choices(am, party, Goal.RESURRECT_DEAD)
    assert (services.GATES[12] in tiles) is has_exotics
    assert {services.GATES[m] for m in (1, 4, 5, 7)} <= tiles
