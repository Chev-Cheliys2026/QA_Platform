from datetime import datetime, timedelta
from typing import TypedDict

from django.conf import settings
from django.utils import timezone

from contexts.labs.selectors import overdue_cleanup
from contexts.notifications.selectors import overdue_outbox


class WorkStatus(TypedDict):
    overdue_count: int
    oldest_age_seconds: int | None


def _status(stats: tuple[int, datetime | None], now: datetime) -> WorkStatus:
    count, oldest = stats
    return {
        "overdue_count": count,
        "oldest_age_seconds": int((now - oldest).total_seconds()) if oldest else None,
    }


def background_work_status(now: datetime | None = None) -> dict[str, WorkStatus]:
    current = now or timezone.now()
    cutoff = current - timedelta(seconds=settings.OPS_OUTBOX_DELAY_SECONDS)
    return {
        "outbox": _status(overdue_outbox(cutoff), current),
        "lab_cleanup": _status(overdue_cleanup(current), current),
    }
