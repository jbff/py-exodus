"""A lagging member takes safe kills in Auto-Combat (batch 5947227: the
Cleric, acting after the Thief and Fighter, fell 5 levels behind by the time
the top member reached 10, 11 behind at 20)."""
from __future__ import annotations

import pytest

from py_exodus.combat.arena import ActionType, CombatArena
from py_exodus.combat.auto_combat import LAG_LEVELS, choose_auto_combat_action
from py_exodus.constants import Direction, Profession, Race, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.world.map import ConflictMap


@pytest.fixture(autouse=True)
def _save_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))


def _arena(fighter_level: int, cleric_level: int, monster_count: int = 1) -> CombatArena:
    """Fighter (slot 0) at (5, 5), Cleric (slot 1) at (7, 5); the first
    monster at (6, 5) between them, next to both."""
    party = Party()
    fighter = Character("Grumm", "M", Race.DWARF, Profession.FIGHTER, strength=25, dexterity=15)
    fighter.weapon = WeaponType.SWORD
    cleric = Character("Serena", "F", Race.BOBBIT, Profession.CLERIC, strength=15, dexterity=5)
    cleric.weapon = WeaponType.MACE
    for m, lv in ((fighter, fighter_level), (cleric, cleric_level)):
        m.level = lv
        m.max_hp = lv * 100 + 50
        m.hp = m.max_hp
        m.mp = 0
        party.add_member(m)
    cmap = ConflictMap(width=11, height=11, tiles=[None] * (11 * 11))
    arena = CombatArena(party=party, combat_map=cmap, creature_tile="orc", monster_count=monster_count)
    arena.repond_latch = True  # no Repond try at the orcs
    arena.player_positions[0] = (5, 5)
    arena.player_positions[1] = (7, 5)
    for i, mon in enumerate(arena.monsters):
        mon.x, mon.y = (6, 5) if i == 0 else (0, i)
        mon.hp = 200
    arena.monsters[0].hp = 10  # within any Cleric blow
    return arena


def test_fighter_leaves_the_lagging_cleric_its_kill():
    arena = _arena(fighter_level=10, cleric_level=10 - LAG_LEVELS)
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.PASS
    action = choose_auto_combat_action(arena, 1)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.WEST


def test_fighter_strikes_another_neighbour_instead():
    arena = _arena(fighter_level=10, cleric_level=5, monster_count=2)
    other = arena.monsters[1]
    other.x, other.y = 4, 5  # west: tried after the reserved one east
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.WEST


def test_lagging_cleric_swings_at_its_weakest_neighbour():
    arena = _arena(fighter_level=10, cleric_level=5, monster_count=2)
    strong = arena.monsters[1]
    strong.x, strong.y = 7, 4  # north of the Cleric, tried first by order
    action = choose_auto_combat_action(arena, 1)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.WEST


def test_no_reservation_when_a_heal_is_needed():
    arena = _arena(fighter_level=10, cleric_level=5)
    arena.party.members[0].hp = 60  # under the Sanctu line of 75
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.EAST


def test_no_reservation_for_a_monster_the_cleric_cannot_kill():
    arena = _arena(fighter_level=10, cleric_level=5)
    arena.monsters[0].hp = 200
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.EAST


def test_balanced_party_unchanged():
    arena = _arena(fighter_level=10, cleric_level=10 - LAG_LEVELS + 1, monster_count=2)
    strong = arena.monsters[1]
    strong.x, strong.y = 7, 4
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.EAST
    # The Cleric keeps the N, S, E, W order, not the weakest neighbour.
    action = choose_auto_combat_action(arena, 1)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.NORTH


def test_member_acting_after_the_cleric_does_not_wait():
    """The Cleric has had its swing this round: a later member kills."""
    arena = _arena(fighter_level=5, cleric_level=10)
    # Slot 0 (now the lagging one) is the Fighter; the Cleric acts after it.
    action = choose_auto_combat_action(arena, 1)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.WEST


def test_fighter_prefers_a_neighbour_the_cleric_cannot_reach():
    """Even a monster too strong for one Cleric blow is left to it when the
    Fighter has another neighbour: no waiting, no added risk."""
    arena = _arena(fighter_level=10, cleric_level=5, monster_count=2)
    arena.monsters[0].hp = 200
    other = arena.monsters[1]
    other.x, other.y = 4, 5
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.WEST


def test_no_reservation_in_castle_exodus(monkeypatch):
    """Only an Exotic strikes there (B-21): a Cleric's Mace never would."""
    arena = _arena(fighter_level=10, cleric_level=5)
    monkeypatch.setattr(arena, "_is_exodus_map", lambda: True)
    action = choose_auto_combat_action(arena, 0)
    assert action.type == ActionType.ATTACK
    assert action.direction == Direction.EAST


# The same rule with a bow in hand (user 2026-12-28): what the lagging member
# would strike is what stands in its row or column, not only next to it.


def _bow_arena(monster_count: int = 1) -> CombatArena:
    """As ``_arena``, the lagging member a bowman at (9, 5), out of arm's
    reach of the weak monster at (6, 5) but in line with it."""
    arena = _arena(fighter_level=10, cleric_level=5, monster_count=monster_count)
    arena.party.members[1].weapon = WeaponType.BOW
    arena.player_positions[1] = (9, 5)
    return arena


def _choice(arena: CombatArena, member_idx: int):
    action = choose_auto_combat_action(arena, member_idx)
    return action.type, action.direction if action.type == ActionType.ATTACK else None


def test_fighter_leaves_the_lagging_bowman_the_kill_in_its_line():
    arena = _bow_arena()
    assert _choice(arena, 0) == (ActionType.PASS, None)
    assert _choice(arena, 1) == (ActionType.ATTACK, Direction.WEST)


def test_lagging_bowman_shoots_the_weakest_in_line():
    arena = _bow_arena(monster_count=2)
    arena.monsters[1].x, arena.monsters[1].y = 9, 4  # strong, and nearer
    assert _choice(arena, 1) == (ActionType.ATTACK, Direction.WEST)


def test_lagging_bowman_cannot_shoot_past_a_monster():
    arena = _bow_arena(monster_count=2)
    arena.monsters[1].x, arena.monsters[1].y = 8, 5  # strong, in the way
    assert _choice(arena, 0) == (ActionType.ATTACK, Direction.EAST)


def test_a_bowman_leaves_the_lagging_member_its_kill_too():
    arena = _arena(fighter_level=10, cleric_level=5)
    arena.party.members[0].weapon = WeaponType.BOW
    assert _choice(arena, 0) == (ActionType.PASS, None)


def test_a_bowman_shoots_another_in_line_instead():
    arena = _arena(fighter_level=10, cleric_level=5, monster_count=2)
    arena.party.members[0].weapon = WeaponType.BOW
    arena.monsters[1].x, arena.monsters[1].y = 5, 0
    assert _choice(arena, 0) == (ActionType.ATTACK, Direction.NORTH)


def test_a_bowman_in_a_balanced_party_shoots_the_nearest():
    arena = _bow_arena(monster_count=2)
    arena.party.members[1].level = 10
    arena.monsters[1].x, arena.monsters[1].y = 9, 4
    assert _choice(arena, 1) == (ActionType.ATTACK, Direction.NORTH)


def test_nothing_is_left_to_the_bowman_while_somebody_is_nearly_dead():
    arena = _bow_arena()
    arena.party.members[0].hp = 60
    assert _choice(arena, 0) == (ActionType.ATTACK, Direction.EAST)


def test_only_the_one_kill_it_would_make_is_left_to_the_lagging_member():
    """It strikes once a round: a second weak monster is nobody's to wait for."""
    arena = _bow_arena(monster_count=2)
    arena.monsters[0].hp = 12
    arena.monsters[1].x, arena.monsters[1].y, arena.monsters[1].hp = 9, 0, 5
    assert _choice(arena, 0) == (ActionType.ATTACK, Direction.EAST)
    assert _choice(arena, 1) == (ActionType.ATTACK, Direction.NORTH)
