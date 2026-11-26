import { test } from 'node:test';
import assert from 'node:assert/strict';

import { setLocale, getLocale, t, tPlural } from '../../static/js/i18n/index.js';

test('setLocale переключает локаль и игнорирует неизвестные коды', () => {
  setLocale('en');
  assert.equal(getLocale(), 'en');
  setLocale('de');
  assert.equal(getLocale(), 'en'); // неизвестная локаль не применяется
  setLocale('ru');
  assert.equal(getLocale(), 'ru');
});

test('ru: три формы множественного числа', () => {
  setLocale('ru');
  assert.equal(tPlural('common.notes_count', 1), '1 заметка');
  assert.equal(tPlural('common.notes_count', 3), '3 заметки');
  assert.equal(tPlural('common.notes_count', 5), '5 заметок');
});

test('ru: граничные правила (11-14 → 3-я форма)', () => {
  setLocale('ru');
  assert.equal(tPlural('common.notes_count', 11), '11 заметок');
  assert.equal(tPlural('common.notes_count', 14), '14 заметок');
  assert.equal(tPlural('common.notes_count', 21), '21 заметка');
  assert.equal(tPlural('common.notes_count', 22), '22 заметки');
});

test('en: две формы', () => {
  setLocale('en');
  assert.equal(tPlural('common.notes_count', 1), '1 note');
  assert.equal(tPlural('common.notes_count', 2), '2 notes');
  assert.equal(tPlural('common.notes_count', 0), '0 notes');
});

test('t подставляет параметры', () => {
  setLocale('ru');
  assert.equal(t('common.char_count_limit', { count: 12, limit: 50000 }), 'Символов: 12 / 50000');
});

test('t для отсутствующего ключа возвращает сам ключ', () => {
  setLocale('en');
  assert.equal(t('nonexistent.key'), 'nonexistent.key');
});

// ─── Мёртвые ключи: каждый ключ словаря должен использоваться в коде ──────────

import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

import ruDict from '../../static/js/i18n/ru.js';

// Ключи подставляются динамически (t(`shell.emotion_${key}`) в shell.js)
const DYNAMIC_PREFIXES = ['shell.emotion_'];

function collectSource(dir) {
  let out = '';
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (name === 'ru.js' || name === 'en.js') continue;
    let isDir = false;
    try {
      readdirSync(full);
      isDir = true;
    } catch { /* не каталог */ }
    if (isDir) {
      out += collectSource(full);
      continue;
    }
    out += readFileSync(full, 'utf-8');
  }
  return out;
}

test('в i18n-словаре нет неиспользуемых ключей', () => {
  const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'static', 'js');
  const source = collectSource(root);

  // tPlural('common.notes_count', n) использует базу ключа «{key}_plural»
  const base = key => key.replace(/_plural$/, '');
  const unused = Object.keys(ruDict).filter(
    key =>
      !DYNAMIC_PREFIXES.some(p => key.startsWith(p)) &&
      !source.includes(`'${base(key)}'`) &&
      !source.includes(`"${base(key)}"`)
  );

  assert.deepEqual(unused, [], 'мёртвые ключи в ru.js — удалите их');
});

