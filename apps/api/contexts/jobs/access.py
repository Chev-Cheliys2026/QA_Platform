import uuid

from django.db import transaction
from django.db.models import Case, CharField, OuterRef, Q, QuerySet, Subquery, Value, When
from rest_framework.exceptions import NotFound

from contexts.identity.selectors import is_verified_user
from contexts.jobs.models import Application, Job, JobAccess
from contexts.orgs.selectors import (
    active_job_team_ids,
    member_organization_ids,
    owned_organization_ids,
    verified_organizations,
)

OWNER = "owner"
MANAGE_ROLES = (OWNER, JobAccess.Role.RECRUITER)


def candidate_matching_jobs(actor: uuid.UUID) -> QuerySet[Job]:
    return (
        Job.objects.filter(organization_id__in=verified_organizations())
        .filter(
            Q(organization_id__in=owned_organization_ids(actor))
            | Q(
                organization_id__in=member_organization_ids(actor),
                access_assignments__user_id=actor,
                access_assignments__role=JobAccess.Role.RECRUITER,
            )
        )
        .distinct()
    )


def company_applications(actor: uuid.UUID, *, manage: bool = False) -> QuerySet[Application]:
    owned = owned_organization_ids(actor)
    assignment = JobAccess.objects.filter(job_id=OuterRef("job_id"), user_id=actor)
    scope = Application.objects.filter(
        job__organization_id__in=verified_organizations(),
    ).annotate(
        company_role=Case(
            When(job__organization_id__in=owned, then=Value(OWNER)),
            When(
                job__organization_id__in=member_organization_ids(actor),
                then=Subquery(assignment.values("role")[:1]),
            ),
            output_field=CharField(),
        )
    )
    if manage:
        return scope.filter(company_role__in=MANAGE_ROLES)
    return scope.filter(company_role__isnull=False)


@transaction.atomic
def set_job_access(
    actor: uuid.UUID, job_id: uuid.UUID, user_id: uuid.UUID, role: str | None
) -> None:
    job = (
        Job.objects.select_for_update()
        .filter(pk=job_id, organization_id__in=owned_organization_ids(actor))
        .first()
    )
    if job is None:
        raise NotFound()
    if role is None:
        JobAccess.objects.filter(job=job, user_id=user_id).delete()
        return
    if not active_job_team_ids(job.organization_id).filter(
        user_id=user_id
    ).exists() or not is_verified_user(user_id):
        raise NotFound()
    JobAccess.objects.update_or_create(job=job, user_id=user_id, defaults={"role": role})


def lock_application_management(actor: uuid.UUID, application: Application) -> None:
    Job.objects.select_for_update().get(pk=application.job_id)
    if not company_applications(actor, manage=True).filter(pk=application.pk).exists():
        raise NotFound()
