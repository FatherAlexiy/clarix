import warnings

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from tests.factories import NoteFactory, UserFactory


@pytest.fixture(scope='session', autouse=True)
def _sweep_leaked_db_connections(django_db_setup):
    """Зависит от django_db_setup: финализер сработает ДО удаления тестовой БД.

    database_sync_to_async в asgiref 3.13 исполняет синхронный код в потоке-исполнителе:
    его DatabaseWrapper переживает asyncio.run, оставляя открытый коннект к test_clarix,
    и pytest-django не может сделать DROP DATABASE («database is being accessed by other users»).
    """
    yield
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        _sweep_db_connections()


def _sweep_db_connections():
    import gc
    from contextlib import suppress

    from django.db.backends.base.base import BaseDatabaseWrapper

    gc.collect()
    for obj in gc.get_objects():
        if isinstance(obj, BaseDatabaseWrapper):
            raw = getattr(obj, 'connection', None)
            if raw is not None:
                try:
                    obj.close()
                except Exception:
                    with suppress(Exception):
                        raw.close()


@pytest.fixture(autouse=True)
def locmem_cache(settings):
    """Заменяем Redis-кэш на in-memory для всех тестов и сбрасываем счётчики rate limit."""
    settings.CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'test-cache',
        }
    }
    cache.clear()


# ─── HTTP clients ─────────────────────────────────────────────────────────────


@pytest.fixture
def api_client():
    """Неаутентифицированный API-клиент."""
    return APIClient()


@pytest.fixture
def auth_client(user):
    """APIClient с cookie access_token для пользователя `user`.

    Cookie-аутентификация требует double-submit CSRF: cookie csrftoken + заголовок.
    """
    client = APIClient()
    token = RefreshToken.for_user(user)
    client.cookies['access_token'] = str(token.access_token)
    client.cookies['csrftoken'] = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    client.credentials(HTTP_X_CSRFTOKEN='A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6')
    return client


@pytest.fixture
def other_auth_client(other_user):
    """APIClient с cookie access_token для пользователя `other_user`."""
    client = APIClient()
    token = RefreshToken.for_user(other_user)
    client.cookies['access_token'] = str(token.access_token)
    client.cookies['csrftoken'] = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    client.credentials(HTTP_X_CSRFTOKEN='A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6')
    return client


# ─── Users ────────────────────────────────────────────────────────────────────


@pytest.fixture
def user(db):
    """Обычный аутентифицированный пользователь."""
    return UserFactory()


@pytest.fixture
def other_user(db):
    """Второй пользователь — для тестирования изоляции данных."""
    return UserFactory()


# ─── Notes ────────────────────────────────────────────────────────────────────


@pytest.fixture
def note(user):
    """Заметка, принадлежащая `user` (создаётся через ORM, без Celery)."""
    return NoteFactory(user=user)
