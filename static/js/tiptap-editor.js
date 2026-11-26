import { Editor, Extension } from '../vendor/tiptap/@tiptap/core/dist/index.js'
import { t } from './i18n/index.js'
import { toast } from './components/toast.js'
import { promptDialog } from './components/dialog.js'
import { MAX_CONTENT_CHARS } from './config.js'
import StarterKit from '../vendor/tiptap/@tiptap/starter-kit/dist/index.js'
import Underline from '../vendor/tiptap/@tiptap/extension-underline/dist/index.js'
import Highlight from '../vendor/tiptap/@tiptap/extension-highlight/dist/index.js'
import Link from '../vendor/tiptap/@tiptap/extension-link/dist/index.js'
import TaskList from '../vendor/tiptap/@tiptap/extension-task-list/dist/index.js'
import TaskItem from '../vendor/tiptap/@tiptap/extension-task-item/dist/index.js'
import CharacterCount from '../vendor/tiptap/@tiptap/extension-character-count/dist/index.js'
import Placeholder from '../vendor/tiptap/@tiptap/extension-placeholder/dist/index.js'

// ─── Custom keyboard shortcuts ────────────────────────────────────────────────

function _toggleHeading(editor, level) {
  editor
    .chain()
    .focus()
    .command(({ state, tr, dispatch }) => {
      if (!dispatch) return true;
      const { $from } = state.selection;
      const range = $from.blockRange();
      if (!range) return true;
      const breakPositions = [];
      state.doc.nodesBetween(range.start, range.end, (node, pos) => {
        if (node.type.name === 'hardBreak') breakPositions.push(pos);
        return true;
      });
      if (!breakPositions.length) return true;
      for (const pos of breakPositions.reverse()) {
        tr.split(pos, 1);
        tr.delete(pos, pos + 1);
      }
      const caret = tr.mapping.map(state.selection.head, -1);
      tr.setSelection(state.selection.constructor.near(tr.doc.resolve(caret)));
      return true;
    })
    .toggleHeading({ level })
    .run();
}

const CustomKeys = Extension.create({
  name: 'clarixKeys',
  addKeyboardShortcuts() {
    return {
      'Mod-Shift-s': () => this.editor.commands.toggleStrike(),
      'Mod-Shift-h': () => _toggleHeading(this.editor, 1),
      'Mod-Alt-1':   () => _toggleHeading(this.editor, 1),
      'Mod-Alt-2':   () => _toggleHeading(this.editor, 2),
      'Mod-Alt-3':   () => _toggleHeading(this.editor, 3),
    }
  },
})

// ─── Toolbar definition ───────────────────────────────────────────────────────

function _buildToolbar() {
  return [
  { id: 'bold',      label: 'B',   xc: 'tt-b',  title: t('editor.bold'),            a: e => e.isActive('bold'),                   r: e => e.chain().focus().toggleBold().run() },
  { id: 'italic',    label: 'I',   xc: 'tt-i',  title: t('editor.italic'),              a: e => e.isActive('italic'),                 r: e => e.chain().focus().toggleItalic().run() },
  { id: 'underline', label: 'U',   xc: 'tt-u',  title: t('editor.underline'),        a: e => e.isActive('underline'),              r: e => e.chain().focus().toggleUnderline().run() },
  { id: 'strike',    label: 'S',   xc: 'tt-s',  title: t('editor.strike'),   a: e => e.isActive('strike'),                 r: e => e.chain().focus().toggleStrike().run() },
  { sep: true },
  { id: 'h1',        label: 'H1',  xc: '',      title: t('editor.h1'),    a: e => e.isActive('heading', { level: 1 }),  r: e => _toggleHeading(e, 1) },
  { id: 'h2',        label: 'H2',  xc: '',      title: t('editor.h2'),    a: e => e.isActive('heading', { level: 2 }),  r: e => _toggleHeading(e, 2) },
  { id: 'h3',        label: 'H3',  xc: '',      title: t('editor.h3'),    a: e => e.isActive('heading', { level: 3 }),  r: e => _toggleHeading(e, 3) },
  { sep: true },
  { id: 'bullet',    label: '•',   xc: '',      title: t('editor.bullet_list'),         a: e => e.isActive('bulletList'),             r: e => e.chain().focus().toggleBulletList().run() },
  { id: 'ordered',   label: '1.',  xc: '',      title: t('editor.ordered_list'),           a: e => e.isActive('orderedList'),            r: e => e.chain().focus().toggleOrderedList().run() },
  { id: 'task',      label: '☑',   xc: '',      title: t('editor.task_list'),                 a: e => e.isActive('taskList'),               r: e => e.chain().focus().toggleTaskList().run() },
  { sep: true },
  { id: 'quote',     label: '❝',   xc: '',      title: t('editor.quote'),                       a: e => e.isActive('blockquote'),             r: e => e.chain().focus().toggleBlockquote().run() },
  { id: 'highlight', label: 'HL',  xc: 'tt-hl', title: t('editor.highlight'),            a: e => e.isActive('highlight'),              r: e => e.chain().focus().toggleHighlight().run() },
  { id: 'link',      label: '🔗',  xc: '',      title: t('editor.link'),                       a: e => e.isActive('link'),                   r: _doLink },
  { id: 'hr',        label: '—',   xc: '',      title: t('editor.hr'),          a: () => false,                               r: e => e.chain().focus().setHorizontalRule().run() },
  ]
}
// ─── Link action ─────────────────────────────────────────────────────────────

async function _doLink(editor) {
  if (editor.isActive('link')) {
    editor.chain().focus().unsetLink().run()
    return
  }
  const prev = editor.getAttributes('link').href || ''
  const url = await promptDialog({ title: t('editor.link'), label: t('editor.link_prompt'), value: prev })
  if (url === null) return
  const trimmed = url.trim()
  if (!trimmed) { editor.chain().focus().unsetLink().run(); return }
  if (!/^(https?:\/\/|mailto:|\/)/i.test(trimmed)) { toast.error(t('editor.link_invalid')); return }
  editor.chain().focus().setLink({ href: trimmed }).run()
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function _toHTML(raw) {
  if (!raw) return ''
  const s = raw.trim()
  if (!s) return ''
  if (s.startsWith('<')) return s
  // Старые заметки в plain-text — конвертируем в HTML-абзацы
  const esc = x => x.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return s.split(/\n{2,}/).map(p => `<p>${esc(p).replace(/\n/g, '<br>')}</p>`).join('')
}

function _syncBtns(editor, btns) {
  for (const { el, item } of btns) {
    el.classList.toggle('is-active', item.a(editor))
  }
}

function _syncCount(editor, counterEl) {
  if (!counterEl) return
  try {
    const count = editor.storage.characterCount.characters()
    counterEl.classList.toggle('tiptap-counter--over', count > MAX_CONTENT_CHARS)
    counterEl.textContent = t('common.char_count_limit', { count, limit: MAX_CONTENT_CHARS })
  } catch { /* CharacterCount недоступен */ }
}

// ─── Public API ───────────────────────────────────────────────────────────────

export function createNoteEditor(wrapperEl, counterEl, initialContent = '') {
  const toolbar = wrapperEl.querySelector('.tiptap-toolbar')
  const mount   = wrapperEl.querySelector('.tiptap-mount')

  const btns = []
  for (const item of _buildToolbar()) {
    if (item.sep) {
      const sep = document.createElement('div')
      sep.className = 'tiptap-sep'
      toolbar.appendChild(sep)
      continue
    }
    const el = document.createElement('button')
    el.type = 'button'
    el.className = 'tiptap-btn' + (item.xc ? ' ' + item.xc : '')
    el.title = item.title
    el.setAttribute('aria-label', item.title)
    el.textContent = item.label
    toolbar.appendChild(el)
    btns.push({ el, item })
  }

  const editor = new Editor({
    element: mount,
    extensions: [
      StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: false, underline: false }),
      Underline,
      Highlight,
      Link.configure({ openOnClick: false, HTMLAttributes: { rel: 'noopener noreferrer', target: '_blank' } }),
      TaskList,
      TaskItem.configure({ nested: true }),
      CharacterCount,
      Placeholder.configure({ placeholder: t('editor.placeholder') }),
      CustomKeys,
    ],
    content: _toHTML(initialContent),
    onUpdate:          ({ editor }) => { _syncBtns(editor, btns); _syncCount(editor, counterEl) },
    onSelectionUpdate: ({ editor }) => { _syncBtns(editor, btns) },
    onFocus:           ({ editor }) => { _syncBtns(editor, btns) },
  })

  for (const { el, item } of btns) {
    el.addEventListener('mousedown', ev => {
      ev.preventDefault()
      item.r(editor, el)
    })
  }

  _syncCount(editor, counterEl)
  return editor
}
