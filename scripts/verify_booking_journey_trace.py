"""Run inside the demo API after the browser submits its booking report."""

import os

from contexts.assessments.models import ReproductionCheck
from contexts.identity.models import Identity

email = os.environ["BOOKING_E2E_EMAIL"]
candidate = Identity.objects.get(email_normalized=email)
check = ReproductionCheck.objects.get(
    version__submission__owner_id=candidate.user_id,
    version__submission__build__startswith="booking-lab@",
    version__submission__state="submitted",
)
assert check.supported, "The booking report must be supported by the lab's signed trace."
print("Booking report has matching server evidence.")
