// focus.js — Focus Mode & Study Timer Controller with Web Audio API

let currentMode = 'pomodoro';
let initialMinutes = 25;
let remainingSeconds = 25 * 60;
let timerInterval = null;
let isRunning = false;

// Audio Context & Nodes
let audioCtx = null;
let currentSound = 'none';
let noiseSourceNode = null;
let gainNode = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  updateTimerDisplay();
  initFocusWaveCanvas();
  await loadSubjects();
  await loadFocusStats();
  await loadFocusHistory();
});

let waveRafId = null;
let wavePhase = 0;

function initFocusWaveCanvas() {
  const canvas = document.getElementById('focusWaveCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  function draw() {
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const activeSound = currentSound !== 'none';
    const active = activeSound || isRunning;
    canvas.classList.toggle('is-active', active);

    const ampBase = activeSound ? 11 : (isRunning ? 5.5 : 2);
    const speed = currentSound === 'binaural' ? 0.12 : (currentSound === 'white' ? 0.09 : 0.05);
    wavePhase += speed;

    const layers = [
      { color: 'rgba(56, 189, 248, 0.78)', freq: 0.025, amp: ampBase, offset: 0 },
      { color: 'rgba(59, 130, 246, 0.5)', freq: 0.038, amp: ampBase * 0.65, offset: 1.8 },
      { color: 'rgba(129, 140, 248, 0.35)', freq: 0.018, amp: ampBase * 0.45, offset: 3.4 },
    ];

    layers.forEach((layer) => {
      ctx.beginPath();
      for (let x = 0; x <= w; x += 3) {
        const env = Math.sin((x / w) * Math.PI);
        const y = h / 2 + Math.sin(x * layer.freq + wavePhase + layer.offset) * layer.amp * env;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = layer.color;
      ctx.lineWidth = 2;
      ctx.stroke();
    });

    waveRafId = requestAnimationFrame(draw);
  }

  if (!waveRafId) waveRafId = requestAnimationFrame(draw);
}

async function loadSubjects() {
  try {
    const res = await API.get('/api/subjects');
    const subjects = res.subjects || res.data || (Array.isArray(res) ? res : []);
    const select = document.getElementById('focusSubjectSelect');
    if (select && subjects.length > 0) {
      subjects.forEach(s => {
        const opt = document.createElement('option');
        opt.value = s.id;
        opt.textContent = s.name || s.subject_name;
        select.appendChild(opt);
      });
    }
  } catch (err) {
    console.error('Error loading subjects:', err);
  }
}

async function loadFocusStats() {
  try {
    const user = API.getCurrentUser();
    if (!user || !user.id) return;
    const res = await API.get(`/api/focus/stats/${user.id}`);
    const data = res.data || res;
    const stats = data.stats || {};
    const totalMins = Math.round((stats.total_focus_hours || 0) * 60);
    const totalSessions = stats.total_sessions || 0;
    document.getElementById('statTotalMinutes').textContent = `${totalMins} mins`;
    document.getElementById('statCompletedCount').textContent = totalSessions;
    document.getElementById('statPointsEarned').textContent = `+${totalSessions * 25} pts`;
    renderFocusHistory(data.recent_sessions || []);
  } catch (err) {
    console.error('Error loading focus stats:', err);
  }
}

async function loadFocusHistory() {
  try {
    const user = API.getCurrentUser();
    if (!user || !user.id) return;
    const res = await API.get(`/api/focus/stats/${user.id}`);
    const data = res.data || res;
    renderFocusHistory(data.recent_sessions || []);
  } catch (err) {
    console.error('Error loading history:', err);
    const container = document.getElementById('recentSessionsContainer');
    if (container) {
      container.innerHTML = `<p style="color:var(--danger); font-size:0.85rem;">Failed to load history.</p>`;
    }
  }
}

function renderFocusHistory(sessions) {
  const container = document.getElementById('recentSessionsContainer');
  if (!container) return;

  if (!sessions || sessions.length === 0) {
    container.innerHTML = '<p style="color:var(--text-muted); font-size:0.9rem;">No focus sessions logged yet. Start your first session above!</p>';
    return;
  }

  container.innerHTML = sessions.slice(0, 8).map(s => `
    <div style="display:flex; justify-content:space-between; align-items:center; padding:12px 0; border-bottom:1px solid var(--border);">
      <div style="display:flex; align-items:center; gap:12px;">
        <span style="width:10px; height:10px; border-radius:50%; background:${s.completed === false ? '#F59E0B' : '#3B82F6'}; box-shadow:0 0 8px ${s.completed === false ? 'rgba(245,158,11,0.5)' : 'rgba(59,130,246,0.6)'};"></span>
        <div>
          <div style="font-weight:700; font-size:0.9rem; color:var(--text-primary);">${escapeHtml(s.subject_name || 'General Focus')}</div>
          <div style="font-size:0.75rem; color:var(--text-muted);">${s.topic_name ? escapeHtml(s.topic_name) + ' &bull; ' : ''}${s.duration_minutes || 0} mins</div>
        </div>
      </div>
      <div style="text-align:right;">
        <span style="font-size:0.75rem; font-weight:700; padding:2px 8px; border-radius:6px; background:rgba(37,99,235,0.18); color:#60A5FA; border:1px solid rgba(59,130,246,0.3);">
          Logged
        </span>
        <div style="font-size:0.75rem; color:var(--text-muted); margin-top:2px;">${(s.created_at || '').slice(0, 10)}</div>
      </div>
    </div>
  `).join('');
}

// Timer Controls
function switchMode(mode, mins, btnEl = null) {
  if (isRunning) {
    if (!confirm('A timer is currently running. Switch modes and reset?')) return;
    pauseTimer();
  }
  currentMode = mode;
  initialMinutes = mins;
  remainingSeconds = mins * 60;
  updateTimerDisplay();

  // Update pills UI
  document.querySelectorAll('.mode-pill').forEach(btn => btn.classList.remove('active'));
  const targetBtn = btnEl || (typeof event !== 'undefined' && event?.target);
  if (targetBtn && targetBtn.classList) targetBtn.classList.add('active');
}

function updateTimerDisplay() {
  const m = Math.floor(remainingSeconds / 60);
  const s = remainingSeconds % 60;
  const str = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  document.getElementById('timerDigits').textContent = str;
  document.title = `${str} — Focus Timer`;

  const ring = document.getElementById('focusRingProgress');
  const dot = document.getElementById('focusOrbitDot');
  const total = Math.max(1, initialMinutes * 60);
  const progress = Math.min(1, Math.max(0, 1 - remainingSeconds / total));
  if (ring) {
    const circumference = 722.57; // 2 * Math.PI * 115
    ring.style.strokeDashoffset = (circumference * progress).toFixed(2);
  }
  if (dot) {
    const angle = progress * Math.PI * 2;
    const cx = 130 + 115 * Math.cos(angle);
    const cy = 130 + 115 * Math.sin(angle);
    dot.setAttribute('cx', cx.toFixed(2));
    dot.setAttribute('cy', cy.toFixed(2));
  }
}

function togglePlayPause() {
  if (isRunning) {
    pauseTimer();
  } else {
    startTimer();
  }
}

function startTimer() {
  if (remainingSeconds <= 0) remainingSeconds = initialMinutes * 60;
  isRunning = true;
  document.getElementById('playPauseIcon').className = 'bi bi-pause-fill';
  const container = document.querySelector('.timer-container');
  if (container) container.classList.add('is-running');

  timerInterval = setInterval(() => {
    remainingSeconds--;
    updateTimerDisplay();

    if (remainingSeconds <= 0) {
      clearInterval(timerInterval);
      isRunning = false;
      document.getElementById('playPauseIcon').className = 'bi bi-play-fill';
      if (container) container.classList.remove('is-running');
      playChime();
      if (window.MotionEngine && typeof window.MotionEngine.burstConfetti === 'function') {
        window.MotionEngine.burstConfetti({ originY: 0.4 });
      }
      logFocusSession(true);
    }
  }, 1000);
}

function pauseTimer() {
  isRunning = false;
  clearInterval(timerInterval);
  document.getElementById('playPauseIcon').className = 'bi bi-play-fill';
  const container = document.querySelector('.timer-container');
  if (container) container.classList.remove('is-running');
}

function resetTimer() {
  pauseTimer();
  remainingSeconds = initialMinutes * 60;
  updateTimerDisplay();
}

async function finishSessionEarly() {
  if (!confirm('Mark session finished early and save progress?')) return;
  const elapsedMinutes = Math.max(1, Math.round((initialMinutes * 60 - remainingSeconds) / 60));
  pauseTimer();
  await logFocusSession(true, elapsedMinutes);
  resetTimer();
}

async function logFocusSession(completed, overrideMinutes = null) {
  const subjectId = document.getElementById('focusSubjectSelect').value;
  const duration = overrideMinutes !== null ? overrideMinutes : initialMinutes;

  try {
    await API.post('/api/focus/log', {
      duration_minutes: duration,
      session_type: currentMode,
      subject_id: subjectId ? parseInt(subjectId, 10) : null,
      completed: completed,
      notes: `Focus session (${currentMode})`
    });

    alert(completed ? '🎉 Focus session complete! Logged successfully.' : 'Session saved.');
    await loadFocusStats();
    await loadFocusHistory();
  } catch (err) {
    console.error('Error logging focus session:', err);
  }
}

// Synthetic Ambient Audio via Web Audio API
function initAudioContext() {
  if (!audioCtx) {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    audioCtx = new AudioContextClass();
  }
  if (audioCtx.state === 'suspended') {
    audioCtx.resume();
  }
}

function setSound(type) {
  initAudioContext();
  stopSound();

  currentSound = type;
  document.querySelectorAll('.sound-badge').forEach(b => b.classList.remove('active'));

  if (type === 'none') {
    document.getElementById('soundNone').classList.add('active');
    return;
  }

  if (type === 'rain') {
    document.getElementById('soundRain').classList.add('active');
    startRainNoise();
  } else if (type === 'white') {
    document.getElementById('soundWhite').classList.add('active');
    startWhiteNoise();
  } else if (type === 'binaural') {
    document.getElementById('soundBinaural').classList.add('active');
    startBinauralBeat();
  }
}

function stopSound() {
  if (noiseSourceNode) {
    try { noiseSourceNode.stop(); } catch (e) {}
    try { noiseSourceNode.disconnect(); } catch (e) {}
    noiseSourceNode = null;
  }
}

function startWhiteNoise() {
  const bufferSize = audioCtx.sampleRate * 2;
  const noiseBuffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
  const output = noiseBuffer.getChannelData(0);
  for (let i = 0; i < bufferSize; i++) {
    output[i] = Math.random() * 2 - 1;
  }

  noiseSourceNode = audioCtx.createBufferSource();
  noiseSourceNode.buffer = noiseBuffer;
  noiseSourceNode.loop = true;

  gainNode = audioCtx.createGain();
  gainNode.gain.setValueAtTime(0.04, audioCtx.currentTime);

  noiseSourceNode.connect(gainNode);
  gainNode.connect(audioCtx.destination);
  noiseSourceNode.start();
}

function startRainNoise() {
  const bufferSize = audioCtx.sampleRate * 2;
  const noiseBuffer = audioCtx.createBuffer(1, bufferSize, audioCtx.sampleRate);
  const output = noiseBuffer.getChannelData(0);
  let b0 = 0, b1 = 0, b2 = 0;
  for (let i = 0; i < bufferSize; i++) {
    const white = Math.random() * 2 - 1;
    b0 = 0.99886 * b0 + white * 0.0555179;
    b1 = 0.99332 * b1 + white * 0.0750759;
    b2 = 0.96900 * b2 + white * 0.1538520;
    output[i] = (b0 + b1 + b2 + white * 0.5362) * 0.08;
  }

  noiseSourceNode = audioCtx.createBufferSource();
  noiseSourceNode.buffer = noiseBuffer;
  noiseSourceNode.loop = true;

  const filter = audioCtx.createBiquadFilter();
  filter.type = 'lowpass';
  filter.frequency.value = 800;

  gainNode = audioCtx.createGain();
  gainNode.gain.setValueAtTime(0.06, audioCtx.currentTime);

  noiseSourceNode.connect(filter);
  filter.connect(gainNode);
  gainNode.connect(audioCtx.destination);
  noiseSourceNode.start();
}

function startBinauralBeat() {
  const osc1 = audioCtx.createOscillator();
  const osc2 = audioCtx.createOscillator();
  osc1.type = 'sine';
  osc2.type = 'sine';
  osc1.frequency.value = 200; // Base carrier
  osc2.frequency.value = 240; // 40Hz difference for Gamma focus

  gainNode = audioCtx.createGain();
  gainNode.gain.setValueAtTime(0.05, audioCtx.currentTime);

  osc1.connect(gainNode);
  osc2.connect(gainNode);
  gainNode.connect(audioCtx.destination);

  osc1.start();
  osc2.start();

  noiseSourceNode = {
    stop: () => {
      osc1.stop();
      osc2.stop();
    },
    disconnect: () => {
      osc1.disconnect();
      osc2.disconnect();
    }
  };
}

function playChime() {
  initAudioContext();
  const osc = audioCtx.createOscillator();
  const gain = audioCtx.createGain();
  osc.type = 'sine';
  osc.frequency.setValueAtTime(587.33, audioCtx.currentTime); // D5
  osc.frequency.exponentialRampToValueAtTime(880, audioCtx.currentTime + 0.4); // A5

  gain.gain.setValueAtTime(0.15, audioCtx.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 1.2);

  osc.connect(gain);
  gain.connect(audioCtx.destination);
  osc.start();
  osc.stop(audioCtx.currentTime + 1.2);
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
