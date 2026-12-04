import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.assessments import services as assessments
from contexts.assessments.rubric import WEIGHTS
from contexts.evidence.models import Evidence
from contexts.labs.models import LabDefect, LabTemplate, LabTemplateVersion
from contexts.labs.services import create_session
from contexts.platform.models import LearningPoint
from contexts.platform.points import award_review_points
from tests.test_assessments_s4 import Scenario, accept_demo_trace, assign, score, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_employer_tasks import issue_fixture_employer_evidence, organization_with_owner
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


@override_settings(LAB_ACTIVE_SESSION_LIMIT=3)
def test_demo_refund_lab_opens_after_review_and_level_two(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    call_command("seed_shop_lab", verbosity=0)
    call_command("seed_shop_lab", verbosity=0)
    beginner = LabTemplate.objects.get(slug="booking-lab")
    refunds = LabTemplate.objects.get(slug="booking-refunds-lab")
    owner = _client(scenario.owner)
    assert _start(owner, refunds).json()["code"] == "lab_locked"

    session, _ = create_session(
        user_id=scenario.owner.id, template_id=beginner.id, idempotency_key=uuid.uuid4()
    )
    scenario.session = session
    defect = session.defects.get().defect
    scenario.report.update(
        build=f"{session.template_version.build}-{session.seed}",
        area=defect.grading_policy["area"],
        requirement=defect.requirements_ref,
    )
    proof = finish_report(scenario)
    assert proof.skill_slug == "requirements-analysis"
    assert proof.confirmed_level == "beginner"
    assert _start(owner, refunds).json()["code"] == "lab_locked"

    progress = _post(owner, "/api/v1/me/learning-progress", {"lesson": "requirements"}).json()
    assert progress["level"] == 2
    assert _start(_client(scenario.outsider), refunds).json()["code"] == "lab_locked"
    session, _ = create_session(
        user_id=scenario.owner.id, template_id=refunds.id, idempotency_key=uuid.uuid4()
    )
    scenario.session = session
    defect = session.defects.get().defect
    scenario.report.update(
        build=f"{session.template_version.build}-{session.seed}",
        requirement=defect.requirements_ref,
    )
    accept_demo_trace(scenario)
    created = _post(owner, scenario.session_url, scenario.report, idempotency_key=uuid.uuid4())
    assert created.status_code == 201
    report = created.json()["id"]
    submit_url = f"/api/v1/submissions/{report}/submit"
    assert _post(owner, submit_url, {"version": 1}).json()["code"] == "quota_exceeded"

    after_cooldown = timezone.now() + timedelta(hours=25)
    monkeypatch.setattr(assessments, "timezone", SimpleNamespace(now=lambda: after_cooldown))
    assert _post(owner, submit_url, {"version": 1}).status_code == 200
    assert assign(scenario, report, scenario.reviewer)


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
    organization, employer = organization_with_owner("Task-only issuer")
    issue_fixture_employer_evidence(employer, organization, scenario.owner)
    assert _start(owner, intermediate).json()["code"] == "lab_locked"
    db = connections["default"]
    try:
        MigrationExecutor(db).migrate([("qa_platform", "0002_learningpoint")])
    finally:
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())
    entries = owner.get("/api/v1/me/learning-points").json()["entries"]
    assert entries == []


@override_settings(LEARNING_LEVEL_THRESHOLDS=(0, 10, 30))
def test_point_only_rule_and_configured_level_thresholds() -> None:
    candidate = _user("points-only@example.invalid")
    template = training_template("beginner", unlock_rule={"minimum_level": 2})
    client = _client(candidate)
    assert _start(client, template).json()["code"] == "lab_locked"
    result = _post(client, "/api/v1/me/learning-progress", {"lesson": "requirements"}).json()
    assert result["level"] == 2 and result["next_level_at"] == 30
    assert _start(client, template).status_code == 201
