"""Run inside the demo API after the browser submits its booking report."""

import os

from contexts.assessments.models import ReproductionCheck
from contexts.evidence.models import Evidence
from contexts.identity.models import Identity

email = os.environ["BOOKING_E2E_EMAIL"]
candidate = Identity.objects.get(email_normalized=email)
check = ReproductionCheck.objects.get(
    version__submission__owner_id=candidate.user_id,
    version__submission__build__startswith="booking-lab@",
    version__submission__state="submitted",
)
assert check.supported, "The booking report must be supported by the lab's signed trace."
assert not Evidence.objects.filter(subject_id=candidate.user_id).exists(), (
    "A submitted report must not grant skill evidence before independent review."
)
print("Booking report has a matching server trace and no skill evidence before review.")
