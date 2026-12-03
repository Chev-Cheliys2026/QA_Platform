import hashlib
import hmac
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from contexts.audit.services import record
from contexts.identity.security import create_link_token, normalize_email
from contexts.identity.selectors import is_active_staff
from contexts.orgs.models import Organization, OrgInvitation, OrgMembership, OrgVerificationDecision
from contexts.orgs.policies import can_invite
from contexts.orgs.registration import RegistrationConflict, has_reviewable_documents


@transaction.atomic
def set_organization_verification(
    *, actor: uuid.UUID, organization_id: uuid.UUID, verified: bool, reason: str
) -> None:
    if not is_active_staff(actor):
        raise PermissionError
    organization = Organization.objects.select_for_update().get(pk=organization_id)
    registration = Organization.Registration
    if organization.registration == registration.LEGACY:
        if organization.is_verified == verified:
            return
    else:
        target = registration.APPROVED if verified else registration.REJECTED
        if organization.registration == target:
            return
        if organization.registration != registration.PENDING and not (
            not verified and organization.registration == registration.APPROVED
        ):
            raise RegistrationConflict()
        if verified and not has_reviewable_documents(organization):
            raise RegistrationConflict()
        organization.registration = target
    organization.is_verified = verified
    organization.save(update_fields=["is_verified", "registration"])
    record(
        actor,
        "organization_verified" if verified else "organization_rejected",
        "organization",
        organization_id,
        reason,
    )
    OrgVerificationDecision.objects.create(
        organization=organization, actor_user_id=actor, verified=verified, reason=reason
    )


class InvitationForbiddenError(Exception):
    pass


class IdempotencyMismatchError(Exception):
    pass


class InvalidInvitationError(Exception):
    pass


@transaction.atomic
def create_invitation(
    *,
    actor_user_id: uuid.UUID,
    organization_id: uuid.UUID,
    email: str,
    idempotency_key: uuid.UUID,
) -> tuple[OrgInvitation, str | None]:
    organization = Organization.objects.get(id=organization_id)
    if not can_invite(actor_user_id, organization):
        raise InvitationForbiddenError
    normalized = normalize_email(email)
    request_hash = hashlib.sha256(f"{organization_id}:{normalized}".encode()).hexdigest()
    existing = OrgInvitation.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyMismatchError
        raw, _ = create_link_token(existing.id, "org_invitation")
        return existing, _dev_link(raw)
    invitation_id = uuid.uuid7()
    raw, digest = create_link_token(invitation_id, "org_invitation")
    invitation = OrgInvitation.objects.create(
        id=invitation_id,
        organization=organization,
        email_normalized=normalized,
        token_digest=digest,
        expires_at=timezone.now() + timedelta(seconds=settings.AUTH_INVITATION_TOKEN_TTL_SECONDS),
        created_by_user_id=actor_user_id,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
    )
    return invitation, _dev_link(raw)


def _dev_link(raw: str) -> str | None:
    if settings.DEBUG and settings.DEV_EXPOSE_INVITATION_LINKS:
        return f"{settings.AUTH_BASE_URL}/accept-invitation#token={raw}"
    return None


@transaction.atomic
def accept_invitation(*, actor_user_id: uuid.UUID, actor_email: str, raw: str) -> OrgMembership:
    try:
        invitation_id = uuid.UUID(raw.split(".", 1)[0])
    except (ValueError, IndexError) as exc:
        raise InvalidInvitationError from exc
    try:
        invitation = OrgInvitation.objects.select_for_update().get(id=invitation_id)
    except OrgInvitation.DoesNotExist as exc:
        raise InvalidInvitationError from exc
    expected, digest = create_link_token(invitation.id, "org_invitation")
    now = timezone.now()
    if (
        not hmac.compare_digest(expected, raw)
        or not hmac.compare_digest(digest, invitation.token_digest)
        or invitation.used_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= now
        or invitation.email_normalized != normalize_email(actor_email)
    ):
        raise InvalidInvitationError
    membership, _ = OrgMembership.objects.get_or_create(
        organization=invitation.organization,
        user_id=actor_user_id,
        defaults={"role": OrgMembership.Role.MEMBER},
    )
    invitation.used_at = now
    invitation.accepted_by_user_id = actor_user_id
    invitation.save(update_fields=["used_at", "accepted_by_user_id"])
    return membership


def locked_organization_status(organization_id: uuid.UUID) -> bool:
    verified: bool | None = (
        Organization.objects.select_for_update()
        .filter(pk=organization_id)
        .values_list("is_verified", flat=True)
        .first()
    )
    return verified is True


def lock_existing_organization(organization_id: uuid.UUID) -> bool:
    return Organization.objects.select_for_update().filter(pk=organization_id).exists()
