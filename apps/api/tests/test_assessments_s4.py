import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.assessments.errors import AssessmentError
from contexts.assessments.models import Assessment, RubricVersion, Submission, SubmissionVersion
from contexts.assessments.rubric import RUBRIC, WEIGHTS, needs_second_review, score_band
from contexts.assessments.selectors import export_data
from contexts.assessments.services import create_submission, finalize_review
from contexts.evidence import selectors as evidence_selectors
from contexts.evidence.models import Evidence, EvidenceRevocation
from contexts.evidence.services import integrity_valid
from contexts.identity.models import StaffAssignment, User
from contexts.labs.models import LabSession, LabTemplate, LabTraceEvent
from contexts.labs.services import create_session
from contexts.notifications.models import NotificationDelivery, OutboxEvent
from contexts.orgs.models import Organization, OrgMembership
from tests.test_labs_s3 import _client, _post, _user

pytestmark = pytest.mark.django_db(transaction=True)


@dataclass
class Scenario:
    owner: User
    staff: User
    reviewer: User
    second: User
    outsider: User
    session: LabSession
    report: dict[str, object]

    @property
    def session_url(self) -> str:
        return f"/api/v1/lab-sessions/{self.session.id}/submissions"


@pytest.fixture
def scenario() -> Scenario:
    call_command(
        "loaddata", "fixtures/demo/labs_s3.json", "fixtures/demo/taxonomy_s2.json", verbosity=0
    )
    RubricVersion.objects.get_or_create(
        code=RUBRIC, defaults={"weights": WEIGHTS, "is_published": True}
    )
    owner = _user("owner-s4@example.invalid")
    staff = _user("staff-s4@example.invalid")
    StaffAssignment.objects.create(user=staff)
    reviewer = _user("reviewer-s4@example.invalid")
    second = _user("second-s4@example.invalid")
    outsider = _user("outsider-s4@example.invalid")
    session, _ = create_session(
        user_id=owner.id,
        template_id=LabTemplate.objects.get(slug="shop-lab").id,
        idempotency_key=uuid.uuid4(),
    )
    choice = session.defects.select_related("defect").first()
    assert choice is not None
    report = {
        "title": "Demo scenario diverges from the requirement",
        "severity": "medium",
        "environment": "Demo browser",
        "preconditions": "Demo session",
        "build": f"{session.template_version.build}-{session.seed}",
        "steps": ["Observe demo behavior."],
        "expected": "The requirement is met.",
        "actual": "The requirement is unmet.",
        "evidence_refs": [],
        "impact": "Demo impact",
        "reproducibility": "always",
        "area": choice.defect.grading_policy["area"],
        "requirement": choice.defect.requirements_ref,
    }
    return Scenario(owner, staff, reviewer, second, outsider, session, report)


def accept_demo_trace(scenario: Scenario) -> None:
    choice = scenario.session.defects.select_related("defect").first()
    assert choice is not None
    LabTraceEvent.objects.create(
        session=scenario.session,
        seq=1,
        kind="behavior_triggered",
        payload={"behavior_key": choice.defect.behavior_key},
        emitted_at=timezone.now(),
        nonce=uuid.uuid4().hex,
        signature="0" * 64,
    )
    LabSession.objects.filter(pk=scenario.session.pk).update(last_trace_seq=1)


def submit(scenario: Scenario) -> str:
    owner = _client(scenario.owner)
    created = _post(owner, scenario.session_url, scenario.report, idempotency_key=uuid.uuid4())
    assert created.status_code == 201
    report_id: str = created.json()["id"]
    response = _post(owner, f"/api/v1/submissions/{report_id}/submit", {"version": 1})
    assert response.status_code == 200
    return report_id


def assign(scenario: Scenario, report_id: str, reviewer: User) -> str:
    response = _post(
        _client(scenario.staff),
        f"/api/v1/admin/submissions/{report_id}/assign",
        {"reviewer_id": str(reviewer.id)},
    )
    assert response.status_code == 201
    assignment_id: str = response.json()["id"]
    return assignment_id


def score(client: APIClient, assignment: str, criteria: dict[str, int]) -> None:
    response = _post(
        client,
        f"/api/v1/review/{assignment}/scores",
        {"criteria": criteria, "notes": "Demo review."},
    )
    assert response.status_code == 204


def test_tc_sub_002_retry_and_concurrency(scenario: Scenario) -> None:
    """TC-SUB-002 [LAB-006]: matching requests create one report and preserve history."""
    key = uuid.uuid4()

    def request() -> uuid.UUID:
        try:
            return create_submission(scenario.owner.id, scenario.session.id, key, scenario.report)[
                0
            ].id
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: request(), range(2)))
    assert ids[0] == ids[1]
    assert Submission.objects.count() == 1
    owner = _client(scenario.owner)
    changed = _post(
        owner, scenario.session_url, {**scenario.report, "title": "Changed"}, idempotency_key=key
    )
    assert changed.status_code == 422
    assert changed.json()["code"] == "idempotency_mismatch"
    with pytest.raises(IntegrityError), transaction.atomic():
        SubmissionVersion.objects.filter(submission_id=ids[0]).update(number=2)


def test_tc_asm_004_blind_queue_and_reviewer_distinct(scenario: Scenario) -> None:
    """TC-ASM-004 [ASM-004, DOMAIN-INV-3]: no self-review or access by foreign users."""
    report_id = submit(scenario)
    staff = _client(scenario.staff)
    assignment_url = f"/api/v1/admin/submissions/{report_id}/assign"
    assert _post(staff, assignment_url, {"reviewer_id": str(scenario.owner.id)}).status_code == 409
    assignment = assign(scenario, report_id, scenario.reviewer)
    org = Organization.objects.create(name="Demo foreign organization")
    OrgMembership.objects.create(organization=org, user_id=scenario.outsider.id, role="owner")
    foreign = _client(scenario.outsider)
    assert foreign.get(scenario.session_url).status_code == 404
    assert foreign.get("/api/v1/admin/review/queue").status_code == 403
    assert foreign.get("/api/v1/review/queue").json() == []
    assert foreign.get(f"/api/v1/submissions/{report_id}").status_code == 404
    assert APIClient().get(f"/api/v1/submissions/{report_id}").status_code == 401
    assert (
        _post(
            foreign,
            f"/api/v1/review/{assignment}/scores",
            {
                "criteria": WEIGHTS,
                "notes": "Demo review.",
            },
        ).status_code
        == 404
    )
    reviewer = _client(scenario.reviewer)
    queue = reviewer.get("/api/v1/review/queue").json()
    assert len(queue) == 1
    assert set(queue[0]) == {
        "id",
        "stage",
        "report",
        "rubric",
        "weights",
        "suggested_score",
        "trace_supported",
        "similarity",
        "scored",
        "appeal_reason",
    }
    assert queue[0]["similarity"] is None
    assert str(scenario.owner.id) not in str(queue)
    assert scenario.owner.identity.email_normalized not in str(queue)
    assert not queue[0]["trace_supported"]


def test_tc_asm_002_trace_gate_remains_human_controlled(scenario: Scenario) -> None:
    """TC-ASM-002 [LAB-007, ASM-002, ASM-005]: a high score cannot bypass missing trace."""
    report_id = submit(scenario)
    first = assign(scenario, report_id, scenario.reviewer)
    first_client = _client(scenario.reviewer)
    score(first_client, first, WEIGHTS)
    data: dict[str, object] = {"confirmed": True, "return_for_revision": False}
    assert _post(first_client, f"/api/v1/review/{first}/finalize", data).status_code == 204
    assert Assessment.objects.count() == 0
    staff_queue = "/api/v1/admin/review/queue"
    staff = _client(scenario.staff)
    assert staff.get(staff_queue).json() == [{"id": report_id, "state": "second_review"}]
    second = assign(scenario, report_id, scenario.second)
    assert staff.get(staff_queue).json() == []
    second_client = _client(scenario.second)
    score(second_client, second, WEIGHTS)
    rejected = _post(second_client, f"/api/v1/review/{second}/finalize", data)
    assert rejected.status_code == 422
    assert rejected.json()["code"] == "gate_not_reproduced"
    assert not Evidence.objects.exists()
    assert (
        _post(
            second_client,
            f"/api/v1/review/{second}/finalize",
            {
                "confirmed": False,
                "return_for_revision": True,
            },
        ).status_code
        == 204
    )
    assert Assessment.objects.get().verdict == "needs_revision"
    with pytest.raises(IntegrityError), transaction.atomic():
        Assessment.objects.update(verdict="pass")


def test_tc_evd_005_issue_verify_revoke_and_appeal(scenario: Scenario) -> None:
    """TC-EVD-005 [ASM-006, EVD-001..006, DOMAIN-INV-1/2]: verify exposes minimal evidence."""
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    first = assign(scenario, report_id, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, first, {**WEIGHTS, "reproduction": 10})
    path = f"/api/v1/review/{first}/finalize"

    def finalize() -> str:
        try:
            finalize_review(scenario.reviewer.id, uuid.UUID(first), True, False)
            return "finalized"
        except AssessmentError as exc:
            return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: finalize(), range(2))) == [
            "finalized",
            "invalid_transition",
        ]
    assert _post(reviewer, path, {"confirmed": True}).status_code == 409
    assert (
        NotificationDelivery.objects.get(event__kind="assessment.finalized").recipient_id
        == scenario.owner.id
    )
    evidence = Evidence.objects.get()
    assert integrity_valid(evidence)
    assert evidence.score == 85
    assert evidence.issued_at + timedelta(days=365) <= evidence.valid_until
    assert OutboxEvent.objects.filter(kind="evidence.issued", aggregate_id=evidence.id).count() == 1
    exported = _client(scenario.owner).get("/api/v1/me/data-export").json()
    assert exported["lab_sessions"][0]["id"] == str(scenario.session.id)
    assert exported["submissions"][0]["id"] == report_id
    assert exported["submission_versions"][0]["report"]["title"] == scenario.report["title"]
    assert exported["results"][0]["score__total"] == 85
    assert exported["evidence"][0]["id"] == str(evidence.id)
    untouched = _client(scenario.outsider).get("/api/v1/me/data-export").json()
    assert not untouched["lab_sessions"] and not untouched["submissions"]
    assert not untouched["submission_versions"] and not untouched["results"]
    assert not untouched["evidence"]
    public = APIClient()
    url = f"/api/v1/verify/{evidence.id}"
    assert public.get(url).status_code == 404
    owner = _client(scenario.owner)
    publish = f"/api/v1/me/evidence/{evidence.id}/visibility"
    foreign = _client(scenario.outsider)
    assert (
        foreign.put(
            publish,
            {"published": True},
            format="json",
            HTTP_X_CSRFTOKEN=foreign.cookies["csrftoken"].value,
        ).status_code
        == 404
    )
    assert (
        owner.put(
            publish,
            {"published": True},
            format="json",
            HTTP_X_CSRFTOKEN=owner.cookies["csrftoken"].value,
        ).status_code
        == 204
    )
    result = public.get(url)
    assert result.status_code == 200
    assert set(result.json()) == {
        "skill",
        "training_lab",
        "issuer",
        "issued_at",
        "valid_until",
        "status",
        "confirmed_level",
        "issuer_type",
        "issuer_organization",
        "issuer_organization_name",
        "employer_task_title",
    }
    assert result.json()["training_lab"] == "shop-lab"
    assert result.json()["confirmed_level"] == "beginner"
    assert result.json()["issuer_type"] == "platform"
    assert result.json()["issuer_organization_name"] is None
    assert result.json()["status"] == "active"
    assert foreign.get(url).json() == result.json()
    assert result["Cache-Control"] == "private, no-store"
    verified = owner.get("/api/v1/me/passport").json()["verified"][0]
    assert verified["slug"] == "bug-reporting"
    assert verified["platform_level"] == "beginner"
    assert verified["employer_level"] is None
    revoke_url = f"/api/v1/admin/evidence/{evidence.id}/revoke"
    assert _post(foreign, revoke_url, {"reason": "integrity_issue"}).status_code == 403
    staff = _client(scenario.staff)
    for _ in range(2):
        assert _post(staff, revoke_url, {"reason": "integrity_issue"}).status_code == 204
    assert EvidenceRevocation.objects.count() == 1
    assert public.get(url).json()["status"] == "revoked"
    assert owner.get("/api/v1/me/passport").json()["verified"] == []
    with pytest.raises(IntegrityError), transaction.atomic():
        Evidence.objects.filter(pk=evidence.pk).update(score=99)
    appeal = f"/api/v1/submissions/{report_id}/appeal"
    assert _post(owner, appeal, {"reason": "Please reconsider the demo result."}).status_code == 200
    assert _post(owner, appeal, {"reason": "Again"}).status_code == 409
    appeal_id = assign(scenario, report_id, scenario.second)
    second = _client(scenario.second)
    score(second, appeal_id, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(
            second,
            f"/api/v1/review/{appeal_id}/finalize",
            {
                "confirmed": True,
                "return_for_revision": True,
            },
        ).status_code
        == 204
    )
    assert Assessment.objects.get(supersedes__isnull=False).supersedes_id == evidence.assessment_id
    assert Evidence.objects.count() == 1


def test_tc_asm_001_rubric_boundaries() -> None:
    """TC-ASM-001 [ASM-001, ASM-003, ASM-005]: bands and review thresholds."""
    assert sum(WEIGHTS.values()) == 100
    assert [score_band(value) for value in (59, 60, 74, 75, 89, 90)] == [
        "fail",
        "needs_revision",
        "needs_revision",
        "pass",
        "pass",
        "excellent",
    ]
    assert [needs_second_review(value, value) for value in (69, 70, 79, 80)] == [
        False,
        True,
        True,
        False,
    ]
    assert not needs_second_review(85, 70)
    assert needs_second_review(85, 69)


def test_tc_sub_001_versions_and_quota(scenario: Scenario) -> None:
    """TC-SUB-001 [LAB-006, ASM-003]: revisions keep their history and use the retry quota."""
    owner = _client(scenario.owner)
    incomplete = dict(scenario.report)
    incomplete.pop("expected")
    response = _post(owner, scenario.session_url, incomplete, idempotency_key=uuid.uuid4())
    assert response.status_code == 422
    report_id = submit(scenario)
    drafts = _post(owner, scenario.session_url, scenario.report, idempotency_key=uuid.uuid4())
    assert drafts.status_code == 201
    draft = drafts.json()["id"]
    path = f"/api/v1/submissions/{draft}"
    csrf = owner.cookies["csrftoken"].value
    changed = owner.patch(
        path, {"title": "Demo revision"}, format="json", HTTP_X_CSRFTOKEN=csrf, HTTP_IF_MATCH='"1"'
    )
    assert changed.status_code == 200
    assert changed["ETag"] == '"2"'
    stale = owner.patch(
        path, {"title": "Stale draft"}, format="json", HTTP_X_CSRFTOKEN=csrf, HTTP_IF_MATCH='"1"'
    )
    assert stale.status_code == 409
    assert SubmissionVersion.objects.get(submission_id=draft, number=1).payload == scenario.report
    assert _post(owner, f"{path}/submit", {"version": 1}).status_code == 409
    assert _post(owner, f"{path}/submit", {"version": 2}).status_code == 403
    assert owner.get(f"/api/v1/submissions/{report_id}").json()["attempt_remaining"] == 2


def test_tc_evd_003_expiry_and_hash(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> None:
    """TC-EVD-003 [EVD-002, EVD-003]: expiry removes a confirmation from active coverage."""
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    assignment = assign(scenario, report_id, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    record = Evidence.objects.get()
    owner = _client(scenario.owner)
    visible = owner.put(
        f"/api/v1/me/evidence/{record.id}/visibility",
        {"published": True},
        format="json",
        HTTP_X_CSRFTOKEN=owner.cookies["csrftoken"].value,
    )
    assert visible.status_code == 204
    record.confirmed_level = "advanced"
    assert not integrity_valid(record)
    record.refresh_from_db()
    assert integrity_valid(record)
    with monkeypatch.context() as clock:
        clock.setattr("contexts.evidence.selectors.timezone.now", lambda: record.valid_until)
        assert APIClient().get(f"/api/v1/verify/{record.id}").json()["status"] == "expired"


def test_tc_s4_access_001_report_and_review_boundaries(scenario: Scenario) -> None:
    """TC-S4-ACCESS-001 [LAB-006, ASM-004, ASM-006]: roles and ownership apply on every action."""
    report_id = submit(scenario)
    assignment_id = assign(scenario, report_id, scenario.reviewer)
    org = Organization.objects.create(name="Demo organization unrelated to the report")
    OrgMembership.objects.create(organization=org, user_id=scenario.outsider.id, role="owner")
    report_url = f"/api/v1/submissions/{report_id}"
    review_url = f"/api/v1/review/{assignment_id}"
    reads = ("/api/v1/me/submissions", scenario.session_url, report_url, "/api/v1/review/queue")
    writes: list[tuple[str, dict[str, object]]] = [
        (f"{report_url}/submit", {"version": 1}),
        (f"{report_url}/appeal", {"reason": "Demo appeal"}),
        (f"{review_url}/scores", {"criteria": WEIGHTS, "notes": "Demo review"}),
        (f"{review_url}/finalize", {"confirmed": True}),
        (f"/api/v1/admin/submissions/{report_id}/assign", {"reviewer_id": str(scenario.second.id)}),
    ]
    anonymous = APIClient()
    for url in reads:
        assert anonymous.get(url).status_code == 401
    for url, body in writes:
        assert anonymous.post(url, body, format="json").status_code == 401

    for actor in (scenario.second, scenario.outsider):
        foreign = _client(actor)
        assert foreign.get(reads[0]).json() == []
        assert foreign.get(reads[1]).status_code == 404
        assert foreign.get(reads[2]).status_code == 404
        assert foreign.get(reads[3]).json() == []
        assert (
            _post(
                foreign, scenario.session_url, scenario.report, idempotency_key=uuid.uuid4()
            ).status_code
            == 404
        )
        csrf = foreign.cookies["csrftoken"].value
        assert (
            foreign.patch(
                report_url,
                {"title": "Demo change"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
                HTTP_IF_MATCH='"1"',
            ).status_code
            == 404
        )
        for url, body in writes[:-1]:
            assert _post(foreign, url, body).status_code == 404
        assert _post(foreign, *writes[-1]).status_code == 403


@pytest.mark.parametrize(
    ("slug", "skill"),
    [("booking-lab", "requirements-analysis"), ("orders-lab", "test-design")],
)
def test_practice_lab_review_issues_the_configured_skill(
    scenario: Scenario, slug: str, skill: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    call_command("seed_shop_lab", verbosity=0)
    template = LabTemplate.objects.get(slug=slug)
    session, _ = create_session(
        user_id=scenario.reviewer.id, template_id=template.id, idempotency_key=uuid.uuid4()
    )
    choice = session.defects.select_related("defect").get()
    scenario.owner, scenario.reviewer = scenario.reviewer, scenario.outsider
    scenario.session = session
    scenario.report.update(
        build=f"{session.template_version.build}-{session.seed}",
        area=choice.defect.grading_policy["area"],
        requirement=choice.defect.requirements_ref,
    )
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    assignment = assign(scenario, report_id, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    owner = _client(scenario.owner)
    passport = owner.get("/api/v1/me/passport").json()
    assert [item["slug"] for item in passport["verified"]] == [skill]

    # TC-EVD-008: a private source always identifies the original reviewed version.
    evidence = Evidence.objects.get(subject_id=scenario.owner.id)
    source_url = f"/api/v1/me/evidence/{evidence.id}/source"
    assert passport["evidence"][0]["source_available"] is (slug == "booking-lab")
    if slug != "booking-lab":
        assert owner.get(source_url).status_code == 404
        return
    assert evidence.assessment_id is not None
    original = Assessment.objects.get(pk=evidence.assessment_id)
    source = owner.get(source_url)
    assert source.status_code == 200
    assert source["Cache-Control"] == "private, no-store"
    payload = source.json()
    assert payload == {
        "mission": slug,
        "template_version": session.template_version.version,
        "report_version": 1,
        "reviewed_at": original.finalized_at.isoformat().replace("+00:00", "Z"),
        "rubric_version": evidence.rubric_version,
    }
    csrf = owner.cookies["csrftoken"].value
    assert (
        owner.put(
            f"/api/v1/me/evidence/{evidence.id}/visibility",
            {"published": True},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        ).status_code
        == 204
    )
    public = APIClient()
    assert public.get(source_url).status_code == 401
    for other in (scenario.reviewer, scenario.second, scenario.staff):
        assert _client(other).get(source_url).status_code == 404
    verified = public.get(f"/api/v1/verify/{evidence.id}").json()
    assert "source_available" not in verified and "report_version" not in verified
    assert (
        "source_available"
        not in evidence_selectors.passport_evidence(scenario.owner.id, owner=True)[0]
    )
    assert (
        "source_available"
        not in evidence_selectors.passport_evidence(scenario.owner.id, owner=False)[0]
    )
    assert owner.get(source_url).json() == payload
    assert (
        _post(
            _client(scenario.staff),
            f"/api/v1/admin/evidence/{evidence.id}/revoke",
            {"reason": "assessment_error"},
        ).status_code
        == 204
    )
    assert owner.get(source_url).json() == payload
    with monkeypatch.context() as patch:
        patch.setattr(evidence_selectors, "passed_review_origin", lambda **_: None)
        assert owner.get(source_url).status_code == 404
    monkeypatch.setattr(evidence_selectors, "integrity_valid", lambda _: False)
    assert owner.get(source_url).status_code == 404


@pytest.mark.parametrize(
    ("slug", "criterion"),
    [
        ("booking-lab", "expected_actual"),
        ("booking-lab", None),
        ("orders-lab", "reproduction"),
        ("orders-lab", None),
    ],
)
def test_guidance_follows_reviewed_version(
    scenario: Scenario, slug: str, criterion: str | None
) -> None:
    """TC-ASM-009 / TC-ASM-011: an owner sees persisted guidance for the reviewed version."""
    call_command("seed_shop_lab", verbosity=0)
    scenario.owner, scenario.reviewer = scenario.reviewer, scenario.outsider
    scenario.session, _ = create_session(
        user_id=scenario.owner.id,
        template_id=LabTemplate.objects.get(slug=slug).id,
        idempotency_key=uuid.uuid4(),
    )
    choice = scenario.session.defects.select_related("defect").get()
    scenario.report.update(
        build=f"{scenario.session.template_version.build}-{scenario.session.seed}",
        area=choice.defect.grading_policy["area"],
        requirement=choice.defect.requirements_ref,
    )
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    assignment = assign(scenario, report_id, scenario.reviewer)
    owner = _client(scenario.owner)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    path = f"/api/v1/submissions/{report_id}"
    finalize = f"/api/v1/review/{assignment}/finalize"
    invalid = {"confirmed": True, "return_for_revision": True, "revision_criterion": "unknown"}
    assert _post(reviewer, finalize, invalid).status_code == 422
    data: dict[str, object] = {"confirmed": True, "return_for_revision": True}
    if criterion is not None:
        data["revision_criterion"] = criterion
        assert _post(reviewer, finalize, {**data, "return_for_revision": False}).status_code == 422
    assert _post(_client(scenario.second), finalize, data).status_code == 404
    assert _post(reviewer, finalize, data).status_code == 204
    before = owner.get(path).json()
    guidance = (
        {
            "criterion": criterion,
            "reviewed_version": 1,
            "notes": before["result"]["notes"],
        }
        if criterion
        else None
    )
    assert before["revision_guidance"] == guidance
    assert _client(scenario.second).get(path).status_code == 404
    assert not Evidence.objects.filter(subject_id=scenario.owner.id).exists()
    csrf = owner.cookies["csrftoken"].value
    saved = owner.patch(
        path,
        {"title": "A revised practice report"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf,
        HTTP_IF_MATCH='"1"',
    )
    assert saved.status_code == 200
    assert saved.json()["version"] == 2
    assert saved.json()["revision_guidance"] == guidance
    assert saved.json()["revision_feedback"] == before["result"]["notes"]
    result = Assessment.objects.get()
    assert result.version.number == 1 and result.revision_criterion == (criterion or "")
    exported = export_data(scenario.owner.id)["results"]
    assert isinstance(exported, list) and exported[0]["revision_criterion"] == (criterion or "")

    # TC-ASM-010: historical results stay attached to their version and private to the owner.
    history_url = f"{path}/versions"
    listing = owner.get(history_url)
    assert listing.status_code == 200
    assert listing["Cache-Control"] == "private, no-store"
    versions = listing.json()["versions"]
    assert [(item["number"], item["verdict"]) for item in versions] == [
        (2, None),
        (1, "needs_revision"),
    ]
    assert versions[0]["submitted_at"] is None and versions[1]["submitted_at"]
    assert set(versions[1]) == {"number", "created_at", "submitted_at", "reviewed_at", "verdict"}
    old = owner.get(f"{history_url}/1").json()
    assert old["notes"] == before["result"]["notes"]
    assert old["report"]["title"] == scenario.report["title"]
    assert set(old["report"]) == {
        "title",
        "environment",
        "preconditions",
        "steps",
        "expected",
        "actual",
        "impact",
    }
    assert owner.get(f"{history_url}/2").json()["report"]["title"] == "A revised practice report"
    assert owner.get(f"{history_url}/3").status_code == 404
    assert owner.get(f"{history_url}?before=-1").status_code == 422
    for route in (history_url, f"{history_url}/1"):
        assert APIClient().get(route).status_code == 401
        for actor in (scenario.reviewer, scenario.second, scenario.staff):
            assert _client(actor).get(route).status_code == 404

    SubmissionVersion.objects.bulk_create(
        [
            SubmissionVersion(
                submission_id=uuid.UUID(report_id), number=number, payload=scenario.report
            )
            for number in range(3, 23)
        ]
    )
    page = owner.get(history_url).json()
    assert [item["number"] for item in page["versions"]] == list(range(22, 2, -1))
    assert page["next_before"] == 3
    older = owner.get(f"{history_url}?before=3").json()
    assert [item["number"] for item in older["versions"]] == [2, 1]
    assert older["next_before"] is None


def test_evidence_level_migration_round_trip_preserves_verification(scenario: Scenario) -> None:
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    assignment = assign(scenario, report_id, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    evidence = Evidence.objects.get()
    original_hash = evidence.integrity_hash
    connection = connections["default"]
    previous = [("evidence", "0003_lab_skill_issuance")]
    try:
        executor = MigrationExecutor(connection)
        executor.migrate(previous)
        old_apps = executor.loader.project_state(previous).apps
        legacy = old_apps.get_model("evidence", "Evidence").objects.get(pk=evidence.pk)
        assert legacy.integrity_hash != original_hash
        assert legacy.score == evidence.score
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    evidence.refresh_from_db()
    assert evidence.integrity_hash == original_hash
    assert integrity_valid(evidence)
    assert evidence.confirmed_level == "beginner"
    assert evidence.issuer_type == "platform"
