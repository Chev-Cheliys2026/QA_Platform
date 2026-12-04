import json
import logging
import smtplib
import uuid
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from contexts.labs.models import LabCleanupRequest, LabTemplate
from contexts.labs.services import create_session
from contexts.notifications.email_content import render_auth_email
from contexts.notifications.models import OutboxEvent
from contexts.notifications.services import SmtpEmailSender
from contexts.platform.operations import background_work_status
from contexts.platform.tasks import observe_background_work
from observability.logging import JsonFormatter
from tests.test_labs_s3 import _user
from tests.test_labs_s3 import lab_fixture as lab_fixture

pytestmark = pytest.mark.django_db


@override_settings(OPS_OUTBOX_DELAY_SECONDS=60)
def test_operator_detects_overdue_work_and_confirms_recovery(
    lab_fixture: LabTemplate, caplog: pytest.LogCaptureFixture
) -> None:
    now = timezone.now()
    delayed = OutboxEvent.objects.create(
        kind="identity.verify_email",
        aggregate_type="identity.action_token",
        aggregate_id=uuid.uuid4(),
        available_at=now - timedelta(seconds=60),
    )
    OutboxEvent.objects.create(
        kind=delayed.kind,
        aggregate_type=delayed.aggregate_type,
        aggregate_id=uuid.uuid4(),
        available_at=now + timedelta(minutes=10),
    )
    user = _user("background-work@example.invalid")
    session, _ = create_session(
        user_id=user.id, template_id=lab_fixture.id, idempotency_key=uuid.uuid4()
    )
    cleanup = LabCleanupRequest.objects.create(
        session=session, deadline_at=now - timedelta(seconds=10)
    )
    status = background_work_status(now)
    assert status == {
        "outbox": {"overdue_count": 1, "oldest_age_seconds": 60},
        "lab_cleanup": {"overdue_count": 1, "oldest_age_seconds": 10},
    }
    output = StringIO()
    with pytest.raises(CommandError, match="Background work is overdue"):
        call_command("check_background_work", stdout=output)
    assert json.loads(output.getvalue())["lab_cleanup"]["overdue_count"] == 1

    logger = logging.getLogger("qa_uz.operations")
    logger.addHandler(caplog.handler)
    try:
        observe_background_work()
        signals = [json.loads(JsonFormatter().format(record)) for record in caplog.records]
        assert {signal["message"] for signal in signals} == {
            "outbox_overdue",
            "lab_cleanup_overdue",
        }
        assert all(signal["overdue_count"] == 1 for signal in signals)
        assert all("email" not in signal and "session_id" not in signal for signal in signals)

        delayed.processed_at = now
        delayed.save(update_fields=["processed_at"])
        cleanup.state = LabCleanupRequest.State.SUCCEEDED
        cleanup.save(update_fields=["state"])
        caplog.clear()
        observe_background_work()
        assert not caplog.records
    finally:
        logger.removeHandler(caplog.handler)

    output = StringIO()
    call_command("check_background_work", stdout=output)
    assert all(row["overdue_count"] == 0 for row in json.loads(output.getvalue()).values())


def test_smtp_recipient_rejection_does_not_expose_the_address() -> None:
    address = "synthetic-rejected@example.invalid"
    email = render_auth_email(
        kind="auth.verify_email", locale="en", link="http://localhost/verify-email"
    )
    with patch("smtplib.SMTP") as smtp:
        smtp.return_value.__enter__.return_value.send_message.side_effect = (
            smtplib.SMTPRecipientsRefused({address: (450, b"recipient unavailable")})
        )
        with pytest.raises(RuntimeError, match="^smtp_recipient_rejected$") as error:
            SmtpEmailSender().send(recipient=address, email=email)
        assert error.value.__cause__ is None
        assert error.value.__suppress_context__
