"""A damaged roster file does not make the party's save fail."""
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.save_system import sync_roster


def test_a_damaged_roster_is_left_alone_and_nothing_is_raised(tmp_path):
    path = tmp_path / "roster.json"
    path.write_text("{ this is not a roster", encoding="utf-8")
    party = Party()
    hero = Character(name="HERO", hp=100, max_hp=100)
    hero.roster_slot = 1
    party.add_member(hero)
    sync_roster(party, path)  # used to raise, and Q then said "Save failed!"
    assert path.read_text(encoding="utf-8") == "{ this is not a roster"
