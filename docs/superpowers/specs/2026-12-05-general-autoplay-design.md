# Generalized Capability-Driven Autoplay Design

**Date:** 2026-12-05
**Status:** Draft (pending review)

## 1. Intent & Why

The current autoplay (`py_exodus/autoplay/`) is tuned around the canonical four-member party (`Elf Thief / Dwarf Fighter / Bobbit Cleric / Fuzzy Wizard`). While combat (`py_exodus/combat/auto_combat.py`) and outfitting (`py_exodus/autoplay/equipment.py`) already work across all 11 professions, ~30 decision points across `planner.py`, `controller.py`, and `threats.py` hardcode specific profession names (`CLERIC`, `DRUID`, `WIZARD`, `THIEF`, etc.).

The goal of this project is to build a **second, capability-driven autoplay policy (`GeneralPolicy`)** alongside the existing one (`ClassicPolicy`) so that:

1. **Standard-party parity:** On the canonical party (`batch.PARTY_SETUP`), `GeneralPolicy` and `ClassicPolicy` behave identically (exact seed-for-seed parity), allowing clean A/B comparisons.
2. **General party competence:** Arbitrary race/class/stat combinations (including random parties) play well because decisions query what each living member can *actually do* (spell reach, `chests.disarm_factor`, weapon/armor caps, stat caps) rather than checking class names.
3. **Experimental tooling:** An optimal starting-stat table for all 11 classes × 5 races and a random party generator script make it easy to stress-test `GeneralPolicy` against diverse parties.

## 2. Scope, Goals, Non-Goals & Anti-Goals

### Goals
- Keep the existing autoplay intact as `ClassicPolicy` (the default) and expose `GeneralPolicy` via a CLI flag in both `py_exodus` (`__main__.py`) and `py_exodus.autoplay.batch`.
- Replace hardcoded profession checks in `GeneralPolicy` with capability queries for:
  - Spell casting (`ALCORT`, `APPAR_UNEM`, `SANCTU`, `SANCTU_MANI`, `SURMANDUM`, `ANJU_SERMANI`, dungeon light `LORUM`/`LUMINAE`), including dual-book (`C`/`W`) prompt prefixes for Druid and Ranger.
  - Chest opening and Death Gulch `G`-raids (ranking by `chests.disarm_factor`).
  - Dynamic shrine planning and trip-1 gold budgeting (cheapest `ALCORT` caster first, best trap-evader DEX to race cap second, then return-trip stats).
  - `REPOND` / `PONTORI` combat tiebreaking in favor of the eligible caster with the lowest XP (below level 25).
- Provide an optimal 50-point starting-stat table for all 11 classes × 5 races and a random party generator script (`scripts/generate_random_party.py`).
- Verify exact standard-party parity between `ClassicPolicy` and `GeneralPolicy`, plus unit and smoke tests for diverse parties.

### Current Scope Assumptions & Non-Goals
- **Assumed for this phase:** Every target party has at least one member who can reach `ALCORT` (35 MP in the Cleric book, given race stat caps) and at least one member who can cast Wizard-book spells. Neither caster is assumed to ever reach higher-tier spells (`SANCTU_MANI`, `SURMANDUM`, `NOXUM`, `UNSPEAKABLE`, etc.).
- **Graceful degradation:** Every capability query returns `None` cleanly when no member qualifies (no `StopIteration` or crashes), laying the groundwork for future zero-caster parties without implementing zero-caster macro strategies (e.g. healer-only dungeon pacing) yet.
- **Not in scope:** Casting Cleric spells via Wizard `FAL DIVI`; rewriting combat AI tactics beyond the `REPOND`/`PONTORI` tiebreaker; modifying game rules or `README.md` beyond documenting the new CLI flag when implemented.

### Anti-Goals
- Changing `ClassicPolicy` behavior on the standard party or breaking any existing autoplay test.
- Duplicating the ~5,650 lines of class-agnostic navigation/UI driving in `controller.py`.
- Committing the user's untracked top-level files (`alternative-roster.json`, `alternative-roster.json.win-moves.txt`).

## 3. Constraints

- Follow `CLAUDE.md`: work on `master`, run the full `pytest` suite to exit code 0 before any push, no `Co-Authored-By` lines in commit messages, never touch `~/.local/share/py-exodus` from tests or batches (`PY_EXODUS_SAVE_DIR` isolation), keep `README.md` in sync when user-facing CLI flags are added.
- Keep detailed documentation and descriptive commits so future agents understand the policy split, parity guarantees, and rationale.

## 4. Approaches Considered

1. **Shared Controller with Pluggable Policy (`ClassicPolicy` vs `GeneralPolicy`) — *Chosen***
   - Route the ~30 class-specific decision points in `planner.py`, `controller.py`, and `threats.py` through an `AutoPlayPolicy` object (defaulting to `ClassicPolicy`). Implement `GeneralPolicy` in a dedicated module `py_exodus/autoplay/general.py`.
   - *Tradeoffs:* Zero duplication of ~5,650 lines of navigation/UI code; all capability logic lives in one testable module; navigation fixes benefit both policies; easy A/B comparison and standard-party parity testing. Requires a small, mechanical refactor of those ~30 sites to delegate to the policy.
2. **Thin Subclass (`GeneralAutoPlayController`) + `general_planner.py`**
   - Extract helper methods out of long `controller.py` methods and override them in a subclass backed by a separate planner module.
   - *Tradeoffs:* Fewer edits to `planner.py`, but splits generalized logic awkwardly across subclass overrides and a parallel planner module.
3. **Frozen Copy (`py_exodus/autoplay_v2/`)**
   - Copy `planner.py`, `controller.py`, and `threats.py` into a new package.
   - *Tradeoffs:* Zero edits to existing files, but duplicates ~7,000 lines of code that immediately drift out of sync.

## 5. Detailed Design

### 5.1 Policy Architecture & CLI Selection

- New module `py_exodus/autoplay/policy.py` defines the `AutoPlayPolicy` protocol/base class and `ClassicPolicy` (wrapping the existing `planner.py` / `controller.py` / `threats.py` behavior unchanged).
- New module `py_exodus/autoplay/general.py` implements `GeneralPolicy(AutoPlayPolicy)`.
- `AutoPlayController.__init__(..., policy: AutoPlayPolicy | None = None)` defaults to `ClassicPolicy()`.
- CLI flags:
  - `py_exodus/__main__.py`: `--autoplay-policy {classic,general}` (default `classic`).
  - `py_exodus/autoplay/batch.py`: `--policy {classic,general}` (default `classic`), plus `--party-file <roster.json>`, `--random-party` (one deterministic random party per seed using an isolated `random.Random` stream so world RNG is unperturbed), and `--party-seed <N>` (one shared random party across all seeds in the batch) *(builder call — supports both stress-testing many parties and measuring one random party's win rate across seeds)*.

### 5.2 Capability-Driven Decisions (`GeneralPolicy`)

#### A. Spell Casting & Dual-Book Prefixes
Instead of hardcoded profession tuples, `GeneralPolicy` queries `spell.can_cast(m.profession)` and `m.mp >= spell.cost`:
- **Caster selection (`find_spell_caster(party, spell, min_mp=None, reserve_mp=0)`):**
  - Filter to living, non-disabled members where `spell.can_cast(m.profession)` and `m.mp >= (min_mp if min_mp is not None else spell.cost) + reserve_mp`.
  - Tiebreaker when multiple members qualify: prefer higher `m.mp` (or for free/cheap utility spells, higher MP regen rate — Druid's 2/turn — then higher `m.mp`, then lower party index for determinism). On the standard party, only one member qualifies for each book, so behavior is identical.
- **Dual-book cast prefix:** Already handled by `get_castable_spell_types(m.profession)` (`"cleric"` + `"wizard"` → Druid and Ranger both require the `C` or `W` book letter before the spell letter). Ensure every out-of-combat spell queue (`ALCORT`, `SANCTU`, `SANCTU_MANI`, `APPAR_UNEM`, `SURMANDUM`, `ANJU_SERMANI`, `LORUM`, `LUMINAE`) uses a shared helper that inserts `C`/`W` whenever `len(get_castable_spell_types(m.profession)) == 2`.
- **Dungeon light:** Try any living `Spell.LORUM` caster (`mp >= 10`) first, then any living `Spell.LUMINAE` caster keeping `min(m.max_mp, DESCEND_MP)` in reserve. Matches Wizard-then-Cleric on the standard party while enabling Druid, Ranger, Alchemist, Lark, Paladin, and Illusionist.
- **Healer / combat-healer checks (`rod_plan`, `dungeon_turn_back`, `needs_heal`):** Use `Spell.SANCTU.can_cast(m.profession) and m.max_mp >= 10` (and `Spell.SANCTU_MANI.can_cast(m.profession) and m.max_mp >= 50` for major healing).

#### B. `ALCORT` Reachability & Gap
A member `m` can reach `ALCORT` (35 MP in the Cleric book) if `Spell.ALCORT.can_cast(m.profession)` and their race stat caps allow `max_mp >= 35`:
- **Cleric** (`max_mp = WIS`): needs `WIS >= 35` (all races qualify; gap = `max(0, 35 - m.wis)`).
- **Paladin / Illusionist** (`max_mp = WIS // 2`): needs `WIS >= 70` (all races except Elf; gap = `max(0, 70 - m.wis)`).
- **Druid** (`max_mp = max(INT, WIS) // 2`): needs `INT >= 70` **or** `WIS >= 70` (all 5 races qualify — including **Elf Druid** via `max_int = 75`!). Gap = minimum shrine points to reach 70 on any eligible stat (`min` over `{stat in (wis, int) | race_cap >= 70}`).
- **Ranger** (`max_mp = min(INT, WIS) // 2`): needs **both** `INT >= 70` and `WIS >= 70` (Human, Bobbit, Fuzzy qualify; gap = `max(0, 70 - m.int) + max(0, 70 - m.wis)`).

`alcort_caster_plan(party)` selects the living member with the **smallest total shrine-point gap** to reach `ALCORT` (0 if someone already has `max_mp >= 35`; tiebreak by lower party index). It returns the exact `(member_idx, stat_attr, cap_attr, target)` step(s) needed (for Ranger, both INT 70 and WIS 70; for Elf Druid, INT 70; for others, WIS 70 or WIS 35).

`party_has_alcort(party)` and `alcort_coming(party, map_id)` check any living member with `Spell.ALCORT.can_cast(m.profession) and m.max_mp >= 35` (keeping Druid's 2 MP/turn rate in `alcort_coming`).

#### C. Chest Opening & Trap Evasion
- **Eventual best trap-evader** (used for shrine planning and slot-1 ordering in the generator): member with the highest `potential_disarm_factor(m) = class_disarm_bonus(m.profession) + m.race.max_dex` (tiebreak: higher current `disarm_factor`, then lower party index), where `class_disarm_bonus` matches `world/chests.disarm_factor` (`+129` Thief, `+65` Barbarian/Ranger/Illusionist/Alchemist, `+0` others).
- **Current chest opener (`_chest_opener(party, raid=False)`):**
  - When `raid=True` and `THIEF_OPENS_RAID_CHESTS`: pick the living, non-disabled member with the highest current `chests.disarm_factor(m)`. Use `G` with them once `party_has_alcort(party)` is true, OR before `ALCORT` only if `chests.disarm_factor(m) >= 228` (i.e. a 99-DEX Thief — preserving standard-party parity while preventing a low-DEX-cap race like Bobbit at DEX 50 from triggering pre-ALCORT `G`-raids *(builder call)*).
  - Otherwise: cast `APPAR_UNEM` using `find_spell_caster(party, Spell.APPAR_UNEM, min_mp=5)`. If a living `APPAR_UNEM` caster exists with `max_mp >= 5` but is waiting on MP, return `None` (wait).
  - Fallback when no `APPAR_UNEM` caster is alive: open with `G` using the living member with the highest `chests.disarm_factor(m)` (tiebreak: prefer higher max HP / non-pure-mage, matching `THIEF > FIGHTER > CLERIC > WIZARD` on the standard party).

#### D. Dynamic Shrine Plan & Trip-1 Gold Budget
For a given `party`, `GeneralPolicy.shrine_plan(party)` generates an ordered list of `(member_idx, stat_attr, cap_attr, target)` steps (with `return_trip_cutoff` marking the end of dedicated return trips):

1. **Trip 1 — `ALCORT` unlock:** Step(s) from `alcort_caster_plan(party)` so the cheapest `ALCORT` caster reaches 35 MP.
2. **Trip 1 — Chest-opener DEX:** Best eventual trap-evader's `dexterity` to their `race.max_dex`.
3. **Full Cleric WIS:** Any `Profession.CLERIC` `wisdom` to `race.max_wis` (99) — full Cleric is the only class that unlocks 50–75 MP prayers (`SANCTU_MANI`, `SURMANDUM`, `ZXKUQYB`, `ANJU_SERMANI`).
4. **Hit accuracy (DEX 40):** `dexterity` to 40 for every living member, ordered: melee-first (`Fighter, Barbarian, Paladin, Ranger`), then DEX-second (`Thief, Lark`), then full Cleric, then full Wizard, then any remaining classes (`Druid, Illusionist, Alchemist`).
5. **Full Wizard AoE thresholds:** Any `Profession.WIZARD` `intelligence` to 50 (`NOXUM`), then to 75 (`UNSPEAKABLE`).
6. **Combat offense (STR/DEX sweet spot):**
   - Melee-first + combat hybrids (`Fighter, Barbarian, Paladin, Ranger`): STR → 66, then DEX → 74.
   - Light-weapon / DEX-second (`Thief, Lark`): STR → 55, then DEX → 60.
   - Caster-hybrids (`Druid, Illusionist, Alchemist`) once `ALCORT` is already online: STR → 55, DEX → 60 (they never reach 50–75 MP spells, so combat stats beat extra MP).
7. **Full Wizard INT cap:** Any `Profession.WIZARD` `intelligence` to `race.max_int` (99).
   - *Return trips stop here* (`return_trip_steps` = index after step 7, dynamically computed so it works identically whether or not a Wizard is in the party!).
8. **Leftover-gold steps:** STR → `race.max_str` for everyone (in party order), then DEX → 74 for non-pure-caster members (Thief, Lark, and combat hybrids) still below 74.

**Standard-party parity check:** On `(Elf Thief, Dwarf Fighter, Bobbit Cleric, Fuzzy Wizard)`, steps 1–8 expand to the **exact same sequence** as `_THIEF_OPENS_PLAN`:
`Cleric WIS 35 → Thief DEX 99 → Cleric WIS 99 → Fighter DEX 40 → Cleric DEX 40 → Wizard DEX 40 → Wizard INT 50 → Wizard INT 75 → Fighter STR 66 → Thief STR 55 → Fighter DEX 74 → Thief DEX 60 → Wizard INT 99 → leftover STR 99 / DEX 74`.

**Trip-1 gold budget (`ambrosia_trip_gold`) & Death Gulch raid cap (`raid_gold_target`):**
- Base `shrine_gold = AMBROSIA_SHRINE_BUDGET` (4,500 gp) when `next_shrine_goal` is not `None`, else 1,500 gp.
- If `THIEF_OPENS_RAID_CHESTS` and `alcort_caster_gap(party)` is `gap > 0`: add `max(0, gap - 10) * 100` to `shrine_gold` (0 extra for a Cleric at WIS 25; `+3,500` gp for a Druid/Paladin/Illusionist at WIS 25; scales cleanly for Ranger too) so trip 1 buys `ALCORT` **and** gives the chest opener the same DEX boost as the standard party.
- **Raid cap alignment *(builder call)*:** Before `has_all_cards`, `raid_gold_target` currently caps Death Gulch raids at `DEATH_GULCH_GOLD_CAP = 9000`, which would stall a Druid/Paladin/Illusionist (~9,200 gp with food/keys) or Ranger (~14,700 gp) below `ambrosia_trip_gold`. Under `GeneralPolicy`, raise the pre-cards raid target to `max(cap, ambrosia_trip_gold(party) + RAID_TRIP_MARGIN)` (matching how `return_trip_gold` already works after `has_all_cards`; no effect on the standard Cleric party whose trip-1 total is ~5,700 gp < 9,000 gp).

#### E. Combat `REPOND` / `PONTORI` Tiebreaker
- In `py_exodus/combat/auto_combat.py`, `_try_pre_attack_spell` checks an optional flag (e.g. `prefer_low_xp_free_spell: bool = False`, set to `True` by `GeneralPolicy`).
- When `True` and `member` is considering `REPOND` or `PONTORI`: if another living, non-disabled party member who can also cast that spell has **strictly lower `exp`** (and `level < 25`), skip casting so the lower-XP caster gets the battle's one-shot `REPOND`/`PONTORI` XP.
- Standard party has only one `REPOND` caster (Wizard) and one `PONTORI` caster (Cleric), so behavior is unchanged.

#### F. Outfitting (`equipment.py`)
- `equipment.py` already maps all 11 professions accurately via `PROFESSION_WEAPONS` and `PROFESSION_ARMORS`. No profession hardcoding blocks general parties (Wizard/Alchemist dagger skip remains appropriate since both cast `MITTAR` and only use Dagger/Exotic).

### 5.3 Optimal Starting Stats (50-Point Budget, 5..25 per Stat)

Every race's lowest stat cap is `25` (`Fuzzy.max_str = 25`), so any allocation with stats in `5..25` summing to `50` is valid for all 5 races. Role-aware starting allocations (matching the canonical party's exact numbers for the 4 standard classes):

| Profession | Default `(STR, DEX, INT, WIS)` | If designated primary `ALCORT` caster | If designated primary trap-evader | Rationale |
|---|---|---|---|---|
| **Thief** | `(15, 25, 5, 5)` | — | `(15, 25, 5, 5)` | Max DEX for traps/hit, 15 STR for damage (canonical). |
| **Fighter** | `(25, 15, 5, 5)` | — | `(15, 25, 5, 5)` | Max STR for damage, 15 DEX for hit (canonical). |
| **Barbarian** | `(25, 15, 5, 5)` | — | `(15, 25, 5, 5)` | Fighter weapons + `+65` trap bonus; max DEX if slot-1 opener. |
| **Cleric** | `(15, 5, 5, 25)` | `(15, 5, 5, 25)` | `(5, 25, 5, 15)` | Max WIS for 25 MP (canonical). |
| **Wizard** | `(15, 5, 25, 5)` | — | `(5, 25, 15, 5)` | Max INT for 25 MP (canonical). |
| **Druid** | `(15, 5, 5, 25)` | `(15, 5, 5, 25)` (or `(15, 5, 25, 5)` for Elf!) | `(5, 25, 5, 15)` | Max WIS (or INT for Elf whose WIS caps at 50) for 12 MP + cheaper ALCORT. |
| **Paladin** | `(25, 15, 5, 5)` | `(15, 5, 5, 25)` | `(15, 25, 5, 5)` | Martial by default; WIS 25 if primary ALCORT caster (saves 2,000 gp on trip 1). |
| **Ranger** | `(20, 20, 5, 5)` | `(5, 5, 20, 20)` | `(15, 25, 5, 5)` | Bow +2 / Plate +2 martial by default; split INT/WIS 20/20 if primary ALCORT caster. |
| **Illusionist** | `(15, 5, 5, 25)` | `(15, 5, 5, 25)` | `(5, 25, 5, 15)` | Mace/Leather + half-thief; WIS 25 for 12 MP / cheaper ALCORT, or DEX 25 if opener. |
| **Alchemist** | `(5, 15, 25, 5)` | — | `(5, 25, 15, 5)` | Dagger/Cloth + half-thief; INT 25 for 12 MP `MITTAR`, or DEX 25 if opener. |
| **Lark** | `(20, 20, 5, 5)` | — | `(15, 25, 5, 5)` | Full Fighter weapons (Bow +4 / Sword +4) with Cloth armor; ranged DEX/STR dominates. |

### 5.4 Random Party Generator (`scripts/generate_random_party.py`)

- Generates a 4-member party of random `(Race, Profession)` pairs (seeded via `--seed` for reproducibility) subject to:
  1. At least 1 Wizard-book caster (`WIZARD`, `DRUID`, `ALCHEMIST`, `RANGER`, `LARK`).
  2. At least 1 member whose `(Race, Profession)` can reach `ALCORT` (35 MP in the Cleric book).
- Selects the primary trap-evader (highest `class_disarm_bonus + race.max_dex`) and places them in **slot 1** (`roster_slot = 1`).
- Selects the cheapest `ALCORT` caster (by race/class gap) and assigns optimal starting stats from Section 5.3. When the **same** member is both the primary `ALCORT` caster and the primary trap-evader, `ALCORT` starting stats take precedence so the party starts with usable casting MP and a smaller Trip-1 gold gap, and their DEX is raised at the shrine on Trip 1 *(builder call)*.
- Supports `--out <path>` (writes a valid `SaveSystem` roster JSON) and `--apply` (replaces `~/.local/share/py-exodus/roster.json` and removes `party.json`), plus importable `generate_random_party(rng)` for tests and `batch.py`.

### 5.5 Verification & Testing

1. **Exact standard-party parity test:** Run `batch.run_seed` with `policy="classic"` vs `policy="general"` on the same seed(s) using `batch.PARTY_SETUP` and assert identical outcome, step count, and decision trace.
2. **Unit tests for `GeneralPolicy`:**
   - All `ALCORT` caster types (Cleric, Druid, **Elf Druid via INT**, Paladin, Illusionist, Ranger).
   - Dual-book `C`/`W` prompt prefixes for Druid and Ranger.
   - Chest-opener selection by `disarm_factor` (Thief, Barbarian, Ranger, Illusionist, Alchemist, and non-thief fallback).
   - Dynamic shrine plan & `return_trip_steps` (with Wizard, without Wizard, with Ranger, with Elf Druid).
   - `REPOND`/`PONTORI` lowest-XP tiebreaker in `auto_combat`.
3. **Random party generator tests:** Verify constraints (valid 50-pt stats, ≥1 Wizard caster, ≥1 ALCORT-capable member, best eventual trap-evader in slot 1) across 100 random seeds.

## 6. Left to the Builder

- Exact method names and signatures on `AutoPlayPolicy` (keep them minimal and cohesive).
- Exact random character naming / sex selection in `scripts/generate_random_party.py`.
- How `prefer_low_xp_free_spell` is threaded from `AutoPlayController` into `CombatScreen` / `auto_combat.decide_action` (e.g., an attribute on `StateMachine` or `CombatArena` defaulting to `False`).
