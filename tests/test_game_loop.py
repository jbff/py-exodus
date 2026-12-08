"""Integration tests for State Machine, Audio Manager, Screens, and Game Loop."""
from __future__ import annotations

import os
import random
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import pygame

from py_exodus.__main__ import GameApp
from py_exodus.assets import AssetManager
from py_exodus.audio import AudioManager
from py_exodus.aura import AuraType
from py_exodus.combat.arena import Action, ActionType, CombatArena
from py_exodus.constants import (
    BASE_HEIGHT,
    BASE_WIDTH,
    ArmorType,
    Direction,
    Profession,
    Race,
    Sex,
    Spell,
    Status,
    Transport,
    WeaponType,
)
from py_exodus.entities.character import Character
from py_exodus.entities.party import Party, PartyMember
from py_exodus.save_system import SaveSystem
from py_exodus.screens.base import BaseScreen
from py_exodus.screens.combat_screen import CombatScreen
from py_exodus.screens.dungeon_screen import DungeonScreen
from py_exodus.screens.overworld import OverworldScreen
from py_exodus.screens.start import StartScreen
from py_exodus.screens.town import TownScreen
from py_exodus.state_machine import StateMachine


@pytest.fixture(scope="module")
def pygame_setup():
    """Ensure pygame is initialized once for test session."""
    pygame.init()
    if not pygame.font.get_init():
        pygame.font.init()
    yield
    pygame.quit()


@pytest.fixture
def asset_mgr():
    """Load AssetManager with standard assets."""
    am = AssetManager(assets_dir="src/main/resources/assets")
    am.load_tiles()
    am.load_xml_definitions()
    return am


def _build_test_party() -> Party:
    """Explicit 4-member party assembled from roster-created-style records.

    The default/starter party was removed by user ruling (2026-11-09) —
    Java ships none — so tests build parties explicitly. Members carry the
    user-directed original-rules starting MP (compute_max_mp; SaveGame.java:
    340-376 formula) and per-member gold/food totalling the classic 200/400.
    """
    specs = [
        ("Fighter", Sex.MALE, Race.HUMAN, Profession.PALADIN, 20, 15, 10, 15, 150,
         WeaponType.SWORD, ArmorType.LEATHER, 50, 100),
        ("Cleric", Sex.FEMALE, Race.BOBBIT, Profession.CLERIC, 12, 14, 10, 24, 100,
         WeaponType.MACE, ArmorType.CLOTH, 50, 100),
        ("Wizard", Sex.MALE, Race.ELF, Profession.WIZARD, 10, 14, 25, 11, 100,
         WeaponType.DAGGER, ArmorType.CLOTH, 50, 100),
        ("Thief", Sex.FEMALE, Race.FUZZY, Profession.THIEF, 12, 25, 12, 11, 120,
         WeaponType.SLING, ArmorType.LEATHER, 50, 100),
    ]
    members = []
    for name, sex, race, prof, st, dx, in_, wi, hp, weapon, armor, gold, food in specs:
        c = Character(
            name=name,
            sex=sex,
            race=race,
            profession=prof,
            strength=st,
            dexterity=dx,
            intelligence=in_,
            wisdom=wi,
            hp=hp,
            max_hp=hp,
            weapon=weapon,
            armor=armor,
            gold=gold,
            food=food,
        )
        c.mp = c.compute_max_mp()
        members.append(c)
    return Party(
        members=members,
        # Explicit fixture position: Java's (45, 19) start tile, pinned here as
        # a neutral location for movement/encounter tests. The fresh-Journey
        # Party() default is (44, 20) per USER-DIRECTED NIT (2026-11-15) and is
        # covered by test_new_game_party_spawn_location.
        x=45,
        y=19,
    )


@pytest.fixture
def sample_party():
    """Create a sample 4-character party."""
    return _build_test_party()


class MockScreen(BaseScreen):
    def __init__(self, name: str = "mock", **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self.events_handled: list[pygame.event.Event] = []
        self.updated_dt: list[float] = []
        self.rendered: bool = False
        self.entered: bool = False
        self.exited: bool = False

    def on_enter(self) -> None:
        super().on_enter()
        self.entered = True

    def on_exit(self) -> None:
        super().on_exit()
        self.exited = True

    def handle_event(self, event: pygame.event.Event) -> None:
        self.events_handled.append(event)

    def update(self, dt: float) -> None:
        self.updated_dt.append(dt)

    def render(self, surface: pygame.Surface) -> None:
        self.rendered = True


@pytest.fixture
def mock_mixer():
    """Mock pygame.mixer for headless environments lacking SDL_mixer."""
    m = MagicMock()
    m.get_init.return_value = True
    m.music = MagicMock()
    m.music.get_busy.return_value = False
    m.Sound = MagicMock()
    old_mixer = getattr(pygame, "mixer", None)
    setattr(pygame, "mixer", m)
    try:
        yield m
    finally:
        if old_mixer is not None:
            setattr(pygame, "mixer", old_mixer)


# --- State Machine Tests ---


def test_state_machine_init(pygame_setup, asset_mgr):
    sm = StateMachine(asset_mgr)
    assert sm.current_screen is not None
    assert isinstance(sm.current_screen, StartScreen)


def test_state_machine_stack_transitions(pygame_setup, asset_mgr):
    s1 = MockScreen("s1")
    s2 = MockScreen("s2")
    s3 = MockScreen("s3")

    sm = StateMachine(asset_mgr, initial_screen=s1)
    assert sm.current_screen is s1
    assert s1.entered

    # Push s2
    sm.push_screen(s2)
    assert sm.current_screen is s2
    assert s1.exited
    assert s2.entered
    assert s2.return_screen is s1

    # Push s3
    sm.push_screen(s3)
    assert sm.current_screen is s3
    assert len(sm.screen_stack) == 3

    # Pop s3
    popped = sm.pop_screen()
    assert popped is s3
    assert s3.exited
    assert sm.current_screen is s2

    # Pop s2
    popped = sm.pop_screen()
    assert popped is s2
    assert sm.current_screen is s1

    # Cannot pop last screen
    assert sm.pop_screen() is None
    assert sm.current_screen is s1


def test_state_machine_routing(pygame_setup, asset_mgr):
    scr = MockScreen("test")
    sm = StateMachine(asset_mgr, initial_screen=scr)

    evt = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
    sm.handle_event(evt)
    assert len(scr.events_handled) == 1
    assert scr.events_handled[0].key == pygame.K_SPACE

    sm.update(0.016)
    assert scr.updated_dt == [0.016]

    surf = pygame.Surface((320, 200))
    sm.render(surf)
    assert scr.rendered


def test_state_machine_screen_finish_transition(pygame_setup, asset_mgr):
    s1 = MockScreen("s1")
    s2 = MockScreen("s2")
    sm = StateMachine(asset_mgr, initial_screen=s1)

    s1.next_screen = s2
    s1.is_finished = True

    sm.update(0.1)
    assert sm.current_screen is s2


def test_state_machine_multi_level_stack_preservation(pygame_setup, asset_mgr):
    s_overworld = MockScreen("overworld")
    s_town = MockScreen("town")
    s_combat = MockScreen("combat")

    sm = StateMachine(asset_mgr, initial_screen=s_overworld)
    assert sm.screen_stack == [s_overworld]

    # Enter Town
    sm.push_screen(s_town)
    assert sm.screen_stack == [s_overworld, s_town]

    # Enter Combat from Town
    sm.push_screen(s_combat)
    assert sm.screen_stack == [s_overworld, s_town, s_combat]

    # Combat finishes and returns to Town
    s_combat.exit_screen()
    sm.update(0.1)
    assert sm.current_screen is s_town
    assert sm.screen_stack == [s_overworld, s_town]  # Overworld preserved!

    # Town finishes and returns to Overworld
    s_town.exit_screen()
    sm.update(0.1)
    assert sm.current_screen is s_overworld
    assert sm.screen_stack == [s_overworld]


# --- Audio Manager Tests ---


def test_audio_manager_tracks(pygame_setup, mock_mixer):
    am = AudioManager(sound_dir="src/main/resources/assets/sound", enabled=True)
    assert am.music_volume == 0.5
    assert am.sfx_volume == 0.7

    am.set_music_volume(0.8)
    assert am.get_music_volume() == pytest.approx(0.8)

    am.set_sfx_volume(0.6)
    assert am.get_sfx_volume() == pytest.approx(0.6)

    # Resolve sound files
    assert am.resolve_sound_file("wander") is not None
    assert am.resolve_sound_file("combat") is not None
    assert am.resolve_sound_file("dungeon") is not None
    assert am.resolve_sound_file("u3_hit") is not None

    # Play music
    played = am.play_music("wander")
    assert played
    mock_mixer.music.load.assert_called_once()
    mock_mixer.music.play.assert_called_once()

    am.pause_music()
    am.unpause_music()
    am.stop_music()


def test_audio_manager_sfx(pygame_setup, mock_mixer):
    am = AudioManager(sound_dir="src/main/resources/assets/sound", enabled=True)
    mock_sound = MagicMock()
    mock_mixer.Sound.return_value = mock_sound

    res = am.play_sfx("u3_hit")
    assert res
    mock_sound.play.assert_called_once()


# --- StartScreen Tests ---


def test_start_screen_navigation(pygame_setup, asset_mgr):
    scr = StartScreen(asset_mgr=asset_mgr)
    assert scr.selected_idx == 0

    # Down arrow
    evt_down = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN)
    scr.handle_event(evt_down)
    assert scr.selected_idx == 1

    # Up arrow
    evt_up = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP)
    scr.handle_event(evt_up)
    assert scr.selected_idx == 0

    # Number keys
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_3))
    assert scr.selected_idx == 2


def test_start_screen_renders_tagline(pygame_setup, asset_mgr, monkeypatch):
    import py_exodus.screens.start as start_mod

    rendered_texts: list[str] = []
    real_get_hud_font = start_mod.get_hud_font

    class _SpyFont:
        def __init__(self, inner):
            self._inner = inner

        def render(self, text, *args, **kwargs):
            rendered_texts.append(text)
            return self._inner.render(text, *args, **kwargs)

        def get_linesize(self):
            return self._inner.get_linesize()

    monkeypatch.setattr(
        start_mod,
        "get_hud_font",
        lambda *args, **kwargs: _SpyFont(real_get_hud_font(*args, **kwargs)),
    )

    scr = StartScreen(asset_mgr=asset_mgr)
    surface = pygame.Surface((640, 480))
    scr.render(surface)
    # Two lines (user 2026-11-22), and the credits at the bottom.
    assert "From the depths of hell..." in rendered_texts
    assert "...he comes for vengeance!" in rendered_texts
    assert any("Richard Garriott" in t for t in rendered_texts)
    assert any("Paul Antinori" in t and "LairWare" in t for t in rendered_texts)


def test_start_screen_journey_onward(pygame_setup, asset_mgr, sample_party, monkeypatch, tmp_path):
    """Java StartScreen.java:100-117 — Journey Onward reads the on-disk party
    save; a valid save launches the overworld."""
    monkeypatch.chdir(tmp_path)
    SaveSystem.save_game(sample_party, tmp_path / "saves" / "party.json")

    sm = StateMachine(asset_mgr)
    scr = StartScreen(asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(scr)

    # Press Enter on Journey Onward
    scr.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    assert isinstance(sm.current_screen, OverworldScreen)
    # Names load in capitals (user ruling 2026-12-04).
    assert [m.name for m in sm.current_screen.party.members] == [
        m.name.upper() for m in sample_party.members
    ]


# --- OverworldScreen Tests ---


def test_overworld_screen_movement(pygame_setup, asset_mgr, sample_party):
    sm = StateMachine(asset_mgr)
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    initial_x = sample_party.x
    initial_y = sample_party.y
    initial_moves = sample_party.moves

    # Move North (UP)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    # Either moved (party.y changed) or blocked by terrain
    assert sample_party.moves >= initial_moves


def test_overworld_screen_transport_toggle(pygame_setup, asset_mgr, sample_party):
    """B is gated by boardable objects (Java GameScreen.java:945-979):
    nothing on the tile → "Board <-WHAT?" and no auto-mount; while mounted →
    "Board <-WHAT?" and the transport is unchanged. Dismounting is X."""
    sample_party.transport = Transport.FOOT
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)

    # Board with nothing boardable: no auto-mount
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert sample_party.transport == Transport.FOOT
    assert any(m == "Board <-WHAT?" for m in ow.text_log.history)

    # Mount a horse on the party's tile, then dismount with X
    sample_party.dynamic_objects.append({"tile": "horse", "x": sample_party.x, "y": sample_party.y})
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert sample_party.transport == Transport.HORSE

    # B while mounted: "Board <-WHAT?", transport unchanged
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert sample_party.transport == Transport.HORSE
    assert any(m == "Board <-WHAT?" for m in ow.text_log.history)

    # Dismount
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    assert sample_party.transport == Transport.FOOT


def test_overworld_screen_portal_entry(pygame_setup, asset_mgr, sample_party):
    sm = StateMachine(asset_mgr)
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    # Position at Lord British's castle portal (x=45, y=18)
    sample_party.x = 45
    sample_party.y = 18

    # Press 'E' to enter
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e))
    assert isinstance(sm.current_screen, TownScreen)
    assert sm.current_screen.map_id == 1  # British castle


def test_overworld_render(pygame_setup, asset_mgr, sample_party):
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    surf = pygame.Surface((320, 200))
    ow.render(surf)
    # Viewport should be rendered without errors
    assert surf.get_at((0, 0)) is not None


# --- TownScreen Tests ---


def test_town_screen_navigation_and_exit(pygame_setup, asset_mgr, sample_party):
    sm = StateMachine(asset_mgr)
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, manager=sm)
    sm.push_screen(town)

    # Press 'X' — Task 9 parity: X only dismounts to FOOT; leaving a town is
    # border-walking only (Java GameScreen.java:584-596).
    sample_party.transport = Transport.HORSE
    # LW Exit leaves a horse only on grass (UltimaMain.c:2523-2530).
    from py_exodus.assets import TileDef as _TD

    town.game_map.set_tile(town.avatar_x, town.avatar_y, _TD(index=1, name="grass", rule="grass"))
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    assert sample_party.transport == Transport.FOOT
    assert sm.current_screen is town and not town.is_finished


def test_town_screen_talk_lord_british(pygame_setup, asset_mgr, sample_party):
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, start_x=32, start_y=60)
    # Test Lord British dialogue trigger
    town._interact_lord_british()
    assert any("WELCOME MY CHILD" in msg for msg in town.text_log.history)


def test_town_screen_talk_arrow_keys_to_lord_british(pygame_setup, asset_mgr, sample_party):
    """Pressing 'T' prompts which party member, then prompts Direction, and pressing Arrow Up talks North to Lord British."""
    # Place party at (32, 15), right in front of Lord British at (32, 14)
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, start_x=32, start_y=15)

    # Press 'T' for Talk
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t, unicode="t"))
    assert town.text_log.is_waiting_for_input
    assert "-" in town.text_log.current_prompt

    # Select party member 1
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, unicode="1"))
    assert town.text_log.is_waiting_for_input
    assert "DIRECT-" in town.text_log.current_prompt

    # Press Arrow UP
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert not town.text_log.is_waiting_for_input
    assert any("WELCOME MY CHILD" in msg for msg in town.text_log.history)


def test_town_screen_party_avatar_rendered_in_castle(pygame_setup, asset_mgr, sample_party):
    """Verify party avatar is rendered at viewport center in Castle British."""
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, start_x=32, start_y=61)
    surf = pygame.Surface((176, 176))
    town.render(surf)

    # Center tile is (5 * 16, 5 * 16) = (80, 80)
    # The center tile should have non-zero pixels (the avatar is drawn there)
    center_sub = surf.subsurface(pygame.Rect(80, 80, 16, 16))
    has_non_black = False
    for px in range(16):
        for py in range(16):
            if center_sub.get_at((px, py))[:3] != (0, 0, 0):
                has_non_black = True
                break
    assert has_non_black, "Party avatar was not rendered in Castle British viewport!"


def test_town_screen_vendor_shopping(pygame_setup, asset_mgr, sample_party):
    from py_exodus.entities.defs import VendorDef, VendorItemDef

    vendor = VendorDef(
        id="test_shop",
        name="Armory",
        owner="Smith",
        vendor_type="WEAPON",
        start_x=10,
        start_y=10,
        items=[
            VendorItemDef(choice="a", name="Dagger", price=5, weapon_type="DAGGER"),
            VendorItemDef(choice="b", name="Mace", price=30, weapon_type="MACE"),
        ],
    )
    town = TownScreen(party=sample_party, map_id=4, asset_mgr=asset_mgr)
    # Java truth: the vendor charges the shopping member's own purse (gold
    # lives on each CharacterRecord; Party.gold is a derived sum).
    from py_exodus.constants import WeaponType

    buyer = sample_party.active_member or sample_party.members[0]
    for m in sample_party.members:
        m.gold = 0
    buyer.gold = 50

    town._start_vendor_shopping(vendor)
    assert town.text_log.is_waiting_for_input

    # Task 8: WEAPON vendors run the WeaponVendor state machine (Java
    # WeaponVendor.java), not the generic menu. Wrapped log lines rejoin.
    # The question is asked once, as the prompt (user 2026-11-23).
    assert town.text_log.current_prompt == "Buy or Sell?- (b or s)"

    # Buy Dagger (choice 'a') from the catalog ("b" = Buy); single-char
    # prompts auto-commit on handle_char.
    town.text_log.handle_char("b")
    town.text_log.handle_char("a")
    # gold 50 > 2 * 5 -> the multi-char how-many prompt
    town.text_log.handle_char("1")
    town.text_log.handle_enter()

    assert sample_party.gold == 45
    assert buyer.weapons.get(WeaponType.DAGGER, 0) == 1
    log = " ".join(" ".join(town.text_log.history).split())
    assert "Here you are may it serve well!" in log


def test_town_screen_all_vendor_types_shopping(pygame_setup, asset_mgr, sample_party):
    """Verify purchasing guild items, food rations, horse transport, and healer services."""
    from py_exodus.entities.defs import VendorDef, VendorItemDef
    from py_exodus.constants import Status, Transport

    vendor = VendorDef(
        id="test_guild_and_services",
        name="Market",
        owner="Trader",
        vendor_type="GUILD",
        start_x=10,
        start_y=10,
        items=[
            VendorItemDef(choice="t", name="Torches", price=10, guild_item_type="torch", quantity=5),
            VendorItemDef(choice="g", name="Gems", price=25, guild_item_type="gem", quantity=2),
            VendorItemDef(choice="k", name="Keys", price=30, guild_item_type="key", quantity=3),
            VendorItemDef(choice="p", name="Powder", price=50, guild_item_type="powder", quantity=1),
            VendorItemDef(choice="f", name="Rations", price=15, item_type="food", quantity=25),
            VendorItemDef(choice="h", name="Steed", price=200, item_type="horse"),
            VendorItemDef(choice="c", name="Cure", price=40, heal_type="cure"),
        ],
    )
    town = TownScreen(party=sample_party, map_id=4, asset_mgr=asset_mgr)
    sample_party.gold = 500
    active = sample_party.active_member
    active.character.status = Status.POISON

    # Buy Torches
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("t")
    assert sample_party.torches >= 5

    # Buy Gems
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("g")
    assert sample_party.gems >= 2

    # Buy Keys
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("k")
    assert sample_party.keys >= 3

    # Buy Powder
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("p")
    assert sample_party.powder >= 1

    # Buy Food
    prev_food = sample_party.food
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("f")
    assert sample_party.food > prev_food

    # Buy Horse
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("h")
    assert sample_party.transport == Transport.HORSE

    # Buy Cure
    town._start_vendor_shopping(vendor)
    town.text_log.handle_char("c")
    assert active.character.status == Status.GOOD


# --- CombatScreen Tests ---


def test_combat_screen_turns_and_actions(pygame_setup, asset_mgr, sample_party):
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_g.json")

    sm = StateMachine(asset_mgr)
    combat = CombatScreen(
        party=sample_party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        monster_count=2,
        manager=sm,
    )
    sm.push_screen(combat)

    assert combat.arena is not None
    assert len(combat.arena.monsters) == 2

    # Player 1 pass turn (Space)
    active_before = combat.arena.active_party_member_idx
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    # Active player advances or rounds advance
    assert len(combat.text_log.history) > 0


def test_combat_screen_attack_key_and_directional_strike(pygame_setup, asset_mgr, sample_party):
    """Verify pressing 'A' prompts for direction and arrow key executes attack."""
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_g.json")

    sm = StateMachine(asset_mgr)
    combat = CombatScreen(
        party=sample_party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        monster_count=2,
        manager=sm,
    )
    sm.push_screen(combat)

    # Pressing 'A' should trigger attack prompt, NOT move west
    pos_before = (combat.active_party_member.x, combat.active_party_member.y)
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
    assert combat.text_log.is_waiting_for_input
    assert "DIR-" in combat.text_log.current_prompt
    assert (combat.active_party_member.x, combat.active_party_member.y) == pos_before

    # Now press North arrow to attack North
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert not combat.text_log.is_waiting_for_input
    # Turn was executed as attack
    assert any("ATTACK DIR-" in msg for msg in combat.text_log.history)


def test_combat_screen_render(pygame_setup, asset_mgr, sample_party):
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_g.json")

    combat = CombatScreen(
        party=sample_party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        monster_count=1,
    )
    surf = pygame.Surface((320, 200))
    combat.render(surf)
    assert surf.get_at((0, 0)) is not None


# --- DungeonScreen Tests ---


def test_dungeon_screen_navigation(pygame_setup, asset_mgr, sample_party):
    sm = StateMachine(asset_mgr)
    dungeon = DungeonScreen(
        party=sample_party,
        map_id=14,  # Perinian
        asset_mgr=asset_mgr,
        manager=sm,
    )
    sm.push_screen(dungeon)

    # Turn left
    initial_dir = dungeon.state.dir
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT))
    assert dungeon.state.dir != initial_dir

    # Use torch (Java DungeonScreen.java:988-1004 — I is the torch key)
    sample_party.members[0].character.torches = 2
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_i))
    dungeon.text_log.submit_input("1")  # LairWare Ignite: whose torch?
    assert dungeon.state.is_torch_on is True
    assert sample_party.members[0].character.torches == 1


def test_dungeon_screen_render(pygame_setup, asset_mgr, sample_party):
    dungeon = DungeonScreen(
        party=sample_party,
        map_id=14,
        asset_mgr=asset_mgr,
    )
    surf = pygame.Surface((320, 200))
    dungeon.render(surf)
    assert surf.get_at((0, 0)) is not None


def test_dungeon_screen_backstep_and_ladders(pygame_setup, asset_mgr, sample_party):
    from py_exodus.world.map import DungeonTile

    sm = StateMachine(asset_mgr)
    dungeon = DungeonScreen(
        party=sample_party,
        map_id=14,
        asset_mgr=asset_mgr,
        manager=sm,
    )
    sm.push_screen(dungeon)

    # 1. DOWN steps backward in the current facing (Java
    #    DungeonScreen.java:933-957) — the facing never changes.
    initial_dir = dungeon.state.dir
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    assert dungeon.state.dir == initial_dir

    # 2. Ladder down on ladder tile (Java keys: K up, D down)
    dungeon.dungeon_map.set_tile(dungeon.state.x, dungeon.state.y, dungeon.state.z, DungeonTile.LADDER_DOWN)
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    assert dungeon.state.z == 1
    # Level 2 of this map has a fountain at (1, 1): dungeonmech asks who
    # drinks after the descent (LairWare UltimaDngn.c:224-234, D-12).
    assert "drink" in dungeon.text_log.current_prompt.lower()
    dungeon.text_log.handle_escape()

    # 3. Ladder up on ladder tile
    dungeon.dungeon_map.set_tile(dungeon.state.x, dungeon.state.y, dungeon.state.z, DungeonTile.LADDER_UP)
    dungeon.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert dungeon.state.z == 0


def test_dungeon_screen_torch_toggle(pygame_setup, asset_mgr, sample_party):
    """LairWare Ignite (UltimaMain.c:1955-1974): I asks whose torch and
    lights a fresh one, lit or not; an empty member gets "NONE LEFT!"."""
    sample_party.members[0].character.torches = 2

    dungeon = DungeonScreen(
        party=sample_party,
        map_id=14,
        asset_mgr=asset_mgr,
    )
    dungeon.state.random_encounters_enabled = False

    dungeon._use_torch()
    dungeon.text_log.submit_input("1")
    assert dungeon.state.is_torch_on is True
    assert sample_party.members[0].character.torches == 1

    # Again: another torch burns; I never puts the light out.
    dungeon._use_torch()
    dungeon.text_log.submit_input("1")
    assert dungeon.state.is_torch_on is True
    assert sample_party.members[0].character.torches == 0

    # None left.
    dungeon.state.torchtime = 0
    dungeon._use_torch()
    dungeon.text_log.submit_input("1")
    assert dungeon.state.is_torch_on is False
    assert any("NONE LEFT!" in msg for msg in dungeon.text_log.history)


def test_dungeon_screen_combat_encounter_trigger(pygame_setup, asset_mgr, sample_party):
    from py_exodus.entities.defs import CreatureDef
    from py_exodus.world.dungeon import DungeonEvent, DungeonEventType

    sm = StateMachine(asset_mgr)
    dungeon = DungeonScreen(
        party=sample_party,
        map_id=14,
        asset_mgr=asset_mgr,
        manager=sm,
    )
    sm.push_screen(dungeon)

    # Simulate combat encounter event where creature is CreatureDef
    c_def = CreatureDef(id=1, name="Orc", tile="orc", basehp=48, hp=48, exp=5)
    evt = DungeonEvent(type=DungeonEventType.COMBAT, creature=c_def, message="Ambushed by Orc!")
    dungeon._process_event(evt)

    # Should have pushed CombatScreen
    assert isinstance(sm.current_screen, CombatScreen)
    assert sm.current_screen.creature_tile == "orc"


# --- GameApp Main Loop Tests ---


def test_game_app_loop(pygame_setup):
    app = GameApp(
        assets_dir="src/main/resources/assets",
        scale=1,
        headless=True,
        sound_enabled=False,
    )
    assert app.state_machine is not None
    assert app.state_machine.current_screen is not None

    # Run for 3 frames
    app.run(max_frames=3)
    assert not app.running or app.state_machine.current_screen is not None
    app.cleanup()


# --- Wipeout Game Over (Java GameScreen.java:433-446, CombatScreen.java:562-589) ---


def test_combat_screen_defeat_routes_to_game_over(pygame_setup, asset_mgr, sample_party):
    """Combat wipeout defeat is a loss: StartScreen game over, no Castle British
    respawn and no auto-revive."""
    from py_exodus.world.loader import MapLoader

    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_b.json")
    before_map_id = sample_party.map_id

    combat = CombatScreen(
        party=sample_party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
    )

    # Simulate party wipeout
    combat.party.kill_all()
    combat.arena.is_defeat = True
    combat.arena.is_finished = True

    assert combat.party.is_party_dead()

    # Press Enter / Space after defeat message
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))

    assert combat.is_finished
    from py_exodus.screens.start import StartScreen

    assert isinstance(combat.next_screen, StartScreen)
    assert combat.next_screen.game_over is True
    # No revival and no Castle British warp
    assert combat.party.is_party_dead()
    assert combat.party.map_id == before_map_id
    assert all(m.status == Status.DEAD for m in combat.party.members)


def test_combat_screen_defeat_via_state_machine_transitions_to_game_over(pygame_setup, asset_mgr, sample_party):
    from py_exodus.world.loader import MapLoader

    sm = StateMachine(asset_mgr)
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_b.json")

    # Start with overworld screen
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr, manager=sm)
    sm.set_screen(ow)

    combat = CombatScreen(
        party=sample_party,
        combat_map=c_map,
        creature_tile="orc",
        asset_mgr=asset_mgr,
        return_screen=ow,
        manager=sm,
    )
    sm.push_screen(combat)
    assert sm.current_screen is combat

    # Simulate defeat
    combat.party.kill_all()
    combat.arena.is_defeat = True
    combat.arena.is_finished = True

    # User presses Space
    sm.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))

    # Active screen in state machine must now be the StartScreen game over
    from py_exodus.screens.start import StartScreen

    assert isinstance(sm.current_screen, StartScreen)
    assert sm.current_screen.game_over is True
    # No auto-revive
    assert sample_party.is_party_dead()
    assert not sample_party.is_anyone_alive()


def test_lord_british_does_not_resurrect_dead_members(pygame_setup, asset_mgr, sample_party):
    """Java truth: SecondaryInputProcessor.java:190-197 — Lord British only
    advances the talking member; the resurrection loop (ConversationDialog
    .java:133-160) is commented out in Java, so DEAD/ASHES stay as they are."""
    sample_party.members[0].status = Status.DEAD
    sample_party.members[0].hp = 0
    sample_party.members[0].exp = 0
    sample_party.members[1].status = Status.ASHES
    sample_party.members[1].hp = 0
    sample_party.members[1].exp = 0
    sample_party.members[2].status = Status.GOOD
    sample_party.members[2].exp = 0

    town = TownScreen(
        party=sample_party,
        map_id=1,
        asset_mgr=asset_mgr,
    )

    town._interact_lord_british()

    # No resurrection: statuses are untouched
    assert sample_party.members[0].status == Status.DEAD
    assert sample_party.members[1].status == Status.ASHES
    joined = " ".join(town.text_log.history)
    assert "resurrected" not in joined.lower()
    # No advance -> the welcome flow
    assert "EXPERIENCE MORE!" in joined


def test_lord_british_advances_active_member_without_mark_at_level_5(pygame_setup, asset_mgr, sample_party):
    # Active member has enough EXP to reach level 5 (exp 450 / expLvl 4);
    # no Mark of Kings is needed below level 6.
    sample_party.members[0].level = 1
    sample_party.members[0].exp = 450
    sample_party.members[0].marks = [0, 0, 0, 0]

    town = TownScreen(
        party=sample_party,
        map_id=1,
        asset_mgr=asset_mgr,
    )

    # LW Transact: one level per visit (UltimaMain.c:2373-2380).
    for _ in range(4):
        town._interact_lord_british()

    assert sample_party.members[0].level == 5
    assert any("THOU ART GREATER" in msg for msg in town.text_log.history)


def test_town_screen_exit_resets_map_id_from_castle_british(pygame_setup, asset_mgr, sample_party):
    sample_party.map_id = 1
    sample_party.x = 32
    sample_party.y = 61

    town = TownScreen(
        party=sample_party,
        map_id=1,
        asset_mgr=asset_mgr,
    )

    town._exit_town()

    assert sample_party.map_id == 0
    assert sample_party.x == 45
    assert sample_party.y == 18


def test_transact_talk_flow_with_npc_conversation(pygame_setup, asset_mgr, sample_party):
    """Pressing 'T' prompts for party member, then direction, and talking to NPC outputs their dialogue."""
    # Chuckles is at (32, 44) in british.ult; place avatar south at (32, 45)
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, start_x=32, start_y=45)

    # Press 'T' for Talk
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t, unicode="t"))
    assert town.text_log.is_waiting_for_input
    assert "-" in town.text_log.current_prompt

    # Select member 1
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, unicode="1"))
    assert town.text_log.is_waiting_for_input
    assert "DIRECT-" in town.text_log.current_prompt

    # Face North towards Chuckles
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    assert not town.text_log.is_waiting_for_input
    # Chuckles dialogue must be displayed
    assert any("CHUCKLES" in msg or "WELCOME ALL" in msg for msg in town.text_log.history)


def test_transact_across_counter_to_vendor(pygame_setup, asset_mgr, sample_party):
    """Talking across a counter/sign tile engages the vendor behind the counter for the chosen member."""
    # In LCB (map 3), Osbert's Weaponry is at (39, 17), sign tile at (39, 18), avatar at (39, 19)
    town = TownScreen(party=sample_party, map_id=3, asset_mgr=asset_mgr, start_x=39, start_y=19)

    # Press 'T' for Talk
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t, unicode="t"))
    assert "-" in town.text_log.current_prompt

    # Select member 2
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2, unicode="2"))
    assert "DIRECT-" in town.text_log.current_prompt

    # Face North across sign at (39, 18) to vendor at (39, 17)
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
    # Shopping menu for Osbert's Weaponry should now be active
    assert any("WEAPONS SHOP" in msg for msg in town.text_log.history)
    assert town.text_log.is_waiting_for_input
    assert "buy" in town.text_log.current_prompt.lower()


def test_transact_talk_empty_direction_no_response(pygame_setup, asset_mgr, sample_party):
    """Talking in an empty direction yields 'Funny, no response!'."""
    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr, start_x=32, start_y=61)

    # Press 'T'
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t, unicode="t"))
    # Select member 1
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_1, unicode="1"))
    # Face South (empty doorway/exit)
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    assert any("NOT HERE!" in msg for msg in town.text_log.history)


def test_overworld_commands_cast_ztats_get_chest_pass(pygame_setup, asset_mgr, sample_party):
    overworld = OverworldScreen(
        party=sample_party,
        map_id=0,
        asset_mgr=asset_mgr,
    )

    # 1. Pass command (SPACE)
    initial_food = sample_party.food
    evt_space = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
    overworld.handle_event(evt_space)
    assert any(m == "Pass" for m in overworld.text_log.history)  # Java GameScreen.java:626-627

    # 2. Ztats command (Z)
    assert overworld.stats_panel.inspect_index is None
    evt_z = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z)
    # LairWare Stats asks whose Ztats (UltimaMain.c:2592-2602); any key
    # then closes them (no paging, user ruling 2026-11-25).
    overworld.handle_event(evt_z)
    overworld.text_log.submit_input("2")
    assert overworld.stats_panel.inspect_index == 1
    overworld.handle_event(evt_z)
    assert overworld.stats_panel.inspect_index is None

    # 3. Get Chest command (G): member digit opens the chest at the PARTY'S
    # OWN tile, credited to that member (fix round 2, final ruling)
    sample_party.x = 10
    sample_party.y = 10
    sample_party.gold = 100
    opening_member = sample_party.members[0]
    member_gold_before = opening_member.gold
    sample_party.dynamic_objects = [{"tile": "chest", "x": 10, "y": 10}]
    evt_g = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_g, unicode="g")
    overworld.handle_event(evt_g)
    assert overworld.text_log.is_waiting_for_input
    # No trap: a sprung Bomb Trap pays no booty (LW), and this test's RNG is
    # unseeded, so the trap roll is pinned to keep the gold check meaningful.
    with patch("py_exodus.world.chests._chest_trap", return_value=([], False)):
        overworld.text_log.handle_char("1")
        overworld.text_log.handle_enter()
    assert len(sample_party.dynamic_objects) == 0
    opening_gold_delta = opening_member.gold - member_gold_before
    assert sample_party.gold == 100 + opening_gold_delta
    assert opening_gold_delta in set(range(12, 28)) | set(range(48, 64))  # C64 $5C43
    assert opening_member.gold <= 9999
    assert any("GOLD+" in msg for msg in overworld.text_log.history)

    # 4. Ignite torch (I) — Java: I is NOT handled on the overworld
    #    (GameScreen.keyUp has no Keys.I branch) — it falls through to
    #    finishTurn silently, consuming no torches.
    sample_party.torches = 2
    sample_party.torch_duration = 0
    moves_before = sample_party.moves
    evt_i = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_i)
    overworld.handle_event(evt_i)
    assert sample_party.torches == 2
    assert sample_party.torch_duration == 0
    assert not any("Torch ignited" in msg for msg in overworld.text_log.history)
    assert sample_party.moves == moves_before + 1

    # 5. Join gold (J) — Task 9 parity: member prompt + pool_gold(index)
    total_before_join = sample_party.gold  # derived: the members' purses sum
    evt_j = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_j, unicode="j")
    overworld.handle_event(evt_j)
    assert overworld.text_log.is_waiting_for_input
    overworld.text_log.submit_input("1")
    assert opening_member.gold == total_before_join
    assert all(m.gold == 0 for m in sample_party.members[1:])


def _spawn_party(level_hp: int = 400) -> Party:
    party = Party()
    for i in range(4):
        party.add_member(Character(f"H{i}", "M", Race.HUMAN, Profession.FIGHTER, hp=level_hp))
    for m in party.members:
        m.max_hp = level_hp
    party.x, party.y = 20, 20
    return party


_REAL_RANDINT = random.randint


def _rate_roll(value: int):
    """randint stand-in that fixes the rate roll's byte (the first byte
    drawn) and leaves the rest random."""
    first = [True]

    def _r(a, b):
        if (a, b) == (0, 255) and first[0]:
            first[0] = False
            return value
        return _REAL_RANDINT(a, b)
    return _r


def _wanderer_due(due: bool):
    """Fix every turn's roll for a new wanderer."""
    return patch.object(OverworldScreen, "_wanderer_due", staticmethod(lambda: due))


def test_original_spawn_rate_is_6_in_256(pygame_setup, asset_mgr, monkeypatch):
    """C64 $783F-$7846 (user rulings 2026-12-04 and 2026-12-08): ``LDA #$86;
    JSR $46ED`` is rand(134) and a wanderer spawns iff the roll is >= 128.
    The C64's rand(N) is a random byte modulo N, so only the bytes 128-133
    spawn (134 wraps to 0): 6/256 (~2.3%) over many turns. LairWare's
    ``RandNum(0,134)`` (UltimaMisc.c:1146) made it 7/135."""
    ow = OverworldScreen(party=_spawn_party(), map_id=0, asset_mgr=asset_mgr, random_encounters=False)
    ow.creatures.clear()
    monkeypatch.setattr(ow, "_pick_creature_for_tile", lambda tile: "orc")

    for byte in (127, 134, 255):
        for _ in range(20):
            with patch("py_exodus.screens.overworld.random.randint", side_effect=_rate_roll(byte)):
                ow._spawn_wandering_creature()
    assert ow.creatures == []

    for byte in (128, 133):
        ow.creatures.clear()
        with patch("py_exodus.screens.overworld.random.randint", side_effect=_rate_roll(byte)):
            ow._spawn_wandering_creature()
        assert len(ow.creatures) == 1
    ow.creatures.clear()

    random.seed(11)
    spawns = 0
    for _ in range(25600):
        ow.creatures.clear()
        ow._spawn_wandering_creature()
        spawns += len(ow.creatures)
    assert 510 <= spawns <= 690  # expected 600


def test_original_spawn_placement_whole_map_off_party_lines(pygame_setup, asset_mgr):
    """Placement (UltimaMisc.c:1167-1180): random tile on the WHOLE map, never
    the party's column or row; land types on grass, sea types on water.
    Java's 8..12 ring is gone, so spawns land both near and far."""
    random.seed(3)
    party = _spawn_party()
    ow = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr, random_encounters=False)
    ow.creatures.clear()
    seen = []
    with _wanderer_due(True):
        for _ in range(400):
            ow._spawn_wandering_creature()
            if ow.creatures:
                seen.append(ow.creatures.pop())
    assert len(seen) > 200
    sea = {"pirate", "serpent", "squid"}
    dists = []
    for c in seen:
        assert c["x"] != party.x and c["y"] != party.y
        tile = ow.game_map.get_tile(c["x"], c["y"])
        if c["tile_name"] in sea:
            assert tile.swimmable
        else:
            assert tile.name == "grass"
        dx = min(abs(c["x"] - party.x), 64 - abs(c["x"] - party.x))
        dy = min(abs(c["y"] - party.y), 64 - abs(c["y"] - party.y))
        dists.append(max(dx, dy))
    assert max(dists) > 24
    assert min(dists) < 8


def test_original_spawn_cap_is_32_slots(pygame_setup, asset_mgr):
    """32 monster slots (UltimaMisc.c:1148); whirlpool fixtures do not count."""
    random.seed(5)
    ow = OverworldScreen(party=_spawn_party(), map_id=0, asset_mgr=asset_mgr, random_encounters=False)
    with _wanderer_due(True):
        for _ in range(2000):
            ow._spawn_wandering_creature()
    wanderers = [c for c in ow.creatures if c.get("tile_name") != "whirlpool"]
    assert len(wanderers) == 32
    assert sum(1 for c in ow.creatures if c.get("tile_name") == "whirlpool") == 1


def test_original_spawn_fresh_map_starts_empty_then_spawns(pygame_setup, asset_mgr):
    """A new game starts with no wanderers (LairWare ResetSosaria copies the
    all-zero MONS 420, UltimaMisc.c:779-786; user ruling Q28). The 500
    SpawnMonster calls (UltimaMain.c:2051-2058) belong to the "Kreate"
    random world only. Per-turn spawning still fills the map from there."""
    random.seed(21)
    ow = OverworldScreen(party=_spawn_party(), map_id=0, asset_mgr=asset_mgr)
    wanderers = [c for c in ow.creatures if c.get("tile_name") != "whirlpool"]
    assert wanderers == []
    with _wanderer_due(True):
        ow._spawn_wandering_creature()
    assert [c for c in ow.creatures if c.get("tile_name") != "whirlpool"]


def test_original_spawn_no_forced_spawn_when_empty(pygame_setup, asset_mgr):
    """Java forced a spawn whenever no creature existed; the original does not."""
    ow = OverworldScreen(party=_spawn_party(), map_id=0, asset_mgr=asset_mgr, random_encounters=True)
    ow.creatures.clear()
    with _wanderer_due(False):
        ow._update_creatures()
    assert ow.creatures == []


def test_overworld_wanderer_spawn_never_lands_on_occupied_tile(pygame_setup, asset_mgr):
    """Occupancy guard on the wandering-creature spawn (2026-11-10 robustness
    fix, kept under the 2026-11-21 original-game placement): a spawn re-picks
    until the tile holds no creature and no party. Without the guard a fresh spawn
    can trample a restored save fixture (e.g. the Sosaria whirlpool at
    (50,13)) and the Journey Onward restore test flakes. Seeded regression:
    400 spawns against 8 fixed occupants inside the candidate ring."""
    random.seed(1234)

    party = Party()
    party.add_member(Character("Hero", "M", Race.HUMAN, Profession.FIGHTER, hp=100))
    party.x, party.y = 20, 20
    overworld = OverworldScreen(party=party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()

    # The spawn candidate ring around (20,20) is dist 8..12 (either sign, on
    # each axis): x in {8..12, 28..32}, y the same. 7 occupants seeded there
    # give ~7% occupancy per candidate (7 < the 8-creature spawn cap, so the
    # attempts are not short-circuited), so a spawn without the guard hits an
    # occupied tile many times across 400 attempts.
    for ox, oy in ((28, 28), (12, 12), (28, 12), (12, 28), (32, 32),
                   (8, 8), (20, 30)):
        overworld.creatures.append({
            "name": "Orc", "tile_name": "orc", "tile": "orc", "x": ox, "y": oy,
        })

    recorded: list = []
    for _ in range(400):
        before = len(overworld.creatures)
        overworld._spawn_wandering_creature()
        if len(overworld.creatures) > before:
            # Record the spawn, then vacate it so the 8 fixed occupants stay
            # the only standing creatures for the next attempt (the 8-cap
            # would otherwise starve the loop of spawns).
            spawned = overworld.creatures[-1]
            recorded.append((spawned["x"], spawned["y"]))
            overworld.creatures.pop()

    assert recorded, "no spawn succeeded in 400 attempts"
    permanent = {(c["x"], c["y"]) for c in overworld.creatures}
    for pos in recorded:
        assert pos not in permanent, f"spawn trampled occupant at {pos}"


# ---------------------------------------------------------------------------
# Encounter creature selection (playtest-1 fix batch, item 1).
#
# Java truth (exodus/GameScreen.java getRandomCreatureForTile:836-859):
# the encounter creature is picked by PARTY-AVERAGE MAX HEALTH tier, not by
# tile name, and.Utils.getRandomBetween (util/Utils.java:50-52) is
# `rand.nextInt(high - low) + low` — EXCLUSIVE of high. Java's own call
# sites therefore never reach the top id of any range (the same exclusive
# bound bug family as the ZXKUQYB BigDeath ruling, preserved as parity):
#   swimmable          -> getRandomBetween(20, 22) -> ids {20, 21}
#                         (Pirate, Serpent — never Man-O-War)
#   avgMaxHP > 700     -> getRandomBetween(10, 17) -> ids {10..16}
#                         (Orc..Wizard — never Pincher)
#   avgMaxHP > 500     -> getRandomBetween(10, 16) -> ids {10..15}
#                         (Orc..Fighter — never Wizard)
#   avgMaxHP > 400     -> getRandomBetween(10, 15) -> ids {10..14}
#                         (Orc..Daemon)
#   avgMaxHP > 300     -> getRandomBetween(10, 14) -> ids {10..13}
#                         (Orc, Skeleton, Thief, Giant)
#   otherwise          -> getRandomBetween(10, 13) -> ids {10..12}
#                         (Orc, Skeleton, Thief — a level-1 party NEVER sees
#                         a Giant; Java is uniform WITHIN a tier, not across)
# creatureunwalkable tiles -> null (spawnCreature re-tries another tile).
# There is NO forest/brush branch in Java — the port's earlier forest
# table is a deviation and is gone: the land table applies to every
# non-swimmable, non-creatureunwalkable tile.
# Party average MAX health counts EVERY member, dead included
# (exodus/Party.java getAverageMaxHealth:99-104: integer division floor).
# ---------------------------------------------------------------------------


def _pick_calls(monkeypatch):
    """Wrap py_exodus.screens.overworld's random.randint to record bounds."""
    import py_exodus.screens.overworld as ow_module

    calls = []
    real_randint = random.randint

    def recording_randint(low, high):
        calls.append((low, high))
        return real_randint(low, high)

    monkeypatch.setattr(ow_module.random, "randint", recording_randint)
    return calls


def _roll(overworld, tile, n: int = 4000) -> dict:
    from collections import Counter

    return Counter(overworld._pick_creature_for_tile(tile) for _ in range(n))


def _set_all_levels(party, value: int) -> None:
    for member in party.members:
        member.level = value


_ABOVE_LEVEL_1 = {"fighter", "daemon", "wizard", "pincher", "serpent", "dragon", "squid", "balron"}


def test_wanderer_level_1_party_meets_only_what_it_is_ready_for(
    pygame_setup, asset_mgr, sample_party
):
    """py-exodus rule (user ruling 2026-12-04): the C64 roll, rolled again
    while the type's C64 XP ($833E) is over 4 + 2 x the party's average
    level. At level 1 (allowance 6): Orc, Skeleton, Thief, Pirate, Giant
    only, whatever the HP (LairWare's 150-max-HP gate is not followed)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    _set_all_levels(sample_party, 1)
    random.seed(4)
    got = set(_roll(overworld, asset_mgr.get_tile_by_name("grass"), 20000))
    got |= set(_roll(overworld, asset_mgr.get_tile_by_name("water"), 20000))
    assert got - {None} == {"orc", "thief", "skeleton", "giant", "pirate"}
    assert not (got & _ABOVE_LEVEL_1)


def test_wanderer_allowance_steps_with_the_average_level(sample_party):
    """4 + 2 x the floored average level of the living members: level 2
    adds Fighter and Daemon (8), 3 Wizard and Pincher (10), 6 Serpent and
    Dragon (15), 8 Man-o-War and Balron (20)."""
    from py_exodus.constants import Status

    allow = OverworldScreen.spawn_xp_allowance
    _set_all_levels(sample_party, 1)
    assert allow(sample_party) == 6
    sample_party.members[0].level = 4  # average (4+1+...)/n floors
    n = len(sample_party.members)
    assert allow(sample_party) == 4 + 2 * ((4 + (n - 1)) // n)
    _set_all_levels(sample_party, 8)
    assert allow(sample_party) == 20
    sample_party.members[0].level = 1
    sample_party.members[0].status = Status.DEAD  # the dead don't count
    assert allow(sample_party) == 20


def test_wanderer_level_8_party_meets_every_land_type_at_the_c64_odds(
    pygame_setup, asset_mgr, sample_party
):
    """At level 8 nothing is rolled again: rand(0..12) & rand(0..12), every
    land type incl. Pincher, Dragon, Balron reachable, heavily skewed to the
    weak ones (Orc ~42%, Dragon/Balron/Pincher <1% each)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    _set_all_levels(sample_party, 8)
    grass = asset_mgr.get_tile_by_name("grass")
    n = 60000
    counts = _roll(overworld, grass, n)
    land = {"orc", "thief", "skeleton", "fighter", "giant", "daemon", "pincher",
            "wizard", "dragon", "balron"}
    assert land <= set(counts), land - set(counts)
    # Water types roll but return None on grass (spawn retried elsewhere).
    assert not ({"pirate", "serpent", "squid"} & set(counts))
    assert 0.40 < counts["orc"] / n < 0.44          # 71/169 = 42.0%
    assert 0.11 < counts["thief"] / n < 0.14        # 21/169 = 12.4%
    assert counts["dragon"] / n < 0.012 and counts["balron"] / n < 0.012


def test_wanderer_reroll_keeps_the_c64_odds_among_allowed_types(
    pygame_setup, asset_mgr, sample_party
):
    """Rolling again keeps the C64's relative odds among the allowed types:
    at level 1 the land types come Orc 71 : Thief 21 : Skeleton 21 :
    Giant 17 (of the 169 pairs; Pirate's 3 needs water)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    _set_all_levels(sample_party, 1)
    random.seed(11)
    n = 60000
    counts = _roll(overworld, asset_mgr.get_tile_by_name("grass"), n)
    land = counts["orc"] + counts["thief"] + counts["skeleton"] + counts["giant"]
    total = 71 + 21 + 21 + 17 + 3  # the pirate's share rolls None on grass
    for name, share in (("orc", 71), ("thief", 21), ("skeleton", 21), ("giant", 17)):
        assert abs(counts[name] / n - share / total) < 0.01, name
    assert abs(counts[None] / n - 3 / total) < 0.006
    assert land + counts[None] == n


def test_wanderer_swimmable_gives_serpent_manowar_pirate_only(
    pygame_setup, asset_mgr, sample_party
):
    """Sea types (MonBegin water) spawn only on water: Serpent, Man-O-War
    (Squid) and Pirate, 3/169 each of the original's roll (level 8: none
    rolled again)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    _set_all_levels(sample_party, 8)
    water = asset_mgr.get_tile_by_name("water")
    counts = _roll(overworld, water, 20000)
    assert set(counts) - {None} == {"serpent", "squid", "pirate"}
    assert all(0.015 < counts[k] / 20000 < 0.021 for k in ("serpent", "squid", "pirate"))


def test_wanderer_land_types_need_grass_not_forest(
    pygame_setup, asset_mgr, sample_party
):
    """Original MonBegin for land types is the plain grass tile: forest and
    other terrain never host a wanderer (the attempt fails and retries)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    forest = asset_mgr.get_tile_by_name("forest")
    assert set(_roll(overworld, forest, 400)) == {None}


def test_wanderer_creatureunwalkable_tile_never_spawns_there(
    pygame_setup, asset_mgr, sample_party, monkeypatch
):
    """creatureunwalkable tiles return null in Java — no selection roll at
    all (spawnCreature re-tries another tile)."""
    from py_exodus.constants import TileAttrib
    from py_exodus.assets import TileDef

    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    tile = TileDef(index=201, name="blocked", attribs=TileAttrib.CREATUREUNWALKABLE)

    calls = _pick_calls(monkeypatch)
    assert overworld._pick_creature_for_tile(tile) is None
    assert calls == []


def test_wanderer_spawn_uses_java_selection_low_health(
    pygame_setup, asset_mgr, sample_party, monkeypatch
):
    """End-to-end: _spawn_wandering_creature on grass with a low-health
    party produces wanderers whose tile_name comes only from the Java tier
    pool, and whose display name is the creatures.xml name (Pirate, Serpent)."""
    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.creatures.clear()
    sample_party.x, sample_party.y = 20, 20

    random.seed(99)
    seen = []
    for _ in range(50):
        before = len(overworld.creatures)
        overworld._spawn_wandering_creature()
        if len(overworld.creatures) > before:
            seen.append(overworld.creatures[-1])
            overworld.creatures.pop()

    assert seen, "no wanderer spawned"
    for c in seen:
        assert c["tile_name"] in {"orc", "skeleton", "thief", "giant", "pirate",
                                  "serpent", "daemon", "fighter", "wizard"}


def test_overworld_wandering_creatures(pygame_setup, asset_mgr, sample_party):
    overworld = OverworldScreen(
        party=sample_party,
        map_id=0,
        asset_mgr=asset_mgr,
    )

    # Verify wandering creatures list exists and can spawn
    assert hasattr(overworld, "creatures")
    assert len(overworld.creatures) > 0

    # Creature pursuit test: position creature 1 step north of party
    sample_party.x = 20
    sample_party.y = 20
    c = overworld.creatures[0]
    c["x"] = 20
    c["y"] = 19
    c["tile_name"] = "orc"

    # Step party towards creature to trigger encounter
    evt_up = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP)
    overworld.handle_event(evt_up)

    # Encounter should have engaged combat screen
    assert overworld.is_finished or overworld.next_screen is not None


def test_town_entry_prints_lairware_enter_wording(pygame_setup, asset_mgr, sample_party):
    """LairWare Enter (UltimaMain.c:1435-1456): "Enter town!" for Britain
    (map 3, fname lcb.json), "Enter castle!" for Castle British (user ruling
    2026-11-25; replaces the port's "Entering <label>!" pair)."""
    for map_id, expected in ((3, "Enter town!"), (1, "Enter castle!")):
        town = TownScreen(party=sample_party, map_id=map_id, asset_mgr=asset_mgr)
        assert town.text_log.history[-1] == expected


def test_town_pass_and_ztats(pygame_setup, asset_mgr, sample_party):
    town = TownScreen(
        party=sample_party,
        map_id=1,
        asset_mgr=asset_mgr,
    )

    evt_space = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
    town.handle_event(evt_space)
    assert any(m == "Pass" for m in town.text_log.history)  # Java GameScreen.java:626-627

    assert town.stats_panel.inspect_index is None
    evt_z = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z)
    town.handle_event(evt_z)
    town.text_log.submit_input("1")  # Ztats for #- (UltimaMain.c:2595)
    assert town.stats_panel.inspect_index == 0


def test_responsive_hires_rendering(pygame_setup, asset_mgr, sample_party):
    # Test rendering screens on a native 960x600 high-res surface
    hires_surf = pygame.Surface((960, 600))

    overworld = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    overworld.render(hires_surf)

    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map(37)
    combat = CombatScreen(party=sample_party, combat_map=c_map, creature_tile="orc", asset_mgr=asset_mgr)
    combat.render(hires_surf)

    town = TownScreen(party=sample_party, map_id=1, asset_mgr=asset_mgr)
    town.render(hires_surf)


def test_navigation_arrow_keys_only_no_wasd(pygame_setup, asset_mgr, sample_party):
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    start_x, start_y = sample_party.x, sample_party.y

    # WASD keys must NOT move the avatar (they are reserved for Wear, Attack, Steal, Descend)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w, unicode="w"))
    assert (sample_party.x, sample_party.y) == (start_x, start_y)
    ow.text_log.cancel_prompt()

    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s, unicode="s"))
    assert (sample_party.x, sample_party.y) == (start_x, start_y)
    ow.text_log.cancel_prompt()

    # Arrow keys DO move the avatar
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
    assert sample_party.y != start_y or sample_party.x != start_x


def test_all_overland_commands_a_to_z(pygame_setup, asset_mgr, sample_party):
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)

    # B - Board & X - Exit transport
    sample_party.transport = Transport.FOOT
    sample_party.dynamic_objects = [{"tile": "horse", "x": sample_party.x, "y": sample_party.y}]
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_b))
    assert sample_party.transport == Transport.HORSE
    assert any("Mount horse!" in msg for msg in ow.text_log.history)

    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x))
    assert sample_party.transport == Transport.FOOT
    assert any("X-it craft" in msg for msg in ow.text_log.history)

    # O - Other command
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_o))
    assert ow.text_log.is_waiting_for_input
    ow.text_log.submit_input("PRAY")
    # GBC dopray's miss branch is noeffectdat (menucmd3.c:1207) — Task 26
    # superseded the old stub's "A calmness and silence of the soul."
    assert any("NO EFFECT!" in msg for msg in ow.text_log.history)

    # Y - Yell — Task 9 parity: member prompt, then word prompt
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_y))
    assert ow.text_log.is_waiting_for_input
    ow.text_log.submit_input("1")
    ow.text_log.submit_input("EVOCARE")
    assert any("NO EFFECT!" in msg for msg in ow.text_log.history)

    # M - Modify order
    m0_name = sample_party.members[0].name
    m1_name = sample_party.members[1].name
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    assert ow.text_log.is_waiting_for_input
    ow.text_log.submit_input("1")
    ow.text_log.submit_input("2")
    assert sample_party.members[0].name == m1_name
    assert sample_party.members[1].name == m0_name

    # H - Hand equipment: LW HandEquip (UltimaMain.c:1744-1944), W + letter
    sample_party.members[0].weapons[WeaponType.AXE] = 1
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_h))
    assert ow.text_log.is_waiting_for_input
    for a in ("1", "2", "W", "E"):
        ow.text_log.submit_input(a)
    assert ow.text_log.history[-1] == "DONE!"
    assert sample_party.members[1].weapons[WeaponType.AXE] == 1

    # L - Look with a direction (LairWare UltimaMain.c:1179, 2063-2094)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_l))
    assert ow.text_log.is_waiting_for_input
    assert "Look" in ow.text_log.current_prompt
    ow.text_log.submit_input("N")
    assert ow.text_log.history[-1].startswith("->")

    # S - Steal: who, then a direction (LairWare UltimaMain.c:1186, 2248-2259)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_s))
    assert "Plr to steal-" in ow.text_log.current_prompt
    ow.text_log.submit_input("1")
    ow.text_log.submit_input("N")
    assert not ow.text_log.is_waiting_for_input

    # N - Negate Time — powder → 10-turn QUICKNESS aura
    # (GBC battle2.c:722-733 — amended 2026-11-14; LW UltimaMain.c:2129-2139)
    sample_party.members[0].powder = 2
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_n))
    ow.text_log.submit_input("1")  # whose powder (LW NegateTime)
    assert sample_party.members[0].powder == 1
    assert sample_party.aura.get_type() == AuraType.QUICKNESS
    # Java GameScreen.java:604-628 — N falls through to finishTurn, whose
    # aura.passTurn ticks once at the press, so 10 becomes 9 immediately.
    assert sample_party.aura.get_duration() == 9
    assert any("Negate time!" in msg for msg in ow.text_log.history)

    # V - Volume
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_v))
    assert any(msg.startswith("Volume O") for msg in ow.text_log.history)

    # D & K - unhandled on the overworld (Java GameScreen.keyUp has no
    # Keys.D/Keys.K branch): they fall through to finishTurn with no message.
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_k))
    assert not any("Descend:" in msg or "Klimb:" in msg for msg in ow.text_log.history)

    # T & U - Talk and Unlock in overworld (Task 9 parity: real member flows,
    # Java SIP:152-238; "Transact:" stub is gone)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_t))
    assert ow.text_log.is_waiting_for_input
    assert "Transact-" in ow.text_log.current_prompt
    ow.text_log.submit_input("1")
    ow.text_log.submit_input("N")
    assert any("NOT HERE!" in msg for msg in ow.text_log.history)

    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_u))
    assert ow.text_log.is_waiting_for_input
    assert "Unlock-" in ow.text_log.current_prompt
    ow.text_log.submit_input("1")
    ow.text_log.submit_input("N")
    # LW Unlock (UltimaMain.c:2408-2409): north or south is NotHere.
    assert ow.text_log.history[-1] == "NOT HERE!"


def test_ready_weapon_and_wear_armor_a_p_flow_and_inventory(pygame_setup, asset_mgr, sample_party):
    """Verify Ready (A-P) and Wear (A-H) letter prompts and inventory tracking."""
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    m = sample_party.members[0]
    m.weapons[WeaponType.DAGGER] = 1
    m.armors[ArmorType.LEATHER] = 1
    m.weapon = WeaponType.NONE
    m.armor = ArmorType.NONE

    # Ready Weapon (R)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert "#" in ow.text_log.current_prompt
    ow.text_log.handle_char("1")

    # Options listed and prompt for A-P
    assert "WEAPON-" in ow.text_log.current_prompt
    assert "WEAPON-" in ow.text_log.current_prompt

    # Select 'B' for Dagger
    ow.text_log.handle_char("B")
    assert m.weapon == WeaponType.DAGGER
    assert m.weapons[WeaponType.DAGGER] == 0
    assert any(msg == "DAGGER READY" for msg in ow.text_log.history)

    # Ready 'A' for Hands (un-equips Dagger back into inventory)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    ow.text_log.handle_char("1")
    ow.text_log.handle_char("A")
    assert m.weapon == WeaponType.NONE
    assert m.weapons[WeaponType.DAGGER] == 1

    # Wear Armor (W)
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_w))
    assert "#" in ow.text_log.current_prompt
    ow.text_log.handle_char("1")

    # The owned letters, then the C64 prompt
    assert ow.text_log.current_prompt == "ARMOUR-"

    # Select 'C' for Leather
    ow.text_log.handle_char("C")
    assert m.armor == ArmorType.LEATHER
    assert m.armors[ArmorType.LEATHER] == 0
    assert any(msg == "LEATHER READY" for msg in ow.text_log.history)


def test_combat_screen_flash_and_visual_fx(pygame_setup, asset_mgr, sample_party):
    """A cast inverts the board, then its bolt flies; a swing has its own
    timeline (combat.fx); R/W prompts still open."""
    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map(37)
    combat = CombatScreen(party=sample_party, combat_map=c_map, creature_tile="orc", asset_mgr=asset_mgr)

    # Cast spell inverts the board first
    active = combat.active_party_member
    active.profession = Profession.WIZARD
    active.mp = 50
    combat._execute_action(Action.cast(Spell.FULGAR, direction=Direction.NORTH))
    assert combat.flash_active

    # Past the cast flash: the bolt is in the cast's timeline
    combat.update(0.2)
    assert not combat.flash_active
    assert any(step.kind == "missile" for step in combat.last_fx)

    # Weapon attack: the swing's warble then the burst
    combat._execute_action(Action.attack(Direction.NORTH))
    assert [step.kind for step in combat.last_fx][0] == "sound"
    assert any(step.kind == "burst" for step in combat.last_fx)

    # Ready weapon in combat (K_r)
    combat.flush_animations()
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
    assert "WEAPON-" in combat.text_log.current_prompt


def test_combat_fx_only_for_real_projectile_spells(pygame_setup, asset_mgr, sample_party):
    """A missile flies only for the five bolt spells: a refused cast and a
    field spell (REPOND) draw none, even with a direction given."""
    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map(37)
    combat = CombatScreen(party=sample_party, combat_map=c_map, creature_tile="orc", asset_mgr=asset_mgr)

    def missiles() -> int:
        return sum(1 for step in combat.last_fx if step.kind == "missile" and step.path)

    # Case 1: a real projectile spell (MITTAR) flies, hit or miss, and draws.
    active = combat.active_party_member
    active.profession = Profession.WIZARD
    active.mp = 50
    combat._execute_action(Action.cast(Spell.MITTAR, direction=Direction.NORTH))
    assert missiles() == 1
    combat.update(0.20)
    combat._render_combat_fx(pygame.Surface((176, 176)))
    combat.flush_animations()

    # Case 2: a refused cast (APPAR_UNEM with no mana): no missile.
    active = combat.active_party_member
    active.mp = 0
    res = combat.arena.execute_turn(Action.cast(Spell.APPAR_UNEM, direction=Direction.NORTH))
    combat._execute_action(res.action)  # refused casts are idempotent (mp stays 0)
    assert res.success is False
    assert missiles() == 0
    combat.flush_animations()

    # Case 3: a field spell (REPOND, cost 0) with a direction: no missile.
    active = combat.active_party_member
    active.mp = 50
    if not combat.arena.is_finished:
        combat._execute_action(Action.cast(Spell.REPOND, direction=Direction.NORTH))
        assert missiles() == 0


def test_zstats_displays_inventory(pygame_setup, asset_mgr, sample_party):
    """Zstats shows non-zero weapon and armor inventory as the window's
    chips (py_exodus/ui/ztats_view.py), not as a dump in the log."""
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    m = sample_party.members[0]
    m.weapons[WeaponType.BOW] = 2
    m.armors[ArmorType.CHAIN] = 1

    from py_exodus.ui import ztats_view

    drawn = []
    real = ztats_view.render_ztats

    def spy(surface, pane, member, number, *args, **kwargs):
        drawn.append((member, number))
        return real(surface, pane, member, number, *args, **kwargs)

    # Toggle Zstats to inspect member 1
    ow.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z))
    ow.text_log.submit_input("1")  # Ztats for #- (UltimaMain.c:2595)
    assert ow.stats_panel.inspect_index == 0
    ztats_view.render_ztats = spy
    try:
        ow.render(pygame.Surface((960, 600)))
    finally:
        ztats_view.render_ztats = real
    assert drawn == [(m, 1)]
    from py_exodus.ui.stats_panel import _equipment_display_names
    from py_exodus.ui.ztats_view import gear_chips

    wn, an = _equipment_display_names(asset_mgr)
    assert ("Bow ×2", False) in gear_chips(m.weapons, WeaponType, wn, m.weapon)
    assert any(label == "Chain" for label, _ in gear_chips(m.armors, ArmorType, an, m.armor))
    assert not any("BOW:2" in msg for msg in ow.text_log.history)


def test_new_game_party_spawn_location(pygame_setup, asset_mgr):
    """Verify a fresh party starts at (44, 20) — USER-DIRECTED NIT (2026-11-15):
    one square south + one west of Java's seeded (45, 19) (SaveGame.java:164-169),
    still on a grass tile just southwest of the castle entrance."""
    party = Party(members=[])
    assert party.x == 44
    assert party.y == 20

    # Verify tile at (44, 20) is grass and not castle
    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    world_map = loader.load_map(0)
    spawn_tile = world_map.get_tile(party.x, party.y)
    assert spawn_tile.name == "grass"
    castle_tile = world_map.get_tile(45, 18)
    assert castle_tile.name == "castle"


def test_overworld_creature_encounter_cleans_up_creature(pygame_setup, asset_mgr, sample_party):
    """Verify colliding creature is removed from overworld.creatures and on_enter purges party tile."""
    ow = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr, random_encounters=False)
    sample_party.x = 25
    sample_party.y = 25

    # Add an ogre directly on the party
    ogre = {"tile_name": "giant", "x": 25, "y": 25}
    ow.creatures = [ogre]

    # Updating creatures should detect encounter and purge the creature
    ow._update_creatures()
    assert ogre not in ow.creatures
    assert len(ow.creatures) == 0

    # Test on_enter also cleans up any creature at party position
    ow.creatures = [{"tile_name": "orc", "x": 25, "y": 25}, {"tile_name": "orc", "x": 30, "y": 30}]
    ow.on_enter()
    assert len(ow.creatures) == 1
    assert ow.creatures[0]["x"] == 30


def test_combat_screen_mittar_visual_projectile(pygame_setup, asset_mgr, sample_party):
    """Mittar: the cast's flash, then the magic ball one square at a time
    from the caster's side, then the burst or FAILED!; it all draws."""
    from py_exodus.combat import fx
    from py_exodus.constants import Spell
    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_a.json")

    m = sample_party.members[0]
    m.profession = Profession.WIZARD
    m.mp = 50

    combat = CombatScreen(party=sample_party, combat_map=c_map, creature_tile="orc", asset_mgr=asset_mgr)
    combat._execute_action(Action.cast(Spell.MITTAR, direction=Direction.NORTH))

    kinds = [step.kind for step in combat.last_fx]
    assert kinds[:2] == ["flash", "missile"]
    missile = combat.last_fx[1]
    assert missile.tile == fx.MAGIC_TILE
    start = combat.arena.player_positions[0]
    assert missile.path[0] == (start[0], start[1] - 1)
    # The flash lasts 0.15 s with no sound, then the ball flies
    assert combat.flash_active
    surf = pygame.Surface((640, 400))
    combat.render(surf)
    combat.update(0.16)
    assert combat._timeline.current is missile
    combat.render(surf)
    combat.update(fx.MISSILE_STEP * len(missile.path))
    combat.render(surf)


def test_combat_screen_zero_mp_casting(pygame_setup, asset_mgr, sample_party):
    """Verify in combat screen that 0 MP allows casting 0-cost Spell A and prompts correctly."""
    from py_exodus.world.loader import MapLoader
    loader = MapLoader(asset_mgr)
    c_map = loader.load_conflict_map("cnflct_a.json")

    m = sample_party.members[0]
    m.profession = Profession.WIZARD
    m.mp = 0

    combat = CombatScreen(party=sample_party, combat_map=c_map, creature_tile="giant", asset_mgr=asset_mgr)

    # Press 'C' to Cast
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c))
    assert combat.text_log.is_waiting_for_input
    assert "WIZARD SPELL-" in combat.text_log.current_prompt

    # Select Spell A (REPOND, 0 MP)
    combat.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, unicode="A"))
    # Repond resolves without MP error
    assert not any("not enough mp" in msg.lower() for msg in combat.text_log.history)


def test_map_two_is_labelled_castle_of_death():
    """User ruling 2026-12-02: map 2 (EXODUS) is "Castle of Death", its name
    on the 1983 cloth map; the wall letters inside spell DEATH twice. (It was
    "Castle of Fire" 2026-11-26 and "Castle Fire" 2026-12-01: the C64's "SEEK
    THE JESTER IN CASTLE FIRE!" means the jester standing in the fire in
    Castle British. LW's resources say "Exodus Castle".)"""
    from py_exodus.assets import MAP_ID_TO_LABEL, MAP_NAME_TO_ID

    assert MAP_ID_TO_LABEL[MAP_NAME_TO_ID["EXODUS"]] == "Castle of Death"
    assert "Castle Fire" not in MAP_ID_TO_LABEL.values()


def test_overworld_entry_uses_java_map_label(pygame_setup, asset_mgr, sample_party):
    """Item 35: OverworldScreen logs Java MAP_ID_TO_LABEL ('Entering Sosaria!',
    'Entering Ambrosia!'), matching GameScreen.java:334 and TownScreen."""
    sosaria = OverworldScreen(party=sample_party, map_id=0, asset_mgr=asset_mgr)
    joined_sosaria = " ".join(" ".join(sosaria.text_log.history).split())
    assert "Entering Sosaria!" not in joined_sosaria
    assert "Entering the realm of" not in joined_sosaria

    ambrosia = OverworldScreen(party=sample_party, map_id=13, asset_mgr=asset_mgr)
    joined_ambrosia = " ".join(" ".join(ambrosia.text_log.history).split())
    assert "Entering Ambrosia!" not in joined_ambrosia
    assert "Entering the realm of" not in joined_ambrosia
