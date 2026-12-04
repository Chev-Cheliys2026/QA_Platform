import smtplib
import ssl
import uuid
from email.message import EmailMessage
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone

from contexts.notifications.email_content import (
    RenderedEmail,
    render_auth_email,
    render_notice_email,
)
from contexts.notifications.models import NotificationDelivery, NotificationPreference, OutboxEvent

SENSITIVE_PAYLOAD_KEYS = frozenset({"email", "password", "token", "raw_token", "ip"})


class EmailSender(Protocol):
    def send(self, *, recipient: str, email: RenderedEmail) -> None: ...


class SmtpEmailSender:
    def send(self, *, recipient: str, email: RenderedEmail) -> None:
        username = settings.SMTP_USERNAME
        password = settings.SMTP_PASSWORD
        if bool(username) != bool(password) or (username and not settings.SMTP_USE_TLS):
            raise ImproperlyConfigured(
                "SMTP authentication requires both credentials and STARTTLS."
            )
        message = EmailMessage()
        message["From"] = settings.SMTP_FROM_EMAIL
        message["To"] = recipient
        message["Subject"] = email.subject
        message.set_content(email.text)
        message.add_alternative(email.html, subtype="html")
        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
                if settings.SMTP_USE_TLS:
                    client.starttls(context=ssl.create_default_context())
                if username:
                    client.login(username, password)
                client.send_message(message)
        except smtplib.SMTPRecipientsRefused:
            raise RuntimeError("smtp_recipient_rejected") from None
        except smtplib.SMTPException, ssl.SSLError:
            raise RuntimeError("smtp_protocol_failed") from None
        except OSError:
            raise RuntimeError("smtp_unavailable") from None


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


NOTICE_PREFERENCES = {
    "employer_task.updated": "application_updates",
    "assessment.finalized": "assessment_results",
    "application.status_changed": "application_updates",
    "application.contact_requested": "contact_requests",
}


@transaction.atomic
def enqueue_notice(
    *, kind: str, aggregate_type: str, aggregate_id: uuid.UUID, recipient_id: uuid.UUID
) -> OutboxEvent:
    event = enqueue_event(kind=kind, aggregate_type=aggregate_type, aggregate_id=aggregate_id)
    NotificationDelivery.objects.create(event=event, recipient_id=recipient_id)
    return event


def notification_preferences(user_id: uuid.UUID) -> dict[str, bool]:
    preference = NotificationPreference.objects.filter(user_id=user_id).first()
    return {field: bool(getattr(preference, field, True)) for field in NOTICE_PREFERENCES.values()}


@transaction.atomic
def set_notification_preferences(user_id: uuid.UUID, values: dict[str, bool]) -> dict[str, bool]:
    NotificationPreference.objects.update_or_create(user_id=user_id, defaults=values)
    return values


def deliver_notices(event: OutboxEvent, sender: EmailSender) -> None:
    from contexts.identity.selectors import verified_email_and_locale

    preference_key = NOTICE_PREFERENCES[event.kind]
    pending = NotificationDelivery.objects.filter(
        event=event, channel="email", sent_at__isnull=True, skipped_at__isnull=True
    )
    for delivery in pending:
        address = verified_email_and_locale(delivery.recipient_id)
        if address is None or not notification_preferences(delivery.recipient_id)[preference_key]:
            delivery.skipped_at = timezone.now()
            delivery.save(update_fields=["skipped_at"])
            continue
        recipient, locale = address
        sender.send(recipient=recipient, email=render_notice_email(kind=event.kind, locale=locale))
        delivery.sent_at = timezone.now()
        delivery.save(update_fields=["sent_at"])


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
        "evidence.issued",
        "evidence.revoked",
    }:
        event.processed_at = timezone.now()
        event.attempts += 1
        event.save(update_fields=["processed_at", "attempts"])
        return
    transport = sender or SmtpEmailSender()
    if event.kind in NOTICE_PREFERENCES:
        deliver_notices(event, transport)
    else:
        action = get_action_email(event.aggregate_id)
        if action is not None:
            route = "verify-email" if action.purpose == "verify_email" else "reset-password"
            link = f"{settings.AUTH_BASE_URL}/{route}#token={action.raw_token}"
            email = render_auth_email(kind=event.kind, locale=action.locale, link=link)
            transport.send(recipient=action.recipient, email=email)
    event.processed_at = timezone.now()
    event.attempts += 1
    event.save(update_fields=["processed_at", "attempts"])
