import uuid

from django.db.models import OuterRef, Q, QuerySet, Subquery

from contexts.assessments.models import ReviewAssignment, Submission, SubmissionVersion


def owner_reports(actor: uuid.UUID, session_id: uuid.UUID) -> QuerySet[Submission]:
    return Submission.objects.filter(owner_id=actor, session_id=session_id).order_by("-created_at")[
        :50
    ]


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
            "version__submission__rubric", "version__reproductioncheck", "assessmentscore"
        )
        .order_by("created_at")
    )


def staff_queue() -> QuerySet[Submission]:
    return Submission.objects.filter(state__in=["submitted", "second_review", "appealed"]).order_by(
        "submitted_at"
    )
