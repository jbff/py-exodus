"""A Man-O-War off a deck gap (batch dgbribes-5cf120f seed 74).

The party met four Man-O-Wars (squids) at sea at step 69,029; the fight
lasted until the party wiped at step 102,853. The Wizard spent its MP on
the opening area spell, then, out of MP and so a hand-weapon member, walked
to the deck gap (6, 7) beside the last squid at (5, 8): diagonal to it, so
the squid struck every round (and stayed, LW ``zp[0xD0] == 0``) while no
blade could strike back (classic mode, no diagonal blows). The Fighter on
(6, 6) walled it in; it died there after ~200 rounds, and its corpse then
kept everyone off (6, 7), the one square that strikes the squid when it
comes up beside it at (6, 8). The rest passed while poison wore them down.
"""
from __future__ import annotations

import pytest

from py_exodus.combat.arena import ActionType
from py_exodus.combat.auto_combat import (
    _is_walkable_unoccupied,
    _on_deck,
    _sea_stand_off,
    choose_auto_combat_action,
)
from py_exodus.constants import Profession, Status
from tests.test_auto_combat_unreachable import _play_fight, _squid_fight, am  # noqa: F401

THIEF, FIGHTER, CLERIC, WIZARD = range(4)
# The trace's board when the stall set in (fight log, round 6).
SEED74_BOARD = {THIEF: (5, 6), FIGHTER: (6, 6), CLERIC: (3, 4), WIZARD: (6, 7)}


def _seed74_board(am, seed: int, wizard_dead: bool):
    sm, cs, party = _squid_fight(am, seed)
    arena = cs.arena
    squid = arena.monsters[0]
    arena.monsters = [squid]
    squid.x, squid.y, squid.hp = 5, 8, 127
    assert arena.combat_map.get_tile(5, 7).name == "wall"
    assert arena.combat_map.get_tile(6, 7).name != "wall"
    arena.player_positions.clear()
    arena.player_positions.update(SEED74_BOARD)
    for m, mp in zip(party.members, (0, 0, 3, 2)):
        m.mp = mp  # the Wizard spent its 75 on the opening area spell
    if wizard_dead:
        party.members[WIZARD].hp = 0
        party.members[WIZARD].status = Status.DEAD
    return sm, cs, party


@pytest.mark.parametrize("wizard_dead", [False, True])
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 5])
def test_the_squid_off_the_deck_gap_is_killed(pygame_setup, am, seed, wizard_dead):
    """Before: 6,600+ rounds and still going on every seed, the living
    members all poisoned. Now it ends within 20 rounds and nobody else
    dies; the Wizard, alive, steps off the gap and lives."""
    sm, cs, party = _seed74_board(am, seed, wizard_dead)
    _play_fight(sm, cs, max_steps=20_000)
    assert sm.current_screen is not cs, "the fight never ended"
    assert cs.arena.round_count <= 20
    assert not any(m.is_dead() for i, m in enumerate(party.members) if not (wizard_dead and i == WIZARD))


def test_a_corpse_never_blocks_a_step(pygame_setup, am):
    """LW CombatCharHere ignores the dead (CharX 0xFF); so does the arena's
    move. The auto-combat path tests agree."""
    sm, cs, party = _seed74_board(am, 1, wizard_dead=True)
    assert _is_walkable_unoccupied(cs.arena, FIGHTER, 6, 7)
    party.members[WIZARD].status = Status.GOOD
    party.members[WIZARD].hp = 100
    assert not _is_walkable_unoccupied(cs.arena, FIGHTER, 6, 7)


def test_the_member_beside_a_struck_teammate_makes_way(pygame_setup, am):
    """The Fighter on (6, 6) is the Wizard's only way off the gap: it steps
    aside; the Wizard, struck there and unable to strike back, steps off."""
    sm, cs, party = _seed74_board(am, 1, wizard_dead=False)
    arena = cs.arena
    action = choose_auto_combat_action(arena, FIGHTER)
    assert action.type == ActionType.MOVE
    x, y = SEED74_BOARD[FIGHTER]
    arena.player_positions[FIGHTER] = (x + action.direction.dx, y + action.direction.dy)
    action = choose_auto_combat_action(arena, WIZARD)
    assert action.type == ActionType.MOVE
    assert (6 + action.direction.dx, 7 + action.direction.dy) == (6, 6)


def test_a_squid_beside_a_gap_is_met(pygame_setup, am):
    """Up beside the gap (a cardinal side), the squid is within reach: no
    stand-off, the Fighter steps in (and then strikes)."""
    sm, cs, party = _seed74_board(am, 1, wizard_dead=True)
    arena = cs.arena
    arena.monsters[0].x = 6  # (6, 8), below the gap (6, 7)
    assert _sea_stand_off(arena, FIGHTER, 6, 6) is None
    action = choose_auto_combat_action(arena, FIGHTER)
    assert action.type == ActionType.MOVE and (6 + action.direction.dx, 6 + action.direction.dy) == (6, 7)
    arena.player_positions[FIGHTER] = (6, 7)
    assert choose_auto_combat_action(arena, FIGHTER).type == ActionType.ATTACK


def test_no_stand_off_off_the_ship(pygame_setup, am):
    """Only ship battles against swimmers stand off; elsewhere the moves
    are as before."""
    sm, cs, party = _seed74_board(am, 1, wizard_dead=True)
    arena = cs.arena
    arena.ship_battle = False
    assert _sea_stand_off(arena, FIGHTER, 6, 6) is None


#: The three fights of the party tournament that never ended (2026-12-27), as
#: they stood: magic, hit points and square by member (None: dead), and the swimmer.
ENDLESS = {
    "ACCI": ((12, 2221, (5, 4)), (35, 1775, (5, 6)), (65, 1433, (3, 6)), (12, 2123, (4, 6)), ("squid", 159, (4, 8))),
    "ICLI": ((12, 2340, (4, 6)), (73, 2160, (5, 6)), (2, 0, None), (12, 2400, (7, 6)), ("squid", 15, (4, 8))),
    "IPIC": ((12, 1921, (4, 4)), (12, 0, None), (12, 1508, (5, 4)), (25, 1400, (7, 5)), ("serpent", 31, (5, 2))),
}


def _endless(am, name: str, seed: int):
    sm, cs, party = _squid_fight(am, seed)
    arena, (kind, hp, at) = cs.arena, ENDLESS[name][-1]
    swimmer = arena.monsters[0]
    arena.monsters = [swimmer]
    swimmer.definition, swimmer.hp, (swimmer.x, swimmer.y) = am.get_creature(kind), hp, at
    arena.player_positions.clear()
    classes = {p.name[0]: p for p in Profession if p.name[0] in "ACILP"}
    for i, (m, letter, (mp, hp, at)) in enumerate(zip(party.members, name, ENDLESS[name])):
        m.character.profession, m.mp, m.hp = classes[letter], mp, hp
        m.strength, m.dexterity = 15, 5
        if at is None:
            m.status = Status.DEAD
        else:
            arena.player_positions[i] = at
    return sm, cs, party


@pytest.mark.parametrize("name", ENDLESS)
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_a_swimmer_is_drawn_to_a_gap_and_struck(pygame_setup, am, name, seed):
    sm, cs, party = _endless(am, name, seed)
    living = sum(not m.is_disabled() for m in party.members)
    _play_fight(sm, cs, max_steps=20_000)
    assert sm.current_screen is not cs, "the fight never ended"
    assert cs.arena.round_count <= 25
    assert sum(not m.is_disabled() for m in party.members) == living


def test_who_waits_behind_a_gap_stays_there(pygame_setup, am):
    """The deck has four gaps, (3, 3), (6, 3), (3, 7) and (6, 7), each with one square inside it."""
    from py_exodus.combat.auto_combat import _behind_a_gap

    sm, cs, party = _endless(am, "ICLI", 0)
    arena = cs.arena
    inside = {(x, y) for x in range(11) for y in range(11) if _on_deck(arena, x, y) and _behind_a_gap(arena, x, y)}
    assert inside == {(3, 4), (6, 4), (3, 6), (6, 6)}
    arena.player_positions[0] = (3, 6)
    assert _sea_stand_off(arena, 0, 3, 6).type == ActionType.PASS
    action = _sea_stand_off(arena, 1, 5, 6)
    assert action.type == ActionType.MOVE and (5 + action.direction.dx, 6 + action.direction.dy) == (6, 6)
