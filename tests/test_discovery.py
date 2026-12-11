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


def _party(discovery_on: bool = True):
    party = batch.build_party()
    party.discovery_active = discovery_on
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

    def walk(o):
        if isinstance(o, dict):
            t = str(o.get("item_type") or o.get("type") or "").upper()
            if t in ("TAVERNINFO", "ORACLEINFO") and o.get("line"):
                add(o["line"], t.lower())
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(shops)
    for mid in range(14, 21):
        for text in getattr(load_map(mid, am), "level_texts", ()) or ():
            add(text, mid)
    add(town._LB_REFUSALS["mark"], "lord_british")
    add(special_commands.VISION, "yew_prayer")
    src = (ROOT / "py_exodus/world/dungeon.py").read_text()
    add(" ".join(src.split('"YOU SEE A VISION OF THE TIME LORD')[1].split('"')[0:3]), "time_lord")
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


def test_the_pub_sells_its_lines_cheapest_first(am):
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
    assert any(line.startswith("Noted: ") for line in ts.text_log.history)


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
