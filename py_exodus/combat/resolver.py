"""Melee and ranged combat calculations, hit/damage rolls, and projectile path tracing."""
from __future__ import annotations

from dataclasses import dataclass, field, replace as _dc_replace
from enum import Enum
import random
from typing import TYPE_CHECKING, Any

from py_exodus import debug
from py_exodus.constants import Direction, Status, TileAttrib
from py_exodus.entities.character import EXP_CAP

if TYPE_CHECKING:
    from py_exodus.entities.character import Character
    from py_exodus.entities.defs import ArmorDef, WeaponDef
    from py_exodus.world.map import ConflictMap


class AttackResult(str, Enum):
    """Result of a combat attack."""

    NONE = "none"
    HIT = "hit"
    MISS = "miss"
    BLOCKED = "blocked"


@dataclass
class AttackVector:
    """Vector representation of an attack target coordinate and distance."""

    x: int
    y: int
    distance: int = 1
    result: AttackResult = AttackResult.NONE


@dataclass
class AttackResolution:
    """Detailed outcome of a melee or ranged attack."""

    hit: bool
    damage: int = 0
    killed: bool = False
    result: AttackResult = AttackResult.NONE
    target_pos: tuple[int, int] | None = None
    projectile_path: list[tuple[int, int]] = field(default_factory=list)
    poisoned: bool = False
    stolen_item: str | None = None
    stolen_food: int = 0
    stolen_gold: int = 0
    message: str = ""


def roll_hit(attacker_dex: int, defender_defense: int = 0) -> bool:
    """The party's to-hit roll, LairWare CombatAttack
    (UltimaSpellCombat.c:1332-1337)::

        if (RandNum(0, 255) < 128) {
            if (Player[rosNum][19] < RandNum(0, 99)) {
                Missed();

    Half the swings face a dexterity check, missing when DEX is below a 0-99
    roll; the other half always land. The monster plays no part
    (``defender_defense`` is ignored). Replaces Java ``Utils.attackHit``.
    """
    if random.randint(0, 255) < 128:
        if attacker_dex < random.randint(0, 99):
            return False
    return True


def hit_chance(attacker_dex: int) -> float:
    """The chance that :func:`roll_hit` lands: half the swings always land,
    the other half land when the 0-99 roll is at most DEX."""
    passes = max(0, min(100, int(attacker_dex) + 1))
    return 0.5 + 0.5 * passes / 100


def lw_weapon_index(weapon: Any) -> int:
    """LairWare Player[48]: 0 hands .. 15 exotic (the WeaponType order)."""
    from py_exodus.constants import WeaponType

    value = getattr(weapon, "type", weapon)
    value = getattr(value, "value", value)
    try:
        return list(WeaponType).index(WeaponType(str(value).upper()))
    except (ValueError, TypeError):
        return 0


def monster_magic_roll() -> bool:
    """A magic monster's roll to cast: the C64's rand(192) with bit 7 set.
    The roll is a byte modulo 192, so only the bytes 128-191 pass: 64 in
    256 (user ruling 2026-12-08, open-questions.md section 14; LairWare's
    ``RandNum(0, 0xC0) > 127`` was 65 in 193)."""
    return (c64_rand_below(192) & 0x80) != 0


def c64_rand_below(n: int) -> int:
    """The C64's ranged roll ($46ED -> $4A54): a random byte reduced by
    repeated subtraction, i.e. ``byte % n``, so 0..n-1 (the top value is
    never rolled) with the byte's slight lean toward the low values.
    ``randint`` on purpose: the module-level ``randrange`` is the attribute
    RNG-scripted tests stub."""
    return random.randint(0, 255) % max(1, int(n))


def to_bcd(value: int) -> int:
    """A 0-99 number as the C64 stores it: one decimal digit per nibble."""
    value = max(0, min(99, int(value)))
    return (value // 10) << 4 | (value % 10)


def from_bcd(byte: int) -> int:
    """A BCD byte's decimal value, as the C64's decimal-mode subtract at
    $7049 takes it (each nibble is a digit)."""
    return (byte >> 4) * 10 + (byte & 0x0F)


def player_strength_term(strength: int) -> int:
    """The strength part of a blow: LairWare's STR / 2
    (UltimaSpellCombat.c:1348)."""
    return int(strength) // 2


def calculate_player_damage(
    character: Character, weapon_def: WeaponDef | None = None
) -> int:
    """Damage of a party member's landed blow: the C64's roll ($82B2-$82BE,
    user ruling 2026-12-02) with LairWare's STR / 2::

        r = rand(0 .. (STR | 1) - 1)    ; STR BCD->binary ($7027), $46ED
        damage = r + STR / 2 + weapon * 3 + 4

    STR is byte $12 (BCD), the readied weapon byte $30 (hands 0 .. exotic
    15). The C64 computes ``weapon * 3 + 4`` and then subtracts only $50
    (the first two terms) from the monster at $82E0, dropping the weapon
    term; that is an obvious bug, so the weapon term stays as LairWare has
    it (UltimaSpellCombat.c:1347-1350).
    """
    strength = int(getattr(character, "str", 0) or 0)
    return (
        c64_rand_below(strength | 1)
        + player_strength_term(strength)
        + lw_weapon_index(weapon_def) * 3
        + 4
    )


def player_damage_range(character: Any) -> tuple[int, int]:
    """Lowest and highest blow :func:`calculate_player_damage` can roll
    with the member's readied weapon."""
    strength = int(getattr(character, "str", 0) or 0)
    low = (
        player_strength_term(strength)
        + lw_weapon_index(getattr(character, "weapon", None)) * 3
        + 4
    )
    return low, low + (strength | 1) - 1


def calculate_monster_damage(basehp: int) -> int:
    """Calculate damage dealt by a monster matching classic Ultima III formula.

    Java truth: ``Creature.getDamage`` (Creature.java:465-472) —
    x = nextInt(basehp >> 2); damage = (x >> 4) + ((x >> 2) & 0xFC) + x % 10.
    There is NO floor: a small monster deals 0 damage.
    """
    shift_val = basehp >> 2
    if shift_val <= 0:
        x = 0
    else:
        x = random.randint(0, shift_val - 1)

    damage = (x >> 4) + ((x >> 2) & 0xFC) + (x % 10)
    return damage


# USER-DIRECTED GBC-RULES DEVIATION (2026-11-16): GBC battle3.c:354-368 adds a
# terrain bonus to monster melee damage (+10 dungeon, +0 Sosaria surface, +30
# Ambrosia / Castle British / Castle of Death, +20 other towns/interiors).
# The GBC inside/peermap table maps onto py map ids; the dungeon maps are the
# maps.xml type="dungeon" rows.
_DUNGEON_MAP_IDS: frozenset | None = None


def _dungeon_map_ids() -> frozenset:
    """Lazily resolved ids of the maps.xml type="dungeon" rows."""
    global _DUNGEON_MAP_IDS
    if _DUNGEON_MAP_IDS is None:
        import py_exodus.assets as assets

        _DUNGEON_MAP_IDS = frozenset(
            assets.MAP_NAME_TO_ID[name]
            for name in ("PERINIAN", "DARDIN", "MINE", "FIRE", "DOOM", "SNAKE", "TIME")
        )
    return _DUNGEON_MAP_IDS


# LairWare Combat (UltimaSpellCombat.c:867): starting-HP ceiling per monster
# type, indexed by (gMonType / 2) & 0x0F, i.e. the LW tile index & 15.
LW_MONHPSTART = (0x20, 0x20, 0xF0, 0xF0, 0xC0, 0x60, 0xA0, 0x80,
                 0x30, 0x50, 0x70, 0xA0, 0xC0, 0xE0, 0xF0, 0xF0)
# Port creature tile -> LairWare tile index (Tiles.plist). Variants share
# their base type's gMonType. The port's "ranger" is a fighter variant.
LW_TILE_INDEX = {
    "grass": 1, "floor": 8, "chest": 9, "horse": 10,
    "serpent": 13, "squid": 14, "man-o-war": 14, "pirate": 15,
    "merchant": 16, "jester": 17, "guard": 18, "lord_british": 19,
    "fighter": 20, "ranger": 20, "cleric": 21, "wizard": 22, "thief": 23,
    "orc": 24, "skeleton": 25, "giant": 26, "daemon": 27, "pincher": 28,
    "dragon": 29, "balron": 30, "exodus": 31,
}


def lw_monhpstart(monster: Any) -> int:
    """LairWare monhpstart[] for this monster's type (unknown: from basehp)."""
    for attr in ("tile", "tile_name", "name"):
        key = str(getattr(monster, attr, "") or "").lower().replace(" ", "_")
        if key in LW_TILE_INDEX:
            return LW_MONHPSTART[LW_TILE_INDEX[key] & 0x0F]
    return int(getattr(monster, "basehp", 48) or 48)


def _armor_index(target_player: Any) -> int:
    """LW Player[40]: 0 none .. 7 exotic (the ArmorType order)."""
    from py_exodus.constants import ArmorType

    armor = getattr(target_player, "armor", None)
    try:
        return list(ArmorType).index(ArmorType(getattr(armor, "value", armor)))
    except (ValueError, TypeError):
        return 0


def lw_monster_hits(target_player: Any, context_map_id: int | None) -> bool:
    """Monster attack roll (C64 $8549-$8574, LairWare UltimaSpellCombat.c:
    1207-1216): in the Castle of Death a defender without exotic armor is
    hit automatically; otherwise the armour roll."""
    import py_exodus.assets as assets

    if context_map_id == assets.MAP_NAME_TO_ID["EXODUS"] and _armor_index(target_player) != 7:
        return True
    return lw_armor_roll(target_player)


def lw_armor_roll(target_player: Any) -> bool:
    """The C64's armour roll ($8565-$8574): ``rand(armor + 16) < 8`` hits,
    the roll 0..armor+15 (no armour 8 in 16, exotic 8 in 23). LairWare's
    RandNum(0, armor + 16) includes the top, 8 in armor + 17 (user ruling
    2026-12-02: the C64 wins)."""
    return c64_rand_below(_armor_index(target_player) + 0x10) < 8


def lw_monster_damage(monster: Any, target_player: Any, context_map_id: int | None) -> int:
    """LairWare hit damage (UltimaSpellCombat.c:1221-1226): RandNum(0,
    (monhpstart/8 + the target's max HP/100) | 1) + 1, then the location
    bonus. It grows with the victim's max HP, so strong parties stay tested."""
    return lw_monster_damage_roll(monster, target_player) + monster_damage_bonus(context_map_id)


def lw_monster_damage_roll(monster: Any, target_player: Any) -> int:
    """The random part of a monster's hit, before the location bonus
    (user rulings 2026-12-02):

        ceiling = (monhpstart / 8 + max_hp_byte) | 1
        damage = rand(ceiling) + 1          ; 1..ceiling

    ``max_hp_byte`` is the C64's BCD max-HP high byte (offset $1C, $85A1)
    read as a binary number, as the GBC rebuilds it (battle3.c:323-325):
    ``((max HP / 1000) << 4) + (max HP / 100) % 10``, so 1500 max HP adds
    21 where LairWare's max HP / 100 adds 15. The roll leaves out the top
    (C64 $46ED, GBC make_rnd; LairWare's RandNum(0, ceiling) includes it).
    The +1 is LairWare's and the GBC's; the C64's carry makes it +2
    ($4A63 -> ``ADC #1`` at $85A8), not adopted."""
    return c64_rand_below(monster_hit_ceiling(monster, target_player)) + 1


def max_hp_byte(max_hp: int) -> int:
    """The C64's BCD max-HP high byte read as binary (GBC battle3.c:323)."""
    max_hp = max(0, int(max_hp))
    return ((max_hp // 1000) << 4) + (max_hp // 100) % 10


def monster_hit_ceiling(monster: Any, target_player: Any) -> int:
    """The roll's ceiling of a monster's hit on ``target_player``."""
    max_hp = int(getattr(target_player, "max_hp", 0) or 0)
    return ((lw_monhpstart(monster) // 8) + max_hp_byte(max_hp)) | 1


# The dungeon's location bonus on a monster hit ($8175 = 1 -> $10, BCD 10).
DUNGEON_HIT_BONUS = 10


def monster_damage_bonus(context_map_id: int | None) -> int:
    """The location bonus on every monster hit, the C64's way ($85B0-$85B9):
    ``($8175 & 3) << 4`` goes straight into the BCD subtract at $7049, so
    $00/$10/$20/$30 take 0/10/20/30 HP. $8175 is the place before the
    battle (LairWare's Party[3], g835E): Sosaria 0 -> +0, dungeon 1 ->
    +10, town 2 -> +20, castle 3 (Castle British, Castle of Death) -> +30,
    Ambrosia 255 -> +30. An unknown context (None) counts as a town.
    LairWare read the byte as binary, 16/32/48 (UltimaSpellCombat.c:1226);
    user ruling 2026-12-02: the C64 wins."""
    if context_map_id is None:
        return 20
    if context_map_id in _dungeon_map_ids():
        return DUNGEON_HIT_BONUS
    import py_exodus.assets as assets

    if context_map_id == assets.MAP_NAME_TO_ID["SOSARIA"]:
        return 0
    if context_map_id in (
        assets.MAP_NAME_TO_ID["BRITISH"],
        assets.MAP_NAME_TO_ID["EXODUS"],
        assets.MAP_NAME_TO_ID["AMBROSIA"],
    ):
        return 30
    return 20


# LairWare monster loop (UltimaSpellCombat.c:1125-1140): the casters that go
# to monmagic, gMonType 0x1A serpent, 0x1C Man-O-War (tile "squid"), 0x2C
# wizard, 0x36 daemon, 0x3A dragon, 0x3C balron.
_MAGIC_POKE_TILES: frozenset[str] = frozenset(
    {"serpent", "man-o-war", "squid", "wizard", "daemon", "dragon", "balron"}
)


def _member_is_dead(member: Any) -> bool:
    is_dead = getattr(member, "is_dead", None)
    if callable(is_dead):
        return bool(is_dead())
    if is_dead is not None:
        return bool(is_dead)
    return (
        getattr(member, "status", None) == Status.DEAD
        or getattr(member, "hp", 1) <= 0
    )


def member_is_adjacent_to_monster(member: Any, monster: Any) -> bool:
    """Chebyshev distance 1 — a member standing beside the monster (or on it)."""
    dx = abs(getattr(member, "x", 999) - getattr(monster, "x", 0))
    dy = abs(getattr(member, "y", 999) - getattr(monster, "y", 0))
    return max(dx, dy) <= 1


def monster_has_magic_attribute(monster: Any) -> bool:
    """Whether the creature is one of LairWare's monmagic casters
    (UltimaSpellCombat.c:1125-1140)."""
    tile = str(getattr(monster, "tile", "") or "").strip().lower()
    return tile in _MAGIC_POKE_TILES


def try_monster_magic_poke(
    monster: Any,
    members: list[Any] | None,
    context_map_id: int | None = None,
) -> AttackResolution | None:
    """LairWare monmagic ($864A, UltimaSpellCombat.c:1125-1153), for a caster
    with no member next to it: the roll to cast (``monster_magic_roll``, the
    C64's 64 in 256), then ``gChnum = RandNum(0, 255) & 3``, a
    random party SLOT, cast at only if that member is Good; a poisoned,
    dead or empty slot sends the monster to move instead (None). The cast is
    afternext: Poison for a balron or Man-O-War, the armour roll and the
    damage (the melee resolver). ``members`` is the party in slot order
    (user ruling 2026-11-25, ledger B-14). Returns None when the caller must
    move the monster.
    """
    if not monster_has_magic_attribute(monster):
        return None
    party = list(members or [])
    living = [m for m in party if not _member_is_dead(m)]
    if not living or any(member_is_adjacent_to_monster(m, monster) for m in living):
        return None
    if not monster_magic_roll():
        return None
    slot = random.randint(0, 255) & 3
    if slot >= len(party) or getattr(party[slot], "status", None) != Status.GOOD:
        return None  # goto nextplr: the monster moves
    victim = party[slot]
    res = resolve_monster_melee_attack(
        monster, victim, context_map_id=context_map_id
    )
    # No "Magic Blast!": the original prints only PLR-n-HIT! (the arena's
    # line), user ruling 2026-12-02.
    return _dc_replace(res, hit=True, message=res.message)


def get_relative_direction_mask(width: int, height: int, to_x: int, to_y: int, from_x: int, from_y: int) -> int:
    """Java ``Utils.getRelativeDirection`` (Utils.java:359-401), fixed border
    (every combat map is MapBorderBehavior.fixed): the bitmask of the single
    axis-aligned directions that lead from (from_x, from_y) toward (to_x, to_y).
    """
    dx = from_x - to_x
    dy = from_y - to_y
    dirmask = 0
    if dx < 0:
        dirmask |= Direction.EAST.mask
    elif dx > 0:
        dirmask |= Direction.WEST.mask
    if dy < 0:
        dirmask |= Direction.SOUTH.mask
    elif dy > 0:
        dirmask |= Direction.NORTH.mask
    return dirmask


def trace_directional_path(
    combat_map: ConflictMap,
    dirmask: int,
    start_x: int,
    start_y: int,
    min_distance: int = 1,
    max_distance: int = 11,
    attack_through_objects: bool = False,
    check_for_creatures: bool = False,
    monsters: list[Any] | None = None,
) -> list[tuple[int, int]]:
    """Java ``Utils.getDirectionalActionPath`` (Utils.java:446-494) port.

    Walks the mask — which may hold TWO direction bits, so the "bolt" steps
    diagonally — up to ``max_distance`` tiles. The action stops at the map
    edge, or on the first blocking tile (unwalkable without rangeattackover,
    unless ``attack_through_objects``); the blocking tile itself is included
    in the path exactly as in Java.
    """
    from py_exodus.constants import TileAttrib as _TA

    path: list[tuple[int, int]] = []
    nx = start_x
    ny = start_y
    monster_positions: set[tuple[int, int]] = set()
    if check_for_creatures and monsters:
        for m in monsters:
            if not getattr(m, "is_dead", False):
                monster_positions.add((m.x, m.y))

    for _ in range(min_distance, max_distance + 1):
        if not (0 <= nx < combat_map.width and 0 <= ny < combat_map.height):
            break

        monster_blocked = (nx, ny) in monster_positions
        tile = combat_map.get_tile(nx, ny)
        tile_blocked = False
        if tile is not None:
            attribs = getattr(tile, "attribs", _TA.NONE)
            tile_blocked = bool(attribs & _TA.UNWALKABLE) and not bool(
                attribs & _TA.RANGEATTACKOVER
            )
        blocked = tile_blocked or monster_blocked
        can_attack_over = attack_through_objects and tile is not None

        path.append((nx, ny))
        if blocked and not can_attack_over:
            break

        if dirmask & Direction.NORTH.mask:
            ny -= 1
        if dirmask & Direction.SOUTH.mask:
            ny += 1
        if dirmask & Direction.EAST.mask:
            nx += 1
        if dirmask & Direction.WEST.mask:
            nx -= 1

    return path


def trace_projectile_path(
    combat_map: ConflictMap,
    start_x: int,
    start_y: int,
    direction: Direction,
    max_range: int = 16,
    attack_through_objects: bool = False,
    monsters: list[Any] | None = None,
    players: dict[int, tuple[int, int]] | None = None,
    is_player_attack: bool = True,
) -> list[tuple[int, int]]:
    """Trace directional projectile path until stopped by boundary, wall, or target creature.

    Stops at:
      - Map edge (0 <= x < 11, 0 <= y < 11)
      - Solid wall / unwalkable tile without rangeattackover (unless weapon attacks through objects)
      - Living target creature (monsters for player attacks; players for monster attacks).
        Player attacks pass cleanly through party members.
    """
    path: list[tuple[int, int]] = []
    nx = start_x
    ny = start_y

    monster_positions: set[tuple[int, int]] = set()
    if monsters:
        for m in monsters:
            if not getattr(m, "is_dead", False) and getattr(m, "hp", 1) > 0:
                monster_positions.add((m.x, m.y))

    player_positions_set: set[tuple[int, int]] = set()
    if players:
        for pos in players.values():
            player_positions_set.add(pos)

    for _ in range(1, max_range + 1):
        nx += direction.dx
        ny += direction.dy

        # Boundary check
        if not (0 <= nx < combat_map.width and 0 <= ny < combat_map.height):
            break

        path.append((nx, ny))

        # Check if hitting target (monsters for player attack, players for monster attack)
        if is_player_attack:
            if (nx, ny) in monster_positions:
                break
        else:
            if (nx, ny) in player_positions_set:
                break

        # Check wall / obstacle blocking
        tile = combat_map.get_tile(nx, ny)
        if tile is not None and not attack_through_objects:
            attribs = getattr(tile, "attribs", TileAttrib.NONE)
            is_unwalkable = bool(attribs & TileAttrib.UNWALKABLE)
            can_range_over = bool(attribs & TileAttrib.RANGEATTACKOVER)
            if is_unwalkable and not can_range_over:
                # Wall reached - projectile stops here
                break

    return path


def _deal_monster_damage_to_member(target_player: Any, damage: int) -> bool:
    """Java ``PartyMember.applyDamage(damage, true)`` (Party.java:556-577): the
    Task 2 chokepoint. Falls back to the pre-chokepoint direct mutation for
    bare ``Character`` stand-ins (tests) that carry no ``apply_damage``."""
    apply_damage = getattr(target_player, "apply_damage", None)
    if callable(apply_damage):
        return bool(apply_damage(damage, True))
    new_hp = target_player.hp - damage
    if new_hp < 1:  # LairWare HPSubtract (UltimaMain.c:3254): hp < 1 is dead
        target_player.status = Status.DEAD
        new_hp = 0
    target_player.hp = new_hp
    return True


def creature_wound_message(creature: Any) -> str:
    """The lines a landed player blow prints, the C64 way (ULT3 $8293,
    $82F6; LairWare CombatAttack, UltimaSpellCombat.c:1338-1339, and
    DamageMonster, 739-747): the creature's name, ``HIT!``, and on a kill
    ``KILLED! EXP.-n``. No wound levels (user 2026-12-02: the original only
    says hit or miss)."""
    name = str(getattr(creature, "name", "") or "").upper()
    lines = [name, "HIT!"] if name else ["HIT!"]
    if getattr(creature, "hp", 0) <= 0:
        lines.append(kill_line(creature))
    return "\n".join(lines)


def kill_line(creature: Any) -> str:
    """C64 $82F6 ``KILLED! EXP.-`` and the experience the kill paid."""
    return f"KILLED! EXP.-{getattr(creature, 'exp', 0)}"


def resolve_player_attack(
    character: Character,
    weapon_def: WeaponDef | None,
    target_monster: Any,
    distance: int = 1,
) -> AttackResolution:
    """Resolve an attack by a player character against a monster."""
    # Check weapon range constraint.
    # Java `attackAt` (Utils.java:841-845): an absolute-range weapon fired at
    # the wrong distance returns NONE and logs NOTHING — the range check is
    # silent, so this is an empty message (the arena skips writing it).
    if weapon_def is not None and distance > weapon_def.range:
        return AttackResolution(
            hit=False,
            damage=0,
            killed=False,
            result=AttackResult.MISS,
            target_pos=(target_monster.x, target_monster.y),
            message="",
        )

    # LairWare CombatAttack dexterity check (UltimaSpellCombat.c:1332-1337).
    is_hit = roll_hit(character.dex)
    if not is_hit:
        # Java's miss line (Utils.java:853): just `"Missed!"` — the GBC miss
        # message is the same terse form (battle.c missmsg, battle.c:96-99;
        # printed at battle.c:657-659).
        return AttackResolution(
            hit=False,
            damage=0,
            killed=False,
            result=AttackResult.MISS,
            target_pos=(target_monster.x, target_monster.y),
            message="MISSED!",  # C64 $822D
        )

    # LairWare DamageMonster (UltimaSpellCombat.c:734-738): `if (gMonType !=
    # 0x26) { /* not Lord British, har har */`. Only Lord British (0x4C / 2 =
    # 0x26, UltimaMain.c:1352) is spared; guards (0x48 / 2 = 0x24) take damage
    # and die like anyone else (B-11, user ruling 2026-11-25, replacing the
    # 2026-11-14 GBC battle.c:646-648 guard immunity).
    target_tile = (getattr(target_monster, "tile", "") or "").lower()
    if target_tile == "lord_british":
        # Message parity (item 3): GBC prints no text on that zero-damage
        # branch (battle.c:640-657 shows showmonsterhit → "HIT" and the
        # damage=0 write with no writegamemessage), so Java governs: a landed
        # hit runs the wound-status line through damageCreature with the HP
        # write skipped (the Utils.java:621 lord_british exemption), i.e. the
        # creature's current tier.
        return AttackResolution(
            hit=True,
            damage=0,
            killed=False,
            result=AttackResult.HIT,
            target_pos=(target_monster.x, target_monster.y),
            message=creature_wound_message(target_monster),
        )

    # Hit succeeds - calculate damage
    damage = calculate_player_damage(character, weapon_def)
    target_monster.hp = max(0, target_monster.hp - damage)
    killed = target_monster.hp <= 0

    if killed:
        exp_award = getattr(target_monster, "exp", 0)
        # Java Utils.dealDamage(PartyMember, Creature, damage) → awardXP
        # (Party.java:372-375, Utils.java:604-611): every player-caused death
        # pays the creature's EXP, capped at 9899 (LairWare AddExp,
        # UltimaMisc.c:475-477).
        award = getattr(character, "award_xp", None)
        if callable(award):
            award(exp_award)
        else:
            character.exp = min(EXP_CAP, character.exp + exp_award)

    # Message parity (item 3): whatever the outcome, Java's
    # ``Utils.damageCreature`` (Utils.java:617-653) is the only player
    # visible line — "{name} Killed! Exp. {n}" on death (Utils.java:628),
    # else the wound tier (Utils.java:634-650). No damage number, no
    # attacker name.
    msg = creature_wound_message(target_monster)

    return AttackResolution(
        hit=True,
        damage=damage,
        killed=killed,
        result=AttackResult.HIT,
        target_pos=(target_monster.x, target_monster.y),
        message=msg,
    )


def _decrement_lowest_stack(counts: dict[Any, int] | None) -> bool:
    """Decrement one owned stack, lowest index first (dict insertion order).

    GBC ``((players[pnum].armors)[itemnum])--`` / ``weapons`` equivalent:
    only a non-empty (owned) stack is decremented; nothing stolen otherwise.
    """
    if not counts:
        return False
    for item_type, count in counts.items():
        if count > 0:
            counts[item_type] = count - 1
            return True
    return False


# LairWare afternext (UltimaSpellCombat.c:1196-1202): gMonType 0x1C (Man-O-War),
# 0x38 (pincher) and 0x3C (balron) roll Poison; 0x2E (thief, a pirate's crew
# too: 782-784) rolls Pilfer. As LW tile indices (gMonType / 2):
_LW_POISONERS = frozenset({14, 28, 30})
_LW_PILFERER = 23


def _lw_type(monster: Any) -> int | None:
    for attr in ("tile", "tile_name", "name"):
        key = str(getattr(monster, attr, "") or "").lower().replace(" ", "_")
        if key in LW_TILE_INDEX:
            return LW_TILE_INDEX[key]
    return None


def lw_poison(target_player: Any) -> bool:
    """LairWare Poison ($8881, UltimaSpellCombat.c:1447-1460): one in four
    (``RandNum(0, 255) & 0x03``) a Good member becomes Poisoned."""
    if (random.randint(0, 255) & 0x03) != 0:
        return False
    if getattr(target_player, "status", None) != Status.GOOD:
        return False
    if debug.blocks_poison():
        return False
    target_player.status = Status.POISONED
    return True


def lw_pilfer(target_player: Any) -> str | None:
    """LairWare Pilfer ($881F, UltimaSpellCombat.c:1418-1445): half the time
    a weapon 1-15, else an armour 1-7; nothing for a 0, the readied/worn one
    or one not owned; otherwise the WHOLE stack is taken. The port's stacks
    hold the spares (the readied one is out of its stack), the same test."""
    from py_exodus.constants import ArmorType, WeaponType

    if random.randint(0, 255) < 128:
        item = random.randint(0, 15)
        kind, order, readied, stacks = (
            "weapon", list(WeaponType), getattr(target_player, "weapon", None),
            getattr(target_player, "weapons", None),
        )
    else:
        item = random.randint(0, 7)
        kind, order, readied, stacks = (
            "armor", list(ArmorType), getattr(target_player, "armor", None),
            getattr(target_player, "armors", None),
        )
    if item == 0 or stacks is None:
        return None
    pick = order[item]
    if readied == pick or stacks.get(pick, 0) == 0:
        return None
    stacks[pick] = 0
    return kind


def lw_afternext_specials(monster: Any, target_player: Any) -> tuple[bool, str | None]:
    """LairWare afternext (UltimaSpellCombat.c:1196-1202), before the armour
    roll, so a miss can poison or pilfer too (user ruling 2026-11-25,
    ledger B-12/B-13). Returns (poisoned, stolen kind)."""
    kind = _lw_type(monster)
    if kind in _LW_POISONERS:
        return lw_poison(target_player), None
    if kind == _LW_PILFERER:
        return False, lw_pilfer(target_player)
    return False, None


def resolve_monster_melee_attack(
    monster: Any,
    target_player: Any,
    armor_def: ArmorDef | None = None,
    context_map_id: int | None = None,
) -> AttackResolution:
    """Resolve a monster's melee ATTACK (Java CombatScreen.java:720-745).

    The hit roll is forced when the combat happens on the Castle of Death
    (Maps.EXODUS) and the defender is not wearing EXOTIC armor
    (CombatScreen.java:723). A hit deals ``Creature.getDamage`` through the
    ``PartyMember.applyDamage(_, True)`` chokepoint; a surviving target can be
    robbed (CombatScreen.java:733-743). Java logs nothing here (sounds only).

    LairWare afternext (UltimaSpellCombat.c:1196-1202): Poison (pinchers,
    balrons, Man-O-Wars) and Pilfer (thieves) roll first, hit or miss, then
    the armour roll (user ruling 2026-11-25, ledger B-12/B-13).
    """
    import py_exodus.assets as assets

    poisoned, stolen_item = lw_afternext_specials(monster, target_player)
    special_msg = ""  # the arena prints PLR-n-PILFERED! / -POISONED!

    # LairWare hit roll (user ruling 2026-11-22: LairWare monster attacks).
    is_hit = lw_monster_hits(target_player, context_map_id)

    if not is_hit:
        return AttackResolution(
            hit=False,
            damage=0,
            killed=False,
            result=AttackResult.MISS,
            target_pos=(getattr(target_player, "x", 0), getattr(target_player, "y", 0)),
            poisoned=poisoned,
            stolen_item=stolen_item,
            message=special_msg,
        )

    # LairWare damage, location bonus included (UltimaSpellCombat.c:1221-1226).
    damage = lw_monster_damage(monster, target_player, context_map_id)
    # Java: Utils.dealDamage(Creature, target) → applyDamage(damage, true);
    # False (no effect) when the member was already DEAD.
    applied = _deal_monster_damage_to_member(target_player, damage)
    killed = applied and getattr(target_player, "status", None) == Status.DEAD

    stolen_food = 0
    stolen_gold = 0

    if applied and not killed:
        # Java CombatScreen.java:733-743 — the Java melee theft branches, kept
        # for the food/gold robbers (rand.nextInt(8) == 0 gate).
        if getattr(monster, "steals", None) == "food" and random.randrange(8) == 0:
            # Java: adjustValue(food, -(rand.nextInt(10)), 9999, 0) — 0..9.
            stolen_food = random.randrange(10)
            food = getattr(target_player, "food", 0)
            if debug.CHEATS.supplies:  # SUPPLIES: food never drops
                stolen_food = 0
            setattr(target_player, "food", max(0, food - stolen_food))
        elif getattr(monster, "steals", None) == "gold" and random.randrange(8) == 0:
            # Java: adjustValue(gold, -(rand.nextInt(40)), 9999, 0) — 0..39.
            stolen_gold = random.randrange(40)
            gold = getattr(target_player, "gold", 0)
            setattr(target_player, "gold", max(0, gold - stolen_gold))

    # LairWare prints the member and PILFERED! (MoreMessages 148) or
    # POISONED! (149); no monster both poisons and pilfers.
    msg = ""  # the arena prints PLR-n-PILFERED! / -POISONED! and the hit
    return AttackResolution(
        hit=True,
        damage=damage,
        killed=killed,
        result=AttackResult.HIT,
        target_pos=(getattr(target_player, "x", 0), getattr(target_player, "y", 0)),
        poisoned=poisoned,
        stolen_item=stolen_item,
        stolen_food=stolen_food,
        stolen_gold=stolen_gold,
        message=msg,
    )


def resolve_monster_ranged_attack(
    monster: Any,
    target_player: Any,
    armor_def: ArmorDef | None = None,
    context_map_id: int | None = None,
    ship_battle: bool = False,
    members: list[Any] | None = None,
    target_slot: int | None = None,
) -> AttackResolution:
    """Resolve a monster's ranged bolt vs a party member (Java
    ``CombatScreen.rangedAttackAt``, CombatScreen.java:591-678).

    Java's single ``rangedAttackAt`` body: the hit roll (forced on EXODUS vs a
    non-EXOTIC defender), then the ``rangedhittile`` effect switch, then —
    when the bolt HIT — one more ``dealDamage``:

    - fire/lava ("Fiery Hit!") and energy ("Electrified!") roll damage in the
      effect switch AND again on a hit → damage TWICE on a hit, once on a miss;
    - poison rolls 1-in-2 to set POISONED (hit or miss, no damage of its own);
    - magic/rocks/none deal a single damage roll, only on a hit.

    ``ship_battle`` (the party's transport at battle start is a SHIP) replaces
    the whole branch with the GBC cannonfire party-wide rules; ``members`` (the
    living party roster) feeds the ship branch's party-wide damage roster.
    """
    import py_exodus.assets as assets

    # USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): in a ship battle the
    # monster ranged branch is GBC cannonfire — no bolt trace; every living
    # party member takes one random.randrange(78) blow through the
    # _deal_monster_damage_to_member (PartyMember.applyDamage) chokepoint.
    # damage totals the individual rolls; killed reports any member lost.
    if ship_battle:
        # ``members`` is the whole party in slot order (dead members kept
        # in place), so PLR-n is the slot; without it the lone target is
        # numbered by ``target_slot`` (0-based), PLR-1 when that is unknown.
        if members is not None:
            slots = list(enumerate(members))
        else:
            slots = [(target_slot or 0, target_player)]
        total = 0
        killed = False
        # Playtest-1 fix batch, item 4 (user-approved affordance deviating
        # from Java's silence): each landed blow reports in the port's voice
        # — the per-member damage never left the resolver before, so the
        # lines are assembled here and ride the message pipeline the arena
        # already mirrors. Zero-damage blows stay silent (a blow that takes
        # nothing is a miss for the transcript's purpose).
        lines: list[str] = []
        for slot, member in slots:
            if _member_is_dead(member):
                continue
            n = slot + 1
            amount = random.randrange(78)
            _deal_monster_damage_to_member(member, amount)
            total += amount
            died = getattr(member, "status", None) == Status.DEAD
            killed = killed or died
            if amount > 0:
                lines.append(f"PLR-{n}-HIT!")  # C64 $8534/$8586
                if died:
                    lines.append("KILLED!!!")  # C64 $85F4
        return AttackResolution(
            hit=True,
            damage=total,
            killed=killed,
            result=AttackResult.HIT,
            target_pos=(getattr(target_player, "x", 0), getattr(target_player, "y", 0)),
            # Item 3 note: this mechanic is GBC-adopted (cannonfire);
            # GBC prints no text for it (cannonfire3, battle3.c:501-560,
            # calls no writegamemessage) and Java's rangedAttackAt logs only
            # "Electrified!"/"Fiery Hit!"/"Poisoned!" — the barrage line
            # stays as the branch's player feedback per the item-3 ruling to
            # keep GBC-adopted mechanic strings and note them.
            message="\n".join(lines),
        )

    # LairWare hit roll and damage for monster bolts and spells too: its
    # monmagic and monshoot paths end in the same roll/damage code
    # (UltimaSpellCombat.c:1138-1226; user ruling 2026-11-22).
    hit = lw_monster_hits(target_player, context_map_id)
    if str(getattr(monster, "tile", "")).lower() == "dragon":
        hit = True  # monshoot skips the roll (UltimaSpellCombat.c:1193)

    hit_tile = (getattr(monster, "ranged_hit_tile", None) or "").lower()
    effect: str | None = None
    if hit_tile == "poison":
        effect = "poison"
    elif hit_tile == "fire":
        effect = "fire"
    elif hit_tile == "energy":
        effect = "energy"

    damage_total = 0
    killed = False
    poisoned = False
    message_parts: list[str] = []

    def _bolt() -> int:
        return lw_monster_damage(monster, target_player, context_map_id)

    def _deal(amount: int) -> None:
        nonlocal damage_total, killed
        _deal_monster_damage_to_member(target_player, amount)
        damage_total += amount
        killed = getattr(target_player, "status", None) == Status.DEAD

    # Java CombatScreen.java:646-671 — the effect switch, entered whatever the
    # hit roll said.
    # LairWare deals one damage roll per landed bolt; Java's extra roll for
    # fire/energy (hit or miss) is gone (user ruling 2026-11-22).
    if effect == "energy" and hit:
        pass  # the arena prints PLR-n-HIT!
    elif effect == "fire" and hit:
        pass  # the arena prints PLR-n-HIT!
    elif effect == "poison":
        # CombatScreen.java:661-667 — 1-in-2 to poison a non-poisoned member.
        if random.randrange(2) == 0 and getattr(target_player, "status", None) != Status.POISONED:
            if not getattr(target_player, "is_dead", lambda: False)() and not debug.blocks_poison():
                target_player.status = Status.POISONED
                poisoned = True
                pass  # the arena prints PLR-n-POISONED!

    # CombatScreen.java:673-675 — the hit's own dealDamage.
    if hit:
        _deal(_bolt())
        if effect in (None, "magic", "rocks") and not message_parts:
            pass  # Java logs nothing for the plain bolt
    elif effect == "poison" and not poisoned:
        pass  # a missed poison bolt leaves no trace

    return AttackResolution(
        hit=hit,
        damage=damage_total,
        killed=killed,
        result=AttackResult.HIT if hit else AttackResult.MISS,
        target_pos=(getattr(target_player, "x", 0), getattr(target_player, "y", 0)),
        poisoned=poisoned,
        message="".join(f"{p}\n" for p in message_parts).rstrip("\n"),
    )


def resolve_monster_attack(
    monster: Any,
    target_player: Any,
    armor_def: ArmorDef | None = None,
    is_ranged: bool = False,
    context_map_id: int | None = None,
    ship_battle: bool = False,
    members: list[Any] | None = None,
    target_slot: int | None = None,
) -> AttackResolution:
    """Resolve an attack by a monster against a player character."""
    if is_ranged:
        return resolve_monster_ranged_attack(
            monster,
            target_player,
            armor_def=armor_def,
            context_map_id=context_map_id,
            ship_battle=ship_battle,
            members=members,
            target_slot=target_slot,
        )
    return resolve_monster_melee_attack(
        monster, target_player, armor_def=armor_def, context_map_id=context_map_id
    )
