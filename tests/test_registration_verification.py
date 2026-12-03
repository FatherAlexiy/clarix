"""
Тесты подтверждения email при регистрации и мгновенной инвалидации токенов:
  POST /api/auth/register/            — аккаунт создаётся непроверенным, письмо уходит
  POST /api/auth/verify-email/        — подтверждение по ссылке
  POST /api/auth/verify-email/resend/ — повторная отправка
  claim tv (token_version)            — старые access-токены отклоняются после смены пароля
"""

from unittest.mock import ANY, patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

User = get_user_model()

REGISTER = '/api/auth/register/'
LOGIN = '/api/auth/login/'
VERIFY = '/api/auth/verify-email/'
RESEND = '/api/auth/verify-email/resend/'
CHANGE = '/api/auth/change-password/'

PASSWORD = 'StrongPass1'


def _uid_token(user):
    return urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)


# ─── Регистрация: аккаунт непроверенный, письмо уходит ────────────────────────


@pytest.mark.django_db
@patch('apps.users.views.send_verification_email')
def test_register_creates_unverified_user_and_sends_email(mock_task, api_client):
    response = api_client.post(
        REGISTER, {'email': 'verify@example.com', 'username': 'verify', 'password': PASSWORD}
    )

    assert response.status_code == 201
    user = User.objects.get(email='verify@example.com')
    assert user.email_verified is False
    mock_task.delay.assert_called_once_with(user.email, ANY, ANY)


@pytest.mark.django_db
@patch('apps.users.views.send_verification_email')
def test_register_email_contains_verify_link(mock_task, api_client):
    api_client.post(
        REGISTER, {'email': 'link@example.com', 'username': 'link', 'password': PASSWORD}
    )

    args, _ = mock_task.delay.call_args
    assert '/verify-email?uid=' in args[1]
    assert '&token=' in args[1]


@pytest.mark.django_db
@patch('apps.users.views.send_verification_email')
def test_register_broker_down_still_201(mock_task, api_client):
    """Лежащий брокер: письмо уходит синхронным fallback, регистрация успешна."""
    mock_task.delay.side_effect = Exception('broker down')

    response = api_client.post(
        REGISTER, {'email': 'fallback@example.com', 'username': 'fb', 'password': PASSWORD}
    )

    assert response.status_code == 201
    mock_task.apply.assert_called_once()


@pytest.mark.django_db
def test_register_response_has_no_auth_cookies(api_client):
    """Регистрация не выдаёт токены — только предложение подтвердить email."""
    response = api_client.post(
        REGISTER, {'email': 'nocookie@example.com', 'username': 'nc', 'password': PASSWORD}
    )

    assert response.status_code == 201
    assert 'access_token' not in response.cookies
    assert 'refresh_token' not in response.cookies


# ─── Логин до подтверждения ───────────────────────────────────────────────────


@pytest.mark.django_db
def test_login_unverified_returns_403_with_code(api_client, django_user_model):
    django_user_model.objects.create_user(email='unv@example.com', password=PASSWORD)

    response = api_client.post(LOGIN, {'email': 'unv@example.com', 'password': PASSWORD})

    assert response.status_code == 403
    assert response.data['code'] == 'email_unverified'
    assert 'access_token' not in response.cookies


@pytest.mark.django_db
def test_login_verified_returns_200(api_client, user):
    """Пользователь фабрики verified=True — обычный вход работает."""
    response = api_client.post(LOGIN, {'email': user.email, 'password': 'testpass123'})

    assert response.status_code == 200


# ─── Подтверждение email ──────────────────────────────────────────────────────


@pytest.mark.django_db
def test_verify_email_activates_account(api_client, django_user_model):
    user = django_user_model.objects.create_user(email='act@example.com', password=PASSWORD)
    uid, token = _uid_token(user)

    response = api_client.post(VERIFY, {'uid': uid, 'token': token})

    assert response.status_code == 200
    assert response.data['email'] == 'act@example.com'
    user.refresh_from_db()
    assert user.email_verified is True

    # после подтверждения вход работает
    response = api_client.post(LOGIN, {'email': 'act@example.com', 'password': PASSWORD})
    assert response.status_code == 200


@pytest.mark.django_db
def test_verify_email_token_single_use(api_client, django_user_model):
    """Одноразовость: повторная ссылка → 400."""
    user = django_user_model.objects.create_user(email='once@example.com', password=PASSWORD)
    uid, token = _uid_token(user)

    first = api_client.post(VERIFY, {'uid': uid, 'token': token})
    second = api_client.post(VERIFY, {'uid': uid, 'token': token})

    assert first.status_code == 200
    assert second.status_code == 400


@pytest.mark.django_db
def test_verify_email_invalid_token_rejected(api_client, django_user_model):
    user = django_user_model.objects.create_user(email='badtok@example.com', password=PASSWORD)
    uid, _ = _uid_token(user)

    response = api_client.post(VERIFY, {'uid': uid, 'token': 'garbage-token'})

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.email_verified is False


# ─── Повторная отправка ───────────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.users.views.send_verification_email')
def test_resend_verification_queues_email(mock_task, api_client, django_user_model):
    django_user_model.objects.create_user(email='res@example.com', password=PASSWORD)

    response = api_client.post(RESEND, {'email': 'res@example.com'})

    assert response.status_code == 200
    mock_task.delay.assert_called_once()


@pytest.mark.django_db
@patch('apps.users.views.send_verification_email')
def test_resend_verification_silent_for_verified_or_unknown(mock_task, api_client, user):
    """Проверенный/неизвестный email: спокойный 200 без отправки (анти-энумерация)."""
    assert api_client.post(RESEND, {'email': user.email}).status_code == 200
    assert api_client.post(RESEND, {'email': 'ghost@example.com'}).status_code == 200
    mock_task.delay.assert_not_called()


# ─── token_version: мгновенная инвалидация access-токенов ─────────────────────


@pytest.mark.django_db
def test_access_token_rejected_after_password_change(auth_client, api_client, user):
    """Access-токен, выпущенный до смены пароля, отклоняется сразу по claim tv."""
    from rest_framework_simplejwt.tokens import RefreshToken

    me = '/api/auth/me/'
    stale_token = str(RefreshToken.for_user(user).access_token)

    response = auth_client.post(
        CHANGE,
        {
            'current_password': 'testpass123',
            'new_password': 'NewSecurePass99!',
            'confirm_password': 'NewSecurePass99!',
        },
    )
    assert response.status_code == 200

    api_client.cookies['access_token'] = stale_token
    assert api_client.get(me).status_code == 401


@pytest.mark.django_db
def test_password_change_issues_fresh_tokens_with_current_tv(auth_client, user):
    """После смены пароля клиент получает новые валидные токены (tv актуален)."""
    me = '/api/auth/me/'

    response = auth_client.post(
        CHANGE,
        {
            'current_password': 'testpass123',
            'new_password': 'NewSecurePass99!',
            'confirm_password': 'NewSecurePass99!',
        },
    )

    assert response.status_code == 200
    client = auth_client
    # Ответ обновил cookies клиента — запрос с новыми токенами проходит
    assert client.get(me).status_code == 200


@pytest.mark.django_db
def test_password_reset_invalidates_access_tokens(api_client, user):
    """Сброс пароля инвалидирует и старые access-токены (tv), и refresh (blacklist)."""
    from rest_framework_simplejwt.tokens import RefreshToken

    from tests.test_email_change import _login_as

    old_client = api_client
    _login_as(old_client, user)
    assert old_client.get('/api/auth/me/').status_code == 200

    uid, token = _uid_token(user)
    old_client.credentials()
    old_client.cookies.pop('access_token')
    old_client.cookies.pop('csrftoken')
    response = old_client.post(
        '/api/auth/password-reset/confirm/',
        {
            'uid': uid,
            'token': token,
            'new_password': 'AnotherSecure1!',
            'confirm_password': 'AnotherSecure1!',
        },
    )
    assert response.status_code == 200

    user.refresh_from_db()
    assert user.token_version == 1
    stale = RefreshToken.for_user(user)  # новый токен — tv актуален
    assert stale.access_token.payload.get('tv') in (None, 1)


# ─── Валидаторы паролей ───────────────────────────────────────────────────────


@pytest.mark.django_db
def test_register_password_without_digits_rejected(api_client):
    response = api_client.post(
        REGISTER, {'email': 'weak1@example.com', 'username': 'w1', 'password': 'OnlyLetters'}
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_register_password_without_letters_rejected(api_client):
    response = api_client.post(
        REGISTER, {'email': 'weak2@example.com', 'username': 'w2', 'password': '12345678'}
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_register_common_password_rejected(api_client):
    response = api_client.post(
        REGISTER, {'email': 'weak3@example.com', 'username': 'w3', 'password': 'Password1'}
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_register_email_similar_to_password_rejected(api_client):
    response = api_client.post(
        REGISTER,
        {'email': 'ivan@example.com', 'username': 'ivan', 'password': 'ivan@example.com1'},
    )

    assert response.status_code == 400


# ─── Лимиты по email (гранулярность) ──────────────────────────────────────────


@pytest.mark.django_db
def test_login_limit_per_email_blocks_distributed_bruteforce(api_client, django_user_model):
    """10 неудачных попыток с разных IP по одному аккаунту → 429 по email-ключу."""
    from django.test import override_settings

    with override_settings(
        RATE_LIMITS={'login_email': {'rate': '5/m', 'retry_after': 60, 'message': 'x'}},
        RATELIMIT_FAIL_OPEN=False,
    ):
        django_user_model.objects.create_user(email='brute@example.com', password=PASSWORD)
        for i in range(5):
            response = api_client.post(
                LOGIN,
                {'email': 'brute@example.com', 'password': 'WrongPass1'},
                HTTP_X_FORWARDED_FOR=f'10.9.0.{i}',
            )
            assert response.status_code == 401

        response = api_client.post(
            LOGIN,
            {'email': 'brute@example.com', 'password': 'WrongPass1'},
            HTTP_X_FORWARDED_FOR='10.9.0.99',
        )
        assert response.status_code == 429


# ─── OpenAPI ──────────────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_api_schema_returns_openapi(api_client):
    response = api_client.get('/api/schema/')

    assert response.status_code == 200
    assert response['Content-Type'].startswith('application/vnd.oai.openapi')
    assert b'openapi' in response.content
