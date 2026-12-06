/* ============================================================
   subjects.js — Controller for My Subjects (Redesigned)
   APIs Used:
   - GET /api/subjects/<user_id>
   - POST /api/subjects
   - PUT /api/subjects/<subject_id>
   - DELETE /api/subjects/<subject_id>
   - GET /api/study-progress/<user_id> (for topic counts and progress)
   ============================================================ */

let currentSubjects = [];

document.addEventListener('DOMContentLoaded', async () => {
    if (!requireAuth()) return;
    const userId = getUserId();
    if (!userId) return;

    await loadSubjects(userId);
    setupAddSubjectForm(userId);
    setupEditSubjectForm(userId);
});

async function loadSubjects(userId) {
    const container = document.getElementById('subjectsGrid');
    const emptyState = document.getElementById('subjectsEmptyState');

    if (container) {
        container.innerHTML = `
            <div style="grid-column:1/-1;text-align:center;padding:60px 20px;color:var(--text-muted);">
                <div style="width:36px;height:36px;border:3px solid var(--primary);border-top-color:transparent;border-radius:50%;animation:spin 0.7s linear infinite;margin:0 auto 14px;"></div>
                <p>Loading subjects…</p>
            </div>`;
    }

    const [subjectsRes, progressRes] = await Promise.all([
        apiGet(`/api/subjects/${userId}`),
        apiGet(`/api/study-progress/${userId}`)
    ]);

    if (!subjectsRes.ok || !subjectsRes.data.subjects) {
        showToast(subjectsRes.data.message || 'Failed to load subjects', 'error');
        if (container) container.innerHTML = '<p style="color:var(--danger);padding:20px;">Unable to load subjects.</p>';
        return;
    }

    currentSubjects = subjectsRes.data.subjects;
    const progressMap = {};
    if (progressRes.ok && progressRes.data.study_progress) {
        progressRes.data.study_progress.forEach(p => { progressMap[p.subject_id] = p; });
    }

    renderSubjects(currentSubjects, progressMap);
}

function renderSubjects(subjects, progressMap) {
    const container = document.getElementById('subjectsGrid');
    const emptyState = document.getElementById('subjectsEmptyState');

    if (!subjects || subjects.length === 0) {
        if (container) container.innerHTML = '';
        if (emptyState) emptyState.style.display = 'block';
        return;
    }

    if (emptyState) emptyState.style.display = 'none';

    const diffLabels = ['', '⭐', '⭐⭐', '⭐⭐⭐', '⭐⭐⭐⭐', '⭐⭐⭐⭐⭐'];

    let html = '';
    subjects.forEach(subject => {
        const prog = progressMap[subject.id] || { total_topics: 0, completed_topics: 0, progress_percentage: 0 };
        const pct = Math.min(100, Math.max(0, parseFloat(prog.progress_percentage) || 0));
        let fillClass = 'progress-bar-fill-green';
        if (pct < 35) fillClass = 'progress-bar-fill-red';
        else if (pct < 70) fillClass = 'progress-bar-fill-orange';

        const diff = Math.max(1, Math.min(5, parseInt(subject.difficulty) || 3));
        const semBadge = subject.semester_id
            ? `<span class="meta-pill sem">Sem ${subject.semester_number || subject.semester_id}</span>` : '';

        html += `
            <div class="subject-card">
                <div class="subject-card-header">
                    <div class="subject-card-name">${escapeHtml(subject.name)}</div>
                    <div class="subject-card-stars">${diffLabels[diff]} <span style="font-size:0.78rem;opacity:0.8;">(${diff}/5 difficulty)</span></div>
                </div>
                <div class="subject-card-body">
                    <div class="subject-meta">
                        <span class="meta-pill">${prog.total_topics || 0} Topics</span>
                        <span class="meta-pill">${prog.completed_topics || 0} Done</span>
                        ${semBadge}
                    </div>
                    <div class="progress-wrap">
                        <div class="progress-label">
                            <span>Completion</span>
                            <span style="color:var(--primary);font-weight:700;">${pct.toFixed(0)}%</span>
                        </div>
                        <div class="progress-bar-track">
                            <div class="${fillClass}" style="width:${pct}%"></div>
                        </div>
                    </div>
                </div>
                <div class="subject-card-footer">
                    <a href="ai-assistant.html?subject_id=${subject.id}&mode=analyze_syllabus" class="syllabus-btn">
                        <i class="bi bi-robot"></i> AI Study Guide
                    </a>
                    <div style="display:flex;gap:6px;">
                        <button class="icon-action-btn" onclick="openEditSubjectModal(${subject.id})" title="Edit Subject">
                            <i class="bi bi-pencil"></i>
                        </button>
                        <button class="icon-action-btn del" onclick="deleteSubjectPrompt(${subject.id}, '${escapeHtml(subject.name).replace(/'/g,"\\'")}') " title="Delete Subject">
                            <i class="bi bi-trash"></i>
                        </button>
                    </div>
                </div>
            </div>
        `;
    });

    if (container) container.innerHTML = html;
}

function setupAddSubjectForm(userId) {
    const form = document.getElementById('addSubjectForm');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const name = form.subject_name.value.trim();
        const diffInput = form.querySelector('input[name="difficulty"]:checked');
        const difficulty = diffInput ? parseInt(diffInput.value) : 3;

        if (!name) { showToast('Subject name is required', 'warning'); return; }

        const submitBtn = document.getElementById('addSubjectSubmitBtn');
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span style="display:inline-block;width:14px;height:14px;border:2px solid #fff;border-top-color:transparent;border-radius:50%;animation:spin 0.7s linear infinite;vertical-align:middle;margin-right:6px;"></span> Creating…';

        const res = await apiPost('/api/subjects', { user_id: userId, name, difficulty });

        submitBtn.disabled = false;
        submitBtn.innerHTML = '<i class="bi bi-check-lg"></i> Save Subject';

        if (res.ok) {
            showToast('Subject created successfully!', 'success');
            form.reset();
            // reset star to 3
            const star3 = document.getElementById('addStar3');
            if (star3) star3.checked = true;
            closeModal('addSubjectModal');
            await loadSubjects(userId);
        } else {
            showToast(res.data.message || 'Failed to create subject', 'error');
        }
    });
}

function openEditSubjectModal(subjectId) {
    const subject = currentSubjects.find(s => s.id === subjectId);
    if (!subject) return;

    document.getElementById('editSubjectId').value = subject.id;
    document.getElementById('editSubjectNameInput').value = subject.name || '';

    const diff = Math.max(1, Math.min(5, parseInt(subject.difficulty) || 3));
    const starInput = document.getElementById(`editStar${diff}`);
    if (starInput) starInput.checked = true;
    document.getElementById('editDifficultyInput').value = diff;

    openModal('editSubjectModal');
}

function setupEditSubjectForm(userId) {
    const form = document.getElementById('editSubjectForm');
    if (!form) return;

    form.addEventListener('submit', async (e) => {
        e.preventDefault();

        const subjectId = parseInt(document.getElementById('editSubjectId').value);
        const name = form.subject_name.value.trim();
        const diffInput = form.querySelector('input[name="difficulty"]:checked');
        const difficulty = diffInput ? parseInt(diffInput.value) : 3;

        if (!subjectId || !name) { showToast('Subject name is required', 'warning'); return; }

        const submitBtn = document.getElementById('editSubjectSubmitBtn');
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span style="display:inline-block;width:14px;height:14px;border:2px solid #fff;border-top-color:transparent;border-radius:50%;animation:spin 0.7s linear infinite;vertical-align:middle;margin-right:6px;"></span> Updating…';

        const res = await apiPut(`/api/subjects/${subjectId}`, { user_id: userId, name, difficulty });

        submitBtn.disabled = false;
        submitBtn.innerHTML = '<i class="bi bi-check-lg"></i> Update Subject';

        if (res.ok) {
            showToast('Subject updated!', 'success');
            closeModal('editSubjectModal');
            await loadSubjects(userId);
        } else {
            showToast(res.data.message || 'Failed to update subject', 'error');
        }
    });
}

async function deleteSubjectPrompt(subjectId, subjectName) {
    const userId = getUserId();
    if (!userId) return;

    if (!confirm(`Delete subject "${subjectName}"? This cannot be undone.`)) return;

    let res = await apiDelete(`/api/subjects/${subjectId}?user_id=${userId}`);

    if (res.status === 409 && res.data.has_dependencies) {
        const confirmMsg = `${res.data.message}\n\nDelete "${subjectName}" along with all its topics, exams, and documents?`;
        if (confirm(confirmMsg)) {
            res = await apiDelete(`/api/subjects/${subjectId}?user_id=${userId}&force=true`);
        } else { return; }
    }

    if (res.ok) {
        showToast('Subject deleted', 'success');
        await loadSubjects(userId);
    } else {
        showToast(res.data.message || 'Failed to delete subject', 'error');
    }
}
