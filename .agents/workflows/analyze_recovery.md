---
description: Analyze a 60-min Zone 1 Recovery spin (Wed/Fri)
---

1. Read `GEMINI.md` and locate the newest ride file (`.fit`, `.fit.gz`, `.zip`, or `activity_*.csv`) in `exports/`.
2. Run `python scripts/analyze_training.py` and classify the ride as a **Zone 1 Recovery Spin (Wed/Fri)** (`~52–54% FTP` / `~70 W`, `< 108 bpm`).
3. Evaluate the sections against the recovery guardrails:
   - Check whether active-section Avg HR stayed strictly below **`108 bpm`** and power stayed in Power Zone 1 (`0–74 W`, `<55% FTP`), excluding any final cooldown from `< 108 bpm` recovery flags.
   - Report section-by-section Duration, Avg Power, NP, Avg/Max HR, Cadence, Efficiency Factor ($EF$), and intra-section $Pw:Hr$ decoupling, plus the cooldown HR drop (`entry HR → ending HR`).
   - Confirm whether the ride absorbed fatigue cleanly ahead of Thursday Endurance or Saturday Long Z2.
4. Conclude with a **"Next Similar Workout Optimization"** section:
   - **Historical & Readiness Comparison:** Compare today's metrics (Avg/NP watts, Avg/Max HR, cadence, $EF$, and intra-section $Pw:Hr$ decoupling) against the prior 2–3 similar recovery sessions in `exports/`, factoring in the 2-tier morning Resting HR / HRV gate from `exports/metrics_*.csv` when available.
   - **Single-Variable Prescription:** Recommend whether to hold `~70 W` (`52–54% FTP`) or trim `3–5 W` / shorten to `45 min` if Avg HR exceeded `108 bpm` or morning readiness is Red.
   - **Zwift File Offer:** Whenever a wattage or block-duration tweak is recommended, offer to generate the updated `.zwo` file directly in `zwo/`.
