"""Tests for the shared chest pipeline (gold, traps, direction targeting) and dungeon Get (G)."""
import random
import re

import pygame
import pytest

from py_exodus.constants import (
    ArmorType,
    Profession,
    Race,
    Status,
    Transport,
    WeaponType,
)
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyDeathException, PartyMember
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.world import chests
from py_exodus.world.chests import ChestNotFound, open_chest
from py_exodus.world.map import DungeonMap, DungeonTile


class ScriptedRNG:
    """Deterministic stand-in for the random-module calls chests.open_chest makes.

    Rolls are consumed in order by randrange(n); an empty script yields 0.
    """

    def __init__(self, rolls: list[int]) -> None:
        self.rolls: list[int] = list(rolls)

    def randrange(self, n: int) -> int:
        value = self.rolls.pop(0) if self.rolls else 0
        assert 0 <= value < n, f"scripted roll {value} out of range for randrange({n})"
        return value

    def random(self) -> float:
        return 0.5


def make_member(name: str, **kwargs) -> PartyMember:
    defaults = {"hp": 100, "max_hp": 100, "gold": 150}
    defaults.update(kwargs)
    return PartyMember(
        Character(name, "M", Race.HUMAN, Profession.FIGHTER, **defaults)
    )


def make_party(members: list[PartyMember], gold: int | None = None, food: int | None = None) -> Party:
    """Per-member model (Task 4): gold and food live on each member's own
    record — there is no party pool. The optional gold/food arguments are
    split evenly across the members' purses."""
    party = Party(members, transport=Transport.FOOT)
    n = len(party.members)
    if n and gold is not None:
        share, rem = divmod(gold, n)
        for i, m in enumerate(party.members):
            m.gold = share + (1 if i < rem else 0)
    if n and food is not None:
        share, rem = divmod(food, n)
        for i, m in enumerate(party.members):
            m.food = share + (1 if i < rem else 0)
    return party


# --- Step 1: pipeline gold behavior ---

def test_chest_gold_credits_member_not_party_pool(monkeypatch):
    """Chest gold goes to member.gold within 30-100; other members are untouched
    and the party total rises only by the chest amount (per-member model)."""
    member = make_member("Fighter", dexterity=15)
    other = make_member("Cleric", dexterity=15)
    party = make_party([member, other], gold=500)

    # No trap (roll 1), then gold roll 41 | $30 = 57, then
    # the item gate misses (200 > 63).
    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 200]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57"]
    assert member.gold == 250 + 57
    assert other.gold == 250
    assert party.gold == 500 + 57


def test_chest_gold_value_range_12_27_or_48_63(monkeypatch):
    """Over many seeded chests, credited gold is always 12-27 or 48-63 (the
    C64's rand(100) | $30, GBC menucmd.c:1156-1158) and member-only."""
    member = make_member("Fighter", dexterity=256)
    other = make_member("Cleric")
    party = make_party([member, other], gold=500)
    monkeypatch.setattr(chests, "random", random.Random(7))

    for _ in range(100):
        before = member.gold
        lines = open_chest(party, member, dungeon=False)
        delta = member.gold - before
        assert delta in set(range(12, 28)) | set(range(48, 64))
        gold_line = f"GOLD+{delta}"
        assert gold_line in lines
        assert lines.index(gold_line) == (2 if "TRAP EVADED!" in lines else 0)
        assert member.gold <= 9999
        assert other.gold == 250  # non-opening members are never credited


def test_chest_gold_caps_at_9999(monkeypatch):
    """A member's gold caps at 9999 on chest credit."""
    member = make_member("Fighter", gold=9990, dexterity=256)
    party = make_party([member], gold=9990)
    monkeypatch.setattr(chests, "random", random.Random(3))

    open_chest(party, member, dungeon=False)
    assert member.gold == 9999


# --- Step 1: pipeline trap behavior ---

def test_high_dex_always_evades_traps(monkeypatch):
    """C64 $7425: a byte roll is always under a 256+ factor: never sprung."""
    member = make_member("Fighter", dexterity=256)
    party = make_party([member])
    monkeypatch.setattr(chests, "random", random.Random(2024))

    before_gold = member.gold
    for _ in range(60):
        open_chest(party, member, dungeon=False)
        assert member.hp == 100
        assert member.status == Status.GOOD
    assert member.gold > before_gold


def test_acid_trap_damages_opener(monkeypatch):
    """A failed evade on the Acid trap hurts that member rand & $37 read as
    BCD (C64 $5B5B-$5B60): roll $21 takes 21."""
    member = make_member("Fighter")  # dex 15, no marks
    other = make_member("Cleric")
    party = make_party([member, other])

    # Trap present, acid (0 & 0), evade roll 99 (fails for dex 15), damage
    # roll $21, gold 41, then the item gate misses
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 0, 0, 99, 0x21, 41, 200]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["ACID TRAP!", "GOLD+57"]
    assert member.hp == 100 - 21
    assert member.status == Status.GOOD
    assert other.hp == 100  # acid hits only the opening member


def test_apply_fire_lava_exact_zero_hp_is_dead(monkeypatch):
    """Item 45: _apply_fire_lava routes through apply_damage, so exact 0 HP
    is dead (LairWare HPSubtract `hp < 1`, UltimaMain.c:3254; user ruling Q18)."""
    member = make_member("Fighter", hp=21, max_hp=100)
    make_party([member])
    # $21 & $37 == $21: 21 in BCD, exact damage
    monkeypatch.setattr(chests, "random", ScriptedRNG([0x21]))

    chests._apply_fire_lava(member)

    assert member.hp == 0
    assert member.status == Status.DEAD
    assert member.is_dead()


def test_apply_fire_lava_below_zero_kills_without_raising_out_of_open_chest(monkeypatch):
    """Item 45: lethal _apply_fire_lava kills via apply_damage while catching PartyDeathException
    so open_chest still yields its Acid Trap log before screen check_party_death."""
    member = make_member("Fighter", hp=20, max_hp=100)
    party = make_party([member])
    # Trap present, Acid (0), evade fails, damage 21 > 20 HP, gold 41, gate misses
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 0, 0, 99, 0x21, 41, 200]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["ACID TRAP!", "GOLD+57"]
    assert member.hp == 0
    assert member.status == Status.DEAD
    assert member.is_dead()


def test_acid_trap_ignores_mark_of_fire(monkeypatch):
    """LW's acid trap is a plain HPSubtract (UltimaMain.c:1637-1646): the Mark
    of Fire does not shield the opener."""
    member = make_member("Fighter", dexterity=0, marks=[0, 1, 0, 0])
    party = make_party([make_member("Cleric"), member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 0, 0, 99, 0x21, 41, 200]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["ACID TRAP!", "GOLD+57"]
    assert member.hp == 100 - 21
    assert member.gold == 150 + 57


def test_gas_trap_poisons_whole_party(monkeypatch):
    """USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): the Gas trap poisons
    every living member with no damage (GBC menucmd.c:1077-1147; LW
    UltimaMain.c:1718-1734 case 3 — every living member status 'P')."""
    member = make_member("Fighter")
    other = make_member("Cleric")
    already = make_member("Druid")
    dead = make_member("Wizard")
    party = make_party([member, other, already, dead])

    # Trap, gas, evade fails; no damage rolls, then gold, then the item gate
    # misses
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 3, 3, 99, 41, 200]))
    already.status = Status.POISONED
    dead.status = Status.DEAD

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GAS TRAP!", "GOLD+57"]
    assert member.status == Status.POISONED
    assert other.status == Status.POISONED
    assert already.status == Status.POISONED
    assert all(m.hp == 100 for m in party.members)  # no fire/lava damage
    assert dead.status == Status.DEAD  # dead members are untouched


def test_gas_trap_hits_living_members_only(monkeypatch):
    """A Gas trap never resurrects a dead member or writes over its status."""
    member = make_member("Fighter")
    dead = make_member("Wizard")
    party = make_party([member, dead])

    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 3, 3, 99, 41, 200]))
    dead.status = Status.DEAD
    dead.hp = 0

    open_chest(party, member, dungeon=False)

    assert dead.status == Status.DEAD
    assert dead.hp == 0
    assert member.status == Status.POISONED


def test_poison_trap_poisons_opener(monkeypatch):
    """A poison trap sets the POISONED status on the opening member without damaging them."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 1, 1, 99, 41, 200]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["POISON TRAP!", "GOLD+57"]
    assert member.status == Status.POISONED
    assert member.hp == 100


def test_chest_trap_lw_typing_distribution_56_19_19_6(monkeypatch):
    """Item 28: LW UltimaMain.c:1628 uses (RandNum(0,255) & RandNum(0,255)) & 0x03,
    yielding 9/16 Acid (0), 3/16 Poison (1), 3/16 Bomb (2), 1/16 Gas (3)."""
    from collections import Counter

    counts: Counter[str] = Counter()
    for a in range(4):
        for b in range(4):
            member = make_member("Fighter", dexterity=0, marks=[0, 1, 0, 0], max_hp=1000, hp=1000)
            party = make_party([member])
            monkeypatch.setattr(chests, "random", ScriptedRNG([0, a, b, 99, 0]))
            lines, _ = chests._chest_trap(party, member)
            assert len(lines) == 1
            counts[lines[0]] += 1

    assert counts == {
        "ACID TRAP!": 9,
        "POISON TRAP!": 3,
        "BOMB TRAP!": 3,
        "GAS TRAP!": 1,
    }


# --- Step: chest Bomb trap (C64 $5B91-$5BD9) ---

BCD_77 = sorted(10 * hi + lo for hi in range(8) for lo in range(8))


def test_bomb_trap_damages_whole_party_living_only(monkeypatch):
    """The Bomb trap hits every living member through apply_damage with the
    C64 formula (rand & $77 read as BCD) + (($23 + 1) << 3) read as BCD;
    dead members stay untouched, and $5BA6 jumps past the booty: NO gold or
    item drops, even when nobody dies."""
    member = make_member("Fighter")
    other = make_member("Cleric")
    dead = make_member("Wizard")
    dead.status = Status.DEAD
    dead.hp = 0
    party = make_party([member, other, dead])
    party.dungeon_level = 2  # dungeon level 3: $18, BCD 18
    member_gold, other_gold = member.gold, other.gold

    # Trap present, Bomb, evade fails; member roll $33 (33), other roll 0.
    # The script ends there: no gold or drop rolls exist.
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 2, 2, 99, 0x33, 0]))

    lines = open_chest(party, member, dungeon=True)

    assert lines == ["BOMB TRAP!"]
    assert member.hp == 100 - (33 + 18)
    assert other.hp == 100 - 18
    assert dead.status == Status.DEAD
    assert dead.hp == 0  # never resurrected, never damaged
    assert member.status == Status.GOOD
    assert member.gold == member_gold and other_gold == other.gold  # no booty


def test_bomb_trap_leaves_a_member_in_ashes_in_ashes(monkeypatch):
    """A bomb's damage on a member in ashes (0 HP) would make it DEAD, a
    cheaper state to restore: only Good or Poisoned members are hit."""
    member = make_member("Fighter")
    ashes = make_member("Wizard")
    ashes.status = Status.ASH
    ashes.hp = 0
    party = make_party([member, ashes])
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 2, 2, 99, 0x33]))

    assert open_chest(party, member, dungeon=False) == ["BOMB TRAP!"]
    assert ashes.status == Status.ASH and ashes.hp == 0


def test_bomb_damage_is_bcd_over_every_roll():
    """Every byte roll on the surface: rand & $77 as BCD (0-7, 10-17 ..
    70-77, 64 values) plus $08; each value comes from exactly 4 bytes."""
    from collections import Counter

    class Fixed:
        def __init__(self, v):
            self.v = v

        def randint(self, a, b):
            return self.v

    seen = Counter(chests.c64_bomb_damage(0, Fixed(v)) for v in range(256))
    assert sorted(seen) == [v + 8 for v in BCD_77]
    assert set(seen.values()) == {4}
    assert max(seen) == 85


def test_bomb_level_term_follows_the_c64_bytes():
    """($23 + 1) << 3 is $08 $10 $18 $20 $28 $30 $38 $40 for levels 0-7,
    taken as BCD: 8, 10, 18, 20, 28, 30, 38, 40."""

    class Zero:
        def randint(self, a, b):
            return 0

    terms = [chests.c64_bomb_damage(level, Zero()) for level in range(8)]
    assert terms == [8, 10, 18, 20, 28, 30, 38, 40]


def test_bomb_trap_dungeon_band_includes_level_term(monkeypatch):
    """At dungeon_level 7 ($40, BCD 40) the band is 40-117."""
    member = make_member("Fighter", dexterity=0, max_hp=1000)
    other = make_member("Cleric", dexterity=0, max_hp=1000)
    party = make_party([member, other])
    party.dungeon_level = 7

    for roll in range(256):
        member.hp = 1000
        other.hp = 1000
        monkeypatch.setattr(chests, "random", ScriptedRNG([0, 2, 2, 99, roll, 0x77]))
        open_chest(party, member, dungeon=True)
        expected = 10 * ((roll & 0x70) >> 4) + (roll & 0x07)
        assert member.hp == 1000 - (expected + 40)
        assert other.hp == 1000 - 117


def test_bomb_trap_wipes_through_apply_damage(monkeypatch):
    """A Bomb big enough to kill the whole party goes through the
    apply_damage chokepoint, and BOMB TRAP! still reaches the log (1.0.1:
    the wipe used to leave open_chest as an exception, the line lost); the
    screen's death check ends the game."""
    member = make_member("Fighter", hp=10)
    party = make_party([member])

    # Blast at level 0: $77 (77) + 8 = 85 > 10 hp.
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 2, 2, 99, 0x77]))

    assert open_chest(party, member, dungeon=False) == ["BOMB TRAP!"]

    assert member.status == Status.DEAD
    assert member.hp == 0


def test_bomb_trap_single_death_does_not_raise(monkeypatch):
    """One member dying to the Bomb in a larger party does not raise: the
    party is not wiped. The survivors get NO gold or item drops either."""
    member = make_member("Fighter", hp=10)
    other = make_member("Cleric")
    party = make_party([member, other])

    # member roll $77 -> 77 + 8 = 85 > 10: dead; other roll 0 -> 8: alive.
    monkeypatch.setattr(chests, "random", ScriptedRNG([0, 2, 2, 99, 0x77, 0]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["BOMB TRAP!"]
    assert member.status == Status.DEAD
    assert other.status == Status.GOOD
    assert other.hp == 92


def test_acid_damage_is_the_32_bcd_values():
    """Every byte roll: rand & $37 read as BCD is exactly 0-7, 10-17,
    20-27, 30-37 (32 values, 8 bytes each, mean 18.5)."""
    from collections import Counter

    seen = Counter()
    for roll in range(256):
        member = make_member("Fighter", hp=100, max_hp=100)
        make_party([member])
        import py_exodus.world.chests as mod

        saved = mod.random
        mod.random = ScriptedRNG([roll])
        try:
            chests._apply_fire_lava(member)
        finally:
            mod.random = saved
        seen[100 - member.hp] += 1
    assert sorted(seen) == [10 * hi + lo for hi in range(4) for lo in range(8)]
    assert set(seen.values()) == {8}
    assert sum(k * v for k, v in seen.items()) / 256 == 18.5


def test_evaded_trap_names_the_trap_first(monkeypatch):
    """C64 $5B23 -> $5C19: the type is rolled and its name printed before
    the evade check; a dodge then prints TRAP EVADED! and pays the booty,
    a dodged Bomb included."""
    for kind, name in enumerate(("ACID TRAP!", "POISON TRAP!", "BOMB TRAP!", "GAS TRAP!")):
        member = make_member("Fighter", dexterity=50)
        party = make_party([member])
        # Trap, type (kind & kind), evade roll 10 < 50, gold 41, gate misses
        monkeypatch.setattr(chests, "random", ScriptedRNG([0, kind, kind, 10, 41, 200]))
        lines = open_chest(party, member, dungeon=False)
        assert lines == [name, "TRAP EVADED!", "GOLD+57"]
        assert member.hp == 100 and member.status == Status.GOOD


def test_disarmed_chest_yields_gold_and_no_trap_roll(monkeypatch):
    """A disarmed (APPAR_UNEM) chest credits gold without rolling for traps."""
    member = make_member("Fighter", dexterity=0)
    party = make_party([make_member("Cleric"), member])

    # Only the gold rolls plus the drop rolls exist in the script: the trap
    # roll never happens (both drop rolls miss — 4, 4).
    rng = ScriptedRNG([41, 200])
    monkeypatch.setattr(chests, "random", rng)

    lines = open_chest(party, member, dungeon=False, disarmed=True)

    assert lines == ["GOLD+57"]
    assert rng.rolls == []  # script fully consumed: no trap roll ever ran
    assert member.hp == 100
    assert member.status == Status.GOOD
    assert member.gold == 150 + 57


# --- Step 1: ChestNotFound ("NOT HERE!") ---


def test_take_chest_object_raises_when_no_chest():
    """The G scan has no adjacency — only the exact tile matches."""
    party = make_party([make_member("Fighter")], gold=0)
    with pytest.raises(ChestNotFound):
        chests.take_chest_object(party, 10, 10)

    party.dynamic_objects.append({"tile": "horse", "x": 10, "y": 10})
    party.dynamic_objects.append({"tile": "chest", "x": 10, "y": 10})
    obj = chests.take_chest_object(party, 10, 10)
    assert obj["tile"] == "chest"
    assert party.dynamic_objects == [{"tile": "horse", "x": 10, "y": 10}]


def test_take_chest_object_checks_only_party_tile():
    party = make_party([make_member("Fighter")], gold=0)
    party.dynamic_objects.append({"tile": "chest", "x": 10, "y": 11})
    with pytest.raises(ChestNotFound):
        chests.take_chest_object(party, 10, 10)
    assert party.dynamic_objects == [{"tile": "chest", "x": 10, "y": 11}]


# --- Step 1: dungeon Get (G) checks the party's own tile + crash fix ---

def make_dungeon_screen(party: Party) -> DungeonScreen:
    """An 8x8 interior dungeon with wall borders, party standing at (2,2)."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [
                DungeonTile.WALL
                if x == 0 or x == 7 or y == 0 or y == 7
                else DungeonTile.NOTHING
                for x in range(8)
            ]
            for y in range(8)
        ]
        for z in range(8)
    ]
    screen = DungeonScreen(
        party=party, dungeon_map=dmap, start_x=2, start_y=2, start_z=0
    )
    # The turn G takes rolls the game's encounter (unseeded here); a fight
    # puts a chest on the party's tile (LairWare dungeonmech), two rolls in
    # 256: these tests look at G alone.
    screen.state.random_encounters_enabled = False
    return screen


def press_and_answer(screen: DungeonScreen, answers: list[str]) -> None:
    """Press G, answer each successive prompt with the given single characters."""
    screen.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g))
    for answer in answers:
        assert screen.text_log.is_waiting_for_input
        screen.text_log.handle_char(answer)


def test_dungeon_get_opens_chest_on_party_tile(monkeypatch):
    """Dungeon G prompts for the member and opens the chest on the party's own tile."""
    member = make_member("Fighter", dexterity=256)
    party = make_party([member, make_member("Cleric")])
    screen = make_dungeon_screen(party)
    # Chest under the party's feet
    screen.dungeon_map.set_tile(2, 2, 0, DungeonTile.CHEST)
    moves_before = party.moves

    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 200]))

    press_and_answer(screen, ["1"])

    assert not screen.text_log.is_waiting_for_input
    assert screen.dungeon_map.get_tile(2, 2, 0) == DungeonTile.NOTHING
    assert member.gold == 150 + 57
    assert party.gold == member.gold + 150  # per-member total: the opener's purse plus the untouched Cleric
    assert any("GOLD+57" in msg for msg in screen.text_log.history)
    # G consumes two turns (the G press itself and the member selection),
    # but the move counter does not tick in dungeons.
    assert party.moves == moves_before


def test_dungeon_get_chest_not_here_consumes_turn(monkeypatch):
    """G on a chestless tile completes the prompt, logs 'NOT HERE!', consumes a turn."""
    member = make_member("Fighter", dexterity=256)
    party = make_party([member])
    screen = make_dungeon_screen(party)
    moves_before = party.moves

    press_and_answer(screen, ["1"])

    assert not screen.text_log.is_waiting_for_input
    assert any("NOT HERE!" in msg for msg in screen.text_log.history)
    # Turn consumed (press + selection) without a moves increment.
    assert party.moves == moves_before


def test_dungeon_get_checks_only_party_tile(monkeypatch):
    """Only the party's own tile is checked: an adjacent chest is 'NOT HERE!'."""
    member = make_member("Fighter", dexterity=256)
    party = make_party([member])
    screen = make_dungeon_screen(party)
    screen.dungeon_map.set_tile(2, 1, 0, DungeonTile.CHEST)  # north of the party

    press_and_answer(screen, ["1"])

    assert any("NOT HERE!" in msg for msg in screen.text_log.history)
    assert screen.dungeon_map.get_tile(2, 1, 0) == DungeonTile.CHEST


# --- Step: chest item drops (LW GetChestBooty, UltimaMain.c:1736-1760) ---
#
# After gold: ~25% weapon find (index 1-7 -> DAGGER..SWORD_2H via
# list(WeaponType)), else an independent ~25% armor find (index 1-3 ->
# CLOTH..CHAIN). A capped (9) weapon stack falls straight to the armor side
# per the steal/dig stack conventions (special_commands); a granted weapon
# ends the loot there (LW's weapon-side return). Drops run on every open,
# including the disarmed (APPAR_UNEM) path — LW's trap branches all fall
# through to the same GetChestBooty rolls.


def test_weapon_drop_line_and_stack(monkeypatch):
    """Gate open (<= 63), weapon roll 0x7F, mask roll 4 -> (4 & 0x7F) & 7 = 4
    (AXE): +1 to the stack and the line logged."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 0, 0x7F, 4, 0]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57", "AND A AXE"]
    assert lines.item_lines == ["AND A AXE"]
    assert member.weapons[WeaponType.AXE] == 1
    assert all(c == 0 for c in member.armors.values())
    assert member.gold == 150 + 57


def test_armor_drop_after_weapon_roll_misses(monkeypatch):
    """Weapon roll >= 128: the armour roll follows (0x7F, mask 3 -> CHAIN)."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 0, 200, 0x7F, 3]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57", "AND CHAIN"]
    assert member.armors[ArmorType.CHAIN] == 1
    assert all(c == 0 for c in member.weapons.values())


def test_weapon_hit_skips_the_armor_side(monkeypatch):
    """A granted weapon ends the loot rolls (LW weapon-side return)."""
    member = make_member("Fighter")
    party = make_party([member])

    rng = ScriptedRNG([1, 41, 0, 0x7F, 6, 0, 0])
    monkeypatch.setattr(chests, "random", rng)

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57", "AND A SWORD"]
    assert all(c == 0 for c in member.armors.values())
    assert rng.rolls == [0, 0]


def test_zero_weapon_roll_falls_to_armor_side(monkeypatch):
    """A masked weapon roll of 0 grants no weapon; the armour roll follows."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 0, 0x7F, 8, 0x7F, 1]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57", "AND CLOTH"]
    assert member.armors[ArmorType.CLOTH] == 1


def test_closed_gate_grants_nothing(monkeypatch):
    """Gate roll > 63: gold only."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([1, 41, 64]))

    lines = open_chest(party, member, dungeon=False)

    assert lines == ["GOLD+57"]


def test_disarmed_chest_yields_item_drops_too(monkeypatch):
    """The APPAR_UNEM path opens the same booty rolls: gold + item, no trap."""
    member = make_member("Fighter")
    party = make_party([member])

    monkeypatch.setattr(chests, "random", ScriptedRNG([41, 0, 0x7F, 2]))

    lines = open_chest(party, member, dungeon=False, disarmed=True)

    assert lines == ["GOLD+57", "AND A MACE"]
    assert not any("Trap" in line for line in lines)
    assert member.weapons[WeaponType.MACE] == 1


def test_seeded_drop_trials_lairware_shares_and_gold_band(monkeypatch):
    """Seeded trials: gold 12-27 or 48-63 per open; LW's masked rolls give a weapon
    about 7% of the time (1/4 * 1/2 * 37/64) and armour about 4%."""
    monkeypatch.setattr(chests, "random", random.Random(11))

    from py_exodus.c64_text import armour_name, weapon_name

    weapon_names = {weapon_name(w) for w in list(WeaponType)[1:8]}
    armor_names = {armour_name(a) for a in list(ArmorType)[1:4]}
    weapon_drops = armor_drops = 0
    for _ in range(2000):
        member = make_member("Fighter", dexterity=256, gold=100)
        party = make_party([member])
        before = member.gold
        lines = open_chest(party, member, dungeon=False)
        delta = member.gold - before
        assert delta in set(range(12, 28)) | set(range(48, 64))
        assert f"GOLD+{delta}" in lines
        for line in lines:
            if line.startswith("AND "):
                name = line[len("AND A "):] if line.startswith("AND A ") else line[len("AND "):]
                assert name in weapon_names | armor_names
                if name in weapon_names:
                    weapon_drops += 1
                else:
                    armor_drops += 1

    assert 90 <= weapon_drops <= 200, weapon_drops
    assert 40 <= armor_drops <= 120, armor_drops


def test_trap_dodge_follows_the_c64_evade(monkeypatch):
    """C64 $7425 (user ruling 2026-12-02): a dodge needs a byte roll under
    DEX, + $80 + carry (129) for a Thief, + $40 + carry (65) for a
    Barbarian, Illusionist, Ranger or Alchemist (the Alchemist's bonus is
    LairWare's, the NES's and the GBC's). A 25-DEX Thief dodges a 153 roll
    that a 25-DEX Fighter does not; a 25 roll beats no 25-DEX Fighter."""
    from py_exodus.world import chests

    thief = Character("T", "M", profession=Profession.THIEF, dexterity=25)
    fighter = Character("F", "M", profession=Profession.FIGHTER, dexterity=25)
    assert chests.disarm_factor(thief) == 154
    assert chests.disarm_factor(fighter) == 25
    for prof in (Profession.BARBARIAN, Profession.ILLUSIONIST, Profession.RANGER,
                 Profession.ALCHEMIST):
        assert chests.disarm_factor(Character("B", "M", profession=prof, dexterity=25)) == 90
    monkeypatch.setattr(chests.random, "randrange", lambda n: 153)
    assert not chests.steal_disarm_fails(thief)
    assert chests.steal_disarm_fails(fighter)
    monkeypatch.setattr(chests.random, "randrange", lambda n: 25)
    assert chests.steal_disarm_fails(fighter)
    monkeypatch.setattr(chests.random, "randrange", lambda n: 24)
    assert not chests.steal_disarm_fails(fighter)
    agile = Character("F", "M", profession=Profession.FIGHTER, dexterity=74)
    monkeypatch.setattr(chests.random, "randrange", lambda n: 200)
    assert chests.steal_disarm_fails(agile)  # no DEX is trap-proof any more


def test_chest_gold_over_every_byte():
    """Every byte roll: (byte mod 100) | $30, less 100 when over 100 (the
    C64's $7037 BCD drop; GBC menucmd.c:1156-1158, dungfun2.c:651-652):
    exactly 12-27 and 48-63."""
    from collections import Counter

    seen = Counter()
    for byte in range(256):
        member = make_member("Fighter", gold=0)
        lines = chests.ChestOpenResult()
        saved = chests.random
        chests.random = ScriptedRNG([byte, 255])
        try:
            seen[chests.chest_booty(member, lines)] += 1
        finally:
            chests.random = saved
    assert set(seen) == set(range(12, 28)) | set(range(48, 64))
    assert sum(seen.values()) == 256
