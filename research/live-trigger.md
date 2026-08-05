# MirrorMind live-trigger architecture (stage 1.5)

> "If we can get live HR/HRV we can trigger an audio and other data grab on a
> phone or watch app." — Gene

The correlation engine is retrospective (import → align → correlate). The
live-trigger layer makes the mirror *reactive*: when a physiological event
fires (HR spike, HRV drop), it captures context *at the moment* instead of
relying on the human to journal afterward. This is the difference between
"why did I snap at 3pm?" and "recorded the 3pm snap with its context."

## Chain of custody

```
WATCH (sensor) → PHONE (receiver + trigger) → CAPTURE (audio/context) → MIRROR (store + correlate)
     │                    │                          │                       │
  Galaxy Watch 5    BLE listener              mic/notification/         normalize into
  + Heart for       (MacroDroid /             screen/photo              import/ + journal
  Bluetooth         Tasker / custom)                                    entry (auto, source=trigger)
```

## 1. Sensor: Galaxy Watch 5 Pro → BLE HR broadcaster

**"Heart for Bluetooth"** (Wear OS app by Lukas the Coder, tested on Galaxy
Watch 4/5):
- Installs on the *watch* via Play Store on the watch.
- Broadcasts the watch's live HR over Bluetooth Low Energy using the
  standard Heart Rate service (UUID 0x180D) — the same protocol a chest
  strap uses.
- Any BLE client (phone, PC, bike computer) sees it as a standard HR sensor.
- No internet, no cloud, local only — fits the privacy posture.

**Gotcha:** background execution on newer Wear OS is restricted — the app
works best when a native sport/health app is running in parallel, or with
ambient mode (dimmed screen) active. The Watch 5 Pro is on the tested list.

**Alternative for continuous RR (for true HRV):** Heart for Bluetooth
broadcasts HR (bpm) — which is smoothed. For *raw RR intervals* (the
gold-standard HRV input), you'd need an app that broadcasts RR directly.
Check whether Welltory's watch app or Samsung's own sensor APIs expose RR;
if not, the Welltory RR export (see below) gives you offline HRV, and live
HR (bpm) is enough for the *trigger* — HRV is the analysis layer, HR is the
trigger layer.

## 2. Receiver + trigger: phone-side

Options (pick based on how much you want to build):

| approach | effort | what it does |
|---|---|---|
| **MacroDroid** (you already use it) | low | BLE sensor plugin reads HR; trigger: HR > threshold or delta spike; action: record audio, log timestamp, notify |
| **Tasker** (+ AutoInput/plugin) | medium | same, more flexible conditionals |
| **Custom Android app** | high | full control, RR parsing, background reliability |

**Trigger rules (start conservative):**
- HR delta > +20 bpm within 5 min (fight-or-flight spike)
- HR > 100 sustained 5 min (elevation)
- (if RR available) HRV rmssd drop > 30% vs rolling baseline

**Capture actions (what fires on trigger):**
- **Audio:** phone mic 60-120s recording (the "audio grab")
- **Notification timestamp** (anchor for later correlation)
- **Photo** (optional, if you want visual context — decide privacy)
- **Journal auto-entry:** `mirror_journal.py log --type reaction --source trigger
  "HR spike 72->98 at 15:04"` — the mirror journals for you
- **Watch haptic** (if watch app can receive the trigger back)

## 3. Store: auto-ingest into MirrorMind

The phone-side capture app posts to a local endpoint (Hermes gateway webhook
port 8644 exists, or a tiny FastAPI/Flask on the phone→PC link) which:
1. Saves the audio clip to `raw/ambient/audio_<ts>.wav`
2. Appends a `journal_*.csv` row (type=reaction, source=trigger, context=auto)
3. Later: STT the audio (Whisper) to add the *verbal* context to the entry

This closes the loop: physiological event → context captured at the moment →
correlated against biometrics → the mirror learns "this is what your body
does before you snap, and here's what you were saying."

## 4. Offline HRV depth: Welltory

Welltory (already installed) is the HRV goldmine:
- Web app: https://app.welltory.com → Dashboard → pick chart (Stress/HRV) →
  time range → **"Download raw RR-intervals"** (ideal) or full CSV export.
- This gives offline HRV/stress time series that the correlation engine can
  join with the live-trigger events for deeper analysis.

## DeepFit / TK27 (the unknown-brand watch)

- **Data is app-local, no clean export found.** DeepFit stores readings
  (BP, lipids, urea, uric acid, ECG) inside the app; no documented CSV/API.
- Realistic paths: (a) manual entry of interesting readings into the journal,
  (b) ADB backup/root to pull the app's local SQLite, (c) accept that these
  metrics are novelty/trend-only — a $20 watch electrode is not a clinical
  lipid panel. **Use TK27 for the interesting-but-casual metrics; treat the
  values as trend signals, not truth.**
- Not worth building pipeline automation for; log notable readings by hand.

## Build order

1. ✅ MirrorMind base (import/journal/correlate) — done, tested
2. ✅ Samsung export converter — done, tested
3. ⬜ Export Samsung Health "Download personal data" ZIP → import → first correlation pass
4. ⬜ Install Heart for Bluetooth on Watch 5, verify BLE HR on phone (MacroDroid)
5. ⬜ First trigger rule (HR delta +20) → audio grab → auto-journal entry
6. ⬜ Welltory RR-interval export for HRV depth
7. ⬜ (later) Whisper STT on captured audio for verbal context
