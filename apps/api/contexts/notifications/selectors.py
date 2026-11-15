"""selectors boundary for the notifications context."""

import uuid

from django.utils import timezone

from contexts.notifications.models import OutboxEvent


def pending_outbox_ids(*, limit: int = 100) -> list[uuid.UUID]:
    return list(
        OutboxEvent.objects.filter(processed_at__isnull=True, available_at__lte=timezone.now())
        .order_by("created_at")
        .values_list("id", flat=True)[:limit]
    )
