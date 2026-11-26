import ru from './ru.js';
import en from './en.js';

const LOCALES = { ru, en };

const _storage = typeof localStorage !== 'undefined' ? localStorage : null;

let _locale = _storage?.getItem('clarix_locale')
  || (typeof navigator !== 'undefined' && navigator.language?.toLowerCase().startsWith('en') ? 'en' : 'ru');

function _isDebug() {
  try {
    return typeof localStorage !== 'undefined' && localStorage.getItem('clarix_debug') === '1';
  } catch {
    return false;
  }
}

function _applyDocumentLocale() {
  if (typeof document === 'undefined') return;
  document.documentElement.lang = _locale;
  document.title = t('app.title');
}

export function setLocale(code) {
  if (!LOCALES[code]) return;
  _locale = code;
  _storage?.setItem('clarix_locale', code);
  _applyDocumentLocale();
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('clarix:locale-changed'));
  }
}

export function getLocale() {
  return _locale;
}

export function setPageTitle(text) {
  document.title = `${text} · Clarix`;
}

export function t(key, params) {
  const dict = LOCALES[_locale] || ru;
  let str = dict[key] ?? ru[key];
  if (str === undefined) {
    if (_isDebug()) console.warn(`[i18n] missing key: ${key}`);
    return key;
  }
  if (params) {
    for (const [name, value] of Object.entries(params)) {
      str = str.replaceAll(`{${name}}`, String(value));
    }
  }
  return str;
}

export function tPlural(key, n, params = {}) {
  const dict = LOCALES[_locale] || ru;
  const forms = dict[`${key}_plural`] ?? ru[`${key}_plural`];
  if (!Array.isArray(forms)) return t(key, { ...params, n });
  let str = forms[_pluralIndex(_locale, n)];
  if (params) {
    for (const [name, value] of Object.entries(params)) {
      str = str.replaceAll(`{${name}}`, String(value));
    }
  }
  return str.replaceAll('{n}', String(n));
}

function _pluralIndex(locale, n) {
  if (locale === 'en') return n === 1 ? 0 : 1;
  // Славянские языки (ru/uk/be...): 1 форма / 2-4 / 5+
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return 0;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 1;
  return 2;
}

_applyDocumentLocale();
