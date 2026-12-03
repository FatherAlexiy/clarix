"""Healthcheck-эндпоинт приложения: GET /api/health/."""

import pytest

HEALTH = '/api/health/'


@pytest.mark.django_db
def test_health_returns_200_when_ok(api_client):
    response = api_client.get(HEALTH)

    assert response.status_code == 200
    assert response.json()['status'] == 'ok'


@pytest.mark.django_db
def test_health_details_for_staff(auth_client, user, django_user_model):
    """staff-пользователь видит разбор по компонентам."""
    django_user_model.objects.filter(pk=user.pk).update(is_staff=True)

    response = auth_client.get(HEALTH)

    assert response.status_code == 200
    assert response.json()['status'] == 'ok'
    assert response.json()['db'] == 'ok'
    assert response.json()['cache'] == 'ok'
    assert response.json()['broker'] == 'ok'


@pytest.mark.django_db
def test_health_returns_503_when_broker_down(api_client, monkeypatch):
    """Брокер Celery недоступен → degraded (AI-задачи и гибридный поиск не работают)."""

    def broken_from_url(*args, **kwargs):
        raise ConnectionError('broker down')

    monkeypatch.setattr('config.views.redis.from_url', broken_from_url)

    response = api_client.get(HEALTH)

    assert response.status_code == 503
    assert response.json()['status'] == 'degraded'
    assert 'broker' not in response.json()  # детали анониму не отдаются


@pytest.mark.django_db
def test_health_returns_503_when_cache_down(api_client, settings):
    settings.CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
        }
    }

    response = api_client.get(HEALTH)

    assert response.status_code == 503
    assert response.json()['status'] == 'degraded'
    assert 'cache' not in response.json()
