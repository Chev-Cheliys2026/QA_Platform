import time
import uuid

from celery import shared_task
from django.conf import settings

from contexts.labs.services import expire_sessions, process_cleanup, reconcile_cleanup


@shared_task(name="labs.expire_sessions")  # type: ignore[untyped-decorator]
def expire_sessions_task() -> int:
    return expire_sessions()


@shared_task(name="labs.process_cleanup")  # type: ignore[untyped-decorator]
def process_cleanup_task(cleanup_id: str) -> None:
    if settings.LAB_CHAOS_CLEANUP_PAUSE_SECONDS:
        time.sleep(settings.LAB_CHAOS_CLEANUP_PAUSE_SECONDS)
    process_cleanup(uuid.UUID(cleanup_id))


@shared_task(name="labs.reconcile_cleanup")  # type: ignore[untyped-decorator]
def reconcile_cleanup_task() -> int:
    return reconcile_cleanup()
