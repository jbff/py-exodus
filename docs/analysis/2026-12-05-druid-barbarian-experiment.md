# Alternative Party Experiment: Druid + Barbarian (2026-12-05)

*Note for future Claude agents on what was explored, what was tested, and why the targeted `planner.py` change was made.*

## Context: Race/Class Analysis

In the canonical autoplay party (`ELF THIEF`, `DWARF FIGHTER`, `BOBBIT CLERIC`, `FUZZY WIZARD` in `py_exodus/autoplay/batch.py`), the Bobbit Cleric levels noticeably slower than the rest of the party because only killing blows award XP, and Clerics are locked to melee Mace (`dmax=10`) until Exotic with no offensive AoE until 70 WIS (`ZXKUQYB`).

We reviewed the race/class/spell/equipment tables (`py_exodus/constants.py`, `py_exodus/entities/character.py`, `assets/xml/weapons.xml`, `assets/xml/armors.xml`, `py_exodus/world/chests.py`) to find faster-leveling or Thief-replacing alternatives:

1. **Martial caster up to `ALCORT` (35 MP):**
   - **Dwarf Paladin** (`WIS // 2`, caps at 75 WIS = 37 MP, full Fighter weapons up to Bow +4 / Sword +4, Plate armor, 99 STR / 75 DEX). Needs WIS 70 for `ALCORT`. (Autoplay currently wires Paladin for `SANCTU`/`APPAR_UNEM` and `_MELEE_FIRST`, but not WIS shrine buying or `ALCORT`.)
   - **Human Ranger** (`min(INT, WIS) // 2`, caps at 37 MP, Bow +2 / Sword +2, Plate +2, `+65` trap evade, both spell books A–J, but needs *both* 70 INT and 70 WIS for `ALCORT`).
2. **Wizard mass-death spells + `ALCORT`:**
   - Wizard K–P mass-death spells (`NOXUM` 50 .. `UNSPEAKABLE` 75) are Wizard-only (`castable_mask = 0x020`, and all half-casters cap at ≤ 49 MP).
   - Only a **Fuzzy Wizard** (INT 99) can do both under game rules, via `FAL DIVI` (45 MP + 35 MP = 80 MP for `ALCORT`), though autoplay does not currently invoke `FAL_DIVI`.
   - **Druid** (`max(INT, WIS) // 2`, 2 MP/turn regen, both books A–J) levels much more evenly than Cleric via `MITTAR` spam, and is already first-class in autoplay alongside Cleric (`alcort_wisdom_gap`, `alcort_coming`, `party_has_alcort`, `SANCTU`, `APPAR_UNEM`, `ALCORT`).
3. **Half-thief (`DEX + 65` trap evade/steal vs Thief's `DEX + 129`):**
   - **Barbarian, Ranger, Illusionist, Alchemist.** Among these, **Dwarf Barbarian** (or **Elf Barbarian** for 99 DEX) is a drop-in Fighter swap in autoplay (full Fighter weapons up to Bow +4 / Sword +4, `_MELEE_FIRST` shrine order, Leather armor until Exotic).

## Experimental Party & Baseline Result

We generated a fresh Level 1 roster in `~/.local/share/py-exodus/roster.json` swapping **Fighter → Barbarian** and **Cleric → Druid** (keeping the same races, names, sexes, and 50-point starting stats):

1. `KUMPEL` — Elf Thief (`15 / 25 / 5 / 5`)
2. `BUMBLEBEE` — Dwarf **Barbarian** (`25 / 15 / 5 / 5`)
3. `GURL` — Bobbit **Druid** (`15 / 5 / 5 / 25`, max MP 12 → 49 at 99 WIS)
4. `CUBICAIR` — Fuzzy Wizard (`15 / 5 / 25 / 5`)

The user saved this roster as `alternative-roster.json` (with `alternative-roster.json.win-moves.txt`).
**Unmodified autoplay result:** won in **36,326 moves**, with the Druid leveling much more evenly than a Cleric.

## Why the Targeted `planner.py` Change Was Made

On that 36,326-move run, `THIEF_OPENS_RAID_CHESTS` was `True`, which uses `_THIEF_OPENS_PLAN`:
- Previously, `_THIEF_OPENS_PLAN` put only `(_HEALERS, "wisdom", "max_wis", 35)` (Cleric only) before Thief DEX 99, while Druid WIS 70 sat *after* Thief DEX 99 in `_CLERIC_OPENS_PLAN`.
- Consequently, on the first Ambrosia trip (4,500 gp budget), the Druid party spent all 4,500 gp on Thief DEX (`25 → 70`), leaving the Druid at WIS 25 (no `ALCORT`) and the Thief under DEX 99 — so subsequent Death Gulch raids fell back to Druid `APPAR UNEM` instead of Thief-get.
- Even moving Druid WIS 70 first wasn't enough by itself: Druid `ALCORT` costs 45 WIS points (4,500 gp) vs a Cleric's 10 points (1,000 gp), which would leave 0 gp for Thief DEX on trip 1 (and actually stop at WIS 68 because of the 150 gp `SHRINE_RESERVE`).

### The Minimal Change (`py_exodus/autoplay/planner.py`)

1. **`_THIEF_OPENS_PLAN`:** Added `((Profession.DRUID,), "wisdom", "max_wis", 70)` right after Cleric WIS 35 and before Thief DEX 99. No effect on parties without a Druid.
2. **`ambrosia_trip_gold`:** When `THIEF_OPENS_RAID_CHESTS` is enabled, a living Druid is present, and no living Cleric is present, adds `max(0, alcort_wisdom_gap(party) - 10) * 100` to `shrine_gold` (for a L1 Druid at WIS 25, `+3,500` gp → `8,000` gp). That covers Druid WIS `25 → 70` (4,500 gp) plus the exact same 3,500 gp Thief DEX boost a Cleric party gets on trip 1, so every Death Gulch raid afterward uses Thief-get immediately. Once the Druid reaches WIS 70, `alcort_wisdom_gap` is `0` and `ambrosia_trip_gold` returns to `4,500`.

Zero behavior change for the canonical Cleric party.
