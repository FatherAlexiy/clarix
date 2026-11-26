"""
Тесты WS-аутентификации (JWTAuthMiddleware в apps/notes/middleware.py):
  валидный cookie-токен, невалидный/просроченный токен, отсутствие cookie,
  cookie без access_token, удалённый пользователь.

Communicator запускается через asyncio.run — тесты синхронные; БД transaction=True,
т.к. database_sync_to_async работает в отдельном соединении и видит только закоммиченное.
"""

import asyncio
from datetime import timedelta

import pytest
from channels.testing import WebsocketCommunicator
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.notes.middleware import JWTAuthMiddleware
from tests.factories import UserFactory


async def _ws_app(scope, receive, send):
    # Скоуп, который получит потребитель после middleware
    _ws_app.captured = dict(scope)
    await send({'type': 'websocket.accept'})


def _connect(cookie: str | None = None):
    """Открывает WS через реальный JWTAuthMiddleware, возвращает (connected, scope)."""
    headers = [(b'cookie', cookie.encode())] if cookie else []

    async def run():
        communicator = WebsocketCommunicator(
            JWTAuthMiddleware(_ws_app), '/ws/notes/', headers=headers
        )
        connected, _ = await communicator.connect()
        scope = dict(_ws_app.captured)
        await communicator.disconnect()
        return connected, scope

    return asyncio.run(run())


# ─── Валидный токен ───────────────────────────────────────────────────────────


@pytest.mark.django_db(transaction=True)
def test_valid_token_authenticates_user():
    user = UserFactory()
    token = RefreshToken.for_user(user)

    connected, scope = _connect(f'access_token={token.access_token}')

    assert connected is True
    assert not scope['user'].is_anonymous
    assert scope['user'].pk == user.pk
    assert 'auth_failed' not in scope


# ─── Невалидный токен ─────────────────────────────────────────────────────────


@pytest.mark.django_db(transaction=True)
def test_invalid_token_falls_back_to_anonymous():
    connected, scope = _connect('access_token=not-a-jwt')

    assert connected is True
    assert scope['user'].is_anonymous
    assert scope['auth_failed'] is True


@pytest.mark.django_db(transaction=True)
def test_expired_token_falls_back_to_anonymous():
    user = UserFactory()
    token = AccessToken.for_user(user)
    token['exp'] = int((timezone.now() - timedelta(hours=1)).timestamp())

    connected, scope = _connect(f'access_token={token}')

    assert scope['user'].is_anonymous
    assert scope['auth_failed'] is True


@pytest.mark.django_db(transaction=True)
def test_token_of_deleted_user_is_anonymous():
    user = UserFactory()
    token = str(RefreshToken.for_user(user).access_token)
    user.delete()

    connected, scope = _connect(f'access_token={token}')

    assert scope['user'].is_anonymous
    assert scope['auth_failed'] is True


@pytest.mark.django_db(transaction=True)
def test_token_of_inactive_user_is_anonymous():
    """Деактивированный (is_active=False) пользователь не получает WS-события."""
    user = UserFactory()
    token = str(RefreshToken.for_user(user).access_token)
    user.is_active = False
    user.save(update_fields=['is_active'])

    connected, scope = _connect(f'access_token={token}')

    assert scope['user'].is_anonymous
    assert scope['auth_failed'] is True


# ─── Cookie нет / без access_token ────────────────────────────────────────────


@pytest.mark.django_db(transaction=True)
def test_no_cookie_is_anonymous_without_auth_failed():
    connected, scope = _connect(None)

    assert connected is True
    assert scope['user'].is_anonymous
    assert 'auth_failed' not in scope


@pytest.mark.django_db(transaction=True)
def test_cookie_without_access_token_is_anonymous_without_auth_failed():
    connected, scope = _connect('sessionid=abc; other=1')

    assert scope['user'].is_anonymous
    assert 'auth_failed' not in scope
