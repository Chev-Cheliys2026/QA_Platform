import json
import uuid
from typing import Any, Self
from urllib.request import Request

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from contexts.labs.models import LabSession, LabTemplate
from contexts.labs.services import create_session
from tests.test_labs_s3 import _client, _post, _user


@pytest.mark.django_db(transaction=True)
def test_booking_check_is_scoped_to_own_active_booking(monkeypatch: pytest.MonkeyPatch) -> None:
    call_command("seed_shop_lab", verbosity=0)
    owner = _user("booking-owner@example.invalid")
    stranger = _user("booking-stranger@example.invalid")
    session, _ = create_session(
        user_id=owner.id,
        template_id=LabTemplate.objects.get(slug="booking-lab").id,
        idempotency_key=uuid.uuid4(),
    )
    path = f"/api/v1/lab-sessions/{session.id}/booking-check"
    calls: list[dict[str, object]] = []

    class LabResponse:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *exc: object) -> None:
            pass

        def read(self) -> bytes:
            return b'{"result":"blocked","private_field":"concealed"}'

    def respond(request: Request, **kwargs: Any) -> LabResponse:
        assert isinstance(request.data, bytes)
        calls.append(json.loads(request.data))
        return LabResponse()

    monkeypatch.setattr("contexts.labs.services.urllib.request.urlopen", respond)
    assert APIClient().post(path, {"hours": 24}).status_code == 401
    assert _post(_client(stranger), path, {"hours": 24}).status_code == 404
    assert _post(_client(owner), path, {"hours": 26}).status_code == 422
    assert calls == []
    result = _post(_client(owner), path, {"hours": 24})
    assert result.status_code == 200
    assert result.json() == {"result": "blocked"}
    assert set(calls[0]) == {"session_id", "hours", "launch_token"}
    LabSession.objects.filter(pk=session.pk).update(state=LabSession.State.FINISHED)
    assert _post(_client(owner), path, {"hours": 24}).status_code == 409
    assert len(calls) == 1
