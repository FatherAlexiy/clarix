import logging
from secrets import compare_digest
from urllib.parse import urlparse

from django.conf import settings
from django.http import HttpResponseForbidden

logger = logging.getLogger(__name__)


class ContentSecurityPolicyMiddleware:
    """Добавляет заголовки Content-Security-Policy и X-Robots-Tag к каждому ответу."""

    # В DEBUG ослаблено ради Vite HMR (ws://, инлайн-скрипты).
    _DEV_CSP = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "connect-src 'self' ws: wss:; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data: https://fonts.gstatic.com; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )

    _PROD_CSP = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "connect-src 'self' wss:; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data: https://fonts.gstatic.com; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )

    _EXTRA_HEADERS = {
        'Referrer-Policy': 'strict-origin-when-cross-origin',
        'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
        'Cross-Origin-Opener-Policy': 'same-origin',
        'X-Content-Type-Options': 'nosniff',
    }

    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = self._DEV_CSP if settings.DEBUG else self._PROD_CSP

    def __call__(self, request):
        response = self.get_response(request)
        response['Content-Security-Policy'] = self.csp
        if request.path.startswith('/admin/'):
            response['X-Robots-Tag'] = 'noindex, nofollow'
        for header, value in self._EXTRA_HEADERS.items():
            response[header] = value
        return response


_UNSAFE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}
_ADMIN_PATHS = ('/admin/',)


def _referer_origin(referer: str) -> str:
    if not referer:
        return ''
    parts = urlparse(referer)
    if parts.scheme and parts.netloc:
        return f'{parts.scheme}://{parts.netloc}'.lower()
    return ''


class OriginValidationMiddleware:
    """CSRF-защита cookie-аутентификации: Origin/Referer + double-submit токен"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in _UNSAFE_METHODS and not request.path.startswith(_ADMIN_PATHS):
            origin = (request.META.get('HTTP_ORIGIN') or '').lower().rstrip('/')
            if not origin:
                origin = _referer_origin(request.META.get('HTTP_REFERER'))
            if origin and origin not in self._allowed_origins(request):
                logger.warning(
                    'Blocked cross-origin %s %s from %s', request.method, request.path, origin
                )
                return HttpResponseForbidden('Cross-origin request blocked')

            if request.COOKIES.get('access_token') or request.COOKIES.get('refresh_token'):
                cookie_token = request.COOKIES.get('csrftoken', '')
                header_token = request.headers.get('X-CSRFToken', '')
                if not cookie_token or not compare_digest(cookie_token, header_token):
                    return HttpResponseForbidden('CSRF token missing or invalid')
        return self.get_response(request)

    @staticmethod
    def _allowed_origins(request) -> set:
        scheme = 'https' if request.is_secure() else 'http'
        allowed = {f'{scheme}://{request.get_host()}'.lower()}
        allowed.update(
            o.strip().rstrip('/').lower()
            for o in getattr(settings, 'CORS_ALLOWED_ORIGINS', [])
            if o
        )
        frontend = getattr(settings, 'FRONTEND_URL', '')
        if frontend:
            allowed.add(frontend.strip().rstrip('/').lower())
        return allowed
