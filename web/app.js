(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const els = {
    engine: $('engineStatus'), sourceForm: $('sourceForm'), sourceUrl: $('sourceUrl'),
    sourceStatus: $('sourceStatus'), dropZone: $('dropZone'), emptyStage: $('emptyStage'),
    loadedStage: $('loadedStage'), player: $('mediaPlayer'), videoShell: $('videoShell'),
    title: $('trackTitle'), artist: $('trackArtist'), provider: $('providerLabel'),
    play: $('playButton'), playIcon: $('playIcon'), seek: $('seekSlider'),
    currentTime: $('currentTime'), duration: $('duration'), loop: $('loopButton'),
    stems: $('stemsButton'), jobProgress: $('jobProgress'), jobBar: $('jobProgressBar'),
    jobText: $('jobProgressText'), lyricsEmpty: $('lyricsEmpty'), lyricsScroll: $('lyricsScroll'),
    lyricsProvider: $('lyricsProvider'), lyricsRequest: $('lyricsRequest'),
    micButton: $('micButton'), micTag: $('micTag'), micMeter: $('micMeter'),
    micLevelText: $('micLevelText'), voiceControls: $('voiceControls'),
    reverb: $('reverbSelect'), monitor: $('monitorToggle'), record: $('recordButton'),
    recordTime: $('recordTime'), review: $('reviewDock'), reviewPlayer: $('reviewPlayer'),
    downloadMix: $('downloadMix'), downloadDry: $('downloadDry'), closeReview: $('closeReview'),
    toast: $('toast')
  };

  const state = {
    asset: null, version: 'original', stems: {}, job: null, lyrics: [], synced: false,
    activeLyric: -1, resolving: false, micStream: null, audioContext: null,
    mediaSource: null, mediaGain: null, micSource: null, analyser: null,
    monitorGain: null, wetGain: null, convolver: null, mixDest: null, dryDest: null,
    mixRecorder: null, dryRecorder: null, mixChunks: [], dryChunks: [],
    recording: false, recordStarted: 0, recordTimer: null, meterFrame: null,
    reviewUrls: [], toastTimer: null
  };

  const fmt = seconds => {
    if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
    const whole = Math.floor(seconds);
    return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
  };

  function toast(message, error = false) {
    clearTimeout(state.toastTimer);
    els.toast.textContent = message;
    els.toast.className = `toast show${error ? ' error' : ''}`;
    state.toastTimer = setTimeout(() => { els.toast.className = 'toast'; }, 4500);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }
    });
    let data;
    try { data = await response.json(); }
    catch { throw new Error(`Server returned HTTP ${response.status}`); }
    if (!response.ok || data.error) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  async function health() {
    try {
      await api('/api/health');
      els.engine.className = 'engine-status ready';
      els.engine.innerHTML = '<i></i> ENGINE READY';
    } catch {
      els.engine.className = 'engine-status error';
      els.engine.innerHTML = '<i></i> ENGINE OFFLINE';
    }
  }

  function setSourceStatus(message, error = false) {
    els.sourceStatus.textContent = message;
    els.sourceStatus.className = `source-status${error ? ' error' : ''}`;
  }

  async function resolveSource(url) {
    if (state.resolving || !url.trim()) return;
    state.resolving = true;
    els.sourceUrl.disabled = true;
    els.sourceForm.querySelector('button').disabled = true;
    setSourceStatus('Resolving and caching media…');
    try {
      const asset = await api('/api/media/resolve', {
        method: 'POST', body: JSON.stringify({ url: url.trim() })
      });
      loadAsset(asset);
      els.sourceUrl.value = '';
      setSourceStatus('Ready to play.');
    } catch (error) {
      setSourceStatus(error.message, true);
      toast(error.message, true);
    } finally {
      state.resolving = false;
      els.sourceUrl.disabled = false;
      els.sourceForm.querySelector('button').disabled = false;
    }
  }

  function resetLyrics() {
    state.lyrics = [];
    state.synced = false;
    state.activeLyric = -1;
    els.lyricsScroll.innerHTML = '';
    els.lyricsScroll.hidden = true;
    els.lyricsEmpty.hidden = false;
    els.lyricsEmpty.querySelector('p').innerHTML = state.asset
      ? 'Lyrics are matched during<br>stem preparation.'
      : 'Words appear here<br>when your track is ready.';
    els.lyricsProvider.textContent = '';
    els.lyricsRequest.hidden = !state.asset;
  }

  function loadAsset(asset) {
    stopRecording();
    state.asset = asset;
    state.stems = asset.stems || {};
    state.version = 'original';
    state.job = null;
    els.player.pause();
    els.player.src = asset.source_url;
    els.player.load();
    els.videoShell.classList.toggle('video', (asset.content_type || '').startsWith('video/'));
    els.title.textContent = asset.title || 'Untitled media';
    els.artist.textContent = asset.artist || 'Loaded from your media link';
    els.provider.textContent = `${asset.provider || 'MEDIA'} / NOW LOADED`;
    els.emptyStage.hidden = true;
    els.loadedStage.hidden = false;
    els.currentTime.textContent = '0:00';
    els.duration.textContent = '0:00';
    els.seek.value = 0;
    updateVersionButtons();
    resetLyrics();
    setJob(null);
  }

  function updateVersionButtons() {
    document.querySelectorAll('[data-version]').forEach(button => {
      const version = button.dataset.version;
      button.classList.toggle('active', version === state.version);
      button.disabled = version !== 'original' && !state.stems[version];
    });
    els.stems.disabled = !state.asset || !!state.job;
  }

  function setVersion(version) {
    if (!state.asset || (version !== 'original' && !state.stems[version]) || version === state.version) return;
    const resumeAt = els.player.currentTime;
    const resumePlaying = !els.player.paused;
    state.version = version;
    els.player.src = version === 'original' ? state.asset.source_url : state.stems[version];
    els.player.load();
    els.player.addEventListener('loadedmetadata', () => {
      if (Number.isFinite(resumeAt)) els.player.currentTime = Math.min(resumeAt, els.player.duration || resumeAt);
      if (resumePlaying) els.player.play().catch(() => {});
    }, { once: true });
    updateVersionButtons();
  }

  function setJob(job) {
    state.job = job && !['ready', 'failed'].includes(job.status) ? job : null;
    els.jobProgress.hidden = !job;
    if (job) {
      const progress = Math.max(0, Math.min(100, job.progress || 0));
      els.jobBar.style.width = `${progress}%`;
      els.jobText.textContent = `${job.message || job.status} · ${progress}%`;
    }
    updateVersionButtons();
  }

  async function requestStems() {
    if (!state.asset || state.job) return;
    els.lyricsRequest.hidden = true;
    setSourceStatus('Preparing stems and matching lyrics…');
    try {
      const job = await api(`/api/media/${state.asset.id}/stems`, { method: 'POST', body: '{}' });
      setJob(job);
      await pollJob(job.id);
    } catch (error) {
      setJob(null);
      setSourceStatus(error.message, true);
      els.lyricsRequest.hidden = false;
      toast(error.message, true);
    }
  }

  async function pollJob(jobId) {
    for (;;) {
      await new Promise(resolve => setTimeout(resolve, 1800));
      if (!state.asset) return;
      try {
        const job = await api(`/api/jobs/${jobId}`);
        if (!state.asset || job.asset_id !== state.asset.id) return;
        setJob(job);
        if (job.status === 'ready') {
          state.stems = job.result.stems || {};
          state.asset.stems = state.stems;
          if (job.result.lyrics) renderLyrics(job.result.lyrics, job.result.lyrics_source);
          setJob(null);
          setSourceStatus('Instrumental and vocals are ready.');
          updateVersionButtons();
          if (state.stems.instrumental) setVersion('instrumental');
          toast('Your instrumental is ready.');
          return;
        }
        if (job.status === 'failed') {
          if (job.result.lyrics) renderLyrics(job.result.lyrics, job.result.lyrics_source);
          setJob(null);
          setSourceStatus(job.error || job.message || 'Stem processing failed', true);
          throw new Error(job.error || job.message || 'Stem processing failed');
        }
      } catch (error) {
        if (String(error.message).includes('HTTP')) continue;
        setJob(null);
        toast(error.message, true);
        return;
      }
    }
  }

  function renderLyrics(lines, provider) {
    state.lyrics = Array.isArray(lines) ? lines : [];
    state.synced = state.lyrics.some(line => Number.isFinite(line.time));
    state.activeLyric = -1;
    els.lyricsScroll.innerHTML = '';
    if (!state.lyrics.length) {
      resetLyrics();
      els.lyricsEmpty.querySelector('p').textContent = 'No lyrics matched this track.';
      return;
    }
    state.lyrics.forEach((line, index) => {
      const button = document.createElement('button');
      button.className = `lyric-line${state.synced ? '' : ' plain'}`;
      button.textContent = line.text || '♪';
      button.dataset.index = index;
      if (Number.isFinite(line.time)) {
        button.addEventListener('click', () => { els.player.currentTime = line.time; });
      }
      els.lyricsScroll.appendChild(button);
    });
    els.lyricsEmpty.hidden = true;
    els.lyricsRequest.hidden = true;
    els.lyricsScroll.hidden = false;
    els.lyricsProvider.textContent = state.synced ? `SYNCED / ${(provider || 'GAUDIO').toUpperCase()}` : 'PLAIN TEXT';
  }

  function syncLyrics(time) {
    if (!state.synced) return;
    let active = -1;
    for (let i = 0; i < state.lyrics.length; i++) {
      const timestamp = state.lyrics[i].time;
      if (Number.isFinite(timestamp) && timestamp <= time + 0.08) active = i;
      else if (Number.isFinite(timestamp) && timestamp > time) break;
    }
    if (active === state.activeLyric) return;
    state.activeLyric = active;
    els.lyricsScroll.querySelectorAll('.lyric-line').forEach((line, index) => {
      line.classList.toggle('active', index === active);
      line.classList.toggle('past', index < active);
    });
    const current = els.lyricsScroll.children[active];
    if (current) current.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  function updateTransport() {
    els.currentTime.textContent = fmt(els.player.currentTime);
    if (Number.isFinite(els.player.duration)) {
      els.duration.textContent = fmt(els.player.duration);
      els.seek.value = Math.round((els.player.currentTime / els.player.duration) * 1000) || 0;
    }
    syncLyrics(els.player.currentTime);
  }

  async function togglePlay() {
    if (!state.asset) return;
    if (state.audioContext?.state === 'suspended') await state.audioContext.resume();
    if (els.player.paused) {
      try { await els.player.play(); } catch (error) { toast(error.message, true); }
    } else els.player.pause();
  }

  async function ensureAudioGraph() {
    if (state.audioContext) return state.audioContext;
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) throw new Error('Web Audio is not supported on this device');
    const context = new AudioContext({ latencyHint: 'interactive' });
    state.audioContext = context;
    state.mediaSource = context.createMediaElementSource(els.player);
    state.mediaGain = context.createGain();
    state.mixDest = context.createMediaStreamDestination();
    state.dryDest = context.createMediaStreamDestination();
    state.mediaSource.connect(state.mediaGain);
    state.mediaGain.connect(context.destination);
    state.mediaGain.connect(state.mixDest);
    return context;
  }

  function impulseResponse(context, seconds = 2.8, decay = 3.2) {
    const length = Math.floor(context.sampleRate * seconds);
    const impulse = context.createBuffer(2, length, context.sampleRate);
    for (let channel = 0; channel < 2; channel++) {
      const data = impulse.getChannelData(channel);
      for (let i = 0; i < length; i++) {
        const early = i < context.sampleRate * 0.035 ? 0.2 : 1;
        data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / length, decay) * early;
      }
    }
    return impulse;
  }

  async function enableMicrophone() {
    if (state.micStream) { disableMicrophone(); return; }
    if (!navigator.mediaDevices?.getUserMedia) {
      toast('Microphone capture is not supported here', true); return;
    }
    els.micButton.disabled = true;
    try {
      const context = await ensureAudioGraph();
      await context.resume();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false
      });
      state.micStream = stream;
      state.micSource = context.createMediaStreamSource(stream);
      state.analyser = context.createAnalyser();
      state.analyser.fftSize = 512;
      state.monitorGain = context.createGain();
      state.monitorGain.gain.value = 0;
      state.monitorGain.connect(context.destination);

      const dryMonitor = context.createGain();
      dryMonitor.gain.value = 0.85;
      state.micSource.connect(dryMonitor);
      dryMonitor.connect(state.monitorGain);
      dryMonitor.connect(state.mixDest);
      dryMonitor.connect(state.dryDest);

      state.convolver = context.createConvolver();
      state.convolver.buffer = impulseResponse(context);
      state.wetGain = context.createGain();
      state.wetGain.gain.value = Number(els.reverb.value);
      state.micSource.connect(state.convolver);
      state.convolver.connect(state.wetGain);
      state.wetGain.connect(state.monitorGain);
      state.wetGain.connect(state.mixDest);
      state.micSource.connect(state.analyser);

      stream.getAudioTracks().forEach(track => track.addEventListener('ended', disableMicrophone, { once: true }));
      els.micButton.querySelector('span').textContent = 'MICROPHONE ENABLED';
      els.micButton.classList.add('active');
      els.micTag.textContent = 'LIVE';
      els.micTag.classList.add('on');
      els.voiceControls.hidden = false;
      updateMeter();
    } catch (error) {
      toast(`Microphone unavailable: ${error.message}`, true);
      if (state.micStream) disableMicrophone();
    } finally {
      els.micButton.disabled = false;
    }
  }

  function disableMicrophone() {
    stopRecording();
    cancelAnimationFrame(state.meterFrame);
    state.micStream?.getTracks().forEach(track => track.stop());
    try { state.micSource?.disconnect(); } catch {}
    try { state.monitorGain?.disconnect(); } catch {}
    state.micStream = null;
    state.micSource = null;
    state.analyser = null;
    els.micButton.querySelector('span').textContent = 'ENABLE MICROPHONE';
    els.micButton.classList.remove('active');
    els.micTag.textContent = 'OFF';
    els.micTag.classList.remove('on');
    els.voiceControls.hidden = true;
    els.micMeter.style.width = '0';
    els.micLevelText.textContent = '—';
  }

  function updateMeter() {
    if (!state.analyser) return;
    const samples = new Uint8Array(state.analyser.fftSize);
    state.analyser.getByteTimeDomainData(samples);
    let sum = 0;
    for (const sample of samples) {
      const value = (sample - 128) / 128;
      sum += value * value;
    }
    const rms = Math.sqrt(sum / samples.length);
    const level = Math.min(1, rms * 4.5);
    els.micMeter.style.width = `${level * 100}%`;
    els.micMeter.style.background = level > 0.86 ? 'var(--red)' : 'var(--lime)';
    els.micLevelText.textContent = level > 0.01 ? `${Math.round(level * 100)}%` : '—';
    state.meterFrame = requestAnimationFrame(updateMeter);
  }

  function recorderOptions() {
    const choices = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
    const mimeType = choices.find(type => MediaRecorder.isTypeSupported(type));
    return mimeType ? { mimeType, audioBitsPerSecond: 192000 } : {};
  }

  function startRecording() {
    if (!state.micStream || state.recording) return;
    if (!window.MediaRecorder) { toast('Recording is not supported here', true); return; }
    try {
      state.mixChunks = [];
      state.dryChunks = [];
      state.mixRecorder = new MediaRecorder(state.mixDest.stream, recorderOptions());
      state.dryRecorder = new MediaRecorder(state.dryDest.stream, recorderOptions());
      state.mixRecorder.ondataavailable = event => { if (event.data.size) state.mixChunks.push(event.data); };
      state.dryRecorder.ondataavailable = event => { if (event.data.size) state.dryChunks.push(event.data); };
      state.mixRecorder.onstop = showReview;
      state.mixRecorder.onerror = event => toast(event.error?.message || 'Recording failed', true);
      state.dryRecorder.start(1000);
      state.mixRecorder.start(1000);
      state.recording = true;
      state.recordStarted = Date.now();
      els.record.classList.add('recording');
      els.record.querySelector('span').textContent = 'STOP RECORDING';
      els.recordTimer = setInterval(() => {
        els.recordTime.textContent = fmt((Date.now() - state.recordStarted) / 1000).padStart(5, '0');
      }, 250);
    } catch (error) { toast(error.message, true); }
  }

  function stopRecording() {
    if (!state.recording) return;
    state.recording = false;
    clearInterval(state.recordTimer);
    els.record.classList.remove('recording');
    els.record.querySelector('span').textContent = 'RECORD PERFORMANCE';
    els.recordTime.textContent = '00:00';
    try { if (state.mixRecorder?.state !== 'inactive') state.mixRecorder.stop(); } catch {}
    try { if (state.dryRecorder?.state !== 'inactive') state.dryRecorder.stop(); } catch {}
  }

  function recordingDB() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open('more-than-karaoke', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('recordings');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }

  function presentReview(mixBlob, dryBlob) {
    if (!mixBlob.size && !dryBlob.size) return;
    state.reviewUrls.forEach(url => URL.revokeObjectURL(url));
    state.reviewUrls = [];
    const mixUrl = URL.createObjectURL(mixBlob.size ? mixBlob : dryBlob);
    const dryUrl = URL.createObjectURL(dryBlob);
    state.reviewUrls.push(mixUrl, dryUrl);
    els.reviewPlayer.src = mixUrl;
    els.downloadMix.href = mixUrl;
    els.downloadDry.href = dryUrl;
    els.review.hidden = false;
    els.reviewPlayer.play().catch(() => {});
  }

  function showReview() {
    const mixType = state.mixRecorder?.mimeType || 'audio/webm';
    const dryType = state.dryRecorder?.mimeType || mixType;
    const mixBlob = new Blob(state.mixChunks, { type: mixType });
    const dryBlob = new Blob(state.dryChunks, { type: dryType });
    presentReview(mixBlob, dryBlob);
    recordingDB().then(db => {
      const transaction = db.transaction('recordings', 'readwrite');
      transaction.objectStore('recordings').put({ mixBlob, dryBlob, created: Date.now() }, 'latest');
      transaction.oncomplete = () => db.close();
    }).catch(() => {});
  }

  async function restoreReview() {
    try {
      const db = await recordingDB();
      const request = db.transaction('recordings').objectStore('recordings').get('latest');
      request.onsuccess = () => {
        if (request.result) presentReview(request.result.mixBlob, request.result.dryBlob);
        db.close();
      };
      request.onerror = () => db.close();
    } catch {}
  }

  els.sourceForm.addEventListener('submit', event => {
    event.preventDefault();
    resolveSource(els.sourceUrl.value);
  });
  ['dragenter', 'dragover'].forEach(type => els.dropZone.addEventListener(type, event => {
    event.preventDefault(); els.dropZone.classList.add('dragging');
  }));
  ['dragleave', 'drop'].forEach(type => els.dropZone.addEventListener(type, event => {
    event.preventDefault(); els.dropZone.classList.remove('dragging');
  }));
  els.dropZone.addEventListener('drop', event => {
    const transfer = event.dataTransfer;
    const url = transfer.getData('text/uri-list') || transfer.getData('text/plain');
    if (url) resolveSource(url);
    else toast('Drop a link containing audio or video', true);
  });
  els.play.addEventListener('click', togglePlay);
  els.player.addEventListener('play', () => {
    els.playIcon.innerHTML = '<path d="M7 5h4v14H7zm6 0h4v14h-4z"/>';
    els.play.setAttribute('aria-label', 'Pause');
  });
  els.player.addEventListener('pause', () => {
    els.playIcon.innerHTML = '<path d="m8 5 11 7-11 7z"/>';
    els.play.setAttribute('aria-label', 'Play');
  });
  ['timeupdate', 'loadedmetadata', 'durationchange'].forEach(type => els.player.addEventListener(type, updateTransport));
  els.player.addEventListener('seeked', updateTransport);
  els.seek.addEventListener('input', () => {
    if (Number.isFinite(els.player.duration)) els.player.currentTime = Number(els.seek.value) / 1000 * els.player.duration;
  });
  els.loop.addEventListener('click', () => {
    els.player.loop = !els.player.loop;
    els.loop.classList.toggle('active', els.player.loop);
    els.loop.setAttribute('aria-pressed', String(els.player.loop));
  });
  document.querySelectorAll('[data-version]').forEach(button => button.addEventListener('click', () => setVersion(button.dataset.version)));
  els.stems.addEventListener('click', requestStems);
  els.lyricsRequest.addEventListener('click', requestStems);
  els.micButton.addEventListener('click', enableMicrophone);
  els.reverb.addEventListener('change', () => {
    if (state.wetGain) state.wetGain.gain.setTargetAtTime(Number(els.reverb.value), state.audioContext.currentTime, 0.025);
  });
  els.monitor.addEventListener('click', () => {
    const enabled = els.monitor.getAttribute('aria-checked') !== 'true';
    els.monitor.setAttribute('aria-checked', String(enabled));
    if (state.monitorGain) state.monitorGain.gain.setTargetAtTime(enabled ? 0.9 : 0, state.audioContext.currentTime, 0.02);
  });
  els.record.addEventListener('click', () => state.recording ? stopRecording() : startRecording());
  els.closeReview.addEventListener('click', () => {
    els.reviewPlayer.pause(); els.review.hidden = true;
  });
  window.addEventListener('beforeunload', () => {
    state.micStream?.getTracks().forEach(track => track.stop());
    state.reviewUrls.forEach(url => URL.revokeObjectURL(url));
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && state.audioContext?.state === 'suspended' && !els.player.paused) state.audioContext.resume();
  });

  health();
  restoreReview();
})();
