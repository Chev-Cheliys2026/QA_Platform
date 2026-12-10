import uuid
from collections.abc import Iterator
from datetime import datetime
from typing import TypedDict

from django.db.models import Count, Model, OuterRef, QuerySet, Subquery
from django.utils import timezone

from contexts.assessments.selectors import passed_review_origin
from contexts.evidence.models import Evidence, EvidenceVisibility, IssuerType
from contexts.evidence.services import integrity_valid
from contexts.labs.selectors import booking_evidence_versions, published_training_slugs
from platform_api.skill_levels import level_rank


def status(record: Evidence, *, now: datetime | None = None) -> str:
    if not integrity_valid(record):
        return "invalid"
    if hasattr(record, "revocation"):
        return "revoked"
    return (
        "expired"
        if record.valid_until <= (now if now is not None else timezone.now())
        else "active"
    )


def records(*, published_only: bool = False) -> QuerySet[Evidence]:
    visibility = EvidenceVisibility.objects.filter(evidence_id=OuterRef("pk")).order_by("-pk")
    queryset = Evidence.objects.select_related("revocation").annotate(
        is_published=Subquery(visibility.values("published")[:1])
    )
    return queryset.filter(is_published=True) if published_only else queryset


def issuer_details(record: Evidence) -> dict[str, str | None]:
    return {
        "confirmed_level": record.confirmed_level,
        "employer_task_title": record.employer_task_title or None,
        "issuer_type": record.issuer_type,
        "issuer_organization": str(record.issuer_organization)
        if record.issuer_organization
        else None,
        "issuer_organization_name": record.issuer
        if record.issuer_type == IssuerType.EMPLOYER
        else None,
    }


class RecruitingEvidence(TypedDict):
    id: uuid.UUID
    subject_id: uuid.UUID
    skill_slug: str
    confirmed_level: str
    issuer_type: str
    issuer_organization: uuid.UUID | None
    issuer_organization_name: str | None
    valid_until: datetime
    template_version_id: uuid.UUID | None
    employer_task_title: str | None
    employer_offer_id: uuid.UUID | None


def recruiting_evidence(
    subjects: QuerySet[Model, uuid.UUID], skills: list[str], *, now: datetime
) -> Iterator[RecruitingEvidence]:
    queryset = records(published_only=True).filter(
        subject_id__in=subjects,
        skill_slug__in=skills,
        revocation__isnull=True,
        valid_until__gt=now,
        issued_at__lte=now,
    )
    for evidence in queryset.order_by("subject_id", "id").iterator(chunk_size=500):
        if status(evidence, now=now) == "active":
            yield {
                "id": evidence.id,
                "subject_id": evidence.subject_id,
                "skill_slug": evidence.skill_slug,
                "confirmed_level": evidence.confirmed_level,
                "issuer_type": evidence.issuer_type,
                "issuer_organization": evidence.issuer_organization,
                "issuer_organization_name": (
                    evidence.issuer if evidence.issuer_type == IssuerType.EMPLOYER else None
                ),
                "valid_until": evidence.valid_until,
                "template_version_id": evidence.template_version_id,
                "employer_task_title": evidence.employer_task_title or None,
                "employer_offer_id": evidence.employer_offer_id,
            }


def high_volume_employers(
    subjects: QuerySet[Model, uuid.UUID],
    issuers: set[uuid.UUID],
    *,
    since: datetime,
    now: datetime,
    threshold: int,
) -> set[uuid.UUID]:
    if not issuers:
        return set()
    counts = (
        records(published_only=True)
        .filter(
            issuer_type=IssuerType.EMPLOYER,
            issuer_organization__in=issuers,
            subject_id__in=subjects,
            issued_at__gte=since,
            issued_at__lte=now,
        )
        .order_by()
        .values("issuer_organization")
        .annotate(issued_count=Count("id"))
        .filter(issued_count__gt=threshold)
        .values_list("issuer_organization", flat=True)
    )
    return {issuer for issuer in counts if issuer is not None}


def active_platform_levels(subject_id: uuid.UUID, skills: set[str]) -> dict[str, str]:
    levels: dict[str, str] = {}
    proofs = Evidence.objects.filter(
        subject_id=subject_id,
        issuer_type=IssuerType.PLATFORM,
        skill_slug__in=skills,
        valid_until__gt=timezone.now(),
        revocation__isnull=True,
    ).select_related("revocation")
    for proof in proofs.iterator():
        if status(proof) == "active" and level_rank(proof.confirmed_level) > level_rank(
            levels.get(proof.skill_slug)
        ):
            levels[proof.skill_slug] = proof.confirmed_level
    return levels


def passport_evidence(
    subject_id: uuid.UUID, *, owner: bool, include_booking_source: bool = False
) -> list[dict[str, object]]:
    include_source = owner and include_booking_source
    evidence = list(
        records(published_only=not owner).filter(subject_id=subject_id).order_by("-issued_at")
    )
    booking_versions = (
        booking_evidence_versions(
            {
                item.template_version_id
                for item in evidence
                if item.issuer_type == IssuerType.PLATFORM and item.template_version_id is not None
            }
        )
        if include_source
        else {}
    )
    result: list[dict[str, object]] = []
    for record in evidence:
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
                **(
                    {"source_available": record.template_version_id in booking_versions}
                    if include_source
                    else {}
                ),
            }
        )
    return result


def private_booking_evidence_source(
    *, owner_id: uuid.UUID, evidence_id: uuid.UUID
) -> dict[str, object] | None:
    record = (
        records()
        .filter(pk=evidence_id, subject_id=owner_id, issuer_type=IssuerType.PLATFORM)
        .first()
    )
    if (
        record is None
        or record.template_version_id is None
        or record.assessment_id is None
        or not integrity_valid(record)
    ):
        return None
    version_id = record.template_version_id
    version = booking_evidence_versions({version_id}).get(version_id)
    if version is None:
        return None
    review = passed_review_origin(
        assessment_id=record.assessment_id,
        candidate_id=owner_id,
        template_version_id=version_id,
    )
    if review is None:
        return None
    report_version, reviewed_at, rubric_version = review
    if rubric_version != record.rubric_version:
        return None
    return {
        "mission": "booking-lab",
        "template_version": version,
        "report_version": report_version,
        "reviewed_at": reviewed_at,
        "rubric_version": rubric_version,
    }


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


def application_evidence_context(evidence_ids: set[str]) -> dict[str, dict[str, object]]:
    if not evidence_ids:
        return {}
    evidence = list(records().filter(pk__in=evidence_ids))
    labs = published_training_slugs(
        {record.template_version_id for record in evidence if record.template_version_id}
    )
    return {
        str(record.id): {
            "training_lab": labs.get(record.template_version_id)
            if record.template_version_id
            else None,
            "verification_published": bool(getattr(record, "is_published", False)),
        }
        for record in evidence
    }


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
                "employer_offer_id",
                "employer_task_title",
                "revocation__created_at",
            )
        ),
        "evidence_visibility": list(
            EvidenceVisibility.objects.filter(evidence__subject_id=user_id)
            .order_by("pk")
            .values("evidence_id", "published", "created_at")
        ),
    }
