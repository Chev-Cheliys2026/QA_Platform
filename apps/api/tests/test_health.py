from unittest.mock import Mock, patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from contexts.platform.tasks import healthcheck
from observability.logging import REDACTED, redact


@pytest.mark.django_db
def test_tc_nfr_001_health_endpoint_returns_trace_id() -> None:
    """TC-NFR-001 [NFR-007]: liveness is observable and traceable."""
    response = APIClient().get(reverse("health"), HTTP_X_TRACE_ID="test-trace")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response["X-Trace-Id"] == "test-trace"


@pytest.mark.django_db
@patch("platform_api.views.redis.Redis.from_url")
def test_tc_nfr_002_readiness_checks_dependencies(from_url: Mock) -> None:
    """TC-NFR-002 [NFR-007]: readiness verifies database and Redis."""
    from_url.return_value.ping.return_value = True

    response = APIClient().get(reverse("readiness"))

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_tc_priv_001_redact_removes_sensitive_values() -> None:
    """TC-PRIV-001 [PRIV-005]: structured logs redact secrets and personal data."""
    payload = {"email": "person@example.invalid", "nested": {"token": "secret"}}

    assert redact(payload) == {"email": REDACTED, "nested": {"token": REDACTED}}


def test_tc_nfr_003_celery_health_task_is_data_free() -> None:
    """TC-NFR-003 [NFR-007]: the worker health task returns no environment data."""
    assert healthcheck.run() == {"status": "ok"}
