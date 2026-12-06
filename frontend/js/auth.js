/* ============================================================
   auth.js — Login, Registration & Logout handlers
   Uses: POST /api/login   { email, password }
         POST /api/register { name, email, password }
   ============================================================ */

document.addEventListener('DOMContentLoaded', () => {
    const user = getUser();
    const token = localStorage.getItem('examplanner_token');

    const loginForm = document.getElementById('loginForm');
    const registerForm = document.getElementById('registerForm');

    const urlParams = new URLSearchParams(window.location.search);
    const forceRelogin = urlParams.has('expired') || urlParams.has('logout') || urlParams.has('force');

    if (forceRelogin) {
        clearUser();
        if (urlParams.has('expired')) {
            showToast('Your previous session expired. Please sign in again.', 'info');
        }
    } else {
        const hasValidSession = user && token && token !== 'null' && token !== 'undefined' && token.trim() !== '';

        // On login page: redirect only if a valid user and token exist
        if (loginForm && hasValidSession) {
            window.location.href = 'dashboard.html';
            return;
        }

        // On register page: redirect only if a valid user and token exist
        if (registerForm && hasValidSession) {
            window.location.href = 'dashboard.html';
            return;
        }
    }

    /* -------------------- Login -------------------- */
    if (loginForm) {
        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            clearFormErrors(loginForm);

            const email    = loginForm.email.value.trim();
            const password = loginForm.password.value;

            // Client-side validation
            let valid = true;

            if (!email) {
                setFieldError(loginForm.email, 'Email is required');
                valid = false;
            } else if (!isValidEmail(email)) {
                setFieldError(loginForm.email, 'Enter a valid email address');
                valid = false;
            }

            if (!password) {
                setFieldError(loginForm.password, 'Password is required');
                valid = false;
            }

            if (!valid) return;

            // Disable button while loading
            const submitBtn = loginForm.querySelector('button[type="submit"]');
            setButtonLoading(submitBtn, true);

            // Call backend
            const result = await apiRequest('/api/login', 'POST', { email, password });

            setButtonLoading(submitBtn, false);

            if (result.ok && result.data.user) {
                // Save user to localStorage (id, name, email only — never the password)
                saveUser(result.data.user, result.data.token);
                showToast('Login successful! Redirecting…', 'success');
                setTimeout(() => { window.location.href = 'dashboard.html'; }, 800);
            } else {
                const msg = result.data.message || 'Login failed. Please try again.';
                showToast(msg, 'error');
            }
        });
    }

    /* -------------------- Registration -------------------- */
    if (registerForm) {
        registerForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            clearFormErrors(registerForm);

            const name            = registerForm.name.value.trim();
            const email           = registerForm.email.value.trim();
            const password        = registerForm.password.value;
            const confirmPassword = registerForm.confirmPassword.value;

            // Client-side validation
            let valid = true;

            if (!name || name.length < 2) {
                setFieldError(registerForm.name, 'Name must be at least 2 characters');
                valid = false;
            }

            if (!email) {
                setFieldError(registerForm.email, 'Email is required');
                valid = false;
            } else if (!isValidEmail(email)) {
                setFieldError(registerForm.email, 'Enter a valid email address');
                valid = false;
            }

            if (!password) {
                setFieldError(registerForm.password, 'Password is required');
                valid = false;
            } else if (password.length < 6) {
                setFieldError(registerForm.password, 'Password must be at least 6 characters');
                valid = false;
            }

            if (password !== confirmPassword) {
                setFieldError(registerForm.confirmPassword, 'Passwords do not match');
                valid = false;
            }

            if (!valid) return;

            // Disable button while loading
            const submitBtn = registerForm.querySelector('button[type="submit"]');
            setButtonLoading(submitBtn, true);

            // Call backend (sends name, email, password — no confirmPassword)
            const result = await apiRequest('/api/register', 'POST', { name, email, password });

            setButtonLoading(submitBtn, false);

            if (result.ok) {
                showToast('Account created successfully! Please log in.', 'success');
                setTimeout(() => { window.location.href = 'login.html'; }, 1200);
            } else {
                const msg = result.data.message || 'Registration failed. Please try again.';
                showToast(msg, 'error');
            }
        });
    }
});

/* -------------------- Validation Helpers -------------------- */

function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

/**
 * Display an inline error below a form field.
 */
function setFieldError(inputEl, message) {
    inputEl.classList.add('is-invalid');
    // Create or update error element
    let errorEl = inputEl.parentNode.querySelector('.form-error');
    if (!errorEl) {
        errorEl = document.createElement('div');
        errorEl.className = 'form-error';
        inputEl.parentNode.appendChild(errorEl);
    }
    errorEl.textContent = message;
}

/**
 * Clear all inline errors in a form.
 */
function clearFormErrors(formEl) {
    formEl.querySelectorAll('.is-invalid').forEach(el => el.classList.remove('is-invalid'));
    formEl.querySelectorAll('.form-error').forEach(el => el.remove());
}

/**
 * Toggle submit button loading state.
 */
function setButtonLoading(btn, isLoading) {
    if (!btn) return;
    if (isLoading) {
        btn.disabled = true;
        btn.dataset.originalText = btn.innerHTML;
        btn.innerHTML = '<span class="spinner spinner-sm"></span> Please wait…';
    } else {
        btn.disabled = false;
        btn.innerHTML = btn.dataset.originalText || 'Submit';
    }
}

/* -------------------- Password Visibility Toggle -------------------- */

/**
 * Bind toggle buttons with class .toggle-password.
 * Each button should have a data-target attribute referencing the input's id.
 */
document.addEventListener('click', (e) => {
    const toggleBtn = e.target.closest('.toggle-password');
    if (!toggleBtn) return;

    const targetId = toggleBtn.dataset.target;
    const input = document.getElementById(targetId);
    if (!input) return;

    if (input.type === 'password') {
        input.type = 'text';
        toggleBtn.innerHTML = '<i class="bi bi-eye-slash"></i>';
    } else {
        input.type = 'password';
        toggleBtn.innerHTML = '<i class="bi bi-eye"></i>';
    }
});
