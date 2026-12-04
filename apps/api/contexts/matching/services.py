from collections.abc import Iterable, Mapping
from fractions import Fraction
from typing import Any

from platform_api.skill_levels import level_rank


def coverage(
    required: Iterable[str],
    evidence: list[dict[str, str]],
    minimum_levels: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    required_skills = list(dict.fromkeys(required))
    levels = minimum_levels or {}
    qualifying = [
        entry
        for entry in evidence
        if entry["skill_slug"] in required_skills
        and level_rank(entry.get("confirmed_level")) >= level_rank(levels.get(entry["skill_slug"]))
    ]
    supported = {entry["skill_slug"] for entry in qualifying}
    return {
        "confirmed": [skill for skill in required_skills if skill in supported],
        "missing": [skill for skill in required_skills if skill not in supported],
        "evidence": qualifying,
    }


def opportunity_order(item: dict[str, Any]) -> tuple[Fraction, bool, bool, bool]:
    confirmed = len(item["confirmed"])
    required = confirmed + len(item["missing"])
    return (
        Fraction(confirmed, required) if required else Fraction(1),
        bool(item["level_matches"]),
        bool(item["format_matches"]),
        bool(item["language_matches"]),
    )
