import uuid

from django.db import models
from django.db.models import Q

from platform_api.skill_levels import SkillLevel


class IssuerType(models.TextChoices):
    PLATFORM = "platform", "Platform"
    EMPLOYER = "employer", "Employer"


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment_id = models.UUIDField(unique=True)
    subject_id = models.UUIDField()
    skill_slug = models.SlugField(max_length=80)
    template_version_id = models.UUIDField()
    rubric_version = models.CharField(max_length=32)
    issuer = models.CharField(max_length=80)
    confirmed_level = models.CharField(max_length=16, choices=SkillLevel.choices)
    issuer_type = models.CharField(
        max_length=16, choices=IssuerType.choices, default=IssuerType.PLATFORM
    )
    issuer_organization = models.UUIDField(null=True, blank=True)
    score = models.PositiveSmallIntegerField()
    issued_at = models.DateTimeField()
    valid_until = models.DateTimeField()
    integrity_hash = models.CharField(max_length=64)
    source = models.CharField(max_length=40)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(confirmed_level__in=SkillLevel.values), name="evd_confirmed_level"
            ),
            models.CheckConstraint(
                condition=Q(issuer_type=IssuerType.PLATFORM, issuer_organization__isnull=True)
                | Q(issuer_type=IssuerType.EMPLOYER, issuer_organization__isnull=False),
                name="evd_issuer_organization",
            ),
        ]
        indexes = [models.Index(fields=["subject_id", "skill_slug", "valid_until"])]


class EvidenceRevocation(models.Model):
    evidence = models.OneToOneField(Evidence, related_name="revocation", on_delete=models.PROTECT)
    actor_id = models.UUIDField()
    reason = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)


class EvidenceVisibility(models.Model):
    evidence = models.ForeignKey(
        Evidence, related_name="visibility_events", on_delete=models.PROTECT
    )
    published = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)
