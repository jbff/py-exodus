# 100 Random Parties on World Seed 0 (`GeneralPolicy`, 2026-12-05)

## Experiment Setup

- **Commit:** `2dd4c05` (`GeneralPolicy` + `_ready_for_exodus` poison fix)
- **World seed:** `0` (fixed across all 100 runs; canonical `Thief / Fighter / Cleric / Wizard` wins seed `0` in `61,669` steps under both `ClassicPolicy` and `GeneralPolicy`)
- **Parties:** 100 constrained random Level 1 parties (`party_seed` `0..99` via `py_exodus.autoplay.party_gen.generate_random_party`: ≥1 Wizard-book caster, ≥1 `ALCORT`-capable member, optimal 50-pt starting stats, best eventual trap-evader in slot 1)
- **Raw data:** `traces/100-parties-seed0/summary.json` (gitignored)

## Headline Results

- **92 WON (92%)**, **7 WIPED**, **1 STEP_CAP@200,000**, **0 CRASHED**
- **Winning steps:** min `55,914` · median `84,472` · mean `85,959` · max `130,666`

## Key Findings

1. **Druid is the single strongest class in the dataset** — **97.5% win rate (39/40)** and **`71,065` median winning steps** (over 10,000 steps faster than every other class). **9 of the top 10 fastest wins** included at least one Druid, and 3 of the top 8 included **two** Druids. Druid's 2 MP/turn regen + `MITTAR` + `ALCORT` + `APPAR UNEM` + `SANCTU` + `REPOND` + `PONTORI` eliminates MP waits and levels evenly.
2. **Zero full casters still won 95.1% (39/41):** Parties with neither a Cleric nor a Wizard won at a higher rate than 2- or 3-full-caster parties (`87.5%` / `75.0%`), though 2-full-caster parties had the fastest median (`71,564` steps) thanks to late-game mass-death spells (`NOXUM`/`UNSPEAKABLE`/`ZXKUQYB`).
3. **Thief is not required to win:**
   - Slot-1 Thief (`disarm 179–228`): **28/29 (96.6%)**, median `86,119`
   - Slot-1 Half-thief (`disarm 115–164`): **49/56 (87.5%)**, median `83,405`
   - Slot-1 No bonus (`disarm 50–99`): **15/15 (100.0%)**, median `85,241`
4. **Barbarian went 20/20 (100% win rate)**, and **Fighter** went **23/24 (95.8%)**, though pure-martial parties ran slower (`~97k` median steps) than Druid/Wizard parties.

## Class Breakdown (parties with ≥ 1 of that class)

| Class | Parties | Win % | Median Steps | Mean Steps |
|---|---:|---:|---:|---:|
| Druid | 40 | 97.5% | 71,065 | 74,355 |
| Ranger | 35 | 94.3% | 81,194 | 85,353 |
| Wizard | 34 | 85.3% | 83,170 | 83,791 |
| Alchemist | 39 | 84.6% | 83,405 | 84,517 |
| Lark | 38 | 94.7% | 84,996 | 84,984 |
| Cleric | 36 | 88.9% | 85,365 | 84,656 |
| Thief | 29 | 96.6% | 86,119 | 87,379 |
| Illusionist | 27 | 88.9% | 89,265 | 93,713 |
| Paladin | 34 | 88.2% | 92,227 | 88,920 |
| Fighter | 24 | 95.8% | 96,927 | 93,928 |
| Barbarian | 20 | 100.0% | 97,100 | 98,126 |

## By Full-Caster Count (`Cleric` + `Wizard`)

| Full Casters | Parties | Wins | Win % | Median Steps |
|---:|---:|---:|---:|---:|
| 0 | 41 | 39 | 95.1% | 85,409 |
| 1 | 39 | 36 | 92.3% | 87,363 |
| 2 | 16 | 14 | 87.5% | 71,564 |
| 3 | 4 | 3 | 75.0% | 73,398 |

## Top 10 Fastest Wins

| Party Seed | Steps | Slot-1 Max Disarm | Composition |
|---:|---:|---:|---|
| p55 | 55,914 | 164 | Fuzzy Ranger, Elf Druid, Human Cleric, Human Wizard |
| p97 | 56,957 | 99 | Elf Druid, Dwarf Wizard, Fuzzy Lark, Dwarf Druid |
| p80 | 57,302 | 228 | Elf Thief, Dwarf Ranger, Bobbit Druid, Fuzzy Druid |
| p99 | 59,172 | 140 | Dwarf Ranger, Dwarf Alchemist, Elf Druid, Bobbit Wizard |
| p50 | 60,131 | 228 | Elf Thief, Fuzzy Paladin, Dwarf Cleric, Dwarf Druid |
| p17 | 60,827 | 164 | Elf Barbarian, Elf Lark, Dwarf Druid, Fuzzy Wizard |
| p09 | 61,168 | 228 | Elf Thief, Bobbit Thief, Dwarf Druid, Dwarf Lark |
| p76 | 62,340 | 140 | Dwarf Alchemist, Dwarf Lark, Dwarf Druid, Elf Druid |
| p45 | 63,248 | 228 | Elf Thief, Dwarf Fighter, Dwarf Cleric, Elf Wizard |
| p43 | 63,455 | 75 | Human Cleric, Dwarf Lark, Dwarf Druid, Bobbit Cleric |

## Non-Wins (7 Wipes + 1 Step Cap)

- **Early wipes (`3k–12k` steps, lv 1–5):** `p01` (`3,305`), `p20` (`6,952`), `p47` (`10,193`), `p48` (`3,235`), `p63` (`3,688`), `p70` (`12,358`).
- **Late wipe:** `p00` (`143,111`, lv `17/18/14/12`, gold `10,699`) — Dwarf Alchemist, Fuzzy Paladin, Fuzzy Fighter, Dwarf Fighter.
- **Step cap:** `p25` (`STEP_CAP@200,000`, lv `25/25/17/13`, gold `13`) — Dwarf Alchemist, Fuzzy Wizard, **Fuzzy Cleric, Fuzzy Cleric** (two 25-STR Fuzzy Clerics struggled to land killing blows to reach L25).
