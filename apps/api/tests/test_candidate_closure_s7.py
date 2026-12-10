import uuid
from datetime import timedelta

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone
from rest_framework.test import APIClient

from contexts.assessments.rubric import WEIGHTS
from contexts.audit.models import AuditEntry
from contexts.evidence.models import Evidence
from contexts.identity.services import request_data_deletion
from contexts.jobs.models import Application, ContactRequest, Job
from contexts.labs.models import LabCleanupRequest
from contexts.orgs.models import Organization
from contexts.platform.models import LearningPoint, LessonCompletion, TrainerAttempt
from contexts.platform.trainer import start_attempt
from contexts.profiles.models import CandidateProfile, ProfileVisibility, VisibilityGrantRevocation
from contexts.profiles.services import create_grant, set_visibility
from platform_api.data_deletion_processing import process_candidate_deletion
from tests.test_assessments_s4 import Scenario, accept_demo_trace, assign, score, submit
from tests.test_assessments_s4 import scenario as scenario
from tests.test_labs_s3 import _client, _post
from tests.test_profiles_s2 import _put

pytestmark = pytest.mark.django_db(transaction=True)


def test_priv_002_closure_clears_projections_and_preserves_audit(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = scenario.owner
    client = _client(owner)
    start_attempt(owner.id, "class-pass", uuid.uuid4())
    assert (
        _post(client, "/api/v1/me/learning-progress", {"lesson": "requirements"}).status_code == 200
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
    evidence = Evidence.objects.get(subject_id=owner.id)
    assert (
        _put(
            client, f"/api/v1/me/evidence/{evidence.id}/visibility", {"published": True}
        ).status_code
        == 204
    )

    visibility = set_visibility(user_id=owner.id, mode=ProfileVisibility.Mode.PUBLIC)
    CandidateProfile.objects.filter(user_id=owner.id).update(display_name="Private synthetic name")
    org = Organization.objects.create(name="Closure test company", is_verified=True)
    grant = create_grant(
        user_id=owner.id,
        organization_id=org.id,
        purpose="application_contact_request",
        contact_access=True,
        expires_at=timezone.now() + timedelta(days=1),
    )
    job = Job.objects.create(organization_id=org.id, content={"title": "Demo vacancy"})
    application = Application.objects.create(
        job=job,
        candidate_id=owner.id,
        job_revision=1,
        job_title="Demo vacancy",
        sharing_consent_at=timezone.now(),
        profile_snapshot={"display_name": "Synthetic snapshot"},
        evidence_snapshot=[{"id": str(evidence.id)}],
        cover_letter="Synthetic letter",
        request_key=uuid.uuid4(),
        request_hash="synthetic",
    )
    ContactRequest.objects.create(
        application=application,
        requested_by=scenario.staff.id,
        decision=ContactRequest.Decision.APPROVED,
        grant_id=grant.id,
    )
    deletion, _ = request_data_deletion(owner)
    public = APIClient()
    profile_url = f"/api/v1/candidates/{visibility.public_id}"
    evidence_url = f"/api/v1/verify/{evidence.id}"
    assert public.get(profile_url).status_code == public.get(evidence_url).status_code == 200
    with pytest.raises(PermissionError):
        process_candidate_deletion(request_id=deletion.id, actor=scenario.outsider.id)

    def fail_after_projection_cleanup(user_id: uuid.UUID) -> None:
        raise RuntimeError("Synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            "platform_api.data_deletion_processing.close_account_lab_sessions",
            fail_after_projection_cleanup,
        )
        with pytest.raises(RuntimeError, match="Synthetic failure"):
            process_candidate_deletion(request_id=deletion.id, actor=scenario.staff.id)
    assert public.get(profile_url).status_code == public.get(evidence_url).status_code == 200
    assert client.get("/api/v1/me/data-export").status_code == 200
    deletion.refresh_from_db()
    assert deletion.access_closed_at is None

    with pytest.raises(CommandError, match="--confirm"):
        call_command("close_candidate_account", request_id=deletion.id, actor_id=scenario.staff.id)
    call_command(
        "close_candidate_account", request_id=deletion.id, actor_id=scenario.staff.id, confirm=True
    )
    assert not process_candidate_deletion(request_id=deletion.id, actor=scenario.staff.id)
    assert public.get(profile_url).status_code == public.get(evidence_url).status_code == 404
    assert client.get("/api/v1/me/data-export").status_code == 401
    assert not TrainerAttempt.objects.filter(user_id=owner.id).exists()
    assert not LessonCompletion.objects.filter(user_id=owner.id).exists()
    assert not LearningPoint.objects.filter(user_id=owner.id).exists()
    assert CandidateProfile.objects.get(user_id=owner.id).display_name == ""
    assert VisibilityGrantRevocation.objects.filter(grant=grant).count() == 1
    application.refresh_from_db()
    assert application.profile_snapshot == {} and application.evidence_snapshot == []
    assert application.cover_letter == ""
    assert application.contact_request.decision == ContactRequest.Decision.REVOKED
    assert Evidence.objects.filter(pk=evidence.pk).exists()
    assert LabCleanupRequest.objects.filter(session=scenario.session).exists()
    assert (
        AuditEntry.objects.filter(
            action="candidate_access_closed", target_id=str(deletion.id)
        ).count()
        == 1
    )
