import uuid

from django.db import models


class User(models.Model):
    class Locale(models.TextChoices):
        UZ = "uz-Latn-UZ", "Uzbek (Latin)"
        RU = "ru-UZ", "Russian"
        EN = "en", "English"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    locale = models.CharField(max_length=16, choices=Locale.choices, default=Locale.UZ)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_authenticated(self) -> bool:
        return True


class Identity(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="identity")
    email_normalized = models.EmailField(max_length=254, unique=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Credential(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, primary_key=True)
    password_hash = models.CharField(max_length=255)
    password_changed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="sessions")
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now_add=True)


class ActionToken(models.Model):
    class Purpose(models.TextChoices):
        VERIFY_EMAIL = "verify_email", "Verify email"
        RESET_PASSWORD = "reset_password", "Reset password"
        TWO_FACTOR = "two_factor", "Two-factor challenge"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="action_tokens")
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "purpose", "expires_at"])]


class StaffAssignment(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, primary_key=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)


class TotpCredential(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, primary_key=True)
    secret_ciphertext = models.TextField()
    recovery_code_digests = models.JSONField(default=list)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AuthThrottleBucket(models.Model):
    id = models.BigAutoField(primary_key=True)
    scope = models.CharField(max_length=64)
    subject_digest = models.CharField(max_length=64)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["scope", "subject_digest"], name="identity_unique_throttle_bucket"
            )
        ]


class AccountEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="account_events")
    kind = models.CharField(max_length=64)
    occurred_at = models.DateTimeField(auto_now_add=True)


class DataDeletionRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    user = models.OneToOneField(User, on_delete=models.PROTECT)
    requested_at = models.DateTimeField(auto_now_add=True)
    access_closed_at = models.DateTimeField(null=True)
