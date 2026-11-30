import pytest

from contexts.notifications.email_content import render_auth_email


@pytest.mark.parametrize(
    ("locale", "kind", "button"),
    [
        ("uz-Latn-UZ", "auth.verify_email", "Emailni tasdiqlash"),
        ("uz-Latn-UZ", "auth.reset_password", "Parolni tiklash"),
        ("ru-UZ", "auth.verify_email", "Подтвердить email"),
        ("ru-UZ", "auth.reset_password", "Сбросить пароль"),
        ("en", "auth.verify_email", "Verify email"),
        ("en", "auth.reset_password", "Reset password"),
    ],
)
def test_ntf_001_auth_email_has_localized_text_and_accessible_link(
    locale: str, kind: str, button: str
) -> None:
    link = 'https://app.example.invalid/action?a=1&b="demo"#token=example'
    email = render_auth_email(kind=kind, locale=locale, link=link)
    assert f'<html lang="{locale}">' in email.html
    assert f">{button}</a>" in email.html
    assert 'href="https://app.example.invalid/action?a=1&amp;b=&quot;demo&quot;#token=example"' in (
        email.html
    )
    assert link in email.text.splitlines()
    assert email.text.startswith(email.subject)
    assert email.subject in email.html


def test_ntf_001_unknown_locale_falls_back_to_uzbek() -> None:
    inputs = {"kind": "auth.verify_email", "link": "https://app.example.invalid/"}
    assert render_auth_email(locale="invalid", **inputs) == render_auth_email(
        locale="uz-Latn-UZ", **inputs
    )
