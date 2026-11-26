import time

import pytest
from django.core.cache import cache
from django.test import override_settings

REGISTER = '/api/auth/register/'
LOGIN = '/api/auth/login/'
USAGE = '/api/auth/usage/'
PASSWORD_RESET = '/api/auth/password-reset/'

_LOCMEM_CACHE = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'ratelimit-tests',
    }
}


@pytest.fixture(autouse=True)
def _stable_ratelimit_window(monkeypatch):
    """Фиксирует time.time на 20-й секунде текущего минутного окна.

    Окно django-ratelimit — бакет int(time // period): запросы, пересёкшие
    границу минуты, начинают новый бакет и счётчик сбрасывается — тест флакует
    (примерно раз в три прогона полного набора).
    """
    frozen = (int(time.time()) // 60) * 60 + 20
    monkeypatch.setattr(time, 'time', lambda: frozen)


# ─── Регистрация ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_REGISTER_RATE='5/m',
    RATELIMIT_FAIL_OPEN=False,
)
def test_register_rate_limit_on_6th_request(api_client):
    """5 регистраций проходят, шестая возвращает 429 (без XFF при NUM_PROXIES=0)."""
    cache.clear()

    for i in range(5):
        response = api_client.post(
            REGISTER,
            {
                'email': f'rl_reg{i}@example.com',
                'username': f'rl_reg{i}',
                'password': 'StrongPass123!',
            },
            HTTP_X_FORWARDED_FOR='10.0.0.1',
        )
        assert response.status_code == 201, (
            f'Запрос {i + 1} должен вернуть 201, получен {response.status_code}'
        )

    response = api_client.post(
        REGISTER,
        {'email': 'rl_reg99@example.com', 'username': 'rl_reg99', 'password': 'StrongPass123!'},
        HTTP_X_FORWARDED_FOR='10.0.0.1',
    )
    assert response.status_code == 429


# ─── Логин ────────────────────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_LOGIN_RATE='10/m',
    RATELIMIT_FAIL_OPEN=False,
)
def test_login_rate_limit_on_11th_request(api_client):
    """10 попыток входа с одного IP проходят, одиннадцатая возвращает 429."""
    cache.clear()

    for i in range(10):
        response = api_client.post(
            LOGIN,
            {'email': 'nouser@example.com', 'password': 'WrongPassword!'},
            HTTP_X_FORWARDED_FOR='10.0.0.2',
        )
        assert response.status_code == 401, (
            f'Запрос {i + 1} должен вернуть 401, получен {response.status_code}'
        )

    response = api_client.post(
        LOGIN,
        {'email': 'nouser@example.com', 'password': 'WrongPassword!'},
        HTTP_X_FORWARDED_FOR='10.0.0.2',
    )
    assert response.status_code == 429


# ─── Сброс пароля ─────────────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_PASSWORD_RESET_RATE='3/m',
    RATELIMIT_FAIL_OPEN=False,
)
def test_password_reset_rate_limit_on_4th_request(api_client):
    """3 запроса сброса пароля с одного IP проходят, четвёртый возвращает 429."""
    cache.clear()

    for i in range(3):
        response = api_client.post(
            PASSWORD_RESET,
            {'email': 'nobody@example.com'},
            HTTP_X_FORWARDED_FOR='10.0.0.3',
        )
        assert response.status_code == 200, (
            f'Запрос {i + 1} должен вернуть 200, получен {response.status_code}'
        )

    response = api_client.post(
        PASSWORD_RESET,
        {'email': 'nobody@example.com'},
        HTTP_X_FORWARDED_FOR='10.0.0.3',
    )
    assert response.status_code == 429


# ─── Поля ответа ──────────────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_REGISTER_RATE='2/m',
    RATELIMIT_FAIL_OPEN=False,
)
def test_rate_limit_response_contains_message_field(api_client):
    """Ответ 429 содержит поле message с понятным текстом."""
    cache.clear()

    for i in range(2):
        api_client.post(
            REGISTER,
            {
                'email': f'rl_msg{i}@example.com',
                'username': f'rl_msg{i}',
                'password': 'StrongPass123!',
            },
            HTTP_X_FORWARDED_FOR='10.0.0.4',
        )

    response = api_client.post(
        REGISTER,
        {'email': 'rl_msg99@example.com', 'username': 'rl_msg99', 'password': 'StrongPass123!'},
        HTTP_X_FORWARDED_FOR='10.0.0.4',
    )

    assert response.status_code == 429
    assert 'message' in response.data
    assert isinstance(response.data['message'], str)
    assert len(response.data['message']) > 0


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_REGISTER_RATE='2/m',
    RATELIMIT_FAIL_OPEN=False,
)
def test_rate_limit_response_contains_retry_after_field(api_client):
    """Ответ 429 содержит поле retry_after с положительным числом секунд."""
    cache.clear()

    for i in range(2):
        api_client.post(
            REGISTER,
            {
                'email': f'rl_ra{i}@example.com',
                'username': f'rl_ra{i}',
                'password': 'StrongPass123!',
            },
            HTTP_X_FORWARDED_FOR='10.0.0.5',
        )

    response = api_client.post(
        REGISTER,
        {'email': 'rl_ra99@example.com', 'username': 'rl_ra99', 'password': 'StrongPass123!'},
        HTTP_X_FORWARDED_FOR='10.0.0.5',
    )

    assert response.status_code == 429
    assert 'retry_after' in response.data
    assert isinstance(response.data['retry_after'], int)
    assert response.data['retry_after'] > 0


# ─── Изоляция по IP ───────────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATELIMIT_REGISTER_RATE='2/m',
    RATELIMIT_FAIL_OPEN=False,
    NUM_PROXIES=1,
)
def test_different_ips_have_independent_rate_limits(api_client):
    """Превышение лимита с одного IP не влияет на запросы с другого IP (NUM_PROXIES=1)."""
    cache.clear()

    for i in range(2):
        api_client.post(
            REGISTER,
            {
                'email': f'rl_ip1_{i}@example.com',
                'username': f'rl_ip1_{i}',
                'password': 'StrongPass123!',
            },
            HTTP_X_FORWARDED_FOR='10.0.1.1',
        )

    # IP1 достиг лимита
    response_ip1 = api_client.post(
        REGISTER,
        {
            'email': 'rl_ip1_blocked@example.com',
            'username': 'rl_ip1_blocked',
            'password': 'StrongPass123!',
        },
        HTTP_X_FORWARDED_FOR='10.0.1.1',
    )
    assert response_ip1.status_code == 429

    # IP2 не должен быть заблокирован
    response_ip2 = api_client.post(
        REGISTER,
        {
            'email': 'rl_ip2_free@example.com',
            'username': 'rl_ip2_free',
            'password': 'StrongPass123!',
        },
        HTTP_X_FORWARDED_FOR='10.0.1.2',
    )
    assert response_ip2.status_code == 201


# ─── Рефреш / validate-token / публичная заметка ─────────────────────────────


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATE_LIMITS={
        'auth_refresh': {'rate': '5/m', 'retry_after': 60, 'message': 'x', 'group': 'auth_refresh'},
    },
    RATELIMIT_FAIL_OPEN=False,
)
def test_refresh_rate_limit(api_client):
    """Эндпоинт рефреша ограничен по IP — перебор uid/token на нём не бесконечен."""
    cache.clear()

    for _i in range(5):
        response = api_client.post('/api/auth/refresh/', HTTP_X_FORWARDED_FOR='10.0.2.1')
        assert response.status_code == 401  # без cookie — но лимит тикает

    response = api_client.post('/api/auth/refresh/', HTTP_X_FORWARDED_FOR='10.0.2.1')
    assert response.status_code == 429


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATE_LIMITS={
        'password_reset_validate': {
            'rate': '3/m',
            'retry_after': 60,
            'message': 'x',
            'group': 'password_reset_validate',
        },
    },
    RATELIMIT_FAIL_OPEN=False,
)
def test_validate_token_rate_limit(api_client):
    """Перебор uid/token на validate-token ограничен по IP."""
    cache.clear()

    for _i in range(3):
        response = api_client.post(
            '/api/auth/password-reset/validate-token/',
            {'uid': 'AA', 'token': 'x'},
            HTTP_X_FORWARDED_FOR='10.0.2.2',
        )
        assert response.status_code == 200

    response = api_client.post(
        '/api/auth/password-reset/validate-token/',
        {'uid': 'AA', 'token': 'x'},
        HTTP_X_FORWARDED_FOR='10.0.2.2',
    )
    assert response.status_code == 429


@pytest.mark.django_db
@override_settings(
    CACHES=_LOCMEM_CACHE,
    RATE_LIMITS={
        'public_note': {'rate': '3/m', 'retry_after': 60, 'message': 'x', 'group': 'public_note'},
    },
    RATELIMIT_FAIL_OPEN=False,
)
def test_public_note_rate_limit(api_client, user):
    """Безлимитный скрейп публичных заметок ограничен лимитом по IP."""
    from tests.factories import NoteFactory

    note = NoteFactory(user=user, is_public=True)
    cache.clear()

    for _i in range(3):
        response = api_client.get(f'/api/notes/public/{note.public_token}/')
        assert response.status_code == 200

    response = api_client.get(f'/api/notes/public/{note.public_token}/')
    assert response.status_code == 429


# ─── GET /api/auth/usage/ ─────────────────────────────────────────────────────


@pytest.mark.django_db
@override_settings(CACHES=_LOCMEM_CACHE, RATELIMIT_USAGE_RATE='2/m', RATELIMIT_FAIL_OPEN=False)
def test_usage_rate_limit_on_3rd_request(auth_client, user):
    """usage — не безлимитный: два запроса проходят, третий возвращает 429."""
    cache.clear()

    assert auth_client.get(USAGE).status_code == 200
    assert auth_client.get(USAGE).status_code == 200
    response = auth_client.get(USAGE)

    assert response.status_code == 429
