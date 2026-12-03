import uuid

from django.db import transaction

from contexts.audit.services import record
from contexts.evidence.services import unpublish_closed_account_evidence
from contexts.identity.selectors import deletion_request_owner, is_active_staff
from contexts.identity.services import close_requested_account
from contexts.jobs.contacts import clear_closed_candidate_projections
from contexts.jobs.employer_tasks import clear_closed_candidate_tasks
from contexts.labs.services import close_account_lab_sessions
from contexts.orgs.selectors import active_organization_ids
from contexts.platform.learning import clear_learning_progress
from contexts.profiles.services import clear_closed_profile


@transaction.atomic
def process_candidate_deletion(*, request_id: uuid.UUID, actor: uuid.UUID) -> bool:
    if not is_active_staff(actor):
        raise PermissionError("An active staff assignment is required.")
    owner = deletion_request_owner(request_id)
    if owner is None:
        raise ValueError("Deletion request not found.")
    if is_active_staff(owner) or active_organization_ids(owner):
        raise ValueError(
            "Candidate closure requires prior resolution of staff or organization roles."
        )
    user, changed = close_requested_account(request_id)
    if not changed:
        return False

    clear_closed_candidate_projections(user.id)
    clear_closed_candidate_tasks(user.id)
    clear_closed_profile(user.id)
    clear_learning_progress(user.id)
    unpublish_closed_account_evidence(user.id)
    close_account_lab_sessions(user.id)
    record(actor, "candidate_access_closed", "data_deletion_request", request_id, "account_closed")
    return True
