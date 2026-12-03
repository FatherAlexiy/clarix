import redis
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.csrf import ensure_csrf_cookie

_jwt_auth = None


def _request_jwt_user(request):
    """JWT-пользователь для не-DRF view (health): cookie-аутентификация вручную."""
    global _jwt_auth
    if _jwt_auth is None:
        from apps.users.authentication import JWTCookieAuthentication

        _jwt_auth = JWTCookieAuthentication()
    try:
        result = _jwt_auth.authenticate(request)
    except Exception:
        return None
    return result[0] if result else None


@ensure_csrf_cookie
def spa(request):
    response = render(request, 'index.html')
    # Публичные ссылки не индексируются поисковиками — приватность /public/*
    if request.path.startswith('/public/'):
        response['X-Robots-Tag'] = 'noindex, nofollow'
    return response


def health(request):
    """GET /api/health/ — статус для docker healthcheck и мониторинга."""
    checks = {}
    try:
        with connection.cursor() as cur:
            cur.execute('SELECT 1')
        checks['db'] = 'ok'
    except Exception:
        checks['db'] = 'error'
    try:
        cache.set('healthcheck', '1', timeout=10)
        checks['cache'] = 'ok' if cache.get('healthcheck') == '1' else 'error'
    except Exception:
        checks['cache'] = 'error'
    try:
        # Брокер Celery: без него не стартуют AI-задачи и не отвечает поиск
        redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=3).ping()
        checks['broker'] = 'ok'
    except Exception:
        checks['broker'] = 'error'

    healthy = all(v == 'ok' for v in checks.values())
    body = {'status': 'ok' if healthy else 'degraded'}
    user = _request_jwt_user(request)
    if user is not None and (user.is_staff or user.is_superuser):
        body.update(checks)
    return JsonResponse(body, status=200 if healthy else 503)


def ratelimited_error(request, exception=None):
    conf = getattr(settings, 'RATE_LIMITS', {}).get('default', {})
    retry_after = int(conf.get('retry_after') or 60)
    message = str(conf.get('message') or _('Слишком много запросов. Попробуйте позже.'))
    return JsonResponse(
        {
            'message': message,
            'retry_after': retry_after,
        },
        status=429,
        headers={'Retry-After': str(retry_after)},
    )
