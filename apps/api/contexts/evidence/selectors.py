import uuid

from django.db.models import OuterRef, QuerySet, Subquery
from django.utils import timezone

from contexts.evidence.models import Evidence, EvidenceVisibility
from contexts.evidence.services import integrity_valid


def status(record: Evidence) -> str:
    if not integrity_valid(record):
        return "invalid"
    if hasattr(record, "revocation"):
        return "revoked"
    return "expired" if record.valid_until <= timezone.now() else "active"


def records(*, published_only: bool = False) -> QuerySet[Evidence]:
    visibility = EvidenceVisibility.objects.filter(evidence_id=OuterRef("pk")).order_by("-pk")
    queryset = Evidence.objects.select_related("revocation").annotate(
        is_published=Subquery(visibility.values("published")[:1])
    )
    return queryset.filter(is_published=True) if published_only else queryset


def passport_evidence(subject_id: uuid.UUID, *, owner: bool) -> list[dict[str, object]]:
    queryset = (
        records(published_only=not owner).filter(subject_id=subject_id).order_by("-issued_at")
    )
    result: list[dict[str, object]] = []
    for record in queryset:
        state = status(record)
        if not owner and state != "active":
            continue
        result.append(
            {
                "id": record.id,
                "skill_slug": record.skill_slug,
                "issuer": record.issuer,
                "issued_at": record.issued_at,
                "valid_until": record.valid_until,
                "status": state,
                "published": bool(getattr(record, "is_published", False)),
                "integrity_hash": record.integrity_hash,
                "rubric_version": record.rubric_version,
            }
        )
    return result


def application_evidence_snapshot(subject_id: uuid.UUID) -> list[dict[str, str]]:
    return [
        {
            "id": str(record.id),
            "skill_slug": record.skill_slug,
            "issuer": record.issuer,
            "issued_at": record.issued_at.isoformat(),
            "valid_until": record.valid_until.isoformat(),
        }
        for record in records().filter(subject_id=subject_id).order_by("id")
        if status(record) == "active"
    ]
