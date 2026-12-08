"""ASM-009: prepare or verify a single synthetic browser revision on the CI database."""

import os
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from contexts.assessments.models import Assessment, ReproductionCheck, Submission
from contexts.evidence.models import Evidence
from contexts.identity.models import Identity

email = os.environ["BOOKING_REVISION_E2E_EMAIL"]
if not settings.DEBUG or not (
    email.startswith("booking-revision-ci-") and email.endswith("@example.invalid")
):
    raise RuntimeError("This check requires the synthetic Booking CI environment.")

candidate = Identity.objects.get(email_normalized=email)
report = Submission.objects.get(owner_id=candidate.user_id, build__startswith="booking-lab@")

if os.environ["BOOKING_REVISION_PHASE"] == "prepare":
    assert report.state == "needs_revision"
    assert report.versions.latest("number").number == 2
    assert not Evidence.objects.filter(subject_id=candidate.user_id).exists()
    with transaction.atomic():
        # This simulates time elapsed for one CI fixture; the submit endpoint still checks the quota.
        assert ReproductionCheck.objects.filter(
            version__submission=report, version__number=1, supported=True
        ).update(created_at=timezone.now() - timedelta(hours=25)) == 1
elif os.environ["BOOKING_REVISION_PHASE"] == "verify":
    assert report.state == "finalized"
    assert report.versions.latest("number").number == 2
    returned = Assessment.objects.get(version__submission=report, version__number=1)
    accepted = Assessment.objects.get(version__submission=report, version__number=2)
    assert returned.verdict == "needs_revision" and returned.revision_criterion == "expected_actual"
    assert accepted.verdict == "pass" and accepted.gate_reproduced
    assert ReproductionCheck.objects.get(version=accepted.version).supported
    evidence = Evidence.objects.get(subject_id=candidate.user_id)
    assert evidence.assessment_id == accepted.id and evidence.skill_slug == "requirements-analysis"
    print("PASS ASM-009: evidence belongs to the independently reviewed second report version.")
else:
    raise ValueError("Unknown Booking revision verification phase.")
