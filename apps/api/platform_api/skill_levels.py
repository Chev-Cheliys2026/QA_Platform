from django.db import models


class SkillLevel(models.TextChoices):
    BEGINNER = "beginner", "Beginner"
    INTERMEDIATE = "intermediate", "Intermediate"
    ADVANCED = "advanced", "Advanced"


def level_rank(level: object) -> int:
    for rank, choice in enumerate(SkillLevel, start=1):
        if level == choice.value:
            return rank
    return 0
