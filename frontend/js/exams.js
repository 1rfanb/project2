/* ============================================================
   exams.js — Controller for My Exams (Redesigned)
   APIs Used:
   - GET /api/exams/<user_id>
   - POST /api/exams
   - PUT /api/exams/<exam_id>
   - DELETE /api/exams/<exam_id>?user_id=<user_id>
   - GET /api/subjects/<user_id>
   ============================================================ */

'use strict';

let currentExams = [];
let userSubjects = [];
let currentUserId = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  if (!currentUserId) return;

  await Promise.all([
    loadSubjectOptions(),
    loadExams()
  ]);
});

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

async function loadSubjectOptions() {
  const res = await apiGet(`/api/subjects/${currentUserId}`);
  if (!res.ok || !res.data.subjects) return;

  userSubjects = res.data.subjects;
  const addSelect = document.getElementById('addExamSubject');
  const editSelect = document.getElementById('editExamSubject');

  const optionsHtml = userSubjects.map(s => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join('');
  if (addSelect) addSelect.innerHTML = `<option value="">— Select Subject —</option>` + optionsHtml;
  if (editSelect) editSelect.innerHTML = `<option value="">— Select Subject —</option>` + optionsHtml;
}

async function loadExams() {
  const container = document.getElementById('upcomingExamsGrid');
  if (container) {
    container.innerHTML = `<div class="loading-state" style="grid-column:1/-1;"><div class="spinner spinner-lg"></div><span>Loading examinations...</span></div>`;
  }

  const res = await apiGet(`/api/exams/${currentUserId}`);
  if (!res.ok || !res.data.exams) {
    showToast(res.data.message || 'Failed to fetch exams', 'error');
    if (container) container.innerHTML = `<p style="grid-column:1/-1;color:var(--danger);padding:20px;">Unable to load exams.</p>`;
    return;
  }

  currentExams = res.data.exams;
  renderExams();
}

function renderExams() {
  const upcomingContainer = document.getElementById('upcomingExamsGrid');
  const pastContainer = document.getElementById('pastExamsGrid');
  const emptyState = document.getElementById('examsEmptyState');
  const pastSection = document.getElementById('pastExamsSection');

  if (!currentExams || currentExams.length === 0) {
    upcomingContainer.style.display = 'none';
    if (pastSection) pastSection.style.display = 'none';
    emptyState.style.display = 'flex';
    return;
  }

  emptyState.style.display = 'none';
  upcomingContainer.style.display = 'grid';

  const today = new Date();
  today.setHours(0, 0, 0, 0);

  const upcoming = [];
  const past = [];

  currentExams.forEach(e => {
    const d = new Date(e.exam_date + 'T00:00:00');
    if (d >= today) {
      upcoming.push(e);
    } else {
      past.push(e);
    }
  });

  upcoming.sort((a, b) => new Date(a.exam_date) - new Date(b.exam_date));
  past.sort((a, b) => new Date(b.exam_date) - new Date(a.exam_date));

  if (upcoming.length === 0) {
    upcomingContainer.innerHTML = `
      <div style="grid-column:1/-1;text-align:center;padding:40px;color:var(--text-muted);">
        <p>No upcoming exams scheduled. All previous exams have concluded!</p>
      </div>`;
  } else {
    upcomingContainer.innerHTML = upcoming.map(e => createExamCard(e, false)).join('');
  }

  if (past.length > 0) {
    pastSection.style.display = 'block';
    pastContainer.innerHTML = past.map(e => createExamCard(e, true)).join('');
  } else {
    pastSection.style.display = 'none';
  }
}

function createExamCard(e, isPast) {
  const daysLeft = calcDaysLeft(e.exam_date);
  let countdownBadge = '';

  if (isPast) {
    countdownBadge = `<span class="countdown-pill countdown-past">Concluded</span>`;
  } else if (daysLeft === 0) {
    countdownBadge = `<span class="countdown-pill countdown-today">Today! 🔥</span>`;
  } else if (daysLeft === 1) {
    countdownBadge = `<span class="countdown-pill countdown-urgent">Tomorrow ⏰</span>`;
  } else if (daysLeft <= 3) {
    countdownBadge = `<span class="countdown-pill countdown-urgent">In ${daysLeft} days</span>`;
  } else {
    countdownBadge = `<span class="countdown-pill countdown-upcoming">In ${daysLeft} days</span>`;
  }

  const priorityColor = e.priority === 'high' ? 'badge-high' : (e.priority === 'low' ? 'badge-low' : 'badge-medium');

  return `
    <div class="exam-card">
      <div class="exam-card-header">
        <div>
          <span class="badge ${priorityColor}" style="text-transform:uppercase;">${e.priority || 'NORMAL'}</span>
          <h3 style="font-size:1.15rem;font-weight:700;color:var(--text-primary);margin-top:6px;">${escapeHtml(e.subject_name || 'Exam')}</h3>
        </div>
        ${countdownBadge}
      </div>

      <div class="exam-card-body">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;font-size:0.875rem;color:var(--text-secondary);">
          <i class="bi bi-calendar-event text-green"></i>
          <span>${formatDateFull(e.exam_date)}</span>
        </div>
        ${e.exam_time ? `
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;font-size:0.875rem;color:var(--text-secondary);">
            <i class="bi bi-clock text-green"></i>
            <span>${e.exam_time} ${e.duration_minutes ? `(${e.duration_minutes} mins)` : ''}</span>
          </div>` : ''}
        ${e.location ? `
          <div style="display:flex;align-items:center;gap:10px;font-size:0.82rem;color:var(--text-muted);">
            <i class="bi bi-geo-alt"></i>
            <span>${escapeHtml(e.location)}</span>
          </div>` : ''}
      </div>

      <div class="exam-card-footer">
        <a href="ai-assistant.html?subject_id=${e.subject_id}&mode=study_schedule" class="btn btn-sm btn-outline" style="font-size:0.75rem;text-decoration:none;">
          <i class="bi bi-robot"></i> AI Study Plan
        </a>
        <div style="display:flex;gap:6px;">
          <button class="icon-btn" onclick="openEditExamModal(${e.id})" title="Edit Exam" style="width:30px;height:30px;font-size:0.85rem;">
            <i class="bi bi-pencil"></i>
          </button>
          <button class="icon-btn" onclick="deleteExam(${e.id})" title="Delete Exam" style="width:30px;height:30px;font-size:0.85rem;color:var(--danger);">
            <i class="bi bi-trash"></i>
          </button>
        </div>
      </div>
    </div>
  `;
}

function calcDaysLeft(dateStr) {
  if (!dateStr) return 999;
  const target = new Date(dateStr + 'T00:00:00');
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  const diff = target - now;
  return Math.ceil(diff / (1000 * 60 * 60 * 24));
}

function formatDateFull(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr + 'T00:00:00');
  return d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
}

/* ─── ADD EXAM ─── */
function openAddExamModal() {
  document.getElementById('addExamForm').reset();
  const d = new Date();
  d.setDate(d.getDate() + 7);
  document.getElementById('addExamDate').value = d.toISOString().split('T')[0];
  openModal('addExamModal');
}

async function submitAddExam(e) {
  e.preventDefault();
  const subjectId = document.getElementById('addExamSubject').value;
  const examDate = document.getElementById('addExamDate').value;
  const examTime = document.getElementById('addExamTime').value;
  const duration = document.getElementById('addExamDuration').value;
  const priority = document.getElementById('addExamPriority').value;
  const location = document.getElementById('addExamLocation').value.trim();

  if (!subjectId || !examDate) return;

  const btn = document.getElementById('saveExamBtn');
  btn.disabled = true;

  const res = await apiPost('/api/exams', {
    user_id: currentUserId,
    subject_id: parseInt(subjectId),
    exam_date: examDate,
    exam_time: examTime || null,
    duration_minutes: duration ? parseInt(duration) : null,
    priority,
    location: location || null
  });

  btn.disabled = false;

  if (res.ok) {
    showToast('Examination added successfully!', 'success');
    closeModal('addExamModal');
    loadExams();
  } else {
    showToast(res.data.message || 'Failed to add exam', 'error');
  }
}

/* ─── EDIT EXAM ─── */
function openEditExamModal(examId) {
  const exam = currentExams.find(x => x.id === examId);
  if (!exam) return;

  document.getElementById('editExamId').value = exam.id;
  document.getElementById('editExamSubject').value = exam.subject_id;
  document.getElementById('editExamDate').value = exam.exam_date;
  document.getElementById('editExamTime').value = exam.exam_time || '';
  document.getElementById('editExamDuration').value = exam.duration_minutes || '';
  document.getElementById('editExamPriority').value = exam.priority || 'medium';
  document.getElementById('editExamLocation').value = exam.location || '';

  openModal('editExamModal');
}

async function submitEditExam(e) {
  e.preventDefault();
  const examId = document.getElementById('editExamId').value;
  const subjectId = document.getElementById('editExamSubject').value;
  const examDate = document.getElementById('editExamDate').value;
  const examTime = document.getElementById('editExamTime').value;
  const duration = document.getElementById('editExamDuration').value;
  const priority = document.getElementById('editExamPriority').value;
  const location = document.getElementById('editExamLocation').value.trim();

  const btn = document.getElementById('updateExamBtn');
  btn.disabled = true;

  const res = await apiPut(`/api/exams/${examId}`, {
    user_id: currentUserId,
    subject_id: parseInt(subjectId),
    exam_date: examDate,
    exam_time: examTime || null,
    duration_minutes: duration ? parseInt(duration) : null,
    priority,
    location: location || null
  });

  btn.disabled = false;

  if (res.ok) {
    showToast('Examination updated successfully!', 'success');
    closeModal('editExamModal');
    loadExams();
  } else {
    showToast(res.data.message || 'Failed to update exam', 'error');
  }
}

/* ─── DELETE EXAM ─── */
async function deleteExam(examId) {
  if (!confirm('Are you sure you want to delete this examination?')) return;
  const res = await apiDelete(`/api/exams/${examId}?user_id=${currentUserId}`);
  if (res.ok) {
    showToast('Examination removed.', 'info');
    loadExams();
  } else {
    showToast(res.data.message || 'Failed to delete exam', 'error');
  }
}

/* ─── MODAL HELPERS ─── */
function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('active');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('active');
}

function escapeHtml(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
