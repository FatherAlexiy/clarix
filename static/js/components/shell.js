import { icon } from './icons.js';
import { auth } from '../auth.js';
import { router } from '../spa-router.js';
import { api } from '../api.js';
import { escapeHtml, escapeAttr } from '../utils.js';
import { t } from '../i18n/index.js';

export const SETTINGS_TABS = [
  { key: 'profile',    icon: 'user',     i18n: 'settings.profile' },
  { key: 'appearance', icon: 'sparkles', i18n: 'settings.appearance_tab' },
  { key: 'language',   icon: 'globe',    i18n: 'settings.language' },
  { key: 'security',   icon: 'settings', i18n: 'settings.security' },
  { key: 'limits',     icon: 'file',     i18n: 'settings.limits' },
];

// ─── Emotion definitions ──────────────────────────────────────────────────────

const EMOTIONS = [
  { key: 'positive',      color: '#16a34a', delay: '0s'   },
  { key: 'negative',      color: '#dc2626', delay: '0.5s' },
  { key: 'neutral',       color: '#3b82f6', delay: '1s'   },
  { key: 'philosophical', color: '#9333ea', delay: '1.5s' },
];

// Живёт между ре-рендерами; null = ещё не инициализировано
let _expandedEmotions = null;

function _hexToRgba(hex, alpha) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

// ─── App shell (authenticated pages) ─────────────────────────────────────────

export function renderShell({ mainHTML = '', isArchive = false, activeSection = null, showTagTreeHint = true, settingsTab = null } = {}) {
  const user = auth.getUser();
  const section = activeSection ?? (isArchive ? 'archive' : 'notes');

  const sidebarContent = settingsTab !== null
    ? `
      <nav class="sidebar-settings-nav" aria-label="${t('settings.title')}">
        ${SETTINGS_TABS.map(({ key, icon: tabIcon, i18n }) => `
          <button
            class="sidebar-item sidebar-settings-tab${key === settingsTab ? ' active' : ''}"
            data-settings-tab="${key}"
          >
            ${icon(tabIcon)}
            ${t(i18n)}
          </button>
        `).join('')}
      </nav>
      <div class="sidebar-spacer"></div>
      <div class="sidebar-footer">
        <div class="sidebar-user" title="${escapeAttr(user?.email ?? '')}">
          ${icon('user')}
          <span class="sidebar-user-email">${escapeHtml(user?.email ?? '')}</span>
        </div>
        <a href="/notes" class="sidebar-item sidebar-item-muted">
          ${icon('notes')}
          ${t('shell.back_to_notes')}
        </a>
        <button class="sidebar-item sidebar-item-danger" id="sidebar-logout" aria-label="${t('shell.logout')}">
          ${icon('logout')}
          ${t('shell.logout')}
        </button>
      </div>
    `
    : `
      <nav class="sidebar-nav" aria-label="${t('shell.all_notes')} / ${t('shell.archive')}">
        <a href="/notes" class="sidebar-item ${section === 'notes' ? 'active' : ''}" id="sidebar-all">
          ${icon('notes')}
          ${t('shell.all_notes')}
        </a>
        <a href="/archive" class="sidebar-item ${section === 'archive' ? 'active' : ''}" id="sidebar-archive">
          ${icon('archive')}
          ${t('shell.archive')}
        </a>
      </nav>

      <div class="sidebar-divider"></div>

      <div class="sidebar-emotion-tree" id="sidebar-emotion-tree">
        ${showTagTreeHint ? `<span class="sidebar-hint">${t('common.loading')}</span>` : ''}
      </div>

      <div class="sidebar-spacer"></div>

      <div class="sidebar-footer">
        <div class="sidebar-user" title="${escapeAttr(user?.email ?? '')}">
          ${icon('user')}
          <span class="sidebar-user-email">${escapeHtml(user?.email ?? '')}</span>
        </div>
        <a href="/settings" class="sidebar-item sidebar-item-muted ${section === 'settings' ? 'active' : ''}" id="sidebar-settings">
          ${icon('settings')}
          ${t('shell.settings')}
        </a>
        <button class="sidebar-item sidebar-item-danger" id="sidebar-logout" aria-label="${t('shell.logout')}">
          ${icon('logout')}
          ${t('shell.logout')}
        </button>
      </div>
    `;

  return `
    <div class="app-shell">
      <header class="app-header">
        <a href="/notes" class="logo">
          ${icon('logo')}
          Clarix
        </a>

        <div class="header-search-wrap">
          ${icon('search')}
          <input
            id="header-search"
            type="search"
            class="header-search-input"
            placeholder="${t('common.search_placeholder')}"
            autocomplete="off"
            spellcheck="false"
            aria-label="${t('shell.search_aria')}"
          >
        </div>

        <div class="header-actions">
          <a href="/notes/create" class="btn btn-primary btn-sm">
            ${icon('plus')}
            ${t('shell.create')}
          </a>
        </div>
      </header>

      <div class="app-body">
        <aside class="app-sidebar" id="app-sidebar">
          ${sidebarContent}
        </aside>

        <main class="app-main" id="app-main">
          ${mainHTML}
        </main>
      </div>
    </div>
  `;
}

// ─── Init shell event listeners ───────────────────────────────────────────────

export function initShell(settingsTab = null) {
  document.getElementById('sidebar-logout')?.addEventListener('click', async () => {
    await auth.logout();
    router.navigate('/login');
  });

  if (settingsTab === null) {
    ['sidebar-all', 'sidebar-archive'].forEach(id => {
      document.getElementById(id)?.addEventListener('click', () => {
        sessionStorage.removeItem('clarix_notes_state');
      });
    });

    if (location.pathname !== '/notes' && location.pathname !== '/archive') {
      document.getElementById('header-search')?.addEventListener('keydown', e => {
        if (e.key === 'Enter') {
          const q = e.target.value.trim();
          if (q) sessionStorage.setItem('clarix_search', q);
          router.navigate('/notes');
        }
      });
    }
  }
}

// ─── Emotion-tag tree ─────────────────────────────────────────────────────────

export function updateEmotionTagTree(notes, activeTag, onTagClick) {
  const container = document.getElementById('sidebar-emotion-tree');
  if (!container) return;

  const emoData = {};
  EMOTIONS.forEach(e => { emoData[e.key] = { noteSet: new Set(), tagMap: {} }; });

  (notes || []).forEach((note, idx) => {
    const seenKey = new Set();
    (note.tags_with_emotions || []).forEach(({ tag, emotion }) => {
      const d = emoData[emotion];
      if (!d) return;
      d.noteSet.add(note.id);
      const k = `${emotion}\x00${tag}`;
      if (seenKey.has(k)) return;
      seenKey.add(k);
      if (!d.tagMap[tag]) d.tagMap[tag] = { count: 0, firstSeen: idx };
      d.tagMap[tag].count++;
    });
  });

  const groups = EMOTIONS.map(({ key, color, delay }) => {
    const d = emoData[key];
    const label = t(`shell.emotion_${key}`);
    const tags = Object.entries(d.tagMap)
      .map(([tag, { count, firstSeen }]) => ({ tag, count, firstSeen }))
      .sort((a, b) => b.count - a.count || a.firstSeen - b.firstSeen);
    return { key, label, color, delay, tags };
  });

  if (_expandedEmotions === null) {
    const saved = auth.getUser()?.ui_preferences?.tag_groups ?? {};
    _expandedEmotions = new Set(EMOTIONS.filter(e => saved[e.key] === true).map(e => e.key));
  }

  container.innerHTML = groups.map(({ key, label, color, delay, tags }) => {
    const expanded = _expandedEmotions.has(key);
    const hoverBg  = _hexToRgba(color, 0.12);
    const activeBg = _hexToRgba(color, 0.22);
    return `
      <div class="emo-group">
        <button class="emo-header" data-emotion="${key}" aria-expanded="${expanded}" aria-label="${escapeAttr(label)} (${tags.length})">
          <span class="emo-dot" style="background:${color};box-shadow:0 0 6px ${color};animation-delay:${delay}"></span>
          <span class="emo-label">${label}</span>
          <span class="emo-count">(${tags.length})</span>
          <span class="emo-arrow" aria-hidden="true">${expanded ? '▼' : '▶'}</span>
        </button>
        <div class="emo-tags${expanded ? ' expanded' : ''}">
          ${tags.map(({ tag, count }) => `
            <button
              class="emo-tag-btn${tag === activeTag ? ' active' : ''}"
              data-tag="${escapeAttr(tag)}"
              style="--emo-hover-bg:${hoverBg};--emo-active-bg:${activeBg}"
              aria-pressed="${tag === activeTag}"
              aria-label="#${escapeHtml(tag)} (${count})"
            >
              <span class="emo-tag-name">#${escapeHtml(tag)}</span>
              <span class="emo-tag-count">${count}</span>
            </button>
          `).join('')}
        </div>
      </div>
    `;
  }).join('');

  container.querySelectorAll('.emo-header').forEach(btn => {
    btn.addEventListener('click', () => {
      const emotion = btn.dataset.emotion;
      if (_expandedEmotions.has(emotion)) {
        _expandedEmotions.delete(emotion);
      } else {
        _expandedEmotions.add(emotion);
      }
      const expanded = _expandedEmotions.has(emotion);
      btn.querySelector('.emo-arrow').textContent = expanded ? '▼' : '▶';
      btn.setAttribute('aria-expanded', expanded);
      btn.nextElementSibling.classList.toggle('expanded', expanded);
      _persistExpandedEmotions();
    });
  });

  container.querySelectorAll('.emo-tag-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const t = btn.dataset.tag;
      onTagClick(t === activeTag ? null : t);
    });
  });

  const allBtn = document.getElementById('sidebar-all');
  if (allBtn && !document.getElementById('sidebar-archive')?.classList.contains('active')) {
    allBtn.classList.toggle('active', !activeTag);
  }
}

function _persistExpandedEmotions() {
  const prefs = { ...(auth.getUser()?.ui_preferences ?? {}) };
  prefs.tag_groups = Object.fromEntries(
    EMOTIONS.map(({ key }) => [key, _expandedEmotions.has(key)])
  );
  auth.updateUser({ ui_preferences: prefs });
  api.updateUiPreferences(prefs).catch(() => { /* состояние повторно синхронизируется при загрузке */ });
}
