"""
Тесты отказоустойчивости AI-пайплайна и лимитов заметок:
  ai_pipeline_failed (on_error chord'а), requeue_stale_ai (beat),
  лимит длины контента, ai_error в API.

Эмбеддинг мокируется — модель sentence-transformers в тесты не грузится.
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from apps.notes.models import MAX_CONTENT_CHARS, Note
from apps.notes.tasks import ai_pipeline_failed, requeue_stale_ai
from tests.factories import NoteFactory

NOTES_LIST = '/api/notes/'


def note_detail(pk):
    return f'/api/notes/{pk}/'


# ─── ai_pipeline_failed: фейл chord не оставляет заметку без эмбеддинга ──────


@pytest.mark.django_db
@patch('apps.notes.embeddings.get_embedding', return_value=[0.1] * 384)
def test_ai_pipeline_failed_sets_failed_and_embedding(mock_embed, user):
    """on_error: статус FAILED + fallback-эмбеддинг из доступного текста."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)

    ai_pipeline_failed(str(note.id))
    note.refresh_from_db()

    assert note.ai_status == Note.AIStatus.FAILED
    assert note.embedding is not None
    assert note.ai_error


@pytest.mark.django_db
@patch('apps.notes.embeddings.get_embedding', return_value=[0.1] * 384)
def test_ai_pipeline_failed_keeps_existing_reason(mock_embed, user):
    """Причина, записанная упавшей задачей, не затирается общей."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)
    Note.objects.filter(pk=note.pk).update(ai_status=Note.AIStatus.FAILED, ai_error='Groq timeout')

    ai_pipeline_failed(str(note.id))
    note.refresh_from_db()

    assert note.ai_error == 'Groq timeout'


@pytest.mark.django_db
@patch('apps.notes.embeddings.get_embedding', return_value=[0.1] * 384)
def test_ai_pipeline_failed_skips_embedding_if_present(mock_embed, user):
    """Повторный вызов не пересчитывает уже существующий эмбеддинг."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.FAILED, embedding=[0.5] * 384)

    ai_pipeline_failed(str(note.id))
    note.refresh_from_db()

    assert note.embedding == [0.5] * 384
    mock_embed.assert_not_called()


# ─── requeue_stale_ai: зависшие pending переотправляются ─────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_requeue_stale_ai_requeues_only_stale(mock_pipeline, user):
    stale = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)
    fresh = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)
    Note.objects.filter(pk=stale.pk).update(updated_at=timezone.now() - timedelta(seconds=1800))

    requeue_stale_ai()

    stale.refresh_from_db()
    fresh.refresh_from_db()
    assert stale.ai_status == Note.AIStatus.PENDING
    assert fresh.ai_status == Note.AIStatus.PROCESSING
    assert mock_pipeline.call_count == 1
    mock_pipeline.assert_called_once_with(str(stale.id))


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_requeue_stale_ai_clears_ai_error(mock_pipeline, user):
    stale = NoteFactory(user=user, ai_status=Note.AIStatus.PENDING)
    Note.objects.filter(pk=stale.pk).update(
        ai_error='old error', updated_at=timezone.now() - timedelta(seconds=1800)
    )

    requeue_stale_ai()

    stale.refresh_from_db()
    assert stale.ai_error is None


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_requeue_stale_ai_skips_done_and_failed(mock_pipeline, user):
    done = NoteFactory(user=user, ai_status=Note.AIStatus.DONE)
    failed = NoteFactory(user=user, ai_status=Note.AIStatus.FAILED)
    for n in (done, failed):
        Note.objects.filter(pk=n.pk).update(updated_at=timezone.now() - timedelta(seconds=1800))

    requeue_stale_ai()

    mock_pipeline.assert_not_called()


# ─── Лимит длины заметки ──────────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_create_note_content_over_limit_returns_400(mock_pipeline, auth_client):
    response = auth_client.post(
        NOTES_LIST, {'title': 'T', 'content': 'x' * (MAX_CONTENT_CHARS + 1)}
    )

    assert response.status_code == 400
    mock_pipeline.assert_not_called()


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_create_note_content_at_limit_returns_201(mock_pipeline, auth_client):
    response = auth_client.post(NOTES_LIST, {'title': 'T', 'content': 'x' * MAX_CONTENT_CHARS})

    assert response.status_code == 201
    mock_pipeline.assert_called_once()


# ─── ai_error виден пользователю ──────────────────────────────────────────────


@pytest.mark.django_db
def test_ai_error_exposed_in_note_detail(auth_client, user):
    note = NoteFactory(user=user)
    Note.objects.filter(pk=note.pk).update(ai_status=Note.AIStatus.FAILED, ai_error='Groq timeout')

    response = auth_client.get(note_detail(note.id))

    assert response.status_code == 200
    assert response.data['ai_error'] == 'Groq timeout'
