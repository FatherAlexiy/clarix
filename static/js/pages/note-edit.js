import { api } from '../api.js';
import { router } from '../spa-router.js';
import { renderShell, initShell, updateEmotionTagTree } from '../components/shell.js';
import { renderLoader } from '../components/loader.js';
import { toast } from '../components/toast.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';
import { escapeHtml, escapeAttr } from '../utils.js';
import { createNoteEditor } from '../tiptap-editor.js';
import { MAX_TITLE_LENGTH, MAX_CONTENT_CHARS } from '../config.js';

let _fromArchive = false;
let _editor      = null;

export function renderNoteEditPage({ id }) {
  _fromArchive = sessionStorage.getItem('clarix_note_origin') === 'archive';
  if (_editor) { _editor.destroy(); _editor = null; }

  setPageTitle(t('note.form.edit_title'));
  document.getElementById('app').innerHTML = renderShell({
    isArchive: _fromArchive,
    mainHTML: `<div id="edit-container" class="page-inner">${renderLoader()}</div>`
  });

  initShell();
  _loadAndRender(id);
}

async function _loadAndRender(id) {
  const container = document.getElementById('edit-container');
  try {
    const note = await api.getNote(id);
    updateEmotionTagTree([note], null, () => {});
    _renderForm(note);
  } catch (err) {
    container.innerHTML = err.status === 404
      ? `
        <div class="empty-state">
          <span class="empty-state-icon">${icon('file', 'icon-xl')}</span>
          <h3 class="empty-state-title">${t('note.view.not_found_title')}</h3>
          <a href="/notes" class="btn btn-primary">${t('note.view.to_notes')}</a>
        </div>
      `
      : `<div class="alert alert-error">${t('common.load_failed', { message: escapeHtml(err.message) })}</div>`;
  }
}

function _renderForm(note) {
  if (_editor) { _editor.destroy(); _editor = null; }

  const container = document.getElementById('edit-container');
  container.innerHTML = `
    <div class="note-form-header">
      <button class="btn btn-ghost btn-sm" id="back-btn">
        ${icon('back')} ${t('common.back')}
      </button>
      <h2>${t('note.form.edit_title')}</h2>
    </div>

    <form id="note-form" class="note-form" novalidate>
      <div id="form-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>

      <div class="form-group">
        <label class="form-label" for="title">${t('note.form.title_label')}</label>
        <input
          id="title"
          type="text"
          class="form-input"
          value="${escapeAttr(note.title || '')}"
          placeholder="${t('note.form.title_placeholder')}"
          required
          autofocus
          maxlength="${MAX_TITLE_LENGTH}"
        >
      </div>

      <div class="form-group">
        <label class="form-label">${t('note.form.content_label')}</label>
        <div class="tiptap-wrapper" id="tiptap-wrapper">
          <div class="tiptap-toolbar" role="toolbar" aria-label="${t('note.form.content_label')}"></div>
          <div class="tiptap-mount"></div>
        </div>
        <div class="tiptap-counter" id="tiptap-counter" aria-live="polite">${t('common.char_count', { count: 0 })}</div>
      </div>

      <div class="note-form-actions">
        <button type="submit" class="btn btn-primary" id="submit-btn">
          ${icon('check')} ${t('common.save')}
        </button>
        <button type="button" class="btn btn-secondary" id="cancel-btn">${t('common.cancel')}</button>
      </div>
    </form>
  `;

  _editor = createNoteEditor(
    document.getElementById('tiptap-wrapper'),
    document.getElementById('tiptap-counter'),
    note.content || ''
  );

  document.getElementById('back-btn')?.addEventListener('click', () => {
    if (history.length > 1) history.back();
    else router.navigate(_fromArchive ? '/archive' : '/notes');
  });
  document.getElementById('cancel-btn')?.addEventListener('click', () => {
    if (history.length > 1) history.back();
    else router.navigate(_fromArchive ? '/archive' : '/notes');
  });

  const form      = document.getElementById('note-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const title   = document.getElementById('title').value.trim();
    const content = _editor.getHTML();

    if (!title)          { showError(t('note.form.title_required')); return; }
    if (_editor.isEmpty) { showError(t('note.form.content_required_edit')); return; }
    if (_editor.storage.characterCount.characters() > MAX_CONTENT_CHARS) {
      showError(t('note.form.content_too_long', { limit: MAX_CONTENT_CHARS }));
      return;
    }

    setLoading(true);
    errorEl.classList.add('hidden');

    try {
      await api.updateNote(note.id, { title, content });
      toast.success(t('note.form.saved'));
      router.navigate(`/notes/${note.id}`);
    } catch (err) {
      showError(err.message || t('note.form.save_failed'));
      setLoading(false);
    }
  });

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.innerHTML = on ? t('common.saving') : `${icon('check')} ${t('common.save')}`;
  }
}
