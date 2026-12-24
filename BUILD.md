# More Than Karaoke — Build Status

## Working now

The first browser-based performance slice is implemented:

- Paste or drop direct audio/video URLs into one player.
- Extensible yt-dlp resolver for YouTube, Vimeo, SoundCloud, Dropbox, and generic providers.
- Dropbox preview links converted to file downloads.
- Persistent per-asset media cache with unique IDs and SQLite metadata.
- HTTP Range playback and seeking.
- Durable background Gaudio instrumental + vocal jobs.
- Original / instrumental / vocal version switching at the current playback position.
- LRCLIB lyrics, with Gaudio lyric synchronization when plain lyrics need timing.
- Synchronized lyric display and tap-to-seek.
- Local microphone input with level metering.
- Convolution reverb presets and optional low-latency monitoring.
- Simultaneous dry-vocal and music-plus-voice performance recording.
- Immediate recorded-performance review and downloads.
- Latest take persisted in IndexedDB across page reloads.
- Responsive head-unit/desktop/mobile layout.

## Run

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m server --host 127.0.0.1 --port 8902
```

Open `http://127.0.0.1:8902`.

Set `GAUDIO_API_KEY` or `GAUDIO_API_KEY_FILE` to enable stems and Gaudio lyric timing. See `server/README.md` for data location, cookies, proxy, and other configuration.

## Verification

- 11 backend unit/integration tests pass.
- JavaScript syntax check passes.
- Direct audio URL resolves and plays in Chromium.
- Seek metadata and transport controls verified.
- Fake-device microphone capture and level routing verified.
- Two simultaneous recordings produced and immediately reviewed.
- Latest recording restored after a full page reload.
- Desktop/head-unit layout visually checked at 1431×808.

Run the automated suite:

```sh
python3 -m unittest discover -s tests -v
node --check web/app.js
```

## External test results

- Direct WAV URL: resolved, cached, ranged, and played successfully.
- YouTube: yt-dlp reached the provider but this datacenter IP received YouTube's sign-in/bot wall. Use `YT_DLP_COOKIES_FILE` and/or `YT_DLP_PROXY`.
- Vimeo: provider blocked the datacenter IP even with curl-cffi TLS impersonation.
- Gaudio end-to-end stems: covered by mocked integration tests; no API credential is configured in this sandbox.

These are provider/network conditions, not silent UI failures. The player displays the resolver error and preserves the ability to try another source.

## Next implementation work

1. Native AAOS shell with foreground microphone/playback service.
2. QR companion pairing and encrypted phone microphone streaming.
3. iPhone/Android companion capture app.
4. Local file upload and persistent recording library.
5. Camera streaming, scene switching, and switched timeline capture.
6. Lalal.ai post-processing adapter.
7. Offline video render API and asset upload coordinator.
