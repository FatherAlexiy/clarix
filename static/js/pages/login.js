import { api } from '../api.js';
import { auth } from '../auth.js';
import { router } from '../spa-router.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';

export function renderLoginPage() {
  setPageTitle(t('auth.login.title'));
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
            <h1 class="auth-card-title">${t('auth.login.title')}</h1>
            <p class="auth-card-subtitle">${t('auth.login.subtitle')}</p>

            <form id="login-form" class="auth-form" novalidate>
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
                >
              </div>

              <div class="form-group">
                <label class="form-label" for="password">${t('common.password_label')}</label>
                <input
                  id="password"
                  type="password"
                  class="form-input"
                  placeholder="${t('common.password_placeholder')}"
                  autocomplete="current-password"
                  required
                >
              </div>

              <button type="submit" class="btn btn-primary btn-lg w-full" id="submit-btn">
                ${t('auth.login.submit')}
              </button>

              <div style="text-align:center;margin-top:.75rem">
                <a href="/forgot-password" style="font-size:.875rem;color:var(--text-muted)">${t('auth.login.forgot')}</a>
              </div>
            </form>

            <div class="auth-footer">
              ${t('auth.login.no_account')} <a href="/register">${t('auth.login.to_register')}</a>
            </div>
          </div>
        </div>
      </main>
    </div>
  `;

  const form      = document.getElementById('login-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const email    = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;

    if (!email || !password) { showError(t('common.fill_all_fields')); return; }

    setLoading(true);
    errorEl.classList.add('hidden');

    try {
      await auth.login(email, password);
      router.navigate('/notes');
    } catch (err) {
      if (err.status === 403 && err.data?.code === 'email_unverified') {
        showError(t('auth.login.email_unverified'));
        _showResend(email);
      } else {
        showError(err.message || t('auth.login.failed'));
      }
      setLoading(false);
    }
  });

  function _showResend(email) {
    if (document.getElementById('resend-btn')) return;
    const wrap = document.createElement('div');
    wrap.style.cssText = 'text-align:center;margin-top:.75rem';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'resend-btn';
    btn.className = 'btn btn-secondary btn-sm';
    btn.textContent = t('auth.login.resend');
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        await api.resendVerification(email);
        showError(t('auth.login.resend_sent'));
      } catch {
        showError(t('auth.login.resend_failed'));
        btn.disabled = false;
      }
    });
    wrap.appendChild(btn);
    errorEl.insertAdjacentElement('afterend', wrap);
  }

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.textContent = on ? t('auth.login.submitting') : t('auth.login.submit');
  }
}
