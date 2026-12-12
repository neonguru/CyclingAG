"""Reusable training log, biometric, and ride-file analyzer for CyclingAG.

Loads TrainingPeaks monthly exports (exports/workouts_*.csv and
exports/metrics_*.csv), raw FIT files (.fit, .fit.gz, .zip), and Garmin Connect
lap-split exports (exports/activity_*.csv). Evaluates rides by workout section
(separating warm-up, active crescendo/work intervals, recovery valleys, and
~10m cooldowns), joins daily morning RHR/HRV readiness metrics by date, checks
135 W FTP / 138 bpm LTHR zone guardrails, and produces trailing 7-day (Wed-Tue)
summaries and week-over-week benchmark comparisons.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import math
import re
import struct
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

DEFAULT_FTP = 135
DEFAULT_LTHR = 138

# Zone / readiness thresholds (HR scaled if --lthr overrides default)
Z2_HR_CEIL_BASE = 122
REC_HR_CEIL_BASE = 108
LATE_Z2_TARGET_WATTS = 95
LATE_Z2_HR_BENCHMARK = 119
LATE_Z2_DECOUPLING_MAX = 3.5
SS_REP_HR_RAISE_CEIL = 125
SS_REP_HR_LOWER_FLOOR = 133
RHR_ELEVATED_THRESHOLD = 48.0
HRV_LOW_THRESHOLD = 40.0
WEEKLY_BIKE_TSS_MIN = 380.0
WEEKLY_BIKE_TSS_MAX = 415.0

FIT_EPOCH = datetime(1989, 12, 31, 0, 0, 0, tzinfo=timezone.utc)

# FIT base_type -> (struct_fmt, byte_size, invalid_sentinel)
FIT_BASE_TYPES: dict[int, tuple[str, int, Optional[int]]] = {
    0x00: ("B", 1, 0xFF),
    0x01: ("b", 1, 0x7F),
    0x02: ("B", 1, 0xFF),
    0x83: ("h", 2, 0x7FFF),
    0x84: ("H", 2, 0xFFFF),
    0x85: ("i", 4, 0x7FFFFFFF),
    0x86: ("I", 4, 0xFFFFFFFF),
    0x07: ("s", 1, None),
    0x88: ("f", 4, None),
    0x89: ("d", 8, None),
    0x0A: ("B", 1, 0x00),
    0x8B: ("H", 2, 0x0000),
    0x8C: ("I", 4, 0x00000000),
    0x0D: ("B", 1, 0xFF),
}


@dataclass
class DailyMetric:
    day: str
    resting_hr: Optional[float] = None
    hrv: Optional[float] = None
    sleep_hours: Optional[float] = None
    body_battery_max: Optional[float] = None

    @property
    def is_rhr_elevated(self) -> bool:
        return self.resting_hr is not None and self.resting_hr >= RHR_ELEVATED_THRESHOLD

    @property
    def is_hrv_low(self) -> bool:
        return self.hrv is not None and self.hrv < HRV_LOW_THRESHOLD

    def summary_str(self) -> str:
        parts: list[str] = []
        if self.resting_hr is not None:
            flag = "!" if self.is_rhr_elevated else ""
            parts.append(f"RHR {self.resting_hr:.0f}{flag}")
        if self.hrv is not None:
            flag = "!" if self.is_hrv_low else ""
            parts.append(f"HRV {self.hrv:.0f}{flag}")
        return " ".join(parts) if parts else "--"

    def readiness_flags(self) -> list[str]:
        flags: list[str] = []
        if self.is_rhr_elevated and self.resting_hr is not None:
            flags.append(f"Elevated RHR {self.resting_hr:.0f} bpm (>= {RHR_ELEVATED_THRESHOLD:.0f})")
        if self.is_hrv_low and self.hrv is not None:
            flags.append(f"Low HRV {self.hrv:.0f} ms (< {HRV_LOW_THRESHOLD:.0f})")
        return flags


@dataclass
class WorkoutRow:
    source_file: str
    workout_day: str
    workout_type: str  # Bike, Walk, Other, etc.
    title: str
    description: str
    time_hours: float
    power_avg: Optional[float]
    power_max: Optional[float]
    hr_avg: Optional[float]
    hr_max: Optional[float]
    cadence_avg: Optional[float]
    intensity_factor: Optional[float]
    tss: Optional[float]
    hr_z1_min: float = 0.0
    hr_z2_min: float = 0.0
    hr_z3_min: float = 0.0
    hr_z4_min: float = 0.0
    hr_z5_min: float = 0.0
    comments: str = ""
    metric: Optional[DailyMetric] = None
    matched_file_names: list[str] = field(default_factory=list)

    @property
    def category(self) -> str:
        if self.workout_type == "Bike":
            return "Bike"
        if self.workout_type == "Walk":
            return "Walk"
        if "golf" in f"{self.title} {self.description}".lower():
            return "Golf"
        return "Other"

    @property
    def is_recovery(self) -> bool:
        title_l = self.title.lower()
        desc_l = self.description.lower()
        text = f"{title_l} {desc_l}"
        if re.search(r"\d+\s*(sec|min|m|s)?\s*recovery", text):
            return False
        if any(k in title_l for k in ("endurance", "zone 2", "z2", "sweet spot")):
            return False
        if self.time_hours >= 1.6 and (self.power_avg or 0) >= 75:
            return False
        if "easy recovery" in title_l or "recovery spin" in title_l:
            return True
        if "robopacer 1.2w/kg" in text or "robopacer d.cruz 1.2w/kg" in text:
            return True
        if "easy recovery" in desc_l and (self.power_avg or 0) <= 75:
            return True
        if self.power_avg is not None and self.power_avg <= 72 and "3 on 3 off" not in text:
            return True
        return False


@dataclass
class RecordSample:
    timestamp: int
    power: Optional[float]
    heart_rate: Optional[float]
    cadence: Optional[float]


@dataclass
class LapRecord:
    lap_label: str
    duration_sec: float
    moving_sec: float
    distance: Optional[float]
    avg_hr: Optional[float]
    max_hr: Optional[float]
    avg_cadence: Optional[float]
    np_watts: Optional[float]
    avg_power: Optional[float]
    max_power: Optional[float]
    start_ts: Optional[int] = None
    end_ts: Optional[int] = None
    samples: list[RecordSample] = field(default_factory=list)
    intra_decoupling_pct: Optional[float] = None
    entry_hr: Optional[float] = None
    ending_hr: Optional[float] = None
    section_role: str = "Active"

    @property
    def effective_power(self) -> Optional[float]:
        return self.np_watts if self.np_watts is not None else self.avg_power

    @property
    def efficiency_factor(self) -> Optional[float]:
        pwr = self.effective_power
        if pwr is not None and self.avg_hr and self.avg_hr > 0:
            return pwr / self.avg_hr
        return None


@dataclass
class RideFile:
    source_kind: str  # "fit" or "activity_csv"
    file_path: Path
    sort_key: tuple[int, int, str]
    activity_id: Optional[int] = None
    fit_date: Optional[str] = None
    note_date: Optional[str] = None
    laps: list[LapRecord] = field(default_factory=list)
    summary: Optional[LapRecord] = None
    matched_workout: Optional[WorkoutRow] = None
    match_delta: Optional[tuple[float, float, float]] = None
    metric: Optional[DailyMetric] = None

    @property
    def ride_date(self) -> Optional[str]:
        if self.matched_workout:
            return self.matched_workout.workout_day
        if self.fit_date:
            return self.fit_date
        if self.note_date:
            try:
                return datetime.strptime(self.note_date, "%m/%d/%Y").strftime("%Y-%m-%d")
            except ValueError:
                return None
        return None


def parse_float(val: Optional[str]) -> Optional[float]:
    if val is None:
        return None
    s = val.strip().replace(",", "")
    if not s or s == "--":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_duration_seconds(val: Optional[str]) -> float:
    """Parse M:SS or H:MM:SS duration strings into seconds."""
    if not val:
        return 0.0
    s = val.strip()
    if not s or s == "--":
        return 0.0
    parts = s.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return 0.0
    if len(nums) == 2:
        return nums[0] * 60.0 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600.0 + nums[1] * 60.0 + nums[2]
    return 0.0


def format_mmss(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def power_zone(watts: Optional[float], ftp: float) -> str:
    if watts is None or watts <= 0:
        return "--"
    pct = watts / ftp
    if watts <= round(ftp * 0.555):
        return "Z1"
    if watts <= round(ftp * 0.755):
        return "Z2"
    if watts <= round(ftp * 0.908):
        return "Z3"
    if watts <= round(ftp * 1.054):
        return "Z4"
    if watts <= round(ftp * 1.208):
        return "Z5A"
    if pct <= 1.50:
        return "Z5B"
    return "Z5C"


def hr_zone(bpm: Optional[float], lthr: float) -> str:
    if bpm is None or bpm <= 0:
        return "--"
    scale = lthr / DEFAULT_LTHR
    if bpm <= round(110 * scale):
        return "Z1"
    if bpm <= round(123 * scale):
        return "Z2"
    if bpm <= round(128 * scale):
        return "Z3"
    if bpm <= round(137 * scale):
        return "Z4"
    if bpm <= round(141 * scale):
        return "Z5A"
    if bpm <= round(146 * scale):
        return "Z5B"
    return "Z5C"


def load_metrics(exports_dir: Path) -> dict[str, DailyMetric]:
    """Load and deduplicate daily biometric rows from exports/metrics_*.csv."""
    raw_dedup: dict[tuple[str, str], str] = {}
    for fp in sorted(exports_dir.glob("metrics_*.csv")):
        with fp.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                ts = (row.get("Timestamp") or "").strip()
                mtype = (row.get("Type") or "").strip()
                val = (row.get("Value") or "").strip()
                if ts and mtype and val:
                    raw_dedup[(ts, mtype)] = val

    by_day: dict[str, DailyMetric] = {}
    for (ts, mtype), val in sorted(raw_dedup.items()):
        day = ts.split(" ")[0]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day):
            continue
        dm = by_day.setdefault(day, DailyMetric(day=day))
        if mtype == "Pulse":
            dm.resting_hr = parse_float(val)
        elif mtype == "HRV":
            dm.hrv = parse_float(val)
        elif mtype == "Sleep Hours":
            dm.sleep_hours = parse_float(val)
        elif mtype == "Body Battery":
            m = re.search(r"Max\s*:\s*([0-9.]+)", val)
            if m:
                dm.body_battery_max = parse_float(m.group(1))
    return by_day


def load_workouts(
    exports_dir: Path, metrics_by_day: dict[str, DailyMetric]
) -> tuple[list[WorkoutRow], int]:
    """Load & deduplicate workouts_*.csv, filtering out future/blank planned rows."""
    files = sorted(exports_dir.glob("workouts_*.csv"))
    deduped: dict[tuple[str, str, str, float, float], WorkoutRow] = {}
    skipped_uncompleted = 0

    for fp in files:
        with fp.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                day = (row.get("WorkoutDay") or "").strip()
                wtype = (row.get("WorkoutType") or "").strip()
                title = (row.get("Title") or "").strip()
                time_hrs = parse_float(row.get("TimeTotalInHours"))
                tss = parse_float(row.get("TSS"))
                pwr_avg = parse_float(row.get("PowerAverage"))
                hr_avg = parse_float(row.get("HeartRateAverage"))

                # Ignore future planned rows or cancelled rows with blank/zero completed fields
                if time_hrs is None or time_hrs <= 0:
                    skipped_uncompleted += 1
                    continue
                if wtype == "Bike" and pwr_avg is None and hr_avg is None and tss is None:
                    skipped_uncompleted += 1
                    continue

                key = (
                    day,
                    wtype,
                    title,
                    round(time_hrs, 4),
                    round(tss or 0.0, 2),
                )
                deduped[key] = WorkoutRow(
                    source_file=fp.name,
                    workout_day=day,
                    workout_type=wtype,
                    title=title,
                    description=(row.get("WorkoutDescription") or "").strip(),
                    time_hours=time_hrs,
                    power_avg=pwr_avg,
                    power_max=parse_float(row.get("PowerMax")),
                    hr_avg=hr_avg,
                    hr_max=parse_float(row.get("HeartRateMax")),
                    cadence_avg=parse_float(row.get("CadenceAverage")),
                    intensity_factor=parse_float(row.get("IF")),
                    tss=tss,
                    hr_z1_min=parse_float(row.get("HRZone1Minutes")) or 0.0,
                    hr_z2_min=parse_float(row.get("HRZone2Minutes")) or 0.0,
                    hr_z3_min=parse_float(row.get("HRZone3Minutes")) or 0.0,
                    hr_z4_min=parse_float(row.get("HRZone4Minutes")) or 0.0,
                    hr_z5_min=(
                        (parse_float(row.get("HRZone5Minutes")) or 0.0)
                        + (parse_float(row.get("HRZone6Minutes")) or 0.0)
                        + (parse_float(row.get("HRZone7Minutes")) or 0.0)
                    ),
                    comments=(row.get("AthleteComments") or "").strip(),
                    metric=metrics_by_day.get(day),
                )

    rows = sorted(deduped.values(), key=lambda w: (w.workout_day, w.workout_type, w.title))
    return rows, skipped_uncompleted


def _find_col(fieldnames: list[str], candidates: list[str]) -> Optional[str]:
    for c in candidates:
        if c in fieldnames:
            return c
    for fn in fieldnames:
        for c in candidates:
            if c.lower() in fn.lower():
                return fn
    return None


def _compute_coggan_np(powers: list[float]) -> Optional[float]:
    """Compute Coggan 30-second rolling Normalized Power from 1 Hz samples."""
    valid = [p for p in powers if p is not None]
    if not valid:
        return None
    if len(valid) < 30:
        return sum(valid) / len(valid)
    rolling_4th: list[float] = []
    window_sum = sum(valid[:30])
    rolling_4th.append((window_sum / 30.0) ** 4)
    for idx in range(30, len(valid)):
        window_sum += valid[idx] - valid[idx - 30]
        rolling_4th.append((window_sum / 30.0) ** 4)
    return (sum(rolling_4th) / len(rolling_4th)) ** 0.25


def _compute_intra_section_decoupling(samples: list[RecordSample]) -> Optional[float]:
    """Compute first-half vs second-half Pw:Hr decoupling within a single lap."""
    valid = [s for s in samples if s.power is not None and s.heart_rate is not None and s.heart_rate > 0]
    if len(valid) < 120:
        return None
    mid = len(valid) // 2
    first, second = valid[:mid], valid[mid:]
    np1 = _compute_coggan_np([s.power or 0.0 for s in first])
    np2 = _compute_coggan_np([s.power or 0.0 for s in second])
    hr1 = sum(s.heart_rate or 0.0 for s in first) / len(first)
    hr2 = sum(s.heart_rate or 0.0 for s in second) / len(second)
    if not np1 or not np2 or hr1 <= 0 or hr2 <= 0:
        return None
    ef1 = np1 / hr1
    ef2 = np2 / hr2
    return ((ef1 - ef2) / ef1) * 100.0 if ef1 > 0 else None


def _parse_fit_bytes(data: bytes) -> tuple[Optional[dict[int, Optional[int]]], list[dict[int, Optional[int]]], list[RecordSample]]:
    """Decode FIT session, lap, and 1 Hz record messages using stdlib struct."""
    if len(data) < 14:
        return None, [], []
    hdr_size, _, _, data_size, sig = struct.unpack("<BBHI4s", data[:12])
    if sig != b".FIT":
        return None, [], []

    pos = hdr_size
    end = min(len(data), hdr_size + data_size)
    defs: dict[int, dict[str, object]] = {}
    last_timestamp: Optional[int] = None

    sessions: list[dict[int, Optional[int]]] = []
    laps: list[dict[int, Optional[int]]] = []
    records: list[RecordSample] = []

    while pos < end:
        rh = data[pos]
        pos += 1
        if rh & 0x80:
            lmt = (rh >> 5) & 0x03
            offset = rh & 0x1F
            d = defs.get(lmt)
            if not d:
                break
            vals, pos = _decode_fit_fields(data, pos, d)
            if last_timestamp is not None:
                ts = (last_timestamp & ~0x1F) + offset
                if offset < (last_timestamp & 0x1F):
                    ts += 32
                vals[253] = ts
                last_timestamp = ts
            _store_fit_msg(int(d["gmn"]), vals, sessions, laps, records)
        elif rh & 0x40:
            lmt = rh & 0x0F
            dev_flag = bool(rh & 0x20)
            if pos + 5 > end:
                break
            arch = data[pos + 1]
            endian = "<" if arch == 0 else ">"
            gmn = struct.unpack(endian + "H", data[pos + 2 : pos + 4])[0]
            nf = data[pos + 4]
            pos += 5
            fields: list[tuple[int, int, int]] = []
            for _ in range(nf):
                if pos + 3 > end:
                    break
                fields.append((data[pos], data[pos + 1], data[pos + 2]))
                pos += 3
            dev_size = 0
            if dev_flag and pos < end:
                ndev = data[pos]
                pos += 1
                for _ in range(ndev):
                    if pos + 3 > end:
                        break
                    dev_size += data[pos + 1]
                    pos += 3
            defs[lmt] = {
                "gmn": gmn,
                "endian": endian,
                "fields": fields,
                "dev_size": dev_size,
            }
        else:
            lmt = rh & 0x0F
            d = defs.get(lmt)
            if not d:
                break
            vals, pos = _decode_fit_fields(data, pos, d)
            if 253 in vals and vals[253] is not None:
                last_timestamp = vals[253]
            _store_fit_msg(int(d["gmn"]), vals, sessions, laps, records)

    return (sessions[0] if sessions else None), laps, records


def _decode_fit_fields(
    data: bytes, pos: int, d: dict[str, object]
) -> tuple[dict[int, Optional[int]], int]:
    vals: dict[int, Optional[int]] = {}
    endian = str(d["endian"])
    fields: list[tuple[int, int, int]] = d["fields"]  # type: ignore[assignment]
    for fnum, fsize, ftype in fields:
        raw = data[pos : pos + fsize]
        pos += fsize
        fmt, usize, inv = FIT_BASE_TYPES.get(ftype, ("B", 1, None))
        if fmt != "s" and fsize == usize and len(raw) == usize:
            v = struct.unpack(endian + fmt, raw)[0]
            if inv is not None and v == inv:
                v = None
            vals[fnum] = v
    pos += int(d["dev_size"])  # type: ignore[arg-type]
    return vals, pos


def _store_fit_msg(
    gmn: int,
    vals: dict[int, Optional[int]],
    sessions: list[dict[int, Optional[int]]],
    laps: list[dict[int, Optional[int]]],
    records: list[RecordSample],
) -> None:
    if gmn == 18:
        sessions.append(vals)
    elif gmn == 19:
        laps.append(vals)
    elif gmn == 20:
        ts = vals.get(253)
        if ts is not None:
            records.append(
                RecordSample(
                    timestamp=int(ts),
                    power=float(vals[7]) if vals.get(7) is not None else None,
                    heart_rate=float(vals[3]) if vals.get(3) is not None else None,
                    cadence=float(vals[4]) if vals.get(4) is not None else None,
                )
            )


def _read_fit_payloads(fp: Path) -> list[bytes]:
    name = fp.name.lower()
    if name.endswith(".fit.gz"):
        with gzip.open(fp, "rb") as f:
            return [f.read()]
    if name.endswith(".zip"):
        payloads: list[bytes] = []
        with zipfile.ZipFile(fp, "r") as zf:
            for member in sorted(zf.namelist()):
                if member.lower().endswith(".fit"):
                    payloads.append(zf.read(member))
        return payloads
    if name.endswith(".fit"):
        return [fp.read_bytes()]
    return []


def load_fit_rides(exports_dir: Path) -> list[RideFile]:
    """Load all .fit, .fit.gz, and .zip ride files from exports/."""
    fit_paths = sorted(
        [
            p
            for p in exports_dir.iterdir()
            if p.is_file()
            and (
                p.name.lower().endswith(".fit")
                or p.name.lower().endswith(".fit.gz")
                or p.name.lower().endswith(".zip")
            )
        ],
        key=lambda p: p.name.lower(),
    )

    rides: list[RideFile] = []
    for fp in fit_paths:
        for payload in _read_fit_payloads(fp):
            session, raw_laps, records = _parse_fit_bytes(payload)
            if not session and not raw_laps:
                continue

            start_ts = (session or {}).get(2) or (raw_laps[0].get(2) if raw_laps else None)
            fit_date: Optional[str] = None
            if start_ts is not None:
                dt_local = (FIT_EPOCH + timedelta(seconds=int(start_ts))).astimezone()
                fit_date = dt_local.strftime("%Y-%m-%d")

            laps: list[LapRecord] = []
            for idx, lmsg in enumerate(raw_laps, start=1):
                l_start = lmsg.get(2)
                l_end = lmsg.get(253)
                elapsed_s = (lmsg.get(7) or 0) / 1000.0
                timer_s = (lmsg.get(8) or 0) / 1000.0
                lap_samples = [
                    r
                    for r in records
                    if l_start is not None
                    and l_end is not None
                    and l_start <= r.timestamp <= l_end
                ]
                np_val = float(lmsg[33]) if lmsg.get(33) is not None else None
                if np_val is None and lap_samples:
                    np_val = _compute_coggan_np([s.power or 0.0 for s in lap_samples])

                hr_samples = [s.heart_rate for s in lap_samples if s.heart_rate is not None]
                entry_hr = None
                ending_hr = None
                if len(hr_samples) >= 10:
                    k = min(15, max(5, len(hr_samples) // 10))
                    entry_hr = sum(hr_samples[:k]) / k
                    ending_hr = sum(hr_samples[-k:]) / k

                laps.append(
                    LapRecord(
                        lap_label=str(idx),
                        duration_sec=elapsed_s or timer_s,
                        moving_sec=timer_s or elapsed_s,
                        distance=(lmsg.get(9) / 100.0) if lmsg.get(9) is not None else None,
                        avg_hr=float(lmsg[15]) if lmsg.get(15) is not None else None,
                        max_hr=float(lmsg[16]) if lmsg.get(16) is not None else None,
                        avg_cadence=float(lmsg[17]) if lmsg.get(17) is not None else None,
                        np_watts=np_val,
                        avg_power=float(lmsg[19]) if lmsg.get(19) is not None else None,
                        max_power=float(lmsg[20]) if lmsg.get(20) is not None else None,
                        start_ts=l_start,
                        end_ts=l_end,
                        samples=lap_samples,
                        intra_decoupling_pct=_compute_intra_section_decoupling(lap_samples),
                        entry_hr=entry_hr,
                        ending_hr=ending_hr,
                    )
                )

            summary = None
            if session:
                s_np = float(session[34]) if session.get(34) is not None else None
                if s_np is None and records:
                    s_np = _compute_coggan_np([r.power or 0.0 for r in records])
                summary = LapRecord(
                    lap_label="Summary",
                    duration_sec=(session.get(7) or 0) / 1000.0,
                    moving_sec=(session.get(8) or 0) / 1000.0,
                    distance=(session.get(9) / 100.0) if session.get(9) is not None else None,
                    avg_hr=float(session[16]) if session.get(16) is not None else None,
                    max_hr=float(session[17]) if session.get(17) is not None else None,
                    avg_cadence=float(session[18]) if session.get(18) is not None else None,
                    np_watts=s_np,
                    avg_power=float(session[20]) if session.get(20) is not None else None,
                    max_power=float(session[21]) if session.get(21) is not None else None,
                    samples=records,
                )

            rides.append(
                RideFile(
                    source_kind="fit",
                    file_path=fp,
                    sort_key=(0, int(start_ts or 0), fp.name),
                    fit_date=fit_date,
                    laps=laps,
                    summary=summary,
                )
            )
    return rides


def load_activity_csvs(exports_dir: Path) -> list[RideFile]:
    """Load all exports/activity_*.csv files, sorted numerically by activity ID."""
    pattern = re.compile(r"^activity_(\d+)\.csv$")
    matched_files: list[tuple[int, Path]] = []
    for fp in exports_dir.glob("activity_*.csv"):
        m = pattern.match(fp.name)
        if m:
            matched_files.append((int(m.group(1)), fp))
    matched_files.sort(key=lambda x: x[0])

    rides: list[RideFile] = []
    for act_id, fp in matched_files:
        with fp.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            np_col = _find_col(fieldnames, ["Normalized Power® (NP®)", "Normalized Power", "NP"])

            laps: list[LapRecord] = []
            summary: Optional[LapRecord] = None
            note_date: Optional[str] = None

            for row in reader:
                label = (row.get("Laps") or "").strip()
                if not label:
                    continue
                if re.match(r"^\d{1,2}/\d{1,2}/\d{4}$", label):
                    note_date = label
                    continue

                rec = LapRecord(
                    lap_label=label,
                    duration_sec=parse_duration_seconds(row.get("Time")),
                    moving_sec=parse_duration_seconds(row.get("Moving Time")),
                    distance=parse_float(row.get("Distance")),
                    avg_hr=parse_float(row.get("Avg HR")),
                    max_hr=parse_float(row.get("Max HR")),
                    avg_cadence=parse_float(row.get("Avg Bike Cadence")),
                    np_watts=parse_float(row.get(np_col)) if np_col else None,
                    avg_power=parse_float(row.get("Avg Power")),
                    max_power=parse_float(row.get("Max Power")),
                )
                if label.lower() == "summary":
                    summary = rec
                elif label.isdigit():
                    laps.append(rec)

        rides.append(
            RideFile(
                source_kind="activity_csv",
                file_path=fp,
                sort_key=(1, act_id, fp.name),
                activity_id=act_id,
                note_date=note_date,
                laps=laps,
                summary=summary,
            )
        )
    return rides


def match_rides_to_workouts(
    rides: list[RideFile],
    workouts: list[WorkoutRow],
    metrics_by_day: dict[str, DailyMetric],
    time_tol_hours: float = 0.02,
    power_tol_watts: float = 2.0,
    hr_tol_bpm: float = 2.0,
) -> None:
    """Match FIT and activity_*.csv rides to completed TrainingPeaks Bike rows."""
    bike_rows = [w for w in workouts if w.workout_type == "Bike"]
    claimed_workouts: set[int] = set()

    # Process FIT files first (higher fidelity 1 Hz streams), then activity_*.csv
    ordered = sorted(rides, key=lambda r: r.sort_key)
    for ride in ordered:
        if not ride.summary:
            continue
        s = ride.summary
        mov_hours = (s.moving_sec or s.duration_sec) / 3600.0
        s_pwr = s.avg_power
        s_hr = s.avg_hr
        if mov_hours <= 0 or s_pwr is None or s_hr is None:
            continue

        best_idx: Optional[int] = None
        best_score = float("inf")
        best_deltas: Optional[tuple[float, float, float]] = None

        for idx, w in enumerate(bike_rows):
            if idx in claimed_workouts:
                continue
            if w.power_avg is None or w.hr_avg is None:
                continue
            # If FIT has a reliable date, require same date (or +/-1 day for TZ edge)
            if ride.fit_date and abs((datetime.strptime(ride.fit_date, "%Y-%m-%d").date() - datetime.strptime(w.workout_day, "%Y-%m-%d").date()).days) > 1:
                continue

            dt = abs(mov_hours - w.time_hours)
            dp = abs(s_pwr - w.power_avg)
            dhr = abs(s_hr - w.hr_avg)

            if dt <= time_tol_hours and dp <= power_tol_watts and dhr <= hr_tol_bpm:
                score = (dt / time_tol_hours) + (dp / power_tol_watts) + (dhr / hr_tol_bpm)
                if score < best_score:
                    best_score = score
                    best_idx = idx
                    best_deltas = (dt * 3600.0, s_pwr - w.power_avg, s_hr - w.hr_avg)

        if best_idx is not None:
            claimed_workouts.add(best_idx)
            w = bike_rows[best_idx]
            w.matched_file_names.append(ride.file_path.name)
            ride.matched_workout = w
            ride.match_delta = best_deltas

        if ride.ride_date:
            ride.metric = metrics_by_day.get(ride.ride_date)


def detect_sweet_spot_reps(laps: list[LapRecord], ftp: float) -> list[LapRecord]:
    """Identify work intervals in a Sweet Spot session (>=8 min, >=76% FTP)."""
    ss_floor = round(ftp * 0.76)
    return [
        lap
        for lap in laps
        if lap.duration_sec >= 480.0 and (lap.effective_power or 0.0) >= ss_floor
    ]


def assign_section_roles(
    ride: RideFile, ftp: float
) -> tuple[bool, bool, list[LapRecord], list[LapRecord]]:
    """Classify each lap as Warm-Up, Work Interval, Recovery Valley, Active, Cool Down, or Coast-down.

    Returns (is_ss_ride, is_recovery_ride, active_laps, cooldown_laps).
    """
    laps = ride.laps
    if not laps:
        return False, False, [], []

    # Reset roles
    for lap in laps:
        lap.section_role = "Active"

    # Strip trailing <60s or <25W coast-down fragments
    end_idx = len(laps)
    while end_idx > 1:
        tail = laps[end_idx - 1]
        if tail.duration_sec < 60.0 or (tail.avg_power or 0.0) < 25.0:
            tail.section_role = "Coast-down"
            end_idx -= 1
        else:
            break

    meaningful = laps[:end_idx]
    ss_reps = detect_sweet_spot_reps(meaningful, ftp)
    is_ss_ride = len(ss_reps) >= 3

    z1_pwr_ceil = round(ftp * 0.555)
    summary_pwr = ride.summary.effective_power if ride.summary else None
    is_recovery_ride = (
        (ride.matched_workout is not None and ride.matched_workout.is_recovery)
        or (summary_pwr is not None and summary_pwr <= z1_pwr_ceil)
    )

    cooldown_laps: list[LapRecord] = []
    if is_ss_ride:
        first_rep_idx = meaningful.index(ss_reps[0])
        last_rep_idx = meaningful.index(ss_reps[-1])
        rep_set = {id(r) for r in ss_reps}
        active_laps: list[LapRecord] = []
        for idx, lap in enumerate(meaningful):
            if idx < first_rep_idx:
                lap.section_role = "Warm-Up"
                active_laps.append(lap)
            elif id(lap) in rep_set:
                rep_num = ss_reps.index(lap) + 1
                lap.section_role = f"SS Rep {rep_num}"
                active_laps.append(lap)
            elif idx < last_rep_idx:
                lap.section_role = "Recovery Valley"
                active_laps.append(lap)
            else:
                lap.section_role = "Cool Down"
                cooldown_laps.append(lap)
        return True, False, active_laps, cooldown_laps

    # Threshold / 20-min or 35-min FTP/LTHR test rides: separate Warm-Up, Threshold Test, and post-test Cool Down
    thresh_floor = round(ftp * 0.90)
    thresh_laps = [
        l for l in meaningful if l.duration_sec >= 240.0 and (l.effective_power or 0.0) >= thresh_floor
    ]
    if thresh_laps:
        first_t_idx = meaningful.index(thresh_laps[0])
        last_t_idx = meaningful.index(thresh_laps[-1])
        active_laps = []
        for idx, lap in enumerate(meaningful):
            if idx < first_t_idx:
                lap.section_role = "Warm-Up"
                active_laps.append(lap)
            elif idx <= last_t_idx:
                lap.section_role = (
                    "Threshold Test" if (lap.effective_power or 0.0) >= thresh_floor else "Recovery Valley"
                )
                active_laps.append(lap)
            else:
                lap.section_role = "Cool Down"
                cooldown_laps.append(lap)
        return False, False, active_laps, cooldown_laps

    # Endurance / Recovery rides: separate trailing ~10-15m cooldown (<=65 W)
    active_end = len(meaningful)
    while active_end > 1:
        cand = meaningful[active_end - 1]
        pwr = cand.effective_power or 0.0
        if cand.duration_sec <= 900.0 and pwr <= 65.0:
            cand.section_role = "Cool Down"
            cooldown_laps.insert(0, cand)
            active_end -= 1
        else:
            break

    active_laps = meaningful[:active_end]
    for lap in active_laps:
        lap.section_role = "Recovery Spin" if is_recovery_ride else "Active Crescendo"

    return False, is_recovery_ride, active_laps, cooldown_laps


def _segment_ef(slices: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    total_sec = sum(sec for sec, _, _ in slices)
    if total_sec <= 0:
        return 0.0, 0.0, 0.0
    np4 = sum(sec * (pwr**4) for sec, pwr, _ in slices) / total_sec
    weighted_np = math.pow(np4, 0.25)
    weighted_hr = sum(sec * hr for sec, _, hr in slices) / total_sec
    ef = weighted_np / weighted_hr if weighted_hr > 0 else 0.0
    return weighted_np, weighted_hr, ef


def compute_pwhr_decoupling(active_laps: list[LapRecord]) -> Optional[dict[str, float]]:
    """Compute half-vs-half Pw:Hr aerobic decoupling across active (non-cooldown) laps."""
    valid = [
        (lap.duration_sec, lap.effective_power, lap.avg_hr)
        for lap in active_laps
        if lap.effective_power is not None and lap.avg_hr is not None and lap.avg_hr > 0
    ]
    total_sec = sum(sec for sec, _, _ in valid)
    if total_sec < 600:
        return None

    half_sec = total_sec / 2.0
    first_half: list[tuple[float, float, float]] = []
    second_half: list[tuple[float, float, float]] = []
    elapsed = 0.0

    for sec, pwr, hr in valid:
        if elapsed + sec <= half_sec:
            first_half.append((sec, pwr, hr))
        elif elapsed >= half_sec:
            second_half.append((sec, pwr, hr))
        else:
            s1 = half_sec - elapsed
            s2 = sec - s1
            if s1 > 0:
                first_half.append((s1, pwr, hr))
            if s2 > 0:
                second_half.append((s2, pwr, hr))
        elapsed += sec

    np1, hr1, ef1 = _segment_ef(first_half)
    np2, hr2, ef2 = _segment_ef(second_half)
    if ef1 <= 0:
        return None
    return {
        "main_sec": total_sec,
        "np1": np1,
        "hr1": hr1,
        "ef1": ef1,
        "np2": np2,
        "hr2": hr2,
        "ef2": ef2,
        "decoupling_pct": ((ef1 - ef2) / ef1) * 100.0,
    }


def evaluate_ride(ride: RideFile, ftp: float, lthr: float) -> dict[str, object]:
    """Evaluate sections, decoupling, readiness, flags, and progression benchmarks."""
    scale = lthr / DEFAULT_LTHR
    z2_hr_ceil = round(Z2_HR_CEIL_BASE * scale)
    rec_hr_ceil = round(REC_HR_CEIL_BASE * scale)
    ss_raise_ceil = round(SS_REP_HR_RAISE_CEIL * scale)
    ss_lower_floor = round(SS_REP_HR_LOWER_FLOOR * scale)
    z1_pwr_ceil = round(ftp * 0.555)
    z2_pwr_floor = z1_pwr_ceil + 1
    z2_pwr_ceil = round(ftp * 0.755)

    is_ss_ride, is_recovery_ride, active_laps, cooldown_laps = assign_section_roles(ride, ftp)
    is_thresh_test = any(l.section_role == "Threshold Test" for l in active_laps)
    decoupling = compute_pwhr_decoupling(active_laps)

    z2_hr_flags: list[str] = []
    rec_hr_flags: list[str] = []
    late_z2_checks: list[dict[str, object]] = []
    readiness_flags = ride.metric.readiness_flags() if ride.metric else []

    if is_recovery_ride and active_laps:
        active_slices = [
            (l.duration_sec, l.effective_power or 0.0, l.avg_hr or 0.0)
            for l in active_laps
            if l.avg_hr is not None
        ]
        if active_slices:
            _, rec_hr, _ = _segment_ef(active_slices)
            if rec_hr > rec_hr_ceil:
                rec_hr_flags.append(
                    f"Recovery Spin active section Avg HR {rec_hr:.1f} bpm > {rec_hr_ceil} bpm cap"
                )

    total_active_sec = sum(l.duration_sec for l in active_laps)
    elapsed_sec = 0.0

    for lap in active_laps:
        pwr = lap.effective_power
        hr = lap.avg_hr
        if pwr is not None and hr is not None:
            # Exclude Recovery Valleys (Sweet Spot intra-interval rests) from steady Z2 flags
            if (
                not is_ss_ride
                and not is_thresh_test
                and not is_recovery_ride
                and z2_pwr_floor <= pwr <= z2_pwr_ceil
                and hr > z2_hr_ceil
            ):
                z2_hr_flags.append(
                    f"Lap {lap.lap_label} ({format_mmss(lap.duration_sec)}, {pwr:.0f}W {lap.section_role}): "
                    f"Avg HR {hr:.0f} bpm > {z2_hr_ceil} bpm"
                )

            if is_recovery_ride and pwr <= z1_pwr_ceil and hr > rec_hr_ceil:
                rec_hr_flags.append(
                    f"Lap {lap.lap_label} ({format_mmss(lap.duration_sec)}, {pwr:.0f}W Recovery Spin): "
                    f"Avg HR {hr:.0f} bpm > {rec_hr_ceil} bpm"
                )

            # Late-ride Z2 check on endurance rides >=60m active
            if (
                not is_ss_ride
                and not is_thresh_test
                and not is_recovery_ride
                and total_active_sec >= 3600.0
                and lap.duration_sec >= 900.0
                and (elapsed_sec + lap.duration_sec * 0.5) >= (total_active_sec * 0.5)
            ):
                if 93 <= pwr <= 106:
                    dec = lap.intra_decoupling_pct
                    late_z2_checks.append(
                        {
                            "lap": lap.lap_label,
                            "duration": format_mmss(lap.duration_sec),
                            "power": pwr,
                            "hr": hr,
                            "max_hr": lap.max_hr,
                            "decoupling": dec,
                            "exact_95w": True,
                            "passed": hr < LATE_Z2_HR_BENCHMARK and (dec is None or dec < LATE_Z2_DECOUPLING_MAX),
                        }
                    )
                elif 88 <= pwr < 93:
                    dec = lap.intra_decoupling_pct
                    late_z2_checks.append(
                        {
                            "lap": lap.lap_label,
                            "duration": format_mmss(lap.duration_sec),
                            "power": pwr,
                            "hr": hr,
                            "max_hr": lap.max_hr,
                            "decoupling": dec,
                            "exact_95w": False,
                            "passed": hr < LATE_Z2_HR_BENCHMARK and (dec is None or dec < LATE_Z2_DECOUPLING_MAX),
                        }
                    )
        elapsed_sec += lap.duration_sec

    ss_eval: Optional[dict[str, object]] = None
    if is_ss_ride:
        ss_reps = [l for l in active_laps if l.section_role.startswith("SS Rep ")]
        rep_details = [
            {
                "rep": idx,
                "lap": rep.lap_label,
                "duration": format_mmss(rep.duration_sec),
                "np": rep.effective_power,
                "avg_p": rep.avg_power,
                "hr": rep.avg_hr,
                "max_hr": rep.max_hr,
                "ef": rep.efficiency_factor,
            }
            for idx, rep in enumerate(ss_reps, start=1)
        ]
        reps_4_5 = [r for r in rep_details if r["rep"] in (4, 5)] or rep_details[-2:]
        reps_4_5_hrs = [r["hr"] for r in reps_4_5 if r["hr"] is not None]
        reps_4_5_avg_hr = sum(reps_4_5_hrs) / len(reps_4_5_hrs) if reps_4_5_hrs else None
        reps_4_5_passed = bool(reps_4_5_hrs) and all(hr < ss_raise_ceil for hr in reps_4_5_hrs)
        reps_4_5_too_high = bool(reps_4_5_hrs) and any(hr > ss_lower_floor for hr in reps_4_5_hrs)

        rep_decoupling = None
        if len(ss_reps) >= 4:
            early = [
                (r.duration_sec, r.effective_power or 0.0, r.avg_hr or 0.0)
                for r in ss_reps[:2]
                if r.effective_power and r.avg_hr
            ]
            late = [
                (r.duration_sec, r.effective_power or 0.0, r.avg_hr or 0.0)
                for r in ss_reps[-2:]
                if r.effective_power and r.avg_hr
            ]
            if early and late:
                _, _, ef_early = _segment_ef(early)
                _, _, ef_late = _segment_ef(late)
                if ef_early > 0:
                    rep_decoupling = ((ef_early - ef_late) / ef_early) * 100.0

        work_slices = [
            (r.duration_sec, r.effective_power or 0.0, r.avg_hr or 0.0)
            for r in ss_reps
            if r.effective_power and r.avg_hr
        ]
        _, _, work_ef = _segment_ef(work_slices) if work_slices else (0.0, 0.0, 0.0)

        ss_eval = {
            "reps": rep_details,
            "reps_4_5": reps_4_5,
            "reps_4_5_avg_hr": reps_4_5_avg_hr,
            "reps_4_5_passed": reps_4_5_passed,
            "reps_4_5_too_high": reps_4_5_too_high,
            "rep_decoupling_pct": rep_decoupling,
            "work_ef": work_ef,
        }

    return {
        "is_ss_ride": is_ss_ride,
        "is_recovery_ride": is_recovery_ride,
        "active_laps": active_laps,
        "cooldown_laps": cooldown_laps,
        "decoupling": decoupling,
        "z2_hr_flags": z2_hr_flags,
        "rec_hr_flags": rec_hr_flags,
        "readiness_flags": readiness_flags,
        "late_z2_checks": late_z2_checks,
        "ss_eval": ss_eval,
    }


def wed_tue_bounds(d: date) -> tuple[date, date]:
    """Return (Wednesday_start, Tuesday_end) for the Wed-Tue training week containing d."""
    days_since_wed = (d.weekday() - 2) % 7
    start = d - timedelta(days=days_since_wed)
    return start, start + timedelta(days=6)


@dataclass
class WedTueSummary:
    start: date
    end: date
    bike_tss: float = 0.0
    walk_tss: float = 0.0
    golf_tss: float = 0.0
    other_tss: float = 0.0
    bike_hours: float = 0.0
    bike_count: int = 0
    walk_count: int = 0
    golf_count: int = 0
    rhr_vals: list[float] = field(default_factory=list)
    hrv_vals: list[float] = field(default_factory=list)
    readiness_alert_days: list[str] = field(default_factory=list)
    z2_efs: list[float] = field(default_factory=list)
    z2_late_summary: list[str] = field(default_factory=list)
    ss_summary: list[str] = field(default_factory=list)
    ss_reps45_avg_hr: Optional[float] = None
    ss_work_ef: Optional[float] = None

    @property
    def total_tss(self) -> float:
        return self.bike_tss + self.walk_tss + self.golf_tss + self.other_tss


def build_wed_tue_summaries(
    workouts: list[WorkoutRow],
    metrics_by_day: dict[str, DailyMetric],
    ride_evals: list[tuple[RideFile, dict[str, object]]],
) -> list[WedTueSummary]:
    """Aggregate Wednesday-through-Tuesday training weeks across all exports."""
    weeks: dict[tuple[date, date], WedTueSummary] = {}

    def get_wk(day_str: str) -> WedTueSummary:
        d = datetime.strptime(day_str, "%Y-%m-%d").date()
        bounds = wed_tue_bounds(d)
        if bounds not in weeks:
            weeks[bounds] = WedTueSummary(start=bounds[0], end=bounds[1])
        return weeks[bounds]

    for w in workouts:
        wk = get_wk(w.workout_day)
        tss = w.tss or 0.0
        cat = w.category
        if cat == "Bike":
            wk.bike_tss += tss
            wk.bike_hours += w.time_hours
            wk.bike_count += 1
        elif cat == "Walk":
            wk.walk_tss += tss
            wk.walk_count += 1
        elif cat == "Golf":
            wk.golf_tss += tss
            wk.golf_count += 1
        else:
            wk.other_tss += tss

    for day_str, dm in sorted(metrics_by_day.items()):
        wk = get_wk(day_str)
        if dm.resting_hr is not None:
            wk.rhr_vals.append(dm.resting_hr)
        if dm.hrv is not None:
            wk.hrv_vals.append(dm.hrv)
        if dm.is_rhr_elevated or dm.is_hrv_low:
            wk.readiness_alert_days.append(f"{day_str} ({dm.summary_str()})")

    # Attach Z2 & Sweet Spot metrics from ride files (deduplicating by matched workout)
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
            r45 = ss_eval.get("reps_4_5_avg_hr")
            wef = ss_eval.get("work_ef")
            if isinstance(r45, float):
                wk.ss_reps45_avg_hr = r45
            if isinstance(wef, float) and wef > 0:
                wk.ss_work_ef = wef
            if r45 is not None:
                wk.ss_summary.append(f"{rday}: Reps4-5={r45:.1f}bpm EF={wef:.3f}")
        elif not ev.get("is_recovery_ride"):
            if ride.summary and ride.summary.efficiency_factor and ride.summary.duration_sec >= 4500:
                wk.z2_efs.append(ride.summary.efficiency_factor)
            late_checks = ev.get("late_z2_checks")
            if isinstance(late_checks, list):
                for chk in late_checks:
                    wk.z2_late_summary.append(
                        f"{rday}: {chk['power']:.0f}W@{chk['hr']:.0f}bpm"
                    )

    # Also capture November Z2 endurance rides without FIT/activity CSV (duration >= 1.5h, Z2)
    for w in workouts:
        if w.workout_type != "Bike" or w.matched_file_names:
            continue
        if w.time_hours >= 1.45 and not w.is_recovery and w.power_avg and w.hr_avg:
            if 73 <= w.power_avg <= 103:
                wk = get_wk(w.workout_day)
                wk.z2_efs.append(w.power_avg / w.hr_avg)
                wk.z2_late_summary.append(f"{w.workout_day}: avg {w.power_avg:.0f}W@{w.hr_avg:.0f}bpm")
            elif "sweet spot" in w.title.lower():
                wk = get_wk(w.workout_day)
                wk.ss_summary.append(f"{w.workout_day}: avg {w.power_avg:.0f}W@{w.hr_avg:.0f}bpm")

    return [weeks[k] for k in sorted(weeks)]


def print_weekly_section(
    summaries: list[WedTueSummary],
    week_ending: Optional[str] = None,
    latest_workout_date: Optional[date] = None,
) -> None:
    """Print trailing 7-day (Wed-Tue) review and multi-week comparison."""
    print("\n" + "=" * 96)
    print("TRAILING 7-DAY (WEDNESDAY -> TUESDAY) WEEKLY REVIEW & BENCHMARK COMPARISON")
    print("=" * 96)
    if not summaries:
        print("  No workout or metric data available.")
        return

    target_wk: Optional[WedTueSummary] = None
    if week_ending:
        d = datetime.strptime(week_ending, "%Y-%m-%d").date()
        bounds = wed_tue_bounds(d)
        for s in summaries:
            if (s.start, s.end) == bounds:
                target_wk = s
                break
    if target_wk is None:
        # Select the latest completed Wed-Tue week (or latest week if we're on Tuesday)
        target_wk = summaries[-1]
        if (
            len(summaries) >= 2
            and latest_workout_date is not None
            and summaries[-1].end > latest_workout_date
        ):
            target_wk = summaries[-2]

    print(
        f"{'Wed-Tue Window':<23} {'BikeTSS':>8} {'Walk':>6} {'Golf':>6} {'Total':>7} "
        f"{'AvgRHR':>7} {'AvgHRV':>7} {'Z2 EF':>7} {'SS R4-5 HR':>11}"
    )
    print("-" * 96)
    for wk in summaries:
        marker = "*" if wk is target_wk else " "
        window_str = f"{marker}{wk.start}..{wk.end}"
        avg_rhr = f"{sum(wk.rhr_vals)/len(wk.rhr_vals):.1f}" if wk.rhr_vals else "--"
        avg_hrv = f"{sum(wk.hrv_vals)/len(wk.hrv_vals):.1f}" if wk.hrv_vals else "--"
        z2_ef = f"{sum(wk.z2_efs)/len(wk.z2_efs):.3f}" if wk.z2_efs else "--"
        ss_r45 = f"{wk.ss_reps45_avg_hr:.1f} bpm" if wk.ss_reps45_avg_hr is not None else "--"
        print(
            f"{window_str:<23} {wk.bike_tss:8.1f} {wk.walk_tss:6.1f} {wk.golf_tss:6.1f} "
            f"{wk.total_tss:7.1f} {avg_rhr:>7} {avg_hrv:>7} {z2_ef:>7} {ss_r45:>11}"
        )

    print(f"\nFocal Review Week: {target_wk.start} (Wed) -> {target_wk.end} (Tue)")
    tss_delta_low = target_wk.bike_tss - WEEKLY_BIKE_TSS_MIN
    tss_delta_high = target_wk.bike_tss - WEEKLY_BIKE_TSS_MAX
    if WEEKLY_BIKE_TSS_MIN <= target_wk.bike_tss <= WEEKLY_BIKE_TSS_MAX:
        tss_status = "ON TARGET (380-415 TSS)"
    elif target_wk.bike_tss < WEEKLY_BIKE_TSS_MIN:
        tss_status = f"BELOW TARGET ({tss_delta_low:+.1f} vs 380 min)"
    else:
        tss_status = f"ABOVE TARGET ({tss_delta_high:+.1f} vs 415 max)"

    print(
        f"  TSS Breakdown : Cycling {target_wk.bike_tss:.1f} ({target_wk.bike_count} rides, "
        f"{target_wk.bike_hours:.2f}h) [{tss_status}] | "
        f"Walk {target_wk.walk_tss:.1f} ({target_wk.walk_count}) | "
        f"Golf {target_wk.golf_tss:.1f} ({target_wk.golf_count}) | "
        f"Total {target_wk.total_tss:.1f}"
    )
    if target_wk.readiness_alert_days:
        print(f"  Readiness Flags: {', '.join(target_wk.readiness_alert_days)}")
    else:
        print("  Readiness Flags: All morning RHR < 48 bpm and HRV >= 40 ms.")
    if target_wk.z2_late_summary:
        print(f"  Z2 Benchmarks  : {' | '.join(target_wk.z2_late_summary)}")
    if target_wk.ss_summary:
        print(f"  Sweet Spot     : {' | '.join(target_wk.ss_summary)}")

    # Print week-in-progress note if a newer partial Wed-Tue week exists after target_wk
    if summaries[-1] is not target_wk:
        cur = summaries[-1]
        print(
            f"\nIn-Progress Week ({cur.start}..{cur.end}): "
            f"Cycling {cur.bike_tss:.1f} ({cur.bike_count} rides) | "
            f"Walk {cur.walk_tss:.1f} | Golf {cur.golf_tss:.1f} | "
            f"Total {cur.total_tss:.1f}"
        )
        if cur.z2_late_summary:
            print(f"  Z2 So Far      : {' | '.join(cur.z2_late_summary)}")


def print_report(
    workouts: list[WorkoutRow],
    skipped_uncompleted: int,
    rides: list[RideFile],
    metrics_by_day: dict[str, DailyMetric],
    ftp: float,
    lthr: float,
    weekly_only: bool = False,
    week_ending: Optional[str] = None,
) -> None:
    scale = lthr / DEFAULT_LTHR
    z2_hr_ceil = round(Z2_HR_CEIL_BASE * scale)
    rec_hr_ceil = round(REC_HR_CEIL_BASE * scale)

    bike_rows = [w for w in workouts if w.workout_type == "Bike"]
    ride_evals = [(r, evaluate_ride(r, ftp, lthr)) for r in rides]
    wed_tue_summaries = build_wed_tue_summaries(workouts, metrics_by_day, ride_evals)

    print("=" * 96)
    print(f"CYCLING TRAINING ANALYSIS  |  FTP: {ftp:.0f} W  |  LTHR: {lthr:.0f} bpm")
    print("=" * 96)
    matched_count = sum(1 for r in rides if r.matched_workout is not None)
    print(
        f"TrainingPeaks Logs : {len(bike_rows)} completed Bike rides "
        f"({skipped_uncompleted} planned/cancelled/blank rows ignored)"
    )
    print(
        f"Biometric Metrics  : {len(metrics_by_day)} days loaded from metrics_*.csv"
    )
    print(
        f"Ride Stream Files  : {len(rides)} total "
        f"({matched_count} matched, {len(rides) - matched_count} unmatched)"
    )

    latest_workout_date = (
        max(datetime.strptime(w.workout_day, "%Y-%m-%d").date() for w in workouts)
        if workouts
        else None
    )

    if weekly_only:
        print_weekly_section(
            wed_tue_summaries,
            week_ending=week_ending,
            latest_workout_date=latest_workout_date,
        )
        return

    # 1. TrainingPeaks Bike Log Summary
    print("\n--- 1. TRAININGPEAKS BIKE LOGS (workouts_*.csv + metrics_*.csv) ---")
    tp_rec_flags: list[str] = []
    tp_z2_flags: list[str] = []
    tp_readiness_flags: list[str] = []
    print(
        f"{'Date':<10} {'Dur(h)':>6} {'AvgP':>5} {'PZ':>3} {'AvgHR':>5} "
        f"{'MaxHR':>5} {'HRZ':>3} {'IF':>5} {'TSS':>6}  {'RHR/HRV':<14} {'Matched File':<26} Title"
    )
    print("-" * 96)
    for w in bike_rows:
        pz = power_zone(w.power_avg, ftp)
        hz = hr_zone(w.hr_avg, lthr)
        m_str = w.metric.summary_str() if w.metric else "--"
        f_str = w.matched_file_names[0][:25] if w.matched_file_names else "--"
        print(
            f"{w.workout_day:<10} {w.time_hours:6.2f} "
            f"{(w.power_avg or 0):5.0f} {pz:>3} "
            f"{(w.hr_avg or 0):5.0f} {(w.hr_max or 0):5.0f} {hz:>3} "
            f"{(w.intensity_factor or 0):5.2f} {(w.tss or 0):6.1f}  "
            f"{m_str:<14} {f_str:<26} {w.title[:26]}"
        )
        if w.metric:
            for rf in w.metric.readiness_flags():
                tp_readiness_flags.append(f"{w.workout_day} '{w.title}': {rf}")
        if w.is_recovery and w.hr_avg is not None and w.hr_avg > rec_hr_ceil:
            tp_rec_flags.append(
                f"{w.workout_day} '{w.title}': Avg HR {w.hr_avg:.0f} bpm > {rec_hr_ceil} bpm "
                f"(AvgP {w.power_avg or 0:.0f} W, {w.hr_z2_min:.0f}m in HR Z2)"
            )
        if pz == "Z2" and not w.is_recovery and w.hr_avg is not None and w.hr_avg > z2_hr_ceil:
            tp_z2_flags.append(
                f"{w.workout_day} '{w.title}': Avg HR {w.hr_avg:.0f} bpm > {z2_hr_ceil} bpm"
            )

    # 2. Section-by-Section Ride File Evaluations
    matched_evals = [(r, ev) for r, ev in ride_evals if r.matched_workout is not None]
    unmatched_evals = [(r, ev) for r, ev in ride_evals if r.matched_workout is None]

    all_z2_flags: list[str] = list(tp_z2_flags)
    all_rec_flags: list[str] = list(tp_rec_flags)
    all_readiness_flags: list[str] = list(tp_readiness_flags)
    all_late_z2: list[tuple[str, dict[str, object]]] = []
    all_ss_benchmarks: list[tuple[str, dict[str, object]]] = []

    for section_title, group in [
        ("2A. MATCHED RIDE FILES BY SECTION (.fit / .fit.gz / .zip / activity_*.csv)", matched_evals),
        ("2B. UNMATCHED RIDE FILES BY SECTION", unmatched_evals),
    ]:
        print(f"\n--- {section_title} ---")
        if not group:
            print("  (none)")
            continue

        for ride, ev in group:
            m_str = ride.metric.summary_str() if ride.metric else "--"
            if ride.matched_workout:
                mw = ride.matched_workout
                dt_s, dp, dhr = ride.match_delta or (0.0, 0.0, 0.0)
                header = (
                    f"{ride.file_path.name} -> {mw.workout_day} | {mw.title} "
                    f"[{m_str}] (dTime={dt_s:.0f}s, dP={dp:+.0f}W, dHR={dhr:+.0f}bpm)"
                )
            else:
                d_label = ride.ride_date or "undated"
                header = f"{ride.file_path.name} -> UNMATCHED ({d_label}) [{m_str}]"

            print(f"\n[{header}]")
            if ride.summary:
                s = ride.summary
                s_np = s.effective_power
                print(
                    f"  Summary: Moving {format_mmss(s.moving_sec or s.duration_sec)} | "
                    f"NP {s_np:.0f}W ({power_zone(s_np, ftp)}) | "
                    f"AvgP {s.avg_power:.0f}W | "
                    f"AvgHR {s.avg_hr:.0f} bpm ({hr_zone(s.avg_hr, lthr)}, Max {s.max_hr:.0f}) | "
                    f"Cad {s.avg_cadence:.0f} rpm | EF {s.efficiency_factor:.3f}"
                )

            dec = ev["decoupling"]
            if isinstance(dec, dict):
                print(
                    f"  Active Pw:Hr Decoupling ({format_mmss(dec['main_sec'])}): "
                    f"{dec['decoupling_pct']:+.2f}% "
                    f"(1st {dec['np1']:.1f}W/{dec['hr1']:.1f}bpm EF={dec['ef1']:.3f} -> "
                    f"2nd {dec['np2']:.1f}W/{dec['hr2']:.1f}bpm EF={dec['ef2']:.3f})"
                )

            ss_eval = ev["ss_eval"]
            if isinstance(ss_eval, dict):
                rep_dec = ss_eval["rep_decoupling_pct"]
                rep_dec_str = f"{rep_dec:+.2f}%" if rep_dec is not None else "n/a"
                print(
                    f"  Sweet Spot Work-Rep Decoupling (Reps 1-2 vs last 2): {rep_dec_str} | "
                    f"Work EF: {ss_eval['work_ef']:.3f}"
                )

            print(
                f"  {'Lap':>3} {'Section Role':<16} {'Time':>8} {'NP':>4} {'AvgP':>4} {'PZ':>3} "
                f"{'AvgHR':>5} {'MaxHR':>5} {'HRZ':>3} {'Cad':>4} {'EF':>6} {'IntraPw:Hr':>10}"
            )
            for lap in ride.laps:
                np_str = f"{lap.np_watts:.0f}" if lap.np_watts is not None else "--"
                ap_str = f"{lap.avg_power:.0f}" if lap.avg_power is not None else "--"
                hr_str = f"{lap.avg_hr:.0f}" if lap.avg_hr is not None else "--"
                mhr_str = f"{lap.max_hr:.0f}" if lap.max_hr is not None else "--"
                cad_str = f"{lap.avg_cadence:.0f}" if lap.avg_cadence is not None else "--"
                ef_str = f"{lap.efficiency_factor:.3f}" if lap.efficiency_factor is not None else "--"
                id_str = (
                    f"{lap.intra_decoupling_pct:+.2f}%"
                    if lap.intra_decoupling_pct is not None
                    and lap.section_role not in ("Cool Down", "Coast-down")
                    else "--"
                )
                print(
                    f"  {lap.lap_label:>3} {lap.section_role:<16} {format_mmss(lap.duration_sec):>8} "
                    f"{np_str:>4} {ap_str:>4} {power_zone(lap.effective_power, ftp):>3} "
                    f"{hr_str:>5} {mhr_str:>5} {hr_zone(lap.avg_hr, lthr):>3} "
                    f"{cad_str:>4} {ef_str:>6} {id_str:>10}"
                )

            cooldown_laps: list[LapRecord] = ev["cooldown_laps"]  # type: ignore[assignment]
            for cd in cooldown_laps:
                if cd.entry_hr is not None and cd.ending_hr is not None:
                    print(
                        f"  Cool Down (Lap {cd.lap_label}, {format_mmss(cd.duration_sec)} @ "
                        f"{cd.avg_power or 0:.0f}W): HR drop {cd.entry_hr:.0f} -> {cd.ending_hr:.0f} bpm "
                        f"({cd.ending_hr - cd.entry_hr:+.0f} bpm)"
                    )
                else:
                    print(
                        f"  Cool Down (Lap {cd.lap_label}, {format_mmss(cd.duration_sec)} @ "
                        f"{cd.avg_power or 0:.0f}W): Avg HR {cd.avg_hr or 0:.0f} bpm "
                        f"(Max {cd.max_hr or 0:.0f} bpm) [excluded from <{rec_hr_ceil} recovery flag]"
                    )

            label = f"{ride.ride_date or 'undated'} ({ride.file_path.name})"
            for flg in ev["z2_hr_flags"]:  # type: ignore[attr-defined]
                all_z2_flags.append(f"{label}: {flg}")
            for flg in ev["rec_hr_flags"]:  # type: ignore[attr-defined]
                all_rec_flags.append(f"{label}: {flg}")
            for chk in ev["late_z2_checks"]:  # type: ignore[attr-defined]
                all_late_z2.append((label, chk))
            if isinstance(ss_eval, dict):
                all_ss_benchmarks.append((label, ss_eval))

    # 3. Trailing 7-Day (Wed-Tue) Review
    print_weekly_section(
        wed_tue_summaries,
        week_ending=week_ending,
        latest_workout_date=latest_workout_date,
    )

    # 4. Consolidated Zone Compliance, Readiness & Progression Benchmarks
    print("\n" + "=" * 96)
    print("4. ZONE COMPLIANCE, READINESS & PROGRESSION BENCHMARKS")
    print("=" * 96)

    print("\n[Readiness Alerts] Morning RHR >= 48 bpm or HRV < 40 ms on Ride Days:")
    if all_readiness_flags:
        for item in all_readiness_flags:
            print(f"  - {item}")
    else:
        print("  - None.")

    print(f"\n[Flag Check 1] Active Zone 2 Laps Exceeding {z2_hr_ceil} bpm (Cooldowns/Valleys Excluded):")
    if all_z2_flags:
        for item in all_z2_flags:
            print(f"  - {item}")
    else:
        print("  - None.")

    print(f"\n[Flag Check 2] Recovery Spins Exceeding {rec_hr_ceil} bpm (Cooldowns Excluded):")
    if all_rec_flags:
        for item in all_rec_flags:
            print(f"  - {item}")
    else:
        print("  - None.")

    print(
        f"\n[Progression Benchmark 1] Late-Ride 95-105 W Endurance Block "
        f"(< {LATE_Z2_HR_BENCHMARK} bpm & < {LATE_Z2_DECOUPLING_MAX:.1f}% drift):"
    )
    if all_late_z2:
        for label, chk in all_late_z2:
            tag = "95-105W target" if chk["exact_95w"] else "90W bridge/near-target"
            dec = chk.get("decoupling")
            dec_str = f", drift {dec:+.2f}%" if dec is not None else ""
            if chk["exact_95w"]:
                status = (
                    f"PASS (<{LATE_Z2_HR_BENCHMARK} bpm & <{LATE_Z2_DECOUPLING_MAX:.1f}% drift: ready for +3-5 W)"
                    if chk["passed"]
                    else f"HOLD ({chk['hr']:.0f} bpm{dec_str})"
                )
            else:
                status = (
                    f"HEADROOM (<{LATE_Z2_HR_BENCHMARK} bpm: ready for 95-100W)"
                    if chk["passed"]
                    else "HOLD"
                )
            print(
                f"  - {label} Lap {chk['lap']} ({chk['duration']}): "
                f"{chk['power']:.0f} W -> {chk['hr']:.0f} bpm{dec_str} [{tag}: {status}]"
            )
    else:
        print("  - No qualifying late-ride >=88 W endurance blocks found.")

    print("\n[Progression Benchmark 2] Sweet Spot Reps 4-5 (< 125 bpm bump +5W / target 126-132 / > 133 bpm lower):")
    if all_ss_benchmarks:
        for label, ss_eval in all_ss_benchmarks:
            reps_4_5 = ss_eval["reps_4_5"]
            if ss_eval["reps_4_5_passed"]:
                status = "PASS (<125 bpm: bump +5 W next Tue)"
            elif ss_eval["reps_4_5_too_high"]:
                status = "STEP DOWN (>133 bpm)"
            else:
                status = "HOLD (125-133 bpm; target 126-132 bpm)"
            rep_summary = ", ".join(
                f"Rep {r['rep']} (Lap {r['lap']}): {r['np']:.0f}W @ {r['hr']:.0f} bpm"
                for r in reps_4_5
            )
            print(f"  - {label}: {rep_summary} -> [{status}]")
    else:
        print("  - No Sweet Spot interval sessions found.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Analyze TrainingPeaks workouts_*.csv, metrics_*.csv, FIT, and activity_*.csv exports."
    )
    parser.add_argument(
        "--exports-dir",
        type=Path,
        default=Path("exports"),
        help="Path to exports directory (default: exports)",
    )
    parser.add_argument(
        "--ftp",
        type=float,
        default=DEFAULT_FTP,
        help=f"Working FTP in watts (default: {DEFAULT_FTP})",
    )
    parser.add_argument(
        "--lthr",
        type=float,
        default=DEFAULT_LTHR,
        help=f"Lactate threshold HR in bpm (default: {DEFAULT_LTHR})",
    )
    parser.add_argument(
        "--weekly",
        action="store_true",
        help="Print only the trailing 7-day (Wed-Tue) weekly review and benchmark comparison",
    )
    parser.add_argument(
        "--week-ending",
        type=str,
        default=None,
        help="Target Tuesday date (YYYY-MM-DD) for the trailing 7-day Wed-Tue review",
    )
    args = parser.parse_args()

    metrics_by_day = load_metrics(args.exports_dir)
    workouts, skipped_uncompleted = load_workouts(args.exports_dir, metrics_by_day)
    rides = load_fit_rides(args.exports_dir) + load_activity_csvs(args.exports_dir)
    match_rides_to_workouts(rides, workouts, metrics_by_day)
    print_report(
        workouts=workouts,
        skipped_uncompleted=skipped_uncompleted,
        rides=rides,
        metrics_by_day=metrics_by_day,
        ftp=args.ftp,
        lthr=args.lthr,
        weekly_only=args.weekly,
        week_ending=args.week_ending,
    )


if __name__ == "__main__":
    main()
