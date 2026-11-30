import { api } from '../api.js';
import { auth } from '../auth.js';
import { renderShell, initShell, SETTINGS_TABS } from '../components/shell.js';
import { renderLoader } from '../components/loader.js';
import { toast } from '../components/toast.js';
import { icon } from '../components/icons.js';
import { t, setLocale, getLocale, setPageTitle } from '../i18n/index.js';
import { applyUiPreferences, escapeAttr } from '../utils.js';

let _activeTab = sessionStorage.getItem('clarix_settings_tab') || 'profile';
let _profileDraft = null;

export function renderSettingsPage() {
  setPageTitle(t('settings.title'));
  if (!SETTINGS_TABS.some(({ key }) => key === _activeTab)) _activeTab = 'profile';

  const prefs = { ...(auth.getUser()?.ui_preferences || {}) };

  document.getElementById('app').innerHTML = renderShell({
    activeSection: 'settings',
    settingsTab: _activeTab,
    mainHTML: `
      <div class="page-inner">
        <h2 class="settings-page-title">${t('settings.title')} — ${t(SETTINGS_TABS.find(({ key }) => key === _activeTab).i18n)}</h2>
        <div id="settings-content">${renderLoader()}</div>
      </div>
    `,
  });

  initShell(_activeTab);

  document.querySelectorAll('[data-settings-tab]').forEach(btn => {
    btn.addEventListener('click', () => {
      _activeTab = btn.dataset.settingsTab;
      sessionStorage.setItem('clarix_settings_tab', _activeTab);
      renderSettingsPage();
    });
  });

  _renderTab(_activeTab, prefs);
}

function _renderTab(tab, prefs) {
  const content = document.getElementById('settings-content');
  if (!content) return;

  if (tab === 'profile')   return _renderProfile(content);
  if (tab === 'appearance') return _renderAppearance(content, prefs);
  if (tab === 'language')  return _renderLanguage(content);
  if (tab === 'security')  return _renderSecurity(content);
  if (tab === 'limits')    return _renderLimits(content);
}

// ─── Профиль (email, имя, подтверждение email) ───────────────────────────────

function _renderProfile(content) {
  const user = auth.getUser();
  const draft = _profileDraft && _profileDraft.uid === user?.id ? _profileDraft : null;
  content.innerHTML = `
    <div class="card settings-card">
      <div class="settings-card-header">
        <span class="icon">${icon('user')}</span>
        <div>
          <div class="settings-card-title">${t('settings.profile')}</div>
          <div class="settings-card-subtitle">${t('settings.profile_subtitle')}</div>
        </div>
      </div>

      <form id="profile-form" class="auth-form" novalidate style="margin-top:1.25rem">
        <div id="profile-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>
        ${user?.pending_email ? '<div id="profile-pending" class="alert alert-info" role="status"></div>' : ''}

        <div class="form-group">
          <label class="form-label" for="profile-email">${t('common.email_label')}</label>
          <input
            id="profile-email"
            type="email"
            class="form-input"
            value="${escapeAttr(draft?.email ?? user?.email ?? '')}"
            autocomplete="email"
            required
          >
          ${user?.pending_email ? `<div class="form-hint">${t('settings.pending_email', { email: user.pending_email })}</div>` : ''}
        </div>

        <div class="form-group">
          <label class="form-label" for="profile-name">${t('settings.name_label')}</label>
          <input
            id="profile-name"
            type="text"
            class="form-input"
            value="${escapeAttr(draft?.username ?? user?.username ?? '')}"
            autocomplete="name"
          >
        </div>

        <div class="form-hint">${t('settings.email_change_hint')}</div>

        <div style="display:flex;gap:.75rem;justify-content:flex-end">
          <button type="submit" class="btn btn-primary" id="profile-submit">
            ${t('settings.submit')}
          </button>
        </div>
      </form>
    </div>
  `;

  const form        = document.getElementById('profile-form');
  const errorEl     = document.getElementById('profile-error');
  const pendingEl   = document.getElementById('profile-pending');
  const submitBtn   = document.getElementById('profile-submit');
  const emailInput  = document.getElementById('profile-email');
  const nameInput   = document.getElementById('profile-name');

  const rememberDraft = () => {
    if (!user) return;
    _profileDraft = { uid: user.id, email: emailInput.value, username: nameInput.value };
  };
  emailInput.addEventListener('input', rememberDraft);
  nameInput.addEventListener('input', rememberDraft);

  if (user?.pending_email) {
    pendingEl.textContent = t('settings.pending_email_sent', { email: user.pending_email });
    const cancelWrap = document.createElement('div');
    cancelWrap.style.cssText = 'text-align:center;margin-top:0.875rem';
    const cancelBtn = document.createElement('button');
    cancelBtn.type = 'button';
    cancelBtn.className = 'btn btn-secondary btn-sm';
    cancelBtn.id = 'cancel-pending-btn';
    cancelBtn.textContent = t('settings.pending_email_cancel');
    cancelBtn.addEventListener('click', async () => {
      cancelBtn.disabled = true;
      try {
        await api.cancelPendingEmail();
        auth.updateUser({ pending_email: null });
        _profileDraft = null;
        toast.success(t('settings.pending_email_cancelled'));
        renderSettingsPage();
      } catch (err) {
        toast.error(err.message || t('settings.profile_failed'));
        cancelBtn.disabled = false;
      }
    });
    cancelWrap.appendChild(cancelBtn);
    pendingEl.insertAdjacentElement('afterend', cancelWrap);
  }

  form.addEventListener('submit', async e => {
    e.preventDefault();
    errorEl.classList.add('hidden');

    const email    = document.getElementById('profile-email').value.trim();
    const username = document.getElementById('profile-name').value.trim();
    if (!email) { showProfileError(t('common.fill_all_fields')); return; }

    submitBtn.disabled = true;
    submitBtn.textContent = t('settings.submitting');
    try {
      const updated = await api.updateProfile({ email, username });
      _profileDraft = null;
      auth.updateUser(updated);
      if (updated.pending_email) {
        toast.info(t('settings.email_confirm_sent', { email: updated.pending_email }));
        renderSettingsPage();
      } else {
        toast.success(t('settings.profile_saved'));
      }
    } catch (err) {
      const pick = v => (Array.isArray(v) ? v[0] : v);
      showProfileError(pick(err.data?.email) || err.message || t('settings.profile_failed'));
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = t('settings.submit');
    }
  });

  function showProfileError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }
}

// ─── Внешний вид (тема) ──────────────────────────────────────────────────────

function _renderAppearance(content, prefs) {
  content.innerHTML = `
    <div class="card settings-card" style="display:flex;flex-direction:column;gap:1.25rem">
      <div class="settings-pref-row">
        <div>
          <div class="settings-pref-label">${t('settings.theme')}</div>
          <div class="settings-pref-hint">${t('settings.theme_hint')}</div>
        </div>
        <select id="theme-select" class="form-select" aria-label="${t('settings.theme')}">
          <option value="dark">${t('settings.theme_dark')}</option>
          <option value="light">${t('settings.theme_light')}</option>
        </select>
      </div>
    </div>
  `;

  const themeSelect = document.getElementById('theme-select');
  themeSelect.value = prefs.theme === 'light' ? 'light' : 'dark';

  const savePrefs = async next => {
    const merged = { ...prefs, ...next };
    Object.assign(prefs, next);
    applyUiPreferences(merged);
    try {
      const updated = await api.updateUiPreferences(merged);
      auth.updateUser({ ui_preferences: updated.ui_preferences ?? merged });
    } catch {
      toast.error(t('settings.prefs_failed'));
    }
  };

  themeSelect.addEventListener('change', () => savePrefs({ theme: themeSelect.value }));
}

// ─── Язык ─────────────────────────────────────────────────────────────────────

function _renderLanguage(content) {
  content.innerHTML = `
    <div class="card settings-card">
      <div class="settings-pref-row" style="justify-content:space-between">
        <div>
          <div class="settings-pref-label">${t('settings.language')}</div>
          <div class="settings-pref-hint">${t('settings.language_hint')}</div>
        </div>
        <select id="lang-select" class="form-select" aria-label="${t('settings.language')}">
          <option value="ru">Русский</option>
          <option value="en">English</option>
        </select>
      </div>
    </div>
  `;

  const langSelect = document.getElementById('lang-select');
  langSelect.value = getLocale();
  langSelect.addEventListener('change', () => {
    if (langSelect.value !== getLocale()) setLocale(langSelect.value);
  });
}

// ─── Безопасность (смена пароля) ──────────────────────────────────────────────

function _renderSecurity(content) {
  content.innerHTML = `
    <div class="card settings-card">
      <div class="settings-card-header">
        <span class="icon">${icon('settings')}</span>
        <div>
          <div class="settings-card-title">${t('settings.change_password')}</div>
          <div class="settings-card-subtitle">${t('settings.change_password_subtitle')}</div>
        </div>
      </div>

      <form id="change-password-form" class="auth-form" novalidate style="margin-top:1.25rem">
        <div id="form-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>

        <div class="form-group">
          <label class="form-label" for="current-password">${t('settings.current_password')}</label>
          <input
            id="current-password"
            type="password"
            class="form-input"
            placeholder="${t('settings.current_password_placeholder')}"
            autocomplete="current-password"
            required
          >
        </div>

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
          >
        </div>

        <div class="form-group">
          <label class="form-label" for="confirm-password">${t('settings.confirm_new_password')}</label>
          <input
            id="confirm-password"
            type="password"
            class="form-input"
            placeholder="${t('settings.confirm_new_password_placeholder')}"
            autocomplete="new-password"
            required
          >
        </div>

        <div style="display:flex;gap:.75rem;justify-content:flex-end">
          <button type="submit" class="btn btn-primary" id="submit-btn">
            ${t('settings.submit')}
          </button>
        </div>
      </form>
    </div>
  `;

  const form      = document.getElementById('change-password-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();
    errorEl.classList.add('hidden');

    const current = document.getElementById('current-password').value;
    const newPass = document.getElementById('new-password').value;
    const confirm = document.getElementById('confirm-password').value;

    if (!current || !newPass || !confirm) {
      showError(t('common.fill_all_fields'));
      return;
    }
    if (newPass.length < 8) {
      showError(t('settings.password_too_short'));
      return;
    }
    if (newPass !== confirm) {
      showError(t('settings.mismatch'));
      return;
    }

    setLoading(true);

    try {
      await api.changePassword(current, newPass, confirm);
      form.reset();
      toast.success(t('settings.password_changed'));
    } catch (err) {
      const data = err.data;
      const pick = v => (Array.isArray(v) ? v[0] : v);
      if (data?.current_password) {
        showError(pick(data.current_password));
      } else if (data?.new_password) {
        showError(pick(data.new_password));
      } else {
        showError(err.message || t('settings.failed'));
      }
    } finally {
      setLoading(false);
    }
  });

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.textContent = on ? t('settings.submitting') : t('settings.submit');
  }
}

// ─── Лимиты (использование и доступные ресурсы) ──────────────────────────────

let _limitsTimer = null;

function _periodLabel(windowSeconds) {
  if (windowSeconds >= 2_592_000) return t('settings.limits_period_month');
  if (windowSeconds >= 604_800)   return t('settings.limits_period_week');
  if (windowSeconds >= 86_400)    return t('settings.limits_period_day');
  if (windowSeconds >= 3_600)     return t('settings.limits_period_hour');
  if (windowSeconds >= 60)        return t('settings.limits_period_minute');
  return t('settings.limits_period_seconds', { n: windowSeconds });
}

function _limitRow(label, detail) {
  if (!detail || !detail.limit) return '';
  const used = Math.min(detail.used ?? 0, detail.limit);
  const pct = Math.min(100, Math.round((used / detail.limit) * 100));
  const cls = pct >= 100 ? 'danger' : pct >= 80 ? 'warning' : '';
  return `
    <div class="limit-row">
      <div class="limit-row-head">
        <div class="settings-pref-label">${label}</div>
        <div class="limit-num">${used} / ${detail.limit} · ${pct}%</div>
      </div>
      <div class="limit-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${detail.limit}" aria-valuenow="${used}">
        <div class="limit-progress-fill ${cls}" style="width:${pct}%"></div>
      </div>
      <div class="limit-period">${_periodLabel(detail.window)}</div>
    </div>
  `;
}

async function _renderLimits(content) {
  clearInterval(_limitsTimer);
  content.innerHTML = renderLoader();

  const load = async showLoader => {
    if (showLoader) content.innerHTML = renderLoader();
    let usage;
    try {
      usage = await api.getUsage();
    } catch {
      content.innerHTML = `<div class="alert alert-error">${t('settings.limits_failed')}</div>`;
      return;
    }

    const row = (label, value) => `
      <div class="settings-pref-row">
        <div class="settings-pref-label">${label}</div>
        <div class="settings-pref-value">${value}</div>
      </div>
    `;

    const rates = usage.limits_detail || {};
    const createBar = _limitRow(t('settings.limits_note_create'), rates.note_create);
    const searchBar = _limitRow(t('settings.limits_note_search'), rates.note_search);

    content.innerHTML = `
      <div class="card settings-card" style="display:flex;flex-direction:column;gap:1.25rem">
        <div class="settings-card-header">
          <span class="icon">${icon('file')}</span>
          <div>
            <div class="settings-card-title">${t('settings.limits_usage')}</div>
            <div class="settings-card-subtitle">${t('settings.limits_usage_subtitle')}</div>
          </div>
        </div>

        ${row(t('settings.limits_notes_total'), usage.notes.total)}
        ${row(t('settings.limits_notes_archived'), usage.notes.archived)}
        ${row(t('settings.limits_notes_public'), usage.notes.public)}
        ${row(t('settings.limits_sessions'), `${usage.sessions.active} / ${usage.sessions.max}`)}
      </div>

      <div class="card settings-card" style="display:flex;flex-direction:column;gap:1.25rem;margin-top:1.25rem">
        <div class="settings-card-header">
          <span class="icon">${icon('sparkles')}</span>
          <div>
            <div class="settings-card-title">${t('settings.limits_rates')}</div>
            <div class="settings-card-subtitle">${t('settings.limits_rates_subtitle')}</div>
          </div>
        </div>

        ${createBar || row(t('settings.limits_note_create'), usage.limits.note_create || '—')}
        ${searchBar || row(t('settings.limits_note_search'), usage.limits.note_search || '—')}
      </div>
    `;
  };

  await load(true);

  _limitsTimer = setInterval(() => {
    if (!document.getElementById('settings-content')?.isConnected) {
      clearInterval(_limitsTimer);
      return;
    }
    load(false);
  }, 15_000);
}
