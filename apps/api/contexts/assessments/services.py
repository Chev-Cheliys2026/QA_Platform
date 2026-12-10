import hashlib
import json
import uuid
from datetime import datetime, timedelta

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from contexts.assessments.errors import AssessmentError
from contexts.assessments.models import (
    Appeal,
    Assessment,
    AssessmentScore,
    ReproductionCheck,
    ReviewAssignment,
    RubricVersion,
    Submission,
    SubmissionRequest,
    SubmissionVersion,
)
from contexts.assessments.policies import may_review, owns_submission
from contexts.assessments.rubric import advisory, needs_second_review, score_band
from contexts.assessments.selectors import supports_guided_revision
from contexts.assessments.similarity import save_review_similarity
from contexts.audit.services import record
from contexts.identity.selectors import is_active_staff, is_verified_user, lock_active_user
from contexts.labs.selectors import report_session, supports_report
from contexts.notifications.services import enqueue_event, enqueue_notice


def owned_submission(actor: uuid.UUID, report_id: uuid.UUID, *, lock: bool = False) -> Submission:
    reports = Submission.objects.select_for_update() if lock else Submission.objects.all()
    report = reports.filter(id=report_id, owner_id=actor).first()
    if report is None or not owns_submission(report, actor):
        raise AssessmentError("not_found", 404)
    return report


def require_staff(actor: uuid.UUID) -> None:
    if not is_active_staff(actor):
        raise AssessmentError("forbidden", 403)


@transaction.atomic
def create_submission(
    actor: uuid.UUID, session_id: uuid.UUID, key: uuid.UUID, payload: dict[str, object]
) -> tuple[Submission, SubmissionVersion]:
    if not lock_active_user(actor):
        raise AssessmentError("forbidden", 403)
    try:
        session = report_session(session_id, actor)
    except ObjectDoesNotExist as exc:
        raise AssessmentError("not_found", 404) from exc
    if session.template_version.template.slug not in {
        "shop-lab",
        "booking-lab",
        "orders-lab",
        "booking-refunds-lab",
    }:
        raise AssessmentError()
    now = timezone.now()
    digest = hashlib.sha256(
        json.dumps([str(session_id), payload], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    previous = SubmissionRequest.objects.filter(owner_id=actor, key=key).first()
    if previous and previous.expires_at > now:
        if previous.digest != digest:
            raise AssessmentError("idempotency_mismatch", 422)
        return previous.submission, previous.submission.versions.get(number=1)
    if previous:
        previous.delete()
    rubric = RubricVersion.objects.filter(is_published=True).first()
    if rubric is None:
        raise AssessmentError("rubric_unavailable", 409)
    report = Submission.objects.create(
        owner_id=actor,
        session_id=session_id,
        build=f"{session.template_version.build}-{session.seed}",
        template_version_id=session.template_version_id,
        rubric=rubric,
    )
    version = SubmissionVersion.objects.create(submission=report, number=1, payload=payload)
    SubmissionRequest.objects.create(
        owner_id=actor,
        key=key,
        digest=digest,
        submission=report,
        expires_at=now + timedelta(hours=24),
    )
    return report, version


def current_version(report: Submission) -> SubmissionVersion:
    return report.versions.latest("number")


def current_assessment(report: Submission) -> Assessment | None:
    return (
        Assessment.objects.filter(version__submission=report)
        .select_related("score", "version")
        .order_by("-finalized_at", "-pk")
        .first()
    )


@transaction.atomic
def edit_submission(
    actor: uuid.UUID, report_id: uuid.UUID, payload: dict[str, object], expected_version: int
) -> Submission:
    report = owned_submission(actor, report_id, lock=True)
    if report.state not in ("draft", "needs_revision"):
        raise AssessmentError()
    previous = current_version(report)
    if previous.number != expected_version:
        raise AssessmentError("conflict", 409)
    merged = {**previous.payload, **payload}
    if merged["expected"] == merged["actual"]:
        raise AssessmentError("validation_failed", 422)
    SubmissionVersion.objects.create(submission=report, number=previous.number + 1, payload=merged)
    return report


def set_state(report: Submission, state: str) -> None:
    report.state = state
    report.save(update_fields=["state"])


def attempt_limits(actor: uuid.UUID, *, now: datetime | None = None) -> tuple[int, datetime | None]:
    attempts = ReproductionCheck.objects.filter(version__submission__owner_id=actor)
    last = attempts.order_by("-created_at").first()
    available_at = last.created_at + timedelta(hours=24) if last else None
    if available_at is not None and available_at <= (now or timezone.now()):
        available_at = None
    return max(0, 3 - attempts.count()), available_at


@transaction.atomic
def submit_report(actor: uuid.UUID, report_id: uuid.UUID, expected_version: int) -> Submission:
    if not lock_active_user(actor):
        raise AssessmentError("forbidden", 403)
    report = owned_submission(actor, report_id, lock=True)
    version = current_version(report)
    if version.number != expected_version:
        raise AssessmentError("conflict", 409)
    if ReproductionCheck.objects.filter(version=version).exists():
        return report
    if report.state not in ("draft", "needs_revision"):
        raise AssessmentError()
    remaining, next_attempt = attempt_limits(actor)
    if remaining == 0 or next_attempt is not None:
        raise AssessmentError("quota_exceeded", 403)
    session = report_session(report.session_id, actor)
    payload = version.payload
    if payload["build"] != report.build:
        raise AssessmentError("validation_failed", 422)
    supported = supports_report(
        session, area=payload["area"], requirement=payload["requirement"], build=payload["build"]
    )
    ReproductionCheck.objects.create(version=version, supported=supported)
    suggested = {
        key: min(value, report.rubric.weights[key])
        for key, value in advisory(payload, supported).items()
    }
    AssessmentScore.objects.create(
        version=version, criteria=suggested, total=sum(suggested.values())
    )
    report.submitted_at = timezone.now()
    report.state = "submitted"
    report.save(update_fields=["submitted_at", "state"])
    enqueue_event(
        kind="submission.submitted", aggregate_type="assessments.submission", aggregate_id=report.id
    )
    return report


@transaction.atomic
def assign_review(
    actor: uuid.UUID, report_id: uuid.UUID, reviewer_id: uuid.UUID
) -> ReviewAssignment:
    require_staff(actor)
    report = Submission.objects.select_for_update().filter(pk=report_id).first()
    if report is None:
        raise AssessmentError("not_found", 404)
    stages = {"submitted": "first", "second_review": "second", "appealed": "appeal"}
    stage = stages.get(report.state)
    if stage is None or reviewer_id == report.owner_id or not is_verified_user(reviewer_id):
        raise AssessmentError()
    version = current_version(report)
    if ReviewAssignment.objects.filter(version=version, reviewer_id=reviewer_id).exists():
        raise AssessmentError()
    if ReviewAssignment.objects.filter(version=version, stage=stage).exists():
        raise AssessmentError("conflict", 409)
    save_review_similarity(report, version)
    assignment = ReviewAssignment.objects.create(
        version=version, reviewer_id=reviewer_id, stage=stage, assigned_by=actor
    )
    if stage == "first":
        set_state(report, "in_review")
    record(actor, "review_assigned", "submission", report_id, stage)
    return assignment


def assignment_for(actor: uuid.UUID, assignment_id: uuid.UUID) -> ReviewAssignment:
    assignment = (
        ReviewAssignment.objects.select_related("version__submission")
        .filter(id=assignment_id, reviewer_id=actor)
        .first()
    )
    if assignment is None or not may_review(assignment, actor):
        raise AssessmentError("not_found", 404)
    return assignment


def require_current_assignment(assignment: ReviewAssignment, report: Submission) -> None:
    states = {"first": "in_review", "second": "second_review", "appeal": "appealed"}
    if (
        report.state != states[assignment.stage]
        or current_version(report).pk != assignment.version_id
    ):
        raise AssessmentError()


@transaction.atomic
def score_review(
    actor: uuid.UUID, assignment_id: uuid.UUID, criteria: dict[str, int], notes: str
) -> AssessmentScore:
    assignment = assignment_for(actor, assignment_id)
    report = Submission.objects.select_for_update().get(pk=assignment.version.submission_id)
    require_current_assignment(assignment, report)
    weights = report.rubric.weights
    if set(criteria) != set(weights) or any(
        type(value) is not int or not 0 <= value <= weights[key] for key, value in criteria.items()
    ):
        raise AssessmentError("validation_failed", 422)
    score, created = AssessmentScore.objects.get_or_create(
        assignment=assignment,
        defaults={
            "version": assignment.version,
            "criteria": criteria,
            "total": sum(criteria.values()),
            "notes": notes,
        },
    )
    if not created and (score.criteria != criteria or score.notes != notes):
        raise AssessmentError("conflict", 409)
    return score


@transaction.atomic
def finalize_review(
    actor: uuid.UUID,
    assignment_id: uuid.UUID,
    confirmed: bool,
    return_for_revision: bool,
    revision_criterion: str | None = None,
) -> Submission:
    from contexts.evidence.services import apply_final_assessment
    from contexts.platform.points import award_review_points

    assignment = assignment_for(actor, assignment_id)
    # Keep the same user-before-report lock order as submission and account closure.
    active_candidate = lock_active_user(assignment.version.submission.owner_id)
    report = Submission.objects.select_for_update().get(pk=assignment.version.submission_id)
    require_current_assignment(assignment, report)
    if revision_criterion is not None and (
        not return_for_revision
        or not supports_guided_revision(report.build)
        or revision_criterion not in report.rubric.weights
    ):
        raise AssessmentError("validation_failed", 422)
    score = AssessmentScore.objects.filter(assignment=assignment).first()
    if score is None:
        raise AssessmentError()
    auto = AssessmentScore.objects.get(version=assignment.version, assignment=None)
    if assignment.stage == "first" and needs_second_review(score.total, auto.total):
        set_state(report, "second_review")
        return report
    supported = ReproductionCheck.objects.get(version=assignment.version).supported
    gate = confirmed and supported
    band = "needs_revision" if return_for_revision else score_band(score.total)
    if band in ("pass", "excellent") and not gate:
        raise AssessmentError("gate_not_reproduced", 422)
    prior = (
        Appeal.objects.get(submission=report).assessment if assignment.stage == "appeal" else None
    )
    assessment = Assessment.objects.create(
        version=assignment.version,
        score=score,
        supersedes=prior,
        verdict="pass" if band == "excellent" else band,
        revision_criterion=revision_criterion or "",
        gate_reproduced=gate,
    )
    set_state(report, "needs_revision" if band == "needs_revision" else "finalized")
    evidence_id = apply_final_assessment(
        assessment_id=assessment.id,
        subject_id=report.owner_id,
        template_version_id=report.template_version_id,
        rubric_version=report.rubric_id,
        score=score.total,
        passed=assessment.verdict == "pass",
        reproduced=gate,
        superseded_id=prior.id if prior else None,
        reviewer_id=actor,
    )
    if active_candidate and assessment.verdict == "pass":
        award_review_points(
            report.owner_id,
            report.template_version_id,
            assessment.id,
            evidence_id,
            assessment.finalized_at,
        )
    enqueue_notice(
        kind="assessment.finalized",
        aggregate_type="assessments.assessment",
        aggregate_id=assessment.id,
        recipient_id=report.owner_id,
    )
    return report


@transaction.atomic
def appeal_report(actor: uuid.UUID, report_id: uuid.UUID, reason: str) -> Submission:
    report = owned_submission(actor, report_id, lock=True)
    assessment = current_assessment(report)
    if (
        report.state not in ("needs_revision", "finalized")
        or assessment is None
        or assessment.version_id != current_version(report).pk
        or Appeal.objects.filter(submission=report).exists()
    ):
        raise AssessmentError()
    Appeal.objects.create(submission=report, assessment=assessment, reason=reason)
    set_state(report, "appealed")
    return report
