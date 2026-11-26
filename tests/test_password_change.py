"""
Тесты смены пароля авторизованным пользователем:
  POST /api/auth/change-password/
"""

import pytest

CHANGE_URL = '/api/auth/change-password/'
NEW_PASS = 'NewSecure99!'


# ─── Успешная смена ───────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_valid_data_returns_200(auth_client, user):
    """Правильные данные → 200, пароль изменён."""
    response = auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASS)


# ─── Неверный текущий пароль ──────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_wrong_current_returns_400(auth_client, user):
    """Неверный текущий пароль → 400."""
    response = auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'WrongPassword!',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert response.status_code == 400
    user.refresh_from_db()
    assert not user.check_password(NEW_PASS)


# ─── Несовпадающие пароли ─────────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_mismatch_confirm_returns_400(auth_client, user):
    """Новый пароль и подтверждение не совпадают → 400."""
    response = auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': NEW_PASS,
            'confirm_password': 'DifferentPass99!',
        },
    )

    assert response.status_code == 400


# ─── Новый совпадает с текущим ────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_same_as_current_returns_400(auth_client, user):
    """Новый пароль совпадает с текущим → 400."""
    response = auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': 'testpass123',
            'confirm_password': 'testpass123',
        },
    )

    assert response.status_code == 400


# ─── Слишком короткий пароль ──────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_too_short_returns_400(auth_client, user):
    """Новый пароль короче 8 символов → 400 (валидатор сериализатора)."""
    response = auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': 'short',
            'confirm_password': 'short',
        },
    )

    assert response.status_code == 400


# ─── Без авторизации ──────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_change_password_unauthenticated_returns_401(api_client):
    """Запрос без токена → 401."""
    response = api_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    assert response.status_code == 401


# ─── Старый/новый пароль после смены ─────────────────────────────────────────


@pytest.mark.django_db
def test_old_password_rejected_after_change(auth_client, user):
    """После смены старый пароль не работает для входа."""
    auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    user.refresh_from_db()
    assert not user.check_password('testpass123')


@pytest.mark.django_db
def test_new_password_works_after_change(auth_client, user, api_client):
    """После смены новый пароль работает для входа через /api/auth/login/."""
    auth_client.post(
        CHANGE_URL,
        {
            'current_password': 'testpass123',
            'new_password': NEW_PASS,
            'confirm_password': NEW_PASS,
        },
    )

    response = api_client.post(
        '/api/auth/login/',
        {
            'email': user.email,
            'password': NEW_PASS,
        },
    )
    assert response.status_code == 200
    assert 'access_token' in response.cookies
