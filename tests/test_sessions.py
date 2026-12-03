"""
Тесты ограничения числа refresh-сессий: каждый логин создаёт OutstandingToken,
но старейшие сверх MAX_SESSIONS_PER_USER вытесняются.
"""

import pytest
from django.test import override_settings
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

LOGIN_URL = '/api/auth/login/'


@pytest.mark.django_db
@override_settings(MAX_SESSIONS_PER_USER=3)
def test_login_prunes_sessions_beyond_limit(api_client, user):
    """После 5 логинов в таблице не более 3 outstanding-токенов этого пользователя."""
    user.set_password('StrongPass123!')
    user.save()
    api_client.cookies['csrftoken'] = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    api_client.credentials(HTTP_X_CSRFTOKEN='A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6')

    for _ in range(5):
        response = api_client.post(LOGIN_URL, {'email': user.email, 'password': 'StrongPass123!'})
        assert response.status_code == 200

    assert OutstandingToken.objects.filter(user=user).count() <= 3


@pytest.mark.django_db
@override_settings(MAX_SESSIONS_PER_USER=2)
def test_prune_keeps_newest_tokens(api_client, user):
    """Вытесняются старейшие записи: самый свежий токен последнего логина остаётся."""
    user.set_password('StrongPass123!')
    user.save()
    api_client.cookies['csrftoken'] = 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    api_client.credentials(HTTP_X_CSRFTOKEN='A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6')

    for _ in range(4):
        api_client.post(LOGIN_URL, {'email': user.email, 'password': 'StrongPass123!'})

    remaining = list(OutstandingToken.objects.filter(user=user).order_by('created_at'))
    assert len(remaining) == 2
    # последний созданный токен не вытеснен
    latest = OutstandingToken.objects.filter(user=user).order_by('-created_at').first()
    assert latest.pk == remaining[-1].pk
