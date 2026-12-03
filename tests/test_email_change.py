"""Смена email с подтверждением (pending_email), вкладка «Лимиты» (/usage/),
локализованная ошибка логина."""

import pytest
from django.core import mail
from django.core.cache import cache

ME = '/api/auth/me/'
USAGE = '/api/auth/usage/'
EMAIL_CONFIRM = '/api/auth/email/confirm/'
LOGIN = '/api/auth/login/'

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


@pytest.fixture(autouse=True)
def _celery_eager(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.CELERY_TASK_EAGER_PROPAGATES = True


# ─── PATCH /me/: email → pending_email ───────────────────────────────────────


def test_email_change_goes_to_pending_not_applied(auth_client, user):
    response = auth_client.patch(ME, {'email': 'new@example.com'}, format='json')

    assert response.status_code == 200
    assert response.data['pending_email'] == 'new@example.com'
    user.refresh_from_db()
    assert user.email != 'new@example.com'
    assert user.pending_email == 'new@example.com'
    assert len(mail.outbox) == 1
    assert 'new@example.com' in mail.outbox[0].to


def test_email_change_same_email_not_queued(auth_client, user):
    response = auth_client.patch(ME, {'email': user.email}, format='json')

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.pending_email is None
    assert len(mail.outbox) == 0


def test_email_change_to_taken_email_rejected(auth_client, user, other_user):
    response = auth_client.patch(ME, {'email': other_user.email}, format='json')

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.pending_email is None


def test_username_update_applies_immediately(auth_client, user):
    response = auth_client.patch(ME, {'username': 'clarix-fan'}, format='json')

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.username == 'clarix-fan'


# ─── POST /email/confirm/ ────────────────────────────────────────────────────


def _confirm_payload(user, token):
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    return {'uid': urlsafe_base64_encode(force_bytes(user.pk)), 'token': token}


def test_email_confirm_flow_applies_new_email(api_client, user):
    from django.contrib.auth.tokens import default_token_generator

    _login_as(api_client, user)

    api_client.patch(ME, {'email': 'final@example.com'}, format='json')
    user.refresh_from_db()

    response = api_client.post(
        EMAIL_CONFIRM, _confirm_payload(user, default_token_generator.make_token(user))
    )

    assert response.status_code == 200
    assert response.data['email'] == 'final@example.com'
    user.refresh_from_db()
    assert user.email == 'final@example.com'
    assert user.pending_email is None


def _access_cookie(user):
    from rest_framework_simplejwt.tokens import RefreshToken

    return str(RefreshToken.for_user(user).access_token)


def _login_as(api_client, user):
    """Cookie-аутентификация с double-submit CSRF (как это делает фронт)."""
    api_client.cookies['access_token'] = _access_cookie(user)
    api_client.cookies['csrftoken'] = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    api_client.credentials(HTTP_X_CSRFTOKEN='A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6')


def test_email_confirm_invalid_token_rejected(api_client, user):
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    user.pending_email = 'x@example.com'
    user.save(update_fields=['pending_email'])

    payload = {
        'uid': urlsafe_base64_encode(force_bytes(user.pk)),
        'token': 'broken-token',
    }
    response = api_client.post(EMAIL_CONFIRM, payload)

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.email != 'x@example.com'


def test_email_confirm_without_pending_email_rejected(api_client, user):
    from django.contrib.auth.tokens import default_token_generator

    response = api_client.post(
        EMAIL_CONFIRM, _confirm_payload(user, default_token_generator.make_token(user))
    )

    assert response.status_code == 400


def test_email_confirm_race_with_taken_email_rejected(api_client, user, django_user_model):
    from django.contrib.auth.tokens import default_token_generator

    user.pending_email = 'race@example.com'
    user.save(update_fields=['pending_email'])
    django_user_model.objects.create_user(email='race@example.com', password='testpass123')

    response = api_client.post(
        EMAIL_CONFIRM, _confirm_payload(user, default_token_generator.make_token(user))
    )

    assert response.status_code == 409
    user.refresh_from_db()
    assert user.pending_email == 'race@example.com'


# ─── GET /usage/ ─────────────────────────────────────────────────────────────


def test_usage_returns_counts_and_limits(auth_client, user):
    from tests.factories import NoteFactory

    NoteFactory(user=user, is_archived=True)
    NoteFactory(user=user, is_public=True)
    NoteFactory(user=user)

    response = auth_client.get(USAGE)

    assert response.status_code == 200
    assert response.data['notes'] == {'total': 3, 'archived': 1, 'public': 1}
    assert response.data['sessions']['max'] >= 1
    assert response.data['sessions']['active'] >= 1
    assert 'note_create' in response.data['limits']


def test_usage_requires_auth(api_client):
    assert api_client.get(USAGE).status_code == 401


# ─── POST /login/: понятная ошибка ───────────────────────────────────────────


def test_login_wrong_password_returns_localized_detail(api_client, user):
    response = api_client.post(LOGIN, {'email': user.email, 'password': 'WrongPassword!'})

    assert response.status_code == 401
    assert response.data['detail'] == 'Неверный email или пароль.'


def test_login_wrong_email_returns_localized_detail(api_client):
    response = api_client.post(LOGIN, {'email': 'nobody@example.com', 'password': 'testpass123'})

    assert response.status_code == 401
    assert response.data['detail'] == 'Неверный email или пароль.'


def test_email_confirm_token_not_reusable(api_client, user):
    """Одноразовость: повторное подтверждение тем же token → 400."""
    from django.contrib.auth.tokens import default_token_generator

    _login_as(api_client, user)

    api_client.patch(ME, {'email': 'once@example.com'}, format='json')
    user.refresh_from_db()

    payload = _confirm_payload(user, default_token_generator.make_token(user))
    first = api_client.post(EMAIL_CONFIRM, payload)
    assert first.status_code == 200

    # Восстанавливаем pending_email и пробуем переиспользовать тот же token
    user.pending_email = 'twice@example.com'
    user.save(update_fields=['pending_email'])
    second = api_client.post(EMAIL_CONFIRM, payload)

    assert second.status_code == 400
    user.refresh_from_db()
    assert user.email == 'once@example.com'


def test_cancel_pending_email_clears_it(auth_client, user):
    """Кнопка «Отменить смену email»: pending_email сбрасывается."""
    auth_client.patch(ME, {'email': 'pending@example.com'}, format='json')
    user.refresh_from_db()
    assert user.pending_email == 'pending@example.com'

    response = auth_client.post('/api/auth/email/cancel/')

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.pending_email is None


def test_cancel_pending_email_without_pending_rejected(auth_client, user):
    response = auth_client.post('/api/auth/email/cancel/')

    assert response.status_code == 400


def test_username_optional_blank_saved_as_empty(auth_client, user):
    """Имя опционально: профиль без имени (пустая строка) сохраняется успешно."""
    response = auth_client.patch(ME, {'username': '   '}, format='json')

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.username == ''
