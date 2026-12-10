import uuid
from datetime import datetime
from typing import cast

from django.db.models import Count, Min, QuerySet

from contexts.labs.models import LabCleanupRequest, LabSession, LabTemplate, LabTemplateVersion


def overdue_cleanup_requests(now: datetime) -> QuerySet[LabCleanupRequest]:
    return LabCleanupRequest.objects.filter(
        state__in=[
            LabCleanupRequest.State.PENDING,
            LabCleanupRequest.State.RUNNING,
            LabCleanupRequest.State.FAILED,
        ],
        deadline_at__lte=now,
    )


def overdue_cleanup(now: datetime) -> tuple[int, datetime | None]:
    stats = overdue_cleanup_requests(now).aggregate(count=Count("pk"), oldest=Min("deadline_at"))
    return int(stats["count"]), cast(datetime | None, stats["oldest"])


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


def report_session(session_id: uuid.UUID, user_id: uuid.UUID) -> LabSession:
    return (
        LabSession.objects.select_for_update(of=("self",))
        .select_related("template_version__template")
        .get(id=session_id, user_id=user_id)
    )


def supports_report(session: LabSession, *, area: str, requirement: str, build: str) -> bool:
    if build != f"{session.template_version.build}-{session.seed}":
        return False
    behaviors = session.defects.filter(
        defect__requirements_ref=requirement, defect__grading_policy__area=area
    ).values_list("defect__behavior_key", flat=True)
    return session.trace_events.filter(
        kind="behavior_triggered",
        payload__behavior_key__in=list(behaviors),
        seq__lte=session.last_trace_seq,
    ).exists()


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.labs.models import LabSession

    return {
        "lab_sessions": list(
            LabSession.objects.filter(user_id=user_id)
            .order_by("pk")
            .values(
                "id",
                "template_version__build",
                "seed",
                "state",
                "ttl_expires_at",
                "started_at",
                "finished_at",
                "destroyed_at",
                "reset_count",
                "created_at",
                "updated_at",
            )
        ),
    }


def lab_skill_and_difficulty(version_id: uuid.UUID) -> tuple[str, str]:
    version = LabTemplateVersion.objects.only("skill_slug", "difficulty").get(pk=version_id)
    return version.skill_slug, version.difficulty


def booking_evidence_versions(version_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(
        LabTemplateVersion.objects.filter(
            pk__in=version_ids, template__slug="booking-lab", template__is_training=True
        ).values_list("pk", "version")
    )


def published_training_slugs(version_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    return dict(
        LabTemplateVersion.objects.filter(
            id__in=version_ids, template__in=published_templates()
        ).values_list("id", "template__slug")
    )


def lab_point_source(version_id: uuid.UUID) -> tuple[uuid.UUID, str, str]:
    version = LabTemplateVersion.objects.select_related("template").get(pk=version_id)
    return version.template_id, version.template.slug, version.difficulty


def count_lab_templates(version_ids: list[uuid.UUID]) -> int:
    return (
        LabTemplateVersion.objects.filter(id__in=version_ids)
        .order_by()
        .values("template_id")
        .distinct()
        .count()
    )


def active_lab_sessions(user_id: uuid.UUID) -> QuerySet[LabSession]:
    return (
        LabSession.objects.filter(
            user_id=user_id,
            state__in=(
                LabSession.State.PROVISIONING,
                LabSession.State.RUNNING,
                LabSession.State.PAUSED,
            ),
        )
        .select_related("template_version")
        .order_by("-created_at", "-id")
    )
