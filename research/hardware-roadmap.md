# MirrorMind hardware research — passive capture layers

## Stage 3: WiFi radar / presence detection (radio-wave sensing)

**Concept:** commodity WiFi (2.4/5 GHz) signals reflect off humans. Channel
state information (CSI) changes with body movement, breathing, and heartbeat.
Passive RF sensing can infer presence, movement, respiration rate, and
(experimentally) heart rate — *without cameras*.

**Approach options:**
1. **CSI extraction** — requires compatible NIC (Intel AX200/AX210) + tools:
   - Linux `linux-80211n-csitool` (old, iwlwifi only)
   - `nexmon_csi` (Broadcom, Raspberry Pi 4/5 — cheap dedicated sensor node)
   - ESP32 + ESP-CSI (esp32-csi-tool) — dirt cheap (~$5), documented breathing/HR demos
2. **RSSI-based presence** — trivial but low resolution (movement only, no vitals)
3. **UWB radar modules** — XeThru X4 / Acconeer A121 dev boards: actual radar,
   official breathing/HR SDK, ~$150-300. Not "wifi" but same passive concept, far
   higher signal quality.

**Recommendation:** start with **ESP32-CSI** (cheapest true-CSI path, huge
community, proven HR/respiration demos) or an **Acconeer A121** if we want
production-grade vitals without fighting CSI plumbing. The ESP32 is the
"prove the pipeline" step; Acconeer is the "trust the numbers" step.

**Privacy note (Gene's own framing):** this is Black Mirror for most people —
passive RF sensing of bodies through walls. For personal use, the sensor stays
in the house, data stays local, and it's the *least* invasive way to get
presence/vitals (no camera, no microphone). The trade is worth being explicit
about: this is the layer that makes the mirror genuinely passive.

**Data out:** timestamps + presence (bool), activity level, respiration rate,
HR estimate → `raw/ambient/wifiradar/` → normalize to `environment_*.csv`.

## Stage 4: Quest 3 room monitoring

**Concept:** Quest 3 has 4 tracking cameras + depth sensor + 6DoF inside-out
tracking. It's already a sensor array sitting in the room unused.

**What it can give:**
- Room presence / person position (body tracking, even passthrough)
- Head/hand pose → proxies for posture, activity, screen time
- Gaze tracking (Quest Pro has it; Quest 3: eye tracking via addon — limited)
- Spatial context: "in room X", "near desk", "walking"

**Approach:**
- Passthrough/body-tracking SDK access is consumer-facing-limited; the realistic
  path is the **mixed reality capture / guardian data** + hand tracking events.
- Alternative: root it (Quest 3 has a jailbreak for dev) — heavier, but unlocks
  raw sensor streams.
- More practical: use it as an *occasional* session recorder rather than always-on
  (battery/heat). Always-on ambient is the wifi radar's job; Quest 3 does
  "sit down, run a tracked session" capture.

**Honest assessment:** Quest 3 is the weakest fit of the three — it's a
battery-bound headset, not a room sensor. It becomes interesting only as a
"spatial session logger" for focused work/VR sessions, or if the jailbreak
matures. **Don't build on it yet**; revisit when the always-on layers prove
the pipeline and we want spatial context on top.

## Decision matrix

| layer | cost | privacy | signal quality | effort | build now? |
|---|---|---|---|---|---|
| smartwatch (stage 1) | owned | high (local) | high (HR/HRV/sleep) | low | ✅ |
| ESP32-CSI (stage 3a) | ~$5-15 | high | medium (presence/resp, HR experimental) | medium | maybe |
| Acconeer A121 (stage 3b) | ~$150-300 | high | high (real radar vitals) | medium | later |
| Quest 3 (stage 4) | owned | medium (cameras) | medium (spatial) | high | ❌ wait |

**Sequencing:** smartwatch now → prove correlation engine → add one ambient
layer (ESP32-CSI) for passive presence/vitals → Quest 3 only if spatial context
becomes load-bearing. Each layer plugs into the same normalized schema.
