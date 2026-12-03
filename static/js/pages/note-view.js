import { api } from '../api.js';
import { router } from '../spa-router.js';
import { wsGlobal } from '../ws-global.js';
import { renderShell, initShell, updateEmotionTagTree } from '../components/shell.js';
import { renderLoader } from '../components/loader.js';
import { toast } from '../components/toast.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';
import { formatDate, escapeHtml, escapeAttr, mixWithWhite, initTagGlow, sanitizeCssColor, renderNoteContent, copyToClipboard } from '../utils.js';
import { confirmDialog, trapFocus } from '../components/dialog.js';

let _note          = null;
let _fromArchive   = false;
let _currentNoteId = null;   // id заметки, для которой зарегистрирован WS-listener
let _shareCleanup  = null;   // снятие слушателей открытой share-модалки

// ─── Entry point ──────────────────────────────────────────────────────────────

export function renderNoteViewPage({ id }) {
  if (_currentNoteId) { wsGlobal.unlisten(_currentNoteId); _currentNoteId = null; }
  if (_shareCleanup) { _shareCleanup(); _shareCleanup = null; }

  _note        = null;
  _fromArchive = sessionStorage.getItem('clarix_note_origin') === 'archive';

  setPageTitle(t('note.view.to_notes'));

  document.getElementById('app').innerHTML = renderShell({
    isArchive: _fromArchive,
    mainHTML: `<div id="note-container">${renderLoader()}</div>`,
  });

  initShell();
  _loadNote(id);
}

// ─── Load & render ────────────────────────────────────────────────────────────

async function _loadNote(id) {
  const container = document.getElementById('note-container');
  try {
    _note = await api.getNote(id);
    updateEmotionTagTree([_note], null, () => {});
    _renderNote();

    _currentNoteId = id;
    wsGlobal.listen(id, _handleWSMessage);
  } catch (err) {
    container.innerHTML = err.status === 404
      ? _notFound()
      : `<div class="alert alert-error">${t('common.load_failed', { message: escapeHtml(err.message) })}</div>`;
  }
}

function _handleWSMessage(msg) {
  const container = document.getElementById('note-container');
  if (!container || !_note || _note.id !== msg.note_id) {
    wsGlobal.unlisten(msg.note_id);
    if (_currentNoteId === msg.note_id) _currentNoteId = null;
    wsGlobal.scheduleToast(msg);
    return;
  }
  _note = { ..._note, ai_status: msg.ai_status, ai_error: msg.ai_error, summary: msg.summary, tags: msg.tags, tags_with_emotions: msg.tags_with_emotions };
  _renderNote();
}

// ─── Render ───────────────────────────────────────────────────────────────────

function _renderNote() {
  const container = document.getElementById('note-container');
  if (!container || !_note) return;

  const note = _note;
  const tags = note.tags || [];

  container.innerHTML = `
    <div class="page-inner">
      <a href="${_fromArchive ? '/archive' : '/notes'}" class="btn btn-ghost btn-sm mb-3 note-back-btn" id="note-back-btn">
        ${icon('back')} ${t('common.back')}
      </a>

      <article>
        <header class="note-view-header">
          <h1 class="note-view-title">${escapeHtml(note.title || t('common.untitled'))}</h1>
          <div class="note-view-meta">
            <span data-relative-date="${escapeAttr(note.updated_at || note.created_at)}">${formatDate(note.updated_at || note.created_at)}</span>
            ${note.is_public    ? `<span class="tag">${icon('globe')} ${t('note.view.public_badge')}</span>`  : ''}
            ${note.is_archived  ? `<span class="tag tag-archived">${icon('archive')} ${t('note.view.archived_badge')}</span>` : ''}
          </div>
        </header>

        <div class="note-view-content">${renderNoteContent(note.content)}</div>

        ${_renderAIBlock(note, tags)}

        <div class="note-view-actions">
          <a href="/notes/${escapeAttr(note.id)}/edit" class="btn btn-secondary">
            ${icon('edit')} ${t('note.view.edit')}
          </a>
          <button id="share-btn" class="btn btn-secondary">
            ${icon('share')} ${note.is_public ? t('note.view.manage_link') : t('note.view.share')}
          </button>

          ${note.is_archived
            ? `<button id="restore-btn" class="btn btn-secondary">
                 ${icon('restore')} ${t('note.view.restore')}
               </button>`
            : `<button id="archive-btn" class="btn btn-secondary">
                 ${icon('archive')} ${t('note.view.to_archive')}
               </button>`
          }

          <button id="delete-btn" class="btn btn-danger">
            ${icon('trash')} ${t('note.view.delete')}
          </button>
        </div>
      </article>
    </div>

    <div id="modal-root"></div>
  `;

  _initActions();
  initTagGlow();
  setPageTitle(note.title || t('common.untitled'));
}

// ─── AI block ────────────────────────────────────────────────────────────────
const AI_ERROR_I18N = {
  timeout: 'ai.error.timeout',
  auth: 'ai.error.auth',
  rate_limit: 'ai.error.rate_limit',
  connection: 'ai.error.connection',
  deadline: 'ai.error.deadline',
  ssl: 'ai.error.ssl',
  generic: 'ai.error.generic',
};

function _aiErrorText(code) {
  const key = AI_ERROR_I18N[code];
  return key ? t(key) : String(code);
}

function _renderTags(note) {
  const withEmotions = note.tags_with_emotions || [];
  const plain = note.tags || [];
  if (withEmotions.length > 0) {
    return withEmotions.map(item => {
      const safeColor = sanitizeCssColor(item.color);
      const textColor = mixWithWhite(safeColor, 0.7);
      return `<span class="tag tag-glow" data-color="${escapeAttr(safeColor)}"
        style="background-color:${safeColor}25;color:${textColor};border:1px solid ${safeColor}50">#${escapeHtml(item.tag)}</span>`;
    }).join('');
  }
  return plain.map(tag => `<span class="tag">#${escapeHtml(tag)}</span>`).join('');
}

function _renderAIBlock(note, tags) {
  if (note.ai_status === 'done' && (note.summary || tags.length > 0)) {
    return `
      <div class="ai-block">
        <div class="ai-block-header">${icon('sparkles')} ${t('note.view.insight')}</div>
        ${note.summary ? `<p class="ai-block-summary">${escapeHtml(note.summary)}</p>` : ''}
        ${tags.length > 0 ? `<div class="ai-block-tags">${_renderTags(note)}</div>` : ''}
      </div>
    `;
  }

  if (note.ai_status === 'pending' || note.ai_status === 'processing') {
    const partial = note.summary || tags.length > 0;
    return `
      <div class="ai-block">
        <div class="ai-block-header">${icon('sparkles')} ${t('note.view.insight')}</div>
        ${note.summary ? `<p class="ai-block-summary">${escapeHtml(note.summary)}</p>` : ''}
        ${tags.length > 0 ? `<div class="ai-block-tags">${_renderTags(note)}</div>` : ''}
        <div class="ai-pending-state">
          <div class="spinner ai-spinner"></div>
          <p>${partial ? t('note.view.insight_finishing') : t('note.view.insight_pending')}</p>
        </div>
      </div>
    `;
  }

  if (note.ai_status === 'failed') {
    return `
      <div class="ai-block">
        <div class="ai-block-header">${icon('sparkles')} ${t('note.view.insight')}</div>
        <p style="color:var(--error);font-size:.9rem;margin-bottom:.75rem" role="alert">${icon('x')} ${t('note.view.insight_failed')}</p>
        ${note.ai_error ? `<p style="color:var(--text-muted);font-size:.8125rem;margin-bottom:.75rem" role="alert">${escapeHtml(_aiErrorText(note.ai_error))}</p>` : ''}
        <button id="gen-btn" class="btn btn-secondary btn-sm">${t('note.view.retry')}</button>
      </div>
    `;
  }

  return '';
}

// ─── Actions ──────────────────────────────────────────────────────────────────

function _initActions() {
  document.getElementById('gen-btn')?.addEventListener('click', _generateSummary);
  document.getElementById('share-btn')?.addEventListener('click', () => _showShareModal());
  document.getElementById('archive-btn')?.addEventListener('click', _archiveNote);
  document.getElementById('restore-btn')?.addEventListener('click', _restoreNote);
  document.getElementById('delete-btn')?.addEventListener('click', _deleteNote);
  document.getElementById('note-back-btn')?.addEventListener('click', e => {
    e.preventDefault();
    if (history.length > 1) history.back();
    else router.navigate(_fromArchive ? '/archive' : '/notes');
  });
}

async function _generateSummary() {
  const btn = document.getElementById('gen-btn');
  if (!btn) return;
  btn.disabled = true;
  btn.textContent = t('note.view.generating');

  try {
    _note = await api.generateSummary(_note.id);
    _renderNote();
    toast.success(t('note.view.summary_done'));
  } catch (err) {
    if (err.status === 404 || err.status === 405) {
      toast.error(t('note.view.ai_not_configured'));
    } else {
      toast.error(err.message || t('note.view.generate_failed'));
    }
    if (btn) { btn.disabled = false; btn.textContent = t('note.view.retry'); }
  }
}

async function _archiveNote() {
  const btn = document.getElementById('archive-btn');
  if (btn) { btn.disabled = true; btn.textContent = t('note.view.generating'); }
  try {
    await api.archiveNote(_note.id);
    wsGlobal.unlisten(_note.id);
    _currentNoteId = null;
    toast.success(t('notes.archived'));
    router.navigate('/notes');
  } catch (err) {
    toast.error(err.message || t('note.view.archive_failed'));
    if (btn) { btn.disabled = false; btn.innerHTML = `${icon('archive')} ${t('note.view.to_archive')}`; }
  }
}

async function _restoreNote() {
  const btn = document.getElementById('restore-btn');
  if (btn) { btn.disabled = true; btn.textContent = t('note.view.restoring'); }
  try {
    await api.unarchiveNote(_note.id);
    toast.success(t('archive.restored'));
    _note = { ..._note, is_archived: false, archived_at: null };
    _fromArchive = false;
    _renderNote();
    document.getElementById('sidebar-all')?.classList.add('active');
    document.getElementById('sidebar-archive')?.classList.remove('active');
  } catch (err) {
    toast.error(err.message || t('note.view.restore_failed'));
    if (btn) { btn.disabled = false; btn.innerHTML = `${icon('restore')} ${t('note.view.restore')}`; }
  }
}

async function _deleteNote() {
  const ok = await confirmDialog({
    title: t('note.view.delete'),
    text: t('note.view.delete_confirm', { title: escapeHtml(_note.title || t('common.untitled')) }),
    confirmLabel: t('note.view.delete'),
  });
  if (!ok) return;
  try {
    await api.deleteNote(_note.id);
    wsGlobal.unlisten(_note.id);
    _currentNoteId = null;
    toast.success(t('note.view.deleted'));
    router.navigate(_fromArchive ? '/archive' : '/notes');
  } catch (err) {
    toast.error(err.message || t('note.view.delete_failed'));
  }
}

// ─── Share modal ─────────────────────────────────────────────────────────────

function _showShareModal() {
  const root    = document.getElementById('modal-root');
  if (!root) return;
  if (_shareCleanup) {
    _shareCleanup();
    _shareCleanup = null;
  }
  const note    = _note;
  const isPublic = note.is_public;
  const pubUrl  = `${location.origin}/public/${note.public_token}`;

  root.innerHTML = `
    <div class="modal-overlay" id="share-modal">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="share-modal-title">
        <div class="modal-header">
          <h3 class="modal-title" id="share-modal-title">${t('note.view.share_title')}</h3>
          <button class="btn btn-ghost btn-icon" id="modal-close" aria-label="${t('common.close')}">
            ${icon('x')}
          </button>
        </div>

        <div class="modal-body">
          ${isPublic ? `
            <p class="share-success-msg">${t('note.view.share_link_label')}</p>
            <div class="share-link-row">
              <input type="text" class="share-link-input" id="pub-url" value="${escapeAttr(pubUrl)}" readonly aria-label="${t('note.view.share_link_label')}">
              <button class="btn btn-secondary btn-sm" id="copy-btn">
                ${icon('copy')} ${t('common.copy')}
              </button>
            </div>
          ` : `
            <p>${t('note.view.share_hint')}</p>
          `}
        </div>

        <div class="modal-footer">
          ${isPublic
            ? `<button class="btn btn-danger" id="unshare-btn">${t('note.view.unshare')}</button>`
            : `<button class="btn btn-primary" id="make-public-btn">${t('note.view.make_public')}</button>`
          }
        </div>
      </div>
    </div>
  `;

  const restoreFocus = trapFocus(root.querySelector('.modal'), document.getElementById('modal-close'));
  const cleanup = () => {
    document.removeEventListener('keydown', esc);
    restoreFocus();
  };
  const esc = e => { if (e.key === 'Escape') close(); };
  const close = () => {
    if (_shareCleanup) {
      _shareCleanup = null;
      cleanup();
    }
    root.innerHTML = '';
  };
  _shareCleanup = cleanup;
  document.addEventListener('keydown', esc);
  document.getElementById('modal-close').addEventListener('click', close);
  document.getElementById('share-modal').addEventListener('click', e => { if (e.target.id === 'share-modal') close(); });

  document.getElementById('copy-btn')?.addEventListener('click', async () => {
    const btn = document.getElementById('copy-btn');
    const ok = await copyToClipboard(pubUrl); // fallback для http-контекста без clipboard API
    if (btn && ok) {
      btn.innerHTML = `${icon('check')} ${t('common.copied')}`;
      setTimeout(() => { if (btn.isConnected) btn.innerHTML = `${icon('copy')} ${t('common.copy')}`; }, 2000);
    }
    if (ok) toast.success(t('note.view.link_copied'));
    else toast.error(t('common.copy_failed'));
  });

  document.getElementById('make-public-btn')?.addEventListener('click', async () => {
    const btn = document.getElementById('make-public-btn');
    if (btn) { btn.disabled = true; btn.textContent = t('note.view.making_public'); }
    try {
      _note = await api.shareNote(_note.id);
      _renderNote();
      _showShareModal();
    } catch (err) {
      toast.error(err.message || t('common.error'));
      if (btn) { btn.disabled = false; btn.textContent = t('note.view.make_public'); }
    }
  });

  document.getElementById('unshare-btn')?.addEventListener('click', async () => {
    const btn = document.getElementById('unshare-btn');
    if (btn) { btn.disabled = true; btn.textContent = t('note.view.unsharing'); }
    try {
      _note = await api.unshareNote(_note.id);
      close(); _renderNote();
      toast.info(t('note.view.link_removed'));
    } catch (err) {
      toast.error(err.message || t('common.error'));
      if (btn) { btn.disabled = false; btn.textContent = t('note.view.unshare'); }
    }
  });
}

// ─── 404 ─────────────────────────────────────────────────────────────────────

function _notFound() {
  return `
    <div class="empty-state">
      <span class="empty-state-icon">${icon('file', 'icon-xl')}</span>
      <h3 class="empty-state-title">${t('note.view.not_found_title')}</h3>
      <p class="empty-state-text">${t('note.view.not_found_text')}</p>
      <a href="/notes" class="btn btn-primary">${t('note.view.to_notes')}</a>
    </div>
  `;
}
