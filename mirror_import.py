#!/usr/bin/env python3
"""MirrorMind import engine — normalize smartwatch exports to a common schema.

Usage:
    python mirror_import.py --device fitbit   path/to/export/dir
    python mirror_import.py --device garmin   path/to/daily-summary.csv
    python mirror_import.py --device apple    path/to/export.xml
    python mirror_import.py --device whoop    path/to/csv
    python mirror_import.py --device csv      --hr-col bpm --ts-col time file.csv

Writes normalized biometrics to D:/SecondBrain/MirrorMind/import/biometrics_<device>_<date>.csv
Dedupes via state/import_state.json (checks raw file hash — re-importing the same
file is a no-op; new files append).

Output schema (all devices):
    ts (ISO8601 UTC), hr (bpm), hrv (ms), stress (0-100), sleep_stage,
    skin_temp (C), source (device), raw_id (dedupe)
"""

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

BASE = Path(r"D:\SecondBrain\MirrorMind")
RAW = BASE / "raw"
OUT = BASE / "import"
STATE = BASE / "state" / "import_state.json"
STATE.parent.mkdir(parents=True, exist_ok=True)

SLEEP_STAGES = {"deep": "deep", "light": "light", "rem": "rem", "awake": "awake"}


def file_hash(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text())
        except Exception:
            pass
    return {"imported_files": {}}


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, indent=2))


def mark_imported(st: dict, path: Path) -> None:
    st["imported_files"][str(path)] = {
        "sha256": file_hash(path),
        "imported_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    save_state(st)


def already_imported(st: dict, path: Path) -> bool:
    rec = st["imported_files"].get(str(path))
    return bool(rec) and rec.get("sha256") == file_hash(path)


def parse_ts(s: str) -> str:
    """Parse common timestamp formats to ISO8601 UTC."""
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            d = dt.datetime.strptime(s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d.astimezone(dt.timezone.utc).isoformat()
        except ValueError:
            continue
    # date only -> midnight
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            d = dt.datetime.strptime(s, fmt)
            return d.replace(tzinfo=dt.timezone.utc).isoformat()
        except ValueError:
            continue
    return s  # leave as-is, will be flagged


def to_float(v):
    try:
        f = float(str(v).strip().replace(",", ""))
        return f if f == f else None  # NaN -> None
    except Exception:
        return None


def _emit(out: dict, ts: str, hr=None, hrv=None, stress=None, stage=None,
          temp=None, source="generic", raw_id=None) -> None:
    out["ts"].append(ts)
    out["hr"].append(hr)
    out["hrv"].append(hrv)
    out["stress"].append(stress)
    out["sleep_stage"].append(stage)
    out["skin_temp"].append(temp)
    out["source"].append(source)
    out["raw_id"].append(raw_id or ts)


def new_bucket() -> dict:
    return {k: [] for k in ("ts", "hr", "hrv", "stress", "sleep_stage", "skin_temp", "source", "raw_id")}


# ---------------- device converters ----------------

def import_fitbit(paths, source="fitbit") -> dict:
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() == ".json":
            data = json.loads(p.read_text())
            for rec in (data if isinstance(data, list) else data.get("activities-heart", [])):
                ts = rec.get("dateTime")
                for minute in rec.get("value", {}).get("heartRateZones", []):
                    pass
                if rec.get("value", {}).get("restingHeartRate"):
                    _emit(out, f"{ts}T00:00:00", hr=rec["value"]["restingHeartRate"],
                          source=source, raw_id=f"{p.name}:{ts}")
        elif p.suffix.lower() == ".csv":
            with open(p, newline="", encoding="utf-8", errors="replace") as f:
                for row in csv.DictReader(f):
                    ts = row.get("Time") or row.get("time") or row.get("dateTime") or row.get("Date")
                    hr = row.get("Heart Rate") or row.get("heart_rate") or row.get("Value")
                    if ts and hr:
                        _emit(out, parse_ts(ts), hr=to_float(hr), source=source, raw_id=f"{p.name}:{ts}")
    return out


def import_garmin(paths, source="garmin") -> dict:
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".csv":
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                ts = row.get("timestamp") or row.get("Timestamp") or row.get("time")
                hr = row.get("heart_rate") or row.get("heartRate") or row.get("HR")
                hrv = row.get("hrv") or row.get("HRV") or row.get("rmssd")
                stress = row.get("stress_level") or row.get("Stress") or row.get("stress")
                stage = row.get("sleep_stage") or row.get("Sleep Stage") or row.get("stage")
                temp = row.get("skin_temp") or row.get("Skin Temp") or row.get("temperature")
                if ts:
                    _emit(out, parse_ts(ts), hr=to_float(hr), hrv=to_float(hrv),
                          stress=to_float(stress),
                          stage=(stage or "").lower() if stage else None,
                          temp=to_float(temp), source=source, raw_id=f"{p.name}:{ts}")
    return out


def import_apple(paths, source="apple") -> dict:
    """Apple Health export.xml — parse HeartRate, HRV, SleepAnalysis records."""
    import xml.etree.ElementTree as ET
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".xml":
            continue
        for event, elem in ET.iterparse(p):
            if elem.tag == "Record":
                rtype = elem.get("type", "")
                ts = elem.get("startDate") or elem.get("endDate")
                val = elem.get("value")
                if not ts or not val:
                    elem.clear()
                    continue
                if "HeartRate" in rtype:
                    _emit(out, parse_ts(ts), hr=to_float(val), source=source, raw_id=f"{p.name}:{ts}")
                elif "HeartRateVariability" in rtype:
                    _emit(out, parse_ts(ts), hrv=to_float(val), source=source, raw_id=f"{p.name}:{ts}")
                elif "SleepAnalysis" in rtype:
                    stage = "awake" if "Awake" in val else ("deep" if "core" in val.lower() else "light")
                    _emit(out, parse_ts(ts), stage=stage, source=source, raw_id=f"{p.name}:{ts}")
                elem.clear()
    return out


def import_whoop(paths, source="whoop") -> dict:
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".csv":
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                ts = row.get("timestamp") or row.get("time") or row.get("Date")
                hr = row.get("heart_rate") or row.get("HR") or row.get("heartRate")
                hrv = row.get("hrv") or row.get("HRV")
                stress = row.get("strain") or row.get("recovery")
                if ts:
                    _emit(out, parse_ts(ts), hr=to_float(hr), hrv=to_float(hrv),
                          stress=to_float(stress), source=source, raw_id=f"{p.name}:{ts}")
    return out


def import_samsung(paths, source="samsung") -> dict:
    """Samsung Health 'Download personal data' ZIP -> CSV files.

    Files are named com.samsung.health.<metric>.<ts>.csv / com.samsung.shealth.<metric>...
    with the real header on ROW 2 (row 1 is "metric,version,count") and fully-qualified
    column names. Metrics:
      tracker.heart_rate : com.samsung.health.heart_rate.start_time + .heart_rate
      health.hrv         : start_time + (binning_data JSON holds HRV values)
      shealth.stress     : start_time + score
      health.sleep_stage : start_time + stage (numeric codes: 40001 awake? see mapping)
    """
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".csv":
            continue
        name = p.name
        with open(p, newline="", encoding="utf-8-sig", errors="replace") as f:
            try:
                raw = list(csv.reader(f))
            except Exception:
                continue
            if len(raw) < 2:
                continue
            # Raw export: row 1 is metadata ("metric,version,count"), row 2 is the real
            # header. Normalized sample files: row 0 IS the header. Detect by checking
            # whether the first row contains known header column names.
            if any(k in "".join(raw[0]) for k in ("start_time", "heart_rate", "stage", "score", "update_time")):
                header = raw[0]
                body = raw[1:]
            else:
                header = raw[1]
                body = raw[2:]
            # Data rows may have a trailing empty field (Samsung quirk) — pad/trim to header.
            rows = []
            for r in body:
                if len(r) < len(header):
                    r = r + [""] * (len(header) - len(r))
                elif len(r) > len(header):
                    r = r[: len(header)]
                rows.append(dict(zip(header, r)))
            if not rows:
                continue
            # Dispatch on columns present, not filename — sample files use short names.
            cols = rows[0].keys()
            hr_col = next((c for c in ("com.samsung.health.heart_rate.heart_rate", "heart_rate", "hr") if c in cols), None)
            stress_col = next((c for c in ("score", "stress") if c in cols), None)
            stage_col = next((c for c in ("stage", "sleep_stage") if c in cols), None)
            ts_col = next((c for c in ("com.samsung.health.heart_rate.start_time", "start_time") if c in cols), None)
            if not ts_col:
                continue
            for row in rows:
                ts = row.get(ts_col)
                if not ts:
                    continue
                if hr_col and row.get(hr_col):
                    _emit(out, parse_ts(ts), hr=to_float(row[hr_col]), source=source,
                          raw_id=f"{name}:{ts}:{row[hr_col]}")
                if stress_col and row.get(stress_col):
                    _emit(out, parse_ts(ts), stress=to_float(row[stress_col]), source=source,
                          raw_id=f"{name}:{ts}")
                if stage_col and row.get(stage_col):
                    _emit(out, parse_ts(ts), stage=row[stage_col], source=source,
                          raw_id=f"{name}:{ts}")
    return out


def import_welltory_json(paths, source="welltory") -> dict:
    """Welltory rr.json export — the 'Download raw RR-intervals' payload.

    Each record: time_start, bpm, meanrr, rmssd, rmssd_score, sdnn, sd1, pnn50,
    hf, lf, vlf, cv, sns_tonus_percent, psns_tonus, stress_category,
    energy_category, productivity_percent, resilience, is_sleeping, time_of_day...
    Maps to our normalized schema: ts, hr (bpm), hrv (rmssd — the gold standard),
    plus stress (0-100 from arousal_percent if present).
    """
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".json":
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for rec in data:
            ts = rec.get("time_start")
            if not ts:
                continue
            hr = rec.get("bpm")
            hrv = rec.get("rmssd") or rec.get("rmssd_score")
            stress = rec.get("context_arousal_percent")
            stage = "sleep" if rec.get("is_sleeping") else None
            _emit(out, parse_ts(ts), hr=to_float(hr), hrv=to_float(hrv),
                  stress=to_float(stress), stage=stage, source=source,
                  raw_id=f"{p.name}:{rec.get('id', ts)}")
    return out


def import_welltory(paths, source="welltory") -> dict:
    """Welltory web-app exports (https://app.welltory.com).

    Two export shapes:
    1. 'Download raw RR-intervals' — one row per measurement: a timestamp/date
       column + a column holding an RR-interval sequence (JSON array of ms, or
       a comma/space-separated list). We map the FIRST RR interval to hrv-as-rr
       and the count to a stress proxy so the value registers (real HRV math
       comes later in the correlate stage).
    2. 'Full data export' CSV — columns like date, stress, energy, hrv, etc.
       Map whatever metric columns exist to our normalized fields.
    Handles both; skips rows that yield nothing.
    """
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".csv":
            continue
        with open(p, newline="", encoding="utf-8-sig", errors="replace") as f:
            try:
                rows = list(csv.DictReader(f))
            except Exception:
                continue
        if not rows:
            continue
        cols = rows[0].keys()

        # find a time-ish column
        ts_col = next((c for c in cols if c.strip().lower() in
                       ("date", "timestamp", "time", "created_at", "datetime.name", None)), None)
        # fallback: any col containing 'date'/'time'
        if not ts_col:
            ts_col = next((c for c in cols if "date" in c.lower() or "time" in c.lower()), None)
        if not ts_col:
            continue

        # metric columns
        hrv_col = next((c for c in cols if c.lower().strip() in
                        ("hrv", "rr", "rr_interval", "rr_intervals", "rmssd", "sdnn")), None)
        if not hrv_col:
            hrv_col = next((c for c in cols if c.lower().strip().startswith("rr")), None)
        stress_col = next((c for c in cols if c.lower().strip() in ("stress", "stress_level")), None)
        hr_col = next((c for c in cols if c.lower().strip() in ("hr", "heartrate", "pulse")), None)

        for row in rows:
            ts = row.get(ts_col) or ""
            if not ts:
                continue
            hrv = row.get(hrv_col) if hrv_col else None
            stress = row.get(stress_col) if stress_col else None
            hr = row.get(hr_col) if hr_col else None

            # If hrv value looks like a JSON/list of RR intervals, take the mean as a usable proxy
            hrv_num = to_float(hrv)
            if hrv and hrv_num is None:
                import re
                nums = re.findall(r"\d+(?:\.\d+)?", hrv)
                if nums:
                    vals = [float(x) for x in nums[:200]]
                    hrv_num = round(sum(vals[1:]) / max(1, len(vals) - 1), 1) if len(vals) > 1 else (vals[0] if vals else None)

            if hrv_num is not None or stress is not None or hr is not None:
                _emit(out, parse_ts(ts),
                      hr=to_float(hr), hrv=hrv_num, stress=to_float(stress),
                      source=source, raw_id=f"{p.name}:{ts}")
    return out


def import_csv_generic(paths, hr_col="hr", ts_col="timestamp", hrv_col=None,
                       stress_col=None, stage_col=None, temp_col=None, source="csv") -> dict:
    out = new_bucket()
    for p in paths:
        if p.suffix.lower() != ".csv":
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                ts = row.get(ts_col)
                if not ts:
                    continue
                _emit(out, parse_ts(ts),
                      hr=to_float(row.get(hr_col)) if hr_col in row else None,
                      hrv=to_float(row.get(hrv_col)) if hrv_col and hrv_col in row else None,
                      stress=to_float(row.get(stress_col)) if stress_col and stress_col in row else None,
                      stage=row.get(stage_col) if stage_col else None,
                      temp=to_float(row.get(temp_col)) if temp_col and temp_col in row else None,
                      source=source, raw_id=f"{p.name}:{ts}")
    return out


CONVERTERS = {
    "fitbit": import_fitbit,
    "garmin": import_garmin,
    "apple": import_apple,
    "whoop": import_whoop,
    "samsung": import_samsung,
    "welltory": import_welltory,
    "csv": None,  # handled specially with column args
}


def write_output(out: dict, device: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = OUT / f"biometrics_{device}_{stamp}.csv"
    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "hr", "hrv", "stress", "sleep_stage", "skin_temp", "source", "raw_id"])
        for i in range(len(out["ts"])):
            w.writerow([out[k][i] for k in ("ts", "hr", "hrv", "stress", "sleep_stage", "skin_temp", "source", "raw_id")])
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description="MirrorMind import")
    ap.add_argument("--device", required=True, choices=list(CONVERTERS) + ["csv"])
    ap.add_argument("paths", nargs="+", type=Path, help="files or dirs to import")
    ap.add_argument("--hr-col", default="hr")
    ap.add_argument("--ts-col", default="timestamp")
    ap.add_argument("--hrv-col", default=None)
    ap.add_argument("--stress-col", default=None)
    ap.add_argument("--stage-col", default=None)
    ap.add_argument("--temp-col", default=None)
    args = ap.parse_args()

    # expand dirs
    files = []
    for p in args.paths:
        if p.is_dir():
            files.extend(sorted(p.rglob("*")))
        elif p.exists():
            files.append(p)
    files = [p for p in files if p.is_file() and p.suffix.lower() in (".csv", ".json", ".xml")]

    st = load_state()
    fresh = [p for p in files if not already_imported(st, p)]
    if not fresh:
        print("No new files to import (all already in state).")
        return 0
    print(f"Importing {len(fresh)} new file(s) for device '{args.device}'...")

    if args.device == "csv":
        out = import_csv_generic(fresh, hr_col=args.hr_col, ts_col=args.ts_col,
                                 hrv_col=args.hrv_col, stress_col=args.stress_col,
                                 stage_col=args.stage_col, temp_col=args.temp_col)
    elif args.device == "welltory":
        # Welltory export can be JSON (rr.json) or CSV (web-app export) — pick per file.
        json_files = [p for p in fresh if p.suffix.lower() == ".json"]
        csv_files = [p for p in fresh if p.suffix.lower() == ".csv"]
        out = new_bucket()
        if json_files:
            j = import_welltory_json(json_files)
            for k in out:
                out[k].extend(j[k])
        if csv_files:
            c = import_welltory(csv_files)
            for k in out:
                out[k].extend(c[k])
    else:
        out = CONVERTERS[args.device](fresh)

    n = len(out["ts"])
    if n == 0:
        print("No rows parsed — check column names / format.")
        return 1

    dest = write_output(out, args.device)
    for p in fresh:
        mark_imported(st, p)
    print(f"Parsed {n} samples -> {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
