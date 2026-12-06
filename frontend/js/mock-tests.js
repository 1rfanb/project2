/* ============================================================
   mock-tests.js — Automatic Mock Test Controller
   ============================================================ */

let currentAttempt = null;
let currentQuestions = [];
let currentQuestionIndex = 0;
let userAnswers = {}; // question_id -> { option, flagged, time_spent }
let timerInterval = null;
let secondsRemaining = 0;

document.addEventListener('DOMContentLoaded', () => {
    if (!requireAuth()) return;
    loadSubjectsDropdown();
    loadMockTests();
});

async function loadSubjectsDropdown() {
    const uid = getUserId();
    const select = document.getElementById('genSubjectSelect');
    if (!select) return;

    try {
        const res = await apiRequest(`/api/subjects?user_id=${uid}`);
        if (res.ok && Array.isArray(res.data)) {
            if (res.data.length === 0) {
                select.innerHTML = '<option value="">No subjects found — add subjects first</option>';
                return;
            }
            select.innerHTML = res.data.map(s => `<option value="${s.id}">${escapeHtml(s.name)} (Diff: ${s.difficulty}/5)</option>`).join('');
        }
    } catch {
        select.innerHTML = '<option value="">Failed to load subjects</option>';
    }
}

async function loadMockTests() {
    const uid = getUserId();
    const container = document.getElementById('testsContainer');

    try {
        const res = await apiRequest(`/api/mock-tests/list/${uid}`);
        if (res.ok && res.data && res.data.mock_tests) {
            const tests = res.data.mock_tests;
            document.getElementById('statTotalTests').innerText = tests.length;

            const totalAttempts = tests.reduce((sum, t) => sum + (parseInt(t.total_attempts) || 0), 0);
            document.getElementById('statTotalAttempts').innerText = totalAttempts;

            const accuracies = tests.filter(t => t.best_accuracy !== null).map(t => parseFloat(t.best_accuracy));
            const avgAcc = accuracies.length > 0 ? (accuracies.reduce((a, b) => a + b, 0) / accuracies.length).toFixed(1) : 0;
            document.getElementById('statAvgAccuracy').innerText = `${avgAcc}%`;

            if (tests.length === 0) {
                container.innerHTML = `
                    <div style="text-align:center; padding:40px; color:var(--text-muted); grid-column:1/-1;">
                        <i class="bi bi-clipboard2-check" style="font-size:2.5rem; color:#60A5FA; display:block; margin-bottom:12px; opacity:0.85;"></i>
                        <h3 style="font-size:1.1rem; font-weight:700; color:var(--text-primary);">No Mock Tests Generated Yet</h3>
                        <p style="font-size:0.9rem;">Click "Generate New Mock Exam" above to create your first simulated test.</p>
                    </div>`;
                return;
            }

            container.innerHTML = tests.map(t => `
                <div class="card" style="padding:20px; border-radius:16px; display:flex; flex-direction:column; justify-content:space-between; border:1px solid var(--border);">
                    <div>
                        <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:8px;">
                            <span style="font-size:0.75rem; font-weight:700; padding:3px 8px; border-radius:6px; background:rgba(37,99,235,0.18); color:#60A5FA; border:1px solid rgba(59,130,246,0.3);">
                                ${escapeHtml(t.subject_name)}
                            </span>
                            <span style="font-size:0.75rem; color:var(--text-muted); font-weight:600;">
                                ${t.duration_minutes} Mins
                            </span>
                        </div>
                        <h3 style="font-size:1.05rem; font-weight:800; margin:0 0 6px 0; color:var(--text-primary);">${escapeHtml(t.title)}</h3>
                        <div style="font-size:0.85rem; color:var(--text-muted); margin-bottom:14px;">
                            ${t.total_questions} Questions • Difficulty: ${t.difficulty.toUpperCase()} • Penalty: -${t.negative_marking}
                        </div>
                    </div>
                    <div>
                        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; font-size:0.8rem; border-top:1px solid var(--border); padding-top:10px;">
                            <span>Best Accuracy: <strong style="color:#60A5FA;">${t.best_accuracy !== null ? t.best_accuracy + '%' : 'Not taken'}</strong></span>
                            <span>Attempts: <strong>${t.total_attempts || 0}</strong></span>
                        </div>
                        <button class="btn btn-primary" onclick="startTest(${t.id})" style="width:100%; border-radius:10px; font-weight:700;">
                            <i class="bi bi-play-fill"></i> Start Examination
                        </button>
                    </div>
                </div>
            `).join('');
        }
    } catch (e) {
        container.innerHTML = `<div style="text-align:center; padding:30px; color:#ef4444; grid-column:1/-1;">Failed to load mock tests.</div>`;
    }
}

function openGenerateModal() {
    document.getElementById('generateModal').style.display = 'flex';
}

function closeGenerateModal() {
    document.getElementById('generateModal').style.display = 'none';
}

async function handleGenerateTest(e) {
    e.preventDefault();
    const btn = document.getElementById('btnSubmitGen');
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-arrow-repeat spin"></i> Generating...';

    const payload = {
        subject_id: parseInt(document.getElementById('genSubjectSelect').value),
        title: document.getElementById('genTitle').value.trim() || undefined,
        total_questions: parseInt(document.getElementById('genQuestions').value),
        duration_minutes: parseInt(document.getElementById('genDuration').value),
        difficulty: document.getElementById('genDifficulty').value,
        negative_marking: parseFloat(document.getElementById('genNegative').value)
    };

    try {
        const res = await apiRequest('/api/mock-tests/generate', 'POST', payload);
        if (res.ok && res.data && res.data.success) {
            showToast('Mock exam successfully generated!', 'success');
            closeGenerateModal();
            loadMockTests();
        } else {
            showToast(res.data?.message || 'Failed to generate test', 'error');
        }
    } catch {
        showToast('Network error generating test', 'error');
    } finally {
        btn.disabled = false;
        btn.innerText = 'Generate Exam';
    }
}

async function startTest(testId) {
    try {
        const res = await apiRequest(`/api/mock-tests/${testId}/start`, 'POST');
        if (res.ok && res.data && res.data.data) {
            currentAttempt = res.data.data;
            currentQuestions = currentAttempt.questions;
            currentQuestionIndex = 0;
            userAnswers = {};

            document.getElementById('activeTestTitle').innerText = currentAttempt.title;
            document.getElementById('activeTestMeta').innerText = `Duration: ${currentAttempt.duration_minutes} Mins • Penalty: -${currentAttempt.negative_marking} per wrong answer`;

            // Setup timer
            secondsRemaining = currentAttempt.duration_minutes * 60;
            updateTimerDisplay();
            clearInterval(timerInterval);
            timerInterval = setInterval(() => {
                secondsRemaining--;
                updateTimerDisplay();
                if (secondsRemaining <= 0) {
                    clearInterval(timerInterval);
                    showToast('Time has expired! Automatically submitting your test.', 'warning', 4000);
                    submitExam();
                }
            }, 1000);

            // Setup bubbles
            renderQuestionBubbles();
            renderActiveQuestion();

            document.getElementById('testListView').style.display = 'none';
            document.getElementById('testReviewView').style.display = 'none';
            document.getElementById('activeTestView').style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
        } else {
            showToast(res.data?.message || 'Could not start test', 'error');
        }
    } catch (e) {
        showToast('Error starting test', 'error');
    }
}

function updateTimerDisplay() {
    const mins = Math.floor(secondsRemaining / 60);
    const secs = secondsRemaining % 60;
    const disp = document.getElementById('timerDisplay');
    if (disp) {
        disp.innerText = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        if (mins < 3) {
            disp.parentElement.style.background = '#fee2e2';
            disp.parentElement.style.color = '#dc2626';
        }
    }
}

function renderQuestionBubbles() {
    const container = document.getElementById('qBubblesContainer');
    container.innerHTML = currentQuestions.map((q, idx) => {
        let cls = 'q-bubble';
        if (idx === currentQuestionIndex) cls += ' active';
        const ans = userAnswers[q.question_id];
        if (ans && ans.flagged) cls += ' flagged';
        else if (ans && ans.option && ans.option !== 'skipped') cls += ' answered';
        return `<div class="${cls}" onclick="jumpToQuestion(${idx})">${idx + 1}</div>`;
    }).join('');
}

function renderActiveQuestion() {
    const q = currentQuestions[currentQuestionIndex];
    if (!q) return;

    document.getElementById('qNumberBadge').innerText = `Question ${currentQuestionIndex + 1} of ${currentQuestions.length}`;
    document.getElementById('qText').innerText = q.question_text;

    const ans = userAnswers[q.question_id] || { option: 'skipped', flagged: false };
    document.getElementById('markReviewCheckbox').checked = ans.flagged;

    const optsContainer = document.getElementById('optionsContainer');
    const options = [
        { letter: 'A', text: q.option_a },
        { letter: 'B', text: q.option_b },
        { letter: 'C', text: q.option_c },
        { letter: 'D', text: q.option_d }
    ];

    optsContainer.innerHTML = options.map(opt => `
        <div class="option-card ${ans.option === opt.letter ? 'selected' : ''}" onclick="selectOption('${opt.letter}')">
            <div class="option-letter">${opt.letter}</div>
            <div>${escapeHtml(opt.text)}</div>
        </div>
    `).join('');

    document.getElementById('btnPrev').disabled = (currentQuestionIndex === 0);
    renderQuestionBubbles();
}

async function selectOption(letter) {
    const q = currentQuestions[currentQuestionIndex];
    if (!q) return;

    if (!userAnswers[q.question_id]) {
        userAnswers[q.question_id] = { option: 'skipped', flagged: false, time_spent: 0 };
    }
    userAnswers[q.question_id].option = letter;

    // Send answer to server silently
    try {
        await apiRequest(`/api/mock-tests/attempts/${currentAttempt.attempt_id}/answer`, 'POST', {
            question_id: q.question_id,
            selected_option: letter,
            is_marked_for_review: userAnswers[q.question_id].flagged,
            time_spent_seconds: 5
        });
    } catch {}

    renderActiveQuestion();
}

function toggleMarkReview() {
    const q = currentQuestions[currentQuestionIndex];
    if (!q) return;
    const isChecked = document.getElementById('markReviewCheckbox').checked;
    if (!userAnswers[q.question_id]) {
        userAnswers[q.question_id] = { option: 'skipped', flagged: false, time_spent: 0 };
    }
    userAnswers[q.question_id].flagged = isChecked;
    renderQuestionBubbles();
}

function navigateQuestion(offset) {
    const nextIdx = currentQuestionIndex + offset;
    if (nextIdx >= 0 && nextIdx < currentQuestions.length) {
        currentQuestionIndex = nextIdx;
        renderActiveQuestion();
    }
}

function jumpToQuestion(idx) {
    if (idx >= 0 && idx < currentQuestions.length) {
        currentQuestionIndex = idx;
        renderActiveQuestion();
    }
}

function confirmSubmitTest() {
    const answeredCount = Object.values(userAnswers).filter(a => a.option && a.option !== 'skipped').length;
    const unanswered = currentQuestions.length - answeredCount;
    let msg = `Are you sure you want to submit your examination?`;
    if (unanswered > 0) {
        msg += `\nYou have ${unanswered} unanswered question(s).`;
    }
    if (confirm(msg)) {
        submitExam();
    }
}

async function submitExam() {
    clearInterval(timerInterval);
    try {
        const res = await apiRequest(`/api/mock-tests/attempts/${currentAttempt.attempt_id}/submit`, 'POST');
        if (res.ok && res.data && res.data.data) {
            showToast('Exam submitted successfully!', 'success');
            loadDetailedReview(currentAttempt.attempt_id);
        } else {
            showToast('Failed to submit exam', 'error');
        }
    } catch {
        showToast('Error during submission', 'error');
    }
}

async function loadDetailedReview(attemptId) {
    try {
        const res = await apiRequest(`/api/mock-tests/attempts/${attemptId}/review`);
        if (res.ok && res.data && res.data.data) {
            const data = res.data.data;
            const att = data.attempt;

            document.getElementById('revScore').innerText = `${att.score} / ${att.total_marks}`;
            const accVal = Math.round(Number(att.accuracy_percentage || 0));
            const ptsVal = 50 + Math.floor(accVal / 2);
            if (window.MotionEngine && typeof window.MotionEngine.countUp === 'function') {
                window.MotionEngine.countUp('revAccuracy', accVal, { suffix: '%', duration: 820 });
                window.MotionEngine.countUp('revPoints', ptsVal, { prefix: '+', duration: 820 });
            } else {
                document.getElementById('revAccuracy').innerText = `${att.accuracy_percentage}%`;
                document.getElementById('revPoints').innerText = `+${ptsVal}`;
            }

            const qList = document.getElementById('reviewQuestionsList');
            qList.innerHTML = data.questions.map((q, idx) => {
                const isCorrect = q.is_correct;
                const statusBadge = isCorrect 
                    ? `<span style="padding:3px 8px; border-radius:6px; background:rgba(16,185,129,0.16); color:#34D399; border:1px solid rgba(16,185,129,0.3); font-size:0.75rem; font-weight:700;"><i class="bi bi-check-circle-fill"></i> Correct (+1)</span>`
                    : (q.selected_option === 'skipped'
                        ? `<span style="padding:3px 8px; border-radius:6px; background:rgba(148,163,184,0.16); color:#94A3B8; border:1px solid rgba(148,163,184,0.28); font-size:0.75rem; font-weight:700;"><i class="bi bi-dash-circle"></i> Skipped</span>`
                        : `<span style="padding:3px 8px; border-radius:6px; background:rgba(239,68,68,0.16); color:#F87171; border:1px solid rgba(239,68,68,0.3); font-size:0.75rem; font-weight:700;"><i class="bi bi-x-circle-fill"></i> Incorrect (-${att.negative_marking})</span>`);

                return `
                    <div style="padding:18px; border-radius:14px; border:1px solid var(--border); margin-bottom:14px; background:var(--bg-card);">
                        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
                            <span style="font-weight:700; font-size:0.85rem; color:var(--text-muted);">Question ${idx + 1} • ${escapeHtml(q.topic_name || 'Curriculum')}</span>
                            ${statusBadge}
                        </div>
                        <div style="font-weight:600; font-size:1rem; margin-bottom:12px; color:var(--text-primary);">${escapeHtml(q.question_text)}</div>
                        
                        <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; font-size:0.9rem; margin-bottom:12px;">
                            <div style="padding:8px 12px; border-radius:8px; background:${q.correct_option === 'A' ? 'rgba(37,99,235,0.18)' : 'var(--bg-secondary)'}; border:1px solid ${q.correct_option === 'A' ? '#3B82F6' : 'var(--border)'}; color:var(--text-primary);">
                                <strong>A:</strong> ${escapeHtml(q.option_a)} ${q.selected_option === 'A' ? '<em>(Your Answer)</em>' : ''}
                            </div>
                            <div style="padding:8px 12px; border-radius:8px; background:${q.correct_option === 'B' ? 'rgba(37,99,235,0.18)' : 'var(--bg-secondary)'}; border:1px solid ${q.correct_option === 'B' ? '#3B82F6' : 'var(--border)'}; color:var(--text-primary);">
                                <strong>B:</strong> ${escapeHtml(q.option_b)} ${q.selected_option === 'B' ? '<em>(Your Answer)</em>' : ''}
                            </div>
                            <div style="padding:8px 12px; border-radius:8px; background:${q.correct_option === 'C' ? 'rgba(37,99,235,0.18)' : 'var(--bg-secondary)'}; border:1px solid ${q.correct_option === 'C' ? '#3B82F6' : 'var(--border)'}; color:var(--text-primary);">
                                <strong>C:</strong> ${escapeHtml(q.option_c)} ${q.selected_option === 'C' ? '<em>(Your Answer)</em>' : ''}
                            </div>
                            <div style="padding:8px 12px; border-radius:8px; background:${q.correct_option === 'D' ? 'rgba(37,99,235,0.18)' : 'var(--bg-secondary)'}; border:1px solid ${q.correct_option === 'D' ? '#3B82F6' : 'var(--border)'}; color:var(--text-primary);">
                                <strong>D:</strong> ${escapeHtml(q.option_d)} ${q.selected_option === 'D' ? '<em>(Your Answer)</em>' : ''}
                            </div>
                        </div>

                        <div style="padding:10px 14px; border-radius:8px; background:rgba(37,99,235,0.12); border-left:4px solid #3B82F6; font-size:0.875rem; color:var(--text-primary);">
                            <strong>Explanation:</strong> ${escapeHtml(q.explanation || 'Based on core syllabus principles.')}
                        </div>
                    </div>
                `;
            }).join('');

            document.getElementById('activeTestView').style.display = 'none';
            document.getElementById('testListView').style.display = 'none';
            document.getElementById('testReviewView').style.display = 'block';
            window.scrollTo({ top: 0, behavior: 'smooth' });
            if (accVal >= 70 && window.MotionEngine && typeof window.MotionEngine.burstConfetti === 'function') {
                window.MotionEngine.burstConfetti({ originY: 0.42 });
            }
        }
    } catch {
        showToast('Error loading test review', 'error');
    }
}

function backToList() {
    document.getElementById('activeTestView').style.display = 'none';
    document.getElementById('testReviewView').style.display = 'none';
    document.getElementById('testListView').style.display = 'block';
    loadMockTests();
}
