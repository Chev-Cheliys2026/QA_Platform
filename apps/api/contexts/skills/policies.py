import uuid

from contexts.skills.models import SkillClaim


def can_revoke_claim(user_id: uuid.UUID, claim: SkillClaim) -> bool:
    return claim.user_id == user_id and claim.revoked_at is None
