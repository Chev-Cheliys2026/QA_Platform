import uuid

from django.db import models


class OutboxEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    kind = models.CharField(max_length=80)
    aggregate_type = models.CharField(max_length=80)
    aggregate_id = models.UUIDField()
    payload = models.JSONField(default=dict)
    available_at = models.DateTimeField()
    processed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["processed_at", "available_at"])]


class NotificationPreference(models.Model):
    user_id = models.UUIDField(primary_key=True)
    assessment_results = models.BooleanField(default=True)
    application_updates = models.BooleanField(default=True)
    contact_requests = models.BooleanField(default=True)


class NotificationDelivery(models.Model):
    event = models.ForeignKey(OutboxEvent, on_delete=models.CASCADE)
    recipient_id = models.UUIDField()
    channel = models.CharField(max_length=12, default="email")
    sent_at = models.DateTimeField(null=True)
    skipped_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["event", "recipient_id", "channel"], name="notifications_unique_delivery"
            )
        ]
