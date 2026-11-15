import uuid

from celery import shared_task

from contexts.notifications.selectors import pending_outbox_ids
from contexts.notifications.services import process_outbox_event


@shared_task(name="notifications.process_outbox_event")  # type: ignore[untyped-decorator]
def process_outbox_event_task(event_id: str) -> None:
    process_outbox_event(uuid.UUID(event_id))


@shared_task(name="notifications.dispatch_pending_outbox")  # type: ignore[untyped-decorator]
def dispatch_pending_outbox_task() -> int:
    event_ids = pending_outbox_ids()
    for event_id in event_ids:
        process_outbox_event_task.delay(str(event_id))
    return len(event_ids)
