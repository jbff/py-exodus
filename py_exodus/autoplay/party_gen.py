"""Optimal 50-point starting-stat table and constrained random party generator."""
from __future__ import annotations

from pathlib import Path
import random

from py_exodus.autoplay.policy import class_disarm_bonus
from py_exodus.combat.magic import get_castable_spell_types
from py_exodus.constants import Profession, Race, Sex, Spell
from py_exodus.entities.character import Character

#: Each autoplay's standard party, by its version (settings:
#: ``autoplay_version``): (name, sex, race, profession, str, dex, int, wis).
#: Batches and live runs start alike with it. 50 points each, LairWare's
#: creation budget (UltimaMacIF.c:2373). Autoplay 2.0's is the winner of the
#: party tournament (user 2026-12-27; scripts/tournament.py), 121 games of
#: 121; its batches play the classes of 1.0's with ``--party TFCW``.
STANDARD_PARTIES = {
    "1.0": (
        ("KUMPEL", "F", "ELF", "THIEF", 15, 25, 5, 5),
        ("BUMBLEBEE", "O", "DWARF", "FIGHTER", 25, 15, 5, 5),
        ("GURL", "F", "BOBBIT", "CLERIC", 15, 5, 5, 25),
        ("CUBICAIR", "M", "FUZZY", "WIZARD", 15, 5, 25, 5),
    ),
    "2.0": (
        ("KUMPAN", "F", "ELF", "THIEF", 15, 25, 5, 5),
        ("BUMBARDIER", "O", "DWARF", "BARBARIAN", 25, 15, 5, 5),
        ("CHERUBICAIR", "M", "ELF", "THIEF", 15, 25, 5, 5),
        ("GURL", "F", "BOBBIT", "DRUID", 15, 5, 5, 25),
    ),
}

#: What the player reads: the roster screen starts a game with either (user
#: 2026-12-29). In the scripts' options a "standard" party is still that of
#: the autoplay that plays it.
PARTY_LABELS = {"2.0": "Optimized Party", "1.0": "Standard Party"}

TOTAL_POINTS = 50
MIN_STAT = 5
MAX_STAT = 25

# Default 50-point starting allocations (STR, DEX, INT, WIS), matching the
# standard parties.
_DEFAULT_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.THIEF: (15, 25, 5, 5),
    Profession.FIGHTER: (25, 15, 5, 5),
    Profession.BARBARIAN: (25, 15, 5, 5),
    Profession.CLERIC: (15, 5, 5, 25),
    Profession.WIZARD: (15, 5, 25, 5),
    Profession.DRUID: (15, 5, 5, 25),
    Profession.PALADIN: (25, 15, 5, 5),
    Profession.RANGER: (20, 20, 5, 5),
    Profession.ILLUSIONIST: (15, 5, 5, 25),
    Profession.ALCHEMIST: (5, 15, 25, 5),
    Profession.LARK: (20, 20, 5, 5),
}

_ALCORT_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.CLERIC: (15, 5, 5, 25),
    Profession.DRUID: (15, 5, 5, 25),
    Profession.PALADIN: (15, 5, 5, 25),
    Profession.RANGER: (5, 5, 20, 20),
    Profession.ILLUSIONIST: (15, 5, 5, 25),
}

_OPENER_STATS: dict[Profession, tuple[int, int, int, int]] = {
    Profession.THIEF: (15, 25, 5, 5),
    Profession.FIGHTER: (15, 25, 5, 5),
    Profession.BARBARIAN: (15, 25, 5, 5),
    Profession.CLERIC: (5, 25, 5, 15),
    Profession.WIZARD: (5, 25, 15, 5),
    Profession.DRUID: (5, 25, 5, 15),
    Profession.PALADIN: (15, 25, 5, 5),
    Profession.RANGER: (15, 25, 5, 5),
    Profession.ILLUSIONIST: (5, 25, 5, 15),
    Profession.ALCHEMIST: (5, 25, 15, 5),
    Profession.LARK: (15, 25, 5, 5),
}

_NAMES = (
    "ALDRIC", "BRYNN", "CAELUM", "DARIA", "ELARA", "FENRIS", "GWEN", "HALDEN",
    "ISOLDE", "JORIN", "KESTREL", "LYRA", "MAREN", "NERO", "ORIN", "PETRA",
    "QUINN", "ROWAN", "SABLE", "TORIN", "ULRIC", "VESPER", "WREN", "YARA",
)


def can_reach_alcort(race: Race, profession: Profession) -> bool:
    """Return True if ``(race, profession)`` can ever reach 35 MP in the Cleric book."""
    if not Spell.ALCORT.can_cast(profession):
        return False
    if profession == Profession.CLERIC:
        return race.max_wis >= 35
    if profession in (Profession.PALADIN, Profession.ILLUSIONIST):
        return race.max_wis >= 70
    if profession == Profession.DRUID:
        return race.max_wis >= 70 or race.max_int >= 70
    if profession == Profession.RANGER:
        return race.max_int >= 70 and race.max_wis >= 70
    return False


def _alcort_cost_rank(race: Race, profession: Profession) -> int:
    """Estimated shrine-point gap from optimal ALCORT starting stats (smaller = cheaper)."""
    if not can_reach_alcort(race, profession):
        return 10_000
    if profession == Profession.CLERIC:
        return 10
    if profession in (Profession.DRUID, Profession.PALADIN, Profession.ILLUSIONIST):
        return 45
    if profession == Profession.RANGER:
        return 100
    return 10_000


def optimal_starting_stats(
    race: Race,
    profession: Profession,
    *,
    primary_alcort: bool = False,
    primary_opener: bool = False,
) -> tuple[int, int, int, int]:
    """Return optimal 50-point ``(str, dex, int, wis)`` for ``(race, profession)``.

    When a member holds both ``primary_alcort`` and ``primary_opener``,
    ``primary_alcort`` takes precedence so they start with usable casting MP
    and a smaller Trip-1 gold gap; their DEX is raised at the shrine on Trip 1.
    """
    if primary_alcort and can_reach_alcort(race, profession):
        if profession == Profession.DRUID and race.max_wis < 70:
            # Elf Druid reaches ALCORT via INT 70 (max_wis is 50).
            return (15, 5, 25, 5)
        return _ALCORT_STATS[profession]
    if primary_opener:
        if profession == Profession.DRUID and race.max_wis < 70:
            return (5, 25, 15, 5)
        return _OPENER_STATS[profession]
    if profession == Profession.DRUID and race.max_wis < 70:
        return (15, 5, 25, 5)
    return _DEFAULT_STATS[profession]


def generate_random_party(
    rng: random.Random, *, allow_duplicates: bool = True
) -> list[Character]:
    """Generate a 4-member Level 1 party subject to:
    1. At least one Wizard-book caster.
    2. At least one member who can reach ALCORT (35 MP in the Cleric book).
    3. The best eventual trap-evader placed in slot 1 (index 0).
    """
    races = list(Race)
    profs = list(Profession)
    all_pairs = [(r, p) for r in races for p in profs]

    while True:
        if allow_duplicates:
            picked = [rng.choice(all_pairs) for _ in range(4)]
        else:
            chosen_profs = rng.sample(profs, 4)
            picked = [(rng.choice(races), p) for p in chosen_profs]

        has_wizard_book = any("wizard" in get_castable_spell_types(p) for _, p in picked)
        has_alcort = any(can_reach_alcort(r, p) for r, p in picked)
        if has_wizard_book and has_alcort:
            break

    # Place best eventual trap-evader in slot 1 (index 0).
    opener_idx = max(
        range(4),
        key=lambda i: (class_disarm_bonus(picked[i][1]) + picked[i][0].max_dex, -i),
    )
    if opener_idx != 0:
        picked[0], picked[opener_idx] = picked[opener_idx], picked[0]

    # Pick cheapest ALCORT caster for primary_alcort stats.
    alcort_idx = min(
        range(4),
        key=lambda i: (_alcort_cost_rank(picked[i][0], picked[i][1]), i),
    )

    names = rng.sample(_NAMES, 4)
    sexes = [rng.choice(list(Sex)) for _ in range(4)]

    roster: list[Character] = []
    for i, (race, prof) in enumerate(picked):
        s, d, it, w = optimal_starting_stats(
            race,
            prof,
            primary_alcort=(i == alcort_idx),
            primary_opener=(i == 0),
        )
        c = Character(
            names[i],
            sexes[i],
            race,
            prof,
            strength=s,
            dexterity=d,
            intelligence=it,
            wisdom=w,
            gold=150,
            roster_slot=i + 1,
        )
        c.start_out()
        roster.append(c)
    return roster


def generate_standard_party(autoplay: str) -> list[Character]:
    """That autoplay's standard party ("1.0" or "2.0"), at Level 1."""
    roster: list[Character] = []
    for slot, (name, sex, race, prof, st, dx, it, ws) in enumerate(STANDARD_PARTIES[autoplay], start=1):
        c = Character(
            name,
            Sex(sex),
            Race[race],
            Profession[prof],
            strength=st,
            dexterity=dx,
            intelligence=it,
            wisdom=ws,
            gold=150,
            roster_slot=slot,
        )
        c.start_out()
        roster.append(c)
    return roster


def party_classes(whose: str) -> list[str]:
    """The classes of one of the ``STANDARD_PARTIES``, in order: "Thief"."""
    return [row[3].title() for row in STANDARD_PARTIES[whose]]


def generate_renamed_party(whose: str, rng: random.Random) -> list[Character]:
    """One of the ``STANDARD_PARTIES``, for either autoplay to play, with
    names drawn as the random parties' are (user 2026-12-27, 2026-12-29)."""
    roster = generate_standard_party(whose)
    for c, name in zip(roster, rng.sample(_NAMES, len(roster))):
        c.name = name
    return roster


def random_stats(rng: random.Random) -> tuple[int, int, int, int]:
    """Random (str, dex, int, wis), each 5..25, summing to 50: every such
    set of four is as likely as any other.

    Each stat starts at 5 and the other 30 points are shared out. The 30
    points and three dividers are laid in a row of 33 places; the dividers'
    places are drawn at random (all different), and the points before,
    between and after them go to the four stats. A share-out that gives a
    stat more than 20 (a stat over 25) is drawn again.
    """
    extra = TOTAL_POINTS - 4 * MIN_STAT  # 30
    cap = MAX_STAT - MIN_STAT  # 20
    while True:
        a, b, c = sorted(rng.sample(range(extra + 3), 3))
        parts = (a, b - a - 1, c - b - 1, extra + 2 - c)
        if all(p <= cap for p in parts):
            return tuple(MIN_STAT + p for p in parts)  # type: ignore[return-value]


def can_cast_sanctu(c: Character) -> bool:
    """Whether ``c``'s class has Sanctu and its stats give the MP for it."""
    return Spell.SANCTU.can_cast(c.profession) and c.max_mp >= Spell.SANCTU.cost


def generate_truly_random_party_with_healer(rng: random.Random) -> list[Character]:
    """A truly random party, dealt again until someone in it can cast
    Sanctu (user 2026-12-15). What the batches play: a party with nobody who
    can won 3 of 63 discovery games, so it measured the deal. A seed whose
    first deal has a healer keeps that party."""
    while True:
        party = generate_truly_random_party(rng)
        if any(can_cast_sanctu(c) for c in party):
            return party


def generate_truly_random_party(rng: random.Random) -> list[Character]:
    """Four fully random Level 1 characters (no composition constraints)."""
    names = rng.sample(_NAMES, 4)
    roster: list[Character] = []
    for slot in range(1, 5):
        race = rng.choice(list(Race))
        prof = rng.choice(list(Profession))
        sex = rng.choice(list(Sex))
        s, d, it, w = random_stats(rng)
        ok, err = Character.validate_creation(race, prof, s, d, it, w)
        assert ok, err
        c = Character(
            names[slot - 1],
            sex,
            race,
            prof,
            strength=s,
            dexterity=d,
            intelligence=it,
            wisdom=w,
            gold=150,
            roster_slot=slot,
        )
        c.start_out()
        roster.append(c)
    return roster


class RosterFull(Exception):
    """The roster has no room for a new party's characters."""


def _homeless(roster: list[Character], members: list[Character]) -> list[Character]:
    """The party's members with no record of their own in the roster."""
    from py_exodus.screens.roster_screen import same_record

    return [c for c in members if not (c.roster_slot and any(same_record(r, c) for r in roster))]


def check_room(roster: list[Character], members: list[Character], new: int) -> None:
    """Raise :class:`RosterFull` when the roster can't hold ``new`` more
    characters once the party's ``members`` are back in it."""
    from py_exodus.screens.roster_screen import ROSTER_SLOTS

    room = max(0, ROSTER_SLOTS - len(roster) - len(_homeless(roster, members)))
    if new > room:
        raise RosterFull(f"The roster has room for {room} more, not {new}: delete some adventurers first.")


def install_new_party(
    new_chars: list[Character], saves_dir: Path | None = None
) -> Path:
    """Add ``new_chars`` to the roster and form them into the saved party,
    losing nobody (user 2026-12-07).

    The saved party, if there is one, is dispersed first, as the roster
    screen's X does: each member is written back into its own roster record
    (one with no record takes a free slot) and ``party.json`` is replaced.
    The new characters take the lowest free slots and become the party
    Journey Onward starts. Raises :class:`RosterFull`, changing nothing,
    when the roster can't hold them, and ``OSError``, likewise, when a party
    save that can't be read can't be moved aside. Returns the roster file's path
    (``saves_dir``, else the save folder, which honours
    ``PY_EXODUS_SAVE_DIR``)."""
    from py_exodus.entities.party import Party
    from py_exodus.paths import save_dir
    from py_exodus.save_system import SaveSystem, set_aside
    from py_exodus.screens.roster_screen import (
        ROSTER_SLOTS,
        number_roster,
        same_record,
    )

    target_dir = Path(saves_dir) if saves_dir is not None else save_dir()
    roster_file = target_dir / "roster.json"
    party_file = target_dir / "party.json"

    roster: list[Character] = []
    if roster_file.exists():
        roster = [c for c in SaveSystem.load_roster(roster_file) if c.name.strip()]
    members: list[Character] = []
    unreadable = False
    if party_file.exists():
        try:
            members = [m.character for m in SaveSystem.load_game(party_file).members]
        except Exception:
            unreadable = True  # it holds nobody to keep, and is kept itself
    # Number the records as the roster screen does when it opens, so
    # the slots given out here stay.
    number_roster(roster, {c.roster_slot for c in members})

    def free_slot() -> int:
        # No record's slot and no old member's: a member whose record is
        # missing keeps its slot, and a record given that slot would be
        # taken for it and overwritten (RosterScreen._free_slot).
        used = {c.roster_slot for c in roster} | {c.roster_slot for c in members}
        return next(s for s in range(1, ROSTER_SLOTS * 3 + 1) if s not in used)

    check_room(roster, members, len(new_chars))

    for char in members:
        idx = next(
            (i for i, r in enumerate(roster) if char.roster_slot and same_record(r, char)),
            None,
        )
        if idx is None:
            char.roster_slot = free_slot()
            roster.append(char)
        else:
            roster[idx] = char
    for char in new_chars:
        char.roster_slot = free_slot()
        roster.append(char)

    target_dir.mkdir(parents=True, exist_ok=True)
    if unreadable:
        set_aside(party_file)
    SaveSystem.save_roster(roster, roster_file)
    SaveSystem.save_game(Party(members=list(new_chars)), party_file)
    return roster_file
