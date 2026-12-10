"""Run the synthetic CI API with elapsed time for one candidate's quota checks."""

import os
import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.core.management import call_command
from django.utils import timezone

from contexts.assessments import services
from contexts.assessments.api import views
from contexts.assessments.models import ReproductionCheck, Submission
from contexts.evidence.models import Evidence
from contexts.identity.models import Identity

mission = os.environ["REVISION_CI_MISSION"]
prefix = {"booking-lab": "booking-revision-ci-", "orders-lab": "orders-ci-"}[mission]
email = os.environ["REVISION_CI_EMAIL"]
if not settings.DEBUG or not (
    email.startswith(prefix) and email.endswith("@example.invalid")
):
    raise RuntimeError("This clock is only for a synthetic revision CI environment.")

candidate = Identity.objects.get(email_normalized=email)
report = Submission.objects.get(owner_id=candidate.user_id, build__startswith=f"{mission}@")
assert report.state == "needs_revision"
assert report.versions.latest("number").number == 2
assert not Evidence.objects.filter(subject_id=candidate.user_id).exists()
original_check = ReproductionCheck.objects.get(
    version__submission=report, version__number=1, supported=True
)
elapsed = original_check.created_at + timedelta(hours=25)
real_attempt_limits = services.attempt_limits


def revision_attempt_limits(actor: uuid.UUID) -> tuple[int, datetime | None]:
    # Advance only the original attempt. A subsequent submission starts a real new cooldown.
    if actor == candidate.user_id and not ReproductionCheck.objects.filter(
        version__submission=report, version__number__gt=1
    ).exists():
        return real_attempt_limits(actor, now=max(timezone.now(), elapsed))
    return real_attempt_limits(actor)


services.attempt_limits = revision_attempt_limits
views.attempt_limits = revision_attempt_limits
call_command("runserver", "0.0.0.0:8000", use_reloader=False)
