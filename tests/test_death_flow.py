"""Party death flow tests.

A fully-dead party must end the game: screens route to the StartScreen with
game-over messaging, combat defeat ends combat as a loss with no auto-revive,
and damage that leaves at least one member alive must NOT transition.
"""
from __future__ import annotations

import pygame
import pytest

from py_exodus.assets import AssetManager
from py_exodus.constants import Direction, Profession, Race, Status, Transport
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.state_machine import StateMachine
from py_exodus.save_system import SaveSystem
from py_exodus.world.map import DungeonMap, DungeonTile


@pytest.fixture
def asset_mgr():
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_definitions()
    return am


@pytest.fixture
def sm(asset_mgr):
    """State machine rooted on its default StartScreen."""
    return StateMachine(asset_mgr)


def single_member_party(hp: int = 100) -> Party:
    party = Party(members=[], x=44, y=20, gold=100, food=400, transport=Transport.FOOT)
    party.add_member(
        Character(
            name="Hero",
            sex="M",
            race=Race.HUMAN,
            profession=Profession.FIGHTER,
            hp=hp,
            max_hp=100,
        )
    )
    return party


class _AlwaysHitRng:
    """Stub RNG whose 1-in-n rolls always succeed."""

    def randrange(self, n: int) -> int:
        return 0


class _GbcPitRng:
    """Stub RNG for the GBC pit-trap rolls (Task 7 deviation).

    randrange(100) always returns 99 so the dex + 25 >= randrange(100) evade
    fails even at the Fighter's default dex 15 (40 < 99); randint(a, b)
    always returns its high bound so the damage roll lands.
    """

    def randrange(self, n: int) -> int:
        return min(99, n - 1)

    def randint(self, low: int, high: int) -> int:
        return high


# --- PartyMember.apply_damage: the one place damage is applied ---


def test_apply_damage_kills_member():
    """A blow past 0 hp sets hp 0 / Status.DEAD."""
    member = PartyMember(
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=5, max_hp=100)
    )
    assert member.apply_damage(6) is True
    assert member.hp == 0
    assert member.status == Status.DEAD


def test_apply_damage_exact_zero_hp_is_dead():
    """LairWare HPSubtract (UltimaMain.c:3254, `if (hp < 1)`): newHp == 0 is
    death too (user ruling Q18). 1 HP lives."""
    member = PartyMember(
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=5, max_hp=100)
    )
    member.apply_damage(5)
    assert member.hp == 0
    assert member.status == Status.DEAD
    survivor = PartyMember(
        Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=5, max_hp=100)
    )
    survivor.apply_damage(4)
    assert survivor.hp == 1
    assert survivor.status == Status.GOOD


def test_apply_damage_raises_on_party_wipe():
    """Non-combat damage killing the last living member raises."""
    party = single_member_party(hp=5)
    with pytest.raises(Exception) as excinfo:
        party.active_member.apply_damage(10)
    assert type(excinfo.value).__name__ == "PartyDeathException"


def test_apply_damage_combat_related_wipe_does_not_raise():
    """Combat-related damage never raises; combat loss routes at combat end."""
    party = single_member_party(hp=5)
    member = party.active_member
    member.apply_damage(10, combat_related_damage=True)
    assert member.status == Status.DEAD
    assert party.is_party_dead()


def test_apply_damage_leaving_one_alive_no_exception():
    """Damage that leaves at least one member alive must not raise or route."""
    party = Party(members=[], gold=0, food=100)
    party.add_member(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100))
    party.add_member(Character("Mage", "F", Race.ELF, Profession.WIZARD, hp=6, max_hp=100))
    mage = party.get_member(1)
    mage.apply_damage(3)
    assert mage.hp == 3
    assert mage.status != Status.DEAD
    assert not party.is_party_dead()


def test_apply_damage_is_noop_on_dead_member():
    """apply_damage returns False for a dead member."""
    party = single_member_party(hp=10)
    hero = party.active_member
    hero.apply_damage(11, combat_related_damage=True)
    assert hero.status == Status.DEAD
    assert hero.apply_damage(5) is False
    assert hero.hp == 0


# --- Combat poison tick (removed) --------------------------------
#
# Combat has no per-round poison tick. The combat-loss → game-over
# routing is locked by tests/test_game_loop.py's defeat tests and the
# poison mechanics live in tests/test_combat_parity.py.


# --- Journey Onward after game over reads the on-disk save, not the dead party ---


def test_game_over_journey_onward_loads_party_from_save(pygame_setup, asset_mgr, monkeypatch, tmp_path):
    """Journey Onward reads the party save from disk. After a game over the
    in-memory (dead) party must be ignored in favor of the save file's
    party state."""
    monkeypatch.chdir(tmp_path)

    saved_party = single_member_party(hp=77)
    SaveSystem.save_game(saved_party, tmp_path / "saves" / "party.json")

    from py_exodus.screens.start import StartScreen

    dead_party = single_member_party(hp=10)
    dead_party.get_member(0).apply_damage(20, combat_related_damage=True)
    assert dead_party.is_party_dead()

    start = StartScreen(party=dead_party, asset_mgr=asset_mgr, game_over=True)
    start._start_journey()

    from py_exodus.screens.overworld import OverworldScreen

    assert isinstance(start.next_screen, OverworldScreen)
    loaded = start.next_screen.party
    assert not loaded.is_party_dead()
    assert loaded.get_member(0).hp == 77
    assert loaded.get_member(0).status != Status.DEAD


def test_game_over_journey_onward_without_save_falls_back_to_roster(pygame_setup, monkeypatch, tmp_path):
    """No valid party record → the roster screen."""
    monkeypatch.chdir(tmp_path)

    from py_exodus.screens.roster_screen import RosterScreen
    from py_exodus.screens.start import StartScreen

    dead_party = single_member_party(hp=10)
    dead_party.get_member(0).apply_damage(20, combat_related_damage=True)

    start = StartScreen(party=dead_party, game_over=True)
    start._start_journey()

    assert isinstance(start.next_screen, RosterScreen)
    assert len(start.next_screen.party.members) == 0


def test_journey_onward_says_when_the_save_cannot_be_read(pygame_setup):
    """A save that will not load opens the roster and says why."""
    from py_exodus.paths import party_save_path
    from py_exodus.screens.roster_screen import RosterScreen
    from py_exodus.screens.start import StartScreen

    path = party_save_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not a save")
    start = StartScreen()
    start._start_journey()
    assert isinstance(start.next_screen, RosterScreen)
    assert any("could not be read" in m for m in start.next_screen.text_log.history)


def test_game_over_manage_party_starts_with_empty_party(
    pygame_setup, asset_mgr, monkeypatch, tmp_path
):
    """Item 43: selecting New Game / Roster after game over must start with an empty party."""
    monkeypatch.chdir(tmp_path)

    from py_exodus.screens.roster_screen import RosterScreen
    from py_exodus.screens.start import StartScreen

    dead_party = single_member_party(hp=10)
    dead_party.get_member(0).apply_damage(20, combat_related_damage=True)
    assert dead_party.is_party_dead()

    start = StartScreen(party=dead_party, asset_mgr=asset_mgr, game_over=True)
    start._new_game()

    assert isinstance(start.next_screen, RosterScreen)
    assert len(start.next_screen.party.members) == 0


def test_journey_onward_with_all_dead_save_opens_the_roster_with_it_formed(
    pygame_setup, asset_mgr, monkeypatch, tmp_path
):
    """Journey Onward never resumes an all-dead save: it opens the roster,
    where the dead party stays formed until dispersed (user 2026-12-09)."""
    monkeypatch.chdir(tmp_path)

    from py_exodus.screens.roster_screen import RosterScreen
    from py_exodus.screens.start import StartScreen

    dead_party = single_member_party(hp=10)
    dead_party.get_member(0).apply_damage(20, combat_related_damage=True)
    assert dead_party.is_party_dead()
    SaveSystem.save_game(dead_party, tmp_path / "saves" / "party.json")

    start = StartScreen(asset_mgr=asset_mgr)
    start._start_journey()

    assert isinstance(start.next_screen, RosterScreen)
    roster = start.next_screen
    assert len(roster.party.members) == 1 and roster.party.is_party_dead()
    assert roster.party_formed
    roster._embark()  # a formed party can't embark: disperse it first
    assert "Party in use! Disperse it first with [X]." in roster.text_log.history
    roster._disperse_party()
    assert roster.party.members == [] and not roster.party_formed


def test_roster_screen_keeps_a_dead_party_formed(
    pygame_setup, asset_mgr, monkeypatch, tmp_path
):
    """User 2026-12-09: a dead party stays formed on the roster screen
    until it is dispersed."""
    monkeypatch.chdir(tmp_path)

    from py_exodus.screens.roster_screen import RosterScreen

    dead_party = single_member_party(hp=10)
    dead_party.get_member(0).apply_damage(20, combat_related_damage=True)
    assert dead_party.is_party_dead()

    scr = RosterScreen(party=dead_party, asset_mgr=asset_mgr)
    assert len(scr.party.members) == 1 and scr.party_formed


def test_journey_onward_without_game_over_reads_disk_save(pygame_setup, monkeypatch, tmp_path):
    """Journey Onward reads the party save from
    disk in every case (never the screen-attached party state)."""
    monkeypatch.chdir(tmp_path)

    from py_exodus.screens.overworld import OverworldScreen
    from py_exodus.screens.start import StartScreen

    attached = single_member_party(hp=64)
    on_disk = single_member_party(hp=91)
    on_disk.get_member(0).name = "Diskhero"
    SaveSystem.save_game(on_disk, tmp_path / "saves" / "party.json")

    start = StartScreen(party=attached, game_over=False)
    start._start_journey()

    assert isinstance(start.next_screen, OverworldScreen)
    assert start.next_screen.party.get_member(0).name == "DISKHERO"
    assert start.next_screen.party.get_member(0).hp == 91


# --- Screen-level game-over routing ---


def test_overworld_starvation_wipe_transitions_to_start_screen(sm, asset_mgr, monkeypatch):
    """A meal crossing at food 0 lands the 5 HP starvation blow
    (USER-DIRECTED GBC-RULES DEVIATION, 2026-11-14, supersedes the
    2026-11-10 per-tick starvation): one surviving member dies → StartScreen
    game over."""
    monkeypatch.setattr("py_exodus.entities.party.random.randint", lambda a, b: 1)
    party = single_member_party(hp=0)
    party.food = 0
    party.moves = 40
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    # No tenths left: the next tick underflows and starves (C64 $7481).
    party.get_member(0).food_tenths = 0
    ow._pass_turn()

    assert party.is_party_dead()
    assert sm.current_screen is not ow
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True
    # A wipe does not revive the party
    assert party.is_party_dead()


def test_overworld_starvation_leaving_survivor_no_transition(sm, asset_mgr, monkeypatch):
    """Damage that leaves one member alive must NOT end the game."""
    monkeypatch.setattr("py_exodus.entities.party.random.randint", lambda a, b: 1)
    party = Party(members=[], gold=0, food=0)
    party.add_member(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100, max_hp=100))
    party.add_member(Character("Mage", "F", Race.ELF, Profession.WIZARD, hp=6, max_hp=100))
    party.moves = 40
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    # Meal-bound starvation (GBC deviation 2026-11-14, supersedes the
    # 2026-11-10 per-turn tick): the crossing lands a single 5 HP blow —
    # the 6-HP Mage survives it at 1.
    for m in party.members:
        m.food = 0
        m.food_tenths = 0
    ow._pass_turn()

    assert not party.is_party_dead()
    assert sm.current_screen is ow
    assert party.get_member(1).hp == 1


def test_town_starvation_wipe_transitions_to_start_screen(sm, asset_mgr, monkeypatch):
    """The town counterpart of the overworld starvation wipe: a food-0
    member passes a turn in town (SPACE; towns eat a tenth of a ration
    every 4th turn) and the MEAL CROSSING lands the 5 HP starvation blow
    (USER-DIRECTED GBC-RULES DEVIATION 2026-11-14, supersedes the 2026-11-10
    per-turn tick), routing the wipe to the StartScreen game over. The"""
    monkeypatch.setattr("py_exodus.entities.party.random.randint", lambda a, b: 1)
    party = single_member_party(hp=1)
    for m in party.members:
        m.food = 0
        m.food_tenths = 0  # first pass crosses → the meal-bound blow fires

    from py_exodus.screens.town import TownScreen

    town = TownScreen(party=party, map_id=1, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(town)

    for _ in range(10):
        town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        if party.is_party_dead():
            break

    assert party.is_party_dead()
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True
    # A wipe does not revive the party
    assert party.is_party_dead()


def test_dungeon_food_zero_never_starves_without_a_crossing(sm, asset_mgr):
    """LairWare EatFood (UltimaMisc.c:1470-1487): food 0 with the fraction
    left does not starve. One dungeon move runs AgeChars (UltimaDngn.c:188;
    the first call acts) and takes a tenth of a ration with some left: no
    underflow, no starvation blow. The
    move counter does not tick per dungeon move."""

    def member(name: str) -> Character:
        char = Character(name, "M", Race.HUMAN, Profession.FIGHTER, hp=6, max_hp=100)
        char.food = 0
        char.food_tenths = 9
        return char

    party = Party(members=[], x=2, y=2, gold=0, food=0, transport=Transport.FOOT)
    party.add_member(member("Hero"))
    party.add_member(member("Mage"))

    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [
                DungeonTile.WALL
                if x == 0 or x == 7 or y == 0 or y == 7
                else DungeonTile.NOTHING
                for x in range(8)
            ]
            for y in range(8)
        ]
        for z in range(8)
    ]
    dungeon = DungeonScreen(party=party, dungeon_map=dmap, start_x=2, start_y=2, start_z=0)
    sm.set_screen(dungeon)

    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

    assert not party.is_party_dead()
    assert sm.current_screen is dungeon
    # No underflow on this move (tenths 9 -> 8, one AgeChars tick) → no
    # 5 HP starvation blow.
    assert party.get_member(1).hp == 6
    assert all(m.food == 0 for m in party.members)
    assert all(m.food_tenths == 8 for m in party.members)


def test_dungeon_starvation_crossing_transitions_to_start_screen(sm, asset_mgr):
    """A dungeon AgeChars tick at food 0 starves the whole party through
    the apply_damage chokepoint, and the screen's post-move check routes the
    wipe (the pit-trap death flow). LairWare EatFood (UltimaMisc.c:1477-1487):
    with no tenths left the tick underflows (C64 $7481), and the 5 HP
    STARVING! blow wipes both hp-4 members."""

    def member(name: str) -> Character:
        char = Character(name, "M", Race.HUMAN, Profession.FIGHTER, hp=4, max_hp=100)
        char.food = 0
        char.food_tenths = 0
        return char

    party = Party(members=[], x=2, y=2, gold=0, food=0, transport=Transport.FOOT)
    party.add_member(member("Hero"))
    party.add_member(member("Mage"))

    dmap = DungeonMap(id=99, name="TestDungeon", width=8, height=8, levels=8)
    dmap.tiles = [
        [
            [
                DungeonTile.WALL
                if x == 0 or x == 7 or y == 0 or y == 7
                else DungeonTile.NOTHING
                for x in range(8)
            ]
            for y in range(8)
        ]
        for z in range(8)
    ]
    dungeon = DungeonScreen(party=party, dungeon_map=dmap, start_x=2, start_y=2, start_z=0)
    sm.set_screen(dungeon)

    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

    assert party.is_party_dead()
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_overworld_chest_acid_trap_wipe_transitions_to_start_screen(sm, asset_mgr, monkeypatch):
    """An acid trap killing a sole party member (Task 1 pipeline) routes to game over.

    USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): the Gas trap poisons
    every living member (GBC menucmd.c:1077-1147) and can no longer wipe
    the party, so the wipe route runs through the Acid trap (opener-only
    FIRE effect, 16 + rand(32)).
    """

    class _FakeRandom:
        # trap hits; the two typing draws (256, 256) are 0: trap #0 = acid;
        # then the evade draw is 255, so it fails (C64 $5B23 -> $5C19)
        _rolls256 = [0, 0, 255, 0x37]  # acid; evade fails; $37 hurts 37 (C64)

        def randrange(self, n: int) -> int:
            if n == 256 and self._rolls256:
                return self._rolls256.pop(0)
            return {2: 0, 100: 99, 101: 50, 4: 0, 256: 255, 7: 0, 50: 0, 8: 0, 32: 31}[n]

    import py_exodus.world.chests as chests_mod

    monkeypatch.setattr(chests_mod, "random", _FakeRandom())

    party = single_member_party(hp=10)
    # G opens the chest at the PARTY'S OWN TILE.
    party.dynamic_objects.append({"tile": "chest", "x": party.x, "y": party.y})
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    from py_exodus.screens.start import StartScreen

    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g, unicode="g"))
    assert ow.text_log.is_waiting_for_input
    ow.text_log.handle_char("1")
    ow.text_log.handle_enter()

    assert any("ACID TRAP!" in line for line in ow.text_log.history)
    assert party.is_party_dead()
    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_dungeon_pit_trap_wipe_transitions_to_start_screen(sm, asset_mgr):
    """A dungeon pit trap killing the whole party routes to game over.

    USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): pit trap dex-evade +
    per-member rnd(level+1)<<3 (GBC dungfunc.c:1190-1232) — a member that
    fails the dex evade takes randint(0, z + 1) << 3; the stubbed RNG fails
    the evade and lands the damage, so the wipe is deterministic.
    """
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    tiles = []
    for z in range(8):
        grid = []
        for y in range(16):
            row = []
            for x in range(16):
                if x == 0 or x == 15 or y == 0 or y == 15:
                    row.append(DungeonTile.WALL)
                else:
                    row.append(DungeonTile.NOTHING)
            grid.append(row)
        tiles.append(grid)
    dmap.tiles = tiles
    dmap.level_texts = ["" for _ in range(8)]
    dmap.set_tile(8, 7, 0, DungeonTile.PIT_TRAP)

    party = single_member_party(hp=5)
    dungeon = DungeonScreen(
        party=party,
        dungeon_map=dmap,
        asset_mgr=asset_mgr,
        start_x=8,
        start_y=8,
        start_dir=Direction.NORTH,
        manager=sm,
    )
    sm.set_screen(dungeon)
    # The evade (dex 15 + 25 < 99) fails and randint(0, 1) == 1 lands
    # (0 + 1) << 3 == 8 damage, killing the 5 hp member → PartyDeathException.
    dungeon.state.rng = _GbcPitRng()

    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

    assert party.is_party_dead()
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_dungeon_fountain_acid_death_transitions_to_start_screen(sm, asset_mgr):
    """Dungeon acid fountain killing the whole party routes to game over."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    tiles = []
    for z in range(8):
        grid = []
        for y in range(16):
            row = []
            for x in range(16):
                if x == 0 or x == 15 or y == 0 or y == 15:
                    row.append(DungeonTile.WALL)
                else:
                    row.append(DungeonTile.NOTHING)
            grid.append(row)
        tiles.append(grid)
    dmap.tiles = tiles
    dmap.level_texts = ["" for _ in range(8)]
    dmap.set_tile(8, 8, 0, DungeonTile.FOUNTAIN_ACID)

    party = single_member_party(hp=10)
    dungeon = DungeonScreen(
        party=party,
        dungeon_map=dmap,
        asset_mgr=asset_mgr,
        start_x=8,
        start_y=8,
        start_dir=Direction.NORTH,
        manager=sm,
    )
    sm.set_screen(dungeon)

    # Any command runs dungeonmech, which asks at the fixture (LW D-12).
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" "))
    assert dungeon.text_log.is_waiting_for_input
    dungeon.text_log.handle_char("1")
    dungeon.text_log.handle_enter()

    assert party.is_party_dead()
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_dungeon_touch_mark_wipe_transitions_to_start_screen(sm, asset_mgr):
    """Item 45: DungeonScreen touch_mark wiping a solo 49-HP member routes to game over."""
    dmap = DungeonMap(id=99, name="TestDungeon", width=16, height=16, levels=8)
    tiles = []
    for z in range(8):
        grid = []
        for y in range(16):
            row = []
            for x in range(16):
                if x == 0 or x == 15 or y == 0 or y == 15:
                    row.append(DungeonTile.WALL)
                else:
                    row.append(DungeonTile.NOTHING)
            grid.append(row)
        tiles.append(grid)
    dmap.tiles = tiles
    dmap.level_texts = ["" for _ in range(8)]
    dmap.set_tile(8, 8, 0, DungeonTile.MARK_KINGS)

    party = single_member_party(hp=49)
    party.members[0].food = 100
    dungeon = DungeonScreen(
        party=party,
        dungeon_map=dmap,
        asset_mgr=asset_mgr,
        start_x=8,
        start_y=8,
        start_dir=Direction.NORTH,
        manager=sm,
    )
    sm.set_screen(dungeon)

    # Any command runs dungeonmech, which asks at the fixture (LW D-12).
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, unicode=" "))
    assert dungeon.text_log.is_waiting_for_input
    dungeon.text_log.handle_char("1")

    assert party.members[0].status == Status.DEAD
    assert party.is_party_dead()
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_town_chest_acid_trap_wipe_transitions_to_start_screen(sm, asset_mgr, monkeypatch):
    """A town chest acid trap killing the sole party member routes to game over.

    USER-DIRECTED GBC-RULES DEVIATION (2026-11-14): the Gas trap poisons
    every living member (GBC menucmd.c:1077-1147) and can no longer wipe
    the party, so the wipe route runs through the Acid trap (opener-only
    FIRE effect, 16 + rand(32)).
    """

    class _FakeRandom:
        _rolls256 = [0, 0, 255, 0x37]  # acid, the evade draw fails, then 37

        def randrange(self, n: int) -> int:
            if n == 256 and self._rolls256:
                return self._rolls256.pop(0)
            return {2: 0, 100: 99, 101: 50, 4: 0, 256: 255, 7: 0, 50: 0, 8: 0, 32: 31}[n]

    import py_exodus.world.chests as chests_mod

    monkeypatch.setattr(chests_mod, "random", _FakeRandom())

    party = single_member_party(hp=10)
    from py_exodus.screens.town import TownScreen

    town = TownScreen(
        party=party, map_id=1, asset_mgr=asset_mgr, start_x=10, start_y=10, manager=sm
    )
    # G opens the chest at the party's own tile: a town chest is a map tile
    # (the party's objects belong to the surface map, user ruling 2026-11-22).
    town.game_map.set_tile(10, 10, asset_mgr.get_tile_by_name("chest"))
    sm.set_screen(town)

    from py_exodus.screens.start import StartScreen

    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g, unicode="g"))
    assert town.text_log.is_waiting_for_input
    town.text_log.handle_char("1")
    town.text_log.handle_enter()

    assert party.is_party_dead()
    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_combat_defeat_transitions_to_start_screen_without_revival(sm, asset_mgr):
    """Combat defeat is a loss: StartScreen game over, no castle
    respawn/revive."""
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_b.json")

    before_map_id = 0
    party = single_member_party(hp=10)
    party.map_id = before_map_id

    combat = CombatScreen(
        party=party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        return_screen=None,
        manager=sm,
    )
    sm.push_screen(combat)

    party.kill_all()
    combat.arena.is_defeat = True
    combat.arena.is_finished = True

    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True
    # No auto-revive and no Castle British warp
    assert party.is_party_dead()
    assert party.map_id == before_map_id
    assert all(m.status == Status.DEAD for m in party.members)


def test_combat_one_hp_stays_in_fight_and_hit_to_zero_ends_game(sm, asset_mgr):
    """1 HP stays alive; a blow to 0 HP kills (LairWare HPSubtract `hp < 1`,
    UltimaMain.c:3254, user ruling Q18) and routes combat defeat to
    StartScreen game over (Item 46)."""
    from py_exodus.screens.start import StartScreen
    from py_exodus.world.loader import MapLoader

    c_map = MapLoader(asset_mgr).load_conflict_map("cnflct_b.json")
    party = single_member_party(hp=5)
    member = party.members[0]

    combat = CombatScreen(
        party=party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        return_screen=None,
        manager=sm,
    )
    sm.push_screen(combat)

    member.apply_damage(4, combat_related_damage=True)
    combat.arena._evaluate_party_status()

    assert member.hp == 1
    assert not member.is_dead()
    assert not combat.arena.is_finished
    assert not combat.arena.is_defeat
    assert combat.arena._is_member_eligible_for_turn(0) is True
    # Still on the board, so monsters still target it (LW
    # FigureNewMonPosition skips only 'D' and 'A').
    assert 0 in combat.arena._board_positions()

    member.apply_damage(1, combat_related_damage=True)
    combat.arena._evaluate_party_status()

    assert member.is_dead()
    assert combat.arena.is_finished
    assert combat.arena.is_defeat

    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True


def test_a_fight_that_cannot_start_is_reported(monkeypatch, capsys):
    """User 2026-12-09: the error is no longer swallowed; the game goes on."""
    from types import SimpleNamespace

    from py_exodus.screens.dungeon_screen import DungeonScreen
    from py_exodus.world import loader

    class _Loader:
        def __init__(self, asset_mgr):
            pass

        def load_conflict_map(self, name):
            raise RuntimeError("no arena")

    monkeypatch.setattr(loader, "MapLoader", _Loader)
    scr = SimpleNamespace(asset_mgr=object())
    DungeonScreen._trigger_combat(scr, "orc")
    err = capsys.readouterr().err
    assert "the fight with orc could not start" in err and "RuntimeError: no arena" in err
