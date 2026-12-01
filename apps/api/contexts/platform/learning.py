import uuid
from typing import TypedDict

from django.db import transaction
from rest_framework.exceptions import PermissionDenied

from contexts.assessments.selectors import submitted_lab_versions
from contexts.identity.selectors import lock_active_user
from contexts.labs.selectors import count_lab_templates
from contexts.platform.models import LessonCompletion


class LearningProgress(TypedDict):
    lessons: list[str]
    labs: int
    level: int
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
    return {
        "lessons": lessons,
        "labs": labs,
        "level": 1 + int(bool(achievements)) + int(len(achievements) >= 2),
        "achievements": achievements,
    }


@transaction.atomic
def complete_lesson(user_id: uuid.UUID, lesson: str) -> None:
    if not lock_active_user(user_id):
        raise PermissionDenied()
    LessonCompletion.objects.get_or_create(user_id=user_id, lesson=lesson)


def clear_learning_progress(user_id: uuid.UUID) -> None:
    LessonCompletion.objects.filter(user_id=user_id).delete()


def export_learning_progress(user_id: uuid.UUID) -> dict[str, object]:
    return {
        "lesson_completions": list(
            LessonCompletion.objects.filter(user_id=user_id)
            .order_by("lesson")
            .values("lesson", "completed_at")
        )
    }
