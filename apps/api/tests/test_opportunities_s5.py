import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from contexts.assessments.rubric import WEIGHTS
from contexts.jobs.api.serializers import JobContentSerializer
from contexts.jobs.models import Job, JobChange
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


def published_job(
    org: Organization,
    actor: uuid.UUID,
    title: str,
    skills: list[str],
    *,
    level: str = "intern",
    minimum_levels: dict[str, str] | None = None,
    policy: str = "open",
) -> Job:
    serializer = JobContentSerializer(
        data={
            "title": title,
            "level": level,
            "work_format": "remote",
            "employment": "internship",
            "application_policy": policy,
            "required_skill_levels": minimum_levels or {},
            "required_skills": skills,
            "languages": ["English"],
        }
    )
    serializer.is_valid(raise_exception=True)
    job = Job.objects.create(
        organization_id=org.id, state=Job.State.PUBLISHED, content=serializer.validated_data
    )
    JobChange.objects.create(
        job=job, revision=1, actor_user_id=actor, state=job.state, content=job.content
    )
    return job


def test_opportunity_map_orders_live_evidence_before_preferences(scenario: Scenario) -> None:
    accept_demo_trace(scenario)
    report = submit(scenario)
    review = assign(scenario, report, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, review, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{review}/finalize", {"confirmed": True}).status_code == 204
    )
    org = Organization.objects.create(name="Verified", is_verified=True)
    lower = published_job(org, scenario.staff.id, "Match with different level", ["bug-reporting"])
    tied = published_job(
        org, scenario.staff.id, "Match at preferred level", ["bug-reporting"], level="junior"
    )
    missing = published_job(
        org, scenario.staff.id, "Missing skill", ["api-postman"], level="junior"
    )
    future = published_job(org, scenario.staff.id, "Expired job", ["bug-reporting"])
    Job.objects.filter(pk=future.pk).update(closes_at=timezone.now() - timedelta(days=1))
    owner = _client(scenario.owner)
    response = owner.get(
        "/api/v1/me/opportunities?level=junior&work_format=remote&languages=english"
    )
    assert response.status_code == 200
    rows = response.json()
    assert [row["job"]["id"] for row in rows] == [str(tied.id), str(lower.id), str(missing.id)]
    assert rows[0]["confirmed"] == ["bug-reporting"]
    assert rows[0]["level_matches"] and rows[0]["format_matches"] and rows[0]["language_matches"]
    assert rows[2]["confirmed"] == [] and rows[2]["missing"] == ["api-postman"]


def test_contact_decisions_and_company_relevance(scenario: Scenario) -> None:
    actor, _, visibility = _profile(scenario.owner)
    org = Organization.objects.create(name="Verified", is_verified=True)
    other = Organization.objects.create(name="Other verified", is_verified=True)
    employer = _user("contact-employer@example.invalid")
    foreign = _user("contact-foreign@example.invalid")
    OrgMembership.objects.create(organization=org, user_id=employer.id, role="owner")
    OrgMembership.objects.create(organization=other, user_id=foreign.id, role="owner")
    company, outsider = _client(employer), _client(foreign)
    job = published_job(org, employer.id, "Junior QA", ["bug-reporting"])
    applied = _post(
        actor, f"/api/v1/jobs/{job.id}/apply", {"share_profile": True}, idempotency_key=uuid.uuid4()
    )
    assert applied.status_code == 201
    resource = f"/api/v1/applications/{applied.json()['id']}"
    path = f"{resource}/contact"
    inbox = "/api/v1/me/company-applications"
    assert company.get(inbox).json()[0]["relevance"]["missing"] == ["bug-reporting"]
    assert _post(outsider, path).status_code == 404
    assert _post(company, path).status_code == 204
    assert _post(company, path).status_code == 204
    assert company.get(inbox).json()[0]["contact_email"] is None
    assert _put(outsider, path, {"decision": "approved"}).status_code == 404
    assert _put(actor, path, {"decision": "approved"}).status_code == 204
    assert company.get(inbox).json()[0]["contact_email"] == scenario.owner.identity.email_normalized
    assert company.get(f"/api/v1/candidates/{visibility.public_id}").status_code == 404
    assert outsider.get(inbox).json() == []
    org.is_verified = False
    org.save(update_fields=["is_verified"])
    assert company.get(inbox).json() == []
    org.is_verified = True
    org.save(update_fields=["is_verified"])
    assert _put(actor, path, {"decision": "revoked"}).status_code == 204
    result = company.get(inbox).json()[0]
    assert result["contact_status"] == "revoked" and result["contact_email"] is None
    assert _put(actor, path, {"decision": "approved"}).status_code == 409
    another = published_job(org, employer.id, "Another QA role", [])
    applied = _post(
        actor,
        f"/api/v1/jobs/{another.id}/apply",
        {"share_profile": True},
        idempotency_key=uuid.uuid4(),
    )
    assert applied.status_code == 201
    path = f"/api/v1/applications/{applied.json()['id']}/contact"
    assert _post(company, path).status_code == 204
    assert _put(actor, path, {"decision": "declined"}).status_code == 204
    declined = company.get(inbox).json()[0]
    assert declined["contact_status"] == "declined" and declined["contact_email"] is None


def test_minimum_confirmed_level_controls_matching_and_application(scenario: Scenario) -> None:
    accept_demo_trace(scenario)
    report = submit(scenario)
    review = assign(scenario, report, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, review, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{review}/finalize", {"confirmed": True}).status_code == 204
    )
    org = Organization.objects.create(name="Verified", is_verified=True)
    beginner = published_job(
        org,
        scenario.staff.id,
        "Beginner",
        ["bug-reporting"],
        minimum_levels={"bug-reporting": "beginner"},
        policy="verified_required",
    )
    advanced = published_job(
        org,
        scenario.staff.id,
        "Advanced",
        ["bug-reporting"],
        minimum_levels={"bug-reporting": "advanced"},
        policy="verified_required",
    )
    owner = _client(scenario.owner)
    response = owner.get("/api/v1/me/opportunities")
    assert response.status_code == 200
    rows = {item["job"]["id"]: item for item in response.json()}
    assert rows[str(beginner.id)]["confirmed"] == ["bug-reporting"]
    assert rows[str(advanced.id)]["missing"] == ["bug-reporting"]
    assert rows[str(advanced.id)]["job"]["content"]["required_skill_levels"] == {
        "bug-reporting": "advanced",
    }
    for job, expected in ((beginner, 201), (advanced, 403)):
        assert (
            _post(
                owner,
                f"/api/v1/jobs/{job.id}/apply",
                {"share_profile": True},
                idempotency_key=uuid.uuid4(),
            ).status_code
            == expected
        )

    invalid = JobContentSerializer(
        data={
            **beginner.content,
            "required_skill_levels": {"api-postman": "beginner"},
        }
    )
    assert not invalid.is_valid()
    assert "required_skill_levels" in invalid.errors
