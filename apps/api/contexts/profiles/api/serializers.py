from typing import Any

from rest_framework import serializers

from contexts.profiles.models import CandidateProfile, ProfileVisibility


class ApiSerializer(serializers.Serializer[Any]):
    pass


class ProfileSerializer(ApiSerializer):
    id = serializers.UUIDField(read_only=True)
    locale = serializers.ChoiceField(choices=("uz-Latn-UZ", "ru-UZ", "en"))
    display_name = serializers.CharField(max_length=80, allow_blank=True)
    city = serializers.CharField(max_length=80, allow_blank=True)
    goal = serializers.ChoiceField(choices=CandidateProfile.Goal.choices, allow_blank=True)
    experience_years = serializers.IntegerField(min_value=0, max_value=60, allow_null=True)
    work_formats = serializers.ListField(
        child=serializers.ChoiceField(choices=CandidateProfile.WorkFormat.choices),
        max_length=3,
    )
    hours_per_week = serializers.IntegerField(min_value=1, max_value=80, allow_null=True)
    open_to_offers = serializers.BooleanField()
    contact_email = serializers.EmailField(read_only=True, required=False)


class VisibilitySerializer(ApiSerializer):
    mode = serializers.ChoiceField(choices=ProfileVisibility.Mode.choices)
    public_id = serializers.UUIDField(read_only=True)


class GrantCreateSerializer(ApiSerializer):
    organization_id = serializers.UUIDField()
    purpose = serializers.CharField(max_length=64, allow_blank=False)
    contact_access = serializers.BooleanField(default=False)
    expires_at = serializers.DateTimeField()


class GrantSerializer(GrantCreateSerializer):
    id = serializers.UUIDField(read_only=True)
    revoked = serializers.BooleanField(read_only=True)


class GrantRevokeSerializer(ApiSerializer):
    reason = serializers.CharField(max_length=120, allow_blank=True, required=False)
