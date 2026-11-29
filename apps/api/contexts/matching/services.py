from collections.abc import Iterable
from fractions import Fraction
from typing import Any


def coverage(required: Iterable[str], evidence: list[dict[str, str]]) -> dict[str, Any]:
    required_skills = list(dict.fromkeys(required))
    supported = {entry["skill_slug"] for entry in evidence}
    return {
        "confirmed": [skill for skill in required_skills if skill in supported],
        "missing": [skill for skill in required_skills if skill not in supported],
        "evidence": [entry for entry in evidence if entry["skill_slug"] in required_skills],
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
