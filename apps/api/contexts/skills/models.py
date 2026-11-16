import uuid

from django.db import models
from django.db.models import Q


class TaxonomyVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    version = models.CharField(max_length=32, unique=True)
    is_active = models.BooleanField(default=False)
    published_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="skills_single_active_taxonomy",
            )
        ]


class Skill(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    slug = models.SlugField(max_length=80, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class SkillAlias(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="aliases")
    taxonomy_version = models.ForeignKey(
        TaxonomyVersion, on_delete=models.PROTECT, related_name="aliases"
    )
    locale = models.CharField(max_length=16)
    value = models.CharField(max_length=100)
    normalized = models.CharField(max_length=100)
    is_canonical = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["taxonomy_version", "locale", "normalized"],
                name="skills_unique_alias_per_taxonomy_locale",
            ),
            models.UniqueConstraint(
                fields=["taxonomy_version", "skill", "locale"],
                condition=Q(is_canonical=True),
                name="skills_unique_canonical_alias",
            ),
        ]


class SkillPrerequisite(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="prerequisites")
    prerequisite = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="required_by")
    taxonomy_version = models.ForeignKey(
        TaxonomyVersion, on_delete=models.PROTECT, related_name="prerequisites"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["taxonomy_version", "skill", "prerequisite"],
                name="skills_unique_prerequisite",
            ),
            models.CheckConstraint(
                condition=~Q(skill=models.F("prerequisite")),
                name="skills_no_self_prerequisite",
            ),
        ]


class SkillClaim(models.Model):
    class Level(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Source(models.TextChoices):
        SELF = "self", "Self-assessment"
        WORK = "work", "Work"
        EDUCATION = "education", "Education"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user_id = models.UUIDField()
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="claims")
    level = models.CharField(max_length=16, choices=Level.choices)
    source = models.CharField(max_length=16, choices=Source.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_id", "skill"],
                condition=Q(revoked_at__isnull=True),
                name="skills_unique_active_claim",
            )
        ]
        indexes = [models.Index(fields=["user_id", "revoked_at"])]
