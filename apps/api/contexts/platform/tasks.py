from typing import TypedDict

from celery import shared_task


class HealthResult(TypedDict):
    status: str


@shared_task(name="platform.healthcheck")  # type: ignore[untyped-decorator]
def healthcheck() -> HealthResult:
    """Prove that the worker can receive and complete a task without exposing data."""
    return {"status": "ok"}
