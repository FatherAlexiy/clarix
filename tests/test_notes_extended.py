"""
Расширенные тесты заметок:
  фильтрация по archived/is_public/ai_status,
  поиск по тексту и тегам,
  поведение PATCH при изменении/неизменении контента,
  публичный доступ, generate_summary action,
  семантический поиск.
"""

from unittest.mock import patch

import pytest

from apps.notes.models import Note
from tests.factories import NoteFactory

NOTES_LIST = '/api/notes/'
SEARCH_URL = '/api/notes/search/'


def note_detail(pk):
    return f'/api/notes/{pk}/'


def note_generate(pk):
    return f'/api/notes/{pk}/generate_summary/'


# ─── Фильтр archived=true ────────────────────────────────────────────────────


@pytest.mark.django_db
def test_list_archived_notes_with_filter(auth_client, user):
    """GET ?archived=true возвращает только архивные заметки пользователя."""
    NoteFactory(user=user, is_archived=True)
    NoteFactory(user=user, is_archived=True)
    NoteFactory(user=user, is_archived=False)

    response = auth_client.get(NOTES_LIST + '?archived=true')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 2
    assert all(r['is_archived'] for r in results)


# ─── Фильтр is_public ────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_filter_by_is_public_true(auth_client, user):
    """GET ?is_public=true возвращает только публичные заметки."""
    NoteFactory(user=user, is_public=True)
    NoteFactory(user=user, is_public=False)

    response = auth_client.get(NOTES_LIST + '?is_public=true')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1
    assert results[0]['is_public'] is True


@pytest.mark.django_db
def test_filter_by_is_public_false(auth_client, user):
    """GET ?is_public=false возвращает только приватные заметки."""
    NoteFactory(user=user, is_public=True)
    NoteFactory(user=user, is_public=False)

    response = auth_client.get(NOTES_LIST + '?is_public=false')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1
    assert results[0]['is_public'] is False


# ─── Фильтр ai_status ────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_filter_by_ai_status_done(auth_client, user):
    """GET ?ai_status=done возвращает только заметки со статусом done."""
    NoteFactory(user=user, ai_status=Note.AIStatus.DONE)
    NoteFactory(user=user, ai_status=Note.AIStatus.PENDING)
    NoteFactory(user=user, ai_status=Note.AIStatus.FAILED)

    response = auth_client.get(NOTES_LIST + '?ai_status=done')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1
    assert results[0]['ai_status'] == 'done'


# ─── Текстовый поиск ─────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_search_finds_notes_by_title(auth_client, user):
    """GET ?search= находит заметки по заголовку."""
    NoteFactory(user=user, title='Заметка о Python', content='Про программирование')
    NoteFactory(user=user, title='Заметка о кофе', content='Про напитки')

    response = auth_client.get(NOTES_LIST + '?search=Python')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1
    assert 'Python' in results[0]['title']


@pytest.mark.django_db
def test_search_finds_notes_by_content(auth_client, user):
    """GET ?search= находит заметки по содержимому."""
    NoteFactory(user=user, title='Заметка 1', content='Уникальный_контент_xyz')
    NoteFactory(user=user, title='Заметка 2', content='Обычное содержимое')

    response = auth_client.get(NOTES_LIST + '?search=Уникальный_контент_xyz')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1


@pytest.mark.django_db
def test_search_finds_notes_by_tag(auth_client, user):
    """GET ?search= тоже находит заметки по тегам."""
    note_tagged = NoteFactory(
        user=user,
        title='Обычный заголовок',
        content='Обычное содержимое',
        tags=['django', 'python'],
    )
    NoteFactory(user=user, title='Другая', content='Другое', tags=['java'])

    response = auth_client.get(NOTES_LIST + '?search=django')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    ids = [str(r['id']) for r in results]
    assert str(note_tagged.id) in ids


# ─── PATCH: изменился только заголовок ───────────────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_patch_title_only_triggers_pipeline_for_embedding(mock_pipeline, auth_client, user):
    """PATCH с изменением только заголовка перезапускает AI-пайплайн: эмбеддинг строится и из заголовка."""
    note = NoteFactory(user=user, title='Старый заголовок', content='Неизменное содержимое')

    response = auth_client.patch(note_detail(note.id), {'title': 'Новый заголовок'})

    assert response.status_code == 200
    assert response.data['title'] == 'Новый заголовок'
    mock_pipeline.assert_called_once_with(str(note.id), force=True)


# ─── PATCH: контент изменился ────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_patch_content_triggers_pipeline(mock_pipeline, auth_client, user):
    """PATCH с новым контентом запускает AI-пайплайн с id заметки."""
    note = NoteFactory(user=user, content='Старое содержимое')

    response = auth_client.patch(note_detail(note.id), {'content': 'Совершенно новое содержимое'})

    assert response.status_code == 200
    mock_pipeline.assert_called_once_with(str(note.id), force=True)


# ─── DELETE чужой заметки ────────────────────────────────────────────────────


@pytest.mark.django_db
def test_delete_other_user_note_returns_404(auth_client, other_user):
    """DELETE заметки другого пользователя → 404."""
    other_note = NoteFactory(user=other_user)

    response = auth_client.delete(note_detail(other_note.id))

    assert response.status_code == 404


# ─── Публичный доступ ────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_public_note_accessible_without_auth(api_client, user):
    """GET /api/notes/public/{token}/ для публичной заметки → 200 без авторизации."""
    note = NoteFactory(user=user, is_public=True, title='Публичная заметка')

    response = api_client.get(f'/api/notes/public/{note.public_token}/')

    assert response.status_code == 200
    assert response.data['title'] == 'Публичная заметка'


@pytest.mark.django_db
def test_public_note_does_not_leak_private_fields(api_client, user):
    """PublicNoteSerializer: наружу не уходят id/user/public_token/is_archived/ai_error."""
    note = NoteFactory(user=user, is_public=True, ai_error='timeout')

    response = api_client.get(f'/api/notes/public/{note.public_token}/')

    assert response.status_code == 200
    for field in (
        'id',
        'user',
        'public_token',
        'is_archived',
        'archived_at',
        'ai_status',
        'ai_error',
    ):
        assert field not in response.data
    assert response.data['summary'] == note.summary
    assert response.data['content'] == note.content


@pytest.mark.django_db
def test_private_note_not_accessible_via_public_url(api_client, user):
    """GET /api/notes/public/{token}/ для приватной заметки → 404."""
    note = NoteFactory(user=user, is_public=False)

    response = api_client.get(f'/api/notes/public/{note.public_token}/')

    assert response.status_code == 404


# ─── generate_summary action ─────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.notes.views._queue_ai_pipeline')
def test_generate_summary_action_queues_pipeline(mock_pipeline, auth_client, user):
    """POST /generate_summary/ ставит пайплайн в очередь и возвращает 200."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.DONE)

    response = auth_client.post(note_generate(note.id))

    assert response.status_code == 200
    mock_pipeline.assert_called_once_with(str(note.id), force=True)


@pytest.mark.django_db
def test_generate_summary_action_returns_409_when_processing(auth_client, user):
    """POST /generate_summary/ когда заметка уже обрабатывается → 409."""
    note = NoteFactory(user=user, ai_status=Note.AIStatus.PROCESSING)

    response = auth_client.post(note_generate(note.id))

    assert response.status_code == 409


# ─── Семантический поиск ─────────────────────────────────────────────────────


@pytest.mark.django_db
def test_semantic_search_without_q_param_returns_400(auth_client):
    """GET /api/notes/search/ без параметра ?q → 400."""
    response = auth_client.get(SEARCH_URL)

    assert response.status_code == 400
    assert 'detail' in response.data


@pytest.mark.django_db
def test_semantic_search_unauthenticated_returns_401(api_client):
    """GET /api/notes/search/?q=... без токена → 401."""
    response = api_client.get(SEARCH_URL + '?q=тест')

    assert response.status_code == 401
