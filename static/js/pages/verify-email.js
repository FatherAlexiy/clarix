import { api } from '../api.js';
import { icon } from '../components/icons.js';
import { toast } from '../components/toast.js';
import { t, setPageTitle } from '../i18n/index.js';

export function renderVerifyEmailPage() {
  setPageTitle(t('auth.verify.done_title'));

  const params    = new URLSearchParams(location.search);
  const uid       = params.get('uid') || '';
  const token     = params.get('token') || '';
  const container = document.getElementById('app');

  if (!uid || !token) {
    container.innerHTML = _resultCard(
      'x',
      t('auth.verify.invalid_title'),
      t('auth.verify.invalid_text'),
      `<a href="/login" class="btn btn-primary">${t('auth.verify.back_to_login')}</a>`
    );
    return;
  }

  container.innerHTML = `
    <div class="auth-shell">
      <main class="auth-main">
        <div class="auth-card card">
          <div class="auth-card-body" style="text-align:center">
            <div class="spinner" style="margin:0 auto"></div>
            <p class="mt-3" style="color:var(--text-secondary)">${t('auth.verify.checking')}</p>
          </div>
        </div>
      </main>
    </div>
  `;

  _verify(uid, token);
}

async function _verify(uid, token) {
  try {
    await api.verifyEmail(uid, token);
    toast.success(t('auth.verify.done_title'));
    document.getElementById('app').innerHTML = _resultCard(
      'check',
      t('auth.verify.done_title'),
      t('auth.verify.done_text'),
      `<a href="/login" class="btn btn-primary">${t('auth.verify.back_to_login')}</a>`
    );
  } catch (err) {
    document.getElementById('app').innerHTML = _resultCard(
      'x',
      t('auth.verify.invalid_title'),
      err.message || t('auth.verify.invalid_text'),
      `<a href="/login" class="btn btn-primary">${t('auth.verify.back_to_login')}</a>`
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
