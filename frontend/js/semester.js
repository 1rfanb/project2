/* ============================================================
   semester.js — Controller for Semester Planner (Emerald Theme)
   APIs Used:
   - GET /api/semesters/<user_id>
   - POST /api/semesters
   - PUT /api/subjects/<subject_id>/semester
   - GET /api/subjects/<user_id>
   ============================================================ */

'use strict';

let currentUserId = null;
let allSemesters = [];
let allSubjects = [];
let activeAssignSemesterId = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  if (!currentUserId) return;

  await Promise.all([
    loadSubjects(),
    loadSemesters()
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

async function loadSubjects() {
  const res = await apiGet(`/api/subjects/${currentUserId}`);
  if (res.ok && res.data.subjects) {
    allSubjects = res.data.subjects;
  }
}

async function loadSemesters() {
  const grid = document.getElementById('semestersGrid');
  const emptyState = document.getElementById('semesterEmptyState');

  const res = await apiGet(`/api/semesters/${currentUserId}`);
  if (!res.ok || !res.data.semesters) {
    showToast(res.data.message || 'Failed to fetch semesters', 'error');
    if (grid) grid.innerHTML = `<p style="padding:20px;color:var(--danger);grid-column:1/-1;">Unable to load semesters.</p>`;
    return;
  }

  allSemesters = res.data.semesters;

  if (allSemesters.length === 0) {
    if (grid) grid.style.display = 'none';
    if (emptyState) emptyState.style.display = 'flex';
    return;
  }

  if (grid) grid.style.display = 'grid';
  if (emptyState) emptyState.style.display = 'none';

  grid.innerHTML = allSemesters.map(sem => {
    const semId = sem.semester_id || sem.id;
    const assigned = allSubjects.filter(s => s.semester_id === semId);

    return `
      <div class="card">
        <div class="card-header">
          <div>
            <span class="badge badge-green">SEMESTER ${sem.semester_number}</span>
            <h3 style="font-size:1.15rem;font-weight:700;color:var(--text-primary);margin-top:6px;">
              ${sem.academic_year || 'Academic Term'}
            </h3>
          </div>
          <button class="btn btn-sm btn-outline" onclick="openAssignModal(${semId}, ${sem.semester_number})">
            <i class="bi bi-pencil"></i> Assign Courses
          </button>
        </div>

        <div style="font-size:0.8rem;color:var(--text-muted);margin-bottom:12px;">
          ${sem.start_date ? formatDate(sem.start_date) : 'Start'} – ${sem.end_date ? formatDate(sem.end_date) : 'End'}
        </div>

        <div style="margin-bottom:14px;">
          <div style="font-size:0.75rem;font-weight:700;text-transform:uppercase;color:var(--text-muted);margin-bottom:8px;">
            Enrolled Subjects (${assigned.length}):
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            ${assigned.length === 0 ? '<span style="font-size:0.8rem;color:var(--text-muted);">No subjects assigned yet.</span>' : assigned.map(s => `
              <span class="badge badge-lime">${escapeHtml(s.name)}</span>
            `).join('')}
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function openAddSemesterModal() {
  document.getElementById('addSemesterForm').reset();
  const nextSem = (allSemesters.length || 0) + 1;
  document.getElementById('semNumber').value = nextSem;
  document.getElementById('semYear').value = `${new Date().getFullYear()}-${new Date().getFullYear() + 1}`;
  openModal('addSemesterModal');
}

async function submitAddSemester(e) {
  e.preventDefault();
  const semNum = document.getElementById('semNumber').value;
  const semYear = document.getElementById('semYear').value.trim();
  const start = document.getElementById('semStart').value;
  const end = document.getElementById('semEnd').value;

  if (!semNum) return;

  const btn = document.getElementById('saveSemesterBtn');
  btn.disabled = true;

  const res = await apiPost('/api/semesters', {
    user_id: currentUserId,
    semester_number: parseInt(semNum),
    academic_year: semYear || null,
    start_date: start || null,
    end_date: end || null
  });

  btn.disabled = false;

  if (res.ok) {
    showToast('Semester added successfully!', 'success');
    closeModal('addSemesterModal');
    await loadSemesters();
  } else {
    showToast(res.data.message || 'Failed to create semester', 'error');
  }
}

function openAssignModal(semesterId, semesterNumber) {
  activeAssignSemesterId = semesterId;
  document.getElementById('assignModalTitle').innerHTML = `<i class="bi bi-book text-green"></i> Assign Subjects to Semester ${semesterNumber}`;

  const container = document.getElementById('subjectChecklistContainer');
  if (allSubjects.length === 0) {
    container.innerHTML = `<p style="padding:14px;color:var(--text-muted);">No subjects found. Please create subjects first.</p>`;
  } else {
    container.innerHTML = allSubjects.map(s => {
      const isChecked = s.semester_id === semesterId;
      return `
        <label style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-radius:var(--radius-md);background:var(--bg-secondary);border:1px solid var(--border);cursor:pointer;">
          <span style="font-weight:600;color:var(--text-primary);font-size:0.875rem;">${escapeHtml(s.name)}</span>
          <input type="checkbox" ${isChecked ? 'checked' : ''} onchange="toggleSubjectSemester(${s.id}, this.checked)" style="width:18px;height:18px;accent-color:var(--primary);">
        </label>
      `;
    }).join('');
  }

  openModal('assignSubjectsModal');
}

async function toggleSubjectSemester(subjectId, isChecked) {
  const targetSemId = isChecked ? activeAssignSemesterId : null;
  const res = await apiPut(`/api/subjects/${subjectId}/semester`, {
    semester_id: targetSemId
  });

  if (res.ok) {
    showToast(isChecked ? 'Course assigned to semester!' : 'Course removed from semester.', 'info');
    await loadSubjects();
    await loadSemesters();
  } else {
    showToast(res.data.message || 'Failed to update assignment', 'error');
  }
}

function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add('active');
}

function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove('active');
}

function formatDate(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  return d.toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
}

function escapeHtml(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
