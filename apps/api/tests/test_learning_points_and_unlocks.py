import uuid
from types import SimpleNamespace

import pytest
from django.db import connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from rest_framework.test import APIClient

from contexts.assessments.rubric import WEIGHTS
from contexts.evidence.models import Evidence
from contexts.evidence.services import integrity_hash
from contexts.labs.models import LabDefect, LabTemplate, LabTemplateVersion
from contexts.platform.models import LearningPoint
from contexts.platform.points import award_review_points
from tests.test_assessments_s4 import Scenario, accept_demo_trace, assign, score, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_labs_s3 import _client, _post, _start, _user

pytestmark = pytest.mark.django_db(transaction=True)


def finish_report(scenario: Scenario) -> Evidence:
    accept_demo_trace(scenario)
    report = submit(scenario)
    assignment = assign(scenario, report, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    return Evidence.objects.get(subject_id=scenario.owner.id)


def training_template(
    difficulty: str, *, unlock_rule: dict[str, object] | None = None
) -> LabTemplate:
    template = LabTemplate.objects.create(slug=f"test-{difficulty}", title_key="lab.shop.title")
    version = LabTemplateVersion.objects.create(
        template=template,
        is_published=True,
        version="1.0.0",
        build="shop-lab@1.0.0-s3",
        difficulty=difficulty,
        skill_slug="bug-reporting",
        session_ttl_seconds=1800,
        reset_limit=2,
        defect_selection_count=1,
        unlock_rule=unlock_rule or {},
    )
    LabDefect.objects.create(
        template_version=version,
        code="PRACTICE-1",
        behavior_key="demo",
        oracle_id="synthetic-training",
        requirements_ref="SHOP-CART-PRICE-001",
    )
    return template


@override_settings(LAB_ACTIVE_SESSION_LIMIT=20)
def test_progress_backfill_and_platform_gate(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _client(scenario.owner)
    guest = APIClient()
    outsider = _client(scenario.outsider)
    progress = "/api/v1/me/learning-progress"
    history = "/api/v1/me/learning-points"
    intermediate = training_template("intermediate", unlock_rule={"minimum_level": 2})
    advanced = training_template("advanced")

    def catalog(client: APIClient) -> dict[str, dict[str, object]]:
        result = client.get("/api/v1/labs")
        assert result["Cache-Control"] == "private, no-store"
        return {row["slug"]: row for row in result.json()}

    assert not catalog(guest)["shop-lab"]["locked"]
    assert catalog(guest)[intermediate.slug]["locked"]
    assert catalog(owner)[advanced.slug]["unlock_rule"] == {
        "minimum_level": None,
        "skill_slug": "bug-reporting",
        "confirmed_level": "intermediate",
    }
    assert _start(owner, intermediate).json()["code"] == "lab_locked"
    proof = finish_report(scenario)
    assert owner.get(progress).json()["points"] == 35
    assert catalog(owner)[intermediate.slug]["locked"]  # The point threshold also applies.
    completed = _post(owner, progress, {"lesson": "requirements"}).json()
    assert completed["points"] == 45 and completed["level"] == 2
    assert _post(owner, progress, {"lesson": "requirements"}).json() == completed
    assert not catalog(owner)[intermediate.slug]["locked"]
    assert catalog(outsider)[intermediate.slug]["locked"]
    assert catalog(owner)[advanced.slug]["locked"]
    assert guest.get(history).status_code == 401
    assert outsider.get(history).json()["entries"] == []
    assert sorted(entry["points"] for entry in owner.get(history).json()["entries"]) == [10, 15, 20]
    assert owner.get(history, {"page": 2}).json()["entries"] == []

    # A new version of the same template shares the same reward source.
    template = scenario.session.template_version.template
    other = LabTemplateVersion.objects.create(
        template=template,
        version="2",
        build="demo-new",
        difficulty="advanced",
        session_ttl_seconds=1800,
        reset_limit=2,
    )
    award_review_points(scenario.owner.id, other.id, uuid.uuid4(), uuid.uuid4(), proof.issued_at)
    assert owner.get(progress).json()["points"] == 45

    db = connections["default"]
    try:
        MigrationExecutor(db).migrate([("qa_platform", "0001_initial")])
    finally:
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())
    assert owner.get(progress).json()["points"] == 45
    assert LearningPoint.objects.filter(user_id=scenario.owner.id).count() == 3

    key = uuid.uuid4()
    started = _start(owner, intermediate, key)
    assert started.status_code == 201
    with monkeypatch.context() as patch:
        patch.setattr(
            "contexts.evidence.selectors.timezone", SimpleNamespace(now=lambda: proof.valid_until)
        )
        assert catalog(owner)[intermediate.slug]["locked"]
        assert _start(owner, intermediate).json()["code"] == "lab_locked"
        assert _start(owner, intermediate, key).json()["id"] == started.json()["id"]
    assert (
        _post(
            _client(scenario.staff),
            f"/api/v1/admin/evidence/{proof.id}/revoke",
            {"reason": "policy_violation"},
        ).status_code
        == 204
    )
    assert _start(owner, intermediate).json()["code"] == "lab_locked"


def test_employer_proof_gives_neither_access_nor_backfilled_points(scenario: Scenario) -> None:
    owner = _client(scenario.owner)
    intermediate = training_template("intermediate")
    proof = finish_report(scenario)
    proof.issuer_type = "employer"
    proof.issuer_organization = uuid.uuid4()
    # Synthetic row for the employer issuer type introduced in A. E will own its issuance path.
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("ALTER TABLE evidence_evidence DISABLE TRIGGER evd_immutable")
        Evidence.objects.filter(pk=proof.pk).update(
            issuer_type=proof.issuer_type,
            issuer_organization=proof.issuer_organization,
            integrity_hash=integrity_hash(proof),
        )
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE evidence_evidence ENABLE TRIGGER evd_immutable")
    assert _start(owner, intermediate).json()["code"] == "lab_locked"
    db = connections["default"]
    try:
        MigrationExecutor(db).migrate([("qa_platform", "0002_learningpoint")])
    finally:
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())
    entries = owner.get("/api/v1/me/learning-points").json()["entries"]
    assert [(entry["event"], entry["points"]) for entry in entries] == [("report", 15)]


@override_settings(LEARNING_LEVEL_THRESHOLDS=(0, 10, 30))
def test_point_only_rule_and_configured_level_thresholds() -> None:
    candidate = _user("points-only@example.invalid")
    template = training_template("beginner", unlock_rule={"minimum_level": 2})
    client = _client(candidate)
    assert _start(client, template).json()["code"] == "lab_locked"
    result = _post(client, "/api/v1/me/learning-progress", {"lesson": "requirements"}).json()
    assert result["level"] == 2 and result["next_level_at"] == 30
    assert _start(client, template).status_code == 201
