import hashlib
import json
import uuid

from django.db import transaction
from django.db.models import QuerySet
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from contexts.identity.selectors import is_active_staff, is_verified_user, lock_active_user
from contexts.orgs.models import Organization, OrganizationDocument, OrgMembership
from contexts.orgs.selectors import owned_organization_ids

MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_DOCUMENTS = 5
Registration = Organization.Registration


class RegistrationConflict(APIException):
    status_code = 409
    default_detail = "This registration request or operation conflicts with the current state."


def registrations(actor: uuid.UUID) -> QuerySet[Organization]:
    return Organization.objects.filter(id__in=owned_organization_ids(actor)).order_by("-created_at")


@transaction.atomic
def register(actor: uuid.UUID, key: uuid.UUID, profile: dict[str, str]) -> Organization:
    if not lock_active_user(actor) or not is_verified_user(actor):
        raise PermissionDenied()
    digest = hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()
    existing = Organization.objects.filter(registered_by=actor, registration_key=key).first()
    if existing:
        if existing.registration_hash != digest:
            raise RegistrationConflict()
        return existing
    organization = Organization.objects.create(
        **profile,
        registration=Registration.DRAFT,
        is_demo=False,
        registered_by=actor,
        registration_key=key,
        registration_hash=digest,
    )
    OrgMembership.objects.create(
        organization=organization, user_id=actor, role=OrgMembership.Role.OWNER
    )
    return organization


def _owner_registration(actor: uuid.UUID, organization_id: uuid.UUID) -> Organization:
    organization = registrations(actor).select_for_update().filter(pk=organization_id).first()
    if organization is None:
        raise NotFound()
    return organization


@transaction.atomic
def add_document(
    actor: uuid.UUID, organization_id: uuid.UUID, name: str, content: bytes
) -> OrganizationDocument:
    organization = _owner_registration(actor, organization_id)
    if organization.registration not in (Registration.DRAFT, Registration.REJECTED):
        raise RegistrationConflict()
    if not content or len(content) > MAX_DOCUMENT_BYTES:
        raise ValidationError({"file": "The file must be at most 2 MiB."})
    signatures = {
        b"%PDF-": "application/pdf",
        b"\x89PNG\r\n\x1a\n": "image/png",
        b"\xff\xd8\xff": "image/jpeg",
    }
    media_type = next(
        (value for prefix, value in signatures.items() if content.startswith(prefix)), None
    )
    if media_type is None:
        raise ValidationError({"file": "Use a PDF, PNG or JPEG document."})
    digest = hashlib.sha256(content).hexdigest()
    existing = organization.documents.defer("content").filter(digest=digest).first()
    if existing:
        return existing
    if organization.documents.count() >= MAX_DOCUMENTS:
        raise ValidationError({"file": "Maximum number of documents reached."})
    return OrganizationDocument.objects.create(
        organization=organization,
        name=name[:160],
        content=content,
        media_type=media_type,
        size=len(content),
        digest=digest,
    )


def has_reviewable_documents(organization: Organization) -> bool:
    documents = organization.documents.all()
    return (
        documents.exists()
        and not documents.exclude(scan_status=OrganizationDocument.ScanStatus.CLEAN).exists()
    )


@transaction.atomic
def submit_registration(actor: uuid.UUID, organization_id: uuid.UUID) -> None:
    organization = _owner_registration(actor, organization_id)
    if organization.registration == Registration.PENDING:
        return
    if organization.registration not in (Registration.DRAFT, Registration.REJECTED):
        raise RegistrationConflict()
    if not has_reviewable_documents(organization):
        raise ValidationError({"file": "All registration documents must pass scanning."})
    organization.registration = Registration.PENDING
    organization.save(update_fields=["registration"])


def reviewed_registrations(actor: uuid.UUID) -> QuerySet[Organization]:
    if not is_active_staff(actor):
        return Organization.objects.none()
    return Organization.objects.exclude(registration__in=(Registration.DRAFT, Registration.LEGACY))


@transaction.atomic
def update_registration(
    actor: uuid.UUID, organization_id: uuid.UUID, profile: dict[str, str]
) -> Organization:
    organization = _owner_registration(actor, organization_id)
    if organization.registration not in (Registration.DRAFT, Registration.REJECTED):
        raise RegistrationConflict()
    for field, value in profile.items():
        setattr(organization, field, value)
    organization.save(update_fields=list(profile))
    return organization


@transaction.atomic
def remove_document(actor: uuid.UUID, organization_id: uuid.UUID, document_id: uuid.UUID) -> None:
    organization = _owner_registration(actor, organization_id)
    if organization.registration not in (Registration.DRAFT, Registration.REJECTED):
        raise RegistrationConflict()
    removed, _ = organization.documents.filter(pk=document_id).delete()
    if not removed:
        raise NotFound()
