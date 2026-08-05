# MirrorMind — instrument the self, debug the operator

**"Grounded advice you give to your future self based on stated principles, held
accountable. The rest is just better data correlation and prediction."**

MirrorMind is a personal, privacy-first telemetry pipeline that correlates
physiological signals (heart rate, HRV, stress, sleep) with lived events, so
reactive behavior gets attributed to its *actual* cause instead of a
self-reported guess. It's the "trust but verify" principle pointed inward:
the sensors are the independent verifier, the human is the audited system.

It is not self-help. It is *instrumenting the self the way you'd instrument a
service* — telemetry, anomaly detection, root-cause analysis, no judgment.

## Pipeline

```
RAW ──► NORMALIZE ──► ALIGN ──► FEATURIZE ──► CORRELATE ──► DIGEST
  │         │           │           │             │            │
export   per-device  resample    window events  stat tests   LLM summary
files    converters  to 1-min    (event ± 30m)  + rules      for human
```

- `mirror_import.py` — device-agnostic smartwatch importers (Samsung, Fitbit,
  Garmin, Apple Health, Whoop, generic CSV). Normalizes to one schema,
  dedupes via state.
- `mirror_journal.py` — log events/reactions/predictions with minimal
  friction; appends CSV (for the engine) + markdown (for the human).
- `mirror_correlate.py` — builds time-window features around each journal
  entry, compares reaction windows vs baseline, emits findings + weekly digest.
- `samsung_sample.py` — extracts a clean device/date-window sample from a
  Samsung Health "Download personal data" export.

## Design principles

1. **Passive > active.** The mirror must not depend on journaling discipline.
   Telemetry arrives whether or not you write anything down.
2. **The inputs aren't you.** Sensors that can't be fooled by self-report are
   what make the mirror trustworthy.
3. **No moralizing.** The mirror reports mechanisms. The human decides.
4. **Keep the lessons, leave the trauma.** Raw logs are disposable once the
   durable facts are extracted.

## Live-trigger roadmap (stage 1.5)

Galaxy Watch 5 (Wear OS "Heart for Bluetooth") → BLE HR broadcast → phone-side
trigger (MacroDroid/Tasker) on HR delta spike → audio grab + auto-journal
entry. Full chain in `research/live-trigger.md`.

## Privacy

All processing is local. Health data is never uploaded; the only cloud
interaction is optional (raw device exports you choose to fetch). See
`research/hardware-roadmap.md` for the WiFi-radar and AR-glasses stages and
their explicit privacy tradeoffs.

## Status

- ✅ Base pipeline (import / journal / correlate) — tested end-to-end
- ✅ Samsung Health export converter — verified against real data (8,460 samples)
- ✅ First-look analysis on real HR/stress/sleep data (see `reports/`)
- ⬜ Live BLE trigger (Heart for Bluetooth + MacroDroid)
- ⬜ Welltory RR-interval HRV depth
- ⬜ Whisper STT on captured audio

## Device export quick reference (verified Aug 2026)

### Samsung Health (Galaxy Watch 5 Pro)
- **Phone:** Samsung Health app → hamburger/side panel → ⚙ Settings →
  **"Download personal data"** → sign in → Download → ZIP of CSVs.
- Key files: `com.samsung.shealth.tracker.heart_rate.<ts>.csv`
  (header on row 2! cols: `com.samsung.health.heart_rate.start_time`,
  `...heart_rate`), `com.samsung.shealth.stress.<ts>.csv` (`start_time`, `score`),
  `com.samsung.health.sleep_stage.<ts>.csv` (`start_time`, `stage` — numeric
  codes: 40001=awake, 40002=light, 40003=deep, 40004=REM).
- **Gotchas:** real header is row 2 (row 1 is `metric,version,count`);
  data rows have a trailing empty field (pad/trim); sample with
  `python samsung_sample.py --list-devices` then `--device <uuid> --since <date>`.
- Import: `python mirror_import.py --device samsung /path/to/csvs/`

### Welltory (HRV depth)
- **Web app** https://app.welltory.com → sign in with app email → Dashboard →
  pick chart (Stress/HRV) → time range → **"Download raw RR-intervals"**
  (best) or full CSV export.
- Import: `python mirror_import.py --device csv --ts-col <t> --hrv-col <rr> file.csv`

### DeepFit / TK27 (unknown-brand watch)
- **No clean export** — data is app-local (BP, lipids, urea, uric acid, ECG).
- Use for casual/trend metrics only; values are novelty-grade, not clinical.
- Log notable readings manually into the journal.

### Live HR trigger (stage 1.5)
- **"Heart for Bluetooth"** (Wear OS watch app) turns the Watch 5 into a
  standard BLE HR broadcaster (0x180D service) — local, no cloud.
- Phone side: MacroDroid/Tasker reads BLE HR → trigger on HR delta spike →
  capture audio + auto-journal entry. See `research/live-trigger.md`.

## First real findings (Aug 2026, 3-month Samsung sample)

- HR: median 72 bpm; lowest 10:00–13:00 (~61 bpm), **evening peak 18:00–20:00
  (~77 bpm)**.
- Stress: lowest 11:00–12:00 (19–23), **climbs steadily to a 19:00–20:00 peak
  (~40)** — the evening is the high-reactivity window.
- HR and stress move together (both dip midday, both crest at 19:00) — a
  genuine daily sympathetic-tone wave.
- Sleep: 60 nights; deep ~6% / light ~42% / REM ~11% / awake-tagged ~40%
  (awake % is inflated by per-minute tagging incl. normal arousals — the
  deep:light ratio is the real signal, not the absolute awake share).

*Schema v0.1 — expect churn. Built by a human, audited by its own mirror.*

## First real findings (Aug 2026, 3-month Samsung sample)

- HR: median 72 bpm; lowest 10:00–13:00 (~61 bpm), **evening peak 18:00–20:00
  (~77 bpm)**.
- Stress: lowest 11:00–12:00 (19–23), **climbs steadily to a 19:00–20:00 peak
  (~40)** — the evening is the high-reactivity window.
- HR and stress move together (both dip midday, both crest at 19:00) — a
  genuine daily sympathetic-tone wave.
- Sleep: 60 nights; deep ~6% / light ~42% / REM ~11% / awake-tagged ~40%
  (awake % is inflated by per-minute tagging incl. normal arousals — the
  deep:light ratio is the real signal, not the absolute awake share).

## Welltory cross-validation (adds HRV, Aug 2026)

- 230 HRV (rmssd) measurements, Sep 2023 – Jul 2026. Median 44ms (22–159).
- **HRV↔stress r = −0.749, HRV↔HR r = −0.485** — independently confirms
  stress readings track autonomic state (metric is real, not noise).
- **Revision of the evening finding:** evening (19:00) HRV is 45ms — NOT
  depressed. The evening HR/stress peak is contextual/behavioral, not a
  sympathetic crisis. True HRV troughs are 00:00–02:00 (sleep) and 13:00–15:00
  + 22:00–23:00.
- **Trigger implication:** alarm on HR *and* HRV co-occurrence (sympathetic
  event), not HR alone — solves the nightly false-positive the single-metric
  trigger would have produced.
