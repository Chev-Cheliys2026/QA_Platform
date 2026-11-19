import uuid

from contexts.evidence.models import Evidence


def owns_evidence(evidence: Evidence, actor: uuid.UUID) -> bool:
    return evidence.subject_id == actor
