from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.identity.models import StaffAssignment
from contexts.jobs.models import Job
from contexts.orgs.models import Organization, OrgMembership
from tests.test_labs_s3 import _client, _post, _user
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db


def test_job_moderation_versions_and_visibility() -> None:
    call_command("loaddata", "fixtures/demo/taxonomy_s2.json", verbosity=0)
    company = Organization.objects.create(name="Company", is_verified=False)
    other_company = Organization.objects.create(name="Other", is_verified=True)
    owner, outsider, staff = map(
        _user,
        (
            "jobs-owner@example.invalid",
            "jobs-outsider@example.invalid",
            "jobs-staff@example.invalid",
        ),
    )
    OrgMembership.objects.create(organization=company, user_id=owner.id, role="owner")
    OrgMembership.objects.create(organization=other_company, user_id=outsider.id, role="owner")
    StaffAssignment.objects.create(user=staff)
    employer, foreign, moderator = map(_client, (owner, outsider, staff))
    anonymous = APIClient()
    data: dict[str, object] = {
        "title": "QA Intern",
        "level": "intern",
        "work_format": "remote",
        "employment": "internship",
        "required_skills": ["bug-reporting"],
        "closes_at": (timezone.now() + timedelta(days=1)).isoformat(),
    }
    create = f"/api/v1/orgs/{company.id}/jobs"
    assert _post(foreign, create, data).status_code == 404
    assert (
        _post(employer, create, {**data, "preferred_skills": ["bug-reporting"]}).status_code == 400
    )
    response = _post(employer, create, data)
    assert response.status_code == 201
    job = response.json()
    assert job["content"]["application_policy"] == "verified_required"
    public = f"/api/v1/jobs/{job['id']}"
    action = f"{public}/actions"
    history = f"{public}/history"
    edit = f"/api/v1/me/jobs/{job['id']}"
    assert anonymous.get(public).status_code == 404
    assert _post(employer, action, {"action": "submit", "revision": 1}).status_code == 403
    company.is_verified = True
    company.save(update_fields=["is_verified"])
    assert _post(foreign, action, {"action": "submit", "revision": 1}).status_code == 404
    assert _post(employer, action, {"action": "submit", "revision": 1}).status_code == 200
    assert foreign.get("/api/v1/admin/jobs").status_code == 403
    assert moderator.get("/api/v1/admin/jobs").json()[0]["state"] == "pending_review"
    assert (
        _post(
            employer, action, {"action": "publish", "revision": 2, "reason": "approved"}
        ).status_code
        == 403
    )
    assert _post(moderator, action, {"action": "reject", "revision": 2}).status_code == 400
    assert (
        _post(
            moderator, action, {"action": "reject", "revision": 2, "reason": "incomplete"}
        ).status_code
        == 200
    )
    assert anonymous.get(public).status_code == 404
    assert _post(employer, action, {"action": "submit", "revision": 3}).status_code == 200
    assert (
        _post(
            moderator, action, {"action": "publish", "revision": 2, "reason": "stale"}
        ).status_code
        == 409
    )
    assert (
        _post(
            moderator, action, {"action": "publish", "revision": 4, "reason": "approved"}
        ).status_code
        == 200
    )
    assert anonymous.get(public).status_code == 200
    assert len(anonymous.get("/api/v1/jobs").json()) == 1
    assert _put(foreign, edit, {**data, "revision": 5}).status_code == 404
    updated = _put(employer, edit, {**data, "title": "QA Engineer", "revision": 5})
    assert updated.json()["state"] == "pending_review"
    assert anonymous.get(public).status_code == 404
    assert (
        _post(
            moderator, action, {"action": "publish", "revision": 6, "reason": "approved"}
        ).status_code
        == 200
    )
    assert anonymous.get(public).json()["content"]["title"] == "QA Engineer"
    assert _post(employer, action, {"action": "pause", "revision": 7}).status_code == 200
    assert anonymous.get(public).status_code == 404
    assert _post(employer, action, {"action": "resume", "revision": 8}).status_code == 200
    company.is_verified = False
    company.save(update_fields=["is_verified"])
    assert anonymous.get(public).status_code == 404
    company.is_verified = True
    company.save(update_fields=["is_verified"])
    Job.objects.filter(pk=job["id"]).update(closes_at=timezone.now() - timedelta(seconds=1))
    assert anonymous.get(public).status_code == 404
    assert employer.get("/api/v1/me/jobs").json()[0]["state"] == "expired"
    assert _post(employer, action, {"action": "close", "revision": 9}).status_code == 200
    assert foreign.get(history).status_code == 404
    changes = moderator.get(history).json()
    assert [entry["revision"] for entry in changes] == list(range(10, 0, -1))
    assert changes[4]["content"]["title"] == "QA Engineer"
    assert changes[-1]["content"]["title"] == "QA Intern"
