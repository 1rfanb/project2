/* ============================================================
   history.js — Controller for Study History (Emerald Redesign)
   APIs Used:
   - GET /api/study-plan-history/<user_id>
   - GET /api/study-plan-history/details/<history_id>?user_id=<user_id>
   - GET /api/study-session/summary/<user_id>
   ============================================================ */

'use strict';

let currentUserId = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  if (!currentUserId) return;

  await Promise.all([
    loadStreakSummary(currentUserId),
    loadStudyHistory(currentUserId)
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

async function loadStreakSummary(userId) {
  const res = await apiGet(`/api/study-session/summary/${userId}`);
  if (!res.ok || !res.data) return;

  const streak = res.data.study_streak_days || 0;
  const hours = res.data.total_actual_hours || 0;

  const badge = document.getElementById('streakBadge');
  const title = document.getElementById('streakTitle');
  const subtitle = document.getElementById('streakSubtitle');

  if (badge) badge.textContent = `${streak} Days Streak 🔥`;
  if (title) title.textContent = streak > 0 ? `${streak}-Day Streak Active!` : 'Start Your Study Streak Today!';
  if (subtitle) subtitle.textContent = `${hours} total study hours logged across completed sessions.`;
}

async function loadStudyHistory(userId) {
  const container = document.getElementById('historyListContainer');
  const emptyState = document.getElementById('historyEmptyState');

  const res = await apiGet(`/api/study-plan-history/${userId}`);
  if (!res.ok || !res.data.history) {
    showToast(res.data.message || 'Failed to retrieve history', 'error');
    if (container) container.innerHTML = `<p style="padding:20px;color:var(--danger);">Unable to load study history.</p>`;
    return;
  }

  const history = res.data.history;

  if (!history || history.length === 0) {
    if (container) container.style.display = 'none';
    if (emptyState) emptyState.style.display = 'flex';
    return;
  }

  if (container) container.style.display = 'flex';
  if (emptyState) emptyState.style.display = 'none';

  container.innerHTML = history.map(item => {
    const planData = item.plan_data || {};
    const sessions = planData.sessions || [];
    const isSemester = !!planData.semester_id;
    const typeBadge = isSemester ? '<span class="badge badge-green">Semester Plan</span>' : '<span class="badge badge-lime">Daily Plan</span>';
    const totalMinutes = planData.total_study_minutes || sessions.reduce((acc, s) => acc + (s.duration_minutes || s.study_duration || 0), 0);

    return `
      <div class="card card-hover" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;padding:18px 24px;">
        <div style="display:flex;align-items:center;gap:16px;">
          <div style="width:44px;height:44px;border-radius:var(--radius-md);background:var(--primary-xlight);color:var(--primary);display:flex;align-items:center;justify-content:center;font-size:20px;flex-shrink:0;">
            <i class="bi bi-calendar3"></i>
          </div>
          <div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
              ${typeBadge}
              <span style="font-size:0.75rem;color:var(--text-muted);">${formatDate(item.created_at)}</span>
            </div>
            <div style="font-weight:700;color:var(--text-primary);font-size:1rem;">
              Plan for ${item.plan_date || 'Study Day'}
            </div>
            <div style="font-size:0.8rem;color:var(--text-muted);margin-top:2px;">
              ${sessions.length} Planned Sessions · Total: ${totalMinutes} Minutes
            </div>
          </div>
        </div>

        <button class="btn btn-sm btn-secondary" onclick="viewHistoryDetails(${item.id})">
          <i class="bi bi-eye"></i> View Details
        </button>
      </div>
    `;
  }).join('');
}

async function viewHistoryDetails(historyId) {
  const modal = document.getElementById('planDetailsModal');
  const body = document.getElementById('planDetailsBody');
  body.innerHTML = `<div class="loading-state"><div class="spinner"></div><span>Loading plan breakdown...</span></div>`;
  openModal('planDetailsModal');

  const res = await apiGet(`/api/study-plan-history/details/${historyId}?user_id=${currentUserId}`);
  if (!res.ok || !res.data.history) {
    body.innerHTML = `<p style="color:var(--danger);padding:14px;">Failed to load plan details.</p>`;
    return;
  }

  const item = res.data.history;
  const planData = item.plan_data || {};
  const sessions = planData.sessions || [];

  body.innerHTML = `
    <div style="margin-bottom:14px;">
      <h3 style="font-size:1.1rem;font-weight:700;color:var(--text-primary);margin-bottom:4px;">Study Plan: ${item.plan_date}</h3>
      <p style="font-size:0.8rem;color:var(--text-muted);">Saved on ${formatDate(item.created_at)}</p>
    </div>

    <div style="display:flex;flex-direction:column;gap:10px;">
      ${sessions.length === 0 ? '<p style="color:var(--text-muted);">No sessions recorded in this plan.</p>' : sessions.map((s, idx) => `
        <div style="padding:12px 14px;border-radius:var(--radius-md);background:var(--bg-secondary);border:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
          <div>
            <div style="font-weight:700;color:var(--text-primary);font-size:0.875rem;">
              Session ${idx + 1}: ${escapeHtml(s.topic_name || s.topic || 'General Revision')}
            </div>
            <div style="font-size:0.75rem;color:var(--text-muted);margin-top:2px;">
              ${escapeHtml(s.subject_name || s.subject || '')}
            </div>
          </div>
          <span class="badge badge-green">${s.duration_minutes || s.study_duration || 50} mins</span>
        </div>
      `).join('')}
    </div>
  `;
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
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function escapeHtml(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
