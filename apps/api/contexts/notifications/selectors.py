"""selectors boundary for the notifications context."""

import uuid
from datetime import datetime
from typing import cast

from django.db.models import Count, Min
from django.utils import timezone

from contexts.notifications.models import OutboxEvent


def pending_outbox_ids(*, limit: int = 100) -> list[uuid.UUID]:
    return list(
        OutboxEvent.objects.filter(processed_at__isnull=True, available_at__lte=timezone.now())
        .order_by("created_at")
        .values_list("id", flat=True)[:limit]
    )


def overdue_outbox(cutoff: datetime) -> tuple[int, datetime | None]:
    stats = OutboxEvent.objects.filter(
        processed_at__isnull=True, available_at__lte=cutoff
    ).aggregate(count=Count("pk"), oldest=Min("available_at"))
    return int(stats["count"]), cast(datetime | None, stats["oldest"])
