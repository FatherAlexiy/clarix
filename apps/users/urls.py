from django.urls import path

from .views import (
    ChangePasswordView,
    EmailChangeCancelView,
    EmailChangeConfirmView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    PasswordResetValidateTokenView,
    RefreshView,
    RegisterView,
    UsageView,
    VerifyEmailResendView,
    VerifyEmailView,
)

urlpatterns = [
    path('register/', RegisterView.as_view(), name='auth_register'),
    path('login/', LoginView.as_view(), name='auth_login'),
    path('refresh/', RefreshView.as_view(), name='auth_refresh'),
    path('logout/', LogoutView.as_view(), name='auth_logout'),
    path('me/', MeView.as_view(), name='auth_me'),
    path('usage/', UsageView.as_view(), name='auth_usage'),
    path('verify-email/', VerifyEmailView.as_view(), name='auth_verify_email'),
    path('verify-email/resend/', VerifyEmailResendView.as_view(), name='auth_verify_email_resend'),
    path('email/confirm/', EmailChangeConfirmView.as_view(), name='auth_email_confirm'),
    path('email/cancel/', EmailChangeCancelView.as_view(), name='auth_email_cancel'),
    path('change-password/', ChangePasswordView.as_view(), name='auth_change_password'),
    path('password-reset/', PasswordResetRequestView.as_view(), name='auth_password_reset'),
    path(
        'password-reset/validate-token/',
        PasswordResetValidateTokenView.as_view(),
        name='auth_password_reset_validate',
    ),
    path(
        'password-reset/confirm/',
        PasswordResetConfirmView.as_view(),
        name='auth_password_reset_confirm',
    ),
]
