# `CyclingAG` — Cycling Training Analysis & Workout Workspace

This workspace pairs your TrainingPeaks/Garmin ride files with Antigravity's local Python scripts and custom prompt workflows to track your Base 1–2 → STP progression (`135 W` FTP / `138 bpm` LTHR).

### Zwift Username

**M.2xTKR** 
: *2 times Total Knee Replacements*

> This is my return to cycling after 20 years of recovery
---

## 1. Folder Structure

```text
CyclingAG/
├── GEMINI.md                     # Persistent athlete rules, zones, weekly plan, & guardrails
├── PROGRESS.md                   # Week-by-week aerobic EF, durability, & Sweet Spot ledger
├── progress_weekly.csv           # Structured weekly metrics time series for graphing/Excel
├── progress_dashboard.html       # Offline 4-panel SVG visual progress dashboard
├── README.md                     # This usage guide
├── exports/                      # Drop ALL completed ride logs & monthly CSVs here
│   ├── workouts_nov_2026.csv     # Monthly TrainingPeaks workout exports (workouts_*.csv)
│   ├── metrics_nov_2026.csv      # Optional TrainingPeaks daily RHR/HRV exports
│   └── *.fit / *.fit.gz / *.csv  # Completed ride files from TrainingPeaks or Garmin Connect
├── zwo/                          # Output folder for custom Zwift (.zwo) workout templates
├── scripts/
│   └── analyze_training.py       # Python script that parses .fit/.fit.gz/.csv & checks zones
├── .agents/workflows/            # (or prompts/) Reusable post-ride & weekly analysis prompts
│   ├── analyze_endurance.md      # Thu 2.0h, Sat 2.5–3.0h, & Sun 1.5h Bridge Z2 rides
│   ├── analyze_z2_recovery.md    # Wed & Fri 60m Recovery spins (< 108 bpm)
│   ├── analyze_sweet_spot.md     # Tue 5×12m / 4×15m / 4×20m Sweet Spot sessions
│   └── weekly_review.md          # Tue post-Sweet Spot trailing 7-day (Wed–Tue) review
```

---

## 2. Post-Ride & Tuesday Weekly Routine

1. **Download the raw ride file from TrainingPeaks:**
   - Open your completed workout card in TrainingPeaks → click the **Files** tab → download the `.fit.gz` (or `.fit`) file.
   - *(Alternative: Export the lap-split `activity_*.csv` or original `.fit` zip from Garmin Connect.)*
2. **Save it into `CyclingAG/exports/`:**
   - Leave `.fit.gz` or `.zip` files compressed—`scripts/analyze_training.py` reads them directly.
   - Keep `zwo/` strictly for planned `.zwo` workout templates you want to upload to TrainingPeaks/Zwift.
3. **Every Tuesday (After Sweet Spot + Strength) — Overwrite Month-to-Date CSVs:**
   - Export your month-to-date TrainingPeaks **Workouts** and **Metrics** CSVs into `exports/`, overwriting the active month's files (`exports/workouts_mmm_yyyy.csv` and `exports/metrics_mmm_yyyy.csv`, e.g. `workouts_dec_2026.csv` and `metrics_dec_2026.csv`), alongside Tuesday's Sweet Spot `.fit.gz`.
   - Future planned rows with blank completed fields are automatically ignored by `scripts/analyze_training.py`.
4. **Run the matching analysis workflow in Antigravity:**
   - Open `CyclingAG` in Antigravity and use the slash command (if saved in `.agents/workflows/`) or reference the file directly:

| Ride / Review Type | Slash Command | Or Natural-Language Prompt |
| :--- | :--- | :--- |
| **Thu 2.0h / Sat 2.5–3.0h / Sun 1.5h Z2** | `/analyze_endurance` | `Use analyze_endurance.md to analyze today's ride.` |
| **Wed / Fri 60m Recovery Spin** | `/analyze_z2_recovery` | `Use analyze_z2_recovery.md to analyze today's ride.` |
| **Tue Sweet Spot Intervals** | `/analyze_sweet_spot` | `Use analyze_sweet_spot.md to analyze today's ride.` |
| **Tue Trailing 7-Day Review (Wed–Tue)** | `/weekly_review` | `Use weekly_review.md to review the trailing 7 days.` |

---

## 3. Monthly & Phase Maintenance

- **End of Each Month / Weekly Tuesday Refresh:** Keep prior completed months' `workouts_*.csv` and `metrics_*.csv` in `exports/` and overwrite only the active month's CSVs each Tuesday. `scripts/analyze_training.py` automatically combines and deduplicates all `workouts_*.csv` and `metrics_*.csv` files (`--weekly` prints the Wed–Tue review directly).
- **When FTP Changes (e.g., bumping to `135 W` or after Jan 20 Threshold Verification):** Tell Antigravity:
  > *"Update my working FTP in `GEMINI.md` and `scripts/analyze_training.py` from 130 W to 135 W and recalculate my power zones."*
- **Creating New Zwift Workouts:** Ask Antigravity to save new `.zwo` XML files into `zwo/`, then import them into your **TrainingPeaks Workout Library** (`⋮` → *Import Workout*) and drag them onto your calendar to sync with Zwift.