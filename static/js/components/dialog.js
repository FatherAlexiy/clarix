import { icon } from './icons.js';
import { t } from '../i18n/index.js';
import { escapeAttr } from '../utils.js';

// Перехватывает Tab внутри модалки
export function trapFocus(modalEl, initialEl = null) {
  const prev = document.activeElement;
  const focusables = () =>
    [...modalEl.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
      .filter(el => !el.disabled);

  (initialEl || focusables()[0] || modalEl).focus();

  const onKey = e => {
    if (e.key !== 'Tab') return;
    const list = focusables();
    if (!list.length) return;
    const first = list[0];
    const last = list[list.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };
  document.addEventListener('keydown', onKey);

  return () => {
    document.removeEventListener('keydown', onKey);
    if (prev && prev.isConnected) prev.focus();
  };
}

function _build({ title, bodyHTML, footerHTML }) {
  const root = document.createElement('div');
  root.className = 'modal-overlay';
  root.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <div class="modal-header">
        <h3 class="modal-title" id="dialog-title">${title}</h3>
        <button type="button" class="btn btn-ghost btn-icon" data-close aria-label="${t('common.close')}">
          ${icon('x')}
        </button>
      </div>
      <div class="modal-body">${bodyHTML}</div>
      <div class="modal-footer">${footerHTML}</div>
    </div>
  `;
  document.body.appendChild(root);
  return root;
}

/**
 * Модалка подтверждения: resolve(true) при подтверждении, false при отмене.
 * text — готовый HTML (вызывающий код экранирует данные).
 */
export function confirmDialog({ title, text, confirmLabel = t('dialog.ok'), danger = true }) {
  return new Promise(resolve => {
    const root = _build({
      title,
      bodyHTML: `<p>${text}</p>`,
      footerHTML: `
        <button type="button" class="btn btn-secondary" data-cancel>${t('common.cancel')}</button>
        <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-confirm>${confirmLabel}</button>
      `,
    });
    const modal = root.querySelector('.modal');
    const restoreFocus = trapFocus(modal, root.querySelector('[data-confirm]'));
    const close = result => {
      document.removeEventListener('keydown', onKey);
      restoreFocus();
      root.remove();
      resolve(result);
    };
    const onKey = e => {
      if (e.key === 'Escape') close(false);
    };
    document.addEventListener('keydown', onKey);
    root.addEventListener('click', e => {
      if (e.target === root || e.target.closest('[data-close]') || e.target.closest('[data-cancel]')) close(false);
      else if (e.target.closest('[data-confirm]')) close(true);
    });
  });
}

/** Модалка ввода: resolve(строка) при подтверждении, null при отмене. */
export function promptDialog({ title, label, value = '', confirmLabel = t('dialog.ok') }) {
  return new Promise(resolve => {
    const root = _build({
      title,
      bodyHTML: `
        <label class="form-label" for="dialog-input">${label}</label>
        <input id="dialog-input" type="text" class="form-input" value="${escapeAttr(value)}">
      `,
      footerHTML: `
        <button type="button" class="btn btn-secondary" data-cancel>${t('common.cancel')}</button>
        <button type="button" class="btn btn-primary" data-confirm>${confirmLabel}</button>
      `,
    });
    const modal = root.querySelector('.modal');
    const input = root.querySelector('#dialog-input');
    const restoreFocus = trapFocus(modal, input);
    const close = result => {
      document.removeEventListener('keydown', onKey);
      restoreFocus();
      root.remove();
      resolve(result);
    };
    const onKey = e => {
      if (e.key === 'Escape') close(null);
      if (e.key === 'Enter' && document.activeElement === input) {
        e.preventDefault();
        close(input.value);
      }
    };
    document.addEventListener('keydown', onKey);
    root.addEventListener('click', e => {
      if (e.target === root || e.target.closest('[data-close]') || e.target.closest('[data-cancel]')) close(null);
      else if (e.target.closest('[data-confirm]')) close(input.value);
    });
  });
}
