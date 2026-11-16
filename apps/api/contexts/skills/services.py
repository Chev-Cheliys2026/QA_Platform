import uuid

from django.db import transaction
from django.utils import timezone

from contexts.skills.models import Skill, SkillClaim


@transaction.atomic
def set_claim(*, user_id: uuid.UUID, skill_id: uuid.UUID, level: str, source: str) -> SkillClaim:
    if level not in SkillClaim.Level.values or source not in SkillClaim.Source.values:
        raise ValueError("Unsupported claim")
    skill = Skill.objects.get(id=skill_id)
    SkillClaim.objects.filter(user_id=user_id, skill=skill, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    return SkillClaim.objects.create(
        user_id=user_id,
        skill=skill,
        level=level,
        source=source,
    )


@transaction.atomic
def revoke_claim(*, user_id: uuid.UUID, claim_id: uuid.UUID) -> None:
    updated = SkillClaim.objects.filter(
        id=claim_id, user_id=user_id, revoked_at__isnull=True
    ).update(revoked_at=timezone.now())
    if updated != 1:
        raise SkillClaim.DoesNotExist
