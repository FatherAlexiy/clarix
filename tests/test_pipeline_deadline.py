"""
Тесты дедлайна AI-пайплайна и глобального семафора Groq:
  дедлайн ставится в _queue_ai_pipeline, залежавшиеся задачи не стартуют и не ретраятся;
  занятый семафор Groq даёт GroqRateLimited (ретрай с backoff), а не 429 провайдера.

Celery-задачи запускаются eagerly — брокер не нужен.
"""

import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.cache import cache

from apps.notes.models import Note
from apps.notes.tasks import (
    PIPELINE_DEADLINE_SECONDS,
    GroqRateLimited,
    _friendly_ai_error,
    _pipeline_expired,
    ask_groq,
    generate_summary,
)
from apps.notes.views import _queue_ai_pipeline
from tests.factories import NoteFactory


@pytest.fixture
def eager_celery():
    from config.celery import app as celery_app

    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = True


def _set_deadline(note_id, until):
    cache.set(f'ai:pipeline:until:{note_id}', until, timeout=PIPELINE_DEADLINE_SECONDS)


# ─── Дедлайн ставится при постановке пайплайна ───────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_queue_sets_deadline(mock_chord, note):
    _queue_ai_pipeline(str(note.id))

    until = cache.get(f'ai:pipeline:until:{note.id}')
    assert until is not None
    assert 0 < until - time.time() <= PIPELINE_DEADLINE_SECONDS


@pytest.mark.django_db
@patch('apps.notes.views.chord')
def test_force_restart_resets_deadline(mock_chord, note):
    _queue_ai_pipeline(str(note.id))
    _set_deadline(note.id, time.time() - 1)

    _queue_ai_pipeline(str(note.id), force=True)

    assert not _pipeline_expired(str(note.id))


@pytest.mark.django_db
def test_pipeline_expired_true_when_past(note):
    _set_deadline(note.id, time.time() - 1)
    assert _pipeline_expired(str(note.id))


@pytest.mark.django_db
def test_pipeline_expired_false_when_missing(note):
    # нет ключа в кэше — не истёк (безопасный дефолт при сбросе кэша)
    assert _pipeline_expired(str(note.id)) is False


# ─── Задача не стартует после дедлайна ───────────────────────────────────────


@pytest.mark.django_db
def test_task_aborts_when_deadline_passed(eager_celery, user):
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PENDING)
    _set_deadline(note.id, time.time() - 1)

    with patch('apps.notes.tasks.ask_groq') as mock_groq:
        generate_summary.apply_async(args=[str(note.id)])
        mock_groq.assert_not_called()

    note.refresh_from_db()
    assert note.ai_status == Note.AIStatus.FAILED
    assert note.ai_error == 'deadline'  # код причины — текст локализует фронтенд


# ─── После дедлайна задача не ретраится ──────────────────────────────────────


@pytest.mark.django_db
def test_deadline_exceeded_gives_up_instead_of_retry(eager_celery, user):
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)

    def fail_then_expire(prompt):
        _set_deadline(note.id, time.time() - 1)
        raise Exception('boom')

    with patch('apps.notes.tasks.ask_groq', side_effect=fail_then_expire) as mock_groq:
        generate_summary.apply_async(args=[str(note.id)])

    note.refresh_from_db()
    assert note.ai_status == Note.AIStatus.FAILED
    assert mock_groq.call_count == 1  # второго захода после дедлайна нет


# ─── Глобальный семафор Groq ─────────────────────────────────────────────────


def test_ask_groq_raises_rate_limited_when_no_slot(settings):
    from apps.notes import tasks as note_tasks

    held = threading.Semaphore(1)
    held.acquire()
    settings.GROQ_QUEUE_TIMEOUT = 0.2

    with patch.object(note_tasks, '_groq_semaphore', held):
        with pytest.raises(GroqRateLimited):
            ask_groq('prompt')

    held.release()


def test_ask_groq_releases_slot_after_success():
    from apps.notes import tasks as note_tasks

    sem = threading.Semaphore(1)
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='  саммари  '))]
    )

    with patch.object(note_tasks, '_groq_semaphore', sem):
        with patch.object(note_tasks, '_get_groq_client') as mock_client:
            mock_client.return_value.chat.completions.create.return_value = response
            assert ask_groq('prompt') == 'саммари'

    assert sem.acquire(blocking=False)  # слот возвращён


def test_groq_rate_limited_maps_to_rate_limit_message():
    assert _friendly_ai_error(GroqRateLimited('busy')) == 'rate_limit'
