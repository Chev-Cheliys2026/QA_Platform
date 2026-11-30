import smtplib
import uuid
from email.message import EmailMessage
from typing import Protocol

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from contexts.notifications.email_content import RenderedEmail, render_auth_email
from contexts.notifications.models import OutboxEvent

SENSITIVE_PAYLOAD_KEYS = frozenset({"email", "password", "token", "raw_token", "ip"})


class EmailSender(Protocol):
    def send(self, *, recipient: str, email: RenderedEmail) -> None: ...


class SmtpEmailSender:
    def send(self, *, recipient: str, email: RenderedEmail) -> None:
        message = EmailMessage()
        message["From"] = settings.SMTP_FROM_EMAIL
        message["To"] = recipient
        message["Subject"] = email.subject
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
            if settings.SMTP_USE_TLS:
                client.starttls()
            client.send_message(message)


def enqueue_auth_email(*, kind: str, token_record_id: uuid.UUID) -> OutboxEvent:
    return OutboxEvent.objects.create(
        kind=kind,
        aggregate_type="identity.action_token",
        aggregate_id=token_record_id,
        payload={},
        available_at=timezone.now(),
    )


def enqueue_event(*, kind: str, aggregate_type: str, aggregate_id: uuid.UUID) -> OutboxEvent:
    return OutboxEvent.objects.create(
        kind=kind,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload={},
        available_at=timezone.now(),
    )


def validate_outbox_payload(payload: dict[str, object]) -> None:
    if SENSITIVE_PAYLOAD_KEYS.intersection(key.casefold() for key in payload):
        raise ValueError("Sensitive values are forbidden in outbox payload")


@transaction.atomic
def process_outbox_event(event_id: uuid.UUID, sender: EmailSender | None = None) -> None:
    from contexts.identity.selectors import get_action_email

    event = OutboxEvent.objects.select_for_update().get(id=event_id)
    if event.processed_at is not None:
        return
    validate_outbox_payload(event.payload)
    if event.kind == "lab.cleanup_requested":
        from contexts.labs.services import process_cleanup

        process_cleanup(event.aggregate_id)
        event.processed_at = timezone.now()
        event.attempts += 1
        event.save(update_fields=["processed_at", "attempts"])
        return
    if event.kind in {
        "submission.submitted",
        "assessment.finalized",
        "evidence.issued",
        "evidence.revoked",
    }:
        event.processed_at = timezone.now()
        event.attempts += 1
        event.save(update_fields=["processed_at", "attempts"])
        return
    action = get_action_email(event.aggregate_id)
    route = "verify-email" if action.purpose == "verify_email" else "reset-password"
    link = f"{settings.AUTH_BASE_URL}/{route}#token={action.raw_token}"
    email = render_auth_email(kind=event.kind, locale=action.locale, link=link)
    (sender or SmtpEmailSender()).send(recipient=action.recipient, email=email)
    event.processed_at = timezone.now()
    event.attempts += 1
    event.save(update_fields=["processed_at", "attempts"])
