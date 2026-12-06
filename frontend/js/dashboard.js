/* ============================================================
   dashboard.js — Intelligent Exam Planner Dashboard
   Electric Blue + Deep Black Dark Theme
   ============================================================ */

'use strict';

/* ─── Constants ─── */
const QUOTES = [
  '"Every expert was once a beginner. Keep going! ⚡"',
  '"Success is the sum of small efforts, repeated day in and day out. 💪"',
  '"Don\'t watch the clock; do what it does — keep going. ⏰"',
];

const DAYS_OF_WEEK = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

/* ─── State ─── */
let _weeklyChartInstance = null;
let _lastWeeklySummary = null;
let _subjectsList = [];
let _currentUserId = null;

/* ══════════════════════════════════════════════════════════
   ENTRY POINT
══════════════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', () => {
  // Auth guard
  if (!requireAuth()) return;

  // Apply saved theme (defaults to dark Blue+Black)
  initTheme();

  // Populate hero & topbar with user info
  populateUserInfo();

  // Init shell (sidebar active links + mobile toggle)
  initShell();

  // Wire up quick actions
  const qaLog = document.getElementById('qaLogSession');
  if (qaLog) {
    qaLog.addEventListener('click', (e) => {
      e.preventDefault();
      openSessionModal();
    });
  }

  // Wire up Profile & Settings triggers
  ['settingsNavLink', 'sidebarUserCard', 'topbarUserChip'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener('click', (e) => {
        e.preventDefault();
        openProfileSettingsModal();
      });
    }
  });

  // Redraw chart cleanly whenever theme changes
  window.addEventListener('themechange', () => {
    if (_lastWeeklySummary) {
      renderWeeklyChart(_lastWeeklySummary);
    }
  });

  // Load all dashboard data in parallel
  loadDashboard();
});

/* ══════════════════════════════════════════════════════════
   THEME
══════════════════════════════════════════════════════════ */
function initTheme() {
  const saved = typeof getStoredTheme === 'function'
    ? getStoredTheme()
    : (localStorage.getItem('examplanner_theme') || 'dark');
  applyTheme(saved);
}

function applyTheme(theme) {
  if (typeof applyAppTheme === 'function') {
    applyAppTheme(theme);
  } else {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('examplanner_theme', theme);
  }
}

function toggleTheme() {
  if (typeof toggleAppTheme === 'function') {
    toggleAppTheme();
  } else {
    const current = document.documentElement.getAttribute('data-theme') || 'dark';
    applyTheme(current === 'dark' ? 'light' : 'dark');
  }
}

/* ══════════════════════════════════════════════════════════
   USER INFO
══════════════════════════════════════════════════════════ */
function populateUserInfo() {
  const user = getUser();
  if (!user) return;

  _currentUserId = user.id;

  // Greeting (time-based)
  const hour = new Date().getHours();
  let greeting = 'Good morning';
  if (hour >= 12 && hour < 17) greeting = 'Good afternoon';
  else if (hour >= 17) greeting = 'Good evening';

  setTextSafe('heroGreeting', greeting);
  setTextSafe('heroName', user.name || 'Student');

  // Rotating quote
  const quoteIdx = Math.floor(Date.now() / (1000 * 60 * 60 * 8)) % QUOTES.length;
  setTextSafe('heroQuote', QUOTES[quoteIdx]);

  // Date display
  const now = new Date();
  setTextSafe('heroDay',  DAYS_OF_WEEK[now.getDay()]);
  setTextSafe('heroDate', `${now.getDate()} ${MONTHS[now.getMonth()]} ${now.getFullYear()}`);

  // Today's date in schedule label
  const todayLabel = now.toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });
  setTextSafe('todayScheduleDate', todayLabel);

  // Initials for avatars
  const initials = getInitials(user.name || 'S');
  setTextSafe('heroAvatar', initials);
  setTextSafe('sidebarAvatarInitials', initials);
  setTextSafe('topbarAvatarInitials',  initials);
  setTextSafe('sidebarUserName', user.name || 'Student');
  setTextSafe('topbarUserName',  user.name || 'Student');
}

function getInitials(name) {
  const parts = String(name).trim().split(/\s+/);
  if (parts.length === 1) return parts[0][0].toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/* ══════════════════════════════════════════════════════════
   MAIN DATA LOADER
══════════════════════════════════════════════════════════ */
async function loadDashboard() {
  const uid = _currentUserId;
  if (!uid) return;

  try {
    const [
      examsRes,
      subjectsRes,
      progressRes,
      summaryRes,
      planRes,
      weakRes,
    ] = await Promise.all([
      apiGet(`/api/exams/${uid}`),
      apiGet(`/api/subjects/${uid}`),
      apiGet(`/api/study-progress/${uid}`),
      apiGet(`/api/study-session/summary/${uid}`),
      apiGet(`/api/weekly-study-plan/${uid}`),
      apiGet(`/api/weak-topics/${uid}`),
    ]);

    // ── Subjects (store for modal too) ──
    const subjects = extractArray(subjectsRes, ['subjects', 'data']) || [];
    _subjectsList = subjects;
    populateSubjectDropdown(subjects);

    // ── Stats ──
    const exams    = extractArray(examsRes,    ['exams', 'data'])    || [];
    const progress = extractArray(progressRes, ['progress', 'topics', 'data']) || [];
    const summary  = summaryRes.ok ? (summaryRes.data || {}) : {};

    renderStats(exams, subjects, progress, summary);

    // ── Upcoming Exams ──
    renderUpcomingExams(exams);

    // ── Today's Schedule ──
    const plan = extractArray(planRes, ['plan', 'sessions', 'data', 'schedule']) || [];
    renderTodaySchedule(plan);

    // ── Progress Ring ──
    const avgProgress = computeAvgProgress(progress);
    renderProgressRing(avgProgress);

    // ── Weekly Chart ──
    renderWeeklyChart(summary);

    // ── Weak Topics ──
    const weakTopics = extractArray(weakRes, ['weak_topics', 'topics', 'data']) || [];
    renderWeakTopics(weakTopics);

  } catch (err) {
    console.error('[Dashboard] Load error:', err);
    showToast('Some dashboard data could not be loaded.', 'warning');
    // Show placeholders for failed sections
    renderUpcomingExams([]);
    renderTodaySchedule([]);
    renderWeakTopics([]);
    renderStats([], [], [], {});
    renderProgressRing(0);
    renderWeeklyChart({});
  }
}

/* ══════════════════════════════════════════════════════════
   STATS
══════════════════════════════════════════════════════════ */
function renderStats(exams, subjects, progress, summary) {
  const today = todayStr();

  // Total exams
  const totalExams = exams.length;
  setStatValue('statTotalExamsVal', totalExams);
  setTextSafe('statTotalExamsChg', `${totalExams} exam${totalExams !== 1 ? 's' : ''} scheduled`);

  // Upcoming exams (date >= today)
  const upcoming = exams.filter(e => (e.date || e.exam_date || '') >= today).length;
  setStatValue('statUpcomingVal', upcoming);
  const upcomingEl = document.getElementById('statUpcomingChg');
  if (upcomingEl) {
    upcomingEl.textContent = upcoming > 0 ? `${upcoming} coming up` : 'None due soon';
    upcomingEl.className = 'stat-change ' + (upcoming > 0 ? 'up' : '');
  }

  // Active subjects
  const activeSubjects = subjects.filter(s => !s.archived && !s.is_deleted).length || subjects.length;
  setStatValue('statSubjectsVal', activeSubjects);
  setTextSafe('statSubjectsChg', `${activeSubjects} active subject${activeSubjects !== 1 ? 's' : ''}`);

  // Completed topics
  const completed = progress.filter(p => {
    const pct = p.completion_percentage ?? p.progress ?? p.percentage ?? 0;
    return pct >= 100;
  }).length;
  setStatValue('statTopicsVal', completed);
  setTextSafe('statTopicsChg', `out of ${progress.length} topics`);

  // Streak
  const streak = summary.streak_days ?? summary.streak ?? 0;
  setStatValue('statStreakVal', streak);
  const streakEl = document.getElementById('statStreakChg');
  if (streakEl) {
    streakEl.textContent = streak > 0 ? `🔥 ${streak}-day streak!` : 'Start your streak today!';
    streakEl.className = 'stat-change ' + (streak > 0 ? 'up' : '');
  }

  // Overall progress %
  const avg = computeAvgProgress(progress);
  setStatValue('statProgressVal', `${avg}%`);
  const progEl = document.getElementById('statProgressChg');
  if (progEl) {
    progEl.textContent = avg >= 80 ? '🎉 Almost there!' : avg >= 50 ? '📈 Great progress!' : 'Keep studying!';
    progEl.className = 'stat-change up';
  }
}

function setStatValue(id, val) {
  const el = document.getElementById(id);
  if (!el) return;
  el.className = 'stat-value'; // remove skeleton
  el.style = '';

  const str = String(val).trim();
  const match = str.match(/^(-?\d+(?:\.\d+)?)(%?)$/);
  if (match && window.MotionEngine && typeof window.MotionEngine.countUp === 'function') {
    window.MotionEngine.countUp(el, Number(match[1]), {
      suffix: match[2] || '',
      duration: 680,
    });
  } else {
    el.textContent = val;
  }
}

/* ══════════════════════════════════════════════════════════
   UPCOMING EXAMS
══════════════════════════════════════════════════════════ */
function renderUpcomingExams(exams) {
  const container = document.getElementById('upcomingExamsList');
  if (!container) return;

  const today = todayStr();
  const upcoming = exams
    .filter(e => (e.date || e.exam_date || '') >= today)
    .sort((a, b) => {
      const da = a.date || a.exam_date || '';
      const db = b.date || b.exam_date || '';
      return da.localeCompare(db);
    })
    .slice(0, 5);

  if (!upcoming.length) {
    container.innerHTML = `
      <div class="empty-state" style="padding:32px 16px;">
        <div style="font-size:2.5rem;margin-bottom:8px;">🎉</div>
        <div class="empty-state-title" style="font-size:0.9rem;">No upcoming exams</div>
        <div class="empty-state-desc" style="font-size:0.78rem;">
          Add exams in <a href="exams.html">My Exams</a> to track countdowns.
        </div>
      </div>`;
    return;
  }

  container.innerHTML = upcoming.map((exam, idx) => {
    const dateStr  = exam.date || exam.exam_date || '';
    const days     = daysUntil(dateStr);
    const name     = exam.name || exam.exam_name || exam.title || 'Unnamed Exam';
    const subject  = exam.subject_name || exam.subject || '';
    const priority = (exam.priority || exam.importance || 'medium').toLowerCase();

    const countdownClass = days <= 3 ? 'countdown-urgent' : days <= 10 ? 'countdown-soon' : 'countdown-later';
    const countdownText  = days === 0 ? 'Today!' : days === 1 ? 'Tomorrow' : `${days}d`;

    const priorityClass = priority === 'high' ? 'badge-high' : priority === 'low' ? 'badge-low' : 'badge-medium';
    const priorityLabel = priority.charAt(0).toUpperCase() + priority.slice(1);

    return `
      <div class="exam-item motion-reveal-in" style="--stagger:${idx};">
        <div class="exam-countdown ${countdownClass}">${escapeHtml(countdownText)}</div>
        <div class="exam-info">
          <div class="exam-name">${escapeHtml(name)}</div>
          <div class="exam-meta">
            ${subject ? `<span>${escapeHtml(subject)}</span> · ` : ''}
            <span>${formatDate(dateStr)}</span>
          </div>
        </div>
        <span class="badge ${priorityClass}">${escapeHtml(priorityLabel)}</span>
      </div>`;
  }).join('');
}

/* ══════════════════════════════════════════════════════════
   TODAY'S SCHEDULE
══════════════════════════════════════════════════════════ */
function renderTodaySchedule(plan) {
  const container = document.getElementById('todayScheduleList');
  if (!container) return;

  const todayName = DAYS_OF_WEEK[new Date().getDay()].toLowerCase();
  const todayDate = todayStr();

  // Filter sessions for today — API may return by day name or by date
  const sessions = plan.filter(s => {
    const day  = (s.day || '').toLowerCase();
    const date = s.date || s.session_date || '';
    return day === todayName || date === todayDate;
  });

  if (!sessions.length) {
    container.innerHTML = `
      <div class="empty-state" style="padding:28px 16px;">
        <div style="font-size:2rem;margin-bottom:8px;">😌</div>
        <div class="empty-state-title" style="font-size:0.875rem;">No sessions planned today</div>
        <div class="empty-state-desc" style="font-size:0.75rem;">
          Use the <a href="daily-planner.html">AI Planner</a> to generate your study plan.
        </div>
      </div>`;
    return;
  }

  container.innerHTML = sessions.map((s, idx) => {
    const topic    = s.topic || s.topic_name || s.name || 'Study Session';
    const duration = s.duration || s.duration_minutes || 60;
    const done     = !!(s.completed || s.done || s.status === 'completed');
    const doneClass = done ? 'done' : '';
    const checkClass = done ? 'schedule-check checked' : 'schedule-check';

    return `
      <div class="schedule-item motion-reveal-in ${doneClass}" id="schedItem_${idx}" style="--stagger:${idx};">
        <button class="${checkClass}" id="schedCheck_${idx}"
                onclick="toggleScheduleItem(${idx})" title="Mark as done"></button>
        <div class="schedule-info">
          <div class="schedule-topic">${escapeHtml(topic)}</div>
          <div class="schedule-duration">⏱ ${duration} min${duration > 60 ? ` (${Math.floor(duration/60)}h ${duration%60}m)` : ''}</div>
        </div>
        <span class="badge ${done ? 'badge-green' : 'badge-gray'}" id="schedBadge_${idx}">
          ${done ? 'Done' : 'Pending'}
        </span>
      </div>`;
  }).join('');
}

function toggleScheduleItem(idx) {
  const item    = document.getElementById(`schedItem_${idx}`);
  const check   = document.getElementById(`schedCheck_${idx}`);
  const badge   = document.getElementById(`schedBadge_${idx}`);
  const topic   = item && item.querySelector('.schedule-topic');

  if (!item || !check || !badge) return;

  const isDone = check.classList.contains('checked');
  if (isDone) {
    check.classList.remove('checked', 'just-checked');
    badge.className = 'badge badge-gray';
    badge.textContent = 'Pending';
    item.classList.remove('done');
    if (topic) topic.style.textDecoration = '';
  } else {
    check.classList.add('checked', 'just-checked');
    badge.className = 'badge badge-green';
    badge.textContent = 'Done';
    item.classList.add('done');
    if (topic) topic.style.textDecoration = 'line-through';
    if (window.MotionEngine && typeof window.MotionEngine.burstSparks === 'function') {
      window.MotionEngine.burstSparks(check, 12);
    }
    setTimeout(() => check.classList.remove('just-checked'), 450);
  }
}

/* ══════════════════════════════════════════════════════════
   PROGRESS RING
══════════════════════════════════════════════════════════ */
function renderProgressRing(pct) {
  const ring  = document.getElementById('progressRing');
  const label = document.getElementById('progressRingPct');
  if (!ring || !label) return;

  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  if (window.MotionEngine && typeof window.MotionEngine.countUp === 'function') {
    window.MotionEngine.countUp(label, clamped, { suffix: '%', duration: 820 });
  } else {
    label.textContent = `${clamped}%`;
  }

  // Smooth cubic-out ring sweep from 0 → pct
  const start = performance.now();
  const duration = 820;
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const current = Math.round(clamped * eased);
    ring.style.background =
      `conic-gradient(var(--primary) ${current}%, var(--divider) 0%)`;
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

function computeAvgProgress(progress) {
  if (!progress || !progress.length) return 0;
  const total = progress.reduce((sum, p) => {
    const pct = p.completion_percentage ?? p.progress ?? p.percentage ?? 0;
    return sum + Number(pct);
  }, 0);
  return Math.round(total / progress.length);
}

/* ══════════════════════════════════════════════════════════
   WEEKLY CHART
══════════════════════════════════════════════════════════ */
function renderWeeklyChart(summary) {
  _lastWeeklySummary = summary || {};
  const canvas = document.getElementById('weeklyChart');
  if (!canvas) return;

  // Destroy existing chart
  if (_weeklyChartInstance) {
    _weeklyChartInstance.destroy();
    _weeklyChartInstance = null;
  }

  // Build 7-day data (Mon → Sun by convention)
  const dayLabels = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  let hours = [0, 0, 0, 0, 0, 0, 0];

  // Try different shapes the backend might return
  if (summary.daily_hours && Array.isArray(summary.daily_hours)) {
    hours = summary.daily_hours.slice(0, 7).map(Number);
  } else if (summary.weekly_data && typeof summary.weekly_data === 'object') {
    dayLabels.forEach((d, i) => {
      hours[i] = Number(summary.weekly_data[d] || summary.weekly_data[d.toLowerCase()] || 0);
    });
  } else if (summary.sessions && Array.isArray(summary.sessions)) {
    // sessions array: { date: 'YYYY-MM-DD', duration_minutes: N }
    const now = new Date();
    summary.sessions.forEach(s => {
      const d  = new Date(s.date || s.session_date || now);
      const wd = d.getDay(); // 0=Sun
      const idx = wd === 0 ? 6 : wd - 1; // Mon=0
      hours[idx] += (s.duration_minutes || s.duration || 0) / 60;
    });
    hours = hours.map(h => Math.round(h * 10) / 10);
  }

  const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
  const textColor   = isDark ? '#94A3B8' : '#475569';
  const gridColor   = isDark ? 'rgba(59, 130, 246, 0.14)' : 'rgba(37, 99, 235, 0.12)';

  _weeklyChartInstance = new Chart(canvas, {
    type: 'bar',
    data: {
      labels: dayLabels,
      datasets: [{
        label: 'Hours',
        data: hours,
        backgroundColor: hours.map((_, i) => {
          // Highlight today in bright light-blue, other days electric blue
          const todayIdx = (new Date().getDay() + 6) % 7; // Mon=0
          return i === todayIdx
            ? 'rgba(96, 165, 250, 0.92)'
            : 'rgba(37, 99, 235, 0.72)';
        }),
        borderColor: hours.map((_, i) => {
          const todayIdx = (new Date().getDay() + 6) % 7;
          return i === todayIdx ? '#60A5FA' : '#3B82F6';
        }),
        borderWidth: 2,
        borderRadius: 8,
        borderSkipped: false,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` ${ctx.parsed.y} hrs`,
          },
          backgroundColor: isDark ? '#0B1120' : '#FFFFFF',
          titleColor: isDark ? '#F8FAFC' : '#0F172A',
          bodyColor: isDark ? '#60A5FA' : '#2563EB',
          borderColor: isDark ? '#1E293B' : '#CBD5E1',
          borderWidth: 1,
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: textColor, font: { size: 11, weight: '600' } },
        },
        y: {
          beginAtZero: true,
          grid: { color: gridColor },
          ticks: {
            color: textColor,
            font: { size: 10 },
            callback: v => `${v}h`,
            stepSize: 1,
          },
        },
      },
    },
  });
}

/* ══════════════════════════════════════════════════════════
   WEAK TOPICS
══════════════════════════════════════════════════════════ */
function renderWeakTopics(topics) {
  const container = document.getElementById('weakTopicsList');
  if (!container) return;

  const top3 = topics.slice(0, 3);

  if (!top3.length) {
    container.innerHTML = `
      <div class="empty-state" style="padding:24px 16px;">
        <div style="font-size:2rem;margin-bottom:6px;">🌟</div>
        <div class="empty-state-title" style="font-size:0.875rem;">No weak topics found!</div>
        <div class="empty-state-desc" style="font-size:0.75rem;">Keep studying to get personalised recommendations.</div>
      </div>`;
    return;
  }

  container.innerHTML = top3.map((t, idx) => {
    const name  = t.topic || t.topic_name || t.name || 'Unknown Topic';
    const score = t.score ?? t.accuracy ?? t.percentage ?? null;
    const scoreText = score !== null ? `${Math.round(score)}%` : 'Needs work';

    return `
      <div class="weak-topic-item motion-reveal-in" style="--stagger:${idx};">
        <div class="weak-dot"></div>
        <div class="weak-name">${escapeHtml(name)}</div>
        <div class="weak-score">${escapeHtml(scoreText)}</div>
      </div>`;
  }).join('');
}

/* ══════════════════════════════════════════════════════════
   STUDY SESSION MODAL
══════════════════════════════════════════════════════════ */
function populateSubjectDropdown(subjects) {
  const sel = document.getElementById('sessionSubject');
  if (!sel) return;
  // Keep placeholder, append subjects
  subjects.forEach(s => {
    const opt = document.createElement('option');
    opt.value = s.id || s.subject_id || '';
    opt.textContent = s.name || s.subject_name || 'Subject';
    sel.appendChild(opt);
  });
}

function openSessionModal() {
  // Set default date to today
  const dateInput = document.getElementById('sessionDate');
  if (dateInput) dateInput.value = todayStr();

  const overlay = document.getElementById('sessionModal');
  if (overlay) overlay.classList.add('active');
  document.body.style.overflow = 'hidden';
}

function closeSessionModal() {
  const overlay = document.getElementById('sessionModal');
  if (overlay) overlay.classList.remove('active');
  document.body.style.overflow = '';
}

async function saveStudySession() {
  const btn      = document.getElementById('saveSessionBtn');
  const subjectId = document.getElementById('sessionSubject')?.value;
  const topic    = document.getElementById('sessionTopic')?.value?.trim();
  const date     = document.getElementById('sessionDate')?.value;
  const duration = document.getElementById('sessionDuration')?.value;
  const notes    = document.getElementById('sessionNotes')?.value?.trim();

  if (!topic) {
    showToast('Please enter a topic name.', 'error');
    document.getElementById('sessionTopic')?.focus();
    return;
  }
  if (!date) {
    showToast('Please select a date.', 'error');
    return;
  }
  if (!duration || isNaN(parseInt(duration)) || parseInt(duration) < 1) {
    showToast('Please enter a valid duration in minutes.', 'error');
    document.getElementById('sessionDuration')?.focus();
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner spinner-sm"></span> Saving…';
  }

  const parsedDuration = parseInt(duration) || 50;
  const payload = {
    user_id:          _currentUserId,
    topic,
    date,
    session_date:     date,
    duration_minutes: parsedDuration,
    actual_minutes:   parsedDuration,
    planned_minutes:  parsedDuration,
    notes:            notes || '',
  };
  if (subjectId) payload.subject_id = parseInt(subjectId) || subjectId;

  const res = await apiPost('/api/study-session/log', payload);

  if (btn) {
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-check2"></i> Save Session';
  }

  if (res.ok) {
    showToast('Study session logged! 📚', 'success');
    closeSessionModal();
    // Reset form
    ['sessionSubject','sessionTopic','sessionDate','sessionDuration','sessionNotes'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = id === 'sessionSubject' ? '' : '';
    });
    // Reload streak/stats area silently
    loadDashboard();
  } else {
    const msg = res.data?.message || res.data?.error || 'Failed to save session.';
    showToast(msg, 'error');
  }
}

// Close modal on overlay click
document.addEventListener('click', (e) => {
  const overlay = document.getElementById('sessionModal');
  if (overlay && e.target === overlay) closeSessionModal();
});

// Close modal on Escape key
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeSessionModal();
});

/* ══════════════════════════════════════════════════════════
   HELPERS
══════════════════════════════════════════════════════════ */

/** Set element's textContent safely */
function setTextSafe(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text ?? '';
}

/** Today as 'YYYY-MM-DD' */
function todayStr() {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${mm}-${dd}`;
}

/** Days until a 'YYYY-MM-DD' date string */
function daysUntil(dateStr) {
  if (!dateStr) return Infinity;
  const target = new Date(dateStr + 'T00:00:00');
  const now    = new Date();
  now.setHours(0, 0, 0, 0);
  const diff = target - now;
  return Math.max(0, Math.ceil(diff / (1000 * 60 * 60 * 24)));
}

/**
 * Try multiple key names to extract array from API response.
 * @param {object} res  — { ok, data, ... }
 * @param {string[]} keys  — ordered list of keys to try
 */
function extractArray(res, keys) {
  if (!res || !res.ok || !res.data) return null;
  const d = res.data;
  for (const key of keys) {
    if (Array.isArray(d[key])) return d[key];
  }
  if (Array.isArray(d)) return d;
  return null;
}

/* ══════════════════════════════════════════════════════════
   PROFILE & SETTINGS MODAL
══════════════════════════════════════════════════════════ */
async function openProfileSettingsModal() {
  const overlay = document.getElementById('profileSettingsModal');
  if (!overlay) return;
  overlay.classList.add('active');

  try {
    const res = await apiGet('/api/profile');
    if (res.ok && res.data?.user) {
      const u = res.data.user;
      const pts = res.data.gamification || {};
      const nameEl = document.getElementById('profName');
      const userEl = document.getElementById('profUsername');
      const goalEl = document.getElementById('profDailyGoal');
      const visEl = document.getElementById('profLeaderboardVisible');
      const emailEl = document.getElementById('profEmail');
      const xpEl = document.getElementById('profXpSummary');

      if (nameEl) nameEl.value = u.name || '';
      if (userEl) userEl.value = u.username || '';
      if (emailEl) emailEl.textContent = u.email || '';
      if (goalEl) goalEl.value = u.daily_study_goal_minutes || 120;
      if (visEl) visEl.checked = u.leaderboard_visible !== false && u.leaderboard_visible !== 0;
      if (xpEl) xpEl.textContent = `${pts.total_points || 0} XP • ${pts.current_streak_days || 0}d streak`;
    }
  } catch (err) {
    console.error('Error loading profile:', err);
  }
}

function closeProfileSettingsModal() {
  const overlay = document.getElementById('profileSettingsModal');
  if (overlay) overlay.classList.remove('active');
}

async function saveProfileSettings(e) {
  e.preventDefault();
  const btn = document.getElementById('saveProfileBtn');
  const name = document.getElementById('profName')?.value?.trim();
  const username = document.getElementById('profUsername')?.value?.trim();
  const dailyGoal = parseInt(document.getElementById('profDailyGoal')?.value || '120', 10);
  const leaderboardVisible = !!document.getElementById('profLeaderboardVisible')?.checked;

  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner spinner-sm"></span> Saving…';
  }

  const res = await apiPut('/api/profile', {
    name,
    username,
    daily_study_goal_minutes: dailyGoal,
    leaderboard_visible: leaderboardVisible,
  });

  if (btn) {
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-check2"></i> Save Changes';
  }

  if (res.ok && res.data?.user) {
    const existing = getUser() || {};
    saveUser({ ...existing, ...res.data.user });
    populateUserInfo();
    showToast('Profile & study settings updated!', 'success');
    closeProfileSettingsModal();
  } else {
    showToast(res.data?.message || 'Failed to update profile.', 'error');
  }
}

async function changeAccountPassword(e) {
  e.preventDefault();
  const curPwd = document.getElementById('profCurrentPwd')?.value || '';
  const newPwd = document.getElementById('profNewPwd')?.value || '';
  if (!curPwd || newPwd.length < 6) {
    showToast('New password must be at least 6 characters.', 'warning');
    return;
  }

  const res = await apiPost('/api/change-password', {
    current_password: curPwd,
    new_password: newPwd,
  });

  if (res.ok) {
    showToast('Password updated successfully!', 'success');
    if (document.getElementById('profCurrentPwd')) document.getElementById('profCurrentPwd').value = '';
    if (document.getElementById('profNewPwd')) document.getElementById('profNewPwd').value = '';
  } else {
    showToast(res.data?.message || 'Password update failed.', 'error');
  }
}
