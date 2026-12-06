// leaderboard.js — Gamification & Leaderboard Controller

document.addEventListener('DOMContentLoaded', async () => {
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  await loadGamificationProfile();
  await loadLeaderboard();
});

async function loadGamificationProfile() {
  try {
    const user = API.getCurrentUser();
    if (!user || !user.id) return;
    const res = await API.get(`/api/gamification/status/${user.id}`);
    const data = res.data || {};
    const stats = data.stats || {};
    const allAchievements = data.badges || [];
    const unlocked = allAchievements.filter(b => Boolean(b.unlocked_at));

    const totalPts = stats.total_points || 0;
    const streakDays = stats.current_streak_days || 0;
    if (window.MotionEngine && typeof window.MotionEngine.countUp === 'function') {
      window.MotionEngine.countUp('myTotalPoints', totalPts, { suffix: ' XP', duration: 850 });
      window.MotionEngine.countUp('myStreak', streakDays, { suffix: ' Days', duration: 750 });
    } else {
      document.getElementById('myTotalPoints').textContent = `${totalPts} XP`;
      document.getElementById('myStreak').textContent = `${streakDays} Days`;
    }

    // Badges count
    document.getElementById('badgesCountText').textContent = `${unlocked.length} / ${allAchievements.length} Unlocked`;

    // Render Badges
    const container = document.getElementById('badgesContainer');
    if (allAchievements.length === 0) {
      container.innerHTML = '<p style="color:var(--text-muted); font-size:0.9rem;">No achievements configured.</p>';
      return;
    }

    container.innerHTML = allAchievements.map((ach, idx) => {
      const isUnlocked = Boolean(ach.unlocked_at);
      return `
        <div class="badge-card ${isUnlocked ? 'unlocked' : 'locked'}" style="--stagger:${Math.min(idx, 10)};">
          <div class="badge-icon-box">
            ${ach.icon || '🏅'}
          </div>
          <div style="flex:1;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <h4 style="margin:0; font-size:0.95rem; font-weight:800; color:var(--text);">${escapeHtml(ach.title)}</h4>
              <span style="font-size:0.75rem; font-weight:700; color:var(--primary);">+${ach.points_reward} XP</span>
            </div>
            <p style="margin:2px 0 0 0; font-size:0.8rem; color:var(--text-muted);">${escapeHtml(ach.description)}</p>
            ${isUnlocked 
              ? `<div style="margin-top:4px; font-size:0.7rem; font-weight:700; color:#60A5FA;"><i class="bi bi-check-circle-fill"></i> Unlocked</div>`
              : `<div style="margin-top:4px; font-size:0.7rem; color:var(--text-muted);"><i class="bi bi-lock-fill"></i> Locked</div>`
            }
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    console.error('Error loading gamification profile:', err);
  }
}

async function loadLeaderboard() {
  const container = document.getElementById('leaderboardList');
  const currentUser = API.getCurrentUser() || {};

  try {
    const res = await API.get('/api/gamification/leaderboard?limit=25');
    const leaderboard = res.leaderboard || [];

    const myEntry = leaderboard.find(row => row.user_id === currentUser.id);
    const rankEl = document.getElementById('myRank');
    if (rankEl) rankEl.textContent = myEntry ? `#${myEntry.rank}` : '#--';

    if (leaderboard.length === 0) {
      container.innerHTML = '<div style="text-align:center; padding:30px; color:var(--text-muted);">No leaderboard records found.</div>';
      return;
    }

    container.innerHTML = leaderboard.map((row, idx) => {
      const rank = row.rank || (idx + 1);
      let rankDisplay = `#${rank}`;
      if (rank === 1) rankDisplay = '🥇';
      else if (rank === 2) rankDisplay = '🥈';
      else if (rank === 3) rankDisplay = '🥉';

      const isMe = currentUser.id === row.user_id;

      return `
        <div class="leader-row ${isMe ? 'me' : ''}" style="--stagger:${Math.min(idx, 12)};">
          <span style="font-weight:800; font-size:1.05rem;">${rankDisplay}</span>
          <div style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
            <span style="color:var(--text);">${escapeHtml(row.student_name || row.full_name || 'Student')}</span>
            ${isMe ? '<span style="margin-left:6px; font-size:0.7rem; padding:1px 6px; border-radius:4px; background:var(--primary); color:white;">YOU</span>' : ''}
          </div>
          <span style="color:#ef4444; font-weight:700;"><i class="bi bi-fire"></i> ${row.current_streak_days ?? row.current_streak ?? 0}d</span>
          <span style="text-align:right; font-weight:800; color:var(--primary);">${row.points ?? row.total_points ?? 0} XP</span>
        </div>
      `;
    }).join('');
  } catch (err) {
    console.error('Error loading leaderboard:', err);
    container.innerHTML = `<div style="color:var(--danger); text-align:center; padding:20px;">Failed to load leaderboard.</div>`;
  }
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
