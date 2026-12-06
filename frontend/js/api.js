/* ============================================================
   api.js — Shared API Utilities for Intelligent Exam Planner
   ============================================================ */

/** Centralized Base URL for the Flask backend */
const API_BASE_URL = (typeof window !== 'undefined' && window.location && window.location.origin && !window.location.origin.includes(':5500') && !window.location.origin.includes(':3000'))
    ? window.location.origin
    : 'http://127.0.0.1:5000';
const API_BASE = API_BASE_URL;

/* -------------------- Auth Helpers -------------------- */

/**
 * Read the logged-in user object from localStorage.
 * Returns { id, name, email } or null.
 */
function getUser() {
    try {
        const raw = localStorage.getItem('examplanner_user');
        if (!raw) return null;
        const user = JSON.parse(raw);
        if (user && user.id && user.email) return user;
        return null;
    } catch {
        return null;
    }
}

/**
 * Get current user ID (convenience helper).
 * Returns integer or null.
 */
function getUserId() {
    const user = getUser();
    return user ? user.id : null;
}

/**
 * Save user object and optional bearer token to localStorage.
 */
function saveUser(user, token = null) {
    localStorage.setItem('examplanner_user', JSON.stringify(user));
    if (token) {
        localStorage.setItem('examplanner_token', token);
    }
}

/**
 * Clear stored user and token (logout).
 */
function clearUser() {
    localStorage.removeItem('examplanner_user');
    localStorage.removeItem('examplanner_token');
}

/**
 * Redirect to login page if no user is stored.
 * Call this at the top of every protected page.
 */
function requireAuth() {
    if (!getUser()) {
        window.location.href = 'login.html';
        return false;
    }
    return true;
}

/* -------------------- Core API Request Wrapper -------------------- */

/**
 * Generic fetch wrapper for backend API calls.
 *
 * @param {string}  endpoint  — API path, e.g. '/api/subjects/1'
 * @param {string}  method    — HTTP method (GET, POST, PUT, DELETE)
 * @param {object}  [body]    — JSON body for POST/PUT requests
 * @returns {Promise<{ok: boolean, status: number, data: any}>}
 */
async function apiRequest(endpoint, method = 'GET', body = null) {
    const url = API_BASE_URL + endpoint;
    const headers = { 'Content-Type': 'application/json' };

    const token = localStorage.getItem('examplanner_token');
    if (token && token !== 'null' && token !== 'undefined' && token.trim() !== '') {
        headers['Authorization'] = 'Bearer ' + token;
    }

    const options = {
        method,
        headers,
    };

    if (body !== null && (method === 'POST' || method === 'PUT' || method === 'PATCH')) {
        options.body = JSON.stringify(body);
    }

    try {
        const response = await fetch(url, options);
        let data = {};

        const text = await response.text();
        if (text) {
            try {
                data = JSON.parse(text);
            } catch {
                data = { message: text };
            }
        }

        // Proactive 401 Session Recovery:
        if (response.status === 401) {
            console.warn(`[Auth 401] Access denied on ${method} ${endpoint}:`, data.message || 'Unauthorized');
            localStorage.removeItem('examplanner_token');
            localStorage.removeItem('examplanner_user');

            const currentPath = (window.location.pathname || '').toLowerCase();
            const isAuthPage = currentPath.endsWith('login.html') ||
                               currentPath.endsWith('register.html') ||
                               currentPath.endsWith('index.html') ||
                               currentPath === '/' ||
                               currentPath === '';
            if (!isAuthPage && !window.__redirectingToLogin) {
                window.__redirectingToLogin = true;
                if (typeof showToast === 'function') {
                    showToast('Session expired or unauthorized. Redirecting to login...', 'warning');
                }
                setTimeout(() => {
                    window.location.href = 'login.html?expired=1';
                }, 800);
            }
        }

        return { ok: response.ok, status: response.status, data };
    } catch (error) {
        console.error(`API request failed: ${method} ${url}`, error);
        return {
            ok: false,
            status: 0,
            data: { message: 'Unable to connect to backend server at ' + API_BASE_URL }
        };
    }
}

/* -------------------- Reusable HTTP Verb Functions -------------------- */

/** Perform GET request */
async function apiGet(endpoint) {
    return apiRequest(endpoint, 'GET');
}

/** Perform POST request */
async function apiPost(endpoint, body) {
    return apiRequest(endpoint, 'POST', body);
}

/** Perform PUT request */
async function apiPut(endpoint, body) {
    return apiRequest(endpoint, 'PUT', body);
}

/** Perform DELETE request */
async function apiDelete(endpoint) {
    return apiRequest(endpoint, 'DELETE');
}

/** Download authenticated binary/file response using Bearer token */
async function apiDownload(endpoint, fallbackFilename = 'download') {
    const url = API_BASE_URL + endpoint;
    const headers = {};
    const token = localStorage.getItem('examplanner_token');
    if (token && token !== 'null' && token !== 'undefined' && token.trim() !== '') {
        headers['Authorization'] = 'Bearer ' + token;
    }
    try {
        const response = await fetch(url, { headers });
        if (!response.ok) {
            let msg = `Download failed (${response.status})`;
            try {
                const errJson = await response.json();
                if (errJson?.message) msg = errJson.message;
            } catch {}
            if (typeof showToast === 'function') showToast(msg, 'error');
            return false;
        }
        const blob = await response.blob();
        let filename = fallbackFilename;
        const disp = response.headers.get('Content-Disposition') || '';
        const match = disp.match(/filename="?([^";]+)"?/i);
        if (match && match[1]) filename = match[1];
        const objUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = objUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(objUrl);
        return true;
    } catch (err) {
        console.error('Authenticated download failed:', err);
        if (typeof showToast === 'function') showToast('Download failed due to network error', 'error');
        return false;
    }
}

/**
 * Upload files using multipart/form-data.
 * Injects Bearer token and allows browser to set boundary header automatically.
 */
async function apiUpload(endpoint, formData) {
    const url = API_BASE_URL + endpoint;
    const headers = {};

    const token = localStorage.getItem('examplanner_token');
    if (token && token !== 'null' && token !== 'undefined' && token.trim() !== '') {
        headers['Authorization'] = 'Bearer ' + token;
    }

    try {
        const response = await fetch(url, {
            method: 'POST',
            headers,
            body: formData
        });

        let data = {};
        const text = await response.text();
        if (text) {
            try {
                data = JSON.parse(text);
            } catch {
                data = { message: text };
            }
        }

        if (response.status === 401) {
            console.warn(`[Auth 401] Access denied on upload ${endpoint}`);
            localStorage.removeItem('examplanner_token');
            localStorage.removeItem('examplanner_user');
            if (typeof showToast === 'function') {
                showToast('Session expired. Please sign in again.', 'warning');
            }
            setTimeout(() => {
                window.location.href = 'login.html?expired=1';
            }, 800);
        }

        return { ok: response.ok, status: response.status, data };
    } catch (error) {
        console.error(`API upload failed: POST ${url}`, error);
        return {
            ok: false,
            status: 0,
            data: { message: 'Unable to connect to backend server at ' + API_BASE_URL }
        };
    }
}

/* -------------------- Toast Notifications -------------------- */

function _ensureToastContainer() {
    let container = document.getElementById('toastContainer');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toastContainer';
        container.className = 'toast-container';
        document.body.appendChild(container);
    }
    return container;
}

/**
 * Show a toast notification.
 * @param {string} message
 * @param {'success'|'error'|'warning'|'info'} type
 * @param {number} duration — auto-dismiss milliseconds (default 4000)
 */
function showToast(message, type = 'info', duration = 4000) {
    const container = _ensureToastContainer();

    const icons = {
        success: 'bi-check-circle-fill',
        error:   'bi-exclamation-triangle-fill',
        warning: 'bi-exclamation-circle-fill',
        info:    'bi-info-circle-fill',
    };

    const toast = document.createElement('div');
    toast.className = `toast-item toast-${type}`;
    toast.innerHTML = `
        <i class="bi ${icons[type] || icons.info} toast-icon"></i>
        <span class="toast-message">${escapeHtml(message)}</span>
        <button class="toast-close" aria-label="Close">&times;</button>
    `;

    toast.querySelector('.toast-close').addEventListener('click', () => removeToast(toast));
    container.appendChild(toast);

    if (duration > 0) {
        setTimeout(() => removeToast(toast), duration);
    }
}

function removeToast(toastEl) {
    if (!toastEl || !toastEl.parentNode) return;
    toastEl.classList.add('toast-fade-out');
    setTimeout(() => toastEl.remove(), 300);
}

/* -------------------- Loading Indicators -------------------- */

function showLoading() {
    if (document.getElementById('loadingOverlay')) return;
    const overlay = document.createElement('div');
    overlay.id = 'loadingOverlay';
    overlay.className = 'loading-overlay';
    overlay.innerHTML = '<div class="spinner"></div>';
    document.body.appendChild(overlay);
}

function hideLoading() {
    const overlay = document.getElementById('loadingOverlay');
    if (overlay) overlay.remove();
}

/**
 * Render an inline spinner inside a container element while loading data.
 */
function setContainerLoading(container, text = 'Loading data...') {
    if (!container) return;
    container.innerHTML = `
        <div class="loading-placeholder">
            <div class="spinner"></div>
            <p>${escapeHtml(text)}</p>
        </div>
    `;
}

/**
 * Render an empty state view inside a container.
 */
function setContainerEmpty(container, iconClass = 'bi-inbox', title = 'No data available', subtitle = '') {
    if (!container) return;
    container.innerHTML = `
        <div class="empty-state">
            <i class="bi ${iconClass}"></i>
            <h3>${escapeHtml(title)}</h3>
            ${subtitle ? `<p>${escapeHtml(subtitle)}</p>` : ''}
        </div>
    `;
}

/* -------------------- Shell & Navigation Initialization -------------------- */

function initShell() {
    if (!requireAuth()) return;

    const user = getUser();

    const greetingEl = document.getElementById('userGreeting');
    if (greetingEl && user) {
        greetingEl.innerHTML = `Hello, <strong>${escapeHtml(user.name)}</strong>`;
    }

    const currentPage = window.location.pathname.split('/').pop() || 'dashboard.html';
    document.querySelectorAll('.sidebar-nav .nav-link').forEach(link => {
        const href = link.getAttribute('href');
        if (href === currentPage) {
            link.classList.add('active');
        } else {
            link.classList.remove('active');
        }
    });

    const toggleBtn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebarOverlay');

    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener('click', () => {
            sidebar.classList.toggle('open');
            if (overlay) overlay.classList.toggle('active');
        });
    }
    if (overlay) {
        overlay.addEventListener('click', () => {
            sidebar.classList.remove('open');
            overlay.classList.remove('active');
        });
    }
}

/* -------------------- Modal Dialog Helpers -------------------- */

/**
 * Open a modal element by ID.
 */
function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.add('show', 'active');
    modal.style.display = 'flex';
    modal.style.opacity = '1';
    modal.style.pointerEvents = 'auto';
    document.body.style.overflow = 'hidden';
}

/**
 * Close a modal element by ID.
 */
function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (!modal) return;
    modal.classList.remove('show', 'active');
    modal.style.display = 'none';
    modal.style.opacity = '0';
    modal.style.pointerEvents = 'none';
    document.body.style.overflow = '';
}

/* -------------------- Utility Helpers -------------------- */

function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function formatDate(dateStr) {
    if (!dateStr) return '—';
    try {
        const d = new Date(dateStr + 'T00:00:00');
        return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
    } catch {
        return dateStr;
    }
}

/** Render 1-5 difficulty stars */
function renderDifficultyStars(difficulty) {
    const d = Math.max(1, Math.min(5, parseInt(difficulty) || 3));
    let stars = '';
    for (let i = 1; i <= 5; i++) {
        if (i <= d) {
            stars += '<i class="bi bi-star-fill text-warning" style="font-size: 0.85rem; margin-right: 2px;"></i>';
        } else {
            stars += '<i class="bi bi-star text-muted" style="font-size: 0.85rem; margin-right: 2px; opacity: 0.4;"></i>';
        }
    }
    return stars;
}

async function logout() {
    try {
        await apiRequest('/api/logout', 'POST');
    } catch (e) {
        // Continue even if network fails
    }
    clearUser();
    showToast('Logged out successfully', 'success', 2000);
    setTimeout(() => { window.location.href = 'login.html'; }, 400);
}

/* -------------------- Universal Global Search & Notifications -------------------- */

function initGlobalSearch() {
    // Inject global search modal if not present
    if (!document.getElementById('globalSearchModal')) {
        const modalHtml = `
        <div id="globalSearchModal" class="modal-backdrop" style="display:none; position:fixed; inset:0; z-index:9999; background:rgba(5,8,22,0.78); backdrop-filter:blur(8px); align-items:flex-start; justify-content:center; padding-top:10vh;">
            <div style="background:var(--bg-card, #111827); color:var(--text-primary, #F8FAFC); width:90%; max-width:620px; border-radius:18px; box-shadow:0 24px 48px rgba(0,0,0,0.65), 0 0 28px rgba(59,130,246,0.22); border:1px solid var(--border, #1E293B); overflow:hidden;">
                <div style="padding:16px 20px; border-bottom:1px solid var(--border, #1E293B); background:var(--bg-secondary, #0B1120); display:flex; align-items:center; gap:12px;">
                    <i class="bi bi-search" style="font-size:1.25rem; color:var(--primary-light, #60A5FA);"></i>
                    <input type="text" id="globalSearchInput" placeholder="Search subjects, topics, PYQs, flashcards, notes, groups... (Press Esc to close)" 
                        style="width:100%; border:none; outline:none; background:transparent; font-size:1.05rem; font-family:inherit; color:var(--text-primary, #F8FAFC);">
                    <kbd style="padding:2px 8px; font-size:0.75rem; border-radius:6px; background:var(--bg-card, #111827); color:var(--text-secondary, #94A3B8); border:1px solid var(--border, #1E293B);">ESC</kbd>
                </div>
                <div id="globalSearchResults" style="max-height:360px; overflow-y:auto; padding:12px 16px;">
                    <div style="text-align:center; padding:30px; color:var(--text-secondary, #94A3B8); font-size:0.9rem;">
                        <i class="bi bi-compass" style="font-size:1.8rem; display:block; margin-bottom:8px; opacity:0.7; color:var(--primary-light, #60A5FA);"></i>
                        Type at least 2 characters to search across your curriculum and study resources.
                    </div>
                </div>
            </div>
        </div>`;
        document.body.insertAdjacentHTML('beforeend', modalHtml);

        const modal = document.getElementById('globalSearchModal');
        const input = document.getElementById('globalSearchInput');
        const results = document.getElementById('globalSearchResults');

        modal.addEventListener('click', (e) => {
            if (e.target === modal) modal.style.display = 'none';
        });

        document.addEventListener('keydown', (e) => {
            if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
                e.preventDefault();
                modal.style.display = 'flex';
                input.focus();
            } else if (e.key === 'Escape' && modal.style.display === 'flex') {
                modal.style.display = 'none';
            }
        });

        let searchDebounce = null;
        input.addEventListener('input', () => {
            clearTimeout(searchDebounce);
            const q = input.value.trim();
            if (q.length < 2) {
                results.innerHTML = `<div style="text-align:center; padding:30px; color:var(--text-secondary, #94A3B8); font-size:0.9rem;">Type at least 2 characters to search.</div>`;
                return;
            }
            searchDebounce = setTimeout(async () => {
                results.innerHTML = `<div style="text-align:center; padding:20px; color:var(--primary-light, #60A5FA);"><i class="bi bi-arrow-repeat spin"></i> Searching...</div>`;
                try {
                    const res = await apiRequest(`/api/search?q=${encodeURIComponent(q)}`);
                    if (res.ok && res.data && res.data.data && res.data.data.results) {
                        const items = res.data.data.results;
                        if (items.length === 0) {
                            results.innerHTML = `<div style="text-align:center; padding:30px; color:var(--text-secondary, #94A3B8);">No results found for "${escapeHtml(q)}".</div>`;
                            return;
                        }
                        results.innerHTML = items.map(item => `
                            <a href="${item.link}" style="display:flex; align-items:center; justify-content:space-between; padding:10px 14px; border-radius:10px; margin-bottom:6px; text-decoration:none; color:var(--text-primary, #F8FAFC); background:var(--bg-secondary, #0B1120); border:1px solid var(--border, #1E293B); transition:all 0.15s;" onmouseover="this.style.borderColor='#3B82F6';this.style.background='rgba(37,99,235,0.16)'" onmouseout="this.style.borderColor='var(--border, #1E293B)';this.style.background='var(--bg-secondary, #0B1120)'">
                                <div>
                                    <div style="font-weight:600; font-size:0.95rem;">${escapeHtml(item.title)}</div>
                                    <div style="font-size:0.8rem; color:var(--text-secondary, #94A3B8);">${escapeHtml(item.subtitle || '')}</div>
                                </div>
                                <span style="font-size:0.75rem; font-weight:700; padding:3px 8px; border-radius:6px; background:rgba(37,99,235,0.2); color:#60A5FA; border:1px solid rgba(59,130,246,0.3);">${escapeHtml(item.category)}</span>
                            </a>
                        `).join('');
                    }
                } catch {
                    results.innerHTML = `<div style="text-align:center; padding:20px; color:#F87171;">Search failed.</div>`;
                }
            }, 250);
        });
    }
}

function openGlobalSearchModal() {
    const modal = document.getElementById('globalSearchModal');
    const input = document.getElementById('globalSearchInput');
    if (modal && input) {
        modal.style.display = 'flex';
        input.focus();
    }
}

async function loadNotificationCount() {
    const uid = getUserId();
    if (!uid) return;
    try {
        const res = await apiRequest(`/api/user-notifications/${uid}?unread_only=true`);
        if (res.ok && res.data) {
            const count = res.data.unread_count || 0;
            const badge = document.getElementById('notificationCountBadge');
            if (badge) {
                if (count > 0) {
                    badge.innerText = count > 9 ? '9+' : count;
                    badge.style.display = 'inline-flex';
                } else {
                    badge.style.display = 'none';
                }
            }
        }
    } catch {}
}

/* -------------------- Universal Theme Controller -------------------- */
function getStoredTheme() {
    if (!localStorage.getItem('examplanner_theme_v2')) {
        localStorage.setItem('examplanner_theme_v2', 'dark');
        localStorage.setItem('examplanner_theme', 'dark');
        return 'dark';
    }
    return localStorage.getItem('examplanner_theme') || 'dark';
}

function applyAppTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('examplanner_theme', theme);
    localStorage.setItem('examplanner_theme_v2', theme);

    // Update icons and labels on any page
    const icons = document.querySelectorAll('#themeIcon, .theme-icon');
    const labels = document.querySelectorAll('#themeLabel, .theme-label');

    icons.forEach(icon => {
        if (theme === 'dark') {
            icon.className = 'bi bi-moon-stars-fill';
        } else {
            icon.className = 'bi bi-sun-fill';
        }
    });

    labels.forEach(label => {
        label.textContent = theme === 'dark' ? 'Dark' : 'Light';
    });

    if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('themechange', { detail: { theme } }));
    }
}

function toggleAppTheme() {
    const cur = document.documentElement.getAttribute('data-theme') || getStoredTheme();
    const next = cur === 'dark' ? 'light' : 'dark';
    applyAppTheme(next);
}

// Immediate execution so page doesn't flash
if (typeof document !== 'undefined') {
    const initialTheme = getStoredTheme();
    document.documentElement.setAttribute('data-theme', initialTheme);
}

/* -------------------- Centralized API Client Export -------------------- */
const API = {
    get: async (endpoint) => {
        const res = await apiGet(endpoint);
        if (!res.ok) throw new Error(res.data?.message || res.data?.error || `HTTP ${res.status}`);
        return res.data;
    },
    post: async (endpoint, body) => {
        const res = await apiPost(endpoint, body);
        if (!res.ok) throw new Error(res.data?.message || res.data?.error || `HTTP ${res.status}`);
        return res.data;
    },
    put: async (endpoint, body) => {
        const res = await apiPut(endpoint, body);
        if (!res.ok) throw new Error(res.data?.message || res.data?.error || `HTTP ${res.status}`);
        return res.data;
    },
    delete: async (endpoint) => {
        const res = await apiDelete(endpoint);
        if (!res.ok) throw new Error(res.data?.message || res.data?.error || `HTTP ${res.status}`);
        return res.data;
    },
    upload: apiUpload,
    getCurrentUser: getUser,
    isAuthenticated: () => !!getUser(),
    getToken: () => localStorage.getItem('examplanner_token'),
    logout: logout,
    toggleTheme: toggleAppTheme,
    applyTheme: applyAppTheme,
    getTheme: getStoredTheme
};
window.API = API;

// Auto-initialize on DOM ready
if (typeof document !== 'undefined') {
    // Auto-load Luminous Precision MotionEngine on every page using api.js
    if (!window.MotionEngine && !document.querySelector('script[src*="motion.js"]')) {
        const motionScript = document.createElement('script');
        motionScript.src = 'js/motion.js';
        motionScript.defer = true;
        document.head.appendChild(motionScript);
    }

    document.addEventListener('DOMContentLoaded', () => {
        applyAppTheme(getStoredTheme());

        // Auto-wire all theme toggles on any page
        document.querySelectorAll('#themeToggle, .theme-toggle').forEach(btn => {
            if (!btn.dataset.themeBound) {
                btn.dataset.themeBound = 'true';
                btn.addEventListener('click', (e) => {
                    e.preventDefault();
                    toggleAppTheme();
                });
            }
        });

        initGlobalSearch();
        loadNotificationCount();
    });
}
