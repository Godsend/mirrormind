#!/usr/bin/env python3
"""MirrorMind journal — log events/reactions/predictions with minimal friction.

Usage:
    python mirror_journal.py log --type reaction --valence -2 "snapped at Brit over nothing"
    python mirror_journal.py log --type prediction "expected api to 429 again"
    python mirror_journal.py today
    python mirror_journal.py dump            # all entries CSV

Writes to import/journal_YYYYMMDD.csv (normalized) AND appends to journal.md
(human-readable). The CSV is what the correlation engine reads.
"""

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

BASE = Path(r"D:\SecondBrain\MirrorMind")
OUT = BASE / "import"
MD = BASE / "journal.md"
OUT.mkdir(parents=True, exist_ok=True)

TYPES = ("event", "reaction", "prediction", "impulse", "decision")
FIELDS = ["ts", "type", "valence", "expected", "actual", "prediction_error",
          "context", "tags", "source"]


def _today_csv() -> Path:
    return OUT / f"journal_{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d')}.csv"


def _ensure_header(p: Path) -> None:
    if not p.exists():
        with open(p, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(FIELDS)


def log_entry(etype: str, context: str, valence: int = 0, expected: str = "",
              actual: str = "", tags: str = "", source: str = "manual") -> None:
    ts = dt.datetime.now(dt.timezone.utc).isoformat()
    # crude prediction_error from expected/actual presence + valence
    pe = 0
    if expected and actual and expected.lower() != actual.lower():
        pe = 1
    if valence < 0:
        pe += 0.5

    p = _today_csv()
    _ensure_header(p)
    with open(p, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([ts, etype, valence, expected, actual, pe,
                                context, tags, source])

    # append human-readable
    with open(MD, "a", encoding="utf-8") as f:
        when = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        f.write(f"\n## {when} [{etype}]\n{context}\n")
        if expected:
            f.write(f"expected: {expected}\n")
        if actual:
            f.write(f"actual: {actual}\n")
        if tags:
            f.write(f"tags: {tags}\n")
        f.write(f"valence: {valence:+d}  source: {source}\n")
    print(f"logged [{etype}] {ts}")


def dump() -> None:
    rows = []
    for p in sorted(OUT.glob("journal_*.csv")):
        with open(p, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows.append(row)
    if not rows:
        print("no journal entries yet")
        return
    w = csv.DictWriter(sys.stdout, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)


def today() -> None:
    p = _today_csv()
    if not p.exists():
        print("no entries today")
        return
    with open(p, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            print(f"  [{row['type']:>10}] v={row['valence']:>2}  {row['context'][:80]}")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    lp = sub.add_parser("log")
    lp.add_argument("--type", choices=TYPES, default="event")
    lp.add_argument("--valence", type=int, default=0, help="-3..+3")
    lp.add_argument("--expected", default="")
    lp.add_argument("--actual", default="")
    lp.add_argument("--tags", default="")
    lp.add_argument("--source", default="manual")
    lp.add_argument("context")

    sub.add_parser("today")
    sub.add_parser("dump")
    args = ap.parse_args()

    if args.cmd == "log":
        log_entry(args.type, args.context, args.valence, args.expected,
                  args.actual, args.tags, args.source)
    elif args.cmd == "today":
        today()
    elif args.cmd == "dump":
        dump()
    return 0


if __name__ == "__main__":
    sys.exit(main())
