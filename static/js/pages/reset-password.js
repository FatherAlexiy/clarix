import { api } from '../api.js';
import { router } from '../spa-router.js';
import { icon } from '../components/icons.js';
import { t } from '../i18n/index.js';

export function renderResetPasswordPage() {
  const params = new URLSearchParams(location.search);
  const uid    = params.get('uid')   || '';
  const token  = params.get('token') || '';

  document.getElementById('app').innerHTML = `
    <div class="auth-shell">
      <header class="auth-header">
        <a href="/login" class="logo">
          ${icon('logo')}
          Clarix
        </a>
      </header>

      <main class="auth-main">
        <div class="auth-card card">
          <div class="auth-card-body" id="reset-body">
            <div style="display:flex;align-items:center;justify-content:center;padding:2rem 0;gap:.75rem;color:var(--text-muted);font-size:.875rem">
              <div class="spinner"></div>
              ${t('auth.reset.checking')}
            </div>
          </div>
        </div>
      </main>
    </div>
  `;

  if (!uid || !token) {
    _showInvalid();
    return;
  }

  api.validateResetToken(uid, token)
    .then(data => {
      if (data?.valid) {
        _showForm(uid, token);
      } else {
        _showInvalid();
      }
    })
    .catch(() => _showInvalid());
}

function _showInvalid() {
  const body = document.getElementById('reset-body');
  if (!body) return;
  body.innerHTML = `
    <div style="text-align:center">
      <div style="font-size:2.5rem;margin-bottom:1rem" aria-hidden="true">🔗</div>
      <h1 class="auth-card-title">${t('auth.reset.invalid_title')}</h1>
      <p style="color:var(--text-muted);font-size:.9375rem;line-height:1.6;margin-bottom:1.5rem">
        ${t('auth.reset.invalid_text')}
      </p>
      <a href="/forgot-password" class="btn btn-primary btn-lg w-full">${t('auth.reset.request_new')}</a>
      <div class="auth-footer" style="margin-top:1rem">
        <a href="/login">${t('auth.reset.back_to_login')}</a>
      </div>
    </div>
  `;
}

function _showForm(uid, token) {
  const body = document.getElementById('reset-body');
  if (!body) return;
  body.innerHTML = `
    <h1 class="auth-card-title">${t('auth.reset.title')}</h1>
    <p class="auth-card-subtitle">${t('auth.reset.subtitle')}</p>

    <form id="reset-form" class="auth-form" novalidate>
      <div id="form-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>

      <div class="form-group">
        <label class="form-label" for="new-password">${t('settings.new_password')}</label>
        <input
          id="new-password"
          type="password"
          class="form-input"
          placeholder="${t('common.password_min_placeholder')}"
          autocomplete="new-password"
          required
          minlength="8"
          autofocus
        >
      </div>

      <div class="form-group">
        <label class="form-label" for="confirm-password">${t('auth.reset.confirm_label')}</label>
        <input
          id="confirm-password"
          type="password"
          class="form-input"
          placeholder="${t('auth.reset.confirm_placeholder')}"
          autocomplete="new-password"
          required
        >
      </div>

      <button type="submit" class="btn btn-primary btn-lg w-full" id="submit-btn">
        ${t('auth.reset.submit')}
      </button>
    </form>
  `;

  const form      = document.getElementById('reset-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const newPass     = document.getElementById('new-password').value;
    const confirmPass = document.getElementById('confirm-password').value;

    if (newPass.length < 8) { showError(t('auth.reset.password_too_short')); return; }
    if (newPass !== confirmPass) { showError(t('auth.reset.mismatch')); return; }

    submitBtn.disabled = true;
    submitBtn.textContent = t('auth.reset.saving');
    errorEl.classList.add('hidden');

    try {
      await api.confirmPasswordReset(uid, token, newPass, confirmPass);
      router.navigate('/reset-password/success');
    } catch (err) {
      showError(err.message || t('auth.reset.failed'));
      submitBtn.disabled = false;
      submitBtn.textContent = t('auth.reset.submit');
    }
  });

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }
}
