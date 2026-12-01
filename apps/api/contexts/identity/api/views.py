from typing import Any

from django.conf import settings
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from contexts.assessments.selectors import reviewer_queue
from contexts.identity.api.serializers import (
    AuthStatusSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    MeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    TokenSerializer,
    TotpCodeSerializer,
    TotpEnrollmentSerializer,
    TwoFactorSerializer,
)
from contexts.identity.authentication import (
    DigestSessionAuthentication,
    authenticated_user,
    enforce_csrf,
)
from contexts.identity.exceptions import (
    AuthenticationFailedError,
    InvalidTokenError,
    PasswordRejectedError,
    RateLimitedError,
    TwoFactorRequiredError,
)
from contexts.identity.models import Identity, Session
from contexts.identity.selectors import is_active_staff
from contexts.identity.services import (
    begin_totp_enrollment,
    complete_two_factor,
    confirm_password_reset,
    confirm_totp_enrollment,
    login,
    register_user,
    request_email_verification,
    request_password_reset,
    revoke_all_sessions,
    revoke_session,
    rotate_session,
    verify_email_token,
)
from contexts.orgs.selectors import active_organization_ids
from platform_api.problems import problem


def client_ip(request: Request) -> str:
    return str(request.META.get("REMOTE_ADDR", "unknown"))


def set_session_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        settings.AUTH_SESSION_COOKIE,
        raw,
        max_age=settings.AUTH_SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite="Lax",
        path="/",
    )


class CsrfProtectedAPIView(APIView):
    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            enforce_csrf(request)
        super().initial(request, *args, **kwargs)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(responses={200: AuthStatusSerializer})
    def get(self, request: Request) -> Response:
        get_token(request)
        return Response({"status": "ok"})


class RegisterView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=RegisterSerializer, responses={202: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return problem(
                request,
                code="validation_failed",
                status_code=422,
                detail="Registration data is invalid.",
            )
        try:
            register_user(**serializer.validated_data)
        except ValueError, PasswordRejectedError:
            return problem(
                request,
                code="validation_failed",
                status_code=422,
                detail="Registration data is invalid.",
            )
        return Response({"status": "accepted"}, status=status.HTTP_202_ACCEPTED)


class VerifyEmailView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=TokenSerializer, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            verify_email_token(serializer.validated_data["token"])
        except InvalidTokenError:
            return problem(
                request,
                code="invalid_token",
                status_code=400,
                detail="Token is invalid or expired.",
            )
        return Response({"status": "verified"})


class LoginView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=LoginSerializer, responses={200: LoginResponseSerializer})
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session, raw = login(client_ip=client_ip(request), **serializer.validated_data)
        except TwoFactorRequiredError as exc:
            return Response(
                {
                    "status": "second_factor_required",
                    "requires_2fa": True,
                    "challenge_token": exc.challenge_token,
                },
                status=status.HTTP_202_ACCEPTED,
            )
        except RateLimitedError:
            response = problem(
                request, code="rate_limited", status_code=429, detail="Try again later."
            )
            response["Retry-After"] = str(settings.AUTH_THROTTLE_WINDOW_SECONDS)
            return response
        except AuthenticationFailedError, ValueError:
            return problem(
                request,
                code="unauthenticated",
                status_code=401,
                detail="Authentication failed.",
            )
        response = Response({"status": "authenticated"})
        set_session_cookie(response, raw)
        return response


class TwoFactorView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=TwoFactorSerializer, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = TwoFactorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            _, raw = complete_two_factor(**serializer.validated_data)
        except AuthenticationFailedError, InvalidTokenError:
            return problem(
                request,
                code="unauthenticated",
                status_code=401,
                detail="Authentication failed.",
            )
        response = Response({"status": "authenticated"})
        set_session_cookie(response, raw)
        return response


class PasswordResetRequestView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=PasswordResetRequestSerializer, responses={202: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            request_password_reset(client_ip=client_ip(request), **serializer.validated_data)
        except RateLimitedError:
            response = problem(
                request, code="rate_limited", status_code=429, detail="Try again later."
            )
            response["Retry-After"] = str(settings.AUTH_THROTTLE_WINDOW_SECONDS)
            return response
        return Response({"status": "accepted"}, status=status.HTTP_202_ACCEPTED)


class EmailVerificationRequestView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=PasswordResetRequestSerializer, responses={202: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            request_email_verification(client_ip=client_ip(request), **serializer.validated_data)
        except RateLimitedError:
            response = problem(
                request, code="rate_limited", status_code=429, detail="Try again later."
            )
            response["Retry-After"] = str(settings.AUTH_THROTTLE_WINDOW_SECONDS)
            return response
        return Response({"status": "accepted"}, status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(CsrfProtectedAPIView):
    authentication_classes: list[type[Any]] = []
    permission_classes: list[type[Any]] = []

    @extend_schema(request=PasswordResetConfirmSerializer, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            confirm_password_reset(
                token_raw=serializer.validated_data["token"],
                new_password=serializer.validated_data["new_password"],
            )
        except PasswordRejectedError:
            return problem(
                request,
                code="validation_failed",
                status_code=422,
                detail="Password does not meet security requirements.",
            )
        except InvalidTokenError:
            return problem(
                request,
                code="invalid_token",
                status_code=400,
                detail="Token is invalid or expired.",
            )
        return Response({"status": "password_changed"})


class AuthenticatedView(CsrfProtectedAPIView):
    authentication_classes = [DigestSessionAuthentication]
    permission_classes = [IsAuthenticated]


class LogoutView(AuthenticatedView):
    @extend_schema(request=None, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        session = request.auth
        if isinstance(session, Session):
            revoke_session(session)
        response = Response({"status": "logged_out"})
        response.delete_cookie(settings.AUTH_SESSION_COOKIE, path="/", samesite="Lax")
        return response


class RevokeAllSessionsView(AuthenticatedView):
    @extend_schema(request=None, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        revoke_all_sessions(authenticated_user(request))
        response = Response({"status": "sessions_revoked"})
        response.delete_cookie(settings.AUTH_SESSION_COOKIE, path="/", samesite="Lax")
        return response


class RotateSessionView(AuthenticatedView):
    @extend_schema(request=None, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        session = request.auth
        if not isinstance(session, Session):
            return problem(
                request, code="unauthenticated", status_code=401, detail="Authentication failed."
            )
        _, raw = rotate_session(session)
        response = Response({"status": "session_rotated"})
        set_session_cookie(response, raw)
        return response


class MeView(AuthenticatedView):
    @extend_schema(responses={200: MeSerializer})
    def get(self, request: Request) -> Response:
        user = authenticated_user(request)
        identity = Identity.objects.get(user=user)
        return Response(
            {
                "id": user.id,
                "email": identity.email_normalized,
                "locale": user.locale,
                "email_verified": identity.verified_at is not None,
                "is_employer": bool(active_organization_ids(user.id)),
                "is_reviewer": reviewer_queue(user.id).exists(),
                "is_staff": is_active_staff(user.id),
            }
        )


class TotpEnrollView(AuthenticatedView):
    @extend_schema(request=None, responses={200: TotpEnrollmentSerializer})
    def post(self, request: Request) -> Response:
        secret, recovery_codes = begin_totp_enrollment(authenticated_user(request))
        return Response({"secret": secret, "recovery_codes": recovery_codes})


class TotpConfirmView(AuthenticatedView):
    @extend_schema(request=TotpCodeSerializer, responses={200: AuthStatusSerializer})
    def post(self, request: Request) -> Response:
        serializer = TotpCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            confirm_totp_enrollment(authenticated_user(request), serializer.validated_data["code"])
        except AuthenticationFailedError:
            return problem(
                request,
                code="unauthenticated",
                status_code=401,
                detail="Authentication failed.",
            )
        return Response({"status": "two_factor_enabled"})
