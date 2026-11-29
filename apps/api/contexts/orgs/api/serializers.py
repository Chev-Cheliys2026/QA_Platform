from typing import Any

from rest_framework import serializers

from contexts.orgs.api.registration import OrganizationRegistrationSerializer


class ApiSerializer(serializers.Serializer[Any]):
    pass


class VerificationDecisionSerializer(ApiSerializer):
    verified = serializers.BooleanField()
    reason = serializers.SlugField(max_length=80)


class InvitationCreateSerializer(ApiSerializer):
    email = serializers.EmailField(max_length=254)


class InvitationAcceptSerializer(ApiSerializer):
    token = serializers.CharField(max_length=512, write_only=True)


class InvitationResponseSerializer(ApiSerializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    dev_link = serializers.CharField(required=False, allow_null=True)


class OrganizationSummarySerializer(ApiSerializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    is_verified = serializers.BooleanField()


class VerificationHistorySerializer(ApiSerializer):
    id = serializers.IntegerField()
    actor_user_id = serializers.UUIDField()
    verified = serializers.BooleanField()
    reason = serializers.CharField()
    created_at = serializers.DateTimeField()


class OrganizationVerificationSerializer(OrganizationRegistrationSerializer):
    decisions = VerificationHistorySerializer(many=True)
