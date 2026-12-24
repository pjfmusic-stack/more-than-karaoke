# More Than A Karaoke App — Product Specification

**Status:** Draft v0.1  
**Date:** 2026-12-24  
**Product:** More Than Karaoke / TrackToMix Karaoke

## 1. Product definition

More Than Karaoke turns a car, a phone, and an artist's music into a connected performance and recording system.

It accepts media from almost anywhere, separates vocals from music in the background, brings microphones and cameras into the head unit, adds live vocal effects and lyrics, records performances, and creates finished videos without requiring the head unit to render them.

Karaoke is one use case. The broader product is a participatory media system:

- Sing with a music video, audio track, or separated backing track.
- Use the car's microphones or a paired phone as a microphone and camera.
- Monitor and record vocals with reverb.
- Switch between media, cameras, and lyrics on the program screen.
- Review a recording immediately.
- Send selected assets for stem separation, vocal processing, or offline video creation.

## 2. Design principles

1. **Universal media intake.** A link is the starting point, not a limitation to one provider.
2. **Never block playback on processing.** Original media remains usable while stems or other jobs run.
3. **Capture before perfection.** Dry source recordings survive effects, switching, network loss, and failed post-processing.
4. **Local-first performance.** Microphone monitoring and recording must not depend on a server round trip.
5. **The head unit is the director.** It presents media and lyrics, selects scenes, and controls the performance.
6. **Phones are wireless studios.** Companion devices contribute microphones, cameras, and private local storage.
7. **Heavy work happens elsewhere.** Stem jobs, third-party processing, and final video rendering are asynchronous.
8. **Explicit recording and uploads.** People always know when they are recorded and where assets go.
9. **Degrade clearly.** Unsupported links, unavailable lyrics, or failed APIs do not crash or stall a session.

## 3. Platforms and roles

### 3.1 Android Automotive head unit

The primary performance surface:

- Accept pasted, shared, dropped, or companion-delivered media links.
- Play normalized audio and video.
- Display synchronized or plain lyrics.
- Discover and connect car microphones and paired companion devices.
- Control microphone levels, monitoring, reverb, recording, and scene switching.
- Record supported sources locally.
- Play completed recordings immediately.
- Submit and monitor background processing and rendering jobs.

The capture and playback path must use the appropriate Android foreground service so AAOS does not freeze an active microphone, camera, recording, or upload session when the visible activity changes.

### 3.2 iPhone and Android companion app

A wireless capture device and remote control:

- Pair by scanning a QR code on the head unit.
- Stream microphone and camera media.
- Record local copies when selected or when the connection becomes unreliable.
- Expose camera selection, mute, microphone level, and connection state.
- Resume interrupted uploads.
- Receive finished recordings or renders when requested.

### 3.3 Server services

Optional scale and persistence, not part of the low-latency monitoring loop:

- Resolve provider links into playable media.
- Cache permitted media and derived assets.
- Queue stem separation and third-party processing.
- Pull and cache lyrics from Gaudio.
- Store uploaded recordings and assets.
- Coordinate offline video rendering.
- Deliver completed media to authorized devices.

## 4. End-to-end sessions

### 4.1 Play any supported media link

1. The user submits a URL on the head unit or sends it from a paired device.
2. The media resolver identifies a direct media file, supported provider, embedded media, or downloadable source.
3. The system creates a `MediaAsset` and normalizes playback where required.
4. Playback begins with transport controls and the best available title, artist, artwork, and duration.
5. The lyrics service searches Gaudio using available metadata.
6. The user may request instrumental/vocal stems without interrupting playback.
7. When stems become ready, the user can switch between the original, instrumental, and available stem mix.

### 4.2 Pair a phone microphone or camera

1. The head unit creates a short-lived pairing session and displays a QR code.
2. The companion app scans it and receives only the credentials required for that session.
3. The user grants microphone and/or camera permissions on the phone.
4. Available inputs appear on the head unit with live connection and level indicators.
5. The user explicitly enables monitoring, recording, or camera preview.
6. Either side can disconnect the device or revoke the session.

Pairing credentials expire. A QR code is not a permanent account credential.

### 4.3 Record and review a performance

1. The user selects microphone, camera, media, and recording destinations.
2. The system shows exactly what will be recorded and where it will be saved.
3. During recording, dry source tracks are preserved independently where supported.
4. Reverb applies to monitoring and the performance mix; it does not destroy the dry vocal.
5. Scene changes are saved as timeline events even when no switched program video is recorded locally.
6. Stopping recording immediately creates a playable local review item.
7. Uploads, stem processing, Lalal.ai jobs, and rendering remain optional follow-up actions.

### 4.4 Create a video offline

1. The user selects a reviewed performance and a video layout or uses the recorded switching timeline.
2. The render service identifies required audio, video, lyrics, artwork, and timing data.
3. Assets upload once with resumable transfers and content hashes.
4. After upload, the job can continue without the phone or head unit remaining connected.
5. The service reports queued, rendering, ready, or failed state.
6. The finished video can be downloaded or opened on an authorized device.

## 5. Functional requirements

### MTKA-1 — Universal media playback

The system shall accept:

- YouTube links.
- Vimeo links.
- SoundCloud links.
- Dropbox shared links containing media.
- Direct audio and video URLs.
- Other providers supported by the extensible extractor framework.
- Media embedded in ordinary web pages when a playable source can be identified.

The resolver shall support provider-specific extractors, direct-file inspection, and generic media discovery. Dropbox links shall resolve to file content rather than a preview page. Playback shall use a common internal media model regardless of source.

Private, expired, DRM-protected, region-blocked, or otherwise unsupported links shall produce a specific actionable error. “Any link” describes an extensible resolver goal, not permission to report false success.

**Acceptance examples:** YouTube, Vimeo, SoundCloud, Dropbox, and direct MP3, M4A, WAV, MP4, and WebM URLs all reach the same player.

### MTKA-2 — Background stem processing

The user shall be able to request at least:

- Instrumental/music.
- Isolated vocals.

Processing shall run asynchronously with queued, uploading, processing, ready, failed, and cancelled states. The original media shall remain playable during processing. Results shall attach to the originating `MediaAsset` and be reusable across sessions.

Jobs shall survive activity changes and app restarts. Failures shall retain the original asset, expose a useful reason, and allow retry. Duplicate jobs for the same source and settings shall reuse existing work.

### MTKA-3 — Car microphone input

The system shall discover supported built-in, vehicle, USB, Bluetooth, and other car-routed microphones exposed by the platform.

For each available microphone, the head unit shall provide:

- Input selection.
- Level metering.
- Monitoring toggle and level.
- Recording toggle.
- Reverb controls.
- Mute and disconnect recovery.

Monitoring must use a local low-latency path. Default behavior must avoid unexpected speaker feedback.

### MTKA-4 — Companion microphone and camera

The companion app shall pair through the head unit QR code and provide authorized microphone and camera streams.

The realtime transport shall be encrypted, low latency, and resilient to brief network changes. Local Wi-Fi is preferred; a relay may be used when direct connectivity fails. A disconnect shall stop neither local capture nor the rest of the performance.

Camera preview and microphone metering shall appear before recording. Phone permissions and recording indicators shall remain visible on the phone.

### MTKA-5 — Local, head-unit, and server recording

Recording destinations shall be independently selectable where technically supported:

- Companion device local storage.
- Head-unit local storage.
- Server storage.

The system shall support isolated source capture where possible:

- Dry microphone audio.
- Camera video and audio.
- Original media reference.
- Instrumental or stem mix used during the performance.
- Lyrics and timing.
- Scene-switching events.
- Effect settings and automation.

Local recordings shall survive application backgrounding and temporary network loss. Server uploads shall be resumable. Storage limits and failed destinations shall be shown before or during recording without silently discarding the remaining local copy.

### MTKA-6 — Immediate audio and video review

Stopping a recording shall make its locally available audio or video playable immediately.

Review does not require Lalal.ai, stem processing, a server upload, or final rendering. The review player shall retain access to the original session assets and offer relevant next actions: retry recording, process, create video, upload, or delete.

### MTKA-7 — Built-in reverb

The head unit shall provide real-time microphone reverb for monitoring and performance recording.

Controls shall include, at minimum, a wet/dry mix and a small set of useful presets. The processing engine may expose size, decay, damping, and pre-delay where practical.

Dry source audio shall be preserved whenever the recording format allows it. Reverb shall remain active during supported background transitions and shall not require network access.

### MTKA-8 — Gaudio lyrics

The lyrics service shall query Gaudio using available track metadata and provider identifiers.

The system shall support:

- Synchronized lyrics when timing data is available.
- Plain lyrics when only text is available.
- Lyrics caching with the media asset.
- A clear no-lyrics state.
- Manual retry or search when automatic matching fails.

Lyrics timing shall follow playback seek, pause, rate changes where supported, and source changes. Lyrics availability shall never block media playback or recording.

### MTKA-9 — Lalal.ai post-processing

The user shall be able to send eligible recorded or imported audio to supported Lalal.ai post-processing operations.

The integration shall:

- Identify the exact operation before upload.
- Require confirmation for paid or credit-consuming jobs.
- Preserve original assets.
- Track upload, processing, result download, and failure states.
- Attach results as new versions rather than overwriting sources.
- Permit retry without duplicate uploads where possible.

Available operations depend on the approved Lalal.ai API capabilities and account plan.

### MTKA-10 — Lyrics and camera switcher

The head unit shall provide a program view composed from available media, camera, and lyrics sources.

Required program modes:

- Media only.
- Media with lyrics.
- Camera only.
- Camera with lyrics.
- Current media and camera layouts supported by the selected scene template.

The user shall manually switch the active program scene during performance. Source previews shall remain distinguishable from the program output. Switching shall be timestamped so an offline render can reproduce the performance.

The first version does not require an automatic director, transitions, animated graphics, or multi-layer compositing beyond the selected scene templates.

### MTKA-11 — Offline video creation

The render service shall create finished video from session assets, including:

- Camera recordings.
- Performance audio mixes.
- Dry vocals after approved processing.
- Background music or instrumental stems.
- Lyrics and timing.
- Recorded scene-switch decisions.
- Selected visual templates.

Rendering shall run asynchronously through an API. Clients shall upload each required asset only once and may disconnect after submission. Render failures shall not affect original recordings.

The initial delivery target is a broadly playable MP4 with synchronized audio and video. Additional resolutions, aspect ratios, templates, captions, and destinations are template decisions rather than assumptions in this draft.

## 6. Core data model

- **MediaAsset:** original URL, provider, normalized media, metadata, artwork, cache state.
- **StemSet:** source asset, stem type, processing provider, versions, readiness.
- **CaptureDevice:** car or companion input, permissions, capabilities, connection state.
- **Session:** participants, selected media, devices, destinations, start/end times.
- **Recording:** isolated sources, local copies, upload state, review availability.
- **LyricsDocument:** source, match confidence, text, timing, offset, cache state.
- **EffectState:** reverb preset and parameters at points on the session timeline.
- **SceneEvent:** active program scene and layout at a session timestamp.
- **ProcessingJob:** stem or Lalal.ai operation, provider state, retries, result versions.
- **RenderJob:** required assets, timeline, template, upload state, render state, output.

Every derived asset retains a link to its source. Deleting a derived result must not delete the original recording.

## 7. Service boundaries

### Media resolver

Normalizes URLs and provider responses into playable `MediaAsset` objects. Uses an extensible extractor chain and a consistent playback/cache interface.

### Realtime session service

Owns QR pairing, device authorization, microphone/camera routing, session state, and reconnects. The preferred transport for phone camera and microphone streaming is a realtime media transport such as WebRTC; the final choice requires a latency and AAOS compatibility test.

### Recording service

Coordinates destination selection, isolated source recording, upload recovery, and immediate local review.

### Lyrics service

Adapts Gaudio responses into a shared synchronized/plain lyrics model.

### Processing service

Owns background stem jobs and Lalal.ai operations through provider adapters. It presents one durable job state machine to clients.

### Scene and render service

Stores scene events and templates, gathers required assets, submits offline renders, and delivers outputs.

## 8. Reliability, privacy, and security

- Active capture and recording shall survive AAOS activity/background transitions through foreground-service architecture.
- Dry local capture takes priority over upload, switched video, and post-processing.
- Brief connection loss shall reconnect without creating duplicate recordings.
- Pairing codes shall be short-lived, single-purpose, and revocable.
- Microphone, camera, recording, and upload states shall be visible.
- Third-party uploads shall identify the destination service.
- Cached media, recordings, lyrics, logs, and render assets shall have defined retention policies.
- Credentials for Gaudio, Lalal.ai, storage, and rendering shall remain server-side.
- Failed background jobs shall be retryable without repeating completed uploads.
- No failed external dependency shall destroy or lock the original session.

## 9. Performance targets

These are initial engineering targets and must be validated on the actual head unit:

- Local microphone monitoring should feel immediate, with a target round-trip latency below 50 ms.
- Camera preview and program switching should remain responsive during recording.
- Starting playback from an already resolved local asset should take under one second.
- A stopped local recording should become reviewable without waiting for uploads.
- Background processing and rendering shall not degrade microphone monitoring or playback.
- Long recordings and uploads shall use chunking, resume tokens, and explicit storage checks.

## 10. Release slices

### Slice A — Performance foundation

Universal media resolver and player, car/phone microphone pairing, monitoring, reverb, Gaudio lyrics, local audio recording, and immediate review.

### Slice B — Multi-camera performance

Companion camera streaming, local video recording, program scene switching, source isolation, and switching-timeline capture.

### Slice C — Production pipeline

Background stems, Lalal.ai post-processing, resumable server storage, offline video rendering, and final delivery.

Each slice must preserve the recording and reliability principles above. A later slice must not require weakening an earlier working performance path.

## 11. Acceptance scenario

A driver opens the head unit and submits a YouTube, Vimeo, SoundCloud, Dropbox, or direct media link. The media plays and matching Gaudio lyrics appear. The driver requests an instrumental, which processes in the background without interrupting playback.

A passenger scans the head-unit QR code with an iPhone or Android phone. The phone contributes its camera and microphone. The singer hears locally monitored vocals with reverb while the head unit displays lyrics. The driver switches between media/lyrics and camera/lyrics scenes.

The session records dry vocals, camera media, music, effect settings, and scene events to selected destinations. Stopping produces immediate local review even if the network is unavailable.

Later, the user sends vocals for approved Lalal.ai processing and submits the performance for offline video creation. Assets upload once, the devices disconnect, and the finished video becomes available through the server. Failure of any optional processing stage leaves the original performance intact and playable.

## 12. Decisions required before implementation

1. Exact head-unit models, Android Automotive versions, microphone routes, and camera capabilities.
2. Whether the companion requires native apps only or also a browser fallback after QR pairing.
3. Maximum simultaneous companion devices and cameras in the first release.
4. Recording duration, video resolution, frame rate, and local storage limits.
5. The stem-processing provider and whether separation runs locally or remotely.
6. Gaudio API credentials, query fields, response formats, and usage limits.
7. Approved Lalal.ai operations, pricing/credit controls, and retention behavior.
8. Existing versus new offline-render API, supported templates, aspect ratios, and output destinations.
9. Account model, pairing identity, server retention, and sharing permissions.
10. Which private-link providers must be supported beyond public Dropbox shares.

## 13. Explicit non-goals for the first release

- A full multitrack DAW.
- Real-time collaborative sessions across multiple cars.
- Automatic camera direction.
- Head-unit final video transcoding.
- Destructive processing of original recordings.
- Guaranteed playback of DRM-protected or inaccessible private media.
- Unannounced uploads or third-party processing.
