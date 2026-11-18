import uuid

from django.db.models import QuerySet

from contexts.labs.models import LabSession, LabTemplate


def published_templates() -> QuerySet[LabTemplate]:
    return LabTemplate.objects.filter(is_training=True, versions__is_published=True).distinct()


def session_for_user(session_id: uuid.UUID, user_id: uuid.UUID) -> LabSession:
    return LabSession.objects.select_related("template_version__template").get(
        id=session_id, user_id=user_id
    )


def selected_behavior_keys(session_id: uuid.UUID) -> list[str]:
    return list(
        LabSession.objects.get(id=session_id)
        .defects.select_related("defect")
        .order_by("position")
        .values_list("defect__behavior_key", flat=True)
    )
