/* ============================================================
   planner.js — Controller for Daily, Weekly, & Revision Study Planner
   APIs Used:
   - GET /api/daily-study-plan/<user_id>
   - GET /api/weekly-study-plan/<user_id>
   - GET /api/revision-schedule/<user_id>
   - POST /api/study-session/log
   - GET /api/study-session/summary/<user_id>
   - POST /api/daily-study-plan/custom
   - POST /api/daily-study-plan/combined
   - GET /api/subjects/<user_id>
   - GET /api/topics/<subject_id>
   ============================================================ */

document.addEventListener('DOMContentLoaded', async () => {
    initShell();
    const userId = getUserId();
    if (!userId) return;

    setupTabs();
    await loadAutoDailyPlan(userId);
    await initCustomPlanBuilder(userId);
    await loadWeeklyPlan(userId);
    await loadRevisionSchedule(userId);
    await initSessionLogger(userId);
    await loadSessionSummary(userId);
});

function setupTabs() {
    const tabs = document.querySelectorAll('.tab-btn');
    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs.forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content-panel').forEach(p => p.classList.remove('active'));

            tab.classList.add('active');
            const targetId = tab.dataset.target;
            const targetPanel = document.getElementById(targetId);
            if (targetPanel) targetPanel.classList.add('active');
        });
    });
}

/* -------------------- 1. Automatic Priority Daily Plan -------------------- */

async function loadAutoDailyPlan(userId) {
    const container = document.getElementById('autoPlanContainer');
    if (!container) return;

    setContainerLoading(container, 'Calculating optimal 180-minute study allocation...');

    const res = await apiGet(`/api/daily-study-plan/${userId}`);

    if (!res.ok || !res.data.daily_study_plan) {
        showToast(res.data.message || 'Failed to generate daily plan', 'error');
        setContainerEmpty(container, 'bi-exclamation-triangle', 'Unable to generate plan', 'Add subjects and pending topics first.');
        return;
    }

    const plan = res.data.daily_study_plan;
    const summary = res.data.summary || {};

    if (!plan || plan.length === 0) {
        setContainerEmpty(
            container,
            'bi-check-circle',
            'No Unfinished Topics Pending',
            'All your listed topics are completed, or no topics are scheduled yet.'
        );
        return;
    }

    renderAutoPlan(plan, summary);
}

function renderAutoPlan(plan, summary) {
    const container = document.getElementById('autoPlanContainer');
    if (!container) return;

    let html = `
        <!-- Summary Stats Card -->
        <div class="stats-grid" style="margin-bottom: 24px;">
            <div class="stat-card">
                <div class="stat-icon purple"><i class="bi bi-clock"></i></div>
                <div class="stat-info">
                    <h3>${summary.total_allocated_study_minutes || 0} min</h3>
                    <p>Study Allocation</p>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon green"><i class="bi bi-cup-hot"></i></div>
                <div class="stat-info">
                    <h3>${summary.total_break_minutes || 0} min</h3>
                    <p>Total Break Time</p>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon blue"><i class="bi bi-layers"></i></div>
                <div class="stat-info">
                    <h3>${summary.total_sessions || 0}</h3>
                    <p>Study Sessions</p>
                </div>
            </div>
            <div class="stat-card">
                <div class="stat-icon orange"><i class="bi bi-book"></i></div>
                <div class="stat-info">
                    <h3>${summary.subjects_recommended || plan.length}</h3>
                    <p>Subjects Covered</p>
                </div>
            </div>
        </div>
    `;

    // Subject breakdown cards
    plan.forEach(sub => {
        const priority = sub.priority || 'Low';
        let badgeClass = 'badge-success';
        if (priority === 'High') badgeClass = 'badge-danger';
        else if (priority === 'Medium') badgeClass = 'badge-warning';

        html += `
            <div class="card" style="margin-bottom: 20px;">
                <div class="card-header" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
                    <div>
                        <strong style="font-size: 1.1rem; color: var(--text);">
                            ${escapeHtml(sub.subject_name)}
                        </strong>
                        <span class="badge-custom ${badgeClass}" style="margin-left: 8px;">
                            ${priority} Priority (Score: ${sub.priority_score})
                        </span>
                    </div>
                    <div style="font-size: 0.85rem; color: var(--text-secondary);">
                        <i class="bi bi-clock"></i> Allocated: <strong>${sub.allocated_study_minutes} mins</strong>
                    </div>
                </div>
                <div class="card-body">
                    <p style="font-size: 0.85rem; color: var(--text-secondary); margin-bottom: 16px;">
                        <i class="bi bi-info-circle text-primary"></i> <strong>Reason:</strong> ${escapeHtml(sub.recommendation || 'Priority based on exam proximity and subject difficulty.')}
                    </p>

                    <!-- Session Blocks Timeline -->
                    <div style="display: flex; flex-direction: column; gap: 10px;">
        `;

        (sub.sessions || []).forEach(sess => {
            html += `
                <div style="display: flex; align-items: center; justify-content: space-between; background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; flex-wrap: wrap; gap: 10px;">
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <span class="badge-custom badge-primary" style="font-size: 0.8rem;">
                            Session #${sess.session_number}
                        </span>
                        <div>
                            <strong style="font-size: 0.95rem; color: var(--text-primary);">${escapeHtml(sess.topic_name)}</strong>
                            <span style="font-size: 0.8rem; color: var(--text-muted); margin-left: 6px;">
                                &bull; Difficulty ${sess.topic_difficulty}/5
                            </span>
                        </div>
                    </div>
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <span style="font-size: 0.85rem; font-weight: 600; color: var(--primary-light);">
                            ${sess.study_minutes} min study ${sess.break_after_minutes > 0 ? `+ ${sess.break_after_minutes} min break` : ''}
                        </span>
                        <button class="btn-sm btn-secondary-custom" onclick="prefillSessionLog(${sess.topic_id}, '${escapeHtml(sess.topic_name)}', ${sess.study_minutes})" style="padding: 4px 10px; font-size: 0.8rem;">
                            <i class="bi bi-check2"></i> Log As Done
                        </button>
                    </div>
                </div>
            `;
        });

        html += `
                    </div>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

function prefillSessionLog(topicId, topicName, minutes) {
    const topicSelect = document.getElementById('logTopicSelect');
    const plannedInput = document.getElementById('plannedMinutesInput');
    const actualInput = document.getElementById('actualMinutesInput');

    if (topicSelect) topicSelect.value = String(topicId);
    if (plannedInput) plannedInput.value = minutes || 50;
    if (actualInput) actualInput.value = minutes || 50;

    // Switch to session log tab
    const logTabBtn = document.querySelector('.tab-btn[data-target="sessionLogTab"]');
    if (logTabBtn) logTabBtn.click();
}

/* -------------------- 2. 7-Day Weekly Study Plan -------------------- */

async function loadWeeklyPlan(userId) {
    const container = document.getElementById('weeklyPlanContainer');
    if (!container) return;

    setContainerLoading(container, 'Calculating 7-day balanced weekly schedule...');

    const res = await apiGet(`/api/weekly-study-plan/${userId}`);
    if (!res.ok || !res.data.weekly_plan) {
        setContainerEmpty(container, 'bi-calendar-x', 'Unable to build weekly plan', 'Add subjects and upcoming exam dates first.');
        return;
    }

    const weekly = res.data.weekly_plan;
    if (!weekly || weekly.length === 0) {
        setContainerEmpty(container, 'bi-check2-all', 'No Pending Weekly Topics', 'All curriculum topics are completed!');
        return;
    }

    let html = `
        <div style="margin-bottom: 20px; display: flex; justify-content: space-between; align-items: center;">
            <p style="margin: 0; color: var(--text-secondary); font-size: 0.9rem;">
                Balanced daily distribution (~${res.data.daily_limit_minutes} min/day) rotating priority subjects and weak topics.
            </p>
        </div>
        <div class="grid" style="grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px;">
    `;

    weekly.forEach(day => {
        const isToday = day.day_number === 1;
        html += `
            <div class="card" style="border-top: 4px solid ${isToday ? '#3B82F6' : 'var(--border-strong)'};">
                <div class="card-header" style="display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <strong style="font-size: 1rem; color: var(--text-primary);">${day.day_name}</strong>
                        <span style="font-size: 0.8rem; color: var(--text-muted); margin-left: 6px;">(${formatDate(day.date)})</span>
                    </div>
                    <span class="badge-custom ${isToday ? 'badge-primary' : 'badge-info'}">
                        ${day.planned_study_minutes}m study
                    </span>
                </div>
                <div class="card-body" style="display: flex; flex-direction: column; gap: 8px;">
        `;

        if (!day.sessions || day.sessions.length === 0) {
            html += `<p class="text-muted" style="font-size: 0.85rem; margin: 0;">Rest / Light Review Day</p>`;
        } else {
            day.sessions.forEach(sess => {
                html += `
                    <div style="background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;">
                        <div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 8px;">
                            <strong style="font-size: 0.9rem; color: var(--text-primary);">${escapeHtml(sess.subject_name)}</strong>
                            <span style="font-size: 0.75rem; font-weight: 600; color: var(--primary-light);">${sess.study_minutes}m</span>
                        </div>
                        <p style="font-size: 0.85rem; color: var(--text-secondary); margin: 2px 0 4px 0;">
                            ${escapeHtml(sess.topic_name)}
                        </p>
                        <span style="font-size: 0.75rem; color: var(--text-secondary); background: rgba(37, 99, 235, 0.14); border: 1px solid rgba(59, 130, 246, 0.25); padding: 2px 8px; border-radius: 6px; display: inline-block;">
                            ${sess.is_weak_topic ? '⚠️ ' : ''}${escapeHtml(sess.reason)}
                        </span>
                    </div>
                `;
            });
        }

        html += `
                </div>
            </div>
        `;
    });

    html += `</div>`;
    container.innerHTML = html;
}

/* -------------------- 3. Spaced Repetition Revision Schedule -------------------- */

async function loadRevisionSchedule(userId) {
    const container = document.getElementById('revisionContainer');
    if (!container) return;

    setContainerLoading(container, 'Retrieving spaced repetition revision queue...');

    const res = await apiGet(`/api/revision-schedule/${userId}`);
    if (!res.ok) {
        setContainerEmpty(container, 'bi-exclamation-circle', 'Unable to load revisions', 'Check syllabus tracker topics.');
        return;
    }

    const dueToday = res.data.due_today || [];
    const dueThisWeek = res.data.due_this_week || [];

    let html = `
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 20px;">
            <!-- Due Today / Critical -->
            <div class="card" style="border-left: 4px solid #DC2626;">
                <div class="card-header" style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-weight: 700; color: #DC2626;"><i class="bi bi-bell-fill"></i> Due Today (${dueToday.length})</span>
                    <span class="badge-custom badge-danger">High Retention Priority</span>
                </div>
                <div class="card-body" style="display: flex; flex-direction: column; gap: 10px;">
    `;

    if (dueToday.length === 0) {
        html += `<p class="text-muted" style="font-size: 0.85rem;">No revisions urgently due today. Excellent work!</p>`;
    } else {
        dueToday.forEach(t => {
            html += `
                <div style="background: rgba(239, 68, 68, 0.1); border: 1px solid rgba(239, 68, 68, 0.28); border-radius: 10px; padding: 10px 14px; display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <strong style="font-size: 0.95rem; color: var(--text-primary);">${escapeHtml(t.topic_name)}</strong>
                        <p style="font-size: 0.8rem; color: var(--text-secondary); margin: 2px 0 0 0;">
                            ${escapeHtml(t.subject_name)} &bull; <span style="color: #F87171; font-weight: 600;">${t.revision_stage}</span>
                        </p>
                    </div>
                    <button class="btn-sm btn-secondary-custom" onclick="prefillSessionLog(${t.topic_id}, '${escapeHtml(t.topic_name)}', 30)" style="padding: 4px 10px; font-size: 0.8rem;">
                        Review
                    </button>
                </div>
            `;
        });
    }

    html += `
                </div>
            </div>

            <!-- Due This Week -->
            <div class="card" style="border-left: 4px solid #F59E0B;">
                <div class="card-header" style="display: flex; justify-content: space-between; align-items: center;">
                    <span style="font-weight: 700; color: #FBBF24;"><i class="bi bi-clock-history"></i> Due This Week (${dueThisWeek.length})</span>
                    <span class="badge-custom badge-warning">Stage 1 Review</span>
                </div>
                <div class="card-body" style="display: flex; flex-direction: column; gap: 10px;">
    `;

    if (dueThisWeek.length === 0) {
        html += `<p class="text-muted" style="font-size: 0.85rem;">No upcoming reviews scheduled for this week.</p>`;
    } else {
        dueThisWeek.forEach(t => {
            html += `
                <div style="background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.28); border-radius: 10px; padding: 10px 14px; display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <strong style="font-size: 0.95rem; color: var(--text-primary);">${escapeHtml(t.topic_name)}</strong>
                        <p style="font-size: 0.8rem; color: var(--text-secondary); margin: 2px 0 0 0;">
                            ${escapeHtml(t.subject_name)} &bull; ${t.revision_stage}
                        </p>
                    </div>
                    <button class="btn-sm btn-secondary-custom" onclick="prefillSessionLog(${t.topic_id}, '${escapeHtml(t.topic_name)}', 30)" style="padding: 4px 10px; font-size: 0.8rem;">
                        Review
                    </button>
                </div>
            `;
        });
    }

    html += `
                </div>
            </div>
        </div>
    `;

    container.innerHTML = html;
}

/* -------------------- 4. Session Logging & Streak Summary -------------------- */

async function initSessionLogger(userId) {
    const select = document.getElementById('logTopicSelect');
    const form = document.getElementById('logSessionForm');
    if (!select || !form) return;

    // Fetch subjects and topics
    const subjRes = await apiGet(`/api/subjects/${userId}`);
    if (subjRes.ok && subjRes.data.subjects) {
        let options = '<option value="">-- Choose Topic --</option>';
        for (const s of subjRes.data.subjects) {
            const tRes = await apiGet(`/api/topics/${s.id}`);
            if (tRes.ok && tRes.data.topics) {
                options += `<optgroup label="${escapeHtml(s.name)}">`;
                tRes.data.topics.forEach(t => {
                    options += `<option value="${t.id}">${escapeHtml(t.topic_name)}</option>`;
                });
                options += `</optgroup>`;
            }
        }
        select.innerHTML = options;
    }

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const topicId = select.value;
        const planned = parseInt(document.getElementById('plannedMinutesInput').value) || 50;
        const actual = parseInt(document.getElementById('actualMinutesInput').value) || 50;
        const status = document.getElementById('sessionStatusSelect').value || 'completed';
        const notes = document.getElementById('sessionNotesInput').value.trim();

        if (!topicId) {
            showToast('Please select a topic', 'warning');
            return;
        }

        const payload = {
            user_id: userId,
            topic_id: parseInt(topicId),
            planned_minutes: planned,
            actual_minutes: actual,
            status,
            notes
        };

        const res = await apiPost('/api/study-session/log', payload);
        if (res.ok) {
            showToast('Study session logged successfully!', 'success');
            form.reset();
            document.getElementById('plannedMinutesInput').value = '50';
            document.getElementById('actualMinutesInput').value = '50';
            await loadSessionSummary(userId);
            await loadAutoDailyPlan(userId);
            await loadRevisionSchedule(userId);
        } else {
            showToast(res.data.message || 'Failed to log session', 'error');
        }
    });
}

async function loadSessionSummary(userId) {
    const container = document.getElementById('sessionSummaryContainer');
    if (!container) return;

    const res = await apiGet(`/api/study-session/summary/${userId}`);
    if (!res.ok) {
        container.innerHTML = '<p class="text-muted p-4">Unable to load session statistics.</p>';
        return;
    }

    const data = res.data;
    container.innerHTML = `
        <div style="display: flex; align-items: center; justify-content: space-between; background: rgba(37, 99, 235, 0.14); border: 1px solid rgba(59, 130, 246, 0.3); border-radius: 12px; padding: 16px; margin-bottom: 20px;">
            <div style="display: flex; align-items: center; gap: 12px;">
                <i class="bi bi-fire" style="font-size: 2rem; color: #60A5FA;"></i>
                <div>
                    <h4 style="margin: 0; font-size: 1.15rem; color: var(--text-primary);">Study Streak</h4>
                    <p style="margin: 0; font-size: 0.85rem; color: var(--text-secondary);">Consecutive study days completed</p>
                </div>
            </div>
            <span style="font-size: 1.8rem; font-weight: 800; color: #60A5FA;">
                ${data.study_streak_days} ${data.study_streak_days === 1 ? 'Day' : 'Days'}
            </span>
        </div>

        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 20px;">
            <div style="background: var(--bg-secondary); border: 1px solid var(--border); border-radius: 10px; padding: 12px; text-align: center;">
                <span style="font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); font-weight: 600;">Planned Study</span>
                <h3 style="margin: 4px 0 0 0; color: var(--text-primary);">${data.total_planned_hours} hrs</h3>
            </div>
            <div style="background: rgba(37, 99, 235, 0.14); border: 1px solid rgba(59, 130, 246, 0.28); border-radius: 10px; padding: 12px; text-align: center;">
                <span style="font-size: 0.75rem; text-transform: uppercase; color: #60A5FA; font-weight: 600;">Actual Study</span>
                <h3 style="margin: 4px 0 0 0; color: #93C5FD;">${data.total_actual_hours} hrs</h3>
            </div>
        </div>

        <div>
            <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 6px;">
                <span style="font-weight: 600;">Schedule Adherence</span>
                <strong>${data.adherence_percentage}%</strong>
            </div>
            <div class="progress" style="height: 8px;">
                <div class="progress-bar" style="width: ${Math.min(100, data.adherence_percentage)}%; background: ${data.adherence_percentage >= 80 ? 'linear-gradient(90deg, #2563EB, #60A5FA)' : '#F59E0B'};"></div>
            </div>
            <p style="font-size: 0.8rem; color: var(--text-secondary); margin-top: 8px;">
                ${data.completed_sessions} completed session(s) &bull; ${data.missed_sessions} missed session(s)
            </p>
        </div>
    `;
}

/* -------------------- 5. Custom Duration Plan Builder (Preserved) -------------------- */

async function initCustomPlanBuilder(userId) {
    const subjSelect = document.getElementById('customSubjectSelect');
    const topicsContainer = document.getElementById('customTopicsContainer');
    const btnGenerate = document.getElementById('btnGenerateCustomPlan');

    if (!subjSelect || !topicsContainer || !btnGenerate) return;

    const res = await apiGet(`/api/subjects/${userId}`);
    if (res.ok && res.data.subjects) {
        let opt = '<option value="">-- Choose Subject to Allocate --</option>';
        res.data.subjects.forEach(s => {
            opt += `<option value="${s.id}">${escapeHtml(s.name)}</option>`;
        });
        subjSelect.innerHTML = opt;
    }

    subjSelect.addEventListener('change', async (e) => {
        const subjectId = e.target.value;
        if (!subjectId) {
            topicsContainer.innerHTML = '<p class="text-muted p-3">Select a subject above.</p>';
            return;
        }

        topicsContainer.innerHTML = '<div class="spinner spinner-sm"></div> Loading topics…';
        const tRes = await apiGet(`/api/topics/${subjectId}`);

        if (!tRes.ok || !tRes.data.topics || tRes.data.topics.length === 0) {
            topicsContainer.innerHTML = '<p class="text-muted p-3">No topics found in this subject.</p>';
            return;
        }

        const pending = tRes.data.topics.filter(t => t.status !== 'completed');
        if (pending.length === 0) {
            topicsContainer.innerHTML = '<p class="text-muted p-3">All topics in this subject are completed!</p>';
            return;
        }

        let html = '<div style="display: flex; flex-direction: column; gap: 8px;">';
        pending.forEach(t => {
            html += `
                <div style="display: flex; justify-content: space-between; align-items: center; background: var(--bg-secondary); border: 1px solid var(--border); padding: 8px 12px; border-radius: 8px;">
                    <div>
                        <strong style="font-size: 0.9rem;">${escapeHtml(t.topic_name)}</strong>
                        <span style="font-size: 0.75rem; color: var(--text-muted); margin-left: 6px;">Diff: ${t.difficulty}/5</span>
                    </div>
                    <div style="display: flex; align-items: center; gap: 6px;">
                        <input type="number" class="form-input custom-topic-min" data-topic-id="${t.id}" value="50" min="15" max="360" step="5" style="width: 80px; padding: 4px 8px; font-size: 0.85rem;" />
                        <span style="font-size: 0.8rem; color: var(--text-secondary);">min</span>
                    </div>
                </div>
            `;
        });
        html += '</div>';
        topicsContainer.innerHTML = html;
    });

    btnGenerate.addEventListener('click', async () => {
        const subjectId = parseInt(subjSelect.value);
        if (!subjectId) {
            showToast('Select a subject first', 'warning');
            return;
        }

        const dailyMinutes = parseInt(document.getElementById('customDailyMinutes').value) || 180;
        const breakMinutes = parseInt(document.getElementById('customBreakMinutes').value) || 10;

        const topicInputs = document.querySelectorAll('.custom-topic-min');
        const topicAllocations = [];
        let totalTopicMinutes = 0;

        topicInputs.forEach(inp => {
            const mins = parseInt(inp.value) || 0;
            if (mins > 0) {
                topicAllocations.push({
                    topic_id: parseInt(inp.dataset.topicId),
                    allocated_minutes: mins
                });
                totalTopicMinutes += mins;
            }
        });

        if (topicAllocations.length === 0) {
            showToast('Allocate minutes to at least one topic', 'warning');
            return;
        }

        const payload = {
            user_id: userId,
            daily_study_minutes: dailyMinutes,
            break_minutes: breakMinutes,
            subjects: [
                {
                    subject_id: subjectId,
                    allocated_minutes: totalTopicMinutes,
                    topics: topicAllocations
                }
            ]
        };

        btnGenerate.disabled = true;
        btnGenerate.innerHTML = '<span class="spinner spinner-sm"></span> Saving Plan…';

        const res = await apiPost('/api/daily-study-plan/combined', payload);
        btnGenerate.disabled = false;
        btnGenerate.innerHTML = '<i class="bi bi-save"></i> Generate &amp; Save Plan to History';

        if (res.ok) {
            showToast('Custom plan generated and saved to history!', 'success');
            const resContainer = document.getElementById('customPlanResultsContainer');
            if (resContainer) {
                resContainer.style.display = 'block';
                resContainer.innerHTML = `
                    <div class="card" style="border: 2px solid var(--primary); padding: 16px; margin-top: 16px;">
                        <h4 style="margin: 0 0 10px 0; color: var(--primary);">Custom Plan Saved (#${res.data.history_id || 'Active'})</h4>
                        <p style="margin: 0; font-size: 0.9rem;">
                            Total study minutes: <strong>${totalTopicMinutes}m</strong> across ${topicAllocations.length} topic(s).
                            View full breakdown in the Study History page.
                        </p>
                    </div>
                `;
            }
        } else {
            showToast(res.data.message || 'Failed to save custom plan', 'error');
        }
    });
}
