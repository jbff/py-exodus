"""A party that dies as the fight opens is told how to go on."""
from py_exodus.constants import Status
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.world.loader import MapLoader


def test_a_wipe_by_the_first_rounds_poison_shows_the_prompt(pygame_setup, asset_mgr, monkeypatch):
    import random

    party = Party()
    party.add_member(Character("H0", "M", hp=1, max_hp=100))
    party.members[0].status = Status.POISONED
    for seed in range(1, 40):
        random.seed(seed)
        party.members[0].hp = 1
        party.members[0].status = Status.POISONED
        scr = CombatScreen(
            party=party, combat_map=MapLoader(asset_mgr).load_conflict_map("cnflct_a.json"),
            creature_tile="orc", asset_mgr=asset_mgr, monster_count=1, context_map_id=0,
            encounter_x=3, encounter_y=3,
        )
        scr.on_enter()
        if scr.arena.is_finished:
            break
    assert scr.arena.is_finished and scr.arena.is_defeat
    assert str(list(scr.text_log.history)[-1]) == "Press Enter to continue."
