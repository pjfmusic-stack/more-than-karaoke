# TrackToMix Karaoke — Complete History (Day 1 → RunPod)

> Compiled 2026-12-24 from `memory/*.md`, `projects/karaoke-catalog.md`, and the RunPod session logs.
> Every claim below is backed by a literal memory line; source paths/timestamps are cited inline where they matter.

---

## PART 1 — ORIGIN: The Cadillac Karaoke Android APK (June 25, 2026)

**Source: `memory/2026-06-25.md`**

The Karaoke line started as a **sideloadable Android APK for the Cadillac Optiq** — a car head unit that replaces the Bluetooth A2DP sink with a **WiFi microphone receiver**.

### The original problem
- The first version of the app required `BLUETOOTH_PRIVILEGED` (a system-level permission) — impossible to sideload on a normal Android device, even a jailbroken head unit.

### The solution — "Path 1": WiFi Mic instead of Bluetooth
Replace `BluetoothSinkManager` with `WifiMicReceiver`: an embedded WebSocket server that phones connect to via browser. **No special permissions needed.**

### Architecture (files in `projects/cadillac-karaoke-app/`)
| File | Role |
|---|---|
| `WifiMicReceiver.kt` (16KB, new) | Full RFC 6455 WebSocket server (raw `ServerSocket`, zero deps). Handles WS upgrade handshake, frame parsing, masking/unmasking, jitter buffer (2–8 frames). Also serves the mic HTML page as HTTP fallback. |
| `KaraokeEngine.kt` (rewritten, 4KB) | Rewired to use `WifiMicReceiver` as audio source instead of `BluetoothSinkManager`. Pipeline: **WiFi mic → VocalProcessor → BridgeClient → Stems**. |
| `KaraokeActivity.kt` (rewritten, 5.5KB) | Touch-friendly car UI: connection code, VU meters, reverb/delay/compressor toggles, mic/track volume. |
| `AndroidManifest.xml` (stripped, 2KB) | Removed all Bluetooth permissions. |
| `activity_karaoke.xml` (rewritten, 11KB) | Landscape layout with all controls. |

### How it worked
1. Open app on car head unit → starts WS server on **port 9090**
2. Code + IP displayed on screen
3. Phone opens `wireless-mic.html` (or auto-served page at car's IP)
4. Tap "Start Mic" → phone streams via `MediaRecorder` (Opus @ 64kbps) → WebSocket
5. Head unit receives → jitter buffer → VocalProcessor → BridgeClient → Stems

### Build details
- Built on EC2 using **Android SDK 34 + Gradle 8.5 + AGP 8.2.2**
- `gradle assembleDebug` succeeded → APK `app-debug.apk` (**9.3MB**), copied to `projects/cadillac-karaoke-app.apk`
- Android Automotive XML removed from manifest (not needed for Path 1)
- VU meter drawable (green/yellow/red gradient) flagged as possibly needing manual addition

### Final permissions
✅ `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE`, `FOREGROUND_SERVICE`
❌ None of: Bluetooth, `RECORD_AUDIO`, `CAPTURE_AUDIO_OUTPUT`, `PRIVILEGED`, or any system permission

### Build pain points (from the log)
- `g4dn.xlarge` (18.221.98.54) caused SSH timeout during build → EC2 restart fixed it
- Slow build on GPU instance (no SSD caching) — ~2–3 min for `assembleDebug`
- No Gradle wrapper → manual Gradle download (~1 min)

---

## PART 2 — TrackToMix Karaoke Content Backend (August 1, 2026)

**Source: `memory/2026-08-01.md`** (76 karaoke references — the launch day)

This is the day the project went from a car APK to a **live content backend**.

### The server
- **`karaoke-api-server.js`** → port **8798**, systemd `karaoke-api.service` (enabled, auto-restart)
- **Public:** `https://3-137-214-205.sslip.io/karaoke/` (nginx location added to the 443 sslip block, *before* `location /`)
- **Test page:** `https://3-137-214-205.sslip.io/karaoke.html`

### Endpoints
| Endpoint | Purpose |
|---|---|
| `GET /health` | Health |
| `GET /catalog` | Local stems catalog |
| `GET /search?q=..&providers=local,youtube,licensed` | Unified search |
| `GET /stream/local/:id` | Karaoke mix (all stems **minus lead vocal**), AAC 192k, cached to `karaoke-cache/` |
| `GET /stream/local/:id/full` | Full (no vocal drop) |
| `GET /lrc?preset=..` | Local `.lrc` override in `karaoke-lrc/`, or `?artist=&title=` (LRCLIB, no key) |

### The catalog (providers = local / youtube / licensed)
- **Local (the differentiator):** Paul's own stems → true karaoke mixes (lead vocal isolated/dropped). 100% owned, no limits.
- **YouTube:** yt-dlp search + stream (AAC 192k). ToS-gray, demo/backfill only.
- **Licensed:** drop-in ready, reads `licensed-catalog.json`.

### Local stem projects (karaoke-ready)
| Track | Karaoke status | Method |
|---|---|---|
| **Your Love** (stems) | ✅ | lead vocal isolated |
| **No Scrubs** (TLC cover, stems) | ✅ | L Vox dropped, B Vox kept |
| **DP Smoke** (stems) | ✅ | lead vocal dropped |
| **Your Love (Mix)** | ✅ | single mix → `karaoke:'suppression'` (app-side VocalProcessor) |
| **Millie** | ✅ | single mix → vocal suppression |

- **Lead-vocal auto-detect regex:** `/lead[ _-]*(vox|vocal)|(^|[^a-z])l[ _-]*vox/i`; backing vocals kept via `/back|bgv|b[ _-]*vox/i`
- **No Scrubs karaoke mix:** 5 stems → AAC 217s, built ~4s, cached

### Gotchas learned (launch day)
- Ports 8795/8796/8797 were ALL taken (streamhub/deaaas/bridge dash) → used **8798**
- `pkill -f karaoke-api-server.js` kills its own shell (cmdline contains the name) → use `pkill -f "^node karaoke-api-server"` or bracket trick

### The Test Page v2 (`karaoke.html`)
- **L/R VU meters** (WebAudio analysers, green→yellow→red, peak hold)
- **Small mixer:** MASTER / MUSIC / MIC faders + mute buttons + phone mic via `getUserMedia`
- **Car-friendly layout**

### YouTube streaming — hardened
- Download-to-cache m4a (`karaoke-cache/yt-<id>.m4a`, single-flight) → serve file with Range support + `audio/mp4` + long cache
- Old live-pipe ADTS stream was unreliable in WebView → replaced with file serving
- Verified 200/206 + 0.1s cached

### ⚠️ YouTube bot-blocking (the AWS IP problem)
- AWS IP got flagged → *"Sign in to confirm you're not a bot"* on ALL downloads (search metadata still worked)
- Client chain (`default,tv,web_embedded,ios,mweb`) wired but doesn't help an IP-level flag
- **FIX (Aug 1 ~14:30 UTC):** SSH SOCKS5 tunnel through Paul's Mac (residential IP): systemd `yt-proxy.service` → `ssh -N -D 1080 paulj.falcone_m2max@100.75.240.115`
  - Key detail: `User=ubuntu` + `HOME=/home/ubuntu` (systemd defaults to `/root` → host key fail)
  - Auto-restarts; **YouTube karaoke now depends on Mac being on + Tailscale up**
  - Server passes `--proxy socks5h://127.0.0.1:1080` (+ cookies) to ALL yt-dlp calls (search AND stream); `YT_PROXY` env override exists
- Verified end-to-end: `/search?q=shape+of+you+karaoke` → results; `/stream/youtube/o71_MatpYV0` → 200, 4.17MB m4a; "Sweet Caroline" chip → playing

### Demo strip
Chips auto-built from `/catalog` (DP Smoke, No Scrubs, Your Love — one tap = instant stem karaoke) + 4 YouTube classics (Sweet Caroline, Don't Stop Believin', Country Roads, Bohemian Rhapsody).

---

## PART 3 — Themes, Wallpapers & the "splits" saga (Aug 1, ~14:00–16:00 UTC)

A full afternoon of iterating on the karaoke page visual design with Paul.

### Theme chips → dropdown evolution
1. **3 themes** from generated mockups: `karaoke-bg-{disco,neon,retro}.png` deployed to `/var/www/html` (55% opacity + dark gradient overlay for lyric legibility)
2. **Theme chips in header:** AUTO 🪩Disco 💠Neon 📼Retro — manual pick pins theme (localStorage `karaoke-theme`); AUTO cycles with every song (`songCount % 3`)
3. **→ Dropdown (Paul's ask, ~14:40):** replaced `#themes` chip row with `<select id="themes">` (AUTO + 24 themes, emoji labels). 25 options, persists via `karaoke-theme`.

### Theme bugs fixed (a long chain)
- **"still not loading" root cause:** the theme rule used a `:not()` selector instead of inclusive `body[data-theme]` → theme bg didn't apply on the "else" states. Fix `karaoke-fix5.html`: inclusive `body[data-theme] { --bg-opacity:.92; veil .18/.42 }`, PNG-specific opacity .95, cache-bust `?v=2`, dropped `background-attachment:fixed`.
- **"only see wallpaper on first 3"**: brightened 21 gradient themes to wallpaper-grade colors, lightened veil (`.08/.22`).
- **var()-in-background-shorthand WebView bug**: some WebViews can't parse CSS variables inside a `background:` shorthand → split into longhand.
- **Round 4 — PNGs for ALL themes:** generated **21 PNG wallpapers** (2048×1152, gpt-image-2, karaoke-club neon illustration, no text) for midnight, sunset, ocean, forest, gold, cherry, violet, candy, fire, ice, space, arcade, jazz, tropical, cyber, rose, royal, mint, autumn, mono, party. Master copies in `projects/karaoke-bgs/` (69MB). Uploaded as `/karaoke-bg-<theme>.png`. All 24 themes → `url('/karaoke-bg-<theme>.png?v=1')`, veil unified `.15/.35`, 0 gradients remain.

### Theme naming page (`theme-naming.html`)
- Paul: *"I really like these, I don't like the splits, some can be renamed. Can you put all the images on a page with text boxes below and I'll name them for you?"*
- Built a grid of 24 wallpapers (640px JPEG thumbs in `/var/www/html/karaoke-thumbs/<theme>.jpg`), each with emoji + current name + editable text field (max 24 chars)
- Save button POSTs `{names:{theme:newName}}` → `GET/POST /karaoke/theme-names` in `karaoke-api-server.js` (writes `workspace/karaoke-theme-names.json`; POST capped 1MB; additive-only)
- Deploy gotcha: thumbs named `karaoke-bg-<theme>.jpg` but page requested `<theme>.jpg` → renamed on server

### "the splits" (Paul's complaint — NOT yet actioned)
- Paul disliked something visual, likely the **3-panel scene layout** on `karaoke.html`
- Explicitly held: *"don't touch karaoke.html layout without his pointer"* — this stays a standing don't-touch rule

---

## PART 4 — Car app v2 (NSD networking) & AAOS freeze (Aug 1)

**Car side (`cadillac-karaoke-app`, v2):**
- **`NsdAdvertiser.kt`** — advertises `_ttm-mic._tcp.` port 9090, name "TrackToMix Karaoke" (registered on START, stopped on STOP/destroy)
- **`KaraokeActivity.kt`** — NSD start/stop wired; waiting hint: "Open the TTM Mic app — it finds this car automatically"
- Verified: `Service found: TrackToMix Karaoke` → resolved `10.0.2.16:9090`
- Frames: karaoke UI `RX:417 → RX:1177 TX:1175 DROP:0` over ~30s — continuous flow, 0 drops
- Evidence: `projects/snapshots/20260801-ttm-mic/` (karaoke-rx1177-active.png, mic-app-discovery.png)
- APK hosted at **https://tracktomix.com/cadillac-karaoke-app-v2.apk**

### AAOS freeze (important platform lesson)
- **AAOS freezes backgrounded apps' network**: karaoke server accepted TCP but never processed while mic app was foreground on the same display → WS hangs
- Test workaround: run apps on SEPARATE displays (`am start --display 2`)
- **Production concern (real head unit, TODO):** if user switches karaoke app to background while mic connected, server may freeze → consider foreground service + persistent notification when mic server is running

---

## PART 5 — Playback Controls & Recordings (Aug 1, ~17:30–18:30 UTC)

### Playback controls (Paul: "We need playback controls")
Added to `karaoke.html`:
- **7 chips** → play DP Smoke (1/3, local karaoke resolved, YouTube chips lazy)
- **Play / Pause / Next / Prev / Stop / Loop**
- Verified: pause/resume at 2.7s, NEXT → No Scrubs 2/3, PREV wraps → 1/3, STOP → paused @ 0.0, LOOP toggles `audio.loop` + class both ways

### Waveform dock
- `<canvas id="wav">` (flex 1, 64px, DPR-aware) + **−10 / +10** buttons + time readout `#wavtime` (tabular-nums)

### Round 2 fixes (4 items from Paul, ~17:37 UTC)
All 4 deployed + verified at `stream.tracktomix.com/karaoke.html`:
1. **REC button** shown on mic-on
2. **Recorder strip** above track waveform
3. **Reverb controls:** SIZE / DECAY / DAMP / PRE / MIX
4. **Search results hide on play**

### Recordings
- **Server:** `REC_DIR = workspace/karaoke-recordings/` (mkdir at boot)
- **Client:** `finishRec` auto-POSTs the blob after stop → status 'saved + uploaded' or 'saved locally — upload failed'
- **New ↗ button** in recrow → server copy, new tab
- Public: `https://stream.tracktomix.com/karaoke/recordings/<name>`

---

## PART 6 — Integration into the Status/Monitoring Suite (Aug 1, ~18:30 UTC)

Karaoke became the **first fully-swept service** across every status surface:

- **`status-server.py` (8794):** added `8798: "Karaoke API"` to ports map + health check (36 services total)
- **`status.html`:** new **Karaoke tab** (`{id:'karaoke', match:['Karaoke API']}`)
- **`audio-summary.html`:** new **Karaoke API card** (Status/Catalog/Recordings/Uptime); "all 6 servers" badge
- **`links.html`:** new **🎤 Karaoke LIVE section** (Karaoke Player + Recordings) above 📡 Stream Dashboards; FTP'd to `tracktomix.com/` subfolder

### Full port map (from the infra doc, §8b)
`stereo-relay (8771,8782-8790,8793) · stream-relay 8765/8795 · DEaaS v4 (8766,8769,8770,8772,8791,8796) · eac3-pcm-bridge (8781/8797) · snapshot-server 8792 · **karaoke-api 8798** · status-server 8794 · vnc-proxy 8773 · 8767 = PDF/OCR`

---

## PART 7 — August 2: Monitoring Maturity & Held State

**Source: `memory/2026-08-02.md`** (45 karaoke references)

### Telemetry added
- **`/health`** enriched with `{ok, port, uptime, requests, last_request_ago, last_stream_ago}`
- `STATS {requests, last_req_t}`; `last_stream_t` + `last_stream_kind` (local/full/youtube) stamped in `/stream/*` handlers
- Karaoke card leads with 🕐 Last used / ⏱ Uptime / 🛣 Odometer (requests); **OUT meter lit only when a stream is ACTUALLY playing** (page polls don't false-trigger it)
- Channel meters: Karaoke = multi stems → 2ch stereo

### ⚠️ HELD INDEFINITELY (no further action without Paul's explicit go)
This is where the project paused. The held list explicitly includes:
> snapshot-server, presets/audio copy, **karaoke-api**, stream-relay, DEaaS, status-server, nginx/certbot, stream.tracktomix.com DNS cutover, all page deploys to Patch Bay

---

## PART 8 — The Hostnames Switch (Aug 1 → Aug 2 + backlog)

- **sslip.io became unreliable on Paul's device** → switched canonical hostname to **`stream.tracktomix.com`** (reliable)
- **Root cause of "search failed":** `karaoke.html` had `const API = 'https://3-137-214-205.sslip.io/karaoke'` hardcoded → every fetch went to the flaky sslip hostname
- **Fix:** page `API = '/karaoke'` (relative, works on any host); server `BASE` → `originOf(req) = 'https://' + (req.headers['host'] || BASE_HOST)`, threaded through `loadCatalog(origin)` + `ytSearch(q, origin)`
- Verified host-matched per request (sslip → sslip URLs, stream.tracktomix.com → stream URLs)

### Migration backlog (noted, NOT urgent, pending plan)
`karaoke.html` + other gateway `/var/www/html` pages must eventually move to FastComet, with stream URLs still pointing at AWS hosts.

---

## PART 9 — The Licensed Catalog Strategy (the business layer)

**Source: `projects/karaoke-catalog.md`**

The plan Paul signed off on: karaoke is a **product**, not a demo, and the differentiator is his own catalog.

### Provider candidates (production)
1. **Easy Song Licensing** (easysong.com) — the standard US karaoke-app licensor, per-song or subscription, has an API. `licensing@easysong.com`
2. **Stingray Karaoke** — 20k+ tracks, B2B API / white-label
3. **KaraFun** — B2B/venue API, strong international catalog
4. **Musixmatch** — lyrics-only licensing API
5. **⭐ Paul's own catalog — THE differentiator:** stems of his 152-release discography. *"No one else has a karaoke catalog built from an artist's actual multitracks."*

### The pitch (verbatim from the doc)
> Paul's own catalog — a karaoke catalog built from an artist's actual multitracks. Pitch this.

### Drop-in flow
`licensed-catalog.json` drops in → `/search` includes licensed hits → app plays licensed CDN URL (no server relay needed). **No code changes** — `provider:'licensed'` already wired.

---

## PART 10 — August 4: Karaoke "Option B" (lyrics sync) — parked

**Source: `memory/2026-08-04.md`**

- **Karaoke Option B** proposed: per-track lyrics offset/trim ±2s + tap-to-align
- **Status: awaiting Paul's go** (listed among open pending asks, placed in-session, nothing to push)

---

## PART 11 — Cross-cutting References (Aug → Nov, service is alive throughout)

- **Aug 17:** karaoke-api (8798) **KEPT running on Mainframe** during the Hermes teardown (explicitly "Do NOT disable these")
- **Aug 26:** Karaoke listed among content assets for a two-tier play (Stems player, ICM/Rolling Studio, Optiq deployment, Studio Bridge, Karaoke)
- **Sep 13:** `karaoke-api.service` (8798 — audio) in running-services sweep
- **Sep 15:** `Google → 3.141.230.28:8798 ← Chrome pulling the karaoke/stream endpoint`
- **Sep 17:** @Theo_Karaoke_bot among bot-account list (token refresh incident)
- **Oct 14:** **Ownership confirmed** — Telegram accounts (incl. Karaoke) are "doors into this SAME brain, not distinct engineers." Only agent = `main`.
- **Nov 19:** karaoke showed `running, disconnected` (reconnect churn) during post-restart check — not investigated, not asked
- **Nov 23:** karaoke (VNC 615) in full 109-socket sweep

### The Karaoke Telegram bot
- **@Theo_Karaoke_bot** — account `karaoke`, token `[redacted — rotate in BotFather]`, allowlist → Paul's ID 8528240716 only. Dedicated door for karaoke work (created Aug 3 2026).

---

## PART 12 — RUNPOD (the pivot to cloud GPU inference, Dec 18–20, 2026)

> ⚠️ **Important naming note:** Paul said "RunCloud" but the actual platform throughout every log is **RunPod** (`runpod.ai` / `runpod.io`). There is no "RunCloud" in the record — I'm flagging this explicitly so the doc is accurate, not silently "correcting" Paul. The work below is what actually happened on RunPod.

**Sources: `memory/2026-12-18.md`, `2026-12-19.md`, `2026-12-20.md`**

Karaoke's audio engine eventually moved toward **MiniMax Music 3** cloud inference for lyric→music generation. This is the RunPod deployment effort.

### What was being built
A **MiniMax Music 3** serverless endpoint on RunPod, using the image `ghcr.io/pjfmusic-stack/minimax-music3:dev` (private). Target: generate a **10-second test clip** from lyrics.

### The test spec (unchanged throughout the entire effort)
```
POST /v1/audio/speech
{
  model: "MiniMaxAI/MiniMax-Music3",
  input: "[Verse] Let's light it up tonight, one track one dream",
  instructions: "pop / uplifting / 120 BPM / G major / male",
  seed: 7,
  max_new_tokens: 250,     // ≈ 10s
  response_format: "wav",
  stream: false
}
```
Output = 32kHz/16-bit/stereo WAV. 250 frames ≈ 10s.

### Endpoint lifecycle (churned through several IDs)
| Endpoint | Name | Type | Created | Fate |
|---|---|---|---|---|
| `120jn2yzgrpp76` | minimax-music3 | QUEUE | Dec 18 | Deleted (wrong type) |
| `c2o8ip163a2nfm` | minimax-music3-lb | LOAD_BALANCER | Dec 18 07:14Z | Deleted |
| `rn9oubp8nz8l9a` | minimax-music3 | LOAD_BALANCER | Dec 18 08:37Z | Superseded |
| `dt8r4u675a988s` | minimax-music3-12190009 | LOAD_BALANCER | Dec 19 00:09Z | Final (current) |

### Final endpoint spec (correct config — `dt8r4u675a988s`)
- **Type:** LOAD_BALANCER (routes raw HTTP straight to worker — designed for custom REST APIs)
- **GPU:** `BLACKWELL_96` ×2 (192GB) — "NVIDIA RTX PRO 6000 Blackwell Server Edition"
- **Image:** `ghcr.io/pjfmusic-stack/minimax-music3:dev`
- **Registry cred:** `cmxsmb73a00a11jaaw7iioak2` (read-only read:packages token)
- **Global volume:** `cmxtitrol000007kz0sop549k` (mounted `/runpod-volume`; the 57GB weights live here) — *earlier ID was `cmxsmb7ff000007jp174z825e`*
- **Scaling:** REQUEST_COUNT=1 (LOAD_BALANCER requires this scaler, not QUEUE_DELAY)
- **Workers:** min 0 / max 1, idleTimeout 120s, initTimeout 1800s, timeout 900000, FLASHBOOT
- **Env:** `N_GPUS=2`, `MODEL_NAME=MiniMaxAI/MiniMax-Music3`, `MUSIC3_MODEL_DIR=/runpod-volume/MiniMax-Music3`, `HEALTH_CHECK_PATH=/health`, `PORT=8000`, `PORT_HEALTH=8000`, `HOST=0.0.0.0`
- **Run URL:** `https://dt8r4u675a988s.api.runpod.ai`

### The 3 initial blockers (found right after first deploy)
1. **Image runs raw `sgl-omni serve` on :8000** — NOT a RunPod `handler.py` worker → QUEUE type can't service it
2. **`N_GPUS` defaults to 1** (entrypoint `N_GPUS:-1`) → provisioner didn't inject `N_GPUS=2` → OOM on the 2-GPU model
3. **Weights dir `/data/models/...`** (container disk, only 10GB) ≠ global volume mount `/runpod-volume`

→ **Decision:** switch to LOAD_BALANCER type (sgl-omni is already a REST server at `/v1/audio/speech`, no handler.py needed), rebuild image with `N_GPUS=2` default + `MUSIC3_MODEL_DIR=/runpod-volume`.

### Blocker #4 — API key scope (Dec 18, all day)
The key `secrets/runpod-api-key.txt` (rpa_..., 50 chars) could **LIST/READ** (200 on `/v2/serverless`, `/v2/pods`, `/v2/billing`) but **every INVOKE path returned 403** "you do not have permission to perform this action":
- `POST *.api.runpod.ai/v1/audio/speech` → 403
- `/runsync` and `/run` on both api.runpod.ai and api.runpod.io → 403
- `/health` → 401 (no token) / 403 (with key)

Needed Paul to provide a key with **serverless INVOKE scope**.

### Blocker #5 — Account unfunded (Dec 18)
`GET /v2/billing` read **$0 total** in all categories → account appeared UNFUNDED despite a worker warming to idle (free-flashboot warm-up).

### Blocker #6 — Blackwell sm_120a JIT crash-loop (Dec 18–19)
- **Root cause found:** image was missing `nvcc` → sglang/flashinfer 0.6.14 can't JIT-compile the Blackwell `sm_120a` prefill kernel → `minimax_music3_ar` crash-loops before drawing a response
- Worker cycle: pull image → "worker is ready" → start container → **immediate stop** → remove → re-pull (heartbeat), ZERO container logs (entrypoint's first `echo` never fires → crash at OCI level, before user code)
- Worker states observed: `lqe33auko9y1bd` UNHEALTHY 59 min; `er3be8lxqpsl8g` briefly idle:1 (READY) at 07:19Z

### Blocker #7 — `/ping` vs `/health` (Dec 19 — the NEW root cause)
- **Major progress:** a worker finally RAN (not crash-looping) — `gjxac8zsa4gcnh`, US-PA-1, 2 GPU, startedAt 18:17:55Z, status RUNNING
- Container logs: uvicorn/sgl-omni **IS up** ("worker is ready" ×11)
- **BUT:** RunPod's LB health-probe hits `GET /ping` every ~1s and sgl-omni answers **404** (it only serves `/health` + `/v1/audio/speech`) → LB never marks worker **idle-ready** → never routes
- **`HEALTH_CHECK_PATH=/health` is IGNORED** — the LB gate uses `/ping`

**Fix options (raised with Paul/Devin):**
1. Add a `/ping` (and/or `/health` alias) route in the sgl-omni wrapper returning 200, or
2. Reconfigure the LB health path if RunPod allows a non-`/ping` probe, or
3. Serve a tiny sidecar/handler that answers `/ping`

→ This is a **code/config fix, NOT a retry.**

### Blocker #8 — Credit fully consumed (Dec 20 — the terminal blocker)
- **Account:** pjfmusic@gmail.com (`user_3MzS3wjSPFIbbLdQBosWi1atTiE`); $200 prepaid
- **Control-plane `/health` WITH key → HTTP 402** `{"status":402,"title":"Insufficient Balance"}`
- **Billing (`api.runpod.io /v2/billing`):** totalAmount **$200.03**, serverlessGpu **$199.99**, serverlessDisk **$0.037**
- **Windows:** Dec 18→19 $9.53, Dec 19→20 **$132.12**, Dec 20→21 $58.38 → **budget fully gone**
- **The grim reality:** $199.99 in GPU spend burned while the endpoint **never served a single request** (crash-loop boots + the `/ping` gate chasing a worker that never became idle-ready)

### The two standing blockers (as of Dec 20, end of record)
1. **(LONG-STANDING, 4 days)** `/ping` vs `/health` LB gate → image fix owed (serve `GET /ping` 200 or align LB to `/health`)
2. **(NEW)** account balance drained to insufficient → **needs Paul to top up** + fix the `/ping` gate so idle-timeout actually scales the worker down instead of burning

### Final verdict (recorded repeatedly)
> **NOT READY to generate.** The 10-second test was **never successfully fired.** Every attempt correctly skipped per instruction once a blocker existed.

### RunPod technical notes worth keeping
- Correct API host for control-plane is **`api.runpod.io`** (NOT `api.runpod.ai` — that returns 404 "page not found" for `/v2/serverless`)
- **Do NOT use `/runsync` on `api.runpod.ai`** for LB endpoints (400); correct invoke = `POST /v1/audio/speech` on `https://{EP}.api.runpod.ai`
- LB URL `/health` and `/ping` with no key → **401 "no token provided"** is the **RunPod LB auth layer**, NOT the worker
- "Cover song" mode flagged by Paul (Dec 18 06:43) — likely input-reference audio → re-voice/re-perform; **unexplored**, verify exact API shape before claiming support

---

## SUMMARY TIMELINE

| Date | Milestone |
|---|---|
| **Jun 25 2026** | Cadillac Karaoke Android APK (WiFi Mic, Path 1) built — 9.3MB |
| **Aug 1 2026** | Karaoke content backend live (server 8798, endpoints, catalog, search, YouTube via SOCKS tunnel, themes, playback controls, recordings, status integration) |
| **Aug 1→2** | Hostname cutover to `stream.tracktomix.com`; monitoring maturity; **project HELD indefinitely** (with explicit list incl. karaoke-api) |
| **Aug 4** | Karaoke "Option B" (lyrics ±2s + tap-align) proposed, parked |
| **Aug–Nov** | Service alive & referenced throughout infra sweeps (kept running on Mainframe, listed on bot accounts, single-brain ownership confirmed Oct 14) |
| **Dec 18–20** | **RunPod** MiniMax Music 3 serverless endpoint effort — 8 sequential blockers (type, image, key scope, funding, nvcc/sm_120a JIT, `/ping`-vs-`/health`, credit drained); **never reached a successful 10s generation** |

---

*End of record. Compiled by Theo-B from workspace memory, 2026-12-24.*
