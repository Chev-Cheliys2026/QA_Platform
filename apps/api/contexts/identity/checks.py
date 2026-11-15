from django.conf import settings
from django.core.checks import Error, Tags, register


@register(Tags.security)
def auth_production_settings_check(**kwargs: object) -> list[Error]:
    errors: list[Error] = []
    if not settings.DEBUG and settings.DEV_EXPOSE_INVITATION_LINKS:
        errors.append(
            Error(
                "Dev invitation links cannot be enabled outside DEBUG mode.",
                id="identity.E001",
            )
        )
    if not settings.DEBUG and settings.SMTP_HOST in {"mail", "localhost", "127.0.0.1"}:
        errors.append(
            Error(
                "Production cannot start with the local Mailpit SMTP target.",
                id="identity.E002",
            )
        )
    if not settings.DEBUG and settings.BREACHED_PASSWORD_CHECKER == "demo":
        errors.append(
            Error(
                "Production requires a reviewed breached-password checker.",
                id="identity.E003",
            )
        )
    return errors
