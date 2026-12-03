import uuid

from django.db.models import Q, QuerySet
from django.utils import timezone

from contexts.jobs.models import EmployerAssignment, Job
from contexts.orgs.selectors import owned_organization_ids, verified_organizations


def owner_jobs(actor: uuid.UUID) -> QuerySet[Job]:
    return Job.objects.filter(organization_id__in=owned_organization_ids(actor)).order_by("-id")


def moderation_queue() -> QuerySet[Job]:
    return Job.objects.filter(state=Job.State.PENDING).order_by("id")


def public_jobs() -> QuerySet[Job]:
    return (
        Job.objects.filter(state=Job.State.PUBLISHED, organization_id__in=verified_organizations())
        .filter(Q(closes_at__isnull=True) | Q(closes_at__gt=timezone.now()))
        .order_by("-id")
    )


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.jobs.models import Application, ApplicationEvent, ContactRequest

    return {
        "employer_assignments": list(
            EmployerAssignment.objects.filter(candidate_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "task__title",
                "task__organization_id",
                "state",
                "created_at",
                "submission__work",
                "submission__submitted_at",
                "feedback",
                "reviewed_at",
            )
        ),
        "applications": list(
            Application.objects.filter(candidate_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "job_id",
                "status",
                "version",
                "job_revision",
                "job_title",
                "cover_letter",
                "sharing_consent_at",
                "created_at",
            )
        ),
        "application_events": list(
            ApplicationEvent.objects.filter(application__candidate_id=user_id)
            .order_by("pk")
            .values("application_id", "version", "status", "created_at")
        ),
        "contact_requests": list(
            ContactRequest.objects.filter(application__candidate_id=user_id)
            .order_by("pk")
            .values("application_id", "decision", "created_at", "decided_at")
        ),
    }
