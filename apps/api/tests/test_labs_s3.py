import json
import uuid
from datetime import timedelta
from typing import Any, Protocol, cast

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.identity.models import Identity, User
from contexts.identity.services import create_session as create_identity_session
from contexts.labs.models import (
    LabCleanupRequest,
    LabSecurityAlert,
    LabSession,
    LabTemplate,
    LabTemplateVersion,
    LabTraceEvent,
)
from contexts.labs.services import (
    InvalidLabTokenError,
    RuntimeCleaner,
    create_session,
    exchange_launch_token,
    process_cleanup,
    reconcile_cleanup,
    trace_signature,
)

pytestmark = pytest.mark.django_db(transaction=True)

FORBIDDEN_FIELDS = {
    "oracle_id",
    "expected_state",
    "expected_behavior",
    "trigger_signature",
    "grading_policy",
    "matching_rule",
    "matched_defect_id",
    "severity_reference",
    "remediation",
}


class _Response(Protocol):
    status_code: int
    data: Any
    cookies: Any

    def json(self) -> Any: ...

    def __getitem__(self, key: str) -> str: ...


@pytest.fixture
def lab_fixture() -> LabTemplate:
    call_command("loaddata", "fixtures/demo/labs_s3.json", verbosity=0)
    return LabTemplate.objects.get(slug="shop-lab")


def _user(email: str) -> User:
    user = User.objects.create(locale="uz-Latn-UZ")
    Identity.objects.create(user=user, email_normalized=email, verified_at=timezone.now())
    return user


def _client(user: User) -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    _, raw = create_identity_session(user)
    client.cookies["qa_uz_session"] = raw
    assert client.get("/api/v1/auth/csrf").status_code == 200
    return client


def _post(
    client: APIClient,
    path: str,
    data: dict[str, object] | None = None,
    *,
    idempotency_key: uuid.UUID | None = None,
) -> _Response:
    csrf = str(client.cookies["csrftoken"].value)
    if idempotency_key is not None:
        return cast(
            _Response,
            client.post(
                path,
                data or {},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
                HTTP_IDEMPOTENCY_KEY=str(idempotency_key),
            ),
        )
    return cast(
        _Response,
        client.post(path, data or {}, format="json", HTTP_X_CSRFTOKEN=csrf),
    )


def _start(client: APIClient, template: LabTemplate, key: uuid.UUID | None = None) -> _Response:
    return _post(
        client,
        f"/api/v1/labs/{template.id}/sessions",
        idempotency_key=key or uuid.uuid7(),
    )


def _assert_no_oracle(value: object, oracle_values: set[str]) -> None:
    encoded = json.dumps(value, ensure_ascii=False).casefold()
    for forbidden in FORBIDDEN_FIELDS | {"ld-01", "ld-02", "ld-04", "ld-06", "ld-09"}:
        assert forbidden.casefold() not in encoded
    for oracle in oracle_values:
        assert oracle.casefold() not in encoded


def test_tc_lab_001_catalog_is_training_and_versioned(lab_fixture: LabTemplate) -> None:
    """TC-LAB-001 [LAB-001, LAB-002]: only published training metadata is public."""
    response = APIClient().get("/api/v1/labs")
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(lab_fixture.id),
            "slug": "shop-lab",
            "title_key": "lab.shop.title",
            "version": "1.0.0-s3",
            "build": "shop-lab@1.0.0-s3",
            "is_training": True,
            "difficulty": "beginner",
            "locked": False,
            "unlock_rule": None,
        }
    ]


def test_tc_lab_002_start_is_owned_digest_only_and_idempotent(lab_fixture: LabTemplate) -> None:
    """TC-LAB-002 [LAB-003, LAB-005, LAB-008]: start is owner-bound and repeatable."""
    owner = _user("owner@example.invalid")
    client = _client(owner)
    key = uuid.uuid7()
    first = _start(client, lab_fixture, key)
    second = _start(client, lab_fixture, key)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    session = LabSession.objects.get(id=first.json()["id"])
    assert session.user_id == owner.id
    assert session.launch_token_digest != first.json()["launch_token"]
    assert len(session.defects.all()) == 3
    assert "Domain" not in client.cookies["qa_uz_session"].output()


def test_tc_lab_003_start_requires_auth_csrf_and_idempotency(lab_fixture: LabTemplate) -> None:
    """TC-LAB-003 [LAB-003]: session creation rejects anonymous and malformed requests."""
    path = f"/api/v1/labs/{lab_fixture.id}/sessions"
    assert APIClient().post(path, {}, format="json").status_code in (401, 403)
    client = _client(_user("owner@example.invalid"))
    assert _post(client, path).status_code == 422
    no_csrf = APIClient(enforce_csrf_checks=True)
    _, raw = create_identity_session(_user("second@example.invalid"))
    no_csrf.cookies["qa_uz_session"] = raw
    assert (
        no_csrf.post(path, {}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid7())).status_code
        == 403
    )


def test_tc_lab_004_foreign_user_get_reset_finish_are_concealed(lab_fixture: LabTemplate) -> None:
    """TC-LAB-004 [LAB-003, LAB-009]: every session mutation enforces owner policy."""
    owner_client = _client(_user("owner@example.invalid"))
    foreign_client = _client(_user("foreign@example.invalid"))
    created = _start(owner_client, lab_fixture).json()
    session_id = created["id"]
    assert foreign_client.get(f"/api/v1/lab-sessions/{session_id}").status_code == 404
    assert _post(foreign_client, f"/api/v1/lab-sessions/{session_id}/reset").status_code == 404
    assert _post(foreign_client, f"/api/v1/lab-sessions/{session_id}/finish").status_code == 404


def test_tc_lab_005_launch_token_is_one_time_and_access_is_digest_only(
    lab_fixture: LabTemplate,
) -> None:
    """TC-LAB-005 [LAB-003, LAB-008]: launch token has TTL, one use and digest storage."""
    session, raw = create_session(
        user_id=_user("owner@example.invalid").id,
        template_id=lab_fixture.id,
        idempotency_key=uuid.uuid7(),
    )
    launched, access, behaviors = exchange_launch_token(raw)
    assert launched.id == session.id
    assert len(behaviors) == 3
    assert launched.access_token_digest and launched.access_token_digest != access
    with pytest.raises(InvalidLabTokenError):
        exchange_launch_token(raw)


@override_settings(LAB_ACTIVE_SESSION_LIMIT=100)
def test_tc_lab_006_seed_selection_is_deterministic_and_varies(lab_fixture: LabTemplate) -> None:
    """TC-LAB-006 [LAB-004, LAB-005]: seed deterministically selects a varying subset."""
    user = _user("owner@example.invalid")
    selections: set[tuple[str, ...]] = set()
    for _ in range(12):
        session, _ = create_session(
            user_id=user.id,
            template_id=lab_fixture.id,
            idempotency_key=uuid.uuid7(),
        )
        selection = tuple(
            session.defects.order_by("position").values_list("defect__code", flat=True)
        )
        assert len(selection) == 3
        selections.add(selection)
    assert len(selections) > 1


def test_tc_lab_007_reset_limit_and_history(lab_fixture: LabTemplate) -> None:
    """TC-LAB-007 [LAB-009]: reset history is append-only and bounded."""
    client = _client(_user("owner@example.invalid"))
    created = _start(client, lab_fixture).json()
    exchange_launch_token(created["launch_token"])
    path = f"/api/v1/lab-sessions/{created['id']}/reset"
    assert _post(client, path).json()["reset_count"] == 1
    assert _post(client, path).json()["reset_count"] == 2
    assert _post(client, path).status_code == 403


def test_tc_lab_008_api_responses_contain_no_oracle(lab_fixture: LabTemplate) -> None:
    """TC-LAB-008 [LAB-008]: every lab API response uses a strict allowlist."""
    client = _client(_user("owner@example.invalid"))
    created = _start(client, lab_fixture).json()
    detail = client.get(f"/api/v1/lab-sessions/{created['id']}").json()
    internal = (
        APIClient()
        .post(
            "/api/v1/internal/lab-launch",
            {"launch_token": created["launch_token"]},
            format="json",
        )
        .json()
    )
    runtime_state = (
        APIClient()
        .post(
            "/api/v1/internal/lab-state",
            {"session_id": created["id"], "access_token": internal["access_token"]},
            format="json",
        )
        .json()
    )
    reset = _post(client, f"/api/v1/lab-sessions/{created['id']}/reset").json()
    finished = _post(client, f"/api/v1/lab-sessions/{created['id']}/finish").json()
    oracle_values = set(
        LabTemplateVersion.objects.get(is_published=True).defects.values_list(
            "oracle_id", flat=True
        )
    )
    for response in (
        APIClient().get("/api/v1/labs").json(),
        created,
        detail,
        internal,
        runtime_state,
        reset,
        finished,
    ):
        _assert_no_oracle(response, oracle_values)


def test_tc_lab_009_trace_rejects_client_replay_order_and_cross_session(
    lab_fixture: LabTemplate,
) -> None:
    """TC-LAB-009 [LAB-008, DOMAIN-INV-4]: only valid server HMAC trace is append-only."""
    session, raw = create_session(
        user_id=_user("owner@example.invalid").id,
        template_id=lab_fixture.id,
        idempotency_key=uuid.uuid7(),
    )
    exchange_launch_token(raw)
    behavior = session.defects.select_related("defect").first()
    assert behavior is not None
    payload: dict[str, object] = {
        "version": 1,
        "session_id": str(session.id),
        "seq": 1,
        "kind": "behavior_triggered",
        "timestamp": timezone.now().isoformat(),
        "nonce": uuid.uuid7().hex,
        "payload": {"behavior_key": behavior.defect.behavior_key},
    }
    endpoint = "/api/v1/internal/lab-trace"
    assert APIClient().post(endpoint, payload, format="json").status_code == 403
    signature = trace_signature(payload)
    accepted = APIClient().post(endpoint, payload, format="json", HTTP_X_LAB_SIGNATURE=signature)
    assert accepted.status_code == 202
    assert (
        APIClient()
        .post(endpoint, payload, format="json", HTTP_X_LAB_SIGNATURE=signature)
        .status_code
        == 403
    )
    assert LabTraceEvent.objects.filter(session=session).count() == 1


class _Cleaner(RuntimeCleaner):
    def __init__(self) -> None:
        self.destroyed: list[uuid.UUID] = []

    def destroy(self, session_id: uuid.UUID) -> None:
        self.destroyed.append(session_id)


def test_tc_lab_010_worker_death_is_reconciled_and_alerted(lab_fixture: LabTemplate) -> None:
    """TC-LAB-010 [LAB-010]: stale running cleanup is alerted and safely completed."""
    user = _user("owner@example.invalid")
    client = _client(user)
    created = _start(client, lab_fixture).json()
    exchange_launch_token(created["launch_token"])
    assert _post(client, f"/api/v1/lab-sessions/{created['id']}/finish").status_code == 200
    cleanup = LabCleanupRequest.objects.get(session_id=created["id"])
    cleanup.state = LabCleanupRequest.State.RUNNING
    cleanup.deadline_at = timezone.now() - timedelta(seconds=1)
    cleanup.save(update_fields=["state", "deadline_at", "updated_at"])
    assert reconcile_cleanup() == 1
    assert LabSecurityAlert.objects.filter(
        session_id=created["id"], kind="lab_cleanup_deadline_missed"
    ).exists()
    cleaner = _Cleaner()
    process_cleanup(cleanup.id, cleaner)
    assert cleaner.destroyed == [uuid.UUID(created["id"])]
    assert LabSession.objects.get(id=created["id"]).state == LabSession.State.DESTROYED
    process_cleanup(cleanup.id, cleaner)
    assert cleaner.destroyed == [uuid.UUID(created["id"])]


def test_tc_lab_011_platform_api_denies_lab_origin_cors(lab_fixture: LabTemplate) -> None:
    """TC-LAB-011 [LAB-008]: lab origin receives no credentialed CORS permission."""
    response = APIClient().options(
        "/api/v1/labs", HTTP_ORIGIN="http://lab.localhost", HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET"
    )
    assert response.get("Access-Control-Allow-Origin") is None
    assert response.get("Access-Control-Allow-Credentials") is None


def _seeded_session_with(code: str, template: LabTemplate) -> LabSession:
    user = _user(f"{code.casefold()}@example.invalid")
    with override_settings(LAB_ACTIVE_SESSION_LIMIT=100):
        for value in range(1, 100):
            session, _ = create_session(
                user_id=user.id,
                template_id=template.id,
                idempotency_key=uuid.UUID(int=value),
            )
            if session.defects.filter(defect__code=code).exists():
                return session
    raise AssertionError("seed case not found")


def test_tc_lab_seed_001_reproduces_rounding(lab_fixture: LabTemplate) -> None:
    """TC-LAB-SEED-001 [LAB-004, LAB-005, LD-01]."""
    params = _seeded_session_with("LD-01", lab_fixture).defects.get(defect__code="LD-01").params
    assert params["unit_price_minor"] in (125, 235, 995)


def test_tc_lab_seed_002_reproduces_negative_quantity(lab_fixture: LabTemplate) -> None:
    """TC-LAB-SEED-002 [LAB-004, LAB-005, LD-02]."""
    params = _seeded_session_with("LD-02", lab_fixture).defects.get(defect__code="LD-02").params
    assert params == {"minimum_quantity": 0}


def test_tc_lab_seed_004_reproduces_price_boundary(lab_fixture: LabTemplate) -> None:
    """TC-LAB-SEED-004 [LAB-004, LAB-005, LD-04]."""
    params = _seeded_session_with("LD-04", lab_fixture).defects.get(defect__code="LD-04").params
    assert params["boundary_price_minor"] in (2000, 5000, 10000)


def test_tc_lab_seed_006_reproduces_email_classes(lab_fixture: LabTemplate) -> None:
    """TC-LAB-SEED-006 [LAB-004, LAB-005, LD-06]."""
    params = _seeded_session_with("LD-06", lab_fixture).defects.get(defect__code="LD-06").params
    assert params["validation_variant"] in ("missing_tld", "plus_alias")


def test_tc_lab_seed_009_reproduces_object_access(lab_fixture: LabTemplate) -> None:
    """TC-LAB-SEED-009 [LAB-004, LAB-005, LD-09]."""
    params = _seeded_session_with("LD-09", lab_fixture).defects.get(defect__code="LD-09").params
    assert params == {"neighbor_offset": 1}


def test_owner_can_recover_and_finish_unopened_session(lab_fixture: LabTemplate) -> None:
    owner = _client(_user("lab-recovery-owner@example.invalid"))
    other = _client(_user("lab-recovery-other@example.invalid"))
    active = "/api/v1/me/lab-sessions/active"
    started = _start(owner, lab_fixture).json()
    assert other.get(active).json() == []
    response = owner.get(active)
    assert response["Cache-Control"] == "private, no-store"
    sessions = response.json()
    assert [item["id"] for item in sessions] == [started["id"]]
    assert "launch_token" not in sessions[0]
    assert _post(owner, f"/api/v1/lab-sessions/{started['id']}/finish").status_code == 200
    assert owner.get(active).json() == []
    assert _start(owner, lab_fixture).status_code == 201
