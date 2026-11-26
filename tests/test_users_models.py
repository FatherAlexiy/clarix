"""
Тесты модели пользователя: normalize_email, create_superuser (флаги),
сохранение email в lowercase через save().
"""

import pytest
from django.contrib.auth import get_user_model

from apps.users.models import CustomUserManager

User = get_user_model()


@pytest.mark.django_db
def test_normalize_email_lowercases_and_strips():
    manager = CustomUserManager()

    assert manager.normalize_email('  User@EXAMPLE.COM ') == 'user@example.com'
    assert manager.normalize_email(None) == ''


@pytest.mark.django_db
def test_create_user_saves_email_lowercase():
    user = User.objects.create_user(email='MixedCase@Example.COM', password='StrongPass123!')

    assert user.email == 'mixedcase@example.com'
    user.refresh_from_db()
    assert user.email == 'mixedcase@example.com'


@pytest.mark.django_db
def test_save_lowercases_email():
    user = User.objects.create_user(email='lower@example.com', password='StrongPass123!')
    user.email = 'CHANGED@Example.COM'
    user.save()

    user.refresh_from_db()
    assert user.email == 'changed@example.com'


@pytest.mark.django_db
def test_create_user_requires_email():
    with pytest.raises(ValueError):
        User.objects.create_user(email=None, password='StrongPass123!')


@pytest.mark.django_db
def test_create_superuser_sets_flags():
    user = User.objects.create_superuser(
        email='admin@example.com', password='AdminPass123!', username='admin'
    )

    assert user.is_staff is True
    assert user.is_superuser is True
    assert user.is_active is True


@pytest.mark.django_db
def test_create_superuser_rejects_non_staff():
    with pytest.raises(ValueError):
        User.objects.create_superuser(
            email='admin2@example.com',
            password='AdminPass123!',
            username='admin2',
            is_staff=False,
        )
