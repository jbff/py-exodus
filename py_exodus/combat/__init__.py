"""Combat package for py-exodus (Tactical Combat Arena & Resolvers)."""
from py_exodus.combat.arena import Action, ActionResult, ActionType, CombatArena, CombatMonster
from py_exodus.combat.auto_combat import choose_auto_combat_action
from py_exodus.combat.magic import (
    DIRECTIONAL_SPELLS,
    TARGETED_MEMBER_SPELLS,
    SpellResult,
    cast_spell,
    get_castable_spell_types,
    prompt_cast_party,
    resolve_spell,
)
from py_exodus.combat.resolver import (
    AttackResolution,
    AttackResult,
    AttackVector,
    calculate_monster_damage,
    calculate_player_damage,
    get_relative_direction_mask,
    resolve_monster_attack,
    resolve_monster_melee_attack,
    resolve_player_attack,
    roll_hit,
    trace_directional_path,
    trace_projectile_path,
)

__all__ = [
    "Action",
    "ActionResult",
    "ActionType",
    "AttackResolution",
    "AttackResult",
    "AttackVector",
    "CombatArena",
    "CombatMonster",
    "DIRECTIONAL_SPELLS",
    "TARGETED_MEMBER_SPELLS",
    "SpellResult",
    "cast_spell",
    "choose_auto_combat_action",
    "get_castable_spell_types",
    "prompt_cast_party",
    "resolve_spell",
    "calculate_monster_damage",
    "calculate_player_damage",
    "get_relative_direction_mask",
    "resolve_monster_attack",
    "resolve_monster_melee_attack",
    "resolve_player_attack",
    "roll_hit",
    "trace_directional_path",
    "trace_projectile_path",
]
