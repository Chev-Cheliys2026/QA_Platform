import uuid
from typing import Any

from django.db import models
from django.db.models import Q

from platform_api.lab_unlock_rules import validate_unlock_rule
from platform_api.skill_levels import SkillLevel


class LabTemplate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    slug = models.SlugField(max_length=80, unique=True)
    title_key = models.CharField(max_length=120)
    is_training = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LabTemplateVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    template = models.ForeignKey(LabTemplate, on_delete=models.PROTECT, related_name="versions")
    version = models.CharField(max_length=32)
    build = models.CharField(max_length=80)
    skill_slug = models.SlugField(max_length=80, default="bug-reporting")
    difficulty = models.CharField(
        max_length=16, choices=SkillLevel.choices, default=SkillLevel.BEGINNER
    )
    unlock_rule = models.JSONField(default=dict, blank=True, validators=[validate_unlock_rule])
    defect_selection_count = models.PositiveSmallIntegerField(default=3)
    session_ttl_seconds = models.PositiveIntegerField()
    reset_limit = models.PositiveSmallIntegerField()
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["template", "version"], name="labs_unique_version"),
            models.UniqueConstraint(
                fields=["template"],
                condition=Q(is_published=True),
                name="labs_one_published_version",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            previous = LabTemplateVersion.objects.get(pk=self.pk)
            if previous.is_published or previous.published_at is not None:
                raise ValueError("Published lab template versions are immutable")
        super().save(*args, **kwargs)


class LabDefect(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    template_version = models.ForeignKey(
        LabTemplateVersion, on_delete=models.PROTECT, related_name="defects"
    )
    code = models.CharField(max_length=16)
    behavior_key = models.CharField(max_length=64)
    oracle_id = models.CharField(max_length=80)
    requirements_ref = models.CharField(max_length=120)
    expected_state = models.JSONField(default=dict)
    trigger_signature = models.JSONField(default=dict)
    severity_reference = models.CharField(max_length=32)
    accessibility_impact = models.CharField(max_length=200, blank=True)
    grading_policy = models.JSONField(default=dict)
    remediation = models.TextField()
    params_schema = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["template_version", "code"], name="labs_unique_defect_code"
            ),
            models.UniqueConstraint(
                fields=["template_version", "behavior_key"],
                name="labs_unique_behavior_key",
            ),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding and (
            self.template_version.is_published or self.template_version.published_at is not None
        ):
            raise ValueError("Published lab defects are immutable")
        super().save(*args, **kwargs)


class LabSession(models.Model):
    class State(models.TextChoices):
        PROVISIONING = "provisioning", "Provisioning"
        RUNNING = "running", "Running"
        PAUSED = "paused", "Paused"
        FINISHED = "finished", "Finished"
        EXPIRED = "expired", "Expired"
        DESTROYED = "destroyed", "Destroyed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user_id = models.UUIDField()
    template_version = models.ForeignKey(
        LabTemplateVersion, on_delete=models.PROTECT, related_name="sessions"
    )
    seed = models.PositiveBigIntegerField()
    state = models.CharField(max_length=16, choices=State.choices, default=State.PROVISIONING)
    ttl_expires_at = models.DateTimeField()
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    destroyed_at = models.DateTimeField(null=True, blank=True)
    reset_count = models.PositiveSmallIntegerField(default=0)
    launch_token_digest = models.CharField(max_length=64)
    launch_token_expires_at = models.DateTimeField()
    launch_token_used_at = models.DateTimeField(null=True, blank=True)
    access_token_digest = models.CharField(max_length=64, blank=True)
    idempotency_key = models.UUIDField(unique=True)
    request_hash = models.CharField(max_length=64)
    last_trace_seq = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["user_id", "state"]),
            models.Index(fields=["ttl_expires_at", "state"]),
        ]


class LabSessionDefect(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    session = models.ForeignKey(LabSession, on_delete=models.PROTECT, related_name="defects")
    defect = models.ForeignKey(LabDefect, on_delete=models.PROTECT)
    params = models.JSONField(default=dict)
    position = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "defect"], name="labs_unique_session_defect"
            ),
            models.UniqueConstraint(
                fields=["session", "position"], name="labs_unique_session_position"
            ),
        ]


class LabTraceEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    session = models.ForeignKey(LabSession, on_delete=models.PROTECT, related_name="trace_events")
    seq = models.PositiveIntegerField()
    kind = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    emitted_at = models.DateTimeField()
    nonce = models.CharField(max_length=64)
    signature = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "seq"], name="labs_unique_trace_seq"),
            models.UniqueConstraint(fields=["session", "nonce"], name="labs_unique_trace_nonce"),
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("Trace events are append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ValueError("Trace events are append-only")


class LabReset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    session = models.ForeignKey(LabSession, on_delete=models.PROTECT, related_name="resets")
    number = models.PositiveSmallIntegerField()
    requested_by_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "number"], name="labs_unique_reset_number")
        ]


class LabCleanupRequest(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    session = models.OneToOneField(
        LabSession, on_delete=models.PROTECT, related_name="cleanup_request"
    )
    state = models.CharField(max_length=16, choices=State.choices, default=State.PENDING)
    deadline_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)
    last_error_code = models.CharField(max_length=64, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class LabSecurityAlert(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    session = models.ForeignKey(LabSession, on_delete=models.PROTECT, related_name="alerts")
    kind = models.CharField(max_length=80)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "kind"], name="labs_unique_alert_kind")
        ]

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("Security alerts are append-only")
        super().save(*args, **kwargs)
