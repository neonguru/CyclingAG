---
description: Tuesday post-Sweet Spot trailing 7-day (Wed–Tue) training load, readiness, and progression review
---

1. Read `GEMINI.md` and confirm the latest Tuesday month-to-date `exports/workouts_*.csv`, `exports/metrics_*.csv`, and ride files (`.fit`, `.fit.gz`, `.zip`, or `activity_*.csv`) are present in `exports/` (ignoring future planned rows with blank completed fields).
2. Run `python scripts/analyze_training.py --weekly` (and `python scripts/analyze_training.py` when lap/section detail is needed) to evaluate the trailing 7-day (**Wednesday → Tuesday**) window against prior weeks.
3. Audit **Weekly Training Load & Non-Cycling Stress**:
   - **Cycling TSS:** Compare against the `380–415 TSS/wk` Base 1–2 target, noting total ride hours and whether any Wed/Fri `< 108 bpm` recovery spins drifted into HR Zone 2.
   - **Non-Cycling Load:** Report **Walking TSS** and **Golf TSS** (round count) alongside **Total Weekly TSS** (`Cycling + Walk + Golf`).
   - **Morning Biometric Readiness:** Summarize `metrics_*.csv` averages (`Pulse` / Resting HR and `HRV`) using the 2-tier gate: flag **Yellow** days (single day `RHR 48–50 bpm` or `HRV 38–40 ms`) vs. **Red** days (2+ consecutive days `RHR ≥ 48 bpm`, or `RHR ≥ 51` / `HRV < 38 ms`), correlating them with ride HR drift.
4. Audit **Key Aerobic & Threshold Benchmarks (vs. Prior Weeks)**:
   - **Thu 2.0h & Sat 2.5–3.0h Endurance Z2:** Review active crescendo Efficiency Factor ($EF = NP \div \text{Avg HR}$), $Pw:Hr$ decoupling, `122 bpm` / `98 W` LT1 ceiling compliance (`124–125 bpm` on planned `105 W` finishers), and late-ride `95–105 W` progression (`< 119 bpm` AND `< 3.5%` intra-block drift).
   - **Sun 1.5h Bridge Z2 (`30m @ 85 W → 50m @ 90–95 W → 10m @ 60 W`):** Check whether HR stayed `≤ 117 bpm` or required a `-5 W` step-down/shortening after Saturday endurance + strength.
   - **Tue Sweet Spot Intervals:** Evaluate Reps 4 and 5 (or final two reps) Avg HR and work $EF$ against the **`126–132 bpm` target**, **`< 125 bpm` immediate `+5 W` raise**, and **`> 133–134 bpm` lower** borders, excluding recovery valleys and the final ~10 min cooldown from Z2/recovery flags.
5. Deliver a clear **Next-Week Progression Recommendation**:
   - **Bump (`+5 W` on Sweet Spot / `+3–5 W` or extend `95–105 W` Z2):** When Tue Sweet Spot Reps 4–5 hold `< 125 bpm` with `< 5%` work decoupling (or late-ride Z2 holds `< 119 bpm` with `< 3.5%` intra-block drift), morning RHR/HRV are green/yellow-cleared, and weekly Cycling TSS is absorbed cleanly.
   - **Hold Current Targets:** When Reps 4–5 sit inside `126–132 bpm`, late-ride Z2 sits `119–121 bpm`, or high Golf/Walk load pushed total TSS near fatigue limits.
   - **Step Back / Auto-Regulate (`-5%` wattage or shorten Fri/Sun):** When Tue Reps 4–5 exceed `133–134 bpm`, Z2 sustains `> 122 bpm` (or `> +5%` drift), or Red readiness triggers occur (2+ consecutive days `RHR ≥ 48 bpm`, or `RHR ≥ 51` / `HRV < 38 ms`).
6. **Update Progress Files & Graphs (`progress_weekly.csv`, `progress_dashboard.html`, & `PROGRESS.md`):** Run `python scripts/export_progress.py` to refresh `progress_weekly.csv` and `progress_dashboard.html`, update the narrative row/charts in `PROGRESS.md`, and render an interactive progress chart widget in chat when reviewing multi-week trends.
