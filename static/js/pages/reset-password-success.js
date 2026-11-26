import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';

export function renderResetPasswordSuccessPage() {
  setPageTitle(t('auth.reset.success_title'));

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
            <div style="font-size:2.5rem;margin-bottom:1rem">✅</div>
            <h1 class="auth-card-title">${t('auth.reset.success_title')}</h1>
            <p style="color:var(--text-muted);font-size:.9375rem;line-height:1.6;margin-bottom:1.5rem">
              ${t('auth.reset.success_text')}
            </p>
            <a href="/login" class="btn btn-primary btn-lg w-full">${t('auth.reset.success_login')}</a>
          </div>
        </div>
      </main>
    </div>
  `;
}
