import uuid
from datetime import datetime
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError

from contexts.audit.services import record
from contexts.identity.selectors import is_active_staff
from contexts.jobs.models import Job, JobChange
from contexts.orgs.selectors import owned_organization_ids
from contexts.orgs.services import locked_organization_status


class JobConflict(APIException):
    status_code = 409
    default_detail = "The vacancy has changed or the transition is unavailable."


EMPLOYER_TRANSITIONS = {
    "submit": ({Job.State.DRAFT, Job.State.REJECTED}, Job.State.PENDING),
    "pause": ({Job.State.PUBLISHED}, Job.State.PAUSED),
    "resume": ({Job.State.PAUSED}, Job.State.PUBLISHED),
    "close": (
        {
            Job.State.DRAFT,
            Job.State.PENDING,
            Job.State.PUBLISHED,
            Job.State.PAUSED,
            Job.State.REJECTED,
        },
        Job.State.CLOSED,
    ),
}
STAFF_TRANSITIONS = {
    "publish": ({Job.State.PENDING}, Job.State.PUBLISHED),
    "reject": ({Job.State.PENDING}, Job.State.REJECTED),
}


def _record(job: Job, actor: uuid.UUID, reason: str = "") -> None:
    JobChange.objects.create(
        job=job,
        revision=job.revision,
        actor_user_id=actor,
        state=job.state,
        content=job.content,
        reason=reason,
    )


def _require_owner(actor: uuid.UUID, organization_id: uuid.UUID) -> None:
    if not owned_organization_ids(actor).filter(organization_id=organization_id).exists():
        raise NotFound()


def _require_revision(job: Job, revision: int) -> None:
    if job.revision != revision:
        raise JobConflict()


@transaction.atomic
def create_job(
    actor: uuid.UUID,
    organization_id: uuid.UUID,
    content: dict[str, Any],
    closes_at: datetime | None,
) -> Job:
    _require_owner(actor, organization_id)
    job = Job.objects.create(organization_id=organization_id, content=content, closes_at=closes_at)
    _record(job, actor)
    return job


@transaction.atomic
def edit_job(
    actor: uuid.UUID, job: Job, revision: int, content: dict[str, Any], closes_at: datetime | None
) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    _require_owner(actor, job.organization_id)
    _require_revision(job, revision)
    if job.state == Job.State.CLOSED:
        raise JobConflict()
    if job.content == content:
        return job
    job.content = content
    job.closes_at = closes_at
    if job.state in (Job.State.PENDING, Job.State.PUBLISHED, Job.State.PAUSED):
        job.state = Job.State.PENDING
    else:
        job.state = Job.State.DRAFT
    job.revision += 1
    job.save(update_fields=["content", "closes_at", "state", "revision"])
    _record(job, actor)
    return job


@transaction.atomic
def transition(actor: uuid.UUID, job: Job, revision: int, action: str, reason: str) -> Job:
    job = Job.objects.select_for_update().get(pk=job.pk)
    if action in STAFF_TRANSITIONS:
        if not is_active_staff(actor):
            raise PermissionDenied()
        if not reason:
            raise ValidationError({"reason": "A moderation reason is required."})
        states, target = STAFF_TRANSITIONS[action]
    else:
        _require_owner(actor, job.organization_id)
        states, target = EMPLOYER_TRANSITIONS[action]
    _require_revision(job, revision)
    if job.state not in states:
        raise JobConflict()
    if action in ("submit", "publish", "resume"):
        if not locked_organization_status(job.organization_id):
            raise PermissionDenied()
        if job.closes_at is not None and job.closes_at <= timezone.now():
            raise JobConflict()
    job.state = target
    job.revision += 1
    job.save(update_fields=["state", "revision"])
    _record(job, actor, reason)
    if action in STAFF_TRANSITIONS:
        record(actor, f"job_{action}", "job", job.id, reason)
    return job
