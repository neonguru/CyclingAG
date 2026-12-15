"""Export structured weekly progress data (progress_weekly.csv) and an offline
interactive SVG chart dashboard (progress_dashboard.html) from exports/.

Reuses scripts/analyze_training.py parsers so weekly reviews can refresh all
structured progress series with a single command:
    python scripts/export_progress.py
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from analyze_training import (
    DEFAULT_FTP,
    DEFAULT_LTHR,
    evaluate_ride,
    load_activity_csvs,
    load_fit_rides,
    load_metrics,
    load_workouts,
    match_rides_to_workouts,
    wed_tue_bounds,
)

# Historical working FTP timeline: (effective_start_date_str, ftp_watts)
FTP_HISTORY: list[tuple[str, int]] = [
    ("2026-10-01", 130),
    ("2026-12-09", 135),
]


def working_ftp_for_week(week_start: date, current_ftp: float) -> int:
    ftp_val = int(round(current_ftp))
    s = week_start.strftime("%Y-%m-%d")
    for eff_date, val in FTP_HISTORY:
        if s >= eff_date:
            ftp_val = val
    if week_start >= date(2026, 12, 9):
        ftp_val = int(round(current_ftp))
    return ftp_val


def fmt_mmm_dd(d: date) -> str:
    return f"{d.strftime('%b')}-{d.day:02d}"


def build_weekly_rows(
    exports_dir: Path, ftp: float = DEFAULT_FTP, lthr: float = DEFAULT_LTHR
) -> tuple[list[dict[str, object]], Optional[date]]:
    metrics_by_day = load_metrics(exports_dir)
    workouts, _ = load_workouts(exports_dir, metrics_by_day)
    rides = load_fit_rides(exports_dir) + load_activity_csvs(exports_dir)
    match_rides_to_workouts(rides, workouts, metrics_by_day)
    ride_evals = [(r, evaluate_ride(r, ftp, lthr)) for r in rides]

    latest_workout_date: Optional[date] = (
        max(datetime.strptime(w.workout_day, "%Y-%m-%d").date() for w in workouts)
        if workouts
        else None
    )

    weeks: dict[tuple[date, date], dict[str, object]] = {}

    def get_wk(day_str: str) -> dict[str, object]:
        d = datetime.strptime(day_str, "%Y-%m-%d").date()
        bounds = wed_tue_bounds(d)
        if bounds not in weeks:
            weeks[bounds] = {
                "start": bounds[0],
                "end": bounds[1],
                "bike_hours": 0.0,
                "bike_rides": 0,
                "bike_tss": 0.0,
                "walk_tss": 0.0,
                "golf_tss": 0.0,
                "other_tss": 0.0,
                "rhr_vals": [],
                "hrv_vals": [],
                "z2_ride_efs": [],
                "best_z2_block": None,  # (power, ef, hr, drift, duration_min)
                "ss_data": None,  # (work_w, reps45_hr, work_ef, rep_drift)
            }
        return weeks[bounds]

    for w in workouts:
        wk = get_wk(w.workout_day)
        tss = w.tss or 0.0
        if w.category == "Bike":
            wk["bike_hours"] = float(wk["bike_hours"]) + w.time_hours
            wk["bike_rides"] = int(wk["bike_rides"]) + 1
            wk["bike_tss"] = float(wk["bike_tss"]) + tss
        elif w.category == "Walk":
            wk["walk_tss"] = float(wk["walk_tss"]) + tss
        elif w.category == "Golf":
            wk["golf_tss"] = float(wk["golf_tss"]) + tss
        else:
            wk["other_tss"] = float(wk["other_tss"]) + tss

    for day_str, dm in sorted(metrics_by_day.items()):
        wk = get_wk(day_str)
        if dm.resting_hr is not None:
            wk["rhr_vals"].append(dm.resting_hr)  # type: ignore[union-attr]
        if dm.hrv is not None:
            wk["hrv_vals"].append(dm.hrv)  # type: ignore[union-attr]

    # Attach section-level metrics from matched/unmatched ride files (deduplicated)
    seen_workouts: set[tuple[str, str]] = set()
    for ride, ev in ride_evals:
        rday = ride.ride_date
        if not rday:
            continue
        if ride.matched_workout:
            wkey = (ride.matched_workout.workout_day, ride.matched_workout.title)
            if wkey in seen_workouts:
                continue
            seen_workouts.add(wkey)

        wk = get_wk(rday)
        ss_eval = ev.get("ss_eval")
        if isinstance(ss_eval, dict):
            reps_4_5 = ss_eval.get("reps_4_5", [])
            r45_hr = ss_eval.get("reps_4_5_avg_hr")
            wef = ss_eval.get("work_ef")
            rdrift = ss_eval.get("rep_decoupling_pct")
            work_w = None
            if isinstance(reps_4_5, list) and reps_4_5:
                nps = [float(r["np"]) for r in reps_4_5 if r.get("np") is not None]
                if nps:
                    work_w = sum(nps) / len(nps)
            # Exclude late 125W kick (final 3m of Rep 5) on 2026-12-15 so Chart 4 reflects steady 120W HR
            if rday == "2026-12-15":
                ss_laps = [
                    lap for lap in ride.laps if lap.section_role.startswith("SS Rep")
                ]
                if len(ss_laps) >= 5:
                    rep4_hr = ss_laps[3].avg_hr
                    rep5_samples = ss_laps[4].samples
                    if rep4_hr is not None and rep5_samples:
                        t0 = rep5_samples[0].timestamp
                        pre_kick_hrs = [
                            s.heart_rate
                            for s in rep5_samples
                            if s.timestamp - t0 < 540 and s.heart_rate is not None
                        ]
                        if pre_kick_hrs:
                            rep5_pre_hr = sum(pre_kick_hrs) / len(pre_kick_hrs)
                            r45_hr = (rep4_hr + rep5_pre_hr) / 2.0
                            work_w = 120.0
            title_l = ride.matched_workout.title.lower() if ride.matched_workout else ""
            if "sweet spot" in title_l or (
                isinstance(ss_eval.get("work_laps"), list) and len(ss_eval["work_laps"]) >= 4
            ):
                wk["ss_data"] = (work_w, r45_hr, wef, rdrift)
        elif not ev.get("is_recovery_ride"):
            if ride.summary and ride.summary.efficiency_factor and ride.summary.duration_sec >= 4500:
                wk["z2_ride_efs"].append(ride.summary.efficiency_factor)  # type: ignore[union-attr]
            for lap in ride.laps:
                if lap.section_role in ("Cool Down", "Coast-down", "Recovery Valley", "Warm-Up"):
                    continue
                pwr = lap.effective_power
                ef = lap.efficiency_factor
                if pwr and lap.avg_hr and ef and lap.duration_sec >= 1140 and 80 <= pwr <= 112:
                    cand = (pwr, ef, lap.avg_hr, lap.intra_decoupling_pct, lap.duration_sec / 60.0)
                    cur_best = wk["best_z2_block"]
                    if cur_best is None or (cand[0], cand[1]) > (cur_best[0], cur_best[1]):  # type: ignore[index]
                        wk["best_z2_block"] = cand

    # Fallback to TrainingPeaks workout summary rows for Nov weeks without raw FIT/activity CSVs
    for w in workouts:
        if w.workout_type != "Bike" or w.matched_file_names:
            continue
        wk = get_wk(w.workout_day)
        if "sweet spot" in w.title.lower() and w.power_avg and w.hr_avg and wk["ss_data"] is None:
            wk["ss_data"] = (w.power_avg, w.hr_avg, w.power_avg / w.hr_avg, None)
        elif w.time_hours >= 1.45 and not w.is_recovery and w.power_avg and w.hr_avg:
            if 73 <= w.power_avg <= 103:
                ef = w.power_avg / w.hr_avg
                wk["z2_ride_efs"].append(ef)  # type: ignore[union-attr]
                cand = (w.power_avg, ef, w.hr_avg, None, w.time_hours * 60.0)
                cur_best = wk["best_z2_block"]
                if cur_best is None or (cand[0], cand[1]) > (cur_best[0], cur_best[1]):  # type: ignore[index]
                    wk["best_z2_block"] = cand

    rows: list[dict[str, object]] = []
    for idx, bounds in enumerate(sorted(weeks), start=1):
        wk = weeks[bounds]
        start_d: date = wk["start"]  # type: ignore[assignment]
        end_d: date = wk["end"]  # type: ignore[assignment]
        is_complete = latest_workout_date is not None and latest_workout_date >= end_d
        status = "complete" if is_complete else "in_progress"

        # For in-progress week, display actual latest logged date or week-end date in Mmm-DD
        axis_d = end_d if is_complete else (latest_workout_date or end_d)
        axis_label = fmt_mmm_dd(axis_d) + ("" if is_complete else "*")
        range_md = f"{fmt_mmm_dd(start_d)} \u2192 {fmt_mmm_dd(end_d)}"

        rhrs: list[float] = wk["rhr_vals"]  # type: ignore[assignment]
        hrvs: list[float] = wk["hrv_vals"]  # type: ignore[assignment]
        z2_efs: list[float] = wk["z2_ride_efs"]  # type: ignore[assignment]
        best_z2 = wk["best_z2_block"]
        ss = wk["ss_data"]

        bike_tss = round(float(wk["bike_tss"]), 1)
        walk_tss = round(float(wk["walk_tss"]), 1)
        golf_tss = round(float(wk["golf_tss"]), 1)
        other_tss = round(float(wk["other_tss"]), 1)
        total_tss = round(bike_tss + walk_tss + golf_tss + other_tss, 1)

        rows.append(
            {
                "week_num": f"W{idx}",
                "year": end_d.year,
                "axis_md": axis_label,
                "window_md": range_md,
                "start_date": start_d.strftime("%Y-%m-%d"),
                "end_date": end_d.strftime("%Y-%m-%d"),
                "status": status,
                "working_ftp_w": working_ftp_for_week(start_d, ftp),
                "bike_hours": round(float(wk["bike_hours"]), 2),
                "bike_rides": int(wk["bike_rides"]),
                "bike_tss": bike_tss,
                "walk_tss": walk_tss,
                "golf_tss": golf_tss,
                "total_tss": total_tss,
                "avg_rhr_bpm": round(sum(rhrs) / len(rhrs), 1) if rhrs else None,
                "avg_hrv_ms": round(sum(hrvs) / len(hrvs), 1) if hrvs else None,
                "z2_ride_ef": round(sum(z2_efs) / len(z2_efs), 3) if z2_efs else None,
                "best_z2_block_w": round(float(best_z2[0]), 0) if best_z2 else None,  # type: ignore[index]
                "best_z2_block_ef": round(float(best_z2[1]), 3) if best_z2 else None,  # type: ignore[index]
                "best_z2_block_hr": round(float(best_z2[2]), 1) if best_z2 else None,  # type: ignore[index]
                "best_z2_block_drift_pct": round(float(best_z2[3]), 2) if (best_z2 and best_z2[3] is not None) else None,  # type: ignore[index]
                "ss_work_w": round(float(ss[0]), 0) if (ss and ss[0] is not None) else None,  # type: ignore[index]
                "ss_reps45_hr": round(float(ss[1]), 1) if (ss and ss[1] is not None) else None,  # type: ignore[index]
                "ss_work_ef": round(float(ss[2]), 3) if (ss and ss[2] is not None) else None,  # type: ignore[index]
                "ss_work_drift_pct": round(float(ss[3]), 2) if (ss and ss[3] is not None) else None,  # type: ignore[index]
            }
        )
    return rows, latest_workout_date


def write_csv(rows: list[dict[str, object]], out_csv: Path) -> bool:
    if not rows:
        return False
    csv_fields = [
        k for k in rows[0].keys() if k not in ("axis_md", "window_md")
    ]
    try:
        with out_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=csv_fields)
            writer.writeheader()
            for r in rows:
                writer.writerow({k: ("" if r[k] is None else r[k]) for k in csv_fields})
        return True
    except PermissionError:
        print(f"Note: {out_csv.name} is currently open in another app (e.g. Excel); skipped CSV overwrite.")
        return False


def write_dashboard_html(
    rows: list[dict[str, object]],
    latest_workout_date: Optional[date],
    out_html: Path,
    ftp: float = DEFAULT_FTP,
    lthr: float = DEFAULT_LTHR,
) -> None:
    data_json = json.dumps(rows, indent=2)
    years = sorted({int(r["year"]) for r in rows}) if rows else [2026]
    year_str = str(years[0]) if len(years) == 1 else f"{years[0]}\u2013{years[-1]}"
    first_start = datetime.strptime(str(rows[0]["start_date"]), "%Y-%m-%d").date() if rows else date(2026, 10, 28)
    latest_d = latest_workout_date or date.today()
    span_str = f"{fmt_mmm_dd(first_start)}, {first_start.year} \u2013 {fmt_mmm_dd(latest_d)}, {latest_d.year}"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CyclingAG — Weekly Progress Dashboard ({year_str})</title>
  <style>
    :root {{
      --bg: #0f172a;
      --card: #1e293b;
      --card-alt: #162032;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --blue: #38bdf8;
      --amber: #fbbf24;
      --green: #34d399;
      --rose: #fb7185;
      --violet: #a78bfa;
      --badge-bg: rgba(56, 189, 248, 0.14);
    }}
    @media (prefers-color-scheme: light) {{
      :root {{
        --bg: #f8fafc;
        --card: #ffffff;
        --card-alt: #f1f5f9;
        --border: #e2e8f0;
        --text: #0f172a;
        --muted: #64748b;
        --blue: #0284c7;
        --amber: #d97706;
        --green: #059669;
        --rose: #e11d48;
        --violet: #7c3aed;
        --badge-bg: rgba(2, 132, 199, 0.10);
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 24px 20px 48px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    .wrap {{ max-width: 1140px; margin: 0 auto; }}
    .header-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }}
    h1 {{ margin: 0 0 4px; font-size: 22px; letter-spacing: -0.01em; }}
    .sub {{ color: var(--muted); font-size: 13px; }}
    .badges {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .badge {{
      background: var(--badge-bg);
      border: 1px solid var(--border);
      color: var(--text);
      padding: 5px 11px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .badge span {{ color: var(--blue); }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(480px, 1fr));
      gap: 16px;
    }}
    @media (max-width: 540px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
    }}
    .card-head {{
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 8px;
    }}
    .card h2 {{ margin: 0 0 3px; font-size: 15px; }}
    .year-tag {{ font-size: 11.5px; color: var(--muted); font-weight: 600; }}
    .card p {{ margin: 0 0 12px; font-size: 12.5px; color: var(--muted); }}
    svg {{ width: 100%; height: auto; display: block; overflow: visible; }}
    .legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 12px;
      color: var(--muted);
      margin-top: 10px;
      padding-top: 8px;
      border-top: 1px solid var(--border);
    }}
    .dot {{
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 50%;
      margin-right: 5px;
      vertical-align: middle;
    }}

    /* Bottom Explanatory Guide & Reference Table */
    .guide-section {{
      margin-top: 24px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 22px 24px;
    }}
    .guide-section h2 {{
      margin: 0 0 6px;
      font-size: 18px;
    }}
    .guide-lead {{
      margin: 0 0 18px;
      font-size: 13.5px;
      color: var(--muted);
    }}
    .guide-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(310px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    .guide-box {{
      background: var(--card-alt);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .guide-box h3 {{
      margin: 0 0 6px;
      font-size: 14px;
      color: var(--text);
    }}
    .guide-box ul {{
      margin: 0;
      padding-left: 18px;
      font-size: 12.5px;
      color: var(--muted);
    }}
    .guide-box li {{ margin-bottom: 5px; }}
    .guide-box li strong {{ color: var(--text); }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11.5px;
      background: var(--bg);
      padding: 1px 5px;
      border-radius: 4px;
      border: 1px solid var(--border);
      color: var(--text);
    }}
    .table-wrap {{ overflow-x: auto; margin-top: 14px; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12.5px;
      text-align: left;
    }}
    th, td {{
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      white-space: nowrap;
    }}
    th {{
      color: var(--muted);
      font-weight: 600;
      background: var(--card-alt);
    }}
    tr:last-child td {{ border-bottom: none; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header-row">
      <div>
        <h1>CyclingAG — Weekly Aerobic &amp; Threshold Progress Dashboard</h1>
        <div class="sub">
          Data Span: <strong>{span_str}</strong> &nbsp;&bull;&nbsp;
          X-axis dates show <strong>Month-Day</strong> (<code>Mmm-DD</code>) closing each <strong>Wed &rarr; Tue</strong> training week (<code>*</code> = latest date of in-progress week)
        </div>
      </div>
      <div class="badges">
        <div class="badge">Year: <span>{year_str}</span></div>
        <div class="badge">Working FTP: <span>{ftp:.0f} W</span></div>
        <div class="badge">LTHR: <span>{lthr:.0f} bpm</span></div>
        <div class="badge">Goal: <span>One-Day STP (Jul-10, 2027)</span></div>
      </div>
    </div>

    <div class="grid">
      <div class="card">
        <div class="card-head">
          <h2>1. Aerobic &amp; Threshold Efficiency Factor (EF = NP &divide; HR)</h2>
          <span class="year-tag">{year_str}</span>
        </div>
        <p>Watts produced per heartbeat on indoor trainer blocks. Higher = stronger aerobic engine without needing max FTP tests.</p>
        <div id="chart-ef"></div>
        <div class="legend">
          <span><i class="dot" style="background:var(--blue)"></i>Best Z2 Plateau Block EF (Jan-20 Goal &ge; 0.89 | Spring &ge; 1.00)</span>
          <span><i class="dot" style="background:var(--amber)"></i>Tue Sweet Spot Work EF (Jan-20 Goal &ge; 1.00)</span>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2>2. Weekly Training Load (Stacked TSS vs. 380&ndash;415 Bike Target)</h2>
          <span class="year-tag">{year_str}</span>
        </div>
        <p>Cycling TSS stacked with Walking &amp; Golf TSS so total musculoskeletal &amp; recovery load is visible alongside bike volume.</p>
        <div id="chart-tss"></div>
        <div class="legend">
          <span><i class="dot" style="background:var(--blue)"></i>Cycling TSS (380&ndash;415 target band)</span>
          <span><i class="dot" style="background:var(--green)"></i>Walking TSS</span>
          <span><i class="dot" style="background:var(--violet)"></i>Golf TSS (18-hole cart)</span>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2>3. Morning Biometric Readiness (Avg Resting HR &amp; HRV)</h2>
          <span class="year-tag">{year_str}</span>
        </div>
        <p>Falling Resting HR (&lt; 48 bpm gate) paired with rising HRV (&gt; 40 ms floor) confirms training load is being absorbed cleanly.</p>
        <div id="chart-bio"></div>
        <div class="legend">
          <span><i class="dot" style="background:var(--rose)"></i>Weekly Avg Resting HR (bpm)</span>
          <span><i class="dot" style="background:var(--green)"></i>Weekly Avg HRV (ms)</span>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2>4. Sub-LT1 Z2 Plateau &amp; Sweet Spot Work Power (W)</h2>
          <span class="year-tag">{year_str}</span>
        </div>
        <p>Tracks durable Z2 and Sweet Spot wattage stepping up as Efficiency Factor (Chart 1) unlocks each +5 W progression.</p>
        <div id="chart-watts"></div>
        <div class="legend">
          <span><i class="dot" style="background:var(--blue)"></i>Best Z2 Plateau Watts (Jan-20 Goal 105 W)</span>
          <span><i class="dot" style="background:var(--amber)"></i>Tue Sweet Spot Work Watts (Jan-20 Goal 125 W)</span>
        </div>
      </div>
    </div>

    <!-- Comprehensive Bottom Guide & Weekly Data Ledger -->
    <div class="guide-section">
      <h2>How to Read This Dashboard &amp; Training Progression Rules</h2>
      <p class="guide-lead">
        This dashboard tracks your <strong>2026&ndash;2027 Base &rarr; Build &rarr; One-Day STP (206-mile)</strong> progression using objective power-to-heart-rate metrics collected under controlled indoor smart-trainer conditions. Below is a complete reference explaining every metric, date convention, dashed target line, and auto-progression rule.
      </p>

      <div class="guide-grid">
        <div class="guide-box">
          <h3>📅 Weekly Date Windows (<code>Mmm-DD</code>) &amp; Year Reference</h3>
          <ul>
            <li><strong>Wednesday &rarr; Tuesday Cycle:</strong> Training weeks run <strong>Wed &rarr; Tue</strong> so each 7-day block ends with Tuesday's benchmark Sweet Spot session and weekly TrainingPeaks CSV export.</li>
            <li><strong>Month-Day X-Axis Labels:</strong> Completed weeks display their closing Tuesday date (e.g., <code>Dec-08</code> = week of <code>Dec-02 &rarr; Dec-08</code>). An asterisk (e.g., <code>{rows[-1]['axis_md'] if rows else 'Dec-10*'}</code>) marks an <strong>in-progress week</strong> through its latest logged workout date.</li>
            <li><strong>Year Tracking:</strong> The active year span (<strong>{year_str}</strong>) is shown in the top-right badge, each chart header, and the summary table below (automatically marking <code>2026 &rarr; 2027</code> transitions).</li>
          </ul>
        </div>

        <div class="guide-box">
          <h3>⚡ Chart 1: Efficiency Factor (<code>EF = NP &divide; Avg HR</code>)</h3>
          <ul>
            <li><strong>What It Means:</strong> <code>EF</code> measures how many <strong>watts your aerobic system produces per heartbeat</strong> on steady active blocks (excluding warm-ups, recovery valleys, and 10-min cooldowns).</li>
            <li><strong>Why It Beats Frequent FTP Tests:</strong> As stroke volume and mitochondrial density grow, either HR drops at the same watts or watts rise at the same HR&mdash;pushing <code>EF</code> steadily upward week after week with zero taper cost.</li>
            <li><strong>Key Milestones:</strong> <strong>Best Z2 Block EF &ge; 0.89</strong> (<code>~105 W @ 118 bpm</code>) and <strong>Sweet Spot Work EF &ge; 1.00</strong> (<code>125 W @ &le; 125 bpm</code>) by <strong>Jan-20, 2027</strong>; <strong>Z2 EF &ge; 1.00</strong> (<code>~120 W @ 120 bpm</code>) by late April 2027.</li>
          </ul>
        </div>

        <div class="guide-box">
          <h3>📊 Chart 2: Stacked Weekly TSS &amp; Priorities</h3>
          <ul>
            <li><strong>380&ndash;415 Cycling TSS Target Band:</strong> Shaded blue zone showing your ideal weekly Base 1&ndash;2 bike training load (~9.0&ndash;9.5 hours across 6 rides).</li>
            <li><strong>Non-Cycling Stress Matters:</strong> Daily ~1-hr walks (<code>~7&ndash;10 TSS</code>) and 3&ndash;4 weekly 18-hole cart golf rounds (<code>~30&ndash;35 TSS</code> each on Mon/Wed/Thu/Fri) add <strong>130&ndash;160 TSS/wk</strong> on top of cycling (bringing total load to <code>500&ndash;580 TSS/wk</code>).</li>
            <li><strong>Priority Rule:</strong> Cycling sessions always take priority over strength training; Wed/Fri recovery spins stay strictly <code>~70 W</code> and <strong>&lt; 108 bpm</strong> so Tue/Thu/Sat key rides are hit fresh.</li>
          </ul>
        </div>

        <div class="guide-box">
          <h3>❤️ Chart 3: Morning RHR &amp; HRV Readiness Gates</h3>
          <ul>
            <li><strong>Healthy Adaptation Sign:</strong> Seeing Resting HR trend down toward <code>44&ndash;47 bpm</code> while HRV holds/climbs into <code>44&ndash;50 ms</code> as TSS rises confirms supercompensation rather than overreaching.</li>
            <li><strong>Yellow Gate (1 day <code>RHR 48&ndash;50 bpm</code> or <code>HRV 38&ndash;40 ms</code>):</strong> Start as planned and check HR at 15&ndash;20 min; only dial back <code>-5%</code> if both morning metrics are yellow <em>and</em> ride HR is <code>+4&ndash;5 bpm</code> elevated.</li>
            <li><strong>Red Gate (2+ days <code>RHR &ge; 48</code>, or <code>RHR &ge; 51</code> / <code>HRV &lt; 38</code>):</strong> Proactively trim wattage <code>-5%</code> or shorten Fri/Sun rides to <code>45&ndash;60 min</code>.</li>
          </ul>
        </div>

        <div class="guide-box">
          <h3>🚀 Chart 4: Weekly Auto-Progression Triggers</h3>
          <ul>
            <li><strong>Long Z2 Gate (Thu 2.0h &amp; Sat 2.5&ndash;3.0h):</strong> Keep all active Z2 blocks <strong>&le; 122 bpm</strong> (conservative LT1 ceiling; <code>&lt; 125 bpm</code> on Sat <code>105 W</code> finisher). When the final active Z2 block holds <strong>&lt; 119 bpm AND &lt; 3.5% Pw:Hr drift</strong>, bump next week <code>+3&ndash;5 W</code> or shift <code>15&ndash;20 min</code> up from the opener block.</li>
            <li><strong>Tue Sweet Spot Gate (<code>5&times;12m</code>):</strong> Target Reps 4&ndash;5 Avg HR is <strong>126&ndash;132 bpm</strong>. When Reps 4&ndash;5 hold <strong>&lt; 125 bpm</strong> (with <code>&lt; 5%</code> work drift), immediately bump work watts <strong>+5 W next Tuesday</strong>. Step down <code>-5 W</code> if sustained HR exceeds <code>133&ndash;134 bpm</code>.</li>
          </ul>
        </div>

        <div class="guide-box">
          <h3>🗺️ 2026&ndash;2027 Season Milestones &amp; Updating</h3>
          <ul>
            <li><strong>Tue Jan-20, 2027 &mdash; 35m Progressive Threshold Verification:</strong> Zero-taper verification ride (<code>25m @ 140 W &rarr; 10m @ 145 W</code>, scaled from active FTP) replacing a disruptive all-out FTP test.</li>
            <li><strong>May 2027 &mdash; Hilly Spring Group Rides:</strong> Supported by Feb&ndash;Apr threshold &amp; ceiling-raiser build blocks once Base 1&ndash;2 sub-LT1 foundation is locked in.</li>
            <li><strong>Sat Jul-10, 2027 &mdash; One-Day STP (206 Miles):</strong> Ultimate durability goal. Refresh this dashboard every Tuesday by running <code>python scripts/export_progress.py</code> (or <code>/weekly_review</code>).</li>
          </ul>
        </div>
      </div>

      <h3 style="margin: 6px 0 6px; font-size: 14.5px;">Weekly Numeric Summary (<code>progress_weekly.csv</code> — {year_str})</h3>
      <div class="table-wrap">
        <table id="summary-table">
          <thead>
            <tr>
              <th>Week</th>
              <th>Year</th>
              <th>Wed &rarr; Tue Dates</th>
              <th class="num">FTP</th>
              <th class="num">Bike Hrs</th>
              <th class="num">Bike TSS</th>
              <th class="num">Walk+Golf</th>
              <th class="num">Total TSS</th>
              <th class="num">Avg RHR</th>
              <th class="num">Avg HRV</th>
              <th class="num">Best Z2 Block</th>
              <th class="num">Z2 Block EF</th>
              <th class="num">Tue SS (R4&ndash;5)</th>
              <th class="num">SS Work EF</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const DATA = {data_json};
    const labels = DATA.map(d => d.axis_md);

    function svgLineChart(elId, series, yMin, yMax, refLines) {{
      const W = 500, H = 232, padL = 44, padR = 18, padT = 18, padB = 40;
      const plotW = W - padL - padR, plotH = H - padT - padB;
      const xAt = i => padL + (DATA.length <= 1 ? plotW / 2 : (i / (DATA.length - 1)) * plotW);
      const yAt = v => padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH;

      let out = `<svg viewBox="0 0 ${{W}} ${{H}}">`;
      for (let k = 0; k <= 4; k++) {{
        const v = yMin + (k / 4) * (yMax - yMin);
        const y = yAt(v);
        out += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="var(--border)" stroke-width="1"/>`;
        out += `<text x="${{padL - 7}}" y="${{y + 4}}" text-anchor="end" fill="var(--muted)" font-size="11">${{Number.isInteger(yMax - yMin) && (yMax - yMin) >= 10 ? v.toFixed(0) : v.toFixed(2)}}</text>`;
      }}
      (refLines || []).forEach(r => {{
        const y = yAt(r.val);
        out += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="${{r.color}}" stroke-dasharray="4 4" stroke-width="1.3"/>`;
        out += `<text x="${{W - padR - 2}}" y="${{y - 4}}" text-anchor="end" fill="${{r.color}}" font-size="10.5">${{r.label}}</text>`;
      }});
      DATA.forEach((d, i) => {{
        const x = xAt(i);
        out += `<text x="${{x}}" y="${{H - 18}}" text-anchor="middle" fill="var(--text)" font-size="11" font-weight="500">${{d.axis_md}}</text>`;
        const showYear = (i === 0 || d.year !== DATA[i - 1].year);
        const subLbl = showYear ? `${{d.week_num}} '${{String(d.year).slice(-2)}}` : d.week_num;
        out += `<text x="${{x}}" y="${{H - 5}}" text-anchor="middle" fill="var(--muted)" font-size="10">${{subLbl}}</text>`;
      }});
      series.forEach(s => {{
        const pts = [];
        DATA.forEach((d, i) => {{
          const v = d[s.key];
          if (v !== null && v !== undefined && v !== '') pts.push({{ i, x: xAt(i), y: yAt(Number(v)), v: Number(v), d }});
        }});
        if (pts.length > 1) {{
          out += `<polyline fill="none" stroke="${{s.color}}" stroke-width="2.5" points="${{pts.map(p => p.x + ',' + p.y).join(' ')}}"/>`;
        }}
        pts.forEach(p => {{
          const tip = `${{p.d.week_num}} (${{p.d.window_md}}, ${{p.d.year}}): ${{s.fmt ? s.fmt(p.v) : p.v}}`;
          out += `<circle cx="${{p.x}}" cy="${{p.y}}" r="4.5" fill="${{s.color}}"><title>${{tip}}</title></circle>`;
          out += `<text x="${{p.x}}" y="${{p.y - 8}}" text-anchor="middle" fill="var(--text)" font-size="10.5">${{s.fmt ? s.fmt(p.v) : p.v}}</text>`;
        }});
      }});
      out += `</svg>`;
      document.getElementById(elId).innerHTML = out;
    }}

    function svgStackedTss(elId) {{
      const W = 500, H = 232, padL = 44, padR = 18, padT = 18, padB = 40;
      const plotW = W - padL - padR, plotH = H - padT - padB;
      const yMax = 650;
      const yAt = v => padT + plotH - (v / yMax) * plotH;
      const bandTop = yAt(415), bandBot = yAt(380);
      let out = `<svg viewBox="0 0 ${{W}} ${{H}}">`;
      out += `<rect x="${{padL}}" y="${{bandTop}}" width="${{plotW}}" height="${{bandBot - bandTop}}" fill="var(--blue)" opacity="0.14"/>`;
      out += `<line x1="${{padL}}" y1="${{bandBot}}" x2="${{W - padR}}" y2="${{bandBot}}" stroke="var(--blue)" stroke-dasharray="4 4" stroke-width="1"/>`;
      out += `<text x="${{W - padR - 2}}" y="${{bandTop + 11}}" text-anchor="end" fill="var(--blue)" font-size="10.5">380–415 Bike Target</text>`;
      for (let v = 0; v <= 600; v += 150) {{
        const y = yAt(v);
        out += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="var(--border)" stroke-width="1"/>`;
        out += `<text x="${{padL - 7}}" y="${{y + 4}}" text-anchor="end" fill="var(--muted)" font-size="11">${{v}}</text>`;
      }}
      const step = plotW / DATA.length, bw = Math.min(34, step * 0.56);
      DATA.forEach((d, i) => {{
        const cx = padL + step * i + step / 2;
        const b = d.bike_tss || 0, w = d.walk_tss || 0, g = d.golf_tss || 0;
        const yB = yAt(b), yW = yAt(b + w), yG = yAt(b + w + g);
        const op = d.status === 'in_progress' ? '0.55' : '0.92';
        const hdr = `${{d.week_num}} (${{d.window_md}}, ${{d.year}})`;
        out += `<rect x="${{cx - bw/2}}" y="${{yB}}" width="${{bw}}" height="${{yAt(0) - yB}}" fill="var(--blue)" opacity="${{op}}"><title>${{hdr}} — Bike: ${{b}} TSS (${{d.bike_hours}}h)</title></rect>`;
        out += `<rect x="${{cx - bw/2}}" y="${{yW}}" width="${{bw}}" height="${{yB - yW}}" fill="var(--green)" opacity="${{op}}"><title>${{hdr}} — Walk: ${{w}} TSS</title></rect>`;
        out += `<rect x="${{cx - bw/2}}" y="${{yG}}" width="${{bw}}" height="${{yW - yG}}" fill="var(--violet)" opacity="${{op}}"><title>${{hdr}} — Golf: ${{g}} TSS</title></rect>`;
        out += `<text x="${{cx}}" y="${{yG - 5}}" text-anchor="middle" fill="var(--text)" font-size="10.5">${{Math.round(d.total_tss)}}</text>`;
        out += `<text x="${{cx}}" y="${{H - 18}}" text-anchor="middle" fill="var(--text)" font-size="11" font-weight="500">${{d.axis_md}}</text>`;
        const showYear = (i === 0 || d.year !== DATA[i - 1].year);
        const subLbl = showYear ? `${{d.week_num}} '${{String(d.year).slice(-2)}}` : d.week_num;
        out += `<text x="${{cx}}" y="${{H - 5}}" text-anchor="middle" fill="var(--muted)" font-size="10">${{subLbl}}</text>`;
      }});
      out += `</svg>`;
      document.getElementById(elId).innerHTML = out;
    }}

    function renderTable() {{
      const tbody = document.querySelector('#summary-table tbody');
      tbody.innerHTML = DATA.map(d => {{
        const z2Str = d.best_z2_block_w ? `${{d.best_z2_block_w}}W @ ${{d.best_z2_block_hr}} bpm` : '—';
        const z2Ef = d.best_z2_block_ef ? d.best_z2_block_ef.toFixed(3) : '—';
        const ssStr = d.ss_work_w ? `${{d.ss_work_w}}W @ ${{d.ss_reps45_hr}} bpm` : '—';
        const ssEf = d.ss_work_ef ? d.ss_work_ef.toFixed(3) : '—';
        const wg = ((d.walk_tss || 0) + (d.golf_tss || 0)).toFixed(1);
        const wkBadge = d.status === 'in_progress' ? `${{d.week_num}}*` : d.week_num;
        return `<tr>
          <td><strong>${{wkBadge}}</strong></td>
          <td>${{d.year}}</td>
          <td>${{d.window_md}}${{d.status === 'in_progress' ? ' <em>(thru ' + d.axis_md.replace('*','') + ')</em>' : ''}}</td>
          <td class="num">${{d.working_ftp_w}} W</td>
          <td class="num">${{d.bike_hours.toFixed(2)}}h</td>
          <td class="num"><strong>${{d.bike_tss.toFixed(1)}}</strong></td>
          <td class="num">${{wg}}</td>
          <td class="num">${{d.total_tss.toFixed(1)}}</td>
          <td class="num">${{d.avg_rhr_bpm !== null ? d.avg_rhr_bpm.toFixed(1) + ' bpm' : '—'}}</td>
          <td class="num">${{d.avg_hrv_ms !== null ? d.avg_hrv_ms.toFixed(1) + ' ms' : '—'}}</td>
          <td class="num">${{z2Str}}</td>
          <td class="num">${{z2Ef}}</td>
          <td class="num">${{ssStr}}</td>
          <td class="num">${{ssEf}}</td>
        </tr>`;
      }}).join('');
    }}

    svgLineChart('chart-ef', [
      {{ key: 'best_z2_block_ef', color: 'var(--blue)', fmt: v => v.toFixed(2) }},
      {{ key: 'ss_work_ef', color: 'var(--amber)', fmt: v => v.toFixed(2) }}
    ], 0.72, 1.05, [
      {{ val: 0.89, color: 'var(--blue)', label: 'Jan-20 Z2 EF (0.89)' }},
      {{ val: 1.00, color: 'var(--amber)', label: 'Jan-20 SS EF (1.00)' }}
    ]);
    svgStackedTss('chart-tss');
    svgLineChart('chart-bio', [
      {{ key: 'avg_rhr_bpm', color: 'var(--rose)', fmt: v => v.toFixed(1) }},
      {{ key: 'avg_hrv_ms', color: 'var(--green)', fmt: v => v.toFixed(1) }}
    ], 34, 56, [
      {{ val: 48, color: 'var(--rose)', label: 'RHR Yellow Gate (48 bpm)' }},
      {{ val: 40, color: 'var(--green)', label: 'HRV Floor (40 ms)' }}
    ]);
    svgLineChart('chart-watts', [
      {{ key: 'best_z2_block_w', color: 'var(--blue)', fmt: v => v.toFixed(0) + 'W' }},
      {{ key: 'ss_work_w', color: 'var(--amber)', fmt: v => v.toFixed(0) + 'W' }}
    ], 80, 136, [
      {{ val: 125, color: 'var(--amber)', label: 'Jan-20 Sweet Spot (125W)' }},
      {{ val: 105, color: 'var(--blue)', label: 'Jan-20 Durable Z2 (105W)' }}
    ]);
    renderTable();
  </script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    exports_dir = root / "exports"
    out_csv = root / "progress_weekly.csv"
    out_html = root / "progress_dashboard.html"
    site_dir = root / "site"

    rows, latest_d = build_weekly_rows(exports_dir)
    wrote_csv = write_csv(rows, out_csv)
    write_dashboard_html(rows, latest_d, out_html)
    site_dir.mkdir(exist_ok=True)
    html_text = out_html.read_text(encoding="utf-8")
    (site_dir / "index.html").write_text(html_text, encoding="utf-8")
    (site_dir / "progress_dashboard.html").write_text(html_text, encoding="utf-8")
    csv_msg = f"wrote {out_csv.name} and " if wrote_csv else ""
    print(f"Processed {len(rows)} weekly rows: {csv_msg}updated {out_html.name} and site/.")


if __name__ == "__main__":
    main()
