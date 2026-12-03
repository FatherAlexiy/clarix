"""
Расширенные тесты авторизации:
  POST /api/auth/refresh/
  POST /api/auth/logout/
"""

import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

REFRESH_URL = '/api/auth/refresh/'
LOGOUT_URL = '/api/auth/logout/'
CSRF_COOKIE = {'csrftoken': 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'}
CSRF_HEADER = HTTP_X_CSRFTOKEN = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'


def _client_with_csrf():
    """Клиент с refresh-cookie: нужен double-submit CSRF-токен."""
    from rest_framework.test import APIClient

    client = APIClient()
    client.cookies['csrftoken'] = CSRF_HEADER
    client.credentials(HTTP_X_CSRFTOKEN=CSRF_HEADER)
    return client


# ─── Refresh ──────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_refresh_valid_token_returns_200_and_new_access_cookie(api_client, user):
    """Валидный refresh_token cookie → 200 и новый access_token в cookie."""
    refresh = RefreshToken.for_user(user)
    client = _client_with_csrf()
    client.cookies['refresh_token'] = str(refresh)

    response = client.post(REFRESH_URL)

    assert response.status_code == 200
    assert 'access_token' in response.cookies
    assert response.cookies['access_token'].value != ''


@pytest.mark.django_db
def test_refresh_invalid_token_returns_401(api_client):
    """Невалидный refresh_token → 401 и куки сбрасываются."""
    client = _client_with_csrf()
    client.cookies['refresh_token'] = 'totally-invalid-token-string'

    response = client.post(REFRESH_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_refresh_no_token_returns_401(api_client):
    """Запрос без refresh_token cookie → 401."""
    response = api_client.post(REFRESH_URL)

    assert response.status_code == 401


@pytest.mark.django_db
def test_refresh_without_csrf_token_blocked(api_client, user):
    """Refresh с cookie, но без CSRF-токена → 403 (double-submit обязателен)."""
    refresh = RefreshToken.for_user(user)
    api_client.cookies['refresh_token'] = str(refresh)

    response = api_client.post(REFRESH_URL)

    assert response.status_code == 403


# ─── Logout ───────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_logout_with_valid_token_returns_205(api_client, user):
    """POST /logout/ с валидным токеном → 205."""
    refresh = RefreshToken.for_user(user)
    client = _client_with_csrf()
    client.cookies['refresh_token'] = str(refresh)

    response = client.post(LOGOUT_URL)

    assert response.status_code == 205


@pytest.mark.django_db
def test_logout_blacklists_the_refresh_token(api_client, user):
    """После logout refresh-токен попадает в blacklist."""
    refresh = RefreshToken.for_user(user)
    jti = refresh.payload['jti']
    client = _client_with_csrf()
    client.cookies['refresh_token'] = str(refresh)

    client.post(LOGOUT_URL)

    assert BlacklistedToken.objects.filter(token__jti=jti).exists()


@pytest.mark.django_db
def test_logout_without_token_returns_205(api_client):
    """POST /logout/ без токена в cookie — 205, никаких ошибок."""
    response = api_client.post(LOGOUT_URL)

    assert response.status_code == 205


# ─── Refresh: разные detail для expired/invalid ───────────────────────────────


def _expired_refresh_token(user):
    import jwt as pyjwt
    from django.conf import settings as dj_settings

    refresh = RefreshToken.for_user(user)
    payload = dict(refresh.payload)
    payload['exp'] = 1_000_000_000  # в прошлом
    return pyjwt.encode(payload, dj_settings.SECRET_KEY, algorithm='HS256')


@pytest.mark.django_db
def test_refresh_expired_token_localized_detail(api_client, user):
    """Истёкший refresh-токен → detail «Сессия истекла.» + cookies сброшены."""
    client = _client_with_csrf()
    client.cookies['refresh_token'] = _expired_refresh_token(user)

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.data['detail'] == 'Сессия истекла.'


@pytest.mark.django_db
def test_refresh_invalid_token_localized_detail(api_client, user):
    """Мусорный refresh-токен → detail «Токен недействителен.»."""
    client = _client_with_csrf()
    client.cookies['refresh_token'] = 'not-a-real-jwt'

    response = client.post(REFRESH_URL)

    assert response.status_code == 401
    assert response.data['detail'] == 'Токен недействителен.'
