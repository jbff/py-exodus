"""Spell letters and the cast prompts, the C64 way.

USER RULING (2026-12-02): casting shows no spell menu. The player knows the
letter from the spell book (the Book of Lore, the F4 card), as in the C64
original, whose cast flow is all one-line prompts (``ULT3`` $52F8-$57EF)::

    Cast by whom?-        (not in combat: the active member casts)
    SPELL TYPE W/C-       (Druid and Ranger only)
    WIZARD SPELL- / CLERIC SPELL-
    M.P. TOO LOW!
    DIRECT- / HEAL WHOM?- / CURE WHOM?- / RESURRECT WHOM?- / RECALL WHOM?-
    FAILED!

Letters are fixed (USER RULING 2026-11-15: B is always APPAR UNEM): each
discipline holds its 16 spells at the original's alphabetical A-P letters,
the Spell enum's ``code``. A key outside A-P asks again (LairWare
ClericChoose / WizardChoose, UltimaSpellCombat.c:140-174, loop until a
letter); Esc cancels. An unaffordable letter is refused with "M.P. TOO LOW!"
before any target or direction is asked. A letter whose spell cannot be cast
here is cast anyway, as on the C64 (USER RULING 2026-12-04): the MP is taken
and it prints FAILED!, with no target or direction asked.
"""

from typing import Any

from py_exodus.constants import MapType, Spell

#: No longer returned by letter_resolution: a misplaced spell now FAILED!s
#: with the MP spent (USER RULING 2026-12-04). Kept for older callers.
LOCATION_REFUSAL = "NOT HERE!"
#: Not a letter of the discipline: the caller asks again (no message).
UNKNOWN_LETTER_REFUSAL = ""

# The C64 cast prompts and lines (ULT3 $52F8-$57EF, $83A9).
CAST_BY_PROMPT = "Cast by whom?-"
COMBAT_CAST = "CAST SPELL!"
SPELL_TYPE_PROMPT = "SPELL TYPE W/C-"
DISCIPLINE_PROMPTS = {"wizard": "WIZARD SPELL-", "cleric": "CLERIC SPELL-"}
NOT_A_MAGE = "NOT A MAGE!"
INCAPACITATED = "INCAPACITATED!"
MP_TOO_LOW = "M.P. TOO LOW!"
DIRECTION_PROMPT = "DIRECT-"
FAILED = "FAILED!"
#: The member each restoring spell asks for.
TARGET_PROMPTS: dict[Spell, str] = {
    Spell.SANCTU: "HEAL WHOM?-",
    Spell.SANCTU_MANI: "HEAL WHOM?-",
    Spell.ALCORT: "CURE WHOM?-",
    Spell.SURMANDUM: "RESURRECT WHOM?-",
    Spell.ANJU_SERMANI: "RECALL WHOM?-",
}

#: context string -> MapType. "combat" maps to MapType.COMBAT;
#: world/city/dungeon are their own MapTypes; "shrine" is accepted too.
_CONTEXT_MAPTYPES: dict[str, MapType] = {
    "combat": MapType.COMBAT,
    "world": MapType.WORLD,
    "city": MapType.CITY,
    "dungeon": MapType.DUNGEON,
    "shrine": MapType.SHRINE,
}


def spell_name(spell: Spell) -> str:
    """The spell's name as the C64 name tables spell it ($8996, $8A10):
    capitals, words split by a space (``SANCTU MANI``, ``APPAR UNEM``)."""
    return spell.name.replace("_", " ")


def spell_menu_entries(
    discipline: str,
    caster: Any = None,
    cheats_ok: bool = True,
) -> list[tuple[str, Spell]]:
    """The discipline's fixed letters: ``[(code, Spell), ...]`` in A-P order.

    Nothing here consults mana, profession or place: the profession gate is
    upstream (``get_castable_spell_types``), the MP gate at the letter, the
    place gate in :func:`letter_resolution`. ``caster`` and ``cheats_ok``
    are accepted for older callers and unused. Unknown disciplines give [].
    """
    discipline = str(discipline).strip().lower()
    entries = [(s.code, s) for s in Spell if s.spell_type == discipline]
    entries.sort(key=lambda e: e[0])
    return entries


def letter_resolution(
    entries: list[tuple[str, Spell]],
    letter: str,
    context: str,
) -> tuple[Spell, None] | tuple[None, str]:
    """Classify a pressed key against the fixed letters for this place.

    ``(Spell, None)`` when the cast may go on (also where the spell cannot
    work: the C64 takes the MP and FAILED!s it, USER RULING 2026-12-04;
    see :func:`castable_here`); ``(None, UNKNOWN_LETTER_REFUSAL)`` for a key
    that is not one of the letters (the caller asks again). Raises
    ``ValueError`` for an unknown context.
    """
    try:
        map_type = _CONTEXT_MAPTYPES[str(context).strip().lower()]
    except KeyError:
        raise ValueError(f"unknown spell-menu context: {context!r}") from None

    key = str(letter).strip().upper()
    found = next((s for code, s in entries if code == key), None)
    if found is None:
        return None, UNKNOWN_LETTER_REFUSAL
    return found, None


def castable_here(spell: Spell, context: str) -> bool:
    """Whether the spell's location mask allows it in this place. A cast
    that does not goes straight to FAILED! (MP spent) with no direction or
    target asked."""
    map_type = _CONTEXT_MAPTYPES.get(str(context).strip().lower())
    return map_type is None or bool(map_type.mask & spell.location_mask)


def ask_discipline(text_log: Any, types: list[str], on_discipline) -> None:
    """``SPELL TYPE W/C-`` for a two-book caster (LairWare EitherChoose,
    UltimaSpellCombat.c:120-138: any other key asks again); a one-book
    caster goes straight on."""
    if len(types) <= 1:
        on_discipline(types[0])
        return

    def _on_type(t_str: str) -> None:
        t = t_str.strip().upper()
        if t in ("W", "WIZARD"):
            on_discipline("wizard")
        elif t in ("C", "CLERIC"):
            on_discipline("cleric")
        else:
            text_log.prompt(SPELL_TYPE_PROMPT, callback=_on_type, single_char=True)

    text_log.prompt(SPELL_TYPE_PROMPT, callback=_on_type, single_char=True)


def ask_letter(text_log: Any, discipline: str, context: str, on_spell, on_refusal) -> None:
    """``WIZARD SPELL-`` / ``CLERIC SPELL-``: one letter, asked again until
    it is one of the discipline's; ``on_spell(spell)`` or
    ``on_refusal(message)`` ("NOT HERE!")."""
    entries = spell_menu_entries(discipline)
    prompt = DISCIPLINE_PROMPTS[discipline]

    def _on_letter(code: str) -> None:
        spell, refusal = letter_resolution(entries, code, context)
        if refusal == UNKNOWN_LETTER_REFUSAL and spell is None:
            text_log.prompt(prompt, callback=_on_letter, single_char=True)
            return
        if refusal:
            on_refusal(refusal)
            return
        on_spell(spell)

    text_log.prompt(prompt, callback=_on_letter, single_char=True)
