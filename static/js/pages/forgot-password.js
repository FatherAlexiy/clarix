import { api } from '../api.js';
import { icon } from '../components/icons.js';
import { t } from '../i18n/index.js';

export function renderForgotPasswordPage() {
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
          <div class="auth-card-body">
            <h1 class="auth-card-title">${t('auth.forgot.title')}</h1>
            <p class="auth-card-subtitle">${t('auth.forgot.subtitle')}</p>

            <form id="forgot-form" class="auth-form" novalidate>
              <div id="form-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>

              <div class="form-group">
                <label class="form-label" for="email">${t('common.email_label')}</label>
                <input
                  id="email"
                  type="email"
                  class="form-input"
                  placeholder="${t('common.email_placeholder')}"
                  autocomplete="email"
                  required
                  autofocus
                >
              </div>

              <button type="submit" class="btn btn-primary btn-lg w-full" id="submit-btn">
                ${t('auth.forgot.submit')}
              </button>
            </form>

            <div class="auth-footer">
              ${t('auth.forgot.remember')} <a href="/login">${t('auth.forgot.to_login')}</a>
            </div>
          </div>
        </div>
      </main>
    </div>
  `;

  const form      = document.getElementById('forgot-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const email = document.getElementById('email').value.trim().toLowerCase();
    if (!email) { showError(t('auth.forgot.email_required')); return; }

    setLoading(true);
    errorEl.classList.add('hidden');

    try {
      await api.requestPasswordReset(email);
      _showSuccess();
    } catch {
      showError(t('auth.forgot.failed'));
      setLoading(false);
    }
  });

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.textContent = on ? t('auth.forgot.submitting') : t('auth.forgot.submit');
  }
}

function _showSuccess() {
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
          <div class="auth-card-body" style="text-align:center">
            <div style="font-size:2.5rem;margin-bottom:1rem" aria-hidden="true">📬</div>
            <h1 class="auth-card-title">${t('auth.forgot.sent_title')}</h1>
            <p style="color:var(--text-muted);font-size:.9375rem;line-height:1.6;margin-bottom:1.5rem">
              ${t('auth.forgot.sent_text')}
            </p>
            <a href="/login" class="btn btn-primary btn-lg w-full">${t('auth.forgot.back_to_login')}</a>
          </div>
        </div>
      </main>
    </div>
  `;
}
