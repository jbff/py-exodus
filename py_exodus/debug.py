"""The ``--debug`` cheat menu (F10); runtime-only state.

Grew out of the GBC port's ``u3/cheat.c:414-825`` ``docheat`` menu. Since
2026-12-02 it keeps only what a real player would want: four toggles
(NOFIGHT and NOHURT from GBC, FULL MP from GBC, SUPPLIES after MagerValp's
U3 Gold trainer) and the one-shot HEAL ALL. GBC's XRAY, NOBLOCK, NOCLASS
and MAXALL, and the port's free PEER, were removed.

Runtime-only guarantee: nothing in this module is referenced by any
``to_dict()``/save serializer, and loading a save never touches it: the
cheat state dies with the process, exactly like GBC's ``cheat_*`` bytes
never entering the SRAM image. Tests pin that contract
(``tests/test_debug_menu.py::TestCheatNeverSaved``).

USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): debug cheat harness
(GBC cheat.c:414-825 docheat).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: Master debug switch, set from the ``--debug`` CLI flag (``__main__.py``).
#: Only gates the MENU — the effect sites check ``CHEATS`` directly, so a
#: toggle keeps working once set (and all toggles default False in a fresh
#: process, the same "off unless asked for" posture GBC ships with).
DEBUG_MODE: bool = False


@dataclass
class CheatState:
    """The cheat toggles.

    Deliberately NOT frozen: effect sites and tests mutate the singleton's
    fields in place (GBC flips its ``cheat_*`` bytes the same way); the
    test fixture restores the saved field values in teardown instead of
    re-binding the module attribute, so held references stay valid.
    """

    #: MONSTERS NEVER ATTACK: no surface contact fights and no dungeon
    #: encounter rolls.  Fights the party starts still happen.
    nofight: bool = False
    #: HP NEVER DECREASES, and nothing poisons the party (turning it on
    #: cures anyone already poisoned).
    nohurt: bool = False
    full_mp: bool = False  #: MP NEVER DECREASES
    #: Keys, gems, torches, powder and food never run out.  Only the spend
    #: sites check it (doors, the whose-item prompts, the dungeon torch,
    #: combat powder, eating and the gremlins); the counts themselves are
    #: never raised, so selling still subtracts.
    supplies: bool = False


#: The single instance the effect sites read; tests mutate it directly and
#: reset in the fixture teardown.
CHEATS = CheatState()


def set_debug(enabled: bool) -> None:
    """Set the master debug switch from the parsed ``--debug`` flag."""
    global DEBUG_MODE
    DEBUG_MODE = bool(enabled)


def blocks_poison() -> bool:
    """NOHURT also keeps poison off the party (the six POISONED writes
    check this)."""
    return CHEATS.nohurt


def active_cheats() -> list[str]:
    """Menu labels of the toggles that are on, in menu order."""
    return [label for label, _desc, attr in _MENU_ITEMS if getattr(CHEATS, attr)]


def assert_no_cheats() -> None:
    """Refuse to go on when any cheat toggle is on (batch workers call it,
    so a cheated run can never pass as a clean one)."""
    on = active_cheats()
    if on:
        raise RuntimeError(f"cheats are on ({', '.join(on)}); a batch must run clean")


_MENU_ITEMS: list[tuple[str, str, str]] = [
    ("NOFIGHT", "MONSTERS NEVER ATTACK", "nofight"),
    ("NOHURT", "HP NEVER DROPS, NO POISON", "nohurt"),
    ("FULL MP", "MP NEVER DROPS", "full_mp"),
    ("SUPPLIES", "KEYS GEMS TORCHES POWDER FOOD", "supplies"),
]

HEAL_ALL_LABEL = "HEAL ALL"
HEAL_ALL_DESC = "REVIVE, CURE, FILL HP AND MP"
HEAL_ALL_KEY = str(len(_MENU_ITEMS) + 1)


def open_cheat_menu(text_log: Any, party: Any = None) -> None:
    """Open the F10 cheat menu as a numbered text_log prompt (GBC docheat).

    The list prints once; each answer echoes the new state (``NOHURT ON``)
    and the prompt asks again, so one visit can set several cheats. Esc
    closes it.
    """
    if not DEBUG_MODE:
        return

    for idx, (label, desc, attr) in enumerate(_MENU_ITEMS):
        state = "ON" if getattr(CHEATS, attr) else "OFF"
        text_log.add_message(f"{idx + 1}. {label} - {desc} [{state}]")
    text_log.add_message(f"{HEAL_ALL_KEY}. {HEAL_ALL_LABEL} - {HEAL_ALL_DESC}")
    _ask(text_log, party)


def _ask(text_log: Any, party: Any) -> None:
    text_log.prompt(
        f"Cheat? (1-{HEAL_ALL_KEY}, Esc=done):",
        callback=lambda choice: _on_cheat_choice(text_log, party, choice),
        single_char=True,
    )


def _on_cheat_choice(text_log: Any, party: Any, choice: str) -> None:
    key = choice.strip()
    if key == HEAL_ALL_KEY:
        text_log.add_message(heal_all(party))
    for idx, (label, _desc, attr) in enumerate(_MENU_ITEMS):
        if key == str(idx + 1):
            toggle(attr, party)
            text_log.add_message(f"{label} {'ON' if getattr(CHEATS, attr) else 'OFF'}")
    # Anything else just asks again; only Esc closes the menu.
    _ask(text_log, party)


def toggle(attr: str, party: Any = None) -> None:
    """Flip one cheat. Turning NOHURT on cures anyone already poisoned."""
    setattr(CHEATS, attr, not getattr(CHEATS, attr))
    if attr == "nohurt" and CHEATS.nohurt:
        from py_exodus.constants import Status

        for member in getattr(party, "members", []) or []:
            if member.status == Status.POISONED:
                member.status = Status.GOOD


def heal_all(party: Any) -> str:
    """One-shot HEAL ALL: every member back to GOOD (the dead and the ashes
    revived, the poisoned cured) with HP and MP at their own maximums.
    Stats, level and items are left alone."""
    from py_exodus.constants import Status

    for member in getattr(party, "members", []) or []:
        char = getattr(member, "character", member)
        char.status = Status.GOOD
        char.hp = char.max_hp
        char.mp = char.max_mp
    return "HEAL ALL: everyone revived, cured and healed."


def apply_full_mp(member: Any) -> None:
    """FULL MP hook: top the caster's mp up to max when the flag is on.

    Called at each cast-prompt open before spell selection — the single
    central helper behind ``magic.prompt_cast_party`` and the combat
    screen's own cast prompt.
    """
    if not CHEATS.full_mp:
        return
    char = getattr(member, "character", member)
    max_mp = getattr(char, "max_mp", None)
    if max_mp:
        char.mp = max_mp
