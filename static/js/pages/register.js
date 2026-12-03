import { auth } from '../auth.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';

export function renderRegisterPage() {
  setPageTitle(t('auth.register.title'));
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
            <h1 class="auth-card-title">${t('auth.register.title')}</h1>
            <p class="auth-card-subtitle">${t('auth.register.subtitle')}</p>

            <form id="reg-form" class="auth-form" novalidate>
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
                  placeholder="${t('common.password_min_placeholder')}"
                  autocomplete="new-password"
                  required
                  minlength="8"
                >
              </div>

              <div class="form-group">
                <label class="form-label" for="confirm">${t('auth.register.confirm_label')}</label>
                <input
                  id="confirm"
                  type="password"
                  class="form-input"
                  placeholder="${t('auth.register.confirm_placeholder')}"
                  autocomplete="new-password"
                  required
                >
              </div>

              <button type="submit" class="btn btn-primary btn-lg w-full" id="submit-btn">
                ${t('auth.register.submit')}
              </button>
            </form>

            <div class="auth-footer">
              ${t('auth.register.has_account')} <a href="/login">${t('auth.register.to_login')}</a>
            </div>
          </div>
        </div>
      </main>
    </div>
  `;

  const form      = document.getElementById('reg-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const email    = document.getElementById('email').value.trim().toLowerCase();
    const password = document.getElementById('password').value;
    const confirm  = document.getElementById('confirm').value;

    if (!email || !password || !confirm) { showError(t('common.fill_all_fields')); return; }
    if (password.length < 8)             { showError(t('auth.register.password_too_short')); return; }
    if (password !== confirm)            { showError(t('auth.register.mismatch')); return; }

    setLoading(true);
    errorEl.classList.add('hidden');

    try {
      await auth.register(email, password);
      _renderSuccess(email);
    } catch (err) {
      showError(err.message || t('auth.register.failed'));
      setLoading(false);
    }
  });

  function _renderSuccess(email) {
    document.getElementById('app').innerHTML = `
      <div class="auth-shell">
        <main class="auth-main">
          <div class="auth-card card">
            <div class="auth-card-body" style="text-align:center">
              <h1 class="auth-card-title">${t('auth.register.success_title')}</h1>
              <p class="auth-card-subtitle">${t('auth.register.success_text', { email })}</p>
              <div style="margin-top:1.25rem">
                <a href="/login" class="btn btn-primary">${t('auth.register.to_login')}</a>
              </div>
            </div>
          </div>
        </main>
      </div>
    `;
  }

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.textContent = on ? t('auth.register.submitting') : t('auth.register.submit');
  }
}
