import uuid

from django.db import models


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment_id = models.UUIDField(unique=True)
    subject_id = models.UUIDField()
    skill_slug = models.SlugField(max_length=80)
    template_version_id = models.UUIDField()
    rubric_version = models.CharField(max_length=32)
    issuer = models.CharField(max_length=80)
    score = models.PositiveSmallIntegerField()
    issued_at = models.DateTimeField()
    valid_until = models.DateTimeField()
    integrity_hash = models.CharField(max_length=64)
    source = models.CharField(max_length=40)

    class Meta:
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
