import uuid

from django.db.models import OuterRef, QuerySet, Subquery
from django.utils import timezone

from contexts.evidence.models import Evidence, EvidenceVisibility, IssuerType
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


def issuer_details(record: Evidence) -> dict[str, str | None]:
    return {
        "confirmed_level": record.confirmed_level,
        "issuer_type": record.issuer_type,
        "issuer_organization": str(record.issuer_organization)
        if record.issuer_organization
        else None,
        "issuer_organization_name": record.issuer
        if record.issuer_type == IssuerType.EMPLOYER
        else None,
    }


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
                **issuer_details(record),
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
            "confirmed_level": record.confirmed_level,
            "issuer_type": record.issuer_type,
            "issued_at": record.issued_at.isoformat(),
            "valid_until": record.valid_until.isoformat(),
        }
        for record in records().filter(subject_id=subject_id).order_by("id")
        if status(record) == "active"
    ]


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.evidence.models import Evidence, EvidenceVisibility

    return {
        "evidence": list(
            Evidence.objects.filter(subject_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "assessment_id",
                "skill_slug",
                "rubric_version",
                "score",
                "issued_at",
                "valid_until",
                "source",
                "confirmed_level",
                "issuer_type",
                "issuer_organization",
                "revocation__created_at",
            )
        ),
        "evidence_visibility": list(
            EvidenceVisibility.objects.filter(evidence__subject_id=user_id)
            .order_by("pk")
            .values("evidence_id", "published", "created_at")
        ),
    }
