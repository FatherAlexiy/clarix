import { api } from '../api.js';
import { router } from '../spa-router.js';
import { renderShell, initShell } from '../components/shell.js';
import { toast } from '../components/toast.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';
import { createNoteEditor } from '../tiptap-editor.js';

let _editor = null;

export function renderNoteCreatePage() {
  setPageTitle(t('note.form.create_title'));
  if (_editor) { _editor.destroy(); _editor = null; }

  document.getElementById('app').innerHTML = renderShell({
    showTagTreeHint: false,
    mainHTML: `
      <div class="page-inner">
        <div class="note-form-header">
          <a href="/notes" class="btn btn-ghost btn-sm">
            ${icon('back')} ${t('common.back')}
          </a>
          <h2>${t('note.form.create_title')}</h2>
        </div>

        <form id="note-form" class="note-form" novalidate>
          <div id="form-error" class="alert alert-error hidden" role="alert" aria-live="assertive"></div>

          <div class="form-group">
            <label class="form-label" for="title">${t('note.form.title_label')}</label>
            <input
              id="title"
              type="text"
              class="form-input"
              placeholder="${t('note.form.title_placeholder')}"
              autofocus
              required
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
              ${icon('plus')} ${t('note.form.create')}
            </button>
            <a href="/notes" class="btn btn-secondary">${t('common.cancel')}</a>
          </div>
        </form>
      </div>
    `
  });

  initShell();

  _editor = createNoteEditor(
    document.getElementById('tiptap-wrapper'),
    document.getElementById('tiptap-counter'),
    ''
  );

  const form      = document.getElementById('note-form');
  const errorEl   = document.getElementById('form-error');
  const submitBtn = document.getElementById('submit-btn');

  form.addEventListener('submit', async e => {
    e.preventDefault();

    const title   = document.getElementById('title').value.trim();
    const content = _editor.getHTML();

    if (!title)          { showError(t('note.form.title_required')); return; }
    if (_editor.isEmpty) { showError(t('note.form.content_required_create')); return; }

    setLoading(true);
    errorEl.classList.add('hidden');

    try {
      const note = await api.createNote(title, content);
      toast.success(t('note.form.created'));
      router.replace(`/notes/${note.id}`);
    } catch (err) {
      showError(err.message || t('note.form.create_failed'));
      setLoading(false);
    }
  });

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.classList.remove('hidden');
  }

  function setLoading(on) {
    submitBtn.disabled = on;
    submitBtn.innerHTML = on
      ? t('note.form.creating')
      : `${icon('plus')} ${t('note.form.create')}`;
  }
}
