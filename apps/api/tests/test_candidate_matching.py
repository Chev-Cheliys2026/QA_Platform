import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from contexts.assessments.rubric import WEIGHTS
from contexts.audit.models import AuditEntry
from contexts.evidence.models import Evidence
from contexts.evidence.services import integrity_hash
from contexts.identity.models import User
from contexts.labs.services import create_session
from contexts.orgs.models import Organization, OrgMembership
from contexts.profiles.models import ProfileVisibility
from tests.test_assessments_s4 import Scenario, accept_demo_trace, assign, score, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_labs_s3 import _client, _post, _user
from tests.test_opportunities_s5 import published_job
from tests.test_profiles_s2 import _profile, _put

pytestmark = pytest.mark.django_db(transaction=True)


def profile_for(user: User, mode: str) -> ProfileVisibility:
    client, _, visibility = _profile(user)
    assert _put(client, "/api/v1/me/visibility", {"mode": mode}).status_code == 200
    visibility.refresh_from_db()
    return visibility


def issue_published(scenario: Scenario) -> Evidence:
    accept_demo_trace(scenario)
    report = submit(scenario)
    assignment = assign(scenario, report, scenario.reviewer)
    reviewer = _client(scenario.reviewer)
    score(reviewer, assignment, {**WEIGHTS, "reproduction": 10})
    assert (
        _post(reviewer, f"/api/v1/review/{assignment}/finalize", {"confirmed": True}).status_code
        == 204
    )
    record = Evidence.objects.get(subject_id=scenario.owner.id)
    url = f"/api/v1/me/evidence/{record.id}/visibility"
    assert _put(_client(scenario.owner), url, {"published": True}).status_code == 204
    return record


def scenario_for_candidate(base: Scenario, user: User) -> Scenario:
    session, _ = create_session(
        user_id=user.id,
        template_id=base.session.template_version.template_id,
        idempotency_key=uuid.uuid4(),
    )
    choice = session.defects.select_related("defect").get(position=1).defect
    return Scenario(
        user,
        base.staff,
        base.reviewer,
        base.second,
        base.outsider,
        session,
        {
            **base.report,
            "build": f"{session.template_version.build}-{session.seed}",
            "area": choice.grading_policy["area"],
            "requirement": choice.requirements_ref,
        },
    )


def make_employer_fixture(record: Evidence, org: Organization) -> None:
    # Task E will add the permitted employer issuance path. Model a future valid row in this test.
    record.issuer_type = "employer"
    record.issuer_organization = org.id
    record.issuer = org.name
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("ALTER TABLE evidence_evidence DISABLE TRIGGER evd_immutable")
        Evidence.objects.filter(pk=record.pk).update(
            issuer_type=record.issuer_type,
            issuer_organization=record.issuer_organization,
            issuer=record.issuer,
            integrity_hash=integrity_hash(record),
        )
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE evidence_evidence ENABLE TRIGGER evd_immutable")


def test_matching_access_job_discovery_and_append_only_audit() -> None:
    company = Organization.objects.create(name="Verified company", is_verified=True)
    external = Organization.objects.create(name="External company", is_verified=True)
    owner, recruiter, observer, foreign, candidate = [
        _user(f"matching-{role}@example.invalid")
        for role in ("owner", "recruiter", "observer", "foreign", "candidate")
    ]
    for actor, org, role in (
        (owner, company, "owner"),
        (recruiter, company, "member"),
        (observer, company, "member"),
        (foreign, external, "owner"),
    ):
        OrgMembership.objects.create(user_id=actor.id, organization=org, role=role)
    profile = profile_for(candidate, "employers")
    # Cross-organization recruiters and employers with other vacancies may not query this job.
    job = published_job(company, owner.id, "Quality Engineer", [])
    other = published_job(company, owner.id, "Other vacancy", [])
    root = f"/api/v1/me/jobs/{job.id}"
    vacancy_list = "/api/v1/me/candidate-matching/jobs"
    path = f"{root}/candidates"
    owner_client, recruiter_client = _client(owner), _client(recruiter)
    assert APIClient().get(path).status_code == 401
    denied = _client(foreign).get(path)
    assert denied.status_code == 404 and denied.json()["code"] == "not_found"
    assert recruiter_client.get(path).status_code == 404
    assert not AuditEntry.objects.filter(action="candidate_search_viewed").exists()
    for member, role in ((recruiter, "recruiter"), (observer, "observer")):
        assert _put(owner_client, f"{root}/access/{member.id}", {"role": role}).status_code == 204
    assert _client(observer).get(path).status_code == 404
    assert recruiter_client.get(f"/api/v1/me/jobs/{other.id}/candidates").status_code == 404
    assert recruiter_client.get(vacancy_list).json() == [
        {"id": str(job.id), "title": "Quality Engineer"}
    ]
    response = recruiter_client.get(path)
    assert response.status_code == 200 and response["Cache-Control"] == "private, no-store"
    result = response.json()["results"][0]
    assert result["profile_id"] == str(profile.public_id)
    assert set(result) == {"profile_id", "display_name", "confirmed", "missing", "evidence"}
    assert (
        AuditEntry.objects.filter(
            actor_id=recruiter.id,
            action="candidate_search_viewed",
            target_id=job.id,
        ).count()
        == 1
    )
    assert (
        AuditEntry.objects.filter(
            actor_id=recruiter.id,
            action="candidate_match_viewed",
            target_id=profile.public_id,
            reason=job.id,
        ).count()
        == 1
    )
    assert _put(owner_client, f"{root}/access/{recruiter.id}", {"role": None}).status_code == 204
    assert recruiter_client.get(path).status_code == 404
    assert recruiter_client.get(vacancy_list).json() == []
    company.is_verified = False
    company.save(update_fields=["is_verified"])
    assert owner_client.get(path).status_code == 404


def test_matching_visibility_ranking_level_expiry_and_revocation(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = Organization.objects.create(name="Verified employer", is_verified=True)
    owner = _user("matching-owner@example.invalid")
    OrgMembership.objects.create(organization=org, user_id=owner.id, role="owner")
    above = published_job(
        org,
        owner.id,
        "Minimum higher than proof",
        ["bug-reporting"],
        minimum_levels={"bug-reporting": "intermediate"},
    )
    job = published_job(org, owner.id, "Quality Engineer", ["bug-reporting", "test-design"])
    path = f"/api/v1/me/jobs/{job.id}/candidates"
    record = issue_published(scenario)
    candidate_profile = profile_for(scenario.owner, "employers")
    second = profile_for(_user("matching-second@example.invalid"), "employers")
    for mode in ("public", "private", "link"):
        profile_for(_user(f"matching-profile-{mode}@example.invalid"), mode)

    client = _client(owner)
    first_page = client.get(path, {"page_size": 1}).json()
    assert first_page["count"] == first_page["pages"] == 2
    first = first_page["results"][0]
    assert first["profile_id"] == str(candidate_profile.public_id)
    assert first["confirmed"] == ["bug-reporting"] and first["missing"] == ["test-design"]
    assert first["evidence"][0]["verification_path"] == f"/verify/{record.id}"
    assert first["evidence"][0]["assignment_path"] == "/lab#lab-shop-lab"
    assert "subject_id" not in first["evidence"][0]
    assert client.get(path, {"page_size": 1, "page": 2}).json()["results"][0]["profile_id"] == str(
        second.public_id
    )
    assert client.get(path, {"minimum_level": "intermediate"}).json()["count"] == 0
    assert client.get(path, {"platform_only": True}).json()["count"] == 1
    assert (
        client.get(f"/api/v1/me/jobs/{above.id}/candidates").json()["results"][0]["confirmed"] == []
    )

    with monkeypatch.context() as clock:
        clock.setattr(
            "contexts.jobs.candidate_matching.timezone",
            SimpleNamespace(now=lambda: record.valid_until - timedelta(days=1)),
        )
        assert client.get(path).json()["results"][0]["evidence"][0]["expiring_soon"]
    with monkeypatch.context() as clock:
        clock.setattr(
            "contexts.jobs.candidate_matching.timezone",
            SimpleNamespace(now=lambda: record.valid_until),
        )
        assert client.get(path, {"platform_only": True}).json()["count"] == 0

    assert (
        _put(
            _client(scenario.owner),
            f"/api/v1/me/evidence/{record.id}/visibility",
            {"published": False},
        ).status_code
        == 204
    )
    assert client.get(path, {"platform_only": True}).json()["count"] == 0
    assert (
        _put(
            _client(scenario.owner),
            f"/api/v1/me/evidence/{record.id}/visibility",
            {"published": True},
        ).status_code
        == 204
    )
    assert (
        _post(
            _client(scenario.staff),
            f"/api/v1/admin/evidence/{record.id}/revoke",
            {"reason": "integrity_issue"},
        ).status_code
        == 204
    )
    assert client.get(path, {"platform_only": True}).json()["count"] == 0
    assert (
        _put(_client(scenario.owner), "/api/v1/me/visibility", {"mode": "private"}).status_code
        == 200
    )
    assert client.get(path).json()["count"] == 1


@override_settings(RECRUITING_ISSUER_MAX_CONFIRMATIONS=1)
def test_employer_signal_respects_threshold_and_candidate_visibility(scenario: Scenario) -> None:
    org = Organization.objects.create(name="Hiring company", is_verified=True)
    issuer = Organization.objects.create(name="Example issuer", is_verified=True)
    owner = _user("matching-hiring-owner@example.invalid")
    OrgMembership.objects.create(organization=org, user_id=owner.id, role="owner")
    job = published_job(org, owner.id, "Hiring role", ["bug-reporting"])
    path = f"/api/v1/me/jobs/{job.id}/candidates"
    other = _user("matching-evidence-other@example.invalid")
    for sample in (scenario, scenario_for_candidate(scenario, other)):
        record = issue_published(sample)
        make_employer_fixture(record, issuer)
        profile_for(sample.owner, "employers")
    client = _client(owner)
    data = client.get(path).json()
    assert data["count"] == 2
    assert all(row["confirmed"] == ["bug-reporting"] for row in data["results"])
    assert all(row["evidence"][0]["needs_attention"] for row in data["results"])
    assert data["results"][0]["evidence"][0]["issuer_organization_name"] == issuer.name
    assert client.get(path, {"platform_only": True}).json()["count"] == 0
    assert _put(_client(other), "/api/v1/me/visibility", {"mode": "private"}).status_code == 200
    data = client.get(path).json()
    assert data["count"] == 1
    assert not data["results"][0]["evidence"][0]["needs_attention"]
