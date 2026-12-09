"""TC-LAB-012: check the Orders submission against the real stand trace."""

import os

from contexts.assessments.models import ReproductionCheck
from contexts.evidence.models import Evidence
from contexts.identity.models import Identity

candidate = Identity.objects.get(email_normalized=os.environ["ORDERS_E2E_EMAIL"])
check = ReproductionCheck.objects.get(
    version__submission__owner_id=candidate.user_id,
    version__submission__build__startswith="orders-lab@",
    version__submission__state="submitted",
)
assert check.supported, "The Orders report must be supported by the lab's signed trace."
assert not Evidence.objects.filter(subject_id=candidate.user_id).exists()
print("PASS LAB-012: Orders report has a matching server trace and no evidence before review.")
