/* ============================================================
   ai-assistant.js — 10-Capability AI Study Chatbot Controller
   ============================================================ */

let currentConversationId = null;
let currentMode = 'explain_concept';
let recognition = null;
let isRecording = false;
let attachedMaterial = null; // { filename, extracted_text, char_count }

const CAPABILITY_META = {
  explain_concept: {
    label: 'Explain Concepts',
    icon: '💡',
    desc: 'Break down tough topics in simple language with clear analogies & examples.',
    placeholder: 'e.g., Explain deadlock in Operating Systems with a simple real-life example',
    prompts: [
      'Explain virtual memory and paging with a simple analogy',
      'Explain CAP theorem in simple terms with examples',
      'Explain backpropagation intuitively without heavy math',
    ],
  },
  study_schedule: {
    label: 'Create Study Schedules',
    icon: '🗓️',
    desc: 'Build personalized study timetables based on upcoming exams & available hours.',
    placeholder: 'e.g., Create a study schedule for my upcoming exams with 4 hours per day',
    prompts: [
      'Create a 3 hours/day study schedule based on my upcoming exams',
      'Build a 7-day intensive revision timetable for my hardest subject',
      'Suggest how to balance 2 exams in the same week',
    ],
  },
  summarize_notes: {
    label: 'Summarize Notes',
    icon: '📝',
    desc: 'Upload PDF/DOCX/TXT study materials or paste notes for concise takeaways.',
    placeholder: 'Attach a file (📎) or paste your notes here to get a concise summary...',
    prompts: [
      'Summarize my attached study notes into key bullet points',
      'Extract key definitions and formulas from my uploaded material',
      'Create a 1-minute quick revision sheet from my notes',
    ],
  },
  solve_doubts: {
    label: 'Solve Academic Doubts',
    icon: '🧠',
    desc: 'Step-by-step answers across math, science, programming, and engineering.',
    placeholder: 'e.g., Solve dy/dx + 2y = e^(-x) step by step',
    prompts: [
      'How do I solve recurrence T(n) = 2T(n/2) + n using Master Theorem?',
      'Explain Bayes theorem with a step-by-step medical test example',
      'Why does entropy increase in irreversible thermodynamic processes?',
    ],
  },
  analyze_syllabus: {
    label: 'Analyze Syllabus',
    icon: '🔍',
    desc: 'Inspect your syllabus topics and highlight high-risk or pending areas.',
    placeholder: 'e.g., Analyze my current syllabus topics and tell me what needs attention',
    prompts: [
      'Analyze my syllabus and highlight topics needing immediate attention',
      'Which topics in my subjects are hardest or lowest confidence?',
      'Suggest the best order to study my remaining topics',
    ],
  },
  track_progress: {
    label: 'Track Study Progress',
    icon: '📈',
    desc: 'Review completed vs. remaining topics and see what to study next.',
    placeholder: 'e.g., Summarize my study progress and tell me what to study next',
    prompts: [
      'Give me a live summary of my study progress and streak',
      'What are the top 3 topics I should study next?',
      'How consistent have my focus sessions been so far?',
    ],
  },
  study_strategies: {
    label: 'Study Strategies',
    icon: '🚀',
    desc: 'Get revision techniques, time-management plans, and exam-day strategies.',
    placeholder: 'e.g., What revision strategy works best 5 days before finals?',
    prompts: [
      'Give me a high-retention revision strategy for exams in 7 days',
      'How do I use active recall and spaced repetition effectively?',
      'How should I manage time during a 3-hour university exam?',
    ],
  },
  programming: {
    label: 'Programming Assistant',
    icon: '💻',
    desc: 'Explain code, debug errors, optimize complexity, and view examples.',
    placeholder: 'Paste code or an error message, or ask for a programming example...',
    prompts: [
      'Explain Python decorators with a practical example',
      'Why do I get IndexError / KeyError in loops and how do I debug it?',
      'Write and explain binary search in Python with time complexity',
    ],
  },
  exam_prep: {
    label: 'Exam Preparation',
    icon: '🎯',
    desc: 'Generate practice questions and break down previous-year exam patterns.',
    placeholder: 'e.g., Generate 3 practice questions on Database Normalization with answers',
    prompts: [
      'Generate practice MCQs and short-answer questions on my subject',
      'Explain how to structure a 10-mark university exam answer',
      'Quiz me on core Operating Systems synchronization concepts',
    ],
  },
  group_assist: {
    label: 'Academic Group Assistance',
    icon: '👥',
    desc: 'Understand shared group notes and collaborative study resources.',
    placeholder: 'e.g., Summarize and explain the shared notes in my study group',
    prompts: [
      'Summarize the shared notes and resources in my study group',
      'Explain key concepts from our group study materials',
      'Suggest 3 quiz questions I can share in our group live chat',
    ],
  },
};

document.addEventListener('DOMContentLoaded', async () => {
  if (!requireAuth()) return;

  const params = new URLSearchParams(window.location.search);
  const urlMode = params.get('mode');
  const urlSubjectId = params.get('subject_id');
  const urlGroupId = params.get('group_id');

  await loadContextOptions(urlSubjectId, urlGroupId);
  await loadConversations();
  setupSpeechRecognition();

  if (urlMode && CAPABILITY_META[urlMode]) {
    setMode(urlMode);
  } else {
    setMode('explain_concept');
  }
  renderWelcomeCanvas();
});

async function loadContextOptions(preselectSubject = null, preselectGroup = null) {
  const subjSelect = document.getElementById('chatSubjectSelect');
  const grpSelect = document.getElementById('chatGroupSelect');
  try {
    const res = await apiRequest('/api/assistant/context-options');
    if (res.ok && res.data) {
      if (subjSelect && Array.isArray(res.data.subjects)) {
        subjSelect.innerHTML =
          '<option value="">All Subjects (Global)</option>' +
          res.data.subjects.map(s => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join('');
        if (preselectSubject) subjSelect.value = String(preselectSubject);
      }
      if (grpSelect && Array.isArray(res.data.groups)) {
        grpSelect.innerHTML =
          '<option value="">All My Study Groups</option>' +
          res.data.groups.map(g => `<option value="${g.id}">${escapeHtml(g.name)}</option>`).join('');
        if (preselectGroup) grpSelect.value = String(preselectGroup);
      }
      return;
    }
  } catch {}

  // Fallback subject loading
  const uid = getUserId();
  if (subjSelect && uid) {
    try {
      const res = await apiRequest(`/api/subjects?user_id=${uid}`);
      const list = res.data?.subjects || (Array.isArray(res.data) ? res.data : []);
      subjSelect.innerHTML =
        '<option value="">All Subjects (Global)</option>' +
        list.map(s => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join('');
      if (preselectSubject) subjSelect.value = String(preselectSubject);
    } catch {}
  }
}

async function loadConversations() {
  const uid = getUserId();
  const container = document.getElementById('conversationsList');
  if (!container) return;

  try {
    const res = await apiRequest(`/api/assistant/conversations/${uid}`);
    if (res.ok && res.data && res.data.conversations) {
      const convs = res.data.conversations;
      if (convs.length === 0) {
        container.innerHTML = '<div style="text-align:center; padding:20px; color:var(--text-muted); font-size:0.85rem;">No previous sessions.</div>';
        return;
      }
      container.innerHTML = convs.map((c, idx) => `
        <div class="motion-reveal-in" onclick="selectConversation(${c.id})" style="--stagger:${Math.min(idx, 10)}; padding:10px 12px; border-radius:10px; margin-bottom:6px; cursor:pointer; background:${currentConversationId === c.id ? 'rgba(37, 99, 235, 0.2)' : 'var(--bg-secondary)'}; border:1px solid ${currentConversationId === c.id ? '#3B82F6' : 'var(--border)'}; color:var(--text-primary); font-size:0.84rem; font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; transition:all 0.15s;">
          <i class="bi bi-chat-left-text" style="margin-right:6px; color:#60A5FA;"></i>
          ${escapeHtml(c.title)}
        </div>
      `).join('');
    }
  } catch {
    container.innerHTML = '<div style="text-align:center; padding:15px; color:#ef4444; font-size:0.85rem;">Failed to load sessions.</div>';
  }
}

function renderWelcomeCanvas() {
  const container = document.getElementById('messagesContainer');
  if (!container) return;

  const cardsHtml = Object.entries(CAPABILITY_META).map(([key, meta]) => `
    <div class="welcome-skill-card" onclick="activateSkillPrompt('${key}')">
      <div style="font-weight:800; font-size:0.86rem; color:var(--text-primary); margin-bottom:4px;">
        ${meta.icon} ${escapeHtml(meta.label)}
      </div>
      <div style="font-size:0.75rem; color:var(--text-muted); line-height:1.4;">
        ${escapeHtml(meta.desc)}
      </div>
    </div>
  `).join('');

  container.innerHTML = `
    <div style="text-align:center; padding:24px 12px; color:var(--text-muted);">
      <div style="font-size:2.8rem; margin-bottom:8px;">🎓</div>
      <h3 style="font-size:1.2rem; font-weight:800; color:var(--text-primary); margin:0 0 6px 0;">
        Your 10-Skill AI Academic Chatbot
      </h3>
      <p style="font-size:0.875rem; max-width:560px; margin:0 auto;">
        Choose any capability below or type a question. Attach notes (<i class="bi bi-paperclip"></i>) to summarize, paste code to debug, or ask about your exams and study groups!
      </p>
      <div class="welcome-skills-grid">${cardsHtml}</div>
    </div>
  `;
}

function activateSkillPrompt(modeKey) {
  setMode(modeKey);
  const input = document.getElementById('chatInput');
  const meta = CAPABILITY_META[modeKey];
  if (input && meta && meta.prompts && meta.prompts.length > 0) {
    input.focus();
  }
}

function startNewChat() {
  currentConversationId = null;
  renderWelcomeCanvas();
  loadConversations();
}

async function selectConversation(convId) {
  currentConversationId = convId;
  loadConversations();
  const container = document.getElementById('messagesContainer');
  container.innerHTML = '<div style="text-align:center; padding:30px; color:#60A5FA;"><i class="bi bi-arrow-repeat spin"></i> Loading messages...</div>';

  try {
    const res = await apiRequest(`/api/assistant/conversations/${convId}/messages`);
    if (res.ok && res.data && res.data.messages) {
      const msgs = res.data.messages;
      container.innerHTML = '';
      msgs.forEach(m => renderMessage(m.role, m.content, m.citations, m.mode));
      container.scrollTop = container.scrollHeight;
    }
  } catch {
    container.innerHTML = '<div style="text-align:center; padding:20px; color:#ef4444;">Failed to load messages.</div>';
  }
}

function setMode(mode) {
  currentMode = CAPABILITY_META[mode] ? mode : 'explain_concept';
  document.querySelectorAll('.mode-pill').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.mode === currentMode);
  });

  const meta = CAPABILITY_META[currentMode];
  const input = document.getElementById('chatInput');
  if (input && meta) {
    input.placeholder = meta.placeholder;
  }

  const bar = document.getElementById('quickPromptsBar');
  if (bar && meta) {
    bar.innerHTML =
      `<span style="font-size:0.72rem;font-weight:700;color:var(--text-muted);white-space:nowrap;">${meta.icon} Try:</span>` +
      meta.prompts.map(p => `
        <button type="button" class="quick-prompt-chip" onclick="useQuickPrompt('${escapeHtml(p).replace(/'/g, "\\'")}')">
          ${escapeHtml(p)}
        </button>
      `).join('');
  }
}

function useQuickPrompt(promptText) {
  const input = document.getElementById('chatInput');
  if (!input) return;
  input.value = promptText;
  input.focus();
}

function formatMarkdownMessage(rawText) {
  const codeBlocks = [];
  let text = String(rawText || '');

  // Extract fenced code blocks before HTML escaping
  text = text.replace(/```([a-zA-Z0-9_+-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push({ lang: lang || 'code', code: code.replace(/\n$/, '') });
    return `__CODE_BLOCK_${idx}__`;
  });

  let html = escapeHtml(text)
    .replace(/`([^`]+)`/g, '<code class="ai-inline-code">$1</code>')
    .replace(/^#### (.*)$/gm, '<h5 style="margin:10px 0 4px;font-weight:800;font-size:0.95rem;">$1</h5>')
    .replace(/^### (.*)$/gm, '<h4 style="margin:10px 0 6px;font-weight:800;font-size:1.05rem;">$1</h4>')
    .replace(/^## (.*)$/gm, '<h3 style="margin:12px 0 6px;font-weight:800;font-size:1.15rem;">$1</h3>')
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/\n/g, '<br/>');

  codeBlocks.forEach((blk, idx) => {
    const encoded = encodeURIComponent(blk.code);
    const blockHtml = `
      <div class="ai-code-wrap">
        <div class="ai-code-header">
          <span>${escapeHtml(blk.lang)}</span>
          <button type="button" class="ai-code-copy" onclick="copyCodeBlock(this, '${encoded}')">Copy</button>
        </div>
        <pre><code>${escapeHtml(blk.code)}</code></pre>
      </div>
    `;
    html = html.replace(`__CODE_BLOCK_${idx}__`, blockHtml);
  });

  return html;
}

function copyCodeBlock(btn, encodedCode) {
  const text = decodeURIComponent(encodedCode || '');
  navigator.clipboard.writeText(text).then(() => {
    btn.textContent = 'Copied!';
    setTimeout(() => { btn.textContent = 'Copy'; }, 1500);
  }).catch(() => {});
}

function renderMessage(role, content, citations, mode, source = null) {
  const container = document.getElementById('messagesContainer');
  if (!container) return;

  // Clear welcome grid on first message
  if (container.querySelector('.welcome-skills-grid')) {
    container.innerHTML = '';
  }

  const msgDiv = document.createElement('div');
  msgDiv.className = `chat-msg ${role}`;

  const formattedText = formatMarkdownMessage(content);

  let citationsHtml = '';
  if (citations && Array.isArray(citations) && citations.length > 0) {
    citationsHtml = `
      <div class="citation-box">
        <div style="font-weight:700; margin-bottom:4px;"><i class="bi bi-link-45deg"></i> Grounded References:</div>
        ${citations.map(c => `<div>• <em>${escapeHtml(c.filename)}</em>: "${escapeHtml(c.snippet)}"</div>`).join('')}
      </div>
    `;
  }

  let speakBtn = '';
  if (role === 'assistant') {
    const modeBadge = CAPABILITY_META[mode]
      ? `<span style="font-size:0.7rem;font-weight:700;padding:2px 8px;border-radius:6px;background:rgba(59,130,246,0.14);color:#93C5FD;border:1px solid rgba(59,130,246,0.28);">${CAPABILITY_META[mode].icon} ${escapeHtml(CAPABILITY_META[mode].label)}</span>`
      : '';
    const sourceBadge = source === 'gemini'
      ? `<span style="font-size:0.7rem;font-weight:700;padding:2px 8px;border-radius:6px;background:rgba(37,99,235,0.18);color:#60A5FA;border:1px solid rgba(59,130,246,0.3);">Gemini AI</span>`
      : (source === 'fallback'
        ? `<span style="font-size:0.7rem;font-weight:700;padding:2px 8px;border-radius:6px;background:rgba(16,185,129,0.14);color:#34D399;border:1px solid rgba(16,185,129,0.3);">Smart Academic Engine</span>`
        : '');
    speakBtn = `
      <div style="display:flex; justify-content:space-between; align-items:center; margin-top:10px; gap:8px; flex-wrap:wrap;">
        <div style="display:flex; gap:6px; align-items:center;">${modeBadge}${sourceBadge}</div>
        <button type="button" onclick="speakText(this)" data-text="${encodeURIComponent(content)}" style="border:none; background:transparent; cursor:pointer; color:var(--text-muted); font-size:0.84rem;" title="Listen to explanation">
          <i class="bi bi-volume-up-fill"></i> Listen
        </button>
      </div>
    `;
  }

  msgDiv.innerHTML = `<div>${formattedText}</div>${citationsHtml}${speakBtn}`;
  container.appendChild(msgDiv);
  container.scrollTop = container.scrollHeight;
}

async function handleMaterialUpload(input) {
  const file = input.files && input.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append('file', file);

  const btn = document.getElementById('btnAttachMaterial');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<i class="bi bi-arrow-repeat spin"></i>';
  }

  try {
    const res = await apiUpload('/api/assistant/upload-material', formData);
    if (res.ok && res.data && res.data.extracted_text) {
      attachedMaterial = {
        filename: res.data.filename,
        extracted_text: res.data.extracted_text,
        char_count: res.data.char_count,
      };
      const bar = document.getElementById('attachmentPillBar');
      const txt = document.getElementById('attachmentPillText');
      if (bar && txt) {
        txt.innerHTML = `<i class="bi bi-file-earmark-check-fill"></i> Attached: <strong>${escapeHtml(attachedMaterial.filename)}</strong> (${attachedMaterial.char_count.toLocaleString()} chars extracted)`;
        bar.style.display = 'flex';
      }
      setMode('summarize_notes');
      const chatInput = document.getElementById('chatInput');
      if (chatInput && !chatInput.value.trim()) {
        chatInput.value = `Summarize "${attachedMaterial.filename}" into concise key points and takeaways`;
      }
      showToast(`Material "${attachedMaterial.filename}" ready for AI summarization!`, 'success');
    } else {
      showToast(res.data?.message || 'Could not extract text from file.', 'error');
    }
  } catch {
    showToast('Failed to upload study material.', 'error');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<i class="bi bi-paperclip"></i>';
    }
    input.value = '';
  }
}

function clearAttachedMaterial() {
  attachedMaterial = null;
  const bar = document.getElementById('attachmentPillBar');
  if (bar) bar.style.display = 'none';
}

async function handleSendMessage(e) {
  e.preventDefault();
  const input = document.getElementById('chatInput');
  const message = input.value.trim();
  if (!message) return;

  input.value = '';
  const btnSend = document.getElementById('btnSend');
  btnSend.disabled = true;

  renderMessage('user', message);

  const container = document.getElementById('messagesContainer');
  const typingEl = document.createElement('div');
  typingEl.className = 'chat-msg assistant ai-typing-bubble';
  typingEl.innerHTML = '<div class="ai-typing-indicator" aria-label="AI is thinking"><span></span><span></span><span></span></div>';
  container.appendChild(typingEl);
  container.scrollTop = container.scrollHeight;

  const subjectId = document.getElementById('chatSubjectSelect')?.value || null;
  const groupId = document.getElementById('chatGroupSelect')?.value || null;

  try {
    const res = await apiRequest('/api/assistant/chat', 'POST', {
      message,
      mode: currentMode,
      conversation_id: currentConversationId,
      subject_id: subjectId ? parseInt(subjectId, 10) : null,
      group_id: groupId ? parseInt(groupId, 10) : null,
      attachment_text: attachedMaterial ? attachedMaterial.extracted_text : null,
      attachment_name: attachedMaterial ? attachedMaterial.filename : null,
    });

    typingEl.remove();

    if (res.ok && res.data && res.data.data) {
      const data = res.data.data;
      currentConversationId = data.conversation_id;
      renderMessage('assistant', data.reply, data.citations, data.mode, data.source);
      loadConversations();
    } else {
      renderMessage('assistant', res.data?.message || 'Sorry, I encountered an issue processing your request.');
    }
  } catch {
    typingEl.remove();
    renderMessage('assistant', 'Network error. Please verify your connection.');
  } finally {
    btnSend.disabled = false;
  }
}

/* -------------------- Voice Assistant (Web Speech API) -------------------- */

function setupSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    const mic = document.getElementById('btnMic');
    if (mic) mic.style.display = 'none';
    return;
  }

  recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = false;
  recognition.lang = 'en-US';

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    const input = document.getElementById('chatInput');
    if (input) {
      input.value = transcript;
      showToast(`Heard: "${transcript}"`, 'info', 2000);
    }
    stopVoiceRecognition();
  };

  recognition.onerror = (event) => {
    showToast('Voice recognition error: ' + event.error, 'warning');
    stopVoiceRecognition();
  };

  recognition.onend = () => {
    stopVoiceRecognition();
  };
}

function toggleVoiceRecognition() {
  if (isRecording) {
    stopVoiceRecognition();
  } else {
    startVoiceRecognition();
  }
}

function startVoiceRecognition() {
  if (!recognition) {
    showToast('Speech recognition not supported in this browser.', 'warning');
    return;
  }
  try {
    recognition.start();
    isRecording = true;
    const mic = document.getElementById('btnMic');
    if (mic) mic.classList.add('recording');
    const banner = document.getElementById('voiceStatusBanner');
    if (banner) banner.style.display = 'flex';
  } catch {
    showToast('Could not access microphone.', 'error');
  }
}

function stopVoiceRecognition() {
  if (recognition && isRecording) {
    try { recognition.stop(); } catch {}
  }
  isRecording = false;
  const mic = document.getElementById('btnMic');
  if (mic) mic.classList.remove('recording');
  const banner = document.getElementById('voiceStatusBanner');
  if (banner) banner.style.display = 'none';
}

function speakText(btn) {
  if (!('speechSynthesis' in window)) {
    showToast('Text-to-speech not supported in this browser.', 'warning');
    return;
  }

  window.speechSynthesis.cancel();
  const rawText = decodeURIComponent(btn.dataset.text || '')
    .replace(/```[\s\S]*?```/g, ' code snippet omitted ')
    .replace(/[*#_`]/g, '')
    .replace(/\n+/g, ' ');

  const utterance = new SpeechSynthesisUtterance(rawText);
  utterance.rate = 1.0;
  utterance.pitch = 1.0;
  utterance.lang = 'en-US';

  btn.innerHTML = '<i class="bi bi-volume-mute-fill"></i> Stop';
  utterance.onend = () => {
    btn.innerHTML = '<i class="bi bi-volume-up-fill"></i> Listen';
  };
  utterance.onerror = () => {
    btn.innerHTML = '<i class="bi bi-volume-up-fill"></i> Listen';
  };

  window.speechSynthesis.speak(utterance);
}
