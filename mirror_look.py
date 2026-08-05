# -*- coding: utf-8 -*-
"""MirrorMind first-look analysis on real Samsung data.
Prints baseline stats + time-of-day patterns for HR, stress, sleep.
"""
import csv
import datetime as dt
import statistics
from collections import defaultdict
from pathlib import Path

IMPORT = Path(r"D:\SecondBrain\MirrorMind\import")


def load_latest_biometrics():
    files = sorted(IMPORT.glob("biometrics_*.csv"))
    if not files:
        return []
    with open(files[-1], newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(v):
    try:
        return float(v)
    except Exception:
        return None


def main():
    rows = load_latest_biometrics()
    if not rows:
        print("no biometrics")
        return

    hrs = [(r["ts"], fnum(r["hr"])) for r in rows if r["hr"]]
    stresses = [(r["ts"], fnum(r["stress"])) for r in rows if r["stress"]]
    sleeps = [(r["ts"], r["sleep_stage"]) for r in rows if r["sleep_stage"]]

    print(f"rows: {len(rows)} | hr: {len(hrs)} | stress: {len(stresses)} | sleep: {len(sleeps)}\n")

    # HR basics
    hr_vals = [v for _, v in hrs if v]
    if hr_vals:
        print(f"HR  min={min(hr_vals):.0f} p25={statistics.quantiles(hr_vals, n=4)[0]:.0f} "
              f"median={statistics.median(hr_vals):.0f} p75={statistics.quantiles(hr_vals, n=4)[2]:.0f} "
              f"max={max(hr_vals):.0f}  mean={statistics.mean(hr_vals):.0f}")
        # HR by hour
        by_hour = defaultdict(list)
        for ts, v in hrs:
            if v:
                by_hour[dt.datetime.fromisoformat(ts).hour].append(v)
        print("\nHR by hour of day (mean):")
        for h in sorted(by_hour):
            print(f"  {h:02d}:00  {statistics.mean(by_hour[h]):6.1f} bpm  (n={len(by_hour[h])})")

    # Stress basics
    st_vals = [v for _, v in stresses if v]
    if st_vals:
        print(f"\nSTRESS  min={min(st_vals):.0f} median={statistics.median(st_vals):.0f} "
              f"max={max(st_vals):.0f}  mean={statistics.mean(st_vals):.0f}")
        by_hour = defaultdict(list)
        for ts, v in stresses:
            if v:
                by_hour[dt.datetime.fromisoformat(ts).hour].append(v)
        print("Stress by hour of day (mean):")
        for h in sorted(by_hour):
            print(f"  {h:02d}:00  {statistics.mean(by_hour[h]):6.1f}  (n={len(by_hour[h])})")

    # Sleep stage distribution (numeric codes -> labels)
    stage_names = {"40001": "awake", "40002": "light", "40003": "deep", "40004": "REM"}
    if sleeps:
        dist = defaultdict(int)
        for _, s in sleeps:
            dist[s] += 1
        print("\nSLEEP stage distribution (May-Aug):")
        total = len(sleeps)
        for code, n in sorted(dist.items(), key=lambda kv: -kv[1]):
            label = stage_names.get(code, code)
            print(f"  {label:<6} ({code})  {n:>5} samples  {100*n/total:4.1f}%")
        # nights: group by date of start_time, count stages per night
        nights = defaultdict(lambda: defaultdict(int))
        for ts, s in sleeps:
            d = dt.datetime.fromisoformat(ts).date()
            nights[d][s] += 1
        print(f"\n  nights with sleep data: {len(nights)}")

    # HR-stress co-occurrence: sample where both exist same minute-ish (same row)
    both = [r for r in rows if r["hr"] and r["stress"]]
    if len(both) >= 5:
        h = [fnum(r["hr"]) for r in both]
        s = [fnum(r["stress"]) for r in both]
        # correlation (pearson)
        import math
        n = len(h)
        mx, my = sum(h)/n, sum(s)/n
        num = sum((h[i]-mx)*(s[i]-my) for i in range(n))
        den = math.sqrt(sum((x-mx)**2 for x in h) * sum((y-my)**2 for y in s))
        r = num/den if den else 0
        print(f"\nHR-stress same-sample correlation: r={r:+.3f} (n={n})")


if __name__ == "__main__":
    main()
