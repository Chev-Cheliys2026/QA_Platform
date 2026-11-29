import uuid

from django.db import models


class AuditEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    actor_id = models.UUIDField()
    action = models.SlugField(max_length=80)
    target_type = models.SlugField(max_length=40)
    target_id = models.CharField(max_length=80)
    reason = models.SlugField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class Complaint(models.Model):
    class Status(models.TextChoices):
        OPEN = "open"
        RESOLVED = "resolved"
        DISMISSED = "dismissed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    reporter_id = models.UUIDField()
    target_type = models.SlugField(max_length=40)
    target_id = models.UUIDField()
    reason = models.SlugField(max_length=80)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reporter_id", "target_type", "target_id"],
                condition=models.Q(status="open"),
                name="audit_one_open_complaint_per_reporter_target",
            ),
        ]
