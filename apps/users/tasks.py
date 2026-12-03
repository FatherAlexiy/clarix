import logging

from celery import shared_task
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_password_reset_email(self, to_email: str, reset_url: str, from_email: str):
    subject = _('Сброс пароля Clarix')
    text_message = _(
        'Для сброса пароля перейдите по ссылке:\n\n'
        '{reset_url}\n\n'
        'Ссылка действительна 1 час.\n\n'
        'Если вы не запрашивали сброс — просто проигнорируйте это письмо.'
    ).format(reset_url=reset_url)
    html_message = (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:480px;margin:0 auto">'
        '<h2 style="color:#111">{title}</h2>'
        '<p>{intro}</p>'
        '<p style="margin:24px 0">'
        '<a href="{reset_url}" style="background:#3b82f6;color:#fff;padding:10px 18px;'
        'border-radius:8px;text-decoration:none">{button}</a></p>'
        '<p style="color:#666">{link_label}: '
        '<a href="{reset_url}">{reset_url}</a></p>'
        '<p style="color:#666">{validity}</p>'
        '<p style="color:#999">{ignore}</p>'
        '</div>'
    ).format(
        title=_('Сброс пароля Clarix'),
        intro=_('Вы запросили сброс пароля. Нажмите кнопку, чтобы задать новый пароль:'),
        reset_url=escape(reset_url),
        button=_('Сбросить пароль'),
        link_label=_('Если кнопка не работает, перейдите по ссылке'),
        validity=_('Ссылка действительна 1 час.'),
        ignore=_('Если вы не запрашивали сброс — просто проигнорируйте это письмо.'),
    )
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_message,
            from_email=from_email,
            to=[to_email],
        )
        msg.attach_alternative(html_message, 'text/html')
        msg.send()
        logger.info('Password reset email sent')
    except Exception as exc:
        logger.error('Failed to send password reset email: %s', type(exc).__name__)
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_verification_email(self, to_email: str, verify_url: str, from_email: str):
    subject = _('Подтверждение регистрации — Clarix')
    text_message = _(
        'Вы зарегистрировались в Clarix.\n\n'
        'Подтвердите email по ссылке:\n\n'
        '{verify_url}\n\n'
        'Ссылка действительна 1 час. Если вы не регистрировались — проигнорируйте письмо.'
    ).format(verify_url=verify_url)
    html_message = (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:480px;margin:0 auto">'
        '<h2 style="color:#111">{title}</h2>'
        '<p>{intro}</p>'
        '<p style="margin:24px 0">'
        '<a href="{verify_url}" style="background:#3b82f6;color:#fff;padding:10px 18px;'
        'border-radius:8px;text-decoration:none">{button}</a></p>'
        '<p style="color:#666">{link_label}: '
        '<a href="{verify_url}">{verify_url}</a></p>'
        '<p style="color:#999">{ignore}</p>'
        '</div>'
    ).format(
        title=_('Подтверждение регистрации — Clarix'),
        intro=_('Нажмите кнопку, чтобы подтвердить email и войти:'),
        verify_url=escape(verify_url),
        button=_('Подтвердить email'),
        link_label=_('Если кнопка не работает, перейдите по ссылке'),
        ignore=_('Если вы не регистрировались — просто проигнорируйте это письмо.'),
    )
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_message,
            from_email=from_email,
            to=[to_email],
        )
        msg.attach_alternative(html_message, 'text/html')
        msg.send()
        logger.info('Verification email sent')
    except Exception as exc:
        logger.error('Failed to send verification email: %s', type(exc).__name__)
        raise self.retry(exc=exc) from exc


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_email_change_email(self, to_email: str, confirm_url: str, from_email: str):
    subject = _('Подтверждение email — Clarix')
    text_message = _(
        'Вы запросили смену email в Clarix. Новый адрес: {to_email}\n\n'
        'Подтвердите его по ссылке:\n\n'
        '{confirm_url}\n\n'
        'Ссылка действительна 1 час. Если вы не меняли email — проигнорируйте письмо.'
    ).format(to_email=to_email, confirm_url=confirm_url)
    html_message = (
        '<div style="font-family:Arial,Helvetica,sans-serif;max-width:480px;margin:0 auto">'
        '<h2 style="color:#111">{title}</h2>'
        '<p>{intro}</p>'
        '<p style="margin:24px 0">'
        '<a href="{confirm_url}" style="background:#7c3aed;color:#fff;padding:10px 18px;'
        'border-radius:8px;text-decoration:none">{button}</a></p>'
        '<p style="color:#666">{link_label}: '
        '<a href="{confirm_url}">{confirm_url}</a></p>'
        '<p style="color:#999">{ignore}</p>'
        '</div>'
    ).format(
        title=_('Подтверждение email — Clarix'),
        intro=_('Нажмите кнопку, чтобы подтвердить новый email:'),
        confirm_url=escape(confirm_url),
        button=_('Подтвердить email'),
        link_label=_('Если кнопка не работает, перейдите по ссылке'),
        ignore=_('Если вы не меняли email — просто проигнорируйте это письмо.'),
    )
    try:
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_message,
            from_email=from_email,
            to=[to_email],
        )
        msg.attach_alternative(html_message, 'text/html')
        msg.send()
        logger.info('Email change email sent')
    except Exception as exc:
        logger.error('Failed to send email change email: %s', type(exc).__name__)
        raise self.retry(exc=exc) from exc


@shared_task
def cleanup_token_blacklist():
    """Чистит blacklist SimpleJWT: истёкший refresh-токен отклоняется ещё на проверке exp."""
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    now = timezone.now()
    blacklist, _ = BlacklistedToken.objects.filter(token__expires_at__lt=now).delete()
    outstanding, _ = OutstandingToken.objects.filter(expires_at__lt=now).delete()
    logger.info(
        'cleanup_token_blacklist: removed %s blacklisted, %s outstanding', blacklist, outstanding
    )
    return {'blacklisted': blacklist, 'outstanding': outstanding}
