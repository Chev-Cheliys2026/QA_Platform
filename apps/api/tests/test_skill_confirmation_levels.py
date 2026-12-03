import uuid
from unittest.mock import patch

import pytest

from contexts.evidence.services import confirmed_level_for
from contexts.matching.services import coverage
from contexts.skills.api.views import passport_payload
from contexts.skills.selectors import LocalizedSkill


@pytest.mark.parametrize(
    ("difficulty", "score", "expected"),
    [
        ("beginner", 74, None),
        ("beginner", 75, "beginner"),
        ("beginner", 100, "beginner"),
        ("intermediate", 84, "beginner"),
        ("intermediate", 85, "intermediate"),
        ("intermediate", 100, "intermediate"),
        ("advanced", 89, "intermediate"),
        ("advanced", 90, "advanced"),
    ],
)
def test_evidence_level_threshold_and_difficulty_cap(
    difficulty: str, score: int, expected: str | None
) -> None:
    assert confirmed_level_for(difficulty, score) == expected


def test_existing_evidence_snapshot_without_level_still_matches_old_job() -> None:
    snapshot = [{"skill_slug": "test-design"}]
    assert coverage(["test-design"], snapshot)["confirmed"] == ["test-design"]
    assert coverage(["test-design"], snapshot, {"test-design": "beginner"})["missing"] == [
        "test-design"
    ]


def test_passport_uses_separate_maximums_for_active_evidence() -> None:
    skill = LocalizedSkill(uuid.uuid4(), "test-design", "Test design", (), ())
    rows = [
        dict(skill_slug=skill.slug, status=status, issuer_type=issuer, confirmed_level=level)
        for status, issuer, level in (
            ("active", "platform", "intermediate"),
            ("active", "platform", "beginner"),
            ("active", "employer", "beginner"),
            ("revoked", "employer", "advanced"),
            ("expired", "platform", "advanced"),
        )
    ]
    with (
        patch("contexts.skills.api.views.passport_evidence", return_value=rows),
        patch("contexts.skills.api.views.list_localized_skills", return_value=(None, [skill])),
        patch("contexts.skills.api.views.claim_payloads", return_value=[]),
    ):
        result = passport_payload(uuid.uuid4(), "en", owner=True)
    assert result["verified"] == [
        {
            "id": skill.id,
            "slug": skill.slug,
            "name": skill.name,
            "aliases": (),
            "prerequisite_ids": (),
            "platform_level": "intermediate",
            "employer_level": "beginner",
        }
    ]
