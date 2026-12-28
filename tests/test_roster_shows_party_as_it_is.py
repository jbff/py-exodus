"""A roster row of a party member shows the member as the party has them."""
from types import SimpleNamespace

from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.ui import roster_view


def test_a_party_members_row_shows_the_partys_record(pygame_setup):
    then = Character(name="HERO", hp=150, max_hp=150)
    then.roster_slot, then.gold, then.level = 3, 150, 1
    now = Character(name="HERO", hp=40, max_hp=250)
    now.roster_slot, now.gold, now.level = 3, 777, 4
    other = Character(name="HOME", hp=150, max_hp=150)
    other.roster_slot = 5
    party = Party()
    party.add_member(now)
    scr = SimpleNamespace(party=party, roster=[then, other], focus_panel="roster",
                          selected_roster_idx=0, selected_party_idx=0)
    assert roster_view._detail_subject(scr) is now
    assert roster_view.as_in_party(scr, then) is now
    assert roster_view.as_in_party(scr, other) is other
