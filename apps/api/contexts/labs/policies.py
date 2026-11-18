import uuid

from contexts.labs.models import LabSession


def can_access_session(user_id: uuid.UUID, session: LabSession) -> bool:
    return session.user_id == user_id
