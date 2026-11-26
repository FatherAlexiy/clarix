"""
Материализованный FTS (search_vector): заполняется триггером БД.
Тесты требуют PostgreSQL — на других бэкендах пропускаются.
"""

import pytest
from django.db import connection

from tests.factories import NoteFactory

NOTES_LIST = '/api/notes/'

_postgres = pytest.mark.skipif(
    connection.vendor != 'postgresql',
    reason='Материализованный tsvector работает только на PostgreSQL',
)


@_postgres
@pytest.mark.django_db
def test_search_vector_populated_by_trigger(user):
    """Триггер заполняет search_vector при вставке."""
    note = NoteFactory(user=user, title='Заметка о Python', content='Про программирование')
    note.refresh_from_db(fields=['search_vector'])
    assert note.search_vector is not None


@_postgres
@pytest.mark.django_db
def test_search_vector_updated_on_content_change(user):
    """Триггер пересчитывает search_vector при изменении контента."""
    note = NoteFactory(user=user, title='Заголовок', content='Старый текст qwertyx')
    note.content = 'Новый текст zyxxv'
    note.save(update_fields=['content'])

    note.refresh_from_db(fields=['search_vector'])
    assert 'zyxxv' in str(note.search_vector)


@_postgres
@pytest.mark.django_db
def test_fts_search_by_title(auth_client, user):
    """Поиск ?search= находит по заголовку через материализованный вектор."""
    NoteFactory(user=user, title='Заметка о Python', content='Про программирование')
    NoteFactory(user=user, title='Заметка о кофе', content='Про напитки')

    response = auth_client.get(NOTES_LIST + '?search=Python')

    assert response.status_code == 200
    results = response.data.get('results', response.data)
    assert len(results) == 1
    assert 'Python' in results[0]['title']


@_postgres
@pytest.mark.django_db
def test_fts_search_isolated_per_user(auth_client, other_user):
    """Чужие заметки в поиск не попадают."""
    NoteFactory(user=other_user, title='Уникальный заголовок xyzq')

    response = auth_client.get(NOTES_LIST + '?search=xyzq')

    results = response.data.get('results', response.data)
    assert len(results) == 0
