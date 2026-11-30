import uuid

from django.db import models


class Organization(models.Model):
    class Registration(models.TextChoices):
        LEGACY = "legacy"
        DRAFT = "draft"
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    name = models.CharField(max_length=160)
    brand = models.CharField(max_length=160, blank=True)
    website = models.URLField(max_length=250, blank=True)
    city = models.CharField(max_length=100, blank=True)
    industry = models.CharField(max_length=100, blank=True)
    size = models.CharField(max_length=40, blank=True)
    registration = models.CharField(
        max_length=12, choices=Registration.choices, default=Registration.LEGACY
    )
    registration_key = models.UUIDField(null=True)
    registered_by = models.UUIDField(null=True)
    registration_hash = models.CharField(max_length=64, blank=True)
    is_verified = models.BooleanField(default=False)
    is_demo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["registered_by", "registration_key"], name="orgs_unique_registration_key"
            ),
        ]


class OrganizationDocument(models.Model):
    class ScanStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        CLEAN = "clean", "Clean"
        REJECTED = "rejected", "Rejected"

    scan_status = models.CharField(
        max_length=8, choices=ScanStatus.choices, default=ScanStatus.PENDING
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="documents"
    )
    name = models.CharField(max_length=160)
    media_type = models.CharField(max_length=24)
    size = models.PositiveIntegerField()
    digest = models.CharField(max_length=64)
    content = models.BinaryField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "digest"], name="orgs_unique_document_bytes"
            )
        ]


class OrgVerificationDecision(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    actor_user_id = models.UUIDField()
    verified = models.BooleanField()
    reason = models.SlugField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)


class OrgMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MEMBER = "member", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    user_id = models.UUIDField()
    role = models.CharField(max_length=16, choices=Role.choices)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user_id"], name="orgs_unique_membership"
            )
        ]


class OrgInvitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    email_normalized = models.EmailField(max_length=254)
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_by_user_id = models.UUIDField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by_user_id = models.UUIDField()
    idempotency_key = models.UUIDField(unique=True)
    request_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["organization", "email_normalized", "expires_at"])]
