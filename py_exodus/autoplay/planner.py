"""Milestone goal evaluator and survival helpers for Full Autoplay."""
from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from py_exodus.autoplay.equipment import (
    best_owned_armor,
    best_owned_weapon,
    best_shop_upgrade,
)
from py_exodus.constants import ArmorType, Profession, Status, WeaponType

if TYPE_CHECKING:
    from py_exodus.entities.party import Party


class Goal(str, Enum):
    """High-level Ultima III progression milestones."""

    SETUP_PARTY = "setup_party"
    BUY_FOOD = "buy_food"
    RESURRECT_DEAD = "resurrect_dead"
    CURE_POISON = "cure_poison"
    OUTFIT_BRITAIN = "outfit_britain"
    GRIND_AND_LEVEL = "grind_and_level"
    BUY_TORCHES = "buy_torches"
    GET_MARK_KINGS = "get_mark_kings"
    BUY_KEYS = "buy_keys"
    SAIL_WHIRLPOOL = "sail_whirlpool"
    AMBROSIA_CARDS_SHRINES = "ambrosia_cards_shrines"
    EXIT_AMBROSIA = "exit_ambrosia"
    GET_REMAINING_MARKS = "get_remaining_marks"
    DIG_EXOTICS = "dig_exotics"
    CONQUER_EXODUS = "conquer_exodus"
    DONE = "done"


# A town or castle rest starts under this share of max HP (user ruling
# 2026-11-25, the surface rest line): Lord British adds 100 max HP a level
# with no healing (LairWare Transact), so at 85% a level-up alone kept the
# party passing beside him for hundreds of turns (trace_20261125-184644).
TOWN_REST_BELOW_PCT = 70
HEAL_BELOW_PCT = 85


def needs_heal(party: Party, below_pct: int = HEAL_BELOW_PCT) -> bool:
    """Return True if any living member is below ``below_pct``% HP (85 by
    default) or poisoned and missing HP."""
    for m in party.members:
        if not m.is_dead() and m.max_hp > 0 and (
            m.hp * 100 < m.max_hp * below_pct
            or (m.status == Status.POISONED and m.hp + 30 < m.max_hp)
        ):
            return True
    return False


def needs_cure(party: Party) -> bool:
    """Return True if any member is poisoned, dead, or ashes."""
    for m in party.members:
        if m.status in (Status.POISONED, Status.DEAD, Status.ASH):
            return True
    return False


# Ambrosia budget (user rule 2026-11-21: never go there about to starve;
# abort for food in time). Surface eating is 1 food per member every 10
# moves (Party.age_chars eats a tenth of a ration each Sosaria turn, the
# C64's rate; ledger T-14); a visit runs ~1500-2500 moves, and
# finding a pirate and sailing out ~500-800.
AMBROSIA_ENTRY_FOOD = 200
# Once every living member holds this much, the Ambrosia trips need no more
# food: the gates stop counting it and the party sails (review 2026-11-25:
# meals on the way out raised the food part of the gate over the gold, and
# the trip fell back to grinding after every purchase). The 50 rations
# under the entry food are the sail to the whirlpool and the first steps
# ashore (a ration per member every 10 moves, ledger T-14: ~500 moves).
AMBROSIA_FOOD_FLOOR = 150
AMBROSIA_SHRINE_BUDGET = 4500
AMBROSIA_ABORT_FOOD = 80
# Food every living member sets out for Castle Exodus with. BUY_FOOD fires
# under 75 (needs_food), and once the party is past the serpent a food run
# means the moongate out and back (up to a 96-turn wait each way). The trip
# from Britain to the castle door ran ~550-600 moves in the batch traces
# (seed 2 at bdbd73a: 134 -> 104 at the door, seed 4: 126 -> 113, seed 10:
# 104 -> 88), the rest at the door to full HP and MP up to ~500 more
# (seed 4: 113 -> 75, seed 10: 88 -> 74), and the castle itself ~100
# (seed 1: 302 -> 298). A ration a member every 10 moves: ~120 food on top
# of the 75 bar, so 200. A party that set out with 134 fell under the bar
# at the door and went back out for food (seed 2, seeds 4 and 10).
EXODUS_ENTRY_FOOD = 200
# Gold for a food run that fills past EXODUS_ENTRY_FOOD: under it the grocer
# fills to 150 only (controller _food_shop_target), and asking would loop.
EXODUS_FOOD_RUN_GOLD = 700
# A return trip for stats needs keys too. Doors relock between visits, and
# the live trace of 2026-11-22 spent up to 5 a visit: (45,17), (58,3),
# the water door (39,61), (50,6) chasing a pirate ship, (10,6) to the
# intelligence shrine. Budget for all of them plus spares. The last one is
# kept for the way out.
AMBROSIA_RETURN_KEYS = 8
AMBROSIA_EXIT_KEYS = 1
# A Death Gulch raid needs keys for its locked doors AND gold to bribe its
# guards (user 2026-11-22). Since the raid bribes only the gold room's
# guard, a raid spends one key (the inner door, 33,32) and one bribe (100
# gold): the floor is those plus a spare of each (user 2026-12-02).
DEATH_GULCH_KEYS = 2
DEATH_GULCH_BRIBE_GOLD = 200
# Raids before the cards stop at this much gold; a return trip's raids stop
# at what it costs, up to RETURN_TRIP_MAX_GOLD (raid_gold_target).
DEATH_GULCH_GOLD_CAP = 9000
# A key run stocks up for every raid still to come instead of walking back
# to the guild after each (user 2026-11-23: fewer Grey runs, less time,
# food and danger). Batch traces (6,628 Death Gulch visits, b10-*/r100-*):
# 859 gold and 0.98 keys a visit, ~875 gold a key; rounded down so the
# stock errs long.
DEATH_GULCH_GOLD_PER_KEY = 850
# Towns with a guild (controller._GUILD_TOWNS): Grey, Devil Guard, Dawn, Fawn.
GUILD_TOWN_IDS = frozenset({6, 7, 11, 12})
# Torches carried into a dungeon trip (user 2026-12-01: a lit dungeon is
# far better to watch). A torch lights 255 dungeon turns and every entry
# and every strange wind puts the light out (LairWare UltimaDngn.c:91,
# 192-193, 280-283). Batch 672848a (57 runs, simulated burn): the Fire and
# Snake dungeons took 14-15 torches a visit, p95 24 and 22, max 29; Dardin
# (the Kings mark) p95 3, max 4. The guild sells 5 for 30 gold.
TORCHES_DEEP_TRIP = 30
TORCHES_KINGS_TRIP = 8
TORCH_PACK_PRICE = 30
# Card trips budget the same 8 (user live trace 2026-11-22): the Moons card
# alone sits behind (45,17), (50,6) and (11,6), and the exit rule fires on
# the last key, so the old needed+2 budget (4 keys) turned back five tiles
# short of (6,6) on four visits running.
AMBROSIA_CARD_KEYS = AMBROSIA_RETURN_KEYS
# Keys are bought in bulk while the party is rich (user 2026-12-01: "buy a
# buttload when we can ... if we do start to get down < 10 keys again, we
# can buy another buttload with gold from raids"). One Ambrosia cycle uses
# ~6 raid keys (a 4,500-6,000 gold trip at ~860 gold a raid key) plus the
# trip's 8, and the Death Gulch gate wants 2 held after it: 20. Under 10
# the next trip's 8 would leave the gate short, so restock there.
KEY_BULK_STOCK = 20
KEY_RESTOCK = 10
# Gold a bulk buy never spends: the guards' bribe gold and the 500
# resurrection reserve every optional purchase keeps (optional_purchase_ok).
KEY_BULK_RESERVE = max(DEATH_GULCH_BRIBE_GOLD, 500)


def _pol(policy):
    if policy is not None:
        return policy
    from py_exodus.autoplay.policy import CLASSIC_POLICY

    return CLASSIC_POLICY


def alcort_wisdom_gap(party: Party, policy=None) -> int | None:
    """Shrine points (100 gold each on Ambrosia) until a living member can
    cast ALCORT (max MP 35: a Cleric's MP is WIS; a Paladin's or
    Illusionist's WIS // 2; a Druid's max(INT, WIS) // 2, so the points may
    be INT; a Ranger's min(INT, WIS) // 2, so both). The cheapest member's
    count; 0 = already able; None = nobody can get there."""
    return _pol(policy).alcort_wisdom_gap(party)


def entry_food_gold(living) -> int:
    """Gold to top every living member up to AMBROSIA_ENTRY_FOOD. The grocer
    sells in 25s (controller food packs), so each shortfall rounds up to a
    pack, plus a fifth for meals eaten on the way: buying the food never
    drops the party under a gate that counts it (review 2026-11-25). 0 once
    everyone holds AMBROSIA_FOOD_FLOOR: the grocer is not visited again."""
    if all(m.food >= AMBROSIA_FOOD_FLOOR for m in living):
        return 0  # fed for the trip: meals on the way don't move the gate
    return sum(
        -(-max(0, AMBROSIA_ENTRY_FOOD - m.food) // 25) * 25 for m in living
    ) * 6 // 5


def ambrosia_trip_gold(party: Party, needed_keys: int = 0, policy=None) -> int:
    """Gold the party should hold before sailing for Ambrosia.

    User ruling (2026-11-22): save the full shrine budget for the first
    trip. The early cheap ALCORT trip (2026-11-21) was for the poisoning,
    which turned out to be Death Gulch chest traps (now opened safely), and
    it bought only ~11 wisdom. The target also covers the food and keys
    still to buy, so buying them never drops the party back under it. A
    party whose ALCORT costs more than a Cleric's 10 points (a Druid's 45)
    saves the difference too, so trip 1 buys ALCORT and the chest opener's
    DEX as the standard party's does (2026-12-05).
    """
    return _pol(policy).ambrosia_trip_gold(party, needed_keys=needed_keys)


def needs_food(party: Party) -> bool:
    """Return True if party food supply or any living member's food is low."""
    if party.food < 300:
        return True
    return any(not m.is_dead() and m.food < 75 for m in party.members)


# Food a living member can run down to while the party saves for a
# resurrection: 1 food per 10 moves, so ~400 moves to earn the rest.
RESURRECT_FOOD_FLOOR = 40


def resurrection_cost(party: Party) -> int | None:
    """Gold for the cheapest dead member (500, or 900 for ashes); None if
    nobody is dead or in ashes. is_dead() is DEAD only, so ashes were never
    counted and an ashen member was never recalled (user 2026-12-01: Recall
    them just as the dead are Resurrected)."""
    costs = [900 if m.status == Status.ASH else 500 for m in party.members if m.is_disabled()]
    return min(costs) if costs else None


def saving_to_resurrect(party: Party) -> bool:
    """A member is dead and nobody living is about to starve: food waits for
    the resurrection (batch 775884a seed 3 spent 80 of 490 gold on food at
    74 each with the Cleric dead, and wiped). Bought first, food would also
    drop a party that can just afford the healer back under the price."""
    if resurrection_cost(party) is None:
        return False
    return all(m.food >= RESURRECT_FOOD_FLOOR for m in party.members if not m.is_disabled())


# HP a poisoned member keeps in hand while the caster's MP comes back.
ALCORT_WAIT_MARGIN = 25


def alcort_coming(party: Party, map_id: int, policy=None) -> bool:
    """A living member whose MP pool reaches ALCORT's 35 will have the MP
    before any poisoned member runs low: skip the healer and cure on the
    spot (user 2026-11-22: a Cleric with WIS 35 walked the party to a
    healer). Surface MP returns 1 a turn (a Druid 2) against 1 HP of poison;
    off the surface, MP comes every 4th turn."""
    return _pol(policy).alcort_coming(party, map_id)


_CLERIC_CASTERS = (Profession.CLERIC, Profession.DRUID, Profession.PALADIN, Profession.RANGER)
_WIZARD_CASTERS = (
    Profession.WIZARD,
    Profession.DRUID,
    Profession.ALCHEMIST,
    Profession.ILLUSIONIST,
    Profession.LARK,
)


def stat_cap(member, cap_attr: str) -> int:
    """The member's shrine cap for a stat: it belongs to the RACE
    (``Race.max_str`` etc.; Human 75, Bobbit WIS 99, Fuzzy INT 99...).
    Reading ``member.max_str`` (absent) defaulted every cap to 99, so a
    capped member kept paying 100 gold a point for nothing."""
    race = getattr(member, "race", None)
    cap = getattr(race, cap_attr, None) if race is not None else None
    if cap is None:
        cap = getattr(member, cap_attr, 99)
    return int(cap)


def member_needs_shrine_stat(member, stat_attr: str, cap_attr: str, policy=None) -> bool:
    """Return True if this living member should raise ``stat_attr`` at an Ambrosia Shrine."""
    return _pol(policy).member_needs_shrine_stat(member, stat_attr, cap_attr)


# Shrine buying order (user request 2026-11-22), worked out from the code:
#  * Hit roll is rand(0..255) + bonus > 128 (monster defence is always 128),
#    and the bonus is 255 once DEX >= 40 (combat/resolver.py): DEX 15 hits
#    55%, DEX 40 always hits. DEX above 40 only helps dodge chest traps.
#  * Damage is rand(STR | 1) + STR / 2 + 3 * weapon + 4
#    (combat/resolver.py): about +1 average damage per STR point.
#  * Cleric MP = WIS, Wizard MP = INT; auto-combat casts SANCTU_MANI (50),
#    NOXUM (50), ZXKUQYB (70) and UNSPEAKABLE (75).
# Each step: (professions, stat, cap attr, target). A target above the
# race cap stops at the cap. 100 gold buys one point.
_MELEE_FIRST = (Profession.FIGHTER, Profession.BARBARIAN, Profession.PALADIN, Profession.RANGER)
_DEX_SECOND = (Profession.THIEF, Profession.LARK)
_HEALERS = (Profession.CLERIC,)
_MAGES = (Profession.WIZARD,)
_EVERYONE = tuple(Profession)
_CLERIC_OPENS_PLAN: tuple[tuple[tuple[Profession, ...], str, str, int], ...] = (
    # Healer WIS to the race cap first (user ruling 2026-11-22): ALCORT,
    # SANCTU_MANI and ZXKUQYB on the way, and the biggest APPAR UNEM pool,
    # so Death Gulch raids stop waiting for MP and every later trip comes
    # sooner.
    (_HEALERS, "wisdom", "max_wis", 99),
    ((Profession.DRUID,), "wisdom", "max_wis", 70),  # Druid MP = WIS // 2
    (_MELEE_FIRST, "dexterity", "max_dex", 40),      # always hit
    (_DEX_SECOND, "dexterity", "max_dex", 40),
    (_HEALERS, "dexterity", "max_dex", 40),
    (_MAGES, "dexterity", "max_dex", 40),
    (_EVERYONE, "dexterity", "max_dex", 40),
    (_MAGES, "intelligence", "max_int", 50),        # NOXUM (multi-fireball)
    (_MAGES, "intelligence", "max_int", 75),        # UNSPEAKABLE (multi-death bolt)
    # Same points as STR to the cap, split nearer LairWare's swings-to-kill
    # sweet spot (S66/D74; hit = 0.5 + 0.5*(DEX+1)/100): Fighter 75 points
    # (STR 66, DEX 74), Thief 60 (STR 55, DEX 60). Experiment 2026-12-02.
    (_MELEE_FIRST, "strength", "max_str", 66),      # damage
    (_DEX_SECOND, "strength", "max_str", 55),
    (_MELEE_FIRST, "dexterity", "max_dex", 74),     # hit chance
    (_DEX_SECOND, "dexterity", "max_dex", 60),
    (_MAGES, "intelligence", "max_int", 99),
    # ---- return trips stop here: DEX 40 all, maxed caster MP (user ruling
    # 2026-11-22); the steps below are bought only with leftover gold.
    (_EVERYONE, "strength", "max_str", 99),
    (_DEX_SECOND, "dexterity", "max_dex", 74),
)

# EXPERIMENT (thief-get, user-approved 2026-12-02): the Thief opens Death
# Gulch's chests with G instead of the Cleric's APPAR UNEM, trap risk
# accepted (controller._chest_opener with raid=True). A Thief's evade is
# rand(256) < DEX + 129 (world/chests.disarm_factor), so at DEX 99 a trap
# goes off 28 times in 256. Stat order then (user ruling 2026-12-02): the
# Cleric's WIS only to ALCORT (35 MP; Cleric MP = WIS), the Thief's DEX to
# the race cap, and only then the Cleric's WIS to the cap. False restores
# the APPAR UNEM raids and the plan above.
THIEF_OPENS_RAID_CHESTS = True
_THIEF_OPENS_PLAN: tuple[tuple[tuple[Profession, ...], str, str, int], ...] = (
    (_HEALERS, "wisdom", "max_wis", 35),             # ALCORT (35 MP)
    ((Profession.DRUID,), "wisdom", "max_wis", 70),  # ALCORT (35 MP; Druid MP = WIS // 2)
    ((Profession.THIEF,), "dexterity", "max_dex", 99),  # chest traps
) + _CLERIC_OPENS_PLAN


def shrine_plan() -> tuple[tuple[tuple[Profession, ...], str, str, int], ...]:
    """The shrine buying order for the current THIEF_OPENS_RAID_CHESTS."""
    return _THIEF_OPENS_PLAN if THIEF_OPENS_RAID_CHESTS else _CLERIC_OPENS_PLAN


def return_trip_steps() -> int:
    """Steps worth a dedicated return trip to Ambrosia (through Wizard INT 99)."""
    return 1 + next(
        i for i, (profs, stat, _c, t) in enumerate(shrine_plan())
        if profs == _MAGES and stat == "intelligence" and t == 99
    )


SHRINE_PLAN = shrine_plan()  # the plan as imported (tests, readers)
SHRINE_RESERVE = 150  # gold kept back on every donation
RETURN_TRIP_STEPS = return_trip_steps()
# One return trip's budget cap, and so the cap of the raids that pay for it
# (raid_gold_target). User 2026-12-01: fewer, bigger stat trips, the gold
# spread over the members (H, equipment.gold_hand_off) and pooled again at
# the shrines (J). Until then every return trip left at ~4,500-6,200 gold
# (item 7's trip fired at AMBROSIA_SHRINE_BUDGET first): 5-6 trips a game
# for a plan of ~34,000 gold (bulkkeys2-smoke seeds 1, 20). 20,000 is about
# two trips of it, and stays well under what four purses spread to
# GOLD_SPREAD_KEEP hold (4 x 8,300), so no chest gold meets the 9,999 cap.
RETURN_TRIP_MAX_GOLD = 20000


def next_shrine_goal(
    party: Party, steps: int | None = None, policy=None
) -> tuple[int, str, str, int] | None:
    """First unmet step of SHRINE_PLAN (or of its first ``steps`` steps):
    (member index, stat, cap attr, target clamped to the member's race
    cap), or None when all are met."""
    if policy is not None:
        return policy.next_shrine_goal(party, steps=steps)
    for profs, stat_attr, cap_attr, target in shrine_plan()[:steps]:
        for i, m in enumerate(party.members):
            if m.is_dead() or m.profession not in profs:
                continue
            goal = min(target, stat_cap(m, cap_attr))
            if getattr(m, stat_attr, 0) < goal:
                return (i, stat_attr, cap_attr, goal)
    return None


def return_trip_cost(party: Party, policy=None) -> int:
    """Gold to finish the return-trip steps of SHRINE_PLAN (100 a point)."""
    return _pol(policy).return_trip_cost(party)


def return_trip_gold(party: Party, policy=None) -> int:
    """Gold to hold before a return trip for stats (all cards owned): the
    rest of the return-trip steps (at most one trip's cap) plus the reserve
    and the food still to buy. 0 when no return trip is wanted."""
    cost = return_trip_cost(party, policy=policy)
    if cost == 0:
        return 0
    living = [m for m in party.members if not m.is_dead()]
    food_gold = entry_food_gold(living)
    # The keys still to buy are in the target too, so buying them never
    # drops the party back under it (and back to raiding).
    keys_gold = 50 * max(0, AMBROSIA_RETURN_KEYS - sum(m.keys for m in living))
    extras = SHRINE_RESERVE + food_gold + keys_gold
    # The stats are capped by a FIXED amount that leaves room for the most
    # food and keys a trip can need, so the target stays below the raid cap
    # and buying keys or food lowers it exactly as much as the gold. (Capping
    # by the current extras held it at 8,500: one key at 50 dropped the party
    # under, back to raiding, which uses keys; batch ccd5f52 seeds 100, 101,
    # 105, 108 looped there for ~100,000 steps.)
    most_extras = (
        SHRINE_RESERVE
        + len(party.members) * AMBROSIA_ENTRY_FOOD * 6 // 5
        + 50 * AMBROSIA_RETURN_KEYS
    )
    return min(cost, RETURN_TRIP_MAX_GOLD - 500 - most_extras) + extras


# Raids for a return trip run this far past what the trip costs. The cost
# counts the food still to buy, so every step eaten raised it: stopping at
# exactly the cost left the party bouncing at the line, re-entering Death
# Gulch for ~100 gold and a key, then sailing to Grey for that key (user
# live trace 2026-11-23, trace_20261123-060407, steps ~99,000-122,000).
RAID_TRIP_MARGIN = 500


def raid_gold_target(party: Party, cap: int, policy=None) -> int:
    """Gold a Death Gulch raid stops at. On return trips for stats, what the
    rest of the plan costs plus ``RAID_TRIP_MARGIN`` (user 2026-11-22: a
    party 1,100 gold short of its last INT points raided on to 8,500), at
    most RETURN_TRIP_MAX_GOLD (the trip is at most that less 500).
    Before the cards, ``cap``, or the first trip's gold plus the margin
    when a costly ALCORT puts that over the cap (2026-12-05)."""
    if policy is not None:
        return policy.raid_gold_target(party, cap)
    living = [m for m in party.members if not m.is_dead()]
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    trip = return_trip_gold(party) if has_all_cards else 0
    return min(trip + RAID_TRIP_MARGIN, RETURN_TRIP_MAX_GOLD) if trip else cap


def death_gulch_key_stock(party: Party, policy=None) -> int:
    """Keys to hold when leaving a guild for Death Gulch: the 2 the gate
    asks for plus one per ``DEATH_GULCH_GOLD_PER_KEY`` gold still to raid,
    capped by what the party can buy above the guards' bribe gold."""
    living = [m for m in party.members if not m.is_dead()]
    keys = sum(m.keys for m in living)
    short = max(0, raid_gold_target(party, DEATH_GULCH_GOLD_CAP, policy=policy) - party.gold)
    wanted = DEATH_GULCH_KEYS + -(-short // DEATH_GULCH_GOLD_PER_KEY)
    affordable = keys + max(0, party.gold - DEATH_GULCH_BRIBE_GOLD) // 50
    return min(wanted, affordable, 99)


def _death_gulch_keys_goal(party: Party, living: list, cur_map_id: int, policy=None) -> Goal | None:
    """BUY_KEYS when the raids need keys, else None."""
    keys = sum(m.keys for m in living)
    keys_short = DEATH_GULCH_KEYS - keys
    # Buy them only while the bribe gold survives the purchase.
    if keys_short > 0 and party.gold >= DEATH_GULCH_BRIBE_GOLD + 50 * keys_short:
        return Goal.BUY_KEYS
    # Already at the guild: stock up for every raid still to come, one key
    # at a time while the bribe gold survives each purchase.
    if cur_map_id in GUILD_TOWN_IDS and keys < death_gulch_key_stock(party, policy=policy):
        return Goal.BUY_KEYS
    return None


def _bulk_keys_goal(
    party: Party,
    living: list,
    cur_map_id: int,
    has_all_cards: bool,
    policy=None,
    *,
    raid_strategy: str = "death-gulch",
) -> Goal | None:
    """BUY_KEYS to buy keys in bulk (KEY_BULK_STOCK), else None.

    At a guild: keep buying up to the bulk stock while KEY_BULK_RESERVE
    survives each purchase, even if that drops the party under an Ambrosia
    trip's gold (it raids again first; user 2026-12-01).
    Elsewhere: under KEY_RESTOCK, go to a guild only with the gold for the
    whole bulk above KEY_BULK_RESERVE. A purchase moves gold and the bulk's
    price together, so a restock, once it fires, holds until the stock is
    full; and full, it fires again only after 11 keys are used, so raids
    (one key each) can't bounce it (the ccd5f52 key/raid loop). Leaving a
    guild short of the stock means under KEY_BULK_RESERVE + 50, which is
    under the restock's price too, so it can't send the party straight back.

    A deep trip's torches come first (review of 7d26b66, smoke seed 85,
    steps 37,910-39,946: the bulk spent Fawn's torch gold, the party left
    without torches, and the next torch run went to Grey): while they are
    wanted the planner's BUY_TORCHES decides, and the keys follow at the
    same guild with what is left.

    ``raid_strategy`` "dungeon": the raids use no keys, so the stock is
    Ambrosia's alone (AMBROSIA_RETURN_KEYS)."""
    if has_all_cards and return_trip_cost(party, policy=policy) == 0:
        return None  # keys have no use left
    # Dungeon raid mode uses no keys for raids: stock Ambrosia keys only.
    stock = AMBROSIA_RETURN_KEYS if raid_strategy == "dungeon" else KEY_BULK_STOCK
    restock = AMBROSIA_RETURN_KEYS if raid_strategy == "dungeon" else KEY_RESTOCK
    keys = sum(m.keys for m in living)
    if keys >= stock:
        return None
    if not all(every_living_has_mark(party, i) for i in (1, 2, 3)) and wants_torches(
        party, TORCHES_DEEP_TRIP, policy=policy
    ):
        return None
    if cur_map_id in GUILD_TOWN_IDS and party.gold >= KEY_BULK_RESERVE + 50:
        return Goal.BUY_KEYS
    if keys < restock and party.gold >= KEY_BULK_RESERVE + 50 * (stock - keys):
        return Goal.BUY_KEYS
    return None


def gold_has_a_use(party: Party, policy=None) -> bool:
    """Raid for gold only while it will be spent: cards still to fetch, or
    return trips for stats still pending (user ruling 2026-11-22)."""
    living = [m for m in party.members if not m.is_dead()]
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    return not has_all_cards or return_trip_cost(party, policy=policy) > 0


def saving_target(party: Party, policy=None) -> int:
    """Gold the plan is saving for: the first Ambrosia trip, or a return
    trip for stats (all cards owned); 0 when gold has no use."""
    if not gold_has_a_use(party, policy=policy):
        return 0
    living = [m for m in party.members if not m.is_dead()]
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    return (
        return_trip_gold(party, policy=policy)
        if has_all_cards
        else ambrosia_trip_gold(party, policy=policy)
    )


def optional_purchase_ok(party: Party, price: int, policy=None) -> bool:
    """An optional purchase (the spare Bow, item B) leaves the 500 gold
    resurrection reserve, and never takes the party from over the target it
    is saving for (the first Ambrosia trip, or a return trip for stats)
    back under it: a party that already holds a trip's gold sails, and
    doesn't raid again. Under the target it only delays the raid's end, once."""
    after = party.gold - price
    if after < 500:
        return False
    target = saving_target(party, policy=policy)
    if target and party.gold >= target > after:
        return False
    return True


# A town Healer's Heal: HP to max for 200 gold (LairWare UltimaMisc.c:
# 1726-1777, choice b, FULLHEAL). Paid only for a member missing at least
# PAID_HEAL_MIN_LOSS HP: Sanctu heals 11-30 for 10 MP, so 200 HP is ~10
# casts and ~100 turns of MP regen; smaller wounds keep the spells and rest.
HEALER_HEAL_PRICE = 200
PAID_HEAL_MIN_LOSS = 200


def big_wound_patient(party: Party) -> int | None:
    """1-based index of the living member missing the most HP, when that
    is at least ``PAID_HEAL_MIN_LOSS``; else None."""
    wounds = [
        (m.max_hp - m.hp, -i, i + 1)
        for i, m in enumerate(party.members)
        if not m.is_dead() and m.max_hp - m.hp >= PAID_HEAL_MIN_LOSS
    ]
    return max(wounds)[2] if wounds else None


def paid_heal_affordable(party: Party) -> bool:
    """A Heal leaves at least the 500 gold resurrection reserve, which also
    covers Death Gulch's 400-gold bribes. Unlike ``optional_purchase_ok`` it
    may spend gold saved for the next Ambrosia or return trip (user ruling
    2026-12-01): the strict rule let almost no Heal through, since a party
    badly hurt near a healer is nearly always saving for a trip."""
    return party.gold - HEALER_HEAL_PRICE >= 500


def pre_exodus_heal_patient(party: Party) -> int | None:
    """Setting out for the Castle of Death (user ruling 2026-12-01): 1-based index
    of the able member missing the most HP (any loss at all; ties to the
    lower index), while the party holds a Heal's price; else None. No
    resurrection reserve: every member holds all four Cards, so one
    survivor can win, and gold has no other use left. Food comes first:
    none while a living member is under EXODUS_ENTRY_FOOD (with 700+ gold
    the BUY_FOOD goal comes before this; under it the gold stays for the
    food runs on the way)."""
    if party.gold < HEALER_HEAL_PRICE:
        return None
    able = [(i + 1, m) for i, m in enumerate(party.members) if not m.is_disabled()]
    if any(m.food < EXODUS_ENTRY_FOOD for _, m in able):
        return None
    wounds = [(m.max_hp - m.hp, -i, i) for i, m in able if m.hp < m.max_hp]
    return max(wounds)[2] if wounds else None


def wants_torches(party: Party, target: int, policy=None) -> bool:
    """Short of ``target`` torches before a dungeon trip and able to pay.
    Under 4 the old run rule stands (80 gold with none, else 150); above
    it a top-up is an optional purchase (``optional_purchase_ok``: the
    resurrection reserve and the trip being saved for come first)."""
    torches = sum(m.torches for m in party.members if not m.is_dead())
    if torches >= target:
        return False
    if torches < 4:
        return party.gold >= (80 if torches == 0 else 150)
    return optional_purchase_ok(party, TORCH_PACK_PRICE, policy=policy)


def needs_shrine_stats(party: Party, policy=None) -> bool:
    """>= 500 gold (worth staying on Ambrosia for) and a plan step left."""
    if party.gold < 500:
        return False
    return next_shrine_goal(party, policy=policy) is not None


def _normalize_map_id(party: Party, map_id: int | str | None) -> int:
    raw_map = party.map_id if map_id is None else map_id
    if isinstance(raw_map, str) and raw_map.lower() == "ambrosia":
        return 13
    try:
        return int(raw_map)
    except (TypeError, ValueError):
        return party.map_id


def prefer_ranged_weapons(party: Party) -> bool:
    """Return True until the party has all 4 cards, remaining marks, and exotics."""
    living = [m for m in party.members if not m.is_dead()]
    if not living:
        return True
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    has_remaining_marks = all(every_living_has_mark(party, i) for i in (1, 2, 3))
    has_exotics = all(
        (m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
        and (m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) > 0)
        for m in party.members
    )
    return not (has_all_cards and has_remaining_marks and has_exotics)


# LairWare dungeonmech case 5 (UltimaDngn.c:300-318): the rod burns
# ``HPSubtract(chnum, 50)``.
ROD_BURN = 50
_ROD_HEALERS = (Profession.CLERIC, Profession.DRUID, Profession.PALADIN)


def rod_safe(m) -> bool:
    """Safe to touch the rod: half health or better after the burn
    (user 2026-11-25)."""
    return not m.is_dead() and m.hp - ROD_BURN >= m.max_hp // 2


def _caster(party: Party, professions, min_mp: int) -> int | None:
    for i, m in enumerate(party.members):
        if not m.is_dead() and m.profession in professions and m.mp >= min_mp:
            return i + 1
    return None


def rod_plan(party: Party, mark_idx: int, policy=None) -> tuple | None:
    """What to do about the rod of mark ``mark_idx`` (0 Kings, 1 Fire,
    2 Snake, 3 Force) for the living members who lack it.

    ``("touch", n)``: member n (1-based) needs it and is safe to burn.
    ``("heal", n, caster, letter)``: none is safe; a caster of Sanctu Mani
    (K, 50 MP, for a gap over Sanctu's 30) or of Sanctu (C, 10 MP) heals
    needer n, the one closest to safe.
    ``("wait", n)``: no MP to heal now, but passing turns on the rod helps:
    a living Sanctu caster whose MP pool reaches 10 will regain it while
    everyone has 10 rations or more, or needer n, not poisoned, regains
    the gap at +1 HP per 10 ticks before anyone's food runs low.
    ``("off", n)``: none is safe and none of that applies (a heal fountain
    or leaving to rest still can).
    None: every living member has this mark."""
    from py_exodus.constants import Spell

    pol = _pol(policy)
    needers = [
        (i + 1, m) for i, m in enumerate(party.members) if not m.is_dead() and m.marks[mark_idx] == 0
    ]
    if not needers:
        return None
    for n, m in needers:
        if rod_safe(m):
            return ("touch", n)
    n, m = min(needers, key=lambda nm: nm[1].max_hp // 2 + ROD_BURN - nm[1].hp)
    gap = m.max_hp // 2 + ROD_BURN - m.hp
    mani = pol.find_spell_caster(party, Spell.SANCTU_MANI, min_mp=50)
    if gap > 30 and mani is not None:
        return ("heal", n, mani[0], "k")
    sanctu = pol.find_spell_caster(party, Spell.SANCTU, min_mp=10)
    if sanctu is not None:
        return ("heal", n, sanctu[0], "c")
    living = [x for x in party.members if not x.is_dead()]
    # Never wait while someone is about to starve (the walk leaves the
    # dungeon at 0 food).
    if any(x.food < 10 for x in living):
        return ("off", n)
    if pol.rod_healers(party):
        return ("wait", n)
    # Party.age: +1 HP every 10th tick, a ration every 10 ticks: about
    # one ration per HP regained; keep a margin of 20.
    if m.status != Status.POISONED and all(x.food >= gap + 20 for x in living):
        return ("wait", n)
    return ("off", n)


# The dungeon autoplay fetches each mark from, and the mark's level (z,
# 0-based), from assets/maps (tests pin them): Kings in Dardin's Dungeon
# (level 2), Fire and Force in the Fires of Hell (level 8), Snake in the
# Snake dungeon (level 8). Each has a heal fountain within one level of the
# mark (Dardin z 2, Fire z 7, Snake z 6), so a member too weak for the rod
# can always be healed there (item 1).
MARK_DUNGEON = {0: 15, 1: 17, 2: 19, 3: 17}
MARK_LEVEL = {0: 1, 1: 7, 2: 7, 3: 7}


# Deep marks (autoplay round 1, item 3). Every mark beyond Kings is on a
# dungeon's level 8 (z 7). LairWare dungeonmech (UltimaDngn.c:196-209):
# a fight's monster is ``min(RandNum(0, z + 2), 6)`` into Orc, Skeleton,
# Giant, Daemon, Pincher, Dragon, Balron, so from z 4 on a Balron can come
# and at z 7 four rolls in ten are one. A hit does ``rand((monhpstart / 8 +
# max HP byte) | 1) + 1`` plus 10 in a dungeon
# (UltimaSpellCombat.c:1221-1226; the C64's BCD location bonus, $85B0,
# combat/resolver.py).
_DUNGEON_MONSTERS = ("orc", "skeleton", "giant", "daemon", "pincher", "dragon", "balron")
# The gate: a front member takes about 8 hits in a worst fight (eight
# monsters, ~6 rounds, a third of the swings landing on exotic armour, two
# or three of them next to it), and the walk from one heal fountain to the
# next on the deep levels has about 3 fights (7% a step at z 7). It must
# hold 3 x 8 average hits of the hardest monster there and still stand
# above the 50 HP flee line.
DEEP_GATE_HITS = 24
DEEP_GATE_FLOOR = 50
DEEP_GATE_MIN_LEVEL = 5


def dungeon_hit_ceiling(z: int, max_hp: int) -> int:
    """The random part's ceiling of the hardest monster's hit at level z."""
    from py_exodus.combat.resolver import LW_MONHPSTART, LW_TILE_INDEX, max_hp_byte

    hardest = _DUNGEON_MONSTERS[min(z + 2, 6)]
    return (LW_MONHPSTART[LW_TILE_INDEX[hardest] & 0x0F] // 8 + max_hp_byte(max_hp)) | 1


def dungeon_avg_hit(z: int, max_hp: int) -> int:
    """Average hit of the hardest monster at level z on a member with
    ``max_hp``: rand(ceiling) + 1 averages (ceiling + 1) / 2 (the ceiling
    is odd), plus the dungeon bonus (10)."""
    from py_exodus.combat.resolver import DUNGEON_HIT_BONUS

    return (dungeon_hit_ceiling(z, max_hp) + 1) // 2 + DUNGEON_HIT_BONUS


def deep_mark_min_level(z: int) -> int:
    """The lowest level (at least 5) whose max HP (level * 100 + 50) holds
    DEEP_GATE_HITS average hits at level z plus the flee line. z 7: 9."""
    for level in range(DEEP_GATE_MIN_LEVEL, 26):
        max_hp = level * 100 + 50
        if max_hp >= DEEP_GATE_HITS * dungeon_avg_hit(z, max_hp) + DEEP_GATE_FLOOR:
            return level
    return 25


def deep_mark_ready(party: Party, z: int) -> bool:
    """Every living member is at least deep_mark_min_level(z), with the
    max HP that level gives."""
    level = deep_mark_min_level(z)
    return all(
        m.level >= level and m.max_hp >= level * 100 + 50
        for m in party.members if not m.is_dead()
    )


def next_mark_dungeon(party: Party) -> int | None:
    """User ruling 2026-11-25: after Kings, the Fires of Hell (17) for Fire
    and Force together, then Snake (19): the first dungeon that still gives
    a mark some living member lacks. None when every living member has
    them all."""
    for dungeon in (MARK_DUNGEON[1], MARK_DUNGEON[2]):
        if any(
            not every_living_has_mark(party, i)
            for i, d in MARK_DUNGEON.items() if d == dungeon and i != 0
        ):
            return dungeon
    return None


def next_mark_level(party: Party) -> int | None:
    """The level (z) of the marks the next mark dungeon gives."""
    dungeon = next_mark_dungeon(party)
    if dungeon is None:
        return None
    return max(MARK_LEVEL[i] for i, d in MARK_DUNGEON.items() if d == dungeon and i != 0)


# Turn-back thresholds (autoplay round 1, item 5). Going down to level z
# needs every living member to hold DESCEND_HITS maximum hits of the
# hardest monster there (ceiling + 1 + 16): about one worst fight's share
# on a front member at the top of the damage roll, and the flee line
# (50 HP) still under it. Capped at two thirds of max HP, under the 70%
# at which the surface rests indoors, so a party that rested (to 85%)
# always may go down and the surface and the dungeon never disagree.
# Staying on a level needs half the bar of going down to it (the band
# between is the hysteresis: a member in it goes on, but no deeper).
DESCEND_HITS = 6
DUNGEON_STAY_DIVISOR = 2
# Once turning back, the party only goes deeper again with this much more
# than the target level's bar (1/20 of max HP): a few HP of natural
# healing can't flip it back and forth on a ladder.
RESUME_MARGIN_DIVISOR = 20
# A cleric-book healer going down keeps two Sanctus (10 MP each, the only
# combat heal, A-06) for the fight that can start on the first step. MP
# comes back off the surface (every 4th turn), so short of it the party
# waits on the ladder (no encounter roll on a ladder, UltimaDngn.c:196),
# while every living member has this much food.
DESCEND_MP = 20
LADDER_WAIT_FOOD = 30
_COMBAT_HEALERS = (Profession.CLERIC, Profession.PALADIN, Profession.ILLUSIONIST,
                   Profession.DRUID, Profession.RANGER)


def dungeon_hp_need(member, z: int) -> int:
    """HP a member needs to go down to level z (0-based)."""
    max_hit = dungeon_hit_ceiling(z, member.max_hp) + 1 + 16
    return min(member.max_hp * 2 // 3, DESCEND_HITS * max_hit)


def dungeon_hp_stay(member, z: int) -> int:
    """HP a member needs to stay on level z."""
    return dungeon_hp_need(member, z) // DUNGEON_STAY_DIVISOR


def dungeon_turn_back(party: Party, z: int, target_z: int) -> bool:
    """Turn back (go up, to a heal or out): a living member is under the bar
    for staying on level z, or for the next level down on the way to
    ``target_z``."""
    for m in party.members:
        if m.is_dead():
            continue
        if m.hp < dungeon_hp_stay(m, z):
            return True
        if z < target_z and m.hp < dungeon_hp_need(m, z + 1):
            return True
    return False


def dungeon_may_resume(party: Party, target_z: int) -> bool:
    """After turning back: every living member holds the target level's bar
    plus the margin (or full HP)."""
    return all(
        m.hp >= min(m.max_hp, dungeon_hp_need(m, target_z) + m.max_hp // RESUME_MARGIN_DIVISOR)
        for m in party.members if not m.is_dead()
    )


def descend_mp_short(party: Party, policy=None) -> bool:
    """The best cleric-book healer (pool 10+) has under min(pool, 20) MP and
    the food allows a wait on the ladder."""
    living = [m for m in party.members if not m.is_dead()]
    healers = _pol(policy).combat_healers(party)
    if not healers:
        return False
    if any(m.food < LADDER_WAIT_FOOD for m in living):
        return False
    return not any(m.mp >= min(m.max_mp, DESCEND_MP) for m in healers)


def mark_reachable(party: Party, mark_idx: int, policy=None) -> bool:
    """Some living member lacks the mark and can be made safe for the rod:
    now, by a heal or a wait on the rod, or by the heal fountain near it
    (not while anyone is under 10 rations: that walk leaves at 0 food)."""
    plan = rod_plan(party, mark_idx, policy=policy)
    if plan is None:
        return False
    if plan[0] != "off":
        return True
    return all(m.food >= 10 for m in party.members if not m.is_dead())


def every_living_has_mark(party: Party, mark_idx: int) -> bool:
    """A mark goal is done only when every living member has the mark."""
    return all(m.marks[mark_idx] > 0 for m in party.members if not m.is_dead())


# Ambrosia (autoplay round 1, item 7). LairWare SpawnMonster returns when
# Party[3] != 0, so Ambrosia spawns nothing: it loads the same monster
# table at the same tiles on every visit (OverworldScreen.
# _load_ambrosia_monsters; tests pin this copy against the map), all
# hunting. A pirate fought from land comes as a thief.
AMBROSIA_MONSTERS: tuple[tuple[str, int, int], ...] = (
    ("dragon", 31, 6), ("dragon", 32, 6), ("pincher", 45, 11), ("jester", 46, 9),
    ("daemon", 6, 61), ("pirate", 43, 60), ("pirate", 35, 10), ("horse", 12, 27),
    ("horse", 12, 28), ("pirate", 18, 56), ("pincher", 38, 58), ("daemon", 5, 37),
    ("skeleton", 5, 44), ("skeleton", 9, 44), ("balron", 10, 10), ("balron", 51, 35),
)
AMBROSIA_ARRIVAL = (32, 54)
AMBROSIA_EXIT = (32, 58)
# Card sites and shrines share the four tiles (controller._AMBROSIA_CARD_
# SITES, _SHRINE_SITES): card index / shrine stat -> tile.
AMBROSIA_CARD_TILES = {0: (55, 27), 1: (45, 52), 2: (6, 6), 3: (4, 36)}
AMBROSIA_SHRINE_TILES = {"wisdom": (55, 27), "intelligence": (6, 6),
                         "strength": (4, 36), "dexterity": (45, 52)}
# A hunter this close to the route meets the party: the same 8 tiles the
# surface counts as chasing (controller._CHASE_RADIUS). A hunter closes one
# tile a turn and the party lingers at each site (joining gold, entering,
# offering, searching), so one within 8 of a leg or a site gets there.
AMBROSIA_REACH = 8
# The front member's share of one fight (as the deep-mark gate, item 3):
# 8 average hits of the hardest monster met, plus the 50 HP flee line.
AMBROSIA_HITS = 8
# Ambrosia's location bonus on every monster hit (resolver.
# monster_damage_bonus: Party[3] 255 -> $30, BCD 30).
AMBROSIA_HIT_BONUS = 30


def _segment_distance(p, a, b) -> int:
    """Chebyshev distance from p to the straight segment a-b (sampled per
    tile; the walk bends round walls, the reach covers that)."""
    steps = max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1)
    best = 10_000
    for k in range(steps + 1):
        x = a[0] + (b[0] - a[0]) * k // steps
        y = a[1] + (b[1] - a[1]) * k // steps
        best = min(best, max(abs(p[0] - x), abs(p[1] - y)))
    return best


def ambrosia_route(party: Party, policy=None) -> list[tuple[int, int]]:
    """The trip's waypoints: arrival, each card site a living member still
    lacks and each shrine a return-trip SHRINE_PLAN step needs (nearest
    next), then the exit."""
    pol = _pol(policy)
    living = [m for m in party.members if not m.is_dead()]
    sites = {
        tile for idx, tile in AMBROSIA_CARD_TILES.items()
        if not any(m.cards[idx] > 0 for m in living)
    }
    for i, stat, _cap_attr, goal in pol.shrine_plan(party)[: pol.return_trip_steps(party)]:
        if getattr(party.members[i], stat, 0) < goal:
            sites.add(AMBROSIA_SHRINE_TILES[stat])
    route = [AMBROSIA_ARRIVAL]
    while sites:
        here = route[-1]
        nxt = min(sites, key=lambda t: (abs(t[0] - here[0]) + abs(t[1] - here[1]), t))
        sites.discard(nxt)
        route.append(nxt)
    route.append(AMBROSIA_EXIT)
    return route


def ambrosia_threats(route: list[tuple[int, int]]) -> list[str]:
    """Monster types (pirates as thieves) whose start tile lies within
    AMBROSIA_REACH of the route. A pirate always counts: the way out is a
    pirate's ship, taken in a fight."""
    found = {"thief"}
    legs = list(zip(route, route[1:])) or [(route[0], route[0])]
    for kind, x, y in AMBROSIA_MONSTERS:
        if any(_segment_distance((x, y), a, b) <= AMBROSIA_REACH for a, b in legs):
            found.add("thief" if kind == "pirate" else kind)
    return sorted(found)


def ambrosia_hp_need(kind: str, max_hp: int) -> int:
    """Max HP a member needs against ``kind`` on Ambrosia: AMBROSIA_HITS
    average hits (rand((monhpstart / 8 + max HP byte) | 1) + 1 + 30) plus
    the flee line."""
    from py_exodus.combat.resolver import LW_MONHPSTART, LW_TILE_INDEX, max_hp_byte

    ceiling = (LW_MONHPSTART[LW_TILE_INDEX[kind] & 0x0F] // 8 + max_hp_byte(max_hp)) | 1
    avg = (ceiling + 1) // 2 + AMBROSIA_HIT_BONUS
    return AMBROSIA_HITS * avg + DEEP_GATE_FLOOR


def ambrosia_ready(party: Party, policy=None) -> bool:
    """The weakest living member's max HP holds the hardest fight the
    trip's route meets."""
    threats = ambrosia_threats(ambrosia_route(party, policy=policy))
    return all(
        m.max_hp >= ambrosia_hp_need(kind, m.max_hp)
        for m in party.members if not m.is_dead()
        for kind in threats
    )


def death_gulch_marks_held(party: Party) -> bool:
    """Every living member holds the Marks of Fire, Snake and Force: Death
    Gulch raids are open (controller._wants_death_gulch)."""
    return all(every_living_has_mark(party, i) for i in (1, 2, 3))


def trip_gold_target(party: Party, policy=None) -> int:
    """Gold an Ambrosia trip sets out with. With all cards and Death Gulch
    open to raids, a return trip's (return_trip_gold, up to
    RETURN_TRIP_MAX_GOLD; user 2026-12-01: fewer, bigger trips; at 4,500
    every return trip left at ~4,500, 5-6 small trips a game). Otherwise,
    the cards trip and the trips before or between the marks (item 7, user
    2026-11-25), whose gold comes from slow grinding: ambrosia_trip_gold."""
    living = [m for m in party.members if not m.is_dead()]
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    if has_all_cards and death_gulch_marks_held(party):
        return return_trip_gold(party, policy=policy)
    return ambrosia_trip_gold(party, policy=policy)


def ambrosia_trip_due(party: Party, policy=None) -> bool:
    """Item 7's trip is due: Kings held by all, a reason (a card missing or
    a return-trip SHRINE_PLAN step left), everyone alive, the gold
    (trip_gold_target) and the strength for the route."""
    pol = _pol(policy)
    living = [m for m in party.members if not m.is_dead()]
    if not living or not all(m.marks[0] > 0 for m in party.members):
        return False
    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    if has_all_cards and pol.next_shrine_goal(party, pol.return_trip_steps(party)) is None:
        return False
    if len(living) < len(party.members) or party.gold < trip_gold_target(party, policy=policy):
        return False
    return ambrosia_ready(party, policy=policy)


def _ambrosia_trip_goal(party: Party, living: list, policy=None) -> Goal | None:
    """Item 7 (user 2026-11-25): with Kings, the gold for a full trip
    (ambrosia_trip_gold: the shrine budget plus the food and keys still to
    buy) and a reason (a card missing, or a return-trip shrine-plan step
    left), go to Ambrosia now, before or between the marks, and again on
    every later fill: gold left unspent is eaten by food on long grinds.
    Everyone alive and strong enough for the route's fights."""
    if not ambrosia_trip_due(party, policy=policy):
        return None
    keys = sum(m.keys for m in living)
    if keys < AMBROSIA_CARD_KEYS:
        return Goal.BUY_KEYS
    if any(m.food < AMBROSIA_FOOD_FLOOR for m in living):
        return Goal.BUY_FOOD
    return Goal.SAIL_WHIRLPOOL


def _grind_or_raid_torches(party: Party, cur_map_id: int, policy, raid_strategy: str) -> Goal:
    """Return BUY_TORCHES if dungeon-raid mode needs torches before raiding,
    otherwise GRIND_AND_LEVEL."""
    if raid_strategy == "dungeon":
        from py_exodus.autoplay.dungeon_raid import raid_torch_goal

        if raid_torch_goal(party, cur_map_id, policy=policy):
            return Goal.BUY_TORCHES
    return Goal.GRIND_AND_LEVEL


def goal_for(manager, party: Party, map_id: int | str | None = None) -> Goal:
    """The goal as ``manager``'s autoplay reads it (its raid strategy
    included), for the party panel and the tracer; the defaults when the
    state machine has no autoplay controller."""
    ctrl = getattr(manager, "autoplay_controller", None)
    return evaluate_goal(
        party,
        map_id=map_id,
        policy=getattr(ctrl, "policy", None),
        raid_strategy=getattr(ctrl, "raid_strategy", "death-gulch"),
    )


def evaluate_goal(
    party: Party,
    map_id: int | str | None = None,
    policy=None,
    *,
    raid_strategy: str = "death-gulch",
) -> Goal:
    """Inspect live Party state and return the active progression milestone."""
    if getattr(party, "exodus_defeated", 0) > 0 or getattr(party, "exodus_cards_status", 0) == 0xF:
        return Goal.DONE

    if not party.members or len(party.members) < 4:
        return Goal.SETUP_PARTY

    living = [m for m in party.members if not m.is_dead()]
    if not living:
        return Goal.SETUP_PARTY

    cur_map_id = _normalize_map_id(party, map_id)

    # Goals never depend on the transport mode: the trip layer
    # (autoplay/trip.py) decides walking, sailing, capturing or moongates, so
    # boarding or landing can never flip the goal (the old B/X loops).
    # Town 12 (its only gate is (30, 2)) is on the (33, 3) island: inside it
    # counts as being there, or its goals differ from the gate's and the
    # party walks in and out (batch 8d3aef0 seeds 113 and 119: buying gems at
    # the gate, RESURRECT_DEAD inside, ~28,000 steps until the party wiped).
    at_exotic_island = cur_map_id == 12 or (
        cur_map_id == 0
        and any(abs(party.x - tx) + abs(party.y - ty) <= 4 for tx, ty in ((33, 3), (19, 44)))
    )
    has_exotics = all(
        (m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
        and (m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) > 0)
        for m in party.members
    )
    living_has_exotics = all(
        (m.weapon == WeaponType.EXOTIC or m.weapons.get(WeaponType.EXOTIC, 0) > 0)
        and (m.armor == ArmorType.EXOTIC or m.armors.get(ArmorType.EXOTIC, 0) > 0)
        for m in living
    )

    if (
        cur_map_id not in (13, 15, 16, 17, 18, 19, 20)
        and needs_food(party)
        and not (at_exotic_island and not living_has_exotics and party.food >= 100)
        and party.gold >= 30
        and not saving_to_resurrect(party)
    ):
        return Goal.BUY_FOOD

    if (
        cur_map_id not in (13, 15, 16, 17, 18, 19, 20)
        and not (at_exotic_island and not living_has_exotics and party.food >= 100)
        and any(m.is_disabled() for m in party.members)
    ):
        if any(m.status == Status.POISONED and m.hp <= 25 for m in living) and party.gold >= 100:
            return Goal.CURE_POISON
        needed_cost = min(
            (900 if m.status == Status.ASH else 500)
            for m in party.members
            if m.is_disabled()
        )
        if party.gold >= needed_cost:
            return Goal.RESURRECT_DEAD
        if (
            any(m.status == Status.POISONED for m in living)
            and party.gold >= 100
            and not alcort_coming(party, cur_map_id, policy=policy)
        ):
            return Goal.CURE_POISON
        return Goal.GRIND_AND_LEVEL

    if (
        cur_map_id not in (13, 15, 16, 17, 18, 19, 20)
        and not (at_exotic_island and not living_has_exotics and party.food >= 100)
        and any(m.status == Status.POISONED for m in living)
        and party.gold >= 100
        and not alcort_coming(party, cur_map_id, policy=policy)
    ):
        return Goal.CURE_POISON

    has_all_cards = all(any(m.cards[i] > 0 for m in living) for i in range(4))
    # Every living member needs each mark (autoplay round 1, item 2).
    has_remaining_marks = all(every_living_has_mark(party, i) for i in (1, 2, 3))

    # Live run 2026-11-22: a return trip sailed in with no keys budgeted;
    # the intelligence shrine (6,6) lies behind the locked door (10,6) and
    # the exit whirlpool's basin behind the water door (39,61), so with the
    # last key spent the party was stranded on Ambrosia. Keep one key for
    # the way out: down to it, leave.
    if cur_map_id == 13:
        has_key = any(m.keys > 0 for m in living)
        needs_key_card = any(not any(m.cards[idx] > 0 for m in living) for idx in (0, 2))
        if (
            max(m.level for m in living) < 5
            or not all(m.marks[0] > 0 for m in party.members)
            or any(m.food < AMBROSIA_ABORT_FOOD for m in living)
            or (not has_all_cards and needs_key_card and not has_key)
            or (has_all_cards and not needs_shrine_stats(party, policy=policy))
            or sum(m.keys for m in living) <= AMBROSIA_EXIT_KEYS
        ):
            return Goal.EXIT_AMBROSIA
        return Goal.AMBROSIA_CARDS_SHRINES

    prefer_ranged = not (has_all_cards and has_remaining_marks and has_exotics)
    if (
        cur_map_id != 13
        and not (at_exotic_island and not living_has_exotics)
        and not (has_all_cards and has_remaining_marks and not living_has_exotics)
        and (
            best_shop_upgrade(party) is not None
            or any(
                best_owned_weapon(m, prefer_ranged=prefer_ranged) is not None
                or best_owned_armor(m) is not None
                for m in living
            )
        )
    ):
        return Goal.OUTFIT_BRITAIN

    # One laggard may trail: past level 5 needs the Mark of Kings, so the
    # rest can't gain anything more until it is fetched, and the laggard
    # (usually the Cleric, whose kills are rare) levels in the dungeon.
    # Batch 3bb71ce b1: waiting for all four, 9 of 10 seeds starved at
    # levels 5/5/2/5.
    if sorted(m.level for m in living)[min(1, len(living) - 1)] < 5:
        return Goal.GRIND_AND_LEVEL

    if not all(m.marks[0] > 0 for m in party.members):
        if cur_map_id not in (13, 15, 16, 17, 18, 19, 20):
            # No gems: peering a gem on every dungeon level was a conceit,
            # removed (user 2026-11-23); navigation never needed it.
            if wants_torches(party, TORCHES_KINGS_TRIP, policy=policy):
                return Goal.BUY_TORCHES
        return Goal.GET_MARK_KINGS

    # Living members only: the dead can't dig (or use) them, and a party with
    # dead members and no gold for a healer must not loop at the dig site.
    if not living_has_exotics:
        return Goal.DIG_EXOTICS

    # Ambrosia as soon as the gold is there (item 7), not inside a dungeon
    # (a mark trip is seen through) or Castle Exodus.
    if cur_map_id not in (2, 14, 15, 16, 17, 18, 19, 20):
        keys_goal = _bulk_keys_goal(
            party, living, cur_map_id, has_all_cards, policy=policy, raid_strategy=raid_strategy
        )
        if keys_goal is not None:
            return keys_goal
        trip_goal = _ambrosia_trip_goal(party, living, policy=policy)
        if trip_goal is not None:
            return trip_goal

    if not has_remaining_marks:
        if cur_map_id not in (13, 15, 16, 17, 18, 19, 20):
            if wants_torches(party, TORCHES_DEEP_TRIP, policy=policy):
                return Goal.BUY_TORCHES
            # A member with no food turns a dungeon round at the door (it
            # leaves the moment anyone's food is 0), so too broke to buy
            # food it grinds for the gold instead of walking in and out
            # (batch cab7a2a seeds 170, 172: ~75,000 steps each at dungeon
            # 17's door).
            if any(m.food <= 0 for m in living):
                return Goal.GRIND_AND_LEVEL
        # Loop guard (item 2): if no member who still lacks a mark can be
        # made safe for its rod, walking in only walks out again; earn
        # food and gold instead.
        if not any(mark_reachable(party, i, policy=policy) for i in (1, 2, 3)):
            return Goal.GRIND_AND_LEVEL
        # Item 3: the deep marks wait until the weakest living member is
        # strong enough for the level they are on (z 7: level 9).
        if not deep_mark_ready(party, next_mark_level(party)):
            return _grind_or_raid_torches(party, cur_map_id, policy, raid_strategy)
        return Goal.GET_REMAINING_MARKS

    if not has_all_cards:
        if cur_map_id == 13:
            return Goal.AMBROSIA_CARDS_SHRINES
        if sum(m.keys for m in living) < 4 and party.gold >= 50:
            return Goal.BUY_KEYS
        needed_keys = sum(
            1 for idx in (0, 2) if not any(m.cards[idx] > 0 for m in living)
        )
        if len(living) < len(party.members) or party.gold < ambrosia_trip_gold(party, needed_keys, policy=policy):
            return _grind_or_raid_torches(party, cur_map_id, policy, raid_strategy)
        if sum(m.keys for m in living) < AMBROSIA_CARD_KEYS:
            if party.gold >= 50:
                return Goal.BUY_KEYS
            return Goal.GRIND_AND_LEVEL
        if any(m.food < AMBROSIA_FOOD_FLOOR for m in living):
            if party.gold >= 100:
                return Goal.BUY_FOOD
            return Goal.GRIND_AND_LEVEL  # earn it; never sail in hungry
        return Goal.SAIL_WHIRLPOOL

    if cur_map_id == 13:
        if needs_shrine_stats(party, policy=policy):
            return Goal.AMBROSIA_CARDS_SHRINES
        return Goal.EXIT_AMBROSIA

    # Return trips for stats (user ruling 2026-11-22): with the gold for the
    # rest of the plan (one trip's worth at most), sail back to Ambrosia.
    trip_gold = return_trip_gold(party, policy=policy)
    if (
        cur_map_id != 2  # Castle Exodus: once inside, see it through
        and trip_gold
        and len(living) == len(party.members)
        and party.gold >= trip_gold
    ):
        if sum(m.keys for m in living) < AMBROSIA_RETURN_KEYS:
            return Goal.BUY_KEYS
        if any(m.food < AMBROSIA_FOOD_FLOOR for m in living):
            return Goal.BUY_FOOD
        return Goal.SAIL_WHIRLPOOL

    # Keys for Death Gulch, whose raids pay for the return trips: also
    # while still levelling (user live trace 2026-11-23, trace_20261123-
    # 060407: 3 keys from step 38,000 to 82,000, so no raid until all four
    # reached level 25 and the branch below bought the fourth).
    if raid_strategy != "dungeon" and cur_map_id != 2 and return_trip_cost(party, policy=policy) > 0:
        keys_goal = _death_gulch_keys_goal(party, living, cur_map_id, policy=policy)
        if keys_goal is not None:
            return keys_goal

    if cur_map_id != 2 and min(m.level for m in living) < 25:
        return _grind_or_raid_torches(party, cur_map_id, policy, raid_strategy)

    # No castle until the stat plan's return trips are bought (user ruling
    # 2026-11-22): under LairWare damage a level-25 party with STR 39 and
    # 70/75 caster MP lost a member in Castle Exodus. Grinding here raids
    # Death Gulch for the gold, and the return-trip goal above sails.
    if cur_map_id != 2 and return_trip_cost(party, policy=policy) > 0:
        # The gold comes from Death Gulch, whose keys are bought above (user
        # live trace 2026-11-22, trace_20261122-151023: all cards and marks,
        # level 25+, 3 keys: no raid after step 53,837, and 5,549 gold went
        # on food until the party was broke).
        return _grind_or_raid_torches(party, cur_map_id, policy, raid_strategy)

    # Set out with the food the whole visit takes (EXODUS_ENTRY_FOOD); never
    # once at the castle (inside it, or in its enclosure past the serpent),
    # where a food run is the moongate out and back.
    in_enclosure = cur_map_id == 2 or (
        cur_map_id == 0 and 7 <= party.x <= 13 and 51 <= party.y <= 56
    )
    if (
        not in_enclosure
        and cur_map_id not in (13, 15, 16, 17, 18, 19, 20)
        and party.gold >= EXODUS_FOOD_RUN_GOLD
        and any(m.food < EXODUS_ENTRY_FOOD for m in living)
    ):
        return Goal.BUY_FOOD

    return Goal.CONQUER_EXODUS
