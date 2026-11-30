import uuid
from dataclasses import dataclass

from contexts.skills.models import (
    Skill,
    SkillAlias,
    SkillClaim,
    SkillPrerequisite,
    TaxonomyVersion,
)

FALLBACK_CHAINS = {
    "uz-Latn-UZ": ("uz-Latn-UZ", "ru-UZ", "en"),
    "ru-UZ": ("ru-UZ", "uz-Latn-UZ", "en"),
    "en": ("en", "ru-UZ", "uz-Latn-UZ"),
}


@dataclass(frozen=True)
class LocalizedSkill:
    id: uuid.UUID
    slug: str
    name: str
    aliases: tuple[str, ...]
    prerequisite_ids: tuple[uuid.UUID, ...]


def active_taxonomy() -> TaxonomyVersion:
    return TaxonomyVersion.objects.get(is_active=True)


def list_localized_skills(locale: str) -> tuple[TaxonomyVersion, list[LocalizedSkill]]:
    taxonomy = active_taxonomy()
    aliases = SkillAlias.objects.filter(taxonomy_version=taxonomy).select_related("skill")
    by_skill: dict[uuid.UUID, dict[str, list[SkillAlias]]] = {}
    for alias in aliases:
        by_skill.setdefault(alias.skill_id, {}).setdefault(alias.locale, []).append(alias)
    prerequisites: dict[uuid.UUID, list[uuid.UUID]] = {}
    for relation in SkillPrerequisite.objects.filter(taxonomy_version=taxonomy):
        prerequisites.setdefault(relation.skill_id, []).append(relation.prerequisite_id)
    chain = FALLBACK_CHAINS.get(locale, FALLBACK_CHAINS["uz-Latn-UZ"])
    result: list[LocalizedSkill] = []
    for skill in Skill.objects.order_by("slug"):
        localized = by_skill.get(skill.id, {})
        selected_aliases = next((localized[item] for item in chain if item in localized), None)
        if selected_aliases is not None:
            canonical = next(alias for alias in selected_aliases if alias.is_canonical)
            result.append(
                LocalizedSkill(
                    id=skill.id,
                    slug=skill.slug,
                    name=canonical.value,
                    aliases=tuple(alias.value for alias in selected_aliases),
                    prerequisite_ids=tuple(prerequisites.get(skill.id, [])),
                )
            )
    return taxonomy, result


def list_active_claims(user_id: uuid.UUID) -> list[SkillClaim]:
    return list(
        SkillClaim.objects.filter(user_id=user_id, revoked_at__isnull=True)
        .select_related("skill")
        .order_by("skill__slug")
    )


def known_skill_slugs(slugs: set[str]) -> set[str]:
    return set(Skill.objects.filter(slug__in=slugs).values_list("slug", flat=True))


def export_data(user_id: uuid.UUID) -> dict[str, object]:
    from contexts.skills.models import SkillClaim

    return {
        "skill_claims": list(
            SkillClaim.objects.filter(user_id=user_id)
            .order_by("pk")
            .values("id", "skill__slug", "level", "source", "created_at", "revoked_at")
        ),
    }
