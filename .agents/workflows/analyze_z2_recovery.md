---
description: Analyze a 60-min Zone 1 Recovery spin (Wed/Fri) or a steady/bridge Zone 2 ride (Sun)
---

1. Read `GEMINI.md` and locate the newest ride file (`.fit`, `.fit.gz`, `.zip`, or `activity_*.csv`) in `exports/`.
2. Run `python scripts/analyze_training.py` and classify the ride as either a **Zone 1 Recovery Spin (Wed/Fri)** (`~54% FTP` / `~70 W`, `< 108 bpm`) or a **Steady/Bridge Zone 2 Ride (Sun)** (`85–90 W` main set + `10m` cooldown).
3. Evaluate the sections against my recovery and bridge guardrails:
   - **If Zone 1 Recovery Spin (Wed/Fri):**
     - Check whether active-section Avg HR stayed strictly below **`108 bpm`** and power stayed in Power Zone 1 (`0–72 W`, or `≤ 81 W` cap), excluding any final `~10m` cooldown from `< 108 bpm` recovery flags.
     - Report section-by-section Avg Power, NP, Avg/Max HR, and Cadence, confirming whether the ride absorbed fatigue cleanly ahead of Thursday Endurance or Saturday Long Z2.
   - **If Sunday Bridge Z2 (`30m @ 85 W → 50m @ 90–95 W → 10m @ 60 W`):**
     - Report each active section's Duration, Avg/NP Watts, Avg/Max HR, Cadence, Efficiency Factor ($EF$), and intra-section $Pw:Hr$ decoupling.
     - Check the **Sunday Bridge guardrail (`≤ 117 bpm` cap / `> 117–118 bpm` step-down trigger)** and note whether power was stepped down `-5 W` or shortened due to a Red morning readiness gate (2+ consecutive days `RHR ≥ 48 bpm`, or `RHR ≥ 51` / `HRV < 38 ms`).
     - Report the 10-minute cooldown HR drop (`entry HR → ending HR`) without flagging it as a recovery-ride violation.
4. Conclude with a **"Next Similar Workout Optimization"** section:
   - **Historical & Readiness Comparison:** Compare today's section metrics (Avg/NP watts, Avg/Max HR, cadence, $EF$, and intra-section $Pw:Hr$ decoupling) against the prior 2–3 similar sessions in `exports/`, factoring in the 2-tier morning Resting HR / HRV gate from `exports/metrics_*.csv` when available.
   - **Single-Variable Prescription:**
     - **For Recovery Spins (Wed/Fri):** Recommend whether to hold `~70 W` (`54% FTP`) or trim `3–5 W` / shorten to `45 min` if Avg HR exceeded `108 bpm`.
     - **For Bridge Z2 (Sun):** Recommend whether to hold `30m @ 85 W → 50m @ 90–95 W`, shift `10–20 min` into `95 W` (staying `≤ 117 bpm`), or dial back `5%` / flip to `50m @ 85 W → 30m @ 90 W`.
   - **Zwift File Offer:** Whenever a wattage or block-duration tweak is recommended, offer to generate the updated `.zwo` file directly in `zwo/`.
     