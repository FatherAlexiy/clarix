import { api } from '../api.js';
import { router } from '../spa-router.js';
import { wsGlobal } from '../ws-global.js';
import { renderShell, initShell, updateEmotionTagTree } from '../components/shell.js';
import { renderNoteCard } from '../components/note-card.js';
import { renderLoader } from '../components/loader.js';
import { icon } from '../components/icons.js';
import { toast } from '../components/toast.js';
import { t, tPlural, setPageTitle } from '../i18n/index.js';
import { debounce, escapeHtml, initTagGlow } from '../utils.js';
import { MIN_SEARCH_LENGTH, SEARCH_DEBOUNCE_MS } from '../config.js';
import { confirmDialog } from '../components/dialog.js';

// ─── Page state ───────────────────────────────────────────────────────────────

let _notes     = [];
let _activeTag = null;
let _search    = '';
let _page      = 1;
let _totalCount = 0;
let _hasMore   = false;
let _loading   = false;
let _pendingReload = false;
let _observer  = null;

// ─── Entry point ──────────────────────────────────────────────────────────────

export function renderArchivePage() {
  _notes     = [];
  _activeTag = null;
  _search    = '';
  _page      = 1;
  _loading   = false;
  _pendingReload = false;
  _hasMore   = false;
  _observer?.disconnect();

  wsGlobal.offAnyUpdate(_handleWSUpdate);
  wsGlobal.onAnyUpdate(_handleWSUpdate);

  setPageTitle(t('notes.archive_heading'));

  document.getElementById('app').innerHTML = renderShell({
    isArchive: true,
    mainHTML: `
      <div class="notes-page-header">
        <h2 id="page-heading">${t('notes.archive_heading')}</h2>
        <span id="notes-count" class="notes-count" style="display:none"></span>
      </div>
      <div id="notes-container">${renderLoader()}</div>
    `
  });

  initShell();
  _initSearch();
  _loadNotes();
}

// ─── Search ───────────────────────────────────────────────────────────────────

function _initSearch() {
  const input = document.getElementById('header-search');
  if (!input) return;

  const debouncedSearch = debounce(q => {
    if (q && q.length < MIN_SEARCH_LENGTH) return;
    _search = q;
    _activeTag = null;
    _page = 1;
    _loadNotes();
  }, SEARCH_DEBOUNCE_MS);

  input.addEventListener('input', e => debouncedSearch(e.target.value.trim()));
  input.addEventListener('keydown', e => {
    if (e.key === 'Escape') { input.value = ''; _search = ''; _page = 1; _loadNotes(); }
  });
}

// ─── Data loading ─────────────────────────────────────────────────────────────

async function _loadNotes() {
  if (_loading) { _pendingReload = true; return; }
  _loading = true;

  const container = document.getElementById('notes-container');
  if (!container) {
    _loading = false;
    return;
  }

  container.innerHTML = renderLoader();

  try {
    const data = _search
      ? await api.searchNotes(_search, { archived: true })
      : await api.getNotes({ archived: true, search: _search, page: 1 });
    const batch = Array.isArray(data) ? data : (data.results ?? []);
    _notes     = batch;
    _totalCount = typeof data.count === 'number' ? data.count : batch.length;
    _hasMore   = !Array.isArray(data) && _totalCount > _notes.length;

    _render();
    updateEmotionTagTree(_notes, _activeTag, _onTagClick);
  } catch (err) {
    container.innerHTML = `
      <div class="alert alert-error">
        ${t('archive.load_failed', { message: escapeHtml(err.message) })}
      </div>
    `;
  } finally {
    _loading = false;
    if (_pendingReload) {
      _pendingReload = false;
      _loadNotes();
    }
  }
}

async function _loadMore() {
  if (_loading || !_hasMore || _search) return;
  _loading = true;

  const loader = document.getElementById('notes-more-loader');
  if (loader) loader.style.display = '';

  try {
    _page++;
    const data = await api.getNotes({ archived: true, search: _search, page: _page });
    const batch = data.results ?? [];
    if (!batch.length) {
      _hasMore = false;
      _page--;
    } else {
      _notes    = _notes.concat(batch);
      _hasMore  = _totalCount > _notes.length;
      _render();
      updateEmotionTagTree(_notes, _activeTag, _onTagClick);
    }
  } catch (err) {
    _page--;
    toast.error(t('archive.load_failed', { message: err.message }));
  } finally {
    _loading = false;
    const moreLoader = document.getElementById('notes-more-loader');
    if (moreLoader) moreLoader.style.display = _hasMore ? '' : 'none';
    if (_pendingReload) {
      _pendingReload = false;
      _loadNotes();
    }
  }
}

function _observeSentinel() {
  const sentinel = document.getElementById('notes-sentinel');
  if (!sentinel) return;
  if (!_observer) {
    _observer = new IntersectionObserver(entries => {
      if (entries.some(e => e.isIntersecting)) _loadMore();
    }, { rootMargin: '400px' });
  }
  _observer.disconnect();
  _observer.observe(sentinel);
}

// ─── Actions ──────────────────────────────────────────────────────────────────

async function _unarchiveNote(id) {
  const container = document.getElementById('notes-container');
  const cardEl = container?.querySelector(`.note-card[data-id="${id}"]`);

  try {
    await api.unarchiveNote(id);
    toast.success(t('archive.restored'));

    if (cardEl) {
      cardEl.classList.add('note-card--archiving');
      cardEl.addEventListener('animationend', () => {
        _notes = _notes.filter(n => n.id !== id);
        _totalCount = Math.max(0, _totalCount - 1);
        _render();
        updateEmotionTagTree(_notes, _activeTag, _onTagClick);
      }, { once: true });
    } else {
      _notes = _notes.filter(n => n.id !== id);
      _totalCount = Math.max(0, _totalCount - 1);
      _render();
      updateEmotionTagTree(_notes, _activeTag, _onTagClick);
    }
  } catch (err) {
    toast.error(t('archive.restore_failed', { message: err.message }));
  }
}

async function _deleteNote(id) {
  const ok = await confirmDialog({
    title: t('card.delete_title'),
    text: t('archive.delete_confirm'),
    confirmLabel: t('card.delete_title'),
  });
  if (!ok) return;

  const container = document.getElementById('notes-container');
  const cardEl = container?.querySelector(`.note-card[data-id="${id}"]`);

  try {
    await api.deleteNote(id);
    toast.success(t('archive.deleted'));

    if (cardEl) {
      cardEl.classList.add('note-card--archiving');
      cardEl.addEventListener('animationend', () => {
        _notes = _notes.filter(n => n.id !== id);
        _totalCount = Math.max(0, _totalCount - 1);
        _render();
        updateEmotionTagTree(_notes, _activeTag, _onTagClick);
      }, { once: true });
    } else {
      _notes = _notes.filter(n => n.id !== id);
      _totalCount = Math.max(0, _totalCount - 1);
      _render();
      updateEmotionTagTree(_notes, _activeTag, _onTagClick);
    }
  } catch (err) {
    toast.error(t('archive.delete_failed', { message: err.message }));
  }
}

// ─── Render ───────────────────────────────────────────────────────────────────

function _render() {
  const container = document.getElementById('notes-container');
  const heading   = document.getElementById('page-heading');
  const countEl   = document.getElementById('notes-count');
  if (!container) return;

  const notes = _activeTag
    ? _notes.filter(n => (n.tags || []).includes(_activeTag))
    : _notes;

  if (heading) {
    if (_activeTag) {
      heading.textContent = `#${_activeTag}`;
    } else if (_search) {
      heading.textContent = t('notes.archive_search_heading', { query: _search });
    } else {
      heading.textContent = t('notes.archive_heading');
    }
  }

  if (countEl) {
    const shownCount = (_search || _activeTag) ? notes.length : _totalCount;
    countEl.textContent = tPlural('common.notes_count', shownCount);
    countEl.style.display = shownCount > 0 ? '' : 'none';
  }

  if (notes.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <span class="empty-state-icon">${icon('archive', 'icon-xl')}</span>
        <h3 class="empty-state-title">
          ${_search || _activeTag ? t('notes.not_found_title') : t('archive.empty_title')}
        </h3>
        <p class="empty-state-text">
          ${_search
            ? t('notes.nothing_text')
            : _activeTag
              ? t('notes.tag_empty_text', { tag: escapeHtml(_activeTag) })
              : t('archive.empty_text')}
        </p>
      </div>
    `;
    return;
  }

  const sentinelHTML = _hasMore && !_search
    ? `
      <div class="notes-more" id="notes-more-wrap">
        <div id="notes-more-loader" class="notes-more-loader"><div class="spinner"></div></div>
        <div id="notes-sentinel" class="notes-sentinel" aria-hidden="true"></div>
      </div>
    `
    : '';

  container.innerHTML = `
    <div class="notes-grid">
      ${notes.map(n => renderNoteCard(n, { isArchived: true })).join('')}
    </div>
    ${sentinelHTML}
  `;

  initTagGlow();
  _observeSentinel();

  container.querySelectorAll('.note-card').forEach(card => {
    const open = () => {
      sessionStorage.setItem('clarix_note_origin', 'archive');
      router.navigate(`/notes/${card.dataset.id}`);
    };
    card.addEventListener('click', open);
    card.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
  });

  container.querySelectorAll('.note-card-unarchive-btn').forEach(btn => {
    btn.addEventListener('click', e => { e.stopPropagation(); _unarchiveNote(btn.dataset.id); });
  });

  container.querySelectorAll('.note-card-delete-btn').forEach(btn => {
    btn.addEventListener('click', e => { e.stopPropagation(); _deleteNote(btn.dataset.id); });
  });
}

// ─── Tag click ────────────────────────────────────────────────────────────────

function _onTagClick(tag) {
  _activeTag = tag;
  _render();
  updateEmotionTagTree(_notes, _activeTag, _onTagClick);
}

// ─── Live WS update ──────────────────────────────────────────────────────────

function _handleWSUpdate(msg) {
  if (!document.getElementById('notes-container')) {
    wsGlobal.offAnyUpdate(_handleWSUpdate);
    return;
  }
  const idx = _notes.findIndex(n => n.id === msg.note_id);
  if (idx === -1) return;
  _notes[idx] = {
    ..._notes[idx],
    ai_status:          msg.ai_status,
    ai_error:           msg.ai_error,
    summary:            msg.summary,
    tags:               msg.tags,
    tags_with_emotions: msg.tags_with_emotions,
  };
  _render();
  updateEmotionTagTree(_notes, _activeTag, _onTagClick);
}
