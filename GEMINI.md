# Cycling Training Workspace Rules (`CyclingAG`)

## Athlete Profile & Current Physiology
- **Goal Event:** One-Day STP (Seattle to Portland — 206 miles) on **July 10, 2027**, plus hilly spring group rides in May 2027.
- **Weight:** ~154 lbs (~69.8 kg).
- **Working FTP:** **135 W** (bumped Dec 10, 2026 from 130 W baseline; 35-min Progressive Threshold Verification scheduled **Tuesday, January 20, 2027**).
- **LTHR:** **138 bpm** (Friel 7-zone HR model; calibrated Dec 11, 2026 from Nov 26/28 1-Hz FIT threshold streams).
- **Morning Resting HR Baseline:** **44–47 bpm** (HRV baseline ~44–50 ms).

## Power & Heart Rate Zones (at 135 W FTP / 138 bpm LTHR)
- **Zone 1 (Recovery):** 0–74 W (<55% FTP) | **0–110 bpm** (cap recovery rides <108 bpm)
- **Zone 2 (Aerobic Endurance):** 75–101 W (56–75% FTP) | **111–123 bpm** (conservative LT1 ceiling ~101 W / ≤ 122 bpm)
- **Zone 3 (Tempo):** 102–122 W (76–90% FTP) | **124–128 bpm** (Sweet Spot target: ~120 W)
- **Zone 4 (SubThreshold):** 123–142 W (91–105% FTP) | **129–137 bpm**
- **Zone 5A (SuperThreshold):** 143–163 W | **138–141 bpm**
- **Zone 5B / 5C:** >164 W | **142–146 bpm** / **147+ bpm**

## Weekly Training Structure (Base 1–2: ~380–415 Cycling TSS/wk)
- **Mon:** Off bike / 18-hole golf (cart)
- **Tue:** 80m Sweet Spot (`5×12m` or `4×12m` @ ~88.5–90% FTP) → Strength training
- **Wed:** 60m Recovery spin (`~70 W` / `52% FTP`, HR `<108 bpm`) + Golf
- **Thu:** 2.0h Endurance Plateau (`20m @ 90 W → 50m @ 95 W → 40m @ 100 W → 10m @ 60 W`, HR `≤ 122 bpm` LT1 ceiling) + Golf
- **Fri:** 60m Recovery spin (`~70 W` / `52% FTP`, HR `<108 bpm`) + Golf
- **Sat:** 2.5–3.0h Endurance + Late Durability Finisher (`25m @ 90 W → 65m @ 95 W → 60m @ 100 W → 20m @ 105 W → 10m @ 60 W`, Z2 `≤ 122 bpm`, `105 W` finisher `< 125 bpm`) + optional Strength
- **Sun:** 1.5h Bridge Z2 (`20m @ 85 W → 60m @ 95 W → 10m @ 60 W`, step down `-5 W` if sustained HR `> 117–118 bpm`) + Strength
- **Non-Cycling Load & Priorities:** Daily ~1-hr walks (~7–10 TSS) and 3–4 weekly rounds of 18-hole cart golf (~30–35 TSS each, Mon/Wed/Thu/Fri only—never Tue/Sat/Sun) add ~130–160 TSS/wk on top of cycling. **Cycling always takes priority over strength workouts** (scale back or skip strength before compromising key cycling sessions).

## Auto-Regulation & Progression Guardrails
- **2-Tier Morning Readiness Gate:**
  - **Yellow (1 day `RHR 48–50 bpm` or `HRV 38–40 ms`):** Start as planned and verify 15–20 min in; only dial back `-5%` if *both* morning is yellow *and* 20-min HR is `+4–5 bpm` elevated for watts.
  - **Red (2+ consecutive days `RHR ≥ 48 bpm`, or `RHR ≥ 51 bpm` / `HRV < 38 ms`):** Proactively reduce wattage `-5%` or shorten Fri/Sun rides to `45–60 min`.
- **Mid-Ride Step-Down (`-5%`):** Ignore early-ride HR comparisons while in Z1/low Z2. Only drop `-5%` mid-ride if sustained (≥ 5–10 min avg) HR crosses `122 bpm` during Z2 blocks (`124–125 bpm` on planned `105 W` LT1 finishers), or HR climbs continuously (`> +5%` intra-block drift) without plateauing.
- **Progression Triggers:**
  - **Long Z2 (Thu/Sat):** Two-part gate on final active Z2 block (≥ 20–30 min): Avg HR **`< 119 bpm`** (≥ 3 bpm below `122 bpm` LT1 ceiling) **AND** intra-block `Pw:Hr` decoupling **`< 3.5%`** → bump next week's wattage **`+3–5 W`** or shift `15–20 min` up from Block 1. Steady `119–121 bpm` (`< 4%` drift) = hold & extend duration.
  - **Sweet Spot (Tue `5×12m`):** Target Reps 4–5 Avg HR **`126–132 bpm`**. If Reps 4–5 hold **`< 125 bpm`** (with work decoupling `< 5%`), bump **`+5 W` immediately next Tuesday** (e.g., `120 W`, testing global `135 W` FTP if comfortable). Step down `-5 W` if sustained HR `> 133–134 bpm` or decoupling `> 6–7%`.
- **Post-Ride Optimization Rule:** Every daily post-ride analysis must conclude with a **"Next Similar Workout Optimization"** section that:
  1. Compares today's section metrics (Avg/NP watts, Avg/Max HR, cadence, Efficiency Factor, and intra-section Pw:Hr decoupling) against the prior 2–3 similar sessions in `exports/` (factoring in morning RHR/HRV from `metrics_*.csv` when available).
  2. Prescribes a specific, single-variable adjustment:
     - **Endurance (Thu/Sat/Sun):** Shift `15–20 min` from `85–90 W` into `95–100 W` (or add a `20m @ 105 W` LT1 finisher on Sat) when late-ride Avg HR `< 119 bpm` with `< 3.5%` intra-block decoupling (staying under `122 bpm` LT1 ceiling on Z2 blocks; `≤ 117 bpm` on Sun Bridge), hold targets if `119–121 bpm`, or dial back `5%` / shorten Sun if sustained HR crosses `122 bpm` (`117–118 bpm` on Sun).
     - **Sweet Spot (Tue):** Target Reps 4–5 Avg HR `126–132 bpm`: bump work wattage **`+5 W` immediately** if Reps 4–5 hold `< 125 bpm` (with `< 5%` work decoupling), hold inside `126–132 bpm`, or ease recovery valleys to `72–75 W` / drop `-5 W` if `> 133–134 bpm`—keeping the `5×12m` structure unchanged until the **Tue Jan 20, 2027** Progressive Threshold Verification.
     - **Recovery Spins (Wed/Fri):** Hold `~70 W` (`54% FTP`) or trim `3–5 W` / shorten to `45 min` if Avg HR exceeded `108 bpm`.
  3. Offers to generate the updated `.zwo` file directly in `zwo/` whenever a wattage or block-duration tweak is recommended.

## Data Conventions (`exports/` and `zwo/`)
- `exports/workouts_*.csv` and `exports/metrics_*.csv`: Month-to-date TrainingPeaks exports, overwritten weekly on Tuesdays for the active month. Date is in `WorkoutDay` (`YYYY-MM-DD`) / `Timestamp` (`YYYY-MM-DD HH:MM:SS`). Ignore future planned rows with blank completed fields (`TimeTotalInHours`, `TSS`, `PowerAverage` blank or `0`).
- `exports/metrics_*.csv`: Daily biometric rows (`Type` / `Value`), including morning Resting HR (`Pulse`, bpm), `HRV` (ms), `Sleep Hours`, and `Body Battery`, joined to workouts by date.
- `exports/*.fit`, `*.fit.gz`, `*.zip`, and `exports/activity_*.csv`: Completed ride files (raw FIT streams from TrainingPeaks/Zwift or Garmin Connect lap-split CSVs). `activity_*.csv` files have no date column; join them to `workouts_*.csv` by matching the `Summary` row's `Moving Time`, `Avg Power`, and `Avg HR` against completed `WorkoutDay` bike rows (and sorting `activity_<id>` numerically). Evaluate rides by workout section, separating active crescendo/interval blocks from the final ~10m cooldown.
- `zwo/`: Output directory for custom Zwift / TrainingPeaks `.zwo` XML workout files.

## ZWO Workout File Rules (`zwo/`)
- **No `<textevent>` tags:** Never include `<textevent>` elements; TrainingPeaks imports them as cluttered `!TextEvents:{...}` metadata on workout steps.
- **Steady Cooldowns (no ramps):** Always use `<SteadyState Duration="..." Power="0.444" .../>` (`~60 W`) for cooldowns rather than `<Cooldown>` ramp blocks.
- **Interval Repeats:** Use `<IntervalsT Repeat="..." OnDuration="..." OffDuration="..." OnPower="..." OffPower="..." .../>` for repeating interval sets (e.g., Sweet Spot `5×12m`) rather than flattened `<SteadyState>` blocks.
- **No Cadence XML attributes on steps (prevent TrainingPeaks `undefined rpm` bug):** TrainingPeaks' `.zwo` importer ignores `CadenceHigh`/`CadenceLow` and maps `Cadence="X"` to `minValue` while leaving `maxValue` unset, which always renders `X-undefined rpm`. Omit `Cadence*` attributes from `<SteadyState>` and `<IntervalsT>` tags altogether and mention target cadence in `<description>` instead.
- **Endurance Section Weighting:** Keep low-Z2 opener blocks short (`20–25 min` @ `85–90 W`) so the **`70–74% FTP` (`95–100 W`) sub-LT1 plateau is the longest section** (`60–75%` of total ride time), reserving any `105 W` (`~78% FTP`) tired-leg durability finisher for the final `20–30 min` on Saturday only.
