"""
Гибридный поиск GET /api/notes/search/: FTS-ветка + векторная ветка, RRF-слияние.
Векторная ветка мокается на уровне embed_query.apply_async (реальный эмбеддинг не считается).
Тесты требуют PostgreSQL (tsvector + pgvector) — на других бэкендах пропускаются.
"""

from unittest.mock import patch

import pytest
from django.db import connection

from tests.factories import NoteFactory

SEARCH_URL = '/api/notes/search/'

_postgres = pytest.mark.skipif(
    connection.vendor != 'postgresql',
    reason='Гибридный поиск использует tsvector и pgvector — только PostgreSQL',
)


class _FakeAsyncResult:
    def __init__(self, value):
        self._value = value

    def get(self, timeout=None):
        return self._value


VECTOR = [0.1] * 384  # длина должна совпадать с VectorField(dimensions=384)


@_postgres
@pytest.mark.django_db
def test_hybrid_merges_fts_and_vector(auth_client, user):
    """Заметки из обеих веток в выдаче; общая для веток — первая по RRF."""
    from apps.notes import views as notes_views

    both = NoteFactory(
        user=user,
        title='xyqz общий заголовок',
        content='xyqz упоминается и в тексте',
        embedding=VECTOR,
    )
    fts_only = NoteFactory(user=user, title='Нейтральный заголовок', content='xyqz только в тексте')
    vec_only = NoteFactory(
        user=user,
        title='Совершенно другой заголовок',
        content='ни одного совпадения здесь нет',
        embedding=VECTOR,
    )

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
    ):
        response = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert response.status_code == 200
    ids = [n['id'] for n in response.data]
    assert len(ids) == 3
    assert ids[0] == str(both.id)  # в двух ветках: сумма 1/(k+pos) всегда выше
    assert str(fts_only.id) in ids
    assert str(vec_only.id) in ids


@_postgres
@pytest.mark.django_db
def test_hybrid_includes_vector_only_matches(auth_client, user):
    """Векторная ветка находит заметку, которой нет в FTS-выдаче."""
    from apps.notes import views as notes_views

    note = NoteFactory(
        user=user,
        title='Необычный заголовок',
        content='совсем другой текст',
        embedding=VECTOR,
    )

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
    ):
        response = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert response.status_code == 200
    assert [n['id'] for n in response.data] == [str(note.id)]


@_postgres
@pytest.mark.django_db
def test_hybrid_falls_back_to_fts_when_worker_down(auth_client, user):
    """Воркера нет → гибрид сразу деградирует до FTS, не ожидая embed_timeout."""
    from apps.notes import views as notes_views

    NoteFactory(user=user, title='xyqz доступен по FTS', content='текст')

    with patch.object(notes_views, '_worker_alive', return_value=False):
        response = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert response.status_code == 200
    assert len(response.data) == 1
    assert 'xyqz' in response.data[0]['title']


@_postgres
@pytest.mark.django_db
def test_hybrid_isolated_per_user(auth_client, other_user):
    """Чужие заметки в гибридную выдачу не попадают (обе ветки фильтруются по user)."""
    from apps.notes import views as notes_views

    NoteFactory(user=other_user, title='xyqz чужая заметка', embedding=VECTOR)

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
    ):
        response = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert response.status_code == 200
    assert list(response.data) == []


@_postgres
@pytest.mark.django_db
def test_hybrid_excludes_archived_by_default(auth_client, user):
    """Активный поиск не возвращает архивные заметки (is_archived=false по умолчанию)."""
    from apps.notes import views as notes_views

    NoteFactory(user=user, title='xyqz в архиве', is_archived=True, embedding=VECTOR)

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
    ):
        response = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert response.status_code == 200
    assert list(response.data) == []


@_postgres
@pytest.mark.django_db
def test_hybrid_with_archived_flag_returns_archived(auth_client, user):
    """archived=true: поиск возвращает только архивные заметки."""
    from apps.notes import views as notes_views

    archived = NoteFactory(user=user, title='xyqz в архиве', is_archived=True, embedding=VECTOR)
    NoteFactory(user=user, title='xyqz активная', embedding=VECTOR)

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)),
    ):
        response = auth_client.get(SEARCH_URL + '?q=xyqz&archived=true')

    assert response.status_code == 200
    assert [n['id'] for n in response.data] == [str(archived.id)]


@_postgres
@pytest.mark.django_db
def test_query_embedding_cached_between_requests(auth_client, user):
    """Повторный поиск по тому же запросу берёт эмбеддинг из кэша — Celery не дёргается."""
    from apps.notes import views as notes_views

    NoteFactory(user=user, title='xyqz заметка', embedding=VECTOR)

    with (
        patch.object(notes_views, '_worker_alive', return_value=True),
        patch.object(
            notes_views.embed_query, 'apply_async', return_value=_FakeAsyncResult(VECTOR)
        ) as mock_embed,
    ):
        first = auth_client.get(SEARCH_URL + '?q=xyqz')
        second = auth_client.get(SEARCH_URL + '?q=xyqz')

    assert first.status_code == 200
    assert second.status_code == 200
    mock_embed.assert_called_once()  # второй запрос — из кэша


# ─── _hybrid_merge: edge-кейсы RRF-слияния (без БД) ──────────────────────────


class _Note:
    def __init__(self, nid):
        self.id = nid


def test_hybrid_merge_empty_branches():
    from apps.notes.views import _hybrid_merge

    assert _hybrid_merge([], [], top_k=10) == []


def test_hybrid_merge_single_branch():
    from apps.notes.views import _hybrid_merge

    assert _hybrid_merge([_Note(1), _Note(2)], [], top_k=10) == [1, 2]
    assert _hybrid_merge([], [_Note(5)], top_k=10) == [5]


def test_hybrid_merge_intersection_ranks_higher():
    from apps.notes.views import _hybrid_merge

    # пересечение в обеих ветках — всегда выше чистых одиночек
    merged = _hybrid_merge([_Note(1), _Note(2)], [_Note(2), _Note(3)], top_k=3)
    assert merged[0] == 2
    assert set(merged) == {1, 2, 3}


def test_hybrid_merge_top_k_exceeds_list_lengths():
    from apps.notes.views import _hybrid_merge

    assert _hybrid_merge([_Note(1)], [_Note(2)], top_k=10) == [1, 2]


def test_hybrid_merge_custom_rrf_k_changes_scores():
    from apps.notes.views import _hybrid_merge

    # при очень малом k позиция в FTS-ветке весит больше — порядок меняется
    base = _hybrid_merge([_Note(1), _Note(2)], [], top_k=2, rrf_k=60)
    skewed = _hybrid_merge([_Note(2), _Note(1)], [], top_k=2, rrf_k=1)
    assert base == [1, 2]
    assert skewed == [2, 1]


# ─── _worker_alive: таймаут передаётся в Inspect, ping() — без kwargs ─────────


def test_worker_alive_passes_timeout_to_inspect(monkeypatch):
    """Регресс: Inspect.ping() не принимает timeout → TypeError → vector=0 всегда."""
    from celery.app.control import Control

    from apps.notes import views as notes_views

    captured = {}

    class _FakeInspect:
        def ping(self, **kwargs):
            captured['ping'] = kwargs
            return {'celery@x': {'ok': 'pong'}}

    def fake_inspect(self, **kwargs):
        captured['timeout'] = kwargs.get('timeout')
        return _FakeInspect()

    monkeypatch.setattr(Control, 'inspect', fake_inspect)

    assert notes_views._worker_alive() is True
    assert captured['timeout'] == 1.5
    assert captured['ping'] == {}


def test_worker_alive_false_on_ping_error(monkeypatch):
    from celery.app.control import Control

    from apps.notes import views as notes_views

    class _BrokenInspect:
        def ping(self, **kwargs):
            raise TimeoutError('no reply')

    monkeypatch.setattr(Control, 'inspect', lambda self, **kwargs: _BrokenInspect())

    assert notes_views._worker_alive() is False
