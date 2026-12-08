"""Live input-driver AutoPlayController for Full Autoplay ("Watch Mode")."""
from __future__ import annotations

import logging
import sys

import random
from collections import deque
from typing import TYPE_CHECKING, Any

import pygame

from py_exodus.autoplay.equipment import (
    excess_gear,
    SPARE_BOW,
    SPARE_BOW_PRICE,
    spare_bow_purchase,
    food_hand_off,
    gold_hand_off,
    hand_offer,
    best_owned_armor,
    best_owned_weapon,
    best_shop_upgrade,
)
from py_exodus.entities.party import headwind, objects_on
from py_exodus.autoplay.nav import (
    find_2d_step,
    find_2d_step_and_cost,
    dungeon_tiles_within,
    find_dungeon_step,
    locked_door_passable,
    reachable_2d,
)
from py_exodus.autoplay.planner import (
    death_gulch_marks_held,
    AMBROSIA_ENTRY_FOOD,
    ambrosia_trip_due,
    DEATH_GULCH_BRIBE_GOLD,
    DEATH_GULCH_KEYS,
    Goal,
    evaluate_goal,
    SHRINE_RESERVE,
    alcort_wisdom_gap,
    gold_has_a_use,
    optional_purchase_ok,
    next_shrine_goal,
    needs_heal,
    big_wound_patient,
    HEALER_HEAL_PRICE,
    paid_heal_affordable,
    pre_exodus_heal_patient,
    TOWN_REST_BELOW_PCT,
    prefer_ranged_weapons,
    raid_gold_target,
    descend_mp_short,
    dungeon_hp_need,
    dungeon_may_resume,
    dungeon_turn_back,
    mark_reachable,
    next_mark_dungeon,
    rod_plan,
    ROD_BURN,
    DEATH_GULCH_GOLD_CAP,
    return_trip_gold,
)
from py_exodus.autoplay import planner
from py_exodus.autoplay.threats import (
    SEA_MONSTERS,
    compute_threats,
    creature_name,
    foot_escape,
    lane_tiles_for,
    manhattan,
    ship_escape,
    wrap_delta,
)
from py_exodus.autoplay.subgoal import Subgoal, SubgoalTracker, frame_chain
from py_exodus.autoplay.subgoal import snapshot as subgoal_snapshot
from py_exodus.autoplay.trip import (
    Destination,
    Leg,
    Transition,
    TripPlan,
    obj_serial,
    plan_trip,
    terrain_for,
)
from py_exodus.autoplay.policy import POLICY
from py_exodus.constants import (
    ArmorType,
    Direction,
    Spell,
    Status,
    Transport,
    WeaponType,
)
from py_exodus.ui.renderer import can_move_to
from py_exodus.world import tile_effects
from py_exodus.world.map import DungeonTile

if TYPE_CHECKING:
    from py_exodus.state_machine import StateMachine

_DIR_TO_KEY: dict[Direction, int] = {
    Direction.NORTH: pygame.K_UP,
    Direction.SOUTH: pygame.K_DOWN,
    Direction.WEST: pygame.K_LEFT,
    Direction.EAST: pygame.K_RIGHT,
}
_KEY_TO_DIR: dict[int, Direction] = {v: k for k, v in _DIR_TO_KEY.items()}

# Returned by the trip follower when the party stands at its destination.
_ARRIVED = object()
_REST_INDOORS = object()
_log = logging.getLogger(__name__)

# Where to look when Sosaria shows no whirlpool (it should never happen,
# see the SAIL_WHIRLPOOL destination): LairWare's start (MAPS 420, 47,17),
# then the two spots old saves could hold one at.
_WHIRLPOOL_GUESSES = ((47, 17), (50, 13), (17, 48))

_TRIP_REPLAN_TURNS = 300
_TRIP_STUCK_TURNS = 30
_NEIGHBOURS4 = ((0, -1), (0, 1), (-1, 0), (1, 0))
_GATE_WAIT_TURNS = 6  # be at the gate this many turns before it opens
_GATE_ROAM_RADIUS = 5
# Turns within _GATE_ROAM_RADIUS of a gate before its leg gives up: two
# full moon cycles (96 turns each). One always brings the hop round.
_GATE_LEG_MAX_TURNS = 2 * 96
_CHASE_RADIUS = 8  # land monsters this close count as chasing
_SHIP_CHEST_CLEAR = 6  # no sea monster this close to go ashore for a chest
# A dropped chest the walk gets no closer to in this many moves is given up
# for _CHEST_SHUN_MOVES, then pursued again (chests never expire). A real
# walk shortens the route every move; the pirate-lane ping-pong held one
# for 400-2,400 steps (batch 53305dc seeds 85, 40, 89). A gap of more than
# _CHEST_GAP_MOVES between chest moves starts the count afresh.
_CHEST_STALL_MOVES = 24
_CHEST_SHUN_MOVES = 200
_CHEST_GAP_MOVES = 8
# Turns on one tile, whatever the replans, before the trip bars the next
# tile of its path: two replan periods (_TRIP_STUCK_TURNS), past any headwind
# wait or creature in the way that the first replan already covers.
_TRIP_STILL_TURNS = 60
_BLOCK_TURNS = 40  # a refused threatened tile stays barred this long
# The whirlpool and a parked ship (batch 67c0de5 b5 seed 44). LairWare
# WhirlPool (UltimaMain.c:2959-3013) moves it one tile, in any of eight
# directions, every 4th key-wait poll: about one move per 4 autoplay turns
# at the command line (none in prompts or combat). Seven times in eight it
# keeps its heading; land ahead, or the 1-in-8 roll, gives it a new one. An
# empty frigate on its next tile (0x2C) is sunk; the party's own ship is
# engulfed instead (Ambrosia, and back aboard a frigate). So a parked ship
# is at risk only from a whirlpool next to it (Chebyshev 1), and one two
# tiles off needs two moves (~8 turns) on a heading straight at it.
#
# Landing: X waits aboard while the whirlpool is within _WHIRL_LANDING_CLEAR
# of the landing tile: a walk ashore and back alone gives it those two moves.
# Farther off, the party goes and the reboard guard watches the ship. The
# wait stands off a tile when the whirlpool comes next to the ship, and is
# bounded: _WHIRL_HOLD_TURNS (8 moves), then the party lands anyway, and no
# new wait starts for _WHIRL_HOLD_COOLDOWN turns.
_WHIRL_LANDING_CLEAR = 2
_WHIRL_HOLD_TURNS = 32
_WHIRL_HOLD_COOLDOWN = 200
# Ashore: when the whirlpool comes next to the ship the party left, and the
# ship is at most _WHIRL_REBOARD_STEPS away (under one move), the errand is
# cut short and the party boards again; at most once per
# _WHIRL_REBOARD_COOLDOWN turns, so land-reboard can't loop.
_WHIRL_REBOARD_STEPS = 3
_WHIRL_REBOARD_COOLDOWN = 200
# The party waiting at Death Gulch's gate goes in once the whirlpool is
# this close to its parked ship (Chebyshev): two moves from sinking it,
# about 8 turns, and the wait is re-read every turn (_ship_whirl_exposed).
_WHIRL_GATE_CLEAR = 3
# Monsters whose shots reach the gate across the channel (LairWare
# moveshoot): the gate's MP wait ends when one is in view.
_GATE_SHOOTERS = frozenset({"dragon", "pirate"})

# A dragon on Sosaria follows the party on foot (batch 67c0de5 b6 seed 57):
# LairWare MoveMonsters steps it toward the party every turn the party
# moves, so dodging its breath in a straight line keeps it three tiles
# behind, breathing, until the party is ruined. moveshoot fires only from
# the 11x11 view, _SHOOT_VIEW tiles each way (UltimaMisc.c:1245-1278).
_SHOOT_VIEW = 5
# Refuge: a town or castle gate at most _REFUGE_STEPS steps away, reached
# before any monster can engage (LairWare's greedy monster step simulated
# along the walk). 6 is about the breath a party can afford on the walk:
# a turn in line costs each member up to 77 + 8 (the C64's BCD bomb), half
# the time, and a level-6 Cleric (557 of 650 HP in the trace) takes four worst-case
# hits. Farther than that the walk costs what it saves, the simulation of
# monster steps and spawns grows unreliable, and the path search (4^N)
# gets dear.
_REFUGE_STEPS = 6
# After a refuge, no new one for this many turns: the dragon waits outside
# (the overworld is still while the party is indoors), so the way out is
# the fight, not a step back in. One town visit, rest included, is about
# 20-200 turns; any later refuge is a fresh threat.
_REFUGE_COOLDOWN = 200
# The escape has failed after this many turns with a dragon still in view
# and the party's HP lower than when it began. An escape that works leaves
# a dragon's 3-tile breath in 1-3 steps; one still in range after 4 is
# following, and at a 50% breath rate four turns without a hit is 1 in 16,
# so "HP lower" is a reliable second test.
_ESCAPE_CAP_TURNS = 4
# Map ids never taken as a refuge: Exodus is hostile (user ruling: no town
# fights), Dawn is rarely there. Death Gulch is one (user 2026-12-02): the
# party steps just inside, clear of its people, and heals with the
# Cleric's spells there (_dg_rest_spot); it has no healer.
_NO_REFUGE_MAPS = (2, 11)


def _cheb(w: int, h: int, a: tuple[int, int], b: tuple[int, int]) -> int:
    """Wrap-aware Chebyshev distance: the whirlpool's moves from a to b."""
    dx, dy = abs(a[0] - b[0]) % w, abs(a[1] - b[1]) % h
    return max(min(dx, w - dx), min(dy, h - dy))


# Planning cost for entering a tile under threat when the trip is planned.
_DANGER_HARD = 60.0
_DANGER_SQUID_COAST = 5.0

_BRITAIN_PORTAL = (46, 19)
_CASTLE_BRITISH = (45, 18)
_DAWN_PORTAL = (37, 53)
_AMBROSIA_EXIT = (32, 58)
_EXOTIC_ARMOR_SITE = (19, 44)
_EXOTIC_WEAPON_SITE = (33, 3)

# Ship broadside targets (pirates excluded: the lane rule escapes or closes in).
_CANNON_TARGETS = frozenset({
    "serpent", "squid",
    "dragon", "devil", "balron", "gargoyle", "daemon",
    "griffin", "wyvern", "minotaur", "hydra", "lich",
    "giant", "troll", "pincher", "snatch", "mage", "wizard",
})


def party_has_low_hp(party) -> bool:
    """Any living member under 40% HP: too weak to pick a fight."""
    return any(not m.is_dead() and m.max_hp > 0 and m.hp * 10 < m.max_hp * 4 for m in party.members)

_MAP_SOSARIA = 0
_DEATH_GULCH_GOLD_CAP = DEATH_GULCH_GOLD_CAP  # same cap as the raid inside
_DRAGON_CHASE_LEVEL = 8  # the grind leaves dragons alone below this
# A party this strong walks up to pirates and fights them from land.
_PIRATE_HUNT_MIN_LEVEL = 8
_PIRATE_HUNT_RANGE = 10
# A capture hunt whose nearest pirate has not come closer for this many
# capture turns in a row is stalled (live trace 2026-11-25: a shadowing
# pirate kept the hunt pacing two tiles for ~9,000 steps). A normal approach
# closes in almost every turn; a lane-free detour around one pirate column
# costs a sidestep or two, and a pirate may drift back a turn, so 5 lets
# those through while a pace is caught within a few steps.
_CAPTURE_STALL_TURNS = 5
# One moveshoot hit costs each living member chests.c64_bomb_damage on the
# surface, 77 + 8 HP at most ($5BA9: rand & $77 read as BCD, plus $08;
# threats.py). The dash walks a lane only if all can take two.
_BROADSIDE_MAX = 77 + 8
# A frigate this many foot steps away is walked to through the lanes
# (_board_dash): Fawn's strip is three tiles from its gate's frigate.
_BOARD_DASH_STEPS = 3
# _board_dash on the frigate: leave the turn to the trip, which boards.
_YIELD_TO_TRIP = -1
# A stalled capture the party is too weak to dash leaves the pirate alone
# this many capture turns (patrols the coast instead of pacing).
_CAPTURE_SHUN_TURNS = 30
_MAP_CASTLE_LB = 1
_MAP_EXODUS = 2
_MAP_DEATH_GULCH = 10
_MAP_AMBROSIA = 13
_PIRATE_SEA_MAPS: tuple[int, ...] = (_MAP_SOSARIA, _MAP_AMBROSIA)
_UNSAFE_REST_TOWN_MAPS: tuple[int, ...] = (_MAP_EXODUS, _MAP_DEATH_GULCH)
# ~2x a typical mainland town food run; leaves HP margin before starvation ticks kill a 0-food party.
_STARVING_AVOID_MAX_STEPS = 40
# A ship's headwind hold (_move_toward). It holds only when no step the wind
# allows gets nearer by the wind-free route, and for at most
# min(_WIND_HOLD_MAX, detour's extra turns) turns in a row: waiting no
# longer than the detour would add never costs more than twice the better
# choice in hindsight. 20 turns is two wind periods or more at autoplay's
# pace (the C64's wind rolls every 9th call, one a command, plus one per
# ~131 ms idle tick; the roll keeps the same wind 1 time in 8). Then it sails the
# wind-legal route, unless that adds more than _WIND_DETOUR_MAX turns (a
# trip round a continent or the world): the wind changes on the clock, so
# waiting it out is cheaper there.
_WIND_HOLD_MAX = 20
# Goals this close to a committed hold's goals are the same destination (a
# drifting whirlpool), so the commitment to the wind-legal route stands.
_WIND_GOAL_DRIFT = 4
_WIND_DETOUR_MAX = 60
_TOWN_DASH_STEPS = 4  # this close to a town gate, firing lanes don't block the walk in

# EXODUS card panels: (x, y, bit_mask, card_letter, card_index)
_EXODUS_PANELS: tuple[tuple[int, int, int, str, int], ...] = (
    (30, 12, 0x1, "l", 3),  # Love
    (31, 12, 0x2, "s", 1),  # Sol
    (32, 12, 0x4, "m", 2),  # Moons
    (33, 12, 0x8, "d", 0),  # Death
)

# Ambrosia card sites: (x, y, card_index)
_AMBROSIA_CARD_SITES: tuple[tuple[int, int, int], ...] = (
    (55, 27, 0),  # Death
    (45, 52, 1),  # Sol
    (6, 6, 2),    # Moons
    (4, 36, 3),   # Love
)

# Towns with Weapon & Armor vendors reachable on foot: map_id -> (portal_x, portal_y, wep_stand_xy, arm_stand_xy)
_SHOP_TOWNS: dict[int, tuple[int, int, tuple[int, int], tuple[int, int]]] = {
    3: (46, 19, (39, 19), (50, 20)),   # Britain
    6: (7, 44, (29, 43), (35, 44)),    # Grey
    8: (49, 58, (26, 11), (35, 12)),   # Montor East
    9: (47, 58, (50, 35), (51, 28)),   # Montor West
    11: (37, 53, (27, 19), (19, 20)),  # Dawn
}

# Towns where spare gear is sold on the way out: the shop towns, and Death
# Gulch on a visit the party makes anyway (user 2026-12-01: "sell spare gear
# at Death Gulch (walk the merchant row safely)"). Its weapon and armour
# merchants (16, 9) and (16, 54) are hostile (0xC0) and walk the floor row
# behind their counters; the stands two rows out, across the sign row, are
# outside their reach, and LairWare Transact (UltimaMain.c:2289-2329) shops
# across a sign with any merchant, shop by the party's row (y & 7: 11 is 3,
# weapons; 52 is 4, armour). The walk there never bribes, unlocks or passes
# anyone (_sell_spare_gear).
_SELL_TOWNS: dict[int, tuple[int, int, tuple[int, int], tuple[int, int]]] = {
    **_SHOP_TOWNS,
    10: (56, 31, (16, 11), (16, 52)),  # Death Gulch
}

# Sell talks per town visit at most: a refused sale can't loop the party.
_SELL_TALKS_PER_VISIT = 12
# Spare-Bow talks per town visit at most (item B), for the same reason.
_BOW_TALKS_PER_VISIT = 4

# Towns with Guild shops reachable on foot: map_id -> (portal_x, portal_y, guild_stand_xy)
# Every guild sells a torches, b gems, c keys, d powder; the stand is two
# tiles in front of the keeper, across the sign row. User rule (2026-11-21):
# buy at Devil Guard / Fawn; Dawn only when it happens to be open. Grey's
# guild is off the list (user ruling): its only corridor, past the Tap
# House, is regularly plugged by a thief who never moves out of it.
_GUILD_TOWNS: dict[int, tuple[int, int, tuple[int, int]]] = {
    6: (7, 44, (33, 21)),    # Grey, The Guild (back 2026-11-22: its thief now
                             # moves and attacks, so it no longer plugs the corridor)
    7: (18, 31, (48, 53)),   # Devil Guard, The Thieves Guild
    12: (30, 2, (32, 13)),   # Fawn, Tools of Trade
    11: (37, 53, (34, 21)),  # Dawn (only while open)
}

# Towns with Food shops reachable on foot: map_id -> (portal_x, portal_y, food_stand_xy)
# Rations are 1 gold each everywhere (LairWare Shop case 1).
# Castle British has none: its cook has no counter (LairWare Transact).
_FOOD_TOWNS: dict[int, tuple[int, int, tuple[int, int]]] = {
    3: (46, 19, (48, 49)),   # Britain
    4: (34, 16, (31, 17)),   # Yew
    6: (7, 44, (26, 25)),    # Grey
    11: (37, 53, (29, 41)),  # Dawn (only selected when Dawn is open)
    # Fawn's Food For Thought (vendor.xml; Mintol at (25, 51) behind the
    # counter, Shop case 1 from row 49): the food run left it out, and a
    # party on Fawn's strip, two steps from the gate, sailed past a pirate
    # for Yew (batch 89c1bf4 b9 seed 90 starved there with 4,665 gold).
    12: (30, 2, (25, 49)),   # Fawn
    10: (56, 31, (52, 33)),  # Death Gulch (only from its own strip, below)
}
# Death Gulch's gate and its grocer: a party on the town's strip (55-58,
# 31-40, walled by water and mountains; gate 7's site (58, 31) is in a
# mountain pocket) has no way off but a ship. Waiting for a pirate there it
# buys its food in Death Gulch (seed 8 at bdbd73a starved on the strip with
# 4,976 gold). From anywhere else Death Gulch is never a food run.
_DEATH_GULCH_PORTAL = (56, 31)
# Death Gulch's way to its grocer: the south path round the front door and
# one key for (33, 32), no guard to bribe (_death_gulch_way; user
# 2026-12-02). The run's gold is the food's: a pack of 25 rations a member
# (1 gold a ration, LairWare Shop case 1), so a trip in buys something.
_DG_FOOD_KEYS = 1
_DG_FOOD_GOLD_A_MEMBER = 25
# The tile Death Gulch's gate puts the party on, and how far from it the
# refuge's rest spot reaches (_dg_rest_spot): the way in, short of the
# daemon standing at (4, 32) and the first door (12, 32).
# Rations a member on the stranded party's food run at Death Gulch, gold
# allowing: ~20,000 surface moves (a ration every ~10).
_DG_STRANDED_FOOD = 2000
_DG_ENTRY = (1, 32)
_DG_REST_RADIUS = 2

# Towns with Healers reachable on foot: map_id -> (portal_x, portal_y, healer_stand_xy)
_HEALER_TOWNS: dict[int, tuple[int, int, tuple[int, int]]] = {
    1: (45, 18, (46, 26)),   # Castle British
    4: (34, 16, (48, 10)),   # Yew
    5: (6, 13, (50, 50)),    # Moon
    11: (37, 53, (21, 42)),  # Dawn
}

# A paid Heal (planner.paid_heal_affordable) only from a healer this close:
# path steps on foot from a Sosaria tile to a healer town's gate. 200 HP of
# Sanctu is ~10 casts and ~100 turns of MP regen; ten steps there and ten
# back is ~20 turns, and that short a walk stays a side trip, never a detour.
_PAID_HEAL_WALK = 10
# Talks with the healer per visit and patient before the paid Heal gives
# up (a talk that buys it ends the wound, so two allow one interrupted try).
_PAID_HEAL_TALKS_PER_VISIT = 2
# Goals whose errand comes before a paid Heal.
_PAID_HEAL_SKIP_GOALS = (
    Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON, Goal.BUY_KEYS, Goal.BUY_TORCHES,
)

# Broad Sosaria mainland patrol route for grinding & exploration
_SOSARIA_PATROL: tuple[tuple[int, int], ...] = (
    (44, 22),
    (34, 18),
    (24, 24),
    (14, 34),
    (12, 42),
    (28, 46),
    (38, 48),
    (50, 48),
    (52, 32),
    (48, 22),
)


def _key_to_unicode(key: int) -> str:
    """Return the pygame unicode string corresponding to a key constant."""
    if pygame.K_a <= key <= pygame.K_z:
        return chr(ord("a") + (key - pygame.K_a))
    if pygame.K_0 <= key <= pygame.K_9:
        return chr(ord("0") + (key - pygame.K_0))
    if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
        return "\r"
    if key == pygame.K_SPACE:
        return " "
    return ""


def _able(party) -> list[tuple[int, Any]]:
    """``(1-based index, member)`` for members who can Transact or bribe:
    neither dead nor ashes (LairWare Transact, UltimaMain.c:2302-2305, and
    Other's CheckAlive; "Incapacitated!"). Seed 3 at bdbd73a picked its
    food buyer by least food among the not-dead, the Fighter in ashes, and
    Talked through it at Britain's grocer ~44,000 times until all starved."""
    return [(i + 1, m) for i, m in enumerate(party.members) if not m.is_disabled()]


def _char_to_key(ch: str) -> int | None:
    """Map a single ASCII character to its pygame.K_* constant."""
    c = ch.lower()
    if "a" <= c <= "z":
        return pygame.K_a + (ord(c) - ord("a"))
    if "0" <= c <= "9":
        return pygame.K_0 + (ord(c) - ord("0"))
    if c == " ":
        return pygame.K_SPACE
    if c in ("\r", "\n"):
        return pygame.K_RETURN
    return None


#: Castle of Death's gate on Sosaria (the "exodus" portal).
_EXODUS_GATE = (10, 53)

#: The screens one-goal mode may stop on.
_MAP_SCREENS = ("OverworldScreen", "TownScreen", "DungeonScreen")


def panel_goal(screen, raid_strategy: str = "death-gulch") -> str | None:
    """The main goal the party panel shows for ``screen`` (as
    screens/base.py and ui/stats_panel.py read it): a fight shows the map
    it was raised from."""
    party = getattr(screen, "party", None)
    if party is None or not getattr(party, "members", None):
        return None
    src = screen
    while not hasattr(src, "map_id") and getattr(src, "return_screen", None) is not None:
        src = src.return_screen
    map_id = getattr(src, "map_id", getattr(party, "map_id", 0))
    goal_map_id = getattr(getattr(src, "game_map", None), "id", None) or map_id
    return evaluate_goal(
        party, map_id=goal_map_id, raid_strategy=raid_strategy
    ).value


def _safe_stop(screen) -> bool:
    """Back on a map screen with nothing pending: no prompt, no shot's
    playback, no gem view or Ztats window."""
    if type(screen).__name__ not in _MAP_SCREENS:
        return False
    if getattr(getattr(screen, "text_log", None), "is_waiting_for_input", False):
        return False
    if getattr(screen, "cannon_fx_playing", False) or getattr(screen, "gem_view_active", False):
        return False
    if getattr(screen, "is_finished", False):
        return False
    return getattr(getattr(screen, "stats_panel", None), "inspect_index", None) is None


class AutoPlayController:
    """Drives the live StateMachine via real pygame.KEYDOWN events."""

    MIN_INTERVAL = 0.01
    MAX_INTERVAL = 0.50

    def __init__(
        self,
        enabled: bool = False,
        step_interval: float = 0.08,
        tracer=None,
        raid_strategy: str = "dungeon",
    ) -> None:
        self.enabled = enabled
        self.tracer = tracer
        self.raid_strategy = raid_strategy
        self._raid_cooldown_until: int = 0
        self.step_interval = max(self.MIN_INTERVAL, min(self.MAX_INTERVAL, step_interval))
        self._timer: float = 0.0
        # --stop-before-exodus: hand the party over at the Castle of Death's gate,
        # once (F9 after that goes on in).
        self.stop_before_exodus = False
        self._stopped_before_exodus = False
        # F8, one goal: autoplay switches itself off at the first safe
        # point after the panel's goal is no longer ``one_goal`` (the goal
        # when F8 was pressed, or at the first map screen after it when
        # there was none yet, e.g. on the roster).
        self.one_goal_mode = False
        self.one_goal: str | None = None
        self._key_queue: deque[int] = deque()
        # The screen the queued keys were typed for (``_queue_text``).
        self._queue_screen: str | None = None
        self._screen_name: str | None = None
        self._patrol_idx: int = 0
        self._shop_member_idx: int = 1
        self._shop_item_letter: str = "b"
        self._ready_member_idx: int = 1
        self._ready_item_letter: str = "b"
        self._wear_member_idx: int = 1
        self._wear_item_letter: str = "b"
        self._join_gold_member_idx: int = 1
        self._town_danger_tiles: set[tuple[int, int]] = set()
        self._hand_from_idx: int = 1
        self._hand_to_idx: int = 2
        self._hand_item: tuple[str, str] = ("w", "b")
        self._food_packs: int = 1
        self._heal_patient_idx: int = 1
        self._talk_dir_key: int = pygame.K_UP
        # Overworld threat geometry for this tick (None off the overworld).
        self._threats = None
        self._overworld_avoid: set[tuple[int, int]] = set()
        # Trip follower state (the single owner of B/X).
        self._trip: TripPlan | None = None
        self._trip_frigates: frozenset[tuple[int, int]] = frozenset()
        self._trip_planned_at = 0
        self._whirl_guess = 0
        # Headwind hold (_move_toward): turns held in a row, and the wind held for.
        self._wind_hold_n = 0
        self._wind_hold_wind = None
        # (wind, goals) a hold was given up for: the wind-legal route rules.
        self._wind_commit = None
        self._whirl_missing = False
        # Landing hold near the whirlpool: turn it began, and the turn
        # before which no new hold starts.
        self._whirl_hold_from: int | None = None
        self._whirl_hold_until = 0
        self._whirl_reboard_until = 0
        self._trip_stuck = 0
        self._trip_still = 0  # turns on one tile; only a move resets it
        self._cure_latch = None  # the dungeon state whose poison went dire
        self._cure_mode = False
        self._trip_last_pos: tuple[int, int] | None = None
        # Dropped-chest stall tracking (_chest_stalled): [(map, chest), best
        # walk, move it was reached, move last seen], and given-up chests.
        self._chest_track: list | None = None
        self._chest_shun: dict[tuple[int, tuple[int, int]], int] = {}
        self._patrol_target: tuple[int, int] | None = None
        # [(gate src, dst), turns near it]: the bound on a moongate leg.
        self._gate_wait: list | None = None
        # Land tile the pirate hunt committed to (see _hunt_target).
        self._hunt_target: tuple[int, int] | None = None
        self._reach_cache = None
        # Coast tiles where a capture wait timed out, per map id.
        self._last_transition: Transition | None = None
        self._ow_turn = 0
        self._blocked_tiles: dict[tuple[int, int], int] = {}
        self._fleeing = False
        # Dragon breath on foot: [first turn, HP then, last turn] of the
        # escape, and the turn before which no new refuge starts.
        self._escape_log: list[int] | None = None
        self._refuge_until = 0
        # A member lacking a wanted mark is not safe for its rod (dungeon).
        self._rod_heal_wanted = False
        # Turning back in a dungeon (item 5), latched per dungeon visit.
        self._retreating = False
        self._retreat_state = None
        self._ladder_wait_at = None
        self._ladder_waited = 0
        self._gave_up_state = None

    def toggle(self) -> bool:
        """Flip autoplay enabled state and clear any queued keystrokes."""
        self.enabled = not self.enabled
        self.one_goal_mode, self.one_goal = False, None
        self._key_queue.clear()
        self._timer = 0.0
        return self.enabled

    def full_autoplay_key(self) -> bool:
        """F9: in one-goal mode, carry on as Full Autoplay (no stop);
        otherwise toggle."""
        if self.enabled and self.one_goal_mode:
            self.one_goal_mode, self.one_goal = False, None
            return True
        return self.toggle()

    def _panel_goal(self, screen) -> str | None:
        return panel_goal(screen, raid_strategy=self.raid_strategy)

    def _descend_mp_short(self, party) -> bool:
        return descend_mp_short(party)

    def one_goal_key(self, state_machine) -> bool:
        """F8: autoplay just until the next main goal. Off (or in Full
        Autoplay): one-goal mode on the goal the panel shows now. In
        one-goal mode: autoplay off."""
        if self.enabled and self.one_goal_mode:
            return self.toggle()
        if not self.enabled:
            self.toggle()
        self.one_goal_mode = True
        self.one_goal = self._panel_goal(state_machine.current_screen)
        state_machine.autoplay_enabled = True
        state_machine.autoplay_one_goal = True
        return True

    def _one_goal_reached(self, state_machine) -> bool:
        """One-goal mode: at a safe point (a map screen, no prompt, no queued
        keys, no shot playing) the panel's goal is no longer the one F8
        recorded. Castle of Death's gate is --stop-before-exodus's to stop at."""
        screen = state_machine.current_screen
        if not self.one_goal_mode or self._key_queue or not _safe_stop(screen):
            return False
        if self.one_goal is None:
            self.one_goal = self._panel_goal(screen)
            return False
        if self.stop_before_exodus and not self._stopped_before_exodus:
            party = getattr(screen, "party", None)
            if (
                type(screen).__name__ == "OverworldScreen"
                and getattr(screen, "map_id", 0) == 0  # Sosaria, not Ambrosia
                and party is not None
                and (party.x, party.y) == _EXODUS_GATE
            ):
                return False
        return self._panel_goal(screen) != self.one_goal

    def _stop_one_goal(self, state_machine) -> None:
        self.toggle()
        state_machine.autoplay_enabled = False
        log = getattr(state_machine.current_screen, "text_log", None)
        if log is not None:
            # "Goal done" would overstate it: leaving a map can change the
            # panel's goal too. Name what comes next instead.
            from py_exodus.ui.party_panel import GOAL_LABELS

            nxt = self._panel_goal(state_machine.current_screen)
            label = GOAL_LABELS.get(nxt, nxt) if nxt and nxt != "done" else None
            log.add_message(f"Autoplay stops. Next: {label}." if label else "Autoplay stops.")

    def adjust_speed(self, faster: bool) -> float:
        """Adjust step interval faster or slower, clamped to [0.01, 0.50]."""
        if faster:
            self.step_interval = max(self.MIN_INTERVAL, round(self.step_interval * 0.7, 3))
        else:
            self.step_interval = min(self.MAX_INTERVAL, round(self.step_interval / 0.7, 3))
        return self.step_interval

    def update(self, dt: float, state_machine: StateMachine) -> bool:
        """Advance step timer and emit steps when enabled."""
        if not self.enabled:
            # Switched off (game won, party dead, the gate).
            self.one_goal_mode, self.one_goal = False, None
        state_machine.autoplay_enabled = self.enabled
        state_machine.autoplay_step_interval = self.step_interval
        state_machine.autoplay_one_goal = self.one_goal_mode
        if not self.enabled:
            return False
        if getattr(state_machine.current_screen, "victory_exit_pending", False):
            # A won fight closes itself after its warbles (CombatScreen
            # VICTORY_EXIT_DELAY): no key and no step while it plays.
            self._timer = 0.0
            return False
        self._timer += dt
        stepped = False
        steps_this_frame = 0
        while self._timer >= self.step_interval and steps_this_frame < 4:
            if self.one_goal_mode and self._one_goal_reached(state_machine):
                self._stop_one_goal(state_machine)
                break
            self._timer -= self.step_interval
            self.step(state_machine)
            stepped = True
            steps_this_frame += 1
            if not self.enabled:  # a step turned autoplay off (--stop-before-exodus)
                self.one_goal_mode, self.one_goal = False, None
                break
        if self._timer >= self.step_interval:
            # Cap backlog so slow frames never starve pygame.event.get() (F9 toggle).
            self._timer = 0.0
        return stepped

    _WHY_SKIP = frozenset({"_emit_key", "_step_or_unlock", "_move_toward", "_attack"})

    def _emit_key(self, state_machine: StateMachine, key: int | str, guarded: bool = True) -> int:
        typed = None
        if isinstance(key, str):  # a shifted letter from _queue_text(keep_case=True)
            typed, key = key, _char_to_key(key)
        # Trace "why": the autoplay functions that chose this key (nearest
        # first), so a loop in a trace names its branch.
        f = sys._getframe(1)
        why: list[str] = []
        while f is not None and len(why) < 3:
            name = f.f_code.co_name
            if name in ("step", "_step"):
                break
            if name not in self._WHY_SKIP and f.f_code.co_filename == __file__:
                why.append(f"{name}:{f.f_lineno}")
            f = f.f_back
        self._last_why = "<".join(why) or None
        self._last_chain = frame_chain(sys._getframe(1), __file__)
        if guarded:
            key = self._lane_guard(state_machine, key)
        event = pygame.event.Event(
            pygame.KEYDOWN,
            key=key,
            mod=pygame.KMOD_SHIFT if typed else 0,
            unicode=typed or _key_to_unicode(key),
        )
        state_machine.handle_event(event)
        return key

    def _queue_text(self, text: str, enter: bool = True, keep_case: bool = False) -> None:
        """Queue ``text`` as key presses. With ``keep_case`` an uppercase
        letter is queued as the character itself and sent shifted, so a
        typed name keeps its capitals."""
        self._queue_screen = self._screen_name
        for ch in text:
            k = _char_to_key(ch)
            if k is not None:
                self._key_queue.append(ch if keep_case and ch.isupper() else k)
        if enter:
            self._key_queue.append(pygame.K_RETURN)

    # The panel's "what now" line (autoplay/subgoal.py): named once per
    # step from the code that chose the key; it only reads.
    subgoal: Subgoal | None = None
    _subgoals: SubgoalTracker | None = None
    _last_chain: tuple[str, ...] = ()

    def step(self, state_machine: StateMachine) -> int | None:
        """Emit one logical input step for the active screen (traced when a tracer is set)."""
        self._last_why = None
        self._last_chain = ()
        before = subgoal_snapshot(state_machine)
        key = self._step(state_machine)
        if self._subgoals is None:
            self._subgoals = SubgoalTracker()
        self.subgoal = self._subgoals.update(self, state_machine, before, key, self._last_chain)
        state_machine.autoplay_subgoal = self.subgoal
        if self.tracer is not None:
            self.tracer.record_step(
                state_machine, key, why=self._last_why,
                sub=self.subgoal.trace_text() if self.subgoal is not None else None,
            )
        return key

    def _step(self, state_machine: StateMachine) -> int | None:
        state_machine.autoplay_enabled = self.enabled
        state_machine.autoplay_step_interval = self.step_interval
        screen = state_machine.current_screen
        self._threats = None
        self._overworld_avoid = set()
        if screen is None:
            return None

        screen_name = type(screen).__name__
        self._screen_name = screen_name
        # The Book or a quick-reference card is up over the game (the player
        # opened it): nothing is typed into it, and the queued keys wait for
        # the game screen to come back.
        if screen_name in ("BookScreen", "QuickRefScreen"):
            return None
        # The player's Ztats window is up (modal, any key closes it): leave
        # it for the player rather than closing it with a queued key.
        if getattr(getattr(screen, "stats_panel", None), "inspect_index", None) is not None:
            return None
        screen_party = getattr(screen, "party", None)
        # The game is won: no goal is left, so autoplay switches itself off
        # (the way the toggle does) and never answers the player's prompts.
        if screen_party is not None and (
            getattr(screen_party, "exodus_defeated", 0) > 0 or getattr(screen_party, "exodus_cards_status", 0) == 0xF
        ):
            self._key_queue.clear()
            self.enabled = False
            state_machine.autoplay_enabled = False
            return None
        # A card's flicker holds the keys (the won game is caught above).
        if screen_name == "FinalScreen":
            self._key_queue.clear()
            return None
        if (
            screen_name not in ("StartScreen", "RosterScreen")
            and screen_party is not None
            and bool(screen_party.members)
            and screen_party.is_party_dead()
        ):
            self._key_queue.clear()
            self.enabled = False
            state_machine.autoplay_enabled = False
            return None

        # A fight that starts while keys are queued for the screen before it
        # (a light spell's "member, spell" after its C) must not get them:
        # they opened the Cleric's spell menu, which Auto-Combat never
        # answers, and the fight waited forever (baseline 672848a: 24 of 92
        # seeds stalled at "Cleric Spell? (A-P):").
        if self._key_queue and screen_name == "CombatScreen" and self._queue_screen != "CombatScreen":
            self._key_queue.clear()

        if self._key_queue:
            return self._emit_key(state_machine, self._key_queue.popleft())

        if screen_name == "StartScreen":
            if getattr(screen, "game_over", False):
                self._key_queue.clear()
                self.enabled = False
                state_machine.autoplay_enabled = False
                return None
            return self._step_start(state_machine)
        if screen_name == "RosterScreen":
            return self._step_roster(state_machine, screen)
        if screen_name == "CombatScreen":
            return self._step_combat(state_machine, screen)
        if screen_name == "DungeonScreen":
            return self._step_dungeon(state_machine, screen)
        if screen_name in ("OverworldScreen", "TownScreen"):
            return self._step_2d(state_machine, screen)

        return None

    def _step_start(self, state_machine: StateMachine) -> int:
        from py_exodus.paths import party_save_path

        save_path = party_save_path()
        if save_path.exists():
            return self._emit_key(state_machine, pygame.K_j)
        return self._emit_key(state_machine, pygame.K_2)

    def _step_roster(self, state_machine: StateMachine, screen) -> int | None:
        if screen.text_log.is_waiting_for_input:
            prompt = (getattr(screen.text_log, "current_prompt", "") or "").lower()
            # An empty roster gets the one tested party, the same four that
            # scripts/reset_new_game.py writes (user 2026-11-22).
            from py_exodus.autoplay.batch import PARTY_SETUP

            name, sex, race, prof, st, dx, it, ws = PARTY_SETUP[len(screen.roster) % len(PARTY_SETUP)]
            if "name" in prompt:
                self._queue_text(name, enter=True, keep_case=True)
            elif "strength" in prompt:
                self._queue_text(str(st), enter=True)
            elif "dexterity" in prompt:
                self._queue_text(str(dx), enter=True)
            elif "intelligence" in prompt:
                self._queue_text(str(it), enter=True)
            elif "wisdom" in prompt:
                self._queue_text(str(ws), enter=True)
            elif "sex" in prompt:
                self._queue_text(sex, enter=False)
            elif "race" in prompt:
                self._queue_text(race[0], enter=False)  # Elf, Dwarf, Bobbit, Fuzzy
            elif "profession" in prompt or "class" in prompt:
                self._queue_text(prof[0], enter=False)  # Thief, Fighter, Cleric, Wizard
            else:
                return self._emit_key(state_machine, pygame.K_RETURN)
            if self._key_queue:
                return self._emit_key(state_machine, self._key_queue.popleft())
            return None

        if len(screen.party.members) < 4:
            if len(screen.roster) > len(screen.party.members):
                char = screen.roster[screen.selected_roster_idx]
                in_party = any(m.character is char for m in screen.party.members)
                if in_party:
                    return self._emit_key(state_machine, pygame.K_DOWN)
                return self._emit_key(state_machine, pygame.K_a)
            return self._emit_key(state_machine, pygame.K_c)

        return self._emit_key(state_machine, pygame.K_e)

    def _step_combat(self, state_machine: StateMachine, screen) -> int | None:
        self._grind_dead = 0  # a fight: the grind's spot is not dead
        if not getattr(getattr(screen, "arena", None), "ship_battle", False):
            self._grind_idle = 0  # a land fight ends a monster hunt
        if hasattr(screen, "auto_combat_interval"):
            screen.auto_combat_interval = self.step_interval
            if getattr(screen, "_auto_combat_timer", 0.0) > self.step_interval:
                screen._auto_combat_timer = self.step_interval
        if screen.arena.is_finished:
            self._key_queue.clear()
            if screen.arena.is_victory:
                return None  # a victory closes by itself (update waits)
            return self._emit_key(state_machine, pygame.K_RETURN)
        if not screen.auto_combat:
            return self._emit_key(state_machine, pygame.K_TAB)
        return None

    def _eval_goal(self, party, map_id=None):
        return evaluate_goal(
            party, map_id=map_id, raid_strategy=self.raid_strategy
        )

    def _next_shrine(self, party):
        return next_shrine_goal(party)

    def _step_shrine(self, state_machine: StateMachine, screen) -> int | None:
        """Answer the LairWare shrine prompts: offer toward the current
        planner.SHRINE_PLAN step only; offer 0 (or pick nobody) when that
        step belongs to another shrine or is out of gold."""
        from py_exodus.world import shrine

        party = screen.party
        goal = self._next_shrine(party)
        on_plan = goal is not None and goal[1] == shrine.shrine_stat(party.x)
        member = party.members[goal[0]] if on_plan else None
        spendable = max(0, party.gold - SHRINE_RESERVE) // 100
        if screen.text_log.current_prompt == shrine.PROMPT_WHO:
            if member is not None and member.gold >= 100 and spendable >= 1:
                return self._emit_key(state_machine, pygame.K_1 + goal[0])
            return self._emit_key(state_machine, pygame.K_0)
        chosen = party.get_member(screen.shrine_member or 0)
        if member is None or chosen is not member:
            return self._emit_key(state_machine, pygame.K_0)
        amt = min(9, member.gold // 100, spendable, goal[3] - getattr(member, goal[1], 0))
        return self._emit_key(state_machine, pygame.K_0 + max(0, amt))


    @staticmethod
    def _screen_map_id(screen, party) -> int:
        raw_id = getattr(getattr(screen, "game_map", None), "id", None)
        if raw_id is None:
            raw_id = getattr(screen, "map_id", getattr(party, "map_id", 0))
        if isinstance(raw_id, str) and raw_id.lower() == "ambrosia":
            return 13
        try:
            return int(raw_id)
        except (TypeError, ValueError):
            return getattr(party, "map_id", 0)

    def _step_dungeon(self, state_machine: StateMachine, screen) -> int | None:
        party = screen.party
        # The mark a living member still needs here (the red-hot rod).
        mark_map = {
            DungeonTile.MARK_KINGS: 0,
            DungeonTile.MARK_FIRE: 1,
            DungeonTile.MARK_SNAKE: 2,
            DungeonTile.MARK_FORCE: 3,
        }
        cur_tile = getattr(screen.state, "current_tile", None)
        # On a mark: touch it with a member who is safe to burn, heal one
        # first, or (neither) step off. ``rod`` is None off a mark or when
        # nobody living needs this one.
        rod = self._rod_plan(party, mark_map[cur_tile]) if cur_tile in mark_map else None
        need_idx = rod[1] if rod is not None and rod[0] == "touch" else None

        if screen.text_log.is_waiting_for_input:
            # LairWare dungeonmech (UltimaDngn.c:300-318, ledger D-12): every
            # command on a mark asks who touches the rod; one member per ask.
            prompt = (getattr(screen.text_log, "current_prompt", "") or "").lower()
            if "touch" in prompt and need_idx is not None:
                return self._emit_key(state_machine, pygame.K_0 + need_idx)
            # A fountain asks who drinks after every command on it, and again
            # after each drink (UltimaDngn.c:228-279): a heal or cure
            # fountain gets the members who need it, one per ask; acid,
            # poison and plain ones never (autoplay round 1, item 1).
            if "drink" in prompt:
                drinker = self._fountain_drinker(party, cur_tile)
                if drinker is not None:
                    return self._emit_key(state_machine, pygame.K_0 + drinker)
            # Anything else, a fountain nobody needs included, is left with Esc.
            return self._emit_key(state_machine, pygame.K_ESCAPE)

        dmap = getattr(screen, "dungeon_map", None) or getattr(screen, "dmap", None) or screen.state.dmap
        goal = self._eval_goal(party, self._screen_map_id(screen, party))

        # A member out of food is fed from the others before anything else
        # (seed 3: the Fighter at 0 while two others had 100 in the Fires
        # of Hell; it starved to death and kept dying after each raising).
        feed_key = self._maybe_feed(state_machine, party) or self._maybe_spread_gold(state_machine, party)
        if feed_key is not None:
            return feed_key

        # A fight in here can end with a member's spare Bow readied (brief
        # item B, user ruling 2026-11-25): ready the Exotic again first. On
        # the surface and in towns ``_maybe_manage_gear`` does it.
        bow_idx = next(
            (
                i + 1
                for i, m in enumerate(party.members)
                if not m.is_dead() and best_owned_weapon(m) == WeaponType.EXOTIC
                and m.weapon == SPARE_BOW
            ),
            None,
        )
        if bow_idx is not None:
            letter = chr(ord("a") + list(WeaponType).index(WeaponType.EXOTIC))
            self._queue_text(f"{bow_idx}{letter}", enter=False)
            return self._emit_key(state_machine, pygame.K_r)

        # On a mark that a living member still needs: pass a turn, and the
        # rod asks again (S is not a dungeon command, UltimaDngn.c:152).
        if need_idx is not None:
            return self._emit_key(state_machine, pygame.K_SPACE)
        # A member who needs the mark but would be left under half health:
        # heal on the spot first (the rod asks again after the cast).
        if rod is not None and rod[0] == "heal":
            self._queue_text(rod[1], enter=False)
            return self._emit_key(state_machine, pygame.K_c)

        # The marks wanted here: the goal's, while a living member lacks one
        # and can be made safe for its rod (now, by a cast or a wait, or at
        # a heal fountain within a level of the mark; item 2).
        mark_tiles = {0: DungeonTile.MARK_KINGS, 1: DungeonTile.MARK_FIRE,
                      2: DungeonTile.MARK_SNAKE, 3: DungeonTile.MARK_FORCE}
        goal_marks = (
            (0,) if goal == Goal.GET_MARK_KINGS
            else (1, 2, 3) if goal == Goal.GET_REMAINING_MARKS
            else ()
        )

        def _reachable(mark_idx: int) -> bool:
            plan = self._rod_plan(party, mark_idx)
            if plan is None:
                return False
            if plan[0] != "off":
                return True
            # "off": nobody safe, no heal, no wait helps. A heal fountain
            # near the mark still does, unless someone is under 10 rations.
            if not mark_reachable(party, mark_idx):
                return False
            marks = self._find_dungeon_tiles(dmap, {mark_tiles[mark_idx]})
            heals = self._find_dungeon_tiles(dmap, {DungeonTile.FOUNTAIN_HEAL})
            return any(abs(hz - mz) <= self._FOUNTAIN_LEVELS for *_m, mz in marks for *_h, hz in heals)

        wanted_marks = [
            i for i in goal_marks
            if self._find_dungeon_tiles(dmap, {mark_tiles[i]}) and _reachable(i)
        ]
        # A member who lacks a wanted mark and is not safe to burn (the rod
        # would wait, or can do nothing) wants a heal fountain first.
        self._rod_heal_wanted = any(
            (plan := self._rod_plan(party, i)) is not None and plan[0] in ("wait", "off")
            for i in wanted_marks
        )

        # Dungeon-raid mode: when no mark is wanted here, raid safe chests.
        if self.raid_strategy == "dungeon" and not wanted_marks:
            from py_exodus.autoplay.dungeon_raid import step_dungeon_raid

            raid_key = step_dungeon_raid(self, state_machine, screen, dmap, party, cur_tile)
            if raid_key is not None:
                return raid_key

        # A chest underfoot: open it the safe way (APPAR UNEM, or G with no
        # caster alive in a party strong enough for a trap). Never waits for
        # MP and never goes looking for chests (user 2026-11-22).
        if cur_tile == DungeonTile.CHEST:
            opener = self._chest_opener(party)
            weak = any(m.is_dead() for m in party.members) or any(
                m.level < self._CHEST_RISK_LEVEL for m in party.members
            )
            if opener is not None and (opener[0] == "cast" or not weak):
                return self._open_chest(state_machine, party)

        # Item 5: turn back when a living member is under the bar for this
        # level or the next one down on the way to the mark (planner
        # dungeon_turn_back); go on again only past the mark level's bar
        # plus a margin (dungeon_may_resume), so it never see-saws on a
        # ladder. The latch belongs to this dungeon visit.
        starving = any(not m.is_dead() and m.food <= 0 for m in party.members)
        if self._retreat_state is not screen.state:
            self._retreat_state = screen.state
            self._retreating = False
        mark_z = None
        if wanted_marks and not starving:
            mark_z = min(
                z for *_xy, z in self._find_dungeon_tiles(dmap, {mark_tiles[i] for i in wanted_marks})
            )
            if self._retreating:
                if dungeon_may_resume(party, mark_z):
                    self._retreating = False
            elif dungeon_turn_back(party, screen.state.z, mark_z):
                self._retreating = True
        else:
            self._retreating = False

        # Poison: ALCORT on the spot when a Cleric or Druid has the 35 MP.
        poisoned = next(
            (i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.status == Status.POISONED),
            None,
        )
        # Cure mode latches once poison is dire, until nobody is poisoned or
        # the party leaves (a new dungeon state): the bar is lower a level
        # up, so a climb toward a cure used to drop the cure and walk back
        # down, see-sawing on the ladder (review 2026-11-25).
        if poisoned is None:
            self._cure_latch = None
        elif self._poison_dire(party, screen.state.z):
            self._cure_latch = screen.state
        self._cure_mode = poisoned is not None and self._cure_latch is screen.state
        if self._cure_mode:
            alcort = POLICY.find_spell_caster(party, Spell.ALCORT, min_mp=35)
            if alcort is not None:
                self._queue_text(self._cast_text(party, alcort[0], Spell.ALCORT, f"h{poisoned}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)

        # A cure fountain (poison, any level, nearest by steps) or a heal
        # fountain (a real HP need, this level or one up or down) comes
        # before leaving: free, and no MP spent (autoplay round 1, item 1).
        # Not while anyone starves (that leaves at once, below).
        if not any(not m.is_dead() and m.food <= 0 for m in party.members):
            fountains = self._fountain_goals(
                party, dmap, screen.state.z, (screen.state.x, screen.state.y)
            )
            here = (screen.state.x, screen.state.y, screen.state.z)
            if here in fountains and self._fountain_drinker(party, cur_tile) is not None:
                # On it with someone to drink: a pass, and the fixture asks.
                return self._emit_key(state_machine, pygame.K_SPACE)
            fountains.discard(here)
            if fountains:
                key = find_dungeon_step(
                    dmap, screen.state.x, screen.state.y, screen.state.z, screen.state.dir,
                    fountains,
                    penalty_tiles=self._find_dungeon_tiles(dmap, {DungeonTile.GREMLINS}),
                )
                # A fountain trip down a ladder waits for the healer's MP
                # like any other descent (item 5).
                if key == pygame.K_d and self._descend_mp_short(party) and self._gave_up_state is not screen.state:
                    return self._ladder_wait(state_machine, screen)
                if key is not None:
                    return self._move_lit(state_machine, screen, party, cur_tile, key)

        # Nobody safe, no MP yet, no heal fountain near, but standing here
        # gets there (a healer's MP or HP regen): pass the turn on the rod
        # (no encounter roll on a fixture, UltimaDngn.c:183-341).
        if rod is not None and rod[0] == "wait":
            return self._emit_key(state_machine, pygame.K_SPACE)

        # A mark nobody can touch safely and nothing here can fix (see
        # _reachable) is not walked to or back onto: the party leaves, and
        # the planner's loop guard (planner.mark_reachable) keeps it from
        # walking straight back in. The mark stays a goal until every
        # living member has it, so the party comes back for it.
        # Turning back with no fountain near: a healer with MP heals the
        # member furthest under the mark level's bar on the spot; otherwise
        # the party leaves, if the surface can heal it (it rests indoors).
        # A party that can't be healed out there gains nothing by leaving
        # and walking back in: it goes on.
        # A ladder wait that could not end (_ladder_wait) leaves for the
        # rest of this visit.
        leaving = self._gave_up_state is screen.state
        if self._retreating and mark_z is not None:
            cast = self._dungeon_heal_cast(party, mark_z)
            if cast is not None:
                self._queue_text(cast, enter=False)
                return self._emit_key(state_machine, pygame.K_c)
            # A give-up stands: a retreat that can't rest outside must not
            # turn it back into a descent past the MP wait (review
            # 2026-11-25).
            leaving = leaving or self._can_rest_indoors(party, goal)

        target_tiles: set[tuple[int, int, int]] = set()
        if wanted_marks and not leaving:
            target_tiles = self._find_dungeon_tiles(dmap, {mark_tiles[i] for i in wanted_marks})

        # Anyone at 0 food is starving: leave now, Mark or not
        # (batch 1c7525f: members hit 0 on the Fire dungeon's level 4 and
        # the party went on down to level 7).
        if any(not m.is_dead() and m.food <= 0 for m in party.members):
            target_tiles = set()

        if not target_tiles:
            target_tiles = {(1, 1, 0)}

        if (screen.state.x, screen.state.y, screen.state.z) == (1, 1, 0) and target_tiles == {(1, 1, 0)}:
            return self._emit_key(state_machine, pygame.K_k)

        # Gremlins take 100 food from a member per tile stepped on (batch
        # 1c7525f: about 13 of 49 wipes starved after the Fire dungeon).
        # Cross as few as possible; the tile clears once triggered.
        key = find_dungeon_step(
            dmap,
            screen.state.x,
            screen.state.y,
            screen.state.z,
            screen.state.dir,
            target_tiles,
            penalty_tiles=self._find_dungeon_tiles(dmap, {DungeonTile.GREMLINS}),
        )
        # Down a ladder only with the healer's two Sanctus: short, wait on
        # the ladder (no encounter roll there) while the food allows.
        if key == pygame.K_d and self._descend_mp_short(party) and self._gave_up_state is not screen.state:
            return self._ladder_wait(state_machine, screen)
        if key is not None:
            return self._move_lit(state_machine, screen, party, cur_tile, key)
        return self._emit_key(state_machine, pygame.K_k)

    # A ladder MP wait that runs this long has an end it can't reach (the
    # healer gains about 1 MP per 4 turns, so 20 MP takes ~80): for the
    # rest of this visit the party heads for the exit and waits on no
    # ladder (the way out may itself go down: Fires of Hell z 6 at
    # (15, 12) is reached only from z 7). Live trace 2026-11-25,
    # trace_20261125-174431.
    _LADDER_WAIT_MAX = 160

    def _ladder_wait(self, state_machine, screen) -> int:
        """Pass on the ladder (no encounter roll there) for the healer's MP;
        past _LADDER_WAIT_MAX turns in a row, leave the dungeon instead."""
        st = screen.state
        here = (st.x, st.y, st.z)
        if self._ladder_wait_at != (st, here):
            self._ladder_wait_at = (st, here)
            self._ladder_waited = 0
        self._ladder_waited += 1
        if self._ladder_waited > self._LADDER_WAIT_MAX:
            self._gave_up_state = st
        return self._emit_key(state_machine, pygame.K_SPACE)

    # Light: a torch, else a Wizard's spell, else a Cleric's only when its
    # MP stays at the healer reserve the ladder wait and the heals need.
    _LIGHT_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_d)

    def _move_lit(self, state_machine, screen, party, cur_tile, key: int) -> int:
        """Emit a move, lighting the way first when the light is out. Only
        a move needs light: waiting (a ladder, the rod, a fountain) never
        lights. Live trace 2026-11-25 (trace_20261125-174431): the party
        waited on a Fires of Hell ladder for the Cleric's 20 MP, the light
        spell (10 turns) ran out, the light block cast it again at 15 MP,
        and the Cleric never reached 20 for ~8,000 steps. Not on the
        strange wind: it puts the light out after every command there
        (LairWare UltimaDngn.c:280-283, ledger D-12)."""
        if (
            key in self._LIGHT_KEYS
            and not getattr(screen.state, "is_torch_on", False)
            and cur_tile != DungeonTile.WIND_TRAP
        ):
            holder = next(
                (i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.torches > 0),
                None,
            )
            if holder is not None:
                # Ignite asks whose torch (LairWare Ignite, UltimaMain.c:1962-1966).
                self._queue_text(str(holder), enter=False)
                return self._emit_key(state_machine, pygame.K_i)
            light = POLICY.dungeon_light_caster(party)
            if light is not None:
                self._queue_text(light[1], enter=False)
                return self._emit_key(state_machine, pygame.K_c)
        return self._emit_key(state_machine, key)

    def _step_2d(self, state_machine: StateMachine, screen) -> int | None:
        if screen.text_log.is_waiting_for_input:
            from py_exodus.world import shrine

            if screen.text_log.current_prompt in (shrine.PROMPT_WHO, shrine.PROMPT_OFFER):
                return self._step_shrine(state_machine, screen)
            return self._handle_town_prompt(state_machine, screen)

        party = screen.party
        goal = self._eval_goal(party, self._screen_map_id(screen, party))
        if goal == Goal.DONE:
            return None

        if hasattr(screen, "avatar_x"):
            px, py = screen.avatar_x, screen.avatar_y
        else:
            px, py = party.x, party.y

        # A new party's Dagger and Cloth start unreadied (the C64, user
        # ruling 2026-12-04): ready and wear them before anything else, in
        # case a fight comes in the first moves.
        kit_key = self._maybe_ready_bare_kit(state_machine, party)
        if kit_key is not None:
            return kit_key

        # Pirate firing lanes and squid reach come before anything that
        # spends a turn (spells included).
        if type(screen).__name__ == "OverworldScreen" and getattr(screen, "game_map", None) is not None:
            escape_key = self._threat_escape(state_machine, screen, party, px, py)
            if escape_key is not None:
                return escape_key

        # A member out of food is fed from the others first (seed 3), the
        # dead included, so a raised member does not starve again at once.
        feed_key = self._maybe_feed(state_machine, party) or self._maybe_spread_gold(state_machine, party)
        if feed_key is not None:
            return feed_key

        # Cast resurrection spell on the spot if an able caster has enough MP
        dead_idx = next((i + 1 for i, m in enumerate(party.members) if m.status == Status.DEAD), None)
        if dead_idx is not None:
            caster = POLICY.find_spell_caster(party, Spell.SURMANDUM, min_mp=65)
            if caster is not None:
                self._queue_text(self._cast_text(party, caster[0], Spell.SURMANDUM, f"n{dead_idx}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)
        ash_idx = next((i + 1 for i, m in enumerate(party.members) if m.status == Status.ASH), None)
        if ash_idx is not None:
            caster = POLICY.find_spell_caster(party, Spell.ANJU_SERMANI, min_mp=75)
            if caster is not None:
                self._queue_text(self._cast_text(party, caster[0], Spell.ANJU_SERMANI, f"p{ash_idx}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)

        # A Thief's Death Gulch raid cures and heals once, at its end (user
        # rule for the thief-get experiment, 2026-12-02): the raid itself
        # stops once anyone is at 100 HP or under.
        defer_care = self._raid_defers_care(screen)

        # Cast ALCORT to cure poison on the spot if an able caster has >= 35 MP
        poison_idx = next((i + 1 for i, m in enumerate(party.members) if m.status == Status.POISONED), None)
        if poison_idx is not None and not defer_care:
            caster = POLICY.find_spell_caster(party, Spell.ALCORT, min_mp=35)
            if caster is not None:
                self._queue_text(self._cast_text(party, caster[0], Spell.ALCORT, f"h{poison_idx}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)

        # Heal detour if hurt (skip during BUY_FOOD/starvation, and skip/save MP during CURE_POISON unless <= 25 HP).
        # In a town or castle it is the town rest's decision (70% to start).
        in_town = type(screen).__name__ == "TownScreen"
        self._paid_heal_idx = self._paid_heal_patient(screen, party, goal, px, py)
        if (
            self._paid_heal_idx is None
            and not defer_care
            and (self._town_heal_due(screen, party) if in_town else needs_heal(party))
            and goal != Goal.BUY_FOOD
            and party.food > 0
            and (
                goal != Goal.CURE_POISON
                or any(not m.is_dead() and m.hp <= 25 for m in party.members)
            )
        ):
            saving_for_alcort = poison_idx is not None and all(
                m.hp > 25 for m in party.members if not m.is_dead()
            )
            caster = POLICY.find_spell_caster(
                party,
                Spell.SANCTU,
                min_mp=10,
                exclude_alcort_savers=saving_for_alcort,
            )
            if caster is not None:
                # Able members only (LairWare CheckAlive): a Sanctu on one in
                # ashes is refused, and it has the lowest HP, so every turn.
                hurt_candidates = [
                    (i + 1, m) for i, m in enumerate(party.members) if not m.is_disabled() and m.hp < m.max_hp
                ]
                hurt_idx = (
                    min(hurt_candidates, key=lambda im: im[1].hp / max(1, im[1].max_hp))[0]
                    if hurt_candidates
                    else 1
                )
                self._queue_text(self._cast_text(party, caster[0], Spell.SANCTU, f"c{hurt_idx}"), enter=False)
                return self._emit_key(state_machine, pygame.K_c)

        # TownScreen / City maps
        if type(screen).__name__ == "TownScreen":
            return self._step_town(state_machine, screen, party, px, py, goal)

        # OverworldScreen (Sosaria = 0, Ambrosia = 13)
        return self._step_overworld(state_machine, screen, party, px, py, goal)

    def _step_town(
        self, state_machine: StateMachine, screen, party, px: int, py: int, goal: Goal,
        roamers_ok: bool = False,
    ) -> int | None:
        self._sell_plan = None  # a talk in progress answers prompts, not steps
        # A Thief's raid puts off the cure and the heal to its end
        # (_raid_defers_care); set again below while chests remain.
        self._thief_raid_visit = None
        gmap = screen.game_map
        map_id = getattr(gmap, "id", getattr(screen, "map_id", party.map_id))
        # Ledger B-15 (LairWare Combat, UltimaSpellCombat.c:873-876): any
        # town fight turns every guard and Lord British into hunters for
        # the visit. Eight guards come to that fight (B-09) and Lord British
        # can't be hurt (B-11), so it is a hard fight at best. Keep out of
        # reach of hostile people, and once the guards hunt, bribe the one
        # at hand or walk out.
        pen_danger, roam_danger = self._town_danger_parts(gmap, map_id)
        full_danger = pen_danger | roam_danger
        # Read on the visit's first step, before anything is spent.
        dg_floor = map_id == _MAP_DEATH_GULCH and self._dg_raid_floor_met(screen, party)
        if self._town_alarm(gmap, map_id):
            self._town_danger_tiles = full_danger
            return self._flee_town(state_machine, gmap, party, px, py, full_danger)
        # A roaming hostile (Grey's thief) can stand across every route to a
        # goal; then go anyway (second pass, roamers_ok) rather than walk out
        # and back in forever. Penned ones (shop merchants) stay avoided.
        danger = pen_danger if roamers_ok else full_danger
        self._town_danger_tiles = danger
        # EXODUS (Castle of Death): the Cards, while a living member holds
        # every one still to insert. The dead insert nothing (LairWare
        # CheckAlive), so with the only holder dead the town logic below
        # takes the party out to a healer (RESURRECT_DEAD) and back.
        status = getattr(party, "exodus_cards_status", 0)
        if map_id == 2 and all(
            any(not m.is_disabled() and m.cards[card_idx] > 0 for m in party.members)
            for _tx, _ty, bit, _letter, card_idx in _EXODUS_PANELS
            if not (status & bit)
        ):
            for tx, ty, bit, letter, card_idx in _EXODUS_PANELS:
                if not (status & bit):
                    if (px, py) == (tx, ty):
                        m_idx = next(
                            i for i, m in _able(party) if m.cards[card_idx] > 0
                        )
                        self._queue_text("INSERT", enter=True)
                        self._queue_text(f"{m_idx}{letter}", enter=False)
                        return self._emit_key(state_machine, pygame.K_o)
                    d = find_2d_step(gmap, (px, py), (tx, ty), Transport.FOOT, party=party)
                    if d is not None:
                        return self._emit_key(state_machine, _DIR_TO_KEY[d])
                    # Path blocked by Exodus ATTACK_AVATAR NPCs (e.g. animated floor traps):
                    # route treating hostile NPCs as passable so bumping them clears the way.
                    hostile_coords = {
                        (npc.x, npc.y)
                        for npc in getattr(gmap, "npcs", ())
                        if getattr(npc, "movement", None) == "ATTACK_AVATAR"
                    }
                    if hostile_coords:
                        from py_exodus.screens.overworld import can_move_to

                        has_fire = any(not m.is_dead() and m.marks[1] > 0 for m in party.members)
                        has_force = tile_effects.all_members_mark_of_force(party)
                        q_ex: deque[tuple[int, int, Direction | None]] = deque([(px, py, None)])
                        vis_ex = {(px, py)}
                        while q_ex:
                            cx, cy, first_d = q_ex.popleft()
                            for cand in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                                nx, ny = cx + cand.dx, cy + cand.dy
                                if (nx, ny) in vis_ex or not (0 <= nx < gmap.width and 0 <= ny < gmap.height):
                                    continue
                                t = gmap.get_tile(nx, ny)
                                tname = str(getattr(t, "name", "")).lower() if t else ""
                                if tname in ("lava", "fire") and not has_fire:
                                    continue
                                if tname in ("energy_field", "force_field") and not has_force:
                                    continue
                                if (nx, ny) in hostile_coords or can_move_to(gmap, nx, ny, Transport.FOOT, party=party):
                                    step_d = first_d or cand
                                    if (nx, ny) == (tx, ty):
                                        return self._emit_key(state_machine, _DIR_TO_KEY[step_d])
                                    vis_ex.add((nx, ny))
                                    q_ex.append((nx, ny, step_d))
                    return self._emit_key(state_machine, pygame.K_SPACE)

        npc_tiles = {(npc.x, npc.y) for npc in getattr(gmap, "npcs", [])}
        npc_tiles |= danger - {(px, py)}

        can_alcort = POLICY.party_has_alcort(party)
        dg_raid = (
            map_id == 10
            and (
                goal in (Goal.GRIND_AND_LEVEL, Goal.BUY_KEYS)
                or (goal == Goal.CURE_POISON and can_alcort)
            )
            and party.gold < raid_gold_target(party, _DEATH_GULCH_GOLD_CAP)
            and gold_has_a_use(party)
            and party.food >= 40
            and all(not m.is_dead() and m.hp > 100 for m in party.members)
            # User report (2026-11-21): G with a low-dex Thief once the MP
            # ran out poisoned the party on nearly every raid. Raid only
            # while a chest can be opened safely (APPAR UNEM or dex 74+);
            # otherwise wait in town for the caster's MP (below).
            and (self._chest_opener(party, raid=True) is not None or self._mana_caster(party) is not None)
            and dg_floor
        )
        if dg_raid:
            opener = self._chest_opener(party, raid=True)
            dg_chests = {
                (x, y)
                for y in range(gmap.height)
                for x in range(gmap.width)
                if "chest" in str(getattr(gmap.get_tile(x, y), "name", "")).lower()
            }
            if opener is not None and (px, py) in dg_chests and (px, py) not in danger:
                if opener[0] == "get":
                    self._thief_raid_visit = obj_serial(screen)
                return self._open_chest(state_machine, party, raid=True)
            has_key = any(not m.is_dead() and m.keys > 0 for m in party.members)
            # Only chests the party can actually reach, people who move
            # treated as passing (they step aside); FIXED people stay walls.
            # The pub's chests behind its counters are never reachable:
            # chasing them, re-routed every turn around the pub's wandering
            # thieves, circled (53-54,32-33) for thousands of steps (live
            # trace 2026-11-22, turns 52,690-57,100).
            fixed_npcs = [n for n in gmap.npcs if getattr(n, "movement", "FIXED") == "FIXED"]
            saved_npcs = gmap.npcs
            gmap.npcs = fixed_npcs
            try:
                reach = reachable_2d(
                    gmap, (px, py), Transport.FOOT, party=party,
                    avoid_tiles={(n.x, n.y) for n in fixed_npcs}, allow_locked_doors=has_key,
                )
            finally:
                gmap.npcs = saved_npcs
            # Chests next to a hostile merchant's walk (the armour shop's row
            # 55) are left: opening one starts a fight that sets the guards
            # hunting (B-15).
            open_chests = (dg_chests & reach) - danger
            # Out of MP for APPAR UNEM with chests still to open: wait here
            # until the caster has several casts' worth. Walking toward the
            # exit at 0-4 MP and back at 5 cost a round trip per chest.
            caster = self._mana_caster(party)
            if (
                caster is not None and open_chests and (px, py) not in danger
                and (opener is None or self._mana_waiting)
            ):
                if caster.mp < min(caster.max_mp, self._RAID_MANA_TARGET):
                    self._mana_waiting = True
                    return self._emit_key(state_machine, pygame.K_SPACE)
            self._mana_waiting = False
            if opener is not None and open_chests:
                key = self._town_step_patient(state_machine, gmap, party, px, py, open_chests, npc_tiles)
                if key is not None:
                    if opener[0] == "get":
                        self._thief_raid_visit = obj_serial(screen)
                    return key
            if dg_chests:
                # Path to chests blocked by a guard: only bribe a guard standing in a
                # chokepoint that separates us from unvisited passable tiles.
                guards = {
                    (npc.x, npc.y)
                    for npc in getattr(gmap, "npcs", [])
                    if "guard" in str(getattr(npc, "tile_name", getattr(npc, "tile", ""))).lower()
                }
                living = _able(party)
                if guards and living and party.gold >= 100:
                    from py_exodus.screens.overworld import can_move_to

                    # Moving people are not walls (they step aside); only
                    # FIXED ones close off a room.
                    fixed_tiles = {(n.x, n.y) for n in fixed_npcs}

                    reachable = {(px, py)}
                    rq = deque([(px, py)])
                    while rq:
                        rx, ry = rq.popleft()
                        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                            nx, ny = rx + dx, ry + dy
                            if (nx, ny) in reachable or not (0 <= nx < gmap.width and 0 <= ny < gmap.height):
                                continue
                            if (nx, ny) in fixed_tiles:
                                continue
                            t = gmap.get_tile(nx, ny)
                            tname = str(getattr(t, "name", "")).lower() if t else ""
                            if can_move_to(gmap, nx, ny, Transport.FOOT, party=party) or (
                                has_key and tname == "locked_door"
                            ):
                                reachable.add((nx, ny))
                                rq.append((nx, ny))

                    def _tile_open(tx: int, ty: int) -> bool:
                        if not (0 <= tx < gmap.width and 0 <= ty < gmap.height):
                            return False
                        t = gmap.get_tile(tx, ty)
                        tname = str(getattr(t, "name", "")).lower() if t else ""
                        if tname in ("wall", "brick", "mountains", "mountain", "water", "whirlpool"):
                            return False
                        return True

                    # A guard blocks only if bribing it opens a way to a
                    # chest: flood from its unreachable side, the other
                    # fixed people (guards) staying walls. The guards at
                    # (40,29-35) stand around a dead-end strip of floor;
                    # counting every guard with unreachable floor beside it
                    # bribed 3-4 of them for nothing on each raid (traces
                    # goldbudget-9a06758, seeds 1, 30, 60).
                    targets = (dg_chests - danger) - reachable

                    def _passable(tx: int, ty: int) -> bool:
                        t = gmap.get_tile(tx, ty)
                        tname = str(getattr(t, "name", "")).lower() if t else ""
                        return can_move_to(gmap, tx, ty, Transport.FOOT, party=party) or (
                            has_key and tname == "locked_door"
                        )

                    def _opens_a_chest(gx: int, gy: int) -> bool:
                        behind = [
                            (gx + dx, gy + dy)
                            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))
                            if _tile_open(gx + dx, gy + dy)
                            and (gx + dx, gy + dy) not in reachable
                            and (gx + dx, gy + dy) not in npc_tiles
                            and _passable(gx + dx, gy + dy)
                        ]
                        seen = set(behind)
                        fq = deque(behind)
                        while fq:
                            cx, cy = fq.popleft()
                            if (cx, cy) in targets:
                                return True
                            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                                nx, ny = cx + dx, cy + dy
                                if (nx, ny) in seen or (nx, ny) in reachable or (nx, ny) in fixed_tiles:
                                    continue
                                if not (0 <= nx < gmap.width and 0 <= ny < gmap.height):
                                    continue
                                if _passable(nx, ny):
                                    seen.add((nx, ny))
                                    fq.append((nx, ny))
                        return False

                    blocking_guards: set[tuple[int, int]] = set()
                    if targets:
                        saved_npcs = gmap.npcs
                        gmap.npcs = fixed_npcs  # moving people step aside
                        try:
                            blocking_guards = {(gx, gy) for gx, gy in guards if _opens_a_chest(gx, gy)}
                        finally:
                            gmap.npcs = saved_npcs
                    if blocking_guards:
                        briber_idx, briber = max(living, key=lambda im: im[1].gold)
                        if briber.gold < 100:
                            self._join_gold_member_idx = briber_idx
                            return self._emit_key(state_machine, pygame.K_j)
                        for d_g in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                            if (px + d_g.dx, py + d_g.dy) in blocking_guards:
                                self._queue_text("BRIBE", enter=True)
                                self._queue_text(f"{briber_idx}{d_g.name[0].lower()}", enter=False)
                                return self._emit_key(state_machine, pygame.K_o)
                        adj_guard = {
                            (gx + dx, gy + dy)
                            for gx, gy in blocking_guards
                            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))
                            if 0 <= gx + dx < gmap.width and 0 <= gy + dy < gmap.height
                        } - npc_tiles
                        d_adj = find_2d_step(
                            gmap, (px, py), adj_guard, Transport.FOOT, party=party,
                            avoid_tiles=npc_tiles, allow_locked_doors=has_key,
                        )
                        if d_adj is not None:
                            return self._step_or_unlock(state_machine, gmap, party, px, py, d_adj)

        if map_id == 1:  # Castle of Lord British
            level_idx = next(
                (i + 1 for i, m in enumerate(party.members) if self._can_level_at_british(m)),
                None,
            )
            if level_idx is not None:
                if (px, py) == (32, 15):
                    self._queue_text(f"{level_idx}n", enter=False)
                    return self._emit_key(state_machine, pygame.K_t)
                d = find_2d_step(
                    gmap, (px, py), (32, 15), Transport.FOOT, party=party,
                    avoid_tiles=npc_tiles, prefer_paths=True,
                )
                if d is not None:
                    return self._emit_key(state_machine, _DIR_TO_KEY[d])

        gear_key = self._maybe_manage_gear(state_machine, party, prefer_ranged=prefer_ranged_weapons(party))
        if gear_key is not None:
            return gear_key

        if (
            map_id in _SHOP_TOWNS
            and (goal == Goal.OUTFIT_BRITAIN or map_id == 11)
            and getattr(self, "_food_shop_target", None) is None
        ):
            upgrade = best_shop_upgrade(party, include_wizard_dagger=True, include_dawn=(map_id == 11))
            if upgrade is not None and (not upgrade.dawn_only or map_id == 11):
                key = self._buy_upgrade(state_machine, gmap, party, map_id, px, py, npc_tiles, upgrade)
                if key is not None:
                    return key

        if map_id in _GUILD_TOWNS and goal in (Goal.BUY_KEYS, Goal.BUY_TORCHES):
            _, _, guild_xy = _GUILD_TOWNS[map_id]
            guild_xy = self._shop_spot(gmap, (px, py), guild_xy)
            living = _able(party)
            if living:
                if goal == Goal.BUY_KEYS:
                    cost, letter = 50, "c"
                else:
                    cost, letter = 30, "a"
                buyer_idx, buyer = max(living, key=lambda im: im[1].gold)
                if buyer.gold < cost:
                    self._join_gold_member_idx = buyer_idx
                    return self._emit_key(state_machine, pygame.K_j)
                if (px, py) == guild_xy:
                    self._shop_member_idx = buyer_idx
                    self._shop_item_letter = letter
                    self._talk_dir_key = self._direction_to_npc(gmap, px, py)
                    return self._emit_key(state_machine, pygame.K_t)
                key = self._town_step_patient(state_machine, gmap, party, px, py, guild_xy, npc_tiles)
                if key is not None:
                    return key

        if getattr(self, "_dg_food_visit", None) not in (None, obj_serial(screen)):
            # The stranded run's stock-up target ends with its visit.
            self._food_shop_target = None
            self._dg_food_visit = None
        if (
            map_id in _FOOD_TOWNS
            and goal not in (Goal.CURE_POISON, Goal.RESURRECT_DEAD)
            # Death Gulch's grocer is the stranded party's food run only:
            # a target left from an earlier run must not take a raid there.
            # The run goes on to its target this visit after the goal has
            # moved on (BUY_FOOD ends at 75 a member, after one talk each).
            and (
                map_id != _MAP_DEATH_GULCH
                or goal == Goal.BUY_FOOD
                or (
                    getattr(self, "_food_shop_target", None) is not None
                    and getattr(self, "_dg_food_visit", None) == obj_serial(screen)
                )
            )
        ):
            _, _, food_xy = _FOOD_TOWNS[map_id]
            food_xy = self._shop_spot(gmap, (px, py), food_xy)
            living = _able(party)
            if living:
                total_gold = party.gold
                food_price = 1  # a ration, LairWare Shop case 1
                if goal == Goal.BUY_FOOD and getattr(self, "_food_shop_target", None) is None:
                    trip_gold = return_trip_gold(party)
                    # Item 7's trip too: its gold gate (ambrosia_trip_gold)
                    # budgets food up to the entry food only, so filling to
                    # 400 dropped the party ~760 under it, back to grinding,
                    # and the next food run did it again (review 2026-11-25).
                    if map_id == _MAP_DEATH_GULCH:
                        # The stranded party's run (_FOOD_TOWNS): its way
                        # off is a pirate that may be thousands of turns
                        # away, and every run costs a key it can't
                        # replace there. Stock up, keeping the raid floor
                        # (base-70e134b seed 7: 150-400 a run, ten runs,
                        # out of keys with 21,548 gold, starved).
                        per = (total_gold - DEATH_GULCH_BRIBE_GOLD) // max(1, len(living))
                        self._food_shop_target = max(150, min(_DG_STRANDED_FOOD, per))
                        self._dg_food_visit = obj_serial(screen)
                    elif (trip_gold and total_gold >= trip_gold) or ambrosia_trip_due(party):
                        # Stocking for a return trip: only the entry food
                        # the trip's gold target counts. Filling to 400
                        # dropped a party under the target and back to
                        # raiding (user live trace 2026-11-22,
                        # trace_20261122-154730: 1,752 -> 762 gold).
                        self._food_shop_target = AMBROSIA_ENTRY_FOOD
                    elif total_gold >= 1500:
                        self._food_shop_target = 400
                    elif total_gold >= 700:
                        # >= AMBROSIA_ENTRY_FOOD, so a pre-Ambrosia food run
                        # never ends short of the entry budget.
                        self._food_shop_target = 300
                    else:
                        self._food_shop_target = 150
                shop_target = getattr(self, "_food_shop_target", None)
                if (
                    shop_target is not None
                    and total_gold >= food_price
                    and any(m.food < shop_target for _, m in living)
                ):
                    buyer_idx, buyer = min(living, key=lambda im: im[1].food)
                    # Rations, in the packs of 25 they are sold in (a meal
                    # eaten on the way out must not leave it 1 short).
                    packs_needed = max(1, (shop_target - buyer.food + 24) // 25) * 25
                    low_food_count = sum(1 for _, m in living if m.food < shop_target)
                    if low_food_count > 1:
                        fair_packs = max(1, (total_gold // food_price) // low_food_count)
                        packs_needed = min(packs_needed, fair_packs)
                    if buyer.gold < total_gold and buyer.gold < min(packs_needed * food_price, 500):
                        self._join_gold_member_idx = buyer_idx
                        return self._emit_key(state_machine, pygame.K_j)
                    if (px, py) == food_xy:
                        self._food_packs = max(1, min(500, packs_needed, buyer.gold // food_price))
                        self._shop_member_idx = buyer_idx
                        self._talk_dir_key = self._direction_to_npc(gmap, px, py)
                        return self._emit_key(state_machine, pygame.K_t)
                    if map_id != _MAP_DEATH_GULCH:
                        # Patient: Fawn's grocery has four wandering thieves
                        # across its only row in (24-27, 48); with no route
                        # this turn the party walked out and back in forever.
                        key = self._town_step_patient(state_machine, gmap, party, px, py, food_xy, npc_tiles)
                        if key is not None:
                            return key
                    d = find_2d_step(
                        gmap, (px, py), food_xy, Transport.FOOT, party=party,
                        avoid_tiles=npc_tiles, prefer_paths=True,
                    )
                    if d is not None:
                        return self._emit_key(state_machine, _DIR_TO_KEY[d])
                    if map_id == _MAP_DEATH_GULCH:
                        key = self._death_gulch_way(state_machine, gmap, party, px, py, food_xy, npc_tiles)
                        if key is not None:
                            return key
                else:
                    self._food_shop_target = None

        paid_heal = self._paid_heal_idx is not None and goal not in (Goal.RESURRECT_DEAD, Goal.CURE_POISON)
        if map_id in _HEALER_TOWNS and (goal in (Goal.RESURRECT_DEAD, Goal.CURE_POISON) or paid_heal):
            _, _, healer_stand = _HEALER_TOWNS[map_id]
            healer_xy = self._shop_spot(gmap, (px, py), healer_stand)
            if healer_xy != healer_stand and find_2d_step(
                gmap, (px, py), healer_xy, Transport.FOOT, party=party, avoid_tiles=npc_tiles,
            ) is None:
                # The healer follows the party along his counter; a spot
                # facing him can be a nook no route reaches (Moon's (47,50),
                # behind a fixed cleric). Go to his stand and let him come
                # (trace 2026-11-25: Moon entered and left ~8000 steps).
                healer_xy = healer_stand
                if (px, py) == healer_stand:
                    return self._emit_key(state_machine, pygame.K_SPACE)
            living = _able(party)
            if paid_heal:
                # A Heal (choice b) for the member with the big wound.
                patient = (self._paid_heal_idx, None, HEALER_HEAL_PRICE, "b")
            elif goal == Goal.RESURRECT_DEAD:
                patient = next(
                    (
                        (i + 1, m, (900 if m.status == Status.ASH else 500), ("d" if m.status == Status.ASH else "c"))
                        for i, m in enumerate(party.members)
                        if m.status in (Status.DEAD, Status.ASH)
                    ),
                    None,
                )
            else:
                patient = next(
                    (
                        (i + 1, m, 100, "a")
                        for i, m in enumerate(party.members)
                        if m.status == Status.POISONED
                    ),
                    None,
                )
            if living and patient is not None:
                patient_idx, _, cost, letter = patient
                payer_idx, payer = max(living, key=lambda im: im[1].gold)
                if payer.gold < cost:
                    self._join_gold_member_idx = payer_idx
                    return self._emit_key(state_machine, pygame.K_j)
                if (px, py) == healer_xy:
                    self._shop_member_idx = payer_idx
                    self._shop_item_letter = letter
                    self._heal_patient_idx = patient_idx
                    self._talk_dir_key = self._direction_to_npc(gmap, px, py)
                    if paid_heal:
                        self._paid_heal_talks += 1
                        return self._emit_key(state_machine, pygame.K_t)  # the paid Heal's talk
                    return self._emit_key(state_machine, pygame.K_t)
                if paid_heal and goal == Goal.CONQUER_EXODUS:
                    # The one Heal round before the Castle of Death waits out people
                    # in the way (bounded by _TOWN_WAIT_LIMIT): smoke seed 1
                    # walking from Lord British met one in the lane, and
                    # the round ended with 1,190 gold unspent.
                    key = self._town_step_patient(state_machine, gmap, party, px, py, healer_xy, npc_tiles)
                    if key is not None:
                        return key
                d = find_2d_step(
                    gmap, (px, py), healer_xy, Transport.FOOT, party=party,
                    avoid_tiles=npc_tiles, prefer_paths=True,
                )
                if d is not None:
                    return self._emit_key(state_machine, _DIR_TO_KEY[d])
            if paid_heal:
                # No way to the healer this visit: rest as before, and no
                # more paid Heals for this wound (no walking in and out).
                self._paid_heal_off = True
                if goal == Goal.CONQUER_EXODUS:
                    self._pre_exodus_heal_done = obj_serial(party)
                self._paid_heal_idx = None
                if self._town_heal_due(screen, party) and self._can_rest_indoors(party, goal):
                    return self._emit_key(state_machine, pygame.K_SPACE)

        # On the way out of a shop town: sell spare weapons and armour first.
        # Checked when leaving, not entering: buying during the visit is what
        # leaves gear spare (user 2026-11-23).
        # Death Gulch: only once the raid is over (a raid turn with no step
        # from here falls through, and the sale's walk and the raid's then
        # took turns), and never on the stranded party's food run.
        if not (map_id == _MAP_DEATH_GULCH and (dg_raid or goal == Goal.BUY_FOOD)):
            key = self._sell_spare_gear(state_machine, screen, gmap, party, map_id, px, py, npc_tiles)
            if key is not None:
                return key

        # Item B (user ruling 2026-11-25): the spare plain Bow, on the way out
        # of any town with a weapon shop the party came to anyway (never a
        # trip of its own), with gold the plan isn't saving.
        if (
            map_id in _SHOP_TOWNS
            and goal not in (Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON)
            and optional_purchase_ok(party, SPARE_BOW_PRICE)
        ):
            if self._bow_visit != obj_serial(screen):
                self._bow_visit, self._bow_talks = obj_serial(screen), 0
            upgrade = spare_bow_purchase(party)
            if upgrade is not None and self._bow_talks < _BOW_TALKS_PER_VISIT:
                key = self._buy_upgrade(state_machine, gmap, party, map_id, px, py, npc_tiles, upgrade)
                if key == pygame.K_t:
                    self._bow_talks += 1
                if key is not None:
                    return key

        if roam_danger and not roamers_ok:
            # No goal route kept clear of a roaming hostile: try once more
            # with only the people in the way before giving up on the town.
            return self._step_town(state_machine, screen, party, px, py, goal, roamers_ok=True)

        # Walk-while-healing (user idea 2026-12-05): town errands ran first
        # while _step_2d cast SANCTU/ALCORT opportunistically as MP came in;
        # now finish any remaining indoor rest before exiting.
        if (
            (map_id not in _UNSAFE_REST_TOWN_MAPS or self._dg_rest_spot(map_id, px, py))
            and (px, py) not in full_danger
            and self._paid_heal_idx is None
            and self._town_heal_due(screen, party)
            and self._can_rest_indoors(party, goal)
        ):
            return self._emit_key(state_machine, pygame.K_SPACE)

        # Default in town: walk to nearest exit border (e.g. Britain's east gate)
        return self._walk_out_of_town(state_machine, gmap, party, px, py, npc_tiles)

    _thief_raid_visit = None

    def _raid_defers_care(self, screen) -> bool:
        """True while the Thief's Death Gulch raid (THIEF_OPENS_RAID_CHESTS)
        still has chests to open this visit: the cure and the heal wait for
        its end (the last step set it; any other step clears it)."""
        visit = self._thief_raid_visit
        return (
            visit is not None
            and planner.THIEF_OPENS_RAID_CHESTS
            and type(screen).__name__ == "TownScreen"
            and visit == obj_serial(screen)
        )

    def _dg_raid_floor_met(self, screen, party) -> bool:
        """The raid floor (user 2026-11-22: DEATH_GULCH_KEYS keys AND
        DEATH_GULCH_BRIBE_GOLD gold), as the party stood when this visit to
        Death Gulch began. The raid trip checks it before it goes in
        (_wants_death_gulch); a refuge or rest visit comes in without that
        check and must not raid below it. Latched per visit: a raid spends
        keys and bribes as it goes and must not stop halfway."""
        visit = obj_serial(screen)
        latch = getattr(self, "_dg_floor_visit", None)
        if latch is None or latch[0] != visit:
            living = [m for m in party.members if not m.is_dead()]
            met = (
                sum(m.keys for m in living) >= DEATH_GULCH_KEYS
                and party.gold >= DEATH_GULCH_BRIBE_GOLD
            )
            latch = (visit, met)
            self._dg_floor_visit = latch
        return latch[1]

    @staticmethod
    def _dg_rest_spot(map_id, px: int, py: int) -> bool:
        """Death Gulch's way in, within _DG_REST_RADIUS of the tile the gate
        puts the party on: the refuge's rest spot (user 2026-12-02). The
        town rest there heals with the Cleric's spells and passes turns for
        MP while its people keep off (the danger tiles still rule)."""
        return (
            map_id == _MAP_DEATH_GULCH
            and abs(px - _DG_ENTRY[0]) + abs(py - _DG_ENTRY[1]) <= _DG_REST_RADIUS
        )

    # A hostile person penned in a room this small (a shop's merchant, the
    # Castle British cell) is kept off by its whole pen; one that roams
    # the town by its current tile.
    _HUNTER_PEN_MAX = 40

    @staticmethod
    def _town_alarm(gmap, map_id) -> bool:
        """A guard or Lord British hunts the party (after a town fight or a
        failed steal; LairWare UltimaSpellCombat.c:873-876, UltimaMain.c:
        2266-2269). Castle Exodus is left to its own logic: its two guards
        hunt from the start."""
        if map_id == _MAP_EXODUS:
            return False
        return any(
            getattr(n, "tile_index", -1) in (18, 19) and getattr(n, "movement", None) == "ATTACK_AVATAR"
            for n in getattr(gmap, "npcs", ())
        )

    @classmethod
    def _town_danger(cls, gmap, map_id) -> set[tuple[int, int]]:
        pen, roam = cls._town_danger_parts(gmap, map_id)
        return pen | roam

    @classmethod
    def _town_danger_parts(cls, gmap, map_id) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
        """(penned, roaming) danger: tiles where a hostile (0xC0) person can attack the party on its
        next move: LairWare MoveMonsters (UltimaMisc.c:1197-1203) attacks
        when the person's step toward the party lands on it, i.e. from any
        of the 8 neighbours, across a counter too. For a person penned in a
        small room: every tile next to the pen. For a roaming one: within 2
        of it (it closes 1 a turn). Not Castle Exodus (fought through)."""
        from py_exodus.screens.town import TownScreen

        pen_danger: set[tuple[int, int]] = set()
        roam_danger: set[tuple[int, int]] = set()
        if gmap is None or map_id == _MAP_EXODUS:
            return pen_danger, roam_danger
        for n in getattr(gmap, "npcs", ()):
            if getattr(n, "movement", None) != "ATTACK_AVATAR":
                continue
            kind = str(getattr(n, "tile_name", "")).lower()
            walk = (
                frozenset({"water"}) if kind in TownScreen._PEOPLE_SEA else TownScreen._PEOPLE_LAND_TILES
            )
            pen = {(n.x, n.y)}
            stack = [(n.x, n.y)]
            while stack and len(pen) <= cls._HUNTER_PEN_MAX:
                x, y = stack.pop()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        q = (x + dx, y + dy)
                        if q in pen or not (0 <= q[0] < gmap.width and 0 <= q[1] < gmap.height):
                            continue
                        if str(getattr(gmap.get_tile(*q), "name", "")).lower() in walk:
                            pen.add(q)
                            stack.append(q)
            penned = len(pen) <= cls._HUNTER_PEN_MAX
            centres, r = (pen, 1) if penned else ({(n.x, n.y)}, 2)
            out = pen_danger if penned else roam_danger
            for cx, cy in centres:
                for dx in range(-r, r + 1):
                    for dy in range(-r, r + 1):
                        out.add((cx + dx, cy + dy))
        return pen_danger, roam_danger

    def _flee_town(self, state_machine, gmap, party, px: int, py: int, danger) -> int | None:
        """The guards hunt (B-15): bribe a guard standing N/S/E/W of the
        party (LairWare Bribe, UltimaMisc.c:2446-2464: 100 gold, any guard
        leaves), else walk for the nearest exit keeping out of reach. No
        Join Gold first: that turn is the guard's attack, so with nobody
        holding 100 gold the party steps away instead."""
        living = _able(party)
        if living:
            briber_idx, briber = max(living, key=lambda im: im[1].gold)
            if briber.gold >= 100:
                for d_g in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                    at = (px + d_g.dx, py + d_g.dy)
                    if any(
                        (n.x, n.y) == at and getattr(n, "tile_index", -1) == 18
                        for n in getattr(gmap, "npcs", ())
                    ):
                        self._queue_text("BRIBE", enter=True)
                        self._queue_text(f"{briber_idx}{d_g.name[0].lower()}", enter=False)
                        return self._emit_key(state_machine, pygame.K_o)
        npc_tiles = {(n.x, n.y) for n in getattr(gmap, "npcs", ())}
        hunters = [
            (n.x, n.y) for n in getattr(gmap, "npcs", ())
            if getattr(n, "movement", None) == "ATTACK_AVATAR"
        ]
        return self._walk_out_of_town(
            state_machine, gmap, party, px, py, npc_tiles,
            safe=npc_tiles | (danger - {(px, py)}), hunters=hunters,
        )

    def _walk_out_of_town(
        self, state_machine, gmap, party, px, py, npc_tiles, safe=None, hunters=(),
    ) -> int | None:
        """Step for the nearest town edge: around ``safe`` tiles if given
        and a way exists, else around the people, else straight. On those
        fallbacks a step that would end next to a hunter (diagonals too:
        MoveMonsters attacks from all 8 neighbours, UltimaMisc.c:1197-1203)
        gives way to one at least 2 from every hunter, nearest the exit."""
        if py == gmap.height - 1:
            return self._emit_key(state_machine, pygame.K_DOWN)
        if py == 0:
            return self._emit_key(state_machine, pygame.K_UP)
        if px == gmap.width - 1:
            return self._emit_key(state_machine, pygame.K_RIGHT)
        if px == 0:
            return self._emit_key(state_machine, pygame.K_LEFT)
        exits = (
            {(x, 0) for x in range(gmap.width)}
            | {(x, gmap.height - 1) for x in range(gmap.width)}
            | {(0, y) for y in range(gmap.height)}
            | {(gmap.width - 1, y) for y in range(gmap.height)}
        )
        has_key = any(not m.is_dead() and m.keys > 0 for m in party.members)
        d = None
        if safe:
            d = find_2d_step(
                gmap, (px, py), exits, Transport.FOOT, party=party,
                avoid_tiles=safe, prefer_paths=True, allow_locked_doors=has_key,
            )
        fallback = d is None
        if d is None:
            d = find_2d_step(
                gmap, (px, py), exits, Transport.FOOT, party=party,
                avoid_tiles=npc_tiles, prefer_paths=True, allow_locked_doors=has_key,
            )
        if d is None and npc_tiles:
            d = find_2d_step(
                gmap, (px, py), exits, Transport.FOOT, party=party,
                prefer_paths=True, allow_locked_doors=has_key,
            )

        def _clear(xy) -> bool:
            return all(max(abs(xy[0] - hx), abs(xy[1] - hy)) >= 2 for hx, hy in hunters)

        if fallback and hunters and (d is None or not _clear((px + d.dx, py + d.dy))):
            best = None
            for cand in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                nxt = (px + cand.dx, py + cand.dy)
                if nxt in npc_tiles or not _clear(nxt):
                    continue
                if not (0 <= nxt[0] < gmap.width and 0 <= nxt[1] < gmap.height):
                    continue
                if not can_move_to(gmap, nxt[0], nxt[1], Transport.FOOT, party=party):
                    continue
                cost = find_2d_step_and_cost(
                    gmap, nxt, exits, Transport.FOOT, party=party,
                    avoid_tiles=npc_tiles, prefer_paths=True, allow_locked_doors=has_key,
                )[1]
                key = 0 if nxt in exits else (cost if cost is not None else 10**9)
                if best is None or key < best[0]:
                    best = (key, cand)
            if best is not None:
                d = best[1]
        if d is not None:
            return self._step_or_unlock(state_machine, gmap, party, px, py, d)
        return self._emit_key(state_machine, pygame.K_SPACE)

    _sell_plan: tuple[int, str, int] | None = None
    _sell_asked = False
    _sell_visit: int | None = None
    _sell_talks = 0

    _bow_visit: int | None = None
    _bow_talks = 0

    def _buy_upgrade(self, state_machine, gmap, party, map_id, px, py, npc_tiles, upgrade) -> int | None:
        """Pool gold to the buyer, walk to the shop's counter and Transact
        for ``upgrade``; ``None`` when the counter can't be reached."""
        _, _, wep_xy, arm_xy = _SHOP_TOWNS[map_id]
        buyer = party.members[upgrade.member_idx - 1]
        if buyer.gold < upgrade.price:
            self._join_gold_member_idx = upgrade.member_idx
            return self._emit_key(state_machine, pygame.K_j)
        stand_xy = self._shop_spot(gmap, (px, py), wep_xy if upgrade.kind == "weapon" else arm_xy)
        if (px, py) == stand_xy:
            self._shop_member_idx = upgrade.member_idx
            self._shop_item_letter = upgrade.item_letter
            self._talk_dir_key = self._direction_to_npc(gmap, px, py)
            return self._emit_key(state_machine, pygame.K_t)
        d = find_2d_step(
            gmap, (px, py), stand_xy, Transport.FOOT, party=party,
            avoid_tiles=npc_tiles, prefer_paths=True,
        )
        if d is not None:
            return self._emit_key(state_machine, _DIR_TO_KEY[d])
        return None

    def _sell_spare_gear(self, state_machine, screen, gmap, party, map_id, px, py, npc_tiles) -> int | None:
        """Sell the party's spare weapons and armour (``excess_gear``) to this
        town's shops, one piece type per talk. Only in a town with weapon and
        armour shops the party is in anyway: never a trip to sell (user
        2026-11-23). Skipped in an emergency (a poisoned member near death,
        anyone out of food): leaving comes first."""
        if map_id not in _SELL_TOWNS:
            return None
        if self._sell_visit != obj_serial(screen):
            self._sell_visit, self._sell_talks = obj_serial(screen), 0
        if self._sell_talks >= _SELL_TALKS_PER_VISIT:
            return None
        living = [m for m in party.members if not m.is_dead()]
        if any(m.food <= 0 for m in living) or any(
            m.status == Status.POISONED and m.hp <= 25 for m in living
        ):
            return None
        asset_mgr = getattr(screen, "asset_mgr", None)
        if asset_mgr is None:
            return None
        from py_exodus.screens.vendor_dialog import _typed_key

        stock: dict[str, dict] = {"weapon": {}, "armor": {}}
        for v in asset_mgr.get_vendors_for_map(map_id):
            vt = (v.vendor_type or "").upper()
            for it in v.items:
                if vt == "WEAPON" and it.weapon_type:
                    stock["weapon"][_typed_key(WeaponType, it.weapon_type)] = it
                elif vt == "ARMOR" and it.armor_type:
                    stock["armor"][_typed_key(ArmorType, it.armor_type)] = it
        sales = excess_gear(
            party, set(stock["weapon"]), set(stock["armor"]),
            prefer_ranged=prefer_ranged_weapons(party),
        )
        _, _, wep_xy, arm_xy = _SELL_TOWNS[map_id]
        for sale in sorted(sales, key=lambda s: s.kind != "weapon"):  # weapons first
            item = stock[sale.kind][sale.item]
            owner = party.members[sale.member_idx - 1]
            # A sale past 9999 gold is cancelled by the shop (LairWare).
            count = min(sale.count, max(0, 9999 - owner.gold) // max(1, item.price))
            if count <= 0:
                continue
            spot = self._shop_spot(gmap, (px, py), wep_xy if sale.kind == "weapon" else arm_xy)
            if (px, py) == spot:
                self._sell_plan = (sale.member_idx, item.choice, count)
                self._sell_asked = False
                self._sell_talks += 1
                self._shop_member_idx = sale.member_idx
                self._talk_dir_key = self._direction_to_npc(gmap, px, py)
                return self._emit_key(state_machine, pygame.K_t)
            d = find_2d_step(
                gmap, (px, py), spot, Transport.FOOT, party=party,
                avoid_tiles=npc_tiles, prefer_paths=True,
            )
            if d is not None:
                return self._emit_key(state_machine, _DIR_TO_KEY[d])
            if map_id == _MAP_DEATH_GULCH:
                # No open way past its people and locked doors: no sale this
                # visit (no bribe, key or fight for it, and no walking back
                # and forth as the way opens and closes).
                self._sell_talks = _SELL_TALKS_PER_VISIT
            return None
        return None

    def _death_gulch_way(self, state_machine, gmap, party, px, py, goal_xy, npc_tiles) -> int | None:
        """A step toward ``goal_xy`` in Death Gulch past its locked doors
        (Unlock with a key) and the guard who stands in the west passage
        (bribed, 100 gold, as a raid does): Death Gulch's grocer (52, 35)
        is behind both. Moving people are not walls; fixed guards are,
        unless one stands on the route, which is then bribed."""
        has_key = any(m.keys > 0 for _, m in _able(party))
        movers = {
            (n.x, n.y) for n in getattr(gmap, "npcs", ())
            if getattr(n, "movement", "FIXED") != "FIXED"
        }
        guards = {
            (n.x, n.y) for n in getattr(gmap, "npcs", ())
            if "guard" in str(getattr(n, "tile_name", "")).lower()
        }
        saved = gmap.npcs
        gmap.npcs = [n for n in saved if (n.x, n.y) not in guards]
        danger = self._town_danger_tiles - {(px, py)}
        try:
            # Around the guards when there is a way: the shortest route
            # in from the west gate took the front door, a key and two
            # bribes, where the south path costs nothing (traces
            # goldbudget-9a06758, seeds 1, 5, 60).
            d = find_2d_step(
                gmap, (px, py), goal_xy, Transport.FOOT, party=party,
                avoid_tiles=(npc_tiles - movers) | guards | danger,
                allow_locked_doors=has_key,
            )
            if d is None:
                d = find_2d_step(
                    gmap, (px, py), goal_xy, Transport.FOOT, party=party,
                    avoid_tiles=(npc_tiles - movers - guards) | danger,
                    allow_locked_doors=has_key,
                )
        finally:
            gmap.npcs = saved
        if d is None:
            return None
        nxt = (px + d.dx, py + d.dy)
        if nxt in guards:
            able = _able(party)
            if not able or party.gold < 100:
                return None
            briber_idx, briber = max(able, key=lambda im: im[1].gold)
            if briber.gold < 100:
                self._join_gold_member_idx = briber_idx
                return self._emit_key(state_machine, pygame.K_j)
            self._queue_text("BRIBE", enter=True)
            self._queue_text(f"{briber_idx}{d.name[0].lower()}", enter=False)
            return self._emit_key(state_machine, pygame.K_o)
        if nxt in movers:
            return self._emit_key(state_machine, pygame.K_SPACE)  # they step aside
        return self._step_or_unlock(state_machine, gmap, party, px, py, d)

    def _step_or_unlock(self, state_machine: StateMachine, gmap, party, px: int, py: int, d: Direction) -> int:
        nx, ny = px + d.dx, py + d.dy
        nxt_tile = gmap.get_tile(nx, ny) if 0 <= nx < gmap.width and 0 <= ny < gmap.height else None
        if nxt_tile is not None and str(getattr(nxt_tile, "name", "")).lower() == "locked_door":
            key_idx = next((i for i, m in _able(party) if m.keys > 0), None)
            if key_idx is not None:
                self._queue_text(f"{key_idx}{d.name[0].lower()}", enter=False)
                return self._emit_key(state_machine, pygame.K_u)
        return self._emit_key(state_machine, _DIR_TO_KEY[d])

    # ------------------------------------------------------------------
    # Overworld (Sosaria = 0, Ambrosia = 13)
    #
    # Order every tick: pirate-lane / squid escape (in _step_2d, before any
    # spell), chests, gear, cannons, hurt evasion and rest, then the goal
    # names a Destination and the trip follower moves the party there. Only
    # the trip follower emits B or X.
    # ------------------------------------------------------------------

    def _threat_escape(self, state_machine: StateMachine, screen, party, px: int, py: int) -> int | None:
        """Never end a turn in a pirate firing lane or next to a squid (pre-ALCORT)."""
        gmap = screen.game_map
        # Squids (user rule 2026-11-21): from a ship the cannons deal with
        # them; on foot a healthy, unpoisoned party fights them.
        fight_squids = (
            party.transport != Transport.SHIP
            and not party_has_low_hp(party)
            and all(m.status != Status.POISONED for m in party.members if not m.is_dead())
        )
        # A strong party fights a dragon rather than dodging its breath: the
        # escape can't close on one, so a level-25 party hopped between two
        # tiles in its range until it wiped (batch dbeb0c9 seed 159).
        dragon_lanes = not self._strong_vs_pirates(party)
        th = compute_threats(
            gmap,
            party,
            getattr(screen, "creatures", ()) or (),
            fight_squids=fight_squids,
            dragon_lanes=dragon_lanes,
        )
        self._threats = th
        pos = (px, py)
        on_ship = party.transport == Transport.SHIP

        # The trip's moongate is open right now and one step away: take it,
        # lane or not; the gate carries the party out of reach. Escaping
        # the lane instead missed every opening (live trace 2026-11-22:
        # 1,800 steps beside gate (57,46) with a pirate offshore, starved).
        gate_key = self._open_gate_step(screen, gmap, party, pos)
        if gate_key is not None:
            return self._emit_key(state_machine, gate_key, guarded=False)

        # Standing on the frigate the trip boards next: boarding is the way
        # out, so leave it to the trip (the one owner of B). Stepping off the
        # lane instead undid every arrival (batch ccd5f52 seed 107: a dragon's
        # lane over the frigate at (31, 3), off and on for ~1,000 steps, the
        # party stranded on the Exotic island until it starved).
        plan = self._trip
        if (
            not on_ship
            and plan is not None
            and plan.legs
            and plan.legs[0].action == "B"
            and plan.legs[0].end == pos
            and pos in self._frigate_costs(party, screen)
        ):
            return None

        # A frigate a few steps away while the trip wants a ship: walk to
        # it through the lanes and board (batch 89c1bf4 b9 seed 90).
        board_key = self._board_dash(state_machine, screen, gmap, party, pos, th)
        if board_key == _YIELD_TO_TRIP:
            return None
        if board_key is not None:
            return board_key

        # A stalled capture's dash through the lanes: nothing else undoes it.
        dash_key = self._capture_dash(state_machine, screen, gmap, party, pos, th)
        if dash_key is not None:
            return dash_key

        # A pirate orthogonally adjacent: attack it (battle, then its frigate).
        if th.pirates and not party_has_low_hp(party):
            for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                n = ((px + d.dx) % gmap.width, (py + d.dy) % gmap.height)
                if n in th.pirates:
                    return self._attack(state_machine, d)

        # A strong party on foot goes and kills pirates it can reach from
        # land instead of dodging their lanes (user report 2026-11-22: a
        # 25/25/19/25 party stepped in and out of a castle-side pirate's
        # lane until it nearly died).
        if not on_ship and th.pirates and self._strong_vs_pirates(party):
            hunt = self._pirate_hunt_step(gmap, party, pos, th)
            if hunt is not None:
                return self._emit_key(state_machine, _DIR_TO_KEY[hunt], guarded=False)

        # A dragon following on foot: walk into a nearby town, or stop
        # running and fight it (batch 67c0de5 b6 seed 57).
        key = self._outrun_or_engage(state_machine, screen, gmap, party, pos, th, dragon_lanes)
        if key is not None:
            return key

        if not th.unsafe_end(pos):
            return None
        # A few steps from the town gate the trip is walking into
        # (batch 0442fe7 seed 128: the escape stepped off the lane at (8, 44)
        # beside the gate at (7, 44), the trip stepped back, and so on for
        # ~2,600 steps until the party starved with 884 gold). Only the
        # escape: checked before the pirate hunt it cut a strong party's hunt
        # off one step from Death Gulch's gate, and the hunt and the trip took
        # turns there for thousands of steps (batch 2eacc2d seeds 131-138).
        if (
            not on_ship
            and plan is not None
            and plan.legs
            and plan.legs[0].action == "ARRIVE"
            and self._last_steps_into_town(gmap, party, pos, {plan.legs[0].end})
        ):
            return None

        # Standing on a chest under fire: take it now (one action), then the
        # usual rule (fight or leave). Stepping off first made the party walk
        # back in for it, again and again (user report 2026-11-21).
        if not on_ship and not self._chest_too_risky(party) and any(
            str(o.get("tile", "")).lower() == "chest" and (o.get("x"), o.get("y")) == pos
            for o in objects_on(party, gmap)
        ):
            return self._open_chest(state_machine, party, guarded=False)

        has_key = any(not m.is_dead() and m.keys > 0 for m in party.members)
        if on_ship:
            move = ship_escape(
                gmap,
                party,
                pos,
                th,
                lambda x, y: can_move_to(gmap, x, y, Transport.SHIP, party=party)
                or (has_key and self._is_locked_door(gmap, x, y)
                    and locked_door_passable(gmap, x, y, Transport.SHIP, party)),
                prefer_engage=not party_has_low_hp(party),
            )
        else:
            move = foot_escape(
                gmap,
                party,
                pos,
                th,
                lambda x, y: can_move_to(gmap, x, y, Transport.FOOT, party=party),
                prefer_engage=not party_has_low_hp(party) and not th.squid_engage,
                rank=self._capture_escape_rank(gmap, party, th),
            )
        if move.key == "attack" and move.direction is not None:
            return self._attack(state_machine, move.direction)
        if move.key == "fire" and move.direction is not None:
            self._key_queue.append(_DIR_TO_KEY[move.direction])
            return self._emit_key(state_machine, pygame.K_f, guarded=False)
        if move.key == "move" and move.direction is not None:
            d = move.direction
            nx, ny = (px + d.dx) % gmap.width, (py + d.dy) % gmap.height
            if has_key and self._is_locked_door(gmap, nx, ny):
                # Advancing through a door (Ambrosia's water door): unlock it.
                key_idx = next(
                    i + 1 for i, m in enumerate(party.members) if not m.is_dead() and m.keys > 0
                )
                self._queue_text(f"{key_idx}{d.name[0].lower()}", enter=False)
                return self._emit_key(state_machine, pygame.K_u, guarded=False)
            return self._emit_key(state_machine, _DIR_TO_KEY[d], guarded=False)
        return self._emit_key(state_machine, pygame.K_SPACE, guarded=False)

    def _outrun_or_engage(self, state_machine, screen, gmap, party, pos, th, dragon_lanes) -> int | None:
        """A dragon chasing a party that dodges its breath on foot (batch
        67c0de5 b6 seed 57: fled 13 tiles south with the dragon three
        behind, ~2,000 HP lost, wiped). LairWare's dragon moves as fast as
        the party, so the lane escape never gets out of range.

        1. A town or castle gate within _REFUGE_STEPS that the party reaches
           before any monster can engage: walk in (re-checked every turn).
           Inside, the usual town rules heal or rest. At most one refuge per
           _REFUGE_COOLDOWN turns, so the dragon waiting at the gate can't
           make the party bounce in and out.
        2. The escape has run _ESCAPE_CAP_TURNS turns with the dragon still
           in view and HP lower than at its start, or a refuge was just
           used and the dragon is still there: a party that can take the
           breath steps up to it and fights. Otherwise None (the old escape).
        Pirates are left to the lane escape: they can't leave the water, so
        walking inland does get out of range."""
        if party.transport != Transport.FOOT or not dragon_lanes:
            self._escape_log = None
            return None
        w, h = gmap.width, gmap.height
        chasing = [
            (c["x"], c["y"])
            for c in getattr(screen, "creatures", ()) or ()
            if "x" in c and "y" in c and creature_name(c) == "dragon"
            and manhattan(w, h, pos, (c["x"], c["y"])) <= _CHASE_RADIUS
        ]
        dragons = [d for d in chasing if _cheb(w, h, pos, d) <= _SHOOT_VIEW]
        if not chasing:
            self._escape_log = None
            return None
        now = party.moves
        hp = sum(m.hp for m in party.members if not m.is_dead())
        log = self._escape_log
        if log is not None and now - log[2] > 2:
            log = None
        if log is None and th.unsafe_end(pos):
            log = [now, hp, now]
        if log is not None:
            log[2] = now
        self._escape_log = log

        # Chasing (within _CHASE_RADIUS) is enough: the dragon comes on
        # whatever the party does, and by the time it is in view the gate
        # is often cut off (seed 57: Britain was open at distance 8 and
        # closed at 5, the dragon at the castle wall beside both gates).
        if now >= self._refuge_until:
            route = self._refuge_route(screen, gmap, party, pos)
            if route is not None:
                if not route:
                    self._refuge_until = now + _REFUGE_COOLDOWN
                    self._escape_log = None
                    return self._emit_key(state_machine, pygame.K_e, guarded=False)
                nxt = route[0]
                d = next(
                    d for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST)
                    if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) == nxt
                )
                return self._emit_key(state_machine, _DIR_TO_KEY[d], guarded=False)

        failed = log is not None and now - log[0] >= _ESCAPE_CAP_TURNS and hp < log[1]
        refuge_spent = now < self._refuge_until
        if dragons and (failed or refuge_spent) and not party_has_low_hp(party) and self._can_take_broadsides(party):
            for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                if ((pos[0] + d.dx) % w, (pos[1] + d.dy) % h) in dragons:
                    return self._attack(state_machine, d)
            step = self._pirate_hunt_step(gmap, party, pos, th, pirates=dragons)
            if step is not None:
                return self._emit_key(state_machine, _DIR_TO_KEY[step], guarded=False)
        return None

    def _refuge_route(self, screen, gmap, party, pos) -> list[tuple[int, int]] | None:
        """The walk (tiles after ``pos``) to a town or castle gate within
        _REFUGE_STEPS on which no monster engages, with the fewest turns in
        a dragon's or pirate's line, or None. Monsters move by LairWare's
        MoveMonsters (UltimaMisc.c:1191-1236): engaged at distance 1, else
        the diagonal step toward the party, then the vertical, then the
        horizontal one; a first step onto the party engages. Each turn
        ending in a shooter's line counts as a hit, and every member must be
        able to take all of them at their worst."""
        w, h = gmap.width, gmap.height
        portals = getattr(gmap, "portals", ()) or ()
        goals = {
            (p.x, p.y) for p in portals
            if 1 <= p.dest_map_id <= 12 and p.dest_map_id not in _NO_REFUGE_MAPS
            and manhattan(w, h, pos, (p.x, p.y)) <= _REFUGE_STEPS
        }
        if not goals:
            return None
        if pos in goals:
            return []
        barred = {(p.x, p.y) for p in portals}
        terrain_ok = getattr(screen, "_lw_monster_terrain_ok", None)
        am = getattr(screen, "asset_mgr", None)
        mons: list[tuple[str, tuple[int, int]]] = []
        for c in getattr(screen, "creatures", ()) or ():
            if "x" not in c or "y" not in c:
                continue
            kind = creature_name(c)
            if kind == "whirlpool" or _cheb(w, h, pos, (c["x"], c["y"])) > _REFUGE_STEPS + 3:
                continue
            cr_def = am.get_creature(kind) if am is not None else None
            if cr_def is not None and cr_def.wontattack and not c.get("hunts"):
                continue
            mons.append((kind, (c["x"], c["y"])))

        def heading(delta: int, span: int) -> int:
            delta = ((delta + span // 2) % span) - span // 2
            return (delta > 0) - (delta < 0)

        def monsters_turn(ms, at):
            """LairWare's monster phase after the party steps onto ``at``:
            (new positions, turns in a line) or None when one engages."""
            out = list(ms)
            hits = 0
            for i, (kind, (cx, cy)) in enumerate(out):
                if manhattan(w, h, (cx, cy), at) <= 1:
                    return None
                dx, dy = heading(at[0] - cx, w), heading(at[1] - cy, h)
                if ((cx + dx) % w, (cy + dy) % h) == at:
                    return None
                others = {q for j, (_k, q) in enumerate(out) if j != i}
                for sx, sy in ((dx, dy), (0, dy), (dx, 0)):
                    if sx == 0 and sy == 0:
                        continue
                    t = ((cx + sx) % w, (cy + sy) % h)
                    if t == at or t in barred or t in others:
                        continue
                    if terrain_ok is not None and terrain_ok(kind, *t):
                        out[i] = (kind, t)
                        break
                if kind in ("dragon", "pirate") and at in lane_tiles_for(w, h, out[i][1], gmap):
                    hits += 1
            return out, hits

        living = [m for m in party.members if not m.is_dead()]
        min_hp = min((m.hp for m in living), default=0)
        best: tuple[tuple[int, int], list[tuple[int, int]]] | None = None

        def walk(cur, ms, path, hits):
            nonlocal best
            if best is not None and (hits, len(path)) >= best[0]:
                return
            if cur in goals:
                best = ((hits, len(path)), list(path))
                return
            left = _REFUGE_STEPS - len(path)
            for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                n = ((cur[0] + d.dx) % w, (cur[1] + d.dy) % h)
                if n == pos or n in path or any(q == n for _k, q in ms):
                    continue
                if min(manhattan(w, h, n, g) for g in goals) > left - 1:
                    continue
                if not can_move_to(gmap, n[0], n[1], Transport.FOOT, party=party):
                    continue
                turn = monsters_turn(ms, n)
                if turn is None:
                    continue
                if (hits + turn[1]) * _BROADSIDE_MAX >= min_hp:
                    continue
                path.append(n)
                walk(n, turn[0], path, hits + turn[1])
                path.pop()

        walk(pos, mons, [], 0)
        return best[1] if best is not None else None

    @staticmethod
    def _strong_vs_pirates(party) -> bool:
        """Healthy, unpoisoned and every living member at level 8+."""
        living = [m for m in party.members if not m.is_dead()]
        return (
            bool(living)
            and not party_has_low_hp(party)
            and all(m.status != Status.POISONED and m.level >= _PIRATE_HUNT_MIN_LEVEL for m in living)
        )

    def _pirate_hunt_step(
        self, gmap, party, pos, th, pirates=None, limit: int = _PIRATE_HUNT_RANGE
    ) -> Direction | None:
        """First step of the shortest land path (lanes allowed) to a tile
        orthogonally next to a pirate (of ``pirates``, default all), within
        ``limit`` steps."""
        w, h = gmap.width, gmap.height
        reach = self._foot_reachable(gmap, party, pos)
        engage = {
            ((p[0] + dx) % w, (p[1] + dy) % h)
            for p in (th.pirates if pirates is None else pirates)
            for dx, dy in _NEIGHBOURS4
        } & reach
        if not engage:
            return None
        seen = {pos}
        frontier: list[tuple[tuple[int, int], Direction | None]] = [(pos, None)]
        for _ in range(limit):
            if not frontier:
                break
            nxt = []
            for cur, first in frontier:
                for d in (Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST):
                    n = ((cur[0] + d.dx) % w, (cur[1] + d.dy) % h)
                    if n in seen or n not in reach or n in th.pirates:
                        continue
                    step = first or d
                    if n in engage:
                        return step
                    seen.add(n)
                    nxt.append((n, step))
            frontier = nxt
        return None

    @staticmethod
    def _is_locked_door(gmap, x: int, y: int) -> bool:
        t = gmap.get_tile(x, y)
        return t is not None and str(getattr(t, "name", "")).lower() == "locked_door"

    def _attack(self, state_machine: StateMachine, d: Direction) -> int:
        self._queue_text(d.name[0].lower(), enter=False)
        return self._emit_key(state_machine, pygame.K_a, guarded=False)

    def _lane_guard(self, state_machine: StateMachine, key: int) -> int:
        """Last check before a move: never step into a lane / squid reach."""
        th = self._threats
        if th is None or key not in _KEY_TO_DIR:
            return key
        screen = state_machine.current_screen
        if type(screen).__name__ != "OverworldScreen" or screen.text_log.is_waiting_for_input:
            return key
        party = screen.party
        d = _KEY_TO_DIR[key]
        gmap = screen.game_map
        dest = ((party.x + d.dx) % gmap.width, (party.y + d.dy) % gmap.height)
        here = (party.x, party.y)
        w, h = gmap.width, gmap.height
        healthy = not party_has_low_hp(party)
        if dest in th.lanes:
            # User rule (2026-11-21): step into a lane only to keep advancing
            # on the pirate (fight and take its ship) with a party that can
            # take the fire; otherwise go somewhere else. Never wait.
            if healthy and all(
                manhattan(w, h, dest, p) < manhattan(w, h, here, p)
                for p in th.lane_pirates(dest)
            ):
                return key
            return self._blocked_elsewhere(dest)
        if dest in th.squid_engage:
            # User rule: fight the squid on foot when healthy (from a ship the
            # cannons deal with it); a hurt or poisoned party goes elsewhere.
            if healthy and party.transport != Transport.SHIP and all(
                m.status != Status.POISONED for m in party.members if not m.is_dead()
            ):
                return key
            return self._blocked_elsewhere(dest)
        return key

    def _blocked_elsewhere(self, tile: tuple[int, int]) -> int:
        """Refuse a threatened step: bar the tile for a while and re-plan
        around it (or toward another destination) from the next tick."""
        self._blocked_tiles[tile] = self._ow_turn + _BLOCK_TURNS
        self._trip = None
        return pygame.K_SPACE

    def _active_blocks(self) -> set[tuple[int, int]]:
        now = self._ow_turn
        for t in [t for t, until in self._blocked_tiles.items() if until < now]:
            del self._blocked_tiles[t]
        return set(self._blocked_tiles)

    def _monster_avoid(self, screen, party, px: int, py: int, goal: Goal, living) -> set[tuple[int, int]]:
        """Soft avoid tiles for path planning (hard threats come from _threats)."""
        gmap = screen.game_map
        cur_map_id = self._screen_map_id(screen, party)
        avoid: set[tuple[int, int]] = set()
        th = self._threats
        if th is not None:
            avoid |= th.hard_avoid()
        avoid |= self._active_blocks()
        creatures = getattr(screen, "creatures", []) or []
        if cur_map_id in _PIRATE_SEA_MAPS and party.transport == Transport.SHIP:
            avg_max_hp = sum(m.max_hp for m in living) // max(1, len(living)) if living else 0
            for c in creatures:
                tname = creature_name(c)
                if "x" not in c or "y" not in c:
                    continue
                cx, cy = c["x"], c["y"]
                if tname == "whirlpool":
                    if cur_map_id == 0 and goal != Goal.SAIL_WHIRLPOOL:
                        avoid.add((cx, cy))
                        for ox, oy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                            avoid.add(((cx + ox) % gmap.width, (cy + oy) % gmap.height))
                    continue
                if tname not in ("serpent", "squid"):
                    continue
                rad = 3 if (tname == "serpent" and avg_max_hp < 600) else 2
                for ox in range(-rad, rad + 1):
                    for oy in range(-rad, rad + 1):
                        if abs(ox) + abs(oy) <= rad:
                            avoid.add(((cx + ox) % gmap.width, (cy + oy) % gmap.height))
        elif cur_map_id in _PIRATE_SEA_MAPS and party.transport != Transport.SHIP and living:
            if th is not None:
                avoid |= th.squid_coast
            # Frigate tiles are for boarding (trip legs target them directly);
            # never walk across one as a shortcut.
            avoid |= {
                (obj.get("x"), obj.get("y"))
                for obj in objects_on(party, gmap)
                if str(obj.get("tile", "")).lower() == "frigate"
            }
            avg_max_hp = sum(m.max_hp for m in party.members) // max(1, len(party.members))
            broke_and_starving_nav = (
                party.gold < 30
                and any(m.food == 0 for m in living)
                and all(m.hp * 10 >= m.max_hp * 3 for m in living)
            )
            # User rule (2026-11-21, being chased): steer around land
            # monsters only while outrunning them to a town (_flee_plan);
            # otherwise meet them (no zig-zagging).
            avoid_all_land = self._fleeing and not broke_and_starving_nav
            for c in creatures:
                tname = creature_name(c)
                if "x" not in c or "y" not in c or tname in ("whirlpool", "pirate"):
                    continue
                is_sea = tname in SEA_MONSTERS
                if tname == "squid" and not avoid_all_land and th is not None and not th.squid_engage:
                    continue  # fighting squids on foot (see _threat_escape)
                if (is_sea and (avg_max_hp < 400 or avoid_all_land)) or (not is_sea and avoid_all_land):
                    cx, cy = c["x"], c["y"]
                    rad = 2 if (avoid_all_land and (is_sea or goal in (Goal.BUY_FOOD, Goal.RESURRECT_DEAD, Goal.CURE_POISON))) else 1
                    for ox in range(-rad, rad + 1):
                        for oy in range(-rad, rad + 1):
                            if abs(ox) + abs(oy) <= rad:
                                avoid.add(((cx + ox) % gmap.width, (cy + oy) % gmap.height))
        # Never walk through the active moongate by accident.
        if cur_map_id == 0:
            phase = getattr(screen, "trammel_phase", None)
            for g in getattr(gmap, "moongates", ()) or ():
                if g.phase == phase:
                    avoid.add((g.x, g.y))
        return avoid

