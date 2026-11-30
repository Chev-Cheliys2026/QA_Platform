import uuid

import pytest

from contexts.notifications.models import NotificationDelivery
from contexts.orgs.models import Organization, OrgMembership
from tests.test_labs_s3 import _client, _post, _user
from tests.test_opportunities_s5 import published_job
from tests.test_profiles_s2 import _profile, _put

pytestmark = pytest.mark.django_db


def test_vacancy_assignment_limits_application_actions_and_contacts() -> None:
    company = Organization.objects.create(name="Demo company", is_verified=True)
    foreign_company = Organization.objects.create(name="Other company", is_verified=True)
    owner, recruiter, qa_lead, observer, foreign, candidate = (
        _user(f"scope-{role}@example.invalid")
        for role in ("owner", "recruiter", "qa", "observer", "foreign", "candidate")
    )
    OrgMembership.objects.create(organization=company, user_id=owner.id, role="owner")
    OrgMembership.objects.create(organization=foreign_company, user_id=foreign.id, role="owner")
    for member in (recruiter, qa_lead, observer):
        OrgMembership.objects.create(organization=company, user_id=member.id, role="member")
    owner_client, recruiter_client, qa_client, observer_client, foreign_client = map(
        _client, (owner, recruiter, qa_lead, observer, foreign)
    )
    candidate_client, _, visibility = _profile(candidate)
    assert _put(candidate_client, "/api/v1/me/visibility", {"mode": "public"}).status_code == 200
    job = published_job(company, owner.id, "Scoped QA vacancy", [])
    other = published_job(company, owner.id, "Second QA vacancy", [])

    def application(job_id: uuid.UUID) -> str:
        response = _post(
            candidate_client,
            f"/api/v1/jobs/{job_id}/apply",
            {"share_profile": True, "cover_letter": "Application details"},
            idempotency_key=uuid.uuid4(),
        )
        assert response.status_code == 201
        return str(response.json()["id"])

    app = application(job.id)
    other_app = application(other.id)
    inbox = "/api/v1/me/company-applications"
    access = f"/api/v1/me/jobs/{job.id}/access"
    contact = f"/api/v1/applications/{app}/contact"
    status = f"/api/v1/applications/{app}/status"
    assert recruiter_client.get(inbox).json() == []
    assert foreign_client.get(access).status_code == 404
    assert (
        _put(foreign_client, f"{access}/{recruiter.id}", {"role": "recruiter"}).status_code == 404
    )
    assert _put(owner_client, f"{access}/{foreign.id}", {"role": "recruiter"}).status_code == 404
    assert len(owner_client.get(access).json()) == 3
    for member, role in ((recruiter, "recruiter"), (qa_lead, "qa_lead"), (observer, "observer")):
        assert _put(owner_client, f"{access}/{member.id}", {"role": role}).status_code == 204
    assert [row["id"] for row in recruiter_client.get(inbox).json()] == [app]
    assert (
        _put(
            recruiter_client,
            f"/api/v1/applications/{other_app}/status",
            {"status": "screening", "version": 1},
        ).status_code
        == 404
    )
    assert _put(qa_client, status, {"status": "screening", "version": 1}).status_code == 404
    assert _post(qa_client, contact).status_code == 404
    assert qa_client.get(inbox).json()[0]["cover_letter"] == "Application details"
    observed = observer_client.get(inbox).json()[0]
    assert observed["id"] == app and observed["status"] == "submitted"
    assert observed["cover_letter"] == "" and observed["profile_snapshot"] == {}
    assert observed["contact_status"] is None and observed["allowed_statuses"] == []
    assert _post(observer_client, contact).status_code == 404
    assert _put(recruiter_client, status, {"status": "screening", "version": 1}).status_code == 204
    assert _post(recruiter_client, contact).status_code == 204
    assert _post(recruiter_client, contact).status_code == 204
    assert list(
        NotificationDelivery.objects.filter(recipient_id=candidate.id)
        .order_by("event__kind")
        .values_list("event__kind", flat=True)
    ) == ["application.contact_requested", "application.status_changed"]
    assert _put(candidate_client, contact, {"decision": "approved"}).status_code == 204
    assert (
        recruiter_client.get(inbox).json()[0]["contact_email"]
        == candidate.identity.email_normalized
    )
    assert qa_client.get(inbox).json()[0]["contact_email"] is None
    assert observer_client.get(inbox).json()[0]["contact_email"] is None
    assert "contact_email" not in qa_client.get(f"/api/v1/candidates/{visibility.public_id}").json()
    assert _put(owner_client, f"{access}/{recruiter.id}", {"role": None}).status_code == 204
    assert recruiter_client.get(inbox).json() == []
    assert (
        _put(recruiter_client, status, {"status": "shortlisted", "version": 2}).status_code == 404
    )
    OrgMembership.objects.filter(organization=company, user_id=qa_lead.id).update(active=False)
    assert qa_client.get(inbox).json() == []
