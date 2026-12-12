---
description: Analyze any progressive/crescendo Zone 2 endurance ride (Thu 2.0h, Sat 2.5–3.0h, or Sun 1.5h Bridge Z2) by workout section
---

1. Read `GEMINI.md` and locate the newest ride file (`.fit`, `.fit.gz`, `.zip`, or `activity_*.csv`) in `exports/`.
2. Run `python scripts/analyze_training.py` (updating the script if needed so it evaluates progressive rides by distinct workout sections/laps rather than splitting the ride in half).
3. Classify the session by duration/day and present a section-by-section breakdown separating the **Active Crescendo Sections** from the **Final Cool Down Section** (`~10 min @ 45% FTP` / `~59–60 W`):
   - **Active Sections Table:** Report Duration, Target/Avg/Normalized Power, Avg/Max HR, Cadence, Efficiency Factor ($EF = NP \div \text{Avg HR}$), and intra-section $Pw:Hr$ decoupling (first half vs. second half of that specific section).
   - **Cool Down Recovery Check:** Exclude the final ~10 min cooldown from the `< 108 bpm` recovery-spin flag; instead report entry HR → ending HR drop over those 10 minutes.
4. Apply the ride-specific guardrails:
   - **If Primary Long Z2 (Thu 2.0h or Sat 2.5–3.0h):**
     - **Zone 2 Ceiling & Step-Down Audit (`122 bpm` / `98 W` LT1 limit):** Flag any active Z2 section where sustained (≥ 5–10 min) HR crossed `122 bpm` (or `124–125 bpm` on a planned `105 W` LT1 finisher), and note if a mid-ride ~5% wattage reduction occurred. Ignore early-ride HR comparisons while in Z1/low Z2 unless sustained HR climbs `> +5%` without plateauing.
     - **Progression Benchmark (`< 119 bpm` & `< 3.5%` drift):** Evaluate heart rate stability during the final `95–105 W` active section. State whether it met the two-part progression trigger (**Avg HR `< 119 bpm`** AND **intra-section `Pw:Hr` decoupling `< 3.5%`**) to bump `+3–5 W` or shift `15–20 min` up from Block 1.
     - **Next-Day Takeaway:** Note recovery/fueling implications for Friday's `< 108 bpm` recovery spin (after Thu) or Sunday's 1.5h Z2 + Strength day (after Sat).
   - **If Sunday 1.5h Bridge Z2 (`30m @ 85 W → 50m @ 90–95 W → 10m @ 60 W`):**
     - **Bridge Ceiling Audit (`> 117–118 bpm` step-down trigger):** Check whether HR stayed `≤ 117 bpm` during the `90–95 W` section, or whether you stepped down `-5 W` / shortened due to post-Saturday fatigue or a Red morning readiness gate (2+ consecutive days `RHR ≥ 48 bpm`, or `RHR ≥ 51` / `HRV < 38 ms`).
     - **Strength & Tuesday Takeaway:** Note glycogen/fueling takeaways ahead of Sunday afternoon strength lifting and Tuesday's Sweet Spot + Strength session.
5. Conclude with a **"Next Similar Workout Optimization"** section:
   - **Historical & Readiness Comparison:** Compare today's section metrics (Avg/NP watts, Avg/Max HR, cadence, $EF$, and intra-section $Pw:Hr$ decoupling) against the prior 2–3 similar endurance sessions in `exports/`, factoring in the 2-tier morning Resting HR / HRV gate from `exports/metrics_*.csv` when available.
   - **Single-Variable Prescription:** Recommend one concrete adjustment for the next similar Endurance ride (Thu/Sat/Sun): either shift `15–20 min` from `85–90 W` into `95–100 W` / add a `20m @ 105 W` LT1 finisher (when late-ride Avg HR `< 119 bpm` & drift `< 3.5%`), hold targets (`119–121 bpm`), or dial back wattage by `5%` / shorten Sun if sustained HR crossed `122 bpm` (`117–118 bpm` on Sun).
   - **Zwift File Offer:** Whenever a wattage or block-duration tweak is recommended, offer to generate the updated `.zwo` file directly in `zwo/`.
