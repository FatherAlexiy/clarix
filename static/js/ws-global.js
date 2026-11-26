import { isDebug, WS_PING_INTERVAL_MS } from './config.js';
import { toast } from './components/toast.js';
import { t } from './i18n/index.js';

function _truncate(str, max = 32) {
  return str.length > max ? str.slice(0, max).trimEnd() + '…' : str;
}

/**
 * note-view.js регистрирует/снимает listener для конкретной заметки:
 *   wsGlobal.listen(noteId, callback)   — пока пользователь на странице заметки
 *   wsGlobal.unlisten(noteId)           — при уходе со страницы
 *
 * notes.js / archive.js подписываются на все обновления для live-обновления карточек:
 *   wsGlobal.onAnyUpdate(callback)
 *   wsGlobal.offAnyUpdate(callback)
 *
 * Toast показывается один раз — только когда приходит сообщение с тегами
 * (финальный шаг AI-обработки). Сообщение от generate_summary игнорируется.
 */
class GlobalWSManager {
  constructor() {
    this._ws            = null;
    this._listeners     = new Map();   // noteId - callback(msg)
    this._pageListeners = new Set();   // page-level listeners (notes.js)
    this._reconnTimer   = null;
    this._pingTimer     = null;
    this._pongTimer     = null;
    this._delay         = 2000;
    this._enabled       = false;
  }

  // ─── Public API ─────────────────────────────────────────────────────────────

  connect() {
    this._enabled = true;
    this._open();
  }

  disconnect() {
    this._enabled = false;
    clearTimeout(this._reconnTimer);
    this._stopKeepalive();
    this._listeners.clear();
    this._pageListeners.clear();
    if (this._ws) {
      this._ws.onclose = null;
      this._ws.close();
      this._ws = null;
    }
  }

  listen(noteId, callback) {
    this._listeners.set(noteId, callback);
  }

  unlisten(noteId) {
    this._listeners.delete(noteId);
  }

  onAnyUpdate(callback) {
    this._pageListeners.add(callback);
  }

  offAnyUpdate(callback) {
    this._pageListeners.delete(callback);
  }

  scheduleToast(msg) {
    if (msg.ai_status !== 'done') return;
    if (!Array.isArray(msg.tags) || msg.tags.length === 0) return;
    const name = msg.note_title
      ? t('ws.note_done_named', { title: _truncate(msg.note_title) })
      : t('ws.note_done');
    toast.success(name, 6000);
  }

  _isBackground() {
    return typeof document === 'undefined'
      || document.visibilityState !== 'visible'
      || !document.hasFocus();
  }

  // ─── Internal ────────────────────────────────────────────────────────────────

  _open() {
    if (!this._enabled) return;
    if (this._ws && (this._ws.readyState === WebSocket.OPEN || this._ws.readyState === WebSocket.CONNECTING)) return;

    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const url   = `${proto}//${location.host}/ws/notes/`;
    this._ws    = new WebSocket(url);

    this._ws.onopen = () => {
      if (isDebug()) console.log('[WS] connected');
      this._delay = 2000;
      this._startKeepalive();
    };

    this._ws.onmessage = ({ data }) => {
      if (data === 'pong') { clearTimeout(this._pongTimer); return; }
      try { this._handle(JSON.parse(data)); } catch { /* ignore */ }
    };

    this._ws.onerror = () => {};

    this._ws.onclose = () => {
      this._stopKeepalive();
      if (!this._enabled) return;
      if (isDebug()) console.warn(`[WS] closed — reconnect in ${this._delay}ms`);
      this._reconnTimer = setTimeout(() => this._open(), this._delay);
      this._delay = Math.min(this._delay * 2, 30_000);
    };
  }

  // ─── Keepalive (ping/pong) ──────────────────────────────────────────────────

  _startKeepalive() {
    this._stopKeepalive();
    this._pingTimer = setInterval(() => {
      if (this._ws?.readyState !== WebSocket.OPEN) return;
      try { this._ws.send('ping'); } catch { /* соединение умерло — закроется само */ }
      // Нет pong за 10с — считаем соединение полуоткрытым и переоткрываем
      clearTimeout(this._pongTimer);
      this._pongTimer = setTimeout(() => {
        if (isDebug()) console.warn('[WS] pong timeout — force reconnect');
        this._ws?.close();
      }, 10_000);
    }, WS_PING_INTERVAL_MS);
  }

  _stopKeepalive() {
    clearInterval(this._pingTimer);
    clearTimeout(this._pongTimer);
    this._pingTimer = null;
    this._pongTimer = null;
  }

  _handle(msg) {
    if (msg?.type !== 'note_updated' && msg?.type !== 'note_created') return;

    for (const cb of this._pageListeners) cb(msg);

    if (msg.type !== 'note_updated') return;

    const cb = this._listeners.get(msg.note_id);
    if (cb) {
      cb(msg);
      if (this._isBackground()) this.scheduleToast(msg);
      return;
    }

    this.scheduleToast(msg);
  }
}

export const wsGlobal = new GlobalWSManager();
