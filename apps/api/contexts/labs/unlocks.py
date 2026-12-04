import uuid
from dataclasses import asdict, dataclass

from contexts.evidence.selectors import active_platform_levels
from contexts.platform.points import point_level, total_points
from platform_api.lab_unlock_rules import validate_unlock_rule
from platform_api.skill_levels import SkillLevel, level_rank

PREVIOUS_LEVEL: dict[str, str] = {
    SkillLevel.INTERMEDIATE: SkillLevel.BEGINNER,
    SkillLevel.ADVANCED: SkillLevel.INTERMEDIATE,
}


@dataclass(frozen=True)
class UnlockRule:
    minimum_level: int | None = None
    skill_slug: str | None = None
    confirmed_level: str | None = None

    def payload(self) -> dict[str, object] | None:
        return asdict(self) if self.minimum_level is not None or self.confirmed_level else None


def effective_rule(config: dict[str, object], difficulty: str, skill_slug: str) -> UnlockRule:
    validate_unlock_rule(config)
    default = PREVIOUS_LEVEL.get(difficulty)
    minimum_level = config.get("minimum_level")
    required_skill = config.get("skill_slug")
    confirmed_level = config.get("confirmed_level")
    return UnlockRule(
        minimum_level=minimum_level if isinstance(minimum_level, int) else None,
        skill_slug=required_skill
        if isinstance(required_skill, str)
        else (skill_slug if default else None),
        confirmed_level=confirmed_level if isinstance(confirmed_level, str) else default,
    )


@dataclass(frozen=True)
class LabEntitlement:
    level: int
    platform_levels: dict[str, str]

    def allows(self, rule: UnlockRule) -> bool:
        if rule.minimum_level is not None and self.level < rule.minimum_level:
            return False
        return rule.confirmed_level is None or (
            rule.skill_slug is not None
            and level_rank(self.platform_levels.get(rule.skill_slug))
            >= level_rank(rule.confirmed_level)
        )


def entitlement_for(user_id: uuid.UUID | None, rules: list[UnlockRule]) -> LabEntitlement:
    if user_id is None:
        return LabEntitlement(0, {})
    skills = {rule.skill_slug for rule in rules if rule.skill_slug is not None}
    level = point_level(total_points(user_id)) if any(rule.minimum_level for rule in rules) else 1
    return LabEntitlement(level, active_platform_levels(user_id, skills) if skills else {})
