"""
Стресс-тесты AI-пайплайна: семафор Groq при параллельной нагрузке,
постановка 12 заметок одновременно (eager), освобождение замков и ai_started_at.

Celery-задачи запускаются eagerly — брокер не нужен.
"""

import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.cache import cache

from apps.notes.models import Note
from apps.notes.views import _queue_ai_pipeline
from tests.factories import NoteFactory, UserFactory


@pytest.fixture
def eager_celery():
    from config.celery import app as celery_app

    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = True


def test_groq_semaphore_limits_concurrency():
    """10 параллельных ask_groq: активных запросов к Groq не больше GROQ_MAX_CONCURRENT."""
    from apps.notes import tasks

    limit = 2
    active = {'n': 0, 'max': 0}
    lock = threading.Lock()

    class _FakeCompletions:
        def create(self, **kwargs):
            with lock:
                active['n'] += 1
                active['max'] = max(active['max'], active['n'])
            time.sleep(0.02)
            with lock:
                active['n'] -= 1
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='ok'))])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    with (
        patch.object(tasks, '_groq_semaphore', threading.Semaphore(limit)),
        patch.object(tasks, '_get_groq_client', return_value=fake_client),
    ):
        threads = [threading.Thread(target=tasks.ask_groq, args=('prompt',)) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    assert active['max'] <= limit


@pytest.mark.django_db
def test_stress_12_notes_pipeline(eager_celery):
    """12 заметок одновременно: все DONE, ai_started_at проставлен, замки освобождены."""
    user = UserFactory()

    def _fake_groq(prompt):
        if 'tags' in prompt or 'JSON' in prompt:
            return '[{"tag": "стресс", "emotion": "neutral", "color": "#3b82f6"}]'
        return 'Стрессовое саммари.'

    with (
        patch('apps.notes.tasks.ask_groq', side_effect=_fake_groq),
        patch('apps.notes.embeddings.get_embedding', return_value=[0.1] * 384),
    ):
        notes = [NoteFactory(user=user, ai_status=Note.AIStatus.PENDING) for _ in range(12)]
        for n in notes:
            cache.delete(f'ai:pipeline:{n.id}')
            _queue_ai_pipeline(str(n.id))

        for n in notes:
            n.refresh_from_db()
            assert n.ai_status == Note.AIStatus.DONE, f'note {n.id}: {n.ai_status}'
            assert n.ai_started_at is not None
            assert n.summary
            assert n.tags == ['стресс']
            assert cache.get(f'ai:pipeline:{n.id}') is None
            assert cache.get(f'ai:pipeline:until:{n.id}') is None
