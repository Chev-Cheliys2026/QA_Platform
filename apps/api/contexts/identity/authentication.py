import uuid
from typing import Any

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, CSRFCheck
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.request import Request

from contexts.identity.models import Session, User
from contexts.identity.security import keyed_digest


def enforce_csrf(request: Request) -> None:
    check = CSRFCheck(lambda _: None)  # type: ignore[arg-type]
    check.process_request(request)
    reason = check.process_view(request, None, (), {})  # type: ignore[arg-type]
    if reason:
        raise PermissionDenied("CSRF validation failed")


class DigestSessionAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[User, Session] | None:
        raw = request.COOKIES.get(settings.AUTH_SESSION_COOKIE)
        if not raw:
            return None
        try:
            session = Session.objects.select_related("user").get(token_digest=keyed_digest(raw))
        except Session.DoesNotExist as exc:
            raise AuthenticationFailed("Authentication failed") from exc
        if (
            session.revoked_at is not None
            or session.expires_at <= timezone.now()
            or not session.user.is_active
        ):
            raise AuthenticationFailed("Authentication failed")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            enforce_csrf(request)
        return session.user, session

    def authenticate_header(self, request: Request) -> str:
        return "Session"


def authenticated_user(request: Request) -> User:
    user: Any = request.user
    if not isinstance(user, User):
        raise AuthenticationFailed("Authentication failed")
    return user


def optional_authenticated_user_id(request: Request) -> uuid.UUID | None:
    user: Any = request.user
    return user.id if isinstance(user, User) else None
