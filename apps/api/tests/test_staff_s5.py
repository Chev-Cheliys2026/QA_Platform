import uuid

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from contexts.assessments.models import RubricVersion
from contexts.assessments.rubric import RUBRIC, WEIGHTS
from contexts.audit.models import AuditEntry
from contexts.identity.models import StaffAssignment
from contexts.labs.models import LabTemplate
from contexts.orgs.models import Organization
from tests.test_labs_s3 import _client, _post, _user
from tests.test_opportunities_s5 import published_job
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db(transaction=True)


def test_complaint_registry_and_immutable_staff_audit() -> None:
    call_command("loaddata", "fixtures/demo/labs_s3.json", verbosity=0)
    regular, staff = map(_user, ("reporter-staff-s5@example.invalid", "staff-s5@example.invalid"))
    StaffAssignment.objects.create(user=staff)
    candidate, moderator = map(_client, (regular, staff))
    org = Organization.objects.create(name="Demo verified company", is_verified=True)
    job = published_job(org, staff.id, "Demo moderation vacancy", [])
    assert candidate.get("/api/v1/admin/audit").status_code == 403
    assert candidate.get("/api/v1/admin/registry").status_code == 403
    first = _post(
        candidate,
        "/api/v1/complaints",
        {"target_type": "job", "target_id": str(job.id), "reason": "misleading"},
    )
    assert first.status_code == 201
    repeated = _post(
        candidate,
        "/api/v1/complaints",
        {"target_type": "job", "target_id": str(job.id), "reason": "inappropriate"},
    )
    assert repeated.json() == first.json()
    assert (
        _post(
            candidate,
            "/api/v1/complaints",
            {"target_type": "job", "target_id": str(uuid.uuid4()), "reason": "misleading"},
        ).status_code
        == 404
    )
    complaint = f"/api/v1/admin/complaints/{first.json()['id']}"
    assert (
        _put(candidate, complaint, {"status": "resolved", "reason": "checked"}).status_code == 403
    )
    assert (
        _put(moderator, complaint, {"status": "resolved", "reason": "checked"}).status_code == 204
    )
    assert moderator.get("/api/v1/admin/complaints").json()[0]["status"] == "resolved"
    assert (
        _put(moderator, complaint, {"status": "dismissed", "reason": "changed"}).status_code == 400
    )

    template = LabTemplate.objects.get(slug="shop-lab")
    version = template.versions.get(is_published=True)
    lab = f"/api/v1/admin/registry/labs/{version.id}"
    assert _put(moderator, lab, {"published": False, "reason": "review"}).status_code == 204
    assert candidate.get("/api/v1/labs").json() == []
    assert _put(moderator, lab, {"published": True, "reason": "passed"}).status_code == 204
    assert len(candidate.get("/api/v1/labs").json()) == 1
    RubricVersion.objects.get_or_create(
        code=RUBRIC, defaults={"weights": WEIGHTS, "is_published": True}
    )
    target = RubricVersion.objects.create(code="bug-report-v2", weights=WEIGHTS)
    rubric = f"/api/v1/admin/registry/rubrics/{target.code}"
    assert _put(moderator, rubric, {"published": True, "reason": "passed"}).status_code == 204
    assert RubricVersion.objects.get(is_published=True).code == target.code
    with pytest.raises(IntegrityError), transaction.atomic():
        RubricVersion.objects.filter(pk=target.pk).update(weights={})
    assert _put(moderator, rubric, {"published": False, "reason": "review"}).status_code == 204
    assert not RubricVersion.objects.filter(is_published=True).exists()

    entries = moderator.get("/api/v1/admin/audit").json()
    assert {item["action"] for item in entries} >= {
        "complaint_resolved",
        "version_published",
        "version_revoked",
        "version_replaced",
    }
    assert all(item["actor_id"] == str(staff.id) for item in entries)
    with pytest.raises(IntegrityError), transaction.atomic():
        AuditEntry.objects.filter(pk=entries[0]["id"]).update(reason="altered")
    with pytest.raises(IntegrityError), transaction.atomic():
        AuditEntry.objects.filter(pk=entries[0]["id"]).delete()
