from django.urls import path

from contexts.identity.api.views import (
    CsrfView,
    EmailVerificationRequestView,
    LoginView,
    LogoutView,
    MeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
    RevokeAllSessionsView,
    RotateSessionView,
    TotpConfirmView,
    TotpEnrollView,
    TwoFactorView,
    VerifyEmailView,
)

urlpatterns = [
    path("csrf", CsrfView.as_view(), name="auth-csrf"),
    path("register", RegisterView.as_view(), name="auth-register"),
    path("verify-email", VerifyEmailView.as_view(), name="auth-verify-email"),
    path("verify-email/resend", EmailVerificationRequestView.as_view(), name="auth-verify-resend"),
    path("login", LoginView.as_view(), name="auth-login"),
    path("2fa/confirm", TwoFactorView.as_view(), name="auth-2fa-confirm"),
    path("logout", LogoutView.as_view(), name="auth-logout"),
    path("sessions/revoke-all", RevokeAllSessionsView.as_view(), name="auth-revoke-all"),
    path("sessions/rotate", RotateSessionView.as_view(), name="auth-rotate"),
    path("password/reset", PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("password/confirm", PasswordResetConfirmView.as_view(), name="auth-password-confirm"),
    path("me", MeView.as_view(), name="auth-me"),
    path("2fa/enroll", TotpEnrollView.as_view(), name="auth-2fa-enroll"),
    path("2fa/enroll/confirm", TotpConfirmView.as_view(), name="auth-2fa-enroll-confirm"),
]
