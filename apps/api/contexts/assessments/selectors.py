import uuid
from datetime import datetime

from django.db.models import Case, Exists, F, OuterRef, Q, QuerySet, Subquery, Value, When

from contexts.assessments.models import Assessment, ReviewAssignment, Submission, SubmissionVersion


def owner_reports(actor: uuid.UUID, session_id: uuid.UUID) -> QuerySet[Submission]:
    return Submission.objects.filter(owner_id=actor, session_id=session_id).order_by("-created_at")[
        :50
    ]


def supports_guided_revision(build: str) -> bool:
    return build.startswith(("booking-lab@", "orders-lab@"))


def report_version_history(report: Submission) -> QuerySet[SubmissionVersion]:
    latest_result = Assessment.objects.filter(version_id=OuterRef("pk")).order_by(
        "-finalized_at", "-pk"
    )
    return report.versions.annotate(
        submitted_at=F("reproductioncheck__created_at"),
        verdict=Subquery(latest_result.values("verdict")[:1]),
        reviewed_at=Subquery(latest_result.values("finalized_at")[:1]),
        notes=Subquery(latest_result.values("score__notes")[:1]),
    ).order_by("-number")


def reviewer_queue(actor: uuid.UUID) -> QuerySet[ReviewAssignment]:
    latest = SubmissionVersion.objects.filter(
        submission_id=OuterRef("version__submission_id")
    ).order_by("-number")
    return (
        ReviewAssignment.objects.filter(reviewer_id=actor)
        .exclude(version__submission__owner_id=actor)
        .filter(version_id=Subquery(latest.values("id")[:1]))
        .filter(
            Q(stage="first", version__submission__state="in_review")
            | Q(stage="second", version__submission__state="second_review")
            | Q(stage="appeal", version__submission__state="appealed")
        )
        .select_related(
            "version__submission__rubric",
            "version__reproductioncheck",
            "version__similarity__matched_version",
            "assessmentscore",
        )
        .order_by("created_at")
    )


def staff_queue() -> QuerySet[Submission]:
    latest = SubmissionVersion.objects.filter(submission_id=OuterRef("pk")).order_by("-number")
    assigned = ReviewAssignment.objects.filter(
        version_id=OuterRef("latest_version"), stage=OuterRef("needed_stage")
    )
    return (
        Submission.objects.filter(state__in=["submitted", "second_review", "appealed"])
        .annotate(
            latest_version=Subquery(latest.values("id")[:1]),
            needed_stage=Case(
                When(state="submitted", then=Value("first")),
                When(state="second_review", then=Value("second")),
                When(state="appealed", then=Value("appeal")),
            ),
        )
        .filter(~Exists(assigned))
        .order_by("submitted_at")
    )


def passed_review_origin(
    *, assessment_id: uuid.UUID, candidate_id: uuid.UUID, template_version_id: uuid.UUID
) -> tuple[int, datetime, str] | None:
    return (
        Assessment.objects.filter(
            pk=assessment_id,
            verdict="pass",
            gate_reproduced=True,
            version__submission__owner_id=candidate_id,
            version__submission__template_version_id=template_version_id,
        )
        .values_list("version__number", "finalized_at", "version__submission__rubric_id")
        .first()
    )


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.assessments.models import Appeal, Assessment, Submission, SubmissionVersion

    report_keys = (
        "title",
        "severity",
        "preconditions",
        "environment",
        "build",
        "steps",
        "expected",
        "actual",
        "evidence_refs",
        "impact",
        "reproducibility",
        "area",
        "requirement",
    )
    versions = (
        SubmissionVersion.objects.filter(submission__owner_id=user_id)
        .order_by("submission_id", "number")
        .values("submission_id", "number", "created_at", "payload")
    )
    return {
        "submissions": list(
            Submission.objects.filter(owner_id=user_id)
            .order_by("pk")
            .values("id", "session_id", "build", "rubric_id", "state", "submitted_at", "created_at")
        ),
        "results": list(
            Assessment.objects.filter(version__submission__owner_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "version__submission_id",
                "version__number",
                "verdict",
                "score__total",
                "score__criteria",
                "revision_criterion",
                "gate_reproduced",
                "finalized_at",
                "supersedes_id",
            )
        ),
        "appeals": list(
            Appeal.objects.filter(submission__owner_id=user_id)
            .order_by("pk")
            .values("submission_id", "assessment_id", "reason", "created_at")
        ),
        "submission_versions": [
            {
                "submission_id": version["submission_id"],
                "number": version["number"],
                "created_at": version["created_at"],
                "report": {
                    key: version["payload"][key] for key in report_keys if key in version["payload"]
                },
            }
            for version in versions
        ],
    }


def submitted_lab_versions(user_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        Submission.objects.filter(owner_id=user_id, submitted_at__isnull=False)
        .order_by()
        .values_list("template_version_id", flat=True)
        .distinct()
    )
