import { api } from '../api.js';
import { renderLoader } from '../components/loader.js';
import { icon } from '../components/icons.js';
import { t, setPageTitle } from '../i18n/index.js';
import { formatDate, escapeHtml, escapeAttr, mixWithWhite, initTagGlow, sanitizeCssColor, renderNoteContent } from '../utils.js';

export function renderPublicNotePage({ token }) {
  setPageTitle(t('public.banner'));
  document.getElementById('app').innerHTML = `
    <div class="public-shell">
      <div class="public-banner">
        ${icon('globe')} ${t('public.banner')}
      </div>

      <header class="public-header">
        <a href="/login" class="logo">
          ${icon('logo')}
          Clarix
        </a>
      </header>

      <div class="public-content" id="public-container">
        ${renderLoader()}
      </div>
    </div>
  `;

  _loadNote(token);
}

function _renderTags(note) {
  const withEmotions = note.tags_with_emotions || [];
  const plain = note.tags || [];
  if (withEmotions.length > 0) {
    return withEmotions.map(item => {
      const safeColor = sanitizeCssColor(item.color);
      const textColor = mixWithWhite(safeColor, 0.7);
      return `<span class="tag tag-glow" data-color="${escapeAttr(safeColor)}"
        style="background-color:${safeColor}25;color:${textColor};border:1px solid ${safeColor}50">#${escapeHtml(item.tag)}</span>`;
    }).join('');
  }
  return plain.map(t => `<span class="tag">#${escapeHtml(t)}</span>`).join('');
}

async function _loadNote(token) {
  const container = document.getElementById('public-container');
  try {
    const note = await api.getPublicNote(token);
    const tags = note.tags || [];

    container.innerHTML = `
      <article>
        <header class="note-view-header">
          <h1 class="note-view-title">${escapeHtml(note.title || t('common.untitled'))}</h1>
          <div class="note-view-meta">
            <span>${formatDate(note.updated_at || note.created_at)}</span>
          </div>
        </header>

        <div class="note-view-content">${renderNoteContent(note.content)}</div>

        ${note.summary || tags.length > 0 ? `
          <div class="ai-block">
            <div class="ai-block-header">${icon('sparkles')} ${t('note.view.insight')}</div>
            ${note.summary ? `<p class="ai-block-summary">${escapeHtml(note.summary)}</p>` : ''}
            ${tags.length > 0 ? `
              <div class="ai-block-tags">
                ${_renderTags(note)}
              </div>
            ` : ''}
          </div>
        ` : ''}

        <div style="margin-top: 2.5rem; padding-top: 1.5rem; border-top: 1px solid var(--border); text-align: center;">
          <p style="margin-bottom: 1rem;">${t('public.cta_text')}</p>
          <a href="/register" class="btn btn-primary">${t('public.cta_button')}</a>
        </div>
      </article>
    `;

    initTagGlow();
  } catch (err) {
    if (err.status === 404) {
      document.querySelector('.public-banner')?.remove();
      container.innerHTML = `
        <div class="empty-state">
          <span class="empty-state-icon">${icon('file', 'icon-xl')}</span>
          <h3 class="empty-state-title">${t('public.not_found_title')}</h3>
          <p class="empty-state-text">${t('public.not_found_text')}</p>
          <a href="/login" class="btn btn-primary">${t('public.login_button')}</a>
        </div>
      `;
    } else {
      container.innerHTML = `<div class="alert alert-error">${t('common.load_failed', { message: escapeHtml(err.message) })}</div>`;
    }
  }
}
