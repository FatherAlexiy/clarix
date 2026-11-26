"""
Тесты beat-задачи cleanup_token_blacklist (apps.users.tasks):
  записи blacklist/outstanding с истёкшим expires_at удаляются, живые остаются.
"""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.tasks import cleanup_token_blacklist
from tests.factories import UserFactory


def _outstanding(user, expires_at):
    """Создаёт OutstandingToken с заданным сроком (RefreshToken.for_user пишет его сам)."""
    RefreshToken.for_user(user)
    token = OutstandingToken.objects.filter(user=user).order_by('-id').first()
    token.expires_at = expires_at
    token.save()
    return token


@pytest.mark.django_db
def test_cleanup_removes_only_expired():
    user = UserFactory()
    fresh = _outstanding(user, timezone.now() + timedelta(days=1))
    expired = _outstanding(user, timezone.now() - timedelta(days=1))
    BlacklistedToken.objects.create(token=expired)
    BlacklistedToken.objects.create(token=fresh)

    result = cleanup_token_blacklist()

    assert result == {'blacklisted': 1, 'outstanding': 1}
    assert not OutstandingToken.objects.filter(pk=expired.pk).exists()
    assert not BlacklistedToken.objects.filter(token=expired).exists()
    assert OutstandingToken.objects.filter(pk=fresh.pk).exists()
    assert BlacklistedToken.objects.filter(token=fresh).exists()


@pytest.mark.django_db
def test_cleanup_on_empty_table():
    result = cleanup_token_blacklist()

    assert result == {'blacklisted': 0, 'outstanding': 0}


@pytest.mark.django_db
def test_cleanup_keeps_blacklisted_until_expiry():
    """Blacklist-запись живого refresh-токена не трогается — отзыв работает."""
    user = UserFactory()
    fresh = _outstanding(user, timezone.now() + timedelta(days=5))
    BlacklistedToken.objects.create(token=fresh)  # пользователь вышел — токен отозван

    cleanup_token_blacklist()

    assert BlacklistedToken.objects.filter(token=fresh).exists()
    assert OutstandingToken.objects.filter(pk=fresh.pk).exists()
