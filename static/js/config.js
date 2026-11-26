export const API_BASE = '';

// Должно совпадать с PAGE_SIZE пагинации DRF (settings.API_PAGE_SIZE)
export const NOTES_PAGE_SIZE = 20;

// Клиентские лимиты полей
export const MAX_TITLE_LENGTH = 255;
export const MAX_CONTENT_CHARS = 50_000;

// UI-константы
export const SEARCH_DEBOUNCE_MS = 350;
export const MIN_SEARCH_LENGTH = 2; // короче — не ходим на бэк
export const NOTES_POLL_MS = 3000;
export const PREVIEW_MAX_CHARS = 130;
export const WS_PING_INTERVAL_MS = 25_000;
export const TOAST_MAX_STACK = 4;

// Флаг отладки: console-вывод ws-global/i18n только при ?debug или localStorage
export function isDebug() {
  try {
    return (
      localStorage.getItem('clarix_debug') === '1' ||
      new URLSearchParams(location.search).has('debug')
    );
  } catch {
    return false;
  }
}
