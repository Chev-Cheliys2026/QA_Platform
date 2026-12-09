from typing import Any

from rest_framework import serializers

from contexts.evidence.models import IssuerType
from platform_api.skill_levels import SkillLevel


class EvidenceIssuerSerializer(serializers.Serializer[Any]):
    confirmed_level = serializers.ChoiceField(choices=SkillLevel.choices)
    issuer_type = serializers.ChoiceField(choices=IssuerType.choices)
    issuer_organization = serializers.UUIDField(allow_null=True)
    issuer_organization_name = serializers.CharField(allow_null=True)
    employer_task_title = serializers.CharField(allow_null=True)


class EvidenceSerializer(EvidenceIssuerSerializer):
    id = serializers.UUIDField()
    skill_slug = serializers.CharField()
    issuer = serializers.CharField()
    issued_at = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["active", "expired", "revoked", "invalid"])
    published = serializers.BooleanField()
    integrity_hash = serializers.CharField()
    rubric_version = serializers.CharField()


class VerifySerializer(EvidenceIssuerSerializer):
    skill = serializers.CharField()
    training_lab = serializers.CharField(allow_null=True)
    issuer = serializers.CharField()
    issued_at = serializers.DateTimeField()
    valid_until = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=["active", "expired", "revoked", "invalid"])


class PrivateEvidenceSourceSerializer(serializers.Serializer[Any]):
    mission = serializers.CharField()
    template_version = serializers.CharField()
    report_version = serializers.IntegerField(min_value=1)
    reviewed_at = serializers.DateTimeField()
    rubric_version = serializers.CharField()


class EvidenceVisibilitySerializer(serializers.Serializer[Any]):
    published = serializers.BooleanField()


class RevocationSerializer(serializers.Serializer[Any]):
    reason = serializers.ChoiceField(
        choices=["assessment_error", "integrity_issue", "policy_violation"]
    )


class OrganizationRevocationSerializer(serializers.Serializer[Any]):
    revoked = serializers.IntegerField()
