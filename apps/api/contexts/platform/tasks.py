import logging
from typing import TypedDict

from celery import shared_task

from contexts.platform.operations import background_work_status

logger = logging.getLogger("qa_uz.operations")


class HealthResult(TypedDict):
    status: str


@shared_task(name="platform.healthcheck")  # type: ignore[untyped-decorator]
def healthcheck() -> HealthResult:
    """Prove that the worker can receive and complete a task without exposing data."""
    return {"status": "ok"}


@shared_task(name="platform.observe_background_work")  # type: ignore[untyped-decorator]
def observe_background_work() -> None:
    for name, status in background_work_status().items():
        if status["overdue_count"]:
            logger.warning(f"{name}_overdue", extra=dict(status))
