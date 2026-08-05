# -*- coding: utf-8 -*-
"""Multi-source analysis: HRV (Welltory) by time of day, cross-referenced with
the Samsung evening-peak finding. HRV depressed + HR/stress elevated together =
high sympathetic (autonomic) load, not just psychological.
"""
import csv
import datetime as dt
import statistics
from collections import defaultdict
from pathlib import Path

IMPORT = Path(r"D:\SecondBrain\MirrorMind\import")


def load(glob):
    rows = []
    for p in sorted(IMPORT.glob(glob)):
        with open(p, newline="", encoding="utf-8") as f:
            rows.extend(csv.DictReader(f))
    return rows


def fnum(v):
    try:
        return float(v)
    except Exception:
        return None


def by_hour(rows, field, key=lambda t, r: True):
    buckets = defaultdict(list)
    valid = []
    for r in rows:
        v = fnum(r.get(field))
        if v is None:
            continue
        try:
            h = dt.datetime.fromisoformat(r["ts"]).hour
        except Exception:
            continue
        if not key(h, r):
            continue
        buckets[h].append(v)
        valid.append(v)
    return buckets


def main():
    well = load("biometrics_welltory_*.csv")
    sam = load("biometrics_samsung_*.csv")

    well_hrv = by_hour(well, "hrv")
    well_hr = by_hour(well, "hr")
    well_stress = by_hour(well, "stress")
    sam_stress = by_hour(sam, "stress")
    sam_hr = by_hour(sam, "hr")

    print("=== Welltory HRV (rmssd) by hour of day ===")
    print("(lower HRV = higher sympathetic/autonomic load)")
    for h in sorted(well_hrv):
        vals = well_hrv[h]
        print(f"  {h:02d}:00  HRV={statistics.median(vals):5.1f}ms  (n={len(vals)})  "
              f"{'◀ low' if statistics.median(vals) < 40 else ''}")

    print("\n=== Evening window (17:00-22:00) — all sources ===")
    ev = lambda b: {h: v for h, v in b.items() if 17 <= h <= 22}
    def avg(b):
        vs = [x for v in b.values() for x in v]
        return statistics.median(vs) if vs else None
    print(f"  WELLTORY afternoon(10-14): HRV={avg({h:v for h,v in well_hrv.items() if 10<=h<=14}):.0f}ms")
    print(f"  WELLTORY evening(17-22):  HRV={avg(ev(well_hrv)):.0f}ms")
    print(f"  WELLTORY evening HR:      {avg(ev(well_hr)):.0f} bpm | stress: {avg(ev(well_stress)):.0f}")
    print(f"  SAMSUNG  evening HR:      {avg(ev(sam_hr)):.0f} bpm | stress: {avg(ev(sam_stress)):.0f}")

    # HRV-HR inverse correlation (autonomic marker)
    both = [(fnum(r["hrv"]), fnum(r["hr"])) for r in well if r["hrv"] and r["hr"]]
    both = [(h, hr) for h, hr in both if h and hr]
    if len(both) >= 10:
        import math
        n = len(both)
        mx, my = sum(x for x, _ in both) / n, sum(y for _, y in both) / n
        num = sum((x - mx) * (y - my) for x, y in both)
        den = math.sqrt(sum((x - mx) ** 2 for x, _ in both) * sum((y - my) ** 2 for _, y in both))
        r = num / den if den else 0
        print(f"\n  HRV-HR correlation (Welltory): r={r:+.3f} (n={n}) — negative = expected autonomic coupling")

    # stress vs HRV
    both2 = [(fnum(r["hrv"]), fnum(r["stress"])) for r in well if r["hrv"] and r["stress"]]
    both2 = [(h, s) for h, s in both2 if h and s]
    if len(both2) >= 10:
        import math
        n = len(both2)
        mx, my = sum(x for x, _ in both2) / n, sum(y for _, y in both2) / n
        num = sum((x - mx) * (y - my) for x, y in both2)
        den = math.sqrt(sum((x - mx) ** 2 for x, _ in both2) * sum((y - my) ** 2 for _, y in both2))
        r = num / den if den else 0
        print(f"  HRV-stress correlation (Welltory): r={r:+.3f} (n={n}) — negative = stress lowers HRV")


if __name__ == "__main__":
    main()
