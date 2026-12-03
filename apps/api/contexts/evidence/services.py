import calendar
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from contexts.audit.services import record
from contexts.evidence.models import Evidence, EvidenceRevocation, EvidenceVisibility
from contexts.evidence.policies import owns_evidence
from contexts.identity.selectors import is_active_staff, lock_active_user
from contexts.labs.selectors import lab_skill_and_difficulty
from contexts.notifications.services import enqueue_event
from platform_api.skill_levels import SkillLevel, level_rank


def integrity_hash(evidence: Evidence) -> str:
    payload = {
        "version": 2,
        "id": str(evidence.id),
        "assessment": str(evidence.assessment_id),
        "subject": str(evidence.subject_id),
        "skill": evidence.skill_slug,
        "template_version": str(evidence.template_version_id),
        "rubric_version": evidence.rubric_version,
        "issuer": evidence.issuer,
        "confirmed_level": evidence.confirmed_level,
        "issuer_type": evidence.issuer_type,
        "issuer_organization": str(evidence.issuer_organization)
        if evidence.issuer_organization
        else None,
        "score": evidence.score,
        "issued_at": evidence.issued_at.astimezone(UTC).isoformat(),
        "valid_until": evidence.valid_until.astimezone(UTC).isoformat(),
        "source": evidence.source,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def confirmed_level_for(difficulty: str, score: int) -> SkillLevel | None:
    return next(
        (
            level
            for level in reversed(list(SkillLevel))
            if level_rank(level) <= level_rank(difficulty)
            and score >= settings.EVIDENCE_LEVEL_THRESHOLDS[level]
        ),
        None,
    )


def integrity_valid(evidence: Evidence) -> bool:
    return hmac.compare_digest(evidence.integrity_hash, integrity_hash(evidence))


def valid_until(issued: datetime) -> datetime:
    year = issued.year + 1
    day = min(issued.day, calendar.monthrange(year, issued.month)[1])
    return issued.replace(year=year, day=day)


def _revoke(evidence: Evidence, actor: uuid.UUID, reason: str) -> None:
    _, created = EvidenceRevocation.objects.get_or_create(
        evidence=evidence, defaults={"actor_id": actor, "reason": reason}
    )
    if created:
        enqueue_event(
            kind="evidence.revoked", aggregate_type="evidence.evidence", aggregate_id=evidence.id
        )


@transaction.atomic
def apply_final_assessment(
    *,
    assessment_id: uuid.UUID,
    subject_id: uuid.UUID,
    template_version_id: uuid.UUID,
    rubric_version: str,
    score: int,
    passed: bool,
    reproduced: bool,
    superseded_id: uuid.UUID | None,
    reviewer_id: uuid.UUID,
) -> uuid.UUID | None:
    # The database also verifies the assessment and its subject at insertion.
    if superseded_id:
        previous = Evidence.objects.select_for_update().filter(assessment_id=superseded_id).first()
        if previous:
            _revoke(previous, reviewer_id, "assessment_superseded")
    if (
        not passed
        or not reproduced
        or Evidence.objects.filter(assessment_id=assessment_id).exists()
    ):
        return None
    skill_slug, difficulty = lab_skill_and_difficulty(template_version_id)
    level = confirmed_level_for(difficulty, score)
    if level is None:
        return None
    now = timezone.now()
    evidence = Evidence(
        assessment_id=assessment_id,
        subject_id=subject_id,
        template_version_id=template_version_id,
        rubric_version=rubric_version,
        issuer="QA Uz",
        skill_slug=skill_slug,
        confirmed_level=level,
        score=score,
        issued_at=now,
        valid_until=valid_until(now),
        source="independent_review",
    )
    evidence.integrity_hash = integrity_hash(evidence)
    evidence.save(force_insert=True)
    enqueue_event(
        kind="evidence.issued", aggregate_type="evidence.evidence", aggregate_id=evidence.id
    )
    record(reviewer_id, "evidence_issued", "evidence", evidence.id, "")
    return evidence.id


@transaction.atomic
def revoke(actor: uuid.UUID, evidence_id: uuid.UUID, reason: str) -> None:
    if not is_active_staff(actor):
        raise PermissionError
    evidence = Evidence.objects.select_for_update().get(pk=evidence_id)
    if not hasattr(evidence, "revocation"):
        _revoke(evidence, actor, reason)
        record(actor, "evidence_revoked", "evidence", evidence_id, reason)


@transaction.atomic
def set_visibility(actor: uuid.UUID, evidence_id: uuid.UUID, published: bool) -> None:
    if not lock_active_user(actor):
        raise Evidence.DoesNotExist
    evidence = Evidence.objects.select_for_update().get(pk=evidence_id, subject_id=actor)
    if not owns_evidence(evidence, actor):
        raise Evidence.DoesNotExist
    latest = evidence.visibility_events.order_by("-pk").first()
    if (latest.published if latest else False) != published:
        EvidenceVisibility.objects.create(evidence=evidence, published=published)


@transaction.atomic
def unpublish_closed_account_evidence(user_id: uuid.UUID) -> None:
    for evidence in Evidence.objects.select_for_update().filter(subject_id=user_id).order_by("pk"):
        latest = evidence.visibility_events.order_by("-pk").first()
        if latest and latest.published:
            EvidenceVisibility.objects.create(evidence=evidence, published=False)
