/* ============================================================
   analytics.js — Controller for Analytics & Visual Performance
   Electric Blue + Black Dark Theme
   Uses REAL backend data only:
   - GET /api/study-progress/<user_id>
   - GET /api/study-plan-history/<user_id>
   - GET /api/study-session/summary/<user_id>
   ============================================================ */

'use strict';

let progressChartInstance = null;
let topicDistributionChartInstance = null;
let historyTimeChartInstance = null;
let currentUserId = null;
let _cachedProgressList = [];
let _cachedWeeklyBreakdown = [];

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;
  initShell();
  initTheme();

  currentUserId = getUserId();
  if (!currentUserId) return;

  window.addEventListener('themechange', () => {
    if (_cachedProgressList.length) {
      renderSubjectProgressBarChart(_cachedProgressList);
      renderTopicStatusDoughnutChart(_cachedProgressList);
    }
    renderHistoryVelocityChart(_cachedWeeklyBreakdown);
  });

  await loadRealAnalytics(currentUserId);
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

async function loadRealAnalytics(userId) {
  const mainContainer = document.getElementById('analyticsChartsGrid');
  const emptyState = document.getElementById('analyticsEmptyState');

  const [progressRes, historyRes, sessionSummaryRes] = await Promise.all([
    apiGet(`/api/study-progress/${userId}`),
    apiGet(`/api/study-plan-history/${userId}`),
    apiGet(`/api/study-session/summary/${userId}`)
  ]);

  const progressList = (progressRes.ok && progressRes.data.study_progress) ? progressRes.data.study_progress : [];
  const historyList = (historyRes.ok && historyRes.data.history) ? historyRes.data.history : [];
  const sessionSummary = (sessionSummaryRes.ok && sessionSummaryRes.data) ? sessionSummaryRes.data : {};

  // Calculate Summary Metrics
  let totalCompleted = 0;
  let totalTopics = 0;
  progressList.forEach(item => {
    totalCompleted += parseInt(item.completed_topics || 0);
    totalTopics += parseInt(item.total_topics || 0);
  });

  const completionPct = totalTopics > 0 ? (totalCompleted / totalTopics) * 100 : 0;
  const adherence = sessionSummary.adherence_percentage || 0;
  const streak = sessionSummary.study_streak_days || 0;
  const hours = sessionSummary.total_actual_hours || 0;

  // Academic Readiness Score combining syllabus completion (60%) and session consistency (40%)
  const readinessScore = Math.min(100, Math.round((completionPct * 0.6) + (Math.min(adherence, 100) * 0.4)));

  const readinessEl = document.getElementById('statReadinessScore');
  const streakEl = document.getElementById('statStreakDays');
  const hoursEl = document.getElementById('statLoggedHours');
  const adherenceEl = document.getElementById('statAdherenceRate');

  if (readinessEl) readinessEl.textContent = `${readinessScore}%`;
  if (streakEl) streakEl.textContent = `${streak}d 🔥`;
  if (hoursEl) hoursEl.textContent = `${hours} hrs`;
  if (adherenceEl) adherenceEl.textContent = `${adherence}%`;

  if (progressList.length === 0) {
    if (mainContainer) mainContainer.style.display = 'none';
    if (emptyState) emptyState.style.display = 'flex';
    return;
  }

  if (mainContainer) mainContainer.style.display = 'grid';
  if (emptyState) emptyState.style.display = 'none';

  renderSubjectProgressBarChart(progressList);
  renderTopicStatusDoughnutChart(progressList);
  renderHistoryVelocityChart(sessionSummary.weekly_breakdown || []);
}

function renderSubjectProgressBarChart(progressList) {
  _cachedProgressList = progressList || [];
  const canvas = document.getElementById('progressSubjectChart');
  if (!canvas) return;

  const labels = progressList.map(item => item.subject_name);
  const data = progressList.map(item => parseFloat(item.progress_percentage || 0));

  if (progressChartInstance) progressChartInstance.destroy();

  const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
  const tickColor = isDark ? '#94A3B8' : '#475569';
  const gridColor = isDark ? 'rgba(59, 130, 246, 0.14)' : 'rgba(37, 99, 235, 0.1)';
  const blueShades = ['#2563EB', '#3B82F6', '#60A5FA', '#1D4ED8', '#93C5FD'];

  progressChartInstance = new Chart(canvas, {
    type: 'bar',
    data: {
      labels: labels,
      datasets: [{
        label: 'Completion %',
        data: data,
        backgroundColor: data.map((_, i) => blueShades[i % blueShades.length]),
        borderColor: '#60A5FA',
        borderWidth: 1.5,
        borderRadius: 8
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          beginAtZero: true,
          max: 100,
          ticks: { color: tickColor, callback: val => val + '%' },
          grid: { color: gridColor }
        },
        x: {
          grid: { display: false },
          ticks: { color: tickColor }
        }
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: isDark ? '#0B1120' : '#FFFFFF',
          titleColor: isDark ? '#F8FAFC' : '#0F172A',
          bodyColor: isDark ? '#60A5FA' : '#2563EB',
          borderColor: isDark ? '#1E293B' : '#CBD5E1',
          borderWidth: 1
        }
      }
    }
  });
}

function renderTopicStatusDoughnutChart(progressList) {
  const canvas = document.getElementById('topicDistributionChart');
  if (!canvas) return;

  let completed = 0;
  let learning = 0;
  let pending = 0;

  progressList.forEach(item => {
    completed += parseInt(item.completed_topics || 0);
    learning += parseInt(item.learning_topics || 0);
    pending += parseInt(item.pending_topics || 0);
  });

  const total = completed + learning + pending;
  if (total === 0) {
    canvas.parentElement.innerHTML = '<p class="text-muted text-center p-4">No topics found in syllabus.</p>';
    return;
  }

  if (topicDistributionChartInstance) topicDistributionChartInstance.destroy();

  const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
  const tickColor = isDark ? '#94A3B8' : '#475569';

  topicDistributionChartInstance = new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels: ['Completed', 'In Progress', 'Pending'],
      datasets: [{
        data: [completed, learning, pending],
        backgroundColor: ['#2563EB', '#60A5FA', isDark ? '#1E293B' : '#CBD5E1'],
        borderColor: isDark ? '#111827' : '#FFFFFF',
        borderWidth: 3,
        hoverOffset: 6
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: 'bottom',
          labels: { color: tickColor, boxWidth: 14, font: { family: "'Plus Jakarta Sans', sans-serif" } }
        },
        tooltip: {
          backgroundColor: isDark ? '#0B1120' : '#FFFFFF',
          titleColor: isDark ? '#F8FAFC' : '#0F172A',
          bodyColor: isDark ? '#60A5FA' : '#2563EB',
          borderColor: isDark ? '#1E293B' : '#CBD5E1',
          borderWidth: 1
        }
      },
      cutout: '68%'
    }
  });
}

function renderHistoryVelocityChart(weeklyBreakdown) {
  _cachedWeeklyBreakdown = weeklyBreakdown || [];
  const canvas = document.getElementById('historyTimelineChart');
  if (!canvas) return;

  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const hoursData = [0, 0, 0, 0, 0, 0, 0];

  if (Array.isArray(weeklyBreakdown)) {
    weeklyBreakdown.forEach((item, idx) => {
      if (idx < 7) hoursData[idx] = parseFloat(item.hours || 0);
    });
  }

  if (historyTimeChartInstance) historyTimeChartInstance.destroy();

  const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
  const tickColor = isDark ? '#94A3B8' : '#475569';
  const gridColor = isDark ? 'rgba(59, 130, 246, 0.14)' : 'rgba(37, 99, 235, 0.1)';

  historyTimeChartInstance = new Chart(canvas, {
    type: 'line',
    data: {
      labels: days,
      datasets: [{
        label: 'Study Hours',
        data: hoursData,
        borderColor: '#3B82F6',
        backgroundColor: 'rgba(37, 99, 235, 0.18)',
        tension: 0.35,
        fill: true,
        pointBackgroundColor: '#60A5FA',
        pointBorderColor: '#FFFFFF',
        pointRadius: 5
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: {
          beginAtZero: true,
          ticks: { color: tickColor, callback: val => val + 'h' },
          grid: { color: gridColor }
        },
        x: {
          grid: { display: false },
          ticks: { color: tickColor }
        }
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: isDark ? '#0B1120' : '#FFFFFF',
          titleColor: isDark ? '#F8FAFC' : '#0F172A',
          bodyColor: isDark ? '#60A5FA' : '#2563EB',
          borderColor: isDark ? '#1E293B' : '#CBD5E1',
          borderWidth: 1
        }
      }
    }
  });
}
