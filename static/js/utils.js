import { t, getLocale } from './i18n/index.js';
import DOMPurify from '../vendor/dompurify/purify.es.mjs';

export function formatDate(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return t('common.invalid_date');
  const now  = new Date();
  const diff = now - date;

  if (diff < 60_000)        return t('time.just_now');
  if (diff < 3_600_000)     return t('time.minutes_ago', { n: Math.floor(diff / 60_000) });
  if (diff < 86_400_000)    return t('time.hours_ago', { n: Math.floor(diff / 3_600_000) });
  if (diff < 604_800_000)   return t('time.days_ago', { n: Math.floor(diff / 86_400_000) });

  return date.toLocaleDateString(getLocale() === 'en' ? 'en-US' : 'ru-RU', {
    day: 'numeric',
    month: 'short',
    year: date.getFullYear() !== now.getFullYear() ? 'numeric' : undefined
  });
}

export function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

export function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#x27;');
}

export function escapeAttr(str) {
  return escapeHtml(str);
}

export async function copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch { ok = false; }
    ta.remove();
    return ok;
  }
}

export function sanitizeCssColor(str) {
  return /^#[0-9A-Fa-f]{6}$/.test(str) ? str : '#888888';
}

export function truncate(str, len) {
  if (!str) return '';
  return str.length > len ? str.slice(0, len).trimEnd() + '…' : str;
}

export function mixWithWhite(hex, ratio) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgb(${Math.round(r + (255 - r) * ratio)}, ${Math.round(g + (255 - g) * ratio)}, ${Math.round(b + (255 - b) * ratio)})`;
}

const _PURIFY_CFG = {
  ADD_TAGS: ['input'],
  ADD_ATTR: ['data-type', 'data-checked', 'type', 'checked', 'disabled'],
}

let _hookInstalled = false
function _installTargetBlankHook() {
  if (_hookInstalled) return
  _hookInstalled = true
  DOMPurify.addHook('afterSanitizeAttributes', node => {
    if (node.tagName === 'A' && node.hasAttribute('href')) {
      node.setAttribute('target', '_blank')
      node.setAttribute('rel', 'noopener noreferrer')
    }
  })
}

export function renderNoteContent(raw) {
  if (!raw) return ''
  const s = raw.trim()
  if (!s) return ''
  _installTargetBlankHook()
  // HTML-контент (из TipTap) — чистим и рендерим
  if (s.startsWith('<')) return DOMPurify.sanitize(s, _PURIFY_CFG)
  // Legacy plain-text: экранируем спецсимволы ДО sanitize, чтобы < > & не ломали разметку
  return `<span style="white-space:pre-wrap">${DOMPurify.sanitize(escapeHtml(s))}</span>`
}

export function stripHtml(str) {
  return String(str ?? '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
}

if (typeof document !== 'undefined') {
  setInterval(() => {
    document.querySelectorAll('[data-relative-date]').forEach(el => {
      el.textContent = formatDate(el.dataset.relativeDate);
    });
  }, 30_000);
}

// Применяет ui_preferences (theme) к документу; вызывается на boot и из «Настроек»
export function applyUiPreferences(prefs = {}) {
  if (typeof document === 'undefined') return;
  document.documentElement.dataset.theme = prefs.theme === 'light' ? 'light' : 'dark';
}

const _DIRS = [
  [0, -1], [0.7, -0.7], [1, 0], [0.7, 0.7],
  [0, 1],  [-0.7, 0.7], [-1, 0], [-0.7, -0.7],
];

export function initTagGlow() {
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('.tag-glow[data-color]').forEach((el, i) => {
    const hex = el.dataset.color;
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);

    const seed = i * 2.3999632 + Math.random() * 0.4;

    const oscs = _DIRS.map(([dx, dy], j) => ({
      dx, dy,
      f1:    0.38 + Math.abs(Math.sin(seed + j))       * 0.28,
      f2:    0.65 + Math.abs(Math.cos(seed + j * 1.4)) * 0.32,
      phase: seed  + j * 0.7854, // 45° steps
    }));

    const t0 = performance.now() - seed * 900;

    function frame(now) {
      if (!el.isConnected) return;
      const t = (now - t0) / 1000;

      const shadows = oscs.map(({ dx, dy, f1, f2, phase }) => {
        const v = Math.sin(t * f1 + phase) * Math.cos(t * f2 + phase * 0.6);
        const intensity = (v + 1) / 2;             // 0..1
        const blur   = 3  + intensity * 8;          // 3..11 px
        const spread = intensity * 1.2;             // 0..1.2 px
        const alpha  = 0.04 + intensity * 0.32;     // subtle
        const ox     = dx * (0.5 + intensity * 2);
        const oy     = dy * (0.5 + intensity * 2);
        return `${ox.toFixed(1)}px ${oy.toFixed(1)}px ${blur.toFixed(1)}px ${spread.toFixed(1)}px rgba(${r},${g},${b},${alpha.toFixed(2)})`;
      });

      el.style.boxShadow = shadows.join(',');
      requestAnimationFrame(frame);
    }

    requestAnimationFrame(frame);
  });
}
