# -*- coding: utf-8 -*-
"""Extract a clean MirrorMind sample from the Samsung Health export.

Filters heart_rate / stress / sleep_stage to a target device (default: the
Galaxy Watch 5 Pro era device uuid) and a date window, writes normalized CSV
into the MirrorMind import dir via the samsung converter.

Usage:
    python samsung_sample.py --device mae7XRBfLG --since 2026-05-01
    python samsung_sample.py --list-devices        # show device ranges first
"""
import argparse
import csv
import sys
from pathlib import Path

EXPORT = Path(r"D:\SecondBrain\Gene\samsunghealth_geneyanenko_20260804202530")
MIRROR = Path(r"D:\SecondBrain\MirrorMind")
STAGING = MIRROR / "raw" / "smartwatch" / "samsung"
STAGING.mkdir(parents=True, exist_ok=True)

HR = EXPORT / "com.samsung.shealth.tracker.heart_rate.20260804202530.csv"
STRESS = EXPORT / "com.samsung.shealth.stress.20260804202530.csv"
SLEEP = EXPORT / "com.samsung.health.sleep_stage.20260804202530.csv"


def load(name: Path):
    with open(name, newline="", encoding="utf-8-sig", errors="replace") as f:
        raw = list(csv.reader(f))
    if any(k in "".join(raw[0]) for k in ("start_time", "heart_rate", "stage", "score", "update_time")):
        header = raw[0]
        body = raw[1:]
    else:
        header = raw[1]
        body = raw[2:]
    rows = []
    for r in body:
        if len(r) < len(header):
            r = r + [""] * (len(header) - len(r))
        elif len(r) > len(header):
            r = r[: len(header)]
        rows.append(dict(zip(header, r)))
    return header, rows


def list_devices():
    header, rows = load(HR)
    ti = header.index("com.samsung.health.heart_rate.start_time")
    di = header.index("com.samsung.health.heart_rate.deviceuuid")
    dev = {}
    for r in rows:
        du = r[header[di]] or "?"
        d = (r[header[ti]] or "")[:10]
        dev.setdefault(du, [d, d, 0])
        dev[du][2] += 1
        if d:
            dev[du][0] = min(dev[du][0], d)
            dev[du][1] = max(dev[du][1], d)
    print("device | first -> last | hr rows")
    for du, (a, b, n) in sorted(dev.items(), key=lambda kv: kv[1][0] or ""):
        print(f"  {du:<18} {a} -> {b}  ({n})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--device", default="mae7XRBfLG", help="device uuid to keep")
    ap.add_argument("--since", default="2026-05-01", help="keep rows >= this date")
    args = ap.parse_args()

    if args.list_devices:
        list_devices()
        return 0

    keep = args.device
    since = args.since
    files = []

    # Heart rate
    header, rows = load(HR)
    ti = header.index("com.samsung.health.heart_rate.start_time")
    hi = header.index("com.samsung.health.heart_rate.heart_rate")
    di = header.index("com.samsung.health.heart_rate.deviceuuid")
    kept = [r for r in rows if r[header[di]] == keep and (r[header[ti]] or "")[:10] >= since]
    if kept:
        p = STAGING / "samsung_hr_sample.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["start_time", "heart_rate", "deviceuuid"])
            for r in kept:
                w.writerow([r[header[ti]], r[header[hi]], r[header[di]]])
        files.append(p)
        print(f"heart_rate: {len(kept)} rows -> {p}")

    # Stress
    header, rows = load(STRESS)
    ti = header.index("start_time")
    si = header.index("score")
    di = header.index("deviceuuid")
    kept = [r for r in rows if r[header[di]] == keep and (r[header[ti]] or "")[:10] >= since]
    if kept:
        p = STAGING / "samsung_stress_sample.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["start_time", "score", "deviceuuid"])
            for r in kept:
                w.writerow([r[header[ti]], r[header[si]], r[header[di]]])
        files.append(p)
        print(f"stress: {len(kept)} rows -> {p}")

    # Sleep stage
    header, rows = load(SLEEP)
    ti = header.index("start_time")
    si = header.index("stage")
    di = header.index("deviceuuid")
    kept = [r for r in rows if r[header[di]] == keep and (r[header[ti]] or "")[:10] >= since]
    if kept:
        p = STAGING / "samsung_sleep_sample.csv"
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["start_time", "stage", "deviceuuid"])
            for r in kept:
                w.writerow([r[header[ti]], r[header[si]], r[header[di]]])
        files.append(p)
        print(f"sleep_stage: {len(kept)} rows -> {p}")

    if not files:
        print("No rows matched device+date window.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
