import { router } from './spa-router.js';
import { auth } from './auth.js';
import { t } from './i18n/index.js';
import { wsGlobal } from './ws-global.js';
import { applyUiPreferences } from './utils.js';
import { renderLoginPage } from './pages/login.js';
import { renderRegisterPage } from './pages/register.js';
import { renderNotesPage } from './pages/notes.js';
import { renderNoteViewPage } from './pages/note-view.js';
import { renderNoteCreatePage } from './pages/note-create.js';
import { renderNoteEditPage } from './pages/note-edit.js';
import { renderPublicNotePage } from './pages/public-note.js';
import { renderArchivePage } from './pages/archive.js';
import { renderSettingsPage } from './pages/settings.js';
import { renderConfirmEmailPage } from './pages/confirm-email.js';
import { renderVerifyEmailPage } from './pages/verify-email.js';
import { renderForgotPasswordPage } from './pages/forgot-password.js';
import { renderResetPasswordPage } from './pages/reset-password.js';
import { renderResetPasswordSuccessPage } from './pages/reset-password-success.js';

document.getElementById('app').innerHTML = `
  <div style="display:flex;align-items:center;justify-content:center;min-height:100vh;gap:.75rem;color:var(--text-muted);font-size:.875rem">
    <div class="spinner"></div>
    ${t('common.loading')}
  </div>
`;

async function boot() {
  await auth.init();
  applyUiPreferences(auth.getUser()?.ui_preferences);

  if (auth.isAuthenticated()) wsGlobal.connect();

  router
    .add('/login', () => {
      auth.isAuthenticated() ? router.navigate('/notes') : renderLoginPage();
    })
    .add('/register', () => {
      auth.isAuthenticated() ? router.navigate('/notes') : renderRegisterPage();
    })
    .add('/forgot-password', renderForgotPasswordPage)
    .add('/reset-password/success', renderResetPasswordSuccessPage)
    .add('/reset-password', renderResetPasswordPage)
    .add('/confirm-email', renderConfirmEmailPage)
    .add('/verify-email', renderVerifyEmailPage)
    .add('/settings', renderSettingsPage, { requiresAuth: true })
    .add('/notes', renderNotesPage, { requiresAuth: true })
    .add('/archive', renderArchivePage, { requiresAuth: true })
    .add('/notes/create', renderNoteCreatePage, { requiresAuth: true })
    .add('/notes/:id/edit', renderNoteEditPage, { requiresAuth: true })
    .add('/notes/:id', renderNoteViewPage, { requiresAuth: true })
    .add('/public/:token', renderPublicNotePage)
    .notFound(() => {
      router.navigate(auth.isAuthenticated() ? '/notes' : '/login');
    });

  auth.subscribe(user => {
    if (user) {
      wsGlobal.connect();
    } else {
      wsGlobal.disconnect();
      if (!location.pathname.startsWith('/public')) {
        router.navigate('/login');
      }
    }
  });

  window.addEventListener('clarix:session-expired', () => auth.logout());

  window.addEventListener('clarix:locale-changed', () => {
    const saved = _snapshotFormState();
    router.reload();
    _restoreFormState(saved);
  });

  router.start();
}

boot().catch(err => {
  console.error('Boot error:', err);
  document.getElementById('app').innerHTML = `
    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh;gap:1rem;padding:2rem;text-align:center">
      <p style="color:var(--error)">${t('app.boot_failed')}</p>
      <p style="color:var(--text-muted);font-size:.875rem">${t('app.boot_hint')} <code>localhost:8000</code></p>
      <button onclick="location.reload()" style="margin-top:.5rem" class="btn btn-secondary">${t('app.reload')}</button>
    </div>
  `;
});

// ─── Сохранение/восстановление значений форм при перерисовке (смена языка) ────

function _snapshotFormState() {
  const saved = {};
  document.querySelectorAll('#app input, #app textarea, #app select').forEach(el => {
    if (!el.id || el.type === 'checkbox' || el.type === 'radio') return;
    saved[el.id] = el.value;
  });
  return saved;
}

function _restoreFormState(saved) {
  if (!saved) return;
  Object.entries(saved).forEach(([id, value]) => {
    const el = document.getElementById(id);
    if (el && el.value !== value) el.value = value;
  });
}
