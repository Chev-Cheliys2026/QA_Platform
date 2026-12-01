import hmac
import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from contexts.consent.services import record_consents, validate_consent_documents
from contexts.identity.exceptions import (
    AuthenticationFailedError,
    InvalidTokenError,
    RateLimitedError,
    TwoFactorRequiredError,
)
from contexts.identity.models import (
    AccountEvent,
    ActionToken,
    AuthThrottleBucket,
    Credential,
    DataDeletionRequest,
    Identity,
    Session,
    StaffAssignment,
    TotpCredential,
    User,
)
from contexts.identity.security import (
    consume_recovery_code,
    create_link_token,
    create_session_token,
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_password,
    keyed_digest,
    normalize_email,
    parse_link_token,
    validate_new_password,
    verify_password,
    verify_totp,
)
from contexts.identity.selectors import lock_active_user
from contexts.notifications.services import enqueue_auth_email

GENERIC_AUTH_FAILURE = "Authentication failed"
_DUMMY_PASSWORD_HASH = hash_password("Dummy-password-for-equalized-auth-2026!")


def _now() -> datetime:
    return timezone.now()


@transaction.atomic
def create_verified_demo_identity(*, email: str, locale: str) -> uuid.UUID:
    """Create a verified demo identity for local destructive test harnesses only."""
    if not settings.DEBUG:
        raise RuntimeError("Demo identity provisioning is disabled outside development")
    user = User.objects.create(locale=locale)
    Identity.objects.create(
        user=user,
        email_normalized=normalize_email(email),
        verified_at=_now(),
    )
    return user.id


def set_user_locale(*, user_id: uuid.UUID, locale: str) -> None:
    if locale not in User.Locale.values:
        raise ValueError("Unsupported locale")
    if User.objects.filter(id=user_id).update(locale=locale) != 1:
        raise User.DoesNotExist


@transaction.atomic
def check_throttle(*, scope: str, subject: str, limit: int) -> None:
    now = _now()
    digest = keyed_digest(subject)
    bucket, _ = AuthThrottleBucket.objects.select_for_update().get_or_create(
        scope=scope,
        subject_digest=digest,
        defaults={"expires_at": now + timedelta(seconds=settings.AUTH_THROTTLE_WINDOW_SECONDS)},
    )
    if bucket.expires_at <= now:
        bucket.count = 0
        bucket.expires_at = now + timedelta(seconds=settings.AUTH_THROTTLE_WINDOW_SECONDS)
    if bucket.count >= limit:
        raise RateLimitedError
    bucket.count += 1
    bucket.save(update_fields=["count", "expires_at"])


def _create_action_token(*, user: User, purpose: str, ttl_seconds: int) -> tuple[ActionToken, str]:
    now = _now()
    ActionToken.objects.filter(
        user=user, purpose=purpose, used_at__isnull=True, revoked_at__isnull=True
    ).update(revoked_at=now)
    token_id = uuid.uuid7()
    raw, digest = create_link_token(token_id, purpose)
    token = ActionToken.objects.create(
        id=token_id,
        user=user,
        purpose=purpose,
        token_digest=digest,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    return token, raw


@transaction.atomic
def register_user(
    *, email: str, password: str, locale: str, consent_document_ids: list[uuid.UUID]
) -> bool:
    normalized = normalize_email(email)
    validate_email(normalized)
    validate_new_password(password)
    if locale not in User.Locale.values:
        raise ValueError("Unsupported locale")
    validate_consent_documents(document_ids=consent_document_ids, locale=locale)
    if Identity.objects.filter(email_normalized=normalized).exists():
        verify_password(password, _DUMMY_PASSWORD_HASH)
        return False
    now = _now()
    user = User.objects.create(locale=locale)
    Identity.objects.create(user=user, email_normalized=normalized)
    Credential.objects.create(
        user=user,
        password_hash=hash_password(password),
        password_changed_at=now,
    )
    record_consents(user_id=user.id, document_ids=consent_document_ids, locale=locale)
    token, _ = _create_action_token(
        user=user,
        purpose=ActionToken.Purpose.VERIFY_EMAIL,
        ttl_seconds=settings.AUTH_ACTION_TOKEN_TTL_SECONDS,
    )
    enqueue_auth_email(kind="auth.verify_email", token_record_id=token.id)
    AccountEvent.objects.create(user=user, kind="user.registered")
    return True


def _locked_valid_token(raw: str, purpose: str) -> ActionToken:
    try:
        token_id = parse_link_token(raw, purpose)
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError from exc
    try:
        token = ActionToken.objects.select_for_update().get(id=token_id, purpose=purpose)
    except ActionToken.DoesNotExist as exc:
        raise InvalidTokenError from exc
    now = _now()
    if (
        token.used_at is not None
        or token.revoked_at is not None
        or token.expires_at <= now
        or not hmac.compare_digest(token.token_digest, keyed_digest(raw))
    ):
        raise InvalidTokenError
    return token


@transaction.atomic
def verify_email_token(raw: str) -> User:
    token = _locked_valid_token(raw, ActionToken.Purpose.VERIFY_EMAIL)
    identity = Identity.objects.select_for_update().get(user=token.user)
    now = _now()
    if identity.verified_at is not None:
        raise InvalidTokenError
    identity.verified_at = now
    identity.save(update_fields=["verified_at"])
    token.used_at = now
    token.save(update_fields=["used_at"])
    AccountEvent.objects.create(user=token.user, kind="user.email_verified")
    return token.user


def create_session(user: User) -> tuple[Session, str]:
    raw, digest = create_session_token()
    session = Session.objects.create(
        user=user,
        token_digest=digest,
        expires_at=_now() + timedelta(seconds=settings.AUTH_SESSION_TTL_SECONDS),
    )
    AccountEvent.objects.create(user=user, kind="session.created")
    return session, raw


def login(*, email: str, password: str, client_ip: str) -> tuple[Session, str]:
    normalized = normalize_email(email)
    check_throttle(
        scope="login.account", subject=normalized, limit=settings.AUTH_LOGIN_ACCOUNT_LIMIT
    )
    check_throttle(scope="login.ip", subject=client_ip, limit=settings.AUTH_LOGIN_IP_LIMIT)
    identity = Identity.objects.select_related("user").filter(email_normalized=normalized).first()
    encoded = _DUMMY_PASSWORD_HASH
    if identity is not None:
        credential = Credential.objects.get(user=identity.user)
        encoded = credential.password_hash
    valid = verify_password(password, encoded)
    if identity is None or not valid or identity.verified_at is None or not identity.user.is_active:
        raise AuthenticationFailedError(GENERIC_AUTH_FAILURE)
    if StaffAssignment.objects.filter(user=identity.user, active=True).exists():
        totp = TotpCredential.objects.filter(user=identity.user, confirmed_at__isnull=False).first()
        if totp is None:
            raise AuthenticationFailedError(GENERIC_AUTH_FAILURE)
        with transaction.atomic():
            _, raw = _create_action_token(
                user=identity.user,
                purpose=ActionToken.Purpose.TWO_FACTOR,
                ttl_seconds=settings.AUTH_2FA_CHALLENGE_TTL_SECONDS,
            )
        raise TwoFactorRequiredError(raw)
    return create_session(identity.user)


@transaction.atomic
def complete_two_factor(*, challenge_token: str, code: str) -> tuple[Session, str]:
    token = _locked_valid_token(challenge_token, ActionToken.Purpose.TWO_FACTOR)
    credential = TotpCredential.objects.select_for_update().get(
        user=token.user, confirmed_at__isnull=False
    )
    secret = decrypt_secret(credential.secret_ciphertext)
    valid = verify_totp(secret, code)
    if not valid:
        valid, remaining = consume_recovery_code(code, credential.recovery_code_digests)
        if valid:
            credential.recovery_code_digests = remaining
            credential.save(update_fields=["recovery_code_digests"])
    if not valid:
        raise AuthenticationFailedError(GENERIC_AUTH_FAILURE)
    token.used_at = _now()
    token.save(update_fields=["used_at"])
    return create_session(token.user)


@transaction.atomic
def request_email_verification(*, email: str, client_ip: str) -> None:
    normalized = normalize_email(email)
    check_throttle(
        scope="email.account", subject=normalized, limit=settings.AUTH_EMAIL_ACCOUNT_LIMIT
    )
    check_throttle(scope="email.ip", subject=client_ip, limit=settings.AUTH_EMAIL_IP_LIMIT)
    identity = Identity.objects.filter(
        email_normalized=normalized, verified_at__isnull=True
    ).first()
    if identity is None or not lock_active_user(identity.user_id):
        return
    token, _ = _create_action_token(
        user=identity.user,
        purpose=ActionToken.Purpose.VERIFY_EMAIL,
        ttl_seconds=settings.AUTH_ACTION_TOKEN_TTL_SECONDS,
    )
    enqueue_auth_email(kind="auth.verify_email", token_record_id=token.id)


@transaction.atomic
def request_password_reset(*, email: str, client_ip: str) -> None:
    normalized = normalize_email(email)
    check_throttle(
        scope="email.account", subject=normalized, limit=settings.AUTH_EMAIL_ACCOUNT_LIMIT
    )
    check_throttle(scope="email.ip", subject=client_ip, limit=settings.AUTH_EMAIL_IP_LIMIT)
    identity = (
        Identity.objects.select_related("user")
        .filter(email_normalized=normalized, verified_at__isnull=False)
        .first()
    )
    if identity is None or not lock_active_user(identity.user_id):
        return
    token, _ = _create_action_token(
        user=identity.user,
        purpose=ActionToken.Purpose.RESET_PASSWORD,
        ttl_seconds=settings.AUTH_RESET_TOKEN_TTL_SECONDS,
    )
    enqueue_auth_email(kind="auth.reset_password", token_record_id=token.id)


@transaction.atomic
def confirm_password_reset(*, token_raw: str, new_password: str) -> None:
    validate_new_password(new_password)
    token = _locked_valid_token(token_raw, ActionToken.Purpose.RESET_PASSWORD)
    now = _now()
    credential = Credential.objects.select_for_update().get(user=token.user)
    credential.password_hash = hash_password(new_password)
    credential.password_changed_at = now
    credential.save(update_fields=["password_hash", "password_changed_at"])
    Session.objects.filter(user=token.user, revoked_at__isnull=True).update(revoked_at=now)
    token.used_at = now
    token.save(update_fields=["used_at"])
    AccountEvent.objects.create(user=token.user, kind="password.changed")


@transaction.atomic
def revoke_session(session: Session) -> None:
    if session.revoked_at is None:
        session.revoked_at = _now()
        session.save(update_fields=["revoked_at"])


@transaction.atomic
def revoke_all_sessions(user: User) -> int:
    count = Session.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=_now())
    AccountEvent.objects.create(user=user, kind="sessions.revoked_all")
    return count


@transaction.atomic
def rotate_session(session: Session) -> tuple[Session, str]:
    user = session.user
    revoke_session(session)
    return create_session(user)


@transaction.atomic
def begin_totp_enrollment(user: User) -> tuple[str, list[str]]:
    secret = generate_totp_secret()
    recovery_codes, digests = generate_recovery_codes()
    TotpCredential.objects.update_or_create(
        user=user,
        defaults={
            "secret_ciphertext": encrypt_secret(secret),
            "recovery_code_digests": digests,
            "confirmed_at": None,
        },
    )
    return secret, recovery_codes


@transaction.atomic
def confirm_totp_enrollment(user: User, code: str) -> None:
    credential = TotpCredential.objects.select_for_update().get(user=user)
    if not verify_totp(decrypt_secret(credential.secret_ciphertext), code):
        raise AuthenticationFailedError(GENERIC_AUTH_FAILURE)
    credential.confirmed_at = _now()
    credential.save(update_fields=["confirmed_at"])
    AccountEvent.objects.create(user=user, kind="two_factor.enabled")


@transaction.atomic
def request_data_deletion(user: User) -> tuple[DataDeletionRequest, bool]:
    request, created = DataDeletionRequest.objects.get_or_create(user=user)
    if created:
        AccountEvent.objects.create(user=user, kind="data_deletion_requested")
    return request, created


@transaction.atomic
def close_requested_account(request_id: uuid.UUID) -> tuple[User, bool]:
    deletion = DataDeletionRequest.objects.select_for_update().get(pk=request_id)
    user = User.objects.select_for_update().get(pk=deletion.user_id)
    if deletion.access_closed_at is not None:
        return user, False
    user.is_active = False
    user.save(update_fields=["is_active", "updated_at"])
    revoke_all_sessions(user)
    ActionToken.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=_now())
    deletion.access_closed_at = _now()
    deletion.save(update_fields=["access_closed_at"])
    return user, True
