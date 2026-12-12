import uuid

import pytest
from rest_framework.test import APIClient

from contexts.assessments.rubric import WEIGHTS
from contexts.jobs.models import ApplicationEvent, Job, JobChange
from contexts.orgs.models import Organization, OrgMembership
from tests.test_assessments_s4 import (
    Scenario,
    accept_demo_trace,
    assign,
    score,
    submit,
)
from tests.test_assessments_s4 import (
    scenario as scenario,
)
from tests.test_labs_s3 import _client, _post, _user
from tests.test_profiles_s2 import _profile, _put

pytestmark = pytest.mark.django_db(transaction=True)


def test_application_consent_status_and_organization_scope() -> None:
    org = Organization.objects.create(name="Verified company", is_verified=True)
    other = Organization.objects.create(name="Other company", is_verified=True)
    candidate, employer, outsider = map(
        _user,
        (
            "candidate-app@example.invalid",
            "employer-app@example.invalid",
            "other-app@example.invalid",
        ),
    )
    OrgMembership.objects.create(organization=org, user_id=employer.id, role="owner")
    OrgMembership.objects.create(organization=other, user_id=outsider.id, role="owner")
    applicant, profile, _ = _profile(candidate)
    profile.display_name = "Snapshot name"
    profile.save(update_fields=["display_name"])
    company = _client(employer)
    foreign = _client(outsider)
    job = Job.objects.create(
        organization_id=org.id,
        state=Job.State.PUBLISHED,
        content={
            "title": "Demo internship",
            "required_skills": ["bug-reporting"],
            "application_policy": "verified_required",
        },
    )
    path = f"/api/v1/jobs/{job.id}/apply"
    key = uuid.uuid4()
    data: dict[str, object] = {"cover_letter": "Demo cover letter", "share_profile": True}
    assert APIClient().post(path, data).status_code == 401
    assert (
        _post(applicant, path, {**data, "share_profile": False}, idempotency_key=key).status_code
        == 400
    )
    assert _post(applicant, path, data).status_code == 400
    assert _post(applicant, path, data, idempotency_key=key).status_code == 403
    job.content["application_policy"] = "open"
    job.save(update_fields=["content"])
    JobChange.objects.create(
        job=job,
        revision=job.revision,
        actor_user_id=employer.id,
        state=job.state,
        content=job.content,
    )
    first = _post(applicant, path, data, idempotency_key=key)
    assert first.status_code == 201
    assert _post(applicant, path, data, idempotency_key=key).json() == first.json()
    assert (
        _post(applicant, path, {**data, "cover_letter": "Changed"}, idempotency_key=key).status_code
        == 409
    )
    assert _post(applicant, path, data, idempotency_key=uuid.uuid4()).status_code == 409
    application_id = first.json()["id"]
    status = f"/api/v1/applications/{application_id}/status"
    inbox = "/api/v1/me/company-applications"
    assert foreign.get(inbox).json() == []
    assert _put(foreign, status, {"status": "screening", "version": 1}).status_code == 404
    assert _put(applicant, status, {"status": "screening", "version": 1}).status_code == 404
    assert _put(company, status, {"status": "offer", "version": 1}).status_code == 409
    assert _put(company, status, {"status": "screening", "version": 1}).status_code == 204
    assert _put(company, status, {"status": "shortlisted", "version": 1}).status_code == 409
    profile.display_name = "Updated name"
    profile.save(update_fields=["display_name"])
    item = company.get(inbox).json()[0]
    assert item["profile_snapshot"]["display_name"] == "Snapshot name"
    assert item["evidence_snapshot"] == []
    assert item["can_compare"] is True
    assert "contact_email" not in item["profile_snapshot"]
    assert [event["status"] for event in item["history"]] == ["submitted", "screening"]
    assert _post(applicant, path, data, idempotency_key=key).json() == first.json()
    assert _put(applicant, status, {"status": "withdrawn", "version": 2}).status_code == 204
    assert (
        ApplicationEvent.objects.get(application_id=application_id, version=3).actor_user_id
        == candidate.id
    )
    withdrawn = company.get(inbox).json()[0]
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["can_compare"] is False
    assert withdrawn["profile_snapshot"] == {}
    assert withdrawn["cover_letter"] == ""
    mine = applicant.get("/api/v1/me/applications").json()[0]
    assert [event["status"] for event in mine["history"]] == ["submitted", "screening", "withdrawn"]
    assert mine["allowed_statuses"] == []
    assert mine["can_compare"] is False
    assert _post(applicant, path, data, idempotency_key=uuid.uuid4()).status_code == 201
    candidate.is_active = False
    candidate.save(update_fields=["is_active"])
    assert all(not entry["can_compare"] for entry in company.get(inbox).json())


def test_verified_application_copies_active_evidence(scenario: Scenario) -> None:
    accept_demo_trace(scenario)
    report_id = submit(scenario)
    assignment = assign(scenario, report_id, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    org = Organization.objects.create(name="Verified company", is_verified=True)
    OrgMembership.objects.create(organization=org, user_id=scenario.outsider.id, role="owner")
    job = Job.objects.create(
        organization_id=org.id,
        state=Job.State.PUBLISHED,
        content={
            "title": "Evidence required",
            "required_skills": ["bug-reporting"],
            "application_policy": "verified_required",
        },
    )
    applicant = _client(scenario.owner)
    assert (
        _post(
            applicant,
            f"/api/v1/jobs/{job.id}/apply",
            {"share_profile": True},
            idempotency_key=uuid.uuid4(),
        ).status_code
        == 201
    )
    item = _client(scenario.outsider).get("/api/v1/me/company-applications").json()[0]
    assert [entry["skill_slug"] for entry in item["evidence_snapshot"]] == ["bug-reporting"]
    assert set(item["evidence_snapshot"][0]) == {
        "id",
        "skill_slug",
        "issuer",
        "issuer_type",
        "confirmed_level",
        "issued_at",
        "valid_until",
    }
    assert item["evidence_snapshot"][0]["confirmed_level"] == "beginner"
    assert item["evidence_snapshot"][0]["issuer_type"] == "platform"
