import uuid

from django.db import models


class Job(models.Model):
    class State(models.TextChoices):
        DRAFT = "draft"
        PENDING = "pending_review"
        PUBLISHED = "published"
        PAUSED = "paused"
        CLOSED = "closed"
        REJECTED = "rejected"
        EXPIRED = "expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField(db_index=True)
    state = models.CharField(max_length=20, choices=State.choices, default=State.DRAFT)
    revision = models.PositiveIntegerField(default=1)
    content = models.JSONField()
    closes_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "closes_at"])]


class JobChange(models.Model):
    job = models.ForeignKey(Job, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    actor_user_id = models.UUIDField()
    state = models.CharField(max_length=20, choices=Job.State.choices)
    content = models.JSONField()
    reason = models.SlugField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["job", "revision"], name="jobs_unique_change_revision"),
        ]
