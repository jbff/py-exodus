"""The --debug F10 cheat menu (grew out of GBC cheat.c:414-825 docheat).

Since 2026-12-02: NOFIGHT (surface and dungeon), NOHURT (also no poison),
FULL MP, SUPPLIES (keys, gems, torches, powder, food) and the one-shot
HEAL ALL. The menu asks again after each answer until Esc.

The cheat state is runtime-only: nothing may reach a ``to_dict()``/save path
(tested below). The ``--debug`` flag parse is factored into
``py_exodus.__main__.parse_args`` so these tests never boot the game loop.
"""
from __future__ import annotations

import dataclasses
import json
from typing import Any

import pygame
import pytest

from py_exodus import debug
from py_exodus.__main__ import parse_args
from py_exodus.assets import AssetManager
from py_exodus.combat.magic import prompt_cast_party
from py_exodus.constants import Profession, Race, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.ui.renderer import can_move_to
from py_exodus.ui.text_log import TextLog
from py_exodus.world.map import GameMap


@pytest.fixture
def text_log() -> TextLog:
    return TextLog(max_lines=100, wrap_width=60)


@pytest.fixture
def cheat_state():
    """Snapshot and restore the module flag + CHEATS singleton around a test."""
    saved = (debug.DEBUG_MODE, dataclasses.replace(debug.CHEATS))
    yield debug.CHEATS
    debug.DEBUG_MODE, state = saved
    for f in dataclasses.fields(debug.CHEATS):
        setattr(debug.CHEATS, f.name, getattr(state, f.name))


@pytest.fixture
def asset_mgr():
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_xml_definitions()
    return am


def make_party() -> Party:
    members = [
        PartyMember(
            Character(
                "Hero",
                "M",
                Race.HUMAN,
                Profession.FIGHTER,
                strength=20,
                dexterity=20,
                hp=100,
            )
        ),
        PartyMember(
            Character(
                "Mage",
                "F",
                Race.ELF,
                Profession.WIZARD,
                strength=15,
                dexterity=20,
                mp=5,
                max_mp=30,
                hp=70,
            )
        ),
    ]
    return Party(members, x=10, y=10, transport=Transport.FOOT)


class TestDebugFlagParse:
    def test_parse_args_debug_flag_sets_true(self) -> None:
        assert parse_args(["--debug"]).debug is True

    def test_parse_args_default_off(self) -> None:
        assert parse_args([]).debug is False

    def test_set_debug_sets_module_flag(self, cheat_state: Any) -> None:
        debug.set_debug(True)
        assert debug.DEBUG_MODE is True
        debug.set_debug(False)
        assert debug.DEBUG_MODE is False


class TestCheatMenu:
    def test_menu_lists_the_five_items(self, text_log: TextLog, cheat_state: Any) -> None:
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log)
        assert text_log.history[-5:] == [
            "1. NOFIGHT - MONSTERS NEVER ATTACK [OFF]",
            "2. NOHURT - HP NEVER DROPS, NO POISON [OFF]",
            "3. FULL MP - MP NEVER DROPS [OFF]",
            "4. SUPPLIES - KEYS GEMS TORCHES POWDER FOOD [OFF]",
            "5. HEAL ALL - REVIVE, CURE, FILL HP AND MP",
        ]
        assert text_log.current_prompt == "Cheat? (1-5, Esc=done):"

    def test_removed_cheats_are_gone(self, text_log: TextLog, cheat_state: Any) -> None:
        """2026-12-02: XRAY, NOBLOCK, NOCLASS, PEER and MAXALL were removed."""
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log)
        blob = "\n".join(text_log.history)
        for label in ("XRAY", "NOBLOCK", "NOCLASS", "PEER", "MAX", "MUSIC", "AUTO WIN"):
            assert label not in blob
        names = {f.name for f in dataclasses.fields(debug.CHEATS)}
        assert names == {"nofight", "nohurt", "full_mp", "supplies"}
        assert not hasattr(debug, "max_all")

    def test_menu_opens_only_in_debug_mode(self, text_log: TextLog, cheat_state: Any) -> None:
        debug.DEBUG_MODE = False
        debug.open_cheat_menu(text_log)
        assert not text_log.is_waiting_for_input
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log)
        assert text_log.is_waiting_for_input

    def test_digit_toggles_then_resets(self, text_log: TextLog, cheat_state: Any) -> None:
        """One menu visit: FULL MP on, then off, echoed each time."""
        assert debug.CHEATS.full_mp is False
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log)
        text_log.submit_input("3")
        assert debug.CHEATS.full_mp is True
        assert text_log.history[-1] == "FULL MP ON"
        assert text_log.is_waiting_for_input  # asks again
        text_log.submit_input("3")
        assert debug.CHEATS.full_mp is False
        assert text_log.history[-1] == "FULL MP OFF"

    def test_several_cheats_in_one_visit_until_esc(
        self, text_log: TextLog, cheat_state: Any
    ) -> None:
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log)
        listed = len(text_log.history)
        for key in ("1", "2", "4"):
            text_log.submit_input(key)
            assert text_log.is_waiting_for_input
        assert debug.active_cheats() == ["NOFIGHT", "NOHURT", "SUPPLIES"]
        echoes = [line for line in text_log.history[listed:] if not line.startswith("Cheat?")]
        assert echoes == ["NOFIGHT ON", "NOHURT ON", "SUPPLIES ON"]
        # The list printed once, not once per answer.
        assert sum("1. NOFIGHT" in line for line in text_log.history) == 1
        text_log.handle_escape()
        assert not text_log.is_waiting_for_input
        assert debug.CHEATS.supplies is True

    def test_escape_cancels_without_change(self, text_log: TextLog, cheat_state: Any) -> None:
        debug.DEBUG_MODE = True
        saved = dataclasses.replace(debug.CHEATS)
        debug.open_cheat_menu(text_log)
        text_log.handle_escape()
        assert not text_log.is_waiting_for_input
        assert debug.CHEATS == saved

    def test_invalid_entry_changes_nothing_and_asks_again(
        self, text_log: TextLog, cheat_state: Any
    ) -> None:
        debug.DEBUG_MODE = True
        party = make_party()
        party.members[0].hp = 1
        saved = dataclasses.replace(debug.CHEATS)
        debug.open_cheat_menu(text_log, party)
        for key in ("0", "6", "M", "X"):
            text_log.submit_input(key)
            assert text_log.is_waiting_for_input
        assert debug.CHEATS == saved
        assert party.members[0].hp == 1


class TestNohurt:
    def test_would_be_fatal_hit_is_fully_ignored(self, cheat_state: Any) -> None:
        pm = PartyMember(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100))
        party = Party([pm], x=10, y=10)
        pm.party = party
        debug.CHEATS.nohurt = True
        assert pm.apply_damage(500, False) is True  # damage "takes place"
        assert pm.character.hp == 100
        assert pm.character.status is not None
        assert pm.is_dead() is False
        # Status untouched (GOOD), no wipe path fired.
        assert party.is_anyone_alive() is True

    def test_without_toggle_fatal_hit_still_kills(self, cheat_state: Any) -> None:
        pm = PartyMember(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100))
        Party([pm], x=10, y=10)
        debug.CHEATS.nohurt = False
        pm.apply_damage(500, True)
        assert pm.is_dead() is True


class TestNoblockRemoved:
    def test_mountain_blocks_with_every_cheat_on(
        self, asset_mgr: AssetManager, cheat_state: Any
    ) -> None:
        """NOBLOCK is gone (2026-12-02): no cheat opens up terrain."""
        grass = asset_mgr.get_tile_by_name("grass")
        mountain = asset_mgr.get_tile_by_name("mountain")
        m = GameMap(
            id=99,
            name="Test",
            width=11,
            height=11,
            border_behavior="fixed",
            no_line_of_sight=False,
            tiles=[grass] * 121,
        )
        m.set_tile(3, 3, mountain)
        for f in dataclasses.fields(debug.CHEATS):
            setattr(debug.CHEATS, f.name, True)
        assert can_move_to(m, 3, 3) is False


class TestNofight:
    @pytest.fixture
    def overworld(self, asset_mgr: AssetManager, monkeypatch: pytest.MonkeyPatch):
        party = make_party()
        o = OverworldScreen(
            party=party,
            map_id=0,
            asset_mgr=asset_mgr,
            start_x=10,
            start_y=10,
            random_encounters=False,
        )
        o._check_moongates = lambda: None  # type: ignore[method-assign]
        return o

    @pytest.fixture
    def combat_trigger(self, monkeypatch: pytest.MonkeyPatch):
        calls: list[tuple[str, dict[str, Any] | None]] = []

        def _capture(self, creature_name: str, creature: dict[str, Any] | None = None) -> None:
            calls.append((creature_name, creature))

        monkeypatch.setattr(OverworldScreen, "_trigger_combat", _capture)
        return calls

    def test_creature_contact_triggers_combat_normally(
        self, overworld: OverworldScreen, combat_trigger: Any, cheat_state: Any
    ) -> None:
        overworld.creatures = [{"tile_name": "orc", "tile": "orc", "x": 11, "y": 10}]
        overworld._update_creatures()
        assert [c[0] for c in combat_trigger] == ["orc"]

    def test_nofight_skips_combat_entry(
        self, overworld: OverworldScreen, combat_trigger: Any, cheat_state: Any
    ) -> None:
        debug.CHEATS.nofight = True
        overworld.creatures = [{"tile_name": "orc", "tile": "orc", "x": 11, "y": 10}]
        overworld._update_creatures()
        assert combat_trigger == []


class TestFullMp:
    def test_cast_prompt_tops_up_caster_mp(self, text_log: TextLog, cheat_state: Any) -> None:
        party = make_party()
        mage = party.members[1]
        assert mage.character.mp == 5
        debug.CHEATS.full_mp = True
        prompt_cast_party(text_log, party)
        text_log.submit_input("2")  # member selection
        assert mage.character.mp == 30

    def test_without_toggle_mp_not_topped_up(self, text_log: TextLog, cheat_state: Any) -> None:
        party = make_party()
        mage = party.members[1]
        prompt_cast_party(text_log, party)
        text_log.submit_input("2")
        assert mage.character.mp == 5


class TestCheatMenuViaF10:
    def test_f10_opens_menu_in_debug_mode(
        self, asset_mgr: AssetManager, cheat_state: Any
    ) -> None:
        debug.DEBUG_MODE = True
        o = OverworldScreen(
            party=make_party(),
            map_id=0,
            asset_mgr=asset_mgr,
            start_x=10,
            start_y=10,
            random_encounters=False,
        )
        o.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F10, unicode=""))
        assert o.text_log.is_waiting_for_input

    def test_f10_is_inert_without_debug(
        self, asset_mgr: AssetManager, cheat_state: Any
    ) -> None:
        debug.DEBUG_MODE = False
        o = OverworldScreen(
            party=make_party(),
            map_id=0,
            asset_mgr=asset_mgr,
            start_x=10,
            start_y=10,
            random_encounters=False,
        )
        saved = dataclasses.replace(debug.CHEATS)
        o.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F10, unicode=""))
        assert o.text_log.is_waiting_for_input is False
        assert debug.CHEATS == saved


class TestCheatNeverSaved:
    """RUNTIME-ONLY: no cheat key may reach any to_dict()/save path."""

    CHEAT_TOKENS = (
        "nofight",
        "nohurt",
        "full_mp",
        "fullmp",
        "supplies",
        "cheat",
        "DEBUG_MODE",
    )

    def test_party_save_dict_carries_no_cheat_keys(self, cheat_state: Any) -> None:
        party = make_party()
        plain = json.dumps(party.to_dict()).lower()
        for token in self.CHEAT_TOKENS:
            assert token not in plain

# --- 2026-12-02 F10 cleanup ---------------------------------------------------


def _grass_map(asset_mgr: AssetManager) -> GameMap:
    grass = asset_mgr.get_tile_by_name("grass")
    return GameMap(
        id=99,
        name="Test",
        width=11,
        height=11,
        border_behavior="fixed",
        no_line_of_sight=False,
        tiles=[grass] * 121,
    )


def _dungeon_map():
    from py_exodus.world.map import DungeonMap, DungeonTile

    dmap = DungeonMap(id=98, name="Test", width=16, height=16, levels=8)
    dmap.tiles = [[[DungeonTile.NOTHING] * 16 for _y in range(16)] for _z in range(8)]
    return dmap


class TestSupplies:
    """SUPPLIES: keys, gems, torches, powder and food never run out; only the
    spend sites check it, so the counts never change either way."""

    def test_key_opens_a_door_and_is_kept(
        self, asset_mgr: AssetManager, cheat_state: Any
    ) -> None:
        from py_exodus.world.doors import unlock_door

        hero = make_party().members[0]
        for keys in (3, 0):
            m = _grass_map(asset_mgr)
            m.set_tile(5, 5, asset_mgr.get_tile_by_name("locked_door"))
            hero.keys = keys
            assert unlock_door(m, 5, 5, hero) is (keys > 0)
            debug.CHEATS.supplies = True
            m.set_tile(5, 5, asset_mgr.get_tile_by_name("locked_door"))
            hero.keys = keys
            assert unlock_door(m, 5, 5, hero) is True
            assert hero.keys == keys
            debug.CHEATS.supplies = False

    @pytest.mark.parametrize("attr", ["gems", "powder", "torches"])
    def test_whose_item_prompt_spends_nothing(
        self, text_log: TextLog, cheat_state: Any, attr: str
    ) -> None:
        from py_exodus.screens.member_prompts import prompt_whose_item

        party = make_party()
        hero = party.members[0]
        setattr(hero, attr, 0)
        spent: list[Any] = []
        debug.CHEATS.supplies = True
        prompt_whose_item(text_log, party, "WHOSE?", attr, spent.append)
        text_log.submit_input("1")
        assert spent == [hero]
        assert getattr(hero, attr) == 0
        setattr(hero, attr, 2)
        prompt_whose_item(text_log, party, "WHOSE?", attr, spent.append)
        text_log.submit_input("1")
        assert getattr(hero, attr) == 2

    def test_dungeon_torch_is_free(self, cheat_state: Any) -> None:
        from py_exodus.world.dungeon import DungeonState

        party = make_party()
        for pm in party.members:
            pm.torches = 0
        state = DungeonState(_dungeon_map(), start_x=4, start_y=4, start_z=0, party=party)
        assert state.ignite() is False
        debug.CHEATS.supplies = True
        assert state.ignite() is True
        assert state.torchtime == 255
        party.members[1].torches = 4
        state.torchtime = 0
        assert state.ignite() is True
        assert party.members[1].torches == 4

    def test_combat_powder_is_free(
        self, asset_mgr: AssetManager, pygame_setup: Any, cheat_state: Any
    ) -> None:
        from py_exodus.aura import AuraType
        from py_exodus.screens.combat_screen import CombatScreen
        from py_exodus.world.loader import MapLoader

        party = make_party()
        for pm in party.members:
            pm.powder = 0
        screen = CombatScreen(
            party=party,
            combat_map=MapLoader(asset_mgr).load_conflict_map("CNFLCT_A.ULT"),
            creature_tile="orc",
            asset_mgr=asset_mgr,
        )
        debug.CHEATS.supplies = True
        screen._negate_time()
        assert party.aura.get_type() == AuraType.QUICKNESS
        assert [pm.powder for pm in party.members] == [0, 0]

    def test_food_is_never_eaten_and_nobody_starves(self, cheat_state: Any) -> None:
        party = make_party()
        for pm in party.members:
            pm.food = 0
            pm.food_tenths = 0
        debug.CHEATS.supplies = True
        for _ in range(40):
            party.age_chars(sosaria=True)
        assert [pm.food for pm in party.members] == [0, 0]
        assert [pm.hp for pm in party.members] == [100, 70]
        party.members[0].food = 50
        for _ in range(40):
            party.age_chars(sosaria=True)
        assert party.members[0].food == 50

    def test_gremlins_take_no_food(self, cheat_state: Any) -> None:
        import random

        from py_exodus.world.dungeon import DungeonState
        from py_exodus.world.map import DungeonTile

        dmap = _dungeon_map()
        dmap.set_tile(4, 3, 0, DungeonTile.GREMLINS)
        party = make_party()
        for pm in party.members:
            pm.food = 150
        debug.CHEATS.supplies = True
        state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party,
                             rng=random.Random(1))
        state.move_forward()
        assert dmap.get_tile(4, 3, 0) == DungeonTile.NOTHING  # the gremlins came
        assert [pm.food for pm in party.members] == [150, 150]

    def test_counts_still_go_down_when_sold(self, cheat_state: Any) -> None:
        """The setters are untouched: selling (or handing over) still takes
        the goods away, so SUPPLIES cannot mint gold."""
        hero = make_party().members[0]
        hero.gems = 5
        debug.CHEATS.supplies = True
        hero.gems -= 5
        assert hero.gems == 0


class TestNohurtPoison:
    def test_turning_nohurt_on_cures_poison(self, text_log: TextLog, cheat_state: Any) -> None:
        from py_exodus.constants import Status

        party = make_party()
        party.members[1].status = Status.POISONED
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log, party)
        text_log.submit_input("2")
        assert debug.CHEATS.nohurt is True
        assert party.members[1].status == Status.GOOD
        text_log.submit_input("2")  # off again: nobody is re-poisoned
        assert debug.CHEATS.nohurt is False
        assert party.members[1].status == Status.GOOD

    def test_combat_and_tile_poison(
        self, monkeypatch: pytest.MonkeyPatch, cheat_state: Any
    ) -> None:
        import random

        from py_exodus.combat import resolver
        from py_exodus.constants import Status, TileEffect
        from py_exodus.world import tile_effects

        monkeypatch.setattr(random, "randint", lambda a, b: a)

        # Sanity: each source poisons without the cheat.
        m = make_party().members[0]
        assert resolver.lw_poison(m) is True and m.status == Status.POISONED
        m = make_party().members[0]
        tile_effects.apply_effect_to_member(m, TileEffect.POISON)
        assert m.status == Status.POISONED

        debug.CHEATS.nohurt = True
        m = make_party().members[0]
        assert resolver.lw_poison(m) is False
        tile_effects.apply_effect_to_member(m, TileEffect.POISON)
        tile_effects.apply_effect_to_member(m, TileEffect.POISONFIELD)
        assert m.status == Status.GOOD

    @pytest.mark.parametrize("trap", [1, 3])  # POISON TRAP!, GAS TRAP!
    def test_chest_traps(
        self, monkeypatch: pytest.MonkeyPatch, cheat_state: Any, trap: int
    ) -> None:
        import random

        from py_exodus.constants import Status
        from py_exodus.world import chests

        monkeypatch.setattr(chests, "steal_disarm_fails", lambda member: True)
        monkeypatch.setattr(random, "randrange", lambda n: 0 if n == 2 else trap)
        party = make_party()
        lines, _ = chests._chest_trap(party, party.members[0])
        assert lines == [("ACID TRAP!", "POISON TRAP!", "BOMB TRAP!", "GAS TRAP!")[trap]]
        assert party.members[0].status == Status.POISONED  # sanity
        debug.CHEATS.nohurt = True
        party = make_party()
        chests._chest_trap(party, party.members[0])
        assert all(pm.status == Status.GOOD for pm in party.members)

    def test_poison_fountain(self, cheat_state: Any) -> None:
        from py_exodus.constants import Status
        from py_exodus.world.dungeon import DungeonState
        from py_exodus.world.map import DungeonTile

        for nohurt, expected in ((False, Status.POISONED), (True, Status.GOOD)):
            debug.CHEATS.nohurt = nohurt
            dmap = _dungeon_map()
            dmap.set_tile(4, 4, 0, DungeonTile.FOUNTAIN_POISON)
            party = make_party()
            state = DungeonState(dmap, start_x=4, start_y=4, start_z=0, party=party)
            state.drink_fountain(0)
            assert party.members[0].status == expected

    def test_poison_bolt(self, monkeypatch: pytest.MonkeyPatch, cheat_state: Any) -> None:
        import random

        from py_exodus.combat import resolver
        from py_exodus.constants import Status
        from py_exodus.entities.defs import CreatureDef

        monkeypatch.setattr(resolver, "lw_monster_hits", lambda *a, **k: True)
        monkeypatch.setattr(resolver, "roll_hit", lambda *a, **k: True)
        monkeypatch.setattr(resolver, "lw_monster_damage", lambda *a, **k: 1)
        monkeypatch.setattr(random, "randrange", lambda *a: 0)
        snake = CreatureDef(id=40, name="Snake", tile="snake1", basehp=48,
                            ranged=True, ranged_hit_tile="poison")
        for nohurt, expected in ((False, Status.POISONED), (True, Status.GOOD)):
            debug.CHEATS.nohurt = nohurt
            target = make_party().members[0]
            resolver.resolve_monster_ranged_attack(snake, target)
            assert target.status == expected


class TestNofightDungeon:
    def test_no_dungeon_encounters(self, cheat_state: Any) -> None:
        import random

        from py_exodus.world.dungeon import DungeonEventType, DungeonState
        from py_exodus.world.map import DungeonTile

        class AlwaysFight(random.Random):
            def randint(self, a, b):  # the encounter roll (a byte) always passes
                return 128 if b == 255 else b

        dmap = _dungeon_map()
        state = DungeonState(dmap, start_x=4, start_y=4, start_z=3, party=make_party(),
                             rng=AlwaysFight(0))
        evt = state._tick_turn()
        assert evt is not None and evt.type == DungeonEventType.COMBAT
        dmap.set_tile(4, 4, 3, DungeonTile.NOTHING)  # the roll's chest
        debug.CHEATS.nofight = True
        for _ in range(20):
            assert state._tick_turn() is None
        assert dmap.get_tile(4, 4, 3) == DungeonTile.NOTHING  # and no chest


class TestHealAll:
    def test_heal_all_revives_cures_and_fills(self, text_log: TextLog, cheat_state: Any) -> None:
        from py_exodus.constants import Status

        party = make_party()
        party.add_member(Character("Ash", "M", Race.HUMAN, Profession.CLERIC, hp=50))
        hero, mage, ash = party.members
        hero.status, hero.hp = Status.DEAD, 0
        mage.status, mage.hp, mage.mp = Status.POISONED, 3, 1
        ash.status, ash.hp = Status.ASHES, 0

        def frozen():
            return [
                (pm.max_hp, pm.max_mp, pm.str, pm.dex, pm.int, pm.wis, pm.level,
                 pm.exp, pm.gold, pm.food, pm.keys, dict(pm.weapons), dict(pm.armors))
                for pm in party.members
            ]

        before = frozen()
        debug.DEBUG_MODE = True
        debug.open_cheat_menu(text_log, party)
        text_log.submit_input("5")
        assert text_log.history[-1] == "HEAL ALL: everyone revived, cured and healed."
        assert text_log.is_waiting_for_input
        for pm in party.members:
            assert pm.status == Status.GOOD
            assert pm.hp == pm.max_hp
            assert pm.mp == pm.max_mp
        assert mage.mp == 30
        assert frozen() == before


class TestBatchRefusesCheats:
    def test_run_seed_refuses_with_any_cheat_on(self, tmp_path: Any, cheat_state: Any) -> None:
        from py_exodus.autoplay.batch import run_seed

        for f in dataclasses.fields(debug.CHEATS):
            setattr(debug.CHEATS, f.name, False)
        debug.assert_no_cheats()  # clean: no error
        debug.CHEATS.supplies = True
        with pytest.raises(RuntimeError, match="SUPPLIES"):
            run_seed(0, tmp_path, max_steps=1)
        assert not list(tmp_path.iterdir())  # no trace was written


class TestCheatsNotInSaveFile:
    def test_save_then_load_neither_stores_nor_restores_cheats(
        self, tmp_path: Any, cheat_state: Any
    ) -> None:
        from py_exodus.save_system import SaveSystem

        for f in dataclasses.fields(debug.CHEATS):
            setattr(debug.CHEATS, f.name, True)
        path = tmp_path / "party.json"
        SaveSystem.save_game(make_party(), path)
        text = path.read_text().lower()
        for token in TestCheatNeverSaved.CHEAT_TOKENS:
            assert token.lower() not in text
        for f in dataclasses.fields(debug.CHEATS):
            setattr(debug.CHEATS, f.name, False)
        SaveSystem.load_game(path)
        assert debug.active_cheats() == []


class TestSuppliesNoOtherLoss:
    """SUPPLIES: food never drops, not even to the surface gremlins or a
    food-stealing monster (2026-12-02)."""

    def test_surface_gremlins_take_no_food(self, cheat_state: Any) -> None:
        from py_exodus.constants import TileEffect
        from py_exodus.world import tile_effects

        hero = make_party().members[0]
        hero.food = 50
        tile_effects.apply_effect_to_member(hero, TileEffect.GREMLINS)
        assert hero.food == 48  # sanity: they eat without the cheat
        debug.CHEATS.supplies = True
        tile_effects.apply_effect_to_member(hero, TileEffect.GREMLINS)
        assert hero.food == 48

    def test_food_thieves_steal_nothing(
        self, monkeypatch: pytest.MonkeyPatch, cheat_state: Any
    ) -> None:
        import random

        from py_exodus.combat import resolver
        from py_exodus.combat.arena import CombatMonster
        from py_exodus.entities.defs import CreatureDef

        monkeypatch.setattr(resolver, "lw_monster_hits", lambda *a, **k: True)
        monkeypatch.setattr(resolver, "lw_monster_damage_roll", lambda *a, **k: 1)
        monkeypatch.setattr(resolver, "lw_monster_damage", lambda *a, **k: 1)
        monkeypatch.setattr(random, "randrange", lambda n: 0 if n == 8 else n - 1)
        muncher = CreatureDef(id=1, name="Muncher", tile="orc", basehp=48, steals="food")
        for supplies, food_after in ((False, 991), (True, 1000)):
            debug.CHEATS.supplies = supplies
            hero = Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=999)
            hero.food = 1000
            res = resolver.resolve_monster_melee_attack(
                monster=CombatMonster(muncher, 0, 0), target_player=hero
            )
            assert hero.food == food_after
            assert res.stolen_food == 1000 - food_after
