from rest_framework.response import Response


def problem(
    request: object, *, code: str, status_code: int, detail: str, title: str | None = None
) -> Response:
    trace_id = getattr(request, "trace_id", "")
    response = Response(
        {
            "type": f"https://qa.uz/problems/{code.replace('_', '-')}",
            "title": title or code.replace("_", " ").title(),
            "status": status_code,
            "code": code,
            "detail": detail,
            "trace_id": trace_id,
        },
        status=status_code,
        content_type="application/problem+json",
    )
    return response
