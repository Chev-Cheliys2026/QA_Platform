import uuid

from django.db.models import Q, QuerySet
from django.utils import timezone

from contexts.jobs.models import Job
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
