// shared-notes.js — Collaborative Notes & Version History Controller

let allNotes = [];
let userSubjects = [];

document.addEventListener('DOMContentLoaded', async () => {
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  await loadSubjects();
  await loadNotes();
});

async function loadSubjects() {
  try {
    const res = await API.get('/api/subjects');
    userSubjects = res.subjects || res.data || (Array.isArray(res) ? res : []);
    
    // Populate filter and modal dropdowns
    const filter = document.getElementById('noteSubjectFilter');
    const modalSelect = document.getElementById('noteSubjectInput');

    const opts = userSubjects.map(s => `<option value="${s.id}">${escapeHtml(s.name || s.subject_name)}</option>`).join('');
    if (filter) filter.innerHTML = '<option value="">All Subjects</option>' + opts;
    if (modalSelect) {
      modalSelect.innerHTML = (userSubjects.length > 0 ? '<option value="">-- Choose Subject --</option>' : '<option value="">No subjects found — add one first</option>') + opts;
    }
  } catch (err) {
    console.error('Error loading subjects:', err);
  }
}

async function loadNotes() {
  const container = document.getElementById('notesContainer');
  const subjectId = document.getElementById('noteSubjectFilter').value;
  const url = subjectId ? `/api/shared-notes/list?subject_id=${subjectId}` : '/api/shared-notes/list';

  try {
    const res = await API.get(url);
    allNotes = res.notes || [];
    renderNotesList(allNotes);
  } catch (err) {
    console.error('Failed to load notes:', err);
    container.innerHTML = `<div style="grid-column:1/-1; color:var(--danger); text-align:center; padding:30px;">Failed to load notes: ${err.message}</div>`;
  }
}

function renderNotesList(notes) {
  const container = document.getElementById('notesContainer');
  const currentUser = API.getCurrentUser() || {};

  if (notes.length === 0) {
    container.innerHTML = `
      <div style="grid-column:1/-1; text-align:center; padding:60px 20px; background:var(--bg-card); border-radius:24px; border:1px dashed var(--border);">
        <div style="font-size:3rem; margin-bottom:12px;">📑</div>
        <h3 style="font-size:1.25rem; font-weight:800; margin-bottom:6px;">No Notes Found</h3>
        <p style="color:var(--text-muted); font-size:0.9rem; max-width:400px; margin:0 auto 18px auto;">
          Create notes for difficult formulas, code snippets, or chapter summaries and track revision changes over time.
        </p>
        <button class="btn btn-primary" onclick="openCreateNoteModal()">
          <i class="bi bi-plus-lg"></i> Create First Note
        </button>
      </div>
    `;
    return;
  }

  container.innerHTML = notes.map(n => {
    const isOwner = currentUser.id === n.user_id;
    const preview = (n.content || '').slice(0, 180) + ((n.content || '').length > 180 ? '...' : '');

    return `
      <div class="note-card">
        <div>
          <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:8px;">
            <span style="font-size:0.75rem; font-weight:700; padding:3px 8px; border-radius:6px; background:rgba(37,99,235,0.18); color:#60A5FA; border:1px solid rgba(59,130,246,0.3);">
              ${escapeHtml(n.subject_name || 'General')}
            </span>
            <span style="font-size:0.75rem; color:var(--text-muted);">
              ${n.is_public ? '<i class="bi bi-globe"></i> Public' : '<i class="bi bi-lock"></i> Private'}
            </span>
          </div>
          <h3 style="font-size:1.15rem; font-weight:800; margin:0 0 8px 0; color:var(--text);">${escapeHtml(n.title)}</h3>
          <p style="font-size:0.875rem; color:var(--text-muted); line-height:1.5; margin:0 0 16px 0; white-space:pre-line;">
            ${escapeHtml(preview)}
          </p>
        </div>
        <div>
          <div style="font-size:0.75rem; color:var(--text-muted); margin-bottom:12px; display:flex; justify-content:space-between;">
            <span>By ${escapeHtml(n.author_name || 'Student')}</span>
            <span>v${n.version_count || n.version || 1} &bull; ${(n.updated_at || n.created_at || '').slice(0, 10)}</span>
          </div>
          <div style="display:flex; gap:8px;">
            <button class="btn btn-secondary btn-sm" style="flex:1;" onclick="openEditNoteModal(${n.id})">
              <i class="bi bi-pencil-square"></i> ${isOwner ? 'Edit' : 'View'}
            </button>
            <button class="btn btn-secondary btn-sm" onclick="viewHistory(${n.id})" title="Version History">
              <i class="bi bi-clock-history"></i>
            </button>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

function filterNotes() {
  const query = document.getElementById('noteSearchInput').value.toLowerCase().trim();
  if (!query) {
    renderNotesList(allNotes);
    return;
  }

  const filtered = allNotes.filter(n => 
    (n.title && n.title.toLowerCase().includes(query)) ||
    (n.content && n.content.toLowerCase().includes(query)) ||
    (n.subject_name && n.subject_name.toLowerCase().includes(query))
  );

  renderNotesList(filtered);
}

// Create & Edit Modal
function openCreateNoteModal() {
  document.getElementById('noteModalTitle').textContent = 'Create Study Note';
  document.getElementById('editNoteId').value = '';
  document.getElementById('noteTitleInput').value = '';
  document.getElementById('noteSubjectInput').value = '';
  document.getElementById('noteContentInput').value = '';
  document.getElementById('notePublicInput').value = '1';
  document.getElementById('changeSummaryGroup').style.display = 'none';
  document.getElementById('deleteNoteBtn').style.display = 'none';
  document.getElementById('noteModal').style.display = 'flex';
}

async function openEditNoteModal(noteId) {
  try {
    const res = await API.get(`/api/shared-notes/${noteId}`);
    const note = res.note;
    if (!note) return;

    const currentUser = API.getCurrentUser() || {};
    const isOwner = currentUser.id === note.user_id;

    document.getElementById('noteModalTitle').textContent = isOwner ? 'Edit Study Note' : 'View Study Note';
    document.getElementById('editNoteId').value = note.id;
    document.getElementById('noteTitleInput').value = note.title;
    document.getElementById('noteSubjectInput').value = note.subject_id || '';
    document.getElementById('noteContentInput').value = note.content;
    document.getElementById('notePublicInput').value = note.is_public ? '1' : '0';
    document.getElementById('noteSummaryInput').value = '';
    
    // Only show version summary if editing existing
    document.getElementById('changeSummaryGroup').style.display = isOwner ? 'block' : 'none';
    document.getElementById('deleteNoteBtn').style.display = isOwner ? 'block' : 'none';

    document.getElementById('noteModal').style.display = 'flex';
  } catch (err) {
    alert('Failed to load note: ' + err.message);
  }
}

function closeNoteModal() {
  document.getElementById('noteModal').style.display = 'none';
}

async function handleSaveNote(e) {
  e.preventDefault();
  const id = document.getElementById('editNoteId').value;
  const title = document.getElementById('noteTitleInput').value.trim();
  const subject_id = document.getElementById('noteSubjectInput').value ? parseInt(document.getElementById('noteSubjectInput').value, 10) : null;
  const content = document.getElementById('noteContentInput').value.trim();
  const is_public = document.getElementById('notePublicInput').value === '1';
  const change_summary = document.getElementById('noteSummaryInput').value.trim();

  if (!title || !content || !subject_id) {
    alert('Subject, title, and content are required.');
    return;
  }

  const payload = {
    title,
    content,
    subject_id,
    is_public,
    change_summary: change_summary || 'Updated note content'
  };

  try {
    if (id) {
      await API.put(`/api/shared-notes/${id}`, payload);
    } else {
      await API.post('/api/shared-notes', payload);
    }
    closeNoteModal();
    await loadNotes();
  } catch (err) {
    alert('Failed to save note: ' + err.message);
  }
}

async function handleDeleteNote() {
  const id = document.getElementById('editNoteId').value;
  if (!id) return;
  if (!confirm('Are you sure you want to delete this note and its version history?')) return;

  try {
    await API.delete(`/api/shared-notes/${id}`);
    closeNoteModal();
    await loadNotes();
  } catch (err) {
    alert('Failed to delete note: ' + err.message);
  }
}

// Version History Modal
async function viewHistory(noteId) {
  const modal = document.getElementById('historyModal');
  const container = document.getElementById('historyContainer');
  modal.style.display = 'flex';
  container.innerHTML = '<p style="color:var(--text-muted); font-size:0.9rem;">Loading version history...</p>';

  try {
    const res = await API.get(`/api/shared-notes/${noteId}/history`);
    const versions = res.versions || [];

    if (versions.length === 0) {
      container.innerHTML = '<p style="color:var(--text-muted); font-size:0.9rem;">No prior revisions archived yet. (Revisions are recorded whenever a note is modified).</p>';
      return;
    }

    container.innerHTML = versions.map((v, idx) => `
      <div class="version-item">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
          <span style="font-weight:800; color:var(--primary);">Version ${v.version || (versions.length - idx)}</span>
          <span style="font-size:0.75rem; color:var(--text-muted);">${(v.created_at || '').slice(0, 16)}</span>
        </div>
        <div style="font-size:0.8rem; font-weight:700; color:var(--text); margin-bottom:6px;">
          ${escapeHtml(v.change_summary || 'Revision snapshot')}
        </div>
        <div style="font-size:0.8rem; color:var(--text-muted); max-height:80px; overflow-y:auto; background:var(--bg-card); padding:6px 10px; border-radius:8px; white-space:pre-line;">
          ${escapeHtml((v.content || '').slice(0, 240))}
        </div>
      </div>
    `).join('');
  } catch (err) {
    container.innerHTML = `<p style="color:var(--danger); font-size:0.85rem;">Failed to load history: ${err.message}</p>`;
  }
}

function closeHistoryModal() {
  document.getElementById('historyModal').style.display = 'none';
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
