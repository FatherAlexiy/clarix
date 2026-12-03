import ipaddress
import re

from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext as _
from django_ratelimit.core import is_ratelimited
from rest_framework import status
from rest_framework.response import Response

_RATE_RE = re.compile(r'^(\d+)/(\d+)?([smhd])$')
_PERIODS = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}


def parse_rate(rate):
    """'10/15m' → (10, 900); None/пусто → (None, None)."""
    if not rate:
        return None, None
    m = _RATE_RE.match(str(rate).strip())
    if not m:
        return None, None
    num = int(m.group(1))
    multiplier = int(m.group(2)) if m.group(2) else 1
    return num, multiplier * _PERIODS[m.group(3)]


def _track_usage(group, key_value, rate):
    """Счётчик для вкладки «Лимиты»: used за текущее окно (отдельно от django-ratelimit)."""
    if not rate or key_value is None:
        return None
    window = parse_rate(rate)[1]
    if not window:
        return None
    cache_key = f'usage:{group}:{key_value}'
    try:
        if not cache.add(cache_key, 1, timeout=window):
            try:
                return cache.incr(cache_key)
            except ValueError:
                return 1
        return 1
    except Exception:
        return None


def get_usage(group, key_value):
    """used/limit/window для отображения на вкладке «Лимиты»."""
    conf = getattr(settings, 'RATE_LIMITS', {}).get(group, {})
    limit, window = parse_rate(conf.get('rate'))
    if not limit or key_value is None:
        return None
    try:
        used = int(cache.get(f'usage:{group}:{key_value}') or 0)
    except Exception:
        used = 0
    return {'used': used, 'limit': limit, 'window': window}


def _get_client_ip(group, request):
    """IP клиента с учётом числа доверенных прокси (NUM_PROXIES)"""
    remote = request.META.get('REMOTE_ADDR') or '0.0.0.0'  # noqa: S104
    num_proxies = getattr(settings, 'NUM_PROXIES', 0)
    if num_proxies <= 0:
        return remote
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        ips = [ip.strip() for ip in xff.split(',') if ip.strip()]
        if len(ips) >= num_proxies:
            candidate = ips[-num_proxies]
            try:
                ipaddress.ip_address(candidate)
                return candidate
            except ValueError:
                pass
    return remote


def _get_user_key(group, request):
    return str(request.user.pk)


def _get_email_key(email: str):
    def key(group, request):
        return f'email:{email}'

    return key


def _group_config(group: str) -> dict:
    conf = dict(getattr(settings, 'RATE_LIMITS', {}).get(group, {}))
    flat_rate = getattr(settings, f'RATELIMIT_{group.upper()}_RATE', None)
    if flat_rate:
        conf['rate'] = flat_rate
    return conf


def _check_limit(request, group, key):
    """Проверяет лимит и возвращает единый 429-ответ либо None."""
    conf = _group_config(group)
    if is_ratelimited(request=request, group=group, key=key, rate=conf.get('rate'), increment=True):
        retry_after = int(conf.get('retry_after') or 60)
        return Response(
            {
                'message': conf.get('message') or _('Слишком много запросов. Попробуйте позже.'),
                'retry_after': retry_after,
                'group': group,
            },
            status=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={'Retry-After': str(retry_after)},
        )
    key_value = key(group, request) if callable(key) else str(key)
    _track_usage(group, key_value, conf.get('rate'))
    return None


def check_register_limit(request):
    return _check_limit(request, 'register', _get_client_ip)


def check_login_limit(request):
    return _check_limit(request, 'login', _get_client_ip)


def check_login_email_limit(request, email):
    """Перебор одного аккаунта с разных IP не обходит лимит входа."""
    return _check_limit(request, 'login_email', _get_email_key(email))


def check_password_reset_limit(request):
    return _check_limit(request, 'password_reset', _get_client_ip)


def check_password_reset_email_limit(request, email):
    """Email-бомбинг одного адреса с разных IP ограничен отдельным лимитом."""
    return _check_limit(request, 'password_reset_email', _get_email_key(email))


def check_password_reset_confirm_limit(request):
    return _check_limit(request, 'password_reset_confirm', _get_client_ip)


def check_password_reset_validate_limit(request):
    return _check_limit(request, 'password_reset_validate', _get_client_ip)


def check_auth_refresh_limit(request):
    return _check_limit(request, 'auth_refresh', _get_client_ip)


def check_public_note_limit(request):
    return _check_limit(request, 'public_note', _get_client_ip)


def check_email_confirm_limit(request):
    return _check_limit(request, 'email_confirm', _get_client_ip)


def check_change_password_limit(request):
    return _check_limit(request, 'change_password', _get_user_key)


def check_note_create_limit(request):
    return _check_limit(request, 'note_create', _get_user_key)


def check_note_search_limit(request):
    return _check_limit(request, 'note_search', _get_user_key)


def check_usage_limit(request):
    return _check_limit(request, 'usage', _get_user_key)
