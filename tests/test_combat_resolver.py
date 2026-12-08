"""Creature specials in monster attack resolution.

LairWare afternext (UltimaSpellCombat.c:1196-1202; user ruling 2026-11-25,
ledger B-12/B-13): Poison (pinchers, balrons, Man-O-Wars) and Pilfer
(thieves) roll on every attack, before the armour roll, so a miss counts
too. monmagic (1145-1153, B-14) picks a random party slot and casts only at
a Good member. The Java food/gold robbers (CombatScreen.java:733-743) stay.
"""
import random

import pytest

from py_exodus.assets import MAP_NAME_TO_ID
from py_exodus.combat import resolver as resolver_mod
from py_exodus.combat.arena import CombatMonster
from py_exodus.combat.resolver import (
    monster_damage_bonus,
    resolve_monster_attack,
    resolve_monster_ranged_attack,
    resolve_player_attack,
    try_monster_magic_poke,
)
from py_exodus.constants import ArmorType, Status, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.defs import CreatureDef

THIEF = CreatureDef(id=12, name="Thief", tile="thief", basehp=80, steals="equipment")
PINCHER = CreatureDef(id=17, name="Pincher", tile="pincher", basehp=144, poisons=True)
MUNCHER = CreatureDef(id=1, name="Muncher", tile="orc", basehp=48, steals="food")
CUTPURSE = CreatureDef(id=2, name="Cutpurse", tile="orc", basehp=48, steals="gold")
ORC = CreatureDef(id=3, name="Orc", tile="orc", basehp=48)

WIZARD = CreatureDef(id=16, name="Wizard", tile="wizard", basehp=112,
                     ranged=True, ranged_hit_tile="magic")

GUARD = CreatureDef(id=6, name="Guard", tile="guard", basehp=128)
LORD_BRITISH = CreatureDef(id=7, name="Lord British", tile="lord_british",
                           basehp=255, invincible=True)


def _forced_hit(monkeypatch, damage=1):
    """Force the monster hit roll and damage so only the on-hit specials vary
    (LairWare roll/damage since 2026-11-22; the Java seams stay patched for
    the player-side callers)."""
    monkeypatch.setattr(resolver_mod, "roll_hit", lambda *a, **k: True)
    monkeypatch.setattr(resolver_mod, "calculate_monster_damage", lambda basehp=48: damage)
    monkeypatch.setattr(resolver_mod, "lw_monster_hits", lambda *a, **k: True)
    monkeypatch.setattr(resolver_mod, "lw_monster_damage_roll", lambda *a, **k: damage)


def _attacker():
    return Character("Hero", "M", hp=999, max_hp=999, dexterity=40)


def _forced_hit_flat(monkeypatch, damage):
    """_forced_hit with the GBC terrain bonus zeroed, so `damage` is exact."""
    _forced_hit(monkeypatch, damage=damage)
    monkeypatch.setattr(
        resolver_mod, "monster_damage_bonus", lambda context_map_id=None: 0
    )


def _stocked_member():
    member = Character("Hero", "M", hp=999, max_hp=999)
    member.weapons[WeaponType.DAGGER] = 2
    member.weapons[WeaponType.SWORD] = 1
    member.armors[ArmorType.CLOTH] = 1
    member.armors[ArmorType.CHAIN] = 3
    return member


# --- thief equipment theft ---------------------------------------------------


def test_thief_steals_armor_or_weapon_from_inventory(monkeypatch):
    """LairWare Pilfer (UltimaSpellCombat.c:1418-1445): half the time a
    weapon 1-15, else an armour 1-7; when owned and not readied/worn the
    WHOLE stack is taken."""
    _forced_hit(monkeypatch)
    random.seed(20261114)
    monster = CombatMonster(THIEF, 0, 0)
    thefts: list[str] = []
    for _ in range(200):
        member = _stocked_member()
        weapons_before = dict(member.weapons)
        armors_before = dict(member.armors)
        res = resolve_monster_attack(monster=monster, target_player=member)
        weapons_after = dict(member.weapons)
        armors_after = dict(member.armors)
        if res.stolen_item is None:
            assert weapons_after == weapons_before
            assert armors_after == armors_before
        else:
            assert res.stolen_item in ("weapon", "armor")
            stacks_before, stacks_after = (
                (weapons_before, weapons_after) if res.stolen_item == "weapon"
                else (armors_before, armors_after)
            )
            gone = [k for k in stacks_before if stacks_before[k] != stacks_after[k]]
            assert len(gone) == 1 and stacks_after[gone[0]] == 0
            thefts.append(res.stolen_item)
    assert thefts
    assert set(thefts) == {"weapon", "armor"}


def test_thief_theft_carries_pilfered_message(monkeypatch):
    """LairWare Pilfer prints MoreMessages 148, PILFERED! (UltimaSpellCombat.c
    :1440-1443). The resolution carries "PILFERED!" on a theft so the arena
    log pipeline surfaces it; every other outcome stays silent."""
    _forced_hit(monkeypatch)
    random.seed(20261114)
    saw_theft = False
    for _ in range(300):
        member = _stocked_member()
        res = resolve_monster_attack(
            monster=CombatMonster(THIEF, 0, 0), target_player=member
        )
        if res.stolen_item is not None:
            assert res.message == ""  # the arena prints PLR-n-PILFERED!
            saw_theft = True
        else:
            assert res.message == ""
    assert saw_theft


def test_thief_does_not_take_food_or_gold(monkeypatch):
    """The equipment branch must not also trigger the Java food/gold paths."""
    _forced_hit(monkeypatch)
    random.seed(99)
    for _ in range(50):
        member = _stocked_member()
        member.food = 9999
        member.gold = 9999
        res = resolve_monster_attack(monster=CombatMonster(THIEF, 0, 0), target_player=member)
        assert res.stolen_food == 0
        assert res.stolen_gold == 0
        assert member.food == 9999
        assert member.gold == 9999


def test_non_thief_never_strips_equipment(monkeypatch):
    """steals is None or food/gold: no stolen_item, inventory untouched."""
    _forced_hit(monkeypatch)
    random.seed(3)
    for definition in (ORC, MUNCHER, CUTPURSE):
        for _ in range(50):
            member = _stocked_member()
            weapons_before = dict(member.weapons)
            armors_before = dict(member.armors)
            res = resolve_monster_attack(
                monster=CombatMonster(definition, 0, 0), target_player=member
            )
            assert res.stolen_item is None
            assert dict(member.weapons) == weapons_before
            assert dict(member.armors) == armors_before


# --- melee poison -------------------------------------------------------------


def test_pincher_melee_poisons_about_25_percent(monkeypatch):
    """LairWare Poison (UltimaSpellCombat.c:1447-1453): one RandNum(0, 255)
    per attack, & 3 == 0 poisons a Good member (about 1 in 4)."""
    _forced_hit(monkeypatch)
    poison_rolls: list[int] = []
    real_randint = resolver_mod.random.randint

    def spy(a, b):
        value = real_randint(a, b)
        if (a, b) == (0, 255):
            poison_rolls.append(value)
        return value

    monster = CombatMonster(PINCHER, 0, 0)  # its HP roll is no poison roll
    monkeypatch.setattr(resolver_mod.random, "randint", spy)
    poisoned_hits = 0
    for _ in range(200):
        member = Character("Hero", "M", hp=999, max_hp=999)
        res = resolve_monster_attack(monster=monster, target_player=member)
        assert res.poisoned == (member.status == Status.POISONED)
        poisoned_hits += res.poisoned
    assert len(poison_rolls) == 200  # one roll per attack
    assert poisoned_hits == sum(1 for r in poison_rolls if r & 3 == 0)
    assert 25 <= poisoned_hits <= 75


def _poison_roll(monkeypatch, value):
    real_randint = resolver_mod.random.randint
    monkeypatch.setattr(
        resolver_mod.random, "randint",
        lambda a, b: value if (a, b) == (0, 255) else real_randint(a, b),
    )


def test_melee_poison_only_from_poisoners_even_on_a_killing_blow(monkeypatch):
    """Non-poisoner never poisons. LW rolls Poison before the blow, so a
    poisoning blow that kills leaves the member dead."""
    _forced_hit(monkeypatch, damage=1)
    _poison_roll(monkeypatch, 0)
    member = Character("Hero", "M", hp=999, max_hp=999)
    res = resolve_monster_attack(monster=CombatMonster(ORC, 0, 0), target_player=member)
    assert not res.poisoned
    assert member.status != Status.POISONED

    _forced_hit(monkeypatch, damage=9999)
    victim = Character("Hero", "M", hp=5, max_hp=5)
    res = resolve_monster_attack(monster=CombatMonster(PINCHER, 0, 0), target_player=victim)
    assert res.killed
    assert res.poisoned
    assert victim.status == Status.DEAD


def test_poisoner_hit_carries_poisoned_message(monkeypatch):
    """LairWare Poison prints MoreMessages 149, POISONED!
    (UltimaSpellCombat.c:1455-1458); a non-poisoner's hit stays silent."""
    _forced_hit(monkeypatch)
    _poison_roll(monkeypatch, 0)
    monster = CombatMonster(PINCHER, 0, 0)
    member = Character("Hero", "M", hp=999, max_hp=999)
    res = resolve_monster_attack(monster=monster, target_player=member)
    assert res.poisoned
    assert member.status == Status.POISONED
    assert res.message == ""  # the arena prints PLR-n-POISONED!

    res = resolve_monster_attack(monster=CombatMonster(ORC, 0, 0), target_player=member)
    assert res.hit and not res.poisoned
    assert res.message == ""


def test_poison_on_a_miss(monkeypatch):
    """Before the armour roll (UltimaSpellCombat.c:1196-1198, 1212-1214): a
    miss poisons too."""
    monkeypatch.setattr(resolver_mod, "lw_monster_hits", lambda *a, **k: False)
    _poison_roll(monkeypatch, 4)
    member = Character("Hero", "M", hp=999, max_hp=999)
    res = resolve_monster_attack(monster=CombatMonster(PINCHER, 0, 0), target_player=member)
    assert not res.hit and res.poisoned and member.hp == 999
    assert res.message == ""  # the arena prints PLR-n-POISONED!


def test_already_poisoned_hit_stays_silent(monkeypatch):
    """Poison (UltimaSpellCombat.c:1452-1453): `if (Player[rosNum][17] !=
    'G') return;` - no second poison, no "POISONED!" line."""
    _forced_hit(monkeypatch)
    _poison_roll(monkeypatch, 0)
    member = Character("Hero", "M", hp=999, max_hp=999)
    member.status = Status.POISONED
    res = resolve_monster_attack(monster=CombatMonster(PINCHER, 0, 0), target_player=member)
    assert res.hit and not res.poisoned
    assert member.status == Status.POISONED
    assert res.message == ""


def test_roster_never_pairs_poison_with_theft():
    """Collision guard for the shared melee message slot: no creature in the
    roster both poisons and steals, so POISONED! and PILFERED! can never
    both fire on the same attack."""
    import xml.etree.ElementTree as ET
    from pathlib import Path

    xml_path = Path(__file__).resolve().parent.parent / "assets" / "xml" / "creatures.xml"
    for elem in ET.parse(xml_path).getroot().iter("creature"):
        if (elem.get("poisons") or "").lower() == "true":
            assert elem.get("steals") is None, elem.get("name")


# --- Java food/gold theft regression ------------------------------------------


def test_food_and_gold_theft_paths_still_behave(monkeypatch):
    """Java CombatScreen.java:733-743 branches survive the LW specials."""
    _forced_hit(monkeypatch)
    random.seed(11)
    food_dropped = gold_dropped = False
    for _ in range(150):
        food_member = Character("Hero", "M", hp=999, max_hp=999)
        food_member.food = 9999
        gold_member = Character("Hero", "M", hp=999, max_hp=999)
        gold_member.gold = 9999
        res_food = resolve_monster_attack(
            monster=CombatMonster(MUNCHER, 0, 0), target_player=food_member
        )
        res_gold = resolve_monster_attack(
            monster=CombatMonster(CUTPURSE, 0, 0), target_player=gold_member
        )
        assert res_food.stolen_item is None and res_gold.stolen_item is None
        if food_member.food < 9999:
            food_dropped = True
        if gold_member.gold < 9999:
            gold_dropped = True
    assert food_dropped and gold_dropped


# --- guard / Lord British attack immunity -------------------------------------


def test_lord_british_takes_zero_damage(monkeypatch):
    """LairWare DamageMonster (UltimaSpellCombat.c:738): `if (gMonType !=
    0x26) { /* not Lord British, har har */` - a landed player hit on Lord
    British deals 0 and never kills."""
    monkeypatch.setattr(resolver_mod, "roll_hit", lambda *a, **k: True)
    monster = CombatMonster(LORD_BRITISH, 0, 0)
    res = resolve_player_attack(
        character=_attacker(), weapon_def=None, target_monster=monster
    )
    assert res.hit and res.damage == 0 and not res.killed
    assert res.result.name == "HIT"
    assert monster.hp == monster.max_hp
    assert not monster.is_dead
    assert res.message  # 0-damage immunity still reports a message


def test_guard_takes_damage_across_seeded_rolls():
    """LairWare DamageMonster (UltimaSpellCombat.c:734-756) spares only Lord
    British; a guard (gMonType 0x24) loses HP to landed hits (B-11, user
    ruling 2026-11-25), while Lord British never does."""
    guard = CombatMonster(GUARD, 0, 0)
    lb = CombatMonster(LORD_BRITISH, 0, 0)
    random.seed(4242)
    hits = 0
    for _ in range(50):
        if guard.is_dead:
            break
        res = resolve_player_attack(
            character=_attacker(), weapon_def=None, target_monster=guard
        )
        if res.hit:
            hits += 1
            assert res.damage > 0
        resolve_player_attack(character=_attacker(), weapon_def=None, target_monster=lb)
        assert lb.hp == lb.max_hp
    assert hits and guard.hp < guard.max_hp


# --- terrain damage bonus -----------------------------------------------------


def test_monster_damage_bonus_tiers():
    """C64 $85B0-$85B9 (user ruling 2026-12-02): ($8175 & 3) << 4 into the
    BCD subtract: Sosaria 0, dungeons 10, towns 20, castles (British, the
    Castle of Death) 30, Ambrosia (Party[3] = 255) 30; an unknown context
    counts as a town. LairWare's binary reading gave 16/32/48."""
    for name in ("PERINIAN", "DARDIN", "MINE", "FIRE", "DOOM", "SNAKE", "TIME"):
        assert monster_damage_bonus(MAP_NAME_TO_ID[name]) == 10
    assert monster_damage_bonus(MAP_NAME_TO_ID["SOSARIA"]) == 0
    for name in ("BRITISH", "EXODUS", "AMBROSIA"):
        assert monster_damage_bonus(MAP_NAME_TO_ID[name]) == 30
    for name in ("LCB", "DAWN", "YEW", "DEATH"):
        assert monster_damage_bonus(MAP_NAME_TO_ID[name]) == 20
    assert monster_damage_bonus(None) == 20


def test_melee_damage_applies_terrain_bonus(monkeypatch):
    """LairWare: monster hit damage adds the location bonus to the roll."""
    _forced_hit(monkeypatch, damage=1)
    monster = CombatMonster(ORC, 0, 0)
    expected_by_name = {
        "MINE": 11,  # 1 + 10 dungeon
        "SOSARIA": 1,  # 1 + 0 Sosaria surface
        "AMBROSIA": 31,  # 1 + 30 Ambrosia
        "BRITISH": 31,  # 1 + 30 Castle British
        "EXODUS": 31,  # 1 + 30 Castle of Death
        "DAWN": 21,  # 1 + 20 town
        None: 21,  # unknown context counts as a town
    }
    for map_name, want in expected_by_name.items():
        member = Character("Hero", "M", hp=999, max_hp=999)
        context = None if map_name is None else MAP_NAME_TO_ID[map_name]
        res = resolve_monster_attack(
            monster=monster, target_player=member, context_map_id=context
        )
        assert res.damage == want, map_name
        assert member.hp == 999 - want, map_name


# --- LairWare monmagic (UltimaSpellCombat.c:1125-1153, ledger B-14) ---------


def _placed_member(x, y, hp=999):
    member = Character("Hero", "M", hp=hp, max_hp=hp)
    member.x, member.y = x, y
    return member


def _randrange_spy(monkeypatch, capture_n):
    """Capture every randrange(<capture_n>) call while passing the rest through."""
    real_randrange = resolver_mod.random.randrange
    captured: list[int] = []

    def spy(n):
        value = real_randrange(n)
        if n == capture_n:
            captured.append(value)
        return value

    monkeypatch.setattr(resolver_mod.random, "randrange", spy)
    return captured


def _poke_roll_spy(monkeypatch):
    """Capture every roll to cast (monster_magic_roll) as it is made."""
    real = resolver_mod.monster_magic_roll
    captured: list[bool] = []

    def spy():
        captured.append(real())
        return captured[-1]

    monkeypatch.setattr(resolver_mod, "monster_magic_roll", spy)
    return captured


def _force_poke_success(monkeypatch):
    """The roll to cast passes, so the blast always fires."""
    monkeypatch.setattr(resolver_mod, "monster_magic_roll", lambda: True)


def _slot(monkeypatch, slot):
    real_randint = resolver_mod.random.randint
    monkeypatch.setattr(
        resolver_mod.random, "randint",
        lambda a, b: slot if (a, b) == (0, 255) else real_randint(a, b),
    )


def test_magic_wizard_pokes_distant_members(monkeypatch):
    """With no adjacent member a caster rolls RandNum(0, 0xC0) > 127 and, on
    success, attacks the member in a random slot (RandNum(0, 255) & 3) with
    the normal roll; no bolt trace."""
    _forced_hit_flat(monkeypatch, damage=9)
    _force_poke_success(monkeypatch)
    for slot, hit_index in ((0, 0), (1, 1), (4, 0), (5, 1)):
        _slot(monkeypatch, slot)
        members = [_placed_member(8, 8), _placed_member(9, 9)]
        res = try_monster_magic_poke(
            monster=CombatMonster(WIZARD, 0, 0), members=members, context_map_id=None
        )
        assert res is not None
        assert res.message == ""  # no "Magic Blast!" (C64)
        assert res.hit and res.killed is False
        assert [m.hp for m in members] == [
            999 - 9 if i == hit_index else 999 for i in range(2)
        ]


def test_monster_magic_roll_is_a_byte_modulo_192_with_bit_7(monkeypatch):
    """C64 rand(192) with bit 7 set (user ruling 2026-12-08): the roll is a
    random byte modulo 192, so the bytes 128-191 pass and 192-255 wrap to
    0-63 and fail: 64 in 256."""
    for byte, casts in ((0, False), (127, False), (128, True), (191, True), (192, False), (255, False)):
        monkeypatch.setattr(resolver_mod.random, "randint", lambda a, b, v=byte: v)
        assert resolver_mod.monster_magic_roll() is casts


def test_magic_poke_rate_is_a_quarter(monkeypatch):
    """blasts === the count of rolls to cast that pass, a quarter of them
    (a full party of four Good members, so every slot casts)."""
    _forced_hit(monkeypatch, damage=7)
    rolls = _poke_roll_spy(monkeypatch)
    random.seed(4242)
    blasts = 0
    for _ in range(200):
        res = try_monster_magic_poke(
            monster=CombatMonster(WIZARD, 0, 0),
            members=[_placed_member(8, 8), _placed_member(9, 9),
                     _placed_member(9, 8), _placed_member(8, 9)],
        )
        blasts += res is not None
    assert len(rolls) == 200  # one roll per no-adjacent ranged action
    assert blasts == sum(rolls)
    assert 30 <= blasts <= 70  # a quarter of 200


def test_failed_poke_roll_falls_through_to_bolt(monkeypatch):
    """A failed make_rnd(0xC1)&0x80 draw leaves the plain bolt behavior."""
    _forced_hit_flat(monkeypatch, damage=7)  # LW bolts take the location bonus too
    monkeypatch.setattr(resolver_mod, "monster_magic_roll", lambda: False)
    member = _placed_member(8, 8)
    monster = CombatMonster(WIZARD, 0, 0)
    res = try_monster_magic_poke(
        monster=monster, members=[member], context_map_id=None
    )
    assert res is None
    # nothing happened here — the CALLER's bolt path is what acts instead, and
    # it still deals its plain bolt with no blast message:
    bolt = resolve_monster_ranged_attack(
        monster=monster, target_player=member, members=[member]
    )
    assert bolt.message == ""
    assert bolt.damage == 7
    assert member.hp == 999 - 7


def test_non_magic_creature_never_pokes(monkeypatch):
    """Tile outside the magic set: the roll to cast is not even made."""
    _forced_hit(monkeypatch, damage=6)
    rolls = _poke_roll_spy(monkeypatch)
    monster = CombatMonster(ORC, 0, 0)
    assert try_monster_magic_poke(
        monster=monster, members=[_placed_member(8, 8), _placed_member(9, 9)]
    ) is None
    assert rolls == []


def test_adjacent_member_blocks_the_poke(monkeypatch):
    """A living member beside the monster: the bolt path stays untouched."""
    _forced_hit(monkeypatch, damage=6)
    rolls = _poke_roll_spy(monkeypatch)
    monster = CombatMonster(WIZARD, 0, 0)
    adjacent = _placed_member(1, 0)
    far = _placed_member(9, 9)
    assert try_monster_magic_poke(
        monster=monster, members=[adjacent, far], context_map_id=None
    ) is None
    assert rolls == []


def test_magic_poke_at_a_slot_not_good_moves_instead(monkeypatch):
    """UltimaSpellCombat.c:1146-1148: `if (Player[Party[7 + gChnum]][17] !=
    'G') goto nextplr;` - a dead, poisoned or empty slot: no cast (None, the
    caller moves the monster), nobody hurt."""
    _forced_hit_flat(monkeypatch, damage=9)
    _force_poke_success(monkeypatch)
    living = _placed_member(8, 8)
    dead = _placed_member(3, 3, hp=0)
    dead.status = Status.DEAD
    sick = _placed_member(9, 9)
    sick.status = Status.POISONED
    for slot in (1, 2, 3):  # dead, poisoned, empty
        _slot(monkeypatch, slot)
        assert try_monster_magic_poke(
            monster=CombatMonster(WIZARD, 0, 0),
            members=[living, dead, sick],
            context_map_id=None,
        ) is None
    assert (living.hp, dead.hp, sick.hp) == (999, 0, 999)


# --- GBC ship-battle cannonfire -----------------------------------------------


def test_ship_battle_cannonfire_hits_every_living_member(monkeypatch):
    """USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): in a ship battle the
    monster ranged branch is cannonfire — every living member takes one
    randrange(78) blow through the damage chokepoint, dead members untouched
    (GBC battle3.c:507-536)."""
    rolls = _randrange_spy(monkeypatch, 78)
    living_a = _placed_member(5, 5)
    living_b = _placed_member(6, 5)
    dead = _placed_member(7, 5, hp=0)
    dead.status = Status.DEAD
    res = resolve_monster_ranged_attack(
        monster=CombatMonster(ORC, 0, 0),
        target_player=living_a,
        ship_battle=True,
        members=[living_a, dead, living_b],
    )
    # Playtest-1 item 4 affordance: the barrage line is followed by one
    # cannonfire hit line per member whose blow dealt damage (a blow that
    # rolls 0 stays silent; the dead member is never hit).
    msg_lines = res.message.split("\n")
    # C64: one PLR-n-HIT! per member the barrage hurt, nothing else.
    assert len(msg_lines) == sum(1 for r in rolls if r > 0)
    for line in msg_lines:
        assert line in ("PLR-1-HIT!", "PLR-3-HIT!")
    assert res.hit and res.result.name == "HIT"
    assert len(rolls) == 2  # one roll per living member, none for the dead one
    assert all(0 <= r < 78 for r in rolls)
    assert living_a.hp == living_a.max_hp - rolls[0]
    assert living_b.hp == living_b.max_hp - rolls[1]
    assert dead.hp == 0 and dead.status == Status.DEAD
    assert res.damage == sum(rolls)
    assert res.killed is False


def test_ship_battle_cannonfire_can_kill_and_reports_it(monkeypatch):
    """A lethal barrage still routes through apply_damage and reports `killed`."""
    rolls = _randrange_spy(monkeypatch, 78)
    real_randrange = resolver_mod.random.randrange

    def spy(n):
        value = real_randrange(n)
        if n == 78:
            rolls.append(value)
            return 77
        return value

    monkeypatch.setattr(resolver_mod.random, "randrange", spy)
    victim = _placed_member(5, 5, hp=10)
    res = resolve_monster_ranged_attack(
        monster=CombatMonster(ORC, 0, 0),
        target_player=victim,
        ship_battle=True,
        members=[victim],
    )

    # Playtest-1 item 4 affordance: the death rides its own line and the
    # killing blow is reported with its number (77 exactly).
    assert res.message == "PLR-1-HIT!\nKILLED!!!"
    assert res.killed
    assert victim.status == Status.DEAD
    assert victim.hp == 0

# --- Necorp leaves no debuff (LairWare UltimaSpellCombat.c:500-521, P-19) ---


def test_necorp_hit_monster_melee_damage_is_untouched(monkeypatch):
    """A monster Necorp brought to 5 HP still hits for its full roll: LW's
    Necorp only writes MonsterHP (the GBC monsterpower halving is gone)."""
    _forced_hit_flat(monkeypatch, damage=11)
    monster = CombatMonster(ORC, 0, 0)
    monster.hp = 5
    member = Character("Hero", "M", hp=999, max_hp=999)
    res = resolve_monster_attack(monster=monster, target_player=member)
    assert res.damage == 11
    assert member.hp == 999 - 11


def test_ship_battle_cannonfire_numbers_the_lone_target_by_party_slot(monkeypatch):
    """Review 2026-12-02: PLR-n is the party slot. Without the roster, the
    lone target is numbered by ``target_slot``, not as PLR-1."""
    monkeypatch.setattr(resolver_mod.random, "randrange", lambda n: 5)
    victim = _placed_member(5, 5, hp=100)
    res = resolve_monster_ranged_attack(
        monster=CombatMonster(ORC, 0, 0),
        target_player=victim,
        ship_battle=True,
        target_slot=2,
    )
    assert res.message == "PLR-3-HIT!"


# --- monster hit roll (user rulings 2026-12-02) -------------------------------


def test_max_hp_byte_is_the_bcd_high_byte_read_as_binary():
    """GBC battle3.c:323-325, C64 offset $1C: ((max HP / 1000) << 4) +
    (max HP / 100) % 10. Equal to max HP / 100 under 1000, ahead above."""
    from py_exodus.combat.resolver import max_hp_byte

    assert [max_hp_byte(v) for v in (0, 150, 950, 1000, 1550, 9950)] == [
        0, 1, 9, 16, 21, 153]


def test_monster_hit_roll_is_one_to_ceiling(monkeypatch):
    """rand(ceiling) + 1, the top left out (C64 $46ED, GBC make_rnd): an orc
    (48 / 8 = 6) on a 1550-max-HP member, (6 + 21) | 1 = 27, hits 1..27."""
    from py_exodus.combat.resolver import lw_monster_damage_roll

    member = Character("Hero", "M", hp=1550, max_hp=1550)
    seen = set()
    for byte in range(256):
        monkeypatch.setattr(resolver_mod.random, "randint", lambda a, b, v=byte: v)
        seen.add(lw_monster_damage_roll(CombatMonster(ORC, 0, 0), member))
    assert seen == set(range(1, 28))
