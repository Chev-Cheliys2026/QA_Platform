import uuid
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.audit.models import AuditEntry
from contexts.evidence.models import Evidence
from contexts.evidence.services import integrity_valid, issue_employer_evidence
from contexts.identity.models import StaffAssignment, User
from contexts.jobs.employer_tasks import (
    assign_task,
    create_task,
    decide_offer,
    offer_skill,
    review_task,
    submit_task,
)
from contexts.jobs.models import EmployerTask
from contexts.notifications.models import NotificationDelivery
from contexts.orgs.models import Organization, OrgMembership
from contexts.platform.models import LearningPoint
from contexts.profiles.services import create_grant, set_visibility
from tests.test_labs_s3 import _client, _post, _user
from tests.test_opportunities_s5 import published_job
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db(transaction=True)
WRITE = "The observed total differs from the acceptance criteria."
TITLE = "Check the checkout total"


def grant_assignment(candidate: User, organization: Organization) -> uuid.UUID:
    profile = set_visibility(user_id=candidate.id, mode="private")
    create_grant(
        user_id=candidate.id,
        organization_id=organization.id,
        purpose="employer_task_assignment",
        contact_access=False,
        expires_at=timezone.now() + timedelta(days=1),
    )
    return profile.public_id


def issue_fixture_employer_evidence(
    employer: User, organization: Organization, candidate: User, *, level: str = "beginner"
) -> Evidence:
    public_id = grant_assignment(candidate, organization)
    task = create_task(
        employer.id,
        uuid.uuid4(),
        {
            "organization_id": organization.id,
            "title": TITLE,
            "job_id": None,
            "application_id": None,
            "description": "Review a demo checkout.",
            "criteria": "State expected and actual.",
            "skills": {"bug-reporting": level},
            "deadline": timezone.now() + timedelta(days=1),
        },
    )
    assignment = assign_task(employer.id, task.id, None, public_id)
    submit_task(candidate.id, assignment.id, WRITE)
    review_task(employer.id, assignment.id, True, "The work meets the criteria.")
    offer_skill(employer.id, assignment.id, "bug-reporting")
    offer = assignment.offers.get()
    decide_offer(candidate.id, assignment.id, offer.id, True)
    return Evidence.objects.get(employer_offer_id=offer.id)


def organization_with_owner(name: str, *, verified: bool = True) -> tuple[Organization, User]:
    organization = Organization.objects.create(name=name, is_verified=verified)
    owner = _user(f"{uuid.uuid4()}@example.invalid")
    OrgMembership.objects.create(user_id=owner.id, organization=organization, role="owner")
    return organization, owner


def task_payload(organization: Organization, job_id: uuid.UUID | None = None) -> dict[str, object]:
    return {
        "organization_id": str(organization.id),
        "job_id": str(job_id) if job_id else None,
        "title": TITLE,
        "description": "Review the arithmetic in a demo checkout.",
        "criteria": "State expected and actual results.",
        "skills": {"bug-reporting": "intermediate", "test-design": "beginner"},
        "deadline": (timezone.now() + timedelta(days=1)).isoformat(),
    }


def test_employer_task_lifecycle_uses_review_consent_and_publication() -> None:
    call_command("loaddata", "fixtures/demo/taxonomy_s2.json", verbosity=0)
    organization, owner = organization_with_owner("Verified hiring team")
    foreign_organization, foreign = organization_with_owner("Other team")
    candidate = _user("employer-task-candidate@example.invalid")
    recruiter = _user("employer-task-recruiter@example.invalid")
    OrgMembership.objects.create(organization=organization, user_id=recruiter.id, role="member")
    author, outsider, applicant, handler = map(_client, (owner, foreign, candidate, recruiter))
    job = published_job(organization, owner.id, "QA opening", [])
    root = "/api/v1/me/employer-tasks/manage"
    payload = task_payload(organization, job.id)
    key = uuid.uuid4()
    assert _post(outsider, root, payload, idempotency_key=key).status_code == 404
    assert _post(handler, root, payload, idempotency_key=key).status_code == 404
    assert (
        _put(
            author, f"/api/v1/me/jobs/{job.id}/access/{recruiter.id}", {"role": "recruiter"}
        ).status_code
        == 204
    )

    created = _post(handler, root, payload, idempotency_key=key)
    assert created.status_code == 201, created.json()
    assert created.json()["organization_label"] == organization.name
    assert _post(handler, root, payload, idempotency_key=key).json()["id"] == created.json()["id"]
    assert (
        _post(handler, root, {**payload, "title": "Changed"}, idempotency_key=key).status_code
        == 409
    )

    target = f"/api/v1/me/employer-tasks/{created.json()['id']}/assignments"
    public_id = set_visibility(user_id=candidate.id, mode="employers").public_id
    assert _post(handler, target, {"candidate_profile_id": str(public_id)}).status_code == 404
    application = _post(
        applicant,
        f"/api/v1/jobs/{job.id}/apply",
        {"share_profile": True},
        idempotency_key=uuid.uuid4(),
    )
    assert application.status_code == 201
    assigned = _post(handler, target, {"application_id": application.json()["id"]})
    assert assigned.status_code == 201, assigned.json()
    assignment_id = assigned.json()["id"]
    assert (
        _post(handler, target, {"application_id": application.json()["id"]}).json()["id"]
        == assignment_id
    )
    path = f"/api/v1/me/employer-assignments/{assignment_id}"
    assert _post(handler, f"{path}/offers", {"skill": "bug-reporting"}).status_code == 409
    assert outsider.get(path).status_code == 404
    assert (
        _post(outsider, f"{path}/review", {"passed": True, "feedback": "Attempt"}).status_code
        == 404
    )
    assert _post(handler, f"{path}/submit", {"work": "Wrong actor"}).status_code == 404
    assert _post(applicant, f"{path}/submit", {"work": WRITE}).status_code == 200
    assert _post(applicant, f"{path}/submit", {"work": WRITE}).status_code == 200
    assert (
        _post(
            handler, f"{path}/review", {"passed": True, "feedback": "Meets criteria."}
        ).status_code
        == 200
    )
    assert _post(handler, f"{path}/offers", {"skill": "api-postman"}).status_code == 400
    offers = _post(handler, f"{path}/offers", {"skill": "bug-reporting"}).json()["offers"]
    assert _post(handler, f"{path}/offers", {"skill": "bug-reporting"}).json()["offers"] == offers
    assert not Evidence.objects.exists()
    with pytest.raises(IntegrityError), transaction.atomic():
        issue_employer_evidence(
            offer_id=uuid.UUID(offers[0]["id"]),
            candidate_id=candidate.id,
            organization_id=organization.id,
            issuer=organization.name,
            skill="bug-reporting",
            level="intermediate",
            task_title=TITLE,
            issued_at=timezone.now(),
        )
    decision = f"{path}/offers/{offers[0]['id']}/decide"
    assert _post(outsider, decision, {"accept": True}).status_code == 404
    assert _post(applicant, decision, {"accept": True}).status_code == 200
    assert _post(applicant, decision, {"accept": True}).status_code == 200
    evidence = Evidence.objects.get()
    assert integrity_valid(evidence) and evidence.confirmed_level == "intermediate"
    assert evidence.assessment_id is None and evidence.employer_offer_id
    assert not LearningPoint.objects.filter(user_id=candidate.id).exists()
    assert (
        AuditEntry.objects.filter(action="employer_evidence_issued", target_id=evidence.id).count()
        == 1
    )
    assert NotificationDelivery.objects.filter(
        event__kind="employer_task.updated", recipient_id=candidate.id
    ).exists()
    assert NotificationDelivery.objects.filter(
        event__kind="employer_task.updated", recipient_id=recruiter.id
    ).exists()
    passport = applicant.get("/api/v1/me/passport").json()
    assert passport["verified"][0]["employer_level"] == "intermediate"
    assert passport["verified"][0]["platform_level"] is None
    work_export = applicant.get("/api/v1/me/data-export").json()
    assert work_export["employer_assignments"][0]["submission__work"] == WRITE
    public = APIClient()
    verify = f"/api/v1/verify/{evidence.id}"
    assert public.get(verify).status_code == 404
    assert (
        _put(
            applicant, f"/api/v1/me/evidence/{evidence.id}/visibility", {"published": True}
        ).status_code
        == 204
    )
    proof = public.get(verify).json()
    assert proof["issuer_organization_name"] == organization.name
    assert proof["employer_task_title"] == TITLE
    assert WRITE not in str(proof) and "Meets criteria." not in str(proof)
    matched = author.get(f"/api/v1/me/jobs/{job.id}/candidates").json()
    # The evidence must be relevant to the vacancy's skill requirements.
    skilled_job = published_job(organization, owner.id, "Matching QA opening", ["bug-reporting"])
    matching_path = f"/api/v1/me/jobs/{skilled_job.id}/candidates"
    assert matched["count"] == 1
    assert (
        author.get(matching_path).json()["results"][0]["evidence"][0]["assignment_path"]
        == f"/jobs/tasks/assignment/{assignment_id}"
    )
    foreign_job = published_job(foreign_organization, foreign.id, "External QA", ["bug-reporting"])
    foreign_result = outsider.get(f"/api/v1/me/jobs/{foreign_job.id}/candidates").json()
    assert (
        foreign_result["results"][0]["evidence"][0]["assignment_path"]
        == f"{verify.removeprefix('/api/v1')}#employer-task"
    )
    withdrawal = f"{path}/offers/{offers[0]['id']}/withdraw"
    assert _post(outsider, withdrawal, {"reason": "assessment_error"}).status_code == 404
    assert _post(handler, withdrawal, {"reason": "assessment_error"}).status_code == 200
    assert public.get(verify).json()["status"] == "revoked"
    assert applicant.get("/api/v1/me/passport").json()["verified"] == []


def test_task_deadline_grants_declines_and_staff_bulk_revocation() -> None:
    call_command("loaddata", "fixtures/demo/taxonomy_s2.json", verbosity=0)
    organization, owner = organization_with_owner("Demo issuer")
    candidate = _user("task-scope-candidate@example.invalid")
    staff = _user("tasks-staff@example.invalid")
    StaffAssignment.objects.create(user=staff)
    employer, applicant, staff_client = map(_client, (owner, candidate, staff))
    public_id = grant_assignment(candidate, organization)
    assert employer.get(f"/api/v1/candidates/{public_id}").status_code == 404
    root = "/api/v1/me/employer-tasks/manage"
    creation = _post(employer, root, task_payload(organization), idempotency_key=uuid.uuid4())
    assert creation.status_code == 201
    task_id = creation.json()["id"]
    assert APIClient().get(root).status_code == 401
    task_path = f"/api/v1/me/employer-tasks/{task_id}/assignments"
    assignment = _post(employer, task_path, {"candidate_profile_id": str(public_id)})
    assert assignment.status_code == 201
    path = f"/api/v1/me/employer-assignments/{assignment.json()['id']}"
    EmployerTask.objects.filter(pk=task_id).update(deadline=timezone.now() - timedelta(seconds=1))
    assert _post(applicant, f"{path}/submit", {"work": WRITE}).status_code == 409
    EmployerTask.objects.filter(pk=task_id).update(deadline=timezone.now() + timedelta(days=1))
    assert _post(applicant, f"{path}/submit", {"work": WRITE}).status_code == 200
    assert (
        _post(employer, f"{path}/review", {"passed": True, "feedback": "Done"}).status_code == 200
    )
    offers = _post(employer, f"{path}/offers", {"skill": "test-design"}).json()["offers"]
    decision = f"{path}/offers/{offers[0]['id']}/decide"
    organization.is_verified = False
    organization.save(update_fields=["is_verified"])
    assert _post(applicant, decision, {"accept": True}).status_code == 404
    assert _post(employer, f"{path}/offers", {"skill": "bug-reporting"}).status_code == 404
    organization.is_verified = True
    organization.save(update_fields=["is_verified"])
    assert _post(applicant, decision, {"accept": False}).status_code == 200
    assert _post(applicant, decision, {"accept": True}).status_code == 409
    assert not Evidence.objects.exists()
    proof = issue_fixture_employer_evidence(owner, organization, candidate)
    assert (
        _put(
            applicant, f"/api/v1/me/evidence/{proof.id}/visibility", {"published": True}
        ).status_code
        == 204
    )
    admin = f"/api/v1/admin/orgs/{organization.id}/evidence/revoke"
    assert _post(employer, admin, {"reason": "policy_violation"}).status_code == 403
    assert _post(staff_client, admin, {"reason": "policy_violation"}).json() == {"revoked": 1}
    assert _post(staff_client, admin, {"reason": "policy_violation"}).json() == {"revoked": 0}
    assert APIClient().get(f"/api/v1/verify/{proof.id}").json()["status"] == "revoked"
