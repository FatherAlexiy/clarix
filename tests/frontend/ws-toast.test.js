import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

// ─── Стабы DOM для toast-менеджера (в node нет DOM) ──────────────────────────

function makeStubElement() {
  const el = {
    id: '',
    className: '',
    textContent: '',
    innerHTML: '',
    isConnected: true,
    children: [],
    classList: {
      add() {},
      remove() {},
      toggle() {},
    },
    dataset: {},
    setAttribute() {},
    removeAttribute() {},
    appendChild() {},
    remove() {},
    addEventListener() {},
    removeEventListener() {},
    // Персистентный ребёнок по селектору: toast.show пишет текст в .toast-text
    querySelector(sel) {
      el._qcache = el._qcache || {};
      if (!el._qcache[sel]) el._qcache[sel] = makeStubElement();
      return el._qcache[sel];
    },
    querySelectorAll() {
      return [];
    },
  };
  return el;
}

const stubBody = makeStubElement();
const toastRoot = makeStubElement();
const appended = [];

globalThis.document = {
  documentElement: makeStubElement(),
  title: '',
  getElementById: id => (id === 'toast-root' ? toastRoot : null),
  createElement: () => makeStubElement(),
  body: stubBody,
  querySelectorAll: () => [],
  addEventListener() {},
  removeEventListener() {},
  visibilityState: 'visible',
  hasFocus: () => true,
};
globalThis.window = {
  matchMedia: () => ({ matches: false }),
  addEventListener() {},
  dispatchEvent() {},
};
globalThis.requestAnimationFrame = () => {};

// Таймауты dismiss не держат процесс: подменяем на мгновенные
globalThis.setTimeout = () => 0;

const { wsGlobal } = await import('../../static/js/ws-global.js');

beforeEach(() => {
  appended.length = 0;
  toastRoot.appendChild = el => appended.push(el);
});

// ─── Тесты ───────────────────────────────────────────────────────────────────

test('scheduleToast: done + теги → тост с названием заметки', () => {
  wsGlobal.scheduleToast({ ai_status: 'done', tags: ['a'], note_id: 'n1', note_title: 'Моя заметка' });

  assert.equal(appended.length, 1);
  assert.match(appended[0].className, /toast-success/);
  assert.match(appended[0].querySelector('.toast-text').textContent, /Моя заметка/);
});

test('scheduleToast: не-done статус → тоста нет', () => {
  wsGlobal.scheduleToast({ ai_status: 'processing', tags: ['a'], note_id: 'n1', note_title: 'T' });

  assert.equal(appended.length, 0);
});

test('scheduleToast: done без тегов → тоста нет', () => {
  wsGlobal.scheduleToast({ ai_status: 'done', tags: [], note_id: 'n2', note_title: 'T' });

  assert.equal(appended.length, 0);
});

test('scheduleToast: done без названия → общий текст тоста', () => {
  wsGlobal.scheduleToast({ ai_status: 'done', tags: ['a'], note_id: 'n3' });

  assert.equal(appended.length, 1);
  assert.match(appended[0].querySelector('.toast-text').textContent, /Заметка готова|Note is ready/);
});

test('update открытой заметки в фоновой вкладке → тост', () => {
  globalThis.document.hasFocus = () => false;
  const cb = () => {};
  wsGlobal.listen('n4', cb);
  try {
    wsGlobal._handle({ type: 'note_updated', ai_status: 'done', tags: ['a'], note_id: 'n4', note_title: 'T' });
    assert.equal(appended.length, 1);
  } finally {
    wsGlobal.unlisten('n4');
    globalThis.document.hasFocus = () => true;
  }
});

test('update открытой заметки на видимой вкладке → без тоста', () => {
  wsGlobal.listen('n5', () => {});
  try {
    wsGlobal._handle({ type: 'note_updated', ai_status: 'done', tags: ['a'], note_id: 'n5', note_title: 'T' });
    assert.equal(appended.length, 0);
  } finally {
    wsGlobal.unlisten('n5');
  }
});
