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
import { MIN_SEARCH_LENGTH, NOTES_PAGE_SIZE, NOTES_POLL_MS, SEARCH_DEBOUNCE_MS } from '../config.js';

// ─── Page state ───────────────────────────────────────────────────────────────

let _allNotes    = [];
let _activeTag   = null;
let _search      = '';
let _page        = 1;
let _restoreScroll = 0;
let _totalCount  = 0;
let _hasMore     = false;
let _loading     = false;
let _pendingReload = false;
let _pollInterval = null;
let _lastRenderSig = null;
let _observer    = null;

// ─── Entry point ──────────────────────────────────────────────────────────────

export function renderNotesPage() {
  sessionStorage.removeItem('clarix_note_origin');
  _stopPolling();
  _allNotes  = [];
  _activeTag = null;
  _search    = '';
  _page      = 1;
  _restoreScroll = 0;
  _loading = false;
  _pendingReload = false;
  _lastRenderSig = null;
  _hasMore = false;
  _observer?.disconnect();

  const saved = sessionStorage.getItem('clarix_notes_state');
  if (saved) {
    try {
      const st = JSON.parse(saved);
      _search        = st.search || '';
      _page          = st.page || 1;
      _restoreScroll = st.scroll || 0;
    } catch { /* игнорируем */ }
    sessionStorage.removeItem('clarix_notes_state');
  }

  wsGlobal.offAnyUpdate(_handleWSUpdate);
  wsGlobal.onAnyUpdate(_handleWSUpdate);

  setPageTitle(t('notes.title'));

  document.getElementById('app').innerHTML = renderShell({
    mainHTML: `
      <div class="notes-page-header">
        <h2 id="page-heading">${t('notes.title')}</h2>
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

  if (!_search) {
    const pending = sessionStorage.getItem('clarix_search');
    if (pending) { _search = pending; sessionStorage.removeItem('clarix_search'); }
  }
  if (_search) input.value = _search;

  const debouncedSearch = debounce(q => {
    q = (q || '').trim();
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

// ─── Состояние списка для возврата из заметки ───────────────────────────────

function _saveListState() {
  sessionStorage.setItem('clarix_notes_state', JSON.stringify({
    search: _search,
    page:   _page,
    scroll: window.scrollY,
  }));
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
  _lastRenderSig = null;

  try {
    _search = _search.trim();
    // Гибридный поиск (FTS + AI); без воркера деградирует до FTS
    const data = _search
      ? await api.searchNotes(_search)
      : await api.getNotes({ search: _search, page: 1 });

    const batch = Array.isArray(data) ? data : (data.results ?? []);
    _totalCount = typeof data.count === 'number' ? data.count : batch.length;
    _allNotes   = batch;
    _hasMore    = !Array.isArray(data) && _totalCount > _allNotes.length;

    // Возврат из заметки: догружаем сохранённую глубину списка
    const savedPage = Math.max(1, _page);
    for (let p = 2; p <= savedPage && _hasMore; p++) {
      const next = await api.getNotes({ search: _search, page: p });
      const nextBatch = next.results ?? [];
      if (!nextBatch.length) { _hasMore = false; _page = p - 1; break; }
      _allNotes = _allNotes.concat(nextBatch);
      _hasMore  = _totalCount > _allNotes.length;
    }
    if (!_hasMore) _page = Math.max(1, Math.ceil(_allNotes.length / NOTES_PAGE_SIZE));

    _render();
    updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
    if (_restoreScroll) {
      window.scrollTo(0, _restoreScroll);
      _restoreScroll = 0;
    }
  } catch (err) {
    container.innerHTML = `
      <div class="alert alert-error">
        ${t('notes.load_failed', { message: escapeHtml(err.message) })}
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
    const data = await api.getNotes({ search: _search, page: _page });
    const batch = data.results ?? [];
    if (!batch.length) {
      _hasMore = false;
      _page--;
    } else {
      _allNotes = _allNotes.concat(batch);
      _hasMore  = _totalCount > _allNotes.length;
      _render();
      updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
    }
  } catch (err) {
    _page--;
    toast.error(t('notes.load_failed', { message: err.message }));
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

// ─── Archive action ───────────────────────────────────────────────────────────

async function _archiveNote(id) {
  const container = document.getElementById('notes-container');
  const cardEl    = container?.querySelector(`.note-card[data-id="${id}"]`);

  try {
    await api.archiveNote(id);
    toast.success(t('notes.archived'));

    if (cardEl) {
      cardEl.classList.add('note-card--archiving');
      cardEl.addEventListener('animationend', () => {
        _allNotes = _allNotes.filter(n => n.id !== id);
        _totalCount = Math.max(0, _totalCount - 1);
        _render();
        updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
      }, { once: true });
    } else {
      _allNotes = _allNotes.filter(n => n.id !== id);
      _totalCount = Math.max(0, _totalCount - 1);
      _render();
      updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
    }
  } catch (err) {
    toast.error(t('notes.archive_failed', { message: err.message }));
  }
}

// ─── Render notes grid ────────────────────────────────────────────────────────

function _render() {
  const container = document.getElementById('notes-container');
  const heading   = document.getElementById('page-heading');
  const countEl   = document.getElementById('notes-count');
  if (!container || !heading || !countEl) return;

  const sig = _renderSignature();
  if (sig === _lastRenderSig) return;
  _lastRenderSig = sig;

  const notes = _activeTag
    ? _allNotes.filter(n => (n.tags || []).includes(_activeTag))
    : _allNotes;

  if (_activeTag) {
    heading.textContent = `#${_activeTag}`;
  } else if (_search) {
    heading.textContent = t('notes.search_heading', { query: _search });
  } else {
    heading.textContent = t('notes.title');
  }

  const shownCount = (_search || _activeTag) ? notes.length : _totalCount;
  countEl.textContent = tPlural('common.notes_count', shownCount);
  countEl.style.display = shownCount > 0 ? '' : 'none';

  if (notes.length === 0) {
    container.innerHTML = `
      <div class="empty-state">
        <span class="empty-state-icon">${icon('notes', 'icon-xl')}</span>
        <h3 class="empty-state-title">
          ${_search || _activeTag ? t('notes.not_found_title') : t('notes.empty_title')}
        </h3>
        <p class="empty-state-text">
          ${_search
            ? t('notes.nothing_text')
            : _activeTag
              ? t('notes.tag_empty_text', { tag: escapeHtml(_activeTag) })
              : t('notes.empty_text')}
        </p>
        ${!_search && !_activeTag ? `
          <a href="/notes/create" class="btn btn-primary">
            ${icon('plus')} ${t('notes.create_first')}
          </a>
        ` : ''}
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
      ${notes.map(n => renderNoteCard(n)).join('')}
    </div>
    ${sentinelHTML}
  `;

  initTagGlow();
  _observeSentinel();

  container.querySelectorAll('.note-card').forEach(card => {
    const open = () => { _saveListState(); router.navigate(`/notes/${card.dataset.id}`); };
    card.addEventListener('click', open);
    card.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
  });

  container.querySelectorAll('.note-card-archive-btn').forEach(btn => {
    btn.addEventListener('click', e => { e.stopPropagation(); _archiveNote(btn.dataset.id); });
  });

  container.querySelectorAll('.note-card-edit-btn').forEach(btn => {
    btn.addEventListener('click', e => { e.stopPropagation(); _saveListState(); router.navigate(`/notes/${btn.dataset.id}/edit`); });
  });

  const hasPending = _allNotes.some(n => n.ai_status === 'pending' || n.ai_status === 'processing');
  if (hasPending) _startPolling();
  else _stopPolling();
}

function _renderSignature() {
  const notes = _activeTag
    ? _allNotes.filter(n => (n.tags || []).includes(_activeTag))
    : _allNotes;
  return JSON.stringify([
    _search,
    _activeTag,
    _totalCount,
    _hasMore,
    notes.map(n => [n.id, n.title, n.ai_status, n.summary, (n.tags || []).join(','), n.updated_at]),
  ]);
}

// ─── AI status polling ────────────────────────────────────────────────────────

function _startPolling() {
  if (_pollInterval) return;
  _pollInterval = setInterval(_pollPendingNotes, NOTES_POLL_MS);
}

function _stopPolling() {
  clearInterval(_pollInterval);
  _pollInterval = null;
}

async function _pollPendingNotes() {
  if (!document.getElementById('notes-container')) {
    _stopPolling();
    return;
  }
  const pending = _allNotes.filter(n => n.ai_status === 'pending' || n.ai_status === 'processing');
  if (!pending.length) { _stopPolling(); return; }

  let changed = false;
  await Promise.all(pending.map(async n => {
    const fresh = await api.getNote(n.id).catch(() => null);
    const idx = fresh ? _allNotes.findIndex(x => x.id === fresh.id) : -1;
    if (idx !== -1) {
      const prev = _allNotes[idx];
      const diff =
        prev.ai_status !== fresh.ai_status ||
        prev.summary !== fresh.summary ||
        (prev.tags || []).join(',') !== (fresh.tags || []).join(',');
      _allNotes[idx] = { ...prev, ...fresh };
      if (diff) changed = true;
    }
  }));

  if (changed) {
    _render();
    updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
  }
}

// ─── Tag click ────────────────────────────────────────────────────────────────

function _onTagClick(tag) {
  _activeTag = tag;
  _render();
  updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
}

// ─── Live WS update ──────────────────────────────────────────────────────────

function _handleWSUpdate(msg) {
  if (!document.getElementById('notes-container')) {
    wsGlobal.offAnyUpdate(_handleWSUpdate);
    return;
  }

  if (msg.type === 'note_created') {
    const n = msg.note;
    if (
      n &&
      !n.is_archived &&
      !_search &&
      !_activeTag &&
      !_allNotes.some(x => x.id === n.id)
    ) {
      _allNotes.unshift(n);
      _totalCount++;
      _render();
      updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
    }
    return;
  }

  const idx = _allNotes.findIndex(n => n.id === msg.note_id);
  if (idx === -1) return;
  _allNotes[idx] = {
    ..._allNotes[idx],
    ai_status:         msg.ai_status,
    ai_error:          msg.ai_error,
    summary:           msg.summary,
    tags:              msg.tags,
    tags_with_emotions: msg.tags_with_emotions,
  };
  _render();
  updateEmotionTagTree(_allNotes, _activeTag, _onTagClick);
}
