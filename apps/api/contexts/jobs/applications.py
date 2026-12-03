import hashlib
import json
import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from contexts.evidence.selectors import application_evidence_snapshot
from contexts.identity.selectors import is_verified_user, lock_active_user
from contexts.jobs.access import company_applications, lock_application_management
from contexts.jobs.models import Application, ApplicationEvent, Job
from contexts.jobs.services import JobConflict
from contexts.matching.services import coverage
from contexts.notifications.services import enqueue_notice
from contexts.orgs.services import locked_organization_status
from contexts.profiles.selectors import application_profile_snapshot

Status = Application.Status
TERMINAL = {Status.HIRED, Status.REJECTED, Status.WITHDRAWN}
NEXT = {
    Status.SUBMITTED: Status.SCREENING,
    Status.SCREENING: Status.SHORTLISTED,
    Status.SHORTLISTED: Status.ASSESSMENT,
    Status.ASSESSMENT: Status.INTERVIEW,
    Status.INTERVIEW: Status.OFFER,
    Status.OFFER: Status.HIRED,
}


class ApplicationConflict(JobConflict):
    default_detail = "The application already exists or its status has changed."


def _event(application: Application, actor: uuid.UUID) -> ApplicationEvent:
    return ApplicationEvent.objects.create(
        application=application,
        actor_user_id=actor,
        status=application.status,
        version=application.version,
    )


@transaction.atomic
def apply(
    actor: uuid.UUID, job_id: uuid.UUID, request_key: uuid.UUID, cover_letter: str
) -> Application:
    if not lock_active_user(actor) or not is_verified_user(actor):
        raise PermissionDenied()
    request_hash = hashlib.sha256(
        json.dumps([str(job_id), cover_letter], ensure_ascii=False).encode()
    ).hexdigest()
    existing = Application.objects.filter(candidate_id=actor, request_key=request_key).first()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise ApplicationConflict("The request key was already used for different data.")
        return existing
    job = Job.objects.select_for_update().filter(pk=job_id).first()
    if (
        job is None
        or job.state != Job.State.PUBLISHED
        or (job.closes_at is not None and job.closes_at <= timezone.now())
        or not locked_organization_status(job.organization_id)
    ):
        raise NotFound()
    if (
        Application.objects.filter(candidate_id=actor, job=job)
        .exclude(status__in=TERMINAL)
        .exists()
    ):
        raise ApplicationConflict()
    evidence = application_evidence_snapshot(actor)
    if (
        job.content["application_policy"] == "verified_required"
        and coverage(
            job.content["required_skills"], evidence, job.content.get("required_skill_levels")
        )["missing"]
    ):
        raise PermissionDenied("Verified evidence is required for the listed skills.")
    application = Application.objects.create(
        job=job,
        candidate_id=actor,
        job_revision=job.revision,
        job_title=job.content["title"],
        cover_letter=cover_letter,
        sharing_consent_at=timezone.now(),
        profile_snapshot=application_profile_snapshot(actor),
        evidence_snapshot=evidence,
        request_key=request_key,
        request_hash=request_hash,
    )
    _event(application, actor)
    return application


@transaction.atomic
def change_status(
    actor: uuid.UUID, application_id: uuid.UUID, version: int, target: str
) -> Application:
    owner_action = target == Status.WITHDRAWN
    allowed = (
        Application.objects.filter(candidate_id=actor)
        if owner_action
        else company_applications(actor, manage=True)
    )
    application = (
        allowed.select_related("job")
        .select_for_update(of=("self",))
        .filter(pk=application_id)
        .first()
    )
    if application is None:
        raise NotFound()
    if application.version != version or application.status in TERMINAL:
        raise ApplicationConflict()
    if not owner_action:
        lock_application_management(actor, application)
        if not locked_organization_status(application.job.organization_id):
            raise NotFound()
        if target not in (NEXT.get(Status(application.status)), Status.REJECTED):
            raise ApplicationConflict()
    application.status = target
    application.version += 1
    application.save(update_fields=["status", "version"])
    event = _event(application, actor)
    if not owner_action:
        enqueue_notice(
            kind="application.status_changed",
            aggregate_type="jobs.application_event",
            aggregate_id=uuid.uuid5(application.id, str(event.version)),
            recipient_id=application.candidate_id,
        )
    if owner_action:
        from contexts.jobs.contacts import revoke_application_contact

        revoke_application_contact(application)
    return application
