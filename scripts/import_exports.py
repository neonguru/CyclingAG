"""Import latest TrainingPeaks/Zwift exports from Downloads into exports/.

Scans ~/Downloads for:
  1. TrainingPeaks Workouts .zip (contains a CSV with "Title" & "WorkoutDay")
     -> extracts to exports/workouts_<mmm>_<yyyy>.csv (month inferred from data)
  2. TrainingPeaks Metrics .zip (contains a CSV with "Timestamp","Type","Value")
     -> extracts to exports/metrics_<mmm>_<yyyy>.csv (month inferred from data)
  3. Recent .fit.gz / .fit ride files not yet in exports/
     -> copies them into exports/

Usage:
    python scripts/import_exports.py
    python scripts/import_exports.py --days 7 --dry-run
"""

from __future__ import annotations

import argparse
import csv
import io
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

MONTH_ABBR = [
    "", "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
]

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXPORTS_DIR = REPO_ROOT / "exports"
DEFAULT_DOWNLOADS_DIR = Path.home() / "Downloads"


def _month_suffix_from_date(date_str: str) -> str | None:
    """Convert 'YYYY-MM-DD...' to '<mmm>_<yyyy>', e.g. 'dec_2026'."""
    try:
        dt = datetime.strptime(date_str.strip()[:10], "%Y-%m-%d")
        return f"{MONTH_ABBR[dt.month]}_{dt.year}"
    except ValueError:
        return None


def _classify_tp_zip(zip_path: Path) -> tuple[str, str, bytes] | None:
    """Return ('workouts'|'metrics', '<mmm>_<yyyy>', csv_bytes) or None."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            for name in csv_names:
                raw = zf.read(name)
                text = raw.decode("utf-8-sig", errors="replace")
                reader = csv.DictReader(io.StringIO(text))
                fields = set(reader.fieldnames or [])

                if {"Title", "WorkoutDay"}.issubset(fields):
                    kind = "workouts"
                    date_col = "WorkoutDay"
                elif {"Timestamp", "Type", "Value"}.issubset(fields):
                    kind = "metrics"
                    date_col = "Timestamp"
                else:
                    continue

                # Infer month from the latest date present in the CSV
                # (handles exports that accidentally include a stray prior-month row).
                months: list[str] = []
                for row in reader:
                    val = (row.get(date_col) or "").strip()
                    if val:
                        # Only trust completed rows for workouts if available,
                        # or any valid date if all are planned/metrics.
                        months.append(val[:10])
                if not months:
                    continue
                # Use the earliest or median/latest? TrainingPeaks month-to-date
                # exports have dates all in the active month; max() is safest
                # unless future planned rows exist—for Workouts, check non-future
                # or most common YYYY-MM.
                ym_counts: dict[str, int] = {}
                for d in months:
                    ym = d[:7]
                    ym_counts[ym] = ym_counts.get(ym, 0) + 1
                dominant_ym = max(ym_counts, key=lambda k: (ym_counts[k], k))
                suffix = _month_suffix_from_date(f"{dominant_ym}-01")
                if suffix:
                    return kind, suffix, raw
    except (zipfile.BadZipFile, OSError):
        return None
    return None


def import_exports(
    downloads_dir: Path,
    exports_dir: Path,
    days: int = 7,
    dry_run: bool = False,
    force: bool = False,
) -> int:
    if not downloads_dir.exists():
        print(f"Downloads folder not found: {downloads_dir}")
        return 1

    exports_dir.mkdir(parents=True, exist_ok=True)
    cutoff = datetime.now().timestamp() - days * 86400

    # 1. Find newest Workouts zip and newest Metrics zip within cutoff
    zips = sorted(
        (p for p in downloads_dir.glob("*.zip") if p.stat().st_mtime >= cutoff),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    latest_tp: dict[str, tuple[Path, str, bytes]] = {}
    for zp in zips:
        if "workouts" in latest_tp and "metrics" in latest_tp:
            break
        res = _classify_tp_zip(zp)
        if res is None:
            continue
        kind, suffix, raw = res
        if kind not in latest_tp:
            latest_tp[kind] = (zp, suffix, raw)

    actions = 0
    for kind in ("workouts", "metrics"):
        if kind not in latest_tp:
            print(f"[skip] No recent {kind} .zip found in {downloads_dir} (last {days}d)")
            continue
        zp, suffix, raw = latest_tp[kind]
        dest = exports_dir / f"{kind}_{suffix}.csv"
        if not force and dest.exists() and dest.stat().st_mtime >= zp.stat().st_mtime:
            print(f"[up-to-date] {dest.name} (already newer than {zp.name})")
            continue
        action_word = "would write" if dry_run else "updated"
        print(f"[{action_word}] {zp.name} -> exports/{dest.name}")
        if not dry_run:
            dest.write_bytes(raw)
        actions += 1

    # 2. Copy recent .fit.gz and .fit files not yet in exports/
    fit_files = sorted(
        (
            p for p in downloads_dir.iterdir()
            if p.is_file()
            and p.stat().st_mtime >= cutoff
            and (p.name.lower().endswith(".fit.gz") or p.name.lower().endswith(".fit"))
        ),
        key=lambda p: p.stat().st_mtime,
    )

    for fp in fit_files:
        dest = exports_dir / fp.name
        if not force and dest.exists():
            continue
        action_word = "would copy" if dry_run else "copied"
        print(f"[{action_word}] {fp.name} -> exports/{dest.name}")
        if not dry_run:
            shutil.copy2(fp, dest)
        actions += 1

    if actions == 0:
        print("Nothing new to import.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import recent TrainingPeaks zips and .fit/.fit.gz files from Downloads into exports/."
    )
    parser.add_argument(
        "--downloads",
        type=Path,
        default=DEFAULT_DOWNLOADS_DIR,
        help=f"Source Downloads directory (default: {DEFAULT_DOWNLOADS_DIR})",
    )
    parser.add_argument(
        "--exports",
        type=Path,
        default=DEFAULT_EXPORTS_DIR,
        help=f"Destination exports directory (default: {DEFAULT_EXPORTS_DIR})",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Lookback window in days for files in Downloads (default: 7)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be copied/extracted without writing files",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files even if destination is already up-to-date",
    )
    args = parser.parse_args()
    return import_exports(
        downloads_dir=args.downloads,
        exports_dir=args.exports,
        days=args.days,
        dry_run=args.dry_run,
        force=args.force,
    )


if __name__ == "__main__":
    raise SystemExit(main())
