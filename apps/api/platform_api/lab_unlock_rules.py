from django.core.exceptions import ValidationError
from django.core.validators import validate_slug

from platform_api.skill_levels import SkillLevel


def validate_unlock_rule(value: object) -> None:
    if not isinstance(value, dict) or value.keys() - {
        "minimum_level",
        "skill_slug",
        "confirmed_level",
    }:
        raise ValidationError("Invalid lab unlock rule.")
    if "minimum_level" in value:
        minimum = value["minimum_level"]
        if type(minimum) is not int or not 1 <= minimum <= 3:
            raise ValidationError("The learning level must be between 1 and 3.")
    if "skill_slug" in value or "confirmed_level" in value:
        slug = value.get("skill_slug")
        if not isinstance(slug, str) or len(slug) > 80:
            raise ValidationError("A skill slug is required for a confirmation rule.")
        validate_slug(slug)
        if value.get("confirmed_level") not in SkillLevel.values:
            raise ValidationError("A valid confirmed level is required for a skill rule.")
