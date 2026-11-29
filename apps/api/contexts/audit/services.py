import uuid

from contexts.audit.models import AuditEntry


def record(actor: uuid.UUID, action: str, target_type: str, target: object, reason: str) -> None:
    AuditEntry.objects.create(
        actor_id=actor, action=action, target_type=target_type, target_id=str(target), reason=reason
    )
