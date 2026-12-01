"""Two end-to-end checks (user brief 2026-12-01).

* The only Card holder dies inside Castle Exodus. LairWare's Other command
  asks CheckAlive first (UltimaMisc.c:2276-2280; CheckAlive,
  UltimaMain.c:2895-2903: 'G' or 'P'), so the dead insert nothing. The
  party leaves, has the holder raised at a healer and comes back to
  finish. (The port let a dead member insert, and autoplay picked one.)
* A pirate fought from horseback: the fight is on the pirate arena from
  land (BackGround, UltimaSpellCombat.c:774-810: A), not ship to ship, it
  ends, and the party is still on its horse beside the frigate the pirate
  leaves (AttackCode, UltimaMain.c:1354-1357).
"""
from __future__ import annotations

import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from py_exodus.autoplay import batch
from py_exodus.autoplay.controller import _HEALER_TOWNS, AutoPlayController
from py_exodus.autoplay.planner import Goal, evaluate_goal
from py_exodus.combat.auto_combat import _find_lowest_hp_heal_target
from py_exodus.constants import Status, Transport
from py_exodus.screens.final import prompt_insert_card
from py_exodus.ui.renderer import can_move_to
from tests.test_autoplay_exodus_approach import POND_FRIGATE, _ready_party, _run, _world
from tests.test_autoplay_trip import _make_party, _overworld, _pirate

CLERIC = 2


@pytest.fixture(autouse=True)
def _rng():
    from py_exodus.world import tile_effects

    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    st, tst = random.getstate(), tile_effects._rng.getstate()
    yield
    random.setstate(st)
    tile_effects._rng.setstate(tst)


def _screen(sm) -> tuple[str, object]:
    cur = sm.current_screen
    return type(cur).__name__, getattr(cur, "map_id", None)


# ---------------------------------------------------------------------------
# The Card holder dies in Castle Exodus
# ---------------------------------------------------------------------------


def test_a_dead_member_cannot_insert_a_card(pygame_setup):
    """INSERT by a dead member: "Incapacitated!", no card goes in."""
    party = _ready_party(food=400)
    party.members[0].status = Status.DEAD
    party.members[0].hp = 0
    sm, _ow = _world(party, 1)
    from py_exodus.screens.town import TownScreen

    town = TownScreen(party=party, map_id=2, asset_mgr=sm.asset_mgr, start_x=30, start_y=12)
    town.game_map.npcs = []
    sm.push_screen(town)
    prompt_insert_card(town, 30, 12)
    town.text_log.submit_input("1")
    assert town.text_log.history[-1] == "Incapacitated!"
    assert party.exodus_cards_status == 0


@pytest.mark.parametrize("fallen", [Status.DEAD, Status.ASH])
def test_the_only_card_holder_dead_in_castle_exodus_goes_out_and_back(fallen):
    """Only the Cleric holds the Cards and dies in the castle (no one left
    to raise it by spell): autoplay never tries to insert with the dead,
    walks out, has it raised at a healer, and comes back to win."""
    party = _ready_party(food=400)
    for i, m in enumerate(party.members):
        if i != CLERIC:
            m.cards = [0, 0, 0, 0]
    party.x, party.y = 10, 56
    party.transport = Transport.SHIP
    party.dynamic_objects = [{"tile": "frigate", "x": POND_FRIGATE[0], "y": POND_FRIGATE[1]}]
    sm, ow = _world(party, 2)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    _run(sm, party, ctrl, 400, lambda: _screen(sm) == ("TownScreen", 2))
    assert _screen(sm) == ("TownScreen", 2)
    sm.current_screen.game_map.npcs = []
    holder = party.members[CLERIC]
    holder.status, holder.hp = fallen, 0
    if fallen == Status.ASH:  # Recall costs 900 (a failed Surmandum)
        party.members[0].gold = max(party.members[0].gold, 900)
    assert evaluate_goal(party, 2) == Goal.RESURRECT_DEAD

    raised_in: list[object] = []
    left = False

    def stop() -> bool:
        nonlocal left
        name, map_id = _screen(sm)
        if name == "OverworldScreen" and holder.is_disabled():
            left = True
        if not holder.is_disabled() and not raised_in:
            raised_in.append(map_id)
        # The dead never get the INSERT prompt's card question.
        if holder.is_disabled():
            assert party.exodus_cards_status == 0
        return party.exodus_cards_status == 0xF

    steps = _run(sm, party, ctrl, 6000, stop)
    assert left, "never left Castle Exodus"
    assert raised_in and raised_in[0] in _HEALER_TOWNS, raised_in
    assert party.exodus_cards_status == 0xF, (steps, _screen(sm), holder.status)
    assert party.exodus_defeated == 1


@pytest.mark.parametrize("fallen", [Status.DEAD, Status.ASH])
def test_a_death_in_the_castle_of_fire_never_sends_the_party_out(fallen):
    """User 2026-12-01: never leave the Castle of Fire to Resurrect or Recall.
    With every member holding all four Cards, two members fall inside
    (the goal turns to RESURRECT_DEAD) and the rest still insert the Cards
    and win without ever stepping back out."""
    party = _ready_party(food=400)
    assert all(all(c > 0 for c in m.cards) for m in party.members)
    party.x, party.y = 10, 56
    party.transport = Transport.SHIP
    party.dynamic_objects = [{"tile": "frigate", "x": POND_FRIGATE[0], "y": POND_FRIGATE[1]}]
    sm, ow = _world(party, 2)
    ow.creatures = []
    ctrl = AutoPlayController(enabled=True)
    _run(sm, party, ctrl, 400, lambda: _screen(sm) == ("TownScreen", 2))
    assert _screen(sm) == ("TownScreen", 2)
    sm.current_screen.game_map.npcs = []
    for i in (0, CLERIC):
        party.members[i].status, party.members[i].hp = fallen, 0
    assert evaluate_goal(party, 2) == Goal.RESURRECT_DEAD

    def stop() -> bool:
        assert _screen(sm)[0] != "OverworldScreen", "walked out of the Castle of Fire"
        return party.exodus_cards_status == 0xF

    _run(sm, party, ctrl, 6000, stop)
    assert party.exodus_cards_status == 0xF
    assert all(party.members[i].status == fallen for i in (0, CLERIC))


def test_a_member_in_ashes_is_recalled_like_the_dead_are_raised():
    """User 2026-12-01: anyone in ashes, at any point in the game, goes to a
    healer for Recall (900 gold), just as the dead go for Resurrection.
    is_dead() is DEAD only, so ashes never sent the party anywhere."""
    from py_exodus.autoplay.planner import resurrection_cost

    party = _make_party(level=10, marks=[1, 0, 0, 0], gold=300, food=800, x=44, y=20)
    party.members[1].status, party.members[1].hp = Status.ASH, 0
    assert resurrection_cost(party) == 900
    assert evaluate_goal(party, 0) == Goal.RESURRECT_DEAD
    for m in party.members:
        m.gold = 100  # 400: short of a Recall
    assert evaluate_goal(party, 0) != Goal.RESURRECT_DEAD


def test_auto_combat_never_heals_a_member_in_ashes():
    """LairWare AutoCombat's Sanctu (UltimaAutocombat.c:130-149) picks the
    lowest HP among CheckAlive members. A member in ashes (HP 0, a failed
    Surmandum) counted as living: the Cleric's Sanctu on it was refused
    every turn and the battle in Castle Exodus never went on."""
    party = _ready_party(food=400)
    party.members[0].status, party.members[0].hp = Status.ASH, 0
    assert _find_lowest_hp_heal_target(party) is None
    party.members[1].hp = 50
    assert _find_lowest_hp_heal_target(party) is party.members[1]


# ---------------------------------------------------------------------------
# A pirate fought from horseback
# ---------------------------------------------------------------------------


def _horse_by_the_water(am):
    random.seed(1)
    party = _make_party(level=25, marks=[1, 1, 1, 1], gold=9000, food=1000, x=44, y=20)
    party.transport = Transport.HORSE
    sm, ow = _overworld(am, party)
    gmap = ow.game_map
    for y in range(5, 60):
        for x in range(5, 60):
            if not can_move_to(gmap, x, y, Transport.HORSE):
                continue
            for wx, wy in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if can_move_to(gmap, wx, wy, Transport.SHIP):
                    party.x, party.y = x, y
                    return sm, ow, party, (wx, wy)
    raise AssertionError("no coast")


def test_a_pirate_fought_from_horseback(pygame_setup):
    am = batch._assets()
    sm, ow, party, (wx, wy) = _horse_by_the_water(am)
    ow.creatures = [_pirate(wx, wy)]
    ctrl = AutoPlayController(enabled=True)
    sm.autoplay_enabled = True
    surface = pygame.Surface((1280, 800))
    fought = False
    for _ in range(3000):
        ctrl.update(batch.FRAME_DT, sm)
        sm.update(batch.FRAME_DT)
        cur = sm.current_screen
        if type(cur).__name__ == "CombatScreen":
            if not fought:
                assert cur.arena.ship_battle is False
                assert cur.combat_map.name == "CONFLICT_SHIP_TOP"
                sm.render(surface)
            fought = True
        elif fought:
            break
    assert fought, "the pirate fight never started"
    assert type(sm.current_screen).__name__ == "OverworldScreen"
    assert party.transport == Transport.HORSE
    assert any(
        o.get("tile") == "frigate" and (o["x"], o["y"]) == (wx, wy) for o in party.dynamic_objects
    )
    sm.render(surface)


def test_a_sea_monster_fought_from_horseback_is_on_the_shore(pygame_setup):
    """A Man-O-War met from land is fought on the shore (M)."""
    am = batch._assets()
    sm, ow, party, (wx, wy) = _horse_by_the_water(am)
    ow._trigger_combat("squid", {"tile_name": "squid", "tile": "squid", "x": wx, "y": wy})
    cur = sm.current_screen
    assert type(cur).__name__ == "CombatScreen"
    assert cur.arena.ship_battle is False
    assert cur.combat_map.name == "CONFLICT_SHORE"
    sm.render(pygame.Surface((1280, 800)))
    assert party.transport == Transport.HORSE
