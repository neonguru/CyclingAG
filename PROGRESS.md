# `CyclingAG` — Weekly Aerobic & Threshold Progress Log

Tracks week-over-week aerobic efficiency, late-ride durability, and sub-threshold progression across **Wednesday → Tuesday** training windows (aligned with the Tuesday post-Sweet Spot `/weekly_review` routine).

- **Structured Data Source:** [`progress_weekly.csv`](file:///c:/Users/neong/code2/CyclingAG/progress_weekly.csv) (machine-readable weekly time series for graphing & spreadsheets)
- **Standalone Interactive Charts:** [`progress_dashboard.html`](file:///c:/Users/neong/code2/CyclingAG/progress_dashboard.html) (4-panel SVG chart dashboard; regenerate anytime with `python scripts/export_progress.py`)

---

## 0. Visual Progress Trends

```mermaid
xychart-beta
    title "Efficiency Factor Growth (Watts per Heartbeat — Higher is Better)"
    x-axis ["W2 (Nov 4)", "W4 (Nov 18)", "W5 (Nov 25)", "W6 (Dec 2)", "W7 (Dec 9)", "Jan 20 Goal"]
    y-axis "Efficiency Factor (NP / HR)" 0.75 --> 1.05
    line [0.793, 0.824, 0.820, 0.811, 0.848, 0.890]
    line [0.880, 0.906, 0.919, 0.970, 0.945, 1.000]
```
*(Bottom line = Best Z2 Plateau Block `EF` heading toward `0.89`; Top line = Tue Sweet Spot Work `EF` heading toward `1.00`.)*

```mermaid
xychart-beta
    title "Weekly Cycling vs. Total TSS & Morning Resting HR Adaptation"
    x-axis ["W1", "W2", "W3", "W4", "W5", "W6", "W7"]
    y-axis "Weekly TSS" 0 --> 700
    bar [132.0, 350.8, 93.0, 294.0, 309.8, 411.6, 472.5]
    line [157.4, 428.8, 292.3, 505.5, 396.3, 578.7, 661.5]
```
*(Bars = Cycling TSS vs. `380–415` target; Line = Total Cycling + Walk + Golf TSS.)*

---

## 1. Interim Milestone Scoreboard (Base → Spring Build → One-Day STP)

Rather than relying solely on periodic all-out FTP tests, these three indoor metrics measure **watts per heartbeat** (`EF = NP / Avg HR`) and **3-hour fatigue resistance** every week under controlled trainer conditions:

| Benchmark Metric | What It Measures | Baseline (Nov / Early Dec) | Current (Dec 10, 2026) | **Jan 20, 2027 Verification** | **Late Apr 2027 (Pre-May Group Rides)** | **End of June 2027 (Pre-STP Stretch)** |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Active Z2 Plateau `EF`** *(steady `90–115 W` blocks, HR `≤ 122 bpm`)* | Aerobic engine: watts produced per heartbeat below LT1 | `0.80` *(`90 W @ 112 bpm`)* | **`0.84–0.85`** *(`92 W @ 110`, `100 W @ 118`)* | **`≥ 0.88–0.90`** *(`~105 W @ 117–119 bpm`)* | **`≥ 1.00`** *(`~118–120 W @ 118–120 bpm`)* | **`≥ 1.05–1.10`** *(`~125–130 W @ 118–120 bpm`)* |
| **2. Sat Late-Ride Durable Z2** *(Hour 2–3 block w/ HR `< 120 bpm` & drift `< 3.5%`)* | STP 206-mile fatigue resistance & fat oxidation | `90 W` *(2.5h)* | **`95–100 W`** *(moving to 3.0h + `105 W` finisher)* | **`105 W` sustained** *(3.0h, `< 3.5%` drift)* | **`115–120 W` sustained** *(3.5–4.0h, `< 3.5%` drift)* | **`125–130 W` sustained** *(5–6h+ outdoor, `< 3.5%` drift)* |
| **3. Tue Sweet Spot Reps 4–5** *(`5×12m` final 2 reps: Watts, HR, & Work `EF`)* | Sub-threshold muscular endurance & zero-cost FTP proxy | `115 W @ 128.0 bpm` *(Work `EF 0.92`)* | **`115 W @ 120.5 bpm`** *(Work `EF 0.97` → bumped to `120 W`)* | **`125 W @ ≤ 125–128 bpm`** *(Work `EF ≥ 1.00` ≈ `140–145 W` FTP)* | **`135–140 W @ ≤ 128–130 bpm`** *(Work `EF ≥ 1.08` ≈ `155+ W` FTP)* | **`155–160 W @ ≤ 128–132 bpm`** *(Work `EF ≥ 1.20`)* |
| **Working FTP Anchor** | Zone & TrainingPeaks TSS denominator | `130 W` *(1.86 W/kg)* | **`135 W`** *(1.93 W/kg, bumped Dec 10)* | **`140–145 W`** *(2.01–2.08 W/kg)* | **`155–165 W`** *(2.22–2.36 W/kg)* | **`180 W`** *(2.58 W/kg stretch goal)* |

---

## 2. Weekly Progress Ledger (Wednesday → Tuesday Windows)

> **Auto-Update Rule:** Updated every Tuesday during `/weekly_review` using `python scripts/analyze_training.py --weekly` and section-level FIT/CSV summaries.
> - **Z2 Ride `EF`** = overall active Z2 Efficiency Factor across matched endurance rides that week.
> - **Best Z2 Plateau Block** = highest sustained Z2 crescendo/plateau lap (`≥ 20m`) with `NP @ Avg HR (Block EF, Intra-Block Pw:Hr Drift)`.
> - **Tue Sweet Spot R4–5** = final two `12m` work intervals (`Watts @ Avg HR | Work EF | Work Decoupling`).

| Week # | Wed → Tue Window | FTP | Bike Hrs | Bike TSS | Walk + Golf TSS | Total TSS | Avg RHR / HRV | Z2 Ride `EF` | Best Z2 Plateau Block | Tue Sweet Spot (Reps 4–5) | Key Progression & Notes |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :--- | :--- |
| **W1** | `2026-10-28` → `2026-11-03` | 130 W | 3.1h | 132.0 | 25.4 + 0.0 | 157.4 | 52.0 bpm / 38.3 ms | -- | -- *(initial Zwift ramp & setup rides)* | -- | Baseline onboarding week; high initial RHR (`51–53 bpm`). |
| **W2** | `2026-11-04` → `2026-11-10` | 130 W | 8.7h | 350.8 | 58.0 + 20.0 | 428.8 | 49.1 bpm / 42.6 ms | `0.799` | `96 W avg @ 121 bpm` *(2.0h Base Builder)* | -- | First full volume week; RHR dropped from `52` → `46 bpm` by end of week. |
| **W3** | `2026-11-11` → `2026-11-17` | 130 W | 2.0h | 93.0 | 59.3 + 140.0 | 292.3 | 46.4 bpm / 43.9 ms | -- | `89 W avg @ 104 bpm` *(1.0h RoboPacer)* | -- | Light bike / heavy golf week (4 rounds); RHR settled into `46–47 bpm` baseline. |
| **W4** | `2026-11-18` → `2026-11-24` | 130 W | 6.0h | 294.0 | 81.5 + 130.0 | 505.5 | 47.4 bpm / 43.9 ms | `0.824` | `98 W avg @ 119 bpm` *(2.0h Sand & Sequoia)* | `116 W avg @ 128 bpm` *(1.0h SS)* | First structured 500+ total TSS week with 2h Z2 + Sweet Spot. |
| **W5** | `2026-11-25` → `2026-12-01` | 130 W | 6.2h | 309.8 | 26.5 + 60.0 | 396.3 | 46.6 bpm / 45.9 ms | -- | -- *(threshold benchmark week)* | `115 W @ 128.0 bpm` *(EF `0.919`, +5.1% drift)* | Completed 20m & 1h max efforts (calibrated `138 bpm` LTHR) + first `5×12m @ 115 W`. |
| **W6** | `2026-12-02` → `2026-12-08` | 130 W | 9.5h | **411.6** | 57.1 + 110.0 | **578.7** | 46.9 bpm / 45.4 ms | `0.779` | `90 W @ 111–112 bpm` *(EF `0.804–0.811`, -2.0% drift)* | **`115 W @ 120.5 bpm`** *(EF `0.970`, +3.7% drift)* | Hit full `411.6` Bike TSS target; **-7.5 bpm drop** on SS Reps 4–5 triggered `+5 W` bump & **`135 W` working FTP**. |
| **W7** | `2026-12-09` → `2026-12-15` | **135 W** | 10.1h | **472.5** | 69.0 + 120.0 | **661.5** | 45.7 bpm / 44.6 ms | `0.812` | **`100 W @ 118 bpm`** *(20m, EF `0.848`, +2.15% drift)* & Sat 3h `100 W @ 121` / `105 W @ 124` | **`120 W @ 129.0 bpm`** *(EF `0.945`, +2.98% drift)* | First full week at `135 W` FTP; Thu/Sun Z2 passed `<119 bpm`; Sat 3.0h crescendo (`EF 0.807`, `<1.2%` drift); Tue `5×12m @ 120 W` held `126–132 bpm` target (finished `3m @ 125 W`). |

---

## 3. Milestone & Working FTP Change History

- **2026-11-02:** Initial baseline established at **`130 W` working FTP**.
- **2026-11-26 / 2026-11-28:** Maximal 20-min and 60-min Zwift benchmark efforts completed; 1-Hz FIT heart-rate streams used to calibrate Friel **LTHR = `138 bpm`** (`Z2 LT1 ceiling ≤ 122 bpm`).
- **2026-12-10:** Working FTP bumped **`130 W → 135 W`** (`+3.8%`) after `5×12m @ 115 W` Reps 4–5 HR dropped from `128.0 bpm` (Dec 1) to `120.5 bpm` (Dec 8, Work `EF 0.970`, `+3.73%` work decoupling) and 2.0–2.5h `90 W` Z2 blocks stabilized at `111–112 bpm`.
