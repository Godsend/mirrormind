#!/usr/bin/env python3
"""MirrorMind correlation engine — find what your body was doing around events.

Reads normalized biometrics + journal CSVs, builds time-window features around
each journal entry (hr/hrv/stress means & trends, last-night sleep, time of day),
then tests whether reaction-type entries cluster differently from the baseline.

Usage:
    python mirror_correlate.py --window 30
    python mirror_correlate.py --baseline-only
    python mirror_correlate.py --report         # write reports/digest_weekly.md

Output: plain-language findings + the numbers behind them. No judgment.
"""

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

BASE = Path(r"D:\SecondBrain\MirrorMind")
IMPORT = BASE / "import"
REPORTS = BASE / "reports"


def load_csv(p: Path) -> list:
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_ts(s: str) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def load_biometrics() -> list:
    rows = []
    for p in sorted(IMPORT.glob("biometrics_*.csv")):
        rows.extend(load_csv(p))
    return rows


def load_journal() -> list:
    rows = []
    for p in sorted(IMPORT.glob("journal_*.csv")):
        rows.extend(load_csv(p))
    return rows


def fnum(v):
    try:
        f = float(v)
        return f if f == f else None
    except Exception:
        return None


def build_series(bio: list) -> tuple:
    """Sort biometrics by ts; return (times, hr, hrv, stress)."""
    parsed = []
    for r in bio:
        t = parse_ts(r.get("ts", ""))
        if not t:
            continue
        parsed.append((t, fnum(r.get("hr")), fnum(r.get("hrv")), fnum(r.get("stress"))))
    parsed.sort(key=lambda x: x[0])
    times = [p[0] for p in parsed]
    hrs = [p[1] for p in parsed]
    hrvs = [p[2] for p in parsed]
    stresses = [p[3] for p in parsed]
    return times, hrs, hrvs, stresses


def window_stats(times, vals, center: dt.datetime, window_min: int) -> dict:
    """Mean/trend of a series within ±window of center."""
    lo = center - dt.timedelta(minutes=window_min)
    hi = center + dt.timedelta(minutes=window_min)
    pts = [(t, v) for t, v in zip(times, vals) if v is not None and lo <= t <= hi]
    if not pts:
        return {"mean": None, "trend": None, "n": 0}
    vals_list = [v for _, v in pts]
    mean = statistics.mean(vals_list)
    # trend: slope of last 1/3 vs first 1/3
    third = max(1, len(pts) // 3)
    first = statistics.mean(vals_list[:third])
    last = statistics.mean(vals_list[-third:])
    return {"mean": round(mean, 1), "trend": round(last - first, 1), "n": len(pts)}


def baseline(times, vals) -> dict:
    clean = [v for v in vals if v is not None]
    if not clean:
        return {"mean": None, "p25": None, "p75": None, "n": 0}
    s = sorted(clean)
    def pct(p):
        return s[min(len(s) - 1, int(len(s) * p))]
    return {"mean": round(statistics.mean(clean), 1),
            "p25": round(pct(0.25), 1), "p75": round(pct(0.75), 1), "n": len(clean)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int, default=30, help="minutes each side of event")
    ap.add_argument("--baseline-only", action="store_true")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    bio = load_biometrics()
    journal = load_journal()
    if not bio:
        print("No biometrics imported yet. Run mirror_import.py first.")
        return 1
    if not journal:
        print("No journal entries yet. Run mirror_journal.py log ...")
        return 0

    times, hrs, hrvs, stresses = build_series(bio)
    print(f"biometrics: {len(times)} samples | journal: {len(journal)} entries\n")

    base_hr = baseline(times, hrs)
    base_hrv = baseline(times, hrvs)
    base_stress = baseline(times, stresses)
    if args.baseline_only:
        print(f"BASELINE hr={base_hr} hrv={base_hrv} stress={base_stress}")
        return 0

    findings = []
    reactions = [j for j in journal if j.get("type") in ("reaction", "impulse")]
    non_react = [j for j in journal if j.get("type") not in ("reaction", "impulse")]
    print(f"reaction/impulse entries: {len(reactions)} | others: {len(non_react)}")

    if reactions and len(non_react) >= 3:
        def avg(field, entries):
            vals = []
            for j in entries:
                t = parse_ts(j.get("ts", ""))
                if not t:
                    continue
                if field == "hr":
                    ws = window_stats(times, hrs, t, args.window)
                elif field == "hrv":
                    ws = window_stats(times, hrvs, t, args.window)
                else:
                    ws = window_stats(times, stresses, t, args.window)
                if ws.get("mean") is not None:
                    vals.append(ws["mean"])
            return statistics.mean(vals) if vals else None

        r_hr = avg("hr", reactions)
        n_hr = avg("hr", non_react)
        r_hrv = avg("hrv", reactions)
        n_hrv = avg("hrv", non_react)
        r_stress = avg("stress", reactions)
        n_stress = avg("stress", non_react)

        print(f"\n  {'metric':>8} {'reactions':>10} {'others':>10} {'baseline':>10}")
        print(f"  {'hr':>8} {str(r_hr):>10} {str(n_hr):>10} {str(base_hr['mean']):>10}")
        print(f"  {'hrv':>8} {str(r_hrv):>10} {str(n_hrv):>10} {str(base_hrv['mean']):>10}")
        print(f"  {'stress':>8} {str(r_stress):>10} {str(n_stress):>10} {str(base_stress['mean']):>10}")

        if r_hr and n_hr and r_hr - n_hr > 5:
            findings.append(f"Reaction entries occur at elevated HR (+{r_hr - n_hr:.0f} bpm vs other entries).")
        if r_hrv and n_hrv and n_hrv - r_hrv > 5:
            findings.append(f"Reaction entries occur at depressed HRV (-{n_hrv - r_hrv:.0f} ms vs other entries) — suggests physiological stress state.")
        if r_stress and n_stress and r_stress - n_stress > 8:
            findings.append(f"Reaction entries occur at elevated stress score (+{r_stress - n_stress:.0f}).")

    # tag-level clustering
    tag_buckets = {}
    for j in journal:
        for tag in (j.get("tags") or "").split(","):
            tag = tag.strip()
            if not tag:
                continue
            tag_buckets.setdefault(tag, []).append(j)
    if tag_buckets:
        print("\n  tag frequency:")
        for tag, entries in sorted(tag_buckets.items(), key=lambda kv: -len(kv[1]))[:8]:
            print(f"    {tag}: {len(entries)}")
        for tag, entries in list(tag_buckets.items())[:5]:
            if len(entries) >= 2:
                hr_vals = []
                for j in entries:
                    t = parse_ts(j.get("ts", ""))
                    if not t:
                        continue
                    ws = window_stats(times, hrs, t, args.window)
                    if ws.get("mean") is not None:
                        hr_vals.append(ws["mean"])
                if hr_vals:
                    m = statistics.mean(hr_vals)
                    delta = m - (base_hr["mean"] or 0)
                    findings.append(f"[{tag}] ({len(entries)} entries): mean window HR {m:.0f} ({delta:+.0f} vs baseline).")

    print()
    if findings:
        print("FINDINGS:")
        for f in findings:
            print(f"  - {f}")
    else:
        print("No strong correlations yet — need more data or wider windows.")

    if args.report:
        REPORTS.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y-%m-%d")
        rep = REPORTS / f"digest_{stamp}.md"
        lines = [f"# MirrorMind digest — {stamp}", ""]
        lines.append(f"biometrics: {len(times)} | journal: {len(journal)} | window ±{args.window}m")
        lines.append("")
        lines.append("## Findings")
        if findings:
            lines += [f"- {f}" for f in findings]
        else:
            lines.append("- none yet — keep logging")
        lines.append("")
        lines.append(f"baseline: hr {base_hr} | hrv {base_hrv} | stress {base_stress}")
        rep.write_text("\n".join(lines), encoding="utf-8")
        print(f"\nreport -> {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
