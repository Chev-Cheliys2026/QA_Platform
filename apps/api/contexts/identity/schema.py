from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class DigestSessionAuthenticationScheme(OpenApiAuthenticationExtension):  # type: ignore[no-untyped-call]
    target_class = "contexts.identity.authentication.DigestSessionAuthentication"
    name = "cookieAuth"

    def get_security_definition(self, auto_schema: object) -> dict[str, Any]:
        return {"type": "apiKey", "in": "cookie", "name": "qa_uz_session"}
