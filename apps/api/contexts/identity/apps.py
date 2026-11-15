from django.apps import AppConfig


class IdentityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "contexts.identity"
    label = "identity"

    def ready(self) -> None:
        from contexts.identity import (
            checks,  # noqa: F401
            schema,  # noqa: F401
        )
