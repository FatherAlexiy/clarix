import { icon } from './icons.js';
import { TOAST_MAX_STACK } from '../config.js';

const TYPE_ICONS = {
  success: 'check',
  error: 'x',
  info: 'sparkles',
};

class ToastManager {
  _root() {
    let el = document.getElementById('toast-root');
    if (!el) {
      el = document.createElement('div');
      el.id = 'toast-root';
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      document.body.appendChild(el);
    }
    return el;
  }

  show(message, type = 'info', duration = 3500) {
    const root = this._root();
    while (root.children.length >= TOAST_MAX_STACK) {
      root.firstElementChild.remove();
    }
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    if (type === 'error') {
      el.setAttribute('role', 'alert');
    }
    el.innerHTML = `
      <span class="toast-icon">${icon(TYPE_ICONS[type] || 'info')}</span>
      <span class="toast-text"></span>
    `;
    el.querySelector('.toast-text').textContent = message;

    const dismiss = () => {
      el.classList.remove('toast-show');
      el.addEventListener('transitionend', () => el.remove(), { once: true });
      setTimeout(() => el.isConnected && el.remove(), 400);
    };

    el.addEventListener('click', dismiss);
    root.appendChild(el);
    requestAnimationFrame(() => el.classList.add('toast-show'));
    setTimeout(dismiss, duration);
  }

  success(msg, dur)  { this.show(msg, 'success', dur); }
  error(msg)         { this.show(msg, 'error', 5000); }
  info(msg, dur)     { this.show(msg, 'info', dur); }
}

export const toast = new ToastManager();
