"""The boxes on the notebook's Quest page (ui/clue_marks.py), and who the
party has met and heard in a town (autoplay/town_folk.py)."""
from __future__ import annotations

import json

import pygame
import pytest

from py_exodus.autoplay import batch, discovery, map_memory, town_folk
from py_exodus.autoplay import dungeon_knowledge as dk
from py_exodus.autoplay.notetaker import NoteTaker
from py_exodus.constants import ArmorType, Direction, WeaponType
from py_exodus.entities.party import Party
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine
from py_exodus.ui import clue_marks, notebook
from py_exodus.ui.clue_marks import DAWN, DONE, HALF, OPEN, Mark
from py_exodus.ui.clue_marks import DEVIL_GUARD as GUARD, MONTOR_EAST as EAST, MONTOR_WEST as WEST
from py_exodus.world.loader import load_map

GATE = (1, 32)


@pytest.fixture(scope="module")
def am():
    pygame.init()
    return batch._assets()


@pytest.fixture
def party():
    party = batch.build_party()
    party.discovery = discovery.new_notebook()
    return party


def know(party, *facts):
    party.discovery["facts"] = list(facts)


def mark(party, am, fact):
    know(party, *{*party.discovery["facts"], fact})
    return clue_marks.marks(party, party.discovery, am)[fact]


def look_over(party, am, map_id):
    """The whole of the town seen, with everybody where they belong."""
    town, every = load_map(map_id, am), {(x, y) for x in range(64) for y in range(64)}
    town_folk.note(party, party.discovery, map_id, town.npcs, every, ())
    map_memory.note_seen(party.discovery, map_id, every)
    return town


def hear(party, town, map_id, skip=()):
    everybody = [n.number for n in filter(town_folk.is_townsfolk, town.npcs) if n.conversation not in skip]
    town_folk.note(party, party.discovery, map_id, town.npcs, (), everybody)


def test_only_a_clue_that_sends_the_party_somewhere_has_a_box(am, party):
    know(party, *discovery.FACT_NOTES)
    assert set(clue_marks.marks(party, party.discovery, am)) == {
        "montors", "devil_guard", "exotics_dawn", "dawn_where", "fire_dungeon", "ambrosia", "snake",
        "jester", "time_lord", "pray", "circle", "mark_kings", "search", "dig_isles",
    }  # fmt: skip
    know(party, "montors", "bribe")
    assert clue_marks.marks(party, party.discovery, am) == {"montors": Mark()}


def test_the_montors_are_ticked_once_everybody_in_both_is_heard(am, party):
    assert mark(party, am, "montors") == Mark(OPEN)
    town = look_over(party, am, EAST)
    assert mark(party, am, "montors") == Mark(HALF, "East: someone's still to be heard, West: not been there yet")
    hear(party, town, EAST)
    town = look_over(party, am, WEST)
    hear(party, town, WEST, skip=("<SEARCH> THE SHRINES!", "<SEARCH> FOR CARDS!"))
    assert mark(party, am, "montors") == Mark(HALF, "East ✓, West: someone's still behind a door")
    hear(party, town, WEST)
    assert mark(party, am, "montors") == Mark(DONE)


@pytest.mark.parametrize("fact, map_id", [("devil_guard", GUARD), ("exotics_dawn", DAWN)])
def test_a_town_is_ticked_once_everybody_there_is_heard(am, party, fact, map_id):
    hear(party, look_over(party, am, map_id), map_id)
    assert mark(party, am, fact) == Mark(DONE)


@pytest.mark.parametrize("map_id", (EAST, WEST, GUARD, DAWN))
def test_nothing_is_said_of_people_not_seen(am, party, map_id):
    screen = TownScreen(party=party, map_id=map_id, asset_mgr=am, start_x=GATE[0], start_y=GATE[1])
    NoteTaker().watch_map(screen)
    folk = party.discovery["folk"][str(map_id)]
    assert not folk["met"]
    assert clue_marks._town(party, party.discovery, map_id, am) == Mark(HALF, "not all of it seen yet")


def test_someone_with_no_way_to_them_at_all_is_not_waited_for(am, party):
    town = look_over(party, am, 1)
    waiting = town_folk.left(party, party.discovery, 1, town, (32, 62))
    assert waiting.people
    cleric = next(n for n in town.npcs if (n.start_x, n.start_y) == (49, 10))  # across the water
    everybody = [n.number for n in filter(town_folk.is_townsfolk, town.npcs) if n is not cleric]
    town_folk.note(party, party.discovery, 1, town.npcs, (), everybody)
    assert town_folk.left(party, party.discovery, 1, town, (32, 62)) == (False, False, False)


def test_talking_by_hand_is_kept_with_the_game(am):
    party = batch.build_party()
    screen = TownScreen(party=party, map_id=EAST, asset_mgr=am, start_x=7, start_y=29)
    notes = NoteTaker()
    notes.watch_map(screen)
    cleric = next(n for n in screen.game_map.npcs if n.conversation == "4 CARDS, 4 PANELS")
    folk = party.discovery["folk"][str(EAST)]
    assert folk["met"][str(cleric.number)] == [7, 28] and not folk["heard"]
    screen._talk_to_direction(Direction.NORTH)
    notes.watch_map(screen)
    assert folk["heard"] == [cleric.number]
    again = Party.from_dict(json.loads(json.dumps(party.to_dict())))
    assert again.discovery["folk"] == party.discovery["folk"]


def test_an_older_save_tells_whom_it_had_met_and_heard(am, party):
    nb, town = party.discovery, look_over(party, am, EAST)
    del nb["folk"]
    discovery.learn(nb, "<INSERT> CARDS INTO PANELS!", "MONTOR EAST")
    folk = town_folk.record(party, nb, EAST, town.npcs)
    by_line = {n.conversation: n.number for n in town.npcs}
    assert len(folk["met"]) == 7 and folk["heard"] == [by_line["<INSERT> CARDS INTO PANELS!"]]
    assert "folk" not in nb
    # What either autoplay had written of whom it heard.
    nb["talked"][str(EAST)] = [[7, 28]]
    party.autoplay2 = {"book": {"heard_in": {str(EAST): [by_line["JOLLY JOE: HO HO HO!"]]}}}
    assert set(town_folk.record(party, nb, EAST, town.npcs)["heard"]) == {
        by_line[line] for line in ("<INSERT> CARDS INTO PANELS!", "4 CARDS, 4 PANELS", "JOLLY JOE: HO HO HO!")
    }


def test_a_gem_shows_the_town_and_not_who_is_there(am, party):
    map_memory.note_mapped(party.discovery, EAST)
    assert mark(party, am, "montors").note.startswith("East: not all of it seen yet")
    screen = TownScreen(party=party, map_id=EAST, asset_mgr=am, start_x=7, start_y=29)
    NoteTaker().watch_map(screen)
    assert party.discovery["folk"][str(EAST)]["met"]


@pytest.mark.parametrize("fact, told", clue_marks.TOLD.items())
def test_someone_who_knows_something_is_ticked_once_it_is_told(am, party, fact, told):
    assert mark(party, am, fact) == Mark(OPEN)
    know(party, fact, told)
    assert mark(party, am, fact) == Mark(DONE)


@pytest.mark.parametrize("fact, map_id", [("dawn_where", DAWN), ("ambrosia", 13), ("snake", 2)])
def test_a_place_is_ticked_once_the_party_has_been_there(am, party, fact, map_id):
    assert mark(party, am, fact) == Mark(OPEN)
    map_memory.note_seen(party.discovery, map_id, {(5, 5)})
    assert mark(party, am, fact) == Mark(DONE)


def test_the_dungeon_of_fire_is_ticked_at_its_bottom(am, party):
    dk.record_sight(party.discovery, 17, 0, {(1, 1)})
    assert mark(party, am, "fire_dungeon") == Mark(HALF, "been in, not to the bottom yet")
    dk.record_sight(party.discovery, 17, 7, {(1, 1)})
    assert mark(party, am, "fire_dungeon") == Mark(DONE)


def test_the_mark_of_kings_is_for_everybody(am, party):
    assert mark(party, am, "mark_kings") == Mark(OPEN)
    for m in party.members[:2]:
        m.marks[0] = 1
    assert mark(party, am, "mark_kings") == Mark(HALF, "2 of 4 have it")
    for m in party.members:
        m.marks[0] = 1
    assert mark(party, am, "mark_kings") == Mark(DONE)


def test_the_cards_are_ticked_when_the_party_knows_there_are_no_more(am, party):
    assert mark(party, am, "search") == Mark(OPEN)
    party.members[1].cards[1] = 1
    assert mark(party, am, "search") == Mark(HALF, "Sol ✓")
    party.members[0].cards[:] = [1, 1, 1, 1]
    assert mark(party, am, "search").state == HALF  # nobody has said there are four
    know(party, "search", "card_names")
    assert mark(party, am, "search") == Mark(DONE)


def test_the_isles_are_ticked_once_both_exotics_are_dug_up(am, party):
    assert mark(party, am, "dig_isles") == Mark(OPEN)
    party.members[2].weapons[WeaponType.EXOTIC] = 1
    assert mark(party, am, "dig_isles") == Mark(HALF, "Weapon ✓")
    party.members[0].armor = ArmorType.EXOTIC
    assert mark(party, am, "dig_isles") == Mark(DONE)


def test_the_quest_page_draws_every_kind_of_box(am, party):
    party.members[1].cards[1] = 1
    know(party, "search", "ambrosia", "pray", "evocare")
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    sm.push_screen(notebook.NotebookScreen(party, return_screen=sm.current_screen, manager=sm))
    blocks = dict(sm.current_screen._blocks(party.discovery))
    assert blocks["Ambrosia and the Cards"][:3] == [
        ("half", "Search the shrines for cards", ""), ("note", "Sol ✓", ""), ("done", "Seek lost Ambrosia", ""),
    ]  # a card in hand: the party has been there
    assert ("done", "Pray in the Circle of Light", "") in blocks["Exodus and the Snake"]
    assert ("fact", "The word is EVOCARE", "") in blocks["Exodus and the Snake"]
    for size in ((960, 720), (320, 200)):
        sm.render(pygame.Surface(size))
