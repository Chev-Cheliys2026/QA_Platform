from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from contexts.notifications.email_content import RenderedEmail
from contexts.notifications.services import SmtpEmailSender

EMAIL = RenderedEmail("Demo subject", "Demo text", "<p>Demo text</p>")


@override_settings(SMTP_USERNAME="demo-user", SMTP_PASSWORD="demo-only", SMTP_USE_TLS=True)
def test_authenticated_smtp_negotiates_tls_before_login() -> None:
    with patch("contexts.notifications.services.smtplib.SMTP") as smtp:
        SmtpEmailSender().send(recipient="candidate@example.invalid", email=EMAIL)
    client = smtp.return_value.__enter__.return_value
    assert [entry[0] for entry in client.method_calls] == [
        "starttls",
        "login",
        "send_message",
    ]
    assert client.starttls.call_args.kwargs["context"].check_hostname
    client.login.assert_called_once_with("demo-user", "demo-only")


@pytest.mark.parametrize(
    ("username", "password", "tls"), [("demo-user", "", True), ("u", "p", False)]
)
def test_invalid_smtp_credentials_fail_before_connecting(
    username: str, password: str, tls: bool
) -> None:
    with (
        override_settings(SMTP_USERNAME=username, SMTP_PASSWORD=password, SMTP_USE_TLS=tls),
        patch("contexts.notifications.services.smtplib.SMTP") as smtp,
        pytest.raises(ImproperlyConfigured),
    ):
        SmtpEmailSender().send(recipient="candidate@example.invalid", email=EMAIL)
    smtp.assert_not_called()
