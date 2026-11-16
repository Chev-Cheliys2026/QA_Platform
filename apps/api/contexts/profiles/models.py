import uuid
from typing import Any

from django.db import models


class CandidateProfile(models.Model):
    class Goal(models.TextChoices):
        FIRST_JOB = "first_job", "First job"
        UPSKILL = "upskill", "Upskill"
        AUTOMATION = "automation", "Automation"
        LEADERSHIP = "leadership", "Leadership"
        HIRING = "hiring", "Hiring"

    class WorkFormat(models.TextChoices):
        REMOTE = "remote", "Remote"
        HYBRID = "hybrid", "Hybrid"
        ONSITE = "onsite", "On-site"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user_id = models.UUIDField(unique=True)
    display_name = models.CharField(max_length=80, blank=True)
    city = models.CharField(max_length=80, blank=True)
    goal = models.CharField(max_length=24, choices=Goal.choices, blank=True)
    experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    work_formats = models.JSONField(default=list)
    hours_per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    open_to_offers = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ProfileVisibility(models.Model):
    class Mode(models.TextChoices):
        PRIVATE = "private", "Private"
        LINK = "link", "Link"
        EMPLOYERS = "employers", "Employers"
        PUBLIC = "public", "Public"

    profile = models.OneToOneField(
        CandidateProfile, on_delete=models.PROTECT, primary_key=True, related_name="visibility"
    )
    mode = models.CharField(max_length=16, choices=Mode.choices, default=Mode.PRIVATE)
    public_id = models.UUIDField(default=uuid.uuid7, unique=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)


class AppendOnlyModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("Append-only records cannot be updated")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ValueError("Append-only records cannot be deleted")


class VisibilityGrant(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    profile = models.ForeignKey(
        CandidateProfile, on_delete=models.PROTECT, related_name="visibility_grants"
    )
    organization_id = models.UUIDField()
    purpose = models.CharField(max_length=64)
    contact_access = models.BooleanField(default=False)
    expires_at = models.DateTimeField()
    created_by_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["profile", "organization_id", "expires_at"])]


class VisibilityGrantRevocation(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    grant = models.OneToOneField(
        VisibilityGrant, on_delete=models.PROTECT, related_name="revocation"
    )
    revoked_by_user_id = models.UUIDField()
    reason = models.CharField(max_length=120, blank=True)
    revoked_at = models.DateTimeField(auto_now_add=True)
