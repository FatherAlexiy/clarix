import hashlib
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import IntegrityError
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import ExpiredTokenError, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from config.rate_limits import (
    _get_client_ip,
    check_auth_refresh_limit,
    check_change_password_limit,
    check_email_confirm_limit,
    check_login_email_limit,
    check_login_limit,
    check_password_reset_confirm_limit,
    check_password_reset_email_limit,
    check_password_reset_limit,
    check_password_reset_validate_limit,
    check_register_limit,
    check_usage_limit,
    get_usage,
)

from .serializers import (
    ChangePasswordSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetValidateSerializer,
    RegisterSerializer,
    TokenPairSerializer,
    UserSerializer,
)
from .tasks import send_email_change_email, send_password_reset_email, send_verification_email

User = get_user_model()

logger = logging.getLogger(__name__)


def _blacklist_all_user_tokens(user):
    """Blacklist всех активных refresh-токенов пользователя."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def _issue_refresh_token(user) -> RefreshToken:
    refresh = RefreshToken.for_user(user)
    refresh['tv'] = user.token_version
    return refresh


def _bump_token_version(user):
    """Инвалидация выданных access-токенов по claim tv"""
    user.token_version += 1
    user.save(update_fields=['token_version'])


def _enqueue_email(task, *args):
    """Ставит письмо в очередь; при недоступном брокере — синхронный fallback."""
    try:
        task.delay(*args)
    except Exception:
        logger.warning('%s: broker unavailable, sending synchronously', task.name)
        task.apply(args=list(args))


def _prune_user_sessions(user):
    """Вытесняет старейшие refresh-сессии сверх MAX_SESSIONS_PER_USER (рост таблицы ограничен)."""
    keep = getattr(settings, 'MAX_SESSIONS_PER_USER', 10)
    stale_ids = list(
        OutstandingToken.objects.filter(user=user)
        .order_by('-created_at')
        .values_list('id', flat=True)[keep:]
    )
    if stale_ids:
        OutstandingToken.objects.filter(id__in=stale_ids).delete()


def _email_token_cache_key(uid_b64: str, token: str) -> str:
    digest = hashlib.sha256(token.encode()).hexdigest()[:24]
    return f'email-change:used:{uid_b64}:{digest}'


def _consume_email_token(uid_b64: str, token: str) -> bool:
    """Атомарное одноразовое поглощение токена (cache.add = SET NX)."""
    return bool(
        cache.add(
            _email_token_cache_key(uid_b64, token),
            1,
            timeout=getattr(settings, 'PASSWORD_RESET_TIMEOUT', 3600),
        )
    )


_COOKIE = getattr(
    settings,
    'JWT_COOKIE',
    {
        'httponly': True,
        'secure': False,
        'samesite': 'Lax',
        'path': '/',
    },
)
_ACCESS_MAX_AGE = int(settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds())
_REFRESH_MAX_AGE = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())


def _set_auth_cookies(response, access, refresh=None):
    response.set_cookie('access_token', access, max_age=_ACCESS_MAX_AGE, **_COOKIE)
    if refresh:
        response.set_cookie('refresh_token', refresh, max_age=_REFRESH_MAX_AGE, **_COOKIE)


def _clear_auth_cookies(response):
    response.delete_cookie('access_token', path='/')
    response.delete_cookie('refresh_token', path='/')


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = (permissions.AllowAny,)
    serializer_class = RegisterSerializer

    def post(self, request, *args, **kwargs):
        limited = check_register_limit(request)
        if limited is not None:
            return limited
        return super().post(request, *args, **kwargs)

    def perform_create(self, serializer):
        user = serializer.save()
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        verify_url = (
            f'{getattr(settings, "FRONTEND_URL", "http://localhost:8000")}'
            f'/verify-email?uid={uid}&token={token}'
        )
        _enqueue_email(send_verification_email, user.email, verify_url, settings.DEFAULT_FROM_EMAIL)


class VerifyEmailView(generics.GenericAPIView):
    """POST /api/auth/verify-email/ — подтверждение email по ссылке из письма."""

    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetValidateSerializer

    def post(self, request):
        limited = check_email_confirm_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        _BAD = Response(
            {'detail': _('Ссылка недействительна или истекла.')},
            status=status.HTTP_400_BAD_REQUEST,
        )

        uid_b64 = serializer.validated_data['uid']
        raw_token = serializer.validated_data['token']
        try:
            uid = force_str(urlsafe_base64_decode(uid_b64))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return _BAD

        if not default_token_generator.check_token(user, raw_token):
            return _BAD

        if not _consume_email_token(uid_b64, raw_token):
            return _BAD

        User.objects.filter(pk=user.pk).update(email_verified=True)
        return Response({'email': user.email})


class VerifyEmailResendView(generics.GenericAPIView):
    """POST /api/auth/verify-email/resend/ — повторная отправка письма-подтверждения."""

    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetRequestSerializer

    def post(self, request):
        limited = check_email_confirm_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        user = User.objects.filter(email__iexact=email, email_verified=False).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            verify_url = (
                f'{getattr(settings, "FRONTEND_URL", "http://localhost:8000")}'
                f'/verify-email?uid={uid}&token={token}'
            )
            _enqueue_email(
                send_verification_email, user.email, verify_url, settings.DEFAULT_FROM_EMAIL
            )
        return Response(
            {'detail': _('Если этот email зарегистрирован, вы получите письмо с инструкциями.')}
        )


class LoginView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)

    @extend_schema(request=None, responses=None)
    def post(self, request):
        limited = check_login_limit(request)
        if limited is not None:
            return limited
        email = str(request.data.get('email') or '').strip().lower()
        if email:
            limited = check_login_email_limit(request, email)
            if limited is not None:
                return limited
        serializer = TokenPairSerializer(data=request.data, context={'request': request})
        try:
            serializer.is_valid(raise_exception=True)
        except AuthenticationFailed:
            return Response(
                {'detail': _('Неверный email или пароль.')},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        user = serializer.user
        if not user.email_verified:
            return Response(
                {
                    'detail': _('Подтвердите email — мы отправили вам письмо со ссылкой.'),
                    'code': 'email_unverified',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        data = serializer.validated_data
        response = Response({'detail': 'ok'})
        _set_auth_cookies(response, data['access'], data['refresh'])
        _prune_user_sessions(user)
        return response


class RefreshView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)

    @extend_schema(request=None, responses=None)
    def post(self, request):
        limited = check_auth_refresh_limit(request)
        if limited is not None:
            return limited
        refresh_token = request.COOKIES.get('refresh_token')
        if not refresh_token:
            return Response({'detail': 'No refresh token'}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={'refresh': refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except ExpiredTokenError:
            response = Response(
                {'detail': _('Сессия истекла.')}, status=status.HTTP_401_UNAUTHORIZED
            )
            _clear_auth_cookies(response)
            return response
        except TokenError:
            response = Response(
                {'detail': _('Токен недействителен.')}, status=status.HTTP_401_UNAUTHORIZED
            )
            _clear_auth_cookies(response)
            return response

        data = serializer.validated_data
        response = Response({'detail': 'ok'})
        _set_auth_cookies(response, data['access'], data.get('refresh'))
        return response


class LogoutView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)

    @extend_schema(request=None, responses=None)
    def post(self, request):
        refresh_token = request.COOKIES.get('refresh_token')
        if refresh_token:
            try:
                RefreshToken(refresh_token).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_205_RESET_CONTENT)
        _clear_auth_cookies(response)
        return response


class MeView(generics.RetrieveUpdateAPIView):
    # PATCH /api/auth/me/ — обновление ui_preferences
    serializer_class = UserSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_object(self):
        return self.request.user

    def perform_update(self, serializer):
        old_pending = serializer.instance.pending_email
        serializer.save()
        user = serializer.instance
        if user.pending_email and user.pending_email != old_pending:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            confirm_url = (
                f'{getattr(settings, "FRONTEND_URL", "http://localhost:8000")}'
                f'/confirm-email?uid={uid}&token={token}'
            )
            _enqueue_email(
                send_email_change_email,
                user.pending_email,
                confirm_url,
                settings.DEFAULT_FROM_EMAIL,
            )


class EmailChangeConfirmView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetValidateSerializer

    def post(self, request):
        limited = check_email_confirm_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        _BAD = Response(
            {'detail': _('Ссылка недействительна или истекла.')},
            status=status.HTTP_400_BAD_REQUEST,
        )

        try:
            uid = force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return _BAD

        if not user.pending_email or not default_token_generator.check_token(
            user, serializer.validated_data['token']
        ):
            return _BAD

        new_email = user.pending_email
        if User.objects.filter(email__iexact=new_email).exclude(pk=user.pk).exists():
            return Response(
                {'detail': _('Этот email уже занят.')},
                status=status.HTTP_409_CONFLICT,
            )

        if not _consume_email_token(
            serializer.validated_data['uid'], serializer.validated_data['token']
        ):
            return _BAD

        # Условный апдейт по pending_email: повторная/отменённая заявка не применится.
        try:
            updated = User.objects.filter(pk=user.pk, pending_email=new_email).update(
                email=new_email, pending_email=None, email_verified=True
            )
        except IntegrityError:
            return Response(
                {'detail': _('Этот email уже занят.')},
                status=status.HTTP_409_CONFLICT,
            )
        if not updated:
            return _BAD

        logger.info('email_changed: user=%s ip=%s', user.pk, _get_client_ip(None, request))
        return Response({'email': new_email})


class EmailChangeCancelView(generics.GenericAPIView):
    """POST /api/auth/email/cancel/ — сброс неподтверждённой смены email."""

    permission_classes = (permissions.IsAuthenticated,)

    @extend_schema(request=None, responses=None)
    def post(self, request):
        user = request.user
        if not user.pending_email:
            return Response(
                {'detail': _('Нет email, ожидающего подтверждения.')},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.pending_email = None
        user.save(update_fields=['pending_email'])
        logger.info('email_change_cancelled: user=%s ip=%s', user.pk, _get_client_ip(None, request))
        return Response({'email': user.email})


class UsageView(generics.GenericAPIView):
    """GET /api/auth/usage/ — использование и лимиты аккаунта (вкладка «Лимиты»)."""

    permission_classes = (permissions.IsAuthenticated,)

    @extend_schema(request=None, responses=None)
    def get(self, request):
        limited = check_usage_limit(request)
        if limited is not None:
            return limited
        user = request.user
        notes = user.notes.all()
        limits = {
            k: v.get('rate')
            for k, v in getattr(settings, 'RATE_LIMITS', {}).items()
            if v.get('rate')
        }
        return Response(
            {
                'notes': {
                    'total': notes.count(),
                    'archived': notes.filter(is_archived=True).count(),
                    'public': notes.filter(is_public=True).count(),
                },
                'sessions': {
                    'active': OutstandingToken.objects.filter(user=user).count(),
                    'max': getattr(settings, 'MAX_SESSIONS_PER_USER', 10),
                },
                'limits': limits,
                'limits_detail': {
                    group: detail
                    for group in ('note_create', 'note_search')
                    if (detail := get_usage(group, str(user.pk)))
                },
            }
        )


class ChangePasswordView(generics.GenericAPIView):
    permission_classes = (permissions.IsAuthenticated,)
    serializer_class = ChangePasswordSerializer

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'user': self.request.user}

    def post(self, request):
        limited = check_change_password_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        current = serializer.validated_data['current_password']
        new_pass = serializer.validated_data['new_password']

        if not user.check_password(current):
            return Response(
                {'current_password': _('Текущий пароль введён неверно.')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if user.check_password(new_pass):
            return Response(
                {'new_password': _('Новый пароль должен отличаться от текущего.')},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_pass)
        _bump_token_version(user)
        user.save(update_fields=['password', 'token_version'])

        logger.info('password_changed: user=%s ip=%s', user.pk, _get_client_ip(None, request))

        _blacklist_all_user_tokens(user)

        refresh = _issue_refresh_token(user)
        response = Response({'detail': _('Пароль успешно изменён.')})
        _set_auth_cookies(response, str(refresh.access_token), str(refresh))
        return response


class PasswordResetRequestView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetRequestSerializer

    def post(self, request):
        limited = check_password_reset_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']

        limited = check_password_reset_email_limit(request, email)
        if limited is not None:
            return limited

        user = User.objects.filter(email__iexact=email).order_by('pk').first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            reset_url = (
                f'{getattr(settings, "FRONTEND_URL", "http://localhost:8000")}'
                f'/reset-password?uid={uid}&token={token}'
            )
            _enqueue_email(send_password_reset_email, email, reset_url, settings.DEFAULT_FROM_EMAIL)

        return Response(
            {'detail': _('Если этот email зарегистрирован, вы получите письмо с инструкциями.')}
        )


class PasswordResetValidateTokenView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetValidateSerializer

    def post(self, request):
        limited = check_password_reset_validate_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            uid = force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
            user = User.objects.get(pk=uid)
            valid = default_token_generator.check_token(user, serializer.validated_data['token'])
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            valid = False

        return Response({'valid': valid})


class PasswordResetConfirmView(generics.GenericAPIView):
    permission_classes = (permissions.AllowAny,)
    serializer_class = PasswordResetConfirmSerializer

    def post(self, request):
        limited = check_password_reset_confirm_limit(request)
        if limited is not None:
            return limited
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        _BAD = Response(
            {'detail': _('Ссылка недействительна или истекла.')},
            status=status.HTTP_400_BAD_REQUEST,
        )

        try:
            uid = force_str(urlsafe_base64_decode(serializer.validated_data['uid']))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return _BAD

        if not default_token_generator.check_token(user, serializer.validated_data['token']):
            return _BAD

        user.set_password(serializer.validated_data['new_password'])
        user.email_verified = True
        _bump_token_version(user)
        user.save(update_fields=['password', 'email_verified', 'token_version'])

        logger.info('password_reset_done: user=%s ip=%s', user.pk, _get_client_ip(None, request))

        _blacklist_all_user_tokens(user)

        return Response({'detail': _('Пароль успешно изменён.')})
