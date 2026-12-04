import json
import os
import re
import urllib.request
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any, Protocol, cast

import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.consent.models import ConsentReceipt, LegalDocument
from contexts.identity.models import (
    ActionToken,
    Credential,
    Identity,
    Session,
    StaffAssignment,
    User,
)
from contexts.identity.security import totp_code
from contexts.notifications.models import OutboxEvent
from contexts.notifications.services import enqueue_notice, process_outbox_event
from contexts.orgs.models import Organization, OrgInvitation, OrgMembership

pytestmark = pytest.mark.django_db(transaction=True)

MAILPIT_API_URL = os.getenv("MAILPIT_API_URL", "http://mail:8025")
PASSWORD = "Correct-Horse-Battery-2026!"
NEW_PASSWORD = "New-Correct-Horse-2026!"


class _TestResponse(Protocol):
    status_code: int

    def json(self) -> dict[str, Any]: ...

    def __getitem__(self, key: str) -> str: ...


def _mailpit(method: str, path: str) -> dict[str, object]:
    request = urllib.request.Request(f"{MAILPIT_API_URL}{path}", method=method)
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310 - local Mailpit.
        data: dict[str, object] = json.load(response)
    return data


def _clear_mailpit() -> None:
    request = urllib.request.Request(f"{MAILPIT_API_URL}/api/v1/messages", method="DELETE")
    with urllib.request.urlopen(request, timeout=5):  # noqa: S310 - local Mailpit.
        pass


@pytest.fixture(autouse=True)
def clear_mailpit() -> Iterator[None]:
    _clear_mailpit()
    yield
    _clear_mailpit()


def _document(locale: str = "uz-Latn-UZ") -> LegalDocument:
    document, _ = LegalDocument.objects.get_or_create(
        slug="terms",
        version="demo-s1",
        locale=locale,
        defaults={
            "purpose": "account",
            "content_template": "LEGAL-REVIEW-REQUIRED: demo terms",
            "is_demo": True,
        },
    )
    return document


def _csrf_client() -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return client


def _post(client: APIClient, path: str, data: dict[str, object]) -> _TestResponse:
    token = client.cookies["csrftoken"].value
    return cast(_TestResponse, client.post(path, data, format="json", HTTP_X_CSRFTOKEN=token))


def _register(client: APIClient, email: str = "candidate@example.invalid") -> None:
    document = _document()
    response = _post(
        client,
        "/api/v1/auth/register",
        {
            "email": email,
            "password": PASSWORD,
            "locale": "uz-Latn-UZ",
            "consent_document_ids": [str(document.id)],
        },
    )
    assert response.status_code == 202


def _deliver_latest() -> str:
    event = OutboxEvent.objects.latest("created_at")
    assert event.payload == {}
    process_outbox_event(event.id)
    listing = _mailpit("GET", "/api/v1/messages")
    messages = listing["messages"]
    assert isinstance(messages, list) and messages
    message_id = messages[0]["ID"]
    message = _mailpit("GET", f"/api/v1/message/{message_id}")
    text = message["Text"]
    html = message["HTML"]
    assert isinstance(text, str)
    assert isinstance(html, str) and '<html lang="uz-Latn-UZ">' in html
    match = re.search(r"#token=([^\s]+)", text)
    assert match is not None
    link = next(line for line in text.splitlines() if "#token=" in line)
    assert f'href="{link}"' in html
    domain_path = "verify-email" if event.kind == "auth.verify_email" else "reset-password"
    assert f"/{domain_path}#token=" in link
    return match.group(1)


def _verify_registered(client: APIClient, email: str = "candidate@example.invalid") -> str:
    _register(client, email)
    raw = _deliver_latest()
    response = _post(client, "/api/v1/auth/verify-email", {"token": raw})
    assert response.status_code == 200
    return raw


def _login(client: APIClient, email: str = "candidate@example.invalid") -> _TestResponse:
    return _post(
        client,
        "/api/v1/auth/login",
        {"email": email, "password": PASSWORD},
    )


def test_tc_auth_001_registration_is_consented_hashed_and_delivered_via_mailpit() -> None:
    """TC-AUTH-001 [AUTH-001, AUTH-002, PRIV-001, NTF-001]."""
    client = _csrf_client()
    _register(client)

    identity = Identity.objects.get(email_normalized="candidate@example.invalid")
    credential = Credential.objects.get(user=identity.user)
    action = ActionToken.objects.get(user=identity.user)
    assert credential.password_hash.startswith("argon2$")
    assert action.token_digest and "candidate" not in action.token_digest
    assert ConsentReceipt.objects.filter(user_id=identity.user_id, locale="uz-Latn-UZ").exists()
    raw = _deliver_latest()
    assert raw not in action.token_digest
    assert _post(client, "/api/v1/auth/verify-email", {"token": raw}).status_code == 200


def test_tc_auth_002_verification_token_is_one_time() -> None:
    """TC-AUTH-002 [AUTH-002]: a consumed verification token cannot be replayed."""
    client = _csrf_client()
    raw = _verify_registered(client)
    replay = _post(client, "/api/v1/auth/verify-email", {"token": raw})
    assert replay.status_code == 400
    assert replay.json()["code"] == "invalid_token"


def test_tc_auth_003_expired_verification_token_is_rejected() -> None:
    """TC-AUTH-003 [AUTH-002]: TTL is enforced server-side."""
    client = _csrf_client()
    _register(client)
    raw = _deliver_latest()
    ActionToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    response = _post(client, "/api/v1/auth/verify-email", {"token": raw})
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_token"


def test_tc_auth_004_duplicate_registration_does_not_enumerate() -> None:
    """TC-AUTH-004 [AUTH-001]: duplicate and new valid registrations share the response."""
    client = _csrf_client()
    _register(client)
    document = LegalDocument.objects.get()
    duplicate = _post(
        client,
        "/api/v1/auth/register",
        {
            "email": "candidate@example.invalid",
            "password": PASSWORD,
            "locale": "uz-Latn-UZ",
            "consent_document_ids": [str(document.id)],
        },
    )
    assert duplicate.status_code == 202
    assert duplicate.json() == {"status": "accepted"}
    assert Identity.objects.count() == 1
    invalid_payload: dict[str, object] = {
        "email": "candidate@example.invalid",
        "password": PASSWORD,
        "locale": "uz-Latn-UZ",
        "consent_document_ids": [str(uuid.uuid7())],
    }
    duplicate_invalid = _post(client, "/api/v1/auth/register", invalid_payload)
    invalid_payload["email"] = "new@example.invalid"
    new_invalid = _post(client, "/api/v1/auth/register", invalid_payload)
    assert duplicate_invalid.status_code == new_invalid.status_code == 422


def test_tc_auth_005_reset_request_is_non_enumerating_and_only_latest_is_active() -> None:
    """TC-AUTH-005 [AUTH-003, AUTH-005, NTF-001]."""
    client = _csrf_client()
    _verify_registered(client)
    unknown = _post(client, "/api/v1/auth/password/reset", {"email": "absent@example.invalid"})
    known = _post(client, "/api/v1/auth/password/reset", {"email": "candidate@example.invalid"})
    assert unknown.status_code == known.status_code == 202
    first = ActionToken.objects.filter(purpose=ActionToken.Purpose.RESET_PASSWORD).get()
    first_raw = _deliver_latest()
    second = _post(client, "/api/v1/auth/password/reset", {"email": "candidate@example.invalid"})
    assert second.status_code == 202
    first.refresh_from_db()
    assert first.revoked_at is not None
    assert (
        _post(
            client,
            "/api/v1/auth/password/confirm",
            {"token": first_raw, "new_password": NEW_PASSWORD},
        ).status_code
        == 400
    )


def test_tc_auth_006_reset_is_one_time_and_revokes_sessions() -> None:
    """TC-AUTH-006 [AUTH-003, AUTH-004]: reset consumes token and revokes sessions."""
    client = _csrf_client()
    _verify_registered(client)
    assert _login(client).status_code == 200
    assert Session.objects.filter(revoked_at__isnull=True).count() == 1
    assert (
        _post(
            client, "/api/v1/auth/password/reset", {"email": "candidate@example.invalid"}
        ).status_code
        == 202
    )
    raw = _deliver_latest()
    changed = _post(
        client,
        "/api/v1/auth/password/confirm",
        {"token": raw, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200
    assert not Session.objects.filter(revoked_at__isnull=True).exists()
    replay = _post(
        client,
        "/api/v1/auth/password/confirm",
        {"token": raw, "new_password": NEW_PASSWORD},
    )
    assert replay.status_code == 400


@override_settings(AUTH_LOGIN_ACCOUNT_LIMIT=2, AUTH_LOGIN_IP_LIMIT=10)
def test_tc_auth_007_login_is_throttled_by_account() -> None:
    """TC-AUTH-007 [AUTH-005]: repeated login attempts are rate limited."""
    client = _csrf_client()
    for _ in range(2):
        response = _post(
            client,
            "/api/v1/auth/login",
            {"email": "absent@example.invalid", "password": PASSWORD},
        )
        assert response.status_code == 401
    limited = _post(
        client,
        "/api/v1/auth/login",
        {"email": "absent@example.invalid", "password": PASSWORD},
    )
    assert limited.status_code == 429
    assert limited["Retry-After"] == str(settings.AUTH_THROTTLE_WINDOW_SECONDS)


def test_tc_auth_008_session_rotation_invalidates_the_old_cookie() -> None:
    """TC-AUTH-008 [AUTH-004]: session rotation prevents replay."""
    client = _csrf_client()
    _verify_registered(client)
    assert _login(client).status_code == 200
    old_cookie = client.cookies[settings.AUTH_SESSION_COOKIE].value
    assert _post(client, "/api/v1/auth/sessions/rotate", {}).status_code == 200
    new_cookie = client.cookies[settings.AUTH_SESSION_COOKIE].value
    assert old_cookie != new_cookie
    replay = _csrf_client()
    replay.cookies[settings.AUTH_SESSION_COOKIE] = old_cookie
    assert replay.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 200


def test_tc_auth_009_unsafe_requests_require_csrf() -> None:
    """TC-AUTH-009 [AUTH-004]: cookie-independent public mutations also require CSRF."""
    client = APIClient(enforce_csrf_checks=True)
    response = client.post(
        "/api/v1/auth/login",
        {"email": "candidate@example.invalid", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 403


@override_settings(DEBUG=True, DEV_EXPOSE_INVITATION_LINKS=True)
def test_tc_auth_010_invitation_is_bound_to_email_and_organization() -> None:
    """TC-AUTH-010 [AUTH-006, AUTH-007]: a foreign user cannot accept an invitation."""
    owner_client = _csrf_client()
    _verify_registered(owner_client, "owner@example.invalid")
    assert _login(owner_client, "owner@example.invalid").status_code == 200
    owner = Identity.objects.get(email_normalized="owner@example.invalid").user
    organization = Organization.objects.create(name="Demo organization", is_demo=True)
    OrgMembership.objects.create(
        organization=organization, user_id=owner.id, role=OrgMembership.Role.OWNER
    )
    created = _post(
        owner_client,
        f"/api/v1/orgs/{organization.id}/invitations",
        {"email": "member@example.invalid"},
    )
    assert created.status_code == 422  # Idempotency-Key is mandatory.
    key = str(uuid.uuid7())
    csrf = owner_client.cookies["csrftoken"].value
    created = owner_client.post(
        f"/api/v1/orgs/{organization.id}/invitations",
        {"email": "member@example.invalid"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf,
        HTTP_IDEMPOTENCY_KEY=key,
    )
    assert created.status_code == 201
    dev_link = created.json()["dev_link"]
    assert isinstance(dev_link, str)
    raw = dev_link.split("#token=", 1)[1]
    foreign = _csrf_client()
    _verify_registered(foreign, "foreign@example.invalid")
    assert _login(foreign, "foreign@example.invalid").status_code == 200
    denied = _post(foreign, "/api/v1/org-invitations/accept", {"token": raw})
    assert denied.status_code == 400
    invitation = OrgInvitation.objects.get()
    assert invitation.organization_id == organization.id and invitation.used_at is None


@override_settings(DEBUG=True, DEV_EXPOSE_INVITATION_LINKS=True)
def test_tc_auth_011_invitation_is_idempotent_and_one_time() -> None:
    """TC-AUTH-011 [AUTH-006, AUTH-007]: invite creation is idempotent and acceptance one-time."""
    owner_client = _csrf_client()
    _verify_registered(owner_client, "owner@example.invalid")
    assert _login(owner_client, "owner@example.invalid").status_code == 200
    owner = Identity.objects.get(email_normalized="owner@example.invalid").user
    organization = Organization.objects.create(name="Demo organization", is_demo=True)
    OrgMembership.objects.create(
        organization=organization, user_id=owner.id, role=OrgMembership.Role.OWNER
    )
    key = str(uuid.uuid7())
    csrf = owner_client.cookies["csrftoken"].value

    def request() -> _TestResponse:
        return cast(
            _TestResponse,
            owner_client.post(
                f"/api/v1/orgs/{organization.id}/invitations",
                {"email": "member@example.invalid"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
                HTTP_IDEMPOTENCY_KEY=key,
            ),
        )

    first, replay = request(), request()
    assert first.status_code == replay.status_code == 201
    assert first.json()["id"] == replay.json()["id"]
    member = _csrf_client()
    _verify_registered(member, "member@example.invalid")
    assert _login(member, "member@example.invalid").status_code == 200
    raw = first.json()["dev_link"].split("#token=", 1)[1]
    assert _post(member, "/api/v1/org-invitations/accept", {"token": raw}).status_code == 200
    assert _post(member, "/api/v1/org-invitations/accept", {"token": raw}).status_code == 400


def test_tc_auth_012_staff_login_requires_totp_and_recovery_is_one_time() -> None:
    """TC-AUTH-012 [AUTH-008]: staff requires a confirmed second factor."""
    client = _csrf_client()
    _verify_registered(client)
    assert _login(client).status_code == 200
    enrolled = _post(client, "/api/v1/auth/2fa/enroll", {})
    assert enrolled.status_code == 200
    secret = enrolled.json()["secret"]
    recovery = enrolled.json()["recovery_codes"][0]
    assert (
        _post(client, "/api/v1/auth/2fa/enroll/confirm", {"code": totp_code(secret)}).status_code
        == 200
    )
    user = Identity.objects.get(email_normalized="candidate@example.invalid").user
    StaffAssignment.objects.create(user=user)
    second_factor = _login(client)
    assert second_factor.status_code == 202
    challenge = second_factor.json()["challenge_token"]
    confirmed = _post(
        client,
        "/api/v1/auth/2fa/confirm",
        {"challenge_token": challenge, "code": recovery},
    )
    assert confirmed.status_code == 200
    next_challenge = _login(client).json()["challenge_token"]
    reused = _post(
        client,
        "/api/v1/auth/2fa/confirm",
        {"challenge_token": next_challenge, "code": recovery},
    )
    assert reused.status_code == 401


def test_production_rejects_dev_invitation_links_and_mailpit() -> None:
    """[AUTH-007, NTF-001]: production cannot start with dev-only delivery settings."""
    from django.core.checks import run_checks

    with override_settings(
        DEBUG=False,
        DEV_EXPOSE_INVITATION_LINKS=True,
        SMTP_HOST="mail",
        BREACHED_PASSWORD_CHECKER="demo",
    ):
        ids = {error.id for error in run_checks(tags=["security"])}
    assert {"identity.E001", "identity.E002", "identity.E003"}.issubset(ids)


def test_outbox_rejects_sensitive_payload_keys() -> None:
    """[PRIV-005, NTF-001]: outbox payload cannot carry email, password or raw tokens."""
    from contexts.notifications.services import validate_outbox_payload

    for key in ("email", "password", "token", "raw_token"):
        with pytest.raises(ValueError):
            validate_outbox_payload({key: "forbidden"})


def test_notification_tasks_are_registered_by_celery() -> None:
    """[NTF-001]: worker discovery includes dispatcher and delivery tasks."""
    from config.celery import app

    app.loader.import_default_modules()
    assert "notifications.dispatch_pending_outbox" in app.tasks
    assert "notifications.process_outbox_event" in app.tasks


def test_logout_and_revoke_all_invalidate_active_sessions() -> None:
    """[AUTH-004]: logout and revoke-all both invalidate server-side sessions."""
    client = _csrf_client()
    _verify_registered(client)
    assert _login(client).status_code == 200
    assert _post(client, "/api/v1/auth/logout", {}).status_code == 200
    assert not Session.objects.filter(revoked_at__isnull=True).exists()
    assert _login(client).status_code == 200
    assert _post(client, "/api/v1/auth/sessions/revoke-all", {}).status_code == 200
    assert not Session.objects.filter(revoked_at__isnull=True).exists()


def test_ntf_001_contact_notice_delivered_to_mailpit_only_once() -> None:
    user = User.objects.create(locale="en")
    Identity.objects.create(
        user=user, email_normalized="notice@example.invalid", verified_at=timezone.now()
    )
    event = enqueue_notice(
        kind="application.contact_requested",
        aggregate_type="jobs.application",
        aggregate_id=uuid.uuid4(),
        recipient_id=user.id,
    )
    process_outbox_event(event.id)
    process_outbox_event(event.id)
    messages = _mailpit("GET", "/api/v1/messages")["messages"]
    assert isinstance(messages, list) and len(messages) == 1
    message = _mailpit("GET", f"/api/v1/message/{messages[0]['ID']}")
    assert message["Subject"] == "QA Uz: Contact details requested"
    assert isinstance(message["Text"], str)
    assert "/jobs/applications" in message["Text"]
    assert isinstance(message["HTML"], str)
    assert '<html lang="en">' in message["HTML"]


def test_email_verification_resend_replaces_expired_link() -> None:
    client = _csrf_client()
    email = "resend@example.invalid"
    _register(client, email)
    expired = _deliver_latest()
    ActionToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert _post(client, "/api/v1/auth/verify-email", {"token": expired}).json()["code"] == (
        "invalid_token"
    )

    path = "/api/v1/auth/verify-email/resend"
    accepted = _post(client, path, {"email": email})
    assert accepted.status_code == 202
    raw = _deliver_latest()
    assert raw != expired
    assert _post(client, "/api/v1/auth/verify-email", {"token": raw}).status_code == 200
    event_count = OutboxEvent.objects.count()
    for address in (email, "unknown@example.invalid"):
        response = _post(client, path, {"email": address})
        assert response.status_code == accepted.status_code and response.json() == accepted.json()
    assert OutboxEvent.objects.count() == event_count
