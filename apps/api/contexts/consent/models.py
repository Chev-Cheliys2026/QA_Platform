import uuid
from typing import Any

from django.db import models


class AppendOnlyModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise ValueError("Append-only records cannot be updated")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ValueError("Append-only records cannot be deleted")


class LegalDocument(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    slug = models.SlugField(max_length=80)
    version = models.CharField(max_length=32)
    locale = models.CharField(max_length=16)
    purpose = models.CharField(max_length=64)
    content_template = models.TextField()
    is_demo = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["slug", "version", "locale"], name="consent_unique_document_version"
            )
        ]


class ConsentReceipt(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user_id = models.UUIDField()
    document = models.ForeignKey(LegalDocument, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=64)
    locale = models.CharField(max_length=16)
    accepted_at = models.DateTimeField(auto_now_add=True)


class ConsentWithdrawal(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user_id = models.UUIDField()
    receipt = models.ForeignKey(ConsentReceipt, on_delete=models.PROTECT)
    withdrawn_at = models.DateTimeField(auto_now_add=True)
