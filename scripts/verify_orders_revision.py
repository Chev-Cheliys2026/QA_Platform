"""TC-ASM-011: verify the exact Orders evidence and original return in Django CI."""

import os

from django.conf import settings

from contexts.assessments.models import Assessment, ReproductionCheck, Submission
from contexts.evidence.models import Evidence
from contexts.identity.models import Identity

email = os.environ["ORDERS_E2E_EMAIL"]
assert settings.DEBUG and email.startswith("orders-ci-") and email.endswith("@example.invalid")
owner = Identity.objects.get(email_normalized=email)
report = Submission.objects.get(owner_id=owner.user_id, build__startswith="orders-lab@")
returned = Assessment.objects.get(version__submission=report, version__number=1)
accepted = Assessment.objects.get(version__submission=report, version__number=2)
assert report.state == "finalized" and report.versions.latest("number").number == 2
assert returned.verdict == "needs_revision" and returned.revision_criterion == "reproduction"
assert accepted.verdict == "pass" and accepted.gate_reproduced
assert ReproductionCheck.objects.get(version=accepted.version).supported
evidence = Evidence.objects.get(subject_id=owner.user_id)
assert evidence.assessment_id == accepted.id and evidence.skill_slug == "test-design"
print("PASS ASM-011: Test design evidence belongs only to the independently reviewed Orders revision.")
