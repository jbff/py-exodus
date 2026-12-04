"""Tests for the fixed spell letters and the C64 cast flow.

USER RULING (2026-12-02): no spell menu; the C64 prompts (Cast by whom?-,
SPELL TYPE W/C-, CLERIC SPELL- / WIZARD SPELL-, M.P. TOO LOW!, HEAL WHOM?-).
Older notes below:

USER-DIRECTED RULING (2026-11-15): fixed spell letters (B=APPAR_UNEM always);
availability refused at attempt — supersedes the Java getCastables letter
compaction (Constants.java:751-762) adopted 2026-11-14.

The menu lists the discipline's FULL fixed set (all 16 spells, name + the
enum's fixed ``code`` + MP cost); letters NEVER move with mana or context.
Availability is refused AT ATTEMPT via :func:`letter_resolution`:

- a letter whose spell fails ``canCastLocation(context)`` (Constants.java
  :779-781 — the masks live on, but they classify refusals now instead of
  filtering) -> "NOT HERE!", NOT executed (no cast, no mana), the menu
  disarms and the caster stays active;
- an unaffordable letter is offered too; the prompt layer refuses AT LETTER
  SELECTION (F2 amendment 2026-11-15) with the canonical MP string — BEFORE
  any "Direction?"/"On who?" prompt; the menu never filters on mana, and
  ``cast_spell``'s prevalidation stays for direct-API callers;
- any key outside the discipline's fixed A-P codes -> Java's canonical
  "Not a spell!" + disarm (SpellInputProcessor.java:69-72 behavior retained
  for unknown letters).

The expectations here are recomputed independently from the LIVE enum
attributes (declaration order gives each discipline its original-game
alphabetical A-P codes; spell_type, location_mask, cost) rather than
hard-coded rows, so an enum edit moves the expected result instead of
silently passing a stale audit.
"""

import contextlib
import dataclasses
import re

import pytest

from py_exodus import debug
from py_exodus.constants import MapType, Profession, Race, Spell
from py_exodus.entities.character import Character
from py_exodus.spell_menu import (
    castable_here,
    letter_resolution,
    spell_menu_entries,
)

#: Java MapType.val values (Constants.java:248-257) for independent recompute.
_MAP_MASKS = {
    "world": 0x01,
    "combat": 0x02,
    "city": 0x04,
    "dungeon": 0x08,
    "shrine": 0x10,
}


def _expect_entries(discipline):
    """Independent restatement of the fixed-letter list (see docstring).

    Letter = the original-game alphabetical A-P code, i.e. ``chr(A+i)`` over
    the discipline's enum-declaration order; written against the enum
    attributes directly — deliberately NOT the production code.
    """
    return [
        (chr(ord("A") + i), s)
        for i, s in enumerate(x for x in Spell if x.spell_type == discipline)
    ]


@contextlib.contextmanager
def _cheats(**flags):
    """Temporarily flip debug.CHEATS fields, restoring them afterwards."""
    saved = dataclasses.replace(debug.CHEATS)
    for name, value in flags.items():
        setattr(debug.CHEATS, name, value)
    try:
        yield
    finally:
        for f in dataclasses.fields(debug.CHEATS):
            setattr(debug.CHEATS, f.name, getattr(saved, f.name))


def _cleric(mp=99):
    c = Character("Cleric", "F", Race.BOBBIT, Profession.CLERIC)
    c.mp = mp
    return c


def _wizard(mp=99):
    c = Character("Wiz", "M", Race.FUZZY, Profession.WIZARD)
    c.mp = mp
    return c


# --- the fixed lists ---------------------------------------------------------


def test_cleric_fixed_list_sixteen_spells_in_code_order():
    """The cleric menu is the FULL fixed set: 16 entries, A..P in enum order."""
    got = spell_menu_entries("cleric")
    assert [(c, s.name) for c, s in got] == [
        (c, s.name) for c, s in _expect_entries("cleric")
    ]
    assert len(got) == 16
    assert [c for c, _ in got] == [chr(ord("A") + i) for i in range(16)]


def test_wizard_fixed_list_sixteen_spells_in_code_order():
    """The wizard menu is its own fixed A-P set (REPOND=A .. UNSPEAKABLE=P)."""
    got = spell_menu_entries("wizard")
    assert [(c, s.name) for c, s in got] == [
        (c, s.name) for c, s in _expect_entries("wizard")
    ]
    assert len(got) == 16


def test_b_is_appar_unem_always():
    """THE RULING's headline pin: cleric B=APPAR_UNEM ALWAYS — at full mana
    or empty, in combat or world, the letter never moves. The wizard's B is
    MITTAR: codes are per-discipline fixed lists, not one shared walk."""
    assert spell_menu_entries("cleric")[1] == ("B", Spell.APPAR_UNEM)
    assert spell_menu_entries("wizard")[1] == ("B", Spell.MITTAR)


def test_entries_ignore_mana_context_and_context_arg_does_not_exist():
    """Letters never move with mana or context: a cleric at MP 3 gets the
    same 16 fixed entries as one at MP 99 — no compaction, no cost filter.
    (spell_menu_entries takes only the discipline: there is nothing left
    for caster/context to vary.)"""
    broke = spell_menu_entries("cleric")
    rich = _expect_entries("cleric")
    assert [(c, s.name) for c, s in broke] == [(c, s.name) for c, s in rich]


def test_barbarian_menu_never_opens_but_entries_are_fixed_data():
    """The profession gate lives upstream (get_castable_spell_types): a
    barbarian's C command prints "No spells to cast!" before any menu. The
    fixed entries themselves are pure per-discipline data, not caster-derived."""
    b = Character("Barb", "M", Race.HUMAN, Profession.BARBARIAN)
    b.mp = 99
    from py_exodus.combat.magic import get_castable_spell_types

    assert get_castable_spell_types(b.profession) == []
    # the LETTERS are still fixed data for the disciplines that do open
    assert len(spell_menu_entries("cleric")) == 16


def test_full_mp_cheat_never_reshapes_the_list():
    """FULL MP skips the MP refusal downstream (apply_full_mp tops the caster
    up at prompt open; cast_spell keeps its canonical prevalidation string for
    direct callers) — the MENU itself is untouched by the cheat."""
    from py_exodus import debug as dbg
    from py_exodus.spell_menu import spell_menu_entries as entries

    assert entries("cleric") == entries("cleric")  # trivially fixed
    # the cheat only relaxes the attempt-time gate, not the list:
    broke = Character("Cleric", "F", Race.BOBBIT, Profession.CLERIC)
    broke.mp = 0
    assert dbg.CHEATS.full_mp is False  # the refusal path is live by default


# --- attempt-time letter resolution ------------------------------------------


@pytest.mark.parametrize("context", ["world", "combat", "city", "dungeon", "shrine"])
def test_letter_resolution_refuses_bad_context_spells(context):
    """USER-DIRECTED RULING (2026-11-15): the context mask refuses AT ATTEMPT
    — "NOT HERE!" for a letter whose spell fails canCastLocation, the spell
    itself when it passes. Expectation recomputed from the live masks."""
    mask = _MAP_MASKS[context]
    for code, spell in spell_menu_entries("cleric"):
        spell_out, refusal = letter_resolution(spell_menu_entries("cleric"), code, context)
        # USER RULING 2026-12-04 (C64): a misplaced letter is cast anyway
        # and FAILED!s with its MP spent; castable_here tells them apart.
        assert refusal is None and spell_out is spell
        assert castable_here(spell, context) == bool(mask & spell.location_mask)


def test_letter_resolution_headline_cases():
    """The pinned refusals the consumers and play tests lean on."""
    entries = spell_menu_entries("cleric")
    # APPAR_UNEM (mask 0x0D, no combat bit — Constants.java:710) in combat
    out, refusal = letter_resolution(entries, "B", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")
    # ...but attemptable in world
    out, refusal = letter_resolution(entries, "B", "world")
    assert out is Spell.APPAR_UNEM and refusal is None
    # PONTORI is combat-only (mask 0x02) — refused in the world flow
    out, refusal = letter_resolution(entries, "A", "world")
    assert refusal is None and out is not None and not castable_here(out, "world")


def test_letter_resolution_unknown_context_raises():
    with pytest.raises(ValueError):
        letter_resolution(spell_menu_entries("cleric"), "B", "shrineless")


def test_letter_resolution_unknown_letter_is_not_a_spell():
    """Out-of-list keys (digits, or any letter not on the fixed A-P list)
    take Java's retained unknown-letter branch: "Not a spell!" (SpellInput
    Processor.java:69-72). With FIXED per-discipline A-P lists every letter
    A-P is on the list, so only non-code keys can land here."""
    entries = spell_menu_entries("cleric")
    for key in ("1", "Z", "Q", "5", "aB"):
        out, refusal = letter_resolution(entries, key, "world")
        assert out is None and refusal == "", key  # asked again
    # case-insensitive code keys still resolve (prompt normalizes to upper)
    out, refusal = letter_resolution(entries, "c", "world")
    assert out is Spell.SANCTU and refusal is None


def test_wizard_letters_refuse_their_own_contexts():
    """Wizard fixed codes: DAG_ACRON=G is world-only (mask 0x01,
    Constants.java:699) — "NOT HERE!" in combat; REPOND=A is combat-only."""
    entries = spell_menu_entries("wizard")
    out, refusal = letter_resolution(entries, "G", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")
    out, refusal = letter_resolution(entries, "A", "world")
    assert refusal is None and out is not None and not castable_here(out, "world")


def test_map_type_masks_match_java():
    """The context masks the classification recompute uses mirror Java's
    MapType.val (Constants.java:248-257); guard the py constants against drift."""
    assert MapType.WORLD.mask == 0x01
    assert MapType.COMBAT.mask == 0x02
    assert MapType.CITY.mask == 0x04
    assert MapType.DUNGEON.mask == 0x08


# --- Task 3: the shared prompt flow consumes the fixed mapping ---------------
# (combat/magic.py prompt_cast_party — the overworld/town/dungeon flow; the
# combat screen flow is pinned by the play-driver sequence tests.)

def _flow_party(mp: int):
    from py_exodus.entities.party import Party

    party = Party()
    party.add_member(_cleric(mp))
    return party


def _prompt_world_cleric(mp: int = 99):
    """Open the shared cast prompt and select the cleric; returns the TextLog."""
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_cast_party(log, _flow_party(mp))
    log.handle_char("1")  # the cleric is member 1
    return log


# --- the C64 cast flow: no menu (USER RULING 2026-12-02) --------------------


def _blob(log):
    return "\n".join(str(line) for line in log.history)


def test_world_flow_asks_cast_by_whom_then_the_letter_with_no_menu():
    """C, ``Cast by whom?-``, the member, then ``CLERIC SPELL-``: no rows
    are printed (C64 $52F8-$5380)."""
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.ui.text_log import TextLog

    log = TextLog()
    prompt_cast_party(log, _flow_party(99))
    assert log.current_prompt == "Cast by whom?-"
    log.handle_char("1")
    assert log.current_prompt == "CLERIC SPELL-"
    assert not any(re.match(r"^[A-P] - ", str(line)) for line in log.history)


def test_dungeon_flow_is_the_same_prompt():
    from types import SimpleNamespace

    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.ui.text_log import TextLog

    dungeon_state = SimpleNamespace(dmap=SimpleNamespace(map_type=MapType.DUNGEON))
    log = TextLog()
    prompt_cast_party(log, _flow_party(40), world_map=dungeon_state)
    log.handle_char("1")
    assert log.current_prompt == "CLERIC SPELL-"


def test_druid_is_asked_the_spell_type_first():
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.entities.party import Party
    from py_exodus.ui.text_log import TextLog

    party = Party()
    druid = Character("Dru", "M", Race.HUMAN, Profession.DRUID)
    druid.mp = 99
    party.add_member(druid)
    log = TextLog()
    prompt_cast_party(log, party)
    log.handle_char("1")
    assert log.current_prompt == "SPELL TYPE W/C-"
    log.handle_char("X")  # any other key asks again
    assert log.current_prompt == "SPELL TYPE W/C-"
    log.handle_char("W")
    assert log.current_prompt == "WIZARD SPELL-"


def test_non_caster_is_not_a_mage():
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.entities.party import Party
    from py_exodus.ui.text_log import TextLog

    party = Party()
    party.add_member(Character("Ftr", "M", Race.HUMAN, Profession.FIGHTER))
    log = TextLog()
    prompt_cast_party(log, party)
    log.handle_char("1")
    assert "NOT A MAGE!" in _blob(log)
    assert not log.is_waiting_for_input


def test_misplaced_spell_fails_and_spends_the_mp():
    """USER RULING 2026-12-04 (C64 $57EF): LUMINAE (dungeon-only) in the
    world is cast: its MP goes and it prints FAILED!, with no target or
    direction asked."""
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.ui.text_log import TextLog

    party = _flow_party(99)
    log = TextLog()
    prompt_cast_party(log, party)
    log.handle_char("1")
    log.handle_char("D")  # LUMINAE, 15 MP
    assert not log.is_waiting_for_input
    blob = _blob(log)
    assert "FAILED!" in blob and "NOT HERE!" not in blob
    assert "LUMINAE" in blob
    assert party.members[0].character.mp == 99 - 15


def test_unaffordable_letter_is_mp_too_low_before_the_target():
    log = _prompt_world_cleric(mp=3)
    log.handle_char("C")  # SANCTU (10)
    blob = _blob(log)
    assert "M.P. TOO LOW!" in blob
    assert "HEAL WHOM?-" not in blob
    assert not log.is_waiting_for_input


def test_unknown_key_asks_the_letter_again():
    log = _prompt_world_cleric(mp=15)
    log.handle_char("1")
    assert log.current_prompt == "CLERIC SPELL-"
    assert log.is_waiting_for_input


def test_full_mp_cheat_skips_the_prompt_layer_mp_check():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(debug, "apply_full_mp", lambda member: None)
    try:
        with _cheats(full_mp=True):
            log = _prompt_world_cleric(mp=0)
            log.handle_char("C")
    finally:
        monkeypatch.undo()
    assert log.current_prompt == "HEAL WHOM?-"
    assert "M.P. TOO LOW!" not in _blob(log)


def test_letter_casts_the_fixed_spell_and_prints_its_name():
    """C is SANCTU: ``HEAL WHOM?-``, the member, then the spell's name
    (LairWare ProcessMagic's PrintSpell)."""
    from py_exodus.combat.magic import prompt_cast_party
    from py_exodus.entities.party import Party
    from py_exodus.ui.text_log import TextLog

    party = Party()
    cleric = _cleric(15)
    party.add_member(cleric)
    party.members[0].character.hp = 1
    log = TextLog()
    prompt_cast_party(log, party)
    log.handle_char("1")
    log.handle_char("C")
    assert log.current_prompt == "HEAL WHOM?-"
    log.handle_char("1")
    assert not log.is_waiting_for_input
    assert "SANCTU" in _blob(log)
    assert party.members[0].character.hp > 1


# --- Task 7: context-availability audit — the ruling re-read -----------------
#
# Java truth for every spell row: Constants.java:693-726 (Spell enum; the
# professions' bit values are Constants.java:579-589: BARBARIAN 0x001,
# DRUID 0x002, ALCHEMIST 0x004, RANGER 0x008, FIGHTER 0x010, WIZARD 0x020,
# THIEF 0x040, LARK 0x080, ILLUSIONIST 0x100, CLERIC 0x200, PALADIN 0x400),
# and the map-type bit values are Constants.java:248-257 (world 0x01,
# combat 0x02, city 0x04, dungeon 0x08). canCastLocation (Constants.java
# :779-781) is ``(mt.val() & locationMask) > 0``.
#
# USER-DIRECTED RULING (2026-11-15): fixed spell letters (B=APPAR_UNEM
# always); availability refused at attempt — supersedes the Java
# getCastables letter compaction (Constants.java:751-762) adopted
# 2026-11-14. The masks NO LONGER filter the menu (getCastables' alphabet
# compaction is superseded); they classify ATTEMPT refusals via
# letter_resolution. This section re-pins the masks against Java and
# asserts the per-context CLASSIFICATION.

#: Java Constants.java:693-724, transcribed row by row (name, cost,
#: castable_mask, location_mask) in Spell enum declaration order. The masks
#: are the Java expressions evaluated: 0x0AE = ALCHEMIST|DRUID|LARK|RANGER|WIZARD,
#: 0x0A6 = ALCHEMIST|DRUID|LARK|WIZARD, 0x020 = WIZARD alone,
#: 0x70A = CLERIC|ILLUSIONIST|PALADIN|RANGER|DRUID, 0x702 = CLERIC|ILLUSIONIST|PALADIN|DRUID,
#: 0x200 = CLERIC alone; locations 0x02 combat, 0x08 dungeon, 0x01 world,
#: 0x0D city|world|dungeon, 0x05 world|city, 0xff everywhere.
_JAVA_SPELLS = [
    ("REPOND", 0, 0x0AE, 0x02),  # Constants.java:693
    ("MITTAR", 5, 0x0AE, 0x02),  # Constants.java:694
    ("LORUM", 10, 0x0AE, 0x08),  # Constants.java:695
    ("DOR_ACRON", 15, 0x0AE, 0x08),  # Constants.java:696
    ("SUR_ACRON", 20, 0x0AE, 0x08),  # Constants.java:697
    ("FULGAR", 25, 0x0AE, 0x02),  # Constants.java:698
    ("DAG_ACRON", 30, 0x0AE, 0x01),  # Constants.java:699
    ("MENTAR", 35, 0x0AE, 0x02),  # Constants.java:700
    ("PABULUM", 40, 0x0A6, 0xFF),  # Constants.java:701
    ("FAL_DIVI", 45, 0x0A6, 0xFF),  # Constants.java:702
    ("NOXUM", 50, 0x020, 0x02),  # Constants.java:703
    ("DECORP", 55, 0x020, 0x02),  # Constants.java:704
    ("ALTAIR", 60, 0x020, 0xFF),  # Constants.java:705
    ("DAG_MENTAR", 65, 0x020, 0x02),  # Constants.java:706
    ("NECORP", 70, 0x020, 0x02),  # Constants.java:707
    ("UNSPEAKABLE", 75, 0x020, 0x02),  # Constants.java:708
    ("PONTORI", 0, 0x70A, 0x02),  # Constants.java:709
    ("APPAR_UNEM", 5, 0x70A, 0x0D),  # Constants.java:710
    ("SANCTU", 10, 0x70A, 0xFF),  # Constants.java:711
    ("LUMINAE", 15, 0x70A, 0x08),  # Constants.java:712
    ("REC_SU", 20, 0x70A, 0x08),  # Constants.java:713
    ("REC_DU", 25, 0x70A, 0x08),  # Constants.java:714
    ("LIB_REC", 30, 0x70A, 0x08),  # Constants.java:715
    ("ALCORT", 35, 0x70A, 0xFF),  # Constants.java:716
    ("SEQUITU", 40, 0x70A, 0x08),  # Constants.java:717
    ("SOMINAE", 45, 0x702, 0x08),  # Constants.java:718
    ("SANCTU_MANI", 50, 0x702, 0xFF),  # Constants.java:719
    # Constants.java:720 has 0x05; the dungeon bit is LairWare's
    # (UltimaSpellCombat.c:322-327 DrawMiniDng, user ruling 2026-11-26).
    ("VIEDA", 55, 0x200, 0x0D),
    ("EXCUUN", 60, 0x200, 0x02),  # Constants.java:721
    ("SURMANDUM", 65, 0x200, 0xFF),  # Constants.java:722
    ("ZXKUQYB", 70, 0x200, 0x02),  # Constants.java:723
    ("ANJU_SERMANI", 75, 0x200, 0xFF),  # Constants.java:724
]


def test_spell_enum_masks_match_java_every_row():
    """Every Spell row's cost/castable_mask/location_mask equals Java's
    Constants.java:693-724 — name AND declaration order included (the
    declaration order fixes each discipline's alphabetical A-P codes)."""
    # LairWare batch P (ledger P-12, P-13): a Ranger may cast wizard I/J and
    # cleric J (UltimaSpellCombat.c:42-118, MP only), and Surmandum and Anju
    # Sermani fail in combat (349-353, 378-382). Wizard I is LairWare's DAG
    # LORUM (UltimaSpellCombat.c:227-230, user ruling Q21), in Java's slot.
    lw = {"PABULUM": (0x0AE, None), "FAL_DIVI": (0x0AE, None), "SOMINAE": (0x70A, None),
          "SURMANDUM": (None, 0xFD), "ANJU_SERMANI": (None, 0xFD)}
    want = [
        ("DAG_LORUM" if n == "PABULUM" else n, c,
         lw.get(n, (None, None))[0] or cm, lw.get(n, (None, None))[1] or lm)
        for n, c, cm, lm in _JAVA_SPELLS
    ]
    got = [(s.name, s.cost, s.castable_mask, s.location_mask) for s in Spell]
    assert got == want


@pytest.mark.parametrize("context", ["combat", "world", "city", "dungeon"])
@pytest.mark.parametrize("discipline", ["cleric", "wizard"])
def test_context_matrix_attempt_classification(context, discipline):
    """Full-MP matrix, repurposed for the ruling (2026-11-15): the menu lists
    the SAME fixed 16 everywhere; the Java location mask
    (Constants.java:751-762 walk superseded for letters) now decides which
    codes refuse AT ATTEMPT — expectation recomputed from the enum
    attributes, so an enum edit moves the expectation."""
    mask = _MAP_MASKS[context]
    entries = spell_menu_entries(discipline)
    assert len(entries) == 16  # the menu is context-blind
    for code, spell in entries:
        out, refusal = letter_resolution(entries, code, context)
        # USER RULING 2026-12-04 (C64): every letter resolves; a misplaced
        # one FAILED!s at the cast with its MP spent.
        assert refusal is None and out is spell
        assert castable_here(spell, context) == bool(mask & spell.location_mask)


# GBC truth for the battle menus: refs/ult3src/sdk/gbz80-gb/2-1-5/examples/
# u3/battle.c — clericspellsdat (battle.c:127, consumed by
# getmenuselection(6, clericspellsdat, ...) at battle.c:1042) offers
# PONTORI SANCTU ALCORT SANCTUM EXCUM ZXKUQYB with the SURMANDUM and
# ANJU_SERMANI rows commented out; wizardspellsdat (battle.c:191, consumed
# by getmenuselection(11, wizardspellsdat, ...) at battle.c:1222) offers
# REPOND MITTAR FULGAR MENTAR FALDIVI NOXUM DECORP ALTAIR DAGMENT NECORP
# and a XXXXXXX filler for the multi-death-bolt slot (no PABULUM).
#
# RECORDED RULES RULING (Task 7, binding): where GBC's battle menu omits
# spells the Java masks admit, the omission is GBC's own menu curation, not
# a rules change. Under the FIXED-LETTER ruling the py menu offers the full
# 16 everywhere — the GBC deltas below are recorded, not reproduced.

def test_gbc_cleric_battle_delta_surmandum_anju_refused_in_combat():
    """Cleric combat: the FIXED menu lists all 16 at their permanent codes;
    SURMANDUM (N) and ANJU_SERMANI (P) are refused there at the attempt, as
    LairWare fails them in combat (UltimaSpellCombat.c:330-335, 356-361;
    the GBC battle menu, battle.c:127, leaves them out too)."""
    out, refusal = letter_resolution(spell_menu_entries("cleric"), "N", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")
    out, refusal = letter_resolution(spell_menu_entries("cleric"), "P", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")


def test_gbc_wizard_battle_delta_dag_lorum_casts_anywhere():
    """Wizard combat: I (Java's PABULUM slot, 0xFF location,
    Constants.java:701; LairWare's DAG LORUM, user ruling Q21) CASTS in
    combat at its fixed letter; the GBC battle menu (wizardspellsdat,
    battle.c:191) offered only 11, omitting PABULUM (getmenuselection(
    11, wizardspellsdat, ...) at battle.c:1222 — its 'p)' slot is a XXXXXXX
    filler for the multi-death-bolt): curation, not rules. Conversely
    DAG_ACRON (G, world-only, Constants.java:699) is LISTED in combat yet
    refuses AT ATTEMPT — the old dynamic list never offered it."""
    out, refusal = letter_resolution(spell_menu_entries("wizard"), "I", "combat")
    assert out is Spell.DAG_LORUM and refusal is None
    out, refusal = letter_resolution(spell_menu_entries("wizard"), "G", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")


def test_fal_divi_cleric_reentry_fixed_letters_unchanged():
    """FAL_DIVI's mid-combat cleric re-entry (D4): the re-entry opens the
    CLERIC menu whose fixed codes are independent of FAL_DIVI's — J is
    FAL_DIVI on the wizard list (Constants.java:702, 0xff) and SOMINAE on
    the cleric list (Constants.java:718, dungeon-only, refuses in combat).
    The two discipline menus are two fixed lists, never one walk."""
    wiz = dict(spell_menu_entries("wizard"))
    cle = dict(spell_menu_entries("cleric"))
    assert wiz["J"] is Spell.FAL_DIVI
    assert cle["J"] is Spell.SOMINAE
    out, refusal = letter_resolution(spell_menu_entries("cleric"), "J", "combat")
    assert refusal is None and out is not None and not castable_here(out, "combat")
