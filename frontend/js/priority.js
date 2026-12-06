/* ============================================================
   priority.js — Controller for Study Priority & Recommendations (Emerald Theme)
   ============================================================ */

'use strict';

let currentUserId = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  if (!currentUserId) return;

  await loadAllPriorities(currentUserId);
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

async function loadAllPriorities(userId) {
  const [weakRes, recRes, revRes] = await Promise.all([
    apiGet(`/api/weak-topics/${userId}`),
    apiGet(`/api/study-recommendations/${userId}`),
    apiGet(`/api/revision-schedule/${userId}`)
  ]);

  const weakTopics = (weakRes.ok && weakRes.data.weak_topics) ? weakRes.data.weak_topics : [];
  const recommendations = (recRes.ok && recRes.data.recommendations) ? recRes.data.recommendations : [];
  const revisions = (revRes.ok && revRes.data.revision_schedule) ? revRes.data.revision_schedule : [];

  renderWeakTopics(weakTopics);
  renderIncompleteTopics(recommendations);
  renderRevisionTopics(revisions);

  const emptyState = document.getElementById('priorityEmptyState');
  const grid = document.getElementById('priorityColumnsGrid');

  if (weakTopics.length === 0 && recommendations.length === 0 && revisions.length === 0) {
    if (grid) grid.style.display = 'none';
    if (emptyState) emptyState.style.display = 'flex';
  } else {
    if (grid) grid.style.display = 'grid';
    if (emptyState) emptyState.style.display = 'none';
  }
}

function renderWeakTopics(list) {
  const container = document.getElementById('weakTopicsList');
  const countEl = document.getElementById('weakCount');
  if (countEl) countEl.textContent = list.length;
  if (!container) return;

  if (list.length === 0) {
    container.innerHTML = `<p style="padding:18px;text-align:center;color:var(--text-muted);font-size:0.85rem;">🎉 No critical weak topics identified!</p>`;
    return;
  }

  container.innerHTML = list.map(t => `
    <div class="priority-item-card urgent">
      <div style="font-weight:700;color:var(--text-primary);font-size:0.9rem;margin-bottom:4px;">
        ${escapeHtml(t.topic_name)}
      </div>
      <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:8px;">
        ${escapeHtml(t.subject_name || '')}
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.75rem;">
        <span style="color:var(--danger);font-weight:600;"><i class="bi bi-shield-slash"></i> Confidence: ${t.confidence_level || 1}/5</span>
        <span class="badge badge-red">Diff: ${t.difficulty || 4}/5</span>
      </div>
      <div style="margin-top:10px;">
        <a href="daily-planner.html" class="btn btn-sm btn-primary" style="width:100%;text-decoration:none;font-size:0.75rem;padding:4px 8px;">
          <i class="bi bi-play-circle"></i> Study Now
        </a>
      </div>
    </div>
  `).join('');
}

function renderIncompleteTopics(list) {
  const container = document.getElementById('incompleteTopicsList');
  const countEl = document.getElementById('incompleteCount');
  if (countEl) countEl.textContent = list.length;
  if (!container) return;

  if (list.length === 0) {
    container.innerHTML = `<p style="padding:18px;text-align:center;color:var(--text-muted);font-size:0.85rem;">No incomplete topics pending.</p>`;
    return;
  }

  container.innerHTML = list.slice(0, 10).map(t => `
    <div class="priority-item-card medium">
      <div style="font-weight:700;color:var(--text-primary);font-size:0.9rem;margin-bottom:4px;">
        ${escapeHtml(t.topic_name)}
      </div>
      <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:8px;">
        ${escapeHtml(t.subject_name || '')}
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.75rem;">
        <span style="color:var(--warning);font-weight:600;"><i class="bi bi-clock"></i> ~${t.estimated_duration || 50} mins</span>
        <span class="badge badge-orange">Priority: ${t.priority_score ? t.priority_score.toFixed(1) : 'Medium'}</span>
      </div>
    </div>
  `).join('');
}

function renderRevisionTopics(list) {
  const container = document.getElementById('revisionTopicsList');
  const countEl = document.getElementById('revisionCount');
  if (countEl) countEl.textContent = list.length;
  if (!container) return;

  if (list.length === 0) {
    container.innerHTML = `<p style="padding:18px;text-align:center;color:var(--text-muted);font-size:0.85rem;">No topics due for revision today.</p>`;
    return;
  }

  container.innerHTML = list.map(t => `
    <div class="priority-item-card revision">
      <div style="font-weight:700;color:var(--text-primary);font-size:0.9rem;margin-bottom:4px;">
        ${escapeHtml(t.topic_name)}
      </div>
      <div style="font-size:0.75rem;color:var(--text-muted);margin-bottom:8px;">
        ${escapeHtml(t.subject_name || '')}
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.75rem;">
        <span style="color:var(--info);font-weight:600;"><i class="bi bi-arrow-repeat"></i> ${t.revision_stage || 'Stage 1'}</span>
        <span class="badge badge-blue">${t.due_date ? 'Due Today' : 'Revision'}</span>
      </div>
    </div>
  `).join('');
}

function escapeHtml(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
