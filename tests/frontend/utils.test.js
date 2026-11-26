import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  escapeHtml,
  escapeAttr,
  sanitizeCssColor,
  mixWithWhite,
  stripHtml,
  debounce,
} from '../../static/js/utils.js';

test('escapeHtml экранирует спецсимволы', () => {
  assert.equal(escapeHtml('<b class="x">&\'</b>'), '&lt;b class=&quot;x&quot;&gt;&amp;&#x27;&lt;/b&gt;');
});

test('escapeHtml терпит null/undefined', () => {
  assert.equal(escapeHtml(null), '');
  assert.equal(escapeHtml(undefined), '');
});

test('escapeAttr экранирует кавычки и угловые скобки', () => {
  assert.equal(escapeAttr('a"b\'c<d&e'), 'a&quot;b&#x27;c&lt;d&amp;e');
});

test('sanitizeCssColor пропускает только валидный #rrggbb', () => {
  assert.equal(sanitizeCssColor('#16A34a'), '#16A34a');
  assert.equal(sanitizeCssColor('#f00'), '#888888');
  assert.equal(sanitizeCssColor('red'), '#888888');
  assert.equal(sanitizeCssColor('#16a34azz'), '#888888');
  assert.equal(sanitizeCssColor(undefined), '#888888');
});

test('mixWithWhite смешивает цвет с белым', () => {
  // ratio=1 — чистый белый, ratio=0 — исходный цвет
  assert.equal(mixWithWhite('#000000', 1), 'rgb(255, 255, 255)');
  assert.equal(mixWithWhite('#000000', 0), 'rgb(0, 0, 0)');
  assert.equal(mixWithWhite('#000000', 0.5), 'rgb(128, 128, 128)');
});

test('stripHtml убирает теги и сжимает пробелы', () => {
  assert.equal(stripHtml('<p>привет</p>  <b>мир</b>'), 'привет мир');
  assert.equal(stripHtml(null), '');
});

test('debounce вызывает функцию один раз после тишины', async () => {
  let calls = 0;
  const bump = debounce(() => calls++, 20);
  bump();
  bump();
  bump();
  await new Promise(r => setTimeout(r, 60));
  assert.equal(calls, 1);
});
