import uuid
from datetime import datetime
from typing import TypedDict

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from contexts.audit.services import record
from contexts.identity.selectors import lock_active_user
from contexts.jobs.access import candidate_matching_jobs
from contexts.jobs.models import (
    Application,
    EmployerAssignment,
    EmployerOffer,
    EmployerSubmission,
    EmployerTask,
    Job,
    JobAccess,
)
from contexts.jobs.services import JobConflict
from contexts.notifications.services import enqueue_notice
from contexts.orgs.selectors import (
    active_job_team_ids,
    organization_name,
    organization_owner_ids,
    owned_organization_ids,
    verified_organizations,
)
from contexts.orgs.services import locked_organization_status
from contexts.profiles.selectors import find_profile_by_public_id, has_task_assignment_grant

AssignmentState = EmployerAssignment.State
OfferState = EmployerOffer.State
ACTIVE_APPLICATIONS = (
    Application.Status.SUBMITTED,
    Application.Status.SCREENING,
    Application.Status.SHORTLISTED,
    Application.Status.ASSESSMENT,
    Application.Status.INTERVIEW,
    Application.Status.OFFER,
    Application.Status.HIRED,
)


class TaskContent(TypedDict):
    organization_id: uuid.UUID
    job_id: uuid.UUID | None
    application_id: uuid.UUID | None
    title: str
    description: str
    criteria: str
    skills: dict[str, str]
    deadline: datetime


def company_tasks(actor: uuid.UUID) -> QuerySet[EmployerTask]:
    return EmployerTask.objects.filter(organization_id__in=verified_organizations()).filter(
        Q(job_id__in=candidate_matching_jobs(actor).order_by().values("id"))
        | Q(job_id__isnull=True, organization_id__in=owned_organization_ids(actor))
    )


def require_task_manager(actor: uuid.UUID, task: EmployerTask) -> None:
    if not locked_organization_status(task.organization_id):
        raise NotFound()
    if task.job_id is not None:
        Job.objects.select_for_update().get(pk=task.job_id)
    if not company_tasks(actor).filter(pk=task.pk).exists():
        raise NotFound()


@transaction.atomic
def create_task(actor: uuid.UUID, request_key: uuid.UUID, content: TaskContent) -> EmployerTask:
    if not lock_active_user(actor) or not locked_organization_status(content["organization_id"]):
        raise NotFound()
    application_id = content["application_id"]
    job_id = content["job_id"]
    authorized_jobs = candidate_matching_jobs(actor).filter(
        organization_id=content["organization_id"]
    )
    if application_id is not None:
        application = Application.objects.filter(
            pk=application_id, job_id__in=authorized_jobs.values("id")
        ).first()
        if application is None or (job_id is not None and job_id != application.job_id):
            raise NotFound()
        job_id = application.job_id
    if job_id is not None:
        Job.objects.select_for_update().filter(pk=job_id).first()
        allowed = authorized_jobs.filter(pk=job_id).exists()
    else:
        allowed = content["organization_id"] in owned_organization_ids(actor)
    if not allowed:
        raise NotFound()

    values = dict(content)
    values["job_id"] = job_id
    existing = EmployerTask.objects.filter(created_by=actor, request_key=request_key).first()
    if existing is not None:
        if any(getattr(existing, field) != value for field, value in values.items()):
            raise JobConflict("The same request key was used for different task data.")
        return existing
    if content["deadline"] <= timezone.now():
        raise ValidationError({"deadline": "The deadline must be in the future."})
    task = EmployerTask.objects.create(
        created_by=actor,
        request_key=request_key,
        organization_label=organization_name(content["organization_id"]),
        **values,
    )
    record(actor, "employer_task_created", "employer_task", task.id, "")
    return task


def _notify(assignment: EmployerAssignment, recipient: uuid.UUID) -> None:
    enqueue_notice(
        kind="employer_task.updated",
        aggregate_type="jobs.employer_assignment",
        aggregate_id=assignment.id,
        recipient_id=recipient,
    )


def _notify_company(assignment: EmployerAssignment) -> None:
    task = assignment.task
    recipients = set(organization_owner_ids(task.organization_id))
    if task.job_id is not None:
        recipients.update(
            JobAccess.objects.filter(
                job_id=task.job_id,
                role=JobAccess.Role.RECRUITER,
                user_id__in=active_job_team_ids(task.organization_id),
            ).values_list("user_id", flat=True)
        )
    for recipient in sorted(recipients - {assignment.candidate_id}):
        _notify(assignment, recipient)


@transaction.atomic
def assign_task(
    actor: uuid.UUID,
    task_id: uuid.UUID,
    application_id: uuid.UUID | None,
    candidate_profile_id: uuid.UUID | None,
) -> EmployerAssignment:
    task = company_tasks(actor).filter(pk=task_id).first()
    if task is None:
        raise NotFound()
    if task.application_id is not None and (
        application_id not in (None, task.application_id) or candidate_profile_id is not None
    ):
        raise NotFound()
    if (application_id := task.application_id or application_id) is not None:
        application = Application.objects.filter(
            pk=application_id, job__organization_id=task.organization_id
        ).first()
        if application is None or (task.job_id is not None and application.job_id != task.job_id):
            raise NotFound()
        candidate_id = application.candidate_id
    elif candidate_profile_id is not None:
        profile = find_profile_by_public_id(candidate_profile_id)
        if profile is None:
            raise NotFound()
        candidate_id = profile.user_id
    else:
        raise ValidationError("Choose an application or a candidate.")
    if candidate_id == actor or not lock_active_user(candidate_id):
        raise NotFound()
    require_task_manager(actor, task)
    existing = EmployerAssignment.objects.filter(task=task, candidate_id=candidate_id).first()
    if existing is not None:
        return existing
    if task.deadline <= timezone.now():
        raise JobConflict("The task deadline has passed.")
    applications = Application.objects.filter(
        candidate_id=candidate_id,
        job__organization_id=task.organization_id,
        status__in=ACTIVE_APPLICATIONS,
    )
    if application_id is not None:
        applications = applications.filter(pk=application_id)
    elif task.job_id is not None:
        applications = applications.filter(job_id=task.job_id)
    if not applications.select_for_update(of=("self",)).exists() and (
        task.application_id is not None
        or not has_task_assignment_grant(candidate_id, task.organization_id)
    ):
        raise NotFound()
    assignment = EmployerAssignment.objects.create(
        task=task, candidate_id=candidate_id, assigned_by=actor
    )
    record(actor, "employer_task_assigned", "employer_assignment", assignment.id, "")
    _notify(assignment, candidate_id)
    return assignment


def _locked_assignment(
    actor: uuid.UUID, assignment_id: uuid.UUID, *, candidate: bool
) -> EmployerAssignment:
    pool = EmployerAssignment.objects.select_related("task")
    if candidate:
        pool = pool.filter(candidate_id=actor)
    else:
        pool = pool.filter(task_id__in=company_tasks(actor).values("id"))
    assignment = pool.filter(pk=assignment_id).first()
    if assignment is None or not lock_active_user(assignment.candidate_id):
        raise NotFound()
    if candidate:
        if not locked_organization_status(assignment.task.organization_id):
            raise NotFound()
    else:
        require_task_manager(actor, assignment.task)
    return pool.select_for_update(of=("self",)).get(pk=assignment_id)


@transaction.atomic
def submit_task(actor: uuid.UUID, assignment_id: uuid.UUID, work: str) -> EmployerAssignment:
    assignment = _locked_assignment(actor, assignment_id, candidate=True)
    previous = EmployerSubmission.objects.filter(assignment=assignment).first()
    if previous is not None and previous.work == work:
        return assignment
    now = timezone.now()
    if assignment.state != AssignmentState.ASSIGNED or assignment.task.deadline <= now:
        raise JobConflict("This assignment no longer accepts submissions.")
    EmployerSubmission.objects.create(assignment=assignment, work=work, submitted_at=now)
    assignment.state = AssignmentState.SUBMITTED
    assignment.save(update_fields=["state"])
    record(actor, "employer_task_submitted", "employer_assignment", assignment.id, "")
    _notify_company(assignment)
    return assignment


@transaction.atomic
def review_task(
    actor: uuid.UUID, assignment_id: uuid.UUID, passed: bool, feedback: str
) -> EmployerAssignment:
    assignment = _locked_assignment(actor, assignment_id, candidate=False)
    if actor == assignment.candidate_id:
        raise NotFound()
    state = AssignmentState.PASSED if passed else AssignmentState.FAILED
    if (
        assignment.reviewer_id == actor
        and assignment.state == state
        and assignment.feedback == feedback
    ):
        return assignment
    if assignment.state != AssignmentState.SUBMITTED:
        raise JobConflict("Only submitted work can be reviewed.")
    assignment.state = state
    assignment.reviewer_id = actor
    assignment.feedback = feedback
    assignment.reviewed_at = timezone.now()
    assignment.save(update_fields=["state", "reviewer_id", "feedback", "reviewed_at"])
    record(actor, "employer_task_reviewed", "employer_assignment", assignment.id, state)
    _notify(assignment, assignment.candidate_id)
    return assignment


@transaction.atomic
def offer_skill(actor: uuid.UUID, assignment_id: uuid.UUID, skill: str) -> EmployerAssignment:
    assignment = _locked_assignment(actor, assignment_id, candidate=False)
    if actor == assignment.candidate_id:
        raise NotFound()
    if assignment.state != AssignmentState.PASSED or not hasattr(assignment, "submission"):
        raise JobConflict("The assignment has no successful review.")
    level = assignment.task.skills.get(skill)
    if level is None:
        raise ValidationError({"skill": "This skill is not part of the assignment."})
    offer, created = EmployerOffer.objects.get_or_create(
        assignment=assignment, skill_slug=skill, defaults={"level": level, "offered_by": actor}
    )
    if created:
        record(actor, "employer_evidence_offered", "employer_offer", offer.id, "")
        _notify(assignment, assignment.candidate_id)
    return assignment


@transaction.atomic
def decide_offer(
    actor: uuid.UUID, assignment_id: uuid.UUID, offer_id: uuid.UUID, accept: bool
) -> EmployerAssignment:
    from contexts.evidence.services import issue_employer_evidence

    assignment = _locked_assignment(actor, assignment_id, candidate=True)
    offer = EmployerOffer.objects.filter(id=offer_id, assignment=assignment).first()
    if offer is None:
        raise NotFound()
    decision = OfferState.ACCEPTED if accept else OfferState.DECLINED
    if offer.state == decision:
        return assignment
    if offer.state != OfferState.PENDING or assignment.state != AssignmentState.PASSED:
        raise JobConflict("This offer is not pending.")
    offer.state = decision
    offer.decided_at = timezone.now()
    offer.save(update_fields=["state", "decided_at"])
    if accept:
        issue_employer_evidence(
            offer_id=offer.id,
            candidate_id=actor,
            organization_id=assignment.task.organization_id,
            issuer=organization_name(assignment.task.organization_id),
            skill=offer.skill_slug,
            level=offer.level,
            task_title=assignment.task.title,
            issued_at=offer.decided_at,
        )
    record(actor, "employer_evidence_decided", "employer_offer", offer.id, decision)
    _notify_company(assignment)
    return assignment


@transaction.atomic
def withdraw_offer(
    actor: uuid.UUID, assignment_id: uuid.UUID, offer_id: uuid.UUID, reason: str
) -> EmployerAssignment:
    from contexts.evidence.services import revoke_employer_offer

    assignment = _locked_assignment(actor, assignment_id, candidate=False)
    if assignment.candidate_id == actor:
        raise NotFound()
    offer = EmployerOffer.objects.filter(id=offer_id, assignment=assignment).first()
    if offer is None:
        raise NotFound()
    if offer.state == OfferState.WITHDRAWN:
        return assignment
    if offer.state == OfferState.DECLINED:
        raise JobConflict("The candidate declined this offer.")
    revoke_employer_offer(actor, offer.id, assignment.task.organization_id, reason)
    offer.state = OfferState.WITHDRAWN
    offer.save(update_fields=["state"])
    record(actor, "employer_evidence_withdrawn", "employer_offer", offer.id, reason)
    _notify(assignment, assignment.candidate_id)
    return assignment


@transaction.atomic
def clear_closed_candidate_tasks(user_id: uuid.UUID) -> None:
    assignments = EmployerAssignment.objects.filter(candidate_id=user_id)
    EmployerSubmission.objects.filter(assignment__in=assignments).update(work="")
    EmployerOffer.objects.filter(assignment__in=assignments, state=OfferState.PENDING).update(
        state=OfferState.WITHDRAWN
    )
    assignments.update(state=AssignmentState.CLOSED, feedback="")
