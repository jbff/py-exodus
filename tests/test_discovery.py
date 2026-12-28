"""Discovery mode (autoplay/discovery.py): an autoplay that acts only on
what it has been told. Design: docs/analysis/2026-12-08-discovery-mode-
clue-survey.md (the user's decisions are its sections 8 and 10.13)."""
from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import json
from pathlib import Path

import pygame
import pytest

from py_exodus.autoplay import batch, discovery
from py_exodus.autoplay.controller import AutoPlayController
from py_exodus.autoplay.planner import Goal, evaluate_goal
from py_exodus.constants import Status
from py_exodus.entities.party import Party
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def am():
    pygame.init()
    yield batch._assets()


@pytest.fixture(autouse=True)
def _no_user_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _party(discovery_on: bool = True, places: bool = True):
    """A party with discovery mode on; ``places``: every gate already seen."""
    party = batch.build_party()
    party.discovery_active = discovery_on
    if discovery_on and places:
        discovery.notebook(party)["places"] = list(discovery.PLACES)
    return party


# --- the clue graph (survey 10.10) -------------------------------------------


def _speakers(am) -> dict[str, set]:
    """Every line the game can show, normalized, with where it comes from."""
    from py_exodus.screens import town
    from py_exodus import special_commands
    from py_exodus.world.loader import load_map

    found: dict[str, set] = {}

    def add(text, where):
        if text:
            found.setdefault(discovery.normalize(str(text)), set()).add(where)

    for mid in range(1, 13):
        for npc in load_map(mid, am).npcs:
            add(npc.conversation, mid)
    shops = json.loads((ROOT / "assets/data/shops.json").read_text())
    for kind in ("TAVERNINFO", "ORACLEINFO"):
        for item in shops["classes"][kind]["items"]:
            if item.get("line"):
                add(item["line"], kind.lower())
    for mid in range(14, 21):
        for text in getattr(load_map(mid, am), "level_texts", ()) or ():
            add(text, mid)
    add(town._LB_REFUSALS["mark"], "lord_british")
    add(special_commands.VISION, "yew_prayer")
    from py_exodus.world.dungeon import TIME_LORD_VISION

    add(TIME_LORD_VISION, "time_lord")
    return found


def test_every_clue_is_a_line_the_game_shows(am):
    """A clue fragment that no speaker says would never be heard: the mode
    would wait on it forever. Catches a line changed in the data."""
    corpus = _speakers(am)
    missing = [
        frag for frag, _facts in discovery.CLUES
        if not any(discovery.normalize(frag) in line for line in corpus)
    ]
    assert missing == []


def test_the_clue_graph_closes(am):
    """Start knowing nothing; add every fact whose speaker stands somewhere
    the mode goes (the towns it canvasses, the pubs and oracles it buys
    from, Yew's prayer, the dungeons it peers, the Time Lord); every fact a
    gate asks for is reached."""
    corpus = _speakers(am)
    goes = set(discovery.MAINLAND_TOWNS) | set(discovery.FAR_TOWNS) | {
        discovery.DAWN_MAP, "taverninfo", "oracleinfo", "lord_british", "yew_prayer",
        "time_lord", 19, 20,
    }
    held: set[str] = set()
    for frag, facts in discovery.CLUES:
        where = set().union(*(w for line, w in corpus.items() if discovery.normalize(frag) in line))
        if where & goes:
            held |= set(facts)
    needed = {
        "mark_kings", "exotics", "dig", "dig_isles", "ambrosia", "whirlpool", "shrines",
        "search", "marks_dungeons", "fire_dungeon", "snake", "invoke", "pray", "evocare",
        "insert", "time_lord", "card_order",
    }
    assert needed - held == set()
    assert "mark_snake" in held or "mark_names" in held


# --- the notebook ----------------------------------------------------------


def test_a_wrapped_line_is_still_heard():
    nb = discovery.new_notebook()
    new = discovery.learn(nb, "EXODUS LIES\nBEYOND THE   SILVER SNAKE!", "BRITAIN")
    assert new == ["snake"]
    assert nb["heard"] == [["EXODUS LIES BEYOND THE SILVER SNAKE", "BRITAIN"]]
    assert discovery.learn(nb, "EXODUS LIES BEYOND THE SILVER SNAKE!", "BRITAIN") == []
    assert len(nb["heard"]) == 1


def test_the_notebook_is_saved_with_the_game():
    party = _party()
    nb = discovery.notebook(party)
    discovery.learn(nb, "<DIG> ON ISLES", "DAWN")
    nb["pub"] = 4
    loaded = Party.from_dict(json.loads(json.dumps(party.to_dict())))
    assert loaded.discovery["facts"] == ["dig_isles"]
    assert loaded.discovery["pub"] == 4
    # A walkthrough game's save carries no notebook.
    assert "discovery" not in batch.build_party().to_dict()


# --- the gates -------------------------------------------------------------


def test_walkthrough_ignores_the_notebook():
    from py_exodus.autoplay.planner import _walkthrough_goal

    party = _party(discovery_on=False)
    party.discovery = discovery.new_notebook()
    for m in party.members:
        m.level = 5
    assert evaluate_goal(party, map_id=0) == _walkthrough_goal(party, map_id=0)


def _gated(party, goal, map_id=0):
    return discovery.gate(party, goal, map_id)


def test_the_mark_of_kings_waits_for_lord_british():
    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.exp = 5, 400  # not ready to rise: he says nothing of the mark
    assert _gated(party, Goal.GET_MARK_KINGS) != Goal.ASK_LORD_BRITISH
    party.members[0].exp = 600  # ready: "SEEK YE, THE MARK OF KINGS!"
    assert _gated(party, Goal.GET_MARK_KINGS) == Goal.ASK_LORD_BRITISH
    discovery.learn(nb, "WELCOME MY CHILD SEEK YE, THE MARK OF KINGS!", "CASTLE")
    party.members[0].gold = 1000
    assert _gated(party, Goal.GET_MARK_KINGS) == Goal.BUY_TORCHES  # to search by
    party.members[0].torches = 10
    # Dardin's first two levels are peered first: gems.
    assert _gated(party, Goal.GET_MARK_KINGS) == Goal.BUY_GEMS
    party.members[0].gems = 2
    assert _gated(party, Goal.GET_MARK_KINGS) == Goal.GET_MARK_KINGS


def test_digging_waits_for_dawn_and_the_isles():
    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level = 6
    nb["canvassed"] = {str(t): [False, False, False] for t in discovery.MAINLAND_TOWNS}
    assert _gated(party, Goal.DIG_EXOTICS) != Goal.DIG_EXOTICS
    discovery.learn(nb, "'DAWN' COMES EACH NEW PAIR!", "BRITAIN")
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.DAWN_WIZARDS
    discovery.learn(nb, "<DIG> UP EXOTICS", "DAWN")
    assert discovery.open_questions(nb) == ["dig where?"]
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.DAWN_WIZARDS
    # Dawn heard out, the wizard fight (and its eight guards) waits for
    # level 8 (seed 3, 2026-12-12: wiped by the guards at 5/5/2/5).
    nb["canvassed"][str(discovery.DAWN_MAP)] = [False, False, False]
    assert _gated(party, Goal.DIG_EXOTICS) != Goal.DAWN_WIZARDS
    for m in party.members:
        m.level = discovery.DAWN_FIGHT_LEVEL
    # ... and for the gold to bribe all eight guards (user 2026-12-14).
    for m in party.members:
        m.gold = 0
    assert _gated(party, Goal.DIG_EXOTICS) != Goal.DAWN_WIZARDS
    # Not forever: ready that long without the gold, it goes in anyway
    # (batch 1ef9999 seeds 7, 16, 60).
    party.moves = getattr(party, "moves", 0) + discovery.DAWN_GOLD_WAIT_MOVES
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.DAWN_WIZARDS
    party.moves -= discovery.DAWN_GOLD_WAIT_MOVES
    party.members[0].gold = discovery.DAWN_BRIBE_GOLD
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.DAWN_WIZARDS
    discovery.learn(nb, "<DIG> ON ISLES", "DAWN")
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.DIG_EXOTICS


def test_the_castle_waits_for_the_time_lord_the_prayer_and_every_line():
    party = _party()
    nb = discovery.notebook(party)
    party.members[0].gold = 5000
    for line in ("EXODUS LIES BEYOND THE SILVER SNAKE", "'INVOKE' THE SILVER SNAKE",
                 "<INSERT> CARDS INTO PANELS", "SEEK YE OUT THE LORD OF TIME",
                 "<PRAY> IN THE CIRCLE OF LIGHT"):
        discovery.learn(nb, line, "X")
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.BUY_TORCHES
    party.members[0].torches = 40
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.BUY_GEMS  # the Time dungeon's 8 levels
    party.members[0].gems = 8
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.SEEK_TIME_LORD
    discovery.learn(nb, "HE TELLS YOU THE ONE WAY IS LOVE, SOL, MOONS & DEATH", "TIME")
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.PRAY_YEW
    discovery.learn(nb, "YELL 'EVOCARE'", "YEW")
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.BUY_CLUES
    nb["pub"], nb["oracle"] = discovery.PUB_LINES, discovery.ORACLE_LINES
    assert _gated(party, Goal.CONQUER_EXODUS) == Goal.CONQUER_EXODUS


def test_unbought_lines_give_gold_a_use():
    from py_exodus.autoplay.planner import gold_has_a_use

    party = _party()
    nb = discovery.notebook(party)
    nb["pub"], nb["oracle"] = 9, 8
    assert discovery.lines_cost(party) == 900
    for m in party.members:
        m.cards = [1, 1, 1, 1]
    assert gold_has_a_use(party)


def test_curiosity_canvasses_the_home_towns_first():
    party = _party()
    nb = discovery.notebook(party)
    assert set(discovery.canvass_candidates(party, nb)) == {1, 3}  # the castle and Britain
    assert _gated(party, Goal.GRIND_AND_LEVEL) == Goal.CANVASS_TOWN


# --- the controller ----------------------------------------------------------


def _in_town(am, party, map_id, at):
    sm = StateMachine(asset_mgr=am, audio=None)
    ts = TownScreen(party=party, asset_mgr=am, map_id=map_id, start_x=at[0], start_y=at[1])
    sm.set_screen(ts)
    return sm, ts


def test_the_pub_sells_its_lines_cheapest_first(am, monkeypatch):
    """With nothing left to outfit (gear comes first:
    test_britain_outfits_before_the_pub)."""
    from py_exodus.autoplay import controller

    monkeypatch.setattr(controller, "best_shop_upgrade", lambda *a, **k: None)
    party = _party()
    party.members[0].gold = 400
    sm, ts = _in_town(am, party, 3, (23, 17))  # Britain, at the pub's door
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    for _ in range(200):
        ctrl.step(sm)
        if party.discovery["pub"] >= 3 and not ts.text_log.is_waiting_for_input:
            break
    nb = party.discovery
    assert nb["pub"] >= 3
    assert {"ambrosia", "dawn", "moongates"} <= set(nb["facts"])
    assert party.discovery_toasts  # the pop-up; the message window is the game's own
    assert not any("Noted" in line for line in ts.text_log.history)


def test_canvassing_britain_hears_the_snake(am):
    party = _party()
    sm, ts = _in_town(am, party, 3, (1, 32))
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    for _ in range(1500):
        ctrl.step(sm)
        if "snake" in (party.discovery or {}).get("facts", ()):
            break
    assert "snake" in party.discovery["facts"]
    assert ["EXODUS LIES BEYOND THE SILVER SNAKE", "BRITAIN"] in party.discovery["heard"]


def test_the_exotics_lie_on_the_isles_it_digs(am):
    from py_exodus.autoplay.trip import terrain_for
    from py_exodus.world.loader import load_map

    gmap = load_map(0, am)
    party = _party()
    terr = terrain_for(gmap, party, 0)
    portals = {(p.x, p.y) for p in gmap.portals}
    tiles = [t for isle in discovery.isle_tiles(gmap, terr, portals) for t in isle]
    assert (33, 3) in tiles and (19, 44) in tiles
    assert len(tiles) <= 80


# --- places (user 2026-12-11: the US cloth map marks none) --------------------


def test_a_bare_map_knows_no_place():
    party = _party(places=False)
    nb = discovery.notebook(party)
    assert nb["places"] == []
    assert discovery.canvass_candidates(party, nb) == []
    for m in party.members:
        m.level = 3
    assert discovery.curiosity(party, nb) == Goal.EXPLORE


def test_a_gate_in_view_is_a_place_found():
    nb = discovery.new_notebook()
    view = {(x, y) for x in range(40, 51) for y in range(13, 24)}
    assert sorted(discovery.see(nb, view)) == [1, 3]  # the castle and Britain
    assert discovery.see(nb, view) == []
    assert discovery.seen_count(nb) == len(view)


def test_dawn_is_seen_only_while_it_is_there():
    nb = discovery.new_notebook()
    view = {(x, y) for x in range(32, 43) for y in range(48, 59)}
    assert discovery.DAWN_MAP not in discovery.see(nb, view, dawn_open=False)
    assert discovery.see(nb, view, dawn_open=True) == [discovery.DAWN_MAP]


def test_the_jester_says_where_dawn_is():
    nb = discovery.new_notebook()
    discovery.learn(nb, "WEST-8, SOUTH-35, AND AWAIT DAWN!", "CASTLE")
    assert discovery.place_known(nb, discovery.DAWN_MAP)


def test_an_unseen_dungeon_is_looked_for():
    party = _party(places=False)
    nb = discovery.notebook(party)
    discovery.learn(nb, "SEEK YE, THE MARK OF KINGS!", "CASTLE")
    assert _gated(party, Goal.GET_MARK_KINGS) == Goal.EXPLORE
    discovery.know_place(nb, 15)
    assert _gated(party, Goal.GET_MARK_KINGS) != Goal.EXPLORE


def test_an_unseen_dawn_is_watched_for():
    party = _party(places=False)
    nb = discovery.notebook(party)
    for m in party.members:
        m.level = 6
    discovery.learn(nb, "<DIG> UP EXOTICS", "GREY")
    discovery.learn(nb, "'DAWN' COMES EACH NEW PAIR!", "BRITAIN")
    assert _gated(party, Goal.DIG_EXOTICS) == Goal.WATCH_FOR_DAWN
    assert "where is Dawn?" in discovery.open_questions(nb)


def test_an_old_notebook_keeps_the_places_it_went_to():
    party = _party(places=False)
    nb = discovery.notebook(party)
    del nb["places"]
    nb["canvassed"] = {"4": [True, True, True]}
    nb["peered"] = [[17, 0]]
    assert discovery.notebook(party)["places"] == [1, 3, 4, 17]


def test_the_frontier_is_the_edge_of_what_was_seen(am):
    from py_exodus.autoplay.trip import terrain_for
    from py_exodus.world.loader import load_map

    gmap = load_map(0, am)
    terr = terrain_for(gmap, batch.build_party(), 0)
    nb = discovery.new_notebook()
    discovery.see(nb, {(x, y) for x in range(40, 51) for y in range(13, 24)})
    edge = discovery.frontier(nb, terr)
    assert edge and all(x in (40, 50) or y in (13, 23) for x, y in edge)


def test_setting_out_the_party_sees_the_castle_and_britain(am):
    from py_exodus.screens.overworld import OverworldScreen

    party = _party(places=False)
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl.step(sm)
    assert {1, 3} <= set(party.discovery["places"])
    assert any(t[1] == "Britain lies at [46,19]" for t in party.discovery_toasts)
    assert not any("Noted" in line for line in sm.current_screen.text_log.history)


# --- the notebook, shown ---------------------------------------------------------


def test_f5_opens_the_notebook_and_any_key_closes_it(am):
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.ui.notebook import NotebookScreen

    party = _party()
    discovery.learn(party.discovery, "<DIG> ON ISLES", "DAWN")
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F5, mod=0, unicode=""))
    assert isinstance(sm.current_screen, NotebookScreen)
    sm.render(pygame.Surface((960, 600)))
    sm.render(pygame.Surface((320, 200)))
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0, unicode="a"))
    assert isinstance(sm.current_screen, OverworldScreen)


def test_the_notebook_turns_pages_and_scrolls(am):
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.ui.notebook import PAGES, NotebookScreen

    party = _party()
    nb = party.discovery
    for i, (frag, _facts) in enumerate(discovery.CLUES):
        discovery.learn(nb, frag, ("BRITAIN", "YEW", "DAWN")[i % 3])
    sm = StateMachine(asset_mgr=am, audio=None)
    sm.set_screen(OverworldScreen(party=party, asset_mgr=am))
    key = lambda k: sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=""))
    key(pygame.K_F5)
    nbs = sm.current_screen
    assert isinstance(nbs, NotebookScreen) and nbs.page == 0
    key(pygame.K_LEFT)
    assert nbs.page == len(PAGES) - 1  # the log: every line heard, more than fits
    key(pygame.K_DOWN)
    sm.render(pygame.Surface((960, 600)))
    assert nbs.scroll == 1
    key(pygame.K_DOWN)
    sm.render(pygame.Surface((960, 600)))
    assert nbs.scroll == 1  # clamped at the last part
    key(pygame.K_2)
    assert nbs.page == 1 and nbs.scroll == 0
    for page in range(len(PAGES)):
        nbs.page = page
        sm.render(pygame.Surface((960, 600)))
        sm.render(pygame.Surface((320, 200)))
    key(pygame.K_ESCAPE)
    assert isinstance(sm.current_screen, OverworldScreen)


def test_the_quest_page_groups_facts_by_topic():
    from py_exodus.ui import notebook

    nb = discovery.new_notebook()
    for frag, _facts in discovery.CLUES:
        discovery.learn(nb, frag, "YEW")
    blocks = dict(notebook.quest_blocks(nb))
    assert notebook.OTHER_TOPIC not in blocks  # every fact has a topic
    assert any("dug up" in line[1] for line in blocks["Exotics and Dawn"])
    assert any("EVOCARE" in line[1] for line in blocks["Exodus and the Snake"])
    assert all(t in dict(notebook.TOPICS) for t in notebook.QUESTION_TOPIC.values())
    nb2 = discovery.new_notebook()
    discovery.learn(nb2, "<DIG> UP EXOTICS", "DAWN")
    blocks = dict(notebook.quest_blocks(nb2))
    assert ("dim", "? Dig where?", "") in blocks["Exotics and Dawn"]


def test_the_jester_is_a_lead_until_he_is_heard():
    """Nothing in the line says what he knows, so it stands with the leads,
    and its question closes once he has spoken (user, 2026-12-28)."""
    from py_exodus.ui import notebook

    nb, asked = discovery.new_notebook(), ("dim", "? What does the jester know?", "")
    discovery.learn(nb, "SEEK THE JESTER IN CASTLE FIRE!", "MONTOR WEST")
    assert dict(notebook.quest_blocks(nb)) == {
        "Leads to Follow": [("fact", "Seek the jester in Castle Fire", "(Montor West)"), asked]
    }
    discovery.learn(nb, "WEST-8, SOUTH-35, AND AWAIT DAWN!", "CASTLE")
    assert asked not in dict(notebook.quest_blocks(nb))["Leads to Follow"]


def test_a_line_that_tells_nothing_is_no_clue():
    """It only announces the writings below it (user, 2026-12-28)."""
    assert discovery.learn(discovery.new_notebook(), "CLUES TO FOLLOW!", "SNAKE") == []


def test_each_new_entry_pops_up_in_turn(am):
    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.ui import notebook

    party = _party()
    party.discovery_toasts = [("Learned", "dig on isles", "Dawn: \"<Dig> On Isles\""), ("A place found", "Yew", "")]
    screen = OverworldScreen(party=party, asset_mgr=am)
    surface = pygame.Surface((960, 600))
    notebook._toast.update(shown=None, since=0)
    notebook.draw_toast(surface, screen, now_ms=10_000)
    assert notebook._toast["shown"][1] == "dig on isles"
    notebook.draw_toast(surface, screen, now_ms=10_000 + notebook.TOAST_MS)
    assert notebook._toast["shown"][1] == "Yew"
    notebook.draw_toast(surface, screen, now_ms=10_000 + 2 * notebook.TOAST_MS)
    assert notebook._toast["shown"] is None


@pytest.mark.parametrize("seed", [0, 7, 13, 26, 33])
def test_britain_outfits_before_the_pub(am, seed):
    """Gear first, then spare gold for the pub's lines (user 2026-12-14).
    The town's walkers roll the global dice, so the seed is pinned; on some
    rolls the canvass runs long, the food runs low and the food run (which
    outranks outfitting) once let the pub take the armour's gold."""
    import random

    from py_exodus.constants import ArmorType

    random.seed(seed)
    party = _party()
    bare = party.members[1]
    bare.armor = ArmorType.NONE
    bare.armors = {}
    for m in party.members:
        m.gold = 150
    sm, ts = _in_town(am, party, 3, (23, 17))  # Britain, at the pub's door
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    armed_at = pub_at = None
    for i in range(1500):
        ctrl.step(sm)
        if armed_at is None and bare.armor != ArmorType.NONE:
            armed_at = i
        if pub_at is None and party.discovery["pub"] >= 1:
            pub_at = i
        if armed_at is not None and pub_at is not None:
            break
    assert armed_at is not None
    assert pub_at is None or armed_at < pub_at


def test_the_notebook_puts_strange_winds_on_one_line():
    """User 2026-12-14: the winds were a line each; they are one line per
    dungeon, by level (routes avoid them all the same)."""
    from py_exodus.ui import notebook

    nb = discovery.new_notebook()
    nb["places"] = [14]
    nb["dlearned"] = {"14": {"3,5,1": "WIND_TRAP", "8,8,1": "WIND_TRAP", "2,2,3": "WIND_TRAP",
                             "4,4,2": "FOUNTAIN_HEAL"}}
    (name, lines), = notebook.dungeon_blocks(nb)
    texts = [t for _k, t, _a in lines]
    assert "Strange winds: level 2 [3,5] [8,8], level 4 [2,2]" in texts
    assert sum("wind" in t.lower() for t in texts) == 1
    assert "A fountain that heals" in texts


def test_a_rich_party_stocks_up_for_clearing():
    """User 2026-12-14 ("corner store runs are out, we're in the costco lane
    now"): a torch run goes on to its target, 40 torches for a party with
    5,000 gold; it used to end at 4, one visit's worth."""
    from py_exodus.autoplay import dungeon_knowledge as dk

    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.food, m.torches, m.gold = 10, 500, 0, 0
    party.members[0].gold = dk.CLEAR_RICH_GOLD
    nb["places"] = list(dk.DUNGEONS)
    assert discovery._clear_errand(party, nb) == Goal.BUY_TORCHES
    party.members[0].torches = dk.CLEAR_TORCHES  # where the run used to end
    assert discovery._clear_errand(party, nb) == Goal.BUY_TORCHES
    party.members[0].torches = dk.CLEAR_RICH_TORCHES
    assert discovery._clear_errand(party, nb) == Goal.CLEAR_DUNGEON
    party.members[0].torches = dk.CLEAR_TORCHES  # used some: no run under way
    assert discovery._clear_errand(party, nb) == Goal.CLEAR_DUNGEON


def test_an_isle_with_no_way_there_is_skipped():
    """Batch 053686b seed 74: the next isle to dig was [8,54], inside the
    Castle of Death's enclosure; no trip reached it and the party passed
    ~1,800 turns in place under attack. An isle the trip can't reach is
    skipped for the next."""
    from py_exodus.autoplay.controller import AutoPlayController

    party = _party()
    nb = discovery.notebook(party)
    nb["seen"] = "ff" * (discovery.SOSARIA_SIZE ** 2 // 8)
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._disc_isles = [[(8, 54), (8, 55)], [(20, 20)]]
    assert ctrl._disc_dig_target(None, party, 10, 50)[:2] == (8, 54)
    ctrl._disc_dig_skip = {(8, 54)}
    assert ctrl._disc_dig_target(None, party, 10, 50)[:2] == (20, 20)


def test_inside_a_dungeon_waiting_for_a_gem_nothing_is_cleared_without_one():
    """Fresh seeds 2026-12-15 (11491, 54068): Dardin's Pit waited for a gem;
    outside the clearing passed it by, but inside it was cleared anyway,
    found nothing and left, and the raid outside sent the party back in,
    every step with no turn passing, to the step cap."""
    from py_exodus.autoplay import dungeon_knowledge as dk

    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.gems = 15, 0
    nb["places"] = list(dk.DUNGEONS)
    nb["dexhausted"] = {"15": 2}
    nb["dstuck"] = {"15": 3}
    assert dk.waits_for_gem(nb, 15)
    assert dk.clear_target(party, nb, here=15) is None
    assert discovery.gate(party, Goal.GRIND_AND_LEVEL, 15) == Goal.GRIND_AND_LEVEL
    party.members[0].gems = 1
    assert dk.clear_target(party, nb, here=15) == 15


def test_a_poor_party_goes_back_over_cleared_levels_for_the_chests():
    """User 2026-12-15 (fresh seeds): with no raid open (no Exotics) a party
    that never saved Dawn's bribe ground the surface for a tenth of the
    walkthrough's gold. Poor, it goes back over the levels it cleared, whose
    chests come back each visit; a visit that brings in little rests that
    dungeon a while."""
    from py_exodus.autoplay import dungeon_knowledge as dk

    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.food, m.torches, m.gold = 10, 500, 5, 0
    nb["places"] = list(dk.DUNGEONS)
    nb["dexhausted"] = {str(m): dk.LEVELS - 1 for m in dk.DUNGEONS}  # all cleared
    assert dk.clear_target(party, nb) is None
    assert discovery._clear_errand(party, nb) == Goal.CLEAR_DUNGEON
    target = nb["reharvest"]
    assert target in dk.DUNGEONS
    assert dk.reharvest_depth(party, nb, target) == dk.clear_depth(party)
    assert discovery.gate(party, Goal.GRIND_AND_LEVEL, target) == Goal.CLEAR_DUNGEON
    # A dry visit rests that dungeon: the next one is another.
    dk.reharvest_done(party, nb, target, gained=0)
    assert "reharvest" not in nb
    assert discovery._clear_errand(party, nb) == Goal.CLEAR_DUNGEON
    assert nb["reharvest"] != target
    # Rich enough, or a member dead: no going back.
    party.members[0].gold = dk.REHARVEST_GOLD
    assert discovery._clear_errand(party, nb) is None
    party.members[0].gold = 0
    party.members[1].status = Status.DEAD
    assert not discovery.reharvest_due(party, nb)


def test_a_member_under_half_hp_is_healed_with_the_gold_at_hand():
    """User 2026-12-15 (fresh seeds): nearly every party wiped on patrol had
    its weakest living member under half HP and less than the 500 the
    resurrection reserve keeps. Under half, a Heal is bought with whatever
    covers it, for the member with the least HP left."""
    from py_exodus.autoplay.planner import HEALER_HEAL_PRICE, badly_hurt_patient

    party = _party(discovery_on=False)
    for m in party.members:
        m.gold = 0
        m.hp = m.max_hp
    party.members[0].gold = HEALER_HEAL_PRICE
    assert badly_hurt_patient(party) is None
    party.members[2].hp = party.members[2].max_hp // 3
    party.members[3].hp = party.members[3].max_hp // 4
    party.members[1].status = Status.DEAD
    party.members[1].hp = 0
    assert badly_hurt_patient(party) == 4
    party.members[0].gold = HEALER_HEAL_PRICE - 1
    assert badly_hurt_patient(party) is None


def test_a_gem_being_peered_keeps_the_clearing_going_until_it_is_noted():
    """2026-12-15, a first cut of the rule above: the party's one gem was
    spent, "waiting for a gem, none held" ended the clearing before the view
    was noted, and the party bought another, to the step cap (seed 12279)."""
    from py_exodus.autoplay import dungeon_knowledge as dk

    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.gems = 15, 0
    nb["places"] = list(dk.DUNGEONS)
    nb["dexhausted"] = {"18": 0}
    nb["dstuck"] = {"18": 0}
    nb["peering"] = 18  # the gem is spent, the view is up
    assert discovery.gate(party, Goal.GRIND_AND_LEVEL, 18) == Goal.CLEAR_DUNGEON
    assert dk.clear_target(party, nb, here=15) == 15  # (not waiting: as ever)
    del nb["peering"]
    assert discovery.gate(party, Goal.GRIND_AND_LEVEL, 18) == Goal.GRIND_AND_LEVEL
    nb["peered"].append([18, 0])  # noted: the clearing goes on with no gem
    assert discovery.gate(party, Goal.GRIND_AND_LEVEL, 18) == Goal.CLEAR_DUNGEON


def test_a_visit_for_chests_to_a_gem_locked_dungeon_is_a_reharvest(pygame_setup):
    """2026-12-15, seed 30371: the visit was taken for a clearing one, found
    nothing and left unrecorded, in and out of the Dungeon of Doom to the
    step cap. It ends as a reharvest, and one that brings nothing rests."""
    from types import SimpleNamespace

    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.world.dungeon import DungeonTile

    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.level, m.food, m.torches, m.gold, m.gems = 11, 300, 2, 0, 0
        m.hp = m.max_hp
    nb["places"] = list(dk.DUNGEONS)
    nb["dexhausted"] = {"18": 0}
    nb["dstuck"] = {"18": 0}
    nb["reharvest"] = 18
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._emit_key = lambda _sm, key: key
    ctrl._screen_map_id = lambda *_a: 18
    ctrl._disc_dungeon_name = lambda *_a: "Dungeon of Doom"
    st = SimpleNamespace(x=1, y=1, z=0, dir=0, is_torch_on=True)
    dmap = SimpleNamespace(
        id=18, width=16, height=16, levels=8,
        tiles=[[[DungeonTile.WALL] * 16 for _ in range(16)] for _ in range(8)],
        get_tile=lambda x, y, z: DungeonTile.WALL,
    )
    screen = SimpleNamespace(state=st, party=party, gem_view_active=False, text_log=None)
    key = ctrl._disc_clear(None, screen, dmap, party, DungeonTile.LADDER_UP)
    assert key == pygame.K_k
    assert "reharvest" not in nb
    assert nb["dry"]["18"] > party.moves
    assert dk.reharvest_target(party, nb) != 18


def test_the_way_out_of_a_dungeon_goes_round_a_trap_it_found(am):
    """A hungry party leaves: straight on is a trap it sprang last visit,
    and the way round is taken; one it never found is walked into."""
    from types import SimpleNamespace

    from py_exodus.autoplay import dungeon_knowledge as dk
    from py_exodus.constants import Direction
    from py_exodus.world.map import DungeonMap, DungeonTile

    tiles = [[[DungeonTile.WALL] * 16 for _ in range(16)] for _ in range(8)]
    for x in range(1, 6):
        for y in range(1, 4):
            tiles[0][y][x] = DungeonTile.NOTHING
    tiles[0][2][2] = tiles[0][2][3] = tiles[0][2][4] = DungeonTile.WALL  # a ring
    tiles[0][1][1] = DungeonTile.LADDER_UP
    tiles[0][1][3] = DungeonTile.PIT_TRAP
    dmap = DungeonMap(id=15, tiles=tiles)
    party = _party()
    nb = discovery.notebook(party)
    for m in party.members:
        m.food, m.torches = 1, 2
    dk.record_sight(nb, 15, 0, {(x, y) for x in range(16) for y in range(16)})
    ctrl = AutoPlayController(enabled=True)
    ctrl.discovery = True
    ctrl._emit_key = lambda _sm, key: key
    ctrl._screen_map_id = lambda *_a: 15
    st = SimpleNamespace(x=4, y=1, z=0, dir=Direction.WEST, is_torch_on=True)
    screen = SimpleNamespace(state=st, party=party, gem_view_active=False, text_log=None)
    assert ctrl._disc_clear(None, screen, dmap, party, DungeonTile.NOTHING) == pygame.K_UP
    dk.learn_spot(nb, 15, 3, 1, 0, DungeonTile.PIT_TRAP)
    assert ctrl._disc_clear(None, screen, dmap, party, DungeonTile.NOTHING) != pygame.K_UP
