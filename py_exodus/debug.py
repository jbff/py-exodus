"""The cheats; runtime-only state.

They are the last rows of the Settings screen (F10 in the game, user
2026-12-29; before that a numbered menu in the message log). There was a
``--debug`` flag that had to be given first; the user dropped it on
2026-12-09, since every cheat starts off and is turned on by hand anyway.

Grew out of the GBC port's ``u3/cheat.c:414-825`` ``docheat`` menu. Since
2026-12-02 it keeps only what a real player would want: four toggles
(NOFIGHT and NOHURT from GBC, FULL MP from GBC, SUPPLIES after MagerValp's
U3 Gold trainer) and the one-shot HEAL ALL. GBC's XRAY, NOBLOCK, NOCLASS
and MAXALL, and the port's free PEER, were removed.

Runtime-only guarantee: nothing in this module is referenced by any
``to_dict()``/save serializer or by ``settings.json``, and loading a save
never touches it: the cheat state dies with the process, exactly like GBC's
``cheat_*`` bytes never entering the SRAM image. Tests pin that contract
(``tests/test_debug_menu.py::TestCheatNeverSaved``).

USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): debug cheat harness
(GBC cheat.c:414-825 docheat).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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


def blocks_poison() -> bool:
    """NOHURT also keeps poison off the party (the six POISONED writes
    check this)."""
    return CHEATS.nohurt


@dataclass(frozen=True)
class Cheat:
    """One toggle: its field of ``CheatState``, the word the panel shows
    while it is on, and its Settings row's label and line."""

    attr: str
    word: str
    label: str
    about: str


CHEAT_LIST: tuple[Cheat, ...] = (
    Cheat("nofight", "NOFIGHT", "No Fights", "monsters never attack; you can still attack them"),
    Cheat("nohurt", "NOHURT", "No Damage", "HP never drops, and nothing poisons the party"),
    Cheat("full_mp", "FULLMP", "Full MP", "MP never drops"),
    Cheat("supplies", "SUPPLIES", "Endless Supplies", "keys, gems, torches, powder and food never run out"),
)

HEAL_ALL_LABEL = "Heal All"
HEAL_ALL_ABOUT = "once, now: raises the dead, cures everyone, and fills HP and MP"


def active_cheats() -> list[str]:
    """The words of the toggles that are on, in the Settings screen's order."""
    return [c.word for c in CHEAT_LIST if getattr(CHEATS, c.attr)]


def assert_no_cheats() -> None:
    """Refuse to go on when any cheat toggle is on (batch workers call it,
    so a cheated run can never pass as a clean one)."""
    on = active_cheats()
    if on:
        raise RuntimeError(f"cheats are on ({', '.join(on)}); a batch must run clean")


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
    return "Everyone is revived, cured and healed."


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
