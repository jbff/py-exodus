"""Unit tests for RosterScreen (party assembly and character creation)."""
import pygame
import pytest

from py_exodus.constants import ArmorType, Profession, Race, Sex, WeaponType
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.base import BaseScreen
from py_exodus.screens.roster_screen import RosterScreen
from py_exodus.state_machine import StateMachine


def _roster_char(name: str) -> Character:
    """Build a roster recruit the way the creation wizard does.

    Creation starts with health/food/gold = 150 and MP from the max-MP
    formula.
    """
    c = Character(
        name=name,
        sex=Sex.MALE,
        race=Race.HUMAN,
        profession=Profession.FIGHTER,
        strength=10,
        dexterity=10,
        intelligence=10,
        wisdom=10,
        hp=150,
        max_hp=150,
        food=150,
        gold=150,
    )
    c.mp = c.compute_max_mp()
    return c


def test_roster_screen_initialization(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    """Verify RosterScreen starts empty — there is no default party or
    starter roster; new players create characters in the roster screen."""
    monkeypatch.chdir(tmp_path)
    scr = RosterScreen(asset_mgr=asset_mgr)
    assert scr.roster == []
    assert len(scr.party.members) == 0


def test_roster_screen_add_and_remove_member(pygame_setup, asset_mgr):
    """Verify [A]dd and [R]emove keyboard commands manage party slots."""
    party = Party()
    scr = RosterScreen(
        party=party, asset_mgr=asset_mgr, roster=[_roster_char("Ariel"), _roster_char("Bors")]
    )

    # Press 'A' to add highlighted member (Ariel)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert len(scr.party.members) == 1
    assert scr.party.members[0].name == scr.roster[0].name

    # Press 'Down' and 'A' to add second member
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert len(scr.party.members) == 2

    # Press 'R' to remove member
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert len(scr.party.members) == 1


def test_roster_screen_no_quick_start_party(pygame_setup, asset_mgr):
    """The quick-start party was removed by user ruling: [Q] forms nothing."""
    party = Party()
    scr = RosterScreen(party=party, asset_mgr=asset_mgr, roster=[_roster_char("Ariel")])

    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q))
    assert len(scr.party.members) == 0


def test_roster_screen_character_creation(pygame_setup, asset_mgr):
    """Verify interactive wizard creates new character and adds to roster."""
    scr = RosterScreen(asset_mgr=asset_mgr)
    roster_count_before = len(scr.roster)

    # Trigger Create Character
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
    assert scr.text_log.is_waiting_for_input
    assert "Name" in scr.text_log.current_prompt

    # Enter Name
    for ch in "Lancelot\r":
        scr.text_log.handle_char(ch)

    # Step 2: Sex (instant single-character input)
    assert scr.text_log.is_waiting_for_input
    assert "Sex" in scr.text_log.current_prompt
    scr.text_log.handle_char("M")

    # Step 3: Race (instant single-character input)
    assert scr.text_log.is_waiting_for_input
    assert "Race" in scr.text_log.current_prompt
    scr.text_log.handle_char("H")

    # Step 4: Class (instant single-character input)
    assert scr.text_log.is_waiting_for_input
    assert "Class" in scr.text_log.current_prompt
    scr.text_log.handle_char("P")

    # The portrait-number prompt step was removed by user ruling (user:
    # "dump the faces/images for characters"); the wizard goes straight
    # from Class to stat allocation. No "Portrait" prompt may ever appear.
    assert "Portrait" not in scr.text_log.current_prompt

    # Step 5-8: stat allocation, each 5-25, total <= 50
    for word, value in [("Strength", 10), ("Dexterity", 10), ("Intelligence", 10), ("Wisdom", 10)]:
        assert scr.text_log.is_waiting_for_input
        assert word in scr.text_log.current_prompt, scr.text_log.current_prompt
        for ch in f"{value}\r":
            scr.text_log.handle_char(ch)

    # Wizard finished
    assert not scr.text_log.is_waiting_for_input
    assert len(scr.roster) == roster_count_before + 1
    created = scr.roster[-1]
    assert created.name == "LANCELOT"
    assert created.sex == Sex.MALE
    assert created.race == Race.HUMAN
    assert created.profession == Profession.PALADIN
    # Creation start values
    assert created.hp == 150 and created.max_hp == 150
    assert created.food == 150 and created.gold == 150
    # The C64's kit (user ruling 2026-12-04): owned, not readied.
    assert created.weapon == WeaponType.NONE and created.weapons[WeaponType.DAGGER] == 1
    assert created.armor == ArmorType.NONE and created.armors[ArmorType.CLOTH] == 1
    # Portrait field preserved for save compatibility but invisible: the
    # wizard no longer asks, the value stays at its default.
    assert created.portrait_index == 43


def test_roster_screen_delete_requires_confirm(pygame_setup, asset_mgr):
    """[D] on a roster recruit not in a party opens a Y/N confirm gate
    (GBC intro.c:1455-1490 terminatecharacter): nothing is deleted until
    the player answers, and Y confirms the deletion."""
    ariel, bors = _roster_char("Ariel"), _roster_char("Bors")
    scr = RosterScreen(asset_mgr=asset_mgr, roster=[ariel, bors])

    # Press [D]: the confirm gate appears, NOTHING is deleted yet
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    assert scr.text_log.is_waiting_for_input
    assert "Delete" in scr.text_log.current_prompt
    assert len(scr.roster) == 2
    assert scr.roster[0].name == "Ariel"

    # Y confirms: the highlighted character is gone
    scr.text_log.handle_char("Y")
    assert not scr.text_log.is_waiting_for_input
    assert [c.name for c in scr.roster] == ["Bors"]


def test_roster_screen_delete_cancel_keeps_character(pygame_setup, asset_mgr):
    """N or Escape on the confirm gate keeps the character and clears
    the gate (GBC intro.c:1455-1490 terminatecharacter)."""
    for answer_key, unicode in [(pygame.K_n, "N"), (pygame.K_ESCAPE, "")]:
        ariel, bors = _roster_char("Ariel"), _roster_char("Bors")
        scr = RosterScreen(asset_mgr=asset_mgr, roster=[ariel, bors])
        scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
        assert scr.text_log.is_waiting_for_input
        scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=answer_key, unicode=unicode))
        assert not scr.text_log.is_waiting_for_input
        assert [c.name for c in scr.roster] == ["Ariel", "Bors"]


def test_roster_screen_delete_refuses_in_party_member(pygame_setup, asset_mgr):
    """[D] on a character currently in a party refuses outright with an
    "In a party!"-class message: no confirm prompt, no deletion
    (GBC intro.c:1455-1490 terminatecharacter)."""
    ariel, bors = _roster_char("Ariel"), _roster_char("Bors")
    party = Party()
    scr = RosterScreen(party=party, asset_mgr=asset_mgr, roster=[ariel, bors])

    # Ariel (highlighted) joins the party — she stays in the roster too
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert len(scr.party.members) == 1
    assert [c.name for c in scr.roster] == ["Ariel", "Bors"]

    # [D] refuses: message logged, no prompt, character kept
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    assert not scr.text_log.is_waiting_for_input
    assert len(scr.roster) == 2
    assert any("in a party" in msg.lower() for msg in scr.text_log.history)


def test_roster_screen_embark_validation(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    """Verify cannot embark with empty party, but transitions and writes both
    save records when the party is formed."""
    monkeypatch.chdir(tmp_path)
    sm = StateMachine(asset_mgr)
    scr = RosterScreen(
        asset_mgr=asset_mgr, manager=sm, roster=[_roster_char("Ariel"), _roster_char("Bors")]
    )
    sm.push_screen(scr)

    # Empty party embark fails
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert any("Cannot embark" in msg for msg in scr.text_log.history)

    # Form a party from roster-created characters and embark
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert len(scr.party.members) == 2
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))

    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.save_system import SaveSystem

    assert isinstance(sm.current_screen, OverworldScreen)

    loaded = SaveSystem.load_game(tmp_path / "saves" / "party.json")
    assert loaded.members[0].name == "ARIEL"
    saved_roster = SaveSystem.load_roster(tmp_path / "saves" / "roster.json")
    assert [c.name for c in saved_roster] == ["ARIEL", "BORS"]


def test_roster_screen_rendering(pygame_setup, asset_mgr):
    """Verify RosterScreen renders to 320x200 surface without errors."""
    scr = RosterScreen(asset_mgr=asset_mgr)
    surf = pygame.Surface((320, 200))
    scr.render(surf)


def test_roster_rows_follow_lairware_organize_party(pygame_setup):
    """LairWare DrawOrganizeMenu: one row per character, status + race +
    class + sex in words, party members in bold yellow, 20 slots."""
    from py_exodus.constants import Status

    a = Character("Ariel", "F", Race.ELF, Profession.CLERIC)
    b = Character("Bors", "M", Race.DWARF, Profession.FIGHTER)
    b.status = Status.DEAD
    assert RosterScreen.describe(a) == "Elf Cleric Female"
    assert RosterScreen.describe(b) == "Dead Dwarf Fighter Male"
    party = Party(members=[])
    party.add_member(a)
    scr = RosterScreen(party=party, roster=[a, b])
    assert scr._in_party(a) and not scr._in_party(b)
    surf = pygame.Surface((960, 600))
    scr.render(surf)
    # The roster redesign (L&F item 8) replaced LairWare's green bands with
    # one 20-row list: the party member's row carries a "party" chip, the
    # dead one a "dead" tag, and empty rows follow the two characters.
    from py_exodus.ui import roster_view

    drawn = [t for t, _, _ in roster_view.render_roster(surf, scr).log]
    assert drawn.count("party") == 1
    assert "dead" in drawn
    assert drawn.count("·  empty") == 8


def _create(scr, name="NEWBIE"):
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
    for answer in (name, "M", "H", "F", "15", "15", "10", "10"):
        scr.text_log.submit_input(answer)


def test_a_new_adventurer_never_takes_a_party_members_slot(pygame_setup, asset_mgr):
    """A member whose record is missing from the roster still holds its
    slot: a new adventurer given it would pass for that member, could not
    be added or deleted, and was overwritten when the party dispersed."""
    veteran = _roster_char("VETERAN")
    veteran.roster_slot = 1
    veteran.level = 9
    scr = RosterScreen(party=Party(members=[veteran]), asset_mgr=asset_mgr, roster=[])
    _create(scr)
    new = scr.roster[-1]
    assert new.name == "NEWBIE" and new.roster_slot != 1
    assert not scr._in_party(new)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    assert sorted(c.name for c in scr.roster) == ["NEWBIE", "VETERAN"]


def test_renumbering_keeps_good_slots_and_spares_the_partys(pygame_setup):
    from py_exodus.screens.roster_screen import number_roster

    old = _roster_char("OLD")  # from a save without slots
    kept = _roster_char("KEPT")
    kept.roster_slot = 1
    roster = [old, kept]
    number_roster(roster, reserved={2})
    assert kept.roster_slot == 1  # not taken by OLD, which comes first
    assert old.roster_slot == 3  # not the party member's 2


def test_created_and_deleted_adventurers_are_saved_at_once(pygame_setup, asset_mgr):
    from py_exodus.paths import roster_save_path
    from py_exodus.save_system import SaveSystem

    scr = RosterScreen(asset_mgr=asset_mgr, roster=[])
    _create(scr)
    assert [c.name for c in SaveSystem.load_roster(roster_save_path())] == ["NEWBIE"]
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    scr.text_log.submit_input("Y")
    assert SaveSystem.load_roster(roster_save_path()) == []


def test_disperse_says_when_the_roster_cannot_be_saved(pygame_setup, asset_mgr, monkeypatch):
    from py_exodus.save_system import SaveSystem

    hero = _roster_char("HERO")
    scr = RosterScreen(party=Party(members=[hero]), asset_mgr=asset_mgr, roster=[hero])

    def refuse(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(SaveSystem, "save_roster", refuse)
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    log = " ".join(scr.text_log.history)
    assert "could not be saved" in log and "Party dispersed!" not in log


def test_an_unreadable_roster_is_kept_aside_not_overwritten(pygame_setup, asset_mgr, monkeypatch,
                                                            tmp_path, capsys):
    """User 2026-12-09: an unreadable roster file used to open as an empty
    roster that the next save wrote over. It is kept under another name,
    the screen says so, and the error goes to stderr."""
    monkeypatch.setenv("PY_EXODUS_SAVE_DIR", str(tmp_path))
    from py_exodus.paths import roster_save_path

    path = roster_save_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not json", encoding="utf-8")
    scr = RosterScreen(asset_mgr=asset_mgr)
    aside = path.with_name("roster.unreadable.json")
    assert not path.exists() and aside.read_text(encoding="utf-8") == "{ not json"
    assert any("kept as roster.unreadable.json" in line for line in scr.text_log.history)
    assert "could not be read" in capsys.readouterr().err
