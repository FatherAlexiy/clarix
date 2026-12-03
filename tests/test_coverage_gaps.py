"""Покрытие низкопокрытых модулей: embeddings.py, apps.py (warmup), config/views.py,
а также новое поведение поиска/публичных ссылок и счётчиков лимитов.
"""

import logging
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.db import connection

from tests.factories import NoteFactory, UserFactory

_postgres = pytest.mark.skipif(
    connection.vendor != 'postgresql',
    reason='гибридный поиск использует tsvector/pgvector',
)


@pytest.fixture
def caplog_apps(caplog):
    """caplog не видит логгер 'apps' (propagate=False в LOGGING) — включаем на время теста."""
    lg = logging.getLogger('apps')
    old = lg.propagate
    lg.propagate = True
    try:
        yield caplog
    finally:
        lg.propagate = old


# ─── apps/notes/embeddings.py ────────────────────────────────────────────────


class _FakeModel:
    def __init__(self):
        self.encoded = []

    def encode(self, texts):
        single = isinstance(texts, str)
        import numpy as np

        items = [texts] if single else list(texts)
        self.encoded.extend(items)
        arr = np.array([[float(len(t)) % 7 + 0.1, 1.0, 0.5] for t in items])
        return arr[0] if single else arr


def test_get_embedding_short_text(monkeypatch):
    import apps.notes.embeddings as emb

    fake = _FakeModel()
    monkeypatch.setattr(emb, '_model', fake)
    vec = emb.get_embedding('короткий текст')
    assert len(vec) == 3
    assert fake.encoded == ['короткий текст']
    assert emb._model is fake


def test_get_embedding_long_text_chunks_and_norm(monkeypatch):
    import apps.notes.embeddings as emb

    fake = _FakeModel()
    monkeypatch.setattr(emb, '_model', fake)
    text = 'а' * 700
    vec = emb.get_embedding(text)
    # 700 символов / 280 → 3 чанка
    assert len(fake.encoded) == 3
    assert len(vec) == 3
    # среднее нормировано: |v| ≈ 1
    norm = sum(x * x for x in vec) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_get_embedding_empty_text(monkeypatch):
    import apps.notes.embeddings as emb

    fake = _FakeModel()
    monkeypatch.setattr(emb, '_model', fake)
    vec = emb.get_embedding('   ')
    assert fake.encoded == ['']
    assert len(vec) == 3


# ─── apps/notes/apps.py (worker_ready warmup) ────────────────────────────────


def test_warmup_embeddings_ok(monkeypatch, caplog_apps):
    from apps.notes.apps import NotesConfig

    monkeypatch.setattr('apps.notes.embeddings.get_embedding', lambda text: [0.0] * 384)
    NotesConfig._warmup_embeddings()
    assert any('warmed up' in r.getMessage() for r in caplog_apps.records)


def test_warmup_embeddings_failure_is_safe(monkeypatch, caplog_apps):
    from apps.notes.apps import NotesConfig

    def broken(_text):
        raise RuntimeError('model missing')

    monkeypatch.setattr('apps.notes.embeddings.get_embedding', broken)
    NotesConfig._warmup_embeddings()
    assert any('warmup skipped' in r.getMessage() for r in caplog_apps.records)


# ─── config/views.py: healthcheck ────────────────────────────────────────────


@pytest.mark.django_db
def test_health_returns_503_when_db_down(api_client, monkeypatch):
    class BrokenCursor:
        def __enter__(self):
            raise ConnectionError('db down')

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        'config.views.connection', type('C', (), {'cursor': lambda self: BrokenCursor()})()
    )

    response = api_client.get('/api/health/')

    assert response.status_code == 503
    assert response.json()['status'] == 'degraded'
    assert 'db' not in response.json()


# ─── Публичная ссылка: 404-диагностика ──────────────────────────────────────


@pytest.mark.django_db
def test_public_view_404_logs_reason_private(auth_client, caplog_apps):
    note = NoteFactory(is_public=False)

    import logging

    with caplog_apps.at_level(logging.WARNING, logger='apps.notes.views'):
        response = auth_client.get(f'/api/notes/public/{note.public_token}/')

    assert response.status_code == 404
    assert any('is_public=False' in r.getMessage() for r in caplog_apps.records)


@pytest.mark.django_db
def test_public_view_404_logs_reason_missing(auth_client, caplog_apps):
    import logging
    import uuid

    with caplog_apps.at_level(logging.WARNING, logger='apps.notes.views'):
        response = auth_client.get(f'/api/notes/public/{uuid.uuid4()}/')

    assert response.status_code == 404
    assert any('not found' in r.getMessage() for r in caplog_apps.records)


@pytest.mark.django_db
def test_public_view_still_serves_public_note(user):
    from rest_framework.test import APIClient

    note = NoteFactory(user=user, is_public=True)
    client = APIClient()
    response = client.get(f'/api/notes/public/{note.public_token}/')
    assert response.status_code == 200


# ─── Задачи для удалённой заметки: succeeded без падений ─────────────────────


@pytest.mark.django_db
def test_tasks_skip_missing_note_and_release_lock():
    from apps.notes import tasks as notes_tasks

    missing_id = '00000000-0000-0000-0000-000000000000'
    notes_tasks.generate_summary(missing_id)
    notes_tasks.generate_tags(missing_id)
    notes_tasks.generate_embedding(missing_id)
    notes_tasks.ai_pipeline_failed(missing_id)


# ─── Счётчики лимитов ────────────────────────────────────────────────────────


def test_parse_rate_variants():
    from config.rate_limits import parse_rate

    assert parse_rate('60/h') == (60, 3600)
    assert parse_rate('30/m') == (30, 60)
    assert parse_rate('10/15m') == (10, 900)
    assert parse_rate('5/d') == (5, 86400)
    assert parse_rate('10/s') == (10, 1)
    assert parse_rate(None) == (None, None)
    assert parse_rate('garbage') == (None, None)


@pytest.mark.django_db
def test_note_create_usage_tracked_and_reported(auth_client, settings):
    from config.rate_limits import _track_usage, get_usage

    settings.RATE_LIMITS = {
        'note_create': {'rate': '60/h', 'retry_after': 3600},
        'note_search': {'rate': '30/m', 'retry_after': 60},
    }
    user_pk = UserFactory().pk

    _track_usage('note_create', str(user_pk), '60/h')
    _track_usage('note_create', str(user_pk), '60/h')

    detail = get_usage('note_create', str(user_pk))
    assert detail == {'used': 2, 'limit': 60, 'window': 3600}
    assert get_usage('note_search', str(user_pk)) == {'used': 0, 'limit': 30, 'window': 60}


@pytest.mark.django_db
def test_usage_endpoint_reports_limits_detail(auth_client, user, settings):
    from config.rate_limits import _track_usage

    settings.RATE_LIMITS = {
        'note_create': {'rate': '60/h', 'retry_after': 3600},
        'note_search': {'rate': '30/m', 'retry_after': 60},
        'usage': {'rate': None, 'retry_after': 60},
    }
    cache.clear()

    _track_usage('note_create', str(user.pk), '60/h')

    response = auth_client.get('/api/auth/usage/')

    assert response.status_code == 200
    detail = response.data['limits_detail']
    assert detail['note_create']['limit'] == 60
    assert detail['note_create']['window'] == 3600
    assert detail['note_search']['used'] == 0
    assert 'change_password' not in detail


# ─── Векторная ветка: диагностика пустой выдачи ──────────────────────────────


class _FakeAsyncResult:
    def __init__(self, value):
        self._value = value

    def get(self, timeout=None):
        return self._value


VECTOR = [0.1] * 384


@_postgres
@pytest.mark.django_db
def test_vector_branch_empty_when_no_embeddings_logged(auth_client, user, caplog_apps):
    """Эмбеддинги у заметок нет → векторная ветка пустая, причина видна в логе."""
    from apps.notes import views as notes_views

    NoteFactory(user=user, title='xyqz только FTS', content='xyqz в тексте')

    import logging

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
        caplog_apps.at_level(logging.INFO, logger='apps.notes.views'),
    ):
        response = auth_client.get('/api/notes/search/?q=xyqz')

    assert response.status_code == 200
    assert any('no notes with embedding' in r.getMessage() for r in caplog_apps.records)


@_postgres
@pytest.mark.django_db
def test_vector_branch_logs_exceeding_distance(auth_client, user, caplog_apps):
    """Все эмбеддинги дальше порога → причина 'no candidates within max_cosine_distance'."""
    from apps.notes import views as notes_views

    NoteFactory(user=user, title='дальняя заметка', content='xyqz', embedding=VECTOR)

    import logging

    # Противоположный вектор: cos-дистанция ≈ 2 > max_cosine_distance → ветка отфильтруется
    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(
            notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult([-0.1] * 384)
        ),
        caplog_apps.at_level(logging.INFO, logger='apps.notes.views'),
    ):
        response = auth_client.get('/api/notes/search/?q=xyqz')

    assert response.status_code == 200
    assert any(
        'no candidates within max_cosine_distance' in r.getMessage() for r in caplog_apps.records
    )


# ─── config/views.py: spa-обёртка и handler429 ───────────────────────────────


@pytest.mark.django_db
def test_spa_public_route_noindex(client):
    response = client.get('/public/3f1d0e6b-0000-4000-8000-000000000000')
    assert response.status_code == 200
    assert response['X-Robots-Tag'] == 'noindex, nofollow'


@pytest.mark.django_db
def test_spa_regular_route_has_no_robots_header(client):
    response = client.get('/notes')
    assert response.status_code == 200
    assert 'X-Robots-Tag' not in response


@pytest.mark.django_db
def test_ratelimited_error_returns_json_429(rf, settings):
    settings.RATE_LIMITS = {'default': {'message': 'Пауза.', 'retry_after': 45}}
    request = rf.get('/api/notes/')
    from config.views import ratelimited_error

    result = ratelimited_error(request)
    assert result.status_code == 429
    assert result.content.decode().find('45') != -1
    assert result['Retry-After'] == '45'


@pytest.mark.django_db
def test_health_returns_503_when_cache_raises(api_client, monkeypatch):
    """Кэш недоступен → degraded.

    Патчим именно config.views.cache (атрибут модуля), а не cache.set через
    ConnectionProxy: setattr/delattr прокси пишут в текущий бэкенд-инстанс,
    который между capture и undo заменяется через Local — teardown падал с
    AttributeError на другом экземпляре RedisCache.
    """

    class BrokenCache:
        def set(self, *args, **kwargs):
            raise ConnectionError('cache down')

    monkeypatch.setattr('config.views.cache', BrokenCache())

    response = api_client.get('/api/health/')

    assert response.status_code == 503
    assert response.json()['status'] == 'degraded'
    assert 'cache' not in response.json()
