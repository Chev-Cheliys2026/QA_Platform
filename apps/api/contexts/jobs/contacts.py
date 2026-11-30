import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from contexts.identity.selectors import is_verified_user, lock_active_user
from contexts.jobs.access import company_applications, lock_application_management
from contexts.jobs.applications import ApplicationConflict
from contexts.jobs.models import Application, ContactRequest
from contexts.notifications.services import enqueue_notice
from contexts.orgs.services import locked_organization_status
from contexts.profiles.policies import APPLICATION_CONTACT_PURPOSE
from contexts.profiles.selectors import contact_grant_is_active
from contexts.profiles.services import create_grant, revoke_grant

Decision = ContactRequest.Decision


@transaction.atomic
def request_contact(actor: uuid.UUID, application_id: uuid.UUID) -> None:
    application = (
        company_applications(actor, manage=True)
        .select_related("job")
        .select_for_update(of=("self",))
        .filter(pk=application_id)
        .first()
    )
    if (
        application is None
        or not is_verified_user(application.candidate_id)
        or application.candidate_id == actor
        or application.status == Application.Status.WITHDRAWN
    ):
        raise NotFound()
    lock_application_management(actor, application)
    if not locked_organization_status(application.job.organization_id):
        raise NotFound()
    _, created = ContactRequest.objects.get_or_create(
        application=application, defaults={"requested_by": actor}
    )
    if created:
        enqueue_notice(
            kind="application.contact_requested",
            aggregate_type="jobs.application",
            aggregate_id=application.id,
            recipient_id=application.candidate_id,
        )


def revoke_application_contact(application: Application) -> None:
    request = ContactRequest.objects.filter(application=application).first()
    if request is None or request.decision not in (Decision.PENDING, Decision.APPROVED):
        return
    if request.grant_id is not None:
        try:
            revoke_grant(
                user_id=application.candidate_id,
                grant_id=request.grant_id,
                reason="application_contact_revoked",
            )
        except ValueError:
            if contact_grant_is_active(request.grant_id):
                raise
    request.decision = Decision.REVOKED
    request.decided_at = timezone.now()
    request.save(update_fields=["decision", "decided_at"])


@transaction.atomic
def decide_contact(actor: uuid.UUID, application_id: uuid.UUID, decision: str) -> None:
    if not lock_active_user(actor):
        raise NotFound()
    application = (
        Application.objects.filter(pk=application_id, candidate_id=actor)
        .select_related("job")
        .select_for_update(of=("self",))
        .first()
    )
    if application is None:
        raise NotFound()
    request = ContactRequest.objects.filter(application=application).first()
    if request is None:
        raise NotFound()
    if request.decision == decision:
        return
    if decision == Decision.REVOKED:
        if request.decision not in (Decision.PENDING, Decision.APPROVED):
            raise ApplicationConflict()
        revoke_application_contact(application)
        return
    if request.decision != Decision.PENDING or application.status == Application.Status.WITHDRAWN:
        raise ApplicationConflict()
    if decision == Decision.APPROVED:
        if not locked_organization_status(application.job.organization_id):
            raise ApplicationConflict()
        grant = create_grant(
            user_id=actor,
            organization_id=application.job.organization_id,
            purpose=APPLICATION_CONTACT_PURPOSE,
            contact_access=True,
            expires_at=timezone.now() + timedelta(days=7),
        )
        request.grant_id = grant.id
    request.decision = decision
    request.decided_at = timezone.now()
    request.save(update_fields=["decision", "decided_at", "grant_id"])


@transaction.atomic
def clear_closed_candidate_projections(user_id: uuid.UUID) -> None:
    applications = (
        Application.objects.select_for_update().filter(candidate_id=user_id).order_by("pk")
    )
    for application in applications:
        revoke_application_contact(application)
    applications.update(profile_snapshot={}, evidence_snapshot=[], cover_letter="")
