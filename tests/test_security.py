"""
Тесты безопасности: инвалидация токенов после смены/сброса пароля.
"""

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

CHANGE_URL = '/api/auth/change-password/'
CONFIRM_URL = '/api/auth/password-reset/confirm/'

OLD_PASS = 'testpass123'
NEW_PASS = 'NewSecurePass99!'


def _uid_token(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return uid, token


# ─── Смена пароля ────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_blacklists_all_outstanding_tokens(auth_client, user):
    """После смены пароля все ранее выданные refresh-токены попадают в blacklist."""
    RefreshToken.for_user(user)
    RefreshToken.for_user(user)

    auth_client.post(
        CHANGE_URL,
        {
            'current_password': OLD_PASS,
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    blacklisted_count = BlacklistedToken.objects.filter(token__user=user).count()
    assert blacklisted_count >= 2, (
        f'Ожидалось минимум 2 заблокированных токена, найдено: {blacklisted_count}'
    )


@pytest.mark.django_db
def test_change_password_blacklists_specific_tokens(auth_client, user):
    """Конкретные JTI ранее выданных токенов оказываются в blacklist после смены пароля."""
    refresh1 = RefreshToken.for_user(user)
    refresh2 = RefreshToken.for_user(user)
    jti1 = refresh1.payload['jti']
    jti2 = refresh2.payload['jti']

    auth_client.post(
        CHANGE_URL,
        {
            'current_password': OLD_PASS,
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert BlacklistedToken.objects.filter(token__jti=jti1).exists(), (
        'Токен 1 должен быть в blacklist'
    )
    assert BlacklistedToken.objects.filter(token__jti=jti2).exists(), (
        'Токен 2 должен быть в blacklist'
    )


# ─── Сброс пароля ────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_reset_password_confirm_blacklists_all_outstanding_tokens(api_client, user):
    """После успешного сброса пароля все ранее выданные refresh-токены попадают в blacklist."""
    RefreshToken.for_user(user)
    RefreshToken.for_user(user)

    uid, token = _uid_token(user)
    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    blacklisted_count = BlacklistedToken.objects.filter(token__user=user).count()
    assert blacklisted_count >= 2, (
        f'Ожидалось минимум 2 заблокированных токена, найдено: {blacklisted_count}'
    )


@pytest.mark.django_db
def test_reset_password_confirm_blacklists_specific_tokens(api_client, user):
    """Конкретные JTI ранее выданных токенов оказываются в blacklist после сброса пароля."""
    refresh1 = RefreshToken.for_user(user)
    refresh2 = RefreshToken.for_user(user)
    jti1 = refresh1.payload['jti']
    jti2 = refresh2.payload['jti']

    uid, token = _uid_token(user)
    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert BlacklistedToken.objects.filter(token__jti=jti1).exists(), (
        'Токен 1 должен быть в blacklist'
    )
    assert BlacklistedToken.objects.filter(token__jti=jti2).exists(), (
        'Токен 2 должен быть в blacklist'
    )


@pytest.mark.django_db
def test_reset_password_failed_confirm_does_not_blacklist_tokens(api_client, user):
    """При неверном токене сброса ни один токен не попадает в blacklist."""
    RefreshToken.for_user(user)
    uid, _ = _uid_token(user)

    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': 'invalid-garbage-token',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert not BlacklistedToken.objects.filter(token__user=user).exists()


# ─── Origin/Referer проверка на мутациях (CSRF для cookie-аутентификации) ─────

REGISTER = '/api/auth/register/'
ORIGIN_PAYLOAD = {
    'email': 'origin-test@example.com',
    'username': 'origintest',
    'password': 'StrongPass1',
}


@pytest.mark.django_db
def test_cross_origin_post_blocked(api_client):
    """POST с чужим Origin → 403 (CSRF-защита cookie-аутентификации)."""
    response = api_client.post(REGISTER, ORIGIN_PAYLOAD, HTTP_ORIGIN='https://evil.example')

    assert response.status_code == 403


@pytest.mark.django_db
def test_referer_from_foreign_origin_blocked(api_client):
    """POST с чужим Referer (Origin отсутствует) → 403."""
    response = api_client.post(REGISTER, ORIGIN_PAYLOAD, HTTP_REFERER='https://evil.example/form')

    assert response.status_code == 403


@pytest.mark.django_db
def test_same_origin_post_allowed(api_client):
    """POST с Origin этого же сайта проходит."""
    response = api_client.post(REGISTER, ORIGIN_PAYLOAD, HTTP_ORIGIN='http://testserver')

    assert response.status_code == 201


@pytest.mark.django_db
def test_post_without_origin_allowed(api_client):
    """Не-браузерные клиенты (curl/API) без Origin/Referer не блокируются."""
    response = api_client.post(REGISTER, ORIGIN_PAYLOAD)

    assert response.status_code == 201


@pytest.mark.django_db
def test_get_with_foreign_origin_allowed(api_client):
    """Проверка только на мутациях: GET с чужим Origin не блокируется."""
    response = api_client.get('/api/health/', HTTP_ORIGIN='https://evil.example')

    assert response.status_code in (200, 503)  # health проверяет брокер: в CI он есть/нет
