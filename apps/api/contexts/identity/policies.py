import uuid

from contexts.identity.models import User


def can_manage_user(actor: User, target_user_id: uuid.UUID) -> bool:
    return actor.id == target_user_id
