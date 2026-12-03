import { formatDate, escapeHtml, escapeAttr, truncate, mixWithWhite, sanitizeCssColor, stripHtml } from '../utils.js';
import { t } from '../i18n/index.js';
import { icon } from './icons.js';
import { PREVIEW_MAX_CHARS } from '../config.js';

function _aiBadge(status) {
  if (status === 'processing' || status === 'pending') {
    return { label: `<span class="ai-badge-dot"></span>${t('card.ai_processing')}`, cls: 'ai-active' };
  }
  if (status === 'failed') return { label: `✕ ${t('card.ai_failed')}`, cls: 'ai-failed' };
  return null;
}

function _cardTags(note) {
  const withEmotions = (note.tags_with_emotions || []).slice(0, 3);
  const plain = (note.tags || []).slice(0, 3);
  if (withEmotions.length > 0) {
    return withEmotions.map(item => {
      const safeColor = sanitizeCssColor(item.color);
      const textColor = mixWithWhite(safeColor, 0.7);
      return `<span class="tag tag-glow" data-color="${escapeAttr(safeColor)}"
        style="background-color:${safeColor}25;color:${textColor};border:1px solid ${safeColor}50">#${escapeHtml(item.tag)}</span>`;
    }).join('');
  }
  return plain.map(tag => `<span class="tag">#${escapeHtml(tag)}</span>`).join('');
}

export function renderNoteCard(note, { isArchived = false } = {}) {
  const preview = truncate(stripHtml(note.content), PREVIEW_MAX_CHARS);
  const tags    = (note.tags || []).slice(0, 3);
  const ai      = _aiBadge(note.ai_status);
  const date    = formatDate(note.updated_at || note.created_at);

  const actions = isArchived
    ? `<div class="note-card-actions note-card-actions--visible">
        <button class="note-card-action-btn note-card-unarchive-btn" data-id="${escapeAttr(note.id)}" title="${t('card.restore_title')}" aria-label="${t('card.restore_title')}">
          ${icon('restore')}
        </button>
        <button class="note-card-action-btn note-card-delete-btn" data-id="${escapeAttr(note.id)}" title="${t('card.delete_title')}" aria-label="${t('card.delete_title')}">
          ${icon('trash')}
        </button>
      </div>`
    : `<div class="note-card-actions">
        <button class="note-card-action-btn note-card-archive-btn" data-id="${escapeAttr(note.id)}" title="${t('card.archive_title')}" aria-label="${t('card.archive_title')}">
          ${icon('archive')}
        </button>
        <button class="note-card-action-btn note-card-edit-btn" data-id="${escapeAttr(note.id)}" title="${t('card.edit_title')}" aria-label="${t('card.edit_title')}">
          ${icon('edit')}
        </button>
      </div>`;

  return `
    <article
      class="card card-hover note-card${isArchived ? ' note-card--archived' : ''}"
      data-id="${escapeAttr(note.id)}"
      tabindex="0"
      role="button"
      aria-label="${escapeAttr(note.title || t('common.untitled'))}"
    >
      ${actions}
      <div class="note-card-body">
        <h3 class="note-card-title">${escapeHtml(note.title || t('common.untitled'))}</h3>

        <p class="note-card-preview">${
          preview
            ? escapeHtml(preview)
            : `<em style="color:var(--text-muted)">${t('card.empty')}</em>`
        }</p>

        ${(tags.length > 0 || ai) ? `
          <div class="note-card-tags">
            ${tags.length > 0 ? _cardTags(note) : ''}
            ${ai ? `<span class="ai-badge ${ai.cls}">${ai.label}</span>` : ''}
          </div>
        ` : ''}

        <div class="note-card-footer">
          <span class="note-card-date" data-relative-date="${escapeAttr(note.updated_at || note.created_at)}">${date}</span>
        </div>
      </div>
    </article>
  `;
}
