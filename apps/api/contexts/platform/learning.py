import uuid
from typing import TypedDict

from django.db import transaction
from rest_framework.exceptions import PermissionDenied

from contexts.assessments.selectors import submitted_lab_versions
from contexts.identity.selectors import lock_active_user
from contexts.labs.selectors import count_lab_templates
from contexts.platform.models import LearningPoint, LessonCompletion, TrainerAttempt
from contexts.platform.points import award_lesson_points, next_level_at, point_level, total_points


class LearningProgress(TypedDict):
    lessons: list[str]
    labs: int
    level: int
    points: int
    next_level_at: int | None
    achievements: list[str]


def progress_for(user_id: uuid.UUID) -> LearningProgress:
    lessons = sorted(
        LessonCompletion.objects.filter(user_id=user_id).values_list("lesson", flat=True)
    )
    labs = count_lab_templates(submitted_lab_versions(user_id))
    achievements = []
    if set(LessonCompletion.Lesson.values).issubset(lessons):
        achievements.append("foundations")
    if labs:
        achievements.append("first-report")
    if labs >= 2:
        achievements.append("two-labs")
    if LearningPoint.objects.filter(user_id=user_id, event=LearningPoint.Event.REPORT).exists():
        achievements.append("first-accepted-report")
    points = total_points(user_id)
    return {
        "lessons": lessons,
        "labs": labs,
        "level": point_level(points),
        "points": points,
        "next_level_at": next_level_at(points),
        "achievements": achievements,
    }


@transaction.atomic
def complete_lesson(user_id: uuid.UUID, lesson: str) -> None:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    completion, _ = LessonCompletion.objects.get_or_create(user_id=user_id, lesson=lesson)
    award_lesson_points(user_id, lesson, str(completion.pk), completion.completed_at)


def clear_learning_progress(user_id: uuid.UUID) -> None:
    LessonCompletion.objects.filter(user_id=user_id).delete()
    LearningPoint.objects.filter(user_id=user_id).delete()
    TrainerAttempt.objects.filter(user_id=user_id).delete()


def export_learning_progress(user_id: uuid.UUID) -> dict[str, object]:
    return {
        "learning_points": list(
            LearningPoint.objects.filter(user_id=user_id)
            .order_by("earned_at", "pk")
            .values("event", "source_key", "source_ref", "source_label", "points", "earned_at")
        ),
        "trainer_attempts": list(
            TrainerAttempt.objects.filter(user_id=user_id)
            .order_by("created_at", "pk")
            .values(
                "id",
                "scenario",
                "version",
                "variant",
                "choice",
                "accepted",
                "created_at",
                "answered_at",
            )
        ),
        "lesson_completions": list(
            LessonCompletion.objects.filter(user_id=user_id)
            .order_by("lesson")
            .values("lesson", "completed_at")
        ),
    }
