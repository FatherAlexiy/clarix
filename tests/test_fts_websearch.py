"""
websearch-синтаксис FTS на русской конфигурации tsvector:
кавычки (фраза), OR, исключение через -, стемминг словоформ.

Проверяется через список заметок GET /api/notes/?search=... (чистая FTS-ветка,
гибридный поиск и Celery не задействованы). Требует PostgreSQL.
"""

import pytest
from django.db import connection

from tests.factories import NoteFactory

LIST_URL = '/api/notes/'

_postgres = pytest.mark.skipif(
    connection.vendor != 'postgresql',
    reason='FTS websearch использует tsvector — только PostgreSQL',
)

pytestmark = [pytest.mark.django_db, _postgres]


def _ids(resp):
    return {n['id'] for n in resp.data['results']}


@_postgres
def test_phrase_quotes_match_adjacent_words_only(auth_client, user):
    """Кавычки = фраза: «слов подряд» находит только соседние слова."""
    adjacent = NoteFactory(user=user, title='Заметка А', content='Здесь много слов подряд')
    NoteFactory(user=user, title='Заметка Б', content='Слов было много тут')

    response = auth_client.get(LIST_URL + '?search=' + '"слов подряд"')

    assert response.status_code == 200
    assert _ids(response) == {str(adjacent.id)}


@_postgres
def test_or_operator_finds_any_term(auth_client, user):
    """OR: заметка с любым из терминов попадает в выдачу."""
    cat = NoteFactory(user=user, title='Про кота', content='Рассказ про кота')
    dog = NoteFactory(user=user, title='Про собаку', content='Рассказ про собаку')
    NoteFactory(user=user, title='Про работу', content='Отчёт за неделю')

    response = auth_client.get(LIST_URL + '?search=кот OR собака')

    assert response.status_code == 200
    assert _ids(response) == {str(cat.id), str(dog.id)}


@_postgres
def test_parens_are_not_grouping(auth_client, user):
    """Скобки websearch не поддерживает: '(кот OR собака) мышь' = 'кот | (собак & мыш)'.

    Фиксируем фактическую семантику — документируем ограничение синтаксиса.
    """
    cat_mouse = NoteFactory(user=user, title='Кот и мышь', content='Кот ловит мышь')
    dog_mouse = NoteFactory(user=user, title='Собака и мышь', content='Собака напугана мышью')
    cat_only = NoteFactory(user=user, title='Только кот', content='Кот спит у окна')

    response = auth_client.get(LIST_URL + '?search=' + '(кот OR собака) мышь')

    assert response.status_code == 200
    # «кот» матчится напрямую, «собака мышь» — через AND-ветку
    assert _ids(response) == {str(cat_mouse.id), str(dog_mouse.id), str(cat_only.id)}


@_postgres
def test_minus_excludes_term(auth_client, user):
    """-термин исключает заметку из выдачи."""
    cat = NoteFactory(user=user, title='Кот дома', content='Кот спит у окна')
    NoteFactory(user=user, title='Кот и собака', content='Кот и собака живут вместе')

    response = auth_client.get(LIST_URL + '?search=кот -собака')

    assert response.status_code == 200
    assert _ids(response) == {str(cat.id)}


@_postgres
def test_stemming_matches_word_forms(auth_client, user):
    """Русский стемминг: запрос «кота» находит «котов/кот»."""
    note = NoteFactory(user=user, title='Питомцы', content='Во дворе живут коты')

    response = auth_client.get(LIST_URL + '?search=кота')

    assert response.status_code == 200
    assert str(note.id) in _ids(response)


@_postgres
def test_capitalized_words_match_lowercase_query(auth_client, user):
    """Регресс 0012: «Кот» с заглавной в тексте находится запросом «кот»."""
    note = NoteFactory(user=user, title='Животные', content='Кот спит у окна')

    response = auth_client.get(LIST_URL + '?search=кот')

    assert response.status_code == 200
    assert str(note.id) in _ids(response)


@_postgres
def test_capitalized_query_matches_lowercase_content(auth_client, user):
    """Регресс 0012: запрос с заглавной находит текст в нижнем регистре."""
    note = NoteFactory(user=user, title='Животные', content='во дворе живёт кот')

    response = auth_client.get(LIST_URL + '?search=Кот')

    assert response.status_code == 200
    assert str(note.id) in _ids(response)


@_postgres
def test_prefix_query_matches_irregular_stems(auth_client, user):
    """Префиксный to_tsquery: «любов»/«о любви»/«девушка» находят заметку про «любви».

    Snowball-стеммер сводит «любви» к «любв», «любовь» к «любов» — лексемы не
    совпадают, поэтому полное слово «любовь» в FTS не матчится; этот кейс
    закрывает векторная ветка гибридного поиска.
    """
    note = NoteFactory(
        user=user, title='Тестовая заметка о любви', content='<p>о близости с девушкой</p>'
    )

    for q in ('любов', 'о любви', 'девушка'):
        response = auth_client.get(LIST_URL + '?search=' + q)
        assert response.status_code == 200, q
        assert str(note.id) in _ids(response), q

    response = auth_client.get(LIST_URL + '?search=любовь')
    assert response.status_code == 200
    assert str(note.id) not in _ids(response)


@_postgres
def test_websearch_operators_still_routed(auth_client, user):
    """Запросы с операторами не теряют websearch-семантику (кавычки, OR, минус)."""
    adjacent = NoteFactory(user=user, title='А', content='Здесь много слов подряд')
    NoteFactory(user=user, title='Б', content='Слов было много тут')

    response = auth_client.get(LIST_URL + '?search=' + '"слов подряд"')

    assert response.status_code == 200
    assert _ids(response) == {str(adjacent.id)}
