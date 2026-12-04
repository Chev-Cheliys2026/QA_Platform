import uuid
from datetime import datetime

from django.conf import settings
from django.db.models import Sum

from contexts.labs.selectors import lab_point_source
from contexts.platform.models import LearningPoint


def total_points(user_id: uuid.UUID) -> int:
    return (
        LearningPoint.objects.filter(user_id=user_id).aggregate(total=Sum("points"))["total"] or 0
    )


def point_level(points: int) -> int:
    return sum(points >= threshold for threshold in settings.LEARNING_LEVEL_THRESHOLDS)


def next_level_at(points: int) -> int | None:
    return next(
        (threshold for threshold in settings.LEARNING_LEVEL_THRESHOLDS if threshold > points),
        None,
    )


def award_lesson_points(user_id: uuid.UUID, lesson: str, source_ref: str, at: datetime) -> None:
    LearningPoint.objects.get_or_create(
        user_id=user_id,
        event=LearningPoint.Event.LESSON,
        source_key=lesson,
        defaults={
            "source_label": lesson,
            "source_ref": source_ref,
            "points": settings.LEARNING_LESSON_POINTS,
            "earned_at": at,
        },
    )


def award_review_points(
    user_id: uuid.UUID,
    version_id: uuid.UUID,
    assessment_id: uuid.UUID,
    evidence_id: uuid.UUID | None,
    at: datetime,
) -> None:
    template_id, slug, difficulty = lab_point_source(version_id)
    awards = [(LearningPoint.Event.REPORT, assessment_id, settings.LEARNING_REPORT_POINTS)]
    if evidence_id is not None:
        awards.append(
            (LearningPoint.Event.PLATFORM_EVIDENCE, evidence_id, settings.LEARNING_EVIDENCE_POINTS)
        )
    for event, source_id, weights in awards:
        LearningPoint.objects.get_or_create(
            user_id=user_id,
            event=event,
            source_key=str(template_id),
            defaults={
                "source_label": slug,
                "source_ref": str(source_id),
                "points": weights[difficulty],
                "earned_at": at,
            },
        )


def point_history(user_id: uuid.UUID, page: int) -> dict[str, object]:
    size = 20
    start = (page - 1) * size
    entries = list(
        LearningPoint.objects.filter(user_id=user_id)
        .order_by("-earned_at", "-id")
        .values("event", "source_label", "points", "earned_at")[start : start + size + 1]
    )
    return {"entries": entries[:size], "has_next": len(entries) > size, "page": page}
