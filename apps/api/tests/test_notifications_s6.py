import uuid
from dataclasses import dataclass, field

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from contexts.identity.models import User
from contexts.notifications.email_content import RenderedEmail
from contexts.notifications.models import NotificationDelivery
from contexts.notifications.services import enqueue_notice, process_outbox_event
from tests.test_labs_s3 import _client, _user
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db
URL = "/api/v1/me/notification-preferences"
DEFAULTS = {"assessment_results": True, "application_updates": True, "contact_requests": True}


@dataclass
class RecordingSender:
    messages: list[tuple[str, RenderedEmail]] = field(default_factory=list)
    fails: bool = False

    def send(self, *, recipient: str, email: RenderedEmail) -> None:
        if self.fails:
            raise OSError("SMTP unavailable")
        self.messages.append((recipient, email))


def test_ntf_002_preferences_require_auth_and_are_owner_scoped() -> None:
    one, two = _client(_user("one@example.invalid")), _client(_user("two@example.invalid"))
    assert APIClient().get(URL).status_code == 401
    assert APIClient().put(URL, DEFAULTS, format="json").status_code == 401
    response = one.get(URL)
    assert response.json() == DEFAULTS
    assert "no-store" in response["Cache-Control"]
    settings: dict[str, object] = {**DEFAULTS, "contact_requests": False}
    assert _put(one, URL, settings).json() == settings
    assert one.get(URL).json() == settings
    assert two.get(URL).json() == DEFAULTS
    assert _put(one, URL, {"contact_requests": True}).status_code == 400


@pytest.mark.parametrize(
    ("kind", "field_name", "route"),
    [
        ("assessment.finalized", "assessment_results", "lab"),
        ("application.status_changed", "application_updates", "jobs/applications"),
        ("application.contact_requested", "contact_requests", "jobs/applications"),
    ],
)
def test_ntf_001_localized_delivery_retries_once_and_respects_preference(
    kind: str, field_name: str, route: str
) -> None:
    user = _user("notification@example.invalid")
    User.objects.filter(id=user.id).update(locale="ru-UZ")
    event = enqueue_notice(
        kind=kind, aggregate_type="test", aggregate_id=uuid.uuid4(), recipient_id=user.id
    )
    sender = RecordingSender(fails=True)
    with pytest.raises(OSError):
        process_outbox_event(event.id, sender)
    delivery = NotificationDelivery.objects.get(event=event)
    assert delivery.sent_at is None
    assert event.payload == {}
    with pytest.raises(IntegrityError), transaction.atomic():
        NotificationDelivery.objects.create(event=event, recipient_id=user.id)

    sender.fails = False
    process_outbox_event(event.id, sender)
    process_outbox_event(event.id, sender)
    [(recipient, email)] = sender.messages
    assert recipient == "notification@example.invalid"
    assert '<html lang="ru-UZ">' in email.html
    assert f"/{route}\n" in email.text
    delivery.refresh_from_db()
    assert delivery.sent_at is not None

    client = _client(user)
    assert _put(client, URL, {**DEFAULTS, field_name: False}).status_code == 200
    suppressed = enqueue_notice(
        kind=kind, aggregate_type="test", aggregate_id=uuid.uuid4(), recipient_id=user.id
    )
    process_outbox_event(suppressed.id, sender)
    assert len(sender.messages) == 1
    assert NotificationDelivery.objects.get(event=suppressed).skipped_at is not None
