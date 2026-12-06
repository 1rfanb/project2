/* ============================================================
   notifications.js — Controller for Exam Reminders & Alerts
   ============================================================ */

'use strict';

let currentUserId = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  await Promise.all([
    loadPreferences(),
    loadInAppNotifications(),
    loadLogs()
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

async function loadPreferences() {
  const res = await apiGet(`/api/notifications/preferences/${currentUserId}`);
  if (!res.ok || !res.data.preferences) return;

  const pref = res.data.preferences;
  document.getElementById('masterEmailToggle').checked = Boolean(pref.email_enabled);
  document.getElementById('remind7Days').checked = Boolean(pref.remind_7_days);
  document.getElementById('remind3Days').checked = Boolean(pref.remind_3_days);
  document.getElementById('remind1Day').checked = Boolean(pref.remind_1_day);
  document.getElementById('remindExamDay').checked = Boolean(pref.remind_exam_day);
  document.getElementById('notifEmailInput').value = pref.notification_email || '';
}

async function savePreferences() {
  const emailEnabled = document.getElementById('masterEmailToggle').checked;
  const remind7 = document.getElementById('remind7Days').checked;
  const remind3 = document.getElementById('remind3Days').checked;
  const remind1 = document.getElementById('remind1Day').checked;
  const remindExam = document.getElementById('remindExamDay').checked;
  const notifEmail = document.getElementById('notifEmailInput').value.trim();

  const saveBtn = document.getElementById('savePrefsBtn');
  saveBtn.disabled = true;
  saveBtn.innerHTML = '<span class="spinner spinner-sm"></span> Saving...';

  const res = await apiPost('/api/notifications/preferences', {
    user_id: currentUserId,
    email_enabled: emailEnabled,
    remind_7_days: remind7,
    remind_3_days: remind3,
    remind_1_day: remind1,
    remind_exam_day: remindExam,
    notification_email: notifEmail || null
  });

  saveBtn.disabled = false;
  saveBtn.innerHTML = '<i class="bi bi-check2-circle"></i> Save Reminder Preferences';

  if (res.ok) {
    showToast('Reminder preferences updated successfully!', 'success');
  } else {
    showToast(res.data.message || 'Failed to update preferences', 'error');
  }
}

async function sendTestEmail() {
  const testBtn = document.getElementById('testEmailBtn');
  const resultBox = document.getElementById('testResultBox');

  testBtn.disabled = true;
  testBtn.innerHTML = '<span class="spinner spinner-sm"></span> Sending test email...';
  resultBox.style.display = 'none';

  const res = await apiPost('/api/notifications/test-email', {
    user_id: currentUserId
  });

  testBtn.disabled = false;
  testBtn.innerHTML = '<i class="bi bi-send"></i> Send Test Exam Reminder Now';

  if (res.ok) {
    showToast('Test notification dispatched!', 'success');
    resultBox.style.display = 'block';
    resultBox.style.background = 'var(--primary-xlight)';
    resultBox.style.color = 'var(--primary-dark)';
    resultBox.style.border = '1px solid var(--border-strong)';
    resultBox.innerHTML = `<strong><i class="bi bi-check-circle"></i> Success:</strong> ${escapeHtml(res.data.message)}`;
    loadLogs();
  } else {
    showToast(res.data.message || 'Failed to dispatch test email', 'error');
    resultBox.style.display = 'block';
    resultBox.style.background = 'var(--danger-bg)';
    resultBox.style.color = 'var(--danger)';
    resultBox.style.border = '1px solid var(--danger)';
    resultBox.innerHTML = `<strong><i class="bi bi-exclamation-triangle"></i> Notice:</strong> ${escapeHtml(res.data.message || 'Failed to send test email')}`;
  }
}

async function loadLogs() {
  const res = await apiGet(`/api/notifications/logs/${currentUserId}`);
  const container = document.getElementById('logsTableContainer');
  if (!container) return;

  if (!res.ok || !res.data.logs || res.data.logs.length === 0) {
    container.innerHTML = `
      <div style="text-align:center;padding:40px;color:var(--text-muted);font-size:0.875rem;">
        <i class="bi bi-inbox" style="font-size:2rem;opacity:0.4;"></i>
        <p style="margin-top:8px;">No reminders dispatched yet. Reminders appear here when delivered.</p>
      </div>`;
    return;
  }

  container.innerHTML = `
    <table style="width:100%;border-collapse:collapse;font-size:0.85rem;text-align:left;">
      <thead>
        <tr style="border-bottom:2px solid var(--border);color:var(--text-muted);font-size:0.75rem;text-transform:uppercase;">
          <th style="padding:10px 14px;">Subject</th>
          <th style="padding:10px 14px;">Exam Date</th>
          <th style="padding:10px 14px;">Interval</th>
          <th style="padding:10px 14px;">Recipient</th>
          <th style="padding:10px 14px;">Status</th>
          <th style="padding:10px 14px;">Sent At</th>
        </tr>
      </thead>
      <tbody>
        ${res.data.logs.map(log => `
          <tr style="border-bottom:1px solid var(--divider);">
            <td style="padding:12px 14px;font-weight:600;color:var(--text-primary);">${escapeHtml(log.subject_name || 'Exam')}</td>
            <td style="padding:12px 14px;color:var(--text-secondary);">${escapeHtml(log.exam_date || 'N/A')}</td>
            <td style="padding:12px 14px;"><span class="badge badge-green">${formatReminderType(log.reminder_type)}</span></td>
            <td style="padding:12px 14px;color:var(--text-muted);">${escapeHtml(log.recipient_email)}</td>
            <td style="padding:12px 14px;">
              <span class="badge badge-${log.status === 'sent' ? 'green' : 'red'}">${log.status.toUpperCase()}</span>
            </td>
            <td style="padding:12px 14px;color:var(--text-muted);">${formatDate(log.sent_at)}</td>
          </tr>
        `).join('')}
      </tbody>
    </table>
  `;
}

function formatReminderType(t) {
  if (t === '7_days') return '7 Days Prior';
  if (t === '3_days') return '3 Days Prior';
  if (t === '1_day') return '1 Day Prior';
  if (t === 'exam_day') return 'Exam Day';
  if (t === 'test') return 'Manual Test';
  return t || 'Reminder';
}

function formatDate(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function escapeHtml(str) {
  if (!str) return '';
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

async function loadInAppNotifications() {
  const container = document.getElementById('inAppNotifContainer');
  const badge = document.getElementById('inAppUnreadBadge');
  if (!container) return;

  const res = await apiGet(`/api/user-notifications/${currentUserId}?limit=30`);
  if (!res.ok) {
    container.innerHTML = `<div style="padding:20px;color:var(--danger);font-size:0.875rem;">Failed to load in-app notifications.</div>`;
    return;
  }

  const unread = res.data.unread_count || 0;
  if (badge) {
    badge.style.display = unread > 0 ? 'inline-block' : 'none';
    badge.textContent = `${unread} Unread`;
  }

  const items = res.data.notifications || [];
  if (items.length === 0) {
    container.innerHTML = `
      <div style="text-align:center;padding:32px;color:var(--text-muted);font-size:0.875rem;">
        <i class="bi bi-bell-slash" style="font-size:1.8rem;opacity:0.4;"></i>
        <p style="margin-top:8px;">You're all caught up! No in-app notifications yet.</p>
      </div>`;
    return;
  }

  container.innerHTML = items.map(n => {
    const isRead = Boolean(n.is_read);
    return `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;padding:14px 16px;border-bottom:1px solid var(--divider);background:${isRead ? 'transparent' : 'rgba(37,99,235,0.08)'};border-radius:10px;margin-bottom:6px;">
        <div style="flex:1;">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <span style="width:8px;height:8px;border-radius:50%;background:${isRead ? 'var(--text-muted)' : 'var(--primary-light)'};flex-shrink:0;"></span>
            <strong style="color:var(--text-primary);font-size:0.9rem;">${escapeHtml(n.title || 'Notification')}</strong>
            <span style="font-size:0.72rem;color:var(--text-muted);">${formatDate(n.created_at)}</span>
          </div>
          <p style="margin:0;font-size:0.84rem;color:var(--text-secondary);line-height:1.45;">${escapeHtml(n.message || '')}</p>
        </div>
        <div>
          ${isRead
            ? `<span style="font-size:0.75rem;color:var(--text-muted);font-weight:600;">Read</span>`
            : `<button class="btn btn-sm btn-secondary" onclick="markNotificationRead(${n.id})">Mark Read</button>`
          }
        </div>
      </div>
    `;
  }).join('');
}

async function markNotificationRead(notifId) {
  const res = await apiPut(`/api/user-notifications/${notifId}/read`, {});
  if (res.ok) {
    showToast('Notification marked as read', 'success');
    await loadInAppNotifications();
  } else {
    showToast(res.data?.message || 'Failed to mark read', 'error');
  }
}

async function markAllNotificationsRead() {
  const btn = document.getElementById('markAllReadBtn');
  if (btn) btn.disabled = true;
  const res = await apiPut(`/api/user-notifications/${currentUserId}/read-all`, {});
  if (btn) btn.disabled = false;
  if (res.ok) {
    showToast('All notifications marked as read', 'success');
    await loadInAppNotifications();
  } else {
    showToast(res.data?.message || 'Failed to update notifications', 'error');
  }
}
