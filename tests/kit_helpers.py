"""A batch party as autoplay leaves it after its first moves: the C64's
starting Dagger and Cloth (owned, not readied, user ruling 2026-12-04)
readied and worn. Tests that set up a mid-game party start from this."""

from py_exodus.constants import ArmorType, WeaponType


def ready_kit(party):
    for m in party.members:
        if m.weapon == WeaponType.NONE and m.weapons.get(WeaponType.DAGGER, 0) > 0:
            m.weapons[WeaponType.DAGGER] -= 1
            m.weapon = WeaponType.DAGGER
        if m.armor == ArmorType.NONE and m.armors.get(ArmorType.CLOTH, 0) > 0:
            m.armors[ArmorType.CLOTH] -= 1
            m.armor = ArmorType.CLOTH
    return party


def readied_party():
    from py_exodus.autoplay import batch

    return ready_kit(batch.build_party())


def run_turn(arena, action):
    """One combat turn the way CombatScreen runs it: the active member's
    action, then, when the party's round is done and the fight is not over,
    the monsters' turns (combat_screen._execute_action). Returns the
    action's result."""
    res = arena.execute_player_action(arena.active_party_member_idx, action)
    if arena.is_party_round_done and not arena.is_finished:
        arena.execute_monster_turns()
    return res
