import json
import logging
from collections.abc import Mapping
from typing import Any

REDACTED = "[REDACTED]"
SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "email",
        "password",
        "report",
        "report_text",
        "token",
    }
)


def redact(value: Any) -> Any:
    """Return a logging-safe copy with sensitive values removed recursively."""
    if isinstance(value, Mapping):
        return {
            str(key): REDACTED if str(key).lower() in SENSITIVE_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.name == "django.request":
            message = "request_failed" if record.levelno >= logging.ERROR else "request_rejected"
        payload: dict[str, Any] = {
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": message,
        }
        for key in (
            "trace_id",
            "method",
            "path",
            "status_code",
            "overdue_count",
            "oldest_age_seconds",
        ):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        request = getattr(record, "request", None)
        if request is not None and request.resolver_match is not None:
            payload["path"] = request.resolver_match.route
        return json.dumps(redact(payload), ensure_ascii=False, separators=(",", ":"))
