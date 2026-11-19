from typing import Any

from rest_framework import serializers


class EvidenceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    skill_slug = serializers.CharField()
    issuer = serializers.CharField()
    issued_at = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["active", "expired", "revoked", "invalid"])
    published = serializers.BooleanField()
    integrity_hash = serializers.CharField()
    rubric_version = serializers.CharField()


class VerifySerializer(serializers.Serializer[Any]):
    skill = serializers.CharField()
    issuer = serializers.CharField()
    issued_at = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["active", "expired", "revoked", "invalid"])


class EvidenceVisibilitySerializer(serializers.Serializer[Any]):
    published = serializers.BooleanField()


class RevocationSerializer(serializers.Serializer[Any]):
    reason = serializers.ChoiceField(
        choices=["assessment_error", "integrity_issue", "policy_violation"]
    )
