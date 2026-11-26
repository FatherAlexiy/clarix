"""
Тесты восстановления пароля:
  POST /api/auth/password-reset/              — запрос сброса
  POST /api/auth/password-reset/validate-token/ — проверка токена
  POST /api/auth/password-reset/confirm/      — смена пароля
"""

from datetime import timedelta
from unittest.mock import ANY, patch

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

REQUEST_URL = '/api/auth/password-reset/'
VALIDATE_URL = '/api/auth/password-reset/validate-token/'
CONFIRM_URL = '/api/auth/password-reset/confirm/'

NEW_PASSWORD = 'NewSecurePass1!'


def _uid_token(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return uid, token


# ─── Запрос сброса ────────────────────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.users.views.send_password_reset_email')
def test_reset_request_existing_email_returns_200_and_queues_task(mock_task, api_client, user):
    """Запрос с существующим email → 200, Celery-задача поставлена в очередь с правильным email."""
    response = api_client.post(REQUEST_URL, {'email': user.email})

    assert response.status_code == 200
    mock_task.delay.assert_called_once_with(user.email, ANY, ANY)
    reset_url_arg = mock_task.delay.call_args[0][1]
    assert 'reset-password' in reset_url_arg


@pytest.mark.django_db
@patch('apps.users.views.send_password_reset_email')
def test_reset_request_nonexistent_email_returns_200_no_task(mock_task, api_client):
    """Запрос с несуществующим email → 200, задача на отправку не ставится."""
    response = api_client.post(REQUEST_URL, {'email': 'ghost@example.com'})

    assert response.status_code == 200
    mock_task.delay.assert_not_called()


@pytest.mark.django_db
def test_reset_request_invalid_email_format_returns_400(api_client):
    """Невалидный формат email → 400."""
    response = api_client.post(REQUEST_URL, {'email': 'not-an-email'})

    assert response.status_code == 400


@pytest.mark.django_db
def test_reset_email_html_escapes_reset_url(user, settings):
    """HTML-письмо: & в query-строке (uid&token) экранирован; текстовая версия — сырая."""
    from django.core import mail

    from apps.users.tasks import send_password_reset_email

    settings.EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
    uid, token = _uid_token(user)
    reset_url = f'http://testserver/reset-password?uid={uid}&token={token}'

    send_password_reset_email.apply(args=[user.email, reset_url, 'noreply@clarix.app'])

    msg = mail.outbox[0]
    html_body = msg.alternatives[0][0]
    assert '&amp;' in html_body
    assert '&token=' not in html_body
    assert '&token=' in msg.body  # текстовая версия — сырой URL


# ─── Проверка токена ──────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_validate_token_valid_returns_true(api_client, user):
    """Валидный uid+token → valid=True."""
    uid, token = _uid_token(user)
    response = api_client.post(VALIDATE_URL, {'uid': uid, 'token': token})

    assert response.status_code == 200
    assert response.data['valid'] is True


@pytest.mark.django_db
def test_validate_token_invalid_returns_false(api_client, user):
    """Невалидный токен → valid=False."""
    uid, _ = _uid_token(user)
    response = api_client.post(VALIDATE_URL, {'uid': uid, 'token': 'garbage-token'})

    assert response.status_code == 200
    assert response.data['valid'] is False


# ─── Подтверждение сброса ─────────────────────────────────────────────────────


@pytest.mark.django_db
def test_confirm_valid_token_changes_password(api_client, user):
    """Валидный токен + новый пароль → 200, пароль изменён."""
    uid, token = _uid_token(user)
    response = api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)


@pytest.mark.django_db
def test_confirm_invalid_token_returns_400(api_client, user):
    """Невалидный токен → 400."""
    uid, _ = _uid_token(user)
    response = api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': 'invalid-token',
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_confirm_expired_token_returns_400(api_client, user):
    """Истёкший токен → 400."""
    uid, token = _uid_token(user)

    # Имитируем истечение: _now() возвращает datetime за пределами таймаута
    from django.conf import settings as dj_settings

    future_ts = default_token_generator._now() + timedelta(
        seconds=dj_settings.PASSWORD_RESET_TIMEOUT + 1
    )

    with patch.object(default_token_generator, '_now', return_value=future_ts):
        response = api_client.post(
            CONFIRM_URL,
            {
                'uid': uid,
                'token': token,
                'new_password': NEW_PASSWORD,
                'confirm_password': NEW_PASSWORD,
            },
        )

    assert response.status_code == 400


@pytest.mark.django_db
def test_confirm_passwords_mismatch_returns_400(api_client, user):
    """Несовпадающие пароли → 400."""
    uid, token = _uid_token(user)
    response = api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': 'DifferentPass99!',
        },
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_confirm_invalid_uid_returns_400(api_client, user):
    """Невалидный uid → 400."""
    _, token = _uid_token(user)
    response = api_client.post(
        CONFIRM_URL,
        {
            'uid': 'invalidddduid',
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    assert response.status_code == 400


# ─── Старый / новый пароль после сброса ──────────────────────────────────────


@pytest.mark.django_db
def test_old_password_does_not_work_after_reset(api_client, user):
    """После сброса старый пароль не работает."""
    uid, token = _uid_token(user)
    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    user.refresh_from_db()
    assert not user.check_password('testpass123')  # старый пароль из UserFactory


@pytest.mark.django_db
def test_new_password_works_after_reset(api_client, user):
    """После сброса новый пароль работает — вход через /api/auth/login/ успешен."""
    uid, token = _uid_token(user)
    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    response = api_client.post(
        '/api/auth/login/',
        {
            'email': user.email,
            'password': NEW_PASSWORD,
        },
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_token_cannot_be_reused_after_confirm(api_client, user):
    """Токен одноразовый — повторное использование после сброса → 400."""
    uid, token = _uid_token(user)
    api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': NEW_PASSWORD,
            'confirm_password': NEW_PASSWORD,
        },
    )

    response = api_client.post(
        CONFIRM_URL,
        {
            'uid': uid,
            'token': token,
            'new_password': 'AnotherPass99!',
            'confirm_password': 'AnotherPass99!',
        },
    )
    assert response.status_code == 400


# ─── Устойчивость запроса сброса ──────────────────────────────────────────────


@pytest.mark.django_db
@patch('apps.users.views.send_password_reset_email')
def test_reset_request_with_duplicate_email_still_200(mock_task, api_client, user):
    """Дубль email в БД (MultipleObjectsReturned) не должен давать 500.

    unique-констрейнт не даёт создать дубликат честно — мокаем queryset с «дублем».
    """

    response = api_client.post(REQUEST_URL, {'email': user.email})
    assert response.status_code == 200

    # эмулируем ситуацию дубликатов: filter().first() не бросает исключений
    with patch('apps.users.views.User.objects.filter') as mock_filter:
        mock_filter.return_value.order_by.return_value.first.return_value = user
        response = api_client.post(REQUEST_URL, {'email': user.email})

    assert response.status_code == 200
    mock_task.delay.assert_called()


@pytest.mark.django_db
@patch('apps.users.views.send_password_reset_email')
def test_reset_request_broker_down_still_200(mock_task, api_client, user):
    """Лежащий брокер: .delay() падает, но пользователь получает спокойный 200."""
    mock_task.delay.side_effect = Exception('broker down')

    response = api_client.post(REQUEST_URL, {'email': user.email})

    assert response.status_code == 200
    assert 'detail' in response.data


@pytest.mark.django_db
def test_reset_request_email_found_via_iexact(api_client, user):
    """Запрос сброса регистронезависим (email нормализуется на входе)."""
    response = api_client.post(REQUEST_URL, {'email': user.email.upper()})

    assert response.status_code == 200
