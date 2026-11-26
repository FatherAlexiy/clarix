import { api } from '../api.js';
import { icon } from '../components/icons.js';
import { toast } from '../components/toast.js';
import { t, setPageTitle } from '../i18n/index.js';

export function renderConfirmEmailPage() {
  setPageTitle(t('settings.email_confirm_title'));

  const params  = new URLSearchParams(location.search);
  const uid     = params.get('uid') || '';
  const token   = params.get('token') || '';

  const container = document.getElementById('app');

  if (!uid || !token) {
    container.innerHTML = _resultCard(
      'x',
      t('settings.email_confirm_failed_title'),
      t('settings.email_confirm_invalid_link'),
      `<a href="/settings" class="btn btn-primary">${t('settings.back_to_settings')}</a>`
    );
    return;
  }

  container.innerHTML = `
    <div class="auth-shell">
      <main class="auth-main">
        <div class="auth-card card">
          <div class="auth-card-body" style="text-align:center">
            <div class="spinner" style="margin:0 auto"></div>
            <p class="mt-3" style="color:var(--text-secondary)">${t('settings.email_confirm_checking')}</p>
          </div>
        </div>
      </main>
    </div>
  `;

  _confirm(uid, token);
}

async function _confirm(uid, token) {
  try {
    const res = await api.confirmEmail(uid, token);
    toast.success(t('settings.email_confirm_done'));
    document.getElementById('app').innerHTML = _resultCard(
      'check',
      t('settings.email_confirm_done_title'),
      t('settings.email_confirm_done_text', { email: res.email }),
      `<a href="/settings" class="btn btn-primary">${t('settings.back_to_settings')}</a>`
    );
  } catch (err) {
    document.getElementById('app').innerHTML = _resultCard(
      'x',
      t('settings.email_confirm_failed_title'),
      err.message || t('settings.email_confirm_invalid_link'),
      `<a href="/settings" class="btn btn-primary">${t('settings.back_to_settings')}</a>`
    );
  }
}

function _resultCard(iconName, title, text, actions) {
  return `
    <div class="auth-shell">
      <main class="auth-main">
        <div class="auth-card card">
          <div class="auth-card-body" style="text-align:center">
            <span class="confirm-icon ${iconName === 'check' ? 'confirm-icon--ok' : 'confirm-icon--err'}">
              ${icon(iconName, 'icon-xl')}
            </span>
            <h1 class="auth-card-title">${title}</h1>
            <p class="auth-card-subtitle">${text}</p>
            <div style="margin-top:1.25rem">${actions}</div>
          </div>
        </div>
      </main>
    </div>
  `;
}
