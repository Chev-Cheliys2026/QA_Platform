import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from django.test import override_settings
from rest_framework.test import APIClient

from contexts.evidence.models import Evidence
from contexts.platform.learning import clear_learning_progress
from contexts.platform.models import LearningPoint, TrainerAttempt
from contexts.platform.trainer import TrainerConflict, definition, start_attempt
from tests.test_labs_s3 import _client, _post, _user
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db(transaction=True)
PATH = "/api/v1/me/trainer-attempts"


def test_tc_lrn_004_sandbox_is_disabled_for_production_and_real_accounts() -> None:
    client = _client(_user("learner@example.invalid"))
    real = _client(_user("learner@example.com"))
    with override_settings(DEBUG=True, PX5_TRAINER_SANDBOX=False):
        assert client.get(PATH).status_code == 404
    with override_settings(DEBUG=False, PX5_TRAINER_SANDBOX=True):
        assert client.get(PATH).status_code == 404
    with override_settings(DEBUG=True, PX5_TRAINER_SANDBOX=True):
        assert real.get(PATH).status_code == 404
        assert APIClient().get(PATH).status_code == 401


@override_settings(DEBUG=True, PX5_TRAINER_SANDBOX=True)
def test_tc_lrn_005_both_scenarios_have_private_idempotent_history() -> None:
    owner = _user("trainer-owner@example.invalid")
    client = _client(owner)
    other = _client(_user("trainer-other@example.invalid"))
    key = uuid.uuid4()
    ids = []
    for scenario, choices in (
        ("class-pass", ("cutoff", "last-minute")),
        ("library-seat", ("seat-window", "seat-limit")),
    ):
        body: dict[str, object] = {"scenario": scenario}
        result = _post(client, PATH, body, idempotency_key=key)
        assert result.status_code == 200
        payload = result.json()
        ids.append(payload["id"])
        answer = f"{PATH}/{payload['id']}/answer"
        assert payload["explanation"] is None and payload["accepted"] is None
        assert not {"seed", "variant", "answers"} & payload.keys()
        assert set(choices) <= set(payload["options"])
        assert "no-store" in result["Cache-Control"]
        assert _post(client, PATH, body, idempotency_key=key).json() == payload
        assert _put(other, answer, {"choice": choices[0]}).status_code == 404
        assert _put(client, answer, {"choice": "__proto__"}).status_code == 400
        first = _put(client, answer, {"choice": choices[0]})
        assert first.status_code == 200
        assert first.json()["accepted"] is True
        assert _put(client, answer, {"choice": choices[0]}).json() == first.json()
        assert _put(client, answer, {"choice": choices[1]}).status_code == 409
        assert (
            _post(client, PATH, {"scenario": "different"}, idempotency_key=key).status_code == 400
        )
        alternate = "library-seat" if scenario == "class-pass" else "class-pass"
        assert _post(client, PATH, {"scenario": alternate}, idempotency_key=key).status_code == 409
        key = uuid.uuid4()

    assert set(ids) == {row["id"] for row in client.get(PATH).json()["entries"]}
    assert other.get(PATH).json()["entries"] == []
    assert (
        client.get(PATH, HTTP_ACCEPT_LANGUAGE="en")
        .json()["entries"][0]["explanation"]
        .startswith("The question")
    )
    export = client.get("/api/v1/me/data-export").json()
    assert {str(row["id"]) for row in export["trainer_attempts"]} == set(ids)
    assert not LearningPoint.objects.filter(user_id=owner.id).exists()
    assert not Evidence.objects.filter(subject_id=owner.id).exists()
    clear_learning_progress(owner.id)
    assert TrainerAttempt.objects.filter(user_id=owner.id).count() == 0


def test_tc_lrn_006_concurrent_start_and_answer_create_one_result() -> None:
    from contexts.platform.trainer import answer_attempt

    owner = _user("trainer-race@example.invalid")
    key = uuid.uuid4()
    barrier = Barrier(2)

    def start() -> uuid.UUID:
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return start_attempt(owner.id, "class-pass", key).id
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        assert len(set(pool.map(lambda _: start(), range(2)))) == 1

    attempt = TrainerAttempt.objects.get(user_id=owner.id)
    choices = tuple(definition(attempt).accepted)

    def answer(choice: str) -> str:
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return answer_attempt(owner.id, attempt.id, choice).choice
        except TrainerConflict:
            return "conflict"
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(answer, choices))
    assert sorted(results).count("conflict") == 1
    attempt.refresh_from_db()
    assert attempt.choice in choices and attempt.answered_at is not None
