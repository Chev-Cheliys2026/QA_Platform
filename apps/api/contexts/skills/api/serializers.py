from typing import Any

from rest_framework import serializers

from contexts.evidence.api.serializers import EvidenceSerializer
from contexts.skills.models import SkillClaim
from platform_api.skill_levels import SkillLevel


class ApiSerializer(serializers.Serializer[Any]):
    pass


class SkillSerializer(ApiSerializer):
    id = serializers.UUIDField()
    slug = serializers.CharField()
    name = serializers.CharField()
    aliases = serializers.ListField(child=serializers.CharField())
    prerequisite_ids = serializers.ListField(child=serializers.UUIDField())


class TaxonomySerializer(ApiSerializer):
    version = serializers.CharField()
    skills = SkillSerializer(many=True)


class ClaimCreateSerializer(ApiSerializer):
    skill_id = serializers.UUIDField()
    level = serializers.ChoiceField(choices=SkillClaim.Level.choices)
    source = serializers.ChoiceField(choices=SkillClaim.Source.choices)  # type: ignore[assignment]


class ClaimSerializer(ClaimCreateSerializer):
    id = serializers.UUIDField(read_only=True)
    slug = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)


class PassportEvidenceSerializer(EvidenceSerializer):
    skill = serializers.CharField()


class VerifiedSkillSerializer(SkillSerializer):
    platform_level = serializers.ChoiceField(choices=SkillLevel.choices, allow_null=True)
    employer_level = serializers.ChoiceField(choices=SkillLevel.choices, allow_null=True)


class PassportSerializer(ApiSerializer):
    claimed = ClaimSerializer(many=True)
    course = SkillSerializer(many=True)
    verified = VerifiedSkillSerializer(many=True)
    evidence = PassportEvidenceSerializer(many=True)


class OwnerPassportEvidenceSerializer(PassportEvidenceSerializer):
    source_available = serializers.BooleanField()


class OwnerPassportSerializer(PassportSerializer):
    evidence = OwnerPassportEvidenceSerializer(many=True)
