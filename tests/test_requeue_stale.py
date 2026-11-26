"""
Тесты переотправки зависших AI-пайплайнов (requeue_stale_ai) и атомарного замка
_queue_ai_pipeline: живой lock не даёт двойного запуска chord-пайплайна;
последний неудачный ретрай задачи завершается успешно (без Celery-FAILURE).
"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.notes.models import Note
from apps.notes.tasks import generate_summary, requeue_stale_ai
from apps.notes.views import _queue_ai_pipeline
from tests.factories import NoteFactory


def _make_stale(note, seconds=30):
    """Сдвигает updated_at назад, чтобы заметка попала в выборку зависших."""
    Note.objects.filter(pk=note.pk).update(updated_at=timezone.now() - timedelta(seconds=seconds))


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_requeue_requeues_stale_note_without_force(mock_chord, user):
    """Зависшая заметка без живого lock — переотправка без force."""
    stale = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)
    cache.delete(f'ai:pipeline:{stale.id}')
    _make_stale(stale)

    requeue_stale_ai(stale_after=10)

    mock_chord.assert_called_once()


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_requeue_skips_note_with_live_lock(mock_chord, user):
    """Живой lock в кэше — двойной запуск пайплайна не возможен."""
    stale = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)
    cache.set(f'ai:pipeline:{stale.id}', 1, timeout=900)
    _make_stale(stale)

    requeue_stale_ai(stale_after=10)

    mock_chord.assert_not_called()


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_queue_pipeline_lock_is_atomic(mock_chord, note):
    """Параллельный вызов _queue_ai_pipeline: второй попадает в lock и не ставит chord."""
    assert _queue_ai_pipeline(str(note.id)) is None
    mock_chord.assert_called_once()

    _queue_ai_pipeline(str(note.id))

    mock_chord.assert_called_once()  # не вырос


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_queue_pipeline_force_bypasses_lock(mock_chord, note):
    """force=True (перезапуск после правки контента) игнорирует lock намеренно."""
    _queue_ai_pipeline(str(note.id))
    assert mock_chord.call_count == 1

    _queue_ai_pipeline(str(note.id), force=True)

    assert mock_chord.call_count == 2


@pytest.mark.django_db
def test_last_retry_returns_success_without_celery_failure(user):
    """На последней попытке задача пишет FAILED и завершается успешно —
    Celery не помечает FAILURE и не шумит в мониторинге."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)

    with patch('apps.notes.tasks.ask_groq', side_effect=Exception('groq is down')):
        result = generate_summary.apply(args=[str(note.id)], retries=3)  # max_retries = 3

    note.refresh_from_db()
    assert note.ai_status == Note.AIStatus.FAILED
    assert note.ai_error  # код причины записан
    assert result.get() is None  # SUCCESS-стейт: не Retry/FAILURE
