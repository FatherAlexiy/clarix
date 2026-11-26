import { t } from '../i18n/index.js';

export function renderLoader(text = t('common.loading')) {
  return `<div class="loader"><div class="spinner"></div><span>${text}</span></div>`;
}
