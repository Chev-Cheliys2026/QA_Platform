from typing import Any

from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        code, title = "validation_failed", "Validation Failed"
    elif isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
        code, title = "unauthenticated", "Unauthenticated"
    elif isinstance(exc, PermissionDenied):
        code, title = "forbidden", "Forbidden"
    elif isinstance(exc, NotFound):
        code, title = "not_found", "Not Found"
    else:
        return response
    request = context.get("request")
    response.data = {
        "type": f"https://qa.uz/problems/{code.replace('_', '-')}",
        "title": title,
        "status": response.status_code,
        "code": code,
        "detail": str(exc.detail),
        "trace_id": getattr(request, "trace_id", ""),
    }
    response.content_type = "application/problem+json"
    return response
