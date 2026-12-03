import { API_BASE } from './config.js';
import { t } from './i18n/index.js';

// ─── Error class ──────────────────────────────────────────────────────────────

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

// ─── 429 (Too Many Requests) ─────────────────────────────────────────────────

function _formatRetryAfter(seconds) {
  const s = Number(seconds);
  if (!Number.isFinite(s) || s <= 0) return '';
  if (s < 60) return t('api.retry_in_seconds', { n: Math.round(s) });
  return t('api.retry_in_minutes', { n: Math.ceil(s / 60) });
}

function _extractRateLimitError(data) {
  const base = (data && typeof data === 'object' && data.message)
    ? String(data.message)
    : t('api.rate_limited');
  const retry = _formatRetryAfter(data?.retry_after);
  return retry ? `${base} ${retry}` : base;
}

function _csrfToken() {
  const m = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
  return m ? decodeURIComponent(m[1]) : '';
}

// ─── API client ───────────────────────────────────────────────────────────────

const NETWORK_RETRIES = 2;   // повторные попытки при сетевом сбое (только GET)
const NETWORK_RETRY_MS = 500; // база backoff: 500ms, 1000ms

class ApiClient {
  constructor() {
    this._refreshPromise = null;
  }

  hasSession()    { return !!localStorage.getItem('clarix_session'); }
  _markSession()  { localStorage.setItem('clarix_session', '1'); }
  clearTokens()   { localStorage.removeItem('clarix_session'); }

  async _doRefresh() {
    const res = await fetch(`${API_BASE}/api/auth/refresh/`, {
      method: 'POST',
      credentials: 'include',
    });

    if (!res.ok) {
      this.clearTokens();
      window.dispatchEvent(new CustomEvent('clarix:session-expired'));
      throw new ApiError(t('api.session_expired'), 401);
    }
  }

  async _tryRefresh() {
    if (!this._refreshPromise) {
      this._refreshPromise = this._doRefresh().finally(() => {
        this._refreshPromise = null;
      });
    }
    return this._refreshPromise;
  }

  async request(method, path, body, isRetry = false) {
    const opts = {
      method,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
    };
    if (body !== null && body !== undefined) opts.body = JSON.stringify(body);

    const csrf = _csrfToken();
    if (csrf && method !== 'GET') opts.headers['X-CSRFToken'] = csrf;

    let res;
    try {
      res = await this._fetchWithRetries(`${API_BASE}${path}`, opts, method);
    } catch {
      throw new ApiError(t('api.no_connection'), 0);
    }

    if (res.status === 401 && !isRetry) {
      await this._tryRefresh();
      return this.request(method, path, body, true);
    }

    let data = null;
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) data = await res.json();

    if (!res.ok) {
      if (res.status === 429) {
        throw new ApiError(_extractRateLimitError(data), 429, data);
      }
      throw new ApiError(this._extractError(data, res.status), res.status, data);
    }

    return data;
  }

  async _fetchWithRetries(url, opts, method) {
    const attempts = method === 'GET' ? 1 + NETWORK_RETRIES : 1;
    let lastErr;
    for (let i = 0; i < attempts; i++) {
      if (i > 0) await new Promise(r => setTimeout(r, NETWORK_RETRY_MS * 2 ** (i - 1)));
      try {
        return await fetch(url, opts);
      } catch (err) {
        lastErr = err;
      }
    }
    throw lastErr;
  }

  _extractError(data, status) {
    if (!data) return t('api.http_error', { status });
    if (data.detail) return data.detail;
    if (data.non_field_errors) return data.non_field_errors[0];
    const key = Object.keys(data)[0];
    if (key) {
      const val = data[key];
      return Array.isArray(val) ? val[0] : String(val);
    }
    return t('api.http_error', { status });
  }

  get(path)         { return this.request('GET',    path, null); }
  post(path, body)  { return this.request('POST',   path, body); }
  patch(path, body) { return this.request('PATCH',  path, body); }
  del(path)         { return this.request('DELETE', path, null); }

  async login(email, password) {
    await this.request('POST', '/api/auth/login/', { email, password }, true);
    this._markSession();
    return this.get('/api/auth/me/');
  }

  async register(email, password) {
    await this.post('/api/auth/register/', { email, password });
  }

  getMe() { return this.get('/api/auth/me/'); }
  updateUiPreferences(prefs) { return this.patch('/api/auth/me/', { ui_preferences: prefs }); }
  updateProfile(data) { return this.patch('/api/auth/me/', data); }
  getUsage() { return this.get('/api/auth/usage/'); }
  confirmEmail(uid, token) { return this.post('/api/auth/email/confirm/', { uid, token }); }
  cancelPendingEmail() { return this.post('/api/auth/email/cancel/', {}); }
  verifyEmail(uid, token) { return this.post('/api/auth/verify-email/', { uid, token }); }
  resendVerification(email) { return this.post('/api/auth/verify-email/resend/', { email }); }

  async logout() {
    try { await this.post('/api/auth/logout/', {}); } catch { /* ignore */ }
    this.clearTokens();
  }

  getNotes({ search = '', page = 1, archived = false } = {}) {
    const qs = new URLSearchParams();
    if (search) qs.set('search', search);
    if (page > 1) qs.set('page', String(page));
    if (archived) qs.set('archived', 'true');
    const q = qs.toString();
    return this.get(`/api/notes/${q ? '?' + q : ''}`);
  }

  searchNotes(q, { archived = false } = {})
  {
    const suffix = archived ? '&archived=true' : '';
    return this.get(`/api/notes/search/?q=${encodeURIComponent(q)}${suffix}`);
  }
  getNote(id)                  { return this.get(`/api/notes/${id}/`); }
  createNote(title, content)   { return this.post('/api/notes/', { title, content }); }
  updateNote(id, data)         { return this.patch(`/api/notes/${id}/`, data); }
  deleteNote(id)               { return this.del(`/api/notes/${id}/`); }
  archiveNote(id)              { return this.post(`/api/notes/${id}/archive/`, {}); }
  unarchiveNote(id)            { return this.post(`/api/notes/${id}/unarchive/`, {}); }
  generateSummary(id)          { return this.post(`/api/notes/${id}/generate_summary/`, {}); }
  shareNote(id)                { return this.patch(`/api/notes/${id}/`, { is_public: true }); }
  unshareNote(id)              { return this.patch(`/api/notes/${id}/`, { is_public: false }); }
  getPublicNote(token)         { return this.get(`/api/notes/public/${token}/`); }

  changePassword(currentPassword, newPassword, confirmPassword) {
    return this.post('/api/auth/change-password/', {
      current_password:  currentPassword,
      new_password:      newPassword,
      confirm_password:  confirmPassword,
    });
  }

  requestPasswordReset(email)               { return this.post('/api/auth/password-reset/', { email }); }
  validateResetToken(uid, token)            { return this.post('/api/auth/password-reset/validate-token/', { uid, token }); }
  confirmPasswordReset(uid, token, newPassword, confirmPassword) {
    return this.post('/api/auth/password-reset/confirm/', {
      uid, token, new_password: newPassword, confirm_password: confirmPassword,
    });
  }
}

export const api = new ApiClient();
