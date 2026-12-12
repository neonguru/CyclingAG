---
description: Analyze a Tuesday Sweet Spot interval session (5x12m, 4x15m, or 4x20m)
---

1. Read `GEMINI.md` and locate the newest ride file (`.fit`, `.fit.gz`, `.zip`, or `activity_*.csv`) in `exports/`.
2. Run `python scripts/analyze_training.py` and isolate the **Warm-Up**, **Work Intervals**, **Recovery Valleys**, and **Cool Down**.
3. Provide a complete Sweet Spot evaluation:
   - **Work-Interval Table:** For each work rep, show Duration, Avg/Normalized Power (% of working FTP), Avg/Max HR, Cadence, and Efficiency Factor ($EF = NP \div \text{Avg HR}$), plus overall work-rep $Pw:Hr$ decoupling from Rep 1 to the final rep.
   - **Sweet Spot HR Border Check (`< 125 bpm` bump +5 W / `126–132 bpm` target / `> 133–134 bpm` lower):**
     - Check **Reps 4 and 5** (or the final two reps) against the **`126–132 bpm` target window** and **`< 125 bpm` immediate `+5 W` progression trigger** (with work decoupling `< 5%`), confirming HR stayed safely below my **`138 bpm` LTHR** and **`133–134 bpm`** step-down border.
     - Compare Rep 4–5 HR and $EF$ against prior Sweet Spot sessions in `exports/` to confirm whether to bump `+5 W` immediately next Tuesday or hold current wattage.
   - **Recovery Valley & Cooldown Check:** Report how low HR dropped during each `3–5 min` recovery valley (`~72–81 W`) and during the final `10 min` cooldown (`~59–60 W`), excluding cooldown/recovery valleys from Zone 2 ceiling flags.
   - **Strength Stacking Note:** Note glycogen/fatigue implications for Tuesday post-ride strength lifting and Wednesday's `< 108 bpm` recovery spin.
4. Conclude with a **"Next Similar Workout Optimization"** section:
   - **Historical & Readiness Comparison:** Compare today's section metrics (Avg/NP watts, Avg/Max HR, cadence, $EF$, and intra-section / work-rep $Pw:Hr$ decoupling) against the prior 2–3 Sweet Spot sessions in `exports/`, factoring in the 2-tier morning Resting HR / HRV gate from `exports/metrics_*.csv` when available.
   - **Single-Variable Prescription:** Recommend one concrete adjustment for next Tuesday's Sweet Spot while keeping the `5×12m` structure unchanged until the **Tue Jan 20, 2027** Progressive Threshold Verification: bump work wattage **`+5 W` immediately** if Reps 4–5 held `< 125 bpm` (with `< 5%` work decoupling; testing global `135 W` FTP if comfortable), hold inside `126–132 bpm`, or ease recovery valleys to `72–75 W` / drop `-5 W` if sustained HR `> 133–134 bpm`.
   - **Zwift File Offer:** Whenever a wattage or block-duration tweak is recommended, offer to generate the updated `.zwo` file directly in `zwo/`.