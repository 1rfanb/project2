/* ============================================================
   study-groups.js — Study Groups page logic
   ============================================================ */

'use strict';

let currentTab = 'my';
let discoverDebounceTimer = null;
const userId = getUserId();

/* ── Init ──────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
    if (!requireAuth()) return;
    initShell();
    initThemeToggle();
    loadSubjectsForModal();
    loadMyGroups();
});

/* ── Theme Toggle ───────────────────────────────────────── */
function initThemeToggle() {
    const saved = typeof getStoredTheme === 'function'
        ? getStoredTheme()
        : (localStorage.getItem('examplanner_theme') || 'dark');
    if (typeof applyAppTheme === 'function') {
        applyAppTheme(saved);
    } else {
        document.documentElement.setAttribute('data-theme', saved);
        updateThemeBtn(saved);
    }
}

function updateThemeBtn(theme) {
    const icon  = document.getElementById('themeIcon');
    const label = document.getElementById('themeLabel');
    if (!icon || !label) return;
    if (theme === 'dark') {
        icon.className  = 'bi bi-moon-stars-fill';
        label.textContent = 'Dark';
    } else {
        icon.className  = 'bi bi-sun-fill';
        label.textContent = 'Light';
    }
}

/* ── Tab Switching ──────────────────────────────────────── */
function switchTab(tab) {
    currentTab = tab;
    document.querySelectorAll('.tab-btn').forEach((btn, i) => {
        btn.classList.toggle('active', (i === 0 && tab === 'my') || (i === 1 && tab === 'discover'));
    });
    document.getElementById('panelMyGroups').classList.toggle('active', tab === 'my');
    document.getElementById('panelDiscover').classList.toggle('active', tab === 'discover');

    if (tab === 'my') {
        loadMyGroups();
    } else {
        loadDiscoverGroups();
    }
}

/* ── My Groups ──────────────────────────────────────────── */
async function loadMyGroups() {
    const grid = document.getElementById('myGroupsGrid');
    grid.innerHTML = `<div class="loading-state"><div class="spinner spinner-lg"></div><span>Loading your groups…</span></div>`;

    const res = await apiGet(`/api/groups/my/${userId}`);
    if (!res.ok) {
        grid.innerHTML = renderError('Failed to load your groups.');
        return;
    }

    const groups = res.data.groups || res.data || [];
    document.getElementById('groupsCountLabel').textContent = `${groups.length} group${groups.length !== 1 ? 's' : ''}`;

    if (!groups.length) {
        grid.innerHTML = `
            <div class="empty-state" style="grid-column:1/-1;">
                <div class="empty-state-mascot">🧑‍🎓</div>
                <div class="empty-state-title">No groups yet</div>
                <p class="empty-state-desc">Create or join a group to start collaborating with peers.</p>
                <button class="btn btn-primary mt-4" onclick="openCreateGroupModal()">
                    <i class="bi bi-plus-lg"></i> Create Group
                </button>
            </div>`;
        return;
    }

    grid.innerHTML = groups.map(g => renderMyGroupCard(g)).join('');
}

function renderMyGroupCard(g) {
    const roleBadge = getRoleBadge(g.user_role);
    const isOwner   = (g.user_role === 'owner');

    return `
    <div class="group-card">
        <div class="group-card-header">
            <div style="flex:1; min-width:0;">
                <div class="group-name">${escapeHtml(g.name)}</div>
                ${g.subject_name ? `<span class="badge badge-green mt-2" style="margin-top:6px;">${escapeHtml(g.subject_name)}</span>` : ''}
            </div>
            ${roleBadge}
        </div>
        <p class="group-desc">${escapeHtml(g.description || 'No description provided.')}</p>
        <div class="group-meta">
            <span><i class="bi bi-people"></i> ${g.member_count ?? 0} members</span>
            <span><i class="bi bi-files"></i> ${g.resource_count ?? 0} resources</span>
            ${g.privacy === 'private'
                ? '<span><i class="bi bi-lock-fill" style="color:var(--warning);"></i> Private</span>'
                : '<span><i class="bi bi-globe2" style="color:var(--primary);"></i> Public</span>'}
        </div>
        <div class="group-actions">
            <a href="group-detail.html?id=${g.id}" class="btn btn-primary btn-sm">
                <i class="bi bi-box-arrow-in-right"></i> Open Group
            </a>
            <a href="group-detail.html?id=${g.id}&chat=open" class="btn btn-secondary btn-sm">
                <i class="bi bi-chat-dots-fill"></i> Live Chat
            </a>
            ${!isOwner ? `
            <button class="btn btn-secondary btn-sm" onclick="leaveGroup(${g.id}, '${escapeHtml(g.name)}')">
                <i class="bi bi-box-arrow-left"></i> Leave
            </button>` : ''}
        </div>
    </div>`;
}

async function leaveGroup(groupId, groupName) {
    if (!confirm(`Leave "${groupName}"? You can rejoin later.`)) return;
    const res = await apiPost(`/api/groups/${groupId}/leave`, { user_id: userId });
    if (res.ok) {
        showToast(`Left "${groupName}" successfully.`, 'success');
        loadMyGroups();
    } else {
        showToast(res.data?.message || 'Could not leave group.', 'error');
    }
}

/* ── Discover Groups ────────────────────────────────────── */
function onDiscoverSearch() {
    clearTimeout(discoverDebounceTimer);
    discoverDebounceTimer = setTimeout(loadDiscoverGroups, 400);
}

async function loadDiscoverGroups() {
    const q    = document.getElementById('discoverSearch')?.value?.trim() || '';
    const grid = document.getElementById('discoverGrid');
    grid.innerHTML = `<div class="loading-state"><div class="spinner spinner-lg"></div><span>Searching groups…</span></div>`;

    const res = await apiGet(`/api/groups/discover?user_id=${userId}&q=${encodeURIComponent(q)}`);
    if (!res.ok) {
        grid.innerHTML = renderError('Failed to load groups.');
        return;
    }

    const groups = res.data.groups || res.data || [];
    document.getElementById('groupsCountLabel').textContent = `${groups.length} group${groups.length !== 1 ? 's' : ''}`;

    if (!groups.length) {
        grid.innerHTML = `
            <div class="empty-state" style="grid-column:1/-1;">
                <div class="empty-state-mascot">🔍</div>
                <div class="empty-state-title">No groups found</div>
                <p class="empty-state-desc">Try a different search term or create your own group.</p>
            </div>`;
        return;
    }

    grid.innerHTML = groups.map(g => renderDiscoverCard(g)).join('');
}

function renderDiscoverCard(g) {
    const isMember = g.is_member;
    const isPrivate = g.privacy === 'private';

    let actionBtn;
    if (isMember) {
        actionBtn = `<a href="group-detail.html?id=${g.id}" class="btn btn-secondary btn-sm"><i class="bi bi-eye"></i> View</a>`;
    } else if (isPrivate) {
        actionBtn = `<button class="btn btn-outline btn-sm" onclick="requestAccess(${g.id})">
                        <i class="bi bi-lock-fill"></i> Request Access
                     </button>`;
    } else {
        actionBtn = `<button class="btn btn-primary btn-sm" onclick="joinPublicGroup(${g.id})">
                        <i class="bi bi-person-plus"></i> Join
                     </button>`;
    }

    return `
    <div class="group-card">
        <div class="group-card-header">
            <div style="flex:1;min-width:0;">
                <div class="group-name">
                    ${isPrivate ? '<i class="bi bi-lock-fill" style="color:var(--warning);font-size:0.8rem;margin-right:4px;"></i>' : ''}
                    ${escapeHtml(g.name)}
                </div>
                ${g.subject_name ? `<span class="badge badge-lime" style="margin-top:6px;">${escapeHtml(g.subject_name)}</span>` : ''}
            </div>
        </div>
        <p class="group-desc">${escapeHtml(g.description || 'No description.')}</p>
        <div class="group-meta">
            <span><i class="bi bi-people"></i> ${g.member_count ?? 0} members</span>
            <span><i class="bi bi-person-check"></i> ${g.max_members ?? '∞'} max</span>
        </div>
        <div class="group-actions">${actionBtn}</div>
    </div>`;
}

async function joinPublicGroup(groupId) {
    const res = await apiPost(`/api/groups/${groupId}/join`, { user_id: userId });
    if (res.ok) {
        showToast('Joined group successfully!', 'success');
        loadDiscoverGroups();
    } else {
        showToast(res.data?.message || 'Could not join group.', 'error');
    }
}

async function requestAccess(groupId) {
    const res = await apiPost(`/api/groups/${groupId}/request-access`, { user_id: userId });
    if (res.ok) {
        showToast('Access request sent!', 'info');
        loadDiscoverGroups();
    } else {
        showToast(res.data?.message || 'Request failed.', 'error');
    }
}

/* ── Join by Code ───────────────────────────────────────── */
async function joinByCode() {
    const code = document.getElementById('joinCodeInput')?.value?.trim().toUpperCase();
    if (!code || code.length !== 8) {
        showToast('Please enter a valid 8-character invitation code.', 'warning');
        return;
    }
    const res = await apiPost('/api/groups/join-code', { user_id: userId, invitation_code: code });
    if (res.ok) {
        showToast('Successfully joined the group!', 'success');
        document.getElementById('joinCodeInput').value = '';
        loadMyGroups();
    } else {
        showToast(res.data?.message || 'Invalid or expired code.', 'error');
    }
}

/* ── Create Group Modal ─────────────────────────────────── */
async function loadSubjectsForModal() {
    const sel = document.getElementById('cgSubject');
    if (!sel) return;
    const res = await apiGet(`/api/subjects/${userId}`);
    if (!res.ok) return;
    const subjects = res.data.subjects || res.data || [];
    subjects.forEach(s => {
        const opt = document.createElement('option');
        opt.value = s.id;
        opt.textContent = s.name;
        sel.appendChild(opt);
    });
}

function openCreateGroupModal() {
    openModal('createGroupModal');
}

async function submitCreateGroup() {
    const nameInput  = document.getElementById('cgName');
    const name       = nameInput.value.trim();
    const desc       = document.getElementById('cgDesc').value.trim();
    const subjectId  = document.getElementById('cgSubject').value;
    const privacy    = document.querySelector('input[name="cgPrivacy"]:checked')?.value || 'public';
    const maxMembers = parseInt(document.getElementById('cgMaxMembers').value) || 50;

    if (!name || name.length < 3) {
        showToast('Group name must be at least 3 characters.', 'error');
        nameInput.classList.add('is-invalid');
        nameInput.focus();
        return;
    }
    nameInput.classList.remove('is-invalid');

    const submitBtn = document.querySelector('#createGroupModal .btn-primary');
    const originalBtnHtml = submitBtn ? submitBtn.innerHTML : '';
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status" style="width:14px;height:14px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;display:inline-block;animation:spin 0.75s linear infinite;margin-right:6px;"></span> Creating...';
    }

    try {
        const res = await apiPost('/api/groups', {
            user_id    : userId,
            name,
            description: desc,
            subject_id : subjectId || null,
            privacy,
            max_members: maxMembers
        });

        if (res.ok) {
            const newGroupId = res.data?.group_id || res.data?.id || res.data?.group?.id;
            showToast('Group created successfully! 🎉 Opening dashboard...', 'success');
            closeModal('createGroupModal');
            nameInput.value                               = '';
            document.getElementById('cgDesc').value       = '';
            document.getElementById('cgSubject').value    = '';
            document.getElementById('cgMaxMembers').value = '50';
            loadMyGroups();
            switchTab('my');
            if (newGroupId) {
                setTimeout(() => {
                    window.location.href = `group-detail.html?id=${newGroupId}`;
                }, 800);
            }
        } else {
            showToast(res.data?.message || 'Failed to create group.', 'error');
        }
    } catch (err) {
        console.error('Error creating group:', err);
        showToast('An unexpected error occurred while creating group.', 'error');
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = originalBtnHtml;
        }
    }
}

/* ── Utilities ──────────────────────────────────────────── */
function getRoleBadge(role) {
    const map = {
        owner      : 'badge-green',
        moderator  : 'badge-blue',
        member     : 'badge-gray',
    };
    const cls   = map[role] || 'badge-gray';
    const label = role ? role.charAt(0).toUpperCase() + role.slice(1) : 'Member';
    return `<span class="badge ${cls}">${label}</span>`;
}

function renderError(msg) {
    return `<div class="empty-state" style="grid-column:1/-1;">
        <div class="empty-state-mascot">⚠️</div>
        <div class="empty-state-title">${escapeHtml(msg)}</div>
    </div>`;
}

function handleModalOverlayClick(e, modalId) {
    if (e.target.id === modalId) closeModal(modalId);
}
